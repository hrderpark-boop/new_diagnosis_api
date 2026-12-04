"""(2026-12-04 P24-1) 영역별 심층 분석의 지시문·서술을 다듬는 순수 함수 — LLM 호출 없음.

12/4 운영 Lucas 세션(리포트 37)에서 확인된 두 가지:
  마. 담당 업무 답 원문 "교육팀, 팀장 4명 팀원 교육기획"이 지시문에 그대로 들어가 모델이 쉼표 뒤를 '팀장 4명'으로 읽었다
      ("팀장 4명과 팀원을 이끄는 교육기획 리더"). 낱말만 늘어놓은 답은 직책·인원·소속으로 풀어 넣는다(role_context_line).
  바. 사람관리 영역의 서술만 '~했다' 말투로 나갔다 — 문체 규칙에 문장 끝 말투가 없고 다섯 영역이 따로 호출된다.
      지시문에 한 줄을 넣고, 서술 문장이 '~다'로 끝나면 '~습니다'로 맞춘다(formal_ending — 확실한 꼴만, 인용은 건드리지 않는다).
"""
from __future__ import annotations

import re

from diag_project.services.conjugation import jong_of, with_jong

# ── 마. 담당 업무 맥락 ────────────────────────────────────────────────────────
_TITLE_WORDS = ("본부장", "사업부장", "부문장", "센터장", "그룹장", "지점장", "부서장", "파트장", "실장", "팀장", "부장", "차장", "과장", "소장", "점장",
                "원장", "국장", "총괄", "리더", "매니저", "대표", "이사", "상무", "전무", "임원")
_MEMBER_WORDS = ("팀원", "직원", "구성원", "부서원", "파트원", "사원", "멤버", "인원", "연구원", "실무자")
_NUM_TOKEN_RE = re.compile(r"^(?P<label>[가-힣]+)?(?P<n>\d{1,4})\s*(명|인)$")
ROLE_NO_COPY_LINE = ("이 맥락은 consistency_flag 판단에만 쓴다. 위 줄의 직책·인원수·소속을 comment·description·strength_point·growth_point·gap_analysis 등 "
                     "서술에 옮겨 쓰지 않는다.")


def _title_of(tok: str) -> str | None:
    return next((w for w in _TITLE_WORDS if tok.endswith(w)), None)


def role_context_line(role_summary: str | None) -> str:
    """온보딩의 담당 업무 답을 분석 지시문에 넣을 한 줄로 — 낱말만 늘어놓은 답은 '본인은 팀장, 팀원 4명 · 소속·업무: 교육팀, 교육기획'처럼 풀어 넣는다.
    문장으로 쓴 답은 조사가 뜻을 정해 주므로 그대로 둔다. 직책도 인원도 찾지 못하면 그대로 둔다."""
    from diag_project.services.input_anomaly import is_bare_noun_list
    raw = re.sub(r"\s+", " ", (role_summary or "").strip())
    if not raw or not is_bare_noun_list(raw):
        return raw
    toks = [x for x in re.split(r"[\s,./·]+", raw) if x]
    title_i = next((i for i, t in enumerate(toks) if _title_of(t) and not _NUM_TOKEN_RE.match(t)), None)
    used: set[int] = set() if title_i is None else {title_i}
    counts: list[str] = []
    for i, t in enumerate(toks):
        m = _NUM_TOKEN_RE.match(t)
        if not m:
            continue
        used.add(i)
        label = m.group("label")
        prev_i, next_i = i - 1, i + 1
        nxt = toks[next_i] if next_i < len(toks) else ""
        prv = toks[prev_i] if prev_i >= 0 else ""
        if not label:
            # 직책 바로 뒤에 온 숫자('팀장 4명 팀원')는 그 직책의 수가 아니라 본인이 이끄는 인원이다 — 뒤의 낱말이 구성원을 가리키면 그것을 이름으로
            if prev_i == title_i and nxt in _MEMBER_WORDS and next_i not in used:
                label = nxt
                used.add(next_i)
            elif prev_i >= 0 and prev_i != title_i and prev_i not in used and (prv in _MEMBER_WORDS or _title_of(prv)):
                label = prv
                used.add(prev_i)
            elif nxt in _MEMBER_WORDS and next_i not in used:
                label = nxt
                used.add(next_i)
            else:
                label = "팀원"
        counts.append(f"{label} {m.group('n')}명")
    if title_i is None and not counts:
        return raw
    head = ([f"본인은 {toks[title_i]}"] if title_i is not None else []) + counts
    rest = [t for i, t in enumerate(toks) if i not in used]
    return ", ".join(head) + (f" · 소속·업무: {', '.join(rest)}" if rest else "")


# ── 바. 서술 문장의 끝 말투 ───────────────────────────────────────────────────
REGISTER_RULE_LINE = "6. 모든 서술 문장은 '~습니다'·'~입니다'로 맺는다. '~했다'·'~이다'·'~함'으로 맺지 않는다. (evidence 의 인용은 원문 그대로 둔다.)"

# 문장 끝의 '~다' 어절 — 마침표 바로 앞, 또는 글의 맨 끝. 따옴표가 뒤따르는 인용 속 문장('…했다.'라고)은 잡지 않는다.
_PLAIN_END_RE = re.compile(r"(?P<w>[가-힣]+다)(?=\.(?:\s|$)|$)")
_ADJ_FORMAL = {"크다": "큽니다", "작다": "작습니다", "높다": "높습니다", "낮다": "낮습니다", "많다": "많습니다", "적다": "적습니다", "같다": "같습니다",
               "없다": "없습니다", "좋다": "좋습니다", "쉽다": "쉽습니다", "어렵다": "어렵습니다", "깊다": "깊습니다", "넓다": "넓습니다", "길다": "깁니다",
               "짧다": "짧습니다", "다르다": "다릅니다", "빠르다": "빠릅니다", "아니다": "아닙니다", "드물다": "드뭅니다"}


def _formal_word(w: str) -> str | None:
    """'~다'로 끝난 서술어 한 어절을 '~습니다' 꼴로 — 확실한 꼴만 바꾼다(모르면 None)."""
    if len(w) < 2 or w.endswith(("니다", "습니다")):
        return None
    for plain, formal in _ADJ_FORMAL.items():
        if w.endswith(plain):
            return w[:-len(plain)] + formal
    stem, last = w[:-1], w[-2]
    if w.endswith("는다") and len(w) >= 3:
        return w[:-2] + "습니다"                      # 먹는다 → 먹습니다
    j = jong_of(last)
    if j == 20:
        return stem + "습니다"                         # 했다·있었다·겠다 → 했습니다·있었습니다·겠습니다
    if j == 4:
        return stem[:-1] + with_jong(last, 17) + "니다"    # 한다·된다·보인다·만든다 → 합니다·됩니다·보입니다·만듭니다
    if w.endswith(("이다", "하다")):
        return stem[:-1] + with_jong(last, 17) + "니다"    # 강점이다 → 강점입니다 · 필요하다 → 필요합니다
    return None


def formal_ending(text: str | None) -> tuple[str, int]:
    """서술 글에서 '~다'로 끝난 문장을 '~습니다'로 맞춘다 — (고친 글, 고친 문장 수). 이미 '~습니다'인 문장과 모르는 꼴은 그대로."""
    if not isinstance(text, str) or not text:
        return text, 0
    n = 0

    def _sub(m: re.Match) -> str:
        nonlocal n
        out = _formal_word(m.group("w"))
        if out is None:
            return m.group("w")
        n += 1
        return out
    return _PLAIN_END_RE.sub(_sub, text), n


_DEEP_TEXT_FIELDS = ("strength_point", "growth_point", "gap_analysis", "situational_pattern", "comment")


def formalize_deep_result(result: dict | None) -> int:
    """심층 분석 결과의 서술 칸(S/A/R description·강점·개선·코멘트)에 formal_ending 을 건다 — 고친 문장 수. evidence(인용)는 건드리지 않는다."""
    if not isinstance(result, dict):
        return 0
    total = 0
    for k in _DEEP_TEXT_FIELDS:
        if isinstance(result.get(k), str):
            result[k], n = formal_ending(result[k])
            total += n
    rp = result.get("reasoning_process")
    if isinstance(rp, dict):
        for step in rp.values():
            if isinstance(step, dict) and isinstance(step.get("description"), str):
                step["description"], n = formal_ending(step["description"])
                total += n
    return total
