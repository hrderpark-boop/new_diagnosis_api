"""(2026-12-03 P23 B) 채점 기준 확정 — 모두 스위치 FM_HALF_LEVEL=1 뒤(운영은 꺼져 있다).
6 범위 내 최선형을 자기관리 셋으로 한정 · 7 되돌린 세 역량의 기준 문장 · 8 이름표 'Lv.4 체계적 실천' · 9 종합 피드백의 맺음(전체에서 가장 낮은 하위역량) ·
10 강점 과정 목록을 관리자 집계가 읽고, 강점이 빌 때 안내 문구. LLM 호출 없음."""
import asyncio
import json

# 리더 발화(프롬프트 예시와 겹치지 않게 지은 것)
Q_INNER = "바꾼 뒤에도 격주로 접수 건수를 세어 막히는 창구를 손봤습니다."                       # 팀 밖 대상이 없는 문장
Q_OUTER = "제가 물류팀장과 구매팀장을 따로 찾아가 접수 방식을 같이 바꿨고, 지금도 격주로 세 부서의 접수 건수를 제가 모아 봅니다."


def _on(monkeypatch):
    monkeypatch.setenv("FM_HALF_LEVEL", "1")


def _run_gate(monkeypatch, results, *, comp, sub, claimed, texts):
    from diag_project.services import level_gate as LG, analysis_cache as AC
    monkeypatch.setenv("GATE_VOTES", "1")
    monkeypatch.setattr(AC, "get", lambda *a, **k: None)
    monkeypatch.setattr(AC, "set", lambda *a, **k: None)
    LG._GATE_CACHE.clear()
    calls: list = []

    async def llm(prompt, system=None, episodes=None):
        calls.append((prompt, system))
        return json.dumps({"results": results}, ensure_ascii=False)
    eps = [{"id": "e1", "chapter": comp, "label": "사례", "leader_texts": list(texts), "text": " ".join(texts)}]
    out = asyncio.run(LG.gate_verify_levels(comp, {sub: {"evidence": [texts[0]], "claimed_level": claimed, "episodes": eps}}, llm))
    LG._GATE_CACHE.clear()
    return out[sub], calls


# ── 6·7. 범위 내 최선형은 자기관리 셋 — 변화관리·업무분장·전략적 사고는 일반 유형으로 ─────────────────────
def test_p23_best_in_scope_is_self_management_only(monkeypatch):
    from diag_project.data import half_levels as H
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    from diag_project.services import level_gate as LG
    selfm = {i["name"] for i in F["self_management"]["indicators"].values()}
    assert H.BEST_IN_SCOPE_SUBS == selfm == {"자기인식", "회복탄력성", "중심성"} and H.BEST_IN_SCOPE_CHAPTERS == {"self_management"}
    back = ("변화관리(변화지향)", "업무분장", "전략적 사고")
    assert not any(H.is_best_in_scope(s) for s in back)
    # 되돌린 세 역량의 문장 — 3.5 = 본인이 팀 밖으로 넓히고 그 뒤에도 계속 맡음 · 4.0 = 조직의 공식 제도·절차로 정해져 퍼짐
    assert H.HALF_LEVEL_CRITERIA["변화관리(변화지향)"][3] == "본인이 팀 밖 사람들을 직접 만나 변화를 넓혔고, 바꾼 뒤에도 정착 여부를 계속 점검·보완함."
    assert H.LEVEL4_CRITERIA["변화관리(변화지향)"] == "그 변화 추진 방식이 조직의 공식 제도·절차로 정해져 여러 부서로 퍼짐."
    for s in back:
        assert "공식 제도·절차로 정해져 여러 부서로 퍼짐" in H.LEVEL4_CRITERIA[s], s
        assert ("넓힌 뒤에도" in H.HALF_LEVEL_CRITERIA[s][3] or "넓혔고" in H.HALF_LEVEL_CRITERIA[s][3]) and "계속" in H.HALF_LEVEL_CRITERIA[s][3], s
        assert s in H.PROVISIONAL_SUBS                                   # 임시 채택 — 사용자 검토 전
    assert set(H.NEEDS_REVIEW_SUBS) == {"전략적 사고", "비전 제시 및 공유"}      # (P24-4) 디지털 활용 능력은 2.5 문장까지 정해져 뺐다       # 확인 필요는 그대로 셋
    assert LG.HALF_PROMPT_VERSION == "2026-12-09.half-v7"      # (P24c) 인재육성 2.5·디지털 3.5 문장
    # 게이트 — 켜진 경로에서 변화관리는 (가): 본문에 [범위 내 최선형]이 실리지 않고, 팀 안의 일로 준 Lv.4 는 Lv.3, 팀 밖 대상이 없는 인용의 Lv.3 + 표시는 버린다
    _on(monkeypatch)
    res4 = [{"idx": 1, "supported_level": 4, "category": "구체행동", "reason": "바꾼 뒤에도 격주로 세어 고치는 방식이 자리 잡음", "upper_partial": False, "upper_quote": ""}]
    v, calls = _run_gate(monkeypatch, res4, comp="organization_management", sub="변화관리(변화지향)", claimed=4, texts=(Q_INNER,))
    assert v["verified_level"] == 3 and v.get("scope_fix") and "[범위 내 최선형]" not in calls[0][0]
    assert "Lv.3+: 본인이 팀 밖 사람들을 직접 만나 변화를 넓혔고" in calls[0][0]
    res3 = [{"idx": 1, "supported_level": 3, "category": "구체행동", "reason": "계획과 저항 관리로 변화를 끝냄", "upper_partial": True, "upper_quote": Q_INNER}]
    v, _ = _run_gate(monkeypatch, res3, comp="organization_management", sub="변화관리(변화지향)", claimed=3, texts=(Q_INNER,))
    assert v["verified_level"] == 3 and v["upper_partial"] is False and v["upper_rejected"] == "scope"
    v, _ = _run_gate(monkeypatch, [{**res3[0], "upper_quote": Q_OUTER}], comp="organization_management", sub="변화관리(변화지향)", claimed=3, texts=(Q_OUTER,))
    assert v["verified_level"] == 3 and v["upper_partial"] is True          # 팀 밖 대상이 드러난 인용이면 남는다
    # 자기관리는 그대로 (나) — 팀 밖 대상 없이도 Lv.4
    v, calls = _run_gate(monkeypatch, [{**res4[0], "reason": "격주로 되짚는 메모를 남겨 옴"}], comp="self_management", sub="중심성", claimed=4, texts=(Q_INNER,))
    assert v["verified_level"] == 4 and "[범위 내 최선형]" in calls[0][0]


# ── 8. 이름표 ─────────────────────────────────────────────────────────────────────────────────
def test_p23_level4_label_for_self_management(monkeypatch):
    from diag_project.services import report_ledger as RL
    from diag_project.services.scoring import LEVEL4_BEST_LABEL, competency_level_label, level_label

    def results():
        row = lambda lv, up=False: {"asked": True, "measured": True, "level": lv, "score": lv + (0.5 if up else 0.0), "upper_partial": up, "evidence": ["근거"]}   # noqa: E731
        return {"self_management": {"sub_ledger": {"자기인식": row(4), "회복탄력성": row(4), "중심성": row(3, True)}},
                "organization_management": {"sub_ledger": {"혁신적 사고": row(4), "변화관리(변화지향)": row(4), "전략적 사고": row(4), "비전 제시 및 공유": row(4)}}}
    assert LEVEL4_BEST_LABEL == "Lv.4 체계적 실천"
    # 꺼짐 — 종전 그대로
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    assert level_label(4, sub_name="자기인식") == "Lv.4 조직 확산" and competency_level_label(3.7, chapter="self_management") == "Lv.4 조직 확산"
    off = results()
    RL.apply_unconfirmed_policy(off, {})
    assert off["self_management"]["sub_ledger"]["자기인식"]["level_label"] == "Lv.4 조직 확산" and off["self_management"]["level_label"] == "Lv.4 조직 확산"
    # 켜짐 — 자기관리 셋과 자기관리 영역의 Lv.4 만 '체계적 실천'. 다른 역량·영역의 Lv.4 는 '조직 확산' 그대로
    _on(monkeypatch)
    assert level_label(4, sub_name="자기인식") == "Lv.4 체계적 실천" and level_label(4, sub_name="변화관리(변화지향)") == "Lv.4 조직 확산" and level_label(4) == "Lv.4 조직 확산"
    assert level_label(3, True, sub_name="중심성") == "Lv.3+ 관리·설계" and level_label(3, sub_name="자기인식") == "Lv.3 관리·설계"
    assert competency_level_label(3.7, chapter="self_management") == "Lv.4 체계적 실천" and competency_level_label(3.7, chapter="organization_management") == "Lv.4 조직 확산"
    assert competency_level_label(3.2, chapter="self_management") == "Lv.3 관리·설계"
    on = results()
    RL.apply_unconfirmed_policy(on, {})
    sm, om = on["self_management"], on["organization_management"]
    assert [sm["sub_ledger"][s]["level_label"] for s in ("자기인식", "회복탄력성", "중심성")] == ["Lv.4 체계적 실천", "Lv.4 체계적 실천", "Lv.3+ 관리·설계"]
    assert sm["level_label"] == "Lv.4 체계적 실천"                       # 행동 점수 (4 + 4 + 3.5) / 3 → Lv.4
    assert {r["level_label"] for r in om["sub_ledger"].values()} == {"Lv.4 조직 확산"} and om["level_label"] == "Lv.4 조직 확산"


# ── 9. 종합 피드백의 맺음 — 전체에서 가장 낮은 하위역량 ───────────────────────────────────────────────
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


def test_p23_summary_closes_with_lowest_sub_overall(monkeypatch):
    from diag_project import llm_service as LS
    r = lambda sc, ev=None, **kw: {"measured": True, "score": sc, "evidence": ev or [], **kw}      # noqa: E731
    results = {
        # 영역 점수는 성과관리가 가장 낮지만(3.2), 전체에서 가장 낮은 하위역량은 사람관리의 동기부여(2.0)다
        "performance_management": {"score": 3.2, "strength_point": "s", "growth_point": "넘긴 지표를 끝까지 따라가기", "gap_analysis": "x",
                                   "sub_ledger": {"문제해결": r(2.5, ["점검 순서를 새로 적었습니다."]), "실행력": r(3.0)}},
        "people_management": {"score": 3.3, "strength_point": "s", "growth_point": "g", "gap_analysis": "y",
                              "sub_ledger": {"동기부여": r(2.0, ["무엇이 힘이 되는지 물어 적어 두었습니다.", "그 뒤에 일을 바꿔 주지는 못했습니다."]),
                                             "인재육성": r(1.0, unconfirmed=True), "권한위임": r(2.5)}},
    }
    block = LS._lowest_focus_block(results)
    assert "[가장 낮은 하위역량 — 종합 피드백의 맺음 문장에 쓸 재료]" in block and "사람관리 > 동기부여 2.0점" in block
    assert "무엇이 힘이 되는지 물어 적어 두었습니다." in block and "그 뒤에 일을 바꿔 주지는 못했습니다." in block           # 그 칸의 근거 발화
    assert "문제해결" not in block and "넘긴 지표를 끝까지 따라가기" not in block and "인재육성" not in block     # 영역의 개선 과제·다른 하위역량·사례 미확인은 싣지 않는다
    # 동점 — ① 영역 점수가 낮은 쪽 ② 영역이 앞선 쪽 ③ 그 영역 안에서 앞선 하위역량
    tie = {"a_first": {"score": 3.0, "sub_ledger": {"가": r(2.5), "나": r(2.5)}}, "b_low": {"score": 2.8, "sub_ledger": {"다": r(2.5)}}}
    assert "> 다 2.5점" in LS._lowest_focus_block(tie)
    tie["b_low"]["score"] = 3.0
    assert "> 가 2.5점" in LS._lowest_focus_block(tie)
    assert LS._lowest_focus_block({}) == "" and LS._lowest_focus_block({"a": {"unmeasured": True, "score": None}}) == ""
    # 지시문 — 켜진 경로에서만. 그 하위역량의 근거 발화에 나온 일로만 말하고 다른 사례의 일을 그 점수의 이유처럼 잇지 않는다. 자기관리를 조직 확산으로 부르지 않는다
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off = _summary_prompt(monkeypatch, results)
    assert "가장 낮은 하위역량" not in off and "자기관리의 높은 수준" not in off and "조직 성장 단계에 따라 어떤 강점이자 리스크" in off
    _on(monkeypatch)
    on = _summary_prompt(monkeypatch, results)
    assert "3) 맺음 문장: 위 [가장 낮은 하위역량]에서 나온 구체적인 과제 하나로 맺는다" in on
    assert "다른 하위역량이나 다른 사례의 일을 그 점수의 이유처럼 잇지 않는다" in on and "사람관리 > 동기부여 2.0점" in on
    assert "[자기관리의 높은 수준]" in on and "조직 확산 수준이라는 말로 쓰지 않는다" in on
    import re
    added = on[on.index("[가장 낮은 하위역량"):on.index("[출력 형식")]
    assert not re.findall(r"[\"“]([^\"”]{6,})[\"”]", added)             # 원칙·재료만 — 따옴표로 묶은 완성 예시 문장 없음


# ── 10. 강점 과정 목록 — 관리자 집계와 빈 칸 안내 ────────────────────────────────────────────────────
def _details(scores: dict) -> dict:
    from diag_project.services.scoring import level_from_score
    return {ck: {"sub_ledger": {s: {"measured": True, "score": sc, "level": level_from_score(sc), "evidence": [f"{s} 근거"], "stability": "stable"}
                                for s, sc in subs.items()}} for ck, subs in scores.items()}


def test_p23_strength_list_for_admin_and_empty_note(monkeypatch):
    from diag_project.routes.admin_education import courses_of
    from diag_project.services import course_recommender as CR
    note = "지금은 성장 과제에 집중할 때입니다. 다음 진단에서 3.5 이상이 확인되면 강점 과정이 함께 제안됩니다."
    assert CR.STRENGTH_EMPTY_NOTE == note
    high = {"organization_management": {"혁신적 사고": 4.0, "전략적 사고": 3.0}, "self_management": {"자기인식": 4.0, "중심성": 3.5},
            "people_management": {"동기부여": 2.0, "권한위임": 2.5}}
    low = {"people_management": {"동기부여": 2.0, "권한위임": 2.5, "인재육성": 3.0}, "self_management": {"자기인식": 3.0}}
    _on(monkeypatch)
    rec = asyncio.run(CR.build_course_recommendation(_details(high)))
    assert len(rec["strengths"]) == 3 and "strength_empty_note" not in rec
    # 관리자 집계 — 강점 과정 셋을 모두 읽는다(종전에는 첫째 하나만)
    got = courses_of({"course_recommendation": rec})
    assert [c["sub_competency"] for c in got if c["kind"] == "strength"] == [c["sub_competency"] for c in rec["strengths"]]
    assert len([c for c in got if c["kind"] == "growth"]) == len(rec["growth"])
    # 강점이 빌 때 — 빈 목록과 안내 문구
    rec = asyncio.run(CR.build_course_recommendation(_details(low)))
    assert rec["strengths"] == [] and rec["strength_empty_note"] == note and "strength" not in rec
    assert [c["kind"] for c in courses_of({"course_recommendation": rec})] == ["growth"] * len(rec["growth"])
    # 스위치가 꺼진 경로·옛 리포트 — strengths 가 없으면 종전의 strength 하나를 읽고, 안내 문구는 없다
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    rec = asyncio.run(CR.build_course_recommendation(_details({ck: {s: float(int(v)) for s, v in subs.items()} for ck, subs in high.items()})))
    assert "strengths" not in rec and "strength_empty_note" not in rec and rec["strength"]["level"] == 4
    assert [c["kind"] for c in courses_of({"course_recommendation": rec})].count("strength") == 1
    rec = asyncio.run(CR.build_course_recommendation(_details(low)))
    assert "strengths" not in rec and "strength_empty_note" not in rec and "strength" not in rec
    assert courses_of({}) == [] and courses_of({"course_recommendation": {"growth": [], "strength": None}}) == []


# ── (2026-12-03 P23-2) Lv.3 + 표시의 팀 밖 대상 — 게이트가 적은 대상 낱말을 코드가 확인한다 ──────────────────────────────
P21H_CHANGE_QUOTE = ("바꾸기 전에 석 달 일정표를 짜고 반대가 클 것 같은 지점 담당자들을 먼저 만나 걱정을 들었습니다. "
                     "바꾼 뒤에도 달마다 메일로 들어오는 신청이 남아 있는지를 세어 보고 막히는 곳을 고쳤습니다.")


def test_p23_2_outside_target_named_by_gate(monkeypatch):
    from diag_project import llm_schemas as SC
    from diag_project.services import level_gate as LG
    monkeypatch.setenv("FM_HALF_LEVEL", "1")
    src = [P21H_CHANGE_QUOTE, "팀원들과 주간회의에서 그 표를 같이 봤고 지금도 팀원들이 달마다 채웁니다."]
    mark = lambda quote, target: LG.half_mark({"upper_partial": True, "upper_quote": quote, **({"upper_target": target} if target is not None else {})},   # noqa: E731
                                              3, False, src)
    # p21h 변화관리의 인용 — 종전 낱말 목록으로는 버려졌다. 게이트가 대상 낱말을 적으면 통과한다
    assert not LG.quote_outside_team(P21H_CHANGE_QUOTE)
    assert mark(P21H_CHANGE_QUOTE, None)["upper_rejected"] == "scope"                      # 대상 낱말이 없으면(옛 캐시·누락) 종전 판별 그대로
    ok = mark(P21H_CHANGE_QUOTE, "지점 담당자들")
    assert ok["upper_partial"] is True and ok["upper_target"] == "지점 담당자들" and ok["upper_quote"].startswith("바꾸기 전에")
    # 팀원만 나오는 인용 — 대상으로 '팀원들'을 적어도 버린다
    own = mark(src[1], "팀원들")
    assert own["upper_partial"] is False and own["upper_rejected"] == "scope" and own["upper_target"] == "팀원들"
    for t in ("우리 팀", "팀 내", "저희 팀 구성원", "팀원"):
        assert not LG.outside_target_ok(t, f"{t}과 같이 봤습니다."), t
    # 게이트가 인용에 없는 낱말을 대상으로 적으면 버린다
    assert mark(P21H_CHANGE_QUOTE, "영업본부")["upper_rejected"] == "scope"
    assert mark(P21H_CHANGE_QUOTE, "")["upper_rejected"] == "scope"                         # 빈 낱말 — 종전 판별(낱말 목록)로, 이 인용은 버려진다
    # 종전 낱말 목록에 걸리는 대상은 그대로 팀 밖이다 · 인용에 글자 그대로 있어야 한다
    q2 = "제가 영업기획팀장에게 제안해 두 부서가 같이 정하는 협의 자리를 만들었고, 지금까지 제가 진행을 맡고 있습니다."
    assert LG.half_mark({"upper_partial": True, "upper_quote": q2, "upper_target": "영업기획팀장"}, 3, False, [q2])["upper_partial"] is True
    assert LG.half_mark({"upper_partial": True, "upper_quote": q2}, 3, False, [q2])["upper_partial"] is True              # 대상 낱말 없이도 종전 목록으로 통과
    assert not LG.outside_target_ok("영업 기획 팀장님", q2) and LG.outside_target_ok("영업기획팀장", q2)
    # 다른 검사는 그대로 — 원문에 없는 인용 · 다른 사례의 발화 · 범위 내 최선형(대상 확인 없음) · Lv.2 + 표시(대상 확인 없음)
    assert LG.half_mark({"upper_partial": True, "upper_quote": "없는 문장입니다.", "upper_target": "지점 담당자들"}, 3, False, src)["upper_rejected"] == "verbatim"
    assert LG.half_mark({"upper_partial": True, "upper_quote": P21H_CHANGE_QUOTE, "upper_target": "지점 담당자들"}, 3, False, src, [src[1]])["upper_rejected"] == "case"
    assert LG.half_mark({"upper_partial": True, "upper_quote": src[1]}, 3, False, src, best_in_scope=True)["upper_partial"] is True
    assert LG.half_mark({"upper_partial": True, "upper_quote": src[1], "upper_target": "팀원들"}, 2, False, src)["upper_partial"] is True
    # 지시문·출력 칸·캐시 버전 — 켜진 경로에만
    assert "upper_target" in SC.level_gate_schema(half=True)["properties"]["results"]["items"]["properties"]
    assert "upper_target" not in SC.level_gate_schema()["properties"]["results"]["items"]["properties"]
    items = [{"sub_name": "변화관리(변화지향)", "evidence": ["e"], "claimed_level": 4, "ref": {1: "a", 2: "b", 3: "c", 4: "d"}}]
    assert "upper_target" in LG._build_gate_body(items) and "upper_target 에 적는다" in LG.gate_system() and LG.HALF_PROMPT_VERSION.endswith("half-v7")
    monkeypatch.delenv("FM_HALF_LEVEL")
    assert "upper_target" not in LG._build_gate_body(items) and "upper_target" not in LG.gate_system()


# ── (2026-12-03 P23-2·3) 자기관리 문구 — 조직으로 넓히라는 권고·'전수·확산'을 쓰지 않는다(중간 점수 경로에서만) ──────────────
def test_p23_2_self_management_wording(monkeypatch):
    import inspect
    from diag_project import llm_service as L
    from diag_project.services import course_recommender as CRm
    item = lambda ck, sub: {"comp_key": ck, "sub_name": sub, "score": 4.0, "level": 4, "evidence": ["달마다 기록을 씁니다."], "borderline": None}   # noqa: E731
    monkeypatch.setenv("FM_HALF_LEVEL", "1")
    own = CRm._build_entry(item("self_management", "자기인식"), "D", set(), is_strength=True)
    assert own["target_level"] == "체계적 실천" and "멘토이자 스폰서" not in own["reason_overview"] and "점검하는 항목을 넓혀" in own["reason_overview"]
    assert not any("멘토·스폰서" in b for b in own["reason_bullets"]) and own["course"]                 # 과정 자료(이름·부제)는 그대로
    other = CRm._build_entry(item("organization_management", "혁신적 사고"), "D", set(), is_strength=True)
    assert other["target_level"] == "전수·확산" and "멘토이자 스폰서" in other["reason_overview"]
    monkeypatch.delenv("FM_HALF_LEVEL")
    off = CRm._build_entry(item("self_management", "자기인식"), "D", set(), is_strength=True)
    assert off["target_level"] == "전수·확산" and "멘토이자 스폰서" in off["reason_overview"]          # 꺼진 경로는 종전 그대로
    # 심층 분석 지시문 — 자기관리 영역 블록은 켜진 경로의 자기관리에서만
    src = inspect.getsource(L)
    # (2026-12-10 P26-1) 조건이 _marks_on()(중간 점수 또는 5점 척도)으로 바뀌었다 — 두 스위치가 다 꺼져 있으면 종전처럼 들어가지 않는다
    assert "[자기관리 영역의 강점·개선 문장]" in src and 'competency_key == "self_management" and _marks_on()' in src
    assert "다른 팀이나 조직으로 넓히라는 권고를 쓰지 않는다" in src and "계획·주기·기록을 세워 실천하는 쪽으로" in src
