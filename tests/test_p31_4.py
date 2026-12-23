"""(2026-12-23 P31-4 B) '하나만 더'의 대상 — 5점 척도(FM_SCALE5=1) 경로.

  · 그 영역의 마지막 사례로 방금 물은 하위역량은 고르지 않는다(p313o 자기관리: 중심성을 묻고 닫은 바로 다음에 중심성을 다시 물었다). 남는 대상이 없으면 묻지 않는다.
  · 지난 일을 묻는 꼴이 아닌 문안('…할 때 어떻게 행동하셨나요')은 '하나만 더'에 쓰지 않는다.
보기 문장은 실세션·지시문의 예와 겹치지 않게 지었다(CLAUDE.md). LLM 호출 없음. 실행: pytest tests/test_p31_4.py
"""
import asyncio
import uuid
from pathlib import Path

from diag_project.data.competencies import COMPETENCY_FRAMEWORK
from diag_project.services import bei_engine as B
from diag_project.services import coach_s5 as S

ROOT = Path(__file__).resolve().parents[1]


def _row(sub, turns=2, strong=True, answers=("진열대 순서를 제가 바꿨습니다.",), **kw):
    return {"sub": sub, "turns": turns, "deep": False, "said_none": False, "spent": False, "strong": strong, "answers": list(answers), **kw}


def test_p314_the_sub_just_asked_last_is_not_picked():
    assert S.final_rank(_row("가")) == 3 and S.final_rank(_row("가", last=True)) is None
    assert S.final_rank(_row("가", strong=False)) == 2 and S.final_rank(_row("가", strong=False, last=True)) is None      # 약한 근거여도 방금 물은 것은 다시 묻지 않는다
    got, rec = S.final_target([_row("가"), _row("나", last=True)])
    assert got == "가" and rec == [["가", 3], ["나", None]]
    assert S.final_target([_row("가", turns=5), _row("나", last=True)])[0] is None      # 남는 대상이 없으면 묻지 않는다
    assert S.final_rank({k: v for k, v in _row("가").items()}) == 3      # 표시가 없는 재료는 종전 그대로


def test_p314_only_past_event_rows_are_used_for_the_final_ask():
    rows = [(v["name"], r) for fw in COMPETENCY_FRAMEWORK.values() for k, v in fw["indicators"].items() for r in S.opener_rows(k)]
    bad = [(n, r) for n, r in rows if not S.final_row_ok(r)]
    assert [n for n, _ in bad] == ["중심성"] and bad[0][1].endswith("어떻게 행동하셨나요?"), bad
    for q in ("마감이 겹칠 때 어떻게 하십니까?", "손님이 몰릴 때는 어떻게 행동하세요?"):
        assert not S.final_row_ok(q), q
    for q in ("진열 순서를 두고 직원과 따로 이야기하신 일, 최근에 있으셨어요?", "새 방법을 시도하신 적이 최근에 있었다면 어떤 일이었나요?", "그 뒤에는 어떻게 하고 계세요?"):
        assert S.final_row_ok(q), q
    assert not S.final_row_ok("") and not S.final_row_ok(None)


def test_p314_route_marks_the_last_case_and_skips_the_how_row(client, seed_data, monkeypatch):
    for k, v in (("FM_LLM_STUB", "1"), ("FM_PREWARM", "0"), ("FM_COACH_V2", "1"), ("FM_COACH_MODEL", "sonnet"), ("FM_SCALE5", "1")):
        monkeypatch.setenv(k, v)
    for k in ("LLM_PROVIDER", "FM_HALF_LEVEL", "FM_REPEAT_OTHER"):
        monkeypatch.delenv(k, raising=False)
    seen_rows: list = []
    real = S.final_target

    def _target(rows):
        seen_rows.append([dict(r) for r in rows])
        return real(rows)
    monkeypatch.setattr(S, "final_target", _target)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch = "organization_management"
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/edu_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={"email": f"p314-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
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
        coach_text, meta = r.json().get("coach_response_message") or "", r.json().get("_phase3a_metadata") or {}
        seen = seen or meta.get("chapter") == ch
        if seen_rows or (seen and meta.get("chapter") != ch):
            break

    async def _read():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    eps = B.episodes(client.portal.call(_read), ch)
    assert seen_rows, "영역을 닫는 턴에서 대상을 고르지 않았다"
    last_sub = [e for e in eps if not e.get("final_ask")][-1]["opener_sub"]
    marked = [r["sub"] for r in seen_rows[0] if r.get("last")]
    assert marked == [last_sub], (marked, last_sub)
    fin = [e for e in eps if e.get("final_ask")]
    assert all(e.get("opener_sub") != last_sub for e in fin), (fin, last_sub)      # 방금 물은 하위역량으로 '하나만 더'를 열지 않는다
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert "_c5_f.final_row_ok(r)" in src and "_final_row(x, _spent_f, _last_f)" in src
