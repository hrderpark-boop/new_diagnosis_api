"""(2026-12-18 P30-1 A-1) 판정기가 근거를 비운 하위역량 — 대화의 매핑이 강한 근거로 본 자기 사례를 게이트에 올리되, 판정기가 고른 근거의 수준을 끌어내리지 않는다."""
from diag_project.services import case_match as M
from tests.test_p28_1 import ROOT
from tests.test_p30_1 import _on


# ── A-1. 판정기가 비운 자기 사례의 근거 ───────────────────────────────────────────────────────────────────────
def _ep_row(**kw):
    t = "점장 두 명에게 내년 봄부터 새 매장 준비를 나눠 맡기려고 순서를 짜 두었습니다."
    return {"id": 3, "chapter": "people_management", "opener_sub": "인재육성", "mapped": ["인재육성"], "leader_texts": [t], "text": t, **kw}


def test_p301_owner_case_reaches_the_gate_when_the_judge_left_it_empty():
    e = _ep_row()
    p = {"인재육성": {"level": 1, "evidence": []}, "동기부여": {"level": 3, "evidence": ["다른 사례의 문장입니다."]}}
    assert M.fill_owner_evidence(p, [e], "people_management") == ["인재육성"] and p["인재육성"]["evidence"] == e["leader_texts"] and p["인재육성"]["level"] == 2
    # 판정기가 고른 근거가 있으면 그대로 · 매핑이 강한 근거로 보지 않은 사례 · 다른 영역 · 다른 칸만 보는 실행에서는 채우지 않는다
    has = {"인재육성": {"level": 3, "evidence": ["있던 근거입니다."]}}
    assert M.fill_owner_evidence(has, [e], "people_management") == [] and has["인재육성"]["evidence"] == ["있던 근거입니다."]
    for ep, kw in ((_ep_row(mapped=[]), {}), (_ep_row(mapped=["동기부여"]), {}), (_ep_row(chapter="work_management"), {}), (e, {"only": ["동기부여"]})):
        q = {"인재육성": {"level": 1, "evidence": []}}
        assert M.fill_owner_evidence(q, [ep], "people_management", **kw) == [] and not q["인재육성"]["evidence"]


def test_p301_filled_evidence_never_pulls_a_judged_level_down(monkeypatch):
    """채운 근거는 판정기가 스스로 고른 근거로 측정된 실행이 하나도 없을 때만 쓴다 — 3.0 이던 칸이 채운 실행(2.0) 때문에 내려가지 않는다."""
    _on(monkeypatch)
    from diag_project.services.outer_merge import disagreeing_subs, merge_competency
    row = lambda lv, ev, **kw: {"asked": True, "measured": lv is not None, "level": lv, "score": lv, "evidence": [ev] if lv else [], "gate_status": "passed" if lv else "n_a", **kw}      # noqa: E731
    run = lambda r, **kw: {"sub_ledger": {"인재육성": r}, "score_breakdown": {}, **kw}      # noqa: E731
    judged, filled, empty = run(row(3, "판정기가 고른 근거")), run(row(2, "코드가 채운 근거", owner_filled=True)), run(row(None, ""))
    only = {"_eval_subs": ["인재육성"]}
    for runs in ([judged, filled, {**filled, **only}], [filled, judged, {**filled, **only}], [filled, judged, {**judged, **only}]):
        got, was = merge_competency(runs, "people_management", 3)["sub_ledger"]["인재육성"], merge_competency(
            [empty if r["sub_ledger"]["인재육성"].get("owner_filled") else r for r in runs], "people_management", 3)["sub_ledger"]["인재육성"]
        assert got["level"] == was["level"] == 3 and got["evidence"] == was["evidence"] == ["판정기가 고른 근거"] and got["stability"] == was["stability"], got
    same = run(row(2, "판정기가 고른 근거"))
    got = merge_competency([filled, same, {**filled, **only}], "people_management", 3)["sub_ledger"]["인재육성"]
    assert got["level"] == 2 and got["level_run"] == 1 and got["evidence"] == ["판정기가 고른 근거"]
    # 한쪽만 비웠으면 종전처럼 갈린 칸이라 세 번째를 본다 · 둘 다 비웠으면(둘 다 채웠으면) 채운 근거의 판정을 쓴다 — '사례 미확인'이 아니다
    assert disagreeing_subs([filled, judged]) == ["인재육성"] and disagreeing_subs([filled, filled]) == []
    got = merge_competency([filled, filled, None], "people_management", 3)["sub_ledger"]["인재육성"]
    assert got["measured"] and got["level"] == 2 and merge_competency([empty, empty, None], "people_management", 3)["sub_ledger"]["인재육성"]["status"] == "evidence_missing"


def test_p301_the_gate_call_stays_off_without_the_switch():
    src = (ROOT / "diag_project/llm_service.py").read_text(encoding="utf-8")
    assert 'if _scale5_on() or any(e.get("late") for e in _eps_g):' in src
