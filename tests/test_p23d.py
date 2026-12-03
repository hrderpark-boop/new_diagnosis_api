"""(2026-12-03 P23-4) 같은 일 판별기 일원화 · 영역 요약 사실성 검사 · 라포 말투 잔여 · 같은 사례 재진입(B안). LLM 호출 없음."""
import asyncio
import inspect
import os
import sys
from pathlib import Path

import pytest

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
    # (P23-6 판정) 다시 써도 남으면 — 두 문장으로는 나누고, 하기로 정한 일을 한 일로 쓴 문장은 그대로 둔다(재료 문장의 인용으로 바꾸지 않는다)
    out, done = CR.fix_summary(bad, EPS2, LEADER2, formal=True)
    assert done == {"joined": 1, "plural": 0}, done
    sents = [x for x in CR.split_sentences(out) if x.strip()]
    assert sents == ["리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨습니다.", "올해 초 야간조 다툼 때는 다음 날 반장과 교대표를 새로 짜셨습니다."]
    assert CR.summary_issues(out, EPS2, LEADER2) == {"decided": [1]} and '"' not in out and not hasattr(CR, "_quote_sentence")
    # (P23-6) 같은 재료 줄에 그 일을 실제로 했다는 표현이 함께 있으면 '하기로' 검사를 걸지 않는다
    eps_done = [EPS2[0], _item(2, "episode", "올해 초 야간조에서 교대 순서를 두고 다툼이 있었습니다",
                               "다음 날 반장과 교대표를 새로 짜고 첫 주는 제가 직접 야간을 맡기로 했고 그 주에는 야간을 직접 맡았습니다")]
    took = "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨습니다. 올해 초 야간조 다툼 때는 다음 날 반장과 교대표를 새로 짜고 첫 주 야간을 직접 맡으셨습니다."
    assert CR._decided_clause(eps_done[1]) == "" and CR.summary_issues(took, eps_done, LEADER2) == {}
    assert CR._decided_clause(EPS2[1]) != ""
    # 정했다는 말을 살린 문장 · 두 문장으로 쓴 글은 걸리지 않는다
    good = "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨습니다. 올해 초에는 다음 날 반장과 교대표를 새로 짜고 첫 주는 직접 야간에 나오기로 정하셨습니다."
    assert CR.summary_issues(good, EPS2, LEADER2) == {} and CR.fix_summary(good, EPS2, LEADER2, formal=True) == (good, {"joined": 0, "plural": 0})
    # ③ 한 사람을 여러 사람으로 — 행동을 말한 리더 문장의 대상이 '한 팀원'
    eps3 = [_item(1, "episode", "야간조 팀원들과 처음 일할 때 서로 조심스러웠습니다", "따로 불러 이야기를 들었습니다")]
    lead3 = ["야간조 팀원들과 처음 일할 때 서로 조심스러웠습니다. 특히 한 팀원이 말이 없어서 따로 불러 이야기를 들었습니다."]
    txt3 = "리더님은 야간조 팀원들을 따로 불러 이야기를 들으셨어요."
    assert CR.summary_issues(txt3, eps3, lead3).get("plural") == [0]
    assert CR.fix_summary(txt3, eps3, lead3, formal=False)[0] == "리더님은 야간조 팀원을 따로 불러 이야기를 들으셨어요."
    assert "plural" not in CR.summary_issues("리더님은 팀원들에게 초안과 검토를 나눠 맡기셨어요.",
                                             [_item(1, "episode", "개편 때 팀원마다 방식이 달랐습니다", "초안을 만드는 팀원과 검토하는 팀원의 역할을 나누고")],
                                             ["개편 때 팀원마다 방식이 달랐습니다. 초안을 만드는 팀원과 검토하는 팀원의 역할을 나누고 마감을 정했습니다."])
    # (P23-5 판정) '리더가 쓰지 않은 명사' 검사는 뺐다 — 낱말이 달라도 걸리지 않고, 다시 쓰기도 부르지 않는다
    assert CR.summary_issues("리더님은 5월 납품 검사 기록을 라인별로 다시 뽑아 점검 범위를 넓히셨습니다. 올해 초에는 교대표를 새로 짜기로 정하셨습니다.", EPS2, LEADER2) == {}
    assert not hasattr(CR, "unsaid_nouns") and "재료에 없는 낱말" not in inspect.getsource(CR._issue_note)
    # (P23-5) 때·상황을 문장 앞에 두라는 줄
    assert "때와 상황을 나타내는 낱말을 문장 앞에 둔다" in inspect.getsource(CR.render_close_summary)


def test_p23d_render_close_summary_rewrites_once_then_fixes(monkeypatch):
    from diag_project.services import close_render as CR
    bad = "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨고, 올해 초 야간조 다툼 때는 다음 날 반장과 교대표를 새로 짜셨습니다."
    good = "리더님은 5월 납품 검사 기록을 라인별로 다시 뽑으셨습니다. 올해 초 야간조 다툼 때는 다음 날 반장과 교대표를 새로 짜고 첫 주는 직접 야간에 나오기로 정하셨습니다."
    # 처음 것이 걸리면 까닭을 넘겨 한 번 다시 쓴다
    llm, info = _LLM([bad, good]), {}
    text, n = asyncio.run(CR.render_close_summary(llm, episodes=EPS2, persona_name="Jessica", leader_texts=LEADER2, info=info))
    assert text == good and n == 2 and len(llm.calls) == 2 and "정했다고 쓴다" in llm.calls[1]["prompt"] and "줄마다 한 문장씩" in llm.calls[1]["prompt"]
    assert info["fixed"] == {"joined": 0, "plural": 0} and info["left"] == {}
    # 다시 써도 남으면 — 두 문장으로 나누고, 하기로 정한 일을 한 일로 쓴 문장은 그대로 둔다(P23-6)
    llm, info = _LLM([bad, bad]), {}
    text, n = asyncio.run(CR.render_close_summary(llm, episodes=EPS2, persona_name="Jessica", leader_texts=LEADER2, info=info))
    assert info["fixed"] == {"joined": 1, "plural": 0} and info["left"] == {"decided": [1]} and len(llm.calls) == 2
    assert text.endswith("올해 초 야간조 다툼 때는 다음 날 반장과 교대표를 새로 짜셨습니다.") and '"' not in text
    # 걸리지 않으면 한 번으로 끝난다
    llm = _LLM([good])
    assert asyncio.run(CR.render_close_summary(llm, episodes=EPS2, persona_name="Jessica", leader_texts=LEADER2))[0] == good and len(llm.calls) == 1
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert "leader_texts=_lead_c, info=_cs_info" in route


# ── 3. 라포 말투 잔여 ──────────────────────────────────────────────────────────────────────────────────────
def test_p23d_rapport_short_answer_gets_fixed_receive():
    """(P23-5 판정) 가벼운 대화 두 턴의 열 자 이하 답 — LLM 을 부르지 않고 고정 받는 말만 쓴다. 리더가 하지 않은 말을 담지 않는다."""
    from diag_project.services import coach_v2 as V
    from diag_project.services import intro_messages as IM
    for coach, pool in IM.RAPPORT_SHORT_RECEIVE.items():
        assert 2 <= len(pool) <= 3 and pool[0] == "네." and all(len(x) <= 12 and "군요" not in x and "네요" not in x for x in pool), (coach, pool)
    # 밋밋하다·바쁘다는 답에는 그런 날도 있다는 말, 그 밖에는 짧은 받기 — 바로 앞 턴과 같은 말로 시작하지 않는다
    assert IM.rapport_short_receive("Daniel", "그냥 그래") == "그런 날도 있지요." and IM.rapport_short_receive("Jessica", "뭐 그럭저럭") == "그런 날도 있습니다."
    assert IM.rapport_short_receive("Ella", "지금 좀 그런데") == "네." and IM.rapport_short_receive("Lucas", "국밥") == "네."
    assert IM.rapport_short_receive("Ella", "국밥", "네. 점심은 드셨어요?") == "네, 알겠어요."
    assert IM.rapport_short_receive("Daniel", "그냥 그래요", "그런 날도 있지요. 오전은 어떠셨습니까?") == "네."
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert route.count("short_rule=True") == 2 and '_tm["rapport_recv"] = "short_fixed"' in route      # 가벼운 대화 두 턴에만, 호출 없이
    assert "_rcr_rs(_pn_rs) if _icq_rs(request.content) else _rsr_rs(_pn_rs, request.content, _prev_coach_text)" in route
    # 받는 말 호출 쪽의 한두 마디 처리(P23-4)는 뺐다
    assert not hasattr(V, "RAPPORT_SHORT_LINE") and "short_rule" not in inspect.signature(V.render_receive_s).parameters
    # '보기에' → '보시기에'
    for coach in ("Lucas", "Olivia"):
        assert not any("보기에" in x for x in IM.DEFINITION_VARIANTS[coach]) and any("리더님이 보시기에" in x for x in IM.DEFINITION_VARIANTS[coach])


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


# ── 4. 같은 사례 재진입 — B안(훑기 질문의 답이 같은 일이면 한 번만 다른 사례를 청한다) ─────────────────────────────
def test_p23d_fixed_lines_for_other_case_request():
    from diag_project.services import intro_messages as IM
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    sub_names = {s if isinstance(s, str) else s.get("name") for c in COMPETENCY_FRAMEWORK.values() for s in (c.get("subcompetencies") or [])}
    for coach in ("Ella", "Jessica", "Olivia", "Daniel", "Michael", "Lucas"):
        line = IM.persona_line(coach, "repeat_other")
        assert line.startswith("그 일 말고 다른 일") and line.endswith("?"), (coach, line)
        assert not any(n and n in line for n in sub_names)          # 하위역량 이름은 말하지 않는다
    src = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert "'repeat_heard')} {_pline_rp(_pn_rp, 'repeat_other')}" in src
    assert '_v2_on and _alt_on_r and _ep.get("kind") == "sweep" and not _ep.get("repeat_asked") and _alt_none_r < 2' in src      # 훑기 질문당 1회 · 영역에서 두 번이면 청하지 않는다
    assert '_alt_on_r = os.getenv("FM_REPEAT_OTHER") == "1"' in src                                      # (P23-6) 스위치 뒤 — 기본 꺼짐
    assert '_alt_none_r = sum(1 for e in _all_eps_r if e.get("repeat_alt") in ("none", "same"))' in src      # (P23-5) 없다 + 같은 일을 또 말함


@pytest.mark.parametrize("first_reply", ["none", "same", "off"])
def test_p23d_stub_route_other_case_request_flow(client, seed_data, monkeypatch, first_reply):
    """실제 라우트(스텁)로 조직관리 한 영역 — 훑기 질문에 앞의 일을 다시 꺼내면 한 번 다른 사례를 청한다.
    첫 훑기: 없다고 답함(또는 같은 일을 또 말함) → 그 일을 받아들이고 질문 하나 뒤에 닫는다. 둘째 훑기: 새 일을 말함 → 그 일로 간다(같은 일 기록 없음)."""
    import uuid
    from fastapi.testclient import TestClient  # noqa: F401
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    if first_reply == "off":
        monkeypatch.delenv("FM_REPEAT_OTHER", raising=False)      # (P23-6) 운영 기본값 — 다른 사례를 청하지 않는다
    else:
        monkeypatch.setenv("FM_REPEAT_OTHER", "1")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("FM_COACH_MODEL", raising=False)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from diag_project.services import bei_engine as B
    from diag_project.services.intro_messages import persona_line
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch = "organization_management"
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}["2"]          # Jessica
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/summary_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p23d-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": coach_uuid, "participant_id": login.json()["participant_id"],
                                                          "template_id": "10000000-0000-0000-0000-000000000008", "force_new": True}, headers=hdr)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]
    coach_text, queue, meta = start.json().get("coach_response_message") or "", list(ONBOARDING), {}
    first_story, n_sweep, asked_turns, log, reached_end = None, 0, [], [], False
    retold = ["아까 말씀드린 그 일에서요, 교육생 만족도가 낮게 나온 뒤에 제가 설문 의견을 정리해서 팀 회의에 가져갔습니다.",
              "아까 말씀드린 그 일에서요, 강사분들과 이야기해서 교육 목표를 현장 적용 쪽으로 바꿨습니다.",
              "아까 말씀드린 그 일에서요, 설문 의견과 질의응답을 정리해 팀 회의에서 나눈 것이 전부입니다."]
    new_story = "재작년 겨울에 창고 배치도를 제가 새로 그려서 반장 세 사람에게 나눠 주고 일주일 동안 같이 옮겼습니다."
    for i in range(1, 60):
        instr = meta.get("instruction_used")
        if queue:
            u = queue.pop(0)
        elif instr == "SWEEP_ANCHOR" and first_story:
            n_sweep += 1
            u = retold[n_sweep - 1]                                              # 앞의 깊은 사례를 다른 말로 다시 꺼낸다(같은 답 붙여넣기가 아니다)
        elif instr == "NO_CASE_REFRAME" and n_sweep:
            asked_turns.append(coach_text)
            u = ("그 일 말고는 없습니다." if first_reply == "none" else retold[2]) if n_sweep == 1 else new_story
        else:
            u = asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=instr, target_sub=meta.get("target"),
                                          bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei")))
            if instr == "COMPETENCY_ALIGN" and first_story is None:
                first_story = u                                                  # 첫 깊은 사례를 처음 꺼낸 답
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        coach_text = body.get("coach_response_message") or ""
        meta = body.get("_phase3a_metadata") or {}
        log.append((instr, u[:40], meta.get("instruction_used"), coach_text[:60]))
        if body.get("is_topic_completed") and body.get("has_next_chapter"):
            reached_end = True
            break
    if os.environ.get("P23D_DEBUG"):
        for x in log:
            print(x)
    assert reached_end and n_sweep == 2, log

    async def _q():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    store = client.portal.call(_q)
    eps = B.episodes(store, ch)
    sweeps = [e for e in eps if e.get("kind") == "sweep"]
    assert len(sweeps) == 2, [(e.get("kind"), e.get("idx"), e.get("status")) for e in eps]
    if first_reply == "off":
        # (P23-6) 스위치가 꺼져 있으면 '그 일 말고' 문구가 나가지 않는다 — 같은 일로 적고 바로 받아들인다(P18)
        gl_off = [g for g in (store.get("guard_log") or []) if isinstance(g, dict)]
        assert not asked_turns and not any(g.get("repeat_ask") for g in gl_off) and not any("그 일 말고" in (x[3] or "") for x in log)
        assert all(str(e.get("repeat_of")) == "1" and not e.get("repeat_asked") and not e.get("repeat_alt") for e in sweeps), sweeps
        assert sum(1 for g in gl_off if g.get("repeat_accept")) == 2
        return
    # 다른 사례를 청한 턴 — 훑기 질문마다 한 번, 고정 문구(들었다는 한마디 + 다른 일을 청하는 한마디)
    assert len(asked_turns) == 2 and all(t.strip() == f"{persona_line('Jessica', 'repeat_heard')} {persona_line('Jessica', 'repeat_other')}" for t in asked_turns), asked_turns
    one, two = sweeps
    # 첫 훑기 — 없다고 했다: 앞에서 꺼낸 그 일로 받아들였다(같은 일 기록은 원래 사례 1), 질문 하나 뒤에 닫혔다
    assert one.get("repeat_asked") == 1 and one.get("repeat_alt") == first_reply and str(one.get("repeat_of")) == "1" and one.get("status") in ("sweep_done", "no_case"), one
    assert int(one.get("leader_turns") or 0) <= 2
    # 둘째 훑기 — 새 일을 말했다: 같은 일 기록이 없고, 인용은 새 일의 말에서만 나왔다
    assert two.get("repeat_asked") == 1 and two.get("repeat_alt") == "new" and two.get("repeat_of") is None, two
    quotes = " ".join(((two.get("slots") or {}).get(k) or {}).get("quote") or "" for k in ("context", "action", "result"))
    assert "아까 말씀드린" not in quotes
    gl = [g for g in (store.get("guard_log") or []) if isinstance(g, dict)]
    assert sum(1 for g in gl if g.get("repeat_ask")) == 2 and [g.get("repeat_alt") for g in gl if g.get("repeat_alt")] == [first_reply, "new"]
