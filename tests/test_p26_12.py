"""(2026-12-11 P26-12) ③ 대화 단계 1단계 다듬기 — 5점 척도(FM_SCALE5=1) · Sonnet 경로.

'그 뒤' 질문을 사례의 성격에 따라 나눔(갈래·틀·실행력·때를 묶는 말·대상 좁히기), 받는 말(겹침 기준을 풂 · 본인의 어려움 · 메모 · 넘어가는 턴 한마디의 주어),
넘어가는 턴(여는 질문은 사전 문안 그대로 · 넘김말은 짧은 한 문장 · 정산·풀이 꼴), 닫기(차례가 빈 턴 · 드러났다고 적은 칸의 확인), 어미가 겹친 꼴(나가는 한 자리),
칸 판정 원문 기록, 시뮬 리더(높임 되받기 · 다시 꺼낼 때 짧게). 스위치가 꺼져 있으면 종전과 같다. LLM 호출 없음.
실행: pytest tests/test_p26_12.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402
from diag_project.services import conjugation as CJ  # noqa: E402

CASE = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난 분기에 팀 회의 방식을 바꿨습니다.")]
TWO = CASE + [("model", "그때 무엇을 하셨습니까?"), ("user", "차례표를 새로 짜서 회의 전날 돌렸습니다.")]
THREE = TWO + [("model", "그 차례표는 요즘은 어떻게 쓰고 계십니까?"), ("user", "분기마다 팀원들이 돌아가며 차례표를 고쳐 옵니다.")]
SUB = "목표설정 및 공유"


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


def _off(monkeypatch):
    monkeypatch.delenv("FM_SCALE5", raising=False)
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


class _FakeLLM:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0)


def _render(llm, **kw):
    meta = {}
    kw.setdefault("chapter", "performance_management")
    kw.setdefault("sub_name", SUB)
    kw.setdefault("persona_name", "Jessica")
    out = asyncio.run(V.render_s(llm, meta=meta, **kw))
    return out[0], out[1], meta


def _j(shown, aim, receive, question):
    return json.dumps({"shown": shown, "aim": aim, "receive": receive, "question": question}, ensure_ascii=False)


# ── 꺼짐 = 종전과 같다 ───────────────────────────────────────────────────────────────────────────────────
def test_p2612_off_keeps_the_old_path(monkeypatch):
    _off(monkeypatch)
    # 받는 말의 낱말 겹침 — 종전 기준 그대로(리더의 낱말 넷을 받으면 걸린다)
    ans = "올해 교육에서도 같은 확인표를 쓰고 있습니다. 교육 사 주 뒤에 상사에게 보내고, 응답을 과정별로 모아 육십 퍼센트에 못 미치는 과정을 다시 봅니다."
    recv = "교육 사 주 뒤에 상사에게 확인표를 보내고 계시군요."
    assert "recv_copy" in V.recv_list_issues([recv], ans, []) and "recv_copy" not in V.recv_list_issues([recv], ans, [], copy_ratio=V.RECV_COPY_RATIO_S5)
    # 넘어가는 턴 — 모델이 쓴 질문이 나가고, 구절로 끝난 넘김말도 그대로다
    o = json.dumps({"closing": "회의 방식을 바꾸셨군요.", "bridge": "사람 이야기로는,", "question": "최근에 팀원과 부딪힌 일은 어떤 것이었습니까?"}, ensure_ascii=False)
    llm, meta = _FakeLLM([o]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, case=CASE, next_q="팀원과 부딪힌 일이 최근에 있었습니까?", persona_name="Jessica"))
    assert how == "llm" and text == "회의 방식을 바꾸셨군요. 사람 이야기로는, 최근에 팀원과 부딪힌 일은 어떤 것이었습니까?" and "q_chars" not in meta
    u = C1._bridge_user(CASE, "다음 질문입니까?", ["앞의 질문?"], [], None)
    for old, new in C1._BRIDGE_S5_SWAPS:
        assert old in u and new not in u
    assert "[앞의 여는 질문들]" in u
    # 차례가 빈 턴 — 모델을 부른다(코드가 닫지 않는다)
    llm = _FakeLLM(["차례표를 고쳐 오는군요. 그 차례표에서 가장 먼저 바꾼 것은 무엇이었습니까?"])
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then", "a_origin", "a_again", "a_team"], can_close=True)
    assert len(llm.calls) == 1 and "empty_close" not in meta
    # 나가는 자리의 거름은 5점 척도에서만 건다(호출 쪽 조건) — 함수 자체는 스위치를 보지 않는다
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert "if _cv2.s5_on() and _cv2.sonnet() and system_override_text is None and not _llm_error and (clean_reply or \"\").strip():\n        clean_reply, _ec_out = _cv2.gate_clash(clean_reply)" in src


# ── 판정: '누가 어떻게 정했는지'는 열어서 물을 수 있다 ───────────────────────────────────────────────────
def test_p2612_origin_may_be_asked_openly():
    for t in (V._S5_ITEM["a_origin"], V._S5_GA):
        assert "누가 어떻게 정했는지를 열어서 묻는 것은 된다" in t and "코치가 질문에 먼저 넣어 묻지 않는다" in t


# ── 판정: 어미가 겹친 꼴 ─────────────────────────────────────────────────────────────────────────────────
def test_p2612_ending_clash_shapes_and_gate():
    bad = {"세 건을 한데 묶으셨시네요.": "past_si", "먼저 만나셨시군요.": "past_si", "직접 했시니 아시겠습니다.": "past_si", "그렇게 하시는 거시네요.": "geosi",
           "그렇군요네요.": "end_end", "제가 했습니다요.": "end_dup", "그때 계시셨습니까?": "hon_dup", "그 일을 하시셨군요.": "hon_dup"}
    for t, kind in bad.items():
        assert CJ.ending_clash(t) == kind and V.ending_clash(t) == kind and V.broken_end(t), t
    ok = ["세 건을 한데 묶으셨네요.", "먼저 만나셨군요.", "직접 정하셨습니다.", "그때 계셨습니까?", "있으시면 말씀해 주십시오.", "다시 시작하셨군요.", "손님을 모시셨습니다.",
          "차를 드시셨습니까?", "있으셨습니까?", "그렇게 보셨는지요.", "무엇을 가장 먼저 하셨습니까?", "그 표는 요즘 누가 어떻게 쓰고 있습니까?", "잘 들었습니다. 감사합니다."]
    for t in ok:
        assert CJ.ending_clash(t) is None, t
    # 꺼진 경로가 쓰는 검사(bad_form)는 건드리지 않았다
    assert CJ.bad_form("세 건을 한데 묶으셨네요.") is None
    # 나가는 자리 — 그 꼴이 든 평서문은 떼고, 질문에 남은 것은 그대로 두고 기록한다
    assert V.gate_clash("초안을 묶으셨시네요. 그 뒤로 무엇이 달라졌습니까?") == ("그 뒤로 무엇이 달라졌습니까?", "past_si:cut1")
    assert V.gate_clash("초안을 묶으셨네요. 그 뒤로 무엇이 달라졌습니까?") == ("초안을 묶으셨네요. 그 뒤로 무엇이 달라졌습니까?", None)
    assert V.gate_clash("그때 계시셨습니까?") == ("그때 계시셨습니까?", "hon_dup:left")
    assert V.gate_clash("묶으셨시네요.") == ("묶으셨시네요.", "past_si:left")      # 다 떼면 빈 말이 된다 — 그대로 두고 기록한다
    two = "첫째 줄입니다.\n초안을 묶으셨시네요. 무엇이 달라졌습니까?"
    assert V.gate_clash(two) == ("첫째 줄입니다.\n무엇이 달라졌습니까?", "past_si:cut1")
    assert V.gate_clash("") == ("", None) and V.gate_clash(None) == ("", None)


# ── 1. '그 뒤' 질문을 사례의 성격에 따라 ─────────────────────────────────────────────────────────────────
def test_p2612_then_lines_by_nature(monkeypatch):
    _on(monkeypatch)
    sy = lambda sub, **ctx: V.build_system_s("mid", "Jessica", plan="none", hard=False, sub_name=sub, s5_ctx={"stage": "then", **ctx})      # noqa: E731
    base = sy(SUB)
    head, tail = V.S5_THEN_LINES.split(V._S5_THEN_SLOT)
    assert head in base and tail in base and V._S5_THEN_SLOT not in base and "이 영역에서는 다음 틀을" not in base
    # (P26-14 2) 갈래를 버리고 꼴 하나로 — 전제를 깔지 않고, 다음 번은 조건을 달아, 한 상대·한 건으로 좁히지 않는다
    assert "정해 두고 되풀이하는 일이면" not in base and "어느 때 한 번 벌어진 일이나 한 번 내린 결정이면" not in base and "지어서 짚지 않는다" in base
    assert "묻는 꼴은 하나다" in base and "전제를 깔지 않는다" in base and "조건을 달아 묻는다" in base and "한 상대, 한 사람, 그 한 건으로 물음을 좁히지 않는다" in base
    assert "분기나 반기처럼 때를 묶어 부르는 말은 리더가 이 일에서 쓴 것만 쓴다" in base
    # 문안 보기는 넣지 않는다 — 갈래와 방향만(물음표로 끝나는 완성 문장이 없다)
    assert "?" not in V.S5_THEN_LINES and "?" not in V.S5_THEN_EXEC_LINES and "?" not in V.then_pick_lines([n for n, _ in V.THEN_FRAMES])
    # 닫힌 틀이 있으면 그 틀의 이름이 아니라 뜻으로 알린다
    full = sy(SUB, then_full=["계속"])
    assert V.then_pick_lines(["계속"]) in full and V.THEN_FRAME_LABEL["계속"] in full and V.THEN_FRAME_LABEL["달라짐"] not in full
    # 실행력 — 그 일이 어떻게 마무리됐는지. '그 뒤 지금'을 묻지 않는다(닫힌 틀 줄도 붙지 않는다)
    ex = sy("실행력", then_full=["계속"])
    assert V.S5_THEN_EXEC_LINES in ex and head not in ex and "이 영역에서는 다음 틀을" not in ex and "요즘은 어떻게 하고 있는지는 묻지 않는다" in ex
    wrap = V.build_system_s("wrap", "Jessica", plan="none", hard=False, sub_name="실행력", s5_ctx={"stage": "then"})
    assert V.S5_THEN_EXEC_LINES in wrap and head not in wrap


def test_p2612_then_frames_and_half_rule():
    kinds = {"그 확인표는 올해 교육에서는 어떻게 쓰고 계십니까?": "계속", "그 회의는 요즘 누가 어떻게 열고 있습니까?": "계속", "그 일 뒤로 무엇이 달라졌습니까?": "달라짐",
             "그 뒤에 팀에서 바뀐 것은 무엇입니까?": "달라짐", "그다음에 같은 일이 생겼을 때는 어떻게 하셨습니까?": "그다음", "비슷한 일이 다시 생겼을 때는 어떻게 하셨습니까?": "그다음",
             "그 과정은 결국 어떻게 마무리됐습니까?": "마무리", "그 일은 그 뒤 어떻게 됐습니까?": "마무리", "그 뒤의 이야기를 들려주시겠습니까?": "그 밖"}
    for q, k in kinds.items():
        assert V.then_kind(q) == k, q
    assert [n for n, _ in V.THEN_FRAMES] == ["그다음", "달라짐", "마무리", "계속"] and set(V.THEN_FRAME_LABEL) == {n for n, _ in V.THEN_FRAMES}
    # 한 영역에서 같은 틀이 절반을 넘지 않게 — 이번에 쓰면 절반을 넘는 틀은 닫는다
    k, d, n = "요즘은 어떻게 하고 계십니까?", "무엇이 달라졌습니까?", "그다음에는 어떻게 하셨습니까?"
    assert V.then_full([]) == [] and V.then_full(None) == []
    assert V.then_full([k]) == ["계속"]                                  # 둘째도 같은 틀이면 둘 가운데 둘
    assert V.then_full([k, d]) == ["달라짐", "계속"]                      # 셋 가운데 둘
    assert V.then_full([k, d, n]) == []                                  # 넷 가운데 둘 — 절반은 된다
    assert V.then_full([k, k, d, n]) == ["계속"] and V.then_full([k, d, n, "그 밖의 질문입니까?"]) == []
    # 어느 순서로 쌓여도 닫히지 않은 틀이 남고, 틀을 지켜 쓰면 절반을 넘지 않는다
    import itertools
    for seq in itertools.product((k, d, n), repeat=5):
        used: list[str] = []
        for q in seq:
            full = V.then_full(used)
            assert len(full) < len(V.THEN_FRAMES)
            used.append(q if not V.then_frame(q, full) else next(x for x in (k, d, n) if not V.then_frame(x, full)))
        cnt = [sum(1 for q in used if V.then_kind(q) == name) for name, _ in V.THEN_FRAMES]
        assert max(cnt) * 2 <= len(used) + 1, used
    assert V.then_frame(k, ["계속"]) and not V.then_frame(d, ["계속"]) and not V.then_frame(k, []) and not V.then_frame(k)


def test_p2612_then_checks_exec_time_narrow():
    # 실행력 — 끝을 가리키는 말이 있어야 하고, '요즘은 어떻게 하고 있는지'는 걸린다
    assert not V.then_miss("그 과정은 결국 어떻게 마무리됐습니까?", exec_then=True) and not V.then_miss("처음 잡은 일정은 끝에 어떻게 됐습니까?", exec_then=True)
    assert V.then_miss("그 방식은 요즘은 어떻게 하고 계십니까?", exec_then=True) and V.then_miss("그때 무엇을 먼저 하셨습니까?", exec_then=True)
    assert V.then_miss("그 일정표는 올해는 어떻게 쓰고 계십니까?", exec_then=True)
    # 그 밖의 하위역량 — 마무리만 물으면 그 뒤를 묻지 않은 것이다(종전 그대로)
    assert V.then_miss("그 과정은 결국 어떻게 마무리됐습니까?") and not V.then_miss("그 일 뒤로 무엇이 달라졌습니까?")
    # 때를 묶어 부르는 말 — 리더가 이 일에서 쓴 것만
    assert V.then_time("그 표는 이번 분기에는 어떻게 쓰고 계십니까?", ["작년 가을에 표를 만들었습니다."])
    assert not V.then_time("그 표는 이번 분기에는 어떻게 쓰고 계십니까?", ["지난 분기에 표를 만들었습니다."])
    assert V.then_time("하반기에는 그 회의를 어떻게 하셨습니까?", "올해 초에 시작했습니다.") and not V.then_time("그 표는 올해는 어떻게 쓰고 계십니까?", [])
    # 대상을 좁히는 꼴 — '다른 ○○' 말고 '팀원 한 사람에게' 류까지(리더가 그 낱말을 썼어도 답의 범위를 좁힌다)
    said = ["팀원 한 사람과 계획을 세웠습니다."]
    for q in ("그 계획은 요즘 팀원 한 사람에게 어떻게 쓰고 계십니까?", "그 방식은 올해 팀원 한 사람 한 사람과 어떻게 하고 계십니까?",
              "요즘은 어느 팀원에게 그 방식을 쓰고 계십니까?", "그 표는 요즘 각 회의에서 어떻게 쓰입니까?"):
        assert V.then_narrow(q, said), q
    for q in ("그 계획은 요즘 어떻게 쓰고 계십니까?", "그 팀원은 요즘 그 일을 어떻게 하고 있습니까?", "그 일 뒤로 무엇이 달라졌습니까?"):
        assert not V.then_narrow(q, said), q


def test_p2612_render_s_then_turn(monkeypatch):
    _on(monkeypatch)
    recv = "차례표를 전날 돌리셨군요."
    # (P26-14 2) 이 영역에서 같은 틀을 썼어도 닫지 않는다 — 꼴은 하나이고, 쏠림은 리더가 말한 구체적인 것을 짚어 푼다
    area = ["그 표는 요즘은 어떻게 쓰고 계십니까?"]
    llm = _FakeLLM([f"{recv} 그 차례표는 요즘은 어떻게 돌리고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO, then_area=area)
    assert how == "llm" and meta["then_kind"] == "계속" and not meta.get("then_full") and meta["then_branch"] == "nature"
    assert "이 영역에서는 다음 틀을" not in llm.calls[0]["system_instruction"] and "left" not in meta
    #   달라진 것이 있다고 깔고 물으면 다시 쓴다
    llm = _FakeLLM([f"{recv} 그 일 뒤로 회의에서 무엇이 달라졌습니까?", f"{recv} 그 차례표는 요즘은 어떻게 돌리고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO, then_area=area)
    assert how == "llm_retry" and meta["rewrite"] == "then_presup" and V.S5_NOTES["then_presup"] in llm.calls[1]["prompt"] and text.endswith("돌리고 계십니까?")
    # 첫 질문에는 닫힌 틀이 없다
    llm = _FakeLLM([f"{recv} 그 차례표는 요즘은 어떻게 돌리고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO, then_area=[])
    assert how == "llm" and meta["then_kind"] == "계속" and not meta.get("then_full") and "이 영역에서는 다음 틀을" not in llm.calls[0]["system_instruction"]
    # 리더가 쓰지 않은 '이번 분기에는' → 다시 쓴다. 리더가 분기를 말했으면 그대로
    llm = _FakeLLM([f"{recv} 그 차례표는 이번 분기에는 어떻게 돌리고 계십니까?", f"{recv} 그 차례표는 요즘은 어떻게 돌리고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=[("model", "질문?"), ("user", "작년 가을에 팀 회의 방식을 바꿨습니다.")] + TWO[2:])
    assert how == "llm_retry" and meta["rewrite"] == "then_time" and V.S5_NOTES["then_time"] in llm.calls[1]["prompt"]
    llm = _FakeLLM([f"{recv} 그 차례표는 이번 분기에는 어떻게 돌리고 계십니까?"])
    assert _render(llm, mode="mid", case=TWO)[1] == "llm"
    # 대상을 좁혔다('팀원 한 사람에게') → 다시 쓴다
    llm = _FakeLLM([f"{recv} 그 차례표는 요즘 팀원 한 사람에게 어떻게 돌리고 계십니까?", f"{recv} 그 차례표는 요즘 어떻게 돌리고 계십니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO)
    assert how == "llm_retry" and "then_narrow" in meta["rewrite"].split("+") and "한 사람" not in text      # (P26-14 2) 한 사람으로 좁힌 꼴(then_one)에도 함께 걸린다
    # 실행력 — '요즘은 어떻게'를 물으면 다시 쓴다. 마무리를 물으면 통과하고, 영역의 닫힌 틀과 무관하다
    llm = _FakeLLM([f"{recv} 그 차례표는 요즘은 어떻게 돌리고 계십니까?", f"{recv} 그 회의는 결국 어떻게 마무리됐습니까?"])
    text, how, meta = _render(llm, mode="mid", case=TWO, sub_name="실행력", chapter="work_management", then_area=["그 일은 어떻게 마무리됐습니까?"])
    assert how == "llm_retry" and meta["rewrite"] == "then_miss" and meta["then_branch"] == "exec" and meta["then_kind"] == "마무리"
    assert V.S5_THEN_EXEC_LINES in llm.calls[0]["system_instruction"] and "then_full" not in meta


# ── 2. 받는 말 ────────────────────────────────────────────────────────────────────────────────────────────
def test_p2612_receive_copy_is_relaxed():
    ans = "올해 교육에서도 같은 확인표를 쓰고 있습니다. 교육 사 주 뒤에 상사에게 보내고, 응답을 과정별로 모아 육십 퍼센트에 못 미치는 과정을 다시 봅니다."
    kw = dict(max_eojeol=V.RECV_MAX_EOJEOL_S5, copy_ratio=V.RECV_COPY_RATIO_S5)
    assert V.RECV_MAX_EOJEOL_S5 == 12 and V.RECV_COPY_RATIO_S5 == 0.6
    # 리더의 낱말을 받는 것은 받는 말의 본래 일
    for r in ("확인표를 상사에게 보내고 계시군요.", "교육 사 주 뒤에 상사에게 확인표를 보내고 계시군요.", "응답을 과정별로 모아 다시 보고 계시네요."):
        assert V.recv_list_issues([r], ans, [], **kw) == [], r
    # 리더의 한 문장을 60% 이상 그대로 옮겼다 · 열두 어절을 넘었다
    whole = "교육 사 주 뒤에 상사에게 보내고 응답을 과정별로 모아 육십 퍼센트에 못 미치는 과정을 다시 보시는군요."
    assert set(V.recv_list_issues([whole], ans, [], **kw)) == {"recv_long", "recv_copy"}
    assert V.recv_copied("올해 교육에서도 같은 확인표를 쓰고 계시네요.", ans) and not V.recv_copied("확인표를 쓰고 계시네요.", ans)
    # 내용 낱말이 넷이 안 되는 짧은 문장은 견주지 않는다(짧은 답을 받으면 겹칠 수밖에 없다)
    assert not V.recv_copied("차례표를 고쳐 오는군요.", "팀원들이 차례표를 고쳐 옵니다.") and not V.recv_copied("", ans) and not V.recv_copied("그러셨군요.", None)
    assert V.recv_issues is not None and "recv_copy" in V.RETRY_NOTES


def test_p2612_hardship_is_the_leaders_own_and_in_words():
    no = ["작년 가을에 강의장 예약이 겹쳐 있던 일이 있었습니다. 급히 다른 방을 구해 교육은 삼십 분 늦게 시작했습니다.",
          "처음 말을 꺼낸 팀원은 정말 그렇게 할 줄은 몰랐다고 했고, 다른 팀원은 이유를 듣게 되니 일정이 바뀌어도 덜 답답하다고 했습니다.",
          "작년 겨울에 한 팀원이 집안일로 많이 지쳐 있던 때가 있었습니다. 먼저 사정을 듣고 두 달 동안 일을 조정해 줬습니다.",
          "팀원이 힘들다고 해서 일을 나눴습니다.", "갑자기 일정이 당겨져서 한꺼번에 처리했습니다.", "팀원들끼리 갈등이 있어서 따로 만났습니다."]
    yes = ["본부장이 일정을 당기라고 압박해서 저도 부담이 컸습니다.", "팀원들의 반대가 심해서 설득하기 어려웠습니다.", "팀원들이 반대해서 설득했습니다.",
           "두 팀원이 크게 부딪혀서 난감했습니다.", "예산이 깎여서 처음 계획은 무산됐습니다.", "일정이 밀려 압박이 컸습니다."]
    for t in no:
        assert not V.hardship_own(t), t
    for t in yes:
        assert V.hardship_own(t), t


def test_p2612_receive_notes_carry_no_weight_talk(monkeypatch):
    _on(monkeypatch)
    notes = "".join(V.S5_PLAIN_NOTES.values()) + V.S5_RECV_ONLY_NOTE
    for w in ("무게", "어려움에 반응", "헤아"):
        assert w not in notes, w
    assert V.S5_RECV_ONLY_NOTE == "받는 말에는 리더가 방금 한 말의 사실 하나만 담는다. 감정이나 평가를 얹지 않는다."
    for hard in (True, False):
        for k in V.S5_PLAIN_NOTES:
            assert V.turn_note(k, "", [], hard=hard) == V.S5_PLAIN_NOTES[k]
    # '받는 말만 다시 쓰기' 호출의 메모 끝에 그 줄이 붙는다 — 리더가 어려움을 말한 답이어도 같다
    q = "그때 무엇을 먼저 하셨습니까?"
    case = [("model", "질문?"), ("user", "본부장이 일정을 당기라고 압박해서 지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌렸습니다.")]
    llm = _FakeLLM([f"본부장이 일정을 당기라고 압박해서 지난 분기에 팀 회의 방식을 차례표로 바꾸고 전날 돌리셨군요. {q}", "차례표로 바꾸셨군요."])
    text, how, meta = _render(llm, mode="mid", case=case)
    assert meta.get("rewrite_recv") == 1 and V.S5_RECV_ONLY_NOTE in llm.calls[1]["prompt"] and "무게" not in llm.calls[1]["prompt"]


def test_p2612_receive_subject_check():
    a = "분기 첫 주가 되면 팀원들이 따로 말하지 않아도 초안을 먼저 써 옵니다. 팀원들은 이 회의를 맞춤 회의라고 부르고, 진행도 돌아가며 맡고 있습니다."
    assert V.recv_subj("초안을 먼저 써 오시는군요.", a) and not V.recv_subj("팀원들이 초안을 먼저 써 오는군요.", a)
    # 리더 본인이 한 일 · 남이 낸 것에서 리더가 고른 일 · 리더가 시켰다고 말한 일은 걸리지 않는다
    b = "그 한 문장은 제가 초안을 써 갔고 회의에서 팀원들과 낱말을 고쳤습니다. 할 일 세 가지는 팀원들이 낸 것에서 골랐습니다."
    assert not V.recv_subj("할 일 세 가지를 고르셨군요.", b) and not V.recv_subj("초안을 써 가셨군요.", b)
    assert not V.recv_subj("초안을 써 오게 하셨군요.", "팀원들이 초안을 써 오게 했습니다.")
    # 리더가 '팀 규칙입니다'라고 한 것을 '…하게 하셨네요'로(얹은 사동) · 팀원이 한 일을 리더가 한 것으로(주어)
    c = "지금은 요청을 공유 달력과 요청 대장에 먼저 적는 것이 팀 규칙입니다. 겹치면 팀원들이 대장을 보고 스스로 조정하고, 저에게 올라온 적은 없습니다."
    assert V.recv_caus("요청을 대장에 먼저 적게 하셨네요.", c) and V.recv_subj("대장을 보고 스스로 조정하셨군요.", c)
    assert not V.recv_subj("", c) and not V.recv_subj("대장을 보고 스스로 조정하셨군요.", "") and not V.recv_subj("그러셨군요.", c)


# ── 3. 넘어가는 턴 ────────────────────────────────────────────────────────────────────────────────────────
NEXT_Q = "팀원 한 사람의 성장을 위해 따로 시간을 내어 챙기신 일이 있다면 어떤 일이었습니까?"
BCASE = [("model", "분기 목표를 정할 때 어떻게 하셨습니까?"),
         ("user", "분기 첫 주가 되면 팀원들이 따로 말하지 않아도 초안을 먼저 써 옵니다. 저는 본부 목표 두 가지를 화면에 띄워 두고 빈 곳을 같이 봅니다.")]


def _bridge(replies, **kw):
    llm, meta = _FakeLLM([json.dumps(r, ensure_ascii=False) for r in replies]), {}
    text, how = asyncio.run(C1.render_bridge(llm, meta=meta, case=BCASE, next_q=NEXT_Q, persona_name="Jessica", avoid_frames=[], **kw))
    return text, how, meta, llm


def test_p2612_bridge_prompt_asks_for_two_pieces(monkeypatch):
    _on(monkeypatch)
    u = C1._bridge_user(BCASE, NEXT_Q, ["앞의 여는 질문입니까?"], [], None, None, [])
    for old, new in C1._BRIDGE_S5_SWAPS:
        assert new in u and old not in u
    assert u.endswith('출력: {"closing": "…", "bridge": "…"}') and "[앞의 여는 질문들]" not in u and f"[다음에 물을 것] {NEXT_Q}" in u
    assert "마침표로 맺은 짧은 한 문장" in u and "정리하거나 세는 말을 넣지 않는다" in u and "왜 묻는지를 풀이하지 않는다" in u and "주어를 바꾸지 않는다" in u
    assert "?" not in "".join(new for _, new in C1._BRIDGE_S5_SWAPS)      # 문안 보기 없이 방향만


def test_p2612_bridge_question_is_the_dictionary_sentence(monkeypatch):
    _on(monkeypatch)
    good = {"closing": "본부 목표를 화면에 띄워 두셨군요.", "bridge": "이번에는 조금 다른 자리의 이야기입니다"}      # (P26-15 1) 다음 질문의 내용을 미리 말하지 않는 넘김말
    # 모델이 질문을 써 와도 쓰지 않는다 — 사전 문안 그대로 한 문장. 넘김말은 마침표로 맺은 한 문장으로 따로 선다
    text, how, meta, llm = _bridge([{**good, "question": "요즘 팀원을 어떻게 챙기고 계십니까?"}])
    assert how == "llm" and text == f"본부 목표를 화면에 띄워 두셨군요. 이번에는 조금 다른 자리의 이야기입니다. {NEXT_Q}"
    assert meta["question"] == NEXT_Q and meta["q_chars"] == len(NEXT_Q) == meta["q_chars_all"] and "q_long" not in meta and "rewrite" not in meta
    # 앞 절(다른 일을 청하는 절)은 길이 검사에 넣지 않고 따로 적는다
    # (P26-13 6) 앞 절을 붙이면 60자를 넘는 질문 — 앞 절은 넘김말 자리의 한 문장으로 옮겨 가고 질문은 사전 문안 그대로다
    text, how, meta, llm = _bridge([good], q_lead=C1.Q_LEADS[0])
    assert text == f"본부 목표를 화면에 띄워 두셨군요. {C1.Q_LEAD_SENTENCES['formal'][0]} {NEXT_Q}" and meta["q_lead_moved"] == 1
    assert meta["q_chars"] == len(NEXT_Q) == meta["q_chars_all"] and meta["question"] == NEXT_Q
    # 사전 문안에 든 낱말(하위역량 이름 · 연결 문구)은 질문 검사에 걸지 않는다
    assert C1.bridge_issues({"closing": "", "bridge": "", "question": "그 숫자로 팀을 어떻게 이끄셨습니까?"}, leader_last="", prior_recv=[], sub_names=[],
                            persona_name="Jessica", leader_texts=[], q_fixed=True) == []


def test_p2612_bridge_shapes_are_rewritten_then_dropped(monkeypatch):
    _on(monkeypatch)
    ok_c = "본부 목표를 화면에 띄워 두셨군요."
    # 구절로 끝난 넘김말(질문의 앞 절처럼) → 다시 쓰고, 그래도 그러면 뗀다
    text, how, meta, llm = _bridge([{"closing": ok_c, "bridge": "팀원 한 사람의 이야기로 가 보면"}] * 2)
    assert meta["rewrite"] == "bridge_clause" and meta["bridge_drop_s5"] == "bridge_clause" and text == f"{ok_c} {NEXT_Q}" and "left" not in meta
    assert C1._S5_BRIDGE_NOTES["bridge_clause"] in llm.calls[1]["prompt"]
    # 들은 것을 정산하는 말 · 왜 묻는지를 풀이하다 만 말
    text, how, meta, llm = _bridge([{"closing": ok_c, "bridge": "목표 얘기까지 들었으니, 이제 사람 쪽으로 넘어가 보겠습니다."},
                                    {"closing": ok_c, "bridge": "한 사람을 어떻게 챙기셨는지 궁금해서입니다."}])
    assert meta["rewrite"] == "bridge_settle" and meta["bridge_drop_s5"] == "bridge_why" and text == f"{ok_c} {NEXT_Q}"
    for b in ("조 구성 얘기까지 들었으니, 이제 다음으로 가겠습니다.", "목표 이야기는 충분히 들었습니다.", "그 이야기는 여기까지 하고 다음으로 가겠습니다."):
        assert C1.bridge_settle(b), b
    for b in ("이번에는 일을 맡기는 쪽의 이야기입니다.", "다음은 사람을 키우는 일입니다."):
        assert not C1.bridge_settle(b) and not C1._BRIDGE_WHY_END_RE.search(b.rstrip(".")), b
    # 긴 넘김말(열두 어절 초과)
    long_b = "이번에는 숫자와 일정에서 조금 떨어져서 팀원 한 사람 한 사람이 자라는 데에 들이신 시간에 관한 일입니다."
    assert "bridge_long" in C1.bridge_issues_s5({"closing": "", "bridge": long_b, "question": NEXT_Q}, leader_texts=[], next_q=NEXT_Q, avoid_frames=[])
    # 한마디 — 팀원이 한 일을 리더가 한 것으로 받았다(주어) · 얹은 사동 · 1인칭 → 다시 쓰고, 남으면 한마디를 뗀다
    text, how, meta, llm = _bridge([{"closing": "초안을 먼저 써 오시는군요.", "bridge": ""}] * 2)
    assert meta["rewrite"] == "recv_subj" and meta["closing_drop_s5"] == "recv_subj" and text == NEXT_Q and meta["closing"] == 0
    assert C1._S5_BRIDGE_NOTES["recv_subj"] in llm.calls[1]["prompt"]
    text, how, meta, llm = _bridge([{"closing": "초안을 먼저 써 오게 하셨군요.", "bridge": ""}, {"closing": ok_c, "bridge": ""}])
    assert how == "llm_retry" and "recv_caus" in meta["rewrite"] and text == f"{ok_c} {NEXT_Q}" and "closing_drop_s5" not in meta
    iss = C1.bridge_issues_s5({"closing": "제가 띄워 두셨다는 말씀이군요.", "bridge": "", "question": NEXT_Q}, leader_texts=[BCASE[1][1]], next_q=NEXT_Q, avoid_frames=[])
    assert "recv_first" in iss


def test_p2612_opening_question_prefers_a_short_variant():
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert "key=lambda x: (1 if _cv2.q_long(x[1]) else 0, _used_a.get(_tk_a(x[1]), 0), x[0])" in src
    i = src.index("key=lambda x: (1 if _cv2.q_long(x[1]) else 0")
    assert "if _cv2.s5_on() and _cv2.sonnet():" in src[i - 600:i]
    assert "return min(enumerate(_cands_a), key=lambda x: (_used_a.get(_tk_a(x[1]), 0), x[0]))[1]" in src      # 꺼져 있을 때의 종전 줄


# ── 4. 닫기 ───────────────────────────────────────────────────────────────────────────────────────────────
def test_p2612_empty_ladder_closes_without_a_call(monkeypatch):
    _on(monkeypatch)
    done = ["then", "a_origin", "a_again", "a_team"]
    assert V.s5_items(SUB, "none", done) == []
    # 차례를 다 썼고 닫을 수 있다 → 모델을 부르지 않고 닫는다(마무리 턴도 같다)
    for kw in (dict(mode="mid", can_close=True), dict(mode="wrap")):
        llm = _FakeLLM([])
        text, how, meta = _render(llm, case=THREE, asked=done, **kw)
        assert text is None and how == "close" and llm.calls == [] and meta["empty_close"] == 1 and meta["close_reason"] == "shown:all_asked" and meta["aim"] == "close"
    # 닫는 길이 열리지 않았으면(행동이 아직 드러나지 않았다) 종전처럼 묻는다
    llm = _FakeLLM(["차례표를 고쳐 오는군요. 그 차례표에서 리더님이 직접 바꾼 것은 무엇이었습니까?"])
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=done, can_close=False)
    assert how == "llm" and len(llm.calls) == 1 and "empty_close" not in meta
    # 실행력은 차례가 없는 유형이다 — 이 길로 닫지 않는다
    llm = _FakeLLM(["차례표를 고쳐 오는군요. 그 일에서 가장 먼저 손댄 것은 무엇이었습니까?"])
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then"], can_close=True, sub_name="실행력", chapter="work_management")
    assert len(llm.calls) == 1 and "empty_close" not in meta
    # 호출 쪽 — 'shown:' 으로 시작하는 닫음은 마무리 턴 호출 없이 닫는다
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert 'startswith("shown:")' in src


def test_p2612_shown_is_recorded_only_when_the_leader_said_it(monkeypatch):
    _on(monkeypatch)
    said = {"a_origin": ["제가 직접 만들었습니다.", "그 한 문장은 제가 초안을 써 갔습니다.", "출석 기준은 회사 교육 규정에 있는 것입니다."],
            "a_team": ["겹치면 팀원들이 대장을 보고 스스로 조정합니다."], "a_again": ["그 뒤 다른 회의에도 두 번 더 썼습니다."]}
    for k, ts in said.items():
        for t in ts:
            assert V.shown_ok(k, [t]), (k, t)
    # p2611 의 두 건 — 어디서 나온 방식인지를 말하지 않았다
    assert not V.shown_ok("a_origin", ["본부 목표 두 가지를 화면에 띄워 두고, 팀원마다 초안을 한 장씩 써 오게 했습니다. 진행도 돌아가며 맡고 있습니다."])
    assert not V.shown_ok("a_origin", THREE[-1][1]) and not V.shown_ok("a_origin", []) and not V.shown_ok("a_again", ["차례표를 새로 짜서 돌렸습니다."])
    # 모델이 드러났다고 적었지만 리더가 말하지 않은 칸 — 원장에 적지 않고, 그것을 건너뛰어 다음 것을 물었으면 한 번 다시 쓰게 한다
    first = _j([1], 2, "분기마다 고쳐 오는군요.", "그 차례표를 그 회의 말고는 어디에서 또 쓰셨습니까?")
    second = _j([], 1, "분기마다 고쳐 오는군요.", "그 차례표의 틀은 처음에 누가 어떻게 정했습니까?")
    llm = _FakeLLM([first, second])
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then"], can_close=True)
    assert how == "llm_retry" and meta["shown_drop"] == ["a_origin"] and meta["aim"] == "a_origin" and not meta.get("shown") and text.endswith("누가 어떻게 정했습니까?")
    assert "shown_miss" in meta["rewrite"] and "차례의 1번" in llm.calls[1]["prompt"]
    ep = {"v2_asked": ["then"]}
    V.note_asked(ep, text, meta)
    assert "a_origin" in ep["v2_asked"] and not ep.get("v2_shown")
    # 다 드러났다며 닫으려 했지만 한 칸이 확인되지 않았다 — 닫지 않고 다시 쓰게 한다
    llm = _FakeLLM([_j([1, 2, 3], 0, "", ""), second])
    text, how, meta = _render(llm, mode="mid", case=THREE, asked=["then"], can_close=True)
    assert how == "llm_retry" and text is not None and meta["aim"] == "a_origin" and "a_origin" in meta["shown_drop"]


# ── 5. 첫 초안이 예·아니오로 나오지 않게 ─────────────────────────────────────────────────────────────────
def test_p2612_question_ending_line(monkeypatch):
    _on(monkeypatch)
    assert V.S5_NO_YN_LINE.startswith("- 질문은 끝맺음부터 정한다") and "?" not in V.S5_NO_YN_LINE
    for ctx in ({"stage": "act"}, {"stage": "then"}, {"stage": "ladder", "items": V.s5_items(SUB, "none", {"then"})}):
        assert V.S5_NO_YN_LINE in V.build_system_s("mid", "Jessica", plan="none", hard=False, sub_name=SUB, s5_ctx=ctx)


# ── 6. 칸 판정 원문 기록 ─────────────────────────────────────────────────────────────────────────────────
def test_p2612_slot_raw_is_logged_under_the_switch_only():
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    i = src.index('_tm["slot_raw"] = {')
    assert "if _cv2.s5_on():" in src[i - 1100:i] and '"bad_quote"' in src[i:i + 500] and '"flags"' in src[i:i + 500]
    assert '**({"slot_raw": _tm.get("slot_raw")} if _tm.get("slot_raw") else {})' in src and '**({"end_clash": _tm.get("end_clash")} if _tm.get("end_clash") else {})' in src
    # 판정·흐름은 그대로 — 칸 판정 서비스는 건드리지 않았다(닫는 규칙도 그대로)
    assert '"sweep_done" if _bei.filled_slots(_ep) else "no_case"' in src


# ── 8. 시뮬 리더 ──────────────────────────────────────────────────────────────────────────────────────────
def test_p2612_sim_leader_brief_ref():
    import sim_leader as SL
    prof = SL._load_profile(str(ROOT / "tools/sim_profiles/high_team_lead_s5.json"))
    assert prof.get("brief_ref") is True and prof.get("then_open") is True
    base = SL._load_profile(str(ROOT / "tools/sim_profiles/high_team_lead.json"))
    assert not base.get("brief_ref")      # 옛 프로필의 답은 바뀌지 않는다
    coach = "확인표를 달마다 첫 주 회의에서 팀원들과 함께 보게 하셨네요. 다른 본부 교육에서 같은 확인표를 쓰게 된 데서 직접 하신 일은 무엇입니까?"
    echo = "확인표를 달마다 첫 주 회의에서 팀원들과 함께 보게 하신 것이 핵심이었습니다."
    own = "다른 본부 교육에서는 제가 인사팀장을 찾아가 석 달 치 자료를 들고 제안했습니다."
    on = SL.Leader({"brief_ref": True, "episodes": []}, stub=True, provider="claude")
    assert on._strip_echo(f"{echo} {own}", coach) == own and on.n_echo_cut == 1
    assert on._strip_echo(echo, coach) == echo                                             # 다 떼이면 그대로 둔다
    keep = "본부장님께서 일정을 당기라고 하셨습니다. 저는 범위를 줄이자고 했습니다."
    assert on._strip_echo(keep, "그때 어떻게 하셨습니까?") == keep                         # 남을 높인 말은 떼지 않는다
    off = SL.Leader({"episodes": []}, stub=True, provider="claude")
    assert off._strip_echo(f"{echo} {own}", coach) == f"{echo} {own}"
    # 다시 꺼내는 답의 규칙 — 프로필에 brief_ref 가 있을 때만 짧게 가리킨다
    src = (ROOT / "tools/sim_leader.py").read_text(encoding="utf-8")
    assert "_brief = bool(reopening and self.p.get(\"brief_ref\"))" in src and "두 문장 이내" in SL.Leader.BRIEF_REF_RULE and "되풀이하지 않는다" in SL.Leader.BRIEF_REF_RULE
    assert "나를 높이는 말" in SL.Leader.SELF_RULE
