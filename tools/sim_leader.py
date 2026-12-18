#!/usr/bin/env python
"""(2026-11-04 BEI) 시뮬 리더 — 고정 설정(교육팀장·팀원 4명·사례 6개)으로 코치와 번갈아 챕터를 완주한다.

리더 답은 Haiku(세션 provider 와 같은 호출 계층, temperature 0) 또는 --stub 결정론 스크립트(LLM 0콜). 묻는 슬롯의 사실만 2~4문장으로 답하고,
묻지 않은 슬롯은 먼저 말하지 않는다(코치가 끌어내야 6/6 이 된다). short_every 번째 답은 "네." 류 단답(시드 고정).

용법:
  python tools/sim_leader.py TAG --coaches 5,2 [--chapters 1] [--provider claude] [--stub] [--profile tools/sim_profiles/edu_team_lead.json]
    · 코치마다 sqlite 서버를 포트 RP_PORT_BASE(기본 8070)+i 에 띄우고(FM_PREWARM=0, 사전분석 없음) 교대로 턴을 보낸다.
    · --stub: 서버도 FM_LLM_STUB=1 (코치·슬롯 판정·매핑 전부 스텁) — 1단계 스모크·pytest 용.
출력(현재 디렉터리 또는 SIM_OUT):
  sim_result_{TAG}_{coach}.json  transcript_lint 입력 형식 + "ledger"(사례 원장) + "truth"(사례별 정답 하위역량) + "cost_usd"
  sim_server_{TAG}_{coach}.log · sim_usage_{TAG}_{coach}.jsonl(호출별 토큰)
전문 보기: python tools/sim_leader.py --dump sim_result_TAG_5.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TEMPLATE_ID = "10000000-0000-0000-0000-000000000008"
NEXT = "네, 다음으로 이어가 주세요."
CONTINUE = "괜찮아요, 계속 진행할게요."
ONBOARDING = ["안녕하세요, 박기진입니다."]   # 이름만 고정 — 스몰톡·역할·기대는 코치 턴 종류(probe ROLE_ASK 등)로 답한다
SLOT_ORDER = ("context", "action", "reaction", "result", "criterion", "reflection")
# 스텁 리더: 코치 질문의 낱말로 어느 슬롯을 묻는지 고른다(결정론). 못 고르면 아직 말 안 한 다음 슬롯.
_SLOT_CUES = [
    ("reflection", re.compile(r"다시 한다면|돌아보|배운|배우신|아쉬|바꾸고 싶|다르게 하")),
    ("criterion", re.compile(r"기준|이유|왜 |어떤 판단|고르신|선택하신|결정하신 근거|트레이드|버린")),
    ("result", re.compile(r"결과|달라|그 뒤|이후|어떻게 됐|성과|바뀌었|변화")),
    ("reaction", re.compile(r"반응|받아들|어떻게 들|표정|팀원들은|상대|분위기")),
    ("action", re.compile(r"하셨|무엇을|뭘 |어떻게 (대응|접근|움직|진행|이끄)|직접|첫 (마디|말)|처음 (한|꺼낸)")),
    ("context", re.compile(r"언제|어떤 (상황|장면|일)|누구|시점|최근에|있으셨|있었|떠오르|들려주")),
]
_NO_CASE_RE = re.compile(r"(없었|없어요|딱히|기억이 안)")


def _load_profile(path: str) -> dict:
    """프로필 JSON. "extends": "<같은 폴더의 파일>" 이 있으면 그 프로필 위에 덮어쓴다(사례·정의는 물려받고 말씨·주입 답만 바꾸는 프로필용)."""
    prof = json.load(open(path, encoding="utf-8"))
    base = prof.pop("extends", None)
    if base:
        parent = _load_profile(str(Path(path).resolve().parent / base))
        merged = {**parent, **prof}
        merged["persona"] = {**(parent.get("persona") or {}), **(prof.get("persona") or {})}
        merged["onboarding"] = {**(parent.get("onboarding") or {}), **(prof.get("onboarding") or {})}
        return merged
    return prof


class Leader:
    """시뮬 리더 상태 — 챕터별로 아직 안 쓴 사례를 꺼내고, 슬롯 단위로 답한다."""

    def __init__(self, profile: dict, *, stub: bool, provider: str, seed: int | None = None):
        self.p = profile
        self.stub = stub
        self.provider = provider
        self.rng = random.Random(seed if seed is not None else profile.get("seed", 1))
        self.used: set[str] = set()
        self.current: dict | None = None
        self.said: set[str] = set()
        self.n_answers = 0
        self.history: list[tuple[str, str]] = []
        self.short_every = int(profile.get("short_every") or 7)
        self.short_answers = profile.get("short_answers") or ["네."]
        self._svc = None
        self.usage = {"calls": 0, "in": 0, "out": 0}

    # ── 사례 선택 ────────────────────────────────────────────────────────────
    def pick_episode(self, chapter: str, target_sub: str | None, *, allow_reuse: bool = False) -> dict | None:
        """안 쓴 사례 중 겨냥 하위역량이 맞는 것 → (SWEEP 이면) 이미 말한 사례 중 맞는 것(다시 꺼냄) → 없는 항목이면 None → 안 쓴 아무 사례.
        (2026-11-05 s3) SWEEP 은 '아까 그 이야기에서' 결로 같은 사례의 행동을 다시 말하는 것이 실제 리더에 가깝다."""
        # (2026-12-03 P23-5) alt_only 사례 — 여는 질문에는 꺼내지 않고, 코치가 '그 일 말고 다른 일'을 청한 턴(NO_CASE_REFRAME)에만 꺼낸다
        cands = [e for e in self.p["episodes"] if e["chapter"] == chapter and e["id"] not in self.used and not e.get("alt_only")]
        if target_sub:
            hit = [e for e in cands if target_sub in e.get("subs", [])]
            if hit:
                return hit[0]
            if allow_reuse:
                used_hit = [e for e in self.p["episodes"] if e["chapter"] == chapter and e["id"] in self.used and target_sub in e.get("subs", [])]
                if used_hit:
                    return used_hit[0]
        if target_sub and target_sub in (self.p.get("no_case_subs") or []):
            return None
        return cands[0] if cands else None

    def start_episode(self, ep: dict | None) -> None:
        self.current = ep
        self.said = set()
        if ep:
            self.used.add(ep["id"])

    # ── 답 생성 ──────────────────────────────────────────────────────────────
    async def answer(self, coach_text: str, *, chapter: str | None, instr: str | None, target_sub: str | None, bei_state: str | None,
                     probe: str | None = None, bei: str | None = None) -> str:
        self.n_answers += 1
        # (2026-11-12 P11) 주입 답 — 프로필 injections: 되묻기('뭔소리야')·동의('ㅇㅋ')·거절('놉')·같은 답 붙여넣기. 코치 턴 종류별 n번째에 한 번씩 낸다.
        _inj = self._injection(instr, bei)
        if _inj is not None:
            return _inj
        _reask = bei == "reask"          # 코치가 직전 질문을 다시 물은 턴 — 이번에는 짧은 답을 내지 않고 내용으로 답한다
        if instr == "RAPPORT_BUILDING":
            # 온보딩은 위치가 아니라 코치 턴의 종류로 답한다(스몰톡 → 역할 질문(ROLE_ASK) → 기대 질문)
            ob = self.p.get("onboarding") or {}
            if probe == "ROLE_ASK":
                return ob.get("role", "교육팀 팀장이고 팀원은 4명입니다.")
            if probe == "READY_FOR_INTRO" or re.search(r"기대하시는", coach_text or ""):
                return ob.get("expectation", "아니요, 특별히 기대하는 건 없어요.")
            if not getattr(self, "_smalltalk_done", False):
                self._smalltalk_done = True
                return ob.get("smalltalk", "바쁜 쪽이에요.")
            return ob.get("smalltalk_more", "네, 그 정도예요.")
        if instr == "DIAGNOSIS_INTRO":
            return (self.p.get("onboarding") or {}).get("intro_reply", "네, 시작하겠습니다.")
        if instr in ("COMPETENCY_ASK", "DIAGNOSIS_CONFIRM") and chapter:
            return self.p["definitions"].get(chapter, "글쎄요, 팀이 잘 돌아가게 하는 일이요.")
        if instr == "NO_CASE_REFRAME":
            # (P23-5) 다른 사례를 청한 턴 — 지금 하위역량에 alt_only 사례가 있으면 그것을 새 일로 꺼낸다. 없으면 아래의 종전 길(없다고 하거나 같은 일을 또 말함)
            _alt = next((e for e in self.p["episodes"] if e.get("alt_only") and e["chapter"] == (chapter or "") and e["id"] not in self.used
                         and getattr(self, "_last_target", None) in e.get("subs", [])), None)
            if _alt is not None:
                self.start_episode(_alt)
                self._no_case_open = False
                return str(_alt.get("opening") or _alt.get("context"))
        if instr in ("COMPETENCY_ALIGN", "EPISODE_OPEN", "SWEEP_ANCHOR"):
            self._last_target = target_sub
            # (2026-12-14 P28-1) 프로필 no_case_first {하위역량: n} — 그 하위역량의 여는 질문부터 n번은 없다고 답하고, 그다음 물음에 사례를 꺼낸다
            #   (사례가 없다는 답에 코치가 세 번까지 묻는지 확인용. 없는 프로필의 답은 바뀌지 않는다)
            self._nf_sub = None
            # (2026-12-18 P30-2 4) 프로필 usual_first {하위역량: 문장} — 그 하위역량의 여는 질문에 특정한 한 번이 아니라 평소의 방식을 말하고, 코치가 그 가운데
            #   한 번을 물으면 사례를 꺼낸다(평소 방식 답을 사례 없음으로 처리하지 않는지 확인용. 없는 프로필의 답은 바뀌지 않는다)
            self._uf_sub = None
            _uf = self.p.get("usual_first") or {}
            if target_sub and target_sub in _uf and target_sub not in getattr(self, "_uf_done", set()):
                self._uf_done = getattr(self, "_uf_done", set()) | {target_sub}
                self._uf_sub, self._uf_chapter = target_sub, (chapter or "")
                self.start_episode(None)
                self._no_case_open = False
                return str(_uf[target_sub])
            # (2026-12-18 P30-3 D) 프로필 plan_first {하위역량: [문장, …]} — 그 하위역량의 여는 질문에 아직 하지 않은 계획을 말하고, 이어진 물음마다 다음 문장을
            #   차례로 답한다(계획 답 뒤에 코치가 실제로 해 본 것을 묻는지 확인용. 문장이 떨어지면 기억나는 게 없다고 답한다. 없는 프로필의 답은 바뀌지 않는다)
            self._pf_left = None
            _pf = self.p.get("plan_first") or {}
            if target_sub and target_sub in _pf and target_sub not in getattr(self, "_pf_done", set()):
                self._pf_done = getattr(self, "_pf_done", set()) | {target_sub}
                _rows_pf = [str(x) for x in (_pf[target_sub] or [])]
                self._pf_left = _rows_pf[1:]
                self.start_episode(None)
                self._no_case_open = False
                return _rows_pf[0] if _rows_pf else self._no_case_reply()
            # (2026-12-16 P29-2 D) 프로필 late_recall [하위역량] — no_case_first 로 세 번 없다고 한 뒤, 바로 다음 여는 질문에 "아 맞다."로 앞 질문의 사례를 말한다(없는 프로필의 답은 바뀌지 않는다)
            _lr = getattr(self, "_late_sub", None)
            self._late_sub = None
            if _lr and _lr != target_sub:
                _ep_l = self.pick_episode(chapter or "", _lr)
                if _ep_l is not None and _lr in _ep_l.get("subs", []) and _ep_l.get("opening"):
                    self.start_episode(_ep_l)
                    self._no_case_open = False
                    return f"아 맞다. {_ep_l['opening']}"
            _nf = self.p.get("no_case_first") or {}
            if target_sub and target_sub in _nf and target_sub not in getattr(self, "_nf_done", set()):
                self._nf_done = getattr(self, "_nf_done", set()) | {target_sub}
                self._nf_sub, self._nf_left, self._nf_chapter = target_sub, int(_nf[target_sub]) - 1, (chapter or "")
                if target_sub in (self.p.get("late_recall") or []):
                    self._late_sub = target_sub
                self.start_episode(None)
                self._no_case_open = True
                return self._no_case_reply()
            ep = self.pick_episode(chapter or "", target_sub, allow_reuse=(instr == "SWEEP_ANCHOR"))
            reuse = ep is not None and ep["id"] in self.used
            self.start_episode(ep)
            # (2026-12-01 P19 판정 5) '사례 없음'으로 둔 하위역량 — 다음 여는 질문이 올 때까지 계속 없다고 답한다.
            #   p19l: 재질문 턴에는 겨냥 하위역량이 넘어오지 않아, 사례 없음으로 둔 성과지표 관리 자리에서 성과평가 사례를 대신 꺼냈다.
            self._no_case_open = ep is None and bool(target_sub) and target_sub in (self.p.get("no_case_subs") or [])
            if ep is None:
                return self._no_case_reply()
            if reuse and self._LEAD_RE.search(coach_text or ""):
                # (P26-9) 코치가 다른 일을 청했는데 이 하위역량으로 꺼낼 새 일이 없다 — 그 일뿐이라고 답한다(뒤의 꼬리 질문에는 그 일의 재료로 답한다)
                self.said.add("context")
                self.n_only = getattr(self, "n_only", 0) + 1
                return str(self.p.get("only_reply") or self.ONLY_REPLY)
            if reuse:   # 이미 말한 사례 — 상황은 다시 말하지 않고 '아까 그 일에서' 한 행동을 말한다
                self.said.add("context")
                return await self._say("action", coach_text, reopening=True)
            if ep.get("opening"):   # (2026-11-15 P13 중간 판정 1) 요약형 프로필 — 여는 답은 프로필 문장 그대로(LLM 을 거치지 않는다). 상황 칸은 따로 물으면 답한다.
                return str(ep["opening"])
            return await self._say("context", coach_text, opening=True)
        if self.current is None and getattr(self, "_pf_left", None) is not None:      # (P30-3 D) 계획으로 답한 뒤의 물음 — 정해 둔 문장을 차례로
            return self._pf_left.pop(0) if self._pf_left else self.NO_MATERIAL
        if self.current is None and getattr(self, "_uf_sub", None):      # (P30-2 4) 평소 방식으로 답한 바로 다음 물음 — 그 가운데 한 번을 꺼낸다
            _sub_u, self._uf_sub = self._uf_sub, None
            ep = self.pick_episode(getattr(self, "_uf_chapter", "") or chapter or "", _sub_u)
            self.start_episode(ep)
            if ep is None:
                return self._no_case_reply()
            if ep.get("opening"):
                return str(ep["opening"])
        if self.short_every and self.n_answers % self.short_every == 0 and not _reask:
            return self.rng.choice(self.short_answers)
        # (2026-11-06 P7 검증) 사례 없는 리더 — 사례 안에서도 vague_rate 확률로 모호한 2문장('글쎄요…')을 낸다(슬롯 진전 0 → 조기 종료 검증)
        _vr = float(self.p.get("vague_rate") or 0)
        if _vr and self.current is not None and instr in ("EPISODE_PROBE", "SWEEP_FOLLOWUP") and self.rng.random() < _vr:
            return self.rng.choice(self.p.get("vague_replies") or ["글쎄요, 잘 모르겠어요."])
        if self.current is None and getattr(self, "_nf_sub", None):
            if self._nf_left > 0:      # (P28-1) 아직 없다고 답할 차례
                self._nf_left -= 1
                return self._no_case_reply()
            _sub_nf, self._nf_sub, self._no_case_open = self._nf_sub, None, False
            ep = self.pick_episode(self._nf_chapter or chapter or "", _sub_nf)
            self.start_episode(ep)
            if ep is None:
                return self._no_case_reply()
            if ep.get("opening"):
                return str(ep["opening"])
        if self.current is None:
            if getattr(self, "_no_case_open", False):
                return self._no_case_reply()      # (P19 판정 5) 다른 하위역량의 사례를 대신 꺼내지 않는다
            ep = self.pick_episode(chapter or "", target_sub)
            self.start_episode(ep)
            if ep is None:
                return self._no_case_reply()
            if ep.get("opening"):   # (P13) 재질문 뒤처럼 여는 턴이 아닌 자리에서 새 사례를 꺼낼 때도 요약형 여는 답 그대로
                return str(ep["opening"])
        if not self.stub:
            # (2026-11-15 P13b-7) 질문의 낱말로 칸을 고르면 질문과 어긋난 답이 나왔다(우려를 물었는데 때·자리를 답함) — 사례의 재료를 모두 주고
            #   질문이 묻는 것에 해당하는 재료로만 답하게 한다. 해당하는 재료가 없으면 기억나는 게 없다고 짧게 답한다.
            return await self._answer_matched(coach_text)
        slot = self._slot_for(coach_text)
        return await self._say(slot, coach_text)

    NO_MATERIAL = "그 부분은 따로 기억나는 게 없습니다."
    _MATERIAL_LABELS = (("context", "때·자리"), ("action", "내가 직접 한 말·조치"), ("reaction", "다른 사람들이 보인 반응"), ("result", "그 뒤 달라진 것"),
                        ("criterion", "그렇게 정한 까닭·기준"), ("reflection", "다시 한다면·배운 점"),
                        # (2026-11-24 P16-1 판정) 마무리 턴이 새 근거를 끌어내는지 보려고 넣은 재료 — 프로필에 있을 때만 준다
                        ("team_use", "그 방식이 지금 팀에서 쓰이는 모습"), ("beyond_team", "팀 밖(다른 부서·전사)으로 이어졌는지"),
                        # (2026-12-11 P26-9) 5점 척도용 프로필(*_s5.json)의 재료 — 물었을 때만 내놓는다(코치의 질문이 점수를 가르는지 보려는 것). 프로필에 있을 때만 준다
                        ("origin", "그 기준·방식이 어디서 나왔는지(누가 어떻게 정했는지)"), ("again", "그 방식을 그 뒤에 또 쓴 일(누구에게·몇 번)"),
                        ("dept_use", "팀 밖의 그 부서가 지금 그것을 쓰는 모습"), ("cadence", "그것을 언제 어떻게 하고 있는지"),
                        ("record", "그렇게 해 온 기간·하고 나서 남겨 두는 것"), ("others_change", "그 뒤 주변 사람에게 생긴 변화"))
    # (P26-9) 코치의 여는 질문에 '앞에서 들려주신 일 말고' 류의 앞 절이 붙었는데 꺼낼 새 일이 없을 때의 답(프로필 only_reply 로 바꿀 수 있다)
    ONLY_REPLY = "그 일 말고는 딱히 없습니다. 그 일이 전부입니다."
    _LEAD_RE = re.compile(r"(들려주신|말씀하신|나온)\s*(일|이야기)\s*(말고|외에|과는\s*다른)")
    # (2026-12-11 P26-10) 코치가 '그 뒤'를 열어서 물었을 때의 답 규칙 — 프로필에 then_open 이 있을 때만 붙는다(옛 프로필의 답은 바뀌지 않는다).
    #   실제 리더가 "그 뒤로는요" 하고 이어 말하는 정도 — 그 일 뒤에 이어진 것 가운데 가진 것을 말하고, 묻지 않은 다른 것은 꺼내지 않는다.
    THEN_RULE = ("코치가 그 일 뒤를 열어서 물으면(그 일 뒤로 지금은 어떻게 하고 있는지, 어떻게 이어지고 있는지, 지금 어디에서 쓰이고 있는지 — 팀이나 다른 부서를 "
                 "짚어 묻지 않은 물음) 아래 항목 가운데 '그 방식이 지금 팀에서 쓰이는 모습', '그 방식을 그 뒤에 또 쓴 일', '팀 밖(다른 부서·전사)으로 이어졌는지', "
                 "'팀 밖의 그 부서가 지금 그것을 쓰는 모습', '그것을 언제 어떻게 하고 있는지'에 해당하는 것을 가진 대로 이어서 말한다 — 가진 항목마다 한두 문장씩, "
                 "모두 합쳐 다섯 문장 이내. 이 물음에는 그 밖의 항목(때·자리, 그렇게 정한 까닭, 어디서 나왔는지, 배운 점 등)을 꺼내지 않는다. ")

    # (2026-12-11 P26-12 8) 프로필에 brief_ref 가 있을 때만(옛 프로필의 답은 바뀌지 않는다) —
    #   ① 코치의 높임말을 자기 말로 되받지 않는다(p2611: "…팀원들과 함께 보게 하신 것이 핵심이었습니다") ② 이미 말한 일을 다시 꺼낼 때는
    #   같은 긴 문단을 되풀이하지 않고 실제 리더처럼 짧게 가리킨다(p2611: 같은 네 문장 문단이 세 번).
    # (2026-12-11 P26-13 7) 새 결함 둘 — ① 다시 꺼낼 일을 직전 사례의 낱말로 가리켰다(최근 대화가 직전 사례의 대화였다 — 다시 꺼내는 답에는 그 일의 여는 답을 주고
    #   가리키는 낱말은 거기서만 고르게 한다) ② 내가 한 행동을 팀원의 제안처럼 줄였다(p2612h: 재료 '팀 회의에서 … 같이 채워 보자고 했습니다' →
    #   답 '팀원들이 분기마다 같이 채워 보자는 제안은 …') — 내가 한 말·조치의 주어를 바꾸지 않게 한다.
    SELF_RULE = ("코치가 방금 한 말을 내 말로 옮겨 답을 시작하지 않는다. 내가 한 일을 말할 때 나를 높이는 말(하신, 하셨, 하게 하신)을 쓰지 않는다 — "
                 "내가 한 일은 '했습니다'로 말한다. 내가 직접 한 말이나 조치는 내가 한 일로 말한다 — 주어를 팀원이나 다른 사람으로 바꾸지 않고, "
                 "내가 한 제안이나 지시를 남의 제안이나 의견처럼 줄여 말하지 않는다. ")
    BRIEF_POINT_RULE = ("그 일을 가리키는 낱말은 [다시 꺼내는 일]에서만 고른다 — 바로 앞에 이야기한 다른 일의 낱말로 가리키지 않는다. ")
    BRIEF_REF_RULE = ("이미 한 번 길게 말한 일을 다시 꺼내는 답이다. 두 문장 이내로 답한다 — 그 일을 그때 쓴 낱말 두세 개로 짧게 가리키고, "
                      "[이번에 말할 사실] 가운데 코치의 이번 질문에 가장 가까운 행동 한 가지만 말한다. 앞에서 한 설명을 처음부터 되풀이하지 않는다")
    # (2026-12-11 P26-14 8) 프로필에 no_invent 가 있을 때만(옛 프로필의 답은 바뀌지 않는다) — p2613l 의 시뮬 리더 결함 넷:
    #   ① 코치가 깔고 물은 때('그다음 해에 …')에 맞춰 재료에 없는 말을 지었다("그다음 해에도 회사 평가표 그대로 했습니다")
    #   ② 재료 항목의 이름을 말했다("그 방식이 지금 팀에서 쓰이는 모습은 …", "팀 밖으로 이어진 것도 없습니다")
    #   ③ 다시 물으면 앞에서 한 답을 처음부터 되풀이했다 ④ 되풀이 재료("한 달에 두세 번")를 빠뜨렸다
    THEN_NONE = "그 뒤로는 따로 없습니다."
    NO_INVENT_RULE = (f"코치가 내가 말하지 않은 때나 일을 깔고 물으면(그다음 해에는, 그다음에 그런 일이 생겼을 때는, 그 뒤에 달라진 것은 같은 물음) "
                      f"아래 항목에 그 내용이 없으면 지어서 답하지 않는다 — '{THEN_NONE}' 한 문장으로 답한다. "
                      "항목의 이름이나 그 풀이(지금 팀에서 쓰이는 모습, 팀 밖으로 이어졌는지 같은 말)를 답에 넣지 않는다 — 항목의 내용만 내 말로 말한다. "
                      "바로 앞에서 이미 답한 내용을 코치가 다시 물으면 처음부터 되풀이하지 않고 한 문장으로 짧게 답한다. "
                      "항목에 적힌 횟수나 주기, 기간(몇 번, 얼마마다, 얼마 동안)은 빠뜨리지 않고 그대로 말한다. ")
    # (2026-12-16 P28-3 8) 프로필의 말하는 방식에 든 '재료'라는 말이 답에 나왔다(p282: "재료에 … 내용은 없습니다"). 말하는 방식에 '재료에 없다고 적힌 것'이 든 프로필에서는 지시문에
    #   '재료' 대신 '아는 내용'이라고 쓰고, 어느 프로필에서나 도구의 말이 든 문장은 답에서 뺀다(다 빠지면 기억나는 게 없다는 답).
    TOOL_TALK_RULE = "무엇이 적혀 있고 없는지, 내용이 있고 없는지를 말하지 않는다 — 아는 것이 없으면 기억나는 게 없다고만 한다. "
    _TOOL_TALK_RE = re.compile(r"(?:재료|항목|아는\s*내용|적힌\s*(?:것|내용))(?:에는|에|은|는|이|가)\s|(?:대한|관한)\s*(?:내용|정보|기록|언급)(?:은|는|이|가)?\s*(?:없|나와|적혀)")

    def _strip_tool_talk(self, answer: str) -> str:
        """도구의 말이 든 문장을 뺀다 — 남는 문장이 없으면 빈 문자열(호출자가 기억나는 게 없다는 답으로 바꾼다)."""
        if not self._TOOL_TALK_RE.search(answer or ""):
            return answer
        from diag_project.services.turn_checks import split_sentences
        self.n_tool_talk = getattr(self, "n_tool_talk", 0) + 1
        return " ".join(x.strip() for x in split_sentences(answer) if x.strip() and not self._TOOL_TALK_RE.search(x)).strip()

    _SELF_HON_RE = re.compile(r"(?:하신|으신|[가-힣]신)\s*(?:것|일|부분|점|덕분)|하셨(?:습니다|어요|고|는데|던)|게\s*하신")

    def _strip_echo(self, answer: str, coach_text: str) -> str:
        """코치의 높임말을 되받은 문장을 뗀다 — 나를 높이는 꼴이 있고, 그 문장의 내용 낱말 절반 이상이 코치의 방금 말에 있는 문장. 다 떼이면 그대로 둔다."""
        if not self.p.get("brief_ref") or not (answer or "").strip():
            return answer
        from diag_project.services.coach_v2 import _chunks
        from diag_project.services.turn_checks import split_sentences
        cc = _chunks(coach_text or "")
        keep, cut = [], 0
        for x in (t.strip() for t in split_sentences(answer) if t.strip()):
            xc = _chunks(x)
            if self._SELF_HON_RE.search(x) and xc and len(xc & cc) * 2 >= len(xc):
                cut += 1
                continue
            keep.append(x)
        if not cut or not keep:
            return answer
        self.n_echo_cut = getattr(self, "n_echo_cut", 0) + cut
        return " ".join(keep)

    async def _answer_matched(self, coach_text: str) -> str:
        from diag_project.llm_service import GeminiService
        if self._svc is None:
            self._svc = GeminiService().bind_provider(self.provider)
        ep = self.current or {}
        persona = self.p["persona"]
        mats = "\n".join(f"- {label}: {ep[k]}" for k, label in self._MATERIAL_LABELS if ep.get(k))
        _tool_style = "재료에 없다고" in str(persona["style"])
        style = str(persona["style"]).replace("재료", "아는 내용") if _tool_style else persona["style"]
        system = (
            f"당신은 리더십 진단에 참여한 리더입니다. {persona['role']} 팀원: {', '.join(persona['members'])}.\n"
            f"말하는 방식: {style}\n"
            "규칙: 코치의 이번 질문이 묻는 것에만 답한다. 아래 [이 일에 대해 내가 아는 것]에서 질문이 묻는 것에 해당하는 항목의 내용만 자기 말로 답한다 — "
            "해당 항목의 내용은 한 가지도 빠뜨리지 않는다. 질문이 두 가지를 물으면 해당하는 항목을 각각 답한다. "
            f"질문이 묻는 것에 해당하는 항목이 하나도 없으면 '{self.NO_MATERIAL}' 한 문장만 답한다(다른 항목으로 대신 답하지 않는다). "
            "항목에 없는 내용을 지어내지 않는다. 묻지 않은 항목을 먼저 꺼내지 않는다. 항목의 이름(때·자리 같은 말)은 말하지 않는다. "
            + (self.THEN_RULE if self.p.get("then_open") else "") +
            f"코치의 말을 되풀이하지 않는다. {self.p.get('speech') or '존댓말, 구어체'}. 질문하지 않는다. '음,'·'네,'·'그랬죠' 같은 추임새로 문장을 시작하지 않는다. "
            + (self.SELF_RULE if self.p.get("brief_ref") else "")
            + (self.TOOL_TALK_RULE if _tool_style else "")
            + (self.NO_INVENT_RULE if self.p.get("no_invent") else "")      # (P26-14 8)
            + (f"최대 {self.p['max_sentences']}문장." if self.p.get("max_sentences") else "두세 문장 안팎.")
        )
        recent = "\n".join(f"{'코치' if r == 'model' else '나'}: {t}" for r, t in self.history[-6:])
        prompt = f"[최근 대화]\n{recent}\n\n[코치의 이번 질문]\n{coach_text}\n\n[이 일에 대해 내가 아는 것]\n{mats}\n\n답변:"
        try:
            _wide = bool(self.p.get("then_open"))      # (P26-10) '그 뒤' 답은 항목 여럿을 이어 말한다 — 잘리지 않게 넉넉히
            out = await self._svc._generate_with_retry(prompt=prompt, system_instruction=system, max_tokens=(500 if _wide else 300), thinking_budget=0,
                                                       call_type="sim_leader", temperature=0.0)
            self.usage["calls"] += 1
            return self._strip_tool_talk(self._strip_echo((out or self.NO_MATERIAL).strip().split("\n")[0][:(700 if _wide else 400)], coach_text)) or self.NO_MATERIAL
        except Exception as e:  # noqa: BLE001
            print(f"!! 시뮬 리더 LLM 실패({e}) → 기억나는 게 없다는 답")
            return self.NO_MATERIAL

    def _injection(self, instr: str | None, bei: str | None) -> str | None:
        """프로필 injections = [{"when": "probe"|"open"|"reask", "nth": n, "text": "…"} | {"when": …, "nth": n, "paste": true}] — 해당 종류의 n번째 코치 턴에 한 번.
        when: probe = 사례 탐침(EPISODE_PROBE·SWEEP_FOLLOWUP, 다시 묻기 제외) / open = 여는 질문(EPISODE_OPEN·SWEEP_ANCHOR) / reask = 코치가 다시 물은 턴.
        paste = 앞서 한 긴 답을 그대로 붙여넣는다(같은 답 1회)."""
        kind = ("reask" if bei == "reask" else "probe" if instr in ("EPISODE_PROBE", "SWEEP_FOLLOWUP")
                else "open" if instr in ("EPISODE_OPEN", "SWEEP_ANCHOR") else "reframe" if instr == "NO_CASE_REFRAME" else None)   # reframe = 사례 없음 뒤 재질문 턴(P11d)
        if kind is None:
            return None
        self._kind_n = getattr(self, "_kind_n", {})
        self._kind_n[kind] = self._kind_n.get(kind, 0) + 1
        for it in self.p.get("injections") or []:
            if it.get("when") == kind and int(it.get("nth") or 0) == self._kind_n[kind]:
                if it.get("paste"):
                    long_prev = [t for r, t in self.history if r == "user" and len(t.replace(" ", "")) >= 25]
                    return long_prev[-1] if long_prev else "앞에서 말한 그대로야."
                return str(it.get("text") or "")
        return None

    _NO_CASE_REPLIES = ["딱히 그런 일은 없었던 것 같아요.", "음, 그건 바로 떠오르는 게 없네요.", "그쪽은 기억이 잘 안 나요.", "그런 적은 없었어요.",
                        "글쎄요, 특별히 그런 건 없었어요.", "보통은 그냥 평소대로 하는 편이라서요. 딱히 떠오르는 일은 없네요."]

    def _no_case_reply(self) -> str:
        self.n_no_case = getattr(self, "n_no_case", 0) + 1
        return self._NO_CASE_REPLIES[(self.n_no_case - 1) % len(self._NO_CASE_REPLIES)]

    def _slot_for(self, coach_text: str) -> str:
        for slot, rx in _SLOT_CUES:
            if rx.search(coach_text or ""):
                if slot in self.said:
                    continue
                return slot
        for s in SLOT_ORDER:
            if s not in self.said:
                return s
        return "reflection"

    async def _say(self, slot: str, coach_text: str, *, opening: bool = False, reopening: bool = False) -> str:
        ep = self.current or {}
        self.said.add(slot)
        fact = ep.get(slot, "")
        if self.stub or not fact:
            return fact or "그 부분은 특별히 기억나는 게 없어요."
        return await self._llm(slot, fact, coach_text, opening, reopening)

    async def _llm(self, slot: str, fact: str, coach_text: str, opening: bool, reopening: bool = False) -> str:
        from diag_project.llm_service import GeminiService
        if self._svc is None:
            self._svc = GeminiService().bind_provider(self.provider)
        persona = self.p["persona"]
        _brief = bool(reopening and self.p.get("brief_ref"))      # (P26-12 8) 다시 꺼내는 답 — 짧게 가리킨다
        system = (
            f"당신은 리더십 진단에 참여한 리더입니다. {persona['role']} 팀원: {', '.join(persona['members'])}.\n"
            f"말하는 방식: {persona['style']}\n"
            "규칙: 아래 [이번에 말할 사실]만 자기 말로 답한다. "
            + (self.BRIEF_REF_RULE if _brief else
               ("사실에 있는 내용은 한 가지도 빠뜨리지 않는다"
                + (f"(최대 {self.p['max_sentences']}문장, 짧게)" if self.p.get("max_sentences") else "(문장 수는 사실의 길이에 맞춘다, 2~5문장)")))
            + ". 사실에 없는 내용을 지어내지 않는다. 다른 슬롯(결과·기준·배운 점 등)을 먼저 꺼내지 않는다. "
            f"코치의 말을 되풀이하지 않는다. {self.p.get('speech') or '존댓말, 구어체'}. 질문하지 않는다. '음,'·'네,'·'그랬죠' 같은 추임새로 문장을 시작하지 않는다. "
            + (self.SELF_RULE if self.p.get("brief_ref") else "") +
            "코치 질문과 [이번에 말할 사실]이 어긋나도 '질문은 ~인데', '그 답이 아니라', '이번에 말할 사실' 같은 설명 없이 사실만 자연스럽게 말한다."
        )
        recent = "\n".join(f"{'코치' if r == 'model' else '나'}: {t}" for r, t in self.history[-6:])
        _ep_b = self.current or {}
        _first_b = str(_ep_b.get("opening") or _ep_b.get("context") or "").strip()
        # (P26-13 7) 다시 꺼내는 답 — 최근 대화(직전에 이야기한 다른 일)를 주지 않고, 이 일을 처음 말했을 때의 여는 답을 준다
        _head = (f"[다시 꺼내는 일 — 내가 앞에서 이 일을 처음 말했을 때 한 말]\n{_first_b}" if (_brief and _first_b) else f"[최근 대화]\n{recent}")
        prompt = (f"{_head}\n\n[코치의 이번 질문]\n{coach_text}\n\n[이번에 말할 사실 — {slot}]\n{fact}\n\n"
                  + ("사례의 첫 장면만 말한다(언제·누구·무엇이 걸렸는지). " if opening else "")
                  + (("아까 이미 말한 사례를 다시 꺼내는 답이다 — '아까 말씀드린 그 일에서요,' 로 시작해 그 일을 짧게 가리키고, 이번 질문에 가장 가까운 행동 한 가지만 두 문장 이내로 말한다. "
                      + (self.BRIEF_POINT_RULE if _first_b else "")
                      if _brief else "아까 이미 말한 사례를 다시 꺼내는 답이다 — '아까 말씀드린 그 일에서요,' 처럼 시작해 그때 내가 한 행동을 말한다. ") if reopening else "") + "답변:")
        try:
            out = await self._svc._generate_with_retry(prompt=prompt, system_instruction=system, max_tokens=300, thinking_budget=0,
                                                       call_type="sim_leader", temperature=0.0)
            self.usage["calls"] += 1
            return self._strip_echo((out or fact).strip().split("\n")[0][:400], coach_text) or fact
        except Exception as e:  # noqa: BLE001
            print(f"!! 시뮬 리더 LLM 실패({e}) → 사실 그대로")
            return fact


# ══════════════════════════════════════════════════════════════════════════════
# 서버(코치마다 sqlite + uvicorn) — --serve 로 자기 자신을 서브프로세스로 띄운다
# ══════════════════════════════════════════════════════════════════════════════
def _serve() -> None:
    port = int(os.environ["SIM_PORT"]); db = os.environ["SIM_DB"]; usage = os.environ["SIM_USAGE"]
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db}"
    os.environ["USE_PHASE3A"] = "true"
    os.environ["FM_SYNTHETIC_CHECK"] = "0"
    os.environ.setdefault("FM_PREWARM", "0")
    os.chdir(ROOT)
    from diag_project import llm_service
    _orig_rec = llm_service.USAGE_METER.record

    def _rec(call_type, model, inp, out, thoughts, cache_write=0, cache_read=0):
        try:
            with open(usage, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.strftime("%H:%M:%S"), "call_type": call_type, "model": model, "in": int(inp or 0),
                                    "out": int(out or 0), "think": int(thoughts or 0), "cw": int(cache_write or 0), "cr": int(cache_read or 0)}) + "\n")
        except Exception:  # noqa: BLE001
            pass
        return _orig_rec(call_type, model, inp, out, thoughts, cache_write, cache_read)
    llm_service.USAGE_METER.record = _rec
    cap = usage.replace("sim_usage_", "sim_prompts_")
    _orig_gen = llm_service.GeminiService._generate_with_retry

    async def _patched(self, *args, **kwargs):
        out = await _orig_gen(self, *args, **kwargs)
        try:
            prompt = kwargs.get("prompt") if "prompt" in kwargs else (args[0] if args else "")
            if str(kwargs.get("call_type", "")).startswith("coach"):
                with open(cap, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": time.strftime("%H:%M:%S"), "call_type": kwargs.get("call_type"),
                                        "system_tail": (kwargs.get("system_instruction") or "")[-2500:], "prompt_tail": (prompt or "")[-1500:],
                                        "response": out if isinstance(out, str) else str(out)}, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001
            pass
        return out
    llm_service.GeminiService._generate_with_retry = _patched
    if os.environ.get("SIM_TOPICS"):
        # (2026-11-13 P12) 시뮬 전용 — 영역 순서를 바꿔 돌린다(예: 조직관리,사람관리). 제품 코드는 그대로이고 이 서버 프로세스의 순서 캐시만 바꾼다.
        from diag_project.routes import diagnoses as _D_sim
        from diag_project.services import chapter_translator as _CT_sim
        _names_sim = [x.strip() for x in os.environ["SIM_TOPICS"].split(",") if x.strip()]
        _D_sim._topic_order_cache = _names_sim
        _CT_sim.CHAPTER_ORDER[:] = [_CT_sim.TOPIC_TO_CHAPTER[x] for x in _names_sim]
        # (P12e) 첫 영역이 조직관리가 아닐 때 — 영역 시작 전(current_topic='General')의 기본 영역도 순서의 첫 영역으로(시뮬 서버에서만).
        #   topic_to_chapter 를 이름으로 불러 쓰는 모듈이 여럿이라 함수가 아니라 변환표에 'General' 을 넣는다.
        _CT_sim.TOPIC_TO_CHAPTER["General"] = _CT_sim.CHAPTER_ORDER[0]
    import uvicorn
    uvicorn.run("diag_project.main:app", host="127.0.0.1", port=port, log_level="info")


def _start_server(tag: str, coach: str, port: int, out_dir: Path, *, provider: str, stub: bool) -> subprocess.Popen:
    db = out_dir / f"sim_{tag}_{coach}.db"
    usage = out_dir / f"sim_usage_{tag}_{coach}.jsonl"
    for f in (db, usage):
        if f.exists():
            f.unlink()
    env = dict(os.environ, SIM_PORT=str(port), SIM_DB=str(db), SIM_USAGE=str(usage), LLM_PROVIDER=provider)
    if stub:
        env["FM_LLM_STUB"] = "1"
    else:
        env.pop("FM_LLM_STUB", None)
    log = open(out_dir / f"sim_server_{tag}_{coach}.log", "w")
    return subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve"], env=env, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT)


def _cost_usd(usage_path: Path) -> float:
    try:
        from diag_project.llm_service import _PRICE
    except Exception:  # noqa: BLE001
        return 0.0
    total = 0.0
    if not usage_path.exists():
        return 0.0
    for ln in usage_path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(ln)
        except Exception:  # noqa: BLE001
            continue
        pr = _PRICE.get(r.get("model") or "", {"in": 0.1, "out": 0.5})
        total += (r.get("in", 0) * pr["in"] + (r.get("out", 0) + r.get("think", 0)) * pr["out"]) / 1_000_000
    return round(total, 4)


# ══════════════════════════════════════════════════════════════════════════════
# 클라이언트 — 한 코치 한 세션
# ══════════════════════════════════════════════════════════════════════════════
async def run_session(tag: str, coach: str, port: int, out_dir: Path, profile: dict, *, chapters: int, provider: str, stub: bool,
                      max_turns: int = 160, stop_after: str | None = None) -> dict:
    """stop_after — (2026-12-03 P23-3, 점검용) 코치 턴의 종류(instruction_used)가 이 값인 응답을 받으면 거기서 멈춘다.
    예: COMPETENCY_ALIGN — 첫 인사부터 첫 영역의 정의 답을 받는 턴까지만 돌고 사례에 들어가기 전에 끝낸다."""
    import httpx
    base = f"http://127.0.0.1:{port}/api/v1"
    db = out_dir / f"sim_{tag}_{coach}.db"
    coach_id = f"10000000-0000-0000-0000-0000000000{int(coach) + 10:02d}"
    leader = Leader(profile, stub=stub, provider=provider)
    async with httpx.AsyncClient(timeout=300.0) as c:
        for _ in range(180):
            try:
                await c.get(f"http://127.0.0.1:{port}/docs", timeout=2.0)
                break
            except Exception:  # noqa: BLE001
                await asyncio.sleep(1)
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db}"
        from diag_project.database import async_session
        from diag_project.models.participant import Participant
        from diag_project.services.participant_auth import create_participant_token
        pid = uuid.uuid4()
        for _try in range(30):
            try:
                async with async_session() as s:
                    s.add(Participant(id=pid, email=f"{tag}-{coach}-{pid.hex[:6]}@local.test", name="박기진", is_active=True))
                    await s.commit()
                break
            except Exception:  # noqa: BLE001
                await asyncio.sleep(1)
        else:
            raise RuntimeError("participant insert 실패")
        hdr = {"Authorization": f"Bearer {create_participant_token(pid)}"}
        r = await c.post(f"{base}/diagnoses/start", json={"coach_id": coach_id, "participant_id": str(pid), "template_id": TEMPLATE_ID}, headers=hdr)
        r.raise_for_status()
        sid = r.json()["session_id"]
        coach_text = r.json().get("coach_response_message") or ""
        leader.history.append(("model", coach_text))
        t0 = time.time()
        queue = list(ONBOARDING)
        turns = 0
        chapters_done = 0
        meta: dict = {}
        while turns < max_turns:
            if queue:
                u = queue.pop(0)
            else:
                u = await leader.answer(coach_text, chapter=meta.get("chapter"), instr=meta.get("instruction_used"),
                                        target_sub=meta.get("target"), bei_state=meta.get("bei_state"), probe=meta.get("probe_type_used"), bei=meta.get("bei"))
            leader.history.append(("user", u))
            r = await c.post(f"{base}/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
            turns += 1
            if r.status_code >= 400:
                print(f"!! {tag}_{coach} turn {turns} HTTP {r.status_code}: {r.text[:300]}")
                break
            body = r.json()
            coach_text = body.get("coach_response_message") or ""
            meta = body.get("_phase3a_metadata") or {}
            leader.history.append(("model", coach_text))
            if body.get("is_session_completed") or body.get("is_terminated"):
                break
            if stop_after and meta.get("instruction_used") == stop_after:
                break
            if body.get("needs_user_decision"):
                r2 = await c.post(f"{base}/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": CONTINUE}, headers=hdr)
                coach_text = (r2.json() or {}).get("coach_response_message") or coach_text
                meta = (r2.json() or {}).get("_phase3a_metadata") or meta
                leader.history.append(("model", coach_text))
            elif body.get("is_topic_completed") and body.get("has_next_chapter"):
                chapters_done += 1
                if chapters_done >= chapters:
                    break
                r2 = await c.post(f"{base}/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": NEXT}, headers=hdr)
                coach_text = (r2.json() or {}).get("coach_response_message") or coach_text
                meta = (r2.json() or {}).get("_phase3a_metadata") or meta
                leader.history.append(("model", coach_text))
        elapsed = time.time() - t0
    con = sqlite3.connect(str(db))
    sid_h = sid.replace("-", "")
    rows = con.execute("select turn_index, role, chapter, probe_type_used, instruction_used, content from chat_messages "
                       "where session_id=? order by created_at, turn_index", (sid_h,)).fetchall()
    sad = con.execute("select self_assessment_data, status, current_topic from diagnosis_sessions where id=?", (sid_h,)).fetchone()
    con.close()
    store = json.loads(sad[0]) if sad and sad[0] else {}
    gl = {(g.get("ch"), g.get("t")): g for g in store.get("guard_log", []) if isinstance(g, dict)}
    gl_t = {g.get("t"): g for g in store.get("guard_log", []) if isinstance(g, dict)}   # 종료 턴은 다음 챕터로 태깅되므로 t 로 보조 매칭
    # (2026-11-11) 행과 guard 짝짓기는 순서대로 — 챕터 종료 턴은 메시지가 다음 챕터로 태깅되고 t 가 챕터마다 겹쳐, (챕터, t)·t 만으로는
    #   다른 턴의 guard 가 붙었다(종료 턴의 소요·요약 모드가 엉뚱한 SWEEP 턴 값으로 보였다). guard_log 는 코치 턴 순서라 (t, instr) 가 같은 다음 항목을 차례로 잇는다.
    _gl_seq = [g for g in store.get("guard_log", []) if isinstance(g, dict)]
    _gp = 0

    def _guard_for(t, instr, ch):
        nonlocal _gp
        for k in range(_gp, min(len(_gl_seq), _gp + 4)):
            if _gl_seq[k].get("t") == t and _gl_seq[k].get("instr") == instr:
                _gp = k + 1
                return _gl_seq[k]
        return gl.get((ch, t)) or gl_t.get(t)

    out_rows = [{"t": t, "role": role, "chapter": ch, "probe": probe, "instr": instr, "content": content,
                 "guard": (_guard_for(t, instr, ch) if role == "model" else None)} for t, role, ch, probe, instr, content in rows]
    ledger = {k: store.get(k) for k in ("chapter_state", "bei_turns", "episodes", "covered", "weak", "sweep_asked", "unconfirmed",
                                        "no_case_subs", "repeat_subs", "asked_subs", "anchored_subs", "final_ask") if store.get(k) is not None}
    truth = {"episodes": [{"id": e["id"], "chapter": e["chapter"], "subs": e["subs"], "used": e["id"] in leader.used} for e in profile["episodes"]],
             "no_case_subs": profile.get("no_case_subs") or []}
    result = {"session": sid, "coach": coach, "provider": provider, "stub": stub, "status": sad[1] if sad else None,
              "topic": sad[2] if sad else None, "elapsed_s": round(elapsed), "turns": turns, "rows": out_rows, "ledger": ledger, "truth": truth,
              "cost_usd": _cost_usd(out_dir / f"sim_usage_{tag}_{coach}.jsonl"), "leader_llm_calls": leader.usage["calls"],
              "guard_log": _gl_seq}
    json.dump(result, open(out_dir / f"sim_result_{tag}_{coach}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"=== {tag}_{coach} status={result['status']} topic={result['topic']} rows={len(rows)} turns={turns} {elapsed:.0f}s cost=${result['cost_usd']}")
    return result


def dump_transcript(path: str) -> str:
    d = json.load(open(path, encoding="utf-8"))
    from diag_project.data.coaches_persona import COACHES_PERSONA
    name = COACHES_PERSONA.get(str(d.get("coach")), {}).get("name", d.get("coach"))
    L = [f"# {name} · {d.get('provider')}{' · stub' if d.get('stub') else ''} · {d.get('topic')} · {d.get('turns')}턴 · ${d.get('cost_usd')}", ""]
    for r in d["rows"]:
        g = r.get("guard") or {}
        tag = ""
        if r["role"] == "model":
            bits = [r.get("instr") or ""]
            if g.get("episode") is not None:
                bits.append(f"사례{g.get('episode')}·턴{g.get('ep_turn')}·슬롯{g.get('slots_filled')}")
            if g.get("closed"):
                bits.append(f"종료 {g['closed']}" + ("('그 뒤' 답 없음)" if g.get("close_why") == "then_none" else "") + f" → {g.get('mapped')}")
            if g.get("format_miss"):
                bits.append(f"형식미해결 {g['format_miss']}")
            tag = " [" + " | ".join(b for b in bits if b) + "]"
        who = "리더" if r["role"] == "user" else name.split(" ")[0]
        L.append(f"{who}{tag}: {r['content']}")
        L.append("")
    led = d.get("ledger") or {}
    if led:
        L.append("## 원장")
        L.append(json.dumps({k: led.get(k) for k in ("bei_turns", "covered", "sweep_asked", "unconfirmed", "no_case_subs", "repeat_subs", "chapter_state")}, ensure_ascii=False, indent=1))
    return "\n".join(L)


async def analyze_result(path: str) -> None:
    """(2026-11-05 3단계) sim_result_*.json 의 세션을 그 sqlite 로 서버를 다시 띄워 분석(Sonnet) 1회 실행 → 비용·analysis_lint 표.
    CLAUDE.md 규칙: 분석은 지시문에 횟수·USD 가 있을 때만, 1회씩."""
    import httpx
    out_dir = Path(path).resolve().parent
    m = re.match(r"sim_result_(.+)_(\d+)\.json$", Path(path).name)
    if not m:
        raise SystemExit("sim_result_TAG_COACH.json 형식이어야 합니다")
    tag, coach = m.group(1), m.group(2)
    d = json.load(open(path, encoding="utf-8"))
    sid = d["session"]
    db = out_dir / f"sim_{tag}_{coach}.db"
    usage = out_dir / f"sim_usage_{tag}_{coach}_analysis.jsonl"
    if usage.exists():
        usage.unlink()
    port = int(os.environ.get("RP_PORT_BASE", "8070"))
    env = dict(os.environ, SIM_PORT=str(port), SIM_DB=str(db), SIM_USAGE=str(usage), LLM_PROVIDER=d.get("provider") or "claude")
    env.pop("FM_LLM_STUB", None)
    log = open(out_dir / f"sim_server_{tag}_{coach}_analysis.log", "w")
    proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve"], env=env, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT)
    try:
        con = sqlite3.connect(str(db))
        uid = con.execute("select user_id from diagnosis_sessions where id=?", (sid.replace("-", ""),)).fetchone()[0]
        con.close()
        from diag_project.services.participant_auth import create_participant_token
        hdr = {"Authorization": f"Bearer {create_participant_token(uuid.UUID(str(uid)))}"}
        async with httpx.AsyncClient(timeout=3600.0) as c:
            for _ in range(180):
                try:
                    await c.get(f"http://127.0.0.1:{port}/docs", timeout=2.0)
                    break
                except Exception:  # noqa: BLE001
                    await asyncio.sleep(1)
            t0 = time.time()
            r = await c.post(f"http://127.0.0.1:{port}/api/v1/reports/{sid}/analyze", headers=hdr)
            print(f"=== analyze {tag}_{coach} HTTP {r.status_code} {time.time() - t0:.0f}s {r.text[:200]}")
    finally:
        proc.terminate()
    print(f"분석 비용: ${_cost_usd(usage)} (usage {usage.name})")
    from tools.analysis_lint import main as _lint_main
    _lint_main(["--db", str(db)])


async def _main_async(args) -> None:
    out_dir = Path(os.environ.get("SIM_OUT") or os.getcwd())
    profile = _load_profile(args.profile)
    if getattr(args, "smalltalk", None):
        # (2026-11-11 P10-1) 스몰톡 답을 바꿔 돌린다 — 운영에서 본 '그냥 그래요' 같은 내용 없는 답의 경로(LLM 없이 고정 받기 + 예비 되물음) 확인용
        profile = dict(profile); profile["onboarding"] = {**(profile.get("onboarding") or {}), "smalltalk": args.smalltalk}
    coaches = [c for c in args.coaches.split(",") if c]
    if not args.stub:
        # (2026-11-15 P13b-7) 시뮬 리더(클라이언트 쪽) 호출의 토큰을 따로 적는다 — sim_result 의 cost_usd 는 서버(코치) 쪽 호출만 센다
        from diag_project import llm_service as _ls_cli
        _lead_usage = out_dir / f"sim_usage_{args.tag}_leader_{'-'.join(coaches)}.jsonl"
        if _lead_usage.exists():
            _lead_usage.unlink()
        _orig_rec_cli = _ls_cli.USAGE_METER.record

        def _rec_cli(call_type, model, inp, out, thoughts, cache_write=0, cache_read=0):
            try:
                with open(_lead_usage, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"call_type": call_type, "model": model, "in": int(inp or 0), "out": int(out or 0), "think": int(thoughts or 0)}) + "\n")
            except Exception:  # noqa: BLE001
                pass
            return _orig_rec_cli(call_type, model, inp, out, thoughts, cache_write, cache_read)
        _ls_cli.USAGE_METER.record = _rec_cli
    port_base = int(os.environ.get("RP_PORT_BASE", "8070"))
    servers = {c: (_start_server(args.tag, c, port_base + i, out_dir, provider=args.provider, stub=args.stub), port_base + i) for i, c in enumerate(coaches)}
    await asyncio.sleep(3)
    try:
        results = await asyncio.gather(*[run_session(args.tag, c, port, out_dir, profile, chapters=args.chapters, provider=args.provider, stub=args.stub,
                                                     stop_after=getattr(args, "stop_after", None))
                                         for c, (_, port) in servers.items()], return_exceptions=True)
        for c, res in zip(servers, results):
            if isinstance(res, Exception):
                print(f"!! {args.tag}_{c} 실패: {type(res).__name__}: {str(res)[:300]}")
    finally:
        for proc, _ in servers.values():
            proc.terminate()
    if not args.stub:
        print(f"시뮬 리더 호출 비용(코치별 cost_usd 에 들어 있지 않음): ${_cost_usd(_lead_usage)} ({_lead_usage.name})")
    print("ALL DONE")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="BEI 시뮬 리더")
    ap.add_argument("tag", nargs="?")
    ap.add_argument("--coaches", default="5,2")
    ap.add_argument("--chapters", type=int, default=1)
    ap.add_argument("--provider", default=os.environ.get("LLM_PROVIDER", "claude"))
    ap.add_argument("--stub", action="store_true")
    ap.add_argument("--profile", default=str(ROOT / "tools/sim_profiles/edu_team_lead.json"))
    ap.add_argument("--smalltalk", help="스몰톡 답 바꾸기(예: '그냥 그래요')")
    ap.add_argument("--topics", help="영역 순서 바꾸기(시뮬 전용, 예: '조직관리,사람관리')")
    ap.add_argument("--stop-after", default=None, help="(P23-3, 점검용) 코치 턴 종류가 이 값인 응답에서 멈춘다 — 예: COMPETENCY_ALIGN(라포 구간 점검)")
    ap.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--dump", help="sim_result_*.json 전문 출력")
    ap.add_argument("--analyze", help="sim_result_*.json 의 세션을 분석(Sonnet 1회) — 지시문에 횟수·USD 가 있을 때만")
    ap.add_argument("--progressed-only", action="store_true",
                    help="(P19, 시험용) --analyze 와 함께 — 대화가 진행된 영역만 분석한다(FM_ANALYZE_PROGRESSED_ONLY=1). 운영은 늘 다섯 영역을 분석한다")
    args = ap.parse_args(argv)
    if getattr(args, "topics", None):
        os.environ["SIM_TOPICS"] = args.topics
    if args.serve:
        _serve()
        return 0
    if args.analyze:
        if args.progressed_only:
            os.environ["FM_ANALYZE_PROGRESSED_ONLY"] = "1"      # 분석 서버가 이 환경 변수를 물려받는다
        asyncio.run(analyze_result(args.analyze))
        return 0
    if args.dump:
        print(dump_transcript(args.dump))
        return 0
    if not args.tag:
        ap.error("TAG 가 필요합니다")
    asyncio.run(_main_async(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
