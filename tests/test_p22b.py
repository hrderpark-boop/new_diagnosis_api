"""(2026-12-02 P22 B·C) 채점 기준 확정과 리포트 — 모두 스위치 FM_HALF_LEVEL=1 뒤.
B-1·B-2 범위 내 최선형(규칙 9 미적용, 4.0 = 구체적인 계획·습관·방식으로 세워 실천 중) · B-3 기준 문장 문서 · B-4 '근거 사례' 규칙 완화(같은 일을 다시 꺼낸 사례) ·
C-1 강점 과정(3.5 이상, 최대 셋) · C-2 종합 피드백의 맺음 문장. 스위치가 꺼져 있으면 지시문·출력·캐시 열쇠가 종전과 같다."""
import asyncio
import json

# 리더 발화 — 주기·기간·기록이 드러나는 문장과 그렇지 않은 문장(프롬프트 예시와 겹치지 않게 지은 것)
Q_HABIT = "그 뒤로 격주 목요일마다 제 판단을 되짚는 메모를 남기고 있고, 열일곱 달째 이어 오고 있습니다."
Q_ONCE = "그때 선배에게 제 말버릇을 물어보고 회의에서 말하는 차례를 바꿨습니다."
Q_SPLIT = "창구 업무를 세 사람의 숙련도에 맞춰 다시 나눴습니다."


def _on(monkeypatch):
    monkeypatch.setenv("FM_HALF_LEVEL", "1")


def _gate_llm(results, calls):
    async def llm(prompt, system=None, episodes=None):
        calls.append((prompt, system))
        return json.dumps({"results": results}, ensure_ascii=False)
    return llm


def _run_gate(monkeypatch, results, *, comp="self_management", sub="자기인식", claimed=4, texts=(Q_HABIT,), own=None):
    from diag_project.services import level_gate as LG, analysis_cache as AC
    monkeypatch.setenv("GATE_VOTES", "1")
    monkeypatch.setattr(AC, "get", lambda *a, **k: None)
    monkeypatch.setattr(AC, "set", lambda *a, **k: None)
    LG._GATE_CACHE.clear()
    calls: list = []
    eps = [{"id": "e1", "chapter": comp, "label": "사례", "leader_texts": list(texts), "text": " ".join(texts)}]
    info = {"evidence": [texts[0]], "claimed_level": claimed, "episodes": eps}
    if own is not None:
        info["own_episodes"] = own
    out = asyncio.run(LG.gate_verify_levels(comp, {sub: info}, _gate_llm(results, calls)))
    LG._GATE_CACHE.clear()
    return out[sub], calls


def test_p22_best_in_scope_list_and_level4_sentences():
    from diag_project.data import half_levels as H
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    names = [i["name"] for ck in F for i in F[ck]["indicators"].values()]
    selfm = [i["name"] for i in F["self_management"]["indicators"].values()]
    # 자기관리 셋은 모두 (나) — 사용자 결정. 목록은 26개 이름 안에 있고, 4.0 문장은 26개 전부
    assert set(selfm) <= H.BEST_IN_SCOPE_SUBS and H.BEST_IN_SCOPE_SUBS <= set(names)
    assert H.BEST_IN_SCOPE_SUBS == set(selfm) == {"자기인식", "회복탄력성", "중심성"}      # (P23-6) 자기관리 셋으로 한정
    assert sorted(H.LEVEL4_CRITERIA) == sorted(names) and all(v.strip() for v in H.LEVEL4_CRITERIA.values())
    # 확인 필요 — 셋 다 (가)에 둔 채 표시(P23: 전략적 사고도 (가)로 되돌림)
    assert set(H.NEEDS_REVIEW_SUBS) == {"전략적 사고", "비전 제시 및 공유"}      # (P24-4) 디지털 활용 능력은 2.5 문장까지 정해져 뺐다
    assert not any(H.is_best_in_scope(s) for s in ("전략적 사고", "변화관리(변화지향)", "업무분장", "디지털 활용 능력", "비전 제시 및 공유"))
    # (나)의 3.5 문장은 팀 밖으로 넓히는 것을 요구하지 않는다. (가)의 4.0 문장은 공식 제도·규정으로 정해져 퍼지는 것
    for sub in H.BEST_IN_SCOPE_SUBS:
        assert "다른 부서" not in H.HALF_LEVEL_CRITERIA[sub][3] and "넓혀" not in H.HALF_LEVEL_CRITERIA[sub][3], sub
        assert "여러 부서로 퍼짐" not in H.LEVEL4_CRITERIA[sub]
    assert "공식" in H.LEVEL4_CRITERIA["혁신적 사고"] and "공식" in H.LEVEL4_CRITERIA["업무 개선 관리(표준화)"]
    assert H.level4_criterion("없는 이름") == "" and not H.is_best_in_scope(None)


def test_p22_criteria_doc_matches_code():
    """사용자 검토용 문서는 코드에서 뽑은 그대로다(손으로 고치지 않는다)."""
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("make_half_level_doc", root / "tools" / "make_half_level_doc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    text = mod.build()
    assert (root / "docs" / "half_level_criteria_2026-12.md").read_text(encoding="utf-8") == text
    # (2026-12-07 P24c) 디지털 활용 능력은 (가) 확산형이지만 3.5 를 팀 안에서 본다 — 유형 칸이 따로 적힌다(22 + 1)
    assert text.count("| (나) 범위 내 최선 |") == 3 and text.count("| (가) 확산 |") == 22 and text.count("| (가) 확산 · 3.5 는 팀 안 |") == 1
    assert text.count("**확인 필요**") >= 2      # (P23-6) · (P24-4) 디지털 활용 능력이 빠져 둘
    assert "임시 채택 — 사용자 검토 전" in text


def test_p22_gate_prompt_for_best_in_scope_behind_switch(monkeypatch):
    from diag_project.services import level_gate as LG
    from diag_project.data.half_levels import LEVEL4_CRITERIA
    items = [{"sub_name": "자기인식", "evidence": ["e"], "claimed_level": 4, "ref": {1: "a", 2: "b", 3: "c", 4: "d"}},
             {"sub_name": "문제해결", "evidence": ["e"], "claimed_level": 3, "ref": {1: "a", 2: "b", 3: "c", 4: "d"}}]
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off_sys, off_body, off_key = LG.gate_system(), LG._build_gate_body(items), LG._cache_key("p", "s", ["e"], 3, "claude")
    assert off_sys is LG.GATE_SYSTEM and "범위 내 최선형" not in off_sys and "범위 내 최선형" not in off_body
    assert LG.HALF_PROMPT_VERSION not in off_key and LG.GATE_PROMPT_VERSION == "2026-11-06.v4-scope"
    _on(monkeypatch)
    on_sys, on_body = LG.gate_system(), LG._build_gate_body(items)
    # 규칙 1~10 은 그대로이고 규칙 11 이 붙는다
    assert on_sys.startswith(off_sys[:off_sys.index("9. (Lv.4 범위)")]) and "10. (윗 단계 일부 확인)" in on_sys
    assert "11. (범위 내 최선형)" in on_sys and "기간·주기·기록 같은 구체가 리더 발화에 있어야 한다" in on_sys
    assert "팀 밖 확산이나 조직의 공식 제도는 요구하지 않는다" in on_sys
    # 본문 — (나) 항목에만 표시와 4.0 문장이 실린다
    first, second = on_body.split("\n\n[2] ")[0], on_body.split("\n\n[2] ")[1]
    assert "[범위 내 최선형]" in first and LEVEL4_CRITERIA["자기인식"] in first
    assert "[범위 내 최선형]" not in second and LEVEL4_CRITERIA["문제해결"] not in on_body
    assert LG.HALF_PROMPT_VERSION == "2026-12-09.half-v7" and LG.HALF_PROMPT_VERSION in LG._cache_key("p", "s", ["e"], 3, "claude")


def test_p22_half_mark_skips_scope_for_best_in_scope():
    from diag_project.services import level_gate as LG
    raw = {"upper_partial": True, "upper_quote": Q_ONCE}
    # (가) — Lv.3 + 표시는 인용에 팀 밖 대상이 있어야 한다. (나) — 요구하지 않는다
    assert LG.half_mark(raw, 3, False, [Q_ONCE])["upper_rejected"] == "scope"
    assert LG.half_mark(raw, 3, False, [Q_ONCE], best_in_scope=True) == {"upper_partial": True, "upper_quote": Q_ONCE}
    # 원문 대조·근거 사례·수준 바뀜은 (나)에서도 그대로
    assert LG.half_mark({"upper_partial": True, "upper_quote": "지어낸 문장입니다."}, 3, False, [Q_ONCE], best_in_scope=True)["upper_rejected"] == "verbatim"
    assert LG.half_mark(raw, 3, False, [Q_ONCE, Q_HABIT], [Q_HABIT], best_in_scope=True)["upper_rejected"] == "case"
    assert LG.half_mark(raw, 3, True, [Q_ONCE], best_in_scope=True)["upper_rejected"] == "level"
    # 구체 확인 — 기간·주기·기록 낱말이 리더 발화에 없으면 Lv.4 → Lv.3
    assert LG.concrete_fix(4, [Q_ONCE]) == (3, True, "Lv.4 구체 미충족(기간·주기·기록 없음) → Lv.3")
    assert LG.concrete_fix(4, [Q_ONCE, Q_HABIT])[:2] == (4, False) and LG.concrete_fix(3, [Q_ONCE])[:2] == (3, False)


def test_p22_gate_level4_for_best_in_scope(monkeypatch):
    res4 = [{"idx": 1, "supported_level": 4, "category": "구체행동", "reason": "되짚는 메모를 격주로 남기고 열일곱 달째 이어 옴", "upper_partial": False,
             "upper_quote": ""}]
    # 꺼짐 — 종전대로 Lv.4 는 사유에 팀 밖 대상이 있어야 한다(팀 안·개인의 일은 Lv.3)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    v, calls = _run_gate(monkeypatch, res4)
    assert v["verified_level"] == 3 and v.get("scope_fix") and "범위 내 최선형" not in calls[0][0] and "11. (범위 내 최선형)" not in calls[0][1]
    # 켜짐 — (나)는 팀 밖 대상 없이도 Lv.4. 리더 발화에 기간·주기·기록이 있어야 한다
    _on(monkeypatch)
    v, calls = _run_gate(monkeypatch, res4)
    assert v["verified_level"] == 4 and not v.get("scope_fix") and "[범위 내 최선형]" in calls[0][0] and "11. (범위 내 최선형)" in calls[0][1]
    v, _ = _run_gate(monkeypatch, res4, texts=(Q_ONCE,))
    assert v["verified_level"] == 3 and v.get("scope_fix")           # 구체가 없으면 Lv.3
    # (나)의 Lv.3 + 표시 — 인용에 팀 밖 대상이 없어도 남는다
    res3 = [{"idx": 1, "supported_level": 3, "category": "구체행동", "reason": "영향을 돌아보고 차례를 바꿈, 정기 기록은 한 가지만", "upper_partial": True,
             "upper_quote": Q_HABIT}]
    v, _ = _run_gate(monkeypatch, res3, texts=(Q_ONCE, Q_HABIT))
    assert v["verified_level"] == 3 and v["upper_partial"] is True and v["upper_quote"] == Q_HABIT
    # (가)는 그대로 — 사유에 팀 밖 대상이 없는 Lv.4 는 Lv.3, 팀 밖 대상이 없는 인용의 Lv.3 + 표시는 버린다
    v, calls = _run_gate(monkeypatch, [{**res4[0], "reason": "팀 안에서 나눈 방식이 자리 잡음"}], comp="work_management", sub="자원 및 시간관리", texts=(Q_SPLIT, Q_HABIT))
    assert v["verified_level"] == 3 and v.get("scope_fix") and "[범위 내 최선형]" not in calls[0][0]
    v, _ = _run_gate(monkeypatch, [{**res3[0], "upper_quote": Q_SPLIT}], comp="work_management", sub="자원 및 시간관리", claimed=3, texts=(Q_SPLIT,))
    assert v["verified_level"] == 3 and v["upper_partial"] is False and v["upper_rejected"] == "scope"


# ── B-4 '근거 사례' 규칙 완화 ─────────────────────────────────────────────────────────────────────
def _index(repeat=True):
    """사례 셋 — 깊은 사례 1(업무계획으로 엶, 업무분장에도 매핑) · 깊은 사례 2(다른 일, 업무분장에도 매핑) · 훑는 사례(업무분장으로 엶, 사례 1 을 다시 꺼냄)."""
    from diag_project.services.episode_context import build_episode_index
    ch = "work_management"
    msgs = [{"role": "user", "content": "일이 몰린 달에 열 건을 난이도로 나누고 달마다 배분표를 넷이 같이 봅니다.", "event_id": "e1", "turn_index": 9, "chapter": ch},
            {"role": "user", "content": "개설 순서를 한 장 점검표로 묶어 다른 부서 담당과도 같이 씁니다.", "event_id": "e2", "turn_index": 14, "chapter": ch},
            {"role": "user", "content": "아까 그 몰린 달 일에서요, 운영 일부를 강사 두 분께 넘겼습니다.", "event_id": "e3", "turn_index": 20, "chapter": ch}]
    events = [{"id": "e1", "chapter": ch, "summary": "사례 1: 몰린 달", "mapped_subcompetency": "업무계획 및 조직력, 업무분장"},
              {"id": "e2", "chapter": ch, "summary": "사례 2: 점검표", "mapped_subcompetency": "업무 개선 관리(표준화), 업무분장"},
              {"id": "e3", "chapter": ch, "summary": "보완: 아까 그 일", "mapped_subcompetency": "업무분장"}]
    store = {"episodes": {ch: [
        {"idx": 1, "kind": "episode", "opener_sub": "업무계획 및 조직력", "status": "done", "first_turn_index": 9},
        {"idx": 2, "kind": "episode", "opener_sub": "업무 개선 관리(표준화)", "status": "turns", "first_turn_index": 14},
        {"idx": 1, "kind": "sweep", "opener_sub": "업무분장", "status": "sweep_done", "first_turn_index": 20, **({"repeat_of": 1} if repeat else {})}]}}
    return build_episode_index(msgs, events, store), ch


def test_p22_same_incident_links_repeated_case():
    from diag_project.llm_service import _own_episodes
    from diag_project.services import level_gate as LG
    eps, ch = _index()
    assert [(e["id"], e["tag"], e["repeat_of"]) for e in eps] == [("e1", "1", None), ("e2", "2", None), ("e3", "sweep1", "1")]
    # 업무분장의 근거 사례 = 그 하위역량으로 연 사례 + 그 사례가 다시 꺼낸 원래 사례(같은 일, 업무분장에 매핑됨). 다른 일의 사례(e2)는 매핑돼 있어도 넣지 않는다
    own = _own_episodes(eps, ch, "업무분장")
    assert [e["id"] for e in own] == ["e3", "e1"]
    # 거꾸로 — 원래 사례를 연 하위역량에서도, 그 일을 다시 꺼낸 사례의 발화를 쓸 수 있다(그 사례가 이 하위역량에 매핑돼 있을 때만)
    assert [e["id"] for e in _own_episodes(eps, ch, "업무계획 및 조직력")] == ["e1"]        # e3 는 업무계획에 매핑되지 않았다
    assert [e["id"] for e in _own_episodes(eps, ch, "업무 개선 관리(표준화)")] == ["e2"]
    # 표시 인용 — 같은 일을 먼저 말한 사례의 발화는 인정, 전혀 다른 일의 발화는 지금처럼 버린다(case)
    src = [t for e in eps for t in e["leader_texts"]]
    q_same, q_other = eps[0]["leader_texts"][0], eps[1]["leader_texts"][0]
    assert LG.half_mark({"upper_partial": True, "upper_quote": q_same}, 2, False, src, LG._episode_texts(own))["upper_partial"] is True
    assert LG.half_mark({"upper_partial": True, "upper_quote": q_other}, 2, False, src, LG._episode_texts(own))["upper_rejected"] == "case"
    # 다시 꺼냈다는 기록이 없으면 종전과 같다 — 그 하위역량으로 연 사례만
    eps2, _ = _index(repeat=False)
    assert [e["id"] for e in _own_episodes(eps2, ch, "업무분장")] == ["e3"]
    assert LG.half_mark({"upper_partial": True, "upper_quote": q_same}, 2, False, src, LG._episode_texts(_own_episodes(eps2, ch, "업무분장")))["upper_rejected"] == "case"


def test_p22_same_incident_needs_repeat_record_not_just_mapping():
    """P20 1회차의 경우 — 문제해결의 표시 인용이 성과지표 사례의 발화였다. 그 사례는 문제해결에도 매핑돼 있었지만 다른 일이므로 계속 버린다."""
    from diag_project.services.episode_context import build_episode_index, same_incident_episodes
    from diag_project.llm_service import _own_episodes
    ch = "performance_management"
    msgs = [{"role": "user", "content": "지표를 본부 두 곳에도 넣자고 인사 쪽에 제안했습니다.", "event_id": "k1", "turn_index": 12, "chapter": ch},
            {"role": "user", "content": "사고 원인을 따져 전날 점검 절차를 만들었습니다.", "event_id": "p1", "turn_index": 22, "chapter": ch}]
    events = [{"id": "k1", "chapter": ch, "summary": "사례 2: 지표", "mapped_subcompetency": "성과지표 관리(KPI), 문제해결"},
              {"id": "p1", "chapter": ch, "summary": "보완: 사고", "mapped_subcompetency": "문제해결"}]
    store = {"episodes": {ch: [{"idx": 2, "kind": "episode", "opener_sub": "성과지표 관리(KPI)", "status": "done", "first_turn_index": 12},
                               {"idx": 2, "kind": "sweep", "opener_sub": "문제해결", "status": "sweep_done", "first_turn_index": 22}]}}
    eps = build_episode_index(msgs, events, store)
    own = _own_episodes(eps, ch, "문제해결")
    assert [e["id"] for e in own] == ["p1"] and same_incident_episodes(eps, own, "문제해결") == []
    # 원장이 없는 옛 세션 — 이름표·다시 꺼냄 기록이 없고, 근거 사례 정보도 없다(None → 종전 방식)
    old = build_episode_index(msgs, events, None)
    assert all(e["tag"] is None and e["repeat_of"] is None for e in old) and _own_episodes(old, ch, "문제해결") is None


# ── C-1 강점 과정 ────────────────────────────────────────────────────────────────────────────────
def _details(scores: dict) -> dict:
    """{영역: {하위역량: 점수}} → 추천 교육 입력."""
    from diag_project.services.scoring import level_from_score
    return {ck: {"sub_ledger": {s: {"measured": True, "score": sc, "level": level_from_score(sc), "evidence": [f"{s} 근거"], "stability": "stable"}
                                for s, sc in subs.items()}} for ck, subs in scores.items()}


def test_p22_strength_courses_top_three_from_3_5(monkeypatch):
    from diag_project.services import course_recommender as CR
    scores = {"organization_management": {"혁신적 사고": 4.0, "전략적 사고": 3.5, "비전 제시 및 공유": 3.0},
              "work_management": {"업무 개선 관리(표준화)": 4.0, "업무계획 및 조직력": 3.5, "자원 및 시간관리": 3.0},
              "self_management": {"자기인식": 4.0, "회복탄력성": 3.0},
              "people_management": {"동기부여": 2.0, "권한위임": 2.5, "인재육성": 3.5}}
    _on(monkeypatch)
    rec = asyncio.run(CR.build_course_recommendation(_details(scores)))
    st = rec["strengths"]
    # 점수 높은 순으로 최대 셋 — 4.0 셋이 먼저. 모두 강점 트랙(D), 첫째는 종전 키 strength 와 같다
    assert len(st) == 3 and {c["sub_competency"] for c in st} == {"혁신적 사고", "업무 개선 관리(표준화)", "자기인식"}
    assert all(c["track"] == "D" and c["is_strength"] and c["score"] == 4.0 for c in st) and rec["strength"] == st[0]
    growth = {c["sub_competency"]: c for c in rec["growth"]}
    assert not set(growth) & {c["sub_competency"] for c in st}
    # 성장 과제의 수는 종전 셈법 그대로(강점이 있으면 셋). 강점으로 뽑히지 않은 3.5 는 Lv.3 으로 다룬다
    assert len(growth) == 3 and all(c["level"] < 4 for c in growth.values())
    # 4.0 이 하나뿐이면 3.5 가 뒤를 잇는다(점수 순)
    scores2 = {"organization_management": {"혁신적 사고": 3.5, "전략적 사고": 3.0, "비전 제시 및 공유": 3.0},
               "self_management": {"자기인식": 4.0, "회복탄력성": 3.0}, "people_management": {"동기부여": 2.0, "인재육성": 3.5}}
    rec = asyncio.run(CR.build_course_recommendation(_details(scores2)))
    assert [(c["sub_competency"], c["score"], c["level"]) for c in rec["strengths"]] == [("자기인식", 4.0, 4), ("혁신적 사고", 3.5, 3), ("인재육성", 3.5, 3)]
    # 3.5 이상이 없으면 강점 과정은 비운다(빈 목록, 종전 키 strength 없음)
    scores3 = {"people_management": {"동기부여": 2.0, "권한위임": 2.5, "인재육성": 3.0}, "self_management": {"자기인식": 3.0}}
    rec = asyncio.run(CR.build_course_recommendation(_details(scores3)))
    assert rec["strengths"] == [] and "strength" not in rec and len(rec["growth"]) == 3      # 성장 과제는 영역당 둘까지라 셋
    # 스위치가 꺼져 있으면 종전대로 — Lv.4 가운데 하나, strengths 키 없음
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off = {ck: {s: float(int(sc)) for s, sc in subs.items()} for ck, subs in scores.items()}
    rec = asyncio.run(CR.build_course_recommendation(_details(off)))
    assert "strengths" not in rec and rec["strength"]["level"] == 4 and len(rec["growth"]) == 3


# ── C-2 종합 피드백의 맺음 문장 ─────────────────────────────────────────────────────────────────────
def _summary_prompt(monkeypatch, results):
    from diag_project import llm_service as LS
    from diag_project.services import analysis_cache as AC
    seen: list = []

    async def fake(self, prompt, **kw):
        seen.append(prompt)
        return json.dumps({"feedback_summary": "요약", "archetype": {"name": "이름", "description": "설명"}, "blind_spot": "주의", "idp": ["a", "b", "c"],
                           "top_keywords": [{"keyword": f"k{i}", "meaning": "m"} for i in range(5)]}, ensure_ascii=False)
    monkeypatch.setattr(LS.GeminiService, "_generate_with_retry", fake)
    monkeypatch.setattr(AC, "get", lambda *a, **k: None)
    monkeypatch.setattr(AC, "set", lambda *a, **k: None)
    asyncio.run(LS.GeminiService()._generate_comprehensive_summary("홍길동", results))
    return seen[0]


def test_p22_summary_closes_with_lowest_area_task_behind_switch(monkeypatch):
    from diag_project import llm_service as LS
    results = {
        "organization_management": {"score": 3.8, "strength_point": "s1", "growth_point": "g1", "gap_analysis": "x",
                                    "sub_ledger": {"혁신적 사고": {"measured": True, "score": 4.0}}},
        "people_management": {"score": 3.3, "strength_point": "s2", "growth_point": "들은 것을 업무 조정으로 잇기", "gap_analysis": "y",
                              "sub_ledger": {"동기부여": {"measured": True, "score": 2.0}, "권한위임": {"measured": True, "score": 2.5},
                                             "인재육성": {"measured": True, "score": 1.0, "unconfirmed": True}}},
    }
    # (P23-9) 전체에서 가장 낮은 하위역량 — 사례 미확인 1.0 은 빼고 본다. 영역의 개선 과제 문장은 주지 않는다(자세한 것은 tests/test_p23b.py)
    block = LS._lowest_focus_block(results)
    assert "사람관리 > 동기부여 2.0점" in block and "들은 것을 업무 조정으로 잇기" not in block and "인재육성" not in block
    assert LS._lowest_focus_block({}) == "" and LS._lowest_focus_block({"a": {"unmeasured": True, "score": None}}) == ""
    # 꺼짐 — 지시문은 종전 그대로
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off = _summary_prompt(monkeypatch, results)
    assert "3) 현재 리더십 패턴이 조직 성장 단계에 따라 어떤 강점이자 리스크가 될 수 있는가" in off and "[가장 낮은 하위역량" not in off
    assert "맺음 문장" not in off
    # 켜짐 — 가장 낮은 영역·하위역량의 구체적인 과제로 맺게 하고, 조직 규모를 가정한 틀 문장으로 맺지 않게 한다
    _on(monkeypatch)
    on = _summary_prompt(monkeypatch, results)
    assert "[가장 낮은 하위역량 — 종합 피드백의 맺음 문장에 쓸 재료]" in on and "동기부여 2.0점" in on
    assert "3) 맺음 문장: 위 [가장 낮은 하위역량]에서 나온 구체적인 과제 하나로 맺는다" in on
    assert "조직 규모가 커질 때를 가정한 문장이나 어느 리더에게나 옮겨 붙일 수 있는 문장으로 맺지 않는다" in on
    assert "조직 성장 단계에 따라 어떤 강점이자 리스크" not in on
    # 블라인드 스폿 지시는 건드리지 않았다
    i_off, i_on = off.index('"blind_spot"'), on.index('"blind_spot"')
    assert off[i_off:off.index('"idp"')] == on[i_on:on.index('"idp"')]
