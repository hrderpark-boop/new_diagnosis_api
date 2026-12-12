"""(2026-12-11 P26-15) ③ 마무리 수정 — 5점 척도(FM_SCALE5=1) · Sonnet 경로.

넘김말이 다음 여는 질문을 되풀이하지 않게(지시문 · 내용 낱말 절반 이상 겹치면 뗌 · 리더가 말하지 않은 것을 깐 꼴), 오탐 셋(되짚기 검사는 리더 본인의 행동을
부정으로 받는 꼴만 · 낮추는 요약 검사는 리더를 주어로 한 부정·결핍 서술만 · 없다 류 판별에 '기억이 잘 안 나요'), 짧은 한마디(한 일이 전혀 없는 답에만 ·
'잘'이 겹치지 않게), 깔고 묻는 꼴(현재형으로 다음 번을 까는 꼴 · '그 뒤' 질문 지시), 깨진 꼴 '…것이네요', 닫힌 사유 기록.
스위치가 꺼져 있으면 종전과 같다. LLM 호출 없음.
실행: pytest tests/test_p26_15.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402

SUB = "목표설정 및 공유"
OPEN = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난 분기에 팀 회의 차례를 새로 짰습니다.")]
ACT_Q = "그때 무엇을 하셨습니까?"
NEXT_Q = "서로 말이 끊긴 두 부서를 한자리에 앉히신 일은 언제였습니까?"
BCASE = [("model", "팀원에게 일을 맡길 때 어떻게 하셨습니까?"), ("user", "지난달에 보고서 초안을 막내에게 맡기고 마감 전날 같이 봤습니다.")]
CLOSING = "초안을 막내에게 맡기셨군요."
PLAIN_B = "이번에는 조금 다른 자리의 이야기입니다."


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


def _bridge(replies, case=BCASE, next_q=NEXT_Q, s5=True, **kw):
    llm, meta = _FakeLLM([json.dumps(r, ensure_ascii=False) for r in replies]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, case=case, next_q=next_q, persona_name="Jessica", avoid_frames=([] if s5 else None), **kw))
    return text, how, meta, llm


# ── 꺼짐 = 종전과 같다 ───────────────────────────────────────────────────────────────────────────────────
def test_p2615_off_is_unchanged(monkeypatch):
    _off(monkeypatch)
    # 넘어가는 턴 — 지시문은 종전 그대로, 넘김말이 다음 질문과 겹쳐도 떼지 않는다(겹침 검사는 5점 척도의 것)
    u = C1._bridge_user(BCASE, NEXT_Q, [], [], None, None, None)
    assert C1._BRIDGE_WHY_OLD in u and C1._BRIDGE_WHY_S5 not in u and "bridge 에 말하지 않는다" not in u
    rep = "서로 말이 끊긴 두 부서를 앉히신 일로 가 보면,"
    text, how, meta, llm = _bridge([{"closing": CLOSING, "bridge": rep, "question": NEXT_Q}], s5=False)
    assert text is not None and "두 부서를 앉히신 일로 가 보면" in text and "bridge_drop_s5" not in meta and len(llm.calls) == 1
    # 짧은 한마디 고르기 — 인자를 주지 않으면 종전과 같다
    assert V.pick_ack("Jessica", []) == V.S5_ACKS["formal"][0] and V.pick_ack("Ella", []) == V.S5_ACKS["polite"][0]
    assert C1._head_ack("Jessica", [], "따로 없습니다.", {}, before="조직관리 이야기, 잘 들었습니다.") == ""


# ── 1. 넘김말이 다음 여는 질문을 되풀이하지 않게 ──────────────────────────────────────────────────────────
def test_p2615_bridge_ahead_words():
    q = "자꾸 미뤄지던 일을 끝까지 밀어붙이신 때는 언제였습니까?"
    # 내용 낱말의 절반 이상이 여는 질문에 있다 — 다음 질문을 미리 말했다
    assert C1.bridge_ahead("다음은 자꾸 미뤄지던 일을 밀어붙이신 때입니다.", q) == "repeat"
    assert C1.bridge_ahead("이번에는 끝까지 밀어붙이신 일을 여쭙겠습니다.", q) == "repeat"
    # 건너가는 말뿐인 넘김말 — 건너가는 말에 흔한 낱말은 세지 않는다
    for b in (PLAIN_B, "이제 다른 이야기를 듣고 싶습니다.", "화제를 조금 바꿔 보겠습니다.", "다른 장면으로 넘어가 보겠습니다.", ""):
        assert C1.bridge_ahead(b, q) is None, b
    # 리더가 말하지 않은 일을 리더가 한 일처럼 가리켰다(낱말은 여는 질문과 거의 겹치지 않는다)
    said = ["지난달에 보고서 초안을 막내에게 맡기고 마감 전날 같이 봤습니다."]
    assert C1.bridge_ahead("이제 낡은 절차를 손수 뜯어고치신 쪽의 일을 여쭙겠습니다.", "요즘 늘 하던 대로가 답답해 다르게 해 보신 일은 무엇이었습니까?", said) == "presup"
    # 리더가 말한 일을 가리킨 것은 걸지 않는다 · 리더의 말을 가리키는 꼴(말씀하신 · 들려주신)도
    assert C1.bridge_ahead("초안을 막내에게 맡기신 일과는 다른 자리의 이야기입니다.", q, said) is None
    assert C1.bridge_ahead("방금 말씀하신 일과는 다른 이야기를 듣고 싶습니다.", q, said) is None
    assert C1.BRIDGE_AHEAD_RATIO == 0.5


def test_p2615_bridge_drops_what_repeats_the_opener(monkeypatch):
    _on(monkeypatch)
    # 지시문 — 건너가는 말만. 다음에 무엇을 물을지는 말하지 않는다(문안 보기 없이 방향만)
    u = C1._bridge_user(BCASE, NEXT_Q, [], [], None, None, [])
    assert C1._BRIDGE_WHY_S5 in u and "다음에 무엇을 물을지는 bridge 에 말하지 않는다" in u and "리더가 이미 한 일처럼 가리키지 않는다" in u
    assert "다음에 어떤 일을 물을지만 일상의 말로 알린다" not in u and "묻는 장면을 풀어서 가리킨다" not in u
    assert "?" not in C1._BRIDGE_WHY_S5 and "여쭙" not in C1._BRIDGE_WHY_S5
    for k in ("bridge_settle", "bridge_why", "bridge_topic", "bridge_coach"):
        assert "무엇에 관한 것인지만" not in C1._S5_BRIDGE_NOTES[k] and "어떤 일을 물을지만" not in C1._S5_BRIDGE_NOTES[k]
    # 넘김말이 다음 여는 질문을 되풀이했다 — 다시 쓰게 하지 않고 넘김말만 뗀다(호출은 한 번)
    rep = {"closing": CLOSING, "bridge": "다음은 말이 끊긴 두 부서를 한자리에 앉히신 일입니다."}
    text, how, meta, llm = _bridge([rep])
    assert text == f"{CLOSING} {NEXT_Q}" and how == "llm" and len(llm.calls) == 1 and meta["bridge_drop_s5"] == "bridge_ahead:repeat" and "left" not in meta
    assert meta["frames"] == [] and meta["lead"] == ""      # 뗀 넘김말은 틀 횟수에 세지 않는다
    # 리더가 말하지 않은 것을 깐 넘김말 — 같은 검사로 뗀다
    pre = {"closing": CLOSING, "bridge": "이제 부서 사이를 손수 이어 붙이신 쪽의 일을 여쭙겠습니다."}
    text, how, meta, llm = _bridge([pre])
    assert text == f"{CLOSING} {NEXT_Q}" and meta["bridge_drop_s5"] == "bridge_ahead:presup" and len(llm.calls) == 1
    # 건너가는 말뿐인 넘김말은 그대로 나간다
    text, how, meta, llm = _bridge([{"closing": CLOSING, "bridge": PLAIN_B}])
    assert text == f"{CLOSING} {PLAIN_B} {NEXT_Q}" and "bridge_drop_s5" not in meta
    # 종전의 고정 넘김말 — 턴을 다시 쓰게 하지 않고 넘김말만 뗀다(한마디의 고정 문구는 종전대로 다시 쓰게 한다)
    text, how, meta, llm = _bridge([{"closing": CLOSING, "bridge": "이번에는 다른 일을 여쭙겠습니다."}])
    assert text == f"{CLOSING} {NEXT_Q}" and how == "llm" and len(llm.calls) == 1 and meta["bridge_drop_s5"] == "fixed"
    text, how, meta, llm = _bridge([{"closing": "말씀 잘 들었습니다.", "bridge": PLAIN_B}, {"closing": CLOSING, "bridge": PLAIN_B}])
    assert how == "llm_retry" and meta["rewrite"] == "fixed" and text == f"{CLOSING} {PLAIN_B} {NEXT_Q}"
    # 넘김말에만 진행 상태를 알리는 말이 들었다 — 턴을 다시 쓰게 하지 않고 넘김말만 뗀다. 한마디에 들었으면 종전대로 다시 쓰게 한다
    text, how, meta, llm = _bridge([{"closing": CLOSING, "bridge": "그 이야기는 여기까지 듣겠습니다."}])
    assert text == f"{CLOSING} {NEXT_Q}" and how == "llm" and len(llm.calls) == 1 and meta["bridge_drop_s5"] == "leak" and "rewrite" not in meta
    # 앞 절이 넘김말 자리로 옮겨 온 턴 — 코드가 놓은 문장이라 겹침 검사를 걸지 않는다
    long_q = "서로 말이 끊긴 두 부서를 한자리에 앉혀 같이 일하게 되기까지 리더님이 하신 일은 무엇이었습니까?"
    text, how, meta, llm = _bridge([rep], next_q=long_q, q_lead=C1.Q_LEADS[0])
    assert meta.get("q_lead_moved") == 1 and C1.lead_sentence(C1.Q_LEADS[0], "Jessica") in text and text.endswith(long_q)


# ── 2. 오탐 셋 ───────────────────────────────────────────────────────────────────────────────────────────
def test_p2615_recv_lack_is_only_the_leaders_own_negation(monkeypatch):
    _on(monkeypatch)
    # 리더 본인의 행동을 부정으로 받는 꼴 — 종전대로 건다
    lack = ["따로 들여다보신 적은 없다고 하셨군요.", "하루 늦게 올리셨군요.", "끝까지 챙기지 못하셨군요.", "그 사정은 모르셨군요.", "순서를 미리 정해 두지 않으셨네요.",
            "확인은 따로 못 하셨군요.", "그 뒤로는 안 하셨군요.", "떠오르는 일이 따로 없으시다는 말씀이군요.", "미리 적어 둔 것은 없군요.", "따로 하지 않았다는 말씀이군요."]
    # 팀원의 말·상태를 옮긴 받는 말 · 리더가 내린 판단 · 하지 않았다는 꼴로 한 일을 받은 말 — 걸지 않는다
    fine = ["경비가 줄지 않겠느냐는 물음까지 나왔다고 하셨군요.", "한동안 말수가 없어진 후배에게 먼저 안부를 물으셨군요.", "회의에 못 온 세 명에게 따로 알려 주셨군요.",
            "그 수치로는 손댈 데가 없다고 보셨군요.", "후배들이 따라오지 않았다고 하셨군요.", "미루지 않고 그날 바로 알리셨군요.", "한 사람도 빠짐없이 챙기셨군요.",
            "늦게까지 남아 도우셨군요.", "네, 알겠습니다."]
    assert all(V.recv_lack(x) for x in lack), [x for x in lack if not V.recv_lack(x)]
    assert not any(V.recv_lack(x) for x in fine), [x for x in fine if V.recv_lack(x)]
    # 사례 안 턴 — 팀원의 상태를 옮긴 받는 말은 다시 쓰지 않고 그대로 나간다
    case = OPEN + [("model", ACT_Q), ("user", "한동안 말수가 없어진 후배를 따로 불러 요즘 어떤지 물었습니다.")]
    out = "말수가 없어진 후배에게 안부를 물으셨군요. 그런 자리는 그 뒤로 어떻게 하고 계십니까?"
    llm = _FakeLLM([out])
    text, how, meta = _render(llm, mode="mid", case=case)
    assert text == out and how == "llm" and len(llm.calls) == 1 and "rewrite" not in meta and "ack" not in meta


def test_p2615_direction_low_is_only_negation_or_lack(monkeypatch):
    _on(monkeypatch)
    low = ["이어 가는 장치는 따로 두지 않았습니다.", "리더님은 순서를 정해 두지 않고 그때마다 맞추셨습니다.", "받은 지시를 옮기는 데 그치셨습니다.",
           "미리 정해 둔 순서는 없으셨습니다.", "리더님은 말만으로 일을 넘기셨습니다.", "따로 살피는 모습은 보이지 않았습니다."]
    fine = ["후배의 말수가 줄면 먼저 말을 건넸고, 달라진 것이 있으면 회의에서 그대로 알리셨습니다.", "리더님은 말이 없는 후배에게 먼저 말을 건네셨습니다.",
            "리더님은 미루지 않고 그날 바로 알리셨습니다.", "위에서 내려온 일정을 회의에서 빠짐없이 알리셨습니다.", ""]
    assert all(V.direction_low(x) for x in low), [x for x in low if not V.direction_low(x)]
    assert not any(V.direction_low(x) for x in fine), [x for x in fine if V.direction_low(x)]
    assert C1._direction_why(fine[0], "Jessica", []) is None and C1._direction_why(low[0], "Jessica", []) == "direction_low"


def test_p2615_none_answer_words(monkeypatch):
    _on(monkeypatch)
    none = ["그쪽은 기억이 잘 안 나요.", "잘 모르겠습니다.", "생각이 잘 안 납니다.", "글쎄요, 잘 기억나지 않습니다.", "기억이 별로 안 납니다.", "딱히 떠오르는 일이 없습니다."]
    assert all(V.none_only(x) for x in none), [x for x in none if not V.none_only(x)]
    # 없다는 말과 한 일이 한 문장에 함께 있는 답 — 없다 류 답이 아니다(그 한 일을 받는다)
    mixed = ["기억은 잘 안 나지만 그때 후배를 따로 불러서 얘기했습니다.", "따로 적어 둔 것은 없었고, 그때마다 말로 알렸습니다.",
             "정해 둔 순서는 없습니다. 그래도 마감 전날에는 꼭 같이 봤습니다."]
    assert not any(V.none_only(x) for x in mixed), [x for x in mixed if V.none_only(x)]
    assert V.deed_clause(mixed[0]) and V.deed_clause(mixed[1]) and not V.deed_clause("글쎄요, 딱히 떠오르는 일이 없습니다.")
    assert V.lack_sent("정해 둔 순서는 없습니다.") and not V.lack_sent(mixed[0])


# ── 3. 짧은 한마디 ───────────────────────────────────────────────────────────────────────────────────────
def test_p2615_short_ack_only_when_nothing_was_done(monkeypatch):
    _on(monkeypatch)
    f = V.S5_ACKS["formal"]
    then_q = "그 회의 차례는 요즘 어떻게 짜고 계십니까?"
    # 없다는 말과 한 일이 함께 든 답 — 받는 말은 모델이 쓴다(짧은 한마디 지시문이 아니다)
    mixed = OPEN + [("model", ACT_Q), ("user", "기억은 잘 안 나지만 그때 차례표를 짜서 전날 돌렸습니다.")]
    llm = _FakeLLM([f"차례표를 전날 돌리셨군요. {then_q}"])
    text, how, meta = _render(llm, mode="mid", case=mixed)
    assert text == f"차례표를 전날 돌리셨군요. {then_q}" and "lack" not in meta and "ack" not in meta
    assert V.S5_RECV_NONE_LINES not in llm.calls[0]["system_instruction"]
    # 한 일이 전혀 없는 답 — 짧은 한마디
    none = OPEN + [("model", ACT_Q), ("user", "그건 기억이 잘 안 납니다.")]
    llm = _FakeLLM([then_q])
    text, how, meta = _render(llm, mode="mid", case=none)
    assert text == f"{f[0]} {then_q}" and meta["lack"] == 1 and meta["ack"] == f[0]
    # 넘어가는 턴 — 한 일이 든 답에 모델이 한마디를 비워 냈으면 짧은 한마디를 붙이지 않는다
    case = BCASE[:1] + [("user", "지난달에 보고서 초안을 막내에게 맡겼습니다. 중간에 따로 보지는 않았습니다.")]
    text, how, meta, llm = _bridge([{"closing": "", "bridge": PLAIN_B}], case=case)
    assert text == f"{PLAIN_B} {NEXT_Q}" and "ack_used" not in meta and "ack_why" not in meta
    assert "하나도 없을 때만 closing 을 빈 문자열로 둔다" in C1._BRIDGE_NONE_S5 and "정해 둔 짧은 한마디가 들어간다" not in C1._BRIDGE_NONE_S5
    # 마지막 답이 없다 류면 종전대로 짧은 한마디
    last_none = BCASE + [("model", "그 뒤로는 일을 맡길 때 어떻게 하고 계십니까?"), ("user", "그건 기억이 잘 안 납니다.")]
    text, how, meta, llm = _bridge([{"closing": "기억이 잘 안 나시는군요.", "bridge": PLAIN_B}], case=last_none)
    assert text == f"{f[0]} {PLAIN_B} {NEXT_Q}" and meta["ack_used"] == "none"


def test_p2615_ack_does_not_double_the_thanks(monkeypatch):
    _on(monkeypatch)
    f = V.S5_ACKS["formal"]
    said = [f"{f[0]} 앞의 질문입니까?", f"{f[1]} 그 앞의 질문입니까?"]      # 다음 차례는 '네, 잘 알겠습니다.'
    assert V.pick_ack("Jessica", said) == f[2] and "잘" in f[2]
    thanks = C1.final_thanks("organization_management", "Jessica")
    assert "잘 들었습니다" in thanks
    assert V.pick_ack("Jessica", said, before=thanks) == f[3] and "잘" not in f[3]
    assert V.pick_ack("Ella", [], before="조직관리 이야기, 잘 들었어요.") == V.S5_ACKS["polite"][0]
    # 영역을 닫는 턴 — 없다 류 답 뒤의 한마디와 잘 들었다는 말에 '잘'이 겹치지 않는다
    convo = [("model", "첫 질문입니까?"), ("user", "지난달에 회의 차례를 새로 짰습니다."), ("model", f"{f[0]} 둘째 질문입니까?"), ("user", "그건 따로 없습니다."),
             ("model", f"{f[1]} 셋째 질문입니까?"), ("user", "딱히 떠오르는 일이 없습니다.")]
    llm, meta = _FakeLLM([]), {}
    text, how = asyncio.run(C1.render_area_close(llm, convo=convo, persona_name="Jessica", chapter="organization_management", n_heard=1, meta=meta))
    assert how == "fixed:few" and text == f"{f[3]} {thanks}" and text.count("잘") == 1
    # 마지막 답 받기 — 한 일을 말한 답에는 짧은 한마디만 나가지 않는다(test_p26_14 의 같은 자리)
    ans = "지난달에 팀원 목표를 같이 적어 봤습니다. 그 뒤로 다시 보지는 않았습니다."
    llm = _FakeLLM(["그 뒤로 다시 보지는 않으셨군요.", "다시 보지는 못하셨군요."])
    text, how = asyncio.run(C1.render_final_receive(llm, question="질문?", answer=ans, persona_name="Jessica"))
    assert not V.is_ack(text) and how == "fallback:recv_lack"


# ── 4. 깔고 묻는 꼴 ──────────────────────────────────────────────────────────────────────────────────────
def test_p2615_then_question_does_not_presuppose_a_next_time(monkeypatch):
    _on(monkeypatch)
    presup = ["그 뒤로 마감이 밀린 일이 또 생겼을 때는 후배들에게 어떻게 알리고 계십니까?", "그런 요청이 다시 들어올 때는 어떻게 하고 계십니까?"]
    plain = ["그 뒤로는 그런 일을 어떻게 하고 계십니까?", "그 뒤로 비슷한 다툼이 생기면 어떻게 하고 계십니까?", "그런 일이 또 있었다면 그때는 어떻게 하셨습니까?",
             "그 차례표는 그 뒤로 어떻게 돌리고 계십니까?"]
    assert all(V.then_presup(q) for q in presup) and not any(V.then_presup(q) for q in plain)
    # 지시문 — 리더가 말한 그 일을 가리켜 그 뒤로는 어떻게 하고 있는지. 리더가 말하지 않은 행동을 질문에 넣지 않는다(문안 보기 없이 방향만)
    for lines in (V.S5_THEN_LINES, V.S5_THEN_SHORT_LINES):
        assert "가리키는 말 밖에는 아무것도 더하지 않는다" in lines and "리더가 이 일에서 말하지 않은 행동이나 방법" in lines
        assert "지나간 일로든 지금 일로든" in lines and "조건을 달아 묻는다" in lines and "?" not in lines
    assert "또 생긴다고 깔고" in V.S5_NOTES["then_presup"] and "?" not in V.S5_NOTES["then_presup"]
    # render_s — 현재형으로 다음 번을 깔면 다시 쓴다
    two = OPEN + [("model", ACT_Q), ("user", "차례표를 제가 짜서 회의 전날 돌렸습니다.")]
    recv = "차례표를 회의 전날 돌리셨군요."
    llm = _FakeLLM([f"{recv} 그런 회의가 또 잡혔을 때는 차례를 어떻게 짜고 계십니까?", f"{recv} 그 차례표는 그 뒤로 어떻게 돌리고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=two)
    assert how == "llm_retry" and "then_presup" in meta["rewrite"].split("+") and text.endswith("어떻게 돌리고 계십니까?") and "left" not in meta


# ── 5. 깨진 꼴 · 닫힌 사유 기록 ──────────────────────────────────────────────────────────────────────────
def test_p2615_broken_geosineyo_and_close_reason(monkeypatch):
    _on(monkeypatch)
    broken = ["윗선에 다시 잡아 달라고 청하셨던 것이네요.", "미리 일러 주신 것이군요.", "그날 정한 거네요.", "회의 전에 돌려 두는 것이군요."]
    fine = ["그것이 계기가 됐군요.", "이것이 처음이었군요.", "윗선에 다시 잡아 달라고 청하셨군요.", "그 뒤로는 그런 일을 어떻게 하고 계십니까?"]
    assert all(V.broken_end(x) for x in broken), [x for x in broken if not V.broken_end(x)]
    assert not any(V.broken_end(x) for x in fine), [x for x in fine if V.broken_end(x)]
    # 사례 안 턴 — 받는 말의 깨진 꼴은 받는 말만 다시 쓴다
    two = OPEN + [("model", ACT_Q), ("user", "차례표를 제가 짜서 회의 전날 돌렸습니다.")]
    q = "그 차례표는 그 뒤로 어떻게 돌리고 계십니까?"
    llm = _FakeLLM([f"차례표를 전날 돌리셨던 것이네요. {q}", "차례표를 전날 돌리셨군요."])
    text, how, meta = _render(llm, mode="mid", case=two)
    assert text == f"차례표를 전날 돌리셨군요. {q}" and "broken_end" in meta["rewrite"] and meta.get("rewrite_recv") == 1
    # 닫힌 사유 — '그 뒤' 답이 없어 닫은 사례는 사례 원장에 close_why 로 적힌다(상태 값은 그대로)
    ep = {"kind": "episode", "idx": 2, "status": "open"}
    V.note_shown(ep, {"shown": [], "then_none": 1, "close_reason": "shown:then_none"})
    assert ep["close_why"] == "then_none" and ep["status"] == "open" and "v2_shown" not in ep
    ep2 = {"kind": "episode", "idx": 3}
    V.note_shown(ep2, {"shown": [], "close_reason": "shown:all_asked"})
    assert "close_why" not in ep2
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert '_tm["close_why"] = ep.get("close_why")' in src
    chk = (ROOT / "tools/regression_check.py").read_text(encoding="utf-8")
    assert chk.count("'그 뒤' 답 없음") >= 2 and "then_none" in (ROOT / "tools/sim_leader.py").read_text(encoding="utf-8")
