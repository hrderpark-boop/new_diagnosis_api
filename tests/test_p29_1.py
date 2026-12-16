"""(2026-12-16 P29-1) 12/16 실세션(리포트 42) 검토 반영 — 5점 척도(FM_SCALE5=1) 경로.

  A·B-6. 한 번 있었던 일을 말한 문장이 '평소' 같은 낱말 때문에 일반화로 떨어지지 않는다 · 넓힌 첫 질문으로 연 사례도 그 하위역량의 근거 사례다.
  B-4. 없다고 닫은 질문의 일을 다음 여는 질문에서 떠올려 말하면 닫은 하위역량의 사례로 연다 · 건너뛴 질문은 뒤에 다시 묻는다.
  B-5. 대화 쪽의 강한 근거를 분석 쪽과 같은 함수로 본다.  B-7. 없다고 한 답·답하는 모습은 서술에 적지 않는다.  B-8. 조사.
  C-9. 공감의 조건·상한.  C-10. 이음말은 한 번 걸러.  C-11. '아니면'으로 이은 두 물음.
LLM 호출 없음. 실행: pytest tests/test_p29_1.py
"""
import asyncio
import json
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project import llm_service as L  # noqa: E402
from diag_project.data import competencies as K  # noqa: E402
from diag_project.services import avoidance_detector as AD  # noqa: E402
from diag_project.services import bei_engine as B  # noqa: E402
from diag_project.services import case_match as CM  # noqa: E402
from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_s5 as S  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402
from diag_project.services import episode_context as EC  # noqa: E402
from diag_project.services import level_gate as LG  # noqa: E402
from tests.test_p28_2 import _FakeLLM, _on  # noqa: E402

# 한 번 있었던 일인데 습관 표지가 든 문장 · 되풀이해 온 일(지난 일로 말함)
ONCE = ("평소 사진을 좋아하던 직원에게 안내 책자 사진을 맡겨 새 책자에 실었습니다.", "손님이 몰렸을 때는 제가 창구로 나가 번호표를 나눠 드렸습니다.",
        "보통 총무가 하던 정산을 막내에게 맡겼고 같이 검산했습니다.")
HABIT = ("저는 보통 직원들의 말을 먼저 듣는 편입니다.", "바쁠 때는 제가 직접 처리합니다.", "항상 대화가 중요하다고 생각합니다.")


# ── B-6 일반화 거름 ────────────────────────────────────────────────────────────────────────────────────────
def test_p291_one_time_deed_with_a_habit_word_goes_to_the_gate():
    for x in ONCE:
        assert AD.is_generalized_evidence(x) and not AD.is_generalized_in_case(x), x      # 종전 규칙에는 걸린다
        assert LG.split_generalized([x]) == ([], [x]) and LG.split_generalized([x], []) == ([x], []), x
    for x in HABIT:
        assert AD.is_generalized_in_case(x) and LG.split_generalized([x], []) == ([], [x]), x      # 사례 없이 늘 그렇다는 말은 그대로 거른다
    # 늘 하는 일을 말한 문장도 한 일이 든 사례의 한 문장이면 게이트가 사례 전체로 본다
    x = "지금은 새 직원이 올 때마다 그 표로 첫 주를 시작하고 있습니다."
    eps = [{"id": "1", "chapter": "people_management", "text": f"작년 봄에 첫 주 안내표를 만들었습니다. {x}", "leader_texts": [x]}]
    assert LG.split_generalized([x], []) == ([], [x]) and LG.split_generalized([x], eps) == ([x], [])
    for t, want in (("맡겼고", 1), ("나눴습니다", 1), ("했을 때", 1), ("있습니다", 0), ("하겠습니다", 0), ("듣는 편입니다", 0)):
        assert AD.tells_past(t) == bool(want), t


def _gate_service(monkeypatch, quote, seen):
    """한 칸(동기부여)의 근거가 quote 하나인 게이트 실행 — 게이트 호출에 무엇이 갔는지 seen 에 적는다."""
    async def _gate(ckey, candidates, llm, provider=None):
        seen.append({s: list(c["evidence"]) for s, c in candidates.items()})
        return {s: {"verified_level": 3, "category": "구체행동", "reason": "", "downgraded": False, "dropped": False, "pending": False} for s in candidates}

    async def _none(*a, **k):
        return []
    monkeypatch.setattr(LG, "gate_verify_levels", _gate)
    monkeypatch.setattr(LG, "reselect_evidence", _none)
    svc = L.GeminiService.__new__(L.GeminiService)
    svc._analysis_user_turns, svc._episode_index = [], []
    monkeypatch.setattr(L.GeminiService, "provider", lambda self: "claude")
    got = {}
    monkeypatch.setattr(L.GeminiService, "_finalize_ledger", lambda self, r, c, gate=None: got.update(gate or {}))
    res = {"people_management": {"_parsed": {"동기부여": {"evidence": [quote], "level": 3}}, "_asked_list": ["동기부여"], "_chapter_text": quote}}
    asyncio.run(svc._run_level_gate(res))
    return got


def test_p291_level_gate_no_longer_drops_the_case_before_the_gate(monkeypatch):
    _on(monkeypatch)
    seen: list = []
    got = _gate_service(monkeypatch, ONCE[0], seen)
    assert seen == [{"동기부여": [ONCE[0]]}] and got["동기부여"]["verified_level"] == 3
    # 꺼진 경로 — 종전 그대로 게이트 없이 떨어진다
    monkeypatch.delenv("FM_SCALE5", raising=False)
    seen = []
    got = _gate_service(monkeypatch, ONCE[0], seen)
    assert seen == [] and got["동기부여"]["dropped"] and got["동기부여"]["category"] == "일반화"


def test_p291_cases_opened_by_wide_questions_belong_to_their_sub():
    """넓힌 첫 질문 아홉 — 분석 쪽은 문안이 아니라 사례 원장의 연 하위역량으로 근거 사례를 찾는다."""
    n = 0
    for ch, comp in K.COMPETENCY_FRAMEWORK.items():
        for key, ind in (comp.get("indicators") or {}).items():
            if key not in K.WIDE_ANCHOR_QUESTIONS_S5:
                continue
            n += 1
            store, ep = B.new_episode({}, ch, ind["name"], key, kind="sweep", first_turn_index=7)
            other = next(i["name"] for i in comp["indicators"].values() if i["name"] != ind["name"])
            store = B.close_episode(store, ch, ep, "sweep_done", [{"sub": other, "strength": "strong", "quote": ONCE[0]}], [i["name"] for i in comp["indicators"].values()])
            msgs = [{"role": "model", "content": K.WIDE_ANCHOR_QUESTIONS_S5[key], "turn_index": 6, "event_id": None, "chapter": ch},
                    {"role": "user", "content": ONCE[0], "turn_index": 7, "event_id": "e1", "chapter": ch}]
            idx = EC.build_episode_index(msgs, [{"id": "e1", "chapter": ch, "summary": "보완: x", "mapped_subcompetency": other}], store)
            own = L._own_episodes(idx, ch, ind["name"])
            assert idx[0]["opener_sub"] == ind["name"] and [e["id"] for e in own] == ["e1"], key
    assert n == 9


# ── B-5 같은 기준 ──────────────────────────────────────────────────────────────────────────────────────────
def test_p291_dialogue_uses_the_same_rule_for_strong_labels():
    lab = [{"sub": "동기부여", "strength": "strong", "quote": "직원들의 말을 먼저 듣는"}, {"sub": "공감(감성지능)", "strength": "weak", "quote": ""}]
    out, down = CM.shared_strong(lab, [HABIT[0]])
    assert down == ["동기부여"] and out[0]["strength"] == "weak" and lab[0]["strength"] == "strong"
    out, down = CM.shared_strong([{"sub": "동기부여", "strength": "strong", "quote": "안내 책자 사진을 맡겨"}], [ONCE[0]])
    assert down == [] and out[0]["strength"] == "strong"
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert "_shs_c(labels" in src and "is_generalized_in_case" in (ROOT / "diag_project/services/level_gate.py").read_text(encoding="utf-8")


# ── B-4 늦게 떠올린 답 ──────────────────────────────────────────────────────────────────────────────────────
def test_p291_late_mark_and_judge_item(monkeypatch):
    for x in ("아 맞다, 작년에 하나 있었습니다.", "아, 생각났습니다. 작년 일인데요.", "아까 그거 하나 있네요.", "방금 여쭤보신 것 말인데요, 있었습니다.", "기억이 났습니다. 봄에요."):
        assert CM.late_mark(x), x
    for x in ("작년에 창구를 옮긴 일이 있습니다.", "맞습니다. 그렇게 했습니다.", "직원에게 물어보니 아까 그 일이 맞다고 했습니다."):
        assert not CM.late_mark(x), x
    from diag_project.llm_schemas import slot_judge_schema
    from diag_project.services.slot_judge import judge_slots
    assert "answers" not in slot_judge_schema()["properties"] and "answers" in slot_judge_schema(with_late=True)["properties"]
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    slots = {k: {"status": "empty", "quote": ""} for k in B.SLOT_KEYS}
    rep = json.dumps({"answers": "앞 질문", "slots": slots, "no_case": False, "switched_case": False, "specific": True, "incident": True}, ensure_ascii=False)
    late = {"prev_q": "앞 질문 문장입니까?", "prev_sub": "동기부여", "prev_def": "가", "now_sub": "공감(감성지능)", "now_def": "나", "mark": True}
    llm = _FakeLLM([rep, rep])
    tr = [("model", "질문입니까?"), ("user", "아 맞다, 있었습니다.")]
    assert asyncio.run(judge_slots(llm, transcript=tr, prev_slots=None, late=late))["answers"] == "앞 질문"
    assert "앞 질문 문장입니까?" in llm.calls[0]["prompt"] and "떠올렸다는 말로 시작한다" in llm.calls[0]["prompt"]
    assert "answers" not in asyncio.run(judge_slots(llm, transcript=tr, prev_slots=None)) and "answers" not in llm.calls[1]["prompt"]


def test_p291_strong_label_releases_no_case_in_the_same_area(monkeypatch):
    ch, subs = "organization_management", ["비전 제시 및 공유", "전략적 사고", "변화관리(변화지향)"]

    def _store():
        st, ep = B.new_episode({}, ch, subs[0], None)
        ep["said_none"] = 1
        st = B.mark_no_case(B.close_episode(st, ch, ep, "no_case", [], subs), ch, subs[0])
        st, ep2 = B.new_episode(st, ch, subs[1], None)
        return B.close_episode(st, ch, ep2, "done", [{"sub": subs[0], "strength": "strong", "quote": "그린 그림을 벽에 붙였습니다"}], subs)
    _on(monkeypatch)
    st = _store()
    assert st["no_case_subs"][ch] == [] and not any(e.get("said_none") for e in B.episodes(st, ch)) and B.episodes(st, ch)[0]["none_released"] == 1
    monkeypatch.delenv("FM_SCALE5", raising=False)
    assert _store()["no_case_subs"][ch] == [subs[0]]      # 꺼진 경로는 종전 그대로


def _late_route(client, monkeypatch, answers, first="아 맞다, ", now_said=""):
    """첫 여는 질문에 세 번 없다고 답한 뒤, 다음 여는 질문에 '아 맞다 …'로 답한다 — (그 턴의 코치 말, 판정 입력들, 사례 원장, 영역, 앞 하위역량, 건너뛴 하위역량)."""
    for k, v in dict(FM_LLM_STUB="1", FM_PREWARM="0", FM_COACH_V2="1", FM_COACH_MODEL="sonnet", FM_SCALE5="1").items():
        monkeypatch.setenv(k, v)
    for k in ("FM_HALF_LEVEL", "FM_REPEAT_OTHER", "LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from diag_project.services import slot_judge as SJ
    from tools.sim_leader import ONBOARDING
    real, lates, renders = SJ.judge_slots, [], []

    async def _judge(llm, **kw):
        late = kw.pop("late", None)
        out = await real(llm, **kw)
        if late:
            lates.append(late)
            out = {**out, "answers": answers, "now_said": now_said, "no_case": answers == "앞 질문"}      # 지금 질문에는 해당하는 일이 없다고 본 판정이어도
        return out

    async def _render(llm, **kw):
        renders.append(kw)
        return "아, 앞에서 여쭌 일이 떠오르셨군요. 그때 무엇부터 하셨습니까?", "llm"
    monkeypatch.setattr(SJ, "judge_slots", _judge)
    monkeypatch.setattr(V, "render_s", _render)
    coach = {v: k for k, v in COACH_UUID_TO_KEY.items()}["2"]
    login = client.post("/api/v1/participants/token", json={"email": f"p291-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "홍길동", "group_code": "G-TEST"}).json()
    hdr = {"Authorization": f"Bearer {login['access_token']}"}
    sid = client.post("/api/v1/diagnoses/start", json={"coach_id": coach, "participant_id": login["participant_id"], "template_id": "10000000-0000-0000-0000-000000000008",
                                                       "force_new": True}, headers=hdr).json()["session_id"]

    async def _read():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    queue, meta, prev, skipped, ch, text = list(ONBOARDING), {}, None, None, None, ""
    for _ in range(40):
        instr = meta.get("instruction_used")
        if queue:
            u = queue.pop(0)
        elif instr in ("COMPETENCY_ALIGN", "NO_CASE_REFRAME") and (prev or meta.get("target")):
            prev, ch = prev or meta.get("target"), meta.get("chapter") or ch
            u = "그런 적은 없었어요." if instr == "COMPETENCY_ALIGN" else "딱히 그런 일은 없었던 것 같아요."
        elif prev and instr in ("EPISODE_OPEN", "SWEEP_ANCHOR"):
            skipped = meta.get("target")
            u = first + "작년 봄에 매장이 어떤 곳이 되면 좋을지 그림으로 그려서 직원들에게 하나씩 설명했습니다."
        else:
            u = "네, 그렇습니다. 저는 매장 직원 여섯 명을 맡고 있습니다."
        body = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr).json()
        meta, text = body.get("_phase3a_metadata") or {}, body.get("coach_response_message") or ""
        if skipped:
            break
    return text, lates, renders, client.portal.call(_read), ch, prev, skipped


def test_p291_route_late_answer_reopens_the_closed_sub(client, seed_data, monkeypatch):
    text, lates, renders, store, ch, prev, skipped = _late_route(client, monkeypatch, "앞 질문")
    assert skipped and skipped != prev and len(lates) == 1 and lates[0]["mark"] is True and lates[0]["prev_sub"] == prev and lates[0]["now_sub"] == skipped
    assert lates[0]["prev_q"].endswith("?") and len(lates[0]["prev_qs"]) == 3 and len(set(lates[0]["prev_qs"])) == 3      # (P29-2) 세 단계에서 물은 문안이 모두 판별 입력에 든다
    ep = B.episodes(store, ch)[-1]
    assert ep["opener_sub"] == prev and ep["late_from"] == skipped and ep["status"] == "open", ep
    assert prev not in (store.get("no_case_subs") or {}).get(ch, []) and not any(e.get("said_none") for e in B.episodes(store, ch))
    # 건너뛴 질문은 이 사례가 끝난 뒤 다시 묻는다
    subs = [i["name"] for i in K.COMPETENCY_FRAMEWORK[ch]["indicators"].values()]
    assert skipped not in store["anchored_subs"][ch] and B.pick_opener(store, ch, subs) == skipped
    # 코치 턴 — 앞 질문으로 연 사례로 보고 부른다(받는 말은 정해 둔 문장)
    late_calls = [k for k in renders if k.get("late")]
    assert len(late_calls) == 1 and late_calls[0]["sub_name"] == prev and late_calls[0]["case"][0] == ("model", lates[0]["prev_q"])
    assert text.startswith("아, 앞에서 여쭌 일이 떠오르셨군요.")


def test_p292_route_marked_unclear_answer_goes_to_the_previous_question(client, seed_data, monkeypatch):
    _, lates, _, store, ch, prev, skipped = _late_route(client, monkeypatch, "애매")
    ep = B.episodes(store, ch)[-1]
    assert lates[0]["mark"] is True and ep["opener_sub"] == prev and ep["late_from"] == skipped


@pytest.mark.parametrize("answers,first,now_said", [("지금 질문", "", ""), ("애매", "", ""), ("지금 질문", "아 맞다, ", "작년 봄에")])
def test_p291_route_unclear_answer_stays_with_the_current_question(client, seed_data, monkeypatch, answers, first, now_said):
    """(P29-2 A-2) 떠올림 표지가 없는 답은 모델이 고른 대로, 표지가 있는 답은 지금 질문의 조건을 채운 말이 답에 있을 때만 지금 질문의 답이다."""
    _, lates, renders, store, ch, prev, skipped = _late_route(client, monkeypatch, answers, first, now_said)
    ep = B.episodes(store, ch)[-1]
    assert len(lates) == 1 and ep["opener_sub"] == skipped and "late_from" not in ep
    assert prev in store["no_case_subs"][ch] and not any(k.get("late") for k in renders)


def test_p291_late_turn_text(monkeypatch):
    _on(monkeypatch)
    case = [("model", "매장을 어떤 곳으로 만들지 나누신 적이 있습니까?"), ("user", "아 맞다, 작년 봄에 그림으로 그려서 직원들에게 설명했습니다.")]
    rep = json.dumps({"ask": "반응", "way": "나", "named": "", "receive": "", "question": "그때 직원들은 어떤 말을 했습니까?"}, ensure_ascii=False)
    for persona, reg in (("Lucas", "formal"), ("Ella", "polite")):
        llm, meta = _FakeLLM([rep if reg == "formal" else rep.replace("했습니까", "했어요")]), {}
        text, how = asyncio.run(V.render_s(llm, mode="mid", chapter="organization_management", sub_name="비전 제시 및 공유", persona_name=persona, case=case, coach_said=[],
                                           meta=meta, late=True))
        assert how == "llm" and text.startswith(S.LATE_RECV[reg]) and text.count("?") == 1 and S.LATE_BLOCK in llm.calls[0]["prompt"] and meta["late"] == 1


# ── B-7 · B-8 리포트 ────────────────────────────────────────────────────────────────────────────────────────
def test_p291_report_never_talks_about_missing_answers(monkeypatch):
    seen: list = []

    async def _gen(self, prompt, **kw):
        seen.append("".join(kw.get("prefix_blocks") or ()) + prompt)
        raise RuntimeError("여기까지")
    monkeypatch.setattr(L.GeminiService, "_generate_with_retry", _gen)
    monkeypatch.setattr(L.GeminiService, "provider", lambda self: "claude")
    from diag_project.services import analysis_cache as AC
    monkeypatch.setattr(AC, "get", lambda *a, **k: None)
    svc = L.GeminiService.__new__(L.GeminiService)

    def _prompts():
        seen.clear()
        asyncio.run(svc._analyze_single_competency(competency_key="organization_management", relevant_utterances="user: 벽에 붙였습니다.", full_transcript="user: 벽에 붙였습니다.",
                                                   asked_subs={"전략적 사고"}))
        deep = seen[0]
        asyncio.run(svc._generate_comprehensive_summary("홍길동", {"organization_management": {"score": 3.0, "unconfirmed_count": 1}}))
        return deep, seen[-1]
    _on(monkeypatch)
    deep, summ = _prompts()
    assert L._NO_ANSWER_TALK_S5 in deep and "어느 칸에도 언급하지 않는다" in summ and "'확인되지 않음'으로만 언급" not in summ
    monkeypatch.delenv("FM_SCALE5", raising=False)
    deep, summ = _prompts()
    assert "서술에 적지 않는 것" not in deep and "'확인되지 않음'으로만 언급" in summ


def test_p291_particles_follow_the_label():
    src = (ROOT / "diag_project/services/course_recommender.py").read_text(encoding="utf-8")
    assert "{get_josa(t_name, '으로/로')}" in src
    from diag_project.services.korean import get_josa, with_josa
    assert get_josa("기준 수립", "으로/로") == "으로" and get_josa("팀 정착", "으로/로") == "으로" and with_josa("갈등관리", "은/는", quote=True) == "'갈등관리'는"


# ── C 대화 손질 ────────────────────────────────────────────────────────────────────────────────────────────
EMP, NA = "거래처 앞에서 꽤 난처하셨겠습니다. 그때 무엇부터 하셨습니까?", "안내 직원을 한 명 더 세우셨네요. 그때 무엇부터 하셨습니까?"


def test_p291_empathy_only_for_real_trouble_and_within_the_limit(monkeypatch):
    _on(monkeypatch)
    for a in ("거래처가 납기를 못 지켜 행사가 취소됐습니다.", "손님이 크게 항의했습니다.", "본사에서 무리한 요구를 했습니다.", "시범 운영이 실패했습니다.", "직원 둘이 크게 다퉜습니다."):
        assert S.hard_answer(a), a
    for a in ("무엇을 먼저 할지 고민했습니다.", "어떻게 말을 꺼낼지 망설이다가 따로 불렀습니다.", "일정이 빠듯해서 순서를 정했습니다.", "인원이 부족해 두 조로 나눴습니다.", "그와 반대로 창구를 줄였습니다."):
        assert not S.hard_answer(a), a
    hard = "손님이 크게 항의했습니다."
    assert S.EMPATHY_MAX == 2 and S.EMPATHY_MAX_BY == {"people_management": 3}
    assert S.hard_hint(hard, [EMP, NA]) and not S.hard_hint(hard, [NA, EMP]) and not S.hard_hint(hard, [EMP, NA, EMP, NA])
    assert S.hard_hint(hard, [EMP, NA, EMP, NA], chapter="people_management") and not S.hard_hint(hard, [EMP, NA] * 3, chapter="people_management")
    # 한 사례에 한 번 — 사례를 연 턴의 공감(앞 이야기를 받은 것)은 세지 않는다
    assert not S.hard_hint(hard, [EMP, NA], case=[("model", "질문입니까?"), ("user", hard), ("model", EMP), ("user", "네"), ("model", NA), ("user", hard)])
    assert S.hard_hint(hard, [EMP, NA], case=[("model", EMP), ("user", "네"), ("model", NA), ("user", hard)])
    # 표시가 없는 턴에는 쓰는 자리가 아니라고 알린다
    u = S.build_user("mid", chapter="people_management", sub_name="권한위임", case=[("model", "질문입니까?"), ("user", "담당을 정했습니다.")], coach_said=[])
    assert S.PLAIN_BLOCK in u and S.HARD_BLOCK not in u
    for rows in (S._EX_FORMAL, S._EX_POLITE):      # 보기의 공감 — 서로 다른 꼴 둘, 까닭을 대는 절 뒤에 잇는 꼴은 없다
        emp = [r[2] for r in rows if r[1] == "가"]
        assert len(emp) == 2 and not any("으니" in x for x in emp) and len(V.split_sentences(emp[0])) != len(V.split_sentences(emp[1]))


def test_p291_crossing_link_only_where_allowed(monkeypatch):
    """(P29-4 3) 이음말은 써도 되는 자리(영역에 두 번까지 · 잇달아 쓰지 않음 · 질문 앞 절이 없음)에서만, 쓸지는 모델이 정한다."""
    _on(monkeypatch)
    nq = "최근에 일을 맡겨 보신 적이 있습니까?"
    link = "사람 이야기는 이쯤 듣고 자리를 옮겨 보겠습니다."

    def _b(q_lead=None, case=None, bridge=link, **kw):
        llm, meta = _FakeLLM([json.dumps({"closing": "그러셨군요.", "bridge": bridge}, ensure_ascii=False)]), {}
        out = asyncio.run(C1.render_bridge(llm, case=case or [("model", "질문입니까?"), ("user", "안내 직원을 한 명 세웠습니다.")], next_q=nq, persona_name="Lucas", coach_said=[],
                                           sub_names=["권한위임"], meta=meta, prior_leads=["x"], avoid_frames=[], q_lead=q_lead, chapter="people_management", **kw))
        return out[0], llm, meta
    t, llm, m = _b()
    assert t == f"그러셨군요. {link} {nq}" and m["link"] == 1 and S.LINK_BLOCK in llm.calls[0]["prompt"]
    t, llm, m = _b(bridge="")
    assert t == f"그러셨군요. {nq}" and m["link"] == 0 and m["link_ok"] == 1
    for kw in ({"n_link": S.LINK_MAX}, {"n_link": 1, "prev_link": True}, {"q_lead": C1.Q_LEADS[0]}):
        t, llm, m = _b(**kw)
        assert link not in t and m["link"] == 0 and m["link_ok"] == 0 and S.NO_LINK_BLOCK in llm.calls[0]["prompt"], kw
    none = [("model", "질문입니까?"), ("user", "그런 적은 없었습니다.")]
    assert _b(case=none)[0] == f"네, 알겠습니다. {nq}"
    for rows in (S._BR_EX_FORMAL, S._BR_EX_POLITE):
        assert not any(r[3] for r in rows)      # 보기에 이음말을 넣지 않는다 — 틀이 그대로 나왔다


def test_p291_second_ask_after_or_is_cut():
    q = "창구 순서는 지금도 그렇게 두고 계십니까, 아니면 바꾸신 것이 있는지 말씀해 주시겠습니까?"
    assert S.trim_second(q, True) == "창구 순서는 지금도 그렇게 두고 계십니까?"
    assert S.trim_second("직접 정하셨어요, 아니면 같이 정하셨어요?", False) == "직접 정하셨어요?"
    assert S.trim_second("표를 만드실 때 무엇을 먼저 보셨습니까?", True) == "표를 만드실 때 무엇을 먼저 보셨습니까?"
    assert "'아니면'으로 다른 물음이나 들려 달라는 청을 잇지 않는다" in S.Q_LINES


def test_p291_session_and_report_sentences_are_not_in_the_prompts():
    whole = S.RECV_LINES + S.Q_LINES + S.BRIDGE_SYSTEM + S.example_block("Lucas") + S.example_block("Ella") + S.bridge_system("Lucas") + S.bridge_system("Ella") + L._NO_ANSWER_TALK_S5 \
        + CM.late_block({"mark": True})
    for gone in ("없는데", "글쎄", "바로 꺼내지 못해", "콘텐츠 기획", "성취감", "부담이 크셨", "진행해 가고 있습니까", "조심스러우셨"):
        assert gone not in whole, gone
