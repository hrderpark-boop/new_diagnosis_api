"""(2026-12-03 P23-3) push 전 마지막 정리 — 합쇼체 코치의 받는 말(라포·영역 정의) · 해요체 코치의 인사 고정 문구 · 받는 말의 조각 토막 ·
영역 요약 재료(같은 일 합치기·최대 세 사례)와 지시문 · 점검 도구(같은 답 안내·낱말 없는 확산 질문·받는 말 자리의 '-군요'). LLM 호출 없음."""
import asyncio
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class _LLM:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.outs.pop(0)


# ── 1. 합쇼체 코치의 받는 말 — 단정 꼴을 쓰지 않고 '-시군요 / -계시는군요' ──────────────────────────────────────
def test_p23c_formal_receive_is_not_an_assertion(monkeypatch):
    from diag_project.services import coach_v2 as V
    from diag_project.services import intro_messages as IM
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    # 단정 꼴 판별과 '-군요' 꼴로 바꾸기(표에 있는 끝만)
    for src, out in (("영업 3팀을 맡고 계십니다.", "영업 3팀을 맡고 계시는군요."), ("품질 담당 파트장이십니다.", "품질 담당 파트장이시군요."),
                     ("고객을 지키는 일로 보십니다.", "고객을 지키는 일로 보시는군요."), ("아침부터 현장에 다녀오셨습니다.", "아침부터 현장에 다녀오셨군요.")):
        assert V.recv_assert(src) and V.soften_assert(src) == out and not V.recv_assert(out), src
    assert V.recv_assert("현장을 직접 도십니다.") and V.soften_assert("현장을 직접 도십니다.") == "현장을 직접 도십니다."      # 표에 없는 끝 — 다시 쓰게 한다
    for ok in ("네, 잘 들었습니다.", "그런 날도 있지요.", "바쁜 하루셨군요.", "어떤 일을 맡고 계십니까?"):
        assert not V.recv_assert(ok) and V.soften_assert(ok) == ok, ok
    # 지시문 — 받는 말 두 자리(라포·영역 정의)에는 세 코치 모두 '-군요' 꼴을 여는 줄, 사례 턴에는 종전의 합쇼체 줄(Jessica·Daniel)
    for p in ("Jessica", "Daniel", "Lucas"):
        for kind in ("rapport", "align"):
            sysm = V.build_system_s(kind, p)
            assert V.RECV_SOFT_LINE.strip() in sysm and V.FORMAL_RECV_LINE.strip() not in sysm, (p, kind)
        assert V.RECV_SOFT_LINE.strip() not in V.build_system_s("mid", p) and V.RECV_SOFT_LINE.strip() not in V.build_system_s("wrap", p)
    assert V.FORMAL_RECV_LINE.strip() in V.build_system_s("mid", "Jessica") and V.FORMAL_RECV_LINE.strip() in V.build_system_s("wrap", "Daniel")
    for p in ("Ella", "Olivia", "Michael"):
        assert V.RECV_SOFT_LINE.strip() not in V.build_system_s("rapport", p) and V.RECV_SOFT_LINE.strip() not in V.build_system_s("align", p)
    # 받는 말 호출 — '-군요'는 그대로, 단정 꼴은 '-군요' 꼴로, 표에 없는 단정 꼴은 사유를 넘겨 한 번 다시 쓴다
    hist = [("model", "평소 어떤 일을 맡고 계십니까?"), ("user", "생산관리 파트장. 여섯 명. 공정 일정 짭니다")]
    for p in ("Jessica", "Daniel", "Lucas"):
        assert asyncio.run(V.render_receive_s(_LLM(["생산관리 파트를 맡고 계시는군요."]), kind="rapport", history=hist, persona_name=p)) == ("생산관리 파트를 맡고 계시는군요.", "llm")
        assert asyncio.run(V.render_receive_s(_LLM(["생산관리 파트장이십니다."]), kind="rapport", history=hist, persona_name=p)) == ("생산관리 파트장이시군요.", "llm")
        llm = _LLM(["공정 일정을 직접 짜십니다.", "공정 일정을 직접 짜시는군요."])
        assert asyncio.run(V.render_receive_s(llm, kind="rapport", history=hist, persona_name=p)) == ("공정 일정을 직접 짜시는군요.", "llm_retry")
        assert "단정" in llm.calls[1]["prompt"]
        assert asyncio.run(V.render_receive_s(_LLM(["공정 일정을 직접 짜십니다."] * 2), kind="align", history=hist, persona_name=p)) == (None, "miss:assert")
    # 해요체 코치의 받는 말은 종전 그대로
    assert asyncio.run(V.render_receive_s(_LLM(["생산관리 파트를 맡고 계시네요."]), kind="rapport", history=hist, persona_name="Ella")) == ("생산관리 파트를 맡고 계시네요.", "llm")
    # 사례 턴의 말투 맞춤은 종전 그대로('-군요'도 합쇼체로) — keep_gunyo 는 받는 말 자리에서만
    assert V.fit_register("Jessica", "그 일로 보시는군요.") == "그 일로 보십니다." and V.fit_register("Jessica", "그 일로 보시는군요.", keep_gunyo=True) == "그 일로 보시는군요."
    # 고정 문구 — 영역 정의의 고정 받는 말 3개씩과 인용 폴백은 '-군요' 꼴, Daniel 의 변주는 그대로 통한다
    for p in ("Jessica", "Daniel"):
        assert IM.ALIGN_FIXED_RECEIVE[p] == ["그렇게 보고 계시군요.", "그런 일로 보고 계시는군요.", "리더님께서는 그렇게 정리하고 계시군요."]
        assert IM.PERSONA_LINES[p]["align_receive_quote"] == "{quote_rago} 보시는군요."
    assert V._receive_check_s("그런 날도 있지요.", "Daniel", ["그냥 그래"]) == "ok"


# ── 2. 해요체 코치의 인사 고정 문구 ─────────────────────────────────────────────────────────────────────────
def test_p23c_polite_greeting_lines_are_haeyo():
    from diag_project.services import time_greeting as T
    from diag_project.services.persona_register import is_formal_statement
    from diag_project.services.output_guard import split_sentences
    for coach, be in (("Ella", "예요"), ("Olivia", "예요"), ("Michael", "이에요"), ("Michael (마이클)", "이에요"), ("Ella (엘라)", "예요")):
        first = T.build_rapport_greeting(coach)
        assert first.startswith(f"반가워요, 리더님. 오늘 진단을 함께할 코치 {coach}{be}. 리더십 진단 세션에 오신 것을 진심으로 환영해요."), first
        assert not [s for s in split_sentences(first) if is_formal_statement(s)], first
        named = T.build_rapport_first_turn_response("서윤", "오후", persona_name=coach)
        assert named.startswith("반가워요, 서윤 리더님! ") and "반갑습니다" not in named
        hostile = T.build_rapport_first_turn_response(None, "오후", is_hostile=True, persona_name=coach)
        assert "않으셔도 돼요." in hostile and "됩니다" not in hostile
    # 합쇼체 코치의 인사는 그대로
    for coach in ("Jessica", "Daniel", "Lucas"):
        assert T.build_rapport_greeting(coach).startswith(f"반갑습니다, 리더님. 오늘 진단을 함께할 코치 {coach}입니다.")
        assert T.build_rapport_first_turn_response("서윤", "오후", persona_name=coach).startswith("반갑습니다, 서윤 리더님. ")


# ── 3. 받는 말의 조각 토막 ─────────────────────────────────────────────────────────────────────────────────
def test_p23c_receive_drops_predicate_less_tail(monkeypatch):
    from diag_project.services import coach_v2 as V
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    assert V.drop_fragment_tail("영업 3팀을 맡고 계시는군요, 다섯 분과 함께요.") == ("영업 3팀을 맡고 계시는군요.", 1)
    assert V.drop_fragment_tail("오전이 길었겠네요, 점심 전까지요.") == ("오전이 길었겠네요.", 1)
    # 서술어가 있는 뒷토막 · 쉼표 앞이 맺은 문장이 아닌 것 · 질문은 손대지 않는다
    for ok in ("오전이 길었겠네요, 고생 많으셨어요.", "네, 그러셨군요.", "아침부터 움직이셨군요, 든든히 드셨기를 바랍니다.", "그 뒤에는, 어떻게 하셨어요?"):
        assert V.drop_fragment_tail(ok) == (ok, 0), ok
    hist = [("model", "평소 어떤 일을 맡고 계세요?"), ("user", "영업 3팀 팀장이고 다섯 명이랑 일해요")]
    out = asyncio.run(V.render_receive_s(_LLM(["영업 3팀을 맡고 계시는군요, 다섯 분과 함께요."]), kind="rapport", history=hist, persona_name="Ella"))
    assert out == ("영업 3팀을 맡고 계시는군요.", "llm")


# ── 4. 영역 요약 — 같은 일은 한 줄로, 최대 세 사례 · 지시문 ─────────────────────────────────────────────────
def _item(idx, kind, context, action="", result="", repeat_of=None):
    return {"idx": idx, "kind": kind, "repeat_of": repeat_of, "context": context, "action": action, "result": result}


def test_p23c_close_material_merges_same_case_and_caps_three():
    from diag_project.services import close_render as CR
    items = [
        _item(1, "episode", "지난 5월 납품 검사에서 불량이 두 번 연달아 나왔습니다", "검사 기록을 라인별로 다시 뽑아 원인 공정을 좁혔습니다", "6월 불량률이 1.2%로 내려갔습니다"),
        _item(2, "episode", "올해 초 야간조 두 사람이 교대 순서를 두고 다퉜습니다", "두 사람을 따로 불러 각자 이야기를 들었고 교대표를 같이 다시 짜기로 정했습니다"),
        # ① 판별기가 같은 일로 적은 것(repeat_of)
        _item(1, "sweep", "납품 검사 불량 건에서", "협력사에 검사 기준서를 다시 보냈습니다", repeat_of="1"),
        # ② 리더가 답 첫머리에서 앞에 말한 일이라고 밝힌 것(판별 기록 없음)
        _item(2, "sweep", "아까 말씀드린 그 일에서요, 야간조 교대표를 다시 짤 때", "교대표 초안을 제가 먼저 써서 두 사람에게 보여 줬습니다"),
        # ③ 상황 문장이 앞 사례와 거의 같은 것(판별 기록 없음)
        _item(3, "sweep", "지난 5월 납품 검사에서 불량이 두 번 연달아 나왔을 때가 그런 일이었습니다", "검사 기록을 라인별로 다시 뽑아 원인 공정을 좁혔습니다"),
        _item(4, "sweep", "신입 한 명이 설비 점검표를 자주 빠뜨렸습니다", "점검표를 설비 옆에 붙여 두게 했습니다"),
        _item(5, "sweep", "분기 회의 자료가 늘 전날 밤에야 모였습니다", "자료 마감일을 사흘 앞으로 당겼습니다"),
    ]
    out = CR.merge_same_case(items)
    assert [(x["kind"], x["idx"]) for x in out] == [("episode", 1), ("episode", 2), ("sweep", 4)]      # 같은 일 셋이 합쳐지고, 앞에서부터 세 사례
    one, two = out[0], out[1]
    assert one["context"].startswith("지난 5월 납품 검사") and "협력사에 검사 기준서를 다시 보냈습니다" in one["action"]
    assert one["action"].count("검사 기록을 라인별로") == 1                                              # 원래 행동과 같은 말은 다시 잇지 않는다
    assert two["context"].startswith("올해 초 야간조") and "교대표 초안을 제가 먼저 써서" in two["action"] and "아까 말씀드린" not in CR._material(out)
    assert len(CR.merge_same_case(items, max_cases=99)) == 4 and all("_c" not in x for x in out)
    # 다른 일은 합치지 않는다(같은 낱말 몇 개가 겹치는 정도)
    apart = [_item(1, "episode", "공정 개편 때 경험이 적은 반원에게 설비 이설을 맡겼습니다", "확인할 항목만 같이 정리했습니다"),
             _item(1, "sweep", "공정 개편 일정이 몰려 반 분위기가 가라앉은 적이 있습니다", "급하지 않은 점검을 뒤로 미뤘습니다")]
    assert len(CR.merge_same_case(apart)) == 2
    assert CR.merge_same_case([]) == [] and CR.merge_same_case(None) == []


def test_p23c_close_summary_prompt_and_said_before(monkeypatch):
    from diag_project.services import close_render as CR
    src = inspect.getsource(CR.render_close_summary)
    for must in ("한 줄은 한 문장으로만", "이미 한 일로 바꿔 쓰지 않는다", "꾸미는 말을 보태지 않는다", "숫자는 재료에 적힌 그대로만", "앞에서 말했다는 식으로 가리키지 않고"):
        assert must in src, must
    out = CR.clean_close_summary("리더님은 3월에 교대표를 다시 짜셨어요. 아까 말씀하신 검사 건에서는 기록을 라인별로 다시 뽑으셨어요.", 2)
    assert "아까" not in out and out.endswith("검사 건에서는 기록을 라인별로 다시 뽑으셨어요.")
    # 재료가 한 줄(한 사례)이면 한 문장을 청한다
    llm = _LLM(["리더님은 5월에 검사 기록을 라인별로 다시 뽑으셨어요."])
    eps = [_item(1, "episode", "지난 5월 납품 검사에서 불량이 두 번 나왔습니다", "검사 기록을 라인별로 다시 뽑았습니다")]
    text, n = asyncio.run(CR.render_close_summary(llm, episodes=eps, persona_name="Ella"))
    assert n == 1 and text.startswith("리더님은 5월에") and "한 문장으로(길면 두 문장)" in llm.calls[0]["prompt"] and "한 가지만" in llm.calls[0]["prompt"]
    # 호출부 — 재료를 합친 뒤 세 사례까지만 넘긴다
    route = (ROOT / "diag_project" / "routes" / "diagnoses.py").read_text()
    assert "merge_same_case" in route and '"repeat_of": e.get("repeat_of")' in route and "_uniq_m[:_cmc_m]" in route


# ── 5. 점검 도구 ───────────────────────────────────────────────────────────────────────────────────────────
def test_p23c_regression_tool_counts():
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC
    from diag_project.services.intro_messages import repeat_notice_line

    def m(t, instr, text, v2=None, plan=None):
        return {"t": t, "role": "model", "chapter": "work_management", "instr": instr, "content": text,
                "guard": ({"v2": v2, "v2_meta": {"plan": plan}} if v2 else {})}

    def u(t, text):
        return {"t": t, "role": "user", "chapter": "work_management", "instr": None, "content": text}

    heard = "점검표를 만들어 반에서 쓰고 있고, 지금은 다른 부서 두 곳도 그 점검표를 씁니다."

    def rows_for(coach):
        return [m(0, "RAPPORT_BUILDING", "반갑습니다."), u(1, "생산관리 파트장입니다"),
                m(1, "RAPPORT_BUILDING", "생산관리 파트를 맡고 계시는군요. 이번 진단에서 기대하시는 바가 있으십니까?"), u(2, "일을 틀로 만드는 일입니다."),
                m(2, "COMPETENCY_ALIGN", "그런 일로 보고 계시는군요. 최근에 일하는 방식을 고쳐 본 일이 있습니까?"), u(3, heard),
                # 팀 밖 낱말 없이 물은 확산 질문(계획 own)
                m(3, "EPISODE_PROBE", "그 점검표가 거기까지 들어가는 동안 리더님이 직접 하신 일은 무엇입니까?", "mid", "own"), u(4, "제가 공장장 회의에 가져갔습니다."),
                m(4, "SWEEP_ANCHOR", "일을 나눠 본 적이 있습니까?"), u(5, "같은 이야기입니다."),
                m(5, "INPUT_DUPLICATE", f"{repeat_notice_line(coach)} 일을 나눠 본 적이 있습니까?"), u(6, "없습니다."),
                m(6, "EPISODE_PROBE", "그 일은 잘 풀렸군요. 그때 무엇을 하셨습니까?", "mid", "none")]

    v = RC.v2_stats({"rows": rows_for("Jessica"), "ledger": {}, "guard_log": [], "status": "completed", "turns": 6}, {"episodes": []}, "", "Jessica")
    assert (v["sp_said_n"], v["sp_asked_n"], v["sp_unprompted_n"]) == (1, 1, 0)       # 낱말 없이 물은 것도 물은 것으로 센다
    assert v["leak_n"] == 0, v["leak_list"]                                            # 같은 답 안내 고정 문구는 누설이 아니다
    assert v["register2_n"] == 1 and "잘 풀렸군요" in v["register2_list"][0]           # 받는 말 두 자리의 '-군요'는 세지 않고, 사례 턴의 것은 센다
    for coach in ("Ella", "Olivia", "Michael", "Daniel", "Lucas"):
        v = RC.v2_stats({"rows": rows_for(coach), "ledger": {}, "guard_log": [], "status": "completed", "turns": 6}, {"episodes": []}, "", coach)
        assert v["leak_n"] == 0, (coach, v["leak_list"])
