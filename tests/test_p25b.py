"""(2026-12-09 P25 B) 멈춤과 휴식 안내 — 휴식 제안 턴의 코치 말 · '계속' 뒤 다시 나가는 질문의 잇는 말.

12/9 실세션(일관리 중간): 휴식 제안 턴의 코치 말이 빈 문자열로 나가 화면에는 빈 말풍선과 선택 막대만 보였고, '계속 진행하기' 뒤에는 여는 질문이
앞말 없이 나갔다. 스텁 라우트(FM_LLM_STUB=1)로 본다 — LLM 은 부르지 않는다.
"""
import asyncio
import inspect
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from diag_project.services import intro_messages as I

TEMPLATE_ID = "10000000-0000-0000-0000-000000000008"
CH = "organization_management"
CONTINUE = "괜찮아요, 계속 진행할게요."      # 프론트의 '계속 진행하기' 버튼이 보내는 문구


def test_p25b_resume_lead_lines():
    from diag_project.services import coach_v2 as V
    from diag_project.services.persona_register import register_violations
    for name in ("Ella", "Jessica", "Olivia", "Daniel", "Michael", "Lucas"):
        now, back = I.resume_lead(name), I.resume_lead(name, after_break=True)
        assert now == I.persona_line(name, "continue_ack") and back == I.RESUME_BACK_LINE[I.line_register(name)]
        for s in (now, back):
            assert len(V.split_sentences(s)) == 1 and not V.is_question(s) and not V.self_sense(s, recv=True), s      # 한 문장 · 질문 아님
            assert not register_violations(V.formal_alias(name), s), (name, s)
    assert I.resume_lead("Lucas", after_break=True) == "다시 오셨으니 하던 이야기를 이어 가겠습니다."
    assert I.resume_lead("Ella", after_break=True) == "다시 오셨으니 하던 이야기를 이어 갈게요."


def test_p25b_route_wiring():
    from diag_project.routes import diagnoses as D
    src = inspect.getsource(D._submit_message_phase3a)
    assert "if needs_user_decision and _backend_pause_suggested:\n" in src                       # 받는 말이 비어도 휴식 안내는 나간다
    assert "if needs_user_decision and _backend_pause_suggested and clean_reply:" not in src
    assert 'after_break=(getattr(_prev_model_rl, "instruction_used", None) == "USER_REQUESTS_PAUSE")' in src
    assert src.index('_tm["resume_lead"] = 1') > src.index("clean_reply = _s1_text")              # 1차 샘플 방식이 쓴 턴을 놓은 뒤에 붙인다


@pytest.mark.parametrize("coach_key", ["6", "1"])
def test_p25b_pause_suggestion_turn_has_text_and_resume_has_lead(client: TestClient, seed_data, monkeypatch, coach_key, capsys):
    """사례가 닫히는 첫 턴에 휴식 제안이 나가게 하고(시간 판정만 바꾼다) — 코치 말이 비지 않고, 보류가 저장되고, '계속' 뒤의 턴이 잇는 말로 시작한다."""
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import ChatMessage, DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from diag_project.services import event_tracker as ET
    from sqlalchemy import select
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    fired = {"n": 0}

    def _ssp(*, elapsed_min, minutes_since_last_suggest, instruction_used, case_closed):
        if case_closed and instruction_used in ET.PAUSE_SUGGEST_INSTRUCTIONS and minutes_since_last_suggest is None and fired["n"] == 0:
            return True
        return False
    monkeypatch.setattr(ET, "should_suggest_pause", _ssp)
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}[coach_key]
    name = {"6": "Lucas", "1": "Ella"}[coach_key]
    leader = Leader(_load_profile(str(Path(__file__).resolve().parents[1] / "tools/sim_profiles/edu_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p25b-{coach_key}-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": coach_uuid, "participant_id": login.json()["participant_id"],
                                                         "template_id": TEMPLATE_ID, "force_new": True}, headers=hdr)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]
    coach_text, queue, meta = start.json().get("coach_response_message") or "", list(ONBOARDING), {}
    pause_body, after = None, None
    for i in range(1, 60):
        if pause_body is not None:
            u = CONTINUE
        else:
            u = queue.pop(0) if queue else asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=meta.get("instruction_used"),
                                                                     target_sub=meta.get("target"), bei_state=meta.get("bei_state"),
                                                                     probe=meta.get("probe_type_used"), bei=meta.get("bei")))
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        assert body.get("llm_error") is not True, body
        coach_text = body.get("coach_response_message") or ""
        meta = body.get("_phase3a_metadata") or {}
        if pause_body is not None:
            after = body
            break
        if body.get("needs_user_decision"):
            fired["n"] = 1
            pause_body = body
    assert pause_body is not None and after is not None, "휴식 제안 턴에 닿지 못함"
    # 휴식 제안 턴 — 코치 말이 비지 않는다(종전: 빈 문자열)
    text = pause_body.get("coach_response_message") or ""
    assert text.strip() and I.persona_line(name, "pause_body") in text and "?" not in text, text

    async def _q():
        async with async_session() as db:
            sess = await db.get(DiagnosisSession, uuid.UUID(sid))
            rows = (await db.execute(select(ChatMessage).where(ChatMessage.session_id == uuid.UUID(sid)).order_by(ChatMessage.created_at.asc()))).scalars().all()
            return dict(sess.self_assessment_data or {}), [(m.role, m.instruction_used, m.probe_type_used, m.content) for m in rows]
    store, rows = client.portal.call(_q)
    coach = [r for r in rows if r[0] == "model"]
    assert all((c[3] or "").strip() for c in coach), [c[1] for c in coach if not (c[3] or "").strip()]      # 빈 코치 말이 저장되지 않는다
    sp = [c for c in coach if c[2] == "SUGGEST_PAUSE"]
    assert len(sp) == 1 and sp[0][3] == text
    # '계속' 뒤 — 잇는 말 한 문장으로 시작하고 질문으로 끝난다. 보류는 그 턴이 썼다
    t2 = after.get("coach_response_message") or ""
    lead = I.resume_lead(name)
    assert t2.startswith(lead + " ") and len(t2) > len(lead) + 10 and not after.get("needs_user_decision"), t2
    assert t2.count(lead) == 1 and "pending_instruction" not in store
    assert not t2[len(lead):].lstrip().startswith("네,"), t2                                      # 짧은 넘김말과 겹치지 않는다
    if name == "Lucas":
        assert t2.rstrip().endswith("?"), t2
    with capsys.disabled():
        print(f"\n[P25 B · 코치 {name}] 휴식 제안 턴: {text!r}\n  '계속' 뒤: {t2!r}")
