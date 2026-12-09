"""(2026-12-07 P24c) 검토자 확정 — 여는 질문 문안 여섯 개 · 인재육성 기준(Lv.1·Lv.2·2.5) · 디지털 활용 능력 기준(Lv.3·3.5).
문안 원문, 코치 여섯 명의 말투 변환, 문안 → 하위역량 대응, 기준 문장, 게이트·심층 분석 지시문에 실리는지, 캐시 버전, 문서 일치. LLM 호출 없음."""
import asyncio
import json

import pytest

from diag_project.data import half_levels as H
from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F, SUBCOMPETENCY_ANCHOR_QUESTIONS as A

COACHES = ["Ella", "Olivia", "Michael", "Jessica", "Daniel", "Lucas"]

# (영역, 하위역량 키, 색인, 문안, 변환 뒤에도 남아야 하는 낱말)
NEW_ANCHORS = [
    ("performance_management", "problem_solving", 0,
     "같은 문제가 자꾸 되풀이돼서 원인을 직접 파고들어 보신 일, 최근에 있으셨어요?", ("되풀이돼서", "원인을 직접 파고들어", "최근에")),
    ("performance_management", "problem_solving", 1,
     "겉으로 보이는 것과 실제 원인이 달랐던 문제를 풀어 보신 적, 근래에 있으세요?", ("겉으로 보이는 것과", "실제 원인이 달랐던 문제를", "근래에")),
    ("people_management", "talent_development", 0,
     "팀원 한 사람의 성장을 위해 무엇을 배우고 경험하게 할지 따로 계획해 보신 적, 최근에 있으세요?", ("팀원 한 사람의 성장을 위해", "배우고 경험하게 할지", "따로 계획해", "최근에")),
    ("self_management", "centrality", 0,
     "받아들이기 어려운 요구나 압박을 받았지만 본인의 기준을 지키신 일, 최근에 있으셨어요?", ("받아들이기 어려운 요구나 압박을", "본인의 기준을", "최근에")),
    ("organization_management", "strategic_thinking", 1,
     "자료나 숫자를 근거로 팀의 방향이나 계획을 바꾸신 적, 최근에 있으셨어요?", ("자료나 숫자를 근거로", "팀의 방향이나 계획을", "최근에")),
    ("performance_management", "kpi_management", 0,
     "팀의 성과를 어떤 숫자로 볼지 정하고 그 숫자로 점검해 오신 일, 근래에 있으세요?", ("팀의 성과를 어떤 숫자로 볼지 정하고", "그 숫자로 점검해", "근래에")),
]
# 같은 하위역량의 다른 쪽 문안은 그대로다
KEPT_ANCHORS = [
    ("talent_development", 1, "핵심 팀원과 다음 성장 단계를 두고 이야기하신 적, 최근에 있으셨나요?"),
    ("centrality", 1, "최근에 주변이 다 흔들리는데 내 원칙을 지키려고 할 때 어떻게 행동하셨나요?"),
    ("strategic_thinking", 0, "최근 하시는 일 중에 '이건 당장보다 내년을 보고 하는 게 낫겠다' 싶은 결정이 있으셨나요?"),
    ("kpi_management", 1, "최근에 무엇을 성과로 평가할지 기준을 직접 정하셨던 일 있으셨나요?"),
]

# 리더 발화 — 지시문 예시와 겹치지 않게 지은 것
Q_AUTOMATION = "입고 알림이 공유 일정표에 저절로 올라가게 제가 연결을 만들어 두었고 지금도 그걸로 씁니다."      # 팀 밖 대상이 없는 문장


def _variants(coach: str) -> int:
    from diag_project.services.persona_voice import MICHAEL_TAIL_N
    return MICHAEL_TAIL_N if coach == "Michael" else 3


# ── 7. 여는 질문 문안 ─────────────────────────────────────────────────────────────
def test_p24c_six_anchor_texts_are_the_confirmed_ones():
    for _ch, key, i, text, _keep in NEW_ANCHORS:
        assert A[key][i] == text, (key, i)
    for key, i, text in KEPT_ANCHORS:
        assert A[key][i] == text, (key, i)
    assert sum(len(v) for v in A.values()) == 52 and len({q for v in A.values() for q in v}) == 52


def test_p24c_new_anchors_voice_in_six_coaches():
    """새 문안 여섯 개 × 코치 여섯 명 × 꼬리 변형 — 질문 하나, 코치 말투에 맞는 끝맺음, 문안의 낱말이 빠지지 않는다."""
    from diag_project.services.output_guard import count_questions, is_question
    from diag_project.services.persona_register import register_violations
    from diag_project.services.persona_voice import voice_question
    for _ch, key, i, text, keep in NEW_ANCHORS:
        seen = {}
        for coach in COACHES:
            for v in range(_variants(coach)):
                out = voice_question(coach, text, variant=v)
                assert count_questions(out) == 1 and is_question(out), (coach, v, out)
                assert register_violations(coach, out, scope="questions") == [], (coach, v, out)      # 말투가 섞이지 않는다
                for w in keep:
                    assert w in out, (coach, v, w, out)
                assert "  " not in out and not out.startswith((",", " ")), (coach, v, out)
            seen[coach] = voice_question(coach, text, variant=0)
        # 합쇼체 코치(Jessica·Daniel·Lucas)는 '~니까?', 해요체 코치(Ella·Olivia·Michael)는 그렇게 끝나지 않는다
        #   (P24-3 A-5 에서 Lucas 도 합쇼체로 통일 — Lucas 의 기본 꼴은 Jessica 와 같아질 수 있어 서로 다른지는 나머지 다섯만 본다)
        for coach in ("Jessica", "Daniel", "Lucas"):
            assert seen[coach].endswith("니까?"), (coach, seen[coach])
        for coach in ("Ella", "Olivia", "Michael"):
            assert not seen[coach].endswith("니까?"), (coach, seen[coach])
        assert len({seen[c] for c in ("Ella", "Olivia", "Michael", "Jessica", "Daniel")}) == 5, (key, i, seen)
        assert seen["Ella"] == text
        assert seen["Jessica"].endswith(("있으셨습니까?", "있습니까?")) and seen["Lucas"].endswith(("있으셨습니까?", "있습니까?"))
        assert seen["Daniel"].endswith("말씀해 주시겠습니까?") and seen["Olivia"].endswith("을까요?")
        assert seen["Michael"].endswith("하나만 들려주세요.") and seen["Michael"].startswith(("최근에 ", "근래에 "))


def test_p24c_new_anchors_map_back_to_their_subcompetency():
    """문안 → 하위역량 대응 — 코치 말투로 바뀐 문장도 제 하위역량의 문안으로 읽힌다(원장의 전달 판정 · 문안 대조 도구)."""
    from diag_project.services.persona_voice import voice_question
    from diag_project.services.report_ledger import anchor_delivered
    from tools.p16_compare import opener_sub
    for ch, key, _i, text, _keep in NEW_ANCHORS:
        name = F[ch]["indicators"][key]["name"]
        for coach in COACHES:
            for v in range(_variants(coach)):
                out = voice_question(coach, text, variant=v)
                assert anchor_delivered([out], ch, name), (coach, v, out)
                assert opener_sub(out, ch) == key, (coach, v, out)


# ── 8. 인재육성 ───────────────────────────────────────────────────────────────────
TD_LV2_LINE = "학습 기회에는 교육·과정 안내뿐 아니라, 부족한 역량·경험을 파악해 그에 맞는 실무 기회(도전적 과업 포함)를 준 것도 포함함."
TD_LV2_EXAMPLE = "・ 부족한 역량·경험을 파악해 그에 맞는 실무 기회(도전적 과업 포함)를 줌"
TD_LV1_LINE = "Lv.1 은 이 서술의 행동(육성을 자기 일로 보지 않음 등)이 리더 발화에 있을 때에만 준다 — Lv.2 요건이 일부 빠졌다는 이유만으로 Lv.1 로 내리지 않는다."
TD_HALF2 = "부족한 역량·경험을 파악해 그에 맞는 실무 기회(도전적 과업 포함)를 맡겼고, 맡기면서 무엇을 해내야 하는지 기대를 구체적으로 설명한 행동이 확인됨."


def test_p24c_talent_development_criteria():
    td = F["people_management"]["indicators"]["talent_development"]
    assert td["levels"][2] == "필요한 역량을 파악하고 중장기 학습 기회를 안내함. " + TD_LV2_LINE
    assert td["examples"][2].split("\n") == ["・ 업무에 필요한 교육/과정 정보를 제공함", "・ 성장을 위한 리소스를 연결함", TD_LV2_EXAMPLE]
    assert td["levels"][1].endswith(TD_LV1_LINE) and td["levels"][1].startswith("구성원의 중장기 성장 로드맵을 설계하는 리더의 역할을 인식하지 못하고")
    # Lv.3·Lv.4 는 그대로
    assert td["levels"][3] == "성장을 위한 구체적 육성 계획과 학습 경험을 설계함." and td["levels"][4] == "조직 차원의 인재육성 체계를 수립하고 운영함."
    assert td["examples"][3] == "・ 개인별 육성 계획(로드맵)을 수립하고 실무와 연계함\n・ 단계적 성장 기회를 설계함"
    # 중간 문장 — 2.5 만 바뀌었다
    c = H.half_criteria("인재육성")
    assert c[2] == TD_HALF2
    assert c[1] == "당면 성과에 머물렀지만, 구성원에게 필요한 교육이나 자료를 한 번 안내한 행동이 확인됨."
    assert c[3] == "본인이 다른 부서에 제안해 팀 밖 과정을 만들고 그 운영까지 맡음. 시범을 넘어 조직의 공식 제도로 정해져 퍼지면 4.0."
    # 'Lv.1 로 내리지 않는다' 한 줄은 인재육성에만 있다 — 다른 하위역량의 서술에는 넣지 않았다
    others = [ind["levels"][1] for cv in F.values() for k, ind in cv["indicators"].items() if k != "talent_development"]
    assert len(others) == 25 and not any("내리지 않는다" in t for t in others)


def test_p24c_talent_development_lines_reach_gate_and_deep_prompts(monkeypatch):
    """조립된 게이트 본문과 심층 분석 루브릭 블록에 인재육성의 새 줄이 그대로 보인다(스위치가 켜져 있든 꺼져 있든)."""
    from diag_project import llm_service as L
    from diag_project.services import level_gate as LG
    item = lambda sub, comp: {"sub_name": sub, "evidence": ["e"], "claimed_level": 2, "ref": LG.level_reference(comp, sub)}   # noqa: E731
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off = LG._build_gate_body([item("인재육성", "people_management"), item("권한위임", "people_management")])
    assert TD_LV1_LINE in off and TD_LV2_LINE in off and TD_LV2_EXAMPLE in off and off.count("내리지 않는다") == 1      # 인재육성 항목에만
    assert TD_HALF2 not in off                                                                                       # 중간 문장은 켜진 경로에서만
    monkeypatch.setenv("FM_HALF_LEVEL", "1")
    on = LG._build_gate_body([item("인재육성", "people_management")])
    assert TD_LV1_LINE in on and TD_LV2_LINE in on and f"  · Lv.2+: {TD_HALF2}" in on and "[Lv.3+ 는 팀 안 기준]" not in on
    rubric = L._build_rubric_block("people_management", ["권한위임", "인재육성"])
    seg = rubric[rubric.index("[인재육성]"):]
    assert TD_LV1_LINE in seg and TD_LV2_LINE in seg and TD_LV2_EXAMPLE.replace("\n", " ") in seg
    assert TD_LV1_LINE not in rubric[:rubric.index("[인재육성]")]


# ── 9. 디지털 활용 능력 ────────────────────────────────────────────────────────────
DL_LV3 = "디지털 도구를 도입해 팀의 일하는 방식을 바꾸고 정착시킴(팀이 함께 쓰고, 회의·점검이 그 도구로 돌아감)."
DL_HALF3 = "도구를 도입해 팀의 일하는 방식을 바꾸고 정착시켰고, 그에 더해 도구 간 연계나 반복 업무 자동화를 본인이 만들어 씀."


def test_p24c_digital_literacy_criteria():
    dl = F["work_management"]["indicators"]["digital_literacy"]
    assert dl["levels"][3] == DL_LV3
    assert dl["examples"][3] == "・ 새 도구를 도입해 팀이 함께 쓰게 함\n・ 회의와 업무 점검을 그 도구로 진행함"
    # Lv.2·Lv.4 는 그대로
    assert dl["levels"][2] == "업무 목적에 따라 다양한 도구를 활용하고 결과를 공유함." and dl["levels"][4] == "디지털 역량을 팀과 조직에 전파하고 체계화함."
    assert dl["examples"][2] == "・ 노션, 구글 드라이브 등을 활용한 공동 작업 수행\n・ 회의록, 피드백을 문서화하여 공유"
    c = H.half_criteria("디지털 활용 능력")
    assert c[3] == DL_HALF3 and "다른 부서" not in c[3]
    assert H.level4_criterion("디지털 활용 능력") == "본인이 만든 자동화·도구 활용 방식이 조직의 공식 업무 기준으로 정해져 여러 부서로 퍼짐."
    # 3.5 만 팀 안에서 본다 — 범위 내 최선형이 아니다(4.0 은 규칙 9)
    assert H.HALF3_IN_TEAM_SUBS == frozenset({"디지털 활용 능력"}) and H.half3_in_team("디지털 활용 능력") and not H.half3_in_team("인재육성")
    assert not H.is_best_in_scope("디지털 활용 능력") and not (H.HALF3_IN_TEAM_SUBS & H.BEST_IN_SCOPE_SUBS)


def _run_gate(monkeypatch, results, *, comp, sub, claimed, texts):
    from diag_project.services import analysis_cache as AC, level_gate as LG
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


def test_p24c_digital_half3_mark_needs_no_outside_target(monkeypatch):
    """디지털 활용 능력의 Lv.3 + 표시는 팀 밖 대상 없이 남는다. 다른 (가) 하위역량은 종전대로 버린다. Lv.4 는 디지털도 규칙 9(팀 밖 범위 검증) 그대로."""
    from diag_project.services import level_gate as LG
    monkeypatch.setenv("FM_HALF_LEVEL", "1")
    mark = [{"idx": 1, "supported_level": 3, "category": "구체행동", "reason": "도구를 들여 팀이 함께 쓰고 연결을 직접 만듦",
             "upper_partial": True, "upper_quote": Q_AUTOMATION, "upper_target": ""}]
    v, calls = _run_gate(monkeypatch, mark, comp="work_management", sub="디지털 활용 능력", claimed=3, texts=[Q_AUTOMATION])
    assert v["verified_level"] == 3 and v["upper_partial"] is True and v["upper_quote"] == Q_AUTOMATION and "upper_target" not in v
    body = calls[0][0]
    assert H.HALF3_IN_TEAM_NOTE in body and f"  · Lv.3+: {DL_HALF3}" in body and DL_LV3 in body and "[범위 내 최선형]" not in body
    # 같은 꼴의 표시 — 다른 (가) 하위역량에서는 팀 밖 대상이 없어 버린다
    v2, calls2 = _run_gate(monkeypatch, mark, comp="work_management", sub="업무 개선 관리(표준화)", claimed=3, texts=[Q_AUTOMATION])
    assert v2["verified_level"] == 3 and v2["upper_partial"] is False and v2["upper_rejected"] == "scope"
    assert "[Lv.3+ 는 팀 안 기준]" not in calls2[0][0]
    # Lv.4 — 사유에 팀 밖 대상이 없으면 디지털도 Lv.3 (범위 내 최선형의 '기간·주기·기록' 확인으로 넘어가지 않는다)
    lv4 = [{"idx": 1, "supported_level": 4, "category": "구체행동", "reason": "팀 전체가 그 도구로 일함", "upper_partial": False, "upper_quote": ""}]
    v3, _ = _run_gate(monkeypatch, lv4, comp="work_management", sub="디지털 활용 능력", claimed=4, texts=[Q_AUTOMATION])
    assert v3["verified_level"] == 3 and v3.get("scope_fix") is True
    # 스위치가 꺼져 있으면 그 줄도 중간 문장도 싣지 않는다 — Lv.3 서술은 새 문장
    monkeypatch.delenv("FM_HALF_LEVEL")
    off = LG._build_gate_body([{"sub_name": "디지털 활용 능력", "evidence": ["e"], "claimed_level": 3,
                                "ref": LG.level_reference("work_management", "디지털 활용 능력")}])
    assert "[Lv.3+ 는 팀 안 기준]" not in off and DL_HALF3 not in off and DL_LV3 in off


def test_p24c_digital_lv3_reaches_deep_prompt():
    from diag_project import llm_service as L
    rubric = L._build_rubric_block("work_management", ["디지털 활용 능력"])
    assert DL_LV3 in rubric and "새 도구를 도입해 팀이 함께 쓰게 함" in rubric and "Zapier" not in rubric


# ── 캐시 버전 · 문서 ───────────────────────────────────────────────────────────────
def test_p24c_cache_versions_bumped_and_gemini_keys_kept(monkeypatch):
    """기준 글은 캐시 열쇠에 들어가지 않는다 — claude 심층·게이트 버전과 중간 단계 버전을 올렸다. gemini 열쇠 성분은 그대로."""
    from diag_project import llm_service as L
    from diag_project.services import level_gate as LG
    assert L._DEEP_PROMPT_VERSION_CLAUDE == "2026-12-07.v7-talent-digital-criteria"
    assert LG.GATE_PROMPT_VERSION_CLAUDE == "2026-12-07.v4-criteria" and LG.HALF_PROMPT_VERSION == "2026-12-09.half-v7"
    assert L._ANALYSIS_PROMPT_VERSION == "2026-08-20.v2-e2a" and LG.GATE_PROMPT_VERSION == "2026-11-06.v4-scope"
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    off = LG._cache_key("people_management", "인재육성", ["e"], 2, "claude")
    assert LG.GATE_PROMPT_VERSION_CLAUDE in off and LG.HALF_PROMPT_VERSION not in off
    assert LG.GATE_PROMPT_VERSION_CLAUDE not in LG._cache_key("people_management", "인재육성", ["e"], 2, "gemini")
    monkeypatch.setenv("FM_HALF_LEVEL", "1")
    assert LG.HALF_PROMPT_VERSION in LG._cache_key("people_management", "인재육성", ["e"], 2, "claude")
    assert LG.HALF_PROMPT_VERSION in LG._cache_key("people_management", "인재육성", ["e"], 2, "gemini")


def test_p24c_criteria_doc_matches_code():
    """docs/half_level_criteria_2026-12.md 는 코드에서 뽑은 그대로다(tools/make_half_level_doc.py --check 와 같은 대조)."""
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("make_half_level_doc_p24c", root / "tools" / "make_half_level_doc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    text = mod.build()
    assert (root / "docs" / "half_level_criteria_2026-12.md").read_text(encoding="utf-8") == text
    for line in (TD_HALF2, DL_HALF3, TD_LV1_LINE, TD_LV2_LINE, DL_LV3, "| 디지털 활용 능력 | (가) 확산 · 3.5 는 팀 안 |"):
        assert line in text, line
    assert "한 사람의 육성 계획을 세운 행동과 실무 과제와 이은 행동 가운데 하나만" not in text
    assert "자동화가 팀에 자리 잡았고, 본인이 다른 부서에 넓힌 뒤에도" not in text


@pytest.mark.parametrize("sub", ["인재육성", "디지털 활용 능력"])
def test_p24c_changed_subs_keep_three_half_sentences(sub):
    assert set(H.half_criteria(sub)) == {1, 2, 3} and all(H.half_criteria(sub).values())
