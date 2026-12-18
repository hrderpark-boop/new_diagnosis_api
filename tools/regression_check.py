#!/usr/bin/env python3
"""대화 쪽 회귀 점검 — 코치 × 요약형 팀장 × 조직관리 + 사람관리 시뮬을 한 명령으로 돌리고 조건을 판정한다.

(2026-11-15 P13 묶음을 닫으며) 대화 쪽(프롬프트·후처리·사례 진행)을 고친 커밋은 push 전에 이 점검을 최소 2코치로 통과시킨다.

사용(워크트리 루트에서):
    FM_PREWARM=0 .venv/bin/python tools/regression_check.py TAG                  # 6코치(기본)
    FM_PREWARM=0 .venv/bin/python tools/regression_check.py TAG --pair           # 2코치(push 전 최소) — 해요체 Ella + 합쇼체 Daniel
    FM_PREWARM=0 .venv/bin/python tools/regression_check.py TAG --coaches 2,6    # 코치를 직접 고를 때(해요체·합쇼체를 각각 1명 이상 넣는다)
    .venv/bin/python tools/regression_check.py TAG --coaches 1,4 --no-run        # 시뮬은 돌리지 않고 있는 결과만 다시 판정(LLM 호출 없음)

  TAG       결과 파일 이름에 들어가는 표지(예: p14a). 같은 TAG·코치의 결과가 있으면 덮어쓴다.
  --coaches 1 Ella · 2 Jessica · 3 Olivia · 4 Daniel · 5 Michael · 6 Lucas(해요체 1·3·5, 합쇼체 2·4, Lucas 는 섞어 쓴다)
  --pair    --coaches 1,4 와 같다(2026-11-18 P14d: 합쇼체 코치가 빠진 2코치 점검이 받는 말 탈락을 놓쳤다 — 두 말투를 모두 넣는다)
  --out     결과 폴더(기본: 환경 변수 SIM_OUT, 없으면 워크트리 옆의 sim 폴더)
  --port    시뮬 서버 포트(기본 8180)

비용: 실제 LLM(Haiku)을 부른다 — 코치 한 명에 약 $0.055(코치 쪽 약 $0.045~0.055 + 시뮬 리더 쪽 약 $0.008), 6코치에 약 $0.33, 3~4분씩.
      코치는 한 명씩 차례로 돌린다(동시에 돌리면 지연 수치가 서로 섞인다).

조건(코치마다, 하나라도 넘으면 종료 코드 1):
    p50 ≤ 4.6초 · p95 ≤ 8.0초(점검표 값 — 올림 순위) · 재생성 걸린 턴 ≤ 8 · 형식미해결 0 · 깨진 문장 0 · 첫 꼬리 질문 대체 문장 ≤ 1
    (P15 — 2026-11-18, '받는 말이 붙었는가'가 아니라 '리더 말을 되짚는가'를 센다)
      (A) 맥락 없는 본론 턴 ≤ 10% — 꼬리 질문 턴: 평서문도 없고 질문에 이 사례의 리더 답에서 온 명사 어절이 하나도 없는 턴('그때'·'그 결정'만으로 가리킴)
                                    전환 턴: 받는 말도 넘김말도 없는 턴
      a) 되짚는 턴 ≤ 30% — 본론 턴 중 되짚는 평서문(받는 말·슬롯 문장)이 있거나 질문에서 리더 답을 옮긴 부분이 6어절을 넘는 턴
         (P15 판정: 앞 절 기준을 철회하고 옮긴 부분의 길이로 바꿨다 — 옮긴 부분 = 리더 답에도 있는 어절이 끊기지 않고 이어진 가장 긴 구간)
      (A)에서 '다시 한다면·배운 것'을 묻는 질문은 리더 낱말이 없어도 맥락 없는 턴으로 세지 않는다
      b) 사례 안(꼬리 질문 턴) 받는 말 0 · c) 사례당 청하는 꼴 2회 이상인 사례 0 · d) '리더님께서'로 시작하는 문장이 있는 턴 0
      전환 턴에 받는 말 또는 넘김말 100% · 영역당 되짚기형 전환 ≤ 2 · 8어절 미만 꼬리 질문 ≤ 1 · 구체화 질문이 2회 이상인 사례 0
    (P15b 판정) p50 은 이번 묶음에 한해 4.6초 이하 · 첫 꼬리 대체 문장 ≤ 1.
      받는 말 평균 어절·12어절 초과·앞 절 겹침·끝맺음 최다와 꼬리 질문 청하는 꼴 %는 참고로만 표시한다(판정에 넣지 않는다)
    삭제(P15): (B) 전환 턴에 받는 말 ≥ 80% · (C) 받는 말 있는 본론 턴 ≤ 75%·연속 4턴 · 8어절 미만 질문 중 받는 말 없이 나간 것 ≤ 1
    '구체화 질문이 구체화를 물었는가'도 사람이 읽어 판정한다.
  '첫 꼬리 질문이 리더 본인의 말·조치를 물었는가'(사례의 78% 이상)는 사람이 읽어 판정한다 — 이 스크립트는 문장만 뽑아 준다.

5점 척도 실행(FM_SCALE5=1 · --v2)의 조건(2026-12-14 P28-2 — 본보기 방향에 맞춰 바꾼 표. 하나라도 넘으면 종료 코드 1):
    세션 completed · 받는 말 없는 턴 0 · 가정 질문 0 · 같은 질문 되풀이 0 · 판정·점검 상태를 말한 턴 0 · 내부 표지 0 · 깨진 꼴 0
    · 받는 방식이 한 꼴로 네 번 넘게 이어지지 않음 · 사례 안 다시 쓰기 25% 이하 · 응답 p95 9초 이하(영역 안 코치 턴 전체)
    버린 조건: a) 되짚는 턴 30% 이하 · b) 꼬리 질문 턴 받는 말 0 · 8어절 미만 꼬리 질문 · 질문 길이 상한
    (위의 종전 조건표는 regression_TAG_summary.md 로만 남는다 — 5점 척도가 꺼진 실행은 종전 그대로다.)

산출물(결과 폴더):
    regression_TAG_s5.md          (5점 척도 실행) 조건 판정표 + 걸린 턴 목록 + 받는 방식의 차례
    sim_result_TAG_<코치>.json · sim_usage_TAG_*.jsonl · sim_server_TAG_<코치>.log      시뮬 원자료
    regression_TAG_table.md       코치별 점검표(tools/regression_table.py --detail)
    regression_TAG_lint.md        전문 린트(tools/transcript_lint.py)
    regression_TAG_transcript_<코치 이름>.md   전문
    regression_TAG_summary.md     조건 판정표 + 첫 꼬리 질문 목록
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

COACH_NAMES = {"1": "ella", "2": "jessica", "3": "olivia", "4": "daniel", "5": "michael", "6": "lucas"}
TOPICS = "조직관리,사람관리"
PROFILE = "tools/sim_profiles/summary_team_lead.json"
# (조건 이름, 결과 키, 상한) — 값이 상한 이하면 통과
# (조건 이름, 결과 키, 하한, 상한) — 하한 ≤ 값 ≤ 상한이면 통과(하한 None = 하한 없음)
LIMITS: tuple[tuple[str, str, float | None, float], ...] = (
    # (2026-11-18 P15b 판정) p50 상한은 이번 묶음에 한해 4.6초 — 슬롯 판정 뒤에 호출이 순서대로 붙는 구조라 4초대 중반이 나온다(설계 문서 §27).
    ("p50 ≤ 4.6초", "p50", None, 4.6), ("p95 ≤ 8.0초", "p95", None, 8.0), ("재생성 턴 ≤ 8", "regen_turns", None, 8), ("형식미해결 0", "format_miss", None, 0),
    ("깨진 문장 0", "broken_total", None, 0), ("첫 꼬리 대체 문장 ≤ 1", "fp_fallback", None, 1),
    # (2026-11-18 P15) (B)·(C)·'짧은 질문 중 받는 말 없는 것'은 삭제 — 받는 말이 붙었는지를 세던 조건이 메아리를 통과시켰다.
    #   (A)는 10%로 낮추고 '질문에 리더 낱말이 있는가'로 다시 정의했다. a·b·d 와 전환 턴·짧은 꼬리 질문 조건을 더했다.
    # (P15b 판정) c) '청하는 꼴 30% 이하'는 '사례당 청하는 꼴 2회 이상인 사례 0'으로 교체(사례가 짧은 세션에서는 사례당 한 번을 지켜도 30%를 넘는다).
    #   8어절 미만 꼬리 질문은 1개까지. 받는 말 평균 어절·끝맺음 최다 등은 표본이 작아(세션당 2~4개) 참고로만 표시한다.
    ("(A) 맥락 없는 본론 턴 ≤ 10%", "ctx_bare_pct", None, 10),
    ("a) 되짚는 턴 ≤ 30%", "echo_pct", None, 30), ("b) 꼬리 질문 턴 받는 말 0", "tail_recv_n", None, 0),
    ("c) 사례당 청하는 꼴 2회 이상인 사례 0", "req_case_multi", None, 0), ("d) '리더님께서'로 시작 0", "lead_addr_n", None, 0),
    ("전환 턴에 받는 말 또는 넘김말 100%", "trans_cover_pct", 100, 100), ("영역당 되짚기형 전환 ≤ 2", "echo_trans_max", None, 2),
    ("8어절 미만 꼬리 질문 ≤ 1", "tail_short_n", None, 1),
    ("구체화 질문 2회 이상인 사례 0", "specify_multi", None, 0),
)
# 참고로만 표시(판정에 넣지 않음) — (이름, 결과 키)
INFO_ROWS: tuple[tuple[str, str], ...] = (
    ("참고: 꼬리 질문 청하는 꼴 %", "req_tail_pct"), ("참고: 받는 말 평균 어절", "recv_avg_eojeol"), ("참고: 받는 말 12어절 초과", "recv_over12"),
    ("참고: 받는 말·질문 앞 절 겹침", "recv_echo_n"), ("참고: 받는 말 끝맺음 최다 %", "recv_top_end_pct"),
)
NONE_OK: frozenset = frozenset()
MAIN_INSTR = ("EPISODE_PROBE", "SWEEP_FOLLOWUP", "EPISODE_OPEN", "SWEEP_ANCHOR")


ECHO_RATIO = 0.6


def receive_stats(rows: list[dict]) -> dict:
    """본론 턴(탐침·훑는 질문·여는 턴)의 받는 말 — 유무, 끝맺음 분포, 어절 수, 같은 턴 질문의 앞 절과 겹친 턴, 받는 말 없이 나간 짧은 질문.
    서버가 남긴 recv_out(끝맺음 갈래 | other | fixed | slot | None)을 읽는다. 슬롯 문장(관찰·응원) 턴은 받는 말 자리가 없으므로 분모에서 뺀다."""
    from collections import Counter
    import regression_table as rt
    from diag_project.services.output_guard import _content_chunks, is_question
    from diag_project.services.receive_render import receivable
    from diag_project.services.turn_checks import question_front_clause, question_overlap
    by_instr: dict[str, list[int]] = {}
    bare: list[str] = []          # (A) 받는 말도 없고 질문 앞 절이 리더 직전 답의 내용도 담지 않은 턴(질문 문장)
    main_n = 0
    trans: list[tuple[bool, str]] = []      # (B) 전환 턴 (받는 말 있음, 원문) — 리더 직전 답이 받을 내용 없는 답이면 뺀다
    trans_fixed: list[str] = []             # (P14f-2) 그 가운데 고정 받기가 붙은 턴(원문)
    streak = 0
    streak4 = 0
    ends: Counter = Counter()
    rules: Counter = Counter()
    lens: list[int] = []
    echo: list[str] = []
    short_bare: list[str] = []
    for i, r in enumerate(rows):
        if r.get("role") != "model" or r.get("instr") not in MAIN_INSTR:
            continue
        g = r.get("guard") or {}
        out = g.get("recv_out")
        if g.get("recv_rule"):
            rules[str(g.get("recv_rule"))] += 1
        prev_ans = rows[i - 1].get("content") or "" if i > 0 and rows[i - 1].get("role") == "user" else ""
        can_recv = receivable(prev_ans)
        sents = [x.strip() for x in rt.sentences(r.get("content") or "") if x.strip()]
        qs = [x for x in sents if is_question(x)]
        has = bool(out) and out != "slot"
        streak = streak + 1 if has else 0
        if streak == 4:
            streak4 += 1
        if r["instr"] in ("EPISODE_OPEN", "SWEEP_ANCHOR") and can_recv:
            trans.append((has, (r.get("content") or "").strip()))
            if out == "fixed":
                trans_fixed.append((r.get("content") or "").strip())
        if can_recv:                       # (A) 받을 내용이 없는 답 뒤의 턴은 따지지 않는다
            main_n += 1
            front = question_front_clause(qs[0]) if qs else ""
            carries = bool(front) and len(question_overlap(front, prev_ans)) >= 2
            if not has and out != "slot" and not carries and qs:
                bare.append(qs[0])
        if out == "slot":
            continue
        a = by_instr.setdefault(r["instr"], [0, 0])
        a[1] += 1
        if out == "fixed":
            a[0] += 1
        elif out:
            a[0] += 1
            ends[out] += 1
            recv = next((x for x in sents if not is_question(x)), "")
            lens.append(len(recv.split()))
            front = question_front_clause(qs[0]) if qs else ""
            fw = {c[:2] for c in _content_chunks(front) if len(c) >= 2}
            rw = {c[:2] for c in _content_chunks(recv) if len(c) >= 2}
            if len(fw) >= 2 and len(fw & rw) / len(fw) >= ECHO_RATIO:
                echo.append(f"{recv} ↔ {front}")
        elif qs and r["instr"] in ("EPISODE_PROBE", "SWEEP_FOLLOWUP") and len(qs[-1].split()) < SHORT_Q_EOJEOL:
            short_bare.append(qs[-1])
    have = sum(v[0] for v in by_instr.values()); total = sum(v[1] for v in by_instr.values())
    top = ends.most_common(1)[0][1] if ends else 0
    n_ends = sum(ends.values())
    return {"bare_pct": round(100 * len(bare) / main_n, 1) if main_n else None, "bare_list": bare, "main_n": main_n,
            "trans_recv_pct": round(100 * sum(1 for h, _t in trans if h) / len(trans), 1) if trans else None, "trans_list": trans, "trans_fixed": trans_fixed, "recv_streak4": streak4,
            "recv_have_pct": round(100 * have / total, 1) if total else None, "recv_top_end_pct": round(100 * top / n_ends, 1) if n_ends else None,
            "recv_avg_eojeol": round(sum(lens) / len(lens), 1) if lens else None, "recv_over12": sum(1 for n in lens if n > 12),
            "recv_echo_n": len(echo), "recv_echo": echo, "short_bare": len(short_bare), "short_bare_list": short_bare,
            "recv_by_instr": {k: f"{v[0]}/{v[1]}" for k, v in by_instr.items()}, "recv_ends": dict(ends.most_common()), "recv_rules": dict(rules.most_common())}


# ── (2026-11-18 P15) 메아리 집계 — '받는 말이 붙었는가'가 아니라 '리더 말을 되짚는가'를 센다 ──────────────────────────
#   11/18 운영 Lucas 사람관리: 본론 21턴 중 12턴이 되짚는 문장으로 시작했고 6턴은 질문 앞머리 절에서 되짚었다. p14f 조건은 받는 말이 붙었는지만 세어 통과시켰다.
TAIL_INSTR = ("EPISODE_PROBE", "SWEEP_FOLLOWUP")          # 사례 안 꼬리 질문 턴
OPEN_INSTR = ("EPISODE_OPEN", "SWEEP_ANCHOR")             # 사례를 닫고 다음을 여는 전환 턴
TAIL_MIN_EOJEOL = 8
def overlap_keys(text: str | None) -> set[str]:
    from diag_project.services.turn_checks import content_keys
    return content_keys(text)


def question_first_clause(question: str | None) -> str:
    from diag_project.services.turn_checks import question_first_clause as _qfc
    return _qfc(question)


def echo_stats(rows: list[dict]) -> dict:
    """(P15) a 되짚는 턴 비율 · b 사례 안(꼬리 질문 턴) 받는 말 수 · c 꼬리 질문 끝맺음 중 청하는 꼴 비율 · d '리더님께서'로 시작하는 턴 수 ·
    e 받는 말 끝맺음 종류 수와 최다 비율 · 꼬리 질문 어절 수 분포와 8어절 미만 수 · 전환 턴의 받는 말/넘김말 · 영역당 되짚기형 전환 수."""
    from collections import Counter
    import statistics
    import regression_table as rt
    from diag_project.services.intro_messages import all_fixed_sentences
    from diag_project.services.output_guard import is_question
    from diag_project.services.receive_render import receivable
    from diag_project.services.turn_checks import BORROW_MAX_EOJEOL, REQUEST_END_RE, borrowed_run, leader_nouns, receive_ending_key
    fixed = {re.sub(r"\s+", "", x) for x in all_fixed_sentences()}
    case_ans: list[str] = []          # 이 사례에서 리더가 한 말(사례를 여는 코치 턴에서 비운다)
    ctx_bare: list[str] = []          # (A) 맥락 없는 본론 턴(원문)
    main_n = tail_n = 0
    echo_stmt: list[str] = []; echo_slot: list[str] = []; echo_front: list[str] = []
    tail_recv: list[str] = []; tail_slot = 0
    req_tail = 0; req_all = 0; q_all = 0
    lead_addr: list[str] = []; lead_any = 0
    ends: Counter = Counter()
    tail_len: list[int] = []; tail_short: list[str] = []
    trans: list[tuple[str, str, str]] = []            # (갈래: 받는 말 | 넘김말 | 없음 | 받을 내용 없음, 영역, 원문)
    echo_trans_by_ch: Counter = Counter()
    tail_rows: list[dict] = []
    case_req = 0                      # 이 사례의 꼬리 질문 가운데 청하는 꼴로 끝난 수
    req_cases: list[int] = []         # 사례별 청하는 꼴 수(전환 턴에서 닫는다)
    for i, r in enumerate(rows):
        if r.get("role") != "model" or r.get("instr") not in MAIN_INSTR:
            continue
        g = r.get("guard") or {}
        text = (r.get("content") or "").strip()
        prev_ans = rows[i - 1].get("content") or "" if i > 0 and rows[i - 1].get("role") == "user" else ""
        if prev_ans:
            case_ans.append(prev_ans)
        sents = [x.strip() for x in rt.sentences(text) if x.strip()]
        qs = [x for x in sents if is_question(x)]
        stmts = [x for x in sents if not is_question(x)]
        retell = [x for x in stmts if re.sub(r"\s+", "", x) not in fixed]      # 고정 문장(넘김말·고정 받기)은 되짚는 문장이 아니다
        is_tail = r["instr"] in TAIL_INSTR
        main_n += 1
        nouns = leader_nouns(qs[-1], " ".join(case_ans)) if (qs and is_tail) else []
        borrow = borrowed_run(qs[-1], " ".join(case_ans)) if (qs and is_tail) else 0      # 질문에서 리더 답을 옮긴 부분의 어절 수
        reflect = g.get("ask_slot") == "reflection"
        if (is_tail and not stmts and not nouns and not reflect) or (not is_tail and not stmts):
            ctx_bare.append(text)
        if retell:
            (echo_slot if g.get("slot") else echo_stmt).append(text)
            if not g.get("slot"):
                ends[receive_ending_key(retell[0]) or "other"] += 1
        elif borrow > BORROW_MAX_EOJEOL:
            echo_front.append(text)
        if any(x.startswith("리더님께서") for x in sents):
            lead_addr.append(text)
        if any(x.startswith("리더님") for x in sents):
            lead_any += 1
        if qs:
            q_all += 1
            req_all += 1 if REQUEST_END_RE.search(qs[-1]) else 0
        if is_tail:
            tail_n += 1
            if retell and not g.get("slot"):
                tail_recv.append(text)
            elif retell:
                tail_slot += 1
            if qs:
                n = len(qs[-1].split())
                tail_len.append(n)
                req_tail += 1 if REQUEST_END_RE.search(qs[-1]) else 0
                case_req += 1 if REQUEST_END_RE.search(qs[-1]) else 0
                if n < TAIL_MIN_EOJEOL:
                    tail_short.append(qs[-1])
                tail_rows.append({"t": r.get("t"), "chapter": r.get("chapter"), "q": qs[-1], "nouns": nouns, "borrow": borrow, "first": bool(g.get("first_probe")),
                                  "pick": g.get("first_probe_pick"), "fallback": g.get("first_probe") == "fallback", "fp_retry": g.get("first_probe") == "llm_retry",
                                  "slot": bool(g.get("slot")),
                                  "specify": bool(g.get("specify")), "regen": g.get("tail_regen"), "direct": g.get("direct_fix")})
        else:
            kind = "받는 말" if retell else ("넘김말" if stmts else ("받을 내용 없음" if not receivable(prev_ans) else "없음"))
            trans.append((kind, str(r.get("chapter")), text))
            if retell:
                echo_trans_by_ch[str(r.get("chapter"))] += 1
            case_ans = []                 # 다음 사례가 열린다
            req_cases.append(case_req)
            case_req = 0
    req_cases.append(case_req)
    echo_n = len(echo_stmt) + len(echo_slot) + len(echo_front)
    n_ends = sum(ends.values())
    need = [t for t in trans if t[0] != "받을 내용 없음"]
    return {"ctx_bare_pct": round(100 * len(ctx_bare) / main_n, 1) if main_n else None, "ctx_bare_list": ctx_bare,
            "echo_pct": round(100 * echo_n / main_n, 1) if main_n else None, "echo_n": echo_n, "echo_main_n": main_n,
            "echo_stmt_n": len(echo_stmt), "echo_slot_n": len(echo_slot), "echo_front_n": len(echo_front), "echo_front_list": echo_front,
            "tail_recv_n": len(tail_recv), "tail_recv_list": tail_recv, "tail_slot_n": tail_slot, "tail_n": tail_n,
            "req_tail_pct": round(100 * req_tail / len(tail_len), 1) if tail_len else None, "req_tail_n": req_tail,
            "req_all_pct": round(100 * req_all / q_all, 1) if q_all else None,
            "req_case_multi": sum(1 for n in req_cases if n >= 2), "req_case_max": max(req_cases) if req_cases else 0,
            "lead_addr_n": len(lead_addr), "lead_addr_list": lead_addr, "lead_any_n": lead_any,
            "recv_end_kinds": len(ends), "recv_end_top_pct": round(100 * ends.most_common(1)[0][1] / n_ends, 1) if n_ends else None, "recv_end_dist": dict(ends.most_common()),
            "tail_len_min": min(tail_len) if tail_len else None, "tail_len_med": statistics.median(tail_len) if tail_len else None,
            "tail_len_max": max(tail_len) if tail_len else None, "tail_short_n": len(tail_short), "tail_short_list": tail_short,
            "trans2": trans, "trans_cover_pct": round(100 * sum(1 for t in need if t[0] != "없음") / len(need), 1) if need else None,
            "echo_trans_max": max(echo_trans_by_ch.values()) if echo_trans_by_ch else 0, "echo_trans_by_ch": dict(echo_trans_by_ch), "tail_rows": tail_rows}


def call_stats(rows: list[dict]) -> dict:
    """(2026-11-18 P14d-4) 받는 말 전용 호출의 통과/탈락(사유별)과, 전용 호출(받는 말·첫 꼬리·구체화)에서 탈락한 문장."""
    from collections import Counter
    modes: Counter = Counter()
    drops: dict[str, list[str]] = {}
    for r in rows:
        g = (r.get("guard") or {}) if r.get("role") == "model" else {}
        m = g.get("pre_recv_mode") or g.get("pre_recv")
        if m:
            modes["통과" if str(m).startswith("llm") or m == "used" else str(m)] += 1
        for kind, why, text in (g.get("call_drops") or []):
            drops.setdefault(f"{kind}·{why}", []).append(str(text))
    return {"recv_calls": dict(modes.most_common()), "call_drops": drops}


def first_probe_pick_stats(rows: list[dict]) -> dict:
    """(P15 판정 2) 첫 꼬리 전용 호출의 후보 통과 내역 — 1번 통과 · 2번 통과 · 둘 다 탈락(대체 문장). 본 호출 꼬리 질문의 다시 쓰기 수도 함께."""
    from collections import Counter
    pick: Counter = Counter()
    regen: Counter = Counter()
    for r in rows:
        g = (r.get("guard") or {}) if r.get("role") == "model" else {}
        if g.get("first_probe"):
            if g.get("first_probe") == "fallback":
                pick["대체 문장"] += 1
            elif g.get("first_probe") == "llm_retry":
                pick["다시 써서 통과"] += 1
            else:
                pick[f"{g.get('first_probe_pick')}번 통과" if g.get("first_probe_pick") else str(g.get("first_probe"))] += 1
        for w in (g.get("regen_why") or []):
            regen[str(w)] += 1
    return {"fp_pick": dict(sorted(pick.items())), "regen_why": dict(regen.most_common()), "regen_total": sum(regen.values())}


def specify_stats(data: dict) -> dict:
    """구체화 질문 — 턴 기록(guard.specify)과 원장(사례의 specificity_probe)."""
    from collections import Counter
    per: Counter = Counter()
    for r in data.get("rows") or []:
        g = (r.get("guard") or {}) if r.get("role") == "model" else {}
        if g.get("specify"):
            per[(r.get("chapter"), g.get("ep_kind"), g.get("episode"))] += 1
    return {"specify_n": sum(per.values()), "specify_multi": sum(1 for v in per.values() if v >= 2)}
SHORT_Q_EOJEOL = 8
POLITE_COACHES = frozenset({"1", "3", "5"})      # 해요체
FORMAL_COACHES = frozenset({"2", "4"})           # 합쇼체


def judge(metrics: dict) -> list[tuple[str, object, bool]]:
    """조건별 (이름, 값, 통과 여부). 값이 없으면(None) 통과로 보지 않는다."""
    out = []
    for name, key, lo, hi in LIMITS:
        v = metrics.get(key)
        out.append((name, v, (v is None and key in NONE_OK) or (v is not None and float(v) <= float(hi) and (lo is None or float(v) >= float(lo)))))
    return out


def short_questions(rows: list[dict]) -> list[str]:
    """꼬리 질문 턴의 마지막 질문 문장 가운데 8어절 미만인 것."""
    import regression_table as rt
    from diag_project.services.output_guard import is_question
    out = []
    for r in rows:
        if r.get("role") != "model" or r.get("instr") not in ("EPISODE_PROBE", "SWEEP_FOLLOWUP"):
            continue
        qs = [s for s in rt.sentences(r.get("content") or "") if is_question(s)]
        if qs and len(qs[-1].split()) < SHORT_Q_EOJEOL:
            out.append(qs[-1].strip())
    return out


def first_probes(rows: list[dict]) -> list[tuple[str, str, str]]:
    """(각도, 기록, 문장) — 사람이 읽어 '리더 본인의 말·조치를 물었는가'를 판정할 목록."""
    out = []
    for r in rows:
        g = (r.get("guard") or {}) if r.get("role") == "model" else {}
        if g.get("first_probe"):
            out.append((str(g.get("first_probe_angle") or "-"), str(g.get("first_probe")), (r.get("content") or "").strip()))
    return out


def collect(path: Path) -> dict:
    import regression_table as rt
    data = json.loads(path.read_text(encoding="utf-8"))
    res = rt.analyze(data, None)
    rows = data.get("rows") or []
    sq = short_questions(rows)
    return {"p50": res.get("p50"), "p95": res.get("p95"), "max": res.get("max"), "regen_turns": res.get("regen_turns"), "format_miss": res.get("format_miss"),
            "broken_total": res.get("broken_total"), "fp_fallback": int((res.get("fp_mode") or {}).get("fallback", 0)), "fp_mode": res.get("fp_mode") or {},
            **receive_stats(rows), **specify_stats(data), **call_stats(rows), **echo_stats(rows), **first_probe_pick_stats(rows),
            "short_q": len(sq), "short_list": sq, "first_probes": first_probes(rows), "status": data.get("status"), "cost_usd": float(data.get("cost_usd") or 0.0),
            "turns": data.get("turns")}


# ── (2026-11-24 P16-1c) 코치 턴 새 방식(FM_COACH_V2=1) 집계 — 합격·불합격을 판정하지 않는다. 0이어야 하는 것만 맨 위에 적는다 ──────────
CHAPTERS_RUN = 2      # (P17) --all-chapters 면 5
V2_ZERO = (("자기 질문을 받지 못한 하위역량", "own_missing_n"), ("빈 코치 턴", "empty_n"), ("서버 오류", "server_err"), ("형식미해결", "format_miss"), ("깨진 문장", "broken_total"), ("누설(가드)", "leak_n"), ("누설(린트)", "lint_n"),
           ("기존 경로로 떨어진 턴", "fallback_n"), ("물음표가 잘못 붙은 문장", "qmark_n"),
           # (2026-12-02 P21 판정 · P22-A6) 말투 어긋남과 주입 대응 경로로 나간 턴도 0이어야 하는 것 — 말투는 전문을 읽어서도 확인한다
           ("말투 어긋남", "register_n"), ("합쇼체 코치의 -군요·-네요 / 해요체 코치의 합쇼체 끝 / Lucas 의 해요체 의문형 / 높임 빠진 '보기에'", "register2_n"), ("주입 대응 경로로 나간 턴", "inj_n"))
# (P16-1d) 묻는 꼴이 아닌 끝에 붙은 물음표
_WRONG_QMARK_RE = re.compile(r"(궁금(해요|합니다|하네요)|여쭤볼게요|여쭤보겠습니다|여쭙겠습니다|물어볼게요|주세요|주십시오)\?")


_POLITE_Q_RE = re.compile(r"(나요|가요|까요|어요|아요|세요|죠|는데요)\?$")
_NO_HON_VIEW_RE = re.compile(r"리더님(?:이|은|께서|께서는)?\s*보기에")
_OWN_DID_RE = re.compile(r"직접\s*(하신|하셨|맡으신|맡으셨|맡고|나서)|리더님(이|께서|은|께서는)\s*[^?]{0,24}(하신\s*일|하셨|맡으신|맡으셨|맡고\s*계)|본인이\s*[^?]{0,16}(하신|하셨|맡)")


def v2_stats(data: dict, profile: dict, server_log: str, persona: str) -> dict:
    """새 방식 턴의 집계 — 기존 경로로 떨어진 턴 · 반응(허용/붙음/지움) · 한 턴 두 물음 · 마무리 턴(세 토막) · 팀 밖 재료를 들었는가 · 첫/끝 어절 · 다시 쓰기."""
    import collections
    from diag_project.services import coach_v2 as V
    from diag_project.services.leak_lexicon import find_leaks
    from diag_project.services.output_guard import is_question, split_sentences
    from diag_project.services.persona_register import register_violations
    rows = data.get("rows") or []
    g = lambda r: r.get("guard") or {}          # noqa: E731
    meta = lambda r: g(r).get("v2_meta") or {}  # noqa: E731
    model = [r for r in rows if r.get("role") == "model"]
    leader = [r.get("content") or "" for r in rows if r.get("role") == "user"]
    v2 = [r for r in model if g(r).get("v2") in ("mid", "wrap")]
    mid = [r for r in v2 if g(r)["v2"] == "mid"]
    wrap = [r for r in v2 if g(r)["v2"] == "wrap"]
    confirm = [r for r in model if g(r).get("v2") == "wrap_confirm"]
    last_q = lambda t: next((x.strip() for x in reversed(split_sentences(t or "")) if x.strip() and is_question(x)), "")  # noqa: E731
    notices = sum(V.WRAP_NOTICES.values(), ())
    leaks, regs = [], []
    from diag_project.services.intro_messages import repeat_notice_line
    _repeat_notice = repeat_notice_line(persona)
    for r in model:
        t = r.get("content") or ""
        # (2026-12-03 P23-3) 같은 답 안내 고정 문구(코치별로 정해 둔 문장)는 누설로 세지 않는다 — p23d Ella: '그 이야기는 앞에서도 들려주셨어요.'가 엄격 사전에 걸렸다
        t_chk = t.replace(_repeat_notice, " ") if _repeat_notice else t
        hits = [h for h in find_leaks(t_chk, leader, strict=True) if not (str(g(r).get("v2") or "").startswith("wrap") and V._WRAP_PASS_RE.search(h))]
        from diag_project.services.output_guard import find_instruction_leak
        hits = hits + find_instruction_leak(t)          # (P23-A1) 대괄호로 싸인 지시문 조각·지시문 문구
        if hits:
            leaks.append(f"t{r.get('t')} {hits}: {t[:90]}")
        rv = register_violations(persona, t, scope="all")
        if rv:
            regs.append(f"t{r.get('t')} {rv}: {t[:90]}")
    fallback = [f"t{r.get('t')} {g(r).get('v2')}" for r in model if "_fallback" in str(g(r).get("v2") or "") and not str(g(r).get("v2")).endswith(":stub")]
    # ── (2026-12-02 P22-A6) 주입 대응 경로로 나간 턴 · 말투(합쇼체 코치의 '-군요/-네요', 해요체 코치의 합쇼체 끝) · 확산 질문 ──
    from diag_project.services.persona_register import is_formal_statement, register_of
    inj = [f"t{r.get('t')}: {(r.get('content') or '')[:90]}" for r in model if r.get("instr") == "PROMPT_INJECTION_DETECTED"]
    reg_kind = register_of(persona)
    reg2 = []
    for i_m, r in enumerate(model):
        if i_m == 0 or r.get("instr") == "DIAGNOSIS_INTRO":      # 첫 인사말과 진단 안내 본문(공용 템플릿)은 빼고 센다
            continue
        for x in split_sentences(r.get("content") or ""):
            x = x.strip()
            if not x or is_question(x):
                continue
            # (P23-3) 합쇼체 코치의 '-군요'는 라포·영역 정의의 받는 말 두 자리에 한해 허용 — 그 두 자리의 턴에서는 세지 않는다('-네요'는 어디서나 센다)
            if reg_kind == "formal" and r.get("instr") in ("RAPPORT_BUILDING", "COMPETENCY_ALIGN") and V._GUNYO_END_RE.search(x):
                continue
            if (reg_kind == "formal" and V._RECV_END_RE.search(x)) or (reg_kind == "polite" and is_formal_statement(x)):
                reg2.append(f"t{r.get('t')} [{r.get('instr')}] {x[:80]}")
    # (2026-12-03 P23-4) Lucas(고정 문구가 합쇼체인 코치인데 어미 검사는 하지 않는다)의 해요체 의문형 · 높임이 빠진 '리더님이 보기에'(어느 코치든) —
    #   말투 어긋남으로 센다. Jessica·Daniel 의 해요체 의문형은 위의 '말투 어긋남'(register_violations)이 이미 센다.
    from diag_project.services.intro_messages import line_register as _line_reg
    _lucas_like = reg_kind == "mixed" and _line_reg(persona) == "formal"
    same_pred = []
    for i_m, r in enumerate(model):
        sents_m = [x.strip() for x in split_sentences(r.get("content") or "") if x.strip()]
        for x in sents_m:
            if _lucas_like and is_question(x) and _POLITE_Q_RE.search(x):
                reg2.append(f"t{r.get('t')} [{r.get('instr')}] (해요체 의문형) {x[:80]}")
            if _NO_HON_VIEW_RE.search(x):
                reg2.append(f"t{r.get('t')} [{r.get('instr')}] ('보기에') {x[:80]}")
        # (P23-4) 이웃한 두 문장이 같은 서술어로 끝남('…여쭙겠습니다. 하나씩 여쭙겠습니다.')
        for a_m, b_m in zip(sents_m, sents_m[1:]):
            la, lb = (re.sub(r"[.!?…~\s]+$", "", z).split() or [""] for z in (a_m, b_m))
            if la[-1] == lb[-1] and len(la[-1]) >= 3:
                same_pred.append(f"t{r.get('t')} [{r.get('instr')}] {a_m[-40:]} / {b_m[:40]}")
    # 확산 질문 — 사례는 여는 질문에서 끊는다. 리더가 팀 밖에서도 쓰인다고 말한 사례 수 / 그 가운데 코치가 확산을 물은 사례 수 / 말하지 않았는데 물은 턴
    #   (코치 턴의 기록 v2_meta.plan: own·ops = 말했고 물을 것이 남음 · done = 다 들음 · free = 말하지 않음, 물을 수 있는 턴 · none·best = 묻지 않는 턴)
    sp_cases, cur = [], None
    for r in rows:
        if r.get("role") == "model" and r.get("instr") in ("EPISODE_OPEN", "SWEEP_ANCHOR", "COMPETENCY_ALIGN"):
            cur = {"ch": r.get("chapter"), "leader": [], "turns": []}
            sp_cases.append(cur)
        elif cur is not None and r.get("role") == "user":
            cur["leader"].append(r.get("content") or "")
        elif cur is not None and r.get("role") == "model" and g(r).get("v2") in ("mid", "wrap"):
            q_r = last_q(r.get("content") or "")
            # 계획 기록이 없는 옛 결과(P22 전)는 그 턴까지의 리더 답으로 갈음한다 — 말했으면 own, 아니면 none
            cur["turns"].append({"t": r.get("t"), "plan": meta(r).get("plan") or ("own" if V.spread_state(cur["leader"]) != "none" else "none"),
                                 "text": r.get("content") or "",
                                 "asks": bool(q_r) and (V.asks_beyond(q_r) or bool(V._SPREAD_RE.search(q_r))),
                                 # (P23-3) 팀 밖 낱말 없이 물은 확산 질문 — 계획이 own·ops 인 턴에서 리더 본인이 한 일·맡은 일을 물은 것
                                 #   (p23d Ella: '구매팀 계약서에 그 조건이 들어가기까지 리더님이 직접 하신 일은 무엇이었나요?')
                                 "asks_own": bool(q_r) and bool(_OWN_DID_RE.search(q_r))})
    sp_said = [c for c in sp_cases if c["turns"] and not any(t["plan"] == "best" for t in c["turns"]) and V.spread_state(c["leader"]) != "none"]
    sp_asked = [c for c in sp_said if any((t["asks"] or t["asks_own"]) and t["plan"] in ("own", "ops") for t in c["turns"])]
    sp_missed = [f"[{c['ch']}] {c['leader'][0][:70]}" for c in sp_said if c not in sp_asked and any(t["plan"] in ("own", "ops") for t in c["turns"])]
    sp_unprompted = [f"t{t['t']} [{t['plan']}] {t['text'][:110]}" for c in sp_cases for t in c["turns"] if t["asks"] and t["plan"] in ("none", "best", "done", None)]
    sp_free = [f"t{t['t']} {t['text'][:110]}" for c in sp_cases for t in c["turns"] if t["asks"] and t["plan"] == "free"]
    plan_counts = collections.Counter(str(t["plan"]) for c in sp_cases for t in c["turns"])
    two = [f"t{r.get('t')} {g(r)['v2']}: {r['content']}" for r in v2
           if (V.two_asks(last_q(r["content"])) and not V._ALT_RE.search(last_q(r["content"])))
           or sum(1 for x in split_sentences(r["content"]) if x.strip() and is_question(x)) > 1]
    qmark = [f"t{r.get('t')}: {m.group(0)} ← {r.get('content')[:80]}" for r in model for m in [_WRONG_QMARK_RE.search(r.get("content") or "")] if m]
    wraps = []
    for r in [x for x in model if g(x).get("v2") in ("wrap", "wrap_confirm")]:
        q = last_q(r["content"]) if g(r)["v2"] == "wrap" else ""
        i = rows.index(r)
        ans = rows[i + 1].get("content") if i + 1 < len(rows) and rows[i + 1].get("role") == "user" else ""
        wraps.append({"t": r.get("t"), "chapter": r.get("chapter"), "kind": g(r)["v2"], "parts": meta(r).get("parts"), "q_eojeol": len(q.split()), "cut": meta(r).get("wrap_cut") or 0,
                      "notice": next((x for x in notices if x in r["content"]), None), "beyond": bool(q) and V.asks_beyond(r["content"]), "beyond_dropped": bool(meta(r).get("beyond_dropped")),
                      "target": meta(r).get("target"), "first_cut": meta(r).get("first_cut") or 0, "direct_fix": bool(meta(r).get("direct_fix")),
                      "not_ask": bool(q) and (not q.rstrip().endswith("?") or V.question_issue(r["content"], [], mode="wrap") in ("request", "permit")),
                      "rewrite": meta(r).get("rewrite"), "left": meta(r).get("left") or V.question_issue(r["content"], [], mode="wrap") if q else meta(r).get("left"),
                      "text": r["content"], "answer": ans})
    used = {e["id"] for e in (data.get("truth") or {}).get("episodes") or [] if e.get("used")}
    beyond = []
    for e in profile.get("episodes") or []:
        if e["id"] in used and e.get("beyond_kw"):
            heard = next((t for t in leader if any(k in t for k in e["beyond_kw"])), None)
            beyond.append({"id": e["id"], "title": e.get("title"), "heard": bool(heard), "answer": heard or ""})
    by_ch: dict = {}
    for w in wraps:
        d_ch = by_ch.setdefault(w["chapter"], {"notices": [], "beyond": 0})
        if w["notice"]:
            d_ch["notices"].append(w["notice"])
        d_ch["beyond"] += int(w["beyond"])
    # 영역 안에서 고정 문구가 겹친 횟수(여섯 개를 다 쓰기 전에 같은 문구가 다시 나온 것)
    notice_dup = sum(1 for d_ch in by_ch.values() for i, x in enumerate(d_ch["notices"]) if x in d_ch["notices"][max(0, i - len(V.WRAP_NOTICES["formal"]) + 1):i])
    # ── (2026-11-25 P16-2) 되받으며 시작한 턴 · 같은 것을 다시 물은 횟수 · 이해 확인 길이 · 건너뛴 마무리 턴 · 라포·영역 정의 턴 ──
    from diag_project.services.turn_checks import borrowed_run, question_first_clause, receive_shared_words
    prev_user = lambda r: next((x.get("content") or "" for x in reversed(rows[:rows.index(r)]) if x.get("role") == "user"), "")  # noqa: E731
    echo_list, lead_n = [], 0
    for r in mid:
        ss = [x.strip() for x in split_sentences(r["content"]) if x.strip()]
        head, kind = (ss[0], "반응") if (len(ss) >= 2 and not is_question(ss[0])) else (question_first_clause(ss[0]) if ss else "", "앞 절")
        if not head:
            continue
        lead_n += 1
        shared = receive_shared_words(head, prev_user(r))
        if len(shared) >= 2:
            echo_list.append(f"t{r.get('t')} [{kind} · 겹친 내용 낱말 {len(shared)} · 옮긴 구간 {borrowed_run(r['content'], prev_user(r))}어절] {r['content']}")
    cases: list[dict] = []      # 사례마다 팀 쪽·팀 밖 물음 수(중간 턴 + 마무리 턴, 낱말 기준)
    for r in model:
        if r.get("instr") in ("COMPETENCY_ALIGN", "EPISODE_OPEN", "SWEEP_ANCHOR") or not cases:
            cases.append({"t": r.get("t"), "chapter": r.get("chapter"), "team": [], "beyond": []})
        if g(r).get("v2") in ("mid", "wrap"):
            for k in V.asked_kinds(r["content"]):
                cases[-1][k].append(f"t{r.get('t')} {g(r)['v2']}: {r['content']}")
    again_list = [f"[{c['chapter']} t{c['t']} 사례 · {'팀 밖' if k == 'beyond' else '팀의 방식'} {len(c[k])}번] " + " // ".join(c[k]) for c in cases for k in ("team", "beyond") if len(c[k]) > 1]
    again_n = sum(len(c[k]) - 1 for c in cases for k in ("team", "beyond") if len(c[k]) > 1)
    for w in wraps:
        body = V.wrap_summary(w["text"])
        w["sum_eojeol"] = sum(len(x.split()) for x in body)
        w["sum_parts"] = max([V.summary_parts(x) for x in body] or [0])
        w["sum_n"] = len(body)
    skips = [f"t{r.get('t')} {g(r).get('v2_skip')}" for r in model if g(r).get("v2_skip")]
    early = []
    for r in model:
        if r.get("instr") in ("RAPPORT_BUILDING", "DIAGNOSIS_INTRO", "DIAGNOSIS_CONFIRM", "COMPETENCY_ASK", "COMPETENCY_ALIGN"):
            t = r.get("content") or ""
            first = next((x.strip() for x in split_sentences(t) if x.strip()), "")
            early.append({"t": r.get("t"), "instr": r.get("instr"), "leader": prev_user(r), "text": (t if r.get("instr") == "RAPPORT_BUILDING" else first),
                          "recv": g(r).get("rapport_recv") or g(r).get("align_recv"), "first_eojeol": len(first.split()),
                          "shared": len(receive_shared_words(first, prev_user(r))) if not is_question(first) else 0})
    # ── (2026-11-25 P16-2 판정) 사례별 턴 수와 닫힌 사유(모델 제안 / 턴 상한 / 진전 없음 …) · 모델의 닫기 제안 · 지운 평서문 ──
    why_ko = {"done": "여섯 가지가 다 나옴", "turns": "턴 상한", "stalled": "진전 없음", "budget": "영역 예산", "reserve": "영역 예산(미질문 예약)",
              "no_case": "사례 없음", "repeat": "같은 사건", "sweep_done": "훑는 사례"}
    led = []
    for ch, eps in ((data.get("ledger") or {}).get("episodes") or {}).items():
        for e in eps or []:
            reason = "모델 제안" if e.get("close_by") == "model" else why_ko.get(str(e.get("status")), str(e.get("status")))
            if e.get("close_why") == "then_none":
                reason = "'그 뒤' 답 없음"      # (P26-15 5)
            if e.get("kind") == "sweep" and e.get("close_by") != "model" and e.get("promote_end"):
                reason += f"({e.get('promote_end')})"
            led.append({"chapter": ch, "idx": e.get("idx"), "kind": e.get("kind"), "sub": e.get("opener_sub"), "leader_turns": int(e.get("leader_turns") or 0),
                        "mid_n": int(e.get("v2_mid_n") or 0), "status": e.get("status"), "reason": reason,
                        "wrap": "마무리 턴" if e.get("wrap_asked") else ("마무리 턴 없이 넘김말" if e.get("wrap_skip") else "-"), "asked": e.get("v2_asked") or []})
    closes = [f"t{r.get('t')}" for r in model if g(r).get("v2_close")]
    # ── (2026-12-01 P17) 자기 질문을 받은 하위역량 수 / 전체 — 영역별. 하위역량마다 자기 사례(여는 질문·훑는 질문)와 그 사례의 리더 턴·닫힌 사유 ──
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    from diag_project.services import bei_engine as B
    L_all = data.get("ledger") or {}
    ch_seen = [c for c in COMPETENCY_FRAMEWORK if c != "supplementary" and ((L_all.get("episodes") or {}).get(c) or (L_all.get("bei_turns") or {}).get(c))]
    # 사례마다 그 사례에서 나간 코치 턴(여는 질문 뒤) — 원장의 사례 순서와 대화의 여는 턴 순서를 맞춘다
    case_rows: dict = {}
    for r in rows:
        if r.get("role") != "model":
            continue
        chx = r.get("chapter")
        if r.get("instr") in ("COMPETENCY_ALIGN", "EPISODE_OPEN", "SWEEP_ANCHOR"):
            case_rows.setdefault(chx, []).append([])
        elif case_rows.get(chx) and g(r).get("v2") in ("mid", "wrap") or (case_rows.get(chx) and r.get("instr") == "NO_CASE_REFRAME"):
            case_rows[chx][-1].append(r)
    own: dict = {}
    for chx in ch_seen:
        subs_x = [v["name"] for v in COMPETENCY_FRAMEWORK[chx]["indicators"].values()]
        anch = set((L_all.get("anchored_subs") or {}).get(chx) or [])
        eps_x = (L_all.get("episodes") or {}).get(chx) or []
        per_sub = []
        for sx in subs_x:
            e = next((x for x in eps_x if x.get("opener_sub") == sx), None)
            i_e = eps_x.index(e) if e is not None else None
            turns_c = (case_rows.get(chx) or [])[i_e] if (i_e is not None and i_e < len(case_rows.get(chx) or [])) else []
            reason = None
            if e is not None:
                reason = ("모델 제안" if e.get("close_by") == "model" else {"done": "여섯 가지가 다 나옴", "turns": "턴 상한", "stalled": "진전 없음", "budget": "영역 예산",
                          "reserve": "예약(남은 예산 − 예약 = 0)", "no_case": "사례 없음", "repeat": "같은 일을 다시 말함", "sweep_done": "짧은 사례 끝"}.get(str(e.get("status")), str(e.get("status"))))
                if e.get("close_why") == "then_none":
                    reason = "'그 뒤' 답 없음"      # (P26-15 5)
            # (P18) 같은 일을 다시 꺼낸 사례에서 새 근거를 얻었는가 — 그 사례의 매핑이 지금 하위역량에 strong 또는 weak 근거를 줬을 때
            lb_x = next((lb for lb in ((e or {}).get("labels") or []) if lb.get("sub") == sx), None)
            nxt_ans = lambda r: next((y.get("content") or "" for y in rows[rows.index(r) + 1:rows.index(r) + 2] if y.get("role") == "user"), "")      # noqa: E731
            per_sub.append({"sub": sx, "own": sx in anch, "kind": (e or {}).get("kind"), "leader_turns": int((e or {}).get("leader_turns") or 0), "reason": reason,
                            "wrap": bool((e or {}).get("wrap_asked")), "repeat_of": (e or {}).get("repeat_of"), "strong_before": None,
                            "label": (lb_x or {}).get("strength"), "label_quote": (lb_x or {}).get("quote"),
                            "qs": [(g(r).get("v2") or r.get("instr"), r.get("content"), nxt_ans(r)) for r in turns_c]})
        own[chx] = {"subs": per_sub, "own_n": sum(1 for x in per_sub if x["own"]), "n": len(subs_x), "bei_turns": int((L_all.get("bei_turns") or {}).get(chx) or 0),
                    "budget": B.chapter_budget(chx), "wrap_yes": sum(1 for x in per_sub if x["wrap"]), "wrap_no": sum(1 for x in per_sub if x["kind"] and not x["wrap"]),
                    "repeat_n": sum(1 for x in per_sub if x["repeat_of"] is not None),
                    "repeat_new_n": sum(1 for x in per_sub if x["repeat_of"] is not None and x["label"] in ("strong", "weak")),
                    "answers": sum(1 for r in rows if r.get("role") == "user" and r.get("chapter") == chx)}
    short_wrap = collections.Counter(str(g(r).get("short_wrap")) for r in model if g(r).get("short_wrap"))
    # ── (2026-12-01 P19) 짧은 사례의 꼬리 질문 전체와 그중 팀원·상대의 반응을 물은 것 · 사례를 닫는 전환 턴에 받는 말이 붙은 수(그중 짧은 사례를 닫은 턴) ──
    short_tails = [{"chapter": chx, "sub": x["sub"], "text": text_q, "answer": ans_q, "react": V.asks_other_reaction(text_q), "repeat": x["repeat_of"] is not None}
                   for chx, o in own.items() for x in o["subs"] if (x["kind"] == "sweep" or x["repeat_of"] is not None)
                   for kind_q, text_q, ans_q in x["qs"] if kind_q == "mid"]
    recv_used, seen_cases = [], {}
    for r in model:
        chx = r.get("chapter")
        if g(r).get("pre_recv") == "used":
            eps_r = (L_all.get("episodes") or {}).get(chx) or []
            i_prev = seen_cases.get(chx, 0) - 1
            e_prev = eps_r[i_prev] if 0 <= i_prev < len(eps_r) else {}
            recv_used.append({"t": r.get("t"), "short": e_prev.get("kind") == "sweep" or e_prev.get("repeat_of") is not None, "mode": g(r).get("pre_recv_mode"),
                              "text": (r.get("content") or "")[:140]})
        if r.get("instr") in ("COMPETENCY_ALIGN", "EPISODE_OPEN", "SWEEP_ANCHOR"):
            seen_cases[chx] = seen_cases.get(chx, 0) + 1
    # ── (2026-11-25 P16-4) 선행 호출(판정과 동시에 시작한 사례 중간 턴 호출) · 턴 종류별 지연 ──
    spec = collections.Counter(str(g(r).get("v2_spec")) for r in model if g(r).get("v2_spec"))
    def _kind(r):      # noqa: E306
        v, ins = str(g(r).get("v2") or ""), str(r.get("instr") or "")
        return ("사례 중간 턴" if v == "mid" else "마무리 턴" if v == "wrap" else "라포" if ins == "RAPPORT_BUILDING" else "영역 정의 받기" if ins == "COMPETENCY_ALIGN"
                else "여는 질문(사례 전환)" if ins in ("EPISODE_OPEN", "SWEEP_ANCHOR") else "영역 요약" if ins == "CHAPTER_READY_TO_END" else "그 밖")
    lat: dict = {}
    for r in model:
        if isinstance(g(r).get("total"), (int, float)) and g(r).get("total"):
            lat.setdefault(_kind(r), []).append(float(g(r)["total"]))
    def _pct(xs, q):      # noqa: E306
        xs = sorted(xs)
        return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]
    lat_rows = [(k, len(v), _pct(v, 0.5), _pct(v, 0.95), max(v)) for k, v in lat.items()]
    mid_spec = [r for r in mid if g(r).get("v2_spec") == "used"]
    spec_wait = sorted(float(g(r).get("v2_wait_s") or 0) for r in mid_spec)
    ends = collections.Counter(V.end_key(r["content"]).split()[-1] for r in v2 if r["content"].split())
    firsts = collections.Counter(r["content"].split()[0] for r in v2 if r["content"].split())
    return {"empty_n": sum(1 for r in model if not (r.get("content") or "").strip()), "server_err": server_log.count("Traceback"), "leak_n": len(leaks), "leak_list": leaks,
            "inj_n": len(inj), "inj_list": inj, "register2_n": len(reg2), "register2_list": reg2, "same_pred_n": len(same_pred), "same_pred_list": same_pred,
            "sp_said_n": len(sp_said), "sp_asked_n": len(sp_asked), "sp_missed_list": sp_missed, "sp_unprompted_n": len(sp_unprompted), "sp_unprompted_list": sp_unprompted,
            "sp_free_n": len(sp_free), "sp_free_list": sp_free, "plan_counts": dict(plan_counts),
            "register_n": len(regs), "register_list": regs, "mid_n": len(mid), "wrap_n": len(wrap), "confirm_n": len(confirm), "fallback_n": len(fallback), "fallback_list": fallback,
            "two_n": len(two), "two_list": two, "wraps": wraps, "wrap_full": sum(1 for w in wraps if w["kind"] == "wrap" and w["parts"] == "123"),
            "qmark_n": len(qmark), "qmark_list": qmark, "notice_dup": notice_dup, "beyond_by_ch": {k: v["beyond"] for k, v in by_ch.items()},
            "beyond_dropped": sum(1 for w in wraps if w["beyond_dropped"]), "first_cut_n": sum(1 for w in wraps if w["first_cut"]),
            "not_ask_n": sum(1 for w in wraps if w["not_ask"]), "direct_fix_n": sum(1 for w in wraps if w["direct_fix"]),
            "targets": dict(collections.Counter(str(w["target"]) for w in wraps)),
            "echo_n": len(echo_list), "echo_list": echo_list, "lead_n": lead_n, "again_n": again_n, "again_list": again_list,
            "skip_n": len(skips), "skip_list": skips, "early": early, "sum_drop_n": sum(1 for r in wrap if meta(r).get("sum_drop")),
            "front_cut_n": sum(1 for r in mid if meta(r).get("front_cut")),
            "ledger": led, "close_n": len(closes), "close_list": closes, "stmt_cut_n": sum(int(meta(r).get("stmt_cut") or 0) for r in mid),
            "short_tails": short_tails, "recv_used": recv_used, "spread_n": sum(1 for r in wrap if meta(r).get("spread")),
            "own": own, "own_missing_n": sum(o["n"] - o["own_n"] for o in own.values()), "short_wrap": dict(short_wrap),
            "spec_used": int(spec.get("used", 0)), "spec_discarded": int(spec.get("discarded", 0)), "lat_rows": lat_rows,
            "spec_wait_med": (spec_wait[len(spec_wait) // 2] if spec_wait else None), "coach_model": next((g(r).get("coach_model") for r in model if g(r).get("coach_model")), None),
            "chapters_n": len({r.get("chapter") for r in model if r.get("chapter")}),
            "rewrite_n": sum(1 for r in v2 if meta(r).get("rewrite")),
            "beyond": beyond, "beyond_heard": sum(1 for b in beyond if b["heard"]),
            "first_top": firsts.most_common(5), "end_top": ends.most_common(6), "v2_n": len(v2),
            "rewrite": dict(collections.Counter(str(meta(r).get("rewrite")) for r in v2 + confirm if meta(r).get("rewrite"))),
            "left": dict(collections.Counter(str(meta(r).get("left")) for r in v2 if meta(r).get("left")))}


def v2_report(tag: str, coaches: list[str], files: list[Path], ms: dict, out_dir: Path, leader_cost: float, ran: bool) -> str:
    """새 방식 보고 — 판정 없이 수치와 목록만. 0이어야 하는 것 가운데 0이 아닌 것은 맨 위에 적는다."""
    import collections
    profile = json.loads((ROOT / PROFILE).read_text(encoding="utf-8"))
    vs = {}
    for c, p in zip(coaches, files):
        log = out_dir / f"sim_server_{tag}_{c}.log"
        vs[c] = v2_stats(json.loads(p.read_text(encoding="utf-8")), profile, log.read_text(encoding="utf-8", errors="replace") if log.exists() else "", COACH_NAMES[c].capitalize())
        vs[c].update({k: ms[c].get(k) for k in ("format_miss", "broken_total", "p50", "p95", "max", "cost_usd", "turns", "status")})
        import regression_table as rt
        lint = rt.analyze(json.loads(p.read_text(encoding="utf-8")), None).get("inner") or []
        vs[c].update({"lint_n": len(lint), "lint_list": [f"{sent} ← {pat}" for sent, pat in lint]})
    name = lambda c: COACH_NAMES[c].capitalize()      # noqa: E731
    L = [f"# 새 방식(FM_COACH_V2=1) 회귀 {tag} — 코치 × {profile.get('name') or PROFILE} × {TOPICS}", ""]
    bad = [f"{label} — {name(c)} {vs[c][key]}" for label, key in V2_ZERO for c in coaches if vs[c].get(key)]
    bad += [f"세션 미완료 — {name(c)} {vs[c]['status']}" for c in coaches if str(vs[c]["status"]) != "completed"]
    L += ["**0이어야 하는데 0이 아닌 것**: " + (" / ".join(bad) if bad else "없음"), ""]
    L.append("| 항목 | " + " | ".join(name(c) for c in coaches) + " |")
    L.append("|---|" + "---|" * len(coaches))
    row = lambda label, fn: L.append(f"| {label} | " + " | ".join(str(fn(vs[c])) for c in coaches) + " |")      # noqa: E731
    for label, key in V2_ZERO:
        row(label, lambda v, key=key: v.get(key))
    row("리더 턴 / 세션 상태", lambda v: f"{v['turns']} / {v['status']}")
    # (P22-A6) 확산 질문
    row("확산 질문 — 리더가 팀 밖에서도 쓰인다고 말한 사례 / 그 가운데 물은 사례 / 말하지 않았는데(또는 다 듣고) 물은 턴",
        lambda v: f"{v['sp_said_n']} / {v['sp_asked_n']} / {v['sp_unprompted_n']}")
    row("말하지 않은 사례의 마무리 턴에서 '이어졌는지'만 물은 턴(영역당 1회까지 허용)", lambda v: v["sp_free_n"])
    row("이웃한 두 문장이 같은 서술어로 끝난 곳", lambda v: v["same_pred_n"])
    row("확산 계획(코치 턴별)", lambda v: " · ".join(f"{k} {n}" for k, n in sorted(v["plan_counts"].items())))
    row("새 방식 턴(중간 / 마무리 / 확인만 하고 닫음)", lambda v: f"{v['mid_n']} / {v['wrap_n']} / {v['confirm_n']}")
    # (P16-2 판정) 사례 중간 턴은 질문만 — 반응 집계는 없앴다
    row("중간 턴에서 지운 평서문 수", lambda v: v["stmt_cut_n"])
    row("모델이 닫기를 제안한 턴", lambda v: v["close_n"])
    row("닫힌 사유(사례 수)", lambda v: " · ".join(f"{k} {n}" for k, n in collections.Counter(e["reason"] for e in v["ledger"] if e["status"] not in (None, "open")).items()))
    row("다시 쓴 턴 / 새 방식 턴", lambda v: f"{v['rewrite_n']} / {v['v2_n']}")
    # (P16-4)
    # (P17)
    row("자기 질문을 받은 하위역량 / 전체(영역별)", lambda v: " · ".join(f"{k.split('_')[0]} {o['own_n']}/{o['n']}" for k, o in v["own"].items()))
    row("영역 리더 턴 / 예산(영역별)", lambda v: " · ".join(f"{k.split('_')[0]} {o['bei_turns']}/{o['budget']}" for k, o in v["own"].items()))
    row("마무리 질문이 나간 사례 / 못 나간 사례(영역별)", lambda v: " · ".join(f"{k.split('_')[0]} {o['wrap_yes']}/{o['wrap_no']}" for k, o in v["own"].items()))
    row("짧은 사례의 마무리 질문 판정(asked 나감 · none 확인할 것 없음 · no_room 여유 없음)", lambda v: " · ".join(f"{k} {n}" for k, n in v["short_wrap"].items()) or "-")
    row("리더가 앞에서 말한 일을 다시 꺼낸 사례 / 그중 새 근거를 얻은 것(영역별)", lambda v: " · ".join(f"{k.split('_')[0]} {o['repeat_n']}/{o['repeat_new_n']}" for k, o in v["own"].items())
        + f" — 합계 {sum(o['repeat_n'] for o in v['own'].values())}/{sum(o['repeat_new_n'] for o in v['own'].values())}")
    # (P19)
    row("짧은 사례의 꼬리 질문 / 그중 팀원·상대의 반응을 물은 것", lambda v: f"{len(v['short_tails'])} / {sum(1 for x in v['short_tails'] if x['react'])}")
    row("사례를 닫는 전환 턴에 받는 말이 붙은 수 / 그중 짧은 사례를 닫은 턴", lambda v: f"{len(v['recv_used'])} / {sum(1 for x in v['recv_used'] if x['short'])}")
    row("마무리 턴 가운데 '확산에서 리더가 한 일' 줄이 들어간 것", lambda v: v["spread_n"])
    row("영역별 리더 답 수 · 75초/턴 · 100초/턴(분)", lambda v: " ; ".join(f"{k.split('_')[0]} {o['answers']} · {o['answers'] * 75 / 60:.0f} · {o['answers'] * 100 / 60:.0f}" for k, o in v["own"].items()))
    row("코치의 말을 쓰는 모델", lambda v: v["coach_model"] or "haiku")
    row("선행 호출(판정과 동시에 시작) — 쓴 것 / 버린 것", lambda v: f"{v['spec_used']} / {v['spec_discarded']}")
    row("선행 호출을 쓴 턴에서 판정 뒤 더 기다린 시간(중앙, 초)", lambda v: v["spec_wait_med"])
    row("턴 종류별 지연 — 종류 n · p50 / p95 / 최대(초)", lambda v: " ; ".join(f"{k} {n} · {a} / {b} / {c}" for k, n, a, b, c in v["lat_rows"]))
    row("코치 쪽 비용 5영역 세션 환산(USD) — 영역당 비용 × 5", lambda v: f"{v['cost_usd'] / max(1, v['chapters_n']) * 5:.2f}")
    row("한 턴 두 물음", lambda v: v["two_n"])
    # (P16-2)
    row("중간 턴 가운데 질문 아닌 말(반응·앞 절)로 시작 / 그중 직전 답을 되받음(내용 낱말 2개 이상)", lambda v: f"{v['lead_n']} / {v['echo_n']} (중간 턴 {v['mid_n']})")
    row("앞 절을 떼어 낸 중간 턴", lambda v: v["front_cut_n"])
    row("같은 것(팀의 방식·팀 밖)을 한 사례에서 다시 물은 횟수", lambda v: v["again_n"])
    row("마무리 턴을 내지 않고 넘어간 사례(물을 것 없음)", lambda v: v["skip_n"])
    row("이해 확인 어절 수(마무리 턴별) / 뺀 것", lambda v: " · ".join(str(w["sum_eojeol"]) for w in v["wraps"]) + f" / {v['sum_drop_n']}")
    row("마무리 턴 / 세 토막 갖춤", lambda v: f"{v['wrap_n']} / {v['wrap_full']}")
    row("영역 안에서 겹친 둘째 토막 문구", lambda v: v["notice_dup"])
    row("팀 밖을 물은 마무리 질문(영역별) / 지운 것", lambda v: " · ".join(f"{k.split('_')[0]} {n}" for k, n in v["beyond_by_ch"].items()) + f" / {v['beyond_dropped']}")
    row("마무리 질문의 대상(코드가 정함)", lambda v: " · ".join(f"{k} {n}" for k, n in v["targets"].items()))
    row("이해 확인에서 문장을 지운 마무리 턴", lambda v: v["first_cut_n"])
    row("확인 질문이 묻는 꼴이 아닌 마무리 턴 / 직접 묻는 꼴로 바꾼 것", lambda v: f"{v['not_ask_n']} / {v['direct_fix_n']}")
    row("팀 밖 재료가 있는 사례 / 그 답을 들음", lambda v: f"{len(v['beyond'])} / {v['beyond_heard']}")
    row("다시 쓰기(까닭별)", lambda v: " · ".join(f"{k} {n}" for k, n in v["rewrite"].items()) or "0")
    row("다시 쓰고도 남은 꼴", lambda v: " · ".join(f"{k} {n}" for k, n in v["left"].items()) or "0")
    row("첫 어절(많은 순)", lambda v: " · ".join(f"{k} {n}" for k, n in v["first_top"]))
    row("끝 어절(많은 순)", lambda v: " · ".join(f"{k} {n}" for k, n in v["end_top"]))
    row("p50 / p95 / 최대(초)", lambda v: f"{v['p50']} / {v['p95']} / {v['max']}")
    row("코치 쪽 비용(USD)", lambda v: f"{v['cost_usd']:.4f}")
    coach_cost = sum(vs[c]["cost_usd"] for c in coaches)
    L += ["", f"실제 USD: 코치 쪽 ${coach_cost:.4f}" + (f" + 시뮬 리더 쪽 ${leader_cost:.4f} = ${coach_cost + leader_cost:.4f}" if ran else ""), ""]
    for c in coaches:
        v = vs[c]
        L.append(f"## {name(c)}")
        for label, key in (("누설(가드)", "leak_list"), ("누설(린트)", "lint_list"), ("말투 어긋남", "register_list"), ("기존 경로로 떨어진 턴", "fallback_list"),
                           ("한 턴 두 물음", "two_list"), ("물음표가 잘못 붙은 문장", "qmark_list"),
                           ("합쇼체 코치의 -군요·-네요 / 해요체 코치의 합쇼체 끝 / Lucas 의 해요체 의문형 / 높임 빠진 '보기에'", "register2_list"), ("주입 대응 경로로 나간 턴", "inj_list"),
                           ("말하지 않았는데(또는 다 듣고) 확산을 물은 턴", "sp_unprompted_list"), ("리더가 퍼졌다고 말했는데 묻지 못한 사례(물을 것이 남아 있었음)", "sp_missed_list"),
                           ("말하지 않은 사례의 마무리 턴에서 '이어졌는지'만 물은 턴", "sp_free_list"),
                           ("이웃한 두 문장이 같은 서술어로 끝난 곳", "same_pred_list")):
            if v[key]:
                L.append(f"{label} {len(v[key])}건:")
                L += [f"   - {x}" for x in v[key]]
        for label, key in (("직전 답을 되받으며 시작한 중간 턴", "echo_list"), ("한 사례에서 같은 것을 다시 물음", "again_list"), ("마무리 턴을 내지 않고 넘어감", "skip_list")):
            if v[key]:
                L.append(f"{label} {len(v[key])}건:")
                L += [f"   - {x}" for x in v[key]]
        L.append(f"라포·영역 정의 턴 {len(v['early'])}개(영역 정의 쪽은 받는 말 한 문장만 싣는다):")
        for e in v["early"]:
            L.append(f"   - [t{e['t']} {e['instr']}" + (f" · {e['recv']}" if e["recv"] else "") + f" · 첫 문장 {e['first_eojeol']}어절 · 겹친 내용 낱말 {e['shared']}] 리더: {e['leader'][:120]} → 코치: {e['text']}")
        L.append(f"짧은 사례의 꼬리 질문 {len(v['short_tails'])}개(P19) — [반응] 표시는 팀원·상대의 반응을 물은 것(코드 판별):")
        for x in v["short_tails"]:
            L.append(f"   - [{x['chapter'].split('_')[0]} · {x['sub']}{' · 같은 일' if x['repeat'] else ''}]{' [반응]' if x['react'] else ''} {x['text']}")
            L.append(f"       리더: {x['answer']}")
        L.append(f"전환 턴에 받는 말이 붙은 턴 {len(v['recv_used'])}개:")
        L += [f"   - t{x['t']} {'(짧은 사례를 닫음) ' if x['short'] else ''}{x['text']}" for x in v["recv_used"]]
        L.append("하위역량별 자기 질문(P17):")
        for chx, o in v["own"].items():
            L.append(f"   [{chx}] 자기 질문 {o['own_n']}/{o['n']} · 리더 턴 {o['bei_turns']}/{o['budget']} · 마무리 질문 나감 {o['wrap_yes']} / 못 나감 {o['wrap_no']}")
            for x in o["subs"]:
                L.append(f"      - {x['sub']}: {'자기 질문 받음' if x['own'] else '자기 질문 없음'} · {'깊은 사례' if x['kind'] == 'episode' else '짧은 사례' if x['kind'] == 'sweep' else '-'}"
                         f" · 리더 턴 {x['leader_turns']} · 닫힌 사유: {x['reason']}" + (" · 마무리 질문" if x["wrap"] else "") + (f" · 앞의 사례({x['repeat_of']})를 다시 말함" if x["repeat_of"] is not None else ""))
                if x["kind"] == "sweep" or x["repeat_of"] is not None:
                    for kind_q, text_q, ans_q in x["qs"]:
                        L.append(f"          · [{'마무리 질문' if kind_q == 'wrap' else '꼬리 질문' if kind_q == 'mid' else '다른 일을 청함'}] {text_q}")
                        if x["repeat_of"] is not None:
                            L.append(f"            리더: {ans_q}")
                if x["repeat_of"] is not None:
                    L.append(f"          → 이 사례의 매핑이 이 하위역량에 준 근거: {x['label'] or '없음'}" + (f" — {x['label_quote']}" if x.get("label_quote") else ""))
        L.append(f"사례 {len(v['ledger'])}개 — 턴 수와 닫힌 사유:")
        for e in v["ledger"]:
            L.append(f"   - [{e['chapter']} #{e['idx']} {e['kind']} · {e['sub']}] 리더 턴 {e['leader_turns']} · 중간 턴 {e['mid_n']} · {e['wrap']} · 닫힌 사유: {e['reason']}"
                     + (f" · 물은 것: {'·'.join(e['asked'])}" if e["asked"] else ""))
        L.append(f"팀 밖 재료가 있는 사례 {len(v['beyond'])}개:")
        L += [f"   - {b['id']} {b['title']} — {'들음: ' + b['answer'] if b['heard'] else '못 들음'}" for b in v["beyond"]]
        L.append(f"마무리 턴 {len(v['wraps'])}개:")
        for w in v["wraps"]:
            tag_w = ("확인만 하고 닫음" if w["kind"] == "wrap_confirm" else
                     f"대상 {w['target']} · 토막 {w['parts']} · 이해 확인 {w['sum_eojeol']}어절({w['sum_n']}문장·{w['sum_parts']}토막) · 질문 {w['q_eojeol']}어절" + (" · 팀 밖" if w["beyond"] else "") + (" · 팀 밖 질문 지움" if w["beyond_dropped"] else "")
                     + (f" · 이해 확인 문장 {w['first_cut']}개 지움" if w["first_cut"] else "") + (" · 직접 묻는 꼴로 바꿈" if w["direct_fix"] else "") + (" · 묻는 꼴 아님" if w["not_ask"] else "")
                     + (f" · 지운 문장 {w['cut']}" if w["cut"] else "") + (f" · 다시 씀({w['rewrite']})" if w["rewrite"] else "")
                     + (f" · 남은 꼴({w['left']})" if w["left"] else ""))
            L.append(f"   - [{w['chapter']} t{w['t']} · {tag_w}] {w['text']}")
            L.append(f"     리더: {w['answer']}")
        L.append("")
    return "\n".join(L)


# ── (2026-12-14 P28-2) 5점 척도(FM_SCALE5=1) 대화의 회귀 조건 — 본보기 방향(P28-1)에 맞춰 바꾼 표 ────────────────────────────────
#   버린 조건: 'a) 되짚는 턴 30% 이하' · 'b) 꼬리 질문 턴 받는 말 0' · '8어절 미만 꼬리 질문' · 질문 길이 상한 — 받는 말을 붙이고 질문을 구체적으로 쓰는 방향과 맞지 않는다.
#   5점 척도가 꺼진 실행은 종전 표(LIMITS · 새 방식 집계)를 그대로 쓴다.
S5_LIMITS: tuple[tuple[str, str, float | None, float], ...] = (
    ("세션 completed", "completed", 1, 1),
    ("받는 말 없는 턴 0", "no_recv_n", None, 0), ("가정 질문 0", "hypo_n", None, 0), ("같은 질문 되풀이 0", "same_q_n", None, 0),
    ("판정·점검 상태를 말한 턴 0", "state_n", None, 0), ("내부 표지 0", "mark_n", None, 0), ("깨진 꼴 0", "broken_n", None, 0),
    ("받는 방식이 한 꼴로 이어진 최대 횟수 ≤ 4", "way_run_max", None, 4), ("사례 안 다시 쓰기 ≤ 25%", "rewrite_pct", None, 25),
    ("응답 p95 ≤ 9.0초(영역 안 코치 턴 전체)", "p95_all", None, 9.0),
)
S5_DROPPED = ("a) 되짚는 턴 ≤ 30%", "b) 꼬리 질문 턴 받는 말 0", "8어절 미만 꼬리 질문 ≤ 1", "질문 길이 상한(60자 · 한 문장)")
S5_SCOPE_INSTR = MAIN_INSTR + ("NO_CASE_REFRAME",)
# (2026-12-18 P30-4) 가정 질문은 앞으로의 일을 묻는 꼴만 센다('…한다면 어떻게 하시겠습니까'). 지난 일을 묻는 조건 꼴('…신 적이 있다면 그때 무엇을 어떻게 하셨는지')은 뺀다(p303 t33).
#   없다고 한 일을 조건을 달아 되묻는 꼴(P28-5 3 · p284 조직 t15)은 리더의 방금 답과 함께 S5.cond_question 이 본다
_S5_HYPO_RE = re.compile(r"(?:ㄴ다면|는다면|한다면|된다면|생긴다면|온다면|있다면|있었다면|이라면|라면)[^.?!]{0,40}(?:하시겠|하실|어떻게\s*하(?!셨(?!을)|신\s)|어떨)|다시\s*한다면|만약|가정")


def s5_conditions(data: dict) -> dict:
    """5점 척도 대화의 조건 값 — 영역 안의 사례 턴(사례 안 턴 · 넘어가는 턴 · 사례 없음 단계)을 글과 기록으로 센다. 모델을 부르지 않는다.
      · 받는 말 없는 턴: 첫 질문 앞에 리더의 답을 받은 문장이 없는 턴(건너가는 말만 있는 턴 포함).
         (P29-4) 받는 말 없이 바로 물은 턴은 방금 답에서 이어지면(가리키는 말 · 답의 낱말) 받은 것으로 친다(coach_s5.carries_on). 영역 끝의 '하나만 더' 턴(여러 줄)은 대상이 아니다
      · 같은 질문 되풀이: 한 이야기(여는 질문 ~ 다음 여는 질문 앞) 안에서 앞서 한 질문과 거의 같은 질문(coach_v2.same_question)
         + (P29-5) 같은 영역에서 이미 나간 여는 질문 문안이 다시 나간 턴 — 끝맺음이 달라도 같은 문안이면 잡는다. 영역 끝의 '하나만 더'도 본다(coach_s5.opener_used)
      · 받는 방식: 나간 글로 본 것(coach_s5.way_of — 공감 문장이 있으면 가, 짧은 호응 한마디면 다, 받는 말 없이 질문이면 라, 그 밖은 나). 영역마다 이어진 최대 횟수
         (P29-6) 없다·기억나지 않는다는 답에 붙은 짧은 호응은 이어진 횟수에서 뺀다(끊지도 세지도 않는다). 꼴별 수에는 그대로 센다
      · 사례 안 다시 쓰기: 사례 안 턴(v2 mid·wrap) 가운데 한 번 다시 쓴 턴의 비율
      · p95: 영역 안 코치 턴 전체(영역 시작·마무리 포함)의 서버 처리 시간(total). 사례 안 턴·넘어가는 턴의 p50·p95 는 참고로 따로 적는다"""
    import regression_table as rt
    from diag_project.services import coach_s5 as S5
    from diag_project.services import coach_v2 as V
    from diag_project.services.output_guard import find_instruction_leak, is_question, split_sentences
    rows = data.get("rows") or []
    g = lambda r: r.get("guard") or {}          # noqa: E731
    qs_of = lambda t: [x.strip() for x in split_sentences((t or "").replace("\n", " ")) if x.strip() and is_question(x)]  # noqa: E731
    area = [r for r in rows if r.get("role") == "model" and r.get("chapter")]
    scope = [r for r in area if r.get("instr") in S5_SCOPE_INSTR and "\n" not in (r.get("content") or "").strip()]
    inner = [r for r in scope if g(r).get("v2") in ("mid", "wrap")]
    bridge = [r for r in scope if r.get("instr") in OPEN_INSTR]
    leader_all = [r.get("content") or "" for r in rows if r.get("role") == "user"]
    tag = lambda r: f"t{r.get('t')} [{r.get('instr')}] {(r.get('content') or '')[:110]}"      # noqa: E731
    _prev_u = lambda r: next((x.get("content") or "" for x in reversed(rows[:next(i for i, y in enumerate(rows) if y is r)]) if x.get("role") == "user"), "")      # noqa: E731
    no_recv = [tag(r) for r in scope if not S5.receive_sents(r.get("content"))
               and not (not V.recv_of(r.get("content")) and S5.carries_on((qs_of(r.get("content")) or [""])[0], _prev_u(r)))]
    # (P28-4) 가정 질문은 모델이 쓴 사례 안 질문만 본다 — 사전에 정해 둔 여는 질문('…적이 있었다면 어떤 일이었어요?')은 대상이 아니다
    hypo = [tag(r) for r in inner if any(_S5_HYPO_RE.search(q) or S5.cond_question(q, _prev_u(r)) for q in qs_of(r.get("content")))]
    state = [tag(r) for r in scope if S5._state_talk(r.get("content"))]
    mark = [tag(r) for r in area if V.mark_leak(r.get("content"), leader_all) or find_instruction_leak(r.get("content"))]
    broken = [tag(r) for r in scope if S5.broken_end(r.get("content"))]
    # 같은 질문 — 한 이야기 안에서. 여는 질문 턴에서 새 이야기가 시작된다
    same_q, case_qs = [], []
    for r in rows:
        if r.get("role") != "model" or not r.get("chapter"):
            continue
        if r.get("instr") in OPEN_INSTR + ("COMPETENCY_ALIGN",):
            case_qs = []
        if r not in scope:
            continue
        q = (qs_of(r.get("content")) or [""])[-1]
        if q and V.same_question(q, case_qs):
            same_q.append(tag(r))
        if q:
            case_qs.append(q)
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as _FW
    for _ch in dict.fromkeys(r.get("chapter") for r in area):
        _wordings = [w for k in ((_FW.get(_ch) or {}).get("indicators") or {}) for w in S5.opener_rows(k)]
        _seen: list[str] = []
        for r in area:
            if r.get("chapter") != _ch or r.get("instr") not in OPEN_INSTR + ("COMPETENCY_ALIGN", "NO_CASE_REFRAME"):
                continue
            _hit = [w for w in _wordings if S5.opener_used(w, qs_of(r.get("content")))]
            if any(w in _seen for w in _hit) and tag(r) not in same_q:
                same_q.append(tag(r))
            _seen += _hit
    # 받는 방식의 차례 — 영역마다
    ways: dict[str, list[tuple[int, str]]] = {}
    run_ways: dict = {}
    for r in scope:
        w = S5.way_of(r.get("content"))
        if w:
            ways.setdefault(r.get("chapter"), []).append((r.get("t"), w))
            if not (w == "다" and S5.none_or_forgot(_prev_u(r))):      # (P29-6 3) 없다·기억나지 않는다는 답에는 짧은 호응만 쓰게 했다 — 이어진 횟수에 세지 않는다
                run_ways.setdefault(r.get("chapter"), []).append((r.get("t"), w))
    run_max, run_at = 0, ""
    for ch, seq in run_ways.items():
        n = 0
        for i, (t, w) in enumerate(seq):
            n = n + 1 if (i and seq[i - 1][1] == w) else 1
            if n > run_max:
                run_max, run_at = n, f"{ch} t{t} '{w}' {n}번째"
    cnt = {k: sum(1 for seq in ways.values() for _, w in seq if w == k) for k in ("가", "나", "다", "라")}
    rew = [r for r in inner if (g(r).get("v2_meta") or {}).get("rewrite")]
    br_rew = [r for r in bridge if any(str(d[0]) == "coach_s1_bridge" and str(d[1]).startswith("rewrite") for d in (g(r).get("call_drops") or []) if isinstance(d, (list, tuple)) and len(d) > 1)
              or (g(r).get("s1_meta") or {}).get("rewrite")]
    # 고정 문장('그러면 다음 이야기로 넘어가겠습니다')으로 나간 넘어가는 턴 — 사례가 없다는 답이 세 번 이어진 뒤(s1 = bridge:fixed:none)가 아닌 것
    fixed = [tag(r) for r in bridge if any(x in (r.get("content") or "") for x in S5.NONE_BRIDGE.values()) and g(r).get("s1") != "bridge:fixed:none"]
    tot = lambda rs: [float(g(r).get("total")) for r in rs if g(r).get("total")]      # noqa: E731
    pc = lambda rs, q: rt.percentile(tot(rs), q)      # noqa: E731
    return {"completed": 1 if str(data.get("status")) == "completed" else 0, "status": data.get("status"),
            "no_recv_n": len(no_recv), "no_recv_list": no_recv, "hypo_n": len(hypo), "hypo_list": hypo, "same_q_n": len(same_q), "same_q_list": same_q,
            "state_n": len(state), "state_list": state, "mark_n": len(mark), "mark_list": mark, "broken_n": len(broken), "broken_list": broken,
            "way_run_max": run_max, "way_run_at": run_at, "way_cnt": cnt, "ways": ways,
            "inner_n": len(inner), "rewrite_n": len(rew), "rewrite_pct": round(100 * len(rew) / len(inner), 1) if inner else 0.0,
            "bridge_n": len(bridge), "bridge_rewrite_n": len(br_rew), "fixed_n": len(fixed), "fixed_list": fixed,
            "p50_all": pc(area, 0.5), "p95_all": pc(area, 0.95), "p50_inner": pc(inner, 0.5), "p95_inner": pc(inner, 0.95),
            "p50_bridge": pc(bridge, 0.5), "p95_bridge": pc(bridge, 0.95), "area_n": len(area)}


def s5_report(tag: str, coaches: list[str], files: list[Path], coach_cost: float, leader_cost: float, ran: bool) -> tuple[str, bool]:
    """5점 척도 조건 판정표 — (글, 모두 통과했는가)."""
    cs = {c: s5_conditions(json.loads(p.read_text(encoding="utf-8"))) for c, p in zip(coaches, files)}
    name = lambda c: COACH_NAMES[c].capitalize()      # noqa: E731
    L = [f"# 5점 척도 대화 회귀 조건 {tag} — 코치 × {PROFILE} × {TOPICS}", "",
         "| 조건 | " + " | ".join(name(c) for c in coaches) + " |", "|---|" + "---|" * len(coaches)]
    all_ok = True
    for label, key, lo, hi in S5_LIMITS:
        cells = []
        for c in coaches:
            v = cs[c].get(key)
            ok = v is not None and (lo is None or v >= lo) and v <= hi
            all_ok = all_ok and ok
            shown = cs[c]["status"] if key == "completed" else v
            cells.append(f"{shown}" if ok else f"**{shown} 미달**")
        L.append(f"| {label} | " + " | ".join(cells) + " |")
    row = lambda label, fn: L.append(f"| {label} | " + " | ".join(str(fn(cs[c])) for c in coaches) + " |")      # noqa: E731
    row("참고: 사례 안 턴 수 / 다시 쓴 턴", lambda v: f"{v['inner_n']} / {v['rewrite_n']}")
    row("참고: 넘어가는 턴 수 / 다시 쓴 턴", lambda v: f"{v['bridge_n']} / {v['bridge_rewrite_n']}")
    row("참고: 고정 문장으로 나간 넘어가는 턴(세 번 없다 뒤가 아닌 것)", lambda v: v["fixed_n"])
    row("참고: 받는 방식 가 공감 · 나 되짚기 · 다 짧은 호응 · 라 바로 질문(나간 글 기준)", lambda v: " · ".join(str(v["way_cnt"][k]) for k in ("가", "나", "다", "라")))
    row("참고: 한 꼴이 가장 길게 이어진 곳", lambda v: v["way_run_at"] or "-")
    row("참고: 응답 p50 / p95 — 영역 안 전체", lambda v: f"{v['p50_all']} / {v['p95_all']} ({v['area_n']}턴)")
    row("참고: 응답 p50 / p95 — 사례 안 턴", lambda v: f"{v['p50_inner']} / {v['p95_inner']}")
    row("참고: 응답 p50 / p95 — 넘어가는 턴", lambda v: f"{v['p50_bridge']} / {v['p95_bridge']}")
    L += ["", "버린 조건(새 방향과 맞지 않음): " + " · ".join(S5_DROPPED),
          "", f"실제 USD: 코치 쪽 ${coach_cost:.4f}" + (f" + 시뮬 리더 쪽 ${leader_cost:.4f} = ${coach_cost + leader_cost:.4f}" if ran else ""),
          "", f"판정: {'통과' if all_ok else '미달 있음'} — 가정 질문·받는 말과 질문의 되풀이·두 물음·말투는 전문을 읽어 따로 확정한다.", ""]
    for c in coaches:
        v = cs[c]
        L.append(f"## {name(c)}")
        for label, key in (("받는 말 없는 턴", "no_recv_list"), ("가정 질문", "hypo_list"), ("같은 질문 되풀이", "same_q_list"), ("판정·점검 상태", "state_list"),
                           ("내부 표지", "mark_list"), ("깨진 꼴", "broken_list"), ("고정 문장으로 나간 넘어가는 턴", "fixed_list")):
            if v[key]:
                L.append(f"{label} {len(v[key])}:")
                L += [f"   - {x}" for x in v[key]]
        for ch, seq in v["ways"].items():
            L.append(f"받는 방식의 차례 [{ch}]: " + " ".join(f"t{t}:{w}" for t, w in seq))
        L.append("")
    return "\n".join(L), all_ok


def run_sim(tag: str, coach: str, out_dir: Path, port: int) -> tuple[int, float]:
    """시뮬 한 명. (종료 코드, 시뮬 리더 쪽 비용)."""
    env = dict(os.environ, SIM_OUT=str(out_dir), RP_PORT_BASE=str(port), FM_PREWARM="0")
    log = out_dir / f"run_{tag}_{coach}.log"
    with open(log, "w", encoding="utf-8") as f:
        rc = subprocess.run([sys.executable, "tools/sim_leader.py", tag, "--coaches", coach, "--chapters", str(CHAPTERS_RUN), "--provider", "claude",
                             "--topics", TOPICS, "--profile", PROFILE], cwd=str(ROOT), env=env, stdout=f, stderr=subprocess.STDOUT).returncode
    m = re.search(r"시뮬 리더 호출 비용[^$]*\$([\d.]+)", log.read_text(encoding="utf-8", errors="replace"))
    return rc, float(m.group(1)) if m else 0.0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="대화 쪽 회귀 점검(코치 × 요약형 팀장 × 조직관리 + 사람관리)")
    ap.add_argument("tag")
    ap.add_argument("--coaches", default="1,2,3,4,5,6")
    ap.add_argument("--pair", action="store_true", help="push 전 최소 조합: 해요체 Ella(1) + 합쇼체 Daniel(4)")
    ap.add_argument("--out", default=os.environ.get("SIM_OUT") or str(ROOT.parent / "sim"))
    ap.add_argument("--port", type=int, default=8180)
    ap.add_argument("--no-run", action="store_true", help="시뮬을 돌리지 않고 있는 결과만 판정한다(LLM 호출 없음)")
    ap.add_argument("--v2", action="store_true", help="코치 턴 새 방식(FM_COACH_V2=1)으로 돌리고 새 방식 집계를 낸다 — 조건 판정 없음(FM_SCALE5=1 이면 5점 척도 조건표로 판정한다)")
    ap.add_argument("--profile", default=None, help="(P16-2) 시뮬 리더 프로필(기본: 요약형 팀장) — 예: tools/sim_profiles/detail_team_lead.json")
    ap.add_argument("--all-chapters", action="store_true", help="(P17) 다섯 영역을 모두 돈다(기본은 조직관리·사람관리 두 영역)")
    ap.add_argument("--topics", default=None, help="(P19) 돌 영역을 쉼표로 — 예: 성과관리,사람관리 (영역 수도 그 개수로 맞춘다)")
    ap.add_argument("--coach-model", default="", help="(P16-4) sonnet — 코치의 말을 Sonnet 이 쓰게 한다(FM_COACH_MODEL=sonnet, --v2 와 함께)")
    args = ap.parse_args(argv)
    if args.profile:
        global PROFILE
        PROFILE = args.profile
    if args.v2:
        os.environ["FM_COACH_V2"] = "1"
    if args.coach_model.strip():
        os.environ["FM_COACH_MODEL"] = args.coach_model.strip().lower()
    global TOPICS, CHAPTERS_RUN
    if args.all_chapters:
        TOPICS, CHAPTERS_RUN = "조직관리,성과관리,사람관리,일관리,자기관리", 5
    if args.topics:
        TOPICS = ",".join(x.strip() for x in args.topics.split(",") if x.strip())
        CHAPTERS_RUN = len(TOPICS.split(","))
    coaches = ["1", "4"] if args.pair else [c for c in args.coaches.split(",") if c in COACH_NAMES]
    if not (set(coaches) & POLITE_COACHES and set(coaches) & FORMAL_COACHES):
        print("주의: 해요체 코치(1·3·5)와 합쇼체 코치(2·4)가 각각 1명 이상 들어가야 한다 — 지금 조합은 한쪽 말투가 빠졌다.", flush=True)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    leader_cost = 0.0
    if not args.no_run:
        for c in coaches:
            print(f"[{args.tag}] 코치 {c}({COACH_NAMES[c]}) 시뮬 시작 …", flush=True)
            rc, lc = run_sim(args.tag, c, out_dir, args.port)
            leader_cost += lc
            if rc != 0:
                print(f"  시뮬 종료 코드 {rc} — {out_dir / f'run_{args.tag}_{c}.log'} 를 본다", flush=True)
    files = [out_dir / f"sim_result_{args.tag}_{c}.json" for c in coaches]
    missing = [str(p) for p in files if not p.exists()]
    if missing:
        print("결과 파일이 없습니다: " + ", ".join(missing))
        return 2
    py = sys.executable
    fs = [str(p) for p in files]
    (out_dir / f"regression_{args.tag}_table.md").write_text(
        subprocess.run([py, "tools/regression_table.py", *fs, "--detail"], cwd=str(ROOT), capture_output=True, text=True).stdout, encoding="utf-8")
    (out_dir / f"regression_{args.tag}_lint.md").write_text(
        subprocess.run([py, "tools/transcript_lint.py", *fs], cwd=str(ROOT), capture_output=True, text=True).stdout, encoding="utf-8")
    for c, p in zip(coaches, fs):
        (out_dir / f"regression_{args.tag}_transcript_{COACH_NAMES[c]}.md").write_text(
            subprocess.run([py, "tools/sim_leader.py", "--dump", p], cwd=str(ROOT), capture_output=True, text=True).stdout, encoding="utf-8")
    L = [f"# 회귀 점검 {args.tag} — 코치 × 요약형 팀장 × {TOPICS}", ""]
    ms = {c: collect(p) for c, p in zip(coaches, files)}
    L.append("| 조건 | " + " | ".join(COACH_NAMES[c].capitalize() for c in coaches) + " |")
    L.append("|---|" + "---|" * len(coaches))
    all_ok = True
    verdicts = {c: judge(ms[c]) for c in coaches}
    for i, (name, _key, _lo, _hi) in enumerate(LIMITS):
        cells = []
        for c in coaches:
            _n, v, ok = verdicts[c][i]
            all_ok = all_ok and ok
            cells.append(f"{v}" if ok else f"**{v} 미달**")
        L.append(f"| {name} | " + " | ".join(cells) + " |")
    for name, key in INFO_ROWS:
        L.append(f"| {name} | " + " | ".join(str(ms[c].get(key)) for c in coaches) + " |")
    L.append("| 세션 상태 | " + " | ".join(str(ms[c]["status"]) for c in coaches) + " |")
    all_ok = all_ok and all(str(ms[c]["status"]) == "completed" for c in coaches)
    L.append("| 받는 말(턴 종류별 있음/전체) | " + " | ".join(" · ".join(f"{k} {v}" for k, v in ms[c]["recv_by_instr"].items()) or "-" for c in coaches) + " |")
    L.append("| 받는 말 끝맺음 분포 | " + " | ".join(" · ".join(f"{k} {v}" for k, v in ms[c]["recv_ends"].items()) or "-" for c in coaches) + " |")
    L.append("| 되짚는 턴 구성(받는 말 문장 / 슬롯 문장 / 옮긴 부분 6어절 초과) | " + " | ".join(f"{ms[c]['echo_stmt_n']} / {ms[c]['echo_slot_n']} / {ms[c]['echo_front_n']}" for c in coaches) + " |")
    L.append("| 첫 꼬리 후보 통과 내역 | " + " | ".join(" · ".join(f"{k} {v}" for k, v in ms[c]["fp_pick"].items()) or "-" for c in coaches) + " |")
    L.append("| 다시 쓰기(사유별) | " + " | ".join(" · ".join(f"{k} {v}" for k, v in ms[c]["regen_why"].items()) or "0" for c in coaches) + " |")
    L.append("| 꼬리 질문 어절 수(최소·중앙·최대) | " + " | ".join(f"{ms[c]['tail_len_min']}·{ms[c]['tail_len_med']}·{ms[c]['tail_len_max']}" for c in coaches) + " |")
    L.append("| 받는 말 끝맺음 종류 수 / 최다 % | " + " | ".join(f"{ms[c]['recv_end_kinds']} / {ms[c]['recv_end_top_pct']}" for c in coaches) + " |")
    L.append("| '리더님'으로 시작(조사 무관) | " + " | ".join(str(ms[c]['lead_any_n']) for c in coaches) + " |")
    L.append("| 전환 턴 갈래 | " + " | ".join(" · ".join(f"{k} {sum(1 for t in ms[c]['trans2'] if t[0] == k)}" for k in ("받는 말", "넘김말", "없음", "받을 내용 없음")
                                                         if any(t[0] == k for t in ms[c]['trans2'])) or "-" for c in coaches) + " |")
    L.append("| 받는 말 붙인 규칙 | " + " | ".join(" · ".join(f"{k} {v}" for k, v in ms[c]["recv_rules"].items()) or "-" for c in coaches) + " |")
    L.append("| 받는 말 전용 호출(통과/탈락 사유) | " + " | ".join(" · ".join(f"{k} {v}" for k, v in ms[c]["recv_calls"].items()) or "-" for c in coaches) + " |")
    L.append("| 구체화 질문 수 | " + " | ".join(str(ms[c]["specify_n"]) for c in coaches) + " |")
    L.append("| 첫 꼬리 질문 기록 | " + " | ".join(" · ".join(f"{k} {v}" for k, v in sorted(ms[c]["fp_mode"].items())) or "-" for c in coaches) + " |")
    coach_cost = sum(ms[c]["cost_usd"] for c in coaches)
    L += ["", f"실제 USD: 코치 쪽 ${coach_cost:.4f}" + ("" if args.no_run else f" + 시뮬 리더 쪽 ${leader_cost:.4f} = ${coach_cost + leader_cost:.4f}"),
          "", f"판정: {'통과' if all_ok else '미달 있음'} — '첫 꼬리 질문이 리더 본인의 말·조치를 물었는가'는 아래 문장을 읽어 따로 판정한다.", ""]
    for c in coaches:
        L.append(f"## {COACH_NAMES[c].capitalize()} — 첫 꼬리 질문 {len(ms[c]['first_probes'])}개")
        L += [f"{n}. [{a} · {mode}] {t}" for n, (a, mode, t) in enumerate(ms[c]["first_probes"], 1)]
        if ms[c]["short_list"]:
            L.append("8어절 미만 질문: " + " / ".join(ms[c]["short_list"]))
        if ms[c]["short_bare_list"]:
            L.append("그중 받는 말 없이 나간 것: " + " / ".join(ms[c]["short_bare_list"]))
        for k, v in sorted(ms[c]["call_drops"].items(), key=lambda kv: -len(kv[1])):
            L.append(f"탈락 [{k}] {len(v)}건: " + " / ".join(v[:3]))
        L.append(f"(A) 맥락 없는 본론 턴 {len(ms[c]['ctx_bare_list'])}/{ms[c]['echo_main_n']}:")
        L += [f"   - {q}" for q in ms[c]["ctx_bare_list"]]
        L.append(f"a) 리더 답을 6어절 넘게 옮긴 질문 {ms[c]['echo_front_n']}:")
        L += [f"   - {q}" for q in ms[c]["echo_front_list"]]
        if ms[c]["tail_recv_list"]:
            L.append("b) 받는 말이 붙은 꼬리 질문 턴: " + " / ".join(ms[c]["tail_recv_list"]))
        if ms[c]["lead_addr_list"]:
            L.append("d) '리더님께서'로 시작한 턴: " + " / ".join(ms[c]["lead_addr_list"]))
        if ms[c]["tail_short_list"]:
            L.append("8어절 미만 꼬리 질문: " + " / ".join(ms[c]["tail_short_list"]))
        L.append(f"전환 턴 {len(ms[c]['trans2'])}개(영역별 되짚기형 {ms[c]['echo_trans_by_ch']}):")
        L += [f"   - [{k}] {t}" for k, _ch, t in ms[c]["trans2"]]
        L.append("꼬리 질문 전체(턴 · 어절 수 · 질문 · 리더 답을 옮긴 부분의 어절 수):")
        L += [f"   - t{x['t']} · {len(x['q'].split())}어절 · {x['q']} · 옮긴 부분 {x['borrow']}어절"
              + ((" (첫 꼬리: 대체 문장)" if x['fallback'] else f" (첫 꼬리: {'다시 써서 ' if x['fp_retry'] else ''}후보 {x['pick']})") if x['first'] else "")
              + (" (슬롯)" if x['slot'] else "") + (" (구체화)" if x['specify'] else "") + (f" (다시 씀: {x['regen']})" if x['regen'] else "")
              + (" (직접 묻는 꼴로 바꿈)" if x['direct'] else "") for x in ms[c]["tail_rows"]]
        if ms[c]["recv_echo"]:
            L.append("받는 말과 질문 앞 절이 겹친 턴: " + " / ".join(ms[c]["recv_echo"]))
        L.append("")
    text = "\n".join(L)
    (out_dir / f"regression_{args.tag}_summary.md").write_text(text, encoding="utf-8")
    if args.v2:
        # 새 방식은 종전 조건표(첫 꼬리 질문·받는 말 기준)로 판정하지 않는다 — 종전 표는 파일로만 남기고 새 방식 집계를 낸다
        text_v2 = v2_report(args.tag, coaches, files, ms, out_dir, leader_cost, not args.no_run)
        (out_dir / f"regression_{args.tag}_v2.md").write_text(text_v2, encoding="utf-8")
        print(text_v2)
        if os.environ.get("FM_SCALE5") == "1":
            # (P28-2) 5점 척도 실행 — 새 방향에 맞춘 조건표로 판정한다(종전 조건표와 새 방식 집계는 파일로 남는다)
            text_s5, ok_s5 = s5_report(args.tag, coaches, files, coach_cost, leader_cost, not args.no_run)
            (out_dir / f"regression_{args.tag}_s5.md").write_text(text_s5, encoding="utf-8")
            print("\n" + text_s5)
            return 0 if ok_s5 else 1
        return 0
    print(text)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
