"""(2026-12-11 P26-9) ③ 대화 단계 1단계 — 5점 척도(FM_SCALE5=1)에서 코치가 보는 기준·묻는 방향·열린 꼴·여는 질문 앞 절.

스위치가 꺼져 있으면 코치 지시문·입력·넘어가는 턴의 조립이 수정 전(4e49d79)과 글자까지 같아야 한다. Haiku 경로는 고치지 않았다.
LLM 호출 없음. 실행: pytest tests/test_p26_9.py
"""
import asyncio
import hashlib
import itertools
import json
import os
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project.data import scale5 as S5  # noqa: E402
from diag_project.services import bei_engine as B  # noqa: E402
from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402

SIX = {"자기인식", "회복탄력성", "중심성", "신뢰형성", "동기부여", "공감(감성지능)"}
# 질문에 대지 않기로 한 기준 낱말 — 새로 넣은 지시 줄에도 쓰지 않는다(지시문의 낱말은 코치의 말로 옮겨 간다)
CRITERION_WORDS = ("주기", "기록", "정착", "자리 잡", "팀의 방식")


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


def _off(monkeypatch):
    monkeypatch.delenv("FM_SCALE5", raising=False)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)


# ── 꺼짐 = 수정 전과 글자까지 같다 ─────────────────────────────────────────────────────────────────────────
def _collect(mod) -> dict:
    """코치 지시문·입력을 조합별로 모은다(해시) — 수정 전 모듈(4e49d79)을 같은 함수로 돌려 얻은 값과 견준다.
    사례 중간·마무리·라포·영역 정의 × 코치 일곱(없음 포함) × 표지 32가지 × 확산 계획 여덟, 종전 표지 조합, 26개 하위역량의 입력, Haiku 경로의 지시문."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    h = lambda x: hashlib.sha256(x.encode("utf-8")).hexdigest()[:16]      # noqa: E731
    out = {}
    for kind in ("mid", "wrap", "rapport", "align"):
        for pn in ("Ella", "Jessica", "Olivia", "Daniel", "Michael", "Lucas", None):
            for cc, st, pr, tl, hard in itertools.product((False, True), repeat=5):
                for plan in (None, "best", "own", "ops", "done", "free", "none", "prior"):
                    out[f"sys|{kind}|{pn}|{cc}{st}{pr}{tl}{hard}|{plan}"] = h(mod.build_system_s(
                        kind, pn, can_close=cc, single_tail=st, prior=pr, tail_levels=tl, plan=plan, hard=hard))
            for sp, ts, so in itertools.product((False, True), (False, True), ("", "tail", "wrap", "mid")):
                out[f"sysl|{kind}|{pn}|{sp}{ts}{so}"] = h(mod.build_system_s(kind, pn, single_tail=True, spread=sp, tail_spread=ts, spread_ops=so))
    case = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난 분기에 팀 회의 방식을 바꿨습니다.")]
    for ch, comp in F.items():
        for sub in [v["name"] for v in comp["indicators"].values()] + [None]:
            for kind in ("mid", "wrap"):
                for prior in (None, "앞에서 한 말"):
                    out[f"usr|{ch}|{sub}|{kind}|{prior}"] = h(mod.build_user_s(
                        kind, chapter=ch, sub_name=sub, case=case, prior=prior, tail_levels=mod.tail_levels_block(ch, sub), recvs=["그러셨군요."], note="다시"))
            out[f"lvl|{ch}|{sub}"] = h(mod.level_block(ch, sub))
            out[f"tl|{ch}|{sub}"] = h(mod.tail_levels_block(ch, sub))
    for kind in ("rapport", "align"):
        out[f"usr|{kind}"] = h(mod.build_user_s(kind, case=case, next_q="다음 질문입니까?"))
    for name in ("S_COMMON", "PRIOR_LINE", "SHORT_TAIL_LINE", "TAIL_LEVELS_LINE", "BEST_SCOPE_LINE", "SPREAD_FREE_LINE", "SINGLE_TAIL_LINE", "ONE_ASK_LINE"):
        out[f"const|{name}"] = h(getattr(mod, name))
    for k in ("mid", "wrap", "rapport", "align"):
        out[f"const|S_KIND|{k}"] = h(mod.S_KIND[k])
    texts = ([], ["다른 부서에서도 그 양식을 씁니다."], ["제가 다른 부서에 제안해서 다른 부서에서도 그 양식을 씁니다."])
    for i, sub, mode, bn in itertools.product(range(3), ("자기인식", "신뢰형성", "권한위임", None), ("mid", "wrap"), (None, 0, 1)):
        out[f"plan|{i}|{sub}|{mode}|{bn}"] = mod.spread_plan(texts[i], sub, mode=mode, beyond_n=bn)
    for kind in ("mid", "wrap"):
        for pn in ("Ella", "Jessica"):
            out[f"hsys|{kind}|{pn}"] = h(mod.build_system(kind, pn))
    return out


def _digest(mod) -> str:
    return hashlib.sha256(json.dumps(_collect(mod), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


# 수정 전(4e49d79)의 coach_v2 를 _collect 로 돌린 값 — 스위치 꺼짐 / 중간 점수(FM_HALF_LEVEL=1) / 5점 척도(FM_SCALE5=1, 그때는 대화 쪽이 스위치를 보지 않았다)
OLD_OFF = "28793c251db1e041ebe08c8fb6d6d397c2b74e57deecca68e2ef80e303bccf4e"
OLD_HALF = "d559c8bd36dc5ce4f551223dc06f5fd6fe61af44c4b90c63f9c0435f6a98e56d"
OLD_S5 = "28793c251db1e041ebe08c8fb6d6d397c2b74e57deecca68e2ef80e303bccf4e"


def test_p269_off_prompts_are_identical_to_before(monkeypatch):
    _off(monkeypatch)
    assert _digest(V) == OLD_OFF
    monkeypatch.setenv("FM_HALF_LEVEL", "1")
    assert _digest(V) == OLD_HALF


def test_p269_on_changes_only_sonnet_case_turns(monkeypatch):
    """켜면 Sonnet 경로의 사례 중간·마무리 턴 지시문과 그 입력만 달라진다 — 라포·영역 정의·Haiku 경로·종전 상수·종전 함수는 그대로."""
    _off(monkeypatch)
    off = _collect(V)
    _on(monkeypatch)
    on = _collect(V)
    assert _digest(V) != OLD_S5
    diff = {k.split("|")[0] + "|" + k.split("|")[1] for k in off if off[k] != on[k]}
    assert {x.split("|")[0] for x in diff} == {"sys", "sysl", "usr"}
    assert not any(x.endswith(("|rapport", "|align")) for x in diff), diff
    assert all(off[k] == on[k] for k in off if k.split("|")[0] in ("lvl", "tl", "const", "plan", "hsys"))


# ── ① 코치가 보는 기준 ────────────────────────────────────────────────────────────────────────────────────
def test_p269_level_block_is_the_5scale_table(monkeypatch):
    _on(monkeypatch)
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    for ch, comp in F.items():
        for sub in [v["name"] for v in comp["indicators"].values()]:
            blk = V.level_block_s5(ch, sub)
            assert blk.startswith(f"[{sub} — {S5.TYPE_LABELS[S5.SUB_TYPES[sub]]}]")
            for p in ("2.0", "2.5", "3.0", "3.5", "4.0", "4.5", "5.0"):
                assert f"  {p}: {S5.CRITERIA[sub][p]}" in blk      # 기준 문장은 표(s5-v5)의 글자 그대로
            assert "  1.0: " not in blk and "  1.5: " not in blk and "Lv." not in blk and "(예:" not in blk
            user = V.build_user_s("mid", chapter=ch, sub_name=sub, case=[("user", "답")])
            assert blk in user and "Lv.2 와 Lv.3" not in user and "Lv.3 과 Lv.4" not in user
            # 짧은 사례 입력 — 2.0~4.0 문장
            tl = V.tail_levels_block_s5(ch, sub)
            assert tl.startswith("[이 하위역량의 2.0~4.0 기준 — 코치만 보는 자료]") and f"  4.0: {S5.CRITERIA[sub]['4.0']}" in tl
            assert "  4.5: " not in tl and "  1.5: " not in tl and "Lv." not in tl
    assert V.tail_levels_block_s5("people_management", None) == ""
    # 하위역량이 정해지지 않았으면 그 영역 전체
    blk = V.level_block_s5("self_management", None)
    assert all(f"[{s} — " in blk for s in ("자기인식", "회복탄력성", "중심성"))


def test_p269_condition_lines_follow_the_type(monkeypatch):
    _on(monkeypatch)
    cond = lambda sub: V.level_block_s5(next(c for c, v in _chapters().items() if sub in v), sub).split("[수준을 가르는 조건]\n")[1]      # noqa: E731
    spread = cond("문제해결")
    assert "2.5 와 3.0" in spread and "3.5 와 4.0" in spread and "4.0 과 4.5" in spread and "한 사람 또는 한 건" not in spread
    assert "한 사람 또는 한 건에 적용했으면 3.0" in cond("권한위임")                      # 팀원을 상대로 하는 일곱
    assert "여러 번 또는 여러 상대" in cond("코칭 및 피드백")                              # 3.0 은 그 행동 한 번
    assert "장애에 어떻게 대응했고 목표를 달성했는지" in cond("실행력") and "2.5 와 3.0" not in cond("실행력")
    for sub in SIX:
        c = cond(sub)
        assert "위 4.0 문장에 적힌 것이 리더의 발화에 있을 때만 4.0" in c and "주변 사람의 변화" in c and "다른 부서" not in c
    for sub in ("비전 제시 및 공유", "디지털 활용 능력"):
        assert "위 4.5 문장에 적힌 것이 발화에 있을 때만 4.5" in cond(sub)                 # 4.5 가 팀 밖 확산이 아닌 유형
    for c in (spread, cond("자기인식")):                                                  # 첫 줄·끝 줄은 종전 그대로
        assert c.startswith("  - 리더가 실제로 한 구체 행동(때·상황·한 일)이어야 근거가 된다.") and c.endswith("하나라도 빠지면 한 단계 아래로 본다.")


def _chapters() -> dict:
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    return {ch: [v["name"] for v in comp["indicators"].values()] for ch, comp in F.items()}


# ── ②③④ 묻는 방향 · 열린 꼴 · 여섯 ──────────────────────────────────────────────────────────────────────
def test_p269_system_lines(monkeypatch):
    _on(monkeypatch)
    mid = V.build_system_s("mid", "Jessica", plan="none", hard=False, sub_name="문제해결")
    wrap = V.build_system_s("wrap", "Ella", plan="none", hard=True, sub_name="문제해결")
    for s in (mid, wrap):
        assert V.S5_NO_YN_LINE in s and V.S5_LADDER_LINE in s and V.S5_WORDS_LINE in s and V.S5_DIR_SPREAD in s and V.SPREAD_NONE_LINE in s
        assert "예·아니오로 답이 끝나는 꼴로 묻지 않는다" in s
    assert "그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지 — 이 가운데" in mid and "그 방식이 팀에 남았는지" not in mid
    assert "확인 질문" not in wrap and "무엇을·어떻게·누가·언제로 답하게 되는 질문 한 문장" in wrap
    # 지금의 대화 규칙은 그대로 — 받는 말 + 질문, 코치 자신의 감각·감정 금지, 한 턴 한 물음, 닫음 표지
    # (P26-11 4·8) 5점 척도의 받는 말 지시는 길이·낱말 수를 좁히고 주어 줄을 더한 것(S5_RECV_*)
    assert V.S5_RECV_PLAIN_LINES in mid and V.S5_RECV_HARD_LINES in wrap and V.ONE_ASK_LINE in mid and V.FORMAL_PLAIN_RECV_LINE in mid
    assert V.S_CLOSE_LINE in V.build_system_s("mid", "Ella", can_close=True, plan="none", sub_name="문제해결")
    # 짧은 사례의 꼬리 질문 — 2.0~4.0 기준을 아래 단계부터, 반응을 묻지 않는다는 금지는 남는다
    tail = V.build_system_s("mid", "Ella", single_tail=True, tail_levels=True, plan="none", sub_name="문제해결")
    assert V.SINGLE_TAIL_LINE in tail and V.S5_SHORT_TAIL_LINE in tail and V.S5_TAIL_LEVELS_LINE in tail and V.S5_LADDER_LINE not in tail
    assert V.SHORT_TAIL_LINE not in tail and V.TAIL_LEVELS_LINE not in tail
    # 유형별 방향 — (가)→(나) · 팀원 상대 일곱은 (가)→(마)→(나) · 3.0 이 그 행동 한 번인 둘은 (마)→(나) · 실행력은 머리 줄만
    dir_of = lambda sub, **kw: V.build_system_s("mid", "Ella", plan="none", sub_name=sub, **kw)      # noqa: E731
    assert V.S5_DIR_TEAM_FACING in dir_of("권한위임") and V.S5_DIR_SPREAD not in dir_of("권한위임")
    assert V.S5_DIR_REPEAT in dir_of("의사소통") and "어떻게 나오게 됐는지" not in dir_of("의사소통")
    assert "묻는 방향" not in dir_of("실행력") and V.S5_LADDER_LINE in dir_of("실행력")
    assert V.S5_DIR_SPREAD in dir_of("디지털 활용 능력") and V.S5_DIR_SPREAD in dir_of("전략적 사고")
    for line in (V.S5_DIR_SPREAD, V.S5_DIR_TEAM_FACING):
        assert "어떻게 나오게 됐는지" in line and V._S5_ORIGIN_OPEN in line and "그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지" in line      # (P26-12 판정) 열어서 묻는 것은 된다
    assert "그 뒤에 또 쓴 일을 청한다" in V.S5_DIR_TEAM_FACING and "세어 묻지 않는다" in V.S5_DIR_TEAM_FACING
    # 같은 일을 다시 꺼낸 턴 — 받아들이고 (가)·(나)만(또 쓴 일을 청하지 않는다), 다른 일을 다시 청하지 않는다
    prior = dir_of("권한위임", single_tail=True, tail_levels=True, prior=True)
    assert V.S5_PRIOR_LINE in prior and V.PRIOR_LINE not in prior and V.S5_DIR_SPREAD in prior and V.S5_DIR_TEAM_FACING not in prior
    assert "다른 일을 들려 달라고 다시 청하지 않는다" in V.S5_PRIOR_LINE and "그대로 받아들인다" in V.S5_PRIOR_LINE
    # (다) 리더가 넓힌 일을 말한 뒤 — 그 부서가 지금 어떻게 쓰고 있는지
    use = V.build_system_s("wrap", "Ella", plan="use", sub_name="문제해결")
    assert V.S5_USE_LINE in use and "그 부서가 지금 그것을 어떤 일에 어떻게 쓰고 있는지" in use and "누가 넓혔는지는 다시 묻지 않는다" in use
    assert V.MID_OWN_LINE in V.build_system_s("mid", "Ella", single_tail=True, plan="own", sub_name="문제해결")
    free = V.build_system_s("wrap", "Ella", plan="free", sub_name="문제해결")
    assert V.S5_FREE_LINE in free and "지금 어디에서 쓰이고 있는지" in free and "팀 밖으로 이어졌는지를 물을 수 있다" not in free
    # 새로 넣은 지시 줄에는 질문에 대지 않기로 한 기준 낱말이 없다
    for line in (V.S5_NO_YN_LINE, V.S5_LADDER_LINE, V.S5_TAIL_LEVELS_LINE, V.S5_WORDS_LINE, V.S5_DIR_SPREAD, V.S5_DIR_TEAM_FACING, V.S5_DIR_REPEAT,
                 V.S5_BEST_LINE, V.S5_USE_LINE, V.S5_FREE_LINE, V.S5_PRIOR_LINE, V.S5_SHORT_TAIL_LINE):
        assert not any(w in line for w in CRITERION_WORDS), line


def test_p269_six_get_the_cadence_line(monkeypatch):
    _on(monkeypatch)
    assert {s for s in S5.SUB_TYPES if V.s5_six(s)} == SIX
    for sub in SIX:
        assert V.spread_plan_s5(["다른 부서에서도 그렇게 합니다."], sub, mode="wrap", beyond_n=0) == "best"
        s = V.build_system_s("mid", "Ella", plan="best", sub_name=sub)
        assert V.S5_BEST_LINE in s and V.BEST_SCOPE_LINE not in s and "묻는 방향: 리더가 따른 기준" not in s
    assert "언제 어떻게 하고 있는지" in V.S5_BEST_LINE and "얼마나 됐는지나 하고 나서 남겨 두는 것" in V.S5_BEST_LINE
    assert "팀 밖으로 이어졌는지를 묻지 않는다" in V.S5_BEST_LINE and "계획" not in V.S5_BEST_LINE
    # 종전의 '범위 내 최선형'(자기관리 셋)은 그대로다 — Haiku 경로와 스위치 꺼짐이 쓴다
    assert not V.best_in_scope("신뢰형성") and V.best_in_scope("자기인식")


def test_p269_spread_plan_s5():
    heard, known = ["다른 부서에서도 그 양식을 씁니다."], ["제가 다른 부서에 제안해서 다른 부서에서도 그 양식을 씁니다."]
    assert V.spread_plan_s5(heard, "문제해결", mode="mid") == "own"
    assert V.spread_plan_s5(known, "문제해결", mode="mid") == "use" and V.spread_plan_s5(known, "문제해결", mode="wrap", beyond_n=5) == "use"
    assert V.spread_plan_s5([], "문제해결", mode="wrap", beyond_n=0) == "none"      # (P26-10 2) 고정 마무리 질문(free)은 없앴다
    assert V.spread_plan_s5([], "문제해결", mode="wrap", beyond_n=V.FREE_BEYOND_MAX) == "none"
    assert V.spread_plan_s5([], "문제해결", mode="mid", beyond_n=0) == "none"


class _FakeLLM:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0)


def test_p269_render_s_uses_the_5scale_prompt(monkeypatch):
    _on(monkeypatch)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)
    case = [("model", "권한을 넘겨 맡기신 적, 최근에 있으셨습니까?"), ("user", "작년 가을에 새 과정 하나를 3년 차 팀원에게 예산까지 맡겼습니다.")]
    llm, meta = _FakeLLM(["새 과정을 통째로 맡기셨군요. 어디까지 맡길지는 어떻게 정하셨습니까?"]), {}
    text, how = asyncio.run(V.render_s(llm, mode="mid", chapter="people_management", sub_name="권한위임", case=case, persona_name="Jessica",
                                       meta=meta, single_tail=True, prior="앞에서 한 말"))
    assert how == "llm" and text.endswith("정하셨습니까?") and meta["plan"] == "none"
    call = llm.calls[0]
    assert V.S5_TAIL_LEVELS_LINE in call["system_instruction"] and V.S5_PRIOR_LINE in call["system_instruction"] and V.S5_DIR_SPREAD in call["system_instruction"]
    assert "[이 하위역량의 2.0~4.0 기준 — 코치만 보는 자료]" in call["prompt"] and "[권한위임 — 확산형]" in call["prompt"] and "Lv." not in call["prompt"]
    # 팀 밖으로 넓힌 일을 말한 사례의 마무리 턴 — (다)를 물을 수 있다(이 사례에서 팀 밖을 이미 물었어도)
    case2 = case + [("model", "그 뒤는 어땠습니까?"), ("user", "제가 다른 부서에 제안해서 다른 부서에서도 그 범위표를 씁니다.")]
    #   (P26-10 2) '그 뒤'를 이미 물은 사례(then) — 차례의 맨 끝에 (다)가 들어가고, 고른 번호 표지는 리더에게 나가지 않는다
    llm2, meta2 = _FakeLLM(["다른 부서에까지 제안하셨군요. 그 부서에서는 지금 그 표를 어떤 일에 어떻게 쓰고 있습니까?\n[겨냥 4]"]), {}
    text2, how2 = asyncio.run(V.render_s(llm2, mode="wrap", chapter="people_management", sub_name="권한위임", case=case2, persona_name="Jessica",
                                         meta=meta2, asked=["beyond", "then"], beyond_n=9))
    assert how2 == "llm" and meta2["plan"] == "use" and meta2.get("spread") == 1 and "다른 부서" in text2 and "겨냥" not in text2
    assert meta2["stage"] == "ladder" and meta2["aim"] == "a_use" and V._S5_ITEM["a_use"] in llm2.calls[0]["system_instruction"]


# ── ⑤ 여는 질문 앞 절 ─────────────────────────────────────────────────────────────────────────────────────
def _store(eps: dict, covered: dict) -> dict:
    return {"episodes": eps, "covered": covered}


def _ep(kind, idx, sub, **kw):
    return {"kind": kind, "idx": idx, "opener_sub": sub, "status": "sweep_done", **kw}


def test_p269_other_than_mark_rules():
    ch = "people_management"
    strong = lambda tag: [{"episode": tag, "strength": "strong", "quote": "…"}]      # noqa: E731
    # 강한 근거로 잡혀 있을 때만
    assert B.other_than_mark(_store({ch: [_ep("episode", 1, "갈등관리")]}, {}), ch, "권한위임") is None
    assert B.other_than_mark(_store({ch: [_ep("episode", 1, "갈등관리")]}, {ch: {"동기부여": strong(1)}}), ch, "권한위임") is None
    assert B.other_than_mark(_store({ch: [_ep("episode", 1, "갈등관리")]}, {ch: {"권한위임": [{"episode": 1, "strength": "weak"}]}}), ch, "권한위임") is None
    assert B.other_than_mark(_store({"work_management": [_ep("episode", 1, "x")]}, {"work_management": {"권한위임": strong(1)}}), ch, "권한위임") is None      # 다른 영역
    m = B.other_than_mark(_store({ch: [_ep("episode", 1, "갈등관리"), _ep("sweep", 1, "신뢰형성")]}, {ch: {"권한위임": strong(1) + strong("sweep1")}}), ch, "권한위임")
    assert m == {"tag": "sweep1", "n": 0}                                               # 가장 뒤의 근거 사례 · 이 세션의 첫 번째
    # 바로 앞 여는 질문에 썼으면 쓰지 않는다
    eps = [_ep("episode", 1, "갈등관리"), _ep("sweep", 1, "신뢰형성", other_than={"tag": 1, "n": 0})]
    assert B.other_than_mark(_store({ch: eps}, {ch: {"권한위임": strong(1)}}), ch, "권한위임") is None
    eps.append(_ep("sweep", 2, "팀워크 촉진(협업)"))
    assert B.other_than_mark(_store({ch: eps}, {ch: {"권한위임": strong(1)}}), ch, "권한위임") == {"tag": 1, "n": 1}
    # 영역당 두 번까지
    eps += [_ep("sweep", 3, "권한위임", other_than={"tag": 1, "n": 1}), _ep("sweep", 4, "동기부여")]
    assert B.other_than_mark(_store({ch: eps}, {ch: {"공감(감성지능)": strong(1)}}), ch, "공감(감성지능)") is None
    # 표현 순번은 영역을 넘어 센다 — 영역마다 같은 문장으로 시작하지 않는다
    st = _store({ch: eps, "work_management": [_ep("episode", 1, "업무계획 및 조직력")]}, {"work_management": {"업무분장": strong(1)}})
    assert B.other_than_mark(st, "work_management", "업무분장") == {"tag": 1, "n": 2}
    assert len(set(C1.Q_LEADS)) == len(C1.Q_LEADS) >= 3 and [C1.q_lead(i) for i in range(5)] == list(C1.Q_LEADS) + [C1.Q_LEADS[0]]
    assert C1.Q_LEADS[0] == "앞에서 들려주신 일 말고," and C1.Q_LEAD_AREA_MAX == B.OTHER_THAN_AREA_MAX == 2


def test_p269_bridge_puts_the_lead_before_the_question():
    o = {"closing": "규칙으로 정리하셨군요.", "bridge": "이번에는 일을 맡기는 쪽을 여쭙겠습니다.", "question": "팀원에게 결정까지 맡기신 적, 최근에 있으셨습니까?"}
    meta: dict = {}
    plain = C1._bridge_finish(dict(o), [], meta)
    assert plain == " ".join(o.values()) and meta["question"] == o["question"]          # 앞 절이 없으면 종전 그대로
    meta = {"q_lead": C1.Q_LEADS[0]}
    led = C1._bridge_finish(dict(o), [], meta)
    assert led == f"{o['closing']} {o['bridge']} 앞에서 들려주신 일 말고, {o['question']}"
    assert meta["question"] == f"앞에서 들려주신 일 말고, {o['question']}" and C1.question_only(led, meta["question"]) == meta["question"]
    assert C1.with_lead(None, "질문입니까?") == "질문입니까?" and C1.with_lead("앞 절,", "") == ""


@pytest.mark.parametrize("scale5", [True, False])
def test_p269_stub_route_lead_and_only_reply(client, seed_data, monkeypatch, scale5):
    """스텁 서버 흐름 — 깊은 사례가 다음 하위역량 둘의 강한 근거로 잡혀 있을 때: 첫 여는 질문에만 앞 절이 붙고(연달아 쓰지 않는다),
    '그 일뿐'이라는 답을 받아들여 꼬리 질문 하나 뒤에 닫는다(다른 일을 다시 청하지 않는다). 스위치가 꺼져 있으면 앞 절이 붙지 않고 종전대로 사례 없음."""
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.delenv("FM_REPEAT_OTHER", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    (_on if scale5 else _off)(monkeypatch)
    from sqlalchemy.orm.attributes import flag_modified
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch, subs = "organization_management", ("변화관리(변화지향)", "혁신적 사고")
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}["2"]          # Jessica
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/summary_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p269-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": coach_uuid, "participant_id": login.json()["participant_id"],
                                                          "template_id": "10000000-0000-0000-0000-000000000008", "force_new": True}, headers=hdr)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]

    async def _inject():
        async with async_session() as db:
            s = await db.get(DiagnosisSession, uuid.UUID(sid))
            store = dict(s.self_assessment_data or {})
            cov_all = dict(store.get("covered") or {})
            cov = {k: list(v) for k, v in (cov_all.get(ch) or {}).items()}
            for sub in subs:
                cov[sub] = [{"episode": 1, "strength": "strong", "quote": "설문 의견을 정리해 팀 회의에 가져갔습니다."}]
            cov_all[ch] = cov
            store["covered"] = cov_all
            s.self_assessment_data = store
            flag_modified(s, "self_assessment_data")
            await db.commit()

    async def _read():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})

    coach_text, queue, meta = start.json().get("coach_response_message") or "", list(ONBOARDING), {}
    injected, anchors, log, after_only = False, [], [], None
    for i in range(1, 60):
        instr = meta.get("instruction_used")
        if instr == "EPISODE_OPEN" and not injected:
            client.portal.call(_inject)          # 첫 깊은 사례가 닫힌 뒤 — 그 사례를 뒤의 두 하위역량의 강한 근거로 적어 둔다
            injected = True
        if queue:
            u = queue.pop(0)
        elif instr == "SWEEP_ANCHOR" and meta.get("target") in subs and len(anchors) < 2:
            anchors.append((meta.get("target"), coach_text))
            u = "그 일 말고는 딱히 없습니다. 그 일이 전부입니다."
        else:
            u = asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=instr, target_sub=meta.get("target"),
                                          bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei")))
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        coach_text = body.get("coach_response_message") or ""
        meta = body.get("_phase3a_metadata") or {}
        log.append((instr, u[:30], meta.get("instruction_used"), coach_text[:70]))
        if len(anchors) == 1 and after_only is None and instr == "SWEEP_ANCHOR":
            after_only = (meta.get("instruction_used"), coach_text)
        if body.get("is_topic_completed") and body.get("has_next_chapter"):
            break
    assert injected and len(anchors) == 2, log
    store = client.portal.call(_read)
    eps = {e.get("opener_sub"): e for e in B.episodes(store, ch) if e.get("kind") == "sweep" and not e.get("final_ask")}
    gl = [g for g in (store.get("guard_log") or []) if isinstance(g, dict)]
    (sub1, text1), (sub2, text2) = anchors
    if not scale5:
        # 꺼짐 — 앞 절이 없고, 없다는 답은 종전대로 사례 없음(꼬리 질문 없이 다음으로)
        assert not any(l in t for l in C1.Q_LEADS for _, t in anchors) and not any(g.get("q_lead") or g.get("other_than") for g in gl)
        assert all(not e.get("other_than") for e in eps.values()) and eps[sub1].get("status") == "no_case" and eps[sub1].get("repeat_of") is None
        assert after_only[0] != "SWEEP_FOLLOWUP"
        return
    # 켜짐 — 첫 하위역량의 여는 질문에만 앞 절(연달아 쓰지 않는다)
    # (P26-13 6) 앞 절을 붙이면 60자를 넘는 질문 — 앞 절은 질문 앞의 한 문장으로 놓인다
    assert C1.Q_LEAD_SENTENCES["formal"][0] in text1 and not any(l in text2 for l in C1.Q_LEADS), anchors
    assert eps[sub1].get("other_than") == {"tag": 1, "n": 0} and not eps[sub2].get("other_than")
    # '그 일뿐' — 받아들이고(같은 일 기록 = 근거 사례 1), 다른 일을 다시 청하지 않고 꼬리 질문 하나, 그 답 뒤에 닫힘
    assert after_only[0] == "SWEEP_FOLLOWUP" and "말고" not in after_only[1], after_only
    assert eps[sub1].get("repeat_of") == 1 and int(eps[sub1].get("leader_turns") or 0) == 2 and eps[sub1].get("status") in ("sweep_done", "no_case"), eps[sub1]
    assert [g.get("other_than") for g in gl if g.get("other_than")][0] == "only" and sum(1 for g in gl if g.get("q_lead")) == 1
    assert any(g.get("repeat_accept") and g.get("other_than") == "only" for g in gl)
    # 앞 절 없이 물은 둘째 하위역량의 없다는 답은 종전대로 사례 없음
    assert eps[sub2].get("status") == "no_case" and eps[sub2].get("repeat_of") is None
