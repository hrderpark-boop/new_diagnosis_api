"""(2026-12-13 P27-0) 리포트·안내 문구 — 종료 문구의 대기 시간, 02 절의 낱말('자가 진단'·'심층 진단'). 대화·채점은 건드리지 않는다."""
from diag_project.services import report_prewarm as RP
from diag_project.services import self_view as SV
from diag_project.services.persona_register import apply_register
from diag_project.services import coach_v2 as V

ORDER = ["organization_management", "performance_management", "people_management", "work_management", "self_management"]
NAMES = dict(zip(ORDER, ["조직관리", "성과관리", "사람관리", "일관리", "자기관리"]))


def _details(**scores):
    return {k: {"score": v, "measured_count": 3, "is_reference": False} for k, v in scores.items()}


def test_p27_wait_label_and_end_line_register():
    # 분석이 남아 있으면 '4~5분쯤' — 종료 문구와 화면 안내(eta_label)가 같은 값을 쓴다
    assert RP.estimate_label(4) == "4~5분쯤" and RP._label(RP.estimate_seconds(1)) == "4~5분쯤" and RP._label(RP.estimate_seconds(0)) == "1분 이내"
    line = f"리포트는 준비되는 데 {RP.estimate_label(4)} 걸립니다."
    for name in ("Ella", "Olivia", "Michael"):       # 해요체 코치
        assert apply_register(V.formal_alias(name), line, scope="strict")[0] == "리포트는 준비되는 데 4~5분쯤 걸려요."
    for name in ("Jessica", "Daniel", "Lucas"):      # 합쇼체 코치
        assert apply_register(V.formal_alias(name), line, scope="strict")[0] == line


def test_p27_self_view_words():
    """(P27-0) 5점 척도 리포트에만 → (P27-1 판정) 옛 척도 리포트에도 같은 낱말 → (P27-2) '자가 진단'·'심층 진단'. build_self_view 는 척도를 보지 않는다."""
    d = _details(organization_management=3.2, performance_management=3.0, people_management=2.0, work_management=4.0, self_management=3.0)
    self_scores = {"organization_management": 3.0, "performance_management": 3.5, "people_management": 4.0, "work_management": 3.0, "self_management": 2.5}
    sv = SV.build_self_view(self_scores, d, NAMES, ORDER)
    kinds = {r["key"]: r["kind"] for r in sv["rows"]}
    assert kinds == {"organization_management": "match", "performance_management": "self_higher_slight", "people_management": "self_higher",
                     "work_management": "self_lower", "self_management": "self_lower_slight"}
    assert [r["interpretation"] for r in sv["rows"]] == [
        "자가 진단과 심층 진단이 일치하는 영역",
        "다소 차이 — 자가 진단이 심층 진단보다 조금 높은 영역입니다",
        "차이 큼 — 자가 진단이 심층 진단보다 높은 영역입니다",
        "차이 큼 — 자가 진단이 심층 진단보다 낮은 영역입니다",
        "다소 차이 — 자가 진단이 심층 진단보다 조금 낮은 영역입니다"]
    assert sv["summary"] == "사람관리는 자가 진단 4.0점, 심층 진단 2.0점입니다. 일관리는 자가 진단 3.0점, 심층 진단 4.0점입니다."
    # 다소 차이만 있을 때 · 모두 가까울 때 · 심층 진단에서 확인된 영역이 없을 때
    d2 = _details(organization_management=3.0, performance_management=3.0)
    assert SV.build_self_view({"organization_management": 3.5, "performance_management": 3.0}, d2, NAMES, ORDER)["summary"] == "조직관리에서 자가 진단과 심층 진단이 다소(0.5점 이상) 다릅니다."
    assert SV.build_self_view({"organization_management": 3.2, "performance_management": 3.0}, d2, NAMES, ORDER)["summary"] == "비교할 수 있었던 영역에서는 자가 진단과 심층 진단이 0.5점 이내로 가깝습니다."
    none = SV.build_self_view({"organization_management": 3.0}, {}, NAMES, ORDER)
    assert none["rows"][0]["interpretation"] == "심층 진단에서 확인되지 않아 비교할 수 없습니다" and none["summary"] == "심층 진단에서 확인된 영역이 없어 자가 진단과 비교할 수 없습니다."
    assert SV.MSG_SKIPPED == "자가 진단을 건너뛰어 비교할 수 없습니다"
    # 옛 낱말이 남지 않는다(참고치·미제출 문구 포함)
    texts = [r["interpretation"] for r in sv["rows"]] + [sv["summary"], none["summary"], SV.MSG_REFERENCE, SV.MSG_SKIPPED, SV.MSG_UNMEASURED]
    for text in texts:
        assert "스스로" not in text and "드러" not in text and "인식" not in text
        assert "자가진단" not in text and "대화 진단" not in text and "대화" not in text      # (P27-2) 붙여 쓴 꼴·'대화 진단'이 남지 않는다


def test_p271_final_closings_do_not_say_right_away():
    """(P27-1) 끝 인사 뒤에 '리포트는 준비되는 데 4~5분쯤 걸립니다'가 붙는다 — '바로 보실 수 있어요' 류가 남지 않는다."""
    from diag_project.services import intro_messages as I
    rows = dict(I.FINAL_CLOSINGS, _default=I._FINAL_DEFAULT)
    for name, text in rows.items():
        assert "바로" not in text and "곧바로" not in text and "즉시" not in text, (name, text)
        assert "진단 완료 및 결과 보기" in text, name
    assert I.FINAL_CLOSINGS["Ella"].endswith("'진단 완료 및 결과 보기'를 누르시면 보실 수 있어요.")
    assert I.FINAL_CLOSINGS["Michael"].endswith("'진단 완료 및 결과 보기'를 누르시면 확인하실 수 있어요.")
    # 종료 문구 전문(끝 인사 + 대기 안내)을 말투 보정까지 거쳐 본다
    for name, tail in (("Ella", "걸려요."), ("Olivia", "걸려요."), ("Michael", "걸려요."), ("Jessica", "걸립니다."), ("Daniel", "걸립니다."), ("Lucas", "걸립니다.")):
        full = apply_register(V.formal_alias(name), f"{I.final_closing_message(name)} 리포트는 준비되는 데 {RP.estimate_label(4)} {'걸립니다.'}", scope="strict")[0]
        assert full.endswith("리포트는 준비되는 데 4~5분쯤 " + tail) and "바로" not in full, (name, full)


def test_p271_scale5_scores_round_half_up(monkeypatch):
    """(P27-1) 5점 척도의 영역 점수·종합은 끝이 5 이면 올린다(3.25 → 3.3). 옛 척도의 계산은 종전 그대로."""
    from diag_project.services import scoring as S
    from diag_project.services import report_ledger as RL
    assert [S.round_half_up(x) for x in (1.25, 2.25, 3.25, 4.25, 3.75, 3.24, 3.26, 3.15, 3.05, 5.0)] == [1.3, 2.3, 3.3, 4.3, 3.8, 3.2, 3.3, 3.2, 3.1, 5.0]
    # 리포트 41 조직관리: 4.0·4.0·3.0·2.0 = 3.25
    base = S.competency_behavior_score([4.0, 4.0, 3.0, 2.0])
    assert base == 3.25
    assert S.competency_final_score(base, scale5=True) == 3.3            # 종전 3.2
    assert S.competency_final_score(base, scale5=False) == 3.2           # 옛 척도(가점 0) — 종전 그대로
    assert S.competency_final_score(2.25, star_bonus=0.5, scale5=True) == 2.3 and S.competency_final_score(4.25, scale5=True) == 4.3
    assert S.competency_final_score(3.75, scale5=True) == 3.8 and S.competency_final_score(3.33, scale5=True) == 3.3   # 그 밖의 값은 종전과 같다
    # 종합: 영역 넷의 평균 3.15 → 3.2(종전 3.1), 옛 척도는 종전 그대로
    assert S.overall_score([3.3, 3.0, 3.1, 3.2], scale5=True) == 3.2 and S.overall_score([3.3, 3.0, 3.1, 3.2], scale5=False) == 3.1
    assert S.overall_score([3.3, 3.0, 3.5, 3.2, 3.3], scale5=True) == 3.3 and S.overall_score([None, None], scale5=True) is None
    # 스위치를 따른다
    monkeypatch.delenv("FM_SCALE5", raising=False)
    assert S.competency_final_score(3.25) == 3.2 and S.overall_score([3.3, 3.0, 3.1, 3.2]) == 3.1
    monkeypatch.setenv("FM_SCALE5", "1")
    assert S.competency_final_score(3.25) == 3.3 and S.overall_score([3.3, 3.0, 3.1, 3.2]) == 3.2
    # 이미 발행된 5점 척도 리포트는 조회 때 다시 계산하지 않는다 — 저장된 3.2 그대로
    details = {"organization_management": {"score": 3.2, "behavior_score": 3.25,
                                           "score_breakdown": {"rubric_base": 3.25, "star_depth_bonus": 0.5, "confidence_adj": 0.0, "final": 3.2, "scale": 5}}}
    rs = RL.rescore_without_confidence(details)
    assert rs["changed"] is False and rs["radar"] == {"organization_management": 3.2}
    assert details["organization_management"]["score"] == 3.2 and details["organization_management"]["score_breakdown"]["final"] == 3.2
    # 옛 척도 리포트를 조회 때 다시 계산하는 식은 스위치가 켜져 있어도 종전 그대로(round)
    old = {"a": {"score": 9.9, "score_breakdown": {"rubric_base": 3.25, "star_depth_bonus": 0.0, "confidence_adj": 0.0, "final": 9.9}},
           "b": {"score": 9.9, "score_breakdown": {"rubric_base": 3.0, "star_depth_bonus": 0.1, "confidence_adj": 0.0, "final": 9.9}},
           "c": {"score": 9.9, "score_breakdown": {"rubric_base": 3.0, "star_depth_bonus": 0.0, "confidence_adj": 0.0, "final": 9.9}},
           "d": {"score": 9.9, "score_breakdown": {"rubric_base": 3.3, "star_depth_bonus": 0.0, "confidence_adj": 0.0, "final": 9.9}}}
    rs_old = RL.rescore_without_confidence(old)
    assert rs_old["radar"] == {"a": 3.2, "b": 3.1, "c": 3.0, "d": 3.3} and rs_old["total_score"] == 3.1   # 평균 3.15 — 옛 식(round)은 3.1, 5점 척도 식이면 3.2
