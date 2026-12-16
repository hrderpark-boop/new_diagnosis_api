"""(2026-12-11 P26-7) 5점 척도 리포트의 추천 교육 문구 — 성장 카드(목표 = 현재 + 1·단계 공통 문장), 강점 카드(팀 밖으로 넓히기 / 긍정적 영향),
머리말, 5점 척도용 트랙 자료. 옛 리포트·스위치 꺼진 경로의 문장은 글자까지 그대로다. LLM 호출 없음."""
import asyncio


def _off(monkeypatch):
    monkeypatch.delenv("FM_SCALE5", raising=False)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


def _row(score):
    return {"measured": True, "score": score, "evidence": [f"근거 발화 {score}"], "stability": "stable"}


def _details(rows_by_comp):
    return {ck: {"sub_ledger": {name: _row(sc) for name, sc in rows.items()}} for ck, rows in rows_by_comp.items()}


_D = {
    "organization_management": {"비전 제시 및 공유": 1.5, "전략적 사고": 3.5},
    "performance_management": {"문제해결": 2.0, "실행력": 4.0},
    "people_management": {"갈등관리": 4.5, "신뢰형성": 3.0, "동기부여": 4.0},
    "work_management": {"업무분장": 5.0},
}


from diag_project.services.korean import with_josa  # noqa: E402


def _rec(monkeypatch, scale5=True, details=None):
    from diag_project.services.course_recommender import build_course_recommendation
    _off(monkeypatch)
    return asyncio.run(build_course_recommendation(_details(details or _D), scale5=scale5))


def test_growth_card_target_is_current_plus_one_with_stage_sentence(monkeypatch):
    rec = _rec(monkeypatch, details={"organization_management": {"비전 제시 및 공유": 1.5, "전략적 사고": 3.5},
                                     "performance_management": {"문제해결": 2.0, "실행력": 4.0}})
    g = {c["sub_competency"]: c for c in rec["growth"]}
    c = g["전략적 사고"]                                                              # 3.5 → Lv.3, B 트랙, 목표 Lv.4 팀 정착
    assert c["track"] == "B" and c["level"] == 3 and c["target_level"] == 4
    assert c["reason_overview"] == "현재 Lv.3 수준에서 Lv.4(팀 정착)으로 한 단계 도약하면, '전략적 사고'의 리더십 임팩트가 크게 확장됩니다."
    assert c["reason_bullets"][0] == "도달 목표(Lv.4 팀 정착): 직접 만든 기준·방식을 팀이 받아들여 쓰게 함"
    assert c["subtitle"] and c["subtitle"] not in c["reason_bullets"][0]               # 과정 부제는 '수료 후 기대 행동' 줄(subtitle 칸)에만
    c = g["비전 제시 및 공유"]                                                         # 1.5 → Lv.1, A 트랙, 목표 Lv.2 수행
    assert c["target_level"] == 2 and "Lv.1 수준에서 Lv.2(수행)으로" in c["reason_overview"]
    assert c["reason_bullets"][0] == "도달 목표(Lv.2 수행): 기본 행동을 스스로 수행함"
    c = g["문제해결"]                                                                 # 2.0 → Lv.2, B 트랙, 목표 Lv.3 기준 수립
    assert c["target_level"] == 3 and c["reason_bullets"][0] == "도달 목표(Lv.3 기준 수립): 기준이나 방식을 직접 만들어 적용함"
    assert all("Lv.3 수준에서 Lv.3" not in x["reason_overview"] for x in rec["growth"])


def test_growth_card_own_type_uses_own_label(monkeypatch):
    rec = _rec(monkeypatch)
    c = {x["sub_competency"]: x for x in rec["growth"]}["신뢰형성"]                    # 3.0 → 목표 Lv.4 체계적 실천
    assert "Lv.4(체계적 실천)으로" in c["reason_overview"]
    assert c["reason_bullets"][0].startswith("도달 목표(Lv.4 체계적 실천): ") and "팀이 받아들여" not in c["reason_bullets"][0]


def test_strength_cards_by_band(monkeypatch):
    rec = _rec(monkeypatch)
    s = {c["sub_competency"]: c for c in rec["strengths"]}
    assert list(s) == ["업무분장", "갈등관리", "실행력"]                                # 높은 순 최대 셋(동기부여 4.0 은 넷째라 빠짐)
    c = s["갈등관리"]                                                                 # 4.5 → C, 팀 밖으로 넓히기, 목표 5
    assert c["track"] == "C" and c["target_level"] == 5
    assert c["reason_overview"] == "'갈등관리'는 이미 팀에 정착한 강점입니다. 이제 이 방식을 팀 밖(다른 팀·부서)에서도 쓰도록 넓힐 때입니다."
    assert c["reason_bullets"][0] == f"넓히기 과제: {c['subtitle']}" and "멘토" not in c["reason_overview"]
    c = s["업무분장"]                                                                 # 5.0 → D, 종전 문구(멘토·스폰서, 전수)
    assert c["track"] == "D" and c["target_level"] == "전수·확산"
    assert "조직의 멘토이자 스폰서로서 이 강점을 후배 리더에게 전수할" in c["reason_overview"] and c["reason_bullets"][0].startswith("멘토·스폰서 역할: ")


def test_strength_card_own_types_aim_at_positive_influence(monkeypatch):
    rec = _rec(monkeypatch, details={
        "people_management": {"신뢰형성": 4.5, "동기부여": 4.0, "갈등관리": 2.0},
        "self_management": {"자기인식": 4.0, "중심성": 2.0},
    })
    s = {c["sub_competency"]: c for c in rec["strengths"]}
    assert set(s) == {"신뢰형성", "동기부여", "자기인식"}
    for name, c in s.items():
        assert c["target_level"] == "긍정적 영향"
        assert c["reason_overview"] == f"{with_josa(name, '은/는', quote=True)} 이미 리더님의 대표 강점입니다. 이 실천에서 비롯된 변화가 팀이나 주변 여러 사람에게 이어지게 할 때입니다."
        assert "멘토" not in " ".join([c["reason_overview"]] + c["reason_bullets"]) and "팀 밖" not in c["reason_overview"]


def test_intro_and_track_meta_scale5(monkeypatch):
    from diag_project.data.course_matrix import TRACK_META, TRACK_META_S5, track_meta
    from diag_project.services import course_pool
    from diag_project.services.course_recommender import SECTION_INTRO
    rec = _rec(monkeypatch)
    assert "이미 강점인 역량을 팀 밖으로 넓힐 기회" in rec["intro"] and "조직 전체로 확산" not in rec["intro"]
    assert [TRACK_META_S5[t]["level_text"] for t in "ABCD"] == ["Lv.1→2", "Lv.2·3→4", "Lv.4→5", "Lv.5 전수·확산"]
    assert all(TRACK_META_S5[t]["format"] == TRACK_META[t]["format"] for t in "ABCD")   # 학습 형식은 같다
    assert track_meta(False) is TRACK_META and track_meta(True) is TRACK_META_S5
    assert [t.get("level_text") for t in course_pool.tracks(True)] == ["Lv.1→2", "Lv.2·3→4", "Lv.4→5", "Lv.5 전수·확산"]
    assert all("level_text" not in t for t in course_pool.tracks())                    # 종전 경로에는 새 칸이 없다
    assert [(t["from_level"], t["to_level"]) for t in course_pool.tracks()] == [(1, 2), (2, 3), (3, 4), (4, "전수·확산")]
    assert "조직 전체로 확산할 기회" in SECTION_INTRO                                   # 종전 머리말은 그대로 남아 있다


def test_off_path_card_sentences_unchanged(monkeypatch):
    """옛 척도 경로 — 카드 문장·머리말·목표 단계가 종전과 글자까지 같다."""
    from diag_project.services.course_recommender import SECTION_INTRO
    rec = _rec(monkeypatch, scale5=False, details={
        "organization_management": {"비전 제시 및 공유": 1.0, "전략적 사고": 3.0},
        "performance_management": {"문제해결": 2.0, "실행력": 4.0},
        "people_management": {"갈등관리": 4.0, "신뢰형성": 3.0},
    })
    assert rec["intro"] == SECTION_INTRO
    g = {c["sub_competency"]: c for c in rec["growth"]}
    c = g["전략적 사고"]
    assert c["track"] == "C" and c["target_level"] == 4
    assert c["reason_overview"] == "현재 Lv.3 수준에서 Lv.4(으)로 한 단계 도약하면, '전략적 사고'의 리더십 임팩트가 크게 확장됩니다."
    assert c["reason_bullets"][0] == f"도달 목표(Lv.4): {c['subtitle']}"
    st = rec["strength"]
    assert st["track"] == "D" and st["target_level"] == "전수·확산" and st["reason_bullets"][0] == f"멘토·스폰서 역할: {st['subtitle']}"
    assert st["reason_overview"].endswith("이제 학습을 넘어, 조직의 멘토이자 스폰서로서 이 강점을 후배 리더에게 전수할 때입니다.")


def test_curriculum_tracks_follow_the_scale():
    from diag_project.services.curriculum import build_curriculum
    d = {"organization_management": {"sub_scores": {"비전 제시 및 공유": 3.5, "전략적 사고": 1.5}}}
    assert [t.get("level_text") for t in build_curriculum([d] * 4, scale5=True)["tracks"]] == ["Lv.1→2", "Lv.2·3→4", "Lv.4→5", "Lv.5 전수·확산"]
    assert all("level_text" not in t for t in build_curriculum([d] * 4)["tracks"])
