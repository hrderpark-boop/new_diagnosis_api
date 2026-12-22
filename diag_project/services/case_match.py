"""(2026-12-16 P29-1) 5점 척도 — 사례와 하위역량을 잇는 자리의 도우미 둘. 5점 척도가 꺼져 있으면 부르지 않는다.

  · late_mark · late_block · late_is_prev : 방금 '사례 없음'으로 닫은 질문의 일을 리더가 다음 여는 질문에서 떠올려 말했는가(칸 판정에 항목 하나로 묻는다)
  · late_owner_note · fill_owner_evidence : (P29-2) 늦게 떠올린 답으로 연 사례는 앞 질문의 하위역량이 주인이다 — 분석의 입력과 근거에 그렇게 싣는다
  · shared_strong          : 대화 쪽의 강한 근거를 분석 쪽과 같은 기준으로 한 번 더 본다
  · owner_label            : (P31-2 B-1) 분석 입력의 사례 줄에 적는 하위역량 표지 — 그 사례를 연 하위역량을 늘 맨 앞에 넣는다

slot_judge 에 두지 않은 까닭 — 그 파일의 글은 누설 사전(leak_lexicon)의 재료라, 여기 설명을 더하면 꺼진 경로의 사전까지 달라진다."""
from __future__ import annotations

import re


# (2026-12-16 P29-1 B-4) 늦게 떠올렸다는 표지 — 답의 첫머리에서만 본다. 이것만으로 정하지 않는다(판정 호출의 입력으로 준다)
_LATE_MARK_RE = re.compile(r"^(?:[아어음네예참앗]+[,.!~…\s]*){0,3}(?:(?:그러고\s*보니|지금|이제)(?:야)?[,\s]*)?(?:그러고\s*보니|아\s*,?\s*맞(?:다|아|네|습니다)|생각(?:이\s*)?(?:났|나네|나는|납니다|해\s*보니)|떠올랐|떠오르|기억(?:이\s*)?(?:났|나네|납니다)|아까(?!\s*(?:도\s*)?(?:제가\s*)?(?:말씀\s*드|말씀\s*드렸|말한|말했|얘기|이야기))|방금\s*(?:그|물|여쭤|질문)|앞(?:에서|의)\s*(?:그|물|여쭤|질문))")


def late_mark(answer: str | None) -> bool:
    """리더의 답이 앞에서 물은 것을 늦게 떠올렸다는 말로 시작하는가."""
    return bool(_LATE_MARK_RE.search(re.sub(r"\s+", " ", answer or "").strip()))


def late_block(late: dict) -> str:
    """판정 호출에 더하는 항목 — late = {prev_q, prev_qs, prev_sub, prev_def, now_q, now_sub, now_def, mark, answer}.
    (P29-2 A-2) 앞 질문은 세 단계에서 물은 문안을 모두 싣는다. 떠올렸다는 말로 시작하는 답은 앞 질문의 답이 기본이고, 지금 질문에 분명히 맞을 때만 지금 질문이다."""
    qs = [q for q in (late.get("prev_qs") or [late.get("prev_q")]) if q]
    head = ("answers: 코치는 바로 앞에서 [앞 질문]을 물었고" + ("(같은 일을 문안을 바꿔 여러 번 물었다)" if len(qs) > 1 else "")
            + " 리더는 떠오르는 일이 없다고 했다. 코치가 [지금 질문]으로 넘어간 뒤에 리더가 마지막 답을 했다. ")
    if late.get("mark"):
        rule = (
            "그 답은 떠올렸다는 말로 시작한다 — 방금 없다고 한 앞 질문의 일이 떠올랐다는 뜻이므로 **'앞 질문'이 기본이다.** "
            "now_only 에는 지금 질문이 내건 조건 가운데 앞 질문에는 없고 지금 질문에만 있는 것을 짧게 적는다. "
            "now_said 에는 마지막 답에서 그 조건을 나타낸 **낱말만**(또는 지금 물은 것에 대한 답이라고 밝힌 낱말만) 스무 자 안으로 원문 그대로 옮긴다 — 문장을 통째로 옮기지 않는다. "
            "그 조건과 넓게 통할 뿐 조건을 말로 나타낸 낱말이 없으면 빈 문자열. now_said 가 비어 있지 않을 때만 '지금 질문'을 고른다. 들려준 일이 없으면 '애매'.\n")
    else:
        rule = (
            "앞 질문의 일을 뒤늦게 떠올려 말하는 리더가 있어서 묻는다. 마지막 답에서 리더가 **한 일이 무엇인지** 보고, 두 쪽의 질문을 나란히 놓았을 때 어느 쪽의 답으로 더 곧바로 맞는지 고른다 — "
            "앞 질문이면 '앞 질문', 지금 질문이면 '지금 질문'. 시기나 낱말이 겹치는 것은 보지 않는다. 들려준 일이 없거나 두 쪽에 똑같이 맞으면 '애매'.\n")
    return (head + rule + "".join(f"[앞 질문] {q}\n" for q in qs) + f"  묻는 것 — {late.get('prev_sub') or ''}: {late.get('prev_def') or ''}\n"
            + f"[지금 질문] {late.get('now_q') or ''}\n  묻는 것 — {late.get('now_sub') or ''}: {late.get('now_def') or ''}\n")


NOW_SAID_MAX = 30      # 지금 질문의 조건을 나타낸 낱말(지시문은 스무 자) — 이보다 길면 문장을 통째로 옮긴 것이라 조건을 짚은 것으로 보지 않는다


def late_is_prev(late: dict | None, judged: dict | None) -> bool:
    """(P29-2 A-2) 판정 결과로 앞 질문의 답인지 정한다 — 들려준 일이 있어야 한다. 떠올렸다는 말로 시작한 답은
    지금 질문의 조건을 채운 리더의 말(now_said)이 있어 '지금 질문'으로 본 것이 아니면 앞 질문이고, 그런 첫마디가 없으면 '앞 질문'일 때만."""
    j = judged or {}
    if not late or j.get("error") or j.get("incident") is False:
        return False
    if j.get("answers") == "앞 질문":
        return True
    if not late.get("mark") or j.get("incident") is not True or j.get("no_case"):
        return False
    said = str(j.get("now_said") or "").strip()
    key = lambda t: re.sub(r"[^가-힣0-9A-Za-z]", "", t or "")      # noqa: E731
    in_answer = bool(key(said)) and key(said) in key(late.get("answer"))      # 질문의 말을 옮긴 것은 조건을 채운 말이 아니다
    return j.get("answers") == "애매" or (j.get("answers") == "지금 질문" and not (in_answer and len(said) <= NOW_SAID_MAX))


def _told_sents(text: str | None) -> list[str]:
    """그 답에서 리더가 일을 말한 문장들(원문 그대로) — 떠올렸다는 첫마디처럼 짧은 것과 일반론은 뺀다."""
    from diag_project.services.avoidance_detector import is_generalized_in_case
    from diag_project.services.output_guard import split_sentences
    return [x.strip() for x in split_sentences((text or "").replace("\n", " ")) if len(x.strip()) >= 15 and not is_generalized_in_case(x, text)]


def late_owner_note(episodes: list[dict] | None, chapter: str) -> str:
    """(P29-2 A-3) 영역 대화 뒤에 붙는 줄 — 늦게 떠올린 답으로 연 사례가 있을 때만(없으면 빈 문자열, 분석 입력은 그대로다)."""
    lines = []
    for e in episodes or []:
        if e.get("chapter") == chapter and e.get("late") and e.get("opener_sub") and e.get("leader_texts"):
            first = re.sub(r"\s+", " ", e["leader_texts"][0]).strip()
            lines.append(f"  - 하위역량={e['opener_sub']} | 리더의 첫 답={first[:200]}")
    if not lines:
        return ""
    return ("\n\n[앞 질문을 늦게 떠올려 들려준 사례 — 바로 앞에 나온 질문이 아니라 아래 하위역량을 물은 질문의 답이다. 그 하위역량의 행동이 이 사례에 있는지 먼저 판정하고, "
            "있으면 그 문장을 다른 하위역량에 썼더라도 이 하위역량의 evidence 에도 넣는다]\n" + "\n".join(lines))


def owner_label(mapped: str | None, opener_sub: str | None) -> str:
    """(2026-12-22 P31-2 B-1) 분석 입력 '[수집된 핵심 사건]' 줄의 하위역량 표지 — 그 사례를 연 하위역량을 늘 넣는다(맨 앞에).
    종전에는 대화 매핑이 강한 근거로 본 하위역량만 적어서, 매핑이 자기 사례를 다른 하위역량의 근거로 보면 연 하위역량이 표지에서 빠졌고
    판정기가 그 칸을 비웠다(12/21 Olivia 비전 — 비전으로 연 사례의 표지가 '변화관리(변화지향), 혁신적 사고'였다). 5점 척도에서만 부른다."""
    subs = [s.strip() for s in str(mapped or "").split(",") if s.strip()]
    op = (opener_sub or "").strip()
    return ", ".join(([op] if op and op not in subs else []) + subs)


def fill_owner_evidence(parsed: dict | None, episodes: list[dict] | None, chapter: str, only: list | None = None, weak_ok: bool = False) -> list[str]:
    """(P29-2 A-3 · P30-1 A-1) 그 하위역량의 질문에 답한 사례(늦게 떠올린 답으로 연 사례, 또는 대화의 매핑이 강한 근거로 본 자기 사례)가 있는데
    판정기가 근거를 하나도 고르지 않았으면, 그 사례의 첫 답 문장을 근거 후보로 넣는다.
    (2026-12-22 P31-2 B-2) weak_ok — 매핑이 약해도 그 하위역량으로 연 자기 사례가 있으면 같은 길로 올린다(물어서 답을 받은 칸이 '사례 미확인'이 되지 않게).
    일반론뿐인 답은 종전대로 올리지 않는다(_told_sents 가 걸러 낸다). 채운 칸은 owner_filled 라 '한 번 더 돌림'(outer_merge.refill_subs)의 대상도 같은 기준이 된다.
    점수를 주는 것이 아니다 — 게이트가 사례 전체를 보고 수준을 정하고, 그 행동이 없으면 떨어뜨린다. 주장 수준은 판정기가 같은 사례로 다른 하위역량에 준 가장 높은 수준
    (없으면 2 — 게이트는 주장보다 올리지 못한다). only 가 있으면 그 하위역량들만(갈린 칸만 다시 보는 실행). 채운 하위역량 이름을 돌려준다."""
    from diag_project.services.episode_context import find_episode_for_quote
    out = []
    for e in episodes or []:
        sub = e.get("opener_sub")
        # (2026-12-18 P30-1 A-1) 늦은 답이 아니어도 — 그 하위역량의 질문에 답했고 대화의 매핑이 강한 근거로 본 사례인데 판정기가 근거를 비웠으면 같은 길로 올린다
        #   (12/17 실세션 인재육성: 계획을 물은 질문에 계획을 답했고 매핑은 강함이었는데 '사례 미확인'이 됐다)
        if e.get("chapter") != chapter or not (e.get("late") or weak_ok or sub in (e.get("mapped") or [])) or not sub or sub not in (parsed or {}) or (only is not None and sub not in only):
            continue
        if (parsed[sub] or {}).get("evidence"):
            continue
        ev = next((s for s in (_told_sents(t) for t in e.get("leader_texts") or []) if s), [])[:3]
        if not ev:
            continue
        lv = [int(p.get("level") or 0) for p in parsed.values()
              if p and any((find_episode_for_quote(q, episodes, chapter) or {}).get("id") == e.get("id") for q in p.get("evidence") or [])]
        parsed[sub] = {**(parsed[sub] or {}), "evidence": ev, "level": max(lv) if (lv and max(lv)) else 2, "owner_filled": True}
        out.append(sub)
    return out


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
