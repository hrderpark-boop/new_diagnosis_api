"""(2026-12-11 P26-10) ③ 대화 단계 1단계 수정 — 5점 척도(FM_SCALE5=1) · Sonnet 경로.

묻는 순서(행동 → '그 뒤' 열린 질문 한 번 → 비어 있는 것만 아래부터), 같은 것은 사례당 한 번, 팀 밖은 리더가 말한 사례에서만,
출력 검사(기준 낱말 · 점검 상태를 드러낸 말 · 예·아니오 끝맺음 · 같은 질문 · 깨진 끝맺음 · 받는 말), 넘김말 틀 제한, 자기인식·회복탄력성의 코드 확인.
스위치가 꺼져 있으면 종전과 글자까지 같다(지시문 해시는 tests/test_p26_9.py 가 본다 — 여기서는 넘어가는 턴과 원장 기록). LLM 호출 없음.
실행: pytest tests/test_p26_10.py
"""
import asyncio
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402

CASE = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난 분기에 팀 회의 방식을 바꿨습니다.")]
# 새로 넣은 지시 줄에 쓰지 않는 기준 낱말(지시문의 낱말은 코치의 말로 옮겨 간다)
CRITERION_WORDS = ("주기", "기록", "정착", "자리 잡", "팀의 방식", "확산", "제도")


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


def _off(monkeypatch):
    monkeypatch.delenv("FM_SCALE5", raising=False)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


class _FakeLLM:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0)


def _render(llm, **kw):
    meta = {}
    kw.setdefault("chapter", "performance_management")
    kw.setdefault("sub_name", "목표설정 및 공유")
    kw.setdefault("persona_name", "Jessica")
    out = asyncio.run(V.render_s(llm, meta=meta, **kw))
    return out[0], out[1], meta


# ── 꺼짐 = 종전과 같다 ───────────────────────────────────────────────────────────────────────────────────
def test_p2610_off_bridge_prompt_and_ledger_are_unchanged(monkeypatch):
    _off(monkeypatch)
    # 넘어가는 턴의 입력 — 수정 전(dca185c) 모듈을 같은 인자로 돌려 얻은 해시
    u = C1._bridge_user(CASE, "다음 질문입니까?", ["앞의 질문입니까?"], ["그러셨군요."], "다시", ["이번에는"])
    assert hashlib.sha256(u.encode("utf-8")).hexdigest()[:16] == "4316b2f595120f80"
    assert "[bridge 에 쓰지 않을 말]" not in u and "나온 김에" in u
    assert C1.frames_to_avoid({"episodes": {"performance_management": [{"bridge_frame": ["눈을 돌리다"]}]}}, "performance_management") is None
    # 사례 원장 — 종전의 팀의 방식·팀 밖만 적힌다
    ep = {"v2_asked": ["team"]}
    V.note_asked(ep, "받는 말입니다. 다른 부서에서는 어떻게 쓰고 있습니까?", {"aim": "then", "stage": "then"})
    assert ep == {"v2_asked": ["beyond", "team"]}
    assert V.session_then_qs({"episodes": {"x": [{"then_q": "질문?"}]}}) == []
    # render_s — 단계·겨냥 기록이 없고 다시 쓰기는 한 번뿐이다(예·아니오 질문도 그대로 나간다)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    llm = _FakeLLM(["회의 방식을 바꾸셨군요. 그 방식을 다른 회의에서도 쓰신 적이 있습니까?"])
    text, how, meta = _render(llm, mode="mid", case=CASE)
    assert how == "llm" and "stage" not in meta and "aim" not in meta and len(llm.calls) == 1


# ── 묻는 순서 ─────────────────────────────────────────────────────────────────────────────────────────────
def test_p2610_stage_follows_the_case_and_what_was_asked():
    one = CASE
    two = CASE + [("model", "그때 무엇을 하셨습니까?"), ("user", "순서를 제가 짰습니다.")]
    assert V.s5_stage("mid", one, [], single_tail=False, prior=False) == "act"            # 여는 답 바로 뒤 — 그 일 안의 행동
    assert V.s5_stage("mid", two, [], single_tail=False, prior=False) == "then"           # 행동을 들은 뒤 — '그 뒤' 열린 질문 한 번
    assert V.s5_stage("mid", two, ["then"], single_tail=False, prior=False) == "ladder"   # 그 뒤로는 비어 있는 것만
    assert V.s5_stage("wrap", two, [], single_tail=False, prior=False) == "then"          # 아직 묻지 못했으면 마무리 턴에서
    assert V.s5_stage("wrap", two, ["then"], single_tail=False, prior=False) == "ladder"
    # 짧은 사례의 꼬리 질문 하나 — 여는 답에 '그 뒤'가 없으면 이 질문, 있으면 P26-9 그대로
    assert V.s5_stage("mid", one, [], single_tail=True, prior=False) == "then"
    said = [("model", "질문?"), ("user", "작년에 확인표를 만들었습니다. 지금은 다른 본부 교육에서도 같은 확인표를 씁니다.")]
    assert V.s5_stage("mid", said, [], single_tail=True, prior=False) == "tail"
    assert V.s5_stage("mid", one, [], single_tail=True, prior=True) == "prior"            # 같은 일을 다시 꺼낸 턴은 P26-9 그대로
    assert V.then_said("그 뒤로 분기마다 같은 순서로 합니다.") and not V.then_said("석 달에 걸쳐 바꿨습니다.")


def test_p2610_items_go_bottom_up_and_once_per_case():
    keys = lambda sub, plan, asked=(): [k for k, _ in V.s5_items(sub, plan, set(asked))]      # noqa: E731
    assert keys("목표설정 및 공유", "none") == ["a_origin", "a_again", "a_team"]              # 팀원 상대 — (가) → (마) → (나)
    assert keys("성과지표 관리(KPI)", "own") == ["a_origin", "a_team", "a_own"]              # 팀 밖은 리더가 말한 사례에서만, 맨 끝에
    assert keys("성과지표 관리(KPI)", "use", ["a_origin", "a_own"]) == ["a_team", "a_use"]    # 이미 물은 것은 빠진다
    assert keys("성과지표 관리(KPI)", "use", ["a_origin", "a_team", "a_use"]) == []
    assert keys("신뢰형성", "best") == ["a_cad", "a_rec"] and keys("실행력", "none") == []    # 여섯 · 실행력(차례 없음)
    assert V.spread_plan_s5([], "문제해결", mode="wrap", beyond_n=0) == "none"                # 고정 마무리 질문(free)은 없다
    for t in V._S5_ITEM.values():
        assert "있습니까" not in t


def test_p2610_system_lines_by_stage(monkeypatch):
    _on(monkeypatch)
    sub = "목표설정 및 공유"
    sy = lambda kind, **kw: V.build_system_s(kind, "Jessica", sub_name=sub, **kw)      # noqa: E731
    ctx = lambda stage, items=(), again=False: {"stage": stage, "items": list(items), "recv_again": again}      # noqa: E731
    then_head = V.S5_THEN_LINES.split(V._S5_THEN_SLOT)[0]      # (P26-11 2) 갈래 줄은 턴마다 코드가 끼운다
    act = sy("mid", plan="none", hard=False, s5_ctx=ctx("act"))
    assert V.S5_ACT_LINE in act and V._S5_MID_NEW not in act and then_head not in act and V.S5_PICK_HEAD not in act
    then = sy("mid", plan="none", hard=False, s5_ctx=ctx("then"))
    assert then_head in then and "그다음에 물을 것" not in then and "먼저 물을 것은 리더 본인" not in then and V.S5_PICK_HEAD not in then
    tail = sy("mid", single_tail=True, plan="none", hard=False, s5_ctx=ctx("then"))
    # (P26-13 3) 짧은 사례의 꼬리 질문은 그 건·그 사람으로 좁히지 않는 줄(S5_THEN_SHORT_LINES)로 바뀌었다
    short_head = V.S5_THEN_SHORT_LINES.split(V._S5_THEN_SLOT)[0]
    assert short_head in tail and then_head not in tail and V.SINGLE_TAIL_LINE in tail and V.S5_TAIL_LEVELS_LINE not in tail
    wrap_then = sy("wrap", plan="none", hard=False, s5_ctx=ctx("then"))
    assert then_head in wrap_then and "아직 드러나지 않은 것 하나를 짧게" not in wrap_then
    items = V.s5_items(sub, "own", {"then"})
    lad = sy("mid", can_close=True, plan="own", hard=False, s5_ctx=ctx("ladder", items))
    # (P26-11 1) 고른 것은 말 안의 표지가 아니라 출력의 다른 칸으로 받는다
    assert V.S5_PICK_HEAD in lad and V.S5_SHOWN_LINE in lad and V.S5_PICK_NONE_SAID in lad and lad.endswith(V.S5_LADDER_OUT_HEAD + V.S5_LADDER_OUT_ELSE["close"])
    assert "겨냥" not in lad and V.S_CLOSE_LINE not in lad
    assert "  1) " + V._S5_ITEM["a_origin"] in lad and "  4) " + V._S5_ITEM["a_own"] in lad and V.MID_OWN_LINE not in lad
    assert lad.index(V._S5_ITEM["a_origin"]) < lad.index(V._S5_ITEM["a_again"]) < lad.index(V._S5_ITEM["a_team"]) < lad.index(V._S5_ITEM["a_own"])
    lad2 = sy("mid", plan="own", hard=False, s5_ctx=ctx("ladder", V.s5_items(sub, "own", {"then", "a_own"})))
    assert V.S5_SPREAD_ASKED_LINE in lad2 and V._S5_ITEM["a_own"] not in lad2 and V.S5_LADDER_OUT_ELSE["act"] in lad2
    done = sy("wrap", plan="none", hard=False, s5_ctx=ctx("ladder", []))
    assert V.S5_ALL_ASKED_LINE in done and V.SPREAD_NONE_LINE in done and V.S5_PICK_HEAD not in done
    # 짧은 사례의 꼬리 질문(여는 답에 '그 뒤'가 있다) — P26-9 조립 + 팀 밖은 맨 끝에
    old = sy("mid", single_tail=True, tail_levels=True, plan="own", hard=False, s5_ctx=ctx("tail"))
    assert V.S5_TAIL_LEVELS_LINE in old and V.MID_OWN_LINE in old and V.S5_SPREAD_LAST_LINE in old
    # 공통 줄 — 점검 상태·기준 낱말. 짐작형 받는 말을 이미 쓴 일
    for s in (act, then, lad, done, old):
        assert V.S5_NO_STATE_LINE in s and V.S5_NO_CRIT_LINE in s and V.S5_NO_YN_LINE in s
    again = sy("mid", plan="none", hard=False, s5_ctx=ctx("ladder", items, True))
    assert "어려움을 헤아리는 말을 이미 한 번 했다" in again and "말한 대목이 없다" not in again
    # 새로 넣은 줄에는 기준 낱말을 쓰지 않는다
    new_lines = (V.S5_NO_STATE_LINE + V.S5_ACT_LINE + V.S5_THEN_LINES + V.S5_PICK_HEAD + V.S5_PICK_NONE_SAID + V.S5_SHOWN_LINE + "".join(V.S5_PICK_ELSE.values())
                 + V.S5_LADDER_OUT_HEAD + "".join(V.S5_LADDER_OUT_ELSE.values()) + V.S5_THEN_EXEC_LINES + V.then_pick_lines([n for n, _ in V.THEN_FRAMES])
                 + V._S5_ORIGIN_OPEN + V.S5_RECV_ONLY_NOTE + C1._BRIDGE_HEAD_S5 + C1._BRIDGE_B_S5 + "".join(C1._S5_BRIDGE_NOTES.values())      # (P26-12)
                 + V.S5_Q_SHORT_LINE + V.S5_RECV_SUBJECT_LINE + "".join(V.S5_PLAIN_NOTES.values()) + V.S5_RECV_ONLY_HEAD + C1._BRIDGE_WHY_S5 + C1._BRIDGE_Q_S5
                 + V.S5_ALL_ASKED_LINE + V.S5_SPREAD_ASKED_LINE + V.S5_SPREAD_LAST_LINE + "".join(V.S5_NOTES.values()) + C1._BRIDGE_SHAPES_LINE_S5)
    assert not [w for w in CRITERION_WORDS if w in new_lines]


# ── 출력 검사 ─────────────────────────────────────────────────────────────────────────────────────────────
def test_p2610_yes_no_endings():
    yn = ["그 방식을 올해 이 회의 말고 다른 자리에서도 쓰신 적이 있으십니까?", "두 본부가 그 적용률을 보고 실제로 교육을 바꾼 일이 있습니까?",
          "이 확인표를 다른 부서에서 어떻게 활용하고 있는지 보신 적이 있습니까?", "이 표의 방식은 지금 다른 부서에서도 쓰이고 있습니까?",
          "요즘도 그 회의를 하고 계십니까?", "그때 무엇을 하셨는지 기억하십니까?"]
    open_ = ["지금은 이 순서로 회의를 할 때 팀원들이 어떻게 움직이고 있습니까?", "그 과정에서 어떤 일이 있었습니까?", "그 뒤로 누가 그 표를 채웁니까?",
             "손보신 일이 있다면, 가장 최근 것은 무엇입니까?", "그 대목을 조금 더 들려주시겠습니까?", "계속 쓸지 말지를 무엇을 보고 정하셨습니까?"]
    assert all(V.yn_end(q) for q in yn) and not any(V.yn_end(q) for q in open_) and not V.yn_end("")


def test_p2610_criterion_words_and_state_talk():
    said = ["작년 봄에 신청을 시스템으로 바꿨습니다.", "팀원들이 초안을 먼저 써 옵니다. 넘겨 주기 전에 제가 봅니다."]
    assert V.crit_words("새 방향이 팀의 방식이 됐다면 다시 손보신 일은 무엇입니까?", said) == ["팀의 방식"]
    assert V.crit_words("숫자와 제도에서 한 사람 쪽으로 가 보면,", said) == ["제도"]
    assert V.crit_words("분기 주기로 보고 계시군요.", said) == ["주기"] and V.crit_words("알려 주기 전에 먼저 보셨군요.", said) == []
    assert V.crit_words("그 기록은 어디에 두십니까?", said) == ["기록"]
    assert V.crit_words("그 기록은 어디에 두십니까?", said + ["돌아본 것은 기록해 둡니다."]) == []      # 리더가 이 일에서 쓴 낱말은 받아도 된다
    assert [n for n, _ in V.S5_CRIT_WORDS][:8] == ["자리 잡다", "정착", "팀의 방식", "받아들여 쓰다", "주기", "기록", "확산", "제도"]
    for t in ("순서를 팀원들이 쓰고 있다는 것은 아직 듣지 못했습니다.", "여기까지 오셨다니 반갑습니다.", "이 정도로 굳어졌다면 다음은 무엇입니까?",
              "팀원들이 스스로 하게 됐다면 그다음은 어떻게 하셨습니까?", "그 대목은 확인됐습니다."):
        assert V.state_talk(t), t
    for t in ("초안을 먼저 써 오게 하셨군요.", "그때 팀원들에게 무엇이라고 말씀하셨습니까?", "남은 예산은 어떻게 쓰셨습니까?"):
        assert not V.state_talk(t), t


def test_p2610_same_question_broken_end_and_receive():
    a = "다른 본부에서 그 확인표를 쓰게 된 과정에서 리더님이 직접 하신 일은 무엇입니까?"
    b = "다른 본부가 그 확인표를 쓰기 시작한 과정에서 리더님이 직접 하신 일은 무엇입니까?"
    assert V.same_question(b, [a]) and not V.same_question("지금 두 본부는 이 확인표 결과를 어떻게 쓰고 있습니까?", [a]) and not V.same_question(b, [])
    assert V.broken_end("분기 보고서에 넣고 계시는 거네요.") and V.broken_end("말씀하시는 거시네요.") and not V.broken_end("직접 정하셨군요.")
    assert V.recv_guess("반대가 커서 부담이 크셨겠습니다.") and not V.recv_guess("초안을 먼저 써 오게 하셨군요.")
    case = CASE + [("model", "반대가 커서 부담이 크셨겠습니다. 그때 무엇을 하셨습니까?"), ("user", "두 사람을 따로 만났습니다.")]
    assert V.s5_guess_n(case) == 1 and V.s5_guess_n(CASE) == 0
    lt = ["확인표의 세 문항과 육십 퍼센트라는 기준을 제가 정했습니다.", "인사팀장을 찾아가 석 달 치 자료를 보여 줬습니다."]
    assert V.recv_old("세 문항과 기준을 직접 정하셨군요.", lt) and not V.recv_old("인사팀장을 직접 찾아가셨군요.", lt) and not V.recv_old("그러셨군요.", lt)
    # 표지 — 어떤 꼴로 남든 떼고 번호만 읽는다
    assert V.split_aim("받는 말. 질문입니까?\n[겨냥 2]") == ("받는 말. 질문입니까?", 2) and V.split_aim("질문입니까?\n겨냥: 1") == ("질문입니까?", 1)
    assert V.split_aim("무엇을 겨냥하셨습니까?") == ("무엇을 겨냥하셨습니까?", None) and V.split_aim(None) == ("", None)


# ── render_s ──────────────────────────────────────────────────────────────────────────────────────────────
def test_p2610_render_s_then_question_and_ledger(monkeypatch):
    _on(monkeypatch)
    two = CASE + [("model", "그때 무엇을 하셨습니까?"), ("user", "순서를 제가 짜서 팀원들에게 초안을 써 오게 했습니다.")]
    prev = ["그 표는 요즘 어떻게 쓰고 계십니까?"]
    # 첫 답 — 앞의 다른 일에서 쓴 질문과 같은 틀 → 다시 쓴다
    llm = _FakeLLM(["초안을 먼저 써 오게 하셨군요. 그 순서는 요즘 어떻게 쓰고 계십니까?", "초안을 먼저 써 오게 하셨군요. 그 회의 뒤로 분기를 시작할 때는 어떻게 하고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=two, then_qs=prev)
    assert how == "llm_retry" and meta["stage"] == "then" and meta["aim"] == "then" and meta["rewrite"] == "then_same" and text.endswith("하고 계십니까?")
    assert V.S5_THEN_LINES.split(V._S5_THEN_SLOT)[0] in llm.calls[0]["system_instruction"] and "[앞의 다른 일에서 쓴 질문" not in llm.calls[0]["prompt"]      # (P26-14 2) 앞 질문 블록은 넣지 않는다(검사만 한다)
    assert V.S5_NOTES["then_same"] in llm.calls[1]["prompt"]
    ep = {}
    V.note_asked(ep, text, meta)
    assert ep["v2_asked"] == ["then"] and ep["then_q"] == "그 회의 뒤로 분기를 시작할 때는 어떻게 하고 계십니까?"
    assert V.session_then_qs({"episodes": {"performance_management": [ep, {"idx": 2}]}}) == [ep["then_q"]]
    # 첫 중간 턴(act) — 팀 밖을 물으면 다시 쓴다(이번 턴에 고를 수 있는 물음이 아니다)
    one = [("model", "질문?"), ("user", "작년에 확인표를 만들었습니다. 지금은 다른 본부 교육에서도 같은 확인표를 씁니다.")]
    llm = _FakeLLM(["확인표를 직접 만드셨군요. 다른 본부에는 누가 어떻게 넓혔습니까?", "확인표를 직접 만드셨군요. 문항은 무엇을 보고 고르셨습니까?"])
    text, how, meta = _render(llm, mode="mid", case=one, sub_name="성과지표 관리(KPI)")
    assert how == "llm_retry" and meta["stage"] == "act" and meta["plan"] == "own" and meta["rewrite"] == "again" and "본부" not in text
    assert V.S5_ACT_LINE in llm.calls[0]["system_instruction"] and V.MID_OWN_LINE not in llm.calls[0]["system_instruction"]


def test_p2610_render_s_ladder_marker_and_third_try(monkeypatch):
    _on(monkeypatch)
    three = CASE + [("model", "그때 무엇을 하셨습니까?"), ("user", "순서를 짰습니다."), ("model", "그 순서는 요즘 어떻게 쓰고 계십니까?"), ("user", "분기마다 팀원들이 초안을 써 옵니다.")]
    # 표지는 리더에게 나가지 않고, 고른 것이 사례 원장에 적힌다
    llm = _FakeLLM(["분기마다 팀원들이 초안을 써 오는군요. 그 순서는 처음에 누가 어떻게 정했습니까?\n[겨냥 1]"])
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then"])
    assert how == "llm" and "겨냥" not in text and meta["stage"] == "ladder" and meta["aim"] == "a_origin" and meta["aim_of"] == 3
    ep = {"v2_asked": ["then"]}
    V.note_asked(ep, text, meta)
    assert ep["v2_asked"] == ["a_origin", "then"]
    assert [k for k, _ in V.s5_items("목표설정 및 공유", "none", ep["v2_asked"])] == ["a_again", "a_team"]      # 다음 턴의 차례에서 빠진다
    # 예·아니오 끝맺음 — 다시 쓰고, 그래도 남으면 한 번 더(세 번째)
    llm = _FakeLLM(["분기마다 팀원들이 초안을 써 오는군요. 그 순서를 다른 회의에서도 쓰신 적이 있습니까?\n[겨냥 2]",
                    "분기마다 팀원들이 초안을 써 오는군요. 그 순서를 그 뒤에 또 쓰신 일이 있습니까?\n[겨냥 2]",
                    "분기마다 팀원들이 초안을 써 오는군요. 그 순서를 그 뒤에 또 쓰신 자리는 어디였습니까?\n[겨냥 2]"])
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then", "a_origin"])
    assert how == "llm_retry" and len(llm.calls) == 3 and meta["rewrite"] == "yn_end" and meta["rewrite2"] == "yn_end" and meta["aim"] == "a_team"
    assert text.endswith("어디였습니까?") and "left" not in meta and V.S5_NOTES["yn_end"] in llm.calls[2]["prompt"]
    # 세 번째도 남으면 그대로 내고 기록에 남긴다(더 부르지 않는다)
    llm = _FakeLLM(["그러셨군요. 그 순서를 또 쓰신 적이 있습니까?"] * 3)
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then"])
    assert len(llm.calls) == 3 and "yn_end" in meta["left"]
    # 이 일의 앞 질문과 거의 같은 질문 — 다시 쓴다
    llm = _FakeLLM(["분기마다 팀원들이 초안을 써 오는군요. 그 순서는 요즘은 어떻게 쓰고 계십니까?", "분기마다 팀원들이 초안을 써 오는군요. 그 순서는 처음에 누가 정했습니까?\n[겨냥 1]"])
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then"])
    assert how == "llm_retry" and meta["rewrite"] == "same_q" and meta["aim"] == "a_origin"


def test_p2610_render_s_receive_is_dropped_when_it_keeps_failing(monkeypatch):
    _on(monkeypatch)
    three = CASE + [("model", "그때 무엇을 하셨습니까?"), ("user", "순서를 짰습니다."), ("model", "그 순서는 요즘 어떻게 쓰고 계십니까?"), ("user", "분기마다 팀원들이 초안을 써 옵니다.")]
    # 받는 말의 점검 상태·기준 낱말 — 다시 써도 남으면 받는 말을 떼고 질문만
    bad = "팀원들이 받아들여 쓰고 있다는 것은 아직 듣지 못했습니다. 그 순서는 처음에 누가 어떻게 정했습니까?\n[겨냥 1]"
    llm = _FakeLLM([bad, bad])
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then"])
    #   (P26-15 2·3) 듣지 못했다는 말의 주어는 코치다 — 리더의 행동을 부정으로 받은 꼴이 아니라 되짚기 검사에는 걸리지 않는다. 한 일을 말한 답이므로
    #   짧은 한마디도 붙이지 않는다(질문만)
    assert text == "그 순서는 처음에 누가 어떻게 정했습니까?" and len(llm.calls) == 2 and "left" not in meta and "ack" not in meta
    assert set(meta["s5_recv_drop"].split("+")) == {"crit_word", "state_talk"} and "받아들여 쓰다" in llm.calls[1]["prompt"]
    # 깨진 끝맺음
    llm = _FakeLLM(["분기마다 받고 계시는 거네요. 그 순서는 처음에 누가 어떻게 정했습니까?\n[겨냥 1]"] * 2)
    text, how, meta = _render(llm, mode="mid", case=three, asked=["then"])
    assert text.startswith("그 순서는") and meta["s5_recv_drop"] == "broken_end"
    # 짐작형 받는 말은 한 사례에서 한 번까지 — 이미 썼으면 지시가 바뀌고, 또 쓰면 다시 쓰고, 그래도 쓰면 뗀다
    hard = CASE + [("model", "반대가 커서 부담이 크셨겠습니다. 그때 무엇을 하셨습니까?"), ("user", "반대가 심해서 두 사람을 따로 만났습니다."),
                   ("model", "그 뒤로는 어떻게 하고 계십니까?"), ("user", "지금도 반대가 있으면 먼저 따로 만납니다.")]
    llm = _FakeLLM(["반대가 이어져 쉽지 않으셨겠습니다. 그 방식은 처음에 누가 어떻게 정했습니까?\n[겨냥 1]", "먼저 따로 만나고 계시군요. 그 방식은 처음에 누가 어떻게 정했습니까?\n[겨냥 1]"])
    text, how, meta = _render(llm, mode="mid", case=hard, asked=["then"])
    assert meta["recv_again"] == 1 and meta["hard"] == 0 and meta["rewrite"] == "recv_guess2" and meta["recv_guess"] == 0 and text.startswith("먼저 따로")
    assert "어려움을 헤아리는 말을 이미 한 번 했다" in llm.calls[0]["system_instruction"]


# ── 넘어가는 턴 ───────────────────────────────────────────────────────────────────────────────────────────
def test_p2610_bridge_frames_are_limited(monkeypatch):
    _on(monkeypatch)
    assert C1.bridge_frames("숫자에서 한 사람 쪽으로 눈을 돌려 보면,") == ["눈을 돌리다"]
    assert C1.bridge_frames("그 이야기에서 한 걸음 물러나서,") == ["물러나다·비켜 서다"] and C1.bridge_frames("사람 이야기로는,") == []
    assert set(C1.bridge_frames("이번에는 일을 맡기는 쪽에서 마음을 살피는 쪽으로 옮겨서,")) == {"…쪽으로 가다·옮기다", "이번에는"}
    ch = "people_management"
    store = {"episodes": {ch: [{"idx": 1, "bridge_frame": ["눈을 돌리다"]}, {"idx": 2}],
                          "performance_management": [{"idx": 1, "bridge_frame": ["…김에"]}, {"idx": 2, "bridge_frame": ["…김에", "이번에는"]}]}}
    assert C1.frames_to_avoid(store, ch) == ["눈을 돌리다", "…김에"]                     # 이 영역에서 한 번 · 세션에서 두 번
    assert C1.frames_to_avoid(store, "work_management") == ["…김에"] and C1.frames_to_avoid({}, ch) == []
    cur = store["episodes"][ch][0]
    assert C1.frames_to_avoid(store, ch, cur) == ["…김에"]                               # 지금 여는 사례는 세지 않는다
    u = C1._bridge_user(CASE, "다음 질문입니까?", [], [], None, None, ["눈을 돌리다", "…김에"])
    # (P26-11 8) 다 쓴 틀은 이름이 아니라 실제로 걸리는 말로 알린다
    assert "[bridge 에 쓰지 않을 말] " + C1.FRAME_WORDS["눈을 돌리다"] + " · …김에" in u and "나온 김에" not in u and "방향을 조금 틀어" not in u and C1._BRIDGE_SHAPES_LINE_S5 in u
    # 다 쓴 틀로 쓴 넘김말 — 다시 쓰고, 그래도 쓰면 넘김말을 뗀다. 기준 낱말이 든 넘김말·깨진 끝맺음의 한마디도 뗀다
    o = lambda b, c="회의 방식을 바꾸셨군요.": json.dumps({"closing": c, "bridge": b, "question": "최근에 팀원과 부딪힌 일이 있었습니까?"}, ensure_ascii=False)      # noqa: E731
    kw = dict(case=CASE, next_q="팀원과 부딪힌 일이 최근에 있었습니까?", persona_name="Jessica")
    llm, meta = _FakeLLM([o("회의에서 사람 쪽으로 눈을 돌려 보면,"), o("회의 이야기 다음은 사람 이야기입니다.")]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, avoid_frames=["눈을 돌리다"], **kw))
    # (P26-12 3) 넘김말은 마침표로 맺은 한 문장 — 쉼표로 끝난 구절도 함께 걸린다. 여는 질문은 사전 문안(next_q) 그대로 나간다
    assert how == "llm_retry" and "눈을 돌려" not in text and meta["frames"] == [] and meta["rewrite"] == "bridge_frame+bridge_clause" and C1.FRAME_WORDS["눈을 돌리다"] in llm.calls[1]["prompt"]
    assert text == "회의 방식을 바꾸셨군요. 회의 이야기 다음은 사람 이야기입니다. " + kw["next_q"]
    llm, meta = _FakeLLM([o("회의에서 사람 쪽으로 눈을 돌려 보면,")] * 2), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, avoid_frames=["눈을 돌리다"], **kw))
    assert text == "회의 방식을 바꾸셨군요. " + kw["next_q"] and meta["bridge_drop_s5"] and "left" not in meta
    llm, meta = _FakeLLM([o("숫자와 제도에서 한 사람에게로 가면,", "방식을 바꾸고 계시는 거네요.")] * 2), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, avoid_frames=[], **kw))
    assert text == kw["next_q"] and meta["closing_drop_s5"] == 1 and meta["bridge_drop_s5"]
    llm, meta = _FakeLLM([o("다음은 사람 사이의 일입니다.")]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, avoid_frames=[], **kw))
    assert how == "llm" and meta["frames"] == [] and "다음은 사람 사이의 일입니다. " + kw["next_q"] in text
    # 꺼져 있을 때(avoid_frames 없음)는 틀을 세지 않는다
    llm, meta = _FakeLLM([o("회의에서 사람 쪽으로 눈을 돌려 보면,")]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, **kw))
    assert how == "llm" and "눈을 돌려" in text and "frames" not in meta


# ── 채점 — 자기인식·회복탄력성 Lv.4·5 의 코드 확인 ───────────────────────────────────────────────────────
def test_p2610_self_level_check_reads_record_or_period_only():
    from diag_project.services import level_gate as LG
    q1, q2 = "과정이 끝나면 사흘 안에 잘못 짚은 점을 한 장으로 적고 있습니다.", "이 년째 하고 있고 지금까지 열네 장을 한 파일에 모아 뒀습니다."
    assert LG.s5_cycle_ok(q1) and LG.s5_cycle_ok(q2)                                   # 정해진 계기('끝나면 사흘 안에')는 게이트가 판정한다
    assert LG.s5_cycle_parts(q2) == (False, True, True)
    assert not LG.s5_cycle_ok("달마다 제 결정을 되짚어 보는 시간을 갖고 있습니다.")    # 주기만 있고 기록·기간이 없으면 종전대로 내린다
    assert not LG.s5_cycle_ok("요즘도 꾸준히 그날 판단을 되짚어 보고 있습니다.")
    for sub in ("자기인식", "회복탄력성"):
        lv, fixed, _note, extra = LG.s5_level_check({"level_quote": q1}, 4, sub, [q1, q2], [q1, q2], [q1, q2])
        assert (lv, fixed) == (4, False) and extra["level_quote"] == q1
        lv, fixed, _note, extra = LG.s5_level_check({"level_quote": "달마다 제 결정을 되짚어 봅니다."}, 4, sub, ["달마다 제 결정을 되짚어 봅니다."])
        assert (lv, fixed) == (3, True) and extra["level_rejected"] == "cycle"


# ── 시뮬 리더 — '그 뒤' 열린 질문의 답 규칙은 표시가 있는 프로필에만 ────────────────────────────────────
def test_p2610_sim_leader_then_rule_is_profile_gated():
    sys.path.insert(0, str(ROOT / "tools"))
    import sim_leader as SL
    high = json.loads((ROOT / "tools/sim_profiles/high_team_lead_s5.json").read_text(encoding="utf-8"))
    assert high.get("then_open") is True
    for name in ("detail_team_lead_s5.json", "high_team_lead.json"):
        assert "then_open" not in json.loads((ROOT / "tools/sim_profiles" / name).read_text(encoding="utf-8"))
    # (2026-12-11 P26-13) low_team_lead_s5 는 처음 돌리기 전에 high 와 같게 넣었다(그 뒤를 열어 물으면 가진 것을 이어 말한다 — 이 프로필에서는 거의 '없다'는 답)
    low = json.loads((ROOT / "tools/sim_profiles/low_team_lead_s5.json").read_text(encoding="utf-8"))
    assert low.get("then_open") is True and low.get("brief_ref") is True
    assert "그 일 뒤를 열어서 물으면" in SL.Leader.THEN_RULE and "꺼내지 않는다" in SL.Leader.THEN_RULE
