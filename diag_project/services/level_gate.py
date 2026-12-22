"""레벨 서술 매칭 게이트 (T-A 확장).

기존 D트랙 근거 검증 게이트(인용문 ↔ Lv.4 서술 매칭)를 '모든 레벨 판정'으로
확장한다. 판정기가 서술의 유창함이 아니라 competencies.py 의 레벨 서술과
대조해 레벨을 확정하도록 강제한다.

  현재: evidence → (주제 매칭) → sub_key → (유창함) → level
  수정: evidence → (주제 매칭) → sub_key → (levels[N] 서술 대조) → level
        매칭 실패 시 한 단계 낮추고 재검증. 최하위에서도 실패하면 measured=False.

효율을 위해 대역량 단위로 배치 검증(측정된 하위역량들을 한 번의 LLM 호출로
판정)한다. LLM 이 없으면(단위 테스트 등) 게이트를 건너뛰고 claimed_level 을
그대로 둔다(보수적: 판사 없이 강등하지 않음).
"""
import re
import asyncio
import json
import logging
import os
from typing import Any, Dict

from diag_project.data.competencies import COMPETENCY_FRAMEWORK

logger = logging.getLogger(__name__)

# 게이트 호출 동시성 상한. 과거엔 Semaphore(1) 로 전역 직렬화했다(심층분석 5건
# 병렬 중 게이트까지 겹쳐 빈 응답이 나던 시기 — 이후 max_tokens 8192 로 원인
# 해소). 2026-09-29 item6: outer 3회 병렬화로 게이트가 최대 15건이 되자 직렬
# 게이트(건당 25~40초)가 리포트 시간의 대부분을 차지해, 상한을 env 로 연다.
# 전체 분석 호출은 llm_service 의 ANALYSIS_CONCURRENCY 세마포어가 따로 묶는다.
def _gate_concurrency() -> int:
    try:
        return max(1, int(os.getenv("GATE_CONCURRENCY", "15")))
    except (TypeError, ValueError):
        return 15


_GATE_SEM_STATE: Dict[str, Any] = {"loop": None, "sem": None}


def _gate_semaphore() -> asyncio.Semaphore:
    """이벤트 루프마다 1개(모듈 import 시 생성하면 테스트 루프 교체에 깨진다)."""
    loop = asyncio.get_running_loop()
    if _GATE_SEM_STATE["loop"] is not loop:
        _GATE_SEM_STATE["loop"] = loop
        _GATE_SEM_STATE["sem"] = asyncio.Semaphore(_gate_concurrency())
    return _GATE_SEM_STATE["sem"]


def level_reference(competency_key: str, sub_name: str) -> Dict[int, str]:
    """해당 하위역량의 레벨(1~4) 서술 + 행동 예시를 합쳐 반환.

    게이트가 evidence 를 대조할 '기준 서술'. 없으면 빈 dict.
    (P26-1) 5점 척도의 본문은 data/scale5.CRITERIA 를 쓴다(_build_gate_body_s5) — 이 함수는 그 경로에서 '기준이 있는 하위역량인가'의 확인에만 쓰인다.
    """
    comp = COMPETENCY_FRAMEWORK.get(competency_key) or {}
    for ind in (comp.get("indicators") or {}).values():
        if ind.get("name") == sub_name:
            levels = ind.get("levels") or {}
            examples = ind.get("examples") or {}
            out: Dict[int, str] = {}
            for lv in (1, 2, 3, 4):
                desc = str(levels.get(lv, "")).strip()
                ex = str(examples.get(lv, "")).strip()
                out[lv] = (desc + ("\n" + ex if ex else "")).strip()
            return out
    return {}


def _build_gate_prompt(items: list) -> str:
    """배치 게이트 프롬프트 전문(정적 지시 + 본문) — 테스트·로그용. 실제 호출은 _build_gate_body + GATE_SYSTEM(system, cache)."""
    return gate_system() + "\n\n" + _build_gate_body(items)


async def _call_gate_llm(llm, prompt: str, episodes_text: str = ""):
    """(2026-10-29 P2-4) llm(prompt, system) 을 지원하면 정적 지시를 system 으로 넘기고, 1인자 콜러블(테스트·구형)은 전문을 넘긴다.
    (2026-11-06 P6) 사례 전문 블록은 세 번째 인자(별도 캐시 블록) — 2인자 콜러블이면 본문 앞에 이어 붙인다."""
    import inspect
    try:
        n_params = len(inspect.signature(llm).parameters)
    except (TypeError, ValueError):
        n_params = 1
    _sys = gate_system()                # (P20-1) FM_HALF_LEVEL=1 이면 중간 단계 규칙이 든 지시문
    if n_params >= 3:
        return await llm(prompt, _sys, episodes_text or None)
    body = (episodes_text + "\n\n" + prompt) if episodes_text else prompt
    if n_params >= 2:
        return await llm(body, _sys)
    return await llm(_sys + "\n\n" + body)


def _episodes_block_for(items: list) -> str:
    """(P6) 배치의 사례 전문 블록(사례 하나는 한 번만, [사례 A]…). 항목에 사례가 없으면 빈 문자열."""
    from diag_project.services.episode_context import assign_letters, episodes_block
    letters = assign_letters(items)
    for it in items:
        it["_letters"] = [letters[e["id"]] for e in (it.get("episodes") or [])]
    return episodes_block(items, letters)


def _build_gate_body(items: list) -> str:
    """배치 게이트 본문. items: [{sub_name, evidence, claimed_level, ref, episodes?}].
    (P6) 항목에 사례가 있으면 '[사례 참조] 사례 A 의 일부 — 레벨은 사례 A 전체의 행동으로' 한 줄을 붙인다(사례 전문은 _episodes_block_for)."""
    if _s5_on():                                         # (P26-1) 5점 척도 — 항목마다 아홉 문장과 유형
        return _build_gate_body_s5(items)
    blocks = []
    half = _half_on()
    for i, it in enumerate(items, 1):
        ref = it["ref"]
        ref_txt = "\n".join(f"  · Lv.{lv}: {ref.get(lv, '')}" for lv in (1, 2, 3, 4))
        if half:                                     # (P20-1) 이 하위역량의 중간 기준 문장(채택된 것이 있을 때만)
            from diag_project.data.half_levels import half_criteria
            _hc = half_criteria(it["sub_name"])
            if _hc:
                ref_txt += "\n[중간 기준]\n" + "\n".join(f"  · Lv.{lv}+: {_hc[lv]}" for lv in (1, 2, 3) if _hc.get(lv))
            # (P22 B-1) 범위 내 최선형 — 이 항목에는 규칙 9 와 Lv.3+ 의 팀 밖 조건 대신 아래 기준을 쓴다(해당 항목에만 싣는다)
            from diag_project.data.half_levels import is_best_in_scope, level4_criterion
            if is_best_in_scope(it["sub_name"]) and level4_criterion(it["sub_name"]):
                ref_txt += f"\n[범위 내 최선형] 이 항목에는 규칙 11 을 적용한다.\n  · Lv.4: {level4_criterion(it['sub_name'])}"
            # (2026-12-07 P24c) 3.5 를 팀 안에서 보는 항목(디지털 활용 능력) — Lv.3+ 문장에 팀 밖 조건이 없다. 규칙 10 의 팀 밖 조건을 이 항목에만 걷는다(Lv.4 는 규칙 9 그대로)
            from diag_project.data.half_levels import HALF3_IN_TEAM_NOTE, half3_in_team
            if half3_in_team(it["sub_name"]) and _hc.get(3):
                ref_txt += "\n" + HALF3_IN_TEAM_NOTE
        ev_txt = "\n".join(f"  - {e}" for e in it["evidence"])
        letters = it.get("_letters") or []
        ep_line = (f"\n[사례 참조] 위 인용은 사례 {', '.join(letters)} 의 일부다 — 어디를 보라는 표시일 뿐이며, 레벨은 그 사례 전체에서 리더가 실제로 한 행동으로 판정한다."
                   if letters else "")
        blocks.append(
            f"[{i}] 하위역량: {it['sub_name']} (판정기 주장 레벨: Lv.{it['claimed_level']})\n"
            f"[레벨 기준 서술]\n{ref_txt}\n[리더 발화(근거)]\n{ev_txt}{ep_line}"
        )
    body = "\n\n".join(blocks)
    if half:
        return (
            f"{body}\n\n"
            '출력(JSON, 마크다운 금지): {"results": [{"idx": <번호>, '
            '"supported_level": <0~4 정수>, "category": "구체행동|태도|일반화|부재", '
            '"reason": "판정 근거 한 줄", "upper_partial": <true|false>, '
            '"upper_quote": "<upper_partial 이 true 일 때만 — 윗 단계 행동이 드러난 리더 발화 원문, 아니면 빈 문자열>", '
            '"upper_target": "<Lv.3 + 표시일 때만 — upper_quote 안에서 팀 밖 대상을 가리키는 낱말을 글자 그대로, 아니면 빈 문자열>"}]}'
        )
    return (
        f"{body}\n\n"
        '출력(JSON, 마크다운 금지): {"results": [{"idx": <번호>, '
        '"supported_level": <0~4>, "category": "구체행동|태도|일반화|부재", '
        '"reason": "판정 근거 한 줄"}]}'
    )


# (2026-10-29 P2-4) 게이트 정적 지시 — system 으로 보내 42콜에 걸쳐 prompt cache 를 공유한다(본문만 호출마다 다름).
GATE_SYSTEM = (
        "당신은 BEI(행동사건면접) 채점 감사관이다. 아래 각 하위역량에 대해, "
        "제시된 '리더 발화'가 어느 레벨의 '기준 서술'에 실제로 부합하는지 "
        "냉정하게 판정하라.\n\n"
        "🚨 판정 원칙 (엄격 적용):\n"
        "1. BEI 근거는 '구체 행동 사례'여야 한다 = 시점 + 상황 + 리더가 실제로 "
        "한 행동. 아래는 근거가 아니므로 supported_level=0:\n"
        "   · 태도·신념 진술('~가 중요하다고 생각합니다')\n"
        "   · 일반화 서술('보통 제가 직접 처리하는 편입니다')\n"
        "   · 부재 진술('그런 경험은 없습니다') — 오히려 낮은 수준의 신호\n"
        "2. 구체 행동 사례라면, 그 행동이 '실제로 도달한 가장 높은 레벨'을 고른다. "
        "서술이 유창하다고 레벨을 올리지 말 것. 기준 서술과의 '행동 수준' 일치만 본다.\n"
        "3. 레벨 n 은 'Lv.n 서술의 핵심 행동'이 근거 문장에 실제로 있을 때만 준다. Lv.n 요건이 일부라도 "
        "결락이면 Lv.n-1 이다. '~는 없지만/부족하지만 Lv.n 이 더 맞다' 식으로 상위 레벨을 주지 말 것 — "
        "사유에 결락을 적었으면 레벨은 n-1 이어야 한다.\n"
        "4. 단 n-1 이 Lv.1 이면: Lv.1 서술(역할 인식 부재·단기 수습 같은 부정형)이 발화에 실제로 맞을 때만 1, "
        "아니면 2 다.\n"
        "5. 주장 레벨보다 높게 올리지 말 것(게이트는 강등 또는 유지만 한다). 구체 행동 사례가 아니면(태도·일반화·부재) 0.\n"
        "6. (설계 = Lv.3) 리더가 기준·틀·지표·절차를 직접 제안해 팀이 채택했다는 행동이 근거 문장에 있으면 Lv.3 을 유지한다 — "
        "기존 기준을 따라 점검·공유만 한 것은 Lv.2, 제안한 틀이 팀의 합의·운영 방식이 된 것은 Lv.3. 목표치·점검 주기 같은 세부가 "
        "비어 있다는 이유로 Lv.3 → Lv.2 로 강등하지 말 것(그 결락은 Lv.4 를 주지 않는 이유다).\n"
        "7. (사례 단위 판정) '[사례 전문]' 블록이 주어지면 인용은 어디를 보라는 표시일 뿐이다 — 레벨은 그 사례 전체에서 리더가 실제로 한 "
        "행동으로 판정한다. 같은 사례를 여러 하위역량이 가리키면 각 하위역량의 기준 서술에 해당하는 행동이 그 사례에 '실제로' 있는지 "
        "따로 본다(한 사례가 모든 칸을 자동으로 올리지 않는다). 사례에 없는 행동은 상상하지 않는다. 사례 블록이 없는 항목은 인용만으로 판정한다.\n"
        "8. (사례 묶기) 한 항목이 사례를 여럿 가리키면, 같은 대역량 챕터의 사례끼리만 합쳐 요건을 볼 수 있다. 다른 챕터에서 온 사례는 "
        "단독 근거로만 쓰고, 다른 사례와 합쳐 요건을 채우지 않는다.\n"
        "9. (Lv.4 범위) Lv.4 는 행동의 범위가 팀 밖(타 부서·다른 팀·전사·조직 단위·외부 기관)일 때만 준다. 팀 안의 구성원·직군끼리 만든 "
        "장치(합동 리뷰·규칙·도구·교육)는 아무리 정착했어도 Lv.3 이 상한이다. 사유에 팀 밖 대상이 없으면 Lv.4 를 쓰지 않는다."
)


# ── (2026-12-02 P20-1) 중간 점수 — FM_HALF_LEVEL=1 일 때만 쓰는 지시문. 끄면 GATE_SYSTEM 그대로(정수 채점) ──────────────
#   규칙 9 를 '팀 밖 범위'에서 '조직의 공식 제도·정책으로 정해져 퍼짐'으로 좁히고, 규칙 10(윗 단계 일부 확인 표시)을 더한다.
_RULE9_HEAD = "9. (Lv.4 범위)"
_RULE9_HALF = (
    "9. (Lv.4 범위) Lv.4 는 리더가 만든 방식이 시범 운영이나 두 부서 사이의 합의를 넘어 조직의 공식 제도·정책으로 정해지고 여러 조직으로 퍼졌다는 "
    "사실이 사례에 있을 때만 준다. 팀 안의 구성원·직군끼리 만든 장치(합동 리뷰·규칙·도구·교육)는 아무리 정착했어도 Lv.3 이 상한이다. "
    "리더가 직접 팀 밖으로 넓히고 그 운영을 맡고 있어도 조직의 공식 제도·정책이 아니면 Lv.4 가 아니다(규칙 10 의 Lv.3 + 표시). "
    "사유에 팀 밖 대상이 없으면 Lv.4 를 쓰지 않는다.\n"
    "10. (윗 단계 일부 확인) supported_level 은 지금처럼 정수로 낸다. 그 수준이 1~3 이고 바로 윗 단계의 핵심 행동 가운데 일부가 리더 본인의 구체적인 "
    "행동으로 사례에 있으면 upper_partial=true 로 표시하고, 그 행동이 드러난 리더 발화를 upper_quote 에 원문 그대로 한 문장 이상 옮긴다"
    "(요약하거나 고쳐 쓰지 않는다). 해당하지 않으면 upper_partial=false, upper_quote 는 빈 문자열이다.\n"
    "   · Lv.1 + 표시: Lv.1 의 모습이 주로 보이지만 Lv.2 의 핵심 행동 하나가 리더 본인의 행동으로 확인된다.\n"
    "   · Lv.2 + 표시: Lv.2 는 충족하고 Lv.3 의 핵심 행동 둘 가운데 하나만 확인된다.\n"
    "   · Lv.3 + 표시: 팀에 자리 잡은 방식을 리더 본인이 직접 팀 밖으로 넓혔고, 넓힌 뒤의 운영도 본인이 맡고 있다. 조직의 공식 제도·정책은 아니다. "
    "넓히기만 하고 넓힌 뒤의 운영이 없으면 표시하지 않는다. 다른 부서가 따라 쓰게 된 경위에 리더 본인의 행동이 없으면 표시하지 않는다. "
    "넓힌 뒤의 운영이란 넓힌 뒤에도 리더 본인이 계속 맡는 일(진행·집계·점검·보완)이다. 넓히는 과정에서 한 설명·안내·교육은 운영으로 세지 않는다. "
    "upper_quote 에는 팀 밖 대상이 드러난 문장을 넣는다. 그 팀 밖 대상을 가리키는 낱말을 upper_quote 안의 글자 그대로 upper_target 에 적는다 — "
    "리더 자신의 팀이나 팀원을 가리키는 말은 팀 밖 대상이 아니다.\n"
    "   · upper_quote 는 이 항목 하위역량의 근거 사례에서 나온 리더 발화여야 한다. 다른 하위역량을 다룬 사례의 발화로 표시하지 않는다.\n"
    "   · 태도·의도·계획·남이 한 일은 윗 단계 행동으로 세지 않는다. 사례에 없는 행동을 짐작해 표시하지 않는다.\n"
    "   · 항목에 [중간 기준] 이 있으면 그 문장이 이 하위역량의 기준이다.\n"
    "   · 규칙 3 으로 한 단계 내린 경우에도, 내리기 전 단계의 핵심 행동 일부가 리더 본인의 행동으로 확인되면 표시한다.\n"
    "   · 표시는 주장 레벨과 무관하다(supported_level 이 주장 레벨과 같아도 붙일 수 있다). Lv.4 와 0 에는 붙이지 않는다.\n"
    # (2026-12-02 P22 B-1) 범위 내 최선형 — 확산이 어울리지 않는 하위역량(자기관리 등)은 그 역량의 범위 안에서 최선을 4.0 으로 본다(사용자 결정)
    "11. (범위 내 최선형) 항목에 [범위 내 최선형] 표시가 있으면 그 항목에는 규칙 9 와 규칙 10 의 Lv.3 + 표시 조건(팀 밖으로 넓힘, 넓힌 뒤의 운영, "
    "팀 밖 대상이 드러난 인용)을 적용하지 않고 그 항목에 적힌 기준을 따른다.\n"
    "   · Lv.4: 그 하위역량 Lv.4 서술의 핵심 행동이 구체적인 계획·습관·방식으로 세워져 있고 실제로 실천되고 있을 때 준다. 기간·주기·기록 같은 구체가 "
    "리더 발화에 있어야 한다. 한두 번 해 본 것, 하겠다는 생각이나 계획만 있는 것은 Lv.4 가 아니다. 팀 밖 확산이나 조직의 공식 제도는 요구하지 않는다.\n"
    "   · Lv.3 + 표시: Lv.3 은 충족하고 Lv.4 핵심 행동의 일부만 확인될 때 붙인다([중간 기준]의 Lv.3+ 문장). upper_quote 에는 그 행동이 드러난 "
    "리더 발화를 넣는다.\n"
    "   · 그 밖의 규칙(구체 행동 사례, 결락이면 한 단계 아래, 주장 레벨보다 올리지 않음, 근거 사례의 발화만 인용)은 그대로 따른다."
)
assert _RULE9_HEAD in GATE_SYSTEM
GATE_SYSTEM_HALF = GATE_SYSTEM[:GATE_SYSTEM.index(_RULE9_HEAD)] + _RULE9_HALF
# (2026-12-07 P24c) v6 — 인재육성 2.5·디지털 활용 능력 3.5 문장과 그 항목의 [Lv.3+ 는 팀 안 기준] 줄. 기준 글은 캐시 열쇠에 들어가지 않으므로 버전으로 가른다
# (2026-12-09 P24-4) v7 — 디지털 활용 능력 2.5 문장
HALF_PROMPT_VERSION = "2026-12-09.half-v7"       # 중간 단계 판정의 캐시 버전 — 정수 채점(스위치 꺼짐)의 캐시 열쇠는 그대로 둔다. (P22) v3: 범위 내 최선형(규칙 11) · (P23) v4: 범위 내 최선형을 자기관리 셋으로


# ── (2026-12-10 P26-1) 5점 척도 — FM_SCALE5=1 일 때만 쓰는 지시문. 끄면 위의 GATE_SYSTEM / GATE_SYSTEM_HALF 그대로 ──────────────
#   공통 틀(사용자 결정 2026-12-10): Lv.3 기준 수립 · Lv.4 팀 정착(종전 Lv.3 서술) · Lv.5 조직 확산(공식 제도, 세 부서 이상 또는 전사).
#   규칙 1~5·7·8 은 그대로 두고, 규칙 6(설계 = Lv.3)을 '다섯 수준의 뜻'으로, 규칙 9 를 Lv.5 범위로 바꾸고 10~13 을 더한다.
#   종전 규칙 6(리더가 기준·절차를 제안해 팀의 방식이 됨)은 이제 Lv.4 의 충분조건이다.
_RULE6_HEAD = "6. (설계 = Lv.3)"
_RULE7_HEAD = "7. (사례 단위 판정)"
# (P26-4 수정 3) 팀원을 상대로 하는 일곱 — 규칙 6·13 의 풀이에 이름으로 싣는다(코드 확인은 두지 않는다)
_S5_TEAM_FACING_TXT = "목표설정 및 공유·권한위임·코칭 및 피드백·인재육성·갈등관리·팀워크 촉진(협업)·업무분장"
_RULE6_S5 = (
    "6. (다섯 수준의 뜻) 항목마다 [수준 기준]에 Lv.1 ~ Lv.5 와 그 사이 표시(Lv.n+)의 문장이 있다. 그 문장이 그 하위역량의 기준이고, 공통된 뜻은 아래와 같다.\n"
    "   · Lv.2 수행: 기본 행동을 수행했다. 기존 기준을 따라 점검·공유만 한 것은 Lv.2 다.\n"
    "   · Lv.3 기준 수립: 리더가 기준이나 방식을 직접 만들었고 실제로 적용해 봤다(한 번이어도 된다).\n"
    "   · Lv.4 팀 정착: 그 기준·방식이 팀의 방식으로 자리 잡았다 — 팀이 그 방식을 받아들여 쓰게 됐다는 내용이 리더 발화에 있으면 충분하다"
    "(팀이 그렇게 하기로 했다는 내용, 또는 회의·점검·업무가 그 방식으로 진행됐다는 내용 가운데 하나). 기간이 얼마나 됐는지, 지금도 계속하고 있는지의 "
    "증거는 요구하지 않는다. 리더가 기준·틀·지표·절차를 직접 제안해 팀이 채택했고 그것이 팀의 합의·운영 방식이 됐다는 내용이 있으면 Lv.4 로 충분하다"
    "(목표치·점검 주기 같은 세부가 비어 있다는 이유로 내리지 않는다). "
    "[수준 기준]의 문장이 무엇이 받아들여져야 하는지를 따로 적은 항목은 그 문장을 따른다 — 변화관리는 변화 추진 방식이 아니라 변화 자체, "
    "곧 대상자들이 바뀐 방식을 쓰게 됐는지를 본다. "
    "팀원을 상대로 하는 하위역량(" + _S5_TEAM_FACING_TXT + ")의 Lv.4 는 그 방식이 팀의 정해진 방식(규칙·순서·틀·정기 회의, 또는 팀원 여럿이 "
    "그 방식으로 일함)이 된 것이 발화에 있어야 한다 — 한 팀원이 한 건에서 동의하거나 따른 것은 Lv.3 이고, 두 사람 이상 또는 두 번 이상이면 Lv.3 + 표시다. "
    "'팀원 여럿이 그 방식으로 일함'은 팀원들이 그 방식을 따라 일하는 것을 말하며, 리더가 여러 팀원에게 일을 나눠 준 것만으로는 해당하지 않는다.\n"
    "   · Lv.5 조직 확산: 조직의 공식 제도로 정해져 세 부서 이상 또는 전사에서 쓰인다(규칙 9).\n"
    "   [수준 기준]의 Lv.4 문장은 그 행동이 팀의 방식으로 자리 잡았을 때의 모습이다. 문장의 행동이 한 번 있었을 뿐 팀이 그 방식을 받아들여 쓰게 됐다는 내용이 없으면 "
    "Lv.4 가 아니다 — Lv.3 이하의 문장으로 판정한다.\n"
    "   '노력했다'는 판정 낱말로 쓰지 않는다. 위의 행동이 리더 발화에 있는지로만 판정한다.\n"
)
_RULE9_S5 = (
    "9. (Lv.5 범위) Lv.5 는 리더가 만든 방식이 조직의 공식 제도·정책으로 정해져 세 부서 이상 또는 전사에서 쓰인다는 사실이 사례에 있을 때만 준다. "
    "다른 부서가 실제로 쓰게 된 것, 한두 부서의 공식 제도로 정해진 것은 Lv.5 가 아니다(규칙 10 의 Lv.4 + 표시). "
    "팀 안에서 자리 잡은 것은 아무리 정착했어도 Lv.4 가 상한이다 — 이 상한은 Lv.5 를 두고 하는 말이다. Lv.4 + 표시는 규칙 10·12 를 따르며, "
    "[유형]이 자기 범위 안·그 역량 안에서 최선·정의서 기준인 항목의 Lv.4 + 표시와 Lv.5 는 이 규칙이 아니라 규칙 12 와 그 항목 [수준 기준]의 문장을 따른다. "
    "[수준 기준]의 낱말 — '여러 부서'는 세 부서 이상 또는 전사, '한두 사람'은 1~2명, '여러 사람'은 3명 이상 또는 팀 전체를 뜻한다.\n"
    "10. (사이 표시) supported_level 은 정수로 낸다. 그 수준이 1~4 이고 그 항목의 Lv.n+ 문장에 해당하는 내용이 리더 본인의 구체적인 행동으로 사례에 있으면 "
    "upper_partial=true 로 표시하고, 그 행동이 드러난 리더 발화를 upper_quote 에 원문 그대로 한 문장 이상 옮긴다(요약하거나 고쳐 쓰지 않는다). "
    "해당하지 않으면 upper_partial=false, upper_quote 는 빈 문자열이다.\n"
    "   · Lv.1 + 표시: Lv.1 의 모습이 주로 보이지만 Lv.2 의 기본 행동 하나가 리더 본인의 행동으로 확인된다.\n"
    "   · Lv.2 + 표시: Lv.2 의 행동을 스스로 되풀이해 하고 있다. 본인이 만든 기준·방식은 발화에 없다(있으면 Lv.3 이다).\n"
    "   · Lv.3 + 표시: 직접 만든 기준·방식을 팀의 것으로 만들려는 행동(공유·설명·설득·시범 적용·점검 가운데 하나 이상)이 발화에 있다. "
    "팀이 그 방식을 받아들여 쓰게 됐는지는 발화에 없다(있으면 Lv.4 다). 그 항목의 Lv.3+ 문장이 이와 다르면 그 문장을 따른다"
    "(팀원을 상대로 하는 하위역량은 직접 만든 기준·방식을 두 사람 이상 또는 두 번 이상 적용했거나 팀에 기준으로 알린 것이다).\n"
    "   · Lv.4 + 표시: 팀에 자리 잡은 방식이 팀 밖으로 나갔다 — 다른 부서가 실제로 쓰거나(넓힌 뒤의 운영을 리더 본인이 맡았는지는 따지지 않는다) "
    "한두 부서의 공식 제도로 정해졌다. 결과를 알리거나 자료를 전달한 데서 그치면 표시하지 않는다. "
    "'다른 부서가 실제로 쓴다'는 그 부서가 그 방식을 자기 업무나 이후의 공동 업무에 계속 쓰게 된 것을 말한다 — 공동 과업 한 건에서 일정을 공유하거나 "
    "역할을 나눠 진행한 것은 협업이며 Lv.4 의 범위다(표시하지 않는다). upper_quote 에는 팀 밖 대상이 드러난 문장을 넣고, "
    "그 팀 밖 대상을 가리키는 낱말을 upper_quote 안의 글자 그대로 upper_target 에 적는다 — 리더 자신의 팀이나 팀원을 가리키는 말은 팀 밖 대상이 아니다. "
    "[유형]이 디지털인 항목만 그 항목의 Lv.4+ 문장이 이와 달라도 그 문장을 따른다(팀 안 자동화 — 규칙 12).\n"
    "   · Lv.4 + 표시의 근거는 Lv.4 의 근거와 다른 행동이어야 한다 — 한 행동을 Lv.4 와 표시에 두 번 세지 않는다. 예외: 그 한 행동이 처음부터 팀 밖을 "
    "포함한 것(부서 간 절차를 만들어 다른 부서가 실제로 쓰는 것)이면 Lv.4 는 충족된 것으로 보고 같은 문장을 upper_quote 와 level_quote 에 함께 써도 된다. "
    "이 줄은 [유형]이 정의서 기준인 항목에도 적용한다 — upper_quote 가 level_quote 와 같은 일의 앞뒤(한 결정·한 조치의 앞 대목과 뒤 대목)이면 표시하지 않는다.\n"
    "   · upper_quote 는 이 항목 하위역량의 근거 사례에서 나온 리더 발화여야 한다. 다른 하위역량을 다룬 사례의 발화로 표시하지 않는다.\n"
    "   · 태도·의도·계획·남이 한 일은 표시의 근거로 세지 않는다. 사례에 없는 행동을 짐작해 표시하지 않는다.\n"
    "   · 규칙 3 으로 한 단계 내린 경우에도, 내린 수준의 Lv.n+ 문장에 해당하면 표시한다.\n"
    "   · 표시는 주장 레벨과 무관하다(supported_level 이 주장 레벨과 같아도 붙일 수 있다). Lv.5 와 0 에는 붙이지 않는다.\n"
    "11. (팀 밖 근거의 출발) Lv.4 + 표시와 Lv.5 는 그 방식의 출발에 리더 본인의 행동(제안·설계)이 발화에 있을 때만 준다. 다른 부서가 쓰게 된 경위나 "
    "제도가 된 경위에 리더 본인의 행동이 없으면, 팀 밖 이야기는 빼고 팀 안에서 확인되는 근거로만 수준을 정한다.\n"
    "12. (유형) 항목에 [유형] 줄이 있으면 아래를 따른다. [유형] 줄이 없는 항목은 규칙 6·9·10·11 그대로다.\n"
    "   · 자기 범위 안: 규칙 6·9·11 과 규칙 10 의 표시 풀이를 적용하지 않고 그 항목 [수준 기준]의 문장만 따른다. "
    "Lv.3 + 표시는 자기만의 방식·습관을 지금도 하고 있으나 정해진 주기나 기록·기간이 발화에 없을 때다 — '가능한 한', '요즘도', '꾸준히' 같은 말은 주기가 아니다. "
    "Lv.4 는 무엇을 언제 하는지가 정해져 있고 (가) 정해진 주기(매주·달마다·분기마다·○○할 때마다 등)와 (나) 기록(적어 둠·점검표 등) 또는 이어 온 기간(몇 달·몇 년)이 "
    "둘 다 리더 발화에 있을 때 준다(중심성은 그 항목 Lv.4 문장대로 — 정해진 기준이 있고 압박이 올 때마다 여러 번 적용). "
    "자기관리 세 하위역량의 Lv.4 이상은 근거 사례에 리더 본인을 돌아보거나 본인의 방식을 점검한 주기·기록이 있을 때만 준다. "
    "업무·과정·지표를 점검하는 절차(주간 점검 회의, 관리표, 수강생 설문)는 여기에 해당하지 않는다 — 그런 절차의 주기·기록만 있으면 Lv.4 를 주지 않는다"
    "(중심성은 리더 본인이 압박 앞에서 지키는 기준과 그 적용이 그 항목 Lv.4 문장대로 확인될 때이며, 압박과 무관한 업무 점검 절차는 그 근거가 아니다). "
    "Lv.4 + 표시와 Lv.5 는 Lv.4 를 채운 것이 전제이고, 그 자기관리 실천에서 비롯된 긍정적인 변화가 팀이나 주변에 생긴 것이 발화에 있을 때다 — "
    "Lv.4 에 못 미치면 그런 변화가 있어도 그 변화로 표시하지 않는다. 팀 밖 확산이나 조직의 공식 제도는 요구하지 않는다.\n"
    "   · 그 역량 안에서 최선: Lv.3 부터는 규칙 6 의 공통된 뜻과 규칙 10 의 표시 풀이를 적용하지 않고 그 항목 [수준 기준]의 문장을 따른다. "
    "Lv.3 + 표시는 그 행동을 되풀이해(여러 번 또는 여러 사람에게) 실천하고 있으나 주기·기록이 드러나지 않을 때다. "
    "Lv.4 는 본인의 방식이 구체적으로 세워져 실천되고 있을 때 주며, 주기나 기록 같은 "
    "구체가 리더 발화에 있어야 한다(팀 정착은 요구하지 않는다). Lv.4 + 표시와 Lv.5 는 그로 인해 상대에게 생긴 변화가 발화에 있을 때다"
    "(규칙 9·11 과 팀 밖 대상은 적용하지 않는다).\n"
    "   · 행동 확인 또는 기준 수립: Lv.2 + 표시부터 Lv.3 + 표시까지 [수준 기준]의 문장을 따른다 — Lv.3 은 그 행동(질문으로 스스로 방향을 찾게 한 코칭, 상대에 따라 "
    "전달 방식을 바꾼 행동)이 한 번(한 사람·한 건) 확인됐거나 기준·방식을 직접 만들어 한 건에 적용했을 때, Lv.3 + 표시는 그 행동을 반복(여러 번 또는 여러 상대)했거나 "
    "팀에 기준으로 알렸을 때다. 나머지는 규칙 그대로다.\n"
    "   · 정의서 기준: Lv.4 는 [수준 기준] Lv.4 문장의 행동이 팀의 계획·과제에 반영된 것이 발화에 있으면 충분하다. "
    "Lv.4 + 표시와 Lv.5 는 [수준 기준]의 문장을 따른다 — 팀 안에서 한 행동도 그 문장에 해당하면 인정한다"
    "(규칙 9 의 범위와 상한, 규칙 10 의 Lv.4 + 풀이, 팀 밖 대상을 가리키는 낱말은 적용하지 않는다). 다만 규칙 10 의 '다른 행동'은 적용한다 — "
    "Lv.4 + 표시의 근거가 Lv.4 의 근거와 같은 일의 앞뒤이면 표시하지 않는다.\n"
    "   · 실행력: Lv.2 + 표시부터 Lv.4 + 표시까지 규칙 6 의 공통된 뜻과 규칙 10 의 표시 풀이를 적용하지 않고 [수준 기준]의 문장을 따른다"
    "(Lv.3 에 기준 수립을, Lv.4 에 팀 정착을 요구하지 않는다). Lv.4 + 표시의 팀 밖 대상 낱말은 규칙 10 대로 적는다. Lv.5 는 규칙 9 그대로다.\n"
    "   · 디지털: Lv.4 + 표시는 [수준 기준]의 문장을 따른다 — 팀 안에서 본인이 만든 도구 간 연계·자동화도 해당한다(규칙 9 의 상한은 이 표시를 막지 않는다. "
    "팀 밖 대상을 가리키는 낱말은 요구하지 않는다). Lv.5 는 규칙 9 그대로다.\n"
    "13. (Lv.4 이상의 인용) supported_level 이 4 또는 5 이면 그 수준의 [수준 기준] 문장에 해당하는 내용이 드러난 리더 발화를 level_quote 에 원문 그대로 "
    "한 문장 이상 옮긴다(Lv.4 라면 팀이 그 방식을 받아들여 쓰게 된 것이 드러난 문장 — 팀원을 상대로 하는 하위역량은 팀의 정해진 방식(규칙·순서·틀·정기 회의, 또는 "
    "팀원 여럿이 그 방식으로 일함)이 드러난 문장, [유형]이 자기 범위 안·그 역량 안에서 최선이면 세워진 방식과 그 주기·기록이 드러난 문장 — 자기인식·회복탄력성은 "
    "아래 줄을 따른다, "
    "[유형]이 실행력이면 장애를 치우고 목표를 달성한 것이 드러난 문장, [유형]이 정의서 기준이면 그 행동이 팀의 계획·과제에 반영된 것이 드러난 문장). "
    "level_quote 는 위에 보여 준 같은 영역 사례의 리더 발화이면 된다(이 하위역량을 다룬 사례 밖이어도 된다 — upper_quote 는 규칙 10 대로 이 하위역량의 "
    "근거 사례여야 한다). 다만 [유형]이 자기 범위 안·그 역량 안에서 최선인 항목의 level_quote·level_quote2(주기·기록·기간이 드러난 문장)는 이 하위역량의 "
    "근거 사례에서 나온 리더 발화여야 한다 — 다른 하위역량을 다룬 사례에 나온 주기·기록·기간은 이 항목의 Lv.4 근거로 세지 않는다. supported_level 이 5 이면 그 제도를 쓰는 팀 밖 대상을 가리키는 낱말을 level_quote 안의 글자 그대로 "
    "level_target 에 적는다([유형]이 자기 범위 안·그 역량 안에서 최선·정의서 기준이면 빈 문자열). supported_level 이 3 이하이면 둘 다 빈 문자열이다.\n"
    "   · 자기인식·회복탄력성의 Lv.4·Lv.5: 주기가 드러난 문장과 기록(또는 이어 온 기간)이 드러난 문장을 옮긴다. 한 문장에 둘이 다 있으면 그 문장을 level_quote 에 넣고, "
    "서로 다른 문장이면 하나는 level_quote 에, 다른 하나는 level_quote2 에 넣는다(두 문장까지 — 사례 안에서 서로 떨어져 있어도 된다). 리더 발화에 그런 문장이 있으면 "
    "다른 문장 말고 그 문장을 고른다. 변화가 드러난 문장은 level_quote·level_quote2 에 넣지 않고 upper_quote 에 넣는다(Lv.5 이면 upper_partial 은 false 로 둔 채 "
    "upper_quote 에만 적는다). 그 밖의 항목과 supported_level 이 3 이하인 항목은 level_quote2 를 빈 문자열로 둔다."
)
assert _RULE6_HEAD in GATE_SYSTEM and _RULE7_HEAD in GATE_SYSTEM
GATE_SYSTEM_S5 = (GATE_SYSTEM[:GATE_SYSTEM.index(_RULE6_HEAD)] + _RULE6_S5
                  + GATE_SYSTEM[GATE_SYSTEM.index(_RULE7_HEAD):GATE_SYSTEM.index(_RULE9_HEAD)] + _RULE9_S5)
S5_GATE_VERSION = "2026-12-22.s5-gate-v7"        # (P31-2) v7 — 규칙 12 자기 범위 안: Lv.4 이상은 리더 본인을 돌아보거나 본인의 방식을 점검한 주기·기록이 있을 때만(업무·과정·지표 점검 절차는 해당 없음). (P30-2) v6 — 규칙 13: 주기·기록·기간이 드러난 수준 인용(자기 범위 안·그 역량 안에서 최선)은 그 하위역량의 근거 사례에서만. (P26-5) v5 — 자기인식·회복탄력성의 수준 인용 두 문장(level_quote2)·'다른 부서가 실제로 쓴다'의 뜻(공동 과업 한 건의 협업은 Lv.4)·'팀원 여럿이 그 방식으로 일함'의 뜻. (P26-2) v2 — 규칙 6(Lv.4 = 팀이 받아들여 쓰게 됨)·9(상한의 뜻·유형 예외·낱말)·10·12·13. (P26-3) v3 — 표시의 근거는 Lv.4 와 다른 행동·정의서 기준 Lv.4·변화관리. (P26-4) v4 — 팀원 상대 일곱의 Lv.4·정의서 기준에도 다른 행동·코칭과 의사소통 Lv.3·자기관리 Lv.4(주기 + 기록 또는 기간)·수준 인용의 범위. 5점 척도 게이트 규칙의 캐시 버전 — 기준 문장의 버전(data/scale5.SCALE5_VERSION)과 함께 열쇠에 들어간다

# [유형] 줄에 쓰는 이름 — 규칙 12 의 낱말과 같아야 한다. 확산형(spread)은 줄을 싣지 않는다(규칙 그대로)
S5_TYPE_NOTE = {"self": "자기 범위 안", "best": "그 역량 안에서 최선", "repeat3": "행동 확인 또는 기준 수립",
                "defn": "정의서 기준", "exec": "실행력", "digital": "디지털"}
# 코드 확인 — Lv.4 + 표시에 팀 밖 대상 낱말을 확인하는 유형 / Lv.5 에 팀 밖 대상 낱말을 확인하는 유형 / Lv.4·5 에 기간·주기·기록을 확인하는 유형
S5_MARK4_OUTSIDE = frozenset({"spread", "repeat3", "exec"})
S5_LV5_OUTSIDE = frozenset({"spread", "repeat3", "exec", "digital"})
S5_CONCRETE = frozenset({"self", "best"})
# (P26-4 수정 5) 자기인식·회복탄력성의 Lv.4·Lv.5 — 수준 인용에 주기 낱말과 (기록 또는 기간) 낱말이 둘 다 있어야 한다. 없으면 Lv.3 + 표시(3.5).
#   '가능한 한'·'요즘도'·'꾸준히'·'지금도'는 주기가 아니다. 중심성과 그 역량 안에서 최선 셋은 종전 판별(S5_CONCRETE) 그대로다.
S5_CYCLE_SUBS = frozenset({"자기인식", "회복탄력성"})
_S5_CYCLE_RE = re.compile(r"(?<!저)(?<!사람)(?<!팀원)(?<!구성원)(?<!직원)(?<!각자)(?<!부서)(?<!팀)마다|매\s*(일|주|달|월|분기|반기|년|해)|격주|"
                          r"정기적|정기\s*(회의|점검|면담|미팅|모임)|주기적|주기로|분기에\s*한|반기에\s*한|(한|두)\s*달에\s*(한|두|\d)|일\s*년에\s*(한|두|\d)|"
                          r"(일|한)?\s*주(일)?에\s*(한|두|세|\d)\s*(번|차례|회)|하루에\s*(한|두|\d)\s*(번|차례|회)")
_S5_RECORD_RE = re.compile(r"기록|적어\s*(두|놓|왔|서)|적어둔|메모|일지|일기|노트|수첩|점검표|체크리스트|문서|양식|"
                           r"(진행|관리|일정|계획)표|(?<![가-힣])표(를|로|에|가|는)"
                           # (2026-12-11 P26-10 8) 적은 것을 장 수로 말한 꼴('한 장으로 적고', '열네 장을 모아') — p269h 회복탄력성의 인용이 이 목록에 걸리지 않았다
                           r"|(?<![가-힣])(?:[한두세네]|다섯|여섯|일곱|여덟|아홉|열(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉)?|스무|\d{1,3})\s*장(?:으로|에|씩|을|째)")
_S5_PERIOD_RE = re.compile(r"((?<!\d)\d{1,2}|[한두세네]|다섯|여섯|일곱|여덟|아홉|열|몇|수)\s*(달|개월|해|년)\s*(째|동안|치|넘게|간|전부터|이상|가까이)|"
                           r"몇\s*(달|개월|해|년)|수\s*(개월|년)|반년|(작년|지난해|재작년|올해\s*초|연초)부터"
                           # (P26-10 8) 한자어 수사로 센 해('이 년째', '일 년 반째') — 종전 목록은 고유어 수사와 숫자만 봤다
                           r"|(?<![가-힣])(?:일|이|삼|사|오|육|칠|팔|구|십)\s*년\s*(?:반\s*)?(?:째|동안|넘게|간|전부터|이상|가까이)")


def _s5_on() -> bool:
    from diag_project.services.scoring import scale5_on
    return scale5_on()


def _marks_on() -> bool:
    """사이 표시(n.5)를 쓰는 경로인가 — 5점 척도 또는 중간 점수."""
    return _s5_on() or _half_on()


def s5_type(sub_name: str | None) -> str:
    from diag_project.data.scale5 import SUB_TYPES
    return SUB_TYPES.get(sub_name or "", "spread")


def _s5_examples(sub_name: str) -> Dict[int, str]:
    """역량 정의서의 Lv.1·Lv.2 행동 예시(한 줄로). Lv.3·Lv.4 예시는 5점 척도에서 수준의 뜻이 달라져 싣지 않는다."""
    for comp in COMPETENCY_FRAMEWORK.values():
        for ind in (comp.get("indicators") or {}).values():
            if ind.get("name") == sub_name:
                ex = ind.get("examples") or {}
                return {lv: " ".join(str(ex.get(lv, "")).split()) for lv in (1, 2) if str(ex.get(lv, "")).strip()}
    return {}


_S5_ROWS = (("1.0", "Lv.1"), ("1.5", "Lv.1+"), ("2.0", "Lv.2"), ("2.5", "Lv.2+"), ("3.0", "Lv.3"),
            ("3.5", "Lv.3+"), ("4.0", "Lv.4"), ("4.5", "Lv.4+"), ("5.0", "Lv.5"))


def _build_gate_body_s5(items: list) -> str:
    """(P26-1) 5점 척도 게이트 본문 — 항목마다 [유형](확산형이 아니면)·[수준 기준] 아홉 문장·[행동 예시 Lv.1·Lv.2]·근거."""
    from diag_project.data.scale5 import CRITERIA
    blocks = []
    for i, it in enumerate(items, 1):
        sub = it["sub_name"]
        crit = CRITERIA.get(sub) or {}
        _note = S5_TYPE_NOTE.get(s5_type(sub))
        type_line = f"[유형] {_note}\n" if _note else ""
        ref_txt = "\n".join(f"  · {lab}: {crit.get(k, '')}" for k, lab in _S5_ROWS)
        ex = _s5_examples(sub)
        ex_txt = ("\n[행동 예시 — Lv.1·Lv.2]\n" + "\n".join(f"  · Lv.{lv}: {ex[lv]}" for lv in sorted(ex))) if ex else ""
        ev_txt = "\n".join(f"  - {e}" for e in it["evidence"])
        letters = it.get("_letters") or []
        ep_line = (f"\n[사례 참조] 위 인용은 사례 {', '.join(letters)} 의 일부다 — 어디를 보라는 표시일 뿐이며, 레벨은 그 사례 전체에서 리더가 실제로 한 행동으로 판정한다."
                   if letters else "")
        blocks.append(
            f"[{i}] 하위역량: {sub} (판정기 주장 레벨: Lv.{it['claimed_level']})\n"
            f"{type_line}[수준 기준]\n{ref_txt}{ex_txt}\n[리더 발화(근거)]\n{ev_txt}{ep_line}"
        )
    body = "\n\n".join(blocks)
    return (
        f"{body}\n\n"
        '출력(JSON, 마크다운 금지): {"results": [{"idx": <번호>, '
        '"supported_level": <0~5 정수>, "category": "구체행동|태도|일반화|부재", '
        '"reason": "판정 근거 한 줄", "upper_partial": <true|false>, '
        '"upper_quote": "<upper_partial 이 true 일 때만 — Lv.n+ 문장에 해당하는 행동이 드러난 리더 발화 원문, 아니면 빈 문자열>", '
        '"upper_target": "<Lv.4 + 표시일 때만 — upper_quote 안에서 팀 밖 대상을 가리키는 낱말을 글자 그대로, 아니면 빈 문자열>", '
        '"level_quote": "<supported_level 이 4 또는 5 일 때만 — 그 수준이 드러난 리더 발화 원문, 아니면 빈 문자열>", '
        '"level_quote2": "<자기인식·회복탄력성의 Lv.4·Lv.5 에서 주기 문장과 기록(또는 기간) 문장이 서로 다른 문장일 때만 — 둘째 문장 원문, 아니면 빈 문자열>", '
        '"level_target": "<supported_level 이 5 일 때만 — level_quote 안에서 팀 밖 대상을 가리키는 낱말을 글자 그대로, 아니면 빈 문자열>"}]}'
    )


def _half_on() -> bool:
    from diag_project.services.scoring import half_level_on
    return half_level_on()


def _is_best(sub_name: str | None) -> bool:
    from diag_project.data.half_levels import is_best_in_scope
    return is_best_in_scope(sub_name)


def gate_system() -> str:
    """게이트 정적 지시문 — FM_SCALE5=1 이면 다섯 수준 규칙, FM_HALF_LEVEL=1 이면 중간 단계 규칙이 든 것."""
    if _s5_on():
        return GATE_SYSTEM_S5
    return GATE_SYSTEM_HALF if _half_on() else GATE_SYSTEM


def _half_parts() -> tuple:
    """캐시 열쇠의 중간 단계·5점 척도 성분 — 켜져 있을 때만 붙는다(꺼진 경로의 기존 캐시 열쇠 보존)."""
    if _s5_on():
        from diag_project.data.scale5 import SCALE5_VERSION
        return (f"s5:{S5_GATE_VERSION}:{SCALE5_VERSION}",)
    return (HALF_PROMPT_VERSION,) if _half_on() else ()


# (evidence, sub_key, claimed_level) → 게이트 판정 캐시 (중복 호출 제거).
#   §3: 프로세스 내 in-mem(_GATE_CACHE) + 파일 영속(analysis_cache)의 2단.
#   프롬프트를 바꾸면 GATE_PROMPT_VERSION 을 올려 캐시를 무효화한다.
_GATE_CACHE: Dict[tuple, Dict[str, Any]] = {}
# 진행 중인 게이트 판정(키 → Future[verdict|None]). outer run 이 순차일 땐 뒤 run
# 이 앞 run 의 판정을 캐시로 재사용했다. 병렬이면 같은 (근거, 레벨) 후보가 동시에
# 게이트로 들어올 수 있어, 먼저 나간 판정을 기다려 공유한다(중복 호출·판정 갈림
# 방지). 실패(None)면 기다린 쪽이 직접 다시 판정한다 — 순차에서 pending 이
# 캐시되지 않아 다음 run 이 재시도하던 것과 같다.
_INFLIGHT: Dict[tuple, "asyncio.Future"] = {}
GATE_MAX_RETRIES = 3  # 지수 백오프 재시도 횟수
GATE_VOTES_DEFAULT = 3  # (2026-10-23 D) 같은 근거 5회 측정: 업무계획 [2,3,X,X,2] 처럼 2개 레벨에 걸쳐 3표 중앙값으로 고정
# (2026-11-02 P3 비용) 적응 투표 — 먼저 2표를 받고, 두 표가 일치한 칸은 그대로, 갈린 칸만 남은 표를 그 칸에 한정해 받는다.
#   an_cache5 실측: 54칸 중 53칸이 1·2표 일치 → 게이트 콜 ~1/3 절감. GATE_VOTES_ADAPTIVE=0 이면 전부 n표.
GATE_VOTES_ADAPTIVE = os.getenv("GATE_VOTES_ADAPTIVE", "1") != "0"


def vote_agrees(a: Dict[str, Any] | None, b: Dict[str, Any] | None) -> bool:
    """두 표가 같은 판정인가(탈락 여부·검증 레벨). pending 이 있으면 불일치로 본다."""
    if not a or not b or a.get("pending") or b.get("pending"):
        return False
    return (bool(a.get("dropped")) == bool(b.get("dropped")) and a.get("verified_level") == b.get("verified_level")
            and bool(a.get("upper_partial")) == bool(b.get("upper_partial")))      # (P20-1) 반 단계 표시가 갈려도 불일치 → 세 번째 표
GATE_PROMPT_VERSION = "2026-11-06.v4-scope"       # (P6 승인 반영) 규칙 8(같은 챕터 사례만 묶기)·9(Lv.4 는 팀 밖 범위) — 게이트 캐시 무효화
# (2026-10-23 E) claude 경로의 게이트 캐시만 새 판정 규칙 버전으로 가른다 — gemini 키(420f1341 캐시)는 그대로 둔다(사용자 결정).
# (2026-12-07 P24c) v4 — 인재육성 Lv.1·Lv.2 서술·예시, 디지털 활용 능력 Lv.3 서술·예시가 바뀌었다([레벨 기준 서술]은 캐시 열쇠에 들어가지 않는다).
#   스위치가 꺼진 claude 경로의 캐시도 이 값으로 갈린다. gemini 열쇠(GATE_PROMPT_VERSION)는 그대로 둔다(종전 결정).
GATE_PROMPT_VERSION_CLAUDE = "2026-12-07.v4-criteria"   # E-2: 결락 → n-1, Lv.1 은 부정형 서술이 맞을 때만


def _cache_key(competency_key: str, sub: str, evidence, claimed: int,
               provider: str | None = None, ep_hash: str = "") -> tuple:
    # (2026-10-15) provider 성분: gemini 는 빈 튜플(기존 키 보존), claude 는 별도 키.
    from diag_project import llm_provider as _lp
    return (competency_key, sub, "|".join(evidence or []), int(claimed or 1),
            *_lp.cache_key_parts(provider), *_claude_version_parts(provider), ep_hash or "", *_half_parts())


def _claude_version_parts(provider: str | None) -> tuple:
    from diag_project import llm_provider as _lp
    return (GATE_PROMPT_VERSION_CLAUDE,) if _lp.resolve_session(provider) == _lp.CLAUDE else ()


def _persist_key(competency_key: str, sub: str, evidence, claimed: int,
                 provider: str | None = None, ep_hash: str = "") -> str:
    from diag_project.services import analysis_cache as _ac
    from diag_project import llm_provider as _lp
    # T-1: temperature·thinkingBudget 을 키에 포함(파라미터 다르면 캐시 갈림).
    #   현재 게이트는 temp=0·thinking=dynamic.
    # (2026-10-15) provider 성분(gemini 빈 튜플 → 기존 gemini 캐시 그대로, claude 는 별도 캐시).
    return _ac.make_key(GATE_PROMPT_VERSION, competency_key, sub,
                        "|".join(evidence or []), int(claimed or 1),
                        os.getenv("ANALYSIS_TEMPERATURE", "temp0"),
                        f"tb{os.getenv('GATE_TB', 'dyn')}",
                        *_lp.cache_key_parts(provider), *_claude_version_parts(provider), ep_hash or "", *_half_parts())


# (2026-10-23 E-2) 사유 검증 — "~는 없지만/부족하나 … Lv.n" 처럼 결락 요건을 적고도 n 을 줬으면 n-1 로 내린다.
#   같은 문장 안에서 더 높은 레벨(Lv.n+1 이상)의 결락을 말한 것은 정상(그 레벨을 안 준 이유)이라 건드리지 않는다.
#   n-1 이 Lv.1 이면 Lv.1 서술 일치를 알 수 없으므로 2 에 둔다(규칙 4).
_CONCESSION_RE = re.compile(
    r"(없지만|없으나|없어도|없더라도|없는데도|않지만|않으나|않았지만|않더라도|못하지만|못했지만|부족하지만|부족하나|부족해도|"
    r"약하지만|약하나|약해도|미흡하지만|미흡하나|불충분하지만|불충분하나|"
    r"(부합하나|해당하나|맞으나|부합하지만|해당하지만|맞지만)[^.]{0,80}(없음|없다|없어|않음|않았|부족|미흡)|"
    r"다만[^.]{0,40}(없|않|부족|미흡|약하|불충분))"
)
# 문장 경계를 넘는 꼴: "… 근거는 없음. 그래도 Lv.3 …"
_CONCESSION_CROSS_RE = re.compile(r"(없음|없다|없었다|않음|않는다|부족하다|부족함)\.\s*(그래도|그러나|하지만|그렇지만|다만)[^.]{0,80}Lv\.?\s?(\d)")
_LV_RE = re.compile(r"Lv\.?\s?(\d)")


# (2026-11-06 P6 승인 반영) Lv.4 범위 검증 — 사유에 '팀 밖' 대상이 없으면 Lv.4 → Lv.3. p6b 팀워크(강사·운영·기획 합동 리뷰 = 팀 안 장치)가 4 로 갔다.
_OUTSIDE_TEAM_RE = re.compile(r"(타\s*부서|다른\s*부서|부서\s*간|타\s*팀|다른\s*팀|여러\s*팀|팀\s*밖|전사|회사\s*(전체|차원)|조직\s*(전체|단위|차원)|본부|사업부|"
                              r"외부\s*(기관|업체|파트너|강사진|조직)|협력사|고객사|계열사|경영진|임원진|유관\s*부서|현업\s*부서|사내\s*전체)")


def scope_fix(verified: int | None, reason: str) -> tuple:
    """(verified_level, fixed:bool, note). Lv.4 인데 사유에 팀 밖 범위 표지가 없으면 Lv.3."""
    if verified != 4:
        return verified, False, ""
    if _OUTSIDE_TEAM_RE.search(reason or ""):
        return verified, False, ""
    return 3, True, "Lv.4 범위 미충족(팀 안 장치) → Lv.3"


# (2026-12-02 P22 B-1) 범위 내 최선형의 Lv.4 확인 — 팀 밖 범위(scope_fix) 대신 '기간·주기·기록 같은 구체가 리더 발화에 있는가'를 본다.
#   근거 인용과 그 근거가 속한 사례의 리더 발화에 주기(…마다·매주·정기), 기간(몇 달째·몇 년 동안), 기록·문서(기록·표·양식·절차·규칙) 낱말이
#   하나도 없으면 Lv.4 → Lv.3. 낱말 기준의 넓은 판별이다(없을 때만 내린다).
_CONCRETE_RE = re.compile(r"마다|매\s*(일|주|달|월|분기|반기|년|해)|격주|정기|주기|반년|분기에\s*한|한\s*달에|일\s*년에|"
                          r"(\d+|[한두세네]|다섯|여섯|일곱|여덟|아홉|열|스물[가-힣]*|서른[가-힣]*)\s*(달|개월|해|년|주|분기)\s*(째|동안|치|넘게|간)|지금까지|지금도|"
                          r"기록|적어\s*(두|놓|왔)|문서|매뉴얼|양식|절차서?|규칙|수첩|노트|일지|표(를|로|에|가|는)")


def concrete_fix(verified: int | None, texts: list[str] | None) -> tuple:
    """(verified_level, fixed:bool, note). 범위 내 최선형 하위역량의 Lv.4 인데 리더 발화에 기간·주기·기록 같은 구체가 없으면 Lv.3."""
    if verified != 4:
        return verified, False, ""
    if any(_CONCRETE_RE.search(t or "") for t in (texts or [])):
        return verified, False, ""
    return 3, True, "Lv.4 구체 미충족(기간·주기·기록 없음) → Lv.3"


# (2026-12-02 P20-1 판정 3) 중간 점수 경로의 사유문은 윗 단계에 못 미치는 까닭('공식 제도로 정해졌다는 사실은 없고', '넓힌 뒤의 운영이 없어
#   표시하지 않는다')을 적는다 — 준 수준의 결락이 아니므로 그런 문장으로는 내리지 않는다. 스위치가 꺼져 있으면 이 판별을 쓰지 않는다.
_HALF_UPPER_RE = re.compile(r"윗\s*단계|표시|공식[^.]{0,12}(제도|정책)|제도·정책|정책으로|퍼졌|퍼지|확산|넓힌\s*뒤|넓히|팀\s*밖")


# (2026-12-10 P26-1) 5점 척도의 같은 판별 — 준 수준보다 윗 단계의 조건(기준 수립·팀 정착·팀 밖·공식 제도·주기와 기록·주변의 변화)에 못 미친다고 적은
#   문장은 준 수준의 결락이 아니다. (상한 수준, 낱말) — 준 수준이 상한 이하일 때만 윗 단계 이야기로 본다.
_S5_UPPER_BY_LEVEL = (
    (9, re.compile(r"윗\s*단계|표시")),
    (2, re.compile(r"기준·방식|기준이나\s*방식|직접\s*만[든들]|직접\s*정[한해]")),
    (3, re.compile(r"자리\s*잡|정착|계속\s*따르|팀의\s*방식|주기|기록|습관|받아들|쓰게\s*[됐된되]|바뀐\s*방식|정해진\s*방식|하기로|두\s*사람|두\s*번|여러\s*(번|사람)|되풀이|기준으로\s*알")),
    (4, re.compile(r"팀\s*밖|다른\s*부서|넓히|넓힌|퍼졌|퍼지|확산|공식[^.]{0,12}(제도|정책)|제도·정책|세\s*부서|전사|긍정적인?\s*변화|달라진")),
)
_S5_REPEAT_RE = re.compile(r"반복|여러\s*(번|사람|상대)|기준·방식|기준이나\s*방식|직접\s*만[든들]")   # 반복 또는 기준 수립 — 둘 가운데 하나만 있어도 Lv.3


def _upper_talk(text: str, verified: int, sub_name: str | None = None) -> bool:
    """사유문의 이 대목이 준 수준의 결락이 아니라 윗 단계에 못 미치는 까닭을 적은 것인가 — 사이 표시를 쓰는 경로에서만 True 가 될 수 있다."""
    if _s5_on():
        if any(verified <= lim and rx.search(text) for lim, rx in _S5_UPPER_BY_LEVEL):
            return True
        if verified == 3 and s5_type(sub_name) == "exec" and "달성" in text:      # (P26-2) 실행력 Lv.3 문장 자체가 '목표를 그대로 달성하지는 못함'이다
            return True
        return bool(verified == 3 and s5_type(sub_name) == "repeat3" and _S5_REPEAT_RE.search(text))
    return bool(_half_on() and _HALF_UPPER_RE.search(text))


def concession_fix(verified: int | None, reason: str, sub_name: str | None = None) -> tuple:
    """(verified_level, fixed:bool, note). 결락 서술 + 같은 레벨 수여 → n-1(최소 2). (P26-1) sub_name 은 5점 척도의 유형 판별에만 쓴다."""
    if not verified or verified < 2 or not reason:
        return verified, False, ""
    mx = _CONCESSION_CROSS_RE.search(reason)
    # (P20-1 판정 3) 결락을 적은 앞 문장까지 보고 윗 단계 이야기인지 가린다
    _mx_ctx = reason[reason.rfind(".", 0, mx.start()) + 1:mx.end()] if mx else ""
    if mx and int(mx.group(3)) == verified and not _upper_talk(_mx_ctx, verified, sub_name):
        new = max(2, verified - 1)
        if new != verified:
            return new, True, f"결락 서술 후 Lv.{verified} 수여 → Lv.{new} (E-2): {mx.group(0)[:80]}"
    for sent in re.split(r"(?<=[.!?。])\s+", reason):
        m = _CONCESSION_RE.search(sent)
        if not m:
            continue
        higher = [int(x) for x in _LV_RE.findall(sent) if int(x) > verified]
        if higher:
            continue                      # 상위 레벨 결락 언급 — 정상
        if _upper_talk(sent, verified, sub_name):
            continue                      # (P20-1 판정 3) 윗 단계·표시에 못 미치는 까닭을 적은 문장 — 정상
        new = max(2, verified - 1)
        if new == verified:
            return verified, False, ""
        return new, True, f"결락 서술 후 Lv.{verified} 수여 → Lv.{new} (E-2): {sent.strip()[:80]}"
    return verified, False, ""


# ── (2026-12-02 P20-1) '윗 단계 일부 확인' 표시의 코드 확인 ─────────────────────────────────────────
#   게이트 사유문용 판별(_OUTSIDE_TEAM_RE)은 '타 부서·부서 간' 같은 일반 낱말이라, 리더가 부서를 이름으로 부른 발화
#   (예: 어느 팀장에게 제안했다, 두 부서가 같이 한다)를 못 잡는다 — 인용 쪽에는 부서 이름 꼴을 더해서 본다.
_QUOTE_UNIT_RE = re.compile(r"(두|양|세|여러)\s*(부서|팀(?!원)|본부|조직)|(?<![가-힣])(?!우리|저희)[가-힣]{2,6}(팀|센터|지점)(장)?(님)?(에게|에|께|과|와|의|이|도|은|는|을|를|,|\s)")


def quote_outside_team(quote: str | None) -> bool:
    """인용에 팀 밖 대상이 드러나는가 — 기존 판별(_OUTSIDE_TEAM_RE) 또는 이름으로 부른 다른 부서·팀."""
    q = quote or ""
    return bool(_OUTSIDE_TEAM_RE.search(q) or _QUOTE_UNIT_RE.search(q))


# (2026-12-03 P23-2) Lv.3 + 표시의 팀 밖 대상 — 낱말 목록으로 인용을 읽던 것을, 게이트가 적어 낸 대상 낱말(upper_target)을 확인하는 것으로 바꿨다.
#   종전: 인용에 정해 둔 낱말(다른 부서·○○팀·두 부서 …)이 없으면 표시를 버렸다 — p21h 변화관리의 '지점 담당자들'을 읽지 못했다(P23 재분석: 3+ → 3.0).
#   지금: (a) 게이트가 적은 대상 낱말이 표시 인용에 글자 그대로 있고 (b) 그 낱말이 리더 자신의 팀을 가리키는 말이 아니면 통과.
#   종전 낱말 목록은 (b)의 보조 — 대상 낱말이 목록에 걸리면(다른 부서·○○팀장 …) 팀 밖으로 본다. 인용 원문 대조·근거 사례 조건은 그대로.
_OWN_TEAM_RE = re.compile(r"팀원|팀\s*구성원|(우리|저희|제|내|본)\s*(팀|부서|조직|구성원|직원)|팀\s*(내|안)(?![가-힣])|부서원|^(팀|구성원|직원)(들)?$|^(저|제|본인|리더)(\s|$)")


def _norm_target(s: str | None) -> str:
    return re.sub(r"[\s'\"‘’“”·,.]+", "", s or "")


# (2026-12-18 P30-2 1) 실행력 Lv.4 + 표시 — 섭외·계약한 상대(강사·업체)는 팀 밖 이해관계자로 세지 않는다. 기준 문장 s5-v6: 이미 섭외·계약한 강사·업체와
#   일정이나 조건을 다시 맞추는 일은 4.0 의 장애 제거다(12/18 실세션: 대상 낱말 '강사님께'가 통과해 4.5 가 됐다). 5점 척도의 실행력 항목에서만 쓴다.
S5_EXEC_HIRED_RE = re.compile(r"강사|업체")


def outside_target_ok(target: str | None, quote: str | None) -> bool:
    """게이트가 적은 팀 밖 대상 낱말이 받아들일 만한가 — 인용에 글자 그대로 있고, 리더 자신의 팀을 가리키는 말이 아니다."""
    t = _norm_target(target)
    if len(t) < 2 or t not in _norm_target(quote):
        return False
    if quote_outside_team((target or "").strip() + " "):       # 종전 낱말 목록에 걸리는 대상(다른 부서·○○팀장 …)은 팀 밖이다
        return True
    return not _OWN_TEAM_RE.search((target or "").strip())


def _episode_texts(eps: list | None) -> list[str]:
    out: list[str] = []
    for ep in eps or []:
        out.extend(str(t) for t in (ep.get("leader_texts") or []) if t)
        if not ep.get("leader_texts") and ep.get("text"):
            out.append(str(ep["text"]))
    return out


def _half_sources(it: dict) -> list[str]:
    """표시 인용을 대조할 리더 발화 원문 — 이 항목의 근거 인용과, 그 근거가 속한 사례의 리더 발화(다른 사례 것도 들어 있을 수 있다)."""
    return [str(e) for e in (it.get("evidence") or [])] + _episode_texts(it.get("episodes"))


def _half_own_sources(it: dict) -> list[str] | None:
    """(P20-1 판정 2) 이 하위역량의 근거 사례에서 나온 리더 발화 — 표시 인용은 여기에 있어야 한다. 근거 사례 정보가 없으면(own_episodes 없음) None
    → 종전처럼 _half_sources 전체로 대조한다."""
    own = it.get("own_episodes")
    return None if own is None else _episode_texts(own)


def half_mark(raw: Dict[str, Any], verified: int | None, level_changed: bool, sources: list[str],
              own_sources: list[str] | None = None, *, best_in_scope: bool = False, top: int = 4,
              deny_target: "re.Pattern | None" = None) -> Dict[str, Any]:
    """게이트가 낸 표시를 확인해 판정에 실을 칸을 만든다(순수 함수).
      통과: {"upper_partial": True, "upper_quote": 원문에 있는 문장}
      버림: {"upper_partial": False, "upper_rejected": "level"|"verbatim"|"case"|"scope", "upper_quote_raw": 게이트가 낸 인용}
      표시 없음: {"upper_partial": False}
    버리는 경우 — level: 수준이 0·4 이거나 코드 검증(결락 서술·Lv.4 범위)으로 수준이 바뀌었다 · verbatim: 인용이 리더 발화 원문에 없다 ·
    case: 인용이 원문에는 있지만 이 하위역량의 근거 사례가 아닌 다른 사례의 발화다(own_sources 가 주어졌을 때) ·
    scope: Lv.3 + 표시인데 팀 밖 대상이 확인되지 않는다((P22) 범위 내 최선형 하위역량 — best_in_scope — 에서는 이 확인을 하지 않는다.
      (P24c) 3.5 를 팀 안에서 보는 하위역량(half_levels.HALF3_IN_TEAM_SUBS)도 호출자가 best_in_scope=True 로 넘긴다 — 이 인자는 팀 밖 대상 확인만 끈다).
      (P23-2) 게이트가 대상 낱말(upper_target)을 적었으면 outside_target_ok 로 확인한다 — 인용에 글자 그대로 있고 리더 자신의 팀을 가리키는 말이 아니어야 한다.
      대상 낱말을 적지 않았으면(옛 캐시·누락) 종전처럼 인용을 낱말 목록으로 읽는다.
    (P26-1) top = 수준의 상한(기본 4). 5점 척도는 top=5 로 부른다 — 표시는 Lv.1~4 에 붙고, 팀 밖 대상 확인은 Lv.4 + 표시에 한다.
    (P30-2 1) deny_target — 팀 밖 대상으로 세지 않는 낱말(5점 척도의 실행력: 섭외·계약한 강사·업체). 대상 낱말(없으면 인용)이 여기에 걸리면 scope 로 버린다."""
    if raw.get("upper_partial") is not True:
        return {"upper_partial": False}
    raw_q = str(raw.get("upper_quote") or "").strip()
    rej = lambda why: {"upper_partial": False, "upper_rejected": why, "upper_quote_raw": raw_q[:300]}   # noqa: E731
    if not verified or verified >= top or level_changed:
        return rej("level")
    # 원문 대조 — 통째로 맞으면 그대로, 아니면 문장으로 나눠 원문에 있는 문장만(한 문장 이상) 남긴다
    _sents = [s for s in re.split(r"(?<=[.!?。])\s+", raw_q) if s.strip()]
    _match = lambda src: filter_verbatim([raw_q], src, max_n=1) or filter_verbatim(_sents, src, max_n=3)   # noqa: E731
    kept = _match(sources)
    if not kept:
        return rej("verbatim")
    if own_sources is not None:             # (판정 2) 그 하위역량의 근거 사례에서 나온 문장만 남긴다 — 없으면 표시를 버린다
        kept = _match(own_sources)
        if not kept:
            return rej("case")
    quote = " ".join(kept)
    target = str(raw.get("upper_target") or "").strip()
    if verified == top - 1 and not best_in_scope:
        if not (outside_target_ok(target, quote) if target else quote_outside_team(quote)):
            return {**rej("scope"), **({"upper_target": target[:60]} if target else {})}
        if deny_target is not None and deny_target.search(target or quote):
            return {**rej("scope"), **({"upper_target": target[:60]} if target else {})}
    return {"upper_partial": True, "upper_quote": quote[:300], **({"upper_target": target[:60]} if (target and verified == top - 1 and not best_in_scope) else {})}


def s5_cycle_parts(quote: str | None) -> tuple:
    """(주기, 기록, 기간) 낱말이 인용에 있는가.
    (P26-5 수정 1) 한 낱말을 주기와 기간에 두 번 세지 않는다 — 주기로 센 낱말(어절)에 걸친 기간 낱말은 세지 않는다('반년마다'는 주기 하나)."""
    q = quote or ""
    cyc = [m.span() for m in _S5_CYCLE_RE.finditer(q)]
    cyc_words = [w.span() for w in re.finditer(r"\S+", q) if any(w.start() < e and s < w.end() for s, e in cyc)]
    period = any(not any(m.start() < e and s < m.end() for s, e in cyc_words) for m in _S5_PERIOD_RE.finditer(q))
    return bool(cyc), bool(_S5_RECORD_RE.search(q)), period


def s5_cycle_ok(quote: str | None) -> bool:
    """(P26-4 수정 5) 수준 인용에 주기 낱말과 (기록 또는 기간) 낱말이 둘 다 있는가. (P26-5 수정 2) 인용이 두 문장이면 합친 글로 본다.
    (2026-12-11 P26-10 8) 주기 낱말 확인을 뺐다 — 기록 또는 기간 낱말만 본다. 주기('○○이 끝나면 사흘 안에' 같은 정해진 계기 포함)는 게이트가 판정한다.
      p269h 회복탄력성: '과정이 끝나면 사흘 안에 한 장 · 이 년째 · 열네 장'이 주기 낱말 목록에 없어 코드에서 내려갔다(4.0 → 3.5)."""
    _cyc, rec, per = s5_cycle_parts(quote)
    return bool(rec or per)


def s5_level_check(raw: Dict[str, Any], verified: int | None, sub_name: str, sources: list[str],
                   own_sources: list[str] | None = None, chapter_sources: list[str] | None = None) -> tuple:
    """(2026-12-10 P26-1) 5점 척도의 Lv.4·Lv.5 코드 확인(순수 함수). 반환 (verified_level, fixed:bool, note, 판정에 실을 칸).
      ① 인용 — 게이트가 낸 level_quote 가 리더 발화 원문에 있어야 한다. 없으면 Lv.3.
         (P26-4 수정 4) 사례 원장이 있으면(own_sources 가 주어짐) 이 배치에 보여 준 같은 영역 사례의 리더 발화(chapter_sources)에 글자 그대로 있으면 된다 —
         그 하위역량으로 연 사례 밖이어도 된다. 다른 영역 사례의 발화는 인정하지 않는다(까닭 case). chapter_sources 가 없으면 종전처럼 own_sources 로 본다.
         (P30-2 2) 유형이 자기 범위 안·그 역량 안에서 최선이면(수준 인용이 주기·기록·기간 문장) 이 하위역량의 근거 사례(own_sources)에 있어야 한다.
      ② 기간·주기·기록 — 유형이 자기 범위 안·그 역량 안에서 최선이면 리더 발화에 그런 낱말이 있어야 한다(종전 concrete_fix 와 같은 판별). 없으면 Lv.3.
         (P26-4 수정 5) 자기인식·회복탄력성은 수준 인용 안에 주기 낱말과 (기록 또는 기간) 낱말이 둘 다 있어야 한다. 없으면 Lv.3 으로 내리고
         3.5 표시를 붙이게 한다(판정에 실을 칸의 force_upper — 호출 쪽이 표시로 옮긴다. 까닭 cycle).
         (P26-5 수정 2) 게이트가 둘째 문장(level_quote2)을 냈으면 두 인용을 합쳐서 본다 — 주기 문장과 기록(또는 기간) 문장이 서로 떨어져 있어도 된다.
      ③ 팀 밖 대상 — Lv.5 이고 유형이 확산형(반복 또는 기준 수립 포함)·실행력·디지털이면 게이트가 적은 대상 낱말(level_target)이 인용에 글자 그대로 있고
         리더 자신의 팀을 가리키는 말이 아니어야 한다(대상 낱말이 없으면 인용을 낱말 목록으로 읽는다). 아니면 Lv.4.
    Lv.3 이하는 그대로 돌려준다. 통과하면 {"level_quote": 원문에 있는 문장, "level_target": 대상 낱말(Lv.5)}, 내리면 {"level_rejected": 까닭, "level_quote_raw": …}."""
    if verified not in (4, 5):
        return verified, False, "", {}
    typ = s5_type(sub_name)
    raw_q = str(raw.get("level_quote") or "").strip()
    # (2026-12-18 P30-2 2) 주기·기록·기간 근거(자기 범위 안·그 역량 안에서 최선의 수준 인용)는 이 하위역량의 근거 사례에서 나온 것만 인정한다 —
    #   같은 영역의 다른 사례에서 끌어오지 않는다(12/18 실세션: 공감 4.0 의 주기가 신뢰형성 사례의 '한 달에 한 번 면담'이었다).
    #   팀이 쓰게 됨 같은 그 밖의 수준 인용은 종전대로 같은 영역 사례면 된다.
    own_only = typ in S5_CONCRETE and own_sources is not None

    def _verify(q: str) -> tuple:
        _sents = [x for x in re.split(r"(?<=[.!?。])\s+", q) if x.strip()]
        _match = lambda src: filter_verbatim([q], src, max_n=1) or filter_verbatim(_sents, src, max_n=3)   # noqa: E731
        k = _match(sources)
        if not k:
            return [], "verbatim"
        if own_sources is not None:
            k = _match(chapter_sources if (chapter_sources is not None and not own_only) else own_sources)
            if not k:
                return [], "case"
        return k, ""

    kept, why = _verify(raw_q)
    if why:
        return 3, True, f"Lv.{verified} 인용 미확인({why}) → Lv.3", {"level_rejected": why, "level_quote_raw": raw_q[:300]}
    if sub_name in S5_CYCLE_SUBS:
        # (P26-5 수정 2) 자기인식·회복탄력성 — 주기 문장과 기록(또는 기간) 문장이 서로 다른 문장이면 둘째 문장(level_quote2)까지 합쳐서 본다.
        #   둘째 문장이 원문에 없거나 같은 영역 사례 밖이면 그 문장만 버린다
        raw_q2 = str(raw.get("level_quote2") or "").strip()
        if raw_q2:
            raw_q = f"{raw_q} {raw_q2}"
            kept = kept + [k for k in _verify(raw_q2)[0] if k not in kept]
    quote = " ".join(kept)
    if sub_name in S5_CYCLE_SUBS:
        if not s5_cycle_ok(quote):
            return 3, True, f"Lv.{verified} 기록·기간 미충족 → Lv.3 + 표시", {"level_rejected": "cycle", "level_quote_raw": raw_q[:400],
                                                                          "force_upper": quote[:300]}
        return verified, False, "", {"level_quote": quote[:400]}
    elif typ in S5_CONCRETE and not any(_CONCRETE_RE.search(t or "") for t in ((own_sources if own_only else sources) or [])):
        return 3, True, f"Lv.{verified} 구체 미충족(기간·주기·기록 없음) → Lv.3", {"level_rejected": "concrete", "level_quote_raw": raw_q[:300]}
    target = str(raw.get("level_target") or "").strip()
    if verified == 5 and typ in S5_LV5_OUTSIDE:
        if not (outside_target_ok(target, quote) if target else quote_outside_team(quote)):
            return 4, True, "Lv.5 팀 밖 대상 미확인 → Lv.4", {"level_rejected": "scope", "level_quote": quote[:300],
                                                        **({"level_target": target[:60]} if target else {})}
        return verified, False, "", {"level_quote": quote[:300], **({"level_target": target[:60]} if target else {})}
    return verified, False, "", {"level_quote": quote[:300]}


# (2026-10-23 E-3) 일반화 결정론 전처리 — 시점 표지 없음 + 습관 표지 있는 근거 문장은 게이트 전에 '일반화'로 고정(4번 탐침과 같은 사전).
def split_generalized(evidence: list, episodes: list | None = None) -> tuple:
    """(남는 근거, 일반화로 걸러진 근거). episodes — (P29-1 B-6) 5점 척도에서 호출자가 넘기는 영역의 사례들(리스트). 넘기면 문장이 든 사례까지 보고 정한다
    (is_generalized_in_case). 넘기지 않으면(None) 종전 그대로."""
    from diag_project.services.avoidance_detector import is_generalized_evidence   # (2026-11-02 핫픽스) 대화용 넓은 규칙 금지
    if episodes is not None:
        from diag_project.services.avoidance_detector import is_generalized_in_case
        from diag_project.services.episode_context import find_episode_for_quote
        is_generalized_evidence = lambda e: is_generalized_in_case(e, (find_episode_for_quote(e, episodes) or {}).get("text"))      # noqa: E731
    keep, gen = [], []
    for e in evidence or []:
        (gen if is_generalized_evidence(e) else keep).append(e)
    return keep, gen


def deterministic_generalization_verdict(gen: list) -> Dict[str, Any]:
    return {"verified_level": None, "category": "일반화",
            "reason": f"결정론: 시점 표지 없음·습관 표지(~일수록·~때는·~하는 편·늘·항상·보통) — 근거 {len(gen)}문장 전부 일반화",
            "downgraded": False, "dropped": True, "pending": False, "deterministic": True}


def _pending(reason: str) -> Dict[str, Any]:
    """게이트가 판정을 '내리지 못한' 상태 — fail-closed 표식.

    measured 를 유지하지 않는다. 점수 산출 보류(gate_status=pending) 후
    리포트에 '검증 미완료'로 표기해 조용한 fail-open 을 막는다.
    """
    return {"verified_level": None, "category": "검증불가",
            "reason": reason, "downgraded": False, "dropped": False,
            "pending": True}


async def gate_verify_levels(
    competency_key: str,
    measured: Dict[str, Dict[str, Any]],
    llm,
    provider: str | None = None,
) -> Dict[str, Dict[str, Any]]:
    """측정 후보 하위역량들의 레벨을 배치 검증 (fail-closed).

    measured: {sub_name: {"evidence": [str...], "claimed_level": int}}
    반환: {sub_name: {"verified_level": int|None, "category", "reason",
                      "downgraded", "dropped", "pending"}}
      · pending=True  → 게이트가 판정 불가(응답 실패/미가동). measured 유지 금지,
                        점수 보류(gate_status=pending). 🚨 fail-open 하지 않는다.
      · dropped=True  → 게이트 실행됨, 근거 자격 미달 → measured=False(근거미확보).
      · verified_level<claimed → 강등. =claimed → 유지(통과).
    """
    out: Dict[str, Dict[str, Any]] = {}
    items = []
    shared = []  # 다른 코루틴이 이미 판정 중인 후보 → 그 결과를 기다린다
    from diag_project.services.episode_context import episode_hash as _eph
    for sub, info in measured.items():
        ref = level_reference(competency_key, sub)
        claimed = info.get("claimed_level") or 1
        _eps = list(info.get("episodes") or [])          # (P6) 이 근거가 속한 사례들 — 호출자가 붙인다
        _h = _eph(_eps)
        ck = _cache_key(competency_key, sub, info.get("evidence"), claimed, provider, _h)
        if ck in _GATE_CACHE:                       # in-mem 적중
            out[sub] = dict(_GATE_CACHE[ck])
            continue
        from diag_project.services import analysis_cache as _ac
        _pk = _persist_key(competency_key, sub, info.get("evidence"), claimed, provider, _h)
        _persisted = _ac.get("level_gate", _pk)
        if _persisted is not None:                  # 파일 캐시 적중
            _GATE_CACHE[ck] = dict(_persisted)
            out[sub] = dict(_persisted)
            continue
        if not ref or not info.get("evidence"):
            # 기준 서술이 없으면 판정 불가 → fail-closed(pending)
            out[sub] = _pending("레벨 기준 서술 없음")
            continue
        it = {"sub_name": sub, "evidence": info["evidence"],
              "claimed_level": claimed, "ref": ref, "ck": ck, "episodes": _eps, "ep_hash": _h,
              "own_episodes": info.get("own_episodes")}       # (P20-1 판정 2) 없으면 None
        if llm is not None and ck in _INFLIGHT:
            shared.append((it, _INFLIGHT[ck]))
            continue
        items.append(it)

    if not items and not shared:
        return out
    if llm is None:
        # 🚨 fail-closed: 게이트 미가동 시 통과시키지 않고 pending 처리.
        for it in items:
            out[it["sub_name"]] = _pending("LLM 게이트 미가동")
        return out

    # 자기 배치를 먼저 '진행 중'으로 등록(await 전, 동기) → 동시에 들어온 다른
    #   run 은 같은 후보를 다시 부르지 않고 이 판정을 기다린다.
    _register(items)

    async def _await_shared(it, fut):
        return it, await asyncio.shield(fut)

    # 자기 배치와 공유 대기를 함께 진행(자기 배치는 누구도 기다리지 않으므로
    #   run 끼리 서로를 기다리는 교착이 없다).
    jobs = [_judge_batch_voted(competency_key, items, llm, out, provider)] if items else []
    res = await asyncio.gather(*jobs, *[_await_shared(it, f) for it, f in shared])
    retry = []
    for it, verdict in res[len(jobs):]:
        if verdict is not None:
            out[it["sub_name"]] = dict(verdict)
        else:
            retry.append(it)                        # 공유 판정 실패 → 직접 재판정
    if retry:
        _register(retry)
        await _judge_batch_voted(competency_key, retry, llm, out, provider)
    return out


def _register(items: list) -> None:
    loop = asyncio.get_running_loop()
    for it in items:
        fut = loop.create_future()
        it["_fut"] = fut
        _INFLIGHT.setdefault(it["ck"], fut)


def _release(it: dict, verdict) -> None:
    fut = it.pop("_fut", None)
    if fut is None:
        return
    if _INFLIGHT.get(it["ck"]) is fut:
        _INFLIGHT.pop(it["ck"], None)
    if not fut.done():
        fut.set_result(verdict)


def gate_votes() -> int:
    """(2026-10-23 D) 같은 근거를 몇 번 판정해 중앙값을 쓸지. 기본 GATE_VOTES_DEFAULT; 환경변수 GATE_VOTES 로 덮어쓴다."""
    try:
        return max(1, int(os.getenv("GATE_VOTES", str(GATE_VOTES_DEFAULT))))
    except ValueError:
        return GATE_VOTES_DEFAULT


def vote_value(v: Dict[str, Any] | None):
    """(P20-1) 한 표의 값 — 정수 수준, '윗 단계 일부 확인' 표시가 있으면 + 0.5. 탈락·없음은 0. 표시가 없으면 int 그대로."""
    lv = int((v or {}).get("verified_level") or 0)
    return lv + 0.5 if (lv and (v or {}).get("upper_partial")) else lv


def merge_votes(votes: list, claimed: int) -> Dict[str, Any]:
    """투표 병합(순수 함수): 과반이 탈락이면 탈락, 아니면 통과표의 verified_level 중앙값(짝수면 낮은 쪽).
    category 는 최빈값, reason 은 채택 레벨을 낸 표의 사유. votes 필드에 표별 레벨(탈락 0)을 남긴다."""
    from collections import Counter
    valid = [v for v in votes if v and not v.get("pending")]
    if not valid:
        return _pending("게이트 투표 응답 부족")
    dropped = [v for v in valid if v.get("dropped")]
    passed = [v for v in valid if not v.get("dropped") and v.get("verified_level")]
    tally = [vote_value(v) for v in valid]
    if len(dropped) * 2 > len(valid) or not passed:
        base = dict(dropped[0] if dropped else valid[0])
        cat = Counter(v.get("category") for v in dropped or valid).most_common(1)[0][0]
        base.update({"verified_level": None, "dropped": True, "downgraded": False, "category": cat, "votes": tally})
        return base
    # (P20-1) 값(정수 + 0.5)의 중앙값, 짝수면 낮은 쪽. 표시가 없으면 값이 정수라 종전과 같다. 저장되는 verified_level 은 정수 그대로.
    val_sorted = sorted(vote_value(v) for v in passed)
    val = val_sorted[(len(val_sorted) - 1) // 2]
    pick = next(v for v in passed if vote_value(v) == val)
    level = int(val)
    out = dict(pick)
    out.update({"verified_level": level, "dropped": False, "downgraded": level < int(claimed or 1),
                "category": Counter(v.get("category") for v in passed).most_common(1)[0][0], "votes": tally})
    return out


async def _judge_batch_voted(competency_key: str, items: list, llm,
                             out: Dict[str, Dict[str, Any]],
                             provider: str | None = None) -> None:
    """GATE_VOTES>1 이면 같은 배치를 n 회 독립 판정해 merge_votes 로 합친다(캐시·공유는 병합 결과로)."""
    n = gate_votes()
    if n <= 1:
        return await _judge_batch(competency_key, items, llm, out, provider)
    temps: list = [dict() for _ in range(n)]
    try:
        if GATE_VOTES_ADAPTIVE and n >= 3:
            await asyncio.gather(*[_judge_batch(competency_key, items, llm, temps[i], provider, cache=False, release=False)
                                   for i in range(2)])
            undecided = [it for it in items if not vote_agrees(temps[0].get(it["sub_name"]), temps[1].get(it["sub_name"]))]
            if undecided:
                await asyncio.gather(*[_judge_batch(competency_key, undecided, llm, temps[i], provider, cache=False, release=False)
                                       for i in range(2, n)])
            logger.info("🗳️ 게이트 적응 투표 [%s] %d칸 중 %d칸 %d표째", competency_key, len(items), len(undecided), n)
        else:
            await asyncio.gather(*[_judge_batch(competency_key, items, llm, temps[i], provider, cache=False, release=False)
                                   for i in range(n)])
        from diag_project.services import analysis_cache as _ac
        for it in items:
            merged = merge_votes([t.get(it["sub_name"]) for t in temps], it["claimed_level"])
            out[it["sub_name"]] = merged
            if not merged.get("pending"):
                _GATE_CACHE[it["ck"]] = dict(merged)
                _ac.set("level_gate", _persist_key(competency_key, it["sub_name"], it["evidence"],
                                                  it["claimed_level"], provider), dict(merged))
                logger.info("🗳️ 레벨게이트 투표 [%s/%s] %s → %s", competency_key, it["sub_name"],
                            merged.get("votes"), merged.get("verified_level") or "탈락")
    finally:
        for it in items:
            v = out.get(it["sub_name"])
            _release(it, None if (not v or v.get("pending")) else dict(v))


async def _judge_batch(competency_key: str, items: list, llm,
                       out: Dict[str, Dict[str, Any]],
                       provider: str | None = None, *, cache: bool = True, release: bool = True) -> None:
    """items 를 한 번의 LLM 호출로 판정해 out 에 기록(+캐시). 실패는 pending. cache/release=False 는 투표용(병합 결과만 캐시·공유)."""
    _ep_block = _episodes_block_for(items)          # (P6) 사례 전문은 배치당 한 번, 별도 캐시 블록
    prompt = _build_gate_body(items)
    # (P26-4 수정 4) 이 배치에 보여 준 같은 영역 사례의 리더 발화 — 5점 척도의 수준 인용(Lv.4·Lv.5)은 여기에 있으면 인정한다
    _chap_eps: Dict[Any, dict] = {}
    for _it in items:
        for _e in _it.get("episodes") or []:
            if _e.get("chapter") == competency_key:
                _chap_eps.setdefault(_e.get("id") or id(_e), _e)
    _chap_src = _episode_texts(list(_chap_eps.values()))

    async def _call_gate():
        # 동시성 상한 + 지수 백오프 재시도(빈 응답/오류에 견딤).
        async with _gate_semaphore():
            last = None
            for attempt in range(GATE_MAX_RETRIES):
                try:
                    raw = await _call_gate_llm(llm, prompt, _ep_block)
                    if raw and raw.strip():
                        return raw
                    last = "빈 응답"
                except Exception as e:  # noqa: BLE001
                    last = str(e)
                await asyncio.sleep(2.0 * (2 ** attempt))  # 2,4,8s
            raise RuntimeError(last or "게이트 응답 없음")

    try:
        try:
            raw = await _call_gate()
            raw = (raw or "").replace("```json", "").replace("```", "").strip()
            res = json.loads(raw)
            by_idx = {int(r.get("idx")): r for r in (res.get("results") or [])}
        except Exception as e:  # noqa: BLE001
            # 🚨 fail-closed: 응답 실패 시 measured 유지 금지 → 전 항목 pending.
            logger.warning("레벨 게이트 판정 실패(%s) → pending(fail-closed)", e)
            for it in items:
                out[it["sub_name"]] = _pending(f"게이트 응답 실패: {e}")
            return

        for i, it in enumerate(items, 1):
            r = by_idx.get(i)
            claimed = it["claimed_level"]
            if not r:  # 판정 항목 누락 → pending
                out[it["sub_name"]] = _pending("게이트 판정 항목 누락")
                continue
            sup = r.get("supported_level")
            sup = int(sup) if isinstance(sup, (int, float)) else claimed
            sup = max(0, min(sup, claimed))  # 강등/유지만, 상향 금지
            verified = None if sup <= 0 else sup
            _reason_full = str(r.get("reason", ""))
            verified, _cfix, _cnote = concession_fix(verified, _reason_full, it["sub_name"])      # (E-2) 결락 서술 검증
            if _cfix:
                logger.info("🔧 레벨게이트 사유 검증 [%s/%s] %s", competency_key, it["sub_name"], _cnote)
            _s5 = _s5_on()
            _lvx: Dict[str, Any] = {}
            if _s5:
                # (P26-1) 5점 척도 — Lv.4·Lv.5 는 인용 원문(유형에 따라 기간·주기·기록, Lv.5 는 팀 밖 대상 낱말까지)을 확인한다. 사유문 낱말 검증(scope_fix)은 쓰지 않는다
                verified, _sfix, _snote, _lvx = s5_level_check(r, verified, it["sub_name"], _half_sources(it), _half_own_sources(it), _chap_src)
                if _sfix:
                    logger.info("🔧 레벨게이트 Lv.4 이상 확인 [%s/%s] %s", competency_key, it["sub_name"], _snote)
                # 사이 표시 — Lv.1~4 에 붙는다. Lv.4 + 표시의 팀 밖 대상 낱말은 확산형·실행력에서만 확인한다
                _half = half_mark(r, verified, _cfix or _sfix, _half_sources(it), _half_own_sources(it),
                                  best_in_scope=s5_type(it["sub_name"]) not in S5_MARK4_OUTSIDE, top=5,
                                  deny_target=S5_EXEC_HIRED_RE if s5_type(it["sub_name"]) == "exec" else None)
                _force = _lvx.pop("force_upper", None)
                if _force:                 # (P26-4 수정 5) 자기인식·회복탄력성 — 주기와 기록·기간이 없어 Lv.3 으로 내린 칸에는 3.5 표시를 붙인다
                    _half = {"upper_partial": True, "upper_quote": _force, "upper_forced": "cycle"}
                elif verified == 5 and it["sub_name"] in S5_CYCLE_SUBS and str(r.get("upper_quote") or "").strip():
                    # (P26-5 수정 2) Lv.5 에는 표시가 없다 — 변화가 드러난 문장(upper_quote)은 근거 사례 원문에 있을 때 인용으로만 남긴다
                    _chg = half_mark({**r, "upper_partial": True}, 4, False, _half_sources(it), _half_own_sources(it), best_in_scope=True, top=5)
                    _half = {"upper_partial": False, **({"upper_quote": _chg["upper_quote"]} if _chg.get("upper_partial") else {})}
            else:
                # (P22 B-1) 범위 내 최선형(스위치가 켜져 있을 때만) — Lv.4 에 팀 밖 범위를 요구하지 않고, 리더 발화의 기간·주기·기록을 본다
                _best = _half_on() and _is_best(it["sub_name"])
                if _best:
                    verified, _sfix, _snote = concrete_fix(verified, _half_sources(it))
                else:
                    verified, _sfix, _snote = scope_fix(verified, _reason_full)       # (P6) Lv.4 범위 검증
                if _sfix:
                    logger.info("🔧 레벨게이트 범위 검증 [%s/%s] %s", competency_key, it["sub_name"], _snote)
                # (P20-1) '윗 단계 일부 확인' 표시 — 인용이 리더 발화 원문에 있고(3+ 는 팀 밖 대상까지) 수준이 코드 검증으로 바뀌지 않았을 때만 남긴다
                # (P24c) 3.5 를 팀 안에서 보는 항목은 Lv.3+ 표시의 팀 밖 대상 확인만 하지 않는다 — Lv.4 범위 검증(scope_fix)은 위에서 (가)와 같이 했다
                from diag_project.data.half_levels import half3_in_team as _h3_in_team
                _half = (half_mark(r, verified, _cfix or _sfix, _half_sources(it), _half_own_sources(it),
                                   best_in_scope=_best or _h3_in_team(it["sub_name"]))
                         if _half_on() else {})
            if _half.get("upper_rejected"):
                logger.info("🔧 레벨게이트 반 단계 표시 버림 [%s/%s] %s", competency_key, it["sub_name"], _half["upper_rejected"])
            verdict = {
                "verified_level": verified,
                "category": r.get("category", "구체행동"),
                "reason": _reason_full[:(400 if _marks_on() else 120)],      # (P23-2) 중간 점수 경로에서는 사유를 더 길게 남긴다
                "downgraded": verified is not None and verified < claimed,
                "dropped": verified is None,
                "pending": False,
                **({"concession_fix": True} if _cfix else {}),
                **({"scope_fix": True} if (_sfix and not _s5) else {}),
                **({"level_fix": True} if (_sfix and _s5) else {}),
                **_lvx,
                **_half,
            }
            out[it["sub_name"]] = verdict
            if cache:
                _GATE_CACHE[it["ck"]] = dict(verdict)        # in-mem 저장
                from diag_project.services import analysis_cache as _ac
                _ac.set("level_gate", _persist_key(
                    competency_key, it["sub_name"], it["evidence"],
                    it["claimed_level"], provider, it.get("ep_hash", "")), dict(verdict))  # 파일 영속
            if verified is None:
                logger.info("🚧 레벨게이트 탈락 [%s/%s] claimed=Lv.%s → 근거미달(%s)",
                            competency_key, it["sub_name"], claimed,
                            verdict["category"])
            elif verified < claimed:
                logger.info("🔽 레벨게이트 강등 [%s/%s] Lv.%s→Lv.%s (%s)",
                            competency_key, it["sub_name"], claimed, verified,
                            verdict["reason"])
    finally:
        # 기다리는 쪽에 판정 공유(pending 은 공유하지 않음 → None → 재판정). 투표 모드에서는 병합 뒤 호출자가 공유한다.
        if release:
            for it in items:
                v = out.get(it["sub_name"])
                _release(it, None if (not v or v.get("pending")) else dict(v))


# ── (2026-10-23 A) evidence 재선택 — 게이트가 태도·일반화로 거절한 근거를 같은 답변에서 '행동 문장'으로 1회 다시 고른다 ──
RESELECT_PROMPT_VERSION = "2026-10-23.v1"
RESELECT_CATEGORIES = ("태도", "일반화")


def _norm_ws(t: str) -> str:
    return re.sub(r"\s+", "", t or "")


def leader_answer_lines(chapter_text: str, old_evidence: list[str]) -> list[str]:
    """챕터 전사('리더: …' 줄)에서 기존 근거가 들어 있던 리더 답변 줄들을 고른다. 못 찾으면 리더 줄 전부(앞 6000자)."""
    lines = [ln[len("리더:"):].strip() for ln in (chapter_text or "").split("\n") if ln.startswith("리더:")]
    hits = []
    for ln in lines:
        n = _norm_ws(ln)
        if any(_norm_ws(e)[:40] and _norm_ws(e)[:40] in n for e in old_evidence or []):
            hits.append(ln)
    if hits:
        return hits
    out, total = [], 0
    for ln in lines:
        if total + len(ln) > 6000:
            break
        out.append(ln); total += len(ln)
    return out


def filter_verbatim(candidates: list, source_lines: list[str], max_n: int = 3) -> list[str]:
    """LLM 이 고른 문장 중 원문에 실제로 있는 것만(공백 무시 부분 일치), 최대 max_n."""
    src = _norm_ws(" ".join(source_lines))
    out: list[str] = []
    for c in candidates or []:
        c = str(c or "").strip()
        if len(c) < 8:
            continue
        if _norm_ws(c) in src and c not in out:
            out.append(c)
        if len(out) >= max_n:
            break
    return out


def build_reselect_prompt(sub_name: str, answer_lines: list[str], old_evidence: list[str]) -> str:
    body = "\n".join(f"- {ln}" for ln in answer_lines)
    old = "\n".join(f"- {e}" for e in old_evidence or [])
    return (
        "당신은 BEI(행동사건면접) 근거 선별관이다. 아래 '리더 답변'에서 하위역량 "
        f"'{sub_name}' 과 관련해 리더가 **실제로 한 행동 문장**(결정·실행·대화)만 고르라.\n"
        "제외: 이유·판단·신념·가치관 문장('~라고 생각했다', '~가 중요하다', '~기 때문이다'), "
        "평소 방식 일반화('~하는 편이다', '~일수록'), 부재 진술.\n"
        "원문 그대로(verbatim) 복사하고 요약·창작하지 않는다. 최대 3문장, 없으면 빈 배열.\n\n"
        f"[리더 답변]\n{body}\n\n"
        f"[앞서 거절된 근거 — 이유·일반화 문장이었다. 이것과 다른 '행동' 문장을 고른다]\n{old}\n\n"
        '출력(JSON, 마크다운 금지): {"evidence": ["...", "..."]}'
    )


async def reselect_evidence(llm, competency_key: str, sub_name: str, old_evidence: list[str],
                            chapter_text: str, provider: str | None = None) -> list[str]:
    """같은 답변에서 행동 문장을 1회 다시 고른다(결정론 캐시). 실패·없음은 []."""
    from diag_project.services import analysis_cache as _ac
    lines = leader_answer_lines(chapter_text, old_evidence)
    if not lines or llm is None:
        return []
    key = _ac.make_key(RESELECT_PROMPT_VERSION, competency_key, sub_name, "|".join(old_evidence or []),
                       "|".join(lines)[:4000], provider or "")
    cached = _ac.get("evidence_reselect", key)
    if cached is not None:
        return list(cached)
    try:
        raw = await llm(build_reselect_prompt(sub_name, lines, old_evidence))
        raw = (raw or "").replace("```json", "").replace("```", "").strip()
        cands = (json.loads(raw) or {}).get("evidence") or []
    except Exception as e:  # noqa: BLE001
        logger.warning("근거 재선택 실패 [%s/%s]: %s", competency_key, sub_name, str(e)[:120])
        return []
    picked = filter_verbatim(cands, lines)
    _ac.set("evidence_reselect", key, picked)
    return picked
