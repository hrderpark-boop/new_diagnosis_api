"""(2026-12-10 P26-6) 리포트의 척도 표시 — 5점 척도로 발행된 리포트(scores.coverage.scale == 5)를 알아보고 그 리포트에만 새 표시를 붙인다.

원칙
  · 표시는 리포트 자료의 척도 표시를 보고 정한다(환경 변수가 아니다). 옛 리포트는 이 파일의 어떤 함수도 건드리지 않는다 — 응답이 글자까지 종전과 같다.
  · 이름표는 점수를 내림한 단계다(round 금지). 영역·종합은 화면에 보이는 소수 한 자리 값을 내림한다.
  · 가점(STAR 완성도)은 5점 척도에서 점수에 들어가지 않는다 — 숫자 대신 '사례의 구체성: 높음 / 보통 / 낮음' 으로만 보여 준다.
  · 관리자 집계(평균·분포·비교)는 스위치(FM_SCALE5=1)가 켜져 있을 때 새 척도 리포트만으로 계산한다. 꺼져 있으면 종전 그대로.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, Optional

SCALE5 = 5
LEGACY_SCALE_NOTE = "이전 척도(하위역량 4점 만점 + 가점)로 발행된 리포트"

# 종합 점수 옆에 붙는 단계의 뜻(내림한 단계 기준, 사용자 결정 2026-12-10)
OVERALL_MEANING = {
    1: "역할을 인식해 가는 단계",
    2: "기본 행동을 스스로 수행하는 단계",
    3: "직접 만든 기준을 팀의 방식으로 정착시켜 가는 단계",
    4: "팀에 정착한 방식을 팀 밖으로 넓혀 가는 단계",
    5: "조직의 제도로 확산시킨 단계",
}

# 사례의 구체성 — 가점 값(0.0~0.5)의 구간. 로컬 리포트 22건·영역 110칸 분포(0.4 가 63%)를 보고 정한 제안값(검토자 확인 대상).
SPECIFICITY_HIGH_MIN = 0.4
SPECIFICITY_MID_MIN = 0.2
SPECIFICITY_TITLE = "사례의 구체성"

SELF_CHAPTER = "self_management"


def report_scale(scores: Any) -> Optional[int]:
    """저장된 scores(JSON) → 5(5점 척도로 발행) 또는 None(옛 척도). coverage.scale 을 먼저 보고, 없으면 영역 산출 근거의 scale 표시를 본다."""
    if not isinstance(scores, dict):
        return None
    cov = scores.get("coverage")
    if isinstance(cov, dict) and cov.get("scale") == SCALE5:
        return SCALE5
    return details_scale(scores.get("details"))


def details_scale(details: Any) -> Optional[int]:
    if not isinstance(details, dict):
        return None
    for comp in details.values():
        if isinstance(comp, dict) and (comp.get("score_breakdown") or {}).get("scale") == SCALE5:
            return SCALE5
    return None


def is_scale5(scores: Any) -> bool:
    return report_scale(scores) == SCALE5


def floor_level(score: Any) -> Optional[int]:
    """점수 → 내림한 단계(1~5). 3.5 → 3, 3.9 → 3, 4.0 → 4. 숫자가 아니면 None."""
    try:
        f = float(score)
    except (TypeError, ValueError):
        return None
    return int(max(1, min(SCALE5, math.floor(f + 1e-9))))


def sub_label(sub_name: Optional[str], score: Any) -> Optional[str]:
    """하위역량 이름표 — 점수를 내림한 단계. 자기관리 셋과 신뢰형성·동기부여·공감은 Lv.4 체계적 실천 / Lv.5 긍정적 영향."""
    from diag_project.data.scale5 import SUB_TYPES
    from diag_project.services.scoring import LEVEL_LABELS_S5, LEVEL_LABELS_S5_OWN
    n = floor_level(score)
    if n is None:
        return None
    own = SUB_TYPES.get(sub_name or "") in ("self", "best")
    return (LEVEL_LABELS_S5_OWN.get(n) if own else None) or LEVEL_LABELS_S5.get(n)


def area_label(chapter: Optional[str], score: Any) -> Optional[str]:
    """영역 이름표 — 영역 점수(하위역량 평균, 화면에 보이는 소수 한 자리)를 내림한 단계. 자기관리 영역만 4 이상에서 체계적 실천 / 긍정적 영향."""
    from diag_project.services.scoring import LEVEL_LABELS_S5, LEVEL_LABELS_S5_OWN
    try:
        shown = round(float(score), 1)
    except (TypeError, ValueError):
        return None
    n = floor_level(shown)
    return (LEVEL_LABELS_S5_OWN.get(n) if chapter == SELF_CHAPTER else None) or LEVEL_LABELS_S5.get(n)


def overall_info(total_score: Any) -> Optional[Dict[str, Any]]:
    """종합 점수 → {"level": n, "label": "Lv.n", "meaning": 단계의 뜻 한 줄}. 점수가 없으면 None."""
    try:
        shown = round(float(total_score), 1)
    except (TypeError, ValueError):
        return None
    n = floor_level(shown)
    return {"level": n, "label": f"Lv.{n}", "meaning": OVERALL_MEANING[n]}


def specificity(star_bonus: Any) -> Optional[str]:
    """가점 값 → '높음' / '보통' / '낮음'. 값이 없으면 None."""
    try:
        v = round(float(star_bonus), 2)
    except (TypeError, ValueError):
        return None
    return "높음" if v >= SPECIFICITY_HIGH_MIN else ("보통" if v >= SPECIFICITY_MID_MIN else "낮음")


def apply_scale5_labels(details: Any) -> None:
    """5점 척도 리포트의 details 에 표시용 칸을 붙인다(제자리 수정 — 넘기기 전에 깊은 복사할 것. DB 는 그대로).

    하위역량 행의 level_label(내림한 단계, '+' 없음) · 영역 level_label(내림) · 산출 근거의 specificity(사례의 구체성)와 specificity_label.
    사례 미확인·미탐색 행(level_label 이 '사례 미확인')과 미측정 영역은 건드리지 않는다.
    """
    if not isinstance(details, dict):
        return
    for ck, comp in details.items():
        if not isinstance(comp, dict):
            continue
        for sub, row in (comp.get("sub_ledger") or {}).items():
            if not isinstance(row, dict) or row.get("unconfirmed") or not row.get("measured"):
                continue
            lab = sub_label(sub, row.get("score"))
            if lab:
                row["level_label"] = lab
        if comp.get("score") is not None:
            lab = area_label(ck, comp.get("score"))
            if lab:
                comp["level_label"] = lab
        sb = comp.get("score_breakdown")
        if isinstance(sb, dict):
            sp = specificity(sb.get("star_depth_bonus"))
            if sp:
                comp["score_breakdown"] = {**sb, "specificity": sp, "specificity_label": f"{SPECIFICITY_TITLE}: {sp}"}


def scale_block(total_score: Any) -> Dict[str, Any]:
    """5점 척도 리포트의 응답에 싣는 척도 안내 묶음 — 화면 문구가 이것을 쓴다."""
    return {
        "scale": SCALE5,
        "sub_max": 5.0,
        "overall": overall_info(total_score),
        "captions": {
            "overall": "하위역량 5.0 만점 · 영역 점수는 하위역량 평균, 종합은 영역 평균",
            "area": "하위역량 평균 · 5.0 만점",
            "sub": "하위역량은 Lv.1~5 를 점수 1.0~5.0 으로, 0.5 단위로 표시합니다. 다음 단계의 행동이 일부 확인되면 0.5 를 더합니다",
            "specificity": "사례의 구체성 : 답변에 상황·행동·결과가 얼마나 구체적으로 담겼는지를 높음·보통·낮음으로 표시합니다. 점수에는 반영되지 않습니다.",
        },
    }


# ── 관리자 집계 ─────────────────────────────────────────────────────────────────────────────
def aggregate_scale() -> Optional[int]:
    """관리자 집계가 쓰는 척도 — 스위치(FM_SCALE5=1)가 켜져 있으면 5(새 척도 리포트만으로 계산), 꺼져 있으면 None(종전 그대로)."""
    from diag_project.services.scoring import scale5_on
    return SCALE5 if scale5_on() else None


def in_aggregate(scores: Any) -> bool:
    """이 리포트를 평균·분포·비교에 넣는가. 스위치가 꺼져 있으면 언제나 True(종전 그대로)."""
    return is_scale5(scores) if aggregate_scale() == SCALE5 else True


def legacy_note(scores: Any) -> Optional[str]:
    """스위치가 켜진 서버에서 옛 척도 리포트에 붙는 한 줄. 그 밖에는 None(응답에 칸을 넣지 않는다)."""
    if aggregate_scale() == SCALE5 and not is_scale5(scores):
        return LEGACY_SCALE_NOTE
    return None


def same_scale(scores: Any, viewed_scores: Any) -> bool:
    """리포트 화면의 그룹·조직 비교 — 보고 있는 리포트와 같은 척도의 리포트만 견준다."""
    return is_scale5(scores) == is_scale5(viewed_scores)


def split_counts(scores_list: Iterable[Any]) -> Dict[str, int]:
    """집계에 든 수·빠진 옛 척도 수 — 스위치가 켜져 있을 때 관리자 응답에 싣는다."""
    items = list(scores_list)
    n5 = sum(1 for s in items if is_scale5(s))
    return {"scale": SCALE5, "scale5_reports": n5, "legacy_reports": len(items) - n5, "legacy_note": LEGACY_SCALE_NOTE}
