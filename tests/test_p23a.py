"""(2026-12-03 P23-A) 배포 전 정리(대화 쪽) — 지시문 조각 누설 · 고정 문구 말투 · 같은 답 안내 · 라포의 값 매기는 말 · 영역 요약. LLM 호출 없음."""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# p22h 시뮬(Jessica, 성과지표 관리 마무리 턴)에서 실제로 나간 코치 말
P22H_TURN = ("리더님이 만든 현업 적용률 지표가 인사팀과 정의서를 함께 써서 영업본부와 생산본부 교육에까지 적용되도록 만드셨다고 이해했습니다. "
             "하나만 더 여쭙겠습니다. [하나만 더 확인하겠습니다 안내는 따로 들어가므로 쓰지 않음] 인사팀장께 제안하신 뒤, "
             "영업본부와 생산본부에서 이 지표를 실제로 운영하는 과정에서 리더님이 맡고 계신 일은 무엇입니까?")
BRACKET = "[하나만 더 확인하겠습니다 안내는 따로 들어가므로 쓰지 않음]"


class _LLM:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.outs.pop(0)


# ── A1. 지시문 조각 누설 ────────────────────────────────────────────────────────
def test_p23_instruction_leak_found_by_guard_lint_and_tool():
    from diag_project.services import output_guard as G
    from diag_project.services.leak_lexicon import find_state_report
    assert G.find_instruction_leak(P22H_TURN) == [BRACKET]
    assert BRACKET in G.find_state_leak(P22H_TURN)                 # 가드(routes 의 state_leak) · 코치 턴 확인이 쓰는 함수
    assert BRACKET in find_state_report(P22H_TURN)                 # 린트(transcript_lint)가 쓰는 함수
    out, n, broken = G.strip_instruction_leak(P22H_TURN)
    assert n == 1 and not broken and "[" not in out and out.endswith("리더님이 맡고 계신 일은 무엇입니까?")
    assert "하나만 더 여쭙겠습니다. 인사팀장께 제안하신 뒤," in out          # 조각이 문장과 문장 사이에 있었다 — 남은 문장은 그대로 성립
    # 문장 가운데에 낀 조각은 떼고 나면 깨질 수 있다 · 지시문 문구가 든 문장은 문장째로 뗀다
    assert G.strip_instruction_leak("그 표를 [이해 확인] 어떻게 쓰셨습니까?") == ("그 표를 어떻게 쓰셨습니까?", 1, True)
    assert G.strip_instruction_leak("그 일은 잘 들었습니다. 이해한 것은 스무 어절 이하로 적는다. 그때 무엇을 하셨습니까?")[:2] == ("그 일은 잘 들었습니다. 그때 무엇을 하셨습니까?", 1)
    # 평범한 코치 말·리더 사례를 받는 말은 걸리지 않는다
    for t in ("그때 무엇을 하셨습니까?", "팀원들은 그 표를 쓰지 않았다고 하셨는데, 그때 어떻게 하셨습니까?", "다음 분기 목표를 다시 쓰기로 하셨을 때 무엇부터 하셨어요?",
              "'진단 완료 및 결과 보기'에서 확인하실 수 있습니다."):
        assert G.find_instruction_leak(t) == [], t
    # 상태 누설 문장을 지우는 함수도 조각을 함께 뗀다
    assert "[" not in G.strip_state_leak(P22H_TURN)[0]
    # 회귀 도구 — 누설(가드) 목록에 잡힌다
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC
    rows = [{"t": 0, "role": "model", "chapter": None, "instr": "RAPPORT_BUILDING", "content": "반갑습니다.", "guard": {}},
            {"t": 1, "role": "user", "chapter": None, "instr": None, "content": "네"},
            {"t": 15, "role": "model", "chapter": "performance_management", "instr": "EPISODE_PROBE", "content": P22H_TURN, "guard": {"v2": "wrap", "v2_meta": {"plan": "ops"}}}]
    v = RC.v2_stats({"rows": rows, "ledger": {}, "guard_log": [], "status": "completed", "turns": 1}, {"episodes": []}, "", "Jessica")
    assert v["leak_n"] == 1 and BRACKET in v["leak_list"][0]


def test_p23_broken_summary_is_not_caught_by_broken_sentence_check():
    """같은 턴의 깨진 이해 확인('지표가 … 적용되도록 만드셨다고') — 깨진 문장 검사는 문장의 끝 꼴(조사로 끝남·서술어 없음·조각)만 본다.
    이 문장은 서술어로 끝나고 주어와 서술어의 호응만 어긋나 있어 잡지 못한다(원인 기록용 — 고치지 않았다)."""
    from diag_project.services.output_guard import is_broken_sentence
    assert not is_broken_sentence("리더님이 만든 현업 적용률 지표가 인사팀과 정의서를 함께 써서 영업본부와 생산본부 교육에까지 적용되도록 만드셨다고 이해했습니다.")


CASE = [("model", "최근에 지표를 바꿔 본 일이 있습니까?"), ("user", "만족도 대신 현업 적용률을 팀 지표로 삼았습니다. 지금은 다른 부서 교육에서도 같은 지표를 봅니다."),
        ("model", "다른 부서 교육에서도 같은 지표를 보게 된 데에는, 리더님이 직접 어떤 일을 하셨습니까?"),
        ("user", "제가 인사팀장을 찾아가 제안했고 인사팀 담당자와 정의서를 같이 썼습니다.")]


def test_p23_render_strips_instruction_fragment(monkeypatch):
    from diag_project.services import coach_v2 as V
    monkeypatch.setattr(V, "recv_issues", lambda *a, **k: [])      # (P24-3) 받는 말 검사는 tests/test_p24d.py 에서 따로 본다 — 여기서는 그 밖의 장치만
    monkeypatch.setenv("FM_HALF_LEVEL", "1")
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    summ, q = "현업 적용률을 팀 지표로 삼고 인사팀에 제안하셨다고 이해했습니다.", "넓힌 뒤에 리더님이 맡고 계신 일은 무엇입니까?"
    note = V.WRAP_NOTICES["formal"][0]
    kw = dict(mode="wrap", chapter="performance_management", sub_name="성과지표 관리(KPI)", case=CASE, persona_name="Jessica", coach_said=[], beyond_n=0)
    # 조각이 문장 사이에 있다 — 떼고 그대로 쓴다(다시 쓰지 않는다)
    for fn, extra in ((V.render_s, {}), (V.render, {"result_filled": True})):
        llm, meta = _LLM([f"{summ} {BRACKET} {q}"]), {}
        out = asyncio.run(fn(llm, meta=meta, **extra, **kw))
        want = f"{summ} {q}" if fn is V.render_s else f"{summ} {note} {q}"      # (P24-3) Sonnet 경로는 고정 알림 문구를 끼우지 않는다
        assert out == (want, "llm") and meta["instr_leak"] == 1 and len(llm.calls) == 1, fn.__name__
    # 조각이 문장 가운데에 끼어 있다 — 한 번 다시 쓴다
    llm, meta = _LLM([f"현업 적용률을 [핵심 행동 하나] 팀 지표로 삼으셨다고 이해했습니다. {q}", f"{summ} {q}"]), {}
    out = asyncio.run(V.render_s(llm, meta=meta, **kw))
    assert out == (f"{summ} {q}", "llm_retry") and "instr_leak" in meta["rewrite"] and "괄호" in llm.calls[1]["prompt"]
    # 다시 써도 그러면 앞 문장(받는 말)을 떼고 질문만(P24-3 — 고정 알림 문구는 없다)
    bad = f"현업 적용률을 [핵심 행동 하나] 팀 지표로 삼으셨다고 이해했습니다. {q}"
    llm, meta = _LLM([bad, bad]), {}
    out = asyncio.run(V.render_s(llm, meta=meta, **kw))
    assert out[0] == q and meta.get("recv_drop") == "instr_leak" and "[" not in out[0]
    # 지시문 — 모델이 옮겨 적을 만한 설명 문구를 정리했다
    for sysm in (V.build_system_s("wrap", "Jessica"), V.build_system("wrap", "Jessica")):
        assert "따로 들어가므로" not in sysm and "옮겨 적지 않는다" in sysm
    assert "옮겨 적지 않는다" in V.build_system_s("mid", "Jessica")


# ── A2. 고정 문구의 말투 ────────────────────────────────────────────────────────
def test_p23_fixed_lines_follow_coach_register():
    from diag_project.services import coach_v2 as V
    from diag_project.services import intro_messages as IM
    from diag_project.services.persona_register import register_violations
    coaches = ("Ella", "Jessica", "Olivia", "Daniel", "Michael")

    def walk(o):
        if isinstance(o, str):
            yield o
        elif isinstance(o, dict):
            for v in o.values():
                yield from walk(v)
        elif isinstance(o, (list, tuple)):
            for v in o:
                yield from walk(v)

    recv_ok = set(IM.ALIGN_FIXED_RECEIVE["Jessica"] + IM.ALIGN_FIXED_RECEIVE["Daniel"]
                  + [IM.PERSONA_LINES["Jessica"]["align_receive_quote"], IM.PERSONA_LINES["Daniel"]["align_receive_quote"]])
    bad = []
    for mod in (IM, V):
        for attr in dir(mod):
            val = getattr(mod, attr)
            if attr.startswith("__") or not isinstance(val, dict) or not all(isinstance(k, str) for k in val):
                continue
            if set(val) & set(coaches):
                pairs = [(c, val[c]) for c in coaches if c in val]
            elif set(val) & {"polite", "formal"}:
                pairs = [(c, val[r]) for r, c in (("polite", "Ella"), ("formal", "Jessica")) if r in val]
            else:
                continue
            for c, sub in pairs:
                for txt in walk(sub):
                    # (2026-12-03 P23-3) 영역 정의의 받는 말(고정 3개·인용 폴백)은 합쇼체 코치도 '-군요' 꼴 — 이 자리만 어미 검사에서 뺀다
                    if c in ("Jessica", "Daniel") and txt in recv_ok:
                        continue
                    if register_violations(c, txt, scope="strict"):
                        bad.append((attr, c, txt))
    assert not bad, bad
    # 합쇼체 코치 — 영역 정의의 고정 받는 말은 '-군요'로 맺고(단정 꼴 아님), 라포의 고정 받는 말에는 '-군요'·'-네요'가 없다
    for c in ("Jessica", "Daniel"):
        assert all(V._GUNYO_END_RE.search(txt) and not V.recv_assert(txt) for txt in IM.ALIGN_FIXED_RECEIVE[c]), c
        for txt in [IM.PERSONA_LINES[c]["smalltalk_flat"], IM.SMALLTALK_FLAT3[c]]:
            assert not V._RECV_END_RE.search(txt), (c, txt)
    assert "고마워요" in IM.FINAL_CLOSINGS["Michael"] and "감사합니다" not in IM.FINAL_CLOSINGS["Michael"]


# ── A4. 라포의 값 매기는 말 ─────────────────────────────────────────────────────
def test_p23_rapport_receive_drops_evaluation(monkeypatch):
    from diag_project.services import coach_v2 as V
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    for t in ("간단명료하게 말씀해 주셔서 좋습니다.", "명확하게 정리해 주셨네요.", "솔직하게 답해 주셔서 좋아요.", "좋은 답이네요.", "인상적인 말씀입니다."):
        assert V.receive_eval(t), t
    for t in ("바쁘신 와중에 시간 내주셔서 고마워요.", "바쁜 하루를 보내고 계십니다.", "그런 날도 있죠.", "네, 잘 들었습니다."):
        assert not V.receive_eval(t), t
    hist = [("model", "평소 어떤 일을 맡고 계십니까?"), ("user", "교육팀장. 팀원 4명. 교육 기획이랑 운영")]
    llm = _LLM(["간단명료하게 말씀해 주셔서 좋습니다.", "교육 기획과 운영을 함께 보고 계십니다."])
    out = asyncio.run(V.render_receive_s(llm, kind="rapport", history=hist, persona_name="Jessica", next_q="이번 진단에서 기대하시는 것이 있습니까?"))
    # (P23-3) 받는 말의 단정 꼴('…보고 계십니다.')은 '-군요' 꼴로 나간다
    assert out == ("교육 기획과 운영을 함께 보고 계시는군요.", "llm_retry") and "값을 매겼다" in llm.calls[1]["prompt"]
    llm = _LLM(["간단명료하게 말씀해 주셔서 좋습니다."] * 2)
    assert asyncio.run(V.render_receive_s(llm, kind="rapport", history=hist, persona_name="Jessica")) == (None, "miss:eval")      # 호출자가 종전의 고정 받는 말을 쓴다
    assert "값을 매기지 않는다" in V.S_KIND["rapport"]


# ── A5. 영역 요약 ──────────────────────────────────────────────────────────────
def test_p23_close_summary_rules_and_deictic(monkeypatch):
    import inspect
    from diag_project.services import close_render as CR
    src = inspect.getsource(CR.render_close_summary)
    assert "한 절 안에서 완결되게" in src and "가리키는 말" in src      # '두세 가지만 골라 쓴다' 줄은 P23-3 에서 재료를 세 줄로 줄이며 뺐다
    out = CR.clean_close_summary("리더님께서는 올봄 총무팀과 시설팀에 점검 절차를 제안하셨습니다. 작년 가을에는 그날 바로 연수 시설 세 곳에 연락하셨습니다.", 2)
    assert "그날" not in out and out.endswith("작년 가을에는 연수 시설 세 곳에 연락하셨습니다.")
    assert CR._DEICTIC_RE.sub("", "그때 팀원들을 모으셨습니다.") == "팀원들을 모으셨습니다." and CR._DEICTIC_RE.sub("", "그날의 회의를 여셨습니다.") == "그날의 회의를 여셨습니다."
