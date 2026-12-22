import copy
import time
import uuid
import json
import logging
from diag_project.services.participant_auth import Caller, get_caller, assert_can_access_participant, assert_can_access_session  # (2026-10-29 보안) 참여자 API 소유자 확인
from diag_project.services.case_match import late_owner_note, owner_label
from diag_project.services.episode_context import build_episode_index   # (2026-11-06 P6) 사례 단위 게이트 입력
from datetime import datetime
from typing import List, Dict, Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from pydantic import BaseModel

from diag_project.database import get_db
from diag_project.models.diagnosis_report import DiagnosisReport
from diag_project.models.diagnosis_session import DiagnosisSession, ChatMessage
from diag_project.models.participant import Participant
from diag_project.models.coach_persona import CoachPersona
from diag_project.models.event import Event
from diag_project.data.competencies import COMPETENCY_FRAMEWORK
from diag_project.llm_service import GeminiService
from diag_project.services.auth import AdminContext, get_current_admin, require_super_admin
from diag_project.services import analysis_progress

logger = logging.getLogger(__name__)


def _build_asked_subcompetencies(store: dict) -> Dict[str, set]:
    """T1/T2(§1-2): asked 원장을 '영속 store'(session.self_assessment_data
    ["asked_subs"])에서만 읽는다 — 대화 제어와 분석이 동일 소스를 본다.

    백엔드가 LLM 호출 이전에 결정론적으로 기록한 타겟이 유일 기준.
    텍스트 스캔/Event 태깅에 의존하지 않는다(유령·불일치 방지).
    """
    asked_map = ((store or {}).get("asked_subs") or {})
    asked: Dict[str, set] = {}
    for ck, cv in COMPETENCY_FRAMEWORK.items():
        if ck == "supplementary":
            continue
        subs = {ind["name"] for ind in cv.get("indicators", {}).values()}
        recorded = set(asked_map.get(ck) or [])
        asked[ck] = {s for s in recorded if s in subs}
    return asked


def _build_store_meta(store: dict) -> Dict[str, Any]:
    """(2026-11-04 BEI) 리포트 후처리(report_ledger)가 읽는 원장 메타. 챕터별 커버리지 요약 + 원본 키 일부."""
    from diag_project.services.bei_engine import coverage_summary
    store = store or {}
    coverage: Dict[str, Any] = {}
    for ck, cv in COMPETENCY_FRAMEWORK.items():
        if ck == "supplementary":
            continue
        subs = [ind["name"] for ind in cv.get("indicators", {}).values()]
        coverage[ck] = coverage_summary(store, ck, subs)
    meta: Dict[str, Any] = {"coverage": coverage}
    for k in ("covered", "weak", "sweep_asked", "unconfirmed", "no_case_subs", "repeat_subs", "anchored_subs", "episodes"):
        if store.get(k):
            meta[k] = store.get(k)
    return meta


def resolve_completion_status(completed_count: int) -> str:
    """V-6/조정3: analyze 시 세션 상태 — 3종만. 완주(5)면 'completed', 미완주면
    'in_progress'(재개 대상). 'completed_insufficient'·'incomplete' 는 만들지
    않는다. 'aborted_disengaged' 는 이탈 경로에서만 설정된다(여기 아님).
    """
    return "completed" if completed_count >= 5 else "in_progress"


def _build_chapter_transcripts(
    messages: list, events: list, episodes: list | None = None
) -> Dict[str, str]:
    """역량(챕터)별로 대화·사건을 결정론적으로 분리 (Map-Reduce 의 Map 입력).

    - ChatMessage.chapter 가 None 인 메시지(라포·INTRO 등 첫 START_CHAPTER
      이전 사담)는 자동 제외 → 채점 노이즈 차단.
    - LLM 분류(환각 위험) 대신, DB 의 chapter 태그로 100% 정확히 필터링.
    - 각 챕터에 수집된 Event(STAR·mapped_subcompetency)도 함께 묶어 근거 강화.
    """
    transcripts: Dict[str, str] = {}
    # (2026-12-22 P31-2 B-1) 5점 척도 — 사례 줄의 하위역량 표지에 그 사례를 연 하위역량을 늘 넣는다(사례 색인의 opener_sub). 꺼져 있으면 종전 표지 그대로
    from diag_project.services.scoring import scale5_on as _s5_on_t
    _openers = {str(x.get("id")): x.get("opener_sub") for x in (episodes or [])} if _s5_on_t() else None
    for key in COMPETENCY_FRAMEWORK.keys():
        if key == "supplementary":
            continue
        chap_msgs = [m for m in messages if getattr(m, "chapter", None) == key]
        lines = [
            f"{'리더' if m.role == 'user' else '코치'}: {m.content}"
            for m in chap_msgs
            if m.content
        ]

        chap_events = [e for e in events if getattr(e, "chapter", None) == key]
        ev_lines = []
        for e in chap_events:
            parts = []
            _label = e.mapped_subcompetency if _openers is None else owner_label(e.mapped_subcompetency, _openers.get(str(getattr(e, "id", ""))))
            if _label:
                parts.append(f"하위역량={_label}")
            if e.summary:
                parts.append(f"요약={e.summary}")
            if e.core_action:
                parts.append(f"핵심행동={e.core_action}")
            if e.result:
                parts.append(f"결과={e.result}")
            if parts:
                ev_lines.append("  - " + " | ".join(parts))

        body = "\n".join(lines)
        if ev_lines:
            body += "\n\n[수집된 핵심 사건]\n" + "\n".join(ev_lines)
        body += late_owner_note(episodes, key)      # (P29-2 A-3) 늦게 떠올린 답으로 연 사례가 있을 때만 한 덩어리 붙는다
        transcripts[key] = body.strip() or "이 영역에 대한 대화 기록이 없습니다."
    return transcripts

async def load_analysis_inputs(db: AsyncSession, session) -> Dict[str, Any]:
    """analyze·챕터 사전분석(prewarm)·ETA 가 '같은 입력'을 쓰도록 한 곳에서 만든다
    (입력이 같아야 캐시 키가 같다). DB 는 읽기만 한다.

    반환: history([{role, parts, chapter}]), chapter_transcripts, asked_subs,
          role_summary.
    """
    sid = session.id
    messages = (await db.execute(
        select(ChatMessage).where(ChatMessage.session_id == sid)
        .order_by(ChatMessage.created_at.asc()))).scalars().all()
    events = (await db.execute(
        select(Event).where(Event.session_id == sid)
        .order_by(Event.sequence_num.asc()))).scalars().all()
    store = session.self_assessment_data or {}
    episodes = build_episode_index(messages, events, store)
    return {
        # chapter: A-2 — 대역량별 '전체 로그'를 그 챕터 끝까지로 자르는 데 쓴다.
        #   instruction: G — 챕터 앵커 전달 판정(COMPETENCY_ALIGN 포함).
        "history": [{"role": m.role, "parts": m.content,
                     "chapter": getattr(m, "chapter", None),
                     "instruction": getattr(m, "instruction_used", None)}
                    for m in messages],
        # Map-Reduce: 역량별로 대화·사건을 결정론적으로 분리해 주입.
        #  - 통짜 컨텍스트 주입(절단/날조) 방지, 라포 사담(chapter=None) 제외.
        "chapter_transcripts": _build_chapter_transcripts(messages, events, episodes),
        # 🔒 T1/T2: asked 원장을 영속 store(대화 제어와 동일 소스)에서 읽는다.
        "asked_subs": _build_asked_subcompetencies(store),
        # 2026-09-17: 온보딩 담당 업무 맥락(참고 플래그용, 점수 무관)
        "role_summary": (store.get("participant_context") or {}).get(
            "role_summary"),
        # (2026-11-04 BEI) 대화 원장 메타 — 사례 미확인 세 갈래(no_case / not_explored / gate_dropped)의 근거.
        #   coverage[챕터] = bei_engine.coverage_summary(covered·sweep_asked·unconfirmed·not_explored·사례 수·리더 턴·예산)
        "store_meta": _build_store_meta(store),
        # (2026-11-06 P6) 사례 색인 — Event 1건 = 사례 1건, 그 구간의 리더 발화(event_id 태깅). 게이트가 인용 대신 사례 전체를 본다.
        "episodes": episodes,
    }


router = APIRouter(
    tags=["Reports"],
)


# ==========================================================================
# Human-in-the-Loop: 관리자 교정 스키마
# ==========================================================================
class ReasoningStepEdit(BaseModel):
    """STAR 단계별 교정. description 만 수정 대상이며,
    evidence(원문 발췌)는 '리더의 실제 발화'이므로 교정 대상에서 제외한다."""
    description: Optional[str] = None


class CompetencyEdit(BaseModel):
    comment: Optional[str] = None            # 코치 피드백
    strength_point: Optional[str] = None
    growth_point: Optional[str] = None
    gap_analysis: Optional[str] = None
    # 키: "1_situation" | "2_action" | "3_result"
    reasoning_process: Optional[Dict[str, ReasoningStepEdit]] = None


class ReportUpdateRequest(BaseModel):
    """부분 갱신(PATCH 시맨틱)을 따른다.

    None 인 필드는 '변경 없음'으로 간주하고 기존 값을 유지한다.
    전체 치환이 아니므로 관리자가 특정 문단만 고쳐도 나머지가 날아가지 않는다.
    """
    summary: Optional[str] = None
    blind_spot: Optional[str] = None
    details: Optional[Dict[str, CompetencyEdit]] = None


# --------------------------------------------------------------------------
# [신규] 관리자용 전체 리포트 목록 조회 (GET /)
# --------------------------------------------------------------------------
@router.get("/")
async def get_all_reports(db: AsyncSession = Depends(get_db),
                          ctx: AdminContext = Depends(require_super_admin)):
    # (2026-10-29 보안) 인증 없이 전 리포트를 내주던 경로 → 마스터 전용
    # 1. 전체 리포트 최신순 조회
    report_query = select(DiagnosisReport).order_by(DiagnosisReport.created_at.desc())
    report_res = await db.execute(report_query)
    reports = report_res.scalars().all()

    # 2. 매핑을 위한 사용자 정보 전체 조회
    user_query = select(Participant)
    user_res = await db.execute(user_query)
    users = {str(u.id): u.name for u in user_res.scalars().all()}

    response_data = []
    for r in reports:
        response_data.append({
            "id": str(r.id),
            "session_id": str(r.session_id),
            "user_name": users.get(str(r.user_id), "알 수 없음"),
            "total_score": round(r.total_score, 2),
            "summary": r.summary,
            "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else ""
        })
    return response_data

# --------------------------------------------------------------------------
# [0] 분석 진행 상태 (GET /{session_id}/progress) — item6
# --------------------------------------------------------------------------
REPORT_FAIL_LIMIT = 3


def next_analysis_marker(prev: dict | None, error_competencies) -> dict:
    """(2026-10-22 P0) 분석 오염 마커 전이. fail_count 누적, REPORT_FAIL_LIMIT 회째부터 status=failed + error_id.
    error_id 는 로그·/admin/alerts·프론트 안내에 같이 찍혀 대조용."""
    import uuid as _uuid
    prev = dict(prev or {})
    n = int(prev.get("fail_count") or 0) + 1
    stage = ",".join(error_competencies) if isinstance(error_competencies, (list, tuple)) else str(error_competencies or "unknown")
    out = {"status": "degraded", "error_competencies": error_competencies, "stage": stage,
           "fail_count": n, "at": datetime.now().isoformat()}
    if n >= REPORT_FAIL_LIMIT:
        out["status"] = "failed"
        out["error_id"] = prev.get("error_id") or _uuid.uuid4().hex[:12]
    return out


def reset_analysis_marker(prev: dict | None, by: str) -> dict:
    """(2026-10-23 파일럿 전 2) 관리자 재분석: degraded/failed 마커를 초기화한다.
    fail_count 를 0 으로 되돌려 다음 실패가 1회차부터 다시 세어지게 하고, 누가 언제 초기화했는지와
    직전 마커(error_id·fail_count)를 남겨 /admin/alerts·로그와 대조할 수 있게 한다."""
    prev = dict(prev or {})
    return {
        "status": "reset", "at": datetime.now().isoformat(), "by": by, "fail_count": 0,
        "prev_status": prev.get("status"), "prev_fail_count": int(prev.get("fail_count") or 0),
        "prev_error_id": prev.get("error_id"),
    }


@router.get("/{session_id}/progress")
async def get_analysis_progress(session_id: str, caller: Caller = Depends(get_caller),
                                db: AsyncSession = Depends(get_db)):
    """analyze 진행 상태 {stage, done, total, label, started_at, elapsed_s}.

    프로세스 메모리 상태라 DB 를 읽지 않는다(2초 폴링 부담 없음). 분석이 시작된
    적 없거나 서버가 재시작됐으면 404 — 프론트는 리포트 폴링으로 폴백한다.
    """
    await assert_can_access_session(caller, session_id, db)
    try:
        uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid UUID format")
    snap = analysis_progress.get(session_id)
    if snap is None:
        raise HTTPException(status_code=404, detail="No analysis in progress")
    return snap


# --------------------------------------------------------------------------
# [0-b] 리포트 준비 예상 시간 (GET /{session_id}/estimate) — A-4
# --------------------------------------------------------------------------
@router.get("/{session_id}/estimate")
async def get_analysis_estimate(session_id: str,
                                db: AsyncSession = Depends(get_db), caller: Caller = Depends(get_caller)):
    """완료 시 analyze 가 얼마나 걸릴지: 챕터 사전분석 캐시 상태로 계산(읽기 전용).

    {cached_chapters, remaining_chapters, inflight_chapters, eta_seconds,
     eta_label, chapters:[{key, name, cached, inflight}]}
    """
    await assert_can_access_session(caller, session_id, db)
    try:
        target_uuid = uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid UUID format")
    session = await db.get(DiagnosisSession, target_uuid)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    from diag_project.llm_service import (
        GeminiService, _get_competency_keys, _get_key_to_korean_map,
    )
    from diag_project.services import report_prewarm
    inp = await load_analysis_inputs(db, session)
    names = _get_key_to_korean_map()
    inflight = report_prewarm.inflight_elapsed(str(target_uuid))
    chapters = []
    for k in _get_competency_keys():
        cached = GeminiService.chapter_deep_cached(
            inp["history"], inp["chapter_transcripts"], inp["asked_subs"], k,
            provider=session.llm_provider)
        chapters.append({"key": k, "name": names.get(k, k), "cached": cached,
                         "inflight": (not cached) and k in inflight})
    n_cached = sum(1 for c in chapters if c["cached"])
    n_inflight = sum(1 for c in chapters if c["inflight"])
    remaining = len(chapters) - n_cached - n_inflight
    eta = report_prewarm.estimate_seconds(
        remaining, [inflight[c["key"]] for c in chapters if c["inflight"]])
    return {
        "cached_chapters": n_cached,
        "remaining_chapters": len(chapters) - n_cached,
        "inflight_chapters": n_inflight,
        "eta_seconds": eta,
        "eta_label": report_prewarm._label(eta),
        "chapters": chapters,
    }


# --------------------------------------------------------------------------
# [1] 개별 결과 조회 (GET /{session_id}) - 프론트엔드 호출용
# --------------------------------------------------------------------------
@router.post("/{session_id}/view-session")
async def exchange_view_token(session_id: str, db: AsyncSession = Depends(get_db), caller: Caller = Depends(get_caller)):
    """(2026-11-06 P5) '고객 화면 보기' 1회용 토큰(Authorization: Bearer <vt>) → 세션 전용 열람 토큰(30분).
    1회용 토큰은 get_caller 가 jti 를 소진했으므로 두 번째 호출은 401. 다른 세션으로는 403. 토큰 값은 로그에 남기지 않는다."""
    from diag_project.services.report_view_token import TYP_VIEW, create_viewer_token
    if caller.view_kind != TYP_VIEW:
        raise HTTPException(status_code=403, detail="열람 링크로만 열 수 있습니다.")
    session = await assert_can_access_session(caller, session_id, db)
    token, ttl = create_viewer_token(session.id, session.user_id, "view")
    logger.info("👁 열람 토큰 교환: session=%s", session_id)
    return {"viewer_token": token, "expires_in": ttl, "session_id": str(session.id)}


@router.get("/{session_id}")
async def get_report(session_id: str, db: AsyncSession = Depends(get_db), caller: Caller = Depends(get_caller)):
    await assert_can_access_session(caller, session_id, db)
    try:
        target_uuid = uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid UUID format")

    query = select(DiagnosisReport).where(DiagnosisReport.session_id == target_uuid)
    result = await db.execute(query)
    report = result.scalars().first()

    if not report:
        # B: 리포트 부재의 두 상황을 구분한다.
        #   · 분석 중  → 기다리면 나옴 (프론트: 계속 폴링)
        #   · degraded → 기다려도 안 나옴 (프론트: 폴링 중단, 재시도 필요)
        #   세션의 last_analysis 마커를 404 body 에 실어 프론트가 분기하게 한다.
        _sess = await db.get(DiagnosisSession, target_uuid)
        _la = ((getattr(_sess, "self_assessment_data", None) or {})
               .get("last_analysis") or {}) if _sess else {}
        _status = _la.get("status")  # "degraded" | "failed"(2026-10-22, 3회 실패 확정) | None(분석 중)
        raise HTTPException(
            status_code=404,
            detail={
                "message": "Report not ready",
                "analysis_status": _status or "analyzing",
                "reason": _la.get("error_competencies"),
                "error_id": _la.get("error_id"),
                "fail_count": _la.get("fail_count"),
                # 원장 보존 → 재시도 실패해도 이어하기 가능
                "resumable": True,
            })

    coach_name = "AI Coach"
    user_name = "Leader"
    # H6: 리포트 상단 '응답자 정보'는 실제 참가자·고객사 데이터만 쓴다(프론트의
    #   하드코딩 소속/부서/직급 제거). 없는 항목은 None → 프론트가 칸을 숨긴다.
    participant_info = {
        "name": None, "email": None, "group_code": None, "company_name": None,
    }

    _org_unit_id = None   # (2026-10-29) 조직 비교(본부·팀)용 소속
    session_res = await db.get(DiagnosisSession, target_uuid)
    if session_res:
        user = await db.get(Participant, session_res.user_id)
        if user:
            _org_unit_id = getattr(user, "org_unit_id", None)
            user_name = user.name or user_name
            participant_info["name"] = user.name
            participant_info["email"] = user.email
            participant_info["group_code"] = user.group_code
            if user.company_id:
                from diag_project.models.company import Company
                _company = await db.get(Company, user.company_id)
                if _company:
                    participant_info["company_name"] = _company.name
        if session_res.coach_id:
            persona_res = await db.execute(select(CoachPersona).where(CoachPersona.coach_id == session_res.coach_id))
            persona = persona_res.scalars().first()
            if persona: coach_name = persona.name

    # 🚨 프론트엔드가 요구하는 새로운 JSON 포맷을 그대로 살려서 반환
    saved_scores = report.scores or {}
    details = saved_scores.get("details", {})
    coverage = saved_scores.get("coverage")
    # F: 과거에 저장된 리포트도 읽을 때 측정 0 대역량 서술을 중립화한다(DB 는 그대로).
    #   관리자 교정본은 사람이 확정한 문구라 건드리지 않는다.
    _total_score = report.total_score
    _radar_override = None
    if not report.is_human_edited and isinstance(details, dict):
        from diag_project.services.report_ledger import neutralize_unmeasured
        details = copy.deepcopy(details)
        neutralize_unmeasured(details)
        # (2026-11-05 P4-7) 확신도 가점 제거 — 저장된 리포트는 재분석 없이 읽을 때 저장 원장(행동 지표·STAR)으로 다시 계산한다.
        #   DB 는 그대로(재분석 전까지 산출 근거 보존), 종합 점수·레이더도 같은 값으로 맞춘다. 교정본은 건드리지 않는다.
        from diag_project.services.report_ledger import rescore_without_confidence
        _rs = rescore_without_confidence(details)
        if _rs["changed"]:
            _total_score = _rs["total_score"] if _rs["total_score"] is not None else _total_score
            _radar_override = _rs["radar"]
    # (2026-12-10 P26-6) 척도 표시 — 5점 척도로 발행된 리포트에만 새 이름표(내림)·사례의 구체성·척도 안내를 붙인다. 옛 리포트의 응답은 글자까지 종전과 같다.
    from diag_project.services import report_scale as _rscale
    _is_s5 = _rscale.is_scale5(saved_scores)
    if _is_s5 and isinstance(details, dict):
        if report.is_human_edited:
            details = copy.deepcopy(details)
        _rscale.apply_scale5_labels(details)
    # B: 과거 리포트엔 composite_mode 가 없다 → measured_total 로 채운다(표시 전용).
    if isinstance(coverage, dict) and "composite_mode" not in coverage:
        from diag_project.services.scoring import composite_mode
        _mt = coverage.get("measured_total", coverage.get("measured")) or 0
        coverage = dict(coverage)
        coverage["composite_mode"] = composite_mode(_mt)
        if coverage["composite_mode"] != "official":
            coverage["composite_badge"] = "참고치"
            coverage["composite_note"] = (
                f"26개 지표 중 {_mt}개가 확인되었습니다. "
                "남은 지표는 다음 세션에서 이어볼 수 있습니다.")
    # (2026-09-30) 자가 진단 vs 심층 진단(02 절) + 그룹 평균 — 표시·비교 전용(점수·추천 계산 무관)
    from diag_project.services.self_view import build_self_view, group_average
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as _CF_SV
    _order_sv = list(_CF_SV.keys())
    _names_sv = {k: v.get("name", k) for k, v in _CF_SV.items()}
    _self_scores = ((session_res.self_assessment_data or {}).get("scores") if session_res else None) or None
    self_view = build_self_view(_self_scores, details, _names_sv, _order_sv)   # (P27-1 · P27-2) 문구는 두 척도 모두 '자가 진단'·'심층 진단' 낱말
    _group_details: list = []
    try:
        _gc = participant_info.get("group_code")
        if _gc:
            # 리포트는 완주(completed) 시에만 생성된다 → 리포트 존재 = 완료. user_id 로 참가자와 직접 조인(같은 GUID 타입).
            _rows = (await db.execute(
                select(DiagnosisReport, DiagnosisReport.user_id)
                .join(Participant, Participant.id == DiagnosisReport.user_id)
                .where(Participant.group_code == _gc)
                .order_by(DiagnosisReport.created_at.desc())
            )).all()
            _seen = set()
            for _rep, _uid in _rows:      # 참가자당 최신 리포트 1건
                if _uid in _seen:
                    continue
                _seen.add(_uid)
                if not _rscale.same_scale(_rep.scores, saved_scores):
                    continue                # (P26-6) 비교는 같은 척도의 리포트끼리만 — 새 척도 리포트가 없는 동안은 종전과 같다
                _group_details.append(((_rep.scores or {}).get("details")) or {})
    except Exception as _ge:
        logger.warning("그룹 평균 조회 실패(비교 생략): %s", _ge)
    group_comparison = group_average(_group_details, _order_sv)
    # (2026-10-29) 전체·본부·팀 비교. 실패해도 리포트는 내보낸다(비교만 생략).
    try:
        from diag_project.services.org_units import org_comparison_levels
        org_comparison = await org_comparison_levels(db, _org_unit_id, _order_sv, group_comparison, scale5=_is_s5)
    except Exception as _oe:
        logger.warning("조직 비교 계산 실패(생략): %s", _oe)
        org_comparison = None

    return {
        "self_assessment": ({"scores": _self_scores, "self_average": self_view.get("self_average")} if _self_scores else None),
        "self_view": self_view,
        "group_comparison": group_comparison,
        "org_comparison": org_comparison,
        # 아키타입·IDP 는 저장돼 있었지만 응답에 빠져 있었다(02 섹션이 비어 보이던 원인). blind_spot 은 내보내지 않는다 —
        #   '사각지대' 프레이밍 대신 self_view(자가 진단 / 심층 진단)를 쓴다.
        "archetype": saved_scores.get("archetype"),
        "idp": saved_scores.get("idp") or [],
        "user_name": user_name,
        "coach_name": coach_name,
        "participant": participant_info,
        "total_score": _total_score,
        "summary": report.summary,
        "radar_chart": (_radar_override if _radar_override is not None else saved_scores.get("radar_chart", saved_scores)),
        "details": details,
        "top_keywords": saved_scores.get("top_keywords", []),
        # 🎯 맞춤형 교육과정 추천(성장 처방전) — 프론트 최하단 섹션 렌더용.
        "course_recommendation": saved_scores.get("course_recommendation"),
        # 🔒 P0-1: 측정 커버리지 (측정 n / 26) — 상단 노출용.
        "coverage": coverage,
        "created_at": report.created_at.strftime("%Y-%m-%d") if report.created_at else datetime.now().strftime("%Y-%m-%d"),
        # (P26-6) 5점 척도 리포트에만 싣는 척도 안내(종합 단계의 뜻·화면 문구). 옛 리포트에는 이 칸이 없다 — 프론트는 이 칸이 있을 때만 새 틀로 그린다.
        **({"scale_info": _rscale.scale_block(_total_score)} if _is_s5 else {}),
    }

# --------------------------------------------------------------------------
# [1-b] 관리자 교정 (PUT /{report_id}) — Human-in-the-Loop
# --------------------------------------------------------------------------
def _apply_competency_edit(target: Dict[str, Any], edit: CompetencyEdit) -> List[str]:
    """단일 역량 블록에 교정 내용을 적용하고, 변경된 필드명을 반환한다."""
    changed: List[str] = []

    for field in ("comment", "strength_point", "growth_point", "gap_analysis"):
        value = getattr(edit, field)
        if value is None:
            continue
        new_value = value.strip()
        if target.get(field) != new_value:
            target[field] = new_value
            changed.append(field)

    if edit.reasoning_process:
        rp = target.setdefault("reasoning_process", {})
        for step_key, step_edit in edit.reasoning_process.items():
            if step_key not in ("1_situation", "2_action", "3_result"):
                raise HTTPException(
                    status_code=400,
                    detail=f"알 수 없는 STAR 단계입니다: {step_key}",
                )
            if step_edit.description is None:
                continue
            # 구버전 리포트는 이 값이 문자열일 수 있다 → 객체로 승격
            step = rp.get(step_key)
            if not isinstance(step, dict):
                step = {"description": step or "", "evidence": []}
            new_desc = step_edit.description.strip()
            if step.get("description") != new_desc:
                step["description"] = new_desc
                changed.append(f"reasoning_process.{step_key}")
            rp[step_key] = step

    return changed


@router.put("/{report_id}")
async def update_report(
    report_id: str,
    body: ReportUpdateRequest,
    ctx: AdminContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """관리자가 교정한 AI 피드백을 DB 에 덮어쓴다 (골든 데이터셋 구축).

    - 관리자 인증 필수. Client Admin 은 자사 소속 대상자의 리포트만 교정 가능.
    - 최초 교정 시 AI 원본(scores)을 ai_original 에 스냅샷으로 보존한다.
      학습 데이터는 (AI 원본 → 사람 교정본) 쌍에서 나오므로, 원본 없이
      덮어쓰기만 하면 데이터셋으로서의 가치가 사라진다.
    - is_human_edited 를 True 로 올려 '사람이 검수·확정한 샘플'을 식별한다.
    """
    try:
        target_uuid = uuid.UUID(report_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid UUID format")

    report = (
        await db.execute(select(DiagnosisReport).where(DiagnosisReport.id == target_uuid))
    ).scalars().first()
    if not report:
        raise HTTPException(status_code=404, detail="리포트를 찾을 수 없습니다.")

    # 회사 격리: 리포트에는 company 컬럼이 없으므로 대상자를 통해 확인한다.
    participant = await db.get(Participant, report.user_id)
    ctx.assert_can_access_company(participant.company_id if participant else None)

    # SQLAlchemy 는 JSON 컬럼 '내부' 변경을 자동 감지하지 못한다.
    # 깊은 복사본을 수정한 뒤 통째로 재할당해야 UPDATE 가 발생한다.
    scores: Dict[str, Any] = copy.deepcopy(report.scores or {})
    details: Dict[str, Any] = scores.setdefault("details", {})
    changed_fields: List[str] = []

    if body.details:
        for comp_key, edit in body.details.items():
            if comp_key not in details:
                raise HTTPException(
                    status_code=400,
                    detail=f"리포트에 존재하지 않는 역량입니다: {comp_key}",
                )
            block = details[comp_key]
            if not isinstance(block, dict):
                raise HTTPException(
                    status_code=400,
                    detail=f"교정할 수 없는 역량 데이터 구조입니다: {comp_key}",
                )
            for field in _apply_competency_edit(block, edit):
                changed_fields.append(f"details.{comp_key}.{field}")

    if body.blind_spot is not None:
        new_blind = body.blind_spot.strip()
        if scores.get("blind_spot") != new_blind:
            scores["blind_spot"] = new_blind
            changed_fields.append("blind_spot")

    new_summary = report.summary
    if body.summary is not None:
        new_summary = body.summary.strip()
        if new_summary != report.summary:
            changed_fields.append("summary")

    if not changed_fields:
        return {
            "success": True,
            "message": "변경된 내용이 없습니다.",
            "is_human_edited": report.is_human_edited,
            "changed_fields": [],
        }

    # 최초 교정에 한해 AI 원본 스냅샷 보존 (이후 교정에서는 덮어쓰지 않는다)
    if not report.is_human_edited and report.ai_original is None:
        report.ai_original = {
            "scores": copy.deepcopy(report.scores or {}),
            "summary": report.summary,
            "snapshot_at": datetime.now().isoformat(),
        }

    report.scores = scores
    report.summary = new_summary
    report.is_human_edited = True
    report.edited_at = datetime.now()
    report.edited_by = ctx.admin.email

    db.add(report)
    await db.commit()
    await db.refresh(report)

    logger.info(
        "리포트 교정: report_id=%s, by=%s, fields=%s",
        report_id, ctx.admin.email, changed_fields,
    )

    return {
        "success": True,
        "message": "교정 내용이 저장되었습니다.",
        "is_human_edited": report.is_human_edited,
        "edited_at": report.edited_at,
        "edited_by": report.edited_by,
        "changed_fields": changed_fields,
    }


# 상태 전이 표 (analyze 후) — M22. 순수 함수(테스트: tests/test_resumable_statuses.py)
#   완주(5/5)                → completed (어떤 상태에서든)
#   미완주 & 보존 상태       → 그대로 (aborted / aborted_disengaged / paused)
#   미완주 & 그 외           → in_progress (재개 대상)
_STATUS_PRESERVED_ON_ANALYZE = frozenset({"aborted", "aborted_disengaged", "paused", "abandoned"})


def protected_human_edited(reports):
    """H1: 관리자 교정본(is_human_edited)이 있으면 그중 최신 1건을 반환(없으면 None).

    교정본은 (ai_original ↔ 사람 교정본) 골든 쌍이라 재분석으로 지우지 않는다.
    """
    edited = [r for r in (reports or []) if getattr(r, "is_human_edited", False)]
    if not edited:
        return None
    edited.sort(key=lambda r: (getattr(r, "edited_at", None) or
                               getattr(r, "created_at", None) or datetime.min),
                reverse=True)
    return edited[0]


def status_after_analyze(current_status: str | None, completed_count: int) -> str:
    """analyze 가 세션 상태를 어떻게 바꿔야 하는지 결정한다(순수).

    과거엔 미완주면 무조건 in_progress 로 덮어써 3-Strike 로 강제 종료된
    세션(aborted)과 이탈 중단(aborted_disengaged)·휴식(paused)까지 '부활'했다.
    """
    if completed_count >= 5:
        return resolve_completion_status(completed_count)
    if current_status in _STATUS_PRESERVED_ON_ANALYZE:
        return current_status
    return "in_progress"


# --------------------------------------------------------------------------
# [2] 결과 분석 요청 (POST) - 진단 종료 시 호출
# --------------------------------------------------------------------------
@router.post("/{session_id}/analyze", status_code=status.HTTP_201_CREATED)
async def analyze_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    llm: GeminiService = Depends(GeminiService), caller: Caller = Depends(get_caller)):
    if caller.is_viewer:
        raise HTTPException(status_code=403, detail="열람 전용 접속에서는 재분석할 수 없습니다.")   # (P5) LLM 비용이 드는 동작은 열람자 금지
    await assert_can_access_session(caller, session_id, db)
    logger.info(f"🧠 리포트 분석 요청: {session_id}")
    try:
        session_uuid = uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid UUID")
    session_id = str(session_uuid)

    # item6: 같은 세션 분석이 이미 진행 중이면 중복 실행(LLM ~33콜 × 2, 리포트
    #   경합)을 막는다. 프론트는 409 를 받으면 진행 상태 폴링으로 넘어간다.
    if analysis_progress.is_running(session_id):
        raise HTTPException(status_code=409, detail={
            "message": "Analysis already in progress",
            "progress": analysis_progress.get(session_id),
        })
    from diag_project.llm_service import (
        _ANALYSIS_OUTER_RUNS, _get_competency_keys, _get_key_to_korean_map,
    )
    progress = analysis_progress.start(
        session_id, _get_competency_keys(), _ANALYSIS_OUTER_RUNS,
        names=_get_key_to_korean_map())
    _t_req = time.monotonic()
    try:
        out = await _analyze_session(session_id, session_uuid, db, llm,
                                     progress, _t_req)
    except HTTPException as e:
        progress.fail(str(e.detail))
        raise
    except BaseException as e:  # noqa: BLE001 — 취소 포함: 상태를 끝내고 재전파
        logger.exception("🚨 analyze 예외(%s) — %.1fs 경과", session_id,
                         time.monotonic() - _t_req)
        progress.fail(f"{type(e).__name__}: {e}")
        raise
    progress.stage("done")
    return out


async def _analyze_session(session_id, session_uuid, db, llm, progress,
                           _t_req):

    session = await db.get(DiagnosisSession, session_uuid)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    # (2026-10-15) 분석도 세션에 고정된 provider 로(캐시 키·모델 모두).
    llm.bind_provider(session.llm_provider)

    # H1: 기존 리포트는 '새 리포트 저장이 성공한 뒤, 같은 트랜잭션에서' 삭제한다.
    #   과거엔 분석 시작 전에 삭제·커밋해 LLM 실패/503/예외 시 리포트가 사라졌다.
    #   관리자 교정본(is_human_edited)은 골든 데이터(ai_original ↔ 교정본 쌍)라
    #   재분석으로 덮어쓰지 않는다 — 기존 리포트를 그대로 두고 200 으로 응답.
    existing_query = select(DiagnosisReport).where(DiagnosisReport.session_id == session_uuid)
    result = await db.execute(existing_query)
    existing_reports = list(result.scalars().all())
    _protected = protected_human_edited(existing_reports)
    if _protected:
        logger.warning(
            "🛡️ 관리자 교정본 보호 — 재분석 스킵(session=%s, report=%s, edited_by=%s)",
            session_id, _protected.id, _protected.edited_by,
        )
        return JSONResponse(status_code=200, content={
            "message": "관리자 교정본이 있어 재분석하지 않았습니다. 기존 리포트를 유지합니다.",
            "report_id": str(_protected.id),
            "session_id": session_id,
            "skipped": "human_edited",
        })
    if existing_reports:
        logger.info(
            "♻️ 기존 리포트 %d건 — 새 리포트 저장 성공 후 같은 트랜잭션에서 교체: %s",
            len(existing_reports), session_id,
        )

    user = await db.get(Participant, session.user_id)
    user_name = user.name if user else "리더"

    _inp = await load_analysis_inputs(db, session)
    _asked_total = sum(len(v) for v in _inp["asked_subs"].values())
    logger.info(
        "🧭 asked 원장(탐색률): %d / 26 | 대역량별 %s",
        _asked_total, {k: len(v) for k, v in _inp["asked_subs"].items()},
    )

    # AI 분석 실행 (chapter_transcripts 제공 시 챕터별 Map 호출 → Reduce)
    analysis_result = await llm.generate_diagnosis_result(
        history=_inp["history"],
        user_name=user_name,
        chapter_transcripts=_inp["chapter_transcripts"],
        asked_subcompetencies=_inp["asked_subs"],
        role_summary=_inp["role_summary"],
        progress=progress,
        store_meta=_inp.get("store_meta"),
        episodes=_inp.get("episodes"),     # (P6) 사례 색인
    )
    progress.stage("saving")
    if not analysis_result:
        raise HTTPException(status_code=500, detail="AI 분석 결과를 생성하지 못했습니다.")

    # item4: 분석이 광범위 실패(크레딧 소진/장애)로 오염됐으면 garbage 전량0
    #   리포트를 저장하지 않는다. 세션 status·원장은 건드리지 않아 재개 가능하게
    #   남긴다(부분 실행 결과가 정상 리포트로 굳는 것 방지).
    if (analysis_result.get("coverage") or {}).get("analysis_degraded"):
        _cov_d = analysis_result["coverage"]
        _errc = _cov_d.get("error_competencies")
        logger.error(
            "🚨 분석 오염(error-fallback %s/5) → 리포트 미저장, 세션 재개 가능 "
            "유지: %s", _errc, session_id)
        # B: 세션에 분석 상태 마커를 남긴다(마이그레이션 없이 JSONB) — 프론트가
        #   '분석 중(계속 대기)'과 '오염(재시도 필요)'을 구분할 수 있게.
        from sqlalchemy.orm.attributes import flag_modified as _fm_deg
        _sd = dict(session.self_assessment_data or {})
        _la = next_analysis_marker(_sd.get("last_analysis"), _errc)
        _sd["last_analysis"] = _la
        session.self_assessment_data = _sd
        _fm_deg(session, "self_assessment_data")
        db.add(session)
        await db.commit()
        if _la["status"] == "failed":
            # (2026-10-22 P0) 3회째 실패: '준비 중' 반복 대신 운영자 알림 + 프론트에 종료 상태. 무한 재시도 금지.
            from diag_project.services.ops_monitor import record_report_failure
            record_report_failure(session_id, _la["stage"], _la["error_id"], _la["fail_count"])
            logger.error("🚨 리포트 생성 실패 확정(fail_count=%d) session=%s stage=%s error_id=%s",
                         _la["fail_count"], session_id, _la["stage"], _la["error_id"])
            raise HTTPException(status_code=503, detail={
                "message": "리포트 생성에 문제가 있어 운영자에게 알렸습니다. 대화 내용은 저장되어 있습니다.",
                "analysis_status": "failed", "error_id": _la["error_id"], "fail_count": _la["fail_count"],
                "stage": _la["stage"], "resumable": True,
            })
        raise HTTPException(status_code=503, detail={
            "message": ("AI 분석이 일시적으로 실패했습니다(크레딧/장애 의심). "
                        "리포트를 저장하지 않았으며 이어서 재분석할 수 있습니다."),
            "analysis_status": "degraded", "fail_count": _la["fail_count"], "stage": _la["stage"], "resumable": True,
        })

    # total_score 는 파이프라인(scoring.overall_score)이 이미 계산해 준 값만 쓴다.
    #   H2: 과거 폴백 `sum(radar_chart.values())/len` 은 radar 값이 미측정(None)
    #   일 때 TypeError(500)를 냈다 — measured 대역량 0개 세션에서 재현됨.
    #   미측정이면 0.0 (프론트는 coverage.composite_shown 으로 종합 섹션을 게이트).
    total_score = analysis_result.get("total_score") or 0.0

    # 🚨 [수정] DB 스키마 충돌 방지를 위해 전체 JSON을 scores에 캡슐화하여 저장
    new_report = DiagnosisReport(
        id=uuid.uuid4(),
        session_id=session_uuid,
        user_id=session.user_id,
        coach_id=session.coach_id,
        summary=analysis_result.get("feedback_summary", "종합 피드백이 생성되지 않았습니다."),
        scores=analysis_result, # 모든 디테일(reasoning) 보존
        total_score=total_score,
        top_competency="-",
        bottom_competency="-",
        feedback="-",
        recommended_action="-",
        created_at=datetime.now()
    )
    
    db.add(new_report)
    # H1: 새 리포트가 세션에 올라간 뒤 '같은 트랜잭션'에서 구 리포트를 지운다.
    #   아래 단일 commit 이 실패하면 둘 다 롤백 → 어느 시점에도 리포트 0건 상태가
    #   커밋되지 않는다(교정본은 위에서 이미 보호돼 여기 오지 않는다).
    for _old in existing_reports:
        await db.delete(_old)

    # B: 리포트 정상 저장 → 이전 degraded 마커가 있으면 정리(stale 방지).
    _sd_ok = dict(session.self_assessment_data or {})
    if _sd_ok.get("last_analysis", {}).get("status") in ("degraded", "failed"):
        from diag_project.services.ops_monitor import clear_report_failure
        clear_report_failure(session_id)
        _sd_ok["last_analysis"] = {"status": "ok",
                                   "at": datetime.now().isoformat()}
    # (2026-10-29 P2-3) 관리자 참가자 목록 표시 플래그 — 사례 미확인 칸 수·배너(≥6)
    _cov_m = (analysis_result or {}).get("coverage") or {}
    _la_m = dict(_sd_ok.get("last_analysis") or {"status": "ok", "at": datetime.now().isoformat()})
    _la_m["unconfirmed_total"] = _cov_m.get("unconfirmed_total")
    _la_m["unconfirmed_banner"] = bool(_cov_m.get("unconfirmed_banner"))
    _sd_ok["last_analysis"] = _la_m
    session.self_assessment_data = _sd_ok
    from sqlalchemy.orm.attributes import flag_modified as _fm_ok
    _fm_ok(session, "self_assessment_data")

    # 🚨 [버그 수정] 미완료 세션을 'completed' 로 덮어쓰는 데이터 오염 방지.
    #   기존엔 analyze 만 호출하면 5역량 미완주라도 무조건 completed 가 되어
    #   대시보드가 100% 완주로 오인했다. 실제 완료 역량 수로 분리 판정한다.
    _TOPIC_ORDER = ["조직관리", "성과관리", "사람관리", "일관리", "자기관리"]
    _ct = session.current_topic
    if session.status == "completed" or _ct == "Completed":
        _completed_count = 5
    elif _ct in _TOPIC_ORDER:
        _completed_count = _TOPIC_ORDER.index(_ct)  # 진행 중 = 그 앞까지 완료
    else:
        _completed_count = 0  # General/라포 등 첫 역량 진입 전

    _cov = (analysis_result or {}).get("coverage") or {}
    _prev_status = session.status
    session.status = status_after_analyze(_prev_status, _completed_count)
    if _completed_count >= 5:
        # V-6(1): 완주 세션은 전부 'completed'. '종합 섹션 유무'는 상태가 아니라
        #   커버리지 플래그(composite_shown = measured_total ≥ 임계)로 내린다.
        #   completed_insufficient(이분 모드) 제거 — 경계 뒤집힘 소멸.
        session.current_topic = "Completed"
        logger.info(
            "🧭 완주 세션 상태: completed (측정 %s/%s, composite_shown=%s)",
            _cov.get("measured_total", _cov.get("measured")),
            _cov.get("total"), _cov.get("composite_shown"),
        )
    else:
        # V-6/조정3: 미완주는 'incomplete'(신규 상태)를 만들지 않는다 — 이탈
        #   신호가 없으면 '아직 진행 중'인 재개 대상이므로 in_progress 로 남긴다.
        #   M22: 단, aborted(3-Strike)·aborted_disengaged·paused 는 그대로 둔다 —
        #   analyze 가 강제 종료 세션을 in_progress 로 '부활'시키던 오염 방지.
        #   current_topic(진행 위치)은 그대로 둬 진행률이 실제 위치를 반영한다.
        logger.warning(
            "⚠️ 미완주 세션 analyze: %d/5 역량만 완료 → status=%s→%s "
            "(current_topic=%s 유지)", _completed_count, _prev_status,
            session.status, _ct,
        )

    db.add(session)
    await db.commit()

    logger.info(
        "✅ 리포트 생성 완료: %s (완료역량 %d/5, status=%s) ⏱️ total %.1fs",
        new_report.id, _completed_count, session.status,
        time.monotonic() - _t_req,
    )
    return {
        "status": "success",
        "message": "Analysis completed",
        "report_id": str(new_report.id),
        "completed_competencies": _completed_count,
        "session_status": session.status,
    }