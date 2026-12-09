"""(2026-12-07 P24-3 A) 1차 샘플 방식 — Sonnet 이 쓰는 세 가지 턴(사례 안 턴은 coach_v2.render_s).

  넘어가는 턴(render_bridge)   [끝난 이야기에 한마디] + [다음 화제로 잇는 말] + [여는 질문]. 고정 넘김말은 쓰지 않는다. 45어절 이하.
  영역 시작(render_area_open)  [리더의 정의에 호응하는 한 문장] + [정의 한 문장] + [하위역량 목록] + [이음말] + [첫 질문(사전 문안 그대로)]
  영역 마무리(render_final_ask) [잘 들었다는 말] + [공통된 방향 한 문장] + ['하나만 가볍게 더' 고정 문구 + 가장 약한 하위역량의 질문 하나]
  그 답을 받는 말(render_final_receive) 한 문장 — 뒤에 다음 영역 안내(호출자)가 붙는다.
  질문 없이 닫는 마무리(render_area_close — 2026-12-09 P24-4 1) [잘 들었다는 말] + [공통된 방향 한 문장] — 뒤에 다음 영역 안내(호출자)가 붙는다.
    영역이 '하나만 더'를 거치지 않고 닫힐 때(영역 예산과 그 한 턴을 다 썼거나 결정기가 스스로 닫음) 종전의 긴 요약 대신 쓴다.

지시문은 1차 샘플(.fm_work/p24/sample_turns.py)의 것을 옮겼다 — 원칙만 적고 완성 문장 예시는 넣지 않는다(베낀다).
출력은 JSON 한 개. 확인에서 떨어지면 까닭을 넘겨 한 번만 다시 쓴다. 그래도 쓸 수 없으면: 넘어가는 턴은 None(호출자가 종전의 고정 넘김말 + 사전 질문으로 낸다),
영역 시작·영역 마무리는 떨어진 토막만 고정 문장으로 바꿔 같은 구조로 낸다.
"""
from __future__ import annotations

import json
import logging
import os
import re

from diag_project.services import coach_v2 as C
from diag_project.services.output_guard import is_question, split_sentences

logger = logging.getLogger(__name__)

BRIDGE_MAX_EOJEOL = 45
CLOSING_MAX_EOJEOL = 15
DIRECTION_MAX_EOJEOL = 20
AREA_RECV_MAX_EOJEOL = 25
SHORT_MAX_EOJEOL = 15

# 넘어가는 턴에 나가면 안 되는 종전의 고정 넘김말(intro_messages.TRANSITION_FIXED_RECEIVE)
_FIXED_RE = re.compile(r"잘\s*들었(?:습니다|어요)|다른\s*(?:일|장면)[을도]\s*(?:하나\s*)?(?:여쭙|여쭤)|여기까지\s*잘|^네,\s*알겠(?:습니다|어요)\.?$|잘\s*알겠(?:습니다|어요)")
# 새 질문을 앞 이야기의 일인 것처럼 잇는 꼴 — 여는 질문 안에서 앞 이야기를 가리키는 말
_LINK_RE = re.compile(r"(?:^|[\s,])(?:그|그때|그런|그렇게|그처럼|해당|방금|앞서|아까|말씀하신|이야기하신)\s")
# 리더의 정의를 고쳐 주는 꼴
_CORRECT_RE = re.compile(r"다만|하지만|그러나|그렇지만|반면|보다는|부족|빠져\s*있|아쉽|틀리|맞지\s*않|좁게|넓게\s*보")

NOTES = {
    "parse": "출력을 읽지 못했다. 지정한 JSON 객체 하나만 쓴다.",
    "no_question": "question 에 질문이 없었다. 질문 한 문장을 쓴다.",
    "two_q": "질문이 둘 이상이었다. 물음은 하나만 쓴다.",
    "register": "코치의 말투와 어긋난 문장이 있었다. 말투를 지켜 다시 쓴다.",
    "leak": "리더에게 하지 않는 안쪽 낱말이 들어 있었다. 그 낱말 없이 다시 쓴다.",
    "fixed": "정해진 인사말(잘 들었다, 다른 일을 묻겠다)로 때웠다. 그런 말 없이 방금 이야기에 맞는 한마디로 쓴다.",
    "sub_name": "하위역량 이름을 말했다. 이름 없이 쓴다.",
    "link": "question 이 방금 이야기 속의 일을 가리켜 다음 물음과 사실처럼 이었다. 다음 물음은 새 일을 묻는다 — 방금 이야기를 가리키는 말 없이 쓴다.",
    "long": "세 토막을 합친 길이가 길었다. 마흔다섯 어절을 넘기지 않는다.",
    "closing_shape": "closing 은 평서문 한 문장이어야 한다.",
    "bridge_shape": "bridge 는 질문이 아닌 한 문장(또는 한 구절)이어야 한다.",
    "direction_shape": "direction 은 평서문 한 문장, 스무 어절 이하여야 한다.",
    "thanks_shape": "thanks 는 평서문 한 문장이어야 한다.",
    "receive_shape": "receive 는 평서문 한 문장이어야 하고 길지 않아야 한다.",
    "correct": "receive 가 리더의 정의를 고쳐 주거나 모자라다고 했다. 고쳐 주지 않고 닿는 대목에만 호응한다.",
    "eval": "값을 매기는 말이 있었다. 평가하지 않는다.",
    # (2026-12-09 P24-4)
    "reask": "question 이 앞에서 들은 일의 같은 대목을 가리켜 더 말해 달라고 되물었다. 앞의 이야기를 가리키지 않고, 아직 듣지 못한 행동을 새로 묻는다.",
    "thanks_word": "감사 인사가 들어 있었다. 뒤에 정해진 끝 인사가 붙으므로 감사 인사는 쓰지 않는다.",
}


def _system(persona_name: str | None) -> str:
    from diag_project.services.persona_register import register_hint, register_of
    persona_name = C.formal_alias(persona_name)
    formal = register_of(persona_name) == "formal"
    return (
        "당신은 리더십 역량 면접을 진행하는 코치입니다. 마주 앉은 사람의 말을 듣고 있다는 것이 드러나게, 말하듯 자연스럽게 말합니다.\n\n"
        "[공통]\n- 리더가 하지 않은 말을 사실처럼 넣지 않는다.\n- 평가와 칭찬을 하지 않는다. 들은 말의 뜻을 풀이하거나 간추려 되돌려 주지 않는다.\n"
        "- 하위역량 이름과 수준 이름은 말하지 않는다.\n- 출력은 지정한 JSON 객체 하나뿐이다. 다른 글을 붙이지 않는다. 이 안내의 문구를 코치의 말에 옮겨 적지 않는다.\n\n"
        f"[말투] {register_hint(persona_name)}"
        + (" 받는 말도 합쇼체로 맺는다(-군요, -네요 같은 끝맺음은 쓰지 않는다)." if formal else "")
        + " 리더를 부를 때는 '리더님'이라고만 한다. 꼭 필요할 때만 부른다."
    )


def _convo(pairs: list[tuple[str, str]] | None) -> str:
    return "\n".join(f"{'코치' if r == 'model' else '리더'}: {re.sub(chr(10) + '+', ' ', t or '').strip()}" for r, t in (pairs or []))


def parse_json(out: str | None) -> dict:
    m = re.search(r"\{.*\}", out or "", re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return {}
    return {k: C.clean(str(v)) for k, v in d.items() if isinstance(v, (str, int, float))} if isinstance(d, dict) else {}


def _sents(t: str | None) -> list[str]:
    return [x.strip() for x in split_sentences((t or "").replace("\n", " ")) if x.strip()]


def _one_statement(t: str | None, max_eojeol: int | None = None) -> bool:
    s = _sents(t)
    return len(s) == 1 and not is_question(s[0]) and (max_eojeol is None or len(s[0].split()) <= max_eojeol)


_SENT_END_RE = re.compile(r"(?:니다|[가-힣]요|지요|죠|군요|네요)$")


def _end_mark(t: str | None) -> str:
    t = re.sub(r"[\s,，]+$", "", (t or "").strip())      # (P24-4 6) 쉼표로 끝난 토막에 마침표를 붙여 ',.' 가 되지 않게
    return t + "." if t and t[-1] not in ".!?…" else t


def _join_mark(t: str | None) -> str:
    """(P24-4 6) 넘어가는 턴의 잇는 말 — 맺은 문장이면 마침표, 구절(잇는 어미·쉼표로 끝남)이면 쉼표로 끝내 뒤의 질문에 잇는다."""
    t = re.sub(r"[\s,，]+$", "", (t or "").strip())
    if not t or t[-1] in ".!?…":
        return t
    return t + ("." if _SENT_END_RE.search(t) else ",")


_THANKS_WORD_RE = re.compile(r"감사(?:합니다|해요|드립니다|드려요|했습니다|했어요)|고맙습니다|고마워요|고마웠")


def bridge_lead(text: str | None) -> str:
    """(P24-4 6) 넘어가는 턴에서 잇는 말이 시작하는 낱말 — 첫 문장이 평서문(끝난 이야기에 건넨 한마디)이면 둘째 문장의 첫 어절, 아니면 첫 문장의 첫 어절."""
    ss = _sents(text)
    if not ss:
        return ""
    s = ss[1] if (len(ss) >= 2 and not is_question(ss[0])) else ss[0]
    w = s.split()
    return re.sub(r"[,，.]+$", "", w[0]) if w else ""


def _text_why(text: str, persona_name: str | None, leader_texts: list[str], *, need_q: bool) -> str | None:
    """말투·누설 확인(coach_v2.check) — 걸린 까닭 | None."""
    ok, why = C.check(text, mode=("mid" if need_q else "wrap"), persona_name=C.formal_alias(persona_name), leader_texts=leader_texts)
    return None if ok else why


async def _call(llm, system: str, user: str, call_type: str, max_tokens: int = 500) -> dict:
    out = await llm._generate_with_retry(prompt=user, system_instruction=system, max_tokens=max_tokens, thinking_budget=0,
                                         call_type=call_type, model=C._sonnet_model(), temperature=0.4)
    return parse_json(out)


def _usable(llm) -> str | None:
    if os.getenv("FM_LLM_STUB"):
        return "stub"
    return "miss:no_llm" if llm is None else None


# ── 넘어가는 턴 ───────────────────────────────────────────────────────────────────────────────────────────
def bridge_issues(o: dict, *, leader_last: str, prior_recv: list[str], sub_names: list[str], persona_name: str | None,
                  leader_texts: list[str]) -> list[str]:
    """넘어가는 턴 출력의 결함 목록 — 단단한 것(쓸 수 없음): parse·no_question·two_q·register·leak·fixed·sub_name / 무른 것: 그 밖."""
    if not o or not o.get("question"):
        return ["parse" if not o else "no_question"]
    closing, bridge, q = o.get("closing", ""), o.get("bridge", ""), o.get("question", "")
    out: list[str] = []
    qs = [x for x in _sents(q) if is_question(x)]
    if not qs:
        out.append("no_question")
    elif len(qs) > 1 or len(_sents(q)) > 1:
        out.append("two_q")
    whole = " ".join(x for x in (closing, bridge, q) if x)
    why = _text_why(whole, persona_name, leader_texts, need_q=True)
    if why and why not in out:
        out.append(why)
    if _FIXED_RE.search(closing) or _FIXED_RE.search(bridge):
        out.append("fixed")
    if any(n and n in whole for n in (sub_names or [])):
        out.append("sub_name")
    if closing and not _one_statement(closing):
        out.append("closing_shape")
    if bridge and (any(is_question(x) for x in _sents(bridge)) or len(_sents(bridge)) > 1):
        out.append("bridge_shape")
    if closing:
        out.extend(x for x in C.recv_list_issues(_sents(closing)[:1], leader_last, prior_recv, max_eojeol=CLOSING_MAX_EOJEOL) if x != "recv_many")
    if _LINK_RE.search(q):
        out.append("link")
    if len(whole.split()) > BRIDGE_MAX_EOJEOL:
        out.append("long")
    return out


_BRIDGE_HARD = {"parse", "no_question", "two_q", "register", "leak", "fixed", "sub_name", "empty", "closed_tag"}


def _bridge_user(case, next_q, prior_opens, prior_recv, note, prior_leads=None) -> str:
    leads = [x for x in (prior_leads or []) if x]
    return (
        f"[방금 끝난 이야기 — 마지막 줄이 리더의 마지막 답]\n{_convo(case)}\n\n"
        "[이번 턴] 한 이야기를 끝내고 다음 화제로 넘어가는 턴. 세 토막을 쓴다.\n"
        "- closing: 방금 끝난 이야기에 건네는 한마디. 한 문장, 열두 어절 이하. 간추리지 않고 값을 매기지 않는다. 잘 들었다는 식의 정해진 인사말로 때우지 않는다. "
        "리더가 아닌 사람의 속마음을 단정하지 않는다. 리더가 그런 일이 없었다고 답했으면 그 답을 그대로 받아들이는 한마디로 쓴다.\n"
        "- bridge: 다음 화제로 잇는 말. 한 문장 또는 한 구절. 다른 일을 묻겠다는 식의 정해진 말로 때우지 않는다 — "
        "방금 이야기에서 다음 물음으로 넘어가는 까닭이나 결을 한마디로 잇는다. "
        # (2026-12-09 P24-4 6) 잇는 말이 한 틀('이번에는 …')로 몰렸다(p243) — 다른 꼴의 뼈대 셋(빈칸 꼴, 시뮬 입력과 겹치지 않게)과 앞에서 쓴 말머리
        "턴마다 같은 말머리로 시작하지 않는다. 꼴은 여러 가지다 — ‘○○ 이야기가 나온 김에,’ · ‘방향을 조금 틀어 보면,’ · ‘○○와는 결이 다른 일로 가 보면,’ 같은 뼈대를 "
        "그대로 옮기지 말고 방금 이야기와 다음 물음에 맞는 말로 쓴다.\n"
        "- question: [다음에 물을 것]의 뜻을 지키되 말을 바꿔 쓴다. 물음은 하나. 앞의 여는 질문들과 같은 문장 틀을 되풀이하지 않는다.\n"
        "- 다음 물음은 방금 이야기와 다른 새 일을 묻는다. bridge 와 question 은 방금 이야기 속의 일이 다음 물음의 일로 이어진 것처럼 사실로 잇지 않는다. "
        "question 에는 방금 이야기를 가리키는 말을 넣지 않는다.\n"
        "- 세 토막을 합쳐 마흔다섯 어절을 넘기지 않는다.\n\n"
        f"[다음에 물을 것] {next_q}\n\n"
        + ("[앞의 여는 질문들]\n" + "\n".join(f"- {x}" for x in prior_opens[-4:]) + "\n\n" if prior_opens else "")
        + C.recv_avoid_block(prior_recv).replace("[이번 받는 말에 쓰지 않을 꼴", "[closing 에 쓰지 않을 꼴")
        + (f"[앞의 넘어가는 턴이 bridge 를 시작한 말 — 이번에는 다른 말로 시작한다] {', '.join(dict.fromkeys(leads[-4:]))}\n\n" if leads else "")
        + (f"[다시 쓰기] {note}\n\n" if note else "")
        + '출력: {"closing": "…", "bridge": "…", "question": "…"}'
    )


async def render_bridge(llm, *, case: list[tuple[str, str]], next_q: str, persona_name: str | None, coach_said: list[str] | None = None,
                        prior_opens: list[str] | None = None, sub_names: list[str] | None = None, trace: list | None = None,
                        meta: dict | None = None, prior_leads: list[str] | None = None) -> tuple[str | None, str]:
    """(넘어가는 턴 | None, 기록 'llm' | 'llm_retry' | 'llm_first' | 'stub' | 'miss:<사유>')."""
    meta = meta if meta is not None else {}
    skip = _usable(llm)
    if skip or not case or not (next_q or "").strip():
        return None, skip or "miss:no_material"
    leader_texts = [t for r, t in case if r == "user"]
    leader_last = leader_texts[-1] if leader_texts else ""
    prior_recv = C.prior_recvs(coach_said)
    system = _system(persona_name)
    note, first, why = None, None, "empty"
    for attempt in (0, 1):
        try:
            o = await _call(llm, system, _bridge_user(case, next_q, list(prior_opens or []), prior_recv, note, prior_leads), "coach_s1_bridge")
        except Exception as e:  # noqa: BLE001
            logger.warning("coach s1 bridge failed: %s", e)
            why = "error"
            continue
        if o.get("closing"):
            o["closing"] = C.fit_register(C.formal_alias(persona_name), _end_mark(o["closing"]))
        if o.get("bridge"):
            o["bridge"] = C.fit_register(C.formal_alias(persona_name), _join_mark(o["bridge"]))      # (P24-4 6) 구절이면 쉼표로 끝낸다
        issues = bridge_issues(o, leader_last=leader_last, prior_recv=prior_recv, sub_names=list(sub_names or []), persona_name=persona_name,
                               leader_texts=leader_texts)
        if issues and trace is not None:
            trace.append(["coach_s1:bridge", "+".join(issues), " ".join(str(o.get(k) or "") for k in ("closing", "bridge", "question"))[:240]])
        hard = [x for x in issues if x in _BRIDGE_HARD]
        if issues and attempt == 0:
            if not hard:
                first = (o, issues)
            note = " ".join(dict.fromkeys(NOTES.get(x) or C.RETRY_NOTES.get(x, "") for x in issues))
            meta["rewrite"] = "+".join(issues)
            why = hard[0] if hard else issues[0]
            continue
        if hard:
            why = hard[0]
            break
        return _bridge_finish(o, issues, meta), ("llm_retry" if attempt else "llm")
    if first:
        return _bridge_finish(first[0], first[1], meta), "llm_first"
    return None, f"miss:{why}"


def _bridge_finish(o: dict, issues: list[str], meta: dict) -> str:
    closing, bridge, q = o.get("closing", ""), o.get("bridge", ""), o.get("question", "")
    left = list(issues or [])
    if any(x in left for x in ("recv_eval", "recv_other", "closing_shape")):
        meta["closing_drop"] = "+".join(x for x in left if x in ("recv_eval", "recv_other", "closing_shape"))
        closing, left = "", [x for x in left if not x.startswith("recv_") and x != "closing_shape"]
    if "bridge_shape" in left:
        bridge = ""
        left.remove("bridge_shape")
        meta["bridge_drop"] = 1
    if left:
        meta["left"] = "+".join(left)
    text = re.sub(r"[,，]\s*\.", ".", " ".join(x for x in (closing, bridge, q) if x).strip())      # (P24-4 6) 남은 ',.' 는 마침표 하나로
    meta["eojeol"] = len(text.split())
    meta["lead"] = bridge_lead(text) if bridge else ""
    meta["closing"] = 1 if closing else 0
    meta["question"] = q      # (P24-5 2) 이 턴의 질문 문장 — 호출자가 사례에 적어 두고, 같은 답 안내 턴이 이 문장만 다시 붙인다
    return text


def question_only(coach_text: str | None, open_q: str | None) -> str | None:
    """(P24-5 2) 넘어가는 턴에서 질문 문장만 — coach_text 가 그 턴을 쓸 때 적어 둔 질문 문장(open_q)으로 끝나면 open_q, 아니면 None.
    잇는 말이 구절이면 질문과 한 문장으로 이어져, 마지막 질문 문장을 문장 단위로 뽑으면 잇는 말까지 딸려 온다."""
    norm = lambda x: re.sub(r"\s+", " ", x or "").strip()      # noqa: E731
    q = norm(open_q)
    return q if (q and is_question(q) and norm(coach_text).endswith(q)) else None


# ── 영역 시작 ─────────────────────────────────────────────────────────────────────────────────────────────
AREA_RECV_FALLBACK = {"formal": "말씀하신 관점도 함께 두고 듣겠습니다.", "polite": "말씀하신 관점도 함께 두고 들을게요."}
AREA_BRIDGE_FALLBACK = {"formal": "이제부터는 실제로 겪으신 일을 듣겠습니다.", "polite": "이제부터는 실제로 겪으신 일을 들어 볼게요."}


def _reg(persona_name: str | None) -> str:
    from diag_project.services.intro_messages import line_register
    return line_register(persona_name)


def assemble_area_open(*, receive: str, chapter: str, sub_names: list[str], bridge: str, anchor: str, persona_name: str | None) -> str:
    """[호응] / [정의 한 문장 + 하위역량 목록] / [이음말 + 첫 질문]"""
    from diag_project.services.align_render import definition_sentence
    mid = "\n".join([definition_sentence(chapter, persona_name)] + [f"· {s}" for s in (sub_names or [])])
    return "\n\n".join(p for p in (receive.strip(), mid, f"{bridge.strip()} {(anchor or '').strip()}".strip()) if p)


async def render_area_open(llm, *, chapter: str, ask_text: str, answer: str, anchor: str, sub_names: list[str], persona_name: str | None,
                           trace: list | None = None, meta: dict | None = None) -> tuple[str, str]:
    """(영역 시작 턴, 기록 'llm' | 'llm_retry' | 'fallback:<사유>' | 'stub' …). 떨어진 토막은 고정 문장으로 바꿔 같은 구조로 낸다."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    meta = meta if meta is not None else {}
    reg = _reg(persona_name)
    recv, bridge, how = AREA_RECV_FALLBACK[reg], AREA_BRIDGE_FALLBACK[reg], "fallback"
    skip = _usable(llm)
    fw = COMPETENCY_FRAMEWORK.get(chapter) or {}
    name, desc = fw.get("name") or chapter, (fw.get("description") or "").strip().rstrip(".")
    if not skip and (answer or "").strip():
        system = _system(persona_name)
        note = None
        for attempt in (0, 1):
            user = (
                f"[영역 정의를 물은 코치의 말과 리더의 답]\n{_convo([('model', ask_text), ('user', answer)])}\n\n"
                f"[우리 정의] {name}: {desc}\n\n"
                "[이번 턴] 영역을 여는 턴. 두 토막을 쓴다.\n"
                f"- receive: 리더의 정의 답을 받는 말 한 문장. 스물다섯 어절 이하. 리더의 정의 가운데 [우리 정의]와 닿는 대목을 한두 군데 짚어, "
                f"그것이 진단하는 쪽(코치는 '저희'라고 부른다)이 보는 {name}와 맥이 같다고 호응한다. 짚는 대목은 리더가 쓴 말을 짧게 따온다.\n"
                "  · 닿는 대목이 없으면 억지로 잇지 않는다. 그때는 리더가 말한 관점도 함께 두고 듣겠다는 뜻의 한 문장으로 받는다.\n"
                "  · 리더의 정의가 틀렸다거나 모자라다고 고쳐 주지 않는다. 값을 매기지 않는다.\n"
                "- bridge: 이제부터 실제로 겪은 일을 듣겠다는 뜻의 이음말 한 문장. 열다섯 어절 이하. 질문은 쓰지 않는다.\n"
                "(receive 와 bridge 사이에는 정해진 정의 문장과 목록이, bridge 뒤에는 정해진 첫 질문이 들어간다 — 쓰지 않는다.)\n\n"
                + (f"[다시 쓰기] {note}\n\n" if note else "")
                + '출력: {"receive": "…", "bridge": "…"}'
            )
            try:
                o = await _call(llm, system, user, "coach_s1_open", max_tokens=300)
            except Exception as e:  # noqa: BLE001
                logger.warning("coach s1 area open failed: %s", e)
                how = "fallback:error"
                continue
            r, b = C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("receive", ""))), C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("bridge", "")))
            bad_r = area_piece_why(r, persona_name, [answer], max_eojeol=AREA_RECV_MAX_EOJEOL, kind="receive")
            bad_b = area_piece_why(b, persona_name, [answer], max_eojeol=SHORT_MAX_EOJEOL, kind="bridge")
            if not bad_r:
                recv, meta["receive"] = r, "llm"
            if not bad_b:
                bridge, meta["bridge"] = b, "llm"
            if not bad_r and not bad_b:
                how = "llm_retry" if attempt else "llm"
                break
            if trace is not None:
                trace.append(["coach_s1:open", f"{bad_r or '-'}/{bad_b or '-'}", f"{r} | {b}"[:240]])
            how = f"fallback:{bad_r or '-'}/{bad_b or '-'}"
            note = " ".join(dict.fromkeys(NOTES.get(x) or C.RETRY_NOTES.get(x, "") for x in (bad_r, bad_b) if x))
    elif skip:
        how = skip
    return assemble_area_open(receive=recv, chapter=chapter, sub_names=sub_names, bridge=bridge, anchor=anchor, persona_name=persona_name), how


def area_piece_why(text: str, persona_name: str | None, leader_texts: list[str], *, max_eojeol: int, kind: str) -> str | None:
    """영역 시작·마무리의 평서문 토막 확인 — 걸린 까닭 | None. kind 'receive'(정의 답 호응) | 'bridge' | 'thanks' | 'direction' | 'short'."""
    if not text or not _one_statement(text, max_eojeol):
        return {"receive": "receive_shape", "bridge": "bridge_shape", "thanks": "thanks_shape", "direction": "direction_shape"}.get(kind, "receive_shape")
    why = _text_why(text, persona_name, leader_texts, need_q=False)
    if why:
        return why
    if kind == "receive" and _CORRECT_RE.search(text):
        return "correct"
    if kind != "thanks" and C.receive_eval(text):
        return "eval"
    return None


# ── 영역 마무리 ───────────────────────────────────────────────────────────────────────────────────────────
FINAL_NOTICE = {"formal": "하나만 가볍게 더 여쭙겠습니다.", "polite": "하나만 가볍게 더 여쭤볼게요."}
FINAL_THANKS_FALLBACK = {"formal": "이 영역의 이야기, 잘 들었습니다.", "polite": "이 영역의 이야기, 잘 들었어요."}
FINAL_RECV_FALLBACK = {"formal": "말씀 잘 들었습니다.", "polite": "말씀 잘 들었어요."}
NEXT_AREA_LINE = {"formal": "이어서 '{next}'{ro} 넘어가겠습니다.", "polite": "이어서 '{next}'{ro} 넘어갈게요."}


def next_area_line(next_name: str, persona_name: str | None) -> str:
    ch = (next_name or "")[-1:]
    jong = (ord(ch) - 0xAC00) % 28 if ch and "가" <= ch <= "힣" else 0
    return NEXT_AREA_LINE[_reg(persona_name)].format(next=next_name, ro=("으로" if jong not in (0, 8) else "로"))


def weak_levels(chapter: str, sub_name: str) -> str:
    """그 하위역량의 Lv.2·Lv.3 서술(코치만 보는 자료)."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    ind = next((v for v in ((COMPETENCY_FRAMEWORK.get(chapter) or {}).get("indicators") or {}).values() if v.get("name") == sub_name), None)
    lv = (ind or {}).get("levels") or {}
    rows = []
    for k in (2, 3):
        d = lv.get(k) if k in lv else lv.get(str(k))
        d = d.get("description") if isinstance(d, dict) else d
        if d:
            rows.append(f"  Lv.{k}: {d}")
    return "\n".join(rows)


def must_ask_cue(chapter: str, sub_name: str) -> str:
    """(P24-4 2) 그 하위역량에서 확인할 리더의 행동 — SUBCOMPETENCY_MUST_ASK 의 '행동:' 항목(코치만 보는 자료)."""
    from diag_project.data.competencies import SUBCOMPETENCY_MUST_ASK, find_sub_key_by_name
    key = find_sub_key_by_name(chapter, sub_name) if (chapter and sub_name) else None
    return next((c.split(":", 1)[1].strip() for c in (SUBCOMPETENCY_MUST_ASK.get(key or "") or []) if c.startswith("행동")), "")


# (P24-4 2) '하나만 더' 질문이 앞에서 들은 일의 같은 대목을 되묻는 꼴 — 앞 이야기를 가리키는 말, 더 자세히·조금 더 말해 달라는 말
_FINAL_REASK_RE = re.compile(
    r"(?:아까|앞서|앞에서|방금|이미)\s*(?:말씀|이야기|얘기|들려|나온|나눈|언급)"
    r"|(?:말씀하신|말씀해\s*주신|말씀하셨던|들려주신|들려주셨던|이야기하신|얘기하신|언급하신)"
    r"|(?:조금|좀)\s*더\s*(?:자세히|구체적으로|말씀해|들려주|이야기해|얘기해|풀어\s*주|설명해\s*주)"
    r"|더\s*(?:자세히|구체적으로)\s*(?:말씀해|들려주|이야기해|얘기해|풀어\s*주|설명해\s*주)"
    r"|다시\s*(?:한\s*번\s*)?(?:말씀해|들려|이야기해|얘기해|설명해)\s*주")


async def render_final_ask(llm, *, chapter: str, sub_name: str, convo: list[tuple[str, str]], fallback_q: str, asked_qs: list[str] | None,
                           sub_names: list[str], persona_name: str | None, trace: list | None = None, meta: dict | None = None,
                           heard: list[tuple[str, str]] | None = None) -> tuple[str, str]:
    """(영역 마무리 턴, 기록). [잘 들었다는 말] + [공통된 방향 한 문장] + [고정 문구 + 질문]. 떨어진 토막은 고정 문장·사전 질문으로 바꾼다(방향 문장은 뺀다).
    (P24-4 2) 질문은 그 하위역량 기준에서 아직 드러나지 않은 행동을 묻는다 — 앞에서 이미 물어 답을 들은 것, 앞 이야기의 같은 대목을 되묻는 꼴은 쓰지 않는다.
    heard = 이 하위역량으로 이미 묻고 답을 들은 대화(있을 때만 입력에 넣는다)."""
    meta = meta if meta is not None else {}
    reg = _reg(persona_name)
    thanks, direction, q, how = FINAL_THANKS_FALLBACK[reg], "", (fallback_q or "").strip(), "fallback"
    skip = _usable(llm)
    leader_texts = [t for r, t in (convo or []) if r == "user"]
    if not skip and convo:
        system = _system(persona_name)
        lv = weak_levels(chapter, sub_name)
        cue = must_ask_cue(chapter, sub_name)
        note = None
        for attempt in (0, 1):
            user = (
                f"[이 영역에서 지금까지의 대화]\n{_convo(convo)}\n\n[이번 턴] 영역을 마무리하는 턴. 세 토막을 쓴다.\n"
                "- thanks: 이 영역의 이야기를 잘 들었다는 말 한 문장.\n"
                "- direction: 들은 이야기들에 공통으로 흐르는 방향을 한 문장으로. 스무 어절 이하. 사례를 하나씩 다시 늘어놓지 않는다. 값을 매기지 않는다.\n"
                "- question: 하나만 가볍게 더 묻는 질문. [더 확인할 것]에 견주어, 지금까지의 대화에서 아직 드러나지 않은 리더 본인의 행동을 묻는다. 물음은 하나.\n"
                "  · 앞에서 이미 물어 답을 들은 것은 다시 묻지 않는다. 앞에서 들은 일을 가리키며 그 대목을 더 말해 달라고 되묻지 않는다.\n"
                "  · 리더가 새로 떠올려 답할 수 있게, 앞의 이야기를 가리키는 말 없이 묻는다.\n"
                "(이 질문 앞에는 하나만 가볍게 더 묻겠다는 정해진 말이 들어간다 — 쓰지 않는다.)\n\n"
                f"[더 확인할 것 — 코치만 보는 자료, 이름은 말하지 않는다]\n"
                + (f"  확인할 행동: {cue}\n" if cue else "") + f"{lv or sub_name}\n\n"
                + ("[이 주제로 이미 묻고 답을 들은 대화 — 여기서 물은 것은 다시 묻지 않는다]\n" + _convo(heard) + "\n\n" if heard else "")
                + ("[이미 물은 질문]\n" + "\n".join(f"- {x}" for x in asked_qs) + "\n\n" if asked_qs else "")
                + (f"[다시 쓰기] {note}\n\n" if note else "")
                + '출력: {"thanks": "…", "direction": "…", "question": "…"}'
            )
            try:
                o = await _call(llm, system, user, "coach_s1_final")
            except Exception as e:  # noqa: BLE001
                logger.warning("coach s1 final ask failed: %s", e)
                how = "fallback:error"
                continue
            t = C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("thanks", "")))
            d = C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("direction", "")))
            qq = (o.get("question") or "").strip()
            bad = {
                "thanks": area_piece_why(t, persona_name, leader_texts, max_eojeol=SHORT_MAX_EOJEOL, kind="thanks"),
                "direction": area_piece_why(d, persona_name, leader_texts, max_eojeol=DIRECTION_MAX_EOJEOL, kind="direction"),
                "question": final_question_why(qq, persona_name, leader_texts, sub_names),
            }
            if not bad["thanks"]:
                thanks, meta["thanks"] = t, "llm"
            if not bad["direction"]:
                direction, meta["direction"] = d, "llm"
            if not bad["question"]:
                q, meta["question"] = qq, "llm"
            if not any(bad.values()):
                how = "llm_retry" if attempt else "llm"
                break
            if trace is not None:
                trace.append(["coach_s1:final", "/".join(f"{k}:{v}" for k, v in bad.items() if v), f"{t} | {d} | {qq}"[:300]])
            how = "fallback:" + "/".join(f"{k}:{v}" for k, v in bad.items() if v)
            note = " ".join(dict.fromkeys(NOTES.get(x) or C.RETRY_NOTES.get(x, "") for x in bad.values() if x))
    elif skip:
        how = skip
    head = " ".join(x for x in (thanks, direction) if x)
    return f"{head}\n\n{FINAL_NOTICE[reg]} {q}".strip(), how


def final_question_why(q: str, persona_name: str | None, leader_texts: list[str], sub_names: list[str]) -> str | None:
    qs = [x for x in _sents(q) if is_question(x)]
    if not qs:
        return "no_question"
    if len(qs) > 1 or len(_sents(q)) > 1:
        return "two_q"
    why = _text_why(q, persona_name, leader_texts, need_q=True)
    if why:
        return why
    if any(n and n in q for n in (sub_names or [])):
        return "sub_name"
    return "reask" if _FINAL_REASK_RE.search(q) else None      # (P24-4 2) 앞 이야기의 같은 대목을 되묻는 꼴


async def render_area_close(llm, *, convo: list[tuple[str, str]], persona_name: str | None, last: bool = False, trace: list | None = None,
                            meta: dict | None = None) -> tuple[str, str]:
    """(2026-12-09 P24-4 1) 질문 없이 닫는 영역 마무리 — ([잘 들었다는 말] + [공통된 방향 한 문장], 기록). 뒤에 다음 영역 안내(마지막 영역은 종료 문구)가 붙는다(호출자).
    영역이 '하나만 더'를 거치지 않고 닫힐 때 종전의 긴 요약(사례를 하나씩 되짚는 2~3문장) 대신 쓴다. 떨어진 토막: 잘 들었다는 말은 고정 문장, 방향 문장은 뺀다.
    last — 마지막 영역(뒤에 감사 인사로 시작하는 종료 문구가 붙는다): 감사 인사를 쓰지 않는다."""
    meta = meta if meta is not None else {}
    reg = _reg(persona_name)
    thanks, direction, how = FINAL_THANKS_FALLBACK[reg], "", "fallback"
    skip = _usable(llm)
    leader_texts = [t for r, t in (convo or []) if r == "user"]
    if not skip and convo:
        system = _system(persona_name)
        note = None
        for attempt in (0, 1):
            user = (
                f"[이 영역에서 지금까지의 대화]\n{_convo(convo)}\n\n[이번 턴] 영역을 마무리하는 턴. 두 토막을 쓴다.\n"
                "- thanks: 이 영역의 이야기를 잘 들었다는 말 한 문장."
                + (" 감사 인사는 쓰지 않는다(뒤에 정해진 끝 인사가 붙는다).\n" if last else "\n")
                + "- direction: 들은 이야기들에 공통으로 흐르는 방향을 한 문장으로. 스무 어절 이하. 사례를 하나씩 다시 늘어놓지 않는다. 값을 매기지 않는다.\n"
                "(뒤에는 다음으로 넘어간다는 정해진 안내가 붙는다 — 질문이나 안내는 쓰지 않는다.)\n\n"
                + (f"[다시 쓰기] {note}\n\n" if note else "")
                + '출력: {"thanks": "…", "direction": "…"}'
            )
            try:
                o = await _call(llm, system, user, "coach_s1_close", max_tokens=300)
            except Exception as e:  # noqa: BLE001
                logger.warning("coach s1 area close failed: %s", e)
                how = "fallback:error"
                continue
            t = C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("thanks", "")))
            d = C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("direction", "")))
            bad = {
                "thanks": area_piece_why(t, persona_name, leader_texts, max_eojeol=SHORT_MAX_EOJEOL, kind="thanks")
                or ("thanks_word" if (last and _THANKS_WORD_RE.search(t)) else None),
                "direction": area_piece_why(d, persona_name, leader_texts, max_eojeol=DIRECTION_MAX_EOJEOL, kind="direction"),
            }
            if not bad["thanks"]:
                thanks, meta["thanks"] = t, "llm"
            if not bad["direction"]:
                direction, meta["direction"] = d, "llm"
            if not any(bad.values()):
                how = "llm_retry" if attempt else "llm"
                break
            if trace is not None:
                trace.append(["coach_s1:close", "/".join(f"{k}:{v}" for k, v in bad.items() if v), f"{t} | {d}"[:300]])
            how = "fallback:" + "/".join(f"{k}:{v}" for k, v in bad.items() if v)
            note = " ".join(dict.fromkeys(NOTES.get(x) or C.RETRY_NOTES.get(x, "") for x in bad.values() if x))
    elif skip:
        how = skip
    return " ".join(x for x in (thanks, direction) if x), how


async def render_final_receive(llm, *, question: str, answer: str, persona_name: str | None, trace: list | None = None,
                               last: bool = False) -> tuple[str, str]:
    """(그 답을 받는 한 문장, 기록) — 떨어지면 고정 문장. 뒤에 다음 영역 안내가 붙는다(호출자).
    last — (P24-4 6) 마지막 영역: 뒤에 감사 인사로 시작하는 종료 문구가 붙으므로 감사 인사를 쓰지 않는다(끝 인사에서 감사 인사가 이어 두 번 나오지 않게)."""
    reg = _reg(persona_name)
    skip = _usable(llm)
    if skip or not (answer or "").strip():
        return FINAL_RECV_FALLBACK[reg], skip or "fallback:empty"
    system = _system(persona_name).replace("출력은 지정한 JSON 객체 하나뿐이다. 다른 글을 붙이지 않는다.", "코치가 할 말만 쓴다. 설명·따옴표·괄호를 붙이지 않는다.")
    note, why = None, "empty"
    for attempt in (0, 1):
        user = (f"[방금의 질문과 리더의 답]\n{_convo([('model', question), ('user', answer)])}\n\n"
                "[이번 턴] 영역의 마지막 답을 받는 말 한 문장만 쓴다. 열두 어절 이하. 간추리지 않고 값을 매기지 않는다. 질문이나 안내는 쓰지 않는다"
                "(뒤에 다음으로 넘어간다는 정해진 안내가 붙는다). 리더가 없다고 답했으면 그 답을 그대로 받아들이는 한마디로 쓴다."
                + (" 감사 인사는 쓰지 않는다(뒤에 정해진 끝 인사가 붙는다).\n\n" if last else "\n\n")
                + (f"[다시 쓰기] {note}\n\n" if note else "") + "이제 코치가 할 말을 씁니다.")
        try:
            out = await llm._generate_with_retry(prompt=user, system_instruction=system, max_tokens=120, thinking_budget=0,
                                                 call_type="coach_s1_final_recv", model=C._sonnet_model(), temperature=0.4)
        except Exception as e:  # noqa: BLE001
            logger.warning("coach s1 final receive failed: %s", e)
            return FINAL_RECV_FALLBACK[reg], "fallback:error"
        s = C.fit_register(C.formal_alias(persona_name), _end_mark(C.receive_only(out)))
        why = area_piece_why(s, persona_name, [answer], max_eojeol=SHORT_MAX_EOJEOL, kind="short")
        if not why and (C.recv_other_mind(s) or len(C._chunks(s) & C._chunks(answer)) > C.RECV_COPY_MAX):
            why = "recv_other" if C.recv_other_mind(s) else "recv_copy"
        if not why and last and _THANKS_WORD_RE.search(s):
            why = "thanks_word"
        if not why:
            return s, ("llm_retry" if attempt else "llm")
        if trace is not None:
            trace.append(["coach_s1:final_recv", why, s[:200]])
        note = NOTES.get(why) or C.RETRY_NOTES.get(why)
    return FINAL_RECV_FALLBACK[reg], f"fallback:{why}"
