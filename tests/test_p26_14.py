"""(2026-12-11 P26-14) ③ 낮은 리더 대화 수정 — 5점 척도(FM_SCALE5=1) · Sonnet 경로.

없다 류 답을 받는 법(짧은 한마디 · 하지 않은 것을 되짚지 않음), '그 뒤' 질문의 꼴(전제를 깔지 않음 · 한 상대로 좁히지 않음), '그 뒤' 답이 없다는 답이면
그 사례를 닫음, '어디서 나온 방식인지'는 리더가 방식을 말했을 때만, 영역 요약(한 일만으로 · 적으면 생략), '하나만 더'(사례가 없다고 한 하위역량 제외 · 열린 꼴),
사례 없음에서 넘어가는 턴(짧은 한마디 + 여는 질문), 그 밖('명사 + 이시네요' · 깨진 꼴 · 넘김말의 역량 이름 · 코치가 먼저 쓴 '기준'·'방식' · 짐작),
시뮬 리더 도구. 스위치가 꺼져 있으면 종전과 같다. LLM 호출 없음.
실행: pytest tests/test_p26_14.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from diag_project.services import bei_engine as B  # noqa: E402
from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402

SUB = "목표설정 및 공유"
OPEN = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난 분기에 팀 회의 차례를 새로 짰습니다.")]
ACT_Q = "그때 무엇을 하셨습니까?"
THEN_Q = "그 회의 차례는 요즘 어떻게 짜고 계십니까?"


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
def test_p2614_off_is_unchanged(monkeypatch):
    _off(monkeypatch)
    assert C1._direction_line(None) == C1._DIRECTION_OLD and C1._direction_line(0) == C1._DIRECTION_OLD
    assert C1.bridge_topic("팀 사이 협업 쪽의 일을 들어 보겠습니다.", ["다른 팀과 협업한 일은 언제였습니까?"]) == []      # 다음 질문에 있는 낱말 — 종전대로 걸지 않는다
    assert C1.final_question_why("요즘 스스로 챙겨 보신 일이 있습니까?", "Jessica", [], []) is None      # 예·아니오 꼴 검사는 5점 척도에서만
    assert C1._direction_why("", "Jessica", []) is not None and C1._head_ack("Jessica", [], "따로 없습니다.", {}) == ""
    # 마지막 답 받기 — 없다는 답에도 모델이 쓴다(종전 지시문 그대로)
    llm = _FakeLLM(["말씀 잘 들었습니다."])
    asyncio.run(C1.render_final_receive(llm, question="질문?", answer="따로 없습니다.", persona_name="Jessica"))
    assert len(llm.calls) == 1 and C1._FINAL_RECV_NONE_OLD.strip() in llm.calls[0]["prompt"] + llm.calls[0].get("system_instruction", "")
    # 영역 닫기 — 들은 일이 적어도 모델이 쓴다
    llm = _FakeLLM([json.dumps({"direction": "맡은 일을 끝까지 챙기는 방향이 이어졌습니다."}, ensure_ascii=False)])
    asyncio.run(C1.render_area_close(llm, convo=OPEN, persona_name="Jessica", chapter="performance_management", n_heard=0))
    assert len(llm.calls) == 1 and C1._DIRECTION_OLD in llm.calls[0]["prompt"] + llm.calls[0].get("system_instruction", "")
    # 넘어가는 턴 — 사례가 없다는 답뿐이어도 모델이 쓴다
    llm = _FakeLLM([json.dumps({"closing": "그러셨군요.", "bridge": "이번에는 다른 일을 여쭙겠습니다."}, ensure_ascii=False)] * 2)
    text, how = asyncio.run(C1.render_bridge(llm, case=[("model", "질문?"), ("user", "따로 없습니다.")], next_q="다음에 물을 것입니까?", persona_name="Jessica", meta={}))
    assert len(llm.calls) >= 1 and how != "fixed:none" and C1._BRIDGE_NONE_OLD in llm.calls[0]["prompt"]
    # 하나만 더의 대상 — skip_none 을 넘기지 않으면 종전 그대로
    store = {"episodes": {"ch": [{"opener_sub": "가", "leader_turns": 1, "said_none": 1}, {"opener_sub": "나", "leader_turns": 3}]}}
    assert B.weakest_sub(store, "ch", ["가", "나"]) == "가" and B.weakest_sub(store, "ch", ["가", "나"], skip_strong=True) == "가"


# ── 1. 없다 류 답을 받는 법 ───────────────────────────────────────────────────────────────────────────────
def test_p2614_none_answer_words():
    none = ["따로 한 것은 없습니다.", "글쎄요, 잘 모르겠습니다.", "기억이 나지 않습니다.", "그때 한 번뿐이었습니다.", "딱히 그런 일은 없었던 것 같아요.",
            "그 뒤로 바꾼 것은 없습니다. 본부에서 내려온 일정을 알린 것이 전부입니다."]
    did = ["차례표를 짜서 돌렸습니다. 그 뒤로 따로 점검한 것은 없습니다.", "세 명을 대기자 없이 보냈습니다.", "마감을 한 번도 미루지 않았습니다.",
           "빠짐없이 적어 두었습니다.", "회의를 주마다 엽니다."]
    assert all(V.none_only(x) for x in none) and not any(V.none_only(x) for x in did) and not V.none_only("") and not V.none_only(None)
    assert V.none_said(did[0]) and not V.none_said(did[1]) and not V.none_said(did[2])
    # 궂은 일이 다시 생기지 않았다는 말은 한 일의 결과다 · '제안했'의 '안했'은 하지 않았다는 말이 아니다(high 전문에 대어 보고 찾은 것)
    for kept in ("그 뒤 열한 번의 과정에서 예약이 겹친 일은 한 번도 없었습니다.", "그 뒤로 일정 다툼이 저한테 올라온 적은 없습니다.",
                 "다음 달에 보충 차수를 열겠다고 제안했습니다.", "바뀐 결정을 빠뜨린 적은 지금까지 없습니다."):
        assert not V.none_only(kept) and not V.none_said(kept), kept
    assert not V.recv_lack("보충 차수를 제안 하셨군요.") and V.recv_lack("그 뒤로는 안 하셨군요.")
    # 받는 말이 하지 않은 일·없다고 한 것·잘 안 된 사실을 되짚는 꼴
    lack = ["따로 살펴보신 적은 없다고 하셨군요.", "보고서를 한 주 늦게 내셨군요.", "그 뒤로는 챙기지 못하셨군요.", "어떻게 할지 모르셨군요.", "따로 정해 두지 않으셨네요."]
    ok = ["세 명을 대기자 없이 보내셨군요.", "빠짐없이 적어 두셨군요.", "네, 알겠습니다.", "차례표를 전날 돌리셨군요."]
    assert all(V.recv_lack(x) for x in lack) and not any(V.recv_lack(x) for x in ok)
    #   리더가 내린 판단을 받은 말은 걸지 않는다(high 확인에서 찾은 것) — 없다고 하셨다는 되짚기는 그대로 건다
    assert not V.recv_lack("그 점수로는 미리 고칠 것이 없다고 보셨군요.") and not V.recv_lack("지금 방식으로는 맞지 않는다고 판단하셨군요.")
    assert V.recv_lack("따로 본 것은 없다고 하셨군요.") and V.recv_lack("따로 보지는 않으셨군요.")
    # 짧은 한마디 — 서너 가지를 돌려 쓴다(가장 오래 쓰지 않은 것). 합쇼체 코치의 것에는 '-군요'가 없다
    f, p = V.S5_ACKS["formal"], V.S5_ACKS["polite"]
    assert len(f) == 4 and len(p) == 4 and not any("군요" in a for a in f) and all(V.is_ack(a) for a in f + p) and not V.is_ack("네, 알겠습니다. 그럼")
    assert V.pick_ack("Jessica") == f[0] and V.pick_ack("Ella") == p[0]
    assert V.pick_ack("Jessica", [f"{f[0]} 다음 질문입니까?"]) == f[1]
    assert V.pick_ack("Jessica", [f"{f[0]} 가?", f"{f[1]} 나?", f"{f[2]} 다?", f"{f[3]} 라?"]) == f[0]
    assert V.pick_ack("Jessica", [f"{f[1]} 가?", f"{f[2]} 나?", f"{f[3]} 다?", f"{f[0]} 라?"]) == f[1]
    # 지시문에 문안 보기를 넣지 않았다(금지한 말도 베낀다)
    for line in (V.S5_RECV_NONE_LINES, V.S5_NOTES["recv_lack"], C1._BRIDGE_NONE_S5, C1._FINAL_RECV_NONE_S5):
        assert "없다고 하셨군요" not in line and "받아들이겠습니다" not in line and "늦게 내셨" not in line


def test_p2614_render_s_short_ack_on_none_answer(monkeypatch):
    _on(monkeypatch)
    f = V.S5_ACKS["formal"]
    case = OPEN + [("model", ACT_Q), ("user", "따로 한 것은 없습니다.")]
    # 모델이 받는 말을 써 와도 쓰지 않는다 — 짧은 한마디 + 질문
    llm = _FakeLLM([f"따로 하신 것은 없으셨군요. {THEN_Q}"])
    text, how, meta = _render(llm, mode="mid", case=case)
    assert text == f"{f[0]} {THEN_Q}" and how == "llm" and len(llm.calls) == 1 and meta["lack"] == 1 and meta["ack"] == f[0] and meta["hard"] == 0
    assert V.S5_RECV_NONE_LINES in llm.calls[0]["system_instruction"] and "rewrite" not in meta and "left" not in meta
    # 질문만 써 왔을 때도 같다. 앞에서 쓴 한마디는 돌려 쓴다
    llm = _FakeLLM([THEN_Q])
    text, how, meta = _render(llm, mode="mid", case=case, coach_said=[f"{f[0]} 앞의 질문입니까?", f"{f[1]} 그 앞의 질문입니까?"])
    assert text == f"{f[2]} {THEN_Q}" and how == "llm"
    # 한 일이 함께 나온 답 — 받는 말을 모델이 쓴다(종전 지시문). 하지 않은 것을 되짚으면 받는 말만 다시 쓴다
    mixed = OPEN + [("model", ACT_Q), ("user", "차례표를 짜서 전날 돌렸습니다. 그 뒤로 따로 점검한 것은 없습니다.")]
    llm = _FakeLLM([f"그 뒤로 따로 점검하지는 않으셨군요. {THEN_Q}", "차례표를 전날 돌리셨군요."])
    text, how, meta = _render(llm, mode="mid", case=mixed)
    assert text == f"차례표를 전날 돌리셨군요. {THEN_Q}" and how == "llm_retry" and meta["rewrite"] == "recv_lack" and meta.get("rewrite_recv") == 1
    assert V.S5_RECV_NONE_LINES not in llm.calls[0]["system_instruction"] and V.S5_NOTES["recv_lack"] in llm.calls[1]["prompt"] and "lack" not in meta
    # (P26-15 3) 다시 써도 되짚으면 받는 말을 떼고 질문만 낸다 — 한 일을 말한 답에는 짧은 한마디를 붙이지 않는다
    llm = _FakeLLM([f"그 뒤로 따로 점검하지는 않으셨군요. {THEN_Q}", "점검은 따로 못 하셨군요."])
    text, how, meta = _render(llm, mode="mid", case=mixed)
    assert text == THEN_Q and "recv_lack" in meta["s5_recv_drop"] and "ack" not in meta and "left" not in meta
    # 해요체 코치
    llm = _FakeLLM(["그 회의 차례는 요즘 어떻게 짜고 계세요?"])
    text, how, meta = _render(llm, mode="mid", case=case, persona_name="Ella")
    assert text == f"{V.S5_ACKS['polite'][0]} 그 회의 차례는 요즘 어떻게 짜고 계세요?"


def test_p2614_off_render_s_keeps_the_receive(monkeypatch):
    _off(monkeypatch)
    case = OPEN + [("model", ACT_Q), ("user", "따로 한 것은 없습니다.")]
    llm = _FakeLLM([f"그러셨군요. {THEN_Q}"])
    text, how, meta = _render(llm, mode="mid", case=case)
    assert text == f"그러셨군요. {THEN_Q}" and "lack" not in meta and "ack" not in meta and V.S5_RECV_NONE_LINES not in llm.calls[0]["system_instruction"]


# ── 2. '그 뒤' 질문의 꼴 ──────────────────────────────────────────────────────────────────────────────────
def test_p2614_then_question_shape(monkeypatch):
    _on(monkeypatch)
    presup = ["그 일 뒤로 달라진 것은 무엇입니까?", "그 뒤로 회의에서 무엇이 바뀌었습니까?", "그다음 해에 평가표를 쓰실 때는 어떻게 하셨습니까?",
              "그다음에 일정이 겹쳤을 때는 어떻게 하셨습니까?"]
    plain = ["그 뒤로는 평가표를 어떻게 쓰고 계십니까?", "그 뒤로 그런 일이 또 있었다면 그때는 어떻게 하셨습니까?", "요즘은 그런 요청이 오면 어떻게 하십니까?",
             "그 뒤로는 일정이 겹치는 일을 어떻게 하고 계십니까?"]
    assert all(V.then_presup(q) for q in presup) and not any(V.then_presup(q) for q in plain)
    assert V.then_partner("그 뒤로 구매팀과 같이 하는 일은 어떻게 하고 계십니까?") and not V.then_partner("그 뒤로 다른 팀에 부탁할 일은 어떻게 하고 계십니까?")
    kw = dict(stage="then", leader_texts=["평가표를 회사 양식대로 썼습니다."], case_qs=[], then_qs=[], recv_again=False)
    assert "then_presup" in V.s5_issues(presup[0], **kw) and "then_presup" not in V.s5_issues(plain[0], **kw)
    assert "then_one" in V.s5_issues("그 뒤로 구매팀과 같이 하는 일은 어떻게 하고 계십니까?", **kw)      # 깊은 사례에도 건다
    assert "then_presup" not in V.s5_issues(presup[0], **{**kw, "stage": "ladder"})      # '그 뒤' 질문의 턴에서만 본다
    assert "then_presup" not in V.s5_issues("그 과정은 결과가 어떻게 됐습니까?", exec_then=True, **kw)
    # 영역 안 틀 닫기는 걸지 않는다(같은 꼴을 여러 번 써도)
    area = ["그 표는 요즘 어떻게 쓰고 계십니까?", "그 양식은 요즘 어떻게 쓰고 계십니까?"]
    assert "then_frame" not in V.s5_issues(plain[0], **{**kw, "then_qs": area})
    # 지시문 — 꼴 하나, 전제 금지, 조건, 좁히지 않음. 문안 보기 없이 방향만
    for lines in (V.S5_THEN_LINES, V.S5_THEN_SHORT_LINES):
        assert "묻는 꼴은 하나다" in lines and "전제를 깔지 않는다" in lines and "조건을 달아 묻는다" in lines and "?" not in lines
        assert "달라진 것은 무엇" not in lines and "한 번 벌어진 일" not in lines
    assert "?" not in V.S5_NOTES["then_presup"] and "?" not in V.S5_NOTES["then_one"]
    # render_s — 깔고 물으면 다시 쓴다. 앞의 다른 일에서 쓴 질문 블록은 입력에 넣지 않는다
    two = OPEN + [("model", ACT_Q), ("user", "차례표를 제가 짜서 회의 전날 돌렸습니다.")]
    recv = "차례표를 회의 전날 돌리셨군요."
    llm = _FakeLLM([f"{recv} 그다음 분기에 회의를 여실 때는 어떻게 하셨습니까?", f"{recv} 그 차례표는 그 뒤로 어떻게 돌리고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=two, then_qs=["그 양식은 요즘 어떻게 쓰고 계십니까?"], then_area=area)
    assert how == "llm_retry" and "then_presup" in meta["rewrite"].split("+") and text.endswith("어떻게 돌리고 계십니까?") and "left" not in meta
    assert "[앞의 다른 일에서 쓴 질문" not in llm.calls[0]["prompt"] and "이 영역에서는 다음 틀을" not in llm.calls[0]["system_instruction"] and not meta.get("then_full")
    # 다시 써도 깔고 물으면 한 번 더(세 번째) — 그래도 남으면 기록에 남긴다
    llm = _FakeLLM([f"{recv} 그 뒤로 회의에서 무엇이 달라졌습니까?"] * 3)
    text, how, meta = _render(llm, mode="mid", case=two)
    assert len(llm.calls) == 3 and "then_presup" in meta.get("left", "")


# ── 3. '그 뒤' 답이 없다는 답이면 그 사례를 닫는다 ────────────────────────────────────────────────────────
def test_p2614_then_none_closes_the_case(monkeypatch):
    _on(monkeypatch)
    three = OPEN + [("model", ACT_Q), ("user", "차례표를 제가 짜서 회의 전날 돌렸습니다."), ("model", f"차례표를 회의 전날 돌리셨군요. {THEN_Q}"),
                    ("user", "그 뒤로는 따로 없습니다.")]
    llm = _FakeLLM([])
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then"], then_qs=["앞 사례의 질문입니까?", THEN_Q])
    assert text is None and how == "close" and len(llm.calls) == 0
    assert meta["close"] == 1 and meta["close_reason"] == "shown:then_none" and meta["then_none"] == 1 and meta["aim"] == "close"
    # 라우트는 'shown:' 으로 시작하는 닫기를 마무리 호출 없이 닫는다(같은 사례에 질문을 잇지 않는다)
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert 'startswith("shown:")' in src
    # 한 일이 함께 나온 답이면 닫지 않는다
    kept = three[:-1] + [("user", "지금도 회의 전날 차례표를 돌립니다.")]
    llm = _FakeLLM([_j([], 1, "지금도 전날 돌리고 계시군요.", "그 차례표는 처음에 누가 어떻게 짰습니까?")])
    text, how, meta = _render(llm, mode="mid", case=kept, asked=["then"], then_qs=[THEN_Q])
    assert text and how != "close" and "then_none" not in meta
    # 바로 앞 질문이 이 사례의 '그 뒤' 질문이 아니면 닫지 않는다 — 짧은 한마디 뒤 차례에서 묻는다
    four = kept + [("model", "지금도 전날 돌리고 계시군요. 그 차례표는 처음에 누가 어떻게 짰습니까?"), ("user", "잘 기억나지 않습니다.")]
    llm = _FakeLLM([_j([], 2, "", "그 차례표를 그 뒤에 또 쓴 일은 어떤 것이었습니까?")])
    text, how, meta = _render(llm, mode="mid", case=four, asked=["then", "a_origin"], then_qs=[THEN_Q])
    assert how != "close" and text.startswith(V.S5_ACKS["formal"][0]) and meta["lack"] == 1
    # 실행력 — '그 뒤' 질문이 그 일의 끝을 묻는 것이라 닫지 않는다
    llm = _FakeLLM(["그 일에서 가장 먼저 하신 것은 무엇입니까?"])
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then"], then_qs=[THEN_Q], sub_name="실행력", chapter="work_management")
    assert how != "close" and "then_none" not in meta


# ── 3·7. '어디서 나온 방식인지'는 리더가 방식을 말했을 때만 · 같은 칸을 두 번 묻지 않는다 ───────────────
def test_p2614_origin_only_when_a_method_was_said(monkeypatch):
    _on(monkeypatch)
    assert V.method_said(["지난 분기에 팀 회의 차례를 새로 짰습니다."]) and V.method_said("범위표를 만들어 돌렸습니다.") and V.method_said("주마다 모여서 봅니다.")
    assert not V.method_said(["본부 목표를 팀원들에게 알렸습니다.", "발표 자료를 대표에게 보냈습니다."])
    assert not V.method_said("따로 정해 둔 방식은 없습니다.")      # 없다는 문장에 든 낱말은 세지 않는다
    plain = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난달에 본부 목표를 팀원들에게 알렸습니다."), ("model", ACT_Q),
             ("user", "메일로 한 번 보냈습니다."), ("model", "그 뒤로는 본부 목표를 어떻게 알리고 계십니까?"), ("user", "이번 달에도 메일로 보냈습니다.")]
    llm = _FakeLLM([_j([], 1, "메일로 알리고 계시군요.", "그 메일을 받은 팀원들은 그 뒤에 어떻게 했습니까?")])
    text, how, meta = _render(llm, mode="mid", case=plain, asked=["then"])
    assert meta["no_origin"] == 1 and "어디서 나온" not in llm.calls[0]["system_instruction"]
    said = [(r, t.replace("메일로 한 번 보냈습니다.", "정해 둔 순서대로 메일을 보냈습니다.")) for r, t in plain]
    llm = _FakeLLM([_j([], 1, "메일로 알리고 계시군요.", "그 순서는 처음에 누가 어떻게 정했습니까?")])
    text, how, meta = _render(llm, mode="mid", case=said, asked=["then"])
    assert "no_origin" not in meta and meta["aim"] == "a_origin"
    # 행동을 묻는 턴이 이미 '무엇을 보고 정했는지'를 물었다 — 차례의 그 칸도 물은 것으로 적는다
    ep = {}
    V.note_asked(ep, "그 순서는 무엇을 보고 정하셨습니까?", {"aim": "act", "stage": "act"})
    assert "a_origin" in ep["v2_asked"]
    ep = {}
    V.note_asked(ep, "그때 팀원들에게 무엇을 먼저 말씀하셨습니까?", {"aim": "act", "stage": "act"})
    assert "a_origin" not in ep.get("v2_asked", [])
    # 따로 세운 기준·방식이 없다는 답 — 들은 것으로 본다(다시 묻지 않는다)
    items = V.s5_items(SUB, "none", {"then"})
    assert [k for k, _ in items][0] == "a_origin" and 1 in V.shown_hint(items, ["회의 차례를 새로 짰습니다.", "따로 세운 기준은 없었습니다.", "회의가 짧아졌습니다."])


# ── 7. 그 밖 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_p2614_first_word_guess_noun_honorific_broken(monkeypatch):
    _on(monkeypatch)
    # 코치가 리더보다 먼저 쓴 '기준'·'방식'
    assert V.first_words("그 기준은 어떻게 정하셨습니까?", ["두 과정을 합쳤습니다."]) == ["기준"]
    assert V.first_words("그 기준은 어떻게 정하셨습니까?", ["수료율을 기준으로 삼았습니다."]) == [] and V.first_words("무엇을 보고 정하셨습니까?", []) == []
    kw = dict(stage="act", leader_texts=["두 과정을 합쳤습니다."], case_qs=[], then_qs=[], recv_again=False)
    assert "first_word" in V.s5_issues("두 과정을 합치셨군요. 합칠 과정을 고른 방식은 무엇이었습니까?", **kw)
    assert "first_word" not in V.s5_issues("두 과정을 합치셨군요. 합칠 과정은 무엇을 보고 고르셨습니까?", **kw)
    assert "{fw}" not in V.s5_note("first_word", "그 기준은 어떻게 정하셨습니까?", ["두 과정을 합쳤습니다."]) and "기준" in V.s5_note(
        "first_word", "그 기준은 어떻게 정하셨습니까?", ["두 과정을 합쳤습니다."])
    # 짐작을 묻는 질문
    assert V.q_guess("팀원들에게는 그 결정이 어떻게 보였을 것 같습니까?") and not V.q_guess("팀원들에게 그 결정을 어떻게 알리셨습니까?")
    assert "q_guess" in V.s5_issues("두 과정을 합치셨군요. 팀원들에게는 그 결정이 어떻게 보였을 것 같습니까?", **kw)
    # '명사 + 이시네요·이시군요'만 금지 — 간접 높임과 팀원을 높이는 낱말은 걸지 않는다
    assert V.noun_hon("회사 양식을 그대로 쓰시는 방식이시네요.") and V.noun_hon("그것이 전부이시군요.") and V.noun_hon("그런 말씀이시네요.")
    for ok in ("떠오르는 일이 없으시다는 말씀이군요.", "세 분께 따로 알리셨군요.", "팀원들께 먼저 물어보셨네요.", "두 과정을 합치셨군요."):
        assert not V.noun_hon(ok), ok
    assert "noun_hon" in V.s5_issues("두 과정을 합치는 쪽이시네요. 합칠 과정은 무엇을 보고 고르셨습니까?", **kw)
    assert "noun_hon" not in V.s5_issues("세 분께 따로 알리셨군요. 합칠 과정은 무엇을 보고 고르셨습니까?", **kw)
    # 리더의 말을 풀이해 되돌리는 깨진 꼴
    assert V.broken_end("일정이 겹쳤기 때문이었다는 거군요.") and V.broken_end("먼저 물어보자는 거네요.") and not V.broken_end("일정이 겹쳤군요.")
    # 받는 말에만 걸리면 받는 말만 다시 쓴다
    one = [("model", "질문?"), ("user", "지난달에 두 과정을 하나로 합쳤습니다.")]
    q = "합칠 과정은 무엇을 보고 고르셨습니까?"
    llm = _FakeLLM([f"두 과정을 합치는 쪽이시네요. {q}", "두 과정을 하나로 합치셨군요."])
    text, how, meta = _render(llm, mode="mid", case=one)
    assert text == f"두 과정을 하나로 합치셨군요. {q}" and "noun_hon" in meta["rewrite"].split("+") and meta.get("rewrite_recv") == 1
    assert V.S5_NOTES["noun_hon"] in llm.calls[1]["prompt"]
    # 행동을 묻는 턴의 지시문 — 말하지 않은 행동을 깔지 않는다 · 짐작을 묻지 않는다
    assert "리더가 말하지 않은 행동을 했다고 깔고" in V.S5_ACT_LINE and "짐작을 묻지 않는다" in V.S5_ACT_LINE and V.S5_ACT_LINE in llm.calls[0]["system_instruction"]


# ── 6·7. 넘어가는 턴 ──────────────────────────────────────────────────────────────────────────────────────
NEXT_Q = "다른 팀과 협업해야 했던 일은 언제였습니까?"
BCASE = [("model", "팀원에게 일을 맡길 때 어떻게 하셨습니까?"), ("user", "지난달에 보고서 초안을 막내에게 맡기고 마감 전날 같이 봤습니다.")]


def _bridge(replies, case=BCASE, next_q=NEXT_Q, **kw):
    llm, meta = _FakeLLM([json.dumps(r, ensure_ascii=False) for r in replies]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, case=case, next_q=next_q, persona_name="Jessica", avoid_frames=[], **kw))
    return text, how, meta, llm


def test_p2614_bridge_after_no_case_is_ack_plus_opener(monkeypatch):
    _on(monkeypatch)
    f = V.S5_ACKS["formal"]
    # 사례가 없다고 한 하위역량 — 모델을 부르지 않고 [짧은 한마디 + 다음 여는 질문]
    none_case = [("model", "팀원에게 일을 맡겼던 때는 언제였습니까?"), ("user", "딱히 떠오르는 일이 없습니다.")]
    text, how, meta, llm = _bridge([], case=none_case)
    assert text == f"{f[0]} {NEXT_Q}" and how == "fixed:none" and len(llm.calls) == 0 and meta["no_case_fixed"] == 1 and meta["ack_used"] == "none"
    text, how, meta, llm = _bridge([], case=none_case, coach_said=[f"{f[0]} 앞의 질문입니까?"])
    assert text == f"{f[1]} {NEXT_Q}"
    # 한 일을 말한 사례의 마지막 답이 없다 류 — 모델이 쓴 한마디는 쓰지 않고 짧은 한마디, 넘김말은 모델의 것
    last_none = BCASE + [("model", "그 뒤로는 일을 맡길 때 어떻게 하고 계십니까?"), ("user", "그 뒤로는 따로 없습니다.")]
    good_b = "이번에는 팀 밖과 같이 한 일을 여쭙겠습니다."
    text, how, meta, llm = _bridge([{"closing": "그 뒤로는 따로 없으셨군요.", "bridge": good_b}], case=last_none)
    assert text == f"{f[0]} {good_b} {NEXT_Q}" and len(llm.calls) == 1 and meta["ack_used"] == "none" and "rewrite" not in meta
    assert C1._BRIDGE_NONE_S5 in llm.calls[0]["prompt"] + llm.calls[0].get("system_instruction", "")
    # 한마디가 하지 않은 것을 되짚었다 → 다시 쓰고, 남으면 한마디를 뗀다((P26-15 3) 한 일을 말한 답에는 짧은 한마디를 붙이지 않는다)
    mixed = BCASE[:1] + [("user", "지난달에 보고서 초안을 막내에게 맡겼습니다. 중간에 따로 보지는 않았습니다.")]
    bad = {"closing": "중간에 따로 보지는 않으셨군요.", "bridge": good_b}
    text, how, meta, llm = _bridge([bad, {"closing": "초안을 막내에게 맡기셨군요.", "bridge": good_b}], case=mixed)
    assert how == "llm_retry" and "recv_lack" in meta["rewrite"] and text.startswith("초안을 막내에게 맡기셨군요.")
    assert C1._S5_BRIDGE_NOTES["recv_lack"] in llm.calls[1]["prompt"]
    text, how, meta, llm = _bridge([bad, bad], case=mixed)
    assert text == f"{good_b} {NEXT_Q}" and "ack_used" not in meta and "recv_lack" in str(meta["closing_drop_s5"]) and "left" not in meta
    # 간접 높임은 걸지 않는다(P26-14 판정) — '명사 + 이시네요'만
    o = {"closing": "초안을 맡기는 방식이시네요.", "bridge": good_b, "question": NEXT_Q}
    assert "noun_hon" in C1.bridge_issues_s5(o, leader_texts=[mixed[1][1]], next_q=NEXT_Q, avoid_frames=[])
    o = {"closing": "막내 분께 초안을 맡기셨군요.", "bridge": good_b, "question": NEXT_Q}
    assert "noun_hon" not in C1.bridge_issues_s5(o, leader_texts=[mixed[1][1]], next_q=NEXT_Q, avoid_frames=[])


def test_p2614_bridge_topic_frame_and_coach_subject(monkeypatch):
    _on(monkeypatch)
    # 다음 질문에 그 낱말이 있어도 '○○ 쪽의 일' 꼴은 건다
    assert C1.bridge_topic("팀 사이 협업 쪽의 일을 들어 보겠습니다.", [NEXT_Q]) == ["협업 쪽"]
    assert C1.bridge_topic("다른 팀과 협업한 일을 여쭙겠습니다.", [NEXT_Q]) == []
    closing = "초안을 막내에게 맡기셨군요."
    bad = {"closing": closing, "bridge": "팀 사이 협업 쪽의 일을 들어 보겠습니다."}
    good = {"closing": closing, "bridge": "다른 팀과 같이 한 일을 여쭙겠습니다."}
    text, how, meta, llm = _bridge([bad, good])
    assert how == "llm_retry" and meta["rewrite"] == "bridge_topic" and "협업 쪽" not in text
    # 코치가 주어인 넘김말 — 다시 쓰고, 남으면 넘김말을 뗀다
    coach = {"closing": closing, "bridge": "다른 팀과 같이 한 일도 한번 떠올려 보겠습니다."}
    text, how, meta, llm = _bridge([coach, good])
    assert how == "llm_retry" and meta["rewrite"] == "bridge_coach" and C1._S5_BRIDGE_NOTES["bridge_coach"] in llm.calls[1]["prompt"]
    text, how, meta, llm = _bridge([coach, coach])
    assert text == f"{closing} {NEXT_Q}" and "bridge_coach" in str(meta["bridge_drop_s5"]) and "left" not in meta
    assert "코치를 주어로 한 말로 쓰지 않는다" in C1._bridge_user(BCASE, NEXT_Q, [], [], None, None, [])


# ── 4. 영역 요약 ──────────────────────────────────────────────────────────────────────────────────────────
CONVO = [("model", "분기 목표를 정할 때 어떻게 하셨습니까?"), ("user", "본부 목표 두 가지를 팀 회의에서 화면에 띄워 같이 봤습니다."),
         ("model", "일을 맡길 때는 어떻게 하셨습니까?"), ("user", "보고서 초안을 막내에게 맡기고 마감 전날 같이 봤습니다.")]


def test_p2614_area_summary_is_only_what_the_leader_did(monkeypatch):
    _on(monkeypatch)
    # (P26-15 2) 리더를 주어로 한 부정·결핍 서술만 건다 — '그대로'·'내려온 대로' 같은 낱말만으로는 걸지 않는다
    low = ["이어 가는 장치는 따로 두지 않았습니다.", "그때그때 알리는 데 머물렀습니다.", "따로 살피는 모습은 보이지 않았습니다."]
    fine = ["팀원들과 화면을 같이 보며 일을 챙기는 방향이 이어졌습니다.", "맡긴 일을 마감 전에 같이 보는 쪽이었습니다.",
            "정해진 양식을 그대로 따르는 방향이 이어졌습니다.", "본부에서 내려온 대로 전하는 쪽이었습니다."]
    assert all(V.direction_low(x) for x in low) and not any(V.direction_low(x) for x in fine)
    assert C1._direction_line(None) == C1.DIRECTION_S5 and C1._direction_line(2) == C1.DIRECTION_S5 and C1._direction_line(1) == C1.DIRECTION_S5_SKIP
    assert "리더가 한 일만으로 쓴다" in C1.DIRECTION_S5 and "빈 문자열로 둔다" in C1.DIRECTION_S5 and C1._direction_why("", "Jessica", []) is None
    assert C1._direction_why(low[0], "Jessica", []) == "direction_low" and C1._direction_why(fine[0], "Jessica", []) is None
    d = lambda s: json.dumps({"direction": s}, ensure_ascii=False)      # noqa: E731
    # 들은 일이 적다 — 요약 없이 잘 들었다는 말만(모델을 부르지 않는다)
    llm, meta = _FakeLLM([]), {}
    text, how = asyncio.run(C1.render_area_close(llm, convo=CONVO, persona_name="Jessica", chapter="performance_management", meta=meta, n_heard=1))
    assert how == "fixed:few" and len(llm.calls) == 0 and text == C1.final_thanks("performance_management", "Jessica") and meta["direction"] == "skip:few"
    # 낮추는 요약 → 한 번 다시 쓴다
    llm, meta = _FakeLLM([d(low[0]), d(fine[0])]), {}
    text, how = asyncio.run(C1.render_area_close(llm, convo=CONVO, persona_name="Jessica", chapter="performance_management", meta=meta, n_heard=2))
    assert text.endswith(fine[0]) and len(llm.calls) == 2 and V.S5_NOTES["direction_low"] in llm.calls[1]["prompt"] and C1.DIRECTION_S5 in llm.calls[0]["prompt"]
    # 다시 써도 낮추면 요약 없이
    llm, meta = _FakeLLM([d(low[0]), d(low[1])]), {}
    text, how = asyncio.run(C1.render_area_close(llm, convo=CONVO, persona_name="Jessica", chapter="performance_management", meta=meta, n_heard=2))
    assert text == C1.final_thanks("performance_management", "Jessica") and not any(x in text for x in ("따르는", "않았"))
    # 모델이 비워 냈으면 그대로 요약 없이(다시 쓰지 않는다)
    llm, meta = _FakeLLM([d("")]), {}
    text, how = asyncio.run(C1.render_area_close(llm, convo=CONVO, persona_name="Jessica", chapter="performance_management", meta=meta, n_heard=3))
    assert text == C1.final_thanks("performance_management", "Jessica") and len(llm.calls) == 1 and meta["direction"] == "none"
    # 마지막 답이 없다 류 — 받는 말 없이 요약으로 넘어가지 않는다(짧은 한마디가 앞에)
    tail = CONVO + [("model", "네, 알겠습니다. 그 뒤로는 맡긴 일을 어떻게 보고 계십니까?"), ("user", "그 뒤로는 따로 없습니다.")]
    llm, meta = _FakeLLM([d(fine[1])]), {}
    text, how = asyncio.run(C1.render_area_close(llm, convo=tail, persona_name="Jessica", chapter="performance_management", meta=meta, n_heard=2))
    assert text.startswith(V.S5_ACKS["formal"][1] + " ") and text.endswith(fine[1]) and meta["ack"] == V.S5_ACKS["formal"][1]


# ── 5. '하나만 더' ────────────────────────────────────────────────────────────────────────────────────────
def test_p2614_final_ask_target_shape_and_summary(monkeypatch):
    _on(monkeypatch)
    subs = ["가", "나", "다"]
    store = {"covered": {"ch": {"가": [{"episode": 1, "strength": "strong"}]}},
             "episodes": {"ch": [{"opener_sub": "가", "leader_turns": 3}, {"opener_sub": "나", "leader_turns": 1, "status": "no_case", "said_none": 1},
                                 {"opener_sub": "다", "leader_turns": 2}]}}
    assert B.weakest_sub(store, "ch", subs, skip_strong=True) == "나"      # 종전 — 사례가 없다고 한 하위역량을 다시 골랐다
    assert B.weakest_sub(store, "ch", subs, skip_strong=True, skip_none=True) == "다"
    store["episodes"]["ch"][2]["said_none"] = 1
    assert B.weakest_sub(store, "ch", subs, skip_strong=True, skip_none=True) is None      # 남는 후보가 없다 — '하나만 더'를 하지 않는다
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert "skip_none=_cv2.s5_on()" in src and 'ep["said_none"] = 1' in src and '"none_left"' in src and src.count("n_heard=sum(") == 2
    # 질문의 꼴 — 예·아니오 금지 · 짐작 금지
    assert C1.final_question_why("팀원이 목표를 직접 정하게 해 보신 일이 있습니까?", "Jessica", [], []) == "yn_end"
    assert C1.final_question_why("팀원들은 그 목표를 어떻게 받아들였을 것 같습니까?", "Jessica", [], []) == "q_guess"
    assert C1.final_question_why("팀원들의 목표는 평소에 어떻게 정하십니까?", "Jessica", [], []) is None
    yn = json.dumps({"direction": "맡긴 일을 마감 전에 같이 보는 쪽이었습니다.", "question": "팀원이 목표를 직접 정하게 해 보신 일이 있습니까?"}, ensure_ascii=False)
    ok = json.dumps({"direction": "맡긴 일을 마감 전에 같이 보는 쪽이었습니다.", "question": "팀원들의 목표는 평소에 어떻게 정하십니까?"}, ensure_ascii=False)
    kw = dict(chapter="performance_management", sub_name=SUB, convo=CONVO, fallback_q="사전 질문입니까?", asked_qs=[], sub_names=[SUB], persona_name="Jessica")
    llm, meta = _FakeLLM([yn, ok]), {}
    text, how = asyncio.run(C1.render_final_ask(llm, meta=meta, n_heard=2, **kw))
    assert how == "llm_retry" and text.endswith("평소에 어떻게 정하십니까?") and "같이 보는 쪽이었습니다." in text
    assert C1.FINAL_Q_OPEN_LINE in llm.calls[0]["prompt"] and C1.DIRECTION_S5 in llm.calls[0]["prompt"] and V.S5_NOTES["yn_end"] in llm.calls[1]["prompt"]
    # 들은 일이 적다 — 요약 없이 잘 들었다는 말 + 질문
    llm, meta = _FakeLLM([ok]), {}
    text, how = asyncio.run(C1.render_final_ask(llm, meta=meta, n_heard=1, **kw))
    assert "같이 보는 쪽이었습니다." not in text and text.endswith("평소에 어떻게 정하십니까?") and C1.DIRECTION_S5_SKIP in llm.calls[0]["prompt"]
    assert text.startswith(C1.final_thanks("performance_management", "Jessica")) and meta["direction"] == "none"


def test_p2614_final_receive(monkeypatch):
    _on(monkeypatch)
    f = V.S5_ACKS["formal"]
    # 없다 류 답 — 짧은 한마디(모델을 부르지 않는다)
    llm = _FakeLLM([])
    text, how = asyncio.run(C1.render_final_receive(llm, question="질문?", answer="딱히 떠오르는 일이 없습니다.", persona_name="Jessica", coach_said=[f"{f[0]} 앞의 질문?"]))
    assert text == f[1] and how == "fixed:none" and len(llm.calls) == 0
    # 한 일이 든 답 — 모델이 쓴다. 하지 않은 것을 되짚으면 다시 쓰고, 남으면 종전의 고정 문장((P26-15 3) 짧은 한마디로 바꾸지 않는다)
    ans = "지난달에 팀원 목표를 같이 적어 봤습니다. 그 뒤로 다시 보지는 않았습니다."
    llm = _FakeLLM(["그 뒤로 다시 보지는 않으셨군요.", "팀원 목표를 같이 적어 보셨군요."])
    text, how = asyncio.run(C1.render_final_receive(llm, question="질문?", answer=ans, persona_name="Jessica"))
    assert text.startswith("팀원 목표를 같이 적어 보셨") and "않으셨" not in text and len(llm.calls) == 2 and V.S5_NOTES["recv_lack"] in llm.calls[1]["prompt"]
    assert C1._FINAL_RECV_NONE_S5.strip() in llm.calls[0]["prompt"] + llm.calls[0].get("system_instruction", "")
    llm = _FakeLLM(["그 뒤로 다시 보지는 않으셨군요.", "다시 보지는 못하셨군요."])
    text, how = asyncio.run(C1.render_final_receive(llm, question="질문?", answer=ans, persona_name="Jessica"))
    assert text == C1.FINAL_RECV_FALLBACK["formal"] and how == "fallback:recv_lack"


# ── 8. 시뮬 리더 도구 ─────────────────────────────────────────────────────────────────────────────────────
def test_p2614_sim_leader_does_not_invent():
    import sim_leader as SL
    rule = SL.Leader.NO_INVENT_RULE
    assert SL.Leader.THEN_NONE == "그 뒤로는 따로 없습니다." and SL.Leader.THEN_NONE in rule
    assert "지어서 답하지 않는다" in rule and "항목의 이름이나 그 풀이" in rule and "한 문장으로 짧게 답한다" in rule and "빠뜨리지 않고" in rule
    # 프로필 열쇠 뒤에만 붙는다 — 옛 프로필의 답은 바뀌지 않는다
    src = (ROOT / "tools/sim_leader.py").read_text(encoding="utf-8")
    assert 'self.NO_INVENT_RULE if self.p.get("no_invent") else ""' in src
    prof = ROOT / "tools/sim_profiles"
    low = json.loads((prof / "low_team_lead_s5.json").read_text(encoding="utf-8"))
    assert low.get("no_invent") is True
    others = [p.name for p in prof.glob("*.json") if p.name != "low_team_lead_s5.json" and json.loads(p.read_text(encoding="utf-8")).get("no_invent")]
    assert others == []
