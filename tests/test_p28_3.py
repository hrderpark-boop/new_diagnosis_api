"""(2026-12-16 P28-3) 시뮬 p282 판정 반영 — 받는 말 마무리. 5점 척도(FM_SCALE5=1) · Sonnet 경로.

  1. 맺는 꼴과 받는 방식을 섞는다 — 보기가 섞여 있고, 앞 턴의 맺는 꼴·세 번 이어진 방식을 입력에서 알린다. 질문 앞 절에 녹인 것도 받은 것으로 친다.
  2·3·5·6. 공감의 자리 · 한 가지만 · 바로 앞 답만 · 이미 들은 것 — 지시문의 방향으로만(검사를 쌓지 않았다).
  4. '그 일이 전부입니다' 뒤 — 들을 것이 없으면 받아들이고 넘어간다.
  7. 영역 요약에서 리더가 한 일은 높인다 · 팀원을 높이는 말은 걸지 않는다.
  8. 시뮬 리더의 답에 도구의 말이 나오지 않는다.
LLM 호출 없음. 실행: pytest tests/test_p28_3.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project.services import bei_engine as B  # noqa: E402
from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_s5 as S  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402
from tests.test_p28_2 import CASE, _FakeLLM, _lead_route, _on  # noqa: E402

A = "민원이 잦은 업무를 앞 창구로 옮기고 안내 직원을 한 명 세웠습니다."
Q_MELT = "민원이 잦은 업무를 앞 창구로 옮기셨을 때, 창구 직원들은 어떤 말을 했습니까?"
Q = "그 자리에서 창구 직원들은 어떤 말을 했습니까?"


def _sys(persona="Lucas", **kw):
    return S.build_system("mid", persona, **{**dict(sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=False), **kw})


def test_p283_receive_melted_into_the_question_counts_as_received(monkeypatch):
    _on(monkeypatch)
    kw = dict(case_qs=[], asked=set(), plan="none")
    assert S.recv_in_question(Q_MELT, A) and S.way_of(Q_MELT) == "라" and S.recv_end(Q_MELT) == "바로"
    assert "no_recv" not in S.text_issues("", Q_MELT, leader_texts=[A], **kw)
    assert S.recv_in_question("직접 찾아가셨다니, 그 자리에서 무슨 말부터 꺼내셨습니까?", "그날 바로 직접 찾아갔습니다.")
    # 앞 절이 방금 답을 받지 않은 것 · 가리키는 말뿐인 질문 · 없다는 답 — 받는 말이 없는 턴이다
    #   (P29-4 2) 가리키는 말이나 답의 낱말로 이어지는 질문은 받는 말이 없어도 된다
    assert not S.recv_in_question(Q, A) and "no_recv" not in S.text_issues("", Q, leader_texts=[A], **kw)
    for q, a in ((Q_MELT, "지난주 회식은 취소했습니다."), (Q_MELT, "없습니다."), ("리더님은 무엇부터 하셨습니까?", A)):
        assert not S.recv_in_question(q, a) and "no_recv" in S.text_issues("", q, leader_texts=[a], **kw), q
    # 만드는 길 — receive 가 비어도 다시 쓰지 않고 그대로 나간다
    llm, meta = _FakeLLM([json.dumps({"ask": "반응", "way": "나", "pick": 0, "receive": "", "question": Q_MELT}, ensure_ascii=False)]), {}
    out = asyncio.run(S.render(llm, mode="mid", chapter="people_management", sub_name="갈등관리", case=CASE, persona_name="Lucas", coach_said=[], trace=[], meta=meta,
                               asked=set(), can_close=False, single_tail=False, prior=None))
    assert out == (Q_MELT, "llm") and meta["recv"] == 1 and meta["way_seen"] == "라" and len(llm.calls) == 1
    # 회귀 점검의 '받는 말 없는 턴'도 같은 정의를 쓴다
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC
    m = lambda t, text: {"t": t, "role": "model", "chapter": "people_management", "instr": "EPISODE_PROBE", "content": text, "guard": {"v2": "mid", "total": 1.0}}      # noqa: E731
    u = lambda text: {"role": "user", "chapter": "people_management", "content": text}      # noqa: E731
    c = RC.s5_conditions({"status": "completed", "rows": [u(A), m(1, Q_MELT), u("지난주 회식은 취소했습니다."), m(2, Q_MELT), u(A), m(3, Q)]})
    assert c["no_recv_n"] == 1 and [x.split()[0] for x in c["no_recv_list"]] == ["t2"]


def test_p283_endings_are_mixed_in_examples_and_told_in_the_input(monkeypatch):
    _on(monkeypatch)
    for rows in (S._EX_FORMAL, S._EX_POLITE):
        ends = [S.recv_end(f"{r} {q}".strip()) for _, _, r, q in rows]
        assert {"군요", "네요", "거네요", "셨겠", "바로"} <= set(ends), ends
        ways = [S.way_of(f"{r} {q}".strip()) for _, _, r, q in rows]      # (P29-4 2) 되짚기는 여덟 가운데 둘이고 맺는 꼴이 다르다
        assert ways.count("나") == 2 and ways.count("다") == 2 and ways.count("라") == 2 and len({S.recv_end(f"{r} {q}") for _, w, r, q in rows if w == "나"}) == 2
    for rows in (S._BR_EX_FORMAL, S._BR_EX_POLITE):
        assert sum(r[2].endswith("군요.") for r in rows) <= 1
    assert "맺는 꼴을 섞는다" in _sys() and "맺는 꼴을 섞는다" in S.BRIDGE_SYSTEM
    na = [f"{x} {Q}" for x in ("민원이 잦은 업무부터 앞 창구로 옮기셨군요.", "줄 앞에 안내할 직원을 따로 한 명 세우셨네요.", "번호표 순서를 그날 바로 바꿔 붙이셨군요.")]
    blk = S.ways_block(na)
    assert "나(~군요), 나(~네요), 나(~군요)" in blk and "이번에는 나)를 쓰지 않고 다)나 라)로 받는다." in blk and blk.count("\n- 번호표 순서를") == 1
    blk = S.ways_block(na[:2])
    assert "세 번 이어졌다" not in blk
    ack = "네, 그러셨군요. " + Q
    blk = S.ways_block([na[0], ack, Q])      # 되짚은 뒤 두 턴이 지났다 — 써도 되는 자리, 앞의 꼴과 다르게
    assert "나)를 써도 되는 자리다. 앞의 되짚기가 '~군요'로 끝났으니 다른 꼴로 맺는다." in blk and "쓰지 않고" not in blk
    assert "다)가 세 번 이어졌다" in S.ways_block([ack] * 3)
    bu = S.bridge_user(CASE, "최근에 일을 맡겨 보신 적이 있습니까?", na, None)      # 넘어가는 턴도 같은 입력 — (P29-5 3) 받는 방식은 앞 방식이 아니라 그 답의 내용으로 정한다
    assert "나(~군요), 나(~네요), 나(~군요)" in bu and "이번은 한 이야기를 닫는 자리다." in bu and "이번에는 나)를 쓰지 않고" not in bu
    # 받는 말의 맺는 꼴로 허용한 '-신 거네요' — 걸리지 않는다. 종전에 걸던 꼴은 그대로 건다
    for x in ("아, 그래서 순서를 바꾸신 거네요.", "창구부터 옮기신 거군요."):
        assert not V.broken_end(x), x
    for x in ("미리 일러 주신 것이군요.", "그날 정한 거네요.", "분기마다 받고 계시는 거네요.", "먼저 물어보자는 거네요."):
        assert V.broken_end(x), x


def test_p283_lines_for_empathy_one_question_and_heard_things():
    s = _sys()
    for part in ("지나간 답의 어려움을 뒤늦게 꺼내지 않는다", "한 사례에서 한 번만 쓴다",      # 2
                 "묻는 말(어떤, 어떻게, 무엇, 무슨)은 질문에 한 번만 나온다",      # 3
                 "그 답에 없는 것을 얹지 않는다", "그 앞의 답을 끌어와 받지 않는다",      # 5
                 "여는 답에 이미 상대의 반응이나 결과가 들어 있으면 그것은 들은 것이다", "말을 바꿔서도 다시 묻지 않는다"):      # 6
        assert part in s, part
    for part in ("그렇게 적혀 있지 않은 답에는 붙이지 않는다", "그 앞의 답을 끌어와 받지 않는다", "그 답에 없는 것을 얹지 않는다"):
        assert part in S.BRIDGE_SYSTEM, part
    # p282 의 실제 문장·사용자가 든 예문은 지시문과 보기에 넣지 않았다
    whole = s + _sys("Ella") + S.bridge_system("Lucas") + S.bridge_system("Ella") + _sys(prior=True, single_tail=True, can_close=True)
    for gone in ("불거졌", "고쳐 쓰게", "숫자로 다시 쓰게", "오르지 않던 부서", "짚어 보셨", "해내셨"):
        assert gone not in whole, gone
    assert "셨겠습니다" not in _sys("Ella") and "습니까" not in _sys("Ella").replace("'~습니다/~습니까'", "")


def test_p283_prior_lines_and_close(monkeypatch):
    _on(monkeypatch)
    only = _sys(prior=True, single_tail=True, can_close=True)
    again = _sys(prior=True, single_tail=True)
    assert S.PRIOR_LINE in only and S.PRIOR_CLOSE_LINE in only and S.TAIL_ONE_LINE in only and S.TAIL_LINE not in only
    assert S.PRIOR_LINE in again and S.PRIOR_CLOSE_LINE not in again
    assert S.TAIL_LINE in _sys(single_tail=True) and S.PRIOR_LINE not in _sys(single_tail=True)


def _fake_render(result, calls):
    async def _r(llm, **kw):
        calls.append(kw)
        return result
    return _r


def test_p283_route_only_that_reply_may_close_without_a_question(client, seed_data, monkeypatch):
    """'그 일이 전부입니다' — 모델이 닫음을 내면 묻지 않고 다음 여는 질문으로 넘어간다(사례 없음이 아니라 repeat 로 닫는다)."""
    calls: list = []
    monkeypatch.setattr(V, "render_s", _fake_render((None, "close"), calls))
    seen, ep, gl, sub, ch = _lead_route(client, monkeypatch, ["그 일 말고는 딱히 없습니다. 그 일이 전부입니다."])
    (i0, t0), (i1, t1) = seen
    prior = [k for k in calls if k.get("prior")]
    assert len(prior) == 1 and prior[0]["can_close"] is True and prior[0]["single_tail"] is True
    assert i1 in ("SWEEP_ANCHOR", "EPISODE_OPEN", "CHAPTER_READY_TO_END") and t1 != t0, seen
    assert ep.get("status") == "repeat" and ep.get("repeat_of") == 1 and not ep.get("none_n"), ep
    assert any(g.get("only_close") for g in gl)


def test_p283_route_only_that_reply_one_question_then_moves_on(client, seed_data, monkeypatch):
    """들을 것이 남아 있으면 앞의 그 일에서 하나를 묻고, 그 답 뒤에 닫는다."""
    calls: list = []
    text = "네, 알겠습니다. 그 설문을 돌리셨을 때 팀원들은 어떤 의견을 냈습니까?"
    monkeypatch.setattr(V, "render_s", _fake_render((text, "llm"), calls))
    seen, ep, gl, sub, ch = _lead_route(client, monkeypatch, ["그 일 말고는 딱히 없습니다. 그 일이 전부입니다.", "순서를 바꾸자는 의견이 많아서 제가 그대로 반영했습니다."])
    assert seen[1] == ("SWEEP_FOLLOWUP", text) and seen[2][0] != "SWEEP_FOLLOWUP"
    assert ep.get("repeat_of") == 1 and ep.get("status") in ("sweep_done", "no_case") and sum(1 for k in calls if k.get("prior")) == 1, ep


def test_p283_team_members_may_be_honoured_and_area_summary_honours_the_leader(monkeypatch):
    _on(monkeypatch)
    for x in ("두 분이 끝까지 해내셨군요.", "팀원들이 먼저 순서를 정하셨네요.", "담당자가 먼저 말씀을 꺼내셨군요."):
        assert not S.hon_thing(x), x
    for x in ("그 방식이 지금까지 이어지셨군요.", "회의가 잘 마무리되셨네요."):
        assert S.hon_thing(x), x
    # (P31-1 B-7) 지시문은 팀원이 한 일에 높임을 붙이지 않게 바꿨다 — 검사(hon_thing)는 종전대로 팀원을 높인 말을 걸지 않는다(위)
    assert "팀원이 한 일에는 '-시-'를 붙이지 않는다" in _sys() and "팀원이 한 일에는 '-시-'를 붙이지 않는다" in S.bridge_system("Ella") and V.S5_HON_LINE not in _sys()
    assert "높여도 되고 높이지 않아도 된다" not in _sys()
    assert "풀이말은 이어지는 것마다 높여 쓴다" in C1.DIRECTION_S5
    monkeypatch.delenv("FM_SCALE5")
    assert "높여 쓴다" not in C1._direction_line(None)


def test_p283_sim_leader_does_not_talk_like_a_tool():
    from tools.sim_leader import Leader, _load_profile
    ld = Leader(_load_profile(str(ROOT / "tools/sim_profiles/detail_team_lead_s5_p28.json")), stub=True, provider="claude")
    assert ld._strip_tool_talk("재료에 안내 메일을 다시 보낸 뒤의 일에 대한 내용은 없습니다. 그 부분은 따로 기억나는 게 없습니다.") == ld.NO_MATERIAL
    assert ld._strip_tool_talk("그 점에 대한 기록은 없습니다.") == ""
    for x in ("강의 자료는 팀원이 만들었습니다.", "항목마다 담당을 정했습니다.", "그 뒤로는 따로 없습니다."):
        assert ld._strip_tool_talk(x) == x

    class _Svc:
        async def _generate_with_retry(self, **kw):
            self.kw = kw
            return "재료에 그 부서에 대한 내용은 없습니다."
    ld.stub, ld._svc = False, _Svc()
    ld.current = ld.p["episodes"][0]
    assert asyncio.run(ld._answer_matched("그 부서에서는 어떻게 했습니까?")) == ld.NO_MATERIAL
    assert "재료" not in ld._svc.kw["system_instruction"] and ld.TOOL_TALK_RULE in ld._svc.kw["system_instruction"]
