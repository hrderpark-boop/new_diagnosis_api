"""(2026-12-16 P28-5) 잘못 걸린 검사 바로잡기와 작은 결함 — 5점 척도(FM_SCALE5=1) 경로.

  1. 멀쩡한 문장을 다시 쓰게 하던 검사(받는 말 없음 · 높임 · 내부 표지 · 깨진 꼴 · 하지 않은 일) — 걸리지 않을 것과 계속 걸릴 것을 나란히 본다.
  2. 공감은 리더 본인의 어려움만 · 어려움 표시는 늘 하는 일을 말한 절을 보지 않는다.
  3. '더'는 '그 뒤'를 묻기 전에도 가리킨 것이 있을 때만 · 조건을 달아 되묻지 않는다.
  5. 영역 요약은 길어도 통째로 빠지지 않는다.
LLM 호출 없음. 실행: pytest tests/test_p28_5.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_s5 as S  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402
from diag_project.services.output_guard import find_state_leak, strip_state_leak  # noqa: E402
from tests.test_p28_2 import _FakeLLM, _on  # noqa: E402
from tests.test_p28_4 import DEED, THEN_Q, _j, _run  # noqa: E402


def test_p285_received_in_the_front_clause(monkeypatch):
    _on(monkeypatch)
    moved = "대기표를 번호 대신 색깔로 나누는 방식으로 바꿨습니다."
    asked = "한 직원이 그러면 점심 교대는 누가 서느냐고 물었습니다."
    both = "본점에는 공문으로 알리고, 지점 직원들에게는 제가 찾아가 순서를 보여 줬습니다."
    for q, a in (("대기표를 색깔로 나누는 방식으로 바꾸실 때, 무엇을 보고 정하셨습니까?", moved), ("점심 교대는 누가 서느냐고 직원이 물었을 때, 리더님은 뭐라고 답하셨습니까?", asked),
                 ("본점에는 공문으로, 지점 직원들에게는 직접 찾아가 순서를 보여 주셨을 때, 직원들은 어떤 반응을 보였습니까?", both)):
        assert S.recv_in_question(q, a) and "no_recv" not in S.text_issues("", q, leader_texts=[a], case_qs=[], asked=set(), plan="none"), q
    # 가리키는 말뿐인 앞 절 · 방금 답과 닿지 않은 앞 절 · 조건 — 받는 말이 없는 질문이다
    for q, a in (("그때, 직원들은 어떤 반응을 보였습니까?", moved), ("회식을 새로 잡으실 때, 무엇을 먼저 보셨습니까?", moved), ("손님이 늦게 왔을 때, 리더님은 어떻게 하셨습니까?", asked),
                 ("그때 직원들은 어떤 반응을 보였습니까?", both)):
        assert not S.recv_in_question(q, a), q
    # 받는 말을 question 칸의 앞 문장으로 쓴 것 — 받는 말 자리로 옮긴다
    assert S.split_lead("", "대기표를 색깔로 나누셨네요. 무엇을 보고 정하셨습니까?") == ("대기표를 색깔로 나누셨네요.", "무엇을 보고 정하셨습니까?")
    assert S.split_lead("네.", "나누셨네요. 무엇입니까?") == ("네.", "나누셨네요. 무엇입니까?") and S.split_lead("", "무엇입니까?") == ("", "무엇입니까?")
    text, how, meta = _run(_FakeLLM([_j(receive="", question="안내 직원을 따로 세우셨네요. 그때 창구 직원들은 어떤 말을 했습니까?")]))
    assert how == "llm" and "rewrite" not in meta and text.startswith("안내 직원을 따로 세우셨네요. ")


def test_p285_honorific_leak_and_ending_checks_pass_sound_sentences(monkeypatch):
    _on(monkeypatch)
    for x in ("오래 일한 직원이 말수가 줄었으니, 마음이 꽤 쓰이셨겠어요.", "창구가 비어 있는 것을 보시고 조심스러우셨겠습니다.", "직원에게 그렇게 설명하셨다고 하셨는데, 그 자리는 어땠습니까?"):
        assert not S.hon_thing(x), x
    for x in ("그 방식이 지금까지 이어지셨군요.", "회의가 잘 마무리되셨으니, 마음이 가벼우면서도 걱정되셨겠습니다."):
        assert S.hon_thing(x), x
    assert not S.noun_hon("안내문을 벽마다 붙이셨네요.") and not S.noun_hon("대기 시간을 줄이셨군요.") and S.noun_hon("꼼꼼한 준비이시네요.") and S.noun_hon("직접 하신 확인이셨군요.")
    assert not S.broken_end("먼저 물어보셨던 거네요.") and not S.broken_end("그 말은 처음 들으셨던 거군요.")
    assert S.broken_end("먼저 물어보셨던 것이네요.") and S.broken_end("보고 계시는 거네요.") and V.broken_end("먼저 물어보셨던 거네요.")      # 종전 함수는 그대로
    assert not S.lack_echo("창구마다 여유가 없다는 답을 한 장에 적어 두셨네요.") and S.lack_echo("여유가 없다는 말씀이군요.") and S.lack_echo("따로 정해 둔 것은 없으셨네요.")
    # 리더가 짚어 준 일은 누설이 아니다 — 답을 평하는 말은 그대로 막는다. 5점 척도가 꺼진 경로는 종전 그대로
    deed, praise = "서류에서 빠진 곳을 하나씩 짚어 주셨네요.", "순서의 핵심을 짚어 주셨네요."
    assert not find_state_leak(deed) and strip_state_leak(deed + " 그때 직원은 뭐라고 했습니까?")[1] == 0
    assert find_state_leak(praise) and find_state_leak("직원에게 준 안내의 뜻을 짚어 주셨네요.") and strip_state_leak(praise + " 그때 직원은 뭐라고 했습니까?")[1] == 1
    monkeypatch.setenv("FM_SCALE5", "0")
    assert find_state_leak(deed)


def test_p285_empathy_is_about_the_leader_only(monkeypatch):
    _on(monkeypatch)
    for x in ("먼저 말을 꺼냈다니, 어색함이 가시는 순간이었겠네요.", "직원들도 한결 편해졌겠습니다.", "자리가 꽤 조용했겠어요."):
        assert S.scene_guess(x) and S.recv_size(x), x
    for x in ("중간에서 꽤 난처하셨겠습니다.", "네, 알겠습니다.", "마음이 무거우셨겠어요.", "이번에는 다른 일을 여쭙겠습니다."):
        assert not S.scene_guess(x), x
    text, how, meta = _run(_FakeLLM([_j(receive="직원이 먼저 나섰다니, 다들 놀랐겠네요.")]))
    assert how == "llm" and "놀랐겠" not in text and meta["size_cut"] and "rewrite" not in meta
    for sys_ in (S.build_system("mid", "Ella", sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=False), S.bridge_system("Ella")):
        assert "리더 본인의 마음뿐이다" in sys_ and "상황은 리더가 말한 그대로 가리" in sys_
    # 늘 하는 일 · 꾸미는 말 · 맡은 자리의 이름 — 어려움이 아니다
    for a in ("창구끼리 다툼이 생기면 제가 두 사람을 따로 만납니다.", "일정이 급하게 바뀌면 미리 알려 달라고 해서 그 뒤로 그렇게 했습니다.", "처음 하는 사람은 부담당으로 붙였습니다.", "줄이 밀릴 때마다 한 명을 더 세웁니다."):
        assert not S.hard_answer(a), a
    for a in ("창구 직원 둘이 자리 문제로 다툰 일이 있습니다.", "다툼이 생기면 제가 나서는데, 그날은 한 직원이 크게 화를 냈고 저도 난감했습니다."):
        assert S.hard_answer(a), a


def test_p285_more_needs_a_named_thing_before_then_as_well(monkeypatch):
    _on(monkeypatch)
    last = "순서표는 총무과 직원이 만들었습니다. 다른 지점에는 알린 적이 없고 파일도 제 서랍에만 있습니다."
    bad = _j(ask="더", named="다른 지점에는 알린 적이 없고", receive="그렇군요.", question="그렇다면 그 파일이 다른 지점에서 쓰인 일이 있었다면 어떻게 쓰였는지 들려주시겠습니까?")
    text, how, meta = _run(_FakeLLM([bad]), last, can_close=True)
    assert text is None and how == "close" and meta["close_reason"] == "shown:no_named" and meta["more_drop"]
    # 아직 닫을 수 없는 턴 — 한 번 다시 쓴다
    llm = _FakeLLM([bad, _j()])
    text, how, meta = _run(llm, last, can_close=False)
    assert how == "llm_retry" and meta["rewrite"] == "cond_q" and "있었다면" not in text and S.NOTES["cond_q"] in llm.calls[1]["prompt"]
    ok = _j(ask="더", named="총무과 직원이 만들었습니다", question="총무과 직원은 순서표를 무엇을 보고 만들었습니까?")
    text, how, meta = _run(_FakeLLM([ok]), last, can_close=True)
    assert how == "llm" and meta["named"].startswith("총무과") and text.endswith("무엇을 보고 만들었습니까?")
    assert S.cond_question("쓰인 일이 있었다면 어떻게 쓰였는지 들려주시겠습니까?", last) and not S.cond_question("그렇다면 그 표는 어떻게 만드셨습니까?", last)
    # (2026-12-18 P30-4) 방금 답에 없다·하지 않았다는 말이 없으면 걸지 않는다 — 있었는지 모르는 지난 일을 조건으로 묻는 꼴이다
    assert not S.cond_question("쓰인 일이 있었다면 어떻게 쓰였는지 들려주시겠습니까?", "순서표는 총무과 직원이 만들었습니다.")
    mid = dict(sub_name="문제해결", single_tail=False, then_asked=False)
    assert S.MORE_LINE in S.build_system("mid", "Lucas", can_close=False, prior=False, **mid) and S.MORE_LINE not in S.build_system("mid", "Lucas", can_close=True, prior=True, **mid)
    from tools.regression_check import _S5_HYPO_RE as rx
    # (P30-4) 가정 질문은 앞으로의 일을 묻는 꼴만 — 없다고 한 일을 조건을 달아 되묻는 꼴은 방금 답과 함께 cond_question 이 본다(위)
    assert not rx.search("그 표가 쓰인 일이 있었다면 어떻게 쓰였는지 들려주시겠습니까?") and not rx.search("그렇다면 그 표는 어떻게 만드셨습니까?") and not rx.search("떠오르시면 들려주시겠습니까?")
    assert rx.search("그 표를 다른 지점에서도 쓰게 된다면 어떻게 하시겠습니까?") and rx.search("그런 일이 또 있다면 어떻게 하실 건가요?") and rx.search("다시 그 자리에 있었다면 어떻게 하셨을 것 같습니까?")
    assert not rx.search("그런 일이 있었다면 그때 무엇을 어떻게 하셨는지 들려주시겠습니까?")


CONVO = [("model", "최근에 순서를 바꾸신 일이 있습니까?"), ("user", DEED), ("model", THEN_Q), ("user", "요즘은 창구마다 아침에 순서표를 펴 놓고 시작합니다.")]
LONG = ("리더님은 민원이 몰리는 까닭을 창구 직원들에게 하나하나 물어 들으시고, 업무의 자리와 안내하는 사람을 거기에 맞춰 새로 정하시고, 아침마다 순서표를 펴 놓고 시작하게 하시고, "
        "모자란 곳은 손수 채우셨습니다.")


def test_p285_area_summary_is_shortened_not_dropped(monkeypatch):
    _on(monkeypatch)
    d = lambda *s: [json.dumps({"direction": x, "question": "요즘 새로 온 직원에게는 무엇부터 알려 주십니까?"}, ensure_ascii=False) for x in s]      # noqa: E731
    kw = dict(convo=CONVO, persona_name="Lucas", chapter="performance_management", n_heard=2)
    close = lambda llm, meta: asyncio.run(C1.render_area_close(llm, meta=meta, **kw))      # noqa: E731
    th = C1.final_thanks("performance_management", "Lucas")
    # 길면 한 번 줄여 쓰게 하고, 그래도 길면 앞 절을 덜어 쓴다
    llm, meta = _FakeLLM(d(LONG, "창구의 자리와 순서를 직접 다시 정하셨습니다.")), {}
    text, how = close(llm, meta)
    assert text == f"{th} 창구의 자리와 순서를 직접 다시 정하셨습니다." and C1.DIRECTION_S5_NOTES["direction_shape"] in llm.calls[1]["prompt"]
    llm, meta = _FakeLLM(d(LONG, LONG)), {}
    text, how = close(llm, meta)
    body = text[len(th):].strip()
    assert how == "llm_fit" and meta["direction"] == "fit" and len(llm.calls) == 2 and 4 <= len(body.split()) <= C1.DIRECTION_MAX_EOJEOL
    assert body.startswith("리더님은 ") and body.endswith("손수 채우셨습니다.") and C1._direction_why(body, "Lucas", []) is None
    # 두 문장이면 첫 문장만(다시 쓰지 않는다)
    llm, meta = _FakeLLM(d("창구의 자리를 직접 다시 정하셨습니다. 순서표도 새로 만드셨습니다.")), {}
    assert close(llm, meta)[0] == f"{th} 창구의 자리를 직접 다시 정하셨습니다." and len(llm.calls) == 1
    # '하나만 더' 턴의 요약도 같다 — 질문은 그대로 나간다
    llm, meta = _FakeLLM(d(LONG, LONG)), {}
    text, how = asyncio.run(C1.render_final_ask(llm, sub_name="문제해결", fallback_q="사전 질문입니까?", asked_qs=[], sub_names=["문제해결"], meta=meta, **kw))
    assert "손수 채우셨습니다." in text and text.endswith("무엇부터 알려 주십니까?") and meta["direction"] == "fit" and len(llm.calls) == 2
    # 한 일이 둘 미만이면 종전대로 요약 없이
    llm, meta = _FakeLLM([]), {}
    assert asyncio.run(C1.render_area_close(llm, meta=meta, **{**kw, "n_heard": 1}))[0] == th and not llm.calls
