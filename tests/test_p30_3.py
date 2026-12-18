"""(2026-12-18 P30-3) 대화 손질 다섯 가지 — 계획으로 답한 경우 · 꼬리 질문의 닫힌 꼴 · '그럴 수 있습니다'의 자리 · '하나만 더'의 대상 · 상대의 반응만 전한 답."""
import asyncio

from diag_project.services import coach_s5 as S
from tests.test_p28_1 import ROOT
from tests.test_p30_1 import _on

PLAN = "내년 상반기에는 막내 팀원에게 고객 설명회 하나를 통째로 맡겨 보려고 합니다. 그 전에 발표 연습도 두어 번 시킬 계획입니다."
DONE = "지난주에 그 팀원에게 설명회 순서지를 직접 쓰게 했습니다. 받아서 같이 읽고 세 줄을 고쳤습니다."


# ── 1. 계획·의도로 답한 경우 — 실제로 해 본 것을 묻는다 ────────────────────────────────────────────────────────────
def test_p303_plan_answer_is_told_apart_from_a_done_deed(monkeypatch):
    _on(monkeypatch)
    assert S.plan_answer(PLAN) and not S.plan_answer(DONE)
    assert S.plan_answer("그 팀원에게 발표 기회를 한 번 주려고 했습니다.")
    # 계획으로 맺은 문장은 앞 절까지 계획이다 — 12/17 실세션 인재육성 답의 꼴
    assert S.plan_answer("운영만 하던 팀원에게 다음 분기에는 기획도 겪어 보게 하려고 계획한 적이 있습니다. 조사부터 시작하게 하고, 나중에는 설계까지 넓히려고 했습니다.")
    # 한 일이 함께 있으면 계획뿐인 답이 아니다 · 정한 일('-기로 했습니다')과 없다는 답도 아니다
    assert not S.plan_answer("내년에는 과정 설계를 맡길 계획입니다. 지난달에 먼저 강사 섭외를 맡겨 봤습니다.")
    assert not S.plan_answer("안내 업무부터 맡기고, 잘한 점을 그때그때 말해 주고 있습니다. 익숙해지면 기획까지 맡겨 보려고 합니다.")
    assert not S.plan_answer("첫 회차는 제가 직접 맡기로 했습니다.") and not S.plan_answer("따로 계획한 것은 없습니다.")
    assert not S.plan_answer("두 사람이 서로 양식을 맞추지 않으려 했습니다.")


def test_p303_tried_form_counts_as_a_deed(monkeypatch):
    _on(monkeypatch)
    # '-어 봤습니다'는 해 본 일이다 — 본 것·물어본 것은 종전대로 한 일이 아니다
    assert S.own_deeds("지난달에 먼저 강사 섭외를 맡겨 봤습니다.") and S.own_deeds("순서를 한 번 바꿔 봤어요.")
    for a in ("그 팀원의 표정을 봤습니다.", "무엇이 힘든지 물어봤습니다.", "기록으로 말해야 바뀐다고 봤습니다.", "꼭 필요한 내용인지를 먼저 봤습니다.", "현장에서 쓸 수 있는지를 중요하게 봤습니다."):
        assert not S.own_deeds(a), a


def test_p303_plan_block_goes_into_the_input_and_tail_is_asked_again(monkeypatch):
    _on(monkeypatch)
    q = "팀원 한 사람의 성장을 위해 무엇을 배우고 경험하게 할지 따로 계획해 보신 적, 최근에 있습니까?"
    kw = dict(chapter="people_management", sub_name="인재육성", coach_said=[], single_tail=True)
    u = S.build_user("mid", case=[("model", q), ("user", PLAN)], **kw)
    assert S.PLAN_BLOCK in u and S.HEARD_BLOCK not in u
    assert "실제로 해 본 것" in S.PLAN_BLOCK and "지난 일" in S.PLAN_BLOCK and "열린 꼴" in S.PLAN_BLOCK
    assert S.PLAN_BLOCK not in S.build_user("mid", case=[("model", q), ("user", DONE)], **kw)
    # 꼬리 질문의 답도 계획뿐이면 한 번 더(사례당 둘까지는 호출부가 지킨다) — 칸 판정이 계획을 한 일로 적었어도
    filled = {"action": {"status": "filled", "quote": "발표 연습도 두어 번 시킬 계획입니다."}}
    assert S.tail_again(filled, [PLAN, "올해 안에 한 번은 꼭 시켜 보려고 합니다."]) is True
    assert S.tail_again({"action": {"status": "filled", "quote": DONE}}, [PLAN, DONE]) is False
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert 'ep.get("tail2") or int(ep.get("leader_turns") or 0) != 2' in src      # 둘의 상한은 그대로


# ── 2. 꼬리 질문의 닫힌 꼴 — 무엇을 묻는 꼴로 ───────────────────────────────────────────────────────────────────
def test_p303_closed_tail_is_rewritten_to_ask_what(monkeypatch):
    _on(monkeypatch)
    rows = (("그렇게 물어보신 뒤, 그 팀원이 맡은 역할에서 리더님이 실제로 바꾸신 것이 있습니까?", True, "그렇게 물어보신 뒤, 그 팀원이 맡은 역할에서 리더님이 실제로 바꾸신 것은 무엇이었습니까?"),
            ("이후 다른 일을 전달할 때도 같은 방식으로 이어 가신 일이 있습니까?", True, "이후 다른 일을 전달할 때도 같은 방식으로 이어 가신 일은 무엇이었습니까?"),
            ("그 일을 계기로, 그 팀원이 지금은 리더님께 먼저 해 오는 일이 있습니까?", True, "그 일을 계기로, 그 팀원이 지금은 리더님께 먼저 해 오는 일은 무엇입니까?"),
            ("그 뒤로 달리 해 보신 게 있어요?", False, "그 뒤로 달리 해 보신 것은 무엇이었어요?"),
            ("그런 일이 생길 때 팀에서 달리 하고 계신 게 있어요?", False, "그런 일이 생길 때 팀에서 달리 하고 계신 것은 무엇이에요?"),
            ("무엇이 힘든지 들으신 뒤, 따로 챙기신 적이 있으세요?", False, "무엇이 힘든지 들으신 뒤, 따로 챙기신 일은 무엇이었어요?"))
    for q, formal, want in rows:
        assert S.closed_tail(q) and S.open_tail(q, formal) == want, (q, S.open_tail(q, formal))
    # 묻는 말이 있는 질문 · 꾸미는 말이 없는 질문 · 사람이 있었는지를 묻는 질문은 그대로
    for q in ("그 자리에서 어떤 일이 있었습니까?", "그런 일이 있었습니까?", "그 자리에 다른 분도 있었습니까?", "그 뒤로 팀원들은 어떻게 하고 있습니까?"):
        assert not S.closed_tail(q) and S.open_tail(q, True) == q
    src = (ROOT / "diag_project/services/coach_s5.py").read_text(encoding="utf-8")
    assert "_q_open = open_tail(q, _formal(persona))" in src      # 사례 안 턴(render)에서만 — 여는 질문과 사례 없음 고정 문안은 이 길을 지나지 않는다
    for fixed in (S.NONE_STEP2, S.NONE_STEP3, S.USUAL_ASKS):
        assert all(not S.closed_tail(t) for t in fixed.values() if isinstance(t, str))


# ── 3. '그럴 수 있습니다' — 여는 질문에 사례가 없다·떠오르지 않는다는 답에만 ─────────────────────────────────────────
def test_p303_can_be_is_not_used_inside_a_story(monkeypatch):
    _on(monkeypatch)
    opener, tail = "작년 가을쯤 처져 있던 팀원과 따로 점심을 먹으면서 무엇이 힘든지 물어봤습니다.", "그 팀원과 이야기를 이어서 해 본 일은 따로 기억나는 게 없습니다."
    assert S.none_or_forgot(tail) and S.in_story([opener, tail]) and not S.in_story([tail]) and not S.in_story(["그런 적은 없었어요.", tail])
    for persona, can in (("Jessica", "그럴 수 있습니다."), ("Ella", "그럴 수 있어요.")):
        said = ["네, 알겠습니다. 다음", "네, 잘 알겠습니다. 다음", "네, 알겠어요. 다음", "네, 잘 알겠어요. 다음"]      # 다른 호응을 방금 다 쓴 자리
        assert S.ack_for(persona, said, lack=True, answer=tail) == can                      # 여는 질문의 답이면 종전대로
        assert S.ack_for(persona, said, lack=True, answer=tail, in_case=True) != can      # 이야기 안의 답에는 고르지 않는다
        meta = {}
        got = S.fit_receive(can, last_answer=tail, persona_name=persona, coach_said=said, meta=meta, in_case=True)
        assert got != can and got.startswith("네") and meta.get("lack_ack") == 1
    # 못했다는 답(p296e t26 의 꼴)도 같다
    undone = "알게는 됐지만, 그때 맡은 일을 바꾸지는 못했습니다."
    assert "그럴 수" not in S.fit_receive("그럴 수 있습니다.", last_answer=undone, persona_name="Jessica", coach_said=[], meta={}, in_case=True)
    src = (ROOT / "diag_project/services/coach_s5.py").read_text(encoding="utf-8")
    assert src.count("in_case=in_story(") == 4      # 사례 안 턴 둘 · 넘어가는 턴 둘
    assert "여는 질문에 그런 일이 없었다거나 떠오르지 않는다고 한 답에만 쓴다" in S.RECV_LINES and "여는 질문에 그런 일이 없었다거나 떠오르지 않는다고 한 답에만 쓴다" in S.BRIDGE_SYSTEM
    assert all("그럴 수" not in c for _a, _b, c, _d in S._BR_EX_FORMAL + S._BR_EX_POLITE)      # 이야기 안의 답에 붙인 보기는 뺐다


# ── 4. '하나만 더'의 대상 — 꼬리 질문을 둘 쓴 사례 · 같은 이야기를 되풀이해 답한 하위역량은 고르지 않는다 ───────────────────
def test_p303_final_target_skips_two_tail_cases_and_retold_ones(monkeypatch):
    _on(monkeypatch)
    row = lambda sub, **kw: {"sub": sub, "turns": 2, "deep": False, "said_none": False, "spent": False, "strong": False, "answers": [PLAN], **kw}      # noqa: E731
    assert S.final_rank(row("가")) == 1      # 계획뿐인 답 — 고를 수 있다
    assert S.final_rank(row("가", turns=3, tails=2)) is None and S.final_rank(row("가", tails=1)) == 1
    assert S.final_rank(row("가", retold=True)) is None
    got, rec = S.final_target([row("가", turns=3, tails=2), row("나", retold=True), row("다", tails=1)])
    assert got == "다" and rec == [["가", None], ["나", None], ["다", 1]]
    assert S.final_target([row("가", turns=3, tails=2), row("나", retold=True)])[0] is None      # 남는 후보가 없으면 묻지 않는다
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert '"tails": max((int(e.get("leader_turns") or 0) - 1 for e in _own_f), default=0), "retold": any(e.get("repeat_of") is not None for e in _own_f)}' in src


# ── 5. 상대의 말·반응만 전한 답 — 짧은 호응 ─────────────────────────────────────────────────────────────────────
def test_p303_other_only_answer_gets_a_short_ack(monkeypatch):
    _on(monkeypatch)
    a = "그 팀원은 받아 적으면서 사례 설명이 그렇게 긴 줄 몰랐다고 했습니다."
    assert S.other_only(a) and S.other_only("설계한 팀원이 사정을 듣고는 먼저 그건 몰랐다고 말했습니다. 다음부터는 미리 묻겠다고도 했습니다.")
    # 리더가 묻거나 한 일이 있는 답 · 없다는 답은 아니다
    for b in ("처져 있던 팀원이 있어서 따로 점심을 먹으면서 무엇이 힘든지 물어봤습니다.", "그 팀원이 힘들다고 해서 제가 일부를 다른 사람에게 넘겼습니다.",
              "그 팀원은 연말까지 같은 과정을 맡았고, 그때 일을 바꾸지는 못했습니다.", "알겠다고 했습니다."):
        assert not S.other_only(b), b
    for persona, recv in (("Jessica", "받아 적던 팀원이 사례 설명이 길다는 걸 그 자리에서 알아차리게 하셨군요."), ("Ella", "받아 적으면서 사례 설명이 길었다는 걸 스스로 알아차렸군요.")):
        meta = {}
        got = S.fit_receive(recv, last_answer=a, persona_name=persona, coach_said=[], meta=meta, in_case=True)
        assert got in S.SHORT_ACKS["formal"] + S.SHORT_ACKS["polite"] and "알아차" not in got and meta.get("other_cut"), got
        assert "그러셨" not in got      # 리더가 한 일을 받는 꼴의 호응은 고르지 않는다
    # 리더가 한 일을 말한 답의 되짚기는 그대로
    did = "초안을 받아서 둘이 앉아 두 군데를 고쳤습니다."
    keep = "초안을 같이 보며 두 군데를 고치셨군요."
    assert S.fit_receive(keep, last_answer=did, persona_name="Jessica", coach_said=[], meta={}, in_case=True) == keep
    assert "상대의 말이나 반응을 리더가 그렇게 되게 한 일처럼 바꿔 말하지 않는다" in S.RECV_LINES and "리더가 그렇게 되게 한 일처럼 바꿔 말하지 않는다" in S.BRIDGE_SYSTEM


# ── D. 시뮬 리더 — 한 하위역량의 여는 질문에 계획으로 답하고 이어진 물음에 실제로 한 일을 말한다 ────────────────────────────
def test_p303_sim_leader_answers_one_opener_with_a_plan(monkeypatch):
    _on(monkeypatch)
    import json
    from tools.sim_leader import Leader, _load_profile
    p = _load_profile(str(ROOT / "tools/sim_profiles/detail_team_lead_s5_p303.json"))
    sub, ch = "인재육성", "people_management"
    ld = Leader(p, stub=True, provider="claude")

    async def _run():
        a = await ld.answer("물음입니까?", chapter=ch, instr="SWEEP_ANCHOR", target_sub=sub, bei_state=None)
        b = await ld.answer("실제로 해 보신 것은 무엇이었습니까?", chapter=ch, instr="SWEEP_FOLLOWUP", target_sub=None, bei_state=None)
        c = await ld.answer("그 뒤에는 무엇을 하셨습니까?", chapter=ch, instr="SWEEP_FOLLOWUP", target_sub=None, bei_state=None)
        return a, b, c
    a, b, c = asyncio.run(_run())
    assert [a, b] == p["plan_first"][sub] and c == Leader.NO_MATERIAL
    assert S.plan_answer(a) and not S.plan_answer(b) and S.done_deeds([b])
    assert p["usual_first"] and "plan_first" not in json.loads((ROOT / "tools/sim_profiles/detail_team_lead_s5_p30.json").read_text(encoding="utf-8"))
