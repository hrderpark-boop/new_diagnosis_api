"""(2026-12-10 P26-6) ② 표시 단계 — 리포트의 척도 표시(scores.coverage.scale == 5)를 보고 5점 척도 리포트에만 새 표시를 붙인다.

옛 리포트와 스위치가 꺼진 경로는 응답이 글자까지 종전과 같아야 한다. LLM 호출 없음. 실행: pytest tests/test_p26_6.py
"""
import asyncio
import copy

from diag_project.services import report_scale as RS


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


def _off(monkeypatch):
    monkeypatch.delenv("FM_SCALE5", raising=False)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


def _row(score, **kw):
    return {"measured": True, "score": score, "level": int(score), "evidence": ["근거 발화 하나입니다."], "stability": "stable", **kw}


def _s5_scores():
    """5점 척도로 발행된 리포트의 scores(줄인 것)."""
    return {
        "coverage": {"scale": 5, "measured": 6, "total": 26},
        "details": {
            "work_management": {
                "score": 3.8, "behavior_score": 3.75, "measured_count": 2, "level_label": "Lv.4 팀 정착",
                "score_breakdown": {"rubric_base": 3.75, "star_depth_bonus": 0.4, "confidence_adj": 0.1, "final": 3.8, "scale": 5},
                "sub_scores": {"업무분장": 3.5, "디지털 활용 능력": 4.0},
                "sub_ledger": {"업무분장": _row(3.5, upper_partial=True, level_label="Lv.3+ 기준 수립"),
                               "디지털 활용 능력": _row(4.0, level_label="Lv.4 팀 정착")},
            },
            "self_management": {
                "score": 4.2, "behavior_score": 4.17, "measured_count": 3, "level_label": "Lv.4 체계적 실천",
                "score_breakdown": {"rubric_base": 4.17, "star_depth_bonus": 0.2, "confidence_adj": 0.0, "final": 4.2, "scale": 5},
                "sub_scores": {"자기인식": 4.5, "회복탄력성": 5.0, "중심성": 3.0},
                "sub_ledger": {"자기인식": _row(4.5, upper_partial=True), "회복탄력성": _row(5.0), "중심성": _row(3.0)},
            },
            "people_management": {
                "score": 1.5, "behavior_score": 1.5, "measured_count": 2, "level_label": "Lv.2 수행",
                "score_breakdown": {"rubric_base": 1.5, "star_depth_bonus": 0.1, "confidence_adj": 0.0, "final": 1.5, "scale": 5},
                "sub_scores": {"신뢰형성": 2.0, "권한위임": 1.0},
                "sub_ledger": {"신뢰형성": _row(2.0),
                               "권한위임": {"measured": True, "score": 1.0, "level": None, "unconfirmed": True, "level_label": "사례 미확인"}},
            },
        },
    }


def _old_scores():
    """옛 척도 리포트(척도 표시 없음)."""
    return {
        "coverage": {"measured": 2, "total": 26},
        "details": {
            "work_management": {
                "score": 3.4, "behavior_score": 3.0, "measured_count": 2, "level_label": "Lv.3 관리·설계",
                "score_breakdown": {"rubric_base": 3.0, "star_depth_bonus": 0.4, "confidence_adj": 0.1, "final": 3.4},
                "sub_scores": {"업무분장": 3.0, "디지털 활용 능력": 3.0},
                "sub_ledger": {"업무분장": _row(3.0, level_label="Lv.3 관리·설계"), "디지털 활용 능력": _row(3.0, level_label="Lv.3 관리·설계")},
            },
        },
    }


# ── 척도 알아보기 · 이름표(내림) · 종합 단계 · 사례의 구체성 ──────────────────────────────────────
def test_report_scale_reads_the_marker_not_the_env(monkeypatch):
    _off(monkeypatch)
    assert RS.report_scale(_s5_scores()) == 5 and RS.is_scale5(_s5_scores())
    assert RS.report_scale(_old_scores()) is None and not RS.is_scale5(_old_scores())
    only_breakdown = {"details": {"a": {"score_breakdown": {"scale": 5}}}}          # coverage 가 없어도 산출 근거의 표시로 알아본다
    assert RS.is_scale5(only_breakdown) and not RS.is_scale5(None) and not RS.is_scale5({})
    _on(monkeypatch)
    assert not RS.is_scale5(_old_scores())                                          # 스위치를 켜도 옛 리포트는 옛 리포트


def test_labels_are_floored_never_rounded():
    assert [RS.floor_level(x) for x in (1.0, 1.5, 2.5, 3.5, 3.9, 4.0, 4.5, 5.0)] == [1, 1, 2, 3, 3, 4, 4, 5]
    assert RS.sub_label("업무분장", 3.5) == "Lv.3 기준 수립" and RS.sub_label("업무분장", 2.5) == "Lv.2 수행"
    assert RS.sub_label("디지털 활용 능력", 4.5) == "Lv.4 팀 정착" and RS.sub_label("전략적 사고", 5.0) == "Lv.5 조직 확산"
    for own in ("자기인식", "회복탄력성", "중심성", "신뢰형성", "동기부여", "공감(감성지능)"):
        assert RS.sub_label(own, 4.0) == "Lv.4 체계적 실천" and RS.sub_label(own, 5.0) == "Lv.5 긍정적 영향" and RS.sub_label(own, 3.5) == "Lv.3 기준 수립"
    # 영역: 화면에 보이는 소수 한 자리 값을 내림. 자기관리 영역만 4 이상에서 체계적 실천 / 긍정적 영향
    assert RS.area_label("work_management", 3.5) == "Lv.3 기준 수립" and RS.area_label("work_management", 2.5) == "Lv.2 수행"
    assert RS.area_label("work_management", 3.94) == "Lv.3 기준 수립" and RS.area_label("work_management", 4.0) == "Lv.4 팀 정착"
    assert RS.area_label("self_management", 4.2) == "Lv.4 체계적 실천" and RS.area_label("self_management", 5.0) == "Lv.5 긍정적 영향"
    assert RS.area_label("self_management", 3.9) == "Lv.3 기준 수립" and RS.area_label("people_management", 4.2) == "Lv.4 팀 정착"
    assert RS.area_label("work_management", None) is None


def test_overall_meaning_line():
    assert RS.overall_info(1.7) == {"level": 1, "label": "Lv.1", "meaning": "역할을 인식해 가는 단계"}
    assert RS.overall_info(2.5)["meaning"] == "기본 행동을 스스로 수행하는 단계"
    assert RS.overall_info(3.6)["meaning"] == "직접 만든 기준을 팀의 방식으로 정착시켜 가는 단계"
    assert RS.overall_info(4.4)["meaning"] == "팀에 정착한 방식을 팀 밖으로 넓혀 가는 단계"
    assert RS.overall_info(5.0)["meaning"] == "조직의 제도로 확산시킨 단계" and RS.overall_info(None) is None


def test_specificity_buckets_hide_the_number():
    assert [RS.specificity(v) for v in (0.5, 0.4, 0.3, 0.2, 0.1, 0.0)] == ["높음", "높음", "보통", "보통", "낮음", "낮음"]
    assert RS.specificity(None) is None


def test_apply_scale5_labels_only_touches_display_fields():
    scores = _s5_scores()
    details = copy.deepcopy(scores["details"])
    RS.apply_scale5_labels(details)
    w, s, p = details["work_management"], details["self_management"], details["people_management"]
    assert w["sub_ledger"]["업무분장"]["level_label"] == "Lv.3 기준 수립"             # 저장된 'Lv.3+ …' 는 내림한 단계로
    assert w["level_label"] == "Lv.3 기준 수립"                                       # 3.8 → 내림 3(저장값은 반올림한 Lv.4)
    assert s["level_label"] == "Lv.4 체계적 실천" and s["sub_ledger"]["회복탄력성"]["level_label"] == "Lv.5 긍정적 영향"
    assert p["level_label"] == "Lv.1 인식" and p["sub_ledger"]["권한위임"]["level_label"] == "사례 미확인"      # 미확인 칸은 그대로
    assert w["score_breakdown"]["specificity"] == "높음" and w["score_breakdown"]["specificity_label"] == "사례의 구체성: 높음"
    assert s["score_breakdown"]["specificity"] == "보통" and p["score_breakdown"]["specificity"] == "낮음"
    # 점수·원장은 그대로
    for ck in details:
        assert details[ck]["score"] == scores["details"][ck]["score"] and details[ck]["sub_scores"] == scores["details"][ck]["sub_scores"]
    block = RS.scale_block(3.2)
    assert block["scale"] == 5 and block["overall"]["level"] == 3 and "5.0 만점" in block["captions"]["overall"]


def test_scoring_area_label_floors_when_switch_on(monkeypatch):
    from diag_project.services import scoring as S
    _on(monkeypatch)
    assert S.competency_level_label(3.5) == "Lv.3 기준 수립" and S.competency_level_label(2.5) == "Lv.2 수행"
    assert S.competency_level_label(4.17, chapter="self_management") == "Lv.4 체계적 실천"
    assert S.level_label(3, half=True) == "Lv.3 기준 수립"
    _off(monkeypatch)
    assert S.competency_level_label(3.5) == "Lv.4 조직 확산" and S.competency_level_label(2.5) == "Lv.2 수행"       # 꺼진 경로는 종전(round) 그대로
    assert S.level_label(3) == "Lv.3 관리·설계"


# ── 조회 — 옛 리포트는 건드리지 않는다 ───────────────────────────────────────────────────────────
def test_old_report_view_is_untouched(monkeypatch):
    from diag_project.services.report_ledger import confidence_free_view
    for setter in (_off, _on):
        setter(monkeypatch)
        old = _old_scores()
        before = copy.deepcopy(old)
        view, total, _radar = confidence_free_view(old["details"], 3.4, {"work_management": 3.4})
        assert old == before and total == 3.4
        assert view["work_management"]["level_label"] == "Lv.3 관리·설계" and "specificity" not in view["work_management"]["score_breakdown"]
        assert view["work_management"]["score"] == 3.4                               # 옛 식(행동 지표 + 가점) 그대로


def test_legacy_note_and_aggregate_follow_the_switch(monkeypatch):
    _off(monkeypatch)
    assert RS.aggregate_scale() is None and RS.legacy_note(_old_scores()) is None and RS.legacy_note(_s5_scores()) is None
    assert RS.in_aggregate(_old_scores()) and RS.in_aggregate(_s5_scores())           # 꺼져 있으면 종전 그대로(전부)
    _on(monkeypatch)
    assert RS.aggregate_scale() == 5
    assert RS.legacy_note(_old_scores()) == "이전 척도(하위역량 4점 만점 + 가점)로 발행된 리포트" and RS.legacy_note(_s5_scores()) is None
    assert RS.in_aggregate(_s5_scores()) and not RS.in_aggregate(_old_scores())
    assert RS.split_counts([_old_scores(), _s5_scores(), _s5_scores()]) == {
        "scale": 5, "scale5_reports": 2, "legacy_reports": 1, "legacy_note": RS.LEGACY_SCALE_NOTE}
    assert RS.same_scale(_s5_scores(), _s5_scores()) and RS.same_scale(_old_scores(), _old_scores()) and not RS.same_scale(_old_scores(), _s5_scores())


# ── 추천 교육 — 트랙 연결 ────────────────────────────────────────────────────────────────────────
def _rec_details(rows_by_comp):
    return {ck: {"sub_ledger": {name: _row(sc) for name, sc in rows.items()}} for ck, rows in rows_by_comp.items()}


def test_track_mapping_scale5():
    from diag_project.services.course_recommender import track_for_score_s5 as T
    assert [T(x) for x in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0)] == ["A", "A", "B", "B", "B", "B", "C", "C", "D"]


def test_recommendation_scale5_tracks_and_strength_rule(monkeypatch):
    from diag_project.services.course_recommender import build_course_recommendation
    _off(monkeypatch)                                                                  # 인자로 척도를 준다 — 스위치와 무관하게 계산된다
    details = _rec_details({
        "organization_management": {"비전 제시 및 공유": 1.5, "전략적 사고": 3.5},
        "performance_management": {"문제해결": 2.0, "실행력": 4.0},
        "people_management": {"갈등관리": 4.5, "신뢰형성": 5.0},
        "work_management": {"업무분장": 3.0, "디지털 활용 능력": 4.0},
    })
    rec = asyncio.run(build_course_recommendation(details, scale5=True))
    strengths = rec["strengths"]
    assert [(c["sub_competency"], c["track"], c["score"]) for c in strengths] == [("신뢰형성", "D", 5.0), ("갈등관리", "C", 4.5), ("실행력", "C", 4.0)]
    assert all(c["is_strength"] and c["score"] >= 4.0 for c in strengths) and rec["strength"] == strengths[0]
    growth = {c["sub_competency"]: c for c in rec["growth"]}
    assert all(c["score"] < 4.0 for c in growth.values())                              # 4.0 이상은 성장 과제에 오지 않는다
    assert growth["비전 제시 및 공유"]["track"] == "A" and growth["문제해결"]["track"] == "B"
    assert {c["track"] for c in growth.values() if c["score"] >= 2.0} == {"B"}          # 2.0~3.5 는 모두 B
    assert growth["비전 제시 및 공유"]["level"] == 1


def test_recommendation_scale5_no_strength_note(monkeypatch):
    from diag_project.services.course_recommender import STRENGTH_EMPTY_NOTE_S5, build_course_recommendation
    _off(monkeypatch)
    details = _rec_details({"organization_management": {"비전 제시 및 공유": 1.5, "전략적 사고": 3.5},
                            "performance_management": {"문제해결": 2.0, "실행력": 3.5}})
    rec = asyncio.run(build_course_recommendation(details, scale5=True))
    assert rec["strengths"] == [] and "strength" not in rec and rec["strength_empty_note"] == STRENGTH_EMPTY_NOTE_S5
    assert "4.0 이상" in STRENGTH_EMPTY_NOTE_S5 and len(rec["growth"]) == 4


def test_recommendation_off_path_unchanged(monkeypatch):
    """스위치가 꺼진 경로 — 트랙·강점 조건·카드 수가 종전과 같다(Lv.3 → C, 강점은 Lv.4 하나, strengths 칸 없음)."""
    from diag_project.services.course_recommender import build_course_recommendation
    _off(monkeypatch)
    details = _rec_details({
        "organization_management": {"비전 제시 및 공유": 1.0, "전략적 사고": 3.0},
        "performance_management": {"문제해결": 2.0, "실행력": 4.0},
        "people_management": {"갈등관리": 4.0, "신뢰형성": 3.0},
    })
    rec = asyncio.run(build_course_recommendation(details))
    assert rec["strength"]["track"] == "D" and "strengths" not in rec and "strength_empty_note" not in rec
    tracks = {c["sub_competency"]: c["track"] for c in rec["growth"]}
    assert tracks["비전 제시 및 공유"] == "A" and tracks["문제해결"] == "B" and tracks["전략적 사고"] == "C"


# ── 맞춤 체계도 ──────────────────────────────────────────────────────────────────────────────────
def _cur_details(org, people):
    return {"organization_management": {"sub_scores": org}, "people_management": {"sub_scores": people}}


def test_curriculum_scale5_levels_tracks_and_dist():
    from diag_project.services.curriculum import build_curriculum, sub_levels
    d = _cur_details({"비전 제시 및 공유": 3.5, "전략적 사고": 1.5}, {"갈등관리": 4.5, "신뢰형성": 5.0})
    assert sub_levels(d, scale5=True) == {"organization_management": {"비전 제시 및 공유": 3, "전략적 사고": 1},
                                          "people_management": {"갈등관리": 4, "신뢰형성": 5}}
    out = build_curriculum([d] * 4, scale5=True)
    assert out["status"] == "ok" and out["scale"] == 5 and out["level_to_track"] == {"1": "A", "2": "B", "3": "B", "4": "C", "5": "D"}
    rows = {r["sub"]: r for c in out["competencies"] for r in c["rows"]}
    assert set(rows["비전 제시 및 공유"]["dist"]) == {"1", "2", "3", "4", "5"}
    assert rows["비전 제시 및 공유"]["items"][0]["track"] == "B" and rows["전략적 사고"]["items"][0]["track"] == "A"       # Lv.3 은 B(옛 척도는 C)
    assert rows["갈등관리"]["items"][0]["tier"] == "strength" and rows["갈등관리"]["items"][0]["track"] == "C"
    assert rows["신뢰형성"]["items"][0]["track"] == "D" and "Lv.4 이상(강점)" in rows["신뢰형성"]["items"][0]["reason"]
    old = build_curriculum([d] * 4)                                                    # 옛 척도 계산은 그대로
    assert "scale" not in old and {r["sub"]: r for c in old["competencies"] for r in c["rows"]}["비전 제시 및 공유"]["dist"].keys() == {"1", "2", "3", "4"}


# ── 5점 척도 경로의 지시문 — 자기관리의 틀 ───────────────────────────────────────────────────────
def test_self_management_note_follows_the_new_frame():
    from diag_project import llm_service as L
    assert "가장 높은 수준은 본인의 습관·계획이 체계적으로 세워져 실천되는 것이다" in L._SELF_TOP_NOTE            # 옛 문장은 그대로 남아 있다
    assert "Lv.4 는 본인의 습관·계획이 체계적으로 세워져 실천되는 것(체계적 실천)" in L._SELF_TOP_NOTE_S5
    assert "가장 높은 Lv.5 는" in L._SELF_TOP_NOTE_S5 and "(긍정적 영향)" in L._SELF_TOP_NOTE_S5
    assert L.S5_DEEP_VERSION.endswith("s5-deep-v5")
