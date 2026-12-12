"""(2026-12-13 P27-0) 리포트·안내 문구 — 종료 문구의 대기 시간, 02 절의 낱말('자가진단'·'대화 진단'). 대화·채점은 건드리지 않는다."""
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


def test_p27_self_view_words_scale5_only():
    d = _details(organization_management=3.2, performance_management=3.0, people_management=2.0, work_management=4.0, self_management=3.0)
    self_scores = {"organization_management": 3.0, "performance_management": 3.5, "people_management": 4.0, "work_management": 3.0, "self_management": 2.5}
    old = SV.build_self_view(self_scores, d, NAMES, ORDER)
    new = SV.build_self_view(self_scores, d, NAMES, ORDER, scale5=True)
    # 값·갈래는 같고 문구만 다르다
    strip = lambda sv: [{k: v for k, v in r.items() if k != "interpretation"} for r in sv["rows"]]
    assert strip(old) == strip(new) and old["self_average"] == new["self_average"]
    kinds = {r["key"]: r["kind"] for r in new["rows"]}
    assert kinds == {"organization_management": "match", "performance_management": "self_higher_slight", "people_management": "self_higher",
                     "work_management": "self_lower", "self_management": "self_lower_slight"}
    # 옛 척도 리포트는 글자까지 종전과 같다
    assert [r["interpretation"] for r in old["rows"]] == [SV.MSG_MATCH, SV.MSG_HIGH_SLIGHT, SV.MSG_HIGH, SV.MSG_LOW, SV.MSG_LOW_SLIGHT]
    assert old["summary"] == "사람관리를 스스로는 4.0점으로 보셨지만 대화에서는 2.0점이 확인되었습니다. 일관리를 스스로는 3.0점으로 보셨지만 대화에서는 4.0점이 확인되었습니다."
    # 5점 척도 리포트는 '자가진단'·'대화 진단' 두 낱말로
    assert [r["interpretation"] for r in new["rows"]] == [SV.S5_MSG[k] for k in ("match", "self_higher_slight", "self_higher", "self_lower", "self_lower_slight")]
    assert new["summary"] == "사람관리는 자가진단 4.0점, 대화 진단 2.0점입니다. 일관리는 자가진단 3.0점, 대화 진단 4.0점입니다."
    for text in [r["interpretation"] for r in new["rows"]] + [new["summary"]]:
        assert "스스로" not in text and "드러" not in text and "인식" not in text
    # 다소 차이만 있을 때 · 모두 가까울 때
    d2 = _details(organization_management=3.0, performance_management=3.0)
    assert SV.build_self_view({"organization_management": 3.5, "performance_management": 3.0}, d2, NAMES, ORDER, scale5=True)["summary"] == "조직관리에서 자가진단과 대화 진단이 다소(0.5점 이상) 다릅니다."
    assert SV.build_self_view({"organization_management": 3.2, "performance_management": 3.0}, d2, NAMES, ORDER, scale5=True)["summary"] == "비교할 수 있었던 영역에서는 자가진단과 대화 진단이 0.5점 이내로 가깝습니다."
    # 참고치·미제출 문구는 그대로
    assert SV.build_self_view(None, d2, NAMES, ORDER, scale5=True) == SV.build_self_view(None, d2, NAMES, ORDER)
