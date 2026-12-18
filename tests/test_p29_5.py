"""(2026-12-16 P29-5) 남은 여섯 가지 — '그럴 수 있습니다'의 자리 · '하나만 더'의 문안 · 닫는 답 받기 · 두 번째 꼬리 질문 · 깨진 꼴 · 하지 않은 일 되짚기."""
import asyncio
import sys
import uuid

import pytest

from diag_project.data import competencies as K
from diag_project.services import bei_engine as B
from diag_project.services import coach_s5 as S
from tests.test_p28_1 import ROOT

NONE = ("그런 적은 없었습니다.", "기억이 잘 나지 않습니다.", "딱히 떠오르는 일이 없습니다.", "글쎄요, 잘 모르겠습니다.")
TOLD_WITH_NO = ("예산이 없어서 차량 두 대를 제가 빌려 왔습니다.", "나머지는 손대지 않았습니다. 첫 배차만 제가 바꿨습니다.", "세 번 다 제가 나가서 달랬습니다. 달라진 것은 없습니다.")
Q = "그때 기사님들께는 무엇부터 말씀하셨습니까?"


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


# ── 1. '그럴 수 있습니다' ────────────────────────────────────────────────────────────────────────────────────
def test_p295_it_can_be_so_only_after_no_case_or_no_memory(monkeypatch):
    _on(monkeypatch)
    for a in NONE:
        assert S.none_or_forgot(a), a
    for a in TOLD_WITH_NO + ("따로 한 것은 없습니다.", "끝내 바꾸지 못했습니다.", ""):
        assert not S.none_or_forgot(a), a
    for persona in ("Lucas", "Ella"):
        said: list[str] = []
        for a in TOLD_WITH_NO * 2 + ("끝내 바꾸지 못했습니다.",) * 4:      # 앞에서 무엇을 썼든 고르지 않는다
            x = S.ack_for(persona, said, lack=S.no_follow(a), answer=a)
            assert "그럴 수" not in x, (a, x)
            said.append(f"{x} {Q}")
        assert any("그럴 수" in S.ack_for(persona, [f"{y} {Q}" for y in S.LACK_ACKS["formal" if persona == "Lucas" else "polite"][:1]], lack=True, answer=a) for a in NONE)
        meta: dict = {}
        out = S.fit_receive("그럴 수 있습니다.", last_answer=TOLD_WITH_NO[0], persona_name=persona, coach_said=[], meta=meta)
        assert out and "그럴 수" not in out and meta.get("canbe_swap") == 1      # 모델이 썼어도 바꾼다


# ── 2. '하나만 더' — 쓰지 않은 문안 ───────────────────────────────────────────────────────────────────────────
def test_p295_a_used_opener_is_recognised_by_its_words():
    for key in K.WIDE_ANCHOR_QUESTIONS_S5:
        rows = S.opener_rows(key)
        assert len(rows) >= 2 and len(set(rows)) == len(rows)
        for r in rows:
            assert S.opener_used(r, [r]) and not S.opener_used(r, []), r
            formal = r.replace("있으셨어요?", "있으셨습니까?").replace("어떤 일이었어요?", "어떤 일이었습니까?")
            assert S.opener_used(r, [formal]), r      # 끝맺음이 코치마다 달라도 같은 문안
    assert S.opener_rows(None) == []


def test_p295_weakest_sub_skips_subs_without_a_fresh_opener():
    store = {"no_case_subs": {}, "covered": {}, "weak": {}, "episodes": {"ch": [{"opener_sub": "가", "leader_turns": 1}, {"opener_sub": "나", "leader_turns": 3}]}}
    pick = lambda **kw: B.weakest_sub(store, "ch", ["가", "나"], skip_strong=True, skip_none=True, **kw)      # noqa: E731
    assert pick() == "가" and pick(skip={"가"}) == "나" and pick(skip={"가", "나"}) is None and pick(skip=set()) == "가"


@pytest.mark.parametrize("spent", [True, False])
def test_p295_route_no_final_question_when_every_opener_is_spent(client, seed_data, monkeypatch, spent):
    for k, v in (("FM_LLM_STUB", "1"), ("FM_PREWARM", "0"), ("FM_COACH_V2", "1"), ("FM_COACH_MODEL", "sonnet"), ("FM_SCALE5", "1")):
        monkeypatch.setenv(k, v)
    for k in ("LLM_PROVIDER", "FM_HALF_LEVEL", "FM_REPEAT_OTHER"):
        monkeypatch.delenv(k, raising=False)
    if spent:
        monkeypatch.setattr(S, "opener_used", lambda row, questions: True)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch = "organization_management"
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/edu_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={"email": f"p295-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": {v: k for k, v in COACH_UUID_TO_KEY.items()}["6"], "participant_id": login.json()["participant_id"],
                                                          "template_id": "10000000-0000-0000-0000-000000000008", "force_new": True}, headers=hdr)
    sid = start.json()["session_id"]
    coach_text, queue, meta, seen, said = start.json().get("coach_response_message") or "", list(ONBOARDING), {}, False, []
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
        if seen and "한 번 더 들어온 것 같습니다" not in coach_text:      # 스텁 리더가 같은 답을 두 번 내서 코치가 다시 물은 턴은 뺀다
            said.append(coach_text)

    async def _read():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    store = client.portal.call(_read)
    fin = [e for e in B.episodes(store, ch) if e.get("final_ask")]
    assert {e.get("opener_sub") for e in B.episodes(store, ch)} >= {v["name"] for v in K.COMPETENCY_FRAMEWORK[ch]["indicators"].values()}
    if spent:
        assert not fin      # 남은 문안이 없으면 묻지 않고 영역을 닫는다
    else:
        qs: list[str] = []
        for t in said:      # 한 영역에서 같은 문안이 두 번 나가지 않는다
            for key in K.COMPETENCY_FRAMEWORK[ch]["indicators"]:
                for row in S.opener_rows(key):
                    if S.opener_used(row, [t]):
                        assert row not in qs, t
                        qs.append(row)


def test_p295_regression_tool_catches_a_repeated_opener():
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC
    a, b = S.opener_rows("delegation")[:2]
    formal = a.replace("있으셨어요?", "있으셨습니까?")

    def m(t, instr, text):
        return {"t": t, "role": "model", "chapter": "people_management" if t < 9 else "organization_management", "instr": instr, "content": text, "guard": {"total": 1.0}}
    u = {"role": "user", "chapter": "people_management", "content": "배차를 막내에게 맡겼습니다."}
    rows = [m(1, "EPISODE_OPEN", f"네, 그러셨군요. {a}"), u, m(2, "SWEEP_ANCHOR", f"네, 그러셨군요. {b}"), u]
    assert RC.s5_conditions({"status": "completed", "rows": rows})["same_q_n"] == 0
    c = RC.s5_conditions({"status": "completed", "rows": rows + [m(3, "SWEEP_ANCHOR", f"두루 들려주셨습니다.\n\n끝으로 하나만 더 듣고 싶습니다. {formal}"), u]})
    assert c["same_q_n"] == 1 and c["same_q_list"][0].startswith("t3 ")


# ── 3. 닫는 답 받기 · 짧은 호응의 횟수 ───────────────────────────────────────────────────────────────────────────
def test_p295_crossing_turn_chooses_by_the_answer_and_acks_are_counted():
    assert "방금 답이 리더가 한 일을 담은 긴 답이면 나) 되짚기로 받는다" in S.BRIDGE_SYSTEM and "세 번을 넘기지 않는다" in S.BRIDGE_SYSTEM and "세 번을 넘기지 않는다" in S.RECV_LINES
    said = [f"배차부터 바꾸셨네요. {Q}", f"네, 그러셨군요. {Q}", f"아, 그러셨군요. {Q}"]
    inner, cross = S.ways_block(said), S.ways_block(said, crossing=True)
    assert "닫는 자리다" in cross and "닫는 자리다" not in inner
    assert "[이 영역에서 이미 쓴 짧은 호응] 그러셨군요(2번)\n" in inner and "더 쓰지 않는다" not in inner      # '네,'와 '아,'는 같은 호응으로 센다
    assert "- 그러셨군요: 더 쓰지 않는다. 다른 말로 받는다.\n" in S.ways_block(said + [f"그러셨군요. {Q}"])
    assert "그러셨군요" not in S.ack_for("Lucas", said + [f"그러셨군요. {Q}"], lack=False, answer=TOLD_WITH_NO[0])
    assert S.acks_block([]) == "" and S.acks_block(None) == ""


# ── 4. 두 번째 꼬리 질문 ────────────────────────────────────────────────────────────────────────────────────────
HEARD = "겨울에 새로 온 기사가 말수가 줄어서 무슨 일이 있는지 물어봤습니다."


def test_p295_second_tail_when_the_leader_did_nothing_yet():
    part = {"action": {"status": "partial", "quote": ""}}
    for a in ("그 기사는 봄까지 새벽 노선을 계속 맡았습니다.", "봄까지 같은 노선을 계속 맡았습니다.", "물어보니 힘들다고 했습니다. 잠도 부족하다고 했습니다.", "알겠다고만 했습니다."):
        assert S.tail_again(part, [HEARD, a]), a
    # (2026-12-18 P30-4 2) 하지 못했다 · 따로 한 것은 없다는 답에는 이제 묻지 않는다(종전에는 한 번 더 물었다)
    for a in ("끝내 손을 쓰지 못했습니다.", "따로 한 것은 없습니다.", "제가 새벽 노선을 봄까지 계속 맡았습니다.", "노선을 낮 시간으로 바꿔 줬습니다.", "그 노선은 다른 기사에게 맡긴 일이 있습니다.", "물어보니 힘들다고 했습니다. 일단 하루 쉬라고 했습니다.", "기억이 잘 나지 않습니다.", "그런 적은 없습니다."):
        assert not S.tail_again(part, [HEARD, a]), a
    # 낱말이 한 일로 잡아도 칸 판정이 비워 두었으면 한 번 더 묻고, 칸 판정이 한 일을 잡았으면 묻지 않는다
    did = "노선을 낮 시간으로 바꿔 줬습니다."
    assert S.tail_again({"action": {"status": "empty", "quote": ""}}, [HEARD, did]) and not S.tail_again({"action": {"status": "filled", "quote": did}}, [HEARD, "힘들다고 했습니다."])
    assert "달리 해 본 것이 무엇이었는지를 지난 일로 묻는다" not in S.TAIL_LAST_LINE      # (P30-4 2) 그 경우를 다루던 문장을 뺐다


# ── 5. 깨진 꼴 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_p295_trimmed_question_asks_about_the_past_and_receive_has_no_question():
    for q, want in (("그때 어떤 말부터 전하시고, 기사님들은 무엇이라고 했습니까?", "그때 어떤 말부터 전하셨습니까?"), ("그 노선은 어떻게 나누시고 누구에게 맡기셨습니까?", "그 노선은 어떻게 나누셨습니까?")):
        assert S.trim_second(q, True) == want
        assert S.trim_second(q, False) == want.replace("셨습니까?", "셨어요?")
    assert S.trim_second("지금은 노선을 어떻게 나누시고 누가 확인합니까?", True) == "지금은 노선을 어떻게 나누십니까?"      # 지금을 물은 질문은 그대로 지금
    for x in ("새벽 노선이 벅찼다고 하던가요, 네, 그러셨군요.", "그 말을 들으셨나요, 아, 그랬군요."):
        assert S.broken_end(x), x
    for x in ("그러셨군요. 그때 무엇부터 하셨습니까?", "기사님들은 뭐라고 하던가요?"):
        assert not S.broken_end(x), x
    for rows in (S._EX_FORMAL, S._EX_POLITE):
        assert all(S.trim_second(r[3], rows is S._EX_FORMAL) == r[3] for r in rows)


# ── 6. 하지 않은 일·없었던 것 ────────────────────────────────────────────────────────────────────────────────────
def test_p295_undone_things_are_not_restated():
    for a in ("끝내 손을 쓰지 못했습니다.", "적어 둔 규칙은 없습니다."):
        meta: dict = {}
        out = S.fit_receive("그 노선을 봄까지 그대로 두게 된 거네요.", last_answer=a, persona_name="Lucas", coach_said=[], meta=meta)
        assert S.way_of(f"{out} {Q}") == "다" and "그럴 수" not in out and "봄까지" not in out, (a, out)
    emp = "마음이 무거우셨겠습니다."
    assert S.fit_receive(emp, last_answer="끝내 손을 쓰지 못했습니다.", persona_name="Lucas", coach_said=[], meta={}) in (emp, S.ack_for("Lucas", [], lack=True, answer="끝내 손을 쓰지 못했습니다."))
    assert not S.no_deed_answer("그 기사는 몰랐다고 했습니다.") and not S.no_deed_answer(TOLD_WITH_NO[0])
    assert S.lack_echo("노선마다 정해 둔 기준은 없고, 그날 사정대로 하셨군요.") and not S.lack_echo("노선마다 기준을 정해 두셨군요.")


# ── 도구 — 늦은 답의 고정 받는 말도 받는 말이다 ─────────────────────────────────────────────────────────────────────
def test_p295_late_receive_counts_as_a_receive():
    for x in S.LATE_RECV.values():
        assert S.receive_sents(f"{x} {Q}") == [x] and S.way_of(f"{x} {Q}") == "나"
    assert S.receive_sents(f"이어서 다른 일을 여쭙겠습니다. {Q}") == []
