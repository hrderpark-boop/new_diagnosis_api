"""(2026-12-10 P26-1 수정) 하위역량 5점 척도 — 모두 스위치 FM_SCALE5=1 뒤.
기준 표 26 × 1.0~5.0 과 유형 · 문서-코드 글자 일치 · 게이트 지시문(규칙 6·9~13)과 본문 · Lv.4 이상의 인용·대상 낱말 확인 · 사이 표시(1.5~4.5) ·
판정기 루브릭·캐시 열쇠 · 원장 상한 5 · 병합 · 영역 점수 = 하위역량 평균(가점 미가산) · 척도 표시와 조회 때 재계산 건너뛰기.
스위치가 꺼져 있으면 지시문·출력 틀·캐시 열쇠·점수가 종전과 같다."""
import asyncio
import json

# 리더 발화 — 프롬프트 예시와 겹치지 않게 지은 것
Q_TEAM = "그 뒤로는 분기 첫 주마다 팀원들이 그 점검표로 먼저 적어 오고 있습니다."
Q_OUT = "물류지원실에서도 그 점검표를 받아 가서 자기네 마감에 쓰고 있다고 들었습니다."
Q_OFFICIAL = "올해부터는 생산본부 규정으로 정해져서 네 개 공장이 모두 그 점검표로 마감합니다."
Q_MADE = "제가 마감 점검표를 새로 짜서 지난달 마감에 한 번 써 봤습니다."
Q_HABIT = "그 뒤로 격주 목요일마다 제 판단을 되짚는 메모를 남기고 있고, 열일곱 달째 이어 오고 있습니다."
Q_ONCE = "그때 선배에게 제 말버릇을 물어보고 회의에서 말하는 차례를 바꿨습니다."


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


def _off(monkeypatch):
    monkeypatch.delenv("FM_SCALE5", raising=False)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


def _gate_llm(results, calls):
    async def llm(prompt, system=None, episodes=None):
        calls.append((prompt, system))
        return json.dumps({"results": results}, ensure_ascii=False)
    return llm


def _run_gate(monkeypatch, results, *, comp="performance_management", sub="문제해결", claimed=5, texts=(Q_TEAM,), own=None):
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


def _res(level, **kw):
    base = {"idx": 1, "supported_level": level, "category": "구체행동", "reason": "사유", "upper_partial": False,
            "upper_quote": "", "upper_target": "", "level_quote": "", "level_target": ""}
    base.update(kw)
    return [base]


# ── 1. 기준 표 ──────────────────────────────────────────────────────────────────────────────
def test_p26_criteria_table_26_by_9_and_types():
    from diag_project.data import scale5 as S
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    names = [ind["name"] for ck, cv in F.items() if ck != "supplementary" for ind in cv["indicators"].values()]
    assert len(names) == 26 and list(S.CRITERIA) == names and set(S.SUB_TYPES) == set(names)
    for sub, rows in S.CRITERIA.items():
        assert tuple(rows) == S.LEVELS and all(isinstance(v, str) and len(v) >= 8 for v in rows.values()), sub
        assert "노력" not in "".join(rows.values()), sub                      # '노력함'은 판정 낱말로 쓰지 않는다
    counts = {t: sum(1 for v in S.SUB_TYPES.values() if v == t) for t in S.TYPE_LABELS}
    assert counts == {"spread": 14, "repeat3": 2, "best": 3, "self": 3, "defn": 2, "exec": 1, "digital": 1}
    assert {s for s, t in S.SUB_TYPES.items() if t == "self"} == {"자기인식", "회복탄력성", "중심성"}
    assert {s for s, t in S.SUB_TYPES.items() if t == "best"} == {"신뢰형성", "동기부여", "공감(감성지능)"}
    assert {s for s, t in S.SUB_TYPES.items() if t == "repeat3"} == {"코칭 및 피드백", "의사소통"}


def test_p26_criteria_follow_the_common_frame():
    """1.0 = 정의서 Lv.1 · 4.0 = 정의서 Lv.3(종전 3.0 문장 글자 그대로 — 코칭·의사소통과 그 역량 안에서 최선·자기 범위 안은 따로) · 비전·전략 5.0 = 정의서 Lv.4."""
    from diag_project.data import scale5 as S
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    ind = {i["name"]: i for ck, cv in F.items() if ck != "supplementary" for i in cv["indicators"].values()}
    for sub, rows in S.CRITERIA.items():
        t = S.SUB_TYPES[sub]
        assert rows["1.0"] == ind[sub]["levels"][1].rstrip("."), sub
        if t in ("spread", "defn", "exec", "digital") and sub != "변화관리(변화지향)":      # (P26-3) 변화관리 4.0 은 받아들임 조건을 더한 문장
            assert rows["4.0"] == ind[sub]["levels"][3].rstrip("."), sub
        if t == "defn":
            assert rows["5.0"] == ind[sub]["levels"][4].rstrip("."), sub
        if t != "self":
            assert "되풀이해" in rows["2.5"] and "발화에 없음" in rows["2.5"], sub
        if t in ("spread", "repeat3", "defn", "digital"):                      # (P26-2) 3.0 = 직접 만듦 · 3.5 의 뒤 문장
            assert "직접" in rows["3.0"], sub
            assert rows["3.5"].endswith("는 발화에 없음") and "계속 따르" not in rows["3.5"], sub
        if t in ("spread", "repeat3") and sub != "변화관리(변화지향)":             # (P26-3) 변화관리 4.5 는 '변화의 대상이 팀 밖'
            assert "팀 밖으로 나감" in rows["4.5"] and "그치면 4.0" in rows["4.5"], sub
    for sub in ("코칭 및 피드백", "의사소통"):                                  # (P26-4) 3.0 = 그 행동 한 번 또는 기준 수립, 3.5 = 반복
        assert "한 번(한 사람·한 건) 확인됨" in S.CRITERIA[sub]["3.0"] and "반복(여러 번 또는 여러 상대)" in S.CRITERIA[sub]["3.5"]
        assert "팀의 방식으로 자리 잡음" in S.CRITERIA[sub]["4.0"]
    assert S.CRITERIA["자기인식"]["3.0"] == ind["자기인식"]["levels"][3].rstrip(".")      # 자기관리 셋은 종전 문장 그대로


def test_p26_doc_matches_code():
    """문서(docs/criteria_5scale_2026-12.md)는 코드에서 나온다 — 글자가 같아야 한다."""
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("make_scale5_doc", root / "tools" / "make_scale5_doc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    text = mod.build()
    assert (root / "docs" / "criteria_5scale_2026-12.md").read_text(encoding="utf-8") == text
    from diag_project.data import scale5 as S
    assert all(f"| {k} | {v} |" in text for rows in S.CRITERIA.values() for k, v in rows.items())
    assert text.count("\n### ") == 26


# ── 2. 스위치가 꺼져 있으면 종전 그대로 ───────────────────────────────────────────────────────────
def test_p26_off_path_is_unchanged(monkeypatch):
    from diag_project import llm_schemas as SC, llm_service as L
    from diag_project.services import level_gate as LG, scoring as S
    _off(monkeypatch)
    assert LG.gate_system() == LG.GATE_SYSTEM and LG._half_parts() == () and L._scale5_key_parts() == ()
    assert "9. (Lv.4 범위)" in LG.GATE_SYSTEM and "6. (설계 = Lv.3)" in LG.GATE_SYSTEM
    ref = LG.level_reference("performance_management", "문제해결")
    body = LG._build_gate_body([{"sub_name": "문제해결", "evidence": [Q_MADE], "claimed_level": 3, "ref": ref}])
    assert "[레벨 기준 서술]" in body and "[수준 기준]" not in body and '"supported_level": <0~4>' in body and "level_quote" not in body
    assert set(SC.level_gate_schema()["properties"]["results"]["items"]["properties"]) == {"idx", "supported_level", "category", "reason"}
    rub = L._build_rubric_block("performance_management", ["문제해결"])
    assert L.LV3_DESIGN_RULE in rub and "Lv.5" not in rub
    assert S.sub_level_max() == 4 and not S.marks_on()
    assert S.competency_final_score(3.0, star_bonus=0.3) == 3.3
    assert S.level_label(4) == "Lv.4 조직 확산" and S.level_label(3) == "Lv.3 관리·설계"
    monkeypatch.setenv("FM_HALF_LEVEL", "1")                                # 중간 점수 경로도 그대로
    assert LG.gate_system() == LG.GATE_SYSTEM_HALF and LG._half_parts() == (LG.HALF_PROMPT_VERSION,)
    assert S.sub_level_max() == 4 and S.marks_on() and S.competency_final_score(3.0, star_bonus=0.3) == 3.3


def test_p26_cache_keys_split_only_when_on(monkeypatch):
    from diag_project import llm_service as L
    from diag_project.services import level_gate as LG
    _off(monkeypatch)
    k_off = LG._cache_key("performance_management", "문제해결", ["e"], 3)
    p_off = LG._persist_key("performance_management", "문제해결", ["e"], 3)
    d_off = L._deep_cache_keys("performance_management", "u", "t", ["문제해결"], 0)
    _on(monkeypatch)
    k_on = LG._cache_key("performance_management", "문제해결", ["e"], 3)
    assert k_on[:len(k_off)] == k_off and len(k_on) == len(k_off) + 1 and k_on[-1].startswith("s5:")
    assert LG._persist_key("performance_management", "문제해결", ["e"], 3) != p_off
    assert L._deep_cache_keys("performance_management", "u", "t", ["문제해결"], 0) != d_off
    monkeypatch.setenv("FM_HALF_LEVEL", "1")                                # 둘 다 켜져 있으면 5점 척도가 앞선다
    assert LG._cache_key("performance_management", "문제해결", ["e"], 3) == k_on and LG.gate_system() == LG.GATE_SYSTEM_S5


# ── 3. 게이트 지시문과 본문 ────────────────────────────────────────────────────────────────────
def test_p26_gate_system_rules(monkeypatch):
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    s = LG.gate_system()
    cut = LG.GATE_SYSTEM.index("6. (설계 = Lv.3)")
    assert s[:cut] == LG.GATE_SYSTEM[:cut]                                   # 규칙 1~5 는 글자 그대로
    seg78 = LG.GATE_SYSTEM[LG.GATE_SYSTEM.index("7. (사례 단위 판정)"):LG.GATE_SYSTEM.index("9. (Lv.4 범위)")]
    assert seg78 in s                                                        # 규칙 7·8 도 글자 그대로
    assert "6. (설계 = Lv.3)" not in s and "9. (Lv.4 범위)" not in s
    for head in ("6. (다섯 수준의 뜻)", "9. (Lv.5 범위)", "10. (사이 표시)", "11. (팀 밖 근거의 출발)", "12. (유형)", "13. (Lv.4 이상의 인용)"):
        assert head in s, head
    # 규칙 6 — 리더가 기준·절차를 제안해 팀의 방식이 된 것은 Lv.4 의 충분조건
    r6 = s[s.index("6. (다섯 수준의 뜻)"):s.index("7. (사례 단위 판정)")]
    assert "직접 제안해 팀이 채택" in r6 and "Lv.4 로 충분하다" in r6 and "한 번이어도 된다" in r6
    assert "'노력했다'는 판정 낱말로 쓰지 않는다" in r6
    r9 = s[s.index("9. (Lv.5 범위)"):s.index("10. (사이 표시)")]
    assert "세 부서 이상 또는 전사" in r9 and "Lv.4 가 상한" in r9
    r10 = s[s.index("10. (사이 표시)"):s.index("11. (팀 밖 근거의 출발)")]
    assert "넓힌 뒤의 운영을 리더 본인이 맡았는지는 따지지 않는다" in r10 and "결과를 알리거나 자료를 전달한 데서 그치면 표시하지 않는다" in r10
    assert "Lv.5 와 0 에는 붙이지 않는다" in r10
    r11 = s[s.index("11. (팀 밖 근거의 출발)"):s.index("12. (유형)")]
    assert "리더 본인의 행동(제안·설계)" in r11 and "팀 안에서 확인되는 근거로만" in r11
    r12 = s[s.index("12. (유형)"):s.index("13. (Lv.4 이상의 인용)")]
    assert all(f"· {n}:" in r12 for n in LG.S5_TYPE_NOTE.values())           # [유형] 줄의 이름과 규칙 12 의 이름이 같다


def test_p26_gate_body_has_nine_sentences_and_type(monkeypatch):
    from diag_project.data import scale5 as S
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    items = [{"sub_name": "문제해결", "evidence": [Q_MADE], "claimed_level": 4, "ref": LG.level_reference("performance_management", "문제해결")},
             {"sub_name": "자기인식", "evidence": [Q_HABIT], "claimed_level": 4, "ref": LG.level_reference("self_management", "자기인식")}]
    body = LG._build_gate_body(items)
    b1, b2 = body.split("\n\n[2] ")
    for k, lab in LG._S5_ROWS:
        assert f"  · {lab}: {S.CRITERIA['문제해결'][k]}" in b1 and f"  · {lab}: {S.CRITERIA['자기인식'][k]}" in b2
    assert "[유형]" not in b1 and "[유형] 자기 범위 안\n" in b2                 # 확산형은 [유형] 줄이 없다
    assert "[행동 예시 — Lv.1·Lv.2]" in b1 and "  · Lv.3:" in b1 and "Lv.3 행동 예시" not in b1
    assert '"supported_level": <0~5 정수>' in body and '"level_quote"' in body and '"level_target"' in body and '"upper_target"' in body
    from diag_project import llm_schemas as SC
    props = SC.level_gate_schema(scale5=True)["properties"]["results"]["items"]["properties"]
    assert {"upper_partial", "upper_quote", "upper_target", "level_quote", "level_target"} <= set(props)
    SC.assert_claude_compatible(SC.level_gate_schema(scale5=True))


# ── 4. Lv.4 이상의 코드 확인 ────────────────────────────────────────────────────────────────────
def test_p26_level4_needs_verbatim_quote(monkeypatch):
    _on(monkeypatch)
    v, calls = _run_gate(monkeypatch, _res(4, level_quote=Q_TEAM), claimed=4)
    assert v["verified_level"] == 4 and v["level_quote"] == Q_TEAM and not v.get("level_fix")
    assert calls[0][1].startswith("당신은 BEI") and "6. (다섯 수준의 뜻)" in calls[0][1]
    v, _ = _run_gate(monkeypatch, _res(4, level_quote="팀원들이 매번 스스로 점검표를 채웁니다."), claimed=4)      # 원문에 없는 문장
    assert v["verified_level"] == 3 and v["level_fix"] is True and v["level_rejected"] == "verbatim" and v["upper_partial"] is False
    v, _ = _run_gate(monkeypatch, _res(4), claimed=4)                                                       # 인용을 적지 않음
    assert v["verified_level"] == 3 and v["level_rejected"] == "verbatim"
    other = [{"id": "e2", "chapter": "performance_management", "leader_texts": [Q_MADE], "text": Q_MADE}]
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_TEAM), claimed=4, own=other)                        # (P26-4) 같은 영역의 다른 사례 발화 — 수준 인용은 인정
    assert v["verified_level"] == 4 and v["level_quote"] == Q_TEAM and not v.get("level_fix")
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_TEAM), claimed=3)                                   # 주장 수준보다 올리지 않는다
    assert v["verified_level"] == 3 and "level_quote" not in v


def test_p26_level5_needs_outside_target(monkeypatch):
    _on(monkeypatch)
    texts = (Q_TEAM, Q_OFFICIAL)
    v, _ = _run_gate(monkeypatch, _res(5, level_quote=Q_OFFICIAL, level_target="네 개 공장"), texts=texts)
    assert v["verified_level"] == 5 and v["level_target"] == "네 개 공장" and v["level_quote"] == Q_OFFICIAL
    v, _ = _run_gate(monkeypatch, _res(5, level_quote=Q_TEAM, level_target="팀원들"), texts=texts)             # 리더 자신의 팀
    assert v["verified_level"] == 4 and v["level_rejected"] == "scope" and v["level_fix"] is True
    v, _ = _run_gate(monkeypatch, _res(5, level_quote=Q_OFFICIAL, level_target="전 계열사"), texts=texts)      # 인용에 없는 낱말
    assert v["verified_level"] == 4 and v["level_rejected"] == "scope"
    v, _ = _run_gate(monkeypatch, _res(5, level_quote=Q_OFFICIAL, level_target="네 개 공장"), texts=texts, claimed=4)
    assert v["verified_level"] == 4                                                                          # 주장 4 → 4 까지만
    # 정의서 기준(비전)은 Lv.5 에 팀 밖 대상 낱말을 요구하지 않는다
    v, _ = _run_gate(monkeypatch, _res(5, level_quote=Q_TEAM), comp="organization_management", sub="비전 제시 및 공유")
    assert v["verified_level"] == 5 and "level_target" not in v


def test_p26_own_scope_types_need_period_or_record(monkeypatch):
    """자기 범위 안·그 역량 안에서 최선의 Lv.4·Lv.5 — 팀 밖 대상은 보지 않고 리더 발화의 기간·주기·기록을 본다."""
    _on(monkeypatch)
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_HABIT), comp="self_management", sub="자기인식", claimed=4, texts=(Q_HABIT,))
    assert v["verified_level"] == 4
    v, _ = _run_gate(monkeypatch, _res(5, level_quote=Q_HABIT), comp="self_management", sub="자기인식", texts=(Q_HABIT,))
    assert v["verified_level"] == 5 and "level_target" not in v
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_ONCE), comp="self_management", sub="자기인식", claimed=4, texts=(Q_ONCE,))
    assert v["verified_level"] == 3 and v["level_rejected"] == "cycle" and v["upper_partial"] is True      # (P26-4) 주기 + 기록·기간이 없으면 3.5
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_ONCE), comp="people_management", sub="신뢰형성", claimed=4, texts=(Q_ONCE,))
    assert v["verified_level"] == 3 and v["level_rejected"] == "concrete"
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_HABIT), comp="people_management", sub="신뢰형성", claimed=4, texts=(Q_HABIT,))
    assert v["verified_level"] == 4


# ── 5. 사이 표시 ────────────────────────────────────────────────────────────────────────────
def test_p26_marks_on_levels_1_to_4(monkeypatch):
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    texts = (Q_MADE, Q_TEAM, Q_OUT)
    # 3.5 — 팀 밖 대상은 보지 않는다
    v, _ = _run_gate(monkeypatch, _res(3, upper_partial=True, upper_quote=Q_MADE), texts=texts)
    assert v["verified_level"] == 3 and v["upper_partial"] is True and LG.vote_value(v) == 3.5
    # 4.5 — 확산형은 팀 밖 대상 낱말이 인용에 있어야 한다
    ok = _res(4, level_quote=Q_TEAM, upper_partial=True, upper_quote=Q_OUT, upper_target="물류지원실")
    v, _ = _run_gate(monkeypatch, ok, texts=texts)
    assert v["verified_level"] == 4 and v["upper_partial"] is True and v["upper_target"] == "물류지원실" and LG.vote_value(v) == 4.5
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_TEAM, upper_partial=True, upper_quote=Q_TEAM, upper_target="팀원들"), texts=texts)
    assert v["verified_level"] == 4 and v["upper_partial"] is False and v["upper_rejected"] == "scope"
    # Lv.5 에는 붙지 않는다
    v, _ = _run_gate(monkeypatch, _res(5, level_quote=Q_OFFICIAL, level_target="네 개 공장", upper_partial=True, upper_quote=Q_OUT),
                     texts=texts + (Q_OFFICIAL,))
    assert v["verified_level"] == 5 and v["upper_partial"] is False and v["upper_rejected"] == "level"
    # 수준이 코드 확인으로 바뀌면 표시를 버린다
    v, _ = _run_gate(monkeypatch, _res(4, level_quote="없는 문장을 지어 적었습니다.", upper_partial=True, upper_quote=Q_OUT, upper_target="물류지원실"), texts=texts)
    assert v["verified_level"] == 3 and v["upper_partial"] is False and v["upper_rejected"] == "level"
    # 디지털·정의서 기준·자기 범위 안의 4.5 는 팀 밖 대상 낱말을 요구하지 않는다
    for comp, sub in (("work_management", "디지털 활용 능력"), ("organization_management", "비전 제시 및 공유")):
        v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_TEAM, upper_partial=True, upper_quote=Q_MADE), comp=comp, sub=sub, texts=texts)
        assert v["verified_level"] == 4 and v["upper_partial"] is True, sub
    assert LG.S5_MARK4_OUTSIDE == {"spread", "repeat3", "exec"} and LG.S5_LV5_OUTSIDE == {"spread", "repeat3", "exec", "digital"}


def test_p26_half_mark_default_top_is_unchanged():
    """half_mark 의 기본 상한(4)은 종전과 같다 — Lv.4 에는 붙지 않고 Lv.3 + 표시에 팀 밖 대상을 본다."""
    from diag_project.services import level_gate as LG
    raw = {"upper_partial": True, "upper_quote": Q_OUT, "upper_target": "물류지원실"}
    assert LG.half_mark(raw, 4, False, [Q_OUT])["upper_rejected"] == "level"
    assert LG.half_mark(raw, 3, False, [Q_OUT])["upper_partial"] is True
    assert LG.half_mark({**raw, "upper_quote": Q_TEAM, "upper_target": "팀원들"}, 3, False, [Q_TEAM])["upper_rejected"] == "scope"
    assert LG.half_mark(raw, 4, False, [Q_OUT], top=5)["upper_partial"] is True
    assert LG.half_mark(raw, 5, False, [Q_OUT], top=5)["upper_rejected"] == "level"


def test_p26_concession_fix_reads_upper_level_talk(monkeypatch):
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    # 윗 단계에 못 미치는 까닭을 적은 문장은 준 수준의 결락이 아니다
    assert LG.concession_fix(3, "기준을 직접 만들어 적용했다. 팀원들이 계속 따르고 있다는 내용은 없지만 설명은 했다.", "문제해결")[0] == 3
    assert LG.concession_fix(4, "팀의 방식으로 자리 잡았다. 다른 부서가 쓴다는 내용은 없지만 팀 안에서는 이어진다.", "문제해결")[0] == 4
    assert LG.concession_fix(2, "점검을 했다. 직접 만든 기준·방식은 없지만 되풀이해 하고 있다.", "문제해결")[0] == 2
    # 준 수준 자체의 결락은 한 단계 내린다
    assert LG.concession_fix(4, "절차를 만들었다. 팀에 자리 잡았다는 내용은 없지만 설명은 했다.", "문제해결") [0] == 3
    assert LG.concession_fix(3, "점검을 했다. 직접 만든 기준·방식은 없지만 꾸준히 했다.", "문제해결")[0] == 2
    # 반복 또는 기준 수립 — 둘 가운데 하나만 있어도 Lv.3
    assert LG.concession_fix(3, "코칭의 틀을 만들어 적용했다. 반복해서 했다는 내용은 없지만 한 번 적용했다.", "코칭 및 피드백")[0] == 3
    _off(monkeypatch)                                                        # 꺼진 경로는 종전 판별 그대로
    assert LG.concession_fix(3, "기준을 만들었다. 팀원들이 계속 따르고 있다는 내용은 없지만 설명은 했다.", "문제해결")[0] == 2


# ── 6. 판정기 루브릭 ───────────────────────────────────────────────────────────────────────────
def test_p26_rubric_block_has_five_levels(monkeypatch):
    from diag_project import llm_service as L
    from diag_project.data import scale5 as S
    _on(monkeypatch)
    rub = L._build_rubric_block("self_management", ["자기인식", "중심성"])
    assert L.S5_LEVEL_RULE in rub and L.LV3_DESIGN_RULE not in rub and "[자기인식] [유형] 자기 범위 안" in rub
    assert all(f": {v}" in rub for v in S.CRITERIA["자기인식"].values())
    rub2 = L._build_rubric_block("performance_management", ["문제해결"])
    assert "[문제해결]\n" in rub2 and f"  · Lv.5: {S.CRITERIA['문제해결']['5.0']}" in rub2 and "Lv.1 행동 예시" in rub2
    svc = L.GeminiService.__new__(L.GeminiService)
    assert "1~5 정수" in svc._build_sub_scores_json_template(["문제해결"])
    _off(monkeypatch)
    assert "1~4 정수" in svc._build_sub_scores_json_template(["문제해결"])


# ── 7. 원장·병합·점수 ──────────────────────────────────────────────────────────────────────────
def test_p26_finalize_ledger_caps_at_five_and_skips_bonus(monkeypatch):
    from diag_project import llm_service as L
    svc = L.GeminiService.__new__(L.GeminiService)
    monkeypatch.setattr(svc, "_tag_cross_chapter_evidence", lambda ck, ev: list(ev), raising=False)

    def run():
        result = {"_parsed": {"문제해결": {"evidence": ["e"], "level": 5}, "실행력": {"evidence": ["f"], "level": 5}},
                  "_asked_list": ["문제해결", "실행력"], "_sub_indicators": ["문제해결", "실행력"],
                  "score_breakdown": {"star_depth_bonus": 0.4, "confidence_adj": 0.2}}
        gate = {"문제해결": {"verified_level": 4, "dropped": False, "pending": False, "upper_partial": True, "upper_quote": "q"},
                "실행력": {"verified_level": 5, "dropped": False, "pending": False, "upper_partial": True, "upper_quote": "q"}}
        svc._finalize_ledger(result, "performance_management", gate=gate)
        return result
    _on(monkeypatch)
    on = run()
    assert on["sub_scores"] == {"문제해결": 4.5, "실행력": 5.0}
    assert on["sub_ledger"]["문제해결"]["level"] == 4 and on["sub_ledger"]["실행력"]["upper_partial"] is False      # Lv.5 에는 붙지 않는다
    assert on["behavior_score"] == 4.75 and on["score"] == 4.8                                                   # 영역 = 하위역량 평균(가점 미가산)
    assert on["score_breakdown"]["scale"] == 5 and on["score_breakdown"]["star_depth_bonus"] == 0.4 and on["score_breakdown"]["final"] == 4.8
    _off(monkeypatch)
    off = run()
    assert off["sub_scores"] == {"문제해결": 4.0, "실행력": 4.0} and off["score"] == 4.4 and "scale" not in off["score_breakdown"]


def test_p26_merge_and_ledger_labels(monkeypatch):
    from diag_project.services import outer_merge as OM
    from diag_project.services.report_ledger import apply_unconfirmed_policy
    _on(monkeypatch)

    def _run(level, upper):
        row = {"asked": True, "measured": True, "level": level, "score": level + (0.5 if upper else 0.0), "evidence": ["e"],
               "status": "measured", "gate_status": "passed", "claimed_level": 5, "upper_partial": upper, "upper_quote": "q" if upper else None}
        return {"sub_ledger": {"신뢰형성": dict(row), "갈등관리": dict(row)}, "score_breakdown": {"star_depth_bonus": 0.5, "confidence_adj": 0.0},
                "level_gate": {s: {"verified_level": level, "reason": "사유", "category": "구체행동", "upper_partial": upper,
                                   "level_quote": "인용 문장입니다."} for s in ("신뢰형성", "갈등관리")}}
    merged = OM.merge_competency([_run(4, True), _run(4, True), None], "people_management", 3)
    assert merged["sub_scores"] == {"신뢰형성": 4.5, "갈등관리": 4.5} and merged["score"] == 4.5              # 가점 0.5 를 더하지 않는다
    assert merged["score_breakdown"]["scale"] == 5 and merged["score_breakdown"]["star_depth_bonus"] == 0.5
    assert merged["sub_ledger"]["갈등관리"]["gate_runs"][0]["level_quote"] == "인용 문장입니다."
    comps = {"people_management": merged}
    apply_unconfirmed_policy(comps, {})
    led = comps["people_management"]["sub_ledger"]
    assert led["갈등관리"]["level_label"] == "Lv.4 팀 정착" and led["신뢰형성"]["level_label"] == "Lv.4 체계적 실천"     # (P26-6) 이름표는 내림한 단계 — '+' 없음
    assert comps["people_management"]["score"] == 4.5 and comps["people_management"]["score_breakdown"]["scale"] == 5
    m5 = OM.merge_competency([_run(5, False), _run(5, False), None], "people_management", 3)
    c5 = {"people_management": m5}
    apply_unconfirmed_policy(c5, {})
    assert c5["people_management"]["sub_ledger"]["갈등관리"]["level_label"] == "Lv.5 조직 확산"
    assert c5["people_management"]["sub_ledger"]["신뢰형성"]["level_label"] == "Lv.5 긍정적 영향" and m5["score"] == 5.0


def test_p26_scoring_labels_and_final(monkeypatch):
    from diag_project.services import scoring as S
    _on(monkeypatch)
    assert S.scale5_on() and S.marks_on() and S.sub_level_max() == 5
    assert [S.level_label(n) for n in (1, 2, 3, 4, 5)] == ["Lv.1 인식", "Lv.2 수행", "Lv.3 기준 수립", "Lv.4 팀 정착", "Lv.5 조직 확산"]
    assert S.level_label(3, half=True) == "Lv.3 기준 수립" and S.level_label(5, half=True) == "Lv.5 조직 확산"            # (P26-6) 이름표는 내림한 단계 — '+' 없음
    assert S.level_label(4, sub_name="자기인식") == "Lv.4 체계적 실천" and S.level_label(5, sub_name="공감(감성지능)") == "Lv.5 긍정적 영향"
    assert S.level_label(4, sub_name="디지털 활용 능력") == "Lv.4 팀 정착"                                    # 디지털도 공통 이름표
    assert S.competency_final_score(3.26, star_bonus=0.5) == 3.3 and S.competency_final_score(None, star_bonus=0.5) is None
    assert S.competency_final_score(3.0, star_bonus=0.5, scale5=False) == 3.5                                 # 옛 식을 명시하면 스위치와 무관
    assert S.overall_score([4.5, 3.5, None]) == 4.0
    assert S.level_from_score(4.5) == 4 and S.level_from_score(5.0) == 4       # 추천 교육·관리자 집계가 쓰는 함수는 손대지 않았다(뒤 단계)


def test_p26_view_rescore_skips_scale5_reports(monkeypatch):
    """조회 때 가점 재계산 — 5점 척도 리포트(score_breakdown.scale == 5)는 저장값 그대로, 옛 리포트는 스위치와 무관하게 옛 식."""
    from diag_project.services.report_ledger import confidence_free_view, rescore_without_confidence
    new = {"a": {"score": 3.6, "behavior_score": 3.6, "score_breakdown": {"rubric_base": 3.6, "star_depth_bonus": 0.4, "confidence_adj": 0.1, "final": 3.6, "scale": 5}},
           "b": {"score": 4.2, "behavior_score": 4.2, "score_breakdown": {"rubric_base": 4.2, "star_depth_bonus": 0.5, "confidence_adj": 0.0, "final": 4.2, "scale": 5}}}
    old = {"a": {"score": 3.0, "behavior_score": 3.0, "score_breakdown": {"rubric_base": 3.0, "star_depth_bonus": 0.3, "confidence_adj": 0.2, "final": 3.5}}}
    import copy
    for env in (None, "1"):
        (monkeypatch.setenv("FM_SCALE5", env) if env else monkeypatch.delenv("FM_SCALE5", raising=False))
        d = copy.deepcopy(new)
        rs = rescore_without_confidence(d)
        assert rs["changed"] is False and rs["radar"] == {"a": 3.6, "b": 4.2} and d == new
        assert confidence_free_view(new, 3.9, {"a": 3.6, "b": 4.2})[1:] == (3.9, {"a": 3.6, "b": 4.2})
        o = copy.deepcopy(old)
        rs = rescore_without_confidence(o)
        assert rs["changed"] is True and o["a"]["score"] == 3.3 and rs["total_score"] == 3.3      # 옛 리포트: 3.0 + 가점 0.3


def test_p26_coverage_carries_scale(monkeypatch):
    import inspect
    from diag_project import llm_service as L
    src = inspect.getsource(L)
    assert '_cov["scale"] = 5' in src and 'elif _half_level_on():\n            _cov["half_level"] = True' in src


def test_p26_dialogue_haiku_path_does_not_read_the_switch():
    """(P26-9 로 고침) ③ 대화 단계 1단계부터 Sonnet 경로(사례 중간·마무리 턴)는 FM_SCALE5 를 본다. Haiku 경로는 고치지 않았다 — 스위치를 보지 않는다.
    종전 이름: test_p26_dialogue_and_course_modules_do_not_read_the_switch(대화 쪽 전체가 스위치를 보지 않는다는 확인이었다)."""
    import inspect
    from diag_project.services import coach_v2
    for fn in (coach_v2.build_system, coach_v2.build_user, coach_v2.render, coach_v2.level_block, coach_v2.tail_levels_block, coach_v2.spread_plan,
               coach_v2._plan_line, coach_v2.best_in_scope):
        src = inspect.getsource(fn)
        assert "scale5" not in src and "s5_on" not in src and "FM_SCALE5" not in src and "marks_on" not in src, fn.__name__
    assert "getenv(\"FM_SCALE5\")" not in inspect.getsource(coach_v2)      # 스위치는 scoring.scale5_on 한 곳으로만 읽는다(coach_v2.s5_on)


# ── (2026-12-10 P26-2) 판정 반영 — 기준 문장 s5-v2 와 규칙 6·9·10·12 ────────────────────────────────
def test_p26_2_criteria_v2_sentences():
    from diag_project.data import scale5 as S
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    ind = {i["name"]: i for ck, cv in F.items() if ck != "supplementary" for i in cv["indicators"].values()}
    C = S.CRITERIA
    assert S.SCALE5_VERSION.endswith("s5-v7") and S.PROVISIONAL_SUBS == frozenset()      # 전략적 사고는 정의서 기준으로 확정
    assert S.TEAM_FACING_SUBS == {"목표설정 및 공유", "권한위임", "코칭 및 피드백", "인재육성", "갈등관리", "팀워크 촉진(협업)", "업무분장"}
    tail = "팀이 그 방식을 받아들여 쓰게 됐는지는 발화에 없음"
    for sub, t in S.SUB_TYPES.items():
        assert "계속 따르" not in "".join(C[sub].values()), sub
        if sub == "코칭 및 피드백" or sub == "의사소통":                       # (P26-4) 두 역량의 2.5~3.5 는 따로
            continue
        if sub in S.TEAM_FACING_SUBS:                                          # 판정 2
            assert "한 사람 또는 한 건에 적용해 봄" in C[sub]["3.0"] and "팀원에게 넓히려는" not in C[sub]["3.0"], sub
            assert C[sub]["3.5"] == "직접 만든 기준·방식을 두 사람 이상 또는 두 번 이상 적용했거나, 팀에 기준으로 알림. 팀의 정해진 방식이 됐는지는 발화에 없음", sub
        elif t in ("spread", "repeat3", "defn") and sub != "변화관리(변화지향)":    # 판정 1·3 (변화관리 3.5 는 P26-3 에서 따로)
            assert C[sub]["3.5"].endswith(tail), sub
            assert ("시범 적용" in C[sub]["3.5"]) == (sub not in ("혁신적 사고", "업무 개선 관리(표준화)")), sub
    assert C["디지털 활용 능력"]["3.5"].endswith("팀이 그 도구를 받아들여 쓰게 됐는지는 발화에 없음") and "쓰기 시작한 것 포함" not in C["디지털 활용 능력"]["3.5"]
    # 판정 4 — 실행력 한 줄기
    assert C["실행력"]["2.5"] == "계획한 일을 되풀이해 추진하고 있으나 장애 상황에 대응한 사례는 발화에 없음"
    assert C["실행력"]["3.0"] == "장애가 생겼을 때 직접 대응했으나 목표를 그대로 달성하지는 못함"
    assert C["실행력"]["3.5"] == "장애를 치웠고, 일정이나 범위를 조정해 목표를 달성함"
    assert C["실행력"]["4.0"] == ind["실행력"]["levels"][3].rstrip(".")
    # 판정 5 — 신뢰형성·공감 3.0 은 종전 문장, 세 역량 3.5 는 되풀이 실천
    assert C["신뢰형성"]["3.0"] == ind["신뢰형성"]["levels"][3].rstrip(".")
    assert C["공감(감성지능)"]["3.0"].startswith(ind["공감(감성지능)"]["levels"][3].rstrip(".") + ", 또는 ")
    assert "직접 만들었고" in C["동기부여"]["3.0"]
    for sub in ("신뢰형성", "동기부여", "공감(감성지능)"):
        assert "되풀이해(여러 번 또는 여러 사람에게) 실천하고 있으나 주기·기록은 드러나지 않음" in C[sub]["3.5"], sub
    # 판정 6 — 자리를 잃었던 옛 문장은 3.0 의 '또는' 조건
    for sub, frag in (("성과지표 관리(KPI)", "또는 미달 원인을 따져 고친 행동"), ("문제해결", "또는 실행 후 결과를 점검한 행동"),
                      ("권한위임", "또는 결정 권한과 책임까지 넘겼지만 성장을 위한 과업 선정이나 끝난 뒤 피드백은 확인되지 않음"),
                      ("공감(감성지능)", "안부를 이어 간 행동이나 일을 조정해 준 행동"),
                      ("인재육성", "맡기면서 무엇을 해내야 하는지 기대를 구체적으로 설명한 행동이 확인됨")):
        assert frag in C[sub]["3.0"], sub
    # 판정 7 — 신뢰형성 5.0 · 자기인식 3.5·4.0
    assert "팀 안팎" not in C["신뢰형성"]["5.0"] and "여러 사람과의 관계가 달라진 것" in C["신뢰형성"]["5.0"]
    assert "자기 점검이나 배울 목표 정하기" in C["자기인식"]["4.0"]                    # (P26-4) 자기관리 셋 3.5~5.0 은 test_p26_4 에서


def test_p26_2_gate_rules_level4_and_cap(monkeypatch):
    """규칙 6 — Lv.4 는 팀이 받아들여 쓰게 된 것이면 충분(기간·'계속' 불요) · 규칙 9 의 팀 안 상한은 Lv.5 이야기이고 유형 예외가 적혀 있다."""
    from diag_project import llm_service as L
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    g = LG.gate_system()
    assert "팀이 그 방식을 받아들여 쓰게 됐다는 내용이 리더 발화에 있으면 충분하다" in g and "증거는 요구하지 않는다" in g
    assert "팀원들이 계속" not in g and "계속 따르" not in g
    assert "이 상한은 Lv.5 를 두고 하는 말이다" in g and "규칙 9 의 상한은 이 표시를 막지 않는다" in g
    assert "'여러 사람'은 3명 이상 또는 팀 전체" in g and "두 사람 이상 또는 두 번 이상 적용했거나 팀에 기준으로 알린 것" in g
    assert "Lv.3 에 기준 수립을, Lv.4 에 팀 정착을 요구하지 않는다" in g
    assert "받아들여 쓰게 됐다는 내용이 발화에 있으면 충분하다" in L.S5_LEVEL_RULE
    assert LG.S5_GATE_VERSION.endswith("gate-v7") and L.S5_DEEP_VERSION.endswith("deep-v6")      # (P26-6) 자기관리 영역의 강점·개선 문장 틀


def test_p26_2_team_cap_does_not_block_in_team_marks_or_own_scope_top(monkeypatch):
    """(판정 8) 코드 — 비전·디지털의 4.5(팀 안 조건)와 자기관리·최선형의 4.5·5.0 은 팀 밖 대상 낱말 없이 통과한다. 확산형은 종전대로 본다."""
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    q = "분기마다 팀원들과 방향을 다시 맞추는 자리를 열고 기록해 두었습니다."
    mark = {"upper_partial": True, "upper_quote": q, "upper_target": ""}
    for sub in ("비전 제시 및 공유", "전략적 사고", "디지털 활용 능력", "자기인식", "신뢰형성"):
        got = LG.half_mark(mark, 4, False, [q], best_in_scope=LG.s5_type(sub) not in LG.S5_MARK4_OUTSIDE, top=5)
        assert got["upper_partial"] is True, sub
    got = LG.half_mark(mark, 4, False, [q], best_in_scope=LG.s5_type("문제해결") not in LG.S5_MARK4_OUTSIDE, top=5)
    assert got["upper_rejected"] == "scope"
    for sub in ("비전 제시 및 공유", "자기인식", "회복탄력성", "중심성", "신뢰형성", "동기부여", "공감(감성지능)"):
        v, fixed, _n, extra = LG.s5_level_check({"level_quote": q, "level_target": ""}, 5, sub, [q])
        assert (v, fixed) == (5, False) and extra["level_quote"], sub
    assert LG.s5_level_check({"level_quote": q, "level_target": ""}, 5, "문제해결", [q])[0] == 4


def test_p26_2_concession_fix_new_upper_words(monkeypatch):
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    assert LG.concession_fix(3, "기준을 직접 만들어 설명했다. 팀이 그 방식을 받아들여 쓰게 됐다는 내용은 없지만 설명은 했다.", "문제해결")[0] == 3
    assert LG.concession_fix(3, "틀을 만들어 한 건에 적용했다. 두 사람 이상에게 적용했다는 내용은 없지만 한 건에는 썼다.", "권한위임")[0] == 3
    assert LG.concession_fix(3, "장애에 직접 대응했다. 목표를 그대로 달성하지는 못했지만 대응은 했다.", "실행력")[0] == 3
    assert LG.concession_fix(3, "기준을 만들었다. 목표를 달성하지는 못했지만 적용은 했다.", "문제해결")[0] == 2      # 실행력이 아니면 종전대로


# ── (2026-12-10 P26-3) 판정 반영 — s5-v3: 비전 4.5 · 실행력 4.5 · 변화관리 3.5~4.5 · 규칙 둘 ─────────────────
def test_p26_3_criteria_v3_and_rules(monkeypatch):
    from diag_project import llm_service as L
    from diag_project.data import scale5 as S
    from diag_project.services import level_gate as LG
    C = S.CRITERIA
    v = C["비전 제시 및 공유"]["4.5"]
    assert "이미 정한 팀의 방향을 다시 정했고" in v and "가운데 하나 이상을 그 방향에 맞춰 고침" in v and "둘 가운데 하나면" not in v
    assert "처음 방향을 정하며 과제를 고른 것은 4.0의 행동" in v
    e = C["실행력"]["4.5"]
    assert "사내 다른 부서·상위 조직, 또는 이해가 엇갈리는 외부 상대" in e and "구매·섭외·계약, 그리고 이미 섭외·계약한 강사·업체와 일정이나 조건을 다시 맞추는 일은 포함하지 않음" in e
    ch = C["변화관리(변화지향)"]
    assert ch["3.5"] == "계획과 저항 대응을 직접 했고 변화를 적용함. 대상자들이 바뀐 방식을 쓰게 됐는지는 발화에 없음"
    assert ch["4.0"] == "변화 과정을 계획하고 저항을 관리했고, 대상자들(팀)이 바뀐 방식을 쓰게 된 것이 발화에 있음"
    assert ch["4.5"].startswith("변화의 대상이 팀 밖(다른 부서·지점 등)이고") and all("변화 추진 방식" not in ch[k] for k in ("3.5", "4.0", "4.5"))
    _on(monkeypatch)
    g = LG.gate_system()
    assert "한 행동을 Lv.4 와 표시에 두 번 세지 않는다" in g and "같은 문장을 upper_quote 와 level_quote 에 함께 써도 된다" in g
    assert "Lv.4 문장의 행동이 팀의 계획·과제에 반영된 것이 발화에 있으면 충분하다" in g
    assert "변화관리는 변화 추진 방식이 아니라 변화 자체" in g
    assert "팀의 계획·과제에 반영된 것이 발화에 있으면 충분하다" in L.S5_LEVEL_RULE
    # 변화관리 Lv.3 — '대상자들이 바뀐 방식을 쓰게 됐다는 내용은 없지만'은 윗 단계 이야기다
    assert LG.concession_fix(3, "계획과 저항 대응을 직접 했다. 대상자들이 바뀐 방식을 쓰게 됐다는 내용은 없지만 적용은 했다.", "변화관리(변화지향)")[0] == 3
    # 변화관리 Lv.4 + 표시 — 확산형이라 팀 밖 대상 낱말을 본다
    q = "지점 담당자들을 먼저 만나 걱정을 듣고 석 달 뒤에는 모두 새 화면으로 신청하게 됐습니다."
    ok = LG.half_mark({"upper_partial": True, "upper_quote": q, "upper_target": "지점 담당자들"}, 4, False, [q], best_in_scope=False, top=5)
    assert ok["upper_partial"] is True


# ── (P26-4) s5-v4 — 비전 4.5 의 '바뀐 환경' · 코칭·의사소통 · 팀원 상대 일곱의 Lv.4 · 수준 인용의 범위 · 자기관리 셋 ─────────────
Q_NOCYCLE = "요즘도 가능한 한 꾸준히 아침에 그날 판단을 되짚어 보고 있습니다."
Q_CYCLE_ONLY = "달마다 제 결정을 되짚어 보는 시간을 갖고 있습니다."


def test_p26_4_criteria_v4_sentences():
    from diag_project.data import scale5 as S
    C = S.CRITERIA
    v = C["비전 제시 및 공유"]["4.5"]
    assert "'바뀐 환경'은 팀 밖의 변화(사업·조직·제도·고객·기술 등)를 말함" in v and "팀의 실적·지표가 부진해 목표를 바꾼 것은 4.0의 범위" in v
    for sub, act in (("코칭 및 피드백", "질문으로 구성원이 스스로 방향을 찾게 한 코칭"), ("의사소통", "상대에 따라 전달 방식을 바꾼 행동")):
        assert C[sub]["2.5"].endswith(act + "은 발화에 없음"), sub
        assert C[sub]["3.0"].startswith(act + "이 한 번(한 사람·한 건) 확인됨, 또는 ") and C[sub]["3.0"].endswith("직접 만들어 한 건에 적용함"), sub
        assert C[sub]["3.5"] == act + "을 반복(여러 번 또는 여러 상대)했거나 팀에 기준으로 알림. 팀의 정해진 방식이 됐는지는 발화에 없음", sub
    for sub in ("자기인식", "회복탄력성", "중심성"):
        assert "자기만의 방식·습관을 지금도 하고 있으나, 정해진 주기나 기록·기간이 발화에 없음" in C[sub]["3.5"], sub
        assert "'가능한 한', '요즘도', '꾸준히' 같은 말은 주기가 아님" in C[sub]["3.5"], sub
        assert C[sub]["4.5"].startswith("4.0을 채웠고, ") and "4.0에 못 미치면 변화가 있어도 표시하지 않음" in C[sub]["4.5"], sub
        assert C[sub]["5.0"].startswith("4.0을 채웠고, "), sub
    for sub in ("자기인식", "회복탄력성"):
        assert "무엇을 언제 하는지가 정해져 있고, (가) 정해진 주기(매주·달마다·분기마다·○○할 때마다 등)가 발화에 있고" in C[sub]["4.0"], sub
        assert "(나) 기록(적어 둠·점검표 등) 또는 이어 온 기간(몇 달·몇 년)이 발화에 있음. 둘 다 있어야 함" in C[sub]["4.0"], sub
    assert C["중심성"]["4.0"] == "지킬 기준이 구체적으로 정해져 있고(규칙·절차·문서), 압박이 올 때마다 같은 방식으로 적용해 온 것이 여러 번 확인됨"
    for sub in ("신뢰형성", "동기부여", "공감(감성지능)"):                      # 이번에 바꾸지 않음
        assert "주기·기록은 드러나지 않음" in C[sub]["3.5"], sub


def test_p26_4_gate_rules(monkeypatch):
    from diag_project import llm_service as L
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    g = LG.gate_system()
    r6 = g[g.index("6. (다섯 수준의 뜻)"):g.index("7. (사례 단위 판정)")]
    assert "팀의 정해진 방식(규칙·순서·틀·정기 회의, 또는 팀원 여럿이 그 방식으로 일함)" in r6
    assert "한 팀원이 한 건에서 동의하거나 따른 것은 Lv.3 이고, 두 사람 이상 또는 두 번 이상이면 Lv.3 + 표시다" in r6
    from diag_project.data.scale5 import TEAM_FACING_SUBS
    assert all(sub in r6 for sub in TEAM_FACING_SUBS)
    r10 = g[g.index("10. (사이 표시)"):g.index("11. (팀 밖 근거의 출발)")]
    assert r10.count("그 항목의 Lv.4+ 문장이 이와 다르면 그 문장을 따른다") == 0 and "[유형]이 디지털인 항목만" in r10
    assert "정의서 기준인 항목에도 적용한다" in r10 and "같은 일의 앞뒤" in r10
    r12 = g[g.index("12. (유형)"):g.index("13. (Lv.4 이상의 인용)")]
    assert "정해진 주기(매주·달마다·분기마다·○○할 때마다 등)" in r12 and "'가능한 한', '요즘도', '꾸준히' 같은 말은 주기가 아니다" in r12
    assert "Lv.4 를 채운 것이 전제" in r12 and "한 번(한 사람·한 건) 확인됐거나" in r12 and "다만 규칙 10 의 '다른 행동'은 적용한다" in r12
    r13 = g[g.index("13. (Lv.4 이상의 인용)"):]
    assert "같은 영역 사례의 리더 발화이면 된다" in r13 and "팀원 여럿이 그 방식으로 일함" in r13
    assert "한 팀원이 한 건에서 동의하거나 따른 것은 Lv.3" in L.S5_LEVEL_RULE and "정해진 주기와 기록(또는 이어 온 기간)이 둘 다" in L.S5_LEVEL_RULE


def test_p26_4_level_quote_scope_is_chapter_but_mark_stays_own_case(monkeypatch):
    """수준 인용(Lv.4·5)은 이 배치에 보여 준 같은 영역 사례의 발화면 인정 · 다른 영역 사례의 발화는 인정하지 않음 · 표시 인용은 그대로 근거 사례여야 한다."""
    from diag_project.services import level_gate as LG, analysis_cache as AC
    _on(monkeypatch)
    monkeypatch.setenv("GATE_VOTES", "1")
    monkeypatch.setattr(AC, "get", lambda *a, **k: None)
    monkeypatch.setattr(AC, "set", lambda *a, **k: None)
    comp = "performance_management"
    own = [{"id": "e2", "chapter": comp, "leader_texts": [Q_MADE], "text": Q_MADE}]

    def run(results, eps):
        LG._GATE_CACHE.clear()
        info = {"evidence": [Q_MADE], "claimed_level": 4, "episodes": eps, "own_episodes": own}
        out = asyncio.run(LG.gate_verify_levels(comp, {"문제해결": info}, _gate_llm(results, [])))
        LG._GATE_CACHE.clear()
        return out["문제해결"]
    same = [{"id": "e1", "chapter": comp, "leader_texts": [Q_TEAM, Q_OUT], "text": Q_TEAM}] + own
    v = run(_res(4, level_quote=Q_TEAM), same)                              # 같은 영역, 다른 하위역량으로 연 사례
    assert v["verified_level"] == 4 and v["level_quote"] == Q_TEAM
    other = [{"id": "x1", "chapter": "people_management", "leader_texts": [Q_TEAM], "text": Q_TEAM}] + own
    v = run(_res(4, level_quote=Q_TEAM), other)                             # 다른 영역 사례의 발화
    assert v["verified_level"] == 3 and v["level_rejected"] == "case"
    v = run(_res(4, level_quote=Q_TEAM, upper_partial=True, upper_quote=Q_OUT, upper_target="물류지원실"), same)     # 표시 인용은 근거 사례 밖이면 버린다
    assert v["verified_level"] == 4 and v["upper_partial"] is False and v["upper_rejected"] == "case"
    # 순수 함수 — chapter_sources 가 없으면 종전처럼 근거 사례로 본다
    assert LG.s5_level_check({"level_quote": Q_TEAM}, 4, "문제해결", [Q_TEAM, Q_MADE], [Q_MADE])[3]["level_rejected"] == "case"
    assert LG.s5_level_check({"level_quote": Q_TEAM}, 4, "문제해결", [Q_TEAM, Q_MADE], [Q_MADE], [Q_TEAM, Q_MADE])[0] == 4


def test_p26_4_self_level4_needs_cycle_and_record_or_period(monkeypatch):
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    assert LG.s5_cycle_ok(Q_HABIT) and not LG.s5_cycle_ok(Q_NOCYCLE) and not LG.s5_cycle_ok(Q_CYCLE_ONLY)
    # (P26-10 8) 주기 낱말 확인을 뺐다 — 기록 또는 기간 낱말만 본다(주기는 게이트가 판정). 기록 낱말만 있어도 통과한다
    assert LG.s5_cycle_ok("분기 첫 주에 돌아보는 일을 매 분기 하고 있고 네 해째입니다.") and LG.s5_cycle_ok("팀원마다 다른 점검표를 씁니다.")
    assert LG.s5_cycle_ok("과정이 끝나면 사흘 안에 잘못 짚은 점을 한 장으로 적고 있습니다.") and LG.s5_cycle_ok("이 년째 하고 있습니다.")
    for sub in ("자기인식", "회복탄력성"):
        for lv in (4, 5):
            v, _ = _run_gate(monkeypatch, _res(lv, level_quote=Q_CYCLE_ONLY, upper_partial=True, upper_quote=Q_CYCLE_ONLY),
                             comp="self_management", sub=sub, claimed=lv, texts=(Q_CYCLE_ONLY, Q_HABIT))
            assert v["verified_level"] == 3 and v["level_rejected"] == "cycle" and v["level_fix"] is True, (sub, lv)
            assert v["upper_partial"] is True and v["upper_quote"] == Q_CYCLE_ONLY and LG.vote_value(v) == 3.5      # Lv.3 으로 내리고 3.5 표시
        v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_HABIT), comp="self_management", sub=sub, claimed=4, texts=(Q_HABIT,))
        assert v["verified_level"] == 4 and not v.get("upper_partial")
    # 중심성과 그 역량 안에서 최선은 종전 판별 그대로 — 리더 발화 어디든 기간·주기·기록 낱말이 있으면 된다
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_CYCLE_ONLY), comp="self_management", sub="중심성", claimed=4, texts=(Q_CYCLE_ONLY,))
    assert v["verified_level"] == 4
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_CYCLE_ONLY), comp="people_management", sub="신뢰형성", claimed=4, texts=(Q_CYCLE_ONLY,))
    assert v["verified_level"] == 4


# ── (P26-5) s5-v5 — 주기·기간 두 번 세지 않기 · 자기인식·회복탄력성의 수준 인용 두 문장 · '다른 부서가 실제로 쓴다'의 뜻 · '팀원 여럿이 그 방식으로 일함'의 뜻 ──
Q_RECORD_ONLY = "되짚은 내용은 작은 수첩에 적어 두고 있습니다."
Q_CHANGE = "그러고 나서 옆자리 동료 둘이 회의에서 먼저 의견을 내기 시작했습니다."


def test_p26_5_one_word_is_not_counted_as_both_cycle_and_period():
    from diag_project.services import level_gate as LG
    assert LG.s5_cycle_parts("지금도 반년마다 동료 셋에게 같은 것을 다시 묻습니다.") == (True, False, False)        # '반년마다'는 주기 하나
    assert not LG.s5_cycle_ok("지금도 반년마다 동료 셋에게 같은 것을 다시 묻습니다.")
    assert LG.s5_cycle_parts("몇 년마다 한 번씩 크게 돌아봅니다.") == (True, False, False)
    assert LG.s5_cycle_ok("반년마다 묻는 일을 두 해째 하고 있습니다.")                                        # 주기 낱말과 따로 있는 기간 낱말은 센다
    assert LG.s5_cycle_ok("반년마다 물은 것을 수첩에 적어 둡니다.") and LG.s5_cycle_ok(Q_HABIT)
    assert LG.s5_cycle_parts("석 달 전 일을 일곱 달 동안 붙들고 있었습니다.") == (False, False, True)


def test_p26_5_self_level_quote_may_be_two_sentences(monkeypatch):
    """자기인식·회복탄력성 — 주기 문장과 기록(또는 기간) 문장이 서로 다른 문장이어도 된다(level_quote + level_quote2 를 합쳐서 확인). 변화 문장은 표시 인용 쪽."""
    from diag_project.services import level_gate as LG
    from diag_project.llm_schemas import level_gate_schema
    _on(monkeypatch)
    texts = (Q_CYCLE_ONLY, "그 사이에 다른 이야기를 한 문장입니다.", Q_RECORD_ONLY, Q_CHANGE)
    for sub in ("자기인식", "회복탄력성"):
        v, calls = _run_gate(monkeypatch, _res(4, level_quote=Q_CYCLE_ONLY, level_quote2=Q_RECORD_ONLY), comp="self_management", sub=sub, claimed=4, texts=texts)
        assert v["verified_level"] == 4 and not v.get("level_fix") and Q_CYCLE_ONLY in v["level_quote"] and Q_RECORD_ONLY in v["level_quote"], sub
        # Lv.4 + 표시 — 변화가 드러난 문장은 upper_quote
        v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_CYCLE_ONLY, level_quote2=Q_RECORD_ONLY, upper_partial=True, upper_quote=Q_CHANGE),
                         comp="self_management", sub=sub, claimed=4, texts=texts)
        assert v["verified_level"] == 4 and v["upper_partial"] is True and v["upper_quote"] == Q_CHANGE and LG.vote_value(v) == 4.5, sub
        # Lv.5 — 표시는 없고 변화 문장은 인용으로만 남는다(버린 표시로 세지 않는다)
        v, _ = _run_gate(monkeypatch, _res(5, level_quote=Q_CYCLE_ONLY, level_quote2=Q_RECORD_ONLY, upper_quote=Q_CHANGE),
                         comp="self_management", sub=sub, claimed=5, texts=texts)
        assert v["verified_level"] == 5 and v["upper_partial"] is False and v["upper_quote"] == Q_CHANGE and "upper_rejected" not in v, sub
        assert LG.vote_value(v) == 5
        # 둘째 문장이 원문에 없으면 그 문장만 버린다 → 주기뿐이라 Lv.3 + 표시
        v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_CYCLE_ONLY, level_quote2="되짚은 내용은 두꺼운 공책에 적어 둡니다."),
                         comp="self_management", sub=sub, claimed=4, texts=texts)
        assert v["verified_level"] == 3 and v["level_rejected"] == "cycle" and v["upper_partial"] is True, sub
        # 변화 문장을 수준 인용에 넣으면 종전처럼 내려간다
        v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_CHANGE), comp="self_management", sub=sub, claimed=4, texts=texts)
        assert v["verified_level"] == 3 and v["level_rejected"] == "cycle", sub
    # 다른 하위역량은 둘째 문장을 읽지 않는다
    v, _ = _run_gate(monkeypatch, _res(4, level_quote=Q_TEAM, level_quote2=Q_RECORD_ONLY), claimed=4, texts=(Q_TEAM, Q_RECORD_ONLY))
    assert v["verified_level"] == 4 and v["level_quote"] == Q_TEAM
    assert '"level_quote2"' in calls[0][0]
    props = level_gate_schema(scale5=True)["properties"]["results"]["items"]["properties"]
    assert "level_quote2" in props and "level_quote2" not in level_gate_schema(half=True)["properties"]["results"]["items"]["properties"]


def test_p26_5_gate_rules(monkeypatch):
    from diag_project.data import scale5 as S
    from diag_project.services import level_gate as LG
    _on(monkeypatch)
    g = LG.gate_system()
    r6 = g[g.index("6. (다섯 수준의 뜻)"):g.index("7. (사례 단위 판정)")]
    assert "'팀원 여럿이 그 방식으로 일함'은 팀원들이 그 방식을 따라 일하는 것을 말하며, 리더가 여러 팀원에게 일을 나눠 준 것만으로는 해당하지 않는다." in r6
    r10 = g[g.index("10. (사이 표시)"):g.index("11. (팀 밖 근거의 출발)")]
    assert "그 부서가 그 방식을 자기 업무나 이후의 공동 업무에 계속 쓰게 된 것을 말한다" in r10
    assert "공동 과업 한 건에서 일정을 공유하거나 역할을 나눠 진행한 것은 협업이며 Lv.4 의 범위다" in r10
    r13 = g[g.index("13. (Lv.4 이상의 인용)"):]
    assert "하나는 level_quote 에, 다른 하나는 level_quote2 에 넣는다(두 문장까지 — 사례 안에서 서로 떨어져 있어도 된다)" in r13
    assert "변화가 드러난 문장은 level_quote·level_quote2 에 넣지 않고 upper_quote 에 넣는다" in r13
    assert "그 부서가 그 방식을 자기 업무나 이후의 공동 업무에 계속 쓰게 된 것" in (S.__doc__ or "")
    _off(monkeypatch)
    assert "level_quote2" not in LG.gate_system() and "공동 과업 한 건" not in LG.gate_system()
