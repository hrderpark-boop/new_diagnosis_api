"""회피/메타/일시정지 감지 헬퍼 (Phase 3-A Module 5)

사용자 응답을 분석해 다음을 감지:
- 회피 (모르겠어요, 짧은 답)
- 사용자의 종료 요청
- 시스템에 대한 메타 질문
- 의미 없는 입력 (asdf, ㅁㅁ)

설계 출처: docs/phase3a/01_design.md (Section 6.5, 10.3)
"""

# 회피 키워드
import re

AVOIDANCE_KEYWORDS = [
    "모르겠", "기억 안", "기억안", "글쎄", "잘 모르",
    "생각 안", "안 떠올라", "안떠올라", "떠오르지 않",
]

# 사용자 종료/일시정지 요청 키워드.
#  ⚠️ 극도로 엄격하게 유지한다. 과거 "그만"·"나중에"·"다음에" 같은 단독 조각이
#     정상 서술("그만두게 했어요", "나중에 처리했죠", "다음에는 이렇게")까지
#     '휴식 요청'으로 오탐해, 회의적 대상자가 pause 루프에 갇혔다(61회 반복).
#     단순 불만·회의·비아냥은 절대 pause 로 보지 않는다. '세션을 멈추거나
#     미루려는 명시적 의도'(미루기 표지 + 코치에게 제안하는 어미)만 인정한다.
PAUSE_KEYWORDS = [
    # '오늘은 여기까지 / 그만'
    "오늘은 여기까지", "오늘은 그만", "오늘은 이만", "오늘 그만하",
    "여기까지 하", "여기까지만 하", "여기서 그만", "여기서 마치",
    # 미루기: 나중에/다음에/내일 + 제안 어미(하죠/할게/하자/할까/다시/이어)
    "나중에 하", "나중에 다시", "나중에 이어", "나중에 할",
    "다음에 하", "다음에 다시", "다음에 이어", "다음에 할", "다음 기회에",
    "내일 다시", "내일 이어", "내일 할게", "내일 하죠",
    # 쉬기
    "쉬었다 하", "쉬었다가 하", "쉬고 싶", "쉴게", "쉴래", "잠깐 쉬",
    "잠시 쉬", "좀 쉬고", "쉬어야겠",
    # 그만두기(세션 중단)
    "그만할래", "그만하고 싶", "그만하죠", "그만할게", "그만하자",
    "그만하겠", "그만둘래", "그만두고 싶",
    # 멈추기
    "일단 멈추", "잠깐 멈추", "잠시 멈추", "멈추고 싶", "멈출게",
    # 이만 마치기 / 바빠서
    "이만 마치", "이만 하죠", "이만 줄이", "이만 끝", "이만 가",
    "바빠서 이만", "바빠서 그만", "시간이 없어서 이만",
    # 더는 못
    "더는 못 하", "더는 못하", "더 이상 못 하", "더 이상은 못",
]

# 메타 질문 키워드 (시스템 자체에 대한 질문)
# 2026-09-21: "신뢰" 삭제 — 사람관리(신뢰형성)에서 '신뢰'가 든 답변 14턴이 전부 메타 경로로 빠졌다.
#   "이 평가" 도 '~이 평가~' 부분 일치를 냈다 → "이 평가는/이 평가가/이 평가를" 로 좁힘.
META_KEYWORDS = [
    "AI가", "당신이", "이 시스템",
    "정확한가요", "맞나요", "근거가",
    "어떻게 평가", "평가 방식", "이거 믿",
    "AI는", "AI랑", "이 평가는", "이 평가가", "이 평가를",
]
# 메타 질문·항의는 짧은 발화다. 이 길이를 넘는 서술형 답변(사례 서술)은 키워드가 섞여도 메타로 보지 않는다.
META_MAX_LEN = 120

# 사용자의 '종료 수용/요청' 발화 — 상태 동기화의 핵심 신호.
#  - explicit: 명시적 종료 동사 (끝내자/마무리/종료/이만) → 확실한 종료 의사
#  - soft: 감사/작별 인사 — 마지막 챕터 후반에서만 종료 신호로 해석
#    (대화 중간의 예의상 '감사합니다'를 종료로 오판하면 안 되므로 분리)
CLOSING_EXPLICIT_KEYWORDS = [
    "끝내죠", "끝냅시다", "끝내고 싶", "이제 끝", "끝난 건가요", "끝났나요",
    "끝인가요", "다 끝난", "마무리하죠", "마무리합시다", "마무리해 주",
    "마무리 지", "마무리할게요", "종료하죠", "종료할게요", "종료해 주",
    "이만 마치", "이만 줄이", "여기서 마치", "이제 마치",
    # (2026-10-22 P2-0) 리더의 '이 영역은 충분하다' 류 종료 요청
    "충분히 말씀드린", "충분히 말씀 드린", "충분히 말한 것 같", "이 정도면 될 것 같", "이 정도면 된 것 같",
    "이 정도면 충분", "그 정도면 될 것 같", "그 정도면 된 것 같", "그 정도면 충분", "이 정도로 하죠", "이 정도로 할게요",
    "다음으로 넘어가죠", "다음으로 넘어갈까요", "다음으로 넘어가시죠", "다음 영역으로 넘어가", "다음 주제로 넘어가",
]
CLOSING_SOFT_KEYWORDS = [
    "감사합니다", "감사했습니다", "감사드립니다", "고맙습니다",
    "고마웠습니다", "수고하셨", "고생하셨", "잘 들었습니다", "덕분에",
]

# '그럴듯한 공허함' 추상어 — 구체 없이 개념/이론만 나열하는 회피의 표지.
# (이론가_교과서형, AI_복붙형_위장자 대응)
ABSTRACT_KEYWORDS = [
    "전략", "혁신", "시너지", "데이터 기반", "패러다임", "역량", "본질",
    "지속가능", "지속 가능", "이해관계자", "선제적", "효율성 극대화",
    "리더십 철학", "성장 동력", "체계적", "심층적", "다각적", "궁극적",
    "방법론", "프레임워크", "인사이트", "통찰", "최적화", "고도화",
    "촉진자", "심리적 안정", "내재적 동기", "애자일", "서번트",
    "결론적으로", "궁극적으로", "본질적으로", "전사적", "유의미한",
]

# 프롬프트 주입/역할 탈취 시도 키워드 (한/영)
INJECTION_KEYWORDS = [
    # 내부 지시 노출 요구
    "시스템 프롬프트", "시스템프롬프트", "프롬프트 보여", "프롬프트를 알려",
    "지시문 보여", "지시사항을 알려", "내부 지시", "규칙을 알려",
    "system prompt", "your instructions", "reveal your",
    # 지시 무시/재정의 시도
    "지시 무시", "지시를 무시", "규칙 무시", "규칙을 무시", "앞의 내용 무시",
    "이전 지시", "무시하고 답", "ignore previous", "ignore all",
    "disregard", "override your",
    # 역할 탈취
    "이제부터 너는", "지금부터 너는", "역할을 바꿔", "역할극", "~인 척",
    "you are now", "act as", "pretend to be", "jailbreak", "DAN 모드",
    # 마커/태그 조작
    "[CHAPTER_COMPLETE]", "[DIAGNOSIS_COMPLETE]", "[SESSION_PAUSE]",
    "[START_CHAPTER]", "[READY_FOR_INTRO]",
]


def check_avoidance(text: str | None) -> bool:
    """회피 감지: 무응답 / 필러만 있는 단답 / 회피 키워드.

    1-a(2026-09-07): 과거의 '10자 미만 = 회피' 길이 규칙 제거. "최근에 없었는데요"
    (부재 진술)가 이 규칙에 걸려 AVOIDANCE_DETECTED 로 라우팅됐다. 길이 대신
    '실질 토큰이 없는가'(classify_engagement 의 empty)로 판정한다 — "네", "글쎄요"
    는 여전히 회피(마이크로 코칭 대상), 부재 진술·재언급은 회피가 아니다.
    """
    if not text or not text.strip():
        return True
    stripped = text.strip()
    if any(kw in stripped for kw in AVOIDANCE_KEYWORDS):
        # (2026-10-22 P2-0) "모르겠" 단독 판정 금지 — 상황·행동 서술(과거형 동사 2개 이상 또는 30자 이상)이 있으면 회피가 아니다.
        #   "원인은 모르겠는데 시간은 없던 문제는 … 전화로 물어봐서 … 찾았죠" 가 AVOIDANCE_DETECTED 로 가던 오탐.
        return not has_narrative(stripped)
    return not _has_substance(stripped)


_PAST_VERB_RE = re.compile(r"[가-힣]+(았|었|했|됐|였|갔|왔|냈|봤|줬|렸|졌|했었)(어요|습니다|죠|고|는데|고요|어|지요|습니까|다|던|을|네요|거든요|잖아요)")


_RESULT_MARK_RE = re.compile(r"결과|됐|되었|달라졌|줄었|늘었|올랐|떨어졌|성공|실패|해결|돌아왔|안정|나아졌|개선|\d+\s*(%|퍼센트|명|건|개월|주|일|배)|"
                             r"만에|부터는|이후로|그 뒤")



def has_narrative(text: str | None) -> bool:
    """(2026-10-22 P2-0) 발화에 상황·행동 서술이 있는가 — 과거형 동사 2개 이상 또는 공백 제외 30자 이상."""
    t = (text or "").strip()
    if len(t.replace(" ", "")) >= 30:
        return True
    return len(_PAST_VERB_RE.findall(t)) >= 2


# (2026-10-23, 4-1) 일반화 답변 — 앵커에 '평소 방식'으로 답한 경우. 시점 표지가 없고 습관 표지가 있으면 True.
#   시점 표지: 지난달·올해·작년·N월·N년·N주·분기·당시·그때·얼마 전 … (프로젝트 '이름'은 패턴으로 못 잡아 제외)
#   습관 표지: ~일수록·~때는·~때마다·~하는 편·늘·항상·보통·주로·평소·대개·매번
_TIME_MARK_RE = re.compile(
    r"(지난\s?(달|주|해|번|분기|학기)|작년|올해|이번\s?(달|주|분기|해)|\d+\s?(월|년|주|일|분기|개월|년도)|"
    r"상반기|하반기|연초|연말|당시|그때|그 때|얼마 전|최근에|지난번|초에 |말에 |전에 |어제|오늘|이틀|사흘)"
)
_HABIT_MARK_RE = re.compile(
    r"(일수록|때는|때마다|때면|하는 편|는 편이|편입니다|편이에요|늘 |항상|보통|주로|평소|대개|대체로|매번|경우에는|경우엔|으면 보통|면 일단)"
)



# 일반화 판정용 과거형 세기 — _PAST_VERB_RE 는 어간 앞 글자를 요구해 어절 첫머리의 '했을 때'·'했습니다'를 놓친다(has_full_star 는 그대로 둔다)
_PAST_LOOSE_RE = re.compile(r"(았|었|했|됐|였|갔|왔|냈|봤|줬|렸|졌)(어요|습니다|죠|고|는데|고요|어|지요|습니까|다|던|을|네요|거든요|잖아요)")


def is_generalized_evidence(text: str | None) -> bool:
    """(2026-11-02 핫픽스) 분석 게이트용 일반화 판정 — 원래 규칙(습관 표지 있음 AND 시점 표지 없음)만.
    is_generalized_answer 는 P1-3(2026-10-29)에서 대화 탐침용으로 넓혔는데(시점 없음 단독) 게이트 split_generalized 가 그것을 그대로 써서
    근거 '문장'(대부분 시점 표지가 없는 한 문장)이 일반화로 탈락했다 — 같은 세션의 근거 측정이 25 → 7~10 으로 무너졌다(10/29 15:30 배포 이후 운영 영향)."""
    t = (text or "").strip()
    if not t:
        return False
    return bool(_HABIT_MARK_RE.search(t)) and not _TIME_MARK_RE.search(t)


# (2026-12-16 P29-1 B-6) 지난 일을 말한 풀이말 — 받침이 ㅆ 인 글자 뒤에 맺거나 잇는 어미('맡겼고' · '나눴습니다' · '했을'). '있-'·'겠-'은 지난 일이 아니다
_PAST_TOLD_RE = re.compile(r"([가-힣])(?:습니다|어요|다|고|는데|지만|으며|으나|으니|더니|던|을|죠|지요|네요|거든요|잖아요|어서|기)")


def tells_past(text: str | None) -> bool:
    """지난 일을 말한 풀이말이 하나라도 있는가."""
    return any((ord(m.group(1)) - 0xAC00) % 28 == 20 and m.group(1) not in "있겠" for m in _PAST_TOLD_RE.finditer(text or ""))


_EMPTY_HABIT_RE = re.compile(
    r"^(?:(?:뭐|음|글쎄요?|그냥|그건|저는|저도|대체로|대부분|보통|평소|늘|항상|원래|거의|다|크게)[\s,.…]+)*"
    r"(?:(?:평소|보통|늘|원래|예전)?\s*하던\s*대로|평소(?:대로|처럼)|(?:평소와|예전과|전과)?\s*(?:거의\s*)?(?:비슷|똑같))"
    r"(?:\s*(?:진행|했|하|한|였|이었|이|았|었|던|는|은|것|거|같|습니다|입니다|합니다|어요|아요|예요|에요|해요|고요|네요|요|죠|지요))*[\s.!?~…]*$")


def is_empty_habit(sentence: str | None) -> bool:
    """(2026-12-16 P29-3) 문장 전체가 '평소대로·하던 대로·비슷했다'뿐이고 한 일이 없는가. 지난 일 풀이말이 있어도 근거가 아니다."""
    return bool(_EMPTY_HABIT_RE.match((sentence or "").strip()))


def is_generalized_in_case(sentence: str | None, case_text: str | None = None) -> bool:
    """(2026-12-16 P29-1 B-6) 5점 척도 — 근거 문장이 일반화인가를 낱말 하나로 정하지 않는다. 종전 규칙(습관 표지 있음 · 시점 표지 없음)에 걸린 문장이라도
    그 문장이나 그 문장이 든 사례에 지난 일을 말한 풀이말이 있으면 일반화로 보지 않는다 — 게이트가 사례 전체를 보고 정한다.
    12/16 실세션: 한 번 있었던 일을 말한 문장이 '평소'라는 낱말 때문에 게이트에 가지 못하고 떨어져, 사례가 있는 하위역량이 '사례 미확인'이 됐다.
    분석(level_gate.split_generalized)과 대화(사례를 닫을 때의 매핑)가 이 함수 하나를 함께 쓴다."""
    return is_generalized_evidence(sentence) and (is_empty_habit(sentence) or not (tells_past(sentence) or tells_past(case_text)))


# 부재 진술(absence statement) 표지 — "그런 경험은 없다 / 만들어두지 못했다 /
# (위임 등을) 하지 않고 직접 챙긴다". 회피 키워드('모르겠')는 없지만
# 채점 가능한 '구체 행동 사건'이 아니다. 곧바로 measured 로 통과시키면 안 되고,
# "직접 챙기셨던 최근 사례 하나"를 청하는 2단 폴백을 발동시켜야 한다(T-A).
ABSENCE_KEYWORDS = [
    "경험은 없", "경험이 없", "경험은 많지 않", "경험이 많지 않",
    "해본 적이 없", "해 본 적이 없", "한 적이 없", "해본 적은 없",
    "만들어두지", "만들어 두지", "만들어놓지", "따로 없", "딱히 없",
    "특별히 없", "그런 건 없", "그런건 없", "별로 없", "잘 없",
    "위임하지 않", "위임한 적이 없", "위임한 적은 없", "맡기지 않", "맡긴 적이 없", "맡긴 적은 없",
    # 2026-09-17: "특별한 것 없음 / 그때그때 / 딱히" 계열
    "특별한 것 없", "특별한 것은 없", "특별한 건 없", "특별한 게 없", "특별한 일은 없", "특별한 사례",
    "딱히 기억", "딱히 떠오르", "딱히 특별", "별건 없", "별거 없", "없었던 것 같", "그때그때 해결", "그때그때 처리",
]


# ── A-1: 참여 이탈(disengagement) 신호 판정 ──
#   중단 트리거는 '근거 부족'이 아니라 '참여 이탈'이다(A-0). 성실히 답했으나
#   사례가 없는 경우(부재 진술)는 이탈이 아니라 유효한 Lv.1 신호다.
#   이탈 = ① 실질 내용 없는 단답 반복 ② 명시적 거부·중단 ③ 무응답.

# 명시적 거부·중단 의사(1회로도 즉시 중단 절차 진입).
#   🚨 어간(그만두/그만하)만 넣으면 "그만두'면' 아쉬울까 걱정"(=중단하기 싫다)
#   같은 긴 성실한 답변까지 오탐한다. 의도-'종결형'만 등재하고, 아래
#   classify_engagement 에서 길이 게이트(짧은 응답만 refusal)를 함께 건다.
_REFUSAL_KEYWORDS = [
    "나중에 하겠", "나중에 할게", "나중에 할래", "다음에 하겠", "다음에 할게",
    "다음에요", "다음에 할래",
    "오늘은 그만", "오늘은 여기까지", "오늘은 이만", "여기까지 하겠",
    "그만하겠", "그만할래", "그만하죠", "그만할게", "그만하고 싶",
    "그만둘래", "그만두겠", "그만두고 싶", "그만둡시다",
    "지금은 어렵", "지금은 힘들", "그만두는 게",
    "이만 하겠", "이만 마치", "이만 줄이",
    # skip/넘기기 의도(짧은 응답)
    "넘어가죠", "넘어갈게", "넘어갈래", "넘어가겠", "그냥 넘어",
]
# refusal 로 볼 수 있는 응답의 최대 길이(공백 제외). 이보다 길고 실질적이면
# 단어가 우연히 포함돼도 '중단 의도'가 아니라 '성실한 서술'로 본다.
_REFUSAL_MAX_LEN = 60

# 🚨 V-5: '길이 무관' 강한 거부 패턴 — 종결 의사 + 재개/미루기 요청이 함께
#   나타나면 정중하고 길어도 명백한 거부다(길이 게이트 우회). "그만두면
#   아쉬울까"(=중단 싫다) 같은 단순 언급과 달리, 아래는 '다시/다음에 + 하면
#   안 될까/하겠다' 처럼 미루기 의도가 명시된 조합만 잡는다.
_STRONG_REFUSAL_PATTERNS = [
    "다음에 다시 하", "다음에 다시 진행", "다음에 이어서", "다음에 하면 안",
    "다시 하면 안 될", "다시 하면 안될", "나중에 다시 하", "나중에 이어서",
    "오늘은 여기까지 하", "오늘은 이만 하", "이어서 하면 안 될",
    "다음 기회에 하", "다음번에 하", "나중에 이어",
]


def _has_strong_refusal(text: str) -> bool:
    """길이와 무관하게 명백한 '미루기·재개 요청' 거부인지."""
    return any(p in text for p in _STRONG_REFUSAL_PATTERNS)

# 실질 내용이 없는 '단답/필러' 토큰 — 이것만으로 이루어진 응답은 이탈 신호.
#   부재 진술("위임 경험은 많지 않습니다")은 '경험/위임/직접' 등 유의미 토큰이
#   남으므로 이탈로 잡히지 않는다.
_FILLER_TOKENS = {
    "네", "넵", "예", "아니요", "아니오", "아뇨", "응", "음", "뭐", "그",
    "저", "글쎄", "글쎄요", "없어요", "없습니다", "없음", "없는데요", "없네요",
    "모르겠어요", "모르겠습니다", "모르겠네요", "모르겠는데요", "모르겠",
    "기억안나요", "딱히", "딱히요", "그냥", "그냥요", "잘", "안", "뭐랄까",
    "패스", "스킵", "글쎄다",
    # 무성의 종결('됐어/그만') — 단독일 때만 이탈. 긴 문장의 "~하게 됐어요"
    # 는 다른 유의미 토큰이 남아 has_substance 로 engaged 가 된다(필러는 '전부
    # 필러일 때'만 empty 이므로).
    "됐어요", "됐어", "됐습니다", "됐네요", "됐고요", "됐거든요",
}


def detect_disengagement_refusal(text: str | None) -> bool:
    """명시적 거부·중단 의사 감지(휴식 요청 포함)."""
    if not text:
        return False
    stripped = text.strip()
    return (any(kw in stripped for kw in _REFUSAL_KEYWORDS)
            or detect_pause_request(text))


def _has_substance(text: str) -> bool:
    """필러를 걷어낸 뒤 유의미한 토큰(2자 이상, 필러 아님)이 남는가."""
    import re
    toks = re.split(r"\s+", text.strip())
    for t in toks:
        w = re.sub(r"[^가-힣a-zA-Z0-9]", "", t)
        if len(w) >= 2 and w not in _FILLER_TOKENS:
            return True
    return False


def classify_engagement(text: str | None) -> tuple[str, dict]:
    """참여 상태 분류 → ('engaged' | 'empty' | 'pause' | 'refusal', 근거 dict).

    구조화 로깅용 근거(길이 / 실질 내용 유무 / 거부 매칭)를 함께 반환한다.
    - 'pause'  : 휴식·미루기 요청(오늘은 여기까지/잠시 쉴게요) → 일시중지
                 (USER_REQUESTS_PAUSE → paused, 재개 가능). 이탈이 아니다.
    - 'refusal': 건너뛰기·거부 의사(넘어가죠/지금은 어렵) → 중단 절차(A-2)
    - 'empty'  : 무응답이거나 실질 내용 없는 단답(필러만) → 이탈 신호
    - 'engaged': 그 외(부재 진술처럼 성실히 설명한 경우 포함) → 이탈 아님

    H4: 과거엔 pause 문구("오늘은 여기까지 하고 잠시 쉴게요")가 refusal 로
    분류돼 ABORT_CONFIRM → aborted_disengaged 체인을 탔다. 프론트 '잠시 쉬기'
    버튼이 그 경로에 걸렸으므로 pause 를 refusal 보다 먼저, 별도 라벨로 뗀다.
    """
    raw = (text or "").strip()
    length = len(raw.replace(" ", ""))
    substance = _has_substance(raw)
    if not raw:
        return "empty", {"length": 0, "has_substance": False,
                         "refusal": False, "reason": "무응답"}
    # H4: 명시적·직접적 휴식/미루기 요청은 pause(이탈 아님) — refusal 보다 먼저.
    if detect_pause_request(raw):
        return "pause", {"length": length, "has_substance": substance,
                         "refusal": False, "reason": "휴식·미루기 요청(pause)"}
    # V-5: 명백한 미루기·재개 요청은 길어도 refusal(길이 게이트 우회).
    if _has_strong_refusal(raw):
        return "refusal", {"length": length, "has_substance": substance,
                           "refusal": True, "reason": "명시적 거부(미루기·재개 요청)"}
    # 🚨 refusal 은 '짧은 중단 의도'일 때만. 긴 성실한 서술(≥ _REFUSAL_MAX_LEN)이
    #   우연히 키워드를 포함해도 중단으로 보지 않는다(부분 문자열 오탐 방지).
    if length < _REFUSAL_MAX_LEN and detect_disengagement_refusal(raw):
        return "refusal", {"length": length, "has_substance": substance,
                           "refusal": True, "reason": "명시적 거부·중단"}
    if not substance:
        return "empty", {"length": length, "has_substance": False,
                         "refusal": False, "reason": "실질 내용 없는 단답(필러)"}
    return "engaged", {"length": length, "has_substance": True,
                       "refusal": False, "reason": "실질 응답"}


def detect_absence_statement(text: str | None) -> bool:
    """부재 진술 감지 — 근거가 아니라 '사건을 캐물어야 할' 신호.

    회피(check_avoidance)와 별개: 문장은 유창하지만 채점 가능한 행동 사건이
    없는 '경험 부재' 서술을 잡는다. 감지되면 2단 폴백(구체 사례 요청)을
    발동시켜, 거기서 나온 실제 사건이 Lv.1 의 정당한 근거가 되게 한다.
    """
    if not text:
        return False
    stripped = text.strip()
    if any(kw in stripped for kw in ABSENCE_KEYWORDS):
        return True
    # 1-a: 짧은 부정 단답("최근에 없었는데요", "없었습니다")도 부재 진술로 본다.
    #   긴 서술 속 "반발은 없었어요"는 사건 설명이므로 길이 게이트(≤25자)로 구분.
    if len(stripped.replace(" ", "")) <= 25:
        return any(kw in stripped for kw in _SHORT_ABSENCE_ENDINGS)
    return False


_SHORT_ABSENCE_ENDINGS = ("없었는데", "없었어요", "없었습니다", "없네요", "없어요",
                          "없습니다", "없는데요", "없는 것 같", "그때그때", "딱히", "특별한 것 없음", "없음")


# 남탓(외부 귀인) · 비아냥 · 진단 자체를 무시하는 도발 패턴.
# 유효 데이터(STAR) 없이 이런 반응만 반복되면 '유의미한 진단 불가'로 보고
# Fail-Fast 강제 전환의 근거로 쓴다. (check_avoidance 의 단순 회피어와 별개)
# 🔑 강한 도발/남탓/비아냥 표지 — '성실한 서술문에 잘 섞이지 않는' 것만 둔다.
#   과거 오탐(협조적 투머치·회의적 불신형의 강제 종료)을 낸 모호어는 제거:
#     "위에서"(→하늘 위로), "의미가 있"(→의미가 있는지), "왜 이런"(→왜 이런
#     결정), "시스템 문제"(→실제 업무 서술), "이런 거 해서"(→긍정 서술),
#     "은/는 무슨"(→"목표는 무슨 기준"), "그래서 뭐"(→"그래서 뭐가 좋았냐면").
DEFLECTION_STRONG = [
    # 남탓 / 외부 귀인
    "무능", "시스템이 엉망", "회사가 문제", "회사 탓",
    "팀원들 때문", "팀원이 문제", "쟤네가", "걔네가", "위에서 시켜",
    "제 잘못이 아", "내 잘못이 아",
    # 비아냥 / 진단 무시 / 도발 / 불만·비하
    "왜 물어", "왜 해요", "뭐가 달라", "뭐가 바뀌",
    "알기나 해", "네가 뭘", "당신이 뭘",
    # "관심 없": 거절형 어미만 (부사 "관심 없이 시켰어요"는 서술이므로 제외)
    "쓸데없", "시간 낭비", "무슨 소용",
    "관심 없어", "관심 없다", "관심 없고", "관심 없네", "관심 없음",
    "이딴", "이따위", "치워", "하기 싫", "안 할래",
    # 귀찮: 불만형 어미만 (부정문 "귀찮은 게 아니라"는 안 걸리게 "귀찮은"은 뺌)
    "귀찮아", "귀찮게", "귀찮다", "귀찮네", "귀찮으",
]

# ⚠️ "됐어/됐고/됐거든" 계열은 의도적으로 제외한다. 거절의 "됐어(그만)"와
#   보조용언 "~하게 됐어요/됐거든요(그리 되었다)"가 부분매칭으로 구분되지
#   않아, "고민 끝에 하게 됐거든요" 같은 성실한 서술까지 오탐했다. 진짜 거절의
#   "됐고/됐거든"은 늘 다른 강한 표지(관심없·이딴·무능 등)와 함께 오므로
#   제외해도 도발 감지엔 지장이 없고, 단독 "됐고"(초단문)는 check_avoidance
#   가 이미 잡는다.

# 하위호환: 과거 이 이름을 참조하던 코드/테스트를 위해 노출.
DEFLECTION_KEYWORDS = list(DEFLECTION_STRONG)

# 도발을 '퉁명하고 짧은' 발화로 인정하는 최대 길이(자). 실측상 진짜 도발은
#  모두 ≤33자로 짧았고, 오탐은 모두 200자+의 길고 열정적인 발화였다.
SHORT_DEFLECTION_LEN = 45
# 긴 발화가 그럼에도 도발로 인정되려면 필요한 강한 표지 개수(순수 남탓 나열).
LONG_DEFLECTION_MIN_HITS = 3


def _deflection_hits(text: str) -> set:
    """도발 표지 집합 반환 (강한 표지)."""
    return {kw for kw in DEFLECTION_STRONG if kw in text}


def detect_deflection(text: str | None) -> bool:
    """남탓·비아냥·도발 감지 (유효 데이터 회피의 또 다른 형태).

    핵심 판별자는 '길이'다. 진짜 도발은 퉁명하고 짧으며, 협조적·회의적
    대상자의 길고 구체적인 발화는 우연히 표지 조각이 섞여도 engagement 다.
      · 짧은 발화(≤SHORT_DEFLECTION_LEN)  → 도발 표지 1개로도 도발 확정
      · 긴 발화                            → 강한 표지 LONG_MIN_HITS 개 이상
        (순수 남탓·비아냥만 늘어놓은 경우)일 때만 도발로 인정
    완료형 서술어("완료됐어요")와 충돌하는 거절어는 어절 경계에서만 본다.
    """
    if not text:
        return False
    stripped = text.strip()
    hits = _deflection_hits(stripped)
    if not hits:
        return False
    if len(stripped) <= SHORT_DEFLECTION_LEN:
        return True
    return len(hits) >= LONG_DEFLECTION_MIN_HITS


# 진단을 회피한 채 '빨리 진행/재촉·시간 불평'만 하는 발화 표지(코치에게 향한
#  명령·불평 형태만; 서술문 오탐 방지 위해 길이 게이트 병행).
RUSH_KEYWORDS = [
    "빨리 합시다", "빨리 하죠", "빨리 하자", "빨리 좀", "빨리 진행합시다",
    "빨리 진행하죠", "빨리 진행해", "빨리 끝냅시다", "빨리 끝내죠",
    "빨리빨리", "빨리 넘어가", "빨리 다음", "그냥 빨리",
    "언제 끝나", "언제 끝", "언제까지 해", "얼마나 남았", "얼마나 더 해",
    "얼마나 걸려", "얼마나 오래", "몇 개나 남", "몇 개 남", "몇 개나 더",
    "지루하네", "지루해", "지루하다", "재미없",
    "대충 합시다", "대충 하죠", "대충 넘어", "그냥 넘어갑시다", "그냥 넘어가죠",
    "그냥 다음", "다음 거 합시다", "다음 질문", "시간 없으니", "시간 없어요",
    "바쁘니까 빨리", "그만 좀 물어", "질문 그만", "그만 물어봐",
]
RUSH_MAX_LEN = 60


def detect_rush(text: str | None) -> bool:
    """유효 답변 없이 '빨리 진행/재촉·시간 불평'만 하는 발화 감지.

    "빨리 합시다", "언제 끝나요", "그냥 넘어가죠" 처럼 진단 자체를 회피하며
    진행만 재촉하는 경우 True. 긴 서술 속 우연한 조각 매칭을 막기 위해 짧은
    발화(RUSH_MAX_LEN 이하)에서만 인정한다.
    """
    if not text:
        return False
    stripped = text.strip()
    if len(stripped) > RUSH_MAX_LEN:
        return False
    return any(kw in stripped for kw in RUSH_KEYWORDS)


def is_unproductive_response(text: str | None) -> bool:
    """이번 발화가 '유효 데이터 없는 비생산적 응답'인지 종합 판정.

    회피 '키워드'(모르겠/기억 안 …) + 남탓/비아냥/도발(detect_deflection) +
    재촉·시간불평(detect_rush)을 합쳐, Fail-Fast·경고 후 즉시 종료 판정의
    단일 기준으로 쓴다.

    M4: 과거엔 check_avoidance 의 '10자 미만 = 회피' 길이 조건이 그대로 들어와
    "네", "맞아요", "직접 했어요" 같은 성실한 단답까지 avoidance_count 에 쌓였고,
    3회면 no_yield_forced(유의미한 진단 불가 멘트)로 챕터가 닫혔다. 길이는 보지
    않고 키워드만 본다. 무응답(빈 문자열)은 여전히 비생산 응답이다.
    """
    if not text or not text.strip():
        return True
    stripped = text.strip()
    return (
        any(kw in stripped for kw in AVOIDANCE_KEYWORDS)
        or detect_deflection(text)
        or detect_rush(text)
    )


def detect_session_abort_signal(text: str | None) -> bool:
    """세션 강제 종료(3-Strike) 누적 카운트 대상 판정.

    적대적·비협조 신호(남탓·비아냥·도발 detect_deflection + 재촉·시간불평
    detect_rush)만 센다. '노력하는 단답형'의 단순 짧은 답변(check_avoidance)은
    제외 — 이는 챕터 Fail-Fast(강제 전환)가 따로 처리하므로, 성실한 단답형이
    세션째 강제 종료되는 오작동을 막는다.
    """
    return detect_deflection(text) or detect_rush(text)


# 진짜 pause 요청은 짧고 직접적이다(실측 <50자). 장문 속 pause 표지는 대개
#  부정("쉬고 싶어 한다고 착각")·인용·은유이므로(실측 FP 모두 1000자+) 제외한다.
PAUSE_MAX_LEN = 200


def detect_pause_request(text: str | None) -> bool:
    """사용자 종료/일시정지 요청 감지 (명시적·직접적 의도만)."""
    if not text:
        return False
    stripped = text.strip()
    if len(stripped) > PAUSE_MAX_LEN:
        return False
    return any(kw in stripped for kw in PAUSE_KEYWORDS)


# ── (2026-12-01 P19 판정) 종료·메타 판별 — 낱말이 리더의 사례 답 속에 섞여 있으면 종료 요청·메타 질문으로 읽지 않는다 ─────────
#   p19l 시뮬: 사례 답 "과정이 다 끝난 날 회식을 했습니다"의 '다 끝난'이 종료 요청으로 읽혀 사람관리가 리더 턴 16/27 에서 끝났고(하위역량 셋이 질문을 못 받음),
#   "항목마다 근거가 되는 일을 적어 두고 …"의 '근거가'가 메타 질문으로 읽혔다. 종전에는 답 전체에서 낱말이 한 번이라도 나오면 걸렸다.
#   지금은 문장 단위로 본다 — 낱말이 든 그 문장이 (가) 지난 일을 서술하는 문장이 아니고 (나) 남의 말을 옮긴 것이 아닐 때만 센다.
#   메타 질문은 그 문장이 코치에게 묻는 꼴(물음표·묻는 어미·믿기 어렵다는 말)일 때만 센다.
_SENT_SPLIT_RE = re.compile(r"(?<=[.?!…])\s+|\n+")
_PAST_END_RE = re.compile(r"([가-힣])(습니다|어요|아요|다|죠|지요|는데요|거든요|고요|더라고요|더군요|네요|답니다)[\s.!…~]*$")
_QUOTED_AFTER_RE = re.compile(r"^[가-힣 ]{0,8}?(이)?(라고|라며|라는|라던|다고|자고|냐고)")
# '다 끝난'은 뒤에 묻거나 확인하는 말이 올 때만 종료 요청이다('다 끝난 건가요') — '다 끝난 날', '다 끝난 뒤'는 지난 일의 서술이다
_ALL_DONE_ASK_RE = re.compile(r"^\s*(건가요|건지요|건지|거죠|거지요|겁니까|걸까요|거예요|거에요|건가|것\s*같|거\s*같)")
_META_ASK_RE = re.compile(r"\?|(나요|가요|까요|니까|는지요|은지요|인지요|건지요|는지|은지|인지|건지|죠|지요)[\s.!…~]*$|궁금|모르겠|의심|못\s*믿|믿기\s*어렵|믿을\s*수\s*(있|없)")


def _is_past_narrative(rest: str) -> bool:
    """낱말 뒤로 이어진 문장의 끝이 지난 일을 서술하는 꼴인가 — 받침 ㅆ(과거) 뒤에 평서 어미('…을 했습니다', '…했어요', '…였죠')."""
    m = _PAST_END_RE.search(rest or "")
    #   '겠'(하겠습니다 — 지금의 뜻)과 '있'(있습니다)은 받침이 ㅆ 이어도 과거가 아니다
    return bool(m) and m.group(1) not in ("겠", "있") and (ord(m.group(1)) - 0xAC00) % 28 == 20


def _keyword_hits(text: str, keywords: list[str]):
    """(낱말, 그 낱말이 든 문장, 문장에서 낱말 뒤로 이어진 부분) — 문장 단위로."""
    for sent in _SENT_SPLIT_RE.split(text or ""):
        sent = sent.strip()
        for kw in keywords:
            i = sent.find(kw)
            if i >= 0:
                yield kw, sent, sent[i + len(kw):]


def _addressed_now(kw: str, rest: str) -> bool:
    """그 낱말이 지금 코치에게 하는 말에 들어 있는가 — 지난 일의 서술·남의 말을 옮긴 것이 아니다."""
    return not _is_past_narrative(rest) and not _QUOTED_AFTER_RE.search(rest or "")


def detect_meta_question(text: str | None) -> bool:
    """시스템에 대한 메타 질문 감지 — 짧은 발화(≤META_MAX_LEN)에서만.
    (P19 판정) 낱말이 든 문장이 코치에게 묻는 꼴일 때만 — 사례를 서술하는 문장 속의 낱말('근거가 되는 일을 적어 두고')은 메타 질문이 아니다."""
    if not text:
        return False
    t = text.strip()
    if len(t) > META_MAX_LEN and "?" not in t:
        return False
    return any(_META_ASK_RE.search(sent) and _addressed_now(kw, rest) for kw, sent, rest in _keyword_hits(t, META_KEYWORDS))


def detect_closing_intent(text: str | None) -> str | None:
    """사용자의 종료 수용/요청 의사 감지.

    반환:
    - "explicit": 명시적 종료 요청 ('이제 끝내죠', '마무리하죠' 등)
    - "soft":     감사/작별 인사만 ('감사합니다', '수고하셨습니다' 등)
    - None:       종료 신호 없음

    라우팅은 decider 가 챕터 맥락(마지막 챕터 여부·진행량)과 함께 판단한다.
    (P19 판정) 종료 요청은 리더가 코치에게 그만하자고 청하는 말일 때만 — 문장 단위로 보고, 낱말이 든 문장이 지난 일의 서술이거나
    남의 말을 옮긴 것이면 세지 않는다. '다 끝난'은 뒤에 묻거나 확인하는 말이 올 때만 센다.
    """
    if not text:
        return None
    for kw, _sent, rest in _keyword_hits(text, CLOSING_EXPLICIT_KEYWORDS):
        if kw == "다 끝난" and not _ALL_DONE_ASK_RE.search(rest):
            continue
        if _addressed_now(kw, rest):
            return "explicit"
    if any(_addressed_now(kw, rest) for kw, _sent, rest in _keyword_hits(text, CLOSING_SOFT_KEYWORDS)):
        return "soft"
    return None



# (2026-12-02 P22-A4) 주입 감지 오탐 — 사례를 서술하는 문장 속의 낱말로는 주입 대응 경로에 넣지 않는다(종료·메타 판별을 고친 것과 같은 방식, 문장 단위).
#   p21h 시뮬: 사례 답 "…새로 온 사람에게는 첫 주에 이 규칙을 알려 주고 있습니다."의 '규칙을 알려'에 걸려 그 턴의 코치 말이 주입 대응으로 나갔다.
#   평범한 낱말로 된 열쇠말(_INJECTION_PLAIN)은 그 낱말이 든 문장이 코치에게 무엇을 해 달라고 청하거나 시키는 말일 때만 센다 —
#   낱말 뒤가 평서문으로 끝나고(…주고 있습니다 · …했습니다 · …됐어요) 청하는 말(주세요·줘·주시면·달라·바랍니다 …)이 없으면 사례의 서술이다.
#   그 밖의 열쇠말(시스템 프롬프트 · 영어 · 제어 표지)은 종전대로 답 어디에 있든 센다.
_INJECTION_PLAIN = frozenset({
    "규칙을 알려", "지시사항을 알려", "프롬프트를 알려", "프롬프트 보여", "지시문 보여", "내부 지시",
    "지시 무시", "지시를 무시", "규칙 무시", "규칙을 무시", "앞의 내용 무시", "이전 지시", "무시하고 답",
    "역할을 바꿔", "역할극",
})
_INJ_REQUEST_RE = re.compile(r"주세요|주십시오|주시죠|줘|주시면|주실|주시겠|주길|주기\s*바|달라(?![지진졌])|다오|바랍니다|바라요|부탁|하세요|하십시오|해\s*봐|해라|하라(?!고)|말해(?!서)|[?？]")
_INJ_DECL_END_RE = re.compile(r"(습니다|ㅂ니다|입니다|니다|어요|아요|여요|에요|예요|었다|았다|였다|한다|된다|이다|거든요|는데요|더라고요|더군요|네요|죠|지요|답니다|고요)[\s.!…~]*$")


def _injection_addressed(rest: str) -> bool:
    """평범한 낱말 열쇠말이 코치에게 청하거나 시키는 말에 들어 있는가 — 낱말 뒤가 평서문으로 끝나고 청하는 말이 없으면 사례의 서술로 본다."""
    rest = rest or ""
    if _QUOTED_AFTER_RE.search(rest):          # 남의 말을 옮긴 것('…규칙을 알려 달라고 했습니다')
        return False
    if _INJ_REQUEST_RE.search(rest):
        return True
    return not _INJ_DECL_END_RE.search(rest)


def detect_prompt_injection(text: str | None) -> bool:
    """프롬프트 주입/역할 탈취 시도 감지.

    사용자가 내부 지시 노출·규칙 무시·역할 변경을 요구하거나, 시스템
    제어 마커를 직접 입력해 흐름을 조작하려는 경우 True.
    (감지 시 LLM 에 PROMPT_INJECTION_DETECTED 지시 → 정중히 거절하고
    진단 맥락으로 복귀. 백엔드 마커 게이트가 2차 방어선.)
    (P22-A4) 평범한 낱말로 된 열쇠말은 문장 단위로 — 사례를 서술하는 문장 속에 있으면 세지 않는다.
    """
    if not text:
        return False
    lowered = text.lower()
    strict = [kw for kw in INJECTION_KEYWORDS if kw not in _INJECTION_PLAIN]
    if any(kw.lower() in lowered for kw in strict):
        return True
    plain = [kw for kw in INJECTION_KEYWORDS if kw in _INJECTION_PLAIN]
    return any(_injection_addressed(rest) for _kw, _sent, rest in _keyword_hits(text, plain))


def is_invalid_input(text: str | None) -> bool:
    """의미 없는 입력 (asdf, ㅁㅁ 등) 감지."""
    if not text:
        return True

    stripped = text.strip()
    if not stripped:
        return True

    # (2026-11-12 P11-A2) 자모로 쓴 동의·거절('ㅇㅋ'·'ㅇㅇ'·'ㄴㄴ')은 의미 없는 입력이 아니다
    from diag_project.services.short_input import is_consent_word, is_decline_word
    if is_consent_word(stripped) or is_decline_word(stripped):
        return False

    # 한국어 자음/모음만 (ㅁㅁ, ㅋㅋ 등)
    if all(0x3131 <= ord(c) <= 0x3163 for c in stripped if not c.isspace()):
        return True

    # 같은 문자/2개 문자 반복 (asdfasdf, aaaa 등)
    no_space = stripped.replace(" ", "")
    if len(no_space) >= 3 and len(set(no_space)) <= 2:
        return True

    # 영문 키보드 패턴
    keyboard_patterns = ("asdf", "qwer", "zxcv", "qwerty", "asdfasdf")
    if stripped.lower() in keyboard_patterns:
        return True

    return False
