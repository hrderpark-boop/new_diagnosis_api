"""(2026-12-16 P29-1) 5점 척도 — 사례와 하위역량을 잇는 자리의 도우미 둘. 5점 척도가 꺼져 있으면 부르지 않는다.

  · late_mark · late_block : 방금 '사례 없음'으로 닫은 질문의 일을 리더가 다음 여는 질문에서 떠올려 말했는가(칸 판정에 항목 하나로 묻는다)
  · shared_strong          : 대화 쪽의 강한 근거를 분석 쪽과 같은 기준으로 한 번 더 본다

slot_judge 에 두지 않은 까닭 — 그 파일의 글은 누설 사전(leak_lexicon)의 재료라, 여기 설명을 더하면 꺼진 경로의 사전까지 달라진다."""
from __future__ import annotations

import re


# (2026-12-16 P29-1 B-4) 늦게 떠올렸다는 표지 — 답의 첫머리에서만 본다. 이것만으로 정하지 않는다(판정 호출의 입력으로 준다)
_LATE_MARK_RE = re.compile(r"^(?:[아어음네예참앗]+[,.!~…\s]*){0,3}(?:(?:그러고\s*보니|지금|이제)(?:야)?[,\s]*)?(?:그러고\s*보니|아\s*,?\s*맞(?:다|아|네|습니다)|생각(?:이\s*)?(?:났|나네|나는|납니다|해\s*보니)|떠올랐|떠오르|기억(?:이\s*)?(?:났|나네|납니다)|아까\s*(?:그|물|여쭤|말씀|질문)|방금\s*(?:그|물|여쭤|질문)|앞(?:에서|의)\s*(?:그|물|여쭤|질문))")


def late_mark(answer: str | None) -> bool:
    """리더의 답이 앞에서 물은 것을 늦게 떠올렸다는 말로 시작하는가."""
    return bool(_LATE_MARK_RE.search(re.sub(r"\s+", " ", answer or "").strip()))


def late_block(late: dict) -> str:
    """판정 호출에 더하는 항목 — late = {prev_q, prev_sub, prev_def, now_q, now_sub, now_def, mark}."""
    return (
        "answers: 코치는 바로 앞에서 [앞 질문]을 물었고 리더는 떠오르는 일이 없다고 했다. 코치가 [지금 질문]으로 넘어간 뒤에 리더가 마지막 답을 했다. "
        "앞 질문의 일을 뒤늦게 떠올려 말하는 리더가 있어서 묻는다. 마지막 답에서 리더가 **한 일이 무엇인지** 보고, 두 질문을 나란히 놓았을 때 어느 질문의 답으로 더 곧바로 맞는지 고른다 — "
        "앞 질문이면 '앞 질문', 지금 질문이면 '지금 질문'. 시기나 낱말이 겹치는 것은 보지 않는다. 들려준 일이 없거나 두 쪽에 똑같이 맞으면 '애매'.\n"
        f"[앞 질문] {late.get('prev_q') or ''}\n  묻는 것 — {late.get('prev_sub') or ''}: {late.get('prev_def') or ''}\n"
        f"[지금 질문] {late.get('now_q') or ''}\n  묻는 것 — {late.get('now_sub') or ''}: {late.get('now_def') or ''}\n"
        + ("리더의 마지막 답은 떠올렸다는 말로 시작한다. 방금 없다고 한 앞 질문의 일을 떠올렸을 때 흔히 하는 말이니, 먼저 앞 질문이 묻는 일이 답에 들어 있는지 본다 — 들어 있으면 지금 질문에도 맞더라도 '앞 질문'. 앞 질문이 묻는 일은 들어 있지 않고 지금 질문이 묻는 일만 있으면 '지금 질문'.\n" if late.get("mark") else ""))


def shared_strong(labels: list[dict] | None, leader_texts: list[str] | None) -> tuple[list[dict], list[str]]:
    """(2026-12-16 P29-1 B-5) 매핑의 강한 근거를 분석 쪽과 같은 기준으로 한 번 더 본다 — 분석이 일반화로 떨어뜨릴 문장이면 약한 근거로 낮춘다
    (avoidance_detector.is_generalized_in_case 하나를 함께 쓴다). 낮춘 하위역량은 '하나만 더'의 대상이 된다. (라벨, 낮춘 하위역량)."""
    from diag_project.services.avoidance_detector import is_generalized_in_case
    from diag_project.services.output_guard import split_sentences
    case = " ".join(t for t in (leader_texts or []) if t)
    sents = [x.strip() for t in (leader_texts or []) for x in split_sentences((t or "").replace("\n", " ")) if x.strip()]
    key = lambda t: re.sub(r"[^가-힣0-9A-Za-z]", "", t or "")      # noqa: E731
    out, down = [], []
    for lb in labels or []:
        if (lb or {}).get("strength") == "strong":
            q = key(lb.get("quote"))[:24]
            full = next((s for s in sents if q and q in key(s)), lb.get("quote") or "")      # 인용은 40자 조각이라 그 말이 든 문장 전체로 본다
            if is_generalized_in_case(full, case):
                lb = {**lb, "strength": "weak"}
                down.append(str(lb.get("sub")))
        out.append(lb)
    return out, down
