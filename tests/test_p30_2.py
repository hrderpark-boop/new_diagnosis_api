"""(2026-12-18 P30-2) 채점 세 가지 — 실행력 4.5 의 제외 범위(s5-v6) · 주기·기록·기간 근거는 그 하위역량의 근거 사례에서만 · 판정기가 비운 칸을 한 번 더."""
import asyncio

from diag_project.services import level_gate as LG
from tests.test_p28_1 import ROOT
from tests.test_p30_1 import _on


# ── 1. 실행력 4.5 — 이미 섭외·계약한 강사·업체와 일정이나 조건을 다시 맞추는 일은 4.0 ─────────────────────────────────
def test_p302_exec_criteria_excludes_rescheduling_with_a_hired_party():
    from diag_project.data import scale5 as S
    e = S.CRITERIA["실행력"]["4.5"]
    assert S.SCALE5_VERSION.endswith("s5-v7")      # (P31-2) 기준 문장은 그대로 — 자기관리 규칙으로 판을 올렸다
    assert "이해가 엇갈리는 외부 상대를 말함" in e and "이미 섭외·계약한 강사·업체와 일정이나 조건을 다시 맞추는 일은 포함하지 않음(4.0의 장애 제거에 속함)" in e
    doc = (ROOT / "docs/criteria_5scale_2026-12.md").read_text(encoding="utf-8")
    assert e in doc and "s5-v7" in doc


def test_p302_exec_mark_drops_a_hired_party_as_the_outside_target():
    q = "납품처 담당자께 행사 날짜가 이미 알려져 있어 미루기 어렵다고 먼저 말씀드렸습니다."
    mark = lambda target, quote=q, **kw: LG.half_mark({"upper_partial": True, "upper_quote": quote, "upper_target": target}, 4, False, [quote], [quote], top=5, **kw)      # noqa: E731
    deny = {"deny_target": LG.S5_EXEC_HIRED_RE}
    # 섭외·계약한 상대를 가리키는 대상 낱말은 실행력의 팀 밖 이해관계자가 아니다 — 표시를 버린다(4.5 → 4.0)
    for target, quote in (("외주 업체", "외주 업체와 납기를 다시 맞춰 예정한 날에 문을 열었습니다."), ("초청 강사분께", "초청 강사분께 시간을 삼십 분 줄여 달라고 부탁드렸습니다.")):
        got = mark(target, quote, **deny)
        assert got["upper_partial"] is False and got["upper_rejected"] == "scope" and got["upper_target"] == target, got
    # 사내 다른 부서·그 밖의 외부 상대는 그대로 통과 · 확인을 넘기지 않으면(다른 유형) 종전대로
    assert mark("납품처 담당자께", **deny)["upper_partial"] is True
    q2 = "구매팀과 납기를 다시 맞춰 예정한 날에 문을 열었습니다."
    assert mark("구매팀", q2, **deny)["upper_partial"] is True
    q3 = "외주 업체와 납기를 다시 맞춰 예정한 날에 문을 열었습니다."
    assert mark("외주 업체", q3)["upper_partial"] is True
    # 대상 낱말을 적지 않은 판정(옛 캐시)은 인용으로 본다
    q4 = "다른 부서와 협력 업체가 함께 쓰는 일정표를 다시 맞췄습니다."
    assert LG.half_mark({"upper_partial": True, "upper_quote": q4}, 4, False, [q4], [q4], top=5, **deny)["upper_rejected"] == "scope"
    # 호출부 — 실행력 유형에서만 넘긴다
    src = (ROOT / "diag_project/services/level_gate.py").read_text(encoding="utf-8")
    assert 'deny_target=S5_EXEC_HIRED_RE if s5_type(it["sub_name"]) == "exec" else None' in src


# ── 2. 주기·기록·기간 근거 — 그 하위역량의 근거 사례에서 나온 것만 ───────────────────────────────────────────────────
OWN = "말수가 줄어든 직원을 따로 불러 요즘 어떤지 물었고, 맡은 일을 한 주 줄여 주었습니다."
OTHER = "분기마다 한 번씩 직원들과 따로 앉아 이야기하고 그 내용을 수첩에 적어 둡니다."
OWN_CYCLE = "그 뒤로 격주마다 그 직원과 십 분씩 이야기하고 있습니다."
TEAM = "그 뒤로 우리 팀은 회의를 그 순서표대로 진행하고 있습니다."
MADE = "회의 순서표를 제가 직접 만들어 한 번 써 봤습니다."


def test_p302_cycle_quote_from_another_case_does_not_count(monkeypatch):
    _on(monkeypatch)
    chap = [OWN, OTHER, OWN_CYCLE]
    for sub in ("공감(감성지능)", "신뢰형성", "동기부여", "자기인식", "회복탄력성", "중심성"):
        # 같은 영역의 다른 사례에서 나온 주기·기록 문장으로는 Lv.4 가 되지 않는다(까닭 case)
        lv, fixed, _n, extra = LG.s5_level_check({"level_quote": OTHER}, 4, sub, [OWN, OTHER], [OWN], chap)
        assert (lv, fixed, extra.get("level_rejected")) == (3, True, "case"), (sub, lv, extra)
    # 근거에 다른 사례의 주기 문장이 섞여 있어도, 근거 사례에 그런 낱말이 없으면 구체 미충족이다
    lv, _f, _n, extra = LG.s5_level_check({"level_quote": OWN}, 4, "공감(감성지능)", [OWN, OTHER], [OWN], chap)
    assert lv == 3 and extra["level_rejected"] == "concrete"
    # 근거 사례 안의 주기 문장은 그대로 인정한다
    lv, fixed, _n, extra = LG.s5_level_check({"level_quote": OWN_CYCLE}, 4, "공감(감성지능)", [OWN, OWN_CYCLE, OTHER], [OWN, OWN_CYCLE], chap)
    assert (lv, fixed) == (4, False) and extra["level_quote"] == OWN_CYCLE
    # 자기인식·회복탄력성의 둘째 문장도 근거 사례 것만 — 다른 사례의 기록 문장은 버려지고, 남은 인용에 기록·기간이 없으면 3.5 표시로 간다
    lv, _f, _n, extra = LG.s5_level_check({"level_quote": OWN_CYCLE, "level_quote2": OTHER}, 4, "자기인식", [OWN_CYCLE, OTHER], [OWN_CYCLE], chap)
    assert lv == 3 and extra["level_rejected"] == "cycle" and extra["force_upper"] == OWN_CYCLE
    # 근거 사례 정보가 없는 옛 세션(own_sources 없음)은 종전 그대로
    assert LG.s5_level_check({"level_quote": OTHER}, 4, "공감(감성지능)", [OWN, OTHER])[0] == 4


def test_p302_team_adoption_quote_still_counts_across_the_same_area(monkeypatch):
    """수준 인용(팀이 쓰게 됨 등)의 같은 영역 인정은 그대로다."""
    _on(monkeypatch)
    for sub in ("문제해결", "목표설정 및 공유", "코칭 및 피드백"):
        lv, fixed, _n, extra = LG.s5_level_check({"level_quote": TEAM}, 4, sub, [TEAM, MADE], [MADE], [TEAM, MADE])
        assert (lv, fixed) == (4, False) and extra["level_quote"] == TEAM, sub
    assert "다만 [유형]이 자기 범위 안·그 역량 안에서 최선인 항목의 level_quote·level_quote2(주기·기록·기간이 드러난 문장)는 이 하위역량의 근거 사례에서 나온 리더 발화여야 한다" in LG.GATE_SYSTEM_S5
    assert "근거 사례에서 나온 리더 발화여야 한다 — 다른 하위역량을 다룬 사례에 나온 주기" not in LG.GATE_SYSTEM and LG.S5_GATE_VERSION.endswith("gate-v7")
    assert "주기·기록·기간이 드러난 문장)는" not in LG.GATE_SYSTEM_HALF


# ── 3. 판정기가 비운 칸 — 그 칸만 한 번 더 ────────────────────────────────────────────────────────────────────────
def _row(lv, ev, **kw):
    return {"asked": True, "measured": lv is not None, "level": lv, "score": lv, "evidence": [ev] if lv else [], "gate_status": "passed" if lv else "n_a", **kw}


def _run(r, **kw):
    return {"sub_ledger": {"인재육성": r, "동기부여": _row(3, "같은 판정")}, "score_breakdown": {}, **kw}


def test_p302_refill_subs_and_merge(monkeypatch):
    _on(monkeypatch)
    from diag_project.services.outer_merge import disagreeing_subs, merge_competency, refill_subs
    judged, filled, empty = _run(_row(3, "판정기가 고른 근거")), _run(_row(2, "코드가 채운 근거", owner_filled=True)), _run(_row(None, ""))
    # 앞 실행이 모두 채운 칸만 — 한쪽만 채웠거나(갈린 칸) 채운 것이 없으면 해당 없음, 분석 실패 실행이 있으면 종전 처리에 맡긴다
    assert refill_subs([filled, filled]) == ["인재육성"] and disagreeing_subs([filled, filled]) == []
    assert refill_subs([filled, judged]) == [] and refill_subs([filled, empty]) == [] and refill_subs([judged, judged]) == [] and refill_subs([None, None]) == []
    assert refill_subs([filled, {**filled, "_error_fallback": True}]) == []
    only = {"_eval_subs": ["인재육성"]}
    # 다시 돌린 결과에 근거가 있으면 그 판정이 쓰인다(채운 실행은 되돌린다) · 그래도 비면 종전의 채움
    got = merge_competency([filled, filled, {**judged, **only}], "people_management", 3)["sub_ledger"]["인재육성"]
    assert got["measured"] and got["level"] == 3 and got["evidence"] == ["판정기가 고른 근거"] and got["level_run"] == 2 and not got.get("owner_filled"), got
    got = merge_competency([filled, filled, {**filled, **only}], "people_management", 3)["sub_ledger"]["인재육성"]
    assert got["measured"] and got["level"] == 2 and got["evidence"] == ["코드가 채운 근거"]
    # 다른 칸은 세 번째 실행의 표가 아니다
    assert merge_competency([filled, filled, {**judged, **only}], "people_management", 3)["sub_ledger"]["동기부여"]["level"] == 3


def _outer(monkeypatch, r0, r1):
    from diag_project import llm_service as LS
    monkeypatch.setattr(LS, "_ADAPTIVE_OUTER", True)
    seen = []

    async def unit(self, key, rel, full, asked, outer_idx, rs, progress=None, focus_subs=None):
        seen.append((key, outer_idx, sorted(focus_subs) if focus_subs else None))
        return {0: r0, 1: r1}.get(outer_idx) or {**r0, "_eval_subs": sorted(focus_subs or [])}

    monkeypatch.setattr(LS.GeminiService, "_analyze_unit", unit)
    svc = LS.GeminiService()
    asyncio.run(svc._analyze_outer_parallel([{"role": "user", "parts": "x"}], {"people_management": "t"}, {"people_management": set()}, ["people_management"], 3))
    return seen


def test_p302_judge_runs_once_more_only_for_the_emptied_cell(monkeypatch):
    filled, judged = _run(_row(2, "코드가 채운 근거", owner_filled=True)), _run(_row(3, "판정기가 고른 근거"))
    _on(monkeypatch)
    assert _outer(monkeypatch, filled, filled) == [("people_management", 0, None), ("people_management", 1, None), ("people_management", 2, ["인재육성"])]
    assert _outer(monkeypatch, judged, judged) == [("people_management", 0, None), ("people_management", 1, None)]      # 비운 칸이 없으면 더 부르지 않는다
    # 스위치가 꺼져 있으면 종전 그대로 — 채운 칸(늦게 떠올린 답)이 있어도 다시 돌리지 않는다
    monkeypatch.delenv("FM_SCALE5", raising=False)
    assert _outer(monkeypatch, filled, filled) == [("people_management", 0, None), ("people_management", 1, None)]
    src = (ROOT / "diag_project/llm_service.py").read_text(encoding="utf-8")
    assert src.count("refill_subs(") == 2      # 분석과 사전 분석이 같은 판단을 한다(같은 캐시 열쇠)


# ── 4. 시뮬 리더 — 여는 질문 하나에 평소의 방식으로 답한다 ───────────────────────────────────────────────────────────
def test_p302_sim_leader_answers_one_opener_with_the_usual_way():
    import json
    from tools.sim_leader import Leader, _load_profile
    p = _load_profile(str(ROOT / "tools/sim_profiles/detail_team_lead_s5_p30.json"))
    sub, ch = "코칭 및 피드백", "people_management"
    ep = next(e for e in p["episodes"] if sub in e["subs"])
    ld = Leader(p, stub=True, provider="claude")

    async def _run():
        a = await ld.answer("물음입니까?", chapter=ch, instr="COMPETENCY_ALIGN", target_sub=sub, bei_state=None)
        b = await ld.answer("그 가운데 한 번을 들려주시겠습니까?", chapter=ch, instr="NO_CASE_REFRAME", target_sub=None, bei_state=None)
        return a, b
    a, b = asyncio.run(_run())
    assert a == p["usual_first"][sub] and "편입니다" in a and b == ep["opening"]
    from diag_project.services import bei_engine as B
    assert not B.is_no_case_text(a)      # 없다는 답이 아니다 — 칸 판정(한 일은 있고 특정한 일이 아님)으로 평소 방식 답이 된다
    base = json.loads((ROOT / "tools/sim_profiles/detail_team_lead_s5_p29.json").read_text(encoding="utf-8"))
    assert "usual_first" not in base
