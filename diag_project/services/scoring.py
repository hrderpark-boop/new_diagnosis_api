"""진단 점수 연산 — 순수 함수 계층 (LLM 판단과 분리).

지시서 P0-1/P0-3 준수. LLM 은 '하위역량 단위 레벨 판정(1~4) + 근거 발화 추출'
까지만 하고, 이 모듈이 아래를 '코드로만' 결정론적으로 계산한다.

산식 (P0-3):
  · 하위역량 점수 = clamp(level, 1.0, 4.0)   — 가점 없음. measured 아니면 None
  · 대역량 행동지표평가 = mean(measured 하위역량 점수)  — 독립 산출 금지
  · 대역량 최종점수 = clamp(행동지표평가 + STAR가점, 1.0, 5.0)   — (2026-11-05 P4-7) 확신도는 점수에서 제거, 표시(★)만
  · 종합 리더십 점수 = mean(measured 대역량 최종점수)

measured (P0-1): asked == True AND len(evidence_utterances) >= 1
  (미측정 하위역량은 점수 산출하지 않고 None → 리포트 '미측정' 표기)

방어(보완 지시): measured 하위역량이 0개인 대역량은 평균 계산 시 ZeroDivision
  없이 None 을 반환하여 대역량 자체를 '미측정'으로 안전 렌더링한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SUB_SCORE_MIN = 1.0
SUB_SCORE_MAX = 4.0   # 하위역량은 레벨 1~4 와 1:1 → 상한 4.0 하드 클램프
COMP_SCORE_MIN = 1.0
COMP_SCORE_MAX = 5.0  # 대역량은 가점 포함 → 상한 5.0
STAR_BONUS_MAX = 0.5
CONFIDENCE_ADJ_MIN = -0.5
CONFIDENCE_ADJ_MAX = 0.5


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def is_measured(asked: bool, evidence_count: int) -> bool:
    """측정 판정 — 단일 진실 함수 (T1 유령 측정 방지).

    measured = asked(앵커가 실제 발화됨) AND evidence_count >= 1.
    🚨 asked 와 evidence 는 '서로 독립'이어야 한다. asked 를 evidence 에서
    파생시키면(예: asked = ... or evidence>=1) AND 게이트가 붕괴해 유령 측정이
    발생한다. LLM 의 measured 응답은 신뢰하지 않고, 코드가 asked 를 확인한다.
    """
    return bool(asked) and int(evidence_count or 0) >= 1


@dataclass
class SubLedger:
    """하위역량 증거 원장 (P0-1)."""
    name: str
    asked: bool = False
    evidence_utterances: list[str] = field(default_factory=list)
    level: int | None = None  # LLM 레벨 판정 1~4

    @property
    def measured(self) -> bool:
        return is_measured(self.asked, len(self.evidence_utterances))

    @property
    def score(self) -> float | None:
        """측정된 경우에만 [1.0, 4.0] 클램프 점수. 아니면 None(미측정)."""
        if not self.measured or self.level is None:
            return None
        return round(clamp(float(self.level), SUB_SCORE_MIN, SUB_SCORE_MAX), 1)


def round_half_up(value: float, ndigits: int = 1) -> float:
    """(2026-12-13 P27-1) 끝이 5 이면 올리는 반올림 — 3.25 → 3.3.

    파이썬 round() 는 끝이 정확히 5 이면 짝수 쪽으로 맺는다(round(3.25, 1) == 3.2, round(3.75, 1) == 3.8).
    리포트 41 조직관리(4.0·4.0·3.0·2.0 = 3.25)가 3.2 로 나간 까닭이다. 값의 십진 표기(str)를 기준으로 올린다.
    5점 척도의 영역 점수·종합에만 쓴다 — 옛 척도 리포트의 계산은 종전 그대로(round)."""
    from decimal import ROUND_HALF_UP, Decimal
    return float(Decimal(str(float(value))).quantize(Decimal(1).scaleb(-int(ndigits)), rounding=ROUND_HALF_UP))


def competency_behavior_score(sub_scores: list[float | None]) -> float | None:
    """대역량 행동지표평가 = measured 하위역량 점수 평균. 없으면 None (ZeroDiv 방어)."""
    measured = [s for s in sub_scores if s is not None]
    if not measured:
        return None
    return round(sum(measured) / len(measured), 2)


def competency_final_score(
    behavior_score: float | None,
    star_bonus: float = 0.0,
    confidence_adj: float = 0.0,
    *,
    scale5: bool | None = None,
) -> float | None:
    """대역량 최종점수 = clamp(행동지표평가 + STAR가점, 1.0, 5.0).

    (2026-12-10 P26-1) 5점 척도(FM_SCALE5=1)에서는 영역 점수 = 하위역량 평균이다 — STAR 가점은 더하지 않는다(값은 score_breakdown 에 남는다).
    scale5=None 이면 스위치를 따르고, True/False 를 주면 그 척도로 계산한다(조회 때 옛 리포트를 옛 식으로 다시 계산하는 곳이 False 를 준다).

    (2026-11-05 P4-7) 확신도 가점(confidence_adj)은 점수에 넣지 않는다 — 인자는 호환을 위해 받되 무시하고,
    표시는 confidence_display(★)로만 한다. 운영 Michael 세션(11/5)에서 성과 2.5→2.3·일 3.1→2.9 처럼 0.1~0.2 가
    'AI 확신'으로 흔들리던 것을 제거. behavior_score 가 None(미측정)이면 None.
    """
    if behavior_score is None:
        return None
    if scale5_on() if scale5 is None else scale5:
        # (2026-12-13 P27-1) 끝이 5 이면 올림(3.25 → 3.3) — 새로 발행되는 리포트부터. 저장된 리포트는 조회 때 다시 계산하지 않는다(저장 값 그대로)
        return round_half_up(clamp(float(behavior_score), COMP_SCORE_MIN, COMP_SCORE_MAX), 1)
    sb = clamp(float(star_bonus or 0.0), 0.0, STAR_BONUS_MAX)
    return round(clamp(behavior_score + sb, COMP_SCORE_MIN, COMP_SCORE_MAX), 1)


def confidence_stars(confidence_adj) -> int:
    """(P4-7) 확신도 표시 — 분석 LLM 의 confidence_adj(-0.5~0.5)를 별 1~3개로. ≥0.3 ★★★ / ≥0.0 ★★ / <0 ★."""
    try:
        ca = float(confidence_adj or 0.0)
    except (TypeError, ValueError):
        ca = 0.0
    return 3 if ca >= 0.3 else (2 if ca >= 0.0 else 1)


def confidence_display(confidence_adj) -> dict:
    """score_breakdown 에 싣는 표시 전용 필드 — {"confidence_stars": n, "confidence_label": "AI 판정 확신도 ★★★"}."""
    n = confidence_stars(confidence_adj)
    return {"confidence_stars": n, "confidence_label": "AI 판정 확신도 " + "★" * n + "☆" * (3 - n)}


def overall_score(competency_finals: list[float | None], *, scale5: bool | None = None) -> float | None:
    """종합 리더십 점수 = measured 대역량 최종점수 평균. 없으면 None.

    (2026-12-13 P27-1) 5점 척도에서는 영역 점수와 같은 반올림(끝이 5 이면 올림)을 쓴다. scale5=None 이면 스위치를 따르고,
    True/False 를 주면 그 척도로 계산한다(조회 때 옛 리포트를 다시 계산하는 곳이 False 를 준다 — 옛 척도의 계산은 종전 그대로)."""
    measured = [s for s in competency_finals if s is not None]
    if not measured:
        return None
    if scale5_on() if scale5 is None else scale5:
        return round_half_up(round(sum(measured) / len(measured), 6), 1)   # 6자리 맺음: 합의 이진 오차(3.0499999…)를 지운 뒤 올린다
    return round(sum(measured) / len(measured), 1)


def coverage(total_measured: int, total_subs: int) -> dict:
    """측정 커버리지 메타. 분모는 26(창의적 사고 통합 후 하위역량 총수)."""
    pct = (total_measured / total_subs) if total_subs else 0.0
    return {
        "measured": total_measured,
        "total": total_subs,
        "ratio": round(pct, 3),
        "label": f"측정 {total_measured} / {total_subs}",
        "is_low_confidence": pct < 0.40,   # 40% 미만 → 재진단 권고
    }


def competency_is_reference(measured_subs: int, total_subs: int) -> bool:
    """대역량 커버리지 50% 미만 → '참고치' 배지."""
    if total_subs <= 0:
        return True
    return (measured_subs / total_subs) < 0.50


def score_shutdown(none_competencies: int, measured_total: int,
                   subs_total: int = 26) -> bool:
    """T4(레거시): 종합 점수 셧다운 — 절대 측정 수 기준.
      ① 대역량 3개 이상 미측정(None)  ② 전체 측정률 40% 미만(measured<11/26)

    ⚠️ V-6: 절대값(measured<11) 기준은 경계에서 불안정하다 — 동일 대상자
    반복 진단에서 measured 5~14 로 흔들려 정식/부분 리포트가 오락가락한다.
    신규 경로는 score_suppressed_structural 을 쓴다(이 함수는 회귀 보존용).
    """
    if none_competencies >= 3:
        return True
    threshold = subs_total * 0.40  # 26*0.4 = 10.4 → measured<11
    return measured_total < threshold


# V-6: 구조적 셧다운 기준 — 절대 측정 수가 아니라 '깊이+분산'으로 판정.
#   정식 발행(종합점수 산출)은 '대역량 MIN_QUAL_COMPS 개 이상에서 각
#   MIN_PER_COMP 건 이상 measured' 일 때만. 개별 하위역량의 drop↔Lv.1 변동
#   (±1~2건)에 흔들리지 않는다. 김보통 3회 실측: 자격 대역량 1·2·5 →
#   경계(3)에서 넓은 간격 → 반복 진단 간 안정.
#   🚨 임계를 '낮춰' 정식 발행을 늘리는 방향이 아니다 — 산발적 measured
#   (대역량당 1건)로는 정식 발행되지 않도록 오히려 구조를 요구한다.
MIN_QUAL_COMPS = 3   # 정식 발행에 필요한 '자격 대역량' 최소 수
MIN_PER_COMP = 2     # 자격 대역량이 되려면 대역량당 measured 최소 건수


def score_suppressed_structural(comp_measured_counts: list[int],
                                min_qual_comps: int = MIN_QUAL_COMPS,
                                min_per_comp: int = MIN_PER_COMP) -> bool:
    """[레거시/회귀 보존] 자격 대역량(measured ≥ min_per_comp) 이 min_qual_comps
    개 미만이면 True. V-6(1) 로 발행 게이트에서 물러남 — qualifying 임계(3)가
    실측 분포(2~3) 한복판이라 경계에서 진동. 신규 경로는 measured_total 기반
    composite_shown 을 쓴다. 이 함수는 단위 테스트 회귀 보존용으로만 남긴다.

    comp_measured_counts: 대역량별 measured 하위역량 수 리스트.
    """
    qualifying = sum(1 for c in (comp_measured_counts or []) if c >= min_per_comp)
    return qualifying < min_qual_comps


# V-6(1): 종합 섹션(종합점수·레이더·상대비교) 표시 게이트.
#   qualifying 임계(0~5, 경계 2~3에서 진동) 대신 measured_total(0~26, 전형
#   분포 8~12에서 임계 18까지 넉넉)로 판정 → 전형 세션은 임계 근처에 없어
#   경계 뒤집힘이 구조적으로 소멸. 종합점수는 '넓은 커버리지'에서만 유효하다는
#   측정 무결성과도 부합(측정 10/26로 낸 평균을 26 종합처럼 오해시키지 않는다).
#   🚨 임계 18 은 김보통 flat 프로파일 하나로 정한 '잠정값' — 파일럿의 measured
#      분포로 확정한다. env(COMPOSITE_MIN_MEASURED)로 오버라이드.
import os as _os  # noqa: E402

COMPOSITE_MIN_MEASURED = int(_os.getenv("COMPOSITE_MIN_MEASURED", "18"))


def composite_shown(measured_total: int,
                    threshold: int = COMPOSITE_MIN_MEASURED) -> bool:
    """종합 점수가 '정식'인가 — measured_total ≥ threshold 일 때만 True.

    B(2026-09-29): 이름은 호환을 위해 유지하지만 의미는 '정식/참고치 구분'이다.
    종합 점수·레이더는 항상 보이고, False 면 '참고치' 배지만 붙는다(숨김 금지).
    """
    return int(measured_total or 0) >= threshold


def composite_mode(measured_total: int,
                   threshold: int = COMPOSITE_MIN_MEASURED) -> str:
    """종합 점수 표기 모드: 'official'(정식) | 'reference'(참고치)."""
    return "official" if composite_shown(measured_total, threshold) else "reference"


# ── (2026-10-29 P2-2) 레벨 라벨 · (P2-3) 근거 미확보 = 1.0 정책 ───────────────────────────────
LEVEL_LABELS = {1: "Lv.1 인식", 2: "Lv.2 수행", 3: "Lv.3 관리·설계", 4: "Lv.4 조직 확산"}
UNCONFIRMED_LABEL = "사례 미확인"
UNCONFIRMED_SCORE = 1.0   # 측정 불가 칸은 척도 바닥(빈칸 없음, 재응시 없음)
NOT_EXPLORED_LABEL = "시간 내 다루지 못한 항목"   # (2026-11-04 BEI 결정 9 → 2026-11-06 P7-2) 관리자·린트 구분용. 리더 리포트에서는 '사례 미확인' 1.0 과 같은 라벨·점수


# ── (2026-12-02 P20-1) 중간 점수(1.5 / 2.5 / 3.5) — 스위치 FM_HALF_LEVEL=1 일 때만 ─────────────────────
#   저장되는 level 은 정수 그대로다. 게이트가 '윗 단계 일부 확인'(upper_partial)을 붙인 칸만 점수가 level + 0.5 가 된다.
def half_level_on() -> bool:
    return _os.getenv("FM_HALF_LEVEL") == "1"


# ── (2026-12-10 P26-1) 5점 척도 — 스위치 FM_SCALE5=1 일 때만. 꺼져 있으면 이 파일의 계산·이름표는 종전과 같다 ──────────────
#   하위역량 수준은 정수 1~5, 사이 표시(1.5 / 2.5 / 3.5 / 4.5)는 수준 + 0.5. 영역 점수 = 하위역량 평균(가점 미가산), 종합 = 영역 평균.
#   FM_HALF_LEVEL 과 함께 켜져 있으면 분석 쪽(게이트·판정기·병합·원장)은 5점 척도를 따른다. 대화 쪽·추천 교육은 이 스위치를 보지 않는다(뒤 단계).
SCALE5_SUB_MAX = 5


def scale5_on() -> bool:
    return _os.getenv("FM_SCALE5") == "1"


def marks_on() -> bool:
    """사이 표시(n.5)를 쓰는 경로인가 — 중간 점수(FM_HALF_LEVEL) 또는 5점 척도(FM_SCALE5)."""
    return scale5_on() or half_level_on()


def sub_level_max() -> int:
    """하위역량 수준의 상한 — 5점 척도면 5, 아니면 4."""
    return SCALE5_SUB_MAX if scale5_on() else 4


# 이름표(사용자 결정 2026-12-10). 자기관리 셋과 신뢰형성·동기부여·공감은 Lv.4 체계적 실천 / Lv.5 긍정적 영향.
LEVEL_LABELS_S5 = {1: "Lv.1 인식", 2: "Lv.2 수행", 3: "Lv.3 기준 수립", 4: "Lv.4 팀 정착", 5: "Lv.5 조직 확산"}
LEVEL_LABELS_S5_OWN = {4: "Lv.4 체계적 실천", 5: "Lv.5 긍정적 영향"}


def _s5_own_label(sub_name: str | None, chapter: str | None) -> bool:
    from diag_project.data.half_levels import BEST_IN_SCOPE_CHAPTERS
    from diag_project.data.scale5 import SUB_TYPES
    return SUB_TYPES.get(sub_name or "") in ("self", "best") or bool(chapter and chapter in BEST_IN_SCOPE_CHAPTERS)


def _level_label_s5(level, half: bool, sub_name: str | None, chapter: str | None) -> str | None:
    import math
    n = int(max(1, min(SCALE5_SUB_MAX, math.ceil(float(level) - 0.5))))       # n.5 는 내림
    # (2026-12-10 P26-6) 이름표는 점수를 내림한 단계다 — 사이 표시(n.5)에 'Lv.n+' 를 붙이지 않는다(3.5 → 'Lv.3 기준 수립'). half 인자는 호환을 위해 받는다.
    return (LEVEL_LABELS_S5_OWN.get(n) if _s5_own_label(sub_name, chapter) else None) or LEVEL_LABELS_S5.get(n)


def level_from_score(score) -> int | None:
    """점수 → 정수 수준(1~4). n.5 는 내림(3.5 → Lv.3) — round() 는 3.5 → 4, 2.5 → 2 라서 쓰지 않는다. 그 밖의 값은 종전처럼 가장 가까운 정수."""
    if score is None:
        return None
    import math
    return int(max(1, min(4, math.ceil(float(score) - 0.5))))


# (2026-12-03 P23-8) 범위 내 최선형(자기관리 셋)의 Lv.4 이름표 — 이 하위역량의 4.0 은 팀 밖·조직으로 퍼뜨린 것이 아니라 본인의 습관·계획이
#   체계적으로 세워져 실천되는 것이다(사용자 결정). 자기관리 영역의 영역 이름표도 Lv.4 일 때 같은 이름. 중간 점수 스위치가 켜져 있을 때만.
LEVEL4_BEST_LABEL = "Lv.4 체계적 실천"


def _best_scope_label(sub_name: str | None, chapter: str | None) -> bool:
    if not half_level_on():
        return False
    from diag_project.data.half_levels import BEST_IN_SCOPE_CHAPTERS, BEST_IN_SCOPE_SUBS
    return bool(sub_name and sub_name in BEST_IN_SCOPE_SUBS) or bool(chapter and chapter in BEST_IN_SCOPE_CHAPTERS)


def level_label(level, half: bool = False, *, sub_name: str | None = None, chapter: str | None = None) -> str | None:
    """하위역량 레벨(1~4) → 표시 라벨. None 이면 None. half=True(윗 단계 일부 확인)면 'Lv.3+ 관리·설계' 꼴 — Lv.4 에는 붙이지 않는다.
    (P23-8) sub_name(하위역량 이름)·chapter(영역 열쇠)를 넘기면, 범위 내 최선형(자기관리)의 Lv.4 는 'Lv.4 체계적 실천'(스위치가 켜져 있을 때만)."""
    if level is None:
        return None
    if scale5_on():                                    # (P26-1) 다섯 수준 이름표 — 꺼져 있으면 아래 종전 그대로
        return _level_label_s5(level, half, sub_name, chapter)
    n = level_from_score(level)
    label = LEVEL_LABELS.get(n)
    if half and label and n < 4:
        return label.replace(f"Lv.{n}", f"Lv.{n}+", 1)
    if n == 4 and _best_scope_label(sub_name, chapter):
        return LEVEL4_BEST_LABEL
    return label


def competency_level_label(behavior_score, chapter: str | None = None) -> str | None:
    """대역량 행동지표 점수(1.0~4.0, 하위역량 평균) → 가장 가까운 레벨의 라벨. (P23-8) chapter 를 넘기면 자기관리 영역의 Lv.4 는 '체계적 실천'."""
    if behavior_score is None:
        return None
    if scale5_on():
        # (2026-12-10 P26-6) 5점 척도의 영역 이름표는 내림이다(round 금지 — 3.5 → 4, 2.5 → 2 가 된다). 자기관리 영역만 4 이상에서 체계적 실천 / 긍정적 영향.
        from diag_project.services.report_scale import area_label
        return area_label(chapter, behavior_score)
    return level_label(round(float(behavior_score)), chapter=chapter)
