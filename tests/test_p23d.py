"""(2026-12-03 P23-4) 같은 일 판별기 일원화 · 영역 요약 사실성 검사 · 라포 말투 잔여 · 같은 사례 재진입(B안). LLM 호출 없음."""
import asyncio
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class _LLM:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.outs.pop(0)


# ── 1. 같은 일 판별기 — 규칙 두 가지 ────────────────────────────────────────────────────────────────────────
FIRST_1 = "지난 5월 납품 검사에서 불량이 두 번 연달아 나왔습니다. 출하가 사흘 밀릴 상황이었습니다."
ALL_1 = FIRST_1 + " 검사 기록을 라인별로 다시 뽑아 원인 공정을 좁혔습니다. 협력사 두 곳에 기준서를 다시 보냈습니다."
FIRST_2 = "올해 초 야간조 두 사람이 교대 순서를 두고 다퉜습니다."
ALL_2 = FIRST_2 + " 두 사람을 따로 불러 각자 이야기를 들었고 교대표를 같이 다시 짰습니다."


def test_p23d_same_case_rules():
    from diag_project.services import turn_checks as TC
    closed, first = {1: ALL_1, 2: ALL_2}, {1: FIRST_1, 2: FIRST_2}
    # 표지 — 첫머리에서 앞에 말한 일이라고 밝힘. 어느 일인지는 내용이 가장 많이 겹치는 이야기
    assert TC.same_case_by_rule("아까 말씀드린 그 일에서요, 교대표를 다시 짤 때 두 사람을 따로 불러 이야기를 들었습니다.", closed, first) == (2, "mark")
    assert TC.same_case_by_rule("그 일도 검사 기록을 라인별로 다시 뽑는 데서 시작했습니다.", closed, first) == (1, "mark")
    # 표지가 있어도 겹치는 내용이 없으면 잡지 않는다 · 표지가 문장 가운데에 있으면 표지로 보지 않는다
    assert TC.same_case_by_rule("아까 말씀드린 그 일에서요, 신입 채용 면접을 제가 직접 봤습니다.", closed, first) == (None, "")
    assert TC.same_case_by_rule("신입 채용 면접을 봤는데, 아까 말씀드린 그 일과는 다른 때입니다.", closed, first) == (None, "")
    # 상황 — 첫 문장이 닫힌 이야기를 처음 꺼낸 답과 거의 같음(일곱 할 이상·여섯 어절 이상)
    assert TC.same_case_by_rule("지난 5월 납품 검사에서 불량이 두 번 연달아 나왔을 때가 그런 일이었습니다. 그때 끝까지 밀어붙였습니다.", closed, first) == (1, "ctx")
    # 같은 낱말 몇 개가 겹치는 다른 일은 잡지 않는다
    assert TC.same_case_by_rule("납품 검사 일정이 몰려 반 분위기가 가라앉은 적이 있습니다. 급하지 않은 점검을 뒤로 미뤘습니다.", closed, first) == (None, "")
    assert TC.same_case_by_rule("", closed, first) == (None, "") and TC.same_case_by_rule("네", {}, {}) == (None, "")


def test_p23d_judge_is_the_single_place():
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert "_same_rule(_bei_user_text, _closed_r, _closed_first_r)" in route and '"rule": _rule_r' in route
    # 요약 재료는 판별 기록만 — 표지·상황 겹침 기준이 close_render 에 남아 있지 않다
    from diag_project.services import close_render as CR
    src = inspect.getsource(CR.merge_same_case)
    assert "repeat_of" in src and "_BACK" not in src and not hasattr(CR, "_BACK_REF_RE")
