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
CLOSING_MAX_EOJEOL = 8      # (2026-12-09 P25 A-2) 넘어가는 턴의 한마디는 여덟 어절 이하(종전 열다섯 — 지시문은 열두 어절)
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
    # (2026-12-09 P25 A)
    "self": "코치 자신의 감각이나 감정, 기억을 말했다. 코치에게 무엇이 남았다, 전해졌다, 들렸다, 그려진다는 뜻의 말 없이 쓴다.",
    "closing_long": "closing 이 길었다. 리더가 한 일 한 가지만 집어 여덟 어절 이하로 쓴다.",
    "frame": "receive 가 정해 준 문형을 따르지 않았다. [문형]의 낱말을 그대로 두고 … 자리만 채운다.",
    "quotes": "따옴표로 따온 곳이 둘 이상이었다. 따옴표 인용은 한 군데까지만 쓴다.",
}


def _system(persona_name: str | None, *, closing_gunyo: bool = False) -> str:
    """closing_gunyo — (P25 A-2) 넘어가는 턴: 합쇼체 코치도 끝난 이야기에 건네는 한마디(closing)에 한해 '-군요/-네요'로 맺는다."""
    from diag_project.services.persona_register import register_hint, register_of
    persona_name = C.formal_alias(persona_name)
    formal = register_of(persona_name) == "formal"
    return (
        "당신은 리더십 역량 면접을 진행하는 코치입니다. 마주 앉은 사람의 말을 듣고 있다는 것이 드러나게, 말하듯 자연스럽게 말합니다.\n\n"
        "[공통]\n- 리더가 하지 않은 말을 사실처럼 넣지 않는다.\n- 평가와 칭찬을 하지 않는다. 들은 말의 뜻을 풀이하거나 간추려 되돌려 주지 않는다.\n"
        "- 하위역량 이름과 수준 이름은 말하지 않는다.\n- 출력은 지정한 JSON 객체 하나뿐이다. 다른 글을 붙이지 않는다. 이 안내의 문구를 코치의 말에 옮겨 적지 않는다.\n\n"
        f"[말투] {register_hint(persona_name)}"
        + ((" closing 한마디에 한해 알아차렸다는 끝맺음(-셨군요, -시네요)으로 맺는다. 그 밖의 문장은 합쇼체로 맺는다." if closing_gunyo
            else " 받는 말도 합쇼체로 맺는다(-군요, -네요 같은 끝맺음은 쓰지 않는다).") if formal else "")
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
                  leader_texts: list[str], q_fixed: bool = False) -> list[str]:
    """넘어가는 턴 출력의 결함 목록 — 단단한 것(쓸 수 없음): parse·no_question·two_q·register·leak·fixed·sub_name / 무른 것: 그 밖.
    q_fixed — (P26-12 3) 5점 척도: 여는 질문은 사전 문안 그대로다(코드가 붙였다). 질문 문장은 하위역량 이름·연결 문구·길이 검사에 넣지 않고,
      한마디의 낱말 겹침은 5점 척도 기준(리더의 한 문장을 60% 이상 옮김)으로 본다. 넘기지 않으면 종전 그대로."""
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
    said = " ".join(x for x in (closing, bridge) if x) if q_fixed else whole
    if any(n and n in said for n in (sub_names or [])):
        out.append("sub_name")
    if closing and not _one_statement(closing):
        out.append("closing_shape")
    if bridge and (any(is_question(x) for x in _sents(bridge)) or len(_sents(bridge)) > 1):
        out.append("bridge_shape")
    if closing:
        # (P25 A-2) 한마디는 리더 답의 한 가지를 말하듯 받는 꼴 — 어려움·마음을 짐작하는 말은 리더가 어려움을 말한 답에도 붙이지 않는다(strict)
        out.extend(x for x in C.recv_list_issues(_sents(closing)[:1], leader_last, prior_recv, max_eojeol=CLOSING_MAX_EOJEOL, invent=False,
                                                 copy_ratio=(C.RECV_COPY_RATIO_S5 if q_fixed else None)) if x != "recv_many")
        if C.recv_invent(closing, leader_last, strict=True):
            out.append("recv_invent")
    if bridge and C.self_sense(bridge):
        out.append("bridge_self")      # (P25 A-1) 잇는 말에 코치 자신의 감각·감정·기억
    if q_fixed:
        return out
    if C.self_sense(q):
        out.append("self")
    if _LINK_RE.search(q):
        out.append("link")
    if len(whole.split()) > BRIDGE_MAX_EOJEOL:
        out.append("long")
    return out


_BRIDGE_HARD = {"parse", "no_question", "two_q", "register", "leak", "fixed", "sub_name", "empty", "closed_tag", "self"}


_BRIDGE_SHAPES_LINE = ("턴마다 같은 말머리로 시작하지 않는다. 꼴은 여러 가지다 — ‘○○ 이야기가 나온 김에,’ · ‘방향을 조금 틀어 보면,’ · ‘○○와는 결이 다른 일로 가 보면,’ 같은 뼈대를 "
                       "그대로 옮기지 말고 방금 이야기와 다음 물음에 맞는 말로 쓴다.\n")
# (2026-12-11 P26-10 6) 5점 척도 — 뼈대 보기를 그대로 베껴 한 틀로 몰렸다(p269h: '눈을 돌려' 6 · '물러나' 3 · '쪽으로 가/옮겨' 7). 보기 없이 원칙만 주고,
#   이미 다 쓴 틀은 입력의 [bridge 에 쓰지 않을 말]로 넘긴다. 방금 이야기를 가리킬 때는 리더가 쓴 낱말로(코치가 새 이름을 붙이지 않는다 — 기준 낱말이 여기서 나왔다).
_BRIDGE_SHAPES_LINE_S5 = ("턴마다 같은 말머리, 같은 틀로 쓰지 않는다. 정해 둔 꼴은 없다 — 방금 이야기와 다음 물음에 맞는 말로 그때마다 새로 쓴다. "
                          "방금 이야기를 가리킬 때는 리더가 쓴 낱말로 가리키고, 코치가 그 일에 새 이름을 붙이지 않는다. "
                          "입력에 [bridge 에 쓰지 않을 말]이 있으면 그 말이 든 틀로 쓰지 않는다. 마땅한 말이 없으면 bridge 는 빈 문자열로 둔다.\n")


# (2026-12-11 P26-11 7·8) 5점 척도의 넘김말 지시 — 종전 줄의 '까닭이나 결을 한마디로 잇는다'에서 '결' 꼴이 나왔다(p2610: 결을 바꿔 · 결이 다르게 · 다른 결).
#   그 낱말을 빼고, 넘김말은 무엇을 하겠다고 알리는 문장이 아니라 짧은 구절 하나로 쓰게 한다(p2610 다시 쓴 8턴 가운데 6턴이 다 쓴 틀 — 대부분 '…쪽으로 가 보겠습니다').
# (2026-12-11 P26-12 3) 넘김말을 여는 질문의 앞 절로 붙이지 않는다 — p2611: P26-11 의 '짧은 구절' 지시로 넘김말이 질문 앞 절이 되어 여는 질문 넷이 67~83자였고,
#   들은 것을 정산하는 넘김말('…얘기까지 들었으니, 이제 … 넘어가 보겠습니다')과 뜻이 통하지 않는 넘김말('…궁금해서입니다')이 하나씩 나갔다.
#   ① 여는 질문은 사전 문안 그대로 한 문장 — 모델이 쓰지 않고 코드가 [다음에 물을 것]을 그대로 붙인다(출력은 closing 과 bridge 둘)
#   ② 넘김말은 마침표로 맺은 짧은 한 문장으로 따로 — 다음 물음이 무엇에 관한 것인지만. 들은 것을 정리하거나 세지 않고, 왜 묻는지를 풀이하지 않는다
#   ③ 한마디(closing)에도 주어·1인칭·얹은 사동 지시와 검사(coach_v2.recv_first · recv_caus · recv_subj)
_BRIDGE_HEAD_OLD = "[이번 턴] 한 이야기를 끝내고 다음 화제로 넘어가는 턴. 세 토막을 쓴다.\n"
_BRIDGE_HEAD_S5 = ("[이번 턴] 한 이야기를 끝내고 다음 화제로 넘어가는 턴. 두 토막(closing, bridge)을 쓴다. "
                   "여는 질문은 코치가 따로 쓰지 않는다 — [다음에 물을 것]이 이 턴의 끝에 그대로 붙는다.\n")
_BRIDGE_B_OLD = "- bridge: 다음 화제로 잇는 말. 한 문장 또는 한 구절. 다른 일을 묻겠다는 식의 정해진 말로 때우지 않는다 — "
_BRIDGE_B_S5 = ("- closing 은 주어를 바꾸지 않는다 — 팀원이나 상대가 한 일을 리더가 한 일처럼 받지 않는다. 리더가 그렇게 말하지 않았는데 남에게 시켰다거나 "
                "하게 했다는 꼴로 받지 않는다. 리더가 자신을 가리킨 말을 그대로 옮기지 않는다.\n"
                # (P26-13 1·2) 그 일을 한 사람이 리더가 아니면 그 주어 그대로, 높임 없이 — 확신할 수 없으면 일이 주어인 꼴. 리더를 규정하지 않는다
                "- 리더의 마지막 답에서 그 일을 한 사람이 리더가 아니면(팀원, 팀원들, 다른 팀, 다른 부서) closing 은 그 사람을 주어로 두고 높임 없이 맺는다. "
                "리더가 하지 않은 일을 리더가 직접 했다고 받지 않는다. 누가 했는지 분명하지 않으면 누가 했는지를 밝히지 않고, 그 일이 주어인 꼴로 맺는다. "
                "높임 '-시-'는 리더가 한 일에만 붙인다 — 사물이나 방식, 팀, 팀원이 주어인 말에는 붙이지 않는다. "
                "리더가 어떤 사람인지, 어떤 팀인지를 규정하는 말로 맺지 않는다.\n"
                "- bridge: 다음 화제로 잇는 말. 마침표로 맺은 짧은 한 문장(열 어절 이하)으로 따로 쓴다 — 뒤에 붙을 질문의 앞 절처럼 쉼표로 끝내지 않는다. ")
_BRIDGE_WHY_OLD = "방금 이야기에서 다음 물음으로 넘어가는 까닭이나 결을 한마디로 잇는다. "
# (P26-13 6) 넘김말에 하위역량 이름이나 그에 가까운 말을 쓰지 않는다 — p2612h: "추진력에 관한 일을 여쭙고 싶습니다." · "위임 쪽으로 넘어가겠습니다."
#   ('다음 물음이 무엇에 관한 것인지만 알린다'가 주제의 이름을 부르게 했다 — 어떤 일을 물을지를 일상의 말로 가리키게 바꿨다)
# (2026-12-11 P26-15 1) 넘김말이 다음 여는 질문을 되풀이했다 — p2614l 조직 t13: "다음은 요즘 무언가 바꾸려다 팀에서 반발이 있었던 일입니다." + 같은 질문 ·
#   사람 t11: "이번에는 한번 깨진 신뢰를 다시 쌓으려 하신 일을 여쭙겠습니다." + 같은 질문. 리더가 말하지 않은 것을 깐 넘김말도 여기서 나왔다(조직 t15).
#   종전 지시('다음에 어떤 일을 물을지만 알린다 — [다음에 물을 것]이 묻는 장면을 풀어서 가리킨다')가 질문을 한 번 더 말하게 했다.
#   넘김말은 건너가는 말일 뿐이다 — 다음에 무엇을 물을지는 말하지 않는다(바로 뒤에 그 질문이 그대로 붙는다). 마땅한 말이 없으면 비운다.
_BRIDGE_WHY_S5 = ("방금 이야기에서 다음 물음으로 건너가는 말만 쓴다. 다음에 무엇을 물을지는 bridge 에 말하지 않는다 — [다음에 물을 것]이 바로 뒤에 "
                  "그대로 붙으므로, 그 내용이나 낱말을 미리 옮기지 않는다. 다음 물음의 일을 리더가 이미 한 일처럼 가리키지 않는다. "
                  "역량이나 주제에 이름을 붙여 부르지 않는다. "
                  "방금 이야기에서 무엇을 어디까지 들었는지를 정리하거나 세는 말을 넣지 않는다. 왜 묻는지를 풀이하지 않는다. "
                  # (P26-14 6) 코치가 주어인 꼴 — p2613l: "새로 들여온 도구에 관한 일도 한번 떠올려 보겠습니다."
                  "코치가 무엇을 떠올려 보겠다, 생각해 보겠다는 식으로 코치를 주어로 한 말로 쓰지 않는다. ")
_BRIDGE_Q_OLD = "- question: [다음에 물을 것]의 뜻을 지키되 말을 바꿔 쓴다. 물음은 하나. 앞의 여는 질문들과 같은 문장 틀을 되풀이하지 않는다.\n"
_BRIDGE_Q_S5 = "- 물음은 closing 에도 bridge 에도 넣지 않는다. [다음에 물을 것]의 문장을 옮겨 쓰지 않는다.\n"
_BRIDGE_NEW_OLD = ("- 다음 물음은 방금 이야기와 다른 새 일을 묻는다. bridge 와 question 은 방금 이야기 속의 일이 다음 물음의 일로 이어진 것처럼 사실로 잇지 않는다. "
                   "question 에는 방금 이야기를 가리키는 말을 넣지 않는다.\n")
_BRIDGE_NEW_S5 = "- 다음 물음은 방금 이야기와 다른 새 일을 묻는다. bridge 는 방금 이야기 속의 일이 다음 물음의 일로 이어진 것처럼 사실로 잇지 않는다.\n"
_BRIDGE_LEN_OLD = "- 세 토막을 합쳐 마흔다섯 어절을 넘기지 않는다.\n\n"
_BRIDGE_LEN_S5 = "- 두 토막을 합쳐 스무 어절을 넘기지 않는다.\n\n"
_BRIDGE_OUT_OLD = '출력: {"closing": "…", "bridge": "…", "question": "…"}'
_BRIDGE_OUT_S5 = '출력: {"closing": "…", "bridge": "…"}'
# (2026-12-11 P26-14 1·6) 한마디 — 리더가 하지 않은 일·없다고 한 것·잘 안 된 사실을 되짚지 않는다. 받을 만한 한 일이 없으면 비운다(코드가 짧은 한마디를 넣는다).
#   p2613l: "따로 살핀 적은 없다고 하셨군요." · "방식을 따로 정해 두지 않으셨네요." · "떠오르는 일이 따로 없으시다는 말씀이시네요."
_BRIDGE_NONE_OLD = "리더가 그런 일이 없었다고 답했으면 그 답을 그대로 받아들이는 한마디로 쓴다.\n"
_BRIDGE_NONE_S5 = ("리더가 하지 않은 일, 없다고 한 것, 잘 안 된 것을 문장으로 되짚지 않는다 — 같은 답에서 리더가 실제로 한 일 한 가지를 받는다. "
                   "답에 리더가 한 일이 하나라도 있으면 그것을 받고, 하나도 없을 때만 closing 을 빈 문자열로 둔다. "
                   "이름씨 뒤에 '-이시네요', '-이시군요'를 붙여 맺지 않는다.\n")
_BRIDGE_S5_SWAPS = ((_BRIDGE_HEAD_OLD, _BRIDGE_HEAD_S5), (_BRIDGE_B_OLD, _BRIDGE_B_S5), (_BRIDGE_WHY_OLD, _BRIDGE_WHY_S5), (_BRIDGE_Q_OLD, _BRIDGE_Q_S5),
                    (_BRIDGE_NEW_OLD, _BRIDGE_NEW_S5), (_BRIDGE_LEN_OLD, _BRIDGE_LEN_S5), (_BRIDGE_OUT_OLD, _BRIDGE_OUT_S5),
                    (_BRIDGE_NONE_OLD, _BRIDGE_NONE_S5))
BRIDGE_S5_MAX_EOJEOL = 12      # 넘김말 한 문장의 길이(지시는 열 어절) — 넘으면 한 번 다시 쓰고, 남으면 뗀다
# 다 쓴 틀은 이름이 아니라 실제로 걸리는 말로 알린다(첫 호출부터)
FRAME_WORDS = {
    "눈을 돌리다": "눈을 돌려 · 눈길 · 시선", "물러나다·비켜 서다": "물러나 · 물러서 · 비켜 서 · 떨어져서",
    "…쪽으로 가다·옮기다": "…쪽으로 가/넘어가/옮겨 · …(으)로 가 보면 · …(으)로 넘어가", "…김에": "…김에",
    "결이 다른": "결(결이 다른 · 결을 바꿔 · 다른 결)", "방향을 틀다": "방향을 틀어/바꿔/돌려 · 화제를", "이번에는": "이번에는 · 이번엔",
}


def _bridge_user(case, next_q, prior_opens, prior_recv, note, prior_leads=None, avoid_frames=None) -> str:
    """avoid_frames — (P26-10 6) None 이면 종전 지시문 그대로. 목록(비어 있어도)이면 5점 척도의 지시문."""
    leads = [x for x in (prior_leads or []) if x]
    s5 = avoid_frames is not None
    # (P26-12 3) 5점 척도 — 여는 질문은 모델이 쓰지 않는다. [앞의 여는 질문들]은 넣지 않는다(질문의 틀을 고를 일이 없다)
    text = _bridge_user_base(case, next_q, ([] if s5 else prior_opens), prior_recv, note, leads, avoid_frames, s5)
    if not s5:
        return text
    for old, new in _BRIDGE_S5_SWAPS:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def _bridge_user_base(case, next_q, prior_opens, prior_recv, note, leads, avoid_frames, s5) -> str:
    return (
        f"[방금 끝난 이야기 — 마지막 줄이 리더의 마지막 답]\n{_convo(case)}\n\n"
        "[이번 턴] 한 이야기를 끝내고 다음 화제로 넘어가는 턴. 세 토막을 쓴다.\n"
        # (2026-12-09 P25 A-2) 한마디 — 12/9 실세션 16회가 '…대목이 남습니다 / 잘 전해졌습니다 / 분명하게 들렸습니다' 꼴이었다(코치의 감각을 말하는 꼴).
        #   리더 답의 한 가지를 말하듯 받는 꼴로 쓴다(여덟 어절 이하). 완성 문장 예시는 넣지 않는다(베낀다).
        "- closing: 리더의 마지막 답에서 리더가 한 일 한 가지를 집어, 말하듯 짧게 받는 한마디. 한 문장, 여덟 어절 이하. "
        "리더가 그 일을 했다는 것을 알아차렸다는 끝맺음(-셨군요, -시네요)으로 맺는다. 그 한 가지를 가리키는 낱말만 쓰고, 간추리거나 값을 매기지 않는다. "
        "어려웠겠다거나 부담됐겠다는 짐작을 붙이지 않는다. 코치 자신의 감각이나 감정, 기억을 말하지 않는다 — 코치에게 무엇이 남았다, 전해졌다, 들렸다, "
        "그려진다는 뜻의 말은 쓰지 않는다. 잘 들었다는 식의 정해진 인사말로 때우지 않는다. "
        "리더가 아닌 사람의 속마음을 단정하지 않는다. 리더가 그런 일이 없었다고 답했으면 그 답을 그대로 받아들이는 한마디로 쓴다.\n"
        "- bridge: 다음 화제로 잇는 말. 한 문장 또는 한 구절. 다른 일을 묻겠다는 식의 정해진 말로 때우지 않는다 — "
        "방금 이야기에서 다음 물음으로 넘어가는 까닭이나 결을 한마디로 잇는다. "
        # (2026-12-09 P24-4 6) 잇는 말이 한 틀('이번에는 …')로 몰렸다(p243) — 다른 꼴의 뼈대 셋(빈칸 꼴, 시뮬 입력과 겹치지 않게)과 앞에서 쓴 말머리
        + (_BRIDGE_SHAPES_LINE_S5 if s5 else _BRIDGE_SHAPES_LINE) +
        "- question: [다음에 물을 것]의 뜻을 지키되 말을 바꿔 쓴다. 물음은 하나. 앞의 여는 질문들과 같은 문장 틀을 되풀이하지 않는다.\n"
        "- 다음 물음은 방금 이야기와 다른 새 일을 묻는다. bridge 와 question 은 방금 이야기 속의 일이 다음 물음의 일로 이어진 것처럼 사실로 잇지 않는다. "
        "question 에는 방금 이야기를 가리키는 말을 넣지 않는다.\n"
        "- 세 토막을 합쳐 마흔다섯 어절을 넘기지 않는다.\n\n"
        f"[다음에 물을 것] {next_q}\n\n"
        + ("[앞의 여는 질문들]\n" + "\n".join(f"- {x}" for x in prior_opens[-4:]) + "\n\n" if prior_opens else "")
        + C.recv_avoid_block(prior_recv).replace("[이번 받는 말에 쓰지 않을 꼴", "[closing 에 쓰지 않을 꼴")
        + (f"[앞의 넘어가는 턴이 bridge 를 시작한 말 — 이번에는 다른 말로 시작한다] {', '.join(dict.fromkeys(leads[-4:]))}\n\n" if leads else "")
        + (f"[bridge 에 쓰지 않을 말] {' · '.join(FRAME_WORDS.get(f, f) for f in avoid_frames)}\n\n" if avoid_frames else "")
        + (f"[다시 쓰기] {note}\n\n" if note else "")
        + '출력: {"closing": "…", "bridge": "…", "question": "…"}'
    )


async def render_bridge(llm, *, case: list[tuple[str, str]], next_q: str, persona_name: str | None, coach_said: list[str] | None = None,
                        prior_opens: list[str] | None = None, sub_names: list[str] | None = None, trace: list | None = None,
                        meta: dict | None = None, prior_leads: list[str] | None = None, q_lead: str | None = None,
                        avoid_frames: list[str] | None = None, chapter: str | None = None, n_link: int = 0,
                        prev_link: bool = False, emp_session: list[str] | None = None) -> tuple[str | None, str]:
    """n_link · prev_link — (P29-4 3) 이 영역에서 이미 쓴 이음말의 수 · 바로 앞 넘어가는 턴에 썼는가(5점 척도에서만 쓴다).
    (넘어가는 턴 | None, 기록 'llm' | 'llm_retry' | 'llm_first' | 'stub' | 'miss:<사유>').
    avoid_frames — (P26-10 6) 5점 척도에서 호출자가 넘기는 '이미 다 쓴 넘김말 틀'(frames_to_avoid — 꺼져 있으면 None). None 이 아니면 5점 척도의 검사
      (기준 낱말 · 점검 상태를 드러낸 말 · 깨진 끝맺음 · 다 쓴 틀)도 건다.
    q_lead — (P26-9) 여는 질문 앞에 코드가 붙이는 고정 절(다른 일을 청하는 한 절 — Q_LEADS). 모델은 쓰지 않고, 검사에도 넣지 않는다. 없으면 종전과 같다."""
    meta = meta if meta is not None else {}
    if q_lead:
        meta["q_lead"] = q_lead
    skip = _usable(llm)
    if skip or not case or not (next_q or "").strip():
        return None, skip or "miss:no_material"
    if avoid_frames is not None:
        # (2026-12-14 P28-1) 5점 척도 — 넘어가는 턴은 [마지막 답을 받는 말] + [방금 이야기를 맺고 건너가는 말] + 사전 질문(coach_s5). 아래의 5점 척도 갈래는 더 지나지 않는다.
        from diag_project.services import coach_s5 as _c5
        return await _c5.render_bridge(llm, case=case, next_q=next_q, persona_name=persona_name, coach_said=coach_said, sub_names=sub_names,
                                       trace=trace, meta=meta, q_lead=q_lead, chapter=chapter, n_link=n_link, prev_link=prev_link,
                                       emp_session=emp_session)      # (P31-1 B-6) 같은 공감 표현은 세션에서 한 번(5점 척도에서만 쓰인다)
    leader_texts = [t for r, t in case if r == "user"]
    leader_last = leader_texts[-1] if leader_texts else ""
    prior_recv = C.prior_recvs(coach_said)
    system = _system(persona_name, closing_gunyo=True)
    note, first, why = None, None, "empty"
    _s5 = avoid_frames is not None
    _lack_last = bool(_s5 and C.none_only(leader_last))
    if _s5:
        meta["ack"] = C.pick_ack(persona_name, coach_said)
        if _lack_last:
            meta["ack_why"] = "none"      # (P26-15 3) 짧은 한마디는 한 일이 전혀 없는 답에만 — 한 일이 든 답에 모델이 한마디를 비웠거나 되짚어 뗐으면 붙이지 않는다
    if _s5 and leader_texts and all(C.none_only(t) for t in leader_texts):
        # (2026-12-11 P26-14 6) 사례가 없다고 한 하위역량에서 넘어가는 턴 — 짧은 한마디 뒤 바로 다음 여는 질문. 넘김말을 쓰지 않으므로 모델을 부르지 않는다
        #   (p2613l: "…도 한번 떠올려 보겠습니다" 같은 코치가 주어인 넘김말, 없다는 답을 문장으로 되짚은 한마디가 이 자리에서 나왔다)
        meta["no_case_fixed"] = 1
        return _bridge_finish({"closing": "", "bridge": "", "question": (next_q or "").strip()}, [], meta, leader_texts, next_q, persona_name), "fixed:none"
    for attempt in (0, 1):
        try:
            o = await _call(llm, system, _bridge_user(case, next_q, list(prior_opens or []), prior_recv, note, prior_leads, avoid_frames),
                            "coach_s1_bridge")
        except Exception as e:  # noqa: BLE001
            logger.warning("coach s1 bridge failed: %s", e)
            why = "error"
            continue
        if avoid_frames is not None and o:
            # (P26-12 3) 5점 척도 — 여는 질문은 사전 문안 그대로 한 문장. 모델이 question 을 써 왔어도 쓰지 않는다
            o = {"closing": ("" if _lack_last else str(o.get("closing") or "")), "bridge": str(o.get("bridge") or ""), "question": (next_q or "").strip()}
            #   (P26-14 1) 마지막 답이 없다 류면 모델이 쓴 한마디는 쓰지 않는다 — 짧은 한마디가 들어간다
            if o["bridge"] and _FIXED_RE.search(o["bridge"]):
                # (P26-15 1) 넘김말이 종전의 고정 넘김말('다른 일을 여쭙겠습니다')이다 — 건너가는 말만 쓰게 하면서 이 꼴이 나오기 쉬워졌다.
                #   턴 전체를 다시 쓰게 하지 않고 넘김말만 뗀다(넘김말은 없어도 된다). 한마디에 든 고정 문구는 종전대로 다시 쓰게 한다.
                o["bridge"], o["bridge_cut"] = "", "fixed"
            elif o["bridge"] and (_text_why(f"{o['bridge']} {o['question']}", persona_name, leader_texts, need_q=True) == "leak"
                                  and _text_why(" ".join(x for x in (o["closing"], o["question"]) if x), persona_name, leader_texts, need_q=True) != "leak"):
                # (P26-15 6) 넘김말에만 진행 상태를 알리는 말이 들었다("그 일은 여기까지 듣겠습니다." — 문안 확인 7곳 가운데 2곳의 첫 출력).
                #   종전에는 턴 전체를 다시 쓰게 했다(호출 한 번 더, 또 걸리면 넘어가는 턴을 쓰지 못함). 넘김말만 떼면 되는 일이라 떼고 간다.
                o["bridge"], o["bridge_cut"] = "", "leak"
        if avoid_frames is not None and attempt == 1 and o:
            # (P26-11 1) 마지막 거름 — 다시 쓴 것에도 안쪽 표지(대괄호·번호·끝에 홀로 붙은 숫자)가 남았으면 떼고 본다(첫 번째는 걸어서 다시 쓰게 한다)
            _said_m = list(leader_texts) + [next_q or ""]
            for _k in ("closing", "bridge", "question"):
                if o.get(_k) and C.mark_leak(o[_k], _said_m):
                    o[_k] = C.strip_marks(o[_k])
                    meta["mark_strip"] = 1
        if o.get("closing"):
            o["closing"] = _end_mark(o["closing"])      # (P25 A-2) 한마디는 합쇼체 코치도 '-군요/-네요' 그대로 둔다
        if o.get("bridge"):
            o["bridge"] = C.fit_register(C.formal_alias(persona_name), _join_mark(o["bridge"]))      # (P24-4 6) 구절이면 쉼표로 끝낸다
        issues = bridge_issues(o, leader_last=leader_last, prior_recv=prior_recv, sub_names=list(sub_names or []), persona_name=persona_name,
                               leader_texts=leader_texts, q_fixed=avoid_frames is not None)
        if avoid_frames is not None:
            issues += bridge_issues_s5(o, leader_texts=leader_texts, next_q=next_q, avoid_frames=avoid_frames)      # (P26-10 1·5·6)
            issues = list(dict.fromkeys(issues))
        if issues and trace is not None:
            trace.append(["coach_s1:bridge", "+".join(issues), " ".join(str(o.get(k) or "") for k in ("closing", "bridge", "question"))[:240]])
        hard = [x for x in issues if x in _BRIDGE_HARD]
        if issues and attempt == 0:
            if not hard:
                first = (o, issues)
            note = " ".join(dict.fromkeys(_s5_note(x, o, leader_texts, avoid_frames) or NOTES.get(_NOTE_ALIAS.get(x, x)) or C.RETRY_NOTES.get(x, "")
                                          for x in issues))
            meta["rewrite"] = "+".join(issues)
            why = hard[0] if hard else issues[0]
            continue
        if hard:
            why = hard[0]
            break
        return _bridge_finish(o, issues, meta, leader_texts if avoid_frames is not None else None, next_q, persona_name), ("llm_retry" if attempt else "llm")
    if first:
        return _bridge_finish(first[0], first[1], meta, leader_texts if avoid_frames is not None else None, next_q, persona_name), "llm_first"
    return None, f"miss:{why}"


_NOTE_ALIAS = {"recv_long": "closing_long", "bridge_self": "self", "recv_self": "self"}
# (P25 A-1·2·5) 다시 쓴 뒤에도 남으면 한마디를 떼는 결함 — 값 매김·남의 속마음·꼴 + 코치 자신의 감각·감정·기억 · 어려움을 짐작하는 말 · 부정이 겹친 꼴
_CLOSING_DROP = ("recv_eval", "recv_other", "closing_shape", "recv_self", "recv_invent", "recv_neg")


# (2026-12-11 P26-9) 여는 질문 앞 절 — 같은 영역에서 이미 들은 사례가 그 하위역량의 강한 근거로 잡혀 있을 때만 코드가 붙인다(턴이 늘지 않는다).
#   12/9 실세션에서 지적된 '되풀이 멘트'가 되지 않게 네 가지를 세션 전체에서 차례로 돌려 쓴다. 말투와 무관한 절이라 코치마다 따로 두지 않는다.
Q_LEADS = ("앞에서 들려주신 일 말고,", "이미 말씀하신 일과는 다른 장면으로,", "앞서 나온 이야기 말고 다른 일로,", "지금까지 들려주신 일 외에,")
Q_LEAD_AREA_MAX = 2      # 영역당 두 번까지


def q_lead(n: int) -> str:
    """n — 이 세션에서 앞 절을 이미 쓴 횟수. 그다음 차례의 절."""
    return Q_LEADS[int(n) % len(Q_LEADS)]


def with_lead(lead: str | None, question: str | None) -> str:
    """질문 앞에 절을 붙인다 — 절이 없으면 질문 그대로."""
    q = (question or "").strip()
    return f"{lead.strip()} {q}".strip() if (lead or "").strip() and q else q


# (2026-12-18 P30-5 1) '하나만 더'의 앞 절 — 이미 사례를 들은 하위역량을 한 번 더 물을 때 다른 때의 일을 청한다(코드가 붙이는 고정 절 — 모델은 쓰지 않는다).
#   말머리 규칙(P30-1 10 — 직전 두 사례 안에서 같은 이야기를 다시 썼을 때만)의 예외다. 사례를 듣지 못한 하위역량에는 붙이지 않는다.
#   그 하위역량의 사례가 바로 앞의 사례면 '방금', 그보다 앞의 사례면 '앞에서'. 말투와 무관한 절이라 코치마다 따로 두지 않는다.
FINAL_LEADS = {"recent": "방금 들려주신 일 말고 다른 때에,", "earlier": "앞에서 들려주신 일 말고 다른 때에,"}
# (2026-12-22 P31-1 B-5) 문안에 '최근에 · 근래에'가 있으면 '다른 때에'를 뺀다 — "…말고 다른 때에, …신 일, 최근에 있으셨습니까"는 때를 두 번 말한다
FINAL_LEADS_SHORT = {"recent": "방금 들려주신 일 말고,", "earlier": "앞에서 들려주신 일 말고,"}
_WHEN_IN_Q_RE = re.compile(r"최근에|근래에")


def final_lead(kind: str | None, question: str | None = None) -> str:
    """'하나만 더'의 앞 절 — kind 는 사례 원장의 final_lead(recent | earlier). 표시가 없으면 빈 문자열.
    question — (P31-1 B-5) 뒤에 붙을 문안. 문안에 때를 가리키는 말('최근에 · 근래에')이 있으면 짧은 절을 쓴다(5점 척도의 호출자만 넘긴다)."""
    rows = FINAL_LEADS_SHORT if (question and _WHEN_IN_Q_RE.search(question)) else FINAL_LEADS
    return rows.get(str(kind or ""), "")


# ── (2026-12-11 P26-10 6) 넘김말의 틀 — 같은 틀은 영역당 한 번, 세션 두 번까지(5점 척도) ─────────────────────────────────────────
BRIDGE_FRAMES: tuple[tuple[str, "re.Pattern"], ...] = (
    ("눈을 돌리다", re.compile(r"눈(?:을|길을)?\s*돌|시선을")),
    ("물러나다·비켜 서다", re.compile(r"물러나|물러서|비켜\s*서|떨어져서")),
    ("…쪽으로 가다·옮기다", re.compile(r"(?:쪽|편)으로\s*(?:가|넘어가|옮겨|옮기|건너가|나가|들어가)|(?:로|으로)\s*(?:가|넘어가|옮겨|건너가)\s*(?:보|서)")),
    ("…김에", re.compile(r"김에")),
    # (P26-11 7) '결' 꼴 전반 — 결을 바꿔 · 결이 다르게 · 다른 결 · 또 다른 결이니('해결이'·'결과'·'결정'·'연결'은 아니다)
    ("결이 다른", re.compile(r"(?<![가-힣])결(?:이|을|은|로|도|입니다|[\s,.]|$)")),
    ("방향을 틀다", re.compile(r"방향을\s*(?:조금\s*)?(?:틀|바꿔|바꾸|돌려|돌리)|화제를")),
    ("이번에는", re.compile(r"이번에는|이번엔")),
)
BRIDGE_FRAME_AREA_MAX = 1
BRIDGE_FRAME_SESSION_MAX = 2


def bridge_frames(bridge: str | None) -> list[str]:
    """이 넘김말이 쓴 틀의 이름들."""
    return [name for name, rx in BRIDGE_FRAMES if rx.search(bridge or "")]


def frames_to_avoid(store: dict | None, chapter: str | None, cur: dict | None = None) -> list[str] | None:
    """이번 넘김말에 쓰지 않을 틀 — 이 영역에서 이미 한 번, 또는 이 세션에서 이미 두 번 쓴 것. 5점 척도가 꺼져 있으면 None(종전 지시문·검사 그대로).
    cur — 지금 여는 사례(아직 틀이 적히지 않았다 — 세지 않는다)."""
    if not C.s5_on():
        return None
    area: dict[str, int] = {}
    total: dict[str, int] = {}
    for ch, eps in ((store or {}).get("episodes") or {}).items():
        for e in (eps or []):
            if not isinstance(e, dict) or e is cur:
                continue
            for k in (e.get("bridge_frame") or []):
                total[k] = total.get(k, 0) + 1
                if ch == chapter:
                    area[k] = area.get(k, 0) + 1
    return [name for name, _ in BRIDGE_FRAMES if area.get(name, 0) >= BRIDGE_FRAME_AREA_MAX or total.get(name, 0) >= BRIDGE_FRAME_SESSION_MAX]


# (P26-13 6) 역량·주제의 이름이나 그에 가까운 말 — 하위역량 이름에서 나온 낱말과 그 줄임말. 리더가 이 일에서 쓴 낱말과 다음 질문의 낱말은 세지 않는다
_TOPIC_WORDS = ("비전", "전략적", "변화관리", "변화 관리", "혁신", "목표설정", "목표 설정", "성과지표", "성과 지표", "성과평가", "성과 평가", "성과관리", "문제해결", "문제 해결",
                "실행력", "추진력", "갈등관리", "갈등 관리", "신뢰형성", "신뢰 형성", "팀워크", "협업", "코칭", "피드백", "권한위임", "위임", "동기부여", "동기 부여",
                "공감", "감성지능", "의사소통", "소통", "인재육성", "육성", "업무계획", "조직력", "자원관리", "시간관리", "업무분장", "분장", "업무 개선", "표준화",
                "디지털", "자기인식", "자기 인식", "회복탄력성", "회복탄력", "중심성", "리더십", "역량", "조직관리", "사람관리", "일관리", "자기관리")


# (P26-14 7) 이름으로 가리키는 꼴 — '협업 쪽의 일', '위임에 관한 일'. 그 낱말이 다음 질문에 있어도 건다(p2613l 사람 t18: "팀 사이 협업 쪽의 일을 들어 보겠습니다.")
_TOPIC_FRAME_RE = re.compile("(?:" + "|".join(re.escape(w) for w in sorted(_TOPIC_WORDS, key=len, reverse=True)) + r")\s*(?:쪽|에\s*관한|에\s*대한|관련|분야|영역|측면|부분)")
# (P26-14 6) 코치가 주어인 넘김말 — '…도 한번 떠올려 보겠습니다'
_BRIDGE_COACH_RE = re.compile(r"(?:떠올려|생각해|돌아봐|되짚어|기억해|그려)\s*(?:보겠|볼게|보려|봅니다|볼까)")


def bridge_topic(bridge: str | None, said: list[str] | str | None = None) -> list[str]:
    """넘김말에 든 역량·주제의 이름(또는 그에 가까운 말) — 리더가 이 일에서 쓴 낱말, 다음 질문에 있는 낱말은 뺀다.
    (P26-14 7) 5점 척도 — '○○ 쪽의 일'·'○○에 관한 일'처럼 이름으로 가리키는 꼴은 그 낱말이 다음 질문에 있어도 건다."""
    b = bridge or ""
    heard = re.sub(r"\s+", "", said if isinstance(said, str) else " ".join(said or []))
    out = [w for w in _TOPIC_WORDS if w in b and w.replace(" ", "") not in heard]
    if not out and C.s5_on():
        m = _TOPIC_FRAME_RE.search(b)
        if m:
            out = [m.group(0)]
    return out


def bridge_issues_s5(o: dict, *, leader_texts: list[str], next_q: str, avoid_frames: list[str]) -> list[str]:
    """(P26-10 1·5·6) 5점 척도의 넘어가는 턴에서 다시 쓰게 할 것 — crit_word(끝난 이야기에 건넨 한마디·넘김말에 든 기준 낱말, 질문은 사전 질문에 없는 낱말일 때만) ·
    state_talk(무엇이 확인됐고 남았는지를 드러낸 말) · broken_end(한마디의 깨진 끝맺음) · bridge_frame(이미 다 쓴 틀)."""
    closing, bridge, q = str(o.get("closing") or ""), str(o.get("bridge") or ""), str(o.get("question") or "")
    out: list[str] = []
    if C.crit_words(f"{closing} {bridge}", leader_texts) or C.crit_words(q, list(leader_texts or []) + [next_q or ""]):
        out.append("crit_word")
    if C.state_talk(f"{closing} {bridge}"):
        out.append("state_talk")
    if C.broken_end(f"{closing} {bridge}"):
        out.append("broken_end")
    if any(f in (avoid_frames or []) for f in bridge_frames(bridge)):
        out.append("bridge_frame")
    if any(C.mark_leak(x, list(leader_texts or []) + [next_q or ""]) for x in (closing, bridge) if x):
        out.append("mark")      # (P26-11 1) 마지막 거름 — 대괄호 · '겨냥' · '번호' · 끝에 홀로 붙은 숫자(P26-12: 질문은 사전 문안이라 보지 않는다)
    # (P26-12 2) 한마디에도 1인칭 · 얹은 사동 · 주어 검사
    _last = (leader_texts or [""])[-1]
    if closing and C.recv_first(closing):
        out.append("recv_first")
    if closing and C.recv_caus(closing, _last):
        out.append("recv_caus")
    if closing and C.recv_subj(closing, _last):
        out.append("recv_subj")
    # (P26-12 3) 넘김말 — 마침표로 맺은 짧은 한 문장. 들은 것을 정산하는 말 · 왜 묻는지를 풀이하다 만 말은 쓰지 않는다
    if bridge:
        _b = re.sub(r"[\s,，.!…~]+$", "", bridge)
        if bridge.rstrip().endswith((",", "，")) or not _SENT_END_RE.search(_b):
            out.append("bridge_clause")
        if len(bridge.split()) > BRIDGE_S5_MAX_EOJEOL:
            out.append("bridge_long")
        if bridge_settle(bridge):
            out.append("bridge_settle")
        if _BRIDGE_WHY_END_RE.search(_b):
            out.append("bridge_why")
        if bridge_topic(bridge, list(leader_texts or []) + [next_q or ""]):
            out.append("bridge_topic")      # (P26-13 6) 넘김말에 역량 이름이나 그에 가까운 말
    # (P26-13 1·2·6) 높임 어긋남 · 리더를 규정하는 한마디 · 값 매김 · 하지 않은 일을 '직접'
    if C.hon_other(f"{closing} {bridge}"):
        out.append("hon_other")
    if closing and C.recv_define(closing):
        out.append("recv_define")
    if closing and C.s5_verdict(closing):
        out.append("recv_eval")
    if closing and "recv_subj" not in out and C.recv_direct(closing, _last):
        out.append("recv_subj")
    # (P26-14 1·6·7) 하지 않은 것을 되짚는 한마디 · '명사 + 이시네요' · 코치가 먼저 쓴 '기준'·'방식' · 코치가 주어인 넘김말
    if closing and C.recv_lack(closing) and not C.is_ack(closing):
        out.append("recv_lack")
    if C.noun_hon(f"{closing} {bridge}"):
        out.append("noun_hon")
    if C.first_words(f"{closing} {bridge}", list(leader_texts or []) + [next_q or ""]):
        out.append("first_word")
    if bridge and _BRIDGE_COACH_RE.search(bridge):
        out.append("bridge_coach")
    return out


# (P26-12 3) 들은 것을 정산하는 말 — '…얘기까지 들었으니', '…는 충분히 들었고', '…이야기는 여기까지 하고'
_BRIDGE_SETTLE_RE = re.compile(
    r"(?:까지|은|는|도|을|를)\s*(?:잘\s*|다\s*|두루\s*|충분히\s*|이미\s*)?(?:들었|살펴봤|살펴보았|짚었|나눴|확인했|봤)(?:으니|으므로|고|는데|습니다|네요|군요|어요)"
    r"|들었으니|여기까지\s*(?:하고|듣고|보고|로\s*하고)|이야기(?:는|를)\s*(?:마쳤|마치고|끝냈|끝내고)|마무리(?:하고|됐으니|했으니|되었으니)")
# 왜 묻는지를 풀이하다 만 말 — 까닭 꼴로 끝난 문장('…궁금해서입니다', '…때문입니다')
_BRIDGE_WHY_END_RE = re.compile(r"(?:해서|어서|아서|라서|려고|때문|까닭|이유)(?:입니다|이에요|예요|인데요|이지요|이죠)$|궁금(?:합니다|해요|했습니다|해졌습니다)$")


def bridge_settle(bridge: str | None) -> bool:
    return bool(_BRIDGE_SETTLE_RE.search(bridge or ""))


def _s5_note(issue: str, o: dict, leader_texts: list[str], avoid_frames: list[str] | None) -> str:
    if avoid_frames is None:
        return ""
    if issue == "bridge_frame":
        return (f"bridge 가 이미 쓴 틀({' · '.join(FRAME_WORDS.get(f, f) for f in bridge_frames(o.get('bridge')) if f in avoid_frames)})로 쓰였다. "
                "그 말 없이 짧은 구절로 잇거나 bridge 를 비운다.")
    if issue in _S5_BRIDGE_NOTES:
        return _S5_BRIDGE_NOTES[issue]
    if issue == "recv_copy":
        return "closing 이 리더의 문장을 거의 그대로 옮겼다. 그 가운데 리더가 한 일 한 가지만 짧게 받는다."
    if issue in C.S5_NOTES:
        return C.s5_note(issue, " ".join(str(o.get(k) or "") for k in ("closing", "bridge")), leader_texts)
    return ""


_S5_BRIDGE_NOTES = {
    "bridge_clause": "bridge 가 맺지 않은 구절이었다. 마침표로 맺은 짧은 한 문장으로 쓰거나 bridge 를 비운다.",
    "bridge_long": "bridge 가 길었다. 열 어절 이하의 한 문장으로 쓴다.",
    "bridge_settle": "bridge 가 방금 이야기에서 무엇을 어디까지 들었는지를 정리했다. 그런 말 없이, 다음으로 건너가는 짧은 한 문장으로 쓰거나 bridge 를 비운다.",
    "bridge_why": "bridge 가 왜 묻는지를 풀이하다 끝났다. 까닭을 대지 말고, 다음으로 건너가는 짧은 한 문장으로 쓰거나 bridge 를 비운다.",
    "recv_subj": ("closing 이 팀원이나 상대가 한 일을 리더가 한 일처럼 받았다. 그 일을 한 사람을 주어로 두고 높임 없이 맺거나, "
                  "누가 했는지를 밝히지 않고 그 일이 주어인 꼴로 맺는다."),
    # (P26-13)
    "hon_other": "closing 이나 bridge 가 리더가 아닌 것(사물이나 방식, 팀, 팀원)이 주어인 말에 높임을 붙였다. 높임은 리더가 한 일에만 붙인다.",
    "recv_define": "closing 이 리더가 어떤 사람인지, 어떤 팀인지를 규정했다. 규정하지 않고 리더가 한 일 한 가지를 받는다.",
    "recv_eval": "closing 이 값을 매겼다. 평가하지 않고 리더가 한 일 한 가지를 그대로 받는다.",
    "bridge_topic": ("bridge 가 다음 물음을 역량이나 주제의 이름으로 불렀다. 이름으로 부르지 않는다 — 다음에 무엇을 물을지는 말하지 않고, "
                     "다음으로 건너가는 짧은 한 문장으로 쓰거나 bridge 를 비운다."),
    "recv_first": "closing 이 리더가 자신을 가리킨 말을 그대로 옮겼다. 그 말 없이 리더가 한 일 한 가지를 받는다.",
    "recv_caus": "closing 이 리더가 말하지 않은 사실(남에게 시켰다, 하게 했다)을 얹었다. 리더가 말한 그대로만 받는다.",
    # (P26-14)
    "recv_lack": ("closing 이 리더가 하지 않은 일이나 없다고 한 것, 잘 안 된 것을 되짚었다. 그것은 받지 않는다 — 같은 답에서 리더가 실제로 한 일 "
                  "한 가지를 받거나, 받을 것이 없으면 closing 을 빈 문자열로 둔다."),
    "noun_hon": "closing 이나 bridge 에 이름씨 뒤에 '-이시네요', '-이시군요'를 붙인 꼴이 있었다. 리더가 한 일을 풀이말로 받아 -셨군요, -시네요로 맺는다.",
    "first_word": "closing 이나 bridge 에 리더가 이 일에서 쓰지 않은 낱말(기준, 방식)이 있었다. 그 낱말 없이 리더가 쓴 말로 쓴다.",
    "bridge_coach": "bridge 가 코치가 무엇을 떠올려 보겠다는 식으로 코치를 주어로 한 말이었다. 다음으로 건너가는 짧은 한 문장으로 쓰거나 bridge 를 비운다.",
}


# (2026-12-11 P26-13 6) 앞 절이 붙어 60자를 넘는 여는 질문 — 앞 절을 질문 앞에 붙이지 않고 넘김말 자리의 한 문장으로 옮긴다(p2612h: 앞 절이 붙은 여는 질문이 60자를 넘었다).
#   넘김말(모델이 쓴 것)은 그 문장으로 바뀐다. 60자 안이면 종전대로 질문 앞에 붙인다.
Q_LEAD_SENTENCES = {
    "formal": ("앞에서 들려주신 일 말고 다른 일을 하나 듣고 싶습니다.", "이미 말씀하신 일과는 다른 장면을 듣고 싶습니다.",
               "앞서 나온 이야기 말고 다른 일을 듣고 싶습니다.", "지금까지 들려주신 일 외에 다른 일을 듣고 싶습니다."),
    "polite": ("앞에서 들려주신 일 말고 다른 일을 하나 듣고 싶어요.", "이미 말씀하신 일과는 다른 장면을 듣고 싶어요.",
               "앞서 나온 이야기 말고 다른 일을 듣고 싶어요.", "지금까지 들려주신 일 외에 다른 일을 듣고 싶어요."),
}


def lead_sentence(lead: str | None, persona_name: str | None) -> str:
    """앞 절(Q_LEADS)의 문장꼴 — 넘김말 자리에 놓는다. 모르는 절이면 빈 문자열."""
    lead = (lead or "").strip()
    return Q_LEAD_SENTENCES[_reg(persona_name)][Q_LEADS.index(lead)] if lead in Q_LEADS else ""


def lead_moves(lead: str | None, question: str | None) -> bool:
    """(P26-13) 5점 척도에서 앞 절을 붙인 여는 질문이 60자를 넘으면 앞 절을 넘김말 문장으로 옮겼다 — (2026-12-14 P28-1) 60자 제한을 없앴다. 늘 질문 앞에 붙인다.
    꺼진 경로에서는 종전에도 늘 False 였다."""
    return False


def lead_open(lead: str | None, question: str | None, persona_name: str | None) -> str:
    """앞 절과 여는 질문 — 60자 안이면 질문 앞에 붙이고, 넘으면 앞 절의 문장꼴을 질문 앞 문장으로 놓는다(넘어가는 턴을 쓰지 못한 턴의 사전 질문에 쓴다)."""
    if lead_moves(lead, question):
        return f"{lead_sentence(lead, persona_name)} {(question or '').strip()}".strip()
    return with_lead(lead, question)


# (2026-12-11 P26-15 1) 넘김말이 다음 여는 질문을 미리 말했는가 — 내용 낱말(어절의 앞 두 글자로 견준다)의 절반 이상이 여는 질문에 있으면 'repeat'.
#   넘김말이 리더가 한 일을 가리키는 꼴(…하신 일 · …보신 쪽)인데 그 낱말의 절반 이상이 방금 이야기의 리더 답에 없으면 'presup'(리더가 말하지 않은 것을 깔았다 —
#   p2614l 조직 t15: "이제 방식을 직접 바꿔 보신 쪽의 일을 여쭙겠습니다."). 건너가는 말에 흔한 낱말(이번 · 다음 · 다른 · 여쭙 · 이야기 …)은 세지 않는다.
BRIDGE_AHEAD_RATIO = 0.5
_AHEAD_STOP = ("이번", "다음", "이제", "그럼", "그러", "그리", "그런", "그때", "그쪽", "다른", "한번", "최근", "요즘", "근래", "요새", "얼마", "지난", "있", "없",
               "하신", "하는", "하던", "했던", "하셨", "여쭙", "여쭤", "묻", "듣", "들어", "들려", "넘어", "보겠", "가겠", "가보", "이야", "얘기", "말씀", "장면",
               "순간", "경험", "기억", "떠오", "리더", "무엇", "어떻", "어떤", "싶", "주십", "주세", "관한", "대한", "조금", "잠시", "잠깐", "혹시", "방금", "앞서", "앞에")
_AHEAD_BARE_RE = re.compile(r"^(?:일|것|때|쪽|적|분|수|게|건|데|중|편|번|팀|말|그|이|저|한|두|더|또|좀|늘)"
                            r"(?:[은는이가을를의에도만과와로]|으로|에서|에는|에게|과는|와는|이나|입니다|이에요|인가요)?$")
_AHEAD_DEED_RE = re.compile(r"(?:[하보으주두내쓰우르기리치키지드꾸누추세가오이피루히비끄트끼]신|셨던|시던)\s*(?:쪽|일|적|경험|장면|때|순간|이야기|얘기|것)")
_AHEAD_SAID_RE = re.compile(r"(?:말씀하|말씀해\s*주|들려주|이야기하|이야기해\s*주|얘기하|얘기해\s*주|꺼내|전해\s*주|나눠\s*주|답하|답해\s*주)(?:신|셨던|시던)")


def _ahead_keys(text: str | None) -> list[str]:
    out: list[str] = []
    for w in re.findall(r"[가-힣]+", text or ""):
        if len(w) < 2 or _AHEAD_BARE_RE.match(w) or w.startswith(_AHEAD_STOP):
            continue
        if w[:2] not in out:
            out.append(w[:2])
    return out


def bridge_ahead(bridge: str | None, next_q: str | None, leader_texts: list[str] | None = None) -> str | None:
    """넘김말이 다음 여는 질문을 미리 말했으면 'repeat', 리더가 말하지 않은 일을 리더가 한 일처럼 깔았으면 'presup', 아니면 None. 5점 척도에서만 부른다."""
    b = (bridge or "").strip()
    keys = _ahead_keys(b)
    if not keys:
        return None
    q_keys = set(_ahead_keys(next_q))
    if q_keys and sum(1 for k in keys if k in q_keys) / len(keys) >= BRIDGE_AHEAD_RATIO:
        return "repeat"
    m = _AHEAD_DEED_RE.search(_AHEAD_SAID_RE.sub(" ", b))
    if m:
        said = set(_ahead_keys(" ".join(leader_texts or [])))
        head = _ahead_keys(_AHEAD_SAID_RE.sub(" ", b)[:m.end()])
        if head and sum(1 for k in head if k not in said) / len(head) >= BRIDGE_AHEAD_RATIO:
            return "presup"
    return None


def _bridge_finish(o: dict, issues: list[str], meta: dict, s5_leader: list[str] | None = None, next_q: str = "",
                   persona_name: str | None = None) -> str:
    """s5_leader — (P26-10) 5점 척도일 때 방금 끝난 이야기의 리더 답들(None 이면 종전 그대로). 다시 쓴 뒤에도 남은 기준 낱말·점검 상태·깨진 끝맺음은
    그것이 든 토막(한마디·넘김말)을 떼고, 다 쓴 틀로 쓴 넘김말도 뗀다. 질문에 남은 것은 기록 left 에 둔다."""
    closing, bridge, q = o.get("closing", ""), o.get("bridge", ""), o.get("question", "")
    _moved = s5_leader is not None and lead_moves(meta.get("q_lead"), q)      # (P26-13 6) 앞 절을 붙이면 60자를 넘는다 — 넘김말 문장으로 옮긴다
    q = q if _moved else with_lead(meta.get("q_lead"), q)      # (P26-9) 다른 일을 청하는 앞 절 — 없으면 종전 그대로
    left = list(issues or [])
    if s5_leader is not None:
        _hit = lambda t: bool(t) and bool(C.crit_words(t, s5_leader) or C.state_talk(t))      # noqa: E731
        _said = list(s5_leader) + [next_q or ""]
        _subj = [x for x in ("recv_first", "recv_caus", "recv_subj", "recv_define", "recv_lack") if x in left]      # (P26-14) 하지 않은 것을 되짚음      # (P26-12 2) 다시 쓴 뒤에도 남은 1인칭·얹은 사동·주어 어긋남 · (P26-13) 규정 — 한마디를 뗀다
        if "hon_other" in left and closing and C.hon_other(closing):
            _subj.append("hon_other")
        for _nm, _fn in (("noun_hon", C.noun_hon), ("first_word", lambda t: bool(C.first_words(t, _said)))):      # (P26-14 7)
            if _nm in left and closing and _fn(closing):
                _subj.append(_nm)
        if closing and (_hit(closing) or C.broken_end(closing) or C.mark_leak(closing, _said) or _subj):
            meta["closing_drop_s5"] = "+".join(_subj) or 1
            closing = ""
        _bshape = [x for x in ("bridge_clause", "bridge_long", "bridge_settle", "bridge_why", "bridge_topic", "bridge_coach") if x in left]      # (P26-12 3) 남은 넘김말의 꼴·정산·풀이 · (P26-13) 역량 이름 — 넘김말을 뗀다
        if "hon_other" in left and bridge and C.hon_other(bridge):
            _bshape.append("hon_other")
        for _nm, _fn in (("noun_hon", C.noun_hon), ("first_word", lambda t: bool(C.first_words(t, _said)))):      # (P26-14 7)
            if _nm in left and bridge and _fn(bridge):
                _bshape.append(_nm)
        if bridge and (_hit(bridge) or "bridge_frame" in left or C.broken_end(bridge) or C.mark_leak(bridge, _said) or _bshape):
            meta["bridge_drop_s5"] = "+".join(_bshape) or 1
            bridge = ""
        if o.get("bridge_cut"):
            meta["bridge_drop_s5"] = str(o["bridge_cut"])      # (P26-15 1·6) 종전의 고정 넘김말('fixed')이거나 진행 상태를 알리는 말('leak')이라 render_bridge 가 이미 뗐다
        if _moved:
            bridge = lead_sentence(meta.get("q_lead"), persona_name)      # 모델이 쓴 넘김말 자리에 앞 절의 문장꼴
            meta["q_lead_moved"] = 1
        # (P26-15 1) 넘김말이 다음 여는 질문을 미리 말했거나(내용 낱말의 절반 이상이 겹침), 리더가 말하지 않은 일을 리더가 한 일처럼 깔았다 — 넘김말을 뗀다
        if bridge and not _moved:
            _ahead = bridge_ahead(bridge, next_q, s5_leader)
            if _ahead:
                meta["bridge_drop_s5"] = f"bridge_ahead:{_ahead}"
                bridge = ""
        # (P26-14 1 → P26-15 3) 한마디가 비었다 — 리더의 마지막 답이 없다 류일 때만(ack_why 'none') 짧은 한마디. 한 일이 든 답에는 붙이지 않는다
        if not closing and meta.get("ack") and meta.get("ack_why") == "none":
            closing = str(meta["ack"])
            meta["ack_used"] = "none"
        left = [x for x in left if x not in ("recv_first", "recv_caus", "recv_subj", "recv_define", "hon_other", "bridge_clause", "bridge_long", "bridge_settle",
                                             "bridge_why", "bridge_topic", "recv_lack", "noun_hon", "first_word", "bridge_coach")]
        if C.mark_leak(q, _said):
            q = C.strip_marks(q)      # (P26-11 1) 질문에 남은 표지는 뗀다 — 그래도 남으면 기록 left 에 둔다
            meta["mark_strip"] = 1
        left = [x for x in left if x not in ("state_talk", "broken_end", "bridge_frame") and not (x == "mark" and not C.mark_leak(q, _said))
                and not (x == "crit_word" and not C.crit_words(str(o.get("question") or ""), list(s5_leader) + [next_q or ""]))]
        meta["frames"] = bridge_frames(bridge)
        # (P26-12 3) 여는 질문의 길이 — 사전 문안 한 문장(코드가 붙이는 앞 절은 빼고 센다. 앞 절을 넣은 길이는 따로 적는다)
        meta["q_chars"] = len(str(o.get("question") or "").strip())
        meta["q_chars_all"] = len(q.strip())
        if C.q_long(str(o.get("question") or "")):
            meta["q_long"] = 1
    if any(x in left for x in _CLOSING_DROP):
        meta["closing_drop"] = "+".join(x for x in left if x in _CLOSING_DROP)
        closing, left = "", [x for x in left if not x.startswith("recv_") and x != "closing_shape"]
    if "bridge_shape" in left or "bridge_self" in left:
        bridge = ""
        left = [x for x in left if x not in ("bridge_shape", "bridge_self")]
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

# (2026-12-09 P25 A-4) 영역마다 되풀이되는 멘트 — 12/9 실세션: 영역 시작의 호응 다섯 번이 모두 '…하신 대목은 저희가 보는 ○○와 맥이 같습니다',
#   이음말 다섯 번 가운데 세 번이 '이제부터는 리더님이 실제로 겪으신 일을 …', 영역 마무리 다섯 번이 모두 '○○ 이야기를 … 잘 들었습니다' + '하나만 가볍게 더 여쭙겠습니다.'
#   · 호응: 다섯 문형을 영역 순서로 배정한다(모델은 … 자리만 채운다 — 문형을 따르지 않으면 한 번 다시 쓰고, 그래도 아니면 고정 문장). 따옴표 인용은 한 군데까지.
#   · 이음말·영역 마무리의 첫 문장: 모델이 쓰지 않는다 — 영역 순서로 정해 둔 문장을 쓴다. '하나만 더' 문구는 네 가지를 돌려 쓴다.
AREA_RECV_FRAMES = {
    "formal": ["말씀하신 …은(는) 저희가 보는 {name}{wa} 맥이 같습니다.",
               "…(이)라고 하신 부분은 저희 정의와도 맞닿아 있습니다.",
               "저희도 …을(를) {name}의 중심으로 봅니다.",
               "…(이)라는 말씀에 저희도 같은 생각입니다.",
               "말씀을 들으니 저희가 보는 {name}{wa} 방향이 같습니다. 특히 …."],
    "polite": ["말씀하신 …은(는) 저희가 보는 {name}{wa} 맥이 같아요.",
               "…(이)라고 하신 부분은 저희 정의와도 맞닿아 있어요.",
               "저희도 …을(를) {name}의 중심으로 봐요.",
               "…(이)라는 말씀에 저희도 같은 생각이에요.",
               "말씀을 들으니 저희가 보는 {name}{wa} 방향이 같아요. 특히 …."],
}
_AREA_RECV_CHECK = [      # 문형을 따랐는지 — 말투와 상관없이 뼈대만 본다({name} 은 영역 이름으로 바꿔 쓴다)
    r"^말씀하신\s.+(?:은|는)\s저희가 보는 {name}(?:와|과) 맥이 같(?:습니다|아요)\.$",
    r"^.+(?:라고|다고) 하신 (?:부분|대목)은 저희 정의와도 맞닿아 있(?:습니다|어요)\.$",
    r"^저희도\s.+(?:을|를)\s{name}의 중심으로 (?:봅니다|봐요)\.$",
    r"^.+(?:라는|다는) 말씀에 저희도 같은 생각(?:입니다|이에요)\.$",
    r"^말씀을 들으니 저희가 보는 {name}(?:와|과) 방향이 같(?:습니다|아요)\.\s+특히\s.+[.]$",
]
AREA_BRIDGES = {
    "formal": ["이제 그 생각이 실제 일에서는 어땠는지 듣겠습니다.", "여기서부터는 직접 겪으신 장면을 여쭙겠습니다.", "그러면 실제로 있었던 일로 들어가 보겠습니다.",
               "이번에도 경험하신 일부터 차례로 듣겠습니다.", "이 영역 역시 겪으신 일을 따라가며 여쭙겠습니다."],
    "polite": ["이제 그 생각이 실제 일에서는 어땠는지 들어 볼게요.", "여기서부터는 직접 겪으신 장면을 여쭤볼게요.", "그러면 실제로 있었던 일로 들어가 볼게요.",
               "이번에도 경험하신 일부터 차례로 들어 볼게요.", "이 영역 역시 겪으신 일을 따라가며 여쭤볼게요."],
}
_QUOTE_SPAN_RE = re.compile(r"['‘’\"“”]([^'‘’\"“”]{1,60})['‘’\"“”]")


def area_index(chapter: str | None) -> int:
    """영역 순서(0부터) — 역량 틀의 순서. 틀에 없는 영역은 0."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    keys = [k for k in COMPETENCY_FRAMEWORK if k != "supplementary"]
    return keys.index(chapter) if chapter in keys else 0


def _wa(name: str) -> str:
    ch = (name or "")[-1:]
    return "과" if (ch and "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28) else "와"


def area_recv_frame(chapter: str, persona_name: str | None, idx: int | None = None) -> str:
    """이 영역의 호응 문형(… 자리는 모델이 채운다)."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    name = (COMPETENCY_FRAMEWORK.get(chapter) or {}).get("name") or chapter
    frames = AREA_RECV_FRAMES[_reg(persona_name)]
    return frames[(area_index(chapter) if idx is None else idx) % len(frames)].format(name=name, wa=_wa(name))


def area_recv_fits(text: str | None, chapter: str, idx: int | None = None) -> bool:
    """호응 문장이 이 영역의 문형을 따랐는가."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    name = (COMPETENCY_FRAMEWORK.get(chapter) or {}).get("name") or chapter
    i = (area_index(chapter) if idx is None else idx) % len(_AREA_RECV_CHECK)
    return bool(re.match(_AREA_RECV_CHECK[i].replace("{name}", re.escape(name)), re.sub(r"\s+", " ", (text or "").strip())))


def one_quote(text: str | None) -> tuple[str, int]:
    """따옴표 인용은 한 군데까지 — 둘째부터는 따옴표만 뗀다(말은 둔다). (결과, 따옴표를 뗀 곳 수)"""
    n = 0

    def _sub(m: re.Match) -> str:
        nonlocal n
        n += 1
        return m.group(0) if n == 1 else m.group(1)
    out = _QUOTE_SPAN_RE.sub(_sub, text or "")
    return out, max(0, n - 1)


def area_bridge(chapter: str, persona_name: str | None, idx: int | None = None) -> str:
    """이 영역의 이음말(정해 둔 문장 — 영역마다 다르다)."""
    rows = AREA_BRIDGES[_reg(persona_name)]
    return rows[(area_index(chapter) if idx is None else idx) % len(rows)]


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
    """(영역 시작 턴, 기록 'llm' | 'llm_retry' | 'fallback:<사유>' | 'stub' …). 떨어진 토막은 고정 문장으로 바꿔 같은 구조로 낸다.
    (P25 A-4) 호응은 이 영역의 문형(area_recv_frame)에 리더가 쓴 말을 채워 쓴다. 이음말은 모델이 쓰지 않는다(area_bridge)."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    meta = meta if meta is not None else {}
    reg = _reg(persona_name)
    recv, bridge, how = AREA_RECV_FALLBACK[reg], area_bridge(chapter, persona_name), "fallback"
    skip = _usable(llm)
    fw = COMPETENCY_FRAMEWORK.get(chapter) or {}
    name, desc = fw.get("name") or chapter, (fw.get("description") or "").strip().rstrip(".")
    two = area_index(chapter) % len(_AREA_RECV_CHECK) == 4      # 다섯째 문형은 두 문장('… 방향이 같습니다. 특히 ….')
    if not skip and (answer or "").strip():
        system = _system(persona_name)
        frame = area_recv_frame(chapter, persona_name)
        note = None
        for attempt in (0, 1):
            user = (
                f"[영역 정의를 물은 코치의 말과 리더의 답]\n{_convo([('model', ask_text), ('user', answer)])}\n\n"
                f"[우리 정의] {name}: {desc}\n\n"
                "[이번 턴] 영역을 여는 턴. 리더의 정의 답을 받는 말(receive)을 쓴다.\n"
                f"- receive: 아래 [문형]의 낱말을 그대로 두고 … 자리만 채운다. … 자리에는 리더의 정의 가운데 [우리 정의]와 닿는 대목 하나를, "
                "리더가 쓴 말에서 짧게 따와 넣는다(열두 어절 이하). 조사는 앞말에 맞는 것 하나만 쓴다.\n"
                + ("  · 둘째 문장은 '특히'로 시작해 그 대목을 짚는 짧은 한 문장으로 맺는다.\n" if two else "")
                + "  · 따옴표로 따오는 곳은 한 군데까지다. 여러 대목을 따옴표로 늘어놓지 않는다.\n"
                "  · 닿는 대목이 없으면 억지로 잇지 않는다. 그때는 receive 를 빈 문자열로 둔다.\n"
                "  · 리더의 정의가 틀렸다거나 모자라다고 고쳐 주지 않는다. 값을 매기지 않는다. 코치 자신의 감각이나 감정을 말하지 않는다.\n"
                "(receive 뒤에는 정해진 정의 문장과 목록, 이음말, 첫 질문이 들어간다 — 쓰지 않는다.)\n\n"
                f"[문형] {frame}\n\n"
                + (f"[다시 쓰기] {note}\n\n" if note else "")
                + '출력: {"receive": "…"}'
            )
            try:
                o = await _call(llm, system, user, "coach_s1_open", max_tokens=300)
            except Exception as e:  # noqa: BLE001
                logger.warning("coach s1 area open failed: %s", e)
                how = "fallback:error"
                continue
            if "receive" in o and not (o.get("receive") or "").strip():
                how = "fallback:no_touch"      # 닿는 대목이 없다 — 고정 문장으로 받는다
                break
            r, n_q = one_quote(C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("receive", ""))))
            if n_q:
                meta["quotes_cut"] = n_q
            bad_r = area_recv_why(r, persona_name, [answer], chapter)
            if not bad_r:
                recv, meta["receive"] = r, "llm"
                how = "llm_retry" if attempt else "llm"
                break
            if trace is not None:
                trace.append(["coach_s1:open", bad_r, r[:240]])
            how = f"fallback:{bad_r}"
            note = NOTES.get(bad_r) or C.RETRY_NOTES.get(bad_r, "")
    elif skip:
        how = skip
    meta["frame"] = area_index(chapter) % len(_AREA_RECV_CHECK)
    return assemble_area_open(receive=recv, chapter=chapter, sub_names=sub_names, bridge=bridge, anchor=anchor, persona_name=persona_name), how


def area_recv_why(text: str, persona_name: str | None, leader_texts: list[str], chapter: str) -> str | None:
    """(P25 A-4) 영역 시작의 호응 확인 — 걸린 까닭 | None. 문형(frame) · 길이 · 말투·누설 · 고쳐 주는 말 · 값 매김 · 코치 자신의 감각."""
    ss = _sents(text)
    two = area_index(chapter) % len(_AREA_RECV_CHECK) == 4
    if not ss or any(is_question(x) for x in ss) or len(ss) != (2 if two else 1) or len((text or "").split()) > AREA_RECV_MAX_EOJEOL + (8 if two else 0):
        return "receive_shape"
    if not area_recv_fits(text, chapter):
        return "frame"
    why = _text_why(text, persona_name, leader_texts, need_q=False)
    if why:
        return why
    if _CORRECT_RE.search(text):
        return "correct"
    if C.receive_eval(text):
        return "eval"
    return "self" if C.self_sense(text) else None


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
    if C.self_sense(text, recv=(kind == "short")):
        return "self"      # (P25 A-1) 코치 자신의 감각·감정·기억 — 마지막 답을 받는 말(short)은 '…남습니다/전해졌습니다' 끝맺음도 본다
    return None


# ── 영역 마무리 ───────────────────────────────────────────────────────────────────────────────────────────
FINAL_NOTICE = {"formal": "하나만 가볍게 더 여쭙겠습니다.", "polite": "하나만 가볍게 더 여쭤볼게요."}
FINAL_THANKS_FALLBACK = {"formal": "이 영역의 이야기, 잘 들었습니다.", "polite": "이 영역의 이야기, 잘 들었어요."}
# (2026-12-09 P25 A-4) '하나만 더' 문구 — 네 가지를 영역 순서로 돌려 쓴다(첫째가 기존 문구). 마지막 영역에는 '넘어가기 전에'를 쓰지 않는다.
FINAL_NOTICES = {
    "formal": ["하나만 가볍게 더 여쭙겠습니다.", "넘어가기 전에 한 가지만 더 여쭙겠습니다.", "끝으로 하나만 더 듣고 싶습니다.", "마무리하기 전에 하나만 여쭙겠습니다."],
    "polite": ["하나만 가볍게 더 여쭤볼게요.", "넘어가기 전에 한 가지만 더 여쭤볼게요.", "끝으로 하나만 더 듣고 싶어요.", "마무리하기 전에 하나만 여쭤볼게요."],
}
# (P25 A-4) 영역 마무리의 첫 문장 — 영역 순서로 정해 둔 문장(모델이 쓰지 않는다). 답하는 태도('차분히', '하나하나')는 말하지 않는다.
FINAL_THANKS = {
    "formal": ["{name} 이야기, 잘 들었습니다.", "{name}에서 겪으신 일들을 두루 들었습니다.", "{name} 쪽 장면들을 차례로 들었습니다.",
               "{name}에 관한 경험을 여러 가지 들었습니다.", "{name}까지 이야기를 충분히 들었습니다."],
    "polite": ["{name} 이야기, 잘 들었어요.", "{name}에서 겪으신 일들을 두루 들었어요.", "{name} 쪽 장면들을 차례로 들었어요.",
               "{name}에 관한 경험을 여러 가지 들었어요.", "{name}까지 이야기를 충분히 들었어요."],
}


def final_notice(chapter: str | None, persona_name: str | None, *, last: bool = False, idx: int | None = None) -> str:
    rows = FINAL_NOTICES[_reg(persona_name)]
    i = (area_index(chapter) if idx is None else idx) % len(rows)
    return rows[0 if (last and i == 1) else i]


def final_thanks(chapter: str | None, persona_name: str | None, idx: int | None = None) -> str:
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    rows = FINAL_THANKS[_reg(persona_name)]
    name = (COMPETENCY_FRAMEWORK.get(chapter or "") or {}).get("name")
    if not name:
        return FINAL_THANKS_FALLBACK[_reg(persona_name)]
    out = rows[(area_index(chapter) if idx is None else idx) % len(rows)].format(name=name)
    # (P26-13 6) 5점 척도 — '충분히 들었습니다'는 들은 것을 재는 말이다. '잘 들었습니다'로 쓴다
    return out.replace("충분히 들었", "잘 들었") if C.s5_on() else out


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


FINAL_Q_SHORT_LINE = "  · 질문은 한 번 듣고 알아들을 길이의 한 문장으로 쓴다. 쉰 자 안팎으로, 꾸미는 절을 겹치지 않는다.\n"
# (2026-12-11 P26-14 5) '하나만 더'에도 사례 안 턴과 같은 열린 꼴(예·아니오 금지)과 위 단계 먼저 금지 — p2613l: "…직접 해 보신 일이 있습니까" ·
#   "팀원이 자기 목표를 직접 정하게 하신 적이 있습니까"(높은 단계의 행동을 했는지를 확인하는 꼴)
FINAL_Q_OPEN_LINE = ("  · 예·아니오로 답이 끝나는 꼴로 묻지 않는다 — 한 적이 있는지, 해 보았는지를 확인하지 않고 무엇을·어떻게로 답하게 되는 물음으로 맺는다.\n"
                     "  · 특정한 행동을 리더가 했다고 깔거나 했는지를 확인하지 않는다. [더 확인할 것]의 높은 단계에 적힌 행동부터 묻지 않고, "
                     "그 대목에서 리더가 평소 어떻게 하는지를 묻는다. 짐작을 묻지 않는다.\n")
# (P26-14 4) 영역 요약(공통된 방향 한 문장) — 리더가 한 일만으로. 없는 것·하지 않은 것·모자란 것을 말하지 않는다. 한 일이 적으면 요약 없이
_DIRECTION_OLD = ("- direction: 들은 이야기들에 공통으로 흐르는 방향을 한 문장으로. 스무 어절 이하. 사례를 하나씩 다시 늘어놓지 않는다. 값을 매기지 않는다. "
                  "코치 자신의 감각이나 감정을 말하지 않는다.")
DIRECTION_S5 = ("- direction: 들은 이야기들에서 리더가 실제로 한 일에 공통으로 흐르는 방향을 한 문장으로. 열다섯 어절 안팎으로 짧게 쓰고 스무 어절을 넘기지 않는다. "
                "한 일을 차례로 다 잇지 않고 한두 가지로 묶는다. 리더가 한 일만으로 쓴다 — "      # (P28-5 5)
                "없는 것, 하지 않은 것, 모자란 것을 말하지 않고, 정해진 대로 따랐다거나 그때그때였다는 식으로 리더를 낮추어 간추리지 않는다. "
                "리더가 한 일을 말하는 풀이말은 이어지는 것마다 높여 쓴다('-시-'). 팀원이 한 일은 높여도 되고 높이지 않아도 된다. "      # (P28-3 7)
                "사례를 하나씩 다시 늘어놓지 않는다. 값을 매기지 않는다. 코치 자신의 감각이나 감정을 말하지 않는다. "
                "공통된 방향이 뚜렷하지 않으면 리더가 한 일 한두 가지만으로 쓴다. 빈칸으로 두지 않는다.")      # (P28-5 5) 들은 일이 둘 이상이면 요약 없이 끝내지 않는다
DIRECTION_S5_SKIP = "- direction: 빈 문자열로 둔다."
AREA_HEARD_MIN = 2      # 이 영역에서 들은 일이 이보다 적으면 요약 없이 잘 들었다는 말만


def _direction_line(n_heard: int | None) -> str:
    if not C.s5_on():
        return _DIRECTION_OLD
    return DIRECTION_S5_SKIP if (n_heard is not None and n_heard < AREA_HEARD_MIN) else DIRECTION_S5


def _direction_why(d: str, persona_name: str | None, leader_texts: list[str], last: bool = False) -> str | None:
    """요약 문장의 확인 — 5점 척도에서는 빈 문자열을 받아들이고(요약 없이), 부정 서술·리더를 낮추는 서술(direction_low)을 더 본다."""
    if C.s5_on() and not (d or "").strip():
        return None
    why = area_piece_why(d, persona_name, leader_texts, max_eojeol=DIRECTION_MAX_EOJEOL, kind="direction")
    if not why and last and _THANKS_WORD_RE.search(d):
        why = "thanks_word"
    if not why and C.s5_on() and C.direction_low(d):
        why = "direction_low"
    return why


# (2026-12-16 P28-5 5) 영역 요약이 길이를 넘어 통째로 빠지던 것(p284 조직 t20: 22어절 · 21어절) — 5점 척도에서는 첫 문장만 쓰고, 다시 써도 길면 앞 절을 덜어 줄인다
DIRECTION_S5_NOTES = {"direction_shape": "direction 이 길었다. 한두 가지만 남겨 열다섯 어절 안팎의 한 문장으로 줄여 쓴다.",
                      "direction_empty": "direction 이 비어 있었다. 리더가 실제로 한 일 한두 가지로 한 문장을 쓴다."}
_CLAUSE_RE = re.compile(r"(?<=[고며])[,，]\s+|(?<=[시셨]고)\s+|(?<=시며)\s+|(?<=으며)\s+")


def _first_statement(d: str) -> str:
    """5점 척도 — 두 문장 이상이면 첫 문장만."""
    ss = _sents(d)
    return ss[0] if (C.s5_on() and len(ss) > 1 and not is_question(ss[0])) else d


def direction_fit(tries: list[str], persona_name: str | None, leader_texts: list[str], last: bool = False) -> str:
    """걸린 요약에서 앞 절을 덜어 낸 것 가운데 확인을 지나는 가장 긴 것 — 없으면 빈 문자열. 모델을 부르지 않는다(5점 척도에서만 쓴다)."""
    best = ""
    for d in reversed([x for x in tries if x]):
        parts = [p.strip() for p in _CLAUSE_RE.split(_first_statement(d)) if p.strip()]
        for k in range(1, len(parts)):
            t = " ".join((p + ",") if (i < len(parts[k:]) - 1 and not p.endswith(",")) else p for i, p in enumerate(parts[k:]))
            if d.startswith("리더님은 ") and "리더님" not in t:
                t = "리더님은 " + t
            if len(t.split()) >= 4 and not _direction_why(t, persona_name, leader_texts, last):
                if len(t) > len(best):
                    best = t
                break
        if best:
            break
    return best


def _direction_attempts() -> tuple[int, ...]:
    return (0, 1, 2) if C.s5_on() else (0, 1)      # 셋째는 두 번 다 걸렸고 덜어 낼 절도 없을 때만(요약 없이 끝나는 영역이 없게)


def _direction_note(why: str) -> str:
    return (DIRECTION_S5_NOTES.get(why, "") if C.s5_on() else "") or NOTES.get(why) or C.RETRY_NOTES.get(why, "") or (C.S5_NOTES.get(why, "") if C.s5_on() else "")


def _head_ack(persona_name: str | None, coach_said: list[str] | None, last_answer: str | None, meta: dict, before: str | None = None) -> str:
    """(P26-14 6) 영역 요약 앞의 짧은 한마디 — 리더의 마지막 답이 없다 류일 때만(받는 말 없이 요약으로 넘어가지 않는다). 그 밖에는 빈 문자열.
    before — (P26-15 3) 한마디 바로 뒤에 올 문장(잘 들었다는 말). '잘'이 겹치지 않는 한마디를 고른다."""
    if not (C.s5_on() and C.none_only(last_answer)):
        return ""
    meta["ack"] = C.pick_ack(persona_name, coach_said, before=before)
    return str(meta["ack"])


async def render_final_ask(llm, *, chapter: str, sub_name: str, convo: list[tuple[str, str]], fallback_q: str, asked_qs: list[str] | None,
                           sub_names: list[str], persona_name: str | None, trace: list | None = None, meta: dict | None = None,
                           heard: list[tuple[str, str]] | None = None, last: bool = False, n_heard: int | None = None,
                           fixed_q: str | None = None) -> tuple[str, str]:
    """fixed_q — (P29-4 7) 5점 척도: 질문은 코드가 고른 여는 질문 문안 그대로 쓰고 모델은 방향 문장만 쓴다(p293l: 평소 방식을 물었다).
    (영역 마무리 턴, 기록). [잘 들었다는 말] + [공통된 방향 한 문장] + [고정 문구 + 질문]. 떨어진 토막은 고정 문장·사전 질문으로 바꾼다(방향 문장은 뺀다).
    (P24-4 2) 질문은 그 하위역량 기준에서 아직 드러나지 않은 행동을 묻는다 — 앞에서 이미 물어 답을 들은 것, 앞 이야기의 같은 대목을 되묻는 꼴은 쓰지 않는다.
    heard = 이 하위역량으로 이미 묻고 답을 들은 대화(있을 때만 입력에 넣는다)."""
    meta = meta if meta is not None else {}
    # (P25 A-4) 첫 문장은 영역 순서로 정해 둔 문장, '하나만 더' 문구는 네 가지를 돌려 쓴다 — 모델은 방향 문장과 질문만 쓴다
    thanks, direction, q, how = final_thanks(chapter, persona_name), "", (fixed_q or fallback_q or "").strip(), "fallback"
    skip = _usable(llm)
    if fixed_q:
        meta["question"] = "anchor"
    leader_texts = [t for r, t in (convo or []) if r == "user"]
    if not skip and convo:
        system = _system(persona_name)
        lv = weak_levels(chapter, sub_name)
        cue = must_ask_cue(chapter, sub_name)
        note, tries = None, []
        for attempt in _direction_attempts():
            if attempt == 2 and (direction or not tries or direction_fit(tries, persona_name, leader_texts)):
                break
            user = (
                f"[이 영역에서 지금까지의 대화]\n{_convo(convo)}\n\n[이번 턴] 영역을 마무리하는 턴. 두 토막을 쓴다.\n"
                + _direction_line(n_heard) + "\n"
                "- question: 하나만 가볍게 더 묻는 질문. [더 확인할 것]에 견주어, 지금까지의 대화에서 아직 드러나지 않은 리더 본인의 행동을 묻는다. 물음은 하나.\n"
                "  · 앞에서 이미 물어 답을 들은 것은 다시 묻지 않는다. 앞에서 들은 일을 가리키며 그 대목을 더 말해 달라고 되묻지 않는다.\n"
                "  · 리더가 새로 떠올려 답할 수 있게, 앞의 이야기를 가리키는 말 없이 묻는다.\n"
                + (FINAL_Q_OPEN_LINE if C.s5_on() else "") +      # (P26-14 5) 열린 꼴·위 단계 먼저 금지 · (P28-1) 60자 안의 한 문장 줄(FINAL_Q_SHORT_LINE)은 뺐다
                "(direction 앞에는 이 영역의 이야기를 잘 들었다는 정해진 말이, 질문 앞에는 하나만 더 묻겠다는 정해진 말이 들어간다 — 쓰지 않는다.)\n\n"
                f"[더 확인할 것 — 코치만 보는 자료, 이름은 말하지 않는다]\n"
                + (f"  확인할 행동: {cue}\n" if cue else "") + f"{lv or sub_name}\n\n"
                + ("[이 주제로 이미 묻고 답을 들은 대화 — 여기서 물은 것은 다시 묻지 않는다]\n" + _convo(heard) + "\n\n" if heard else "")
                + ("[이미 물은 질문]\n" + "\n".join(f"- {x}" for x in asked_qs) + "\n\n" if asked_qs else "")
                + (f"[다시 쓰기] {note}\n\n" if note else "")
                + '출력: {"direction": "…", "question": "…"}'
            )
            if fixed_q:
                user = (f"[이 영역에서 지금까지의 대화]\n{_convo(convo)}\n\n[이번 턴] 영역을 마무리하는 턴. 들은 이야기를 한 문장으로 묶는다.\n"
                        + _direction_line(n_heard) + "\n"
                        "(앞에는 이 영역의 이야기를 잘 들었다는 정해진 말이, 뒤에는 정해진 질문이 붙는다 — 둘 다 쓰지 않는다.)\n\n"
                        + (f"[다시 쓰기] {note}\n\n" if note else "") + '출력: {"direction": "…"}')
            try:
                o = await _call(llm, system, user, "coach_s1_final")
            except Exception as e:  # noqa: BLE001
                logger.warning("coach s1 final ask failed: %s", e)
                how = "fallback:error"
                continue
            d = _first_statement(C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("direction", ""))))
            qq = (o.get("question") or "").strip()
            if C.s5_on() and n_heard is not None and n_heard < AREA_HEARD_MIN:
                d = ""      # (P26-14 4) 들은 일이 적다 — 요약 없이
            bad = {
                "direction": _direction_why(d, persona_name, leader_texts) or ("direction_empty" if (not d and C.s5_on() and (n_heard or 0) >= AREA_HEARD_MIN) else None),
                "question": None if fixed_q else final_question_why(qq, persona_name, leader_texts, sub_names),
            }
            if not bad["direction"]:
                direction, meta["direction"] = d, ("llm" if d else "none")
            elif d or bad["direction"] == "direction_empty":
                tries.append(d)
            if not bad["question"] and not fixed_q:
                q, meta["question"] = qq, "llm"
            if not any(bad.values()):
                how = "llm_retry" if attempt else "llm"
                break
            if trace is not None:
                trace.append(["coach_s1:final", "/".join(f"{k}:{v}" for k, v in bad.items() if v), f"{d} | {qq}"[:300]])
            how = "fallback:" + "/".join(f"{k}:{v}" for k, v in bad.items() if v)
            note = " ".join(dict.fromkeys(_direction_note(x) for x in bad.values() if x))      # (P26-13 5) 60자 메모는 5점 척도의 것
        if C.s5_on() and not direction and tries:
            direction = direction_fit(tries, persona_name, leader_texts)
            if direction:
                meta["direction"] = "fit"
    elif skip:
        how = skip
    head = " ".join(x for x in (_head_ack(persona_name, [t for r, t in (convo or []) if r == "model"], (leader_texts or [""])[-1], meta, before=thanks),
                                thanks, direction) if x)
    meta["notice"] = final_notice(chapter, persona_name, last=last)
    return f"{head}\n\n{meta['notice']} {q}".strip(), how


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
    if C.self_sense(q):
        return "self"
    # (2026-12-14 P28-1) '하나만 더' 질문의 60자 검사(P26-13 5)는 없앴다
    if C.s5_on() and C.yn_end(q):
        return "yn_end"      # (P26-14 5) 사례 안 턴과 같은 열린 꼴
    if C.s5_on() and C.q_guess(q):
        return "q_guess"
    return "reask" if _FINAL_REASK_RE.search(q) else None      # (P24-4 2) 앞 이야기의 같은 대목을 되묻는 꼴


async def render_area_close(llm, *, convo: list[tuple[str, str]], persona_name: str | None, last: bool = False, trace: list | None = None,
                            meta: dict | None = None, chapter: str | None = None, n_heard: int | None = None) -> tuple[str, str]:
    """(2026-12-09 P24-4 1) 질문 없이 닫는 영역 마무리 — ([잘 들었다는 말] + [공통된 방향 한 문장], 기록). 뒤에 다음 영역 안내(마지막 영역은 종료 문구)가 붙는다(호출자).
    영역이 '하나만 더'를 거치지 않고 닫힐 때 종전의 긴 요약(사례를 하나씩 되짚는 2~3문장) 대신 쓴다. 떨어진 토막: 잘 들었다는 말은 고정 문장, 방향 문장은 뺀다.
    last — 마지막 영역(뒤에 감사 인사로 시작하는 종료 문구가 붙는다): 감사 인사를 쓰지 않는다."""
    meta = meta if meta is not None else {}
    thanks, direction, how = final_thanks(chapter, persona_name), "", "fallback"      # (P25 A-4) 첫 문장은 영역 순서로 정해 둔 문장
    skip = _usable(llm)
    leader_texts = [t for r, t in (convo or []) if r == "user"]
    _ack_c = _head_ack(persona_name, [t for r, t in (convo or []) if r == "model"], (leader_texts or [""])[-1], meta, before=thanks)
    if not skip and C.s5_on() and n_heard is not None and n_heard < AREA_HEARD_MIN:
        # (P26-14 4) 들은 일이 적다 — 요약 없이 잘 들었다는 말만(모델을 부르지 않는다)
        meta["direction"] = "skip:few"
        return " ".join(x for x in (_ack_c, thanks) if x), "fixed:few"
    if not skip and convo:
        system = _system(persona_name)
        note, tries = None, []
        for attempt in _direction_attempts():
            if attempt == 2 and (direction or not tries or direction_fit(tries, persona_name, leader_texts, last)):
                break
            user = (
                f"[이 영역에서 지금까지의 대화]\n{_convo(convo)}\n\n[이번 턴] 영역을 마무리하는 턴. 한 토막을 쓴다.\n"
                + _direction_line(n_heard)
                + (" 감사 인사는 쓰지 않는다.\n" if last else "\n")
                + "(앞에는 이 영역의 이야기를 잘 들었다는 정해진 말이, 뒤에는 다음으로 넘어간다는 정해진 안내가 붙는다 — 질문이나 안내는 쓰지 않는다.)\n\n"
                + (f"[다시 쓰기] {note}\n\n" if note else "")
                + '출력: {"direction": "…"}'
            )
            try:
                o = await _call(llm, system, user, "coach_s1_close", max_tokens=300)
            except Exception as e:  # noqa: BLE001
                logger.warning("coach s1 area close failed: %s", e)
                how = "fallback:error"
                continue
            d = _first_statement(C.fit_register(C.formal_alias(persona_name), _end_mark(o.get("direction", ""))))
            bad = {"direction": _direction_why(d, persona_name, leader_texts, last=last)
                   or ("direction_empty" if (not d and C.s5_on() and (n_heard or 0) >= AREA_HEARD_MIN) else None)}
            if not bad["direction"]:
                direction, meta["direction"] = d, ("llm" if d else "none")
            else:
                tries.append(d)
            if not any(bad.values()):
                how = "llm_retry" if attempt else "llm"
                break
            if trace is not None:
                trace.append(["coach_s1:close", "/".join(f"{k}:{v}" for k, v in bad.items() if v), d[:300]])
            how = "fallback:" + "/".join(f"{k}:{v}" for k, v in bad.items() if v)
            note = " ".join(dict.fromkeys(_direction_note(x) for x in bad.values() if x))
        if C.s5_on() and not direction and tries:
            direction = direction_fit(tries, persona_name, leader_texts, last)
            if direction:
                meta["direction"], how = "fit", "llm_fit"
    elif skip:
        how = skip
    return " ".join(x for x in (_ack_c, thanks, direction) if x), how


# (P26-14 1) 마지막 답을 받는 말 — 하지 않은 일·없다고 한 것을 되짚지 않는다(p2613l: "…없으시다는 말씀, 그대로 받아들이겠습니다." · "…없다는 답, 잘 들었습니다.")
_FINAL_RECV_NONE_OLD = " 리더가 없다고 답했으면 그 답을 그대로 받아들이는 한마디로 쓴다."
_FINAL_RECV_NONE_S5 = (" 리더가 하지 않은 일, 없다고 한 것, 잘 안 된 것을 문장으로 되짚지 않는다 — 같은 답에서 리더가 실제로 한 일 한 가지를 받는다."
                       " 이름씨 뒤에 '-이시네요', '-이시군요'를 붙여 맺지 않는다.")


async def render_final_receive(llm, *, question: str, answer: str, persona_name: str | None, trace: list | None = None,
                               last: bool = False, coach_said: list[str] | None = None) -> tuple[str, str]:
    """(그 답을 받는 한 문장, 기록) — 떨어지면 고정 문장. 뒤에 다음 영역 안내가 붙는다(호출자).
    last — (P24-4 6) 마지막 영역: 뒤에 감사 인사로 시작하는 종료 문구가 붙으므로 감사 인사를 쓰지 않는다(끝 인사에서 감사 인사가 이어 두 번 나오지 않게)."""
    reg = _reg(persona_name)
    skip = _usable(llm)
    if skip or not (answer or "").strip():
        return FINAL_RECV_FALLBACK[reg], skip or "fallback:empty"
    if C.s5_on():
        # (2026-12-22 P31-1 B-5) '하나만 더'의 답을 받는 말은 한 가지 — 되짚지 않는다(모델을 부르지 않는다). 12/21 실세션: 코치마다 되짚은 턴과 이 문장으로 받은 턴이 섞였다.
        #   없다 류 답에 짧은 한마디를 고르던 것(P26-14 1)도 이 문장으로 모은다.
        return FINAL_RECV_FALLBACK[reg], "fixed:heard"
    system = _system(persona_name).replace("출력은 지정한 JSON 객체 하나뿐이다. 다른 글을 붙이지 않는다.", "코치가 할 말만 쓴다. 설명·따옴표·괄호를 붙이지 않는다.")
    note, why = None, "empty"
    for attempt in (0, 1):
        user = (f"[방금의 질문과 리더의 답]\n{_convo([('model', question), ('user', answer)])}\n\n"
                "[이번 턴] 영역의 마지막 답을 받는 말 한 문장만 쓴다. 열두 어절 이하. 간추리지 않고 값을 매기지 않는다. 질문이나 안내는 쓰지 않는다"
                "(뒤에 다음으로 넘어간다는 정해진 안내가 붙는다)." + (_FINAL_RECV_NONE_S5 if C.s5_on() else _FINAL_RECV_NONE_OLD)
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
        if not why and C.s5_on():      # (P26-14 1·7)
            why = "recv_lack" if C.recv_lack(s) else "noun_hon" if C.noun_hon(s) else None
        if not why:
            return s, ("llm_retry" if attempt else "llm")
        if trace is not None:
            trace.append(["coach_s1:final_recv", why, s[:200]])
        note = NOTES.get(why) or C.RETRY_NOTES.get(why) or (C.S5_NOTES.get(why) if C.s5_on() else None)
    # (P26-15 3) 다시 써도 되짚었다 — 한 일을 말한 답이므로 짧은 한마디로 바꾸지 않는다(아래 고정 문장. 없다 류 답은 위에서 이미 한마디로 나갔다)
    return FINAL_RECV_FALLBACK[reg], f"fallback:{why}"
