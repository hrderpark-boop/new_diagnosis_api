"""(2026-12-03 P23-4) 같은 일 판별기 일원화 · 영역 요약 사실성 검사 · 라포 말투 잔여 · 같은 사례 재진입(B안). LLM 호출 없음."""
import asyncio
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class _LLM:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.outs.pop(0)


# ── 1. 같은 일 판별기 — 규칙 두 가지 ────────────────────────────────────────────────────────────────────────
FIRST_1 = "지난 5월 납품 검사에서 불량이 두 번 연달아 나왔습니다. 출하가 사흘 밀릴 상황이었습니다."
ALL_1 = FIRST_1 + " 검사 기록을 라인별로 다시 뽑아 원인 공정을 좁혔습니다. 협력사 두 곳에 기준서를 다시 보냈습니다."
FIRST_2 = "올해 초 야간조 두 사람이 교대 순서를 두고 다퉜습니다."
ALL_2 = FIRST_2 + " 두 사람을 따로 불러 각자 이야기를 들었고 교대표를 같이 다시 짰습니다."


def test_p23d_same_case_rules():
    from diag_project.services import turn_checks as TC
    closed, first = {1: ALL_1, 2: ALL_2}, {1: FIRST_1, 2: FIRST_2}
    # 표지 — 첫머리에서 앞에 말한 일이라고 밝힘. 어느 일인지는 내용이 가장 많이 겹치는 이야기
    assert TC.same_case_by_rule("아까 말씀드린 그 일에서요, 교대표를 다시 짤 때 두 사람을 따로 불러 이야기를 들었습니다.", closed, first) == (2, "mark")
    assert TC.same_case_by_rule("그 일도 검사 기록을 라인별로 다시 뽑는 데서 시작했습니다.", closed, first) == (1, "mark")
    # 표지가 있어도 겹치는 내용이 없으면 잡지 않는다 · 표지가 문장 가운데에 있으면 표지로 보지 않는다
    assert TC.same_case_by_rule("아까 말씀드린 그 일에서요, 신입 채용 면접을 제가 직접 봤습니다.", closed, first) == (None, "")
    assert TC.same_case_by_rule("신입 채용 면접을 봤는데, 아까 말씀드린 그 일과는 다른 때입니다.", closed, first) == (None, "")
    # 상황 — 첫 문장이 닫힌 이야기를 처음 꺼낸 답과 거의 같음(일곱 할 이상·여섯 어절 이상)
    assert TC.same_case_by_rule("지난 5월 납품 검사에서 불량이 두 번 연달아 나왔을 때가 그런 일이었습니다. 그때 끝까지 밀어붙였습니다.", closed, first) == (1, "ctx")
    # 같은 낱말 몇 개가 겹치는 다른 일은 잡지 않는다
    assert TC.same_case_by_rule("납품 검사 일정이 몰려 반 분위기가 가라앉은 적이 있습니다. 급하지 않은 점검을 뒤로 미뤘습니다.", closed, first) == (None, "")
    assert TC.same_case_by_rule("", closed, first) == (None, "") and TC.same_case_by_rule("네", {}, {}) == (None, "")


def test_p23d_judge_is_the_single_place():
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert "_same_rule(_bei_user_text, _closed_r, _closed_first_r)" in route and '"rule": _rule_r' in route
    # 요약 재료는 판별 기록만 — 표지·상황 겹침 기준이 close_render 에 남아 있지 않다
    from diag_project.services import close_render as CR
    src = inspect.getsource(CR.merge_same_case)
    assert "repeat_of" in src and "_BACK" not in src and not hasattr(CR, "_BACK_REF_RE")


# ── 2. 영역 요약의 사실성 검사 ──────────────────────────────────────────────────────────────────────────────
def _item(idx, kind, context, action="", result="", repeat_of=None):
    return {"idx": idx, "kind": kind, "repeat_of": repeat_of, "context": context, "action": action, "result": result}


EPS2 = [
    _item(1, "episode", "지난 5월 납품 검사에서 불량이 두 번 연달아 나왔습니다", "검사 기록을 라인별로 다시 뽑아 원인 공정을 좁혔습니다"),
    _item(2, "episode", "올해 초 야간조에서 교대 순서를 두고 다툼이 있었습니다", "다음 날 반장과 교대표를 새로 짜고 첫 주는 제가 직접 야간에 나오기로 정했고"),
]
LEADER2 = ["지난 5월 납품 검사에서 불량이 두 번 연달아 나왔습니다. 검사 기록을 라인별로 다시 뽑아 원인 공정을 좁혔습니다.",
           "올해 초 야간조에서 교대 순서를 두고 다툼이 있었습니다. 특히 한 팀원이 순서에 불만이 커서 따로 불러 이야기를 들었습니다.",
           "다음 날 반장과 교대표를 새로 짜고 첫 주는 제가 직접 야간에 나오기로 정했고, 그 주 안에 반에 알렸습니다."]


def test_p23d_summary_issues_and_fixes():
    from diag_project.services import close_render as CR
    # ① 하기로 정한 일을 한 일로 + ② 두 줄을 한 문장에
    bad = "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨고, 올해 초 야간조 다툼 때는 다음 날 반장과 교대표를 새로 짜셨습니다."
    iss = CR.summary_issues(bad, EPS2, LEADER2)
    assert iss.get("decided") == [0] and iss.get("joined") == [0], iss
    note = CR._issue_note(iss)
    assert "정했다고 쓴다" in note and "줄마다 한 문장씩" in note
    out, done = CR.fix_summary(bad, EPS2, LEADER2, formal=True)
    assert done["joined"] == 1 and done["decided"] == 1, done
    sents = [x for x in CR.split_sentences(out) if x.strip()]
    assert len(sents) == 2 and sents[0] == "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨습니다."
    assert sents[1] == '올해 초 야간조 다툼 때는 "다음 날 반장과 교대표를 새로 짜고 첫 주는 제가 직접 야간에 나오기로 정했다"고 하셨습니다.'
    assert not any(CR.summary_issues(out, EPS2, LEADER2).get(k) for k in ("decided", "joined", "plural"))
    # 정했다는 말을 살린 문장 · 두 문장으로 쓴 글은 걸리지 않는다
    good = "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨습니다. 올해 초에는 다음 날 반장과 교대표를 새로 짜고 첫 주는 직접 야간에 나오기로 정하셨습니다."
    assert CR.summary_issues(good, EPS2, LEADER2) == {} and CR.fix_summary(good, EPS2, LEADER2, formal=True) == (good, {"decided": 0, "joined": 0, "plural": 0})
    # ③ 한 사람을 여러 사람으로 — 행동을 말한 리더 문장의 대상이 '한 팀원'
    eps3 = [_item(1, "episode", "야간조 팀원들과 처음 일할 때 서로 조심스러웠습니다", "따로 불러 이야기를 들었습니다")]
    lead3 = ["야간조 팀원들과 처음 일할 때 서로 조심스러웠습니다. 특히 한 팀원이 말이 없어서 따로 불러 이야기를 들었습니다."]
    txt3 = "리더님은 야간조 팀원들을 따로 불러 이야기를 들으셨어요."
    assert CR.summary_issues(txt3, eps3, lead3).get("plural") == [0]
    assert CR.fix_summary(txt3, eps3, lead3, formal=False)[0] == "리더님은 야간조 팀원을 따로 불러 이야기를 들으셨어요."
    assert "plural" not in CR.summary_issues("리더님은 팀원들에게 초안과 검토를 나눠 맡기셨어요.",
                                             [_item(1, "episode", "개편 때 팀원마다 방식이 달랐습니다", "초안을 만드는 팀원과 검토하는 팀원의 역할을 나누고")],
                                             ["개편 때 팀원마다 방식이 달랐습니다. 초안을 만드는 팀원과 검토하는 팀원의 역할을 나누고 마감을 정했습니다."])
    # ④ 리더가 쓰지 않은 낱말 — 명사만 본다(조사·'하다'를 뗀 것). 과거 꼴 용언·조사 없는 어절·숫자는 보지 않는다
    assert CR.unsaid_nouns("리더님은 검사 범위 확대를 논의하셨고 기록을 다시 뽑으셨습니다.", " ".join(LEADER2)) == ["확대", "논의"]      # '범위'는 조사 없는 어절이라 보지 않는다
    assert CR.unsaid_nouns("불량이 생겼을 때 검사 기록을 라인별로 다시 뽑으셨습니다.", " ".join(LEADER2)) == []
    assert CR.summary_issues("리더님은 5월 납품 검사 기록을 라인별로 다시 뽑아 점검 범위를 넓히셨습니다. 올해 초에는 교대표를 새로 짜기로 정하셨습니다.", EPS2, LEADER2) == {"unsaid": ["범위"]}


def test_p23d_render_close_summary_rewrites_once_then_fixes(monkeypatch):
    from diag_project.services import close_render as CR
    bad = "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨고, 올해 초 야간조 다툼 때는 다음 날 반장과 교대표를 새로 짜셨습니다."
    good = "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨습니다. 올해 초 야간조 다툼 때는 다음 날 반장과 교대표를 새로 짜고 첫 주는 직접 야간에 나오기로 정하셨습니다."
    # 처음 것이 걸리면 까닭을 넘겨 한 번 다시 쓴다
    llm, info = _LLM([bad, good]), {}
    text, n = asyncio.run(CR.render_close_summary(llm, episodes=EPS2, persona_name="Jessica", leader_texts=LEADER2, info=info))
    assert text == good and n == 2 and len(llm.calls) == 2 and "정했다고 쓴다" in llm.calls[1]["prompt"] and "줄마다 한 문장씩" in llm.calls[1]["prompt"]
    assert info["fixed"] == {"decided": 0, "joined": 0, "plural": 0} and info["left"] == {}
    # 다시 써도 남으면 코드가 고친다(두 문장으로 나누고, 정한 일은 재료 문장의 인용으로)
    llm, info = _LLM([bad, bad]), {}
    text, n = asyncio.run(CR.render_close_summary(llm, episodes=EPS2, persona_name="Jessica", leader_texts=LEADER2, info=info))
    assert info["fixed"]["joined"] == 1 and info["fixed"]["decided"] == 1 and "나오기로 정했다\"고 하셨습니다." in text and len(llm.calls) == 2
    # 걸리지 않으면 한 번으로 끝난다
    llm = _LLM([good])
    assert asyncio.run(CR.render_close_summary(llm, episodes=EPS2, persona_name="Jessica", leader_texts=LEADER2))[0] == good and len(llm.calls) == 1
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert "leader_texts=_lead_c, info=_cs_info" in route


# ── 3. 라포 말투 잔여 ──────────────────────────────────────────────────────────────────────────────────────
def test_p23d_rapport_short_answer_is_not_echoed(monkeypatch):
    from diag_project.services import coach_v2 as V
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    hist = [("model", "오늘 오전은 어떻게 보내셨습니까?"), ("user", "뭐 그럭저럭")]
    # 한두 마디 답 + short_rule — 지시문에 한 줄이 들어가고, 그래도 '-군요'로 되받으면 짧은 한마디로 바꾼다(다시 쓰지 않는다)
    llm = _LLM(["그럭저럭 보내고 계시는군요."])
    out = asyncio.run(V.render_receive_s(llm, kind="rapport", history=hist, persona_name="Jessica", next_q="점심은 드셨습니까?", short_rule=True))
    assert out == ("네.", "short") and len(llm.calls) == 1 and V.RAPPORT_SHORT_LINE.strip() in llm.calls[0]["system_instruction"]
    # '-군요'가 아닌 받는 말은 그대로
    llm = _LLM(["그런 오전도 있지요."])
    assert asyncio.run(V.render_receive_s(llm, kind="rapport", history=hist, persona_name="Daniel", short_rule=True)) == ("그런 오전도 있지요.", "llm")
    # 한두 마디가 아닌 답 · short_rule 을 걸지 않는 턴(담당 업무)은 종전대로 — 지시문 줄도 없다
    long_hist = [("model", "오늘 오전은 어떻게 보내셨습니까?"), ("user", "오전 내내 협력사 세 곳과 연달아 통화했습니다")]
    llm = _LLM(["통화가 이어진 오전이셨군요."])
    assert asyncio.run(V.render_receive_s(llm, kind="rapport", history=long_hist, persona_name="Jessica", short_rule=True)) == ("통화가 이어진 오전이셨군요.", "llm")
    assert V.RAPPORT_SHORT_LINE.strip() not in llm.calls[0]["system_instruction"]
    role_hist = [("model", "평소 어떤 일을 맡고 계십니까?"), ("user", "구매팀장입니다")]
    llm = _LLM(["구매팀을 맡고 계시는군요."])
    assert asyncio.run(V.render_receive_s(llm, kind="rapport", history=role_hist, persona_name="Jessica")) == ("구매팀을 맡고 계시는군요.", "llm")
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert route.count("short_rule=True") == 2          # 가벼운 대화 두 턴에만 건다


def test_p23d_thanks_tail_after_notice_is_dropped():
    from diag_project.services import coach_v2 as V
    assert V.drop_fragment_tail("구매팀을 맡고 계시군요, 고마워요.") == ("구매팀을 맡고 계시군요.", 1)
    assert V.drop_fragment_tail("오전이 길었겠네요, 정말 감사합니다.") == ("오전이 길었겠네요.", 1)
    for ok in ("바쁘신데 시간 내주셔서 고마워요, 리더님.", "시간 내 주셔서, 감사합니다.", "그렇군요, 오늘은 조금 느긋한 날인가 봐요."):
        assert V.drop_fragment_tail(ok) == (ok, 0), ok


def test_p23d_tool_counts_lucas_register_and_same_predicate():
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC

    def m(t, instr, text):
        return {"t": t, "role": "model", "chapter": "work_management", "instr": instr, "content": text, "guard": {}}

    def u(t, text):
        return {"t": t, "role": "user", "chapter": "work_management", "instr": None, "content": text}

    rows = [m(0, "RAPPORT_BUILDING", "반갑습니다."), u(1, "네"),
            m(1, "DIAGNOSIS_CONFIRM", "첫 영역부터 갑니다. 리더님이 보기에 '일관리'는 무엇을 하는 일입니까?"), u(2, "일을 틀로 만드는 일입니다."),
            m(2, "COMPETENCY_ALIGN", "세 가지 모두 실제로 있었던 일로 묻겠습니다. 하나씩 묻겠습니다. 최근에 일하는 방식을 고쳐 본 적 있나요?"), u(3, "있습니다.")]
    data = {"rows": rows, "ledger": {}, "guard_log": [], "status": "in_progress", "turns": 3}
    v = RC.v2_stats(data, {"episodes": []}, "", "Lucas")
    assert v["register2_n"] == 2 and any("보기에" in x for x in v["register2_list"]) and any("해요체 의문형" in x for x in v["register2_list"])
    assert v["same_pred_n"] == 1 and "묻겠습니다" in v["same_pred_list"][0]
    # 높임이 빠진 '보기에'는 어느 코치든 세고, 해요체 의문형은 해요체 코치에게는 어긋남이 아니다
    v = RC.v2_stats(data, {"episodes": []}, "", "Olivia")
    assert sum("보기에" in x for x in v["register2_list"]) == 1 and not any("해요체 의문형" in x for x in v["register2_list"])
