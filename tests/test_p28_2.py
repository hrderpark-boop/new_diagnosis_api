"""(2026-12-14 P28-2) 시뮬 p281 판정 반영 — 결함 넷 + 받는 말 다듬기. 5점 척도(FM_SCALE5=1) · Sonnet 경로.

  1. 받는 방식 입력('앞서 쓴 받는 방식' · '이미 쓴 공감 표현')이 실제 기록과 맞는다 — p281 의 실제 코치 턴으로 고정한다.
  2. 보기 베낌 검사의 대상은 보기의 받는 말·질문 문장 — 건너가는 말의 흔한 틀은 아니다.
  3. 코치 자신의 감각 검사는 코치가 주어인 감각·감정만 — 리더의 말을 되짚은 것은 걸리지 않는다.
  4. 앞 절('이미 말씀하신 일과는 다른 장면으로')이 붙은 여는 질문에서도 사례 없음 세 단계가 돈다. '그 일뿐'은 리더가 앞의 일을 가리켰을 때만.
  받는 말 다듬기(지시문·보기) · 넘어가는 턴(고정 문장은 세 번 없다 뒤에만).
LLM 호출 없음. 실행: pytest tests/test_p28_2.py
"""
import asyncio
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from diag_project.data import competencies as K  # noqa: E402
from diag_project.services import bei_engine as B  # noqa: E402
from diag_project.services import coach_s1 as C1  # noqa: E402
from diag_project.services import coach_s5 as S  # noqa: E402
from diag_project.services import coach_v2 as V  # noqa: E402

# ── p281(2026-12-14 Lucas · 성과관리·사람관리)의 실제 코치 턴 ─────────────────────────────────────────────────────
#   이 턴들이 입력에 '공감 표현'·'가'로 들어가 있었다(54건 모두에 넘김말이, 17건에 '바로 앞 턴이 가'가).
R_OPEN = ("첫 영역, 성과관리부터 갑니다. 목표를 어떻게 정하고 점검하셨는지, 결과를 두고 팀원과 어떻게 이야기하셨는지 함께 짚어보겠습니다. "
          "리더님이 보시기에 '성과관리'는 무엇을 하는 일입니까?")
R_ALIGN = ("저희도 그 부분을 사람관리의 중심으로 봅니다.\n\n저희는 사람관리를 '구성원과의 관계 형성, 갈등 해결, 역량 개발 및 동기 부여를 통해 팀의 성과를 극대화하는 능력'으로 봅니다.\n"
           "· 갈등관리\n· 신뢰형성\n\n여기서 시작해 보겠습니다. 팀원 사이의 갈등을 직접 풀어 보신 일, 최근에 있으셨습니까?")
R_SUM = ("두 분을 따로 이십 분씩 만나 억울한 점을 들으시고, 다음 날 셋이 앉아 들은 이야기를 전해 주신 뒤 각자 말하게 해서 일을 나누는 것으로 정리하셨군요. "
         "그렇게 정리한 결과를 두 분이 그 자리에서 어떻게 받아들였고, 이후 교재 수정과 인쇄는 정해진 대로 진행되었습니까?")
R_SHORT = "네, 91%로 목표를 넘기셨군요. 그 점검을 하고 난 뒤로, 이수율 같은 숫자를 팀에서 지금은 어떻게 보고 계시고, 그 방식을 얼마나 이어 오셨습니까?"
R_ACK_BRIDGE = ("네, 알겠습니다. 이수율을 숫자로 점검하신 이야기는 잘 들었습니다. 이어서 또 다른 장면을 여쭙겠습니다. "
                "성과가 기대와 달랐던 팀원에게 솔직한 피드백을 전하신 적, 최근에 기억나는 장면이 있습니까?")
R_GUESS_BRIDGE = ("그 뒤로 두 번 더 부딪혔을 때도 두 분 사이를 직접 듣고 풀어 오셨군요. 그만큼 일이 리더님께 모였겠습니다. 그러면 다음 이야기로 넘어가겠습니다. "
                  "팀원들과 믿음을 쌓으려고 특별히 신경 써서 하신 일, 최근에 있으셨습니까?")
R_GUESS2 = ("팀원 두 분께 바라는 것을 묻고 그 말대로 맞춰 오셨는데, 따로 적어 두지 않고 기억으로 지켜 오셨군요. 챙길 것이 하나둘 늘어도 직접 다 품고 가셨겠습니다. "
            "팀원들과 서로 바라는 것을 맞춰 오신 이야기는 잘 들었습니다. 이어서 결이 조금 다른 장면을 여쭙겠습니다. 팀원들이 서로 맞물려 함께 일하도록 직접 나서서 하신 일, 최근에 떠오르는 것이 있습니까?")
R_NONE2 = "그럴 수 있습니다. 그러면 조금 다른 장면으로 여쭙겠습니다. 새로 맡은 팀에서 아직 거리감이 있던 분들과 신뢰를 쌓으신 일, 지난 몇 달 사이에 떠오르는 것이 있습니까?"
R_NONE3 = "네, 알겠습니다. 최근 일이 아니어도 좋습니다. 예전 일 가운데에서라도 팀원과 믿음을 쌓거나 되찾으려고 애쓰셨던 경험이 떠오르시면 들려주시겠습니까?"
R_FIXED = "알겠습니다. 그러면 다음 이야기로 넘어가겠습니다. 앞에서 들려주신 일 말고, 같은 문제가 자꾸 되풀이돼서 원인을 직접 파고들어 보신 일, 최근에 있으셨습니까?"
R_CLOSE = "성과관리에서 겪으신 일들을 두루 들었습니다. 팀 목표 한 줄까지 이어지게 직접 확인하고, 숫자와 거슬러 찾은 원인으로 점검하며 다음에 할 일을 정해 오셨습니다. 이어서 '사람관리'로 넘어가겠습니다."
REAL = (R_OPEN, R_ALIGN, R_SUM, R_SHORT, R_ACK_BRIDGE, R_GUESS_BRIDGE, R_GUESS2, R_NONE2, R_NONE3, R_FIXED, R_CLOSE)
# 리더의 마음을 짐작한 받는 말(테스트용으로 지은 문장 — 보기·프로필과 다른 상황)
EMP = "행사 전날 강당 예약이 겹친 것을 아셨군요. 하루 만에 자리를 다시 구해야 해서 꽤 다급하셨겠습니다. 그때 가장 먼저 누구에게 연락하셨습니까?"
EMP_P = "행사 전날 강당 예약이 겹친 것을 아셨군요. 하루 만에 자리를 다시 구해야 해서 꽤 다급하셨겠어요. 그때 가장 먼저 누구에게 연락하셨어요?"

CASE = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "지난달 창구 대기 줄이 길어져서 번호표 순서를 바꿨습니다."),
        ("model", "그때 순서는 어떻게 바꾸셨습니까?"), ("user", "민원이 잦은 업무를 앞 창구로 옮기고 안내 직원을 한 명 세웠습니다.")]
NQ = "최근에 팀원에게 일을 맡겨 보신 적이 있습니까?"


def _on(monkeypatch):
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_LLM_STUB", raising=False)


class _FakeLLM:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    async def _generate_with_retry(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0)


# ── 1. 받는 방식 입력 — 실제 기록과 맞는다 ───────────────────────────────────────────────────────────────────────
def test_p282_way_record_matches_the_real_turns():
    # p281 의 실제 턴에는 공감(가)이 한 번도 없었다 — '알겠습니다'·'여쭙겠습니다'·'넘어가겠습니다'·사실을 넘겨짚은 '…모였겠습니다'는 공감이 아니다
    for t in REAL:
        assert S.way_of(t) != "가" and not S.empathy_sents(S.receive_sents(t)), t
    assert [S.way_of(t) for t in REAL] == [None, None, "나", "나", "다", "나", "나", "다", "다", "다", None]      # (P29-4) R_SHORT 는 짧아도 한 일을 다시 말했다 — 되짚기
    # 받는 말로 세는 문장 — 건너가는 말('…잘 들었습니다', '…여쭙겠습니다', '…넘어가겠습니다')은 빠진다
    assert S.receive_sents(R_ACK_BRIDGE) == ["네, 알겠습니다."] and S.receive_sents(R_FIXED) == ["알겠습니다."]
    assert S.receive_sents(R_GUESS_BRIDGE) == ["그 뒤로 두 번 더 부딪혔을 때도 두 분 사이를 직접 듣고 풀어 오셨군요.", "그만큼 일이 리더님께 모였겠습니다."]
    assert S.receive_sents(R_OPEN) == [] and S.receive_sents(R_ALIGN) == [] and S.receive_sents(R_CLOSE) == []      # 영역 시작·마무리 턴
    # 입력 — 공감이 없던 기록에는 '이미 쓴 공감 표현' 칸이 없고, 방식의 차례는 글로 본 실제 기록 그대로다
    blk = S.ways_block(list(REAL))
    assert "공감 표현" not in blk and "가" not in blk.splitlines()[0].split("]", 1)[1].replace("~셨겠", "")
    assert blk.startswith("[이 영역에서 앞서 쓴 받는 방식 — 오래된 것부터, 맨 끝이 바로 앞 턴] 나, 나(~셨겠), 다, 다, 다\n") and "- 다)가 세 번 이어졌다." in blk      # 받는 말이 있는 최근 다섯 턴
    assert S.ways_block([R_OPEN, R_ALIGN]) == "" and S.ways_block([]) == "" and S.ways_block(None) == ""


def test_p282_only_a_guess_at_the_leaders_feeling_counts_as_empathy():
    assert S.way_of(EMP) == "가" and S.way_of(EMP_P) == "가"
    assert S.empathy_sents(S.receive_sents(EMP)) == ["하루 만에 자리를 다시 구해야 해서 꽤 다급하셨겠습니다."]
    # 지시문이 든 네 가지 꼴(문장은 상황에 맞게 새로 쓴다)과 해요체
    for x in ("많이 당황스러우셨겠습니다.", "쉽지 않으셨겠습니다.", "마음이 무거우셨겠습니다.", "난처하셨겠습니다.", "말을 꺼내기가 조심스러우셨겠어요.", "많이 답답하셨겠어요."):
        assert S.empathy_sents([x]) == [x], x
    # 공감이 아닌 것 — 사실을 넘겨짚은 추측 · 코치의 다음 행동 · 호응
    for x in ("그만큼 일이 리더님께 모였겠습니다.", "직접 다 품고 가셨겠습니다.", "같은 방식이 이어졌겠습니다.", "네, 알겠습니다.", "이어서 다른 장면을 여쭙겠습니다.",
              "그러면 다음 이야기로 넘어가겠습니다.", "그 뒤로도 그렇게 하셨겠습니다.", "많이 당황스러우셨군요."):
        assert S.empathy_sents([x]) == [], x
    # '바로 앞 턴이 가'는 바로 앞 턴에 공감이 있을 때만 — 맨 끝이 바로 앞 턴이다
    b1 = S.ways_block([R_SUM, EMP])
    assert b1.splitlines()[0].endswith("] 나(~군요), 가(~셨겠)") and "[이 영역에서 이미 쓴 공감 표현 — 다시 쓰지 않는다]\n- 하루 만에 자리를 다시 구해야 해서 꽤 다급하셨겠습니다.\n" in b1
    b2 = S.ways_block([EMP, R_SHORT, R_ACK_BRIDGE])
    assert b2.splitlines()[0].endswith("] 가(~셨겠), 나(~군요), 다") and "이번에는 나)를 쓰지 않고" in b2 and "여쭙겠습니다" not in b2 and "[이 영역에서 이미 쓴 짧은 호응] 알겠습니다(1번)\n" in b2 and "[이 영역에서 이미 되짚은 말 — 같은 내용을 다시 되짚지 않는다]\n- 네, 91%로 목표를 넘기셨군요.\n" in b2
    # 사례 안 턴·넘어가는 턴의 입력에 같은 기록이 들어간다
    u = S.build_user("mid", chapter="people_management", sub_name="갈등관리", case=CASE, coach_said=[R_SUM, EMP])
    assert b1 in u and u.endswith("이제 JSON 으로 씁니다.")
    ub = S.bridge_user(CASE, NQ, [EMP, R_ACK_BRIDGE], None)
    assert "] 가(~셨겠), 다\n" in ub and "- 하루 만에 자리를 다시 구해야 해서 꽤 다급하셨겠습니다.\n" in ub
    assert "[이 영역에서 이미 쓴 이음말 — 같은 문장을 되풀이하지 않는다]\n- 이어서 또 다른 장면을 여쭙겠습니다.\n\n" in ub


def test_p282_done_records_the_way_seen_in_the_text(monkeypatch):
    """모델이 적어 낸 way 와 별개로, 나간 글에서 본 방식과 공감 문장 수가 기록된다(보고·집계용)."""
    _on(monkeypatch)
    q = "그때 가장 먼저 누구에게 연락하셨습니까?"
    recv = "행사 전날 강당 예약이 겹친 것을 아셨군요. 하루 만에 자리를 다시 구해야 해서 꽤 다급하셨겠습니다."
    llm = _FakeLLM([json.dumps({"ask": "행동", "way": "나", "pick": 0, "receive": recv, "question": q}, ensure_ascii=False)])
    meta: dict = {}
    out = asyncio.run(V.render_s(llm, meta=meta, mode="mid", chapter="performance_management", sub_name="문제해결", persona_name="Lucas", case=CASE))
    # (P30-1 11) 공감은 한 문장 — 일을 짚는 앞 문장은 빠지고 공감 문장만 남는다
    assert out[0] == f"하루 만에 자리를 다시 구해야 해서 꽤 다급하셨겠습니다. {q}" and meta["way_seen"] == "가" and meta["empathy"] == 1 and meta["recv_guess"] == 1
    llm = _FakeLLM([json.dumps({"ask": "결과", "way": "가", "pick": 0, "receive": "네, 그러셨군요.", "question": q}, ensure_ascii=False)])
    meta = {}
    asyncio.run(V.render_s(llm, meta=meta, mode="mid", chapter="performance_management", sub_name="문제해결", persona_name="Lucas", case=CASE))
    assert meta["way_seen"] == "다" and meta["empathy"] == 0 and meta["recv_guess"] == 0


# ── 2. 보기 베낌 검사의 대상 ─────────────────────────────────────────────────────────────────────────────────────
def test_p282_example_copy_targets_only_receive_and_question_sentences():
    # p281 에서 걸렸던 건너가는 말의 흔한 틀 — 걸리지 않는다
    for x in ("이어서 다른 장면을 하나 여쭙겠습니다.", "이어서 또 다른 장면을 여쭙겠습니다.", "이어서 결이 조금 다른 장면을 여쭙겠습니다.", "이어서 다른 이야기를 하나 여쭙겠습니다.",
              "이번에는 결이 조금 다른 장면을 여쭙고 싶습니다.", "이어서 다른 쪽의 일을 하나 여쭙겠습니다.", "이어서 다른 쪽의 일을 하나 여쭤볼게요."):
        assert not S.example_copy(x), x
    # 보기의 받는 말·질문 문장을 그대로 옮긴 것 — 걸린다(사례 안 보기 다섯 · 넘어가는 턴 보기의 받는 말)
    for row in S._EX_FORMAL + S._EX_POLITE:
        for part in row[2:]:
            for sent in S.split_sentences(part):
                if len(S._squash(sent)) >= S.EXAMPLE_COPY_RUN:
                    assert S.example_copy(sent), sent
    assert S.example_copy("배차는 벽에 붙인 한 장만 보면 되게 하신 거네요.") and S.example_copy("두 곳의 요구가 한 주에 몰려 마음이 편치 않으셨겠어요.")
    exs = S.example_sentences()
    assert not any("여쭙" in e or "여쭤" in e for e in exs) and "배차는 벽에 붙인 한 장만 보면 되게 하신 거네요." in exs
    # 넘어가는 턴의 토막 검사 — 이음말(bridge)에서는 보기 베낌을 보지 않고 받는 말(closing)에서만 본다
    kw = dict(leader_texts=[t for r, t in CASE if r == "user"], next_q=NQ, sub_names=["권한위임"], persona="Lucas")
    c_iss, b_iss = S.bridge_piece_issues(S._BR_EX_FORMAL[2][2], "이어서 다른 쪽의 일을 하나 여쭙겠습니다.", **kw)
    assert c_iss == ["example_copy"] and b_iss == []


# ── 3. 코치 자신의 감각 — 리더의 말을 되짚은 것은 걸리지 않는다 ─────────────────────────────────────────────────────
def test_p282_coach_self_only_when_the_coach_is_the_subject():
    lt = ["팀원이 그 말은 기억해 두겠다고 답했지만 표정은 굳어 있었습니다."]
    # p281 에서 걸렸던 받는 말 — 리더가 전한 팀원의 말을 되짚었다
    quoted = "팀원이 기억해 두겠다고 답하셨지만 표정은 굳어 있었군요. 마음에 걸리셨겠습니다."
    assert V.self_sense(quoted, recv=True) and not S.coach_self(quoted, lt)
    for x in ("기억해 두겠다는 말만 돌아왔군요.", "팀원이 명심해서 기억해 두겠다며 자리를 떴군요."):
        assert not S.coach_self(x, lt), x
    # 코치가 주어인 감각·감정·기억 — 걸린다(리더가 같은 낱말을 썼어도)
    for x in ("그 장면이 제 귀에 남습니다.", "그 말은 저도 기억해 두겠습니다.", "그 대목이 마음에 남습니다.", "그 순간의 무게가 느껴집니다."):
        assert S.coach_self(x, lt), x
    kw = dict(leader_texts=lt, case_qs=[], asked=set(), plan="none")
    q = "그 뒤 그 팀원과는 어떤 이야기를 나누셨습니까?"
    assert "recv_self" not in S.text_issues(quoted, q, **kw) and "recv_self" in S.text_issues("그 장면이 제 귀에 남습니다.", q, **kw)
    assert "recv_eval" in S.text_issues("그 대처가 참 인상 깊습니다.", q, **kw)      # '인상 깊습니다'는 값 매기는 말 검사가 잡는다


def test_p282_empathy_is_not_an_echo_of_what_was_not_done():
    # '마음이 편치 않으셨겠습니다'의 '않으셨'은 하지 않은 일을 되짚은 것이 아니다 — 공감 문장은 그 검사에서 뺀다
    emp = "한 주 내내 두 곳 사이에서 조율하셨군요. 양쪽 요구가 한꺼번에 몰려 마음이 편치 않으셨겠습니다."
    assert V.recv_lack(emp) and not S.lack_echo(emp)
    assert S.lack_echo("따로 기록은 남기지 않으셨군요.")
    assert S.lack_echo("따로 기록은 남기지 않으셨군요. 마음이 무거우셨겠습니다.")      # 공감 문장이 붙어도 앞 문장의 되짚기는 걸린다
    kw = dict(leader_texts=["두 곳이 한꺼번에 납기를 당겨 달라고 했습니다."], case_qs=[], asked=set(), plan="none")
    assert "recv_lack" not in S.text_issues("두 곳의 요구가 겹쳤군요. 마음이 편치 않으셨겠습니다.", "그때 어느 쪽에 먼저 연락하셨습니까?", **kw)


# ── 4. 앞 절이 붙은 여는 질문의 답 — '그 일뿐'은 앞의 일을 가리켰을 때만 ──────────────────────────────────────────────
def test_p282_only_that_needs_a_pointer_to_the_earlier_story():
    for x in ("아까 말씀드린 것 말고는 없습니다.", "그 일이 전부입니다.", "그것밖에 없어요.", "그 일 말고는 딱히 없습니다. 그 일이 전부입니다.", "앞에서 말한 그 일뿐입니다.",
              "방금 말씀드린 일 외에는 떠오르지 않습니다."):
        assert S.only_that(x), x
    # 시뮬 리더의 '없다' 답 · 평범한 답 — 앞의 일을 가리키지 않았다(사례 없음 세 단계로 간다)
    for x in ("딱히 그런 일은 없었던 것 같아요.", "그쪽은 기억이 잘 안 나요.", "그런 적은 없었어요.", "음, 그건 바로 떠오르는 게 없네요.", "없습니다.", "",
              "지난달에 팀원 한 명이 지쳐 보여서 따로 점심을 했습니다."):
        assert not S.only_that(x), x
    src = (ROOT / "diag_project/routes/diagnoses.py").read_text(encoding="utf-8")
    assert "_only_r = True" in src and "_c5_o.only_that(_bei_user_text)" in src and "_opening_turn and _no_case and _only_r and" in src


def _lead_route(client, monkeypatch, answers: list[str]):
    """스텁 서버 — 첫 깊은 사례를 뒤의 한 하위역량의 강한 근거로 적어 두어 그 여는 질문에 앞 절이 붙게 하고, 그 질문부터 answers 를 차례로 답한다.
    (그 하위역량의 코치 턴들[(instruction, text)], 사례 원장, guard_log)."""
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.setenv("FM_SCALE5", "1")
    monkeypatch.delenv("FM_HALF_LEVEL", raising=False)
    monkeypatch.delenv("FM_REPEAT_OTHER", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    from sqlalchemy.orm.attributes import flag_modified
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    ch, sub = "organization_management", "변화관리(변화지향)"
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}["2"]          # Jessica(합쇼체)
    leader = Leader(_load_profile(str(ROOT / "tools/sim_profiles/summary_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p282-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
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
    injected, seen, left, log = False, [], list(answers), []
    for i in range(1, 60):
        instr = meta.get("instruction_used")
        if instr == "EPISODE_OPEN" and not injected:
            client.portal.call(_inject)
            injected = True
        if queue:
            u = queue.pop(0)
        elif left and ((not seen and instr == "SWEEP_ANCHOR" and meta.get("target") == sub) or seen):
            seen.append((instr, coach_text))
            u = left.pop(0)
        else:
            if seen:
                seen.append((instr, coach_text))
                break
            u = asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=instr, target_sub=meta.get("target"),
                                          bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei")))
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        coach_text = body.get("coach_response_message") or ""
        meta = body.get("_phase3a_metadata") or {}
        log.append((instr, u[:30], meta.get("instruction_used"), coach_text[:70]))
    assert injected and seen, log
    store = client.portal.call(_read)
    ep = next(e for e in B.episodes(store, ch) if e.get("opener_sub") == sub and e.get("kind") == "sweep" and not e.get("final_ask"))
    return seen, ep, [g for g in (store.get("guard_log") or []) if isinstance(g, dict)], sub, ch


def test_p282_route_three_steps_run_behind_a_lead_clause(client, seed_data, monkeypatch):
    """p281: '이미 말씀하신 일과는 다른 장면으로,' 앞 절이 붙은 여는 질문에 그냥 없다고 답했는데 '그 일뿐'으로 받아 세 단계가 나가지 않았다."""
    monkeypatch.setattr(B, "retold_lately", lambda *a, **k: True)      # (P30-1 10) 앞 절은 직전 두 사례 안에서 같은 이야기를 다시 썼을 때만 — 여기서는 그 상황을 본다
    seen, ep, gl, sub, ch = _lead_route(client, monkeypatch, ["딱히 그런 일은 없었던 것 같아요.", "그런 적은 없었어요.", "없습니다."])
    assert len(seen) == 4, seen
    (i0, t0), (i1, t1), (i2, t2), (i3, t3) = seen
    assert any(l in t0 for l in C1.Q_LEADS) and ep.get("other_than") == {"tag": 1, "n": 0}      # 앞 절이 붙은 여는 질문
    # ② 다른 장면의 대체 질문 → ③ 시기를 넓힌 질문 → 세 번째도 없다: 받아들이고 다음으로
    assert i1 == "NO_CASE_REFRAME" and t1.startswith(S.NONE_STEP2["formal"]) and V.has_question(t1)
    key = K.find_sub_key_by_name(ch, sub)
    assert i2 == "NO_CASE_REFRAME" and t2 == S.NONE_STEP3["formal"].format(scene=K.NONE_SCENES_S5[key])
    assert i3 != "NO_CASE_REFRAME" and ep.get("status") == "no_case" and ep.get("none_n") == 2 and ep.get("repeat_of") is None, ep
    assert [g.get("other_than") for g in gl if g.get("other_than")][0] == "none" and not any(g.get("repeat_accept") for g in gl)      # '그 일뿐'으로 받지 않았다
    # 세 번 '없다' 뒤 — 더 묻지 않고 다음 여는 질문으로 간다(스텁 서버는 넘김말 호출을 타지 않는다 — 받아들이는 문안은 아래 넘어가는 턴 테스트에서 고정한다)
    assert V.has_question(t3) and "예전 일 가운데에서라도" not in t3 and t3 not in (t0, t1, t2), t3


def test_p282_route_only_that_reply_still_accepts_the_earlier_story(client, seed_data, monkeypatch):
    """리더가 앞의 일을 가리켜 그것뿐이라고 했을 때는 종전(P26-9)대로 — 그 일을 받아들여 꼬리 질문 하나(세 단계로 가지 않는다)."""
    monkeypatch.setattr(B, "retold_lately", lambda *a, **k: True)      # (P30-1 10) 앞 절은 직전 두 사례 안에서 같은 이야기를 다시 썼을 때만 — 여기서는 그 상황을 본다
    seen, ep, gl, sub, ch = _lead_route(client, monkeypatch, ["아까 말씀드린 것 말고는 없습니다."])
    (i0, t0), (i1, t1) = seen
    assert any(l in t0 for l in C1.Q_LEADS)
    assert i1 == "SWEEP_FOLLOWUP" and ep.get("repeat_of") == 1 and not ep.get("none_n"), (seen, ep)
    assert any(g.get("repeat_accept") and g.get("other_than") == "only" for g in gl)


# ── 받는 말 다듬기 — 지시문과 보기(검사를 새로 쌓지 않는다) ───────────────────────────────────────────────────────────
def test_p282_system_lines_and_examples(monkeypatch):
    _on(monkeypatch)
    sys_f = S.build_system("mid", "Lucas", sub_name="문제해결", can_close=True, single_tail=False, prior=False, then_asked=False)
    for part in ("방금 답에서 처음 나온 것 하나만 골라 코치의 말로 다시 말한다. 한 문장, 열 어절 안팎이다.", "들은 사람이 제 말로 짧게 확인하는 말이다",      # 5
                 "받는 말에서 한 말을 질문에서 다시 풀어 말하지 않는다", "'그때', '그 자리에서', '그 뒤로'처럼 가리키는 말로 잇고",      # 6
                 "한두 어절로만 받고 바로 묻는다. 답의 내용은 옮기지 않는다. 앞에서 쓴 호응과 다른 말로 한다 — 같은 호응은 한 영역에서 세 번을 넘기지 않는다. '네,' 뒤에 답의 내용을 붙이면 그것은 나)다.",      # 7
                 "일이 크게 틀어졌거나, 사람 사이의 다툼이나 불만을 마주했거나, 팀원이 눈에 띄게 처지거나 힘들어하는 것을 마주했거나, 압박이나 부당한 요구를 받았거나, 실패한 일", "짐작하는 것은 리더 본인의 마음뿐이다",      # 8
                 "리더가 무엇을 했을지를 짐작하는 말은 공감이 아니다", "평범한 업무 판단에는 붙이지 않는다. 한 사례에서 한 번만 쓴다.",
                 "한 턴에 한 가지만 묻는다. 두 가지가 떠오르면 아래 순서에서 앞선 것 하나만 묻고", "한 문장 안에 물음 둘을 '-고', '-며'로 잇지 않는다.",      # 9
                 "열린 꼴로 묻는다", "리더가 했는지 아직 듣지 못한 일을 확인할 때만",      # 10 → (P30-4 1) 있었는지 모르는 일은 있었는지부터 묻는다 → (P31-1 B-2) 그때 한 일을 확인할 때만
                 "풀이하거나 잘됐다고 값을 매기는 문장을 덧붙이지 않는다", "한 일이 있으면 그 일만 받고, 없으면 짧은 호응만 쓴다"):      # 12
        assert part in sys_f, part
    # p281 의 실제 문장(사용자가 든 금지 예)은 지시문·보기에 넣지 않았다 — 금지 예도 베낀다(CLAUDE.md)
    whole = sys_f + S.bridge_system("Lucas") + S.build_system("mid", "Ella", sub_name="문제해결", can_close=True, single_tail=False, prior=False, then_asked=False) + S.bridge_system("Ella")
    for gone in ("리더님께 모였겠", "품고 가셨겠", "같은 방식이 이어졌겠", "쓰인 셈", "그어 두신 셈", "어떻게 진행하셨고", "옛 판", "이십 분씩"):
        assert gone not in whole, gone
    # 해요체 코치 — 지시문의 꼴과 보기가 해요체
    sys_p = S.build_system("mid", "Ella", sub_name="문제해결", can_close=False, single_tail=False, prior=False, then_asked=False)
    assert "'~셨겠어요'" in sys_p and "셨겠습니다" not in sys_p and "습니까" not in sys_p.replace("'~습니다/~습니까'", "") and "'~신 것이 있으세요', '~신 적이 있으세요'" in sys_p
    assert "습니까" not in S.bridge_system("Ella").replace("'~습니다/~습니까'", "") and "'~신 것이 있습니까', '~신 적이 있습니까'" in sys_f      # (P30-4 1) 종전 보기는 '있었습니까', '됐습니까'(쓰지 말라는 꼴)였다
    # 보기 — 되짚기는 한 문장·열두 어절 이하, 짧은 호응은 한마디, 공감은 리더의 마음을 짐작한 문장, 질문은 한 가지를 열린 꼴로
    for rows in (S._EX_FORMAL, S._EX_POLITE):
        for said, way, recv, q in rows:
            sents = [x for x in S.split_sentences(recv) if x.strip()]
            assert S.way_of(f"{recv} {q}".strip()) == way, (way, recv)
            assert len(sents) in ((1, 2) if way == "가" else (1,) if recv else (0,)) and all(len(x.split()) <= 12 for x in sents), recv
            assert q.count("?") == 1, q
            assert any(w in q for w in ("어떤", "어떻게", "무엇", "무슨", "뭐라고", "누구")), q
            assert S.text_issues(recv, q, leader_texts=[said], case_qs=[], asked=set(), plan="none") in ([], ["example_copy"]), recv      # 보기 자체는 남긴 검사에 걸리지 않는다
    for rows in (S._BR_EX_FORMAL, S._BR_EX_POLITE):
        for _, _, closing, bridge in rows:
            assert len([x for x in S.split_sentences(bridge) if x.strip()]) == (1 if bridge else 0) and not V.has_question(bridge) and not V.has_question(closing)
    assert "그보다 앞의 답으로 돌아가지 않는다" in S.BRIDGE_SYSTEM and "그 질문의 내용이나 주제를 미리 말하지 않는다" in S.BRIDGE_SYSTEM
    assert S.NONE_BRIDGE["formal"] not in S.bridge_system("Lucas") and S.NONE_BRIDGE["polite"] not in S.bridge_system("Ella")      # 고정 문장은 보기에 없다


# ── 넘어가는 턴 — 고정 문장은 세 번 없다 뒤에만 ────────────────────────────────────────────────────────────────────
def _bridge(replies, case=CASE, said=None, persona="Lucas"):
    meta: dict = {}
    llm = _FakeLLM([json.dumps(r, ensure_ascii=False) if isinstance(r, dict) else r for r in replies])
    out = asyncio.run(C1.render_bridge(llm, case=case, next_q=NQ, persona_name=persona, coach_said=list(said or []), sub_names=["권한위임"], meta=meta, prior_leads=["이번에"], avoid_frames=[]))
    return out[0], out[1], meta, llm


def test_p282_bridge_keeps_the_clean_piece_and_never_falls_to_the_fixed_line(monkeypatch):
    _on(monkeypatch)
    good_c, good_b = "앞 창구로 옮기고 안내도 따로 두셨군요.", "이번에는 조금 다른 장면을 하나 여쭙고 싶습니다."
    bad_c, bad_b = "그 장면이 제 귀에 남습니다.", "이번에는 권한위임을 여쭙겠습니다."
    # 처음 것의 받는 말은 깨끗했고 이음말이 걸렸다 → 다시 쓴 것은 이음말이 깨끗하고 받는 말이 걸렸다: 깨끗한 쪽을 하나씩 쓴다(짧은 호응으로 바꾸지 않는다)
    text, how, meta, llm = _bridge([{"closing": good_c, "bridge": bad_b}, {"closing": bad_c, "bridge": good_b}])
    assert text == f"{good_c} {good_b} {NQ}" and how == "llm_retry" and meta["closing_kept"] == "first" and "closing_swap" not in meta and "bridge_swap" not in meta
    assert len(llm.calls) == 2 and S.BRIDGE_NOTES["sub_name"] in llm.calls[1]["prompt"]
    # 두 번 다 받는 말의 둘째 문장이 걸렸다 — 걸린 문장만 빼고 쓴다
    two = f"{good_c} {bad_c}"
    text, how, meta, llm = _bridge([{"closing": two, "bridge": good_b}, {"closing": two, "bridge": good_b}])
    assert text == f"{good_c} {good_b} {NQ}" and meta["closing_kept"] == "part"
    # 두 번 다 통째로 걸렸다 — 받는 말은 짧은 호응, 이음말은 정해진 이음말 가운데 가장 오래 쓰지 않은 것. 고정 문장은 쓰지 않는다
    text, how, meta, llm = _bridge([{"closing": bad_c, "bridge": bad_b}, {"closing": bad_c, "bridge": bad_b}], said=["네, 알겠습니다. 질문입니까?"])
    assert meta["closing_swap"] == "recv_self" and meta["bridge_swap"] == "sub_name" and meta["bridge"] == "" and text.endswith(NQ)      # (P29-1 C-10) 걸린 이음말은 뺀다
    assert V.recv_of(text)[0] in S.SHORT_ACKS["formal"] and S.NONE_BRIDGE["formal"] not in text
    # 한 일이 든 답 뒤의 넘어가는 턴은 어떤 길로도 고정 문장을 내지 않는다
    for replies in ([{"closing": good_c, "bridge": good_b}], [{"closing": bad_c, "bridge": bad_b}, {"closing": good_c, "bridge": bad_b}], ["JSON 아님", {"closing": "", "bridge": good_b}]):
        text, how, meta, llm = _bridge(replies)
        assert text and S.NONE_BRIDGE["formal"] not in text and text.endswith(NQ), (replies, text)
    # 고정 문장 — 세 번 물어 세 번 다 없다고 한 이야기에서만(모델을 부르지 않는다). 해요체 코치는 해요체 문장
    none2 = [("model", "최근에 그런 일이 있으셨습니까?"), ("user", "그런 적은 없었어요."), ("model", "다른 장면은 있으셨습니까?"), ("user", "딱히 없습니다.")]
    none3 = none2 + [("model", "예전 일 가운데에서라도 떠오르시면 들려주시겠습니까?"), ("user", "없습니다.")]
    t2, h2, _, l2 = _bridge([], case=none2)
    t3, h3, _, l3 = _bridge([], case=none3)
    assert h2 == "fixed:none_short" and S.NONE_BRIDGE["formal"] not in t2 and h3 == "fixed:none" and S.NONE_BRIDGE["formal"] in t3 and l2.calls == l3.calls == []
    tp, hp, _, _ = _bridge([], case=none3, persona="Ella")
    assert hp == "fixed:none" and S.NONE_BRIDGE["polite"] in tp and "넘어가겠습니다" not in tp


def test_p282_fixed_line_passes_the_bridge_checks():
    kw = dict(leader_texts=["x"], next_q=NQ, sub_names=["권한위임"])
    for reg, persona in (("formal", "Lucas"), ("polite", "Ella")):
        assert S._piece_issues(S.NONE_BRIDGE[reg], "bridge", persona=V.formal_alias(persona), **kw) == []
    assert not hasattr(S, "LINKS") and not hasattr(S, "pick_link")      # (P29-4 3) 정해 둔 이음말 셋은 없앴다


# ── 회귀 점검 조건(5점 척도 실행) — 새 방향에 맞춘 표 ────────────────────────────────────────────────────────────────
def test_p282_regression_conditions_for_scale5_runs():
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC
    labels = [x[0] for x in RC.S5_LIMITS]
    assert labels == ["세션 completed", "받는 말 없는 턴 0", "가정 질문 0", "같은 질문 되풀이 0", "판정·점검 상태를 말한 턴 0", "내부 표지 0", "깨진 꼴 0",
                      "받는 방식이 한 꼴로 이어진 최대 횟수 ≤ 4", "사례 안 다시 쓰기 ≤ 25%", "응답 p95 ≤ 9.0초(영역 안 코치 턴 전체)"]
    # 버린 조건 — 새 표에 없고, 종전 표(5점 척도가 꺼진 실행)는 그대로다
    assert len(RC.S5_DROPPED) == 4 and not any(k in " ".join(labels) for k in ("되짚는 턴", "꼬리 질문", "8어절"))
    assert any(x[0].startswith("a) 되짚는 턴") for x in RC.LIMITS) and any(x[0].startswith("8어절 미만 꼬리 질문") for x in RC.LIMITS)

    def m(t, instr, text, **g):
        return {"t": t, "role": "model", "chapter": "people_management", "instr": instr, "content": text, "guard": g}

    def u(text):
        return {"role": "user", "chapter": "people_management", "content": text}
    mid = lambda **kw: {"v2": "mid", "v2_meta": {"p28": 1, **kw}}      # noqa: E731
    na = "대기 줄이 길어져 창구 순서를 그렇게 바꾸셨군요. 다만 그 자리에서 직원들은 어떤 말을 했습니까?"
    rows = [m(1, "COMPETENCY_ALIGN", "저희도 그렇게 봅니다.\n\n· 갈등관리\n\n최근에 그런 일이 있으셨습니까?", total=2.0), u("있었습니다."),
            m(2, "EPISODE_PROBE", na.replace("다만 ", ""), total=3.0, **mid()), u("답1"),
            m(3, "EPISODE_PROBE", "민원이 잦은 업무를 맨 앞 창구로 옮기셨군요. 그렇게 옮긴 뒤 대기 줄은 어떻게 달라졌습니까?", total=3.0, **mid(rewrite="hon")), u("답2"),
            m(4, "EPISODE_PROBE", "줄 앞에 안내 직원까지 한 명 따로 세우셨군요. 그 일을 하고 난 뒤로 창구에서는 지금 순서를 어떻게 정하고 있습니까?", total=3.0, **mid()), u("답3"),
            m(5, "EPISODE_PROBE", "지금은 창구 직원들이 주마다 돌아가며 정하고 있군요. 그 자리에서 직원들은 어떤 말을 했습니까?", total=4.0, **mid()), u("답4"),      # 같은 질문 · 나 네 번째
            m(6, "EPISODE_OPEN", "직원들이 돌아가며 순서를 정하는 데까지 이어졌군요. 그러면 다음 이야기로 넘어가겠습니다. 팀원에게 일을 맡겨 보신 일, 최근에 있으셨습니까?",
              total=9.5, s1="bridge:llm_retry", s1_meta={"p28": 1, "rewrite": "ahead"}), u("답5"),      # 나 다섯 번째 · 고정 문장으로 나간 넘어가는 턴
            m(7, "EPISODE_PROBE", "비슷한 일이 또 생긴다면 어떻게 하시겠습니까?", total=3.0, **mid()), u("없어요"),      # 받는 말 없음 · 가정 질문
            m(8, "NO_CASE_REFRAME", R_NONE3, total=1.0), u("없습니다."),
            m(9, "SWEEP_ANCHOR", "네, 알겠습니다. 그러면 다음 이야기로 넘어가겠습니다. 팀원의 마음을 살펴 먼저 움직이신 일, 최근에 있으셨습니까?",
              total=5.0, s1="bridge:fixed:none", s1_meta={"p28": 1, "no_case_fixed": 1}), u("답6"),
            m(10, "SWEEP_FOLLOWUP", "네, 그러셨군요. 아직 듣지 못한 것이 있습니다. 그때 팀원에게는 무슨 말을 하셨습니까?", total=3.0, **mid()), u("답7"),      # 점검 상태
            m(11, "SWEEP_ANCHOR", "두루 들었습니다.\n\n끝으로 하나만 더 듣고 싶습니다. 평소 어떻게 하십니까?", total=6.0, s1="final_ask:llm")]
    c = RC.s5_conditions({"status": "completed", "rows": rows})
    assert c["completed"] == 1 and c["inner_n"] == 6 and c["rewrite_n"] == 1 and c["rewrite_pct"] == 16.7
    assert c["no_recv_n"] == 1 and c["no_recv_list"][0].startswith("t7 ") and c["hypo_n"] == 1 and c["same_q_n"] == 1 and c["same_q_list"][0].startswith("t5 ")
    assert c["state_n"] == 1 and c["state_list"][0].startswith("t10 ") and c["mark_n"] == 0 and c["broken_n"] == 0
    assert c["way_run_max"] == 5 and c["way_cnt"] == {"가": 0, "나": 6, "다": 2, "라": 1} and c["way_run_at"].endswith("t6 '나' 5번째")
    assert c["bridge_n"] == 2 and c["bridge_rewrite_n"] == 1 and c["fixed_n"] == 1 and c["fixed_list"][0].startswith("t6 ")      # 세 번 없다 뒤의 고정 문장(t9)은 세지 않는다
    assert c["area_n"] == 11 and c["p95_all"] == 9.5 and c["p95_inner"] == 4.0 and c["p95_bridge"] == 9.5
    text, ok = RC.s5_report("x", [], [], 0.0, 0.0, False)
    assert ok and "버린 조건" in text
