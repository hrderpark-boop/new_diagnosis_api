"""(2026-12-09 P24-4) P24-3 판정 뒤 push 전 마지막 수정 — 영역 마무리의 모든 경로 · '하나만 더' 질문 · 받는 말의 쓰지 않을 꼴과 단정 꼴 ·
단서 사전(SUBCOMPETENCY_MUST_ASK) · 디지털 활용 능력 2.5 · 자잘한 것(',.'·종료 문구 말투·감사 인사·잇는 말) · 영역 정의 문형.

LLM 은 부르지 않는다(가짜 LLM · FM_LLM_STUB=1 라우트). 문장은 시뮬 입력·프롬프트 예시와 겹치지 않게 썼다.
"""
import asyncio
import inspect
import uuid

import pytest
from fastapi.testclient import TestClient

from diag_project.services import coach_s1 as S
from diag_project.services import coach_v2 as V

TEMPLATE_ID = "10000000-0000-0000-0000-000000000008"
CH = "organization_management"


class _LLM:
    """정해 둔 출력을 차례로 돌려주는 가짜 LLM — 받은 입력을 calls 에 남긴다."""

    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.outs.pop(0) if self.outs else ""


@pytest.fixture
def sonnet(monkeypatch):
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


# ── 4. 단서 사전 ───────────────────────────────────────────────────────────────────────────────────
def test_p24e_must_ask_four_cues():
    from diag_project.data.competencies import SUBCOMPETENCY_MUST_ASK as M
    cue = lambda k: next(c.split(":", 1)[1].strip() for c in M[k] if c.startswith("행동"))      # noqa: E731
    assert cue("problem_solving") == "원인을 어떻게 찾았는지, 같은 일이 다시 생기지 않게 무엇을 했는지"
    assert cue("talent_development") == "그 팀원의 무엇을 키우려 했는지, 그 뒤 어떻게 이어 갔는지"
    assert cue("centrality") == "어떤 요구나 압박이었는지, 무엇을 지키려고 어떻게 했는지"
    assert cue("kpi_management") == "어떤 숫자를 정했는지, 그 숫자로 어떻게 점검했는지"
    for k in ("problem_solving", "talent_development", "centrality", "kpi_management"):      # 옛 문안의 단서는 남지 않는다
        assert not any(x in " ".join(M[k]) for x in ("침착함", "어려운 일을 맡긴", "숫자 평가를 불편해", "시간은 없는 문제"))
    # 쓰는 곳(사례 카드·매핑 재료·'하나만 더')이 같은 단서를 읽는다
    from diag_project.prompts.phase3a.episode_card import sub_brief
    from diag_project.services.slot_judge import sub_defs_for
    assert sub_brief("kpi_management") == cue("kpi_management")
    assert {d["key"]: d["action_cue"] for d in sub_defs_for("performance_management")}["problem_solving"] == cue("problem_solving")
    assert S.must_ask_cue("performance_management", "문제해결") == cue("problem_solving")
    assert S.must_ask_cue("people_management", "인재육성") == cue("talent_development") and S.must_ask_cue("self_management", "중심성") == cue("centrality")


# ── 5. 디지털 활용 능력 2.5 ────────────────────────────────────────────────────────────────────────
def test_p24e_digital_half2_sentence():
    from diag_project.data import half_levels as H
    from diag_project.services import level_gate as LG
    c = H.half_criteria("디지털 활용 능력")
    assert c[2] == "도구를 도입해 팀이 쓰기 시작했으나, 회의·점검이 그 도구로 돌아가는 데까지는 확인되지 않음."
    assert "서로 이은 행동" not in c[2] and c[3].startswith("도구를 도입해 팀의 일하는 방식을 바꾸고 정착시켰고")      # 3.5 는 그대로
    assert LG.HALF_PROMPT_VERSION == "2026-12-09.half-v7" and "디지털 활용 능력" not in H.NEEDS_REVIEW_SUBS


# ── 7. 영역 정의 문형 ──────────────────────────────────────────────────────────────────────────────
def test_p24e_area_definition_form_every_coach():
    from diag_project.services.align_render import definition_sentence
    from diag_project.services.intro_messages import PERSONA_LINES
    ends = {k: v["align_definition"].split("'{defn}'")[1] for k, v in PERSONA_LINES.items()}
    assert all(v["align_definition"].startswith("저희는 {cn_eul} '{defn}'으로 ") for v in PERSONA_LINES.values())
    assert ends["Jessica"] == "으로 봅니다." and ends["Lucas"].startswith("으로 봅니다.") and ends["Daniel"] == "으로 보고 있습니다."
    assert all(ends[k] == "으로 봐요." for k in ("Ella", "Olivia", "Michael"))
    for name in ("Jessica", "Daniel", "Lucas"):
        s = definition_sentence("organization_management", name)
        assert s.startswith("저희는 ") and s.endswith(("으로 봅니다.", "으로 보고 있습니다.")) and "정의합니다" not in s, s


# ── 3. 받는 말 — 쓰지 않을 꼴 · 단정 꼴 ────────────────────────────────────────────────────────────
PRIOR = ["자리를 옮기는 결정이 가볍지 않으셨겠습니다.", "혼자 버티던 한 달이 길었을 것 같습니다.", "말을 고르는 데 품이 들었을 것 같습니다.",
         "돌아선 뒤에도 생각이 남았을 것 같습니다.", "그 밤의 통화가 그려집니다."]


def test_p24e_recv_avoid_from_prior():
    # (P25 A-4) 바로 앞 두 번의 받는 말이 같은 꼴이었을 때만 그 꼴을 넘긴다 — 종전(직전 세 번의 끝맺음 + 두 번 쓴 표현)은 낯선 동의어를 만들었다
    assert V.recv_avoid(PRIOR) == ([], [])                   # 바로 앞 두 번('…것 같습니다', '…그려집니다')의 꼴이 다르다
    ends, used = V.recv_avoid(PRIOR[:4])                     # 바로 앞 두 번이 모두 '…것 같습니다'
    assert ends == ["…것 같습니다 / …것 같아요"] and used == []
    ends2, used2 = V.recv_avoid(["긴 하루였습니다.", "밤샘이 쉽지 않으셨겠습니다.", "다시 꺼내기 쉽지 않은 말이었습니다."])
    assert ends2 == [] and used2 == ["쉽지 않…"]             # 끝맺음은 달라도 같은 표현을 두 번 연달아 썼다
    assert V.recv_avoid(["밤샘이 쉽지 않으셨겠습니다.", "긴 하루였습니다.", "다시 꺼내기 쉽지 않은 말이었습니다."]) == ([], [])      # 사이에 다른 꼴이 끼면 넘기지 않는다
    assert V.recv_avoid([]) == ([], []) and V.recv_avoid_block([]) == "" and V.recv_avoid_block(None) == "" and V.recv_avoid_block(PRIOR) == ""
    block = V.recv_avoid_block(PRIOR[:4])
    assert block.startswith("[이번 받는 말에 쓰지 않을 꼴") and "- 끝맺음: …것 같습니다" in block and "- 표현" not in block
    assert V.recv_end_label("부담이 크셨겠습니다.") == "…겠습니다" and V.recv_end_label("그 장면이 남아요.") == "…남아요"


def test_p24e_first_prompt_carries_avoid_block(sonnet):
    case = [("model", "최근에 일정이 한꺼번에 몰린 때가 있으셨습니까?"), ("user", "지난달 납품 두 건이 같은 주에 겹쳤습니다. 제가 순서를 다시 짰습니다.")]
    said = [f"{r} 그때 무엇부터 하셨습니까?" for r in PRIOR[:4]]      # 바로 앞 두 번이 같은 끝맺음
    llm = _LLM(["두 건이 한 주에 겹쳐 순서를 잡기가 만만치 않으셨겠습니다. 순서를 다시 짜실 때 무엇을 먼저 보셨습니까?"])
    text, how = asyncio.run(V.render_s(llm, mode="mid", chapter="work_management", sub_name="업무계획 및 조직력", case=case, persona_name="Jessica", coach_said=said))
    assert how == "llm" and len(llm.calls) == 1
    p = llm.calls[0]["prompt"]
    assert "[이번 받는 말에 쓰지 않을 꼴 — 바로 앞 두 번 연달아 쓴 것]\n- 끝맺음: …것 같습니다 / …것 같아요\n" in p
    assert all(r not in p for r in PRIOR)                    # 앞의 받는 말을 문장째 넣지 않는다
    assert "쓰지 않을 꼴]이 있으면" in llm.calls[0]["system_instruction"] and "단정해 맺지 않는다" in llm.calls[0]["system_instruction"]
    # 앞의 받는 말이 없으면 그 토막도 없다(조건부 조립)
    llm2 = _LLM(["두 건이 한 주에 겹쳐 순서를 잡기가 만만치 않으셨겠습니다. 순서를 다시 짜실 때 무엇을 먼저 보셨습니까?"])
    asyncio.run(V.render_s(llm2, mode="mid", chapter="work_management", sub_name="업무계획 및 조직력", case=case, persona_name="Jessica", coach_said=[]))
    assert "쓰지 않을 꼴 —" not in llm2.calls[0]["prompt"]


@pytest.mark.parametrize("sent, hit", [
    ("밤새 준비하신 만큼 아쉬움이 크셨습니다.", True),             # 마음을 사실로 맺음
    ("그 자리에서 결정이 빠르셨네요.", True),                      # 한 일의 솜씨에 값을 매김
    ("챙기는 손길이 꽤 꼼꼼했을 것 같아요.", True),                # 짐작 꼴로 맺어도 값 매김
    ("걱정이 깊으셨군요.", True),
    ("밤새 준비하신 만큼 아쉬움이 크셨겠습니다.", False),          # 짐작으로 맺은 공감은 그대로 둔다
    ("그 자리가 가볍지 않았을 것 같습니다.", False),
    ("마음이 많이 급하셨겠어요.", False),
    ("창고를 먼저 비우기로 하셨군요.", False),                     # 리더가 한 일을 그대로 받는 말
    ("꼼꼼하게 따져 봐야 하는 자리였겠습니다.", False),            # 상황의 성질 — 리더의 솜씨를 맺는 서술어가 아니다
])
def test_p24e_recv_verdict(sent, hit):
    assert V.recv_verdict(sent) is hit and V.receive_eval(sent) is hit
    q = "그 뒤에 무엇을 하셨습니까?"
    assert ("recv_eval" in V.recv_issues(f"{sent} {q}", "납품 두 건이 겹쳐서 순서를 다시 짰습니다.", [])) is hit


def test_p24e_verdict_rewritten_then_dropped(sonnet):
    case = [("model", "최근에 일정이 한꺼번에 몰린 때가 있으셨습니까?"), ("user", "지난달 납품 두 건이 같은 주에 겹쳤습니다. 제가 순서를 다시 짰습니다.")]
    kw = dict(mode="mid", chapter="work_management", sub_name="업무계획 및 조직력", case=case, persona_name="Jessica")
    Q = "순서를 다시 짜실 때 무엇을 먼저 보셨습니까?"
    llm, meta = _LLM([f"그 주에 결정이 빠르셨습니다. {Q}", f"두 건이 한 주에 겹쳐 마음이 급하셨겠습니다. {Q}"]), {}
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (f"두 건이 한 주에 겹쳐 마음이 급하셨겠습니다. {Q}", "llm_retry") and meta["rewrite"] == "recv_eval"
    assert "단정" in llm.calls[1]["prompt"]
    llm, meta = _LLM([f"그 주에 결정이 빠르셨습니다. {Q}", f"그 주에 부담이 크셨습니다. {Q}"]), {}      # 다시 써도 단정 꼴이면 받는 말을 뗀다
    assert asyncio.run(V.render_s(llm, meta=meta, **kw)) == (Q, "llm_retry") and meta["recv_drop"] == "recv_eval"


# ── 2. '하나만 더' 질문 ────────────────────────────────────────────────────────────────────────────
CONVO = [("model", "최근에 되풀이되던 문제의 원인을 직접 파고드신 일이 있으셨습니까?"), ("user", "출고 오류가 석 달째 이어져서 제가 기록을 전부 뒤졌습니다."),
         ("model", "기록에서 무엇을 찾으셨습니까?"), ("user", "야간조 인계 때 품번이 빠진다는 걸 찾았습니다.")]


def test_p24e_final_ask_prompt_and_reask_check(sonnet):
    good = '{"thanks": "성과관리 이야기를 잘 들었습니다.", "direction": "기록을 먼저 펼쳐 놓고 풀어 가시는 방식이 이어집니다.", "question": "같은 오류가 다시 나지 않게 따로 해 두신 것이 있었습니까?"}'
    bad = good.replace("같은 오류가 다시 나지 않게 따로 해 두신 것이 있었습니까?", "아까 말씀하신 출고 건에서 원인을 찾으신 과정을 조금 더 들려주시겠습니까?")
    kw = dict(chapter="performance_management", sub_name="문제해결", convo=CONVO, fallback_q="겉으로 보이는 것과 실제 원인이 달랐던 문제를 풀어 보신 적, 근래에 있으십니까?",
              asked_qs=[CONVO[0][1]], sub_names=["문제해결", "실행력"], persona_name="Jessica", heard=CONVO[:2])
    # (P25 A-4) 첫 문장과 '하나만 더' 문구는 영역 순서로 정해 둔 것 — 모델이 쓴 thanks 는 쓰지 않는다(성과관리 = 둘째 영역)
    TH, NT = S.final_thanks("performance_management", "Jessica"), S.final_notice("performance_management", "Jessica")
    assert TH == "성과관리에서 겪으신 일들을 두루 들었습니다." and NT == "넘어가기 전에 한 가지만 더 여쭙겠습니다."
    llm, meta = _LLM([good]), {}
    text, how = asyncio.run(S.render_final_ask(llm, meta=meta, **kw))
    assert how == "llm" and text.endswith(f"{NT} 같은 오류가 다시 나지 않게 따로 해 두신 것이 있었습니까?")
    p = llm.calls[0]["prompt"]
    assert "확인할 행동: 원인을 어떻게 찾았는지, 같은 일이 다시 생기지 않게 무엇을 했는지" in p                  # 4의 단서
    assert "가리켜 물어도 된다" not in p and "아직 드러나지 않은 리더 본인의 행동" in p and "되묻지 않는다" in p
    assert "[이 주제로 이미 묻고 답을 들은 대화" in p and "아까 말씀하신" not in p and "조금 더" not in p   # 금지한 꼴을 문구로 적지 않는다
    # 되묻는 꼴 → 한 번 다시 쓰기
    llm, meta = _LLM([bad, good]), {}
    text, how = asyncio.run(S.render_final_ask(llm, meta=meta, **kw))
    assert how == "llm_retry" and "같은 오류가 다시 나지 않게" in text and "되물었다" in llm.calls[1]["prompt"]
    # 다시 써도 되물으면 사전의 다른 질문으로 — 잘 들었다는 말과 방향 문장은 쓴다
    llm, meta = _LLM([bad, bad]), {}
    text, how = asyncio.run(S.render_final_ask(llm, meta=meta, **kw))
    assert how == "fallback:question:reask" and text.endswith(f"{NT} {kw['fallback_q']}") and "아까" not in text
    assert text.startswith(f"{TH} 기록을 먼저 펼쳐 놓고")
    # heard 가 없으면 그 토막도 없다
    llm = _LLM([good])
    asyncio.run(S.render_final_ask(llm, **{**kw, "heard": None}))
    assert "[이 주제로 이미 묻고" not in llm.calls[0]["prompt"]
    for q, hit in (("그 과정을 좀 더 자세히 말씀해 주시겠습니까?", True), ("앞서 나온 일에서 무엇을 하셨습니까?", True),
                   ("팀원에게 한 번 더 설명하셔야 했던 때가 있었습니까?", False), ("다시 생기지 않게 하려고 무엇을 하셨습니까?", False)):
        assert bool(S._FINAL_REASK_RE.search(q)) is hit, q


# ── 1. 질문 없이 닫는 마무리 ───────────────────────────────────────────────────────────────────────
def test_p24e_area_close_three_pieces(sonnet):
    out = '{"direction": "기록을 먼저 펼쳐 놓고 풀어 가시는 방식이 이어집니다."}'
    PM = "performance_management"
    TH = S.final_thanks(PM, "Jessica")                       # (P25 A-4) 첫 문장은 영역 순서로 정해 둔 문장
    llm, meta = _LLM([out]), {}
    head, how = asyncio.run(S.render_area_close(llm, convo=CONVO, persona_name="Jessica", meta=meta, chapter=PM))
    assert (head, how) == (f"{TH} 기록을 먼저 펼쳐 놓고 풀어 가시는 방식이 이어집니다.", "llm") and llm.calls[0]["call_type"] == "coach_s1_close"
    assert f"{head} {S.next_area_line('사람관리', 'Jessica')}".endswith("이어서 '사람관리'로 넘어가겠습니다.")
    p = llm.calls[0]["prompt"]
    assert "question" not in p and "하나만" not in p and "감사 인사는 쓰지 않는다" not in p
    # 방향 문장이 떨어지면(값 매김·길이) 한 번 다시 쓰고, 남으면 방향 문장만 뺀다
    long_d = out.replace("기록을 먼저 펼쳐 놓고 풀어 가시는 방식이 이어집니다.", "기록을 꼼꼼하셨고 훌륭하게 풀어 가셨습니다.")
    llm = _LLM([long_d, long_d])
    head, how = asyncio.run(S.render_area_close(llm, convo=CONVO, persona_name="Jessica", chapter=PM))
    assert head == TH and how.startswith("fallback:direction:")
    # 마지막 영역 — 감사 인사를 쓰지 않는다(뒤에 감사 인사로 시작하는 종료 문구가 붙는다)
    thx = '{"direction": "기록을 펼쳐 놓고 풀어 가신 이야기를 들려주셔서 감사합니다."}'
    llm = _LLM([thx, out])
    head, how = asyncio.run(S.render_area_close(llm, convo=CONVO, persona_name="Jessica", last=True, chapter=PM))
    assert how == "llm_retry" and "감사" not in head and "감사 인사는 쓰지 않는다" in llm.calls[0]["prompt"] and "감사 인사가 들어 있었다" in llm.calls[1]["prompt"]
    llm = _LLM([thx, thx])
    head, how = asyncio.run(S.render_area_close(llm, convo=CONVO, persona_name="Jessica", last=True, chapter=PM))
    assert head == TH and "감사" not in head
    llm = _LLM([thx])                                        # 마지막 영역이 아니면 감사 인사도 그대로 쓴다
    assert asyncio.run(S.render_area_close(llm, convo=CONVO, persona_name="Jessica"))[1] == "llm"


def test_p24e_area_close_stub_and_final_receive_last(sonnet, monkeypatch):
    llm = _LLM(["말씀해 주셔서 감사합니다.", "말씀해 주셔서 감사합니다."])
    s, how = asyncio.run(S.render_final_receive(llm, question="따로 해 두신 것이 있었습니까?", answer="인계표에 품번 칸을 넣었습니다.", persona_name="Ella", last=True))
    assert (s, how) == ("말씀 잘 들었어요.", "fallback:thanks_word") and "감사 인사는 쓰지 않는다" in llm.calls[0]["prompt"]
    llm = _LLM(["인계표까지 손보신 일이었군요."])
    s, how = asyncio.run(S.render_final_receive(llm, question="따로 해 두신 것이 있었습니까?", answer="인계표에 품번 칸을 넣었습니다.", persona_name="Ella", last=True))
    assert how == "llm" and "감사" not in s
    monkeypatch.setenv("FM_LLM_STUB", "1")
    assert asyncio.run(S.render_area_close(None, convo=CONVO, persona_name="Lucas")) == ("이 영역의 이야기, 잘 들었습니다.", "stub")
    assert asyncio.run(S.render_area_close(None, convo=CONVO, persona_name="Ella")) == ("이 영역의 이야기, 잘 들었어요.", "stub")


# ── 6. 자잘한 것 ───────────────────────────────────────────────────────────────────────────────────
def test_p24e_bridge_phrase_comma_and_leads(sonnet):
    assert S._end_mark("창고 쪽으로 눈을 돌려서,") == "창고 쪽으로 눈을 돌려서." and S._end_mark("끝났습니다") == "끝났습니다."
    assert S._join_mark("창고 쪽으로 눈을 돌려서,") == "창고 쪽으로 눈을 돌려서," and S._join_mark("창고 쪽으로 눈을 돌려서") == "창고 쪽으로 눈을 돌려서,"
    assert S._join_mark("이제 창고 이야기로 가 보겠습니다") == "이제 창고 이야기로 가 보겠습니다." and S._join_mark("창고 일도 궁금해서요.") == "창고 일도 궁금해서요."
    case = [("model", "그때 무엇을 하셨습니까?"), ("user", "인계표에 품번 칸을 넣고 야간조와 같이 맞춰 봤습니다.")]
    out = '{"closing": "야간조와 같이 맞춰 보셨군요.", "bridge": "창고 쪽으로 눈을 돌려서,", "question": "늘 하던 방식이 답답해 새로 해 보신 일이 있으셨습니까?"}'
    llm, meta = _LLM([out]), {}
    text, how = asyncio.run(S.render_bridge(llm, case=case, next_q="늘 하던 방식이 답답해서 새로 시도해 보신 일, 최근에 있으셨습니까?", persona_name="Jessica",
                                            coach_said=[], prior_leads=["이번에는", "이번에는", "이제"], meta=meta))
    assert how == "llm" and text == "야간조와 같이 맞춰 보셨군요. 창고 쪽으로 눈을 돌려서, 늘 하던 방식이 답답해 새로 해 보신 일이 있으셨습니까?"
    assert ",." not in text and meta["lead"] == "창고"
    p = llm.calls[0]["prompt"]
    assert "[앞의 넘어가는 턴이 bridge 를 시작한 말 — 이번에는 다른 말로 시작한다] 이번에는, 이제" in p
    assert "턴마다 같은 말머리로 시작하지 않는다" in p and p.count("○○") >= 2      # 다른 꼴의 뼈대(빈칸 꼴)
    llm = _LLM([out])
    asyncio.run(S.render_bridge(llm, case=case, next_q="늘 하던 방식이 답답해서 새로 시도해 보신 일, 최근에 있으셨습니까?", persona_name="Jessica", coach_said=[]))
    assert "bridge 를 시작한 말" not in llm.calls[0]["prompt"]      # 앞선 넘어가는 턴이 없으면 그 줄도 없다
    assert S.bridge_lead("끝까지 들으셨다는 대목이 남습니다. 이번에는 일의 방식 쪽으로 가 보겠습니다. 새로 해 보신 일이 있으셨습니까?") == "이번에는"
    assert S.bridge_lead("방향을 조금 틀어 보면, 새로 해 보신 일이 있으셨습니까?") == "방향을"


def test_p24e_route_wiring():
    from diag_project.routes import diagnoses as D
    src = inspect.getsource(D._submit_message_phase3a)
    assert "_s1_close = _cv2.sonnet()\n" in src and "_cs1_c.render_area_close(" in src and "last=not _next_ch" in src      # 1. 어떤 경로로 닫혀도 새 마무리
    assert "_bei.bei_turns(_store, chapter) >= _bei.chapter_budget(chapter) + 1" in src and '_tm["final_ask_skip"] = "budget"' in src
    assert 'await _close_and_map(_ep, "no_case" if _no_case else "sweep_done")' in src                                    # 2. 없다는 답만 사례 없음
    assert '"strength": "weak", "quote": (_bei_user_text or "")[:160]' in src and "heard=_heard_s1" in src
    assert "_areg_cs(_cv2.formal_alias(" in src and "prior_leads=[_cs1.bridge_lead(" in src                              # 6. 종료 문구 말투 · 잇는 말


# ── 1·2. 스텁 라우트 — 영역이 닫히는 두 경로 ──────────────────────────────────────────────────────────
def _run_area(client: TestClient, monkeypatch, coach_key: str, *, budget: int | None):
    """조직관리 한 영역을 스텁 라우트로 완주 — (원장, [(role, instr, chapter, content)]). budget 을 주면 영역 예산을 그 수로 줄인다."""
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    from pathlib import Path

    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import ChatMessage, DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from diag_project.services import bei_engine as B
    from sqlalchemy import select
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    if budget is not None:
        monkeypatch.setitem(B.CHAPTER_BUDGET, CH, budget)
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}[coach_key]
    leader = Leader(_load_profile(str(Path(__file__).resolve().parents[1] / "tools/sim_profiles/edu_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p24e-{coach_key}-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": coach_uuid, "participant_id": login.json()["participant_id"],
                                                         "template_id": TEMPLATE_ID, "force_new": True}, headers=hdr)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]
    coach_text, queue, meta, done = start.json().get("coach_response_message") or "", list(ONBOARDING), {}, False
    for i in range(1, 60):
        u = queue.pop(0) if queue else asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=meta.get("instruction_used"),
                                                                 target_sub=meta.get("target"), bei_state=meta.get("bei_state"),
                                                                 probe=meta.get("probe_type_used"), bei=meta.get("bei")))
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        assert body.get("llm_error") is not True, body
        coach_text = body.get("coach_response_message") or ""
        assert coach_text.strip(), f"턴 {i} 빈 응답"
        meta = body.get("_phase3a_metadata") or {}
        if body.get("is_topic_completed") and body.get("has_next_chapter"):
            done = True
            break
    assert done, f"59턴 안에 조직관리를 닫지 못함(마지막 meta={meta})"

    async def _q():
        async with async_session() as db:
            sess = await db.get(DiagnosisSession, uuid.UUID(sid))
            rows = (await db.execute(select(ChatMessage).where(ChatMessage.session_id == uuid.UUID(sid)).order_by(ChatMessage.created_at.asc()))).scalars().all()
            return dict(sess.self_assessment_data or {}), [(m.role, m.instruction_used, m.chapter, m.content) for m in rows]
    return client.portal.call(_q)


@pytest.mark.parametrize("coach_key, thanks, nxt", [("6", "조직관리 이야기, 잘 들었습니다.", "이어서 '성과관리'로 넘어가겠습니다."),
                                                     ("1", "조직관리 이야기, 잘 들었어요.", "이어서 '성과관리'로 넘어갈게요.")])
def test_p24e_route_budget_spent_closes_without_final_ask(client: TestClient, seed_data, monkeypatch, coach_key, thanks, nxt, capsys):
    """예산 소진으로 닫히는 경로 — '하나만 더' 질문도 종전의 긴 요약도 없이 [잘 들었다는 말] + (방향 문장 — 스텁에는 없다) + [다음 영역 안내]."""
    from diag_project.services import bei_engine as B
    store, rows = _run_area(client, monkeypatch, coach_key, budget=3)
    coach = [(ins, txt) for role, ins, ch, txt in rows if role == "model"]
    assert coach[-1][0] == "CHAPTER_READY_TO_END" and coach[-1][1] == f"{thanks} {nxt}", coach[-1]
    assert B.bei_turns(store, CH) >= B.chapter_budget(CH) + 1 and not B.final_asked(store, CH)      # 예산(+ 한 턴)을 다 써서 묻지 않았다
    assert not any("하나만 가볍게 더" in txt for _, txt in coach)
    assert not B.unasked(store, CH, [v["name"] for v in __import__("diag_project.data.competencies", fromlist=["COMPETENCY_FRAMEWORK"]).COMPETENCY_FRAMEWORK[CH]["indicators"].values()])
    with capsys.disabled():
        print(f"\n[P24-4 1 · 예산 소진 경로 · 코치 {coach_key}] 리더 답 {B.bei_turns(store, CH)} / 예산 {B.chapter_budget(CH)} — 닫는 턴: {coach[-1][1]}")


def test_p24e_route_final_ask_then_receive(client: TestClient, seed_data, monkeypatch, capsys):
    """예산이 남은 경로 — '하나만 더' 질문 → 그 답 → [받는 말] + [다음 영역 안내]. 답은 그 하위역량의 근거로 적힌다(없다는 답이 아니면)."""
    from diag_project.services import bei_engine as B
    store, rows = _run_area(client, monkeypatch, "6", budget=None)
    coach = [(ins, txt) for role, ins, ch, txt in rows if role == "model"]
    assert coach[-1][0] == "CHAPTER_READY_TO_END" and coach[-1][1] == "말씀 잘 들었습니다. 이어서 '성과관리'로 넘어가겠습니다.", coach[-1]
    ask = coach[-2][1]
    assert ask.startswith("조직관리 이야기, 잘 들었습니다.\n\n하나만 가볍게 더 여쭙겠습니다. ") and ask.rstrip().endswith("?")
    assert B.final_asked(store, CH) and B.bei_turns(store, CH) <= B.chapter_budget(CH) + 1
    fin = [e for e in B.episodes(store, CH) if e.get("final_ask")]
    # 스텁 리더는 이 질문에 앞에서 한 답(첫 사례의 일)을 다시 낸다 — 없다는 답이 아니므로 사례 없음이 아니라 그 하위역량의 근거로 적힌다
    assert len(fin) == 1 and fin[0]["status"] == "sweep_done" and fin[0]["promote_end"] == "final", fin
    assert any(x["sub"] == fin[0]["opener_sub"] for x in fin[0].get("labels") or []), fin[0]      # 그 하위역량의 근거 한 줄
    assert fin[0]["opener_sub"] not in (store.get("unconfirmed") or {}).get(CH, []) and fin[0]["opener_sub"] not in (store.get("no_case_subs") or {}).get(CH, [])
    with capsys.disabled():
        print(f"\n[P24-4 · 예산이 남은 경로] '하나만 더' 사례 상태 {fin[0]['status']} · 근거 {[(x['sub'], x['strength']) for x in fin[0].get('labels') or []]}"
              f"\n  질문 턴: {ask!r}\n  닫는 턴: {coach[-1][1]}")


def test_p24e_route_decider_closes_area_itself(client: TestClient, seed_data, monkeypatch, capsys):
    """결정기가 스스로 영역을 닫는 턴(영역 턴 안전망) — 사례가 열려 있어도 종전의 긴 요약 없이 [잘 들었다는 말] + [다음 영역 안내]. '하나만 더'도 없다."""
    from diag_project.services import bei_engine as B
    from diag_project.services import instruction_decider as ID
    monkeypatch.setitem(ID.MAX_TURNS, CH, 5)
    store, rows = _run_area(client, monkeypatch, "6", budget=None)
    coach = [(ins, txt) for role, ins, ch, txt in rows if role == "model"]
    assert coach[-1] == ("CHAPTER_READY_TO_END", "조직관리 이야기, 잘 들었습니다. 이어서 '성과관리'로 넘어가겠습니다."), coach[-1]
    assert not B.final_asked(store, CH) and not any("하나만 가볍게 더" in txt for _, txt in coach)
    with capsys.disabled():
        print(f"\n[P24-4 1 · 결정기가 스스로 닫는 경로] 리더 답 {B.bei_turns(store, CH)} — 닫는 턴: {coach[-1][1]}")
