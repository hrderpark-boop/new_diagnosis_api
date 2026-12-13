"""(2026-12-09 P25) 12/9 실세션(Lucas 5영역, 리포트 38) 검토 반영 — 코치의 말.

A-1 AI 가 쓰기에 어색한 표현(코치 자신의 감각·감정·기억) · A-2 넘어가는 턴의 한마디 · A-3 문맥에 맞는 받는 말 ·
A-4 되풀이되는 멘트(영역 시작·마무리, 세 번 연달아) · A-5 깨진 받는 말 · A-6 팀 밖 확산 질문 · A-7 라포의 짧은 답·종료 문구.
LLM 은 가짜로 바꿔 부른다(비용 0). 실세션 문장은 .fm_work/sim/real_20261209_lucas.md 에서 옮겼다.
"""
import asyncio
import inspect
import json

import pytest

from diag_project.services import coach_s1 as S
from diag_project.services import coach_v2 as V
from diag_project.services import intro_messages as I


class _LLM:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        out = self.outs.pop(0)
        return json.dumps(out, ensure_ascii=False) if isinstance(out, dict) else out


@pytest.fixture(autouse=True)
def _sonnet_path(monkeypatch):
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


# ── A-1. 코치 자신의 감각·감정·기억을 말하는 꼴 ────────────────────────────────────────────────────────────
REAL_SELF = [      # 12/9 실세션에서 나간 21문장(받는 말 · 넘어가는 턴의 한마디)
    "기준과 기록을 하나씩 대조해 가셨던 과정이 잘 전해졌습니다.",
    "익숙한 방식을 놓기가 쉽지 않은 분이 계셨을 텐데, 사정을 먼저 들어주셨다니 마음이 쓰입니다.",
    "별도로 자료를 취합하던 번거로움이 줄어든 점이 크게 느껴집니다.",
    "늦어진 이유부터 먼저 물어보셨다는 대목이 남습니다.",
    "공유까지 챙기신 대목이 귀에 남습니다.",
    "정해 두신 방식이 팀의 약속으로 서는 자리라 손이 많이 갔을 것으로 헤아려집니다.",
    "기준을 상황에 맞게 조정해 가며 쓰고 계신 점이 남습니다.",
    "일정 준수와 완성도를 나눠 설명해 주셨던 장면이 눈에 선합니다.",
    "매일 문의를 들여다보며 고쳐 가신 품이 눈에 그려집니다.",
    "다른 부서에 공유까지 하신 대목이 기억에 남습니다.",
    "팀 회의에서 함께 다듬어 공통으로 쓰기로 한 순간, 리더님께는 뿌듯함이 컸으리라 헤아려집니다.",
    "안내문이 팀 공통 기준으로 자리 잡은 것까지 잘 전해 들었습니다.",
    "먼저 본인 생각을 물어 함께 보셨다는 대목이 남습니다.",
    "제안을 건네던 장면이 눈에 그려집니다.",
    "먼저 말을 건네신 그 첫마디가 또렷하게 남았습니다.",
    "양쪽 사이에서 부담이 컸겠다고 헤아려 봅니다.",
    "핵심 일정을 지키려고 한꺼번에 따져야 할 것이 많아 판단이 쉽지 않으셨으리라 헤아려집니다.",
    "마감일과 업무량을 함께 살피며 정하셨다는 말씀이 남습니다.",
    "강점을 짚어서 먼저 건네신 말씀이 귀에 들어왔습니다.",
    "항목을 가르는 기준이 분명하게 들렸습니다.",
    "먼저 제안하셨다는 점이 분명하게 전해졌습니다.",
]


def test_p25_self_sense_real_session_sentences():
    assert len(REAL_SELF) == 21
    for s in REAL_SELF:
        assert V.self_sense(s, recv=True), s


@pytest.mark.parametrize("s", [
    "그 말씀이 귀에 남습니다.", "그 한마디가 귀에 들어왔습니다.", "그날 회의실이 눈에 선합니다.", "그 장면이 눈에 그려집니다.",
    "그 팀원 일이 마음이 쓰입니다.", "그 대목이 또렷하게 남았습니다.", "그 이야기가 기억에 남습니다.", "그 말씀은 새겨 두겠습니다.",
    "그 사정이 헤아려집니다.", "그 말씀이 가슴에 와닿습니다.", "그 순간이 눈에 그려져요.", "그 말이 마음에 남네요.",
])
def test_p25_self_sense_listed_forms_anywhere(s):
    """지시문의 금지 꼴 — 받는 말 자리가 아니어도(넘어가는 턴·영역 시작·마무리) 걸린다."""
    assert V.self_sense(s) and V.self_sense(s, recv=True)


def test_p25_self_sense_does_not_catch_leader_side_or_questions():
    for ok in ("기억에 남는 장면이 있으면 들려주시겠습니까?",           # 리더에게 묻는 말
               "그 일로 마음이 쓰이셨겠습니다.",                         # 높임 '-시-' — 리더의 마음
               "팀원의 사정을 먼저 헤아려 주셨군요.",                     # 리더가 남에게 한 일
               "조직관리 이야기, 잘 들었습니다.",                         # 영역 마무리의 정해 둔 말
               "늦어진 까닭부터 물어보셨군요.", "네, 알겠습니다."):
        assert not V.self_sense(ok, recv=True), ok
    # 받는 말 자리에서만 보는 끝맺음 — 다른 자리의 평서문에서는 보지 않는다
    assert V.self_sense("그 판단이 또렷이 느껴집니다.", recv=True) and not V.self_sense("그 판단이 또렷이 느껴집니다.")
    assert V.drop_self_sense("그 말씀이 귀에 남습니다. 그 뒤에 무엇을 하셨습니까?") == ("그 뒤에 무엇을 하셨습니까?", 1)


def test_p25_fixed_lines_have_no_self_sense():
    """코드가 그대로 내는 문장(넘어가는 턴·영역 시작·마무리·라포·종료 문구)에 그 꼴이 없다."""
    rows: list[str] = []
    for d in (S.AREA_RECV_FALLBACK, S.AREA_BRIDGE_FALLBACK, S.FINAL_NOTICE, S.FINAL_THANKS_FALLBACK, S.FINAL_RECV_FALLBACK, S.NEXT_AREA_LINE):
        rows += list(d.values())
    for d in (S.AREA_RECV_FRAMES, S.AREA_BRIDGES, S.FINAL_NOTICES, S.FINAL_THANKS, I.RAPPORT_SHORT_RECEIVE, I.RAPPORT_BRIGHT_RECEIVE, I.ALIGN_FIXED_RECEIVE):
        for v in d.values():
            rows += list(v)
    rows += [x if isinstance(x, str) else " ".join(x) for x in I.FINAL_CLOSINGS.values()]
    assert len(rows) > 80
    assert [r for r in rows if V.self_sense(r, recv=True)] == []


ANS_PLAIN = ("제가 먼저 일정 준수와 자료 완성도를 별도 항목으로 평가하자고 제안했습니다. 완성도는 교육 내용의 정확성, 구성의 충실성, 현장 활용 가능성을 기준으로 보고, "
             "수정 횟수보다는 피드백을 반영해 결과물이 얼마나 개선됐는지를 살펴보자고 했습니다.")
ANS_PLAIN2 = ("업무를 시작할 때 팀원에게 평가 항목과 확인 방법을 미리 공유하고, 중간 점검에서는 일정 준수와 진행 상황을 확인하기로 했습니다. "
              "최종 평가에서는 자료의 정확성·구성·현장 활용 가능성을 함께 살펴보고, 피드백을 반영해 개선한 부분도 평가에 포함하도록 정했습니다.")
ANS_HARD = ("처음에는 한 팀원이 자료 완성도는 주관적으로 판단될 수 있어 평가 기준으로 삼기 어렵다는 의견을 냈습니다. 그래서 정확성이나 현장 활용 가능성처럼 "
            "확인할 수 있는 항목으로 구체화해 설명했고, 팀원들도 일정과 완성도를 함께 보는 취지에 동의했습니다.")
Q = "그 제안이 팀 안에서 어떻게 받아들여졌습니까?"
CASE = [("model", "팀원의 성과를 어떻게 평가할지 기준을 정하신 적이 있습니까?"), ("user", ANS_PLAIN)]
KW = dict(mode="mid", chapter="performance_management", sub_name="공정한 평가", case=CASE, persona_name="Lucas")


def test_p25_render_s_self_sense_rewritten_then_dropped():
    bad, good = f"먼저 제안하신 대목이 귀에 남습니다. {Q}", f"일정과 완성도를 따로 보자고 먼저 꺼내셨군요. {Q}"
    llm, meta = _LLM([bad, good]), {}
    assert asyncio.run(V.render_s(llm, meta=meta, **KW)) == (good, "llm_retry") and meta["rewrite"] == "recv_self"
    assert V.RETRY_NOTES["recv_self"] in llm.calls[1]["prompt"]
    llm, meta = _LLM([bad, bad]), {}                               # 다시 쓴 뒤에도 남으면 그 문장을 떼고 질문만
    assert asyncio.run(V.render_s(llm, meta=meta, **KW)) == (Q, "llm_retry") and meta["recv_drop"] == "recv_self" and meta["recv"] == 0


# ── A-3. 문맥에 맞는 받는 말 ──────────────────────────────────────────────────────────────────────────────
def test_p25_hardship_said():
    assert not V.hardship_said(ANS_PLAIN) and not V.hardship_said(ANS_PLAIN2) and V.hardship_said(ANS_HARD)
    for a in ("일정이 밀릴 뻔했습니다.", "팀원이 반대했습니다.", "윗선의 압박이 있었습니다.", "첫 시도는 실패했습니다.", "부담이 컸습니다.", "출고가 밀려서 다시 짰습니다."):
        assert V.hardship_said(a), a
    for a in ("진행표가 자리를 잡아 지금은 모두 그 표로 일합니다.", "기준을 팀원들과 정했습니다.", "지연 가능성을 한눈에 볼 수 있게 됐습니다.", "문제점을 잘 찾는 팀원에게 맡겼습니다."):
        assert not V.hardship_said(a), a


def test_p25_real_session_mismatched_receives_are_caught():
    """실세션의 어긋난 예 두 건 — 답에 어려움이 없는데 없는 어려움을 지어 붙였다."""
    r1 = "기준을 처음 내놓으시는 자리라 조심스러우셨겠습니다."                      # 평가 항목을 제안했다는 답에
    r2 = "정해 두신 방식이 팀의 약속으로 서는 자리라 손이 많이 갔을 것으로 헤아려집니다."      # 방식이 정해져 자리 잡았다는 답에
    assert V.recv_invent(r1, ANS_PLAIN) and V.recv_issues(f"{r1} {Q}", ANS_PLAIN, []) == ["recv_invent"]
    assert V.recv_invent(r2, ANS_PLAIN2) and V.recv_issues(f"{r2} {Q}", ANS_PLAIN2, []) == ["recv_self", "recv_invent"]
    # 리더가 어려움을 말한 답에서는 같은 꼴의 공감이 걸리지 않는다
    assert not V.recv_invent("반대 의견이 나온 자리에서 설명을 이어 가셔야 했으니 신경이 쓰이셨을 법합니다.", ANS_HARD)
    # 답의 한 가지를 받는 말은 어느 답에서나 된다
    for ok in ("그 기준을 먼저 꺼내셨군요.", "네, 그렇게 정하셨군요.", "일정과 완성도를 나눠 보자고 하셨군요."):
        assert not V.recv_invent(ok, ANS_PLAIN) and V.recv_issues(f"{ok} {Q}", ANS_PLAIN, []) == [], ok
    # 받는 말의 그 낱말이 리더의 답에 그대로 있으면 지어 붙인 것이 아니다 · '알겠습니다'는 짐작이 아니다
    assert not V.recv_invent("부담이라는 말을 직접 꺼내셨군요.", "그때는 솔직히 부담이라고 말했습니다만 지금은 괜찮습니다.")
    assert not V.recv_invent("네, 알겠습니다.", ANS_PLAIN)
    # 넘어가는 턴의 한마디(strict) — 어려움을 말한 답이어도 짐작하는 말은 붙이지 않는다
    assert V.recv_invent("설명하시느라 애를 쓰셨겠습니다.", ANS_HARD, strict=True) and not V.recv_invent("확인할 수 있는 항목으로 풀어 주셨군요.", ANS_HARD, strict=True)


def test_p25_render_s_invented_hardship_rewritten_then_dropped():
    bad, good = f"기준을 처음 내놓으시는 자리라 조심스러우셨겠습니다. {Q}", f"일정과 완성도를 따로 보자고 먼저 꺼내셨군요. {Q}"
    llm, meta = _LLM([bad, good]), {}
    out = asyncio.run(V.render_s(llm, meta=meta, **KW))
    assert out == (good, "llm_retry") and meta["rewrite"] == "recv_invent" and meta["hard"] == 0      # 합쇼체 코치도 '-군요'가 그대로 나간다
    assert V.RETRY_NOTES["recv_invent"] in llm.calls[1]["prompt"]
    llm, meta = _LLM([bad, bad]), {}
    assert asyncio.run(V.render_s(llm, meta=meta, **KW)) == (Q, "llm_retry") and meta["recv_drop"] == "recv_invent"
    # 어려움을 말한 답 — 공감하는 받는 말이 그대로 나간다
    hard_case = CASE + [("model", Q), ("user", ANS_HARD)]
    emp = "반대 의견이 나온 자리에서 설명을 이어 가셔야 했으니 신경이 쓰이셨을 법합니다. 그 뒤에 기준은 어떻게 쓰였습니까?"
    llm, meta = _LLM([emp]), {}
    assert asyncio.run(V.render_s(llm, meta=meta, **{**KW, "case": hard_case})) == (emp, "llm") and meta["hard"] == 1


def test_p25_receive_instruction_follows_the_answer():
    """받는 말 지시는 리더의 방금 답에 어려움이 있는지에 따라 갈린다(조건부 조립) — 없는 답에는 공감하라는 지시가 들어가지 않는다."""
    hard, plain = V.build_system_s("mid", "Lucas", hard=True), V.build_system_s("mid", "Lucas", hard=False)
    assert V.RECV_HARD_LINES in hard and V.RECV_HARD_LINES not in plain and V.RECV_PLAIN_LINES in plain and V.RECV_PLAIN_LINES not in hard
    assert V.FORMAL_RECV_LINE in hard and V.FORMAL_PLAIN_RECV_LINE in plain and V.FORMAL_PLAIN_RECV_LINE not in hard
    assert V.FORMAL_PLAIN_RECV_LINE not in V.build_system_s("mid", "Ella", hard=False)            # 해요체 코치에는 그 줄이 필요 없다
    assert V.RECV_PLAIN_LINES in V.build_system_s("wrap", "Jessica", hard=False)
    llm = _LLM([f"일정과 완성도를 따로 보자고 먼저 꺼내셨군요. {Q}"])
    asyncio.run(V.render_s(llm, **KW))
    assert V.RECV_PLAIN_LINES in llm.calls[0]["system_instruction"]
    # 검토자가 든 예시 문장·실세션 문장을 지시문에 넣지 않는다(베낀다)
    for p in (hard, plain, V.build_system_s("wrap", "Lucas", hard=False)):
        for copied in ("늦어진 이유부터", "공유까지 해 두셨", "그 기준을 먼저 꺼내셨", "그렇게 정하셨군요", "귀에 남", "눈에 선", "헤아려"):
            assert copied not in p, copied


# ── A-5. 깨진 받는 말 ─────────────────────────────────────────────────────────────────────────────────────
ANS_244 = ("네, 새로 팀을 맡았을 때 기존 업무 방식에 익숙하지 않아 회의에서도 의견을 잘 내지 않던 팀원이 있었습니다. 먼저 일대일로 대화하며 어려움과 선호하는 "
           "업무 방식을 파악하고, 약속한 지원을 실제로 실행하면서 조금씩 신뢰를 쌓아갔습니다.")
GLUED_244 = ("처음 맡은 자리에서 말이 없는 팀원을 마주하는 일은 쉽지 않으셨을 텐데, 쉽게 열리지 않던 마음 앞에서 부담도 있으셨을 것 같습니다만 "
             "일대일 자리에서 그 팀원이 처음 속내를 꺼낸 순간, 리더님은 구체적으로 어떻게 말씀하셨습니까?")
Q_244 = "일대일 자리에서 그 팀원이 처음 속내를 꺼낸 순간, 리더님은 구체적으로 어떻게 말씀하셨습니까?"
NEG_164 = "판단이 갈리는 자리에서 기준을 맞춰 가야 했으니 마음이 편치만은 않았을 것 같지 않습니다."
ANS_164 = "가장 먼저 부딪힌 부분은 자료의 현장 활용 가능성을 어디까지 인정할 것인지에 대한 판단 차이였습니다. 같은 자료를 두고도 의견이 달라 확인 항목으로 정리해 기준을 맞췄습니다."


def test_p25_broken_receives_real_session():
    assert V.double_negative(NEG_164) and V.recv_issues(f"{NEG_164} 맞춰 둔 이 기준을 그 뒤에도 쓰고 계십니까?", ANS_164, []) == ["recv_neg"]
    for ok in ("마음이 편치만은 않았을 것 같습니다.", "쉽지 않으셨겠습니다.", "그렇게 하지 않을 수 없으셨겠습니다."):
        assert not V.double_negative(ok), ok
    assert V.recv_glued(GLUED_244) and V.recv_issues(GLUED_244, ANS_244, []) == ["recv_glued"] and V.unglue(GLUED_244) == Q_244
    assert not V.recv_glued(Q_244) and not V.recv_glued("일정이 빠듯했을 텐데, 그때 누구와 먼저 이야기하셨습니까?".replace("빠듯했을 텐데, ", ""))
    assert V.SENT_MAX_EOJEOL == 40 and V.long_sentence(" ".join(["말"] * 41) + " 하셨습니까?") and not V.long_sentence(GLUED_244)


def test_p25_render_s_broken_receives_rewritten_then_cut():
    kw = {**KW, "case": [("model", "새로 맡은 팀에서 신뢰를 쌓아 가신 일이 있습니까?"), ("user", ANS_244)]}
    good = f"말이 없던 팀원과 마주 앉기까지 조심스러우셨겠습니다. {Q_244}"
    llm, meta = _LLM([GLUED_244, good]), {}
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (good, "llm_retry") and meta["rewrite"] == "recv_glued"
    assert V.RETRY_NOTES["recv_glued"] in llm.calls[1]["prompt"]
    llm, meta = _LLM([GLUED_244, GLUED_244]), {}                    # 남으면 붙은 절을 떼고 질문만
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (Q_244, "llm_retry") and meta["recv_unglue"] == 1 and meta["recv"] == 0
    kw2 = {**KW, "case": [("model", "기준을 맞춰 가신 일이 있습니까?"), ("user", ANS_164)]}
    q2 = "맞춰 둔 이 기준을 그 뒤에도 같은 방식으로 쓰고 계십니까?"
    llm, meta = _LLM([f"{NEG_164} {q2}", f"{NEG_164} {q2}"]), {}
    assert asyncio.run(V.render_s(llm, meta=meta, **kw2)) == (q2, "llm_retry") and meta["rewrite"] == "recv_neg" and meta["recv_drop"] == "recv_neg"


# ── A-4. 세 번 연달아 같은 꼴 ─────────────────────────────────────────────────────────────────────────────
def test_p25_three_in_a_row_only():
    ans = "출고가 밀려서 야간조에 물량을 넘기기로 정했습니다."
    q = "그 뒤에 무엇이 달라졌습니까?"
    a, b, c = "말을 꺼내기 쉽지 않으셨겠습니다.", "손이 많이 가셨겠습니다.", "마음이 급하셨겠습니다."
    assert V.recv_run(c, [a, b]) == {"끝:겠"} and V.recv_issues(f"{c} {q}", ans, [a, b]) == ["recv_run"]
    assert V.recv_issues(f"{c} {q}", ans, [a]) == [] and V.recv_issues(f"{c} {q}", ans, [a, "그 표를 직접 짜셨군요."]) == []      # 두 번까지·사이에 다른 꼴
    assert V.recv_run("그 표를 직접 짜셨군요.", ["먼저 물어보셨군요.", "공유까지 하셨군요."]) == {"끝:군요"}
    assert V.recv_run("밤샘이 쉽지 않은 주였습니다.", ["말 꺼내기 쉽지 않은 자리였습니다.", "쉽지 않은 결정이었을 듯합니다."]) == {"쉽지않"}
    assert V.recv_end_key("말씀하신 관점도 함께 두고 듣겠습니다.") != "겠" and V.recv_end_key("네, 알겠습니다.") != "겠"      # 뜻을 밝히는 말은 짐작 꼴이 아니다
    # 종전의 두 검사(같은 표현 영역당 두 번·바로 앞과 같은 끝맺음)는 더 내지 않는다
    src = inspect.getsource(V.recv_list_issues)
    assert '"recv_repeat"' not in src and '"recv_same_end"' not in src and '"recv_run"' in src


# ── A-2. 넘어가는 턴의 한마디 ─────────────────────────────────────────────────────────────────────────────
B_CASE = [("model", "업데이트가 늦어진 팀원에게는 어떻게 하셨습니까?"),
          ("user", "회의 뒤에 따로 불러 진행이 어려웠던 까닭을 먼저 물었고, 그날 안에 올릴 수 있는 것부터 같이 정했습니다.")]
NEXT_Q = "자료나 숫자를 근거로 팀의 방향이나 계획을 바꾸신 적이 최근에 있었습니까?"
B_GOOD = {"closing": "까닭부터 따로 물어보셨군요.", "bridge": "이번에는 숫자 이야기로 가 보겠습니다.", "question": "자료나 숫자를 보고 팀의 계획을 바꾸신 일이 근래에 있었습니까?"}


def _bridge(outs, persona="Lucas", **kw):
    llm, meta = _LLM(outs), {}
    args = dict(case=B_CASE, next_q=NEXT_Q, persona_name=persona, coach_said=[], prior_opens=[], sub_names=["전략적 사고"], meta=meta)
    args.update(kw)
    return asyncio.run(S.render_bridge(llm, **args)), meta, llm


def test_p25_bridge_closing_is_a_short_spoken_receive():
    (text, how), meta, llm = _bridge([B_GOOD])
    assert how == "llm" and text == " ".join(B_GOOD.values()) and meta["closing"] == 1      # 합쇼체 코치도 이 한마디는 '-군요' 그대로
    p, sys_ = llm.calls[0]["prompt"], llm.calls[0]["system_instruction"]
    assert S.CLOSING_MAX_EOJEOL == 8 and "여덟 어절 이하" in p and "-셨군요" in sys_
    for copied in ("늦어진 이유부터", "공유까지 해 두셨", "대목이 남습니다", "잘 전해졌습니다", "분명하게 들렸습니다"):
        assert copied not in p and copied not in sys_, copied
    (text, how), meta, _ = _bridge([{"closing": "까닭부터 따로 물어보셨네요.", "bridge": "이번에는 숫자 이야기로 가 볼게요.",
                                     "question": "자료나 숫자를 보고 팀의 계획을 바꾸신 일이 근래에 있었어요?"}], persona="Ella")
    assert how == "llm" and text.startswith("까닭부터 따로 물어보셨네요.")


@pytest.mark.parametrize("closing, why", [
    ("늦어진 까닭부터 먼저 물어보셨다는 대목이 남습니다.", "recv_self"),
    ("그날의 대화가 잘 전해졌습니다.", "recv_self"),
    ("까닭을 묻던 말씀이 분명하게 들렸습니다.", "recv_self"),
    ("따로 불러 말을 꺼내기가 쉽지 않으셨겠습니다.", "recv_invent"),      # 한마디에는 짐작을 붙이지 않는다(리더가 어려움을 말한 답이어도)
])
def test_p25_bridge_closing_banned_forms_rewritten_then_dropped(closing, why):
    bad = dict(B_GOOD, closing=closing)
    (text, how), meta, llm = _bridge([bad, B_GOOD])
    assert how == "llm_retry" and why in meta["rewrite"] and text.startswith(B_GOOD["closing"])
    (text, how), meta, _ = _bridge([bad, bad])                     # 남으면 그 한마디를 떼고 잇는 말 + 질문만
    assert how == "llm_retry" and why in meta["closing_drop"] and text == f"{B_GOOD['bridge']} {B_GOOD['question']}" and meta["closing"] == 0


def test_p25_bridge_closing_long_and_self_in_bridge():
    long_c = dict(B_GOOD, closing="회의가 끝난 뒤에 그 팀원을 따로 불러서 진행이 어려웠던 까닭부터 먼저 물어보셨군요.")
    assert len(long_c["closing"].split()) > S.CLOSING_MAX_EOJEOL
    (text, how), meta, llm = _bridge([long_c, B_GOOD])
    assert how == "llm_retry" and "recv_long" in meta["rewrite"] and S.NOTES["closing_long"] in llm.calls[1]["prompt"]
    self_b = dict(B_GOOD, bridge="그 말씀을 마음에 새겨 두겠습니다.")      # 잇는 말에 코치 자신의 기억을 말하는 꼴
    (text, how), meta, llm = _bridge([self_b, B_GOOD])
    assert how == "llm_retry" and "bridge_self" in meta["rewrite"] and S.NOTES["self"] in llm.calls[1]["prompt"]
    (text, how), meta, _ = _bridge([self_b, self_b])
    assert "새겨" not in (text or "") and (text or "").endswith(B_GOOD["question"])


# ── A-4. 영역 시작 ────────────────────────────────────────────────────────────────────────────────────────
AREAS = ["organization_management", "performance_management", "people_management", "work_management", "self_management"]
RECVS = {
    "organization_management": "말씀하신 한 방향을 보게 하는 일은 저희가 보는 조직관리와 맥이 같습니다.",
    "performance_management": "목표를 숫자로 확인하는 일이라고 하신 부분은 저희 정의와도 맞닿아 있습니다.",
    "people_management": "저희도 각자의 강점을 살리는 일을 사람관리의 중심으로 봅니다.",
    "work_management": "일의 순서를 미리 잡아 두는 것이라는 말씀에 저희도 같은 생각입니다.",
    "self_management": "말씀을 들으니 저희가 보는 자기관리와 방향이 같습니다. 특히 스스로 속도를 조절한다는 대목이 그렇습니다.",
}
ANSWERS = {
    "organization_management": "팀이 한 방향을 보게 하는 일이라고 봅니다.",
    "performance_management": "목표를 숫자로 확인하는 일이라고 생각합니다.",
    "people_management": "각자의 강점을 살리는 일입니다.",
    "work_management": "일의 순서를 미리 잡아 두는 것입니다.",
    "self_management": "스스로 속도를 조절하는 일입니다.",
}


def test_p25_area_open_five_frames_in_area_order():
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    assert [k for k in COMPETENCY_FRAMEWORK if k != "supplementary"] == AREAS and [S.area_index(c) for c in AREAS] == [0, 1, 2, 3, 4]
    frames = [S.area_recv_frame(c, "Lucas") for c in AREAS]
    assert frames == ["말씀하신 …은(는) 저희가 보는 조직관리와 맥이 같습니다.", "…(이)라고 하신 부분은 저희 정의와도 맞닿아 있습니다.",
                      "저희도 …을(를) 사람관리의 중심으로 봅니다.", "…(이)라는 말씀에 저희도 같은 생각입니다.",
                      "말씀을 들으니 저희가 보는 자기관리와 방향이 같습니다. 특히 …."]
    assert S.area_recv_frame("people_management", "Ella") == "저희도 …을(를) 사람관리의 중심으로 봐요."
    bridges = [S.area_bridge(c, "Lucas") for c in AREAS]
    assert len(set(bridges)) == 5 and len({S.area_bridge(c, "Ella") for c in AREAS}) == 5       # 이음말도 영역마다 다르다
    assert all(not any(V.is_question(x) for x in V.split_sentences(b)) for b in bridges)
    for c in AREAS:
        assert S.area_recv_fits(RECVS[c], c), c
        assert not any(S.area_recv_fits(RECVS[c], o) for o in AREAS if o != c), c                # 다른 영역의 문형으로는 맞지 않는다


def test_p25_area_open_renders_each_area_with_its_frame_and_bridge():
    seen = []
    for c in AREAS:
        llm, meta = _LLM([{"receive": RECVS[c]}]), {}
        text, how = asyncio.run(S.render_area_open(llm, chapter=c, ask_text="이 영역을 어떤 일이라고 생각하십니까?", answer=ANSWERS[c],
                                                   anchor="최근에 그런 일이 있었습니까?", sub_names=["가", "나"], persona_name="Lucas", meta=meta))
        parts = text.split("\n\n")
        assert how == "llm" and parts[0] == RECVS[c] and parts[2] == f"{S.area_bridge(c, 'Lucas')} 최근에 그런 일이 있었습니까?", (c, text)
        assert meta["frame"] == S.area_index(c) and S.area_recv_frame(c, "Lucas") in llm.calls[0]["prompt"]
        assert '"bridge"' not in llm.calls[0]["prompt"]                                          # 이음말은 모델이 쓰지 않는다
        seen.append(parts[0].split()[0] + "…" + parts[0].rstrip(".").split()[-1])
    assert len(set(seen)) == 5, seen


def test_p25_area_open_one_quote_and_self_sense():
    assert S.one_quote("말씀하신 '방향'과 '참여'와 '적응'은 같습니다.") == ("말씀하신 '방향'과 참여와 적응은 같습니다.", 2)
    assert S.one_quote("말씀하신 '방향'은 같습니다.") == ("말씀하신 '방향'은 같습니다.", 0)
    c = "organization_management"
    kw = dict(chapter=c, ask_text="조직관리를 어떤 일이라고 생각하십니까?", answer=ANSWERS[c], anchor="최근에 그런 일이 있었습니까?", sub_names=["가"], persona_name="Lucas")
    self_r = "말씀하신 한 방향을 보게 하는 일이 귀에 들어왔는데 그것은 저희가 보는 조직관리와 맥이 같습니다."
    llm = _LLM([{"receive": self_r}, {"receive": RECVS[c]}])
    text, how = asyncio.run(S.render_area_open(llm, **kw))
    assert how == "llm_retry" and text.startswith(RECVS[c]) and S.NOTES["self"] in llm.calls[1]["prompt"]


# ── A-4. 영역 마무리 ──────────────────────────────────────────────────────────────────────────────────────
def test_p25_area_close_first_sentence_differs_by_area():
    th = [S.final_thanks(c, "Lucas") for c in AREAS]
    assert th == ["조직관리 이야기, 잘 들었습니다.", "성과관리에서 겪으신 일들을 두루 들었습니다.", "사람관리 쪽 장면들을 차례로 들었습니다.",
                  "일관리에 관한 경험을 여러 가지 들었습니다.", "자기관리까지 이야기를 충분히 들었습니다."]
    assert len({S.final_thanks(c, "Ella") for c in AREAS}) == 5 and all(x.endswith("들었어요.") for x in (S.final_thanks(c, "Ella") for c in AREAS))
    assert S.final_thanks(None, "Lucas") == S.FINAL_THANKS_FALLBACK["formal"]
    assert not any("감사" in x or "차분" in x or "하나하나" in x for x in th)                     # 감사 인사·답하는 태도를 말하지 않는다


def test_p25_final_notice_rotates_four_ways():
    nt = [S.final_notice(c, "Lucas") for c in AREAS]
    assert nt[:4] == ["하나만 가볍게 더 여쭙겠습니다.", "넘어가기 전에 한 가지만 더 여쭙겠습니다.", "끝으로 하나만 더 듣고 싶습니다.", "마무리하기 전에 하나만 여쭙겠습니다."]
    assert nt[4] == nt[0] and len(set(nt)) == 4                                                  # 네 가지를 돌려 쓴다(다섯째 영역은 첫째로 돌아온다)
    assert S.FINAL_NOTICES["formal"][0] == S.FINAL_NOTICE["formal"]                              # 첫째가 기존 문구
    # 뒤에 넘어갈 영역이 없는 마지막 영역에서는 '넘어가기 전에'를 쓰지 않는다
    assert S.final_notice("performance_management", "Lucas", last=True) == "하나만 가볍게 더 여쭙겠습니다."
    assert S.final_notice("work_management", "Lucas", last=True) == "마무리하기 전에 하나만 여쭙겠습니다."
    assert S.final_notice("performance_management", "Ella") == "넘어가기 전에 한 가지만 더 여쭤볼게요."


def test_p25_final_ask_and_close_use_fixed_first_sentence():
    convo = [("model", "최근에 되풀이되던 문제의 원인을 파고드신 일이 있습니까?"), ("user", "출고 오류가 이어져서 기록을 전부 뒤졌습니다."),
             ("model", "무엇을 찾으셨습니까?"), ("user", "인계 때 품번이 빠진다는 걸 찾았습니다.")]
    o = {"direction": "기록을 먼저 펼쳐 놓고 풀어 가시는 방식이 이어집니다.", "question": "같은 오류가 다시 나지 않게 따로 해 두신 것이 있었습니까?"}
    for c in AREAS:
        llm, meta = _LLM([o]), {}
        text, how = asyncio.run(S.render_final_ask(llm, chapter=c, sub_name="문제해결", convo=convo, fallback_q="다른 일이 있었습니까?", asked_qs=[],
                                                   sub_names=["문제해결"], persona_name="Lucas", meta=meta, last=(c == AREAS[-1])))
        assert how == "llm" and text == f"{S.final_thanks(c, 'Lucas')} {o['direction']}\n\n{S.final_notice(c, 'Lucas', last=(c == AREAS[-1]))} {o['question']}"
        assert '"thanks"' not in llm.calls[0]["prompt"]                                          # 첫 문장은 모델이 쓰지 않는다
        llm = _LLM([{"direction": o["direction"]}])
        head, how = asyncio.run(S.render_area_close(llm, convo=convo, persona_name="Lucas", chapter=c))
        assert how == "llm" and head == f"{S.final_thanks(c, 'Lucas')} {o['direction']}"
    bad = dict(o, direction="기록을 펼쳐 놓고 풀어 가시던 장면이 눈에 선합니다.")                    # 방향 문장에 코치 자신의 감각 — 다시 쓰고, 남으면 뺀다
    llm, meta = _LLM([bad, bad]), {}
    text, how = asyncio.run(S.render_final_ask(llm, chapter=AREAS[0], sub_name="문제해결", convo=convo, fallback_q="다른 일이 있었습니까?", asked_qs=[],
                                               sub_names=["문제해결"], persona_name="Lucas", meta=meta))
    assert how == "fallback:direction:self" and text == f"{S.final_thanks(AREAS[0], 'Lucas')}\n\n{S.final_notice(AREAS[0], 'Lucas')} {o['question']}"


def test_p25_route_passes_area_and_last_to_closing_turns():
    from diag_project.routes import diagnoses as D
    src = inspect.getsource(D._submit_message_phase3a)
    # (P26-14) 두 호출에 n_heard 인자가 더해졌다 — 닫는 괄호까지 단정하지 않는다
    assert "last=not _get_next_chapter(chapter)," in src and "meta=_meta_c1, chapter=chapter," in src


# ── A-6. 팀 밖 확산 질문 ──────────────────────────────────────────────────────────────────────────────────
SP_CASE = [("model", "팀원이 이의를 제기한 적이 있습니까?"),
           ("user", "한 팀원이 확대 목표는 그대로인데 이수율 개선에 집중하면 일정이 늦어지지 않느냐고 물었습니다. 저는 이수율 70% 기준을 정하고 단계적으로 넓히자고 했습니다."),
           ("model", "이렇게 만든 점검 기준이 팀 밖의 다른 팀이나 부서로까지 이어진 적이 있습니까?"),
           ("user", "아직 공식 기준으로 확대되지는 않았습니다. 다만 운영부서와 협의할 때 이수율 70% 기준과 점검 방식을 공유했습니다.")]


def test_p25_spread_note_recorded_only_after_beyond_question():
    n = V.spread_note("organization_management", "1", 12, SP_CASE)
    assert n == {"chapter": "organization_management", "tag": "1", "turn": 12, "a": SP_CASE[3][1], "about": SP_CASE[1][1]}
    assert V.spread_note("organization_management", "1", 12, SP_CASE[:2]) is None                 # 바로 앞 코치 턴이 팀 밖을 묻지 않았다
    assert V.spread_note("organization_management", None, 12, SP_CASE) is None and V.spread_note("x", "1", 1, []) is None
    assert V.case_tag({"idx": 2}) == "2" and V.case_tag({"idx": 1, "kind": "sweep"}) == "sweep1" and V.case_tag({}) is None
    notes = V.add_spread_note(None, n)
    assert notes == [n] and V.add_spread_note(notes, dict(n, a="고쳐 말한 답")) == [dict(n, a="고쳐 말한 답")]      # 같은 사례의 기록은 뒤의 것으로
    assert len(V.add_spread_note([dict(n, tag=str(i)) for i in range(20)], dict(n, tag="x"))) == V.SPREAD_NOTE_MAX
    assert V.spread_note_for(notes, "organization_management", 1) == n and V.spread_note_for(notes, "performance_management", "1") is None
    assert V.spread_ref(n) == {"chapter": "organization_management", "tag": "1", "turn": 12} and V.spread_ref(None) is None


def test_p25_spread_candidates_are_other_area_notes_for_the_judge():
    notes = [V.spread_note("organization_management", "1", 12, SP_CASE)]
    opening = "네, 온라인 사전학습을 확대할 때 팀원마다 목표가 달랐습니다. 저는 이수율 70% 기준을 먼저 정하고 단계적으로 넓히자고 했습니다."
    cands = V.spread_candidates(opening, notes, "performance_management")
    assert list(cands) == ["x0"] and cands["x0"] == notes[0]["about"]                             # 판정 호출에는 그 일에서 리더가 한 말을 넘긴다
    assert V.spread_candidates(opening, notes, "organization_management") == {}                   # 같은 영역의 기록은 영역 안 판별(repeat_of)이 본다
    assert V.spread_candidates("점심에 산책을 하고 저녁에는 일찍 잡니다.", notes, "self_management") == {}      # 낱말이 겹치지 않으면 후보가 아니다
    assert V.spread_note_by_key(notes, "x0") == notes[0] and V.spread_note_by_key(notes, "x3") is None and V.spread_note_by_key(notes, "1") is None
    many = notes + [dict(notes[0], chapter="people_management", tag=str(i)) for i in range(4)]
    assert len(V.spread_candidates(opening, many, "performance_management")) == V.SPREAD_CAND_MAX


def test_p25_render_s_does_not_ask_beyond_again_when_heard():
    case = [("model", "생각이 다른 목표를 하나로 맞추신 적이 있습니까?"), ("user", "팀원마다 목표가 달라서 이수율 70% 기준을 먼저 정하고 넓히자고 했습니다."),
            ("model", "그 기준은 어떻게 정하셨습니까?"), ("user", "시범 운영 결과를 놓고 팀원들과 의견이 갈려서 세 번 회의를 했습니다.")]
    kw = dict(mode="wrap", chapter="performance_management", sub_name="목표설정", case=case, persona_name="Lucas", beyond_n=0)
    beyond = "의견이 갈려 회의를 거듭하셨으니 쉽지 않으셨겠습니다. 이 기준이 팀 밖의 다른 부서에서도 쓰인 적이 있습니까?"
    team = "의견이 갈려 회의를 거듭하셨으니 쉽지 않으셨겠습니다. 그 기준은 지금도 팀에서 쓰고 계십니까?"
    llm, meta = _LLM([beyond]), {}                                 # 앞에서 들은 적이 없으면 깊은 사례의 마무리 턴에서 물을 수 있다
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (beyond, "llm") and meta["plan"] == "free" and "spread_prior" not in meta
    assert V.SPREAD_PRIOR_LINE not in llm.calls[0]["system_instruction"]
    llm, meta = _LLM([beyond, team]), {}                           # 같은 일에 대해 이미 들었다 — 지시문에 알리고, 그래도 물으면 한 번 다시 쓴다
    assert asyncio.run(V.render_s(llm, meta=meta, spread_heard=True, **kw)) == (team, "llm_retry")
    assert meta["plan"] == "prior" and meta["spread_prior"] == 1 and "again" in meta["rewrite"]
    assert V.SPREAD_PRIOR_LINE in llm.calls[0]["system_instruction"]
    llm, meta = _LLM([beyond, beyond]), {}                         # 다시 써도 물으면 그 마무리 턴은 내지 않는다
    assert asyncio.run(V.render_s(llm, meta=meta, spread_heard=True, **kw)) == (None, "miss:again")
    # 리더가 이 사례에서 팀 밖을 다시 말해도(종전: 그 확산에서 한 일을 묻는다) 이미 들은 일이면 묻지 않는다
    case2 = case[:3] + [("user", "운영부서에도 이 기준을 공유해서 다른 부서에서도 참고하고 있습니다. 다만 의견이 갈려 회의를 세 번 했습니다.")]
    llm, meta = _LLM([team]), {}
    asyncio.run(V.render_s(llm, meta=meta, spread_heard=True, **{**kw, "case": case2}))
    assert meta["plan"] == "prior"
    llm, meta = _LLM([team]), {}
    asyncio.run(V.render_s(llm, meta=meta, **{**kw, "case": case2}))
    assert meta["plan"] == "own"


def test_p25_route_wires_spread_notes_into_judge_and_render():
    from diag_project.routes import diagnoses as D
    from diag_project.services import bei_engine as B
    src = inspect.getsource(D._submit_message_phase3a)
    assert "_cv2.spread_note(chapter, _cv2.case_tag(_ep), _turn_index_b, _tr)" in src and "_cv2.add_spread_note(" in src
    assert "_cv2.spread_candidates(_bei_user_text, _store.get(_cv2.SPREAD_NOTE_KEY), chapter)" in src
    assert "closed_cases=({**_cands_r, **_xc_r} or None)" in src                                  # 같은 판정 호출의 후보 — 추가 호출 없음
    assert '_ep["spread_ref"] = _ref_sp' in src and src.count('spread_heard=bool(') == 2          # 사례 안 턴(판정 뒤 호출 · 선행 호출) 둘 다
    assert 'if _v2_prior["text"] is not None or _v2_spread_new["on"]:' in src                     # 판정 전에 시작한 호출은 버린다
    assert V.SPREAD_NOTE_KEY in B.LEDGER_KEYS                                                     # 턴이 실패해 되돌릴 때 함께 되돌린다
    store = {V.SPREAD_NOTE_KEY: [{"chapter": "a", "tag": "1"}]}
    snap = B.snapshot(store)
    store[V.SPREAD_NOTE_KEY].append({"chapter": "b", "tag": "2"})
    assert B.restore(store, snap)[V.SPREAD_NOTE_KEY] == [{"chapter": "a", "tag": "1"}]


def test_p25_spread_answer_joins_the_case_evidence():
    """다시 묻지 않은 사례의 근거에 앞에서 들은 답을 잇는다 — 다른 영역의 답이면 '(조직관리 대화에서) ' 표기를 붙인다."""
    from types import SimpleNamespace as NS

    from diag_project.services import episode_context as E
    note = V.spread_note("organization_management", "1", 12, SP_CASE)
    store = {"spread_notes": [note],
             "episodes": {"performance_management": [{"idx": 1, "kind": "episode", "first_turn_index": 40, "opener_sub": "목표설정", "status": "done",
                                                       "spread_ref": V.spread_ref(note)},
                                                      {"idx": 2, "kind": "episode", "first_turn_index": 50, "opener_sub": "문제해결", "status": "done"}],
                          "organization_management": [{"idx": 1, "kind": "episode", "first_turn_index": 10, "opener_sub": "전략적 사고", "status": "done",
                                                       "spread_ref": V.spread_ref(note)}]}}
    msgs = [NS(role="user", content="팀원마다 목표가 달라서 이수율 70% 기준을 먼저 정했습니다.", event_id="e1", turn_index=40),
            NS(role="user", content="출고 오류의 원인을 찾았습니다.", event_id="e2", turn_index=50),
            NS(role="user", content="이의를 받고 단계적으로 넓히자고 했습니다.", event_id="e0", turn_index=10)]
    events = [NS(id="e0", chapter="organization_management", summary="사례 1: 확대", mapped_subcompetency="전략적 사고"),
              NS(id="e1", chapter="performance_management", summary="사례 1: 목표", mapped_subcompetency="목표설정"),
              NS(id="e2", chapter="performance_management", summary="사례 2: 원인", mapped_subcompetency="문제해결")]
    idx = {e["id"]: e for e in E.build_episode_index(msgs, events, store)}
    assert idx["e1"]["leader_texts"][-1] == f"(조직관리 대화에서) {note['a']}" and idx["e1"]["text"].endswith(note["a"])
    assert idx["e2"]["leader_texts"] == ["출고 오류의 원인을 찾았습니다."]                           # 가리킴이 없는 사례는 그대로
    assert idx["e0"]["leader_texts"][-1] == note["a"]                                              # 같은 영역의 답이면 표기 없이
    assert E._strip_source_tag(idx["e1"]["leader_texts"][-1]) == note["a"]
    assert [e["leader_texts"] for e in E.build_episode_index(msgs, events, None)][1] == ["팀원마다 목표가 달라서 이수율 70% 기준을 먼저 정했습니다."]


# ── A-7. 라포의 짧은 답 · 종료 문구 ───────────────────────────────────────────────────────────────────────
def test_p25_rapport_bright_receive():
    assert all(len(v) == 2 and len(set(v)) == 2 for v in I.RAPPORT_BRIGHT_RECEIVE.values()) and set(I.RAPPORT_BRIGHT_RECEIVE) == set(I.RAPPORT_SHORT_RECEIVE)
    assert I.rapport_short_receive("Lucas", "즐겁게", "") == "좋습니다."                           # 12/9 실세션: '즐겁게' → '네.'
    assert I.rapport_short_receive("Lucas", "즐겁게", "좋습니다. 점심은 드셨습니까?") == "반가운 말씀입니다."      # 바로 앞 턴이 같은 말로 시작했으면 둘째
    assert I.rapport_short_receive("Ella", "좋아요", "") == "좋네요." and I.rapport_short_receive("Michael", "맛있게 먹었어", "") == "좋네요."
    for a in ("응", "네", "없어", "글쎄", "안 좋아", "좋지 않아"):                                   # 긍정이 아닌 답은 종전대로
        assert I.rapport_short_receive("Lucas", a, "") == "네." and not I.is_bright_answer(a), a
    assert I.rapport_short_receive("Lucas", "그냥 그래", "") == "그런 날도 있습니다." and I.rapport_short_receive("Lucas", "별로 안 좋아", "") == "그런 날도 있습니다."
    from diag_project.services.persona_register import register_violations
    for name, pool in I.RAPPORT_BRIGHT_RECEIVE.items():
        for s in pool:
            assert not register_violations(V.formal_alias(name), s), (name, s)


def test_p25_lucas_final_closing_without_one_scene_line():
    assert "오늘 짚은 장면 하나면 충분합니다" not in I.FINAL_CLOSINGS["Lucas"]
    assert I.FINAL_CLOSINGS["Lucas"] == "긴 시간 감사합니다. 오늘 내용은 결과 리포트로 정리됩니다. '진단 완료 및 결과 보기'에서 확인하시면 됩니다."
    assert not any("장면 하나면 충분" in (x if isinstance(x, str) else " ".join(x)) for x in I.FINAL_CLOSINGS.values())


# ── (2026-12-09 P25-1) 종료 문구의 바람 문장 삭제 · 팀 밖 질문 판별에 두 꼴 추가 ─────────────────────────
# p25 확인 시뮬 전문에서 옮긴 두 턴(코치의 말)과 그 답 — Lucas 성과관리 사례 1, Ella 조직관리 사례 2
P251_LUCAS_Q = "점검을 그대로 맡기고 표를 함께 쓰고 계시는군요. 그 표를 쓰는 방식은 이기획 팀원 외에 팀 안팎의 다른 분들과도 함께 쓰고 계십니까?"
P251_LUCAS_A = "지금은 팀원 넷 모두 분기마다 늦은 건을 표로 적어 두고 면담 때 같이 보고 있습니다. 다만 팀 밖으로는 이어지지 않아서, 이 표는 우리 팀 안에서만 쓰고 있습니다."
P251_ELLA_Q = "실적이 낮아 보일 수 있다는 걱정을 안고 가셨네요. 이 교재를 쓰는 대상이나 범위가 팀 안으로 한정됐는지, 확인해 볼 수 있을까요?"
P251_ELLA_A = "교재에 넣을 사례는 제가 직접 검토해 골랐지만, 이 교재를 팀 밖에도 쓰도록 하지는 않았습니다. 팀 밖으로는 가지 않았고, 지금도 과정별 담당이 분기마다 교재에 넣을 것을 같이 고르는 방식으로 팀 안에서만 쓰이고 있습니다."


def test_p251_beyond_catches_the_two_p25_turns():
    assert V.asks_beyond(P251_LUCAS_Q) and V.asks_beyond(P251_ELLA_Q)
    assert "beyond" in V.asked_kinds(P251_LUCAS_Q) and "beyond" in V.asked_kinds(P251_ELLA_Q)      # 그 사례에서 이미 물은 것으로 세어진다
    # 같은 꼴의 다른 말씨
    assert V.asks_beyond("그 양식은 팀 안에만 한정해서 쓰고 계십니까?") and V.asks_beyond("그 기준이 팀 안팎에서 같이 쓰이고 있나요?")
    # 팀 안의 일을 묻는 말은 걸리지 않는다
    for q in ("그 표를 팀 안에서는 어떻게 쓰고 계십니까?", "팀원들과는 그 기준을 어떻게 나누셨습니까?", "그 자리에서 팀원들은 어떻게 반응했어요?"):
        assert not V.asks_beyond(q), q
    # 평서문에 든 말은 질문이 아니라 걸리지 않는다
    assert not V.asks_beyond("팀 안팎으로 두루 쓰이고 있다는 말씀이시군요. 그때 가장 먼저 하신 일은 무엇입니까?")


def test_p251_those_answers_are_recorded_as_spread_notes():
    for ch, q, a in (("performance_management", P251_LUCAS_Q, P251_LUCAS_A), ("organization_management", P251_ELLA_Q, P251_ELLA_A)):
        case = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "네, 작년 평가 때 그런 일이 있었습니다."), ("model", q), ("user", a)]
        n = V.spread_note(ch, "1", 13, case)
        assert n and n["a"] == a and n["chapter"] == ch, (ch, n)


def test_p251_final_closings_carry_no_coach_wish():
    import re
    wish = re.compile(r"바랍니다|바라요|바랄게요|좋겠어요|좋겠습니다|기원")
    rows = dict(I.FINAL_CLOSINGS, _default=I._FINAL_DEFAULT)
    for name, text in rows.items():
        text = text if isinstance(text, str) else " ".join(text)
        assert not wish.search(text), (name, text)
        assert "진단 완료 및 결과 보기" in text, name                      # 안내는 그대로
    assert I.FINAL_CLOSINGS["Ella"] == "오랜 시간 함께해 주셔서 고마워요. 오늘 들려주신 이야기는 결과 리포트로 정리해 드릴게요. '진단 완료 및 결과 보기'를 누르시면 보실 수 있어요."   # (P27-1) '바로' 뺌
    assert "곁에 머물러" not in I.final_closing_message("Ella") and "조용히 남아" not in I.final_closing_message("Olivia")
    assert I.final_closing_message("없는 코치") == I._FINAL_DEFAULT
    # (P25-1 판정) Jessica 의 끝 문장(전망을 단정하는 꼴)도 뺐다 — 모든 종료 문구가 리포트 안내 문장으로 끝난다
    assert I.FINAL_CLOSINGS["Jessica"] == "긴 시간 감사합니다. 오늘 대화는 결과 리포트로 정리됩니다. '진단 완료 및 결과 보기'에서 확인하실 수 있습니다."
    for name, text in rows.items():
        assert "진단 완료 및 결과 보기" in V.split_sentences(text)[-1], (name, text)
