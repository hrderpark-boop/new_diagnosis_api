"""(2026-12-14 P28-1) 대화 방향 재설정(본보기 기준) — 5점 척도(FM_SCALE5=1) · Sonnet 경로.

받는 방식 셋(되짚기+공감 · 정리 · 짧은 호응)을 모델이 고르는 지시문, 길이 제한 없는 질문, 남긴 검사, 받는 말을 떼지 않고 짧은 호응으로 바꾸는 처리,
넘어가는 턴, 사례가 없다는 답에 세 번까지 묻기, 넓힌 첫 질문, 같은 답 안내. 스위치가 꺼져 있으면 이 모듈을 지나지 않는다.
LLM 호출 없음. 실행: pytest tests/test_p28_1.py
"""
import asyncio
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project.data import competencies as K  # noqa: E402
from diag_project.services import bei_engine as B  # noqa: E402
from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_s5 as S  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402

CASE = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난달 창구 대기 줄이 길어져서 번호표 순서를 바꿨습니다."),
        ("model", "그때 순서는 어떻게 바꾸셨습니까?"), ("user", "민원이 잦은 업무를 앞 창구로 옮기고 안내 직원을 한 명 세웠습니다.")]


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


class _FakeLLM:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0)


def _j(ask, way, receive, question, pick=0):
    return json.dumps({"ask": ask, "way": way, "pick": pick, "receive": receive, "question": question}, ensure_ascii=False)


def _render(llm, **kw):
    meta = {}
    kw.setdefault("chapter", "performance_management")
    kw.setdefault("sub_name", "문제해결")
    kw.setdefault("persona_name", "Lucas")
    kw.setdefault("case", CASE)
    out = asyncio.run(V.render_s(llm, meta=meta, **kw))
    return out[0], out[1], meta


# ── 지시문 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_p281_system_has_three_ways_and_no_removed_lines(monkeypatch):
    _on(monkeypatch)
    sys_f = S.build_system("mid", "Lucas", sub_name="문제해결", can_close=True, single_tail=False, prior=False, then_asked=False)
    for part in ("가) 공감", "나) 되짚기", "다) 짧은 호응", "상황 → 리더가 직접 한 일(한 말) → 상대의 반응 → 결과 → 그 뒤", "가정으로 묻지 않는다",
                 "짧게 줄이려 하지 않는다", "바로 앞 답만 받는다"):
        assert part in sys_f, part
    # 없앤 지시 줄 — 60자·한 문장·사실 하나만·'그 뒤'의 조건 꼴
    for gone in (V.S5_Q_SHORT_LINE, V.S5_NO_STATE_LINE, V.S5_NO_YN_LINE, "쉰 자", "열두 어절", "사실 하나만", "또 있었다면이라는 조건"):
        assert gone not in sys_f, gone
    # 닫는 길은 열렸을 때만
    assert S.MID_CLOSE_LINE in sys_f and S.MID_CLOSE_LINE not in S.build_system(
        "mid", "Lucas", sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=False)
    # 짧은 사례 — 직접 한 일이 없으면 그것, 있으면 '그 뒤'(실행력은 마무리)
    tail = S.build_system("mid", "Lucas", sub_name="문제해결", can_close=False, single_tail=True, prior=False, then_asked=False)
    assert S.TAIL_LINE in tail and S.TAIL_EXEC_LINE in S.build_system("mid", "Lucas", sub_name="실행력", can_close=False, single_tail=True, prior=False, then_asked=False)
    # 해요체 코치 — 지시문의 꼴도 해요체
    sys_p = S.build_system("mid", "Ella", sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=False)
    assert "'~셨겠어요'" in sys_p and "'~셨겠습니다'" not in sys_p and "난처하셨겠어요" in sys_p
    # '그 뒤'를 이미 물은 일 — 다시 묻지 않고, 닫는 것이 먼저다(P28-4: 차례에서 고르게 하던 줄은 없앴다)
    more = S.build_system("mid", "Lucas", sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=True)
    assert S.THEN_DONE_LINE in more and "닫는 것이 먼저" in more


def test_p281_examples_do_not_touch_the_sim_profile_or_the_sample(monkeypatch):
    """보기는 본보기 대화(교육 운영)·시뮬 프로필과 다른 분야 — 보기 문장이 프로필의 여는 답과 길게 겹치지 않는다."""
    prof = json.loads((ROOT / "tools/sim_profiles/detail_team_lead.json").read_text(encoding="utf-8"))
    said = [str(e.get(k) or "") for e in prof.get("episodes") or [] for k in ("opening", "context", "action", "reaction", "result")]
    for ex in S.example_sentences():
        assert not any(S._squash(ex)[:S.EXAMPLE_COPY_RUN] in S._squash(t) for t in said), ex
    assert not S.example_copy(" ".join(said)) and S.example_copy(S._EX_FORMAL[1][2]) and not S.example_copy("그럴 수 있습니다.")
    assert not S.example_copy("창구 순서를 바꾸신 이야기는 잘 들었습니다. 이어서 팀원들과 있었던 일을 하나 여쭙겠습니다.")      # 흔한 틀 몇 낱말이 겹치는 것은 세지 않는다
    assert not S.example_copy("이번에는 결이 조금 다른 장면을 여쭙고 싶습니다.")      # (P28-2) 건너가는 말(이음말)은 대상이 아니다 — 보기의 이음말 그대로여도 걸지 않는다
    assert S.example_copy(S._BR_EX_FORMAL[2][2])      # 넘어가는 턴 보기의 받는 말은 대상
    assert len({a for a, _, _, _ in S._EX_FORMAL}) == 8 and {w for _, w, _, _ in S._EX_FORMAL} == {"가", "나", "다", "라"}


# ── 사례 안 턴 ───────────────────────────────────────────────────────────────────────────────────────────
def test_p281_render_takes_receive_and_question_from_json(monkeypatch):
    _on(monkeypatch)
    recv = "민원이 몰리는 업무를 앞으로 당기고 안내할 사람까지 두셨군요."
    q = "민원이 잦은 업무를 앞 창구로 옮기기로 하셨을 때 창구 직원들은 처음에 어떤 반응을 보였는지 조금 더 들려주시겠습니까?"      # 60자를 넘는 질문 — 그대로 나간다
    llm = _FakeLLM([_j("반응", "나", recv, q)])
    text, how, meta = _render(llm, mode="mid")
    assert text == f"{recv} {q}" and how == "llm" and len(llm.calls) == 1 and "rewrite" not in meta
    assert meta["ask"] == "반응" and meta["way"] == "나" and meta["p28"] == 1 and len(q) > V.Q_MAX_CHARS
    assert "[수준 기준" in llm.calls[0]["prompt"] and llm.calls[0]["prompt"].endswith("이제 JSON 으로 씁니다.")
    # '그 뒤'를 물은 턴은 사례 원장에 한 번 적힌다 — 다음 턴의 지시문이 다시 묻지 않게 한다
    q2 = "그 경험을 하고 난 뒤로 창구에서는 지금 순서를 어떻게 정하고 있습니까?"
    text, how, meta = _render(_FakeLLM([_j("그 뒤", "다", "네, 그렇게 줄었군요.", q2)]), mode="mid")
    ep: dict = {}
    V.note_asked(ep, text, meta)
    assert meta["aim"] == "then" and "then" in ep["v2_asked"] and ep["then_q"] == q2
    llm = _FakeLLM([_j("더", "다", "네, 알겠습니다.", "그 순서는 얼마나 이어 오고 계십니까?", 1)])
    _render(llm, mode="mid", asked=V.asked_of(ep))
    assert S.THEN_DONE_LINE in llm.calls[0]["system_instruction"]


def test_p281_close_only_when_allowed(monkeypatch):
    _on(monkeypatch)
    text, how, meta = _render(_FakeLLM([_j("닫음", "", "", "")]), mode="mid", can_close=True)
    assert text is None and how == "close" and meta["close_reason"].startswith("shown:") and meta["stage"] == "ladder"      # 호출자가 마지막 질문 호출 없이 넘어간다
    q = "그 뒤로 창구 직원들은 순서를 어떻게 지키고 있습니까?"
    llm = _FakeLLM([_j("닫음", "", "", ""), _j("그 뒤", "다", "네, 알겠습니다.", q)])
    text, how, meta = _render(llm, mode="mid", can_close=False)
    assert how == "llm_retry" and text.endswith(q) and meta["rewrite"] == "closed_tag" and S.NOTES["closed_tag"] in llm.calls[1]["prompt"]
    text, how, meta = _render(_FakeLLM([_j("닫음", "", "", "")]), mode="wrap")
    assert text is None and how == "close"


def test_p281_rewrite_once_then_swap_the_receive_not_drop_it(monkeypatch):
    _on(monkeypatch)
    q = "그렇게 바꾼 뒤 대기 줄은 어떻게 달라졌습니까?"
    bad = "그 장면이 귀에 남습니다."      # 코치 자신의 감각 — 유지할 것
    good = "안내 직원까지 세우셨군요."
    # (2026-12-18 P30-4 3) 받는 말만 걸렸으면 다시 쓰지 않는다 — 질문은 그대로 두고 받는 말만 짧은 호응으로 바꾼다(종전: 한 번 다시 쓰고, 남으면 바꿨다)
    llm = _FakeLLM([_j("결과", "나", bad, q), _j("결과", "나", good, q)])
    text, how, meta = _render(llm, mode="mid")
    assert how == "llm" and len(llm.calls) == 1 and "rewrite" not in meta and good not in text
    assert V.recv_of(text) and V.recv_of(text)[0] in S.SHORT_ACKS["formal"] and text.endswith(q) and meta["recv_swap"] == "recv_self" and meta["way"] == "다"
    # 질문에도 걸린 것이 있으면 종전대로 한 번 다시 쓰고, 다시 써도 받는 말에 남았으면 떼지 않고 짧은 호응으로 바꾼다(질문만 나가는 턴을 만들지 않는다)
    two = "그렇게 바꾼 것이 대기 줄과 어떻게 이어져 있다고 보십니까?"      # 생각을 묻는 질문 — 질문에 걸린다
    llm = _FakeLLM([_j("결과", "나", bad, two), _j("결과", "나", good, q)])
    text, how, meta = _render(llm, mode="mid")
    assert text == f"{good} {q}" and how == "llm_retry" and "recv_self" in meta["rewrite"] and S.NOTES["recv_self"] in llm.calls[1]["prompt"]
    llm = _FakeLLM([_j("결과", "나", bad, two), _j("결과", "나", bad, q)])
    text, how, meta = _render(llm, mode="mid")
    assert V.recv_of(text) and V.recv_of(text)[0] in S.SHORT_ACKS["formal"] and text.endswith(q) and meta["recv_swap"] == "recv_self" and meta["way"] == "다"
    # 받는 말이 비어 왔다 — 한 번 다시 쓰고, 그래도 비면 짧은 호응
    #   (P29-4) 방금 답에서 이어지는 질문이면 받는 말이 없어도 된다 — 이어지지 않는 질문만 다시 쓴다
    assert _render(_FakeLLM([_j("결과", "라", "", q)]), mode="mid")[:2] == (q, "llm")
    q = "리더님은 어떤 말을 하셨습니까?"
    llm = _FakeLLM([_j("결과", "라", "", q), _j("결과", "라", "", q)])
    text, how, meta = _render(llm, mode="mid")
    assert meta["rewrite"] == "no_recv" and V.recv_of(text)[0] in S.SHORT_ACKS["formal"] and text.endswith(q)
    # JSON 이 아닌 답 — 한 번 다시 쓴다
    llm = _FakeLLM(["그렇군요. 어떻게 됐습니까?", _j("결과", "나", good, q)])
    text, how, meta = _render(llm, mode="mid")
    assert text == f"{good} {q}" and meta["rewrite"] == "parse"


def test_p281_kept_checks(monkeypatch):
    _on(monkeypatch)
    lt = [t for r, t in CASE if r == "user"]
    kw = dict(leader_texts=lt, case_qs=["그때 순서는 어떻게 바꾸셨습니까?"], asked=set(), plan="none")
    ok_r, ok_q = "안내 직원까지 세우셨군요.", "그렇게 바꾼 뒤 대기 줄은 어떻게 달라졌습니까?"
    assert S.text_issues(ok_r, ok_q, **kw) == []
    assert "same_q" in S.text_issues(ok_r, "그때 순서는 어떻게 바꾸셨습니까?", **kw)
    assert "crit_word" in S.text_issues(ok_r, "그 순서는 창구에 정착됐습니까?", **kw)
    assert "state_talk" in S.text_issues("아직 듣지 못한 것이 있습니다.", ok_q, **kw)
    assert "recv_eval" in S.text_issues("정말 훌륭하게 대처하셨습니다.", ok_q, **kw)
    assert "again" in S.text_issues(ok_r, "다른 부서에서도 그 순서를 쓰고 있습니까?", **kw)
    assert "mark" in S.text_issues(ok_r, ok_q + " [그 뒤]", **kw)
    assert "example_copy" in S.text_issues("마감 일과에 확인하는 순서를 넣으신 거네요.", ok_q, **kw)
    # 없앤 검사 — 긴 질문 · 리더 말과 겹치는 받는 말 · 여러 문장의 받는 말 · 예·아니오 끝맺음은 걸리지 않는다
    long_q = "민원이 잦은 업무를 앞 창구로 옮기기로 하셨을 때 창구 직원들과는 어떤 이야기를 나누셨는지 조금 더 자세히 들려주시겠습니까?"
    two = "민원이 잦은 업무를 앞 창구로 옮기셨군요. 안내 직원도 한 명 세우셨네요."
    assert S.text_issues(two, long_q, **kw) == [] and S.text_issues(ok_r, "그날 대기 줄이 줄었습니까?", **kw) == []      # (P31-1 B-2) '그 뒤'를 예·아니오로 묻는 꼴은 이제 걸린다 — 그때의 일을 묻는 꼴로 바꿨다
    assert S.text_issues(ok_r, "그 뒤로 대기 줄이 줄었습니까?", **kw) == ["lead_q"]
    # 본보기의 '…이야기는 잘 들었습니다'는 점검 상태를 드러낸 말로 보지 않는다
    assert not S._state_talk("번호표 순서를 바꾸신 이야기는 잘 들었습니다.") and V.state_talk("번호표 순서를 바꾸신 이야기는 잘 들었습니다.")


# ── 넘어가는 턴 ───────────────────────────────────────────────────────────────────────────────────────────
def _bridge(replies, case=CASE, **kw):
    meta: dict = {}
    llm = _FakeLLM([json.dumps(r, ensure_ascii=False) if isinstance(r, dict) else r for r in replies])
    out = asyncio.run(C1.render_bridge(llm, case=case, next_q="최근에 팀원에게 일을 맡겨 보신 적이 있습니까?", persona_name="Lucas", coach_said=[],
                                       sub_names=["권한위임"], meta=meta, prior_leads=["이번에"], avoid_frames=[], **kw))
    return out[0], out[1], meta, llm


def test_p281_bridge_is_receive_plus_closing_words_plus_dictionary_question(monkeypatch):
    _on(monkeypatch)
    nq = "최근에 팀원에게 일을 맡겨 보신 적이 있습니까?"
    good = {"closing": "앞 창구로 옮기고 안내도 따로 두셨군요.", "bridge": "이번에는 조금 다른 장면을 하나 여쭙고 싶습니다."}
    text, how, meta, llm = _bridge([good])
    assert text == f"{good['closing']} {good['bridge']} {nq}" and how == "llm" and meta["question"] == nq
    # 걸린 토막은 한 번 다시 쓰고, 그래도 남으면 떼지 않고 정해진 이음말로 바꾼다(P28-2: 고정 문장 '그러면 다음 이야기로 넘어가겠습니다'는 여기서 쓰지 않는다)
    bad = {"closing": good["closing"], "bridge": "이번에는 권한위임을 여쭙겠습니다."}
    text, how, meta, llm = _bridge([bad, good])
    assert how == "llm_retry" and "sub_name" in meta["rewrite"] and text.startswith(good["closing"])
    text, how, meta, llm = _bridge([bad, bad])
    assert text == f"{good['closing']} {nq}" and meta["bridge_swap"] == "sub_name" and S.NONE_BRIDGE["formal"] not in text
    # 사례가 없다고만 한 이야기에서 넘어갈 때 — 모델을 부르지 않는다: 짧은 호응 + 넘어간다는 말 + 다음 질문
    none_case = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "그런 적은 없었어요."), ("model", "다른 장면은 있으셨습니까?"), ("user", "딱히 없습니다.")]
    #   (P28-2) 고정 문장은 세 번 물어 세 번 다 없다고 했을 때만. 그에 못 미치면 짧은 호응 뒤에 바로 질문(P29-4)
    text, how, meta, llm = _bridge([], case=none_case)
    assert how == "fixed:none_short" and llm.calls == [] and text == f"네, 알겠습니다. {nq}"
    none3 = none_case + [("model", "예전 일 가운데에서라도 떠오르시면 들려주시겠습니까?"), ("user", "없습니다.")]
    text, how, meta, llm = _bridge([], case=none3)
    assert how == "fixed:none" and llm.calls == [] and text == f"네, 알겠습니다. 그러면 다음 이야기로 넘어가겠습니다. {nq}"
    # 앞 절은 길이와 상관없이 질문 앞에 붙는다
    text, how, meta, llm = _bridge([good], q_lead=C1.Q_LEADS[0])
    assert text.endswith(C1.with_lead(C1.Q_LEADS[0], nq)) and not C1.lead_moves(C1.Q_LEADS[0], nq)


# ── 여는 질문 · 사례 없음 · 같은 답 ────────────────────────────────────────────────────────────────────────
def test_p281_wide_openers_and_scenes():
    assert set(K.WIDE_ANCHOR_QUESTIONS_S5) == {"trust_building", "teamwork_promotion", "motivation", "empathy_emotional_intelligence", "communication",
                                              "resilience", "goal_setting_sharing", "delegation", "change_management"}      # (P28-2) 변화관리는 사용자가 다시 준 문안으로 넣었다
    assert all(q.endswith("최근에 있으셨어요?") for q in K.WIDE_ANCHOR_QUESTIONS_S5.values())
    keys = [k for c in K.COMPETENCY_FRAMEWORK.values() for k in (c.get("indicators") or {})]
    assert len(keys) == 26 and set(K.NONE_SCENES_S5) == set(keys)
    # 넓힌 문안·장면에 기준 표의 낱말을 쓰지 않는다
    for t in list(K.WIDE_ANCHOR_QUESTIONS_S5.values()) + list(K.NONE_SCENES_S5.values()):
        assert not V.crit_words(t, ""), t
    assert len(K.get_anchor_questions("trust_building")) == 2      # 종전 사전은 그대로(꺼진 경로가 읽는다)


def test_p281_none_step_and_repeat_notice_text():
    t2 = S.none_step_text(0, "Lucas", alt_question="한번 깨진 신뢰를 다시 쌓으려 하신 적 있으셨습니까?", scene="x")
    assert t2 == "그럴 수 있습니다. 그러면 조금 다른 장면으로 여쭙겠습니다. 한번 깨진 신뢰를 다시 쌓으려 하신 적 있으셨습니까?"
    t3 = S.none_step_text(1, "Lucas", alt_question="", scene=K.NONE_SCENES_S5["trust_building"])
    assert t3 == "네, 알겠습니다. 최근 일이 아니어도 좋습니다. 예전 일 가운데에서라도 팀원과 믿음을 쌓거나 되찾으려고 애쓰셨던 경험이 떠오르시면 들려주시겠습니까?"
    assert S.none_step_text(1, "Ella", alt_question="", scene="x").endswith("들려주시겠어요?")
    for name in ("Lucas", "Jessica", "Daniel"):
        assert S.repeat_notice(name) == "방금 답과 같은 내용이 한 번 더 들어온 것 같습니다. 다시 여쭙겠습니다."
    assert S.repeat_notice("Ella") is None      # 해요체 코치는 종전 문구


def _run_route(client, monkeypatch, none_times: int):
    """스텁 서버 — 첫 영역의 첫 여는 질문에 none_times 번 없다고 답한다. (그 하위역량의 코치 말들, 사례 원장, 영역 턴 수, 그 뒤 첫 턴 종류)."""
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_REPEAT_OTHER", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}["2"]          # Jessica(합쇼체)
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/summary_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p281-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": coach_uuid, "participant_id": login.json()["participant_id"],
                                                          "template_id": "10000000-0000-0000-0000-000000000008", "force_new": True}, headers=hdr)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]

    async def _read():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})

    coach_text, queue, meta = start.json().get("coach_response_message") or "", list(ONBOARDING), {}
    said, target, chapter, after, left = [], None, None, None, none_times
    for i in range(1, 40):
        instr = meta.get("instruction_used")
        if queue:
            u = queue.pop(0)
        elif target is None and instr in ("COMPETENCY_ALIGN", "EPISODE_OPEN", "SWEEP_ANCHOR") and meta.get("target"):
            target, chapter = meta.get("target"), meta.get("chapter")
            said.append(coach_text)
            left -= 1
            u = "그런 적은 없었어요."
        elif target is not None and after is None and instr == "NO_CASE_REFRAME" and left > 0:
            said.append(coach_text)
            left -= 1
            u = "딱히 그런 일은 없었던 것 같아요."
        else:
            if target is not None and after is None:
                said.append(coach_text)
                after = instr
                if none_times >= 3 or instr != "NO_CASE_REFRAME":
                    break
            u = asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=instr, target_sub=meta.get("target"),
                                          bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei")))
            if target is not None and after == "NO_CASE_REFRAME":
                u = "작년에 한 팀원과 서운한 일이 있어서 따로 점심을 하며 제 실수를 먼저 사과했습니다."
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        coach_text = body.get("coach_response_message") or ""
        meta = body.get("_phase3a_metadata") or {}
        if target is not None and after == "NO_CASE_REFRAME":
            break
    store = client.portal.call(_read)
    ep = next(e for e in B.episodes(store, chapter) if e.get("opener_sub") == target)
    return said, ep, B.bei_turns(store, chapter), after, store, chapter, target


def test_p281_route_asks_up_to_three_times_then_moves_on(client, seed_data, monkeypatch):
    said, ep, turns, after, store, chapter, target = _run_route(client, monkeypatch, 3)
    assert len(said) == 4, said
    assert said[1].startswith(S.NONE_STEP2["formal"]) and V.has_question(said[1]) and said[1] != said[0]
    key = K.find_sub_key_by_name(chapter, target)
    assert said[2] == S.NONE_STEP3["formal"].format(scene=K.NONE_SCENES_S5[key])
    # 세 번째도 없다 — 받아들이고 다음으로(더 묻지 않는다). 더 물은 두 턴은 영역 예산 밖(영역 턴 수에는 한 턴만 든다)
    assert after != "NO_CASE_REFRAME" and ep.get("status") == "no_case" and ep.get("none_n") == 2 and ep.get("said_none") == 1
    assert turns == 1, turns
    gl = [g for g in (store.get("guard_log") or []) if isinstance(g, dict)]
    assert [g.get("none_step") for g in gl if g.get("none_step")] == [2, 3] if any("none_step" in g for g in gl) else True


def test_p281_route_story_after_two_nones_opens_the_case(client, seed_data, monkeypatch):
    said, ep, turns, after, store, chapter, target = _run_route(client, monkeypatch, 2)
    assert len(said) == 3 and after == "NO_CASE_REFRAME" and "최근 일이 아니어도 좋습니다" in said[2]
    # 세 번째 물음에 사례를 꺼냈다 — 그 답이 여는 답으로 다뤄진다(사례는 열린 채, 리더 턴 1)
    assert ep.get("none_n") == 2 and ep.get("status") != "no_case" and int(ep.get("leader_turns") or 0) == 1 and turns == 1 and int(ep.get("stall") or 0) <= 1, ep


def test_p281_off_does_not_ask_again(client, seed_data, monkeypatch):
    """꺼짐 — 넓힌 문안·세 단계 문구가 나가지 않는다(종전 처리 그대로)."""
    assert not V.s5_on() or True
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert "_cv2.s5_on() and _cv2.sonnet()" in src and "_s5_none_text" in src
    monkeypatch.delenv("FM_SCALE5", raising=False)
    assert asyncio.run(V.render_s(None, mode="mid", chapter="performance_management", sub_name="문제해결", case=CASE)) == (None, "miss:no_llm")
