"""(2026-12-18 P30-5) '하나만 더'의 앞 절 — 5점 척도(FM_SCALE5=1) 경로.

  1. 이미 사례를 들은 하위역량을 '하나만 더'로 물을 때는 문안 앞에 다른 때의 일을 청하는 절을 붙인다(말머리 규칙 P30-1 10 의 예외).
     사례를 듣지 못한 하위역량에는 붙이지 않는다. 리더가 그 일뿐이라고 하면 없다는 답으로 보고 그대로 마무리한다.
LLM 호출 없음. 실행: pytest tests/test_p30_5.py
"""
import asyncio
import json
import uuid

import pytest

from diag_project.services import bei_engine as B
from diag_project.services import coach_s1 as C1
from diag_project.services import coach_s5 as S
from tests.test_p28_1 import ROOT, _FakeLLM
from tests.test_p30_1 import _on


# ── 1. 붙일 것인가 · 어느 절인가 ────────────────────────────────────────────────────────────────────────────────
def test_p305_lead_only_for_a_sub_whose_case_was_heard():
    assert S.final_lead_kind(None, "권한위임", "권한위임") is None and S.final_lead_kind(0, "권한위임", "권한위임") is None      # 고르지 않음 · 사례를 듣지 못함
    for rank in (1, 2, 3):
        assert S.final_lead_kind(rank, "권한위임", "권한위임") == "recent" and S.final_lead_kind(rank, "의사소통", "권한위임") == "earlier"
    assert S.final_lead_kind(2, None, "권한위임") == "earlier" and S.final_lead_kind(2, "권한위임", None) is None


def test_p305_lead_text_asks_for_another_time_and_is_not_a_rotating_opener_lead():
    assert C1.final_lead("recent") == "방금 들려주신 일 말고 다른 때에," and C1.final_lead("earlier") == "앞에서 들려주신 일 말고 다른 때에,"
    assert C1.final_lead(None) == "" and C1.final_lead("") == "" and C1.final_lead("other") == ""
    assert not set(C1.FINAL_LEADS.values()) & set(C1.Q_LEADS)      # 여는 질문의 앞 절(돌려 쓰는 네 가지)과 따로 둔다
    q = "창고 열쇠를 직원에게 넘겨 보신 적, 근래에 있으셨습니까?"
    assert C1.with_lead(C1.final_lead("recent"), q) == f"방금 들려주신 일 말고 다른 때에, {q}" and C1.with_lead(C1.final_lead(None), q) == q
    from tools.sim_leader import Leader
    assert all(Leader._LEAD_RE.search(x) for x in C1.FINAL_LEADS.values())      # 시뮬 리더가 다른 일을 청한 말로 알아본다


def test_p305_final_turn_carries_the_lead_before_the_given_opener(monkeypatch):
    _on(monkeypatch)
    q = "창고 열쇠를 직원에게 넘겨 보신 적, 근래에 있으셨습니까?"
    fixed = C1.with_lead(C1.final_lead("recent"), q)
    llm, meta = _FakeLLM([json.dumps({"direction": "리더님은 발주 장부를 직접 고치고 새벽 입고를 대신 받으셨습니다."}, ensure_ascii=False)]), {}
    convo = [("model", "질문입니까?"), ("user", "장부를 다시 썼습니다."), ("model", "질문입니까?"), ("user", "새벽 입고는 제가 받았고 장부도 제가 고쳤습니다.")]
    text, how = asyncio.run(C1.render_final_ask(llm, chapter="people_management", sub_name="권한위임", convo=convo, fallback_q="다른 문안입니까?", asked_qs=[], sub_names=["권한위임"],
                                                persona_name="Lucas", meta=meta, n_heard=2, fixed_q=fixed))
    assert text.endswith(f"{meta['notice']} 방금 들려주신 일 말고 다른 때에, {q}") and meta["question"] == "anchor" and how == "llm"


# ── 2. '그 일뿐'이라는 답 ───────────────────────────────────────────────────────────────────────────────────────
def test_p305_only_that_short_answer_ends_the_area():
    for a in ("그 일뿐입니다.", "그 일 말고는 딱히 없습니다. 그 일이 전부입니다.", "방금 말씀드린 일이 전부입니다.", "그것 말고는 떠오르는 게 없네요."):
        assert S.final_only(a), a
    # 그 일 말고 다른 일을 들려준 답 · 새 일을 말한 답은 아니다
    assert not S.final_only("그 일 말고는 작년 가을에 새로 온 직원에게 발주를 통째로 넘겨 본 적이 한 번 더 있습니다. 두 달 동안 주마다 장부를 같이 봤습니다.")
    assert not S.final_only("지난달에 창고 정리를 새로 온 직원에게 맡겼습니다.") and not S.final_only("") and not S.final_only(None)


# ── 3. 경로 — 표시 · 나간 문안 · 답 ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("rank,on", [(2, True), (0, True), (2, False)])
def test_p305_route_lead_only_when_a_case_was_heard(client, seed_data, monkeypatch, rank, on):
    for k, v in (("FM_LLM_STUB", "1"), ("FM_PREWARM", "0"), ("FM_COACH_V2", "1"), ("FM_COACH_MODEL", "sonnet")):
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("FM_SCALE5", "1") if on else monkeypatch.delenv("FM_SCALE5", raising=False)
    for k in ("LLM_PROVIDER", "FM_HALF_LEVEL", "FM_REPEAT_OTHER"):
        monkeypatch.delenv(k, raising=False)
    picked: dict = {}

    def _target(rows):      # 쓰지 않은 문안이 남은 첫 하위역량을 정해 둔 순위로 고른다(순위만 바꿔 두 갈래를 본다)
        sub = next((r["sub"] for r in rows if not r.get("spent")), None)
        picked["sub"] = sub
        return sub, ([[sub, rank]] if sub else [])
    monkeypatch.setattr(S, "final_target", _target)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch = "organization_management"
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/edu_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={"email": f"p305-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": {v: k for k, v in COACH_UUID_TO_KEY.items()}["6"], "participant_id": login.json()["participant_id"],
                                                          "template_id": "10000000-0000-0000-0000-000000000008", "force_new": True}, headers=hdr)
    sid = start.json()["session_id"]
    coach_text, queue, meta, seen, final_text, after = start.json().get("coach_response_message") or "", list(ONBOARDING), {}, False, None, None
    for i in range(1, 50):
        if final_text is not None:
            u = "그 일뿐입니다."      # '하나만 더'의 답
        else:
            u = queue.pop(0) if queue else asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=meta.get("instruction_used"), target_sub=meta.get("target"),
                                                                     bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei")))
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        coach_text, meta = body.get("coach_response_message") or "", body.get("_phase3a_metadata") or {}
        if final_text is not None:
            after = coach_text
            break
        seen = seen or meta.get("chapter") == ch
        if seen and meta.get("chapter") != ch:
            break

        async def _read():
            async with async_session() as db:
                return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
        if seen and any(e.get("final_ask") for e in B.episodes(client.portal.call(_read), ch)):
            final_text = coach_text

    async def _read2():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    store = client.portal.call(_read2)
    fin = [e for e in B.episodes(store, ch) if e.get("final_ask")]
    leads = tuple(C1.FINAL_LEADS.values()) + tuple(C1.FINAL_LEADS_SHORT.values())      # (P31-1 B-5) 문안에 '최근에 · 근래에'가 있으면 짧은 절
    if not on:      # 스위치가 꺼져 있으면 표시도 절도 없다(종전의 고르는 길 — final_target 을 타지 않는다)
        assert not picked and all(not e.get("final_lead") for e in fin) and not any(x in (final_text or "") for x in leads)
        return
    assert fin and final_text and after is not None and fin[0].get("opener_sub") == picked["sub"]
    if rank:
        assert fin[0].get("final_lead") in C1.FINAL_LEADS and any(C1.final_lead(fin[0]["final_lead"], q) in final_text for q in (None, "최근에"))
        if C1._WHEN_IN_Q_RE.search(final_text):      # 문안이 때를 말하면 '다른 때에'를 겹쳐 말하지 않는다
            assert "다른 때에" not in final_text
        assert fin[0].get("status") == "no_case" and "?" not in after.split("\n\n")[0]      # 그 일뿐 — 더 묻지 않고 영역을 닫는다
    else:
        assert not fin[0].get("final_lead") and not any(x in final_text for x in leads)
        assert fin[0].get("status") not in ("open", "no_case")      # 앞 절이 없는 '하나만 더' — 같은 답이어도 종전대로 답 하나로 닫는다(없다는 답으로 치지 않는다)
