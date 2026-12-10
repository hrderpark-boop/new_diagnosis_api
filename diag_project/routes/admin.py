# diag_project/routes/admin.py
#
# B2B SaaS 어드민 API.
#
# 권한 모델
#   - super_admin  : 전 고객사 데이터 + 시스템 전체 통계
#   - client_admin : 자사(company_id) 데이터만. 요청 파라미터로 우회 불가
#
# 모든 엔드포인트는 get_current_admin 을 통과해야 하며, 회사 격리는
# AdminContext.scope_query() 로 질의 단계에서 강제된다.

import asyncio
import io
import logging
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import delete as sa_delete, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from diag_project.database import get_db
from diag_project.models.admin_user import AdminUser, UserRole
from diag_project.models.company import Company
from diag_project.models.coach import Coach
from diag_project.models.diagnosis_report import DiagnosisReport
from diag_project.models.diagnosis_result import DiagnosisResult
from diag_project.models.diagnosis_session import DiagnosisSession, ChatMessage
from diag_project.models.event import Event
from diag_project.models.participant import Participant
from diag_project.services.auth import (
    AdminContext,
    create_access_token,
    generate_temp_password,
    get_current_admin,
    hash_password,
    require_super_admin,
    verify_password,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin"])


# ===========================================================================
# 스키마
# ===========================================================================
class AdminLoginRequest(BaseModel):
    email: str
    password: str


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    admin_id: str
    name: Optional[str]
    email: str
    role: str
    company_id: Optional[str]
    company_name: Optional[str]


class AdminMeResponse(BaseModel):
    admin_id: str
    name: Optional[str]
    email: str
    role: str
    company_id: Optional[str]
    company_name: Optional[str]
    # (2026-10-29) 마스터가 고객사로 들어간 상태(X-Act-As-Company). company_* 는 그 고객사
    acting: bool = False


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str
    confirm_password: str


class CompanyCreateRequest(BaseModel):
    name: str
    code: str
    contact_email: Optional[str] = None
    # (2026-10-15) 고객사별 LLM provider('gemini'|'claude'). 생략/빈 값 → null(환경 기본값).
    llm_provider: Optional[str] = None


class AdminCreateRequest(BaseModel):
    email: str
    # 미지정 시 서버가 안전한 임시 비밀번호를 생성해 1회 응답으로만 반환한다.
    # (해시만 저장되므로 이후 어떤 경로로도 다시 조회할 수 없다)
    password: Optional[str] = None
    name: Optional[str] = None
    role: str = UserRole.CLIENT_ADMIN.value
    company_id: Optional[str] = None


class PaginatedResponse(BaseModel):
    items: List[Dict[str, Any]]
    total: int
    page: int
    page_size: int
    total_pages: int


# ===========================================================================
# 내부 헬퍼
# ===========================================================================
async def _company_name(db: AsyncSession, company_id: Optional[UUID]) -> Optional[str]:
    if not company_id:
        return None
    result = await db.execute(select(Company.name).where(Company.id == company_id))
    return result.scalars().first()


async def _company_map(db: AsyncSession) -> Dict[UUID, str]:
    """company_id → 고객사명 조회용 맵 (목록 응답에 회사명을 붙이기 위함)."""
    result = await db.execute(select(Company.id, Company.name))
    return {row[0]: row[1] for row in result.all()}


# 조직 DNA 키워드에서 제외할 '방법론·시스템 용어'.
# LLM 이 평가 방법론 자체를 키워드로 뱉는 경우가 있어(STAR, BEI 등),
# 조직의 행동·성향을 나타내는 키워드만 남기도록 걸러낸다.
_KEYWORD_BLOCKLIST = {
    "star", "star 방법론", "star방법론", "bei", "bei 인터뷰", "행동사건면접",
    "루브릭", "rubric", "리더십 진단", "진단", "평가", "분석", "리포트",
    "인터뷰", "코칭", "코치", "ai", "gpt", "프롬프트", "역량", "역량 진단",
    "행동 지표", "행동지표", "채점", "점수", "메타인지", "자가진단",
    "situation", "action", "result", "task", "상황", "행동", "결과",
    "리더십", "리더", "조직", "구성원", "피드백",
}

# 방법론 용어가 부분 문자열로 섞인 경우까지 차단 (예: "STAR 기법 활용")
_KEYWORD_BLOCK_SUBSTRINGS = (
    "star", "bei", "루브릭", "rubric", "프롬프트", "방법론",
    "행동사건", "인터뷰", "채점", "진단 도구",
)


def _is_valid_keyword(word: str) -> bool:
    """조직 DNA 키워드로 채택할 만한 값인지 판정한다."""
    if not word:
        return False
    normalized = str(word).strip()
    if not normalized:
        return False
    # 지나치게 길면 키워드가 아니라 문장이다
    if len(normalized) > 20:
        return False
    lowered = normalized.lower()
    if lowered in _KEYWORD_BLOCKLIST:
        return False
    if any(bad in lowered for bad in _KEYWORD_BLOCK_SUBSTRINGS):
        return False
    # 숫자·기호만으로 이루어진 값 제외
    if not any(ch.isalnum() for ch in normalized):
        return False
    return True


def _avg(values: List[float]) -> Optional[float]:
    return round(sum(values) / len(values), 2) if values else None


# 진단 챕터(역량) 순서 — 진행률 계산 기준. current_topic 은 한글로 저장된다.
_KOREAN_TOPIC_ORDER = ["조직관리", "성과관리", "사람관리", "일관리", "자기관리"]


def _progress_pct(last_topic: Optional[str], last_status: str) -> int:
    """세션의 current_topic 으로 진행률(%)을 계산한다.

    5개 역량 중 몇 번째까지 왔는지를 백분율로 환산. 리포트 유무와 무관하게
    '진행 중' 대상자의 현재 위치를 시각화하기 위함.
    """
    if last_status == "completed" or last_topic == "Completed":
        return 100
    if last_status == "미시작":
        return 0
    if not last_topic or last_topic in ("General", ""):
        return 5  # 세션은 시작했으나 아직 첫 역량 진입 전(라포)
    if last_topic in _KOREAN_TOPIC_ORDER:
        # 현재 진행 중인 역량의 '시작 지점' 백분율
        return round(_KOREAN_TOPIC_ORDER.index(last_topic) / 5 * 100)
    return 0


def _behavior_tag(user_msg_lengths: List[int], last_status: str) -> Optional[str]:
    """대화 기록으로 사용자 태도를 휴리스틱 분류한다 (LLM/크레딧 불필요).

    사용자 발화의 평균 길이만으로 결정론적으로 판정하는 1차 태그.
    ('협조적/방어적/불신형' 같은 정성 태그는 리포트 생성 시 LLM 이 판정해
     저장하는 behavior_profile 필드로 확장 권장 — 아래 스키마 제안 참조)
    """
    if last_status == "미시작" or not user_msg_lengths:
        return None
    avg = sum(user_msg_lengths) / len(user_msg_lengths)
    # LLM 기본 답변이 길어 200자 기준으로는 대부분 '투머치토커'로 편중된다.
    # 280자로 상향해 변별력을 높인다(진짜 장황한 경우만 투머치토커로 분류).
    if avg >= 280:
        return "투머치토커"
    if avg < 25:
        return "단답형"
    return "표준형"


def _correlation_matrix(series: Dict[str, List[float]]) -> List[Dict[str, Any]]:
    """역량 간 피어슨 상관계수를 실제 리포트 점수로 계산한다.

    표본이 3건 미만이거나 한쪽 분산이 0이면 상관계수가 의미를 갖지 못하므로
    해당 쌍은 결과에서 제외한다(임의값으로 채우지 않는다).
    """
    names = sorted(series.keys())
    result: List[Dict[str, Any]] = []

    for i, a in enumerate(names):
        for b in names[i + 1:]:
            xs, ys = series[a], series[b]
            n = min(len(xs), len(ys))
            if n < 3:
                continue
            xs, ys = xs[:n], ys[:n]
            mx, my = sum(xs) / n, sum(ys) / n
            cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
            var_x = sum((x - mx) ** 2 for x in xs)
            var_y = sum((y - my) ** 2 for y in ys)
            if var_x <= 0 or var_y <= 0:
                continue
            result.append(
                {
                    "a": a,
                    "b": b,
                    "coefficient": round(cov / ((var_x ** 0.5) * (var_y ** 0.5)), 2),
                    "sample_size": n,
                }
            )

    return sorted(result, key=lambda r: -abs(r["coefficient"]))


def _paginate(page: int, page_size: int) -> tuple[int, int]:
    page = max(1, page)
    page_size = min(max(1, page_size), 200)  # 과도한 페이지 크기 방어
    return page, page_size


# ===========================================================================
# 1. 인증
# ===========================================================================
@router.post("/auth/login", response_model=AdminLoginResponse)
async def admin_login(body: AdminLoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """관리자 로그인. 이메일/비밀번호 검증 후 JWT 발급.

    (2026-10-29 보안) 같은 IP·이메일로 15분 안에 5번 틀리면 15분 잠금(429). services/rate_limit.py
    """
    from diag_project.services import rate_limit
    _ip = rate_limit.client_ip(request)
    rate_limit.check_admin_login(_ip, body.email)
    result = await db.execute(
        select(AdminUser).where(AdminUser.email == body.email.strip().lower())
    )
    admin = result.scalars().first()

    # 계정 존재 여부를 노출하지 않도록 실패 메시지를 통일한다.
    if not admin or not verify_password(body.password, admin.password_hash):
        rate_limit.record_admin_failure(_ip, body.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="이메일 또는 비밀번호가 올바르지 않습니다.",
        )
    if not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="비활성화된 계정입니다. 운영자에게 문의하세요.",
        )

    rate_limit.clear_admin_failures(_ip, body.email)
    admin.last_login_at = datetime.now(timezone.utc)
    db.add(admin)
    await db.commit()
    await db.refresh(admin)

    return AdminLoginResponse(
        access_token=create_access_token(admin),
        admin_id=str(admin.id),
        name=admin.name,
        email=admin.email,
        role=admin.role,
        company_id=str(admin.company_id) if admin.company_id else None,
        company_name=await _company_name(db, admin.company_id),
    )


@router.get("/alerts")
async def admin_alerts(ctx: AdminContext = Depends(get_current_admin)):
    """운영 알림 — 관리자 페이지 상단 배너용 (2026-09-22). Gemini 크레딧 소진(402)·마지막 LLM 오류."""
    from diag_project.llm_service import LLM_ALERTS
    from diag_project.services.ops_monitor import alerts_snapshot
    from diag_project import llm_provider as _lp
    return {
        "gemini_credit_depleted": bool(LLM_ALERTS.get("credit_depleted_at")),
        "credit_depleted_at": LLM_ALERTS.get("credit_depleted_at"),
        # (2026-10-16) Claude API 키 존재 여부(값 노출 없음) + 프로세스 기본 provider — 배너 "Claude API 키 미설정" 용.
        #   gemini 기본값에서는 기동 검증이 키를 보지 않으므로 여기서 미리 드러낸다.
        "anthropic_key_configured": _lp.anthropic_key_configured(),
        "llm_provider_default": _lp.provider_name(),
        "last_llm_error_at": LLM_ALERTS.get("last_error_at"),
        "last_llm_error": LLM_ALERTS.get("last_error"),
        # (2026-09-29) 5xx 최근 1시간·합성 쓰기 점검 결과
        **alerts_snapshot(),
    }


@router.post("/health/synthetic-check")
async def admin_synthetic_check(ctx: AdminContext = Depends(get_current_admin)):
    """쓰기 경로 합성 점검을 지금 실행(INSERT 후 rollback — 데이터 남기지 않음)."""
    from diag_project.services.ops_monitor import run_synthetic_write_check
    return await run_synthetic_write_check()


@router.get("/auth/me", response_model=AdminMeResponse)
async def admin_me(
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """현재 토큰의 관리자 정보. 프론트 라우트 가드가 권한 확인에 사용한다."""
    return AdminMeResponse(
        admin_id=str(ctx.admin.id),
        name=ctx.admin.name,
        email=ctx.admin.email,
        role=ctx.admin.role,
        company_id=str(ctx.company_id) if ctx.company_id else None,
        company_name=await _company_name(db, ctx.company_id),
        acting=ctx.is_acting,
    )


@router.patch("/users/me/password")
async def change_my_password(
    body: PasswordChangeRequest,
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """본인 비밀번호 변경 — super_admin / client_admin 공통.

    대상 계정은 요청 본문이 아니라 '항상 JWT 토큰의 주체'로 결정된다.
    (본문으로 대상을 받으면 남의 비밀번호를 바꾸는 통로가 되므로 절대 받지 않는다)

    발급받은 임시 비밀번호를 최초 로그인 후 교체하는 것이 주 용도다.
    """
    admin = ctx.admin

    # 1) 현재 비밀번호 확인 — 토큰이 탈취된 상태에서의 계정 탈취를 막는 마지막 관문
    if not verify_password(body.current_password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="현재 비밀번호가 올바르지 않습니다.",
        )

    # 2) 새 비밀번호 정책 검증
    new_password = body.new_password
    if new_password != body.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="새 비밀번호와 확인 값이 일치하지 않습니다.",
        )
    if len(new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="새 비밀번호는 8자 이상이어야 합니다.",
        )
    # bcrypt 는 72바이트까지만 검증에 사용하므로, 그 이상은 잘린 부분이
    # 무시돼 사용자가 기대한 것과 다르게 동작한다. 미리 막는다.
    if len(new_password.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="새 비밀번호가 너무 깁니다. (최대 72바이트)",
        )
    if verify_password(new_password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="현재 비밀번호와 다른 비밀번호를 사용하세요.",
        )

    # 3) 해시 갱신
    admin.password_hash = hash_password(new_password)
    db.add(admin)
    await db.commit()

    logger.info("관리자 비밀번호 변경: %s", admin.email)
    return {
        "success": True,
        "message": "비밀번호가 성공적으로 변경되었습니다.",
    }


# ===========================================================================
# 2. 참여자 관리 — 검색 + 페이지네이션 + 회사 격리
# ===========================================================================
@router.get("/participants", response_model=PaginatedResponse)
async def list_participants(
    search: Optional[str] = Query(None, description="이름/이메일/부서(그룹코드) 검색어"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    company_id: Optional[UUID] = Query(None, description="Super Admin 전용 고객사 필터"),
    org_unit_id: Optional[UUID] = Query(None, description="조직 단위 필터(본부면 소속 실·팀 포함)"),
    status_filter: Optional[str] = Query(None, alias="status",
                                         description="completed | in_progress | abandoned | not_started | incomplete(완료 외 전부)"),
    sort: str = Query("recent", description="recent(가입 최신순) | org(조직 코드순) | name(이름순)"),
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    page, page_size = _paginate(page, page_size)

    base = select(Participant)
    # 회사 격리: client_admin 은 자사로 고정, super_admin 만 선택적 필터 허용
    base = ctx.scope_query(base, Participant.company_id)
    if company_id and ctx.is_super_admin:
        base = base.where(Participant.company_id == company_id)
    if org_unit_id:
        # 회사 격리는 위 scope_query 가 이미 강제한다(다른 회사 단위 id 를 넣어도 결과 0건).
        from diag_project.services.org_units import descendant_ids
        base = base.where(Participant.org_unit_id.in_(await descendant_ids(db, org_unit_id)))

    if search:
        kw = f"%{search.strip()}%"
        base = base.where(
            or_(
                Participant.name.ilike(kw),
                Participant.email.ilike(kw),
                Participant.group_code.ilike(kw),
            )
        )

    # (2026-10-29) 진행 상태 필터: 상태는 세션·리포트로 정해지므로 후보 id 를 먼저 분류해 거른다
    if status_filter:
        from diag_project.services.org_units import participant_statuses
        cand = (await db.execute(base.with_only_columns(Participant.id))).scalars().all()
        st = await participant_statuses(db, list(cand))
        if status_filter == "incomplete":
            keep = [pid for pid, v in st.items() if v != "completed"]
        else:
            keep = [pid for pid, v in st.items() if v == status_filter]
        base = base.where(Participant.id.in_(keep or [None]))

    # 전체 건수 (페이지네이션 메타)
    count_result = await db.execute(
        select(func.count()).select_from(base.subquery())
    )
    total = count_result.scalar() or 0

    if sort == "org":
        from diag_project.models.org_unit import OrgUnit
        ordered = (base.outerjoin(OrgUnit, OrgUnit.id == Participant.org_unit_id)
                   .order_by(OrgUnit.code.is_(None), OrgUnit.code, Participant.name))
    elif sort == "name":
        ordered = base.order_by(Participant.name)
    else:
        ordered = base.order_by(Participant.created_at.desc())
    result = await db.execute(
        ordered.offset((page - 1) * page_size).limit(page_size)
    )
    participants = result.scalars().all()

    # 세션 통계를 참여자별로 한 번에 집계 (N+1 방지)
    p_ids = [p.id for p in participants]
    session_stats: Dict[UUID, Dict[str, Any]] = defaultdict(
        lambda: {
            "total": 0, "completed": 0, "last_status": "미시작",
            "last_at": None, "last_topic": None, "last_session_id": None,
            "last_provider": None, "last_analysis": {},
        }
    )
    # 4(b) 관리자 복원: 참여자별 abandoned(보관) 세션 목록 — [복원] 버튼용
    abandoned_by_pid: Dict[UUID, List[DiagnosisSession]] = defaultdict(list)
    # 참여자 → 최근 세션 id (대화 원문 모달 연결용)
    if p_ids:
        s_result = await db.execute(
            select(DiagnosisSession).where(DiagnosisSession.user_id.in_(p_ids))
        )
        for s in s_result.scalars().all():
            stat = session_stats[s.user_id]
            stat["total"] += 1
            if s.status == "abandoned":
                abandoned_by_pid[s.user_id].append(s)
            if s.status == "completed":
                stat["completed"] += 1
            if stat["last_at"] is None or (s.created_at and s.created_at > stat["last_at"]):
                stat["last_at"] = s.created_at
                stat["last_status"] = s.status
                stat["last_topic"] = s.current_topic
                stat["last_session_id"] = s.id
                stat["last_provider"] = s.llm_provider
                stat["last_analysis"] = session_analysis_marker(s)

    # 행동 태그용: 사용자 발화 길이를 참여자별로 배치 집계 (단일 쿼리, N+1 없음)
    user_len_by_pid: Dict[UUID, List[int]] = defaultdict(list)
    if p_ids:
        msg_result = await db.execute(
            select(DiagnosisSession.user_id, ChatMessage.content)
            .join(DiagnosisSession, ChatMessage.session_id == DiagnosisSession.id)
            .where(DiagnosisSession.user_id.in_(p_ids))
            .where(ChatMessage.role == "user")
        )
        for uid, content in msg_result.all():
            if content:
                user_len_by_pid[uid].append(len(content))

    # 완료 참여자 → 리포트 id (완료 시 리포트 상세로 이동)
    report_by_pid: Dict[UUID, str] = {}
    if p_ids:
        r_result = await db.execute(
            select(DiagnosisReport.user_id, DiagnosisReport.id)
            .where(DiagnosisReport.user_id.in_(p_ids))
        )
        for uid, rid in r_result.all():
            report_by_pid[uid] = str(rid)

    # 보관 세션의 메시지 수(관리자가 어느 세션인지 판단하는 근거) — 단일 그룹 쿼리
    abandoned_ids = [s.id for ss in abandoned_by_pid.values() for s in ss]
    msg_count_by_sid: Dict[UUID, int] = {}
    if abandoned_ids:
        mc = await db.execute(
            select(ChatMessage.session_id, func.count(ChatMessage.id))
            .where(ChatMessage.session_id.in_(abandoned_ids))
            .group_by(ChatMessage.session_id)
        )
        msg_count_by_sid = {sid: int(n) for sid, n in mc.all()}
    from diag_project.routes.diagnoses import _coach_key_from_id
    from diag_project.data.coaches_persona import COACHES_PERSONA

    def _abandoned_rows(pid: UUID) -> List[Dict[str, Any]]:
        rows = sorted(abandoned_by_pid.get(pid, []),
                      key=lambda x: x.updated_at or x.created_at, reverse=True)
        out = []
        for x in rows:
            try:
                cname = COACHES_PERSONA[_coach_key_from_id(x.coach_id)]["name"]
            except Exception:
                cname = "-"
            out.append({
                "id": str(x.id), "coach_name": cname, "current_topic": x.current_topic,
                "created_at": x.created_at, "updated_at": x.updated_at,
                "message_count": msg_count_by_sid.get(x.id, 0),
                "llm_provider": x.llm_provider,
            })
        return out

    cmap = await _company_map(db)
    from diag_project.services.org_units import unit_labels
    org_by_id = await unit_labels(db, [p.org_unit_id for p in participants])
    from diag_project.services.org_units import participant_statuses
    pstatus = await participant_statuses(db, [p.id for p in participants])
    items = []
    for p in participants:
        stat = session_stats[p.id]
        _org = org_by_id.get(p.org_unit_id) if p.org_unit_id else None
        last_status = stat["last_status"]
        items.append(
            {
                "id": str(p.id),
                "name": p.name or "-",
                "email": p.email,
                "group_code": p.group_code or "-",
                "company_id": str(p.company_id) if p.company_id else None,
                "company_name": cmap.get(p.company_id, "미지정") if p.company_id else "미지정",
                # (2026-10-29) 소속 조직(참여 코드 AS1 등). 미분류면 None
                "org_unit_id": str(p.org_unit_id) if p.org_unit_id else None,
                "org_code": _org["code"] if _org else None,
                "org_name": _org["name"] if _org else None,
                "division_name": _org["division_name"] if _org else None,
                "office_name": _org["office_name"] if _org else None,
                "team_name": _org["team_name"] if _org else None,
                # (2026-10-29) 진행 상태 4가지: completed · in_progress · abandoned · not_started
                "progress_status": pstatus.get(p.id, "not_started"),
                # 개인 참여 코드(명단 업로드로 발급). 명단 밖에서 들어온 사람은 None
                "access_code": p.access_code,
                "gender": p.gender or "-",
                "age_group": p.age_group or "-",
                "total_sessions": stat["total"],
                "completed_sessions": stat["completed"],
                "last_status": last_status,
                "joined_at": p.created_at,
                # ── 신규: 진행률·행동태그·연결 정보 ──
                "progress_pct": _progress_pct(stat["last_topic"], last_status),
                "current_topic": stat["last_topic"],
                "behavior_tag": _behavior_tag(
                    user_len_by_pid.get(p.id, []), last_status
                ),
                "last_session_id": (
                    str(stat["last_session_id"]) if stat["last_session_id"] else None
                ),
                # (2026-10-15) 최근 세션에 고정된 LLM provider(null = 환경 기본값/구 세션)
                "llm_provider": stat["last_provider"],
                "report_id": report_by_pid.get(p.id),
                # (2026-10-23 파일럿 전 2) 최근 세션의 리포트 분석 마커 — [재분석] 버튼·'리포트 미생성' 표시용
                "last_analysis_status": stat["last_analysis"].get("status"),
                "last_analysis_fail_count": stat["last_analysis"].get("fail_count"),
                # (2026-10-29 P2-3) 사례 미확인 칸 수·배너(≥6) — 참가자 목록 표시용
                "unconfirmed_total": stat["last_analysis"].get("unconfirmed_total"),
                "unconfirmed_banner": bool(stat["last_analysis"].get("unconfirmed_banner")),
                "report_missing": last_status == "completed" and report_by_pid.get(p.id) is None,
                # 4(b): 보관(abandoned) 세션 — 관리자가 [복원] 으로 되살릴 수 있다
                "abandoned_sessions": _abandoned_rows(p.id),
            }
        )

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, (total + page_size - 1) // page_size),
    )


# ===========================================================================
# 2-a. 세션 복원 (abandoned → in_progress) — 관리자 경로, 인증·회사 격리 필수
#   참가자가 "잘못 눌렀다, 복원해달라" 고 하면 관리자가 여기서 처리한다(4-b).
#   상태 전이 표(docs/session_state_transitions.md)의 유일한 복원 경로를 공용 함수로 공유.
# ===========================================================================
@router.post("/sessions/{session_id}/restore")
async def admin_restore_session(
    session_id: UUID,
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    s = await db.get(DiagnosisSession, session_id)
    if not s:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")
    p = await db.get(Participant, s.user_id)
    ctx.assert_can_access_company(p.company_id if p else None)
    from diag_project.routes.diagnoses import restore_session_by_id
    result = await restore_session_by_id(db, session_id)
    logger.info("♻️ 관리자 복원: admin=%s session=%s", getattr(ctx.admin, "email", "?"), session_id)
    return result


# ===========================================================================
# 2-a-2. 관리자 재분석 (2026-10-23 파일럿 전 2) — super_admin 전용
#   리포트 생성이 3회 실패(failed)해 참가자 화면에 [다시 시도] 가 사라진 세션을 운영자가 되살린다.
#   ① last_analysis 마커 초기화(fail_count 0) + 알림 목록 정리 → ② 참가자 경로와 같은 analyze 를 동기 실행.
#   완주(completed) 세션만 대상. analyze 의 409(진행 중)·503(또 실패)은 그대로 전달한다.
# ===========================================================================
_REANALYZE_TASKS: set = set()   # (2026-11-03) 백그라운드 재분석 태스크 참조(GC 방지)


async def _run_admin_reanalyze(session_id: str, caller) -> None:
    """관리자 재분석 본체 — 자체 DB 세션으로 analyze_session 을 1회 실행한다(재시도 없음).
    실패는 analyze_session 이 마커(fail_count)·진행 상태(failed)·운영 알림에 남기고, 관리자 화면은 진행 상태를 폴링한다."""
    from diag_project.database import async_session
    from diag_project.llm_service import GeminiService
    from diag_project.routes.reports import analyze_session
    try:
        async with async_session() as db:
            await analyze_session(session_id, db, GeminiService(), caller)
        logger.info("🔁 관리자 재분석 끝: session=%s", session_id)
    except HTTPException as e:
        logger.warning("🔁 관리자 재분석 실패(session=%s): %s %s", session_id, e.status_code, str(e.detail)[:200])
    except Exception as e:  # noqa: BLE001 — 백그라운드 태스크가 조용히 죽지 않게 로그
        logger.exception("🔁 관리자 재분석 예외(session=%s): %s", session_id, e)


@router.post("/sessions/{session_id}/view-token")
async def issue_report_view_token(
    session_id: UUID,
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """(2026-11-06 P5) '고객 화면 보기' 1회용 토큰(60초, 이 세션 한정). 마스터는 전부(대리 중이면 그 고객사), HR 은 자사 참여자만(타사 403).
    프론트는 이 값을 fm 새 탭의 URL 조각(#vt=)에 실어 보내고, fm 이 /reports/{sid}/view-session 으로 교환한다. 토큰 값은 로그에 남기지 않는다."""
    from diag_project.services.report_view_token import create_view_token
    session = await db.get(DiagnosisSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="진단 세션을 찾을 수 없습니다.")
    participant = await db.get(Participant, session.user_id)
    ctx.assert_can_access_company(participant.company_id if participant else None)
    if ctx.is_acting and (participant is None or participant.company_id != ctx.company_id):
        raise HTTPException(status_code=403, detail="해당 고객사의 데이터에 접근할 권한이 없습니다.")
    token, ttl = create_view_token(session.id, session.user_id, ctx.admin.id)
    logger.info("👁 열람 토큰 발급: admin=%s session=%s", ctx.admin.email, session_id)
    return {"view_token": token, "expires_in": ttl, "session_id": str(session.id)}


@router.post("/sessions/{session_id}/reanalyze")
async def admin_reanalyze_session(
    session_id: UUID,
    ctx: AdminContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy.orm.attributes import flag_modified
    from diag_project.llm_service import GeminiService
    from diag_project.routes.reports import analyze_session, reset_analysis_marker
    from diag_project.services.ops_monitor import clear_report_failure

    s = await db.get(DiagnosisSession, session_id)
    if not s:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")
    if s.status != "completed":
        raise HTTPException(status_code=409, detail=f"완주(completed) 세션만 재분석할 수 있습니다. 현재 상태: {s.status}")

    # (2026-11-03 파일럿 준비) 백그라운드 실행 + 진행 상태 폴링 — 관리자 화면이 수 분짜리 응답을 기다리지 않는다.
    #   순서: 진행 중이면 409 → 교정본이면 시작하지 않고 skipped → 마커 초기화·알림 제거 → 태스크 시작 → 202.
    #   (2026-10-29 보안 P0 뒤 analyze_session 은 caller 가 필수인데 여기서 넘기지 않아 운영에서 500 이 났다 — 관리자 호출자를 넘긴다.)
    from fastapi.responses import JSONResponse
    from diag_project.models.diagnosis_report import DiagnosisReport
    from diag_project.routes.reports import protected_human_edited
    from diag_project.services import analysis_progress
    from diag_project.services.participant_auth import Caller
    if analysis_progress.is_running(str(session_id)):
        raise HTTPException(status_code=409, detail={"message": "Analysis already in progress",
                                                     "progress": analysis_progress.get(str(session_id))})
    _existing = list((await db.execute(
        select(DiagnosisReport).where(DiagnosisReport.session_id == session_id))).scalars().all())
    _prot = protected_human_edited(_existing)
    if _prot is not None:
        return {"reset": None, "started": False, "session_id": str(session_id),
                "analysis": {"skipped": "human_edited", "report_id": str(_prot.id),
                             "message": "관리자 교정본이 있어 재분석하지 않았습니다. 기존 리포트를 유지합니다."}}
    sd = dict(s.self_assessment_data or {})
    prev = sd.get("last_analysis") or {}
    marker = reset_analysis_marker(prev, getattr(ctx.admin, "email", "?"))
    sd["last_analysis"] = marker
    s.self_assessment_data = sd
    flag_modified(s, "self_assessment_data")
    db.add(s)
    await db.commit()
    clear_report_failure(str(session_id))
    logger.info("🔁 관리자 재분석(백그라운드): admin=%s session=%s prev=%s/%d",
                marker["by"], session_id, marker["prev_status"], marker["prev_fail_count"])
    _task = asyncio.get_running_loop().create_task(_run_admin_reanalyze(str(session_id), Caller(admin=ctx)))
    _REANALYZE_TASKS.add(_task)
    _task.add_done_callback(_REANALYZE_TASKS.discard)
    return JSONResponse(status_code=202, content={
        "reset": marker, "started": True, "session_id": str(session_id),
        "progress_path": f"/reports/{session_id}/progress"})


# ===========================================================================
# 2-b. 대상자 일괄 삭제 (Hard Delete + 연쇄 삭제)
# ===========================================================================
class BulkDeleteRequest(BaseModel):
    participant_ids: List[UUID]


class BulkDeleteResponse(BaseModel):
    deleted_participants: int
    deleted_sessions: int
    deleted_messages: int
    deleted_events: int
    deleted_reports: int
    skipped_protected: int          # 코치로 등록돼 보호된 대상자 수
    skipped_out_of_scope: int       # 타사 소속 등 권한 밖 대상자 수


@router.post("/participants/bulk-delete", response_model=BulkDeleteResponse)
async def bulk_delete_participants(
    body: BulkDeleteRequest,
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """선택된 대상자들을 연관 데이터와 함께 물리적으로 완전 삭제한다.

    FK 제약이 모두 NO ACTION(무 cascade)이므로, 자식→부모 순서로 직접
    삭제해야 위반이 나지 않는다. 삭제 순서:
      chat_messages · events · diagnosis_results(세션)  (세션의 자식)
      → diagnosis_reports (세션/유저)                    (FK 없음, 고아 방지)
      → diagnosis_sessions                               (참가자의 자식)
      → participants                                     (부모)
    전체를 단일 트랜잭션으로 처리해 중간 실패 시 원자적으로 롤백한다.

    [보안] client_admin 은 자사 소속 대상자만 삭제 가능(scope_query).
    [안전] 코치(coaches.user_id)로 등록된 대상자는 삭제 시 진단 세션이
           깨지므로 보호(skip)한다.
    """
    requested = list(dict.fromkeys(body.participant_ids))  # 중복 제거·순서 유지
    if not requested:
        raise HTTPException(status_code=400, detail="삭제할 대상자가 없습니다.")

    # 1) 권한 스코프 검증 — 관리자가 접근 가능한 대상자만 남긴다.
    scoped_q = ctx.scope_query(select(Participant.id), Participant.company_id)
    scoped_q = scoped_q.where(Participant.id.in_(requested))
    allowed = set((await db.execute(scoped_q)).scalars().all())
    skipped_out_of_scope = len(requested) - len(allowed)

    # 2) 코치로 등록된 대상자 보호 — 삭제하면 세션의 coach_id 가 깨진다.
    protected: set[UUID] = set()
    if allowed:
        coach_rows = await db.execute(
            select(Coach.user_id).where(Coach.user_id.in_(allowed))
        )
        protected = set(coach_rows.scalars().all())
    target_ids = [pid for pid in allowed if pid not in protected]

    if not target_ids:
        return BulkDeleteResponse(
            deleted_participants=0, deleted_sessions=0, deleted_messages=0,
            deleted_events=0, deleted_reports=0,
            skipped_protected=len(protected),
            skipped_out_of_scope=skipped_out_of_scope,
        )

    # 3) 대상자들의 세션 id 수집
    session_ids = (await db.execute(
        select(DiagnosisSession.id)
        .where(DiagnosisSession.user_id.in_(target_ids))
    )).scalars().all()

    del_messages = del_events = del_reports = del_sessions = 0

    # 4) 자식 → 부모 순서로 하드 삭제 (단일 트랜잭션)
    if session_ids:
        r = await db.execute(
            sa_delete(ChatMessage)
            .where(ChatMessage.session_id.in_(session_ids))
        )
        del_messages = r.rowcount or 0

        r = await db.execute(
            sa_delete(Event).where(Event.session_id.in_(session_ids))
        )
        del_events = r.rowcount or 0

        await db.execute(
            sa_delete(DiagnosisResult)
            .where(DiagnosisResult.session_id.in_(session_ids))
        )

        r = await db.execute(
            sa_delete(DiagnosisReport).where(
                or_(
                    DiagnosisReport.session_id.in_(session_ids),
                    DiagnosisReport.user_id.in_(target_ids),
                )
            )
        )
        del_reports = r.rowcount or 0

        r = await db.execute(
            sa_delete(DiagnosisSession)
            .where(DiagnosisSession.id.in_(session_ids))
        )
        del_sessions = r.rowcount or 0
    else:
        # 세션이 없어도 유저 id 기준 리포트가 남아있을 수 있어 정리.
        r = await db.execute(
            sa_delete(DiagnosisReport)
            .where(DiagnosisReport.user_id.in_(target_ids))
        )
        del_reports = r.rowcount or 0

    # participant_id 를 직접 참조하는 잔여 결과(있다면)도 정리.
    await db.execute(
        sa_delete(DiagnosisResult)
        .where(DiagnosisResult.participant_id.in_(target_ids))
    )

    # 5) 부모(대상자) 삭제
    r = await db.execute(
        sa_delete(Participant).where(Participant.id.in_(target_ids))
    )
    del_participants = r.rowcount or 0

    await db.commit()

    logger.info(
        "🗑️ 대상자 일괄 삭제: 대상자 %d · 세션 %d · 메시지 %d · 이벤트 %d "
        "· 리포트 %d (보호 %d · 권한밖 %d) by admin=%s",
        del_participants, del_sessions, del_messages, del_events,
        del_reports, len(protected), skipped_out_of_scope, ctx.admin.id,
    )

    return BulkDeleteResponse(
        deleted_participants=del_participants,
        deleted_sessions=del_sessions,
        deleted_messages=del_messages,
        deleted_events=del_events,
        deleted_reports=del_reports,
        skipped_protected=len(protected),
        skipped_out_of_scope=skipped_out_of_scope,
    )


# ===========================================================================
# 3. 리포트 목록 — 검색 + 페이지네이션 + 회사 격리
# ===========================================================================
def session_analysis_marker(s) -> Dict[str, Any]:
    """세션 JSONB 의 last_analysis 마커(없으면 빈 dict)."""
    return ((getattr(s, "self_assessment_data", None) or {}).get("last_analysis") or {})


def missing_report_item(s, p, cmap: Dict[Any, str]) -> Dict[str, Any]:
    """(2026-10-23) 리포트 행이 없는 완주 세션 → 리포트 목록용 '리포트 미생성' 행. id 는 None(상세 없음)."""
    la = session_analysis_marker(s)
    return {
        "id": None,
        "session_id": str(s.id),
        "user_id": str(s.user_id),
        "user_name": p.name or "익명",
        "user_email": p.email,
        "company_name": cmap.get(p.company_id, "미지정") if p.company_id else "미지정",
        "group_code": p.group_code or "-",
        "total_score": None,
        "scores": {},
        "summary": None,
        "top_competency": None,
        "bottom_competency": None,
        "created_at": s.updated_at or s.created_at,
        "is_human_edited": False,
        "edited_at": None,
        "edited_by": None,
        "report_missing": True,
        "analysis_status": la.get("status") or "analyzing",
        "fail_count": la.get("fail_count"),
        "error_id": la.get("error_id"),
    }


async def completed_sessions_without_report(db: AsyncSession, ctx: AdminContext, cmap: Dict[Any, str], *,
                                            company_id: Optional[UUID] = None, search: Optional[str] = None,
                                            ) -> List[Dict[str, Any]]:
    """리포트 행이 없는 완주 세션을 '리포트 미생성' 행으로. 세션 → 참가자 두 단계 조회(SQL 조인 없음).
    participants.id(GUID) 와 diagnosis_sessions.user_id(SQLModel UUID) 는 sqlite 에서 저장 형식이 달라 조인이 비므로
    (운영 Postgres 는 둘 다 uuid 라 무관) 값 바인딩으로 묶는다. 건수가 적어(실패 세션만) Python 필터로 충분하다."""
    sq = select(DiagnosisSession).where(
        DiagnosisSession.status == "completed",
        ~DiagnosisSession.id.in_(select(DiagnosisReport.session_id)),
    ).order_by(DiagnosisSession.updated_at.desc())
    sessions = (await db.execute(sq)).scalars().all()
    if not sessions:
        return []
    pr = await db.execute(select(Participant).where(Participant.id.in_({s.user_id for s in sessions})))
    by_id = {p.id: p for p in pr.scalars().all()}
    kw = (search or "").strip().lower()
    out: List[Dict[str, Any]] = []
    for s in sessions:
        p = by_id.get(s.user_id)
        if not p:
            continue
        if (not ctx.is_super_admin or ctx.is_acting) and p.company_id != ctx.company_id:   # 회사 격리(scope_query 와 같은 규칙, 마스터 대리 포함)
            continue
        if company_id and ctx.is_super_admin and p.company_id != company_id:
            continue
        if kw and kw not in (p.name or "").lower() and kw not in (p.email or "").lower():
            continue
        out.append(missing_report_item(s, p, cmap))
    return out


@router.get("/reports", response_model=PaginatedResponse)
async def list_reports(
    search: Optional[str] = Query(None, description="대상자 이름/이메일 검색어"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    company_id: Optional[UUID] = Query(None, description="Super Admin 전용 고객사 필터"),
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """리포트는 company 컬럼이 없으므로 participants 와 조인해 격리한다."""
    page, page_size = _paginate(page, page_size)

    base = select(DiagnosisReport, Participant).join(
        Participant, DiagnosisReport.user_id == Participant.id
    )
    base = ctx.scope_query(base, Participant.company_id)
    if company_id and ctx.is_super_admin:
        base = base.where(Participant.company_id == company_id)

    if search:
        kw = f"%{search.strip()}%"
        base = base.where(
            or_(Participant.name.ilike(kw), Participant.email.ilike(kw))
        )

    count_result = await db.execute(select(func.count()).select_from(base.subquery()))
    total = count_result.scalar() or 0

    result = await db.execute(
        base.order_by(DiagnosisReport.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = result.all()

    cmap = await _company_map(db)
    from diag_project.services.report_scale import legacy_note as _lnote   # (2026-12-10 P26-6) 옛 척도 리포트 한 줄 — 스위치가 켜진 서버에서만 값이 있다
    # (2026-10-23 파일럿 전 2) 리포트 행이 없는 완주 세션 — 종합 실패(degraded/failed)로 리포트가 안 만들어진
    #   리더가 목록에서 보이지 않던 문제. 1페이지 상단에 "리포트 미생성" 행으로 넣고 total 에도 더한다.
    missing_items: List[Dict[str, Any]] = []
    if page == 1:
        missing_items = await completed_sessions_without_report(
            db, ctx, cmap, company_id=company_id, search=search)
    items = [
        {
            "id": str(r.id),
            "session_id": str(r.session_id),
            "user_id": str(r.user_id),
            "user_name": p.name or "익명",
            "user_email": p.email,
            "company_name": cmap.get(p.company_id, "미지정") if p.company_id else "미지정",
            "group_code": p.group_code or "-",
            "total_score": r.total_score,
            "scores": r.scores or {},
            "summary": r.summary,
            "top_competency": r.top_competency,
            "bottom_competency": r.bottom_competency,
            "created_at": r.created_at,
            # 관리자 검수 여부 — 목록에서 교정 완료 건을 구분한다
            "is_human_edited": r.is_human_edited,
            "edited_at": r.edited_at,
            "edited_by": r.edited_by,
            **({"legacy_scale_note": _lnote(r.scores)} if _lnote(r.scores) else {}),
        }
        for r, p in rows
    ]
    items = missing_items + items
    total += len(missing_items)

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, (total + page_size - 1) // page_size),
    )


@router.get("/reports/{report_id}")
async def get_report_detail(
    report_id: UUID,
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """리포트 단건 상세 (관리자 교정 화면용).

    프론트 리포트 뷰어는 session_id 로 조회하지만, 어드민 목록에서는
    report_id 를 키로 다루므로 별도 엔드포인트를 둔다. 회사 격리 적용.
    """
    report = (
        await db.execute(select(DiagnosisReport).where(DiagnosisReport.id == report_id))
    ).scalars().first()
    if not report:
        raise HTTPException(status_code=404, detail="리포트를 찾을 수 없습니다.")

    participant = await db.get(Participant, report.user_id)
    ctx.assert_can_access_company(participant.company_id if participant else None)

    # 자가진단은 세션에 저장돼 있다
    session = await db.get(DiagnosisSession, report.session_id)

    # ⚠️ self_assessment_data 컬럼은 asked_subs 원장(대화 중 기록)과 자가진단
    #   제출분이 '함께' 담긴다. 컬럼 전체를 내보내면 (1) 원장 노이즈가 새고
    #   (2) 자가진단 미제출(건너뛰기) 세션도 dict 가 truthy 라, 프론트가
    #   report.self_assessment.scores 를 읽다 크래시한다(Object.entries(undefined)).
    #   → 제출의 증거인 scores 가 있을 때만, 제출분 4개 키로 좁혀 노출한다.
    _sad = session.self_assessment_data if session else None
    _self_eval = None
    if isinstance(_sad, dict) and _sad.get("scores"):
        _self_eval = {
            "scores": _sad.get("scores"),
            "strength_weakness_text": _sad.get("strength_weakness_text"),
            "self_average": _sad.get("self_average"),
            "submitted_at": _sad.get("submitted_at"),
        }

    saved = report.scores or {}
    # (2026-11-11) 확신도 가점 제거 — 고객 리포트와 같은 값으로 보여 준다(표시 전용, DB 는 그대로, 교정본은 건드리지 않는다).
    from diag_project.services.report_ledger import confidence_free_view
    _details_adm, _total_adm, _radar_adm = confidence_free_view(
        saved.get("details", {}), report.total_score, saved.get("radar_chart", {}),
        is_human_edited=bool(report.is_human_edited),
    )
    # (2026-12-10 P26-6) 5점 척도 리포트에만 새 이름표(내림)·사례의 구체성·척도 안내 — 고객 화면과 같은 값. 옛 리포트는 재계산 없이 그대로(스위치가 켜진 서버에서는 한 줄 표시).
    from diag_project.services import report_scale as _rscale
    _is_s5 = _rscale.is_scale5(saved)
    if _is_s5 and isinstance(_details_adm, dict):
        import copy as _copy
        _details_adm = _copy.deepcopy(_details_adm)
        _rscale.apply_scale5_labels(_details_adm)
    _legacy = _rscale.legacy_note(saved)
    return {
        "id": str(report.id),
        "session_id": str(report.session_id),
        "user_name": participant.name if participant else "알 수 없음",
        "user_email": participant.email if participant else None,
        "company_name": await _company_name(
            db, participant.company_id if participant else None
        ),
        "total_score": _total_adm,
        "summary": report.summary,
        "radar_chart": _radar_adm,
        "details": _details_adm,
        "top_keywords": saved.get("top_keywords", []),
        "blind_spot": saved.get("blind_spot"),
        "idp": saved.get("idp", []),
        # (2026-10-29) HR 개인별 추천 과정 화면용(저장돼 있던 값을 그대로)
        "archetype": saved.get("archetype"),
        "course_recommendation": saved.get("course_recommendation"),
        "created_at": report.created_at,
        # Human-in-the-Loop 상태
        "is_human_edited": report.is_human_edited,
        "edited_at": report.edited_at,
        "edited_by": report.edited_by,
        "has_ai_original": report.ai_original is not None,
        # 대상자가 대화 시작 전 스스로 매긴 평가 (메타인지 비교용)
        "self_assessment": _self_eval,
        **({"scale_info": _rscale.scale_block(_total_adm)} if _is_s5 else {}),
        **({"legacy_scale_note": _legacy} if _legacy else {}),
    }


@router.get("/reports/{report_id}/ai-original")
async def get_report_ai_original(
    report_id: UUID,
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """교정 전 AI 원본 스냅샷. 교정 결과와 나란히 비교할 때 사용한다."""
    report = (
        await db.execute(select(DiagnosisReport).where(DiagnosisReport.id == report_id))
    ).scalars().first()
    if not report:
        raise HTTPException(status_code=404, detail="리포트를 찾을 수 없습니다.")

    participant = await db.get(Participant, report.user_id)
    ctx.assert_can_access_company(participant.company_id if participant else None)

    if not report.ai_original:
        raise HTTPException(
            status_code=404, detail="이 리포트에는 저장된 AI 원본이 없습니다(교정 이력 없음)."
        )

    original = report.ai_original
    return {
        "summary": original.get("summary"),
        "details": (original.get("scores") or {}).get("details", {}),
        "snapshot_at": original.get("snapshot_at"),
    }


@router.get("/sessions/{session_id}/transcript")
async def get_session_transcript(
    session_id: UUID,
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """세션의 전체 턴(Turn-by-Turn) 대화 기록. 대화 원문 모달 뷰어용.

    회사 격리: 세션 소유자(participant)의 company_id 로 접근 권한을 확인한다.
    시스템 마커([CHAPTER_COMPLETE] 등)가 남아있을 수 있으나, 원문 보존을 위해
    그대로 반환하고 표시는 프론트가 담당한다(관리자 화면이라 노출 무방).
    """
    session = await db.get(DiagnosisSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")

    participant = await db.get(Participant, session.user_id)
    ctx.assert_can_access_company(participant.company_id if participant else None)

    msg_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    )
    messages = msg_result.scalars().all()
    # (2026-12-04 P24-1 라) 휴식 안내 뒤의 '계속' 버튼 입력은 대상자의 말이 아니라 선택 — kind·choice_label 을 달아 전문에서 선택으로 보이게 한다
    from diag_project.services.input_anomaly import annotate_choices
    _choices = annotate_choices(messages)

    return {
        "session_id": str(session_id),
        "user_name": participant.name if participant else "대상자",
        "status": session.status,
        "current_topic": session.current_topic,
        "messages": [
            {
                # user = 대상자, model = AI 코치
                "role": m.role,
                "content": m.content,
                "chapter": m.chapter,
                "created_at": m.created_at,
                **({"kind": "choice", "choice_label": _cl} if _cl else {}),
            }
            for m, _cl in zip(messages, _choices)
        ],
    }


# ===========================================================================
# 4. 집계 통계 API (하드코딩 Mock 대체)
# ===========================================================================
@router.get("/stats/overview")
async def stats_overview(
    company_id: Optional[UUID] = Query(None),
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """KPI 카드용 요약 지표 — 권한 범위에 따라 전사 또는 자사 기준으로 집계."""
    p_query = ctx.scope_query(select(Participant.id), Participant.company_id)
    if company_id and ctx.is_super_admin:
        p_query = p_query.where(Participant.company_id == company_id)
    p_ids = [row[0] for row in (await db.execute(p_query)).all()]

    if not p_ids:
        return {
            "scope": "all" if (ctx.is_super_admin and not ctx.is_acting) else "company",
            "total_participants": 0,
            "total_sessions": 0,
            "completed_sessions": 0,
            "in_progress_sessions": 0,
            "completion_rate": 0.0,
            "total_reports": 0,
            "average_score": 0.0,
            "total_companies": 0,
        }

    s_result = await db.execute(
        select(DiagnosisSession.status, func.count())
        .where(DiagnosisSession.user_id.in_(p_ids))
        .group_by(DiagnosisSession.status)
    )
    status_counts = {row[0]: row[1] for row in s_result.all()}
    total_sessions = sum(status_counts.values())
    completed = status_counts.get("completed", 0)

    r_result = await db.execute(
        select(func.count(DiagnosisReport.id), func.avg(DiagnosisReport.total_score))
        .where(DiagnosisReport.user_id.in_(p_ids))
    )
    total_reports, avg_score = r_result.one()
    # (2026-12-10 P26-6) 스위치(FM_SCALE5=1)가 켜져 있으면 평균은 새 척도 리포트만으로 — 리포트 수는 전부 센다. 꺼져 있으면 위 값 그대로.
    from diag_project.services import report_scale as _rscale
    _scale_meta: Dict[str, Any] = {}
    if _rscale.aggregate_scale():
        _all = (await db.execute(
            select(DiagnosisReport.total_score, DiagnosisReport.scores).where(DiagnosisReport.user_id.in_(p_ids))
        )).all()
        _s5 = [float(t) for t, sc in _all if t is not None and _rscale.is_scale5(sc)]
        avg_score = (sum(_s5) / len(_s5)) if _s5 else None
        _scale_meta = {"scale_meta": _rscale.split_counts(sc for _t, sc in _all)}

    total_companies = 0
    if ctx.is_super_admin and not ctx.is_acting:
        c_result = await db.execute(select(func.count(Company.id)))
        total_companies = c_result.scalar() or 0

    return {
        "scope": "all" if (ctx.is_super_admin and not ctx.is_acting) else "company",
        "total_participants": len(p_ids),
        "total_sessions": total_sessions,
        "completed_sessions": completed,
        "in_progress_sessions": status_counts.get("in_progress", 0),
        "completion_rate": round(completed / total_sessions * 100, 1) if total_sessions else 0.0,
        "total_reports": total_reports or 0,
        "average_score": round(float(avg_score), 2) if avg_score else 0.0,
        "total_companies": total_companies,
        **_scale_meta,
    }


@router.get("/stats/daily")
async def stats_daily(
    days: int = Query(7, ge=1, le=90, description="조회할 최근 일수(start·end 가 없을 때)"),
    company_id: Optional[UUID] = Query(None),
    start: Optional[date] = Query(None, description="(2026-10-29) 진단 기간 시작일. end 와 함께 주면 기간 내 추이"),
    end: Optional[date] = Query(None, description="진단 기간 종료일(포함). 최대 366일"),
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """최근 N일 일별 추이 (기존 CHART_DATA Mock 을 대체).

    날짜 집계는 DB 방언(Postgres/SQLite)에 따라 date 함수 동작이 달라
    이식성 문제가 생기므로, 기간 데이터를 가져와 파이썬에서 버킷팅한다.
    (진단 세션 규모상 전체 스캔 비용이 문제되지 않는다)
    """
    p_query = ctx.scope_query(select(Participant.id), Participant.company_id)
    if company_id and ctx.is_super_admin:
        p_query = p_query.where(Participant.company_id == company_id)
    p_ids = [row[0] for row in (await db.execute(p_query)).all()]

    if start and end:
        if start > end:
            raise HTTPException(status_code=400, detail="종료일이 시작일보다 빠릅니다.")
        days = min((end - start).days + 1, 367)
    else:
        today = datetime.now(timezone.utc).date()
        start = today - timedelta(days=days - 1)
    buckets = {
        (start + timedelta(days=i)): {"sessions": 0, "completed": 0}
        for i in range(days)
    }

    if p_ids:
        s_result = await db.execute(
            select(DiagnosisSession).where(DiagnosisSession.user_id.in_(p_ids))
        )
        for s in s_result.scalars().all():
            if not s.created_at:
                continue
            d = s.created_at.date()
            if d in buckets:
                buckets[d]["sessions"] += 1
                if s.status == "completed":
                    buckets[d]["completed"] += 1

    out, cum = [], 0
    for d, v in sorted(buckets.items()):
        cum += v["completed"]
        out.append({
            "date": d.isoformat(),
            "name": d.strftime("%m/%d"),
            "진단참여": v["sessions"],
            "진단완료": v["completed"],
            # (2026-10-29) 기간 내 누적 완료(진단 기간 추이 차트용)
            "누적완료": cum,
        })
    return out


@router.get("/stats/competencies")
async def stats_competencies(
    company_id: Optional[UUID] = Query(None),
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """역량별 평균 점수 + 상관관계 (레이더/네트워크 Mock 대체)."""
    base = select(DiagnosisReport, Participant).join(
        Participant, DiagnosisReport.user_id == Participant.id
    )
    base = ctx.scope_query(base, Participant.company_id)
    if company_id and ctx.is_super_admin:
        base = base.where(Participant.company_id == company_id)

    rows = (await db.execute(base)).all()
    # (2026-12-10 P26-6) 스위치(FM_SCALE5=1)가 켜져 있으면 평균·분포·상관·인식 차이는 새 척도 리포트만으로 계산한다. 꺼져 있으면 종전 그대로(전부).
    from diag_project.services import report_scale as _rscale
    _scale_meta: Dict[str, Any] = {}
    if _rscale.aggregate_scale():
        _scale_meta = {"scale_meta": _rscale.split_counts(r.scores for r, _p in rows)}
        rows = [(r, _p) for r, _p in rows if _rscale.is_scale5(r.scores)]

    sums: Dict[str, float] = defaultdict(float)
    counts: Dict[str, int] = defaultdict(int)
    total_scores: List[float] = []
    keyword_freq: Dict[str, int] = defaultdict(int)
    # 상관계수 계산용: 역량명 → 참여자별 점수 벡터
    series: Dict[str, List[float]] = defaultdict(list)
    # 전사 아코디언용 누적기: 역량 → 세부지표/산출근거/분포/발췌
    sub_scores_acc: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    breakdown_acc: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    distribution_acc: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    strength_samples: Dict[str, List[str]] = defaultdict(list)
    growth_samples: Dict[str, List[str]] = defaultdict(list)

    for report, _p in rows:
        if report.total_score:
            total_scores.append(float(report.total_score))

        # 리포트의 scores JSON 은 {radar_chart, details, top_keywords} 구조.
        # 역량 점수는 radar_chart 에 들어 있고, 구버전은 최상위에 평평하게 있다.
        saved = report.scores or {}
        radar = saved.get("radar_chart") or {
            k: v for k, v in saved.items()
            if k not in ("radar_chart", "details", "top_keywords") and isinstance(v, (int, float))
        }

        for comp, score in (radar or {}).items():
            try:
                value = float(score)
            except (TypeError, ValueError):
                continue
            sums[comp] += value
            counts[comp] += 1
            series[comp].append(value)

        # 실제 리포트에서 추출된 핵심 키워드 빈도 (조직 DNA 키워드의 근거)
        # 평가 방법론 용어(STAR/BEI 등)는 조직의 특성이 아니므로 걸러낸다.
        for kw in saved.get("top_keywords") or []:
            word = kw.get("keyword") if isinstance(kw, dict) else kw
            if _is_valid_keyword(word):
                keyword_freq[str(word).strip()] += 1

        # ── 역량별 세부 지표 집계 (전사 단위 아코디언용) ──
        for comp, block in (saved.get("details") or {}).items():
            if not isinstance(block, dict):
                continue

            # 세부 역량(sub_scores) 평균
            for sub_name, sub_score in (block.get("sub_scores") or {}).items():
                try:
                    sub_scores_acc[comp][str(sub_name)].append(float(sub_score))
                except (TypeError, ValueError):
                    continue

            # 점수 산출 근거(score_breakdown) 평균
            for field, value in (block.get("score_breakdown") or {}).items():
                try:
                    breakdown_acc[comp][str(field)].append(float(value))
                except (TypeError, ValueError):
                    continue

            # 점수 분포 (상/중/하 인원)
            try:
                comp_score = float(block.get("score"))
            except (TypeError, ValueError):
                comp_score = None
            if comp_score is not None:
                bucket = "high" if comp_score >= 4.0 else ("low" if comp_score < 3.0 else "mid")
                distribution_acc[comp][bucket] += 1

            # 강점·개선점은 개인별 자유 서술이라 '평균'을 낼 수 없다.
            # 대신 익명 발췌를 모아 조직 차원의 경향을 읽을 수 있게 한다.
            sp = (block.get("strength_point") or "").strip()
            gp = (block.get("growth_point") or "").strip()
            if sp:
                strength_samples[comp].append(sp)
            if gp:
                growth_samples[comp].append(gp)

    competencies = []
    for comp in sorted(sums.keys()):
        sub_avg = {
            name: _avg(values)
            for name, values in sorted(sub_scores_acc.get(comp, {}).items())
        }
        bd = breakdown_acc.get(comp, {})
        dist = distribution_acc.get(comp, {})
        competencies.append({
            "competency": comp,
            "average": round(sums[comp] / counts[comp], 2),
            "sample_size": counts[comp],
            # 전사 평균 세부 역량 (스파이더 차트 + 막대)
            "sub_scores": sub_avg,
            # 전사 평균 점수 산출 근거
            "score_breakdown": {
                "rubric_base": _avg(bd.get("rubric_base", [])),
                "star_depth_bonus": _avg(bd.get("star_depth_bonus", [])),
                "confidence_adj": _avg(bd.get("confidence_adj", [])),
                "final": _avg(bd.get("final", [])),
            },
            # 점수 분포: 4.0 이상 / 3.0~3.9 / 3.0 미만
            "distribution": {
                "high": dist.get("high", 0),
                "mid": dist.get("mid", 0),
                "low": dist.get("low", 0),
            },
            # 익명 발췌 (최대 3건). 평균 낼 수 없는 서술형의 대안.
            "strength_samples": strength_samples.get(comp, [])[:3],
            "growth_samples": growth_samples.get(comp, [])[:3],
        })

    # ── 인식의 차이(Gap Analysis): 자가진단 평균 vs AI 분석 평균 ──
    # 리포트가 있는 세션 중 '자가진단을 제출한' 건만 대상으로 한다.
    # (미제출 건을 0점으로 섞으면 갭이 왜곡되므로 표본에서 제외)
    session_ids = [r.session_id for r, _p in rows]
    self_sums: Dict[str, float] = defaultdict(float)
    self_counts: Dict[str, int] = defaultdict(int)
    self_averages: List[float] = []
    ai_averages_paired: List[float] = []

    if session_ids:
        s_rows = (
            await db.execute(
                select(DiagnosisSession).where(DiagnosisSession.id.in_(session_ids))
            )
        ).scalars().all()
        self_by_session = {
            s.id: s.self_assessment_data for s in s_rows if s.self_assessment_data
        }

        for report, _p in rows:
            sa = self_by_session.get(report.session_id)
            if not sa:
                continue
            sa_scores = sa.get("scores") or {}
            if not sa_scores:
                continue

            for comp, value in sa_scores.items():
                try:
                    self_sums[comp] += float(value)
                    self_counts[comp] += 1
                except (TypeError, ValueError):
                    continue

            # 동일 인물의 자가 평균 ↔ AI 총점을 쌍으로 모아야 갭이 의미를 갖는다
            try:
                self_averages.append(float(sa.get("self_average") or 0))
                ai_averages_paired.append(float(report.total_score or 0))
            except (TypeError, ValueError):
                continue

    self_avg = round(sum(self_averages) / len(self_averages), 2) if self_averages else 0.0
    ai_avg_paired = (
        round(sum(ai_averages_paired) / len(ai_averages_paired), 2)
        if ai_averages_paired else 0.0
    )

    gap_by_competency = []
    for comp in sorted(set(list(sums.keys()) + list(self_sums.keys()))):
        ai_value = round(sums[comp] / counts[comp], 2) if counts[comp] else None
        self_value = (
            round(self_sums[comp] / self_counts[comp], 2) if self_counts[comp] else None
        )
        gap_by_competency.append({
            "competency": comp,
            "ai_score": ai_value,
            "self_score": self_value,
            # 양수 = 실제보다 자신을 높게 평가(과대 인식)
            "gap": round(self_value - ai_value, 2)
            if (ai_value is not None and self_value is not None) else None,
        })

    return {
        "participants_count": len(rows),
        "total_average": round(sum(total_scores) / len(total_scores), 2) if total_scores else 0.0,
        "competencies": competencies,
        "correlations": _correlation_matrix(series),
        "keywords": [
            {"keyword": k, "count": v}
            for k, v in sorted(keyword_freq.items(), key=lambda x: -x[1])[:12]
            if v > 0
        ],
        "gap_analysis": {
            # 자가진단을 제출한 표본 수. 0 이면 프론트는 '데이터 없음'을 표시한다.
            "sample_size": len(self_averages),
            "self_average": self_avg,
            "ai_average": ai_avg_paired,
            "gap": round(self_avg - ai_avg_paired, 2) if self_averages else 0.0,
            "by_competency": gap_by_competency,
        },
        **_scale_meta,
    }


# ===========================================================================
# 5. 고객사 관리 (Super Admin 전용)
# ===========================================================================
@router.get("/companies")
async def list_companies(
    ctx: AdminContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    """전 고객사 목록 + 고객사별 참여자/세션 규모."""
    companies = (await db.execute(select(Company).order_by(Company.name))).scalars().all()

    p_rows = (
        await db.execute(
            select(Participant.company_id, func.count(Participant.id)).group_by(
                Participant.company_id
            )
        )
    ).all()
    p_counts = {row[0]: row[1] for row in p_rows}
    # (2026-10-29) 준비 상태 표시용: 고객사별 사용 중인 조직 코드 수
    from diag_project.models.org_unit import OrgUnit
    o_counts = dict((await db.execute(
        select(OrgUnit.company_id, func.count(OrgUnit.id)).where(OrgUnit.is_active.is_(True)).group_by(OrgUnit.company_id)
    )).all())

    return [
        {
            "id": str(c.id),
            "name": c.name,
            "code": c.code,
            "contact_email": c.contact_email,
            "is_active": c.is_active,
            "llm_provider": c.llm_provider,
            "org_prefix": c.org_prefix,
            "diagnosis_start": c.diagnosis_start,
            "diagnosis_end": c.diagnosis_end,
            "org_unit_count": int(o_counts.get(c.id, 0)),
            "participant_count": p_counts.get(c.id, 0),
            "created_at": c.created_at,
        }
        for c in companies
    ]


@router.post("/companies", status_code=status.HTTP_201_CREATED)
async def create_company(
    body: CompanyCreateRequest,
    ctx: AdminContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    # 결정2: 코드는 저장 시 정규화(strip+upper) — 로그인 입력도 동일 정규화하므로
    #   대소문자·공백 편차로 매칭이 갈리지 않게 한다.
    _code = (body.code or "").strip().upper()
    if not _code:
        raise HTTPException(status_code=400, detail="고객사 코드는 비울 수 없습니다.")
    exists = (
        await db.execute(select(Company).where(Company.code == _code))
    ).scalars().first()
    if exists:
        raise HTTPException(status_code=409, detail="이미 존재하는 고객사 코드입니다.")

    try:
        from diag_project.llm_provider import normalize_company_provider
        _llm_provider = normalize_company_provider(body.llm_provider) or "claude"   # (2026-10-29) 비우면 claude
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    company = Company(
        name=body.name.strip(),
        code=_code,
        contact_email=body.contact_email,
        llm_provider=_llm_provider,
    )
    db.add(company)
    await db.commit()
    await db.refresh(company)
    return {"id": str(company.id), "name": company.name, "code": company.code,
            "llm_provider": company.llm_provider}


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_admin_user(
    body: AdminCreateRequest,
    ctx: AdminContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    """관리자 계정 발급 — 운영자(Super Admin) 전용.

    require_super_admin 의존성이 role 을 검증하므로, client_admin 토큰으로는
    이 엔드포인트에 도달할 수 없다(403).

    비밀번호를 생략하면 서버가 안전한 임시 비밀번호를 생성해 응답에 1회만
    담아 돌려준다. DB 에는 bcrypt 해시만 남으므로 이후 재조회는 불가능하며,
    운영자는 이 값을 담당자에게 전달한 뒤 변경을 안내해야 한다.
    """
    if body.role not in (UserRole.SUPER_ADMIN.value, UserRole.CLIENT_ADMIN.value):
        raise HTTPException(status_code=400, detail="허용되지 않는 role 입니다.")
    if body.role == UserRole.CLIENT_ADMIN.value and not body.company_id:
        raise HTTPException(
            status_code=400, detail="client_admin 은 소속 고객사(company_id)가 필요합니다."
        )

    email = body.email.strip().lower()
    exists = (
        await db.execute(select(AdminUser).where(AdminUser.email == email))
    ).scalars().first()
    if exists:
        raise HTTPException(status_code=409, detail="이미 등록된 이메일입니다.")

    company = None
    if body.company_id:
        try:
            company_uuid = UUID(body.company_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="company_id 형식이 올바르지 않습니다.")
        company = (
            await db.execute(select(Company).where(Company.id == company_uuid))
        ).scalars().first()
        if not company:
            raise HTTPException(status_code=404, detail="존재하지 않는 고객사입니다.")

    # 비밀번호 미지정 → 서버 생성 (평문은 이 응답에만 존재)
    generated = None
    if body.password:
        if len(body.password) < 8:
            raise HTTPException(status_code=400, detail="비밀번호는 8자 이상이어야 합니다.")
        raw_password = body.password
    else:
        raw_password = generate_temp_password()
        generated = raw_password

    admin = AdminUser(
        email=email,
        name=body.name,
        role=body.role,
        password_hash=hash_password(raw_password),
        company_id=company.id if company else None,
    )
    db.add(admin)
    await db.commit()
    await db.refresh(admin)

    return {
        "id": str(admin.id),
        "email": admin.email,
        "name": admin.name,
        "role": admin.role,
        "company_id": str(admin.company_id) if admin.company_id else None,
        "company_name": company.name if company else None,
        # 자동 생성한 경우에만 채워진다. 화면에서 1회 노출 후 다시 볼 수 없다.
        "generated_password": generated,
    }


# 하위 호환: 이전 경로(/admins)로 들어오는 호출도 동일하게 처리한다.
@router.post("/admins", status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_admin_legacy(
    body: AdminCreateRequest,
    ctx: AdminContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    return await create_admin_user(body, ctx, db)


@router.get("/users")
async def list_admin_users(
    company_id: Optional[UUID] = Query(None),
    ctx: AdminContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    """발급된 관리자 계정 목록 (운영자 전용). 비밀번호는 어떤 형태로도 반환하지 않는다."""
    query = select(AdminUser)
    if company_id:
        query = query.where(AdminUser.company_id == company_id)

    admins = (await db.execute(query.order_by(AdminUser.created_at.desc()))).scalars().all()
    cmap = await _company_map(db)

    return [
        {
            "id": str(a.id),
            "email": a.email,
            "name": a.name,
            "role": a.role,
            "company_id": str(a.company_id) if a.company_id else None,
            "company_name": cmap.get(a.company_id) if a.company_id else None,
            "is_active": a.is_active,
            "last_login_at": a.last_login_at,
            "created_at": a.created_at,
        }
        for a in admins
    ]


@router.post("/companies/sync-participants")
async def sync_participants_company(
    ctx: AdminContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    """기존 참여자의 group_code 를 companies.code 와 대조해 company_id 를 채운다.

    RBAC 도입 이전에 쌓인 데이터에는 company_id 가 비어 있어, Client Admin
    화면에서 보이지 않는다. 운영자가 1회 실행해 소급 매핑하기 위한 유틸.
    """
    companies = (await db.execute(select(Company))).scalars().all()
    code_map = {c.code: c.id for c in companies}

    participants = (
        await db.execute(select(Participant).where(Participant.company_id.is_(None)))
    ).scalars().all()

    updated = 0
    for p in participants:
        cid = code_map.get(p.group_code)
        if cid:
            p.company_id = cid
            db.add(p)
            updated += 1

    if updated:
        await db.commit()

    return {"scanned": len(participants), "updated": updated}


# ===========================================================================
# 6. 엑셀 내보내기 (권한 범위 내 데이터만)
# ===========================================================================
@router.get("/export_excel")
async def export_diagnosis_data(
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    base = select(DiagnosisSession, Participant).join(
        Participant, DiagnosisSession.user_id == Participant.id
    )
    base = ctx.scope_query(base, Participant.company_id)
    rows = (await db.execute(base.order_by(DiagnosisSession.created_at.desc()))).all()

    cmap = await _company_map(db)
    export_list = [
        {
            "Session ID": str(s.id),
            "Date": s.created_at.strftime("%Y-%m-%d %H:%M") if s.created_at else "-",
            "Company": cmap.get(p.company_id, "미지정") if p.company_id else "미지정",
            "User Name": p.name or "Unknown",
            "Email": p.email,
            "Group Code": p.group_code or "-",
            "Coach ID": str(s.coach_id),
            "Status": s.status,
        }
        for s, p in rows
    ]

    df = pd.DataFrame(export_list)
    stream = io.BytesIO()
    with pd.ExcelWriter(stream, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Diagnosis_Logs")
    stream.seek(0)

    filename = f"diagnosis_export_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
