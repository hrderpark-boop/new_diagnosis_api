"""(2026-12-01 P17) 모든 하위역량이 자기 질문을 받게 하기 — 새 방식(FM_COACH_V2=1)에서만.

12/1 운영 Lucas 성과관리: 사례 셋만 묻고 영역이 닫혀 문제해결·실행력은 여는 질문도 받지 못했다. 예산이 아니라
'사례 매핑에서 strong 근거를 받은 하위역량을 물은 것으로 기록'하는 규칙 때문이었다.
자기 질문 원장(anchored_subs — 여는 질문·훑는 질문을 실제로 낸 하위역량) 기준으로 영역 종료·다음 사례·훑는 대상·예약을 정한다.
분석이 읽는 asked_subs·covered 는 그대로다. 스위치를 끄면 종전 규칙 그대로다.
"""
import asyncio
import inspect
import re
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_ID = "10000000-0000-0000-0000-000000000008"


def _subs(chapter):
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    return [v["name"] for v in COMPETENCY_FRAMEWORK[chapter]["indicators"].values()]


def _walk(chapter, *, strong_all=True, deep_turns=None):
    """상태 기계 함수만으로 한 영역을 따라간다(LLM 없음). 사례를 닫을 때마다 매핑이 앞의 하위역량 셋에 strong 을 줬다고 가정한다."""
    from diag_project.services import bei_engine as B
    subs = _subs(chapter)
    store, cases, kind = {}, [], "episode"
    for _ in range(30):
        sub = B.pick_opener(store, chapter, subs) if kind == "episode" else B.sweep_target(store, chapter, subs)
        store, ep = B.new_episode(store, chapter, sub, None, kind=kind)
        n = 0
        while True:
            store, ep = B.record_leader_turn(store, chapter, ep)
            n += 1
            if kind == "episode":
                if B.episode_done_reason(ep, store, chapter, subs) or (deep_turns and n >= deep_turns):
                    break
            elif (n == 1 and not B.sweep_followup_allowed(store, chapter, subs, ep)) or (n == 2 and not B.short_wrap_ok(store, chapter, subs, ep)) or n >= 3:
                break
        labels = [{"sub": s, "strength": "strong", "quote": "x" * 9} for s in subs[:3]] if strong_all else []
        store = B.close_episode(store, chapter, ep, "done" if kind == "episode" else "sweep_done", labels, subs)
        cases.append((kind, sub, n))
        nxt = B.plan_after_episode(store, chapter, subs)
        if nxt == B.STATE_CLOSE:
            break
        kind = "episode" if nxt == B.STATE_EPISODE else "sweep"
    return store, cases


def test_p17_own_question_ledger_rules(monkeypatch):
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    from diag_project.services import bei_engine as B
    chapters = [k for k in COMPETENCY_FRAMEWORK if k != "supplementary"]
    # 1. 스위치 — 새 방식에서만. 끄면 종전 규칙(strong 매핑이 '물은 것'이 된다 · 사람관리 예산 24 · 세 번째 사례 · 훑는 사례 올리기)
    monkeypatch.delenv("FM_COACH_V2", raising=False)
    assert B.own_mode() is False and B.chapter_budget("people_management") == 24 and B.episode_max("performance_management") == 3
    store, ep = B.new_episode({}, "performance_management", "목표설정 및 공유", None)
    store = B.close_episode(store, "performance_management", ep, "done", [{"sub": "실행력", "strength": "strong", "quote": "x" * 9}], _subs("performance_management"))
    assert "실행력" not in B.unasked(store, "performance_management", _subs("performance_management"))      # 종전: strong 매핑만으로 물은 것이 된다
    monkeypatch.setenv("FM_COACH_V2", "1")
    assert B.own_mode() is True and B.chapter_budget("people_management") == 27 and B.chapter_budget("performance_management") == 18
    assert B.episode_max("performance_management") == 2 and B.RESERVE_PER_UNASKED == 2 and B.SHORT_CASE_MAX_TURNS == 3
    # 2. 자기 질문 원장 — strong 매핑은 적지 않는다. 분석이 읽는 asked_subs·covered 는 종전대로 적힌다
    assert B.own_asked(store, "performance_management") == ["목표설정 및 공유"]
    assert "실행력" in B.unasked(store, "performance_management", _subs("performance_management"))
    assert "실행력" in store["asked_subs"]["performance_management"] and "실행력" in store["covered"]["performance_management"]
    assert B.plan_after_episode(store, "performance_management", _subs("performance_management")) != B.STATE_CLOSE
    # 3. 다섯 영역 — 매핑이 strong 을 넓게 줘도 모든 하위역량이 자기 질문을 받은 뒤에만 닫힌다. 앞 두 사례는 상한(6턴)까지, 그 뒤는 짧게(2~3턴). 예산 안
    want = {"organization_management": (16, [6, 6, 2, 2]), "performance_management": (18, [6, 6, 2, 2, 2]),
            "people_management": (27, [6, 6, 3, 2, 2, 2, 2, 2, 2]), "work_management": (18, [6, 6, 2, 2, 2]), "self_management": (16, [6, 6, 3])}
    for ch in chapters:
        store, cases = _walk(ch)
        subs = _subs(ch)
        assert set(B.own_asked(store, ch)) == set(subs) and B.unasked(store, ch, subs) == [], ch
        assert [k for k, _s, _n in cases] == ["episode", "episode"] + ["sweep"] * (len(subs) - 2), ch
        assert [s for _k, s, _n in cases] == subs, ch                                               # 정의 순서대로 하나씩
        assert [n for _k, _s, n in cases] == want[ch][1] and B.bei_turns(store, ch) <= want[ch][0] == B.chapter_budget(ch), (ch, cases)
    # 4. 깊은 사례가 일찍 끝나면 남은 턴은 짧은 사례의 마무리 답(세 번째 답)으로 간다 — '남은 예산 − 예약'이 1 이상일 때만
    store, cases = _walk("performance_management", deep_turns=4)
    assert [n for _k, _s, n in cases] == [4, 4, 3, 3, 3] and B.bei_turns(store, "performance_management") == 17
    # 5. 예약 — 자기 질문을 아직 받지 않은 하위역량 하나당 2턴. 진행 중인 사례는 '남은 예산 − 예약'이 0이 되면 닫힌다
    subs = _subs("performance_management")
    store, ep = B.new_episode({}, "performance_management", subs[0], None)
    assert B.reserve_turns(store, "performance_management", subs) == 8
    for _ in range(6):
        store, ep = B.record_leader_turn(store, "performance_management", ep)
    assert B.episode_done_reason(ep, store, "performance_management", subs) == "turns"
    store = B.close_episode(store, "performance_management", ep, "turns", [], subs)
    store, ep2 = B.new_episode(store, "performance_management", subs[1], None)
    store["bei_turns"]["performance_management"] = 12                                                # 남은 6 = 미질문 3 × 2
    assert B.episode_done_reason({**ep2, "leader_turns": 3}, store, "performance_management", subs) == "reserve"
    # 6. 짧은 사례 — 일반 사례로 올리지 않는다. 꼬리 질문은 다른 하위역량의 예약을 건드리지 않을 때, 마무리 질문은 여유가 1 이상일 때만
    sw = {"kind": "sweep", "leader_turns": 1, "slots": B.empty_slots()}
    assert B.sweep_promote_decision(store, "performance_management", subs, sw, incident=True) is None
    store2 = {"bei_turns": {"performance_management": 15}, "anchored_subs": {"performance_management": subs[:4]}}      # 남은 3, 미질문 1(예약 2)
    assert B.sweep_followup_allowed(store2, "performance_management", subs, sw) is True
    assert B.short_wrap_ok(store2, "performance_management", subs, {**sw, "leader_turns": 2}) is True
    store2["bei_turns"]["performance_management"] = 16                                               # 남은 2 = 예약 2 → 여유 0
    assert B.short_wrap_ok(store2, "performance_management", subs, {**sw, "leader_turns": 2}) is False
    assert B.short_wrap_ok(store2, "performance_management", subs, {**sw, "leader_turns": 2, "wrap_asked": 1}) is False
    monkeypatch.delenv("FM_COACH_V2", raising=False)
    assert B.short_wrap_ok(store2, "performance_management", subs, {**sw, "leader_turns": 2}) is False and B.own_mode() is False


def test_p17_single_tail_line_and_handler_wiring(monkeypatch):
    from diag_project.routes import diagnoses as D
    from diag_project.services import coach_v2 as V

    class _LLM:
        def __init__(self, outs):
            self.outs, self.calls = list(outs), []

        async def _generate_with_retry(self, **kw):
            self.calls.append(kw)
            return self.outs.pop(0)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    # 지시문 — 짧은 사례의 꼬리 질문은 한 번뿐이라는 사실만 알린다(예시 문장 없음). 그 밖의 턴에는 넣지 않는다
    line = "꼬리 질문을 이번 한 번만 할 수 있다"
    for build in (V.build_system_s, V.build_system):
        assert line in build("mid", "Lucas", single_tail=True) and line not in build("mid", "Lucas") and line not in build("wrap", "Lucas", single_tail=True)
        assert not re.findall(r"[\"“]([^\"”]{6,})[\"”]", build("mid", "Lucas", single_tail=True))
    case = [("model", "최근에 창고 일정을 다시 짜신 적이 있습니까?"), ("user", "지난달 출고가 밀려서 야간조에 물량을 넘기기로 정했습니다.")]
    good = "그때 반장에게는 무엇을 맡기셨습니까?"
    kw = dict(mode="mid", chapter="work_management", sub_name="자원 및 시간관리", case=case, persona_name="Lucas")
    llm = _LLM([good])
    assert asyncio.run(V.render_s(llm, single_tail=True, **kw)) == (good, "llm") and line in llm.calls[0]["system_instruction"]
    llm = _LLM([good])
    assert asyncio.run(V.render(llm, coach_said=[], single_tail=True, **kw)) == (good, "llm") and line in llm.calls[0]["system_instruction"]
    llm = _LLM([good])
    assert asyncio.run(V.render_s(llm, **kw))[1] == "llm" and line not in llm.calls[0]["system_instruction"]
    # 턴 핸들러 — 짧은 사례의 흐름(여는 답 → 꼬리 질문 → 여유가 있으면 마무리 질문 → 닫음)과 한 번뿐이라는 표시
    src = inspect.getsource(D._submit_message_phase3a)
    assert "elif _bei.own_mode():" in src and '_tm["bei"] = "short_tail"' in src and "_bei.short_wrap_ok(_store, chapter, _all_subs_b, _ep)" in src
    assert '_single_v2 = mode_v2 == "mid" and _bei.own_mode() and ep_v2.get("kind") == "sweep"' in src and src.count("single_tail=_single_v2") == 2
    assert '"short_wrap": _tm.get("short_wrap")' in src
    # 회귀 도구 — 자기 질문을 받은 하위역량 수 / 전체, 다섯 영역 실행
    reg = (ROOT / "tools/regression_check.py").read_text(encoding="utf-8")
    assert '"own_missing_n"' in reg and 'ap.add_argument("--all-chapters"' in reg


@pytest.mark.parametrize("chapter_n", [1])
def test_p17_stub_route_every_sub_gets_own_question(client: TestClient, seed_data, monkeypatch, chapter_n):
    """실제 라우트(스텁)로 조직관리 한 영역 — 새 방식에서는 네 하위역량이 모두 자기 질문을 받은 뒤에 닫힌다. 깊은 사례 둘, 나머지는 올리지 않은 짧은 사례."""
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("FM_COACH_MODEL", raising=False)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from diag_project.services import bei_engine as B
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch = "organization_management"
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}["6"]
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/edu_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p17-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": coach_uuid, "participant_id": login.json()["participant_id"],
                                                          "template_id": TEMPLATE_ID, "force_new": True}, headers=hdr)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]
    coach_text, queue, meta, reached_end = start.json().get("coach_response_message") or "", list(ONBOARDING), {}, False
    for i in range(1, 50):
        u = queue.pop(0) if queue else asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=meta.get("instruction_used"),
                                                                 target_sub=meta.get("target"), bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei")))
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        coach_text = body.get("coach_response_message") or ""
        assert body.get("llm_error") is not True and coach_text.strip(), f"턴 {i}"
        meta = body.get("_phase3a_metadata") or {}
        if body.get("is_topic_completed") and body.get("has_next_chapter"):
            reached_end = True
            break
    assert reached_end, meta

    async def _q():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    store = client.portal.call(_q)
    subs = _subs(ch)
    assert B.chapter_state(store, ch) == "close" and set(B.own_asked(store, ch)) == set(subs)
    assert 1 <= B.bei_turns(store, ch) <= B.chapter_budget(ch) == 16
    eps = B.episodes(store, ch)
    assert sum(1 for e in eps if e.get("kind") == "episode" and int(e.get("leader_turns") or 0) >= 3) <= 2
    short = [e for e in eps if e.get("kind") == "sweep"]
    assert short and all(not e.get("promote") and int(e.get("leader_turns") or 0) <= B.SHORT_CASE_MAX_TURNS for e in short), short
    assert {e.get("opener_sub") for e in eps} == set(subs)                                              # 하위역량마다 자기 사례(질문)가 하나씩 열렸다
