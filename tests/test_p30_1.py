"""(2026-12-18 P30-1) 12/17·12/18 실세션 점검 — 시간대 인사 · 둘째 잡담 건너뛰기 · 평소 방식으로 답한 여는 답 · '하나만 더'의 대상 ·
쉬어 가기 뒤 이어 가는 턴 · 앞 절의 조건 · 공감 한 문장 · 생각을 묻는 질문. 여기 문장은 실세션의 말이 아니다."""
import asyncio
import uuid
from types import SimpleNamespace as NS

import pytest

from diag_project.services import bei_engine as B
from diag_project.services import coach_s1 as C1
from diag_project.services import coach_s5 as S
from diag_project.services import coach_v2 as V
from diag_project.services import time_greeting as T
from tests.test_p28_1 import ROOT

USUAL = "매대가 어지러우면 저는 먼저 같이 치우고 나서 왜 그랬는지 묻는 편입니다."
USUAL2 = "점장이 늦으면 제가 문을 열어 두고 오면 커피부터 건네는 편입니다."


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


def _route_env(monkeypatch, on=True):
    for k, v in (("FM_LLM_STUB", "1"), ("FM_PREWARM", "0"), ("FM_COACH_V2", "1"), ("FM_COACH_MODEL", "sonnet")):
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("FM_SCALE5", "1") if on else monkeypatch.delenv("FM_SCALE5", raising=False)
    for k in ("LLM_PROVIDER", "FM_HALF_LEVEL", "FM_REPEAT_OTHER"):
        monkeypatch.delenv(k, raising=False)


def _start(client, coach="2"):
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    uid = {v: k for k, v in COACH_UUID_TO_KEY.items()}[coach]
    login = client.post("/api/v1/participants/token", json={"email": f"p301-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    r = client.post("/api/v1/diagnoses/start", json={"coach_id": uid, "participant_id": login.json()["participant_id"],
                                                      "template_id": "10000000-0000-0000-0000-000000000008", "force_new": True}, headers=hdr)
    assert r.status_code == 201, r.text
    sid = r.json()["session_id"]

    def say(text):
        x = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": text}, headers=hdr)
        assert x.status_code in (200, 201), x.text[:300]
        return x.json().get("coach_response_message") or "", x.json().get("_phase3a_metadata") or {}
    return say, r.json().get("coach_response_message") or "", sid


def _store(client, sid):
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession

    async def _read():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    return client.portal.call(_read)


# ── 6. 시간대 인사 ───────────────────────────────────────────────────────────────────────────────────────────
def test_p301_dayparts(monkeypatch):
    _on(monkeypatch)
    for h, m, want in ((5, 0, "오전"), (10, 59, "오전"), (11, 0, "점심"), (13, 59, "점심"), (14, 0, "오후"), (17, 59, "오후"), (18, 0, "저녁"), (20, 59, "저녁"),
                       (21, 0, "늦은 시간"), (22, 0, "늦은 시간"), (0, 30, "늦은 시간"), (4, 59, "늦은 시간")):
        assert T.daypart(h, m) == want, (h, m)
    monkeypatch.delenv("FM_SCALE5")
    assert T.daypart(22, 0) == "저녁" and T.daypart(11, 30) == "오전 마무리"      # 꺼진 경로는 종전 경계


def test_p301_greetings_do_not_ask_about_meals():
    rows = [q for g in S.GREETINGS.values() for q in g.values()] + [q for g in S.SMALLTALKS.values() for q in g]
    for q in rows:
        assert not any(w in q for w in ("식사", "드셨", "드시", "점심", "저녁")), q
    for p, end in (("Lucas", "셨습니까?"), ("Ella", "셨어요?")):
        t = S.greeting("늦은 시간", p)
        assert t.startswith("늦은 시간에 시간 내 주셨군요.") and t.endswith(end)
        assert all(S.smalltalk(p, i) in S.SMALLTALKS["formal" if p == "Lucas" else "polite"] for i in range(7))


@pytest.mark.parametrize("on,answer,skipped", [(True, "뭐 늘 똑같죠", True), (True, "아침부터 회의가 세 개나 있어서 정신이 없었네요", False), (False, "뭐 늘 똑같죠", False)])
def test_p301_route_short_answer_goes_straight_to_the_role(client, seed_data, monkeypatch, on, answer, skipped):
    _route_env(monkeypatch, on)
    say, _, _ = _start(client)
    t1, m1 = say("안녕하세요, 박기진입니다.")
    t2, m2 = say(answer)
    assert (m2.get("probe_type_used") == "ROLE_ASK") is skipped, (t2, m2)
    if not skipped:
        if on:
            assert t2.rstrip().endswith(S.SMALLTALKS["formal"]) or V.has_question(t2)
        t2, m2 = say("주말에는 주로 산에 다닙니다.")
        assert m2.get("probe_type_used") == "ROLE_ASK", (t2, m2)
    # 그 뒤의 순서는 건너뛴 세션도 같다 — 하는 일 → 기대 → 진단 안내
    t3, m3 = say("매장 다섯 곳의 운영을 맡고 있고 점장 다섯 명과 일합니다.")
    t4, m4 = say("제가 팀을 어떻게 이끄는지 돌아보고 싶습니다.")
    assert m3.get("instruction_used") == "RAPPORT_BUILDING" and m3.get("probe_type_used") != "ROLE_ASK", (t3, m3)
    assert m4.get("instruction_used") != "RAPPORT_BUILDING", (t4, m4)


def test_p301_smalltalk_skip_rules(monkeypatch):
    _on(monkeypatch)
    assert S.skip_smalltalk("그저 그래요") and S.skip_smalltalk("") and not S.skip_smalltalk("오전에 매장 두 곳을 돌고 왔습니다")
    u, r = NS(role="user", probe_type_used=None), NS(role="model", probe_type_used="ROLE_ASK")
    c = NS(role="model", probe_type_used=None)
    assert S.smalltalk_skipped([c, u, c, u, r, u]) == 1 and S.smalltalk_skipped([c, u, c, u, c, u, r, u]) == 0 and S.smalltalk_skipped([c, u]) == 0
    monkeypatch.delenv("FM_SCALE5")
    assert S.smalltalk_skipped([c, u, c, u, r, u]) == 0


# ── 7. 평소 방식으로 답한 여는 답 ───────────────────────────────────────────────────────────────────────────────
def test_p301_usual_way_rules():
    j = lambda inc, act, none=False: {"incident": inc, "no_case": none, "slots": {"action": {"status": act}}}      # noqa: E731
    assert S.usual_way(j(False, "partial"), USUAL) and S.usual_way(j(False, "filled"), USUAL)
    assert not S.usual_way(j(False, "empty"), USUAL) and not S.usual_way(j(True, "partial"), USUAL) and not S.usual_way(j(None, "partial"), USUAL)
    assert not S.usual_way(j(False, "partial", True), USUAL) and not S.usual_way(j(False, "partial"), "없습니다.") and not S.usual_way({"error": "x"}, USUAL)
    for p in ("Lucas", "Ella"):
        a = S.usual_ask(p)
        assert a.startswith("평소 그렇게 해 오셨군요.") and "그럴 수 있" not in a and S.usual_ask(p, [a]) != a


@pytest.mark.parametrize("on", [True, False])
def test_p301_route_usual_way_asks_for_one_time(client, seed_data, monkeypatch, on):
    _route_env(monkeypatch, on)
    from diag_project.services import slot_judge as J
    from tools.sim_leader import Leader, _load_profile
    orig = J.judge_slots

    async def _judge(llm, *, transcript, **kw):
        out = await orig(llm, transcript=transcript, **kw)
        if transcript[-1][1] in (USUAL, USUAL2):
            out = {**out, "no_case": False, "incident": False, "slots": {k: {"status": "partial" if k in ("context", "action") else "empty", "quote": ""} for k in B.SLOT_KEYS}}
        return out
    monkeypatch.setattr(J, "judge_slots", _judge)
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/summary_team_lead.json")), stub=True, provider="claude")
    say, text, sid = _start(client)
    text, meta = say("안녕하세요, 박기진입니다.")
    for _ in range(20):
        if meta.get("instruction_used") in ("COMPETENCY_ALIGN", "EPISODE_OPEN", "SWEEP_ANCHOR") and meta.get("target"):
            break
        text, meta = say(asyncio.run(leader.answer(text, chapter=meta.get("chapter"), instr=meta.get("instruction_used"), target_sub=meta.get("target"),
                                                   bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei"))))
    sub, ch = meta.get("target"), meta.get("chapter")
    text, meta = say(USUAL)
    st = _store(client, sid)
    ep = next(e for e in B.episodes(st, ch) if e.get("opener_sub") == sub)
    if not on:
        assert text not in S.USUAL_ASKS["formal"] and not ep.get("usual_asked") and not any("usual_way" in g for g in st.get("guard_log") or [])
        return
    assert text in S.USUAL_ASKS["formal"] and meta.get("bei") == "usual_ask", (text, meta)
    assert ep.get("usual_asked") == 1 and not ep.get("none_n") and int(ep.get("leader_turns") or 0) == 0 and B.bei_turns(st, ch) == 0 and ep.get("status") == "open", ep
    # 다시 평소 방식으로 답해도 사례 없음으로 닫거나 '그럴 수 있습니다'로 받지 않는다
    text, meta = say(USUAL2)
    ep = next(e for e in B.episodes(_store(client, sid), ch) if e.get("opener_sub") == sub)
    assert "그럴 수 있" not in text and not ep.get("none_n") and ep.get("status") != "no_case" and meta.get("instruction_used") != "NO_CASE_REFRAME", (text, ep)


# ── 8. '하나만 더'의 대상 ────────────────────────────────────────────────────────────────────────────────────
def _row(sub, turns=2, strong=True, answers=("매대 순서를 제가 바꿨습니다. 점장에게 새 순서를 알려 줬습니다.",), **kw):
    return {"sub": sub, "turns": turns, "deep": False, "said_none": False, "spent": False, "strong": strong, "answers": list(answers), **kw}


def test_p301_final_target_picks_what_the_analysis_would_leave_low():
    plan = _row("계획뿐", answers=("내년에는 점장 교육을 맡겨 보려고 합니다.",))
    weak, one = _row("약함", strong=False), _row("하나뿐", answers=("매대 순서를 제가 바꿨습니다.",))
    assert S.final_rank(plan) in (0, 1) and S.final_rank(weak) == 2 and S.final_rank(one) == 3 and S.final_rank(_row("충분")) is None
    assert S.final_target([one, weak, _row("충분"), plan])[0] == "계획뿐" and S.final_target([one, _row("충분"), weak])[0] == "약함"
    # 없다고 한 것 · 문안을 다 쓴 것은 약해도 고르지 않는다
    for kw in ({"said_none": True}, {"spent": True}):
        assert S.final_rank(_row("가", strong=False, **({"turns": 2} | kw))) is None, kw
    # (P31-1 B-5) 깊이 물은 것(네 턴 이상 · 깊은 사례)은 강한 근거로 잡혔을 때만 고르지 않는다 — 잡히지 않았으면 여러 턴을 물었어도 먼저 고른다
    for kw in ({"turns": S.DEEP_TURNS}, {"deep": True}):
        assert S.final_rank(_row("가", strong=False, **({"turns": 2} | kw))) == 2, kw
        assert S.final_rank(_row("가", strong=True, **({"turns": 2} | kw))) is None, kw
    got, log = S.final_target([_row("가", turns=5, strong=False), _row("나")])
    assert got == "가" and log == [["가", 2], ["나", None]]
    got, log = S.final_target([_row("가", turns=5), _row("나")])
    assert got is None and log == [["가", None], ["나", None]]
    # 강한 근거로 잡히지 않은 것이 짧게 물은 것(3)보다 먼저다
    assert S.final_target([_row("하나뿐", answers=("매대 순서를 제가 바꿨습니다.",)), _row("깊지만 약함", turns=5, deep=True, strong=False)])[0] == "깊지만 약함"


# ── 9. 쉬어 가기 뒤 ──────────────────────────────────────────────────────────────────────────────────────────
def test_p301_resume_turn_is_only_the_question():
    q = "새 매장을 여실 때 인원은 어떻게 나누셨습니까?"
    assert S.ask_only(f"네, 그러셨군요. 이번에는 다른 일을 여쭙겠습니다. {q}") == q and S.ask_only(q) == q
    assert S.ask_only("여기까지 듣겠습니다.") == "여기까지 듣겠습니다." and S.ask_only("가\n나입니까?") == "가\n나입니까?"
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert src.index("_body_rl = _ao_5(_body_rl)") < src.index('clean_reply = f"{_lead_rl} {_body_rl.lstrip()}"')


# ── 10. 앞 절 ────────────────────────────────────────────────────────────────────────────────────────────────
def test_p301_lead_clause_only_after_a_retold_story():
    ch, strong = "people_management", [{"episode": 1, "strength": "strong"}]
    ep = lambda sub, **kw: {"opener_sub": sub, "kind": "sweep", **kw}      # noqa: E731
    st = lambda eps: {"episodes": {ch: eps}, "covered": {ch: {"권한위임": strong}}}      # noqa: E731
    assert B.other_than_mark(st([ep("갈등관리"), ep("신뢰형성")]), ch, "권한위임") is None and B.heard_tag(st([ep("갈등관리")]), ch, "권한위임") == 1
    assert B.other_than_mark(st([ep("갈등관리"), ep("신뢰형성", repeat_of=1)]), ch, "권한위임") == {"tag": 1, "n": 0}
    assert B.other_than_mark(st([ep("갈등관리", repeat_of=1), ep("신뢰형성")]), ch, "권한위임") == {"tag": 1, "n": 0}
    assert B.other_than_mark(st([ep("갈등관리", repeat_of=1), ep("신뢰형성"), ep("동기부여")]), ch, "권한위임") is None      # 직전 두 사례 밖


def test_p301_route_only_that_is_still_accepted_without_the_clause(client, seed_data, monkeypatch):
    """앞 절을 붙이지 않은 여는 질문에서도 '그 일뿐'이라는 답은 앞의 그 사례로 받아들인다 — 다른 장면을 다시 청하지 않는다."""
    from tests.test_p28_2 import _lead_route
    seen, ep, gl, sub, ch = _lead_route(client, monkeypatch, ["아까 말씀드린 것 말고는 없습니다."])
    assert not any(l in seen[0][1] for l in C1.Q_LEADS) and not ep.get("other_than") and ep.get("heard_in") == 1
    assert seen[1][0] == "SWEEP_FOLLOWUP" and ep.get("repeat_of") == 1 and not ep.get("none_n")
    # 그냥 없다고 하면 세 단계로 간다
    seen, ep, gl, sub, ch = _lead_route(client, monkeypatch, ["딱히 그런 일은 없었던 것 같아요."])
    assert seen[1][0] == "NO_CASE_REFRAME" and ep.get("repeat_of") is None


# ── 11. 공감 한 문장 · 생각을 묻는 질문 ────────────────────────────────────────────────────────────────────────
def test_p301_empathy_is_one_sentence_and_questions_ask_for_deeds(monkeypatch):
    _on(monkeypatch)
    for q in ("그때 정리한 것과 지금 매출은 어떻게 이어져 있다고 보십니까?",):
        assert S.think_question(q), q
    for q in ("그 뒤로 매대는 어떻게 쓰고 계십니까?", "점장은 그 순서를 보고 뭐라고 했습니까?", "그때 무엇부터 하셨습니까?", "그 말은 어떤 뜻이라고 말씀하셨습니까?"):
        assert not S.think_question(q), q
    sys_f = S.build_system("mid", "Lucas", sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=False)
    assert "공감은 한 문장으로 끝낸다" in sys_f and "한 일과 있었던 일만 묻는다" in sys_f and "한 문장으로 끝내고" in S.bridge_system("Ella")
    assert "이어져 있다고" not in sys_f      # 실세션의 금지 예는 지시문에 넣지 않는다(CLAUDE.md)
