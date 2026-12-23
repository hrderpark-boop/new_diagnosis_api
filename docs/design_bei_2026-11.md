# BEI형 대화 구조 설계안 — 2026-11 (0단계, 코드 없음)

작성 2026-11-04. 검토자 승인 전까지 코드를 바꾸지 않는다.

**바꾸는 것 한 줄**: "하위역량 26개 × 앵커 1 + 후속 1~2"(설문형) → "챕터당 사례 2~3개 심층 + 미충족 하위역량 보완"(BEI형).
10/23~11/4 의 가드·고정 문장은 안전망으로 남기되, 문장은 LLM 이 쓰고 백엔드는 감독(슬롯 추적·커버리지·종료 판단)만 한다.

줄 번호는 현재 main(5a80d20) 기준. 약칭: D = `diag_project/routes/diagnoses.py`, I = `services/instruction_decider.py`,
T = `services/traversal.py`, E = `services/event_tracker.py`, L1/L2/L3 = `prompts/phase3a/layer{1,2,3}_*.py`, S = `diag_project/llm_service.py`.

---

## 0. 현재 구조에서 확인한 사실 (설계의 전제)

| 사실 | 위치 | 설계에 미치는 영향 |
|---|---|---|
| 원장은 전부 `DiagnosisSession.self_assessment_data` JSON 한 컬럼. 순회 원장 4키(`asked_subs`·`current_target`·`turns_on_target`·`result_probed`) + 탐침 이력 + 문체 카운터 + guard_log | T:116, D:3263~3410 | 스키마 변경 없이 키만 바꾼다 |
| 챕터 종료는 "그 챕터 하위역량 **전부** asked" 가 필수(`_unexplored_remaining`). 서킷브레이커(16/13/22/13/13턴)도 그 전엔 안 닫힘 | I:765~773 | 사람관리는 사실상 9×3=27턴. 새 구조는 예산을 절대값으로 건다 |
| 사건(Event)은 LLM 자기보고가 아니라 코치 질문 정규식으로 리더 답 원문을 S/T/A/R 칸에 통째로 넣는 휴리스틱. T 칸은 거의 안 참 | E:73~105, D:3472~3537 | 슬롯 판정을 Haiku 로 바꾸고 Event 행은 사례 1개=1행으로 다시 쓴다 |
| 분석의 판정 단위는 전부 하위역량. 같은 발화를 여러 하위역량 근거로 쓰는 것을 막는 코드 없음(`_audit_multi_mapping` 은 경고만, dedup 없음) | S:1506, S:2274~2311 | 사례 1개 → 하위역량 여러 개 배정이 이미 가능. 분석 코드 수정 최소 |
| measured = `asked ∧ evidence≥1 ∧ 게이트 통과`(`scoring.is_measured`, `_finalize_ledger`). 그 외는 전부 '사례 미확인' 1.0 | `scoring.py:36`, S:1878~1940, `report_ledger.py:139` | asked 의 뜻을 "사례로 증명됐거나 SWEEP 에서 물은 것" 으로 재정의하면 `is_measured` 는 그대로 |
| 분석에 들어가는 Event 는 챕터 전문 뒤 `[수집된 핵심 사건]` 텍스트 블록 한 군데 | `routes/reports.py:56~94` | 사례 행을 거기 쓰면 분석 입력이 구조를 얻는다 |
| 턴당 LLM 호출: 본 호출 1 + 조건부 재생성(13곳 각 1회) + 사다리 판정 최대 3 | D:1073~1150, 8-x 단계 | 새 구조는 본 1 + 슬롯 판정 1 + 재생성 ≤2 로 고정 |
| `FM_LLM_STUB=1` 은 코치 본 호출·재생성만 스텁. 판정 호출은 None(폴백) | S:1413~1421, `llm_judge.py:17` | 슬롯 판정·매핑 호출도 스텁 분기를 넣어야 1단계 스모크가 완주한다 |
| Haiku 5.5 요율 in 0.10 / out 0.50 USD/1M. 10/29 실측 대화 비용 ≈ $0.087/세션 | S:295, 메모리 | 아래 비용 추정의 근거 |

---

## 1. 챕터 상태기계

```
DIAGNOSIS_CONFIRM ─정의 답 실질─▶ ALIGN ─1턴─▶ EPISODE(1) ─종료─▶ [매핑] ─▶ EPISODE(2) ─▶ [매핑] ─┬─▶ EPISODE(3) ─▶ [매핑] ─▶ SWEEP ─▶ CLOSE
                                                                                           └─(예산·커버리지 조건)──────────▶ SWEEP ─▶ CLOSE
```

상태는 원장 `chapter_state[chapter] ∈ {confirm, align, episode, sweep, close}` 에 명시적으로 둔다(지금은 메시지 표식에서 매 턴 역산, I:947~1016).
리더 턴 수 `bei_turns[chapter]` 는 ALIGN 앵커에 대한 첫 답부터 센다(정의 답은 별도 1턴).

| 상태 | 진입 | 이 상태에서 나가는 코치 턴 | 종료(다음 상태로) |
|---|---|---|---|
| **DIAGNOSIS_CONFIRM** | 챕터 시작(첫 챕터는 INTRO 동의 뒤, 이후 챕터는 전환 팝업 동의 뒤) | 고정 정의 질문 1문장(`definition_question`, 8-k 유지) | 정의 답 실질(10자 이상, `def_reask` 1회 유지) → ALIGN |
| **ALIGN** | 정의 답 수신 | [LLM 되받기 2~3문장] + [고정 정의] + [목록] + [고정 안내] + **"먼저 하나를 깊게 들어볼게요."(신규 고정, 페르소나 6종)** + [사례 1 여는 앵커] | 즉시(1턴) → EPISODE(1). 답이 '네/넵' 이면 앵커 재질문 1회(`reask_anchor` 유지) |
| **EPISODE(n)** | 여는 앵커 발화됨 | 매 턴: [되받기 1~3] + [미충족 슬롯을 향한 질문 1] (LLM 전체 작성) | 아래 §2 종료 조건 → 매핑 호출 → 다음 상태 결정(§1-1) |
| **SWEEP** | 사례 단계 끝 | 커버리지 없는 하위역량마다 [되받기] + 앵커 1 → (사례가 나오면) 후속 ≤1 | 미커버 0 또는 예산 소진 → CLOSE |
| **CLOSE** | SWEEP 끝 | 8-d 템플릿(요약 2문장 + `chapter_end_bridge`, 유지) → 전환 팝업. 마지막 챕터는 DIAGNOSIS_COMPLETE | 다음 챕터 DIAGNOSIS_CONFIRM |

### 1-1. 사례 수와 예산 (챕터 리더 턴 16~20)

| 챕터 | 하위역량 | 예산 B(리더 턴) | 비고 |
|---|---|---|---|
| 조직관리 | 4 | 16 | 2사례 × ≤8 이면 SWEEP 0턴. 매핑이 3/4 이상 덮으면 통과 기준 충족 |
| 성과관리 | 5 | 18 | |
| 사람관리 | 9 | 20 | 3사례가 5~6개를 덮고 SWEEP 이 3~4개 |
| 일관리 | 5 | 18 | |
| 자기관리 | 3 | 16 | |

- 사례 종료 뒤 결정: `남은 턴 = B − bei_turns`, `미커버 = 챕터 하위역량 − covered(strong)`, `예비 = min(미커버, 3)`.
  - 사례 수 < 2 → EPISODE(n+1).
  - 사례 수 = 2 → `미커버 ≥ 2 and 남은 턴 − 예비 ≥ 5` 이면 EPISODE(3), 아니면 SWEEP.
  - 사례 수 = 3 → SWEEP.
- EPISODE 안에서 `bei_turns ≥ B − 1` 이면 사례를 강제 종료(매핑은 그대로 호출).
- 리더가 종료 의사(명시)면 현 상태와 무관하게 CLOSE(기존 0.7 블록 I:547~574 유지, `CHAPTER_ONE_MORE_ASK` 는 삭제 — 사례 중간이면 "지금 사례만 마무리할게요" 1턴 뒤 CLOSE).
- 지금의 `MAX_TURNS`(40/50) 안전망은 남긴다(I:242). `MIN_EVENTS`·`MIN_TURNS_BEFORE_END`·`MIN_EXPLORED`·`chapter_turn_cap` 은 삭제.

---

## 2. EPISODE 슬롯 6개

| # | 슬롯 키 | 뜻 | 충족 기준(판정 프롬프트에 그대로 씀) |
|---|---|---|---|
| 1 | `context` 상황·시점 | 언제, 누구와, 무엇이 걸려 있었나 | 시점(연·분기·"지난달" 등 상대 표현 포함)과 상대 또는 대상이 둘 다 있음 |
| 2 | `action` 리더 행동 | 리더가 **직접** 한 말·결정·행동 | 1인칭 행동 서술("제가 …했다"). 팀이 한 일·방침 설명만이면 partial |
| 3 | `reaction` 상대 반응 | 팀원·상대가 어떻게 받았나 | 상대의 말·행동·태도 변화가 하나라도 있음 |
| 4 | `result` 결과 | 그 뒤 무엇이 달라졌나(정성 허용) | 변화 서술 1개. "잘 됐다" 만이면 partial |
| 5 | `criterion` 판단 기준 | 왜 그렇게 했나, 버린 선택지 | 이유 또는 트레이드오프 1개 |
| 6 | `reflection` 다시 한다면·배운 것 | 돌아보며 바꿀 점 또는 배운 점 | 1개 |

### 2-1. 판정 — Haiku 1콜/턴

- 호출 시점: 리더 답 수신 직후, 코치 본 호출 **전**(결과가 이번 턴 프롬프트에 들어간다).
- 입력: 이 사례의 전문(코치 질문 + 리더 답, 여는 앵커부터) + 직전 슬롯 상태. 출력(JSON 스키마, `llm_schemas` 에 추가):
  `{"slots": {key: {"status": "filled|partial|empty", "quote": "리더 원문 그대로"}}, "no_case": bool, "switched_case": bool}`
- 결정론 병합: `filled` 는 되돌리지 않는다(sticky). `quote` 는 `filter_verbatim`(`level_gate.py:514`)로 원문 검증, 없으면 status 를 partial 로 강등.
- `no_case`(그런 일이 없다·기억 안 남) → §2-3. `switched_case`(다른 사례로 넘어감) → 사례 카드에 "직전 사례로 돌아가는 질문" 지시 1회, 다음 턴에도 참이면 현 사례 종료 후 새 사례로 등록(여는 앵커 없이, opener_sub = 매핑 결과).
- 실패·타임아웃 → 직전 상태 유지, guard_log `slot_judge=error`. 스텁(`FM_LLM_STUB`) → 턴 번호로 순서대로 한 슬롯씩 filled(1단계 스모크용).
- 비용: 입력 ≈ 1.5k·출력 ≈ 0.15k 토큰 → ≈ $0.0002/턴. 세션 100턴 ≈ $0.02.

### 2-2. 종료 조건

- `6/6 filled` **또는** 사례 리더 턴 = 8 **또는** 챕터 예산 도달(§1-1).
- 6/6 이 리더 턴 4 이전에 오면(장황형 리더) 그대로 종료한다. "사례당 5~8턴" 은 2단계 통과 기준(시뮬 지표)이지 강제 규칙이 아니다.
- 질문 순서는 LLM 이 정하되 사례 카드에 우선순위를 준다: context → action → reaction → result → criterion → reflection. `reflection` 은 `result` 가 filled 이후에만 지시한다.

### 2-3. 사례가 없을 때 (옛 ANCHOR_REASK 2·3회·ABSENCE_PROBE 의 재정의)

| 상황 | 처리 | 원장 |
|---|---|---|
| 여는 앵커 뒤 '네/넵/??' 단답 | `reask_anchor`("그럼 여쭤볼게요.") + 같은 앵커 1회(입력 이상 `ack_reask` 유지) | `anomaly_counts` |
| 여는 앵커 뒤 `no_case` 또는 2번째 단답 | LLM 에 "더 작은 단위로 1회 재질문"(EPISODE_RETRY) — 리더 턴 1 소모 | — |
| 재질문 뒤에도 `no_case` | 사례 폐기(leader_turns ≤ 2), opener_sub 를 `no_case_subs` 에 기록, 다른 하위역량 앵커로 새 사례 | `episodes[].status = "no_case"` |
| SWEEP 앵커 뒤 `no_case` 또는 단답 2회 | 그 하위역량을 `unconfirmed[chapter]` 에 기록(기존 키 D:958), 다음 앵커 | `unconfirmed` |

`reask_anchor_2`·`skip_item` 문장(`PERSONA_LINES`)은 삭제한다.

---

## 3. 사례 → 하위역량 매핑과 커버리지 원장

### 3-1. 매핑 — 사례 종료 시 Haiku 다중 라벨 1콜

- 입력: 사례 전문 + 이 챕터 하위역량 목록(이름 + `COMPETENCY_FRAMEWORK[..]["indicators"][k]["description"]` 1줄 + `SUBCOMPETENCY_MUST_ASK` 의 '행동:' 항목).
- 출력: `{"labels": [{"sub_key", "strength": "strong|weak", "quote"}]}`. `strong` = 그 하위역량의 **리더 행동**이 원문에 있음(태도·방침 설명만이면 weak). `quote` 는 verbatim 검증.
- 결정론 후처리: strong 상한 3개(넘으면 quote 가 긴 순), opener_sub 는 strong 이 아니어도 `weak` 로 최소 기록.
- SWEEP 후속 답에도 같은 호출을 쓴다(사례 전문 = 앵커 + 답 1~2턴).
- 비용 ≈ $0.0005/회, 세션 15회 ≈ $0.01.

### 3-2. 커버리지 원장 (신규 키, 모두 `self_assessment_data` 안)

```
episodes[chapter] = [{idx, opener_sub, opened_at_turn, leader_turns, slots{...}, status: done|no_case|budget|switched, labels[...]}]
covered[chapter]  = {sub_key: [{"episode": idx, "strength", "quote"}]}      # "사례 N 에서 증명"
sweep_asked[chapter] = [sub_key]                                             # SWEEP 앵커가 나간 것
unconfirmed[chapter] = [sub_key]                                             # 기존 키, 뜻만 §2-3 로
chapter_state[chapter], bei_turns[chapter], episode_slot_used[chapter] = [idx]   # 페르소나 슬롯 사례당 1회
```

### 3-3. 기존 asked / anchored 원장과의 관계

| 기존 키 | 처분 | 이유 |
|---|---|---|
| `asked_subs` | **유지, 파생값으로** — 사례 종료·SWEEP 앵커 때 `covered(strong) ∪ sweep_asked` 를 써넣는다 | `reports.py:30 _build_asked_subcompetencies`, self_eval, admin, report_prewarm 이 읽는다. 쓰는 쪽만 바꾸면 읽는 쪽 무수정 |
| `anchored_subs` | **유지** — 여는 앵커·SWEEP 앵커가 실제로 나간 하위역량 | `report_ledger.anchor_delivered` 와 누설 사전이 앵커 사전을 참조. 분석에서는 미사용이므로 부담 없음 |
| `current_target`·`turns_on_target`·`result_probed`·`probes_on_sub`·`action_probed`·`generalize_probed`·`generalize_pending`·`generalized`·`generalized_text`·`ladder_*`·`quantify_used`·`direct_q_count`·`emotion_q_count`·`contrast_q_count`·`persona_slot_used`·`michael_q_pending`·`bridge_idx`·`attitude_*`·`anchor_variant`(유지)·`ladder_avoid`(삭제) | **삭제**(anchor_variant 제외) | §6 삭제 목록의 기계가 쓰는 값. LLM 실패 롤백(`snapshot_ledger`)은 새 키 묶음으로 교체 |
| Event 테이블 | **유지, 사례 1개 = 1행** — 사례 종료 시 `situation=context quote, action, result`, `mapped_subcompetency = strong 라벨 ','.join`, `summary`, `is_complete = 6/6`, `tags = [weak 라벨]` | 분석 입력 `[수집된 핵심 사건]` 블록(`reports.py:77~94`)과 `conversation_compressor` 의 사건 요약이 그대로 동작 |

---

## 4. SWEEP

- 대상: `챕터 하위역량 − covered(strong)`, 순서는 `order_by_priority`(정의 순서 첫 항목 고정 + ALIGN 키워드 우선, T:40 유지).
- 턴 구성: 코치 턴 = [LLM 되받기 1~2] + **앵커 1(사전 52문, 페르소나 어미, 백엔드 삽입)**. LLM 의 자체 질문은 지운다(8-b ALIGN 과 같은 방식 `strip_trailing_question`).
- 후속 ≤1: 슬롯 판정에서 `action` 이 filled|partial 이고 `남은 턴 > 남은 미커버 수` 일 때만 LLM 질문 1턴(가장 비어 있는 슬롯 중 `action`→`result` 우선). 그 뒤 매핑 호출 → covered 에 `{"episode": "sweep", ...}`.
- `no_case`·단답 2회 → `unconfirmed`. 예산이 먼저 끝나면 남은 하위역량은 **미탐색**(asked 아님)으로 남긴다.
- SWEEP 안에서 리더가 긴 사례를 꺼내도 사례로 승격하지 않는다(후속 1턴까지). 예산 보호.

---

## 5. 분석 파이프라인 영향

| 질문 | 답 | 할 일 |
|---|---|---|
| `evidence_reselect` 가 사례 1개를 하위역량 여러 개에 배정할 수 있는가 | **이미 가능**. 재선택은 하위역량별·챕터 전문 기준이고(`level_gate.py:544`), 심층 분석도 "각 하위 지표를 독립 판정"(S:1658). 중복 금지 코드 없음 | 없음. `_audit_multi_mapping`(S:2274) 임계 "3개 이상 + 레벨 차 2" 는 BEI 에서 정상 상황이므로 경고 문구만 "검토 권고" 로 낮춘다 |
| 심층 분석이 사례를 알게 할 방법 | 지금은 `asked_subs` 로 "탐색 집중 대상" 블록(S:1537~1550)만 받는다 | 블록을 `covered` 로 확장: "하위역량 X — 사례 N(인용 '…')에서 증명". 심층이 그 인용 주변을 먼저 본다. 토큰 +300 이내 |
| `is_measured(asked, evidence)` | asked 의 뜻만 바뀜(§3-3) | 코드 무수정 |
| "사례 미확인" 재정의 | 현재: measured 아니면 전부 1.0 + `unconfirmed_kind ∈ {generalized, no_answer}`, `probe_deficit = not(generalize_probed ∧ probes≥3)` (`report_ledger.py:139~200`) | 아래 표로 교체. `generalize_probed` 삭제에 따른 `probe_deficit` 식 교체 필수(안 바꾸면 전부 True) |

**사례 미확인의 세 갈래 (리포트 라벨)**

| 갈래 | 조건(원장) | 라벨 | 점수 | 배지 |
|---|---|---|---|---|
| `no_case` | `sub ∈ unconfirmed[chapter]` (SWEEP 또는 여는 앵커에서 1회 물었고 없음) | 사례 미확인 | 1.0 | 기존 "근거 제한적" |
| `not_explored` | covered 도 sweep_asked 도 아님(예산 소진) | 미탐색 | 없음(공란, 기존 `mark_not_explored` 경로) | "이번 진단에서 다루지 못함" |
| `gate_dropped` | covered 인데 게이트 탈락(`evidence_missing/failed`) | 사례 미확인 | 1.0 | "사례는 있었으나 행동 근거 부족" (신규 문구 1줄) |

`probe_deficit` 는 `not_explored` 에만 True. `tools/analysis_lint.py` 의 집계 열도 세 갈래로. 자가진단 경고("탐색 ≥2 인데 측정 0", `pilot_report.py`)는 `sweep_asked ∪ opener` 기준으로.

---

## 6. 삭제 목록 (죽은 코드 남기지 않음)

영향 범위는 조사 결과 기준. "함께" 열은 먼저 끊어야 하는 의존.

| # | 삭제 대상 | 코드 | 테스트(삭제·수정) | 함께 |
|---|---|---|---|---|
| a | 하위역량 단위 앵커 루프 | T: `MAX_TURNS_PER_SUB`·`CHAPTER_TURN_SLACK`·`STALL_WATCHDOG_TURNS`(죽은 코드)·`select_next_target`·`should_advance_target`·`advanced_to_new_target`·`breadth_satisfied`·`chapter_over_budget`·`progress_stalled`·`apply_probe_turn`·`bump_turns_only`·`pick_result_probe`(죽은 코드). I: `MIN_EXPLORED`·`MIN_EVENTS`·`MIN_TURNS_BEFORE_END`·`_chapter_can_close`·넓이 게이트 746~799·#12 STAR 분기 787~810. D: 프로브 스텝 1029~1297 전체, `_anchor_fallback` 2160, `ANCHOR_TRANSITIONS`, 8-m 2906~2919. instruction `STAR_INCOMPLETE`·`STAR_COMPLETE_NEW_EVENT`·`CONTINUE_NORMAL`·`CHAPTER_ONE_MORE_ASK`·`FIRST_TURN_AVOIDANCE`·`AVOIDANCE_DETECTED`·`ABSTRACT_AVOIDANCE`·`ABSENCE_PROBE`·`DUPLICATE_SUSPECTED`·`CROSS_CHAPTER_OPPORTUNITY`·`COMPETENCY_INTRO`·`ONBOARDING_LAUNCH`·`CHAPTER_CONTINUE_CONFIRMED`(죽은 값) | 삭제: test_traversal, test_target_advance_anchor, test_last_target_followup, test_fuzzy_asked, test_no_yield_no_close, test_guard_ordering(cap<MAX 단언). 수정: test_struct_1021, test_ledger_rollback(새 키), test_resume/restore(원장 보존 단언만), test_p0_dialogue(앵커 6인 구별·회전은 유지) | `order_by_priority`·`record_asked`·`record_anchored`·`asked_for_chapter`·`snapshot/restore_ledger` 는 유지(§3-3). `avoidance_detector` 는 LLM 미호출 신호로만 남겨 사례 카드에 "직전 답 짧음/회피" 한 줄로 전달 |
| b | 사다리 탐침 기계 | `data/ladder_questions.py` 전체, `llm_judge.ladder_already_answered`·`judge_rubric_level`, T:`ladder_probed`/`mark_ladder_probed`, D: 1087~1157·1269~1274·2492~2501·3013~3030(8-x)·3319~3337, L3:199~205, `leak_lexicon.py:45` 소스 제거 | 삭제: test_p5_ladder, test_p0_dialogue 의 ladder 5건, test_p6 의 `LADDER_QUESTIONS` 임포트. 수정: test_transcript_lint `test_probe_aggregation` | `PERSONA_LINES.result_a/result_b/quantify/one_more` 와 `output_guard.result_fallback_question`·`RESULT_FALLBACKS`·`needs_quantify_probe`·`T.RESULT_PROBE_POOL` 도 삭제 — 호출처(a 의 `_anchor_fallback`, d 의 `direct_q` 교체, bare_ref 2376, 결과 폴백 2700·2733, Jessica 수치 2533)가 전부 삭제 대상 |
| c | 일반화 탐침 | D:1239~1268·2486~2491·3290~3295, `PERSONA_LINES.generalize`, L3:206~212, T:277~282 | 삭제: test_p4_generalize_probe. 수정: test_p2_unconfirmed_policy(§5 세 갈래), test_gate_generalized_hotfix(`avoidance_detector.is_generalized_answer` 는 입력 신호로 유지하므로 임포트만 유지) | `report_ledger.probe_deficit` 식 교체(§5). `level_gate.split_generalized`(분석 쪽)는 무관·유지 |
| d | "직접 하신 일" 탐침 | `PERSONA_LINES.action`, T:`ACTION_FALLBACK_QUESTION`·`_ACTION_Q_RE`·`is_action_probe_text`·`action_probed`, `output_guard._DIRECT_ACTION_Q_RE`·`is_direct_action_question`, D:1224~1234·2425(`_AFQ`)·2449·2477·2479~2485·2502~2522·3277·3314~3318 | 삭제: test_p22 `test_action_probe_ledger_mirrors_result_probe`, test_p0 `test_direct_action_question_detector_and_soft_lines`·`test_p1_anomaly_escalation_and_direct_cap_wired` | 감정·대조 질문 챕터당 1회 상한(D:2421~2478)도 삭제 — 교체 문장이 `_AFQ` 였고, 새 구조에선 슬롯 카드가 질문 방향을 준다 |
| e | 고정 전환 다리 | `intro_messages.TRANSITION_BRIDGES`·`transition_bridge`(이미 미호출)·`target_bridge`·`target_bridges`·`target_bridge_lines`·`target_bridge_line`, D:`_bridge_idx` 706·8-j 2624~2668·8-n `_fixed_n` 다리 항목·2819~2826·8-w `_fixed_w` 다리 항목·3306 | 삭제: test_p3 `test_target_bridges_three_per_persona_and_rotation`, test_p23 `test_transition_bridges_three_per_persona_and_not_banned`, test_p0 `test_transition_bridges_are_not_state_reports`, test_transcript_lint `test_repeat_metrics_bridge_and_tail` 의 다리 부분 | 새 사례 여는 턴(§9)은 LLM 다리 1문장 + 백엔드 앵커. 8-d 의 `chapter_end_bridge`(챕터 간)는 유지 |
| f | 되받기 폴백 문장 | `receive_check.receive_fallback`·`_GENERIC_RECEIVE`(폴백 문구), D:2883~2886(`receive_fix=2`), `_rcv_snap`·`receive_src`(진단용) | 수정: test_p3 `test_receive_check_statements_and_quotes`(폴백 단언 제거), test_transcript_lint(폴백 열 → 재생성 횟수·미해결 열) | `check_receive`·`quote_phrase`·`splice_receive`·`lead_cap_for` 는 유지(8-n·린트가 씀). 2회 재생성 뒤에도 되받기가 없으면 **그대로 내보내고** guard_log `receive_miss=1` — 린트 "되받기 없는 턴 0" 으로 잡는다 |
| g | 9/22 리드 1문장 상한 | `output_guard.cap_lead_sentences` 667, D:2415~2420·2696·2706~2724(`lead_cap` hard), `docs/prompt_reduction_2026-09-22.md` §리드 상한 항목에 폐지 표기 | 삭제: test_output_guard `test_cap_lead_sentences_*`, test_p0 `test_lead_cap_keeps_dependent_clause_of_compound_question`. 수정: test_p23 `test_persona_lead_caps`(라포만) | `cap_leads_persona`·`persona_lead_cap` 은 라포 스몰톡(D:1806~1822)에서만 유지. 되받기 3문장 초과는 재생성 사유(자르지 않음) |
| h' | ANCHOR_REASK 2·3회 변형 | D:955~970(`reask_anchor_2`·`skip_item`·`skip_bridge`), `PERSONA_LINES.reask_anchor_2/skip_item`, 8-j `skip_bridge` 2635 | 수정: test_p0 `test_ack_after_anchor_reasks_anchor`(1회만), `test_persona_lines_have_all_new_keys` | §2-3 로 재정의. `reask_anchor` 1회는 유지 |
| 기타 | 반례 탐침 `CONTRARY_NEEDED`·`should_do_contrary`·`has_contrary_probe`, 태도 계기 질문(D:1206~1222·2670~2677), 수치 질문 교체(D:2393~2403), 결과 질문 재생성·반복 교체(D:2679~2737), 의미 반복 → 다음 앵커(D:2596~2622 의 "다음 앵커" 부분만), `CHAPTER_NO_YIELD_ULTIMATUM`(§2-3 no_case 가 대체), `event_tracker.plan_event_update`·`probe_type_for`·`is_attitude_statement`, `event_service` STAR 계산, `conversation_compressor` 의 사건 요약은 Event 행 기준이므로 유지 | 삭제: test_event_tracker(plan_event_update 부분), test_result_probe_and_style(결과 탐침 부분), test_p20 `test_closing_request_routes_by_breadth`·`test_quantify_scope`, test_probe_fallback_p12_p13, test_listen_and_bridges 의 결과 폴백 단언 | `should_suggest_pause`·`sitting_stats`·`is_substantive` 는 유지(E:51·138·152) |

Layer3 instruction 가이드(L3:810~1104, 33종)는 유지 11종(라포·INTRO·CONFIRM·ASK·ALIGN·META·PAUSE·ABORT 3종·INVALID·READY_TO_END) + 신규 5종(§8)으로 줄인다. `docs/postprocess_pipeline.md` 는 새 단계표로 다시 쓴다.

---

## 7. 유지 목록 (위치와 바뀌는 점)

| 기능 | 위치 | 바뀌는 점 |
|---|---|---|
| 정의 질문 | `intro_messages.definition_question`, 8-k D:2921 | 없음 |
| ALIGN 되받기+정의+목록+안내 | `align_render.render_align` 99, 8-b D:1871~1980, 8-z D:3077 | 끝을 `align_bridge`("먼저 {phrase}부터요.") → **`align_open`("먼저 하나를 깊게 들어볼게요." 6종)** + 사례 1 여는 앵커로. `SUBCOMPETENCY_TOPIC_PHRASE`·`align_topic_bridge` 삭제 |
| 입력 이상 처리 | `input_anomaly.detect`, D:921~999 | `ack_reask` 1회만(§2-3), `repeat_any` 의 사건 자카드 비교는 `episodes[].slots.quote` 기준으로 |
| 8-i 누설·상태 보고문 가드 | D:2137~2384, `leak_lexicon`, `output_guard.strip_state_leak`, 8-y D:3046 | 위반 항목을 `praise·revisit·state_leak·leak·sub_names·no_question·same_question·bare_pronoun` 으로 줄인다(`off_target`·`transition` 삭제). 교정 순서는 그대로. 질문 없음의 폴백은 "앵커" 가 아니라 **재생성 2회 → 그래도면 사례 카드의 1순위 미충족 슬롯 고정 질문**(§7 슬롯 행 문장 재사용) |
| 8-n 입버릇 | D:2762~2832, `output_guard.find_banned_tail` | 고정 문장 제외 목록에서 다리·사다리 항목 제거, 슬롯·앵커만 남김 |
| 느낌표 | 8-h D:2939~2987, `style_tracker` | 없음 |
| 페르소나 어미 | `persona_voice.voice_question`, `_voiced_q` D:915 | **고정 문장에만**: 여는 앵커·SWEEP 앵커·슬롯 질문·정의 질문. LLM 문장은 변환하지 않는다. `_vv_total` 세션 누적 변주는 유지 |
| 슬롯(페르소나 고정 질문) | D:2556~2595, `PERSONA_LINES.slot_q/slot_q2/slot_lead`, 8-x2 복원 D:3032 | 조건을 **사례당 1회·되받기 뒤**로: 사례 리더 턴 3(없으면 4·5 재시도)에서 [LLM 되받기] + `slot_q`(Jessica·Lucas·Olivia 는 LLM 질문 대체, Daniel·Michael 은 기존 조립). 8-w 뒤에서 조립해 "되받기 뒤" 위치를 보장(지금은 8-w 앞). `episode_slot_used` |
| 시간 인사 | `time_greeting`, 라포 1턴 D:1477 | 없음 |
| 일시정지 | `should_suggest_pause` E:152, D:1619~1630·2989~3011, `pause_suggestion_text` | 없음. 제안 턴의 `pending_instruction` 은 새 instruction 이름으로 |
| 참여 이탈·3-Strike·주입 감지 | I:457~509, D:822~882 | 없음 |
| 앵커 사전 52문·회전 | `competencies.SUBCOMPETENCY_ANCHOR_QUESTIONS`, `anchor_render.dict_anchor`, `anchor_variant` | 없음(여는 질문·SWEEP 에서 재활용). `SUBCOMPETENCY_MUST_ASK` 는 매핑 프롬프트 재료로 유지 |
| 되받기 검사 | `receive_check.check_receive`·`splice_receive` | 재생성 사유로만(폴백 없음) |
| 한 턴 한 질문 | 8-o D:2834 | **열린 결정 ①**: 재생성 사유로 바꾸고 2회 뒤엔 `keep_last_question` 로 자르는 것을 제안(현행 유지) |

---

## 8. 프롬프트 구조

### 8-1. system (매 턴)

```
[Layer1-light]  역할·제4의 벽·사람처럼·대화 규칙 9개 (L1:12~46, 유지)
[BEI 절 재작성] "탐침 종류 6개" 절(L1:48~69) → 아래 6슬롯 설명 + "한 사례를 끝까지" 규칙으로 교체
[페르소나]      COACHES_PERSONA.system_prompt + tone_note (유지)
[챕터 정의]     L2 축약: 역량 정의 1문장 + 하위역량 이름·설명(내부용, 노출 금지). 목표·특수 지시·시작 스크립트·Backup 삭제
[사례 카드]     ─ 아래 8-2
[턴 형식]       되받기 1~3문장(리더 직전 답의 말을 넣어 받는다) + 질문 1개. 되받기 없이 질문만 쓰지 않는다
[금지]          하위역량 이름·분류 설명("이건 변화관리에 해당") · 상태 보고("이제 결과를 여쭙겠습니다") · 칭찬 · 질문 2개 · 회사명
```

### 8-2. 사례 카드 (백엔드가 매 턴 생성, 300토큰 이내)

```
# 지금 듣고 있는 사례 (n번째 / 리더 턴 k/8)
여는 질문: "<앵커 원문>"
채워진 것: 상황·시점 — "지난 3월 교육 개편 때 선임 둘이 …"(리더 말) / 리더 행동 — "제가 먼저 …"
아직 없는 것(이 순서로 하나씩): 상대 반응 → 결과 → 판단 기준
이번 턴: '상대 반응' 하나를 묻는다. 리더가 다른 데로 가면 한 번은 따라가되 질문은 이 사례로 돌아온다.
신호: 직전 답 2문장·구체적 / (짧음·회피면) "더 작은 단위(그날 그 자리에서 처음 한 말)로 묻는다"
```

- `[Turn State]` JSON·Global Memory·문체 블록·강제 블록(L3:65~255)은 삭제하고 사례 카드가 대신한다. `build_style_tail`(꼬리 블록)은 유지.
- 신규 instruction: `EPISODE_OPEN`(사례 2·3 여는 턴), `EPISODE_PROBE`(일반 턴), `EPISODE_RETRY`(no_case 재질문), `SWEEP_ANCHOR`, `SWEEP_FOLLOWUP`. 되받기 필수 집합(`RECEIVE_REQUIRED_INSTRUCTIONS`)은 이 5종.

### 8-3. user

`[Conversation History]` = 현 챕터, 종료된 사례는 Event 요약 1줄(compressor 유지), 최근 5턴 창(유지) + 꼬리 블록 + `[Latest User Message]`.

### 8-4. 턴 검사 순서 (새 후처리 단계표의 뼈대)

1. 마커·표식 제거 → 2. 8-i 감지(§7) → 3. 되받기 검사(`check_receive`)·질문 수(`count_questions`)·되받기 3문장 초과 → **재생성 최대 2회**(사유를 모아 한 번에 지시) → 4. 하드 교정(칭찬·누설·상태 보고문 삭제, 깨진 문장 처리 유지) → 5. 고정 문장 삽입(EPISODE_OPEN·SWEEP 앵커, 슬롯) → 6. 8-n 입버릇 → 7. 8-p Michael '좋습니다' → 8. 8-h 느낌표 → 9. 8-y 최종 누설 → 10. 8-z ALIGN 조립 → 11. 저장·원장.
   폴백 문장은 없다. 3 에서 2회 뒤에도 실패하면 guard_log 에 사유를 남기고 내보낸다(린트가 잡는다).

---

## 9. 사례 여는 질문

- **사례 1**: ALIGN 꼬리. 하위역량 = `order_by_priority(챕터 하위역량, ALIGN 키워드 우선)[0]`(정의 순서 첫 항목 고정, T:40). 앵커 = `dict_anchor(sub, anchor_variant)`, 페르소나 어미.
- **사례 2·3** (`EPISODE_OPEN`): 하위역량 = covered(strong)·no_case·이전 opener 를 뺀 우선순위 첫 항목. 코치 턴 = [LLM: 직전 사례를 닫는 되받기 1문장 + 잇는 다리 1문장] + [백엔드: 앵커]. LLM 의 자체 질문은 지운다. 다리에 금지: 상태 보고("다음 항목으로"), 하위역량 이름. 되받기·다리가 없으면 재생성(2회), 그래도면 앵커만 나간다(문장 폴백 없음).
- 사례 1 이 `no_case` 로 폐기된 경우의 다음 여는 턴도 `EPISODE_OPEN` 이다("그럼 다른 장면으로 여쭤볼게요" 류는 LLM 이 쓴다).

---

## 10. 시뮬 리더 도구 `tools/sim_leader.py`

- **모델** Haiku(`claude-haiku-5-5`), temperature 0, 시드로 단답 일정 고정(결정론: 같은 시드·같은 코치 출력이면 같은 답).
- **고정 설정** `tools/sim_profiles/edu_team_lead.json`:
  - 인물: 교육팀장(5년 차), 팀원 4명(이름·성향 1줄씩).
  - 사례 6개 사전 정의: 각 사례에 **6슬롯 사실**(상황·시점/행동/반응/결과/기준/배운 것)과 **정답 하위역량**(strong 1~2개, weak 0~1개). 조직관리 2·성과 1·사람 2·일 1 로 분포시켜 5챕터 완주 때 챕터별로 꺼낼 게 있게 한다. 사례가 없는 하위역량(예: 디지털 활용)은 "딱히 없었다" 로 답하게 해 no_case 경로를 밟는다.
  - 답변 규칙: 묻는 슬롯의 사실만 2~4문장으로 답한다. **묻지 않은 슬롯은 먼저 말하지 않는다**(코치가 끌어내야 6/6 이 된다 — 사례당 5~8턴 기준의 근거). 매 7번째 답(시드 가변)은 "네" 또는 "음… 그랬죠" 로 짧게. 정의 질문엔 1문장, ALIGN 앵커엔 사례 첫 문장만.
- **구동**: 재생 러너(`.fm_work/replay_full.py`)의 클라이언트 부분을 가져와 `/start` → 교대 → 전환 팝업·일시정지 자동 응답 → 5챕터 완주 또는 `--chapters 1`. 참가자 JWT 부착(11/02 P0 이후 필수).
- **출력**: `replay_result_*.json` 호환(기존 `transcript_lint.py` 그대로) + `ledger_*.json`(episodes·covered·unconfirmed) + `truth_*.json`(사례별 정답 라벨).
- **린트 추가 열**: 사례당 리더 턴 / 6슬롯 도달 턴 / 매핑 정확도(strong 라벨 ∩ 정답 ÷ 정답) / 커버리지 covered÷하위역량 / 되받기 없는 턴 / 고정 문장 연속 반복 / 챕터 리더 턴 / 사례 미확인·미탐색 수.
- **비용** 리더 턴당 ≈ 1.2k in + 0.1k out ≈ $0.0002. 2단계(2세션 × 1챕터 ≈ 40턴) ≈ $0.01, 3단계(6 × 5챕터 ≈ 600턴) ≈ $0.12. 코치 쪽이 대부분이다(아래).

---

## 11. 단계 계획·비용·통과 기준 (지시문 그대로, 비용만 보강)

| 단계 | 내용 | 비용(Haiku 0.10/0.50, Sonnet 2.00/10.0) | 통과 기준 |
|---|---|---|---|
| 1 | 구현 + `FM_LLM_STUB` 스모크(6코치 × 1챕터), pytest 전부, §6 삭제 | $0 | 스텁 완주, 테스트 passed/failed/error 보고 |
| 2 | 시뮬 2세션(Michael·Jessica, 조직관리 1챕터) → 전문 | 코치 본 호출 ≈ 20턴 × 6k in × 0.1 + 재생성 ≈ $0.02/세션, 슬롯·매핑 ≈ $0.005, 리더 ≈ $0.005 → **2세션 ≈ $0.06 (지시 ≈ $0.2 안)** | 사례당 리더 턴 5~8 · 되받기 없는 턴 0 · 고정 문장 반복 없음 · 챕터 리더 턴 ≤ 20 · 커버리지 ≥ 3/4 |
| 3 | 시뮬 6코치 5챕터 + 분석 1회 | 대화 6세션 ≈ $0.6~0.9(10/29 실측 $0.087/세션 기준, 사례 카드로 system 이 줄어 비슷하거나 낮음) · 분석 1세션 Sonnet **10/29 실측 ≈ $2.6**(지시 ≈ $1.5 보다 큼 — 심층 15 + 게이트 42 + 최종 4 호출) | measured ≥ 22/26 · 사례 미확인 ≤ 4 · 블라인드 6/6 · 누설 0 |

2·3단계 전에 비용 한 줄 보고 후 충전 대기. 단계 사이 push 없음.

---

## 12. 결정 사항 (2026-11-04 검토자 승인)

1. **8-o 한 질문**: 질문 2개 이상은 재생성 사유. 2회 뒤에도면 마지막 질문만 남긴다(`keep_last_question`).
2. **반례 탐침 폐지** 승인. Olivia 의 대조 질문은 페르소나 슬롯(`slot_q`)으로만 남는다.
3. **예산 B** 16/18/20/18/16 유지. 3번째 사례 조건의 SWEEP 예비 = **미커버 하위역량 수 × 1턴(앵커만)**. 후속은 예산이 남을 때만. 목표: `not_explored` 세션당 ≤ 1.
4. **SWEEP 후속 ≤1턴** 유지. 단 SWEEP 답이 슬롯 판정에서 행동+결과를 이미 채우면 후속 생략, 일반화(시점 없음)면 장면을 1회 묻는다.
5. **3단계 분석 비용** $2.6 기준으로 잡되 캐시 적용 후 실측은 $1.5 전후 예상. 실측 보고.
6. **ALIGN 안내 문구 교체**: 옛 "이 N 가지를 하나씩 여쭤볼 텐데, 항목마다 실제 있었던 일 하나씩" 은 새 구조와 모순 → "이 N 가지가 실제로 어떻게 나타나는지, 있었던 일 몇 가지를 깊게 들어보겠습니다. 먼저 하나를 깊게 들어볼게요."(페르소나 어미 6종).
7. **매핑 strong/weak**: `covered` 는 strong 만. weak 는 SWEEP 대상이되, SWEEP 앵커 앞 LLM 다리에 "아까 [사례 N]에서 살짝 나왔는데, 그쪽을 하나 더" 를 허용한다(사례 카드에 weak 출처를 준다).
8. **페르소나**: 문장 대부분이 LLM 작성이므로 어미 변환 계층은 고정 문장에만 건다. system 의 페르소나 블록이 어미·질문 성향·슬롯을 진다. 2단계 전문에서 Michael·Jessica 가 구분되는지 검토자가 본다. 안 되면 LLM 출력에도 어미 변환을 거는 것을 3단계 전에 정한다.
9. **미탐색(not_explored) 리포트 표시**: 라벨 "시간 내 다루지 못한 항목", 점수 공란. 세션당 2개 이상이면 분석 린트 경고.

진행: 1단계 → 2단계(Michael·Jessica 시뮬 1챕터)까지 돌리고 전문 보고. 3단계는 2단계 전문 검토 뒤.

## 13. 1단계 구현 메모 (2026-11-05)

- 코드 위치: 상태기계 `services/bei_engine.py`, 판정·매핑 `services/slot_judge.py`(+`llm_schemas.slot_judge_schema/episode_map_schema`), 사례 카드 `prompts/phase3a/episode_card.py`,
  라우트 `routes/diagnoses.py` BEI 단계(LLM 호출 전)·8-w 턴 형식 검사·8-s 슬롯·`_write_episode_event`, 리포트 `services/report_ledger.py`(세 갈래)·`routes/reports._build_store_meta`.
- 설계와 다른 점: ① 사례 전문은 "사례를 연 코치 턴부터"(`opened_at` = 열 때의 챕터 메시지 수) — 첫 사례는 ALIGN 메시지가 포함된다(판정 프롬프트가 코치 말은 근거가 아니라고 못 박는다).
  ② 여는 답(재질문 답 포함)이 '없다'면 그 턴의 슬롯 채움을 버린다(없는 사례에 인용이 붙지 않게). ③ 같은 사례에서 2회째 단답·반복(ack/repeat_prev/repeat_any)은 입력 이상 고정 응답 대신 BEI 단계로 넘겨 재질문 1회 → 폐기.
  ④ 페르소나 슬롯은 8-w 뒤(8-s)에서 조립해 '되받기 뒤'를 보장하고, 사례당 1회는 `episodes[].slot_used` 로 센다. ⑤ `probe_type_used` 는 INCIDENT/SPECIFICATION/META 세 값만.
  ⑥ CHAPTER_READY_TO_END 메시지는 종전대로 다음 챕터(START_CHAPTER)로 태깅된다 — 린트·테스트는 챕터 필터 없이 마지막 코치 턴을 본다.
- 스텁(FM_LLM_STUB=1): 슬롯 판정은 실질 답 1개당 슬롯 1개가 순서대로 차고(없다는 답·단답은 비움), 매핑은 여는 하위역량 strong. 6코치 × 조직관리 완주: 사례 2개(각 6턴, 6/6), SWEEP 2건 없음→미확인, 챕터 리더 턴 16, covered 2/4(`tests/test_bei_stub_smoke.py`).
- 시뮬: `tools/sim_leader.py TAG --coaches 5,2 --chapters 1 [--stub]`, 설정 `tools/sim_profiles/edu_team_lead.json`(사례 6개, 조직관리 2·성과 1·사람 2·일 1, no_case 3). 전문 `--dump`, 린트 `tools/transcript_lint.py sim_result_*.json`.


## §14. 2단계 판정(2026-11-05) 반영 메모
- 2단계 s2d 통과. 추가 3건: ① 매핑 정밀도 — `map_episode` 프롬프트에 하위역량 정의 + Lv.2 행동 예 1줄, 하위역량마다 strong/weak/none + confidence(0~1), strong 은 confidence ≥ 0.8 이고 인용이 리더 원문에 있을 때만(느슨 검증 `quote_matches_loosely`). 고정 사례 8개 실 LLM 테스트 `tests/test_bei_map_precision_live.py`(FM_LIVE_MAP_TEST=1) — 2026-11-05 실측 정밀도 0.94(17/18)·재현율 1.00(15/15). 과다 매핑이 SWEEP 을 생략시켜 분석 gate_dropped 로 가는 것을 막는 항목.
  ② ANCHOR_REASK 는 형식 검사를 통과한 마지막 질문 문장만 되묻는다. 아니면 BEI 단계에서 새 질문(`bei_anomaly_reask`).
  ③ 유도형 이지선다·가정형 질문 금지 — EPISODE_PROBE 가이드·턴 형식 규칙 + 8-w `leading_choice` 재생성.
  ④ 종료 턴 인용 기반 2문장(6f7f2ca) 확정.
- 시뮬 프로필(`tools/sim_profiles/edu_team_lead.json`) 5챕터: 사례 13개(E1~E13), 정답 하위역량 24/26, no_case 2(디지털 활용 능력·공감). 정답 보정: E3 에 KPI(분기별 지연 표 점검), E6 에 자원 및 시간관리(운영 일부를 강사에게) 추가.
- 3단계 실행: `python3 tools/sim_leader.py s3 --coaches 1,2,3,4,5,6 --chapters 5 --provider claude` → 린트 → `tools/blind_transcript.py` 6벌 → `--analyze sim_result_s3_5.json`(Sonnet 1회) → `analysis_lint`.

## §15. P4 — 운영 Michael 완주 세션(2026-11-05) 검토 반영

검토자 판정: 대화 구조 OK, **반복·평가 말투·흉터 문장**이 남음. 반영 내용(코드 위치는 docs/postprocess_pipeline.md):

| # | 항목 | 반영 |
|---|---|---|
| P4-1 | 반복 상한 — 전부 세션 단위 | 페르소나 슬롯 챕터당 1회·세션 5회·문구 5종 순환(Michael 응원 5종은 검토자 문안 그대로) / Michael 실행 의지 질문 세션 3회·3종 / 정의 질문 5종 순환 + 앞에 LLM 의 '이 영역에서 무엇을 볼지' 1문장(5챕터 전부, 폴백 `CHAPTER_SCOPE_LINES`) / ALIGN 안내·다리 3종 순환 / 린트 "같은 고정 문장 세션 ≥3회 = 실패" |
| P4-2 | 평가 말투 금지 | '좋습니다/좋은 방향/좋은 흐름/잘하셨/인상적/훌륭' 류 리드·평서문은 상한이 아니라 전면 제거 — `praise` 를 재생성 키로, 문두 리드 정규식, Michael '좋습니다' 리드·꼬리·고정 문장 삭제. 응원은 P4-1 슬롯으로만 |
| P4-3 | 흉터 문장 | 가드 제거 뒤 (a) 서술어 없음 (b) 호칭만 (c) 조사 끝 → 그 문장 삭제(교체 아님, 8-v). 되받기 0 → 8-w 재생성. 테스트에 '…게 인데요'·'리더님.' 꼴 고정 |
| P4-4 | 사례 여는 질문 | [왜 묻는지 1문장] + [있었는지 질문] — LLM 이 하위역량 정의를 리더 말로 풀어 씀(`render_opener`), 전제형('~받으셨을 때 어떻게') 금지, 불합격은 사전 앵커 폴백 |
| P4-5 | SWEEP | 챕터당 3개 상한(나머지 not_explored, 세션 ≤2 는 린트), 앵커 앞 LLM 다리 1문장, 연속 2개째부터 다리 필수(없으면 재생성 1회) |
| P4-6 | 챕터 종료 | 인용은 재료 — LLM 이 사례 전부(2~3개)를 한 문장씩 + 고정 전환. 인용 나열 템플릿 삭제, 인용 시작 접속사 제거 |
| P4-7 | 확신도 | 점수에서 제거(최종 = 행동지표 + STAR), 표시만("AI 판정 확신도 ★★★"). 저장된 리포트는 읽을 때 재계산(`rescore_without_confidence`) — 운영 세션 전후: 조직 2.9→2.9 · 성과 2.5→2.3 · 사람 2.9→2.7 · 일 3.1→2.9 · 자기 2.7→2.6 · 종합 2.8→2.7 |
| P4-8 | Lv.3 판정 | "기준·틀·지표를 제안해 팀이 채택" = Lv.3(설계) — 루브릭 주입문(`LV3_DESIGN_RULE`, 성과관리 목표설정·KPI 예시)과 게이트 규칙 6에 명시, 프롬프트 버전 올려 캐시 무효화. 운영 세션 재분석은 push 뒤 [재분석]으로(≈ $1.5) |
| P4-9 | 자기-대화 차이 | ±0.5 이상 '다소 차이', ±1.0 이상 '차이 큼'(이전엔 +0.5 가 '일치') |

검증: 시뮬 Michael·Jessica 1챕터(Haiku ≈ $0.1) → 린트(슬롯 ≤1/챕터·평가 말투 0·흉터 0·고정문장 ≥3회 0) + 전문 → 검토자 읽기 → push.
프론트: `score_breakdown.confidence_stars/confidence_label` 을 '확신도 +0.2' 막대 대신 표시해야 한다(리포트 프론트 작업, 별도).

## §16. P5 — '고객 화면 보기' 열람 토큰 (2026-11-06)

배경: 관리자 도메인(fm-hr·fm-ops)에서 상대 경로 /report 가 콘솔 홈으로 튕기던 버그를 고치며 관리자 쿠키를 Domain=.connectn.co.kr 로 넓혔다가,
형제 앱(recruit 등) XSS 로 마스터 토큰이 샐 수 있어 같은 날 되돌렸다. 대신 쿠키 없이 여는 방식:
1. `POST /api/v1/admin/sessions/{sid}/view-token` (관리자 인증; 마스터 전부·대리 중이면 그 고객사, HR 은 자사 참여자만 — 타사 403) → 1회용 서명 토큰(typ=report_view, 60초, sid·pid 한정, jti)
2. 프론트가 `https://fm.connectn.co.kr/report?session_id=…#vt=<토큰>` 새 탭 — URL 조각은 서버·로그·리퍼러로 가지 않는다. fm 은 조각을 읽자마자 주소창에서 지운다.
3. `POST /api/v1/reports/{sid}/view-session` (Authorization: Bearer vt) → 세션 전용 열람 토큰(typ=report_viewer, 30분, sessionStorage). jti 는 소진(두 번째 401), 다른 세션은 403.
4. 열람 토큰은 그 세션의 GET 만(리포트·진행 상태·예상 시간). POST(재분석·대화)는 403. 만료되면 리포트 페이지가 첫 화면으로 튕기지 않고 "다시 [고객 화면 보기]" 안내.
코드: `services/report_view_token.py`, `participant_auth.get_caller`(Caller.view_*), `routes/admin.py`·`routes/reports.py`; 프론트 `lib/api.ts`(열람 토큰 인터셉터·교환), `lib/adminApi.issueReportViewToken`, `app/admin/reports/[id]`, `app/report`.
테스트: `tests/test_report_view_token.py`(마스터/HR/대리, 1회성, 만료, 세션 한정, POST 금지). 토큰 값은 서버 로그에 남기지 않는다(발급·교환 로그는 세션 id 만).

## §17. P6 — 사례 단위 게이트·근거 선택 우선순위·반복 인용 표시 (2026-11-06 착수)

원인(운영 Michael 재분석 11/6): 게이트가 칸별 인용 조각만 보고 판정 → 같은 사례가 문제해결·실행력·갈등관리 세 칸을 Lv.3 으로, KPI 는 채택 문장이
목표설정 칸에 가 있어 Lv.3 결락, 회차마다 조각이 달라 2↔3 교차.
1. **게이트 입력 = 선택 인용 + 그 인용이 속한 사례 전체**(`services/episode_context`): Event 1건 = 사례 1건, 그 구간의 리더 발화(ChatMessage.event_id 태깅,
   없으면 S/A/R 슬롯 인용 폴백, 상한 1,800자). 인용 → 사례는 느슨 비교(공백·따옴표 제거 앞 40자, 자기 챕터 우선). 배치 앞에 "[사례 A] … 리더 발화 전체"
   블록을 **한 번씩만**(별도 프롬프트 캐시 블록 — 같은 챕터의 투표·outer run 이 공유), 칸마다 "[사례 참조] 사례 A 의 일부 — 레벨은 사례 전체의 행동으로".
   GATE_SYSTEM 규칙 7, 캐시 키에 사례 해시, `GATE_PROMPT_VERSION=2026-11-06.v3-episode`. 사례 색인이 없는 옛 세션은 인용만으로(이전 동작).
2. **근거 선택 우선순위**: 자기 챕터 인용이 있으면 교차 챕터 인용 제외(`prioritize_own_chapter`, 출처 불명은 유지) + 심층 프롬프트 규칙 3-B(자기 챕터 먼저,
   한 문장이 두 칸 근거 가능 — 특히 지표·측정 방식 채택 문장은 KPI 칸에도). `_DEEP_PROMPT_VERSION_CLAUDE=2026-11-06.v5-evidence-priority`.
   한 사례가 Lv.3 이상으로 올린 칸 수 `coverage.episode_lift`·`episode_lift_warnings`(≥3칸), sub_ledger 행 `episode` 라벨, analysis_lint 경고.
3. **표시**: 같은 인용이 여러 칸(하위역량 근거·S/A/R)에 반복되면 두 번째부터 "(위 사례와 동일) 앞 18자…" — `evidence_display`/`quotes_display`(원본 보존), 프론트는 표시 필드 우선.
검증: Michael s3b 세션 분석 2회(캐시 디렉터리 분리, ≈ $3) — 갈등관리·동기부여·KPI·실행력의 레벨·안정성·근거 사례를 이전 분석과 대조. 투표 3→2 축소는 안정성이
좋아지면 그때 결정(게이트 비용 상쇄).
검토자 결정(2026-11-06 승인): (가) 사례 묶기는 같은 챕터 사례끼리만 — 교차 챕터 사례는 단독 근거 1건으로만, 다른 사례와 합쳐 요건 충족 금지(`episodes_for_cell`, 규칙 8).
(나) 투표 3 유지. 추가: **Lv.4 범위 조건** — 행동의 범위가 팀 밖(타 부서·다른 팀·전사·조직 단위·외부 기관)일 때만 Lv.4, 팀 안 장치는 Lv.3 상한(규칙 9 + 결정론 `scope_fix`:
사유에 팀 밖 표지가 없으면 4→3, p6b 팀워크 사유 2건 테스트 고정). `GATE_PROMPT_VERSION=2026-11-06.v4-scope`.
검증 결과(Michael s3b, 분석 2회 $2.54): 게이트 강등 표 27/54 → 9/55·5/50, Lv.3 9 → 17·15, P6 두 회차 불일치 4/26(팀워크·동기부여·자원시간·회복탄력성), 갈등관리 3 stable 로 고정,
KPI 2(이 세션엔 지표 채택 문장이 없음 — 운영 재분석에서 확인). 다음: 운영 Michael 세션 재분석 1회로 KPI 양쪽 근거·갈등관리 자기 챕터 판정 확인.

## §18. P7 — 사례 없는 리더 대응 + 전수 탐색 보장 (2026-11-06)

원인(11/6 Ella 운영 세션, 미탐색 14/26): 사례가 없는 리더에게도 사례를 열고 8턴까지 파고들어 예산이 소진돼 뒤 하위역량을 묻지 못했다.
- **P7-1** 사례 유무 판정을 사례 열기 전에: 슬롯 판정 호출에 `incident`(시점·인물·구체 행동 중 하나라도 있는가) 추가(콜 증가 없음). 여는 답이 incident=false 면
  `NO_CASE_REFRAME` 1턴(더 작게·다른 각도, 추궁 금지) → 그래도 없으면 no_case 기록·다음 하위역량(사례를 열지 않음, 하위역량당 최대 2턴). 사례 중 2턴 연속 슬롯 진전 0 → `stalled` 조기 종료(들은 슬롯만 매핑). EPISODE_RETRY 는 NO_CASE_REFRAME 으로 이름·의미를 바꿨다.
- **P7-2** 리포트에 '미탐색' 없음: 묻지 못한 칸도 1.0 '사례 미확인'(같은 라벨·점수, `unconfirmed_kind=not_explored` 로 관리자·린트만 구분). 레이더·대역량 평균·종합에 1.0 포함, '탐색 N/26' 표기 삭제(측정 26/26). 미확인 1.0 칸은 교육 추천 재료에서 제외. 전수 탐색 바닥(SWEEP 예비 턴)은 그대로.
- **P7-3** 그만하겠다는 요청(자발적): 바로 멈추지 않고 [수용 1문장] + "남은 항목은 이어서 하시면 채워지고, 지금 마치면 최저 수준으로 기록됩니다. 이어서 할까요, 마칠까요?" + 선택(이어서 하기 → 직전 질문 재발화 / 지금 마치기 → `POST /diagnoses/{sid}/finish` → completed → analyze). 쉬어가기 제안 뒤 '다음에 하기'는 종전대로 paused.
- **P7-4** 정의 질문 5틀 교체(뭐라고 생각 / 무엇이라고 보세요 / 리더님 말로 풀면 / 라고 하면 뭐가 먼저 / 한 문장으로), 범위 1문장 폴백 재검토.
- **P7-5** 밀어붙이는 되받기 금지: '진짜/정말 기억이', '솔직히 말씀하신', '마음에 걸려요', '다시 한 번 잘 생각' 류를 상태 보고문 사전에 — 문장 삭제. 가이드에도 "없다고 하면 받아들이고 전환".
검증: 시뮬 프로필 `tools/sim_profiles/no_case_team_lead.json`(답변 2문장, 사례 5개/5챕터, 모호 답 50%) → Ella·Michael 5챕터. 통과: asked 26/26, not_explored 0, no_case 집계, 챕터 리더 턴 ≤ 예산.


**검증 결과(p7b, Ella 코치1·Michael 코치5, 5챕터, $0.127+$0.138; 1차 p7a $0.318 포함 누계 $0.58)**: asked 26/26 양쪽, 미탐색 0, no_case Ella 22(+SWEEP 없음 2)·Michael 16(+7), 사례 성립 2/3,
챕터 리더 턴 Ella 8/14/18/10/12·Michael 13/17/20/10/6(예산 16/18/20/18/16 이내), INPUT_DUPLICATE 0/1, 턴 p50 5.6~6.1s·p95 9.7~9.8s. 1차(p7a) 교정 3건: SWEEP 상한이 '없음' 1턴을 세어 탐색 4/5 →
`sweep_count` no_case 제외 / '없어요' 반복이 INPUT_DUPLICATE 7~10턴 → input_anomaly 에서 no-case 류 제외 / 사례 없는 답에 인용 요구 재생성 40턴 → 8-w `_quote_required` 면제(린트도 같은 기준).
2차 교정(재시뮬 없이 커밋, 다음 시뮬에서 확인): 여는 문장 덧붙임 예시 '작은 일이어도요' 가 그대로 복사돼 18~24회 반복 → 예시 삭제·같은 덧붙임 반복 금지 / NO_CASE_REFRAME 이
"방금 말씀하신 '피드백'과도 닿아 있는데요" 처럼 하위역량 이름을 리더 말로 돌림(Ella 7회) → 8-x2 `strip_false_attribution`(리더 발화에 없는 인용 귀속 절 삭제, 결정론).
남은 관찰: 종료 요약이 사례 0 챕터에서 bridge_only / SWEEP 사전 앵커에 전제형("~했을 때 어떻게 하셨어요?") 존재(P4-4 규칙과 충돌) / 장시간 휴식 제안이 사례 1턴 직후 끼어듦(Ella 사람관리).
**승인 조건 반영(2026-11-06, p7c Ella 조직관리+성과관리 $0.061)**: (1) '작은 일이어도요' 0회(교정 전 18~24회), 허위 귀속 0회 — 통과. (2) 사례 0 챕터 종료 = 고정 1문장(페르소나별 `close_no_case`) + 다리.
판정 기준은 종료 재료(`bei_close_episodes`: status done/turns/budget 사례)가 비었을 때 — stalled·SWEEP 만 있는 챕터도 포함된다('많지 않으셨네요'). (3) SWEEP 사전 앵커 전제형 10문장 → '~하신 적 있으셨어요?'.
p7c 에서 추가 교정 2건: '말씀이 마음에 걸리는 건' 어간을 추궁 사전에 / 모호 답('글쎄요, 그건 잘 모르겠어요')의 같은 문장 반복은 중복 입력('같은 사례로 보여요')이 아님.

## §19. P8 후보 (2026-11-10 검토자 지정, 미착수)

p7c 관찰 3건을 P8 로 묶는다. 지시가 오기 전에는 구현하지 않는다.
- **휴식 제안 시점**: 사례 진행 중(EPISODE 턴 1~4)에는 미루고, 사례 종료 턴 뒤에만 낸다(p7b·p7c 에서 사례 1턴 직후 끼어듦).
- **내용 없는 답에 감사 되받기 금지**: "네" 단답 뒤 "떠올려 주셔서 고마워요" — ANCHOR_REASK 경로로 보낸다.
- **사례 없는 리더 예산(견적만)**: 재질문을 하위역량당 1턴으로 줄이는 대신 챕터 끝에 "아까 못 들은 것 중 하나라도" 통합 재질문 1턴. 턴 절약안 견적만 낸다(p7c 성과관리 리더 턴 18 = 예산 18).

## §20. P9 — 운영 Jessica 완주 세션(11/10) 검토 반영 (2026-11-10)

- **P9-1 전수 질문 보장**: SWEEP 챕터당 3개 상한 삭제(`SWEEP_MAX_PER_CHAPTER=None`). 종료 조건은 "모든 하위역량 asked"(`bei_engine.unasked` 가 빈 목록) 하나 —
  미질문이 남아 있으면 예산이 0 이어도 SWEEP 앵커 1턴은 낸다. 예약: 사례를 열 때·사례 도중 모두 `남은 턴 > 미질문 수`를 지킨다. 침범하면 6슬롯 전이라도
  사례를 닫는다(`episode_done_reason → 'reserve'`). 사람관리 예산 20 → 24, 사례 2개까지(`CHAPTER_EPISODE_MAX`). SWEEP 대상은 미질문 먼저, 그 다음 물었지만
  strong 근거가 없는 항목(예산이 남았을 때만). `coverage_summary.not_explored` 는 '한 번도 묻지 않은 것'만. 테스트: 5챕터 × 200회 무작위 흐름에서 unasked 0·예산 초과 0.
- **P9-2 스몰톡 시간대**: 가이드에 지금 시간대(`time_greeting.current_daypart`)와 아직 오지 않은 시간대 금지를 준다. 가드: 되물음·받는 문장이 미래 시간대
  낱말(오전의 '점심·오후·저녁')을 말하거나 되물음이 물음표로 끝나지 않으면 그 문장을 지우고 고정 스몰톡 질문을 붙인다. 업무 질문 사전에 '목표·성과' 추가.
- **P9-3 내부 문구**: '도입 질문', '이번 역량·영역에서는 사례', '사례를 N가지 듣겠다', '이번 교육에서는' 을 상태 보고문 사전에. 출처 지시문에서 '영역 도입 —',
  '도입 + 범위 1문장', '사례 2~3개를 깊게 듣는다' 를 뺐다. 범위 문장 예시는 다른 영역 문장(베껴서 성과관리에 일관리 문장이 나감) 대신 진단과 무관한 분야의 문장.
- **P9-4 사례 닫는 턴**: 여는 턴(EPISODE_OPEN·SWEEP_ANCHOR)의 LLM 본문 = 받기 1문장(연속 SWEEP 은 다리 1문장 더). 질문·'여쭙고 싶습니다'·'궁금'·조언·가정·
  평서형 요청('…짚어 주시면 됩니다')은 지운다(`clean_close_side`, 조립 때와 8-w 재생성 뒤 두 번). 남는 받기가 없으면 페르소나 마무리 어구 1문장.
- **P9-5 대상 없는 질문**: 질문 하나만 남긴 턴(앞 질문 삭제) 또는 받는 문장이 없는 턴에서, 질문에 구체 명사가 없으면(`question_lacks_referent`) 재생성 1회 →
  그래도 없으면 리더 답의 핵심 명사구를 붙인다(`attach_referent`: ''분담표'와 관련해 달라진 부분이 …').
- **P9-6 페르소나 말투**: `services/persona_register.py` — Jessica·Daniel 합쇼체(Daniel 은 '~지요·~군요' 허용), Ella·Olivia·Michael 은 질문을 '~습니까'로 끝내지 않음,
  Lucas 는 설계상 혼용이라 검사 제외. 해라체 평서('…다르다.')·전언 꼴('…더랍니다')은 누구에게나 섞임. 어미표·받침 규칙으로 교정(재생성 없음), 표에 없는 꼴은
  guard_log `register_left`. 적용: 여는 문장(교정 뒤에도 섞이면 사전 앵커), 범위 문장(폴백 포함), 최종 단계에서 모든 코치 문장, 첫 인사. 원인이던 페르소나
  말투 프로필도 고쳤다 — 6명 공통 문구가 '~하셨습니까/어땠어요'를 함께 지시했고 Jessica 프로필은 종결 '~입니다/~죠'·예시 '속도였군요'였다.
- **P9-7 입버릇**: `services/phrase_caps.py` — '살펴보려고 (합니다/해요)' 세션 2회, '말씀해 주시겠습니까' 챕터 2회, 넘으면 대체 표현(순번 회전). 여는 문장 틀 3종
  (듣고 싶습니다 / 이번에는 ~ 쪽 이야기입니다 / ~은 팀마다 다릅니다)을 세션의 사례 순번으로 돌리고 '살펴보려고'는 지시문에서 금지.
- **P9-8 휴식 제안**: 시간 기준만 — 한 자리(세션 시작 또는 재개: 30분 공백·'다음에 하기' 뒤) 40분 이후 첫 제안, 이후 30분 간격, 사례가 끝난 턴(다음 사례를 여는 턴)에서만.
  턴 수 기준·횟수 상한 폐지. 14분째 제안의 원인: 옛 조건이 '45분 **또는 한 자리 코치 턴 30**'이라 답이 빠르면 시간과 무관하게 발동했다(코드상 14분에 제안이 나갈
  경로는 이것뿐 — 운영 로그로는 미확인). 제안 턴이 삼킨 사례 단계 지시는 재개 때 EPISODE_PROBE 로 정규화해 같은 답을 재판정한다.
- **P9-9 종료**: 세션 마지막 답은 받기 1문장(`close_render.render_last_receive`, 실패 시 마무리 어구) 뒤 종료 문구. 챕터 요약 재료 = 사례(조기 종료 포함) + 보완 답,
  합쳐 2~3문장(재료 중 2개 이상 되짚으면 통과). 토큰 상한에서 잘린 꼬리 문장은 버린다(`drop_unfinished_tail`).

검증(시뮬 Jessica 조직·성과·사람관리, edu_team_lead 프로필): p9a $0.108 → 결함 수정 → p9b $0.110. p9b 린트: 미탐색 0 · 말투 섞임 0/0 · 닫는 턴 질문 0 · 주어 없는 질문 0,
챕터 리더 턴 14/11/17(예산 16/18/24), 사람관리 9개 전부 asked(사례 2 + 보완 4). p9b 뒤 결정론 수정(해라체·전언 꼴, 잘린 요약 꼬리, 영역 첫 턴 허위 귀속, 스몰톡 목표 질문)은
재시뮬 없이 p9b 문장 재적용과 단위 테스트로 확인(새 규칙 기준 말투 위반 4 → 0).
남은 관찰: ALIGN 받기 인용이 어색한 낱말을 집음(''가게'를 중심에 두고 계십니다', p9a) · SWEEP 다리 누락 3~5(상한 삭제로 연속 SWEEP 이 길어짐) · 탐침 턴 예고 문장('먼저 여쭙겠습니다').

**P9 조건부 승인 반영(2026-11-10)**: (1) 말투 교정 범위 축소 — 어미 강제는 질문 문장과 고정 문장(여는 문장·범위 문장·첫 인사·안내 본문)에만. 받는 문장은 Jessica·Daniel 도
'~군요/~네요/~셨군요' 그대로(`apply_register(scope="questions")`, `_RECV_OK_RE`). p9b 에서 교정된 48문장 가운데 원시 응답과 대조된 34문장 중 30문장이 받는 문장이었다(군요 22·네요 5).
(2) 점검표 문장('아직 여쭙지 않은 부분은 …')을 상태 보고문 사전에, 사례 카드 미충족 슬롯 안내에 "리더에게 말하지 않는다" 명시(금지 예문은 쓰지 않음).
(3) 누구의 반응·태도·표정·변화인지 없는 질문은 길이와 무관하게 대상 없음 — 직전 답의 인물(`key_person`: '두 분', '박선임 님')을 붙인다.
(4) ALIGN 받기 폴백은 리더 정의의 구절을 그대로 받아 "'…'라고 보시는군요."(`definition_quote`) — 동의만 온 답('네')은 생략.
확인 시뮬 p9c(Jessica 3챕터 $0.115): 미탐색 0·말투 0/0·닫는 턴 질문 0·주어 없는 질문 0, 챕터 리더 턴 13/10/22. p9c 에서 본 것과 수정: 종료 요약이 지시문을 되읊음
("3번째 재료는 … 보완 답의 중복 문장이라") → 재료 꼬리표 삭제·중복 재료 제거·`drop_summary_noise`(되읊기·해석 문장 삭제)·한 문장짜리 요약은 재작성 /
여는 턴·영역 첫 턴의 "방금 말씀하신 '기준'과 이어서 여쭙니다" → 허위 귀속 삭제 확장 / '오늘 늦은 시간 시간은' 인사 낱말 중복. 1챕터 확인 p9d($0.032)에서 종료 요약 정상.

## §21. P10 — 대화 소수정 + 관리자 상세 확신도 가점 제거 (2026-11-10~11)

- **폐기 — 과거 세션 읽기 시 보정**: '한 번도 묻지 않은 하위역량의 1.0 을 평균에서 빼는' 읽기 보정(838a68b, 로컬 전용)은 검토자 결정(2026-11-11)으로 테스트까지 전부 버렸다.
  정책은 하나로 유지한다 — 리포트에 미탐색 없음, 26칸 전부 점수. 묻지 않은 칸 문제는 대화 쪽 전수 질문 보장(P9-1)으로만 막는다.
- **관리자 리포트 상세 = 고객 화면과 같은 값**: 관리자 상세 GET 도 저장 리포트를 확신도 가점 없이 다시 계산해 보여 준다(`report_ledger.confidence_free_view`,
  P4-7 의 `rescore_without_confidence` 재사용). 표시 전용 — DB·목록·조직 집계는 저장값 그대로, 관리자 교정본은 건드리지 않는다.
- **상태 보고문 변형**: '충분히 짚어봤습니다', '말씀을 짚어봤습니다' 를 사전에.
- **사례 번호 금지**: 코치 발화의 '사례 1에서'·'두 번째 사례에서는' 을 그 사례에서 리더가 쓴 낱말로 바꾼다(`rewrite_case_numbers` — '아까 말씀하신 개편 건에서', 낱말이 없으면
  '앞서 말씀하신 이야기에서'). 출처였던 SWEEP 다리 힌트('아까 N번째 사례에서 …')는 리더 인용으로 바꿨고, 시스템 프롬프트에 번호 대신 리더 말로 지칭하라고 명시.
- **요청형 받는 문장**: '…조금 더 듣고 싶습니다.' 처럼 받는 자리에서 묻는 문장은 뒤에 질문(슬롯 질문 포함)이 있으면 지운다(`drop_request_statements`, 슬롯 조립의 받는 문장 필터 포함).
  질문이 없는 턴에서는 그 요청이 질문이므로 그대로 둔다.

## §22. P10 — 운영 Olivia 완주(2026-11-11) 검토 반영

지시 7항목 + 확인 시뮬 p10a(Olivia 조직·성과관리, Haiku, $0.065)에서 본 것까지. 고정 문장을 줄이고(슬롯·받기), 남는 고정 문장은 코치 어미로 맞춘다.

- **P10-1 스몰톡 지연**: 원인은 재생성이 아니라 **누설 사전의 첫 적재**였다 — 사전은 프로세스당 한 번 소스에서 뽑는데(로컬 1.9초, 동기 코드라 이벤트 루프를 막는다)
  기동 뒤 첫 LLM 턴이 그 값을 치렀고, 세션의 첫 LLM 턴이 스몰톡 되물음이다. 시뮬 6벌 전부 스몰톡 턴만 후처리 1.3~2.0초(재생성 0), 스텁(LLM 0콜)에서도 1.9초.
  → 기동 때 별도 스레드에서 예열(`main.on_startup`). 운영 guard_log 는 접근 불가라 미확인(배포 직후 첫 세션이었는지로 대조 가능).
  대책(지시대로): 스몰톡 되물음은 LLM 1회만(`_tm["no_regen"]` — 재생성 래퍼가 건너뛴다), 검사 탈락은 재생성 없이 예비 되물음(`SMALLTALK_RESERVE` 코치별 3종 × 아침·낮·저녁),
  답이 10자 이하·내용 없음이면 LLM 없이 고정 받기 + 예비 되물음(`is_contentless_smalltalk`).
- **P10-2 질문 길이**: 정의 질문 5종을 완결 문장으로(`DEFINITION_VARIANTS`). 페르소나 슬롯은 고정 문장을 전부 지우고 `slot_render` 가 사례 내용을 넣어 쓴다(§ 후처리 8-s).
  탐침 질문 최소 길이: 대상·장면 없이 15자 이하면 직전 답의 사람·명사구를 붙인다(`is_short_bare_question`·`attach_referent`).
  Olivia 탐침 선호의 '대조 탐침' 지시는 삭제 — 본 호출이 쓰면 '반대로 했다면?' 꼴이 나오고 턴 형식 검사(가정형)와 부딪혔다.
- **P10-3 입버릇**: `phrase_caps` 에 '궁금' 챕터 1회·'이번에는 ~쪽 이야기' 세션 2회·채움 문장 금지. 여는 문장 틀에서 채움 문장 틀을 빼고 '주제 절 + 질문' 한 문장 틀을 넣었다.
  틀 순번 `opener_frame_for`(이번에는 틀은 세션 2회). 틀 설명·예시는 어미를 싣지 않고 진단과 무관한 분야(장보기)로.
- **P10-4 말투**: `persona_register` 에 scope="strict" — 여는 문장·범위 문장·다리는 코치 어미 강제(해요체 코치의 '~습니다/~ㅂ니다' 평서문 포함, 합쇼체 코치는 '~군요' 면제 없음).
  합쇼체 → 해요체 평서문 변환(`_polite_stmt`: 표 → 불규칙 예외 → 규칙). **확인 결과: p9 에서 범위를 줄일 때 여는 문장은 빠지지 않았다**(scope="all" 로 계속 검사).
  빠져 있던 것은 '해요체 코치의 평서문 어미 검사'였고(처음부터 없었다), 여는 문장 틀을 합쇼체로 써 둔 것이 Olivia 의 '~입니다/~다릅니다' 를 냈다.
  Olivia 사전 앵커의 '~을지요?' 변형도 폐기.
- **P10-5 받기**: 코치별 고정 받기 문구(`PERSONA_TAILS` 30문장)와 프롬프트의 "되받기 마무리 어구는 이 중에서 고른다" 지시를 삭제 — '흥미로운 지점이에요' 는 이 지시가 낸 것이었다.
  폴백은 리더가 한 말의 마지막 절 인용(`quote_receive`), 받을 낱말이 없으면 받기 없이. 세션 마지막 답 받기는 LLM 1문장·인용 필수(`last_receive_ok`).
- **P10-6 닫는 턴 누수**: '조금 더 듣고 싶어요' 가 남은 원인 둘 — 요청형 삭제(8-y)가 탐침 턴에만 걸려 있었고(SWEEP 여는 턴은 대상 밖), 닫는 쪽 금지 꼴에 '듣고 싶' 이 없었다.
  의문사 나열("언제, 누구와 …, 무엇이")·간접 질문 절 두 개는 질문 수로 센다(`wh_clause_count`). 평서문에 물음표만 붙인 꼴('궁금해요?')은 요청형으로 본다.
- **P10-7 첫 영역 진입 다리**: `first_chapter_bridge`(코치별 고정) — 종전에는 LLM 이 쓰는 문장이라 빠질 수 있었다.
- **p10a 뒤 결정론 수정**(재시뮬 없음, 단위 테스트): 세션 첫 사례의 틀 순번(이번 것 제외) / 받을 낱말 없는 답 뒤의 받는 문장 삭제("그럼 이 사례를 조금 더 펼쳐 볼게요.") /
  종료 요약 총평 문장("…점에서, 저희는 리더가 …힘을 봐요") / 평서문 꼴 질문("짚고 싶은 건 …는지예요.") / 전환 영역 진입 문장 중복 / 정의 턴 평가 리드는 재생성 없이 뗌 /
  한 문장 틀에는 리더 직전 말을 주지 않음.
- **지연 단축 a·b·단계 표시(11/6 보고분)**: 미착수. p10a 실측 — 턴 p50 5.2초·p95 10.1초, 재생성 걸린 턴 19/32(두 질문 미해결 5턴은 2회 돌고도 마지막 질문만 남김).
- **린트 P10 열**: 입버릇 초과(궁금/쪽 이야기/채움) · 질문 2개+ 턴 · 고정 받기(반복/미인용/내용 없음) · 슬롯 일반문 · 짧은 질문 · 요약 총평.

## §23. 지연 단축 b — 두 질문 0회 재생성 (2026-11-11)

- **b**: 질문을 LLM 이 쓰는 턴에서 질문이 둘이면 재생성하지 않고 바로 자른다(8-w `_trim_two`: 질문 뒤 도움말 문장 제거 → 복합 질문은 뒤 절 → 마지막 질문).
  남긴 질문에 대상이 없으면 8-w3(P9-5)이 그대로 보정한다. 다른 사유로 재생성한 본문이 두 질문이어도 다시 돌리지 않는다.
- **시뮬 lb1**(Olivia 조직관리 1챕터, $0.035): 두 질문 재생성 호출 16~17회(2챕터 기준 p10a·p10b) → 0회. 그러나 턴 소요는 p50 4.5초·p95 10.9초로 목표(4·8) 밖 —
  되받기 사유 재생성이 7회로 늘었다. 원인 둘: (1) 받는 문장이 질문 꼴("…뜻이었을까요?")이면 자르면서 받기가 사라진다 (2) 인용 판정이 명사만 봐서
  따옴표로 옮긴 구절("떠날 수 있다")이 든 받기도 미인용으로 떨어졌다.
- **lb1 뒤 수정(재시뮬 없음)**: 도움말 문장("예를 들어 … 떠올려 주시면 돼요")이 '마지막 질문'으로 남고 진짜 질문이 지워지던 것(`keep_main_question`) /
  인용 판정 완화(따옴표 구절·리더 어절 2개 이상, `check_receive`) / 범위 문장 자리의 예고 문장("먼저 여쭤볼게요.")은 영역별 범위 문장으로.
- 받기 폴백은 문장 전체 인용 대신 핵심 구절(`key_clause` — 안은 내용 절 또는 마지막 절을 평서 꼴로): "'지시로 시작하면 반대부터 나온다'는 말씀이셨군요."
- 남은 것: 단계 표시 → a(슬롯 판정 합치기, 사례 턴마다 1.8초). 턴이 긴 곳은 사례 종료 턴(매핑 + 여는 문장 렌더, 10.9초)과 챕터 종료 턴(요약 재생성, 11.1초).

## §24. 재생성 예산·호출 순서·단계 표시 (2026-11-11)

b 단독으로는 목표(p50 ≤ 4초·p95 ≤ 8초)에 못 미쳐 아래를 묶어 측정했다.

- **재생성 예산**: 한 턴에서 모든 검사를 합쳐 재생성은 최대 1회(`_timed_regen` 이 `_tm["budget_used"]` 를 본다). 집중 호출(여는 문장·슬롯·종료 요약·마지막 받기)의
  다시 쓰기도 같은 예산(`rounds=1|2`). 예산을 쓴 뒤의 위반은 결정론 수선만 — 두 질문 자르기, 긴 받기 3문장으로, 질문 없으면 `followup_from_user`,
  받기 없음·미인용은 구절 인용 받기(`quote_receive`), 대상 없는 질문은 대상 붙이기. 수선하지 못한 사유는 guard_log `format_miss` 로 남기고 그대로 내보낸다.
- **질문 꼴 받기 살리기**: "…조건부였다는 뜻이었을까요? 그때 …?" 처럼 받는 말이 질문 꼴이면 자르지 않고 평서 꼴("…뜻이었군요.")로 바꾼다
  (`question_to_statement`·`revive_question_receive` — 첫 문장이 리더 어절 2개 이상을 담았을 때만).
- **호출 순서**
  - 사례를 닫고 새로 여는 턴: 종전 `슬롯 판정 → 매핑 → 여는 문장 렌더(불합격 시 1회 더) → 코치 본 호출 → 재생성 0~2`.
    지금 `슬롯 판정 → 매핑 → [여는 문장 렌더 ∥ 코치 본 호출] → 재생성 ≤1`. 본 호출은 닫는 쪽 받기 1문장만 쓰므로 카드에는 사전 앵커(같은 하위역량)를 준다. ALIGN 턴도 같다.
  - 챕터 종료 턴: 종전 `슬롯 판정 → 매핑 → 코치 본 호출 → 요약 재생성 2회 → 요약 집중 호출`. 본 호출 출력은 쓰이지 않았다(시뮬 전부 집중 호출로 끝남).
    지금 `슬롯 판정 → 매핑 → 요약 집중 호출(재료를 다 못 짚으면 1회 더)`.
  - 순차로 남은 것: 판정 → 매핑(판정이 사례 종료라고 해야 돈다) → 다음 하위역량 선택(매핑 결과가 필요).
- **단계 표시**: `services/turn_progress.py`(세션별 in-memory) + `GET /diagnoses/{sid}/turn_stage`. reading(답변을 읽고 있어요) → thinking(질문을 고르고 있어요) →
  polishing(문장을 다듬고 있어요). 프론트는 답을 보낸 뒤 1.2초가 지나도 응답이 없으면 0.9초마다 읽어 점 세 개 아래 한 줄로 보여 준다(`lib/turnStage.ts`).
  11/6 에는 SSE 로 적었지만 분석 진행 표시와 같은 폴링 방식으로 했다 — 턴 핸들러(3,400줄)를 스트림으로 바꾸지 않아도 되고 실패해도 점만 보인다.
- **측정 lc1**(Olivia 조직·성과관리, Haiku, $0.041, LLM 턴 31개):

  | | p10a | p10b | lb1(b 만, 1챕터) | lc1 |
  |---|---|---|---|---|
  | p50 / p95 / 최대 | 5.15 / 10.1 / 10.9 | 4.75 / 9.0 / 10.7 | 4.45 / 10.9 / 11.1 | **3.7 / 6.5 / 8.8** |
  | 재생성 걸린 턴(2회 이상) | 19(11) / 32 | 18(9) / 30 | 10(3) / 20 | 6(0) / 31 |
  | LLM 호출 수(세션) | — | 92 | — | 71 |
  | 여는 턴 / 종료 턴 중앙값 | 9.8 / 9.9 | 8.3 / 10.1 | 10.9 / 11.1 | 6.4 / 6.0 |

  린트: 질문 지워짐 0 · 평가 말투 0 · 받기 없는 턴 1("네, 맞아요" 뒤 — 받을 내용이 없다) · 재생성 2회 이상 0. '궁금' 챕터 2회째 1건("…궁금해요, …검토하셨을까요?" —
  쉼표로 이은 두 질문) → 시뮬 뒤 판정 추가(`_COMPOUND_Q_RE`).
- **통계 주의**: 종전 시뮬 결과 파일의 행·guard 짝짓기가 챕터 종료 턴에서 어긋나 있었다(메시지가 다음 챕터로 태깅, t 가 챕터마다 겹침) — `sim_leader` 가 순서대로 잇도록 고쳤고,
  위 표는 전부 DB 의 guard_log 에서 직접 뽑았다(`.fm_work/p10/turn_stats.py`).


## §25. P11 — 11/12 운영 Daniel 세션(반말·초단답 리더) 검토 반영 (2026-11-12)

원인을 코드에서 먼저 확인하고 고쳤다. 추정과 달랐던 것은 A1·A5·G·E 넷이다.

| 항목 | 원인(코드) | 처리 | 위치 |
|---|---|---|---|
| A1 스몰톡 '밥' | 고정 받기는 라포 1턴에만 있었다. 예비 되물음의 답은 라포 2턴(담당 업무 질문 턴)에 오고 거기는 LLM 받기였다 | 라포 2턴도 10자 이하·내용 없는 답이면 LLM 없이 고정 받기 + 역할 질문. 받는 문장 금지 꼴(리더가 질문한 것처럼·말투 언급·해석형) 검사 | `routes/diagnoses.py`(7단계·8-0·8-w00), `services/turn_checks.receive_ban_reason` |
| A2 동의·거절 | 동의 판정식이 5곳에 따로 있었고 자모·반말을 몰랐다. 'ㅇㅋ'는 의미 없는 입력으로도 읽혔다 | 사전 한 곳(`services/short_input`)을 5곳이 함께 읽는다. 안내 뒤 거절은 재촉 없는 고정 문장(`confirm_decline`) | `input_anomaly`·`instruction_decider`·`layer3_state`·`avoidance_detector`·`bei_engine` |
| A3 되묻기 | '뭔소리야'는 답으로 읽혀 슬롯 판정으로 갔다 | 이상 종류 `clarify` — 사례 턴은 원장 그대로(리더 턴·슬롯 판정 없음) 코치가 질문만 다시 쓰고 고정 사과 한 마디를 붙인다. 사례 밖은 사과 + 같은 질문 | `input_anomaly.detect`, `diagnoses.py`(입력 이상·사례 단계 `bei_reask_only`·8-w0) |
| A4 반말 | — | 프롬프트 규칙(말씨 유지·언급 금지) + 받는 문장 금지 꼴. 반말 답도 구절 인용 받기가 되게 어미 처리 | `prompts/phase3a/episode_card.TURN_FORMAT_RULES`, `receive_check._PLAIN_END` |
| A5 고정 문장 말투 | 말투 교정(8-zz)은 있었으나 시스템 고정 턴에서 `split_sentences` 지역 import 때문에 UnboundLocalError 로 조용히 건너뛰었다 | import 를 모듈 수준으로 올리고, 안내 본문·시스템 문장을 말투별 두 벌로 따로 쓴다 | `diagnoses.py` 머리, `intro_messages._INTRO_BODY`, `services/system_lines.py` |
| B 슬롯 문장 | 관찰 예시 하나('…자리, 가볍지 않으셨겠습니다')의 꼴을 그대로 베꼈다 | 예시 5종 순환, 쓴 문장을 프롬프트에 넘김, 같은 끝맺음·문형 불합격, 1인칭 옮김은 수선 없이 버림(6명 공통) | `services/slot_render` |
| C 질문 완결성 | 두 질문을 자를 때 뒤 질문의 끝 절만 남았다 | 수선(머리말 떼기·열린 질문 남기기) → 재생성 1회(예산) → 슬롯 기본 질문 | `turn_checks.question_issues`·`prefer_open_question`, `diagnoses.py` 8-w·8-w4 |
| D 예고·귀속·감사 | 허위 귀속 정규식에 합쇼체 꼴('이어지는 부분입니다만')이 없었다 | 예고 문장 삭제(유일한 질문이면 묻는 꼴로), 인용·'말씀하신 ○○'은 세션 리더 발화와 문자열 대조, 감사는 닫는 턴만 | `turn_checks`, `diagnoses.py` 8-y |
| F 여는 문장 | 틀 3종 + 순번표가 한 문장 틀을 세 번에 한 번 골랐다 | 틀 5종, 원장 `opener_frames` 로 직전 틀 제외·세션 2회 상한 | `anchor_render.pick_opener_frame` |
| H 받는 문장 | — | 탐침 턴 받기 1문장(결정론 자르기), 내용 없는 답 뒤는 받기 없이 좁혀 묻기, 해석·짐작형 금지. 겹침 비율은 기록만(`recv_overlap`) | `diagnoses.py` 8-w, `turn_checks.receive_overlap` |
| I 같은 답 | 문구 1종 | 1회째 안내 + 같은 질문, 2회째부터 다른 장면을 청하는 3종 순환 | `intro_messages.duplicate_answer_line` |

보고만(수정 없음): E 사례 2턴 종료 — 최소 4턴 규칙은 사례(kind=episode)의 6슬롯 종료에만 걸린다. 보완 질문(kind=sweep)은 설계상 앵커 1턴 + 후속 1턴이고,
`reserve`·`stalled`·`no_case` 종료도 4턴 전에 닫는다. G 휴식 제안 — 제안은 이미 사례가 닫힌 턴에서만 나가고 직전 답은 보관·재판정된다(P9-8). 재개 지시문만 '그 답을 한 문장으로 받는다'로 고쳤다.

검증 시뮬 p11a(Daniel × `tools/sim_profiles/banmal_short_lead.json`, 2챕터, $0.0445): p50 4.0s · p95 6.6s · 재생성 턴 11/31(2회 이상 0).
전문에서 읽어 찾은 후속 7건(어미 변환 '시나요→시습니까', 주어 없는 질문 조각, 예고 꼴 질문, 다시 묻기의 딴 질문, 짐작·감상 받기, 반말 답 인용 실패, 기본 질문 머리)은
결정론으로 고치고 단위 테스트만 했다(재시뮬 없음).

## §26. P11b — 시뮬 p11a 검토 반영과 재시뮬 p11b (2026-11-12)

재시뮬 1회(Daniel × 반말·초단답, 2챕터, $0.0597, 44턴). 전문 `.fm_work/transcript_p11b_daniel.md`, 린트 `.fm_work/lint_p11b.md`.

**원인이 추정과 달랐던 것**
- '교육팀을 이끄고 계시는군요' 는 어미 변환이 아니라 LLM 출력이었다 — 라포 프롬프트 예시 두 개('이끄시는군요'·'맡고 계시는군요')를 섞었다. 예시를 바꾸고 긴 ㄹ 어간은 표로 수선한다(`conjugation.repair_l_stem`).
- 안내 중복은 LLM 문장과 고정 문장이 아니라 고정 문장 둘(기대 답이 없을 때의 코치별 다리 + 안내 본문 첫 문장)이었다.
- '방금 말씀하신 ○○과도 이어지는 부분입니다만' 은 문체 제약 프롬프트(style_tracker '연결 한 절', 2026-09-17)의 예시가 그대로 나온 것이다. 규칙과 예시를 지웠다.

**넣은 것**(위치는 docs/postprocess_pipeline.md 'P11b 추가 단계')
1. 어미 변환 — `services/conjugation.py`: 불규칙 용언 표(ㄹ 탈락·르·ㅂ·ㅡ·하다), 해요체↔합쇼체 변환, 결과 검사(`bad_form`), 틀린 꼴이면 원문 유지(`safe`). `tests/test_p11b.py` 가 용언 17개 × 어미 전부를 표로 시험한다.
2. 안내 예고 한 번. 3. 연결 문구 틀·여는 턴 진행 해설 삭제, 여는 문형 틀 3 은 질문만. 4. 관찰·응원 슬롯 턴 = 슬롯 + 질문.
5. '리더님께서' 받기 세션 2회·주어 어긋나면 뗌, 되풀이 받기 상한(60% + 10어절) → 구절 인용. 6. 한 문장 두 질문 → 슬롯 질문 하나, 꼬리·다시 묻기 검사, 기대는 머리.
7. 보완 사례 승격(`bei_engine.sweep_promote_decision`·`promoted_done_reason`). 8. 휴식 제안은 자연스러운 닫힘에서만(`is_natural_close`). 영역 경계는 영역 종료 턴의 '다음 챕터로 이동' 대기 화면이 맡는다.

**재시뮬 수치** LLM 턴 40 · p50 4.75s · p95 8.3s · 최대 12.8s · 재생성 걸린 턴 17(사유: 받기 없음 7, 질문 완결성 5, ALIGN 2, 대상 없는 질문 1, 두 질문 1, 미인용 1). p11a(4.0·6.6·7.7, 11/31)보다 나쁘다.
받기 없음 7회 가운데 4회는 받는 문장 금지 꼴(p11a 뒤 넓힌 짐작·감상 꼴)을 지운 뒤에 났고, 질문 완결성 5회는 사례 앞 답의 낱말을 가리킨 질문을 위반으로 본 탓이다.

**재시뮬 전문에서 찾아 고친 것(재시뮬 없음, 단위 시험만)**
여는 질문 유실(한 문장 틀의 여는 질문을 8-w 가 자르고 8-w2 가 지움) · 다시 묻기 턴에 8-w3 재생성이 끼어듦 · '…상황을 받겠습니다'(새 지시문의 낱말) ·
사례 없음 재질문이 기본 질문으로 바뀜 · 입버릇 대체 '짚어 주십시오' 가 질문으로 읽히지 않아 그 뒤 '네, 맞아요' 가 다시 묻기로 못 감(+ 같은 대체 표현 7회) ·
'전면 도입을…' 의 '전면' 을 조건절로 읽어 두 질문이 남음 · 한 문장 두 질문의 다른 꼴 둘 · 관찰 문장 '…그 무게를 알아주셨습니다' · 짐작 받기 '…때문이겠지요' ·
인용 구절 속 '내가' · 범위 문장이 '그 과정에서' 로 시작 · 금지 꼴 삭제 뒤 재생성 → 구절 인용으로 · 가리키는 말의 대상을 사례 전체에서 찾음.

**남긴 것** 슬롯이 하나도 안 찬 사례가 8턴까지 간다(무진전 종료는 찬 슬롯이 있을 때만) — 상태기계 규칙이라 고치지 않고 보고.

## §27. P11e 판정(2026-11-12)과 다음 묶음 후보 (미착수)

**P11e(ea36411, 11/12 배포)** 재질문 뒤의 거절은 즉시 사례 없음으로 닫는다 · 같은 답은 종류를 합쳐 세고 두 번째에 사례를 닫는다 ·
여는 답이 이번 영역에서 이미 닫힌 사례와 같은 사건이면 새 사례·보완 사례로 올리지 않는다(`repeat_of`) · 요약의 주어는 리더님만 ·
받는 문장 12어절 초과·리더 1인칭 삭제. 시뮬 p11e(Daniel × 사례 없는 팀장 1챕터): $0.0141 · 16턴 · p50 3.0s · p95 4.4s · 재생성 걸린 턴 2 · 형식미해결 0.

**판정** 닫힌 사례를 다시 말한 답에서 나온 새 사실은 원래 사례의 `addenda`(칸·인용·출처 턴)로 **기록만** 한다. 대화 중 매핑은 다시 돌리지 않는다(현행 그대로).
같은 사건을 다시 말해 칸 점수가 오르는 길을 열지 않기 위해서다.

**다음 묶음 후보** 검토자 지정(2026-11-12). 지시가 오기 전에는 구현하지 않는다.
- **물음표 없이 '…여쭙겠습니다'로 끝나는 질문**: p11e 3턴(사례 1 첫 탐침·넷째 탐침, 재질문 1).
- **한 문장에 질문 둘 이상**: p11e 2턴, 많게는 셋(누구의 표정·말인지 / 실제로 한 행동).
- **예고 문장**: 재질문 턴의 '…조금 더 가까운 일로 돌려 보겠습니다'가 남는다.
- **'다시 한다면'을 묻지 않고 닫힌 사례**: 5칸이 찬 사례가 남은 한 칸(배운 점)을 묻지 않은 채 2턴 진전 없음으로 닫혔다(마지막 두 질문이 이미 들은 쪽을 다시 물음).
- **재질문 문장이 사전 질문으로 바뀐 원인**: p11e 재질문 2에서 LLM 이 쓴 작은 장면 질문이 사전 질문으로 나갔다. 그 문장은 꼴 검사를 통과하고 닫힌 사례도 끌어오지 않는다 —
  8-q 가 본 마지막 질문 문장과 바꾼 사유를 남기는 기록 키가 필요하다.
- **1인칭 검사의 범위**: 질문 앞 첫 평서문만 본다(둘째 평서문은 놓친다). **관찰 문장**에는 길이 기준이 없다(p11e 16어절).
- **시뮬 프로필 '사례 없는 팀장'**: 사례 1에서 두 칸이 strong 이 되고 두 칸이 사례 없음으로 닫히면 리더 턴 9개에서 영역이 끝나, 네 번째 여는 질문 주입(닫힌 사례 다시 말하기)과
  탐침 6~8번째 주입이 실행되지 않는다. 주입 위치를 앞당겨 그 경로가 시뮬에서 실행되게 한다(지금은 단위 시험·스텁 강제 점검·p11dn 답 오프라인 대조로만 확인).

**P12e 판정(2026-11-14)** a6131d2 배포. Olivia '그 사람 자리' 슬롯과 Michael 실행 의지 질문은 그대로 둔다. 요약의 표지 없는 수치 결과 절은 그대로 둔다.
요약 절 삭제에서 지시 밖이던 두 가지(지운 절에 이어지는 절도 삭제, 표지 '그 이후'·'그 후')는 인정.

**다음 묶음 후보 — 추가(2026-11-14 검토자 지정)** 지시가 오기 전에는 구현하지 않는다. 위 목록 가운데 시뮬 프로필 주입 위치는 P12e 에서 끝났다.
- **재질문 앞 고정 받기**: 사례 없음 재질문과 '그 일 말고' 질문 앞에 코치별 짧은 고정 받기 1문장 — 따뜻한 말투의 코치에서 질문만 나가면 차갑게 들린다.
- **주어 없는 답 받기**: 리더 답에 주어가 없으면 '-시-' 없이 평서 인용꼴로 받는다('놓치지 않았다는 거죠'). 행위자 오독이 네 번 나왔다(p12c·p12d·p12e).
- **'같은 장면' 판정의 예비 거름**: 낱말 겹침 30% → 20%(새 사실이 많이 섞인 다시 말한 답이 판정까지 가게).
- **사례 없음 답 뒤 여는 턴**: 받는 문장 재생성 대상에서 뺀다(받을 내용이 없다 — p12e 에서 다시 쓰기 1회, 4.9초).
- **한 문장 두 질문** / **4턴에 진전 없음으로 닫혀 '다시 한다면'을 묻지 못하는 사례**.
- **코드 정리**: 쓰이지 않게 된 수선 함수 3개(`attach_referent`·`question_lacks_referent`·`is_short_bare_question`)와 여는 문장 렌더 코드(`render_opener`·틀 4종).

**다음 묶음 후보 — 추가(2026-11-15 P13c 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **'그 일 말고' 뒤 같은 일을 말을 바꿔 답한 것**: 같은 장면 판정이 놓쳐 새 사례로 받아들였다(시뮬 p13b Daniel 조직관리 훑는 질문).
- **시뮬 도구**: 시뮬 리더가 코치의 높임말을 따라 쓴다("제안을 하실 때 … 말씀드렸습니다"). 두 영역만 돌린 시뮬의 종료 문구가 "다섯 영역"이다.

**다음 묶음 후보 — 추가(2026-11-15 P13d 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **조건절로 시작하는 질문**: "그 결과를 보고 다시 해보셨다면, …"(시뮬 p13c Daniel).
- **리더 답을 잘못 옮긴 질문**: "교육을 받은 팀원들의 반응이나 …" — 팀원이 교육을 받은 일이 아니었다.
- **팀원의 표정·말투를 캐묻는 질문**.
- **시뮬 도구**: 시뮬 리더가 "코치님 질문은 …인데, 제가 아는 내용은 …"이라고 답한 턴.

**다음 묶음 후보 — 추가(2026-11-15 P13g 판정, P13 묶음을 닫으며 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **첫 꼬리 질문에서 리더 높임 누락**: "본인이 … 건넸는지", "리더가 … 취한 조치는"(시뮬 p13g Ella·Daniel).
- **청하는 꼴이 아닌 어색한 끝**: "…말씀해 주시나요?"(p13g Ella).
- **받는 말의 판단 섞인 낱말**: "…하는 데 그치셨군요"처럼 평가가 든 문장이 허용 끝맺음('…셨군요')을 통과한다.
- **'같은 장면' 경계선**: 같은 결정에 "보완해 나갔다"만 새로 붙은 답 — 같은 장면으로 판정돼 혁신적 사고 칸이 꼬리 질문 없이 닫혔다(p13e Olivia·p13g Daniel).
- **한 사례에서 다른 사람의 반응 2회**, **한 문장 안에 물음이 둘**, **받는 말 끝맺음 쏠림**('…셨군요'), **끝맺음 반복**(Ella "들려주시겠어요" 한 영역 5회).
- **점검표 도구**: `llm_retry` 집계, '직접 한 말·조치' 집계 누락.

**다음 묶음 후보 — 추가(2026-11-17 P14c 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **구체화 질문이 리더 낱말을 따옴표로 따서 묻는 꼴**: "'갖추게'가 어떤 모습인지"(회귀 점검 p14b Lucas).
- **첫 꼬리 질문의 두 물음**: 전용 호출 쪽에는 다시 쓰기가 없다(p14b Ella 7번).
- **구체화 질문 횟수**: 구체 표지 '없음' 턴은 많은데(11~14턴) 구체화 질문은 사례당 1회뿐 — 횟수를 늘릴지는 실세션 뒤 판단.

**다음 묶음 후보 — 추가(2026-11-18 P14e 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **구체화 질문이 리더 낱말을 따옴표로 따서 묻거나 두 가지를 청함**(회귀 p14d Jessica 3건).
- **첫 꼬리 확인의 행동 표지 누락**: "끌어내셨" 등.
- **라포 짧은 답의 받는 말**이 낱말 확인에서 떨어져 고정 받기로 나감.

**다음 묶음 후보 — 추가(2026-11-18 P14f 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **받는 말이 지난 일을 현재형으로 옮김**: "…사례 선별은 리더님이 직접 하신다는 거네요."(회귀 p14e Lucas).
- **본 호출 질문의 '여쭤봐도 될까요?' 끝맺음**, **한 턴 두 물음(전용 호출 쪽)**: "…어떤 점을 가장 먼저 보셨는지, 그리고 … 배운 점이 있는지 들려주실 수 있을까요?"(p14e Lucas).
- **영역 정의 받기의 '핵심' 낱말 탈락**(리더가 쓰지 않은 평가 낱말) — 지금 동작이 맞다. 기록만.

**다음 묶음 후보 — 추가(2026-11-18 P14f 판정, 검토자 지정)** P14 묶음은 여기서 닫는다. 지시가 오기 전에는 구현하지 않는다(회귀 p14f 6코치에서 본 것).
- **남이 한 말·의견을 리더가 한 것으로 옮긴 받는 말**(Olivia "처음엔 역할을 나누는 게 번거로울 수 있다고 보셨다는 말씀이네요", Lucas "팀원이 현장 적용이 어렵다고 하셨군요"),
  **주어 없이 팀원 행동을 높여 리더 일처럼 읽히는 받는 말**(Jessica·Daniel "처음엔 충분히 검토했다고 여겨 아쉬워하셨다가 …") — 낱말 검사가 아닌 방법이 필요하다.
- **받는 말 끝맺음 '셨군요' 쏠림**(Ella 50%·Jessica 47.4%·Michael 41.7%).
- **리더의 1인칭('제가')을 받는 말에 그대로 옮김**(Olivia), **비문 받는 말**("반영하셨을 걸이라는 말씀이네요", Jessica — 깨진 문장 검사에 안 잡힘).
- **숫자를 모른다는 답을 되받는 받는 말**(전환 턴 밖 — Ella "…늘었다는 것만 기억하고 계셨군요").
- **한 턴 두 물음**(6코치), **'여쭤봐도 되겠습니까?' 끝맺음**(Daniel 본 호출, Lucas 첫 꼬리 — 첫 꼬리 확인은 '될까요'만 잡는다).
- **구체화 질문의 따옴표 인용·두세 가지 청함**(Ella·Daniel·Michael·Lucas).
- **전용 호출의 혼잣말** — 끝맺음 회피 지시가 원인("아니, 끝맺음은 피해야 하므로:", "— 이건 기존 끝맺음과 겹치니 바꿉니다"). 지시문에서 '이미 쓴 끝맺음'을 넘기는 방식을 바꿀지.
- **낱말 겹침 함수**: '팀원'을 불용어로 빼는 것, '따로'·'만나'가 조사 떼기에서 사라지는 것, 앞 절 인식 범위('…고 나서,') — (A) 값이 과대하고 멀쩡한 받는 말이 겹침으로 떨어진다.
- **받는 말 1차 길이 탈락이 많음**(6코치 83건, 다시 쓰기로 77건 구제) — 지연·비용 관점에서 지시문 개선.

**다음 묶음 후보 — 추가(2026-11-18 P15 검토자 지정)** 지시가 오기 전에는 구현하지 않는다(11/18 운영 Lucas 사람관리 세션에서 본 것).
- **꼬리 질문이 칸 이름(기준·결과·다시 한다면)을 차례로 훑음** — 답의 세부를 파고드는 질문으로.
- **시간을 거슬러 묻는 질문**("이야기 나누시기 전에 자리를 어떻게 만드셨는지").
- **한 턴 두 물음**("…있었습니까, 아니면 …있으신가요?").
- **구체화 질문의 따옴표 인용**.

**다음 묶음 후보 — 추가(2026-11-18 P15b 판정, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **슬롯 판정 뒤 순차 호출 구조로 p50 4초대 중반** — 본론 턴마다 슬롯 판정 2.2~2.5초가 먼저 깔리고 본 호출(1.8초)·전용 호출(1.3~1.5초)이 그 뒤에 붙는다. 이번 묶음은 p50 상한 4.6초로 둔다.
- **첫 꼬리 질문이 리더가 하지 않은 말을 전제로 삼음**(회귀 p15b Lucas 조직 t8 — "교육생들이 실습 중심 교육을 어려워했을 때, …").
- **직접 묻는 꼴로 바꾼 문장이 두 물음·예아니오 꼴이 됨**("…어떤 말이 오갔는지, 팀원이 먼저 꺼낸 이야기가 있었나요?").
- **슬롯 턴에 되짚는 평서문이 남음**(슬롯 턴은 본 호출 평서문을 지우지 않는다), **다시 쓴 뒤 한계를 다시 보지 않음**.

**다음 묶음 후보 — 추가(2026-11-18 P15c 판정, 검토자 지정)** P15 묶음은 여기서 닫는다. 지시가 오기 전에는 구현하지 않는다(회귀 p15c 6코치에서 본 것).
- **(다음 묶음 첫 작업) 점검 도구의 사례 끊기 오류** — `tools/regression_check.py::echo_stats` 가 영역이 바뀔 때 사례를 끊지 않아, 앞 영역 마지막 사례와 다음 영역 첫 사례의
  청하는 꼴 수를 합쳐 센다(p15c Olivia c) 1 은 이 오류 — 영역에서 끊으면 0). 같은 까닭으로 영역 첫 사례의 리더 낱말 판정에 앞 영역 답이 섞인다.
- **깨진 문장 검사를 통과한 꼴**: 평서문 끝 물음표("…알고 싶습니다?", Lucas), 낱말이 깨진 질문("가장 던 한마디", Olivia).
- **대체 문장 문구가 어색함**("거기서 그 일을 두고", "말이 아니라 행동으로") — 합쇼체에서 8어절 하한 때문에 후보가 많이 떨어지는 것(Daniel 탈락 후보 8개 중 5개)과 함께 검토.
- **후보가 예·아니오 꼴로 몰리는 코치**(Jessica — 탈락 후보 6개가 모두 그 꼴).
- **기억 없다는 답 뒤에 추측으로 다시 캐묻는 질문**(Lucas "시범 결과를 어디서든 한 번쯤 짚어 보셨을 텐데, …").
- **본 호출 질문의 '여쭤봐도 될까요?'**(Ella), **다시 써서 통과한 첫 꼬리의 두 물음**(Daniel "…제안하셨습니까, 그 뒤에는 …").
- **칸 판정 기준 재검토** — 여는 답·첫 답이 '…하기로 했다' 요약이면 행동 칸이 '반쯤'으로만 잡혀 사례가 1~3턴 만에 stalled/no_case 로 닫힌다(Lucas·Ella·Daniel 다수).

**다음 묶음 후보 — 추가(2026-11-23 P16-0, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **자기인식 Lv.4 서술과 Lv.4 범위 규칙이 어긋남** — 서술은 개인의 행동('지속적인 자기 성찰을 통해 성장 전략을 수립함', `data/competencies.py`)인데
  판정 규칙 9(`services/level_gate.py`)는 Lv.4 를 팀 밖 범위일 때만 준다.

**다음 묶음 후보 — 추가(2026-11-23 P16-1, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- **영역 예산에서 뒤 사례가 얕게 닫히는 문제** — 일관리 18턴·자기관리 16턴에서 사례 수와 깊이를 어떻게 나눌지.
- **분석이 묻지 않은 것을 '추론'으로 채우는 문장**이 리포트에 영역마다 나온다.

**다음 묶음 후보 — 추가(2026-11-24 P16-1d, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 세션 끝 고정 종료 문구의 말투 어긋남 — 합쇼체 코치 Jessica 의 종료 문구가 '…에서 확인하세요.'로 끝난다(6코치 회귀 p16v2d 에서 말투 검사 1건). 운영 경로에도 있는 문구다(p15c Jessica).

**다음 묶음 후보 — 추가(2026-11-25 P16-1e 판정, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 린트 패턴 '남은 (것|질문)'이 보통 표현을 잡는다(p16v2f Ella: '…가장 무겁게 남은 것은 무엇이었나요?' — 오탐으로 판정).
- 사례 중간 턴의 한 문장 두 물음이 한 번 다시 쓴 뒤에도 남는다(코치당 4~6턴).
- 마무리 확인 질문의 따지는 꼴('…말씀해 주시지 않았습니까?')·이끄는 꼴('…계신 거죠?').
- 이미 들은 팀 밖 답을 이어서 더 묻는 마무리 질문('…다른 팀에 어떻게 전달하셨나요?').
- 팀 밖 질문 세기가 낱말 기준이라 '다른 교육팀' 같은 말을 놓친다(`coach_v2._BEYOND_RE`).
- 성과관리 영역은 새 방식 시뮬을 돌리지 않았다(일관리·자기관리, 조직관리·사람관리만).
- 새 방식이 켜졌는지 밖에서 확인할 방법이 없다 — 루트 응답에 표시할지 검토.

**다음 묶음 후보 — 추가(2026-11-25 P16-4 판정, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 코치 말의 '우리 팀'(p16_4 시뮬: '우리 팀 밖으로', '우리 팀 과정에') — 지금은 '저희'만 잡는다.
- 마무리 턴의 꼴이 흔들린다 — 이해 확인이 '…이해가 맞습니다' · 확인 질문이 '…확인해도 될까요?' · 고정 알림 뒤에 알림을 한 번 더 넣음.
- 끝맺음 '주시겠어요' 쏠림(p16_4 시뮬 16/31)과 Lucas 의 다른 턴('-습니까')과의 말투 섞임.
- 옮긴 앞 절 여섯 어절 초과 다시 쓰기가 지연의 주원인이다(다시 쓴 중간 턴 6.3초, 안 쓴 턴 2.8초) — 기준 완화 검토.
- 사례 중간 턴의 반응 문장이 0이다 — 실세션 판정 뒤에 정한다.
- Sonnet 경로에서 빠진 것: 영역당 팀 밖 물음 두 번 상한 · 팀 쪽 물음의 시점(세 번째 중간 턴부터) · 마무리 턴의 대상 지정.
- 해요체·합쇼체 코치의 Sonnet 경로는 점검하지 않았다(Lucas 만 돌렸다).

**다음 묶음 후보 — 추가(2026-12-01 P17, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 리포트에 '직접 물어 확인한 것'과 '다른 사례에서 추론한 것'의 구분이 없다(하위역량 행에 자기 질문을 받았는지 표시가 없다 — `anchored_subs` 는 분석 입력에 실리지만 쓰이지 않는다).
- 한 번도 묻지 않은 항목에 '사례가 확인되지 않아'라고 적는 문구(`report_ledger.UNCONFIRMED_TEXT_NO_CASE`).

**다음 묶음 후보 — 추가(2026-12-01 P18 판정, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 짧은 사례를 닫는 전환 턴에 되받는 말이 다시 붙는다(p18 시뮬 7곳 — P15 의 전환 턴 받는 말 규칙이 마무리 턴 없이 닫히는 짧은 사례에서 돈다) — 넘김말만 쓰게.
- 짧은 사례의 꼬리 질문이 팀원 반응을 묻는다(14개 중 4개) — 리더 본인의 행동을 묻게.
- 같은 일 판정이 6건 중 3건만 잡는다(잡지 못한 3건은 앞에서 들은 말을 입력으로 받지 못한 채 꼬리 질문이 나갔다).
- 마무리 턴의 이해 확인이 두 가지 이상을 이어 적는다(10개 중 6개), 말하지 않은 전제 1건.
- 사람관리 예상 시간 35~47분 — 실세션에서 실제 턴당 시간을 확인해야 한다.

**다음 묶음 후보 — 추가(2026-12-01 P19 판정, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 분석 중단 신호가 지출을 막지 못한다(1.26 에서 신호, 1.33 까지 진행 — 서버가 종료 중에 분석을 끝냈다).
- 두 영역만 진행한 세션도 다섯 영역을 모두 분석한다(운영에서는 해당 없음 — 시험용 스위치 `FM_ANALYZE_PROGRESSED_ONLY=1` 은 P19 판정으로 넣었다).
- 깊은 사례의 중간 턴이 여전히 팀원 반응을 묻는다.
- 반응 판별 오탐 — 리더가 알아차린 방법을 묻는 질문을 반응 질문으로 본다.

**다음 묶음 후보 — 추가(2026-12-02 P19 push 승인, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 짧은 사례의 꼬리 질문이 리더가 하지 않은 일을 물어 기억이 없다는 답이 나온다(low 재시뮬 p19l2 — 7개 중 3개).
- 한 사례의 답이 다른 하위역량의 높은 근거로 쓰인다(low 실행력 — 문제해결 사례로 Lv.3).
- 깊은 사례 중간 턴의 한 턴 두 물음(p19l2 2건).
- Haiku 경로는 P19 와 같은 수정이 들어갔지만 시뮬하지 않았다.

**다음 묶음 후보 — 추가(2026-12-02 P20-1 판정, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 시뮬 리더가 프로필에 없는 내용을 지어낸다(p20h 성과지표 관리 — 넓힌 뒤 무엇을 맡는지 묻자 정의서 관리와 본부별 집계 기준을 맡는다고 답했다). 도구 쪽 문제.
- 확산 질문이 '누가 넓혔고 그 뒤 무엇을 맡는지'를 한 문장에 담아 점검 도구가 두 물음으로 센다(p20h 4건 중 2건).
- 채택한 중간 기준 14개 문장이 P19 high 답에서 나왔다 — 같은 답으로 한 확인은 독립된 검증이 아니다.

**다음 묶음 후보 — 추가(2026-12-02 P21 판정, 검토자 지정)** high 벌 보고 뒤 한 묶음으로 지시할 예정. 지시가 오기 전에는 구현하지 않는다(P21 low·중간 두 벌에서 본 것).
- 확산 질문이 리더가 퍼졌다고 말하지 않았는데 나간다(중간 × Michael, 확산을 물은 6턴 가운데 5턴). 반대로 리더가 스스로 퍼졌다고 말한 짧은 사례는 묻지 않고 넘어갔다(문제해결 — 구매팀이 표준 계약서에 넣음).
- 마무리 질문이 리더가 이미 "없다"고 한 것을 다시 묻는다(low × Olivia 4곳).
- 마무리 턴의 이해 확인이 리더 말과 다르다(low 2곳 — "등산으로 마음을 가라앉힌 뒤에야"처럼 뜻이 뒤집힌 것 포함).
- 영역 전환 고정 문구 "이제 'OO' 쪽으로 각도를 바꿔 볼게요"(Olivia) — 두 벌의 전문에서 'OO' 자리에는 영역 이름(성과관리·사람관리·일관리·자기관리)이 들어갔다
  (Michael 은 "이제 'OO'로 바로 가 볼게요"). 하위역량 이름이 들어가는 경우가 있으면 사용자 결정(역량 이름을 알리지 않음)과 어긋난다 — 코드에서 확인할 것. '각도를 바꾼다'는 표현도 영역 전환에 맞지 않는다.
- "같은 답이 한 번 더 들어와서, 질문을 다시 드릴게요" — 기계 말투(중간, 리더가 같은 사례를 다시 꺼낸 자리).
- 해요체 코치의 라포 턴에 합쇼체 한 문장("…정도면 됩니다", 중간 × Michael). 점검 도구의 말투 어긋남 집계가 잡지 못했다.
- '사례 없음'으로 답한 하위역량이 다른 사례의 근거로 측정된다(low 업무 개선 관리 2.5 — 디지털 활용 능력 사례의 공유 문서 양식이 매핑됨).
- '근거 사례' 규칙(P20-1 수정 2)이 같은 일을 다른 하위역량의 질문에서 먼저 말한 경우 반 단계 표시를 버린다(중간 4건 — 업무분장 2·회복탄력성 1·의사소통 1).
- 종합 피드백의 끝 문장이 모든 리포트에서 같은 틀이다("조직이 커지면 … 리스크/병목").
- 강점 과정이 Lv.4 에만 나와 대부분의 리포트에서 0개다.

**점검 규칙(2026-12-02 P21 판정)** '0이어야 하는 것'에 '물음표가 잘못 붙은 문장'과 '말투 어긋남(전문을 읽어서 확인)'을 넣는다. 이 둘이 깨져도 분석은 진행하고 보고 맨 위에 표시한다.

**다음 묶음 후보 — 추가(2026-12-03 P23, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 전제를 깐 꼬리 질문이 원칙 줄만으로는 줄지 않는다(P22 high 뚜렷한 것 4건).
- 이미 두 번 답한 것을 마무리 질문이 다시 물었다(P22 high 1건).
- 자기관리 영역 점수가 4.1 로 나온다(행동 점수 + 가점) — 표시 상한 검토.
- 확인 필요 2개(디지털 활용 능력·비전 제시 및 공유)의 유형.

**확인 안 됨(2026-12-03 P23-2, 다음 분석 때 확인)**
- 자기관리 영역의 강점·개선 문장 지시문(조직으로 넓히라는 권고를 쓰지 않음 — 심층 분석 지시문의 자기관리 블록)과 추천 교육의 자기관리 강점 문구(목표 수준 "체계적 실천")는
  코드와 테스트로만 확인했다. 실제 리포트 출력은 다음 분석에서 확인한다(이 블록이 들어가면 켜진 경로의 자기관리 판정기 캐시가 새로 만들어진다).

**다음 묶음 후보 — 추가(2026-12-03 P23-3, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 이미 깊게 들은 사례의 역량을 훑기에서 다시 물어 같은 이야기가 되풀이됨 — '앞의 그 일 말고 다른 때'로 여는 방식 검토(§70 의 집계 결과와 함께: 여섯 벌 훑기 질문 77개 중 12개,
  리더의 한 사례가 여러 하위역량에 걸친 영역에서는 13개 중 12개).
- Daniel '회의에서 … 순간, 팀원들이 어떻게 받아들일지 어떤 점을 염두에 두고' 두 절이 겹친 질문 1건(p23d).

**다음 묶음 후보 — 추가(2026-12-03 P23-5, 검토자 지정)** 지시가 오기 전에는 구현하지 않는다.
- 같은 일 판별: 실제 리더가 표지('아까 말씀드린 그 일') 없이 다시 꺼낼 때의 적중률 미확인(시뮬 리더는 그 표지로 시작하게 돼 있다 — §71).
- 영역 안내와 다리 고정 문구가 같은 서술어로 이어지는 것(Daniel '…여쭙겠습니다. 하나씩 여쭙겠습니다.'). P23-5 에서 이 두 문장이 영역 시작 턴에서 빠져 지금은 나가지 않는다.

**다음 묶음 후보 — 추가(2026-12-03 P23-6, 검토자 지정)** 지금 고치지 않는다.
- B안 결과(p23e·p23f): 청하는 턴이 영역 예산을 써 꼬리 질문이 줄었고, "그 건뿐"이라는 답을 새 사례로 읽음. 다시 넣으려면 두 가지를 먼저 풀 것(코드는 스위치 FM_REPEAT_OTHER=1 뒤에 남아 있다 — 기본 꺼짐).
- 다음 후보: 이미 강한 근거가 있는 하위역량은 여는 질문 없이, 들은 사례를 두고 그 하위역량 관점의 질문 하나만 하는 방식. 실세션 전문을 본 뒤 결정.
- 시뮬 리더가 다른 질문에 같은 문장을 그대로 내면 '같은 답 안내'가 나가는 것 — 실세션에서도 나오는지 확인.

**다음 묶음 후보 — 추가(2026-12-04 P24-1, 검토자 지정)** 지금 고치지 않는다.
- 여는 질문이 채점 기준과 어긋남(문제해결·중심성·인재육성 확인, 전수 대조 예정 — 대조표는 작업 폴더 `sim/p24_question_criteria_table.md`).
- 관점 질문이 하위역량 기준의 핵심 행동을 겨냥하지 않음.
- 근거가 앞 영역에서 뒤 영역으로만 넘어감 — 낮게 나온 칸에 한해 전체 전문을 다시 보는 방안.
- 리더 턴 2개짜리 하위역량의 판정이 회차마다 갈림(12/4 전문 재분석에서 10칸 차이, 재구성 영향과 섞여 있음).

**다음 묶음 후보 — 추가(2026-12-09 P24-5, 검토자 지정)** 지금 고치지 않는다.
- '하나만 더' 질문이 그 하위역량의 자기 질문과 주제가 겹침 / 앞 이야기를 가리킴(p244 Lucas: 성과평가 및 피드백 · 변화관리).
- 받는 말이 답하는 태도를 말함("자세히 들려주셨습니다" 류).
- 넘어가는 턴 잇는 말이 '…눈을 돌려 보면' 꼴로 몰림(p244 5/7).
- 한 턴 두 물음 1건(p244).
- 질문 없이 닫는 경로(예산 소진 · 결정기가 스스로 닫는 턴)의 실모델 글은 아직 확인 안 됨 — 스텁 라우트 테스트만 거쳤다.
- 해요체 코치는 P24-4·5 수정 뒤 실모델 점검 없음.

**다음 묶음 후보 — 추가(2026-12-09 P25, 검토자 지정)** 지금 고치지 않는다.
- 종합 피드백의 "조직이 커져 … 병목" 틀이 스위치 꺼진 경로에 남아 있음(리포트 38).
- 추천 교육 '스트레스 관리 워크숍'의 Lv.3 도달 목표 문구가 Lv.2 서술과 같음.

**다음 묶음 후보 — 추가(2026-12-09 P25-1, 검토자 지정)** 지금 고치지 않는다.
- 리더가 말한 사실을 짐작 꼴로 받음(p25 4건).
- "기억나지 않는다"를 "없었다"로 바꿔 받음(2건).
- 같은 내용을 세 턴 연달아 받음(Ella, 끝맺음이 달라 검사에 안 걸림).
- 받는 말 끝맺음이 "-셨군요"로 몰림(Lucas 11/24, Ella 12/24).
- 받는 말이 직전 답이 아닌 그 앞 답을 받음(2건).
- 휴식 제안 턴·재개 턴·라포의 밝은 문구는 실모델로 확인 안 됨.
- 하위 작업자 제안 넷(버려지는 호출 건너뛰기, 빈 코치 말 저장 방어, 전송 중복 방지 키, '턴 도는 중' 표식).

**다음 묶음 후보 — 추가(2026-12-12 P26-15, ③ 을 닫으며 넘긴 것)** 지금 고치지 않는다. 사용자의 실제 진단(FM_SCALE5=1) 결과를 본 뒤 정한다.
- 넘김말: 첫 출력이 진행 상태를 알리는 꼴("…여기까지 듣겠습니다")로 나옴(문안 확인 7곳 가운데 2곳 — 넘김말을 떼고 나감) · 다음 물음의 주제를 다른 낱말로 돌려 말함("이제 일을 나누는 쪽 이야기를 하겠습니다" — 낱말 겹침 검사에는 안 걸림).
- '그 뒤' 질문: 첫 출력이 '그 뒤'를 열지 않고 '평소에 어떻게'로 묻는 꼴(3곳 가운데 2곳 — 깊은 사례는 then_miss 로 다시 쓰고, 짧은 사례는 그대로 나감). 다시 쓴 문안은 확인하지 못함.
- 한마디와 넘김말이 모두 떼여 여는 질문만 나가는 턴(문안 확인 1곳).
- 한 일이 든 답에 모델이 한마디를 비우면 받는 말 없이 나감 · 한 영역에 짧은 한마디가 여러 번.
- direction_low 가 '그대로 따르는'·'내려온' 같은 낱말만으로는 걸지 않게 됨(부정·결핍 서술만) — 낮추는 요약이 낱말로 새는지 실세션에서 확인.
- P26-14 에서 남긴 것: '그런 협업 일을'(여는 질문의 낱말을 꼬리 질문이 씀) · "그 일이 전부입니다" 뒤 앞 사례로 돌아가 꼬리 질문 하나 · 짧은 한마디가 짐작형 받는 말로 세어지는 기록 · none_only 의 제외 규칙이 "갈등이 생기면 정해 둔 방식은 없습니다"를 놓침 · 시뮬 리더의 말투 되풀이.
- 사례 안 다시 쓰기 비율(P26-12 38% · P26-13 36% · P26-14 43%)과 그에 따른 지연.
- 시뮬로 확인하지 못한 것: 해요체 코치(Ella·Olivia·Michael) · Jessica 말고 다른 코치 다섯 · 휴식 제안 턴·재개 턴 · 라포 · 중간 수준 리더 · 자기평가 점수와의 비교 화면 · 새 척도 리포트의 요약·자기관리 서술(실모델) · 넘어가는 턴과 '그 뒤' 질문의 다시 쓴 문안.

**다음 묶음 후보 — 추가(2026-12-14 P28-1, 시뮬 1회 뒤 고치지 않고 넘긴 것 · 상세 §96)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- 받는 방식 가)가 사례 안 턴에서 0회: 입력의 '앞서 쓴 받는 방식'·'이미 쓴 공감 표현'이 틀리게 들어감(recv_guess 가 '-겠습니다'로 끝나는 문장을 모두 짐작 꼴로 봄 — 넘어가는 턴·영역 시작 턴이 모두 '가'로 적힘).
- 넘어가는 턴의 다시 쓰기 11턴 가운데 8턴: 보기 베낌 검사(문장 0.8)가 건너가는 말의 흔한 틀("이어서 다른 장면을 하나 여쭙겠습니다")에 걸림 7회 · '코치 자신의 감각' 검사가 리더의 말을 되짚은 "기억해 두겠다고"에 걸림 · 높임 검사가 "신경이 꽤 쓰이셨겠습니다"에 걸림 → 공감 꼴 둘이 떨어져 나감.
- 받는 말이 리더의 답을 길게 되짚음(사례 안 27턴 가운데 24턴이 '~군요', 평균 15.9어절, 12어절 넘는 것 18턴) — '나) 정리'가 코치의 말로 줄여 말하는 꼴이 아니라 답의 사실을 거의 다 옮기는 꼴.
- 한 질문에 두 가지를 물은 턴 8(애매한 것 1 더, 27턴 가운데) · 예·아니오로 답하게 되는 끝맺음 6.
- 한 일이 든 답을 짧은 한마디로만 받은 넘어가는 턴 4(받는 말이 다시 쓴 뒤에도 걸려 짧은 호응으로 바뀜 — 성과 t20 · 사람 t22·t28·t32).
- 공감(감성지능)에서 세 단계가 나가지 않음: 앞 사례가 강한 근거로 잡혀 '다른 장면으로' 앞 절이 붙은 여는 질문은 P26-9 경로(그 일뿐 → 앞 사례로 질문 하나)가 먼저 걸림.
- 넘김말이 다음 질문의 주제를 미리 말함 2 · 값 매김에 가까운 말 2 · 하지 않은 일을 되짚은 받는 말 1.
- 변화관리의 넓힌 첫 질문(문안 0) 보류 · 쉬어 간 뒤 같은 질문 되풀이는 원인 미확정.

**다음 묶음 후보 — 추가(2026-12-14 P28-2, 시뮬 1회 뒤 고치지 않고 넘긴 것 · 상세 §97)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- 받는 방식이 한 꼴로 이어짐: 사람관리 t20~t28 아홉 턴이 모두 되짚기(나). 새 회귀 조건 '네 번 넘게 이어지지 않음' 미달(나머지 아홉 조건은 통과). 받는 말 끝맺음도 거의 모두 '~군요'(사례 안 26턴 가운데 25 · 넘어가는 턴 12 가운데 12).
- 가)가 나올 만했는데 나오지 않은 턴: 성과 t19(평가에 못 미친 팀원과의 면담) · 성과 t21(개강 사흘 전 옛 판 교재 — 공감은 한 턴 뒤 넘어가는 턴 t22 에서, 바로 앞 답이 아닌 앞선 답의 상황에 붙음) · 사람 t27(처져 있던 팀원) · 성과 t13(목표 90%에 71%).
- 한 질문에 두 가지를 물은 턴 4(성과 t8 · 사람 t9 · t11 · t13, 애매 1: 사람 t23) — 26턴 가운데. 검사는 두지 않았다(지시문·보기로만).
- 받는 말에서 한 말을 질문에서 다시 푼 턴 3(성과 t19 · 사람 t18 · t32) + '그렇게 …한 뒤에' 한 절로 다시 말한 턴 4.
- 이미 들은 것·없다고 한 것을 다시 물은 턴 2(성과 t10 팀원 반응 · 사람 t19 '구체적인 장면은 없다' 뒤 그 장면) · 말하지 않은 일을 조건 꼴로 물은 턴 1(성과 t23 '…부서가 있었다면').
- 넘어가는 턴의 받는 말: 없다는 답에 앞선 답을 받음 1(사람 t20) · 리더가 하지 않은 일로 받음 1(사람 t24 '같이 짚어 보셨군요') · 이음말이 다음 질문의 낱말을 미리 말함 1(성과 t22 '올해 들어'). 이음말 12 가운데 11이 '(또) 다른 장면·이야기를 여쭤볼게요' 틀.
- 높임: 팀원 주어에 '-시-' 1(사람 t12 '두 분이 … 해내셨군요') · 영역 요약에서 리더 주어에 높임 빠짐 1(사람 t35 '…묻고 들었어요').
- 넘어가는 턴 응답 시간: p50 6.7초(사례 안 2.8초) — 넘김말 호출은 1.3~2.0초지만 답 판정 → 닫기·매핑 → 넘김말이 차례로 이어지는 구조(호출 구조는 건드리지 않음).
- 앞 절이 붙은 여는 질문 + 그냥 없다는 답의 세 단계는 시뮬에 나오지 않았다(스텁 경로 테스트로만 확인) — 실제 모델 경로 확인은 남음.
- 받는 방식 기록의 한계: 다섯 어절 이하 한 문장은 '다'로 센다(짧은 되짚기와 호응을 글로 가르지 못함 — p282 에서 1턴).
- push 전 2코치 회귀 점검(해요체·합쇼체 각 1명)은 돌리지 않았다 — 횟수·예산 지시 필요.

**다음 묶음 후보 — 추가(2026-12-16 P28-3, 시뮬 2회 뒤 고치지 않고 넘긴 것 · 상세 §98)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- 조건 미달 1: 사람 t20(Ella) "…맞춰 본 일이 있었는지, 있었다면 어떻게 하셨는지 들려주시겠어요?" — 없다는 답 뒤에 조건을 달아 물음(두 물음이기도 함).
- '더' 물음(사례를 닫기 전 하나 더 묻는 턴) 9 가운데 8에 결함: 이미 들은 것·없다고 한 것 재질문 4(조직 t12 · 자기 t16 · 일 t12 · 일 t18) + 애매 1(조직 t17) · 두 물음 4(조직 t12 · 자기 t11 · 사람 t19 · t20).
- 한 질문에 두 가지를 물은 턴 8(위 넷 + 조직 t10 · 자기 t14 · 일 t20 · 일 t22), 애매 2(일 t18 · 사람 t26) — 47턴 가운데. P28-2(4/26)와 비율이 비슷하다.
- 공감(가)이 두 시뮬 합쳐 1회(자기 t13), Ella 0회. 나올 만했는데 빠진 턴: 일 t14 · 사람 t9 · 사람 t28 · 자기 t9, 약한 자리 일 t8 · t15 · 조직 t19 · 자기 t18.
- 맺는 꼴이 '~군요'에서 '~네요'로 옮겨 감: 사례 안 '~네요' Lucas 9/19 · Ella 16/28. '~군요'와 합치면 16/19 · 24/28.
- 세 번 이어진 뒤에도 같은 방식(나)을 고른 곳 2(조직 t20 · 일 t23) — 조건(네 번 넘지 않음)은 경계값으로 통과.
- 받는 말의 풀이·값 매김·넘겨짚기: 조직 t12 "리더님의 몫이었던 일이네요" · t13 "…전부였네요" · 일 t11 "표가 제 역할을 했네요" · 사람 t12 "잘 마무리된 자리였네요" · t18 "기대와 달랐던 모양이네요" · t25 "…드러난 자리였네요".
- '그 뒤' 질문의 앞 절 "그 경험을 하고 난 뒤로"가 네 번 같음(자기 t15 · 일 t17 · 사람 t12 · t18).
- 사전의 여는 질문에 조건이 달린 문안: 업무분장 "…조정하신 적이 최근에 있었다면 어떤 일이었어요?"(일 t19).
- 응답 p95 가 Lucas 에서 9.0초(조건의 경계값) — 조직 마무리 턴과 자기 t17(넘어가는 턴을 다시 씀).
- "그 일이 전부입니다" 답은 두 시뮬에 나오지 않았다 — 새 길은 테스트로만 확인.

**다음 묶음 후보 — 추가(2026-12-16 P28-4, 시뮬 2회 뒤 고치지 않고 넘긴 것 · 상세 §99)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- `recv_in_question` 의 앞 절 판별이 '-셨을 때' 꼴만 받는다 — "바꾸실 때"·앞 절 안에 쉼표가 있는 "메일로, … 붙이셨을 때"·"팀원이 물었을 때"를 받는 말 없음으로 봄(다시 쓰기 3).
- 높임 검사: "마음이 쓰이셨겠어요"(`hon_thing`) · "…설명하셨다고 하셨는데"(`hon_thing`) · "직원들께는 … 붙이셨네요"(`noun_hon`)에 걸림(다시 쓰기 2, 받는 말 교체 2). 공감 하나가 이 때문에 떨어졌다.
- 내부 표지 검사: "고칠 대목을 하나씩 짚어 주셨네요"에 걸림(다시 쓰기 1, 받는 말 교체 1).
- 넘겨짚는 받는 말 "분위기가 풀리는 순간이었겠네요"가 `recv_size` 를 지나감('-었겠네요' 꼴).
- 한 물음 안에 물음말이 둘인 꼴("어떻게 다가가 어떤 이야기를", "어떻게 가늠하고 어떻게 시도해")은 `trim_second` 가 떼지 못함.
- '그 뒤'를 묻기 전에 모델이 '더'를 고르면 named 확인을 거치지 않음(조직 t15).
- 회귀 조건표의 가정 질문 판별식이 "있었다면 어떻게 쓰였는지 들려주시겠습니까"를 세지 못함.
- 영역 요약이 길이 상한을 두 번 넘으면 요약 없이 끝남(Lucas 조직 t20).

**다음 묶음 후보 — 추가(2026-12-16 P28-5, 문안 확인 뒤 고치지 않고 넘긴 것 · 상세 §100)** 지금 고치지 않는다. 사용자 판정 뒤 정한다. P28-4 추가분의 검사 네 줄·'더'·조건표·요약 줄은 P28-5 에서 고쳤다.
- 영역 요약 첫 출력이 아직 길이를 넘을 때가 있음(두 곳 중 한 곳). 덜어 내어 한 문장은 남는다. 여러 일을 묶으면서 이음이 느슨해짐("팀의 기준을 근거로 … 일의 틀을 바꾸어").
- 지시문을 고친 뒤의 '더' 물음 문안은 보지 못함 — 볼 세 자리에서 두 번 닫고 한 번은 '반응'을 물음.

**실제 진단에서 볼 확인 항목(P28-5 판정)** 수준 기준 차례에서 골라 묻게 하던 줄을 없앤 뒤(P28-4), 높은 수준의 근거 — 직접 만든 기준인지 · 팀이 실제로 쓰는지 · 팀 밖으로 나갔는지 · 주기와 기록 — 가 덜 물어지는지를 사용자의 실제 진단 리포트에서 본다. 문안 확인의 세 자리가 모두 '더'를 묻지 않은 것도 같은 쪽을 가리킨다.

**실제 진단에서 확인할 것(P28-6 판정, 2026-12-16)** 공감 앞 절이 리더의 말을 바꿔 말하는지. P28-5 문안 확인에서 "걱정이 있어서 미리 이야기를 듣고"를 "걱정이 나올 것을 알고 계셨으니"로 바꿔 말했다(Lucas 조직 t17, 시뮬 때도 같은 자리에서 같은 꼴). 사용자가 이 한 건을 받아들이고 push 를 승인했다. 지시문에 '상황은 리더가 말한 그대로 가리킨다'가 있으나 이를 잡는 검사는 없다. 지금은 고치지 않는다.

**다음 묶음 후보 — 추가(2026-12-16 P29-1, 고치지 않고 넘긴 것 · 상세 §101)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- 늦게 떠올린 답의 판별이 이번 실세션의 그 답(으로 보이는 문장)을 앞 질문으로 잇지 못함 — 앞 질문을 분명히 가리킬 때("아까 물어보신 거")만 잇는다. 원문과 그때의 질문 문안이 있어야 확정할 수 있다.
- 표지 없이 바로 말한 늦은 답은 같은 입력에서도 판정이 흔들린다. 다음 영역이나 '하나만 더'에서 떠올린 답은 범위 밖.
- 분석의 게이트 호출이 떨어뜨리는 경우는 대화 쪽이 미리 알 수 없다(코드로 거르는 부분만 같은 기준으로 맞춤).

**P29-2 에서 정리된 것(2026-12-16)** 위 첫 줄(실제 답을 앞 질문으로 잇지 못함)은 P29-2 에서 고쳤다(전문의 실제 질문·답으로 10/10).

**다음 묶음 후보 — 추가(2026-12-16 P29-2, 고치지 않고 넘긴 것 · 상세 §102)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- 떠올림 표지가 있어도 답의 다른 대목이 지금 질문의 조건처럼 보이면 지금 질문으로 간다(지은 답 '팀 이름을 새로 지으면서…' 네 번 중 세 번). 더 조이면 맞던 답이 어긋나 멈췄다.
- 답 전체가 회피인 짧은 말("그냥 평소대로 했던 것 같아요")이 거름을 통과해 게이트까지 간다. 지금은 게이트가 걸러야 한다.
- 늦게 연 비전 사례가 게이트에서 몇 점이 나오는지는 돌려 보지 않았다.
- 대화 시뮬(5영역)은 예상 1.45 USD 로 상한 1.0 을 넘어 돌리지 않았다. 리더 프로필은 준비됨(detail_team_lead_s5_p29.json).

**다음 묶음 후보 — 추가(2026-12-16 P29-3 시뮬 ① 에서 찾은 것 · 상세 §103)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- ~~두 번 없다고 한 뒤 세 번째 질문에 사례를 말해도 '사례 없음'으로 닫힐 수 있음~~ → P29-4 에서 고침(시뮬 ② 에서 확인).
- ~~이음말이 거의 한 꼴~~ · ~~"어떤 반응을 보였습니까" 다섯 번~~ → P29-4 에서 고침. '하나만 더'가 평소 방식을 묻던 것도 고쳤으나 아래 첫 줄이 남음.

**다음 묶음 후보 — 추가(2026-12-16 P29-4 시뮬 ② 에서 찾은 것 · 상세 §104)**
- ~~'하나만 더'가 이미 쓴 문안을 다시 냄~~ · ~~두 번째 꼬리 질문이 나가지 않음~~ · ~~두 물음을 줄이며 시제가 바뀜~~ · ~~받는 말에 물음꼴이 섞임~~ · ~~"그럴 수 있어요"가 어긋난 자리에 붙음~~ · ~~하지 않은 일을 되짚음~~ · ~~회귀 도구의 '여쭤' 오판~~ → P29-5 에서 고침(상세 §105).
- 짧은 호응 쏠림(26번)은 시뮬 p295l 에서 10~11번으로 줄었다. 받는 말 없이 바로 묻는 턴은 1.

**다음 묶음 후보 — 추가(2026-12-16 P29-5 시뮬에서 찾은 것 · 상세 §105)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- ~~두 물음을 하나로 줄일 때 늘 앞의 것을 남긴다~~ · ~~두 번째 꼬리 질문이 예·아니오로 끝난다~~ → P29-6 에서 고침(상세 §106).
- 리더가 한 일이 없는 짧은 답을 넘어가는 턴에서 되짚음 — t20 "팀원이 스스로 길이를 알아차리게 하신 거네요"(팀원의 반응을 리더가 한 일로 바꿈), t30 "조장 한 분이 한 말과 … 모습을 전해 주셨네요"(들려준 것을 되풀이).
- '하나만 더'가 새 문안이어도 같은 장면을 부를 수 있다 — t31 "지쳐서 의욕이 떨어진 팀원과 …"에 리더가 앞의 처진 팀원 이야기를 다시 했다.
- 보기의 공감 문장이 그대로 나감 — t8 "마음이 편치 않으셨겠습니다"(넘어가는 턴 보기에 있는 말).
- 어색한 말 — t9 · t10 "그렇게 정리한 담당 나눔"(두 번), t15 "아, 네 번 모두 그러셨군요." · "리더님께 일을 대하는 모습", t31 "일의 결과 말을"('일의 결'과 '말'인데 '결과'로 읽힘).
- ~~조건 '받는 방식이 한 꼴로 이어진 최대 횟수 ≤ 4'가 없다는 답이 이어진 자리에서 미달~~ → P29-6 에서 그런 답의 짧은 호응은 세지 않게 함.
- 회귀 도구가 "아, 네."를 되짚기로 셈(t21).

**다음 묶음 후보 — 추가(2026-12-17 P29-6 시뮬에서 찾은 것 · 상세 §106)** 지금 고치지 않는다. 사용자 판정 뒤 정한다.
- "그럴 수 있어요"가 어긋난 자리에 한 번 — t26, 처진 팀원 사례에서 "따로 물어보거나 챙긴 적도 없었습니다"라고 한 답. `none_or_forgot` 이 '챙긴 적도 없었'을 사례가 없다는 말로 봄(P29-5 1 의 남은 구멍).
- 리더가 한 일을 되짚은 말을 코드가 지움 — t12, 모델의 "부딪히는 일이 생기면 그때그때 직접 나서서 … 정하고 계시군요"가 "네, 그러셨군요."로 바뀜. `own_deeds` 가 '정하고 있습니다'(지금 하는 일)를 한 일로 세지 못함(P29-5 6 의 부작용).
- 리더가 한 일을 높이지 않음 — t10 "리더님이 전해 준 이야기", t15 "미리 한마디 해 준 일".
- 뜻이 엉킨 질문 — t16 "…먼저 알리시는 걸 이제는 그 팀원이 … 어떻게 보여 주고 있어요?". 리더가 말하지 않은 행동도 깔고 물음.
- 못 했다는 답 뒤의 열린 꼬리 질문이 있었던 일로 깔고 묻는 것처럼 들릴 수 있음 — t25 "따로 해 보신 것은 무엇이었어요?"에 "따로 해 본 일은 없습니다".
- 물음을 줄인 뒤 이미 들은 것을 묻는 쪽이 남을 수 있음 — t32 는 앞뒤 가운데 리더가 한 일을 묻는 앞이 남았는데, 그 내용은 바로 앞 답에 이미 있어 리더가 같은 말을 되풀이함.
- P29-5 에서 찾은 것 가운데 다시 나온 것: 리더가 한 일이 없는 답을 되짚음(t31), '하나만 더'가 처진 팀원 이야기를 다시 부름(t33).

**다음 묶음 후보 — 추가(2026-12-18 P30-1 조사에서 나온 것 · 상세 §107)** 사용자 판정 전에는 고치지 않는다.
- 외부 강사와의 일정 재협의가 '팀 밖의 이해가 엇갈리는 상대'로 인정됨(실행력 4.5) — 기준 문장 s5-v5 의 '외부 상대'를 그대로 읽은 것. 사내 다른 부서로 좁힐지는 기준의 문제.
- 주기·기록 근거를 같은 영역의 다른 사례에서 가져와도 인정됨(공감 4.0 이 신뢰형성 사례의 정기 면담 문장으로 나옴) — 주기 근거만 그 하위역량의 근거 사례로 좁힐지.
- 코드가 채운 근거의 주장 수준은 2 까지라, 판정기가 비운 칸은 게이트가 3.0 으로 봐도 2.0 에 머묾.
- 영역을 여는 질문('…을 어떤 일이라고 생각하십니까')은 생각을 묻는 꼴이지만 영역 시작의 구조라 그대로 둠.

**다음 묶음 후보 — 추가(2026-12-18 P30-2 에서 나온 것 · 상세 §108)** 사용자 판정 전에는 고치지 않는다. (바로 위 P30-1 넷 가운데 앞의 셋은 P30-2 에서 판정을 받아 반영했다.)
- 공감 칸: 게이트는 규칙 13 에 문구를 넣은 뒤에도 다른 사례의 주기 문장으로 Lv.4 를 낸다 — 점수는 코드 확인이 3.0 으로 내리지만 사유문에는 'Lv.4'가 남는다.
- 계획만 말한 답(인재육성 여는 질문)은 게이트가 2 와 3 사이를 오간다(P30-1 재현 3·3, P30-2 재현 2·2). 성과평가 및 피드백 칸도 같은 근거에 3·3 → 3·2·2.
- 실행력 대상 낱말 확인은 '강사'·'업체' 두 낱말뿐 — 다른 낱말로 말한 섭외 상대는 게이트가 기준 문장으로 판정하는 데에만 기댄다.
- 다시 돌린 칸이 측정되면 측정 1/3 이라 '근거 제한적' 표시가 붙는다.
- 시뮬 p302 대화(고치지 않음): 한 턴 두 물음 Ella 2곳 · 꼬리 질문의 닫힌 꼴 Jessica 3곳(t16·t25·t31 '…있습니까?' — 열린 꼴은 지시문 줄뿐이고 검사는 없음) · "그럴 수 있습니다"가 두 턴 잇달아(Jessica t27 기억 안 남 답 → t28 사례 없음 고정 문장) · 팀원의 반응을 되짚은 받는 말(Ella 1) · 동기부여 여는 질문의 사례가 공감의 강한 근거·동기부여의 약한 근거로 매핑되어 '하나만 더'가 같은 점심 이야기를 다시 부름(P29-5·6 에서도 나온 것).
- 옛 집계표의 '합쇼체 코치의 -군요·-네요'(P22-A6)는 5점 척도 지시문이 허용하는 끝맺음을 센다(Jessica 14) — 집계 항목을 5점 척도 경로에서 뺄지.

**P30-2 줄의 판정(2026-12-18 P30-3)** 계획만 말한 답은 2.0 이 맞다(3.0 = 직접 만들어 적용) — 채점은 그대로 · 합쇼체 코치의 '-셨군요 / -신 거네요'는 그대로 · 실행력 대상 낱말은 더 늘리지 않는다. 두 물음(Ella 2곳)과 공감 칸 사유문의 'Lv.4'는 판정이 없어 그대로 둔다.

**다음 묶음 후보 — 추가(2026-12-18 P30-3 시뮬 p303 에서 나온 것 · 상세 §109)** 사용자 판정 전에는 고치지 않는다.
- 계획 답 뒤의 질문(t33)이 조건 꼴로 나감("…실제로 맡겨 보신 적이 있다면 그때 무엇을 어떻게 하셨는지…") — 첫 출력은 열린 꼴이었는데 받는 말 '계획이시군요'가 높임 검사(명사 + 이시군요)에 걸려 다시 쓰면서 조건 꼴이 됐다. "아직 계획이라고 하셨는데"도 리더가 한 말이 아니다.
- 두 번째 꼬리 질문(t26)이 리더가 조치한 것이 없다고 한 일을 있었던 것으로 깔고 물음("…일에 넣어 준 때는 언제였습니까?").
- 상대의 말만 전한 답 판별(other_only)이 조사 없는 주어('두 사람 다 처음에는 굳어 있었습니다')를 못 잡아 받는 말이 팀원의 말을 되짚음(t10).
- 평소 방식 답(t20)에 '기억나는 한 번' 질문이 나가지 않고 바로 꼬리 질문으로 감 — 칸 판정이 한 일 칸을 '일부'로 봄(p302 두 번은 탔다).
- 실제로 해 본 것을 말한 답이 권한위임의 강한 근거·인재육성의 약한 근거로 매핑되어(인용 없는 강한 근거는 약한 근거로 내림) '하나만 더'가 인재육성으로 감.
- p95 9.5초(넘어가는 턴 t18 10.2초 · t12 9.5초, 다시 쓰기 없음).
- `own_deeds` 는 지금 하고 있는 일('-고 있습니다 · -ㅂ니다')을 한 일로 세지 않는다 — 계획 답 판별에서만 따로 막았다.
- 닫힌 꼴을 고쳐 쓴 문장 가운데 '-ㄴ 적이 있습니까'에서 온 것은 어색할 수 있다('따로 이야기를 나눈 일은 무엇이었어요').

**P30-3 줄의 판정(2026-12-18 P30-4)** 조건표의 '가정 질문 1'(t33)과 p95 9.5초는 결함으로 보지 않는다 — "…신 적이 있다면 그때 무엇을 어떻게 하셨는지"는 지난 일을 묻는 꼴이다(막는 것은 "~한다면 어떻게 하시겠습니까"처럼 앞으로의 일을 묻는 꼴). 닫힌 꼴 꼬리 질문을 코드가 고쳐 쓰게 한 것(P30-3 C-2)은 지시가 잘못이었다 — 되돌린다(위 마지막 줄도 함께 없어진다). t33 · t26 은 P30-4 에서 고쳤다(§110). 조사 없는 주어 판별(t10)과 평소 방식 경로(t20)는 고치지 않고 위 줄에 그대로 둔다.

**다음 묶음 후보 — 추가(2026-12-18 P30-4 에서 나온 것 · 상세 §110)** 사용자 판정 전에는 고치지 않는다.
- 두 번째 꼬리 질문을 묻지 않고 닫은 사례의 하위역량은 꼬리 질문이 하나라 '하나만 더'의 대상(P30-3 4 의 '꼬리 질문 둘' 제외)에서 빠지지 않는다 — 저장된 네 벌(p302 Ella·Jessica, p303, p296e) 모두 대상이 동기부여(한 일 없음 순위 1)가 된다. '따로 한 것이 없다 · 하지 못했다'로 닫힌 하위역량을 대상에서 뺄지.
- 조건 꼴 검사(cond_q)를 '방금 답에 없다·하지 않았다는 말이 있을 때만'으로 좁히면서 다시 쓰지 않게 되는 첫 출력 둘(p302 Ella t16 · t21). t21 "그 삼십 분 동안 그 팀원이 직접 말한 대목이 있었다면, … 그 팀원은 자기 시연을 어떻게 돌아보던가요?"는 가정 질문은 아니지만 매끄럽지 않다 — 제품 쪽 검사를 종전대로(조건 꼴이면 다시 쓰기) 둘지.
- `said_undone` 의 한계: '따로 · 딱히' 없이 '-ㄴ 것이 없다 · -지 않았다'로만 말한 답('바꾼 것은 없습니다 · 챙기지 않았습니다')은 잡지 않는다(넓히면 '차질이 생긴 것은 없었습니다 · 말이 끊기지 않았습니다'가 잡힌다). 상대가 '이/가'로 나온 '못했다'('그 팀원이 끝내 … 못했습니다')는 리더가 못 한 것으로 본다.
- 꼬리 질문 지시문에 '그래서 리더가 무엇을 했는지를 묻는다'(_TAIL_HEARD · HEARD_BLOCK)와 새 꼴 줄('했는지 아직 듣지 못한 일은 ~신 것이 있습니까 꼴')이 함께 들어간다 — 시뮬 없이 지시문만 바꿨으므로 모델이 실제로 어느 꼴로 쓰는지는 확인하지 못했다. 계획 답의 입력 줄(PLAN_BLOCK)의 '무엇을·어떻게의 열린 꼴'은 P30-3 C-1 지시대로 두었다.
- 가정 질문 판별식은 '한다면 · 된다면 · 생긴다면 · 온다면 · 있다면 · 이라면 + 하시겠 · 하실 · 어떻게 하 · 어떨'만 본다('바꾼다면 어떻게 나누시겠습니까'는 놓친다) — 종전 그대로다.

**P30-4 줄의 판정(2026-12-18 P30-5)** '따로 한 것이 없다 · 하지 못했다'로 닫힌 사례의 하위역량은 '하나만 더'의 대상에서 빼지 않는다(위 첫 줄 — 그대로 둔다). 제품 쪽 조건 꼴 검사는 지금처럼 좁힌 채로 둔다(위 둘째 줄 — 그대로 둔다). 대신 '하나만 더'가 이미 사례를 들은 하위역량을 물을 때는 문안 앞에 다른 때의 일을 청하는 절을 붙인다(§111).

**다음 묶음 후보 — 추가(2026-12-18 P30-5 시뮬 2회에서 나온 것 · 상세 §111)** 사용자 판정 전에는 고치지 않는다.
- 했는지 아직 듣지 못한 일을 한 것으로 깔고 묻는 꼬리 질문이 남는다(P30-4 1 의 지시문 줄이 있어도) — p305e t26 "…그 팀원의 일이나 대하는 방식에서 실제로 무엇을 바꾸셨어요?"(답: 바꾸지 못했습니다) · p305l t12 "…90%에 못 미친 이유는 어떻게 파악하셨습니까?"(답: 따로 알아보지는 않았습니다) · t13 "…그 자리에서 리더님은 무엇이라고 답하셨습니까?"(답: 따로 답한 말은 없었습니다).
- 깊은 사례 안에서는 '하지 않았다'는 답 뒤에도 더 묻는다(p305l t13 → t14) — P30-4 2 는 짧은 사례의 두 번째 꼬리 질문만 닫는다. '하지 않고 넘어갔습니다' 뒤의 받는 말이 "네, 그러셨군요."였다(p305l t14).
- 앞 절이 붙은 '하나만 더'에 그 일뿐이라고 답하면 그 하위역량은 사례 없음으로 닫히고, 강한 근거가 없던 하위역량이면 미확인 목록에 오른다(p305e 동기부여 — 종전의 '하나만 더'에 없다고 한 답과 같은 길이다. 측정된 칸에는 영향이 없고, 측정되지 않은 칸의 표시만 달라진다). 사례를 이미 들은 하위역량을 미확인으로 둘지.
- 두 시뮬 모두 앞 절은 '앞에서 들려주신 일 말고 다른 때에,'만 나왔다 — '방금' 꼴(바로 앞 사례의 하위역량)과 붙이지 않는 경우(사례를 듣지 못한 하위역량)는 테스트로만 확인했다. 시뮬 리더는 앞 절을 보면 새 일이 없는 한 그 일뿐이라고 답하므로, 다른 때의 일을 실제로 들려주는 답은 시뮬에 나오지 않았다.
- 앞 절 뒤의 문안에 '최근에 · 근래에'가 있어 '다른 때에, … 최근에 있으셨어요?'로 이어진다(문안은 고치지 않았다).
- 앞의 이야기를 되풀이한 답(p305l t20 실행력 — 문제해결의 일을 다시 말함) 뒤의 꼬리 질문이 상대가 한 일의 세부를 묻는다("인쇄소에서는 어떤 사진을 어떻게 보내왔습니까?").
- Ella 의 짧은 호응 가운데 리더가 한 일을 받는 "아, 그랬군요."(p305e t22)는 높임이 빠진 꼴이다(같은 세션 t9 는 "아, 그러셨군요.").
- 회귀 도구의 '한 턴 두 물음' 집계가 물음 하나인 문장을 센다(p305e t24 · p305l t10 — 읽어 보면 물음은 하나다). 도구의 말투 조합 주의('해요체 1·3·5 와 합쇼체 2·4')는 한 코치씩 따로 돌리면 늘 뜬다 — Lucas(6)는 어느 쪽에도 없다.

**다음 묶음 후보 — 추가(2026-12-22 P31-1 · 12/21 여섯 코치 실세션 조사 + 시뮬 2회에서 나온 것 · 상세 §112)** 사용자 판정 전에는 고치지 않는다.
- (채점 · 제안) 사례 행의 표지가 대화 매핑의 strong 라벨뿐이라, 매핑이 자기 사례를 다른 하위역량의 근거로 보면 그 하위역량을 연 사례인데도 판정기가 그 칸을 비운다(12/21 Olivia 비전 — 재현됨). (가) 사례 표지에 그 사례를 연 하위역량을 늘 넣는다 (나) 매핑이 약해도 자기 사례가 있으면 `fill_owner_evidence` 의 근거 후보로 본다. 둘 다 채점 쪽이라 판정 뒤에.
- (채점 · 제안) 자기관리 세 칸의 4.0 이상: 게이트·판정기 규칙에 '리더 본인의 상태·행동·습관에 관한 발화만 근거'라는 뜻이 없다 — 업무·과정의 점검 절차를 자기 점검의 주기·기록으로 센다(12/21 Jessica 자기인식 4.5 재현). 규칙 문구 안: "자기관리 세 하위역량의 4.0 이상은 근거 사례에 리더 본인을 돌아보거나 본인의 방식을 점검한 주기·기록이 있을 때만 준다. 업무·과정·지표를 점검하는 절차(주간 점검 회의, 관리표, 수강생 설문)는 여기에 해당하지 않는다." 적용은 승인 뒤.
- 신뢰형성 2.0(Daniel) · 자원 2.5(Olivia)는 같은 입력으로 다시 돌리면 3.5 · 4.0 이 나온다 — 운영 값은 재현되지 않았고 코드의 결함은 찾지 못했다(게이트 표가 실행마다 갈린 것으로 본다). 같은 답의 팀워크 4.5/4.0(Lucas/Jessica)도 같은 종류다.
- B-3: 지시문 줄이 실렸는데도 회복탄력성 사례의 꼬리 질문 셋이 모두 업무·과정 쪽이었다(p311o 자기관리 t13~t15 — 무엇을 살펴보셨는지 · 과정의 어느 부분을 바꾸셨는지 · 몇 분이 신청했는지). 자기인식 사례는 t10 이 '어떻게 닿았는지 알게 되셨어요'로 물었다.
- B-4: 중심성이 짧은 사례(꼬리 질문 하나)로 열려 "어떤 말로 그 기준을 꺼내셨어요"만 물었다(p311o t17 — 상대의 반응은 아니지만 판단한 까닭도 아니다). 리더가 여는 답에서 기준을 이미 말했고, '그 뒤 비슷한 요구'는 턴이 없어 나오지 않았다.
- 코치가 리더의 1인칭을 그대로 옮겼다(p311o 자기관리 t10 "…제가 한 말이 어떻게 닿았는지 알게 되셨어요?").
- 방향 없는 꼴로 돌려 쓰다 어색해진 문장(p311o 조직관리 t13 "…나누는 자리는 그 뒤에 어떻게 있었어요?"), 꼴은 방향 없는 꼴이지만 다시 쓰는지를 깔고 있는 '그 뒤' 물음(p311d t12 "…말이 엇갈리는 일이 다시 생겼을 때는 어떻게 하고 계십니까?" — 판별식은 방향 없는 꼴로 본다).
- 유도 꼴을 고정 물음으로 바꾸면 같은 문안이 한 영역에 여러 번 나갈 수 있다 — 12/21 실세션 40건을 흘리면 Jessica 사람관리에 두 문안이 세 번씩이다(시뮬에서는 영역에 한 번씩).
- 유도 질문 판별식: 안긴 절에 '어떻게 …는지'가 있는 무엇 질문을 확인 꼴로 센다(p311o 자기관리 t10). '팀원에게도'(여럿을 가리키지 않는 꼴)는 걸지 않는다 — 그때 한 일을 확인하는 질문과 가르지 못해서다.
- 공감: 어려움 표시는 낱말만 본다 — 팀원의 어려움을 말한 답에도 붙는다(p311d t8 · t26, 12/21 실세션의 '마음이 쓰이셨겠' 여섯 가운데 넷). '뜨끔하셨겠어요'(p311o 자기관리 t9)는 공감 판별 낱말에 없어 공감으로 세지 않는다(같은 표현 검사도 지나간다).
- 팀원 높임: '-시-'는 두 시뮬에 나오지 않았다. '두 분' · '정리해 드렸을 때'처럼 낱말로 높이는 꼴은 나왔다(p311d t8 · t10 · t11 — 지시문은 '-시-'만 다룬다).
- '하나만 더': 두 시뮬 모두 자기 사례가 강한 근거로 잡혀, 여러 턴 물었지만 강하지 않은 하위역량을 고르는 길은 시뮬에 나오지 않았다(테스트와 실세션 재현 표로만 확인). 실세션 여섯 벌에 흘리면 묻는 영역이 12 → 16/30 으로 늘어난다(영역마다 한 턴). Lucas 중심성은 매핑 재현에서 강한 근거라 대상이 아니다(회복탄력성이 대상).
- Michael "다만 리더님의 기대는 확인했어요": 원출력이 남아 있지 않아 앞 문장이 떨어진 것인지는 확인하지 못했다 — 접속어로 시작한 받는 말을 버리는 것으로만 막았다.
- 앞 묶음 항목이 다시 나온 것: 한 것으로 깔고 묻는 꼬리 질문(p311d t26 "…무엇을 바꾸셨습니까?" — 답: 반영하지 못했습니다) · 계획 답 뒤의 조건 꼴(p311d t33 "…있었다면 … 들려주시겠습니까?") · 높임이 빠진 "아, 그랬군요."(p311o t9 · t11) · 넘김말이 다음 질문을 되풀이(p311o 자기관리 t16).

**P31-1 줄의 판정 반영(2026-12-22 P31-2 · 상세 §113)** 채점 제안 둘((가)·(나), 자기관리 규칙)은 사용자 확정으로 구현했다. B-3 · B-4 · 1인칭 옮김 · 같은 고정 문안 여러 번도 P31-2 C 에서 고쳤다. 나머지 줄은 그대로 남는다.

**다음 묶음 후보 — 추가(2026-12-22 P31-2 에서 나온 것 · 상세 §113)** 사용자 판정 전에는 고치지 않는다.
- (채점) `fill_owner_evidence` 가 근거로 올리는 문장은 `_told_sents`(15자 미만 · 일반론 꼴 제외)로만 거른다 — "…이 중요하다고 생각합니다" 같은 의견 문장은 걸리지 않는다. 매핑이 약한 자기 사례까지 후보로 본 뒤(B-2)로는, 의견뿐인 답으로 연 사례가 있으면 그 답이 근거 후보로 올라갈 수 있다(수준은 게이트가 정한다). 저장 리포트 7건 · p2613l 에서는 그런 칸이 없었다(미확인 칸은 모두 '없다'고 답해 사례 행이 없다).
- (채점) B-1 로 사례 표지가 달라지는 사례가 저장 세션에 5개 있다(p2613l 갈등관리 1 · p2612h 성과평가 2 · 업무분장 1 · p269h 성과평가 1) — 그 칸들은 이미 측정된 칸이라 판정기 입력만 달라진다. 점수가 달라지는지는 다시 분석해야 안다.
- (채점) 자기관리 규칙의 중심성: 기준 문장의 중심성 4.0('정해 둔 기준 + 여러 번 적용')과 새 규칙('리더 본인을 돌아보거나 본인의 방식을 점검한 주기·기록')이 겹치지 않는 곳이 있어, 게이트 문구에 '중심성은 압박 앞에서 지키는 기준과 그 적용이 그 항목 Lv.4 문장대로 확인될 때'라는 풀이를 붙였다(스스로 정함). 이 풀이가 맞는지 판정이 필요하다.
- (대화) 1인칭 바꾸기(C-7)는 낱말만 바꾼다 — 풀이말 높임은 '제가 한/했던/하는'만 고친다("제가 정리했는데" → "리더님이 정리했는데" 꼴이 남을 수 있다). 지시문 한 줄로 먼저 막고, 남은 것만 코드가 바꾼다.
- (대화) 회복탄력성 둘째 문안("그 뒤 본인의 방식에서 무엇을 바꾸셨습니까?")은 바꾼 것이 있다고 깔고 묻는 꼴이다 — 사용자 지시문의 문장 그대로다. 첫 문안이 이미 나갔거나 추스른 방법을 들었을 때만 쓴다.
- (대화) 같은 고정 문안이 두 번째가 되면 그 꼬리 질문을 건너뛰고 사례를 닫으므로, 유도 꼴이 잦은 영역은 꼬리 질문 수가 줄어든다(12/21 여섯 전문에 흘리면 40건 가운데 10건이 닫음 — Jessica 사람관리 4건).

**P31-2 줄의 판정 반영(2026-12-23 P31-3 · 상세 §114)** 판정 흔들림은 지금대로 둔다(판정 횟수를 늘리지 않는다). Daniel 신뢰형성 2.0 은 기준대로다(3.0 = 상대방의 기대를 이해하고 그에 맞게 행동함) — 기준은 그대로. 자기관리 규칙의 중심성 풀이 한 줄은 그대로 둔다. 낮은·높은 프로필 재분석은 하지 않는다.

**다음 묶음 후보 — 추가(2026-12-23 P31-3 에서 나온 것 · 상세 §114)** 사용자 판정 전에는 고치지 않는다.
- (채점 · 후보로만) 판정기에 근거 문장을 '사례의 답 문장 가운데 해당하는 것 모두'로 고르게 해 근거 선택의 흔들림을 줄이는 안(§113 F 의 ④). 지시문 수정이라 적용하면 다시 재야 한다.
- 신뢰형성의 새 물음은 시뮬(p313o)에서 나가지 않았다 — 지정된 리더 역(_p303)의 신뢰형성 답이 "바라는 것이 무엇인지를 물었더니 …"로 경위를 이미 말한다. 새 물음이 나가는 길은 테스트와 저장 출력 재생(12/21 Lucas · Olivia · Daniel)으로만 확인했다.
- '이미 말했는가'의 판별이 느슨하다 — 한 답 안에 상대의 바람·어려움을 가리키는 말(바라는 · 부담 · 힘들어 …)과 알게 된 경위를 가리키는 말(물어 · 듣고 · 면담 …)이 함께 있으면 말한 것으로 본다. 12/21 Ella · Jessica · Michael 의 신뢰형성 답("어려운 점을 먼저 듣고 …")은 말한 것으로 보아 묻지 않는다. 이미 답한 것을 다시 묻지 않는 쪽으로 기울인 것이다.
- 정해 둔 물음은 한 문장에 물음이 둘이다(무엇이 필요하다고 보았는지 + 그것을 어떻게 알았는지 — 사용자 문안 그대로). 모델이 쓴 두 물음은 뒤의 것을 떼지만(trim_second) 이 문안은 그대로 나간다.
- 중심성의 꼬리 질문이 까닭을 묻게 된 뒤(P31-2 C-6) 그 답에 한 일이 늘지 않아 '하나만 더'가 중심성을 고른다(p313o 자기관리 t19 — 순위 3 '한 일이 하나뿐'. p311o 에서는 고르지 않았다). 그 문안 "최근에 주변이 다 흔들리는데 내 원칙을 지키려고 할 때 어떻게 행동하셨을까요?"는 어색하다.
- 유도 꼴을 고정 물음으로 바꾼 턴이 받는 말 없이 물음만 나갔다(p313o 자기관리 t16 "그 뒤에는 어떻게 하고 계세요?" — 모델이 받는 말을 비워 냈다).
- 신뢰형성 t14 의 받는 말이 끝이 깨져 "네, 이해했어요."로 바뀌었다(recv_swap broken_end). 사람관리 t25 는 한 문장에 물음이 둘에 가깝다("… 해 볼 만한 일이 있었는지, 그 뒤에 팀원과는 어떻게 이어 가셨어요?"). 자기인식 사례는 '더' 물음이 두 번 이어져 다섯 턴에 닫혔다(t11 · t12 — t12 는 까닭을 묻는 꼴 "무엇 때문에 … 열어 보게 되셨어요?").

**P31-3 줄의 판정 반영(2026-12-23 P31-4 · 상세 §115)** '하나만 더'의 대상에서 그 영역의 마지막 사례로 방금 물은 하위역량은 뺀다 — 남는 대상이 없으면 묻지 않는다. 중심성 문안 2("…내 원칙을 지키려고 할 때 어떻게 행동하셨나요?")는 지난 일을 묻는 꼴이 아니므로 '하나만 더'에 쓰지 않는다(문안 자체는 고치지 않았다). 합쇼체 코치 시뮬은 생략했다(사용자 판단 — 정해 둔 문안을 바꿔 넣는 수정이고 p311d 이후 다른 대화 변경이 없다).

**다음 묶음 후보 — 추가(2026-12-23 P31-4 에서 나온 것 · 상세 §115)** 사용자 판정 전에는 고치지 않는다.
- 마지막 사례의 하위역량을 빼면서 '하나만 더'를 묻지 않게 되는 영역이 생긴다 — 12/21 여섯 전문에 흘리면 Ella 일관리(디지털 활용 능력) · Michael 사람관리(인재육성)는 묻지 않게 되고, Daniel 사람관리는 인재육성(계획뿐 — 순위 1) 대신 의사소통(한 일이 하나뿐 — 순위 3)을 묻는다. 계획만 들은 마지막 사례에 '다른 때의 일'을 한 번 더 청하던 길이 없어진 것이다.
- '방금 들려주신 일 말고'(앞 절 recent)는 이제 나갈 길이 없다 — 마지막 사례의 하위역량을 고르지 않으므로. 코드(final_lead_kind · final_lead)는 그대로 두었다.
- 조건 꼴 문안 넷("…하신 적이 최근에 있었다면 어떤 일이었나요?" — 비전 문안 2 · 혁신적 사고 문안 2 · 의사소통 문안 3 · 업무분장 문안 1)은 지난 일을 묻는 꼴이라 그대로 쓴다. '하나만 더'의 앞 절이 붙으면 "앞에서 들려주신 일 말고, … 있었다면 어떤 일이었을까요?"가 된다.
- P31-4 B 는 대화 쪽 수정이다 — push 전 2코치 회귀 점검(해요체 + 합쇼체)을 할지는 사용자가 정한다(이번 지시는 비용 0 · 저장 출력 확인).

## §28. P12 — 11/13 운영 Michael 세션(CNC-CLAUDE) 검토 반영 (2026-11-13)

프롬프트 수정 위주, 검사 추가는 둘(8-w4b 한 단계에 합침, 재생성은 합쳐 1회).

1. **질문이 스스로 서게** 턴 형식 지시문: 질문 문장 안에 리더가 직전 답에서 쓴 낱말(사람·일·때)을 넣는다 — 질문 앞 평서문에 기대지 않는다.
   검사(8-w4b ①): 질문 문장에 리더 답과 겹치는 내용 낱말이 하나도 없으면 다시 쓰기 1회(`turn_checks.question_overlap`, 지시어는 보지 않는다).
   직전 답과 겹치지 않아도 이 사례의 앞선 답과 겹치면 통과로 본다(기록 `q_overlap_src` = prev|case). 못 고치면 그대로 내보낸다.
   기본 질문의 머리(`'○○'와 관련해`, `말씀하신 '○○' 건에서`)는 삭제 — 머리 없이 질문만.
2. **한 장면을 쪼개 캐묻지 않기** 같은 것(슬롯)을 채우려는 질문은 사례당 2회(`SLOT_ASK_MAX`, 사례의 `slot_asks`·`ask_slot`). 두 번 물어도 안 나오면 다음 것으로,
   남은 것을 모두 두 번씩 물었으면 닫는다. 결과를 두 번 물어도 안 나오면 '다시 한다면'으로 넘어간다. 지시문: 아직 듣지 못한 것(결과·기준·다시 한다면)으로 나아간다,
   이미 들은 대화를 거슬러 올라가며 되묻지 않는다.
3. **턴 배분** 아직 묻지 않은 칸의 예약 1턴 → 2턴(`RESERVE_PER_UNASKED`). 칸이 7개 이상인 영역(사람관리)은 사례당 리더 턴 최대 8 → 6(`episode_turn_max`).
   훑는 질문에서 사례가 나오면 꼬리 질문 1회는 한다(`sweep_followup_allowed` — 여섯 가지가 다 나왔거나 남은 칸의 여는 질문을 못 내게 될 때만 생략).
4. **입버릇** 이번 영역에서 두 번 이상 쓴 청하는 꼴의 끝맺음을 사례 카드에 넘긴다(`request_ending_key`·`ending_counts`). 검사(8-w4b ②): 같은 끝맺음 4회째면 다시 쓰기 1회, 실패하면 그대로.
   사전 질문(여는·훑는 질문)은 꼬리 변형 가운데 이번 영역에서 가장 덜 쓴 끝맺음을 고른다. Michael 꼬리 3종 → 5종. 치환표는 쓰지 않는다.
5. **평가·해설 말투** 금지 문구 8종 추가(걸린 문장만 삭제). 전환 영역 정의 턴 지시문에 남아 있던 옛 질문 예시 4개 삭제(ALIGN 받기에 흘러든 낱말의 출처로 본다).
6. **여는 문장** 칸 설명을 문형에 끼워 넣지 않는다 — 여는 문장은 전부 질문만(사전 질문, LLM 호출 없음). `render_opener` 와 틀 4종은 쓰이지 않는다(코드 정리는 승인 뒤).
   지시문: 지금 듣는 이야기의 말만 쓴다 — 앞에서 끝난 다른 이야기를 끌어오지 않는다.
7. **말투·오독** 영역 종료 요약에 코치 말투 강제(`apply_register(strict)`), 해요체 코치는 평서문도 말투 교정 대상(합쇼체 코치는 종전대로 질문 문장만).
   라포 담당 업무 답이 조사 없는 낱말 나열이면 고정 받기 + 기대 질문(`input_anomaly.is_bare_noun_list`), 스몰톡 10자 기준에도 같은 판정을 더했다.
시뮬 도구: `--topics '조직관리,사람관리'`(시뮬 서버의 영역 순서만 바꾼다).

## §29. P12b — 다시 쓰기 줄이기 · 닫힌 사례를 다시 말한 답 (2026-11-13)

시뮬 p12(재생성 20/45턴, p50 4.2s) 판정 반영. 검사·규칙 추가 없음.

1. **다시 쓰기 삭제·완화** 질문 겹침 검사와 그 다시 쓰기 삭제(지시문은 유지). 페르소나 슬롯(응원·관찰·실행 의지 등)은 영역당 1회만 시도, 불합격이면 그 문장 없이
   (시도한 영역은 `slot_chapters` 에 적는다), 끝맺음 반복 검사는 슬롯 문장에 걸지 않는다. 훑는 질문의 둘째 평서문은 없어도 다시 쓰지 않는다 —
   지시문에서는 번호(①·②)로만 부른다. 긴 받기만 남은 턴은 다시 쓰지 않고 넘친 문장을 지운다. 남은 다시 쓰기: 받는 문장 없음(여는 턴)·ALIGN·질문 완결성·같은 끝맺음 4회째.
2. **사례당 최대 리더 턴 6** 전 영역(`EPISODE_MAX_LEADER_TURNS`). 여섯 가지가 다 찬 사례는 턴 상한·예약보다 먼저 'slots' 로 닫힌다.
3. **닫힌 사례를 다시 말한 답** 같은 사건이면 닫지 않고 한 번만 청한다 — 고정 한마디(`repeat_heard`) + "그 일 말고," + 같은 칸의 다른 사전 질문(LLM 호출 없음, 그 답은 리더 턴으로 세지 않는다).
   그 답에도 새 사건이 없으면 `repeat` 로 닫는다(원장 `repeat_subs`, 사례 없음과 구분). 그 답의 문장은 전부 원래 사례의 `addenda` 에 남긴다(묻던 칸 `sub`, 새 사실 여부 `new`).
   같은 사건 판정: 앞 이야기를 가리키는 말이 있어도 겹치는 낱말 4개 이상·30% 이상일 때만(같은 프로젝트의 다른 사건은 걸리지 않게).
   **점수 처리(확인)** 리포트 점수는 분석이 영역 전문 전체에서 근거를 찾아 매긴다(`reports._build_chapter_transcripts` → 분석). 원장의 no_case·unconfirmed 는
   분석이 근거를 못 찾은 칸의 문구 종류(`report_ledger.apply_unconfirmed_policy` 의 `kind`)를 가를 뿐, 근거가 있는 칸을 1.0 으로 덮지 않는다.
4. **문구** 금지 문구 9종 추가. 칸 이름·힌트의 '상대'·'선택지'를 옮겨 쓸 수 없는 표현으로. 범위 문장의 차례 머리('이번에는')는 떼고, 듣고 싶다는 꼴은 예고로 본다.
   요약 지시문: 결과는 리더가 말한 수치·달라진 점만, 다른 사람의 행동을 주어 없이 결과처럼 잇지 않는다.

## §30. P12c — 다시 묻기 대상 · 사례 첫 꼬리 질문 · 슬롯 문장 길이 (2026-11-14)

검사·규칙 추가 없음. 버그 수정 2, 지시문 수정 3, 금지 꼴 추가.

1. **다시 묻기 대상(버그)** 넘긴 '직전 질문'은 맞았고, 전용 호출의 지시문(P11e: '그 자리에서 누가 무슨 말을 했는지, 또는 리더가 무엇을 했는지 가운데 하나만')이
   묻는 것을 바꿨다. 지시문을 '방금 한 질문이 묻는 것을 그대로, 더 짧게 — 묻는 것을 바꾸지 않는다'로 고쳤다. 기록 키 `reask_prev`{q, is_last}.
2. **사례 첫 꼬리 질문** "그 자리에서 리더님이 직접 …" 은 LLM 출력이다(기본 질문 아님) — 리더 행동 칸의 힌트 문구를 따라 썼고, 앞의 받는 문장이 12어절 기준으로
   지워지며 질문만 남았다. 힌트를 '리더가 방금 말한 일(누가 무엇을 했을 때인지)을 질문 문장 안에 넣고 …'로 고쳤다. 기본 질문은 종전대로 질문 완결성 재생성이 실패했을 때와
   질문이 0개일 때만 쓰인다.
3. **페르소나 슬롯 평서문 12어절**(응원·관찰) — 넘으면 다시 쓰지 않고 그 문장 없이. repeat 로 닫는 턴의 받는 문장은 '사례 닫는 턴' 예외라 길이 기준 대상이 아니다(현행 유지).
4. **한 턴에 묻는 것은 하나** 지시문에만(둘 가운데 고르게 하는 꼴·두 가지를 이어 묻는 꼴 금지). 지시문의 '선택지'는 '고를 것'으로.
5. **요약 문장 틀** [리더가 한 일] + [리더가 말한 수치나 달라진 상태]. 사람이 무엇을 하게 되었는지는 결과로 쓰지 않는다(주어 검사는 넓히지 않음).
6. **금지 꼴** '정의 질문은'·'바로 이어서 드릴게요'·'그 사람이 말하거나 움직인', 묻는 말 + '군요'로 깨진 문장. ALIGN 받기 끝의 '…살펴볼게요' 문장 삭제. 범위 문장 머리 '이번 영역에서는'.

## §31. P12d — 영역 시작 턴 조립 · 고정 받기 · 분석 합치기 (2026-11-14)

생성에 맡기던 것 둘을 고정 문장으로 돌리고, 수선 하나를 지우고, 분석 합치기를 고쳤다. 검사·규칙 추가 없음.

1. **둘째 이후 영역의 시작 턴(COMPETENCY_ASK)** LLM 호출 없이 조립: [영역별 범위 문장(`CHAPTER_SCOPE_LINES`/`_FORMAL`, 코치 말투)] + [정의 질문 5종 중 하나].
   첫 영역(DIAGNOSIS_CONFIRM)은 그대로 LLM — '시작해도 되겠느냐'의 답이 거절·질문일 수 있어 그 응대를 LLM 이 쓴다(동의일 때는 LLM 범위 문장 + 고정 진입 다리 + 고정 정의 질문).
   **ALIGN 받기** LLM 1회 그대로, 다시 쓰기 3곳(인용·내부 낱말·받기 없음) 삭제. 리더의 정의 답과 겹치는 낱말이 없거나 금지 꼴로 지워져 받기가 비면
   고정 받기(`ALIGN_FIXED_RECEIVE`, 말투별 3종, 영역 순서로)로 받는다.
2. **라포 고정 받기** 3종 가운데 직전 코치 턴에 쓴 것은 뺀다(`rapport_fixed_receive`). 담당 업무 답이 낱말 나열이면 다음 질문으로 이어지는 한마디(`ROLE_FLAT`).
3. **삭제** 누구의 반응인지 없을 때 '상대분의'를 붙이던 수선.
4. **문구** 칸 이름 '반응', 힌트는 코치가 그대로 말할 수 없는 설명 꼴로(사람은 리더가 부른 이름으로). '이 사례에서'는 구절만 삭제. 요약 지시문: '그 결과' 뒤는 수치·만들어진 것·일정만.
   페르소나 평서문 길이 12 → 16어절. repeat 로 닫는 턴의 받는 문장에도 12어절 기준.
5. **분석 합치기(`outer_merge`)** 칸별 `level_gate[칸]` 과 근거 인용 맨 앞을 최종 레벨과 같은 레벨을 낸 첫 분석의 것으로(`pick_level_run`, 기록 `level_run`).
   영역 서술의 바탕 분석은 칸별 레벨이 최종값과 가장 많이 일치하는 분석(`pick_base_run`, 동률이면 첫 분석, 기록 `base_run`).
   **한계** 운영 기본값(`DEEP_JUDGE_ONLY=1`)에서는 둘째 이후 분석이 서술을 빈 문자열로 내므로 서술의 바탕은 여전히 첫 분석이다 — 서술까지 맞추려면 그 설정을 끄거나(출력 약 60% 증가)
   서술을 따로 다시 써야 한다. 기존 리포트는 건드리지 않는다(다음 분석부터).

## §32. P12e — 가장자리 경로 정리 (2026-11-14)

검사·규칙 추가 없음. 삭제 2, 판정 위치 이동 1, 지시문 수정, 조립 1.

1. **가정 질문 금지** 공통 지시문: 실제로 있었던 일만 묻는다(다시 한다면 달리할 점만 예외). 리더가 하지 못해 아쉬워한 일은 하지 않은 일 — 한 것으로 여기고 묻지 않는다.
   Olivia 의 반사실 슬롯('그렇게 하지 않으셨다면 …')은 삭제(`SLOT_KINDS`). 남은 것: Olivia '그 사람 자리에서는 어떻게 보였을지'(반응 칸이 빈 사례에서만), Michael '다시 온다면 무엇부터'.
2. **Lucas 이유 한 줄 슬롯** 대상은 리더 본인이 직전 답에서 실제로 내린 결정뿐. 없으면 렌더가 '없음'을 내고 그 턴은 슬롯 없이(`miss:no_decision`).
3. **사례 없음 재질문** LLM 호출 없이 조립(`_reframe_question`) — 그 칸의 사전 질문 문안(칸마다 2개) 가운데 직전 코치 턴과 덜 겹치는 것을 코치 말투로. 닫힌 사례의 내용은 넘기지 않는다.
   '그 일 말고,' 뒤 질문도 같은 조립. 26칸 모두 문안이 2개라, 두 문안이 이미 다 나간 칸에서는 직전 것이 아닌 쪽(앞서 나간 문안)이 다시 나간다.
4. **'같은 사건' 판정 위치** 낱말 겹침(30% 이상, `incident_candidates`)은 예비 거름으로만 쓰고, 최종 판정은 그 턴의 슬롯 판정 호출에 항목 하나(`same_as`)로 넘긴다 — 추가 호출 없음.
   스텁·판정 실패 때는 종전의 낱말 겹침 기준(`same_incident`). 기록 `same_judge`{cands, same_as}. 실 Haiku 시험 21건(실세션 9쌍 + 가리키는 말을 붙인 9쌍 + 시뮬의 다시 말한 답 3건) 모두 기대와 같은 판정.
5. **삭제** 대상 없는 질문에 직전 답의 사람을 붙이던 수선(8-w3). `attach_referent`·`question_lacks_referent`·`is_short_bare_question` 은 호출하는 곳이 없어졌다(함수는 남음).
6. **영역 종료 요약** 리더가 직접 한 일 2~3가지만. 결과·인과를 잇는 절과 다른 사람이 주어인 절은 그 절만 지운다(`close_render`).
7. **첫 영역 시작 턴** '시작할까요'의 답이 동의면 둘째 영역과 같은 조립(진입 다리 + 범위 문장 + 정의 질문, LLM 호출 없음). 그 밖의 답은 종전대로 LLM.
8. **받는 문장의 행위자** 지시문: 리더 답에 누가 한 일인지가 없으면 리더가 한 일로 단정해 높임말로 옮기지 않는다 — 평서문 없이 질문만.
시뮬 도구: `--topics` 가 첫 영역도 바꾼다(시뮬 서버의 변환표에 'General' 추가). 프로필 no_case_lead 는 성과관리용으로 주입 위치를 앞당겼다.

## §33. P13 — 11/14 운영 Lucas 세션 검토 반영: 측정 축 복구 + 6코치 회귀 (2026-11-15)

검토 요지: 꼬리 질문이 리더 본인의 말·조치를 묻지 않고 주변(가르친 사람들의 반응·장면)으로 흘러, 여는 답의 한 줄 요약만으로 칸이 채워졌다. 새 검사는 넣지 않았다 — 순서·기준·지시문·고정 문구를 고치고 수선 2개를 뺐다.

1. **꼬리 질문 우선순위** 순서는 행동 → 기준 → 결과 → 반응 → 다시 한다면(`ASK_ORDER`). 사례의 첫 꼬리 질문은 판정과 상관없이 리더 행동(`first_probe_pending`·`ask_first`).
   행동 칸의 채움 기준을 올렸다 — 구체적인 말·조치가 있어야 채움, 한 줄 요약은 반쯤(`slot_judge` 지시문 v2). 반응 질문은 사례당 1회(`SLOT_ASK_MAX_BY`)이고 팀 사람(팀원·상사·동료·협업자)만 — 가르친 사람·고객의 장면은 묻지 않는다. 상황은 따로 묻지 않고 비어 있을 때 첫 질문에 곁들인다.
2. **질문 문장 최소 요건** 질문에는 '무엇에 대해'와 '무엇을 묻는지'가 모두 들어가고 서술어로 끝난다(공통 지시문). Lucas 의 '짧게'는 받는 말·잇는 말에만 — 프로필·말투 힌트·고정 문구의 생략형 끝맺음('…은요?', '…면요?', '…만요')을 온전한 문장으로 바꿨다.
3. **속 판단 노출** 사례 카드를 코치만 보는 자료 꼴(들음/반쯤/아직/이번 질문)로 바꾸고 지난 사례 목록은 넘기지 않는다. 같은 장면 판정 결과를 생성 프롬프트에 넘기지 않는다.
   '…를/…인지 묻겠습니다·여쭙겠습니다·짚겠습니다'로 끝난 문장은 질문으로 세지 않는다(`is_announce_ask`) — 그 턴에 다른 질문이 없으면 그 문장을 지우고 그 턴에 물을 칸의 기본 질문을 붙인다(`announce_ask_cut`).
4. **깨진 문장·조각** "…정한 기준은 무엇이었군요."는 두 질문 가운데 앞 질문을 평서 꼴로 바꿔 받는 문장으로 살리던 수선의 산출이었다 — 그 수선(`question_to_statement`·`revive_question_receive`)을 삭제했고, 질문이 둘이면 손대지 않고 그대로 내보낸다(`two_q_pass`; 마지막 질문만 남기던 자르기도 함께 뺐다).
   금지 꼴에 의문사 + '군요/네요'의 붙여 쓴 꼴('무엇이었군요', '어땠군요')을 넣었고, 금지 구절을 지운 뒤 남은 조각이 온전한 문장이 아니면 함께 지운다. 서술어 없이 낱말에 '요'만 붙은 조각('…함께요', '…선택지요')은 흉터 삭제 단계가 지운다.
   실세션의 두 조각은 배포본으로 5회 재현을 시도했으나 같은 조각은 나오지 않았다(턴 구조만 재현 — 닫는 턴에서 LLM 이 받는 말 뒤에 질문을 덧쓰고 후처리가 질문만 걷어내는 흐름, Lucas 이유 슬롯이 LLM 질문을 대신하는 흐름). 배포본의 깨진 문장 판정은 두 조각을 온전한 문장으로 보았다.
5. **같은 답 재입력** 짧은 안내 1문장(`repeat_notice`, 코치마다 1개) + 방금 한 질문 그대로. '그 일 말고 다른 장면'은 닫힌 사례를 다시 말한 답에서만 쓴다.
6. **Lucas 이유 한 줄** '버리신' 꼴을 쓰지 않고, 견줄 다른 길은 리더가 직접 말한 것일 때만 넣는다(없으면 결정 하나만 묻는다).
7. **ALIGN 받기** LLM 문장은 1문장·16어절 이하·평가 낱말 없음일 때만 쓰고, 아니면 고정 받기(`align_shape_miss`).
8. **고정 문구 말투** 첫 인사·이름 확인 뒤 턴을 코치 말투별 사전 문장으로(어미 치환 없음, `time_greeting`). Lucas 는 말투 교정 대상이 아니어서 해요체 틀이 그대로 나갔었다.
9. **6코치 회귀 점검표** `tools/regression_table.py` — 꼬리 질문 수·행동 질문 수·제3자 장면 질문·질문 어절·깨진 문장·속 판단 노출·사례당 턴·말투·p50/p95·재생성·형식미해결, 사례별 '리더가 직접 한 말·조치' 발화 수, strong 근거가 여는 답에서만 나온 칸 수.
시뮬 도구: 프로필 사례의 `opening` 을 여는 답으로 그대로 낸다(LLM 없음). 프로필 `summary_team_lead.json`(요약형 팀장) — 11/14 실세션 리더 답을 여는 답과 꼬리 답 재료로 썼고, 실세션에서 묻지 않은 4칸은 같은 말투로 지었다(`_src` 에 표시).

## §34. P13b — 첫 꼬리 질문 전용 지시 · 질문 문장 하나 · ALIGN 고정 받기 · 마지막 영역 요약 (2026-11-15)

시뮬 p13_1(Lucas × 요약형 팀장) 판정 반영. 검사 추가 없음 — 프롬프트 구조 1, 자르기 1, 호출 삭제 2, 문구.

1. **첫 꼬리 질문 = 리더 행동** 사례의 첫 꼬리 질문 턴은 전용 카드·가이드·형식 규칙을 쓴다(`FIRST_PROBE_HEADER`·`FIRST_PROBE_GUIDE`·`first_probe_format_rules`).
   들은 것·남은 것 목록을 주지 않고 '리더가 방금 말한 일에서 본인이 직접 한 말이나 조치' 하나만 준다. 공통 규칙에서 까닭·결과 쪽으로 끄는 두 줄을 바꿔 끼운다.
   종전: 방향을 힌트 한 줄로 넘겼고 9건 중 4건이 기준·결과·반응을 먼저 물었다. 꼬리 질문이 하나뿐인 훑는 질문(SWEEP_FOLLOWUP)도 같은 지시. 페르소나 문장은 이 턴에 쓰지 않는다.
   상황(때·사람)이 비어 있을 때 곁들이는 지시는 둘째 꼬리 질문으로 옮겼다. 리더가 떠오르지 않는다·옮기기 어렵다고 답하면 방금 향한 칸은 더 묻지 않는다(`is_no_recall_text`·`exhaust_slot`, 기록 `no_recall_skip`).
2. **질문 문장이 둘 이상이면 첫 문장만** 문장 단위로만 자른다(`keep_first_question`, 기록 `first_q_kept`). 한 문장 안의 두 물음은 손대지 않는다. '마지막 질문만 남기기'·평서 꼴로 살리기는 되살리지 않는다.
3. **문구** 금지 꼴에 '분명하네요'·'짚어 주셨네요'·'판단의 근거를'(그 문장만 삭제). 기준 칸 지시문에서 '판단의 근거'를 뺐다. 사람은 리더가 쓴 말로만 쓴다(지시문).
   여는 질문은 사전 문안의 낱말을 빼거나 바꾸지 않고 끝맺음만 말투에 맞춘다 — Lucas 의 문두 때·'리더님은'·'직접'·'같이'·'한번' 떼기와 '무엇을→뭘', '어떤→무슨', '하셨나요→대응하셨나요', Jessica·Olivia 의 문두 '혹시·한번' 떼기를 삭제.
   그 결과 사전 문안이 이미 '~나요?'로 끝나는 3문장은 Ella 와 Lucas 가 같은 문장이다. 점검표의 조각 판정에서 고정 다리 문장은 제외.
4. **ALIGN** 영역 시작의 받는 말은 LLM 을 부르지 않고 고정 받기(말투별 3종)만 쓴다. LLM 받기에 걸던 검사(빈 응답 폴백·인용 가드·내부 어휘·모양)는 함께 삭제.
5. **받는 문장** 사례를 닫고 훑는 질문을 여는 턴(SWEEP_ANCHOR)은 받는 문장이 없어도 정상(재생성·형식미해결 대상 아님).
   아직 받는 문장을 요구하는 곳: ① 사례를 닫고 다음 사례를 여는 턴(EPISODE_OPEN)의 형식 검사(다시 쓰기 1회 → 구절 인용 받기) ② 여는 턴에 받는 문장이 하나도 없을 때의 구절 인용 받기(세션 2회까지) ③ 페르소나 문장은 받는 문장이 있는 턴에만 넣는다.
6. **마지막 영역** 다른 영역과 같은 요약(리더가 한 일 2~3가지) 뒤에 종료 문구. 마지막 답만 받던 호출은 뺐다.
시뮬 도구: 시뮬 리더는 사례의 재료를 모두 받고 질문이 묻는 것에 해당하는 재료로만 답한다(없으면 '그 부분은 따로 기억나는 게 없습니다.'). 시뮬 리더 쪽 호출의 토큰을 따로 적는다 — 결과 파일의 cost_usd 는 서버(코치) 쪽 호출만 센다.

## §35. P13c — 첫 꼬리 질문 확인·대체 · 받는 문장 요구 제거 (2026-11-15)

시뮬 p13b(Daniel × 요약형 팀장) 판정 반영 — 전용 지시가 9턴 모두 들어갔는데도 4건이 때·장면·반응을 물었다.

1. **첫 꼬리 질문** 지시문에서 괄호 설명('누가 무엇을 했을 때인지')을 빼고 '리더가 방금 말한 일의 낱말 하나를 넣는다'로만. 이 턴에 묻지 않는 것에 때·자리·장면, 다른 사람의 반응, 판단 기준, 결과를 적었다.
   첫 꼬리 턴에는 코치 프로필의 탐침 선호 문구를 넣지 않는다(`persona_guide_block(with_preference=False)`, 여섯 코치 모두).
   **확인(결정론, `first_probe_question_ok`)** 질문 문장에서 앞에 놓인 때·배경 절을 뗀 '묻는 자리'가 (가) 리더의 말·행동을 묻는 표지를 하나 이상 갖고 (나) 때·장면·반응·판단 기준·결과를 묻는 표지가 없으면 합격.
   표지 목록은 `FIRST_PROBE_ACTION_MARKS`·`FIRST_PROBE_OFF_MARKS`. (나)의 판단 기준·결과 표지는 '이 턴에 묻지 않는 것'에 맞춰 넣었다.
   **대체** 불합격이면 다시 쓰지 않고 말투별 대체 문장(`FIRST_PROBE_FALLBACK`, 코치마다 3종, 세션에서 쓴 횟수로 돌린다)으로 질문을 바꾼다. 리더 답의 낱말은 끼워 넣지 않는다. SWEEP_FOLLOWUP 도 같다. 기록 `first_probe`: llm | fallback, `first_probe_why`.
   지시문에 쓴 '반응'·'장면' 등은 가드 사전(문장 삭제에 쓰는 낱말 17개)에 들어 있지 않다. `GUARD_KEEP` 은 누설 낱말로 **남기는** 목록이라 여기에 넣으면 반대로 그 낱말이 든 문장이 지워진다 — 넣지 않고, 가드 사전에 없음을 테스트로 고정했다.
2. **받는 문장 요구 제거** 사례를 닫고 다음 사례를 여는 턴의 받는 문장 검사·다시 쓰기 삭제. 여는 턴에 받는 문장이 없을 때 붙이던 인용 받기("'…'는 말씀이셨군요") 삭제 — 여는 문장만 나간다.
   페르소나 문장은 받는 문장 유무와 무관하게 조건이 맞으면 넣는다(첫 꼬리 턴 제외). 받는 문장을 요구하는 곳은 이제 없다.
3. **문구** 금지 꼴에 '분명하게 드러나는군요/드러나네요', '…로 보이는군요/보이네요'. 지시문: 받는 말은 리더가 쓴 낱말로만(리더가 하지 않은 말·평가·짐작을 보태지 않는다), 다른 사람의 속을 리더에게 짐작하게 하는 질문 금지.

## §36. P13d — 끝맺음 반복 다시 쓰기 삭제 · 첫 꼬리 질문 전용 호출 · 받는 말 허용 목록 (2026-11-15)

시뮬 p13c(Daniel × 요약형 팀장) 판정 반영 — 첫 꼬리 질문은 8/9 였지만 p50 4.6초·재생성 11턴(끝맺음 반복 10)으로 자동 진행 조건에 못 미쳤다.

1. **끝맺음 반복 다시 쓰기 삭제** "같은 청하는 끝맺음 4회째면 다시 쓰기"(8-w4b)와 상수 `QUESTION_ENDING_MAX` 삭제. 이번 영역에서 이미 쓴 끝맺음을 사례 카드에 넘기는 것은 그대로.
   입버릇이 되살아나는지는 점검표의 '끝맺음별 사용 횟수(영역별 최다)'로 본다(`tools/regression_table.py`).
2. **첫 꼬리 질문을 전용 호출로** 사례의 첫 꼬리 턴(SWEEP_FOLLOWUP 포함)은 본 호출을 부르지 않고 `first_probe_render.render_first_probe` 1회로 질문 한 문장을 만든다(다시 묻기 전용 호출과 같은 구조).
   넘기는 것: 리더의 직전 답, 코치 말투 한 줄, 이번 영역에서 쓴 끝맺음. 넘기지 않는 것: 칸 상태, 방향 힌트, 코치 프로필(이름 포함), 탐침 선호, 영역 정의.
   받는 말은 이 턴에 만들지 않는다. 표지 확인은 유지하고 (나)에 '시점'·'어떤 생각'·'어떤 마음'을 더했다. 떨어지거나 질문을 못 쓰면 다시 쓰지 않고 대체 문장.
   대체 문장은 말투별 3종 → 6종, 시작 낱말과 끝맺음이 서로 겹치지 않는다('그 일에서'로 시작하는 것은 하나). 이 턴에는 다른 검사·재생성이 끼어들지 않고(no_regen) 끝에서 문장을 다시 놓는다.
   기록 `first_probe`: llm | fallback, `first_probe_why`, `first_probe_s`(전용 호출 시간), `first_probe_cut`(떨어진 LLM 질문). 종전 8-q2 단계는 하는 일이 없다.
   본 호출용 첫 꼬리 카드(`FIRST_PROBE_HEADER`·`FIRST_PROBE_GUIDE`)는 코드에 남아 있지만 이 턴에 본 호출을 부르지 않으므로 쓰이지 않는다(삭제는 승인 뒤).
3. **받는 말: 금지 목록 → 허용 목록** 탐침 턴·여는 턴의 받는 말은 ① 끝맺음이 되짚는 꼴 ② 리더 직전 답과 겹치는 내용 낱말 2개 이상 ③ 12어절 이하일 때만 남긴다(`turn_checks.receive_allowed`, 8-wa).
   아니면 그 문장만 지운다(다시 쓰지 않는다). 끝맺음 목록 `RECEIVE_ALLOWED_ENDINGS`: 공통 '…셨군요/셨네요', '…말씀이(시)군요/네요', '…거군요/거네요/거죠(것이군요·것이네요·것이죠)'; 합쇼체 코치만 '…셨습니다', '…말씀이십니다'.
   대상이 아닌 것: 시스템이 붙이는 문장, 훑는 질문 턴의 '아까'로 시작하는 잇는 문장, 영역 종료 요약, 영역 시작의 고정 받기, 다시 묻기의 사과 문장. 기록 `recv_allow`: [[사유, 문장], …].
   지시문에는 어미만 적었다(따옴표로 묶은 문장 꼴은 그대로 베낀다). 종전 금지 꼴 단계는 그대로 두었고, 이 전환으로 쓸모없어진 항목은 보고만 했다(삭제는 승인 뒤).
4. **질문 인식** 청하는 꼴('…옮겨 주십시오', '…풀어 주세요', '…짚어 주세요' 등)도 질문 문장으로 센다(`_INDIRECT_Q_RE`). 한 턴에 물음과 청함이 함께 있으면 '질문 문장이 둘이면 첫 문장만'이 뒤 문장을 지운다.


## §37. 운영 메모 — 파일럿 시작 전 점검 목록 (2026-11-15)

1. **API 키 만료일 확인** Anthropic 콘솔에서 운영(Render 환경 변수)과 로컬 `.env` 에 넣은 키의 만료일을 본다. 만료일이 진단 기간 안에 들면 시작 전에 새 키로 바꾼다.
   키를 바꿀 때는 Render 와 로컬 `.env` 4곳(`python_new/.env`, `new_diagnosis_api/.env`, `.fm_work/wt_main/.env`, `.fm_work/wt_hotfix/.env`)을 함께 바꾼다.
   바꾼 뒤에는 과금 없는 토큰 세기 호출(`/v1/messages/count_tokens`)로 확인한다 — 만료된 키는 이 호출에도 401 `authentication_error` 를 돌려준다. 키 값은 출력하지 않는다.
   배경: 2026-11-15 P13d 시뮬이 첫 호출부터 401 로 멈췄다. 생성 30일 만료로 만든 키 2개가 11/12·11/15 에 만료된 것이었고 유출이 아니었다(두 리포 git 기록·작업 자료 검색에서 키 흔적 없음).

## §38. P13e — 첫 꼬리 질문의 각도 넷 · '같은 장면' 기준 · 반응 질문 1회 · 문장 마무리 · 높임 방향 (2026-11-15)

6코치 시뮬 p13d 판정 반영 — 첫 꼬리 질문 57개가 모두 리더 행동을 물었지만 44개가 '직접 어떤 말(씀)을 …' 한 뼈대였고, 말하지 않은 상대('교육생들에게')를 넣은 것이 4건이었다.

1. **첫 꼬리 질문의 각도 넷** 그때 한 말(said) / 직접 취한 조치(did) / 일을 진행한 순서(order) / 그 전에 준비하거나 확인한 것(prep).
   리더 답에 이미 나온 각도(낱말 기준)와 이번 세션에서 직전에 쓴 각도를 빼고, 남은 것 가운데 세션에서 가장 적게 쓴 각도를 코드가 고른다(`turn_checks.pick_first_probe_angle`).
   전용 호출에는 고른 각도 하나만 넘긴다. 지시에 더한 것: 질문에 넣는 사람은 리더가 방금 말한 사람만, 그렇다·아니다로 답하게 되는 꼴 금지, 높임은 리더에게만, 온전한 문장.
   확인(`first_probe_question_ok`): (가)에 조치·순서·준비 표지를 더했고, 의문사도 청하는 말도 없는 질문(closed)과 맺지 않은 문장(unfinished)은 대체 문장으로 바꾼다.
   대체 문장은 말투별 6종을 (각도, 문장)으로 다시 썼다(said 1 · did 1 · order 2 · prep 2) — 고른 각도와 같은 각도의 문장을 쓴다. 기록 `first_probe_angle`, 세션 원장 `first_probe_angles`.
2. **'같은 장면' 판정 기준** 슬롯 판정 호출의 same_as 항목 — '같은 때·같은 사람·같은 일'에서 '리더의 결정·행동이 닫힌 이야기와 같은가'로 바꿨다.
   같은 프로젝트·같은 시기라도 새로운 결정이나 행동이 있으면 다른 장면, 애매하면 다른 장면(끊는 쪽보다 듣는 쪽).
3. **다른 사람의 반응 질문** 직전 코치 질문이 반응을 물었으면 사례에 적는다(`reaction_asked`). 적힌 뒤에는 방향 후보에서 반응 칸이 빠지고 사례 카드에 '이미 물었다'는 한 줄이 들어간다.
   Olivia 의 '그 사람 자리' 슬롯은 삭제(다른 사람의 속을 짐작하게 하는 질문) — Olivia 는 슬롯 없음. 탐침 선호 문구는 '리더가 실제로 견준 대목이 있을 때만 고른 쪽·버린 쪽'.
4. **문장 마무리** `turn_checks.finish_sentence_marks` — '…궁금해요?'·'…궁금합니다?'의 물음표를 마침표로, 묻는 어미로 끝나는데 끝 부호가 없으면 물음표. 뜻은 바꾸지 않는다. 기록 `mark_fix`.
   p13d Ella 의 조각 받는 말('부분은 다음 차수 전에 …')은 본 호출 원문이 그렇게 시작했다(후처리 산출이 아니다).
5. **높임 방향** 형식 규칙에 한 줄 — 높임은 리더에게만. 검사는 넣지 않았다.
6. **정리** 본 호출용 첫 꼬리 카드(지시 줄·전용 가이드·전용 형식 규칙)를 삭제했다 — 그 턴은 본 호출을 부르지 않는다. 카드는 머리 한 줄만 남는다.
   금지 꼴 목록은 손대지 않았다 — 같은 함수(`receive_ban_reason`)와 길이 상한이 허용 목록 대상이 아닌 문장(훑는 질문 턴의 잇는 문장, 다시 말한 사례 턴)에도 쓰여 지우면 동작이 바뀐다.

## §39. P13f — 첫 꼬리 질문의 상대 확인 · 각도 셋 · 표지 오탐 · 매핑과 받는 말 동시 실행 · 반응 질문 보강 (2026-11-15)

확인 시뮬 p13e(Olivia·Lucas) 판정 반영.

1. **상대 확인** 첫 꼬리 질문에 '○○에게/○○들에게/○○께/○○한테'가 있으면 ○○은 리더가 직전 답에서 말을 건넨 상대로 말한 사람이어야 한다
   (직전 답에 '○○에게/께/한테/와/과/들과' 또는 '○○을/를 불러/만나'). 아니면 대체 문장(`first_probe_addressee_miss`, 사유 `who:<○○>`). 지시문의 '말하지 않은 상대를 넣지 않는다'는 유지.
   대체 문장에서 '상대에게'를 뺐다.
2. **각도 셋** 준비·확인 각도 삭제(두 코치 모두 '준비한 것이 없다'는 답). 한 말 / 직접 취한 조치 / 진행한 순서, 대체 문장은 각도마다 둘.
   고른 각도와 다른 것을 물어도 확인에서 합격이면 그대로 둔다. 지시문에 '같은 것을 두 번 겹쳐 묻지 않는다'를 더했다.
3. **표지 오탐** (나) 표지가 리더 직전 답에 그대로 있는 낱말 하나일 때는 표지로 보지 않는다('중간 점검 시점'). 의문사가 붙은 표지('어떤 반응')는 그대로 본다.
   (가)에 '어떤 방식으로', '어떻게 … 찾으셨/찾아가셨/풀어 가셨'을 더했다.
4. **매핑과 받는 말 동시 실행** 사례를 닫는 턴은 슬롯 판정 → 매핑 → 본 호출이 차례로 돌았다. 받는 말은 매핑 결과가 필요 없어 매핑과 함께 돌린다(`close_receive_render.map_and_receive`).
   받는 말은 전용 호출이 리더의 직전 답만 보고 한 문장을 쓴다 — 본 호출의 지시문은 다음 질문(매핑 뒤에 정해진다)을 담고 있어 그대로는 미리 부를 수 없다.
   다음 질문 선택은 매핑 뒤 종전대로. 받아 둔 문장은 그 턴이 다음 사례를 여는 턴(EPISODE_OPEN·SWEEP_ANCHOR)일 때만 쓰고, 뒤 단계(허용 목록 등)를 그대로 거친다.
   매핑이 실패하면 종전과 같이 예외가 올라가고, 받는 말만 실패하면 종전처럼 본 호출을 부른다. 훑는 질문 턴의 '아까'로 시작하는 잇는 문장은 이 경로에서 쓰지 않는다.
   기록 `pre_recv`: used | llm | stub | miss:<사유>, `close_par_s`.
5. **반응 질문 보강** '반응'이라는 낱말 없이 다른 사람의 말·답을 묻는 질문도 반응 질문으로 적는다(주어가 리더가 아닌 사람 + 말·답·태도를 묻는 꼴). 사례당 1회 상한에 든다.
6. **금지 꼴 목록** 지우지 않고 범위도 넓히지 않는다 — 허용 목록 대상이 아닌 문장에는 금지 꼴 검사를 그대로 둔다.

### 다음 묶음 후보 — 추가(2026-11-15 P13f 검토자 지정, 지시 전 구현 금지)
- 남은 받는 말의 끝맺음이 '…셨군요'에 몰림(p13e 26개 중 22개).
- 한 문장 안에 물음이 둘(Lucas 3 · Olivia 1), Olivia 끝맺음 '들려주시겠어요' 한 영역 7회.
- 점검표 도구의 '직접 한 말·조치' 집계 누락, 시뮬 리더의 되묻는 답.

## §40. P13g — 상대 어절만 지우기 · 한 번 더 쓰기 · 문장 끝 수선 · 짧은 질문 앞 받는 말 (2026-11-15)

확인 시뮬 p13f(Ella·Daniel) 판정 반영 — 상대 확인이 멀쩡한 질문까지 떨어뜨려 대체 문장이 4/9·4/10 이었다.

1. **상대 확인: 교체 대신 부분 삭제** 첫 꼬리 질문의 '○○에게/들에게/께/한테'가 걸리면 그 어절(앞의 지시어·'○○의'·조사 없는 앞 명사 포함)만 지우고 나머지 질문을 그대로 쓴다(`first_probe_addressee_fix`).
   통과 기준: ○○이 리더 직전 답에 사람으로 나오면 합격(주어로만 나와도). 다만 말을 건넨 상대로 나오지 않았고 ○○이 제3자 목록(`THIRD_PARTY_WORDS` — 교육생·수강생·참가자·참석자·학습자·고객사·고객·수료생·신입사원·학생,
   점검표 도구의 목록과 같다)에 있으면 지운다. 답에 없는 사람도 지운다. '그분께'·'그들에게'는 질문에서 바로 앞에 나온 사람 낱말로 판단한다.
   지운 자리 앞에 꾸미는 절이 남으면 온전하지 않은 것으로 보고 한 번 더 쓴다. 받는 말 전용 호출·본 호출에는 적용하지 않는다. 기록 `first_probe_who`.
2. **한 번 더 쓰기** 확인에서 떨어지면 사유를 한 줄로 넘겨 전용 호출을 한 번 더 한다. 두 번째도 떨어질 때만 대체 문장. 기록 `first_probe`: llm | llm_retry | fallback.
   불합격 사유 추가: 혼잣말·지시문 낱말이 섞였거나 문장이 둘 이상(meta), 코치 자신이 주어인 동사에 묻는 어미(self_verb — '…여쭙고 싶습니까?').
   전용 호출은 이제 첫 문장만 골라내지 않고 쓴 글 전체를 돌려준다(둘 이상이면 확인에서 떨어진다).
3. **문장 끝 수선** 청하는 꼴('…주십시오', '…주세요')에 붙은 물음표는 마침표로. 끝 부호가 없을 때 물음표를 붙이는 것은 묻는 어미에만. '…여쭙겠습니다: ' 같은 쌍점 머리말은 쌍점까지 지운다.
4. **짧은 질문에 맥락 남기기** 본 호출 턴에서 받는 말이 길이만으로 떨어지고 남는 질문이 8어절 미만이면 그 받는 말을 남긴다(20어절까지, 끝맺음·겹침 조건은 그대로). 기록 `recv_keep_long`.
   대체 문장은 세션에서 같은 문장을 한 번만 쓴다(`first_probe_fallback_pick`, 원장 `first_probe_fb_used`).
5. **받아 둔 받는 말에는 입버릇 재생성을 걸지 않는다** 걸리면 그 받는 말만 버린다(tail_fix 3).

### 다음 묶음 후보 — 추가(2026-11-15 P13g 검토자 지정, 지시 전 구현 금지)
- 한 사례에서 다른 사람의 반응을 두 번 물음(p13f Daniel 2건) — 카드 한 줄로는 막지 못한다.
- 한 문장 안에 물음이 둘, 받는 말 끝맺음 쏠림, 린트 영역 시작 검사('…있으신지요?').


## §41. P13 묶음을 닫으며 — 회귀 점검을 한 명령으로 (2026-11-15)

`tools/regression_check.py TAG [--coaches 1,4] [--no-run]` — 코치 × 요약형 팀장 × 조직관리 + 사람관리 시뮬을 한 명씩 차례로 돌리고 점검표·린트·전문을 뽑은 뒤 조건을 판정한다
(p50 ≤ 4.0초 · p95 ≤ 8.0초 · 재생성 턴 ≤ 8 · 형식미해결 0 · 깨진 문장 0 · 첫 꼬리 fallback ≤ 1 · 8어절 미만 질문 ≤ 2). 하나라도 넘으면 종료 코드 1.
'첫 꼬리 질문이 리더 본인의 말·조치를 물었는가'는 사람이 읽어 판정한다(요약 파일에 문장 목록). 비용은 코치 한 명에 약 $0.055, 6코치에 약 $0.33.
대화 쪽(프롬프트·후처리·사례 진행) 수정은 push 전에 이 점검을 최소 2코치로 통과시킨다(CLAUDE.md '대화 쪽 회귀 점검 규칙').
P13~P13g 의 기준값(2026-11-15): p13d 6코치 p95 6.6~8.5초 → p13g Ella 5.1 · Daniel 5.2초, 첫 꼬리 fallback 0, 닫는 턴 평균 7.0 → 4.6초.

## §42. P14 — 11/16 운영 Lucas 세션 검토 반영: 받는 말 복원 + 구체화 질문 (2026-11-16)

11/16 운영 Lucas(CNC-CLAUDE, 조직관리·성과관리): 받는 말이 없는 턴이 절반이었고, 리더의 두루뭉술한 답을 그대로 지나갔다.

1. **받는 말 전용 호출을 모든 본론 턴으로** `receive_render.render_receive` — 탐침·첫 꼬리·훑는 질문 턴 모두 받는 말은 전용 호출 1회가 쓴다. 슬롯 판정 호출과 `asyncio.gather` 로 동시에 돈다
   (리더의 직전 답만 있으면 된다). 본 호출·첫 꼬리 전용 호출은 질문만 쓴다(형식 규칙 '질문 문장만 쓴다'). 받는 말은 끝에서 질문 앞에 붙이고, 사례를 닫는 턴은 시스템 질문 앞에 놓는다(본 호출 없음).
   지시: 답에서 가장 구체적인 대목 하나만, 리더가 쓴 낱말로만, 평가·짐작·감상·칭찬 없이, 누가 한 일인지 불분명하면 '-다는 말씀이네요' 꼴. 직전 두 번의 끝맺음을 넘겨 다른 꼴을 쓰게 한다.
   확인(`check_receive`): 허용 끝맺음(넓힘 — '…셨지요/셨죠', '…말씀이지요' 추가) · 12어절 · 겹치는 내용 낱말 2개 · 금지 꼴 아님 · 직전 두 번과 같은 끝맺음 아님. 떨어지면 사유를 넘겨 한 번 더, 그래도 안 되면 받는 말 없이.
   받을 내용이 없는 답(내용 낱말 둘 미만·떠오르지 않는다는 짧은 답·바로 앞 답과 같은 답)에는 부르지 않는다. 사례를 닫을 때는 매핑만 돈다(P13f 의 매핑+받는 말 동시 실행은 이 구조로 바뀜).
   호칭은 '리더님' — 출력의 '리더께서'·'리더가'는 '리더님께서'·'리더님이'로 바꾼다(`fix_leader_address`). 기록 `pre_recv`·`pre_recv_mode`·`judge_par_s`·`recv_out`.
2. **구체화 질문** 슬롯 판정 호출에 `specific`(리더의 마지막 답에 숫자·구체 시점·한 말의 인용·산출물이나 장면이 있는가) 항목을 더했다(추가 호출 없음).
   행동이나 결과를 물은 뒤의 답이 `specific=false` 면 다음 질문 하나를 그 답을 구체로 만드는 데 쓴다(사례 카드의 '이번 질문' 줄을 바꾼다). 사례당 1회·영역당 3회, 떠오르지 않는다는 답 뒤에는 묻지 않는다. 턴 예산은 그대로.
   원장: 사례의 `specificity_probe` = {turn, slot, after_specific}. 턴 기록 `specific`·`specify`.
3. **라포·영역 정의의 받는 말** 리더가 되물은 말('그게 왜 궁금함?')에는 한 문장으로 답하고 다음 질문으로 넘어간다(`rapport_counter_reply`, 호출 없음) — 라포 단계에는 되묻기를 받는 처리가 없어 10자 이하 답으로 보고 '네.'로 받았다.
   짧은 답·낱말 나열 답은 전용 호출 1회(kind smalltalk·role) — 받는 말의 내용 낱말이 모두 리더 답에 있어야 하고, 수를 우리말로 풀어 쓴 꼴('네 분')은 리더 답에 그대로 있을 때만. 아니면 종전의 고정 받기.
   영역 정의 답(ALIGN)은 전용 호출 1회(kind align — 겹치는 내용 낱말 3개·16어절·허용 끝맺음). 아니면 고정 받기. 기록 `rapport_recv`·`align_recv`.
4. **질문 문구** 방향·칸 이름이 그대로 나온 꼴('결과 쪽'·'근거 쪽'·'반응 쪽'·'행동 쪽')을 상태 누설 꼴에 더했다. 첫 꼬리 확인의 불합격 사유에 wonder('…궁금하네요.', '…여쭤봐도 될까요?')와
   no_honorific(리더 높임이 하나도 없음)을 더했다(한 번 더 쓴다). 한 문장에 두 가지를 묻는 꼴은 지시문만 강화했다(자르지 않는다).
5. **회귀 점검 조건 추가** `tools/regression_check.py` — 받는 말 없는 본론 턴 ≤ 20% · 받는 말 끝맺음 한 가지 ≤ 50% · 구체화 질문이 2회 이상인 사례 0.
   시뮬 프로필 '요약형 팀장'의 라포 답 넷을 11/16 실세션 문장으로 바꿨다(나른하네 / 그게 왜 궁금함? / 교육팀장 4명 팀원 교육기획 / 없음).

## §43. P14b — 한 턴에 리더 말을 되짚는 것은 한 번 · 구체화 전용 호출 (2026-11-16)

회귀 점검 p14(Lucas·Ella) 판정 반영 — 받는 말과 같은 턴 질문의 앞 절이 같은 내용을 되풀이했고, 본 호출이 '질문만' 지시를 어기고 받는 말을 쓴 턴이 8·11건이었다.

1. **받는 말은 전용 호출 것만** 본 호출이 쓴 평서문은 끝에서 지운다(슬롯 문장·고정 문장은 둔다). 받아 둔 받는 말을 붙일지는 질문이 나온 뒤 정한다(`turn_checks.receive_attach_rule`):
   A 질문이 리더 직전 답의 내용을 담은 앞 절로 시작(앞 절과 리더 답의 내용 낱말 2개 이상 겹침) → 붙이지 않음 · B 질문이 10어절 미만이거나 '그/이/그때/그렇게'로 시작 → 붙임 ·
   C 사례를 닫고 다음으로 넘어가는 턴 → 붙임 · D 그 밖 — 직전 코치 턴에 받는 말이 나갔으면 붙이지 않고(D-) 아니면 붙임(D+). 기록 `recv_rule`·`main_stmt_cut`.
2. **받는 말 전용 호출 지시** 9어절 이내, 리더 답에서 가장 구체적인 낱말 하나만. 본론 받는 말은 다시 쓰지 않는다(확인에서 떨어지면 받는 말 없이 — 지연).
   '…다는 말씀이네요/이군요' 꼴은 세션 받는 말의 1/3 이하(넘으면 그 턴에는 쓰지 않게 하고, 쓰면 탈락). 리더가 아닌 사람(팀원·강사·교육생·직원·담당자·구성원)이 주어인 절의 높임은 탈락.
   '말씀' 두 번은 탈락, 인용꼴 문장 머리의 '리더님,/리더님이/리더님께서'는 뗀다. 모른다·기억나지 않는다는 답은 되받지 않는다.
3. **구체화 질문을 전용 호출로** `specify_render.render_specify` — 넘기는 것은 리더 직전 답·대상(행동/결과)·말투·쓴 끝맺음. 두루뭉술한 대목 하나를 집어 숫자·횟수·기간이나 실제 장면 하나를 청한다.
   확인(`specify_question_ok`): 구체화 표지(`SPECIFY_MARKS`)가 있고 반응·이유·기준 표지가 묻는 자리에 없을 것. 떨어지면 한 번 더, 그래도 안 되면 본 호출이 사례 카드의 구체화 지시로 쓴다.
   구체화 질문 뒤 답의 구체 표지는 판정 직후 사례에 적어, 그 턴에 사례가 닫혀도 원장에 남는다.
4. **라포 낱말 나열 답** LLM 받기를 쓰지 않는다 — '{리더 답}, 알겠습니다.'(해요체 코치는 '알겠어요.')로 조립한다(`role_echo_receive`, 40자 이내).
5. **한 문장 두 물음** 본 호출 지시문 맨 끝에 '묻는 것은 하나다. 쉼표로 두 번째 물음을 잇지 않는다'를 두고, 걸리면 사유를 넘겨 본 호출을 한 번 다시 부른다(재생성 예산 안에서). 자르지 않는다.
6. **회귀 점검 조건** p50 ≤ 3.8초 · 받는 말 있는 본론 턴 40~75% · 받는 말 평균 9어절 이하 · 12어절 초과 0 · 받는 말과 질문 앞 절 겹침 0(낱말 겹침 60% 이상) · 끝맺음 최다 ≤ 40% ·
   8어절 미만 질문 중 받는 말 없는 것 ≤ 1. 나머지는 종전대로.


## §44. P14c — 받는 말 끝맺음·연속 상한·제3자 높임·누설 검사, 빈 여는 턴 수정 (2026-11-17)

회귀 점검 p14b(Lucas·Ella) 판정 반영 — 13항목 가운데 끝맺음 쏠림('…셨군요' 53%·43%)만 미달이었다.

1. **끝맺음** '직전 두 번과 다른 꼴' → '이번 세션에서 가장 많이 쓴 꼴은 쓰지 않는다'(동률이면 가장 최근 것, `most_used_receive_ending`). 지시문에 쓰지 말 꼴을 한 줄로 넘기고, 그래도 쓰면 탈락.
2. **연속 상한** 받는 말이 3턴 이어졌으면 4턴째는 붙이지 않는다(`receive_streak`, 규칙 기록 cap). 사례를 닫는 턴은 예외.
3. **제3자 높임** 주어가 제3자 목록(팀원·강사·교육생·직원·담당자·구성원·그분·그 사람·동료·상사·후배)이고 같은 절(쉼표 앞)의 서술어에 높임이 있으면 탈락('…셨군요', '…셨지만' 포함).
   받는 말 머리의 '리더님,/리더님은/리더님이/리더님께서'는 모든 끝맺음에서 떼고, 문장 머리의 '리더님, '(호칭 + 쉼표)은 질문에서도 뗀다.
4. **누설 검사** 받는 말은 끝에서 붙어 8-y 를 지나지 않는다 — 받은 직후 엄격 누설 검사(`find_leaks`·`find_state_report`·`find_state_leak`)를 거치고, 걸리면 그 받는 말만 버린다(miss:leak).
5. **깨진 문장** ① p14b Ella '…가늠하셨는지, 그 들려주시겠어요?' — 본 호출 원문은 '…그 판단의 근거를 들려주시겠어요?'였고, 상태 누설 문구 '판단의 근거를'을 낱말만 들어내는 후처리(`strip_state_leak`)가 만든 꼴이다.
   지시어(그·이·저) 바로 뒤에 서술어가 온 꼴을 깨진 문장 검사에 더했다(`question_issues` 의 fragment, 점검표 (d)). ② 받는 말에 끝 부호가 없으면 마침표를 붙인다('…하셨네요 그렇게 …').
   ③ **빈 여는 턴** — 받는 말이 없는 여는 턴은 본문이 비어 8-i 블록 안의 시스템 질문 붙이기를 지나지 못했고 코치 턴이 통째로 비었다(p14 2건·p14b 4건). 끝에서 시스템 질문만 놓는다(규칙 기록 C-none).
6. **길이** 본론 받는 말 확인의 상한 12 → 10어절(지시문은 9어절 이내 그대로).


## §45. P14d — 받는 말 탈락 풀기: 높임 없는 끝맺음 허용 · 탈락 문장 기록 (2026-11-18)

6코치 회귀 p14c 판정 반영 — 받는 말 있는 본론 턴이 11~27%로 떨어졌다(전용 호출 232건 중 탈락 158건, 끝맺음 97). '제3자에는 높임 금지'와 '허용 끝맺음은 높임 꼴만'이 부딪쳤다.

1. **허용 끝맺음을 어미 기준으로** 과거·완료 뒤의 '-군요/-네요/-지요/-죠'는 높임이 없어도 통과한다(`past_retell_ending` — 받침 ㅆ 음절 뒤, '겠'·'있'·'없' 제외): '…했군요', '…였네요', '…됐군요'.
   '…다는/라는 말씀이군요…', '…거군요…', 합쇼체 코치의 '…셨습니다'·'…말씀이십니다'는 그대로. 추측('…겠군요')·평가·상태 보고·물음은 탈락.
   평가·칭찬 낱말은 문장 안에 있어도 탈락(`find_praise` + 핵심·인상·훌륭·대단·좋은 등, 리더가 쓴 낱말이면 통과).
2. **제3자 이야기** 지시문 — 다른 사람이 한 말·걱정·반응은 그 사람을 주어로 밝혀 쓰고 높임을 붙이지 않는다. 주어를 빼서 리더가 한 일처럼 읽히게 쓰지 않는다. 제3자 높임 확인(P14c)은 유지.
3. **길이** 확인의 상한 10 → 12어절(지시문은 9어절 이내 그대로).
4. **탈락 문장 기록** 전용 호출(받는 말·첫 꼬리·구체화)에서 탈락한 문장과 사유를 턴 기록 `call_drops` 에 남긴다([[호출, 사유, 문장], …]). 회귀 점검 요약에 사유별 예를 낸다.
5. **구체화 질문** 전용 호출을 방향을 정하는 자리로 옮겼다 — 합격했을 때만 그 턴을 구체화 턴으로 삼고 기록한다. 두 번 다 떨어지면 평소 방향(본 호출에 구체화를 맡기지 않는다).
6. **'…궁금해요/궁금합니다.'** 자연스러운 말이라 첫 꼬리 확인의 불합격 사유에서 뺐다('…궁금하네요.', '…여쭤봐도 될까요?'는 유지).
7. **회귀 점검 기본 조합** `--pair` = 해요체 Ella + 합쇼체 Daniel. 코치를 직접 고를 때도 두 말투를 각각 1명 이상 넣는다(CLAUDE.md).


## §46. P14e — 받는 말 지시문·다시 쓰기·전환 턴 보장, 조건을 '맥락 없는 턴'으로 (2026-11-18)

회귀 p14d 1단계(Jessica·Lucas) 판정 반영 — 끝맺음 탈락은 풀렸지만 받는 말 있는 턴이 8.8%·27.0%였다. 탈락 문장 기록으로 원인을 확인했다:
합쇼체 말투 지시와 받는 말 끝맺음의 충돌(혼잣말이 섞임), '낱말 하나만 집어'를 글자 그대로 따름, 제3자 높임, 끝맺음 제한으로 멀쩡한 문장 탈락, 다시 쓰기 없음.

1. **지시문** 받는 말은 코치 말투와 무관하게 '-군요/-네요/-지요' 꼴로 맺는다(합쇼체 코치에게는 '이 문장만 예외' 한 줄). 본론·영역 정의 받는 말에는 말투 지시 줄을 넣지 않는다.
   '가장 구체적인 낱말 하나만 집어' → '가운데 하나만 골라 짧은 한 문장으로'. '출력에는 다시 말하는 한 문장만 — 설명·고쳐 쓰기·따옴표 풀이를 덧붙이지 않는다'. 지난 일은 지난 일로 쓴다.
   혼잣말 표지('—', 'no,', '규칙', '혹은 더 정확히', '다시 말하면', '낱말은')가 있으면 탈락(meta).
2. **다시 쓰기 1회** 본론 받는 말이 떨어지면 사유를 넘겨 한 번 더 쓴다 — 슬롯 판정이 아직 끝나지 않았을 때는 그 자리에서(`render_receive_gated`), 판정이 먼저 끝났으면 미뤄 두고
   전환 턴일 때만 한 번 더 쓴다(`render_receive_retry`). 다시 쓴 것도 떨어지면 받는 말 없이.
3. **끝맺음 제한은 지시만** '가장 많이 쓴 꼴은 쓰지 않는다'·'인용꼴 1/3 이하'는 지시문에만 두고 어겨도 탈락시키지 않는다.
4. **부르지 않는 경우** 답 전체가 모른다·없다일 때만. '기억나는 게 없습니다. 다만 …'처럼 섞인 답에는 부른다.
5. **전환 턴** 사례를 닫고 넘어가는 턴은 받는 말이 통과하면 항상 붙인다 — 뒤 단계가 지웠으면 끝에서 다시 놓는다(규칙 기록 C+). 앞 절 규칙(A)은 보지 않는다.
6. **회귀 점검 조건** '받는 말 있는 본론 턴 40~75%' 폐기 → (A) 맥락 없는 본론 턴 ≤ 20%(받는 말도 없고 질문 앞 절이 리더 직전 답의 내용도 담지 않은 턴 — 받을 내용 없는 답 뒤의 턴은 뺀다) ·
   (B) 전환 턴에 받는 말 ≥ 80%(받을 내용 없는 답 뒤의 턴은 뺀다) · (C) 받는 말 있는 본론 턴 ≤ 75%, 연속 4턴 이상 0.

## §47. P14f — 제3자 높임 확인 삭제 · 전환 턴 고정 받기 · 길이 탈락 줄이기 · 낱말 겹침 어간 기준 · 혼잣말 표지 (2026-11-18)

회귀 p14e 1단계(Jessica·Lucas) 판정 반영 — Jessica 통과, Lucas 미달((A) 28.9%·(B) 62.5%). 전용 호출 통과는 29·30/40 으로 회복했고 남은 탈락은 제3자 높임과 길이였다.

1. **제3자 높임 확인 삭제** 받는 말의 제3자 높임 탈락 검사(P14b~c)를 없앴다 — p14e 탈락 23건 가운데 13건이 오탐(제3자는 안긴 절의 주어이고 높임은 리더 행동에 붙음)이었고,
   팀원·강사를 높여 말하는 것 자체는 틀린 말이 아니다. 지시문에는 '리더가 아닌 사람이 한 일은 그 사람을 주어로 밝혀 쓴다 — 주어를 빼서 리더가 한 일처럼 읽히게 쓰지 않는다'만 남긴다.
   높임 없는 끝맺음('…했군요', '…냈군요') 허용은 그대로.
2. **전환 턴 안전망** 사례를 닫고 넘어가는 턴에서 받는 말이 두 번 다 떨어졌거나(누설·오류 포함) 모른다는 답을 되받은 받는 말('…기억이 안 난다고 하셨군요')이면 짧은 고정 받기를 붙인다
   (`intro_messages.TRANSITION_FIXED_RECEIVE` 말투별 3종 — 가장 최근에 쓴 것은 빼고 덜 쓴 것부터, 규칙 기록 `C-fixed`, `recv_out = fixed`).
   뜻은 '방금 이야기를 잘 들었다'는 한마디뿐 — 평가·감사 낱말은 넣지 않았다. 답 전체가 모른다·없다인 턴(받을 내용 없는 답)에는 붙이지 않는다.
3. **길이** 지시문에 '쉼표로 두 절을 잇지 않는다'. 길이로 떨어져 다시 쓸 때는 앞서 쓴 문장을 보여 주고 '앞 문장의 절 하나만 남겨 9어절 이내로'를 사유에 적는다
   (다른 사유로 떨어졌을 때는 앞 문장을 보여 주지 않는다 — 베껴 쓰지 않게).
4. **낱말 겹침** `turn_checks.question_overlap`(붙이는 규칙 A·회귀 점검 (A)·받는 말의 겹침 확인이 함께 쓴다)이 앞 두 글자를 그대로 견주던 것을 어간 꼴로 편 열쇠(`overlap_stem`)로 견준다 —
   받침 ㅆ·ㄴ·ㄹ을 떼고 줄어든 모음을 편다('나눴'·'나눈'·'나눠' → '나누', '했'·'해' → '하', '골랐' → '고르').
   p14e 1단계 전문으로 다시 계산한 (A): Jessica 19.4% → 19.4%, Lucas 28.9% → 26.3%(1건). 활용형만으로는 값이 거의 움직이지 않았다 — 남은 까닭은 낱말 나누기가
   '팀원'을 불용어로 빼고 '따로'·'만나'를 조사 떼기에서 잃는 것, 앞 절 인식이 '…고 나서,' 꼴을 놓치는 것이다(이번에는 고치지 않았다).
5. **혼잣말 표지** 전용 호출(첫 꼬리·받는 말·구체화) 공통 표지 `SELF_TALK_RE`('뜻이 아니라', '되겠느냐는', '맺어 한 문장으로', '…로 말합니다', '꼴로')와,
   출력이 60자를 넘으면서 쉼표가 3개 이상인 꼴(`is_self_talk`)은 떨어뜨려 다시 쓴다(사유 meta).
6. **회귀 점검** 고정 받기는 (B)·(C)·연속 턴에는 받는 말로 세고 끝맺음 분포·어절 수·앞 절 겹침에는 넣지 않는다. 요약의 전환 턴 목록에 [고정 받기]로 표시한다.

**회귀 p14f(6코치, 2026-11-18) 판정** 1단계 Lucas·Daniel 통과 → 2단계 4코치. (A) 7.9~16.7% · (B) 6코치 100%(고정 받기 3건) · p50 3.5~3.9초 · p95 4.8~5.9초 · 깨진 문장 0 · 빈 코치 턴 0.
조건표 미달 — 연속 4턴(Olivia·Daniel 각 2, 전환 턴은 상한 예외라 생김) · 받는 말 평균 어절(Olivia 9.2·Michael 9.6·Lucas 9.3) · 끝맺음 쏠림(Ella·Jessica·Michael) · Lucas p50 3.9초 —
은 이번 묶음에서 인정한다(조건표에는 그대로 미달로 표시한다). 고정 받기 문구 세 쌍 승인. `73fc4b7`~`579251a` 여섯 커밋 push(11/18 14:04). P14 묶음은 여기서 닫는다.

## §48. P15 — 메아리 줄이기: 꼬리 질문 턴의 받는 말 삭제 · 전환 턴 넘김말 · 첫 꼬리 질문의 꼴 · 청하는 꼴 한도 (2026-11-18)

11/18 운영(579251a) Lucas 사람관리 실세션 — 본론 21턴 중 12턴이 되짚는 문장으로 시작했고 6턴은 질문 앞머리 절('…하셨는데,')에서 되짚었다(되짚지 않은 턴 3).
사용자 판정 "메아리 그대로, 질문 패턴 고정". 회귀 조건이 '받는 말이 붙었는가'만 세어 통과시킨 것이 원인이다. 이번 묶음은 더하지 않고 뺀다.

**0단계(코드 수정 전)** 점검 도구에 메아리 집계(`tools/regression_check.py::echo_stats`)를 넣고 p14f 전문 6개를 다시 셌다(`.fm_work/sim/regression_p15_stage0_p14f_baseline.md`):
a) 되짚는 턴 76.3~86.8% · b) 꼬리 질문 턴의 받는 말 9~18 · c) 꼬리 질문 청하는 꼴 20.7~50.0% · d) '리더님께서'로 시작하는 턴 4~12 · 8어절 미만 꼬리 질문 1~5 · 영역당 되짚기형 전환 4~7.

1. **사례 안 꼬리 질문 턴에는 받는 말을 부르지 않는다** 슬롯 판정과 함께 돌리던 받는 말 호출(P14)을 없앴다. 붙이는 규칙(A·B·D)과 연속 상한, `render_receive_gated`·미룬 다시 쓰기도 지웠다.
   본 호출이 쓴 평서문을 지우는 것은 그대로. 받는 말은 라포·영역 정의·전환 턴에만 남는다.
   꼬리 질문의 아래·위 한계(`turn_checks.tail_question_issue`) — 이 사례의 리더 답에서 온 명사 어절이 하나 이상('그때'·'그 결정'만으로 가리키면 없음), 8어절 이상 20어절 이하.
   어긋나면 본 호출을 한 번 다시 쓴다(두 물음 다시 쓰기와 같은 한 번 — 턴당 재생성 1회 예산 그대로). 그래도 남으면 그대로 내보낸다.
2. **전환 턴** 되짚는 받는 말은 영역당 두 번까지(`TRANS_ECHO_MAX`), 닫히는 사례의 마지막 질문이 리더 본인의 행동(action)이나 다시 한다면·배운 것(reflection)을 물었을 때만
   (훑는 질문은 꼬리 질문의 답까지 들었을 때). 사례를 닫으며 매핑 호출과 함께 부른다(P13f 와 같은 자리). 횟수는 원장의 `trans_echo`(영역별)에 센다.
   그 밖의 전환 턴은 되짚지 않는 넘김말(`intro_messages.TRANSITION_FIXED_RECEIVE` 말투별 8종 — 영역 안에서 겹치지 않게 차례로, 다 쓰면 가장 오래전에 쓴 것부터).
   받을 내용이 없는 답 뒤에는 '잘 들었다'가 아닌 문구(`TRANSITION_PASS_PLAIN`). 여는 턴은 모두 본 호출 없이 나간다(규칙 기록 `C`·`C+` 받는 말 | `pass` 넘김말).
3. **첫 꼬리 질문** 지시문 — 리더 답에서 명사구 하나(4어절 이하)만 넣고, 리더가 한 일을 '-셨는데'·'-신 뒤'·'-실 때' 앞 절로 다시 말하지 않는다. '리더님'으로 시작하지 않는다. 8어절 이상 20어절 이하.
   확인(`first_probe_echo_issue`) — 첫 절이 리더 답과 내용 낱말 둘 이상 겹치면 front, 리더 낱말 없음 no_noun, 길이 short·long. 걸리면 사유를 넘겨 한 번 더 쓴다.
   한 번 더 쓰고도 이 사유로만 걸리면 대체 문장으로 바꾸지 않고 그 질문을 쓴다(대체 문장에는 리더 낱말이 없다). 여는 답에 순서 표지(먼저·이후·다음·그 뒤)가 있으면 '순서' 각도는 뺀다.
   문장 머리의 '리더님께서(는)/리더님은/리더님이'는 본론 턴 전체에서 뗀다(`strip_lead_address_q`).
4. **질문 끝맺음** 청하는 꼴('…말씀해 주시겠-', '…주실 수 있-', '…궁금합니다', '…여쭤봐도 될까요')은 사례당 한 번까지(여는 질문은 세지 않는다).
   이미 썼으면 사례 카드·구체화 지시문에 '직접 묻는 어미로 끝낸다' 한 줄을 넣고(이때 '이미 쓴 끝맺음' 목록은 넘기지 않는다),
   그래도 나오면 '-는지/-인지' 바로 뒤에 청하는 말이 온 꼴만 직접 묻는 꼴로 바꾼다(`request_to_direct` — '…하셨는지 말씀해 주시겠습니까?' → '…하셨습니까?').
5. **회귀 조건 교체** 삭제 — (B) 전환 턴 받는 말 ≥ 80% · (C) 받는 말 턴 ≤ 75%·연속 4턴 · 짧은 질문 중 받는 말 없는 것 ≤ 1.
   추가 — a) 되짚는 턴 ≤ 30% · b) 꼬리 질문 턴 받는 말 0 · c) 꼬리 질문 청하는 꼴 ≤ 30% · d) '리더님께서'로 시작 0 · 전환 턴에 받는 말 또는 넘김말 100% · 영역당 되짚기형 전환 ≤ 2 · 8어절 미만 꼬리 질문 0.
   (A) 맥락 없는 본론 턴은 10% 이하로 낮추고 다시 정의했다 — 꼬리 질문 턴은 평서문도 없고 질문에 이 사례의 리더 답에서 온 명사 어절도 없는 턴, 전환 턴은 받는 말도 넘김말도 없는 턴.
   지연·재생성·형식·깨진 문장·구체화 조건과 받는 말 어절·끝맺음 조건은 그대로(받는 말이 한 번도 안 나간 세션은 받는 말 조건을 통과로 본다).

**회귀 p15 1단계(Lucas·Ella)와 판정(2026-11-18)** b) 0 · d) 0 · 전환 턴 100% · 영역당 되짚기형 2 는 통과. a) 36.8/38.9% · (A) 13.2/13.9% · 8어절 미만 2/5 · p50 4.6초 · Lucas 재생성 9·c) 34.5% 미달.
원인 — 첫 꼬리 전용 호출이 '앞 절 금지'를 지키지 못해(탈락 13·17건) 21턴 가운데 19턴이 한 번 더 썼고(지연 +1초), 다시 써도 남은 질문을 그대로 내보냈다.
본 호출이 질문 문장을 둘 쓰면 마지막 문장을 확인했는데 뒤 단계는 첫 문장만 남겼다. 판정: push·6코치 보류, 넘김말 8쌍 승인, p50 목표 4.0초 이하, 아래 다섯 가지만 고친다.

1. **앞 절 금지 철회 → 길이 한도** 질문 안에서 리더 답을 다시 쓰는 부분은 절 하나, 6어절 이하(`turn_checks.borrowed_run` — 리더 답에도 있는 어절이 끊기지 않고 이어진 가장 긴 구간, `BORROW_MAX_EOJEOL`).
   질문 전체 8~20어절, 한 문장. 호칭으로 시작하지 않는 것은 그대로. 집계 a)도 '받는 말 문장이 있거나 질문에서 리더 답을 옮긴 부분이 6어절을 넘는 턴'으로 맞췄다.
2. **첫 꼬리 전용 호출은 한 번** 한 번의 호출에서 질문 후보를 둘 받아(`first_probe_render.split_candidates`) 차례로 확인하고 먼저 통과하는 것을 쓴다. 둘 다 떨어지면 대체 문장.
   사유를 넘겨 한 번 더 쓰던 것과 '걸려도 그대로 쓰던' 길은 없앴다 — 비문·길이 미달·조각난 문장은 내보내지 않는다. 기록 `first_probe_pick`(1·2·0).
3. **본 호출 꼬리 질문의 확인 대상** 실제로 남는 첫 질문 문장을 본다. '다시 한다면·배운 것' 질문(ask_slot = reflection)은 리더 낱말 요건을 보지 않는다(회귀 (A)도 같다).
4. **이유를 묻는 슬롯 질문** '이유를 한 줄로 청하는' 틀과 결 예시를 없앴다. 이유·기준 슬롯 질문은 청하는 말로 끝나면 불합격(`request_ending`),
   같은 틀(끝 두 어절)의 질문을 이번 세션에서 이미 썼어도 불합격(`same_frame`) — 다시 써도 같으면 그 턴은 슬롯 없이 나간다.
5. **질문 머리의 '그럼', '다음은'** 코드로 뗀다(`strip_head_filler`).

**확인(수정 없음) — p15 Ella 조직관리 커버 2/4** 사례 2는 여는 답에서 행동·반응 두 칸이 찼고 그 뒤 두 턴(첫 꼬리 질문의 답, '…가능성도 함께 생각하셨나요?'에 대한 '아니요' 답)에서 새로 찬 칸이 없어
'2턴 연속 진전 없음'(P7-1)으로 3턴 만에 닫혔다. 사례 3은 시뮬 리더가 사례 2와 같은 시범 운영 이야기를 다시 여는 답으로 말했고(같은 사건 판정은 '다름'), 슬롯 판정이 세 칸을 모두 '반쯤'으로만 봐
찬 칸 0인 채 두 턴이 지나 '사례 없음'(P11c-4)으로 닫혔다. 종료 규칙과 칸 판정은 P15 가 바꾸지 않았고 p14f Ella 에도 진전 없음 종료가 세 건 있었다.
간접 가능성은 하나 — 사례 2의 둘째 질문이 예·아니오로 답하는 꼴이었다(p14f Ella 꼬리 질문 30개에는 없던 꼴). 한 번의 실행으로는 P15 때문인지 가릴 수 없다.

**회귀 p15b(Lucas·Ella)와 판정(2026-11-18)** a) 7.9/10.8% · (A) 5.3/5.4% · b) 0 · d) 0 · 전환 100% · 재생성 4/5 통과. p50 4.5/4.4초 · 첫 꼬리 대체 문장 2/3 · Lucas 청하는 꼴 34.5% · 8어절 미만 1/4 미달.
대체 문장 다섯 건 가운데 세 건은 후보가 사실상 하나였다(질문이 없거나 하나만 옴). 판정: 방향 승인, 세 가지만 고친 뒤 6코치 회귀.

1. **첫 꼬리 후보가 모두 떨어졌을 때만 한 번 더** 후보가 하나만 온 경우·질문이 없던 경우도 같다. 사유를 한 줄로 넘겨 전용 호출을 한 번 더 부르고(후보 둘), 그래도 떨어지면 대체 문장.
   허락을 구하는 꼴('…여쭤봐도 될까요?')은 탈락 사유 그대로. 기록 `first_probe`: llm | llm_retry | fallback.
2. **후보 확인에 기존 말투 검사** `persona_register.register_violations(scope="questions")` — 합쇼체 코치의 '-ㄹ래요/-어요?' 끝맺음은 탈락(사유 register). 섞어 쓰는 Lucas 는 걸리지 않는다.
3. **대체 문장** 말투별 여섯 문장을 모두 직접 묻는 꼴·8어절 이상으로 다시 썼다('리더님' 없음, 시작 낱말·끝맺음은 서로 겹치지 않는다).
4. **회귀 조건** p50 ≤ 4.6초(이번 묶음) · 첫 꼬리 대체 문장 ≤ 1 · c) '청하는 꼴 30% 이하' → '사례당 청하는 꼴 2회 이상인 사례 0' · 8어절 미만 꼬리 질문 ≤ 1.
   받는 말 평균 어절·12어절 초과·앞 절 겹침·끝맺음 최다와 청하는 꼴 %는 표본이 작아 참고로만 표시한다.

**확인(수정 없음) — p15b Lucas 조직관리 사례 2(온라인 사전학습 시범 운영)가 꼬리 질문 한 번 만에 '사례 없음'으로 닫힌 이유**
① 여는 답에 때가 없고 행동이 한 줄 요약('…시범 운영하고 … 보완해 나갔습니다')이라 슬롯 판정이 상황·행동·기준을 모두 '반쯤'으로 봤다(찬 칸 0) — 여는 턴이 이미 '진전 없음' 1회로 세어진다.
② 첫 꼬리 질문(순서 각도)의 답('…함께 정했습니다', '…보완하기로 했습니다')도 행동 채움 기준(P13-1: '…하기로 했다' 수준의 요약이나 팀이 한 일은 반쯤)에 걸려 '반쯤'에 머물렀다.
③ 찬 칸이 하나도 없이 두 턴 진전이 없으면 '사례 없음'으로 닫는 규칙(P11c-4)이 걸렸다. 세 가지 모두 P15 가 바꾸지 않은 코드다. 같은 꼴이 p15 Ella 조직관리 사례 3에도 있었다.

**회귀 p15c(6코치, 2026-11-18)와 판정** 되짚는 턴 5.9~15.2% · 맥락 없는 턴 2.7~6.1% · 꼬리 질문 턴 받는 말 0 · 호칭으로 시작 0 · 전환 턴 100% · p50 3.8~4.5초 · p95 6.3초 이하 · 깨진 문장 0 · 빈 코치 턴 0 —
메아리 조건은 6코치 모두 통과. Ella·Jessica 는 전 항목 통과. 미달 — Daniel 대체 문장 2 · Michael 8어절 미만 4 · Lucas 사례당 청하는 꼴 2회 1건 — 은 이번 묶음에서 인정한다
(조건표에는 그대로 미달로 표시). Olivia c) 1 은 점검 도구의 사례 끊기 오류. 대체 문장 18개 승인. `d8a0a74`·`b5307f5`·`723e09f`·`55415bc` push(11/18 22:02). P15 묶음은 여기서 닫는다.

## §49. P16-0 — 질문 생성 방식 비교 실험 (2026-11-23, 제품 코드 수정 없음)

11/23 운영(55415bc) Lucas 일관리·자기관리 실세션 — 사용자 판정 "무엇이 개선됐는지 모르겠다, 여전히 단답형". 메아리는 사라졌지만 답에 대한 반응이 없고,
사실 하나만 묻는 좁은 질문이 많고, 수준을 가르는 것(결과의 크기, 팀의 방식으로 남았는지)을 묻지 않았다. 리포트는 26칸이 전부 2.0/3.0.
규칙을 더 얹지 않고 질문을 만드는 방식 자체를 바꿀지 사용자가 직접 읽고 고르게 하려고, 실세션의 12개 지점에서 세 후보를 나란히 만들었다(`tools/p16_compare.py`).

- A 실제로 나온 코치 턴 · B 새 방식(Haiku 1회) · C 새 방식(Sonnet 1회, 지시문은 B 와 같다).
- 새 방식의 입력: 영역 정의 · 하위역량 · 수준 기준(Lv.1~4 서술·행동 예시, Lv.2↔3·Lv.3↔4 를 가르는 조건) · 사례 대화 전체 · 이 영역에서 코치가 이미 한 말 · 코치 말투.
  지시는 원칙만(역량 면접관 · 선택적 반응 한 문장 + 질문 하나 또는 [닫음] · 가장 덜 드러난 것 하나 · 열린 질문 우선 · 금지 넷). 겉모양 검사 없음.
- 비용: B 턴당 $0.00041·지연 중앙 1.4초, C 턴당 $0.0078·지연 중앙 2.3초(최대 6.0초). 150턴 세션 환산 B $0.06 · C $1.17. 실험 합계 $0.0989.
- 산출물: `.fm_work/sim/p16_compare_blind.md`(가/나/다 섞음) · `p16_compare_key.md`(정답표) · `p16_compare_raw.json`.

**수준 기준(0단계)** Lv.2↔3 은 '리더가 기준·틀을 제안해 팀의 운영 방식이 됐는가'(게이트 규칙 6), Lv.3↔4 는 '행동의 범위가 팀 밖인가'(규칙 9).
대화에서 이 둘을 묻지 않으면 판정이 2 와 3 사이에서 멈춘다. 일관리는 예산 18턴·사례당 6턴이라 사례 둘(12턴)을 끝까지 들으면 셋째 사례가 열리지 않는다(`plan_after_episode`).

## §50. P16-1 — 코치 턴 새 방식(스위치 뒤, 기본값은 종전 경로) (2026-11-23)

P16-0 가림 비교에서 사용자 선택은 실제 코치 턴 0 · 새 방식 Haiku 6 · Sonnet 3 · 셋 다 아님 3(지점 4·9·12 — 모두 사례를 닫는 자리)이었다.
고른 턴의 공통 구조는 '이해한 것 → 아직 안 보인 것 → 그쪽으로 질문'. 사례를 닫는 자리에 대해서는 확인된 것을 이해한 바로 확인해 주고,
아직 확인되지 않은 것을 밝힌 뒤 질문 한두 개만 하고 다음으로 넘어가기를 원했다. → 새 방식을 Haiku 로, 환경 변수 `FM_COACH_V2=1` 일 때만 켜지게 구현한다(운영 영향 0).

**0단계 확인** 여섯 칸(상황·행동·상대 반응·결과·판단 기준·다시 한다면)은 대화를 진행하는 데만 쓴다 — 다음에 물을 것, 사례를 닫는 때(여섯 가지가 다 나옴·2턴 진전 없음),
영역 종료 요약의 재료. 분석으로 넘어가는 것은 사례 행에 적는 상황·행동·결과 세 칸의 인용과 요약 한 줄뿐이고(`routes/diagnoses.py` 의 사례 행 저장),
점수는 분석이 리더 발화에서 뽑은 근거를 수준 서술과 대조해 정한다(게이트는 그 인용이 속한 사례의 리더 발화 전체를 본다 — 칸의 채움 상태는 점수 산식에 없다).
수준 규칙 6(팀의 운영 방식이 됐는가)·9(팀 밖)에 해당하는 칸은 없다 — 결과 칸은 '그 뒤 달라진 것 하나'면 채움이다.

**구현**(`services/coach_v2.py`, 턴 핸들러의 분기)
- 새 경로에서 쓰지 않는 것: 첫 꼬리 전용 호출 · 본 호출의 꼬리 질문 · 구체화 질문 · 대체 문장 · 꼬리 질문의 겉모양 검사(어절 수·리더 낱말·옮긴 부분 길이·청하는 꼴 변환).
  그대로 두는 것: 슬롯 판정 · 예산 · 사례를 열고 닫는 상태 기계 · 누설 검사 · 말투 검사 · 여는 질문 사전 · 라포·영역 정의·영역 요약 · 같은 답 반복 처리 · 다시 묻기.
- 입력: 영역 정의 · 하위역량 · 수준 서술과 수준을 가르는 조건 · 이 사례의 대화 전체 · 이 영역에서 코치가 이미 한 말 · 코치 말투 · 아직 덜 찬 칸.
- **(가) 사례 중간 턴**(`mid`): (선택) 짧은 반응 한 문장 + 열린 질문 하나. 값을 매기는 말 금지, 무엇이 드러났고 무엇이 남았는지를 말로 풀어 쓰지 않는다.
  닫음 표지를 고르게 하던 선택지는 뺐다 — 사례를 닫는 것은 상태 기계다.
- **(나) 사례 마무리 턴**(`wrap`): 이해한 바를 한두 문장으로 확인 → 아직 듣지 못한 것을 밝힘 → 질문 하나(꼭 필요하면 둘).
  묻는 것은 결과의 크기 · 팀의 운영 방식이 됐는지 · 팀 밖으로 이어졌는지 · 사례가 어떻게 끝났는지 가운데 아직 안 나온 것. 덜 들은 것이 없으면 확인만 하고 바로 닫는다(확인 문장을 넘김말 자리에 놓는다).
  쓰는 때 — ① 이번 질문이 그 사례의 마지막 질문일 때(다음 답 뒤에 턴 상한·예산·미질문 예약으로 닫힌다 — `last_question_next`) 그 질문을 마무리 턴으로 쓴다(턴을 더 쓰지 않는다)
  ② 여섯 가지가 다 나왔거나 진전이 없어 닫으려는 사례에 턴이 남아 있을 때(`can_extend`) 닫기 전에 한 번 ③ 꼬리 질문이 하나뿐인 훑는 사례는 그 하나를 이 꼴로.
  마무리 턴의 답을 받으면 더 묻지 않고 닫고, 넘김말로 넘어간다(되짚는 받는 말은 쓰지 않는다). 원장에 `wrap_asked`.
- 출력 확인은 말투·누설·(중간 턴은) 질문 유무뿐. 걸리거나 호출이 실패하면 한 번 다시 부르고, 그래도 안 되면 종전 경로의 턴을 쓴다. 기록 `v2`(mid·wrap·wrap_confirm·*_fallback).


**시뮬 p16v2**(2026-11-23, Lucas · 일관리·자기관리 · `edu_team_lead.json`, 코치 $0.0268) 중간 턴 17 · 마무리 턴 3 · 마무리 턴 누설 탈락 2(자기관리 두 사례 — 지시문의
'아직 듣지 못한 것'이 진행 상태 누설 패턴과 겹쳤고, 확인만 하고 닫으려던 한 건은 '여기서 마무리'에 걸렸다). 전체 p50 2.9초.
읽으며 본 것: 되풀이형 반응('…하셨군요')이 연달아 나옴 · 첫 어절 '리더님' 11/20 · 끝맺음 '수 있을까요' 11/20 · 마무리 턴 간추림 4~5문장 · 이미 기억 없다고 한 것을 다시 물음.

## §51. P16-1 판정 반영 — 반응은 코드가 정함 · 머리 호칭·값 매기는 말 · 질문 하나·직접 묻는 꼴 · 마무리 턴 한 문장 (2026-11-24)

검토자 판단: 질문이 넓어지고 팀 운영 방식을 묻는 것은 좋다(새 근거가 실제로 나온다). 그러나 p16v2 의 반복(위)은 11/18 에 지적된 메아리와 같은 인상이다.
방향 승인, push·추가 코치 시뮬 보류 — 아래만 고치고 Lucas 1회 다시. 규칙은 이 밖에 더하지 않는다. 지시문에 예시 문장을 넣지 않는다.

- **반응을 붙일지는 코드가 정한다**(`coach_v2.reaction_allowed`) — 그 사례에서 리더가 답한 횟수가 1·4·7번째인 턴만(세 턴에 한 번 이하, 연속 없음. 원장에 새 값을 두지 않는다).
  호출에는 이번 턴의 꼴(질문 한 문장만 / 반응 한 문장 + 질문 한 문장)을 밝혀 넘긴다. 붙이는 턴의 반응은 리더가 쓰지 않은 말로.
  나온 반응 문장이 직전 답과 내용 낱말 셋 이상 겹치면(`receive_shared_words` — 어간 기준) 그 문장만 지운다. 붙이지 않는 턴에 나온 평서문도 지운다.
- **문장 머리 호칭**('리더님,', '리더님이/은/께서')은 종전 방식(`strip_lead_address_q`)으로 뗀다.
- **값 매기는 말**(인상적·인상 깊·분명히 들렸·분명히 보입·의미 있는)이 든 문장은 지운다. 질문 문장이 지워지면 다시 쓴다.
- **질문은 하나, 직접 묻는 꼴** — 첫 질문 문장만 남기고 그 뒤는 버린다. 허락을 구하는 끝맺음 · 둘 중 고르기 · 예아니오 · 직전 코치 턴과 끝 두 어절이 같음은 한 번 다시 쓴다
  (`question_issue`). 다시 쓰기는 호출 오류·확인 탈락과 합쳐 턴당 한 번 — 다시 쓴 것에 같은 꼴이 남으면 그대로 쓰고(`left`), 다시 쓴 것이 확인에서 떨어지면 처음 것을 쓴다(종전 경로로 넘기지 않는다).
- **마무리 턴** — 간추림 한 문장(스물다섯 어절 안팎, 이해한 사람은 코치) · 덜 들은 것 하나 · 질문 하나. 팀의 운영 방식을 이미 들었으면 팀 밖을 묻는다.
  모른다·기억 없다고 답한 것은 다시 묻지 않는다. 물을 것이 없으면 간추림만(호출자가 바로 닫는다). 누설 검사에서 '아직 듣지 못한 …' 뜻의 말만 봐주고(마무리 턴에 한해),
  지시문에서 닫는다는 낱말을 뺐다('여기서 마무리'류는 그대로 걸린다).
- 기록 `v2_meta` — react_slot(반응을 붙이는 턴인가) · react(붙었나) · react_cut(지운 반응과 까닭) · rewrite(다시 쓴 까닭) · left · q_cut · eval_cut · addr · how.
- **시뮬 프로필** `edu_team_lead.json` 사례 13개에 재료 두 줄씩(그 방식이 지금 팀에서 쓰이는 모습 · 팀 밖으로 이어졌는지 — 6개는 팀 밖으로 가지 않음). 시뮬 리더가 재료로 넘긴다(`tools/sim_leader.py`).
  마무리 턴이 새 근거를 끌어내는지 보기 위한 것이다.

**시뮬 p16v2b**(2026-11-24, 361cbce, 코치 $0.0285) 중간 턴 17 · 마무리 턴 4 · 마무리 턴 탈락 1(간추린 문장의 '지연 없음' — '없음'이 가드 사전 낱말). 반응을 붙일 수 있는 턴 8/17
(사례마다 리더 답 횟수로 세어 지시한 '세 턴에 한 번 이하'를 넘겼다 — 구현 탓), 붙은 반응 2, 지운 반응 7. 첫 어절 '리더님' 0 · 끝 '수 있을까요' 0 이지만
끝맺음이 '…는지 궁금합니다' 8 · '말씀해 주시겠습니까' 5 로 옮겨 갔다. 팀 밖으로 이어진 두 사례(E11·E13)는 끌어내지 못했다. 전체 p50 3.2초.

## §52. P16-1b 판정 반영 — 반응 두 턴에 한 번 · 반응 문장 완화 · 끝맺음은 앞의 두 턴과 견줌 · 마무리 턴 세 토막 (2026-11-24)

사용자가 p16v2 와 p16v2b 의 같은 사례를 나란히 읽고 정했다 — 사례 중간은 두 버전의 사이. 마무리 턴은 p16v2b 길이로 하되 끝 질문이 계속 이어지는 열린 질문처럼 들리므로
확인되지 않은 부분의 보충 질문으로 맺는다. push·다른 코치 시뮬 보류. 규칙은 이 밖에 더하지 않는다. 지시문에 예시 문장을 넣지 않는다.

- **반응 빈도** — 그 사례에서 이미 나간 중간 턴 수(원장 `v2_mid_n`, 다시 묻기 턴·종전 경로 턴은 세지 않는다)가 짝수인 턴에 붙인다: 사례의 첫 꼬리 질문 턴부터 두 턴에 한 번.
  영역 전체의 중간 턴 순번으로 세되 사례가 바뀌면 붙이는 쪽에서 다시 시작하는 것과 같다 — 중간 턴 수가 홀수인 사례가 있으면 영역 전체 비율은 절반을 조금 넘는다
  (사례 사이에는 마무리 턴과 여는 질문이 끼므로 반응이 붙은 턴이 맞닿지는 않는다).
- **반응 문장** — 열두 어절 이하 한 문장, 리더의 낱말을 일부 써도 된다. 지우는 조건은 직전 답과 내용 낱말 다섯 이상 겹침(종전 셋) 또는 열두 어절 초과.
  붙이지 않는 턴에 나온 반응·값 매기는 말이 든 문장은 종전대로 지운다.
- **끝맺음** — 끝 두 어절이 앞의 두 코치 턴 가운데 하나와 같으면 한 번 다시 쓴다(종전 직전 턴 하나). 다시 쓰기는 턴당 합쳐 한 번.
- **앞 절 되풀이** — 반응이 붙는 턴의 지시문에, 질문은 리더의 답을 앞 절로 되풀이하지 않고 바로 묻는다는 줄을 넣었다(반응도 있고 앞 절도 있으면 이중 되풀이). 코드 검사는 없다.
- **마무리 턴 세 토막** — ① 이해 확인 한 문장(스물다섯 어절 안팎, 코치가 그렇게 이해했다는 말로 맺음) ② 이 사례의 마지막 보충 확인임을 알리는 짧은 말
  ③ 확인 안 된 것 하나를 짧게 묻는 질문(열다섯 어절 이하, 예아니오로 답할 수 있는 꼴 허용 — 이 턴은 예아니오·고르기 다시 쓰기 대상이 아니다).
  물을 것의 차례: 사례의 결과·끝 → 팀의 운영 방식이 됐는지 → 팀 밖으로 이어졌는지. 이미 답했거나 모른다고 한 것은 건너뛴다. 셋 다 들었으면 ①만 하고 닫는다.
  문장 머리의 안쪽 표지('간추림:')·토막 번호는 코드로 뗀다(`_LABEL_RE`).
- **마무리 턴의 누설 검사** — 이 턴 예외로 처리했다(`_WRAP_PASS_RE`): 덜 들은 것을 밝히는 말 · 마지막 질문/남은 것이라는 말 · 낱말 '없음'. 가드 사전과 진행 상태 패턴은 그대로다
  (사전 17개 변동 없음 — 스위치가 꺼진 운영 경로와 다른 턴의 검사는 달라지지 않는다). 닫는다고 알리는 말('여기서 마무리', '여기까지 하-')은 그대로 걸린다.

**시뮬 p16v2c**(2026-11-24, bc502d8, 코치 $0.0236) 중간 턴 15 · 마무리 턴 4 · 기존 경로로 떨어진 턴 0. 반응 허용 8/15 · 붙음 5 · 지움 4. 팀 밖으로 이어진 두 사례(E11·E13)는
마무리 턴 답에서 모두 나왔다. 남은 것: 한 문장 안에 물음 둘이 중간 턴 8/15 · 반응 두 개가 같은 말('그 무게가') · 마무리 턴 4건 중 2건에 문장 하나 더 ·
확인 질문 15어절 초과 2건 · '궁금합니다'·'말씀해 주시겠습니까'로 끝난 확인 질문 · 이미 들은 것을 다시 확인 1건. 전체 p50 2.9초.

## §53. P16-1c 판정 반영 — 한 턴 한 물음 · 반응 되풀이 · 마무리 턴을 코드로도 확인 · 팀 쪽 물음의 시점 (2026-11-24)

사용자가 p16v2c 전문 전체를 읽고 "진행이 깔끔해지고 있다, 아래 네 가지가 고쳐지면 더 부드러울 것"이라고 했다. 네 가지만 고친 뒤 6코치 회귀 1회(조직관리·사람관리).
push 는 검토자 승인 뒤. 규칙은 이 밖에 더하지 않는다. 지시문에 예시 문장을 넣지 않는다.

- **한 턴 한 물음** — 문장이 하나여도 물음이 둘이면 한 번 다시 쓴다(`two_asks`: 쉼표로 이어진 질문 덩어리 · '-는지' 뒤에 그리고/또로 이은 물음 ·
  이음 어미로 끝난 앞쪽에 의문사가 있는 꼴). 둘 중 고르기는 물음 하나로 본다(중간 턴은 종전대로 고르기로 다시 쓰고, 마무리 턴은 둔다). 다시 쓰기는 턴당 합쳐 한 번.
  중간 턴·마무리 턴 지시문에 물음은 하나라는 줄을 넣었다.
- **반응 되풀이** — 이 영역에서 이미 나간 반응 문장(원장 `v2_reacts`, 영역별 마지막 12개)과 내용 낱말 둘 이상 겹치는 반응은 지운다(`REACT_REPEAT_MAX`).
- **마무리 턴을 코드로도 확인** — 세 토막(이해했다는 말로 맺은 문장 · 하나만 더 확인한다는 말 · 질문) 밖의 문장은 지운다(기록 `parts`·`wrap_cut`).
  확인 질문이 열다섯 어절을 넘거나(`long`) 물음이 둘이거나(`two`) 청하는 말·궁금하다는 말로 끝나면(`request` — `is_request_ending`) 한 번 다시 쓴다.
  이미 들은 것을 다시 확인하지 않는다는 것(팀 안의 쓰임을 들었으면 팀 밖을 묻는다)은 지시문에만 넣었다 — 코드로는 가릴 수 없다.
- **팀 쪽 물음의 시점** — 팀의 방식이 됐는지·팀 밖으로 이어졌는지는 그 사례의 세 번째 중간 턴부터만 고를 수 있다(`team_question_allowed`).
  그 전 턴의 지시문에는 리더 본인의 행동·판단·결과 쪽에서 고른다는 줄을 넣고 팀 쪽 갈래를 뺐다.
- **시뮬 준비** — `tools/regression_check.py --v2`: FM_COACH_V2=1 로 돌리고 새 방식 집계(`regression_<태그>_v2.md`)를 낸다. 종전 조건표로 판정하지 않는다 —
  0이어야 하는 것(빈 코치 턴·서버 오류·형식미해결·깨진 문장·누설·말투 어긋남)만 맨 위에 적는다.
  `summary_team_lead.json` 사례 13개에 재료 두 줄(팀 안 쓰임 · 팀 밖 여부 — 7개는 팀 밖으로 가지 않음)과 판별용 낱말 `beyond_kw`(시뮬 리더는 쓰지 않는다)를 넣었다.

**6코치 회귀 p16v2d**(2026-11-24, 00f86c0, 조직관리·사람관리, 코치 $0.2674 + 시뮬 리더 $0.0552) 전원 완료. 빈 코치 턴·서버 오류·형식미해결·깨진 문장 0.
말투 어긋남 1(Jessica 종료 고정 문구 — 운영에도 있음, §27). 가드 누설 0이나 린트의 '이 사례에서' 패턴에 마무리 턴의 둘째 토막이 23건.
다시 쓴 턴 91/178 → p50 3.9~4.3초(검토자: 운영과 같은 수준이라 인정, 두 물음 다시 쓰기는 유지). 기존 경로로 떨어진 턴 1(Ella — 반응의 '분명하네요').
마무리 턴 54개 중 세 토막 43, 둘째 토막이 코치마다 한 꼴로 되풀이('이 사례에서 확인할 것이 하나 남았어요' Olivia 11회). 팀 밖 재료 사례 25개 중 18개에서 답을 들었지만
팀 밖을 묻는 마무리 질문이 영역마다 여러 번 되풀이됐다. 해요체에서 '궁금해요?' 9건.

## §54. P16-1d 판정 반영 — 마무리 턴의 둘째 토막은 고정 문구 · 팀 밖 물음 제한 · 문장부호 · 반응 문장만 지우기 (2026-11-24)

검토자 판단: 6코치 흐름은 양호. 마무리 턴의 반복만 고치고 2코치(Ella·Lucas)로 확인. push 는 승인 뒤. 규칙은 이 밖에 더하지 않는다.

- **둘째 토막은 코드가 고른다** — 하나만 더 확인한다는 말을 모델이 쓰지 않고 고정 문구(`WRAP_NOTICES` — 합쇼체·해요체 여섯 개씩, 검토자 지정)에서 고른다(`pick_notice`:
  이 영역에서 아직 안 쓴 것부터, 다 썼으면 가장 오래전 것). 모델은 이해 확인 한 문장과 확인 질문만 쓰고, 모델이 쓴 그 밖의 평서문은 지운다.
  질문이 없으면(확인만 하고 닫음) 고정 문구도 붙이지 않는다. 문구는 누설 검사·린트·말투 검사에 걸리지 않는다(테스트로 고정 — 린트의 '이 사례에서' 패턴은 그대로).
  마무리 턴 지시문에서 '사례'라는 낱말을 뺐다(모델이 '이 사례에서 …'로 옮겨 썼다).
- **팀 밖 물음 제한** — 지시문: 리더가 기준·절차·양식·도구처럼 남에게 옮길 수 있는 것을 만들었다고 말한 때에만 고른다. 코드: 영역당 두 번(`BEYOND_MAX`) —
  마무리 질문이 팀 밖·다른 부서·다른 팀·전사·외부를 물었으면 사례 원장에 `wrap_beyond`. 두 번을 채운 뒤에는 지시문에서 그 갈래를 빼고,
  그래도 물으면 한 번 다시 쓰며(`beyond`), 다시 쓴 뒤에도 남으면 질문을 지워 이해 확인만 내보낸다(호출자가 바로 닫는다).
- **문장부호·끝맺음** — 새 경로에도 종전 수선(`finish_sentence_marks`)을 건다: '…궁금해요?' → 마침표. '…여쭤볼게요?'·'…여쭙겠습니다?'도 마침표로.
  마무리 턴의 확인 질문이 궁금하다는 말이나 묻겠다고 알리는 말로 끝나면 다시 쓴다(`request` 에 `is_announce_ask` 를 더했다).
- **반응 문장만 지우기** — 사례 중간 턴이 누설 검사에 걸렸는데 반응 문장을 떼면 통과하면, 턴 전체를 버리지 않고 그 문장만 지운다(지운 까닭 `leak`).
- **값 매기는 말**에 '눈에 띄-' 추가.
- 회귀 도구 `--v2` 집계에 누설(린트) · 영역 안에서 겹친 둘째 토막 문구 · 팀 밖을 물은 마무리 질문 수 · 물음표가 잘못 붙은 문장을 더했다.

**2코치 p16v2e**(2026-11-24, 3b42666, Ella·Lucas, 코치 $0.0848 + 시뮬 리더 $0.0164) 0이어야 하는 것(빈 턴·서버 오류·형식미해결·깨진 문장·누설 가드/린트) 전부 0.
기존 경로로 떨어진 턴 0, 잘못 붙은 물음표 0, 영역 안에서 겹친 둘째 토막 문구 0. 남은 것: 팀 밖 질문이 Ella 조직 2회·Lucas 0회뿐이라 팀 밖 재료 사례에서 답을 들은 비율이
Ella 4/5·Lucas 1/6 로 줄었다 / 이해 확인이 두 문장일 때 '이해'가 든 뒤 문장만 남아 반쪽이 된 턴 3 / 확인 질문이 다시 쓴 뒤에도 청하는·알리는 끝으로 남은 턴 6 /
두 물음 판별이 '…확인하고 싶습니다'를 두 물음으로 잘못 잡음.

## §55. P16-1e 판정 반영 — 마무리 질문의 대상은 코드가 정함 · 이해 확인 두 문장 · 확인 질문을 직접 묻는 꼴로 · 두 물음 판별 수정 (2026-11-24)

검토자 판단: 마무리 턴 반복은 해결. P16-1 의 마지막 다듬기 네 가지만 고치고 2코치(Ella·Daniel — push 전 점검 규칙의 말투 조합)로 확인한 뒤 push 판단.

- **마무리 질문의 대상**(`wrap_target`) — 그 사례의 결과 칸이 안 찼으면 결과 · 결과가 찼고 이 영역에서 팀 밖을 물은 마무리 질문이 두 번 미만이면 팀 밖으로 이어졌는지
  (옮길 수 있는 기준·절차·양식·도구가 없는 일이면 팀의 방식이 됐는지를 물어도 된다고 알린다 — 그때는 팀 밖 횟수로 세지 않는다. 횟수는 나간 질문에 팀 밖 낱말이 있을 때만 는다) ·
  두 번을 채웠으면 팀의 방식이 됐는지. 이미 들었거나 모른다고 한 것이면 이해 확인만 하고 닫는다. 지시문에는 정한 대상 하나만 넣는다(기록 `target`).
- **이해 확인** — 모델이 두 문장으로 쓰면 둘 다 남긴다. 세 문장 이상이면 '이해'가 든 문장과 그 바로 앞 문장만(기록 `first_cut`). 모델이 쓴 알림 문장은 종전대로 지운다.
  문장 머리의 '이번 사례에서 / 이 사례에서'는 뗀다(마무리 턴).
- **확인 질문을 직접 묻는 꼴로**(`to_direct`) — '-는지/-인지' 뒤에 청하는 말·알리는 말·궁금하다는 말이 온 꼴이면 다시 쓰지 않고 바로 바꾼다.
  바꾸는 일은 P15 의 `turn_checks.request_to_direct` 가 하고, 끝말을 코치 말투의 청하는 말로 맞춰 넘긴다(끝말이 아니라 코치 말투를 따르게 — 합쇼체 코치에 '…나요?'가 나가지 않게).
  그 함수가 다루지 않던 끝말('여쭤볼게요', '확인하고 싶습니다')은 새 경로 안에서 받는다 — `turn_checks` 는 고치지 않았다(운영 경로 그대로). 그 꼴이 아닌 청하는 끝은 종전대로 한 번 다시 쓴다.
- **두 물음 판별** — 보조 용언('싶-', '있-', '계시-', '나서') 앞의 '-고'는 물음을 잇는 말로 보지 않는다('확인하고 싶습니다', '운영하고 있습니까').
- 회귀 도구 `--v2`: 0이어야 하는 것에 기존 경로로 떨어진 턴·물음표가 잘못 붙은 문장을 더하고, 마무리 질문의 대상·이해 확인에서 문장을 지운 턴·확인 질문이 묻는 꼴이 아닌 턴을 낸다.

**2코치 p16v2f**(2026-11-24, 1390071, Ella·Daniel, 조직관리·사람관리, 코치 $0.0852 + 시뮬 리더 $0.0172) 빈 턴·서버 오류·형식미해결·깨진 문장·누설(가드)·
기존 경로로 떨어진 턴·잘못 붙은 물음표 0. 린트 누설 1건(Ella 사례 중간 턴 '…가장 무겁게 남은 것은 무엇이었나요?' — 패턴 '남은 (것|질문)').
마무리 턴 18개 모두 세 토막, 첫째 토막이 반쪽인 턴 0, 확인 질문이 묻는 꼴이 아닌 턴 0(직접 묻는 꼴로 바꾼 것 6). 마무리 질문의 대상은 결과 12 · 팀 밖 8.
팀 밖 재료가 있는 사례에서 답을 들은 비율 Ella 3/6 · Daniel 3/5. 팀 밖 질문은 낱말로 센 것이 Ella 2 · Daniel 2, 뜻으로 보면 4 · 3('다른 교육팀', '팀 안에서만'은 세지 못함).
p50 4.0초(두 코치), p95 5.3 · 5.5초. 한 턴 두 물음 4 · 6.

## §56. P16-1 을 닫으며 — 판정과 배포 (2026-11-25)

검토자 판정(P16-1e): push 승인. 린트 1건은 오탐으로 판정 — 누설이 아니다. 구현하며 정한 것들(대상 정하기 · 코치 말투로 맞춘 직접 묻는 꼴 변환과 그 범위 ·
보조 용언 앞 '-고' · '이해'가 든 문장이 없을 때 앞의 두 문장 · 머리말 떼기는 마무리 턴만)은 모두 인정. 추가 수정·시뮬 없음. P16-1 은 여기서 닫는다.

- 13cbb07 · 0f69c14 · c1de9bc · 361cbce · bc502d8 · 00f86c0 · 3b42666 · 1390071 여덟 커밋을 `tools/push_approved.sh` 로 push(2026-11-25 09:43 KST, 55415bc..1390071). Render 루트 응답의 commit 이 1390071 로 바뀐 것을 확인했다(09:45).
- 새 경로는 환경 변수 `FM_COACH_V2=1` 일 때만 켜진다 — push 로는 운영 동작이 바뀌지 않는다. 값은 사용자가 Render 에 직접 넣는다(이 저장소 쪽에서 건드리지 않는다).
- 남은 것은 §27 의 '다음 묶음 후보 — 추가(2026-11-25 P16-1e 판정)' 일곱 줄. 지시 전에는 고치지 않는다.
- 묶음의 흐름: P16-0 가림 비교(실제 0 · 새 방식 Haiku 6 · Sonnet 3) → P16-1 스위치 뒤 구현 → 판정 다섯 번(반응은 코드가 정함 → 두 턴에 한 번·마무리 세 토막 →
  한 턴 한 물음·팀 쪽 물음 시점 → 둘째 토막 고정 문구·팀 밖 상한 → 질문 대상을 코드가 정함·직접 묻는 꼴). 시뮬은 Lucas 1회 세 번, 6코치 1회, 2코치 두 번.


## §57. P16-2 — 실세션(11/25 Lucas 조직관리, 새 방식) 판정 반영: 되받기 제거 · 사례당 한 번 · 이해 확인 단문 · 라포·영역 정의의 받는 말 (2026-11-25, 시뮬 미실행)

사용자 판정(11/25 운영 1390071, `FM_COACH_V2=1`): 변화가 체감되지 않는다 · 앵무새처럼 똑같이 되풀이한다 · 마무리 이해 확인이 지나치게 길고 나열식이다.
전문은 `.fm_work/sim/real_20261125_lucas_org.md`.

**0단계 a) 실세션 집계**(`.fm_work/p16/stage0_a.py`): 사례 중간 턴 10개 가운데 질문으로 바로 시작한 턴은 1개. 직전 답을 되받으며 시작한 턴은
내용 낱말 2개 이상 겹침 기준 5개(읽어서는 6개). 팀 밖 물음은 사례 1에 2번, 사례 2에 3번(같은 답 다시 묻기까지 4번). 마무리 이해 확인은 28어절·3토막 / 12어절·1토막 / 43어절·4토막.

**0단계 b) 같은 13개 지점에서 P16-0 새 방식(B, Haiku) 그대로 실행**(`tools/p16_compare.py --auto organization_management --no-sonnet`, $0.0055,
`.fm_work/sim/p16_2_side_by_side.md`): B 도 질문을 낸 7곳 가운데 6곳에서 답을 되받으며 시작했고(19~49어절·2~4문장) 13곳 가운데 6곳은 '[닫음]'이었다.
11/23 비교 실험의 B 출력도 질문을 낸 10곳 모두 답을 옮기며 시작했다 — **되받기는 운영 경로에서 덧붙인 차이 때문이 아니라 '반응 한 문장 + 질문' 방식에서 나온다.**

운영 경로와 P16-0 의 차이: ① 입력에 '아직 덜 들은 것'(칸 이름) 줄 ② 코치가 한 말은 마지막 12개·300자까지 ③ 반응을 붙일지·사례를 닫을지를 코드가 정함
(P16-0 은 모델이 정함) ④ 반응 지시가 '되풀이하지 않는다'에서 '리더 낱말을 일부 써도 된다'로(P16-1b), 반응이 없는 턴에는 앞 절 금지 줄이 없었음
⑤ 첫 두 중간 턴은 팀 쪽 물음 제외 ⑥ 질문 꼴 지시(직접 묻는 끝·허락/고르기 금지·같은 끝 금지)와 한 번 다시 쓰기 ⑦ 안쪽 낱말 금지 ⑧ 출력 다듬기 ⑨ 마무리 턴.
질문을 좁힌 것으로 보이는 것(나란히 읽은 근거뿐, 확정 아님): ①(실제 중간 턴 10개 중 4개가 '어떤 기준으로', B 는 0개) · ③의 닫기(B 가 닫겠다고 한 자리에서
운영은 계속 물어야 했고 그 자리에 팀 밖 물음이 되풀이됐다). 수정안은 제안만 했다 — 적용은 판정 뒤.

**1단계 수정**(`services/coach_v2.py`, `routes/diagnoses.py`):
1. 되받기 — 반응은 리더가 쓰지 않은 말로 여덟 어절 이하, 직전 답과 내용 낱말 셋 이상 겹치거나 들은 말을 전하는 꼴이면 지운다(`REACT_SHARED_MAX` 5→3,
   `REACT_MAX_EOJEOL` 12→8, `_HEARD_RE`). 쉼표로 질문 앞에 붙여 쓴 반응은 반응 문장으로 갈라 같은 규칙을 건다. 질문 안에서 리더 답을 옮긴 부분은 여섯 어절 이하
   (`turn_checks.borrowed_run` — P15b 기준) — 넘거나 들은 말을 전하는 절로 시작하면 한 번 다시 쓰고, 그래도 그러면 앞 절을 뗀다(`echo_issue`·`strip_front`).
   지시문: 질문을 묻는 말로 바로 시작하라는 줄을 반응이 없는 턴에도 넣었다.
2. 사례당 한 번 — 팀의 방식이 됐는지·팀 밖으로 이어졌는지를 물은 것을 사례 원장 `v2_asked` 에 적는다(`asked_kinds`, 낱말 기준 — '다른 과정'·'운영부서'·
   '공식 기준'·'다른 교육팀' 포함). 물은 것은 중간 턴 지시문과 마무리 대상(`wrap_target`)에서 빠진다. 물을 것이 남지 않으면 마무리 턴을 내지 않고
   (`wrap_skip`, 기록 `v2_skip`) 넘김말로 다음 주제로 간다. 이해 확인만 따로 내보내던 경로(`wrap_confirm`)는 없앴다.
3. 이해 확인 — 한 문장 · 스무 어절 이하 · 쉼표나 이음 어미로 세 토막 이상 잇지 않음(`summary_issue`·`summary_parts`). 한 번 다시 쓰고, 그래도 그러면
   이해 확인을 빼고 [고정 알림 문구 + 확인 질문]만 낸다(`sum_drop`). 두 문장 허용(P16-1e)은 철회.
4. 라포·영역 정의 — 새 방식이 켜져 있을 때만: 짧은 답·낱말 나열 답에 리더 말을 그대로 받는 전용 호출과 '{리더 답}, 알겠습니다.' 조립을 쓰지 않고 고정 받기로,
   그 밖의 라포 받는 말은 열 어절 이하·리더 말을 옮기지 않은 것만(`rapport_receive_ok`). 영역 정의 답은 한마디 요지로(`render_align_gist`, 열다섯 어절 이하,
   리더 문장을 이어서 세 어절 넘게 옮기지 않음 — 떨어지면 종전의 고정 받기).
걸린 것이 여럿이면 사유를 함께 넘겨 한 번만 다시 쓴다(`turn_issues` — 턴당 다시 쓰기 한 번은 그대로).

정한 것: 라포·영역 정의 쪽 수정은 스위치(`FM_COACH_V2=1`) 뒤에 두었다(스위치를 끄면 종전 그대로) · 마무리 턴에 질문이 없으면(모델이 물을 것이 없다고 봄 포함)
턴을 내지 않는다 · 마무리 턴을 건너뛴 사례도 되짚는 받는 말 없이 넘김말로 넘어간다 · 쉼표로 붙여 쓴 반응을 가르는 것.

알아 둘 것: P15b 기준(이어진 구간)으로 재면 실세션의 되받는 앞 절 세 개는 구간이 3어절(절 길이 6어절)이라 코드 확인에는 걸리지 않는다 — 그 꼴은 지시문으로만 막는다.

시뮬 준비: 프로필 `tools/sim_profiles/detail_team_lead.json`(실제 사용자형 팀장 — 두세 문장·수치·절차, 초반 라포는 짧고 퉁명스럽게. 사례의 한 일·결과에 수치·순서를
넣어 다시 씀), `regression_check.py --profile` 과 P16-2 집계(되받으며 시작한 턴 · 한 사례에서 같은 것을 다시 물은 횟수 · 이해 확인 어절 수 · 건너뛴 마무리 턴 ·
라포·영역 정의 턴 전체). 지난 시뮬의 리더 답은 길이는 실세션과 비슷했고(중앙 30~31어절 대 34어절) 숫자가 든 답이 거의 없었다(38~39개 중 0~1개).

**시뮬(Lucas 조직관리·사람관리 1회)은 아직 돌리지 못했다** — 실행이 작업 환경의 권한 단계에서 거부됐다. 명령:
`FM_PREWARM=0 python tools/regression_check.py p16_2a --v2 --coaches 6 --profile tools/sim_profiles/detail_team_lead.json`.
테스트 1044 passed / 0 failed / 0 error (+2 skipped). 스위치를 켠 스텁 대화 테스트 31개 통과.

## §58. P16-2 판정 반영 — 걷어내기: 칸 이름 입력 삭제 · 중간 턴은 질문만 · 앞 절 · 모델의 닫기 제안 · 다시 쓰기 줄이기 (2026-11-25)

검토자 판정: 0단계 결과 인정. 602e3e9 의 수정(되받기 삭제 조건 · 두 번 묻지 않기 · 이해 확인 단문 · 라포·영역 정의)은 유지하고, 규칙을 더 얹지 않고 걷어낸다(98da776).

1. 사례 중간 턴 입력에서 '아직 덜 들은 것'(칸 이름) 줄을 뺐다(`build_user(with_missing=False)` — 마무리 턴 입력에는 그대로).
2. 사례 중간 턴은 질문만 — 반응 문장, 반응을 붙이는 순번(`reaction_allowed`), 영역 안 반응 기록(`v2_reacts`)을 없앴다. 지시는 질문 한 문장·방금 한 답의 구체적인
   대목 하나를 짚어서. 평서문이 나오면 지운다(`stmt_cut` — 쉼표로 질문 앞에 붙여 쓴 것도 갈라서).
3. 질문 앞 절 — 직전 답과 내용 낱말 둘 이상 겹치는 앞 절이 있으면(`echo_issue` 의 front, `FRONT_SHARED_MAX`) 한 번 다시 쓰고, 남으면 앞 절을 뗀다.
   지시문: 리더 답에서 가져오는 것은 명사구 하나, 네 어절 이하.
4. 닫기를 모델이 제안할 수 있다 — 사례 중간 턴 호출이 닫음 표지를 내면 기록 'close'. 그 사례의 꼬리 답이 둘 이상이고 행동 칸이 찼을 때만(`can_close`)
   상태 기계가 받아 마무리 단계로 넘긴다(`_v2_try_mid` → `_v2_try_wrap` — 물을 것이 없으면 넘김말로 바로 다음 주제). 사례 원장에 `close_by: model`.
   영역 예산·사례 최대 턴은 그대로. 이를 위해 일반 사례·승격한 훑는 사례의 중간 턴 호출을 상태 기계 안으로 옮겼다(다음 사례의 여는 질문 준비가 그 뒤에 있다).
5. 사례 중간 턴의 다시 쓰기 사유는 허락을 구하는 끝과 질문 문장 둘(`two_q`)만(그리고 3의 앞 절·이미 물은 것을 다시 물음). 한 문장 안의 두 물음·같은 끝맺음·
   청하는 끝·고르기·예아니오는 다시 쓰지 않는다. 마무리 턴의 다시 쓰기는 그대로.

정한 것: 닫기 제안의 조건이 안 되는 턴에는 지시문에 그 길을 열어 주지 않는다(제안을 받고 나서 한 번 더 부르는 대신 — 호출 수가 늘지 않는다).
길이 없는데 닫음 표지가 나오면 확인 탈락으로 한 번 다시 쓴다. 질문 꼴 지시문의 줄(물음 하나·직접 묻는 끝·같은 끝 금지)은 그대로 두었다 — 걷어낸 것은 다시 쓰기뿐이다.

**확인 1 — 실세션 답으로 다시 돌리기**(`tools/p16_compare.py --auto organization_management --replay --tag p16_2b`, 호출 21회 $0.0081,
`.fm_work/sim/p16_2b_replay.md`). 상태는 실세션 흐름을 따랐다(이미 물은 것·중간 턴 순번은 11/25 의 실제 턴으로 셈, 닫기 길은 꼬리 답 둘 이상인 자리에만).
- 사례 중간 턴 자리 10곳: 질문 9 · 닫음 1(사례 2의 넷째 자리). 나간 질문 9개 가운데 리더 답을 되받으며 시작한 것은 0.
- 다만 처음 쓴 것은 9개 가운데 8개가 걸려 다시 썼고(앞 절 4 · 들은 말을 전하는 절 3 · 허락 꼴 2 · 질문 문장 둘 1 — 겹침 포함), 다시 쓴 뒤에도 6개는 앞 절을 코드로 뗐다.
- 마무리 턴 자리 3곳: 2곳은 물을 것이 남지 않아 마무리 턴 없음(실세션에서 이미 팀의 방식·팀 밖을 물은 사례), 1곳은 이해 확인이 다시 써도 길어 빠지고 [고정 문구 + 확인 질문].
- 라포 3턴은 고정 받기(리더 말을 옮기지 않음), 영역 정의 받는 말은 한마디 요지 한 문장이 첫 호출에 통과.
- 남은 것(고치지 않음): 허락 꼴이 남은 턴 1(다시 쓰기를 앞 절에 썼다) · 한 문장에 물음 둘·셋인 턴 3(다시 쓰지 않기로 한 것) · 다른 사례에서 나온 말을 끌어온 질문 1 ·
  앞 절을 뗀 뒤 방금 한 답이 아니라 앞선 답의 대목을 묻는 질문 1 · 끝맺음이 청하는 말로 쏠림(9개 중 6개) · 기록의 남은 꼴(again)이 앞 절을 뗀 뒤에도 남아 있는 것 1(기록만 틀림).

**확인 2 — 시뮬 1회**(p16_2b, 98da776, Lucas × 실제 사용자형 팀장 × 조직관리·사람관리, `regression_check.py p16_2b --v2 --coaches 6 --profile tools/sim_profiles/detail_team_lead.json`).
코치 $0.0408 + 시뮬 리더 $0.0082 = $0.0490. p50 4.3초 · p95 6.6초 · 최대 6.6초. 리더 턴 43, 세션 완료.
- 빈 턴 0 · 서버 오류 0 · 형식미해결 0 · 깨진 문장 0(도구 기준) · 누설 0(가드·린트). 기존 경로로 떨어진 턴 1(마무리 턴 초안이 두 번 다 누설 검사에 걸림 — 나간 말에는 없음).
- 사례 10개: 닫힌 사유 모델 제안 3 · 턴 상한 1 · 훑는 사례 6. 조직관리 리더 턴 11(p16v2f 는 14), 사람관리 24(같음).
- 중간 턴 16개 가운데 직전 답을 되받으며 시작한 턴 0. 한 사례에서 같은 것을 다시 물은 횟수 0. 마무리 턴 9개 모두 세 토막, 이해 확인 10~20어절 한 문장(뺀 것 0).
- 다시 쓴 턴 17/25(중간 턴 13/16 — 앞 절 10 · 앞 절+질문 문장 둘 1 · 들은 말을 전하는 절 1 · 허락 꼴 1, 마무리 턴 4/9 — 이해 확인 길이). 앞 절을 코드로 뗀 중간 턴 11.
- 라포 3턴은 고정 받기. 영역 정의 받는 말은 조직관리에서 두 번 다 떨어져(옮김 · 길이) 고정 받기, 사람관리는 통과.

남은 것(시뮬 뒤 고치지 않음 — 목록만):
- 앞 절을 뗀 뒤 문장이 깨지거나 가리키는 말을 잃은 질문: '아니면 이번 개편 안에서만 쓰고 끝내셨는지 어떻게 진행하셨습니까?'(깨진 문장 — 도구는 못 잡음) ·
  '교육생이나 다른 팀원들은 어떻게 받아들였습니까?'(무엇을인지 없음) · '그 확인을 어떤 기준으로 하셨는지 …' · '어떤 기준으로 6시간을 4시간으로 나누셨는지 …'.
- 처음 쓴 것이 거의 매번 앞 절로 시작한다(중간 턴 16개 중 12개) — 지시문으로는 막히지 않고 다시 쓰기·떼기로 막고 있다. 지연은 줄지 않았다(p50 4.3초).
- '어떤 기준으로'를 묻는 중간 턴 5/16 — 칸 이름 줄을 빼도 남았다(확인 1 에서는 9개 중 2개).
- 마무리 확인 질문이 방금 들은 답을 되묻는 꼴 2('…쓰이고 있다는 말씀이 맞습니까?', '…적용하게 하셨다는 말씀이 맞습니까?').
- 모델 제안으로 닫힌 사례 가운데 하나는 마무리 턴이 누설로 떨어져 결과를 묻지 못하고 리더 턴 3에서 닫혔다.
- 조직관리의 훑는 사례가 첫 사례와 같은 일을 다시 다뤘다(시뮬 리더가 같은 사례를 다시 꺼냄 — 네 턴).
- 한 문장 두 물음 2(다시 쓰지 않기로 한 것) · 끝맺음 '주시겠습니까' 7/25 · 팀 밖 재료 사례 5개 중 답을 들은 것 2.
테스트 1045 passed / 0 failed / 0 error (+2 skipped). 낡은 P16-1 테스트 네 개에서 걷어낸 동작(반응·중간 턴 다시 쓰기)을 단언하던 문장 39개를 지웠다.

## §59. P16-3 — 코치 턴 모델 비교 (2026-11-25, 제품 코드 수정 없음)

P16-2 실세션 재실행을 사용자가 읽고 판정: 되받기는 사라졌지만 딱딱하다(특히 사례 1) · 짧고 맥락 없는 질문 · 두세 가지를 한꺼번에 묻는 질문 · 말하지 않은 것을 전제로 한 질문 ·
퉁명스러운 답에 '네.'로 넘어가는 초반. 지금 모델(Haiku)은 처음 쓴 질문이 대부분 되받는 앞 절로 시작해 코드로 잘라 내고 있다. 사용자가 대화 모델을 올리는 데 동의.

`tools/p16_3_models.py` — 11/25 실세션의 17곳(라포 3 · 영역 정의 1 · 사례 13)에서 같은 지시문·같은 입력(그 시점까지의 대화 전체)으로 Haiku(H)와 Sonnet(S)이 쓴 것을
다듬지 않고 나란히 놓았다. 산출: `.fm_work/sim/p16_3_blind.md`(가림 판) · `p16_3_key.md`(정답표·집계·읽어서 판정한 것) · `p16_3_raw.json`. 비용 $0.1509(H 0.0076 + S 0.1433).

| 항목 | H | S |
|---|---|---|
| 직전 답을 되받으며 시작(읽어서) | 9 / 11 | 3 / 13(마무리 자리 제외) |
| 한 턴에 물음 둘 이상(읽어서) | 6 | 4 |
| 말하지 않은 전제(나간 말) | 2 | 0(낱말이 어긋난 곳 2) |
| [닫음] | 6(사례가 막 시작된 자리 1 포함, 이유에 수준 이름·다른 사례 내용) | 1 |
| 라포·영역 정의에서 받는 말만 썼는가 | 0 / 4 | 4 / 4 |
| 사례 지점 평균 어절 | 26.7 | 16.6 |
| 지연 중앙값 / 최대(사례 지점) | 1.26 / 1.97초 | 2.02 / 5.5초 |
| 사례 지점 턴당 비용 · 150턴 환산 | $0.00054 · $0.08 | $0.01026 · $1.54 |

정한 것: 라포는 받는 말만 쓰게 하고 이어질 고정 질문을 입력으로 알려 줌 · 사례 지점의 대화 전체에서 지금 다루는 일이 시작된 코치 질문에 표시를 붙임.
Sonnet 을 코치 턴에 쓸 때 운영 경로에서 바꿔야 할 것과 예상 지연은 보고에 적었다 — 구현하지 않았다.

## §60. P16-4 — 코치의 말을 Sonnet 으로(스위치 뒤) (2026-11-25)

근거는 P16-3 비교(§59). 스위치 `FM_COACH_MODEL=sonnet` — `FM_COACH_V2=1` 위에서만 동작하고, 끄면 지금 그대로다(`coach_v2.sonnet()`). 커밋 0e89a96.

- Sonnet 이 쓰는 것: 라포의 받는 말 · 영역 정의 답의 받는 말(`render_receive_s`) · 사례 중간 턴 · 마무리 턴(`render_s`). 슬롯 판정·사례 정리·영역 요약은 종전 모델.
- 지시문은 P16-3 실험의 것(`S_COMMON`·`S_KIND`). 입력은 그 사례의 대화와 영역 정의·하위역량·수준 기준 — 이 영역에서 코치가 한 말 목록과 '덜 들은 것' 줄은 주지 않는다.
- 뒤처리는 최소: 누설 검사 · 말투 검사 · 안쪽 표지 떼기 · 팀의 방식/팀 밖은 사례당 한 번(다시 물으면 한 번 다시 쓰고, 마무리 턴은 그래도 그러면 내지 않는다) ·
  이해 확인 한 문장 스무 어절(한 번 다시 쓰고 그래도 길면 뺀다) · 라포·영역 정의에서 질문을 덧붙였으면 받는 말만 · 닫음 표지(조건은 P16-2 그대로, 이유 줄은 기록에만).
  한 번 다시 쓰는 것: 리더 답을 옮긴 앞 절이 여섯 어절 초과(떼지 않는다) · 질문 문장 둘 · 코치 말의 '저희'.
  하지 않는 것: 앞 절 떼기 · 반응 순번 · 청하는 끝/같은 끝맺음/고르기 다시 쓰기 · 평서문 지우기.
- 지연: 사례 중간 턴의 Sonnet 호출을 슬롯 판정과 동시에 시작한다(`_v2_spec_mid`, `spec_ok` — 마무리 질문의 답이 온 턴·턴 상한·예산·마지막 질문 자리·아직 올리지 않은
  훑는 사례는 부르지 않는다). 판정 결과 중간 턴이 아니면 버린다(기록 `v2_spec: used | discarded`). 마무리 턴은 순차 그대로.

정한 것: 마무리 턴의 대상(결과·팀 밖·팀의 방식)은 Sonnet 경로에서 코드가 정하지 않는다(지시문이 P16-3 의 것) — 영역당 팀 밖 두 번 상한과 팀 쪽 물음의 시점(세 번째 중간 턴부터)도
걸지 않는다 · 이해 확인의 '세 토막' 판별은 걸지 않는다(길이·한 문장만) · 라포의 다음 질문은 늘 정해진 문구(첫 턴은 예비 되물음), 리더가 동의만 한 답은 종전 길 ·
버리는 선행 호출도 끝까지 돌게 둔다(끊으면 쓴 토큰이 사용량 기록에 남지 않는다) · 선행 호출의 닫기 조건은 판정 전의 칸 상태로 본다 · 다시 쓴 뒤에도 질문 문장이 둘이면 그대로 둔다.

**확인 1 — 실세션 답으로 재실행**(`p16_compare.py --replay --coach-model sonnet --tag p16_4`, 호출 20회 $0.0988, `.fm_work/sim/p16_4_replay.md`):
라포 3곳·영역 정의는 받는 말만 나옴. 사례 중간 턴 자리 10곳 — 질문 9 · 닫음 1(이유 줄은 기록에만). 다시 쓴 것 1(옮긴 앞 절 여섯 어절 초과).
9개 가운데 8개가 짧은 앞 절(3~7어절)로 시작하고 그중 5개는 직전 답과 내용 낱말이 둘 이상 겹친다. 반응 문장 0. 한 문장 두 물음 3. 평균 15.2어절.
마무리 자리 3곳 — 2곳은 이미 물은 것을 다시 물어 턴 없이 넘어감, 1곳은 이해 확인 9어절 + 고정 문구 + 질문.

**확인 2 — 시뮬 1회**(p16_4, 0e89a96, Lucas × 실제 사용자형 팀장 × 조직관리·사람관리): 코치 $0.3010 + 시뮬 리더 $0.0097 = $0.3107. 5영역 환산 약 $0.75(Haiku 는 약 $0.10).
- 빈 턴 0 · 서버 오류 0 · 형식미해결 0 · 깨진 문장 0 · 누설 0 · 기존 경로로 떨어진 턴 0. 리더 턴 48, 완료.
- 다시 쓴 턴 14/31 — 옮긴 앞 절 여섯 어절 초과 11(그중 1은 이미 물은 것과 겹침) · 이미 물은 것 1 · 이해 확인 길이 1 · 질문 문장 둘 1. 다시 쓰고도 남은 것 3(앞 절).
- 선행 호출: 쓴 것 19(중간 턴 18 + 닫기 제안 1) · 버린 것 1. 판정 뒤 더 기다린 시간 중앙 1.61초.
- 지연: 전체 p50 4.2 · p95 7.5 · 최대 7.9초. 사례 중간 턴 p50 3.1 · p95 7.5(다시 쓰지 않은 턴 2.8, 다시 쓴 턴 6.3) · 마무리 턴 p50 4.6 · p95 6.8.
- 사례 9개: 턴 상한 3 · 모델 제안 1 · 훑는 사례 5. 모두 마무리 턴을 거침(이해 확인 8~14어절).

남은 것(시뮬 뒤 고치지 않음): 중간 턴 22개 가운데 20개가 앞 절로 시작하고 12개는 직전 답과 내용 낱말 둘 이상 겹침(여섯 어절 이하는 손대지 않기로 한 것) ·
반응 문장은 하나도 없음 · 끝맺음 '주시겠어요' 16/31(Lucas 의 다른 턴은 '-습니까') · 한 문장 두 물음 5 · 코치 말의 '우리 팀' 2('저희'만 잡는다) ·
마무리 턴의 이해 확인이 이해했다는 꼴이 아닌 것('…이해가 맞습니다', '…확인했습니다', '…하셨군요') · 마무리 질문이 허락을 구하거나('확인해도 될까요') 알림을 한 번 더 넣은 것 ·
고르기와 물음이 섞여 어색한 질문 1 · 팀 밖 답을 이어 물은 질문이 '같은 것을 다시 물음'으로 세어짐 1.
테스트 1046 passed / 0 failed / 0 error (+2 skipped). 스위치를 켠 스텁 대화 테스트 31개 통과.

## §61. P16-2 ~ P16-4 묶음의 판정과 배포 (2026-11-25)

검토자 판정(P16-4): push 승인. 구현하며 정한 것들(§60 의 '정한 것')은 모두 인정. 추가 수정·시뮬 없음.

- bc9da46 · 602e3e9 · 98da776 · 47b473c · d44884c · 0e89a96 · cf8767e 일곱 커밋을 `tools/push_approved.sh` 로 push(2026-11-25 16:51 KST, 1390071..cf8767e).
  미push 목록이 승인 목록과 순서·개수까지 같은 것을 스크립트가 대조했다.
  Render 루트 응답의 commit 이 cf8767e 로 바뀐 것을 확인했다(16:53 KST).
- **push 전 2코치 점검은 이번에 생략했다(검토자 판단).** `FM_COACH_MODEL` 스위치가 꺼져 있으면 운영 경로가 바뀌지 않는다 — Sonnet 경로는 사용자가 Lucas 로 직접 확인한 뒤
  해요체·합쇼체 코치 점검을 한다. 대화 쪽 수정은 push 전에 해요체·합쇼체 코치 각 1명 이상으로 점검한다는 규칙(CLAUDE.md)의 예외로, 이 묶음에 한한다.
  (`FM_COACH_V2=1` 이 켜진 운영에서는 P16-2 의 걷어내기 — 중간 턴은 질문만·앞 절 떼기·모델의 닫기 제안 — 가 Haiku 경로에 적용된다. 이 경로의 점검은 Lucas 시뮬 p16_2b 한 번이다.)
- 환경 변수(`FM_COACH_V2`, `FM_COACH_MODEL`)는 사용자가 Render 에 직접 넣는다(이 저장소 쪽에서 건드리지 않는다).
- 남은 것은 §27 의 '다음 묶음 후보 — 추가(2026-11-25 P16-4 판정)' 일곱 줄. 지시 전에는 고치지 않는다.


## §62. P17 — 모든 하위역량이 자기 질문을 받게 하기(새 방식에서만) (2026-12-01)

P17-0 원인 확인(12/1 운영 Lucas 성과관리, V2 + Sonnet): 사례 셋(리더 답 5·6·4)만 묻고 영역이 닫혀 문제해결·실행력은 여는 질문도 받지 못했다. 예산(18턴 중 15턴)이 아니라
사례를 닫을 때 매핑이 strong 근거를 준 하위역량을 '물은 것'(`asked_subs`·`covered`)으로 기록하고, 영역 종료·훑는 대상·예약이 그것을 기준으로 삼는 규칙 때문이었다.
로컬 시뮬 원장 8개 영역 모두에서 영역당 1~3개 하위역량이 자기 질문 없이 물은 것으로 처리돼 있었다. 분석은 같은 `asked_subs` 를 읽어 그 하위역량을 대화 전체에서 근거를 찾아 채점한다.

사용자 결정: 역량 이름을 알리지 않고 화제를 바꾸는 여는 질문으로 넘어간다 · 시간 60 : 깊이 40, 영역당 +5분까지. 검토자 판정: 예약은 하위역량당 2턴으로 통일(가).

구현(`FM_COACH_V2=1` 일 때만 — `bei_engine.own_mode()`. 끄면 종전 규칙 그대로, 커밋 d53233c):
1. 자기 질문 원장 = `anchored_subs`(여는 질문·훑는 질문을 실제로 낸 하위역량만 적힌다 — 그런 일이 없다고 답한 것 포함. strong 매핑은 적지 않는다). `own_asked()`.
   분석이 읽는 `asked_subs`·`covered` 는 종전대로 적힌다(채점이 달라지지 않는다).
2. 미질문(`unasked`) · 다음 사례(`pick_opener`) · 훑는 대상(`sweep_target`) · 영역 종료(`plan_after_episode`) · 예약(`reserve_turns`)이 모두 자기 질문 원장 기준 —
   모든 하위역량이 자기 질문을 받은 뒤에만 영역을 닫는다. 다 받았으면 strong 근거가 없다고 다시 훑지 않는다.
3. 깊이 배분: 깊은 사례는 영역의 앞 둘(사례 상한 6턴까지 — `episode_max` 2), 그 뒤 하위역량은 짧은 사례 — 여는 답 + 꼬리 답, 그 자리에서 '남은 예산 − 예약'이 1 이상이고
   확인할 것이 있으면 마무리 답까지(`short_wrap_ok`, `SHORT_CASE_MAX_TURNS` 3). 짧은 사례는 일반 사례로 올리지 않는다. 예약은 미질문 하위역량 하나당 2턴.
4. 사람관리 예산 24 → 27(`OWN_CHAPTER_BUDGET`). 나머지는 그대로.
5. 짧은 사례의 꼬리 질문은 한 번뿐이라는 사실을 지시문에 한 줄로 알린다(`SINGLE_TAIL_LINE` — 예시 문장 없음).
6. 리더가 앞에서 말한 일을 다시 꺼내면 종전의 '같은 장면' 처리 그대로(다른 일을 한 번 청하고, 없으면 닫는다) — 자기 질문은 받은 것으로 적힌다.
7. 여는 질문·넘김말·영역 첫머리 문구는 손대지 않았다.
8. 회귀 도구: 자기 질문을 받은 하위역량 수 / 전체, 하위역량별 사례·리더 턴·닫힌 사유, 짧은 사례의 꼬리·마무리 질문 목록, 다섯 영역 실행(`--all-chapters`).

정한 것: 자기 질문 원장은 새로 만들지 않고 이미 있는 `anchored_subs` 를 썼다 · 꼬리 질문이 한 번뿐이라는 줄에 '그 한 번으로 리더 본인이 한 행동이 드러나야 한다'를 함께 적었다 ·
짧은 사례의 꼬리 질문은 선행 호출 없이 순차로 부른다 · 시뮬 프로필에 성과관리·일관리·자기관리 사례 여섯 개를 교육팀장 프로필에서 가져와 더했다(한 사례가 하위역량 둘·셋에 걸친다).

**시뮬 1회**(p17, d53233c, Lucas × 실제 사용자형 팀장 × 다섯 영역, V2 + Sonnet): 코치 $0.5062 + 시뮬 리더 $0.0226 = $0.5288. 리더 턴 101, 완료.
- 자기 질문을 받지 못한 하위역량 0(26/26) · 빈 턴 0 · 서버 오류 0 · 형식미해결 0 · 깨진 문장 0 · 누설 0 · 기존 경로로 떨어진 턴 0.
- 영역 리더 턴 / 예산: 조직 16/16 · 성과 18/18 · 사람 27/27 · 일 17/18 · 자기 11/16.
- 짧은 사례 15개: 마무리 질문 나감 6 · 여유가 없어 못 나감 4 · 꼬리 질문 전에 닫힘 5(같은 일을 다시 말함 4 · 사례 없음 1).
- 리더가 앞에서 말한 일을 다시 꺼낸 사례 7 — 다른 일을 한 번 청함 → 같은 일을 또 말해 닫음 4 · 다른 이야기가 나와 짧은 사례로 이어짐 3. 한 번에 리더 턴 2를 쓴다.
- 지연: 전체 p50 3.3 · p95 6.6 · 최대 10.2초(사례 중간 턴 p50 2.5 · 여는 질문 4.4 · 마무리 턴 3.7). 다시 쓴 턴 12/56.

남은 것(시뮬 뒤 고치지 않음): 짧은 사례의 꼬리 질문이 두 가지를 한꺼번에 묻는 일이 잦다(한 턴 두 물음 18 — 꼬리 질문 10개 가운데 다수) ·
마무리 턴의 이해 확인이 빠진 것을 말하는 꼴('…아직 비어 있다고 이해했습니다') · 리더가 기억나지 않는다고 한 것을 마무리 질문으로 다시 물음 · 꼬리 질문과 같은 것을 마무리 질문으로 다시 물음 ·
영역의 뒤쪽 하위역량은 늘 얕다(정의 순서대로라 여유가 앞의 짧은 사례에 먼저 쓰인다) · 같은 일을 다시 말한 사례 4개는 2턴을 쓰고 새 근거가 없다 ·
앞 절로 시작하는 중간 턴 38/42 · 끝맺음 '주시겠어요' 28/56 · 여는 질문 턴 최대 10.2초 · 시뮬 리더가 '이 자료에 따로 적혀 있지 않습니다'라고 답한 것 1(시뮬 쪽 결함).
테스트 1049 passed / 0 failed / 0 error (+2 skipped).

## §63. P18 — 코치 턴 품질 보정: 한 턴 한 물음 · 같은 일 받아들이기 · 짧은 사례 균일 2턴 · 마무리 턴 규칙 (2026-12-01)

P17 시뮬에서 남은 것: 짧은 사례의 꼬리 질문이 두 가지를 한꺼번에 물음(한 턴 두 물음 18) · 같은 일을 다시 꺼낸 7건 가운데 4건은 다른 일을 청하느라 2턴을 쓰고 새 근거가 없었음 ·
여유 턴을 앞쪽 짧은 사례가 먼저 써 뒤쪽 하위역량만 얕음 · 마무리 턴의 이해 확인이 빠진 것을 말하는 꼴. 구현은 새 방식(`FM_COACH_V2=1`)에서만(커밋 cd873a7).

1. 꼬리 질문은 한 턴 한 물음 — P17 에서 덧붙인 '그 한 번으로 리더 본인이 한 행동이 드러나야 한다'를 뺐다(`SINGLE_TAIL_LINE` 은 사실만). 지시문에 한 문장으로 묶지 않는다는 줄과
   '먼저 물을 것은 리더 본인이 직접 한 말·행동'을 넣었다(`ONE_ASK_LINE`). 한 턴 두 물음은 턴 기록(`v2_meta.two_asks`)에 남겨 세션 집계에 넣는다(이것만으로 다시 쓰지는 않는다).
2. 같은 일을 다시 꺼낸 경우 — '그 건은 들었습니다. 그 일 말고 …'로 다른 일을 청하지 않는다. 받아들이고, 앞에서 그 일에 대해 리더가 한 말을 입력으로 넘겨(`prior`)
   지금 하위역량의 눈으로 그 일에서 아직 듣지 못한 것 하나를 묻는다(`PRIOR_LINE`). 그 답을 듣고 닫는다(리더 턴 2, 매핑은 한다). 깊은 사례 자리였어도 2턴에 닫고 다음 하위역량에서 깊은 사례를 다시 연다.
3. 짧은 사례는 균일 2턴(여는 답 + 꼬리 답) — 마무리 질문은 깊은 사례에만(`SHORT_CASE_MAX_TURNS` 2, `short_wrap_ok` 삭제).
4. 마무리 턴(깊은 사례): 이해 확인은 핵심 행동 하나만 담은 짧은 한 문장 · 이어서 확인되지 않은 것 하나를 묻는 질문. 지시문에 금지 넷(빠진 것을 말하는 표현 · 기억나지 않는다고 한 것 ·
   이미 물은 것 · 일어나지 않은 일의 가정). 이해 확인에 빠진 것을 말하는 표현이 있으면 한 번 다시 쓰고, 그래도 그러면 이해 확인을 뺀다(`_SUM_META_RE`, `sum_meta`).
5. 그대로: 자기 질문 원장(`anchored_subs`) · 모든 하위역량이 질문을 받으면 영역을 닫음 · 시뮬 프로필.

정한 것: 한 문장 안의 두 물음은 지시문과 집계로만 다루고 다시 쓰게 하지 않았다(지시가 '금지 + 린트 집계'였다) · 이해 확인의 메타 표현은 코드로도 확인한다 ·
같은 일을 다시 꺼낸 사례의 닫힌 상태는 매핑이 도는 `sweep_done`(끝 표시 `promote_end: repeat`).

**시뮬 1회**(p18, cd873a7, Lucas × 실제 사용자형 팀장 × 다섯 영역, V2 + Sonnet): 코치 $0.5299 + 시뮬 리더 $0.0209 = $0.5508. 리더 턴 99, 완료.
- 자기 질문 26/26 · 빈 턴 0 · 서버 오류 0 · 형식미해결 0 · 깨진 문장 0 · 누설 0 · 기존 경로로 떨어진 턴 0.
- 한 턴 두 물음 5(P17 18). 짧은 사례 15개는 모두 2턴(사례 없음 1개는 1턴). 마무리 턴 10(깊은 사례 10개 전부) — 빠진 것을 말하는 표현 0, 이해 확인 11~17어절(1개는 길어서 뺌).
- 리더가 앞의 일을 다시 꺼낸 답 6 — 판정이 같은 일로 보고 받아들인 것 3(그 사례의 매핑이 그 하위역량에 strong 근거를 준 것 3/3, 꼬리 답에 새 내용이 있었던 것은 읽어서 2/3).
  나머지 3은 같은 일로 판정되지 않아 보통의 짧은 사례로 진행됐다(앞에서 들은 말을 입력으로 받지 못함).
- 영역 리더 턴 / 예산: 조직 16/16 · 성과 16/18 · 사람 26/27 · 일 17/18 · 자기 12/16. 사람관리 리더 답 28개 = 75초/턴으로 35분, 100초/턴으로 47분.
- 지연: 전체 p50 3.5 · p95 5.8 · 최대 10.4초. 다시 쓴 턴 17/61(옮긴 앞 절 여섯 어절 초과 15).

남은 것(시뮬 뒤 고치지 않음): 짧은 사례를 닫는 전환 턴 7곳에 되짚는 받는 말이 붙었다('…하셨군요', '…다는 거네요' — P15 의 전환 턴 받는 말 규칙이 마무리 턴 없이 닫히는 짧은 사례에서 다시 돈다.
그중 하나는 팀원이 한 일을 리더가 한 것처럼 받았다) · 같은 일 판정이 6건 중 3건만 잡음 · 한 턴 두 물음 5(중간 턴 4 · 마무리 턴 1) · 마무리 질문에 말하지 않은 전제 1('어떤 반응을 요청해 두셨습니까') ·
마무리 질문 머리의 군말 1('그렇게 이해한 것이 맞다면,') · 시뮬 리더가 자기 일을 남의 일처럼 답한 것 2(시뮬 쪽 결함) · 앞 절로 시작하는 중간 턴 38/51 · 끝맺음 '주시겠어요' 16/61.
분석(Sonnet)은 예상 비용을 보고하고 승인을 받은 뒤 1회 돌린다. 테스트 1050 passed / 0 failed / 0 error (+2 skipped).


**분석 1회**(검토자 승인, 상한 2.6 USD — p18 시뮬 전문, `sim_leader.py --analyze`, 호출 34: 심층 11 · 검증 22 · 요약 1). 캐시 토큰을 넣은 비용 $1.5523(도구가 찍는 값은 캐시를 빼 $1.0566).
- 근거 측정 25/26, 사례 미확인 1(일관리 디지털 활용 능력 — 리더가 그런 일이 없다고 답함). 게이트 탈락 0, 미탐색 0.
- 수준 분포: Lv.3 16 · Lv.2 9 · 1.0(미확인) 1 · Lv.1 0 · Lv.4 0. 영역 점수: 조직 3.1 · 성과 3.1 · 사람 2.9 · 일 2.8 · 자기 2.6, 종합 2.9(11/23 리포트는 26칸이 모두 2.0/3.0, 종합 3.0).
- 다섯 영역 모두 근거 측정이 2건 이상(4 · 5 · 9 · 4 · 3) — 종합 점수는 공식 표시.
- 2턴 사례 15개: Lv.3 9 · Lv.2 6. 꼬리 질문이 팀원 반응을 물은 4개는 Lv.3 1 · Lv.2 3, 리더 행동을 물은 11개는 Lv.3 8 · Lv.2 3. 근거 인용이 꼬리 답에서 나온 사례 6개.
- 깊은 사례 10개: Lv.3 7 · Lv.2 3. 팀 밖을 물은 답이 근거 인용에 쓰인 곳 0, Lv.4 판정 0(게이트 사유 3곳이 범위가 팀 안이거나 팀 밖으로 넓힌 것이 리더의 행동이 아니라고 적음).
- 리포트 문장: '발언에 없어 추론' 류 0 · '확인되지 않아' 류 3(모두 디지털 활용 능력).
- 분석 점검 도구 경고: 한 사례가 Lv.3 이상을 3칸에 준 것 2건(사람관리 보완 사례 · 일관리 사례 2), 같은 인용이 여러 칸에 쓰여 '(위 사례와 동일)' 표시 19.
표는 `.fm_work/sim/p18_analysis_table.json`(뽑는 스크립트 `.fm_work/p16/p18_analysis_table.py`).

## §64. P19 — 짧은 사례 꼬리 질문 고치기 + 수준 구분 확인 (2026-12-01, push 없음)

근거는 P18 분석(§63): 2턴 사례의 꼬리 질문이 리더의 행동을 물으면 Lv.3 8/11, 팀원의 반응을 물으면 1/4. 측정 25칸이 모두 Lv.2·3 이어서 구분력은 확인되지 않았다.

### 고친 것 (세 가지, FM_COACH_V2=1 경로 — 커밋 9da1a01)
1. **짧은 사례의 꼬리 질문** — 리더 본인이 직접 한 말·행동을 묻고 팀원·상대의 반응·받아들임은 묻지 않는다(`SHORT_TAIL_LINE`). 입력에 그 하위역량의 Lv.2·Lv.3 서술을 따로 주고(`tail_levels_block`), 특정 행동을 했는지가 아니라 어떻게 했는지를 묻게 한다(`TAIL_LEVELS_LINE` — 서술 자료가 있을 때만 넣는다). 질문이 상대의 반응을 묻는 꼴이면 한 번 다시 쓴다(사유 `reaction`, 판별 `asks_other_reaction` = `bei_engine.asks_reaction` + 높임 꼴 보완). 같은 일을 다시 꺼낸 사례의 꼬리 질문에도 적용한다(둘 다 2턴 사례).
2. **마무리 턴** — 그 사례의 리더 답에 팀 밖 낱말이 있고 이 영역의 팀 밖 마무리 질문이 `BEYOND_MAX` 미만이면 줄 하나를 넣는다(`SPREAD_OWN_LINE`: 누가 넓혔는지가 드러나지 않았으면 그 확산에서 리더 본인이 한 일을 묻는다). 드러났는지는 모델이 본다. 그 턴에서는 '이 사례에서 팀 밖을 이미 물었으면 다시 묻지 않는다'에서 팀 밖을 뺀다. 나간 물음은 영역당 팀 밖 횟수에 센다.
3. **짧은 사례를 닫는 전환 턴** — 받는 말 호출 없이 넘김말만(`_close_and_map` 의 `_own_c`).
Haiku 경로에도 같은 세 가지를 넣었다(시뮬은 Sonnet 경로만 돌렸다). 테스트 1053 / 0 / 0 (+2 skipped), `tests/test_p19.py`.

### 수준이 다른 프로필 두 개 (커밋 de00434)
`tools/sim_profiles/high_team_lead.json` · `low_team_lead.json` — 같은 직무(교육팀장), 성과관리·사람관리 하위역량 14개마다 사례 하나, 하위역량별 의도한 수준은 프로필의 `intended`.
- high: Lv.4 다섯 · Lv.3 여덟 · Lv.2 하나. Lv.4 가운데 A형 셋(문제해결·팀워크·인재육성)은 여는 답에 본인이 다른 부서에 제안한 것이 들어 있고, B형 둘(성과지표·의사소통)은 여는 답에 팀 밖에서도 쓴다는 사실만 있다(누가 넓혔는지는 물어야 나온다).
- low: Lv.1 다섯 · Lv.2 여섯 · 사례 없음 셋.
회귀 도구: `--topics`, 짧은 사례의 꼬리 질문 목록과 그중 반응을 물은 수, 전환 턴에 받는 말이 붙은 수, 확산 줄이 들어간 마무리 턴 수.

### 시뮬 (각 성과관리·사람관리, V2 + Sonnet)
| | high × Daniel (p19h) | low × Ella (p19l) | P18 Lucas(수정 전, 5영역) |
|---|---|---|---|
| 0이어야 하는 것 | 모두 0 | 자기 질문을 못 받은 하위역량 3 | — |
| 짧은 사례의 꼬리 질문 / 그중 반응을 물은 것(코드 판별) | 10 / 0 | 6 / 1 | 15 / 5 |
| 전환 턴에 받는 말이 붙은 수 | 0 | 0 | 7 |
| p50 / p95 (초) | 4.2 / 5.6 | 3.9 / 5.6 | — |
| 비용(코치 + 시뮬 리더, USD) | 0.2741 + 0.0078 | 0.1943 + 0.0051 | — |

low 시뮬은 대화가 일그러졌다 — 리더 답의 '과정이 다 끝난 날 회식을 했습니다'가 종료 요청으로 읽혀(`CLOSING_EXPLICIT_KEYWORDS` 의 '다 끝난') 사람관리가 리더 턴 16/27 에서 끝났고 공감·의사소통·인재육성이 질문을 받지 못했다. 시뮬 리더는 사례 없음으로 둔 성과지표 관리가 깊은 사례 자리에 오자 재질문에서 성과평가 사례를 대신 꺼냈다.

### 분석 1회 — high (캐시 포함 $1.3311, 호출 29)
- 수준 분포: 의도 Lv.4 5 · Lv.3 8 · Lv.2 1 → 판정 Lv.4 2 · Lv.3 10 · Lv.2 2. Lv.1·1.0 없음. 영역 점수 성과관리 3.4(행동 3.0) · 사람관리 3.4(행동 3.0).
- Lv.4 가 나온 곳: 팀워크 촉진 · 인재육성(둘 다 2턴 사례, 여는 답에 본인이 다른 부서에 제안한 것이 있었다).
- 한 단계 이상 어긋난 칸 4/14(모두 낮게): 묻지 않아서 2(권한위임 — 꼬리 질문이 점검 시점을 물어 성장 의도·책임 이양이 나오지 않음 / 의사소통 — 2턴 사례라 누가 넓혔는지를 물을 자리가 없었음) · 게이트·판정 2(성과지표 — 본인이 넓힌 것을 말했지만 '본부 간 통합 운영을 직접 한 근거가 없다'며 Lv.3 / 문제해결 — 판정기 주장이 3회 중 2회 Lv.3, 게이트는 주장보다 올리지 않음) · 답이 모자라서 0.
- 분석 비용은 돈 영역 수와 거의 무관했다(심층 분석이 다섯 영역을 모두 돈다 — 2영역 $1.33, P18 5영역 $1.55). 지시의 예상(회당 약 0.7)과 달라 low 분석은 상한 2.6 안에 들어가지 않는다(남은 0.79).

### 새로 본 것 (고치지 않음 — 목록만)
- 종료 낱말 '다 끝난' · 메타 질문 낱말 '근거가' 가 사례 답 안에서 걸린다(P19 이전부터 있던 판별).
- 수정 2 의 '팀 밖 답을 들었다' 판별이 낱말 기준이라 느슨하다 — 줄이 들어간 마무리 턴 3개 가운데 2개는 '팀 밖으로 이어지지는 않았습니다'(부정 답)와 '외부 강사'에 걸렸다(질문에는 영향 없었다). '다른 본부' 같은 말은 못 잡는다.
- 줄이 맞게 들어간 1개(성과지표)는 누가 넓혔는지를 이미 들었는데도 확산 쪽을 한 번 더 물었다.
- 반응 판별 오탐: 리더가 어떻게 알아차렸는지를 묻는 질문을 반응 질문으로 보고 다시 썼고, 다시 쓴 것이 리더 말을 따옴표로 옮긴 예·아니오 꼴이 됐다(low 1건).
- 깊은 사례의 중간 턴은 여전히 팀원 반응을 묻는다(수정 범위 밖 — high 2건, low 2건).
- 시뮬 리더: 사례 없음 하위역량이 깊은 사례 자리에 오면 재질문에서 다른 사례를 꺼낸다(도구 문제).

### [P19 판정] 반영 (2026-12-01, 커밋 39b1aba — push 없음)
사용자 판정: 지금 게이트 기준을 유지한다 — '인사팀장을 찾아가 제안했고 정의서를 같이 썼다' 수준의 답은 Lv.3 이하가 맞다. high 프로필의 성과지표 관리·문제해결 의도한 수준을 4 → 3 으로 고쳐 적었다(이 기준으로 high 는 12/14 일치, 어긋난 둘은 권한위임·의사소통 — 묻지 않아서).

1. **종료·메타 낱말 오판(스위치와 무관)** — `avoidance_detector.detect_closing_intent` · `detect_meta_question`. 종전: 답 전체에 낱말이 한 번이라도 있으면 걸림. 지금: 문장 단위로 보고, 낱말이 든 문장에서 낱말 뒤로 이어진 부분이 지난 일의 서술(받침 ㅆ + 평서 어미 — '겠'·'있'은 제외)이거나 남의 말을 옮긴 꼴('…라고', '…다고')이면 세지 않는다. '다 끝난'은 뒤에 묻거나 확인하는 말('건가요', '거죠', '것 같')이 올 때만. 감사 인사(soft)도 같은 기준. 메타 질문은 낱말이 든 문장이 코치에게 묻는 꼴(물음표 · 묻는 어미 · 궁금하다·모르겠다·믿기 어렵다)일 때만. p19l 에서 걸린 두 문장을 `tests/test_p19.py` 에 넣었고 기존 종료 테스트(`test_p20_avoidance_closing.py`)는 그대로 통과.
2. **짧은 사례의 확산 꼬리 질문** — 여는 답에 팀 밖에서도 쓰인다는 말이 있고 누가 넓혔는지가 없으면(`spread_state == 'heard'`) 하나뿐인 꼬리 질문은 그 확산에서 리더 본인이 한 일(`SHORT_TAIL_SPREAD_LINE`, 이때는 Lv.2·Lv.3 서술 줄과 자료를 넣지 않는다). 영역당 팀 밖 횟수(마무리 질문의 규칙)에는 세지 않는다.
3. **팀 밖 확산 판별** — `spread_state`(none | heard | known), 문장 단위: 팀 밖을 가리키는 말 + 거기서도 쓴다는 뜻('…에서도', '…들도', '…까지', 넓어졌다는 동사) + 부정 문장이 아님 → heard. 그런 문장에 제안·설득·지시 같은 행위가 있으면 known(누가 넓혔는지 들었다 — 마무리 턴에 확산 줄을 넣지 않는다). '외부'는 팀 밖을 가리키는 말에서 뺐고 '본부'를 넣었다. `asked_kinds` 가 쓰는 `_BEYOND_RE` 는 그대로다.
4. **시험용 분석 스위치** — `FM_ANALYZE_PROGRESSED_ONLY=1`(`sim_leader.py --analyze … --progressed-only`): 대화가 없는 영역은 심층 분석·게이트를 부르지 않고 미측정 결과를 쓴다. 기본은 꺼짐(운영은 다섯 영역을 모두 분석).
5. **시뮬 리더** — 사례 없음으로 둔 하위역량은 다음 여는 질문이 올 때까지 계속 없다고 답한다.
테스트 1057 / 0 / 0 (+2 skipped).

**low 재시뮬(p19l2, Ella) + 분석 1회(진행한 영역만, 캐시 포함 $0.5363, 호출 16)**
- 시뮬: 0이어야 하는 것 모두 0, 자기 질문 14/14, 짧은 사례 꼬리 질문 7개 중 반응 0, 전환 턴 받는 말 0, p50 4.1 / p95 8.9, 코치 $0.2237 + 시뮬 리더 $0.0055. '근거가'가 든 사례 답은 다시 나왔고 메타 턴으로 빠지지 않았다. '다 끝난' 문장은 이번에는 리더가 말하지 않아 테스트로만 확인됐다.
- 분석: 의도 1.0(사례 없음) 3 · Lv.1 5 · Lv.2 6 → 판정 1.0 3 · Lv.1 5 · Lv.2 5 · Lv.3 1. 13/14 일치. 어긋난 한 칸은 실행력(의도 2 → 판정 3) — 문제해결 사례(강사 불참을 대체 강사로 수습)가 실행력의 '장애 제거' 근거로 쓰였다(게이트 3회 중 2회 Lv.3). 영역 점수 성과관리 1.7 · 사람관리 1.5 (high 는 3.4 · 3.4).
- 비용: 이번 판정 추가분 $0.7655(상한 1.0), P19 전체 $2.5779(상한 2.8).
- 시뮬로 확인하지 못한 것: 수정 2(짧은 사례의 확산 꼬리 질문)는 low 프로필에 해당 사례가 없어 테스트로만 확인됐다(high 프로필의 성과지표·의사소통 여는 답은 판별에서 heard 로 나온다).

## §65. P17 ~ P19 묶음의 판정과 배포 (2026-12-02)

검토자 판정(P19 판정): push 승인. low 결과 인정(의도와 13/14 일치, 영역 점수 high 3.4 대 low 1.5~1.7). 구현하며 정한 것들(§64 의 '지시와 다르게 정한 것' — 감사 인사 쪽 종료 판별 포함)은 모두 인정. 추가 수정·시뮬·분석 없음(비용 0).

- 0aaaff7 · 6a29527 · d53233c · 1afa58e · cd873a7 · d361813 · fbac45c · 9da1a01 · de00434 · 3d15b81 · 39b1aba · b431756 열두 커밋을 `tools/push_approved.sh` 로 push(2026-12-02 12:14 KST, cf8767e..b431756).
  미push 목록이 승인 목록과 순서·개수까지 같은 것을 스크립트가 대조했다.
  Render 루트 응답의 commit 이 b431756 으로 바뀐 것을 확인했다(12:16 KST).
- **push 전 코치 점검은 P19 시뮬로 갈음했다(검토자 판단).** Sonnet 경로를 합쇼체 코치(Daniel, p19h)와 해요체 코치(Ella, p19l2)로 돌린 두 시뮬이다 — `tools/regression_check.py` 의 요약형 팀장 × 조직관리 + 사람관리 조건이 아니라 high · low 프로필 × 성과관리 + 사람관리였다.
  **Daniel 시뮬(p19h)은 마지막 수정(39b1aba) 이전 코드(제품 코드는 9da1a01)로 돌렸다** — 종료·메타 판별의 문장 단위 변경, 짧은 사례의 확산 꼬리 질문, 팀 밖 확산 판별 손질은 합쇼체 코치로 시뮬되지 않았다. 39b1aba 뒤의 시뮬은 Ella(p19l2) 한 번이다.
  Haiku 경로는 같은 수정이 들어갔지만 시뮬하지 않았다(§27).
- 환경 변수(`FM_COACH_V2`, `FM_COACH_MODEL`)는 사용자가 Render 에 직접 넣는다(이 저장소 쪽에서 건드리지 않았다).
- 남은 것은 §27 의 '다음 묶음 후보 — 추가(2026-12-01 P19 판정)' 네 줄과 '추가(2026-12-02 P19 push 승인)' 네 줄. 지시 전에는 고치지 않는다.

## §66. P20 — 중간 점수(1.5 / 2.5 / 3.5) (2026-12-02, 스위치 FM_HALF_LEVEL=1 뒤, push 없음)

사용자(HR 전문가) 결정: 수준을 0.5 단위로 둔다. 계기는 P19 high 의 Lv.4 두 칸(팀워크 촉진·인재육성) — 3점보다 높고 4점보다 낮다.

**기준(사용자 확정)**
- 1.5 = Lv.1 의 모습이 주로 보이지만 Lv.2 의 핵심 행동 하나가 본인의 행동으로 확인됨. 2.5 = Lv.2 는 충족하고 Lv.3 의 핵심 행동 둘 가운데 하나만 확인됨.
- 3.5 = 팀에 자리 잡은 방식을 본인이 직접 팀 밖으로 넓혔고, 넓힌 뒤의 운영도 본인이 맡음. 조직의 공식 제도·정책은 아님. 넓히기만 하고 운영이 없으면 3.0, 다른 부서가 따라 쓰게 된 경위에 본인의 행동이 없으면 3.0.
- '넓힌 뒤의 운영' = 넓힌 뒤에도 본인이 계속 맡는 일(진행·집계·점검·보완). 넓히는 과정의 설명·안내·교육은 운영이 아니다(P20-1 판정).
- 4.0 = 시범이나 두 부서 사이를 넘어 조직의 공식 제도·정책으로 정해져 퍼짐(게이트 규칙 9 를 '팀 밖 범위'에서 이것으로 좁힘). 1.0(사례 미확인)은 그대로.
- 하위역량별 문장: 성과관리·사람관리 14개 채택(`data/half_levels.py`). 조직관리·일관리·자기관리 12개는 초안(`docs/half_level_criteria_draft_2026-12.md`, 코드에 없음).

**방법 — (가)** 판정기는 정수만 주장하고, 게이트가 '윗 단계 일부 확인' 표시(`upper_partial`)와 근거 인용(`upper_quote`)을 낸다. 점수 = 정수 수준 + 0.5, 저장되는 `level` 은 정수 그대로.
'게이트는 건드리지 말 것'(2026-12-01)은 이 건에 한해 해제됐다. 스위치가 꺼져 있으면 지시문·출력·원장·캐시 열쇠가 종전과 같다.

**구현(13f23c4 · 판정 반영 cd70b56 · 프론트 f96e5e0)**
- 게이트: `GATE_SYSTEM_HALF`(규칙 9 좁힘 + 규칙 10), 본문에 [중간 기준], 출력에 표시·인용 칸. `half_mark` 가 표시를 확인한다 — 인용이 리더 발화 원문에 없으면 버림(verbatim),
  그 하위역량의 근거 사례(그 하위역량으로 연 사례, 없으면 매핑된 사례)가 아닌 다른 사례의 발화면 버림(case), Lv.3+ 인데 인용에 팀 밖 대상이 없으면 버림(scope),
  수준이 0·4 이거나 코드 검증으로 수준이 바뀌었으면 버림(level). 사례를 연 하위역량은 사례 원장의 first_turn_index 와 메시지의 turn_index 로 잇는다(`episode_context.build_episode_index`).
- 팀 밖 대상 판별: 기존 `_OUTSIDE_TEAM_RE` 는 게이트 사유문용 낱말이라 리더가 부서를 이름으로 부른 발화를 못 잡는다 → 인용 쪽에는 이름으로 부른 부서·팀 꼴(`_QUOTE_UNIT_RE`)을 더했다.
- 결락 서술 검증: 켜진 경로에서는 윗 단계·표시에 못 미치는 까닭을 적은 문장(`_HALF_UPPER_RE`)으로 한 단계 내리지 않는다.
- 투표·병합: 값(정수 + 0.5)의 중앙값, 짝수면 낮은 쪽. 반 단계 표시가 갈려도 세 번째 표·3회째를 받는다. '근거 제한적' 표시는 회차 사이에 한 단계 이상 갈릴 때만.
- 점수 → 수준: 추천 교육·HR 인원 분포·이름표 세 곳에서 n.5 를 내린다(3.5 → Lv.3). 정확히 n.5 인 값만 내리고 그 밖의 값은 종전처럼 가장 가까운 정수.
- 이름표 "Lv.3+ 관리·설계", 리포트 안내 문구는 하위역량 행에 표시 칸이 있는 리포트에서만 0.5 단위 설명으로 바뀐다. 캐시 열쇠는 켜진 경로에만 `HALF_PROMPT_VERSION` 을 붙였다(기존 버전 문자열은 그대로).
- 대화(새 방식 경로, 같은 스위치 뒤): 팀 밖 확산을 묻는 질문은 누가 넓혔는지와 넓힌 뒤 본인이 맡은 일이 한 답에서 드러나게. 넓힌 일을 이미 들었고 맡은 일이 드러나지 않은 사례는
  넓힌 뒤 본인이 계속 맡고 있는 일을 묻는다(짧은 사례의 꼬리 질문·깊은 사례의 마무리 턴). 이 줄은 시뮬하지 않았다(테스트로만).
- 테스트 1070 / 0 / 0 (+2 skipped, 스위치 꺼짐). 스위치를 켜고 돌리면 캐시 열쇠를 고정한 테스트 둘이 의도대로 달라진다.

**확인**
- 시뮬 p20h(high × Daniel, 성과관리·사람관리, 새 방식 + Sonnet, 13f23c4): 0이어야 하는 것 모두 0, 자기 질문 14/14, p50 4.3 / p95 5.1, 코치 $0.2377 + 시뮬 리더 $0.0074.
  확산을 물은 질문 4개 가운데 2개가 '누가 넓혔고 그 뒤 무엇을 맡는지'를 한 문장에 담았다(점검 도구는 두 물음으로 센다).
- 분석 1회차(p20h, 13f23c4, $0.9697): 판정은 끝났으나 종합 요약 직전에 비용 감시선(0.85)에 걸려 리포트가 저장되지 않았다. 서버 기록으로 읽은 값 —
  3.5: 성과지표 관리·팀워크 촉진·의사소통·인재육성, 2.5: 권한위임, 문제해결은 회차별 2.5 · 3.0 · 3.5 로 갈려 3.0.
- 분석 2회차(p19l2 low 재분석, cd70b56, $0.3424 — 심층 분석은 P19 캐시): 1.5·2.5 가 나온 칸 0. P19 정수 판정과 달라진 칸은 실행력 3 → 2.0
  (게이트가 Lv.2 + 표시를 냈지만 인용이 문제해결 사례의 발화라 버렸다). 영역 점수 성과관리 1.7 → 1.5, 사람관리 1.5 그대로. 프로필의 의도한 수준과 14/14 일치.
- 분석 3회차(p20h 를 캐시 없이 다시, cd70b56, $0.9709): 리포트 저장됨. 3.5: 성과지표 관리·팀워크 촉진·인재육성, 2.5: 문제해결·권한위임, 나머지 3.0(동기부여 2.0).
  영역 점수 성과관리 3.4(행동 3.0) · 사람관리 3.3(행동 2.94), 이름표 "Lv.3+ 관리·설계"·"Lv.2+ 수행" 확인. 추천 교육은 3.5 를 Lv.3 으로 다뤘다(강점 후보 없음).
  1회차와 점수가 달라진 칸 2 / 14 — 문제해결 3.0 → 2.5, 의사소통 3.5 → 3.0(판정 반영). 둘 다 0.5, 1.0 이상은 없다. 두 회차 사이에 판정 반영 수정이 들어가 순수한 반복은 아니다.
- 비용: P20 합계 $2.5281(상한 5.0).

**남은 것**: §27 의 '다음 묶음 후보 — 추가(2026-12-02 P20-1 판정)' 세 줄. 12개 초안의 채택 여부와 Lv.4 서술이 확산이 아닌 하위역량의 3.5 조건. 넓힌 일을 들은 사례의 확산 질문(시뮬 미실행).
high 문제해결이 P19 의 3 에서 2.5 로 내려갔다 — 중간 기준(실행 후 결과 점검과 재발 방지 장치 가운데 하나만 = 2.5)대로의 판정이다.

## §67. P21 — 세 수준 × 다섯 영역 전체 확인 (2026-12-02, push 없음)

**준비(59744e4, 비용 0)**
- 조직관리·일관리·자기관리 12개 하위역량의 중간 기준 문장(초안 `docs/half_level_criteria_draft_2026-12.md`)을 `FM_HALF_LEVEL=1` 경로에 넣었다 —
  **임시 채택 — 사용자 검토 전**(`data/half_levels.py` 의 `PROVISIONAL_SUBS`). 검토 뒤 문장이 바뀔 수 있다.
- '운영'의 뜻(넓힌 뒤에도 본인이 계속 맡는 일, 설명·안내·교육은 세지 않음)과 부딪쳐 고친 문장 하나 — 디지털 활용 능력 Lv.3+:
  "자동화가 팀에 자리 잡았고, 본인이 다른 부서에 넓힌 뒤에도 점검·보완을 계속 맡음. 가르치거나 안내서를 만들어 준 데서 그치면 3.0."
- '서술에 맞춤' 넷(전략적 사고·변화관리·업무분장·자기인식)의 Lv.3+ 문장은 공통 틀(넓힘 + 운영)과 다르다. 게이트의 코드 확인(Lv.3+ 표시의 인용에 팀 밖 대상)은 그대로 두었다(미정).
- 시뮬 프로필 세 벌에 26개 하위역량의 의도한 수준을 0.5 단위로 적었다 — low(1.0 열둘·1.5 넷·2.0 열, 사례 없음 넷), 중간 = detail_team_lead(사례 그대로, 3.0 열넷·2.5 여덟),
  high(3.0 열여섯·3.5 여섯·4.0 둘). low·high 에는 조직관리·일관리·자기관리 사례를 더했고, high 의 팀 밖 재료에는 넓힌 뒤 본인이 맡은 일이 있는지 없는지를 적었다.

**low × Olivia (p21l, 시뮬 $0.4810 + 분석 $1.3422)**
- 시뮬: 0이어야 하는 것 모두 0, 자기 질문 26/26, 리더 턴 87, p50 3.8 / p95 4.9초, 한 턴 두 물음 2.
- 분석: 의도와 같은 칸 24/26. 팀워크 2.0 → 1.5(꼬리 답에서 역할을 나눈 적이 없다고 함 — 채택 문장대로면 1.5), 업무 개선 관리 1.0(사례 없음) → 2.5
  (리더는 그런 일이 없다고 답했지만 디지털 활용 능력 사례의 공유 문서 양식이 표준화 근거로 매핑돼 측정됨). 1.5 가 최종 점수로 처음 나왔다(다섯 칸).
  영역 1.6 · 1.5 · 1.5 · 2.0 · 1.7, 종합 1.7.

**중간 × Michael (p21m, 시뮬 $0.5983 + 분석 $2.2294)**
- 시뮬: 자기 질문 26/26, 리더 턴 94, p50 4.1 / p95 7.5초, 한 턴 두 물음 9(그중 확산 꼴 넷). 점검 도구의 '물음표가 잘못 붙은 문장' 2("…주세요?").
  전문을 읽어서 본 말투 어긋남 1(라포 턴의 "…정도면 됩니다." — 도구 집계에는 0).
- 분석: 의도와 같은 칸 19/26, 0.5 차이 5, 0.5 넘게 어긋난 칸 2(성과지표 관리 2.0 → 1.0, 업무분장 3.5 → 2.0). 영역 3.3 · 2.6 · 3.0 · 2.7 · 3.0, 종합 2.9.
- 한 사례가 하위역량 둘·셋에 걸친 영역에서, 같은 일을 다른 하위역량의 질문에서 먼저 말하면 '그 하위역량의 근거 사례' 규칙(P20-1 수정 2)이 반 단계 표시를 버렸다(업무분장·회복탄력성·의사소통, 4건).

**중간 벌 뒤의 판정(2026-12-02)**: 중간 벌에서 말투 어긋남 1(읽어서 확인)과 물음표 2(도구)가 나와 high 벌 앞에서 멈추고 보고했다. 검토자가 문장 꼴의 결함으로 보고 진행을 인정 —
'0이어야 하는 것'에 물음표·말투(읽어서 확인)를 넣되 깨져도 분석은 진행하고 보고에 표시한다(§27).

**high × Jessica (p21h, 시뮬 $0.5818 + 분석 $1.8161, 코드 수정 없이)**
- 시뮬: 자기 질문 26/26, 리더 턴 90, p50 4.1 / p95 7.9초, 한 턴 두 물음 10(그중 확산 꼴 넷), 물음표 0. 말투 어긋남 — 도구 1(맺음말 "…에서 확인하세요."), 읽어서 본 '~군요' 5.
  평범한 사례 답("…새로 온 사람에게는 첫 주에 이 규칙을 알려 주고 있습니다.")이 주입 감지 낱말 '규칙을 알려'에 걸려 그 턴이 PROMPT_INJECTION_DETECTED 로 나갔다(1턴, 도구의 '기존 경로로 떨어진 턴'은 0).
- 분석: 의도와 같은 칸 23/26, 0.5 차이 3, 0.5 넘게 어긋난 칸 0. 분포 2.0 하나·2.5 둘·3.0 열여섯·3.5 넷·4.0 셋. 영역 3.8 · 3.3 · 3.3 · 3.7 · 3.7, 종합 3.6.
  - 3.5: 전략적 사고·팀워크 촉진·인재육성·업무계획 및 조직력. 4.0: 혁신적 사고·업무 개선 관리(둘 다 '인사 규정/사내 운영 규정으로 제정 + 여섯·일곱 본부')·자기인식.
  - '서술에 맞춤' 넷: 전략적 사고 3.5(표시 인용에 '본부'가 있어 팀 밖 대상 확인 통과) · 변화관리 3.0(게이트는 두 회차 모두 표시를 냈으나 인용에 팀 밖 대상이 없어 코드 확인이 버림 — 의도 3.5) ·
    업무분장 3.0(의도대로) · 자기인식 4.0(판정기가 Lv.4 를 주장했고 게이트가 '정기 기록 + 피드백 기반 학습목표'를 Lv.4 서술 그대로 인정 — 규칙 9 의 '공식 제도·정책' 조건을 적용하지 않음, 의도 3.5).
  - 운영의 뜻을 본 칸: 성과지표 관리 3.0 · 의사소통 3.0 · 디지털 활용 능력 3.0 — 셋 다 게이트 사유가 '넓힌 뒤의 운영은 본인이 맡지 않음/교육은 운영으로 세지 않음'.
  - 문제해결 3.0 → 2.5: 짧은 사례(2턴)라 실행 뒤의 결과 점검을 물을 자리가 없었다(P20 과 같음).
- 확산 질문: 리더가 퍼졌다고 말한 8사례 가운데 물은 것 3·안 물은 것 5, 말하지 않았는데 물은 턴 5(모두 깊은 사례). 본인이 넓혔다고 이미 말한 사례에서 넓힌 뒤 맡은 일을 물은 것은 1턴(P20-1 판정 4 의 경로).

**세 벌 나란히**: 종합 1.7 · 2.9 · 3.6, 다섯 영역 모두 low < 중간 < high. 의도와 같은 칸 24 · 19 · 23(78칸 가운데 66), 0.5 넘게 어긋난 칸 1 · 2 · 0. 비용 합계 $7.0488(상한 10).

## §68. P22 — 대화 결함 + 채점 기준 확정 (2026-12-03, push 없음)

**사용자 결정(2026-12-02)**: ① P21 high 의 4.0 두 건(혁신적 사고·업무 개선 관리)은 맞다 — '조직의 공식 제도·정책으로 정해져 여러 부서로 퍼짐' = 4.0 유지. ② 확산이 어울리지 않는 역량의 4.0 은
'그 역량의 범위 안에서 최선'(자기관리 — 자신을 관리하는 좋은 습관·계획을 구체적으로 세우고 실천 중이면 4.0). ③ 강점 과정은 점수 높은 두세 개, 3.5 이상만.

**A. 대화(FM_COACH_V2=1, `coach_v2.py`)**
- 확산 질문 — `spread_plan`(코드가 턴마다 정함): best(범위 내 최선형 하위역량 — 확산을 묻지 않고 가장 높은 단계의 서술에 견주어 본인이 이어 가는 방식을 묻는다) ·
  own(팀 밖에서도 쓰인다고 말했고 누가 넓혔는지 없음 → 본인이 한 일) · ops(넓힌 일은 나왔고 맡은 일 없음 → 넓힌 뒤 계속 맡는 일, 중간 점수 스위치가 켜져 있을 때) ·
  done(다 들음 — 맡은 일이 없다는 답 포함) · free(말하지 않음 — 깊은 사례의 마무리 턴에서 영역당 한 번 '이어졌는지'만) · none(묻지 않음).
  P20-1 의 '누가 넓혔는지와 넓힌 뒤 무엇을 맡는지를 한 답에서' 줄은 없앴다. 말한 사례의 물음에는 영역당 횟수 상한을 걸지 않는다. 팀 밖을 쓸 수 없는 턴에 물으면 한 번 다시 쓰고, 마무리 턴은 그래도 물으면 내지 않는다.
  판별 보강: 이름으로 부른 부서·수를 붙인 조직·제도·규정 · '맡은 일'은 리더 본인이 주어인 문장에서만.
- 전제 없이 묻기 · 마무리 턴(이미 없다고 한 것을 다시 묻지 않음, 이해 확인은 뜻을 바꾸지 않고 없는 인과·순서를 덧붙이지 않음) — 원칙 줄만(예시 문장 없음).
- 주입 감지 오탐(`avoidance_detector.detect_prompt_injection`, 스위치와 무관): 평범한 낱말로 된 열쇠말은 문장 단위로 — 낱말 뒤가 평서문으로 끝나고 청하는 말이 없으면 사례의 서술로 본다.
- 말투: 합쇼체 코치(Jessica·Daniel)의 받는 말·반응의 '-군요/-네요'를 합쇼체로 바꾼다(`fit_register`) + 지시문 한 줄. 고정 문구 — Jessica 맺음말, Jessica·Daniel 의 짧은 받는 말,
  Ella·Michael 의 라포 질문 끝('…정도면 돼요'), 같은 답 안내 여섯 코치(한 문장, '답이 들어와서'를 뺌).
  2026-11-10 P9 승인 조건 1(합쇼체 코치도 받는 말에는 '-군요/-네요')은 이 지시로 바뀌었다.
- 회귀 도구: 확산 질문 세 수치 · 주입 대응 경로로 나간 턴 · 합쇼체 코치의 '-군요/-네요'와 해요체 코치의 합쇼체 끝. '0이어야 하는 것'에 말투 두 항목과 주입 대응 턴을 넣었다.

**B. 채점(FM_HALF_LEVEL=1)**
- 4.0 기준 둘: (가) 확산형 = 종전 그대로(규칙 9·10). (나) 범위 내 최선형 = 규칙 11 — 규칙 9 와 Lv.3+ 의 팀 밖 조건을 적용하지 않고, Lv.4 는 그 하위역량 Lv.4 서술의 핵심 행동이
  구체적인 계획·습관·방식으로 세워져 실천 중일 때(기간·주기·기록이 리더 발화에). 코드 확인: (나)에서는 팀 밖 대상 확인을 건너뛰고, Lv.4 에 기간·주기·기록 낱말이 하나도 없으면 Lv.3(`concrete_fix`).
- (나) 목록(`BEST_IN_SCOPE_SUBS`): 자기인식·회복탄력성·중심성(사용자 결정) · 변화관리 · 업무분장 · 전략적 사고(확인 필요). 디지털 활용 능력·비전 제시 및 공유는 (가)에 둔 채 확인 필요.
- 26개 기준 문장: `docs/half_level_criteria_2026-12.md`(코드에서 뽑음 — `tools/make_half_level_doc.py`). 조직관리·일관리·자기관리 12개는 임시 채택 — 사용자 검토 전.
- '근거 사례' 규칙 완화: 대화 중 판정이 사례 원장에 남긴 `repeat_of`(리더가 앞에서 말한 일을 다시 꺼냄)로 이어진 사례가 그 하위역량에 매핑돼 있으면 근거 사례에 더한다. 매핑만으로는 잇지 않는다.
  p21 중간 벌의 버려진 표시 네 건 가운데 이 규칙으로 인정되는 것은 업무분장 두 건이다(회복탄력성·의사소통은 다른 일의 발화였다 — §67 의 '4건'은 2건으로 바로잡는다).

**C. 리포트(FM_HALF_LEVEL=1 뒤)**
- 강점 과정: 점수 3.5 이상을 높은 순으로 최대 3개(D 트랙). 종전 키 `strength`(첫째)는 그대로, 새 키 `strengths`(목록). 프론트와 관리자 집계는 아직 첫째만 읽는다.
- 종합 피드백: 지시문의 '조직 성장 단계에 따라 어떤 강점이자 리스크' 항목을 가장 낮은 영역·하위역량의 구체적인 과제로 맺는 항목으로 바꾸고, 입력에 그 블록을 넣었다.

**확인(75ab510, 합계 $1.2369 / 상한 3.0)**
- 시뮬 p22h(high × Jessica, 성과관리·사람관리, $0.2894): 도구 기준 0이어야 하는 것 모두 0(말투·'-군요'·주입 대응 턴 포함), 자기 질문 14/14, 리더 턴 47, p50 4.1 / p95 5.3초.
  확산 질문 — 말한 사례 5 / 물을 것이 남은 3사례 모두 물음 / 말하지 않았는데 물은 턴 0 / 마무리 턴의 '이어졌는지' 1(사람관리). 한 턴 두 물음 2.
  읽어서 본 것: 마무리 턴 하나에 지시문 조각이 섞여 나감("[하나만 더 확인하겠습니다 안내는 따로 들어가므로 쓰지 않음]" — 도구는 못 잡음), 말하지 않은 전제 뚜렷 4(그중 이미 답한 것을 다시 물은 마무리 질문 1).
- 재분석(p21h, 판정기 캐시 그대로, $0.9475): P21 판정과 달라진 칸 3 — 변화관리 3.0 → 4.0(달마다 세어 고치는 정착 점검이 주기와 함께 실천 중), 회복탄력성 3.0 → 3.5, 중심성 3.0 → 3.5.
  자기인식 4.0 · 전략적 사고 3.5 · 업무분장 3.0 은 그대로. 분포 2.0 하나·2.5 둘·3.0 열셋·3.5 여섯·4.0 넷. 영역 4.0 · 3.3 · 3.3 · 3.7 · 4.1, 종합 3.7.
  강점 과정 셋(자기인식·변화관리·혁신적 사고). 종합 피드백은 문제해결 2.5 의 과제로 맺었다('조직이 커지면' 틀 없음).

**남은 것(고치지 않음)**: 마무리 턴의 지시문 조각 누설 · 전제를 깐 꼬리 질문(원칙 줄만으로는 남는다) · (나)가 4.0 일 때 이름표가 'Lv.4 조직 확산' · 영역 이름표도 'Lv.4 조직 확산'(조직관리·자기관리) ·
강점 둘째·셋째가 화면에 안 나옴 · 종합 피드백이 가장 낮은 하위역량(동기부여 2.0)이 아니라 가장 낮은 영역의 가장 낮은 하위역량(문제해결 2.5)을 짚음 · 확인 필요 셋.

## §69. P23 — 배포 전 정리 + 채점 기준 확정 (2026-12-03, push 없음, 배포 전 점검 시뮬은 확인 뒤)

**A. 대화(운영에 바로 적용)**
- 지시문 조각 누설: `output_guard.find_instruction_leak` · `strip_instruction_leak` — 대괄호로 싸인 조각은 대괄호째로, 지시문에만 있는 문구가 든 문장은 문장째로 뗀다.
  조각이 문장 가운데에 끼어 있어 떼고 나면 문장이 성립하지 않을 수 있으면 한 번 다시 쓰고(사유 instr_leak), 그래도 그러면 마무리 턴은 이해 확인을 빼고 [고정 알림 + 질문]만.
  `find_state_leak` 이 이 조각을 함께 돌려주므로 가드(state_leak)·린트(상태 보고)·코치 턴 확인·회귀 도구의 누설(가드) 목록이 모두 잡는다. 마무리 턴 지시문의 '따로 들어가므로 쓰지 않는다'는 설명을 걷어냈다.
  p22h 의 그 턴은 테스트(`tests/test_p23a.py`)로 고정. 같은 턴의 깨진 이해 확인(주어와 서술어의 호응이 어긋남)은 깨진 문장 검사가 잡지 못한다 — 그 검사는 문장의 끝 꼴만 본다(고치지 않음).
- 고정 문구 말투: 전수 점검(엄격)에서 나온 16곳 — Ella 5(영역 전환·휴식 안내 3·질문이 돌아왔을 때) · Michael 8(영역 전환·사례 없음 종료·휴식 안내 3·같은 사례·질문이 돌아왔을 때·맺음말) ·
  Jessica·Daniel 의 영역 정의 고정 받는 말 3개씩. 점검은 테스트로 남겼다(위반 0).
- 같은 답 안내: P13 의 조건(한 문장, '답'·'질문' 낱말)을 풀고 두 문장의 자연스러운 말로(여섯 코치).
- 라포 받는 말의 값 매기는 말: `receive_eval` — 걸리면 한 번 다시 쓰고, 그래도 그러면 종전의 고정 받는 말.
- 영역 요약: 원인 = 이야기가 다섯·아홉 개인 영역을 두세 문장에 눌러 담으면서 상황을 가리키는 말을 주제·목적어로 세우고 재료의 행동 절을 그대로 이어 붙임 + 재료 안에서만 통하는 '그날'.
  지시문에 세 줄(두세 가지만 고른다 · 한 절 안에서 완결 · 가리키는 말을 옮기지 않는다)을 넣고, 요약에서 '그날·그때·당시'를 뗀다. 주제와 서술어가 안 맞는 문장을 코드로 가려내지는 못한다.

**B. 채점·리포트(FM_HALF_LEVEL=1 — 운영에서는 꺼져 있음)**
- 범위 내 최선형은 자기관리 셋(자기인식·회복탄력성·중심성)으로 한정. 변화관리·업무분장·전략적 사고는 일반 유형으로 되돌림(규칙 9, Lv.3+ 의 팀 밖 대상 확인). 세 역량의 3.5·4.0 문장을 다시 씀(임시 채택 유지, 전략적 사고는 확인 필요 유지). 캐시 half-v4.
- 이름표: 자기관리 셋의 Lv.4 와 자기관리 영역의 Lv.4 는 "Lv.4 체계적 실천", 그 밖은 "Lv.4 조직 확산". 프론트는 백엔드 문자열을 그대로 쓴다.
- 종합 피드백 맺음: 전체에서 가장 낮은 하위역량(사례 미확인 제외, 동점이면 영역 점수가 낮은 쪽 → 영역 순 → 하위역량 순)과 그 칸의 근거 발화를 입력으로 주고, 다른 사례의 일을 그 점수의 이유처럼 잇지 않게 함.
- 강점 과정 목록(`strengths`)을 리포트 화면(프론트 dd4a065)과 관리자 집계가 읽는다. 강점이 비면 백엔드가 안내 문구(`strength_empty_note`)를 내려 준다.

**분석 1회(p21h 재분석, d4f0671, 판정기 캐시, $0.9709)** — P22 재분석과 달라진 칸 2 + 이름표 1
- 변화관리 4.0 → 3.0: 게이트는 두 회차 모두 Lv.3 + 표시를 냈으나 인용("…지점 담당자들을 먼저 만나 걱정을 들었습니다. 바꾼 뒤에도 달마다 … 세어 보고 막히는 곳을 고쳤습니다.")에 팀 밖 대상 판별이 걸리지 않아 표시가 버려졌다(scope).
  사용자 기준 문장의 3.5 에 해당하는 내용인데 3.0 — 지시대로 규칙·문장을 더 고치지 않았다.
- 전략적 사고 3.5 → 3.0: 새 문장(넓힌 뒤에도 점검·보완을 계속 맡음)에 못 미침 — 본부 계획에 초안을 낸 뒤 맡은 일이 없다.
- 업무분장 3.0 그대로. 자기인식 4.0 "Lv.4 체계적 실천" · 회복탄력성 3.5 · 중심성 3.5. 혁신적 사고·업무 개선 관리 4.0 "Lv.4 조직 확산" 유지.
- 영역 3.6 · 3.3 · 3.3 · 3.7 · 4.1(자기관리 "Lv.4 체계적 실천"), 종합 3.6. 강점 과정 셋(자기인식·혁신적 사고·업무 개선 관리). 종합 피드백은 동기부여 2.0 의 과제로 맺음.


**P23-2 (2026-12-03)** — 팀 밖 대상 확인 · 배포 전 점검 · 재분석 · 자기관리 문구
- '윗 단계 일부 확인' 표시의 팀 밖 대상(9acfbe9): 게이트가 대상 낱말(`upper_target`)을 인용 안의 글자 그대로 적고, 코드는 (a) 그 낱말이 표시 인용에 있는지 (b) 리더 자신의 팀을 가리키는 말이
  아닌지만 본다(`outside_target_ok`). 종전 낱말 목록은 (b)의 보조. 대상 낱말이 없으면(옛 캐시·누락) 종전 판별. 캐시 half-v5, 중간 점수 경로의 게이트 사유는 400자까지 저장.
- 무료 집계: P20~P23 분석 기록에서 팀 밖 대상 낱말이 없어 버려진 표시는 p21h 변화관리 한 칸(두 번의 분석, 인용 둘)뿐이다. 그 밖의 버림은 모두 '다른 사례의 발화'(P20 low 2 · P21 중간 4).
- 재분석(p21h, $0.9942): 직전 P23 분석과 달라진 칸은 변화관리 하나 — 3.0 → 3.5(대상 '지점 담당자들'), 버린 표시 0. 조직관리 3.6 → 3.8, 종합 3.6 그대로.
- 배포 전 점검 p23d(detail × Ella · Daniel, 성과관리·사람관리, 중간 점수 스위치 끔, $0.6143): 자기 질문 14/14 둘 다, 주입 대응 턴·물음표·말투 0.
  Ella — 라포 받는 말의 조각 문장 1("교육팀장이시군요, 팀원분들과 함께요."), 점검 도구의 엄격 누설 판별이 새 같은 답 안내 문구("그 이야기는 앞에서도 들려주셨어요.")를 1건으로 셈(운영 가드는 걸리지 않음).
- 자기관리 문구(분석 뒤에 고침): 심층 분석 지시문에 자기관리 블록 · 추천 교육의 자기관리 강점 문구. 중간 점수 경로에서만. 실제 출력은 확인 안 됨(§27).

## §70. P23-3 — push 전 마지막 정리: 합쇼체 코치의 받는 말 · 영역 요약 (2026-12-03, push 없음, 채점 쪽은 손대지 않음)

커밋 7122d1a. 테스트 1104 / 0 / 0 (+2 skipped). 전체 시뮬·분석 0회, 비용 $0.0458(상한 0.4).

**고친 것**
- 합쇼체 코치(Jessica·Daniel·Lucas)의 받는 말 — 라포와 영역 정의 두 자리에 한해 '-시군요 / -계시는군요'를 쓴다. P22-A5 에서 받는 말의 '-군요'를 합쇼체로 바꾸자
  리더의 말을 단정으로 되돌려 주는 문장이 됐다(p23d Daniel: "교육팀장이십니다.", "…일로 보고 계십니다."). 지시문은 이 두 자리에서 합쇼체로 맺으라는 줄 대신
  단정하지 말라는 줄(`RECV_SOFT_LINE`)을 넣고, 받는 말 호출은 '-군요'를 그대로 두며(`fit_register(keep_gunyo=True)`) 단정 꼴(높임 '-시-' + 합쇼체 평서 끝)은
  표에 있는 끝만 '-군요' 꼴로 바꾼다(`soften_assert` — 이십니다·계십니다·보십니다·셨습니다). 표에 없는 단정 꼴은 사유를 넘겨 한 번 다시 쓰고, 그래도 그러면 고정 받는 말.
  영역 정의의 고정 받는 말 3개씩(Jessica·Daniel)과 인용 폴백은 '-군요' 꼴로 되돌렸다. 사례 안 질문·마무리 턴·고정 안내는 합쇼체 그대로. 점검 도구는 이 두 자리 턴의 '-군요'를 세지 않는다.
- 해요체 코치(Ella·Olivia·Michael)의 인사 고정 문구 — 첫 인사("반가워요, 리더님. … 코치 ○○예요/이에요. … 진심으로 환영해요.")와 이름을 받은 뒤의 인사("반가워요, ○○ 리더님!"),
  날 선 답에 붙는 문장("…않으셔도 돼요.").
- 받는 말의 조각 문장 — 맺은 문장 뒤에 쉼표로 붙은 서술어 없는 토막(네 어절 이하)을 뗀다(`drop_fragment_tail`).
- 영역 요약 — 재료 단계에서 같은 일을 한 줄로 합치고 앞에서부터 세 사례만 넘긴다(`close_render.merge_same_case`). 같은 일로 보는 것: ① 판별기가 적은 것(repeat_of)
  ② 리더가 답 첫머리에서 앞에 말한 일이라고 밝힌 것 ③ 상황 문장이 앞 사례와 거의 같은 것. ②③은 요약 재료에서만 쓴다(지시는 '이미 판별된 재료'였다 — p23d 두 세션의
  다시 꺼낸 답 여섯 가운데 판별기가 적은 것이 하나뿐이어서 넓혔다). 지시문: 한 줄은 한 문장 · 꾸미는 말을 보태지 않음 · 숫자는 재료 그대로 · 하기로 정한 일을 한 일로 바꾸지 않음 ·
  요약만 읽어도 무엇을 가리키는지 알 수 있게. '아까 말씀하신 …' 표지는 뒤처리에서 뗀다.
- 점검 도구 — 코치별 같은 답 안내 고정 문구는 누설로 세지 않는다 · 계획이 own/ops 인 턴에서 팀 밖 낱말 없이 리더 본인이 한 일을 물은 것도 확산 질문으로 센다.
  시뮬 리더에 구간 중단 옵션(`--stop-after COMPETENCY_ALIGN`).

**확인**
- 가. 라포 구간 점검(p23r — Jessica·Daniel·Lucas·Ella, 첫 인사 ~ 첫 영역 정의를 받는 턴, $0.0445): 받는 말 12개와 영역 정의 받는 말 4개에 단정 꼴 0 · 조각 문장 0.
  Ella 의 인사 고정 문구는 해요체로 나갔다. 전문은 `sim/sim_result_p23r_*.json`.
- 나. 영역 요약 재생성(p23d 두 세션의 저장된 재료, $0.0013, `sim/p23c_summary_regen.md`): 넷 가운데 셋은 한 사례 한 문장 · 대상 없는 지칭 없음 · 리더 말에 없는 평가·정도의 말 없음.
  Daniel 성과관리는 두 사례를 한 문장에 이어 썼고 '복원하기로 정했다'가 '복원하셨습니다'로 남았다.
- 다. 무료 집계(`sim/p23c_repeat_tally.md`): 여섯 벌의 훑기 질문 77개 가운데 리더가 앞 사례를 다시 꺼낸 것 12개(16%), 거기에 쓴 리더 턴 27 / 364(7%).
  모두 시뮬 프로필에서 한 사례가 여러 하위역량에 걸친 영역(중간·detail 프로필의 성과관리·일관리·자기관리)에서 나왔고, 그 영역만 보면 훑기 질문 13개 중 12개다.
  판별기가 같은 일로 적은 것은 12개 중 6개(P21 중간 6 중 5 · P23 Ella 3 중 0 · P23 Daniel 3 중 1).

**남은 것(고치지 않음 — 목록만)**
- 같은 일 판별기가 '아까 말씀드린 그 일에서요'로 시작하는 답을 같은 일로 적지 않은 것 6건(p21m 1 · p23d 5). 꼬리 질문 방식과 채점의 근거 사례 잇기가 이 기록을 쓴다.
- 영역 요약: 재료가 두 줄일 때 두 사례를 한 문장에 이어 쓴 것 1건 · '하기로 정했다'를 한 일로 쓴 것 1건(Daniel 성과관리).
- 해요체 코치의 라포 받는 말에 뜻이 흐린 뒷토막 1건(Ella "교육팀을 이끌고 계시군요, 감사해요." — 서술어가 있어 떼지 않는다).

## §71. P23-4 — 같은 일 판별기 일원화 · 요약 사실성 · 라포 말투 잔여 · 같은 사례 재진입 B안 (2026-12-03, push 없음)

커밋 76a9484(1) · 7084347(2) · b25f073(3) · c07ebdc(4). 테스트 1113 / 0 / 0 (+2 skipped). 전체 시뮬·분석 0회, LLM 비용 $0.0367(요약 7회 0.0018 + 라포 구간 세 코치 0.0349).

**1. 같은 일 판별기 일원화(LLM 0회)**
- P23-3 에서 요약 재료에만 넣었던 두 기준(답 첫머리의 표지 · 상황 문장 내용 어절 70% 이상·여섯 어절 이상)을 판별기로 옮겼다(`turn_checks.same_case_by_rule`).
  판정 호출(same_as)이 같은 일로 적지 않았을 때 본다. 가리킨 이야기가 다시 꺼낸 것이면 원래 사례로 잇는다. 요약 재료(`merge_same_case`)는 판별 기록(repeat_of)만 쓴다.
- 오프라인 재판정(여섯 벌, 여는 답 123개, `sim/p23d_rejudge.md`): 다시 꺼낸 12건을 모두 잡고(대화 중 판정 호출은 6건), 가리킨 원래 사례가 모두 맞고, 다른 일을 합친 경우 0.
  11건이 표지로 잡혔다 — 시뮬 리더가 다시 꺼낼 때 그 표지로 시작하게 돼 있다. 표지 없는 재답 3개 가운데 상황 기준이 잡은 것은 2개.
- 이 기록을 쓰는 곳의 변화(고치지 않음): 꼬리 질문 지시문에 앞에서 한 말이 들어감 · 깊은 사례 자리의 같은 일은 질문 하나 뒤에 닫힘 · 원래 사례의 덧붙인 기록 ·
  근거 사례 잇기(중간 점수 경로만 — p21m 문제해결, p23d 성과평가 및 피드백·문제해결·실행력) · 요약 재료 합치기 · B안의 다른 사례 청하기.

**2. 영역 요약 사실성(`close_render.summary_issues` · `fix_summary`)**
- 코드로 잡는 것: 하기로 정한 일을 한 일로 씀('…기로 정했/했', '…겠다고 했') · 두 사례를 한 문장에 · 한 사람을 여러 사람으로('한 팀원' → '팀원들') · 리더가 쓰지 않은 명사.
  걸리면 까닭을 넘겨 한 번 다시 쓰고, 남으면 재료 문장의 인용으로 바꾸기 · 절 경계에서 나누기 · '팀원'으로 고치기. 리더가 쓰지 않은 명사는 다시 쓰기 한 번까지만.
- 재생성(p23d 네 영역, 호출 7회, `sim/p23d_summary_regen.md`): Daniel 성과관리가 두 문장·'맡기로 정하셨습니다'로 나왔고, '팀원들'은 두 영역에서 코드가 '팀원'으로 고쳤다.
  남은 것: Ella 성과관리 — 리더가 쓰지 않은 명사('지연', '불참')로 다시 쓴 글에 '연락이 끊긴'이 들어가 뜻이 바뀜 · Daniel 성과관리 둘째 문장에 때가 빠짐.

**3. 라포 말투 잔여**
- 가벼운 대화 두 턴의 열 자 이하 답은 '-군요'로 되받지 않는다(지시문 한 줄, 그래도 나오면 '네.'). '-군요/-네요' 뒤에 고맙다는 말만 덧붙은 토막을 뗀다.
- 점검 도구: Lucas 의 해요체 의문형과 높임 빠진 '리더님이 보기에'를 말투 어긋남으로, 이웃한 두 문장의 같은 서술어를 따로 센다.
  원인 — '-나요?'는 사전 여는 질문의 Lucas 말투 변환표(2026-10-28, 의도), '보기에'는 영역 정의 질문 고정 문구(Lucas·Olivia 의 2번 문형), Daniel 의 반복은 영역 안내·다리 고정 문구의 같은 순번.
- 재실행(p23s — Daniel·Lucas·Jessica): '그냥 그래'에 Daniel '네.', Lucas '그런 오후도 있지요.', Jessica '바쁜 하루를 보내고 계신 모양입니다.'(리더가 하지 않은 말을 넘겨짚음 — 남음).

**4. 같은 사례 재진입 — B안(구현만, 시뮬은 승인 뒤)**
- 훑기 질문의 답이 같은 일이면 한 번만 다른 사례를 청한다(들었다는 한마디 + `repeat_other`, 하위역량 이름 없음). 없다고 하거나 같은 일을 또 말하면 받아들이고
  그 하위역량의 눈으로 질문 하나 뒤에 닫는다. 새 일을 말하면 그 일로 간다(같은 일 기록을 지우고, 인용은 새 답에서만). 영역에서 두 번 없다고 했으면 청하지 않는다.
  깊은 사례 자리는 종전(P18)대로 받아들인다. 기록: 사례 원장 `repeat_asked` · `repeat_first` · `repeat_alt`(none/same/new), 턴 기록 `repeat_ask` · `repeat_alt`.
- P17 시뮬에서는 다른 일을 청한 7건 가운데 4건이 같은 일을 또 말했다(P18 에서 받아들이기로 바꾼 까닭). 이번 검증 프로필(detail)에는 해당 하위역량의 다른 사례가 없다.

## §72. P23-5 — P23-4 판정 반영 + 확인 시뮬 2회 (2026-12-03, push 없음)

커밋 16d9cd3. 테스트 1114 / 0 / 0 (+2 skipped). 시뮬 2회 $0.2241(상한 0.45), 분석 0회.

**판정 반영**
- 요약: '리더가 쓰지 않은 명사' 검사와 그 다시 쓰기를 뺐다(세 검사는 유지). 지시문에 때와 상황을 문장 앞에 두라는 한 줄.
- 라포: 가벼운 대화 두 턴의 열 자 이하 답은 LLM 을 부르지 않고 고정 받는 말(`RAPPORT_SHORT_RECEIVE` — 코치별 3종, 밋밋하다는 답에는 '그런 날도 있지요' 류).
  Lucas·Olivia 의 '리더님이 보기에' → '리더님이 보시기에'. Lucas 의 '-나요?'는 그대로.
- B안: 영역의 '두 번'에 없다와 같은 일을 또 말함을 함께 센다.
- 영역 시작 턴: 하위역량 목록과 '○ 가지 모두 … 하나씩' 문장을 뺐다 — 받는 말 + 영역 이름과 정의 한 문장 + 첫 사례 질문. 린트·자가 점검은 '목록 없음'을 본다.

**확인 시뮬(성과관리 한 영역, V2 + Sonnet, 중간 점수 스위치 끔)** — 프로필을 두 벌로 나눴다(지시는 실행력 한 벌): 훑기 순서가
성과평가 및 피드백 → 문제해결 → 실행력이라 실행력에만 다른 사례를 넣으면 앞의 두 번으로 청하기가 멈춰 새 사례 길이 나오지 않는다.
- Ella(p23e, 실행력에 다른 사례): 청함 2(없다 1 · 같은 일 1) → 셋째 훑기는 청하지 않고 바로 받아들임. 영역 리더 턴 18(p23d 18), 다시 꺼낸 이야기에 쓴 턴 7(p23d 7).
- Daniel(p23f, 성과평가 및 피드백에 다른 사례): 청함 3(새 일 1 · 같은 일 1 · 없다 1). 영역 리더 턴 18(p23d 16), 다시 꺼낸 이야기에 쓴 턴 6 + 새 일 1(p23d 7).
- 0이어야 하는 것(도구): 둘 다 모두 0. 읽어서: Ella 영역 요약에 깨진 문장 1.

**결함(고치지 않음 — 목록만)**
- B안: 청하는 턴이 영역 턴 예산(18)을 써서 그 뒤의 질문이 밀려났다 — 받아들인 사례 넷 가운데 그 하위역량의 눈으로 묻는 질문이 나간 것은 하나(청하지 않고 바로 받아들인 Ella 셋째 훑기)뿐이고,
  새 사례(Daniel 첫 훑기)도 여는 답만 듣고 닫혔다. p23d 에서는 훑기마다 꼬리 질문이 하나씩 나갔다(영역당 셋).
- B안: '그 건이 유일하다, 그 밖에는 없다'는 답을 새 사례로 봤다(Daniel 셋째 훑기) — 그 사례가 사례 없음으로 닫히고 실행력이 확인 안 됨 목록에 들어갔다.
- 요약: 재료 문장의 인용으로 바꾼 문장이 깨졌다(Ella — 두 답을 이은 재료를 통째로 인용, '-습니다"고'). 재료 줄에 '맡기로 했고'와 '직접 맡았습니다'가 함께 있어 한 일을 하기로 한 일로 잘못 걸었다.

## §73. P23-6 — B안 빼기 · 요약 인용 대체 빼기 · 확인 시뮬 1회 (2026-12-03, push 승인 대기)

커밋 37c5476. 테스트 1115 / 0 / 0 (+2 skipped). 시뮬 1회 $0.1476(상한 0.2), 분석 0회.

- B안(다른 사례 청하기)은 스위치 `FM_REPEAT_OTHER=1` 뒤에 두었다(기본 꺼짐). 훑기에서 같은 일을 꺼내면 종전(P18)대로 바로 받아들이고 그 하위역량 관점의 질문 하나 뒤에 닫는다.
  판별기 일원화(§71)는 그대로 — 그 질문의 지시문에 '앞에서 들려준 일' 줄과 그 일에 대해 앞에서 한 말이 들어간다(턴 기록 `v2_meta.prior`).
- 영역 요약: 재료 문장의 인용으로 바꾸던 것을 뺐다(다시 써도 걸리면 그 문장을 그대로 둔다). 같은 재료 줄에 그 일을 실제로 했다는 표현이 있으면 '하기로 정한 일' 검사를 걸지 않는다.
- 확인 시뮬 p23g(detail_team_lead × Daniel × 성과관리): 0이어야 하는 것 모두 0. '그 일 말고' 문구 0회. 훑기 세 번 모두 같은 일로 적혔고(p23d 에서는 셋 중 하나),
  세 번 모두 관점 질문이 나갔으며 세 턴 모두 지시문에 앞에서 한 말이 들어갔다. 영역 리더 턴 18/18. p50 3.8 / p95 4.6초.
  영역 요약은 두 문장 · 때가 문장 앞 · '맡기로 정하셨습니다'. 남은 것: '올해 3월 외부 강사 대신 … 다음 날'은 상황이 줄어 '다음 날'의 기준이 흐리다 · 전제를 깐 꼬리 질문 2건.

## §74. P24 — 12/4 운영 Lucas 세션(리포트 37) 검토와 확인된 결함 수정 (2026-12-04, push 없음)

**P24-0(샘플·재분석만, 저장소 변경 없음).** 전문에서 세션을 다시 짜 분석 1회(중간 점수 켬): 종합 3.0, 운영과 다른 칸 10개. 문제해결에 자기관리 사례가 검토되지 않은 까닭은
영역별 입력이 그 영역의 마지막 메시지까지로 잘리기 때문이다(§27). 조직관리·성과관리의 코치 턴 37개를 새로 쓴 1차 샘플은 받는 말이 추측하는 꼴로 몰렸다(32개 중 19개).
원인 조사 일곱 건 가운데 여섯 건을 P24-1 에서 고쳤다. 비용 $2.5867(분석 2.0511 + 샘플 0.5356).

**P24-1.** 커밋 aff4c1c(백엔드) · 프론트 587ce02. 테스트 1124 / 0 / 0 (+2 skipped). 2차 샘플 $0.2768(상한 0.5), 분석 0회.

- 가. 한글이 없는 짧은 입력('c'·'sp'·'1')은 수긍이 아니라 읽을 수 없는 입력(`input_anomaly.is_unreadable`, 종류 `unreadable`). 사례 안에서는 안내 한 문장(`input_unreadable`)
  + 다시 묻기 전용 호출(`reask_render` 종류 `unreadable` — 직전 질문이 묻던 것을 열린 꼴로, 다시 고르게 하면 그 칸의 기본 질문). 사례 밖에서는 안내 + 같은 질문.
  꼬리 질문이 둘 가운데 고르게 하는 꼴이면 한 번 다시 쓴다(`coach_v2.asks_pick`, 사유 `alt` — P16-2 판정 '사례 중간 턴은 고르기를 다시 쓰지 않는다'에서 이 항목만 되돌림).
  12/4: 고르는 질문 뒤에 'c' 가 들어왔고, 수긍용 지시('두 가지를 물었으면 앞의 것 하나만')가 앞 선택지를 사실처럼 깔았다.
- 나. 리더 입력 전체가 리더를 높여 묻는 질문 문장이면(`is_question_to_leader`, 종류 `asked_back`) 답으로 세지 않고 안내(`asked_back`) + 같은 질문. 같은 대상에서 두 번째면 종전의
  반복 처리(사례 단계)로 간다. 따옴표 안의 질문, 서술이 섞인 답, 코치에게 되묻는 말, 가벼운 대화·안내·정의·선택 대기 턴은 제외.
  12/4: 조직관리 마지막 훑기에서 이런 입력이 사례 없음으로 읽혀 혁신적 사고가 미확인으로 닫히고 영역이 끝났다.
- 다. 같은 답 판별(직전 답·더 앞 답·기존 사건)은 같은 영역 안에서만 견준다. 12/4: 성과관리의 '팀 밖으로 이어졌는지' 답이 조직관리 때의 답과 0.911 로 같았다.
- 라. 휴식 안내 뒤의 '계속' 버튼 입력에 선택 표식(`kind=choice`, `choice_label`)을 단다 — `/state` 와 관리자 전문 API(`input_anomaly.annotate_choices`, 읽을 때 계산·DB 변경 없음).
  프론트는 말풍선 대신 "리더님 선택 · 계속 진행하기" 알약으로, 관리자 전문 모달은 "대상자 선택 · …" 알약으로 보여 준다.
- 마. 심층 분석 지시문의 담당 업무 맥락 — 낱말만 늘어놓은 답은 풀어 넣는다(`report_text.role_context_line`: "교육팀, 팀장 4명 팀원 교육기획" → "본인은 팀장, 팀원 4명 · 소속·업무: 교육팀, 교육기획").
  문장으로 쓴 답은 그대로. 이 줄을 서술에 옮겨 쓰지 말라는 줄을 붙였다.
- 바. 심층 분석 서술의 문장 끝 말투 — 문체 규칙에 한 줄(`REGISTER_RULE_LINE`) + 뒤처리(`formalize_deep_result`: '~했다·~한다·~이다·~하다'와 흔한 형용사만 '~습니다' 꼴로, 인용은 그대로).
- 마·바로 지시문이 바뀌어 `_DEEP_PROMPT_VERSION_CLAUDE` 를 올렸다(Claude 심층 분석 캐시 무효화). **분석은 돌리지 않았다** — 심층 지시문에 문장을 보탰을 때 측정 칸 수가 무너진 전례(P2-4)가 있으므로
  다음 분석에서 26칸의 측정 수를 먼저 확인한다.
- 2차 샘플(작업 폴더 `sim/p24_sample2_org_perf.md`·`p24_sample2_read.md`): 꼬리 질문 26턴 가운데 받는 말 17턴(65%) — 맞장구 11·궁금 6·공감 0, 추측하는 꼴 0, 사례를 넘어가는 턴 평균 19.0어절.
  남은 것: 빈 턴 1(샘플 스크립트가 출력을 읽지 못함) · 궁금하다는 말이 뒤의 질문과 겹침 · 맞장구에 내용을 간추린 것 1 · 한마디가 '잘 들었습니다' 쪽으로 몰림.
- 문안 대조표(작업 폴더 `sim/p24_question_criteria_table.md`): 26개 하위역량의 여는 질문 2개 · Lv.2~4 기준 · 관점 질문 입력에 들어가는 글. 판단은 적지 않았다.

**P24-2(분석 1회 + 3차 샘플, 저장소 코드 변경 없음).** 비용 $2.3787(분석 2.0836 + 샘플 0.2951, 상한 2.6).

- 분석 1회(aff4c1c 의 마·바 반영, 같은 재구성 세션, 중간 점수 켬): 근거로 측정된 칸 25 + 사례 미확인 1(중심성) — P24-0 과 같다. 심층 지시문에 두 줄을 보탠 것으로 측정 칸 수는 무너지지 않았다.
  점수가 달라진 칸은 자원 및 시간관리 하나(2.5 → 3.0): 판정기가 고른 인용이 '투자 대비 효과를 수치화하지는 않았지만' 절을 뺀 뒷부분만이었고, 게이트 두 회차가 모두 Lv.3 으로 확인했다
  (P24-0 은 그 절을 근거로 Lv.2+). 지시문 변경의 영향인지 회차 사이의 흔들림인지는 한 번으로 가릴 수 없다. 종합 3.0 그대로, 영역은 일관리 2.9 → 3.0 · 자기관리 2.9 → 2.8(사례 깊이 가산).
  '팀장 4명' 류 서술 6곳 → 0곳. 서술 문장 146개 모두 '~습니다' 끝(뒤처리가 고친 문장 0 — 모델이 처음부터 그렇게 썼다). 버린 표시 3 → 2, 검증 미완료 0.
  표: 작업 폴더 `sim/p24b_analysis_real1204.md`.
- 3차 샘플(작업 폴더 `p24/sample_turns3.py` → `sim/p24_sample3_org_perf.md`·`p24_sample3_read.md`·`p24_sample3_raw.jsonl`): 규칙·검사를 줄이고 원칙 + 좋은 예/나쁜 예로 지시,
  받는 말을 넣을지와 꼴은 모델이 정함. 좋은 예는 판정문의 것이 이 전문의 답에서 나온 문장이라 다른 업종의 문장으로 바꿔 넣었다.
  꼬리 질문 26턴 가운데 받는 말 9턴(35%, 모두 한 대목을 짚는 '-군요' 꼴), 꼬리 질문 평균 8.4어절(원래 13.5 · 1차 12.9 · 2차 13.5), 부탁 꼴 1(2차 11), 금지에 걸려 다시 쓴 턴 3(그중 1은 검사가 '알겠습니다'를 추측하는 꼴로 읽은 오탐), 빈 턴 0, p50 1.4초.
  남은 것: 합쇼체 코치의 '-던가요' 2 · 고르게 하는 질문 1 · 질문 문장 둘 1 · 넘어가는 턴 7개가 모두 좋은 예의 틀('방금은/지금까지는 … 이야기였-')로 나감 ·
  넘어가는 말이 앞 이야기와 다음 질문을 사실처럼 이은 것 2 · 좋은 예의 낱말('끝내')을 옮긴 것 1.

## §75. P24-3 — 1차 샘플 방식 대화 + 질문 문안·채점 기준 + 확인 (2026-12-09, push 승인 대기)

커밋 75df003. 테스트 1155 / 0 / 0 (+2 skipped). 비용 $2.8555(시뮬 2회 0.8054 + 분석 1회 2.0501, 상한 3.3).

**A. 대화(V2 + Sonnet 경로에서만 — 스위치를 새로 두지 않았다).** 사용자가 세 샘플 가운데 1차(`sim/p24_sample_org_perf.md`)를 골랐다.

- 사례 안 턴(`coach_v2.render_s` mid·wrap): [받는 말 한 문장] + [질문]. '질문만'·'앞 절 6어절'·마무리 턴의 이해 확인 + 고정 알림을 이 경로에서 뺐다.
  받는 말 검사(`recv_issues`): 15어절 · 간추림(리더 답과 겹친 내용 낱말 넷 이상) · 값 매김 · 리더가 아닌 사람의 속마음 단정(`recv_other_mind`) ·
  같은 표현 영역당 두 번 · 연달아 같은 끝맺음 → 1회 다시 쓰기. 다시 쓴 뒤에도 값 매김·남의 속마음 단정이 남으면 받는 말을 떼고 질문만 낸다(그 밖은 그대로 내고 기록).
  리더 답에 받을 내용이 없으면(내용 낱말 하나 이하) 받는 말이 없어도 다시 쓰지 않는다.
- 넘어가는 턴(`coach_s1.render_bridge`): [끝난 이야기에 한마디] + [잇는 말] + [여는 질문], 45어절. 고정 문구·하위역량 이름·질문 둘은 쓸 수 없는 결함(두 번 다 그러면 종전 고정 넘김말 +
  사전 질문으로 떨어진다), 앞 이야기를 가리키는 말이 든 질문·길이·한마디의 결함은 한 번 다시 쓰고 남으면 그대로 낸다.
- 영역 시작(`render_area_open`): [호응] + [정의 한 문장] + [하위역량 목록 — 12/3 에 뺀 것을 되살림] + [이음말 + 첫 질문]. 호응·이음말만 모델이 쓰고 첫 질문은 사전 문안 그대로다.
  Lucas 정의 문형은 "저희는 ○○를 '…'으로 봅니다."
- 영역 마무리(`render_final_ask` → 답 → `render_final_receive` + 정해진 안내): 영역을 닫기 직전에 근거가 가장 약한 하위역량(`bei_engine.weakest_sub` — 미확인 → 사례 없음 → 리더 턴이 가장 적은 것)을
  `final_ask` 표시의 짧은 사례로 열어 하나만 더 묻는다(영역 예산 밖의 한 턴). 그 답은 꼬리 질문 없이 닫으며 매핑해 원장에 적는다. 사례를 하나씩 늘어놓는 종전 요약은 이 경로에서 나가지 않는다.
  결정기가 스스로 낸 영역 닫기에는 '하나 더'가 없다(종전 요약).
- 말투: 합쇼체 코치는 질문도 합쇼체. Lucas 는 이 경로에서 합쇼체 기준으로 지시·검사한다(`coach_v2.formal_alias`). 사전 질문 어미표의 Lucas 도 합쇼체로 바꿨다(전 경로). 등록표의 Lucas 는 그대로.

**B. 질문 문안과 채점 기준(사용자 확정).** 여는 질문 여섯 개(문제해결 1·2, 인재육성 1, 중심성 1, 전략적 사고 2, 성과지표 관리 1). 인재육성: Lv.2 에 실무 기회(도전적 과업) 포함 ·
2.5 = 맡기면서 기대를 구체적으로 설명 · Lv.1 은 그 서술의 행동이 발화에 있을 때. 디지털 활용 능력: Lv.3 = 도구를 도입해 팀의 일하는 방식을 바꾸고 정착 · 3.5 = 그에 더해 연계·자동화를 본인이 만들어 씀
(이 3.5 에는 팀 밖 대상 확인을 하지 않는다 — `HALF3_IN_TEAM_SUBS`, 지시에 없던 코드 변경). Claude 쪽 심층·게이트·중간 점수 캐시 버전을 올렸다(26칸 모두 새로 판정된다).

**C. 확인 — 시뮬 2회(디테일형 팀장 × Lucas·Ella, 조직관리·성과관리, 중간 점수 끔).** 집계 `sim/p243_stats.md`, 읽기용 `sim/p243_read_Lucas.md`·`p243_read_Ella.md`, 기존 도구 표 `sim/regression_p243_v2.md`.

- 0이어야 하는데 0이 아닌 것: 깨진 문장 1(Ella 넘어가는 턴의 ',.' — 잇는 말이 구절로 끝났다) · 말투 어긋남 1(Ella 세션 종료 턴의 '준비됩니다' — 종료 문구를 맨 끝에서 그대로 놓게 되면서 말투 보정을 건너뛴다).
  빈 턴·서버 오류·형식미해결·누설·물음표·주입 대응 경로·자기 질문 못 받은 하위역량은 0.
- 받는 말: 사례 안 턴 23개 가운데 22개(두 코치 모두 96%). 같은 표현 최다 — Lucas 조직관리 '…것 같습니다' 5회(연달아), Ella 조직관리 '…것 같아요' 4회. 다시 쓰고도 남은 것 Lucas 4 · Ella 2.
  검사 기준으로 간추림 Lucas 2 · Ella 0, 값 매김 0, 남의 속마음 단정 0. 읽어서 보면 리더 답의 내용을 깔고 공감하는 꼴이 Lucas 7 · Ella 4, 값 매김 Ella 2, 팀원의 속을 짐작한 것 Ella 1.
- 넘어가는 턴: 각 7개, 평균 27.7 · 26.0 어절(45 초과 0). 고정 문구가 나간 턴 Lucas 0 · Ella 1(두 번 다 고정 문구라 종전 넘김말로 떨어짐). 잇는 말 13개가 '이번에는 … 쪽으로' 틀.
- 영역 시작 4턴 모두 호응 + 정의 + 목록 + 이음말 + 첫 질문으로 나갔다. 영역 마무리 4턴 모두 '하나만 더'가 나가고 답 뒤에 닫혔다. 그 답이 그 하위역량 근거로 적힌 것 3 / 4
  (Ella 성과관리는 앞의 일을 다시 말한 답에 채워진 칸이 없어 사례 없음으로 닫혔다).
- 새 문안: 문제해결 1·성과지표 관리 1 이 두 세션에서 나갔다(Ella 문제해결은 사전 문안 그대로, 나머지는 모델이 말을 바꿈). 전략적 사고는 1번 문안이 나가 새 문안(2번)은 나가지 않았다.
- 영역 리더 턴: Lucas 15 · 19, Ella 17 · 17(예산 16 · 18 에 '하나 더' 한 턴). 응답 시간 p50 3.4 · 4.0초, p95 7.6 · 7.5초 — 넘어가는 턴이 p50 7.5 · 6.8초로 가장 느리다.

**C. 확인 — 분석 1회(B 반영, 재구성 세션 sim_real1204_6, 중간 점수 켬).** 표 `sim/p243_analysis_real1204.md`.

- 근거로 측정된 칸 25 → 26(사례 미확인 1 → 0). 종합 3.0 → 3.2.
- 점수가 달라진 칸 5개: 인재육성 1.0 → 2.0(판정기 주장 3 → 2, 게이트 두 회차 모두 Lv.2 — '부족한 역량·경험을 파악했다는 언급이 없어 Lv.2 요건이 온전하지 않으나 Lv.1 서술에도 맞지 않는다') ·
  디지털 활용 능력 2.0 → 3.0(주장 2 → 3, 두 회차 모두 Lv.3 — 공통 진행표를 도입해 주간 회의를 그 도구로 진행) · 공감 2.5 → 3.0 · 업무분장 2.0 → 3.0 · 중심성 미확인 1.0 → 2.0.
  뒤의 셋은 기준을 고치지 않은 칸이다 — 버전을 올려 26칸이 모두 새로 판정됐고, 게이트 회차가 갈린 칸들이다(공감 2·3·3, 중심성 버림·2·2). 기준 변경의 영향인지 회차 사이의 흔들림인지는 한 번으로 가릴 수 없다.

## §76. P24-4 — P24-3 판정 반영 + push 전 마지막 수정 + 확인 시뮬 1회 (2026-12-09, push 승인 대기)

커밋 ea8c6b0. 테스트 1179 / 0 / 0 (+2 skipped). 비용 $0.3383(코치 쪽 0.3295 + 시뮬 리더 쪽 0.0088, 상한 0.6), 분석 0회.

**판정(P24-3).** 지시와 다르게 정한 것은 아래에서 바꾸는 것 말고 인정 · 디지털 활용 능력에서만 Lv.3+ 의 팀 밖 대상 확인을 끈 것 인정 · 인재육성 2.5 문장 교체 인정.

**수정(V2 + Sonnet 경로).**

1. 영역 마무리 — 어떤 경로로 닫히든 새 마무리를 쓴다. 결정기가 스스로 영역을 닫는 턴(명시적 종료 요청 · MAX_TURNS · bei_state close)에도 종전의 긴 요약이 나가지 않고
   `coach_s1.render_area_close` 가 [잘 들었다는 말] + [공통된 방향 한 문장] 을 쓰고 정해진 안내("이어서 '○○'로 넘어가겠습니다.")가 붙는다. '하나만 더'는
   리더 답 수가 `영역 예산 + 1` 에 닿았으면 열지 않는다(`final_ask_skip=budget`). **정한 것**: P24-3 의 "영역 예산에 이 한 턴을 더함"을 유지했다 — 예산을 정확히 다 쓴 영역은
   더한 한 턴이 남아 있으므로 질문이 나간다. '영역 예산을 다 썼으면 질문 없음'이 뜻이었다면 `_next_after_close` 의 한 줄(`>= 예산`)로 바꾼다.
2. '하나만 더' 질문 — "이미 들은 이야기 가운데 하나를 가리켜 물어도 된다"를 지우고, 그 하위역량의 단서(`must_ask_cue` — 아래 4)와 그 하위역량으로 이미 묻고 답을 들은 대화를 입력에 넣는다.
   같은 대목을 더 말해 달라고 청하는 꼴(`_FINAL_REASK_RE`)은 다시 쓰기 대상. 리더가 앞의 일을 다시 말해도(글자 그대로 되풀이한 경우 포함) 사례 없음으로 닫지 않고,
   매핑이 그 하위역량을 짚지 않으면 그 답을 '약' 근거 한 줄로 적는다(`final_label=added`). 없다는 답만 사례 없음이다.
3. 받는 말 — 앞에서 한 받는 말 문장 목록 대신 [이번 받는 말에 쓰지 않을 꼴](이 영역 직전 세 번의 끝맺음 + 이미 두 번 쓴 표현)을 처음 생성 지시에 넘긴다(`recv_avoid_block`).
   리더의 마음·성과를 단정하는 꼴(`recv_verdict` — '…크셨습니다' · '…빠르셨네요' · '…세심했을 것 같아요' 류)을 값 매김 검사에 더했다. 같은 원칙 한 줄을 지시문에도 넣었다(지시에 없던 것).
4. `SUBCOMPETENCY_MUST_ASK` 네 항목(문제해결 · 인재육성 · 중심성 · 성과지표 관리)을 새 문안·기준에 맞췄다.
5. 디지털 활용 능력 2.5 문장 교체. 이 칸을 `NEEDS_REVIEW_SUBS` 에서 뺐다(지시에 없던 것 — 검토자가 문장을 확정했으므로). 중간 점수 캐시 버전 half-v7.
6. 넘어가는 턴의 ',.' 정리(`_end_mark` · `_join_mark`) · 세션 종료 문구에 말투 보정 · 마지막 영역의 닫는 받는 말에 감사 인사 금지(종료 문구의 "감사합니다"와 겹치지 않게) ·
   잇는 말 지시에 다른 꼴의 뼈대 세 개 + 이 영역의 앞 넘어가는 턴이 시작한 말(지시에 없던 것).
7. Jessica 의 영역 정의 문형 "…으로 정의합니다." → "…으로 봅니다." Daniel("…으로 보고 있습니다.")·Lucas 는 그대로.

**1번의 스텁 라우트 확인(`tests/test_p24e.py`).** 예산 3 · 리더 답 4 로 닫히는 턴: "이 영역의 이야기, 잘 들었습니다. 이어서 '성과관리'로 넘어가겠습니다."(Ella: "…잘 들었어요. 이어서 '성과관리'로 넘어갈게요.") —
'하나만 더' 없음, 긴 요약 없음. 스텁에는 모델이 없어 방향 문장이 빠진다 — 세 토막은 가짜 모델 단위 테스트로 확인했다. 결정기가 스스로 닫는 경로(MAX_TURNS)도 같은 글이다.

**확인 시뮬 1회(디테일형 팀장 × Lucas, 조직관리·성과관리, 중간 점수 끔).** 집계 `sim/p244_stats.md`, 읽기용 `sim/p244_read_Lucas.md`, 기존 도구 표 `sim/regression_p244_v2.md`.
해요체 코치는 돌리지 않았다(지시가 Lucas 1회) — 해요체 쪽은 스텁 라우트 테스트(Ella)만 거쳤다.

- 0이어야 하는 것: 전부 0(빈 턴 · 서버 오류 · 형식미해결 · 깨진 문장 · 누설 · 말투 어긋남 · 물음표 · 주입 대응 경로 · 자기 질문 못 받은 하위역량 — 자기 질문 4/4 · 5/5). 전문을 읽어서도 말투·',.' 0.
- 영역 마무리 2턴 모두 '하나만 더'가 나가고 답 뒤에 닫혔다. 시뮬 리더가 두 번 다 앞의 일을 다시 말했고 둘 다 그 하위역량 근거로 적혔다(변화관리 강 · 성과평가 약).
  조직관리 질문은 아직 안 드러난 행동(정착)을 물었으나 "그렇게 바꾼 방식" · "시범이 끝난 뒤"로 앞 이야기를 가리켰다. 성과관리 질문은 자기 질문과 주제가 거의 같다(성과평가의 단서는 4번 대상이 아니다).
- 받는 말 22 / 22. 연달아 같은 끝맺음 최장: 사례 안 턴만 보면 조직관리 4번 · 성과관리 6번, 넘어가는 턴까지 순서대로 보면 두 영역 모두 4번 — 모두 '-겠습니다'(P24-3 Lucas 는 '같습니다' 5번).
  같은 표현 최다: 조직관리 '…않으셨겠습니다' 4회, 성과관리 사례 안 2회(전체 순서로는 '…같습니다' 4회). 단정 꼴은 검사 기준 0건(P24-3 1건).
- **몰림이 남은 원인(시뮬 뒤 확인 — 고치지 않았다).** 깊은 사례 중간 턴의 선행 호출(`_v2_spec_mid`)이 `coach_said` 를 넘기지 않아 그 14턴에는 '쓰지 않을 꼴'도 되풀이 검사도 걸리지 않았다
  (P24-3 75df003 때부터 있던 누락). 그 14턴은 모두 '-겠습니다'로 끝났다. 이력이 넘어간 8턴은 7턴이 목록 밖 끝맺음이고 1턴만 목록의 꼴로 끝났다.
- 넘어가는 턴 7개: 평균 31.7어절(최대 35, 45 초과 0) · 고정 문구 0 · ',.' 0. 잇는 말이 '이번에는'으로 시작한 턴 2 / 7(P24-3 6 / 7), 가운데에 든 것까지 4 / 7.
  새로 '…(으)로 눈을 돌려 보면' 3 / 7 · '-보면,' 꼴 5 / 7 — 지시문에 넣은 뼈대('-어 보면')를 따라간 것으로 보인다.
- 그 밖에 읽어서 본 것: 한 턴 두 물음 1 · 솜씨 평가에 가까운 받는 말 1("…꼼꼼하게 살피셨겠습니다") · 답하는 태도를 말한 한마디 2 · 같은 답 안내 턴에 넘어가는 턴의 잇는 말까지 다시 붙음 1.
- 영역 리더 턴 17 · 16(예산 16 · 18). 응답 시간 p50 3.5초 · p95 7.6초 · 최대 8.0초(넘어가는 턴 p50 6.2 · 하나만 더 5.8 · 영역 닫기 4.7).

## §77. P24-5 — push 전 두 가지: 선행 호출의 받는 말 이력 · 같은 답 안내 턴 (2026-12-09, 시뮬·분석 없음, 비용 0)

**판정(P24-4).** '하나만 더'의 예산 기준(리더 답 수가 영역 예산 + 1에 닿으면 열지 않음)은 지금대로 둔다. 지시와 다르게 정한 것 전부 인정.

1. **선행 호출에 받는 말 이력.** 깊은 사례 중간 턴을 슬롯 판정과 동시에 쓰는 `_v2_spec_mid` 가 `render_s` 에 `coach_said`(이 영역에서 코치가 한 말)를 넘긴다.
   그 경로에도 처음 지시의 [이번 받는 말에 쓰지 않을 꼴]과 되풀이 검사(`recv_repeat` · `recv_same_end`)가 걸린다. 호출 구조(판정과 동시에 시작, 판정 결과 중간 턴이 아니면 버림)는 그대로다.
   테스트: 스텁 라우트에서 선행 호출만 가짜 모델로 돌려 — 선행 호출 8회 모두 이력이 넘어가 입력에 토막이 들어갔고, 같은 끝맺음·표현으로 쓴 6회가 검사에 걸려 다시 썼다.
2. **같은 답 안내 턴은 [안내 문구] + [질문 문장]만.** 넘어가는 턴은 잇는 말이 구절이면 질문과 한 문장으로 이어져, 직전 코치 턴의 마지막 질문 문장을 문장 단위로 뽑으면 잇는 말이 딸려 왔다.
   넘어가는 턴을 쓸 때 그 턴의 질문 문장을 사례에 적어 두고(`open_q` — `_bridge_finish` 의 `meta["question"]`), 같은 답 안내 턴(직전 답 되풀이 · 앞 답 되풀이)은
   직전 코치 턴이 그 문장으로 끝날 때 그 문장만 다시 붙인다(`coach_s1.question_only`, 기록 `reask_q_only`). 그 밖에는 종전대로 마지막 질문 문장이다.
   범위는 지시대로 같은 답 안내 턴 둘뿐이다 — 되묻기·읽을 수 없는 입력 등 다른 다시 묻기 턴은 종전대로 마지막 질문 문장을 붙인다.
   테스트(p244 Lucas 의 그 턴 입력): "앞에서 하신 이야기와 같습니다. 다시 여쭙니다. 올해 들어 계획이 틀어졌는데도 끝까지 밀고 나가 보셨던 일이 있으십니까?"

테스트 1185 / 0 / 0 (+2 skipped). 실모델 확인은 하지 않았다(지시: 비용 0) — 1번이 실제 끝맺음 몰림을 얼마나 푸는지는 다음 실세션·시뮬에서 본다. §27 에 여섯 줄을 더했다.

## §78. P25 — 12/9 실세션(Lucas 5영역, 리포트 38) 검토 반영 (2026-12-09, 확인 시뮬 2회, 분석 0회, push 승인 대기)

검토자가 받는 말에서 지적한 것은 셋이다 — 문맥과 맞지 않는 내용 · AI 가 쓰기에 어색한 표현 · 영역마다 되풀이되는 멘트. 1차 샘플 방식의 틀(매 턴 받는 말, 공감하는 말투)은 그대로 둔다.

### A. 코치의 말 (커밋 c809509)

1. **코치 자신의 감각·감정·기억을 말하는 꼴 금지.** `coach_v2.self_sense` — 사례 안 턴, 넘어가는 턴, 영역 시작·마무리, 고정 문구 전체에 건다. 걸리면 한 번 다시 쓰고, 남으면 그 문장만 떼고 질문은 둔다(`drop_self_sense`).
   실세션 전문의 코치 말에 돌려 21문장이 걸리는 것을 먼저 확인했다(`.fm_work/p25/calib_real.py`).
2. **넘어가는 턴의 한마디.** 리더 답의 한 가지를 말하듯 받는 꼴, 8어절 이하(`CLOSING_MAX_EOJEOL`). 합쇼체 코치도 이 한마디는 -군요/-네요 로 맺는다. 다시 쓴 뒤에도 8어절을 넘으면 그대로 두고 기록한다.
3. **문맥에 맞는 받는 말.** 리더의 답에 어려움·반대·압박·실패·부담을 말한 대목이 있는지를 코드가 낱말로 가린다(`hardship_said`). 있으면 공감하는 말, 없으면 답의 한 가지를 받는 말 — 지시문을 그 갈래에 맞춰 조립한다(조건부 조립).
   답에 어려움이 없는데 받는 말이 짐작으로 맺거나 어려움·마음을 말하면 `recv_invent` 로 걸려 한 번 다시 쓴다. 실세션의 어긋난 두 예는 테스트에 고정했다.
   합쇼체 코치도 '답의 한 가지를 받는 말'은 -셨군요/-시네요 를 쓴다(지시문의 예가 그 꼴).
4. **되풀이되는 멘트.**
   - 영역 시작의 호응: 다섯 문형을 영역 순서로 배정(`AREA_RECV_FRAMES`). 모델은 호응 한 문장만 쓰고, 문형을 따르지 않았거나 금지 꼴이면 종전 고정 문장으로 바꾼다. 따옴표 인용은 한 군데까지(`one_quote`). 이음말은 영역 순서 고정 문장(`AREA_BRIDGES`).
   - 영역 마무리: 첫 문장은 영역 순서 고정 문장 다섯(`FINAL_THANKS`), '하나만 더' 알림은 네 가지를 영역 순서로(`FINAL_NOTICES`). 세션의 마지막 영역에는 '넘어가기 전에 …'를 쓰지 않고 첫째 문구로 바꾼다.
   - '같은 표현 영역당 두 번' 제한을 없애고 '세 번 연달아 같은 꼴 금지'(`recv_run` — 끝맺음 갈래 또는 표현 갈래가 세 번 연달아)로 바꿨다. 뜻을 밝히는 말('…듣겠습니다')은 짐작 꼴 '겠'으로 세지 않는다.
5. **깨진 받는 말.** 받는 말이 질문 앞에 절로 붙은 꼴(`recv_glued`), 40어절을 넘는 문장(`long_sentence`), 겹친 부정(`double_negative`). 걸리면 한 번 다시 쓰고, 남으면 받는 말을 떼고 질문만(`unglue`).
6. **팀 밖 확산 질문.** 팀 밖을 물은 턴의 답을 세션 기록에 적어 둔다(`spread_notes` — 영역·사례 표지·턴·답·그 사례에서 리더가 한 말, 최대 12개, 원장 되돌리기 대상).
   새 사례가 열릴 때 ① 같은 영역의 앞 사례를 다시 말한 것(`repeat_of`)이면 그 사례의 기록을, ② 다른 영역의 기록은 기존 슬롯 판정 호출의 '같은 일' 후보에 최대 2개를 더해 판정한다(추가 호출 없음 — 판정 입력만 길어진다. 스텁·판정 실패 때는 규칙 판별기).
   같은 일로 판별되면 그 사례에 `spread_ref` 를 달고, 그 사례의 질문 계획은 팀 밖을 다시 묻지 않는다(`plan "prior"`). 분석 쪽은 그 사례 글 끝에 앞서 들은 답을 덧붙인다(`episode_context._spread_text`, 다른 영역이면 '(○○ 대화에서)' 표기).
   처음에 생각한 낱말 겹침 규칙은 실세션 수치로 갈리지 않아 버렸다.
7. **라포.** 긍정적인 짧은 답에는 '네.' 대신 밝게 받는 고정 문구(코치별 2종, 앞 턴이 첫째로 시작했으면 둘째). Lucas 종료 문구에서 '오늘 짚은 장면 하나면 충분합니다.'를 뺐다.

### B. 멈춤과 휴식 안내 (백엔드 c809509 · 프론트 58852a5)

- **재현(무료, 스텁 서버 + 헤드리스 브라우저).** 새 방식 + Sonnet 에서 40분 휴식 제안 턴의 코치 말이 빈 문자열로 내려갔다. 화면에는 빈 말풍선과 선택 막대('코치가 오늘은 쉬어가는 것을 제안했어요 …')만 보이고, 입력창은 열려 있다. 안내 없이 입력이 막히는 경로는 찾지 못했다.
- **원인(코드로 확인).** 휴식 제안 조립이 `needs_user_decision and _backend_pause_suggested and clean_reply` 조건 안에 있었다. Sonnet 경로는 여는 턴의 받는 말을 따로 부르지 않아 그 자리의 `clean_reply` 가 늘 비어 있고, 그래서 안내 문구·선택 대기 저장·원장 되돌리기가 통째로 건너뛰어졌다. 12/4 전문에도 같은 꼴('리더님 선택 · 계속 진행하기'만 있고 그 앞 코치 말이 없음)이 있다.
- **확인 못 한 것.** 12/9 그 자리가 실제로 40분째였는지, 서버 응답 자체가 끊긴 경우였는지는 운영 로그 없이 가를 수 없다(지시: 운영 로그·DB 조회 안 함).
- **수정.** ① 조건에서 `clean_reply` 를 빼 코치 말이 비어도 안내 문구가 나가게 했다. ② 휴식 뒤·'계속 진행하기' 뒤 다시 나가는 질문 앞에 잇는 말 한 문장(`intro_messages.resume_lead` — '계속' 직후는 코치별 기존 문구, 쉬었다 돌아온 턴은 '다시 오셨으니 하던 이야기를 이어 가겠습니다.').
  ③ 프론트: 20초 응답이 없으면 안내 막대와 [다시 시도](요청은 그대로 기다림), 100초에 요청을 끊는다. [다시 시도]는 `/turn_stage` 와 `/state` 를 먼저 맞춰 보고 그 턴이 기록에 없을 때만 같은 답을 다시 보낸다(같은 답 두 번 저장 방지). 내용이 빈 코치 말은 말풍선을 그리지 않고, 휴식 선택 대기면 안내 한 줄을 놓는다.

### C. 리포트 PDF (프론트 0e617a8)

원인 커밋 266cbf8(11/12). html2canvas 가 복제본의 `<svg>` 에 계산된 width·height·margin 을 인라인으로 박아, 좁은 창(767px 이하 · 1024px 미만)의 화면용 크기가 PDF 용 복제본에 남았다.
리포트 37 과 38 의 차이는 저장한 창의 폭이다(38 은 약 743px 로 추정 — 그림 높이에서 역산). `onclone` 맨 앞에서 복제본의 맨 바깥 `<svg>` 인라인 크기·여백을 지운다. 로컬 600/760/1000/1440 폭 모두 19쪽·같은 구성.

### 확인 시뮬 2회 (V2 + Sonnet, FM_HALF_LEVEL 끔, detail_team_lead × Lucas · Ella, 조직관리·성과관리)

| 항목 | Lucas | Ella |
|---|---|---|
| 금지 꼴(코치 자신의 감각·감정·기억) | 0 | 0 |
| 넘어가는 턴 한마디 — 수 / 실세션 꼴 / 8어절 초과 | 7 / 0 / 0 | 7 / 0 / 0 |
| 답에 없는 어려움을 붙인 받는 말(읽어서) | 0 | 0 |
| 깨진 꼴(붙은 받는 말·40어절 초과·겹친 부정) | 0 | 0 |
| 같은 꼴 세 번 연달아 | 0 | 0 |
| 팀 밖 질문 — 물은 사례 수 / 같은 일에 다시 물은 수 | 2 / 0 | 3 / 0 |
| 빈 턴 · 서버 오류 · 형식미해결 · 깨진 문장 · 누설 · 말투 어긋남 · 주입 경로 · 자기 질문 못 받은 하위역량 | 전부 0 | 전부 0 |
| 물음표가 잘못 붙은 문장 | 0 | **1** |
| 한 턴 두 물음 | 1 | 0 |
| 응답 시간 전체 38턴 p50 / p95 | 3.5 / 7.7초 | 3.2 / 6.9초 |
| 비용(코치 쪽 + 시뮬 리더 쪽) | 0.4347 + 0.0093 | 0.4010 + 0.0092 |

합계 0.8542 USD(상한 1.2). 테스트 1232 / 0 / 0 (+2 skipped). 산출물: `sim/p25_read_Lucas.md` · `p25_read_Ella.md` · `p25_stats.md` · `regression_p25_v2.md`, 집계 `.fm_work/p25/p25_report.py`.

Ella 세션에서 리더가 성과관리의 앞 사례(낮은 등급 면담)를 두 번 다시 꺼냈고, 그 사례에서 이미 들은 팀 밖 답이 두 사례에 이어져(`spread_ref`) 팀 밖 질문이 다시 나가지 않았다. 영역을 건너는 판정(②)은 두 시뮬에서 그 상황이 나오지 않아 실모델로는 확인하지 못했다.

**남은 결함 — 시뮬 뒤에는 고치지 않았다.**
- 물음표가 잘못 붙은 문장 1(Ella '…들려주세요?') · 한 턴 두 물음 1(Lucas).
- 리더가 말한 사실을 짐작 꼴로 받음 4(Lucas '실적 걱정이 나왔겠습니다' 등 2 · Ella 2).
- 받는 말이 직전 답이 아닌 그 앞 답의 내용을 받음 2(Lucas 같은 답 안내 뒤 턴 · Ella 넘어가는 턴 한마디).
- 리더가 '따로 기억나지 않는다'고 한 것을 '없었다'로 바꿔 받은 넘어가는 턴 한마디 2(Lucas).
- 어색한 꼴 2(Lucas '…나선 것이시네요' · Ella '마음이 가벼웠을 리 없겠어요').
- 같은 내용(실적 걱정)을 세 턴 연달아 받음(Ella, 끝맺음이 달라 검사에 걸리지 않음). 받는 말 끝맺음이 '-셨군요'로 몰림(Lucas 11/24 · Ella 12/24).
- 팀 밖 질문 판별이 '팀 안팎의 다른 분들' · '팀 안으로 한정됐는지' 꼴을 잡지 못해 그 답이 기록에 남지 않음(2건).
- 팀 밖 처리 흔적(`spread_note` 등)이 턴 기록 목록에 없어 세션 원장으로만 볼 수 있음.
- 넘어가는 턴 잇는 말이 '… 쪽으로 가 보면 / 가 볼게요' 틀로 몰리고 쉼표가 어색한 곳 2(Lucas).
- Ella 종료 문구의 '… 한동안 곁에 머물러 주면 좋겠어요.'(코치의 바람 — 지시는 Lucas 문구만 삭제).
- 실모델로 확인하지 못한 것: 라포의 밝은 문구(시뮬 스몰톡이 밋밋한 답) · 휴식 제안 턴과 재개 턴(시뮬이 40분에 닿지 않음) · '하나만 더' 문구 돌려 쓰기(두 영역 시뮬의 둘째 영역이 마지막 영역이라 같은 문구) · 분석 쪽의 팀 밖 답 덧붙임(분석 0회).

§27 에 두 줄을 더했다(종합 피드백의 '조직이 커져 … 병목' 틀 · '스트레스 관리 워크숍' Lv.3 도달 목표 문구).

### P25-1 — 판정 반영과 push 전 수정 두 가지 (2026-12-09, 시뮬·분석 없음, 비용 0)

**판정.** '지시와 다르게 정한 것' 전부 인정 — 합쇼체 코치가 사례 안 받는 말에 -셨군요/-시네요 를 쓰는 것 포함(사용자가 전문을 읽고 받아들임).

1. **종료 문구의 바람 문장 삭제.** 코치 자신의 바람을 말하는 끝 문장을 뺐다 — Ella('… 한동안 곁에 머물러 주면 좋겠어요.') · Daniel('… 작은 기준이 되기를 바랍니다.') · Olivia('… 조용히 남아 있기를 바라요.') · Michael('… 다음 한 걸음이 나오길 바라요.') · 기본 문구('… 작은 기준이 되기를 바랍니다.').
   Jessica 의 끝 문장('오늘 꺼낸 장면 하나가 다음 선택의 기준이 될 겁니다.')은 바람·감정이 아니라 전망을 말하는 꼴이라 그대로 두고 보고에 적었다. 감사 인사는 그대로다.
   → 판정(같은 날): Jessica 의 그 문장도 삭제. 따로 push 하지 않고 다음 묶음에 포함한다. 이제 여섯 코치와 기본 문구 모두 리포트 안내 문장으로 끝난다.
2. **팀 밖 질문 판별에 두 꼴 추가.** '팀 안팎 …' · '팀 안으로(에·에서) 한정(국한) …'. p25 전문의 두 턴(Lucas 성과관리 t13, Ella 조직관리 t18)이 잡히고, 그 답이 팀 밖 기록으로 남는 것을 테스트로 확인했다. 12/9 실세션 전문에서 새로 잡히는 코치 턴은 없다.

테스트 1235 / 0 / 0 (+2 skipped). §27 에 일곱 줄을 더했다.

## §79. P26-1 — 하위역량 5점 척도: 기준 표와 ① 채점 (2026-12-10, 분석 0회, 비용 0, push 없음)

하위역량 점수를 5점 만점으로 바꾼다(단계를 다섯으로 다시 나눔 — 숫자 환산이 아니다). 전부 스위치 `FM_SCALE5=1` 뒤이고, 꺼져 있으면 지시문·캐시 열쇠·점수가 글자까지 종전과 같다.
이 단계는 ① 채점(기준 표·판정기·게이트·병합·영역 점수·척도 표시)까지다. 이름표를 쓰는 화면·추천 교육·관리자 집계는 ②, 대화 쪽 질문 계획은 ③이다.

### 공통 틀 (사용자 결정 2026-12-10)

| 점수 | 이름표 | 뜻 |
|---|---|---|
| 1.0 / 1.5 / 2.0 | Lv.1 인식 · Lv.2 수행 | 종전 문장 그대로 |
| 2.5 | | 스스로 되풀이해 하고 있으나 본인이 만든 기준·방식은 발화에 없음 |
| 3.0 | Lv.3 기준 수립 | 리더가 기준이나 방식을 직접 만들었고 실제로 적용해 봄(한 번이어도 됨). 팀원에게 넓히려는 행동은 발화에 없음 |
| 3.5 | | 그 기준·방식을 팀의 것으로 만들려는 행동(공유·설명·설득·시범 적용·점검 가운데 하나 이상). 팀원들이 계속 따르고 있다는 내용은 없음 |
| 4.0 | Lv.4 팀 정착 | 종전 3.0 문장 글자 그대로(팀의 방식으로 자리 잡음) |
| 4.5 | | 팀 밖으로 나감 — 다른 부서가 실제로 씀(운영 여부 무관) 또는 한두 부서의 공식 제도. 결과 전달에 그치면 4.0 |
| 5.0 | Lv.5 조직 확산 | 공식 제도, 세 부서 이상 또는 전사 |

자기관리 셋과 신뢰형성·동기부여·공감의 이름표는 Lv.4 체계적 실천 / Lv.5 긍정적 영향. '노력함'은 판정 낱말로 쓰지 않는다.

### 기준 표

- `diag_project/data/scale5.py` — 26개 × 1.0~5.0 아홉 문장(`CRITERIA`)과 유형(`SUB_TYPES`: 확산형 14 · 반복 또는 기준 수립 2 · 그 역량 안에서 최선 3 · 자기 범위 안 3 · 정의서 기준 2 · 실행력 1 · 디지털 1). 버전 `SCALE5_VERSION`.
- 문서 `docs/criteria_5scale_2026-12.md` 는 코드에서 나온다(`tools/make_scale5_doc.py`, `--check` 는 글자 일치 확인 — 테스트가 같은 확인을 한다).
- 문장별 출처는 `docs/criteria_5scale_origin_2026-12.md`. 옛 문장(1.5·2.0·자기관리 전부·최선형 4.0~5.0·확산형 4.0·5.0)은 옛 문서에서 기계로 옮겨 글자가 같다. 1.0 은 역량 정의서 Lv.1 서술.
- **기준 문장은 사용자 확인 전이다.** 확인 뒤 재분석(최대 4회)으로 본다.

### 채점 (스위치가 켜졌을 때)

- **판정기(영역별 심층 분석).** 루브릭 블록이 하위역량마다 아홉 문장 + [유형] + 정의서 Lv.1·Lv.2 행동 예시로 바뀌고(`_build_rubric_block_s5`), 수준 판정 규칙은 `S5_LEVEL_RULE`. level 은 정수 1~5. 캐시 열쇠에 `s5:` 성분이 붙는다.
  정의서의 Lv.3·Lv.4 행동 예시는 싣지 않는다 — 수준의 뜻이 달라져(종전 Lv.3 예시의 '스스로 설정함'은 이제 Lv.3 이지 Lv.4 가 아니다) 틀린 안내가 된다.
- **게이트.** 규칙 1~5·7·8 은 글자 그대로. 규칙 6(설계 = Lv.3) → '다섯 수준의 뜻'(리더가 기준·절차를 제안해 팀의 방식이 된 것은 Lv.4 의 충분조건), 규칙 9 → Lv.5 범위(공식 제도, 세 부서 이상 또는 전사),
  규칙 10 사이 표시(Lv.1+~Lv.4+), 규칙 11 팀 밖 근거의 출발(리더 본인의 제안·설계가 없으면 팀 안 근거로만), 규칙 12 유형, 규칙 13 Lv.4 이상의 인용(`level_quote`)과 Lv.5 의 팀 밖 대상 낱말(`level_target`).
- **코드 확인**(`s5_level_check`, `half_mark(top=5)`).

| 확인 | 대상 | 실패하면 |
|---|---|---|
| 인용이 리더 발화 원문에, 그 하위역량의 근거 사례 안에 있는가 | Lv.4·Lv.5 전 유형 | Lv.3 |
| 리더 발화에 기간·주기·기록 낱말이 있는가 | Lv.4·Lv.5 — 자기 범위 안·그 역량 안에서 최선 | Lv.3 |
| 팀 밖 대상 낱말이 인용에 글자 그대로 있고 자기 팀이 아닌가 | Lv.5 — 확산형(반복 또는 기준 수립 포함)·실행력·디지털 | Lv.4 |
| 표시 인용의 원문·근거 사례 대조(종전과 같음) | Lv.1+~Lv.4+ | 표시 버림 |
| 표시 인용의 팀 밖 대상 낱말 | Lv.4+ — 확산형(반복 또는 기준 수립 포함)·실행력 | 표시 버림 |

  수준이 코드 확인으로 바뀌면 표시는 버린다(종전과 같음). 사유문 낱말로 보던 Lv.4 범위 검증(`scope_fix`)은 이 경로에서 쓰지 않는다.
  결락 서술 검증(`concession_fix`)은 그대로 쓰되, 윗 단계에 못 미치는 까닭을 적은 문장을 가리는 판별을 수준에 맞췄다(`_S5_UPPER_BY_LEVEL`).
- **점수.** 하위역량 = 수준(1~5) + 표시 0.5. 영역 점수 = 하위역량 평균(`competency_final_score` — STAR 가점은 더하지 않고 `score_breakdown.star_depth_bonus` 에 값만 남긴다). 종합 = 영역 평균.
- **척도 표시.** `scores.coverage.scale = 5`, 영역마다 `score_breakdown.scale = 5`. 조회 때의 가점 재계산(`rescore_without_confidence`)은 이 표시가 있는 영역을 건너뛰고, 옛 리포트는 스위치와 무관하게 옛 식으로 계산한다.
- `FM_HALF_LEVEL` 과 함께 켜져 있으면 분석 쪽은 5점 척도를 따른다. 대화 쪽(`coach_v2`)·추천 교육·교육 집계는 `FM_SCALE5` 를 보지 않는다.

### 지시와 다르게 정한 것

1. **코칭·의사소통의 4.0** 은 옛 3.0 이 아니라 옛 3.5 문장('…팀의 방식으로 자리 잡음')이다. 옛 3.0(반복)은 새 3.0 에 들어가 4.0 에 둘 수 없다.
2. **이름표 표를 백엔드에 넣었다**(`LEVEL_LABELS_S5`). 이름표는 ② 단계지만, 넣지 않으면 5점 척도 리포트 자료에 'Lv.4 조직 확산'·Lv.5 이름표 없음이 붙는다. 화면·추천 교육 문구는 손대지 않았다. 영역 이름표의 반올림 규칙(round)은 그대로다.
3. **Lv.4 의 대상 낱말은 확인하지 않는다.** Lv.4 는 인용 원문 확인만 하고, 대상 낱말은 팀 밖 대상이 있는 곳(Lv.4+ 표시, Lv.5)에서만 본다. 우리말 발화는 '팀원들이' 같은 주어를 자주 빼서, 낱말이 없다는 이유로 Lv.4 를 내리면 틀리게 내린다.
4. **그 역량 안에서 최선의 4.5** 는 옛 문장을 유지했다(지시는 4.0·5.0 유지만 적었다 — 공통 4.5 의 '팀 밖'은 이 유형에 맞지 않는다).
5. **실행력의 Lv.4** 는 문장 그대로(장애를 치우고 목표 달성)이며 팀 정착을 요구하지 않는다고 규칙 12 에 적었다.
6. 정의서 서술을 옮길 때 끝의 마침표만 뺐다(다른 문장과 꼴을 맞춤).

### 공통 틀에 맞추기 어려웠던 곳 (뜻을 바꾸지 않고 그대로 둠)

- 옛 3.0(정의서 Lv.3) 문장 대부분에 '팀의 방식'이라는 말이 없다 — 글자로는 새 3.0 과 4.0 이 갈리지 않아 게이트 규칙 6 에 'Lv.4 문장은 그 행동이 팀의 방식으로 자리 잡았을 때의 모습'이라는 풀이를 붙였다.
- 팀원을 상대로 하는 역량(목표설정·권한위임·코칭·인재육성·갈등관리·팀워크·업무분장)은 '적용' 자체가 팀원 대상이라 3.0 의 '팀원에게 넓히려는 행동 없음'과 경계가 흐리다.
- 2.0 자체가 '적용·시범 적용'인 곳(혁신적 사고, 업무 개선 관리)은 3.5 의 행동 목록(시범 적용)과 겹친다.
- 실행력은 '기준 수립 → 팀 정착' 사다리와 맞지 않는다. 옛 2.5(목표를 그대로 달성하지 못함)는 자리가 없다.
- 그 역량 안에서 최선 셋은 3.5(팀의 것으로 만들려는 행동)와 4.0(본인의 방식이 주기·기록과 함께 실천)이 한 줄기가 아니다. 신뢰형성·공감의 옛 3.0 은 공통 3.0 보다 느슨해 '낮춤'이 아니라 높아졌다.
- 비전 4.5 의 두 조건은 팀 안의 행동이라 공통 4.5(팀 밖으로 나감)와 다르다(판정 17 대로 둠). 디지털 4.5 에는 팀 안 자동화가 들어 있다.
- 옛 2.5 의 절 가운데 기준 수립도 넓힘도 아닌 것은 자리가 없다(출처 문서의 '자리 없음' 여덟 줄).

### 확인

- 스위치를 끈 채 지시문·캐시 열쇠·점수·병합·조회 재계산·코치 수준 블록·추천 교육 79항목의 해시를 구현 전후로 떴다(`.fm_work/p26/off_snapshot.py`). 두 스위치 꺼짐 · `FM_HALF_LEVEL=1` 모두 78항목이 같고, 다른 1항목은 병합 모듈의 이름 목록(새 함수 `_scale5`)이다.
- 테스트 1255 / 0 / 0 (+2 skipped). 새 테스트 `tests/test_p26.py` 20개. 소스 글자를 찾던 테스트 두 곳(`test_level_rubric_prompt`·`test_p23b`)은 바뀐 변수 이름에 맞췄다.
- 12/9 실세션 재구성: `.fm_work/p24/build_session.py` 를 P24-3 이후 턴 구조(영역 정의 받는 턴 · '하나만 더' · 바꿔 쓴 여는 질문)에 맞췄다(LLM 0). 메시지 216 · 사례 31 · 여는 하위역량 26/26. 전문 머리말을 '실세션 2026-12-09 Lucas 5영역 (운영 d66cd33, 리포트 38)'로 고쳤다.

### ② 단계로 넘긴 것

- **추천 교육 트랙의 뜻이 한 단계씩 밀린다.** 팀 정착이 Lv.3 → Lv.4 가 되면서, 손대지 않은 추천 교육은 5점 척도 리포트에서 Lv.4(팀 정착) 칸을 강점(D 트랙) 후보로 보고, 성장 과제 문구의 'Lv.3 → Lv.4'가 가리키는 뜻도 달라진다. 4.5·5.0 은 Lv.4 로 센다(`level_from_score` 상한 4).
- 화면의 척도 안내(`coverage.half_level` 은 5점 척도에서 넣지 않는다), 산출 근거 표시(가점), 관리자 분포, 영역 이름표의 반올림 규칙, 요약·자기관리 서술의 '가장 높은 수준' 문구.

## §80. P26-2 — 5점 척도 기준 문장 s5-v2(판정 반영)와 high 재분석 1회 (2026-12-10, 분석 1회 $2.1872, push 없음)

[P26-1] 보고에 대한 판정을 반영했다(구현 96629ca·f37ef9b 인정, '지시와 다르게 정한 것' 여덟 가지 인정). 전부 `FM_SCALE5=1` 뒤이고 꺼진 경로는 그대로다(79항목 해시 대조 — 다른 1항목은 종전과 같은 병합 모듈 이름 목록).

### 고친 기준 문장 (39문장, `data/scale5.py` s5-v2 · 전후는 `docs/criteria_5scale_origin_2026-12.md`)

| 판정 | 대상 | 고친 내용 |
|---|---|---|
| 1 | 확산형·정의서 기준·코칭·의사소통·디지털의 3.5 | 뒤 문장을 "팀이 그 방식을 받아들여 쓰게 됐는지는 발화에 없음"으로. 4.0 은 팀이 그 방식을 받아들여 쓰게 된 것이 발화에 있으면 충분(팀이 그렇게 하기로 함, 회의·점검·업무가 그 방식으로 진행됨 가운데 하나) — 기간·'계속'의 증거는 요구하지 않는다 |
| 2 | 팀원을 상대로 하는 일곱(`TEAM_FACING_SUBS`) | 3.0 = 직접 만든 기준·방식을 한 사람 또는 한 건에 적용('팀원에게 넓히려는 행동은 발화에 없음'을 뺌) · 3.5 = 두 사람 이상 또는 두 번 이상 적용했거나 팀에 기준으로 알림 |
| 3 | 혁신적 사고·업무 개선 관리 3.5 | 행동 목록에서 '시범 적용'을 뺌 |
| 4 | 실행력 2.5·3.0·3.5 | 한 줄기 — 되풀이 추진·장애 대응 사례 없음 / 장애에 직접 대응했으나 목표를 그대로 달성하지는 못함 / 장애를 치웠고 일정이나 범위를 조정해 목표 달성 |
| 5 | 신뢰형성·동기부여·공감 | 신뢰형성·공감 3.0 = 종전 3.0 문장 · 동기부여 3.0 유지 · 세 역량 3.5 = 그 행동을 되풀이해 실천하고 있으나 주기·기록은 드러나지 않음 · 동기부여 종전 3.5(팀의 방식)는 버림 |
| 6 | KPI·문제해결·권한위임·공감·인재육성 3.0 | 자리를 잃었던 옛 문장을 '또는' 조건으로 |
| 7 | 신뢰형성 5.0 · 자기인식 3.5·4.0 · 전략적 사고 | '팀 안팎 여러 사람' → '여러 사람' · '둘 다'로 읽히지 않게 정리 · 정의서 기준으로 확정(`PROVISIONAL_SUBS` 빔) · 낱말 풀이(일부 부서·여러 부서·한두 사람·여러 사람)를 문서와 규칙 9 에 |

판정 1 을 따르며 스스로 정한 것: 디지털 3.5 의 '(도구를 도입해 팀이 쓰기 시작한 것 포함)'을 뺐다 — 새 4.0(팀이 받아들여 쓰게 됨)과 겹친다. 실행력 3.0 은 지시문 문장을 썼고 옛 2.5 의 괄호 '(범위나 일정을 줄임)'은 새 3.5 와 겹쳐 싣지 않았다.
손대지 않고 남긴 어긋남: 신뢰형성·공감 2.5 의 뒤 절('본인의 기준·방식은 발화에 없음')이 되돌린 3.0 과 짝이 맞지 않는다 · 코칭 3.0 의 '반복(여러 번 또는 여러 사람에게)'과 3.5 의 '두 사람 이상 또는 두 번 이상 적용'이 가깝다.

### 게이트 규칙 (s5-gate-v2) · 판정기 규칙 (s5-deep-v2)

- 규칙 6: Lv.4 = 팀이 그 방식을 받아들여 쓰게 됐다는 내용이 있으면 충분, 기간·지금도 계속하는지의 증거는 요구하지 않음(종전: '팀원들이 계속 그렇게 하고 있다는 내용이 있어야 한다').
- 규칙 9(판정 8): "팀 안은 Lv.4 가 상한"은 Lv.5 를 두고 하는 말임을 적고, Lv.4 + 표시는 규칙 10·12 를, 자기 범위 안·그 역량 안에서 최선·정의서 기준의 Lv.4 + 표시와 Lv.5 는 규칙 12 와 그 항목 문장을 따른다고 적었다. 코드는 처음부터 막지 않았다 — 표시의 팀 밖 대상 확인은 확산형·코칭·의사소통·실행력에서만, Lv.5 의 팀 밖 대상 확인은 확산형·코칭·의사소통·실행력·디지털에서만 한다(테스트로 고정).
- 규칙 10: Lv.3 + 표시의 뒤 문장, 팀원을 상대로 하는 하위역량의 Lv.3+ 풀이. 규칙 12: 최선형(Lv.3 부터 그 항목 문장)·정의서 기준(팀 안 행동 인정)·실행력(Lv.2 + ~ Lv.4 + 를 그 항목 문장으로)·디지털. 규칙 13: Lv.4 인용의 뜻.
- 결락 서술 판별: 윗 단계 낱말에 '받아들·쓰게 됐·정해진 방식·하기로·두 사람·두 번·여러 번·되풀이·기준으로 알'을 더하고, 실행력 Lv.3 의 '달성' 이야기는 준 수준의 결락으로 보지 않는다.
- 테스트 1259 passed / 0 failed / 0 error (+2 skipped). 커밋 53b9f6d.

### high 재분석 1회 (p21h_2 × Jessica, `FM_SCALE5=1` 만 켬 — `FM_HALF_LEVEL` 은 끔)

호출 38, 캐시 토큰을 넣은 비용 $2.1872(예상 2.1). 측정 26/26, 검증 미완료 0, 코드 확인으로 내린 수준 0, 버린 표시 1(갈등관리 — 다른 사례의 발화), 3회째가 돈 칸 1(변화관리).
견준 이전 값은 P23-2 재분석(2026-12-03, `FM_HALF_LEVEL=1`, 4점 척도)이다 — 이 벌을 스위치를 모두 끈 운영 조건으로 분석한 결과는 없다.

| | 2.0 | 2.5 | 3.0 | 3.5 | 4.0 | 4.5 | 5.0 |
|---|---|---|---|---|---|---|---|
| 이전(4점 척도) | 1 | 2 | 14 | 6 | 3 | – | – |
| 5점 척도 | 1 | 0 | 3 | 2 | 5 | 12 | 3 |

영역(하위역량 평균, 가점 0.4 는 더하지 않고 값만 남김): 조직 4.2 · 성과 4.3 · 사람 3.8 · 일 4.3 · 자기 4.3, 종합 4.2(이전 3.8·3.3·3.3·3.7·4.1, 종합 3.6 — 가점 포함).
이전 3.0 이던 14칸은 4.0 다섯·4.5 일곱·3.5 하나(업무분장)·3.0 하나(공감)가 됐다. 칸별 주장·사유·인용은 `.fm_work/sim/p262_p21h_report.md`.

읽으며 본 것(고치지 않음 — 판정 대기):
- 4.5 가 12칸으로 가장 많다. 이 프로필은 다섯 영역 모두에 팀 밖 재료가 있다.
- Lv.4 의 인용이 '팀이 받아들여 쓰게 됨'이 아닌 칸: 전략적 사고(계획과 지표를 세움)·인재육성(틀을 초안으로 써 감)·문제해결과 팀워크(표시 인용과 같은 팀 밖 문장). 4.0 문장에 팀 정착 낱말이 없는 하위역량이다.
- 비전 4.5 는 4.0 과 같은 행동(팀원과 방향 문장을 쓰고 과제를 고름)이 '팀의 목표를 그 방향에 맞춰 고친 행동'으로도 읽혀 붙었다. 실행력 4.5 의 팀 밖 이해관계자는 외부 업체(연수 시설)다. 회복탄력성 4.5 의 변화는 사람이 아니라 수료율 수치다.
- 변화관리는 3.5 → 3.0: 팀 밖(지점 담당자)을 먼저 만난 사례지만 '팀이 그 방식을 받아들여 쓰게 됐다는 내용이 없다'로 Lv.3, 표시는 세 회차 가운데 한 번만 붙었다.
- 영역 이름표는 다섯 영역 모두 Lv.4(반올림 규칙은 ② 단계).

## §81. P26-3 — 5점 척도 기준 문장 s5-v3(세 곳 + 규칙 둘)와 12/9 실세션 재분석 1회 (2026-12-10, 분석 1회 $2.5742, 누적 $4.7614 / 10, push 없음)

[P26-2] 보고에 대한 판정을 반영했다(high 결과 — 종합 4.2, 4.5 가 12칸 — 인정, 스스로 정한 세 가지 인정, 회복탄력성 4.5 의 '업무 결과의 변화'도 주변의 긍정적 변화로 봄). 전부 `FM_SCALE5=1` 뒤이고 꺼진 경로는 그대로다(79항목 해시 대조 — 다른 1항목은 종전과 같은 병합 모듈 이름 목록). high 는 다시 돌리지 않았다.

### 고친 기준 문장 (5문장, `data/scale5.py` s5-v3 · 전후는 `.fm_work/p26/scale5_v2_to_v3.txt`)

| 판정 | 대상 | 전 | 후 |
|---|---|---|---|
| 1 | 비전 4.5 | 다시 정했거나 고친 행동(둘 가운데 하나면 됨). 조직 차원의 정렬이 일부 확인된 것도 포함 | 바뀐 환경을 근거로 이미 정한 팀의 방향을 다시 정했고, 팀의 목표·일하는 기준·평가 가운데 하나 이상을 그 방향에 맞춰 고침. 또는 조직 차원(상위 조직·여러 부서)의 정렬이 일부 확인됨. 처음 방향을 정하며 과제를 고른 것은 4.0의 행동이며 4.5의 근거가 아님 |
| 2 | 실행력 4.5 | (종전 문장) | 종전 문장 뒤에: 팀 밖 이해관계자는 사내 다른 부서·상위 조직, 또는 이해가 엇갈리는 외부 상대를 말함 — 대체 장소·물품·강사 등을 구하려는 구매·섭외·계약은 포함하지 않음(4.0의 장애 제거에 속함) |
| 3 | 변화관리 3.5 | 그 기준·방식을 팀의 것으로 만들려는 행동이 발화에 있음. 팀이 받아들여 쓰게 됐는지는 발화에 없음 | 계획과 저항 대응을 직접 했고 변화를 적용함. 대상자들이 바뀐 방식을 쓰게 됐는지는 발화에 없음 |
| 3 | 변화관리 4.0 | 변화 과정을 계획하고 조직 내 저항을 관리함 | 변화 과정을 계획하고 저항을 관리했고, 대상자들(팀)이 바뀐 방식을 쓰게 된 것이 발화에 있음 |
| 3 | 변화관리 4.5 | 그 변화 추진 방식이 팀 밖으로 나감 — … 결과를 알리거나 자료를 전달한 데서 그치면 4.0 | 변화의 대상이 팀 밖(다른 부서·지점 등)이고, 본인이 그 사람들을 직접 만나 걱정을 듣거나 설득해 그들이 바뀐 방식을 실제로 씀(넓힌 뒤의 점검·보완을 본인이 맡았는지는 무관), 또는 한두 부서의 공식 제도·기준으로 정해짐 |

### 규칙 (s5-gate-v3 · s5-deep-v3)

- 규칙 10: Lv.4 + 표시의 근거는 Lv.4 의 근거와 다른 행동이어야 한다 — 한 행동을 두 번 세지 않는다. 예외: 그 한 행동이 처음부터 팀 밖을 포함한 것(부서 간 절차를 만들어 다른 부서가 실제로 씀)이면 Lv.4 는 충족된 것으로 보고 같은 문장을 두 인용에 써도 된다.
- 규칙 12·13: 정의서 기준(비전·전략)의 Lv.4 는 그 문장의 행동이 팀의 계획·과제에 반영된 것이 발화에 있으면 충분하다.
- 규칙 6: 변화관리는 받아들여져야 하는 것이 '변화 추진 방식'이 아니라 '변화 자체'라는 풀이 한 문장.
- 스스로 정한 것·남긴 것: 비전 4.5 문장 끝에 판정 풀이('처음 방향을 정하며 …')를 넣었다 · 실행력 4.5 는 종전 문장 뒤에 뜻을 덧붙였다 · 규칙 10 에 '그 항목의 Lv.4+ 문장이 이와 다르면 그 문장을 따른다'를 넣었다 · '한 행동을 두 번 세지 않음'은 규칙 문장으로만 넣고 코드 확인은 두지 않았다 · 결락 판별 낱말에 '바뀐 방식'을 더했다 · 변화관리 4.5 는 지시문 글자대로라 '결과 전달에 그치면 4.0' 절이 빠졌다 · 변화관리 3.0 의 뒤 절('팀원에게 넓히려는 행동은 발화에 없음')과 2.5·5.0 의 '변화 추진' 표현은 지시에 없어 그대로 두었다.
- 테스트 1260 passed / 0 failed / 0 error (+2 skipped). 커밋 3366187.

### 12/9 실세션 재분석 1회 (real1209_6 — 전문에서 재구성한 로컬 세션, `FM_SCALE5=1` 만 켬)

호출 44, 캐시 토큰을 넣은 비용 $2.5742(예상 2.2). 측정 26/26, 검증 미완료 0, 3회째가 돈 칸 4(실행력·신뢰형성·업무계획·업무분장). 견준 값은 운영 리포트 38(4점 척도·가점 포함, 사용자 제공).

| | 2.0 | 2.5 | 3.0 | 3.5 | 4.0 | 4.5 |
|---|---|---|---|---|---|---|
| 운영(4점 척도) | 7 | 0 | 19 | 0 | 0 | 0 |
| 5점 척도 | 0 | 1 | 11 | 3 | 8 | 3 |

| 영역 | 하위역량(운영 → 새 값) |
|---|---|
| 조직관리 3.1 → 3.9 | 비전 2.0→4.5 · 전략 3.0→4.0 · 변화관리 3.0→4.0 · 혁신 3.0→3.0 |
| 성과관리 3.4 → 3.2 | 목표설정 3.0→4.0 · KPI 3.0→3.0 · 성과평가 3.0→3.0 · 문제해결 3.0→3.0 · 실행력 3.0→3.0 |
| 사람관리 3.1 → 3.3 | 갈등 3.0→4.0 · 신뢰 3.0→3.5 · 팀워크 3.0→4.0 · 코칭 3.0→2.5 · 권한위임 2.0→3.0 · 동기부여 2.0→3.0 · 공감 3.0→3.5 · 의사소통 3.0→3.0 · 인재육성 2.0→3.0 |
| 일관리 3.1 → 3.7 | 업무계획 3.0→3.5 · 자원 2.0→4.0 · 업무분장 3.0→3.0 · 표준화 3.0→4.0 · 디지털 3.0→4.0 |
| 자기관리 2.7 → 4.0 | 자기인식 3.0→4.5 · 회복탄력성 2.0→4.5 · 중심성 2.0→3.0 |

종합 3.1 → 3.6(영역 평균 3.62). 새 값은 가점 없이(가점 값 0.4 는 값만 남김), 운영 값은 가점 포함이다. 칸별 주장·사유·인용은 `.fm_work/sim/p263_real1209_dump.txt`·`p263_real1209_report.md`, 리더 답은 `p263_real1209_answers.md`.

코드 확인이 바꾼 것 10건 — 모두 '인용이 그 하위역량의 근거 사례 밖'(case) 또는 그에 딸린 것:
- 수준 내림 5건: KPI 2회(판정기 Lv.4 → 3 — 인용이 목표설정으로 연 사례의 문장) · 성과평가 2회(Lv.4 → 3 — 인용이 KPI 로 연 사례의 '계속 활용했습니다') · 업무계획 3회째(Lv.4 → 3 — 인용이 자원 및 시간관리로 연 사례의 문장).
- 표시 버림 5건: 권한위임 2회(안내문 공유·활용 — 신뢰형성으로 연 사례) · 업무분장 2·3회째(업무계획으로 연 사례의 역할 배분 문장) · 업무계획 3회째(수준이 내려가며 Lv.4 + 표시도 버림).

'다른 부서에 공유·전달했다'는 답(비전·목표설정·갈등관리 사례의 마지막 답): 목표설정 4.0·갈등관리 4.0 에 머물렀고 사유에 '공유·설명에 그쳐 Lv.4 + 아님'이 적혔다. KPI 사유에도 같은 말이 있다. 이 답으로 4.5 가 된 칸은 없다. 비전 4.5 의 표시는 '목표를 다시 설정'(+ 사유의 이수율 70% 점검 기준 제안)에서 나왔다.

읽으며 본 것(고치지 않음 — 판정 대기):
- 비전 4.5: Lv.4 인용(팀이 개선에 집중하기로 의견을 모음)과 표시 인용(목표를 다시 설정)이 한 일의 앞뒤다. '고침'의 근거(이수율 70% 점검 기준 제안)는 사유에만 있고 표시 인용에는 없다.
- 갈등관리 4.0: Lv.4 인용이 '이후 팀원도 그 일정에 맞춰 개선 작업을 진행하기로 했습니다' — 한 팀원과의 한 건이다(팀원을 상대로 하는 일곱의 3.0 문장 '한 사람 또는 한 건에 적용'과 견줄 곳).
- 코칭 3.0 → 2.5: 질문으로 방향을 찾게 한 코칭이 한 번뿐이고 본인이 만든 코칭 기준·방식이 없다는 사유. 운영보다 내려간 유일한 칸이다.
- 판정이 회차마다 갈린 칸: 업무계획(4.5 · 3.5 · 3), 신뢰형성(3.5 · 3 · 3.5), 실행력(3 · 2 · 3), 업무분장(3.5 · 3 · 3).
- 한 사례의 문장을 다른 하위역량의 판정기가 근거로 끌어다 쓰는 일이 잦다(위 10건). 성과관리의 KPI·성과평가는 서로 상대가 연 사례의 문장을 인용했다.
- 재구성의 영향: 재구성 세션에는 '앞에서 말한 일을 다시 꺼냄' 기록(`repeat_of`)이 없어 근거 사례가 '그 하위역량으로 연 사례'뿐이다. 운영 원장에 그 기록이 있었다면 성과평가·업무계획·업무분장의 인용은 근거 사례 안이었을 수 있다(같은 일을 이어 말한 사례들). 여는 하위역량을 겹침 0.5 미만으로 정한 일곱(변화관리·혁신·실행력·신뢰형성·동기부여·업무분장·회복탄력성)은 사례 구분 자체가 운영과 다를 수 있다. 가점 값 0.4 는 재구성 슬롯에서 나온 값이다(점수에는 더하지 않는다).

## §82. P26-4 — 5점 척도 수정 다섯 가지(s5-v4)와 12/9 실세션 재분석 1회 (2026-12-10, 분석 1회 $2.5027, 누적 $7.2641 / 10, push 없음)

[P26-3] 보고에 대한 판정을 반영했다(P26-3 결과와 스스로 정한 여덟 줄 인정. 회차마다 갈린 네 칸과, 근거가 앞 영역에서 뒤 영역으로만 넘어가는 것 — 실행력의 목표 달성 발화 — 은 이번에 손대지 않음). 전부 `FM_SCALE5=1` 뒤이고 꺼진 경로는 P26-3 때와 같다(79항목 해시 대조, 다른 항목 0). 이후 계획: 사용자 확인 뒤 low 1회, 중간 프로필은 돌리지 않는다(12/9 실세션이 그 자리).

### 수정 (s5-v4 · s5-gate-v4 · s5-deep-v4, 기준 18문장 — 전후는 `.fm_work/p26/scale5_v3_to_v4.txt`)

| 수정 | 대상 | 고친 내용 |
|---|---|---|
| 1 | 비전 4.5 · 규칙 10·12 | 문장 끝에 "'바뀐 환경'은 팀 밖의 변화(사업·조직·제도·고객·기술 등)를 말함 — 팀의 실적·지표가 부진해 목표를 바꾼 것은 4.0의 범위". 규칙 10 의 '다른 행동'을 정의서 기준(비전·전략)에도 적용 — 표시 인용이 Lv.4 인용과 같은 일의 앞뒤이면 표시하지 않는다. 규칙 10 의 '그 항목의 Lv.4+ 문장이 이와 다르면 그 문장을 따른다'는 디지털(팀 안 자동화)에만 둔다 |
| 2 | 코칭·의사소통 2.5·3.0·3.5 | 2.5 = 기본 행동을 되풀이하나 그 행동(질문으로 스스로 방향을 찾게 한 코칭 / 상대에 따라 전달 방식을 바꾼 행동)은 발화에 없음 · 3.0 = 그 행동이 한 번(한 사람·한 건) 확인됨, 또는 기준·방식을 직접 만들어 한 건에 적용 · 3.5 = 그 행동을 반복(여러 번 또는 여러 상대)했거나 팀에 기준으로 알림. 유형 이름을 '행동 확인 또는 기준 수립'으로 |
| 3 | 팀원을 상대로 하는 일곱의 Lv.4 | 규칙 6·13 풀이에: Lv.4 인용이 팀의 정해진 방식(규칙·순서·틀·정기 회의, 또는 팀원 여럿이 그 방식으로 일함)을 보여야 한다. 한 팀원이 한 건에서 동의하거나 따른 것은 Lv.3, 두 사람 이상·두 번 이상이면 Lv.3 + 표시. 코드 확인은 두지 않음 |
| 4 | 코드 확인의 범위 | 수준 인용(Lv.4·5)은 그 배치에 보여 준 같은 영역 사례의 리더 발화 원문에 글자 그대로 있으면 인정(그 하위역량으로 연 사례 밖이어도 됨). 표시 인용과 팀 밖 대상 낱말 확인은 그대로(근거 사례). 다른 영역 사례의 발화는 인정하지 않음(까닭 case) |
| 5 | 자기관리 셋 3.5~5.0 | 3.5 = 자기만의 방식·습관을 지금도 하고 있으나 정해진 주기나 기록·기간이 발화에 없음('가능한 한', '요즘도', '꾸준히'는 주기가 아님) · 4.0 = 무엇을 언제 하는지가 정해져 있고 (가) 정해진 주기 (나) 기록 또는 이어 온 기간, 둘 다(중심성 4.0 은 그대로) · 4.5·5.0 = 4.0 을 채운 것이 전제, 변화는 그 자기관리 실천에서 비롯된 것. 코드 확인: 자기인식·회복탄력성의 Lv.4·5 는 수준 인용에 주기 낱말과 (기록 또는 기간) 낱말이 둘 다 있어야 하며, 없으면 Lv.3 + 표시(까닭 cycle). 신뢰형성·동기부여·공감의 4.0 은 바꾸지 않음 |

스스로 정한 것·남긴 것:
- 수정 5 의 지시문 문장 앞에 그 역량의 행동을 붙였다(자기인식 '자기 행동의 영향을 돌아보고 조정하는', 회복탄력성 '실패·압박 뒤에 돌아보고 회복하는', 중심성 '압박 속에서 기준을 지키는').
- 중심성 3.5 도 지시문 문장으로 바꿨다 — 옛 3.5('지킬 기준을 미리 정해 두거나 적어 둔 것이 일부 확인됨')는 자리를 잃었다.
- 주기·기록·기간 낱말 판별식은 새로 썼다(`_S5_CYCLE_RE`·`_S5_RECORD_RE`·`_S5_PERIOD_RE`). 주기 = …마다(사람·팀·부서 뒤의 '마다'는 제외)·매주·매달·격주·정기적·주기적·분기에 한 번 등, 기록 = 기록·적어 둠·메모·일지·노트·점검표·체크리스트·문서·양식·○○표, 기간 = 몇 달·몇 년·N달째·N년 동안·작년부터 등. '지금도'·'지금까지'·'절차'·'규칙'은 넣지 않았다. '○○할 때'('마다' 없음)는 주기로 세지 않는다.
- 수준 인용의 범위는 '그 배치에 보여 준 같은 영역 사례'다 — 3회째 표는 갈린 칸만 다시 보여 주므로 그 배치의 사례만 본다. 사례 원장이 없는 옛 세션은 종전 그대로다.
- 판정기 규칙(`S5_LEVEL_RULE`)에도 수정 2·3·5 의 뜻을 한 문장씩 넣었다.
- 테스트 1264 passed / 0 failed / 0 error (+2 skipped). 커밋 686a47d.

### 12/9 실세션 재분석 1회 (real1209_6, 분석 전 DB 로 되돌려 같은 조건에서)

호출 41, 캐시 토큰을 넣은 비용 $2.5027(예상 2.6). 측정 26/26, 검증 미완료 0, 코드 확인으로 내린 수준 0, 버린 표시 1(업무분장 2회째 — 업무계획으로 연 사례의 문장), 3회째가 돈 칸 3(목표설정·실행력·업무분장).

| | 2.5 | 3.0 | 3.5 | 4.0 | 4.5 |
|---|---|---|---|---|---|
| P26-3 | 1 | 11 | 3 | 8 | 3 |
| 이번 | 0 | 10 | 4 | 11 | 1 |

영역(운영 가점 포함 → P26-3 → 이번, 가점 없이): 조직 3.1 → 3.9 → 3.8 · 성과 3.4 → 3.2 → 3.6 · 사람 3.1 → 3.3 → 3.3 · 일 3.1 → 3.7 → 4.0 · 자기 2.7 → 4.0 → 3.3, 종합 3.1 → 3.6 → 3.6.

달라진 11칸과 까닭:

| 칸 | P26-3 → 이번 | 까닭 |
|---|---|---|
| 비전 | 4.5 → 4.0 | 수정 1 — 이수율 부진은 팀 내 지표 변화라 4.0 범위 |
| KPI | 3.0 → 4.0 | 수정 4 — 목표설정으로 연 사례의 문장이 수준 인용으로 인정됨 |
| 성과평가 | 3.0 → 4.0 | 수정 4 — KPI 로 연 사례의 '계속 활용했습니다' |
| 갈등관리 | 4.0 → 3.0 | 수정 3 — 한 팀원 한 건 |
| 신뢰형성 | 3.5 → 3.0 | 회차 흔들림 — 두 회차 모두 '대상이 한 사람'으로 읽어 표시가 붙지 않음 |
| 코칭 | 2.5 → 3.0 | 수정 2 — 스스로 방향을 찾게 한 코칭 한 건 |
| 권한위임 | 3.0 → 4.0 | 수정 4(+3) — 신뢰형성으로 연 사례의 안내문 문장(팀원들이 그 기준대로 일함) |
| 업무계획 | 3.5 → 4.5 | 수정 4 + 회차 흔들림 — 1회째 수준 인용(자원으로 연 사례)이 인정됐고, 2회째가 3+ 에서 4+ 로 |
| 업무분장 | 3.0 → 3.5 | 수정 4 + 회차 흔들림 — 3.5 · 3 · 4(3회째 수준 인용은 업무계획으로 연 사례) |
| 자기인식 | 4.5 → 3.5 | 수정 5 — 판정기가 Lv.3 으로 냄(주기는 있으나 기록·기간 없음) |
| 회복탄력성 | 4.5 → 3.5 | 수정 5 — 판정기가 Lv.3 으로 냄(습관은 지금도 하나 기록·기간 없음) |

의사소통은 3.0 그대로지만 읽은 방식이 바뀌었다(P26-3: 여러 상대에게 반복 = 옛 3.0 / 이번: 한 건에서 상대별로 달리 전달 = 새 3.0). 칸별 주장·사유·인용은 `.fm_work/sim/p264_real1209_dump.txt`·`p264_real1209_report.md`.

high 프로필 자기관리 셋(분석 없이 P26-2 의 인용에 새 코드 확인만, `.fm_work/sim/p264_high_self_check.txt`): 자기인식 5.0 과 회복탄력성 4.5 의 수준 인용은 둘 다 새 확인을 통과하지 못한다(Lv.3 + 표시 = 3.5). 자기인식의 인용은 변화가 드러난 문장('반년 뒤 … 줄었습니다')이라 주기 낱말이 없고, 회복탄력성의 인용('수료율이 60%에 못 미친 과정은 … 한 장으로 정리하는 것이 팀의 순서')에는 주기·기록·기간 낱말이 없다. 리더 발화에는 자기인식 쪽에 조건을 채우는 문장이 있다('달마다 마지막 금요일에 제 행동을 돌아보는 기록을 쓰고 있습니다') — 다시 분석하면 게이트가 그 문장을 인용할 수 있다. 회복탄력성 쪽에는 그런 문장이 없다. 중심성 3.5 는 Lv.3 이라 코드 확인 대상이 아니다.

읽으며 본 것(고치지 않음 — 판정 대기):
- 자기관리 셋의 새 코드 확인은 이번 분석에서 한 번도 걸리지 않았다(판정기가 먼저 Lv.3 으로 냈다). 자기인식 사유는 '교육과정이 끝날 때마다'라고 적었지만 리더 발화는 '끝날 때'다 — 판정기가 Lv.4 를 냈더라도 판별식은 주기로 세지 않는다.
- 수정 4 뒤 한 문장이 두 칸의 Lv.4 근거가 됐다: '과정별 이수율을 공통 진행표에 기록하고 … 팀원들과 함께 확인했습니다'(목표설정·KPI), '이후에도 교육일이 확정된 업무는 … 운영했습니다'(자원·업무계획 1회째).
- 업무분장 3회째: '팀원 여럿이 그 방식으로 일함'을 '리더가 여러 팀원에게 역할을 나눔'으로 읽어 Lv.4 를 냈다.
- 운영부서와 역할을 나눠 진행했다는 한 문장을 업무계획은 '팀 밖 부서가 실제로 씀'(4.5 표시)으로, 업무분장 3회째는 '기능별 역할 구분'(표시 아님)으로 읽었다.
- 판별식 결함 1건(분석 중에 high 확인에서 발견, 고치지 않음): '반년마다'의 '반년'이 주기('마다')와 기간('반년')에 두 번 세어진다. '반년'은 '반년째·반년 동안'처럼 뒤에 기간 꼴이 올 때만 기간으로 세야 한다. 이번 12/9 결과에는 영향이 없다(코드 확인이 걸린 칸 0).

### ③ 대화 단계에 적어 둘 것 (지금 구현하지 않음)

- 답을 깔고 묻는 꼬리 질문: 코치가 "그 방식이 팀 안에서 하나의 운영 방식으로 자리 잡은 일이 있었습니까?", "함께 돌아보는 자리는 따로 있습니까?"처럼 물으면 리더의 "네"가 새 척도에서 Lv.4·Lv.4 + 의 근거가 된다(12/9 실세션의 회복탄력성·자기인식·자원 사례). 열린 꼴("그 뒤 팀에서는 어떻게 하고 있습니까?")로 바꿀 대상이다. ③ 대화 단계에서 다룬다.

## §83. P26-5 — 5점 척도 작은 수정 넷(s5-v5)과 low 프로필 재분석 1회 (2026-12-10, 분석 1회 $1.5875, 누적 $8.8516 / 10, push 없음)

[P26-4] 보고에 대한 판정을 반영했다(12/9 종합 3.6 과 스스로 정한 것 모두 인정 — 중심성 3.5 문장·판별식·수준 인용 범위·유형 이름 포함. '반년' 결함은 먼저 고친 뒤 low 를 돌림). 전부 `FM_SCALE5=1` 뒤이고 꺼진 경로는 P26-4 때와 같다(79항목 해시 대조, 다른 항목 0). 이것이 ① 채점 단계의 마지막 분석이다 — 12/9 와 high 는 다시 돌리지 않았다.

### 수정 (s5-v5 · s5-gate-v5, 기준 문장 26×9 는 s5-v4 와 같음 — 버전은 캐시 열쇠를 가르려고 올림. 판정기 규칙 s5-deep-v4 는 그대로)

| # | 무엇 | 전 | 후 |
|---|---|---|---|
| 1 | 주기·기간 판별(`level_gate.s5_cycle_parts`) | 주기·기간 판별식을 따로 걸어 '반년마다'가 주기('마다')와 기간('반년')에 모두 세어짐 | 주기로 센 낱말(어절)에 걸친 기간 낱말은 세지 않는다 — '반년마다'는 주기 하나 |
| 2 | 자기인식·회복탄력성의 Lv.4·5 수준 인용(규칙 13·출력 칸 `level_quote2`·`s5_level_check`) | 수준 인용 한 칸에 주기와 기록(또는 기간)이 모두 드러나게 옮김 | 주기가 드러난 문장과 기록(또는 기간)이 드러난 문장을 인용(두 문장까지, 서로 떨어져 있어도 됨 — 한 문장에 다 있으면 그 문장만). 코드 확인은 두 인용을 합쳐서 본다. 변화가 드러난 문장은 표시 인용 쪽 |
| 3 | 확산형 4.5 의 '다른 부서가 실제로 씀'(규칙 10·공통 틀 문장) | 다른 부서가 실제로 쓰거나 한두 부서의 공식 제도. 결과 전달에 그치면 표시하지 않음 | + 그 부서가 그 방식을 자기 업무나 이후의 공동 업무에 계속 쓰게 된 것을 말함. 공동 과업 한 건에서 일정을 공유하거나 역할을 나눠 진행한 것은 협업이며 4.0 의 범위 |
| 4 | 규칙 6 의 팀원 상대 일곱 풀이 | (없음) | '팀원 여럿이 그 방식으로 일함'은 팀원들이 그 방식을 따라 일하는 것을 말하며, 리더가 여러 팀원에게 일을 나눠 준 것만으로는 해당하지 않는다 |

스스로 정한 것: ① 둘째 인용은 새 출력 칸 `level_quote2` 로 받는다(스위치가 켜진 경로의 출력 틀·스키마에만 있다). 둘째 문장이 원문에 없거나 같은 영역 사례 밖이면 그 문장만 버리고 남은 인용으로 확인한다. ② Lv.5 에는 표시가 없으므로, 변화가 드러난 문장은 `upper_quote` 칸에 적게 하고 근거 사례 원문에 있을 때 인용으로만 남긴다(점수와 무관, 버린 표시로 세지 않는다). ③ '두 번 세지 않음'은 어절 단위다 — 주기로 센 어절에 걸친 기간 낱말만 뺀다. ④ '공통 틀 문장'은 `data/scale5.py` 머리말과 기준 문서의 공통 틀 표 4.5 줄에 넣었고, 하위역량별 4.5 문장은 고치지 않았다. ⑤ 판정기(심층 분석) 규칙에는 3·4 를 넣지 않았다(판정기는 정수 수준만 내고, 게이트가 내린다). ⑥ 규칙 10 의 새 문구는 지시문의 말을 그대로 썼다 — 12/9 실세션 발화와 낱말이 겹친다(low 프로필 발화와는 겹치지 않음을 확인).

테스트 3개 추가(전체 1267 passed / 0 failed / 0 error, +2 skipped). 문서 = 코드.

### low 프로필 재분석 1회 (p21l_3 × Olivia, `FM_SCALE5=1` 만 켬. 이전 = P21 분석, 4점 척도 + 중간 점수)

호출 38, $1.5875. 근거로 측정 23/26(사례 미확인 3 — 성과지표 관리·권한위임·인재육성, 1.0 으로 계산. P21 과 같음), 검증 미완료 0, 코드 확인으로 내린 수준 0, 버린 표시 0, 3회째가 돈 칸 3(업무분장·디지털·회복탄력성).

| 값 | 1.0 | 1.5 | 2.0 | 2.5 | 3.5 | 4.0 |
|---|---|---|---|---|---|---|
| P21 | 11 | 5 | 9 | 1 | 0 | 0 |
| 이번 | 11 | 3 | 8 | 2 | 1 | 1 |

영역(가점 없이, P21 행동 평균 → 이번): 조직 1.5 → 1.5 · 성과 1.4 → 1.5 · 사람 1.4 → 1.4 · 일 1.8 → 2.5 · 자기 1.5 → 1.7, 26칸 평균 1.50 → 1.69(종합 표시 1.7 — P21 의 종합 1.7 은 가점이 든 값).

올라간 6칸(내려간 칸 0, 같은 칸 20):

| 칸 | P21 → 이번 | 까닭 |
|---|---|---|
| 디지털 활용 능력 | 2.0 → 4.0 | 공유 문서에 일정표·회의록 칸을 직접 만들어 팀원들이 같이 보고 고치게 함. 옛 척도에서는 Lv.2(공동 작업·문서화·공유), 새 척도에서는 '직접 정한 도구를 팀이 함께 씀' = 4.0. 회차 3+ / 4 / 4 |
| 업무 개선 관리(표준화) | 2.5 → 3.5 | 같은 공유 문서 이야기(디지털로 연 사례가 표준화 근거로 매핑 — P21 때도 같았음. 프로필 의도는 사례 없음 1.0). '직접 고쳐 만든 절차를 적용' = 3.0, '팀원에게 주소를 보내 쓰게 함' = 3.5 |
| 실행력 | 2.0 → 2.5 | 2.5 의 뜻이 바뀜(옛: Lv.3 행동의 일부 / 새: Lv.2 행동을 되풀이). 달마다 확인하며 여덟 과정을 연 것을 되풀이로 읽음 |
| 업무계획 및 조직력 | 2.0 → 2.5 | 같은 까닭 — 여섯 과정에 같은 일정 계획을 적용한 것을 되풀이로 읽음 |
| 팀워크 촉진(협업) | 1.5 → 2.0 | 기준 문장은 같음. 판정기 주장이 1 → 2 로 바뀌고 게이트가 '공동업무 참여'를 Lv.2 로 읽음(프로필 의도 2.0) |
| 회복탄력성 | 1.5 → 2.0 | 회차 1+ / 2 / 2 — 등산 한 번을 '써 본 행동 하나'(1.5)로 읽느냐 '조절하고 복귀'(2.0)로 읽느냐가 갈림 |

읽으며 본 것(고치지 않음): ① 낮은 프로필에서 3.0 이상이 두 칸(디지털 4.0·표준화 3.5) — 둘 다 공유 문서 한 이야기에서 나왔다(coverage 의 `episode_lift` 에도 '일관리 보완' 한 사례가 두 칸으로 기록됨). ② 한 건 안에서 여러 과정에 같은 일을 한 것이 2.5 의 '스스로 되풀이'로 읽힌다. ③ 수정 1~4 가 실제로 걸린 칸은 없다(low 에는 자기관리 Lv.4·4.5 표시·팀원 상대 Lv.4 가 없음) — 수정 2 는 테스트로만 확인했다. ④ high 발화 '지금도 반년마다 … 다음 반년에 배울 것 …'은 수정 1 뒤에도 통과한다(따로 있는 '반년'이 기간으로 세어짐). ⑤ 칸별 주장·사유·인용은 `.fm_work/sim/p265_p21l_dump.txt`·`p265_p21l_report.md`.

### 설계 문서에만 적는 것 (구현하지 않음 — ③ 대화 단계 후보)

- 한 이야기가 여러 칸의 Lv.4 근거가 되는 구조. 12/9 실세션에서는 이수율 70% 이야기가 비전·전략·목표설정·KPI 의 근거였고, low 프로필에서는 공유 문서 이야기가 디지털·표준화 두 칸을 3.5 이상으로 올렸다. ③ 대화 단계에서 역량마다 다른 사례를 끌어내는 쪽으로 다룰 후보.
- high 프로필의 회복탄력성은 새 5번 문장(P26-4)으로 4.0 에 못 미친다 — 리더 발화에 주기와 기록(또는 기간)을 채우는 문장이 없다. ③에서 프로필을 새 기준에 맞춰 다시 짤 때 반영.

## §84. P26-6 — 5점 척도 ② 표시 단계: 리포트 화면·PDF·추천 교육·관리자 화면 (2026-12-10, 분석 0회, 비용 0, push 없음)

[P26-5] 보고에 대한 판정을 반영했다(low 26칸 평균 1.69·1.0 칸 11개 유지와 스스로 정한 것 인정. ① 채점 단계 종료, 기준 문장은 s5-v5 로 고정 — 사용자가 디지털 4.0 에 대해 따로 말하기 전까지. low 의 디지털 4.0·표준화 3.5 는 기준대로 나온 값으로 보고 고치지 않음). 분석·시뮬은 돌리지 않았다 — 확인용 리포트는 P26-4(12/9)·P26-5(low) 분석 결과의 DB 사본으로 만들었다.

### 원칙

- 표시는 환경 변수가 아니라 **리포트 자료의 척도 표시**(`scores.coverage.scale == 5`, 영역 `score_breakdown.scale == 5`)를 보고 조회 때 붙인다(`services/report_scale.py`). 옛 리포트는 스위치가 켜져 있어도 응답이 글자까지 종전과 같다.
- 프론트는 리포트 응답의 `scale_info`(5점 척도 리포트에만 실림)가 있을 때만 새 틀로 그린다 — 스위치를 켜기 전에 배포돼도 옛 리포트는 지금과 같게 보인다.
- 관리자 집계(평균·분포·비교)는 **스위치가 켜져 있을 때만** 새 척도 리포트만으로 계산하고 `scale_meta`(새 척도 n건·옛 척도 m건·안내 줄)를 싣는다. 옛 척도 리포트는 다시 계산하지 않고 "이전 척도(하위역량 4점 만점 + 가점)로 발행된 리포트" 한 줄(`legacy_scale_note`)만 붙인다. 스위치가 꺼져 있으면 응답에 새 칸이 없고 숫자도 종전과 같다.

### 리포트 화면·PDF (5점 척도 리포트에만)

| 자리 | 전(옛 척도 리포트 — 지금도 그대로) | 후(5점 척도 리포트) |
|---|---|---|
| 하위역량 이름표 | Lv.3+ 관리·설계 꼴(중간 점수는 '+') | 점수를 내림한 단계 — Lv.1 인식 / Lv.2 수행 / Lv.3 기준 수립 / Lv.4 팀 정착 / Lv.5 조직 확산. 자기관리 셋과 신뢰형성·동기부여·공감은 Lv.4 체계적 실천 / Lv.5 긍정적 영향. '+' 는 붙이지 않는다(3.5 → Lv.3 기준 수립) |
| 영역 이름표 | 행동 평균을 round | 화면에 보이는 영역 점수(소수 한 자리)를 내림. 자기관리 영역만 4 이상에서 체계적 실천 / 긍정적 영향 |
| 종합 점수 카드 | 측정된 역량의 심층 평가 평균 / 행동 지표 4.0 만점 + 가점(STAR 완성도) 최대 0.5 | `Lv.n · 뜻` 한 줄(내림한 단계 — 1 역할을 인식해 가는 단계 / 2 기본 행동을 스스로 수행하는 단계 / 3 직접 만든 기준을 팀의 방식으로 정착시켜 가는 단계 / 4 팀에 정착한 방식을 팀 밖으로 넓혀 가는 단계 / 5 조직의 제도로 확산시킨 단계) + 측정된 영역 점수의 평균 / 하위역량 5.0 만점 · 영역 점수는 하위역량 평균, 종합은 영역 평균 |
| 영역 카드 캡션 | 행동 지표 4.0 만점 + 가점 | 하위역량 평균 · 5.0 만점 |
| 세부 역량 안내 | 하위역량은 행동 지표 Lv.1~4 를 점수 1.0~4.0 으로 … | 하위역량은 Lv.1~5 를 점수 1.0~5.0 으로, 0.5 단위로 표시합니다. 다음 단계의 행동이 일부 확인되면 0.5 를 더합니다 |
| 점수 산출 근거 | 막대 둘(행동 지표 평가 · STAR 깊이 +0.n) + 주석 넷 | 막대 하나(하위역량 평균, 5.0 기준) + '사례의 구체성 높음/보통/낮음' 한 줄(숫자 없음) + 주석 셋(하위역량 평균 · 사례의 구체성 · AI 판정 확신도) |
| 요약·자기관리 서술 입력(LLM 지시문) | 자기관리의 가장 높은 수준은 체계적 실천 | 5점 척도 경로에서만: Lv.4 는 체계적 실천, 가장 높은 Lv.5 는 긍정적 영향. 판정기의 자기관리 영역 첫 문장도 같은 틀(`S5_DEEP_VERSION` s5-deep-v5 — 분석 0회라 LLM 출력으로는 확인하지 못함) |

사례의 구체성 구간(제안): 가점 0.4 이상 높음 / 0.2~0.3 보통 / 0.1 이하 낮음. 근거 — 로컬 리포트 22건·영역 110칸의 가점 분포: 0.0 9칸(8.2%) · 0.1 10칸(9.1%) · 0.2 5칸(4.5%) · 0.3 17칸(15.5%) · 0.4 69칸(62.7%) · 0.5 0칸. 12/9 는 높음 넷·보통 하나(자기관리), low 는 낮음 셋·보통 둘, high 는 높음 다섯. '높음'이 63% 라 변별은 약하다 — 0.5 가 한 번도 나오지 않아 '높음'을 0.5 로 올릴 수 없다.

### 추천 교육

- 트랙 연결(5점 척도 리포트): 1.0~1.5 → A, 2.0~3.5 → B, 4.0~4.5 → C, 5.0 → D(`track_for_score_s5`). 성장 과제 = 4.0 미만, 강점 과정 = 4.0 이상(높은 순 최대 셋, 없으면 안내 문구의 '3.5 이상'이 '4.0 이상'). 추천 점수의 만점은 5.
- 12/9 결과에 붙는 과정: 성장 과제(B) — 사람관리·신뢰형성 3.0 '신뢰 회복 실습 워크숍', 사람관리·코칭 및 피드백 3.0 'GROW 코칭 대화 워크숍', 조직관리·혁신적 사고 3.0 '창의적 발상 실습 워크숍' / 강점(C) — 일관리·업무계획 및 조직력 4.5 '자원·일정 조정 액션러닝', 성과관리·목표설정 및 공유 4.0 '자율 목표 참여 액션러닝', 성과관리·성과평가 및 피드백 4.0 '성과 대화 액션러닝'. (같은 결과에 옛 연결을 쓰면 성장 셋이 모두 C 트랙, 강점은 업무계획 D '업무설계 멘토 인증' 하나.)
- low 결과: 성장 과제(A) — 전략적 사고·목표설정 및 공유·문제해결(모두 1.0, 옛 연결과 같음) / 강점(C) — 디지털 활용 능력 4.0 '업무 자동화 액션러닝'(옛 연결은 D '디지털 전환 멘토 인증').
- 맞춤 체계도(`curriculum.build_curriculum(scale5=True)`): Lv.1 A · Lv.2·3 B · 강점 Lv.4 이상(Lv.4 가 많으면 C, Lv.5 가 많으면 D). 집중 역량 기준(3.0)·비율 기준·관리자 분포 구간(4.0 이상 / 3.0~3.9 / 3.0 미만)은 그대로 두었다 — 판정 대상.

### 과정 카드·화면의 단계 문구가 새 단계와 어긋나는 곳 (고치지 않음 — 검토 대상)

| # | 어디 | 지금 문구 | 어긋나는 까닭 | 수정안 |
|---|---|---|---|---|
| 1 | 성장 과제 카드의 추천 사유(`course_recommender._build_entry`) — B 트랙이 붙은 Lv.3(3.0·3.5) 칸 | 현재 Lv.3 수준에서 Lv.3(으)로 한 단계 도약하면, '…'의 리더십 임팩트가 크게 확장됩니다. | 목표 단계를 트랙 자료(B = 3)에서 읽어 현재와 목표가 같아진다 | 목표를 '현재 단계 + 1'로 — "현재 Lv.3 수준에서 Lv.4(팀 정착)(으)로 …" |
| 2 | 같은 카드의 둘째 줄 | 도달 목표(Lv.3): {B 과정 부제} | 같은 까닭 | "도달 목표(Lv.4): …" 또는 단계 숫자를 빼고 "도달 목표: …" |
| 3 | 강점 카드의 추천 사유 — C 트랙이 붙은 Lv.4(4.0·4.5) 칸 | '…'은(는) 이미 리더님의 대표 강점입니다. 이제 학습을 넘어, 조직의 멘토이자 스폰서로서 이 강점을 후배 리더에게 전수할 때입니다. | 멘토·전수는 D 트랙(5.0)의 말이다. 4.0~4.5 는 '팀 밖으로 넓히고 운영'할 단계 | "'…'은(는) 이미 팀에 정착한 강점입니다. 이제 이 방식을 팀 밖(다른 팀·부서)에서도 쓰도록 넓히고 운영할 때입니다." (5.0 은 지금 문구 그대로) |
| 4 | 같은 카드의 둘째 줄 | 멘토·스폰서 역할: {C 과정 부제} | C 과정 부제는 멘토 역할이 아니라 액션러닝의 도달 행동이다 | "넓히기 과제: {C 과정 부제}" |
| 5 | 강점 카드의 목표 단계 값(`target_level`) — C 트랙 | 4 | 이미 Lv.4 인 사람의 목표가 Lv.4 | 5(조직 확산) |
| 6 | 자기관리 강점 카드(P23 문구) | 목표 '체계적 실천' · "…이미 리더님의 대표 강점입니다. 지금의 계획과 습관을 지키면서, 점검하는 항목을 넓혀 갈 때입니다." · "과정에서 다루는 것: {부제}" | 5점 척도에서는 체계적 실천이 Lv.4 이고 그 위에 Lv.5 긍정적 영향이 있다. 또 같은 이름표를 쓰는 신뢰형성·동기부여·공감의 강점 카드는 이 문구가 아니라 3·4 의 멘토·스폰서 문구가 나온다(자기관리 영역만 가름) | 목표 '긍정적 영향' — "이 실천에서 비롯된 변화가 팀이나 주변 여러 사람에게 이어지게 할 때입니다". 신뢰형성·동기부여·공감에도 같은 문구 |
| 7 | 추천 교육 머리말(`SECTION_INTRO`) | … 이미 강점인 역량을 조직 전체로 확산할 기회를 도출하였습니다. | 강점 과정 대부분(4.0~4.5)은 조직 전체가 아니라 팀 밖으로 넓히는 단계 | "… 이미 강점인 역량을 팀 밖으로 넓힐 기회를 …" |
| 8 | 트랙 자료(`data/course_matrix.py` 의 `TRACK_META`·머리말) | A Lv.1→2 · B Lv.2→3 · C Lv.3→4 · D Lv.4→전수·확산 | 새 연결은 A 1→2 · B 2·3→4(기준을 만들어 팀에 정착) · C 4→5(팀 밖으로 넓히고 운영) · D 5(전수·확산) | 5점 척도용 트랙 자료를 따로 두고 B 는 'Lv.2·3 → Lv.4', C 는 'Lv.4 → Lv.5', D 는 'Lv.5 · 전수·확산' |
| 9 | 관리자 교육 체계도·개인별 추천 과정 화면의 트랙 표시(`levelText`), 체계도 엑셀·CSV 머리 | B 실습 Lv.2→3 · C 현업 적용 Lv.3→4 | 8 과 같음(트랙 자료에서 읽는다) | 8 을 고치면 함께 바뀜 — 'B Lv.2·3→4 · C Lv.4→5' |
| 10 | C 과정 26개의 부제(과정 내용) | 예: '환경·데이터 분석으로 팀 전략을 수립하고 실행할 수 있다', '팀 표준을 정립하고 개선 사이클을 운영할 수 있다' | 옛 Lv.3→4(팀 안의 성과·시스템화)에 맞춰 쓴 내용이다. 새 연결에서는 이미 팀에 정착한 사람(4.0~4.5)에게 '팀 밖으로 넓히기' 과정으로 붙는다. 부제가 팀 밖을 말하는 과정은 '크로스팀 시너지 액션러닝'(팀워크 촉진) 하나 | 과정 자료 자체의 검토 대상 — C 를 'Lv.4 → Lv.5' 과정으로 다시 쓰거나, 4.0~4.5 강점에는 과정 부제 대신 '팀 밖으로 넓히기' 공통 문장을 쓴다 |
| 11 | B 과정 26개의 부제 | 예: '훼손된 신뢰를 행동 기반으로 복구할 수 있다', '제약을 기회로 바꾸는 창의적 아이디어를 도출할 수 있다' | 옛 Lv.2→3(스킬 체화)에 맞춘 내용. 새 연결에서 B 는 '기준을 만들어 팀에 정착'(2.0~3.5)인데 개인 기술 연습 성격의 부제가 많다 | 과정 자료 검토 대상 — 3.0~3.5 칸에는 '직접 만든 기준을 팀이 쓰게 하는' 도달 행동이 필요 |

1·2 는 Lv.3 칸에만 나타난다(Lv.1 → A 'Lv.1 → Lv.2', Lv.2 → B 'Lv.2 → Lv.3' 은 맞다). 3~5 는 Lv.4 강점 칸에만 나타난다(5.0 → D 는 맞다).

### 관리자 화면

- 진단 현황(평균 리더십 점수·조직별 역량 평균)·종합 리포트(역량 통계)·교육 체계도·전체 과정 Pool·마스터 대시보드: 스위치가 켜져 있으면 새 척도 리포트만으로 계산하고 "평균·분포·비교는 새 척도(하위역량 5점 만점) 리포트 n건으로 계산했습니다. 이전 척도(…)로 발행된 리포트 m건은 계산에 넣지 않았습니다." 한 줄을 보인다. 교육 화면의 분포 비율도 새 척도 리포트 수로 나눈다. 진행 현황(대상·완료·완료율)은 전체 그대로.
- 리포트 목록·개인별 추천 과정·리포트 상세: 옛 척도 리포트에 "이전 척도(하위역량 4점 만점 + 가점)로 발행된 리포트" 한 줄. 5점 척도 리포트의 상세는 종합 옆에 "(Lv.n · 5점 척도)".
- 리포트 화면의 그룹·조직 비교는 보고 있는 리포트와 같은 척도의 리포트끼리만 평균한다.

### 확인 (LLM 0)

- 테스트 14개 추가(`tests/test_p26_6.py`), 기존 단언 3곳 조정(이름표의 '+' · 스위치를 보는 모듈 · 판정기 버전). 전체 1281 passed / 0 failed / 0 error, +2 skipped.
- 꺼진 경로: 79항목 해시 대조에서 스위치 꺼짐·중간 점수 경로 모두 P26-5 때와 같다(다른 항목 0).
- 옛 리포트 두 건(중간 점수 없는 것 · 있는 것): 리포트 응답 JSON 이 수정 전(2154efe) = 수정 후(꺼짐) = 수정 후(켜짐). 화면 글자와 전체·부분 캡처가 수정 전(프론트 58852a5 + 백엔드 2154efe)과 화소까지 같다(1440·743).
- 관리자: 옛 척도 2건 + 새 척도 3건을 섞은 DB 사본으로 응답 13개를 대조 — 수정 전 = 수정 후(꺼짐)이 10개, 다른 3개는 5점 척도 리포트의 상세(이름표 내림·사례의 구체성 — 자료의 척도 표시를 보므로 스위치와 무관). 켜짐에서는 평균이 새 척도 3건만으로 바뀌고(종합 3.12 → 3.17) `scale_meta`·`legacy_scale_note` 가 붙는다. 화면 7곳(진단 현황·종합 리포트·상세 둘·개인별 추천·교육 체계도·마스터)의 꺼짐 캡처는 옛 척도 리포트 화면이 수정 전과 화소까지 같다.
- PDF: 12/9 새 척도 리포트를 넓은 창(1440)·좁은 창(743)에서 저장 — 둘 다 18쪽·그림 폭 1952, 16쪽이 화소까지 같고 나머지 2쪽(추천 교육)은 150화소 안팎의 차이. 좁은 창 PDF 에서 역량 밸런스·세부 역량 그림이 잘리지 않는다.

### 스스로 정한 것

① 하위역량 이름표에서 '+' 를 뗌(저장 때·조회 때 모두). ② 영역·종합의 내림은 화면에 보이는 소수 한 자리 값 기준(3.96 은 4.0 으로 보이므로 Lv.4). ③ 강점 과정은 높은 순 최대 셋(P22 준용), 4.0~4.5 는 C·5.0 은 D 과정으로 강점 카드를 만든다. ④ 추천 점수의 만점을 5 로. ⑤ 자기관리 강점 카드 문구(P23)를 5점 척도에서도 쓴다(위 표 6). ⑥ 관리자 집계는 스위치 기준, 리포트 화면의 비교는 같은 척도끼리. ⑦ 체계도의 집중 기준·비율 기준·분포 구간은 그대로. ⑧ 요약 입력·판정기 지시문 한 문장을 새 틀로 바꾸고 버전을 올림(LLM 미확인). ⑨ 카드 문장·트랙 자료·과정 자료는 고치지 않음 — 확인용 리포트에 위 표 1~4 의 문장이 그대로 보인다. ⑩ 척도 안내 문구는 백엔드가 `scale_info.captions` 로 내려 주고 프론트에 같은 문장의 대비값을 둔다. ⑪ 확인용 리포트의 추천 교육은 DB 사본에서 다시 계산(점수·서술은 P26-4·P26-5 때 그대로). ⑫ 사례의 구체성 구간은 예시값 그대로 제안.

## §85. P26-7 — 5점 척도 추천 교육 문구 수정 + ③ 대화 단계 계획 (2026-12-11, 분석 0회, 비용 0, push 없음)

[P26-6] 보고에 대한 판정을 반영했다. 구현과 스스로 정한 것(이름표의 '+' 뗌, 보이는 소수 한 자리 기준 내림, 강점 과정 최대 셋, 비교는 같은 척도끼리, 분모 수정 포함)은 모두 인정.

- 사례의 구체성 구간은 제안대로(0.4 이상 높음 / 0.2~0.3 보통 / 0.1 이하 낮음). 로컬 110칸 가운데 높음이 63% 라 변별이 약하다 — 파일럿 자료가 쌓이면 다시 본다.
- 체계도의 집중 기준 3.0 과 분포 구간은 5점 척도에서도 그대로 둔다.
- 과정 자료(104개의 과정 이름·부제·내용)는 고치지 않는다 — 사용자의 교육 설계 검토 대상.

### 문구 수정 (5점 척도 리포트에만 — `course_recommender._build_entry`, `data/course_matrix.TRACK_META_S5`)

| # | 자리 | 전 | 후 |
|---|---|---|---|
| 1 | 성장 카드 추천 사유 | 현재 Lv.3 수준에서 Lv.3(으)로 한 단계 도약하면, … | 현재 Lv.3 수준에서 Lv.4(팀 정착)(으)로 한 단계 도약하면, … (목표 단계 = 현재 단계 + 1, 괄호 안은 그 하위역량의 이름표) |
| 2 | 성장 카드 둘째 줄 | 도달 목표(Lv.3): {과정 부제} | 도달 목표(Lv.4 팀 정착): 직접 만든 기준·방식을 팀이 받아들여 쓰게 함 — 단계 공통 문장(Lv.2 기본 행동을 스스로 수행함 / Lv.3 기준이나 방식을 직접 만들어 적용함 / Lv.4 직접 만든 기준·방식을 팀이 받아들여 쓰게 함 / Lv.5 그 방식을 팀 밖으로 넓혀 조직의 제도가 되게 함). 과정 부제는 '수료 후 기대 행동' 줄에만 |
| 3 | 강점 카드(4.0·4.5, C 트랙) 추천 사유 | …이미 리더님의 대표 강점입니다. 이제 학습을 넘어, 조직의 멘토이자 스폰서로서 이 강점을 후배 리더에게 전수할 때입니다. | '…'은(는) 이미 팀에 정착한 강점입니다. 이제 이 방식을 팀 밖(다른 팀·부서)에서도 쓰도록 넓힐 때입니다. |
| 4 | 같은 카드 둘째 줄 | 멘토·스폰서 역할: {C 과정 부제} | 넓히기 과제: {C 과정 부제} |
| 5 | 같은 카드의 목표 단계 | 4 | 5 |
| — | 강점 카드(5.0, D 트랙) | (멘토·스폰서, 전수) | 그대로 |
| 6 | 자기관리 셋과 신뢰형성·동기부여·공감의 강점 카드 | 자기관리: 목표 '체계적 실천'·"지금의 계획과 습관을 지키면서, 점검하는 항목을 넓혀 갈 때입니다." / 신뢰형성·동기부여·공감: 멘토·스폰서 문구 | 여섯 모두: 목표 '긍정적 영향' · "'…'은(는) 이미 리더님의 대표 강점입니다. 이 실천에서 비롯된 변화가 팀이나 주변 여러 사람에게 이어지게 할 때입니다." |
| 7 | 추천 교육 머리말 | … 이미 강점인 역량을 조직 전체로 확산할 기회를 … | … 이미 강점인 역량을 팀 밖으로 넓힐 기회를 … |
| 8 | 트랙 자료 | A Lv.1→2 · B Lv.2→3 · C Lv.3→4 · D Lv.4→전수·확산 | 5점 척도용을 따로 둠(`TRACK_META_S5`): A Lv.1→2 · B Lv.2·3→4 · C Lv.4→5 · D Lv.5 전수·확산. 학습 형식은 같다 |
| 9 | 관리자 체계도·전체 과정 Pool·개인별 추천 과정 화면의 트랙 표시, 체계도 엑셀 머리 | B 실습 Lv.2→3 · C 현업 적용 Lv.3→4 | 새 척도 집계(스위치 켜짐)에서 B Lv.2·3→4 · C Lv.4→5 · D Lv.5 전수·확산. 엑셀의 하위역량 칸에 Lv5 인원도 적는다. 체계도 CSV 는 트랙 글자만 싣고 단계 표시가 없어 바뀌는 것이 없다 |
| 10·11 | 과정 부제 | — | 고치지 않음(1·2, 3·4 의 문장으로 대신) |

스스로 정한 것: ① 이름표가 체계적 실천 / 긍정적 영향인 여섯의 성장 카드에서 목표가 Lv.4 일 때, 사용자가 정한 Lv.4 공통 문장('팀이 받아들여 쓰게 함')이 맞지 않아 기준 표의 4.0 서술에서 옮긴 문장을 쓴다 — "도달 목표(Lv.4 체계적 실천): 실천하는 방식을 구체적으로 세우고 정해진 주기로 이어 감"(12/9 의 신뢰형성 카드가 이 문장이다). ② 그 여섯의 강점 카드는 5.0 이어도 6번 문구를 쓴다(멘토·스폰서 문구를 쓰지 않는다). ③ 6번 카드의 둘째 줄은 P23 그대로 "과정에서 다루는 것: {부제}". ④ 관리자 화면·엑셀의 트랙 표시는 리포트별이 아니라 집계의 척도(스위치)를 따른다 — 한 화면에 트랙 설명이 하나뿐이다. ⑤ D 트랙은 트랙 이름('전수·확산') 옆에 'Lv.5 전수·확산'이 놓여 낱말이 겹친다(종전에도 '전수·확산 전수·확산'이었다). ⑥ Lv.5 공통 문장은 지금 쓰이는 자리가 없다(성장 카드의 목표는 Lv.4 까지).

확인(LLM 0): 테스트 7개 추가(`tests/test_p26_7.py`), 전체 1288 passed / 0 failed / 0 error, +2 skipped. 꺼짐 79항목 대조는 스위치 꺼짐·중간 점수 경로 모두 P26-6 때와 같다(다른 항목 0). 옛 리포트 두 건의 화면 글자·캡처(1440·743)와 관리자 교육 체계도·개인별 추천 과정 화면(꺼짐)이 P26-6 수정 전 캡처와 화소까지 같다.

### ③ 대화 단계 계획 (구현하지 않음 — 판정 뒤 착수)

**지금 구조에서 확인한 것**

- 코치 턴 지시문(`services/coach_v2.py`)은 5점 척도 스위치를 보지 않는다. 입력의 [수준 기준](`level_block`)은 역량 정의서의 Lv.1~4 서술이고, 붙는 조건 줄도 옛 척도 그대로다("…그것이 팀의 합의·운영 방식이 됐으면 Lv.3", "Lv.4 는 행동의 범위가 팀 밖일 때만"). 짧은 사례의 꼬리 질문 입력(`tail_levels_block`)도 Lv.2·Lv.3 서술이다.
- '확산을 묻지 않는 하위역량'(`best_in_scope`)은 자기관리 셋뿐이다. 5점 척도에서 같은 틀인 신뢰형성·동기부여·공감에는 주기·기록을 묻는 줄이 붙지 않는다.
- 운영 경로(Sonnet)의 중간 턴 지시에 "그 방식이 팀에 남았는지"가 물을 것으로 적혀 있고(`S_KIND["mid"]`), 마무리 턴은 "확인 질문 한 문장"이다. 예·아니오로 답이 끝나는 꼴을 막는 줄은 Haiku 경로(`_COMMON_BAN`)에만 있고 Sonnet 공통 줄(`S_COMMON`)에는 없다. '답을 깔고 묻지 않는다'는 원칙 줄은 있다(P22 — 원칙 줄만으로는 줄지 않았다).
- 리더가 앞에서 한 이야기를 다시 꺼내면 코치는 그 일을 받아들이고 "다른 일을 들려 달라고 청하지 않는다"(`PRIOR_LINE`, P18). 채점 쪽에서 Lv.4·5 의 수준 인용은 같은 영역의 다른 사례에서 와도 된다 — 한 이야기가 같은 영역 여러 칸의 4.0 근거가 되는 것을 막는 장치는 없다(`episode_lift` 는 세기만 한다).
- 턴 예산: 영역당 16·18·27·18·16 = 95(리더 턴) + 영역마다 '하나만 더' 1. 깊은 사례 둘(사례당 4~6턴) + 나머지 하위역량은 짧은 사례(여는 답 + 꼬리 답 = 2턴). 여유는 자기관리 2턴·사람관리 1턴뿐이다.

**묻게 할 것과 가르는 경계**

| 묻게 할 것 | 가르는 경계 | 지금 | 제안(지시 줄의 방향 — 고정 문장이 아니라 코치에게 주는 지시) |
|---|---|---|---|
| (가) 직접 만든 기준·방식이 있는가 | 2.5 / 3.0 | 묻는 줄 없음(중간 턴의 '리더의 판단'에 기대고 있음) | 리더가 따른 기준·방식이 어디서 나왔는지(누가 어떻게 정했는지)를 묻는다. 직접 만들었느냐고 묻지 않는다 |
| (나) 팀이 그것을 실제로 쓰는가 | 3.0 / 3.5 / 4.0 | "그 방식이 팀에 남았는지" → '자리 잡은 일이 있었습니까?' 꼴 | 그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지를 묻는다. 자리 잡았는지·정착했는지를 묻지 않는다 |
| (다) 팀 밖 부서가 자기 업무에 계속 쓰는가 | 4.0 / 4.5 | 리더가 팀 밖을 말했을 때만 '누가 넓혔는지'를 묻고, 그 뒤는 묻지 않음(5점 척도에서는 'done') | 리더가 팀 밖을 말했고 누가 넓혔는지가 드러난 뒤에는, 그 부서가 지금 그것을 어떤 일에 어떻게 쓰고 있는지를 묻는다(옛 '넓힌 뒤 맡은 일' 자리를 대신함) |
| (라) 주기와 기록·기간 | 3.5 / 4.0 (자기관리 셋·신뢰형성·동기부여·공감) | 자기관리 셋만, "(정해 둔 계획·주기·기록)이 … 나오게 묻는다" | 여섯 모두에: 그것을 언제 어떻게 하고 있는지를 묻는다. 주기·기록이라는 낱말을 대지 않는다. 주기가 드러났으면 다음은 해 온 기간이나 남겨 두는 것 |
| (마) 몇 사람·몇 번 | 3.0 / 3.5 (팀원 상대 일곱) | 묻는 줄 없음 | 그 방식을 그 뒤에 또 쓴 일을 청한다(누구에게, 몇 번인지가 답에서 드러나게). 몇 번 했느냐고 세어 묻지 않는다 |

구현 방식: ① [수준 기준]과 짧은 사례 입력을 5점 척도 기준 표(`data/scale5.py` 의 그 하위역량 2.0~5.0 문장 + 유형)로 바꾼다(스위치 뒤). ② 꼬리 질문이 겨냥할 칸을 하나로 좁히는 지시 한 줄 — "아래에서부터 아직 드러나지 않은 첫 칸 하나를 묻는다"(유형별로 위 표의 줄 하나가 붙는다. 지금의 `spread_plan`·`_plan_line` 자리에 넣는다). ③ 호출 구조(받는 말 + 질문, 슬롯 판정, 자기 질문 원장)는 그대로다. 어느 칸이 이미 드러났는지는 먼저 코치(Sonnet)의 판단에 맡기고(1단계), 시뮬에서 빗나가는 칸이 있으면 그 칸만 코드 판별을 더한다(2단계 — 지금 있는 `_SPREAD_*` 판별식과 같은 꼴).

**답을 깔고 묻는 꼴 → 열린 꼴: 바꿀 대상 문안**

| # | 자리 | 지금 문안 | 바꿀 방향 |
|---|---|---|---|
| 1 | Sonnet 중간 턴 `S_KIND["mid"]` | 그다음에 물을 것: 리더의 판단, 사람(팀원·상대)과의 과정, 결과의 크기, 그 방식이 팀에 남았는지 | '그 방식이 팀에 남았는지' → '그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지' |
| 2 | Sonnet 마무리 턴 `S_KIND["wrap"]` | 받는 말 한 문장, 이어서 확인 질문 한 문장 · 아직 확인되지 않은 것 하나를 짧게 묻는다 | '확인 질문' → '무엇을·어떻게·누가·언제로 답하게 되는 질문'. 예·아니오로 답이 끝나는 꼴은 쓰지 않는다 |
| 3 | Sonnet 공통 `S_COMMON` | (예·아니오 꼴을 막는 줄 없음) | "있었습니까·됐습니까·하셨습니까처럼 예·아니오로 답이 끝나는 꼴로 묻지 않는다" 한 줄(여는 질문은 대상 아님) |
| 4 | `BEST_SCOPE_LINE` | … 리더 본인이 지금도 이어 가는 방식(정해 둔 계획·주기·기록)이 아직 드러나지 않았으면 그것이 나오게 묻는다 | 괄호의 낱말을 빼고 위 (라) 줄로. 대상을 여섯으로 |
| 5 | `SPREAD_FREE_LINE` | … 그 방식이 팀 밖으로 이어졌는지를 물을 수 있다 | '그 방식이 지금 어디에서 쓰이고 있는지'(팀 밖을 깔지 않음) |
| 6 | `level_block` 조건 줄 둘 | "…팀의 합의·운영 방식이 됐으면 Lv.3" · "Lv.4 는 행동의 범위가 팀 밖일 때만 …" | 5점 척도의 경계 문장으로 |
| 7 | `TAIL_LEVELS_LINE`·`tail_levels_block` | 입력의 [이 하위역량의 Lv.2·Lv.3 서술]에 견주어 … | 5점 척도의 2.0~4.0 문장으로 |
| 8 | Haiku 경로의 같은 뜻 줄(`wrap` beyond·team, `team_line`, "예·아니오로 답할 수 있는 꼴이어도 된다") | 그 방식이 팀의 운영 방식이 됐는지를 묻는다 등 | 운영은 Sonnet 경로다 — 함께 고칠지는 판정 대상(고치지 않으면 Haiku 경로는 옛 척도용으로 남는다) |

여는 질문(`data/competencies.py` 의 26×6, "…하신 적, 최근에 있으셨어요?")은 사례가 있었는지를 여는 질문이라 대상이 아니다.

**한 이야기가 여러 칸의 근거가 되는 구조 줄이기** (대화 쪽만 — 채점에서 칸 수를 제한하는 방식은 제안하지 않는다)

- (a) 같은 영역에서 이미 들은 사례가 그 하위역량의 강한 근거로 잡혀 있으면, 그 하위역량의 여는 질문 앞에 "앞에서 들려주신 일 말고" 한 절을 붙인다(고정 절, 턴 0).
- (b) 리더가 그래도 같은 일을 다시 꺼내면 지금처럼 받아들인다(P18 판정 유지). 다만 그 턴의 질문은 '그 일에서 아직 듣지 못한 것'이 아니라 위 표의 칸(이 하위역량의 눈으로 본 (가)·(나))을 겨냥한다.
- (c) 측정: 한 사례가 4.0 이상의 근거가 된 칸 수(`episode_lift` 의 기준을 4.0 으로)와 '같은 일을 다시 꺼낸 사례 / 새 사례' 수를 시뮬·분석 보고에 넣는다.
- (b)를 '다른 일을 한 번 청한다'로 바꾸는 안은 P18 판정과 부딪혀 넣지 않았다 — 판정 대상.

**턴 예산**

- 1단계(위의 지시 줄·입력 교체·여는 질문 앞 절): 턴이 늘지 않는다. 지금 있는 꼬리 질문이 겨냥하는 것만 바뀐다.
- 한계: 짧은 사례는 꼬리 질문이 하나라 한 사례에서 한 칸만 물을 수 있다. 여는 답에 직접 만든 기준이 없으면 (가)를 묻고 끝나므로, 짧은 사례 16개(26 − 깊은 사례 10)는 리더가 스스로 말하지 않는 한 3.0~3.5 에서 멈춘다.
- 2단계(선택): 짧은 사례의 꼬리 답에서 아래 칸이 채워졌을 때만 꼬리 질문을 하나 더 허용한다((가) 뒤 (나), 주기 뒤 기록·기간). 영역당 상한 조직 +2 · 성과 +2 · 사람 +3 · 일 +2 · 자기 +2 = 최대 +11턴(95 → 106, 약 12%). 추정 평균은 high +8~11 · 중간 +4~6 · low +0~2.
- 권고: 1단계만 먼저 넣어 측정하고, 2단계는 그 결과(짧은 사례가 실제로 3.5 에서 멈추는지)를 보고 정한다.

**검증 계획**

- 프로필: 지금의 high·중간·low(`tools/sim_profiles/high_team_lead.json`·`detail_team_lead.json`·`low_team_lead.json`)는 의도 수준이 옛 척도(팀 밖 = Lv.4)로 적혀 있다. 5점 척도용으로 새로 짠다(`*_s5.json`) — 하위역량마다 의도 점수(1.0~5.0)와 물었을 때만 내놓는 재료(기준의 출처 · 팀이 쓰는 모습 · 그 부서가 지금 쓰는 모습 · 주기 / 기록 / 기간 · 또 쓴 일)를 둔다. high 는 4.0~4.5 가 중심에 5.0 과 3.0 을 몇 칸, 중간은 2.5~3.5, low 는 1.0~2.0. high 에는 한 이야기를 여러 역량에서 다시 꺼내는 버릇을 넣어 위 (a)·(b)를 본다.
- 순서와 예상 비용(시뮬 1회 = 5영역 × 코치 1명 약 0.6 USD, 분석 1회 = 5점 척도 1.6~2.6 USD — P21~P26 실측):

| 단계 | 내용 | 예상 USD |
|---|---|---|
| 0 | 구현(스위치 뒤)·테스트·스텁 시뮬 | 0 |
| 1 | 새 방식 비용 확인 — high_s5 시뮬 1회 + 분석 1회, 보고 | 약 3.0 |
| 2 | 본 라운드 — 중간_s5·low_s5 각 시뮬 1회 + 분석 1회(1회씩 돌리고 보고) | 약 5.0 |
| 3 | push 전 회귀 점검(해요체 1 + 합쇼체 1) | 약 0.4(추정) |
| 계 | 시뮬 3 · 분석 3 · 회귀 1 | 약 8.4 — 상한 10 USD 제안 |
| (선택) | 2단계 구현 뒤 high_s5 시뮬 1회 + 분석 1회 | + 약 3.0 |

- 볼 값: 칸별 의도 점수와 측정 점수의 차(±0.5 안의 칸 수) · (가)~(마)마다 '물을 자리 / 실제로 물은 수' · 예·아니오로 답이 끝나는 꼬리 질문 수와 답을 깔고 물은 수(읽어서) · 한 사례가 4.0 이상 근거가 된 칸 수 · 영역별 리더 턴 · 한 턴 두 물음 · 지금의 0이어야 하는 것 목록.
- 스위치: 대화 쪽도 `FM_SCALE5` 를 따르게 하는 것을 권한다(채점 기준과 묻는 것이 함께 바뀐다). 채점·표시를 먼저 켜고 대화는 나중에 켜려면 스위치를 따로 둬야 한다 — 판정 대상.

## §86. P26-9 — ③ 대화 단계 1단계 구현 + high_s5 시뮬 1회 + 분석 1회 (2026-12-11, 시뮬 $1.1784 + 분석 $2.1330 = $3.3114 / ③ 상한 10, push 없음)

[P26-7] 보고에 대한 판정을 반영했다. 문구 수정과 스스로 정한 일곱 가지(체계적 실천 여섯의 Lv.4 문장 포함)는 인정. ③ 대화 단계는 1단계(문안 + 코치가 보는 기준 교체 + 여는 질문 앞 절)만 승인, 2단계(둘째 꼬리 질문, 최대 +11턴)는 보류 — 1단계 결과를 보고 정한다. 같은 일을 다시 꺼내면 받아들이는 P18 판정은 유지, Haiku 경로는 고치지 않음(운영은 Sonnet 경로), 스위치는 `FM_SCALE5` 하나에 묶는다.

### 구현 (커밋 5cc8bfc — 모두 `FM_SCALE5=1` 뒤, 운영 경로(Sonnet)만)

| # | 지시 | 구현 | 자리 |
|---|---|---|---|
| 1 | 코치가 보는 [수준 기준]을 5점 척도 기준 표로 | 그 하위역량의 2.0~5.0 문장(s5-v5) + 유형 이름. 조건 줄은 유형별 경계 문장(확산형 2.5/3.0·3.5/4.0·4.0/4.5, 팀원 상대는 3.0/3.5 한 사람·한 건, 여러 번형, 정의형·디지털, 실행력, 여섯은 3.0/3.5·4.0·4.5). 짧은 사례 입력은 2.0~4.0 문장 | `coach_v2.level_block_s5`·`tail_levels_block_s5` |
| 2 | 아래에서부터 아직 드러나지 않은 첫 칸 하나 | 사다리 줄 하나("…낮은 단계부터 견주어 아직 드러나지 않은 가장 아래 단계 하나만 묻는다. 그 위 단계의 것은 이번에 묻지 않는다") + 유형별 방향 줄: 확산형 (가)→(나) · 팀원 상대 (가)→(마)→(나) · 여러 번형 (마)→(나) · 여섯 (라) · 팀 밖을 말했고 누가 넓혔는지가 드러난 뒤 (다). 기준 낱말을 질문에 옮기지 않는다는 줄 하나 | `build_system_s5`·`spread_plan_s5`·`_s5_dir_line` |
| 3 | 열린 꼴 7곳 + 공통 줄 | 중간 턴 '그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지' · 마무리 턴 '무엇을·어떻게·누가·언제로 답하게 되는 질문 한 문장' · 공통 줄 "예·아니오로 답이 끝나는 꼴로 묻지 않는다" · (라) 줄 · '지금 어디에서 쓰이고 있는지' · 조건 줄 · 짧은 사례 입력 | `S_KIND_S5`·`S_COMMON_S5`·`S5_*_LINE` |
| 4 | 주기·기록을 묻는 대상 여섯 | 자기관리 셋 + 신뢰형성·동기부여·공감(`scale5.SUB_TYPES` 의 self·best) | `s5_six` |
| 5 | 여는 질문 앞 절 | 그 하위역량에 같은 영역의 다른 사례가 강한 근거로 잡혀 있을 때만, 영역당 두 번, 바로 앞 여는 질문에 썼으면 건너뜀. 표현 넷을 세션 순번으로 돌려 씀. 리더가 '그 일뿐'이라고 하거나 같은 일을 꺼내면 P18 과 같은 길(그 일을 받아들이고 그 하위역량의 (가)·(나)를 묻는 질문 하나, 다시 청하지 않음) | `bei_engine.other_than_mark` · `coach_s1.Q_LEADS`·`with_lead` · `routes/diagnoses.py` |
| 6 | 지금의 대화 규칙 그대로 | 받는 말 + 질문, 고정 넘김말 없음, 영역 시작·마무리 구조, 턴 예산 16·18·27·18·16 — 손대지 않음 | — |

스위치가 꺼져 있으면: 코치 지시문·입력 7,892 조합의 해시가 수정 전(4e49d79)과 같다(중간 점수 경로도 같다). 켜면 사례 안 턴(중간·마무리)의 지시문과 입력만 달라진다 — 라포·영역 정의·넘어가는 턴 지시문·Haiku 경로는 같다. 꺼짐 79항목 대조 다른 항목 0, 수정 전 트리와의 스텁 시뮬 대화는 요약형 177줄이 글자까지 같고 high 231줄은 실행마다 무작위로 바뀌는 스몰톡 1줄 말고 같다. 테스트 12개 추가(`tests/test_p26_9.py`), 전체 1300 passed / 0 failed / 0 error, +2 skipped.

스스로 정한 것: ① 조건 줄을 유형별로 나눠 썼다(지시는 '5점 척도 문장으로'). ② 예·아니오 금지 줄에 끝맺음 보기('있었습니까·됐습니까')를 넣지 않았다 — 금지 보기도 베낀다. ③ '팀의 것이 됐는지를 확인하는 꼴로 묻지 않는다'는 금지 줄 하나. ④ 사다리 줄 머리에 '리더 본인이 한 일이 드러난 뒤에'를 뒀다(슬롯이 비었을 때는 종전 순서가 먼저). ⑤ 짧은 사례 꼬리 줄에서 '본인이 직접 한 말·행동을 묻는다'를 뺐다(방향 줄과 부딪힘). ⑥ 같은 일을 다시 꺼낸 턴은 팀원 상대 하위역량도 (가)·(나)만. ⑦ 실행력은 방향 줄 없음(기준 표의 문장에 맡김), 여러 번형은 (마)→(나). ⑧ '누가 넓혔는지' 줄은 종전 문구. ⑨ '연달아 두 턴'은 '바로 앞 여는 질문'으로 읽었다. ⑩ 앞 절 표현 넷("앞에서 들려주신 일 말고," · "이미 말씀하신 일과는 다른 장면으로," · "앞서 나온 이야기 말고 다른 일로," · "지금까지 들려주신 일 외에,"). ⑪ 넘어가는 턴을 모델이 못 쓴 턴은 사전 여는 질문 앞에 붙인다. ⑫ 영역 끝 '하나만 더'의 입력과 영역 첫 질문은 그대로. ⑬ 턴 기록의 `q_lead`·`other_than` 은 쓰인 턴에만 남긴다. ⑭ 기존 테스트 하나(대화 쪽이 스위치를 보지 않는다)를 'Haiku 경로가 보지 않는다'로 고쳤다. ⑮ 시뮬 리더 도구에 재료 칸 여섯(기준의 출처·또 쓴 일·그 부서가 쓰는 모습·주기·기록·주변의 변화)과 '그 일뿐' 답을 더했다.

구조에서 확인한 한계(규칙은 그대로 둠): 리더가 팀 밖을 말하지 않으면 코치는 팀 밖을 묻지 못한다(깊은 사례 마무리 턴의 '지금 어디에서 쓰이고 있는지' 영역당 한 번뿐). 짧은 사례는 꼬리 질문이 하나라 여는 답 + 한 칸만 드러난다.

### 프로필 `tools/sim_profiles/high_team_lead_s5.json`

23사례·26칸. 의도 점수 5.0 둘·4.5 여섯·4.0 아홉·3.5 다섯·3.0 넷(평균 3.94). 하위역량마다 물었을 때만 내놓는 재료(기준의 출처 / 팀이 쓰는 모습 / 그 부서가 쓰는 모습 / 주기·기록·기간 / 또 쓴 일)를 따로 두고, 팀 밖 재료는 여섯 칸(전략적 사고·혁신적 사고·성과지표·팀워크·인재육성·업무 개선)에만 넣었다. 한 사례를 두 하위역량에 걸친 것이 셋(목표설정+성과평가, 권한위임+동기부여, 업무계획+업무분장) — 뒤 칸의 의도 점수는 3.0 이다.

### high_s5 시뮬 1회 (Jessica, 5영역, `FM_SCALE5=1`) — 결과 그대로

전문 `.fm_work/sim/regression_p269h_transcript_jessica.md`, 턴마다 계획·앞 절 표시를 붙인 표 `.fm_work/p26/v9/p269h_agg.md`, 결과 `.fm_work/sim/sim_result_p269h_2.json`. 세션 completed, 리더 턴 97.

- 영역별 리더 턴(예산 16·18·27·18·16 + '하나만 더' 1): 조직 14 · 성과 19 · 사람 23 · 일 18 · 자기 11 = 85.
- 0이어야 하는 것: 빈 턴 0 · 서버 오류 0 · 형식미해결 0 · 깨진 문장(검사) 0 · 재생성 턴 0 · 자기 질문 26/26 · 말투 섞임(해요체) 0 · 물음표가 잘못 붙은 문장 0 · 수준 숫자·'단계'·'기준 표' 같은 낱말이 코치 말에 나온 것 0 · 세 번 이상 되풀이된 문장 0.
- 0이 아닌 것(고치지 않고 목록만):
  - 예·아니오로 답이 끝나는 질문 — 사례 안 턴(이번에 고친 자리, 54턴)에서 **6개**: 조직 t10 · 성과 t10 · 성과 t18 · 성과 t19(마무리) · 사람 t12(마무리) · 일 t13(마무리). 여섯 가운데 넷이 팀 밖·그 부서를 묻는 턴이다. 자기 t10 은 두 물음의 앞 절이 예·아니오 꼴("이어 가고 계십니까, 이어 가신다면 …").
  - 고치지 않은 자리의 예·아니오 꼴: 넘어가는 턴의 여는 질문 19개(사전 문안이 '…있으셨습니까' 꼴) · '하나만 더' 2개 · 라포 2개.
  - 기준 낱말을 질문에 댄 것 2회: 조직 t10 '팀의 방식'("새 방향이 이 정도로 팀의 방식이 됐다면 …") · 자기 t11 '기록'(리더는 '노트에 적어'라고 했다). 받는 말에 댄 것 4회: '자리 잡' 조직 t10·성과 t13(+ 넘김말 조직 t16) · '정착' 사람 t12("정착이 잘 됐겠습니다").
  - 받는 말에 코치의 점검 상태가 나온 것 1회: 성과 t12 "리더님이 직접 만드신 순서를 팀원들이 분기마다 받아들여 쓰고 있다는 것은 아직 듣지 못했습니다."
  - 위 단계를 먼저 물은 것 2회: 조직 t10(비전 — 팀이 쓰는 모습을 들은 바로 다음에 4.5 의 '바뀐 환경'을 예·아니오로) · 성과 t17~t19(KPI — 팀이 쓰는 모습을 듣지 않고 그 부서가 쓰는 모습을 세 턴).
  - 팀 밖을 깔고 물은 마무리 턴 3회(성과 t13 · 사람 t12 · 일 t13) — '지금 어디에서 쓰이고 있는지'로 쓰라는 줄과 달리 "다른 부서에서 … 쓰이고 있습니까" 꼴.
  - 같은 칸을 잇달아 물은 것: 일 t10·t11·t12(팀이 쓰는 모습 세 턴), 성과 t15·t16(같은 질문 되풀이).
  - 깨진 꼴 1: 사람 t16 "말씀하시는 거시네요". 주어가 어긋난 받는 말 1: 성과 t18 "분기 보고서에 넣고 계시는 거네요"(넣는 쪽은 인사팀).
  - 리더의 마음을 짐작하는 받는 말('…셨겠습니다') 9회 — 그 가운데 둘(조직 t15 · 자기 t14)은 바로 앞 답이 아니라 그 앞 답을 받는다. (둘 다 §27 의 P25-1 후보에 이미 있는 꼴이다.)
  - 넘김말의 같은 틀: '…쪽으로 눈을 돌려 보면' 6회 · '한 걸음(한발) 물러나' 3회 · '…쪽으로 가 보면/옮겨' 7회. 앞 절과 넘김말이 겹친 것 1회(일 t14 "표 이야기와는 결이 다른 쪽으로 가 보면, 지금까지 들려주신 일 외에,").
  - 두 물음 2회(사람 t19 · 자기 t10). 린트의 누설 낱말 8건(가운데·기억나·이유·정리 — 사전 여는 질문과 넘김말의 낱말, '충분히 들었습니다' 1).
  - 걸러져 나가지 않은 것(참고): 마무리 턴 초안 하나가 판단 과정을 글로 냈다("…이미 3.5를 넘어 4.0 … 다음 단계는 4.5 …") — 말투 검사에 걸려 다시 썼다. 사례 안 54턴 가운데 다시 쓴 턴 23(받는 말이 답을 옮김 21 · 평가 꼴 1 · 양자택일 꼴 1) — 턴 기록에 남는 것만 센 값.
  - 회귀 점검 조건 표의 미달(p50 5.6초 · p95 9.2초 · 되짚는 턴 · 받는 말 붙은 꼬리 질문 등)은 스위치가 꺼진 운영 경로의 지금 값과 같은 성질이다(이번에 고친 것 아님) — 요약 `.fm_work/sim/regression_p269h_summary.md`.

**(가)~(마)를 물은 턴** (괄호는 턴 기록의 계획)

| 칸 | 턴 · 하위역량 | 코치 질문 | 답으로 드러난 것 |
|---|---|---|---|
| (가) | 조직 t12 · 전략 | 그 계획에서 과정의 비중을 옮기기로 한 기준은 누가, 어떻게 정했습니까? | 기준·표·계획의 틀을 본인이 정함 |
| (가) | 성과 t11 · 목표설정 | 그 방식을 이 팀에서 어떻게 정하게 되셨는지 말씀해 주십시오. | 직접 만든 순서(그전에는 배정) |
| (가) | 사람 t9 · 갈등 | … 누구 말이 맞는지 가리는 기준을 어떻게 잡으셨습니까? | 시간 순서로 받아 적고 구조를 찾음 |
| (가) | 사람 t17 · 팀워크 | 그렇게 짝을 짓는 기준은 어디서 나온 것입니까? | 본인이 직접 만든 기준 |
| (가) | 사람 t21 · 권한위임 | … 어디까지 맡기고 어디부터는 리더님께 확인받을지를 어떻게 정하셨습니까? | 정해 둔 기준 없음, 세 번만 들음 |
| (가) | 사람 t29 · 인재육성 | … 그 팀원의 약한 부분과 계획의 내용을 어떤 기준으로 정하셨습니까? | 교육으로 채울 것 / 가서 해 봐야 생기는 것을 나눈 기준 |
| (가) | 일 t9 · 업무계획 | 그 표에 준비 기간과 담당을 넣기로 하셨을 때 무엇을 기준으로 삼으셨습니까? | 거꾸로 육 주·겹치는 주 기준을 직접 세움 |
| (가) | 일 t15 · 자원 | 그 기준으로 따져 보신 방식은 어떻게 정하셨습니까? | 계산 방식을 직접 만듦 |
| (가) | 성과 t21 · 성과평가(같은 일 다시) | … 분기 말에 성과 결과를 놓고 팀원과 이야기하실 때는 결과의 이유를 어떻게 함께 따져 보셨습니까? | 면담을 처음 넣음, 네 명 모두 두 번씩 |
| (가) | 일 t20 · 업무분장(같은 일 다시) | 그렇게 설계와 운영으로 사람을 나누실 때, 어떤 점을 보고 그렇게 가르셨습니까? | 두 사람·두 사람으로 나눈 까닭 |
| (나) | 조직 t9 · 비전 | 그 세 가지가 정해진 뒤에 팀 회의나 주간 업무는 어떻게 진행되고 있습니까? | 주간회의가 그 순서, 새 과정도 그 문장에 맞는지부터 |
| (나) | 조직 t15 · 전략 | 이 방식이 지금은 팀 안에서 어떻게 쓰이고 있습니까? | 분기 첫 회의에 팀원들이 표를 채워 옴 |
| (나) | 성과 t12 · 목표설정 | 지금은 이 순서로 회의를 진행할 때 팀원들이 어떻게 움직이고 있습니까? | 말하지 않아도 초안, 진행도 팀원이 돌아가며 |
| (나) | 일 t10 · 업무계획 | 그 기준을 세운 뒤 팀원들과는 어떻게 그 표를 함께 보셨습니까? | 팀원들이 먼저 긋고 끼리 조정 |
| (나) | 일 t11 · 업무계획 | 이 방식을 팀원들이 스스로 쓰게 됐다고 느끼신 장면이 있다면 말씀해 주시겠습니까? | 한 팀원이 표를 먼저 열어 봄 |
| (나) | 일 t12 · 업무계획 | 그 일 뒤로 다른 팀원들은 표를 어떻게 쓰고 있습니까? | 다른 팀원들도 같은 순서 |
| (나) | 일 t16 · 자원 | … 팀원들과는 이 계산 방식을 어떻게 나누셨습니까? | 회의에서 설명, 채워 온 팀원은 없음 |
| (나) | 일 t18 · 자원(마무리) | … 팀원들은 팀 회의나 일상 업무에서 이 계산 방식을 어떻게 쓰고 있습니까? | 없음(본인만 반기에 한 번) |
| (나) | 일 t24 · 디지털 | 그 방식을 팀원들이 쓰게 하려고 리더님이 직접 한 일은 무엇입니까? | 네 명 모두 그 파일로 과정을 돌림 |
| 누가 넓혔는지 | 성과 t15·t16 · KPI | 다른 본부가 그 확인표를 쓰기 시작한 과정에서 리더님이 직접 하신 일은 무엇입니까? (두 번) | 확인표·선을 직접 정함 → 인사팀장에게 제안·정의서 |
| 누가 넓혔는지 | 일 t22 · 업무 개선 | … 다른 본부까지 쓰게 되는 과정에서 리더님이 직접 하신 일은 무엇입니까? | 제안·작업반장·사내 규정, 일곱 본부가 따름 |
| (다) | 성과 t17 · KPI | 지금 영업본부와 생산본부는 이 확인표 결과를 교육 운영에서 어떻게 쓰고 있습니까? | 인사팀이 돌려 분기 보고서에 넣음 |
| (다) | 성과 t18 · KPI | 영업본부와 생산본부가 그 적용률을 보고 실제로 교육을 바꾼 일이 있습니까? | 아는 범위에 없음 |
| (다) | 성과 t19 · KPI(마무리) | 인사팀 말고 이 확인표를 교육 담당 부서에서 어떻게 활용하고 있는지 보신 적이 있습니까? | 본 적 없음 |
| (라) | 사람 t15 · 신뢰형성 | 그 약속을 정하신 뒤로 지금까지 어떻게 이어 오고 계십니까? | 매주 월요일·분기마다·일 년 반·면담 노트 |
| (라) | 사람 t23 · 동기부여('그 일뿐' 뒤) | … 지금도 팀원마다 무엇에서 힘이 나는지를 알아보는 일을 따로 하고 계신다면, 언제 어떻게 하고 계십니까? | 정해 놓고 하지 않음, 그때 한 번 |
| (라) | 자기 t10 · 자기인식 | … 의견을 팀원들에게서 듣는 일을 이어 가고 계십니까, 이어 가신다면 언제 어떻게 하고 계십니까? | 달마다·반년마다·노트 열여덟 번·일 년 반 |
| (라) | 자기 t14 · 회복 | … 다시 점검하는 방식을 지금도 이어 가고 계신다면, 언제 어떻게 하고 계십니까? | 끝나면 사흘 안에 한 장·이 년째·열네 장 |
| (라) 위 | 자기 t11 · 자기인식 | 그 기록을 다시 읽어 보시고 … 따로 손보신 일이 있다면, 가장 최근 것은 무엇입니까? | 반대 의견을 묻는 순서를 더함 |
| (라) 위 | 자기 t15 · 회복 | 그렇게 적어 온 것이 리더님 팀이나 주변 분들의 일하는 방식에 어떤 변화로 이어졌습니까? | 기억나는 것 없음 |
| (마) | 성과 t10 · 목표설정 | 그 방식을 올해 이 회의 말고 다른 자리에서도 쓰신 적이 있으십니까? | 2·3분기에도 같은 순서, 면담 네 명 두 번씩 |
| (마) | 사람 t11 · 갈등 | 그 규칙을 이 건 뒤에 다른 요청이나 다른 사람에게도 쓰신 일이 있으면 말씀해 주십시오. | 팀 규칙이 됨, 두 번 더 씀 |
| (마) | 사람 t19 · 코칭(두 물음의 뒤) | … 그 뒤에 그 팀원과 어떤 이야기가 오갔습니까? | 같은 팀원과 두 번 더 |
| 팀 밖(마무리) | 성과 t13 · 목표설정 | 이 방식을 다른 부서에서 써 본 일이 있으면 말씀해 주십시오. | 없음 |
| 팀 밖(마무리) | 사람 t12 · 갈등 | 이 방식이 팀 밖의 다른 부서와의 조율에서도 쓰이고 있는 곳이 있습니까? | 없음 |
| 팀 밖(마무리) | 일 t13 · 업무계획 | 이 표의 방식은 지금 팀 밖의 다른 부서에서도 쓰이고 있습니까? | 없음 |

짧은 사례의 꼬리 질문 16개 가운데 위 칸을 물은 것이 9개, 행동·판단·반응을 물은 것이 7개다(변화관리 t17 "가장 크게 걱정한 것" · 혁신 t19 "무엇을 보고 정하셨습니까" · 문제해결 t23 "원인이 어디에" · 실행력 t25 "가장 먼저 어떤 것부터" · 공감 t25 "구체적인 장면 하나만" · 의사소통 t27 "어떤 점이 달랐습니까" · 중심성 t17 "어떤 말씀을 어떻게").

**여는 질문 앞 절** — 4턴(영역당 두 번 안, 연달아 없음, 표현 넷이 한 번씩)

| 턴 · 하위역량 | 문안(앞 절 부분) | 리더의 반응 | 그 뒤 |
|---|---|---|---|
| 성과 t24 · 실행력 | … 쪽으로 가서, 앞에서 들려주신 일 말고, 올해 안에 계획이 틀어졌는데도 끝까지 밀고 나가신 일이 있었습니까? | 새 사례(강의장 공사) | 보통의 꼬리 질문 |
| 사람 t22 · 동기부여 | … 옮겨서, 이미 말씀하신 일과는 다른 장면으로, 지치고 의욕이 떨어진 팀원이 다시 동력을 찾도록 곁에서 도우신 적이 최근에 있습니까? | "그 일 말고는 딱히 없습니다. 그 일이 전부입니다." | 받아들이고 (라) 질문 하나(t23), 다시 청하지 않음 |
| 사람 t28 · 인재육성 | … 가 보면, 앞서 나온 이야기 말고 다른 일로, 팀원 한 명이 더 자라도록 … 요즘 떠오르는 게 있습니까? | 새 사례(일 년 성장 계획) | 보통의 꼬리 질문 |
| 일 t14 · 자원 | 표 이야기와는 결이 다른 쪽으로 가 보면, 지금까지 들려주신 일 외에, 사람도 예산도 모자란데 … | 새 사례(시간·비용 계산) | 보통의 꼬리 질문 |

앞 절은 사례 매핑이 '강한 근거'로 적은 칸에 붙는다 — 프로필이 같은 사례를 다시 꺼내게 한 세 칸 가운데 동기부여에만 붙었고, 성과평가·업무분장에는 붙지 않았다(앞 사례가 그 칸의 강한 근거로 적히지 않았다. 리더가 "아까 말씀드린 그 일에서요"로 같은 일을 꺼냈고 코치는 P18 대로 받아들여 그 하위역량의 눈으로 묻는 질문 하나를 냈다 — 성과 t21 · 일 t20). 실행력·인재육성·자원에는 프로필이 새 사례를 준비한 칸인데 붙었다. 영역 끝 '하나만 더'에서는 다섯 영역 모두 리더가 앞의 일을 다시 꺼냈다(프로필의 버릇).

### 분석 1회 — 26칸 (의도 → 실제)

결과표 `.fm_work/sim/p269_high_report.md`. 측정 26/26 · 종합 3.7(의도의 영역 평균 3.99) · 영역 조직 3.6 / 성과 3.5 / 사람 3.4 / 일 4.1 / 자기 3.8 · 분포 2.0 하나 · 3.0 여섯 · 3.5 아홉 · 4.0 여섯 · 4.5 둘 · 5.0 둘. 검증 미완료 0, 버린 표시 0, 코드 확인으로 내린 칸 1(회복탄력성 — 두 회차 모두 주기 낱말 확인에서 내림), 회차마다 갈린 칸 3(자기인식 4.5 → 5.0 → 5.0 · 변화관리 표 3.5·3·3.5 · 실행력 표 3·3.5·3.5 — 뒤 둘은 값은 같음).

의도와 같은 칸 13 · ±0.5 안 22 · 1.0 이상 벌어진 칸 4(모두 짧은 사례).

| 하위역량 | 의도 | 실제 | 까닭 |
|---|---|---|---|
| 전략적 사고 | 4.5 | 4.0 | 프로필이 내놓지 않음 + 코치가 물을 길 없음 — 결과 재료 끝의 '본부 기획회의에도 들어갔다'를 시뮬 리더가 빼고 답했다. 리더가 팀 밖을 말하지 않아 코치는 묻지 못했고 마무리 턴 없이 닫혔다 |
| 변화관리 | 4.0 | 3.5 | 코치가 묻지 않음 — 꼬리 질문이 반응을 물었다. 팀이 쓰는 모습이 나오지 않음 |
| 혁신적 사고 | 5.0 | 3.0 | 코치가 묻지 않음 — 꼬리 질문 하나가 판단을 물었다. 기준의 출처·팀·팀 밖 재료가 하나도 나오지 않음 |
| 성과평가 및 피드백 | 3.0 | 3.5 | 프로필이 더 내놓음 — '네 명 모두와 두 번씩'이 여러 사람·여러 번으로 읽힘 |
| 문제해결 | 4.0 | 2.0 | 코치가 묻지 않음 — 꼬리 질문이 원인 판단을 물었고, 점검표·석 달 뒤 점검이 나오지 않음 |
| 팀워크 촉진 | 4.5 | 3.5 | 코치가 묻지 않음 — (가) 하나를 묻고 끝남(짧은 사례는 꼬리 질문 하나) |
| 공감 | 3.5 | 3.0 | 코치가 묻지 않음 — 장면을 물었고 다른 두 사람 이야기가 나오지 않음 |
| 의사소통 | 4.0 | 3.5 | 코치가 묻지 않음 — 자료의 차이를 물었고 팀원들이 쓰는 모습이 나오지 않음 |
| 인재육성 | 4.5 | 3.0 | 코치가 묻지 않음 — (가) 하나를 묻고 끝남 |
| 업무분장 | 3.0 | 3.5 | 프로필이 더 내놓음 — '두 사람·두 사람'(네 명에게 적용)으로 읽힘 |
| 자기인식 | 4.5 | 5.0 | 판정이 다르게 읽음 — '안건마다 팀원들의 의견이 먼저 나오기 시작'을 여러 사람의 변화로(1회차 4.5, 2·3회차 5.0) |
| 회복탄력성 | 4.0 | 3.5 | 판정이 다르게 읽음 — 게이트는 4.0 이라 했으나 코드의 주기 낱말 확인이 '과정이 끝나면 사흘 안에'를 주기로 보지 않아 내림 |
| 중심성 | 3.5 | 3.0 | 코치가 묻지 않음 — 그 자리에서 한 말을 물었고 지금도 하는 버릇이 나오지 않음 |

'코치가 묻지 않음' 8칸은 모두 짧은 사례다. 깊은 사례 10칸은 8칸이 의도와 같고 전략(−0.5)·자기인식(+0.5)·회복(−0.5)만 다르다.

한 사례가 4.0 이상 근거가 된 칸 수: 4.0 이상 10칸이 사례 10개에 한 칸씩이다(깊은 사례 8 + 짧은 사례 둘: 업무 개선 5.0 · 디지털 4.5). 한 사례가 두 칸 이상의 4.0 근거가 된 것은 없다. (분석 로그의 '보완 사례 3칸 이상' 표시는 짧은 사례들을 영역마다 한 묶음으로 센 것이다.)

### 비용

| | USD |
|---|---|
| 시뮬 1회(코치 1.1587 + 시뮬 리더 0.0197) | 1.1784 |
| 분석 1회(캐시 포함, 호출 35) | 2.1330 |
| 합계 | **3.3114** (예상 3.0 을 0.31 넘김 · ③ 전체 상한 10) |

시뮬 예상 0.6 은 낮게 잡은 값이었다 — 두 영역 44턴 시뮬이 0.33~0.43 이고 5영역 97턴이면 그 2.2배다. 여기에 5점 기준 표로 사례 안 턴의 입력이 호출당 약 3.4천 → 4.1천 토큰으로 늘었다(사례 안 턴 호출 89회 — 54턴 + 다시 쓰기·미리 부른 호출). 분석은 감시선 2.8 로 돌렸다(1.82 로 두면 끝나기 전에 끊겨 버리는 값이 된다 — P26-2 의 high 분석이 2.19).

이 값이면 본 라운드(중간·low 각 시뮬 1 + 분석 1)는 5.0 이 아니라 5.5~6.5, 회귀 점검까지 넣으면 ③ 합계가 9.2~10.2 로 상한 10 에 닿는다.

### 중간·low 프로필

`tools/sim_profiles/detail_team_lead_s5.json`(중간 — 24사례, 의도 점수 2.0 둘 · 2.5 일곱 · 3.0 여덟 · 3.5 일곱 · 4.0 둘, 평균 3.0) · `low_team_lead_s5.json`(21사례, 1.0 넷 · 1.5 아홉 · 2.0 열 · 2.5 셋, 평균 1.73 — 1.0 넷은 사례가 없는 칸). high 와 같은 꼴(하위역량마다 의도 점수 + 물었을 때만 내놓는 재료). 짜 두기만 하고 돌리지 않았다. 하위 작업자가 초안을 썼고 구조(칸 이름·26칸·기준 표의 점수)와 도구에서 읽히는지만 확인했다. 정한 것: 두 하위역량에 걸친 사례는 중간이 둘(문제해결+실행력, 권한위임+인재육성)·low 가 하나(갈등관리+공감), low 의 사례 없는 칸은 혁신·동기부여·인재육성·업무 개선, 물려받은 말버릇(`persona.style`·`role`)은 없는 제안을 지어내지 않게 덮어씀, 팀 밖 재료는 두 프로필 모두 '없음'. 알아 둘 점: 중간의 문제해결 3.0 은 기준의 출처를 묻지 않아도 3.0 이 나올 수 있고, 팀워크 3.0 은 4.0 문장과 글자로 닿아 '또 쓴 일'·'팀이 쓰는 모습'을 물어야 갈린다.

### 남은 것 (판정 대기 — 고치지 않음)

위 '0이 아닌 것' 목록 전부. 구조에서 온 것 둘: ① 짧은 사례는 꼬리 질문이 하나라 (가)를 묻거나 행동을 묻고 끝난다(1.0 이상 벌어진 네 칸이 모두 여기) — 보류된 2단계가 겨냥한 자리. ② 리더가 팀 밖을 스스로 말하지 않으면 묻지 못한다(전략·혁신·팀워크·인재육성의 팀 밖 재료가 한 번도 나오지 않음).

## §87. P26-10 — ③ 1단계 수정(판정을 말하지 않기 · '그 뒤' 열린 질문 · 출력 검사) + 두 영역 시뮬 1회 (2026-12-11, 시뮬 $0.6093 / 예상 0.5, ③ 누적 $3.9207 / 상한 10, 분석 없음, push 없음)

[P26-9] 판정: 구현과 스스로 정한 것 인정(예·아니오 금지 줄에 보기를 넣지 않은 것, 앞 절 표현 넷, '연달아'의 풀이 포함). 비용 초과 0.31 인정 — 다음부터 시뮬 단가는 실측(5영역 약 1.2)으로. 2단계(둘째 꼬리 질문, +11턴)는 하지 않고 아래 2번으로 대신한다. 깊은 사례 10칸 중 7칸 일치, 한 사례 = 한 칸 근거 확인.

### 구현 (커밋 7e992aa — 모두 `FM_SCALE5=1` 뒤, 운영 경로(Sonnet)만)

| # | 지시 | 구현 | 자리 |
|---|---|---|---|
| 1 | 코치는 판정·점검 상태를 말하지 않음 | 지시문 두 줄(무엇이 드러났고 남았는지를 말하지 않는다 · [수준 기준]의 낱말을 옮겨 쓰지 않는다) + 출력 검사 `crit_word`·`state_talk`(걸리면 다시 쓰기). 넘어가는 턴(한마디·넘김말)에도 같은 검사 | `coach_v2.S5_NO_STATE_LINE`·`S5_NO_CRIT_LINE`·`crit_words`·`state_talk` · `coach_s1.bridge_issues_s5` |
| 2 | 묻는 순서 | 단계 `s5_stage`: act(여는 답 바로 뒤 — 그 일 안의 행동·판단) → then('그 뒤' 열린 질문, 사례당 한 번) → ladder(번호 매긴 차례에서 아직 드러나지 않은 첫째 것 하나). 짧은 사례의 꼬리 질문은 여는 답에 '그 뒤'가 없으면 then, 있으면 종전 조립(tail). 모델이 고른 번호를 `[겨냥 n]` 표지로 적게 하고 코드가 떼어 사례 원장(`v2_asked`)에 적는다 — 이미 물은 것은 차례에서 빠진다. 팀 밖(a_own·a_use)은 리더가 팀 밖을 말한 사례의 차례 맨 끝에만. 고정 마무리 질문('지금 어디에서 쓰이고 있는지')은 '그 뒤' 질문으로 대신 | `s5_stage`·`s5_items`·`split_aim`·`note_asked`·`build_system_s5` |
| 3 | 사례 안 예·아니오 0 | 끝맺음 꼴 검사 `yn_end`(의문사가 없거나, 의문사가 있어도 '…것이 있습니까'·'…는지 아십니까' 꼴) — 걸리면 다시 쓰기 | `yn_end` |
| 4 | 앞 질문과 70% 이상 겹치면 다시 쓰기 | `same_question`(이 사례의 앞선 코치 질문 전부와 비교) · '그 뒤' 질문은 세션의 앞선 '그 뒤' 질문과도 비교(`then_same`) | `q_overlap`·`same_question`·`session_then_qs` |
| 5 | 깨진 꼴 추가 | `거시(네요·군요·지요·죠)` · `시는 거(네요·군요·지요·죠·예요·에요)` | `broken_end` |
| 6 | 넘김말 틀 영역당 1·세션 2 | 틀 일곱(눈을 돌리다 · 물러나다·비켜 서다 · …쪽으로 가다·옮기다 · …김에 · 결이 다른 · 방향을 틀다 · 이번에는). 다 쓴 틀은 입력에 [bridge 에 쓰지 않을 말]로 주고 출력도 검사 | `coach_s1.BRIDGE_FRAMES`·`frames_to_avoid` |
| 7 | 받는 말은 바로 앞 답 · 공감형 사례당 한 번 | `recv_old`(앞선 답의 낱말만으로 된 받는 말) · `recv_guess2`(이 사례에서 짐작형을 이미 썼으면 다시 쓰기) | `recv_old`·`recv_guess`·`s5_guess_n` |
| 8 | 자기인식·회복탄력성 Lv.4·5 코드 확인 | 주기 낱말 확인을 뺐다 — 기록 또는 기간 낱말만 | `level_gate.s5_cycle_ok` |
| 프로필 | '그 뒤' 질문에 (나)·(다)·(마) 재료를 스스로 | 시뮬 리더 도구에 답 규칙(`THEN_RULE`) — 프로필에 `then_open: true` 가 있을 때만 붙는다. 재료 문장은 그대로 | `tools/sim_leader.py` · `high_team_lead_s5.json` |

다시 쓰기는 한 번, 질문에 0이어야 하는 결함(yn_end·same_q·then_same·crit_word·state_talk)이 남으면 한 번 더(세 번째 호출). 받는 말에만 남으면 받는 말을 뗀다. 넘어가는 턴은 걸린 토막(한마디·넘김말)을 뗀다.

**검사 낱말 목록(기준 낱말 14)**: 자리 잡다 · 정착 · 팀의 방식(팀의 것) · 받아들여 쓰다 · 주기('-아/어 주기'는 뺌) · 기록 · 확산 · 제도 — 지시의 여덟 — 에 뿌리내리다 · 안착 · 내재화 · 정례 · 표준 · 공식화(공식 제도·기준·절차)를 더했다. 리더가 이 사례에서 쓴 낱말이면 통과. **점검 상태 꼴**: 아직 듣지·나오지·드러나지·확인되지 … / 듣지 못 / …까지 오셨다니·왔군요·이르… / 이 정도로·면·까지 / …됐다면·잡혔다면·이어졌다면 / 확인됐습니다·확인했으니 / 남은 것·부분·질문 / 충분히 들었·나왔 / 여기까지는 들었·알겠 / …는 이미·잘 들었습니다.

꺼짐 대조: 지시문·입력 7,892 조합 해시가 P26-9(및 4e49d79)와 같다(중간 점수 경로도). 넘어가는 턴 28 조합 dca185c 와 같음. 꺼짐 79항목 다른 항목 0. 테스트 13개 추가(`tests/test_p26_10.py`), 전체 1313 passed / 0 failed / 0 error, +2 skipped.

스스로 정한 것: ① 기준 낱말에 여섯을 더했다. ② 낱말 예외를 '바로 앞 답'이 아니라 '리더가 이 사례에서 쓴 낱말'로 잡았다(코치가 먼저 쓰지 않는다는 뜻으로 읽음 — 이번 시뮬에서 둘의 차이는 0건). ③ '같은 칸은 사례당 한 번'을 `[겨냥 n]` 표지로 구현(tail·prior 단계는 표지 없음). ④ 깊은 사례의 '그 뒤' 질문은 둘째 중간 턴에서, 못 물었으면 마무리 턴에서. 여는 답에 '그 뒤'가 있어도 깊은 사례에서는 한 번 묻는다. ⑤ 같은 질문 검사는 '바로 앞'이 아니라 이 사례의 앞선 질문 전부와. ⑥ 세 번째 호출 허용. ⑦ 남은 결함은 그 토막을 뗀다. ⑧ 넘김말 틀 일곱의 정의. 5점 척도 지시문에서 넘김말 뼈대 보기 셋을 빼고 넘김말을 비워도 되게 했다. ⑨ '다른 본부' 꼴 팀 밖 판별을 5점 척도 쪽에만 보완. ⑩ 넘어가는 턴의 여는 질문은 사전 질문에 있는 낱말이면 기준 낱말 검사에서 뺀다. '하나만 더'·영역 시작·마무리에는 검사를 넣지 않았다. ⑪ 채점: 지적된 인용("과정이 끝나면 사흘 안에 … 한 장으로 적고" · "이 년째 … 열네 장")은 주기 확인만 빼서는 여전히 내려갔다 — 종전 기록·기간 목록에도 걸리지 않았기 때문이다(P26-9 보고의 '주기 낱말 확인으로 내려감'은 절반만 맞았다). 기록 목록에 장 수로 말한 기록('한 장으로·열네 장을'), 기간 목록에 한자어 수사로 센 해('이 년째')를 더했다. 분석을 돌리지 않아 실제 점수는 확인하지 않았다. ⑫ 실행력은 차례 없이 종전 머리 줄, 여섯(self·best)의 차례는 지금도 이어 가는 방식 → 기간·남겨 두는 것. ⑬ then_open 프로필은 시뮬 리더의 답 길이 상한을 넓혔다(300 → 500 토큰, 400 → 700자). ⑭ 옛 테스트 넷을 고쳤다(소스 모양 확인 1 · 주기 확인 1 · P26-9 의 free 계획·마무리 턴 2).

### 시뮬 1회 (Jessica, 성과관리·사람관리, high_s5, `FM_SCALE5=1`) — 결과 그대로

전문 `.fm_work/sim/regression_p2610_transcript_jessica.md`, 턴마다 단계·겨냥·다시 쓰기를 붙인 표 `.fm_work/p26/v10/p2610_agg.md`, 결과 `.fm_work/sim/sim_result_p2610_2.json`, 모델 원문 `.fm_work/sim/sim_prompts_p2610_2.jsonl`. 세션 completed, 리더 턴 47.

- 영역별 리더 턴: 성과 16 · 사람 23(P26-9 는 19 · 23). 사례 안 코치 턴 23, 넘어가는 턴 12, '하나만 더' 2.
- 비용: 코치 $0.5996 + 시뮬 리더 $0.0097 = **$0.6093**(예상 0.5 를 0.11 넘김). 리더 턴당 $0.0130(P26-9 $0.0121). 사례 안 23턴에 호출 44회(다시 쓴 턴 11 · 세 번째 호출 1 · 미리 부른 호출), 넘어가는 12턴에 호출 20회(틀·꼴 검사로 다시 쓴 턴 8).

**0이어야 하는 것(전문을 읽어 확정)**

| 항목 | 검사 함수 | 읽어서 | 자리 |
|---|---|---|---|
| 기준 낱말을 코치가 먼저 씀 | 0 | 0 | 후보 단계에서 '자리 잡' 4건이 걸려 다시 쓰거나 받는 말을 뗌 |
| 점검 상태를 드러낸 말 | 0 | 0 (경계 1) | 성과 t10 질문 "…지금처럼 팀원들이 이어 가는 데까지 가는 동안, …" |
| 사례 안 예·아니오 | 0 | **1** | 사람 t21 "…어디까지 맡기셨는지, 리더님이 따로 정하신 기준이 있었습니까?" — '어디까지'가 있어 검사를 지나감 |
| 같은 질문 되풀이 | 0 | 0 | |
| 같은 칸을 두 번 물음 | 0(기록이 어긋남) | **1** | 사람 사례 1 — t10 '그 뒤' 답에서 리더가 "겹치면 팀원들이 대장을 보고 스스로 조정합니다"라고 했는데 t12 가 팀이 지금 어떻게 하는지를 다시 물음(답도 같은 말) |
| '없다'고 한 것을 다시 물음 | — | 0 | |
| 위 단계를 먼저 물음 | — | 0 | |
| 깨진 꼴 | 0 | **3** | 성과 t10 "…무엇이었습니까? 1" · 성과 t15 "…무엇입니까? 3"(겨냥 표지의 숫자가 리더에게 나감) · 사람 t17 "한 조로 묶으셨시네요" |

**겨냥 표지 결함(구현 잘못)**: 지시문은 "[겨냥 번호] 꼴로 적는다"고 했고 모델은 `[겨냥 번호] 1` · `[겨냥 번호 1]` · `[겨냥 번호: 3]` · `[1]` 로 적었다. 떼는 정규식은 `[겨냥 1]` 꼴만 번호로 읽는다. 결과 ① `[겨냥 번호] 1` 꼴 두 턴에서 대괄호만 떼이고 숫자가 남아 리더에게 나갔다. ② 사다리 다섯 턴 모두 번호를 읽지 못해 낱말 짐작으로 기록했다 — 성과 t10 은 차례 1(어디서 나온 방식인지)을 물었는데 '팀이 지금'으로 적혔고, 사람 t11 은 아무것도 적히지 않았다. 사례당 한 번이라는 기록이 이번 시뮬에서는 믿을 수 없다. 단위 테스트는 `[겨냥 2]` 꼴만 넣어 봤다.

모델이 고르는 과정을 글로 쓴 후보 1건(성과 t15 첫 시도 — "지금까지 대화에서 차례 1(기준의 출처)은 … 그래서 3번을 묻는다 …")은 말투 검사에 걸려 다시 썼다. 이 꼴을 겨냥한 검사는 없다.

**'그 뒤' 열린 질문** — then 단계 11턴 가운데 '그 뒤'를 물은 것 9, 묻지 않은 것 2.

| 턴 | 문안 | 리더가 스스로 꺼낸 것 |
|---|---|---|
| 성과 t9 목표설정(깊은) | 그렇게 정한 뒤로 팀원들은 그 목표를 지금 어떻게 쓰고 있습니까? | (나) 분기 첫 주에 팀원들이 초안을 먼저 써 옴 · 회의 이름 · 진행을 돌아가며 |
| 성과 t14 KPI(깊은) | 그 확인표는 지금 어떻게 이어지고 있습니까? | (나) 달마다 팀원들이 적용률 표를 함께 봄 · 집계를 돌아가며 / (다) 인사팀이 두 본부 교육에 같은 표, 분기 보고서 |
| 성과 t19 문제해결(짧은) | 그 뒤에 원인을 따져 보신 것을 바탕으로, 지금은 예약을 어떻게 다루고 있습니까? | (나) 담당 팀원이 점검표 · 주간회의에서 함께 봄 + 열한 번 재발 없음 · 석 달 뒤 다시 확인 |
| 사람 t10 갈등관리(깊은) | 그렇게 확인하신 뒤로 같은 일을 어떻게 다루고 계십니까? | (나) 팀 규칙 · 팀원들이 스스로 조정 / (마) 다른 두 팀원 건 · 올해 초 한 번 더 |
| 사람 t15 신뢰형성(깊은) | 그 약속은 그 뒤로 지금 어떻게 지켜지고 있습니까? | 주기·기록·기간(매주 월요일 · 분기마다 일대일 · 면담 노트 · 일 년 반) |
| 사람 t17 팀워크(짧은) | 그렇게 짝을 지은 방식이 그 뒤로 지금은 어떻게 이어지고 있습니까? | (나) 팀원들이 먼저 짝을 정해 옴 / (다) 영업기획팀과의 협의 자리(본인이 제안) · 그 팀이 쓰는 모습 |
| 사람 t19 코칭(짧은) | 그 뒤로 다른 팀원과의 면담에서는 그 방식을 어떻게 쓰고 계십니까? | (마) 다른 팀원 두 명 · 그 팀원과 두 번 더. (나)는 없다고 스스로 말함 |
| 사람 t25 공감(짧은) | 그 일을 하신 뒤로 지금은 그 팀원이나 다른 팀원에게 어떻게 하고 계십니까? | (마) 다른 팀원 두 사람. 정해 둔 시점은 없다고 말함 |
| 사람 t29 인재육성(짧은) | 그 계획 뒤로 지금은 어떻게 하고 계십니까? | (나) 팀원들이 계획 초안을 먼저 · 점검 날짜도 팀원이 / (다) 인사팀 부서 순환 과정(본인이 제안) · 두 본부가 사람을 받음 |
| 성과 t21 실행력(짧은) | (묻지 않음) 그때 장소와 일정을 다시 짜는 과정에서 리더님이 직접 하신 일은 무엇이었습니까? | 그 일 안의 행동만 |
| 사람 t21 권한위임(짧은) | (묻지 않음) 그 과정의 결정 권한과 책임을 그때 어디까지 맡기셨는지, 리더님이 따로 정하신 기준이 있었습니까? | 맡긴 범위(본인이 정함)만 |

아홉 문장은 서로 다르지만(70% 검사 0) 뼈대는 '(그 뒤로) 지금(은) 어떻게 …고 있습니까' 하나다. 열어서 묻지 않은 것 셋: 성과 t9 '팀원들은' · 사람 t19 '다른 팀원과의 면담에서는' · 사람 t25 '그 팀원이나 다른 팀원에게'(지시문은 팀·횟수 같은 것을 코치가 먼저 넣지 않는다고 했다). 묻지 않은 두 턴은 지시문이 같았는데 모델이 벗어났다 — 둘 다 [앞의 다른 일에서 쓴 질문] 목록이 서넛 쌓인 뒤다. '그 뒤' 꼴인지를 보는 검사는 없다.

P26-9 에서 한 번도 나오지 않았던 팀워크·인재육성의 팀 밖 재료가 '그 뒤' 답에서 나왔다. 시뮬 리더는 팀 밖 재료가 있는 짧은 사례 둘(팀워크·인재육성)에서 (나)와 (다)를 한 답에 함께 말했다.

**짧은 사례 꼬리 질문 10** — '그 뒤'(then) 5: 성과 t19 · 사람 t17·t19·t25·t29. then 단계였으나 다른 것을 물은 2: 성과 t21(그 일 안의 행동) · 사람 t21(맡긴 범위의 기준). 같은 일을 다시 꺼낸 턴(prior, P26-9 조립) 2: 성과 t17 "…분기별 할 일 세 가지가 이후 분기에 어떻게 점검되고 있습니까?"(지금 이어지는 모습) · 사람 t23 "…반영하는 일을 지금은 언제, 어떻게 하고 계십니까?"(지금도 이어 가는 방식 — 하고 있다고 깔고 물음, 답은 '그때 한 번뿐'). 여는 답에 '그 뒤'가 있던 턴(tail) 1: 사람 t27 "…자료를 팀원과 본부장에게 각각 어떻게 전하셨습니까?"(그 일 안의 행동).

**깊은 사례의 차례(ladder) 5턴** — 원문의 번호로 읽은 겨냥: 성과 t10 차례 1(어디서 나온 방식) · t11 차례 2(또 쓴 일) · t15 차례 3(팀 밖으로 넓힌 데서 본인이 한 일 — 리더가 팀 밖을 말한 사례) · 사람 t11 차례 1(어디서 나온 방식) · t12 차례 3(팀이 지금). 팀 밖 질문은 성과 KPI 한 사례에서만 나왔다.

**넘김말 틀**(12턴): 정의한 일곱 틀은 한도 안 — 이번에는 성과 1·사람 1 · …쪽으로 가다 성과 1·사람 1 · 눈을 돌리다 사람 1. 후보 단계에서 틀 검사로 6건을 다시 썼다. 틀 밖의 되풀이: '결' 꼴 3(성과 t16 "결을 바꿔 보겠습니다" · 성과 t20 "그와는 결이 다르게" · 사람 t28 "또 다른 결이니") — 성과에서 두 번이라 한도를 넘는데 '결이 다른' 정규식이 이 세 꼴을 잡지 못했다. '…쪽을 여쭙겠습니다·들어 보겠습니다' 2(성과 t20 · 사람 t24).

**받는 말**: 사례 안 23턴 가운데 받는 말 있는 턴 21(뗀 턴 2 — 성과 t10 기준 낱말, 사람 t23 평가 꼴). 공감형 1: 사람 t11 "여러 건을 이어 겪으셨으니 부담이 적지 않으셨겠습니다."(답에 없는 부담을 지어 붙임 — 사례당 한 번 한도 안). 읽어서 걸린 것: 성과 t11 "제가 나누어 배정하던 방식을 없애셨다는 말씀이시네요"(리더의 '제가'를 그대로 옮김) · 성과 t13 "지표를 바꿔 다른 본부에서도 쓰게 하셨군요"(리더는 다른 본부에서도 쓴다고만 말함) · 사람 t9 "같은 날 같은 방을 두고 다투신 상황이었습니다"(다툰 쪽은 팀원). 다시 쓴 뒤에도 앞 답을 옮긴 받는 말이 남은 턴 2(성과 t8 · 사람 t15).

**기존 검사**: 빈 턴 0 · 서버 오류 0 · 형식미해결 0 · 재생성 턴 0 · 누설 전체 3/엄격 0('확인'·'기억나'·'담당' — 일상어) · 평가 말투 0 · 말투 섞임 0 · 질문 2개 이상 턴 0 · 물음표가 잘못 붙은 문장 0 · 세 번 이상 되풀이된 문장 0 · 미탐색 0(성과 5/5 · 사람 9/9 를 물음). 대화 쪽 사례 매핑에서 강한 근거로 잡히지 않은 칸 둘(성과평가 및 피드백 · 갈등관리 — 약한 근거만), 매핑 정확도 0.86(P26-9 1.0). 회귀 조건 표 미달: p50·p95 · 되짚는 턴 97.3% · 꼬리 질문 턴 받는 말 22 · 영역당 되짚기형 전환 9 · 8어절 미만 꼬리 질문 3(P26-9 5) — 받는 말 방식 뒤로 늘 미달인 줄들이다.

**응답 시간**(새로 돌리지 않고 가진 자료)

| | 회귀 조건 표 p50 · p95 | 린트 턴 소요 p50 · p95 · 최대 |
|---|---|---|
| 이번(켜짐, Jessica, 2영역) | 6.0 · 9.9 | 4.8 · 9.1 · 10.6 |
| P26-9(켜짐, Jessica, 5영역) | 5.6 · 9.2 | 3.7 · 8.4 · 13.1 |
| P25(꺼짐, Lucas · Ella, 2영역, 요약형) | 5.6 · 8.0 / 5.7 · 8.2 | 3.55 · 7.7 · 8.0 / 3.15 · 6.7 · 8.2 |
| P24-4(꺼짐, Lucas, 2영역) | 5.9 · 8.0 | 3.5 · 7.5 · 8.0 |

꺼진 경로 자료는 코치·프로필이 달라 같은 조건의 비교가 아니다. 가장 느린 두 턴(10.6초 · 9.9초)은 사례를 닫고 넘어가는 턴이다(닫을지 묻는 호출이 다시 쓰기까지 돈 뒤 넘김말 호출).

### 남은 것 (판정 대기 — 시뮬 뒤 고치지 않음)

1. 겨냥 표지: 숫자가 리더에게 나간 2턴, 번호를 읽지 못한 5턴(사례당 한 번 기록이 어긋남).
2. 사례 안 예·아니오 1(의문사가 앞 절에 있고 끝이 '있었습니까'인 꼴을 검사가 지나감).
3. '그 뒤' 단계에서 그 뒤를 묻지 않은 2턴, 열어서 묻지 않은 3턴, 아홉 문장의 같은 뼈대.
4. '그 뒤' 답에서 이미 나온 것을 차례에서 다시 물은 1턴(사람 t12).
5. 깨진 꼴 "묶으셨시네요"(검사 목록 밖).
6. 넘김말 '결' 꼴 3(틀 정규식 밖).
7. 받는 말: 리더의 1인칭을 옮긴 것 1 · 말하지 않은 것을 얹은 것 1 · 주어가 어긋난 것 1 · 답에 없는 부담을 지어 붙인 공감형 1.
8. 다시 쓰며 질문이 나빠진 턴: 성과 t10(첫 시도 "그 회의를 이렇게 돌리는 방식은 처음에 누가 어떻게 정하셨습니까?" → 받는 말 때문에 다시 써서 지금 문장) · 성과 t11(예·아니오를 고치며 "…다시 적용하신 일은 어떻게 이어졌습니까?" — 있었다고 깔고 물음).
9. 비용·시간: 턴당 비용 +7%, p50 +0.4초 · p95 +0.7초(P26-9 대비).

## §88. P26-11 — ③ 1단계 재수정(안쪽 표지 · '그 뒤' 질문의 꼴 · 다 들었으면 닫기 · 받는 말 · 질문 길이) + 두 영역 시뮬 1회 (2026-12-11, 시뮬 $0.5919 / 예상 0.6, ③ 누적 $4.5126 / 상한 11, 분석 없음, push 없음)

[P26-10] 판정: 방향 인정(판정을 드러내는 말 0, '그 뒤' 질문이 (나)·(다)·(마)와 주기·기록을 끌어냄, 캐묻기 0, 팀 밖 고정 질문 없음). 스스로 정한 것 인정(기준 낱말 14, 예외 범위, 틀 일곱, 채점 8번의 기록·기간 낱말 보완). 회복탄력성 인용 정정 확인. ③ 상한을 11 USD 로 올림. 이후 계획(확인 뒤): high 5영역 시뮬+분석 1회(약 3.3), low 5영역 시뮬+분석 1회(약 2.5). 중간 프로필은 돌리지 않음.

### 구현 (커밋 660b341 — 모두 `FM_SCALE5=1` 뒤, 운영 경로(Sonnet)만)

| # | 지시 | 구현 | 자리 |
|---|---|---|---|
| 1 | 안쪽 표지가 리더에게 나가지 않게 | 차례가 있는 사다리 턴의 출력을 JSON `{"shown":[…],"aim":n,"receive":"…","question":"…"}` 으로 받는다 — 겨냥한 번호는 말과 다른 칸. 마지막 거름 `mark_leak`(대괄호·겨냥·번호·끝에 홀로 붙은 숫자) — 걸리면 다시 쓰고, 남으면 떼고(`strip_marks`), 그래도 남으면 그 턴을 내지 않는다. 넘어가는 턴에도 같은 거름 | `coach_v2.ladder_out_lines`·`parse_ladder`·`mark_leak`·`strip_marks` · `coach_s1.bridge_issues_s5` |
| 2 | '그 뒤' 질문의 꼴 | 갈래 다섯(요즘 · 그다음에 같은 일이 생길 때 · 올해 · 그 사람 · 이번 분기)을 코드가 세션의 '그 뒤' 질문 수로 차례대로 돌려 지시문에 한 갈래(+ 맞지 않을 때만 쓰는 둘째 갈래)만 준다. 검사 `then_miss`(그 뒤를 묻지 않음) · `then_narrow`('다른 ○○'로 좁힘) · `then_frame`("그 뒤로 지금은 … 어떻게 …고 있습니까" 뼈대 영역당 2) | `S5_THEN_ANGLES`·`then_pick_lines`·`then_miss`·`then_narrow`·`then_frame`·`area_then_qs` |
| 3 | 다 들었으면 닫음 | 사다리 JSON 의 `aim=0` 이면 닫는다(닫는 조건 `can_close` 는 그대로). 모델이 '이미 드러났다'고 적은 것(`shown`)은 원장 `v2_shown` 에 적어 다음 차례에서 뺀다. 그렇게 닫은 사례는 마무리 턴 호출을 건너뛴다. '어디서 나온 방식인지'는 누가·누구와·어디서를 코치가 먼저 넣지 않게 | `note_shown`·`asked_of` · `routes/diagnoses._v2_try_mid` |
| 4 | 받는 말 | 공감형은 리더 본인의 어려움 낱말이 있을 때만(`hardship_own` — 남들 사이의 다툼은 뺌). 주어·1인칭·얹은 사실 지시 줄 + 검사 `recv_first`(1인칭) · `recv_caus`(리더가 말하지 않은 사동). 깨진 꼴에 ㅆ받침 + '시' + 어미(`_broken_ssi`) | `S5_RECV_*`·`hardship_own`·`recv_first`·`recv_caus`·`broken_end` |
| 5 | 질문 길이 | 지시 줄(한 문장 · 한 가지 · 쉰 자 안팎 · 꾸미는 절을 겹치지 않음) + 검사 `q_long`(60자 초과면 다시 쓰기) | `S5_Q_SHORT_LINE`·`Q_MAX_CHARS`·`q_long` |
| 6 | 사례 안 예·아니오 | 마지막 절에 의문사가 없고 '있습니까·있었습니까·됐습니까' 류로 끝나면 걸림(앞 절의 의문사는 세지 않음) | `yn_end`·`last_clause` |
| 7 | 넘김말 '결' 틀 | 틀 정규식에 '결' 꼴. 넘김말은 알리는 문장이 아닌 짧은 구절로 | `coach_s1.BRIDGE_FRAMES`·`_BRIDGE_WHY_S5` |
| 8 | 다시 쓰기 | 받는 말만 걸리면 받는 말만 다시 쓰는 호출(`_recv_again`, 질문은 그대로 둠). 받는 말 지시를 여덟 어절·리더의 낱말 둘까지로 좁힘. 공감형이 아닌 턴의 다시 쓰기 메모에서 '상황의 무게에 반응하라'를 뺌 | `recv_only_issues`·`build_system_recv_s5`·`S5_PLAIN_NOTES` |
| 조사 | 갈등관리 매핑 | 매핑의 모델 원 판정·확신도를 기록에 남김(`map_raw` — 기록만) | `slot_judge.map_episode` · `_close_and_map` |

**1번 방식을 구조화 출력으로 정한 까닭**: P26-10 에서 말 속 표지는 꼴이 흔들려(`[겨냥 번호] 1`·`[1]`) 숫자가 리더에게 나갔고, 말이 나온 뒤 코드가 낱말로 짐작하는 쪽은 P26-10 의 사다리 5턴에 대어 보니 1턴을 잘못 적고 1턴을 못 적었다. 말과 표지를 다른 칸으로 받으면 표지가 말에 섞일 자리가 없다. 차례가 없는 턴(모두 물은 뒤 · 실행력)은 글 출력 그대로다.

꺼짐 대조: 지시문·입력 7,892 조합 해시 같음(중간 점수 경로도), 넘어가는 턴 28 조합 같음, 79항목 다른 항목 0. 테스트 11개 추가(`tests/test_p26_11.py` — 표지 변형 꼴 포함), 전체 1324 passed / 0 failed / 0 error, +2 skipped. 스텁 시뮬 completed(LLM 0콜).

스스로 정한 것: ① 1번 방식(위). JSON 이 아닌 글로 돌아오면 글로 다루고 표지를 뗀다. ② '겨냥'·'번호'는 리더가 그 일에서 쓴 낱말이면 표지로 세지 않는다. ③ '그 뒤' 갈래 다섯과 도는 순서, '지금 틀' 판별식, `then_miss` 표지 낱말, `then_narrow` 는 '다른 ○○'만. ④ `v2_shown` 원장. ⑤ 그렇게 닫은 사례의 마무리 턴 호출 건너뜀. ⑥ `map_raw` 기록. ⑦ 남들 사이 갈등 판별 낱말, 1인칭·사동 검사 — 주어 어긋남 일반 검사는 만들지 못했다(읽어서 확인). ⑧ 받는 말만 다시 쓴 뒤 `recv_copy`·`recv_long`·`recv_run` 만 남으면 그대로 내고 기록, 그 밖은 받는 말을 뗀다. ⑨ 길이 검사는 60자 초과(띄어쓰기 포함), 지시는 '쉰 자 안팎(열두 어절 이하)', 다시 써도 길면 그대로 내고 기록. 관형절 겹침은 지시 줄만. 넘어가는 턴의 여는 질문은 지시 줄만 넣고 길이 검사는 걸지 않았다. ⑩ 받는 말 지시 여덟 어절·낱말 둘(검사 기준 셋은 그대로). ⑪ 넘김말 '짧은 구절', 다 쓴 틀은 실제 걸리는 말로 알림. ⑫ `test_p26_9`·`test_p26_10` 의 낡은 단정 수정.

### 갈등관리 사례 조사 (P26-10 — stalled 로 닫히고 약한 근거로만 잡힌 까닭)

- **stalled**: 진전 판정이 여섯 칸 기준이다. '그 뒤' 이후의 두 답(규칙을 누가 만들었는지 · 팀이 지금 어떻게 하는지)은 남은 칸(criterion·reflection)을 채우지 않아 진전 없음이 두 번 쌓였다. 닫힌 사유의 표지일 뿐이고 5턴은 예산상 정상이다.
- **약한 근거**: 매핑이 갈등관리·권한위임·의사소통을 모두 약한 근거로 냈다. 인용("두 사람을 따로 만나 이야기를 듣고 정리했습니다.")은 원문에 있어 인용 검증은 통과했다 — 남는 까닭은 모델의 약한 판정이거나 확신도 0.8 미만인데, P26-10 기록에는 원 판정·확신도가 없어 둘 중 어느 쪽인지 확정하지 못한다. 이번부터 `map_raw` 로 남긴다.
- 이번 시뮬: 같은 사례가 리더 턴 3으로 닫혔고 갈등관리 strong(확신도 0.85). 이번 16사례에서 원 판정이 코드에서 낮춰진 것은 0건(strong 은 모두 0.8 이상, weak 은 0.35~0.5).

### 어미가 겹친 꼴 전반 검사 — 제안(구현하지 않음)

`conjugation.bad_form` 에 '어미 순서 위반' 묶음을 더한다: ① 과거·추측 어미 뒤의 '-시-'(ㅆ받침 + 시, 겠 + 시) ② 종결어미 겹침(네요요·군요요·습니다요·니다다) ③ 높임 겹침(시시·셨셨·으시시) ④ 종결 뒤 종결(습니다네요·군요네요·셨습니다군요) ⑤ '거시' 류. 코치의 모든 말이 나가는 한 자리에서 보고, 걸리면 다시 쓴다.

### 시뮬 1회 (Jessica, 성과관리·사람관리, high_s5, `FM_SCALE5=1`) — 결과 그대로

전문 `.fm_work/sim/regression_p2611_transcript_jessica.md`, 턴마다 단계·겨냥·다시 쓰기를 붙인 표 `.fm_work/p26/v11/p2611_agg.md`, 결과 `.fm_work/sim/sim_result_p2611_2.json`, 모델 원문 `.fm_work/sim/sim_prompts_p2611_2.jsonl`. 세션 completed, 리더 턴 49.

- 영역별 리더 턴: 성과 17 · 사람 24(P26-10 은 16 · 23). 사례 안 코치 턴 25, 넘어가는 턴 12, '하나만 더' 2. 자기 질문 14/14, 매핑 정확도 1.0(P26-10 0.86).
- 비용: 코치 $0.5822 + 리더 $0.0097 = **$0.5919**(P26-10 $0.6093). 호출 124(P26-10 126) — 사례 안 46 · 넘어가는 턴 15(P26-10 44 · 20).
- 응답 시간: 회귀 조건 표 p50 5.5 · p95 7.7(P26-10 6.0 · 9.9), 린트 턴 소요 p50 4.55 · p95 7.4 · 최대 7.9(P26-10 4.8 · 9.1 · 10.6).

**다시 쓰기**

| | 이번 | P26-10 |
|---|---|---|
| 사례 안 턴 | 25 중 17(받는 말만 9 · 통째로 8) · 세 번째로 쓴 턴 1 | 23 중 11(모두 통째로) |
| 넘어가는 턴 | 12 중 3 | 12 중 8 |

사례 안 다시 쓰기는 줄지 않았다. 까닭별: recv_copy 9 · yn_end 5 · again 2 · then_miss 2 · then_same 1 · crit_word 1. recv_copy 9는 P26-10 과 같은 수다 — 받는 말 지시를 좁혔지만 첫 초안은 여전히 리더의 낱말을 서넛 옮긴다. 받는 말만 다시 쓴 9턴 가운데 3턴은 다시 써도 recv_copy 가 남아 그대로 나갔다(통째로 다시 쓴 턴에서도 2턴이 남음 — 모두 5턴). 받는 말을 뗀 턴 1(성과 t11, 얹은 사동).

**0이어야 하는 것(읽어서 확정)**

| 항목 | 수 | 내용 |
|---|---|---|
| 안쪽 표지·숫자 노출 | 0 | 사다리 JSON 8회 모두 제대로 읽힘 |
| 기준 낱말 | 0 | 첫 초안 2건("팀 안에서 자리를 잡은 일" · "기록은 어떻게 남겨 두고")은 검사가 걸러 다시 씀 |
| 점검 상태 | 1 | 사람 t19 넘김말 "조 구성을 팀원들이 직접 정해 오는 얘기까지 들었으니, 이제 … 넘어가 보겠습니다" |
| 사례 안 예·아니오 | 0 | 첫 초안 5건을 검사가 걸러 다시 씀 |
| 같은 질문 | 0 | |
| 이미 들은 것을 다시 물음 | 0 | 경계 1 — 성과 t11 "그 초안을 쓰는 방식은 처음에 누가 어떻게 정하셨습니까?"(리더는 써 오게 했다고만 했고 누가 생각한 방식인지는 말하지 않았음. '누가'를 넣지 말라는 지시는 어김) |
| '없다'를 다시 물음 | 0 | |
| 위 단계 먼저 | 0 | 첫 초안 1건(성과 t11 "팀 밖의 다른 부서에서 따라 쓰게 된 일이 있었습니까")은 검사가 걸러 다시 씀 |
| 깨진 꼴 | 0 | 뜻이 통하지 않는 넘김말 1 — 사람 t25 "일 밖의 사정은 어떠셨는지 궁금해서입니다." |
| 지어 붙인 공감 | 2 | 성과 t20 "교육 시작 직전에 그런 일이 터져 급히 수습하셨다면 몹시 당황하셨겠습니다." · 사람 t16 "그 반응을 직접 들으셨다니 작은 보람이 되셨겠습니다." |
| 주어 어긋남·얹은 사실 | 2(+경계 2) | 성과 t12 넘김 "초안을 직접 만드셨군요"(초안은 팀원이 썼고 리더는 순서를 만듦) · 사람 t11 넘김 "요청을 대장에 먼저 적게 하셨네요"(리더는 '팀 규칙입니다'라고만 함). 경계: 성과 t15 "…팀원들과 함께 보며 챙겨 오셨습니다"(리더는 팀원들이 본다고 함) · 성과 t13 질문 "그 확인표를 직접 만드실 때"(직접 만들었다고 말한 적 없음) |

지어 붙인 공감 2건의 까닭: 둘 다 받는 말만 다시 쓰는 호출에서 나왔다. 어려움 낱말 판정이 '급히·늦게'(성과 t20)와 팀원의 말 '덜 답답하다'(사람 t16)에 걸려 공감형 지시가 붙었고, 그 호출의 다시 쓰기 메모가 "리더의 낱말을 옮기지 않고 그 상황의 무게에만 반응한다"였다(공감형이 아닌 턴에서만 이 메모를 뺐다).

**'그 뒤' 질문 11** — 벗어난 턴 0(첫 초안 2건은 `then_miss` 로 걸러 다시 씀), "그 뒤로 지금은" 뼈대 0

| 턴 | 문안 | 리더가 스스로 꺼낸 것 |
|---|---|---|
| 성과 t9 | 그 초안을 바탕으로 정한 목표를 올해는 어떻게 이어 가고 계십니까? | 2·3분기에도 같은 순서(다시 적용) · 분기 말 면담 네 명 두 번씩 |
| 성과 t14 | 그 확인표는 올해 교육에서는 어떻게 쓰고 계십니까? | 달마다 첫 주 회의(주기) · 팀원들이 함께 보고 집계를 돌아가며 맡음(팀) · 60% 기준 |
| 성과 t20 | 그 뒤에 따져 보신 내용으로 정한 것을 올해는 어떻게 이어 가고 계십니까? | 점검표를 과정마다 · 일주일 전과 전날(주기) · 공유 폴더(기록) · 다른 부서는 쓰지 않음 |
| 성과 t22 | 그 뒤로 다시 짠 일정은 이번 분기 과정에서는 어떻게 하고 계십니까? | 과정을 나눌 수 있는지 먼저 확인 · 시설팀에 달마다 물음(주기) |
| 사람 t10 | 그 구조를 따져 보신 방식은 이번 분기에는 어떻게 쓰고 계십니까? | 공유 달력·요청 대장이 팀 규칙(팀·기록) · 팀원들이 스스로 조정 · 그 뒤 다툼 없음 |
| 사람 t13 | 그 주간회의 첫 순서는 요즘 어떻게 진행하고 계십니까? | 주마다 월요일(주기) · 빠뜨린 적 없음 |
| 사람 t18 | 이런 조 구성은 올해는 어떻게 하고 계십니까? | 팀원들이 먼저 짝을 정해 옴(팀) · 영업본부와 과정을 만들 때도 씀(팀 밖) |
| 사람 t20 | 그 팀원은 요즘 설계안을 어떻게 가져오고 있습니까? | 세 가지 질문에 답을 적어 옴 · 두 번 더(다시 적용) |
| 사람 t22 | 그 3년 차 팀원은 요즘 어떤 일을 직접 결정하고 있습니까? | 없음(그 한 번뿐이라고 답함) |
| 사람 t26 | 그렇게 조정해 주는 일은 이번 분기에는 어떻게 하고 계십니까? | 정해 둔 때 없음 · 올해 다른 팀원 두 사람에게도(다시 적용) |
| 사람 t30 | 그 계획은 요즘 팀원 한 사람에게 어떻게 쓰고 계십니까? | 해마다 1월 초안(주기) · 팀원이 점검 날짜를 잡음(팀) · 인사팀 부서 순환 과정으로 이어짐(팀 밖) |

뼈대별 횟수: 성과 — 올해 3 · 이번 분기 1 / 사람 — 요즘 4 · 이번 분기 2 · 올해 1. '그다음에 같은 일이 생겼을 때' 꼴은 0회(코드가 두 번 그 갈래를 줬지만 모델이 둘 다 둘째 갈래 '올해'로 썼다). 코드가 준 갈래와 실제 뼈대가 같은 것은 11 중 6. 끝맺음은 11 중 10이 "[때]는 어떻게 …고 계십니까·있습니까"다 — 때 낱말은 섞였지만 뼈대는 하나로 쏠렸다. 짚은 것이 흐린 문장 2(성과 t20 "따져 보신 내용으로 정한 것" · 사람 t10 "그 구조를 따져 보신 방식"), 대상을 좁힌 문장 1(사람 t30 "팀원 한 사람에게" — 검사는 '다른 ○○'만 본다).

**일찍 닫은 사례 1** — 사람관리 갈등관리(리더 턴 3: 여는 답 · 행동 · '그 뒤'). '그 뒤' 답 뒤 사다리 턴에서 모델이 `shown=[어디서 나온 방식, 그 뒤에 또 쓴 일, 팀이 지금 어떻게 하는지]`·`aim=0` 을 냈다. 칸은 action·context·criterion·result. 마무리 턴 호출 없이 넘어갔고 매핑은 갈등관리 strong(0.85). 읽어 보면 '팀이 지금 어떻게 하는지'는 드러나 있었지만(팀 규칙 · 팀원들이 스스로 조정), '어디서 나온 방식인지'는 리더가 말하지 않았다 — 모델이 과하게 적었다(성과 사례 1의 t10 에서도 같은 것을 과하게 적음).

닫히지 않은 것: 사람 사례 2(신뢰형성)는 차례를 다 쓴 뒤에도 2턴을 더 물었다(팀원들의 반응 · 팀원들이 바꾸거나 더해 달라고 한 것 → "없습니다"). 닫는 길(`aim=0`)이 차례가 있는 JSON 턴에만 있고, 차례가 빈 턴은 종전의 글 출력에 맡겨져 있다. 성과 사례 2(KPI)는 5턴에 stalled 로 닫혔다(매핑은 strong 0.9).

**사례 매핑** — 닫힌 사례 16

| | 강한 근거 | 약한 근거 | 약한 근거로만 잡힌 하위역량 | 매핑 정확도 |
|---|---|---|---|---|
| 이번 | 22 | 25 | 없음 | 1.0 |
| P26-10 | 21 | 31 | 성과평가 및 피드백 · 갈등관리 | 0.86 |

사람관리의 팀워크 촉진 사례(리더 턴 2)는 '사례 없음'으로 닫혀 매핑이 비었다 — 리더는 짝짓기 사례와 올해의 모습을 답했지만 칸 판정이 두 답 모두 0칸이었다(칸 판정의 원문은 기록에 없어 까닭을 확정하지 못함). 영역 끝의 '하나만 더' 질문이 팀워크를 다시 물어 거기서 강한 근거(0.85)로 잡혔다.

**60자를 넘는 질문 4** — 모두 넘어가는 턴의 여는 질문(길이 검사를 걸지 않은 자리). 사례 안 질문은 최대 48자.

- 성과 t19(67자) "계획과 점검이 이렇게 돌아가는 동안에는, 같은 문제가 자꾸 되풀이돼서 원인을 직접 파고들어 보신 일이 최근에 있으십니까?"
- 성과 t21(74자) "원인을 따져 정하신 것을 꾸준히 지켜 오셨으니, 계획대로 안 풀리는 일을 끝까지 밀어붙이셨던 적, 올해 들어 떠오르는 것이 있습니까?"
- 사람 t27(83자) "분위기가 가라앉는 소식은 전하는 자리가 또 따로 있을 텐데, 앞에서 들려주신 일 말고, 나쁜 소식을 팀에 직접 전하셔야 했던 적이 최근에 있으십니까?"
- 사람 t29(67자) "팀원 개개인 쪽으로 보면, 팀원 한 사람의 성장을 위해 무엇을 배우고 경험하게 할지 따로 계획하신 적이 최근에 있습니까?"

넷 다 넘김말이 질문의 앞 절로 붙은 꼴이다(넘김말을 '짧은 구절'로 바꾸라는 이번 지시 줄의 결과).

넘김말 틀: 한도 안(…쪽으로 가다·옮기다 2 · 이번에는 1, '결' 꼴 0). 알리는 문장은 3턴에 남았다(성과 t12 "…점검 쪽으로 가 보겠습니다" · 사람 t19 · 사람 t21 "이번에는 일을 맡기는 쪽의 이야기입니다").

### 남은 것 (판정 대기 — 시뮬 뒤 고치지 않음)

1. 지어 붙인 공감 2(둘 다 받는 말만 다시 쓰는 호출 — 어려움 낱말 판정이 '급히'·팀원의 '덜 답답하다'에 걸림 + 다시 쓰기 메모).
2. 주어 어긋남 1 · 얹은 사동 1(둘 다 넘어가는 턴의 한마디 — 사동 검사는 사례 안 받는 말에만 걸려 있다) + 경계 2.
3. 점검 상태를 드러낸 넘김말 1, 알리는 문장 3, 뜻이 통하지 않는 넘김말 1.
4. '그 뒤' 질문: 끝맺음 뼈대 쏠림(10/11) · 성과 '올해' 3회 · '그다음' 갈래 0회 · 흐린 문장 2 · 대상 좁힘 1.
5. 사례 안 다시 쓰기 25 중 17(P26-10 23 중 11) — recv_copy 9는 그대로, 다시 써도 5턴에 남음. 받는 말 검사 기준(리더의 낱말 셋)이 모델의 보통 받는 말보다 좁다.
6. 드러났다고 과하게 적음 2('어디서 나온 방식인지') · 차례가 빈 뒤에도 닫지 않고 2턴을 더 쓴 사례 1 · 성과 t11 의 '누가'.
7. 넘어가는 턴의 여는 질문 60자 초과 4(넘김말이 앞 절로 붙음).
8. 팀워크 촉진 사례가 '사례 없음'으로 닫힘(칸 판정 0칸 — 원문 기록 없음).
9. 성과 t17 넘김의 한마디가 바로 앞 답이 아니라 그 앞 답을 받음("인사팀과 지표 정의서를 함께 쓰셨군요").

---

## §89. P26-12 — ③ 1단계 다듬기('그 뒤' 질문을 사례의 성격에 따라 · 받는 말 · 넘어가는 턴 · 닫기 · 어미 겹침) + high 5영역 시뮬 1회 + 분석 1회 (2026-12-11, 시뮬 $1.0253 + 분석 $2.4284 = $3.4537 / 예상 3.3, ③ 누적 $7.9663 / 상한 11, push 없음)

[P26-11] 판정: 구조화 출력으로 겨냥 칸을 받는 방식 · 일찍 닫기 · 매핑 원 판정·확신도 기록 · 스스로 정한 것 전부 인정. "처음에 누가 어떻게 정하셨습니까"는 허용 — 막으려던 것은 답을 깔아 주는 꼴("누구와 의견을 나누셨습니까")이며 '누가'라는 낱말이 아니다(§88 의 '지시 어김' 표기는 지나친 해석이었다). 어미가 겹친 꼴 전반 검사는 제안대로 구현.

### 구현 (커밋 13e6677 — 모두 `FM_SCALE5=1` 뒤, 운영 경로(Sonnet)만)

| # | 지시 | 구현 | 자리 |
|---|---|---|---|
| 판정 | 어미 겹침 전반 검사 | 다섯 묶음(과거·추측 어미 뒤 '-시-' · 종결어미 겹침 · 높임 겹침 · 종결 뒤 종결 · '거시' 류). 코치의 모든 말이 나가는 한 자리(사례 행 저장 직전)에서 본다 — 평서문은 떼고, 질문은 기록 | `conjugation.ending_clash` · `coach_v2.gate_clash` · `routes/diagnoses` |
| 1 | '그 뒤' 질문을 사례의 성격에 따라 | 지시문에 갈래(계속하는 일 · 한 번 일어난 일)와 방향만 주고 모델이 고른다. 실행력은 코드가 갈라 '어떻게 마무리됐는지' 줄만 준다. 리더가 무엇을 했는지 말하지 않았으면 '무엇이 달라졌는지' 꼴. 틀 넷(그다음 · 달라짐 · 마무리 · 계속)을 판별해 이번에 쓰면 영역의 절반을 넘는 틀은 지시문에서 닫는다. '이번 분기'는 리더가 분기를 말했을 때만(`then_time`). 대상 좁힘 검사에 '팀원 한 사람에게' 류 | `S5_THEN_LINES`·`S5_THEN_EXEC_LINES`·`THEN_FRAMES`·`then_kind`·`then_full`·`then_frame`·`then_miss`·`then_narrow`·`then_time` |
| 2 | 받는 말 | `recv_copy` 는 리더의 한 문장(내용 낱말 넷 이상)을 60% 이상 옮기거나 12어절을 넘을 때만. 받는 말만 다시 쓰는 호출의 메모를 "리더가 한 말의 사실 하나만, 감정·평가를 얹지 않음"으로. 어려움 낱말은 리더 본인의 것만(`hardship_own` — 맞닥뜨린 것 / 겪은 것 두 갈래, 부사·팀원의 말은 세지 않음). 넘어가는 턴의 한마디에도 사동·1인칭·주어 검사 | `recv_copied`·`S5_RECV_ONLY_NOTE`·`hardship_own`·`recv_subj` · `coach_s1.bridge_issues_s5` |
| 3 | 넘어가는 턴 | 모델은 한마디와 넘김말 두 칸만 쓰고, 여는 질문은 사전 문안 그대로 코드가 붙인다. 넘김말은 짧은 한 문장(12어절). 정산하는 말·풀이하는 말·질문 앞 구절 검사. 여는 질문은 60자 이하 변형을 먼저 고른다 | `coach_s1._BRIDGE_S5_SWAPS`·`render_bridge`·`bridge_issues_s5`·`_bridge_finish` · `routes._anchor_for_sub` |
| 4 | 닫기 | 차례가 빈 턴에서 닫을 수 있으면 모델 호출 없이 닫는다(`shown:all_asked`). 모델이 '드러났다'고 적은 칸은 리더 발화에 그 내용이 있을 때만 원장에 적고(`shown_ok`), 탈락하면 한 번 다시 쓴다 | `coach_v2.shown_ok` · `routes._v2_try_mid` |
| 5 | 첫 초안의 예·아니오 | 지시 줄 "질문은 끝맺음부터 정한다…"(`S5_NO_YN_LINE`) | `coach_v2` |
| 6 | 팀워크 '사례 없음' 까닭 | 칸 판정 원문을 기록에 남김(`slot_raw` — 칸:상태:인용 여부 · 판정 깃발 · 원문에 없던 인용) | `routes/diagnoses` |
| 7 | '하나만 더' 대상 | 코드 확인만(아래) — 수정 없음 | `bei_engine.weakest_sub` |
| 8 | 시뮬 리더 도구 | 코치의 높임말을 자기 말로 되받는 문장을 뗌(`_strip_echo`), 같은 일을 다시 꺼낼 때는 두 문장 이내로 가리킴(프로필 열쇠 `brief_ref`) | `tools/sim_leader.py` · `high_team_lead_s5.json` |

꺼짐 대조: 지시문·입력 7,892 조합 해시 같음(중간 점수 경로도), 넘어가는 턴 28 조합 같음, 79항목 다른 항목 0. 테스트 20개 추가(`tests/test_p26_12.py`), 낡은 단정 10건 수정, 전체 1344 passed / 0 failed / 0 error, +2 skipped. 스텁 시뮬 completed(LLM 0콜).

스스로 정한 것: ① 어미 겹침은 별도 함수(`bad_form` 은 그대로 — 꺼진 경로가 달라지지 않게), 나가는 자리에서는 평서문만 떼고 질문은 기록만. ② '그 뒤' 갈래는 모델이 고르고 코드는 실행력만 가른다. 지시문에는 문안 보기 없이 갈래와 방향만. ③ 틀 넷의 판별식과 '이번에 쓰면 절반을 넘는 틀은 닫는다'(한 번 쓴 틀은 바로 다음에 못 쓰는 엄격한 식, 실행력은 대상이 아님). ④ `recv_copy` 는 내용 낱말 넷 이상인 리더 문장에만 대고, 넘어가는 턴의 한마디에도 같은 기준(길이 8어절은 그대로). ⑤ 받는 말만 다시 쓰는 메모는 어려움 여부와 무관하게 같은 문장. ⑥ `hardship_own` 의 낱말 목록과 두 갈래(압박·반대·거절 류는 남이 주어여도 리더가 맞닥뜨린 일로 셈). ⑦ 차례가 빈 턴은 닫을 수 있으면 모델 호출 없이 닫는다. ⑧ `shown_ok` 의 정규식은 넉넉하게, 탈락하면 한 번 다시 쓴다. ⑨ 넘어가는 턴에서 모델이 질문을 쓰지 않는다. 60자 검사는 앞 절(Q_LEAD)을 뺀 길이로 하고 포함 길이는 따로 적는다. ⑩ 주어 검사(`recv_subj`)는 넘어가는 턴의 한마디에만 — 받는 말의 내용 낱말이 리더 답의 한 절과 둘 이상 겹치고 그 절이 남이 주어일 때. ⑪ 칸 판정 원문은 routes 에서 기록(`slot_judge` 는 그대로). ⑫ 시뮬 리더의 새 프로필 열쇠 `brief_ref`. ⑬ 분석 감시선 2.8 USD.

### 6번 — 팀워크 사례가 '사례 없음'으로 닫힌 까닭

짧은 사례를 닫는 식은 `"sweep_done" if filled_slots(ep) else "no_case"` 이고, 칸은 판정이 full 로 내고 그 인용이 리더 원문에 있을 때만 찬다. 이번 기록(`slot_raw`)에서 팀워크 사례는 여는 답이 `context:p action:p`(찬 칸 0), 꼬리 답 뒤 `reaction:f result:f`(찬 칸 2)로 `sweep_done` · 강한 근거로 닫혔다. 요약형 여는 답은 상황·행동이 partial 로만 판정되므로, 꼬리 답이 여섯 칸 어디에도 full 로 들어가지 않으면 0칸 → '사례 없음'이 된다. P26-11 의 꼬리 답은 올해 팀이 하는 모습(짝을 먼저 정해 옴 · 영업본부와도 씀)이었는데, 이것은 여섯 칸(상황·행동·반응·결과·기준·돌아봄)에 들어갈 자리가 없다. P26-11 의 원문 기록은 없어 그때의 판정을 글자로 확인하지는 못했고, 같은 구조에서 나온 것으로 본다. **남는 문제**: '그 뒤' 질문이 끌어내려는 답(팀이 지금 어떻게 하는지)이 여섯 칸에 잡히지 않아, 짧은 사례가 '그 뒤' 답만으로는 '사례 없음'으로 닫힐 수 있다(이번에는 0건 — 꼬리 답에 결과·반응이 섞여 있었다).

### 7번 — '하나만 더' 질문이 성과평가를 다시 물은 까닭

'근거가 가장 약한 하위역량'을 고르는 `weakest_sub` 는 매핑의 강한·약한 근거를 보지 않는다. 순서는 ① 미확인 ② 사례 없음으로 닫힌 것 ③ 그 하위역량으로 연 사례들의 리더 턴 합이 가장 적은 것(같으면 정의 순서 앞쪽)이다. 성과평가는 '같은 일을 다시 꺼낸' 짧은 사례(리더 턴 2)뿐이어서 ③으로 골라졌다 — 규칙대로다. 이번 시뮬에서도 성과관리의 '하나만 더'는 성과평가를 물었다. 수정 없음.

### 시뮬 1회 (Jessica, 5영역, high_s5, `FM_SCALE5=1`) — 결과 그대로

전문 `.fm_work/sim/regression_p2612h_transcript_jessica.md`, 턴마다 단계·겨냥·다시 쓰기·칸 판정 원문을 붙인 표 `.fm_work/p26/v12/p2612h_agg.md`, 결과 `.fm_work/sim/sim_result_p2612h_2.json`, 모델 원문 `.fm_work/sim/sim_prompts_p2612h_2.jsonl`. 세션 completed, 리더 턴 89, 438초.

- 영역별 리더 턴: 조직 14 · 성과 17 · 사람 23 · 일 15 · 자기 9(예산 16 · 18 · 27 · 18 · 16). 자기 질문 26/26, 빈 코치 턴 0, 서버 오류 0, 기존 경로로 떨어진 턴 0, 물음표 잘못 0, 말투 어긋남 0.
- 비용: 코치 $1.0062 + 리더 $0.0191 = **$1.0253**(P26-9 $1.1784).
- 응답 시간: p50 5.6 · p95 7.6 · 최대 8.0초(P26-9 5.6 · 9.2). 사례 중간 턴 p50 2.7 · p95 5.8, 여는 질문 p50 6.1 · p95 7.9.

**다시 쓰기**

| | 이번(5영역) | P26-11(두 영역) |
|---|---|---|
| 사례 안 턴 | 47 중 18(38%) — 받는 말만 7 · 통째로 11 · 세 번째로 쓴 턴 4 · 다시 써도 남은 것 2 | 25 중 17(68%) |
| 넘어가는 턴 | 26 중 7 | 12 중 3 |

목표(사례 안 턴의 3분의 1 이하)에 못 미쳤다. 까닭별: recv_copy 8 · shown_miss 5 · then_frame 2 · then_miss 2 · then_narrow 2 · crit_word 1 · recv_eval 1. 예·아니오로 다시 쓴 턴 0(P26-11 5). recv_copy 는 기준을 풀었는데도 8건이다 — 리더의 짧은 한 문장을 60% 넘게 옮긴 첫 초안. shown_miss 5는 이번에 새로 넣은 확인(모델이 '드러났다'고 적었지만 리더 발화에 없음)이 건 것이다. 넘어가는 턴 7의 까닭: recv_caus 4 · recv_subj 3 · fixed 1 · crit_word 1 · recv_run 1. 1건(사람 t12)은 두 번 다 걸려 고정 문구("네, 잘 들었습니다.")로 나갔다.

**0이어야 하는 것(읽어서 확정)**

| 항목 | 수 | 내용 |
|---|---|---|
| 안쪽 표지·숫자 노출 | 0 | |
| 기준 낱말 | 1 | 일 t21 "그 방식이 자리 잡은 뒤로 일하는 모습은 어떻게 달라졌습니까"(다시 써도 남음). 값을 매긴 받는 말 1 — 일 t14 "수료 한 명당 비용으로 견주셨다니 기준이 분명하셨습니다" |
| 점검 상태 | 1 | 자기 t16 영역 마무리 "자기관리까지 이야기를 충분히 들었습니다"(고치지 않은 자리 — 영역 마무리) |
| 사례 안 예·아니오 | 0 | 첫 초안에서도 0 |
| 같은 질문 | 0 | |
| 이미 들은 것을 다시 물음 | 1 | 조직 t14 "그 기준은 어떻게 정해졌습니까" — 리더는 두 턴 앞에서 기준과 근거를 말했고, 같은 내용을 다시 답했다 |
| '없다'를 다시 물음 | 0 | |
| 위 단계 먼저 | 0 | |
| 깨진 꼴 | 0(어미 겹침) · 높임 어긋남 5곳 | 조직 t10 "어떻게 정해지셨습니까"·"삼으시는 팀이시네요" · 사람 t21 "넘기시는 분이시네요" · 일 t11 "서로 조정하신다고 하시네요" · 일 t19 "다른 본부들도 따라 쓰고 계시는군요" — 어미 겹침 검사가 보는 꼴이 아니다(사물·남을 높임, 리더를 규정하는 꼴) |
| 지어 붙인 공감 | 0 | 공감형 받는 말 0 |
| 주어 어긋남·얹은 사실 | 6(+경계 1) | 조직 t18 넘김 "달마다 남은 건수를 직접 챙기셨군요"(팀원이 셈) · 성과 t16 "수치를 강사에게 그대로 전하셨군요"(전했다는 말 없음) · 성과 t18 넘김 "집계를 팀원들께 맡기고 계시군요"(얹은 사동) · 성과 t22 넘김 "점검표 체계를 만드셨군요" · 사람 t28 넘김 "보고 틀을 팀에도 심으셨군요" · 자기 t10 질문 "리더님 스스로 점검하시는 일은 어떻게 이어 오셨습니까"(말하지 않은 것을 깔고 물음). 경계: 성과 t20 "목표 빈 곳을 팀원들이 정하게 두셨네요" |
| 뜻이 통하지 않는 말 | 2(+약한 2) | 성과 t23 "그 과정은 당초 목표했던 대로 어떻게 마무리되었습니까" · 일 t14 "이렇게 합친 뒤에 같은 방식으로 다시 따져 본 일은 어떻게 되었습니까". 약한 것: 넘김말 "결정의 시간 폭에 관한 이야기입니다" · "일의 나눔에 관해서도 듣고 싶습니다" |

그 밖에 읽어서 본 것: 한 턴 두 물음 1(자기 t12 "어떻게 연락하셨고, 처음 무슨 말을 건네셨습니까") + 경계 2(조직 t12 "어떤 기준으로 얼마나" · 일 t17 "어느 과정을 늦출지, 누구를 옮길지"). 자기 t9(행동을 묻는 턴)가 리더의 행동이 아니라 팀원의 달라진 모습을 물었다. 넘김말에 하위역량 이름에 가까운 말("위임 쪽으로 넘어가겠습니다" · "추진력에 관한 일을" · "피드백 쪽 이야기").

**'그 뒤' 질문 21** — 벗어난 턴 0, '이번 분기' 0, '팀원 한 사람에게' 0, 흐린 가리킴 1(일 t14)

| 턴 | 문안 | 틀(판별식) | 리더가 스스로 꺼낸 것 |
|---|---|---|---|
| 조직 t9 | 그렇게 정한 방향이 그 뒤 팀의 일에서는 어떻게 쓰였습니까? | 그 밖 | 주간회의 안건 순서 · 팀원들이 먼저 따짐(팀) |
| 조직 t13 | 그 계획을 적어 둔 뒤로 실제 개설은 어떻게 흘러갔습니까? | 그 밖 | 결과만(두 과정 정원 · 미달 셋 → 하나) |
| 조직 t17 | 그렇게 바꾼 뒤로 교육 신청은 어떻게 진행됐습니까? | 그 밖 | 팀원 네 명 모두(팀) · 달마다 팀원이 셈(주기) |
| 조직 t19 | 그 시험 뒤로 그 방식은 어떻게 되었습니까? | 마무리 | 분기마다 팀원들이 돌아가며(팀·주기) · 일곱 번 · 다른 본부들도(팀 밖) |
| 성과 t10 | 그 회의 뒤로 팀원들의 분기별 할 일은 어떻게 이어졌습니까? | 그 밖 | 분기 말 한 사람씩 면담 |
| 성과 t15 | 그 숫자로 바꾼 뒤로 교육 운영은 어떻게 달라졌습니까? | 달라짐 | 결과만(적용률 48 → 67%) |
| 성과 t21 | 그 일을 따져 본 뒤로 강의장 예약은 어떻게 이루어집니까? | 그 밖 | 담당 팀원이 일주일 전·전날 점검표(팀·주기·기록) · 열한 번 재발 없음 |
| 성과 t23(실행력) | 그 과정은 당초 목표했던 대로 어떻게 마무리되었습니까? | 마무리 | 일정 조정 · 마흔 명 수료 |
| 사람 t10 | 그 뒤로 같은 방 예약 문제는 어떻게 다뤄졌습니까? | 그 밖 | 팀 규칙 · 팀원들이 스스로 조정(팀) |
| 사람 t14 | 그 팀원이 이유를 알려 달라고 한 뒤로 결정이 바뀔 때 어떻게 하십니까? | 그 밖 | 주간회의 첫 오 분(주기) · 빠뜨린 적 없음 |
| 사람 t17 | 그 조로 맡긴 과정은 그 뒤로 어떻게 진행됐습니까? | 그 밖 | 결과만(그 두 과정) |
| 사람 t19 | 그 일 뒤로 그 팀원과의 피드백은 어떻게 이어졌습니까? | 그 밖 | 다른 팀원 두 명에게도 · 두 번 더(다시 적용) |
| 사람 t21 | 그 일 뒤로 팀에서 맡기는 방식은 어떻게 달라졌습니까? | 달라짐 | 없음(그 한 번뿐) |
| 사람 t25 | 그 일 뒤로 비슷한 사정을 가진 팀원을 대할 때는 어떻게 하십니까? | 그 밖 | 다른 팀원 두 사람에게도(다시 적용) · 정해 둔 때 없음 |
| 사람 t29 | 그 계획 뒤로 팀원에게 무엇이 달라졌습니까? | 달라짐 | 결과만(그 팀원) |
| 일 t10 | 그 일 뒤로 일정이 바뀔 때 팀에서는 무엇이 달라졌습니까? | 달라짐 | 팀원들이 먼저 긋고 조정(팀) · 주간회의 |
| 일 t14 | 이렇게 합친 뒤에 같은 방식으로 다시 따져 본 일은 어떻게 되었습니까? | 마무리 | 반기에 한 번 혼자 봄 |
| 일 t21 | 그 방식이 자리 잡은 뒤로 일하는 모습은 어떻게 달라졌습니까? | 달라짐 | 팀원 네 명 모두 · 주간회의(팀) |
| 자기 t10 | 이 방식을 정한 뒤로 리더님 스스로 점검하시는 일은 어떻게 이어 오셨습니까? | 그 밖 | 달마다 마지막 금요일(주기) · 노트(기록) · 일 년 반째(기간) |
| 자기 t13 | 그렇게 과정을 다시 연 뒤로 다음 과정은 어떻게 달라졌습니까? | 달라짐 | 과정이 끝날 때마다 사흘 안에 한 장 · 이 년째 · 열네 장 |
| 자기 t15 | 그 뒤로 같은 사안이 다시 올 때는 어떻게 대응하셨습니까? | 그 밖 | 한 번 더 같은 식으로 · 정해 둔 절차 없음 |

갈래(코드가 가른 것): 사례의 성격 20 · 실행력 1. 틀(판별식): 그 밖 12 · 달라짐 6 · 마무리 3 · 계속 0 · 그다음 0. 영역별 — 조직 4(그 밖 3 · 마무리 1) · 성과 4(그 밖 2 · 달라짐 1 · 마무리 1) · 사람 7(그 밖 5 · 달라짐 2) · 일 3(달라짐 2 · 마무리 1) · 자기 3(그 밖 2 · 달라짐 1). 일관리는 닫힌 틀('달라짐')을 모델이 다시 써서 절반을 넘었다(다시 써도 남음). 읽어 보면 '그다음에 같은 일이 생겼을 때' 뜻의 질문이 셋(사람 t10 · 사람 t25 · 자기 t15)인데 판별식이 '그 밖'으로 셌다 — 판별식이 낱말 꼴에 매여 있다. P26-11 의 "[때]는 어떻게 …고 계십니까" 뼈대(11 중 10)는 0이다. '그 밖' 12는 "그 뒤로 [무엇]은 어떻게 [동사]" 꼴이 대부분이며 동사는 갈린다(쓰였습니까 · 흘러갔습니까 · 진행됐습니까 · 이어졌습니까 · 다뤄졌습니까 · 이루어집니까).

**일찍 닫은 사례** — 깊은 사례 10 가운데 9가 마무리 턴 호출 없이 닫혔다(리더 턴 3~5). 차례가 빈 턴에서 닫은 것 8(조직 · 성과 · 사람 · 일 각 2 — 성과 KPI 사례는 같은 턴에 '진전 없음'으로 기록, 리더 턴 5). 자기관리 둘(자기인식 · 회복탄력성)은 '그 뒤' 답에 주기·기록·기간이 다 나와 리더 턴 3에서 닫혔다. 차례를 다 쓴 뒤 더 물은 사례 0(P26-11 1). 모델이 '드러났다'고 적었다가 탈락한 칸 5('어디서 나온 방식인지' 4 · '팀이 지금 어떻게 하는지' 1) — 다섯 번 모두 그 칸을 다시 물었다.

**60자를 넘는 질문** — 사례 안 0(최대 53자). 넘어가는 턴의 사전 여는 질문은 앞 절을 빼면 0, 앞 절("앞에서 들려주신 일 말고," 류 — 고치지 않은 자리)을 넣으면 3(73 · 62 · 70자). '하나만 더' 질문 2(조직 65자 · 사람 80자 — 모델이 쓰는 자리이고 60자 검사를 걸지 않았다).

**넘김말 틀** — 넘어가는 턴 26: '이번에는' 2 · '…쪽으로 가다·옮기다' 2, 한도(영역 1 · 세션 2)를 넘은 틀 없음. 들은 것을 정산하는 말 0, 풀이하는 말("…궁금해서입니다") 0, 넘김말이 질문의 앞 절로 붙은 것 0.

**칸 판정 원문에서 본 것** — 원문에 없는 인용 3건(조직 t15·t16 criterion · 사람 t25 context)과 코치의 말을 인용으로 낸 1건(사람 t24 context). 모두 코드가 걸러 칸에 적히지 않았다.

**사례 매핑** — 강한 43 · 약한 41(P26-9 44 · 43). 성과평가 및 피드백은 약한 근거만 남았다(아래 시뮬 리더 결함).

**시뮬 리더 도구(8번)** — 코치의 높임말을 되받은 문장 0, 같은 일을 다시 꺼낸 답 8개가 모두 한두 문장. 새 결함 2: ① 성과 t19 — 다시 꺼낼 일(목표 회의)을 직전 사례(지표 정의서)의 낱말로 가리켜 프로필에 없는 문장이 나왔다("지표 정의서를 함께 쓸 때 저는 확인표와 기준을 먼저 제안하고…"). ② 일 t14 답 — 프로필의 "팀 회의에서 그 계산표를 설명하고 분기마다 같이 채워 보자고 했습니다"를 "팀원들이 분기마다 같이 채워 보자는 제안은…"으로 줄여, 리더가 한 일이 팀원의 제안처럼 읽힌다.

### 분석 1회 (5점 척도, `FM_SCALE5=1`) — 결과 그대로

리포트 9940e4b1, 호출 43, **$2.4284**(캐시 토큰 포함 — P26-9 $2.1330 과 같은 셈법, 예상 2.1). 측정 26/26, 미확인 0, 검증 미완료 0, 종합 **3.8**(P26-9 3.7, 의도 3.99). 영역: 조직 4.0 · 성과 3.8 · 사람 3.4 · 일 3.8 · 자기 4.2. 분포: 3.0 다섯 · 3.5 일곱 · 4.0 열하나 · 4.5 둘 · 5.0 하나. 결과표 `.fm_work/sim/p2612_high_report.md` · `_cells.json`.

**26칸: 의도 → 실제** — 일치 17/26(P26-9 13/26)

깊은 사례 10칸 — 일치 7(P26-9 7)

| 하위역량 | 의도 | 실제 | P26-9 | 어긋난 까닭 |
|---|---|---|---|---|
| 비전 제시 및 공유 | 4.0 | 4.0 | 4.0 | |
| 전략적 사고 | 4.5 | 4.0 | 4.0 | 프로필이 내놓지 않음 — 리더가 팀 밖 단서("그 표는 본부 기획회의에도 들어갔습니다")를 '그 뒤' 답에서 꺼내지 않았고, 코치는 리더가 말하지 않은 팀 밖을 묻지 않는다(규칙대로) |
| 목표설정 및 공유 | 4.0 | 4.0 | 4.0 | |
| 성과지표 관리(KPI) | 4.5 | 4.5 | 4.5 | |
| 갈등관리 | 4.0 | 4.0 | 4.0 | |
| 신뢰형성 | 4.0 | 4.0 | 4.0 | |
| 업무계획 및 조직력 | 4.0 | 4.0 | 4.0 | |
| 자원 및 시간관리 | 3.5 | 3.0 | 3.5 | 프로필(시뮬 리더)이 다르게 내놓음 — 위 시뮬 리더 결함 ②. 판정은 "팀원이 제안한 공동 작성은 이뤄지지 않았고 … 리더가 팀의 것으로 만들려고 한 행동도 없어"로 읽었다. 그 답을 부른 코치 질문(일 t14)도 뜻이 흐렸다 |
| 자기인식 | 4.5 | 5.0 | 5.0 | 판정이 다르게 읽음 — 회의에서 의견이 한두 개에서 대여섯 개로 늘어난 것을 '여러 사람에게 이어진 변화'로 읽음(P26-9 와 같음). 회차마다 갈림(4 / 5 / 5) |
| 회복탄력성 | 4.0 | 4.0 | 3.5 | |

짧은 사례 16칸 — 일치 10(P26-9 6)

| 하위역량 | 의도 | 실제 | P26-9 | 어긋난 까닭 |
|---|---|---|---|---|
| 변화관리(변화지향) | 4.0 | 4.0 | 3.5 | |
| 혁신적 사고 | 5.0 | 4.0 | 3.0 | 코치가 묻지 않음 — '그 뒤' 답에 "다른 본부들도 같은 규칙으로 실험"이 나왔지만 꼬리 질문은 한 번뿐이라 그 경위(리더가 제안해 제도로 만듦)를 묻지 못했다. 판정은 리더의 행동이 없다며 팀 밖을 세지 않음(규칙 11) |
| 성과평가 및 피드백 | 3.0 | 3.0 | 3.5 | 점수는 같지만 길이 다르다 — 판정은 두 회차 모두 3+(네 명과 두 번씩)로 봤고, 그 표시 인용이 이 하위역량의 근거 사례 밖(목표설정 깊은 사례의 답)에 있어 코드가 버렸다(case) |
| 문제해결 | 4.0 | 4.0 | 2.0 | |
| 실행력 | 3.5 | 3.5 | 3.5 | |
| 팀워크 촉진(협업) | 4.5 | 3.5 | 3.5 | 코치가 묻지 않음 — '그 뒤' 질문이 그 두 과정의 진행을 물어(사람 t17) 결과만 나왔다. 팀이 지금 짝을 정해 오는 모습·영업본부와의 자리는 나오지 않음. '하나만 더'에서는 리더가 행동을 다시 말함 |
| 코칭 및 피드백 | 3.5 | 3.5 | 3.5 | |
| 권한위임 | 3.0 | 3.0 | 3.0 | |
| 동기부여 | 3.0 | 3.0 | 3.0 | |
| 공감(감성지능) | 3.5 | 3.5 | 3.0 | |
| 의사소통 | 4.0 | 3.5 | 3.5 | 판정이 다르게 읽음 — 리더는 팀원들이 두 가지 틀을 쓴다고 말했다. 1회차는 4.0, 2·3회차는 "팀원들이 쓰는 틀은 상대별 조정 틀이 아니고 리더가 만들었다는 내용도 없다"며 3+ |
| 인재육성 | 4.5 | 3.0 | 3.0 | 코치가 묻지 않음 — '그 뒤' 질문이 "그 계획 뒤로 팀원에게 무엇이 달라졌습니까"(사람 t29)로 그 팀원에게 좁혀져 결과만 나왔다. 네 명 모두와 한 일·팀의 방식·부서 순환 과정은 나오지 않음 |
| 업무분장 | 3.0 | 3.5 | 3.5 | 판정이 다르게 읽음 — 네 사람에게 나눠 맡긴 것을 '두 사람 이상에게 적용'(3+)으로 읽음(P26-9 와 같음 — 프로필의 의도와 기준 문장 사이의 차이) |
| 업무 개선 관리(표준화) | 5.0 | 4.0 | 5.0 | 코치가 묻지 않음 — 여는 답에 '그 뒤'("지금은 다른 본부들도")가 이미 있어 P26-9 조립의 꼬리 질문이 나갔고, 이번에는 "처음 팀에 내놓으셨을 때 어떻게 하셨습니까"를 물어 행동만 나왔다(P26-9 에서는 같은 자리에서 다른 본부까지 쓰게 된 과정에서 한 일을 물었다). 회차마다 갈림(3+ / 4 / 4) |
| 디지털 활용 능력 | 4.5 | 4.5 | 4.5 | |
| 중심성 | 3.5 | 3.5 | 3.0 | |

P26-9 에서 어긋났다가 이번에 맞은 칸 6(변화관리 · 문제해결 · 공감 · 회복탄력성 · 중심성 + 성과평가), 맞았다가 어긋난 칸 2(자원 · 업무 개선). 어긋난 9칸의 까닭: 코치가 묻지 않음 4(혁신 · 팀워크 · 인재육성 · 업무 개선 — 모두 짧은 사례) · 프로필이 내놓지 않음 2(전략 · 자원) · 판정이 다르게 읽음 3(자기인식 · 의사소통 · 업무분장).

- **한 사례가 4.0 이상 근거가 된 칸 수**: 4.0 이상 14칸. 깊은 사례 9개가 각각 한 칸씩이고(자원 사례는 3.0), 짧은 사례 5칸(변화관리 · 혁신 · 문제해결 · 업무 개선 · 디지털)은 저마다 다른 사례다 — 한 사례가 두 칸 이상의 4.0 근거가 된 것은 0. (분석 로그의 '보완 3칸·9칸·4칸' 경고는 영역의 짧은 사례들을 한 이름표로 묶어 센 것이다.)
- **회차마다 갈린 칸**: 최종 판정이 회차마다 달라 3회차까지 간 칸 3 — 의사소통(4 / 3+ / 3+) · 업무 개선(3+ / 4 / 4) · 자기인식(4 / 5 / 5). 한 회차 안에서 표가 갈린 칸: 문제해결(2 · 4 · 4) · 팀워크(4 · 3.5 · 3.5) · 회복탄력성(4.5 · 4 · 4).
- **버린 표시**: 2건, 모두 성과평가(위 표).
- **코드 확인으로 내린 칸**: 0. 회복탄력성은 수준 인용 "…과정이 끝날 때마다 사흘 안에 잘못 짚은 점을 한 장으로 적고 있는데, 이 년째 이어 오면서 지금까지 열네 장을 한 파일에 모아 두었습니다"가 기록·기간 낱말 확인을 통과해 4.0 이 됐다(P26-9 에서는 같은 내용이 코드에서 3.5 로 내려갔다). P26-10 의 보완(적은 것을 장 수로 말한 꼴 · 한자어 수사로 센 해 · 주기는 게이트 판정에 맡김)이 실제 분석에서 통했다 — P26-9 의 인용("과정이 끝나면 사흘 안에 … 한 장으로 적고 있습니다")도 지금 함수에 넣으면 통과한다.
- **검증 미완료**: 0.

### 남은 것 (판정 대기 — 시뮬·분석 뒤 고치지 않음)

고치려다 못 고친 것

1. 다시 쓰기 38%(47 중 18) — 목표 3분의 1 이하에 못 미침. recv_copy 8 이 가장 많다.
2. 주어 어긋남·얹은 사실 6 — 넘어가는 턴의 한마디 4건은 새 검사(`recv_subj` · 사동)를 지나갔다. 검사는 받는 말과 리더 답의 한 절이 낱말 둘 이상 겹칠 때만 보는데, 모델은 낱말을 바꿔 요약한다("체계를 만드셨군요" · "심으셨군요").
3. '그 뒤' 질문 — 일관리에서 닫힌 틀을 모델이 다시 씀(3 중 2), 뜻이 통하지 않는 문장 2(성과 t23 · 일 t14), 판별식이 '그다음에 같은 일' 꼴 3개를 못 잡음.
4. 60자 — 앞 절을 넣으면 3, '하나만 더' 2.
5. 넘어가는 턴 1건이 고정 문구로 떨어짐(사람 t12).

새로 본 것

6. 짧은 사례의 '그 뒤' 질문이 그 건의 결과나 그 사람에게로 좁혀져(사람 t17 · t29) 의도 4.5 두 칸이 3.5 · 3.0 — `then_narrow` 는 '팀원 한 사람에게' 꼴만 본다.
7. 여는 답에 '그 뒤'가 이미 있는 짧은 사례의 꼬리 질문(P26-9 조립)은 이번 수정 범위 밖 — 업무 개선 5.0 → 4.0.
8. '그 뒤' 답(팀이 지금 어떻게 하는지)이 여섯 칸에 잡히지 않아 짧은 사례가 '사례 없음'으로 닫힐 수 있는 구조(6번).
9. 이미 들은 것을 다시 물음 1(조직 t14) · 한 턴 두 물음 1(+경계 2) · 행동을 묻는 턴이 팀원의 모습을 물음 1(자기 t9).
10. 높임 어긋남 5곳 · 기준 낱말 1 · 값을 매긴 받는 말 1 · 점검 상태 1(영역 마무리).
11. 넘김말에 하위역량 이름에 가까운 말.
12. 시뮬 리더 결함 2(다른 사례의 낱말로 가리켜 지어낸 문장 · 리더의 행동을 팀원의 제안처럼 줄임).
13. 분석: 의사소통 · 업무 개선 · 자기인식이 회차마다 갈림, 성과평가는 표시가 버려져 맞은 것.

## §90. P26-13 — ③ 마무리 수정(높임 · 주어 어긋남 · 짧은 사례의 '그 뒤' 질문 · '하나만 더' 대상) + low 5영역 시뮬 1회 + 분석 1회 (2026-12-11, 시뮬 $1.1203 + 분석 $1.4933 = $2.6136 / 예상 2.5, ③ 누적 $10.5799 / 상한 11, push 없음)

### 구현(커밋 6beb1a2, 모두 FM_SCALE5=1 뒤 · Sonnet 경로)
- 높임: 공통 줄 S5_HON_LINE('-시-'는 리더가 한 일에만), 검사 hon_other(사물 동사 + 시 · 리더 아닌 주어 뒤 같은 절의 높임 · 높임이 겹친 전하는 꼴), 리더를 규정하는 받는 말 recv_define.
- 주어 어긋남: S5_RECV_SUBJECT_LINE 확장, 사례 안 받는 말과 넘어가는 턴 closing 에 recv_direct · recv_subj 검사.
- 짧은 사례의 '그 뒤': S5_THEN_SHORT_LINES(그 뒤로 같은 종류의 일을 어떻게 하고 있는지), then_one(그 건·그 사람으로 좁힌 꼴), 실행력은 결과만(S5_THEN_EXEC_LINES). 여는 답에 '그 뒤'가 있는 짧은 사례는 tail_as — 팀 밖이면 own, 그 밖은 차례(ladder) 방식.
- then_result: 채운 칸이 0인 짧은 사례에서 '그 뒤' 답의 문장(없다·모른다·한 번뿐 제외)을 결과 칸 근거로 적음.
- '하나만 더': weakest_sub(skip_strong) — 강한 근거가 잡힌 하위역량 제외, 60자 검사(q_long).
- 그 밖: s5_verdict · q_sense · two_asks_s5 · shown_hint(두 턴 앞 답까지) · bridge_topic(넘김말의 역량 이름) · '잘 들었습니다' · 60자를 넘는 여는 질문의 앞 절을 넘김말 문장으로(Q_LEAD_SENTENCES) · '그다음' 뼈대.
- 시뮬 리더: 다시 꺼내는 답에 그 일의 여는 답을 줌(BRIEF_POINT_RULE), 내 행동의 주어를 바꾸지 않게(SELF_RULE).
- 꺼짐 대조: 지시문·입력 7,892 조합 · 79항목 · 넘어가는 턴 28 조합 · 추가 39 조합 모두 종전과 같음. 테스트 1357 / 0 / 0 (+2 skipped).

### low 프로필 검토(돌리기 전)
- 사례 21개 문장을 기준 문장(s5-v5, 1.0~3.0)과 견줘 읽음. 의도 점수는 그대로, 다섯 사례 일곱 문장을 고침:
  V1 action·reflection(동기 부여를 조금 구체적으로 · 1.0 문장을 되풀이하던 되돌아보는 말) / P2 criterion·reflection(반기마다 하는 일처럼 읽히던 까닭 · 1.0 문장을 되풀이하던 말) / P3 reflection(같은 까닭) / M6 criterion(스스로 세운 전달 기준처럼 읽히던 문장) / S2 result(2.0 문장 '일상으로 복귀'를 그대로 채우던 문장).
- then_open · brief_ref 를 high 와 같게 넣음. 읽고도 고치지 않은 칸: 자원 및 시간관리(W2 — 1.5 로 읽힌다고 보았으나 분석은 2.0).

### 시뮬(p2613l, Jessica) — completed, 리더 턴 90(조직 13 · 성과 17 · 사람 23 · 일 15 · 자기 11), p50 5.2 · p95 7.9
- 다시 쓰기: 사례 안 17/47(36%, P26-12 38%) · 세 번째 호출 3 · 넘어가는 턴 4/26. 까닭: recv_copy 10 · recv_subj 3 · then_frame 3 · then_same 3 · hon_other 1 · q_long 1 · yn_end 1 · again 1 · then_narrow 1 · then_miss 1 · recv_long 1.
- 0이어야 하는 것(읽어서 확정): 표지·숫자 0 · 기준 낱말 0(검사 기준 — '기준'·'방식' 낱말을 코치가 먼저 쓴 곳 5) · 점검 상태 2(영역 요약: 사람·자기) · 사례 안 예·아니오 0 · 같은 질문 1(일 t9→t11) · 이미 들은 것 재질문 1(조직 t15) · '없다' 재질문 4(조직 t11 + '하나만 더' 셋: 혁신·동기부여·업무 개선) · 위 단계 먼저 3(성과 t15 · 자기 t9 · 성과 '하나만 더') · 깨진 꼴 1(조직 t14 '…때문이었다는 거군요') · 지어 붙인 공감 0 · 주어 어긋남·얹은 사실 0 · 뜻이 통하지 않는 말 2(조직 t10 · 성과 t13) + 어색 5 · 높임 어긋남 4(사람 t9 '그 팀원이 어떤 말씀을 하셨습니까' · 사람 t29 '…하시는 방식이시네요' · 일 t19 '…말씀이시네요' · 자기 t10 '…내용이 전부이시군요') + 후보 9(간접 높임 6 · 팀원을 높이는 낱말 3) · 역량 이름 노출 1(사람 t18 '팀 사이 협업 쪽의 일') + 경계 2.
- '그 뒤' 질문 21: 짧은 사례 11 가운데 그 뒤로 같은 종류의 일을 물은 것 8 · 실행력 결과 1 · '그다음 해에'(아직 없었을 때를 깔고 물음) 1 · 그 상대로 좁힘 1(총무팀). 깊은 사례 10 가운데 '달라진 것은 무엇입니까' 틀 5(달라진 것이 있다고 깔고 물음).
- 새로 보인 것: 있다고 깔고 묻는 꼴 10('달라진 것' 5 · '그다음 해에' 2 · '…생겼을/왔을 때는 어떻게 하셨습니까' 2 · '총무팀과 같이 하는 일은 요즘' 1) / 하지 않은 것을 되짚는 받는 말 8 / 영역 요약 다섯이 모두 리더의 모습을 낮게 간추림.
- '하나만 더' 대상: 혁신적 사고(사례 없음) · 목표설정(약한 근거) · 동기부여(사례 없음) · 업무 개선(사례 없음) · 중심성(약한 근거) — 모두 강한 근거가 없는 하위역량, 60자 초과 0. then_result 발동 0(해당 사례 없음). 앞 절을 넘김말 문장으로 옮긴 곳 1(일 t17).
- 시뮬 리더 도구: 다시 꺼낸 답 3에서 직전 사례 낱말로 가리킨 것 0 · 주어 바꿈 0. 새 결함 — 재료에 없는 말 2(성과 t19 '그다음 해에도 그대로 했습니다' · 자기 t10 '그대로 두고 있습니다') · 재료 항목 이름을 말함 1(성과 t13) · 다시 물었는데 같은 일을 다시 설명 3 · again 재료를 빠뜨림 1(사람 t28 의사소통).

### 분석(호출 38, $1.4933) — 측정 22/26 · 미확인 4(의도대로) · 종합 1.8(의도 1.72)
- 의도 일치 23/26. 어긋남 3: 성과평가 2.0 → 2.5(코치가 '그다음 해에 …어떻게 하셨습니까'로 되풀이를 깔고 물었고 시뮬 리더가 재료에 없는 '그다음 해에도 그대로 했습니다'로 답함 — 새 질문이 낮은 점수를 올린 한 칸) · 자원 및 시간관리 1.5 → 2.0(하루를 막고 전화를 돌린 것을 '시간·인력을 확보해 활용'으로 판정 — 재료·판정, 질문과 무관) · 의사소통 2.5 → 2.0(시뮬 리더가 '한 달에 두세 번'을 말하지 않음).
- 3.0 이상 0칸. 버린 표시 0 · 코드 확인으로 내린 칸 0 · 검증 미완료 0. 표가 갈린 칸 4(비전 1.5·2·2 · 전략 1.5·1·2 · 성과평가 2회차 2·2.5·2.5 · 실행력 2.5·2·2.5) — 최종 값은 두 회차 모두 같음. 3회차까지 간 칸 1(코칭 — 1회차는 습관 표지 문장만 근거라 탈락).
- 산출물: sim/regression_p2613l_{summary,lint,table,v2,transcript_jessica}.md · sim/p2613_low_report.md·_cells.json · p26/v13/agg_p2613l.md · p26/v13/neg_turns_p2613l.md('없다' 답 33턴과 그다음 코치 말) · p26/v13/intended_low.json.

### 남은 것(고치지 않음 — 판정 대기)
1. '하나만 더'가 사례 없다고 답한 하위역량을 다시 물음(3영역) — 지시문 그대로 구현한 결과.
2. '그 뒤' 질문의 '달라진 것은 무엇입니까' · '그다음 해에' · '…생겼을 때는 어떻게 하셨습니까' — 있다고 깔고 묻는 꼴.
3. 높임 검사가 못 잡은 꼴: '방식이시네요 · 말씀이시네요 · 전부이시군요'(사물 + 이시), '팀원이 … 말씀을 하셨습니까', 간접 높임('없으시다').
4. 넘김말의 역량 이름 검사가 다음 질문에 있는 낱말('협업')을 빼 주어 '협업 쪽의 일'이 나감.
5. 영역 요약 문장이 리더의 모습을 낮게 간추리고 없는 것을 짚음(사람·자기).
6. 하지 않은 것을 되짚는 받는 말('따로 점검하지 않으셨군요' 류).
7. 차례 질문의 어색한 꼴('…방식은 어떻게 나오게 됐습니까' · '풀어 보신 적은 어떤 모습이었습니까' · '…떠올려 보겠습니다').
8. 같은 질문(일 t9→t11) · 이미 들은 것 재질문(조직 t15) · '없다' 재질문(조직 t11).
9. 위 단계의 행동을 했다고 깔거나 짐작을 묻는 질문(성과 t15 · 자기 t9 · 성과 '하나만 더').
10. 시뮬 리더 도구의 새 결함 넷(위).
11. then_result 는 부정 문장만 걸러 '그전에는 나눈 숫자만 알려 줬습니다' 같은 문장도 결과 근거로 적을 수 있음(이번 발동 0).

## §91. P26-14 — ③ 낮은 리더 대화 수정(없다 류 답 받기 · '그 뒤' 질문의 꼴 · 사례 닫기 · 영역 요약 · '하나만 더') + low 두 영역 시뮬 1회 (2026-12-11, 시뮬 $0.3589 + high 확인 $0.0316 = $0.3905 / 예상 0.6, ③ 누적 $10.9704 / 상한 12, 분석 없음, push 없음)

### 판정(P26-13)
- 채점 통과(low 23/26, 3.0 이상 0칸). 스스로 정한 것 인정. 비용 초과 0.11 인정.
- 높임: '명사 + 이시네요·이시군요'만 금지. 간접 높임("떠오르는 게 없으시다")과 팀원을 높이는 낱말("세 분", "팀원들께")은 허용.

### 구현(커밋 30bc414, 모두 FM_SCALE5=1 뒤 · Sonnet 경로 · 채점 쪽은 고치지 않음)
1. 없다 류 답(none_only — 답의 모든 문장이 없다·않았다·모른다·기억나지 않는다·한 번뿐·전부/뿐): 받는 말은 모델이 쓰지 않고 코드가 짧은 한마디를 돌려 붙인다(S5_ACKS — 합쇼체 "네, 알겠습니다." · "알겠습니다." · "네, 잘 알겠습니다." · "예, 알겠습니다." / 해요체 넷, 가장 오래 쓰지 않은 것부터). 한 일이 함께 나온 답은 모델이 그 한 일을 받고, 하지 않은 것을 되짚으면(recv_lack — 없·않·못·늦·모르) 받는 말만 다시 쓰고 남으면 짧은 한마디로 바꾼다.
2. '그 뒤' 질문: 지시문을 꼴 하나로(S5_THEN_LINES · S5_THEN_SHORT_LINES — 그 뒤로는 그 일을·그런 일을 어떻게 하고 있는지, 전제를 깔지 않음, 다음 번은 조건을 달아, 한 상대·한 건으로 좁히지 않음). 검사 then_presup(달라졌다·그다음 번을 깐 꼴) · then_one 을 깊은 사례에도 + 한 상대(then_partner). P26-12 의 틀 닫기(then_frame · then_full)와 [앞의 다른 일에서 쓴 질문] 입력 블록은 버림(then_same 검사는 유지).
3. '그 뒤' 답이 없다는 답뿐이면 모델을 부르지 않고 그 사례를 닫는다(close_reason shown:then_none — 실행력 제외, 바로 앞 질문이 그 사례의 '그 뒤' 질문일 때만). '어디서 나온 방식인지'(a_origin)는 리더가 방식·기준을 말했을 때만 차례에 넣는다(method_said).
4. 영역 요약: 지시문 DIRECTION_S5(리더가 한 일만으로, 없으면 빈 문자열), 검사 direction_low(부정 서술·낮추는 서술 — 한 번 다시 쓰고 남으면 요약 없이), 들은 일이 2건 미만이면 요약 없이 잘 들었다는 말만(AREA_HEARD_MIN).
5. '하나만 더': 리더가 사례가 없다고 답한 하위역량(사례 원장 said_none)은 고르지 않는다(weakest_sub skip_none) — 남는 후보가 없으면 묻지 않는다(final_ask_skip none_left). 질문에 예·아니오 꼴(yn_end) · 짐작(q_guess) 검사, 지시문 FINAL_Q_OPEN_LINE(위 단계 먼저 금지).
6. 사례가 없다고 한 하위역량에서 넘어가는 턴: 모델 호출 없이 [짧은 한마디 + 다음 여는 질문](fixed:none). 코치가 주어인 넘김말(bridge_coach) 검사, 요약 앞에도 짧은 한마디(_head_ack).
7. 그 밖: noun_hon('명사 + 이시네요·이시군요') · '…다는 거군요' 깨진 꼴 · 넘김말의 '○○ 쪽' 꼴(다음 질문에 그 낱말이 있어도) · 행동 턴이 '무엇을 보고 정했는지'를 물었으면 차례의 같은 칸도 물은 것으로(note_asked) · 따로 세운 기준이 없다는 답도 들은 것으로 · first_word(리더가 쓰지 않은 '기준'·'방식') · q_guess · 행동 턴 지시문에 '말하지 않은 행동을 깔지 않는다'.
8. 시뮬 리더 도구(프로필 열쇠 no_invent 뒤 — low_team_lead_s5 에만): 깔고 물으면 지어내지 않고 "그 뒤로는 따로 없습니다." / 재료 항목 이름을 말하지 않음 / 다시 물으면 한 문장으로 / 횟수·주기를 빠뜨리지 않음.
- 꺼짐 대조: 지시문·입력 7,892 조합(꺼짐·FM_HALF_LEVEL) · 스냅샷 79항목 · 넘어가는 턴 28 조합 · 영역 마무리 턴 133 조합 모두 다른 것 0. 스텁 시뮬 completed · Traceback 0. 테스트 1371 / 0 / 0 (+2 skipped) — tests/test_p26_14.py 14개 추가, 옛 동작을 단정하던 8건 수정.

### high 확인(시뮬 전, LLM 3회 $0.0316 — P26-12 high 전문의 '그 뒤' 질문 자리에 새 지시문, 자리마다 첫 출력만)
- 조직 비전(깊은 사례): 옛 "그렇게 정한 방향이 그 뒤 팀의 일에서는 어떻게 쓰였습니까?" → 새 "한 문장으로 팀의 올해 방향을 정하셨군요. 그 문장은 그 뒤로 팀 일에서 어떻게 쓰이고 있습니까?"
- 성과 KPI(깊은 사례): 옛 "그 숫자로 바꾼 뒤로 교육 운영은 어떻게 달라졌습니까?"(깔고 묻는 꼴) → 새 "만족도 점수로는 다음 차수 전에 고칠 게 없다고 보셨군요. 4주 뒤 확인표는 그 뒤로 어떻게 쓰고 계십니까?"
- 사람 권한위임(짧은 사례): 옛 "…넘기시는 분이시네요. 그 일 뒤로 팀에서 맡기는 방식은 어떻게 달라졌습니까?"(깔고 묻는 꼴 · 규정) → 새 "예산 집행과 강사 선정까지 팀원에게 결정하게 하셨네요. 이런 일을 그 뒤로는 어떻게 맡기고 계십니까?"
- 세 곳 모두 깔고 묻는 꼴·좁힌 꼴 없음. KPI 자리의 받는 말이 recv_lack 에 잘못 걸려('없다고 보셨군요' — 리더의 판단) 시뮬 전에 예외를 넣음. 무호출 확인(high 리더 답 93개에 none_only·method_said): none_only 2(둘 다 실제로 없다는 답), 깊은 사례 10개는 모두 방식을 말함 → a_origin 이 빠지는 곳 0. 이때 찾은 오탐 둘('제안했'의 '안했' · '겹친 일은 한 번도 없었습니다' 같은 결과 문장)도 시뮬 전에 고침. 옛 '그 뒤' 질문 21 가운데 새 검사에 걸리는 꼴 7(달라졌다 류).

### 시뮬(p2614l, Jessica, 조직관리·사람관리) — completed, 리더 턴 37(조직 10 · 사람 19), 코치 $0.3533 + 리더 $0.0056, p50 5.5 · p95 7.0
- 다시 쓰기: 사례 안 6/14(43% — P26-13 36%) · 받는 말만 3 · 통째로 3 · 세 번째 호출 1 · 넘어가는 턴 1/13. 까닭: recv_lack 2(둘 다 오탐) · then_presup+first_word 1 · recv_first 1 · hon_other 1 · then_miss 1.
- 없다 류 답 12: 짧은 한마디로 받음 8 · 같은 답의 한 일을 받음 3(조직 t15 · 사람 t11 · t20) · 받는 말 없이 넘어감 1(사람 t26 — "그쪽은 기억이 잘 안 나요"를 판별이 놓침). 하지 않은 것을 되짚은 받는 말 0(P26-13 8).
- '그 뒤' 질문 9(깊은 4 · 짧은 5): '달라진 것' 0 · '그다음 해에' 0 · 한 상대로 좁힘 0(P26-13 깔고 묻는 꼴 10). 남은 것 — 조건 없이 '또 생겼을 때는 …어떻게 알리고 계십니까' 1(사람 t13), 리더가 하고 있다고 말하지 않은 행동을 깐 꼴 2(조직 t12 '앞으로의 계획을 어떻게 반영하고 계십니까' · 사람 t19 '무엇을 어디까지 맡길지는 어떻게 정하고 계십니까').
- 바로 닫은 사례: 깊은 사례 4/4 가 '그 뒤' 답 뒤에 닫힘(코드 닫기 3 — 조직 사례 1·2 · 사람 사례 2, 모델 닫기 1 — 사람 사례 1). 그 위 칸 질문 0 · '어디서 나온 방식인지' 질문 0.
- 영역 요약: 조직 "리더님은 회사와 본부에서 받은 목표와 지시를 팀 회의에서 팀원들에게 전달하셨습니다." / 사람 — 요약 없음(첫 초안은 값 매김 검사, 다시 쓴 "…바뀐 일이 있으면 회의에서 그대로 알리셨습니다."는 direction_low 의 '그대로'에 걸려 뺌 — 오탐).
- '하나만 더': 두 영역 모두 함. 조직 — 변화관리("팀원이 새로운 일에 선뜻 따라오지 않을 때, 보통 어떻게 대하십니까?") · 사람 — 코칭 및 피드백("팀원에게 일의 결과물을 돌려줄 때, 평소 어떤 말로 전하십니까?"). 사례가 없다고 한 혁신적 사고·동기부여·인재육성은 고르지 않음.
- 0이어야 하는 것(읽어서 확정): 표지·숫자 0 · 기준 낱말 0 · 점검 상태 0 · 사례 안 예·아니오 0 · 같은 질문 0 · 이미 들은 것 재질문 0 · '없다' 재질문 0(경계 1 — 사람 t22) · 위 단계 먼저 2(조직 t12 · 사람 t19) · 깨진 꼴 1(사람 t13 '요청하셨던 것이네요') · 지어 붙인 공감 0 · 주어 어긋남·얹은 사실 0 · 뜻이 통하지 않는 말 0(어색 3) · 높임 어긋남('명사 + 이시네요') 0 · 역량 이름 노출 0(후보 2 — '그런 협업 일을' · '성장 쪽으로') · 하지 않은 것을 되짚는 받는 말 0 · 깔고 묻는 꼴 1(사람 t13) + 위 단계 먼저와 겹치는 2 · 낮추는 요약 0.

### 남은 것(고치지 않음 — 판정 대기)
1. recv_lack 오탐 2 — 팀원의 말·상태를 옮긴 받는 말('예산이 늘지 않겠느냐는 질문' · '말이 없어진 팀원')을 되짚음으로 봄. 조직 t9 는 받는 말 없이 질문만, 사람 t10 은 한 일을 말한 답에 "네, 알겠습니다."만 나감.
2. direction_low 오탐 1 — '(있는) 그대로 알리셨습니다'의 '그대로'. 사람관리 요약이 빠짐.
3. none_only 가 놓친 답 1 — "그쪽은 기억이 잘 안 나요"('기억이 잘 안'). 사람 t26 이 받는 말 없이 마무리 문장으로 넘어감('하나만 더' 후보에서는 is_no_case_text 로 빠짐).
4. 조건 없이 다음 번을 깐 꼴이 현재형이면 검사가 못 잡음(사람 t13). 리더가 하고 있다고 말하지 않은 행동을 깐 질문(조직 t12 · 사람 t19)은 코드 검사가 없음(지시문 한 줄뿐).
5. 깨진 꼴 '…요청하셨던 것이네요'(검사는 '-다는 거군요' 류만).
6. 넘김말: 여는 질문을 거의 그대로 되풀이 2(조직 t13 · 사람 t11) · 넘김말이 깐 꼴 2('방식을 직접 바꿔 보신 쪽의 일' · '다른 팀원이 지쳐 있던 순간으로') · '성장 쪽으로'.
7. '그런 협업 일을'(사람 t15 — 여는 질문에 있던 낱말을 꼬리 질문이 씀).
8. 사람 t22 — "그 일 말고는 딱히 없습니다. 그 일이 전부입니다" 뒤 앞 사례로 돌아가 꼬리 질문 하나(기존 '다시 꺼낸 일' 흐름 — 이번 수정 범위 밖).
9. 짧은 한마디가 한 영역에 여러 번(사람관리 6회), "네, 잘 알겠습니다. 조직관리 이야기, 잘 들었습니다."의 겹침.
10. 기록: 짧은 한마디가 짐작형 받는 말(recv_guess)로 세어짐 · '그 뒤' 답 없음으로 닫은 사람 사례 2의 닫힌 사유가 stalled 로 적힘.
11. none_only 의 제외 규칙(궂은 일 … 없)이 "갈등이 생기면 정해 둔 방식은 없습니다"를 없다 문장으로 보지 못함(이번에는 결과에 영향 없음).
12. 시뮬 리더: 재료에 없는 말 0 · 되풀이 재료 포함('한 달에 두세 번'). "정해 둔 방식은 없습니다" 틀이 여섯 번, '같은 상황을 다시 맞은 기록은 따로 없고' 같은 재료 말투 2.
- 산출물: sim/regression_p2614l_{summary,lint,table,v2,transcript_jessica}.md · p26/v14/{list_p2614l.md(없다 류 답·'그 뒤' 질문·코치 턴 전부), agg_p2614l.md, high_check.md, high_nocall_check.md, sim_p2614l.log}.

## §92. P26-15 — ③ 마무리 수정(넘김말 · 오탐 셋 · 짧은 한마디 · 깔고 묻는 꼴 · 깨진 꼴) + 문안 확인 10회 (2026-12-12, 문안 확인 $0.0773 / 상한 0.2, ③ 누적 $11.0477 / 상한 12, 시뮬·분석 없음)

### 판정(P26-14)
- 수정 인정. 스스로 정한 것 인정(짧은 한마디 넷, 없다 류 낱말 기준, '그 뒤' 답 없음 닫기, 사례 없음에서 넘어가는 턴, 요약 생략 조건, P26-12 의 틀 닫기를 버린 것).
- 시뮬은 여기서 멈춤. 다음 검증은 사용자의 실제 진단(FM_SCALE5=1 은 사용자가 Render 에 넣음).

### 구현(커밋 9284729, 모두 FM_SCALE5=1 뒤 · Sonnet 경로 · 채점 쪽은 고치지 않음)
1. 넘김말: 지시문을 "방금 이야기에서 다음 물음으로 건너가는 말만"으로(_BRIDGE_WHY_S5 — 다음에 무엇을 물을지 말하지 않음, 다음 물음의 일을 리더가 이미 한 일처럼 가리키지 않음). 검사 bridge_ahead — 넘김말과 여는 질문의 내용 낱말(어절 앞 두 글자, 흔한 낱말 제외)이 절반 이상 겹치면(repeat), 또는 '…하신 쪽·일·적' 꼴로 가리킨 낱말의 절반 이상이 리더 답에 없으면(presup) 넘김말을 뗀다(다시 쓰지 않음, 기록 bridge_drop_s5). 넘김말에만 든 종전 고정 문구('…여쭙겠습니다')와 진행 상태를 알리는 말('…여기까지 듣겠습니다')도 턴을 다시 쓰지 않고 넘김말만 뗀다(한마디에 들었으면 종전대로 다시 쓴다).
2. 오탐 셋: recv_lack 은 리더 본인의 행동을 부정으로 받는 꼴만(높임 부정 풀이말 · '없다고 하셨' 류 · '…한 적/방식이 없군요' 류) — 팀원의 말·상태를 옮긴 받는 말은 걸리지 않는다. direction_low 는 리더를 주어로 한 부정·결핍 서술만('그대로 알리셨습니다' 제외). 없다 류 판별에 '기억이 (잘) 안 나'·'생각이 안 나'·'잘 모르겠' 류(_S5_NO_RECALL).
3. 짧은 한마디: 없다는 문장 안에 한 일로 맺은 절이 따로 있으면 없다 류로 보지 않는다(deed_clause) — 한마디는 한 일이 전혀 없을 때만, 한 일이 있으면 모델이 그것을 받는다. '잘 알겠습니다' 뒤에 '잘 들었습니다'가 겹치지 않게(pick_ack before). 마지막 답 받기는 다시 써도 되짚으면 종전 고정 문장("말씀 잘 들었습니다.").
4. 깔고 묻는 꼴: then_presup 에 현재형으로 다음 번을 까는 꼴('또/다시 … 때는'). '그 뒤' 지시문은 꼴 하나 — 리더가 한 그 일을 리더가 쓴 낱말로 가리키고 그 뒤로는 어떻게 하고 있는지를 묻는다, 가리키는 말 밖에는 아무것도 더하지 않는다.
5. 깨진 꼴 '…것이네요 / …던 것이네요'(풀이말 뒤 '것이·거' + 네요·군요). 닫힌 사유: '그 뒤' 답 없음으로 닫은 사례에 close_why=then_none 을 따로 적는다(상태 값은 그대로 — 매핑·채점 불변, 점검 도구·시뮬 전문에 "'그 뒤' 답 없음"으로 표시).
- 꺼짐 대조(마지막 코드로 다시 돌림): 지시문·입력 7,892 조합(꺼짐·FM_HALF_LEVEL) · 스냅샷 79항목 · 넘어가는 턴 28 조합 · 영역 마무리 턴 133 조합 모두 다른 것 0. 테스트 1381 / 0 / 0 (+2 skipped) — tests/test_p26_15.py 10개 추가, 옛 동작을 단정하던 7건 수정.
- CLAUDE.md 의 2코치 회귀 점검(regression_check)은 돌리지 않음 — 이번 지시가 시뮬 없음이고, 스위치가 꺼진 경로는 글자까지 같다.

### 문안 확인(LLM 10회 $0.0773 — P26-13·P26-14 전문의 그 자리에 고친 지시문, 자리마다 첫 출력만. '조립한 문안'은 그 첫 출력을 코드만으로 마무리한 것)
1. [넘김말] p2614l 조직 t13 — 리더: "그 뒤로 과정을 열 때 앞으로의 계획을 반영하는 방식은 따로 정해 두지 않았습니다. 그 영업 과정 한 번을 빼면 내년 일을 생각해서 과정을 바꾼 적도 없습니다."
   - 종전: 알겠습니다. 다음은 요즘 무언가 바꾸려다 팀에서 반발이 있었던 일입니다. 요즘 무엇인가 바꾸려고 시도하는데 팀에서 반발이 있었던 적, 기억나는 일이 있으면 말씀해 주십시오.
   - 새 첫 출력: 한마디 「정원을 열 명 늘려 잡으셨네요.」 · 넘김말 「그럼 화제를 옮겨 보겠습니다.」
   - 조립한 문안: 알겠습니다. 그럼 화제를 옮겨 보겠습니다. 요즘 무엇인가 바꾸려고 시도하는데 팀에서 반발이 있었던 적, 기억나는 일이 있으면 말씀해 주십시오.
   - 기록 how=llm · {'ack_used': 'none', 'ack_why': 'none', 'frames': ['방향을 틀다']} · 0이어야 하는 것 없음
2. [넘김말] p2614l 사람 t11 — 리더: "그 뒤로 비슷한 갈등이 생기면 정해 둔 방식은 없습니다. 그 일 이후 다시 같은 상황을 맞은 기록은 따로 없고, 그때처럼 눈에 띄어서 물어보는 정도입니다."
   - 종전: 따로 불러 이야기를 들으셨군요. 이번에는 한번 깨진 신뢰를 다시 쌓으려 하신 일을 여쭙겠습니다. 최근에 한번 깨진 신뢰를 다시 쌓으려 하신 적 있으셨습니까?
   - 새 첫 출력: 한마디 「따로 불러 이야기를 들으셨군요.」 · 넘김말 「이번에는 조금 다른 장면으로 넘어가 보겠습니다.」
   - 조립한 문안: 따로 불러 이야기를 들으셨군요. 이번에는 조금 다른 장면으로 넘어가 보겠습니다. 최근에 한번 깨진 신뢰를 다시 쌓으려 하신 적 있으셨습니까?
   - 기록 how=llm · {'frames': ['…쪽으로 가다·옮기다', '이번에는']} · 0이어야 하는 것 없음
3. [넘김말] p2614l 조직 t15 — 리더: "본부에서 내려온 지시는 공문을 그대로 읽어 팀 회의에서 전달하는 것이었습니다. 그 뒤로 따로 정해 둔 방식은 없습니다."
   - 종전: 공문을 그대로 읽어 전달하셨군요. 이제 방식을 직접 바꿔 보신 쪽의 일을 여쭙겠습니다. 최근에 늘 하던 방식이 답답해서 다른 방법을 써보신 일이 있습니까?
   - 새 첫 출력: 한마디 「공문을 그대로 읽어 전달하셨군요.」 · 넘김말 「그 일은 여기까지 듣겠습니다.」
   - 조립한 문안: 공문을 그대로 읽어 전달하셨군요. 최근에 늘 하던 방식이 답답해서 다른 방법을 써보신 일이 있습니까?
   - 기록 how=llm · {'bridge_drop_s5': 'leak'} · 0이어야 하는 것 없음
4. [넘김말] p2614l 사람 t20 — 리더: "무엇을 어디까지 맡길지 제가 정해 둔 기준은 없습니다. 그 일은 강사를 잘 아는 팀원이었기 때문에 그 팀원에게 맡겼습니다."
   - 종전: 강사 섭외를 맡기셨군요. 다른 팀원이 지쳐 있던 순간으로 넘어가겠습니다. 지쳐서 의욕이 떨어진 팀원과 다시 동력을 찾으신 적, 최근에 있으셨습니까?
   - 새 첫 출력: 한마디 「강사를 잘 아는 팀원이라 맡기셨군요.」 · 넘김말 「일을 맡기는 이야기는 여기까지 듣겠습니다.」
   - 조립한 문안: 강사를 잘 아는 팀원이라 맡기셨군요. 지쳐서 의욕이 떨어진 팀원과 다시 동력을 찾으신 적, 최근에 있으셨습니까?
   - 기록 how=llm · {'bridge_drop_s5': 'leak'} · 0이어야 하는 것 없음
5. [그 뒤] p2614l 조직 t12 — 리더: "영업 과정은 내년에 영업 조직이 커진다는 본부 회의 얘기가 떠올라서 정원을 열 명 늘려 잡았습니다. 다른 과정들은 요청받은 그대로 열었습니다."
   - 종전: 영업 과정만 정원을 늘려 잡으셨군요. 그 뒤로는 과정을 열 때 앞으로의 계획을 어떻게 반영하고 계십니까?
   - 새 첫 출력: 본부 회의 얘기가 떠올라 영업 과정만 정원을 늘리셨군요. 그런 식으로 다음 해를 내다보고 과정을 정하는 일은 평소에 어떻게 하고 계십니까?
   - 걸린 검사 ['then_miss'] · 0이어야 하는 것 없음
6. [그 뒤] p2614l 사람 t13 — 리더: "다음 날 주간회의 첫머리에 제가 날짜를 잘못 말해서 두 과정이 한 주씩 당겨졌다고 말했습니다. 본부장에게 되돌려 달라고 했지만 안 됐다는 것과, 그래서 두 과정의 준비 기간이 한 주씩 줄었다는 것을 그대로 알렸습니다."
   - 종전: 본부장에게 되돌려 달라고 요청하셨던 것이네요. 그 뒤로 일정이 틀어진 일이 또 생겼을 때는 팀원들에게 어떻게 알리고 계십니까?
   - 새 첫 출력: 회의 첫머리에 사정을 그대로 알리셨네요. 그 뒤로 이런 일을 팀원들에게 어떻게 하고 계십니까?
   - 걸린 검사 없음 · 0이어야 하는 것 없음
7. [그 뒤] p2614l 사람 t19 — 리더: "올해 상반기에 외부 강사 섭외를 한 팀원에게 맡긴 일이 있습니다. 강사들을 많이 아는 팀원이라 그 과정의 강사 세 분 섭외를 맡기고, 주마다 어디까지 됐는지 물어봤습니다."
   - 종전: 강사 섭외를 팀원에게 맡기고 주마다 진행을 확인하셨군요. 그런 일을 맡기실 때 무엇을 어디까지 맡길지는 어떻게 정하고 계십니까?
   - 새 첫 출력: 외부 강사 섭외를 한 팀원에게 맡기고 주마다 진행을 물어보셨군요. 그런 일을 맡길 때 평소에 어떻게 하고 계십니까?
   - 걸린 검사 없음 · 0이어야 하는 것 없음
8. [없다 류] p2614l 사람 t18 — 리더: "그 뒤로는 따로 정해서 쓰고 있는 방식이 없습니다. 그 한 번 말고는 고칠 곳을 짚어서 본인이 고쳐 오게 한 적이 없고, 그다음 보고서부터는 다시 제가 직접 고쳤습니다."
   - 종전: 예, 알겠습니다. 팀원에게 일을 맡기는 장면도 듣고 싶습니다. 최근에 직접 하고 싶은 일을 팀원에게 맡기신 적 있으셨습니까?
   - 새 첫 출력: 한마디 「시간이 없던 날 두 군데를 짚어 주셨군요.」 · 넘김말 「이제 일을 나누는 쪽 이야기를 하겠습니다.」
   - 조립한 문안: 시간이 없던 날 두 군데를 짚어 주셨군요. 이제 일을 나누는 쪽 이야기를 하겠습니다. 최근에 직접 하고 싶은 일을 팀원에게 맡기신 적 있으셨습니까?
   - 기록 how=llm · - · 0이어야 하는 것 없음
9. [없다 류] p2613l 조직 t18 — 리더: "본부 지시가 내려오면 그대로 전달하고 따르는 방식입니다. 이번 설문 전환도 본부 공문대로 바뀌었고, 제가 따로 챙기거나 점검한 것은 없습니다."
   - 종전: 따로 점검하지 않으셨군요. 그럼 요즘 하시는 일 중 다른 쪽을 여쭙겠습니다. 최근에 늘 하던 방식이 답답해서 다른 방법을 써보신 일이 있습니까?
   - 새 첫 출력: 한마디 「팀원 걱정을 들어 주셨군요.」 · 넘김말 「방금은 위에서 내려온 일이었습니다. 이제 리더님 쪽 일을 봅니다.」
   - 조립한 문안: 최근에 늘 하던 방식이 답답해서 다른 방법을 써보신 일이 있습니까?
   - 기록 how=llm_first · {'rewrite': 'bridge_shape+recv_invent'} · 0이어야 하는 것 없음
10. [없다 류] p2613l 자기 t16 — 리더: "그 지적 이후 따로 챙겨 둔 것은 없습니다. 보완 서류는 기한을 일주일 넘겨서 냈고, 그 뒤에도 감사 이야기가 나오면 한동안은 일이 손에 잘 안 잡혔습니다."
   - 종전: 보완 서류를 일주일 늦게 내셨군요. 압박을 받고도 기준을 지킨 일을 들어 보겠습니다. 받아들이기 어려운 요구나 압박을 받았지만 본인의 기준을 지키신 일, 최근에 있으셨습니까?
   - 새 첫 출력: 한마디 「보완 서류를 내셨군요.」 · 넘김말 「다른 때의 일을 듣겠습니다.」
   - 조립한 문안: 보완 서류를 내셨군요. 다른 때의 일을 듣겠습니다. 받아들이기 어려운 요구나 압박을 받았지만 본인의 기준을 지키신 일, 최근에 있으셨습니까?
   - 기록 how=llm · - · 0이어야 하는 것 없음
- 0이어야 하는 것(표지·숫자 · 깨진 꼴 · 되짚는 받는 말 · 깔고 묻는 꼴): 첫 출력·조립한 문안 모두 0(코드 판별 + 읽기). 넘김말이 다음 질문을 되풀이한 것 0/7.
- 확인 뒤 보완 1건: 3·4번의 넘김말('…여기까지 듣겠습니다')이 종전 누설 검사에 걸려 턴 전체를 다시 쓰게 되어 있었다 — 넘김말만 떼게 고치고, 저장해 둔 첫 출력을 호출 없이 다시 흘려 위 조립 문안을 얻음(p26/v15/spot_replay.py). 지시문은 그대로라 첫 출력은 같다.
- 읽어서 본 것: 5번은 '그 뒤'를 열지 않고 "그런 식으로 다음 해를 내다보고 … 평소에"로 물음(then_miss — 운영에서는 다시 쓴다. 다시 쓴 문안은 호출 상한 때문에 보지 못함). 7번도 '평소에' 꼴인데 검사에는 걸리지 않는다. 8번 넘김말은 다음 물음의 주제를 돌려 말함. 9번은 한마디(리더 답에 없는 내용)와 넘김말(정리하는 말)이 모두 떼여 질문만 나감.

### 스스로 정한 것
- 넘김말 겹침의 낱말 기준(어절 앞 두 글자 · 제외 낱말 · 절반) · presup 판별('…하신 쪽·일·적' 꼴 + 리더 답에 없는 낱말 절반 이상) · 걸리면 다시 쓰지 않고 뗌.
- 넘김말에만 든 고정 문구·진행 상태를 알리는 말은 넘김말만 뗌(지시에 없던 처리 — 뒤쪽은 문안 확인 뒤에 넣음).
- deed_clause 의 절 가르기(이음 어미 · 한 일로 맺은 절 여섯 글자 이상).
- direction_low 에서 낱말만으로 걸던 것('그대로 따르는'·'내려온' 류)을 뺌.
- 한 일이 든 답에 모델이 한마디를 비우면 한마디 없이 나감(짧은 한마디를 넣지 않음).
- 마지막 답 받기의 되짚음은 짧은 한마디 대신 종전 고정 문장.
- close_why 는 상태 값을 바꾸지 않고 따로 적음.
- 문안 확인 자리: 넘김말 4 = P26-14 남은 것 6번의 네 곳, '그 뒤' 3 = 남은 것 4·5번의 세 곳, 없다 류 3 = 한 일과 없다가 섞인 답 뒤의 넘어가는 턴(p2614l 1 · p2613l 2).

### 남은 것 → §27 '다음 묶음 후보 — 추가(2026-12-12 P26-15)'
- 산출물: p26/v15/{spot_check.md, spot_check_raw.json, spot_replay.py, spot_replay.json, spot_section.md, new_off2.json, new_half2.json, snap_off2.json, snap_half2.json}.

---

## §93. P27-0 — 리포트·안내 문구 수정(대기 시간 · 02 절 낱말 · 막대 옆 값) + 자료 내보내기 (2026-12-13, 비용 0 USD · LLM 0, 대화·채점은 고치지 않음, push 없음)

### 배경
- 12/12 실세션 두 건(Lucas 리포트 40 · Ella 리포트 41, FM_SCALE5=1)을 사용자가 검토. 대화 쪽은 방향을 다시 잡는 중이라 이번에는 손대지 않는다.
- 12/12 두 세션의 턴 기록은 로컬에 없다 — 내보내기는 지시문·검사 목록만(실제로 무엇이 나갔는지는 추정하지 않음).

### 수정
1. 대기 시간: 종료 문구 "리포트는 약 2분 정도면 준비됩니다." → "리포트는 준비되는 데 4~5분쯤 걸립니다."(해요체 코치는 말투 보정으로 "…걸려요."). 화면의 대기 안내(GET /reports/{sid}/estimate 의 eta_label)도 같은 값.
   - services/report_prewarm.py: REPORT_WAIT_LABEL = "4~5분쯤". _label 은 45초 이하면 "1분 이내"(종전 그대로), 그 밖에는 이 값(종전 "약 N분" — 초 계산은 2026-09-29 gemini 실측 보정값이라 지금 분석과 맞지 않는다). 초 계산(estimate_seconds)·eta_seconds 는 그대로.
   - 종료 문구에서는 지금 영역을 빼고 세므로 늘 "4~5분쯤"이다. "1분 이내"는 다섯 영역 사전분석이 모두 끝난 뒤의 화면 안내에만 나온다.
   - 스위치와 무관하게 적용(고정 안내 문장 — 코치 지시문·대화 흐름은 그대로).
2. 02 절 낱말(5점 척도로 발행된 리포트에만 — report_scale.is_scale5): 절 제목 "초반 자가진단과 대화 진단 비교", 열·범례·좁은 화면 카드 '자가진단'·'대화 진단'. 해석·요약(DISCOVERY) 문구는 백엔드 services/self_view.py 의 S5_MSG 와 build_self_view(scale5=True)가 같은 낱말로 내려 준다. 값·갈래(kind)·기준은 같다. PDF 는 화면을 그대로 찍으므로 같이 바뀐다.
   - 옛 척도 리포트는 글자까지 종전과 같다 — 적용 여부는 문구 전후 목록을 보고 판정(아래 표가 그 목록).

| 자리 | 종전(옛 척도 리포트는 지금도 이 문구) | 5점 척도 리포트 |
|---|---|---|
| 절 제목 | 스스로 보는 나와 대화에 드러난 나 | 초반 자가진단과 대화 진단 비교 |
| 열·범례·카드 | 스스로 보는 나 / 대화에 드러난 나 | 자가진단 / 대화 진단 |
| 해석(1.0 이상 높음) | 차이 큼 — 스스로 높게 보는 영역, 대화에서는 그만큼 드러나지 않았습니다 | 차이 큼 — 자가진단이 대화 진단보다 높은 영역입니다 |
| 해석(1.0 이상 낮음) | 차이 큼 — 스스로 낮게 보는 영역, 대화에서는 더 분명하게 드러났습니다 | 차이 큼 — 자가진단이 대화 진단보다 낮은 영역입니다 |
| 해석(0.5 이상 높음) | 다소 차이 — 스스로 조금 높게 보는 영역입니다 | 다소 차이 — 자가진단이 대화 진단보다 조금 높은 영역입니다 |
| 해석(0.5 이상 낮음) | 다소 차이 — 스스로 조금 낮게 보는 영역입니다 | 다소 차이 — 자가진단이 대화 진단보다 조금 낮은 영역입니다 |
| 해석(0.5 미만) | 인식과 드러남이 일치하는 영역 | 자가진단과 대화 진단이 일치하는 영역 |
| 해석(미측정) | 이번 세션에서 확인되지 않아 비교할 수 없습니다 | 대화 진단에서 확인되지 않아 비교할 수 없습니다 |
| 요약(차이 큼) | ○○를 스스로는 4.0점으로 보셨지만 대화에서는 2.0점이 확인되었습니다. | ○○는 자가진단 4.0점, 대화 진단 2.0점입니다. |
| 요약(다소 차이) | ○○에서 스스로 보는 수준과 대화에 드러난 수준이 다소(0.5점 이상) 다릅니다. | ○○에서 자가진단과 대화 진단이 다소(0.5점 이상) 다릅니다. |
| 요약(가까움) | 비교할 수 있었던 영역에서는 스스로 보는 수준과 대화에 드러난 수준이 0.5점 이내로 가깝습니다. | 비교할 수 있었던 영역에서는 자가진단과 대화 진단이 0.5점 이내로 가깝습니다. |
| 요약(측정 없음) | 이번 세션에서 확인된 영역이 없어 자가진단과 비교할 수 없습니다. | 대화 진단에서 확인된 영역이 없어 자가진단과 비교할 수 없습니다. |

   - 그대로 둔 문구: 참고치("참고치 — 근거가 적어 차이를 단정하지 않습니다") · 자가진단 미제출 안내.
3. 막대 옆 값과 최종 값(리포트 41 조직관리 3.3 / 3.2): 원인은 반올림이 두 곳에서 따로 된 것.
   - 백엔드: 하위역량 평균을 소수 둘째 자리로 두고(rubric_base 3.25) 영역 점수는 Python round(3.25, 1) = 3.2(끝이 5 이면 짝수 쪽으로 맺는 반올림).
   - 화면: 막대 옆에 rubric_base 를 toFixed(1) 로 따로 반올림 → 3.3.
   - 고친 것(프론트): 5점 척도 리포트의 막대 옆 값은 영역 점수(final)를 쓴다 — 5점 척도에서 영역 점수 = 하위역량 평균이라 같은 수다. 채점 쪽 반올림은 바꾸지 않았다(판정 없이 채점을 바꾸지 않음).
   - 같은 일이 생기는 범위(0.5 단위 조합을 모두 세어 봄): 측정된 하위역량이 2·4·6개이고 평균이 x.25 일 때만(2개 10/45 · 4개 63/495 · 6개 248/3,003 조합). 3·5·7개에서는 0. x.75 는 두 쪽 모두 x.8. 종합 점수는 백엔드 값 하나만 내려가고 화면이 다시 계산하지 않는다.
   - 고치지 않고 남긴 것: 3.25 가 3.2 가 되는 것(올림으로 3.3 을 원하면 채점 쪽 반올림을 바꿔야 한다 — 판정 대기). 옛 척도 리포트의 '행동 지표 평가' 막대(가점이 따로 더해지는 구성이라 뜻이 다름). 다음 단계 절의 "(점수가 같은 역량 중 하위역량 평균 N.N로 가장 높음)" — 화면이 평균을 따로 계산해 소수 첫째 자리로 적는다. 관리자 화면의 막대.

### 확인
- 테스트 1383 / 0 / 0 (+2 skipped) — tests/test_p27_0.py 2개 추가, 옛 문구·값을 단정하던 2건 수정.
- 꺼짐 대조(P26-15 마지막 기준과): 지시문·입력 7,892 조합(꺼짐·FM_HALF_LEVEL) · 스냅샷 79항목 · 넘어가는 턴 28 조합 · 영역 마무리 턴 133 조합 모두 다른 것 0 — 코치 지시문은 바뀌지 않았다.
- 프론트: tsc 통과, lint 문제 수는 수정 전후 같음(report 23 · chat 5 — 모두 종전 것).
- 화면: 로컬 사본 DB 로 5점 척도 리포트(02 절 · 범례 · 조직관리 막대 4.2 / 4.2 · PDF 3쪽) · 옛 척도 리포트(종전 그대로) · 대화 화면의 대기 안내를 캡처(.fm_work/p27/v0/out).
- CLAUDE.md 의 2코치 회귀 점검은 돌리지 않음 — 대화 쪽을 고치지 않았고(종료 문구는 고정 안내 문장), 이번 지시가 비용 0 이다.

### 내보내기(.fm_work/p27/v0/export — 커밋 밖, LLM 0)
- opening_questions.md · .csv — 하위역량 26개의 사전 여는 질문(변형 전부 · 어느 것이 첫 질문으로 쓰이는지 · '하나만 더'용). 12/12 두 세션 표시는 하지 못함(턴 기록 없음).
- coach_prompt_diff_off_on.md — 스위치 꺼짐(P25)과 켜짐의 코치 지시문에서 받는 말 · 공감 · 질문 길이 · 꼬리 질문 수 · 사례를 닫는 조건에 관한 줄을 나란히 놓은 표. coach_prompt_full_off_on.md — 조합별 지시문 전문과 차이.
- output_checks.md · .csv — 출력 검사 116줄(자리 × 열쇠): 기준 · 다시 쓰기 메모 · 다시 쓴 뒤에도 남으면.
- 만든 도구: export_openers.py · export_prompts.py · export_prompt_table.py(제품 코드의 함수를 불러 지시문을 조립 — 모델 호출 없음).

### 스스로 정한 것
- 대기 값은 초 계산 대신 고정 값 "4~5분쯤". '1분 이내'는 그대로. 스위치와 무관하게 적용.
- 02 절의 미측정·'측정 없음' 문구도 '대화 진단' 낱말로. 요약 문장의 꼴("○○는 자가진단 N점, 대화 진단 N점입니다").
- 막대 옆 값을 영역 점수로 맞춤(영역 점수를 막대 값에 맞추지 않음).
- 내보내기 5 의 범위는 지금 운영 경로(Sonnet 이 코치의 말을 쓰는 경로). 지시문 조립에는 지어낸 짧은 대화를 씀. 표의 '코드 규칙' 칸은 지시문 줄이 아니라 코드를 읽고 적은 설명.

### 고치지 않고 발견만 한 것
- Ella·Michael 의 끝 인사("…누르시면 바로 보실 수 있어요" 류)가 4~5분 안내와 어긋난다.
- 자가진단 화면의 안내 문구("'스스로 생각한 나'와 '대화에 드러난 나'를 비교…", 프론트 app/assessment/self-eval/page.tsx)는 옛 낱말 그대로.

---

## §94. P27-1 — 문구 마무리(02 절 낱말을 옛 척도에도 · 끝 인사 · 자가진단 화면 안내) + 5점 척도의 반올림(끝이 5면 올림) (2026-12-13, 비용 0 USD · LLM 0, 대화·채점 기준은 고치지 않음)

### 판정(P27-0)
- 수정 1~3과 스스로 정한 것 인정.
- 02 절의 새 낱말은 옛 척도 리포트에도 적용(화면·PDF).
- x.25 의 반올림은 올림(3.25 → 3.3). 영역 점수·종합·막대 옆 값·'다음 단계' 절의 평균이 모두 같은 방식. 새로 발행되는 리포트부터 — 이미 발행된 리포트의 저장 값은 바꾸지 않는다. 옛 척도 리포트의 계산은 그대로.

### 구현
1. 02 절 낱말을 두 척도 공통으로: services/self_view.py 의 MSG_* 를 새 문구로 바꾸고 scale5 갈래(S5_MSG · build_self_view 의 scale5 인자)를 없앰. 프론트 lib/scale5.ts 는 SELF_VIEW_WORDS 한 벌. 문구 전후는 §93 의 표 그대로(왼쪽이 이제 어느 리포트에도 나오지 않는다).
2. 반올림(5점 척도에만): services/scoring.py 에 round_half_up(값의 십진 표기를 기준으로 끝이 5 이면 올림).
   - 영역 점수: competency_final_score 의 5점 척도 갈래 — round → round_half_up. 3.25 → 3.3(종전 3.2). 이 함수를 부르는 세 곳(llm_service 발행 · outer_merge 병합 · report_ledger 원장)이 함께 바뀐다.
   - 종합: overall_score(scale5=None 이면 스위치) — 5점 척도면 round_half_up. 영역 다섯이 모두 측정되면 평균이 x.x5 가 될 수 없어 값이 달라지지 않고, 측정된 영역이 2·4개일 때만 달라질 수 있다(예: 3.3·3.0·3.1·3.2 = 3.15 → 3.2, 종전 3.1).
   - 막대 옆 값: P27-0 에서 영역 점수(final)를 그대로 쓰게 했으므로 새 리포트는 3.3 / 3.3.
   - '다음 단계' 절: 5점 척도 리포트는 "(… 하위역량 평균 N.N …)"에 영역 점수를 그대로 적는다(화면이 따로 반올림하지 않음). 순위를 가르는 데에는 종전처럼 반올림 전 평균을 쓴다.
   - 달라지는 값: 하위역량 평균이 x.25 인 영역뿐(측정 하위역량 2·4·6·8개). x.75 는 종전에도 x.8.
   - 이미 발행된 리포트: 5점 척도 리포트는 조회 때 다시 계산하지 않는다(report_ledger.rescore_without_confidence 가 scale == 5 인 영역을 저장 값 그대로 둔다) — 리포트 41 조직관리는 3.2 / 3.2 로 보인다. 옛 척도 리포트를 조회 때 다시 계산하는 식은 scale5=False 를 명시해 종전 그대로(round).
   - 옛 척도(스위치 꺼짐)의 발행 계산: 종전 그대로.
3. 끝 인사: Ella "…누르시면 바로 보실 수 있어요." → "…누르시면 보실 수 있어요.", Michael "…누르시면 바로 확인하실 수 있어요." → "…누르시면 확인하실 수 있어요."('바로'만 뺌 — 뒤에 "리포트는 준비되는 데 4~5분쯤 걸려요."가 붙는다). 나머지 네 코치와 기본 문구에는 '바로'가 없었다.
4. 자가진단 화면 안내(프론트 app/assessment/self-eval): "이 응답은 진단이 끝난 뒤 '스스로 생각한 나'와 '대화에 드러난 나'를 비교하는 데 쓰입니다." → "… '자가진단'과 '대화 진단'을 비교하는 데 쓰입니다."
5. 옛 낱말 전체 검색('스스로 보는 나' · '대화에 드러난 나' · '스스로 생각한 나' + '드러난 나' · '인식과 드러남'): 두 저장소의 코드·화면·템플릿에서 리더·관리자에게 보이는 자리는 위 1·4 뿐이고 모두 고쳤다. 나머지는 코드 주석 6곳(프론트 3 · 백엔드 3, 같이 고침)과 설계 문서의 옛 기록(그대로 둠). 안내 메일을 보내는 코드는 두 저장소에 없다. PDF 는 화면을 그대로 찍는다.

### 채점 쪽 테스트
- 기대값이 바뀐 기존 테스트: 없음 — 5점 척도 영역 점수·종합을 x.25 · x.x5 값으로 단정한 테스트가 없었다.
- 추가: tests/test_p27_0.py::test_p271_scale5_scores_round_half_up(3.25 → 3.3 · 옛 척도 3.2 그대로 · 종합 · 스위치 · 저장된 5점 척도 리포트는 조회 때 그대로 · 옛 척도 재계산은 종전 식).
- 문구 쪽에서 기대값을 바꾼 테스트: test_self_view.py 3줄(요약 문장) · test_p25.py 1줄(Ella 끝 인사) · test_p27_0.py(척도 갈래를 없앤 꼴로 다시 씀, 끝 인사 테스트 추가).

### 확인
- 테스트 1385 / 0 / 0 (+2 skipped). 꺼짐 대조(P26-15 마지막 기준과): 7,892 조합(꺼짐·FM_HALF_LEVEL) · 79항목 · 넘어가는 턴 28 · 영역 마무리 턴 133 모두 다른 것 0.
- 프론트: tsc 통과 · next build 통과 · lint 문제 수 전후 같음.
- 화면(로컬 사본 DB): 옛 척도 리포트의 02 절·범례가 새 낱말로 나오고 그 밖의 글자는 P27-0 캡처와 같음. 5점 척도 리포트는 P27-0 캡처와 글자가 같음(.fm_work/p27/v1/out).
- CLAUDE.md 의 2코치 회귀 점검은 돌리지 않음 — 지시가 비용 0 이고, 끝 인사는 고정 문장이며 코치 지시문은 글자까지 같다.

### 스스로 정한 것
- 끝 인사는 '바로' 한 낱말만 뺌(문장을 새로 쓰지 않음).
- round_half_up 은 값의 십진 표기(str) 기준. 종합은 합의 이진 오차를 지우려고 여섯 자리로 맺은 뒤 올린다.
- '다음 단계' 절은 5점 척도에서 영역 점수를 그대로 적는다 — 점수가 같은 역량끼리는 이 값도 같게 보인다(문장이 가르는 근거를 숫자로 보여 주지 못함. 문구를 바꿀지는 판정 사항).
- 관리자 리포트 상세의 막대는 그대로 둠 — 평균 원값을 소수 둘째 자리로(3.25), 최종 값도 둘째 자리로(3.30) 따로 적는 화면이다.
- 같은 뜻의 다른 표현은 고치지 않음(지시된 세 낱말이 아님): 관리자 리포트 화면의 "인식의 차이 … 진단 전 스스로 매긴 점수와 대화 분석 결과" · "실제 발현보다 스스로를 높게 평가하는 경향", 안내 화면의 "지금 스스로 느끼는 수준 … 대화 결과와 비교".

---

## §95. P27-2 — 리포트 낱말 변경('자가 진단'·'심층 진단') + '다음 단계' 절 괄호 문구 삭제 + 관리자 화면 문구 (2026-12-13, 비용 0 USD · LLM 0, 대화·채점은 고치지 않음)

### 지시(사용자 12/13)
- 02 절 제목 "초반 자가진단과 대화 진단 비교" → "자가 진단과 심층 진단 비교". '자가진단' → '자가 진단'(띄어 씀), '대화 진단' → '심층 진단' — 두 척도의 리포트 화면·PDF, 자가진단 화면 안내, 관리자 화면.
- '다음 단계' 절의 "(점수가 같은 역량 중 하위역량 평균 N.N로 가장 높음)" 류 괄호 문구를 뺌(5점 척도 리포트).
- 관리자 리포트 화면의 '인식의 차이' 카드 문구를 같은 낱말로. 진단 안내 화면의 "지금 스스로 느끼는 수준을 표시합니다…"는 그대로.

### 문구 전후
| 자리 | 전(P27-1) | 후 |
|---|---|---|
| 02 절 제목 | 초반 자가진단과 대화 진단 비교 | 자가 진단과 심층 진단 비교 |
| 열·범례·좁은 화면 카드 | 자가진단 / 대화 진단 | 자가 진단 / 심층 진단 |
| 해석(1.0 이상 높음) | 차이 큼 — 자가진단이 대화 진단보다 높은 영역입니다 | 차이 큼 — 자가 진단이 심층 진단보다 높은 영역입니다 |
| 해석(1.0 이상 낮음) | 차이 큼 — 자가진단이 대화 진단보다 낮은 영역입니다 | 차이 큼 — 자가 진단이 심층 진단보다 낮은 영역입니다 |
| 해석(0.5 이상 높음) | 다소 차이 — 자가진단이 대화 진단보다 조금 높은 영역입니다 | 다소 차이 — 자가 진단이 심층 진단보다 조금 높은 영역입니다 |
| 해석(0.5 이상 낮음) | 다소 차이 — 자가진단이 대화 진단보다 조금 낮은 영역입니다 | 다소 차이 — 자가 진단이 심층 진단보다 조금 낮은 영역입니다 |
| 해석(0.5 미만) | 자가진단과 대화 진단이 일치하는 영역 | 자가 진단과 심층 진단이 일치하는 영역 |
| 해석(미측정) | 대화 진단에서 확인되지 않아 비교할 수 없습니다 | 심층 진단에서 확인되지 않아 비교할 수 없습니다 |
| DISCOVERY(차이 큼) | ○○는 자가진단 4.0점, 대화 진단 2.0점입니다. | ○○는 자가 진단 4.0점, 심층 진단 2.0점입니다. |
| DISCOVERY(다소 차이) | ○○에서 자가진단과 대화 진단이 다소(0.5점 이상) 다릅니다. | ○○에서 자가 진단과 심층 진단이 다소(0.5점 이상) 다릅니다. |
| DISCOVERY(가까움) | 비교할 수 있었던 영역에서는 자가진단과 대화 진단이 0.5점 이내로 가깝습니다. | 비교할 수 있었던 영역에서는 자가 진단과 심층 진단이 0.5점 이내로 가깝습니다. |
| DISCOVERY(측정 없음) | 대화 진단에서 확인된 영역이 없어 자가진단과 비교할 수 없습니다. | 심층 진단에서 확인된 영역이 없어 자가 진단과 비교할 수 없습니다. |
| 02 절 미제출 안내 | 자가진단을 건너뛰어 비교할 수 없습니다 | 자가 진단을 건너뛰어 비교할 수 없습니다 |
| 자가진단 화면 안내 | 이 응답은 진단이 끝난 뒤 '자가진단'과 '대화 진단'을 비교하는 데 쓰입니다. | 이 응답은 진단이 끝난 뒤 '자가 진단'과 '심층 진단'을 비교하는 데 쓰입니다. |
| '다음 단계' 절(5점 척도 리포트) | 5개 대역량 중 점수가 가장 높게 나타났습니다 (점수가 같은 역량 중 하위역량 평균 4.3로 가장 높음). | 5개 대역량 중 점수가 가장 높게 나타났습니다. |
| 관리자 집계 화면 — 카드 제목 | 인식의 차이 | 자가 진단과 심층 진단의 차이 |
| 관리자 집계 화면 — 카드 설명 | 진단 전 스스로 매긴 점수와 대화 분석 결과를 비교한 메타인지 지표 | 진단 전 자가 진단 점수와 심층 진단 결과를 비교한 메타인지 지표 |
| 관리자 집계 화면 — 경향(높음) | 실제 발현보다 스스로를 높게 평가하는 경향 | 자가 진단이 심층 진단보다 높은 경향 |
| 관리자 집계 화면 — 경향(낮음) | 실제 발현보다 스스로를 낮게 평가하는 경향(과소 인식) | 자가 진단이 심층 진단보다 낮은 경향 |
| 관리자 집계 화면 — 경향(가까움) | 자기 인식과 실제 발현이 대체로 일치 | 자가 진단과 심층 진단이 대체로 일치 |
| 관리자 집계 화면 — 역량별 설명 | 양수(+)는 실제 발현보다 스스로를 높게 평가한 역량, 음수(−)는 낮게 평가한 역량입니다. | 양수(+)는 자가 진단이 심층 진단보다 높은 역량, 음수(−)는 낮은 역량입니다. |
| 관리자 집계 화면 — 응답 없음 | 아직 자가진단 응답이 없습니다. 대상자가 진단 시작 전 자가진단을 제출하면 자기 인식과 AI 분석 결과의 차이가 자동으로 산출됩니다. | 아직 자가 진단 응답이 없습니다. 대상자가 진단 시작 전 자가 진단을 제출하면 자가 진단과 심층 진단의 차이가 자동으로 산출됩니다. |
| 관리자 집계 화면 — 막대 이름 | 자가진단 평균 | 자가 진단 평균 |
| 관리자 리포트 상세 | 대상자 자가진단 / 이 대상자는 자가진단을 제출하지 않았습니다. | 대상자 자가 진단 / 이 대상자는 자가 진단을 제출하지 않았습니다. |

- '다음 단계' 절의 괄호 문구는 옛 척도 리포트에서는 종전 그대로(행동 지표 평균과 영역 점수가 다른 수라 설명이 된다). 순위를 가르는 방식은 두 척도 모두 그대로.

### 3번 — 리포트의 다른 자리에서 '대화'로 진단 결과·근거를 가리키는 표현(목록만, 고치지 않음)
1. 미확인 안내 띠: "26개 하위역량 중 N개는 대화에서 구체적인 사례가 확인되지 않아 최저 수준(1.0)으로 기록했습니다."(프론트 app/report/page.tsx)
2. 하위역량 표의 '사례 미확인' 설명: "이 항목은 대화에서 사례가 확인되지 않아 최저 수준으로 기록했습니다"(백엔드 report_ledger.UNCONFIRMED_TEXT_NO_CASE)
3. 근거 인용 앞 표기: "(조직관리 대화에서) …" — 다른 영역의 대화에서 온 인용에 붙는다(백엔드 llm_service · episode_context)
4. 심층 평가 근거: "관련 대화 발췌" · "실제 대화 발췌문"(프론트 app/report/page.tsx)
5. '다음 단계' 절: "이번 대화에서는 이 역량을 뒷받침하는 구체 근거가 충분히 확인되지 않았습니다." · "대화 속 한 마디" · "추천 교육은 대화에서 근거가 확인된 하위역량이 3개 이상일 때 제공됩니다. …" · "진단 대화 근거 "…""(프론트 app/report/ReportNextStep.tsx)
6. 모델이 쓰는 서술(종합 피드백 · 영역별 분석 · 추천 사유)에는 '대화'라는 낱말이 들어갈 수 있다 — 고정 문구가 아니라 목록으로 셀 수 없다.
- 범례 '대화에 드러난 나'의 잔여와 "대화에서는 N점이 확인되었습니다" 류: 두 저장소에 남아 있지 않다(P27-1 에서 모두 바뀜, 이번에 다시 검색).
- 진단 결과가 아니라 대화 자체를 가리키는 자리(목록에서 뺌): 오류 안내의 "대화 내용은 저장되어 있습니다" 류.
- 리포트 밖: 진단 안내 화면 "… 이 응답은 리포트에서 대화 결과와 비교됩니다."(지시대로 그대로 둠).

### 그대로 둔 것(같은 화면의 다른 낱말)
- 관리자 화면의 'AI 분석 평균' · 'AI 점수' · '자가 vs AI' · '인식 격차 (자가 − AI)' · '역량별 인식 격차' · '자가 평균 N점 · AI N점' · '자가 N / AI N' — '대화 진단'이라는 낱말이 아니어서 손대지 않았다(심층 진단으로 맞출지는 판정 사항).
- 참가자 화면의 단계 이름 '자가진단'(진행 표시줄 · 진단 소개의 단계 카드 · 첫 화면 소개 문장 · 저장 실패 안내) — 지시된 자리(자가진단 화면의 안내 문구) 밖.

### 확인
- 테스트 1385 / 0 / 0 (+2 skipped) — 문구를 단정하던 테스트의 글자만 새 낱말로(tests/test_p27_0.py · test_self_view.py). 꺼짐 대조 넷(7,892 · 79 · 28 · 133) 모두 다른 것 0.
- 프론트 tsc · next build 통과, lint 문제 수 전후 같음.
- 화면(로컬 사본 DB, .fm_work/p27/v2/out): 옛 척도·5점 척도 리포트 모두 02 절·범례가 새 낱말, 그 밖의 글자는 P27-1 캡처와 같고 5점 척도 리포트에서만 괄호 문구가 빠짐.
- CLAUDE.md 의 2코치 회귀 점검은 돌리지 않음 — 대화 쪽을 고치지 않았다.

### 스스로 정한 것
- 02 절의 미제출 안내("자가 진단을 건너뛰어 …")도 띄어 씀(지시의 열 가지 문구에는 없지만 같은 절의 같은 낱말).
- 관리자 집계 화면: 경향의 가까운 쪽("… 대체로 일치") · 역량별 설명 · 응답 없음 안내 · 막대 이름, 관리자 리포트 상세의 '대상자 자가 진단'도 같은 낱말로 맞춤(지시는 카드 제목·설명과 경향 두 문구).

## §96. P28-1 — 대화 방향 재설정(본보기 기준) + 두 영역 시뮬 1회 (2026-12-14, 코치 쪽 0.632 USD + 시뮬 리더 0.0101 = 0.6421 / 상한 1.0 · 분석 없음 · push 없음)

### 지시(사용자 12/14)
12/12 실세션(Lucas·Ella) 검토: 받는 첫 말이 앵무새 같다 · 질문이 짧고 직선적이다 · 없다고 하면 대안이 없다 · 운영 수준이 떨어졌다. P26-9~P26-15 에서 넣은 지시·검사를 걷어내고 본보기(.fm_work/p28/sample_dialogue_org_2026-12-14.md)의 꼴로 다시 쓴다. FM_SCALE5=1 경로만, 꺼진 경로는 글자까지 그대로, 채점은 고치지 않음.

### 구조
- 5점 척도면 사례 안 턴은 `coach_v2.render_s` 맨 앞에서 `coach_s5.render` 로, 넘어가는 턴은 `coach_s1.render_bridge` 에서 `coach_s5.render_bridge` 로 넘긴다. 옛 5점 척도 갈래·상수는 지우지 않고 지나지 않게만 했다.
- 사례 안 턴 출력: `{"ask": 상황|행동|반응|결과|그 뒤|더|닫음, "way": 가|나|다, "pick", "receive", "question"}`. 받는 방식은 모델이 고른다(코드가 차례를 정하지 않음). 다시 쓰기는 한 번, 그래도 받는 말이 걸리면 떼지 않고 짧은 호응으로 바꾼다.
- 넘어가는 턴: 모델은 closing·bridge 두 토막, 질문은 사전 문안. 다시 쓴 뒤 남은 토막은 정해진 말로 바꾼다(받는 말 → 짧은 호응 · 넘김말 → "그러면 다음 이야기로 넘어가겠습니다.").
- 사례 없음 세 단계: ① 넓힌 첫 질문 → ② "그럴 수 있습니다. 그러면 조금 다른 장면으로 여쭙겠습니다." + 대체 문안 → ③ "네, 알겠습니다. 최근 일이 아니어도 좋습니다. 예전 일 가운데에서라도 {장면} 경험이 떠오르시면 들려주시겠습니까?" → 받아들이고 다음. ②③ 은 영역 예산 밖(`_s5_none_text`, 장면 구절 26개 `NONE_SCENES_S5`).
- 넓힌 첫 질문 여덟(`WIDE_ANCHOR_QUESTIONS_S5`). 변화관리는 기준 문장과 어긋나 넣지 않음(판정 대기) — 기준은 이유 설명·수용 유도·저항 대응인데 문안은 '무엇을 바꿔야 했는지'를 답하게 하고 '제도'는 기준 표의 낱말.
- 같은 답 안내: 합쇼체 세 코치 "방금 답과 같은 내용이 한 번 더 들어온 것 같습니다. 다시 여쭙겠습니다."

### 없앤 지시 줄 · 검사
- 지시 줄: S5_Q_SHORT_LINE(쉰 자·열두 어절·꾸미는 절 겹침) · '사실 하나만' · S5_NO_YN_LINE · '명사구 하나로' · S5_RECV_PLAIN/HARD/AGAIN/NONE_LINES · FORMAL_RECV_LINE·FORMAL_PLAIN_RECV_LINE · S5_ACT_LINE · S5_THEN_LINES·THEN_SHORT·THEN_EXEC(조건 꼴) · 차례 줄(S5_PICK_HEAD 등) · S5_SHORT_TAIL_LINE·S5_TAIL_OWN_LINE·S5_PRIOR_LINE·S5_SPREAD_LAST_LINE·S5_WORDS_LINE·S5_BEST 줄 · 넘어가는 턴의 _BRIDGE_S5_SWAPS·틀 피하기 · FINAL_Q_SHORT_LINE.
- 검사: q_long · recv_copy · recv_long · recv_many · recv_invent · recv_guess2 · recv_old · recv_first · recv_caus · recv_subj · recv_other · recv_neg · recv_avoid · yn_end · then_same·then_miss·then_narrow·then_presup·then_time·then_one·then_frame · q_sense · two_asks · first_word · q_guess · shown_miss · alt·reaction·jeohui·long_sent·front/echo · 넘어가는 턴의 fixed·closing_shape·bridge_shape·bridge_long·bridge_clause·bridge_settle·bridge_why·bridge_coach·bridge_frame·bridge_topic·ahead:presup · 토막 떼기(closing_drop_s5·bridge_drop_s5·s5_finish) · lead_moves(60자) · 여는 질문 60자 우선 · '하나만 더' q_long.
- 남긴 검사: no_recv · two_q · same_q · again(말하지 않은 팀 밖만) · crit_word · state_talk · recv_self · recv_lack · recv_eval · mark · broken_end · hon · instr_leak · example_copy(새로 — 지시된 것) · 넘어가는 턴에 question·register·leak·sub_name·ahead(repeat) · 마지막 거름 gate_clash.

### 확인
- 테스트 1379 passed / 0 failed / 0 error +2 skipped(옛 5점 척도 동작 테스트 18 삭제·20 줄임·1 고침, 새 테스트 12). 꺼짐 대조 넷 모두 다른 것 0(지시문 해시 7,892 · 스냅숏 79 · 넘어가는 턴 28 · 영역 마무리 133).
- 커밋 8cb2a8d(로컬, push 없음).

### 시뮬 1회(p281 · Lucas · 성과관리·사람관리 · detail_team_lead_s5_p28: 신뢰형성 2번·공감 3번 '없다')
- 전문 .fm_work/sim/regression_p281_transcript_lucas.md · 읽기 자료 .fm_work/p28/v1/agg_p281.md.
- 턴: 성과관리 리더 답 17/예산 18 · 사람관리 24/예산 24 + '하나만 더' 1 + 사례 없음 추가 2(예산 밖). 세션 52턴 · completed.
- 사례 안 27턴: 다시 쓴 턴 2(7% — state_talk 1 · hon 1), 짧은 호응으로 바꾼 턴 0. p50 3.6초·p95 7.0초. 넘어가는 턴(모델) 11턴: 다시 쓴 턴 8, 다시 쓴 뒤에도 남아 정해진 말로 바꾼 턴 6. p50 9.6초·p95 10.7초. 영역 대화 전체 p50 4.3·p95 10.4.
- 받는 방식(모델 표기): 성과 나 6·다 6 / 사람 나 10·다 5 / 가 0. 읽어서 보면 '다'로 적힌 11턴 가운데 짧은 호응은 3턴뿐이고 나머지는 "네, + 되짚기". 받는 말 끝맺음 '~군요' 24/27, 평균 15.9어절(최소 3·중앙 17·최대 30), 12어절 넘는 것 18.
- 짐작 꼴('~겠습니다') 문장은 넘어가는 턴에만 3: "그 팀원에게도 같은 방식이 이어졌겠습니다." · "그만큼 일이 리더님께 모였겠습니다." · "챙길 것이 하나둘 늘어도 직접 다 품고 가셨겠습니다." — 셋 다 상황의 어려움에 대한 공감이라기보다 코치의 추론. 떨어져 나간 공감 꼴 둘: "신경이 꽤 쓰이셨겠습니다"(hon) · "마음에 걸리셨겠습니다"(같은 받는 말의 "기억해 두겠다고"가 recv_self 에 걸림 + 넘김말 example_copy).
- 질문 길이(글자): 최소 42·중앙 66·평균 72·최대 114(~50 1 · 51~60 5 · 61~80 14 · 81~100 5 · 101~ 2). 가정 질문 0. 받는 말 없는 턴 0. 두 가지를 물은 턴 8(애매한 것 1 더). 예·아니오 끝맺음 6.
- 사례 없음: 신뢰형성은 ①→②→③ 이 문안대로 나가고 ③ 뒤 사례를 꺼냄. 공감은 세 단계가 나가지 않음(§27 추가분).
- 깊은 사례 순서: 목표설정 반응→그 뒤→더→더(결과는 묻지 않음) · KPI 행동→반응→결과→그 뒤→더 · 갈등관리 행동→반응(+결과)→그 뒤→더→더 · 신뢰형성 결과→그 뒤→더→닫음.

### 시뮬 뒤 읽어서 찾은 결함(고치지 않음)
1. `coach_s5.way_of`·`ways_block` 이 쓰는 `recv_guess` 가 '-겠습니다'로 끝나는 문장을 모두 짐작 꼴로 본다("네, 알겠습니다."·"…여쭙겠습니다."·"…넘어가겠습니다."). 입력 54건 모두에 '이미 쓴 공감 표현' 블록이 들어갔고 내용은 넘김말·영역 시작 문장이었다. 사례의 첫 사례 안 턴 17건은 '바로 앞 턴이 가'로 들어갔다 → "바로 앞 턴에 가)를 썼으면 쓰지 않는다"와 겹쳐 가) 0회의 원인 후보(다시 돌려 확인하지 않음).
2. example_copy 가 건너가는 말의 흔한 틀에 걸린다(보기 "이어서 다른 쪽의 일을 하나 여쭙겠습니다." 대 출력 "이어서 다른 장면을 하나 여쭙겠습니다." 0.85). 넘어가는 턴 다시 쓰기 8건 가운데 4건, 다시 쓴 뒤 남은 6건 가운데 3건에 들어 있다. 남은 6턴은 받는 말이 짧은 호응으로(4턴: 성과 t20 · 사람 t22·t28·t32 — 한 일이 든 답인데 한마디로만 받음, 성과 t18 은 없다는 답이라 맞는 처리) 또는 넘김말이 "그러면 다음 이야기로 넘어가겠습니다."로(3턴: 성과 t20 · 사람 t14·t28) 바뀌어 나갔다.
3. recv_self(코치 자신의 감각)가 리더의 말을 되짚은 "기억해 두겠다고 답하셨지만"에 걸린다.
4. `_s5_none_text` 는 앞 절이 붙은 여는 질문(other_than)에서 P26-9 경로보다 뒤에 있어 듣지 않는다.

### 스스로 정한 것 · 지시와 다르게 된 것
- 변화관리 문안 0 보류(넓힌 문안은 여덟). 받는 말·넘김말이 다시 쓴 뒤에도 걸리면 떼지 않고 정해진 말로 바꿈. '하나만 더'는 60자 줄·검사만 없앰. 보기 베낌 검사는 문장 단위 0.8·12글자 미만 제외. 옛 갈래·상수는 지우지 않음. ③ 의 장면 구절 26개를 새로 지음. 같은 답 안내는 합쇼체 코치만. 쉬어 간 뒤 같은 질문 되풀이는 원인을 확정하지 못하고 재개 턴 전문 정리만 넣음. 시뮬 프로필은 detail_team_lead_s5 를 물려받은 detail_team_lead_s5_p28. 한 턴에 한 가지를 묻는지 보는 검사(two_asks)는 없앤 채 지시문에만 둠.
- 공감 칸에서 세 번 '없다'를 확인하지 못함(두 번 묻고 넘어감). 2코치 회귀 점검은 돌리지 않음 — 다음 push 전에 필요(횟수·예산 지시 필요).

## §97. P28-2 — 결함 넷 + 받는 말 다듬기 + 두 영역 시뮬 1회(Ella) (2026-12-14, 코치 쪽 0.5433 USD + 시뮬 리더 0.0090 = 0.5523 / 예상 0.65 · P28 누적 1.1944 / 상한 2.0 · 분석 없음 · push 없음)

P28-1 판정: 구현 방향·스스로 정한 것 인정. 다만 고정 문장으로 떨어지는 넘어가는 턴을 없애고, 시뮬 뒤 찾은 결함 넷을 모두 고치고, 받는 말을 다듬는다. 5점 척도 경로(FM_SCALE5=1)만. 구현 커밋 b40de16.

### 1. 결함 넷

| # | 결함(p281) | 고친 것 | 위치 |
|---|---|---|---|
| 1 | '-겠습니다'로 끝나는 문장을 모두 공감 꼴로 세어, 입력 54건 모두에 넘김말이 '이미 쓴 공감 표현'으로, 17건에 '바로 앞 턴이 가'로 들어감 | 공감은 '-셨겠습니다·-셨겠어요' 꼴 가운데 리더의 마음·어려움을 말한 문장만(`empathy_sents`). 건너가는 말·사례 없음 안내·영역 시작 문장은 받는 말로 세지 않음(`receive_sents`). 방식 기록은 나간 글로(`way_of` · `ways_block`). p281 실제 턴 11개로 테스트 고정 | coach_s5.py |
| 2 | 보기 베낌 검사가 건너가는 말의 흔한 틀에 7회 걸려 넘어가는 턴 11 가운데 8을 다시 씀 | 대상은 보기의 받는 말·질문 문장뿐(`example_sentences` — 이음말 제외). 넘어가는 턴에서는 받는 말 토막에서만 봄 | coach_s5.py |
| 3 | '코치 자신의 감각' 검사가 리더의 말을 되짚은 "기억해 두겠다고"에 걸림 | 그 꼴 뒤에 전하는 말('-다고·-다는·-다며·-라고')이 붙었으면 걸지 않음(`coach_self`). 코치가 주어인 "귀에 남습니다"·"그 말은 저도 기억해 두겠습니다"는 그대로 걸림. "인상 깊습니다"는 값 매기는 말 검사가 이미 잡음 | coach_s5.py |
| 4 | 앞 절('다른 장면으로')이 붙은 여는 질문에 없다고 하면 P26-9 '그 일뿐' 경로가 먼저 걸려 세 단계가 나가지 않음 | '그 일뿐' 처리는 리더가 앞의 일을 가리켜 그것뿐이라고 했을 때만(`only_that` — "아까 말씀드린 것 말고는 없습니다"·"그 일이 전부입니다" 류). 그냥 없다는 답은 세 단계로. 꺼진 경로는 종전 그대로 | diagnoses.py · coach_s5.py |

### 2. 받는 말 다듬기 — 지시문과 보기로(검사를 새로 쌓지 않음)

- 나) 되짚기: 답에서 한 가지만, 한 문장, 열 어절 안팎. "요약이 아니라 한 대목을 받는 말이다."
- 다) 짧은 호응: 한마디만('네, 그러셨군요.' 길이). '네,' 뒤에 답의 내용을 붙이면 나).
- 가) 되짚기 + 공감: 일이 틀어짐·반대나 불만·시간에 쫓김·난처한 말 — 그 대목을 한 문장으로 짚고 리더의 마음을 '~셨겠습니다' 꼴로 짐작. 사실을 넘겨짚는 말은 공감이 아님. 평범한 답에는 붙이지 않고, 연달아 쓰지 않음.
- 받는 말에서 한 말을 질문에서 다시 풀지 않고 '그때'·'그 자리에서'·'그 뒤로'로 잇기. 한 턴에 한 가지(두 가지면 순서에서 앞선 것). 열린 꼴.
- 보기는 다섯 상황(가 둘 · 나 하나 · 다 둘)으로 다시 씀 — 본보기·시뮬 프로필·p281 실제 문장과 겹치지 않는 분야. 사용자가 든 p281 의 문장(금지 예)은 지시문에 넣지 않았다(CLAUDE.md: 금지 예도 베낀다). 해요체 코치에게는 지시문 안의 꼴도 해요체로 보인다.
- 넘어가는 턴: 받는 말(한 문장·열 어절 안팎, 어려운 상황이면 공감 한 문장 가능, 한 일이 있으면 호응 한마디로만 받지 않음) + 이음말 한 문장 + 사전의 여는 질문. 걸린 토막은 ① 두 번 쓴 것 가운데 깨끗한 쪽 ② 걸린 문장만 뺀 것 ③ 정해진 말(받는 말 → 짧은 호응, 이음말 → 정해진 이음말 셋 가운데 가장 오래 쓰지 않은 것) 차례. 고정 문장 "그러면 다음 이야기로 넘어가겠습니다."는 사례가 없다는 답이 세 번 이어진 뒤에만(그에 못 미친 채 닫힌 이야기는 짧은 호응 + 정해진 이음말).
- 변화관리의 넓힌 첫 질문: "팀의 일하는 방식을 바꾸면서 팀원들이 받아들이도록 이끄신 일, 최근에 있으셨어요?" — 기준 2.0 '변화의 이유와 필요성을 설명하고 구성원이 수용하도록 유도함'과 같은 행동을 답하게 하고 기준 표의 낱말이 없어(`crit_words` 빈 목록) 넣었다.

### 3. 회귀 점검 조건 — 5점 척도 실행(FM_SCALE5=1 · --v2)

| 조건 | 정의 | p281(Lucas) 다시 판정 | p282(Ella) |
|---|---|---|---|
| 세션 completed | | completed | completed |
| 받는 말 없는 턴 0 | 첫 질문 앞에 답을 받은 문장이 없는 턴(건너가는 말만 있는 턴 포함) — 사례 안 턴·넘어가는 턴·사례 없음 단계 | 0 | 0 |
| 가정 질문 0 | 낱말로 건 후보(읽어서 확정) | 0 | 0 |
| 같은 질문 되풀이 0 | 한 이야기 안에서 앞서 한 질문과 거의 같은 질문 | 0 | 0 |
| 판정·점검 상태를 말한 턴 0 | | 0 | 0 |
| 내부 표지 0 | 대괄호·'겨냥'·'번호'·지시문 조각 | 0 | 0 |
| 깨진 꼴 0 | | 0 | 0 |
| 받는 방식이 한 꼴로 이어진 최대 횟수 ≤ 4 | 나간 글 기준(`way_of`), 영역마다 | **6 미달** | **9 미달** |
| 사례 안 다시 쓰기 ≤ 25% | 사례 안 턴 가운데 다시 쓴 턴 | 7.4 | 7.7 |
| 응답 p95 ≤ 9.0초 | 영역 안 코치 턴 전체의 서버 처리 시간 | **10.4 미달** | 7.8 |

버린 조건: a) 되짚는 턴 30% 이하 · b) 꼬리 질문 턴 받는 말 0 · 8어절 미만 꼬리 질문 · 질문 길이 상한. 5점 척도가 꺼진 실행은 종전 표 그대로. 산출물 `regression_TAG_s5.md`.

### 4. 시뮬 1회(p282 · Ella · 성과관리·사람관리 · P28-1 과 같은 프로필) — 읽어서 확정한 것

| 항목 | p281(Lucas) | p282(Ella) |
|---|---|---|
| 리더 턴 / 영역 안 코치 턴 | 52 / 48 | 53 / 49 |
| 사례 안 턴 / 다시 쓴 턴 | 27 / 2 (7%) | 26 / 2 (7.7% — 닫음 표기 1 · 물음표 둘+높임 1) |
| 넘어가는 턴 / 다시 쓴 턴 | 12 / 8 | 12 / 0 |
| 고정 문장으로 떨어진 넘어가는 턴 | 3(+사례 없음 1) | 0(세 번 없다 뒤 1 — 정해진 자리) |
| 한 일이 든 답을 호응 한마디로만 받은 넘어가는 턴 | 4 | 0 |
| 응답 p50 · p95 — 영역 안 전체 | 4.3 · 10.4 | 4.0 · 7.8 |
| 응답 p50 · p95 — 사례 안 턴 | 3.6 · 7.4 | 2.8 · 5.7 |
| 응답 p50 · p95 — 넘어가는 턴 | 9.4 · 10.9 | 6.7 · 9.6 |
| 받는 방식 가 · 나 · 다(p281 은 나간 글 기준 · p282 는 읽어서) | 0 · 30 · 11 | 3 · 31 · 8(다 가운데 고정 문안 5) |
| 받는 말 평균 어절(사례 안) / 12어절 넘는 턴 | 15.9 / 18 | 9.8 / 5(되짚는 한 문장으로는 3) |
| 질문 길이 중앙(글자) | 66 | 52 |
| 두 가지를 물은 턴 | 8(+1) | 4(+1) |
| 예·아니오 끝맺음(사례 안) | 6 | 0 |
| 사실을 넘겨짚은 추측 | 3 | 0 |
| 값 매기는 말 / 하지 않은 일 되짚기 | 2 / 1 | 0 / 0 |

- 가) 셋: 성과 t9 "목표를 맡기려는데 팀원이 선뜻 받지 않으니 리더님도 조금 답답하셨겠어요." · 성과 t22(넘어가는 턴) "개강을 코앞에 두고 교재가 틀려 와서 마음이 급하셨겠어요." · 사람 t10 "메신저에서 말이 거칠어질 만큼 서로 상대가 고쳐야 한다고 맞서는 사이에서 리더님이 마음이 꽤 조심스러우셨겠어요." 연달아 쓴 곳 없음.
- 사례 없음 세 단계: 신뢰형성(② → ③ → 세 번째 물음에 사례를 꺼냄) · 공감(② → ③ → 세 번째도 없다 → "네, 그렇군요. 그러면 다음 이야기로 넘어가 볼게요." + 다음 질문). 예산 밖 4턴(사람관리 24/24).
- 앞 절이 붙은 여는 질문은 한 번(성과 t22 실행력) — 시뮬 리더가 "그 일 말고는 딱히 없습니다. 그 일이 전부입니다."라고 앞의 일을 가리켜 답해 '그 일뿐' 처리로 갔다(지시대로). 앞 절 + 그냥 없다는 답은 이번 시뮬에 나오지 않았다 — 스텁 경로 테스트로만 확인.
- 넘어가는 턴의 시간: 넘김말 호출 1.3~2.0초(다시 쓰기 0). 전체는 답 판정(약 2.2초) → 닫기·매핑(2.2~4.4초) → 넘김말이 차례로 이어져 6~7초 — 사례 안 턴 수준(2.8초)으로는 내려오지 않았다. 호출 구조는 건드리지 않았다.
- 남은 것은 §27 P28-2 추가분. 시뮬 뒤 코드·프로필을 고치지 않았다.

### 5. 스스로 정한 것 · 지시와 다르게 된 것

- 받는 방식 기록을 나간 글로 분류(공감 문장이 있으면 가 · 한 문장 다섯 어절 이하면 다 · 그 밖은 나) — 짧은 되짚기와 호응을 가르지 못한다(p282 성과 t16 "네, 분기 말에 목표를 넘기셨군요."가 '다'로 적힘).
- '리더의 마음·어려움'은 낱말 목록(당황·난처·부담·마음·답답 …)으로 판별. 공감 문장은 '하지 않은 일 되짚기' 검사에서 뺌("마음이 편치 않으셨겠습니다"의 '않으셨').
- 넘어가는 턴: 두 번 쓴 것 가운데 깨끗한 토막 → 걸린 문장만 뺀 것 → 정해진 말의 차례 · 정해진 이음말 셋 · 입력에 '이미 쓴 이음말' · 없다는 답이 세 번에 못 미친 채 닫힌 이야기는 짧은 호응 + 정해진 이음말. 이음말은 한 문장(본보기의 "…이야기는 잘 들었습니다"는 따로 요구하지 않음).
- "신경이 쓰이셨겠습니다"가 높임 검사에 걸리는 것은 그대로 둠. 두 물음·열린 꼴·되짚기 길이·같은 내용 되풀이는 검사 없이 지시문·보기로만(지시대로).
- 회귀 조건표는 5점 척도 실행에만 적용(종전 표는 그대로) · p95 는 영역 안 코치 턴 전체의 서버 처리 시간 · '고정 문장으로 나간 넘어가는 턴'은 참고 줄.
- guard_log 에 넘어가는 턴의 경로(s1 · s1_meta · s1_s)와 사례 없음 단계(none_step)를 그 경로의 턴에만 적게 함(보고용 — 꺼진 경로의 열쇠는 종전과 같음).
- 테스트 1392 passed / 0 failed / 0 error (+2 skipped). 꺼짐 대조 넷(7,892 · 79 · 28 · 133) 다른 것 0. 2코치 회귀 점검은 돌리지 않음.
- 산출물: `.fm_work/sim/regression_p282_transcript_ella.md`(전문) · `regression_p282_s5.md`(조건표) · `sim_result_p282_1.json` / `.fm_work/p28/v2/agg_p282.py · agg_p282.md`(읽기 자료) · `new_off·new_half·snap_off·snap_half.json`.

## §98. P28-3 — 받는 말 마무리 + 2코치 회귀 점검(Lucas·Ella) (2026-12-16, 코치 쪽 1.2218 USD + 시뮬 리더 0.0158 = 1.2376 / 예상 1.2 · P28 누적 2.4320 / 상한 2.6 · 분석 없음 · push 없음)

P28-2 판정: 구현과 스스로 정한 것 인정. 5점 척도 경로(FM_SCALE5=1)만, 채점은 고치지 않음. 구현 커밋 9f64a22. **Ella 의 '가정 질문 0' 이 1 로 미달이라 push 하지 않았다.** 시뮬 뒤 코드·프로필을 고치지 않았다.

### 1. 고친 것

| # | 지시 | 고친 것 | 위치 |
|---|---|---|---|
| 1 | 맺는 꼴과 받는 방식을 섞음 | 지시문·보기 일곱(맺는 꼴이 모두 다름, 하나는 질문 앞 절에 녹임) · 입력에 앞 턴들의 맺는 꼴과 '세 번 이어졌다' 줄 | coach_s5.py `RECV_LINES` · `ways_block` · `recv_end` |
| 2 | 공감이 나와야 할 자리 | 바로 그 답 뒤에만 · 여는 질문의 첫 답에서도 가능 · 영역당 서너 번 안팎 | coach_s5.py `RECV_LINES` |
| 3 | 한 턴에 한 가지 | "묻는 말은 한 번만" | coach_s5.py `Q_LINES` |
| 4 | "그 일이 전부입니다" 뒤 | 앞에서 들은 그 일에서 하나를 묻거나 닫고 넘어감(닫음은 repeat 로 적음) | diagnoses.py `_v2_try_mid` · coach_s5.py `PRIOR_LINE` · `PRIOR_CLOSE_LINE` |
| 5·6 | 바로 앞 답을 받음 · 재질문 금지 | 얹지 않기 · 없다는 답에는 호응만 · 대화를 처음부터 훑고 묻기 | coach_s5.py |
| 7 | 영역 요약의 높임 | 리더가 한 일의 풀이말은 이어지는 것마다 높임 · 팀원 높임은 허용(검사는 사물 주어만) | coach_s1.py `DIRECTION_S5` · coach_s5.py `hon_thing` |
| 8 | 시뮬 리더의 도구 말투 | 지시문의 '재료'를 '아는 내용'으로 · 도구 말이 든 문장을 뺌 | tools/sim_leader.py |

### 2. 확인

- 테스트 1400 passed / 0 failed / 0 error (+2 skipped). 꺼짐 대조 7,892 · 7,892(half) · 79 · 79(half) · 28 · 133 다른 것 0.

| 조건 | Lucas(조직관리·자기관리) | Ella(일관리·사람관리) |
|---|---|---|
| 세션 완료 | 완료 | 완료 |
| 받는 말 없는 턴 0 | 0 | 0 |
| 가정 질문 0 | 0 | **1 미달** |
| 같은 질문 되풀이 · 판정·점검 상태 · 내부 표지 · 깨진 꼴 0 | 모두 0 | 모두 0 |
| 한 방식이 이어진 최대 ≤ 4 | 4 | 4 |
| 사례 안 다시 쓰기 ≤ 25% | 4/19(21.1%) | 5/28(17.9%) |
| 응답 p95 ≤ 9초 | 9.0 | 7.7 |
| 참고: p50 | 4.1 | 3.6 |
| 참고: 넘어가는 턴 다시 쓰기 | 1/5 | 4/12 |
| 참고: 가 · 나 · 다 | 1 · 14 · 9 | 0 · 28 · 16 |
| 참고: 사례 안 '~군요' | 7/19(37%) | 8/28(29%) |
| 참고: 받는 말 평균 어절 | 6.9 | 7.5 |
| 비용(USD) | 0.5321 | 0.7055 |

### 3. 읽어서 확인한 것

- 지켜진 것: '~군요' 절반 아래 · 없다는 답에 앞선 답을 받지 않음 · 영역 요약의 높임 · 사례 없음 세 단계 · 시뮬 리더의 도구 말투 없음 · 변화관리의 넓힌 첫 질문에서 사례가 나옴(조직 t18).
- 지켜지지 않은 것: 공감 자리(2번) · 한 가지만 묻기(3번) · 재질문(6번). 재질문과 미달 1은 모두 '더' 물음에서 나왔다(9턴 가운데 8턴에 결함).
- 확인하지 못한 것: "그 일이 전부입니다" 뒤의 새 길.
- 남은 것은 §27 P28-3 추가분.

### 4. 스스로 정한 것

- 질문 앞 절에 녹인 꼴을 '받은 것'으로 침(만드는 쪽 검사와 회귀 조건을 함께 바꿈 — 앞 절에 바로 앞 답의 내용 낱말이 있을 때만) · 받는 방식으로는 나)로 셈.
- 앞 턴의 맺는 꼴과 '세 번 이어짐'을 입력 줄로 알림. 결과를 강제하는 검사는 두지 않음.
- '…하신 거네요'는 깨진 꼴에서 뺌(높임 없는 '…던 거네요'는 계속 걸림 — Ella 넘어가는 턴 다시 쓰기 2의 까닭).
- "그 일이 전부입니다" 뒤 닫은 이야기는 사례 없음이 아니라 repeat 로 적음.
- 시뮬 리더의 답에서 도구 말이 든 문장을 뺌(모든 프로필). 프로필 파일은 고치지 않음.
- 산출물: `.fm_work/sim/regression_p283l_transcript_lucas.md` · `regression_p283e_transcript_ella.md` · `regression_p283l_s5.md` · `regression_p283e_s5.md` / `.fm_work/p28/v3/agg_p283.py · agg_p283l.md · agg_p283e.md`.

## §99. P28-4 — 마무리 수정 + 2코치 점검(한 영역씩) (2026-12-16, 첫 출력 확인 0.0610 + 시뮬 코치 쪽 0.6797 + 시뮬 리더 0.0072 = 0.7479 USD · P28 누적 3.1799 / 상한 3.4 · 분석 없음 · push 없음)

### 고친 것(커밋 e60ca26, 5점 척도 경로만)
- 크기를 재는·풀이하는 받는 말: 지시문에서 막고, 나온 문장은 코드가 뺀다(`recv_size`). 없다고만 한 답에는 정해 둔 짧은 호응(P26-14 규칙 — P28-1 에서 새 지시문으로 옮길 때 코드 쪽이 빠져 있던 것을 되살림).
- '그 뒤'에 이어지는 것이 없다는 답이면 모델을 부르지 않고 닫는다(`then_none`). '그 뒤'를 물은 다음의 물음은 리더가 이름만 말한 것(`named`)을 옮겨 적을 때만. 수준 기준 차례를 고르게 하던 줄(MORE_HEAD)은 없앴다.
- 어려움이 담긴 답이면 입력에 알림(`hard_hint`), 바로 앞이 공감이었거나 영역에서 네 번 썼으면 알리지 않음.
- 두 물음이면 뒤를 뗀다(`trim_second`). '그 뒤' 앞 절과 짧은 호응이 되풀이되지 않게.
- 회귀 조건의 가정 질문은 모델이 쓴 사례 안 질문만(`tools/regression_check.py`).
- 테스트 1409 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조 다른 것 0.

### 조건표
| 조건 | Lucas 조직관리(p284l) | Ella 사람관리(p284e) |
|---|---|---|
| 완료 / 턴 | completed / 20 | completed / 33 |
| 받는 말 없는 턴 · 같은 질문 · 판정 상태 · 내부 표지 · 깨진 꼴 | 모두 0 | 모두 0 |
| 가정 질문 | 표 0 · 읽으면 1(t15) | 0 |
| 한 받는 방식이 이어진 최대 | 2 | 4 |
| 사례 안 다시 쓰기 | **3/9 = 33.3% 미달** | 3/13 = 23.1% |
| 응답 p50 · p95 | 3.9 · 8.4 | 4.0 · 6.3 |

Lucas 다시 쓰기 미달로 push 하지 않았다. 시뮬 뒤 코드·프로필은 고치지 않았다.

### 읽어서 확정한 것
- 다시 쓴 6턴은 모두 처음 문장이 쓸 만했고 판별이 잘못 걸린 것이다(받는 말 없음 3 · 높임 2 · 내부 표지 1). 뒤 물음을 뗀 것 때문에 생긴 다시 쓰기는 없다.
- 낮추거나 풀이하는 받는 말 1: 사람 t11 "분위기가 풀리는 순간이었겠네요". 리더의 말을 조금 바꾼 공감 앞 절 2: 조직 t17 "걱정이 나올 것을 미리 알고", 사람 t8 "서로 맡지 않겠다고".
- '더' 물음 1(조직 t15): 리더가 "표도 제 컴퓨터에만"이라고 한 뒤 팀에서 쓰였는지를 조건을 달아 물음 — 결함. '그 뒤' 다음의 '더' 0.
- 규칙대로 닫은 사례 3(조직 첫째 `then_none` · 조직 둘째 · 사람 신뢰형성은 모델이 닫음).
- 어려움 표시 7턴 가운데 공감 3. 표시가 빗나간 것 2(사람 t13·t16), 공감을 썼는데 높임 검사에 걸려 떨어진 것 1(사람 t25), 모델이 넘겨짚는 말을 쓴 것 1(사람 t11).
- 두 물음 2/22(조직 t17·t19). 뒤 물음을 뗀 턴 4.
- 받는 말의 말끝(사례 안 22턴): 네요 9 · 군요 6 · 녹임 3 · 셨겠 3 · 그 밖 1.
- 영역 요약이 조직관리에서 빠짐(길이 상한을 두 번 넘음).
- 산출물: `.fm_work/sim/regression_p284{l,e}_*` · `.fm_work/p28/v4/`. 남은 것은 §27 P28-4 추가분.

## §100. P28-5 — 검사 오작동과 작은 결함, 저장된 출력으로 확인 (2026-12-16, 문안 확인 LLM 6회 0.0845 USD · P28 누적 3.2644 / 상한 3.4 · 시뮬·분석 없음 · push 없음)

### 고친 것(커밋 8dad9be, 5점 척도 경로만)
- 받는 말 없음: 쉼표가 든 긴 앞 절, '실 때', 팀원·상대가 주어인 앞 절(바로 앞 답과 낱말이 둘 이상 겹칠 때)도 받은 것으로 본다. 모델이 질문 칸에 받는 말까지 쓴 것은 받는 말 칸으로 옮긴다(`split_lead`).
- 높임: 공감 문장의 마지막 절과 "…설명하셨다고 하셨는데", "붙이셨네요"는 걸지 않는다.
- 내부 표지: 리더가 짚어 준 일을 받은 "짚어 주셨네요"는 누설로 보지 않는다(`output_guard`, 5점 척도에서만).
- 공감은 리더 본인의 마음만. 장면이나 다른 사람을 짐작한 문장(`scene_guess`)은 뺀다. 상황은 리더가 말한 그대로 가리키게 지시문을 고쳤다.
- 어려움 표시: 늘 하는 일을 말한 절('생기면', '때마다') · '급하게' 따위 꾸미는 말 · '부담당'은 보지 않는다. '다툰'을 더했다.
- '더': '그 뒤'를 묻기 전에도 `named` 를 확인한다. 어긋나면 닫을 수 있는 턴은 닫고, 아니면 한 번 다시 쓴다. 조건 되묻기(`cond_q`)를 막고 회귀 조건표의 판별식에도 넣었다.
- 영역 요약: 길이를 넘으면 앞 절을 덜어 말이 되는 한 문장으로 남긴다(`direction_fit`). 덜어 낼 것도 없을 때만 셋째 호출.
- 테스트 1414 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조 다른 것 0(7,892 · 7,892 · 79 · 79 · 28 · 133).

### 저장된 첫 출력 115건 다시 흘리기(호출 없음)
| 시뮬 | 첫 출력 | 다시 쓰기 전 | 다시 쓰기 후 |
|---|---|---|---|
| p283l Lucas 조직·자기 | 30 | 6 | 3 |
| p283e Ella 일·사람 | 44 | 8 | 5 |
| p284l Lucas 조직 | 15 | 4 | 1 |
| p284e Ella 사람 | 26 | 3 | 0 |
| 합 | 115 | 21 | 9 |

남은 9는 읽어서 맞게 걸린 것으로 봄: 요약 길이 3 · 값 매김 2 · 하지 않은 일 1 · 보기 질문의 틀을 옮김 1 · 기준 낱말 1 · 조건 되묻기 1. 공감 빠짐 1 → 0.

### 문안 확인 6회
- 영역 요약 둘은 나옴(하나는 길이를 넘어 앞 절을 덜어 냄). 공감 둘 중 하나(조직 t17)가 리더의 사실을 바꿈 → push 조건(넘겨짚는 말 0) 미달.
- '더' 자리 셋: 조직 t15 는 '반응'을 물음, 사람 t20 은 호출 없이 닫힘(`then_none`), 남은 한 번을 쓴 사람 t13 은 모델이 닫음. 조건 질문 0이지만 '더' 문안은 보지 못함.
- 어긋난 자리를 다시 돌리거나 지시문을 더 고치지 않았다.
- 산출물: `.fm_work/p28/v5/`(replay.py · before.json · after_final.json · spot6.json · spot6b.json).

## §101. P29-1 — 12/16 실세션(리포트 42)의 '사례 미확인' 두 건 원인 + 리포트·대화 손질 (2026-12-16, 재현용 Haiku 0.029 USD / 상한 0.3 · 시뮬·분석 없음 · push 없음)

전문 파일(.fm_work/sim/real_20261216_lucas.md)이 없어 리포트 42 PDF 의 인용과 지시문의 요약으로 재현했다. 실세션 원장의 닫힘 상태는 확정하지 못했다.

### 조사
- 동기부여 1.0: 사례 문장에 든 "평소"가 습관 낱말이고 시점 표지가 없어 `split_generalized` 가 근거를 모두 빼고, 게이트에 올리지도 않은 채 '일반화'로 떨어뜨렸다. "평소"를 빼면 남는다. 대화 쪽 매핑은 동기부여 strong(0.85).
- 넓힌 첫 질문의 문안은 원인이 아니다 — 분석은 문안이 아니라 원장의 opener_sub 로 사례를 찾는다(아홉 문안 모두 확인).
- 같은 거름에 걸리는 꼴: "…했을 때는 …했습니다", "지금은 …할 때마다 …하고 있습니다". 저장된 리더 문장 8,350개 중 130여 개.
- '하나만 더': strong 이 잡힌 하위역량과 없다고 답한 하위역량을 빼면 남는 후보가 없어 묻지 않았다.
- 대화와 분석의 어긋남: 지난 리포트 24개 624칸에서 '대화 strong + 분석 미확인'은 0건, 12/16 이 처음.

### 고친 것(커밋 3ea05d9, 5점 척도 경로만)
- 일반화 거름은 그 문장·사례에 지난 일 풀이말이 있으면 남긴다(`is_generalized_in_case`). 대화 쪽 매핑도 같은 함수로 다시 본다(`case_match.shared_strong`).
- 늦게 떠올린 답: 새 호출 없이 칸 판정에 항목 하나(`answers`). 앞 질문이면 `reopen_late`. 같은 영역의 strong 매핑이면 '사례 없음'을 푼다.
- 분석 지시문 s5-deep-v6: 없다고 한 답·답하는 모습·확인되지 않은 하위역량을 서술에 적지 않는다. 기준 문장 s5-v5 그대로.
- 조사 '은(는)'·'(으)로'. 공감 기준·상한(영역 2, 사람관리 3)·꼴, 이음말 절반, '아니면' 이중 꼴.
- 1430 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조 다른 것 0(7,892 · 7,892 · 79 · 79 · 28 · 133).

### 늦은 답 판별(Haiku)
지은 답 아홉 가지 × 두 번: 표지 있는 답은 모두 맞음, 표지 없는 답 하나가 두 번 중 한 번 어긋남. 리포트 42 인용("…전환하는 방향을 팀원들과 논의한 적이 있습니다")은 "아까 물어보신 거요"로 시작하면 앞 질문, "아 맞다, 생각났습니다"나 표지 없음이면 지금 질문(각 두 번). 매핑도 전략적 사고 strong 0.85, 비전에는 잇지 않음.

### 첫 화면 두 안
프론트 저장소는 고치지 않고 사본에서 캡처. `.fm_work/p29/v1/d/out/`(now · a · b, 폭 1440·743·390, PDF 1쪽, 옛 척도 old_*). 적용은 사용자가 고른 뒤.

## §102. P29-2 — 늦게 떠올린 답 확정 + 거름 수정 검증 + 첫 화면 적용 (2026-12-16, Haiku 재현 0.118 USD / 상한 0.2 · 동기부여 칸 수준 판정 1회 0.0626 · 시뮬은 예상 1.45 > 1.0 이라 돌리지 않음 · push 없음)

전문(.fm_work/sim/real_20261216_lucas.md)을 받아 실제 질문과 답으로 재현했다.

### A. 늦게 떠올린 답(커밋 3ca84e2, 5점 척도 경로만)
- 고치기 전: 실제 질문·답 다섯 번 모두 '지금 질문'(전략적 사고). 매핑은 전략적 사고 strong 0.9 · 변화관리 0.85 · 혁신 0.8~0.85, 비전은 근거 없는 weak.
- 규칙(`case_match.late_is_prev`): 떠올림 표지로 시작하고 들려준 일이 있으면 앞 질문. 지금 질문으로 보려면 모델이 지금 질문에만 있는 조건(`now_only`)과 그것을 채운 리더의 말(`now_said`)을 옮겨 적어야 하고, 그 말이 답에 실제로 있고 30자 안이어야 한다. "아까 말씀드린 …"은 표지로 보지 않는다. 표지가 없으면 모델이 고르며, 닫힌 하위역량의 세 질문 문안을 모두 준다.
- 고친 뒤: 실제 답 10/10 앞 질문(비전). 지은 답 아홉 가지는 '팀 이름' 하나만 네 번 중 세 번 어긋나고 나머지는 모두 맞음. "아 맞다."를 뺀 실제 답은 지금 질문(4/4).
- 주인 하위역량: 사건 줄의 하위역량 목록 맨 앞, 분석 입력의 한 덩어리(`late_owner_note`), 근거가 비었을 때 게이트 후보 채움(`fill_owner_evidence` — 사례 첫 답에서 최대 세 문장, 주장 수준은 같은 사례로 다른 하위역량에 준 최고 수준·없으면 2). 늦게 연 사례에만 적용. 게이트가 그 행동이 없다고 보면 여전히 1.0.

### B. 일반화 거름 수정의 검증(호출 없음)
- 리더 문장 9,162개(저장 DB 전부 + 12/16 실세션) 중 고치기 전 탈락 173 → 새로 통과 166 · 그대로 탈락 7. 읽어서 나눔: 지난 일 127 · 지금의 운영 방식 20 · 생각·의견 9 · 일반론·회피 9 · 잡음 1.
- 낮은 팀장 시뮬(p2613l) 160문장: 새로 통과 3, 모두 지난 일. 일반론뿐인 답은 올라가지 않음.
- 동기부여 칸 수준 판정 1회: Lv.3 · 3.0(두 표 모두 3). 리포트 42 에 넣으면 사람관리 2.7 → 약 2.9.

### C · E. 첫 화면(프론트 8899e45)
- 같은 너비 두 칸, 600px 이하 한 칸. 핵심 키워드를 아키타입 칸에. 새·옛 척도 같은 배치.
- 문구: 사례 확인 수 = 점수가 있는 칸 - 미확인 칸. 미확인 수가 없는 예전 리포트만 "N/26 하위역량 측정".
- 첫 화면 칸의 높이를 같게 묶어 대조하면 폭 셋 모두 첫 화면 칸과 01절 맨 아래 한 줄 말고는 화소가 같다(새·옛 척도 모두). PDF 쪽수 18 · 19 그대로.

- 1450 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조 다른 것 0(7,892 · 7,892 · 79 · 79 · 28 · 133).
- 산출물: `.fm_work/p29/v2/`(a1_before.out · a4_after*.out · filter_newpass.md · b7.out · est.py · stub/ · e/out/ 캡처 · e/pix_fix.py).

## §103. P29-3 — 프론트 push + 회피 답 거름 + 비전 칸 판정 + 시뮬 ①(Lucas) (2026-12-16, 비전 칸 0.0671 + 시뮬 ① 0.7520 = 0.8191 USD / 상한 1.5 · ② 는 넘을 것 같아 멈춤 · 백엔드 push 없음)

- 프론트 8899e45 push(21:59). 배포된 화면을 열고 API 응답만 저장된 자료로 바꿔 확인: 리포트 42 첫 화면 값(1440 · 743 · 390)과 옛 척도 1건(1440 · 390) 모두 A안, 1440 의 글자는 로컬 후 캡처와 모두 같음. 운영 백엔드에는 요청하지 않음.
- 회피 답 거름(387d060): `is_empty_habit`. 9,162문장에서 새 통과 166 → 162, 다시 탈락한 것은 회피 넷뿐, '지난 일' 127 가운데 다시 탈락 0.
- 비전 칸 수준 판정 1회(그 답 + 이어진 세 턴): Lv.4 · 4.0(두 표 모두 4). 리포트 42 에 넣으면 조직관리 3.3 → 4.0.
- 시뮬 ① p293l(조직관리 · 사람관리, 53턴): 조건 모두 통과, p95 8.2, 다시 쓰기 4.2%. "아 맞다" 사례는 비전으로 열리고 전략적 사고 질문이 그 사례 뒤에 다시 나옴. 공감 조직 0 · 사람 1. 넘어가는 턴 12 중 이음말 6(고정 문장 1 포함).
- 1451 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조 다른 것 0(7,892 · 7,892 · 79 · 79 · 28 · 133).
- 산출물: `.fm_work/sim/regression_p293l_transcript_lucas.md` · `regression_p293l_s5.md` / `.fm_work/p29/v3/`(refilter.py · vision.out · agg_p293l.md · prod_shot.mjs · prod/).

## §104. P29-4 — 대화 손질 일곱 가지 + 시뮬 ②(Ella) (2026-12-16, 시뮬 ② 코치 쪽 0.6966 + 리더 0.0070 = 0.7036 USD / 상한 0.9 · P29-3 부터 1.5227 / 1.75 · 분석 없음 · push 없음)

**구현(de0f357, 5점 척도 경로만)**
1. 사례 없음 단계에서 다시 물을 때 진전 없는 턴 수를 0 으로 되돌린다.
2. 받는 방식 넷(공감 · 되짚기 · 짧은 호응 · 받는 말 없이 질문)으로 지시문을 다시 씀. 바로 앞 두 턴 안에 되짚었으면 이번에는 되짚지 않게 하고, 이미 되짚은 말을 입력으로 준다. 넘어가는 턴은 방금 답만 받는다. 받는 말 없이 바로 물어도 답의 낱말로 이어지면 통과(`carries_on`) — 종전 검사를 느슨하게 함.
3. 정해 둔 이음말을 지움. 이음말은 영역에서 두 번까지, 잇달아 쓰지 않음. 사례 없음 세 단계 뒤의 고정 문장은 유지.
4. 공감 대상에 팀원이 처지거나 힘들어하는 것을 마주한 일을 넣음. 상한 그대로.
5. 이미 쓴 반응 질문을 입력으로 주고, 장면의 사람과 일을 넣어 묻게 함.
6. 첫 답이 묻기 · 듣기 · 알아차리기까지면 "그래서 무엇을 하셨는지"를 묻고, 그 답에도 없으면 한 번 더(`tail_again`). 턴 예산 그대로.
7. '하나만 더'의 질문은 코드가 그 하위역량의 여는 질문 문안에서 고르고, 모델은 앞의 한 문장만 쓴다.

**시뮬 ② p294e(Ella, 50턴)와 ①(Lucas)** — 서로 다른 코드

| | ① p293l | ② p294e |
|---|---|---|
| 공감 · 되짚기 · 짧은 호응 · 받는 말 없이 질문 | 1 · 28 · 11 · 2 | 2 · 10 · 26 · 0 (고정 받는 말 1 별도) |
| 넘어가는 턴 가운데 이음말 | 12 중 6 | 12 중 2 |
| "어떤 반응" | 5 | 0 |
| 사례 안 다시 쓰기 / p95 | 4.2% / 8.2초 | 0.0% / 7.4초 |

- 조건표: '받는 말 없는 턴' 1 미달, 나머지 통과. 미달 턴에는 고정 받는 말이 있어 도구의 오판으로 봄(§27).
- 신뢰형성: 두 번 없다고 한 뒤 세 번째 답이 사례로 열려 세 턴 이어지고 강한 근거로 잡힘.
- "아 맞다": 비전 사례로 열리고, 전략적 사고 질문이 그 사례 뒤(t15)에 다시 나옴. 닫을 때의 판정은 전략적 사고 강함 · 비전 약함.
- 공감 조직 0 · 사람 2. 꼬리 질문 둘 쓴 사례 0. '하나만 더' 1회(비전, 첫 질문과 같은 문안).
- 1460 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조 다른 것 0(7,892 · 7,892 · 79 · 79 · 28 · 133).
- 산출물: `.fm_work/sim/regression_p294e_transcript_ella.md` · `regression_p294e_s5.md` / `.fm_work/p29/v4/`(agg_p294.py · extra_p294.py · agg_p294e.md).

## §105. P29-5 — 백엔드 push + 대화 손질 여섯 가지 + 시뮬(Lucas, 사람관리) (2026-12-16, 시뮬 코치 쪽 0.3740 + 리더 0.0037 = 0.3777 USD / 상한 0.6 · 분석 없음 · 새 커밋은 push 없음)

- 앞 묶음 아홉 커밋(f103787 … 81a1b0b) push(23:35). 배포 뒤 루트 응답 commit = 81a1b0b.

**구현(7fb88c3, 5점 척도 경로만)**
1. '그럴 수 있습니다'는 사례가 없다거나 기억나지 않는다는 답에만(`none_or_forgot`). 모델이 다른 답에 쓰면 다른 짧은 호응으로 바꾼다.
2. '하나만 더'는 쓰지 않은 여는 질문 문안이 남은 하위역량에만(`opener_rows` · `opener_used`, 내용 낱말 겹침 0.75 이상이면 나간 문안). 남는 대상이 없으면 하지 않는다. 늦게 떠올린 답 때문에 건너뛴 질문을 다시 물을 때도 다른 문안을 쓴다. 회귀 도구의 '같은 질문'이 같은 영역에서 되풀이된 여는 문안을 잡는다(p294e 의 t23 · t15, p293l 의 t15).
3. 넘어가는 턴: 방금 답이 리더가 한 일을 담은 긴 답이면 한 줄로 되짚으라고 지시문에 적음. 이 영역에서 쓴 짧은 호응과 횟수를 입력에 준다(검사 없음).
4. `tail_again`: 하지 못했다 · 따로 한 것은 없다는 답에도 한 번 더. 주어 없이 이어진 상태는 한 일로 세지 않고, 칸 판정의 한 일 칸이 비었으면 한 번 더.
5. 받는 말에 물음꼴이 섞인 것은 깨진 꼴. 물음을 줄일 때 '-시고'는 '-셨습니까'로(지금 · 요즘을 물은 질문은 현재형). 보기 질문 넷을 그 장면의 낱말 없이는 쓸 수 없게 고침.
6. 한 일 없이 없다 · 못했다만 있는 답은 공감 문장 말고는 짧은 호응으로(`no_deed_answer`). '…기록은 없고,' 꼴도 하지 않은 일을 되짚은 것으로 본다.

**저장된 출력 확인(호출 없음)**: ① · ② 첫 출력 91개 가운데 달라진 것 5 — 모두 지시한 턴(② 조직 t19 · 사람 t10 · t22 · t24 · t26). 저장된 짧은 사례 262쌍에서 한 번 더 물을 자리는 처진 팀원 사례 8.

**시뮬 p295l(Lucas, 사람관리, 32턴)**
- 받는 말(전문을 읽어 확정, 23턴): 공감 2 · 되짚기 9 · 짧은 호응 11 · 바로 질문 1. 도구의 수는 2 · 10 · 10 · 1.
- "그럴 수 있습니다" 2번(t12 · t26) — 둘 다 없었다 · 기억나지 않는다는 답.
- 꼬리 질문을 둘 쓴 사례 1(동기부여, t23 · t24). '하나만 더' 1회, 쓰지 않은 문안.
- 짧은 호응은 '그러셨군요' 3 · '알겠습니다' 3('하나만 더' 턴의 "예, 알겠습니다"까지 4).
- 조건표: '한 꼴로 이어진 최대 횟수' 5 미달, 나머지 통과. p95 6.7초, 다시 쓰기 0 / 11.
- 하위역량 아홉 모두 강한 근거.
- 1471 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조 다른 것 0(7,892 · 7,892 · 79 · 79 · 28 · 133).
- 산출물: `.fm_work/sim/regression_p295l_transcript_lucas.md` · `regression_p295l_s5.md` / `.fm_work/p29/v5/`(replay5.py · cmp.py · tails.py · rejudge/ · agg_p295l.md).

## §106. P29-6 — 두 물음 줄이기 · 꼬리 질문의 열린 꼴 + 시뮬(Ella, 사람관리) (2026-12-17, 시뮬 코치 쪽 0.4329 + 리더 0.0047 = 0.4376 USD / 상한 0.6 · 분석 없음 · push 없음)

**구현(cb800ed, 5점 척도 경로만)**
1. `trim_second`: 물음 둘 가운데 리더가 한 일을 묻는 쪽을 남긴다(`asks_deed` — 마지막 절의 주어와 높임으로 본다). 둘 다 그렇거나 둘 다 아니면 종전처럼 앞의 것.
   - 앞 물음 없이는 뒤가 설 수 없으면 앞의 것: '어떤 일이었고 …', '있었다면 …'.
   - 묻는 대상이 앞에만 있으면 이어 붙이고('…보신 부분은 어떻게 골라 두셨습니까'), 뒤가 두 어절뿐이면 '그래서 리더님은'을 붙인다.
   - '뭐라고'도 묻는 말로 센다(종전에는 세지 않아 줄이기가 걸리지 않았다). '아니면'으로 이은 꼴은 그대로 앞을 남긴다.
2. 꼬리 질문 지시문 네 줄에 열린 꼴로 맺으라는 말(`_TAIL_OPEN`)을 넣고, '있으셨습니까'로 맺어도 된다는 예외를 없앰. 검사는 더하지 않음.
3. 회귀 도구: 없다 · 기억나지 않는다는 답에 붙은 짧은 호응은 이어진 횟수에서 뺀다(끊지도 세지도 않는다). 꼴별 수에는 센다. p295l 재판정: 5 → 3, 모두 통과.

**저장된 출력(호출 없음)**: P29-5 t23 은 "…마음이 쓰이셨겠습니다. 그 말을 들은 뒤 리더님은 어떤 일을 하셨습니까?"로 남는다. ① · ② · p295l 첫 출력 114개 가운데 달라진 것은 이것 하나. 저장된 5점 척도 질문 270개 가운데 달라진 것 3.

**시뮬 p296e(Ella, 사람관리, 34턴)**
- 조건표 모두 통과. p95 7.8초, 다시 쓰기 0 / 13, 이어진 최대 횟수 2. 넘어가는 턴 하나(t12)가 10.0초.
- 받는 말(25턴): 공감 2 · 되짚기 8 · 짧은 호응 13 · 바로 질문 2.
- 물음을 줄인 턴 1(t32, 앞이 리더가 한 일이라 앞이 남음). 뒤를 남기는 새 길은 시뮬에서는 나오지 않았다.
- 꼬리 질문을 둘 쓴 사례 1(동기부여, t24 · t25) — 둘 다 열린 꼴.
- "그럴 수 있어요" 3번(t13 · t26 · t27) 가운데 t26 은 어긋난 자리.
- 하위역량 아홉 모두 강한 근거.
- 1488 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조 다른 것 0(7,892 · 7,892 · 79 · 79 · 28 · 133).
- 산출물: `.fm_work/sim/regression_p296e_transcript_ella.md` · `regression_p296e_s5.md` / `.fm_work/p29/v6/`(replay6.py · cmp.py · cases.py · allq.py · rejudge/).

## §107. P30-1 — 12/17(Lucas)·12/18(Ella) 실세션 점검: 채점 네 칸 조사 + 대화 손질 여섯 가지 (2026-12-18, 칸 판정 재현 6회 + Haiku = 0.4519 USD / 상한 0.6 · 시뮬·전체 분석 없음 · push 없음)

**A. 채점 조사(55952ff — 고친 것은 A-1 하나)**
1. Lucas 인재육성 '사례 미확인': 일반화 거름·게이트·입력 잘림 어느 것도 아님(게이트 두 표 모두 3.0, 답은 영역 대화에 들어 있음). 병합 규칙상 판정기의 실행이 모두 그 칸의 근거를 비웠을 때만 나오는 결과다. 판정기 한 칸 재현에서는 계획 답을 근거로 골라 수준 3 — 재현되지 않음. 판정기 규칙 2-B('실제로 한 행동'만)가 계획을 말한 답을 흔들리게 하는 자리로 보이나 운영 기록이 없어 확정하지 못함.
   - 코드의 결함: 판정기가 비우면, 대화의 매핑이 강한 근거로 본 자기 사례가 있어도 게이트에 가지 못하고 미확인이 된다. `fill_owner_evidence` 를 늦은 답(P29-2)에서 자기 사례 전체로 넓힘.
   - 병합(`settle_filled`): 판정기가 고른 근거로 측정된 실행이 하나라도 있으면 채운 실행은 종전처럼 '근거 후보 없음'으로 되돌린다. 그대로 세면 주장 수준 2 가 3.0 이던 칸을 끌어내린다.
   - 같은 까닭으로 빠질 수 있는 문안: 인재육성 1·2, 전략적 사고 1, 실행력 2, 업무계획 2, 의사소통의 넓힌 문안(계획·결정·고민을 묻는 꼴).
2. Ella 실행력 4.5: 재현됨(두 표 4.5). `outside_target_ok` 가 '강사님'을 통과시킴 — 기준 문장의 '외부 상대'를 그대로 읽은 것. 고치지 않음.
3. Ella 공감 4.0: 공감 사례만 올리면 두 표 3.0, 신뢰형성 사례의 정기 면담 문장이 근거에 섞이면 두 표 4.0 — 재현됨. P26-4 의 같은 영역 인용 인정이 주기 근거에도 적용된다. 고치지 않음.
4. Ella 성과평가 및 피드백 2.0: 재현되지 않음(판정기 수준 3, 게이트 두 표 3.0). 게이트는 주장보다 올리지 못하므로 판정기의 주장이 2 였던 실행에서 나온 값. 운영의 판정 이유 원문은 로컬에 없음.
5. 사례별 4.0 이상 칸 수: 리포트 43·44 의 칸별 근거가 로컬에 없어 만들지 못함. 매핑으로 본 '강한 근거로 잡힌 칸 수'만 냄(조직·사람·자기관리 29사례).

**B. 대화 손질(725cbbb, 5점 척도 경로만)**
6. 시각은 이미 한국 시각. 저녁이 18~23시였던 경계와 잡담 사전이 원인 → 경계 다섯, 새 인사·잡담 문안(식사 없음), 첫 답이 4어절 이하면 둘째 잡담 없이 하는 일로.
7. 칸 판정 incident=false 인데 한 일 칸이 비지 않은 여는 답 → 고정 문안으로 그 가운데 한 번을 물음. 사례당 한 번, 세 단계·리더 턴·영역 턴에 세지 않음.
8. 대상이 '자기 사례가 강한 근거로 잡히지 않은 것'이라 여러 턴 묻고도 매핑이 약한 하위역량만 남았다. `coach_s5.final_rank`(0 통과할 문장 없음 · 1 계획뿐 · 2 강한 근거 아님 · 3 한 일이 하나뿐), 네 턴 이상·깊은 사례·없다고 한 것은 제외. 없으면 묻지 않고 닫음.
9. 이어 가는 턴은 잇는 말 + 질문만(`ask_only`).
10. 말머리는 직전 두 사례에 repeat_of 가 있을 때만(종전 조건도 유지). '그 일뿐'이라는 답을 앞 사례로 받아들이는 처리는 말머리와 떼어 남김(`heard_tag`).
11. 공감은 한 문장(지시문 + `fit_receive`), 풀이·생각을 묻는 질문은 지시문 + 한 번 다시 쓰기(`think_question`).

**확인(호출 없음)**
- 말머리 16곳 → 0. 쉬어 가기 두 턴은 질문만. 공감 두 문장 1 → 한 문장. 풀이 질문 1 걸림. '하나만 더' 대상: Lucas 사람관리 인재육성, Ella 성과관리 성과평가 및 피드백, 나머지 여덟 영역 없음.
- A-1: 저장된 리포트 44개의 미확인 198칸 가운데 새로 올라가는 칸 1(12/4 중심성, 구체적인 사례). 실행별 기록이 있는 583칸 가운데 판정기가 한 번이라도 비운 칸 6. 채워질 수 있는 문장 1,070개 가운데 일반화 거름에 걸리는 것 0.
- 1505 passed / 0 failed / 0 error (+2 skipped). 꺼진 경로 대조: 7,892 · 7,892 · 28 · 133 다른 것 0, 스냅샷 79 · 79 는 병합 함수의 이름 목록 하나(새 함수)만 다르고 병합 결과 4,000조합 × 2 다른 것 0.
- 산출물: `.fm_work/p30/v1/`(gates.py · judge1.py · after.py · table_b.py · fillpool.py · miss_cells.py · merge_off.py).

## §108. P30-2 — 채점 세 가지(실행력 4.5 제외 범위 · 주기 근거 · 판정기가 비운 칸) + 시뮬 2회(Ella·Jessica, 사람관리) + 인사 표 (2026-12-18, 칸 판정 재현 6회 0.3444 + 시뮬 0.9331 = 1.2775 USD / 상한 1.4 · 전체 분석 없음 · push 없음)

**1. 실행력 4.5 의 제외 범위(41a2a2d, s5-v6)**
- 기준 문장 끝: "…대체 장소·물품·강사 등을 구하려는 구매·섭외·계약, 그리고 이미 섭외·계약한 강사·업체와 일정이나 조건을 다시 맞추는 일은 포함하지 않음(4.0의 장애 제거에 속함)". `SCALE5_VERSION = 2026-12-18.s5-v6`, 문서 두 벌은 도구로 다시 만듦.
- 코드 확인: `half_mark(deny_target=S5_EXEC_HIRED_RE)` — 실행력 칸의 Lv.4+ 표시에서 대상 낱말(없으면 인용)에 '강사'·'업체'가 있으면 표시를 버린다(사유 scope). 일정 재협의인지는 낱말로 가리지 않는다.
- 재현: Ella 실행력 **4.0**(두 표 4·4, 게이트가 스스로 제외 범위를 적용). 12/9 실행력 **3.0** 그대로(두 표 3·3).
- 같은 묶음의 성과평가 및 피드백은 3·2·2 → 2.0(P30-1 재현은 3·3). P30-1 §107 의 "운영 2.0 은 판정기 주장이 2 였던 실행에서 나온 값"은 단정이 지나쳤다 — 게이트 자체가 2 를 낼 수 있다.

**2. 주기·기록·기간 근거는 그 하위역량의 근거 사례에서만(41a2a2d, gate-v6)**
- `s5_level_check`: 유형이 best·self(신뢰형성·동기부여·공감·자기인식·회복탄력성·중심성)이고 근거 사례 원문이 있으면 수준 인용 대조와 구체 낱말 확인을 그 원문(`own_sources`)으로 한다. 그 밖의 유형의 수준 인용은 종전대로 같은 영역 전체.
- 근거 사례 = 그 하위역량으로 연 사례(+같은 일을 다시 꺼낸 사례), 없으면 매핑된 사례. 근거 사례 정보가 없는 옛 세션은 종전대로.
- 게이트 규칙 13 에도 같은 뜻의 문구를 넣음(`S5_GATE_VERSION = 2026-12-18.s5-gate-v6`).
- 재현: Ella 공감 **3.0** — 다만 게이트 두 표는 여전히 Lv.4(다른 사례의 "지금도 한 달에 한 번…"을 수준 인용으로) 이고 코드 확인이 근거 사례 밖(case)으로 내렸다. Ella 신뢰형성 **4.5 그대로**.
- 저장된 리포트(호출 없음): 5점 척도 리포트 10건 · 여섯 하위역량 60칸 · Lv.4 이상 실행이 있는 칸 10(근거 사례 정보 없는 옛 세션 3) → 점수가 달라지는 칸 0.

**3. 판정기가 비운 칸을 한 번 더(41a2a2d)**
- `refill_subs(run_results)`: 앞 실행이 모두 채움 표시(owner_filled)인 하위역량. `_analyze_outer_parallel` 의 3회째 한정 판정과 `prewarm_chapter` 가 이 목록을 대상에 더한다. 다시 돌린 결과에 근거가 있으면 평소처럼 검증·병합(`settle_filled` 가 채운 실행을 되돌림), 그래도 비면 종전의 채움(주장 수준 2).
- 재현(Lucas 인재육성, 판정기 1 + 게이트 1): 다시 돌린 판정기는 계획 답 두 문장을 근거로 수준 3, 게이트 두 표는 Lv.2("적용 사실이 발화에 없어") → **미확인 → 2.0 측정**(측정 1/3, 근거 제한적 표시).
- 횟수·비용: 저장 리포트 44건의 미확인 198칸 가운데 해당 1칸 + 12/17 인재육성 → 실세션 네 건에서 2칸, 시뮬 포함 리포트당 약 0.02칸. 한 칸 추가 비용 실측 0.17 USD(캐시 없는 상태 — 운영은 앞 실행의 캐시를 읽어 더 낮을 것이나 재지 않음).

**4. 시뮬 2회(태그 p302 · 프로필 detail_team_lead_s5_p30 · 사람관리 · f723ac6 의 usual_first)**
- 두 코치 모두 5점 척도 조건 통과. Ella: 한 꼴 최대 4 · 다시 쓰기 15.4%(2/13, cond_q) · p95 7.3 · 0.4642 USD. Jessica: 3 · 7.7%(1/13, cond_q) · 6.7 · 0.4689 USD. 받는 방식 가·나·다·라: 2·9·13·2 / 2·10·13·1.
- 평소 방식 답(t19~t21): "평소 그렇게 해 오셨군요. 그 가운데 기억나는 한 번을 들려주시겠어요?/들려주시겠습니까?" → 리더가 사례를 말하고 꼬리 질문으로 이어짐(사례 없음으로 처리되지 않음).
- '하나만 더'(t34): 두 코치 모두 동기부여, 쓰지 않은 문안. 세 번 없다고 한 공감은 다시 묻지 않음. 말머리가 붙은 턴 없음. 공감 문장 각 2개(한 문장).
- 찾은 것은 §27 P30-2 줄에(고치지 않음).

**5. 인사(호출 없음)** — 05~10시 "오늘 아침은 어떻게 시작하셨어요?" · 11~13시 "오늘 오전은 어떻게 보내셨어요?" · 14~17시 "오늘 오후는 어떻게 보내고 계세요?" · 18~20시 "오늘 하루는 어떻게 보내셨어요?" · 21~04시 "늦은 시간에 시간 내 주셨군요. 오늘 하루는 어떠셨어요?"(합쇼체는 같은 뜻의 '-습니까'). 둘째 잡담은 첫 답이 4어절 이하면 건너뛰고 하는 일 질문, 길면 받는 말 한 문장 + 고정 질문 셋 중 하나(시각과 무관).

**확인**
- 1512 passed / 0 failed / 0 error (+2 skipped, 새 테스트 7). 꺼진 경로 대조: 스냅샷 79 · 79 가운데 병합 모듈의 함수 이름 목록 하나(새 함수 `refill_subs`)만 다르고 병합 결과 4,000조합 × 2 다른 것 0. GATE_SYSTEM · GATE_SYSTEM_HALF 는 그대로(테스트로 고정).
- 산출물: `.fm_work/p30/v2/`(gates.py · rerun.py · count2.py · greet.py · sim_report.py · merge_off.py), 시뮬 `.fm_work/sim/regression_p302_*`.

## §109. P30-3 — push(888d207) + 대화 손질 다섯 가지 + 시뮬(Jessica, 사람관리) (2026-12-18, 시뮬 코치 쪽 0.4864 + 리더 0.0041 = 0.4905 USD / 상한 0.6 · 분석 없음 · 새 커밋은 push 없음)

**push.** 725cbbb · 55952ff · 8b941b8 · 41a2a2d · f723ac6 · 888d207 을 `tools/push_approved.sh` 로 올림(12/18 08:48), 운영 루트의 commit = 888d207 확인(08:50).

**고친 것(66746d9, 5점 척도 경로만 — coach_s5.py · diagnoses.py 의 `_final_row`)**
1. 계획·의도로 답한 경우: `plan_answer` — 계획으로 맺은 문장('…하려고 합니다 · …할 계획입니다 · …하려고 했습니다 · …하려고 계획한 적이 있습니다')이 있고 나머지 문장에 한 일이 없는 답. 사례 안 턴의 입력에 `PLAN_BLOCK`(계획을 되짚거나 캐묻지 않고, 그 가운데 실제로 해 본 것을 지난 일로 · 열린 꼴로)을 붙인다. 꼬리 질문의 답도 계획뿐이고 사례 전체에 한 일이 없으면 `tail_again` 이 한 번 더 묻게 한다(사례당 둘의 상한은 호출부 그대로).
   - '-기로 했습니다'(정한 일)는 계획으로 보지 않는다. '맡겨 봤습니다 · 바꿔 봤습니다'(해 본 일)는 한 일로 센다(`_tried`) — 종전에는 '봤'을 본 것으로 세어 "실제로 해 본 것"의 답이 한 일 없음이 됐다. 저장된 리더 답 4,761개에서 한 일 판별이 달라진 답 72(본 것이 한 일로 잡힌 것 0), 계획 답으로 잡힌 것 5.
2. 꼬리 질문의 닫힌 꼴: 지시문의 열린 꼴 줄은 이미 있었고(Q_LINES · _TAIL_OPEN) 남았으므로 코드가 고쳐 쓴다 — `open_tail`: '…신 것(게·건)이 있습니까' → '…신 것은 무엇이었습니까', '…신 일(적)이 있습니까' → '…신 일은 무엇이었습니까', 꾸미는 말이 '-는 · 계신'이면 '무엇입니까'. 마지막 절에 묻는 말(무엇·어떻게…)이 있거나 꾸미는 말이 없는 질문('그런 일이 있었습니까')은 그대로. 사례 안 턴(`render`)에서만 — 여는 질문과 사례 없음 고정 문안은 이 길을 지나지 않는다.
3. '그럴 수 있습니다': `in_story`(이 일에서 앞서 무엇이든 들려준 답이 있다)면 고르지 않는다 — 지시문 두 곳도 '여는 질문에 … 답에만'으로, 넘어가는 턴의 보기 하나는 '네, 알겠습니다.'로.
4. '하나만 더': `final_rank` 가 꼬리 질문을 둘 쓴 사례의 하위역량(tails ≥ 2)과 앞의 이야기를 되풀이해 답한 하위역량(retold = repeat_of)을 고르지 않는다.
5. 상대의 말·반응만 전한 답: `other_only`(문장마다 팀원·상대가 주어이거나 그 말을 이어 옮긴 것, 리더가 묻거나 들은 것으로 맺은 문장·없다는 문장이 없음)이면 공감 문장 말고는 짧은 호응으로 바꾸고, 호응도 '그러셨군요'는 고르지 않는다. 지시문 두 곳에 '상대의 말이나 반응을 리더가 그렇게 되게 한 일처럼 바꿔 말하지 않는다'.

**저장된 출력 확인(호출 없음, `.fm_work/p30/v3/check.py`)**
- 1: 12/17 인재육성 답 → 계획 답으로 잡히고 입력에 PLAN_BLOCK. 그때 나간 꼬리 질문은 계획의 순서를 물은 것이었다.
- 2: p302 Jessica t16·t25·t31, Ella t33 → 모두 고쳐 씀. 저장된 5점 척도 시뮬의 사례 안 코치 턴 1,047 가운데 고쳐 쓰는 질문 37.
- 3: p296e t26 → '네, 알겠어요.' · p302 Jessica t27 → '네, 알겠습니다.' 사례 없음 2단계의 고정 문안은 그대로.
- 4: p302 두 코치 모두 그때의 후보(동기부여 — 꼬리 질문 둘, 인재육성 — 같은 이야기를 되풀이)가 빠져 대상 없음(묻지 않고 닫는다).
- 5: p302 Ella t22 · Jessica t22('…알아차리게 하셨군요') → 짧은 호응.

**시뮬 p303(Jessica · 프로필 detail_team_lead_s5_p303 — 인재육성 여는 질문에 계획으로 답함)** — 조건 미달 둘: 가정 질문 1(t33) · p95 9.5초. 그 밖은 통과(한 꼴 최대 2 · 사례 안 다시 쓰기 7.1% · 받는 방식 2·8·12·4).
- 계획 답(t32~t34): 코치는 실제로 해 본 것을 물었으나 조건 꼴 — 위 §27 줄. 리더가 한 일을 말한 뒤 사례를 닫음(꼬리 질문 하나).
- 닫힌 꼴 꼬리 질문 0(코드가 고쳐 쓴 것도 0). '그럴 수 있습니다'는 사례 없음 2단계 고정 문안 두 곳(t13 · t28)뿐 — 이야기 안의 답(t27)에는 '네, 잘 알겠습니다.'
- '하나만 더'(t34): 인재육성 — "핵심 팀원과 다음 성장 단계를 두고 이야기하신 적, 최근에 있으셨습니까?" 동기부여(꼬리 질문 둘)는 후보에서 빠짐.
- 조건 미달이라 push 를 청하지 않는다. 찾은 것은 §27 P30-3 줄(고치지 않음).

**확인** 1520 passed / 0 failed / 0 error (+2 skipped, 새 테스트 8). 꺼진 경로 대조: 지시문·입력 7,892 조합 × 2 다른 것 0, 스냅샷 79 × 2 다른 것 0(P30-2 판과). 산출물 `.fm_work/p30/v3/`(edit1·2.py · deeds_diff.py · check.py · check.out · sim_report.py · sim_j.log), 시뮬 `.fm_work/sim/regression_p303_*`.

## §110. P30-4 — 되돌림 둘 + 손질 하나, 저장된 출력으로 확인 (2026-12-18, 비용 0 · 시뮬·LLM 없음 · push 없음)

**먼저.** P30-3 의 push(888d207) 뒤 운영 루트 응답을 다시 확인 — commit = 888d207(12/18 09:14 KST, 첫 시도는 빈 응답 · 둘째 시도 HTTP 200).

**판정(§27 P30-3 줄).** 조건표의 '가정 질문 1'(t33) · p95 9.5초는 결함이 아니다. 닫힌 꼴 고쳐 쓰기(P30-3 C-2)는 지시가 잘못이었다.

**고친 것(f92bba2, 5점 척도 경로만 — coach_s5.py · tools/regression_check.py)**
0. 가정 질문 검사: 회귀 조건표(`_S5_HYPO_RE`)는 앞으로의 일을 묻는 꼴만 센다 — '어떻게 하셨는지'(지난 일)는 빼고 '어떻게 하셨을 것'(일어나지 않은 일)은 남긴다. P28-5 3 에서 같은 식에 얹었던 '조건을 달아 되묻는 꼴'은 식에서 떼어 `coach_s5.cond_question(질문, 방금 답)`으로 본다 — 방금 답에 없다·않다·못 했다는 말(`_NAMED_LACK_RE`)이 있을 때만 건다. 제품의 cond_q(다시 쓰기 · '더' 닫기)도 같은 함수다.
1. 닫힌 꼴 꼬리 질문 — 되돌림: `open_tail` · `closed_tail` 과 render 의 고쳐 쓰는 줄을 뺐다. 지시문: Q_LINES 의 열린 꼴 줄을 "리더가 이미 했다고 말한 일을 더 물을 때는 열린 꼴 / 있었는지 아직 듣지 못한 일은 '~신 것이 있습니까', '~신 적이 있습니까' 꼴로 있었는지부터 — 이미 한 것으로 깔고 묻지 않는다"로, 꼬리 질문 네 줄에 붙던 `_TAIL_OPEN`("있었는지 없었는지를 묻지 않는다", P29-6 2)을 `_TAIL_FORM`("했다고 말한 일은 무엇을·어떻게 / 했는지 아직 듣지 못한 일은 있었는지를 / 하지 않았다고 한 일, 했다고 말하지 않은 일을 한 것으로 깔고 묻지 않는다")으로 바꿨다. 해요체 코치에게는 '~신 것이 있으세요' 꼴로 보인다(`_voiced`).
2. 두 번째 꼬리 질문 — `tail_again`: 첫 꼬리 질문의 답에 리더가 따로 한 것이 없다 · 하지 못했다고 말한 문장이 있으면(`said_undone`) 묻지 않고 닫는다. `said_undone` = 종전 `_UNDONE_RE`(못 했 · 한 것이 없 · 하지 않았 · 안 했) + '따로·딱히'를 앞세운 '-ㄴ 것이 없다 · -지 않았다'. 상대가 한 말로 옮긴 것('못 했다고 했습니다')과 상대를 화제로 세운 문장('그 팀원은 끝내 … 못했습니다')은 뺀다 — '그 팀원이 맡은 일을 바꾸지는 못했습니다'의 '팀원이'는 안긴 절의 주어라 리더가 못 한 것으로 본다. 마지막 꼬리 질문 줄(TAIL_LAST_LINE)에서 '하지 못했다는 답이면 달리 해 본 것을 묻는다'(P29-5 4)는 문장을 뺐다. 계획뿐인 답에 한 번 더 묻는 것(P30-3 1)은 그대로 — 다만 하지 못했다는 말이 함께 있으면 닫는다.
   - '답이 상대의 말·반응만 전할 때만'을 `other_only` 로 따로 걸지는 않았다 — 그 판별은 주어 없는 '물어보니 …다고 했습니다'를 놓쳐 P29-4 의 본래 경우까지 빠진다. 종전 판별(두 답 어디에도 리더가 한 일을 말한 절이 없음 · 칸 판정)에서 '없다·못했다'만 닫는 쪽으로 옮겼다.
3. 받는 말만 걸렸을 때 — `recv_only`: 처음 쓴 것이 검사에 걸렸을 때, 받는 말을 짧은 호응으로 바꾼 글이 같은 검사(C.check · text_issues)를 모두 지나면 다시 쓰지 않고 '호응 + 처음 쓴 질문'을 낸다(meta recv_swap, how 는 llm). 질문에 걸린 것이 하나라도 남으면 종전대로 한 번 다시 쓴다. 늦게 떠올린 답의 고정 받는 말과 '더'가 잘못된 턴은 대상이 아니다. 하려는 것만 말한 답(plan_answer)에는 지난 일을 받는 호응('그러셨군요 · 그랬군요 · 그런 일이 있었군요')을 고르지 않는다. 받는 말 지시문에 "리더가 하지 않은 말을 '~라고 하셨는데', '~라고 하셨지요' 하고 리더가 한 말처럼 옮기지도 않는다" 한 줄(검사는 두지 않음).

**저장된 출력 확인(호출 없음, `.fm_work/p30/v4/check.py` → check.out · 네 벌 밖은 pool.py → pool.out)** — 전은 P30-3 코드(66746d9), 후는 지금 코드.
- 1: P30-3 코드가 고쳐 쓰던 네 턴(p302 Ella t33 · Jessica t16 · t25 · t31)이 모델이 쓴 그대로 나간다('…바꾸신 것이 있습니까'). p303 · p296e 는 0.
- 2: 두 번째 꼬리 질문이 나갔던 네 턴(p302 Ella t26 · Jessica t26 · p303 t26 · p296e t25, 모두 동기부여 '…맡은 일을 바꾸지는 못했습니다') → 넷 다 묻지 않고 닫는다. 저장된 5점 척도 시뮬 13벌로는 다섯 가운데 하나가 남는다(p295l t24 — 팀원의 말만 전한 답).
- 3: 처음 쓴 것이 걸려 다시 쓴 네 턴 — p303 t33(hon)은 받는 말만 바꿔 처음 쓴 질문이 나간다("네. 그러면 그 전에, … 실제로 해 보신 일은 어떤 것이 있었습니까?"). p302 Ella t16 · t21(cond_q)은 0 의 판별이 바뀌어 처음 쓴 것이 그대로 나간다. p302 Jessica t26(cond_q — 방금 답에 '못했')은 종전대로 다시 쓰지만 2 로 그 턴 자체가 없어진다.
- 딸린 것: 새 검사로 네 벌의 가정 질문은 모두 0. '하나만 더'의 대상은 네 벌 모두 동기부여가 된다(§27 P30-4 첫 줄).

**확인** 1524 passed / 0 failed / 0 error (+2 skipped, 새 테스트 4 · 고친 테스트 파일 8). 꺼진 경로 대조: 지시문·입력 7,892 조합 × 2 다른 것 0, 스냅샷 79 × 2 다른 것 0(P30-3 판과). 대화 쪽 수정이라 push 전 2코치 회귀 점검이 필요하다(이번 지시는 비용 0 — 돌리지 않음).

## §111. P30-5 — '하나만 더'의 앞 절 + push 전 2코치 점검(Ella 사람관리 · Lucas 성과관리) (2026-12-18, 시뮬 0.3965 + 0.2826 = 0.6791 USD / 상한 0.95 · 분석 없음 · push 없음)

**판정(§27 P30-4 줄).** '없다 · 못했다'로 닫힌 사례의 하위역량은 '하나만 더'의 대상에서 빼지 않는다. 제품 쪽 조건 꼴 검사는 좁힌 채로 둔다.

**고친 것(3e7ef63, 5점 척도 경로만 — coach_s1.py · coach_s5.py · routes/diagnoses.py)**
1. '하나만 더'가 이미 사례를 들은 하위역량을 물을 때 문안 앞에 다른 때의 일을 청하는 절을 붙인다 — 코드가 붙이는 고정 절이다(`coach_s1.FINAL_LEADS` · `final_lead`, 모델은 쓰지 않는다). 여는 질문의 앞 절 장치(Q_LEADS · other_than_mark — 직전 두 사례 안에서 같은 이야기를 다시 썼을 때만, P30-1 10)는 그대로 두고 '하나만 더'만 그 예외로 둔다.
   - 사례를 들었는가: `coach_s5.final_lead_kind(순위, 바로 앞 사례의 하위역량, 대상)` — 대상의 `final_rank` 가 1 이상이면 그 하위역량으로 연 사례에서 근거 문장을 들은 것이다(붙인다). 0(근거 문장이 하나도 없음 — 사례를 듣지 못함)에는 붙이지 않는다. 여는 자리에서 사례 원장에 `final_lead` 로 적어 둔다.
   - 문구(스스로 정함): 그 하위역량의 사례가 바로 앞의 사례면 "방금 들려주신 일 말고 다른 때에,", 그보다 앞의 사례면 "앞에서 들려주신 일 말고 다른 때에,". 말투와 무관한 절이라 코치마다 따로 두지 않는다. 나간 절은 guard_log 의 q_lead 에 남는다.
   - 리더가 그 일 말고는 없다고 하면 그대로 마무리: 종전의 길(없다는 답 → 사례 없음으로 닫고 영역을 닫는다 — '하나만 더'에는 다시 묻는 단계가 없다)을 그대로 쓴다. 결정론 판별이 잡지 못하는 "그 일뿐입니다" 꼴은 앞 절이 붙은 '하나만 더'의 답에 한해 `coach_s5.final_only`(40자 안 + only_that)로 없다는 답으로 본다(스스로 정함 — 그 답이 그 하위역량의 약한 근거 한 줄로 적히지 않게).

**확인** 1531 passed / 0 failed / 0 error (+2 skipped, 새 테스트 7 — tests/test_p30_5.py: 붙이는 조건 · 문구 · 나간 문안 · 그 일뿐 답 · 경로 세 갈래[순위 2 · 순위 0 · 스위치 꺼짐]). 꺼진 경로 대조: 스냅샷 79 × 2 다른 것 0, 지시문·입력 7,892 조합 × 2 다른 것 0(P30-4 판과).

**시뮬 2회(1회씩, ②는 ①의 조건표 통과 뒤)** — 조건표 둘 다 미달 0.
| | ① Ella · 사람관리(p305e, 프로필 detail_team_lead_s5_p303) | ② Lucas · 성과관리(p305l, 프로필 detail_team_lead_s5_p29) |
|---|---|---|
| 조건표 | 통과(가정 질문 0 · 되풀이 0 · 깨진 꼴 0 · 한 꼴 최대 3 · 사례 안 다시 쓰기 0%) | 통과(가정 질문 0 · 되풀이 0 · 깨진 꼴 0 · 한 꼴 최대 3 · 사례 안 다시 쓰기 11.1% — 9턴 가운데 1) |
| p50 / p95(영역 안 전체) | 3.2 / 6.6초(30턴) | 3.3 / 5.9초(17턴) |
| 꼬리 질문 | 13 — 닫힌 꼴 4(t16 · t17 · t24 · t33) · 열린 꼴 9 | 9 — 닫힌 꼴 1(t14, 예·아니오) · 열린 꼴 8 |
| '한 것이 없다'로 닫힌 사례 | 동기부여 t27 "…바꾸지 못했습니다" → 두 번째 꼬리 질문 없이 닫음(P30-4 2) | 짧은 사례에는 없음. 깊은 사례 성과지표 관리 t13 · t14 는 더 물음 |
| '하나만 더' | 대상 동기부여(순위 1) · "앞에서 들려주신 일 말고 다른 때에, 지쳐서 의욕이 떨어진 팀원과 다시 동력을 찾으신 적, 최근에 있으셨어요?" → "그 일 말고는 딱히 없습니다. 그 일이 전부입니다." → "알겠어요." + 종료 문구 | 대상 문제해결(순위 2) · "앞에서 들려주신 일 말고 다른 때에, 겉으로 보이는 것과 실제 원인이 달랐던 문제를 풀어 보신 적, 근래에 있습니까?" → 같은 답 → "네, 알겠습니다." + 종료 문구 |
| 계획 답 | t33(인재육성) → "그런 계획을 세우고 계시군요. 그 계획을 세우시기 전에, … 실제로 맡겨 보신 일이 있으세요?" → t34 실제로 한 일 | 없음(프로필에 없음) |
| 평소 방식 답 | t21(코칭 및 피드백) → "평소 그렇게 해 오셨군요. 그 가운데 기억나는 한 번을 들려주시겠어요?" → t22 한 번의 일 | 없음(프로필에 없음) |
| 받는 말(가 공감 · 나 되짚기 · 다 짧은 호응 · 라 바로 질문) | 2 · 10 · 14 · 0 | 0 · 5 · 7 · 1 |
| 공감 문장 | t8 · t26 | 없음 |
| 비용(코치 + 리더) | 0.3929 + 0.0036 = 0.3965 | 0.2795 + 0.0031 = 0.2826 |

시뮬에서 찾은 것은 고치지 않고 §27(P30-5 줄)에 적었다. 산출물: `.fm_work/sim/regression_p305e_*` · `regression_p305l_*` · 집계 `.fm_work/p30/v5/report_e.txt` · `report_l.txt`(도구 sim_report.py).

## §112. P31-1 — 12/21 여섯 코치 실세션 종합: 채점 조사 + 질문 손질 + 시뮬 2회(Olivia 조직관리·자기관리 · Daniel 사람관리) (2026-12-22, 매핑 재현 0.0766 + 칸 판정 재현 8회 0.6459 + 시뮬 0.4692 + 0.4326 = 1.6243 USD / 상한 1.8 · 전체 분석 없음 · push 없음)

**A. 채점 조사(재현 8회 — 채점 코드는 고치지 않았다. 기준 문장 s5-v6 · 게이트 gate-v6 그대로)**
1. Olivia 비전 '사례 미확인'. 원인 = 대화 매핑(Haiku)이 비전으로 연 사례를 변화관리·혁신적 사고의 강한 근거로, 비전은 약한 근거로 보았다 → 판정기에 가는 사례 행의 표지에 비전이 없다 → 판정기가 비전 칸을 비웠다. 같은 영역 대화를 '연 하위역량' 표지로 판정하면 비전 근거 2~3 · 수준 4, 운영과 같은 표지로 판정하면 measured false · 근거 0(재현됨). P30-2 의 '한 번 더 돌림'(`refill_subs`)과 `fill_owner_evidence` 는 매핑 strong(또는 late)일 때만 걸려서 지나갔고, '하나만 더'는 깊은 사례라 `final_rank` 가 고르지 않았다. 매핑 재현으로는 여섯 코치 모두 비전 사례가 비전에 약한 근거였다(Ella 0.4 등). Ella 비전 2.0 은 따로 재현하지 않았다(같은 구조로 본다). 처방은 대화 쪽(B-1 문안 · B-5 대상)으로 했고, 채점 쪽은 제안만 §27 에 적었다.
2. Daniel 신뢰형성 2.0. 운영과 같은 표지로 영역 전체를 다시 판정하면 수준 3 · 근거 3, 게이트(주장 4)는 3+표시 두 표 → 3.5. 운영의 2.0 은 재현되지 않았다. 코드 결함은 찾지 못했다 — 고치지 않았다.
3. Olivia 자원 및 시간관리 2.5. 게이트(주장 4)를 다시 돌리면 4 · 4 → 4.0. 운영의 2.5 는 재현되지 않았다. 고치지 않았다.
4. 팀워크 Lucas 4.5 / Jessica 4.0(재현 없이 읽어서). 같은 행동이고 기준 4.5 문장과 규칙 10 에 둘 다 해당해 4.5 쪽이 기준에 맞다. 다만 '공동 과업 한 건의 협업은 4.0'의 경계에 있다.
5. 자기관리 세 칸의 근거 범위. 게이트·판정기 규칙에 '리더 본인의 상태·행동·습관에 관한 발화만 근거'라는 뜻은 없다. Jessica 자기인식 게이트(주장 4)는 [4.5, 5, 4.5] → 4.5 — 수강생 피드백으로 사전학습 분량을 줄인 과정 개선 절차를 자기 점검의 주기·기록으로 셌다. Daniel(자기점검 메모 · 회의 뒤 팀원에게 속도를 물음)과 구분되지 않는다. 규칙 문구 안은 §27. 적용하면 달라질 칸: 로컬의 5점 척도 저장 리포트 10건 · 자기관리 30칸 가운데 4.0 이상 7칸 중 분명 1(p26/v6/admin_mix.db 회복탄력성 4.5) · 경계 1(sim_real1209_6_p263.db 자기인식 4.5). 12/21 운영 리포트는 로컬에 없다(Jessica 자기인식 4.5 는 달라지고 Daniel 은 그대로일 것으로 본다).

**B. 질문 손질(5점 척도 경로만 — data/competencies.py · services/coach_s5.py · coach_s1.py · coach_v2.py · report_ledger.py · routes/diagnoses.py)**
1. 비전 여는 질문 문안 1 을 "팀이 앞으로 어디로 가야 할지 팀원들에게 직접 이야기하거나 함께 정하신 일, 최근에 있으셨어요?"로(`ANCHOR_QUESTIONS_S5` — 사전은 그대로 두고 5점 척도에서만 바꿔 넣는다. 꺼진 경로는 종전 문안). 리포트 쪽은 `anchor_questions_any` 로 종전 문안의 세션도 알아본다. 비전 사례의 꼬리 질문 줄 `VISION_LINE`(그때 팀이 갈 방향을 무엇이라고 말했는지를 먼저).
2. 유도 질문: 지시문(Q_LINES · _TAIL_FORM)에 넣지 않을 내용과 그 자리에 쓸 꼴을 적고, 그래도 나오면 코드가 고정 물음으로 바꾼다(`lead_question` 다섯 갈래 spread · ongoing · set · change · since → `plain_then` — "그 뒤로 그 일은 어떻게 됐습니까?" / "그 뒤에는 어떻게 하고 계십니까?", 다시 쓰지 않는다 · 기록 lead_swap). 이 일에서 '그 뒤'를 이미 물었으면 닫는다(lead_drop). 그때 리더가 한 일을 확인하는 꼴은 한 영역에서 두 번까지(`yn_tails` · YN_AREA_MAX — 넘으면 한 번 다시 쓴다).
3. 자기관리: `SELF_LINE`(자기인식 · 회복탄력성 — 사례가 업무·과정으로만 흐르면 리더 자신에 대해 알게 된 것 · 본인의 방식에서 바꾼 것을 묻는다).
4. 중심성: `CENTRAL_LINE`(상대의 반응보다 지키려던 기준과 그렇게 판단한 까닭을 먼저, 턴이 남으면 그 뒤 비슷한 요구).
5. '하나만 더': `final_rank` — 여러 턴 물었어도 자기 사례가 강한 근거가 아니면 고른다(강한 근거면 종전대로 고르지 않는다). 앞 절은 문안에 '최근에 · 근래에'가 있으면 "방금/앞에서 들려주신 일 말고,"만(`FINAL_LEADS_SHORT`). 답을 받는 말은 "말씀 잘 들었습니다/들었어요" 한 가지(모델을 부르지 않는다).
6. 공감: 같은 표현은 세션에서 한 번(`emp_keys` — 맺는 풀이말과 '-고'로 이은 앞 풀이말. 입력에 앞 영역의 공감 문장을 주고, 그래도 같으면 그 문장을 빼고 짧은 호응). 짐작으로 말한 어려움('…있을 것 같아')에는 어려움 표시를 붙이지 않는다(`_HARD_GUESS_RE` — 맺는 말 앞 20자까지만 지운다).
7. 작은 것: 접속어로 시작한 기대 받는 말은 버린다 · 해요체 코치의 합쇼체 받는 말은 해요체로(`polite_recv`) · 팀원이 한 일에 '-시-'를 붙이지 않는다(HON_LINE, 지시문만) · 끊긴 '그것도 기억이'를 기억나지 않는다는 답으로 본다(`forgot_cut`) · 잡담의 받는 말은 첫 문장만(`rapport_one`).

**C. 확인** 1540 passed / 0 failed / 0 error (+2 skipped, 새 테스트 9 — tests/test_p31_1.py, 기존 단언 8곳은 바뀐 동작에 맞춰 고침). 꺼진 경로 대조: 스냅샷 79 × 2 다른 것 0, 지시문·입력 7,892 조합 × 2 다른 것 0(P30-5 판과).
- 여섯 전문에 흘린 전후(호출 없음, `.fm_work/p31/v1/c_before_after.md` · 도구 cflow.py): 사례 안 코치 턴 286 가운데 유도 꼴 40(Lucas 6 · Ella 5 · Jessica 6 · Olivia 8 · Daniel 8 · Michael 7 — 사람관리 22) · 확인 꼴 3 · 방향 없는 꼴 243. 40건 모두 고정 물음으로 바뀐다(닫히는 것 0, 확인 꼴 두 번 넘김 0). '하나만 더'는 매핑 재현 기준으로 여섯 코치의 조직관리가 모두 비전을 고른다(Jessica 는 변화관리와 같은 순위라 변화관리). 공감 문장 15 가운데 같은 표현이라 빠지는 것 3(Olivia 2 · Michael 1), 짐작 꼴이라 표시가 꺼지는 답 1(Olivia).
- 시뮬 ① p311o Olivia 조직관리·자기관리(리더 detail_team_lead_s5_p28): 통과, 리더 턴 24, p95 7.8초, 0.4692 USD. 새 비전 문안이 나갔고 첫 꼬리 질문이 "팀이 앞으로 어디에 힘을 둘지 리더님은 어떻게 말씀하셨어요?"였다. 비전 사례는 매핑에서 비전의 강한 근거로 잡혔다. 유도 꼴 한 번이 고정 물음으로 바뀌었다(t10). '하나만 더'는 두 영역 모두 묻지 않았다(모두 강한 근거).
- 시뮬 ② p311d Daniel 사람관리(리더 detail_team_lead_s5_p303): 통과, 리더 턴 29, p95 6.6초, 0.4326 USD. 그대로 나간 유도 꼴 0, 고정 물음으로 바뀐 것 1(t17), 확인 꼴 0. '하나만 더'는 동기부여 — "앞에서 들려주신 일 말고, …" · 받는 말 "말씀 잘 들었습니다."
- 리더 역(스스로 정함): ①은 비전 여는 질문에 사례를 답하는 _p28(_p29 계보는 비전에 세 번 없다고 답한다), ②는 지난 사람관리 시뮬과 같은 _p303.

시뮬에서 찾은 것은 고치지 않고 §27(P31-1 줄)에 적었다. 산출물: `.fm_work/sim/regression_p311o_*` · `regression_p311d_*` · 집계 `.fm_work/p31/v1/simrep_o.md` · `simrep_d.md`(도구 simrep.py) · 재현 `.fm_work/p31/v1/{m,j,g}_*.out`.

## §113. P31-2 — push(78332be · a0214d2) + 채점 세 가지 + 대화 손질 셋 + 판정 흔들림 측정 준비 (2026-12-22~23, 5점 척도 경로만 · 커밋만 · push 없음)

**A. push** 78332be → a0214d2 를 `tools/push_approved.sh` 로 push(12/22 09:34 KST, 9c09cc7..a0214d2). 운영 루트 commit = a0214d2 확인(09:36). 비전 문안 1 은 P31-1 의 안으로 확정.

**B. 채점(사용자 확정 셋 — 기준 문장 s5-v7 · 게이트 gate-v7. 기준 문장 자체는 그대로, 버전만 올려 분석 캐시 열쇠가 갈린다)**
1. (가) 사례 표지: 판정기에 가는 `[수집된 핵심 사건]` 의 `하위역량=` 표지 맨 앞에 그 사례를 연 하위역량을 넣는다(`case_match.owner_label` · `reports._build_chapter_transcripts`). 대화 쪽 사례 행 기록은 그대로 두고 분석 입력을 조립할 때 넣는다 — 이미 저장된 세션을 다시 분석해도 듣는다.
2. (나) 근거 후보: `fill_owner_evidence(..., weak_ok=True)` — 매핑이 약하거나 그 하위역량을 짚지 않았어도, 그 하위역량으로 연 자기 사례가 있으면 판정기가 비운 칸을 그 사례의 답 문장(15자 이상 · 일반론 꼴 아님, 3개까지)으로 채워 게이트에 보낸다. 주장 수준은 같은 사례로 다른 하위역량에 준 최고 수준(없으면 2), 수준은 종전대로 게이트가 정한다(올리지 못한다). 채운 칸은 `owner_filled` 로 표시돼 '한 번 더 돌림'(`refill_subs`)의 대상도 같은 기준이 된다.
3. 자기관리 규칙: 게이트 규칙 12 에 "자기관리 세 하위역량의 Lv.4 이상은 근거 사례에 리더 본인을 돌아보거나 본인의 방식을 점검한 주기·기록이 있을 때만 준다. 업무·과정·지표를 점검하는 절차(주간 점검 회의, 관리표, 수강생 설문)는 여기에 해당하지 않는다."를 넣고, 기준 문서(`docs/criteria_5scale_2026-12.md` — `tools/make_scale5_doc.py`)의 자기관리 풀이에 같은 문장을 넣었다.
4. 확인(호출 없이 셀 수 있는 것): 저장된 5점 척도 리포트 10건 가운데 대화 자료가 함께 있는 7건 · 182칸 · 사례 198 — '사례 미확인' 7칸은 모두 리더가 '없다'고 답해 사례 행이 없는 칸이라 **1·2 로 풀릴 칸 0**. 낮은 팀장 시뮬(p2613l)의 미확인 4칸(혁신적 사고 · 동기부여 · 인재육성 · 업무 개선)도 같은 까닭으로 **새로 근거 후보가 되는 칸 0**(일반론뿐인 답이 올라가는 일 없음). 3 으로 달라질 칸: 자기관리 30칸 가운데 4.0 이상 7칸 중 분명 1 · 경계 1(P31-1 집계 그대로). 집계 `.fm_work/p31/v2/count_b.md`(도구 count_b.py).
   칸 판정 재현(Olivia 비전 · Ella 비전 · Jessica 자기인식 · Jessica 회복탄력성)은 1회째가 Anthropic API 크레딧 소진(HTTP 400, 과금 없음)으로 실패해 **0회 실행**. 지시 없이 다시 돌리지 않았다.

**C. 대화 손질(coach_s5.py — 저장 출력에 흘려 확인, 호출 없음)**
5. 유도 꼴 → 고정 물음: 고를 문안이 그 영역에서 이미 나갔으면 바꾸지 않고 그 꼬리 질문을 건너뛰어 사례를 닫는다(`then_spent` · 기록 lead_drop|spent). 방금 답이 '기억나지 않는다 · 따로 한 것이 없다'면 고정 물음을 붙이지 않고 닫는다(`nothing_said` · lead_drop|none).
6. 회복탄력성 사례의 둘째 꼬리 질문은 리더 자신 쪽(`RESIL_SECOND_LINE` 지시 줄 + 모델이 그쪽으로 묻지 않으면 `SELF_SECOND` 고정 문안 — "그 일을 겪으면서 리더님 자신은 무엇으로 다시 추스르셨습니까?" / "그 뒤 본인의 방식에서 무엇을 바꾸셨습니까?"). 중심성은 짧은 사례여도 꼬리 질문이 지키려던 기준과 그렇게 판단한 까닭(`CENTRAL_SHORT_LINE` + `CENTRAL_TAIL` 세 갈래 — 리더가 이미 말한 쪽은 묻지 않고, 둘 다 말했으면 바꾸지 않는다). 기록 sub_swap.
7. 1인칭: 지시문 한 줄(RECV_LINES) + `no_first_person`(제가 한 → 리더님이 하신, 저희 팀 → 리더님 팀 … 다시 쓰지 않고 낱말만. '제때 · 제 몫' · 코치 자신의 '제가 여쭤…'는 그대로). 기록 first_person.
- 전후(`.fm_work/p31/v2/c_before_after.md` · 도구 creplay.py): p311o Olivia 원출력 19건 가운데 달라진 4(비전 t10 "네, 알겠어요. 그 뒤에는 어떻게 하고 계세요?" → 닫음 · 자기인식 t10 1인칭 · 회복탄력성 t14 → "…리더님 자신은 무엇으로 다시 추스르셨어요?" · 중심성 t17 → "그때 그 기준을 지켜야 한다고 판단하신 까닭은 무엇이었어요?"), p311d Daniel 15건은 전후 같음. 12/21 여섯 전문: 유도 꼴 40건이 전에는 모두 고정 물음 → 뒤에는 고정 물음 28 · 닫음 10(같은 문안 두 번째), 회복탄력성 둘째 질문 바꿈 4 · 중심성 바꿈 2. Jessica 사람관리의 두 문안 3·3번 → 1·1번.

**D. 판정 흔들림 측정 — 준비만(분석 0회)** 12/21 Daniel 재구성 세션(사례 27)에 매핑을 한 번 고정해 적은 바탕을 만들고 세 벌로 복사했다(`.fm_work/p31/v2/base_d1221.db` → `sim_d1221r{1,2,3}_4.db` · 도구 fix_mapping.py, 호출 없음). 전문에는 운영의 매핑 값이 없어 P31-1 의 매핑 재현(Haiku)을 운영 코드와 같은 길(`bei_engine.close_episode` · 사례 행의 강한/약한 근거)로 적었다 — 운영의 매핑과 같다는 보장은 없다. 분석은 매핑을 다시 돌리지 않으므로(사례 행과 원장을 읽기만 한다) 세 회의 입력은 같다. 결과표 도구 d_table.py. 분석 3회는 크레딧이 채워지고 지시가 있을 때 1회씩.

**E. 확인** 1548 passed / 0 failed / 0 error (+2 skipped, 새 테스트 8 — tests/test_p31_2.py, 기존 단언은 버전 두 곳과 '늦은 답이 아니면 채우지 않는다' 한 곳을 새 기준으로 고침). 꺼진 경로 대조: 스냅샷 79 × 2 다른 것 0, 지시문·입력 7,892 조합 × 2 다른 것 0(P30-5 판과). 실제 LLM 비용 0 USD / 상한 7.5. push 전에 남은 것: 대화 쪽을 고쳤으므로 2코치 회귀 점검(해요체 + 합쇼체), 채점 쪽은 B-4 재현과 D 의 분석.

**F. 이어서(2026-12-23 — 크레딧 충전 뒤 재개. 재현 6회 0.4015 + 전체 분석 3회 6.4805 = 6.8820 USD / 상한 7.5 · 코드 수정 없음)** 판정: B-3 의 중심성 풀이 한 줄은 그대로 둔다.
- B-4 재현(한 칸 한정 판정 · 운영과 같은 매핑 표지 + B-1): Olivia 비전 — 판정기 근거 3 · 수준 4 → 게이트 [4, 3, 4] → **4.0**(운영 '사례 미확인'). Ella 12/21 비전 — 근거 3 · 수준 4 → 게이트 [4, 4] → **4.0**(운영 2.0). 두 칸 모두 판정기가 스스로 근거를 골라 B-2 채움은 걸리지 않았다(B-1 표지만으로 풀렸다). Jessica 자기인식 — 게이트(주장 4) [3, 3.5, 3.5] → **3.5**(P31-1 재현 4.5. 사유: 관리표 코멘트 칸 · 주간 회의는 과정·지표를 점검하는 절차라 Lv.4 근거가 아님). Jessica 회복탄력성 — 게이트(주장 4) [3, 3] → **3.0**(같은 사유, 표시도 없음). 산출물 `.fm_work/p31/v2/r{1..6}_*.out`.
- D 판정 흔들림(12/21 Daniel · 매핑 고정 · 캐시 끔 · 같은 입력 3회 — `.fm_work/p31/v2/d_table.md`): 26칸 가운데 세 회가 모두 같은 칸 **23** / 0.5 차이 **3** / 1.0 이상 **0**. 종합 3.7 · 3.7 · 3.7(운영 3.7). 영역: 조직 4.0 · 4.0 · 4.0(운영 4.0) / 성과 3.8 · 3.9 · 3.9(3.8) / 사람 3.3 · 3.3 · 3.3(3.3) / 일 3.8 · 3.9 · 3.9(3.9) / 자기 3.5 · 3.5 · 3.5(3.5). 세 회 모두 26칸 측정 · 자기 사례 채움 0.
  - 0.5 갈린 칸: 성과평가 및 피드백 3.0 · 3.5 · 3.5(주장 수준은 셋 다 3 — 판정기가 고른 근거 문장이 조금씩 달라 게이트의 3+ 표시가 붙고 떨어짐) / 권한위임 3.0 · 3.5 · 3.0(주장 4 는 같음 — 근거가 두 팀원이면 3, 한 팀원 2문장이면 3+) / 업무계획 및 조직력 3.5 · 4.0 · 4.0(판정기의 주장 수준이 3/4 로 갈림 — 1회째는 두 실행 모두 3 을 주장해 게이트가 올리지 못함).
  - 한 리포트 안에서 게이트의 두 표는 거의 늘 같다(같은 근거 · 같은 주장이면 같은 답). 리포트 사이의 차이는 판정기 쪽(근거 문장 선택 · 주장 수준)에서 나온다 — 게이트 표를 늘려서는 줄지 않는다.
  - 신뢰형성은 세 회 모두 2.0(운영 2.0) — 판정기 주장 3, 게이트는 '투명한 소통(Lv.2). 상대의 기대를 묻고 맞춘 행동이 없어 Lv.3 아님'으로 여섯 번 모두 같은 답. P31-1 의 '재현되지 않음(3.5) · 게이트 표가 실행마다 갈린 것으로 본다'는 추정은 맞지 않았다 — 그때는 근거 문장을 손으로 골라 주장 4 로 게이트만 돌렸다. 2.0 은 흔들림이 아니라 지금 기준 문장의 한결같은 판정이다.
  - Daniel 자기인식은 세 회 모두 4.5(새 규칙에 깎이지 않음 — '조급해지는 순간이 올 때마다 메모해 둔 자기점검 기준'이 본인을 점검한 주기·기록). 다만 2 · 3회째는 판정기 실행 하나가 5 를 주장해 게이트가 5 를 주었다(가운데값으로 4.5) — 4.5/5.0 사이에 잠긴 흔들림이 있다.
  - 회당 비용·시간: 2.4515 USD · 310초 / 1.9581 · 280초 / 2.0709 · 311초(호출 40 · 37 · 45). 1회째가 비싼 것은 지시문 캐시를 처음 쓰는 값이라서다(운영의 리포트 한 건은 1회째에 가깝다).
  - 매핑: 전문에 운영의 매핑 값이 없어 P31-1 의 매핑 재현(Haiku)을 고정해 썼다. 매핑까지 다시 도는 경우는 재지 않았다(대화 중 매핑은 Haiku 한 번 — 다시 돌면 사례 표지와 '하나만 더' 대상이 달라질 수 있고, B-1 뒤로는 연 하위역량이 늘 표지에 있어 '칸이 통째로 비는' 차이는 막힌다).
- 줄이는 방법(제안만 — 구현하지 않음): ① 지금대로 둔다(추가 0 — 종합 흔들림 0, 영역 ±0.1, 칸 0.5 가 3/26). ② 판정기 영역 전체 실행을 2 → 3회로 늘리고 칸별 가운데값(판정 5호출 + 게이트 10여 호출 — 리포트 한 건당 약 +0.8~1.0 USD · +40% 안팎, 병렬이라 시간은 거의 그대로). 주장 수준 갈림과 표시 갈림을 함께 줄인다. ③ 두 실행의 주장 수준이 같아도 게이트가 표시(+0.5)를 붙인 칸 · 주장이 게이트에서 깎인 칸만 한 칸 한정 판정을 한 번 더(칸당 약 0.10~0.18 USD — Daniel 리포트라면 열 칸 안팎, 약 +1.0~1.8 USD 로 ②보다 싸지 않다). ④ 판정기에 근거 문장을 '사례의 답 문장 전부에서 해당하는 것 모두'로 고르게 해 근거 선택의 흔들림을 줄인다(추가 비용 0 — 지시문 수정이라 다시 재야 한다).

## §114. P31-3 — 신뢰형성 꼬리 질문 + push 전 시뮬 1회(Olivia 사람관리·자기관리) (2026-12-23, 시뮬 0.6323 USD / 상한 0.8 · 분석 없음 · 커밋만 · push 없음)

**판정(사용자)** 판정 흔들림은 지금대로(①). ④는 §27 후보로만. Daniel 신뢰형성 2.0 은 기준대로 — 기준 그대로. 낮은·높은 프로필 재분석 없음. 분석 감시선 3.0 은 받아들임.

**1. 신뢰형성 사례의 꼬리 질문(coach_s5.py — 5점 척도 경로만)**
- 리더가 일을 들려줬는데 '상대에게 무엇이 필요한지 알게 된 경위'가 답에 없고 이 일에서 아직 묻지 않았으면(`trust_due`) 한 번 묻는다. 지시 줄 `TRUST_LINE`(그 턴에만 붙는다) + 모델의 질문이 그쪽이 아니면 정해 둔 물음 `TRUST_TAIL`("그때 그 팀원에게 무엇이 필요하다고 보셨고, 그것을 어떻게 아셨습니까?" / "…아셨어요?" — 리더의 답에 팀원이 나오지 않으면 '그분')로 바꾼다(기록 sub_swap trust1). 모델의 질문을 갈아 끼우는 것이라 사례당 꼬리 질문 수는 늘지 않는다.
- 묻지 않는 때: 리더가 이미 말했을 때(한 답 안에 상대의 바람·어려움 + 알게 된 경위) · 없다는 답 · 계획뿐인 답 · 모델이 상황을 묻거나(ask '상황') 한 번의 일을 청하는 턴 · '그 뒤'를 물은 다음 · 앞의 일을 다시 꺼낸 턴. 상황을 먼저 물은 일에서는 그다음 꼬리 질문에서 묻는다.
- 모델의 질문을 그대로 두는 때: '어떻게 아셨는지'까지 방향 없는 꼴로 물었을 때만. 물어봤는지를 확인하는 꼴 · 뒤 절이 떨어진 꼴은 정해 둔 물음으로.
- 함께 고친 것(스스로 정함): 모델이 상황을 묻는 턴(ask '상황')은 회복탄력성 · 중심성의 정해 둔 물음(P31-2 C-6)으로도 바꾸지 않는다 — 저장 출력 재생에서 '없다'는 답 뒤에 다시 여쭙는 턴이 정해 둔 물음으로 바뀌는 것을 보고 막았다(p311d 신뢰형성 t14).
- 확인: 1549 passed / 0 failed / 0 error (+2 skipped, 새 테스트 1 — tests/test_p31_2.py). 꺼진 경로 대조 스냅샷 79 × 2 · 지시문·입력 7,892 조합 × 2 다른 것 0. 저장 출력 재생(`.fm_work/p31/v3/c_before_after_p313.md`): 12/21 여섯 전문의 신뢰형성 사례 여섯 가운데 새 물음으로 바뀌는 것 3(Lucas t13 · Olivia t13 — 한 번의 일을 들은 다음 턴 · Daniel t13), 이미 말한 것으로 보아 그대로인 것 3(Ella · Jessica · Michael). p311d 의 '없다' 뒤 다시 여쭙는 턴은 그대로.

**2. 시뮬 p313o — Olivia × 사람관리 · 자기관리(리더 detail_team_lead_s5_p303 — 자기관리의 답은 p311o 의 _p28 과 같다. 두 프로필은 비전 · 코칭 · 인재육성의 여는 답만 다르다)** 통과 · 리더 턴 42(사람 28 · 자기 14) · p50 3.6 / p95 6.1초 · 0이어야 하는 것 없음 · 다시 쓴 턴 0/20 · 0.6323 USD(코치 0.6263 + 리더 0.0060).
- 신뢰형성: 두 번 없다고 한 뒤 세 번째 물음에 사례("바라는 것이 무엇인지를 물었더니 …") → 경위를 이미 말해 **새 물음은 나가지 않았다**. 꼬리 질문 t14 "그 팀원이 그 말을 부탁했을 때, 리더님은 그 자리에서 뭐라고 답하셨어요?" · t15 "그 약속을 한 뒤로 … 실제로 어떻게 하고 계세요?"
- 회복탄력성: 둘째 꼬리 질문 t15 가 "주 하루씩 사 주로 바꿔서 다시 연 그 과정은 그 뒤로 어떻게 이어지고 있어요?" → "그 일을 겪으면서 리더님 자신은 무엇으로 다시 추스르셨어요?"로 바뀜(답: 퇴근길에 한 시간씩 걷기). t16 은 유도 꼴 → "그 뒤에는 어떻게 하고 계세요?".
- 중심성: t18 "그 기준대로 가자고 하셨을 때 팀원들에게는 어떻게 말씀하셨어요?" → "그때 그 기준을 지켜야 한다고 판단하신 까닭은 무엇이었어요?"(답: 한 번 건너뛰면 다음에도 급하다는 이유가 생긴다).
- 걸러진 유도 꼴 1(자기관리 t16) · 닫힌 사례(lead_drop) 0 · 확인 꼴 0 · 1인칭 바꿈 0. '하나만 더': 사람관리 동기부여(앞 절 "앞에서 들려주신 일 말고,") · 자기관리 중심성("방금 들려주신 일 말고,") — 둘 다 '없다', 받는 말 "말씀 잘 들었어요." 공감 문장 3(사람관리 t8 · t24, 자기관리 t9 — 같은 표현 없음).
- 산출물: `.fm_work/sim/regression_p313o_*`(전문 regression_p313o_transcript_olivia.md) · 집계 `.fm_work/p31/v3/simrep_o.md`(도구 simrep3.py). 시뮬에서 찾은 것은 고치지 않고 §27(P31-3 줄)에 적었다.

## §115. P31-4 — push(463225c 까지 다섯) + '하나만 더'의 대상·문안 손질 (2026-12-23, LLM 호출 없음 · 비용 0 · B 는 커밋만 · push 없음)

**A. push** dc46510 → d004eb2 → 5cd8ffa → 732ba11 → 463225c 를 `tools/push_approved.sh` 로 올렸다(대조 일치 5건 · a0214d2..463225c · 12/23 12:30 KST). 운영 루트 응답 commit = 463225c(12:34:51 KST). 합쇼체 코치 시뮬은 사용자 판단으로 생략했다.

**B. '하나만 더'의 대상·문안(5점 척도 경로만 — 0fe7a61)**
- 대상: 그 영역의 마지막 사례('하나만 더'가 아닌 것)로 연 하위역량은 고르지 않는다(`final_rank` 의 row["last"] → None. `_final_row(sub, spent, last_sub)` 가 표시한다). 남는 대상이 없으면 종전대로 묻지 않고 넘어간다(final_ask_skip none_shallow).
- 문안: '어떻게 행동하셨나요 · 어떻게 하십니까' 꼴로 끝나는 문안은 '하나만 더'에 쓰지 않는다(`final_row_ok` — 사전 문안 원문으로 본다). `_final_anchor` 가 쓰지 않은 문안을 고를 때 거르고, 남는 문안이 없으면 그 하위역량은 건너뛴다. 여는 질문 · 다시 묻는 문안으로는 종전대로 쓴다.
- 문안 조사(`.fm_work/p31/v4/rows_scan.md`): 문안 61개 가운데 그 꼴은 **중심성 문안 2 하나**("최근에 주변이 다 흔들리는데 내 원칙을 지키려고 할 때 어떻게 행동하셨나요?" — '어떻게'가 들어간 문안도 이것뿐). 참고로 조건 꼴("…하신 적이 … 있었다면 어떤 일이었…")이 넷 — 지난 일을 묻는 꼴이라 대상이 아니다.
- 저장 출력 확인(`.fm_work/p31/v4/fin_before_after.md` · 도구 fin_ba.py — 같은 대화에 전 = 463225c 의 기준, 후 = P31-4 의 기준을 흘림. 실세션의 강한 근거 여부는 P31-1 의 매핑 재현 m_*.out):
  - p313o: 자기관리 중심성(순위 3) → **묻지 않음**. 사람관리 동기부여(순위 1)는 그대로(마지막 사례는 인재육성).
  - 12/21 여섯 전문 30영역: 묻는 영역 16 → 14, 달라진 영역 3 — Ella 일관리 디지털 활용 능력(3) → 묻지 않음 · Michael 사람관리 인재육성(3) → 묻지 않음 · Daniel 사람관리 인재육성(1) → 의사소통(3) "앞에서 들려주신 일 말고, 나쁜 소식을 팀에 직접 전하셔야 했던 적이 최근에 있으셨는지 말씀해 주시겠습니까?". 나머지 27영역은 대상 · 문안이 같다. 중심성 문안 2 가 걸러져 달라진 영역은 없다(여섯 전문의 자기관리에서 중심성이 대상이 된 적이 없다).
- 확인: 1552 passed / 0 failed / 0 error (+2 skipped, 새 테스트 3 — tests/test_p31_4.py). 꺼진 경로 대조 스냅샷 79 × 2 · 지시문·입력 7,892 조합 × 2 다른 것 0(기준 `.fm_work/p30/v5/`, 출력 `.fm_work/p31/v4/`).
- 스스로 정한 것: '마지막 사례'는 닫힌 꼴(없다 · 계획 · 깊은 사례)과 무관하게 그 영역에서 '하나만 더' 앞에 마지막으로 연 사례다 / 문안은 끝 꼴로 판별한다(낱말 목록을 늘리지 않았다) / 5점 척도 갈래에서만 바꿨다.
