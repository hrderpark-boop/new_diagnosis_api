"""(2026-12-22 P31-1 B) 12/21 여섯 코치 실세션 판정 반영 — 질문 손질. 5점 척도(FM_SCALE5=1) 경로.

  1. 비전 여는 질문 문안 1 — 5점 척도에서만 바꿔 쓴다(꺼진 경로는 종전 문안). 비전 사례의 꼬리 질문 줄.
  2. 답을 깔아 주는 질문 — 판별(lead_question) · 방향 없는 '그 뒤' 물음으로 바꾸기 · 있었는지 묻는 꼴은 한 영역에서 두 번까지.
  3. 자기관리(자기인식·회복탄력성)의 줄 · 4. 중심성의 줄.
  5. '하나만 더'의 대상(강한 근거로 잡히지 않은 것 먼저) · 앞 절('다른 때에' 생략) · 답을 받는 말 한 가지.
  6. 공감 — 같은 표현은 세션에서 한 번 · 짐작으로 말한 어려움에는 표시를 붙이지 않는다.
  7. 작은 것 — 해요체 코치의 합쇼체 받는 말 · 팀원 높임 줄 · 끊긴 '기억이' 답 · 잡담의 받는 말 한 문장 · 접속어로 시작한 받는 말.
보기 문장은 실세션·지시문의 예와 겹치지 않게 지었다(CLAUDE.md). LLM 호출 없음. 실행: pytest tests/test_p31_1.py
"""
import asyncio

from diag_project.data import competencies as K
from diag_project.services import coach_s1 as C1
from diag_project.services import coach_s5 as S
from diag_project.services import coach_v2 as V
from tests.test_p28_1 import ROOT, _FakeLLM, _j, _render
from tests.test_p30_1 import _on

OLD_VISION = "새로운 방향에 확신이 서지 않던 팀원들과 뜻을 맞추신 일, 최근에 있으셨어요?"
NEW_VISION = "팀이 앞으로 어디로 가야 할지 팀원들에게 직접 이야기하거나 함께 정하신 일, 최근에 있으셨어요?"
DEED = "지난봄에 빵 굽는 순서를 제가 새로 짰고, 새벽 조 두 사람에게 그 순서대로 굽게 했습니다."
OPEN = [("model", "그런 일이 있으셨습니까?"), ("user", DEED)]


def _sys(sub, persona="Jessica", **kw):
    kw = {"can_close": False, "single_tail": False, "prior": False, "then_asked": False, **kw}
    return S.build_system(kw.pop("mode", "mid"), persona, sub_name=sub, **kw)


# ── 1. 비전 여는 질문 ───────────────────────────────────────────────────────────────────────────────────────────
def test_p311_vision_opener_is_swapped_only_on_the_scale5_path(monkeypatch):
    monkeypatch.delenv("FM_SCALE5", raising=False)
    assert K.get_anchor_questions("vision_sharing")[0] == OLD_VISION == K.SUBCOMPETENCY_ANCHOR_QUESTIONS["vision_sharing"][0]
    assert K.anchor_questions_any("vision_sharing") == K.get_anchor_questions("vision_sharing")      # 꺼진 경로 — 종전과 같다
    off_all = {k: K.get_anchor_questions(k) for k in K.SUBCOMPETENCY_ANCHOR_QUESTIONS}
    _on(monkeypatch)
    rows = K.get_anchor_questions("vision_sharing")
    assert rows[0] == NEW_VISION and rows[1] == K.SUBCOMPETENCY_ANCHOR_QUESTIONS["vision_sharing"][1]      # 문안 2 는 그대로
    assert K.anchor_questions_any("vision_sharing") == rows + [OLD_VISION]      # 바꾸기 전 문안으로 진행한 세션의 리포트도 알아본다
    assert {k: v for k, v in off_all.items() if k != "vision_sharing"} == {k: K.get_anchor_questions(k) for k in off_all if k != "vision_sharing"}
    assert K.NONE_SCENES_S5["vision_sharing"] == "팀이 나아갈 방향을 팀원들과 맞춰 보셨던"      # 사례 없음 3단계 문안은 그대로
    assert S.opener_rows("vision_sharing")[0] == NEW_VISION and OLD_VISION not in S.opener_rows("vision_sharing")
    from diag_project.services.leak_lexicon import find_leaks
    from diag_project.services.persona_voice import voice_question
    assert not find_leaks(NEW_VISION, [], strict=True)
    for p, end in (("Jessica", "최근에 있으셨습니까?"), ("Ella", "최근에 있으셨어요?"), ("Lucas", "최근에 있으셨습니까?")):
        assert voice_question(p, NEW_VISION, variant=0).endswith(end), p
    # 리포트의 '여는 질문이 전달됐는가' — 종전 문안으로 연 세션도, 새 문안으로 연 세션도 전달된 것으로 본다
    from diag_project.services.report_ledger import anchor_delivered
    for said in (OLD_VISION, NEW_VISION):
        assert anchor_delivered([f"네, 그러셨군요. {said}"], "organization_management", "비전 제시 및 공유"), said


def test_p311_sub_lines_go_only_where_they_belong(monkeypatch):
    _on(monkeypatch)
    assert S.sub_key_of("비전 제시 및 공유") == "vision_sharing" and S.sub_key_of("중심성") == "centrality" and S.sub_key_of("없는 이름") is None
    for sub, line in (("비전 제시 및 공유", S.VISION_LINE), ("자기인식", S.SELF_LINE), ("회복탄력성", S.SELF_LINE), ("중심성", S.CENTRAL_LINE)):
        for persona in ("Jessica", "Ella"):
            assert line in _sys(sub, persona) and line in _sys(sub, persona, single_tail=True) and line in _sys(sub, persona, single_tail=True, tail_last=True), (sub, persona)
            # 마지막 질문(wrap) · '그 뒤'를 물은 다음 · 앞의 일을 다시 꺼낸 자리에는 붙지 않는다
            assert line not in _sys(sub, persona, mode="wrap") and line not in _sys(sub, persona, then_asked=True) and line not in _sys(sub, persona, prior=True)
    plain = _sys("문제해결")
    assert all(x not in plain for x in (S.VISION_LINE, S.SELF_LINE, S.CENTRAL_LINE))
    assert "그때 리더가 팀이 갈 방향을 무엇이라고 말했는지를 먼저 묻는다" in S.VISION_LINE
    assert "리더 자신에 대해서는 무엇을 알게 됐는지" in S.SELF_LINE and "본인의 방식에서는 무엇을 바꿨는지" in S.SELF_LINE and "업무나 과정이 어떻게 바뀌었는지로만" in S.SELF_LINE
    assert "상대가 어떻게 반응했는지보다 그때 리더가 지키려던 기준이 무엇이었는지를 먼저" in S.CENTRAL_LINE and "그 뒤 비슷한 요구에는 어떻게 했는지" in S.CENTRAL_LINE
    # 줄이 시키는 물음은 남긴 검사에 걸리지 않는다
    for q in ("그때 지키려던 기준이 무엇이었습니까?", "무엇을 보고 그렇게 판단하셨습니까?", "그때 리더님 자신에 대해서는 무엇을 알게 되셨습니까?", "본인의 방식에서는 무엇을 바꾸셨습니까?",
              "그 자리에서 팀이 갈 방향을 무엇이라고 말씀하셨습니까?"):
        assert S.text_issues("네, 그러셨군요.", q, leader_texts=["그때는 정해 둔 대로 처리했습니다."], case_qs=[], asked=set(), plan="none") == [], q


# ── 2. 답을 깔아 주는 질문 ──────────────────────────────────────────────────────────────────────────────────────
LEADS = {
    "spread": ("그 굽는 순서를 낮 조 직원들에게도 써 보신 적이 있습니까?", "케이크 주문 말고 다른 주문이 밀렸을 때에도 그렇게 하신 적이 있으세요?",
               "그 순서를 다음 달에 다시 쓴 적이 있습니까?"),
    "ongoing": ("그 순서대로 지금도 굽고 계십니까?", "새벽 조와는 그런 이야기를 이어 가고 계세요?"),
    "set": ("그 순서를 가게 수칙으로 정해 두신 것이 있습니까?", "굽는 순서가 문서로 남아 있습니까?", "오븐 온도를 스스로 살피시는 것이 따로 있으십니까?",
            "어느 빵부터 구울지 직원이 정하게 하라고 따로 정해 두신 것이 있으세요?"),
    "change": ("그 뒤로 진열하는 방식에서 달라진 것이 있습니까?",),
    "since": ("그 일 뒤로 새벽 조가 먼저 말을 꺼낸 적이 있으세요?", "그 뒤로 폐기하는 빵이 줄었습니까?"),
}
NOT_LEADS = ("그 순서를 낮 조는 요즘 어떻게 쓰고 있습니까?", "그 뒤로 그 일은 어떻게 됐습니까?", "그 뒤에는 어떻게 하고 계세요?", "새벽 조 두 사람은 그 말을 듣고 뭐라고 했습니까?",
             "그날 새벽 조 두 사람에게 따로 하신 말씀이 있습니까?",      # 그때 리더가 한 일을 확인하는 꼴 — 걸지 않는다
             "오븐이 멈춘 뒤에 반죽은 어떻게 하셨는지 들려주시겠습니까?", "그때 굽는 순서를 바꾸자고 먼저 말한 사람은 누구였습니까?",
             "그 가운데 실제로 해 보신 것이 있다면 어떤 것이었는지 들려주실 수 있을까요?")


def test_p311_lead_question_patterns(monkeypatch):
    _on(monkeypatch)
    for kind, qs in LEADS.items():
        for q in qs:
            assert S.yes_no_question(q) and S.lead_question(q), (kind, q)
    assert S.lead_question(LEADS["spread"][0]) == "spread" and S.lead_question(LEADS["change"][0]) == "change"
    for q in NOT_LEADS:
        assert S.lead_question(q) is None, q
    assert S.yes_no_question(NOT_LEADS[4]) and not S.yes_no_question(NOT_LEADS[0]) and not S.yes_no_question(NOT_LEADS[5]) and not S.yes_no_question(NOT_LEADS[7])
    # 안긴 절에만 묻는 말이 있는 질문은 있었는지를 묻는 꼴이다
    assert S.yes_no_question("어느 빵을 먼저 구울지 새벽 조에 알리신 적이 있으세요?") and not S.yes_no_question("어느 빵을 먼저 구우셨는지요?")
    # 지시문 — 넣지 않을 내용과 그 자리에 쓸 꼴. 해요체 코치에게는 해요체 꼴로 보여 준다
    for persona, forms in (("Jessica", ("'그 뒤로 ~은 어떻게 됐습니까'", "'그 뒤에는 어떻게 하고 계십니까'")), ("Ella", ("'그 뒤로 ~은 어떻게 됐어요'", "'그 뒤에는 어떻게 하고 계세요'"))):
        for kw in ({}, {"single_tail": True}):
            sys_ = _sys("동기부여", persona, **kw)
            assert "답을 깔아 주는 질문을 하지 않는다" in sys_ and "이 확인하는 꼴은 한 영역에서 두 번까지만 쓴다" in sys_ and forms[0] in sys_, (persona, kw)
        assert forms[1] in _sys("동기부여", persona) and "'그 뒤'는 있었는지 묻는 꼴로 묻지 않는다" in _sys("동기부여", persona, single_tail=True)
    # 사용자가 든 실세션 문장은 지시문·보기에 넣지 않았다 — 금지 예도 베낀다(CLAUDE.md)
    whole = S.Q_LINES + S._TAIL_FORM + S.HON_LINE + S.VISION_LINE + S.SELF_LINE + S.CENTRAL_LINE + S.RECV_LINES + S.BRIDGE_SYSTEM
    for said in ("문서로 정해져 있으셨어요", "다시 쓰신 적이 있습니까", "적용해 보신 적이 있습니까", "스스로 점검하시는 것이 따로 있으십니까", "내기 시작하셨다고", "마음이 쓰이셨겠"):
        assert said not in whole, said


def test_p311_lead_question_is_swapped_for_a_plain_then(monkeypatch):
    _on(monkeypatch)
    lead = LEADS["spread"][0]
    # 처음 쓴 것이 유도 꼴 — 다시 쓰지 않고(호출 한 번) 방향 없는 물음으로 바꾼다. 받는 말은 그대로
    llm = _FakeLLM([_j("그 뒤", "다", "네, 그러셨군요.", lead)])
    text, how, meta = _render(llm, mode="mid", case=OPEN, persona_name="Jessica", single_tail=True)
    assert how == "llm" and len(llm.calls) == 1 and text == f"네, 그러셨군요. {S.PLAIN_THEN['formal'][1]}", text
    assert meta["lead_swap"].startswith("spread|") and meta["aim"] == "then" and meta["ask"] == "그 뒤" and "rewrite" not in meta and "left" not in meta
    # 정해 둔 것·달라진 것을 물은 자리에는 그 일이 어떻게 됐는지를 먼저 고른다. 해요체 코치는 해요체 문안
    text, how, meta = _render(_FakeLLM([_j("그 뒤", "다", "네, 그러셨군요.", LEADS["set"][0].replace("있습니까", "있으세요"))]), mode="mid", case=OPEN, persona_name="Ella", single_tail=True)
    assert text.endswith(S.PLAIN_THEN["polite"][0]) and meta["lead_swap"].startswith("set|")
    # 이 영역에서 이미 쓴 문안은 덜 쓴 쪽으로 돌린다
    f = S.PLAIN_THEN["formal"]
    assert S.plain_then("Jessica", [], "spread") == f[1] and S.plain_then("Jessica", [f"네. {f[1]}"], "spread") == f[0] and S.plain_then("Jessica", [f"네. {f[1]}", f"네. {f[0]}"], "spread") == f[1]
    assert S.then_question(f[0]) and S.then_question(f[1]) and not S.lead_question(f[0]) and not S.lead_question(f[1])
    # 받는 말 없이 바로 물은 턴도 바꾼 물음이 '그 뒤'로 이어져 받는 말 없음에 걸리지 않는다
    text, how, meta = _render(_FakeLLM([_j("그 뒤", "라", "", lead)]), mode="mid", case=OPEN, persona_name="Jessica", single_tail=True)
    assert how == "llm" and text == f[1] and "no_recv" not in (meta.get("rewrite") or "")
    # '그 뒤'를 이미 물은 일에서 유도 꼴이 나오면 닫는다(같은 물음을 두 번 놓지 않는다)
    done = OPEN + [("model", "네. 그 순서를 새벽 조는 요즘 어떻게 쓰고 있습니까?"), ("user", "지금도 그 순서대로 굽고 있고, 지난달에 들어온 직원에게도 제가 직접 알려 줬습니다.")]
    llm = _FakeLLM([_j("더", "다", "네.", lead)])
    text, how, meta = _render(llm, mode="mid", case=done, persona_name="Jessica", asked={"then"})
    assert text is None and how == "close" and meta["close_reason"] in ("shown:lead_q", "shown:no_named") and len(llm.calls) == 1
    # 열린 꼴로 물은 '그 뒤'와 그때 한 일을 확인하는 꼴은 그대로 나간다(코드가 고쳐 쓰지 않는다)
    for q in (NOT_LEADS[0], NOT_LEADS[4]):
        text, how, meta = _render(_FakeLLM([_j("그 뒤", "다", "네, 그러셨군요.", q)]), mode="mid", case=OPEN, persona_name="Jessica", single_tail=True)
        assert how == "llm" and text.endswith(q) and "lead_swap" not in meta, q


def test_p311_yes_no_tail_form_twice_per_area(monkeypatch):
    _on(monkeypatch)
    ch = "performance_management"
    yn1, yn2 = "그날 새벽 조 두 사람에게 따로 하신 말씀이 있습니까?", "그 자리에서 점장에게 건넨 자료가 있습니까?"
    opener = V.formal_alias and S.opener_rows("problem_solving")[0]
    said = [f"네. {opener}", f"네, 그러셨군요. {yn1}", "네. 그 말을 듣고 두 사람은 뭐라고 했습니까?", f"아, 그랬군요. {yn2}", "여러 줄\n있었습니까?"]
    assert S.yn_tails(said, ch) == [yn1, yn2]      # 여는 질문 문안과 여러 줄 턴은 세지 않는다
    assert S.yn_block(said[:2], ch) == "" and yn1 in S.yn_block(said, ch) and "이미 두 번 썼다" in S.yn_block(said, ch)
    kw = dict(leader_texts=[DEED], case_qs=[], asked=set(), plan="none")
    q3 = "그 순서를 적은 종이를 오븐 옆에 붙이신 것이 있습니까?"
    assert "yn_over" in S.text_issues("네.", q3, yn_used=2, **kw) and "yn_over" not in S.text_issues("네.", q3, yn_used=1, **kw)
    assert "yn_over" not in S.text_issues("네.", "그 종이는 어디에 붙이셨습니까?", yn_used=2, **kw)
    # 세 번째 있었는지 묻는 꼴 — 한 번 다시 쓴다(입력에도 알린다)
    open_q = "그 종이는 어디에 붙이셨습니까?"
    llm = _FakeLLM([_j("행동", "다", "네, 그러셨군요.", q3), _j("행동", "다", "네, 그러셨군요.", open_q)])
    text, how, meta = _render(llm, mode="mid", case=OPEN, persona_name="Jessica", coach_said=said, chapter=ch)
    assert how == "llm_retry" and text.endswith(open_q) and meta["rewrite"] == "yn_over" and S.NOTES["yn_over"] in llm.calls[1]["prompt"]
    assert "이미 두 번 썼다" in llm.calls[0]["prompt"]


# ── 5. '하나만 더' ───────────────────────────────────────────────────────────────────────────────────────────
def test_p311_final_target_lead_and_receive(monkeypatch):
    _on(monkeypatch)
    row = lambda sub, **kw: {"sub": sub, "turns": 2, "deep": False, "said_none": False, "spent": False, "strong": True, "answers": [DEED], "tails": 1, "retold": False, **kw}      # noqa: E731
    deep_weak = row("깊이 물었지만 강한 근거 아님", turns=3, deep=True, tails=2, strong=False)
    short_one = row("짧게 물음", answers=["빵 굽는 순서를 제가 새로 짰습니다."])
    assert S.final_rank(deep_weak) == 2 and S.final_rank(short_one) == 3 and S.final_rank(row("깊고 강함", turns=4, deep=True)) is None
    assert S.final_target([short_one, row("충분"), deep_weak])[0] == "깊이 물었지만 강한 근거 아님"      # 강한 근거로 잡히지 않은 것이 먼저, 그다음이 짧게 물은 것
    assert S.final_target([short_one, row("충분")])[0] == "짧게 물음"
    for kw in ({"said_none": True}, {"spent": True}, {"retold": True}):
        assert S.final_rank({**deep_weak, **kw}) is None, kw
    # 앞 절 — 문안에 '최근에 · 근래에'가 있으면 '다른 때에'를 뺀다
    assert C1.final_lead("earlier", "팀원들과 정하신 일, 최근에 있으셨습니까?") == "앞에서 들려주신 일 말고," and C1.final_lead("recent", "…적이 근래에 있었다면 어떤 일이었습니까?") == "방금 들려주신 일 말고,"
    assert C1.final_lead("earlier", "그때 어떤 일이 있었습니까?") == C1.FINAL_LEADS["earlier"] == C1.final_lead("earlier") and C1.final_lead(None, "최근에") == ""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import sim_leader as SL
    for lead in list(C1.FINAL_LEADS.values()) + list(C1.FINAL_LEADS_SHORT.values()):      # 시뮬 리더가 앞 절을 알아본다(그 일뿐이라고 답하는 프로필)
        assert SL.Leader._LEAD_RE.search(f"{lead} 팀원들과 정하신 일, 최근에 있으셨습니까?"), lead
    # 답을 받는 말 — 한 가지. 모델을 부르지 않는다
    for persona, reg in (("Daniel", "formal"), ("Olivia", "polite")):
        for ans in (DEED, "딱히 떠오르는 일이 없습니다."):
            llm = _FakeLLM([])
            assert asyncio.run(C1.render_final_receive(llm, question="질문?", answer=ans, persona_name=persona)) == (C1.FINAL_RECV_FALLBACK[reg], "fixed:heard") and not llm.calls
    assert C1.FINAL_RECV_FALLBACK == {"formal": "말씀 잘 들었습니다.", "polite": "말씀 잘 들었어요."}


# ── 6. 공감 ────────────────────────────────────────────────────────────────────────────────────────────────
def test_p311_empathy_once_per_session_and_not_for_guessed_trouble(monkeypatch):
    _on(monkeypatch)
    assert S.emp_core("단골의 말에 속이 많이 상하셨겠어요.") == S.emp_core("속이 상하셨겠습니다.") == "상하"
    # '-고'로 이은 앞 풀이말도 같은 표현으로 본다. 긴 절의 앞쪽에 있는 실제 어려움은 짐작 절과 함께 지워지지 않는다
    assert S.emp_keys("단골을 보면서 속이 상하고 조심스러우셨겠어요.") == ["조심스러우", "상하"] and S.emp_keys("속이 상하셨겠습니다.") == ["상하"]
    assert S.emp_cores(["단골의 말에 무척 속상하셨겠어요. 그날 무엇을 하셨어요?", "그 말에 속상하고 막막하셨겠어요. 그다음에는요?"]) == ["속상하", "막막하"]
    assert S.hard_answer("납품처의 거센 항의를 새벽 조가 막아 준 덕분에 다음 주 물량을 준비할 수 있겠다고 했습니다.")
    assert S.emp_core("부담이 꽤 크셨겠습니다.") == "부담크" != S.emp_core("걱정이 크셨겠어요.") and S.emp_core("마음이 편치 않으셨겠습니다.") == "편치않으"
    earlier = ["단골이 발길을 끊겠다고 해서 무척 속상하셨겠어요. 그날 무엇을 하셨어요?"]      # 앞 영역의 코치 턴
    emp = S.emp_sents_of(earlier)
    assert emp == ["단골이 발길을 끊겠다고 해서 무척 속상하셨겠어요."]
    hard = "납품하던 카페에서 다음 주부터 빵을 받지 않겠다고 통보해 왔습니다."
    case = [("model", "그런 일이 있으셨어요?"), ("user", hard)]
    q = "그 통보를 받고 카페 사장에게는 뭐라고 하셨어요?"
    # 이 대화에서 이미 쓴 표현 — 그 문장을 빼고 짧은 호응으로 받는다(다시 쓰지 않는다)
    llm = _FakeLLM([_j("행동", "가", "갑작스러운 통보에 속상하셨겠어요.", q)])
    text, how, meta = _render(llm, mode="mid", case=case, persona_name="Ella", emp_session=emp)
    assert how == "llm" and "상하셨겠" not in text and text.endswith(q) and meta["emp_same"] and len(llm.calls) == 1 and S.way_of(text) == "다"
    assert "[앞의 영역에서 이미 쓴 공감 표현" in llm.calls[0]["prompt"] and emp[0] in llm.calls[0]["prompt"]
    # 다른 표현이면 그대로 나간다. 넘기지 않으면(None) 입력에 그 줄이 없다
    llm = _FakeLLM([_j("행동", "가", "갑작스러운 통보에 꽤 막막하셨겠어요.", q)])
    text, how, meta = _render(llm, mode="mid", case=case, persona_name="Ella", emp_session=emp)
    assert "막막하셨겠어요" in text and "emp_same" not in meta
    llm = _FakeLLM([_j("행동", "가", "갑작스러운 통보에 속상하셨겠어요.", q)])
    text, how, meta = _render(llm, mode="mid", case=case, persona_name="Ella")
    assert "상하셨겠어요" in text and "[앞의 영역에서 이미 쓴 공감 표현" not in llm.calls[0]["prompt"]
    # 같은 영역 안에서도 같은 표현은 다시 쓰지 않는다
    assert S.fit_receive("그 말에 속상하셨겠어요.", last_answer=hard, persona_name="Ella", coach_said=earlier, meta={}, emp_used=S.emp_cores(earlier)) != "그 말에 속상하셨겠어요."
    # 짐작으로 말한 어려움에는 표시를 붙이지 않는다 — 실제로 있었던 어려움은 그대로
    assert not S.hard_answer("값을 올린다고만 하면 단골들의 불만이 나올 것 같아 까닭을 먼저 적어 붙였습니다.")
    assert not S.hard_answer("새벽 조가 반대할까 봐 먼저 따로 만났습니다.") and not S.hard_answer("항의가 들어올 수 있어서 안내문을 미리 돌렸습니다.")
    assert S.hard_answer("값을 올리자 단골들의 불만이 쏟아졌습니다.") and S.hard_answer("불만이 나올 것 같았는데 실제로 한 분이 크게 항의하셨습니다.")
    assert S.hard_answer(hard)


# ── 7. 작은 것 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_p311_small_fixes(monkeypatch):
    _on(monkeypatch)
    # 해요체 코치의 받는 말이 합쇼체로 맺은 것 → 해요체. 합쇼체 코치와 해요체로 맺은 말은 그대로
    assert S.polite_recv("네, 알겠습니다.", "Ella") == "네, 알겠어요." and S.polite_recv("네, 알겠습니다.", "Jessica") == "네, 알겠습니다."
    for keep in ("네, 그러셨군요.", "순서를 새로 짜신 거네요.", ""):
        assert S.polite_recv(keep, "Olivia") == keep
    q = "그 순서는 어떻게 정하셨어요?"
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네, 알겠습니다.", q)]), mode="mid", case=[("model", "그런 일이 있으셨어요?"), ("user", DEED)], persona_name="Michael")
    assert text == f"네, 알겠어요. {q}" and meta["recv_polite"] == "네, 알겠습니다." and how == "llm"
    # 팀원이 한 일에는 높임을 붙이지 않는다(지시문) — 사례 안 턴과 넘어가는 턴 모두
    assert "팀원이 한 일에는 '-시-'를 붙이지 않는다" in S.HON_LINE and S.HON_LINE in _sys("문제해결") and S.HON_LINE in S.bridge_system("Michael")
    # 끊긴 '기억이' 답 — 기억나지 않는다는 답이다
    for a in ("그것도 기억이", "잘 기억이…", "기억이 안"):
        assert S.forgot_cut(a) and S.no_follow(a) and S.none_or_forgot(a), a
    for a in ("그날 일은 좋은 기억이 됐습니다.", "제가 직접 찾아가서 사과했던 기억이"):
        assert not S.no_follow(a), a
    cut_case = OPEN + [("model", "네. 그때 두 사람에게 뭐라고 하셨습니까?"), ("user", "그것도 기억이")]
    text, how, meta = _render(_FakeLLM([_j("반응", "다", "그러셨군요.", "두 사람은 그 순서를 두고 무슨 말을 했습니까?")]), mode="mid", case=cut_case, persona_name="Lucas")
    assert text.startswith(("네, 알겠습니다.", "네, 잘 알겠습니다.")) and "그러셨군요" not in text and meta["lack_ack"] == 1
    # 본론 전의 받는 말 — 한 문장만, 접속어로 시작하면 쓰지 않는다
    assert S.rapport_one("한 주 내내 바쁘셨겠습니다. 이제 한숨 돌리시는군요.") == "한 주 내내 바쁘셨겠습니다."
    assert S.rapport_one("다만 말씀하신 뜻은 알겠어요.") == "" and S.rapport_one("그래도 한 고비는 넘기셨네요.") == "" and S.rapport_one("") == ""
    assert S.rapport_one("그러셨군요.") == "그러셨군요." and S.rapport_one("다행히 일찍 끝나셨군요.") == "다행히 일찍 끝나셨군요."
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert src.count("rapport_one as _ro_") == 2 and '_tm["rapport_recv"] = "intro:drop_conj"' in src and src.count("emp_session=_emp_session()") == 3


def test_p311_off_path_is_untouched(monkeypatch):
    """꺼진 경로(FM_SCALE5 없음) — 새 인자를 넘겨도 종전 길로 간다."""
    monkeypatch.delenv("FM_SCALE5", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    assert C1.final_lead("earlier") == "앞에서 들려주신 일 말고 다른 때에,"
    llm = _FakeLLM(["네, 그러셨군요. 그 순서를 낮 조 직원에게도 써 보신 적이 있습니까?"] * 2)
    text, how, meta = _render(llm, mode="mid", case=OPEN, persona_name="Jessica", emp_session=["속이 상하셨겠어요."])
    assert "lead_swap" not in meta and "p28" not in meta and (text is None or "낮 조 직원에게도" in text)
