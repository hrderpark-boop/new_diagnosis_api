"""(2026-12-04 P24-1) 12/4 운영 Lucas 세션에서 확인된 결함 — 읽을 수 없는 입력 · 질문 문장 입력 · 같은 답은 같은 영역 안에서만 ·
휴식 버튼 입력은 선택으로 표시 · 분석 지시문의 담당 업무 맥락 · 심층 분석 서술의 끝 말투. LLM 호출 없음."""
import asyncio
import inspect
import os
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


class _LLM:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.outs.pop(0)


def _detect(text, **kw):
    from diag_project.services import input_anomaly as IA
    base = dict(user_text=text, prev_user_text="", earlier_user_texts=[], prev_coach_text="그 회의에서는 누가 먼저 말을 꺼냈습니까?",
                prev_instruction="EPISODE_PROBE", event_texts=[], pause_pending=False, awaiting_choice=False, definition_reasked=False)
    base.update(kw)
    return IA.detect(**base)


# ── 가. 한글이 없는 짧은 입력은 수긍이 아니라 읽을 수 없는 입력 ─────────────────────────────────────────────
def test_p24a_unreadable_input_is_its_own_kind():
    from diag_project.services import input_anomaly as IA
    for t in ("c", "sp", "1", "ㅁㄴㅇ", "asdf"):
        assert IA.is_unreadable(t), t
        assert _detect(t).kind == "unreadable", t
    # 동의·거절 낱말, 물음표뿐인 되묻기, 한글이 든 짧은 답, 긴 영문 답은 들지 않는다
    for t in ("ok", "ㅇㅋ", "no", "ㄴㄴ", "?", "네", "넵", "맞아요", "It was fine overall"):
        assert not IA.is_unreadable(t), t
    assert _detect("네").kind == "ack_reask" and _detect("ㅇㅋ").kind == "ack_reask" and _detect("?").kind == "clarify"
    # 동의가 정상인 턴·가벼운 대화에서는 다시 묻지 않는다(종전과 같다)
    assert _detect("c", prev_instruction="RAPPORT_BUILDING") is None and _detect("c", awaiting_choice=True) is None


def test_p24a_unreadable_reask_opens_the_question():
    from diag_project.services import reask_render as RR
    prev = "그 순서는 팀원들과 같이 정하셨습니까, 아니면 먼저 정한 안을 설명하셨습니까?"
    llm = _LLM(["그 순서는 어떻게 정하셨습니까?"])
    q, mode = asyncio.run(RR.render_reask(llm, kind="unreadable", prev_question=prev, leader_texts=["순서를 정했습니다."], persona_name="Lucas"))
    assert q == "그 순서는 어떻게 정하셨습니까?" and mode == "llm"
    task = llm.calls[0]["prompt"]
    assert "읽을 수 없었습니다" in task and "넘겨짚지 않습니다" in task and "앞의 것 하나만" not in task      # 수긍으로 읽던 지시('앞의 것 하나만')가 아니다
    # 다시 고르게 하면 쓰지 않는다 — 호출자가 그 칸의 기본 질문으로 바꾼다
    q2, mode2 = asyncio.run(RR.render_reask(_LLM(["그 순서는 같이 정하셨습니까, 아니면 혼자 정하셨습니까?"]), kind="unreadable", prev_question=prev,
                                            leader_texts=[], persona_name="Lucas"))
    assert q2 is None and mode2 == "miss:alt"
    # 수긍('네')의 다시 묻기는 종전 지시 그대로
    assert "앞의 것 하나만" in RR._KIND_TASK["contentless"]
    from diag_project.services.intro_messages import PERSONA_LINES, persona_line
    for name in PERSONA_LINES:
        assert persona_line(name, "input_unreadable") and persona_line(name, "asked_back")
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert '"unreadable": "unreadable"' in route and '_pline_rq(_pn_rq, "input_unreadable") if _reask_kind == "unreadable"' in route


def test_p24a_pick_question_is_rewritten_once(monkeypatch):
    from diag_project.services import coach_v2 as V
    monkeypatch.setattr(V, "recv_issues", lambda *a, **k: [])      # (P24-3) 받는 말 검사는 tests/test_p24d.py 에서 따로 본다 — 여기서는 그 밖의 장치만
    pick = "그 기준은 팀원들과 같이 세우셨습니까, 아니면 미리 세워 두고 알리셨습니까?"
    assert V.asks_pick(pick) and V.asks_pick("직접 고치셨는지 아니면 맡기셨는지 말씀해 주시겠습니까?")
    # 낱말 둘을 잇는 '또는'은 고르게 하는 질문이 아니다
    assert not V.asks_pick("그때 선임 또는 반장에게는 무엇을 맡기셨습니까?") and not V.asks_pick("그 기준은 어떻게 세우셨습니까?")
    assert "alt" in V.turn_issues_s(pick, {"n_q": 1}, mode="mid", last_answer="기준을 세웠습니다.")
    assert "alt" not in V.turn_issues_s(pick, {"n_q": 1}, mode="wrap", last_answer="기준을 세웠습니다.")      # 마무리 턴의 확인 질문은 그대로
    assert V.question_issue(pick, [], mode="mid") == "alt" and V.question_issue("그 기준은 어떻게 세우셨습니까?", [], mode="mid") is None

    # Sonnet 경로 — 고르는 꼴이 나가면 사유를 넘겨 한 번 다시 쓴다
    llm = _LLM([pick, "그 기준은 어떤 순서로 세우셨습니까?"])
    case = [("model", "최근에 일하는 기준을 새로 세우신 일이 있습니까?"), ("user", "지난 3월에 검수 기준을 제가 새로 세웠습니다. 반장들과 두 번 회의했습니다.")]
    meta: dict = {}
    text, how = asyncio.run(V.render_s(llm, mode="mid", chapter="work_management", sub_name="업무 개선 관리", case=case, persona_name="Lucas", meta=meta))
    assert how == "llm_retry" and "아니면" not in text and meta.get("rewrite") == "alt", (text, how, meta)
    assert V.RETRY_NOTES["alt"] in llm.calls[1]["prompt"]


# ── 나. 리더를 높여 묻는 질문 문장이 입력으로 들어오면 답으로 세지 않는다 ───────────────────────────────────
def test_p24a_question_to_leader_is_not_an_answer():
    from diag_project.services import input_anomaly as IA
    asked = "그 방식을 다른 반에도 써 보는 데 무게를 두셨군요. 옮기는 동안 반장들이 가장 꺼렸던 것은 무엇이었고, 어떻게 풀어 가셨습니까?"
    assert IA.is_question_to_leader(asked) and IA.is_question_to_leader("그 일은 어떻게 마무리하셨나요?")
    an = _detect(asked, prev_instruction="SWEEP_ANCHOR", prev_coach_text="요즘 하던 방식이 답답해서 다른 방법을 써 보신 일이 있습니까?")
    assert an.kind == "asked_back" and an.question == "요즘 하던 방식이 답답해서 다른 방법을 써 보신 일이 있습니까?"
    # 답 속에 따옴표로 옮긴 질문, 서술이 섞인 답, 코치에게 되묻는 말은 들지 않는다
    for t in ("한 분이 “이걸 꼭 지금 바꾸셔야 했습니까?”라고 물었고, 저는 일정표를 보여 드렸습니다.",
              "왜 그렇게 하셨습니까? 하고 물어서 사정을 설명했습니다.",
              "무슨 말씀이십니까?", "질문을 다시 말씀해 주시겠습니까?", "어떤 일을 말씀하시는 겁니까?"):
        assert not IA.is_question_to_leader(t), t
    # 가벼운 대화에서 코치에게 되묻는 말('식사는 하셨습니까?')은 그 구간의 길이 받는다
    assert _detect("점심 식사는 하셨습니까?", prev_instruction="RAPPORT_BUILDING", prev_coach_text="점심은 드셨습니까?") is None
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert "_pl_an(_pn_a, 'asked_back')" in route


# ── 다. 같은 답 판별은 같은 영역 안의 답과만 ────────────────────────────────────────────────────────────────
def test_p24a_same_answer_only_within_area():
    ans = "아직 다른 부서의 공식 방식으로 넓어지지는 않았습니다. 다만 결과를 옆 부서에 알렸고 우리 반의 다른 공정부터 차례로 쓰고 있습니다."
    again = "아직 다른 부서의 공식 방식으로 넓어지지는 않았습니다. 다만 결과와 기준을 옆 부서에 알렸고 우리 반의 다른 공정부터 차례로 쓰고 있습니다."
    assert _detect(again, earlier_user_texts=[ans]).kind == "repeat_any"          # 같은 영역의 앞 답 — 종전과 같다
    assert _detect(again, earlier_user_texts=[]) is None                          # 다른 영역의 답은 호출자가 넘기지 않는다
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert "for m in _user_msgs_a[:-2] if m.chapter == chapter" in route and "earlier_user_texts=_same_area_earlier_a" in route
    assert "prev_user_text=_prev_user_same_area_a" in route and 'if getattr(e, "chapter", None) in (None, chapter)' in route


# ── 라. 휴식 안내의 버튼 입력은 리더의 선택 ─────────────────────────────────────────────────────────────────
def test_p24a_pause_button_is_marked_as_choice():
    from diag_project.services import input_anomaly as IA
    M = SimpleNamespace
    msgs = [M(role="model", content="한 시간쯤 지났습니다. 쉬어가셔도 됩니다.", probe_type_used="SUGGEST_PAUSE", instruction_used="EPISODE_PROBE"),
            M(role="user", content="괜찮아요, 계속 진행할게요.", probe_type_used=None, instruction_used=None),
            M(role="model", content="새로 맡은 반에서 믿음을 쌓으신 일이 있습니까?", probe_type_used=None, instruction_used="EPISODE_OPEN"),
            M(role="user", content="괜찮아요, 계속 진행할게요.", probe_type_used=None, instruction_used=None),      # 휴식 안내 뒤가 아니다 — 리더가 친 말
            M(role="model", content="그만하고 싶으시면 고르십시오.", probe_type_used=None, instruction_used="USER_REQUESTS_PAUSE"),
            M(role="user", content="괜찮아요, 계속 진행할게요.", probe_type_used=None, instruction_used=None)]
    assert IA.annotate_choices(msgs) == [None, "계속 진행하기", None, None, None, "이어서 하기"]
    assert IA.annotate_choices([M(role="user", content="괜찮아요, 계속 진행할게요.", probe_type_used=None, instruction_used=None)]) == [None]
    for rel in ("diag_project/routes/diagnoses.py", "diag_project/routes/admin.py"):
        src = (ROOT / rel).read_text()
        assert '{"kind": "choice", "choice_label": _cl} if _cl else {}' in src, rel


# ── 마. 분석 지시문의 담당 업무 맥락 ────────────────────────────────────────────────────────────────────────
def test_p24a_role_context_is_spelled_out():
    from diag_project.services import report_text as RT
    assert RT.role_context_line("교육팀, 팀장 4명 팀원 교육기획") == "본인은 팀장, 팀원 4명 · 소속·업무: 교육팀, 교육기획"
    assert RT.role_context_line("영업본부 본부장 팀장 4명 팀원 30명") == "본인은 본부장, 팀장 4명, 팀원 30명 · 소속·업무: 영업본부"
    assert RT.role_context_line("품질팀 팀원 6명") == "팀원 6명 · 소속·업무: 품질팀"
    # 문장으로 쓴 답, 직책도 인원도 없는 답은 그대로
    sent = "저는 물류센터에서 출고 파트를 맡고 있고 파트원은 9명입니다"
    assert RT.role_context_line(sent) == sent and RT.role_context_line("인사팀 채용 담당") == "인사팀 채용 담당" and RT.role_context_line(None) == ""
    src = inspect.getsource(__import__("diag_project.llm_service", fromlist=["x"]))
    assert "{_role_line(role_summary)}" in src and "{_role_no_copy}" in src and "f\"  · {role_summary.strip()}" not in src
    assert "옮겨 쓰지 않는다" in RT.ROLE_NO_COPY_LINE


# ── 바. 심층 분석 서술의 끝 말투 ────────────────────────────────────────────────────────────────────────────
def test_p24a_deep_text_ends_formal():
    from diag_project.services import report_text as RT
    src = ("반장은 검수 순서를 먼저 바꿨다. 두 반의 의견을 듣고 기준을 정한다. 이 판단이 강점이다. 확인이 더 필요하다. 남은 근거는 없다. "
           "그는 '결과가 괜찮았다.'라고 했습니다. 부담이 크다. 이 일도 마찬가지다")
    out, n = RT.formal_ending(src)
    assert out == ("반장은 검수 순서를 먼저 바꿨습니다. 두 반의 의견을 듣고 기준을 정합니다. 이 판단이 강점입니다. 확인이 더 필요합니다. 남은 근거는 없습니다. "
                   "그는 '결과가 괜찮았다.'라고 했습니다. 부담이 큽니다. 이 일도 마찬가지다") and n == 6      # 인용 속 문장과 모르는 꼴은 그대로
    assert RT.formal_ending("이미 정중한 문장입니다. 바뀌지 않아야 합니다.") == ("이미 정중한 문장입니다. 바뀌지 않아야 합니다.", 0)
    res = {"comment": "기준을 먼저 세웠다. 팀이 따랐다.", "strength_point": "기준을 세우는 힘이 강점이다.",
           "reasoning_process": {"1_situation": {"description": "출하가 밀렸다.", "evidence": ["출하가 사흘 밀렸다."]}},
           "sub_assessments": {"문제해결": {"evidence": ["원인 공정을 좁혔다."]}}}
    assert RT.formalize_deep_result(res) == 4
    assert res["comment"] == "기준을 먼저 세웠습니다. 팀이 따랐습니다." and res["strength_point"] == "기준을 세우는 힘이 강점입니다."
    assert res["reasoning_process"]["1_situation"]["description"] == "출하가 밀렸습니다."
    # 인용(evidence)은 원문 그대로
    assert res["reasoning_process"]["1_situation"]["evidence"] == ["출하가 사흘 밀렸다."] and res["sub_assessments"]["문제해결"]["evidence"] == ["원인 공정을 좁혔다."]
    src_llm = (ROOT / "diag_project" / "llm_service.py").read_text()
    assert "{_reg_rule}" in src_llm and "_formalize_deep(result)" in src_llm and "'~습니다'" in RT.REGISTER_RULE_LINE


# ── 실제 라우트(스텁) — 사례 안의 읽을 수 없는 입력, 훑기 질문에 들어온 질문 문장 ──────────────────────────
def test_p24a_stub_route_unreadable_and_asked_back(client, seed_data, monkeypatch):
    import uuid
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.delenv("FM_REPEAT_OTHER", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("FM_COACH_MODEL", raising=False)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from diag_project.services import bei_engine as B
    from diag_project.services.input_anomaly import last_question_of
    from diag_project.services.intro_messages import persona_line
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch = "organization_management"
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}["2"]          # Jessica
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/summary_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p24a-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": coach_uuid, "participant_id": login.json()["participant_id"],
                                                          "template_id": "10000000-0000-0000-0000-000000000008", "force_new": True}, headers=hdr)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]
    coach_text, queue, meta = start.json().get("coach_response_message") or "", list(ONBOARDING), {}
    asked_back_in = "그 방식을 다른 반에도 써 보는 데 무게를 두셨군요. 옮기는 동안 반장들이 가장 꺼렸던 것은 무엇이었고, 어떻게 풀어 가셨습니까?"
    did_c = did_back = False
    seen: dict = {}
    log, reached_end = [], False
    for i in range(1, 70):
        instr = meta.get("instruction_used")
        if queue:
            u = queue.pop(0)
        elif instr == "EPISODE_PROBE" and not did_c:
            did_c, u = True, "c"
            seen["c_prev_q"] = last_question_of(coach_text)
        elif instr == "SWEEP_ANCHOR" and not did_back:
            did_back, u = True, asked_back_in
            seen["back_prev_q"] = last_question_of(coach_text)
        else:
            u = asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr="SWEEP_ANCHOR" if seen.get("back_wait") else instr,
                                          target_sub=meta.get("target"), bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei")))
            seen.pop("back_wait", None)
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        coach_text = body.get("coach_response_message") or ""
        meta = body.get("_phase3a_metadata") or {}
        log.append((instr, u[:30], meta.get("instruction_used"), coach_text[:70]))
        if u == "c":
            seen["c_reply"], seen["c_instr"] = coach_text, meta.get("instruction_used")
        if u == asked_back_in:
            seen["back_reply"], seen["back_instr"], seen["back_wait"] = coach_text, meta.get("instruction_used"), True
        if body.get("is_topic_completed") and body.get("has_next_chapter"):
            reached_end = True
            break
    if os.environ.get("P24A_DEBUG"):
        for x in log:
            print(x)
    assert reached_end and did_c and did_back, log
    # 사례 안의 'c' — 입력이 제대로 들어오지 않았다는 안내로 시작하고 질문 하나로 끝난다. 사례는 그대로 이어진다
    assert seen["c_reply"].startswith(persona_line("Jessica", "input_unreadable")) and seen["c_reply"].rstrip().endswith("?"), seen["c_reply"]
    assert seen["c_instr"] in ("EPISODE_PROBE", "SWEEP_FOLLOWUP")
    # 훑기 질문에 들어온 질문 문장 — 답으로 세지 않고 같은 질문을 다시 낸다
    assert seen["back_reply"] == f"{persona_line('Jessica', 'asked_back')} {seen['back_prev_q']}", seen["back_reply"]
    assert seen["back_instr"] == "QUESTION_RETURNED"

    async def _q():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    store = client.portal.call(_q)
    gl = [g for g in (store.get("guard_log") or []) if isinstance(g, dict)]
    assert any(str(g.get("reask") or "").startswith("unreadable:") for g in gl), [g.get("reask") for g in gl if g.get("reask")]
    assert any(g.get("anomaly") == "asked_back" for g in gl), [g.get("anomaly") for g in gl if g.get("anomaly")]
    # 질문 문장이 들어온 훑기 사례는 '사례 없음'으로 닫히지 않았다 — 그 뒤의 답으로 이어졌다
    eps = B.episodes(store, ch)
    assert not any(e.get("kind") == "sweep" and e.get("status") == "no_case" for e in eps), [(e.get("kind"), e.get("status")) for e in eps]
