"""맞춤형 교육과정 추천 엔진 (Level-Up Recommendation Engine).

P0-5 / P1-1 준수:
  · 후보는 measured == True 하위역량으로만 한정 (미측정은 추천하지 않음)
  · 추천점수 = (4 − 하위역량점수) × 직무가중치(기본 1.0) × 근거발화수보정
  · 동일 대역량 최대 2개 · 인용문 중복 금지
  · 성장 3(A~C) + 강점 1(D). D트랙은 '근거 검증 게이트' 통과 시에만 생성,
    실패하면 성장 과제 4로 채움.

레벨→트랙: Lv1→A, Lv2→B, Lv3→C, (Lv4 & 게이트통과)→D.
"""

import logging

from diag_project.data.course_matrix import (
    CATEGORY_LABELS,
    TRACK_META,
    TRACK_META_S5,
    get_track_course,
)
from diag_project.data.competencies import COMPETENCY_FRAMEWORK
from diag_project.services.korean import get_josa, with_josa

logger = logging.getLogger(__name__)

DEFAULT_JOB_WEIGHT = 1.0
_LEVEL_TO_TRACK = {1: "A", 2: "B", 3: "C"}


def _framework_order() -> dict:
    """(comp_key, sub_name) → 프레임워크 정의 순서 인덱스.

    R-1: tie-break 최종 단계의 '고정 순서'. dict 순서·해시에 의존하지 않고
    competencies.py 정의 순서를 결정론적 키로 못박는다.
    """
    order: dict = {}
    i = 0
    for ck, cv in COMPETENCY_FRAMEWORK.items():
        if ck == "supplementary":
            continue
        for ind in (cv.get("indicators") or {}).values():
            order[(ck, ind.get("name"))] = i
            i += 1
    return order


_FRAMEWORK_ORDER = _framework_order()


def _tie_break_tail(item: dict) -> tuple:
    """R-1 동점 처리 꼬리키(2~4단계). 작을수록 우선.

    ① 안정 탐지 우선(borderline detection 없는 후보 먼저)
    ② 레벨 확정 우선(borderline level 없는 후보 먼저)
    ③ 근거 수 많은 순
    ④ 프레임워크 고정 순서
    """
    bl = item.get("borderline") or {}
    flags = set(bl.get("flags") or [])
    return (
        1 if "detection" in flags else 0,
        1 if "level" in flags else 0,
        -len(item.get("evidence") or []),
        _FRAMEWORK_ORDER.get(
            (item.get("comp_key"), item.get("sub_name")), 1_000_000),
    )


def _stability_tier(item: dict) -> int:
    """I-1(4): stable(0) < semi(1). weak 는 measured 가 아니라 후보에 안 옴.

    outer 교집합 병합에서 semi 는 borderline 을 갖고, stable 은 None 이다.
    """
    return 1 if item.get("borderline") else 0


def deterministic_candidate_key(item: dict) -> tuple:
    """S-1/I-1(4): 성장 후보 완전 결정론 정렬 키 (순수 함수).

    ① 안정성 계층(stable 먼저) — '확신하는 것만 추천'. 이어서 ② rec_score
    내림차, ③ R-1 동점 꼬리키. 랜덤·해시·dict 순서 비의존(shuffle 불변).
    """
    return (_stability_tier(item),
            -float(item.get("rec_score") or 0.0)) + _tie_break_tail(item)


def _strength_candidate_key(item: dict) -> tuple:
    """강점(D) 후보 결정론 키: 점수 내림차 우선, 동점은 _tie_break_tail."""
    return (-float(item.get("score") or 0.0),) + _tie_break_tail(item)


SECTION_INTRO = (
    "리더님의 진단 데이터를 심층 분석하여, 지금보다 한 단계 더 도약할 수 있는 "
    "성장 과제와, 이미 강점인 역량을 조직 전체로 확산할 기회를 도출하였습니다. "
    "아래 과정을 통해 다음 레벨의 리더십으로 나아가시기 바랍니다."
)

# 강점(D) 후보 자격: 병합 원장 level ≥ 4 (= 점수 4.0) 이고 stability ≠ weak. (옛 score≥3.5·근거 2건·LLM 게이트는 폐지)
STRENGTH_MIN_LEVEL = 4
# (2026-12-02 P22 C-1, 사용자 결정 3) 중간 점수(FM_HALF_LEVEL=1)에서는 강점 과정을 점수 3.5 이상인 하위역량에 높은 순으로 최대 셋까지 보여 준다.
#   3.5 이상이 없으면 강점 과정은 비운다. 스위치가 꺼져 있으면 종전대로 Lv.4 가운데 하나.
STRENGTH_MIN_SCORE_HALF = 3.5
STRENGTH_MAX_HALF = 3
# (2026-12-03 P23-10) 중간 점수 경로에서 강점 과정이 빌 때 리포트 화면에 나가는 안내(사용자가 정한 문구). 스위치가 꺼진 경로와 옛 리포트에는 싣지 않는다.
STRENGTH_EMPTY_NOTE = "지금은 성장 과제에 집중할 때입니다. 다음 진단에서 3.5 이상이 확인되면 강점 과정이 함께 제안됩니다."


def _half_on() -> bool:
    from diag_project.services.scoring import half_level_on
    return half_level_on()


# ── (2026-12-10 P26-6) 5점 척도의 트랙 연결(사용자 결정) ─────────────────────────────────────────
#   1.0~1.5 → A · 2.0~3.5 → B(기준을 만들어 팀에 정착) · 4.0~4.5 → C(팀 밖으로 넓히고 운영) · 5.0 → D. 강점 과정 조건은 4.0 이상.
#   과정 자료(과정 이름·부제)는 고치지 않았다 — 사용자의 교육 설계 검토 대상.
# (2026-12-11 P26-7, 사용자 결정) 5점 척도 리포트의 카드 문장 — 옛 리포트와 스위치가 꺼진 경로의 문장은 글자까지 그대로다.
#   · 성장 카드: 목표 단계 = 현재 단계 + 1. "현재 Lv.3 수준에서 Lv.4(팀 정착)(으)로 …" / "도달 목표(Lv.4 팀 정착): {단계 공통 문장}"
#     (과정 부제는 '수료 후 기대 행동' 줄에만 둔다 — 카드의 subtitle 칸).
#   · 강점 카드(4.0·4.5, C 트랙): "이미 팀에 정착한 강점입니다. 이제 이 방식을 팀 밖(다른 팀·부서)에서도 쓰도록 넓힐 때입니다." / "넓히기 과제: {C 과정 부제}" / 목표 단계 5.
#     5.0(D 트랙)은 종전 문구(멘토·스폰서, 전수) 그대로.
#   · 자기관리 셋과 신뢰형성·동기부여·공감의 강점 카드: 목표 '긍정적 영향' · "이 실천에서 비롯된 변화가 팀이나 주변 여러 사람에게 이어지게 할 때입니다."
#   · 머리말: "이미 강점인 역량을 팀 밖으로 넓힐 기회".
SECTION_INTRO_S5 = (
    "리더님의 진단 데이터를 심층 분석하여, 지금보다 한 단계 더 도약할 수 있는 "
    "성장 과제와, 이미 강점인 역량을 팀 밖으로 넓힐 기회를 도출하였습니다. "
    "아래 과정을 통해 다음 레벨의 리더십으로 나아가시기 바랍니다."
)
# 단계 공통 문장(사용자가 정한 문구) — 성장 카드의 '도달 목표' 줄
STAGE_GOAL_S5 = {
    2: "기본 행동을 스스로 수행함",
    3: "기준이나 방식을 직접 만들어 적용함",
    4: "직접 만든 기준·방식을 팀이 받아들여 쓰게 함",
    5: "그 방식을 팀 밖으로 넓혀 조직의 제도가 되게 함",
}
# 이름표가 체계적 실천 / 긍정적 영향인 여섯(자기관리 셋·신뢰형성·동기부여·공감)의 Lv.4·5 — 위 문장의 '팀이 받아들여 씀'·'조직의 제도'가 맞지 않아
#   기준 표(data/scale5.py)의 4.0·5.0 서술에서 옮겨 적었다(사용자 문구 아님 — 보고 대상).
STAGE_GOAL_S5_OWN = {
    4: "실천하는 방식을 구체적으로 세우고 정해진 주기로 이어 감",
    5: "그 실천에서 비롯된 변화가 팀이나 주변 여러 사람에게 이어짐",
}
OWN_STRENGTH_TARGET_S5 = "긍정적 영향"


def _is_own_s5(sub_name: str) -> bool:
    """5점 척도에서 이름표가 Lv.4 체계적 실천 / Lv.5 긍정적 영향인 하위역량(자기관리 셋·신뢰형성·동기부여·공감)."""
    from diag_project.data.scale5 import SUB_TYPES
    return SUB_TYPES.get(sub_name or "") in ("self", "best")


def _stage_name_s5(sub_name: str, level: int) -> str:
    """단계의 이름(이름표에서 'Lv.n ' 을 뗀 것) — 예: 4 → '팀 정착', 자기관리 4 → '체계적 실천'."""
    from diag_project.services.report_scale import sub_label
    label = sub_label(sub_name, float(level)) or ""
    return label.split(" ", 1)[1] if " " in label else label
STRENGTH_MIN_SCORE_S5 = 4.0
STRENGTH_MAX_S5 = 3
STRENGTH_EMPTY_NOTE_S5 = "지금은 성장 과제에 집중할 때입니다. 다음 진단에서 4.0 이상이 확인되면 강점 과정이 함께 제안됩니다."


def track_for_score_s5(score: float) -> str:
    """5점 척도 점수 → 트랙."""
    s = float(score)
    return "A" if s < 2.0 else ("B" if s < 4.0 else ("C" if s < 5.0 else "D"))


def _scale5_default() -> bool:
    from diag_project.services.scoring import scale5_on
    return scale5_on()


def _sub_level(score: float | None, scale5: bool = False) -> int | None:
    """하위역량 점수(이미 [1,4] 클램프)를 레벨(1~4)로. 미측정이면 None. (P26-6) scale5 면 점수를 내림한 단계(1~5)."""
    if score is None:
        return None
    if scale5:
        from diag_project.services.report_scale import floor_level
        return floor_level(score)
    from diag_project.services.scoring import level_from_score
    return level_from_score(score)      # (P20-1) n.5 는 내림 — 3.5 는 Lv.3(성장 과제 C 트랙), 강점 후보가 아니다


def _flatten_measured(details: dict, scale5: bool = False) -> list[dict]:
    """details 의 sub_ledger 에서 measured==True 하위역량만 평탄화."""
    out = []
    for comp_key, comp in (details or {}).items():
        if not isinstance(comp, dict):
            continue
        ledger = comp.get("sub_ledger") or {}
        for sub_name, e in ledger.items():
            if not isinstance(e, dict) or not e.get("measured"):
                continue
            if e.get("unconfirmed"):
                continue          # (2026-11-06 P7-2) 사례 미확인·미탐색 1.0 은 근거가 없다 — 추천 카드의 재료가 아니다
            score = e.get("score")
            if score is None:
                continue
            out.append({
                "comp_key": comp_key,
                "sub_name": sub_name,
                "score": float(score),
                "level": _sub_level(score, scale5) or 1,
                "evidence": [q for q in (e.get("evidence") or []) if q],
                # E-2c/R-1: 확신도(1/N 탐지·레벨갈림) — tie-break·배지에 사용.
                "borderline": e.get("borderline"),
                # (2026-10-23) outer 병합 안정성(stable/semi/weak). 단일 경로(레거시)는 None.
                "stability": e.get("stability"),
            })
    return out


def _pick_citation(evidence: list[str], used: set[str]) -> str | None:
    """아직 다른 카드에 쓰이지 않은 근거 발화 1건 반환 (인용문 중복 금지)."""
    for q in evidence:
        if q and q.strip() and q.strip() not in used:
            used.add(q.strip())
            return q.strip()
    return None


def _build_entry(item: dict, track: str, used_citations: set[str], *,
                 is_strength: bool, scale5: bool = False) -> dict:
    comp_key, sub_name = item["comp_key"], item["sub_name"]
    course = get_track_course(comp_key, sub_name, track) or {}
    category = CATEGORY_LABELS.get(comp_key, comp_key)
    meta = (TRACK_META_S5 if scale5 else TRACK_META).get(track, {})      # (P26-7) 5점 척도 리포트는 5점 척도용 트랙 자료(학습 형식은 같다)
    citation = _pick_citation(item["evidence"], used_citations)
    own_s5 = scale5 and _is_own_s5(sub_name)

    # (2026-12-03 P23-2·3) 자기관리 역량의 강점 — 조직의 멘토·스폰서로 전수하라는 문구와 목표 수준 '전수·확산'을 쓰지 않는다
    #   (자기관리의 가장 높은 수준은 본인의 계획·습관이 체계적으로 세워져 실천되는 것 — 사용자 결정). 중간 점수 경로에서만. 과정 자료(이름·부제)는 그대로.
    self_scope = is_strength and comp_key == "self_management" and (_half_on() or scale5)      # (P26-6) 5점 척도에서도 같다
    target_out = None
    # (2026-12-16 P29-1 B-8) 조사는 받침에 맞춘다 — 5점 척도에서만(꺼진 경로의 문구는 글자까지 그대로)
    name_eun = with_josa(sub_name, "은/는", quote=True) if scale5 else f"'{sub_name}'은(는)"
    if scale5 and is_strength and own_s5:
        # (P26-7) 자기관리 셋과 신뢰형성·동기부여·공감의 강점 — 목표는 '긍정적 영향'
        self_scope = True
        target_out = OWN_STRENGTH_TARGET_S5
        overview = (
            f"{name_eun} 이미 리더님의 대표 강점입니다. 이 실천에서 비롯된 "
            "변화가 팀이나 주변 여러 사람에게 이어지게 할 때입니다."
        )
        bullets = [
            f"과정에서 다루는 것: {course.get('subtitle', '')}",
            f"제안 형식: {meta.get('format', '')} — {meta.get('format_desc', '')}",
        ]
    elif scale5 and is_strength and track == "C":
        # (P26-7) 4.0·4.5 의 강점 — 이미 팀에 정착, 다음은 팀 밖으로 넓히기(목표 단계 5)
        target_out = 5
        overview = (
            f"{name_eun} 이미 팀에 정착한 강점입니다. 이제 이 방식을 "
            "팀 밖(다른 팀·부서)에서도 쓰도록 넓힐 때입니다."
        )
        bullets = [
            f"넓히기 과제: {course.get('subtitle', '')}",
            f"제안 형식: {meta.get('format', '')} — {meta.get('format_desc', '')}",
        ]
    elif scale5 and not is_strength:
        # (P26-7) 성장 카드 — 목표 단계 = 현재 단계 + 1, 도달 목표는 단계 공통 문장(과정 부제는 '수료 후 기대 행동' 줄에만)
        target = min(5, int(item["level"]) + 1)
        target_out = target
        t_name = _stage_name_s5(sub_name, target)
        goal = (STAGE_GOAL_S5_OWN.get(target) if own_s5 else None) or STAGE_GOAL_S5.get(target, "")
        overview = (
            f"현재 Lv.{item['level']} 수준에서 Lv.{target}({t_name}){get_josa(t_name, '으로/로')} 한 단계 "
            f"도약하면, '{sub_name}'의 리더십 임팩트가 크게 확장됩니다."
        )
        bullets = [
            f"도달 목표(Lv.{target} {t_name}): {goal}",
            f"학습 형식: {meta.get('format', '')} — {meta.get('format_desc', '')}",
        ]
    elif self_scope:
        overview = (
            f"{name_eun} 이미 리더님의 대표 강점입니다. 지금의 계획과 "
            "습관을 지키면서, 점검하는 항목을 넓혀 갈 때입니다."
        )
        bullets = [
            f"과정에서 다루는 것: {course.get('subtitle', '')}",
            f"제안 형식: {meta.get('format', '')} — {meta.get('format_desc', '')}",
        ]
    elif is_strength:
        overview = (
            f"{name_eun} 이미 리더님의 대표 강점입니다. 이제 학습을 "
            "넘어, 조직의 멘토이자 스폰서로서 이 강점을 후배 리더에게 전수할 "
            "때입니다."
        )
        bullets = [
            f"멘토·스폰서 역할: {course.get('subtitle', '')}",
            f"제안 형식: {meta.get('format', '')} — {meta.get('format_desc', '')}",
        ]
    else:
        target = meta.get("target_level", item["level"] + 1)
        overview = (
            f"현재 Lv.{item['level']} 수준에서 Lv.{target}(으)로 한 단계 "
            f"도약하면, '{sub_name}'의 리더십 임팩트가 크게 확장됩니다."
        )
        bullets = [
            f"도달 목표(Lv.{target}): {course.get('subtitle', '')}",
            f"학습 형식: {meta.get('format', '')} — {meta.get('format_desc', '')}",
        ]

    # R-2: borderline(1/N 탐지·레벨갈림) 후보가 카드에 오르면 '근거 제한적'
    #   배지 데이터를 실어 보낸다(E-2c 원칙 — 확신도를 숨기지 않고 노출).
    _bl = item.get("borderline") or None
    return {
        "type": "강점 활용" if is_strength else "성장 과제",
        "track": track,
        "track_format": meta.get("format", ""),
        "category": category,
        "sub_competency": sub_name,
        "score": round(item["score"], 1),
        "level": item["level"],
        "target_level": target_out if target_out is not None else ("체계적 실천" if self_scope else meta.get("target_level")),
        "course": course.get("course", f"{sub_name} 과정"),
        "subtitle": course.get("subtitle", ""),
        "vod_url": course.get("vod_url", ""),
        "reason_overview": overview,
        "reason_bullets": bullets,
        "bei_citation": citation,
        "is_strength": is_strength,
        "evidence_limited": bool(_bl),  # R-2: 프론트 '근거 제한적' 배지 트리거
        "borderline": _bl,
    }


async def build_course_recommendation(
    details: dict, transcript: str = "", job_weights: dict | None = None,
    llm=None, *, scale5: bool | None = None,
) -> dict | None:
    """measured 하위역량 → 성장 3(A~C) + 강점 1(D, 게이트 통과 시) = 4개.
    (P22 C-1) 중간 점수 경로에서는 강점이 최대 셋(점수 3.5 이상, 높은 순) — 성장 과제의 수는 종전 셈법 그대로(강점이 있으면 3, 없으면 4).
    (P26-6) scale5(None 이면 스위치 FM_SCALE5 를 따른다): 트랙은 track_for_score_s5, 강점은 4.0 이상(높은 순, 최대 셋 — 4.0~4.5 는 C, 5.0 은 D),
    성장 과제는 4.0 미만. 추천점수의 만점은 5."""
    scale5 = _scale5_default() if scale5 is None else bool(scale5)
    _top = 5 if scale5 else 4
    measured = _flatten_measured(details, scale5)
    if not measured:
        logger.warning("교육 추천: measured 하위역량 없음 → 추천 생략")
        return None

    # C-3: 후보(measured)가 2개 이하면 우선순위 산정이 무의미 → 카드 미발행
    #   (정성 분석까지만). measured 3~5 이면 추천 개수를 후보 수로 상한한다.
    #   대역량 max2 로 후보가 부족해도 제약을 완화하지 않고 개수를 줄인다.
    n_measured = len(measured)
    if n_measured < 3:
        logger.info(
            "교육 추천: measured %d < 3 → 추천 카드 생략(정성 분석만)",
            n_measured)
        return None
    _total_cap = min(4, n_measured)  # 최대 measured 수(억지로 채우지 않음)

    weights = job_weights or {}
    for m in measured:
        jw = float(weights.get(m["comp_key"], DEFAULT_JOB_WEIGHT))
        ev_boost = 1.0 + 0.1 * min(len(m["evidence"]), 3)  # 근거발화수 보정
        m["rec_score"] = (_top - m["score"]) * jw * ev_boost

    used_citations: set[str] = set()
    per_comp: dict[str, int] = {}
    MAX_PER_COMP = 2
    picks: list[dict] = []

    # ── 강점(D) 후보: 병합 원장 level ≥ 4 & stability ≠ weak (LLM 게이트 없음, 2026-10-23) ──
    strength_entry = None
    strength_entries: list[dict] = []       # (P22 C-1) 중간 점수 경로의 강점 과정 전부(최대 셋) — 첫째는 strength_entry 와 같다
    _half = _half_on() or scale5                       # (P26-6) 5점 척도도 강점 목록(strengths)·빈 안내를 쓴다
    _s_min = STRENGTH_MIN_SCORE_S5 if scale5 else STRENGTH_MIN_SCORE_HALF
    _s_max = STRENGTH_MAX_S5 if scale5 else STRENGTH_MAX_HALF
    _s_track = (lambda m: track_for_score_s5(m["score"])) if scale5 else (lambda m: "D")
    d_cands = sorted(
        [m for m in measured if m.get("stability") != "weak"
         and (m["score"] >= _s_min if _half else m["level"] >= STRENGTH_MIN_LEVEL)],
        key=_strength_candidate_key,  # R-1: 점수 동점도 완전 결정론
    )
    if d_cands:
        cand = d_cands[0]
        strength_entry = _build_entry(cand, _s_track(cand), used_citations, is_strength=True, scale5=scale5)
        per_comp[cand["comp_key"]] = 1
        picks.append((cand["comp_key"], cand["sub_name"]))
        strength_entries.append(strength_entry)
        if _half:
            # 둘째·셋째 강점 — 성장 과제의 영역당 개수(per_comp)에는 세지 않는다(성장 과제 고르기는 종전과 같게). 강점으로 뽑힌 하위역량은 성장 후보에서 빠진다.
            for cand in d_cands[1:_s_max]:
                strength_entries.append(_build_entry(cand, _s_track(cand), used_citations, is_strength=True, scale5=scale5))
                picks.append((cand["comp_key"], cand["sub_name"]))

    # ── 성장(A~C): measured & level<4, 추천점수 상위, 대역량 max2 ──
    growth: list[dict] = []
    # C-3: 총 카드 수를 measured 후보 수로 상한(_total_cap). D 슬롯을 뺀 나머지.
    growth_target = _total_cap - (1 if strength_entry else 0)
    growth_pool = sorted(
        [m for m in measured
         if m["level"] < 4 and (m["comp_key"], m["sub_name"]) not in picks],      # 3.5 는 Lv.3 — 강점으로 뽑히지 않은 3.5 는 성장 후보(C 트랙)로 남는다
        key=deterministic_candidate_key,  # R-1: rec_score 동점 → 완전 결정론
    )
    for m in growth_pool:
        if len(growth) >= growth_target:
            break
        if per_comp.get(m["comp_key"], 0) >= MAX_PER_COMP:
            continue
        track = track_for_score_s5(m["score"]) if scale5 else _LEVEL_TO_TRACK.get(m["level"], "A")
        growth.append(_build_entry(m, track, used_citations, is_strength=False, scale5=scale5))
        per_comp[m["comp_key"]] = per_comp.get(m["comp_key"], 0) + 1

    logger.info(
        "🎯 Level-Up 추천: 성장 %d + 강점 %d (D 후보 level≥4·stability≠weak %s)",
        len(growth), 1 if strength_entry else 0,
        strength_entry["sub_competency"] if strength_entry else "없음",
    )

    # T5 #4: 추천 카드 본문이 완전히 동일한 쌍이 있으면 경고 로깅.
    _cards = growth + (strength_entries if _half else ([strength_entry] if strength_entry else []))
    _bodies = [(c["course"], c["subtitle"], c["reason_overview"]) for c in _cards]
    if len(_bodies) != len(set(_bodies)):
        logger.warning("⚠️ 추천 카드 본문 중복 발견 — 콘텐츠 다양화 필요: %s",
                       [c["sub_competency"] for c in _cards])

    result = {"intro": SECTION_INTRO_S5 if scale5 else SECTION_INTRO, "growth": growth}      # (P26-7) 5점 척도 리포트의 머리말
    if strength_entry:
        result["strength"] = strength_entry
    if _half:
        # (P22 C-1) 강점 과정 목록 — 높은 순, 최대 셋, 없으면 빈 목록. 종전 키 strength 는 첫째 것 그대로 둔다(지금 프론트·관리자 집계가 하나만 읽는다).
        result["strengths"] = strength_entries
        if not strength_entries:
            result["strength_empty_note"] = STRENGTH_EMPTY_NOTE_S5 if scale5 else STRENGTH_EMPTY_NOTE      # (P23-10) 강점이 빌 때의 안내 — 화면은 이 칸이 있을 때만 보여 준다
    return result
