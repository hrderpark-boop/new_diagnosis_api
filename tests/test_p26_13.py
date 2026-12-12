"""(2026-12-11 P26-13) ③ 대화 단계 마무리 수정 — 5점 척도(FM_SCALE5=1) · Sonnet 경로.

높임('-시-'는 리더가 한 일에만 · 리더를 규정하는 받는 말), 주어 어긋남(사례 안의 받는 말 · 넘어가는 턴의 한마디 · '직접'), 짧은 사례의 '그 뒤' 질문
(그 건·그 사람으로 좁히지 않는다 · 여는 답에 '그 뒤'가 있으면 차례에서 가장 아래의 빈 것 / 넓어진 데서 리더가 직접 한 일), '그 뒤' 답만 있는 짧은 사례의 결과 칸,
'하나만 더'의 대상(강한 근거가 잡힌 하위역량은 고르지 않는다 · 60자), 그 밖(값 매김 · 뜻이 통하지 않는 꼴 · 두 턴 앞 답까지 · 두 물음 · 넘김말의 역량 이름 ·
영역 마무리 문구 · 앞 절 옮기기 · '그다음에 같은 일' 틀), 시뮬 리더 결함 둘. 스위치가 꺼져 있으면 종전과 같다. LLM 호출 없음.
실행: pytest tests/test_p26_13.py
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
def test_p2613_off_keeps_the_old_path(monkeypatch):
    _off(monkeypatch)
    assert "충분히 들었습니다" in C1.final_thanks("self_management", "Jessica") and "충분히 들었어요" in C1.final_thanks("self_management", "Ella")
    long_q = "지난 한 해 동안 팀에서 새로 맡게 된 일 가운데 리더님이 처음부터 끝까지 직접 챙기셨던 일은 어떤 것이었습니까?"
    assert V.q_long(long_q) and C1.final_question_why(long_q, "Jessica", [], []) is None      # 60자 검사는 5점 척도에서만
    assert C1.lead_open(C1.Q_LEADS[0], long_q, "Jessica") == f"{C1.Q_LEADS[0]} {long_q}" and not C1.lead_moves(C1.Q_LEADS[0], long_q)
    # '하나만 더'의 대상 — 넘기지 않으면 종전 차례(사례 없음으로 둔 것이 먼저)
    store = {"no_case_subs": {"ch": ["나"]}, "covered": {"ch": {"가": [{"episode": 1, "strength": "strong"}]}},
             "episodes": {"ch": [{"opener_sub": "가", "leader_turns": 1}, {"opener_sub": "나", "leader_turns": 1}, {"opener_sub": "다", "leader_turns": 4}]}}
    assert B.weakest_sub(store, "ch", ["가", "나", "다"]) == "나"
    assert B.weakest_sub({"episodes": {"ch": [{"opener_sub": "가", "leader_turns": 1}, {"opener_sub": "나", "leader_turns": 3}]},
                          "covered": {"ch": {"가": [{"episode": 1, "strength": "strong"}]}}}, "ch", ["가", "나"]) == "가"
    # 사례 중간 턴의 지시문에 5점 척도의 줄이 없다
    sy = V.build_system_s("mid", "Jessica", single_tail=True, plan="none", hard=False)
    for line in (V.S5_HON_LINE, V.S5_THEN_SHORT_LINES.split(V._S5_THEN_SLOT)[0], V.S5_TAIL_OWN_LINE, V.S5_SHOWN_LINE):
        assert line not in sy
    assert V.build_user_s("mid", chapter="performance_management", sub_name=SUB, case=OPEN).count("앞의 답을 다시 읽을 차례") == 0


# ── 1. 높임 ───────────────────────────────────────────────────────────────────────────────────────────────
def test_p2613_honorific_only_for_the_leader():
    bad = ["그 한 문장에 맞춰 과제를 세 가지로 나누는 방식은 어떻게 정해지셨습니까?",      # 사물이 주어일 수밖에 없는 말
           "팀원들이 표를 먼저 그어 보고 서로 조정하신다고 하시네요.",                        # 높임을 붙인 말을 다시 전하는 꼴
           "절차서로 정리하셨고 다른 본부들도 따라 쓰고 계시는군요.",                          # 리더가 아닌 주어 + 같은 절의 풀이말
           "팀원들이 스스로 조정하고 계시군요.", "그 방식은 지금 어떻게 이어지고 계십니까?", "팀이 지금 그 방식을 따르고 계시군요.",
           "그 뒤로 팀원들이 그 표를 어떻게 쓰고 계십니까?"]
    good = ["팀원들이 낸 의견을 직접 정리하셨군요.", "팀원들이 먼저 긋고, 리더님이 마지막에 맞추셨군요.", "그 기준은 어떻게 정하셨습니까?",
            "팀원들이 표를 먼저 긋고 서로 조정하고 있군요.", "다른 본부들도 그 절차서를 따라 쓰고 있군요.", "회의에서 공문을 그대로 읽으셨군요.",
            "팀원들에게 여섯 개씩 나눠 맡기셨군요.", "팀원이 걱정을 말해서 십 분쯤 들어 주셨군요.", "기준이 없어 새로 만드셨군요.",
            "팀원들이 의견을 내도록 하셨군요.", "인사팀에서 자료를 받으셨군요.", "팀원들도 챙기셨군요.", "그 뒤로 팀에서는 어떻게 하고 계십니까?",
            "일정이 밀려서 직접 조정하셨군요.", "그 뒤로 팀원들은 과정 구성을 어떻게 다루고 있습니까?"]
    assert all(V.hon_other(x) for x in bad), [x for x in bad if not V.hon_other(x)]
    assert not any(V.hon_other(x) for x in good), [x for x in good if V.hon_other(x)]
    # 리더를 어떤 사람·어떤 팀이라고 규정하는 받는 말
    assert V.recv_define("그 한 문장을 새 과정 열 때 기준으로 삼으시는 팀이시네요.") and V.recv_define("예산과 강사 선정까지 넘기시는 분이시네요.")
    assert not V.recv_define("예산과 강사 선정까지 넘기셨군요.") and not V.recv_define("그 팀이 먼저 연락해 왔군요.")
    # 지시문 — 공통 줄과 받는 말 줄(문안 보기 없이 원칙만)
    assert V.S5_HON_LINE in V.S_COMMON_S5 and "규정하는 말로 받지 않는다" in V.S5_RECV_SUBJECT_LINE and "높임 없이 받는다" in V.S5_RECV_SUBJECT_LINE
    for lines in (V.S5_RECV_PLAIN_LINES, V.S5_RECV_HARD_LINES, V.S5_RECV_AGAIN_LINES):
        assert V.S5_RECV_SUBJECT_LINE in lines


def test_p2613_render_s_honorific_and_define(monkeypatch):
    _on(monkeypatch)
    two = OPEN + [("model", "그때 무엇을 하셨습니까?"), ("user", "차례표를 제가 짜서 회의 전날 돌렸습니다.")]
    # 받는 말이 리더를 규정 → 받는 말만 다시 쓴다(질문은 처음 것 그대로)
    llm = _FakeLLM(["차례표를 미리 돌리시는 분이시네요. 그 차례표는 요즘 어떻게 돌리고 계십니까?", "차례표를 회의 전날 돌리셨군요."])
    text, how, meta = _render(llm, mode="mid", case=two)
    assert how == "llm_retry" and "recv_define" in meta["rewrite"].split("+") and meta.get("rewrite_recv") == 1      # (P26-14 7) '분이시네요'는 이름씨 + 이시네요에도 걸린다
    assert text == "차례표를 회의 전날 돌리셨군요. 그 차례표는 요즘 어떻게 돌리고 계십니까?" and V.S5_NOTES["recv_define"] in llm.calls[1]["prompt"]
    # 질문에 높임 어긋남 → 통째로 다시 쓰고, 그래도 남으면 한 번 더(세 번째)
    llm = _FakeLLM(["차례표를 회의 전날 돌리셨군요. 그 회의 뒤로 차례표는 어떻게 쓰이고 계십니까?",
                    "차례표를 회의 전날 돌리셨군요. 그 회의 뒤로 차례표는 어떻게 쓰이고 계십니까?",
                    "차례표를 회의 전날 돌리셨군요. 그 회의 뒤로 차례표는 어떻게 쓰이고 있습니까?"])
    text, how, meta = _render(llm, mode="mid", case=two)
    assert len(llm.calls) == 3 and meta["rewrite"] == "hon_other" and meta["rewrite2"] == "hon_other" and text.endswith("쓰이고 있습니까?")
    # 다시 쓴 받는 말에도 남으면 받는 말을 뗀다
    llm = _FakeLLM(["차례표를 미리 돌리시는 분이시네요. 그 차례표는 요즘 어떻게 돌리고 계십니까?", "회의를 미리 챙기시는 팀이시네요."])
    text, how, meta = _render(llm, mode="mid", case=two)
    assert text == "그 차례표는 요즘 어떻게 돌리고 계십니까?" and "recv_define" in meta["s5_recv_drop"]


# ── 2. 주어 어긋남 ────────────────────────────────────────────────────────────────────────────────────────
def test_p2613_subject_in_case_receive_and_direct(monkeypatch):
    _on(monkeypatch)
    ans = "달마다 팀원들이 남은 건수를 세어 표에 적습니다."
    assert V.recv_direct("달마다 남은 건수를 직접 세고 계시군요.", ans)
    assert not V.recv_direct("달마다 남은 건수를 직접 세고 계시군요.", "달마다 제가 남은 건수를 세어 표에 적습니다. 팀원들이 그 표를 봅니다.")
    assert not V.recv_direct("팀원들이 남은 건수를 세는군요.", ans)
    kw = dict(stage="ladder", leader_texts=[ans], case_qs=[], then_qs=[], recv_again=False)
    assert "recv_subj" in V.s5_issues("달마다 남은 건수를 표에 적고 계시군요. 그 표는 처음에 누가 어떻게 만들었습니까?", **kw)      # 사례 안의 받는 말에도 건다
    assert "recv_subj" not in V.s5_issues("달마다 팀원들이 남은 건수를 세는군요. 그 표는 처음에 누가 어떻게 만들었습니까?", **kw)
    # 넘어가는 턴의 한마디 — 지시문과 검사
    u = C1._bridge_user([("model", "질문?"), ("user", ans)], "다음에 물을 것입니까?", [], [], None, None, [])
    assert "그 사람을 주어로 두고 높임 없이 맺는다" in u and "그 일이 주어인 꼴로 맺는다" in u and "규정하는 말로 맺지 않는다" in u
    o = {"closing": "달마다 남은 건수를 직접 세고 계시군요.", "bridge": "", "question": "다음 질문입니까?"}
    assert "recv_subj" in C1.bridge_issues_s5(o, leader_texts=[ans], next_q="다음 질문입니까?", avoid_frames=[])


# ── 3. 짧은 사례의 '그 뒤' 질문 ───────────────────────────────────────────────────────────────────────────
def test_p2613_short_then_is_not_narrowed_to_the_one_case(monkeypatch):
    _on(monkeypatch)
    one = ["그 조로 맡긴 과정은 그 뒤로 어떻게 진행됐습니까?", "그 계획 뒤로 팀원에게 무엇이 달라졌습니까?", "그 팀원은 그 뒤로 어떻게 달라졌습니까?",
           "그 일 뒤로 그 팀원과의 면담은 어떻게 이어졌습니까?"]
    wide = ["그 일 뒤로 팀원들에게 일을 맡길 때는 어떻게 하십니까?", "그 뒤로 그런 일이 생기면 팀에서는 어떻게 합니까?", "요즘은 그런 요청이 오면 어떻게 하십니까?",
            "그 팀원이 이유를 알려 달라고 한 뒤로 결정이 바뀔 때 어떻게 하십니까?"]
    assert all(V.then_one(q) for q in one) and not any(V.then_one(q) for q in wide)
    kw = dict(stage="then", leader_texts=["조를 짜서 과정을 맡겼습니다."], case_qs=[], then_qs=[], recv_again=False)
    assert "then_one" in V.s5_issues(one[0], short=True, **kw) and "then_one" in V.s5_issues(one[0], short=False, **kw)      # (P26-14 2) 깊은 사례에도 건다
    assert "then_one" not in V.s5_issues("그 과정은 결과가 어떻게 됐습니까?", short=True, exec_then=True, **kw)      # 실행력만 그 건의 마무리
    # 지시문 — 짧은 사례의 꼬리 질문은 좁히지 않는 줄, 깊은 사례는 종전 줄
    sy = lambda **k: V.build_system_s("mid", "Jessica", sub_name=SUB, plan="none", hard=False, s5_ctx={"stage": "then", "items": []}, **k)      # noqa: E731
    short_head, deep_head = V.S5_THEN_SHORT_LINES.split(V._S5_THEN_SLOT)[0], V.S5_THEN_LINES.split(V._S5_THEN_SLOT)[0]
    assert short_head in sy(single_tail=True) and deep_head not in sy(single_tail=True) and deep_head in sy() and short_head not in sy()
    assert "?" not in V.S5_THEN_SHORT_LINES      # 문안 보기 없이 방향만
    ex = V.build_system_s("mid", "Jessica", sub_name="실행력", plan="none", hard=False, single_tail=True, s5_ctx={"stage": "then", "items": []})
    assert V.S5_THEN_EXEC_LINES in ex and short_head not in ex and "결과가 어떻게 됐는지만" in V.S5_THEN_EXEC_LINES
    # render_s — 좁힌 질문은 다시 쓴다. 짧은 사례에서는 두 틀이 모두 닫히면 닫지 않는다
    llm = _FakeLLM(["회의 차례를 새로 짜셨군요. 그 회의는 그 뒤로 어떻게 진행됐습니까?", "회의 차례를 새로 짜셨군요. 요즘은 팀 회의 차례를 어떻게 정하고 있습니까?"])
    text, how, meta = _render(llm, mode="mid", case=OPEN, single_tail=True,
                              then_area=["요즘은 어떻게 하고 계십니까?", "올해는 어떻게 하고 계십니까?", "그다음에 그런 일이 생겼을 때는 어떻게 하셨습니까?"])
    assert meta["stage"] == "then" and meta["rewrite"] == "then_one" and V.S5_NOTES["then_one"] in llm.calls[1]["prompt"] and text.endswith("정하고 있습니까?")
    assert short_head in llm.calls[0]["system_instruction"]
    # '그다음에 같은 일' 꼴은 '그다음' 틀로 센다
    for q in ("같은 방 예약 문제는 어떻게 다뤄졌습니까?", "비슷한 사정을 가진 팀원을 대할 때는 어떻게 하십니까?", "같은 사안이 다시 올 때는 어떻게 하십니까?"):
        assert V.then_kind(q) == "그다음" and not V.then_miss(q)


def test_p2613_tail_with_then_in_the_opening(monkeypatch):
    _on(monkeypatch)
    # 여는 답에 '그 뒤'가 있고 팀 밖을 말했다(누가 넓혔는지는 없다) → 넓어진 데서 리더가 직접 한 일
    own = [("model", "여는 질문?"), ("user", "작년에 접수 절차를 절차서로 정리했습니다. 지금은 다른 본부들도 그 절차서를 따라 씁니다.")]
    llm = _FakeLLM(["작년에 절차서를 만드셨군요. 다른 본부들이 그 절차서를 쓰게 된 데서 리더님은 무엇을 하셨습니까?"])
    text, how, meta = _render(llm, mode="mid", case=own, single_tail=True, sub_name="업무 개선 관리(표준화)", chapter="work_management")
    sy = llm.calls[0]["system_instruction"]
    assert how == "llm" and meta["stage"] == "tail" and meta["tail_as"] == "own" and meta["plan"] == "own"
    assert V.S5_TAIL_OWN_LINE in sy and V.SINGLE_TAIL_LINE in sy and V.S5_TAIL_LEVELS_LINE not in sy and V.S5_PICK_HEAD not in sy
    assert "2.0~4.0 기준" not in llm.calls[0]["prompt"]
    # 팀 밖을 말하지 않았다 → 차례에서 가장 아래의 빈 것(출력은 JSON, 고른 것은 사례 원장에 적힌다)
    led = [("model", "여는 질문?"), ("user", "지난 분기에 회의 차례를 새로 짰습니다. 지금도 그 차례로 회의를 합니다.")]
    llm = _FakeLLM([_j([], 1, "회의 차례를 새로 짜셨군요.", "그 차례는 처음에 누가 어떻게 정했습니까?")])
    text, how, meta = _render(llm, mode="mid", case=led, single_tail=True)
    sy = llm.calls[0]["system_instruction"]
    assert how == "llm" and meta["stage"] == "tail" and meta["tail_as"] == "ladder" and meta["aim"] == "a_origin" and meta["aim_of"] == 3
    assert V.S5_PICK_HEAD in sy and V.SINGLE_TAIL_LINE in sy and V.S5_LADDER_OUT_ELSE["act"] in sy and V.S5_LADDER_OUT_ELSE["close"] not in sy
    assert text == "회의 차례를 새로 짜셨군요. 그 차례는 처음에 누가 어떻게 정했습니까?"
    ep = {}
    V.note_asked(ep, text, meta)
    assert ep["v2_asked"] == ["a_origin"]
    # 실행력은 P26-9 조립 그대로
    llm = _FakeLLM(["회의 차례를 새로 짜셨군요. 그 일은 결국 어떻게 마무리됐습니까?"])
    text, how, meta = _render(llm, mode="mid", case=led, single_tail=True, sub_name="실행력")
    assert meta["stage"] == "tail" and "tail_as" not in meta and V.S5_PICK_HEAD not in llm.calls[0]["system_instruction"]


# ── 4. '그 뒤' 답만 있는 짧은 사례 ────────────────────────────────────────────────────────────────────────
def test_p2613_then_answer_counts_as_result(monkeypatch):
    _on(monkeypatch)
    ep = {"then_q": "요즘은 그런 요청이 오면 어떻게 하십니까?"}
    assert V.then_result(ep, "올해는 팀원들이 짝을 먼저 정해 옵니다. 영업본부와도 그렇게 합니다.") == "올해는 팀원들이 짝을 먼저 정해 옵니다."
    for none in ("그 일 말고 따로 떠오르는 일은 없습니다.", "팀에 따로 정해 놓은 방식은 없습니다.", "그때 한 번뿐입니다.", "잘 모르겠습니다.", "기억나지 않습니다."):
        assert V.then_result(ep, none) is None, none
    assert V.then_result({}, "올해는 팀원들이 짝을 먼저 정해 옵니다.") is None                      # '그 뒤'를 묻지 않은 사례
    assert V.then_result({"v2_asked": ["a_team"]}, "올해는 팀원들이 짝을 먼저 정해 옵니다.")        # 차례에서 고른 꼬리 질문이 팀의 지금을 물었다
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert src.count("_then_result_fill(_ep)") == 2 and "if not _cv2.s5_on() or _bei.filled_slots(ep_t):" in src


# ── 5. '하나만 더'의 대상 ─────────────────────────────────────────────────────────────────────────────────
def test_p2613_final_ask_target_and_length(monkeypatch):
    _on(monkeypatch)
    subs = ["가", "나", "다", "라"]
    store = {"no_case_subs": {"ch": ["가"]},
             "covered": {"ch": {"가": [{"episode": 1, "strength": "strong"}], "나": [{"episode": 2, "strength": "strong"}]}},
             "weak": {"ch": {"다": [2]}},
             "episodes": {"ch": [{"opener_sub": "가", "leader_turns": 1}, {"opener_sub": "나", "leader_turns": 2}, {"opener_sub": "다", "leader_turns": 4},
                                 {"opener_sub": "라", "leader_turns": 2}]}}
    assert B.weakest_sub(store, "ch", subs, skip_strong=True) == "라"      # 강한 근거가 잡힌 가·나는 고르지 않고, 남은 것 가운데 리더 턴이 적은 것
    store["covered"]["ch"].update({"다": [{"episode": 3, "strength": "strong"}], "라": [{"episode": 4, "strength": "strong"}]})
    assert B.weakest_sub(store, "ch", subs, skip_strong=True) is None      # 모두 잡혔으면 묻지 않는다
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert "skip_strong=_cv2.s5_on()" in src
    long_q = "지난 한 해 동안 팀에서 새로 맡게 된 일 가운데 리더님이 처음부터 끝까지 직접 챙기셨던 일은 어떤 것이었습니까?"
    assert C1.final_question_why(long_q, "Jessica", [], []) == "q_long" and C1.final_question_why("요즘 스스로 챙기는 일은 무엇입니까?", "Jessica", [], []) is None
    # 다시 쓰기 메모와 지시문의 길이 줄
    o1 = json.dumps({"direction": "맡은 일을 끝까지 챙기는 방향이 이어졌습니다.", "question": long_q}, ensure_ascii=False)
    o2 = json.dumps({"direction": "맡은 일을 끝까지 챙기는 방향이 이어졌습니다.", "question": "요즘 스스로 챙기는 일은 무엇입니까?"}, ensure_ascii=False)
    llm, meta = _FakeLLM([o1, o2]), {}
    text, how = asyncio.run(C1.render_final_ask(llm, chapter="self_management", sub_name="자기인식", convo=OPEN, fallback_q="사전 질문입니까?", asked_qs=[],
                                                sub_names=["자기인식"], persona_name="Jessica", meta=meta))
    assert how == "llm_retry" and text.endswith("요즘 스스로 챙기는 일은 무엇입니까?") and C1.FINAL_Q_SHORT_LINE in llm.calls[0]["prompt"]
    assert V.S5_NOTES["q_long"] in llm.calls[1]["prompt"] and "잘 들었습니다" in text and "충분히" not in text


# ── 6. 그 밖 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_p2613_verdict_sense_two_asks(monkeypatch):
    _on(monkeypatch)
    assert V.s5_verdict("수료 한 명당 비용으로 견주셨다니 기준이 분명하셨습니다.") and not V.s5_verdict("기준을 분명히 하셨군요.")
    assert V.q_sense("그 과정은 당초 목표했던 대로 어떻게 마무리되었습니까?") and V.q_sense("같은 방식으로 다시 따져 본 일은 어떻게 되었습니까?")
    assert not V.q_sense("그 과정은 결과가 어떻게 됐습니까?") and not V.q_sense("그 일은 그 뒤로 어떻게 되었습니까?")
    assert V.two_asks_s5("그분들께 어떻게 연락하셨고, 처음 무슨 말을 건네셨습니까?") and V.two_asks_s5("어느 과정을 늦출지, 누구를 옮길지 어떻게 정하셨습니까?")
    for ok in ("처음에 누가 어떻게 정하셨습니까?", "무엇을 할지 어떻게 정하셨습니까?", "그 일 뒤로 팀에서는 어떻게 하고 있습니까?"):
        assert not V.two_asks_s5(ok), ok
    kw = dict(stage="ladder", leader_texts=["두 과정을 합쳤습니다."], case_qs=[], then_qs=[], recv_again=False)
    iss = V.s5_issues("수료 비용으로 견주셨다니 기준이 분명하셨습니다. 그분들께 어떻게 연락하셨고, 처음 무슨 말을 건네셨습니까?", **kw)
    assert "recv_eval" in iss and "two_asks" in iss and "hon_other" in iss      # '기준이 분명하셨습니다'는 값 매김이면서 사물에 붙은 높임
    assert "q_sense" in V.s5_issues("두 과정을 합치셨군요. 그 과정은 계획대로 어떻게 마무리되었습니까?", **{**kw, "stage": "then", "exec_then": True})
    # 한 턴 두 물음은 한 번 다시 쓴다(남으면 기록만)
    three = OPEN + [("model", "그때 무엇을 하셨습니까?"), ("user", "차례표를 제가 짰습니다."), ("model", "그 뒤로 무엇이 달라졌습니까?"), ("user", "회의가 짧아졌습니다.")]
    llm = _FakeLLM([_j([], 1, "회의가 짧아졌군요.", "그 차례는 누구와 어떻게 정하셨고, 처음에 무엇을 넣으셨습니까?"),
                    _j([], 1, "회의가 짧아졌군요.", "그 차례는 처음에 누가 어떻게 정했습니까?")])
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then"])
    assert how == "llm_retry" and meta["rewrite"] == "two_asks" and V.S5_NOTES["two_asks"] in llm.calls[1]["prompt"] and "two_asks" not in meta.get("left", "")


def test_p2613_shown_looks_two_answers_back(monkeypatch):
    _on(monkeypatch)
    items = V.s5_items(SUB, "none", {"then"})
    assert [k for k, _ in items][:1] == ["a_origin"]
    texts = ["지난 분기에 회의 차례를 새로 짰습니다.", "전 분기에 가장 오래 걸린 안건 셋을 기준으로 삼았습니다.", "회의가 짧아졌습니다."]
    assert V.shown_hint(items, texts) == [1] and V.shown_hint(items, texts[-1:]) == [] and V.shown_hint(items, [texts[0], texts[2]]) == []
    assert V.shown_hint_block([1]).startswith(V.S5_SHOWN_HINT_HEAD) and V.shown_hint_block([]) == ""
    assert "두 턴 앞의 답까지" in V.S5_SHOWN_LINE
    case = [("model", "여는 질문?"), ("user", texts[0]), ("model", "그때 무엇을 보고 정하셨습니까?"), ("user", texts[1]),
            ("model", "그 뒤로 무엇이 달라졌습니까?"), ("user", texts[2])]
    llm = _FakeLLM([_j([1], 2, "회의가 짧아졌군요.", "그 차례를 그 뒤에 또 쓴 일은 어떤 것이었습니까?")])
    text, how, meta = _render(llm, mode="mid", case=case, asked=["then"])
    assert V.S5_SHOWN_HINT_HEAD in llm.calls[0]["prompt"] and "- 차례 1번" in llm.calls[0]["prompt"]
    assert meta["shown"] == ["a_origin"] and meta["aim"] == "a_again"      # 두 턴 앞 답에 있던 것 — 드러난 것으로 받아들인다
    # 앞의 답에 없으면 알리지 않는다
    llm = _FakeLLM([_j([], 1, "회의가 짧아졌군요.", "그 차례는 처음에 누가 어떻게 정했습니까?")])
    _render(llm, mode="mid", case=[(r, ("차례표를 돌렸습니다." if t == texts[1] else t)) for r, t in case], asked=["then"])
    assert V.S5_SHOWN_HINT_HEAD not in llm.calls[0]["prompt"]


BCASE = [("model", "분기 목표를 정할 때 어떻게 하셨습니까?"),
         ("user", "분기 첫 주에 제가 본부 목표 두 가지를 화면에 띄워 두고 팀원들과 빈 곳을 같이 봅니다.")]
NEXT_Q = "맡은 일을 끝까지 밀고 가야 했던 때는 언제였습니까?"


def _bridge(replies, next_q=NEXT_Q, **kw):
    llm, meta = _FakeLLM([json.dumps(r, ensure_ascii=False) for r in replies]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, case=BCASE, next_q=next_q, persona_name="Jessica", avoid_frames=[], **kw))
    return text, how, meta, llm


def test_p2613_bridge_does_not_name_the_topic(monkeypatch):
    _on(monkeypatch)
    assert C1.bridge_topic("추진력에 관한 일을 여쭙고 싶습니다.") == ["추진력"] and C1.bridge_topic("위임 쪽으로 넘어가겠습니다.") == ["위임"]
    assert C1.bridge_topic("피드백 이야기를 이어서 듣겠습니다.", ["그때 피드백을 따로 했습니다."]) == []      # 리더가 쓴 낱말
    assert C1.bridge_topic("일을 끝까지 밀고 간 때를 여쭙겠습니다.") == []
    u = C1._bridge_user(BCASE, NEXT_Q, [], [], None, None, [])
    assert "역량이나 주제에 이름을 붙여 부르지 않는다" in u and "다음 물음이 무엇에 관한 것인지만 알린다" not in u
    good = {"closing": "본부 목표를 화면에 띄워 두셨군요.", "bridge": "이번에는 조금 다른 자리의 이야기입니다."}      # (P26-15 1) 다음 질문의 내용을 미리 말하지 않는 넘김말
    bad = {"closing": "본부 목표를 화면에 띄워 두셨군요.", "bridge": "추진력에 관한 일을 여쭙고 싶습니다."}
    text, how, meta, llm = _bridge([bad, good])
    assert how == "llm_retry" and meta["rewrite"] == "bridge_topic" and C1._S5_BRIDGE_NOTES["bridge_topic"] in llm.calls[1]["prompt"] and "추진력" not in text
    text, how, meta, llm = _bridge([bad, bad])      # 다시 써도 남으면 넘김말을 뗀다
    assert text == f"본부 목표를 화면에 띄워 두셨군요. {NEXT_Q}" and "bridge_topic" in str(meta["bridge_drop_s5"]) and "left" not in meta
    # 한마디의 높임·규정·값 매김 — 다시 쓰고, 남으면 한마디를 뗀다
    for closing, key in (("본부 목표를 띄워 두시는 분이시네요.", "recv_define"), ("팀원들이 초안을 먼저 쓰고 계시군요.", "hon_other")):
        b = {"closing": closing, "bridge": "이번에는 조금 다른 자리의 이야기입니다."}
        text, how, meta, llm = _bridge([b, b])
        assert key in meta["rewrite"] and text == f"이번에는 조금 다른 자리의 이야기입니다. {NEXT_Q}" and key in str(meta["closing_drop_s5"]), (key, text, meta)
    o = {"closing": "기준이 분명하셨습니다.", "bridge": "", "question": NEXT_Q}
    assert "recv_eval" in C1.bridge_issues_s5(o, leader_texts=[BCASE[1][1]], next_q=NEXT_Q, avoid_frames=[])


def test_p2613_lead_moves_into_the_bridge_sentence(monkeypatch):
    _on(monkeypatch)
    good = {"closing": "본부 목표를 화면에 띄워 두셨군요.", "bridge": "이번에는 조금 다른 자리의 이야기입니다."}      # (P26-15 1) 다음 질문의 내용을 미리 말하지 않는 넘김말
    short_q = "요즘 새로 맡은 일은 무엇입니까?"
    long_q = "팀원 한 사람의 성장을 위해 따로 시간을 내어 챙기신 일이 있다면 어떤 일이었습니까?"
    assert not C1.lead_moves(C1.Q_LEADS[0], short_q) and C1.lead_moves(C1.Q_LEADS[0], long_q) and not C1.lead_moves(None, long_q)
    # 60자 안 — 종전대로 질문 앞에 붙는다
    text, how, meta, llm = _bridge([good], next_q=short_q, q_lead=C1.Q_LEADS[0])
    assert text.endswith(f"{C1.Q_LEADS[0]} {short_q}") and "q_lead_moved" not in meta and good["bridge"] in text
    # 60자를 넘는다 — 앞 절은 넘김말 자리의 문장으로, 질문은 사전 문안 그대로
    for i, lead in enumerate(C1.Q_LEADS):
        text, how, meta, llm = _bridge([good], next_q=long_q, q_lead=lead)
        assert text == f"{good['closing']} {C1.Q_LEAD_SENTENCES['formal'][i]} {long_q}" and meta["q_lead_moved"] == 1 and meta["question"] == long_q
    assert C1.lead_sentence(C1.Q_LEADS[1], "Ella") == C1.Q_LEAD_SENTENCES["polite"][1]
    assert C1.lead_open(C1.Q_LEADS[2], long_q, "Jessica") == f"{C1.Q_LEAD_SENTENCES['formal'][2]} {long_q}"
    assert C1.lead_open(C1.Q_LEADS[2], short_q, "Jessica") == f"{C1.Q_LEADS[2]} {short_q}"
    # 시뮬 리더가 '다른 일을 청한 턴'으로 알아보는 꼴이 그대로다
    import sim_leader as SL
    for reg in ("formal", "polite"):
        assert all(SL.Leader._LEAD_RE.search(x) for x in C1.Q_LEAD_SENTENCES[reg])
    # 영역 마무리 문구
    assert C1.final_thanks("self_management", "Jessica") == "자기관리까지 이야기를 잘 들었습니다." and "충분히" not in C1.final_thanks("self_management", "Ella")


# ── 7. 시뮬 리더 ──────────────────────────────────────────────────────────────────────────────────────────
def test_p2613_sim_leader_two_fixes():
    import sim_leader as SL
    assert "주어를 팀원이나 다른 사람으로 바꾸지 않고" in SL.Leader.SELF_RULE and "남의 제안이나 의견처럼 줄여 말하지 않는다" in SL.Leader.SELF_RULE
    assert "[다시 꺼내는 일]에서만 고른다" in SL.Leader.BRIEF_POINT_RULE

    class _Svc:
        def __init__(self):
            self.calls = []

        async def _generate_with_retry(self, **kw):
            self.calls.append(kw)
            return "아까 말씀드린 계산표 일에서요, 팀 회의에서 제가 설명했습니다."

    ep = {"id": "e1", "chapter": "work_management", "subs": ["자원 및 시간관리"], "opening": "작년에 과정별 계산표를 만들어 두 과정을 합쳤습니다.",
          "action": "팀 회의에서 그 계산표를 설명하고 분기마다 같이 채워 보자고 했습니다."}
    prof = {"brief_ref": True, "episodes": [ep], "persona": {"role": "교육팀 팀장입니다.", "members": ["가", "나"], "style": "짧게 말한다."}}
    for brief in (True, False):
        ld = SL.Leader({**prof, "brief_ref": brief}, stub=False, provider="claude")
        ld._svc, ld.current = _Svc(), ep
        ld.history = [("model", "강의장 예약은 어떻게 하셨습니까?"), ("user", "예약 대장을 만들었습니다.")]
        asyncio.run(ld._llm("action", ep["action"], "이번에는 다른 일을 여쭙겠습니다.", False, True))
        prompt = ld._svc.calls[0]["prompt"]
        if brief:      # 다시 꺼내는 답 — 직전 사례의 대화를 주지 않고 그 일의 여는 답을 준다
            assert "[다시 꺼내는 일 — 내가 앞에서 이 일을 처음 말했을 때 한 말]\n" + ep["opening"] in prompt and "예약 대장" not in prompt
            assert SL.Leader.BRIEF_POINT_RULE in prompt and SL.Leader.SELF_RULE in ld._svc.calls[0]["system_instruction"]
        else:          # 옛 프로필의 답은 바뀌지 않는다
            assert "[최근 대화]" in prompt and "예약 대장" in prompt and SL.Leader.BRIEF_POINT_RULE not in prompt
            assert SL.Leader.SELF_RULE not in ld._svc.calls[0]["system_instruction"]
