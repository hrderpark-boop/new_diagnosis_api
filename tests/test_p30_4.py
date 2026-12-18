"""(2026-12-18 P30-4) 되돌림 둘 + 손질 하나 — 5점 척도(FM_SCALE5=1) 경로.

  0. 가정 질문 검사 — 앞으로의 일을 묻는 꼴만. 지난 일을 묻는 조건 꼴은 뺀다(없다고 한 일을 조건을 달아 되묻는 것만 남긴다).
  1. 닫힌 꼴 꼬리 질문을 코드가 고쳐 쓰지 않는다. 있었는지 모르는 일은 있었는지를 묻는다.
  2. 두 번째 꼬리 질문 — 따로 한 것이 없다 · 하지 못했다는 답이면 묻지 않고 닫는다.
  3. 받는 말만 걸렸으면 받는 말만 짧은 호응으로 바꾼다(다시 쓰지 않는다).
LLM 호출 없음. 실행: pytest tests/test_p30_4.py
"""
from diag_project.services import coach_s5 as S
from diag_project.services import coach_v2 as V
from tests.test_p28_1 import ROOT, _FakeLLM, _j, _render
from tests.test_p30_1 import _on

HEARD = "봄에 새로 온 직원이 부쩍 지쳐 보여서 퇴근길에 무슨 일이 있는지 물어봤습니다."
PART = {"action": {"status": "partial", "quote": ""}}


# ── 0. 가정 질문 검사 ────────────────────────────────────────────────────────────────────────────────────────────
def test_p304_past_condition_is_not_a_hypothetical(monkeypatch):
    _on(monkeypatch)
    past = "식단표를 직원에게 직접 짜 보게 하신 적이 있다면 그때 무엇을 어떻게 하셨는지 들려주시겠습니까?"
    plan = "다음 학기에는 직원 한 사람에게 식단표를 짜 보게 하려고 합니다."
    none = "식단표는 제가 혼자 짰고, 직원에게 맡겨 본 적은 없습니다."
    assert not S.cond_question(past, plan) and not S.cond_question(past, "") and S.cond_question(past, none)
    assert "cond_q" not in S.text_issues("네.", past, leader_texts=[plan], case_qs=[], asked=set(), plan="own")
    assert "cond_q" in S.text_issues("네.", past, leader_texts=[none], case_qs=[], asked=set(), plan="own")
    from tools.regression_check import _S5_HYPO_RE as rx
    assert not rx.search(past) and rx.search("직원이 또 그만둔다고 한다면 어떻게 하시겠습니까?")
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC

    def rows(answer, q):
        return {"status": "completed", "rows": [
            {"t": 1, "role": "model", "chapter": "people_management", "instr": "SWEEP_ANCHOR", "content": "그런 일이 있으셨습니까?", "guard": {"v2": None, "total": 1.0}},
            {"t": 2, "role": "user", "chapter": "people_management", "instr": "SWEEP_FOLLOWUP", "content": answer},
            {"t": 2, "role": "model", "chapter": "people_management", "instr": "SWEEP_FOLLOWUP", "content": "네. " + q, "guard": {"v2": "mid", "total": 1.0}}]}
    assert RC.s5_conditions(rows(plan, past))["hypo_n"] == 0      # p303 t33 의 꼴 — 세지 않는다
    assert RC.s5_conditions(rows(none, past))["hypo_n"] == 1      # 없다고 한 일을 조건을 달아 되묻는 꼴(P28-5 3)은 그대로 센다


# ── 1. 닫힌 꼴 꼬리 질문 — 되돌림 ─────────────────────────────────────────────────────────────────────────────────
def test_p304_closed_tail_goes_out_as_written(monkeypatch):
    _on(monkeypatch)
    q = "그렇게 물어보신 뒤에 그 직원의 근무 시간에서 리더님이 달리 정해 주신 것이 있습니까?"
    case = [("model", "그런 일이 있으셨습니까?"), ("user", HEARD)]
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네, 그러셨군요.", q)]), mode="mid", case=case, persona_name="Jessica", single_tail=True)
    assert how == "llm" and text.endswith(q) and "q_open" not in meta
    assert not hasattr(S, "open_tail") and not hasattr(S, "closed_tail")
    for persona, form in (("Jessica", "'~신 것이 있습니까'"), ("Ella", "'~신 것이 있으세요'")):
        for kw in (dict(single_tail=False), dict(single_tail=True), dict(single_tail=True, tail_last=True), dict(single_tail=True, prior=True)):
            kw.setdefault("prior", False)
            sys_ = S.build_system("mid", persona, sub_name="동기부여", can_close=False, then_asked=False, **kw)
            assert form in sys_ and "예나 아니오로 답이 끝나는 꼴로 맺지 않는다" not in sys_ and "있었는지 없었는지를 묻지 않는다" not in sys_, (persona, kw)
            assert "이미 한 것으로 깔고 묻지 않는다" in sys_ and "리더가 이미 했다고 말한 일을 더 물을 때는 열린 꼴로 묻는다" in sys_
    assert "하지 않았다고 한 일, 했다고 말하지 않은 일을 한 것으로 깔고 묻지 않는다" in S._TAIL_FORM
    # 지시문의 보기는 꼴만 — 실제 턴의 문장이나 지시문의 예를 옮기지 않았다(CLAUDE.md)
    whole = S.Q_LINES + S._TAIL_FORM + S.RECV_LINES
    for said in ("넣어 준 때는 언제였습니까", "아직 계획이라고 하셨는데", "계획이시군요", "바꾸신 것이 있습니까"):
        assert said not in whole, said


# ── 2. 두 번째 꼬리 질문 ────────────────────────────────────────────────────────────────────────────────────────
def test_p304_second_tail_is_not_asked_after_a_clear_no(monkeypatch):
    _on(monkeypatch)
    # 따로 한 것이 없다 · 하지 못했다 · 바꾸지 못했다 — 묻지 않고 닫는다(그 답이 근거다)
    for a in ("근무 시간에 대해서는 따로 손본 것이 없습니다. 이야기를 듣고 알겠다고만 했습니다.",
              "힘들다는 말은 들었지만 그때 조를 바꿔 주지는 못했습니다. 그 직원은 여름까지 같은 조에서 일했습니다.",
              "그 직원이 맡은 조를 바꾸지는 못했습니다.",      # '직원이'는 안긴 절의 주어다 — 리더가 못 한 것
              "그 뒤로는 따로 챙기지 않았습니다.", "딱히 한 일은 없습니다."):
        assert S.said_undone(a) and not S.tail_again(PART, [HEARD, a]), a
        assert not S.tail_again({"action": {"status": "empty", "quote": ""}}, [HEARD, a]), a      # 칸 판정이 비어 있어도 묻지 않는다
    # 상대의 말·반응만 전한 답 — 리더가 한 일에 대한 말이 없다. 한 번 더 묻는다
    for a in ("물어보니 아침 조가 버겁다고 했습니다. 잠도 모자란다고 했습니다.", "그 직원은 괜찮다고만 했습니다.", "그 직원은 끝내 자격 시험을 치르지 못했습니다.",
              "그 직원은 아침 조가 힘들어서 못 하겠다고 했습니다."):
        assert not S.said_undone(a) and S.tail_again(PART, [HEARD, a]), a
    # 계획뿐인 답은 종전대로 한 번 더(P30-3 1) — 다만 하지 못했다는 말이 함께 있으면 닫는다
    assert S.tail_again(PART, [HEARD, "다음 달에는 조를 바꿔 주려고 합니다."])
    assert not S.tail_again(PART, [HEARD, "아직 조를 바꿔 주지는 못했습니다. 다음 달에는 바꿔 주려고 합니다."])
    # 한 일을 말한 답 · 기억나지 않는다는 답 — 종전대로 묻지 않는다
    for a in ("다음 주부터 낮 조로 옮겨 줬습니다.", "그 뒤는 기억이 잘 나지 않습니다."):
        assert not S.tail_again(PART, [HEARD, a]), a
    assert "하지 못했다, 따로 한 것은 없다는 말이면" not in S.TAIL_LAST_LINE
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert 'ep.get("tail2") or int(ep.get("leader_turns") or 0) != 2' in src      # 사례당 둘의 상한은 그대로


# ── 3. 받는 말만 걸렸을 때 ─────────────────────────────────────────────────────────────────────────────────────
def test_p304_only_the_receive_is_swapped_when_only_the_receive_fails(monkeypatch):
    _on(monkeypatch)
    plan = "다음 학기에는 직원 한 사람에게 식단표를 처음부터 짜 보게 하려고 합니다. 여름에는 위생 교육도 한 번 보낼 계획입니다."
    q = "그러면 그 전에, 직원에게 새로 배울 일을 리더님이 직접 골라 실제로 맡겨 보신 일은 어떤 것이 있었습니까?"
    case = [("model", "직원 한 사람의 성장을 위해 따로 계획해 보신 적, 최근에 있습니까?"), ("user", plan)]
    llm = _FakeLLM([_j("행동", "나", "다음 학기와 여름에 하실 계획이시군요.", q)])      # 이름씨 뒤 높임 — 받는 말에만 걸린다
    text, how, meta = _render(llm, mode="mid", case=case, persona_name="Jessica", sub_name="인재육성", chapter="people_management", single_tail=True)
    assert how == "llm" and len(llm.calls) == 1 and "rewrite" not in meta and meta["recv_swap"] == "hon" and meta["way"] == "다"
    assert text.endswith(q) and "계획이시군요" not in text
    ack = V.recv_of(text)[0]
    assert ack in S.SHORT_ACKS["formal"] and "그러셨" not in ack and "그랬" not in ack and "있었" not in ack      # 하려는 것만 말한 답 — 지난 일을 받는 꼴은 고르지 않는다
    # 걸린 것이 없으면 그대로 · 질문에도 걸렸으면 종전대로 한 번 다시 쓴다
    ok = _FakeLLM([_j("행동", "다", "네.", q)])
    assert _render(ok, mode="mid", case=case, persona_name="Jessica", sub_name="인재육성", chapter="people_management", single_tail=True)[1] == "llm" and len(ok.calls) == 1
    bad_q = "그 계획이 직원의 성장과 어떻게 이어져 있다고 보십니까?"
    llm = _FakeLLM([_j("행동", "나", "다음 학기와 여름에 하실 계획이시군요.", bad_q), _j("행동", "다", "네.", q)])
    text, how, meta = _render(llm, mode="mid", case=case, persona_name="Jessica", sub_name="인재육성", chapter="people_management", single_tail=True)
    assert how == "llm_retry" and len(llm.calls) == 2 and "think_q" in meta["rewrite"] and text.endswith(q)
    # 리더가 하지 않은 말을 리더의 말로 옮기지 않는다 — 지시문 한 줄(검사는 두지 않았다)
    for persona in ("Jessica", "Ella"):
        assert "리더가 하지 않은 말을 '~라고 하셨는데', '~라고 하셨지요' 하고 리더가 한 말처럼 옮기지도 않는다." in S.build_system(
            "mid", persona, sub_name="인재육성", can_close=False, single_tail=True, prior=False, then_asked=False)
