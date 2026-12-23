"""(2026-12-22 P31-2) 채점 세 가지(B) + 대화 손질 셋(C). 5점 척도(FM_SCALE5=1) 경로 — 꺼져 있으면 종전 그대로.

  B-1. 분석 입력의 사례 표지에 그 사례를 연 하위역량을 늘 넣는다.
  B-2. 매핑이 약해도 그 하위역량으로 연 자기 사례가 있으면 근거 후보로 본다('한 번 더 돌림'의 대상도 같은 기준).
  B-3. 자기관리 세 하위역량의 4.0 이상은 리더 본인을 돌아보거나 본인의 방식을 점검한 주기·기록이 있을 때만(게이트 규칙 12 · 기준 문서, s5-v7 · gate-v7).
  C-5. 유도 꼴 → 고정 물음: 같은 문안은 한 영역에서 한 번만(둘째부터는 그 꼬리 질문을 건너뛰어 닫는다) · 없다는 답 뒤에는 붙이지 않고 닫는다.
  C-6. 회복탄력성의 둘째 꼬리 질문은 리더 자신 쪽 · 중심성의 첫 꼬리 질문은 지키려던 기준과 그렇게 판단한 까닭.
  C-7. 코치의 말에 리더의 1인칭을 그대로 두지 않는다.
보기 문장은 실세션·지시문의 예와 겹치지 않게 지었다(CLAUDE.md). LLM 호출 없음. 실행: pytest tests/test_p31_2.py
"""
from types import SimpleNamespace as NS

from diag_project.services import case_match as M
from diag_project.services import coach_s5 as S
from diag_project.services import level_gate as LG
from tests.test_p28_1 import ROOT, _FakeLLM, _j, _render
from tests.test_p30_1 import _on
from tests.test_p31_1 import LEADS, OPEN

CH = "organization_management"
TOLD = "지난달에 새벽 조 두 사람과 굽는 순서를 다시 정했습니다."
SELF_RULE = "자기관리 세 하위역량의 Lv.4 이상은 근거 사례에 리더 본인을 돌아보거나 본인의 방식을 점검한 주기·기록이 있을 때만 준다."
WORK_RULE = "업무·과정·지표를 점검하는 절차(주간 점검 회의, 관리표, 수강생 설문)는 여기에 해당하지 않는다"


# ── B-1. 사례 표지 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_p312_owner_label_always_carries_the_opener():
    assert M.owner_label("변화관리(변화지향), 혁신적 사고", "비전 제시 및 공유") == "비전 제시 및 공유, 변화관리(변화지향), 혁신적 사고"
    assert M.owner_label("비전 제시 및 공유, 전략적 사고", "비전 제시 및 공유") == "비전 제시 및 공유, 전략적 사고"      # 이미 있으면 그대로
    assert M.owner_label("전략적 사고", None) == "전략적 사고" and M.owner_label(None, "전략적 사고") == "전략적 사고" and M.owner_label("", "") == ""


def test_p312_transcript_label_has_the_opener_only_on_the_scale5_path(monkeypatch):
    from diag_project.routes.reports import _build_chapter_transcripts
    msgs = [NS(role="model", chapter=CH, content="그런 일이 있으셨습니까?"), NS(role="user", chapter=CH, content=TOLD)]
    evs = [NS(id=7, chapter=CH, mapped_subcompetency="변화관리(변화지향)", summary="사례 1: 굽는 순서", core_action=None, result=None)]
    eps = [{"id": "7", "chapter": CH, "opener_sub": "비전 제시 및 공유", "mapped": ["변화관리(변화지향)"], "leader_texts": [TOLD]}]
    monkeypatch.delenv("FM_SCALE5", raising=False)
    off = _build_chapter_transcripts(msgs, evs, eps)[CH]
    assert "하위역량=변화관리(변화지향) |" in off and "비전 제시 및 공유" not in off      # 꺼진 경로 — 종전 표지 그대로
    _on(monkeypatch)
    on = _build_chapter_transcripts(msgs, evs, eps)[CH]
    assert "하위역량=비전 제시 및 공유, 변화관리(변화지향) |" in on
    assert on.replace("비전 제시 및 공유, ", "") == off      # 달라진 것은 표지뿐이다
    # 사례 색인이 없거나 그 사례의 연 하위역량을 모르면 종전 표지
    assert _build_chapter_transcripts(msgs, evs)[CH] == off and _build_chapter_transcripts(msgs, evs, [{**eps[0], "opener_sub": None}])[CH] == off


# ── B-2. 매핑이 약한 자기 사례 ──────────────────────────────────────────────────────────────────────────────────
def _ep(**kw):
    return {"id": "7", "chapter": CH, "opener_sub": "비전 제시 및 공유", "mapped": ["변화관리(변화지향)"], "leader_texts": [TOLD], "text": TOLD, **kw}


def test_p312_weakly_mapped_owner_case_becomes_a_candidate(monkeypatch):
    blank = lambda: {"비전 제시 및 공유": {"level": 1, "evidence": []}, "변화관리(변화지향)": {"level": 3, "evidence": [TOLD]}}      # noqa: E731
    p = blank()
    assert M.fill_owner_evidence(p, [_ep()], CH) == [] and not p["비전 제시 및 공유"]["evidence"]      # 종전(꺼진 경로) — 매핑이 강한 근거로 본 사례만
    p = blank()
    assert M.fill_owner_evidence(p, [_ep()], CH, weak_ok=True) == ["비전 제시 및 공유"]
    got = p["비전 제시 및 공유"]
    # 수준은 종전대로 — 같은 사례로 다른 하위역량에 준 수준까지(게이트는 주장보다 올리지 못한다). 채운 칸은 '한 번 더 돌림'의 대상이 된다
    assert got["evidence"] == [TOLD] and got["level"] == 3 and got["owner_filled"] is True
    # 판정기가 고른 근거가 있으면 건드리지 않는다 · 일반론뿐인 답 · 다른 영역 · 다른 칸만 보는 실행은 채우지 않는다
    has = {"비전 제시 및 공유": {"level": 2, "evidence": ["있던 근거입니다."]}}
    assert M.fill_owner_evidence(has, [_ep()], CH, weak_ok=True) == []
    general = "보통은 팀원들이 알아서 하도록 두는 편입니다."
    for ep, kw in ((_ep(leader_texts=[general], text=general), {}), (_ep(chapter="work_management"), {}), (_ep(), {"only": ["전략적 사고"]}), (_ep(opener_sub=None), {})):
        q = blank()
        assert M.fill_owner_evidence(q, [ep], CH, weak_ok=True, **kw) == [] and not q["비전 제시 및 공유"]["evidence"], (ep, kw)
    # 호출부 — 5점 척도에서만 넓힌다
    src = (ROOT / "diag_project/llm_service.py").read_text(encoding="utf-8")
    assert src.count('fill_owner_evidence(parsed, _eps_g, ckey, result.get("_eval_subs"), weak_ok=_scale5_on())') == 1
    _on(monkeypatch)
    from diag_project.services.outer_merge import refill_subs
    row = {"asked": True, "measured": True, "level": 2, "score": 2, "evidence": [TOLD], "gate_status": "passed", "owner_filled": True}
    run = {"sub_ledger": {"비전 제시 및 공유": row}, "score_breakdown": {}}
    assert refill_subs([run, run]) == ["비전 제시 및 공유"]


# ── B-3. 자기관리 규칙 ──────────────────────────────────────────────────────────────────────────────────────────
def test_p312_self_rule_is_in_the_scale5_gate_and_the_criteria_doc():
    from diag_project.data import scale5 as S5
    assert SELF_RULE in LG.GATE_SYSTEM_S5 and WORK_RULE in LG.GATE_SYSTEM_S5
    assert "자기관리 세 하위역량" not in LG.GATE_SYSTEM and "자기관리 세 하위역량" not in LG.GATE_SYSTEM_HALF      # 꺼진 경로의 게이트는 그대로
    assert LG.S5_GATE_VERSION.endswith("gate-v7") and S5.SCALE5_VERSION.endswith("s5-v7")
    doc = (ROOT / "docs/criteria_5scale_2026-12.md").read_text(encoding="utf-8")
    assert "s5-v7" in doc and "리더 본인을 돌아보거나 본인의 방식을 점검한 주기·기록이 있을 때만 준다" in doc and "주간 점검 회의, 관리표, 수강생 설문" in doc
    # 기준 문장 자체는 그대로다(자기인식 · 회복탄력성 · 중심성의 4.0)
    for sub in ("자기인식", "회복탄력성", "중심성"):
        assert S5.CRITERIA[sub]["4.0"] in doc, sub


# ── C-5. 같은 고정 문안은 한 영역에서 한 번만 · 없다는 답 뒤에는 닫는다 ─────────────────────────────────────────────
def test_p312_fixed_then_is_used_once_per_area_then_the_tail_is_skipped(monkeypatch):
    _on(monkeypatch)
    lead, f = LEADS["spread"][0], S.PLAIN_THEN["formal"]
    kw = dict(mode="mid", case=OPEN, persona_name="Jessica", single_tail=True)
    # 처음 — 고를 문안으로 바꾼다 · 그 문안이 이미 나갔으면 다른 문안으로
    text, how, meta = _render(_FakeLLM([_j("그 뒤", "다", "네, 그러셨군요.", lead)]), coach_said=[], **kw)
    assert text.endswith(f[1]) and meta["lead_swap"].startswith("spread|")
    text, how, meta = _render(_FakeLLM([_j("그 뒤", "다", "네, 그러셨군요.", lead)]), coach_said=[f"네. {f[1]}"], **kw)
    assert text.endswith(f[0]) and "lead_drop" not in meta
    # 두 문안이 이 영역에서 모두 나갔다 — 바꾸지 않고 그 꼬리 질문을 건너뛰어 닫는다(호출 한 번, 닫을 수 없는 턴이어도)
    llm = _FakeLLM([_j("그 뒤", "다", "네, 그러셨군요.", lead)])
    text, how, meta = _render(llm, coach_said=[f"네. {f[1]}", f"아, 그랬군요. {f[0]}"], **kw)
    assert text is None and how == "close" and len(llm.calls) == 1 and meta["lead_drop"].startswith("spread|spent|") and meta["close_reason"] == "shown:lead_q"
    assert meta["stage"] == "ladder"      # 호출자가 마무리 턴 호출 없이 넘기는 표시
    assert S.then_spent("Jessica", [f"네. {f[1]}", f"네. {f[0]}"], "spread") and not S.then_spent("Jessica", [f"네. {f[1]}"], "spread") and not S.then_spent("Ella", [f"네. {f[1]}"], "set")
    # 방금 답이 기억나지 않는다 · 따로 한 것이 없다는 답 — 고정 물음을 붙이지 않고 닫는다
    for none in ("그 뒤로는 따로 한 것이 없습니다.", "그다음은 기억이 잘 나지 않습니다."):
        case = OPEN + [("model", "네. 새벽 조 두 사람은 그 순서를 듣고 뭐라고 했습니까?"), ("user", none)]
        llm = _FakeLLM([_j("그 뒤", "다", "네.", LEADS["since"][1])])
        text, how, meta = _render(llm, mode="wrap", case=case, persona_name="Jessica", coach_said=[])
        assert S.nothing_said(none) and text is None and how == "close" and meta["lead_drop"].startswith("since|none|"), none
    # 한 일을 말한 답 뒤에는 종전대로 바꾼다
    assert not S.nothing_said("그 뒤로는 화요일마다 새벽 조와 순서를 다시 맞추고 있습니다.")


# ── C-6. 회복탄력성 · 중심성 ────────────────────────────────────────────────────────────────────────────────────
R_OPEN = "일이 뜻대로 풀리지 않아 힘들었다가 다시 추슬러 이어 가신 일, 최근에 있으셨습니까?"
R_CASE = [("model", R_OPEN), ("user", "작년 가을에 새로 낸 호밀빵이 두 주 동안 거의 팔리지 않아 진열을 접은 일이 있습니다. 한동안 손이 안 잡혔는데 단골 몇 분께 맛이 어땠는지 물어봤습니다."),
          ("model", "네. 단골들께 물어보셨을 때 어떤 이야기가 가장 많았습니까?"), ("user", "껍질이 너무 질기다는 이야기가 가장 많았습니다.")]
R_Q = "그 이야기를 듣고 반죽은 어떻게 바꾸셨습니까?"
C_OPEN = "받아들이기 어려운 요구나 압박을 받았지만 본인의 기준을 지키신 일, 최근에 있습니까?"
C_ANS = "지난달에 납품처에서 빵에 찍는 날짜를 하루 늦춰 달라고 한 적이 있습니다. 그렇게는 못 한다고 하고 구운 날짜 그대로 찍어 보냈습니다."
C_Q = "그 말을 들은 납품처 담당자는 뭐라고 했습니까?"


def test_p312_resilience_second_tail_asks_about_the_leader(monkeypatch):
    _on(monkeypatch)
    kw = dict(mode="mid", chapter="self_management", sub_name="회복탄력성", coach_said=[])
    for persona, reg in (("Jessica", "formal"), ("Ella", "polite")):
        llm = _FakeLLM([_j("행동", "다", "네.", R_Q)])
        text, how, meta = _render(llm, case=R_CASE, persona_name=persona, **kw)
        assert how == "llm" and len(llm.calls) == 1 and text.endswith(S.SELF_SECOND[reg][0]) and meta["sub_swap"].startswith("resil2|"), text
        assert S.RESIL_SECOND_LINE.split(" — ")[1][:20] in llm.calls[0]["system_instruction"] or "리더 자신 쪽을 묻는다" in llm.calls[0]["system_instruction"]
    # 모델이 리더 자신 쪽으로 물었으면 그대로 둔다
    own = "그 두 주 동안 리더님 자신은 무엇을 하면서 마음을 다잡으셨습니까?"
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네.", own)]), case=R_CASE, persona_name="Jessica", **kw)
    assert text.endswith(own) and "sub_swap" not in meta
    # 어떻게 추슬렀는지 이미 들었으면 본인의 방식에서 바꾼 것을 묻는다
    heard = R_CASE[:3] + [("user", "며칠 가게를 일찍 닫고 쉬면서 마음을 추스른 뒤에 단골들께 다시 물었습니다.")]
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네.", R_Q)]), case=heard, persona_name="Jessica", **kw)
    assert text.endswith(S.SELF_SECOND["formal"][1]) and meta["ask"] == "그 뒤"
    # 첫 꼬리 질문 · 셋째 꼬리 질문 · 다른 하위역량은 그대로. 여는 질문을 다시 건넨 턴은 꼬리 질문으로 세지 않는다
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네.", R_Q)]), case=R_CASE[:2], persona_name="Jessica", **kw)
    assert text.endswith(R_Q) and "sub_swap" not in meta
    third = R_CASE + [("model", f"네. {S.SELF_SECOND['formal'][0]}"), ("user", "새벽에 혼자 반죽을 다시 쳐 보면서 마음을 가다듬었습니다.")]
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네.", R_Q)]), case=third, persona_name="Jessica", **kw)
    assert text.endswith(R_Q) and "sub_swap" not in meta
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네.", R_Q)]), case=R_CASE, persona_name="Jessica", **{**kw, "sub_name": "자기인식"})
    assert text.endswith(R_Q) and "sub_swap" not in meta
    again = [("model", R_OPEN), ("user", "네, 이어서 하겠습니다."), ("model", f"네, 이어 가겠습니다. {R_OPEN}"), R_CASE[1]]
    assert S.tail_qs(again, "회복탄력성") == [] and len(S.tail_qs(R_CASE, "회복탄력성")) == 1
    none3 = [("model", R_OPEN), ("user", "딱히 없습니다."), ("model", S.NONE_STEP3["formal"].format(scene="힘들었다가 다시 일어서신")), R_CASE[1]]
    assert S.tail_qs(none3, "회복탄력성") == []
    # 지시문 — 둘째 질문에만 그 줄이 붙는다(n_tail 을 모르는 호출은 종전 그대로)
    sysk = dict(sub_name="회복탄력성", can_close=False, single_tail=False, prior=False, then_asked=False)
    assert S.RESIL_SECOND_LINE in S.build_system("mid", "Jessica", n_tail=1, **sysk) and S.SELF_LINE not in S.build_system("mid", "Jessica", n_tail=1, **sysk)
    for n in (None, 0, 2):
        assert S.RESIL_SECOND_LINE not in S.build_system("mid", "Jessica", n_tail=n, **sysk) and S.SELF_LINE in S.build_system("mid", "Jessica", n_tail=n, **sysk), n
    assert S.build_system("mid", "Jessica", n_tail=None, **sysk) == S.build_system("mid", "Jessica", **sysk)


def test_p312_centrality_first_tail_asks_the_standard_and_the_reason(monkeypatch):
    _on(monkeypatch)
    kw = dict(mode="mid", chapter="self_management", sub_name="중심성", coach_said=[], single_tail=True)
    case = [("model", C_OPEN), ("user", C_ANS)]
    for persona, reg in (("Jessica", "formal"), ("Ella", "polite")):
        llm = _FakeLLM([_j("행동", "다", "네, 그러셨군요.", C_Q)])
        text, how, meta = _render(llm, case=case, persona_name=persona, **kw)
        assert how == "llm" and len(llm.calls) == 1 and text.endswith(S.CENTRAL_TAIL[reg][0]) and meta["sub_swap"].startswith("central1|"), text
        assert S.CENTRAL_SHORT_LINE.split(" — ")[0][2:30] in llm.calls[0]["system_instruction"]
    # 기준을 이미 말했으면 까닭만 · 까닭을 이미 말했으면 기준만 · 둘 다 말했으면 바꾸지 않는다(이미 답한 것은 다시 묻지 않는다)
    said = C_ANS.replace("구운 날짜 그대로", "구운 날짜를 그대로 찍는다는 가게 원칙대로")
    why = C_ANS.replace("그렇게는 못 한다고 하고", "손님이 헷갈릴 수 있다는 점을 고려해 그렇게는 못 한다고 하고")
    both = said.replace("그렇게는 못 한다고 하고", "손님 믿음이 깨진다고 판단해서 그렇게는 못 한다고 하고")
    for ans, want in ((said, S.CENTRAL_TAIL["formal"][1]), (why, S.CENTRAL_TAIL["formal"][2]), (both, C_Q)):
        text, how, meta = _render(_FakeLLM([_j("행동", "다", "네, 그러셨군요.", C_Q)]), case=[("model", C_OPEN), ("user", ans)], persona_name="Jessica", **kw)
        assert text.endswith(want) and ("sub_swap" in meta) == (want != C_Q), (ans, text)
    # 모델이 기준이나 까닭을 물었으면 그대로 · 깊은 사례의 첫 꼬리 질문에도 같다 · 둘째 꼬리 질문은 그대로
    for q in ("그때 무엇을 보고 그렇게 하기로 하셨습니까?", "그때 지키려던 기준은 무엇이었습니까?"):
        text, how, meta = _render(_FakeLLM([_j("행동", "다", "네, 그러셨군요.", q)]), case=case, persona_name="Jessica", **kw)
        assert text.endswith(q) and "sub_swap" not in meta, q
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네, 그러셨군요.", C_Q)]), case=case, persona_name="Jessica", **{**kw, "single_tail": False})
    assert text.endswith(S.CENTRAL_TAIL["formal"][0])
    second = case + [("model", f"네. {S.CENTRAL_TAIL['formal'][0]}"), ("user", "빵은 구운 날을 속이면 안 된다고 배웠고, 한 번 늦춰 찍으면 다음에도 해 달라고 할 것 같았습니다.")]
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네.", C_Q)]), case=second, persona_name="Jessica", **{**kw, "single_tail": False})
    assert text.endswith(C_Q) and "sub_swap" not in meta
    # 정해 둔 물음은 남긴 검사에 걸리지 않는다(한 물음 · 생각을 묻는 꼴 아님 · 유도 꼴 아님)
    for reg, persona in (("formal", "Jessica"), ("polite", "Ella")):
        for q in S.SELF_SECOND[reg] + S.CENTRAL_TAIL[reg]:
            assert S.text_issues("네.", q, leader_texts=[C_ANS], case_qs=[], asked=set(), plan="own") == [] and S.trim_second(q, reg == "formal") == q and not S.lead_question(q), q
    sysk = dict(sub_name="중심성", can_close=False, prior=False, then_asked=False)
    assert S.CENTRAL_SHORT_LINE in S.build_system("mid", "Jessica", single_tail=True, n_tail=0, **sysk)
    assert S.CENTRAL_SHORT_LINE not in S.build_system("mid", "Jessica", single_tail=False, n_tail=0, **sysk) and S.CENTRAL_SHORT_LINE not in S.build_system("mid", "Jessica", single_tail=True, **sysk)


# ── C-7. 리더의 1인칭 ───────────────────────────────────────────────────────────────────────────────────────────
def test_p312_first_person_is_not_carried_into_the_coach_turn(monkeypatch):
    _on(monkeypatch)
    for a, b in (("그날 제가 한 설명이 새벽 조에 어떻게 전해졌습니까?", "그날 리더님이 하신 설명이 새벽 조에 어떻게 전해졌습니까?"),
                 ("저희 팀 굽는 순서는 누가 처음 짰습니까?", "리더님 팀 굽는 순서는 누가 처음 짰습니까?"),
                 ("저희가 정한 순서를 저는 그대로 따랐다고 하셨는데, 낮 조는 어땠습니까?", "리더님 팀이 정한 순서를 리더님은 그대로 따랐다고 하셨는데, 낮 조는 어땠습니까?"),
                 ("제 말투를 고치신 뒤에 새벽 조는 뭐라고 했습니까?", "리더님 말투를 고치신 뒤에 새벽 조는 뭐라고 했습니까?"),
                 ("내가 굽겠다고 나서신 뒤에는 어떻게 하셨습니까?", "리더님이 굽겠다고 나서신 뒤에는 어떻게 하셨습니까?")):
        assert S.no_first_person(a) == b, a
    # 1인칭이 아닌 말 · 코치가 자신을 가리킨 말은 그대로
    for same in ("제때 제 몫을 하셨군요.", "새벽 조가 무엇에서 힘이 나는지를 알게 되셨군요.", "어제가 마감이었군요.", "아까 제가 여쭌 일이 떠오르셨군요.", "그날 새벽 조에게 뭐라고 하셨습니까?"):
        assert S.no_first_person(same) == same, same
    # 사례 안 턴 — 다시 쓰지 않고(호출 한 번) 그 낱말만 바꾼다. 받는 말에서도 같다
    llm = _FakeLLM([_j("행동", "나", "제가 짠 순서를 새벽 조에 먼저 보여 주셨군요.", "그날 제가 한 설명을 들은 새벽 조 두 사람은 뭐라고 했습니까?")])
    text, how, meta = _render(llm, mode="mid", case=OPEN, persona_name="Jessica", coach_said=[])
    assert len(llm.calls) == 1 and "제가" not in text and "리더님이 하신 설명을 들은" in text and "리더님이 짠 순서를" in text and "제가 한 설명" in meta["first_person"], text
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네, 그러셨군요.", "새벽 조 두 사람은 그 순서를 듣고 뭐라고 했습니까?")]), mode="mid", case=OPEN, persona_name="Jessica", coach_said=[])
    assert "first_person" not in meta
    # 지시문에 한 줄 — 검토에서 든 실제 문장은 넣지 않았다(금지 예도 베낀다)
    assert "리더가 자신을 가리킨 말(제가, 저는, 저희)을 그대로 두지 않는다" in S.RECV_LINES
    whole = S.RECV_LINES + S.Q_LINES + S.RESIL_SECOND_LINE + S.CENTRAL_SHORT_LINE
    for said in ("제가 한 말이 어떻게 닿았는지", "어떤 말로 그 기준을 꺼내셨", "과정의 어떤 부분을 어떻게 바꾸기로"):
        assert said not in whole, said


# ── (2026-12-23 P31-3 1) 신뢰형성 — 상대에게 무엇이 필요한지 알게 된 경위 ────────────────────────────────────────────────────
T_OPEN = "팀원들과 믿음을 쌓으려고 특별히 신경 써서 하신 일, 최근에 있으셨어요?"
T_ANS = "지난봄에 포장 일을 맡은 팀원이 주문을 두 번 빠뜨렸을 때 매장에서 말하지 않고 마감 뒤에 둘이 앉아 경위를 같이 적어 봤습니다."
T_Q = "그 자리에서 그 팀원에게 어떤 말을 먼저 하셨습니까?"


def test_p313_trust_first_tail_asks_what_was_needed_and_how_it_was_known(monkeypatch):
    _on(monkeypatch)
    kw = dict(mode="mid", chapter="people_management", sub_name="신뢰형성", coach_said=[])
    case = [("model", T_OPEN), ("user", T_ANS)]
    for persona, reg in (("Jessica", "formal"), ("Olivia", "polite")):
        for single in (True, False):      # 짧은 일의 하나뿐인 질문에도, 깊은 일의 첫 꼬리 질문에도
            llm = _FakeLLM([_j("행동", "다", "네, 그러셨군요.", T_Q)])
            text, how, meta = _render(llm, case=case, persona_name=persona, single_tail=single, **kw)
            want = S.TRUST_TAIL[reg].format(who="그 팀원")
            assert how == "llm" and len(llm.calls) == 1 and text.endswith(want) and meta["sub_swap"].startswith("trust1|"), text
            assert S.TRUST_LINE[2:30] in llm.calls[0]["system_instruction"]
    # 확인하는 꼴 · 뒤 절이 떨어진 꼴은 정해 둔 물음으로, 어떻게 알았는지까지 방향 없이 물었으면 그대로
    for q, kept in (("그 팀원이 바라는 것을 직접 물어보셨습니까?", False), ("그때 그 팀원에게 무엇이 필요하다고 보셨습니까?", False), ("그 팀원이 무엇을 바라는지는 어떻게 아셨습니까?", True)):
        text, how, meta = _render(_FakeLLM([_j("행동", "다", "네, 그러셨군요.", q)]), case=case, persona_name="Jessica", single_tail=False, **kw)
        assert text.endswith(q) == kept and ("sub_swap" in meta) != kept, (q, text)
    # 리더가 이미 말했으면 묻지 않는다 — 지시 줄도 붙지 않는다
    told = T_ANS + " 적으면서 물어보니 그 팀원은 바쁜 시간에 혼자 두지 않기를 바랐습니다."
    llm = _FakeLLM([_j("행동", "다", "네, 그러셨군요.", T_Q)])
    text, how, meta = _render(llm, case=[("model", T_OPEN), ("user", told)], persona_name="Jessica", single_tail=False, **kw)
    assert text.endswith(T_Q) and "sub_swap" not in meta and S.TRUST_LINE[2:30] not in llm.calls[0]["system_instruction"]
    # 한 번만 — 둘째 꼬리 질문부터는 그대로. 다른 하위역량의 일에는 걸리지 않는다
    second = case + [("model", "네. " + S.TRUST_TAIL["formal"].format(who="그 팀원")), ("user", "혼자 감당하기 어려워 보였습니다. 표정이 굳어 있었습니다.")]
    llm = _FakeLLM([_j("행동", "다", "네.", T_Q)])
    text, how, meta = _render(llm, case=second, persona_name="Jessica", single_tail=False, **kw)
    assert text.endswith(T_Q) and "sub_swap" not in meta and S.TRUST_LINE[2:30] not in llm.calls[0]["system_instruction"]
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네, 그러셨군요.", T_Q)]), case=case, persona_name="Jessica", single_tail=False, **{**kw, "sub_name": "갈등관리"})
    assert text.endswith(T_Q) and "sub_swap" not in meta
    # 아직 일을 듣지 못한 턴은 그대로 — 없다는 답 · 계획뿐인 답 · 모델이 상황을 묻거나 한 번의 일을 청하는 질문
    again = "그러면 팀원과 약속한 것을 지키려고 따로 챙기신 일이 최근에 있으셨습니까?"
    for ans, raw in (("그런 일은 딱히 없었습니다.", _j("상황", "다", "알겠습니다.", again)), ("다음 달부터 면담을 달마다 하려고 합니다.", _j("행동", "다", "네.", T_Q)),
                     (T_ANS, _j("상황", "다", "네, 그러셨군요.", "그때 매장은 어떤 상황이었습니까?")), ("팀원이 실수하면 늘 따로 불러서 이야기하는 편입니다.", _j("행동", "다", "네.", "그 가운데 기억나는 한 번을 들려주시겠습니까?"))):
        text, how, meta = _render(_FakeLLM([raw]), case=[("model", T_OPEN), ("user", ans)], persona_name="Jessica", single_tail=False, **kw)
        assert "sub_swap" not in meta and "필요하다고 보셨" not in text, (ans, text)
    # 상황을 먼저 물은 일에서는 그다음 꼬리 질문에서 묻는다(이 일에서 아직 묻지 않았으므로). '그 뒤'를 물은 다음에는 묻지 않는다
    after = case + [("model", "네. 그때 매장은 어떤 상황이었습니까?"), ("user", "주말 낮이라 줄이 길었고 그 팀원 혼자 포장대를 보고 있었습니다.")]
    text, how, meta = _render(_FakeLLM([_j("행동", "다", "네.", T_Q)]), case=after, persona_name="Jessica", single_tail=False, **kw)
    assert text.endswith(S.TRUST_TAIL["formal"].format(who="그 팀원")) and meta["sub_swap"].startswith("trust1|")
    assert not S.trust_due("신뢰형성", ["그때 그 팀원에게 무엇이 필요하다고 보셨고, 그것을 어떻게 아셨습니까?"], [T_ANS, "혼자 감당하기 어려워 보였습니다."])
    # 가리키는 말 — 리더의 답에 팀원이 없으면 '그분'. 정해 둔 물음은 남긴 검사에 걸리지 않는다(유도 꼴 아님 · '그 뒤' 물음 아님)
    assert S.sub_fixed("신뢰형성", T_Q, "Jessica", tails=[], leader_texts=["옆 부서 과장과 마감 날짜를 두고 따로 만났습니다."])[1] == S.TRUST_TAIL["formal"].format(who="그분")
    for reg in ("formal", "polite"):
        q = S.TRUST_TAIL[reg].format(who="그 팀원")
        assert S.text_issues("네.", q, leader_texts=[T_ANS], case_qs=[], asked=set(), plan="own") == [] and not S.lead_question(q) and not S.then_question(q), q
    sysk = dict(sub_name="신뢰형성", can_close=False, prior=False, then_asked=False, single_tail=False)
    assert S.TRUST_LINE not in S.build_system("mid", "Jessica", **sysk) and S.TRUST_LINE in S.build_system("mid", "Jessica", trust_ask=True, **sysk)
