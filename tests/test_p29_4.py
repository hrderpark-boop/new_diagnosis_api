"""(2026-12-16 P29-4) 대화 손질 일곱 가지 — 세 번째 질문의 답에 나온 사례 · 받는 방식 넷 · 이음말 · 처진 팀원 · 반응 질문 · 짧은 사례의 꼬리 질문 둘 · '하나만 더'의 문안."""
import asyncio
import json
import uuid

import pytest

from diag_project.data import competencies as K
from diag_project.services import bei_engine as B
from diag_project.services import coach_s1 as C1
from diag_project.services import coach_s5 as S
from diag_project.services import coach_v2 as V
from tests.test_p28_1 import _FakeLLM, _j, _run_route  # noqa: F401

HEARD = "작년 여름에 막내 기사가 부쩍 말이 없어져서 쉬는 시간에 무슨 일이 있는지 물어봤습니다."
TOLD = "물어보니 새벽 배차가 힘들다고 했습니다."
DID = "그래서 새벽 배차를 두 주 동안 제가 대신 나갔습니다."


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


# ── 1. 세 번째 질문에 나온 사례 ────────────────────────────────────────────────────────────────────────────────
def test_p294_case_told_at_the_third_question_stays_open_even_if_no_slot_is_full(client, seed_data, monkeypatch):
    """p293l: 앞의 두 '없다'가 진전 없는 턴으로 쌓여, 칸이 일부만 찬 세 번째 답이 '사례 없음'으로 닫혔다."""
    from diag_project.services import slot_judge as J
    orig = J.judge_slots

    async def _partial(llm, *, transcript, **kw):
        out = await orig(llm, transcript=transcript, **kw)
        if "서운한 일이" in (transcript[-1][1] or ""):
            out = {**out, "no_case": False, "incident": True, "slots": {k: {"status": "partial", "quote": ""} for k in B.SLOT_KEYS}}
        return out
    monkeypatch.setattr(J, "judge_slots", _partial)
    said, ep, turns, after, store, chapter, target = _run_route(client, monkeypatch, 2)
    assert ep.get("none_n") == 2 and ep.get("status") == "open" and not B.filled_slots(ep) and int(ep.get("stall") or 0) == 1 and int(ep.get("leader_turns") or 0) == 1, ep


# ── 2. 받는 방식 넷 ──────────────────────────────────────────────────────────────────────────────────────────
def test_p294_ways_are_read_from_the_text():
    for t, w in (("그러셨군요. 그때 무엇부터 하셨습니까?", "다"), ("네. 그때 무엇부터 하셨습니까?", "다"), ("아, 그랬군요. 그때 무엇부터 하셨습니까?", "다"),
                 ("네, 그런 일이 있었군요. 그때 무엇부터 하셨습니까?", "다"), ("배차부터 바꾸셨네요. 그때 무엇부터 하셨습니까?", "나"),
                 ("그 배차표를 본 기사님들은 뭐라고 했습니까?", "라"), ("마음이 무거우셨겠습니다. 그때 무엇부터 하셨습니까?", "가")):
        assert S.way_of(t) == w, t
    s = S.build_system("mid", "Lucas", sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=False)
    assert "라) 바로 질문" in s and "나)는 세 턴에 한 번쯤만 쓴다" in s and "앞 턴에서 되짚은 내용은 다시 되짚지 않는다" in s
    u = S.bridge_user([("model", "질문입니까?"), ("user", "첫 답입니다."), ("model", "질문입니까?"), ("user", "마지막 답입니다.")], "다음 질문입니까?", [], None)
    assert "[리더가 방금 한 답 — closing 은 이것만 받는다]\n마지막 답입니다.\n" in u


# ── 4 · 5. 처진 팀원 · 반응 질문 ────────────────────────────────────────────────────────────────────────────────
def test_p294_a_worn_out_member_is_a_hard_answer():
    for a in ("일 잘하던 기사가 요즘 축 처져 있었습니다.", "막내가 많이 지쳐 보였습니다.", "한 기사가 일을 버거워했습니다.", "새벽 근무로 힘들어하던 기사가 있었습니다."):
        assert S.hard_answer(a), a
    for a in ("배차 순서를 처음부터 다시 짰습니다.", "서류를 바로 처리했습니다.", "힘들어한 사람은 없었습니다."):
        assert not S.hard_answer(a), a
    assert "팀원이 눈에 띄게 처지거나 힘들어하는 것을 마주했거나" in S.RECV_LINES and S.EMPATHY_MAX == 2 and S.EMPATHY_MAX_BY == {"people_management": 3}


def test_p294_reaction_questions_already_used_are_told():
    used = ["네. 그때 기사님들은 어떤 반응을 보였습니까?", "그러셨군요. 그때 무엇부터 하셨습니까?"]
    blk = S.reacts_block(used)
    assert blk.count("\n- ") == 1 and "어떤 반응을 보였습니까?" in blk and S.reacts_block(used[1:]) == ""
    assert blk in S.build_user("mid", chapter="people_management", sub_name="권한위임", case=[("model", "질문입니까?"), ("user", DID)], coach_said=used)
    assert "그 장면에 있던 사람" in S.Q_LINES and not any("반응" in r[3] for r in S._EX_FORMAL + S._EX_POLITE)


# ── 6. 짧은 사례의 꼬리 질문 ────────────────────────────────────────────────────────────────────────────────────
def test_p294_tail_asks_what_the_leader_did(monkeypatch):
    _on(monkeypatch)
    assert S.heard_only(HEARD) and S.heard_only(TOLD) and not S.heard_only(DID) and not S.heard_only("그런 적은 없습니다.")
    for a in ("직원들이 고칠 곳을 직접 말하게 했습니다.", "순서를 정해 벽에 붙였습니다.", "기사마다 쉬는 날을 하루씩 늘려 줬습니다."):
        assert not S.heard_only(a), a
    part, full = {"action": {"status": "partial", "quote": ""}}, {"action": {"status": "filled", "quote": DID}}
    assert S.tail_again(part, [HEARD, TOLD]) and S.tail_again({"action": {"status": "filled", "quote": HEARD}}, [HEARD, TOLD])
    for slots, ans in ((part, [HEARD, DID]), (part, [DID, TOLD]), (full, [HEARD, TOLD]), (part, [HEARD, "그 뒤는 기억이 잘 나지 않습니다."]), (part, [])):
        assert not S.tail_again(slots, ans), ans
    assert not S.tail_again(part, [HEARD, "따로 한 것은 없습니다."])      # (P29-5 4) 한 번 더 묻게 했었다 → (P30-4 2) 묻지 않고 닫는다 — 그 답이 근거다
    case = [("model", "그런 일이 있으셨습니까?"), ("user", HEARD)]

    def _r(**kw):
        llm, meta = _FakeLLM([_j("행동", "라", "", "그 얘기를 듣고 리더님은 어떤 일부터 하셨습니까?")]), {}
        out = asyncio.run(V.render_s(llm, mode="mid", chapter="people_management", sub_name="동기부여", persona_name="Lucas", single_tail=True, meta=meta, coach_said=[], **kw))
        return out, llm.calls[0]
    out, call = _r(case=case)
    assert out[1] == "llm" and S.TAIL_LINE in call["system_instruction"] and S.HEARD_BLOCK in call["prompt"]
    out, call = _r(case=case + [("model", "그 기사는 뭐라고 했습니까?"), ("user", TOLD)], tail_last=True)
    assert out[1] == "llm" and S.TAIL_LAST_LINE in call["system_instruction"] and S.TAIL_LINE not in call["system_instruction"] and S.HEARD_BLOCK not in call["prompt"]


@pytest.mark.parametrize("on", [True, False])
def test_p294_route_at_most_two_tails_and_every_sub_still_asked(client, seed_data, monkeypatch, on):
    """한 번 더 물을 자리라고 늘 답하게 해도 — 사례당 꼬리 질문은 둘까지이고, 영역의 하위역량은 모두 자기 질문을 받는다. 꺼져 있으면 하나뿐이다."""
    for k, v in (("FM_LLM_STUB", "1"), ("FM_PREWARM", "0"), ("FM_COACH_V2", "1"), ("FM_COACH_MODEL", "sonnet")):
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("FM_SCALE5", "1") if on else monkeypatch.delenv("FM_SCALE5", raising=False)
    for k in ("LLM_PROVIDER", "FM_HALF_LEVEL", "FM_REPEAT_OTHER"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(S, "tail_again", lambda slots, answers: True)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from tests.test_p28_1 import ROOT
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch = "organization_management"
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/edu_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={"email": f"p294-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": {v: k for k, v in COACH_UUID_TO_KEY.items()}["6"], "participant_id": login.json()["participant_id"],
                                                          "template_id": "10000000-0000-0000-0000-000000000008", "force_new": True}, headers=hdr)
    sid = start.json()["session_id"]
    coach_text, queue, meta, seen = start.json().get("coach_response_message") or "", list(ONBOARDING), {}, False
    for i in range(1, 50):
        u = queue.pop(0) if queue else asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=meta.get("instruction_used"), target_sub=meta.get("target"),
                                                                 bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei")))
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        coach_text, meta = body.get("coach_response_message") or "", body.get("_phase3a_metadata") or {}
        seen = seen or meta.get("chapter") == ch
        if seen and meta.get("chapter") != ch:
            break

    async def _read():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    store = client.portal.call(_read)
    eps = B.episodes(store, ch)
    sweeps = [e for e in eps if e.get("kind") == "sweep" and not e.get("final_ask")]
    assert sweeps and all(int(e.get("leader_turns") or 0) <= (3 if on else 2) for e in sweeps), [(e.get("opener_sub"), e.get("leader_turns")) for e in sweeps]
    assert any(e.get("tail2") for e in sweeps) == on
    subs = {v["name"] for v in K.COMPETENCY_FRAMEWORK[ch]["indicators"].values()}
    assert {e.get("opener_sub") for e in eps} >= subs and B.bei_turns(store, ch) <= B.chapter_budget(ch) + 1      # '하나만 더' 한 턴은 예산 밖


# ── 7. '하나만 더'의 문안 ───────────────────────────────────────────────────────────────────────────────────────
def test_p294_final_question_is_the_given_opener_and_the_model_writes_only_the_summary(monkeypatch):
    _on(monkeypatch)
    fixed = "팀원 각자 강점을 보고 역할을 바꿔주신 적, 근래에 있으셨습니까?"
    llm, meta = _FakeLLM([json.dumps({"direction": "리더님은 배차를 직접 다시 짜고 새벽 조를 대신 맡으셨습니다.", "question": "평소에 어떻게 하십니까?"}, ensure_ascii=False)]), {}
    convo = [("model", "질문입니까?"), ("user", "배차를 다시 짰습니다."), ("model", "질문입니까?"), ("user", DID)]
    text, how = asyncio.run(C1.render_final_ask(llm, chapter="people_management", sub_name="업무분장", convo=convo, fallback_q="다른 문안입니까?", asked_qs=[], sub_names=["업무분장"],
                                                persona_name="Lucas", meta=meta, n_heard=2, fixed_q=fixed))
    assert text.endswith(fixed) and "평소에" not in text and "다른 문안" not in text and how == "llm" and meta["question"] == "anchor" and "배차를 직접 다시 짜고" in text
    assert "question" not in llm.calls[0]["prompt"] and C1.FINAL_Q_OPEN_LINE not in llm.calls[0]["prompt"]


def test_p294_openers_ask_about_the_past():
    for k in K.NONE_SCENES_S5:
        for q in K.get_anchor_questions(k) + [K.WIDE_ANCHOR_QUESTIONS_S5.get(k) or ""]:
            assert not any(x in q for x in ("평소에 어떻게", "어떻게 하세요", "어떻게 하시나요")), q
