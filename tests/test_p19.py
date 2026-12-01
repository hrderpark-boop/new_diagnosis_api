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
        assert asyncio.run(render(llm, meta=meta, asked=["beyond"], beyond_n=1, **extra, **wkw)) == (f"{summ} {note} {q}", "llm")
        assert line in llm.calls[0]["system_instruction"] and meta["spread"] == 1 and meta["beyond"] == 1
        # 영역당 횟수를 채웠다 — 줄이 없고 종전 규칙 그대로(이 사례에서 이미 물은 팀 밖 물음은 내지 않는다)
        llm, meta = _LLM([f"{summ} {q}"] * 2), {}
        out = asyncio.run(render(llm, meta=meta, asked=["beyond"], beyond_n=V.BEYOND_MAX, **extra, **wkw))
        assert out == (None, "miss:again") and line not in llm.calls[0]["system_instruction"] and "spread" not in meta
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
