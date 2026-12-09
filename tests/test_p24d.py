"""(2026-12-09 P24-3 A) 1차 샘플 방식 — 받는 말 검사 · 넘어가는 턴 · 영역 시작 · 영역 마무리('하나만 더') · 합쇼체 통일.

V2 + Sonnet 경로에서만 쓰는 장치들이다. LLM 은 가짜로 바꿔 부른다(비용 0).
"""
import asyncio
import inspect
import json

import pytest

from diag_project.services import bei_engine as B
from diag_project.services import coach_s1 as S
from diag_project.services import coach_v2 as V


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


ANS = "지난달 출고가 밀려서 야간조에 물량 삼백 상자를 넘기기로 정했고 반장과 교대표를 새로 짰습니다."
CASE = [("model", "최근에 창고 일정을 다시 짜신 적이 있습니까?"), ("user", ANS)]
Q = "그 뒤 창고에서는 무엇이 달라졌습니까?"


# ── 1. 받는 말 검사 ────────────────────────────────────────────────────────────────────────────────────────
def test_p24d_recv_of_and_keys():
    t = f"급하게 정하시느라 마음이 바쁘셨겠습니다. {Q}"
    assert V.recv_of(t) == ["급하게 정하시느라 마음이 바쁘셨겠습니다."] and V.recv_of(Q) == []
    assert V.recv_end_key("조율이 쉽지 않으셨겠습니다.") == "겠" and V.recv_end_key("그 순간이 그려집니다.") == "그려"
    assert V.recv_end_key("정해 두셨다는 점이 남습니다.") == "남" and V.recv_end_key("한 걸음은 떼신 셈입니다.") == "셈입니다"
    assert "쉽지않" in V.recv_keys("말을 꺼내기 쉽지 않으셨겠습니다.") and "가볍지않" in V.recv_keys("마음이 가볍지만은 않았겠습니다.")
    assert V.prior_recvs([Q, t, "네, 알겠습니다."]) == ["급하게 정하시느라 마음이 바쁘셨겠습니다."]      # 질문만 있는 턴·질문 없는 턴은 세지 않는다


def test_p24d_recv_issues_each_kind():
    ok = "급하게 정하시느라 마음이 바쁘셨겠습니다."
    assert V.recv_issues(f"{ok} {Q}", ANS) == []
    assert V.recv_issues(Q, ANS) == ["no_recv"]
    assert V.recv_issues(Q, "네") == [] and V.recv_issues(Q, "") == []                                    # 받을 내용이 없는 답 — 받는 말이 없어도 걸지 않는다
    assert V.recv_issues(f"{ok} 손이 많이 가는 일이었습니다. {Q}", ANS) == ["recv_many"]
    long_r = "출고가 한꺼번에 몰린 그 주에 주간조만으로 버티기 어렵다고 보고 일정을 통째로 다시 잡아야 했던 그 며칠이 꽤 길게 느껴지셨겠습니다."
    assert len(long_r.split()) > V.RECV_MAX_EOJEOL and "recv_long" in V.recv_issues(f"{long_r} {Q}", ANS)
    copy_r = "출고가 밀려 야간조에 물량 삼백 상자를 넘기고 교대표까지 짜셨습니다."
    assert "recv_copy" in V.recv_issues(f"{copy_r} {Q}", ANS)
    assert "recv_eval" in V.recv_issues(f"빠르고 훌륭한 판단이었습니다. {Q}", ANS)


def test_p24d_recv_other_mind_true_and_false_positives():
    # 리더가 아닌 사람의 속마음을 단정한 것
    for bad in ("열심히 낸 결과물에 기준이 하나 더 붙으니 그 팀원은 서운했겠습니다.",
                "한꺼번에 다 하자는 말이 아니라서 팀원들이 한시름 놓았겠습니다.",
                "반장은 갑자기 바뀐 표를 받고 당황했을 것 같습니다."):
        assert V.recv_other_mind(bad), bad
    # 리더 본인의 마음(높임 '-시-')·사람이 주어가 아닌 문장·속마음 낱말이 없는 문장은 걸리지 않는다
    for good in ("개강을 코앞에 두고 소식이 끊겼으니 마음이 몹시 급하셨겠습니다.",
                 "팀원들 앞에서 그 말을 꺼내기가 쉽지 않으셨겠습니다.",
                 "결과를 놓고 마주 앉은 그 회의 자리가 가볍지 않았겠습니다.",
                 "반장은 교대표를 그날 받았습니다.",
                 "네, 알겠습니다."):
        assert not V.recv_other_mind(good), good


def test_p24d_recv_repeat_and_same_end():
    """(P25 A-4) '같은 표현 영역당 두 번'·'바로 앞과 같은 끝맺음' 제한을 '세 번 연달아 같은 꼴 금지'로 풀었다."""
    a, b = "말을 꺼내기 쉽지 않으셨겠습니다.", "그 자리가 쉽지 않은 자리였습니다."
    c = "돌려 말하기도 쉽지 않은 때였을 법합니다."
    assert V.recv_issues(f"{c} {Q}", ANS, [a]) == []                                                       # 같은 표현 두 번째 — 된다
    assert V.recv_issues(f"{c} {Q}", ANS, [a, b]) == ["recv_run"]                                          # 세 번 연달아 같은 표현 — 다시 쓴다
    assert V.recv_issues(f"마음이 급하셨겠습니다. {Q}", ANS, [b, a]) == []                                  # 바로 앞과 같은 끝맺음 — 두 번째는 된다
    assert V.recv_issues(f"마음이 급하셨겠습니다. {Q}", ANS, [a, "손이 많이 가셨겠습니다."]) == ["recv_run"]   # 세 번 연달아 같은 끝맺음
    assert V.recv_issues(f"마음이 급하셨겠습니다. {Q}", ANS, [a, b]) == []                                  # 사이에 다른 꼴이 끼면 된다
    assert V.recv_issues(f"그 장면이 그려집니다. {Q}", ANS, []) == ["recv_self"]                            # (P25 A-1) 코치 자신의 감각을 말하는 꼴


def test_p24d_first_sample_shapes_pass():
    """1차 샘플(p24_sample_org_perf.md)에 나온 꼴 — 리더가 어려움을 말한 답에서는 한 문장씩 놓고 보면 걸리지 않는다.
    (P25) 답에 어려움이 없으면 공감하는 말은 지어 붙인 것(recv_invent), 코치 자신의 감각을 말하는 꼴은 어느 답에서나 걸린다(recv_self)."""
    hard_ans, plain_ans = "네, 그랬습니다. 반대가 있어서 기준을 팀원들과 다시 정했습니다.", "네, 그랬습니다. 기준을 팀원들과 정했습니다."
    for r in ("반대가 나올 만한 자리에서 결정을 내리기까지 조율이 쉽지 않으셨겠습니다.",
              "기준선 하나를 정하는 자리는 늘 조심스러웠을 것 같습니다.",
              "공유해 두신 것만으로도 일단 한 걸음은 떼신 셈입니다."):
        assert V.recv_issues(f"{r} {Q}", hard_ans) == [], r
    for r in ("반대가 나올 만한 자리에서 결정을 내리기까지 조율이 쉽지 않으셨겠습니다.",
              "기준선 하나를 정하는 자리는 늘 조심스러웠을 것 같습니다."):
        assert V.recv_issues(f"{r} {Q}", plain_ans) == ["recv_invent"], r
    assert V.recv_issues(f"공유해 두신 것만으로도 일단 한 걸음은 떼신 셈입니다. {Q}", plain_ans) == []
    for r in ("숫자가 나온 뒤에도 조심스럽게 넓히자고 말씀하셨던 순간이 그려집니다.", "미리 멈출 선까지 정해 두셨다는 점이 남습니다."):
        assert "recv_self" in V.recv_issues(f"{r} {Q}", hard_ans), r


def test_p24d_drop_recv():
    t = f"마음이 급하셨겠습니다. 손이 많이 갔겠습니다. {Q}"
    assert V.drop_recv(t) == Q and V.drop_recv(t, keep_first=True) == f"마음이 급하셨겠습니다. {Q}"
    assert V.drop_recv(Q) == Q


# ── 2. 사례 안 턴(render_s) — 받는 말 + 질문 ───────────────────────────────────────────────────────────────
def test_p24d_render_s_mid_recv_rewrite_and_drop():
    kw = dict(mode="mid", chapter="work_management", sub_name="자원 및 시간관리", case=CASE, persona_name="Jessica")
    ok = f"급하게 정하시느라 마음이 바쁘셨겠습니다. {Q}"
    llm, meta = _LLM([ok]), {}
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (ok, "llm") and meta["recv"] == 1 and "rewrite" not in meta
    llm, meta = _LLM([Q, ok]), {}                                                                           # 받는 말이 없으면 한 번 다시 쓴다
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (ok, "llm_retry") and meta["rewrite"] == "no_recv"
    assert V.RETRY_NOTES["no_recv"] in llm.calls[1]["prompt"]
    other = f"갑자기 바뀐 표를 받고 반장은 당황했겠습니다. {Q}"
    llm, meta = _LLM([other, other]), {}                                                                    # 남의 속마음 단정이 다시 쓴 뒤에도 남으면 받는 말을 떼고 질문만
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (Q, "llm_retry") and meta["recv_drop"] == "recv_other" and meta["recv"] == 0
    many = f"급하게 정하시느라 마음이 바쁘셨겠습니다. 손이 많이 가는 일이었습니다. {Q}"
    llm, meta = _LLM([many, many]), {}                                                                      # 받는 말이 두 문장이면 첫 문장만
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (ok, "llm_retry") and meta["recv_cut"] == 1
    said = ["말을 꺼내기 쉽지 않으셨겠습니다. 그때 무엇부터 하셨습니까?", "손이 많이 가셨겠습니다. 그다음에는 누구와 이야기하셨습니까?"]
    llm, meta = _LLM([ok, f"손이 많이 가는 며칠이었을 법합니다. {Q}"]), {}                                   # (P25 A-4) 바로 앞 두 번과 같은 끝맺음 — 세 번 연달아
    assert asyncio.run(V.render_s(llm, meta=meta, coach_said=said, **kw))[1] == "llm_retry" and meta["rewrite"] == "recv_run"
    llm1, meta1 = _LLM([ok]), {}                                                                            # 바로 앞 한 번과 같은 끝맺음은 그대로 낸다
    assert asyncio.run(V.render_s(llm1, meta=meta1, coach_said=said[:1], **kw)) == (ok, "llm") and "[이번 받는 말에 쓰지 않을 꼴" not in llm1.calls[0]["prompt"]
    # (P24-4 3 → P25 A-4) 앞의 받는 말은 문장째 넣지 않고 '쓰지 않을 꼴'(바로 앞 두 번이 같은 꼴일 때만)로 처음 지시에 넘긴다
    assert "[이번 받는 말에 쓰지 않을 꼴" in llm.calls[0]["prompt"] and "- 끝맺음: …겠습니다" in llm.calls[0]["prompt"]
    assert "앞의 받는 말들" not in llm.calls[0]["prompt"] and "말을 꺼내기 쉽지 않으셨겠습니다." not in llm.calls[0]["prompt"]


def test_p24d_prompt_has_receive_rules_and_no_notice():
    mid, wrap = V.build_system_s("mid", "Jessica"), V.build_system_s("wrap", "Jessica", can_close=True)
    for line in V.S1_RECV_LINES.strip().splitlines():
        assert line in mid and line in wrap
    assert "이번에는 질문만" not in mid and "받는 말 한 문장" in mid and "확인 질문 한 문장" in wrap
    wkw = dict(mode="wrap", chapter="work_management", sub_name="자원 및 시간관리", case=CASE, persona_name="Jessica", coach_said=[])
    out = f"급하게 정하시느라 마음이 바쁘셨겠습니다. 그 교대표는 지금도 쓰고 계십니까?"
    assert asyncio.run(V.render_s(_LLM([out]), **wkw)) == (out, "llm")                                      # 고정 알림을 끼우지 않는다
    assert all(n not in out for n in V.WRAP_NOTICES["formal"])


# ── 3. 말투 — 합쇼체 코치는 질문도 합쇼체 ─────────────────────────────────────────────────────────────────
def test_p24d_formal_alias_and_lucas_voice():
    from diag_project.services.align_render import definition_sentence
    from diag_project.services.persona_register import register_of
    from diag_project.services.persona_voice import voice_question
    assert V.formal_alias("Lucas") == "Jessica" and V.formal_alias("Jessica") == "Jessica" and V.formal_alias("Daniel") == "Daniel"
    assert V.formal_alias("Ella") == "Ella" and V.formal_alias(None) is None
    assert register_of("Lucas") != "formal"                                                                  # 등록표는 그대로 — Haiku 경로는 종전대로
    assert V.build_system_s("mid", "Lucas") == V.build_system_s("mid", "Jessica")
    for src in ("팀의 성과를 어떤 숫자로 볼지 정하고 그 숫자로 점검해 오신 일, 근래에 있으세요?",
                "자료나 숫자를 근거로 팀의 방향이나 계획을 바꾸신 적, 최근에 있으셨어요?"):
        out = voice_question("Lucas", src)
        assert out.endswith("니까?") and "나요" not in out and "어요" not in out, out
    kw = dict(mode="mid", chapter="work_management", sub_name="자원 및 시간관리", case=CASE, persona_name="Lucas")
    yo = "급하게 정하시느라 마음이 바쁘셨겠습니다. 그 뒤 창고에서는 무엇이 달라졌나요?"
    llm, meta = _LLM([yo, f"급하게 정하시느라 마음이 바쁘셨겠습니다. {Q}"]), {}
    assert asyncio.run(V.render_s(llm, meta=meta, **kw))[0].endswith(Q) and len(llm.calls) == 2              # Lucas 의 '-나요?' 는 다시 쓴다
    d = definition_sentence("organization_management", "Lucas")
    assert d.startswith("저희는 조직관리를 '") and d.endswith("'으로 봅니다.")


# ── 4. 넘어가는 턴 ────────────────────────────────────────────────────────────────────────────────────────
NEXT_Q = "자료나 숫자를 근거로 팀의 방향이나 계획을 바꾸신 적이 최근에 있었습니까?"


def _bridge(outs, **kw):
    llm, meta = _LLM(outs), {}
    args = dict(case=CASE, next_q=NEXT_Q, persona_name="Jessica", coach_said=[], prior_opens=[], sub_names=["전략적 사고", "혁신적 사고"], meta=meta)
    args.update(kw)
    return asyncio.run(S.render_bridge(llm, **args)), meta, llm


def test_p24d_bridge_ok_and_call():
    good = {"closing": "교대표를 반장과 새로 짜셨군요.", "bridge": "이번에는 숫자 이야기로 가 보겠습니다.",
            "question": "자료나 숫자를 보고 팀의 계획을 바꾸신 일이 근래에 있었습니까?"}
    (text, how), meta, llm = _bridge([good])
    assert how == "llm" and text == " ".join(good.values()) and meta["eojeol"] <= S.BRIDGE_MAX_EOJEOL and meta["closing"] == 1
    c = llm.calls[0]
    assert c["call_type"] == "coach_s1_bridge" and NEXT_Q in c["prompt"] and "마흔다섯 어절" in c["prompt"]
    assert not __import__("re").findall(r"[\"“]([^\"”{}:,…]{6,})[\"”]", c["prompt"].split("출력:")[0].split("[방금 끝난 이야기")[0])


def test_p24d_bridge_fixed_phrase_and_link_and_sub_name():
    good = {"closing": "교대표를 반장과 새로 짜셨군요.", "bridge": "이번에는 숫자 이야기로 가 보겠습니다.",
            "question": "자료나 숫자를 보고 팀의 계획을 바꾸신 일이 근래에 있었습니까?"}
    fixed = dict(good, closing="네, 잘 들었습니다.")
    (text, how), meta, llm = _bridge([fixed, good])
    assert how == "llm_retry" and meta["rewrite"] == "fixed" and S.NOTES["fixed"] in llm.calls[1]["prompt"]
    (text, how), meta, _ = _bridge([fixed, dict(good, bridge="이번에는 다른 일을 여쭙겠습니다.")])                # 고정 문구가 다시 쓴 뒤에도 남으면 그 턴을 내지 않는다(호출자가 종전 넘김말로)
    assert text is None and how == "miss:fixed"
    link = dict(good, question="그 교대표를 짤 때 자료나 숫자를 보고 계획을 바꾸신 일이 있었습니까?")              # 앞 이야기의 일인 것처럼 잇는 질문
    (text, how), meta, _ = _bridge([link, good])
    assert how == "llm_retry" and meta["rewrite"] == "link" and text.endswith(good["question"])
    (text, how), meta, _ = _bridge([link, link])
    assert how == "llm_retry" and meta["left"] == "link"                                                    # 무른 결함은 남으면 그대로 내고 기록한다
    named = dict(good, bridge="이번에는 전략적 사고 쪽을 여쭙겠습니다.")
    (text, how), meta, _ = _bridge([named, named])
    assert text is None and how == "miss:sub_name"
    two = dict(good, question="자료를 보고 계획을 바꾸신 일이 있었습니까? 그때 무엇을 보셨습니까?")
    (text, how), meta, _ = _bridge([two, two])
    assert text is None and how == "miss:two_q"
    assert _bridge(["JSON 이 아닌 글", "또 아닌 글"])[0] == (None, "miss:parse")


def test_p24d_bridge_closing_checks_and_long():
    good = {"closing": "교대표를 반장과 새로 짜셨군요.", "bridge": "이번에는 숫자 이야기로 가 보겠습니다.",
            "question": "자료나 숫자를 보고 팀의 계획을 바꾸신 일이 근래에 있었습니까?"}
    other = dict(good, closing="갑자기 바뀐 표를 받고 반장은 당황했겠습니다.")
    (text, how), meta, _ = _bridge([other, other])
    assert how == "llm_retry" and meta["closing_drop"].startswith("recv_other") and text == f"{good['bridge']} {good['question']}" and meta["closing"] == 0
    long_o = dict(good, bridge="이번에는 결정을 내릴 때 무엇을 근거로 삼으시는지, 그 가운데서도 숫자와 자료를 어떻게 보시는지, 평소에 어디까지 챙겨 보시는지, "
                               "그리고 그 과정에서 팀과 무엇을 나누시는지, 또 그렇게 나눈 것이 다음 일에 어떻게 쓰이는지 그쪽 이야기를 하나씩 차례로 여쭙겠습니다.")
    (text, how), meta, _ = _bridge([long_o, good])
    assert how == "llm_retry" and "long" in meta["rewrite"]


def test_p24d_bridge_stub_and_no_material(monkeypatch):
    assert _bridge([], case=[])[0] == (None, "miss:no_material")
    monkeypatch.setenv("FM_LLM_STUB", "1")
    assert asyncio.run(S.render_bridge(None, case=CASE, next_q=NEXT_Q, persona_name="Jessica")) == (None, "stub")


# ── 5. 영역 시작 ──────────────────────────────────────────────────────────────────────────────────────────
SUBS = ["비전 제시 및 공유", "전략적 사고", "변화관리(변화지향)", "혁신적 사고"]
ASK = "'조직관리'를 리더님은 어떤 일이라고 생각하십니까?"
DEF_ANS = "팀이 한 방향을 보게 하고, 여건이 달라지면 그 방향을 다시 잡는 일이라고 봅니다."
ANCHOR = "새로운 방향에 확신이 서지 않던 팀원들과 뜻을 맞추신 일이 최근에 있었습니까?"


def _open(outs, persona="Jessica", **kw):
    llm, meta = _LLM(outs), {}
    args = dict(chapter="organization_management", ask_text=ASK, answer=DEF_ANS, anchor=ANCHOR, sub_names=SUBS, persona_name=persona, meta=meta)
    args.update(kw)
    return asyncio.run(S.render_area_open(llm, **args)), meta, llm


def test_p24d_area_open_structure():
    from diag_project.services.align_render import definition_sentence
    o = {"receive": "말씀하신 '한 방향을 보게 하는 일'은 저희가 보는 조직관리와 맥이 같습니다."}
    (text, how), meta, llm = _open([o], persona="Lucas")
    parts = text.split("\n\n")
    assert how == "llm" and len(parts) == 3 and parts[0] == o["receive"]
    assert parts[1].split("\n") == [definition_sentence("organization_management", "Lucas")] + [f"· {s}" for s in SUBS]      # 정의 한 문장 + 하위역량 목록
    assert parts[1].startswith("저희는 조직관리를 '") and "으로 봅니다." in parts[1]
    assert parts[2] == f"{S.area_bridge('organization_management', 'Lucas')} {ANCHOR}"                       # (P25 A-4) 이음말은 영역마다 정해 둔 문장 · 첫 질문은 사전 문안 그대로
    assert meta["frame"] == 0 and S.area_recv_frame("organization_management", "Lucas") in llm.calls[0]["prompt"]
    c = llm.calls[0]
    assert c["call_type"] == "coach_s1_open" and DEF_ANS in c["prompt"] and "고쳐 주지 않는다" in c["prompt"] and ANCHOR not in c["prompt"]


def test_p24d_area_open_fallbacks(monkeypatch):
    good = {"receive": "말씀하신 '한 방향을 보게 하는 일'은 저희가 보는 조직관리와 맥이 같습니다."}
    fix = dict(good, receive="말씀하신 방향 잡기는 다만 일부이지만 그 일은 저희가 보는 조직관리와 맥이 같습니다.")      # 고쳐 주는 말
    (text, how), meta, llm = _open([fix, good])
    assert how == "llm_retry" and text.startswith(good["receive"]) and S.NOTES["correct"] in llm.calls[1]["prompt"]
    (text, how), meta, _ = _open([fix, fix])
    assert how.startswith("fallback:correct") and text.startswith(S.AREA_RECV_FALLBACK["formal"])            # 떨어진 호응만 고정 문장
    assert S.area_bridge("organization_management", "Jessica") in text
    off = dict(good, receive="한 방향을 보게 하는 일이라고 하신 대목이 저희 생각과 같습니다.")                    # (P25 A-4) 이 영역의 문형을 따르지 않았다
    (text, how), meta, llm = _open([off, off])
    assert how == "fallback:frame" and S.NOTES["frame"] in llm.calls[1]["prompt"] and text.startswith(S.AREA_RECV_FALLBACK["formal"])
    (text, how), meta, llm = _open([{"receive": ""}])                                                       # 닿는 대목이 없다 — 억지로 잇지 않는다
    assert how == "fallback:no_touch" and len(llm.calls) == 1 and text.startswith(S.AREA_RECV_FALLBACK["formal"])
    two_q = dict(good, receive="말씀하신 '한 방향을 보게 하는 일'과 '방향을 다시 잡는 일'은 저희가 보는 조직관리와 맥이 같습니다.")
    (text, how), meta, _ = _open([two_q])                                                                   # 따옴표 인용은 한 군데까지 — 둘째는 따옴표만 뗀다
    assert how == "llm" and meta["quotes_cut"] == 1 and text.startswith("말씀하신 '한 방향을 보게 하는 일'과 방향을 다시 잡는 일은 저희가")
    (text, how), meta, llm = _open([], answer="")                                                           # 정의 답이 비었으면 부르지 않는다
    assert how == "fallback" and text.startswith(S.AREA_RECV_FALLBACK["formal"]) and not llm.calls
    (text, how), meta, _ = _open([{"receive": "말씀하신 '한 방향을 보게 하는 일'은 저희가 보는 조직관리와 맥이 같아요."}], persona="Ella")
    assert how == "llm" and text.split("\n\n")[0].endswith("같아요.")
    monkeypatch.setenv("FM_LLM_STUB", "1")
    text, how = asyncio.run(S.render_area_open(None, chapter="organization_management", ask_text=ASK, answer=DEF_ANS, anchor=ANCHOR, sub_names=SUBS,
                                               persona_name="Ella"))
    assert how == "stub" and text.startswith(S.AREA_RECV_FALLBACK["polite"]) and text.endswith(ANCHOR) and "· 전략적 사고" in text


# ── 6. 영역 마무리 — '하나만 더' ──────────────────────────────────────────────────────────────────────────
CONVO = CASE + [("model", Q), ("user", "야간조 물량이 자리를 잡아서 다음 달부터는 표를 고정했습니다.")]
FB_Q = "팀이 가진 사람과 시간을 다시 나누신 일이 최근에 있었습니까?"


def _final(outs, persona="Jessica", **kw):
    llm, meta = _LLM(outs), {}
    args = dict(chapter="work_management", sub_name="자원 및 시간관리", convo=CONVO, fallback_q=FB_Q, asked_qs=[CASE[0][1]],
                sub_names=["자원 및 시간관리", "업무 조정"], persona_name=persona, meta=meta)
    args.update(kw)
    return asyncio.run(S.render_final_ask(llm, **args)), meta, llm


def test_p24d_final_ask_structure_and_fallbacks(monkeypatch):
    o = {"direction": "들려주신 일마다 먼저 판을 다시 짜고 움직이셨습니다.",
         "question": "사람이나 시간이 모자랄 때 누구의 일을 덜어 줄지는 어떻게 정하셨습니까?"}
    TH, NT = S.final_thanks("work_management", "Jessica"), S.final_notice("work_management", "Jessica")
    assert TH == "일관리에 관한 경험을 여러 가지 들었습니다." and NT == "마무리하기 전에 하나만 여쭙겠습니다."      # 넷째 영역의 문장
    (text, how), meta, llm = _final([o])
    assert how == "llm" and text == f"{TH} {o['direction']}\n\n{NT} {o['question']}" and meta["notice"] == NT
    c = llm.calls[0]
    assert c["call_type"] == "coach_s1_final" and "Lv.2" in c["prompt"] and "Lv.3" in c["prompt"] and CASE[0][1] in c["prompt"]
    assert "하나씩 다시 늘어놓지 않는다" in c["prompt"]
    named = dict(o, question="자원 및 시간관리 쪽에서 사람을 다시 나누신 일이 있었습니까?")                    # 하위역량 이름을 말한 질문 → 사전의 다른 질문으로
    (text, how), meta, _ = _final([named, named])
    assert how == "fallback:question:sub_name" and text.endswith(f"{NT} {FB_Q}") and text.startswith(TH)
    long_d = dict(o, direction="출고가 밀린 일에서도 교대표를 새로 짠 일에서도 반장과 나눈 이야기에서도 그리고 다음 달 표를 고정한 일에서도 언제나 먼저 판을 다시 짜고 움직이셨다는 점이 보입니다.")
    (text, how), meta, _ = _final([long_d, long_d])
    assert "direction" not in meta and text == f"{TH}\n\n{NT} {o['question']}"      # 방향 문장이 떨어지면 뺀다
    (text, how), meta, _ = _final([{"direction": "들려주신 일마다 먼저 판을 다시 짜고 움직이셨어요.",
                                    "question": "사람이나 시간이 모자랄 때 누구의 일을 덜어 줄지는 어떻게 정하셨어요?"}], persona="Ella")
    assert how == "llm" and S.final_notice("work_management", "Ella") in text and text.startswith(S.final_thanks("work_management", "Ella"))
    monkeypatch.setenv("FM_LLM_STUB", "1")
    text, how = asyncio.run(S.render_final_ask(None, chapter="work_management", sub_name="자원 및 시간관리", convo=CONVO, fallback_q=FB_Q, asked_qs=[],
                                               sub_names=[], persona_name="Jessica"))
    assert how == "stub" and text == f"{TH}\n\n{NT} {FB_Q}"


def test_p24d_final_receive_and_next_line(monkeypatch):
    q, a = "누구의 일을 덜어 줄지는 어떻게 정하셨습니까?", "마감이 가까운 사람부터 덜어 줬습니다."
    llm = _LLM(["그렇게 순서를 두셨습니다."])
    assert asyncio.run(S.render_final_receive(llm, question=q, answer=a, persona_name="Jessica")) == ("그렇게 순서를 두셨습니다.", "llm")
    assert llm.calls[0]["call_type"] == "coach_s1_final_recv"
    llm = _LLM(["반장은 한시름 놓았겠습니다.", "반장도 마음이 놓였겠습니다."])                                  # 남의 속마음 단정이 남으면 고정 문장
    text, how = asyncio.run(S.render_final_receive(llm, question=q, answer=a, persona_name="Jessica"))
    assert text == S.FINAL_RECV_FALLBACK["formal"] and how.startswith("fallback")
    assert asyncio.run(S.render_final_receive(_LLM([]), question=q, answer="", persona_name="Ella")) == (S.FINAL_RECV_FALLBACK["polite"], "fallback:empty")
    assert S.next_area_line("성과관리", "Jessica") == "이어서 '성과관리'로 넘어가겠습니다."
    assert S.next_area_line("문제해결", "Lucas") == "이어서 '문제해결'로 넘어가겠습니다."                       # ㄹ 받침은 '로'
    assert S.next_area_line("사람", "Ella") == "이어서 '사람'으로 넘어갈게요."
    monkeypatch.setenv("FM_LLM_STUB", "1")
    assert asyncio.run(S.render_final_receive(None, question=q, answer=a, persona_name="Jessica")) == (S.FINAL_RECV_FALLBACK["formal"], "stub")


# ── 7. 엔진 — 가장 약한 하위역량 · '하나만 더' 사례 ────────────────────────────────────────────────────────
def test_p24d_weakest_sub_order_and_open_final_ask():
    ch, subs = "organization_management", ["가", "나", "다"]
    store: dict = {}
    for sub, turns in (("가", 3), ("나", 1), ("다", 2)):
        store, ep = B.new_episode(store, ch, sub, None)
        ep["leader_turns"] = turns
        store = B.update_episode(store, ch, ep)
    assert B.weakest_sub(store, ch, subs) == "나"                                                           # 리더 턴이 가장 적은 것
    store["no_case_subs"] = {ch: ["다"]}
    assert B.weakest_sub(store, ch, subs) == "다"                                                           # 사례 없음이 그보다 먼저
    store["unconfirmed"] = {ch: ["가"]}
    assert B.weakest_sub(store, ch, subs) == "가"                                                           # 자기 질문에 답이 없었던 것이 맨 먼저
    assert B.weakest_sub({}, ch, subs) == "가" and B.weakest_sub({}, ch, []) is None                         # 같으면 정의 순서의 앞쪽
    assert not B.final_asked(store, ch)
    store, ep = B.open_final_ask(store, ch, "가", None)
    assert ep["kind"] == "sweep" and ep["final_ask"] == 1 and ep["opener_sub"] == "가" and B.final_asked(store, ch)
    assert "가" not in (store["unconfirmed"].get(ch) or []) and store["no_case_subs"][ch] == ["다"]           # 그 하위역량의 미확인 표시만 지운다
    assert B.current_episode(store, ch)["final_ask"] == 1 and not B.final_asked(store, "work_management")


# ── 8. 턴 핸들러 배선 ─────────────────────────────────────────────────────────────────────────────────────
def test_p24d_turn_handler_wiring():
    from diag_project.routes import diagnoses as D
    src = inspect.getsource(D._submit_message_phase3a)
    assert "_cs1.render_final_ask(" in src and "_cs1.render_bridge(" in src and "_cs1_al.render_area_open(" in src and "_cs1_c.render_final_receive(" in src
    assert "_bei.weakest_sub(" in src and "_bei.open_final_ask(" in src and "_bei.final_asked(" in src
    assert 'if _ep.get("final_ask")' in src and '_tm["bei"] = "final_ask"' in src
    assert "_cs1_c.next_area_line(" in src
    # '하나만 더'에 없다고 답해도 앞서 들은 근거가 있는 하위역량은 미확인으로 적지 않는다
    assert 'if status == "no_case" and not (ep.get("final_ask") and ep.get("opener_sub") in _bei.covered_set(_store, chapter)):' in src
    # 맨 끝에서 그대로 놓는다 — 오류·사용자 결정·다시 묻기·시스템 문구 턴에서는 놓지 않는다
    assert "if _s1_text and system_override_text is None and not _llm_error and not needs_user_decision and not _reask_kind:" in src
    assert src.index("clean_reply = _s1_text") > src.index("_cs1.render_bridge(")
