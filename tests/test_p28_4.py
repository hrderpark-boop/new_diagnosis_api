"""(2026-12-16 P28-4) 시뮬 p283 판정 반영 — 마무리. 5점 척도(FM_SCALE5=1) · Sonnet 경로.

  1. 리더가 한 일의 크기를 재는 받는 말은 나가지 않는다 · 없다고만 한 답에는 정해 둔 짧은 호응.
  2. '그 뒤'에 이어지는 것이 없으면 모델을 부르지 않고 닫는다 · 그 뒤의 물음은 리더가 이름만 말한 것이 있을 때만.
  3. 어려움이 담긴 답이면 입력에서 알린다(연달아 두 턴은 알리지 않는다).
  4. 한 문장에 두 물음이면 뒤의 것을 뗀다(다시 쓰지 않는다).
  5·6. '그 뒤' 질문의 앞 절과 짧은 호응이 되풀이되지 않는다.
  판정. 회귀 조건의 '가정 질문'은 모델이 쓴 사례 안 질문만 본다.
LLM 호출 없음. 실행: pytest tests/test_p28_4.py
"""
import asyncio
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_s5 as S  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402
from tests.test_p28_2 import _FakeLLM, _on  # noqa: E402

OPEN = ("model", "최근에 일의 순서를 바꾸신 적이 있습니까?")
DEED = "민원이 잦은 업무를 앞 창구로 옮기고 안내 직원을 한 명 세웠습니다. 순서표는 총무과 직원이 만들었습니다."
THEN_Q = "그 순서표를 창구에서는 요즘 어떻게 쓰고 있습니까?"


def _j(**kw):
    return json.dumps({"ask": "반응", "way": "나", "named": "", "receive": "안내 직원을 따로 세우셨네요.", "question": "그때 창구 직원들은 어떤 말을 했습니까?", **kw}, ensure_ascii=False)


def _run(llm, last=DEED, *, mode="mid", asked=(), said=(), persona="Lucas", last_q="그래서 어떻게 하셨습니까?", **kw):
    meta: dict = {}
    case = [OPEN, ("user", DEED), ("model", f"네. {last_q}"), ("user", last)]
    out = asyncio.run(V.render_s(llm, mode=mode, chapter="performance_management", sub_name="문제해결", persona_name=persona, case=case, coach_said=list(said),
                                 meta=meta, asked=list(asked), **kw))
    return out[0], out[1], meta


def test_p284_receive_never_measures_what_the_leader_did(monkeypatch):
    _on(monkeypatch)
    for x in ("설명하는 데까지가 리더님의 몫이었던 일이네요.", "방침 자료 중 두 쪽을 골라 화면에 띄우신 것이 전부였네요.", "그러셨군요, 작년에 한 번 쓰신 방식이었네요.",
              "표도 방식도 아직 리더님 혼자 쓰고 계신 거군요.", "열 개 과정을 모두 예정한 날에 열었다니, 표가 제 역할을 했네요.", "끝까지 같이 했다니, 잘 마무리된 자리였네요.",
              "정말 그렇게 해 주실 줄 몰랐다고 했다니, 기대와 달랐던 모양이네요.", "본인이 몰랐다는 게 드러난 자리였네요.", "네, 차질 없이 마쳤군요."):
        assert S.recv_size(x), x
    for x in ("네, 그렇게 역할을 나눠서 정하셨네요.", "잘된 곳을 먼저 적는 쪽으로 바꾸셨네요.", "등급만 알리지 않고 잘된 일과 안 된 일의 까닭을 같이 짚으셨군요.", "그림 안내까지 붙이셨네요.",
              "아, 그래서 확인서를 당일에 받는 쪽으로 바꾸신 거네요.", "표를 보고서야 자기 달이 얼마나 빡빡했는지 알게 됐다는 반응이었네요.", "그 걱정을 먼저 들으셨네요."):
        assert not S.recv_size(x), x
    # 다시 부르지 않고 짧은 호응으로 바꾼다 · 깨끗한 문장이 함께 있으면 그것만 남긴다
    llm = _FakeLLM([_j(receive="창구를 바꾸신 것이 전부였네요.")])
    text, how, meta = _run(llm)
    assert how == "llm" and len(llm.calls) == 1 and V.recv_of(text) == [S.SHORT_ACKS["formal"][0]] and "전부" in meta["size_cut"]
    text, _, _ = _run(_FakeLLM([_j(receive="안내 직원을 따로 세우셨네요. 그것이 전부였네요.")]))
    assert V.recv_of(text) == ["안내 직원을 따로 세우셨네요."]
    # 보기와 정해 둔 말도 걸리지 않는다
    for rows in (S._EX_FORMAL, S._EX_POLITE, S._BR_EX_FORMAL, S._BR_EX_POLITE):
        assert not [x for row in rows for x in S.split_sentences(row[2]) if x.strip() and S.recv_size(x)]
    for rows in (*S.SHORT_ACKS.values(), *S.LACK_ACKS.values()):
        assert not [a for a in rows if S.recv_size(a)] and all(S._BARE_ACK_RE.match(a) or a.startswith("그럴 수") or a == "네." for a in rows), rows
    assert "그 일의 크기를 재지 않는다" in S.RECV_LINES and "그 일의 크기를 재지 않는다" in S.BRIDGE_SYSTEM and "이름씨로 받기" not in S.RECV_LINES + S.BRIDGE_SYSTEM


NONE_ANSWERS = (
    "회의가 끝난 뒤 이어진 모습은 따로 기억나는 게 없습니다. 팀원들이 따로 하는 일은 없었고, 제가 회의에서 설명하는 데까지였습니다.",
    "그 방식을 지금 따로 이어 가고 있는 것은 아닙니다. 정리해 본 것은 그 일 한 번이었고, 그 뒤로는 다시 해 본 적이 없습니다.",
    "그 뒤로 팀에서 따로 정해 두거나 알린 방식은 없습니다. 밖에서 구해 온 것도 그 과정 한 번뿐입니다.",
    "그 부분은 따로 기억나는 게 없습니다.", "그 기준을 다시 쓴 적은 아직 없습니다. 팀원들에게 따로 알리지도 않았습니다.")


@pytest.mark.parametrize("mode", ["mid", "wrap"])
def test_p284_nothing_followed_closes_without_a_call(monkeypatch, mode):
    _on(monkeypatch)
    for a in NONE_ANSWERS:
        assert S.no_follow(a), a
        llm = _FakeLLM([])
        text, how, meta = _run(llm, a, mode=mode, asked=["then"], last_q=THEN_Q)
        assert text is None and how == "close" and not llm.calls and meta["stage"] == "ladder" and meta["close_reason"] == "shown:then_none" and meta["then_none"] == 1
    # 원장에 '그 뒤'가 적히지 않았어도(모델이 '결과'로 적은 턴) 글로 '그 뒤'를 물었으면 닫는다
    assert _run(_FakeLLM([]), NONE_ANSWERS[0], mode=mode, last_q="그 회의 뒤에 팀 일에서는 그 내용이 어떻게 이어졌습니까?")[1] == "close"
    # 이어지는 것이 있는 답 · 팀원이 몰랐다고 한 말은 해당하지 않는다
    for a in ("그 뒤로 정해진 규칙은 없습니다. 부딪히는 일이 생기면 제가 나서서 두 사람 이야기를 듣고 있습니다.", "그 팀원은 사례 설명이 그렇게 길었는지 몰랐다고 했습니다.",
              "다음 달부터는 각자 채워 보자고 말했습니다. 그 뒤에 실제로 채우는지는 확인해 보지 못했습니다."):
        assert not S.no_follow(a), a
    # '그 뒤'를 묻기 전의 없다는 답은 닫지 않는다 — 정해 둔 짧은 호응으로 받고 이어 묻는다
    text, how, meta = _run(_FakeLLM([_j(receive="그 점은 기억나지 않으시는군요.", question="그렇게 옮기신 뒤에 대기 줄은 어떻게 달라졌습니까?")]), NONE_ANSWERS[3], last_q="그때 창구 직원들은 어떤 반응을 보였습니까?")
    assert how == "llm" and V.recv_of(text) == [S.LACK_ACKS["formal"][0]] and meta["lack_ack"] == 1


def test_p284_after_then_only_a_named_thing_may_be_asked(monkeypatch):
    _on(monkeypatch)
    a = "지금은 총무과 직원이 매주 순서표를 새로 붙이고 있습니다. 다른 층에는 알리지 않았습니다."
    kw = dict(asked=["then"], last_q=THEN_Q)
    q = "총무과 직원은 순서표를 무엇을 보고 만들었습니까?"
    text, how, meta = _run(_FakeLLM([_j(ask="더", named="순서표는 총무과 직원이 만들었", question=q)]), a, **kw)
    assert text.endswith(q) and how == "llm" and meta["ask"] == "더" and meta["named"].startswith("순서표는")
    # 리더의 말에서 옮긴 대목이 없거나, 없다고 한 문장을 가리켰거나, 다른 이름으로 물은 것 — 묻지 않고 닫는다
    for over in (dict(ask="더", named=""), dict(ask="더", named="다른 층에는 알리지 않았"), dict(ask="더", named="지점장과 나눈 이야기"), dict(ask="결과", named="")):
        llm = _FakeLLM([_j(question=q, **over)])
        text, how, meta = _run(llm, a, **kw)
        assert text is None and how == "close" and len(llm.calls) == 1 and meta["close_reason"] == "shown:no_named", over
    assert _run(_FakeLLM([_j(ask="닫음", receive="", question="")]), a, **kw)[1] == "close"      # 닫기가 허용되지 않던 턴에서도 닫는다
    sys_m = S.build_system("wrap", "Lucas", sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=True)
    assert S.THEN_DONE_LINE in sys_m and S.WRAP_LINE not in sys_m and '"named"' in sys_m and '"pick"' not in sys_m
    assert not S.named_ok("순서", [DEED]) and S.named_ok("안내 직원을 한 명 세웠", [DEED])


def test_p284_hard_answer_is_told_in_the_input_but_not_twice_in_a_row(monkeypatch):
    _on(monkeypatch)
    for a in ("팀원 두 사람이 교재 수정을 누가 해야 하느냐로 부딪힌 일이 있습니다.", "고칠 곳만 표시해서 주니 다 틀렸다는 뜻으로 읽힌다는 말을 들은 적이 있습니다.",
              "신청자가 모자라 폐강된 일이 있습니다.", "일을 잘하던 팀원이 눈에 띄게 처져 있던 때가 있습니다."):      # (P29-4 4) 처진 팀원을 마주한 일은 다시 넣었다
        assert S.hard_answer(a), a
    # (P29-1 C-9) 기준을 좁혔다 — 사람·시간이 모자란 것, 일정이 빠듯한 것은 표시하지 않는다
    for a in ("대형 과정 하나를 준비하는데 사람과 장소가 모자랐던 일이 있습니다.", "일정이 빠듯했습니다.", "회사가 고객 접점 강화를 방침으로 발표했습니다.", "사람과 장소가 모자라서 차질이 생긴 것은 없었습니다.", "담당을 정하고 표를 만들었습니다.", "없습니다."):
        assert not S.hard_answer(a), a
    hard, emp = "거래처가 납기를 못 지켜서 크게 항의를 받았습니다.", "거래처 앞에서 꽤 난처하셨겠습니다. 그때 무엇부터 하셨습니까?"
    llm = _FakeLLM([_j(way="가", receive="거래처의 항의 앞에서 꽤 난처하셨겠습니다.")])
    _, _, meta = _run(llm, hard)
    assert S.HARD_BLOCK in llm.calls[0]["prompt"] and meta["hard"] == 1 and meta["way_seen"] == "가"
    # 리더가 쓴 '눈에 띄게'를 옮긴 공감은 값 매김이 아니다 — 코치가 먼저 쓴 것은 그대로 건다
    r = "잘하던 직원이 눈에 띄게 처져 있으니 마음이 쓰이셨겠습니다."
    assert not S.recv_evals(r, ["일을 잘하던 직원이 눈에 띄게 처져 있었습니다."]) and S.recv_evals(r, ["일을 잘하던 직원이 처져 있었습니다."])
    assert S.recv_evals("눈에 띄게 꼼꼼하셨네요.", ["눈에 띄게 줄었습니다."])
    llm = _FakeLLM([_j()])
    _, _, meta = _run(llm, hard, said=[emp])
    assert S.HARD_BLOCK not in llm.calls[0]["prompt"] and "hard" not in meta
    na = "안내 직원을 따로 한 명 더 세우셨네요. 그때 무엇부터 하셨습니까?"
    assert S.hard_hint(hard, [emp, na]) and not S.hard_hint(hard, [emp, na] * S.EMPATHY_MAX) and S.hard_hint(hard, [emp, na] * 2, chapter="people_management")
    assert S.HARD_BLOCK in S.bridge_user([OPEN, ("user", hard)], "최근에 일을 맡겨 보신 적이 있습니까?", [], None)


def test_p284_second_question_is_cut_without_a_rewrite(monkeypatch):
    _on(monkeypatch)
    for q, want, formal in (
            ("그 질문에 리더님은 어떻게 답하셨고, 그 뒤 회의는 어떻게 이어졌습니까?", "그 질문에 리더님은 어떻게 답하셨습니까?", True),
            ("특히 맡아야 한다고 보신 부분은 무엇이었고 어떻게 골라 두셨습니까?", "특히 맡아야 한다고 보신 부분은 어떻게 골라 두셨습니까?", True),
            ("그 방식은 언제부터 해 오셨고, 따로 남겨 두는 것이 있습니까?", "그 방식은 언제부터 해 오셨습니까?", True),
            ("팀에서 지금은 어떻게 보고 계시고, 그 방식을 얼마나 이어 오셨습니까?", "팀에서 지금은 어떻게 보고 계십니까?", True),
            ("해 본 일은 어떻게 파악하셨고, 그것을 보고 담당을 어떻게 정하셨어요?", "해 본 일은 어떻게 파악하셨어요?", False),
            ("바라는 것을 맞춰 본 일이 있었는지, 있었다면 어떻게 하셨는지 들려주시겠어요?", "바라는 것을 맞춰 본 일이 있었는지 들려주시겠어요?", False),
            ("팀원들에게 설명하신 적이 있습니까? 있다면 어떻게 하셨습니까?", "팀원들에게 설명하신 적이 있습니까?", True)):
        assert S.trim_second(q, formal) == want, q
    # 물음이 하나인 것 · 앞 절이 이야기인 것 · 떼면 뜻이 깨지는 것은 그대로
    for q in ("창구를 옮기시고 나서 직원들은 어떤 말을 했습니까?", "순서를 정하셨고, 그때 직원들은 어떤 말을 했습니까?", "일을 넘기실 때 어떤 것을 먼저 물어보게 할지는 어떻게 정하셨습니까?",
              "인턴이 얼마나 필요하고 강당은 어느 크기가 맞는지는 어떻게 정하셨습니까?", "요즘은 무엇을 확인하고 계십니까?"):
        assert S.trim_second(q, True) == q, q
    llm = _FakeLLM([_j(question="그 말에 리더님은 어떻게 답하셨고, 직원들은 어떻게 했습니까?")])
    text, how, meta = _run(llm)
    assert text.endswith("그 말에 리더님은 어떻게 답하셨습니까?") and how == "llm" and len(llm.calls) == 1 and "q_trim" in meta and "rewrite" not in meta
    assert S.OUT_LINES.rstrip().endswith("둘 다 아니면 앞의 것만 남긴다.")


def test_p284_then_questions_and_short_acks_do_not_repeat(monkeypatch):
    _on(monkeypatch)
    for sys_x in (S.build_system("mid", p, sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=False) for p in ("Lucas", "Ella")):
        assert "경험을 하고 난" not in sys_x and "리더의 말로 짚어 그것으로 묻는다" in sys_x
    blk = S.thens_block([f"네, 그러셨군요. {THEN_Q}", "네. 그때 무엇부터 하셨습니까?"])
    assert THEN_Q in blk and "무엇부터" not in blk and S.thens_block([]) == ""
    # 이미 쓴 짧은 호응이면 다른 것으로 — 한 바퀴 돌면 가장 오래 쓰지 않은 것
    for persona, reg in (("Lucas", "formal"), ("Ella", "polite")):
        said, got = [], []
        for _ in range(5):
            meta: dict = {}
            a = S.fit_receive("네, 그러셨군요.", last_answer=DEED, persona_name=persona, coach_said=said, meta=meta)
            got.append(a); said.append(f"{a} 그때 무엇부터 하셨습니까?")
        assert len(set(got[:4])) == 4 and set(got) <= set(S.SHORT_ACKS[reg]), got
    # 답을 받은 말은 바꾸지 않는다
    assert S.fit_receive("안내 직원을 따로 세우셨네요.", last_answer=DEED, persona_name="Lucas", coach_said=["안내 직원을 따로 세우셨네요. 왜요?"], meta={}) == "안내 직원을 따로 세우셨네요."


def test_p284_bridge_uses_the_same_receive_rules(monkeypatch):
    _on(monkeypatch)
    nq, b = "최근에 일을 맡겨 보신 적이 있습니까?", "이번에는 조금 다른 장면을 하나 여쭙고 싶습니다."

    def _b(closing, last):
        meta: dict = {}
        llm = _FakeLLM([json.dumps({"closing": closing, "bridge": b}, ensure_ascii=False)])
        out = asyncio.run(C1.render_bridge(llm, case=[OPEN, ("user", DEED), ("model", f"네. {THEN_Q}"), ("user", last)], next_q=nq, persona_name="Lucas", coach_said=[],
                                           sub_names=["권한위임"], meta=meta, prior_leads=["이번에"], avoid_frames=[]))
        return out[0], out[1], meta, llm
    text, how, meta, llm = _b("순서표를 붙이신 것이 전부였네요.", DEED)
    assert how == "llm" and text == f"{S.SHORT_ACKS['formal'][0]} {b} {nq}" and len(llm.calls) == 1
    text, how, meta, llm = _b("적어 두기만 하고 다시 펴 보지는 않으셨군요.", NONE_ANSWERS[4])
    assert how == "llm" and text == f"{S.LACK_ACKS['formal'][0]} {b} {nq}" and len(llm.calls) == 1


def test_p284_hypothetical_condition_looks_at_model_written_questions_only():
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC
    q = "네, 그러셨군요. 그런 일이 다시 생긴다면 어떻게 하시겠습니까?"
    row = lambda t, instr, v2: {"t": t, "role": "model", "chapter": "work_management", "instr": instr, "content": q, "guard": {"v2": v2, "total": 1.0}}      # noqa: E731
    c = RC.s5_conditions({"status": "completed", "rows": [row(1, "SWEEP_ANCHOR", None), row(2, "EPISODE_PROBE", "mid")]})
    assert c["hypo_n"] == 1 and c["hypo_list"][0].startswith("t2 ")
    # (2026-12-18 P30-4) 지난 일을 묻는 조건 꼴은 가정 질문이 아니다 — 세지 않는다
    q = "네, 그러셨군요. 일을 다시 나누신 적이 최근에 있었다면 어떻게 하셨습니까?"
    c = RC.s5_conditions({"status": "completed", "rows": [row(1, "SWEEP_ANCHOR", None), row(2, "EPISODE_PROBE", "mid")]})
    assert c["hypo_n"] == 0
