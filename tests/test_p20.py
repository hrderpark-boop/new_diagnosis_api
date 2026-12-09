"""(2026-12-02 P20-1) 중간 점수(1.5 / 2.5 / 3.5) — 스위치 FM_HALF_LEVEL=1 뒤.
방법: 판정기는 정수만 주장하고, 게이트가 '윗 단계 일부 확인' 표시(upper_partial)와 근거 인용(upper_quote)을 낸다. 점수는 정수 수준 + 0.5,
저장되는 level 은 정수 그대로. 스위치가 꺼져 있으면 지시문·출력·원장·캐시 열쇠가 종전과 같다."""
import asyncio
import json

SRC = ["작년 가을에 옆 본부 기획 담당과 주간 점검표를 같이 쓰기로 했고, 그 뒤로 매주 취합은 제가 합니다.",
       "점검표는 우리 팀 회의에서 먼저 석 달 썼습니다."]
Q_OUT = "작년 가을에 옆 본부 기획 담당과 주간 점검표를 같이 쓰기로 했고, 그 뒤로 매주 취합은 제가 합니다."
Q_IN = "점검표는 우리 팀 회의에서 먼저 석 달 썼습니다."


def _on(monkeypatch):
    monkeypatch.setenv("FM_HALF_LEVEL", "1")


def test_p20_score_to_level_and_label(monkeypatch):
    from diag_project.services import scoring as S
    from diag_project.services import course_recommender as CR, curriculum as CU
    # n.5 는 내림 — round() 는 3.5 → 4, 2.5 → 2, 1.5 → 2 였다. 그 밖의 값은 종전과 같다
    assert [S.level_from_score(x) for x in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0)] == [1, 1, 2, 2, 3, 3, 4]
    assert [S.level_from_score(x) for x in (3.4, 3.6, 0.2, 4.7)] == [3, 4, 1, 4] and S.level_from_score(None) is None
    assert CR._sub_level(3.5) == 3 and CR._sub_level(2.5) == 2 and CR._sub_level(4.0) == 4 and CR._sub_level(None) is None
    assert CU._level(3.5) == 3 and CU._level(1.5) == 1 and CU._level(3.6) == 4 and CU._level("x") is None
    # 이름표 — n.5 는 "Lv.n+", Lv.4 에는 붙이지 않는다. 정수는 종전 그대로
    assert S.level_label(3) == "Lv.3 관리·설계" and S.level_label(3, half=True) == "Lv.3+ 관리·설계"
    assert S.level_label(1, half=True) == "Lv.1+ 인식" and S.level_label(4, half=True) == "Lv.4 조직 확산" and S.level_label(None, half=True) is None
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    assert S.half_level_on() is False
    _on(monkeypatch)
    assert S.half_level_on() is True
    # (P22 C-1) 3.5 는 수준으로는 Lv.3 이지만(내림), 중간 점수 경로의 강점 과정은 점수 3.5 이상에 나온다 — 강점으로 뽑힌 하위역량은 성장 과제에서 빠진다
    details = {"performance_management": {"sub_ledger": {"가": {"measured": True, "score": 3.5, "level": 3, "evidence": ["a"]}}},
               "people_management": {"sub_ledger": {
                   "나": {"measured": True, "score": 2.0, "level": 2, "evidence": ["b"]},
                   "다": {"measured": True, "score": 1.0, "level": 1, "evidence": ["c"]}}}}
    rec = asyncio.run(CR.build_course_recommendation(details))
    assert (rec["strength"]["sub_competency"], rec["strength"]["track"], rec["strength"]["level"]) == ("가", "D", 3)
    assert [c["sub_competency"] for c in rec["strengths"]] == ["가"] and "가" not in {c["sub_competency"] for c in rec["growth"]}
    # 스위치가 꺼져 있으면 종전대로 — 강점은 Lv.4 만, 3.5 는 성장 과제 C 트랙
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    rec = asyncio.run(CR.build_course_recommendation(details))
    assert "strength" not in rec and "strengths" not in rec
    assert {c["sub_competency"]: (c["level"], c["track"]) for c in rec["growth"]}["가"] == (3, "C")


def test_p20_half_mark_checks_quote_and_scope():
    from diag_project.services import level_gate as LG
    ok = LG.half_mark({"upper_partial": True, "upper_quote": Q_OUT}, 3, False, SRC)
    assert ok == {"upper_partial": True, "upper_quote": Q_OUT}
    # 표시 없음
    assert LG.half_mark({"upper_partial": False, "upper_quote": Q_OUT}, 3, False, SRC) == {"upper_partial": False}
    assert LG.half_mark({}, 2, False, SRC) == {"upper_partial": False}
    # 원문에 없는 인용(고쳐 쓴 문장) → 버림
    bad = LG.half_mark({"upper_partial": True, "upper_quote": "옆 본부와 점검표를 함께 쓰고 취합을 맡았다고 했습니다."}, 3, False, SRC)
    assert bad["upper_partial"] is False and bad["upper_rejected"] == "verbatim" and bad["upper_quote_raw"]
    # 여러 문장 가운데 원문에 있는 문장만 남긴다(한 문장 이상이면 통과)
    mix = LG.half_mark({"upper_partial": True, "upper_quote": Q_OUT + " 그리고 다른 조직에도 알렸다고 합니다."}, 3, False, SRC)
    assert mix == {"upper_partial": True, "upper_quote": Q_OUT}
    # Lv.3 + 표시는 인용에 팀 밖 대상이 있어야 한다 — 팀 안 문장이면 버림. Lv.2 이하는 팀 밖 대상을 요구하지 않는다
    assert LG.half_mark({"upper_partial": True, "upper_quote": Q_IN}, 3, False, SRC)["upper_rejected"] == "scope"
    assert LG.half_mark({"upper_partial": True, "upper_quote": Q_IN}, 2, False, SRC) == {"upper_partial": True, "upper_quote": Q_IN}
    # 수준이 0·4 이거나 코드 검증으로 수준이 바뀌었으면 버림
    for lv, changed in ((4, False), (None, False), (3, True)):
        assert LG.half_mark({"upper_partial": True, "upper_quote": Q_OUT}, lv, changed, SRC)["upper_rejected"] == "level"
    # 팀 밖 대상 판별 — 기존 낱말 + 이름으로 부른 다른 부서·팀. 자기 팀·팀원은 아니다
    for q in ("재무팀장에게 먼저 보여 드렸습니다.", "두 부서가 같이 보는 표로 만들었습니다.", "전사 회의에서 소개했습니다.", "구매팀과 물류팀에 같은 표를 보냈습니다."):
        assert LG.quote_outside_team(q), q
    for q in ("우리 팀 회의에서 정했습니다.", "저희 팀에 규칙으로 두었습니다.", "두 팀원을 따로 만났습니다.", "팀원 네 명에게 물었습니다."):
        assert not LG.quote_outside_team(q), q


def test_p20_gate_prompt_schema_and_cache_key_behind_switch(monkeypatch):
    from diag_project.services import level_gate as LG
    from diag_project import llm_schemas as SC
    items = [{"sub_name": "문제해결", "evidence": ["e"], "claimed_level": 3, "ref": {1: "a", 2: "b", 3: "c", 4: "d"}},
             {"sub_name": "문장이 없는 하위역량", "evidence": ["e"], "claimed_level": 2, "ref": {1: "a", 2: "b", 3: "c", 4: "d"}}]
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off_sys, off_body, off_key = LG.gate_system(), LG._build_gate_body(items), LG._cache_key("p", "s", ["e"], 3, "claude")
    assert off_sys is LG.GATE_SYSTEM and "upper_partial" not in off_body and "[중간 기준]" not in off_body
    assert "Lv.3 이 상한이다. 사유에 팀 밖 대상이 없으면" in off_sys and "10. (윗 단계 일부 확인)" not in off_sys
    assert LG.HALF_PROMPT_VERSION not in off_key and LG.GATE_PROMPT_VERSION == "2026-11-06.v4-scope"      # 꺼진 경로의 캐시 열쇠는 그대로
    assert set(SC.level_gate_schema()["properties"]["results"]["items"]["properties"]) == {"idx", "supported_level", "category", "reason"}
    _on(monkeypatch)
    on_sys, on_body = LG.gate_system(), LG._build_gate_body(items)
    # 규칙 1~8 은 그대로, 규칙 9 는 '공식 제도·정책'으로 좁히고 규칙 10 이 붙는다
    assert on_sys.startswith(off_sys[:off_sys.index("9. (Lv.4 범위)")]) and "조직의 공식 제도·정책으로 정해지고" in on_sys
    assert "10. (윗 단계 일부 확인)" in on_sys and "넓히기만 하고 넓힌 뒤의 운영이 없으면 표시하지 않는다" in on_sys
    assert "태도·의도·계획·남이 한 일은 윗 단계 행동으로 세지 않는다" in on_sys
    # 본문 — 문장이 있는 하위역량에만 [중간 기준], 출력에 표시·인용 칸 ((P21) 26개 모두 문장이 있어 없는 이름으로 확인한다)
    assert on_body.count("[중간 기준]") == 1 and "Lv.3+: 재발 방지 절차가 팀에 자리 잡았고" in on_body
    assert '"upper_partial": <true|false>' in on_body and "upper_quote" in on_body
    assert LG.HALF_PROMPT_VERSION in LG._cache_key("p", "s", ["e"], 3, "claude") and LG._persist_key("p", "s", ["e"], 3, "claude") != \
        (monkeypatch.delenv("FM_HALF_LEVEL") or LG._persist_key("p", "s", ["e"], 3, "claude"))
    half = SC.level_gate_schema(half=True)
    SC.assert_claude_compatible(half)
    assert {"upper_partial", "upper_quote"} <= set(half["properties"]["results"]["items"]["properties"])
    # 채택된 문장은 성과관리·사람관리 14개. (P21) 조직관리·일관리·자기관리 12개는 임시 채택(사용자 검토 전)으로 함께 들어 있다 — 합쳐 26개
    from diag_project.data.half_levels import HALF_LEVEL_CRITERIA, PROVISIONAL_SUBS, half_criteria
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    names = [i["name"] for ck in ("performance_management", "people_management") for i in F[ck]["indicators"].values()]
    all_names = [i["name"] for ck in F for i in F[ck]["indicators"].values()]
    assert sorted(HALF_LEVEL_CRITERIA) == sorted(all_names) and all(set(v) == {1, 2, 3} for v in HALF_LEVEL_CRITERIA.values())
    assert sorted(set(HALF_LEVEL_CRITERIA) - PROVISIONAL_SUBS) == sorted(names) and len(PROVISIONAL_SUBS) == 12
    assert half_criteria("없는 하위역량") == {}
    # (P21) 넓히는 과정의 교육·안내는 운영이 아니다 — 디지털 활용 능력의 Lv.3+ 문장은 점검·보완을 계속 맡는 것으로
    # (2026-12-07 P24c 검토자 확정) 디지털 활용 능력의 3.5 는 팀 밖 운영이 아니라 'Lv.3 에 더해 연계·자동화를 본인이 만들어 씀'으로 바뀌었다
    assert "본인이 만들어 씀" in HALF_LEVEL_CRITERIA["디지털 활용 능력"][3] and "안내서를 만들어 넓히고" not in HALF_LEVEL_CRITERIA["디지털 활용 능력"][3]


def test_p20_votes_use_value_median(monkeypatch):
    from diag_project.services import level_gate as LG
    v = lambda lv, up=False: {"verified_level": lv, "dropped": False, "pending": False, "category": "구체행동", "reason": f"r{lv}{up}",   # noqa: E731
                              **({"upper_partial": True, "upper_quote": "q"} if up else {})}
    drop = {"verified_level": None, "dropped": True, "pending": False, "category": "태도", "reason": "x"}
    # 표시가 없으면 종전과 같다(정수 중앙값, 짝수면 낮은 쪽, 표별 값도 정수)
    m = LG.merge_votes([v(2), v(3), v(3)], 3)
    assert m["verified_level"] == 3 and m["votes"] == [2, 3, 3] and all(isinstance(x, int) for x in m["votes"]) and not m.get("upper_partial")
    assert LG.merge_votes([v(2), v(3)], 3)["verified_level"] == 2
    # 값(정수 + 0.5)의 중앙값 — 저장되는 verified_level 은 정수
    m = LG.merge_votes([v(3, True), v(3), v(3, True)], 4)
    assert m["verified_level"] == 3 and m["upper_partial"] is True and m["votes"] == [3.5, 3, 3.5] and m["downgraded"] is True
    m = LG.merge_votes([v(3), v(3, True)], 3)                       # 두 표가 갈리고 세 번째 표가 없으면 낮은 쪽
    assert m["verified_level"] == 3 and not m.get("upper_partial")
    m = LG.merge_votes([v(2, True), v(3), v(3, True)], 3)           # 2.5 · 3.0 · 3.5 → 3.0
    assert m["verified_level"] == 3 and not m.get("upper_partial") and m["votes"] == [2.5, 3, 3.5]
    m = LG.merge_votes([v(3), v(4), v(3, True)], 4)                 # 3.0 · 3.5 · 4.0 → 3.5
    assert m["verified_level"] == 3 and m["upper_partial"] is True
    assert LG.merge_votes([drop, drop, v(3, True)], 3)["dropped"] is True
    # 두 표 일치 — 표시가 갈리면 불일치(세 번째 표를 받는다)
    assert LG.vote_agrees(v(3), v(3)) and LG.vote_agrees(v(3, True), v(3, True)) and not LG.vote_agrees(v(3), v(3, True))
    assert LG.vote_value(v(2, True)) == 2.5 and LG.vote_value(drop) == 0 and LG.vote_value(None) == 0


def _gate_llm(results, calls):
    async def llm(prompt, system=None, episodes=None):
        calls.append((prompt, system))
        return json.dumps({"results": results}, ensure_ascii=False)
    return llm


def _run_gate(monkeypatch, results, sub="문제해결", claimed=3):
    from diag_project.services import level_gate as LG, analysis_cache as AC
    monkeypatch.setenv("GATE_VOTES", "1")
    monkeypatch.setattr(AC, "get", lambda *a, **k: None)
    monkeypatch.setattr(AC, "set", lambda *a, **k: None)
    LG._GATE_CACHE.clear()
    calls: list = []
    eps = [{"id": "e1", "chapter": "performance_management", "label": "성과관리 사례", "leader_texts": SRC, "text": " ".join(SRC)}]
    out = asyncio.run(LG.gate_verify_levels("performance_management", {sub: {"evidence": [Q_IN], "claimed_level": claimed, "episodes": eps}},
                                            _gate_llm(results, calls)))
    LG._GATE_CACHE.clear()
    return out[sub], calls


def test_p20_gate_keeps_mark_only_behind_switch(monkeypatch):
    res = [{"idx": 1, "supported_level": 3, "category": "구체행동", "reason": "옆 본부와 같이 쓰고 취합을 맡음", "upper_partial": True, "upper_quote": Q_OUT}]
    # 꺼짐 — 게이트가 표시를 내도 읽지 않는다. 판정 칸은 종전 그대로
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    v, calls = _run_gate(monkeypatch, res)
    assert v["verified_level"] == 3 and "upper_partial" not in v and "upper_quote" not in v
    assert "10. (윗 단계 일부 확인)" not in calls[0][1] and "upper_partial" not in calls[0][0]
    # 켜짐 — 인용은 사례의 리더 발화 원문에서 대조한다(근거 인용에 없는 문장이어도 그 사례에 있으면 통과)
    _on(monkeypatch)
    v, calls = _run_gate(monkeypatch, res)
    assert v["verified_level"] == 3 and v["upper_partial"] is True and v["upper_quote"] == Q_OUT
    assert "10. (윗 단계 일부 확인)" in calls[0][1] and "[중간 기준]" in calls[0][0]
    # 원문에 없으면 표시를 버리고 정수
    v, _ = _run_gate(monkeypatch, [{**res[0], "upper_quote": "옆 본부에도 넓혀 운영을 맡았다."}])
    assert v["verified_level"] == 3 and v["upper_partial"] is False and v["upper_rejected"] == "verbatim"
    # Lv.4 를 사유의 팀 밖 대상 없음으로 3 으로 내린 판정에는 표시를 붙이지 않는다
    v, _ = _run_gate(monkeypatch, [{"idx": 1, "supported_level": 4, "category": "구체행동", "reason": "팀 안 장치가 정착", "upper_partial": True,
                                    "upper_quote": Q_OUT}], claimed=4)
    assert v["verified_level"] == 3 and v.get("scope_fix") and v["upper_partial"] is False and v["upper_rejected"] == "level"


def _row(level, up=None, ev="e", quote=None):
    r = {"asked": True, "measured": True, "level": level, "score": float(level) + (0.5 if up else 0.0), "evidence": [ev], "gate_status": "passed",
         "claimed_level": level}
    if up is not None:
        r.update({"upper_partial": bool(up), "upper_quote": quote if up else None})
    return r


def _run(level, up=None, ev="e", quote=None):
    return {"sub_ledger": {"칸": _row(level, up, ev, quote)},
            "level_gate": {"칸": {"verified_level": level, "dropped": False, "pending": False, "reason": f"사유{level}{up}", "votes": [level, level],
                                 **({"upper_partial": True, "upper_quote": quote} if up else {})}},
            "score_breakdown": {}, "comment": "c"}


def test_p20_outer_merge_values_and_badge(monkeypatch):
    from diag_project.services import outer_merge as OM
    # 표시가 없는 경로 — 종전과 같다
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    m = OM.classify_sub([_row(2), _row(3), _row(3)], 3)
    assert m["class"] == "semi" and m["level"] == 3 and m["borderline"]["level_range"] == [2, 3] and "upper_partial" not in m
    assert OM.classify_sub([_row(3), _row(3)], 2)["class"] == "stable"
    merged = OM.merge_competency([_run(3), _run(3), None], "people_management", 3)
    assert "upper_partial" not in merged["sub_ledger"]["칸"] and "votes" not in merged["sub_ledger"]["칸"]["gate_runs"][0]
    assert OM.disagreeing_subs([_run(3), _run(3)]) == []
    # 켜짐 — 값의 중앙값, 짝수면 낮은 쪽. 반 단계만 갈린 칸은 '근거 제한적'(borderline) 없이 stable
    _on(monkeypatch)
    m = OM.classify_sub([_row(3, False), _row(3, True)], 2)
    assert m["class"] == "stable" and m["level"] == 3 and m["borderline"] is None and "upper_partial" not in m
    m = OM.classify_sub([_row(3, False), _row(3, True), _row(3, True)], 3)
    assert m["class"] == "stable" and m["level"] == 3 and m["upper_partial"] is True and m["borderline"] is None
    m = OM.classify_sub([_row(2, True), _row(3, True), _row(4, False)], 3)          # 2.5 · 3.5 · 4.0 — 한 단계 이상 갈림
    assert m["class"] == "semi" and m["level"] == 3 and m["upper_partial"] is True and m["borderline"]["level_range"] == [2.5, 4]
    m = OM.classify_sub([_row(3, True), _row(4, False)], 2)                         # 3.5 · 4.0 — 반 단계 차이, 낮은 쪽
    assert m["class"] == "stable" and m["level"] == 3 and m["upper_partial"] is True and m["borderline"] is None
    # 반 단계 표시가 갈려도 갈린 칸으로 보고 3회째를 돌린다
    assert OM.disagreeing_subs([_run(3, False), _run(3, True)]) == ["칸"] and OM.disagreeing_subs([_run(3, True), _run(3, True)]) == []
    # 병합 — 점수는 3.5, 저장되는 level 은 3, 인용은 그 값을 낸 run 의 것
    merged = OM.merge_competency([_run(3, False, "앞"), _run(3, True, "뒤", "인용 뒤"), _run(3, True, "셋", "인용 셋")], "people_management", 3)
    row = merged["sub_ledger"]["칸"]
    assert row["level"] == 3 and isinstance(row["level"], int) and row["score"] == 3.5 and row["upper_partial"] is True
    assert row["level_run"] == 1 and row["upper_quote"] == "인용 뒤" and row["evidence"][0] == "뒤" and row["stability"] == "stable"
    assert merged["sub_scores"] == {"칸": 3.5} and merged["behavior_score"] == 3.5
    assert merged["level_gate"]["칸"]["upper_partial"] is True and row["gate_runs"][0]["upper_partial"] is False and row["gate_runs"][1]["votes"] == [3, 3]
    # 원장 후처리 — 이름표 "Lv.3+", 영역 점수는 평균
    from diag_project.services.report_ledger import apply_unconfirmed_policy
    comps = {"people_management": merged}
    apply_unconfirmed_policy(comps, {})
    assert comps["people_management"]["sub_ledger"]["칸"]["level_label"] == "Lv.3+ 관리·설계"
    merged2 = OM.merge_competency([_run(3, False), _run(3, False), None], "people_management", 3)
    comps2 = {"people_management": merged2}
    apply_unconfirmed_policy(comps2, {})
    assert merged2["sub_ledger"]["칸"]["upper_partial"] is False and comps2["people_management"]["sub_ledger"]["칸"]["level_label"] == "Lv.3 관리·설계"


def test_p20_finalize_ledger_adds_half_only_behind_switch(monkeypatch):
    from diag_project import llm_service as L
    svc = L.GeminiService.__new__(L.GeminiService)
    monkeypatch.setattr(svc, "_tag_cross_chapter_evidence", lambda ck, ev: list(ev), raising=False)

    def run(gate):
        result = {"_parsed": {"문제해결": {"evidence": ["e"], "level": 3}, "실행력": {"evidence": ["f"], "level": 4}},
                  "_asked_list": ["문제해결", "실행력"], "_sub_indicators": ["문제해결", "실행력"], "score_breakdown": {}}
        svc._finalize_ledger(result, "performance_management", gate=gate)
        return result
    gate = {"문제해결": {"verified_level": 3, "dropped": False, "pending": False, "upper_partial": True, "upper_quote": "q"},
            "실행력": {"verified_level": 4, "dropped": False, "pending": False, "upper_partial": True, "upper_quote": "q"}}
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off = run(gate)
    assert off["sub_scores"] == {"문제해결": 3.0, "실행력": 4.0} and "upper_partial" not in off["sub_ledger"]["문제해결"]
    _on(monkeypatch)
    on = run(gate)
    r = on["sub_ledger"]["문제해결"]
    assert r["level"] == 3 and r["score"] == 3.5 and r["upper_partial"] is True and r["upper_quote"] == "q"
    r4 = on["sub_ledger"]["실행력"]                                  # Lv.4 에는 붙지 않는다
    assert r4["level"] == 4 and r4["score"] == 4.0 and r4["upper_partial"] is False and r4["upper_quote"] is None
    assert on["behavior_score"] == 3.75


def test_p20_coach_spread_question_asks_who_and_what_now(monkeypatch):
    """(P22-A1) P20-1 의 '누가 넓혔는지와 넓힌 뒤 무엇을 맡는지를 한 답에서' 줄은 없앴다 — 한 턴 두 물음과 말하지 않은 사례의 확산 질문을 만들었다(p21 세 벌).
    확산은 한 물음씩(본인이 한 일 → 넓힌 뒤 맡은 일), 리더가 팀 밖에서도 쓰인다고 말한 사례에서만 — 자세한 것은 tests/test_p22a.py."""
    from diag_project.services import coach_v2 as V
    assert not hasattr(V, "SPREAD_OPS_LINE") and not hasattr(V, "spread_ops_line")
    for on in (False, True):
        (_on(monkeypatch) if on else monkeypatch.delenv("FM_HALF_LEVEL", raising=False))
        for sysm in (V.build_system_s("wrap", "Daniel", spread=True), V.build_system_s("mid", "Daniel"), V.build_system_s("wrap", "Daniel"),
                     V.build_system_s("mid", "Daniel", single_tail=True, tail_spread=True), V.build_system("wrap", "Daniel", target="beyond"),
                     V.build_system("mid", "Daniel", single_tail=True, tail_spread=True), V.build_system("mid", "Daniel", team_q=True)):
            assert "함께 드러나도록" not in sysm and "무엇을 맡고 있는지가" not in sysm
    # 종전 표지는 그 턴의 줄로 옮겨진다 — 넓힌 뒤 맡은 일은 본인이 한 일을 묻는 물음에 묶지 않는다
    for line in (V.SPREAD_OWN_LINE, V.SHORT_TAIL_SPREAD_LINE, V.MID_OWN_LINE):
        assert "함께 묶지 않는다" in line and not any(q in line for q in "\"'“”‘’")
    assert V.SPREAD_OWN_LINE.strip() in V.build_system_s("wrap", "Daniel", spread=True) and V.SPREAD_OWN_LINE.strip() in V.build_system("wrap", "Daniel", target="none", spread=True)
    assert V.SHORT_TAIL_SPREAD_LINE.strip() in V.build_system_s("mid", "Daniel", single_tail=True, tail_spread=True)
    assert V.SHORT_TAIL_SPREAD_LINE.strip() in V.build_system("mid", "Daniel", single_tail=True, tail_spread=True)


# ── (2026-12-02 P20-1 판정) 운영의 뜻 · 표시 인용은 그 하위역량의 근거 사례에서 · 결락 서술 검증 · 넓힌 일을 들은 사례의 확산 질문 ──
def test_p20j_gate_rule_says_what_operation_means(monkeypatch):
    from diag_project.services import level_gate as LG
    from diag_project.data.half_levels import HALF_COMMON, HALF_LEVEL_CRITERIA
    for text in (LG.GATE_SYSTEM_HALF, HALF_COMMON[3]):
        assert "넓힌 뒤에도 리더 본인이 계속 맡는 일(진행·집계·점검·보완)" in text and "설명·안내·교육은 운영으로 세지 않는다" in text
    assert "다른 하위역량을 다룬 사례의 발화로 표시하지 않는다" in LG.GATE_SYSTEM_HALF
    assert "안내" not in HALF_LEVEL_CRITERIA["의사소통"][3]              # 넓히는 과정의 안내는 운영이 아니다
    assert "넓힌 뒤에도 리더 본인이 계속 맡는 일" not in LG.GATE_SYSTEM   # 꺼진 경로의 지시문은 그대로
    assert LG.HALF_PROMPT_VERSION == "2026-12-09.half-v7"      # (P22 B-1) 범위 내 최선형(규칙 11) · (P23-6) 자기관리 셋으로 한정 · (P24c) 인재육성 2.5·디지털 3.5 문장


def test_p20j_mark_quote_must_come_from_own_case(monkeypatch):
    from diag_project.services import level_gate as LG
    other = ["그 표를 다른 부서에도 넘겨서 지금은 제가 달마다 취합을 맡고 있습니다."]
    own = ["원인을 따져 보니 확인 순서가 빠져 있어서 점검 순서를 새로 적었습니다."]
    raw = {"upper_partial": True, "upper_quote": other[0]}
    # 근거 사례 정보가 없으면(옛 세션) 종전처럼 근거가 속한 사례 전체로 대조한다
    assert LG.half_mark(raw, 3, False, own + other)["upper_partial"] is True
    # 원문에는 있지만 다른 사례의 발화 → 버림(case). 자기 사례의 발화면 통과
    rej = LG.half_mark(raw, 3, False, own + other, own)
    assert rej["upper_partial"] is False and rej["upper_rejected"] == "case" and rej["upper_quote_raw"] == other[0]
    assert LG.half_mark({"upper_partial": True, "upper_quote": own[0]}, 2, False, own + other, own) == {"upper_partial": True, "upper_quote": own[0]}
    assert LG.half_mark({"upper_partial": True, "upper_quote": "없는 문장을 지어 적었습니다."}, 2, False, own + other, own)["upper_rejected"] == "verbatim"
    # 사례를 연 하위역량 — 사례 원장의 first_turn_index 와 그 사례 구간 메시지의 첫 turn_index 로 잇는다. no_case 사례는 이벤트가 없다
    from diag_project.services.episode_context import build_episode_index
    msgs = [{"role": "user", "content": "첫 사례 답", "event_id": "e1", "turn_index": 8, "chapter": "performance_management"},
            {"role": "model", "content": "질문", "event_id": "e1", "turn_index": 9, "chapter": "performance_management"},
            {"role": "user", "content": "셋째 사례 답", "event_id": "e2", "turn_index": 15, "chapter": "performance_management"}]
    events = [{"id": "e1", "chapter": "performance_management", "summary": "사례 1: 첫", "mapped_subcompetency": "목표설정 및 공유, 문제해결"},
              {"id": "e2", "chapter": "performance_management", "summary": "보완: 셋째", "mapped_subcompetency": "문제해결"}]
    store = {"episodes": {"performance_management": [
        {"idx": 1, "opener_sub": "목표설정 및 공유", "status": "turns", "first_turn_index": 8},
        {"idx": 2, "opener_sub": "성과지표 관리(KPI)", "status": "no_case", "first_turn_index": 13},
        {"idx": 1, "opener_sub": "문제해결", "status": "sweep_done", "first_turn_index": 15}]}}
    eps = build_episode_index(msgs, events, store)
    assert [e["opener_sub"] for e in eps] == ["목표설정 및 공유", "문제해결"]
    assert [e["opener_sub"] for e in build_episode_index(msgs, events, None)] == [None, None]
    # 그 하위역량의 근거 사례 — 그 하위역량으로 연 사례. 없으면 매핑된 사례. 사례에 '연 하위역량' 정보가 없으면 None
    from diag_project.llm_service import _own_episodes
    assert [e["id"] for e in _own_episodes(eps, "performance_management", "문제해결")] == ["e2"]        # 첫 사례에도 매핑돼 있지만 자기 사례만
    assert [e["id"] for e in _own_episodes(eps, "performance_management", "목표설정 및 공유")] == ["e1"]
    assert _own_episodes(eps, "performance_management", "실행력") == []
    assert _own_episodes(build_episode_index(msgs, events, None), "performance_management", "문제해결") is None
    assert _own_episodes([], "performance_management", "문제해결") is None


def test_p20j_gate_drops_mark_quoted_from_other_case(monkeypatch):
    from diag_project.services import level_gate as LG, analysis_cache as AC
    _on(monkeypatch)
    monkeypatch.setenv("GATE_VOTES", "1")
    monkeypatch.setattr(AC, "get", lambda *a, **k: None)
    monkeypatch.setattr(AC, "set", lambda *a, **k: None)
    LG._GATE_CACHE.clear()
    own_ep = {"id": "e2", "chapter": "performance_management", "label": "성과관리 보완", "leader_texts": [Q_IN], "text": Q_IN, "opener_sub": "문제해결"}
    other_ep = {"id": "e1", "chapter": "performance_management", "label": "성과관리 사례 1", "leader_texts": [Q_OUT], "text": Q_OUT, "opener_sub": "성과지표 관리(KPI)"}
    res = [{"idx": 1, "supported_level": 3, "category": "구체행동", "reason": "옆 본부와 같이 쓰고 취합을 맡음", "upper_partial": True, "upper_quote": Q_OUT}]
    calls: list = []
    out = asyncio.run(LG.gate_verify_levels("performance_management", {"문제해결": {
        "evidence": [Q_IN, Q_OUT], "claimed_level": 3, "episodes": [own_ep, other_ep], "own_episodes": [own_ep]}}, _gate_llm(res, calls)))
    LG._GATE_CACHE.clear()
    v = out["문제해결"]
    assert v["verified_level"] == 3 and v["upper_partial"] is False and v["upper_rejected"] == "case"


def test_p20j_concession_fix_ignores_upper_step_sentences(monkeypatch):
    from diag_project.services import level_gate as LG
    upper = ("현업 지표를 직접 만들어 팀 지표로 삼았고 미달 과정은 실습을 고쳤다. "
             "다만 이것이 조직의 공식 지표 제도·정책으로 정해졌다는 사실은 사례에 없고 두 본부 적용에 그친다.")
    no_ops = "양식을 만들어 팀이 쓰게 했다. 다만 넓힌 뒤 본인이 맡는 일은 사례에 없어 표시를 붙이지 않는다."
    lack = "기준을 제안했다는 말은 있다. 다만 팀이 그 기준을 채택했다는 근거는 없다."
    # 꺼진 경로 — 종전 그대로(세 문장 모두 결락 서술로 읽어 한 단계 내린다)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    assert [LG.concession_fix(3, t)[0] for t in (upper, no_ops, lack)] == [2, 2, 2]
    # 켜진 경로 — 윗 단계·표시에 못 미치는 까닭을 적은 문장으로는 내리지 않는다. 준 수준의 결락은 종전처럼 내린다
    _on(monkeypatch)
    assert LG.concession_fix(3, upper) == (3, False, "") and LG.concession_fix(3, no_ops) == (3, False, "")
    v, fixed, note = LG.concession_fix(3, lack)
    assert v == 2 and fixed and "결락 서술" in note
    assert LG.concession_fix(3, "근거는 없음. 그래도 Lv.3 이 맞다.")[0] == 2
    assert LG.concession_fix(3, "공식 제도로 정해졌다는 근거는 없음. 그래도 Lv.3 이고 표시를 붙인다.")[0] == 3


OPEN_KNOWN = "그래서 제가 구매 부서와 물류 부서에 제안해 같은 점검표를 쓰게 했고, 지금은 다른 본부에서도 그 표를 씁니다."
OPEN_KNOWN_OPS = OPEN_KNOWN + " 달마다 취합은 지금도 제가 맡고 있습니다."
OPEN_HEARD = "점검표를 만들어 팀이 쓰게 했습니다. 지금은 다른 본부에서도 그 표를 씁니다."


def test_p20j_coach_asks_what_leader_runs_after_spread(monkeypatch):
    from diag_project.services import coach_v2 as V
    for line in (V.SHORT_TAIL_OPS_LINE, V.WRAP_OPS_LINE, V.MID_OPS_LINE):
        assert not any(q in line for q in "\"'“”‘’") and "계속 맡고 있는 일" in line and "누가 넓혔는지는 다시 묻지 않는다" in line
    assert V.spread_state([OPEN_KNOWN]) == "known" and V.spread_state([OPEN_HEARD]) == "heard"
    assert V.spread_ops_said([OPEN_KNOWN_OPS]) and not V.spread_ops_said([OPEN_KNOWN])
    # 꺼져 있으면 종전 그대로 — 넓힌 일을 이미 들은 사례에는 확산 질문을 따로 넣지 않는다
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    assert V.spread_ops_only([OPEN_KNOWN]) is False
    _on(monkeypatch)
    assert V.spread_ops_only([OPEN_KNOWN]) is True and V.spread_ops_only([OPEN_KNOWN_OPS]) is False and V.spread_ops_only([OPEN_HEARD]) is False
    who = "함께 드러나도록"      # (P22-A1) P20-1 의 묶은 줄은 없앴다
    for build in (V.build_system_s, V.build_system):
        tail = build("mid", "Daniel", single_tail=True, spread_ops="tail")
        assert V.SHORT_TAIL_OPS_LINE.strip() in tail and who not in tail and V.TAIL_LEVELS_LINE.strip() not in tail
        wrap = build("wrap", "Daniel", spread_ops="wrap")
        assert V.WRAP_OPS_LINE.strip() in wrap and who not in wrap and V.SPREAD_OWN_LINE.strip() not in wrap
        mid = build("mid", "Daniel", spread_ops="mid")
        assert V.MID_OPS_LINE.strip() in mid and who not in mid
        plain = build("mid", "Daniel")
        assert V.MID_OPS_LINE.strip() not in plain and V.SHORT_TAIL_OPS_LINE.strip() not in plain
    # 짧은 사례의 하나뿐인 꼬리 질문 — 넓힌 뒤 맡은 일을 묻는 줄이 들어가고 Lv.2·Lv.3 자료는 넣지 않는다(Sonnet · Haiku 경로)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    case = [("model", "최근에 일하는 방식을 고쳐 본 일이 있습니까?"), ("user", OPEN_KNOWN)]
    q = "그 점검표가 다른 본부까지 쓰이게 된 뒤에 리더님이 지금도 맡고 계신 일은 무엇입니까?"
    for fn, extra in ((V.render_s, {}), (V.render, {"coach_said": [], "mid_n": 0})):
        llm, meta = _LLM([q]), {}
        text, how = asyncio.run(fn(llm, mode="mid", chapter="work_management", sub_name="업무 개선 관리(표준화)", case=case, persona_name="Daniel",
                                   single_tail=True, meta=meta, **extra))
        assert meta.get("tail_ops") == 1 and not meta.get("tail_spread"), (fn.__name__, meta)
        sysmsg = llm.calls[0]["system_instruction"]
        assert V.SHORT_TAIL_OPS_LINE.strip() in sysmsg and "Lv.2·Lv.3 서술" not in llm.calls[0]["prompt"]
    # 맡은 일을 이미 말한 사례 — 줄을 넣지 않는다(종전처럼 Lv.2·Lv.3 서술로 묻는다)
    llm, meta = _LLM([q]), {}
    asyncio.run(V.render_s(llm, mode="mid", chapter="work_management", sub_name="업무 개선 관리(표준화)", case=[case[0], ("user", OPEN_KNOWN_OPS)],
                           persona_name="Daniel", single_tail=True, meta=meta))
    assert not meta.get("tail_ops") and V.SHORT_TAIL_OPS_LINE.strip() not in llm.calls[0]["system_instruction"]
    # 깊은 사례의 마무리 턴 — (P22-A1) 리더가 넓혔다고 말한 사례는 영역당 횟수와 상관없이 묻는다(횟수 상한은 말하지 않은 사례의 물음에만)
    wcase = case + [("model", "그 표를 처음 만들 때 무엇부터 정하셨습니까?"), ("user", "항목 여섯 개를 먼저 정했습니다.")]
    for n, want in ((0, True), (V.BEYOND_MAX, True)):
        llm, meta = _LLM(["점검표를 직접 만들어 넓히셨다고 이해했습니다. 넓힌 뒤에 리더님이 맡고 계신 일은 무엇입니까?"]), {}
        asyncio.run(V.render_s(llm, mode="wrap", chapter="work_management", sub_name="업무 개선 관리(표준화)", case=wcase, persona_name="Daniel",
                               meta=meta, beyond_n=n))
        assert (V.WRAP_OPS_LINE.strip() in llm.calls[0]["system_instruction"]) is want and bool(meta.get("spread")) is want


class _LLM:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.outs.pop(0)
