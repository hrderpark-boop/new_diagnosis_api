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
    # 3.5 는 강점(D) 후보가 아니고 성장 과제 C 트랙
    details = {"performance_management": {"sub_ledger": {"가": {"measured": True, "score": 3.5, "level": 3, "evidence": ["a"]}}},
               "people_management": {"sub_ledger": {
                   "나": {"measured": True, "score": 2.0, "level": 2, "evidence": ["b"]},
                   "다": {"measured": True, "score": 1.0, "level": 1, "evidence": ["c"]}}}}
    rec = asyncio.run(CR.build_course_recommendation(details))
    assert "strength" not in rec and {c["sub_competency"]: (c["level"], c["track"]) for c in rec["growth"]}["가"] == (3, "C")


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
             {"sub_name": "전략적 사고", "evidence": ["e"], "claimed_level": 2, "ref": {1: "a", 2: "b", 3: "c", 4: "d"}}]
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
    # 본문 — 채택된 문장이 있는 하위역량에만 [중간 기준], 출력에 표시·인용 칸
    assert on_body.count("[중간 기준]") == 1 and "Lv.3+: 재발 방지 절차가 팀에 자리 잡았고" in on_body
    assert '"upper_partial": <true|false>' in on_body and "upper_quote" in on_body
    assert LG.HALF_PROMPT_VERSION in LG._cache_key("p", "s", ["e"], 3, "claude") and LG._persist_key("p", "s", ["e"], 3, "claude") != \
        (monkeypatch.delenv("FM_HALF_LEVEL") or LG._persist_key("p", "s", ["e"], 3, "claude"))
    half = SC.level_gate_schema(half=True)
    SC.assert_claude_compatible(half)
    assert {"upper_partial", "upper_quote"} <= set(half["properties"]["results"]["items"]["properties"])
    # 채택된 문장은 성과관리·사람관리 14개
    from diag_project.data.half_levels import HALF_LEVEL_CRITERIA, half_criteria
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    names = [i["name"] for ck in ("performance_management", "people_management") for i in F[ck]["indicators"].values()]
    assert sorted(HALF_LEVEL_CRITERIA) == sorted(names) and all(set(v) == {1, 2, 3} for v in HALF_LEVEL_CRITERIA.values())
    assert half_criteria("전략적 사고") == {}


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
    from diag_project.services import coach_v2 as V
    # 지시문에 따옴표로 묶은 완성 문장(예시)은 없다
    assert not any(q in V.SPREAD_OPS_LINE for q in "\"'“”‘’") and "물음은 하나" in V.SPREAD_OPS_LINE
    assert "누가 넓혔는지" in V.SPREAD_OPS_LINE and "무엇을 맡고 있는지" in V.SPREAD_OPS_LINE
    key = V.SPREAD_OPS_LINE.strip()
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off = [V.build_system_s("wrap", "Daniel", spread=True), V.build_system_s("mid", "Daniel"),
           V.build_system_s("mid", "Daniel", single_tail=True, tail_spread=True),
           V.build_system("wrap", "Daniel", target="beyond"), V.build_system("mid", "Daniel", single_tail=True, tail_spread=True),
           V.build_system("mid", "Daniel", team_q=True)]
    assert all(key not in s for s in off)                    # 꺼져 있으면 들어가지 않는다
    _on(monkeypatch)
    # Sonnet 경로 — 깊은 사례의 중간·마무리 턴, 짧은 사례는 확산 꼬리 질문일 때만
    assert key in V.build_system_s("wrap", "Daniel") and key in V.build_system_s("wrap", "Daniel", spread=True)
    assert key in V.build_system_s("mid", "Daniel") and key in V.build_system_s("mid", "Daniel", single_tail=True, tail_spread=True)
    assert key not in V.build_system_s("mid", "Daniel", single_tail=True, tail_levels=True)
    assert key not in V.build_system_s("rapport", "Daniel") and key not in V.build_system_s("align", "Daniel")
    # Haiku 경로 — 마무리 턴에서 팀 밖을 묻거나 확산 줄이 든 턴, 팀 밖을 고를 수 있는 중간 턴, 짧은 사례의 확산 꼬리 질문
    assert key in V.build_system("wrap", "Daniel", target="beyond") and key in V.build_system("wrap", "Daniel", target="none", spread=True)
    assert key not in V.build_system("wrap", "Daniel", target="result") and key not in V.build_system("wrap", "Daniel", target="team")
    assert key in V.build_system("mid", "Daniel", team_q=True) and key not in V.build_system("mid", "Daniel", team_q=True, asked=("beyond",))
    assert key not in V.build_system("mid", "Daniel", team_q=False)
    assert key in V.build_system("mid", "Daniel", single_tail=True, tail_spread=True)
    assert key not in V.build_system("mid", "Daniel", team_q=False, single_tail=True, tail_levels=True)
