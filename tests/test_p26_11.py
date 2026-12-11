"""(2026-12-11 P26-11) ③ 대화 단계 1단계 재수정 — 5점 척도(FM_SCALE5=1) · Sonnet 경로.

안쪽 표지가 리더에게 나가지 않게(차례가 있는 턴은 구조화된 출력 + 마지막 거름), '그 뒤' 질문의 꼴(갈래 돌리기 · 뼈대 영역당 두 번 · 대상을 좁히지 않기 ·
그 뜻인지 확인), 다 들었으면 닫기(드러난 것 원장), 받는 말(주어·1인칭·얹은 사실 · 깨진 꼴 · 받는 말만 다시 쓰기), 질문 길이, 마지막 절의 예·아니오,
넘김말의 '결' 틀. 스위치가 꺼져 있으면 종전과 같다(지시문 해시는 tests/test_p26_9.py · 넘어가는 턴은 tests/test_p26_10.py 가 본다). LLM 호출 없음.
실행: pytest tests/test_p26_11.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402

CASE = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난 분기에 팀 회의 방식을 바꿨습니다.")]
TWO = CASE + [("model", "그때 무엇을 하셨습니까?"), ("user", "차례표를 새로 짜서 회의 전날 돌렸습니다.")]
THREE = TWO + [("model", "그 차례표는 요즘은 어떻게 쓰고 계십니까?"), ("user", "분기마다 팀원들이 돌아가며 차례표를 고쳐 옵니다.")]
SUB = "목표설정 및 공유"


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


def _off(monkeypatch):
    monkeypatch.delenv("FM_SCALE5", raising=False)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


class _FakeLLM:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0)


def _render(llm, **kw):
    meta = {}
    kw.setdefault("chapter", "performance_management")
    kw.setdefault("sub_name", SUB)
    kw.setdefault("persona_name", "Jessica")
    out = asyncio.run(V.render_s(llm, meta=meta, **kw))
    return out[0], out[1], meta


def _j(shown, aim, receive, question):
    return json.dumps({"shown": shown, "aim": aim, "receive": receive, "question": question}, ensure_ascii=False)


# ── 꺼짐 = 종전과 같다 ───────────────────────────────────────────────────────────────────────────────────
def test_p2611_off_keeps_the_old_path(monkeypatch):
    _off(monkeypatch)
    ep = {"v2_asked": ["team"], "v2_shown": ["a_origin"]}
    assert V.asked_of(ep) == ["team"] and V.area_then_qs({"episodes": {"x": [{"then_q": "질문?"}]}}, "x") == []
    V.note_asked(ep, "받는 말입니다. 그 방식은 어떻게 나왔습니까?", {"aim": "a_origin", "shown": ["a_team"]})
    assert ep == {"v2_asked": ["team"], "v2_shown": ["a_origin"]}
    # 받는 말이 걸려도 통째로 한 번 다시 쓴다(받는 말만 다시 쓰는 호출은 5점 척도에서만) · JSON 꼴로 읽지 않는다 · 예·아니오도 그대로
    first = "지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌리셨군요. 그때 무엇을 먼저 하셨습니까?"
    llm = _FakeLLM([first, "방식을 바꾸셨군요. 그때 무엇을 먼저 하셨습니까?"])
    text, how, meta = _render(llm, mode="mid", case=[("model", "질문?"), ("user", "지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌렸습니다.")])
    assert how == "llm_retry" and meta["rewrite"] == "recv_copy" and "rewrite_recv" not in meta and len(llm.calls) == 2
    assert llm.calls[0]["system_instruction"] == llm.calls[1]["system_instruction"] and llm.calls[1]["max_tokens"] == V.MAX_TOKENS
    assert V.RETRY_NOTES["recv_copy"] in llm.calls[1]["prompt"]
    sy = V.build_system_s("mid", "Jessica", plan="none", hard=False, sub_name=SUB)
    assert V.RECV_PLAIN_LINES in sy and V.S5_Q_SHORT_LINE not in sy and V.S5_RECV_SUBJECT_LINE not in sy and "JSON" not in sy
    # 넘어가는 턴 — 종전 줄 그대로('결' 낱말이 든 줄, 틀 이름)
    u = C1._bridge_user(CASE, "다음 질문입니까?", [], [], None)
    assert C1._BRIDGE_WHY_OLD in u and C1._BRIDGE_Q_OLD in u and C1._BRIDGE_WHY_S5 not in u


# ── 1. 안쪽 표지 ─────────────────────────────────────────────────────────────────────────────────────────
def test_p2611_marker_shapes_never_reach_the_leader():
    q = "그 차례표는 어떻게 나오게 됐습니까?"
    shapes = [f"{q}\n[겨냥 번호] 1", f"{q} [겨냥 번호 1]", f"{q}\n[겨냥 번호: 3]", f"[1] {q}", f"{q} [1]", f"{q} 1", f"{q}\n1", f"{q} (2)", f"{q}\n[겨냥 2]",
              f"{q} ［3］", f"【겨냥】 {q}"]
    for t in shapes:
        assert V.mark_leak(t), t
        assert V.strip_marks(t) == q and not V.mark_leak(V.strip_marks(t)), t
    # '겨냥'·'번호'는 낱말만 있어도 걸린다 — 리더가 이 일에서 쓴 낱말일 때만 둔다
    assert V.mark_leak("그 번호표는 누가 만들었습니까?") and not V.mark_leak("그 번호표는 누가 만들었습니까?", ["번호표를 돌렸습니다."])
    assert V.mark_leak("무엇을 겨냥하셨습니까?")
    for t in ("그 표는 3분기에 어떻게 쓰셨습니까?", "팀원 2명과 무엇을 하셨습니까?", "분기마다 받고 계시군요. 그 차례표는 어떻게 나오게 됐습니까?"):
        assert not V.mark_leak(t), t


def test_p2611_ladder_turn_reads_the_aim_from_a_separate_field(monkeypatch):
    _on(monkeypatch)
    items = V.s5_items(SUB, "none", {"then"})
    assert [k for k, _ in items] == ["a_origin", "a_again", "a_team"]
    sy = V.build_system_s("mid", "Jessica", plan="none", hard=False, sub_name=SUB, can_close=True, s5_ctx={"stage": "ladder", "items": items})
    assert sy.endswith(V.S5_LADDER_OUT_HEAD + V.S5_LADDER_OUT_ELSE["close"]) and "겨냥" not in sy and "[닫음]" not in sy
    wrap = V.build_system_s("wrap", "Jessica", plan="none", hard=False, sub_name=SUB, s5_ctx={"stage": "ladder", "items": items})
    assert wrap.endswith(V.S5_LADDER_OUT_ELSE["close"]) and "[닫음]" not in wrap
    no_close = V.build_system_s("mid", "Jessica", plan="none", hard=False, sub_name=SUB, can_close=False, s5_ctx={"stage": "ladder", "items": items})
    assert no_close.endswith(V.S5_LADDER_OUT_ELSE["act"])
    # 차례가 없는 턴(모두 물었다 · 실행력)은 글 출력 그대로
    done = V.build_system_s("mid", "Jessica", plan="none", hard=False, sub_name=SUB, can_close=True, s5_ctx={"stage": "ladder", "items": []})
    assert "JSON" not in done and V.S5_ALL_ASKED_LINE in done and V.S_CLOSE_LINE in done
    # 읽기
    assert V.parse_ladder('```json\n' + _j([1], 2, "받는 말.", "질문?") + '\n```', 3) == {"shown": [1], "aim": 2, "receive": "받는 말.", "question": "질문?"}
    assert V.parse_ladder(_j([1, 9, "2"], 7, "", "질문?"), 3) == {"shown": [1, 2], "aim": None, "receive": "", "question": "질문?"}
    assert V.parse_ladder("받는 말. 질문?", 3) is None and V.parse_ladder('{"a": 1}', 3) is None and V.parse_ladder(None, 3) is None
    # 고른 것·드러난 것은 기록과 원장에만 — 리더에게는 받는 말과 질문만
    llm = _FakeLLM([_j([1], 2, "분기마다 고쳐 오게 하고 계시군요.", "그 차례표를 그 회의 말고는 어디에서 또 쓰셨습니까?")])
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then"], can_close=True)
    assert how == "llm" and text == "분기마다 고쳐 오게 하고 계시군요. 그 차례표를 그 회의 말고는 어디에서 또 쓰셨습니까?"
    assert meta["aim"] == "a_again" and meta["shown"] == ["a_origin"] and meta["aim_of"] == 3 and "ladder_plain" not in meta and not V.mark_leak(text)
    ep = {"v2_asked": ["then"]}
    V.note_asked(ep, text, meta)
    assert ep["v2_asked"] == ["a_again", "then"] and ep["v2_shown"] == ["a_origin"]
    assert V.asked_of(ep) == ["a_again", "then", "a_origin"]
    assert [k for k, _ in V.s5_items(SUB, "none", V.asked_of(ep))] == ["a_team"]      # 다음 턴의 차례 — 물은 것도, 이미 드러난 것도 빠진다
    # JSON 이 아닌 글로 돌아와도 표지는 나가지 않는다(옛 꼴 포함)
    for raw in ("분기마다 받고 계시군요. 그 차례표는 어떻게 나오게 됐습니까?\n[겨냥 번호] 1", "분기마다 받고 계시군요. 그 차례표는 어떻게 나오게 됐습니까? 1",
                "분기마다 받고 계시군요. 그 차례표는 어떻게 나오게 됐습니까? [1]"):
        llm = _FakeLLM([raw, raw, raw])
        text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then"])
        assert text == "분기마다 받고 계시군요. 그 차례표는 어떻게 나오게 됐습니까?" and meta["ladder_plain"] == 1 and not V.mark_leak(text), raw
    # 값 안에 표지가 섞여 와도 마지막 거름에서 뗀다
    llm = _FakeLLM([_j([], 1, "분기마다 받고 계시군요.", "그 차례표는 어떻게 나오게 됐습니까? 1")] * 3)
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then"])
    assert text.endswith("나오게 됐습니까?") and meta["mark_strip"] == 1 and "mark" in meta["rewrite"]


# ── 3. 다 들었으면 닫는다 ─────────────────────────────────────────────────────────────────────────────────
def test_p2611_ladder_closes_when_everything_is_shown(monkeypatch):
    _on(monkeypatch)
    llm = _FakeLLM([_j([1, 2, 3], 0, "", "")])
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then"], can_close=True)
    assert text is None and how == "close" and meta["close_reason"] == "shown:a_origin,a_again,a_team" and meta["aim"] == "close" and len(llm.calls) == 1
    ep = {"v2_asked": ["then"]}
    V.note_shown(ep, meta)
    assert ep["v2_shown"] == ["a_again", "a_origin", "a_team"] and V.s5_items(SUB, "none", V.asked_of(ep)) == []
    # 마무리 턴도 같다
    llm = _FakeLLM([_j([1, 2, 3], 0, "", "")])
    assert _render(llm, mode="wrap", case=THREE, asked=["then"])[1] == "close"
    # 닫는 길이 열리지 않은 턴(꼬리 답이 모자라거나 행동이 아직 드러나지 않았다) — 닫지 않고 한 번 더 쓰게 한다
    llm = _FakeLLM([_j([1, 2, 3], 0, "", ""), _j([1, 2, 3], 0, "분기마다 고쳐 오게 하고 계시군요.", "차례표를 바꾸기로 한 까닭은 무엇이었습니까?")])
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then"], can_close=False)
    assert how == "llm_retry" and meta["aim"] == "act" and text.endswith("무엇이었습니까?")
    # 남은 것이 '어떻게 나오게 됐는지' 하나뿐이어도 답을 깔지 않는다 — 누가·누구와를 코치가 먼저 넣지 않는다
    for t in (V._S5_ITEM["a_origin"], V._S5_GA):
        assert "어떻게 나오게 됐는지" in t and "코치가 먼저 넣지 않는다" in t and "(누가 어떻게 정했는지)" not in t


# ── 2. '그 뒤' 질문의 꼴 ──────────────────────────────────────────────────────────────────────────────────
def test_p2611_then_question_angles_rotate_and_checks(monkeypatch):
    _on(monkeypatch)
    names = [V.S5_THEN_ANGLES[V.then_angle(n)[0]][0] for n in range(6)]
    assert names == ["요즘", "그다음", "올해", "그 사람", "이번 분기", "요즘"]
    for n in range(5):
        a, b = V.then_angle(n)
        sy = V.build_system_s("mid", "Jessica", plan="none", hard=False, sub_name=SUB, s5_ctx={"stage": "then", "then_n": n})
        assert f"- 이번 질문의 갈래: {V.S5_THEN_ANGLES[a][1]} 이 일에 맞지 않을 때만: {V.S5_THEN_ANGLES[b][1]}\n" in sy
        assert V._S5_THEN_SLOT not in sy and V.S5_THEN_FRAME_FULL_LINE not in sy and "JSON" not in sy
    full = V.build_system_s("wrap", "Jessica", plan="none", hard=False, sub_name=SUB, s5_ctx={"stage": "then", "then_n": 2, "frame_full": True})
    assert V.S5_THEN_FRAME_FULL_LINE in full and V._S5_THEN_SLOT not in full
    # 그 뒤를 묻는 뜻인지 — p2610 에서 벗어난 턴의 꼴(그 일 안의 행동·기준을 물음)은 걸리고, 때·장면을 바꾼 질문은 통과
    inside = ["그렇게 고친 일정으로 연 과정은 어떻게 마무리되었습니까?", "그때 일정을 고치는 과정에서 리더님이 직접 하신 일은 무엇이었습니까?",
              "그 일을 넘길 때 어디까지 정하게 할지는 어떻게 정하셨습니까?"]
    after = ["그 차례표는 요즘은 누가 어떻게 고치고 있습니까?", "그다음에 일정이 또 겹쳤을 때는 어떻게 하셨습니까?", "그 차례표는 올해 어디에 쓰이고 있습니까?",
             "그 팀원은 요즘 그 일을 어떻게 하고 있습니까?", "이번 분기에는 그 회의를 어떻게 하셨습니까?", "그 약속은 그 뒤로 지금은 어떻게 이어지고 있습니까?"]
    assert all(V.then_miss(q) for q in inside) and not any(V.then_miss(q) for q in after) and not V.then_miss("")
    # 뼈대 — '그 뒤로 지금은 … 어떻게 …고 있습니까'
    assert [V.then_frame(q) for q in after] == [False, False, False, False, False, True]
    assert V.then_frame("지금은 그 회의를 어떻게 하고 계십니까?") and V.then_frame("그 방식은 그 뒤로 지금 어디에서 쓰이고 있습니까?")
    assert [V.then_kind(q) for q in after] == ["요즘", "그다음", "올해", "요즘", "이번 분기", "지금 틀"]
    # 대상을 좁히지 않는다 — 리더가 이 일에서 말하지 않은 '다른 ○○'
    said = ["두 팀원을 따로 만났습니다."]
    assert V.then_narrow("그 뒤로 다른 팀원과의 면담에서는 그 방식을 어떻게 쓰고 계십니까?", said)
    assert V.then_narrow("요즘 그 팀원이나 다른 팀원에게는 어떻게 하십니까?", said) and not V.then_narrow("그 두 팀원은 요즘 어떻게 지냅니까?", said)
    assert not V.then_narrow("요즘 다른 팀원에게는 어떻게 하십니까?", said + ["다른 팀원에게도 같은 말을 했습니다."])


def test_p2611_render_s_then_turn(monkeypatch):
    _on(monkeypatch)
    # 그 일 안의 행동을 물었다 → 다시 쓴다 · 그래도 그러면 한 번 더(세 번째)
    llm = _FakeLLM(["차례표를 전날 돌리셨군요. 그 차례표의 순서는 무엇을 보고 정하셨습니까?", "차례표를 전날 돌리셨군요. 그 차례표의 순서는 어떻게 정하셨습니까?",
                    "차례표를 전날 돌리셨군요. 그 차례표는 올해 회의에서 어떻게 쓰이고 있습니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO, then_qs=["앞의 질문 하나?", "앞의 질문 둘?"])
    assert how == "llm_retry" and len(llm.calls) == 3 and meta["rewrite"] == "then_miss" and meta["rewrite2"] == "then_miss" and "left" not in meta
    assert meta["stage"] == "then" and meta["then_angle"] == "올해" and meta["then_kind"] == "올해" and V.S5_NOTES["then_miss"] in llm.calls[1]["prompt"]
    assert V.S5_THEN_ANGLES[2][1] in llm.calls[0]["system_instruction"]
    # '지금' 뼈대는 영역당 두 번까지 — 세 번째는 지시문에 알리고, 쓰면 다시 쓴다
    area = ["그 표는 그 뒤로 지금은 어떻게 쓰고 계십니까?", "그 약속은 지금 어떻게 지켜지고 있습니까?"]
    llm = _FakeLLM(["차례표를 전날 돌리셨군요. 그 차례표는 그 뒤로 지금은 어떻게 돌리고 계십니까?", "차례표를 전날 돌리셨군요. 그 차례표는 요즘 누가 돌립니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO, then_area=area)
    assert how == "llm_retry" and meta["rewrite"] == "then_frame" and meta["frame_full"] == 1 and V.S5_THEN_FRAME_FULL_LINE in llm.calls[0]["system_instruction"]
    llm = _FakeLLM(["차례표를 전날 돌리셨군요. 그 차례표는 그 뒤로 지금은 어떻게 돌리고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO, then_area=area[:1])
    assert how == "llm" and "frame_full" not in meta and meta["then_kind"] == "지금 틀"
    # 대상을 좁혔다 → 다시 쓴다
    llm = _FakeLLM(["차례표를 전날 돌리셨군요. 요즘 다른 회의에서는 그 차례표를 어떻게 쓰십니까?", "차례표를 전날 돌리셨군요. 그 차례표는 요즘 어떻게 쓰십니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO)
    assert how == "llm_retry" and meta["rewrite"] == "then_narrow" and "다른 회의" not in text
    assert V.area_then_qs({"episodes": {"a": [{"then_q": "가?"}, {"idx": 2}], "b": [{"then_q": "나?"}]}}, "a") == ["가?"]


# ── 4·8. 받는 말 ──────────────────────────────────────────────────────────────────────────────────────────
def test_p2611_receive_rules():
    # 리더 본인의 어려움인가 — 남들 사이의 갈등만 말한 답은 아니다
    assert V.hardship_said("다른 두 팀원이 부딪혔을 때도 같은 방식으로 했습니다.") and not V.hardship_own("다른 두 팀원이 부딪혔을 때도 같은 방식으로 했습니다.")
    assert not V.hardship_own("팀원들끼리 갈등이 있어서 따로 만났습니다.") and V.hardship_own("팀원들이 반대해서 설득했습니다.")
    assert V.hardship_own("두 사람이 맞서는 바람에 제가 중간에서 많이 힘들었습니다.") and V.hardship_own("일정이 밀려 압박이 컸습니다.")
    # 리더의 1인칭을 옮긴 받는 말 · 리더가 말하지 않은 사동
    assert V.recv_first("제가 나누어 맡기던 방식을 없애셨다는 말씀이시네요.") and V.recv_first("저희 팀에서 먼저 하셨군요.") and not V.recv_first("직접 나누어 맡기셨군요.")
    assert V.recv_caus("스스로 방향을 찾게 하셨군요.", "팀원이 스스로 방향을 찾았습니다.") and V.recv_caus("대장에 적도록 하셨군요.", "대장에 적습니다.")
    assert not V.recv_caus("초안을 써 오게 하셨군요.", "팀원들에게 초안을 써 오게 했습니다.") and not V.recv_caus("직접 정하셨군요.", "제가 정했습니다.")
    # 깨진 꼴 — 과거·추측 어미 뒤에 '-시-'
    for t in ("세 건을 한데 묶으셨시네요.", "먼저 만나셨시군요.", "그렇게 하셨시는 것이지요.", "직접 했시니 아시겠습니다.", "분기마다 받고 계시는 거네요."):
        assert V.broken_end(t), t
    for t in ("세 건을 한데 묶으셨네요.", "먼저 만나셨군요.", "직접 정하셨습니다.", "그때 계셨습니까?", "있으시면 말씀해 주십시오.", "다시 시작하셨군요."):
        assert not V.broken_end(t), t
    # 5점 척도의 받는 말 지시 — 길이·낱말 수를 검사 기준보다 좁게, 주어 줄
    for lines in (V.S5_RECV_PLAIN_LINES, V.S5_RECV_HARD_LINES, V.S5_RECV_AGAIN_LINES):
        assert V.S5_RECV_SUBJECT_LINE in lines and "(리더의 낱말은 둘까지)" in lines and "많아야 셋" not in lines
    assert "여덟 어절 이하" in V.S5_RECV_PLAIN_LINES and "열다섯 어절 이하" in V.S5_RECV_HARD_LINES
    # 어려움을 말하지 않은 답의 다시 쓰기 메모 — 어려움에 반응하라고 하지 않는다
    assert "무게" not in V.turn_note("recv_copy", "", [], hard=False) and "어려움에만 반응" not in V.turn_note("recv_eval", "", [], hard=False)
    assert V.turn_note("recv_copy", "", [], hard=True) == V.RETRY_NOTES["recv_copy"] and V.turn_note("then_miss", "", []) == V.S5_NOTES["then_miss"]


def test_p2611_only_the_receive_is_rewritten(monkeypatch):
    _on(monkeypatch)
    case = [("model", "질문?"), ("user", "지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌렸습니다.")]
    q = "그때 차례표에 무엇을 먼저 넣으셨습니까?"
    # 받는 말만 걸렸다 — 질문은 처음 것 그대로, 받는 말 한 문장만 다시 쓴다(두 번째 호출은 받는 말 전용 지시문 · 짧은 출력)
    llm = _FakeLLM([f"지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌리셨군요. {q}", "차례표로 바꾸셨군요."])
    text, how, meta = _render(llm, mode="mid", case=case)
    assert text == f"차례표로 바꾸셨군요. {q}" and how == "llm_retry" and meta["rewrite"] == "recv_copy" and meta["rewrite_recv"] == 1 and len(llm.calls) == 2
    assert V.S5_RECV_ONLY_HEAD in llm.calls[1]["system_instruction"] and "JSON" not in llm.calls[1]["system_instruction"] and llm.calls[1]["max_tokens"] == 120
    assert f"질문은 이 문장으로 정해졌다: {q}" in llm.calls[1]["prompt"] and V.S5_PLAIN_NOTES["recv_copy"] in llm.calls[1]["prompt"]
    assert "left" not in meta and "s5_recv_drop" not in meta and llm.calls[1]["call_type"] == "coach_v2_mid"
    # 모델이 질문까지 다시 써 와도 받는 말만 취한다
    llm = _FakeLLM([f"지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌리셨군요. {q}", "차례표로 바꾸셨군요. 그 차례표는 누가 짰습니까?"])
    assert _render(llm, mode="mid", case=case)[0] == f"차례표로 바꾸셨군요. {q}"
    # 다시 쓴 받는 말이 리더의 1인칭을 옮겼다 → 받는 말 없이 질문만
    llm = _FakeLLM([f"제가 바꾼 방식이라는 말씀이시네요. {q}", "제가 바꾸셨다는 말씀이군요."])
    text, how, meta = _render(llm, mode="mid", case=case)
    assert text == q and meta["rewrite"] == "recv_first" and meta["s5_recv_drop"] == "recv_first" and "left" not in meta
    # 낱말 겹침만 남았으면 그대로 내고 기록에 남긴다
    llm = _FakeLLM([f"지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌리셨군요. {q}", "지난 분기에 회의 방식을 차례표로 바꾸셨군요."])
    text, how, meta = _render(llm, mode="mid", case=case)
    assert text == f"지난 분기에 회의 방식을 차례표로 바꾸셨군요. {q}" and meta["left"] == "recv_copy"
    # 질문도 걸렸으면 통째로 다시 쓴다(종전대로)
    llm = _FakeLLM(["지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌리셨군요. 그때 차례표를 직접 짜신 적이 있습니까?", f"차례표로 바꾸셨군요. {q}"])
    text, how, meta = _render(llm, mode="mid", case=case)
    assert text == f"차례표로 바꾸셨군요. {q}" and "rewrite_recv" not in meta and set(meta["rewrite"].split("+")) == {"recv_copy", "yn_end"}
    assert V.S5_RECV_ONLY_HEAD not in llm.calls[1]["system_instruction"]
    assert V.recv_only_issues(["recv_copy", "crit_word"], "팀에 정착시키셨군요. 무엇을 하셨습니까?", ["말"])
    assert not V.recv_only_issues(["recv_copy", "crit_word"], "그러셨군요. 어떻게 정착시키셨습니까?", ["말"]) and not V.recv_only_issues([], "질문?", [])
    # 남들 사이의 갈등만 말한 답 — 공감형 지시가 나가지 않는다
    clash = [("model", "질문?"), ("user", "다른 두 팀원이 부딪혔을 때도 같은 대장을 씁니다.")]
    llm = _FakeLLM(["같은 대장을 쓰고 계시군요. 그 대장은 요즘 누가 적습니까?"])
    text, how, meta = _render(llm, mode="mid", case=CASE + clash)
    assert meta["hard"] == 0 and meta["hard_others"] == 1 and V.S5_RECV_PLAIN_LINES in llm.calls[0]["system_instruction"]


# ── 5·6. 질문 길이 · 마지막 절의 예·아니오 ────────────────────────────────────────────────────────────────
def test_p2611_question_length_and_last_clause_yes_no(monkeypatch):
    _on(monkeypatch)
    long_q = "그 차례표의 틀이나 돌리는 방식을 지금처럼 팀원들이 이어 가는 데까지 가는 동안 리더님이 가장 먼저 손을 댄 것은 무엇이었습니까?"
    assert len(long_q) > V.Q_MAX_CHARS and V.q_long(long_q) and not V.q_long("그 차례표는 요즘 누가 돌립니까?") and not V.q_long("가" * V.Q_MAX_CHARS)
    llm = _FakeLLM([f"차례표를 돌리셨군요. {long_q}", "차례표를 돌리셨군요. 그때 차례표에 무엇을 먼저 넣으셨습니까?"])
    text, how, meta = _render(llm, mode="mid", case=CASE)
    assert how == "llm_retry" and meta["rewrite"] == "q_long" and meta["q_chars"] <= V.Q_MAX_CHARS and V.S5_NOTES["q_long"] in llm.calls[1]["prompt"]
    assert V.S5_Q_SHORT_LINE in llm.calls[0]["system_instruction"]
    # 다시 써도 길면 그대로 내고 기록에 남긴다(세 번째 호출은 없다)
    llm = _FakeLLM([f"차례표를 돌리셨군요. {long_q}"] * 2)
    text, how, meta = _render(llm, mode="mid", case=CASE)
    assert len(llm.calls) == 2 and meta["left"] == "q_long" and meta["q_chars"] == len(long_q)
    # 마지막 절에 의문사가 없고 '있습니까·있었습니까·됐습니까' 류로 끝나면 예·아니오 — 앞 절의 의문사는 세지 않는다
    yn = ["그 일을 그때 어디까지 넘기셨는지, 리더님이 따로 정하신 선이 있었습니까?", "누가 맡을지 정한 뒤에, 그 일은 잘 마무리됐습니까?",
          "무엇을 바꿨는지 팀원들에게도 알려져 있습니까?", "어떤 순서로 하는지는 정해 두셨는데 요즘도 그대로 되고 있습니까?"]
    open_ = ["그 일을 넘기신 뒤로 요즘은 누가 어떻게 하고 있습니까?", "요즘은 어떤 식으로, 그 회의를 이어 가고 있습니까?", "그 과정에서 어떤 일이 있었습니까?",
             "그렇게 정하신 뒤에는, 무엇이 달라졌습니까?", "누가 맡을지 정한 뒤에, 그 일은 어떻게 됐습니까?", "어디까지 넘길지는 무엇을 보고 정하셨습니까?"]
    assert all(V.yn_end(q) for q in yn), [q for q in yn if not V.yn_end(q)]
    assert not any(V.yn_end(q) for q in open_), [q for q in open_ if V.yn_end(q)]
    assert V.last_clause(yn[0]) == "리더님이 따로 정하신 선이 있었습니까?" and V.last_clause(open_[1]) == open_[1]


# ── 7. 넘어가는 턴 ────────────────────────────────────────────────────────────────────────────────────────
def test_p2611_bridge_frame_gyeol_and_final_filter(monkeypatch):
    _on(monkeypatch)
    for b in ("숫자에서 사람을 대하는 일로 결을 바꿔 보겠습니다.", "그와는 결이 다르게,", "사람을 키우는 일은 또 다른 결이니", "앞의 일과는 다른 결로,", "조금 다른 결,"):
        assert C1.bridge_frames(b) == ["결이 다른"], b
    for b in ("문제 해결이 끝난 뒤의 결과를 보면,", "두 팀의 연결을 생각하면,", "그 결정과는 별개로,", "결국 사람의 일이라,"):
        assert C1.bridge_frames(b) == [], b
    u = C1._bridge_user(CASE, "다음 질문입니까?", [], [], None, None, ["결이 다른", "이번에는"])
    assert C1._BRIDGE_WHY_S5 in u and C1._BRIDGE_Q_S5 in u and "까닭이나 결을" not in u
    assert "[bridge 에 쓰지 않을 말] " + C1.FRAME_WORDS["결이 다른"] + " · " + C1.FRAME_WORDS["이번에는"] in u
    # 넘어가는 턴에도 마지막 거름 — 표지가 든 토막은 다시 쓰고, 그래도 남으면 뗀다
    o = lambda c, b, q: json.dumps({"closing": c, "bridge": b, "question": q}, ensure_ascii=False)      # noqa: E731
    kw = dict(case=CASE, next_q="팀원과 부딪힌 일이 최근에 있었습니까?", persona_name="Jessica")
    bad = o("방식을 바꾸셨군요. [1]", "사람 사이의 일로는,", "최근에 팀원과 부딪힌 일은 어떤 것이었습니까? 2")
    llm, meta = _FakeLLM([bad, bad]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, avoid_frames=[], **kw))
    assert "mark" in meta["rewrite"] and text == "방식을 바꾸셨군요. 사람 사이의 일로는, 최근에 팀원과 부딪힌 일은 어떤 것이었습니까?" and meta["mark_strip"] == 1
    assert V.S5_NOTES["mark"] in llm.calls[1]["prompt"] and "left" not in meta and not V.mark_leak(text)
    # 한마디의 깨진 끝맺음('-셨시네요')
    llm, meta = _FakeLLM([o("방식을 바꾸셨시네요.", "", "최근에 팀원과 부딪힌 일은 어떤 것이었습니까?")] * 2), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, avoid_frames=[], **kw))
    assert text == "최근에 팀원과 부딪힌 일은 어떤 것이었습니까?" and meta["closing_drop_s5"] == 1


# ── 상태 기계 쪽 ──────────────────────────────────────────────────────────────────────────────────────────
def test_p2611_route_wiring():
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    # 차례에서 이미 드러난 것을 빼고 넘긴다 · 이 영역의 '그 뒤' 질문을 넘긴다(미리 부르는 호출도 같다)
    assert src.count("asked=_cv2.asked_of(ep_") == 2 and src.count("then_area=_cv2.area_then_qs(session.self_assessment_data, chapter)") == 2
    # 차례의 것이 모두 드러나 닫은 사례 — 마무리 턴 호출로 한 번 더 묻지 않는다
    i = src.index('_tm["v2_close"] = "model"')
    blk = src[i:i + 900]
    assert 'startswith("shown:")' in blk and "_cv2.note_shown(ep, _meta_cl)" in blk and 'ep["wrap_skip"] = 1' in blk and '_tm["v2_skip"] = "shown"' in blk
    # 사례 매핑의 원 판정·확신도는 5점 척도에서만 기록한다(원장·점수에는 쓰지 않는다)
    assert 'if _cv2.s5_on():' in src and '**({"map_raw": _tm.get("map_raw")} if _tm.get("map_raw") else {})' in src
    bei = (ROOT / "diag_project/services/bei_engine.py").read_text(encoding="utf-8")
    assert 'clean.append({"sub": sub, "strength": strength, "quote": str((lb or {}).get("quote") or "")[:160]})' in bei      # 원장에는 세 열쇠만 남는다
