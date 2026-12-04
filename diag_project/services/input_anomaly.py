"""사용자 입력 이상 판정 (2026-10-28 P0-4·P0-7) — 순수 함수. LLM 호출 없음.

턴 핸들러(diagnoses._submit_message_phase3a)가 decider 뒤·LLM 호출 전에 이 판정으로
'시스템 고정 응답' 턴을 만든다. 원장(asked)·사건은 전진하지 않고, 직전 질문을 다시 낸다.

판정 종류(우선순위 순):
  repeat_prev   직전 사용자 메시지와 같은 입력(공백 제거 90% 이상)        → "앞서 말씀하신 내용과 같네요. [직전 질문]"
  repeat_any    세션 안 더 앞의 답변·사건과 같은 입력(사건 중복, P0-7)     → "앞서 들려주신 이야기와 같은 사례로 보여요. …"
  returned_q    코치 자신의 직전 질문을 그대로 붙여넣음                    → "질문이 그대로 돌아왔네요. 편하게 답해 주시면 됩니다. [앵커]"
  pause_phrase  일시정지 버튼 문구가 일반 턴에 들어옴                      → "네, 이어가겠습니다. [직전 질문]"
  confirm_reask 안내(DIAGNOSIS_INTRO) 뒤 '네' 외 비실질 입력(sp·오타)       → 안내 확인 재요청(정의 질문으로 넘어가지 않음)
  def_reask     정의 질문 답이 10자 미만·물음표만                          → 정의 질문 1회 재요청
  ack_reask     질문 뒤 비실질 입력(네/넵/네?/??/sp)                        → "그럼 여쭤볼게요. [앵커]"
(2026-11-12 P11-A)
  clarify         되묻기('뭔소리야'·'무슨 말이야'·'?')                       → 짧은 사과 + 직전 질문을 쉬운 말로 1회(사례 턴은 LLM 이 다시 쓴다)
  decline_confirm 안내(DIAGNOSIS_INTRO) 뒤 거절('놉'·'ㄴㄴ'·'아니')            → 재촉 없이 기다린다는 고정 문장("'네'라고 답해 주십시오" 아님)
  동의·거절 낱말은 services/short_input 사전 하나로 읽는다('ㅇㅋ'·'넵'·'콜'·'고' = 동의).
(2026-12-04 P24-1 — 12/4 운영 Lucas 세션)
  unreadable      한글이 없는 짧은 입력('c'·'sp'·'1') — 수긍이 아니라 읽을 수 없는 입력이다 → 입력이 제대로 들어오지 않았다는 안내 + 직전 질문을 열린 꼴로 다시
                  (종전에는 수긍으로 읽어 '두 가지를 물었으면 앞의 것 하나만'으로 다시 물었고, 고르는 질문의 앞 선택지가 사실처럼 깔렸다)
  asked_back      리더 입력이 답이 아니라 리더를 높여 묻는 질문 문장(코치가 할 법한 말) → 답으로 세지 않고 같은 질문을 다시 낸다
  같은 답(repeat_prev·repeat_any)은 같은 영역 안의 답과만 견준다 — 호출자가 같은 영역의 답·사건만 넘긴다.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from diag_project.services.output_guard import is_question, split_sentences
from diag_project.services.short_input import is_clarify_request, is_consent_word, is_contentless_answer, is_decline_word

_HANGUL_RE = re.compile(r"[가-힣]")
_VAGUE_RE = re.compile(r"(모르겠|글쎄|기억(이|은)?\s*(잘\s*)?(안\s*나|않|나지\s*않)|그\s*정도였|딱히|특별히\s*(그런|기억))")   # (2026-11-06 P7) 모호 답 — 중복 입력 검사에서 제외
_ACK_RE = re.compile(
    r"^((네|넵|넹|예|응|음|어|그래요?|좋아요|좋습니다|알겠(어요|습니다)|괜찮아요|오케이|ok|okay|yes|y)[\s.,!?~^]*)+$",
    re.IGNORECASE)
_PAUSE_CONTINUE_RE = re.compile(r"괜찮아요[,.]?\s*계속\s*진행할게요|계속\s*진행할게요\.?$|계속\s*진행하기$")
_CONSENT_OPENER_RE = re.compile(r"^(네|예|넵|넹|응|좋아요|좋습니다|좋아|알겠|그래요|괜찮아요|오케이|ok|okay|yes|시작)", re.IGNORECASE)
_QMARK_ONLY_RE = re.compile(r"^[\s?？.!…~]+$")

REPEAT_RATIO = 0.90          # 공백 제거 후 유사도(difflib) 기준
REPEAT_MIN_CHARS = 10        # 이보다 짧은 입력은 반복으로 보지 않는다('네' 두 번은 ack 로 처리)
DEFINITION_MIN_CHARS = 10    # 정의 답 최소 길이(공백 제외)
EVENT_DUP_RATIO = 0.60       # 사건 텍스트 자카드(어절) 중복 기준


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", "", (s or "")).strip()


def similarity(a: str | None, b: str | None) -> float:
    """공백 제거 후 문자열 유사도(0~1)."""
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return 0.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


_PUNCT_RE = re.compile(r"[.,!?…~'\"()\[\]:;]")


def jaccard_words(a: str | None, b: str | None) -> float:
    sa = set(_PUNCT_RE.sub("", a or "").split())
    sb = set(_PUNCT_RE.sub("", b or "").split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def last_question_of(coach_text: str | None) -> str:
    """코치 발화의 마지막 질문(없으면 빈 문자열). 목록 줄은 제외한다.
    (2026-10-29) "…있으셨습니까? 있었다면 언제쯤이었는지부터 알려주시면 됩니다." 처럼 마지막 문장이 조건절로 시작하면
    바로 앞 질문과 한 쌍이므로 둘을 함께 돌려준다(재생 s281 Jessica: '있었다면 …' 만 되묻는 사고)."""
    from diag_project.services.output_guard import starts_without_main_clause
    for line in reversed((coach_text or "").split("\n")):
        if line.strip().startswith("·"):
            continue
        sents = split_sentences(line)
        for i in range(len(sents) - 1, -1, -1):
            if is_question(sents[i]):
                q = sents[i].strip()
                if i > 0 and starts_without_main_clause(q) and is_question(sents[i - 1]):
                    return f"{sents[i - 1].strip()} {q}"
                return q
    return ""


def is_ack_only(text: str | None) -> bool:
    """'네/넵/네?/??/sp' 처럼 답이 아닌 입력. 한글이 없거나(라틴 오타·기호), 동의 추임새만, 또는 3자 이하."""
    t = (text or "").strip()
    if not t:
        return True
    if _ACK_RE.match(t) or is_contentless_answer(t):   # (P11) 'ㅇㅋ'·'맞아요'·'그냥 그럼' — 받을 내용이 없는 답
        return True
    if not _HANGUL_RE.search(t):
        return len(_norm(t)) <= 6          # 'sp', '??', 'ok?' 류. 긴 영문 답은 제외
    return len(_norm(t)) <= 3


UNREADABLE_MAX_CHARS = 6


def is_unreadable(text: str | None) -> bool:
    """(P24-1) 한글이 없는 짧은 입력인가 — 'c'·'sp'·'asd'·'1'. 글자가 제대로 들어오지 않은 입력이라 수긍으로도 답으로도 읽을 수 없다.
    동의·거절 낱말('ok'·'ㅇㅋ'·'no'·'ㄴㄴ')과 물음표뿐인 되묻기('?')는 여기 들지 않는다(각자의 길이 있다). 자모만 친 입력('ㅁㄴㅇ')은 든다."""
    t = (text or "").strip()
    if not t or _HANGUL_RE.search(t) or _QMARK_ONLY_RE.match(t):
        return False
    if is_consent_word(t) or is_decline_word(t) or _ACK_RE.match(t) or is_clarify_request(t):
        return False
    return len(_norm(t)) <= UNREADABLE_MAX_CHARS


# (P24-1) 리더를 높여 묻는 질문 문장 — 지난 일을 높여 묻는 끝('…하셨습니까?'·'…있으셨나요?')과 들은 것을 높여 받는 끝('…두셨군요.'·'…하셨네요.').
#   코치에게 되묻는 말('무슨 말씀이십니까?'·'어떤 뜻입니까?')은 지금 일을 묻고 질문·말·뜻을 가리킨다 — 들지 않는다.
_HON_PAST_Q_RE = re.compile(r"[가-힣]*(으셨|셨)(습니까|나요|어요|을까요|는지요|는가요|던가요)[?？]+\s*$|[가-힣]*주시겠(습니까|어요)[?？]+\s*$")
_HON_PAST_NOTE_RE = re.compile(r"[가-힣]*(으셨|셨|시는|으시는)(군요|네요)[.!…~]*\s*$")
_ABOUT_QUESTION_RE = re.compile(r"질문|무슨\s*말|무슨\s*뜻|어떤\s*뜻|의미|말씀이신|말씀하시는|물으시는|여쭤보시는|다시\s*(말씀|설명)")
_QUOTED_SPAN_RE = re.compile(r"[\"“‘'][^\"”’']*[\"”’']")
ASKED_BACK_MIN_CHARS = 8


def is_question_to_leader(text: str | None) -> bool:
    """(P24-1) 입력 전체가 리더를 높여 묻는 질문 문장인가 — 모든 문장이 지난 일을 높여 묻거나 높여 받는 끝이고, 그 가운데 묻는 문장이 하나 이상.
    따옴표 안의 말은 뺀다(팀원에게 '…하셨습니까?'라고 물었다는 답은 답이다). 서술 문장이 하나라도 있으면 답으로 본다."""
    t = _QUOTED_SPAN_RE.sub(" ", (text or "").strip())
    if len(_norm(t)) < ASKED_BACK_MIN_CHARS or _ABOUT_QUESTION_RE.search(t):
        return False
    sents = [x.strip() for x in split_sentences(t) if x.strip()]
    if not sents:
        return False
    n_q = 0
    for x in sents:
        if _HON_PAST_Q_RE.search(x):
            n_q += 1
        elif not _HON_PAST_NOTE_RE.search(x):
            return False
    return n_q >= 1


def is_consent(text: str | None) -> bool:
    t = (text or "").strip()
    return bool(t) and (bool(_CONSENT_OPENER_RE.match(t)) or is_consent_word(t))   # (P11-A2) 'ㅇㅋ'·'콜'·'고' 도 동의


# (2026-11-11 P10-1) 스몰톡 답에 받을 내용이 없는가 — 10자 이하이거나 '그냥 그래요'·'별로요' 류. 이런 답은 LLM 없이 고정 받기 + 예비 되물음으로 간다.
SMALLTALK_SHORT_CHARS = 10
_SMALLTALK_FLAT_RE = re.compile(r"(그냥\s*(그래|그렇|그랬|있|지내|보내)|그저\s*그래|별로(요|예요|였|네요)?|그럭저럭|쏘쏘|보통(이에요|이죠|입니다|이었|이요)|평소(랑|와|처럼)\s*(비슷|같)|"
                                r"딱히|모르겠|특별한\s*(건|것|일)\s*없|별일\s*없|뭐\s*그냥|그렇죠\s*뭐|늘\s*똑같|똑같(아요|죠|습니다))")


_JOSA_END_RE = re.compile(r"(은|는|이|가|을|를|에|에서|에게|으로|로|와|과|도|의|고|며|만|까지|부터|이고|이며)$")
_PRED_END_RE = re.compile(r"(다|요|죠|음|임|함|어|야|지|네|까|니다|세요)$")
NOUN_LIST_MAX_CHARS = 30


def is_bare_noun_list(text: str | None) -> bool:
    """(2026-11-13 P12-7) 조사·서술어 없이 낱말만 늘어놓은 짧은 답인가('교육팀 팀장 4명 팀원 교육기획'). 풀어 옮기다 뜻이 바뀐다
    ('팀장 네 분을 이끌면서') — 고정 받기로 받는다. 낱말 2~8개, 30자 이하, 어느 낱말도 조사·서술어로 끝나지 않을 때만."""
    toks = [x for x in re.split(r"[\s,./·]+", (text or "").strip()) if x]
    if not (2 <= len(toks) <= 8) or len("".join(toks)) > NOUN_LIST_MAX_CHARS:
        return False
    return not any(_JOSA_END_RE.search(x) or _PRED_END_RE.search(x) for x in toks)


def is_contentless_smalltalk(text: str | None) -> bool:
    t = (text or "").strip()
    core = re.sub(r"[\s.,!?~…ㅎㅋ^]+", "", t)
    if len(core) <= SMALLTALK_SHORT_CHARS or is_bare_noun_list(t):
        return True
    return len(core) <= 24 and bool(_SMALLTALK_FLAT_RE.search(t))


def is_pause_continue_phrase(text: str | None) -> bool:
    return bool(_PAUSE_CONTINUE_RE.search((text or "").strip()))


# (2026-12-04 P24-1 라) 휴식 안내의 버튼 입력 — 프론트가 버튼을 누르면 정해진 문구("괜찮아요, 계속 진행할게요.")를 리더의 말로 보낸다.
#   말이 아니라 선택이다 — 전문과 화면에서 리더의 선택으로 보이게 표식을 단다(12/4 운영 전문에서는 이 줄이 코치 말처럼 읽혔다).
CHOICE_CONTINUE_LABEL = "계속 진행하기"
CHOICE_RESUME_LABEL = "이어서 하기"


def choice_label(text: str | None, prev_model_probe: str | None, prev_model_instruction: str | None) -> str | None:
    """이 리더 메시지가 휴식 안내 뒤의 '계속' 버튼 입력이면 그 버튼의 이름(아니면 None).
    바로 앞 코치 턴이 휴식 제안(probe SUGGEST_PAUSE)이거나 그만하겠다는 말 뒤의 안내(USER_REQUESTS_PAUSE)일 때만 본다."""
    if not is_pause_continue_phrase(text):
        return None
    if prev_model_probe == "SUGGEST_PAUSE":
        return CHOICE_CONTINUE_LABEL
    if prev_model_instruction == "USER_REQUESTS_PAUSE":
        return CHOICE_RESUME_LABEL
    return None


def annotate_choices(messages: list) -> list[str | None]:
    """메시지 목록(시간 순, role·content·probe_type_used·instruction_used 를 가진 것)마다 버튼 선택의 이름 또는 None."""
    out: list[str | None] = []
    prev_model = None
    for m in messages:
        role = getattr(m, "role", None)
        role = getattr(role, "value", role)
        if role == "model":
            prev_model = m
            out.append(None)
            continue
        out.append(choice_label(getattr(m, "content", None), getattr(prev_model, "probe_type_used", None),
                                getattr(prev_model, "instruction_used", None)) if prev_model is not None else None)
    return out


def definition_too_short(text: str | None) -> bool:
    t = (text or "").strip()
    if not t or _QMARK_ONLY_RE.match(t):
        return True
    if not _HANGUL_RE.search(t):
        return True
    return len(_norm(t)) < DEFINITION_MIN_CHARS


def repeats_previous(cur: str | None, prev: str | None) -> bool:
    """직전 사용자 메시지와 같은 입력(공백 제거 90% 이상, 10자 이상)."""
    if len(_norm(cur)) < REPEAT_MIN_CHARS:
        return False
    return similarity(cur, prev) >= REPEAT_RATIO


def repeats_any(cur: str | None, earlier: list[str]) -> str | None:
    """세션의 더 앞 답변 중 같은 것이 있으면 그 답변을 돌려준다(없으면 None). 직전 1건은 호출자가 따로 본다."""
    if len(_norm(cur)) < REPEAT_MIN_CHARS * 2:
        return None
    for e in earlier:
        if len(_norm(e)) >= REPEAT_MIN_CHARS * 2 and similarity(cur, e) >= REPEAT_RATIO:
            return e
    return None


def duplicates_event(cur: str | None, event_texts: list[str]) -> str | None:
    """새 사건 서술이 기존 사건(상황+행동 텍스트)과 어절 자카드 0.6 이상이면 그 사건 텍스트."""
    if len(_norm(cur)) < 30:
        return None
    for e in event_texts:
        if e and jaccard_words(cur, e) >= EVENT_DUP_RATIO:
            return e
    return None


def returned_question(cur: str | None, prev_coach_text: str | None) -> bool:
    """사용자 입력이 직전 코치 질문 문장(들) 중 하나와 같다."""
    nc = _norm(cur)
    if len(nc) < 8:
        return False
    for s in split_sentences(prev_coach_text or ""):
        if is_question(s) and similarity(cur, s) >= REPEAT_RATIO:
            return True
    # 코치 발화 전체를 붙여넣은 경우
    return similarity(cur, prev_coach_text) >= REPEAT_RATIO if len(nc) >= 20 else False


# 질문 뒤의 비실질 입력을 다시 묻지 않는 턴 — 동의가 정상인 턴, 가벼운 대화, 선택 대기
_NO_REASK_INSTR = ("DIAGNOSIS_INTRO", "DIAGNOSIS_CONFIRM", "COMPETENCY_ASK", "CHAPTER_READY_TO_END", "AWAIT_NEXT_CHAPTER_CHOICE", "RAPPORT_BUILDING",
                   "USER_REQUESTS_PAUSE", "SUGGEST_PAUSE", "CHAPTER_ONE_MORE_ASK", "NAME_RECONFIRM")


@dataclass
class Anomaly:
    kind: str               # repeat_prev | repeat_any | returned_q | pause_phrase | confirm_reask | def_reask | ack_reask | clarify | decline_confirm | unreadable | asked_back
    question: str = ""      # 다시 낼 질문(있으면)
    detail: str = ""        # 로그용


def detect(
    *,
    user_text: str | None,
    prev_user_text: str | None,
    earlier_user_texts: list[str],      # (P24-1) 같은 영역의 더 앞 답만 — 호출자가 걸러 넘긴다
    prev_coach_text: str | None,
    prev_instruction: str | None,
    event_texts: list[str],
    pause_pending: bool,
    awaiting_choice: bool,
    definition_reasked: bool,
) -> Anomaly | None:
    """이번 턴이 '시스템 고정 응답' 턴인지 판정. None 이면 정상 흐름.

    prev_instruction: 직전 코치 메시지의 instruction_used.
    pause_pending: 일시정지 제안이 걸려 있어 '계속 진행할게요' 가 정상 입력인 턴.
    awaiting_choice: 챕터 전환 팝업·종료 안내 등 '네' 가 정상 입력인 턴(이 턴은 ack 재질문을 하지 않는다).
    """
    t = (user_text or "").strip()
    q = last_question_of(prev_coach_text)
    prev_instr = prev_instruction or ""

    # 1) 일시정지 문구가 일반 턴에 들어옴 → 직전 질문 재발화
    if is_pause_continue_phrase(t) and not pause_pending and q:
        return Anomaly("pause_phrase", q, "일시정지 문구(계속 진행)가 일반 턴에 입력")

    # (2026-11-12 P11-A3) 되묻기('뭔소리야'·'무슨 말이야'·'?') — 무시하지 않고 직전 질문을 쉬운 말로 다시 묻는다. 선택 대기·일시정지 대기 턴은 제외
    #   정의 질문 뒤의 되묻기는 아래 5)의 정의 재요청('짧게라도 괜찮다 … 한 문장만')이 받는다 — 1회만, 그 뒤로는 되풀이하지 않는다
    if is_clarify_request(t) and q and not awaiting_choice and not pause_pending and prev_instr not in ("COMPETENCY_ASK", "DEFINITION_REASK"):
        return Anomaly("clarify", q, "직전 질문을 되묻는 입력")

    # (2026-11-06 P7-1) '없어요·글쎄요·딱히' 류 짧은 답은 되풀이돼도 중복 입력이 아니다 — 사례 단계가 incident=no 로 받아 다음 하위역량으로 간다
    from diag_project.services.bei_engine import is_no_case_text as _is_no_case
    _no_case_like = _is_no_case(t) or bool(_VAGUE_RE.search(t))   # (2026-11-06 P7 p7c) '글쎄요, 그건 잘 모르겠어요' 가 같은 문장으로 반복돼도 '같은 사례' 안내는 틀린 말
    # 2) 직전 사용자 메시지와 동일
    if repeats_previous(t, prev_user_text) and q and not _no_case_like:
        return Anomaly("repeat_prev", q, "직전 사용자 메시지와 90% 이상 동일")

    # 3) 코치 질문 되돌아옴
    if returned_question(t, prev_coach_text) and q:
        return Anomaly("returned_q", q, "직전 코치 질문을 그대로 붙여넣음")

    # (2026-12-04 P24-1) 리더 입력이 리더를 높여 묻는 질문 문장 — 답으로 세지 않고 같은 질문을 다시 낸다. 사례를 묻는 턴에서만 본다
    #   (가벼운 대화에서 코치에게 되묻는 말, 안내·정의·선택 대기 턴은 각자의 길이 있다).
    if q and is_question_to_leader(t) and not awaiting_choice and not pause_pending and prev_instr not in _NO_REASK_INSTR:
        return Anomaly("asked_back", q, "리더를 높여 묻는 질문 문장이 입력으로 들어옴")

    # 4) 안내 뒤 비실질 입력(sp·오타) — 동의도 거절도 질문도 아니어서 판정할 수 없을 때만 안내 확인 재요청
    #    (P11-A2) 거절('놉'·'ㄴㄴ'·'아니')은 판정된 답이다 — "'네'라고 답해 주십시오" 로 재촉하지 않고 기다린다는 문장으로
    if prev_instr in ("DIAGNOSIS_INTRO", "CONFIRM_REASK") and is_decline_word(t):
        return Anomaly("decline_confirm", "", "안내 뒤 거절")
    if prev_instr == "DIAGNOSIS_INTRO" and not is_consent(t) and is_ack_only(t) and not _ACK_RE.match(t):
        return Anomaly("confirm_reask", "", "안내 뒤 '네' 외 비실질 입력")

    # 5) 정의 답이 너무 짧음 — 1회만 재요청
    if prev_instr == "COMPETENCY_ASK" and (definition_too_short(t) or is_clarify_request(t)) and not definition_reasked:
        return Anomaly("def_reask", q, "정의 답 10자 미만·물음표만")

    # 6) 질문 뒤 비실질 입력(네/넵/네?/??/sp) → 앵커 재발화. 동의가 정상인 턴은 제외
    #    (P11-A2) 거절 낱말('놉'·'ㄴㄴ')은 비실질 입력이 아니라 '없다'는 답 — 사례 단계가 사례 없음으로 받는다
    #    (2026-12-04 P24-1) 한글이 없는 짧은 입력('c'·'sp')은 수긍이 아니라 읽을 수 없는 입력 — 따로 돌려준다(안내 + 열린 꼴로 다시 묻기)
    if q and is_ack_only(t) and not is_decline_word(t) and not awaiting_choice and not pause_pending \
            and prev_instr not in _NO_REASK_INSTR:
        if is_unreadable(t):
            return Anomaly("unreadable", q, "한글이 없는 짧은 입력")
        return Anomaly("ack_reask", q, "질문 뒤 비실질 입력")

    # 7) 세션 안 더 앞 답변과 동일(같은 답 두 번 복사) / 기존 사건과 중복
    if q and prev_instr not in ("COMPETENCY_ASK", "DIAGNOSIS_INTRO", "DIAGNOSIS_CONFIRM", "RAPPORT_BUILDING") and not _no_case_like:
        dup = repeats_any(t, earlier_user_texts)
        if dup is not None:
            return Anomaly("repeat_any", q, "세션 앞 답변과 90% 이상 동일")
        dup_e = duplicates_event(t, event_texts)
        if dup_e is not None:
            return Anomaly("repeat_any", q, "기존 사건과 어절 자카드 0.6 이상")
    return None
