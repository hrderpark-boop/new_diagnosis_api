"""(2026-12-16 P29-2) 늦게 떠올린 답 — 떠올림 표지가 있으면 앞 질문이 기본 · 앞 질문의 하위역량이 그 사례의 주인으로 분석에 넘어감 · 시뮬 리더의 늦은 떠올림."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from diag_project import llm_service as L
from diag_project.services import case_match as CM

ROOT = Path(__file__).resolve().parents[1]
CH, OWNER, NOW = "organization_management", "비전 제시 및 공유", "전략적 사고"
FIRST = "아 맞다. 작년 봄에 매장이 어떤 곳이 되면 좋을지 직원들과 이야기한 적이 있습니다. 벽에 그림을 붙이고 한 사람씩 맡을 자리를 정했습니다."


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


# ── A-2 판별 ───────────────────────────────────────────────────────────────────────────────────────────────
def test_p292_mark_takes_any_earlier_word_but_not_a_told_story():
    for x in ("아까 하나 있었는데요, 작년에 창구를 옮겼습니다.", "아 맞다. 있었습니다.", "그러고 보니 하나 있네요.", "생각났습니다, 재작년이요."):
        assert CM.late_mark(x), x
    for x in ("아까 말씀드린 그 일입니다.", "아까 제가 말한 것처럼 했습니다.", "아까 이야기한 창구 건입니다."):
        assert not CM.late_mark(x), x


def _late(mark=True, answer=FIRST):
    return {"prev_q": "첫째 물음입니까?", "prev_qs": ["첫째 물음입니까?", "둘째 물음입니까?", "셋째 물음입니까?"], "prev_sub": OWNER, "prev_def": "가",
            "now_q": "지금 물음입니까?", "now_sub": NOW, "now_def": "나", "mark": mark, "answer": answer}


def test_p292_judge_input_has_all_three_questions_and_the_default():
    m, u = CM.late_block(_late()), CM.late_block(_late(mark=False))
    for q in ("첫째 물음입니까?", "둘째 물음입니까?", "셋째 물음입니까?", "지금 물음입니까?"):
        assert m.count(q) == 1 and u.count(q) == 1
    assert "'앞 질문'이 기본이다" in m and "now_said" in m and "기본이다" not in u and "now_said" not in u
    assert "첫째 물음입니까?" in CM.late_block({**_late(), "prev_qs": None})      # 문안 목록이 없으면 첫 문안만
    from diag_project.llm_schemas import slot_judge_schema
    assert "now_said" in slot_judge_schema(with_late=True, late_marked=True)["properties"]
    assert "now_said" not in slot_judge_schema(with_late=True)["properties"] and "now_said" not in slot_judge_schema()["properties"]


@pytest.mark.parametrize("mark,judged,want", [
    (True, {"answers": "앞 질문", "incident": True}, True),
    (True, {"answers": "애매", "incident": True}, True),                                             # 표지가 있으면 앞 질문이 기본
    (True, {"answers": "지금 질문", "incident": True, "now_said": ""}, True),                         # 조건을 채운 말을 대지 못함
    (True, {"answers": "지금 질문", "incident": True, "now_said": "내후년을 보고"}, True),              # 답에 없는 말(질문을 옮김)
    (True, {"answers": "지금 질문", "incident": True, "now_said": FIRST[:60]}, True),                  # 문장을 통째로 옮김
    (True, {"answers": "지금 질문", "incident": True, "now_said": "작년 봄에"}, False),                 # 조건을 채운 말이 답에 있음
    (True, {"answers": "앞 질문", "incident": False}, False),                                        # 들려준 일이 없음
    (True, {"answers": "애매", "incident": True, "no_case": True}, False),
    (True, {"answers": "앞 질문", "incident": None, "error": True}, False),
    (False, {"answers": "애매", "incident": True}, False),                                           # 표지가 없으면 모델이 고른 대로
    (False, {"answers": "지금 질문", "incident": True}, False),
    (False, {"answers": "앞 질문", "incident": True}, True),
])
def test_p292_marked_answer_defaults_to_the_previous_question(mark, judged, want):
    assert CM.late_is_prev(_late(mark), judged) is want


# ── A-3 주인 하위역량 ─────────────────────────────────────────────────────────────────────────────────────────
def _session(late: bool):
    ep = {"idx": 2, "kind": "episode", "opener_sub": OWNER, "status": "done", "first_turn_index": 5, "labels": [{"sub": NOW, "strength": "strong", "quote": "그림"}]}
    if late:
        ep["late_from"] = NOW
    store = {"episodes": {CH: [{"idx": 1, "kind": "episode", "opener_sub": OWNER, "status": "no_case", "first_turn_index": 2, "none_released": 1}, ep]}}
    msgs = [NS(role="model", content="지금 물음입니까?", chapter=CH, event_id=None, turn_index=4),
            NS(role="user", content=FIRST, chapter=CH, event_id="e1", turn_index=5)]
    evs = [NS(id="e1", chapter=CH, summary="사례 2: 매장", mapped_subcompetency=NOW, core_action=None, result=None, situation=None, action=None)]
    return msgs, evs, store


def test_p292_analysis_input_names_the_owner_only_for_late_cases():
    from diag_project.routes.reports import _build_chapter_transcripts
    from diag_project.services.episode_context import build_episode_index
    msgs, evs, store = _session(late=True)
    idx = build_episode_index(msgs, evs, store)
    assert idx[0]["late"] is True and idx[0]["opener_sub"] == OWNER
    body = _build_chapter_transcripts(msgs, evs, idx)[CH]
    assert "[앞 질문을 늦게 떠올려 들려준 사례" in body and f"하위역량={OWNER} | 리더의 첫 답=아 맞다." in body
    msgs, evs, store = _session(late=False)
    idx = build_episode_index(msgs, evs, store)
    assert "late" not in idx[0] and _build_chapter_transcripts(msgs, evs, idx) == _build_chapter_transcripts(msgs, evs)


def test_p292_event_row_carries_the_owner(monkeypatch):
    from diag_project.routes import diagnoses as D
    seen = []

    async def _new(**kw):
        return NS(id="e1")

    async def _star(**kw):
        return None

    async def _done(**kw):
        seen.append(kw["metadata"])
    for n, f in (("create_event", _new), ("update_event_star", _star), ("complete_event", _done)):
        monkeypatch.setattr(D, n, f)
    ep = {"idx": 2, "kind": "episode", "opener_sub": OWNER, "status": "done", "slots": {}, "labels": [{"sub": NOW, "strength": "strong"}, {"sub": OWNER, "strength": "weak"}]}
    db = NS(add=lambda *_: None)
    asyncio.run(D._write_episode_event(db, "s", CH, {**ep, "late_from": NOW}))
    asyncio.run(D._write_episode_event(db, "s", CH, ep))
    assert seen[0]["mapped_subcompetency"] == f"{OWNER}, {NOW}" and OWNER not in seen[0]["tags"]
    assert seen[1]["mapped_subcompetency"] == NOW and seen[1]["tags"] == [OWNER]      # 늦은 답이 아니면 종전 그대로


def _gate(monkeypatch, late: bool, owner_ev=None, eval_subs=None):
    """판정기가 주인 하위역량에 근거를 고르지 않은 결과 → 게이트에 올라간 후보들."""
    from diag_project.services import level_gate as G
    from diag_project.services.episode_context import build_episode_index
    _on(monkeypatch)
    seen = {}

    async def _verify(ckey, cands, llm, provider=None):
        seen.update(cands)
        return {s: {"verified_level": 2, "dropped": False, "pending": False, "category": "구체행동"} for s in cands}
    monkeypatch.setattr(G, "gate_verify_levels", _verify)
    svc = L.GeminiService.__new__(L.GeminiService)
    svc._episode_index, svc._analysis_user_turns = build_episode_index(*_session(late)), [(CH, FIRST)]
    monkeypatch.setattr(L.GeminiService, "provider", lambda self: "claude")
    res = {"_parsed": {OWNER: {"evidence": owner_ev or [], "level": None}, NOW: {"evidence": ["벽에 그림을 붙이고 한 사람씩 맡을 자리를 정했습니다."], "level": 3}},
           "_asked_list": [OWNER, NOW], "_sub_indicators": [OWNER, NOW], "_chapter_text": "", "_eval_subs": eval_subs}
    asyncio.run(svc._run_level_gate({CH: res}))
    return seen, res


def test_p292_owner_sub_reaches_the_gate_even_if_the_judge_left_it_empty(monkeypatch):
    seen, res = _gate(monkeypatch, late=True)
    assert seen[OWNER]["claimed_level"] == 3 and [e["id"] for e in seen[OWNER]["own_episodes"]] == ["e1"] and [e["id"] for e in seen[OWNER]["episodes"]] == ["e1"]
    assert all(q in FIRST for q in seen[OWNER]["evidence"]) and "아 맞다." not in seen[OWNER]["evidence"] and len(seen[OWNER]["evidence"]) == 2
    assert res["sub_ledger"][OWNER]["measured"] and res["sub_ledger"][OWNER]["score"] == 2.0
    # 판정기가 스스로 고른 근거가 있으면 그대로 쓴다
    seen, _ = _gate(monkeypatch, late=True, owner_ev=["벽에 그림을 붙이고 한 사람씩 맡을 자리를 정했습니다."])
    assert seen[OWNER]["evidence"] == ["벽에 그림을 붙이고 한 사람씩 맡을 자리를 정했습니다."]
    # 갈린 칸만 다시 보는 실행에서 그 칸이 아니면 채우지 않는다
    assert OWNER not in _gate(monkeypatch, late=True, eval_subs=[NOW])[0]
    # (2026-12-22 P31-2 B-2) 5점 척도 — 늦은 답으로 연 사례가 아니어도, 매핑이 약해도, 그 하위역량으로 연 자기 사례면 근거 후보로 올린다(종전에는 채우지 않았다)
    seen, res = _gate(monkeypatch, late=False)
    assert all(q in FIRST for q in seen[OWNER]["evidence"]) and res["sub_ledger"][OWNER]["measured"]


# ── D 시뮬 리더 ─────────────────────────────────────────────────────────────────────────────────────────────
def test_p292_sim_leader_recalls_the_first_question_late():
    from tools.sim_leader import Leader, _load_profile
    p = _load_profile(str(ROOT / "tools/sim_profiles/detail_team_lead_s5_p29.json"))
    v1 = next(e for e in p["episodes"] if OWNER in e["subs"])
    ld = Leader(p, stub=True, provider="claude")

    async def _run():
        out = [await ld.answer("물음입니까?", chapter=CH, instr="COMPETENCY_ALIGN", target_sub=OWNER, bei_state=None)]
        out += [await ld.answer("물음입니까?", chapter=CH, instr="NO_CASE_REFRAME", target_sub=None, bei_state=None) for _ in range(2)]
        out.append(await ld.answer("물음입니까?", chapter=CH, instr="EPISODE_OPEN", target_sub=NOW, bei_state=None))
        out.append(await ld.answer("물음입니까?", chapter=CH, instr="EPISODE_OPEN", target_sub=NOW, bei_state=None))
        return out
    a = asyncio.run(_run())
    assert all(v1["opening"] not in x for x in a[:3]) and a[3] == f"아 맞다. {v1['opening']}" and not a[4].startswith("아 맞다")
    base = json.loads((ROOT / "tools/sim_profiles/detail_team_lead_s5_p28.json").read_text(encoding="utf-8"))
    assert "late_recall" not in base


# ── P29-3 회피뿐인 짧은 말 ───────────────────────────────────────────────────────────────────────────────────
def test_p293_empty_habit_answer_is_not_evidence_even_with_past_verbs():
    from diag_project.services import avoidance_detector as AD, level_gate as LG
    told = "지난달에 두 사람을 불러 순서를 다시 정했습니다."
    for x in ("뭐, 평소대로였죠.", "보통 하던 대로요.", "그냥 평소대로 했던 것 같아요.", "대체로 비슷했어요.", "늘 하던 대로 진행했습니다."):
        assert AD.is_empty_habit(x) and AD.is_generalized_in_case(x, told), x
        assert LG.split_generalized([x], [{"id": "e1", "chapter": "c", "text": told + " " + x, "leader_texts": [told, x]}]) == ([], [x]), x
    # 한 일이 들어 있으면 지난 일을 말한 문장으로 남는다
    for x in ("평소대로 하지 않고 두 사람을 먼저 불러 순서를 정했습니다.", "평소 하던 대로 자료를 나눠 주고 한 사람씩 의견을 물었습니다.", "대체로 비슷했지만 발표 순서를 제가 바꿨습니다."):
        assert not AD.is_empty_habit(x) and not AD.is_generalized_in_case(x), x
