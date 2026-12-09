"""(2026-12-01 P19) 짧은 사례 꼬리 질문 고치기 — FM_COACH_V2=1 경로의 세 가지.
1. 짧은 사례의 꼬리 질문은 리더 본인이 직접 한 말·행동을 묻는다(팀원·상대의 반응을 물으면 한 번 다시 쓴다). 입력에 그 하위역량의 Lv.2·Lv.3 서술.
2. 팀 밖으로 이어졌다는 답을 들었고 누가 넓혔는지가 드러나지 않았으면 마무리 질문은 그 확산에서 리더 본인이 한 일(영역당 팀 밖 횟수 안에서).
3. 짧은 사례를 닫는 전환 턴에는 받는 말 호출을 쓰지 않는다(넘김말만)."""
import asyncio
import inspect
import re


class _LLM:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.outs.pop(0)


CASE = [("model", "분기 실적을 두고 팀원과 따로 이야기하신 적이 있습니까?"),
        ("user", "지난 봄에 신입 한 명과 실적표를 놓고 삼십 분쯤 이야기했습니다. 빠진 항목을 같이 짚었습니다.")]
KW = dict(chapter="performance_management", sub_name="성과평가 및 피드백", case=CASE, persona_name="Lucas")
OWN_Q = "그 자리에서 리더님은 어떤 순서로 이야기를 꺼내셨습니까?"
REACT_Q = "그 자리에서 그 신입 팀원분은 어떻게 받아들이셨습니까?"


def test_p19_short_tail_asks_leader_action(monkeypatch):
    from diag_project.services import coach_v2 as V
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    # 지시문 — 짧은 사례에만 줄이 붙는다. 따옴표로 묶은 완성 문장(예시)은 없다
    for build in (V.build_system_s, V.build_system):
        short = build("mid", "Lucas", single_tail=True, tail_levels=True)
        assert "리더 본인이 직접 한 말이나 행동을 묻는다" in short and "어떻게 받아들였는지는 묻지 않는다" in short
        assert "Lv.2·Lv.3 서술" in short and "특정한 행동을 했는지를 묻지 않고" in short
        assert "Lv.2·Lv.3 서술" not in build("mid", "Lucas", single_tail=True)       # 서술 자료가 없으면 그 줄도 없다(조건부 조립)
        deep = build("mid", "Lucas")
        assert "어떻게 받아들였는지는 묻지 않는다" not in deep and "Lv.2·Lv.3 서술" not in deep
        assert not re.findall(r"[\"“]([^\"”]{6,})[\"”]", short)
    # 입력 — 그 하위역량의 Lv.2·Lv.3 서술 두 줄(Lv.1·Lv.4 는 이 자료에 넣지 않는다)
    blk = V.tail_levels_block("performance_management", "성과평가 및 피드백")
    assert "Lv.2: 객관적 기준에 따라" in blk and "Lv.3: 성과 결과에 대한 분석과 함께" in blk and "Lv.1" not in blk and "Lv.4" not in blk
    assert V.tail_levels_block("performance_management", None) == ""
    # 판별 — 상대의 반응·받아들임을 묻는 꼴만 잡는다
    for q in (REACT_Q, "그 말을 들은 팀원은 어떤 반응을 보였습니까?", "제안을 꺼냈을 때 상대 팀장은 어떻게 받아들였습니까?"):
        assert V.asks_other_reaction(q), q
    for q in (OWN_Q, "꺼리던 팀원들에게 리더님은 어떤 말로 그 방식을 풀어 설명하셨습니까?", "그 자리에서 리더님이 맨 먼저 하신 일은 무엇입니까?"):
        assert not V.asks_other_reaction(q), q
    assert not V.asks_other_reaction("팀원은 그 말을 잘 받아들였습니다.")      # 질문 문장만 본다
    # 다시 쓰기 — Sonnet·Haiku 두 경로, 짧은 사례에서만 한 번
    for render, extra in ((V.render_s, {}), (V.render, {"coach_said": []})):
        llm, meta = _LLM([REACT_Q, OWN_Q]), {}
        assert asyncio.run(render(llm, mode="mid", single_tail=True, meta=meta, **extra, **KW)) == (OWN_Q, "llm_retry")
        assert "reaction" in meta["rewrite"] and "리더 본인이 직접 한 말이나 행동을 묻는다" in llm.calls[1]["prompt"]
        assert "[이 하위역량의 Lv.2·Lv.3 서술" in llm.calls[0]["prompt"] and "Lv.2·Lv.3 서술" in llm.calls[0]["system_instruction"]
        llm, meta = _LLM([REACT_Q, REACT_Q]), {}      # 다시 써도 반응을 물으면 그대로 쓴다(기록 left)
        out = asyncio.run(render(llm, mode="mid", single_tail=True, meta=meta, **extra, **KW))
        assert out[0] == REACT_Q and "reaction" in meta["left"] and len(llm.calls) == 2
        llm, meta = _LLM([REACT_Q]), {}               # 깊은 사례의 중간 턴은 종전대로 — 다시 쓰지 않고, 서술 자료도 붙지 않는다
        out = asyncio.run(render(llm, mode="mid", meta=meta, **extra, **KW))
        assert out[0] == REACT_Q and "reaction" not in str(meta.get("rewrite")) and "[이 하위역량의 Lv.2·Lv.3 서술" not in llm.calls[0]["prompt"]


def test_p19_wrap_asks_leaders_part_in_spread(monkeypatch):
    from diag_project.services import coach_v2 as V
    monkeypatch.setattr(V, "recv_issues", lambda *a, **k: [])      # (P24-3) 받는 말 검사는 tests/test_p24d.py 에서 따로 본다 — 여기서는 그 밖의 장치만
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    line = "그 확산에서 리더 본인이 직접 한 일"
    heard = CASE + [("model", "그 방식은 그 뒤 어떻게 됐습니까?"), ("user", "지금은 다른 부서 두 곳도 같은 표를 씁니다.")]
    note = V.WRAP_NOTICES["formal"][0]
    summ = "실적표를 놓고 빠진 항목을 같이 짚으신 것으로 이해했습니다."
    q = "그 표가 다른 부서로 넓혀질 때 리더님이 직접 하신 일은 무엇입니까?"
    wkw = dict(KW, case=heard, mode="wrap", coach_said=[])
    assert V.spread_own([t for r, t in heard if r == "user"], 0) and not V.spread_own([t for r, t in heard if r == "user"], V.BEYOND_MAX)
    assert not V.spread_own([t for r, t in CASE if r == "user"], 0) and not V.spread_own([t for r, t in heard if r == "user"], None)
    for render, extra in ((V.render_s, {}), (V.render, {"result_filled": True})):
        # 팀 밖 답을 들었고 영역당 횟수가 남았다 — 줄이 들어가고, 이 사례에서 팀 밖을 이미 물었어도 그 물음은 낼 수 있다. 나간 물음은 팀 밖 횟수에 센다
        llm, meta = _LLM([f"{summ} {q}"]), {}
        want = f"{summ} {q}" if render is V.render_s else f"{summ} {note} {q}"      # (P24-3) Sonnet 경로는 고정 알림 문구를 끼우지 않는다
        assert asyncio.run(render(llm, meta=meta, asked=["beyond"], beyond_n=1, **extra, **wkw)) == (want, "llm")
        assert line in llm.calls[0]["system_instruction"] and meta["spread"] == 1 and meta["beyond"] == 1
        # (P22-A1) 리더가 팀 밖에서도 쓰인다고 말한 사례 — 영역당 횟수와 상관없이 그 확산에서 본인이 한 일을 묻는다(횟수 상한은 말하지 않은 사례의 물음에만)
        llm, meta = _LLM([f"{summ} {q}"] * 2), {}
        out = asyncio.run(render(llm, meta=meta, asked=["beyond"], beyond_n=V.BEYOND_MAX, **extra, **wkw))
        assert out == (want, "llm") and line in llm.calls[0]["system_instruction"] and meta["spread"] == 1 and meta["plan"] == "own"
        # 팀 밖 답이 없었다 — 줄이 없다
        llm, meta = _LLM([f"{summ} 그 뒤 그 팀원의 실적은 어떻게 달라졌습니까?"]), {}
        asyncio.run(render(llm, meta=meta, beyond_n=0, **extra, **dict(wkw, case=CASE)))
        assert line not in llm.calls[0]["system_instruction"] and "spread" not in meta
    # 사례 중간 턴에는 그 줄이 없다
    assert line not in V.build_system_s("mid", "Lucas", spread=True) and line in V.build_system_s("wrap", "Lucas", spread=True)


def test_p19_handler_wiring():
    from diag_project.routes import diagnoses as D
    src = inspect.getsource(D._submit_message_phase3a)
    # 3. 짧은 사례(훑는 사례 · 같은 일을 다시 꺼낸 사례)를 닫는 전환 턴 — 받는 말 호출을 하지 않는다
    i = src.index('if _bei.own_mode() and (ep.get("kind") == "sweep" or ep.get("repeat_of") is not None):')
    j = src.index("_echo_c = (status not in")
    assert i < j and "_own_c = False" in src[i:j] and "_own_c and _echo_n_c < TRANS_ECHO_MAX" in src[j:j + 200]
    # 2. Sonnet 갈래에도 이 영역의 팀 밖 마무리 질문 수를 넘긴다
    assert src.count('beyond_n=sum(1 for _e_v2 in _bei.episodes(session.self_assessment_data or {}, chapter) if _e_v2.get("wrap_beyond"))') == 2


def test_p19_closing_and_meta_only_when_addressed_to_coach():
    """(P19 판정 1) 리더의 사례 답 속 낱말로 종료 요청·메타 질문으로 읽지 않는다 — 스위치와 무관. p19l 시뮬에서 걸린 두 문장을 그대로 넣는다."""
    from diag_project.services.avoidance_detector import detect_closing_intent as close, detect_meta_question as meta
    from diag_project.services.instruction_decider import decide_instruction
    hit1 = "주간회의에서 다들 힘든 거 안다, 3주만 버티자고 말했고, 끝나면 제가 저녁을 사겠다고 했습니다. 과정이 다 끝난 날 회식을 했습니다."
    hit2 = ("작년 연말 평가 때 회사에서 준 평가표대로 팀원 네 명을 평가했습니다. 항목마다 근거가 되는 일을 적어 두고 점수를 매겼고, "
            "면담에서 항목별 점수와 근거를 설명했습니다.")
    assert close(hit1) is None and meta(hit2) is False and close(hit2) is None and meta(hit1) is False
    # 지난 일을 서술하는 문장·남의 말을 옮긴 문장 속의 낱말은 세지 않는다
    for t in ("프로젝트가 다 끝난 뒤에 팀원들과 돌아봤습니다.", "다 끝난 뒤에 정리하는 편입니다.", "그 과정을 석 달 만에 마무리 지었습니다.",
              "팀원이 이제 끝내죠라고 해서 회의를 닫았습니다.", "이제 끝났다고 생각했는데 문제가 또 생겼습니다.", "팀원에게 이 정도면 충분하다고 말했습니다.",
              "팀원 덕분에 마감 안에 끝냈습니다.", "팀원들에게 수고하셨다고 말했습니다."):
        assert close(t) is None, t
    for t in ("평가 방식을 바꾸자고 팀에 제안했습니다.", "팀원을 어떻게 평가할지 기준부터 정했습니다.", "근거가 되는 기록을 분기마다 적어 둡니다."):
        assert meta(t) is False, t
    # 코치에게 하는 말은 종전대로 잡는다
    for t in ("네, 그 정도면 성과관리는 충분히 말씀드린 것 같아요.", "이 정도면 될 것 같아요", "다음으로 넘어가죠", "이제 끝내죠", "이제 다 끝난 건가요?",
              "이만 마치겠습니다", "여기서 마무리하죠.", "그 일은 그렇게 끝났습니다. 이 정도면 충분할 것 같아요.", "이제 끝났나요?", "마무리 지을게요"):
        assert close(t) == "explicit", t
    for t in ("감사합니다", "오늘 감사했습니다.", "수고하셨습니다", "네, 잘 들었습니다."):
        assert close(t) == "soft", t
    for t in ("이 평가는 정확한가요?", "AI가 이걸 어떻게 평가하나요?", "이거 믿어도 되나요", "근거가 뭔가요?", "평가 방식이 궁금합니다", "이게 맞나요?",
              "이거 믿을 수 있는지 모르겠네요"):
        assert meta(t) is True, t
    # 결정기 — 사례 답으로는 영역이 끝나지 않고 메타 턴으로 빠지지 않는다. 코치에게 청하면 종전대로 끝난다
    base = {"chapter": "people_management", "session_deflection_count": 0, "session_already_warned": False, "disengagement_streak": 0, "probe_cycles": 0,
            "last_refusal": False, "awaiting_abort_decision": False, "pending_abort": False, "rapport_complete": True, "intro_done": True, "chapter_started": True,
            "competency_aligned": True, "definition_asked": True, "name_extraction_failed": False, "name_reconfirm_asked": False, "rapport_turn_count": 5,
            "turn_count": 8, "chapter_message_count": 6, "contains_avoidance_keywords": False, "events_collected": 2, "events_with_star_70": 1,
            "has_contrary_probe": False, "avoidance_count_in_chapter": 0, "no_yield_ultimatum_given": False, "recent_engaged_streak": 2, "opening_merged": True,
            "last_instruction": "SWEEP_FOLLOWUP", "current_event_id": None, "current_event_star_coverage": None, "duplicate_suspected": False,
            "one_more_asked": False, "bei_state": "sweep"}
    for t in (hit1, hit2):
        assert decide_instruction({**base, "last_user_response": t}) == "EPISODE_PROBE", t
    assert decide_instruction({**base, "last_user_response": "이 정도면 충분할 것 같아요. 다음으로 넘어가죠."}) == "CHAPTER_READY_TO_END"
    assert decide_instruction({**base, "last_user_response": "이 평가는 정확한가요?"}) == "META_QUESTION_FROM_USER"


def test_p19_spread_detection_and_short_tail_spread(monkeypatch):
    """(P19 판정 2·3) 팀 밖 확산 판별은 문장 단위 — 부정 답·'외부 강사'는 세지 않고 '다른 본부'는 잡는다. 누가 넓혔는지 들었으면 다시 묻지 않는다.
    짧은 사례에서 여는 답에 팀 밖에서도 쓰인다는 말만 있으면 하나뿐인 꼬리 질문은 그 확산에서 리더가 한 일."""
    from diag_project.services import coach_v2 as V
    monkeypatch.setattr(V, "recv_issues", lambda *a, **k: [])      # (P24-3) 받는 말 검사는 tests/test_p24d.py 에서 따로 본다 — 여기서는 그 밖의 장치만
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    only_fact = "보고 틀을 한 장으로 줄여 팀이 쓰게 했습니다. 지금은 다른 본부에서도 같은 틀로 보고합니다."
    assert V.spread_state([only_fact]) == "heard"
    assert V.spread_state(["요즘은 다른 부서들도 그 표를 씁니다."]) == "heard"
    assert V.spread_state([only_fact, "제가 재무팀장을 찾아가 전사 보고에도 이 틀을 쓰자고 제안했습니다."]) == "known"
    assert V.spread_state(["사장님이 다른 본부에도 같은 표를 내라고 하셔서 세 곳으로 늘었습니다."]) == "known"
    for t in ("팀 밖으로 이어지지는 않았습니다. 우리 팀 안에서만 합니다.", "외부 강사 과정 두 개를 못 연다는 것을 숫자 그대로 말했습니다.",
              "다른 부서와 일정을 협의했습니다.", "팀 밖으로 이어진 것은 없습니다.", "제가 만들거나 넓힌 것은 없습니다."):
        assert V.spread_state([t]) == "none", t
    assert V.spread_own([only_fact], 0) and not V.spread_own([only_fact, "제가 재무팀장을 찾아가 전사 보고에도 이 틀을 쓰자고 제안했습니다."], 0)
    assert not V.spread_own(["팀 밖으로 이어지지는 않았습니다."], 0) and not V.spread_own([only_fact], V.BEYOND_MAX)
    line = "그 확산에서 리더 본인이 직접 한 일을 묻는다"
    for build in (V.build_system_s, V.build_system):
        on = build("mid", "Lucas", single_tail=True, tail_levels=True, tail_spread=True)
        assert line in on and "다른 것보다 먼저" in on and "Lv.2·Lv.3 서술" not in on and "리더 본인이 직접 한 말이나 행동을 묻는다" in on
        assert line not in build("mid", "Lucas", single_tail=True, tail_levels=True) and line not in build("mid", "Lucas", tail_spread=True)
    q = "그것을 넓히는 데 직접 무엇을 하셨습니까?"
    for render, extra in ((V.render_s, {}), (V.render, {"coach_said": []})):
        case = [("model", "보고하는 방식을 바꾸신 적이 있습니까?"), ("user", only_fact)]
        llm, meta = _LLM([q]), {}
        out = asyncio.run(render(llm, mode="mid", single_tail=True, meta=meta, **extra, **dict(KW, case=case)))
        assert out == (q, "llm") and meta["tail_spread"] == 1 and line in llm.calls[0]["system_instruction"]
        assert "[이 하위역량의 Lv.2·Lv.3 서술" not in llm.calls[0]["prompt"]
        llm, meta = _LLM([OWN_Q]), {}      # 누가 넓혔는지 이미 말한 여는 답 — 확산 줄 없이 종전의 짧은 사례 꼬리 질문
        told = [("model", "보고하는 방식을 바꾸신 적이 있습니까?"), ("user", only_fact + " 제가 재무팀장을 찾아가 전사 보고에도 이 틀을 쓰자고 제안했습니다.")]
        asyncio.run(render(llm, mode="mid", single_tail=True, meta=meta, **extra, **dict(KW, case=told)))
        assert "tail_spread" not in meta and line not in llm.calls[0]["system_instruction"] and "[이 하위역량의 Lv.2·Lv.3 서술" in llm.calls[0]["prompt"]
        llm, meta = _LLM([q]), {}          # 깊은 사례의 중간 턴에는 넣지 않는다
        asyncio.run(render(llm, mode="mid", meta=meta, **extra, **dict(KW, case=case)))
        assert "tail_spread" not in meta and line not in llm.calls[0]["system_instruction"]


def test_p19_analyze_progressed_only_switch(monkeypatch):
    """(P19 판정 4) 시험용 스위치 — 켜면 대화가 없는 영역은 심층 분석·게이트를 부르지 않는다. 기본(꺼짐)은 종전대로 다섯 영역을 모두 분석한다."""
    from diag_project import llm_service as LS
    from diag_project.services.outer_merge import merge_outer_runs
    svc = LS.GeminiService.__new__(LS.GeminiService)
    calls = []

    async def _deep(**kw):
        calls.append(("deep", kw["competency_key"]))
        return svc._build_error_fallback(["x"], reason="t")

    async def _gate(res):
        calls.append(("gate", list(res)[0]))
    monkeypatch.setattr(svc, "_analyze_single_competency", _deep, raising=False)
    monkeypatch.setattr(svc, "_run_level_gate", _gate, raising=False)
    unit = lambda rel: asyncio.run(svc._analyze_unit("work_management", rel, "전체 로그", set(), 0, None))  # noqa: E731
    monkeypatch.delenv("FM_ANALYZE_PROGRESSED_ONLY", raising=False)
    unit(LS.NO_CHAPTER_TRANSCRIPT)
    assert calls == [("deep", "work_management"), ("gate", "work_management")]      # 기본 — 대화가 없어도 분석한다(운영 동작)
    calls.clear()
    monkeypatch.setenv("FM_ANALYZE_PROGRESSED_ONLY", "1")
    res = unit(LS.NO_CHAPTER_TRANSCRIPT)
    assert calls == [] and "_error_fallback" not in res and res["measured_count"] == 0 and len(res["sub_ledger"]) == 5
    assert all(r["measured"] is False for r in res["sub_ledger"].values())
    merged = merge_outer_runs([{"work_management": res}, {"work_management": dict(res)}], 2)      # 교차검증 병합을 그대로 지난다
    assert "work_management" in merged and not merged["work_management"].get("_error_fallback")
    unit("리더: 지난달에 일정을 다시 짰습니다.")
    assert calls == [("deep", "work_management"), ("gate", "work_management")]      # 대화가 있는 영역은 스위치를 켜도 분석한다


def test_p19_sim_leader_no_case_sub_keeps_no_case():
    """(P19 판정 5) 시뮬 리더 — '사례 없음'으로 둔 하위역량에서는 재질문이 와도 다른 하위역량의 사례를 꺼내지 않는다."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import sim_leader as S
    prof = S._load_profile(str(Path(__file__).resolve().parents[1] / "tools/sim_profiles/low_team_lead.json"))
    L = S.Leader(prof, stub=True, provider="claude")
    ch = "performance_management"
    a1 = asyncio.run(L.answer("지표를 직접 정하신 적이 있습니까?", chapter=ch, instr="EPISODE_OPEN", target_sub="성과지표 관리(KPI)", bei_state="episode"))
    a2 = asyncio.run(L.answer("작은 일이라도 떠오르는 것이 있습니까?", chapter=ch, instr="NO_CASE_REFRAME", target_sub=None, bei_state="episode"))
    assert a1 in S.Leader._NO_CASE_REPLIES and a2 in S.Leader._NO_CASE_REPLIES and not L.used
    a3 = asyncio.run(L.answer("평가 결과를 두고 이야기하신 적이 있습니까?", chapter=ch, instr="EPISODE_OPEN", target_sub="성과평가 및 피드백", bei_state="episode"))
    assert a3 == next(e["opening"] for e in prof["episodes"] if e["subs"] == ["성과평가 및 피드백"]) and L.used == {"L3"}
    assert "과정이 다 끝난 날 회식을 했습니다." in json_dump(prof)      # 종료로 오인되던 문장은 프로필에 그대로 둔다(수정 1 확인용)


def json_dump(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)
