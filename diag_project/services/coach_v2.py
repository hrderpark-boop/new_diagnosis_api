"""(2026-11-23 P16-1) 코치 턴 새 방식 — 사례 안 코치 턴을 '호출 하나'로 만든다. 환경 변수 FM_COACH_V2=1 일 때만 쓴다(기본은 종전 경로).

11/23 운영(55415bc) Lucas 일관리·자기관리 실세션: 메아리는 사라졌지만 답에 대한 반응이 없고, 사실 하나만 묻는 좁은 질문이 많고,
수준을 가르는 것(결과의 크기, 팀의 방식으로 남았는지)을 묻지 않았다. P16-0 가림 비교(12개 지점)에서 사용자는 실제 코치 턴을 한 번도 고르지 않고
새 방식(Haiku 6 · Sonnet 3)을 골랐다 — 규칙을 더 얹지 않고 질문을 만드는 방식을 바꾼다.

새 경로에서 쓰지 않는 것: 첫 꼬리 전용 호출 · 본 호출의 꼬리 질문 · 구체화 질문 · 대체 문장 · 꼬리 질문의 겉모양 검사(어절 수·리더 낱말·옮긴 부분 길이·청하는 꼴 변환).
그대로 두는 것: 슬롯 판정 · 예산 · 사례를 열고 닫는 상태 기계 · 누설 검사 · 말투 검사 · 여는 질문 사전 · 라포·영역 정의·영역 요약 · 같은 답 반복 처리.

  mid   사례 중간 턴 — 질문 하나(P16-2 판정부터 반응 문장은 쓰지 않는다). 더 물을 것이 없으면 모델이 닫기를 제안할 수 있다(can_close 인 턴에만).
  wrap  사례 마무리 턴 — 상태 기계가 사례를 닫으려 할 때(또는 이번 질문이 그 사례의 마지막 질문일 때) 닫기 전에 한 번.
        세 토막: 이해한 바를 한 문장으로 확인 → 마지막 보충 확인임을 알리는 짧은 말 → 확인 안 된 것 하나를 짧게 묻는 질문. 물을 것이 없으면 첫 토막만(질문 없음 → 호출자가 바로 닫는다).

(2026-11-24 P16-1 판정) p16v2 시뮬: 되풀이형 반응이 연달아 나오고 첫 어절 '리더님' 11/20 · 끝맺음 '수 있을까요' 11/20 · 마무리 턴 4~5문장 —
  11/18 에 지적된 메아리와 같은 인상. 반응을 붙일지는 코드가 정하고(붙인 반응이 직전 답과 내용 낱말 셋 이상 겹치면 그 문장만 지운다),
  문장 머리 호칭은 코드로 떼고, 값 매기는 말이 든 문장은 지우고, 질문은 하나만 남긴다. 허락을 구하는 끝맺음·둘 중 고르기·예아니오·직전 코치 턴과 같은
  끝 두 어절은 한 번 다시 쓴다(다시 쓰기는 호출 오류·확인 탈락과 합쳐 턴당 한 번). 마무리 턴은 '아직 듣지 못한' 뜻의 말을 누설로 보지 않는다.

(2026-11-24 P16-1b 판정) 사용자가 p16v2 와 p16v2b 의 같은 사례를 나란히 읽고 정했다 — 사례 중간은 두 버전의 사이, 마무리 턴은 p16v2b 길이로 하되
  끝 질문이 계속 이어지는 열린 질문처럼 들리지 않게 '확인되지 않은 부분의 보충 질문'으로. 반응은 그 사례에서 나간 중간 턴 순번으로 두 턴에 한 번(첫 꼬리 질문 턴부터),
  열두 어절 이하 한 문장이고 리더의 낱말을 일부 써도 된다(직전 답과 내용 낱말 다섯 이상 겹치거나 열두 어절을 넘을 때만 지운다). 끝 두 어절은 앞의 두 코치 턴과 견준다.
  마무리 턴은 예아니오·고르기 다시 쓰기 대상이 아니다(확인 질문). 마무리 턴의 누설 검사는 '하나만 더 확인' 뜻의 말과 간추린 문장 속 보통 낱말 '없음'을 봐준다(사전은 그대로).

(2026-11-24 P16-1c 판정) 사용자가 p16v2c 전문 전체를 읽고 네 가지를 짚었다 — ① 한 턴 한 물음: 문장이 하나여도 물음이 둘이면 다시 쓴다(two_asks)
  ② 이 영역에서 이미 나간 반응과 내용 낱말 둘 이상 겹치는 반응은 지운다 ③ 마무리 턴을 코드로도 확인한다 — 세 토막 밖의 문장은 지우고, 확인 질문이 열다섯 어절을 넘거나
  물음이 둘이거나 청하는 말·궁금하다는 말로 끝나면 한 번 다시 쓴다 ④ 팀의 방식이 됐는지·팀 밖으로 이어졌는지는 그 사례의 세 번째 중간 턴부터만 고를 수 있다.

(2026-11-24 P16-1d 판정) 6코치 회귀 p16v2d: 흐름은 양호, 마무리 턴의 반복만 고친다 — ① 마무리 턴의 둘째 토막(하나만 더 확인한다는 말)은 모델이 쓰지 않고
  코드가 고정 문구(WRAP_NOTICES)에서 고른다(영역 안에서 안 쓴 것부터). 모델은 첫째 토막(이해 확인)과 확인 질문만 쓴다. 질문이 없으면 둘째 토막도 붙이지 않는다
  ② 팀 밖으로 이어졌는지를 묻는 마무리 질문은 리더가 남에게 옮길 수 있는 것(기준·절차·양식·도구)을 만들었다고 말한 때에만, 영역당 두 번까지(BEYOND_MAX — 코드가 센다)
  ③ 묻는 꼴이 아닌 끝('궁금해요', '여쭤볼게요')에 붙은 물음표는 마침표로, 마무리 턴의 확인 질문이 그런 말로 끝나면 다시 쓴다
  ④ 사례 중간 턴의 반응 문장이 누설 검사에 걸리면 턴 전체가 아니라 그 문장만 지운다 ⑤ 값 매기는 말에 '눈에 띄' 추가.

(2026-11-24 P16-1e 판정) 2코치 p16v2e: 마무리 턴 반복은 해결. 마지막 다듬기 네 가지 — ① 마무리 질문의 대상은 코드가 정해 넘긴다(wrap_target):
  결과 칸이 안 찼으면 결과 · 결과가 찼고 이 영역의 팀 밖 질문이 두 번 미만이면 팀 밖(옮길 것이 없으면 팀의 방식을 물어도 된다) · 두 번을 채웠으면 팀의 방식
  ② 이해 확인이 두 문장이면 둘 다 남기고, 세 문장 이상이면 '이해'가 든 문장과 그 앞 문장만. 문장 머리의 '이번 사례에서/이 사례에서'는 뗀다
  ③ 확인 질문이 '-는지 + 청하는 말·알리는 말'로 끝나면 직접 묻는 꼴로 바꾼다(turn_checks.request_to_direct — to_direct)
  ④ 두 물음 판별이 '확인하고 싶습니다'의 '확인하고'를 이음 어미로 잡던 오류를 고쳤다(보조 용언 앞의 '-고'는 잇는 말이 아니다).

(2026-11-25 P16-2) 11/25 운영(1390071, FM_COACH_V2=1) Lucas 조직관리 실세션 — 사용자 판정: 변화가 체감되지 않는다 · 앵무새처럼 똑같이 되풀이한다 ·
  마무리 이해 확인이 지나치게 길고 나열식이다. 사례 중간 턴 10개 가운데 9개가 질문이 아닌 말(답을 옮긴 반응·앞 절)로 시작했고, 팀 밖 물음이 한 사례에 2~4번 나갔다.
  ① 되받기 제거 — 반응은 리더가 쓰지 않은 말로 여덟 어절 이하(직전 답과 내용 낱말 셋 이상 겹치면 지운다 — P16-1b 에서 다섯으로 늦췄던 것을 되돌렸다),
     들은 말을 전하는 꼴('-다고 들었다/하셨다')은 반응으로도 질문 앞 절로도 쓰지 않는다. 질문 안에서 리더 답을 옮긴 부분은 여섯 어절 이하
     (turn_checks.borrowed_run — P15b 기준). 넘으면 한 번 다시 쓰고, 그래도 넘으면 앞 절을 뗀다
  ② 같은 것을 두 번 묻지 않는다 — 팀의 방식이 됐는지·팀 밖으로 이어졌는지는 사례당 한 번씩(중간 턴과 마무리 턴을 합쳐, 낱말 기준 — asked_kinds).
     중간 턴에서 물었으면 마무리 대상에서 빠진다. 물을 것이 남지 않으면 마무리 턴을 내지 않는다(호출자가 넘김말로 다음 주제로 간다)
  ③ 마무리 턴의 이해 확인은 한 문장 · 스무 어절 이하 · 쉼표나 이음 어미로 세 토막 이상 잇지 않는다. 한 번 다시 쓰고, 그래도 길면 이해 확인을 빼고
     [고정 알림 문구 + 확인 질문]만 낸다. 두 문장 허용(P16-1e)은 철회했다
  ④ 영역 정의 답의 받는 말은 리더 문장을 옮기지 않는 한마디 요지로(열다섯 어절 이하 — render_align_gist). 라포의 받는 말 쪽은 routes/diagnoses.py.

(2026-11-25 P16-2 판정) 0단계: P16-0 새 방식을 실세션의 같은 자리에서 그대로 돌려도 답을 되받으며 시작했다 — 되받기는 '반응 한 문장 + 질문' 방식에서 나온다.
  규칙을 더 얹지 않고 걷어낸다 — ① 사례 중간 턴 입력에서 '아직 덜 들은 것'(칸 이름) 줄을 뺀다(질문이 칸 순서로 끌려갔다 — 중간 턴 10개 중 4개가 기준을 물었다)
  ② 사례 중간 턴은 질문만 — 반응 문장과 반응을 붙이는 순번 로직을 없앴다. 평서문이 나오면 지운다 ③ 질문 앞 절 — 직전 답과 내용 낱말 둘 이상 겹치는 앞 절이 있으면
  한 번 다시 쓰고, 남으면 뗀다(리더 답에서 가져오는 것은 명사구 하나, 네 어절 이하) ④ 닫기를 모델이 제안할 수 있다 — 더 물을 것이 없으면 '[닫음]'.
  그 사례의 꼬리 답이 둘 이상이고 행동 칸이 찼을 때만 지시문에 그 길을 열어 준다(can_close — 받아들이는 것은 호출자의 상태 기계. 영역 예산·사례 최대 턴은 그대로)
  ⑤ 사례 중간 턴의 다시 쓰기 사유는 허락을 구하는 끝·질문 문장이 둘(그리고 ③의 앞 절·이미 물은 것을 다시 물음)만 남긴다. 한 문장 안의 두 물음·같은 끝맺음·
  청하는 끝·고르기·예아니오는 다시 쓰지 않는다(질문을 좁히고 지연을 늘렸다). 마무리 턴의 다시 쓰기는 그대로.

입력: 영역 정의 · 하위역량 · 수준 서술과 수준을 가르는 조건(게이트 규칙 6·9) · 이 사례의 대화 전체 · 이 영역에서 코치가 이미 한 말 · 코치 말투 · 아직 덜 찬 칸.
지시는 원칙만 적는다(예시 문장 없음). 출력 확인은 말투·누설·(mid 는) 질문 유무 — 걸리면 한 번 다시 부르고, 그래도 안 되면 None(호출자는 종전 경로의 턴을 쓴다).
"""
from __future__ import annotations

import logging
import os
import re

from diag_project.services.output_guard import is_question, split_sentences, strip_instruction_leak

logger = logging.getLogger(__name__)

MAX_TOKENS = 400
_HEAD_RE = re.compile(r"^\s*(?:\d+\s*[.)]|[-•·*])\s*")


def enabled() -> bool:
    return os.getenv("FM_COACH_V2") == "1"


# ── 마무리 턴을 언제 쓰는가(순수 함수 — 상태 기계의 값을 읽기만 한다) ─────────────────────────────
def _turn_cap(ep: dict | None) -> int:
    from diag_project.services import bei_engine as B
    return B.SWEEP_PROMOTE_MAX_TURNS if (ep or {}).get("kind") == "sweep" else B.episode_turn_max()


def last_question_next(ep: dict | None, store: dict | None, chapter: str | None, all_subs: list[str] | None) -> bool:
    """이번 코치 질문이 이 사례의 마지막 질문이 되는가 — 다음 리더 답 뒤에는 턴 상한·예산·미질문 예약으로 사례가 닫힌다.
    그렇다면 그 마지막 질문을 마무리 턴으로 쓴다(턴을 더 쓰지 않는다)."""
    from diag_project.services import bei_engine as B
    if not ep or ep.get("wrap_asked") or ep.get("wrap_skip"):
        return False
    if int(ep.get("leader_turns") or 0) + 1 >= _turn_cap(ep):
        return True
    rem = B.remaining(store, chapter)
    return rem - 1 <= 0 or (bool(all_subs) and rem - 1 <= B.reserve_turns(store, chapter, list(all_subs or [])))


def can_extend(ep: dict | None, store: dict | None, chapter: str | None, all_subs: list[str] | None) -> bool:
    """상태 기계가 지금 닫으려는 사례(여섯 가지가 다 나왔거나 진전이 없다)에 마무리 턴 한 번을 더 쓸 수 있는가 —
    사례 턴 상한과 영역 예산·미질문 예약 안에서만(세션 길이를 늘리지 않는다)."""
    from diag_project.services import bei_engine as B
    if not ep or ep.get("wrap_asked") or ep.get("wrap_skip") or not B.filled_slots(ep):
        return False
    if int(ep.get("leader_turns") or 0) >= _turn_cap(ep):
        return False
    rem = B.remaining(store, chapter)
    return rem > 0 and rem > B.reserve_turns(store, chapter, list(all_subs or []))


# ── 지시문 ──────────────────────────────────────────────────────────────────────────
def level_block(chapter: str, sub_name: str | None) -> str:
    """수준 기준 — 그 하위역량의 Lv.1~4 서술과 행동 예시(data/competencies.py), 수준을 가르는 조건(services/level_gate.py 규칙 1·3·6·9)."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    inds = (COMPETENCY_FRAMEWORK.get(chapter) or {}).get("indicators") or {}
    picked = [v for v in inds.values() if v.get("name") == sub_name] or list(inds.values())
    out: list[str] = []
    for ind in picked:
        out.append(f"[{ind['name']}]")
        for lv in (1, 2, 3, 4):
            ex = " / ".join(x.strip("・ ").strip() for x in str((ind.get("examples") or {}).get(lv, "")).split("\n") if x.strip())
            out.append(f"  Lv.{lv}: {ind['levels'][lv]}" + (f" (예: {ex})" if ex else ""))
    out.append("[수준을 가르는 조건]")
    out.append("  - 리더가 실제로 한 구체 행동(때·상황·한 일)이어야 근거가 된다. 태도·일반론·그런 일이 없다는 답은 근거가 아니다.")
    out.append("  - Lv.2 와 Lv.3: 기존 기준을 따라 점검·공유만 했으면 Lv.2. 리더가 기준·틀·지표·절차를 직접 제안했고 그것이 팀의 합의·운영 방식이 됐으면 Lv.3.")
    out.append("  - Lv.3 과 Lv.4: Lv.4 는 행동의 범위가 팀 밖(타 부서·다른 팀·전사·외부 기관)일 때만. 팀 안에서 만든 장치는 아무리 정착했어도 Lv.3 이 상한.")
    out.append("  - 어느 수준이든 그 수준의 핵심 행동이 발화에 실제로 있어야 한다. 하나라도 빠지면 한 단계 아래로 본다.")
    return "\n".join(out)


_BAN_BASE = (
    "- 리더가 이미 답한 것을 다시 묻지 않는다. 리더가 하지 않은 말을 전제로 삼지 않는다.\n"
    "- 일어나지 않은 일을 가정해 묻지 않는다. 다른 사람의 속마음을 묻지 않는다.\n"
    # (2026-12-02 P22-A2) 전제 없이 묻기 — 원칙만(예시 문장 없음)
    "- 리더가 말하지 않은 다음 행동이나 사건을 있었던 것으로 깔고 묻지 않는다. 있었는지 모르는 것은 있었다고 가정하지 않고, 리더가 실제로 말한 대목에서 출발해 묻는다.\n"
)
_BAN_INNER = "- 수준 이름, 하위역량 이름, 무엇을 채웠고 무엇이 남았는지 같은 안쪽 낱말은 리더에게 말하지 않는다.\n"
_COMMON_BAN = _BAN_BASE + "- 예·아니오로 답할 수 있는 질문은 쓰지 않는다.\n" + _BAN_INNER


# (P17 → P18) 짧은 사례 — 꼬리 질문이 한 번뿐이라는 사실만 알린다. P17 에서 덧붙였던 '그 한 번으로 리더 본인이 한 행동이 드러나야 한다'는 뺐다
#   (p17 시뮬: 꼬리 질문 10개 가운데 6개가 '팀원 반응 + 리더가 한 일'을 한 문장에 묶었다 — 한 턴 두 물음 18건).
SINGLE_TAIL_LINE = "- 이 일에서는 꼬리 질문을 이번 한 번만 할 수 있다.\n"
# (P18) 한 턴 한 물음 — 먼저 물을 것은 리더 본인이 직접 한 말·행동
ONE_ASK_LINE = ("- 물음은 하나다. 한 문장에 두 가지를 이어 묻지 않는다 — 한 일과 그 뒤의 일, 리더가 한 것과 상대가 한 것을 한 문장으로 묶지 않는다.\n"
                "- 먼저 물을 것은 리더 본인이 직접 한 말·행동이다. 그것이 이미 드러났을 때에만 다른 것을 묻는다.\n")
# (P18) 리더가 앞에서 말한 일을 다시 꺼냈을 때 — 받아들이고, 지금 하위역량의 눈으로 그 일에서 질문 하나
PRIOR_LINE = ("- 리더가 앞에서 이미 들려준 일을 다시 꺼냈다. 그 일을 그대로 받아들이고, 지금 다루는 하위역량의 눈으로 그 일에서 아직 듣지 못한 것 하나를 묻는다. "
              "이미 들은 내용을 되풀이해 간추리지 않는다. 다른 일을 들려 달라고 청하지 않는다.\n")
# (2026-12-01 P19-1) 짧은 사례의 꼬리 질문 — 리더 본인이 직접 한 말·행동을 묻는다. 팀원·상대의 반응은 묻지 않는다.
#   P18 분석: 2턴 사례 15개 가운데 꼬리 질문이 리더의 행동을 물은 11개는 Lv.3 8, 팀원의 반응을 물은 4개는 Lv.3 1 — 한 번뿐인 꼬리 질문이 반응에 쓰이면
#   리더가 한 일이 드러나지 않아 수준이 낮게 잡혔다. 입력에 그 하위역량의 Lv.2·Lv.3 서술을 따로 주고(TAIL_LEVELS_LINE), 특정 행동을 했느냐고 이끌지 않게 한다.
SHORT_TAIL_LINE = "- 이 꼬리 질문은 리더 본인이 직접 한 말이나 행동을 묻는다. 팀원이나 상대가 어떻게 반응했는지, 어떻게 받아들였는지는 묻지 않는다.\n"
TAIL_LEVELS_LINE = ("- 입력의 [이 하위역량의 Lv.2·Lv.3 서술]에 견주어, 리더의 답에서 아직 드러나지 않은 리더의 행동이 나오게 묻는다. "
                    "특정한 행동을 했는지를 묻지 않고, 그 대목을 어떻게 했는지를 묻는다.\n")
# (P19-2) 마무리 턴 — 팀 밖으로 이어졌다는 답을 들었는데 누가 넓혔는지가 드러나지 않았으면 그 확산에서 리더 본인이 한 일을 묻는다
#   (P18 분석: 팀 밖 답이 Lv.4 근거로 쓰인 곳 0 — 리더가 직접 넓힌 것인지가 드러나지 않았다). 영역당 팀 밖 횟수(BEYOND_MAX) 안에서만 넣는다.
SPREAD_OWN_LINE = ("- 리더가 이 방식이 팀 밖으로 이어졌다고 답했는데 그것을 누가 넓혔는지가 드러나지 않았으면, 물을 것은 그 확산에서 리더 본인이 직접 한 일이다. "
                   "넓힌 뒤에 맡은 일은 그 물음에 함께 묶지 않는다.\n")
_SPREAD_RE = re.compile(r"확산|넓히|넓혀|넓힌|퍼지|퍼뜨|전파")
# (P19 판정 2) 짧은 사례 — 여는 답에 팀 밖에서도 쓰인다는 내용이 있고 누가 넓혔는지가 없으면, 하나뿐인 꼬리 질문은 그 확산에서 리더 본인이 한 일(다른 것보다 먼저)
#   p19h 분석: 의사소통(2턴 사례)은 여는 답에 '다른 부서들도 그 양식으로 보고합니다'만 있었고 누가 넓혔는지를 물을 자리가 없었다.
SHORT_TAIL_SPREAD_LINE = ("- 리더가 이 방식이 팀 밖에서도 쓰인다고 했는데 그것을 누가 넓혔는지는 말하지 않았다. "
                          "이 꼬리 질문은 다른 것보다 먼저, 그 확산에서 리더 본인이 직접 한 일을 묻는다. 넓힌 뒤에 맡은 일은 그 물음에 함께 묶지 않는다.\n")
# (2026-12-02 P20-1 → P22-A1) 중간 점수에서 3.5 와 3.0 을 가르는 것은 '넓힌 뒤의 운영을 본인이 맡았는가'다. P20-1 은 '누가 넓혔는지와 넓힌 뒤에 무엇을 맡는지'를
#   한 답에서 드러나게 묻는 줄을 팀 밖을 물을 수 있는 모든 턴에 넣었다 — p21 세 벌: 그 줄이 한 턴 두 물음을 만들었고(중간 6턴·high 4턴), 리더가 퍼졌다고
#   말하지 않은 사례에서도 확산을 물었다(중간 5턴·high 5턴). P22: 그 줄을 없애고, 확산 질문은 리더가 팀 밖에서도 쓰인다고 말한 사례에서만, 아직 드러나지 않은 것
#   하나씩(본인이 한 일 → 넓힌 뒤 맡은 일) 묻는다 — spread_plan.


# (2026-12-02 P20-1 판정 4) 리더가 넓힌 일은 이미 말했고(spread_state == 'known') 넓힌 뒤에 맡은 일이 드러나지 않은 사례 — 확산 질문은
#   넓힌 뒤에 본인이 계속 맡고 있는 일을 묻는다(누가 넓혔는지는 다시 묻지 않는다). 종전에는 이런 사례에 확산 질문이 나가지 않았다.
#   자리에 따라 세 줄 — 짧은 사례의 하나뿐인 꼬리 질문('tail') · 깊은 사례의 마무리 턴('wrap') · 그 밖에 팀 밖을 물을 수 있는 턴('mid').
SHORT_TAIL_OPS_LINE = ("- 리더가 이 방식을 팀 밖으로 넓힌 일은 이미 말했는데, 넓힌 뒤에 본인이 무엇을 맡고 있는지는 말하지 않았다. "
                       "이 꼬리 질문은 다른 것보다 먼저, 넓힌 뒤에 리더 본인이 계속 맡고 있는 일을 묻는다. 누가 넓혔는지는 다시 묻지 않는다.\n")
WRAP_OPS_LINE = ("- 리더가 이 방식을 팀 밖으로 넓힌 일은 이미 말했는데 넓힌 뒤에 본인이 무엇을 맡고 있는지가 드러나지 않았으면, "
                 "물을 것은 넓힌 뒤에 리더 본인이 계속 맡고 있는 일이다. 누가 넓혔는지는 다시 묻지 않는다.\n")
MID_OPS_LINE = ("- 리더가 이 방식을 팀 밖으로 넓힌 일은 이미 말했다. 팀 밖으로 이어진 것을 묻는 질문이라면 넓힌 뒤에 리더 본인이 계속 맡고 있는 일을 묻는다. "
                "누가 넓혔는지는 다시 묻지 않는다.\n")
_SPREAD_OPS_RE = re.compile(r"맡고\s*있|맡았|맡아|맡습니다|맡는|맡은\s*(일|것)|(진행|운영|관리|점검|집계|보완|정리|개정)하고\s*있"
                            r"|제가\s*(계속|지금도|지금까지|여전히)|(계속|지금도|지금까지|여전히)\s*제가")
# (P22-A1) 확산 질문의 그 밖의 줄 — 리더가 팀 밖에서도 쓰인다고 말하지 않은 사례·이미 다 들은 사례·확산이 어울리지 않는 하위역량
MID_OWN_LINE = ("- 리더의 답에 이 방식이 팀 밖에서도 쓰인다는 말이 있고 그것을 누가 넓혔는지가 드러나지 않았으면, 팀 밖에 관해 물을 것은 "
                "그 확산에서 리더 본인이 직접 한 일 하나다. 넓힌 뒤에 맡은 일은 그 물음에 함께 묶지 않는다.\n")
SPREAD_NONE_LINE = "- 리더는 이 일의 방식이 팀 밖에서 쓰인다고 말하지 않았다. 팀 밖(다른 부서·전사)으로 이어졌는지, 누가 넓혔는지는 묻지 않는다.\n"
SPREAD_DONE_LINE = "- 이 방식이 팀 밖으로 이어진 일은 누가 넓혔는지와 넓힌 뒤에 맡은 일까지 이미 들었다. 팀 밖에 관해서는 다시 묻지 않는다.\n"
# (2026-12-09 P25 A-6) 같은 일에 대해 이 세션의 앞선 대화에서 팀 밖을 이미 묻고 답을 들었다 — 다시 묻지 않는다(12/9 실세션: 같은 기준에 영역마다 다시 물었다)
SPREAD_PRIOR_LINE = "- 이 일의 방식이 팀 밖으로 이어졌는지는 앞선 대화에서 이미 물어 답을 들었다. 팀 밖(다른 부서·전사)에 관해서는 다시 묻지 않는다.\n"
SPREAD_FREE_LINE = ("- 리더는 이 일의 방식이 팀 밖에서 쓰인다고 말하지 않았다. 다른 것을 이미 다 들었을 때에만 그 방식이 팀 밖으로 이어졌는지를 물을 수 있다. "
                    "누가 넓혔는지나 그 뒤에 맡은 일은 그 물음에 묶지 않는다.\n")
# (P22-A1 · 사용자 결정 2) 확산이 어울리지 않는 하위역량(범위 내 최선형 — data/half_levels.py) — 확산을 묻지 않고, 가장 높은 단계의 서술에 해당하는 본인의 행동이 드러나게
BEST_SCOPE_LINE = ("- 이 일에서는 팀 밖으로 이어졌는지를 묻지 않는다. 입력의 [수준 기준]에서 가장 높은 단계에 견주어, 리더 본인이 지금도 이어 가는 방식"
                   "(정해 둔 계획·주기·기록)이 아직 드러나지 않았으면 그것이 나오게 묻는다. 특정한 행동을 했는지를 묻지 않고, 그 뒤로 어떻게 해 오고 있는지를 묻는다.\n")
FREE_BEYOND_MAX = 1                # (P22-A1) 리더가 말하지 않았는데 '팀 밖으로 이어졌는지'를 묻는 것은 깊은 사례의 마무리 턴에서, 영역당 이 수까지
_BEST_FALLBACK = frozenset({"자기인식", "회복탄력성", "중심성"})      # (P23-B6) 자기관리 셋


def best_in_scope(sub_name: str | None) -> bool:
    """(P22) 이 하위역량이 '범위 내 최선형'인가 — 확산(팀 밖·공식 제도)이 아니라 그 역량의 범위 안에서 최선을 4.0 으로 보는 하위역량."""
    try:
        from diag_project.data import half_levels as _H
        subs = getattr(_H, "BEST_IN_SCOPE_SUBS", None)
    except Exception:  # noqa: BLE001
        subs = None
    return bool(sub_name) and sub_name in (subs if subs is not None else _BEST_FALLBACK)


def spread_plan(leader_texts: list[str] | None, sub_name: str | None, *, mode: str, beyond_n: int | None = None) -> str:
    """(P22-A1) 이 턴에서 팀 밖(확산)을 어떻게 다룰지 — 코드가 정한다.
      'best'  확산이 어울리지 않는 하위역량 — 묻지 않고, 가장 높은 단계의 서술에 해당하는 본인의 행동을 묻는다
      'own'   리더가 팀 밖에서도 쓰인다고 말했고 누가 넓혔는지가 없다 — 그 확산에서 본인이 직접 한 일
      'ops'   넓힌 일은 나왔고 넓힌 뒤 본인이 맡은 일이 없다(중간 점수 스위치가 켜져 있을 때) — 넓힌 뒤 계속 맡고 있는 일
      'done'  둘 다 들었다(맡은 일이 없다는 답 포함) — 다시 묻지 않는다
      'free'  리더가 말하지 않았다 — 깊은 사례의 마무리 턴에서 영역당 FREE_BEYOND_MAX 번까지 '이어졌는지'만 물을 수 있다
      'none'  리더가 말하지 않았다 — 묻지 않는다"""
    if best_in_scope(sub_name):
        return "best"
    st = spread_state(leader_texts)
    if st == "heard":
        return "own"
    if st == "known":
        from diag_project.services.scoring import half_level_on
        return "ops" if (half_level_on() and not spread_ops_said(leader_texts)) else "done"
    if mode == "wrap" and beyond_n is not None and int(beyond_n) < FREE_BEYOND_MAX:
        return "free"
    return "none"


def _legacy_plan(kind: str, single_tail: bool, spread: bool, tail_spread: bool, spread_ops: str) -> str:
    """종전 표지(spread — 마무리 턴 · tail_spread — 짧은 사례의 꼬리 질문 · spread_ops — 'tail'|'wrap'|'mid')를 계획으로 옮긴다. 표지가 그 턴의 것이 아니면 빈 문자열."""
    if kind == "wrap":
        return "own" if spread else "ops" if spread_ops == "wrap" else ""
    if single_tail:
        return "own" if tail_spread else "ops" if spread_ops == "tail" else ""
    return "ops" if spread_ops == "mid" else ""


def _plan_line(plan: str, kind: str, single_tail: bool = False) -> str:
    """spread_plan 의 결과를 지시문 줄로 — 대상이 있을 때만 그 줄이 들어간다(조건부 조립)."""
    if plan == "best":
        return BEST_SCOPE_LINE
    if plan == "own":
        return SHORT_TAIL_SPREAD_LINE if single_tail else SPREAD_OWN_LINE if kind == "wrap" else MID_OWN_LINE
    if plan == "ops":
        return SHORT_TAIL_OPS_LINE if single_tail else WRAP_OPS_LINE if kind == "wrap" else MID_OPS_LINE
    return {"done": SPREAD_DONE_LINE, "free": SPREAD_FREE_LINE, "none": SPREAD_NONE_LINE, "prior": SPREAD_PRIOR_LINE}.get(plan, "")


_FIRST_PERSON_RE = re.compile(r"제가|저는|저도|저만|제\s")


def spread_ops_said(leader_texts: list[str] | None) -> bool:
    """이 사례의 리더 답에 본인이 맡고 있는 일을 말한 문장이 있는가(낱말 기준 — 맡고 있다·맡았다, 진행·운영·관리·점검·집계·보완하고 있다, 맡은 일이 없다).
    (P22-A1) 문장 단위로, 그 문장의 주어가 리더 본인일 때만 센다 — '장비 점검을 맡는 부서가 달라'처럼 남이 맡은 일을 말한 문장은 세지 않는다."""
    for t in (leader_texts or []):
        for sent in _SENT_RE.split(t or ""):
            if _SPREAD_OPS_RE.search(sent) and _FIRST_PERSON_RE.search(sent):
                return True
    return False


def spread_ops_only(leader_texts: list[str] | None) -> bool:
    """(P20-1 판정 4) 확산 질문이 '넓힌 뒤 본인이 맡고 있는 일'만 물어야 하는 사례인가 — 스위치가 켜져 있고, 넓힌 일은 이미 나왔고, 맡은 일은 아직 없다."""
    from diag_project.services.scoring import half_level_on
    return half_level_on() and spread_state(leader_texts) == "known" and not spread_ops_said(leader_texts)


# (P19 판정 3) '팀 밖으로 이어졌다는 답'의 판별 — 문장 단위. 팀 밖을 가리키는 말(_SPREAD_PLACE_RE)이 있고, 거기서도 쓴다는 뜻(_SPREAD_ALSO_RE: '…에서도', '…들도',
#   '…까지' · 넓어졌다는 동사)이 있고, 부정하는 문장이 아닐 때만 센다. p19 시뮬: '팀 밖으로 이어지지는 않았습니다'(부정 답)와 '외부 강사'에 걸려 줄이 헛들어갔고,
#   '다른 본부'는 못 잡았다. 누가 넓혔는지가 이미 드러났는지(_SPREAD_AGENT_RE: 팀 밖을 가리키는 문장에 제안·설득·지시 같은 행위가 있다)도 코드가 본다.
_SPREAD_PLACE_RE = re.compile(r"팀\s*(밖|바깥)|(다른|타)\s*[가-힣]{0,4}\s*(부서|팀(?!원)|본부|조직|지점|사업부|계열사)|전사|전\s*부서|본부\s*(전체|차원)|회사\s*(전체|차원|제도|규정)"
                              # (P22-A1) 수를 붙여 부른 조직('세 부서', '여섯 본부') · 이름으로 부른 부서('영업기획팀장', '인사팀') — '우리 팀'·'저희 팀'·'팀원'은 아니다
                              r"|(두|양|세|네|다섯|여섯|일곱|여덟|아홉|열|여러|[0-9]+\s*개?)\s*(부서|팀(?!원)|본부|조직|지점)"
                              r"|(?<![가-힣])(?!우리|저희)[가-힣]{2,6}(팀|본부|센터|지점)(장)?(?=[\s,.]|[이가은는을를과와에도께의]|들)")
_SPREAD_ALSO_RE = re.compile(r"(팀\s*(밖|바깥)|부서|팀|본부|조직|지점|사업부|계열사|전사|회사)[가-힣 ]{0,10}?(에서도|에도|에까지|들도|도|까지|로도)(?=[\s,.]|$)"
                             r"|확산|확대|퍼졌|퍼지|넓혔|넓혀|넓어|전파|도입(했|됐|되)|채택")
_SPREAD_NEG_RE = re.compile(r"않았|않습니다|않아요|않고|못\s*했|못했|없습니다|없었|없어요|아닙니다|아니에요|안에서만|에서만\s")
_SPREAD_AGENT_RE = re.compile(r"제안|설득|찾아가|요청|건의|지시|(하|내|쓰)라고|넘겨|가져가|쓰기로\s*했|도입했|채택했|맞추자고|넣자고|알려\s*(드렸|줬|주었)|가르쳐\s*(드렸|줬|주었)")
# (P22-A1) 팀 밖에서도 쓰인다는 뜻의 그 밖의 말 — 제도·규정이 됐다 · 같이 쓴다. 그리고 팀 밖의 사람에게 제안해 무엇을 만들었다(_SPREAD_BUILD_RE: 제안 + 만듦)
_SPREAD_USE_RE = re.compile(r"(제도|규정|표준|양식)(으로|로|에)\s|제정|(같이|함께|모두)\s*[가-힣 ]{0,8}(쓰|씁|정하|맞추|맞춰)|(에서|들)도?\s*[가-힣 ]{0,10}(씁니다|쓰고\s*있|쓰입니다|적용(되|됩|하고))")
_SPREAD_BUILD_RE = re.compile(r"만들었|만들고|꾸렸|꾸리고|열었|세웠|이끌었")
_SENT_RE = re.compile(r"(?<=[.?!…])\s+|\n+")
# 주어가 리더가 아닌 사람이고 그 사람이 받아들인 것을 묻는 꼴 — bei_engine.asks_reaction 이 놓치는 높임 꼴('…팀원분은 어떻게 받아들이셨나요')
_OTHER_ACCEPT_RE = re.compile(r"(팀원|직원|구성원|강사|교육생|상대|동료|상사|후배|선배|담당자|그분|그\s?사람)(분)?(들)?(이|은|는|도|께서|께서는)\s[^.?]{0,30}받아들")
# (P18) 마무리 턴의 이해 확인에 넣지 않는 말 — 무엇이 비어 있다·확인되지 않았다·아직 듣지 못했다
_SUM_META_RE = re.compile(r"비어\s*있|빠져\s*있|확인(이|은|되지)?\s*(안|않|못)|아직\s*(듣지|확인|나오지|드러나지)|듣지\s*못|남아\s*있")


def build_system(mode: str, persona_name: str | None, *, team_q: bool = True, target: str = "beyond",
                 asked: tuple[str, ...] | list[str] | set[str] = (), can_close: bool = False, single_tail: bool = False, prior: bool = False,
                 tail_levels: bool = False, spread: bool = False, tail_spread: bool = False, spread_ops: str = "", plan: str | None = None) -> str:
    """plan — (P22-A1) 이 턴에서 팀 밖(확산)을 어떻게 다룰지(spread_plan 의 결과). 넘기지 않으면 종전 표지(spread · tail_spread · spread_ops)에서 옮긴다.
    spread_ops — (P20-1 판정 4) 넓힌 일은 이미 들었고 넓힌 뒤 맡은 일을 물어야 하는 턴: 'tail' | 'wrap' | 'mid' (없으면 빈 문자열).
    team_q — 사례 중간 턴에서 팀의 방식이 됐는지·팀 밖으로 이어졌는지를 고를 수 있는 턴인가(그 사례의 세 번째 중간 턴부터 — team_question_allowed).
    target — 마무리 턴에서 물을 것(코드가 정한다 — wrap_target): 'result'(결과) | 'beyond'(팀 밖으로 이어졌는지) | 'team'(팀의 방식이 됐는지).
    asked — (P16-2) 이 사례에서 이미 물은 것('team' · 'beyond'). 물은 것은 고를 수 있는 물음에서 뺀다.
    can_close — (P16-2 판정) 사례 중간 턴에서 더 물을 것이 없다고 낼 수 있는 턴인가(꼬리 답이 둘 이상이고 행동 칸이 찼다 — 호출자가 정해 넘긴다)."""
    asked = set(asked or ())
    if plan is None:
        plan = _legacy_plan(mode, single_tail, spread, tail_spread, spread_ops)
    if plan in ("none", "done", "best"):
        asked = asked | {"beyond"}          # (P22-A1) 팀 밖은 이 턴에서 고를 수 있는 물음이 아니다
    from diag_project.services.persona_register import register_hint
    head = ("당신은 경험 많은 역량 면접관입니다. 목적은 이 사례에서 리더가 실제로 한 행동·판단·결과를 수준을 가릴 수 있을 만큼 듣는 것입니다.\n\n")
    voice = f"[말투] {register_hint(persona_name)} 리더를 부를 때는 '리더님'이라고만 한다."
    if mode == "wrap":
        ask = {
            "result": "- 이 일의 결과나 끝이 어떻게 됐는지를 묻는다.\n",
            "beyond": ("- 그 방식이 팀 밖(다른 부서·전사·외부)으로 이어졌는지를 묻는다.\n"
                       + ("- 리더가 이 일에서 남에게 옮길 수 있는 기준·절차·양식·도구를 만들지 않았다면 묻지 않는다(첫째 토막만 쓴다). "
                          "그 방식이 팀에 자리 잡았는지는 이미 물었으므로 다시 묻지 않는다.\n" if "team" in asked else
                          "- 리더가 이 일에서 남에게 옮길 수 있는 기준·절차·양식·도구를 만들지 않았다면, 그 대신 그 방식이 팀의 운영 방식이 됐는지를 물어도 된다.\n")),
            "team": ("- 그 방식이 팀의 운영 방식이 됐는지를 묻는다.\n"
                     "- 팀 밖으로 이어졌는지는 이 턴에서 묻지 않는다.\n"),
            # (P19-2) 코드가 정한 대상은 없지만 팀 밖으로 이어졌다는 답을 들은 사례 — 아래 조건 줄만 따른다
            "none": "- 그 밖에는 묻지 않는다(첫째 토막만 쓴다).\n",
        }[target if target in ("result", "beyond", "team", "none") else "beyond"]
        if plan in ("own", "ops"):          # (P19-2 · P20-1 판정 4 → P22-A1) 리더가 팀 밖에서도 쓰인다고 말한 사례 — 아직 드러나지 않은 것 하나
            ask = _plan_line(plan, "wrap") + "- 위에 해당하지 않으면 아래를 따른다.\n" + ask
        elif plan in ("none", "done", "best", "free") and target != "result":      # 결과를 묻는 턴에는 팀 밖 줄을 넣지 않는다
            ask += _plan_line(plan, "wrap")
        return (
            head.replace("이 사례에서", "이 일에서")      # 마무리 턴 지시문에는 '사례'라는 낱말을 쓰지 않는다(모델이 '이 사례에서 …'로 옮겨 써 린트에 걸렸다 — p16v2d)
            + "이 턴은 지금 듣고 있는 일에 대해 코치가 하는 마지막 말입니다. 두 토막을 이 순서로 씁니다.\n\n"
            "[첫째 토막]\n"
            "- 리더가 이 일에서 한 핵심 행동 하나만 짧은 한 문장(스무 어절 이하)으로 적고, 코치가 그렇게 이해했다는 말로 맺는다. 확실히 들었다고 단정하지 않는다.\n"
            "- 한 일을 차례로 늘어놓지 않는다. 쉼표나 이음말로 여러 토막을 잇지 않는다. 무엇을 듣지 못했는지, 무엇이 확인되지 않았는지는 이 문장에 적지 않는다.\n"
            "- 리더가 한 말로만 쓴다. 평가·칭찬·짐작을 보태지 않는다.\n"
            # (2026-12-02 P22-A3) 이해 확인은 리더 말의 뜻을 바꾸지 않는다
            "- 리더가 한 말의 뜻을 바꾸지 않는다. 리더의 말에 없는 원인과 결과, 앞뒤 순서를 덧붙이지 않는다.\n\n"
            "[둘째 토막]\n"
            "- 아직 확인되지 않은 것 하나를 짧게 묻는 질문 한 문장(열다섯 어절 이하). 이야기를 넓게 청하는 질문이 아니라 빠진 것을 확인하는 질문이다. "
            "예·아니오로 답할 수 있는 꼴이어도 된다.\n"
            "- 물음은 하나다. 한 문장에 두 가지를 이어 묻지 않는다.\n"
            "- 묻는 말로 끝낸다. 말해 달라고 청하는 말이나 궁금하다는 말, 묻겠다고 알리는 말, 해 줄 수 있는지 허락을 구하는 말로 끝내지 않는다. "
            "앞의 두 코치 턴과 같은 말로 끝내지 않는다.\n\n"
            "[무엇을 묻는가]\n"
            + ask
            + "- 리더가 이미 답한 것, 없다거나 하지 않았다고 답한 것, 모른다거나 기억나지 않는다고 답한 것은 묻지 않는다. "
            "이미 들은 것을 다시 확인하지 않는다. 바로 앞 질문과 같은 것을 다시 묻지 않는다.\n"
            "- 그래서 물을 것이 없으면 첫째 토막만 쓰고 끝낸다. 닫는다거나 다음으로 넘어간다는 말은 쓰지 않는다.\n\n"
            "[그 밖]\n"
            "- 두 토막 밖의 문장은 쓰지 않는다. 하나만 더 확인하겠다고 알리는 말은 넣지 않는다. 무엇을 듣지 못했는지 늘어놓지 않는다.\n"
            "- 토막의 이름·번호·머리말·따옴표·괄호는 쓰지 않는다. 이 안내의 문구를 코치의 말에 옮겨 적지 않는다.\n"
            + _BAN_BASE + _BAN_INNER + "\n" + voice
        )
    # (P16-2 판정) 사례 중간 턴은 질문만 — 반응 문장은 쓰지 않는다(0단계: 반응 한 문장이 곧 되받기였다). 리더 답에서 가져오는 것은 명사구 하나.
    shape = (
        "[이번 턴의 꼴]\n"
        "- 질문 한 문장만 쓴다. 리더가 방금 한 답의 구체적인 대목 하나를 짚어서 묻는다.\n"
        "- 반응·받는 말·간추림 같은 다른 문장은 붙이지 않는다.\n"
        "- 질문은 묻는 말로 바로 시작한다. 리더의 답을 절로 옮겨 놓고 시작하지 않는다. "
        "들은 것을 다시 전하는 말(그렇게 들었다는 말, 리더가 그렇게 말했다는 말)로 시작하지 않는다.\n"
        "- 리더의 답에서 가져오는 말은 짚을 대목을 가리키는 명사구 하나, 네 어절 이하다.\n"
        + (SINGLE_TAIL_LINE + SHORT_TAIL_LINE + (_plan_line(plan, "mid", True) if plan in ("own", "ops", "best") else
                                               (TAIL_LEVELS_LINE if tail_levels else "") + _plan_line(plan, "mid", True)) if single_tail else "")
        + (PRIOR_LINE if prior else "")
        + (_plan_line(plan, "mid") if (not single_tail and plan in ("none", "done", "best")) else "")      # (P22-A1)
        + "- 그 밖의 설명·머리말·번호·따옴표는 쓰지 않는다.\n\n"
    ) + ((
        "[더 물을 것이 없을 때]\n"
        "- 이 일에서 수준을 가릴 만큼 이미 들어서 더 물을 것이 없으면, 질문을 쓰지 않고 [닫음] 이라고만 쓴다. 까닭이나 다른 말은 붙이지 않는다.\n\n"
    ) if can_close else "")
    # (P16-2) 팀의 방식이 됐는지·팀 밖으로 이어졌는지는 사례당 한 번씩 — 이미 물은 것은 고를 수 있는 물음에서 뺀다
    free = [x for x in ("team", "beyond") if x not in asked]
    team_line = {
        ("team", "beyond"): "- 그 방식이 팀의 운영 방식이 됐는지, 팀 밖(다른 부서·전사·외부)으로 이어졌는지.\n",
        ("team",): "- 그 방식이 팀의 운영 방식이 됐는지. 팀 밖으로 이어졌는지는 이 일에서 이미 물었으므로 다시 묻지 않는다.\n",
        ("beyond",): "- 그 방식이 팀 밖(다른 부서·전사·외부)으로 이어졌는지. 팀에 자리 잡았는지는 이 일에서 이미 물었으므로 다시 묻지 않는다.\n",
    }.get(tuple(free))
    pick = (
        "[질문 고르기]\n"
        "- 지금까지 들은 것 가운데 가장 덜 드러난 것 하나를 묻는다 — 리더 본인의 구체 행동, 그렇게 판단한 까닭, 결과의 크기, 팀원에게 어떻게 했는지, "
        + ("그 방식이 이후 팀에 남았는지, " if "team" in free else "") + "사례가 어떻게 끝났는지.\n"
        + team_line + (_plan_line(plan, "mid") if (plan in ("own", "ops") and "beyond" in free) else "") + "\n"      # (P20-1 → P22-A1)
    ) if (team_q and team_line) else (
        "[질문 고르기]\n"
        "- 지금까지 들은 것 가운데 가장 덜 드러난 것 하나를 묻는다 — 리더 본인의 구체 행동, 그렇게 판단한 까닭, 결과의 크기, 팀원에게 어떻게 했는지, "
        "사례가 어떻게 끝났는지.\n"
        "- 그 방식이 팀에 자리 잡았는지, 팀 밖으로 이어졌는지는 이 일에서 이미 물었다. 다시 묻지 않는다.\n\n"
    ) if team_q else (
        "[질문 고르기]\n"
        "- 지금까지 들은 것 가운데 가장 덜 드러난 것 하나를 묻는다 — 리더 본인의 구체 행동, 그렇게 판단한 까닭, 결과의 크기, 팀원에게 어떻게 했는지, "
        "사례가 어떻게 끝났는지.\n"
        "- 이번 턴은 리더 본인의 행동·판단·결과 쪽에서 고른다. 그 방식이 팀에 자리 잡았는지, 팀 밖으로 이어졌는지는 이 턴에서 묻지 않는다.\n\n"
    )
    return (
        head
        + shape
        + pick
        + "[질문 꼴]\n"
        "- 넓게 묻는 열린 질문을 먼저 쓴다. 사실 하나만 묻는 질문은 꼭 필요할 때만 쓴다.\n"
        + ONE_ASK_LINE +
        "- 무엇을·어떻게·왜를 직접 묻는 말로 끝낸다. 해 줄 수 있는지 허락을 구하는 말로 끝내지 않는다. 둘 가운데 고르게 하지 않는다.\n"
        "- 앞의 두 코치 턴과 같은 말로 끝내지 않는다.\n\n"
        "[금지]\n"
        + _COMMON_BAN + "\n" + voice
    )


def tail_levels_block(chapter: str | None, sub_name: str | None) -> str:
    """(P19-1) 짧은 사례의 꼬리 질문 입력 — 그 하위역량의 Lv.2·Lv.3 서술(data/competencies.py). 하위역량이 정해지지 않았으면 빈 문자열(지시문 줄도 넣지 않는다)."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    inds = (COMPETENCY_FRAMEWORK.get(chapter or "") or {}).get("indicators") or {}
    ind = next((v for v in inds.values() if v.get("name") == sub_name), None)
    if not ind:
        return ""
    return f"[이 하위역량의 Lv.2·Lv.3 서술 — 코치만 보는 자료]\n  Lv.2: {ind['levels'][2]}\n  Lv.3: {ind['levels'][3]}\n\n"


def asks_other_reaction(text: str | None) -> bool:
    """(P19-1) 이 코치 말의 질문이 팀원·상대의 반응이나 받아들임을 묻는가 — 질문 문장만 본다(bei_engine.asks_reaction + 높임 꼴 보완)."""
    from diag_project.services.bei_engine import asks_reaction
    return any(asks_reaction(x) or _OTHER_ACCEPT_RE.search(x) for x in split_sentences(text or "") if x.strip() and is_question(x))


def spread_state(leader_texts: list[str] | None) -> str:
    """(P19 판정 3) 이 사례의 리더 답에서 팀 밖 확산이 어디까지 드러났는가 — 'none'(팀 밖에서도 쓰인다는 말이 없다) |
    'heard'(쓰인다는 말은 있는데 누가 넓혔는지는 없다) | 'known'(누가 넓혔는지까지 나왔다 — 리더 본인이든 다른 사람이든).
    문장 단위로 본다. 부정하는 문장('…이어지지는 않았습니다', '…안에서만 합니다')은 세지 않는다."""
    heard = known = False
    for t in (leader_texts or []):
        for sent in _SENT_RE.split(t or ""):
            if not _SPREAD_PLACE_RE.search(sent) or _SPREAD_NEG_RE.search(sent):
                continue
            agent = bool(_SPREAD_AGENT_RE.search(sent))
            if _SPREAD_ALSO_RE.search(sent) or _SPREAD_USE_RE.search(sent) or (agent and _SPREAD_BUILD_RE.search(sent)):
                heard = True
            if agent:
                known = True
    return "known" if (heard and known) else "heard" if heard else "none"


def spread_own(leader_texts: list[str] | None, beyond_n: int | None) -> bool:
    """(P19-2 → 판정 3) 마무리 턴에 '그 확산에서 리더 본인이 한 일' 줄을 넣는가 — 이 사례의 리더 답에 팀 밖에서도 쓰인다는 말이 있고 누가 넓혔는지는
    아직 없고(spread_state == 'heard'), 이 영역에서 팀 밖을 물은 마무리 질문이 BEYOND_MAX 번 미만일 때. 이미 누가 넓혔는지 들었으면 넣지 않는다."""
    return beyond_n is not None and int(beyond_n) < BEYOND_MAX and spread_state(leader_texts) == "heard"


def _prior_block(prior: str | None) -> str:
    """(P18) 리더가 다시 꺼낸 일에 대해 앞에서 한 말 — 여기서 답한 것은 다시 묻지 않게 입력으로 준다."""
    t = re.sub(r"\s+", " ", (prior or "").strip())[:1500]
    return f"[앞에서 이미 들은 같은 일 — 리더가 그때 한 말. 여기서 답한 것은 다시 묻지 않는다]\n{t}\n\n" if t else ""


def build_user(*, chapter: str, sub_name: str | None, case: list[tuple[str, str]], coach_said: list[str], missing: list[str] | None = None,
               note: str | None = None, with_missing: bool = True, prior: str | None = None, tail_levels: str | None = None) -> str:
    """with_missing — '아직 덜 들은 것'(칸 이름) 줄을 넣는가. 마무리 턴에만 넣는다(P16-2 판정 — 사례 중간 턴에서는 질문이 칸 순서로 끌려갔다)."""
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    comp = COMPETENCY_FRAMEWORK.get(chapter) or {}
    convo = "\n".join(f"{'코치' if r == 'model' else '리더'}: {re.sub(chr(10) + '+', ' ', t or '').strip()}" for r, t in (case or []))
    said = "\n".join(f"- {re.sub(chr(10) + '+', ' ', t or '').strip()[:300]}" for t in (coach_said or [])[-12:]) or "- (없음)"
    return (
        f"[영역] {comp.get('name', chapter)} — {comp.get('description', '')}\n"
        f"[지금 다루는 하위역량] {sub_name or '(정해지지 않음 — 이 영역의 하위역량 전체를 참고)'}\n\n"
        f"[수준 기준 — 코치만 보는 자료]\n{level_block(chapter, sub_name)}\n\n"
        + (f"[이 사례에서 아직 덜 들은 것 — 코치만 보는 자료]\n{', '.join(missing) if missing else '(없음)'}\n\n" if with_missing else "")
        + f"[이 영역에서 코치가 이미 한 말]\n{said}\n\n"
        + (tail_levels or "")
        + _prior_block(prior)
        + f"[이 사례의 대화 — 마지막 줄이 리더가 방금 한 답]\n{convo}\n\n"
        + (f"[다시 쓰기] {note}\n\n" if note else "")
        + "이제 코치가 할 말을 씁니다."
    )


# ── 출력 정리·확인 ────────────────────────────────────────────────────────────────────
def clean(raw: str | None) -> str:
    """머리의 번호·글머리표와 통째로 감싼 따옴표를 떼고 한 줄로."""
    lines = [_HEAD_RE.sub("", ln).strip() for ln in (raw or "").split("\n")]
    t = re.sub(r"\s+", " ", " ".join(ln for ln in lines if ln)).strip()
    if len(t) >= 2 and t[0] in "\"“'‘" and t[-1] in "\"”'’":
        t = t[1:-1].strip()
    return t


def has_question(text: str | None) -> bool:
    return any(is_question(x) for x in split_sentences(text or "") if x.strip())


# ── (P16-1 판정) 반응을 붙이는 턴 · 출력 다듬기 · 질문 꼴 ──────────────────────────────────────
FRONT_SHARED_MAX = 2               # (P16-2 판정) 질문 앞 절이 직전 답과 겹치는 내용 낱말이 이 수 이상이면 한 번 다시 쓰고, 남으면 앞 절을 뗀다
CLOSE_MIN_TAIL_ANSWERS = 2         # (P16-2 판정) 모델의 닫기 제안은 그 사례의 꼬리 답이 이 수 이상이고 행동 칸이 찼을 때만 받아들인다
CLOSE_TAG = "[닫음]"
SUMMARY_MAX_EOJEOL = 20            # (P16-2) 마무리 턴의 이해 확인은 한 문장 스무 어절 이하
SUMMARY_MAX_PARTS = 2              # (P16-2) 이해 확인을 쉼표·이음 어미로 이은 토막이 이 수를 넘으면(세 토막 이상) 탈락
ALIGN_GIST_MAX_EOJEOL = 15         # (P16-2) 영역 정의 답의 받는 말(한마디 요지)은 열다섯 어절 이하
ALIGN_GIST_BORROW_MAX = 3          # (P16-2) 그 받는 말에서 리더 문장을 그대로 옮긴 부분은 이어진 세 어절까지
PREV_END_TURNS = 2                 # 끝 두 어절을 견주는 앞 코치 턴 수
TEAM_Q_FROM = 2                    # (P16-1c) 팀의 방식이 됐는지·팀 밖으로 이어졌는지는 이미 나간 중간 턴이 이 수 이상일 때부터 고를 수 있다(세 번째 중간 턴부터)
WRAP_Q_MAX_EOJEOL = 15             # (P16-1c) 마무리 턴의 확인 질문은 열다섯 어절 이하 — 넘으면 한 번 다시 쓴다
# (P16-1c) 마무리 턴의 둘째 토막 — 마지막으로 하나만 더 확인한다는 뜻의 말
_NOTICE_RE = re.compile(r"(하나|한\s*가지|마지막|끝으로).{0,24}(확인|여쭙|여쭤|묻|물어|질문)|(확인|여쭙|여쭤|질문).{0,12}(하나|한\s*가지)")
# (P16-1c) 한 문장 안에서 물음을 잇는 말 — '…는지, 그리고 …' · '…셨고 …'
_ASK_JOIN_RE = re.compile(r"(는지|은지|인지|을지)(?:를|도)?[,，]?\s*(그리고|또한|또|아울러)\s")
_ASK_JI_SPLIT_RE = re.compile(r"(?<=[가-힣])(?:는지|은지|인지)(?:를|도)?[,，]?\s+")
_EVAL_RE = re.compile(r"인상적|인상\s*깊|분명히\s*들렸|분명히\s*보입|의미\s*있는|눈에\s*[띄띕띈띌]")
_PERMIT_END_RE = re.compile(r"(수\s*있(을까요|으실까요|겠습니까|으시겠습니까|나요|으신가요|습니까|으십니까)|될까요|되겠습니까|괜찮을까요|괜찮겠습니까)[?.!…\s]*$")
_ALT_RE = re.compile(r"(아니면|혹은|또는)\s")
# (2026-12-04 P24-1) 둘 가운데 고르게 하는 꼬리 질문 — 물음의 끝('-나요'·'-습니까'·'-는지') 뒤나 쉼표 뒤에 '아니면·혹은·또는'이 온 꼴.
#   낱말 둘을 잇는 '또는'('팀원 또는 동료에게')은 고르게 하는 질문이 아니다.
_PICK_RE = re.compile(r"(나요|까요|어요|아요|셨죠|습니까|니까|는지|은지|인지|을지|ㄹ지)\s*[,，]?\s*(아니면|혹은|또는)\s|[,，]\s*아니면\s")


def asks_pick(text: str | None) -> bool:
    """(P24-1) 이 코치 말의 질문이 둘 가운데 고르게 하는가."""
    return any(_PICK_RE.search(x) for x in split_sentences(text or "") if x.strip() and is_question(x))
_UNHEARD_RE = re.compile(r"아직\s*(여쭙지|여쭤보지|묻지|듣지|확인하지|다루지)\s*(않은|못한)")
# (P16-1b) 마무리 턴에서만 누설로 보지 않는 것 — 덜 들은 것을 밝히는 말 · 마지막으로 하나만 더 확인한다는 말 · 간추린 문장 속 보통 낱말 '없음'('지연 없음').
#   누설 사전과 진행 상태 패턴은 그대로 둔다(다른 턴의 검사는 달라지지 않는다). 닫는다고 알리는 말('여기서 마무리', '여기까지 하-')은 그대로 걸린다.
_WRAP_PASS_RE = re.compile(_UNHEARD_RE.pattern + r"|(첫|다음|마지막)\s*질문|(이\s*사례에서|이제)\s*남은\s*(것|부분)은|(남은|남아\s*있는)\s*(부분|항목|질문)(은|이)|^없음$")
# 문장 머리에 나온 안쪽 표지('간추림:', '확인 질문:') · 토막 번호
_LABEL_RE = re.compile(r"(^|(?<=[.?!…]\s))(?:[①②③④]\s*|[가-힣]{2,6}(?:\s[가-힣]{2,6})?\s*[:：]\s*)")
_END_PUNCT_RE = re.compile(r"[?.!…\s]+$")
# (P16-1d) 마무리 턴의 둘째 토막 — 하나만 더 확인한다는 말. 모델이 쓰지 않고 여기서 고른다(pick_notice). 누설 검사·린트·말투 검사에 걸리지 않는 문구다.
WRAP_NOTICES = {
    "formal": ("한 가지만 더 확인하겠습니다.", "하나만 더 여쭙겠습니다.", "마지막으로 하나만 확인하겠습니다.", "끝으로 한 가지만 여쭙겠습니다.",
               "확인할 것이 하나 남았습니다.", "덧붙여 하나만 여쭙겠습니다."),
    "polite": ("한 가지만 더 확인할게요.", "하나만 더 여쭤볼게요.", "마지막으로 하나만 확인할게요.", "끝으로 한 가지만 여쭤볼게요.",
               "확인할 게 하나 남았어요.", "덧붙여 하나만 여쭤볼게요."),
}
BEYOND_MAX = FREE_BEYOND_MAX       # (P16-1d → P22-A1) 리더가 말하지 않았는데 팀 밖으로 이어졌는지를 묻는 마무리 질문은 영역당 이 수까지(2 → 1)
# (P16-2) 낱말을 넓혔다 — '다른 교육팀'·'다른 과정'·'운영부서'·'공식 기준'도 팀 밖 물음으로 센다(11/25 운영: 이 말들로 같은 것을 다시 물었다)
# (2026-12-09 P25-1) '팀 안팎의 다른 분들' · '팀 안으로 한정됐는지' 꼴도 팀 밖을 묻는 말이다 — p25 시뮬에서 이 두 꼴이 잡히지 않아 그 답이 팀 밖 기록에 남지 않았다.
_BEYOND_RE = re.compile(r"팀\s*(밖|바깥)|(다른|타)\s*[가-힣]{0,4}\s*(부서|팀(?!원)|과정)|운영\s*부서|전사|외부|공식\s*[가-힣 ]{0,6}기준"
                        r"|팀\s*안팎|팀\s*안(?:으로|에서|에)?만?\s*(?:한정|국한)")
# (P16-2) 그 방식이 팀의 방식이 됐는지를 묻는 말
_TEAM_RE = re.compile(r"자리\s*잡|정착|팀의\s*[가-힣 ]{0,8}(방식|기준|양식|절차|규칙|원칙|표준)|팀이\s*쓰는|팀에\s*남|팀\s*안에서\s*(계속|이어)")
# (P16-2) 들은 말을 전하는 꼴 — '…다고 들었습니다', '…라고 하셨는데', '…다는 말씀이군요'
_HEARD_RE = re.compile(r"(다고|라고)\s*(들었|하셨|말씀하셨)|(다는|라는)\s*말씀")
# (P16-2) 쉼표로 질문 앞에 붙여 쓴 반응 — '…정하셨군요, 그 과제들이 …' → 반응 문장으로 갈라 반응 규칙을 그대로 건다
_GLUED_REACT_RE = re.compile(r"^(?P<a>[^,，?.!]{4,}?(?:군요|네요|습니다|어요|아요|지요|죠))[,，]\s+(?P<b>\S.+)$")
# (P16-2) 이해 확인의 토막을 잇는 어절 — 쉼표로 끝나거나 이음 어미('-고', '-며')로 끝난 어절. 말을 전하는 '-라고/-다고'와 '그리고'는 세지 않는다
_JOIN_TOK_RE = re.compile(r"[,，]$|[가-힣](고|며)[,，]?$")
_JOIN_SKIP_RE = re.compile(r"(라고|다고|냐고|자고|그리고|하고는|최고|보고서)[,，]?$")
# (P16-1d) 묻겠다고 알리는 말에 붙은 물음표 — 마침표로 고친다('…궁금해요?'는 turn_checks.finish_sentence_marks 가 고친다)
_ANNOUNCE_Q_RE = re.compile(r"(여쭤볼게요|여쭤보겠습니다|여쭙겠습니다|물어볼게요|묻겠습니다)\?")
# (P16-1e) 문장 머리의 '이번 사례에서 / 이 사례에서' — 마무리 턴에서 뗀다
_CASE_HEAD_RE = re.compile(r"(^|(?<=[.?!…]\s))(?:이번|이)\s*사례에서(?:는)?[,，]?\s*")
# (P16-1e) 확인 질문의 끝 — '-는지/-인지' 뒤에 온 알리는 말·궁금하다는 말(turn_checks.request_to_direct 가 다루지 않는 끝말도 여기서 받는다)
_ASK_TAIL_RE = re.compile(r"^(?P<body>.*[가-힣](?:는지|인지))(?:를|가|도)?[,，]?\s*"
                          r"(?:여쭤볼게요|여쭤보겠습니다|여쭙겠습니다|물어볼게요|궁금[가-힣]+|확인하고\s*싶[가-힣]+|알고\s*싶[가-힣]+|여쭤(?:봐)?도\s*[가-힣]+)[?.!…\s]*$")
RETRY_NOTES = {
    "permit": "앞서 쓴 질문은 허락을 구하는 말로 끝났다. 무엇을·어떻게·왜를 직접 묻는 말로 끝낸다.",
    "alt": "앞서 쓴 질문은 둘 가운데 고르게 했다. 고르게 하지 말고 열어서 묻는다.",
    "yesno": "앞서 쓴 질문은 예·아니오로 답할 수 있었다. 무엇을·어떻게·왜로 묻는다.",
    "same_end": "앞서 쓴 문장은 앞의 코치 턴과 같은 말로 끝났다. 끝맺는 말을 바꾼다.",
    "two": "앞서 쓴 질문은 한 문장에 두 가지를 물었다. 하나만 묻는다.",
    "long": "앞서 쓴 확인 질문은 길었다. 열다섯 어절 이하로 하나만 묻는다.",
    "request": "앞서 쓴 확인 질문은 청하는 말이나 궁금하다는 말, 묻겠다고 알리는 말로 끝났다. 묻는 말로 끝낸다.",
    "beyond": "앞서 쓴 확인 질문은 팀 밖으로 이어졌는지를 물었다. 그 물음은 이 턴에서 쓰지 않는다. 결과나 팀의 방식 쪽에서 아직 듣지 못한 것을 묻고, 없으면 첫째 토막만 쓴다.",
    # (P16-2)
    # (P22-A1) 리더가 팀 밖에서 쓰인다고 말하지 않았는데 팀 밖을 물은 것도 이 사유로 한 번 다시 쓴다
    "again": ("앞서 쓴 질문은 이 턴에서 쓸 수 없는 물음이었다 — 이 일에서 이미 물은 것(그 방식이 팀에 자리 잡았는지, 팀 밖으로 이어졌는지)이거나, "
              "리더가 팀 밖에서 쓰인다고 말하지 않았는데 팀 밖을 물은 것이다. 그 물음은 쓰지 않고 아직 묻지 않은 다른 것을 묻는다."),
    "borrow": "앞서 쓴 질문은 리더의 답을 길게 옮긴 절로 시작했다. 옮긴 절 없이 묻는 말로 바로 시작한다.",
    "heard": "앞서 쓴 질문은 들은 것을 다시 전하는 말로 시작했다. 그 말 없이 묻는 말로 바로 시작한다.",
    # (P16-2 판정)
    "front": "앞서 쓴 질문은 리더의 답을 옮긴 절로 시작했다. 그 절 없이 묻는 말로 바로 시작한다. 가져올 말은 명사구 하나면 된다.",
    "two_q": "앞서 쓴 것에는 질문 문장이 둘이었다. 질문은 한 문장만 쓴다.",
    "sum_long": "앞서 쓴 첫째 토막은 길었다. 요지만 한 문장, 스무 어절 이하로 쓴다.",
    "sum_parts": "앞서 쓴 첫째 토막은 한 일을 여러 토막으로 이어 늘어놓았다. 가장 큰 줄기 하나만 한 문장, 스무 어절 이하로 쓴다.",
    # (P19-1)
    "reaction": "앞서 쓴 질문은 팀원이나 상대가 어떻게 반응했는지, 어떻게 받아들였는지를 물었다. 그것은 묻지 않는다. 리더 본인이 직접 한 말이나 행동을 묻는다.",
    # (P18)
    "sum_meta": "앞서 쓴 첫 문장에는 무엇을 듣지 못했는지, 무엇이 확인되지 않았는지를 말하는 표현이 들어 있었다. 리더가 한 핵심 행동 하나만 적고 그렇게 이해했다는 말로 맺는다.",
}


def wrap_target(result_filled: bool, beyond_n: int, asked: tuple[str, ...] | list[str] | set[str] = ()) -> str | None:
    """(P16-1e) 마무리 턴에서 물을 것을 코드가 정한다 — 그 사례의 결과 칸이 안 찼으면 'result' ·
    결과가 찼고 이 영역에서 팀 밖을 물은 마무리 질문이 BEYOND_MAX 번 미만이면 'beyond' · 다 채웠으면 'team'.
    (P16-2) 이 사례에서 이미 물은 것(asked — 중간 턴 포함)은 대상에서 뺀다. 남은 것이 없으면 None(마무리 턴을 내지 않는다)."""
    asked = set(asked or ())
    if not result_filled:
        return "result"
    if "beyond" not in asked and int(beyond_n or 0) < BEYOND_MAX:
        return "beyond"
    return "team" if "team" not in asked else None


def asked_kinds(text: str | None) -> set[str]:
    """(P16-2) 이 코치 말의 질문이 묻는 것 — 'team'(그 방식이 팀의 방식이 됐는지) · 'beyond'(팀 밖으로 이어졌는지). 낱말 기준, 질문 문장만 본다."""
    qs = [x for x in split_sentences(text or "") if x.strip() and is_question(x)]
    out: set[str] = set()
    if any(_BEYOND_RE.search(x) for x in qs):
        out.add("beyond")
    if any(_TEAM_RE.search(x) for x in qs):
        out.add("team")
    return out


def summary_parts(sentence: str | None) -> int:
    """(P16-2) 이해 확인 문장이 몇 토막으로 이어졌는가 — 쉼표나 이음 어미('-고', '-며', '-으며')로 끝난 어절마다 한 토막이 는다.
    보조 용언 앞의 '-고'('하고 있다')와 말을 전하는 '-라고'는 세지 않는다."""
    toks = (sentence or "").split()
    n = 1
    for i, tok in enumerate(toks[:-1]):
        if not _JOIN_TOK_RE.search(tok) or _JOIN_SKIP_RE.search(tok):
            continue
        if not tok.rstrip().endswith((",", "，")) and toks[i + 1].startswith(("있", "싶", "계", "나서", "나면", "난", "말")):
            continue
        n += 1
    return n


def summary_issue(body: list[str] | None) -> str | None:
    """(P16-2) 마무리 턴의 이해 확인(첫째 토막)에서 한 번 다시 쓰게 할 것 — sum_long(두 문장 이상이거나 스무 어절 초과) | sum_parts(세 토막 이상)."""
    body = [x for x in (body or []) if x.strip()]
    if not body:
        return None
    if len(body) > 1 or len(body[0].split()) > SUMMARY_MAX_EOJEOL:
        return "sum_long"
    if _SUM_META_RE.search(body[0]):
        return "sum_meta"      # (P18) 무엇이 비어 있다·확인되지 않았다는 말이 이해 확인에 들어 있다
    return "sum_parts" if summary_parts(body[0]) > SUMMARY_MAX_PARTS else None


def wrap_summary(text: str | None) -> list[str]:
    """(P16-2) 다듬은 마무리 턴에서 이해 확인(첫째 토막)에 해당하는 문장들 — 질문과 고정 알림 문구를 뺀 평서문."""
    fixed = set(sum(WRAP_NOTICES.values(), ()))
    return [x.strip() for x in split_sentences(text or "") if x.strip() and not is_question(x) and x.strip() not in fixed]


def _last_question(text: str | None) -> str:
    return next((x.strip() for x in reversed(split_sentences(text or "")) if x.strip() and is_question(x)), "")


def echo_issue(text: str | None, last_answer: str | None) -> str | None:
    """(P16-2) 사례 중간 턴의 질문이 리더 답을 되받으며 시작하는가 — heard(들은 말을 전하는 절로 시작) |
    front(앞 절이 직전 답과 내용 낱말 둘 이상 겹친다 — P16-2 판정) | borrow(리더 답을 옮긴 부분이 여섯 어절 초과)."""
    from diag_project.services.turn_checks import BORROW_MAX_EOJEOL, borrowed_run, question_first_clause, receive_shared_words
    q = _last_question(text)
    if not q:
        return None
    front = question_first_clause(q) or ""
    if _HEARD_RE.search(front):
        return "heard"
    if front and len(receive_shared_words(front, last_answer or "")) >= FRONT_SHARED_MAX:
        return "front"
    return "borrow" if borrowed_run(q, last_answer or "") > BORROW_MAX_EOJEOL else None


def strip_front(text: str | None) -> str | None:
    """(P16-2) 질문의 앞 절을 뗀다 — '…적용하셨는데, 그때 무엇을 맞추셨습니까?' → '그때 무엇을 맞추셨습니까?'. 뗄 앞 절이 없거나
    남는 질문이 두 어절에 못 미치면 None(그대로 둔다)."""
    from diag_project.services.turn_checks import question_first_clause
    q = _last_question(text)
    front = question_first_clause(q) if q else ""
    if not front or not q.startswith(front):
        return None
    rest = q[len(front):].lstrip(" ,，")
    if len(rest.split()) < 2:
        return None
    t = (text or "").strip()
    return (t[:len(t) - len(q)] + rest).strip() if t.endswith(q) else None


def to_direct(question: str | None, *, formal: bool) -> str | None:
    """(P16-1e) '-는지 + 청하는 말·알리는 말'로 끝난 확인 질문을 직접 묻는 꼴로 — '…어땠는지 여쭙겠습니다.' → '…어땠습니까?'.
    바꾸는 일은 P15 의 turn_checks.request_to_direct 가 한다. 끝말을 코치 말투의 청하는 말로 맞춰 넘긴다(바꾼 문장이 코치 말투를 따르게).
    그 꼴이 아니면 None."""
    from diag_project.services.turn_checks import _DIRECT_RE, request_to_direct
    q = (question or "").strip()
    m = _DIRECT_RE.match(q)
    body = (m.group("head") + m.group("nj")) if m else None
    if body is None:
        m2 = _ASK_TAIL_RE.match(q)
        body = m2.group("body") if m2 else None
    if body is None:
        return None
    return request_to_direct(body + (" 말씀해 주시겠습니까?" if formal else " 말씀해 주시겠어요?"))


def pick_notice(persona_name: str | None, coach_said: list[str] | None) -> str:
    """(P16-1d) 마무리 턴의 둘째 토막으로 넣을 고정 문구 — 이 영역에서 아직 쓰지 않은 것부터, 다 썼으면 가장 오래전에 쓴 것."""
    from diag_project.services.intro_messages import line_register
    pool = WRAP_NOTICES["formal" if line_register(persona_name) == "formal" else "polite"]
    said = " ".join(coach_said or [])
    unused = [x for x in pool if x not in said]
    return unused[0] if unused else min(pool, key=lambda x: said.rfind(x))


def asks_beyond(text: str | None) -> bool:
    """(P16-1d) 이 코치 말의 질문이 팀 밖(다른 부서·다른 팀·전사·외부)으로 이어졌는지를 묻는가."""
    return any(_BEYOND_RE.search(x) for x in split_sentences(text or "") if x.strip() and is_question(x))


# ── (2026-12-09 P25 A-6) 팀 밖 확산 답의 세션 기록 ──────────────────────────────────────────────────────────────
#   12/9 실세션(Lucas): 같은 일(이수율 기준을 정하고 단계적으로 넓힌 일)이 세 영역에서 다시 나왔고, 영역마다 '팀 밖으로 이어졌는지'를 다시 물어
#   같은 답을 세 번 들었다(영역당 횟수 제한은 영역 안에서만 센다). 팀 밖을 물은 질문의 답을 세션 수준으로 적어 두고, 다른 영역에서 여는 답이
#   그 일과 같은 일로 판별되면(슬롯 판정 호출의 same_as — 후보에 이 기록을 넣는다) 그 사례에서는 팀 밖을 다시 묻지 않고 앞의 답을 근거로 잇는다.
#   낱말 겹침만으로는 정하지 않는다 — 실세션에서 같은 일(겹침 0.39~0.57)과 같은 과제의 다른 일(0.41~0.62)이 갈리지 않았다.
SPREAD_NOTE_KEY = "spread_notes"
SPREAD_NOTE_MAX = 12          # 세션에 남기는 기록 수
SPREAD_CAND_MAX = 2           # 판정 호출에 넘기는 다른 영역 후보 수
_SPREAD_TAG_RE = re.compile(r"^x(\d+)$")


def case_tag(ep: dict | None) -> str | None:
    """사례 원장의 사례 이름표 — 깊은 사례는 순번('1'), 훑는 사례는 'sweep1'(repeat_of 에 적는 값과 같은 꼴)."""
    if not ep or ep.get("idx") is None:
        return None
    return str(ep["idx"]) if ep.get("kind", "episode") == "episode" else f"sweep{ep['idx']}"


def spread_note(chapter: str | None, tag, turn, case: list[tuple[str, str]] | None) -> dict | None:
    """이 사례의 대화에서 바로 앞 코치 턴이 팀 밖으로 이어졌는지를 물었고 리더가 방금 답했으면 기록 한 건, 아니면 None.
    about — 그 답 앞까지 이 사례에서 리더가 한 말(같은 일 판별의 후보 글), a — 팀 밖 질문의 답."""
    case = list(case or [])
    if len(case) < 2 or case[-1][0] != "user" or case[-2][0] != "model" or not asks_beyond(case[-2][1]):
        return None
    a = re.sub(r"\s+", " ", case[-1][1] or "").strip()
    if not a or tag is None:
        return None
    about = re.sub(r"\s+", " ", " ".join(t for r, t in case[:-1] if r == "user")).strip()
    return {"chapter": chapter, "tag": str(tag), "turn": turn, "a": a[:400], "about": about[:600]}


def add_spread_note(notes: list | None, note: dict | None) -> list:
    """기록을 덧붙인 새 목록 — 같은 사례의 기록은 뒤의 것으로 바꾼다."""
    out = [n for n in (notes or []) if isinstance(n, dict)]
    if not note:
        return out
    out = [n for n in out if not (n.get("chapter") == note.get("chapter") and str(n.get("tag")) == str(note.get("tag")))]
    return (out + [note])[-SPREAD_NOTE_MAX:]


def spread_candidates(answer: str | None, notes: list | None, chapter: str | None) -> dict:
    """다른 영역의 기록 가운데 이번 여는 답과 낱말이 겹치는 것 — {'x<기록 순번>': 그 일에서 리더가 한 말}. 판정 호출의 same_as 후보로 넘긴다.
    거름은 같은 영역의 후보와 같다(turn_checks.incident_candidates — 답의 내용 낱말 30% 이상). 최종 판정은 판정 호출이 한다."""
    from diag_project.services.turn_checks import incident_candidates
    texts = {f"x{i}": f"{n.get('about') or ''} {n.get('a') or ''}".strip() for i, n in enumerate(notes or [])
             if isinstance(n, dict) and n.get("chapter") != chapter and (n.get("a") or "").strip()}
    keep = incident_candidates(answer, texts)[:SPREAD_CAND_MAX]
    return {k: (notes[int(k[1:])].get("about") or notes[int(k[1:])].get("a") or "") for k in keep}


def spread_note_by_key(notes: list | None, key) -> dict | None:
    """판정 호출이 고른 후보 표지('x<순번>')의 기록."""
    m = _SPREAD_TAG_RE.match(str(key or ""))
    if not m:
        return None
    i = int(m.group(1))
    return notes[i] if (isinstance(notes, list) and i < len(notes) and isinstance(notes[i], dict)) else None


def spread_note_for(notes: list | None, chapter: str | None, tag) -> dict | None:
    """그 영역 그 사례에서 들은 팀 밖 답의 기록."""
    return next((n for n in (notes or []) if isinstance(n, dict) and n.get("chapter") == chapter and str(n.get("tag")) == str(tag)), None)


def spread_ref(note: dict | None) -> dict | None:
    """사례 원장에 적는 가리킴 — 어느 영역 어느 사례의 답인가."""
    return {"chapter": note.get("chapter"), "tag": str(note.get("tag")), "turn": note.get("turn")} if note else None


def can_close(ep: dict | None) -> bool:
    """(P16-2 판정) 이 사례에서 모델의 닫기 제안을 받아들일 수 있는가 — 리더의 꼬리 답(여는 질문의 답을 뺀 답)이 둘 이상이고 행동 칸이 찼을 때."""
    from diag_project.services import bei_engine as B
    return bool(ep) and int((ep or {}).get("leader_turns") or 0) - 1 >= CLOSE_MIN_TAIL_ANSWERS and "action" in B.filled_slots(ep)


def is_close(raw: str | None) -> bool:
    """(P16-2 판정) 모델이 더 물을 것이 없다고 냈는가 — 출력이 닫음 표지로 시작한다."""
    return re.sub(r"[\s\[\]'\"‘’“”]+", "", (raw or ""))[:2] == "닫음"


def team_question_allowed(mid_n: int | None) -> bool:
    """(P16-1c) 이번 사례 중간 턴에서 팀의 방식이 됐는지·팀 밖으로 이어졌는지를 고를 수 있는가 — 그 사례의 세 번째 중간 턴부터.
    그 전에는 리더 본인의 행동·판단·결과 쪽에서 고른다."""
    return int(mid_n or 0) >= TEAM_Q_FROM


def two_asks(question: str | None) -> bool:
    """(P16-1c) 질문 한 문장 안에 물음이 둘인가 — '…어떤 순서로 나누셨고, …어떻게 배분하셨습니까' · '…됐는지, 그리고 …이어졌는지 …'.
    쉼표로 이어진 질문 덩어리(turn_checks.inline_question_clauses) · '-는지' 뒤에 그리고/또로 이은 물음 · 이음 어미로 갈린 두 쪽에 저마다 의문사가 있는 꼴."""
    from diag_project.services.turn_checks import _FP_WH_RE, inline_question_clauses
    q = (question or "").strip()
    if not q:
        return False
    if len(inline_question_clauses(q)) >= 2 or _ASK_JOIN_RE.search(q):
        return True
    if sum(1 for part in _ASK_JI_SPLIT_RE.split(q) if _FP_WH_RE.search(part)) >= 2:
        return True
    # 이음 어미('-셨고', '-였고', '-하고', '-(으)며')로 끝난 앞쪽에 의문사가 있으면 그 앞쪽도 물음이다 — 뒤쪽 물음과 합쳐 둘
    toks = q.split()
    for i, tok in enumerate(toks[:-1]):
        if toks[i + 1].startswith(("싶", "있", "계", "나서", "나면", "난")):
            continue          # (P16-1e) '확인하고 싶습니다', '운영하고 있습니까' — 보조 용언 앞의 '-고'는 물음을 잇는 말이 아니다
        w = tok.rstrip(",，")
        prev = ord(w[-2]) - 0xAC00 if len(w) >= 2 else -1
        joined = (w.endswith("고") and ((0 <= prev < 11172 and prev % 28 == 20) or w.endswith("하고"))) or w.endswith(("으며", "하며", "이며"))
        if joined and _FP_WH_RE.search(" ".join(toks[:i + 1])):
            return True
    return False


def two_asks_s5(question: str | None) -> bool:
    """(P26-13 6) two_asks 에 더해 — 안긴 물음('-ㄹ지', '-는지')이 둘 이상이고 저마다 의문사가 있는 꼴('어느 것을 늦출지, 누구를 옮길지 …').
    둘 가운데 고르게 하는 질문(아니면·혹은)은 따로 본다(alt)."""
    from diag_project.services.turn_checks import _FP_WH_RE
    q = (question or "").strip()
    if not q or _ALT_RE.search(q):
        return False
    if two_asks(q):
        return True
    n, buf = 0, []
    for tok in q.split():
        buf.append(tok)
        w = tok.rstrip(",，")
        prev = ord(w[-2]) - 0xAC00 if len(w) >= 2 and "가" <= w[-2] <= "힣" else -1
        if w.endswith(("는지", "은지", "인지", "을지")) or (w.endswith("지") and prev >= 0 and prev % 28 == 8):
            if _FP_WH_RE.search(" ".join(buf)):
                n += 1
            buf = []
    return n >= 2


def end_key(text: str | None) -> str:
    """끝 두 어절(끝의 문장부호는 뗀다) — 직전 코치 턴과 끝맺음이 같은지 견주는 열쇠."""
    return " ".join(_END_PUNCT_RE.sub("", (text or "").strip()).split()[-2:])


def tidy(text: str | None, *, mode: str, notice: str | None = None, formal: bool = True) -> tuple[str, dict]:
    """모델이 쓴 코치 말을 다듬는다 — (결과, 기록).
    문장 머리의 호칭과 안쪽 표지를 떼고 · 값 매기는 말이 든 문장을 지우고 · 질문은 첫 질문 하나만 남긴다(그 뒤는 버린다 — 기록 q_cut).
    (P16-2 판정) 사례 중간 턴은 질문만 — 평서문(반응·받는 말·간추림)은 모두 지운다(기록 stmt_cut). 쉼표로 질문 앞에 붙여 쓴 평서문도 갈라서 지운다.
    마무리 턴은 모델이 쓴 것 가운데 이해 확인과 확인 질문만 남기고, 그 사이에 고정 문구(notice — 하나만 더 확인한다는 말)를 넣는다.
    질문이 없으면 고정 문구도 넣지 않는다(기록 parts: 갖춘 토막 — '123' = 이해 확인·고정 문구·질문). 이해 확인의 길이·토막 판별과 빼기는 render 가 한다(wrap_summary).
    (P16-1d) 묻는 꼴이 아닌 끝('…궁금해요?', '…여쭤볼게요?')에 붙은 물음표는 마침표로 고친다."""
    from diag_project.services.turn_checks import finish_sentence_marks, strip_lead_address_q
    info: dict = {}
    raw0 = (text or "").strip()
    raw, n_mark = finish_sentence_marks(raw0)
    raw, n_ann = _ANNOUNCE_Q_RE.subn(r"\1.", raw)
    if n_mark + n_ann:
        info["mark_fix"] = n_mark + n_ann
    unlabeled = _LABEL_RE.sub(r"\1", raw)
    if unlabeled != raw:
        info["label"] = 1
    if mode == "wrap":
        uncased = _CASE_HEAD_RE.sub(r"\1", unlabeled)      # (P16-1e) 문장 머리의 '이번 사례에서 / 이 사례에서'
        if uncased != unlabeled:
            info["case_head"] = 1
            unlabeled = uncased
    t = strip_lead_address_q(re.sub(r"(^|(?<=[.?!…]\s))리더님,\s*", "", unlabeled))
    if t != unlabeled:
        info["addr"] = 1
    sents = [x.strip() for x in split_sentences(t) if x.strip()]
    if mode == "mid" and len(sents) == 1:
        m_glue = _GLUED_REACT_RE.match(sents[0])
        if m_glue:
            sents = [m_glue.group("a") + ".", m_glue.group("b")]
            info["glued"] = 1
    had_q = any(is_question(x) for x in sents)
    kept = [x for x in sents if not _EVAL_RE.search(x)]
    if len(kept) != len(sents):
        info["eval_cut"] = len(sents) - len(kept)
    qi = next((i for i, x in enumerate(kept) if is_question(x)), None)
    if qi is not None:
        extra_q = sum(1 for x in kept[qi + 1:] if is_question(x))
        if extra_q:
            info["q_cut"] = extra_q
        stmts, q = kept[:qi], [kept[qi]]
    else:
        stmts, q = kept, []
    if mode == "mid":
        if stmts:
            info["stmt_cut"] = len(stmts)
            stmts = []
    elif mode == "wrap":
        # 모델이 쓴 것에서 남기는 것 = 이해 확인(첫째 토막) + 질문. 그 사이에 고정 문구를 넣는다(질문이 있을 때만).
        # (P16-1e) 이해 확인이 두 문장이면 둘 다 남긴다 — p16v2e: '이해'가 든 뒤 문장만 남겨 내용이 빠진 첫째 토막이 나갔다.
        #   세 문장 이상이면 '이해'가 든 문장과 그 바로 앞 문장만. 모델이 쓴 알림 문장(하나만 더 확인한다는 말)은 지운다.
        # (P16-2) 이해 확인은 한 문장이어야 한다 — 여기서는 모델이 쓴 문장을 그대로 두고 기록(sum)에 적는다. 두 문장 이상·스무 어절 초과·세 토막 이상이면
        #   render 가 한 번 다시 쓰게 하고, 그래도 그러면 이해 확인을 빼고 [고정 문구 + 확인 질문]만 낸다.
        body = [x for x in stmts if not _NOTICE_RE.search(x)]
        if len(body) != len(stmts):
            info["wrap_cut"] = len(stmts) - len(body)
        if q:
            direct = to_direct(q[0], formal=formal)      # (P16-1e) '-는지 + 청하는 말·알리는 말' → 직접 묻는 꼴
            if direct and direct != q[0]:
                q = [direct]
                info["direct_fix"] = 1
        put = notice if (q and notice) else None
        stmts = body + ([put] if put else [])
        info["parts"] = ("1" if body else "") + ("2" if put else "") + ("3" if q else "")
    if had_q and not q:
        info["q_lost"] = 1
    return " ".join(stmts + q).strip(), info


def question_issue(text: str | None, prev_coach: list[str] | str | None, *, mode: str = "mid", beyond_ok: bool = True) -> str | None:
    """질문 꼴에서 한 번 다시 쓰게 할 것 — (P16-2 판정) 사례 중간 턴은 permit(허락을 구하는 끝맺음)만. 아래는 마무리 턴과 종전 기록의 이름이다.
    permit | two(한 문장에 물음 둘) | alt(둘 중 고르기) | yesno(예·아니오) |
    long(마무리 턴의 확인 질문이 열다섯 어절 초과) | request(마무리 턴의 확인 질문이 청하는 말·궁금하다는 말로 끝남) |
    same_end(앞의 두 코치 턴 가운데 하나와 끝 두 어절이 같다). 없으면 None.
    마무리 턴은 확인 질문이라 alt·yesno 를 보지 않는다(P16-1b). long·request 는 마무리 턴에서만 본다(P16-1c).
    (P16-1d) beyond — 마무리 턴에서 팀 밖으로 이어졌는지를 물었는데 그 물음을 쓸 수 없는 턴이다(beyond_ok=False).
    request 에는 묻겠다고 알리는 끝('…여쭤볼게요', '…여쭙겠습니다')도 든다."""
    from diag_project.services.turn_checks import _FP_ASK_FOR_RE, _FP_WH_RE, is_announce_ask, is_request_ending
    q = next((x.strip() for x in reversed(split_sentences(text or "")) if x.strip() and is_question(x)), "")
    if not q:
        return None
    if mode == "wrap" and not beyond_ok and _BEYOND_RE.search(q):
        return "beyond"
    if _PERMIT_END_RE.search(q):
        return "permit"
    if mode != "wrap":
        # (P16-2 판정) 사례 중간 턴은 허락을 구하는 끝만 다시 쓴다 — 한 문장 안의 두 물음·예아니오·같은 끝맺음은 다시 쓰지 않는다.
        # (2026-12-04 P24-1) 둘 가운데 고르게 하는 꼴은 한 번 다시 쓴다.
        return "alt" if asks_pick(q) else None
    alt = bool(_ALT_RE.search(q))      # 둘 중 고르기는 물음 하나로 본다 — 사례 중간 턴에서는 alt 로 다시 쓰고, 마무리 턴에서는 그대로 둔다
    if alt and mode != "wrap":
        return "alt"
    if not alt and two_asks(q):
        return "two"
    if mode == "wrap":
        if len(q.split()) > WRAP_Q_MAX_EOJEOL:
            return "long"
        if is_request_ending(q) or is_announce_ask(q):
            return "request"
    elif not _FP_WH_RE.search(q) and not _FP_ASK_FOR_RE.search(q):
        return "yesno"
    prevs = [prev_coach] if isinstance(prev_coach, str) else list(prev_coach or [])
    key = end_key(text)
    if key and any(key == end_key(p) for p in prevs[-PREV_END_TURNS:] if p):
        return "same_end"
    return None


def check(text: str | None, *, mode: str, persona_name: str | None, leader_texts: list[str] | None) -> tuple[bool, str]:
    """(통과, 사유: ok | empty | closed_tag | no_question | register | leak). 어절 수·낱말 겹침은 보지 않는다."""
    from diag_project.services.leak_lexicon import find_leaks, find_state_report
    from diag_project.services.output_guard import find_state_leak
    from diag_project.services.persona_register import register_violations
    t = (text or "").strip()
    if not t:
        return False, "empty"
    if "[닫음]" in t or t.startswith("["):
        return False, "closed_tag"
    if mode == "mid" and not has_question(t):
        return False, "no_question"
    if register_violations(persona_name, t, scope="all"):
        return False, "register"
    # 누설 검사 — 안쪽 낱말(가드 사전)·칸 이름·진행 상태를 알리는 말. 마무리 턴은 이해한 것을 간추리고 마지막으로 하나를 더 확인하는 턴이라
    #   _WRAP_PASS_RE 에 드는 말만 누설로 보지 않는다(p16v2: '아직 듣지 못한 것'에 두 건, p16v2b: 간추린 문장의 '지연 없음'에 한 건이 통째로 떨어졌다).
    hits = [h for h in find_leaks(t, list(leader_texts or []), strict=True) if not (mode == "wrap" and _WRAP_PASS_RE.search(h))]
    if hits or find_state_leak(t) or (mode == "mid" and find_state_report(t)):
        return False, "leak"
    return True, "ok"


async def render(llm, *, mode: str, chapter: str, sub_name: str | None, case: list[tuple[str, str]], coach_said: list[str], missing: list[str] | None = None,
                 persona_name: str | None = None, trace: list | None = None, meta: dict | None = None, mid_n: int = 0,
                 result_filled: bool = True, beyond_n: int = 0, asked: tuple[str, ...] | list[str] | set[str] = (),
                 can_close: bool = False, single_tail: bool = False, prior: str | None = None) -> tuple[str | None, str]:
    """(코치 턴 | None, 기록). 기록 'llm' | 'llm_retry' | 'llm_first'(다시 쓴 것이 떨어져 처음 것을 씀) | 'close'(모델이 더 물을 것이 없다고 냄) |
    'stub' | 'skip:none_left' | 'miss:<사유>'.
    호출 오류·확인 탈락·다시 쓸 것(turn_issues) 가운데 무엇이든 걸리면 한 번만 다시 부른다(턴당 합쳐 한 번 — 걸린 것이 여럿이면 사유를 함께 넘긴다).
    다시 쓴 것에 남은 것은 코드로 정리한다(_finish): 앞 절 떼기 · 이해 확인 빼기 · 이미 물은 것을 다시 묻는 마무리 턴은 내지 않는다. 그 밖의 질문 꼴은 그대로 쓴다(meta['left']).
    mid_n — 이 사례에서 이미 나간 중간 턴 수(팀 쪽 물음을 고를 수 있는지 정하는 순번, 호출자가 원장에서 읽어 넘긴다).
    result_filled · beyond_n — 마무리 턴에서 물을 것을 정하는 값(wrap_target): 그 사례의 결과 칸이 찼는가 · 이 영역에서 팀 밖을 물은 마무리 질문 수.
    asked — (P16-2) 이 사례에서 이미 물은 것('team' · 'beyond', 중간 턴과 마무리 턴을 합쳐 — 호출자가 원장에서 읽어 넘긴다). 마무리 턴에서 물을 것이
    남지 않으면 부르지 않고 (None, 'skip:none_left'). 나간 질문이 묻는 것은 meta['asks'], 정한 대상은 meta['target'].
    can_close — (P16-2 판정) 사례 중간 턴에서 모델이 닫기를 제안할 수 있는가(호출자가 can_close(ep) 로 정해 넘긴다). 제안하면 (None, 'close') —
    받아들여 마무리 단계로 넘기는 것은 호출자다. 길을 열어 주지 않은 턴에 닫음 표지가 나오면 확인 탈락(closed_tag)으로 한 번 다시 쓴다.
    missing — 마무리 턴의 입력에만 넣는다(사례 중간 턴 입력에서는 뺐다)."""
    meta = meta if meta is not None else {}
    if os.getenv("FM_LLM_STUB"):
        return None, "stub"
    if llm is None or not case:
        return None, "miss:no_llm" if llm is None else "miss:no_material"
    asked = set(asked or ())
    from diag_project.services.intro_messages import line_register
    # (P22-A1) 이 턴에서 팀 밖(확산)을 어떻게 다룰지 — 리더가 팀 밖에서도 쓰인다고 말한 사례에서만 묻는다(own · ops). 말하지 않은 사례는 깊은 사례의
    #   마무리 턴에서 영역당 한 번만 '이어졌는지'를 물을 수 있고(free), 그 밖에는 팀 밖을 고를 수 없는 물음으로 둔다(asked 에 넣는다).
    plan = spread_plan([t for r, t in case if r == "user"], sub_name, mode=mode, beyond_n=beyond_n)
    meta["plan"] = plan
    no_beyond = plan != "free"          # 코드가 고르는 '팀 밖으로 이어졌는지'는 free 일 때만(own·ops 는 따로 줄이 들어간다)
    target = wrap_target(result_filled, beyond_n, asked | ({"beyond"} if no_beyond else set())) if mode == "wrap" else None
    spread = mode == "wrap" and bool(result_filled) and plan == "own"
    _ops_only = plan == "ops"
    _wrap_ops = mode == "wrap" and bool(result_filled) and _ops_only
    if spread or _wrap_ops:
        meta["spread"] = 1
        asked = asked - {"beyond"}      # 이 사례에서 팀 밖을 이미 물었어도 이 물음은 낼 수 있다
        target = target or "none"
    if mode == "wrap" and target is None:
        meta["target"] = "none"
        return None, "skip:none_left"
    # 이 턴에서 쓸 수 없는 물음 — 이 사례에서 이미 물은 것(asked), 그리고 마무리 턴에서 영역당 횟수를 채운 팀 밖 물음(capped)
    capped = mode == "wrap" and plan not in ("own", "ops", "free")
    banned = asked | ({"beyond"} if (mode == "mid" and plan not in ("own", "ops")) else set())      # 사례 중간 턴 — 말하지 않은 사례에서 팀 밖을 물으면 한 번 다시 쓴다
    formal = line_register(persona_name) == "formal"
    if target:
        meta["target"] = target
    can_close = bool(can_close) and mode == "mid"
    single_tail = bool(single_tail) and mode == "mid"
    # (P19 판정 2) 짧은 사례 — 여는 답에 팀 밖에서도 쓰인다는 말이 있고 누가 넓혔는지가 없으면 하나뿐인 꼬리 질문은 그 확산에서 리더가 한 일
    tail_spread = single_tail and plan == "own"
    if tail_spread:
        meta["tail_spread"] = 1
    _tail_ops = single_tail and _ops_only
    if _tail_ops:
        meta["tail_ops"] = 1
    levels = tail_levels_block(chapter, sub_name) if (single_tail and plan not in ("own", "ops", "best")) else ""      # (P19-1) 그 하위역량의 Lv.2·Lv.3 서술
    system = build_system(mode, persona_name, team_q=team_question_allowed(mid_n), target=target or "beyond", asked=asked, can_close=can_close,
                          single_tail=single_tail, prior=bool(prior) and mode == "mid", tail_levels=bool(levels),
                          plan=plan)      # (P17) 짧은 사례의 꼬리 질문은 한 번뿐이라는 사실을 알린다
    notice = pick_notice(persona_name, coach_said) if mode == "wrap" else None
    leader_texts = [t for r, t in case if r == "user"]
    last_answer = leader_texts[-1] if leader_texts else ""
    prev_coach = list(coach_said or [])[-PREV_END_TURNS:]
    why, note, first = "empty", None, None
    for attempt in (0, 1):
        user = build_user(chapter=chapter, sub_name=sub_name, case=case, coach_said=coach_said, missing=missing, note=note, with_missing=(mode == "wrap"),
                          prior=(prior if mode == "mid" else None), tail_levels=levels)
        try:
            out = await llm._generate_with_retry(prompt=user, system_instruction=system, max_tokens=MAX_TOKENS, thinking_budget=0,
                                                 call_type=f"coach_v2_{mode}", temperature=0.4)
        except Exception as e:  # noqa: BLE001
            logger.warning("coach v2 render failed: %s", e)
            why = "error"
            continue
        if mode == "mid" and is_close(out):
            if can_close:
                meta["close"] = 1
                return None, "close"
            why = "closed_tag"      # 길을 열어 주지 않은 턴 — 한 번 더 묻게 한다
            if trace is not None:
                trace.append([f"coach_v2:{mode}", why, clean(out)[:200]])
            continue
        _src, _n_il, _broken_il = strip_instruction_leak(clean(out))      # (P23-A1) 지시문 조각을 먼저 뗀다
        text, info = tidy(_src, mode=mode, notice=notice, formal=formal)
        if _n_il:
            info["instr_leak"] = _n_il
        text = fit_register(persona_name, text)      # (P22-A5)
        ok, why = check(text, mode=mode, persona_name=persona_name, leader_texts=leader_texts)
        if ok and info.get("q_lost"):
            ok, why = False, "no_question"
        if not ok:
            if trace is not None:
                trace.append([f"coach_v2:{mode}", why, text[:200]])
            continue
        issues = turn_issues(text, info, prev_coach, mode=mode, last_answer=last_answer, banned=banned, capped=capped, single_tail=single_tail)
        if _n_il and _broken_il:
            issues.append("instr_leak")
        if issues and attempt == 0:
            first = (text, info, issues)
            note = " ".join(RETRY_NOTES[i] for i in issues)
            meta["rewrite"] = "+".join(issues)
            if trace is not None:
                trace.append([f"coach_v2:{mode}", f"rewrite:{meta['rewrite']}", text[:200]])
            continue
        return _finish(text, info, issues, "llm_retry" if attempt else "llm", meta, mode)
    if first:
        # 다시 쓴 것이 확인에서 떨어졌다 — 처음 쓴 것(다시 쓸 것만 걸린 것)을 쓴다. 종전 경로로 넘기지 않는다.
        return _finish(first[0], first[1], first[2], "llm_first", meta, mode)
    return None, f"miss:{why}"


def turn_issues(text: str | None, info: dict | None, prev_coach: list[str] | str | None, *, mode: str, last_answer: str | None,
                banned: set[str] | None = None, capped: bool = False, single_tail: bool = False) -> list[str]:
    """(P16-2) 이 턴에서 한 번 다시 쓰게 할 것 전부 — 이 사례에서 이미 물은 것을 다시 물음(again) · 영역당 횟수를 채운 팀 밖 물음(beyond, 마무리 턴) ·
    마무리 턴의 이해 확인(sum_long | sum_parts) · 사례 중간 턴의 되받는 앞 절(heard | front | borrow) · 사례 중간 턴의 질문 문장이 둘(two_q) ·
    질문 꼴(question_issue 가 고른 하나 — 사례 중간 턴은 permit 뿐). 걸린 순서대로."""
    out: list[str] = []
    kinds = asked_kinds(text)
    if set(banned or ()) & kinds:
        out.append("again")
    elif capped and "beyond" in kinds:
        out.append("beyond")
    if mode == "wrap":
        si = summary_issue(wrap_summary(text))
        if si:
            out.append(si)
    else:
        ei = echo_issue(text, last_answer)
        if ei:
            out.append(ei)
        if (info or {}).get("q_cut"):
            out.append("two_q")      # (P16-2 판정) 질문 문장이 둘 — 한 번 다시 쓴다. 그래도 둘이면 첫 질문만 남는다(tidy)
        if single_tail and asks_other_reaction(text):
            out.append("reaction")      # (P19-1) 짧은 사례의 꼬리 질문이 팀원·상대의 반응을 물었다 — 한 번 다시 쓴다(그래도 그러면 그대로 쓴다)
    qi = question_issue(text, prev_coach, mode=mode)
    if qi:
        out.append(qi)
    return out


def _finish(text: str, info: dict, issues: list[str] | str | None, how: str, meta: dict, mode: str) -> tuple[str | None, str]:
    """render 의 마지막 정리 — 기록을 채우고, 다시 쓴 뒤에도 남은 것을 코드로 정리한다.
    (P16-2) 마무리 턴이 이 사례에서 이미 물은 것(또는 영역당 횟수를 채운 팀 밖)을 다시 물으면 그 턴을 내지 않는다(None, 'miss:again' | 'miss:beyond') ·
    마무리 턴의 이해 확인이 여전히 길거나 여러 토막이면 이해 확인을 빼고 [고정 문구 + 확인 질문]만 ·
    사례 중간 턴의 질문이 여전히 되받는 앞 절로 시작하면 그 앞 절을 뗀다. 정리하지 못한 것은 meta['left']."""
    issues = [issues] if isinstance(issues, str) else list(issues or [])
    meta.update(info)
    body_s = wrap_summary(text) if mode == "wrap" else []
    if body_s:
        meta["sum_eojeol"] = sum(len(x.split()) for x in body_s)
        meta["sum_parts"] = max(summary_parts(x) for x in body_s)
    left = list(issues)
    for ai in ("again", "beyond"):
        if ai in left and mode == "wrap":
            meta["again_dropped"] = ai
            return None, f"miss:{ai}"
    for si in ("sum_long", "sum_parts", "sum_meta", "instr_leak"):
        if si in left and mode == "wrap":
            body = " ".join(body_s)
            if body and text.startswith(body):
                text = text[len(body):].strip()
                meta["sum_drop"] = si
                meta["parts"] = str(meta.get("parts") or "").replace("1", "")
                left.remove(si)
    if "two_q" in left:
        left.remove("two_q")      # 첫 질문만 남긴 것으로 정리됐다(tidy — 기록 q_cut)
    for ei in ("heard", "front", "borrow"):
        if ei in left and mode == "mid":
            cut = strip_front(text)
            if cut:
                text = cut
                meta["front_cut"] = ei
                left.remove(ei)
    if left:
        meta["left"] = "+".join(left)
    kinds = asked_kinds(text)
    if kinds:
        meta["asks"] = sorted(kinds)
    if mode == "wrap" and ("beyond" in kinds or (meta.get("spread") and _SPREAD_RE.search(_last_question(text)))):
        meta["beyond"] = 1          # (P19-2) 확산에서 리더가 한 일을 물은 마무리 질문도 영역당 팀 밖 횟수에 센다
    _note_two_asks(text, meta)
    return text, how


# ── (2026-11-25 P16-2) 초반 라포·영역 정의의 받는 말 — 리더의 말을 옮기지 않는다 ─────────────────────────────
#   11/25 운영 Lucas: '그냥 그래' → '그냥 그렇다고 말씀하셨습니다.' · 낱말 나열 답 → '{리더 답}, 알겠습니다.' ·
#   영역 정의 답 → 리더의 첫 문장을 그대로 옮기고 '…라고 하셨군요.' 새 방식이 켜져 있을 때만 아래를 쓴다(호출 쪽 routes/diagnoses.py).
RAPPORT_RECV_MAX_EOJEOL = 10       # 라포의 받는 말은 열 어절 이하


def rapport_receive_ok(sentence: str | None, answer: str | None) -> bool:
    """라포의 받는 말로 쓸 수 있는가 — 열 어절 이하 · 들은 말을 전하는 꼴('-다고 말씀하셨습니다')이 아니다 ·
    리더의 답을 옮기지 않았다(이어진 두 어절 이상을 옮기거나 내용 낱말이 둘 이상 겹치면 옮긴 것으로 본다). 아니면 호출자가 고정 받기를 쓴다."""
    from diag_project.services.turn_checks import borrowed_run, receive_shared_words
    s = (sentence or "").strip()
    if not s or len(s.split()) > RAPPORT_RECV_MAX_EOJEOL or _HEARD_RE.search(s) or re.search(r"말씀하셨|하셨다고", s):
        return False
    return borrowed_run(s, answer or "") < 2 and len(receive_shared_words(s, answer or "")) < 2


def build_align_gist_prompt(leader_answer: str, persona_name: str | None, note: str | None = None) -> str:
    ans = re.sub(r"\s+", " ", (leader_answer or "").strip())[-700:]
    return (
        "당신은 리더십 코치입니다. 리더가 이 영역을 어떤 일로 보는지 방금 답했습니다. 그 답을 한마디 요지로 받는 한 문장을 씁니다.\n\n"
        f"[리더의 답]\n{ans}\n\n"
        "[규칙]\n"
        "- 평서문 한 문장, 열다섯 어절 이하.\n"
        "- 리더의 문장을 그대로 옮기지 않는다. 길게 말한 것을 짧은 말로 줄여, 리더가 무엇을 가장 무겁게 보는지만 짚는다.\n"
        "- 리더가 그렇게 말했다고 전하는 꼴로 맺지 않는다. 리더가 그렇게 본다는 뜻으로, 끝은 -군요 또는 -네요 꼴로 맺는다.\n"
        "- 리더가 말하지 않은 내용은 넣지 않는다. 평가·칭찬·짐작을 보태지 않는다.\n"
        "- 묻지 않는다. 앞으로 무엇을 할지 알리지 않는다. 문장을 호칭으로 시작하지 않는다.\n"
        + (f"- 앞서 쓴 문장은 쓸 수 없었다 — {note} 그 점을 고쳐 새로 쓴다.\n" if note else "")
        + "\n출력: 그 한 문장만. 설명이나 따옴표를 붙이지 않는다."
    )


_GIST_NOTES = {"long": "열다섯 어절을 넘었다.", "borrow": "리더의 문장을 그대로 옮겼다.", "heard": "리더가 그렇게 말했다고 전하는 꼴이었다.",
               "question": "묻는 문장이었다.", "praise": "평가나 칭찬이 들어 있었다.", "leak": "쓸 수 없는 낱말이 들어 있었다.", "empty": "문장이 없었다."}


def check_align_gist(sentence: str | None, answer: str | None) -> tuple[bool, str]:
    """(통과, 사유: ok | empty | question | long | heard | borrow | praise | leak)."""
    from diag_project.services.leak_lexicon import find_leaks
    from diag_project.services.output_guard import find_praise, find_state_leak
    from diag_project.services.turn_checks import borrowed_run
    s = (sentence or "").strip()
    if not s:
        return False, "empty"
    if is_question(s):
        return False, "question"
    if len(s.split()) > ALIGN_GIST_MAX_EOJEOL:
        return False, "long"
    if _HEARD_RE.search(s) or re.search(r"(라고|다고)\s*(보|생각)?하셨|말씀하셨", s):
        return False, "heard"
    if borrowed_run(s, answer or "") > ALIGN_GIST_BORROW_MAX:
        return False, "borrow"
    if find_praise(s) or _EVAL_RE.search(s):
        return False, "praise"
    if find_leaks(s, [answer or ""], strict=True) or find_state_leak(s):
        return False, "leak"
    return True, "ok"


async def render_align_gist(llm, *, leader_answer: str | None, persona_name: str | None, trace: list | None = None) -> tuple[str | None, str]:
    """영역 정의 답의 받는 말 — 리더의 문장을 옮기지 않는 한마디 요지 한 문장(열다섯 어절 이하). (문장 | None, 기록 'llm' | 'llm_retry' | 'stub' | 'skip:empty' | 'miss:<사유>').
    확인에서 떨어지면 사유를 넘겨 한 번 다시 쓰고, 그래도 떨어지면 None(호출자가 고정 받기를 쓴다)."""
    from diag_project.services.receive_render import strip_lead_address
    from diag_project.services.turn_checks import fix_leader_address
    if not (leader_answer or "").strip():
        return None, "skip:empty"
    if os.getenv("FM_LLM_STUB"):
        return None, "stub"
    if llm is None:
        return None, "miss:no_llm"
    why, note = "empty", None
    for attempt in (0, 1):
        try:
            out = await llm._generate_with_retry(prompt=build_align_gist_prompt(leader_answer or "", persona_name, note), max_tokens=120,
                                                 thinking_budget=0, call_type="align_gist", temperature=0.4)
        except Exception as e:  # noqa: BLE001
            logger.warning("align gist render failed: %s", e)
            return None, "miss:error"
        ss = [x.strip() for x in split_sentences(clean(out)) if x.strip()]
        s = strip_lead_address(fix_leader_address(ss[0])) if ss else ""
        if s and s[-1] not in ".!?…":
            s += "."
        ok, why = check_align_gist(s, leader_answer)
        if ok:
            return s, ("llm_retry" if attempt else "llm")
        if trace is not None:
            trace.append(["align_gist", why, s[:200]])
        note = _GIST_NOTES.get(why, "쓸 수 없는 문장이었다.")
    return None, f"miss:{why}"


# ── (2026-11-25 P16-4) 코치의 말을 Sonnet 으로 — FM_COACH_MODEL=sonnet (FM_COACH_V2=1 위에서만) ───────────────────────
#   P16-3 비교(11/25 실세션 17곳, 같은 지시문·같은 입력, 다듬기 없음): Sonnet 은 되받으며 시작 3/13(Haiku 9/11) · 말하지 않은 전제 0(Haiku 2) ·
#   라포·영역 정의에서 받는 말만 쓴 것 4/4(Haiku 0/4). 사용자가 대화 모델을 올리는 데 동의했다.
#   Sonnet 이 쓰는 것: 라포의 받는 말 · 영역 정의 답의 받는 말 · 사례 중간 턴 · 마무리 턴. 슬롯 판정·사례 정리·영역 요약은 종전 모델 그대로.
#   지시문은 P16-3 실험의 것(원칙만). 입력은 그 사례의 대화(실험의 대화 전체가 아니다) — 이 영역에서 코치가 한 말 목록과 '덜 들은 것' 줄은 주지 않는다.
#   뒤처리는 최소로 — 남기는 것: 누설 검사 · 말투 검사 · 안쪽 표지 떼기 · 팀의 방식/팀 밖은 사례당 한 번 · 이해 확인 한 문장 스무 어절(한 번 다시 쓰고 그래도 길면 빼기) ·
#   라포·영역 정의에서 질문을 덧붙였으면 받는 말만 남기기 · 닫음 표지(이유 줄은 리더에게 나가지 않는다).
#   하지 않는 것: 앞 절을 코드로 떼기 · 반응 순번 · 청하는 끝/같은 끝맺음/고르기 다시 쓰기 · 평서문 지우기(반응은 모델이 어울릴 때만 붙인다).
#   한 번 다시 쓰는 것: 리더 답을 옮긴 앞 절이 여섯 어절을 넘을 때(떼지 않는다) · 질문 문장이 둘 · 코치 말에 '저희' · 이미 물은 것을 다시 물음.
S_COMMON = (
    "당신은 경험 많은 역량 면접관입니다. 리더와 마주 앉아 말하듯 자연스럽게 말합니다. 조서를 받는 말투가 되지 않게 합니다.\n\n"
    "[공통]\n"
    "- 리더가 한 말을 되풀이하지 않는다. 문장으로도, 질문 앞에 붙는 절로도 옮기지 않는다. 가리켜야 하면 명사구 하나로 가리킨다.\n"
    "- 리더가 말하지 않은 것을 전제로 삼지 않는다. 지금 다루는 일이 아닌 다른 일(앞서 끝난 이야기)의 내용을 끌어오지 않는다. 이미 답한 것을 다시 묻지 않는다.\n"
    # (2026-12-02 P22-A2) 전제 없이 묻기 — 원칙만(예시 문장 없음)
    "- 리더가 말하지 않은 다음 행동이나 사건을 있었던 것으로 깔고 묻지 않는다. 있었는지 모르는 것은 있었다고 가정하지 않고, 리더가 실제로 말한 대목에서 출발해 묻는다.\n"
    "- 코치가 할 말만 쓴다. 설명·머리말·번호·따옴표·괄호를 붙이지 않는다. 이 안내의 문구를 코치의 말에 옮겨 적지 않는다.\n\n"
)
S_CLOSE_LINE = "- 이 일에 대해 충분히 들었으면 질문 대신 [닫음] 이라고 쓰고 이유를 한 줄로 적는다.\n"
# (2026-12-07 P24-3 A) 1차 샘플 방식 — 사례 안 턴은 [받는 말 한 문장] + [질문]. 받는 말은 리더가 방금 말한 상황의 무게·어려움에 반응한다.
#   예시 문장은 넣지 않는다(베낀다) — 원칙만. 종전의 '반응이 있었으면 이번에는 질문만'·앞 절 여섯 어절 다시 쓰기는 이 경로에서 뺐다.
# (2026-12-09 P25 A-1·3·5) 12/9 실세션 — 사용자가 받는 말에서 짚은 것: 문맥과 맞지 않는 내용 · AI 가 쓰기에 어색한 표현 · 영역마다 되풀이되는 멘트.
#   ① 공감하는 말은 리더가 그 답에서 실제로 말한 어려움에만 붙인다 — 답에 그런 대목이 있는지는 코드가 보고(hardship_said), 지시문을 둘 중 하나로 조립한다
#      (어려움이 있는 답: 그 어려움에 반응 · 없는 답: 답의 한 가지를 말하듯 받는 말). 없는 답에 공감 지시를 주면 없는 어려움을 지어 붙였다
#      (평가 항목을 제안했다는 답에 '조심스러우셨겠습니다').
#   ② 코치 자신의 감각·감정·기억을 말하는 꼴은 쓰지 않는다(self_sense). 종전 지시문의 '헤아리는 말로 쓴다'는 그 낱말이 그대로 나와('헤아려집니다') 뺐다.
#   ③ 받는 말과 질문은 다른 문장.
_RECV_COMMON_LINES = (
    "  · 코치 자신의 감각이나 감정, 기억을 말하지 않는다 — 코치에게 무엇이 들렸다, 보인다, 그려진다, 남는다, 전해졌다, 느껴진다, 마음이 쓰인다, "
    "기억하겠다는 뜻의 말은 쓰지 않는다. 리더가 한 일이나 겪은 상황만 말한다.\n"
    "  · 리더가 아닌 사람(팀원·상대)의 속마음을 단정하지 않는다. 리더 본인이 한 일, 겪은 상황에만 반응한다.\n"
    "  · 받는 말은 마침표로 맺은 한 문장이다. 질문 앞에 절로 이어 붙이지 않는다.\n"
    # (P24-4 3 → P25 A-4) 되풀이는 '세 번 연달아 같은 꼴'만 막는다 — 입력의 [이번 받는 말에 쓰지 않을 꼴](recv_avoid_block)
    "  · 입력에 [이번 받는 말에 쓰지 않을 꼴]이 있으면 그 끝맺음으로 쓰지 않는다.\n"
)
RECV_HARD_LINES = (
    "- 받는 말: 리더가 방금 답에서 직접 말한 어려움(반대·압박·실패·부담 같은 것)에 반응하는 한 문장. 열다섯 어절 이하.\n"
    "  · 리더가 말한 그 어려움에만 반응한다. 리더가 말하지 않은 어려움이나 마음을 보태지 않는다.\n"
    "  · 리더가 쓴 낱말을 옮기지 않는다(리더의 내용 낱말은 많아야 셋). 들은 내용을 간추리지 않고, 뜻을 풀이하지 않고, 값을 매기지 않는다.\n"
    "  · 리더의 마음을 사실처럼 단정해 맺지 않는다 — 그랬겠다는 짐작의 끝맺음으로 쓴다. 리더가 한 일의 솜씨나 빠르기를 두고 어떠했다고 말하지 않는다.\n"
    + _RECV_COMMON_LINES
)
RECV_PLAIN_LINES = (
    "- 받는 말: 리더가 방금 답에서 한 일 가운데 한 가지를 집어, 말하듯 짧게 받는 한 문장. 열 어절 이하.\n"
    "  · 리더의 방금 답에는 어려움·반대·압박·실패를 말한 대목이 없다. 어려웠겠다거나 부담됐겠다는 식으로, 답에 없는 어려움이나 마음을 지어 붙이지 않는다.\n"
    "  · 리더가 그 한 가지를 했다는 것을 알아차렸다는 끝맺음(-셨군요, -시네요)으로 맺는다. 그 한 가지를 가리키는 데 필요한 낱말만 쓴다"
    "(리더의 내용 낱말은 많아야 셋). 간추리거나 뜻을 풀이하거나 값을 매기지 않는다.\n"
    + _RECV_COMMON_LINES
)
S1_RECV_LINES = RECV_HARD_LINES      # 종전 이름 — 어려움을 말한 답의 받는 말 지시
_RECV_SLOT = "{recv_lines}"
S_KIND = {
    "mid": (
        "[이번 턴 — 지금 다루는 일의 중간]\n"
        "- 마주 앉은 사람의 말을 듣고 있다는 것이 드러나게, 두 토막을 쓴다: 받는 말 한 문장, 이어서 질문 한 문장.\n"
        + _RECV_SLOT
        + "- 질문은 리더가 방금 한 답의 구체적인 대목 하나를 짚어 이야기를 청한다.\n"
        + ONE_ASK_LINE
        + "- 그다음에 물을 것: 리더의 판단, 사람(팀원·상대)과의 과정, 결과의 크기, 그 방식이 팀에 남았는지 — "
        "이 가운데 지금까지 가장 덜 드러난 것.\n"
        "- 수준 기준은 코치만 보는 자료다. 수준 이름이나 하위역량 이름은 말하지 않는다.\n"
    ),
    "wrap": (
        "[이번 턴 — 지금 다루는 일의 마무리]\n"
        "- 두 토막을 쓴다: 받는 말 한 문장, 이어서 확인 질문 한 문장.\n"
        + _RECV_SLOT
        + "- 질문은 아직 확인되지 않은 것 하나를 짧게 묻는다. 물음은 하나다.\n"
        "- 묻지 않는 것: 리더가 없다거나 하지 않았다고 답한 것 · 기억나지 않는다거나 모른다고 답한 것 · 이 일에서 이미 물은 것(바로 앞 질문과 같은 것 포함) · "
        "일어나지 않은 일을 가정한 것.\n"
        "- 하나만 더 확인하겠다고 알리는 말과 이해한 것을 간추린 문장은 넣지 않는다. 받는 말과 질문, 이 두 문장만 쓴다.\n"
        "- 수준 기준은 코치만 보는 자료다. 수준 이름이나 하위역량 이름은 말하지 않는다.\n"
        "- 물을 것이 없으면 [닫음] 이라고만 쓴다.\n"
    ),
    "rapport": (
        "[이번 턴 — 본론에 들어가기 전의 가벼운 대화]\n"
        "- 리더가 방금 한 말을 옮기지 않고, 사람답게 가볍게 받는 말만 쓴다. 열 어절 이하.\n"
        "- 짧고 퉁명스러운 답에도 자연스럽게 받는다.\n"
        # (2026-12-03 P23-A4) 답이 어떠했는지 값을 매기지 않는다
        "- 리더의 답이 어떠했는지 값을 매기지 않는다. 답이 짧다거나 분명하다거나 좋다는 말을 하지 않는다.\n"
        "- 받는 말 뒤에는 입력의 [이어질 질문]이 그대로 붙는다. 그 질문은 쓰지 않는다. 다른 질문도 하지 않는다.\n"
    ),
    "align": (
        "[이번 턴 — 영역 정의 답을 받는 말]\n"
        "- 리더가 이 영역을 어떤 일로 보는지 방금 답했다. 그 정의를 그대로 옮기지 않고 요지를 한마디로 받는 한 문장을 쓴다. 열다섯 어절 이하.\n"
        "- 받는 말 뒤에는 정해진 안내와 첫 질문이 따로 붙는다. 질문이나 안내는 쓰지 않는다.\n"
    ),
}
RETRY_NOTES.update({
    "jeohui": "앞서 쓴 말에 '저희'라는 낱말이 있었다. 코치는 리더의 팀을 가리킬 때 그 낱말을 쓰지 않는다.",
    "front_long": "앞서 쓴 질문은 리더의 답을 길게 옮긴 절로 시작했다. 그 절 없이 묻는 말로 시작하고, 가리켜야 하면 명사구 하나로 가리킨다.",
    "register": "앞서 쓴 말은 코치의 말투와 어긋났다. 말투를 지켜 다시 쓴다.",
    "leak": "앞서 쓴 말에는 리더에게 하지 않는 안쪽 낱말이 들어 있었다. 그 낱말 없이 다시 쓴다.",
    "empty": "앞서 쓴 것에는 쓸 수 있는 문장이 없었다.",
    "no_question": "앞서 쓴 것에는 질문이 없었다. 질문 하나를 쓴다.",
    "closed_tag": "이 턴에는 닫음 표지를 쓸 수 없다. 질문 하나를 쓴다.",
    # (2026-12-03 P23-A1) 지시문 조각이 문장 가운데에 끼어 있어 떼고 나니 문장이 성립하지 않았다
    "eval": "앞서 쓴 말은 리더의 답이 어떠했는지 값을 매겼다. 평가하지 않고 가볍게 받는 말만 쓴다.",
    "assert": "앞서 쓴 말은 리더가 한 말을 사실로 단정해 되돌려 주었다. 단정하지 않고 알아차렸다는 느낌의 끝맺음으로 다시 쓴다.",
    "instr_leak": "앞서 쓴 말에는 코치가 받은 안내의 문구가 괄호로 섞여 있었다. 리더에게 할 말만, 괄호 없이 온전한 문장으로 다시 쓴다.",
    # (2026-12-07 P24-3 A) 받는 말
    "no_recv": "앞서 쓴 것에는 받는 말이 없었다. 질문 앞에 받는 말 한 문장을 쓴다.",
    "recv_many": "앞서 쓴 것은 질문 앞의 말이 두 문장 이상이었다. 받는 말은 한 문장만 쓴다.",
    "recv_long": "앞서 쓴 받는 말이 길었다. 열다섯 어절 이하로 쓴다.",
    "recv_copy": "앞서 쓴 받는 말은 리더의 낱말을 여럿 옮겨 들은 내용을 간추렸다. 리더의 낱말을 옮기지 않고 그 상황의 무게에만 반응한다.",
    "recv_eval": "앞서 쓴 받는 말은 값을 매겼거나 리더의 마음·솜씨를 단정했다. 평가하거나 단정하지 않고 그 상황의 어려움에만 반응한다.",
    "recv_other": "앞서 쓴 받는 말은 리더가 아닌 사람의 속마음을 단정했다. 리더 본인이 겪은 상황에만 반응한다.",
    "recv_repeat": "앞서 쓴 받는 말의 표현은 이 영역에서 이미 두 번 썼다. 다른 표현으로 쓴다.",
    "recv_same_end": "앞서 쓴 받는 말은 바로 앞 받는 말과 끝맺음이 같았다. 다른 끝맺음으로 쓴다.",
    # (2026-12-09 P25 A)
    "recv_run": "앞서 쓴 받는 말은 바로 앞 두 번의 받는 말과 같은 꼴로 끝났다. 이번에는 다른 끝맺음으로 쓴다.",
    "recv_self": "앞서 쓴 말은 코치 자신의 감각이나 감정, 기억을 말했다. 코치에게 무엇이 들렸거나 보이거나 남았다는 말 없이, 리더가 한 일이나 겪은 상황만 말한다.",
    "recv_invent": "앞서 쓴 받는 말은 리더의 답에 없는 어려움이나 마음을 지어 붙였다. 리더가 방금 답에서 한 일 한 가지를 그대로 짧게 받는 말로 쓴다.",
    "recv_glued": "앞서 쓴 것은 받는 말이 질문 앞에 절로 붙어 한 문장이 됐다. 받는 말은 마침표로 맺고, 질문은 따로 한 문장으로 쓴다.",
    "recv_neg": "앞서 쓴 받는 말은 부정이 겹쳐 뜻이 뒤집혔다. 부정을 겹치지 않고 쉬운 말로 쓴다.",
    "long_sent": "앞서 쓴 것에는 한 문장이 지나치게 길었다. 받는 말 한 문장과 질문 한 문장으로 짧게 나눠 쓴다.",
    "self": "앞서 쓴 말은 코치 자신의 감각이나 감정, 기억을 말했다. 그런 말 없이 가볍게 받는 말만 쓴다.",
})


_RECV_END_RE = re.compile(r"(군요|네요)[.!…~]*$")
_GUNYO_END_RE = re.compile(r"군요[.!…~]*$")

# ── (2026-12-03 P23-3) 합쇼체 코치(Jessica·Daniel·Lucas)의 받는 말 — 라포·영역 정의 두 자리 ──────────────────────────────
#   P22-A5 에서 받는 말의 '-군요'를 합쇼체로 바꾸자 리더가 한 말을 단정으로 되돌려 주는 문장이 됐다(p23d Daniel: '교육팀장이십니다.', '…일로 보고 계십니다.').
#   이 두 자리에 한해 '-시군요 / -계시는군요'를 쓰고, 단정 꼴(높임 '-시-' + 합쇼체 평서 끝)은 쓰지 않는다. 사례 안 질문·마무리 턴·고정 안내는 합쇼체 그대로다.
_RECV_ASSERT_RE = re.compile(r"(십니다|셨습니다)[.!…~]*$")
_ASSERT_TO_GUNYO: tuple[tuple[str, str], ...] = (          # 품사를 가리지 않아도 되는 꼴만 — 그 밖의 '-십니다'는 다시 쓰게 한다
    (r"이십니다", "이시군요"), (r"계십니다", "계시는군요"), (r"보십니다", "보시는군요"), (r"셨습니다", "셨군요"),
)
RECV_SOFT_LINE = ("- 받는 말은 리더가 한 말을 사실로 단정해 되돌려 주는 문장으로 맺지 않는다. 알아차렸다는 느낌의 끝맺음(-시군요, -계시는군요)으로 맺는다. "
                  "이 받는 말에 한해 그 끝맺음을 쓸 수 있다.\n")


def recv_assert(sentence: str | None) -> bool:
    """받는 말이 리더의 말을 단정으로 되돌려 주는 꼴인가 — 평서문이 높임 '-시-' + 합쇼체 끝('…이십니다.', '…보고 계십니다.', '…하셨습니다.')."""
    return any(x.strip() and not is_question(x) and _RECV_ASSERT_RE.search(x.strip()) for x in split_sentences(sentence or ""))


def soften_assert(sentence: str | None) -> str:
    """단정 꼴의 받는 말을 '-군요' 꼴로 — 표에 있는 끝만 바꾼다('교육팀장이십니다.' → '교육팀장이시군요.'). 표에 없으면 그대로 둔다(호출자가 다시 쓰게 한다)."""
    out = []
    for x in split_sentences(sentence or ""):
        x = x.strip()
        if x and not is_question(x) and _RECV_ASSERT_RE.search(x):
            for pat, rep in _ASSERT_TO_GUNYO:
                y = re.sub(pat + r"(?P<p>[.!…~]*)$", lambda m, rep=rep: rep + (m.group("p") or "."), x)
                if y != x:
                    x = y
                    break
        if x:
            out.append(x)
    return " ".join(out)


# (2026-12-03 P23-3) 받는 말의 조각 문장 — 맺은 문장 뒤에 쉼표로 서술어 없는 토막이 붙은 꼴(p23d Ella 라포: '…이시군요, 팀원분들과 함께요.')
_RECV_HEAD_END_RE = re.compile(r"(군요|네요|니다|[어아여해세]요|지요|죠)$")
_FRAG_TAIL_RE = re.compile(r"(함께|같이|까지|부터|에서|에게|한테|으로|처럼|보다|이랑|마다|[가-힣](은|는|도|만|에|로|와|과|랑|을|를|의))요?[.!…~]*$")


# (2026-12-03 P23-4) '-군요/-네요'로 맺은 받는 말 뒤에 쉼표로 고맙다는 말만 덧붙은 꼴(p23r Ella: '교육팀을 이끌고 계시군요, 감사해요.') — 무엇이 고마운지 없다
_THANKS_TAIL_RE = re.compile(r"^(?:정말\s*|참\s*)?(?:감사해요|감사합니다|감사드려요|감사드립니다|고마워요|고맙습니다)[.!…~]*$")
_NOTICE_HEAD_END_RE = re.compile(r"(군요|네요)$")


def drop_fragment_tail(sentence: str | None) -> tuple[str, int]:
    """받는 말 한 문장에서, 맺은 문장 뒤에 쉼표로 붙은 서술어 없는 토막을 뗀다. (결과, 뗀 수) — 앞 토막이 맺은 문장이 아니면 손대지 않는다.
    (P23-4) 알아차렸다는 꼴('-군요/-네요') 뒤에 고맙다는 말만 덧붙은 토막도 뗀다."""
    from diag_project.services.output_guard import is_broken_sentence
    out, n = [], 0
    for x in split_sentences(sentence or ""):
        x = x.strip()
        m = re.match(r"^(?P<head>.+?)[,，]\s*(?P<tail>[^,，]+)$", x) if x and not is_question(x) else None
        if m and _RECV_HEAD_END_RE.search(m.group("head").strip()):
            tail = m.group("tail").strip()
            if (len(tail.split()) <= 4 and (_FRAG_TAIL_RE.search(tail) or is_broken_sentence(tail))) or (
                    _NOTICE_HEAD_END_RE.search(m.group("head").strip()) and _THANKS_TAIL_RE.match(tail)):
                x, n = m.group("head").strip() + ".", n + 1
        if x:
            out.append(x)
    return " ".join(out), n


def fit_register(persona_name: str | None, text: str | None, *, keep_gunyo: bool = False) -> str:
    """(2026-12-02 P22-A5) 합쇼체 코치(Jessica·Daniel) — 코치 말의 평서문이 '-군요'·'-네요'로 끝나면 합쇼체로 바꾼다(어미표 — persona_register).
    질문 문장과 다른 코치의 말은 건드리지 않는다. 바꿀 수 없는 문장은 그대로 둔다.
    keep_gunyo — (2026-12-03 P23-3) 라포·영역 정의의 받는 말 자리에서는 '-군요'로 맺은 문장을 그대로 둔다('-네요'만 바꾼다)."""
    from diag_project.services.persona_register import _formalize_sentence, register_of
    if not text or register_of(persona_name) != "formal":
        return text or ""
    out = []
    for x in split_sentences(text):
        x = x.strip()
        if x and not is_question(x) and _RECV_END_RE.search(x) and not (keep_gunyo and _GUNYO_END_RE.search(x)):
            x = _formalize_sentence(x) or x
        if x:
            out.append(x)
    return " ".join(out)


# ── (2026-12-07 P24-3 A) 받는 말 검사 — 사례 안 턴·넘어가는 턴의 받는 말 한 문장 ─────────────────────────────────────────
#   길이(열다섯 어절) · 간추림(리더의 내용 낱말 넷 이상) · 값 매김 · 리더가 아닌 사람의 속마음 단정 · 같은 표현 영역당 두 번까지 · 연달아 같은 끝맺음.
#   걸리면 한 번 다시 쓴다. 다시 쓴 뒤에도 값 매김·남의 속마음 단정이 남으면 받는 말을 떼고 질문만 낸다(그 밖은 그대로 내고 기록한다).
RECV_MAX_EOJEOL = 15
RECV_COPY_MAX = 3
# (2026-12-11 P26-12 2) 5점 척도의 기준 — 리더의 한 문장(내용 낱말 넷 이상)을 60% 이상 옮겼을 때 · 열두 어절을 넘을 때만 걸린다
RECV_MAX_EOJEOL_S5 = 12
RECV_COPY_RATIO_S5 = 0.6
RECV_COPY_MIN_CHUNKS = 4
RECV_AREA_MAX = 2
_RECV_FAMILY: tuple[tuple[str, str], ...] = (
    ("쉽지않", r"쉽지\s*(?:는\s*|만은\s*)?않"), ("가볍지않", r"가볍지\s*(?:는\s*|만은\s*)?않"), ("만만치않", r"만만치\s*않|만만하지\s*않"),
    ("남", r"남(?:습니다|아요|네요|는군요|았습니다|았어요)[.!…~]*$"), ("그려", r"그려(?:집니다|져요|지네요|졌습니다|졌어요)[.!…~]*$"),
)
_RECV_GUESS_END_RE = re.compile(r"겠(?:습니다|어요|네요|군요|지요|죠)[.!…~]*$")
_OTHER_SUBJ = (r"(?:팀원|직원|구성원|상대|동료|후배|선배|상사|담당자|부서장|본부장|임원|대표|고객|거래처|그분|그\s*분|그\s*사람|당사자"
               r"|반장|조장|파트장|과장|차장|부장|대리|사원|주임|매니저|실장|신입)(?:님)?(?:분)?(?:들)?"
               r"(?:은|는|이|가|도|께서는|께서도|으로서는|로서는|\s*입장에서는)(?=\s|,)")
_OTHER_FEEL = r"(?:서운|섭섭|억울|답답|불안|속상|힘들|힘드|당황|난감|부담|불편|걱정|두려|무서|화가|화났|언짢|아쉬|막막|기뻐|기뻤|뿌듯|고마|든든|안심|안도|한시름|후련|상처|마음)"
_OTHER_GUESS = r"(?:(?<![셨시])겠(?:습니다|어요|네요|군요|지요|죠)|(?<![셨시])을\s*(?:것|듯|겁니다|거예요|테)|(?<!셨)던\s*것\s*같)"
_RECV_OTHER_RE = re.compile(_OTHER_SUBJ + r"[^.?!]{0,24}?" + _OTHER_FEEL + r"[^.?!]{0,10}?" + _OTHER_GUESS)


# ── (2026-12-09 P25 A-1) AI 가 쓰기에 어색한 표현 — 코치 자신의 감각·감정·기억을 말하는 꼴 ─────────────────────────────────────
#   12/9 실세션(Lucas 5영역): '귀에 남습니다', '눈에 선합니다', '눈에 그려집니다', '마음이 쓰입니다', '또렷하게 남았습니다', '기억에 남습니다',
#   '헤아려집니다' 같은 말이 받는 말·넘어가는 턴에 거듭 나왔다. 코치의 모든 말에서 본다(self_sense). 걸리면 한 번 다시 쓰고, 남으면 그 문장을 뗀다.
#   높임 '-시-'가 붙어 리더의 마음을 말한 꼴('마음이 쓰이셨겠습니다')과 리더가 남에게 한 일('사정을 헤아려 주셨군요')은 아니다.
_SELF_SENSE_RE = re.compile(
    # '기억에 남는 장면이 있습니까'처럼 리더에게 묻는 말은 아니다 — 코치에게 남았다고 맺거나 잇는 꼴만
    r"(?:귀|기억|인상|마음|가슴|머리)(?:에|속에)\s*(?:오래\s*|깊이\s*|또렷이\s*|또렷하게\s*)?남(?:습니다|아요|네요|는군요|았습니다|았어요|을\s|겠|는데|아서)"
    r"|귀에\s*(?:들어왔|들어옵|들어와요|들어오네|박히|박혔|쏙|맴돌|꽂)|눈에\s*(?:선합|선해요|선하네|선했|그려집|그려져|그려졌|그려지네|밟힙|밟혀)"
    r"|눈앞에\s*(?:그려집|그려져|그려졌|선합|선해)"
    r"|마음이\s*쓰(?:입니다|여요|이네요|이는군요|였습니다|였어요)|마음에\s*(?:와\s?닿|걸립|걸려요|새겨)|가슴(?:에|이|을|속)(?=\s|$)"
    r"|기억해\s*두겠|기억하겠|여운이\s*(?:남|깁)|또렷(?:하게|이|히)\s*(?:남았|남습|남아|들렸|들립|전해졌|전해집|그려집|그려졌)"
    r"|새겨\s*(?:두겠|듣겠|놓겠|둘게|들을게)|헤아려\s*(?:집니다|져요|지네요|졌습니다|졌어요|봅니다|봐요|보게|보면|볼\s)|헤아리게\s*됩"
    r"|와\s?닿(?:습니다|아요|네요|았습니다|았어요)|뭉클|찡하|찡합")
# 받는 말 자리(사례 안 받는 말 · 넘어가는 턴의 한마디 · 마지막 답을 받는 말)에서만 보는 끝맺음 — 코치에게 무엇이 남았다·전해졌다·들렸다·느껴진다·그려진다
#   ('…대목이 남습니다', '잘 전해졌습니다', '분명하게 들렸습니다', '크게 느껴집니다'). 영역 마무리의 '잘 들었습니다'는 아니다.
_SELF_PERCEIVE_END_RE = re.compile(
    r"(?:남습니다|남아요|남네요|남는군요|남았습니다|남았어요|전해졌습니다|전해집니다|전해져요|전해졌어요|전해\s*들었습니다|전해\s*들었어요"
    r"|들렸습니다|들립니다|들려요|들렸어요|들어왔습니다|들어왔어요|느껴집니다|느껴져요|느껴졌습니다|느껴졌어요|그려집니다|그려져요|그려졌습니다|그려졌어요)[.!…~]*$")


def self_sense(text: str | None, *, recv: bool = False) -> bool:
    """코치 자신의 감각·감정·기억을 말하는 꼴이 있는가. recv — 받는 말 자리: 평서문이 '…남습니다/전해졌습니다/들렸습니다/느껴집니다' 로 끝나는 꼴도 본다."""
    for x in split_sentences((text or "").replace("\n", " ")):
        x = x.strip()
        if not x:
            continue
        if _SELF_SENSE_RE.search(x) or (recv and not is_question(x) and _SELF_PERCEIVE_END_RE.search(x)):
            return True
    return False


def drop_self_sense(text: str | None, *, recv: bool = False) -> tuple[str, int]:
    """그 꼴이 든 평서문을 뗀다(질문 문장은 건드리지 않는다). (결과, 뗀 문장 수)."""
    out, n = [], 0
    for x in split_sentences((text or "").replace("\n", " ")):
        x = x.strip()
        if not x:
            continue
        if not is_question(x) and self_sense(x, recv=recv):
            n += 1
            continue
        out.append(x)
    return " ".join(out).strip(), n


# ── (P25 A-3) 문맥에 맞는 받는 말 — 공감하는 말은 리더가 그 답에서 실제로 말한 어려움·반대·압박·실패·부담에만 ───────────────────────────
#   리더의 방금 답에 그런 대목이 있는지를 낱말로 본다(hardship_said). 없으면 지시문이 '답의 한 가지를 받는 말'로 바뀌고,
#   그래도 받는 말이 어려움·마음을 짐작하면(recv_invent) 한 번 다시 쓰고, 남으면 받는 말을 뗀다.
_HARD_SAID_RE = re.compile(
    r"어려(?:웠|움|워)|어렵(?:다|게|고|습)|힘들|힘든|힘겨|버거|벅찼|벅차|부담|압박|압력|재촉|독촉"
    r"|반대|반발|이의|우려|걱정|불만|항의|거절|거부|갈등|마찰|충돌|엇갈|부딪|맞서|대립|반론|되물|문제를?\s*제기"
    r"|(?:의견|생각|목표|입장|방식)(?:이|가|도)?\s*(?:크게\s*)?(?:달랐|달라|갈렸|갈리|갈려|나뉘|제각각)|원활하지\s*않"
    r"|실패|무산|좌절|못\s*미치|미치지\s*못|미달|차질|틀어|어긋|꼬이|꼬였|막히|막혔|지연(?:됐|되|될|이\s*생)|늦어|밀리|밀렸|밀릴|밀려|촉박|빠듯|급박|급하게|갑자기|갑작"
    r"|부족|모자라|모자랐|낮아|낮았|저조|떨어졌|떨어져|떨어진|삭감|깎이|깎였"
    r"|낯설|불편|서툴|혼란|혼선|난감|곤란|막막|당황|답답|속상|서운|억울|불안|긴장|초조|조급|아쉬워|아쉬움|꺼리|꺼려|주저|망설|고민"
    r"|피로|피곤|지치|지쳤|지친|소진|스트레스|번아웃|의욕이|가라앉|침체|무기력"
    r"|받아들이기\s*어려|수긍하지|납득하지|인정받지\s*못|공정하지"
    r"|문제(?:가\s*(?:생|있|됐|발생)|였|를\s*제기)|위기|비상|사고|장애|고장|오류|실수|누락|민원|불신|거리가\s*있|의견을\s*(?:잘\s*)?내지\s*않|말이\s*없"
    r"|겹쳐|겹쳤|겹친|몰려|몰렸|몰린|몰리|한꺼번에|쉽지\s*않|만만치|되돌아가|포기|그만두")
_RECV_FEEL_RE = re.compile(
    r"부담|쉽지\s*(?:는\s*|만은\s*)?않|어려(?:우|웠|움|운)|어렵|힘드|힘들|만만치|만만하지|가볍지|무거|무겁|조심스러|신경|마음|막막|답답|난감|곤란"
    r"|긴장|걱정|고민|망설|조급|초조|불안|편치|애를|애쓰|애먹|고생|수고|손이\s*많이|품이|진땀|고단|속이|한시름|뿌듯|보람|기쁘|기뻤|든든|후련|안도"
    r"|아쉬|서운|속상|버거|벅차|지치|피로|낯선|낯설|당황|압박|책임이")
# 짐작으로 맺는 꼴 — '-겠-' 은 앞 글자가 높임·과거·있다/없다/않다일 때만('쉽지 않으셨겠습니다', '많았겠습니다'). '알겠습니다', '듣겠습니다'(뜻을 밝히는 말)는 아니다.
_RECV_GUESS_RE = re.compile(
    r"법합니다|법해요|법도\s*합니다|듯합니다|듯해요|듯싶|것\s*같(?:습니다|아요|네요)"
    r"|[을ㄹ]\s*(?:것입니다|겁니다|거예요)|텐데|으리라|(?<=[가-힣])리라(?=\s|$)|모양입니다|모양이에요")
_GET_RE = re.compile(r"(?P<c>[가-힣])겠(?:습니다|어요|네요|군요|지요|죠|다는|다고)")


def _guess_get(text: str | None) -> bool:
    """짐작의 '-겠-' 이 있는가 — '겠' 앞 글자가 '시·있·없·않' 이거나 ㅆ 받침(셨·았·었·였·했·컸 …)일 때."""
    for m in _GET_RE.finditer(text or ""):
        c = m.group("c")
        if c in "시있없않" or (ord(c) - 0xAC00) % 28 == 20:
            return True
    return False


def hardship_said(answer: str | None) -> bool:
    """리더의 답에 어려움·반대·압박·실패·부담을 말한 대목이 있는가(낱말 기준)."""
    return bool(_HARD_SAID_RE.search(answer or ""))


def recv_invent(recv: str | None, answer: str | None, *, strict: bool = False) -> bool:
    """받는 말이 리더의 답에 없는 어려움이나 마음을 지어 붙였는가 — 답에 어려움을 말한 대목이 없는데 받는 말이 짐작으로 맺거나 어려움·마음을 말한다.
    받는 말의 그 낱말이 리더의 답에 그대로 있으면(리더가 한 말을 받은 것) 지어 붙인 것으로 보지 않는다.
    strict — 넘어가는 턴의 한마디: 리더가 어려움을 말한 답이어도 짐작하는 말은 붙이지 않는다(답의 한 가지를 받는 꼴만)."""
    r = (recv or "").strip()
    if not r or (hardship_said(answer) and not strict):
        return False
    if _RECV_GUESS_RE.search(r) or _guess_get(r):
        return True
    return any(m.group(0) not in (answer or "") for m in _RECV_FEEL_RE.finditer(r))


# ── (P25 A-5) 깨진 받는 말 — 받는 말이 질문 앞 절로 붙은 한 문장 · 마흔 어절을 넘는 문장 · 부정이 겹친 꼴 ───────────────────────────────
#   12/9 실세션: '…쉽지 않으셨을 텐데, … 부담도 있으셨을 것 같습니다만 일대일 자리에서 … 어떻게 말씀하셨습니까?'(한 문장 39어절) ·
#   '…마음이 편치만은 않았을 것 같지 않습니다.'
SENT_MAX_EOJEOL = 40
_GLUE_RE = re.compile(r"(?:텐데|니다만|겠지만|같은데|겠는데|테지만|법한데|듯한데)[,，]?\s+")
_DOUBLE_NEG_RE = re.compile(r"(?:않|못)[가-힣]{0,5}(?:\s*것)?\s*같지\s*(?:는|도|만은)?\s*않|않지\s*(?:는|도|만은)?\s*않|않[가-힣]{0,4}지\s*(?:는|만은)\s*않"
                            r"|없지\s*(?:는|도|만은)?\s*않[가-힣]{0,6}\s*(?:것\s*)?같지\s*않")


def double_negative(sentence: str | None) -> bool:
    """부정이 겹쳐 뜻이 뒤집힌 꼴인가('않았을 것 같지 않습니다')."""
    return bool(_DOUBLE_NEG_RE.search(sentence or ""))


def long_sentence(text: str | None, max_eojeol: int = SENT_MAX_EOJEOL) -> bool:
    return any(len(x.split()) > max_eojeol for x in split_sentences((text or "").replace("\n", " ")) if x.strip())


def recv_glued(text: str | None) -> bool:
    """받는 말이 따로 맺히지 않고 질문 앞에 절로 붙었는가 — 질문 앞에 평서문이 없고, 질문 문장 안에 짐작·양보로 잇는 말('…텐데,', '…습니다만')이 있다."""
    if recv_of(text):
        return False
    q = next((x.strip() for x in split_sentences((text or "").replace("\n", " ")) if x.strip() and is_question(x)), "")
    m = list(_GLUE_RE.finditer(q))
    return bool(m) and bool(_RECV_FEEL_RE.search(q[:m[-1].end()]) or _RECV_GUESS_RE.search(q[:m[-1].end()]) or _guess_get(q[:m[-1].end()]))


def unglue(text: str | None) -> str | None:
    """질문 앞에 붙은 받는 말 절을 뗀다 — 마지막 잇는 말 뒤의 질문만 남긴다. 남는 질문이 네 어절에 못 미치면 None(그대로 둔다)."""
    sents = [x.strip() for x in split_sentences((text or "").replace("\n", " ")) if x.strip()]
    i = next((k for k, x in enumerate(sents) if is_question(x)), None)
    if i is None:
        return None
    m = list(_GLUE_RE.finditer(sents[i]))
    if not m:
        return None
    rest = sents[i][m[-1].end():].strip()
    if len(rest.split()) < 4:
        return None
    return " ".join(sents[:i] + [rest] + sents[i + 1:]).strip()


def _chunks(text: str | None) -> set[str]:
    from diag_project.services.output_guard import _content_chunks
    return {c for c in _content_chunks(text or "") if len(c) >= 2}


def recv_of(text: str | None) -> list[str]:
    """코치 턴에서 첫 질문 앞의 평서문들(받는 말 자리)."""
    out: list[str] = []
    for x in split_sentences((text or "").replace("\n", " ")):
        x = x.strip()
        if not x:
            continue
        if is_question(x):
            break
        out.append(x)
    return out


_END_FORMS: tuple[tuple[str, str], ...] = (          # (P25 A-4) 끝맺음의 꼴 — 짐작 꼴은 _RECV_GUESS_END_RE 가 먼저 본다
    ("군요", r"군요$"), ("네요", r"네요$"), ("듯", r"듯(?:합니다|해요|싶습니다|싶어요)$"), ("법", r"법(?:합니다|해요)$"),
    ("같", r"같(?:습니다|아요)$"), ("것", r"(?:것입니다|겁니다|거예요)$"),
)


_WILL_END_RE = re.compile(r"(?:듣|알|보|하|가|여쭙|묻|드리|두|짚|살피)겠(?:습니다|어요)$")


def recv_end_key(recv: str | None) -> str:
    """받는 말의 끝맺음 갈래 — 짐작 꼴('-겠습니다/-겠어요')은 '겠', '…남습니다'·'…그려집니다'는 그 이름,
    (P25) 알아차린 꼴('-군요', '-네요')과 그 밖의 짐작 꼴('듯', '법', '같', '것')도 갈래로 묶는다. 그 밖은 마지막 어절."""
    t = re.sub(r"[.!?…~\s]+$", "", recv or "")
    if _RECV_GUESS_END_RE.search(t) and not _WILL_END_RE.search(t):      # (P25) '두고 듣겠습니다'·'알겠습니다'는 뜻을 밝히는 말 — 짐작 꼴로 세지 않는다
        return "겠"
    for name, pat in _RECV_FAMILY[3:]:
        if re.search(pat, t):
            return name
    for name, pat in _END_FORMS:
        if re.search(pat, t):
            return name
    w = t.split()
    return w[-1] if w else ""


def recv_keys(recv: str | None) -> set[str]:
    """같은 표현을 세는 열쇠 — 표현 갈래(쉽지 않…, 가볍지 않…, …남습니다 등)와 마지막 어절."""
    t = re.sub(r"[.!?…~\s]+$", "", recv or "")
    keys = {name for name, pat in _RECV_FAMILY if re.search(pat, t)}
    w = t.split()
    if w:
        keys.add("끝:" + w[-1])
    return keys


def recv_forms(recv: str | None) -> set[str]:
    """(P25 A-4) '같은 꼴'을 가리는 열쇠 — 끝맺음 갈래(recv_end_key)와 표현 갈래(쉽지 않…, 가볍지 않…, 만만치 않…)."""
    t = re.sub(r"[.!?…~\s]+$", "", recv or "")
    out = {name for name, pat in _RECV_FAMILY[:3] if re.search(pat, t)}
    k = recv_end_key(t)
    if k:
        out.add("끝:" + k)
    return out


def recv_run(recv: str | None, prior: list[str] | None) -> set[str]:
    """(P25 A-4) 이 받는 말이 바로 앞 두 번의 받는 말과 같은 꼴인가 — 셋에 공통인 꼴의 집합(없으면 빈 집합). 앞의 받는 말이 둘에 못 미치면 빈 집합."""
    prev = [x for x in (prior or []) if x]
    if len(prev) < 2:
        return set()
    return recv_forms(recv) & recv_forms(prev[-1]) & recv_forms(prev[-2])


def prior_recvs(coach_said: list[str] | None) -> list[str]:
    """이 영역에서 코치가 한 말들에서 받는 말(질문 앞 첫 평서문)만 — 질문만 있는 턴은 건너뛴다. 오래된 것부터."""
    out: list[str] = []
    for t in coach_said or []:
        r = recv_of(t)
        if r and has_question(t):
            out.append(r[0])
    return out


RECV_AVOID_ENDS = 3                # (P24-4 3) 종전 값 — P25 부터는 쓰지 않는다(세 번 연달아만 막는다)
_FAMILY_LABEL = {"쉽지않": "쉽지 않…", "가볍지않": "가볍지 않…", "만만치않": "만만치 않…", "남": "…남습니다", "그려": "…그려집니다"}
_FORM_LABEL = {"끝:겠": "…겠습니다 / …겠어요(짐작으로 맺는 끝)", "끝:군요": "…군요", "끝:네요": "…네요", "끝:듯": "…듯합니다 / …듯해요",
               "끝:법": "…법합니다", "끝:같": "…것 같습니다 / …것 같아요", "끝:것": "…것입니다 / …겁니다"}


def recv_end_label(recv: str | None) -> str:
    """받는 말의 끝맺음을 지시문에 넘길 꼴로 — 짐작 꼴은 '…겠습니다'처럼 그 끝만, 그 밖은 마지막 어절('…같습니다')."""
    t = re.sub(r"[.!?…~\s]+$", "", recv or "")
    m = _RECV_GUESS_END_RE.search(t)
    if m:
        return "…" + m.group(0)
    w = t.split()
    return ("…" + w[-1]) if w else ""


def recv_avoid(prior: list[str] | None) -> tuple[list[str], list[str]]:
    """(P24-4 3 → P25 A-4) 이번 받는 말에 쓰지 않을 꼴 — 바로 앞 두 번의 받는 말이 같은 꼴이었을 때만 그 꼴(끝맺음, 표현).
    종전에는 직전 세 번의 끝맺음과 영역에서 두 번 쓴 표현을 모두 넘겼다 — 12/9 실세션: 쓸 수 있는 말이 줄어 낯선 동의어('헤아려집니다', '않았을 것 같지 않습니다')가 나왔다.
    자연스러운 말이 조금 겹치는 것은 둔다. 검사(recv_run)와 같은 열쇠로 본다."""
    prev = [x for x in (prior or []) if x]
    if len(prev) < 2:
        return [], []
    both = recv_forms(prev[-1]) & recv_forms(prev[-2])
    ends = [(_FORM_LABEL.get(k) or ("…" + k[2:])) for k in sorted(both) if k.startswith("끝:")]
    used = [_FAMILY_LABEL[k] for k in sorted(both) if k in _FAMILY_LABEL]
    return ends, used


def recv_avoid_block(prior: list[str] | None) -> str:
    """입력에 넣는 [이번 받는 말에 쓰지 않을 꼴] — 바로 앞 두 번이 같은 꼴이 아니면 빈 문자열(지시도 함께 빠진다)."""
    ends, used = recv_avoid(prior)
    if not ends and not used:
        return ""
    return ("[이번 받는 말에 쓰지 않을 꼴 — 바로 앞 두 번 연달아 쓴 것]\n"
            + (f"- 끝맺음: {', '.join(ends)}\n" if ends else "")
            + (f"- 표현: {', '.join(used)}\n" if used else "") + "\n")


def recv_other_mind(recv: str | None) -> bool:
    """받는 말이 리더가 아닌 사람(팀원·상대)의 속마음을 짐작해 단정하는가 — 높임 '-시-'가 붙은 짐작(리더 본인의 마음)은 아니다."""
    return bool(_RECV_OTHER_RE.search(recv or ""))


def recv_copied(recv: str | None, answer: str | None, ratio: float = RECV_COPY_RATIO_S5) -> bool:
    """(P26-12 2) 받는 말이 리더의 한 문장을 거의 그대로 옮겼는가 — 리더 답의 문장 가운데 내용 낱말이 넷 이상인 것 하나라도, 그 낱말의 ratio 이상이 받는 말에 있다.
    리더의 낱말 몇 개를 받아 쓰는 것은 걸리지 않는다(받는 말의 본래 일)."""
    rc = _chunks(recv)
    if not rc:
        return False
    for sent in split_sentences((answer or "").replace("\n", " ")):
        sc = _chunks(sent)
        if len(sc) >= RECV_COPY_MIN_CHUNKS and len(sc & rc) / len(sc) >= ratio:
            return True
    return False


def recv_issues(text: str | None, last_answer: str | None, prior: list[str] | None = None, *, s5: bool = False) -> list[str]:
    """받는 말에서 한 번 다시 쓰게 할 것 — no_recv · recv_glued · recv_many · recv_long · recv_copy · recv_eval · recv_other · recv_self · recv_invent ·
    recv_neg · recv_run. 리더의 답에 받을 내용이 없으면(내용 낱말 하나 이하) 받는 말이 없어도 걸지 않는다."""
    rs = recv_of(text)
    if not rs:
        if recv_glued(text):
            return ["recv_glued"]      # (P25 A-5) 받는 말이 질문 앞 절로 붙었다
        return ["no_recv"] if len(_chunks(last_answer)) >= 2 else []
    if s5:      # (P26-12 2) 5점 척도 — 낱말 겹침 검사를 풀었다
        return recv_list_issues(rs, last_answer, prior, max_eojeol=RECV_MAX_EOJEOL_S5, copy_ratio=RECV_COPY_RATIO_S5)
    return recv_list_issues(rs, last_answer, prior)


def recv_list_issues(rs: list[str], last_answer: str | None, prior: list[str] | None = None, *, max_eojeol: int = RECV_MAX_EOJEOL,
                     invent: bool = True, copy_ratio: float | None = None) -> list[str]:
    """받는 말 문장들(rs)의 결함 — recv_issues 의 몸통. 넘어가는 턴의 한마디(coach_s1)도 이 검사를 쓴다.
    (P25) 같은 표현 영역당 두 번(recv_repeat)·바로 앞과 같은 끝맺음(recv_same_end)은 없앴다 — 세 번 연달아 같은 꼴(recv_run)만 본다.
    코치 자신의 감각·감정·기억(recv_self) · 답에 없는 어려움을 지어 붙임(recv_invent) · 부정이 겹친 꼴(recv_neg)을 더했다."""
    out: list[str] = []
    if not rs:
        return out
    if len(rs) > 1:
        out.append("recv_many")
    body = " ".join(rs)
    if len(rs[0].split()) > max_eojeol:
        out.append("recv_long")
    # copy_ratio — (P26-12 2) 5점 척도: 리더의 한 문장을 그 비율 이상 옮겼을 때만. 넘기지 않으면 종전 기준(내용 낱말 넷 이상 겹침)
    if (recv_copied(body, last_answer, copy_ratio) if copy_ratio else len(_chunks(body) & _chunks(last_answer)) > RECV_COPY_MAX):
        out.append("recv_copy")
    if receive_eval(body):
        out.append("recv_eval")
    if recv_other_mind(body):
        out.append("recv_other")
    if self_sense(body, recv=True):
        out.append("recv_self")
    if invent and recv_invent(body, last_answer):
        out.append("recv_invent")
    if double_negative(body):
        out.append("recv_neg")
    if recv_run(rs[0], prior):
        out.append("recv_run")
    return out


def drop_recv(text: str | None, *, keep_first: bool = False) -> str:
    """받는 말을 뗀다(첫 질문부터 남긴다). keep_first 면 첫 평서문 하나는 둔다."""
    sents = [x.strip() for x in split_sentences((text or "").replace("\n", " ")) if x.strip()]
    i = next((k for k, x in enumerate(sents) if is_question(x)), None)
    if i is None:
        return " ".join(sents)
    return " ".join((sents[:1] if (keep_first and i >= 1) else []) + sents[i:]).strip()


def sonnet() -> bool:
    """코치의 말을 Sonnet 이 쓰는가 — FM_COACH_MODEL=sonnet 이고 새 방식(FM_COACH_V2=1)이 켜져 있을 때만."""
    return enabled() and (os.getenv("FM_COACH_MODEL") or "").strip().lower() == "sonnet"


def _sonnet_model() -> str:
    from diag_project.llm_service import ANALYSIS_MODEL
    return ANALYSIS_MODEL      # 호출 계층이 분석용 표지를 보고 Sonnet 으로 바꾼다(llm_provider.resolve_model)


# (2026-12-02 P22-A5) 합쇼체 코치 — 반응·받는 말도 합쇼체로 맺는다(종전에는 받는 말의 '-군요'·'-네요'를 허용했다 — p21h: Jessica 5회)
FORMAL_RECV_LINE = "- 반응이나 받는 말도 합쇼체로 맺는다. -군요, -네요 같은 끝맺음은 쓰지 않는다.\n"
# (2026-12-09 P25 A-3) 합쇼체 코치 — 리더의 답에 어려움을 말한 대목이 없어 '답의 한 가지를 받는 말'을 쓰는 턴에는 알아차린 끝맺음(-셨군요, -시네요)을 연다.
#   합쇼체로 맺으면 리더가 한 말을 단정으로 되돌려 주는 문장이 된다(12/9 실세션: '다른 부서에도 결과를 전해 두셨습니다.' — P23-3 의 라포·영역 정의와 같은 까닭).
FORMAL_PLAIN_RECV_LINE = "- 받는 말은 이 한 문장에 한해 알아차렸다는 끝맺음(-셨군요, -시네요)으로 맺는다. 질문은 합쇼체 그대로 쓴다.\n"


def _formal_line(persona_name: str | None) -> bool:
    """고정 문구가 합쇼체인 코치인가(Jessica·Daniel·Lucas)."""
    from diag_project.services.intro_messages import line_register
    return line_register(persona_name) == "formal"


def formal_alias(persona_name: str | None) -> str | None:
    """(2026-12-07 P24-3 A-5) Sonnet 경로의 말투 기준 이름 — 합쇼체 코치는 질문도 합쇼체로 통일한다. 고정 문구가 합쇼체인데 말투 표가 혼용인 코치(Lucas)는
    합쇼체 코치(Jessica)의 기준으로 지시하고 검사한다. 그 밖의 코치는 이름 그대로."""
    from diag_project.services.persona_register import register_of
    return "Jessica" if (_formal_line(persona_name) and register_of(persona_name) != "formal") else persona_name


# ── (2026-12-11 P26-9) ③ 대화 단계 1단계 — 5점 척도(FM_SCALE5=1)에서 코치가 보는 기준과 묻는 방향 ─────────────────────────────
#   Sonnet 경로(사례 중간 턴·마무리 턴)에만 건다. 스위치가 꺼져 있으면 이 묶음의 어느 것도 쓰이지 않는다 — 지시문·입력이 글자까지 종전과 같다.
#   Haiku 경로(build_system·build_user·render)는 고치지 않았다(운영은 Sonnet 경로).
#   ① 입력의 [수준 기준] = 5점 척도 기준 표(data/scale5.py 의 그 하위역량 2.0~5.0 문장 + 유형), 조건 줄 둘은 5점 경계 문장, 짧은 사례 입력은 2.0~4.0 문장
#   ② 확산 질문 자리에 '아래 단계부터 아직 드러나지 않은 첫 단계 하나를 묻는다' + 유형별 묻는 방향
#        (가) 기준·방식이 어디서 나왔는지  (나) 그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지  (다) 그 부서가 지금 그것을 어떻게 쓰고 있는지
#        (라) 언제 어떻게 하고 있는지 → 해 온 기간이나 남겨 두는 것  (마) 그 방식을 그 뒤에 또 쓴 일
#      어느 단계가 이미 드러났는지는 코치(Sonnet)의 판단에 맡긴다(코드 판별을 더하지 않았다 — 2단계 보류).
#   ③ 열린 꼴 — 공통 줄에 '예·아니오로 답이 끝나는 꼴로 묻지 않는다', 마무리 턴의 '확인 질문' → 무엇을·어떻게·누가·언제로 답하게 되는 질문.
#      금지하는 끝맺음의 보기는 넣지 않았다(금지 예시도 베낀다 — CLAUDE.md).
#   ④ 주기·기록을 묻는 줄의 대상 = 여섯(자기관리 셋 + 신뢰형성·동기부여·공감). 괄호의 낱말(계획·주기·기록)은 뺐다.
#   새 검사·다시 쓰기 사유는 더하지 않았다.
def s5_on() -> bool:
    from diag_project.services.scoring import scale5_on
    return scale5_on()


def s5_type(sub_name: str | None) -> str:
    """5점 척도 기준 표의 유형 열쇠(spread·repeat3·best·self·defn·exec·digital). 하위역량이 정해지지 않았거나 표에 없으면 'spread'."""
    from diag_project.data.scale5 import SUB_TYPES
    return SUB_TYPES.get(sub_name or "", "spread")


def s5_six(sub_name: str | None) -> bool:
    """주기·기록을 묻는 여섯 — 자기관리 셋(유형 self)과 신뢰형성·동기부여·공감(유형 best). 팀 밖 확산을 묻지 않는다."""
    return bool(sub_name) and s5_type(sub_name) in ("self", "best")


def s5_team_facing(sub_name: str | None) -> bool:
    from diag_project.data.scale5 import TEAM_FACING_SUBS
    return bool(sub_name) and sub_name in TEAM_FACING_SUBS


_S5_COND_HEAD = "  - 리더가 실제로 한 구체 행동(때·상황·한 일)이어야 근거가 된다. 태도·일반론·그런 일이 없다는 답은 근거가 아니다."
_S5_COND_TAIL = "  - 어느 수준이든 그 수준의 핵심 행동이 발화에 실제로 있어야 한다. 하나라도 빠지면 한 단계 아래로 본다."
_S5_COND_OWN = "  - 2.5 와 3.0: 있던 기준을 따라 스스로 되풀이해 했으면 2.5. 위 3.0 문장의 기준이나 방식을 리더가 직접 만들어 실제로 적용했으면 3.0(한 번이어도 된다)."
_S5_COND_TEAM = ("  - 3.5 와 4.0: 팀에 알리거나 설명·설득·점검한 데서 그치면 3.5. 팀이 그 방식을 받아들여 쓰게 된 것"
                 "(팀이 그렇게 하기로 함, 회의·점검·업무가 그 방식으로 진행됨)이 발화에 있으면 4.0. 기간의 증거는 요구하지 않는다.")
_S5_COND_BEYOND = ("  - 4.0 과 4.5: 4.5 는 다른 부서가 그 방식을 자기 업무에 계속 쓰게 됐거나 한두 부서의 공식 제도가 됐을 때만. "
                   "결과를 알리거나 자료를 전달한 데서 그쳤으면, 공동 과업 한 건을 함께 한 것이면 4.0.")
_S5_COND_45 = "  - 4.0 과 4.5: 위 4.5 문장에 적힌 것이 발화에 있을 때만 4.5."
_S5_COND_MANY = "  - 3.0 과 3.5: 한 사람 또는 한 건에 적용했으면 3.0. 두 사람 이상 또는 두 번 이상 적용했거나 팀에 기준으로 알렸으면 3.5."
_S5_COND_REPEAT = "  - 3.0 과 3.5: 위 3.0 문장의 행동이 한 번(한 사람·한 건)이면 3.0. 여러 번 또는 여러 상대에게 했거나 팀에 기준으로 알렸으면 3.5."
_S5_COND_EXEC = ("  - 2.5 부터 4.0 까지는 장애에 어떻게 대응했고 목표를 달성했는지로 갈린다 — 장애에 대응한 일이 없으면 2.5, 직접 대응했으나 달성하지 못했으면 3.0, "
                 "일정이나 범위를 조정해 달성했으면 3.5, 장애를 치우고 달성했으면 4.0.")
_S5_COND_SIX = (
    "  - 3.0 과 3.5: 한 번의 행동이면 3.0. 그 행동을 자기 방식으로 지금도 되풀이해 하고 있으면 3.5.",
    "  - 3.5 와 4.0: 위 4.0 문장에 적힌 것이 리더의 발화에 있을 때만 4.0. 애쓰고 있다거나 이어 가고 있다는 말만 있으면 3.5.",
    "  - 4.0 과 4.5: 4.0 을 채운 위에, 그 실천에서 비롯된 주변 사람의 변화가 발화에 있을 때만 4.5.",
)


def _s5_cond_lines(sub_name: str | None) -> list[str]:
    """[수준을 가르는 조건]의 가운데 줄 — 유형별 5점 경계 문장(공통 틀은 data/scale5.py 머리말)."""
    typ = s5_type(sub_name)
    if typ in ("self", "best"):
        return list(_S5_COND_SIX)
    if typ == "exec":
        return [_S5_COND_EXEC, _S5_COND_45]
    if typ == "repeat3":
        return [_S5_COND_REPEAT, _S5_COND_TEAM, _S5_COND_BEYOND]
    if typ in ("defn", "digital"):
        return [_S5_COND_OWN, _S5_COND_TEAM, _S5_COND_45]
    return [_S5_COND_OWN] + ([_S5_COND_MANY] if s5_team_facing(sub_name) else []) + [_S5_COND_TEAM, _S5_COND_BEYOND]


def _s5_subs(chapter: str, sub_name: str | None) -> list[str]:
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK
    from diag_project.data.scale5 import CRITERIA
    names = [v.get("name") for v in ((COMPETENCY_FRAMEWORK.get(chapter) or {}).get("indicators") or {}).values()]
    return [n for n in ([sub_name] if sub_name in names else names) if n in CRITERIA]


def level_block_s5(chapter: str, sub_name: str | None) -> str:
    """(P26-9) 5점 척도의 수준 기준 — 그 하위역량의 2.0~5.0 문장과 유형(data/scale5.py), 수준을 가르는 조건(5점 경계 문장).
    하위역량이 정해지지 않았으면 그 영역의 하위역량 전체."""
    from diag_project.data.scale5 import CRITERIA, TYPE_LABELS
    out: list[str] = []
    for name in _s5_subs(chapter, sub_name):
        out.append(f"[{name} — {TYPE_LABELS.get(s5_type(name), '')}]")
        out += [f"  {p}: {t}" for p, t in CRITERIA[name].items() if float(p) >= 2.0]
    out.append("[수준을 가르는 조건]")
    out.append(_S5_COND_HEAD)
    out += _s5_cond_lines(sub_name)
    out.append(_S5_COND_TAIL)
    return "\n".join(out)


def tail_levels_block_s5(chapter: str | None, sub_name: str | None) -> str:
    """(P26-9) 짧은 사례의 꼬리 질문 입력 — 그 하위역량의 2.0~4.0 문장. 하위역량이 정해지지 않았으면 빈 문자열(지시문 줄도 넣지 않는다)."""
    from diag_project.data.scale5 import CRITERIA
    if not sub_name or sub_name not in _s5_subs(chapter or "", sub_name):
        return ""
    rows = "\n".join(f"  {p}: {t}" for p, t in CRITERIA[sub_name].items() if 2.0 <= float(p) <= 4.0)
    return f"[이 하위역량의 2.0~4.0 기준 — 코치만 보는 자료]\n{rows}\n\n"


# (2026-12-11 P26-12 5) p2611: 첫 초안 다섯이 예·아니오로 끝나 다시 썼다(있었는지·해 보았는지를 확인하는 끝맺음). 끝맺음부터 정하게 한다 — 원칙만, 완성 문장 보기 없음
S5_NO_YN_LINE = ("- 질문은 끝맺음부터 정한다: 무엇을, 어떻게, 누가, 언제, 어디서 가운데 하나를 묻는 말로 맺는다. 예·아니오로 답이 끝나는 꼴로 묻지 않는다 — "
                 "무엇이 있었는지, 한 적이 있는지, 해 보았는지, 알고 있는지를 확인하는 끝맺음으로 쓰지 않는다. 있었는지가 궁금하면 그것이 무엇이었는지를 묻는다.\n")
_S5_COMMON_TAIL = "- 코치가 할 말만 쓴다."
assert _S5_COMMON_TAIL in S_COMMON
# (2026-12-11 P26-10 1) 코치는 판정이나 점검 상태를 말하지 않는다 — 원칙만(완성 문장 보기 없음). 출력 검사는 crit_words · state_talk
S5_NO_STATE_LINE = ("- 코치는 무엇이 드러났고 무엇이 남았는지를 말하지 않는다. 어디까지 들었는지, 무엇을 아직 듣지 못했는지, 리더의 일이 어느 정도에 이르렀는지를 "
                    "받는 말에도 질문에도 넣지 않는다. 받는 말에는 리더가 방금 한 말의 사실 하나만 담는다.\n")
S5_NO_CRIT_LINE = "- 입력의 [수준 기준]에 적힌 낱말을 받는 말에도 질문에도 옮겨 쓰지 않는다. 리더가 이 일을 말하며 쓴 낱말은 그대로 받아도 된다.\n"
# (2026-12-11 P26-11 5) 질문은 한 번 듣고 알아들을 길이로 — 지시는 검사 기준(Q_MAX_CHARS)보다 조금 짧게 준다
S5_Q_SHORT_LINE = ("- 질문은 한 번 듣고 알아들을 길이로 쓴다. 한 문장에 한 가지만 묻고, 쉰 자 안팎(열두 어절 이하)으로 쓴다. "
                   "꾸미는 절을 두 번 이상 겹쳐 쓰지 않는다.\n")
# (2026-12-11 P26-13 1) 높임 '-시-'는 주어가 리더일 때만 — p2612h: 사물·방식·팀·팀원이 주어인 말에 '-시-'가 붙은 곳이 다섯("어떻게 정해지셨습니까" ·
#   "다른 본부들도 따라 쓰고 계시는군요" …). 원칙만 준다(완성 문장 보기 없음). 출력 검사는 hon_other · recv_define
S5_HON_LINE = ("- 높임 '-시-'는 리더가 한 일을 말할 때만 붙인다. 방식이나 기준, 표 같은 사물이 주어인 말, 팀이나 팀원, 다른 부서가 주어인 말에는 붙이지 않는다.\n")
S_COMMON_S5 = S_COMMON.replace(_S5_COMMON_TAIL, S5_NO_YN_LINE + S5_Q_SHORT_LINE + S5_NO_STATE_LINE + S5_NO_CRIT_LINE + S5_HON_LINE + _S5_COMMON_TAIL)
_S5_MID_OLD, _S5_MID_NEW = "그 방식이 팀에 남았는지", "그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지"
_S5_WRAP_OLD = ("- 두 토막을 쓴다: 받는 말 한 문장, 이어서 확인 질문 한 문장.\n", "- 질문은 아직 확인되지 않은 것 하나를 짧게 묻는다. 물음은 하나다.\n")
_S5_WRAP_NEW = ("- 두 토막을 쓴다: 받는 말 한 문장, 이어서 무엇을·어떻게·누가·언제로 답하게 되는 질문 한 문장.\n",
                "- 질문은 아직 드러나지 않은 것 하나를 짧게 묻는다. 물음은 하나다. 예·아니오로 답이 끝나는 꼴로 쓰지 않는다.\n")
assert _S5_MID_OLD in S_KIND["mid"] and all(x in S_KIND["wrap"] for x in _S5_WRAP_OLD)
S_KIND_S5 = {
    "mid": S_KIND["mid"].replace(_S5_MID_OLD, _S5_MID_NEW),
    "wrap": S_KIND["wrap"].replace(_S5_WRAP_OLD[0], _S5_WRAP_NEW[0]).replace(_S5_WRAP_OLD[1], _S5_WRAP_NEW[1]),
}
# 짧은 사례의 꼬리 질문 — '리더 본인이 직접 한 말·행동을 묻는다'는 (나)(그 일 뒤에 팀이 어떻게 하고 있는지)와 부딪혀 뺐다. 반응을 묻지 않는다는 금지는 남긴다.
S5_SHORT_TAIL_LINE = "- 이 꼬리 질문은 팀원이나 상대가 그때 어떻게 반응했는지, 어떻게 받아들였는지를 묻지 않는다.\n"
# 같은 일을 다시 꺼냈거나 '그 일뿐'이라고 답했을 때 — 받아들이고, 지금 하위역량의 눈으로 아래의 묻는 방향 가운데 하나(P18 판정 유지 — 다른 일을 다시 청하지 않는다)
S5_PRIOR_LINE = ("- 리더가 앞에서 이미 들려준 일을 다시 꺼냈거나, 그 일 말고는 없다고 답했다. 그 일을 그대로 받아들인다. "
                 "이미 들은 내용을 되풀이해 간추리지 않는다. 다른 일을 들려 달라고 다시 청하지 않는다. "
                 "물을 것은 지금 다루는 하위역량의 눈으로 본 그 일에서, 아래의 묻는 방향 가운데 아직 드러나지 않은 것 하나다.\n")
# 아래 단계부터 — 확산 질문 자리의 머리 줄. 짧은 사례의 꼬리 질문은 그 턴 입력의 2.0~4.0 기준을 본다.
S5_LADDER_LINE = ("- 리더 본인이 한 일이 드러난 뒤에 물을 것은 입력의 [수준 기준]으로 고른다. 낮은 단계부터 위로 차례로 견주어, "
                  "리더의 답에서 아직 드러나지 않은 가장 아래 단계 하나를 찾고 그것이 답에서 드러나게 묻는다. 그 위 단계의 것은 이번에 묻지 않는다.\n")
S5_TAIL_LEVELS_LINE = ("- 입력의 [이 하위역량의 2.0~4.0 기준]을 낮은 단계부터 위로 차례로 견주어, 리더의 답에서 아직 드러나지 않은 가장 아래 단계 하나가 "
                       "답에서 드러나게 묻는다. 그 위 단계의 것은 이번에 묻지 않는다. 특정한 행동을 했는지를 묻지 않고, 그 대목을 어떻게 했는지를 묻는다.\n")
S5_WORDS_LINE = "- 기준에 적힌 낱말을 질문에 옮겨 쓰지 않는다. 리더가 쓴 말과 일상의 말로 묻는다.\n"
# 묻는 방향 — 유형별로 한 줄(대상이 있을 때만 들어간다)
# (P26-11 3 → P26-12 판정) 답을 깔지 않는다 — 누가 어떻게 정했는지를 열어서 묻는 것은 된다. 막는 것은 답이 될 것을 질문에 먼저 넣는 꼴이다
_S5_ORIGIN_OPEN = ("누가 어떻게 정했는지를 열어서 묻는 것은 된다. 답이 될 만한 것(특정한 사람과 의논했다, 어디서 가져왔다, 직접 만들었다)을 "
                   "코치가 질문에 먼저 넣어 묻지 않는다.")
_S5_GA = "리더가 따른 기준이나 방식이 어떻게 나오게 됐는지가 드러나지 않았으면 그것을 묻는다 — " + _S5_ORIGIN_OPEN
_S5_NA = "그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지를 묻는다 — 팀의 것이 됐는지를 확인하는 꼴로 묻지 않는다."
_S5_MA = "그 뒤에 또 쓴 일을 청한다 — 누구에게 몇 번인지가 답에서 드러나게 하되, 몇 번 했느냐고 세어 묻지 않는다."
S5_DIR_SPREAD = f"- 묻는 방향: {_S5_GA} 그것이 드러났으면 {_S5_NA}\n"
S5_DIR_TEAM_FACING = f"- 묻는 방향: {_S5_GA} 그것이 드러났으면 그 방식을 {_S5_MA} 그것도 드러났으면 {_S5_NA}\n"
S5_DIR_REPEAT = f"- 묻는 방향: 리더가 한 그 행동을 {_S5_MA} 그것이 드러났으면 {_S5_NA}\n"
S5_BEST_LINE = ("- 이 일에서는 팀 밖으로 이어졌는지를 묻지 않는다. 묻는 방향: 리더 본인이 지금도 이어 가는 방식이 드러나지 않았으면 그것을 언제 어떻게 하고 있는지를 묻는다. "
                "언제 하는지가 드러났으면 그렇게 해 온 지 얼마나 됐는지나 하고 나서 남겨 두는 것을 묻는다. 특정한 행동을 했는지를 묻지 않는다.\n")
# (다) 리더가 팀 밖으로 넓힌 일을 이미 말했다 — 옛 '넓힌 뒤 맡은 일' 자리를 대신한다
S5_USE_LINE = ("- 리더가 이 방식을 팀 밖으로 넓힌 일은 이미 말했다. 팀 밖에 관해 물을 것은 그 부서가 지금 그것을 어떤 일에 어떻게 쓰고 있는지 하나다 — "
               "아직 드러나지 않았을 때만 묻는다. 누가 넓혔는지는 다시 묻지 않는다.\n")
S5_FREE_LINE = ("- 리더는 이 일의 방식이 팀 밖에서 쓰인다고 말하지 않았다. 다른 것을 이미 다 들었을 때에만 그 방식이 지금 어디에서 쓰이고 있는지를 물을 수 있다. "
                "누가 넓혔는지나 그 뒤에 맡은 일은 그 물음에 묶지 않는다.\n")


def spread_plan_s5(leader_texts: list[str] | None, sub_name: str | None, *, mode: str, beyond_n: int | None = None) -> str:
    """(P26-9) 5점 척도에서 이 턴의 팀 밖(확산)을 어떻게 다룰지 —
      'best'  여섯(자기관리 셋·신뢰형성·동기부여·공감) — 팀 밖을 묻지 않고 (라)
      'own'   팀 밖에서도 쓰인다는 말은 있고 누가 넓혔는지가 없다 — 그 확산에서 본인이 직접 한 일(종전 줄)
      'use'   누가 넓혔는지까지 나왔다 — (다) 그 부서가 지금 그것을 어떻게 쓰고 있는지
      'none'  리더가 말하지 않았다 — 묻지 않는다((P26-10) 종전의 'free' — 깊은 사례 마무리 턴의 '지금 어디에서 쓰이고 있는지' — 는 없앴다)"""
    if s5_six(sub_name):
        return "best"
    st = spread_state(leader_texts)
    if st == "heard":
        return "own"
    if st == "known":
        return "use"
    return "none"      # (P26-10 2) 리더가 말하지 않은 사례의 고정 마무리 질문(free)은 없앴다 — '그 뒤' 열린 질문이 그 자리를 대신한다


def _s5_dir_line(sub_name: str | None, prior: bool) -> str:
    typ = s5_type(sub_name)
    if typ in ("self", "best", "exec"):
        return ""      # 여섯은 S5_BEST_LINE 이 방향을 준다 · 실행력은 머리 줄만(단계가 장애 대응과 달성으로 갈린다)
    if typ == "repeat3":
        return S5_DIR_REPEAT
    # 같은 일을 다시 꺼낸 턴의 질문은 (가)·(나)만 겨냥한다(P26-9 판정) — 또 쓴 일을 청하면 '다른 일을 청하지 않는다'와 부딪힌다
    return S5_DIR_TEAM_FACING if (s5_team_facing(sub_name) and not prior) else S5_DIR_SPREAD


def _plan_line_s5(plan: str, sub_name: str | None, *, tail_levels: bool = False, prior: bool = False) -> str:
    """(P26-9) 확산 질문 자리 — [아래 단계부터 하나] + [기준 낱말을 옮기지 않는다] + [유형별 묻는 방향] + [팀 밖을 어떻게 다룰지]."""
    spread = {"best": S5_BEST_LINE, "own": MID_OWN_LINE, "use": S5_USE_LINE, "free": S5_FREE_LINE, "none": SPREAD_NONE_LINE,
              "prior": SPREAD_PRIOR_LINE}.get(plan, "")
    return (S5_TAIL_LEVELS_LINE if tail_levels else S5_LADDER_LINE) + S5_WORDS_LINE + _s5_dir_line(sub_name, prior) + spread


# ── (2026-12-11 P26-10) ③ 1단계 수정 — 모두 5점 척도(FM_SCALE5=1) · Sonnet 경로에서만 ─────────────────────────────────────────────
#   P26-9 high 시뮬에 남은 것: 코치가 기준 낱말을 먼저 씀 6 · 점검 상태를 드러낸 말 1 · 사례 안 예·아니오 6 · 같은 질문 되풀이 1 · 위 단계 먼저 2 ·
#   팀 밖을 깔고 물은 마무리 3 · 깨진 끝맺음 1 · 짐작형 받는 말 9 · 넘김말이 한 틀로 몰림. 짧은 사례 네 칸은 의도보다 1.0 이상 낮았다(꼬리 질문이 하나뿐).
#   ① 묻는 순서(턴 수는 그대로): [그 일 안의 행동(act)] → ['그 뒤' 열린 질문 한 번(then)] → [아직 비어 있는 것만 아래부터 하나씩(ladder)].
#      짧은 사례의 꼬리 질문 하나는 여는 답에 '그 뒤'가 없으면 then, 있으면 P26-9 그대로(tail). 같은 일을 다시 꺼낸 턴도 P26-9 그대로(prior).
#   ② 같은 것은 사례당 한 번 — 모델이 고른 번호를 [겨냥 n] 표지로 받아 사례 원장(v2_asked)에 적고 다음 턴의 차례에서 뺀다. 표지는 리더에게 나가지 않는다.
#   ③ 팀 밖은 리더의 답에 팀 밖이 나온 사례에서만, 차례의 맨 끝에서, own·use 한 번씩. 리더가 말하지 않은 사례의 고정 마무리 질문(free)은 없앴다.
#   ④ 출력 검사(걸리면 다시 쓰기): 기준 낱말(crit_word) · 점검 상태를 드러낸 말(state_talk) · 예·아니오 끝맺음(yn_end) · 이 일의 앞 질문과 70% 이상 겹침(same_q) ·
#      앞의 다른 일의 '그 뒤' 질문과 70% 이상 겹침(then_same) · 깨진 끝맺음(broken_end) · 방금 답이 아닌 답을 받은 말(recv_old) · 한 사례 두 번째 짐작형 받는 말(recv_guess2).
#      다시 쓴 뒤에도 받는 말에 남으면 받는 말을 떼고, 질문에 남은 yn_end·same_q·then_same·crit_word·state_talk 는 한 번 더 다시 쓴다(세 번째 호출). 그래도 남으면 기록 left.
# (2026-12-11 P26-14 7) 위 단계 먼저·짐작 — p2613l 성과 t15: "…점수가 낮은 이유를 어떻게 따져 보셨습니까"(리더는 따져 봤다고 하지 않았다) ·
#   자기 t9: "…팀원들에게는 어떻게 보였을 것 같습니까"(짐작을 물었다). 리더가 말한 행동 가운데 하나를 짚어 그 대목을 묻게 한다(원칙만).
S5_ACT_LINE = ("- 이번 턴에는 그 일 안에서 리더 본인이 한 말과 행동, 판단을 묻는다. 그 일 뒤에 어떻게 됐는지, 팀이나 다른 부서가 지금 어떻게 하고 있는지는 "
               "이번에 묻지 않는다.\n"
               "- 리더가 말하지 않은 행동을 했다고 깔고 그것을 어떻게 했는지를 묻지 않는다. 리더가 방금 말한 행동 가운데 하나를 짚어 그 대목을 묻는다. "
               "남에게 어떻게 보였을지, 어땠을지 같은 짐작을 묻지 않는다.\n")
# (2026-12-11 P26-11 2) '그 뒤' 질문의 꼴 — p2610: 아홉 문장이 모두 '(그 뒤로) 지금은 어떻게 …고 있습니까' 한 뼈대였고, 셋은 대상을 좁혀 물었고, 둘은 그 일 안의 행동을 물었다.
#   ① 리더가 방금 말한 구체적인 것 하나를 짚는다 ② 때·장면을 바꾸는 갈래는 코드가 차례로 돌려 준다(S5_THEN_ANGLES — 완성 문장 보기 없이 방향만)
#   ③ '그 뒤로 지금은 어떻게 …고 있는지' 뼈대는 영역당 두 번까지(then_frame) ④ 리더가 말하지 않은 대상을 넣지 않는다(then_narrow) ⑤ 그 뒤를 묻는 뜻인지 확인(then_miss)
# (2026-12-11 P26-12 1) '그 뒤' 질문을 사례의 성격에 따라 나눈다 — p2611: 열한 문장 가운데 열이 "[때]는 어떻게 …고 계십니까" 한 뼈대였고,
#   한 번 일어난 일(강의장 예약이 겹침 · 개강 전에 강의장을 못 쓰게 됨)에도 '올해는·이번 분기에는 어떻게 하고 계십니까'를 물었다. 리더가 아직 말하지 않은 것을
#   가리키려고 흐린 말을 지어 짚은 문장이 둘, '이번 분기에는'이 셋(리더는 분기를 말하지 않았다), 대상을 좁힌 문장이 하나였다.
#   P26-11 의 '때·장면 갈래를 세션 순번으로 돌리기'(S5_THEN_ANGLES)는 버렸다 — 갈래는 그 일의 성격이 정한다(모델이 보고 고른다. 문안 보기 없이 갈래와 방향만).
#     계속하는 일      리더가 말한 구체적인 것을 짚어 요즘·올해 어떻게 하는지              (틀 '계속')
#     한 번 일어난 일  그 일 뒤로 무엇이 달라졌는지 / 그다음에 같은 일이 생겼을 때 어떻게 했는지  (틀 '달라짐' · '그다음')
#     실행력           그 일이 어떻게 마무리됐는지(목표·일정이 어떻게 됐는지) — '그 뒤 지금'을 묻지 않는다  (틀 '마무리')
#   한 영역에서 같은 틀이 절반을 넘지 않게 한다 — 이 영역에서 이미 쓴 '그 뒤' 질문의 틀을 세어, 이번에 쓰면 절반을 넘는 틀은 지시문에서 닫는다(then_full).
_S5_THEN_SLOT = "{then_pick}"
# (2026-12-11 P26-14 2) '그 뒤' 질문의 꼴은 하나 — 전제를 깔지 않는다. p2613l: 깔고 묻는 꼴이 열("달라진 것은 무엇입니까" 5 · "그다음 해에 …" 2 ·
#   "…생겼을/왔을 때는 어떻게 하셨습니까" 2 · 한 상대로 좁힌 것 1). P26-12 의 갈래(계속·달라짐·그다음)와 영역 안 틀 닫기(then_full)는 버렸다 —
#   기본 꼴은 '그 뒤로는 그 일을·그런 일을 어떻게 하고 있는지'이고, 뼈대가 한쪽으로 몰리는 것은 리더가 말한 구체적인 것을 짚는 것으로 푼다.
#   다음 번을 물어야 하면 조건을 단다('…있었다면'). 그 한 상대·그 한 건으로 좁히지 않는다. 완성 문장 보기는 넣지 않는다(방향만).
S5_THEN_LINES = (
    "- 질문은 그 일 뒤를 여는 물음 하나다. 그 일 안에서 리더가 한 말이나 행동, 판단은 이번에 묻지 않는다.\n"
    "- 묻는 꼴은 하나다: 리더가 이 일에서 한 일을 리더가 쓴 낱말로 가리키고, 그 뒤로는 그 일을(또는 그런 일을) 어떻게 하고 있는지를 묻는다.\n"
    "- 가리키는 말 밖에는 아무것도 더하지 않는다. 리더가 이 일에서 말하지 않은 행동이나 방법, 따져 본 것을 질문에 넣어 그것을 어떻게 하는지 묻지 않는다 — "
    "무엇을 어떻게 하고 있는지는 리더가 답으로 말한다.\n"
    "- 전제를 깔지 않는다. 그 뒤로 무엇이 달라졌다거나 바뀌었다고 깔고 묻지 않는다. 지나간 일로든 지금 일로든, 같은 일이 또 있었다거나 또 생긴다고 깔고 "
    "그때 어떻게 하는지를 묻지 않는다. 다음 번을 물어야 하면 그런 일이 또 있었다면이라는 조건을 달아 묻는다.\n"
    "- 그 일에 나온 한 상대, 한 사람, 그 한 건으로 물음을 좁히지 않는다. 그 건이 어떻게 끝났는지를 묻지 않는다.\n"
    "- 리더가 그 일에서 무엇을 했는지를 아직 말하지 않았으면, 그것을 가리키는 말을 코치가 지어서 짚지 않는다. 그때는 리더가 부른 그 일의 이름으로 짚는다.\n"
    + _S5_THEN_SLOT +
    "- 열어서 묻는다. 리더가 이 일에서 말하지 않은 사람이나 자리, 횟수, 얼마 동안인지를 코치가 먼저 넣지 않는다 — 답의 방향은 리더가 고르게 둔다. "
    "이어진 것이 있다고 깔지 않는다.\n"
    "- 분기나 반기처럼 때를 묶어 부르는 말은 리더가 이 일에서 쓴 것만 쓴다.\n")
# 실행력 — 단계가 장애 대응과 달성으로 갈린다. '그 뒤 지금'이 아니라 그 일의 끝을 묻는다
# (P26-13 6) 결과가 어떻게 됐는지만 묻는다 — p2612h 성과 t23: "당초 목표했던 대로 어떻게 마무리되었습니까"('…대로'와 '어떻게'가 부딪혀 뜻이 통하지 않았다)
S5_THEN_EXEC_LINES = (
    "- 질문은 그 일의 결과가 어떻게 됐는지만 묻는 물음 하나다. 그 일 안에서 리더가 한 말이나 행동, 판단은 이번에 다시 묻지 않는다.\n"
    "- 그 일 뒤에 요즘은 어떻게 하고 있는지는 묻지 않는다.\n"
    "- 열어서 묻는다. 이뤘다거나 이루지 못했다는 것, 목표나 계획대로 됐다는 것을 코치가 질문에 먼저 넣지 않는다. "
    "리더가 이 일에서 말하지 않은 사람이나 자리, 횟수를 넣지 않는다.\n")
# (2026-12-11 P26-13 3) 짧은 사례의 '그 뒤' 질문 — p2612h: 꼬리 질문이 그 한 건의 결과("그 조로 맡긴 과정은 그 뒤로 어떻게 진행됐습니까")나 그 일에 나온
#   한 사람("그 계획 뒤로 팀원에게 무엇이 달라졌습니까")으로 좁혀져 결과만 나왔다(의도 4.5 두 칸이 3.5 · 3.0). 꼬리 질문이 하나뿐인 짧은 사례에서는
#   그 건이 어떻게 끝났는지가 아니라, 그 뒤로 같은 종류의 일을 리더와 팀이 어떻게 하고 있는지를 묻는다(실행력만 그 건의 마무리 — S5_THEN_EXEC_LINES).
# (P26-14 2) 짧은 사례도 같은 꼴 — 그 뒤로는 그런 일을 어떻게 하고 있는지. '그다음에 그런 일이 생겼을 때는 어떻게 했는지' 갈래는 버렸다(깔고 묻는 꼴)
S5_THEN_SHORT_LINES = (
    "- 질문은 그 일 뒤를 여는 물음 하나다. 그 일 안에서 리더가 한 말이나 행동, 판단은 이번에 묻지 않는다.\n"
    "- 묻는 꼴은 하나다: 리더가 방금 말한 그 일을 리더가 쓴 낱말로 가리키고, 그 뒤로는 그런 일을 어떻게 하고 있는지를 묻는다.\n"
    "- 가리키는 말 밖에는 아무것도 더하지 않는다. 리더가 이 일에서 말하지 않은 행동이나 방법, 따져 본 것을 질문에 넣어 그것을 어떻게 하는지 묻지 않는다 — "
    "무엇을 어떻게 하고 있는지는 리더가 답으로 말한다.\n"
    "- 전제를 깔지 않는다. 그 뒤로 무엇이 달라졌다거나 바뀌었다고 깔고 묻지 않는다. 지나간 일로든 지금 일로든, 같은 일이 또 있었다거나 또 생긴다고 깔고 "
    "그때 어떻게 하는지를 묻지 않는다. 다음 번을 물어야 하면 그런 일이 또 있었다면이라는 조건을 달아 묻는다.\n"
    "- 그 한 건이 어떻게 끝났는지, 그 일에 나온 그 사람이 어떻게 됐는지를 묻지 않는다. 그 일에 나온 과정 하나, 사람 하나, 상대 하나로 물음을 좁히지 않는다.\n"
    + _S5_THEN_SLOT +
    "- 열어서 묻는다. 리더가 이 일에서 말하지 않은 사람이나 자리, 횟수, 얼마 동안인지를 코치가 먼저 넣지 않는다 — 답의 방향은 리더가 고르게 둔다. "
    "이어진 것이 있다고 깔지 않는다.\n"
    "- 분기나 반기처럼 때를 묶어 부르는 말은 리더가 이 일에서 쓴 것만 쓴다.\n")
THEN_SHORT_FRAMES = ("계속", "그다음")      # 짧은 사례의 '그 뒤' 질문이 고를 수 있는 틀
# '그 뒤' 질문의 틀 — 갈래 기준(기록·집계·영역 안 쏠림 판별). 위에서부터 먼저 맞는 것
THEN_FRAMES: tuple[tuple[str, "re.Pattern"], ...] = (
    # (P26-13 6) '그다음에 같은 일' 꼴을 넓혔다 — p2612h: "같은 방 예약 문제는 어떻게 다뤄졌습니까" · "비슷한 사정을 가진 팀원을 대할 때는" ·
    #   "같은 사안이 다시 올 때는"이 '그 밖'으로 세어졌다
    ("그다음", re.compile(r"그다음|그\s*다음|다음에|다음\s*번|다시\s*(?:생|일어|벌어|닥|오|올|들어오|맡)|또\s*(?:생|일어|벌어)"
                          r"|(?:비슷한|같은|그런)\s*(?:[가-힣]+\s+){0,2}?(?:일|상황|문제|사안|사정|경우|요청|종류)(?:이|가|을|를|은|는|의|에|도)?(?=[\s,?.]|$)")),
    ("달라짐", re.compile(r"달라[졌지진]|달라\s|바뀌[었는]|바뀐|바뀌게|변했|변한|변화")),
    ("마무리", re.compile(r"마무리|끝(?:났|내셨|냈|맺)|어떻게\s*(?:됐|되었|끝)|결국")),
    ("계속", re.compile(r"지금|요즘|요새|요즈음|최근|근래|현재|올해|올\s*들어|이번\s*(?:분기|달|주|해|반기|학기|시즌)|고\s*(?:있|계)(?:습니까|십니까|나요|는지)")),
)
THEN_FRAME_LABEL = {"계속": "요즘이나 올해는 그것을 어떻게 하는지를 묻는 틀", "달라짐": "그 일 뒤로 무엇이 달라졌는지를 묻는 틀",
                    "그다음": "그다음에 같은 일이 생겼을 때를 묻는 틀", "마무리": "그 일이 어떻게 마무리됐는지를 묻는 틀"}
# '그 뒤'를 묻는 뜻의 표지 — 하나도 없으면 그 일 안의 행동을 물은 것으로 본다(then_miss)
_S5_THEN_MARK_RE = re.compile(r"지금|요즘|요새|요즈음|최근|근래|현재|올해|올\s*들어|이번\s*(?:분기|달|주|해|반기|학기|시즌)|이\s*달|그\s*(?:뒤|후|이후)|이후|그다음|그\s*다음|다음에|다음\s*번"
                              r"|뒤로|뒤에|뒤부터|아직|여전히|계속|이어|다시\s*(?:생|일어|벌어|닥|오|올|들어오|맡)|또\s*(?:생|일어|벌어)"
                              r"|(?:비슷한|같은|그런)\s*(?:[가-힣]+\s+){0,2}?(?:일|상황|문제|사안|사정|경우|요청|종류)(?:이|가|을|를|은|는|의|에|도)?(?=[\s,?.]|$)"
                              r"|달라[졌지진]|바뀌[었는]|바뀐|변했|변한|변화")
# 실행력의 '그 뒤' 질문 — 그 일의 끝(마무리·목표·일정)을 가리키는 말
_S5_THEN_EXEC_MARK_RE = re.compile(r"마무리|끝(?:났|내셨|냈|맺|까지)|어떻게\s*(?:됐|되었|끝)|결국|결과|목표|일정|기한|날짜|개강|열(?:었|렸|게\s*됐)|맞추|지켜|이루")
_S5_NOW_RE = re.compile(r"(?:지금|요즘|요새|요즈음|근래|현재|올해|올\s*들어|이번\s*(?:분기|달|주|해|반기|학기))[은는도에]*\s[^?]*고\s*(?:있|계)")
# 대상을 좁히는 말 — ① 리더가 이 일에서 말하지 않은 '다른 ○○' ② (P26-12) 누구 한 사람·어느 한 자리로 좁히는 꼴(리더가 그 낱말을 썼어도 답의 범위를 좁힌다)
_S5_NARROW_RE = re.compile(r"다른\s*(?:팀원|사람|분|직원|구성원|동료|후배|팀|부서|본부|조직|회의|면담|자리|분기|과제|업무|과정|프로젝트|일)(?:들)?")
_S5_NARROW_ONE_RE = re.compile(
    r"(?:팀원|직원|구성원|동료|후배|사람|분)\s*한\s*(?:사람|명|분)(?:씩)?\s*(?:에게|한테|과|와|하고|마다|을|를)"
    r"|(?:어느|특정(?:한)?|각)\s*(?:한\s*)?(?:팀원|직원|구성원|사람|분|자리|회의|과정)(?:에게|한테|에서|마다|과|와)"
    r"|한\s*(?:사람|명|분)\s*한\s*(?:사람|명|분)")
# (P26-13 3) 짧은 사례의 '그 뒤' 질문이 그 한 건의 결과나 그 일에 나온 한 사람으로 좁혀진 꼴(실행력은 그 건의 마무리를 묻는 것이 맞으므로 보지 않는다)
_S5_ONE_PERSON = r"(?:팀원|직원|구성원|후배|동료|담당자|강사|사람|분)"
_S5_NARROW_CASE_RE = re.compile(
    r"그\s*" + _S5_ONE_PERSON + r"(?:에게|한테|과의|와의|과는|와는)"
    r"|그\s*" + _S5_ONE_PERSON + r"(?:은|는|이|가|도)\s*(?:[가-힣]+\s+){0,3}?(?:어떻게\s*(?:됐|되었|지내|달라|바뀌|변)|무엇이\s*(?:달라|바뀌))"
    r"|(?<![가-힣])" + _S5_ONE_PERSON + r"(?:에게|한테)(?:는|도)?\s*(?:무엇|어떤|뭐|어떻)"
    r"|그\s*(?:[가-힣]+\s+){0,3}?(?:과정|건|일|행사|과제|프로젝트|교육|회의|면담|계획)(?:은|는|이|가)\s*(?:[가-힣]+\s+){0,2}?어떻게\s*(?:진행|됐|되었|끝났|마무리|흘러)")
# 때를 묶어 부르는 말 — 리더가 이 일에서 쓴 것만(p2611: '이번 분기에는' 3회, 리더는 분기를 말하지 않았다)
_S5_TIME_UNIT_RE = re.compile(r"분기|반기|학기|시즌")


def then_kind(q: str | None) -> str:
    """'그 뒤' 질문의 틀 이름 — 그다음 | 달라짐 | 마무리 | 계속 | 그 밖."""
    q = q or ""
    return next((name for name, rx in THEN_FRAMES if rx.search(q)), "그 밖")


def then_full(area_qs: list[str] | None) -> list[str]:
    """이 영역에서 이번에 쓰면 절반을 넘는 틀 — 이미 쓴 '그 뒤' 질문 n 개 가운데 c 번 쓴 틀은 (c + 1) > (n + 1) / 2 이면 닫는다(첫 질문에는 닫힌 틀이 없다).
    '그 밖'은 세지 않는다. 어느 때든 닫히지 않은 틀이 하나는 남는다."""
    kinds = [then_kind(q) for q in (area_qs or []) if q]
    n = len(kinds)
    return [name for name, _ in THEN_FRAMES if kinds.count(name) >= 1 and (kinds.count(name) + 1) * 2 > n + 1]


def then_pick_lines(full: list[str] | None) -> str:
    """닫힌 틀이 있을 때만 붙는 줄(없으면 빈 문자열)."""
    full = [f for f in (full or []) if f in THEN_FRAME_LABEL]
    if not full:
        return ""
    return ("- 이 영역에서는 다음 틀을 이미 여러 번 썼다. 이번에는 그 틀로 쓰지 않고, 위의 다른 방향 가운데 이 일에 맞는 것으로 묻는다: "
            + " · ".join(THEN_FRAME_LABEL[f] for f in full) + "\n")


def then_frame(q: str | None, full: list[str] | None = None) -> bool:
    """질문이 이 영역에서 닫힌 틀로 쓰였는가."""
    return then_kind(q) in (full or [])


def then_miss(q: str | None, *, exec_then: bool = False) -> bool:
    """'그 뒤'를 물을 차례의 질문이 그 뒤를 묻지 않았는가 — 그 뒤·지금 쪽을 가리키는 말이 하나도 없다.
    exec_then(실행력) — 그 일의 끝을 가리키는 말이 없거나, '요즘은 어떻게 하고 있는지'를 물었다."""
    q = (q or "").strip()
    if not q:
        return False
    if exec_then:
        return not _S5_THEN_EXEC_MARK_RE.search(q) or bool(_S5_NOW_RE.search(q))
    return not _S5_THEN_MARK_RE.search(q)


def then_narrow(q: str | None, leader_texts: list[str] | str | None) -> bool:
    """'그 뒤' 질문이 대상을 좁혔는가 — 리더가 이 일에서 말하지 않은 '다른 ○○', 또는 누구 한 사람·어느 한 자리로 좁히는 꼴."""
    said = re.sub(r"\s+", "", leader_texts if isinstance(leader_texts, str) else " ".join(leader_texts or []))
    if _S5_NARROW_ONE_RE.search(q or ""):
        return True
    return any(re.sub(r"\s+", "", m.group(0)) not in said for m in _S5_NARROW_RE.finditer(q or ""))


def then_one(q: str | None) -> bool:
    """(P26-13 3) 짧은 사례의 '그 뒤' 질문이 그 한 건이 어떻게 끝났는지, 또는 그 일에 나온 한 사람에게로 좁혀졌는가."""
    return bool(_S5_NARROW_CASE_RE.search(q or ""))


def then_time(q: str | None, leader_texts: list[str] | str | None) -> bool:
    """'그 뒤' 질문이 리더가 이 일에서 쓰지 않은 때 묶음(분기·반기 …)을 넣었는가."""
    said = leader_texts if isinstance(leader_texts, str) else " ".join(leader_texts or [])
    return any(m.group(0) not in said for m in _S5_TIME_UNIT_RE.finditer(q or ""))


_S5_MID_Q_OLD = "- 질문은 리더가 방금 한 답의 구체적인 대목 하나를 짚어 이야기를 청한다.\n"
_S5_MID_NEXT_RE = re.compile(r"- 그다음에 물을 것:[^\n]*\n")
_S5_MID_TEAM_PART = ", " + _S5_MID_NEW
_S5_ONE_ASK_FIRST = ONE_ASK_LINE.split("\n")[0] + "\n"
assert _S5_MID_Q_OLD in S_KIND_S5["mid"] and _S5_MID_TEAM_PART in S_KIND_S5["mid"] and ONE_ASK_LINE in S_KIND_S5["mid"]
assert _S5_MID_NEXT_RE.search(S_KIND_S5["mid"]) and _S5_WRAP_NEW[1] in S_KIND_S5["wrap"]
_S5_MID_ACT = S_KIND_S5["mid"].replace(_S5_MID_TEAM_PART, "")      # 그 일 안의 판단·사람과의 과정·결과의 크기만
# '먼저 물을 것은 리더 본인이 직접 한 말·행동이다'는 '그 뒤' 열린 질문과 부딪혀 뺐다(짧은 사례의 꼬리 질문 하나가 이 질문일 수 있다)
_S5_MID_THEN = _S5_MID_NEXT_RE.sub("", S_KIND_S5["mid"].replace(_S5_MID_Q_OLD, S5_THEN_LINES).replace(ONE_ASK_LINE, _S5_ONE_ASK_FIRST))
assert _S5_THEN_SLOT in _S5_MID_THEN
_S5_WRAP_THEN = S_KIND_S5["wrap"].replace(_S5_WRAP_NEW[1], S5_THEN_LINES + "- 물음은 하나다.\n")
# (P26-12 1) 실행력 — 그 일이 어떻게 마무리됐는지
_S5_MID_THEN_EXEC = _S5_MID_THEN.replace(S5_THEN_LINES, S5_THEN_EXEC_LINES)
_S5_WRAP_THEN_EXEC = _S5_WRAP_THEN.replace(S5_THEN_LINES, S5_THEN_EXEC_LINES)
assert S5_THEN_EXEC_LINES in _S5_MID_THEN_EXEC and S5_THEN_EXEC_LINES in _S5_WRAP_THEN_EXEC
# (P26-13 3) 짧은 사례의 꼬리 질문 — 그 건·그 사람이 아니라 그 뒤로 그런 종류의 일을 리더와 팀이 어떻게 하는지
_S5_MID_THEN_SHORT = _S5_MID_THEN.replace(S5_THEN_LINES, S5_THEN_SHORT_LINES)
assert S5_THEN_SHORT_LINES in _S5_MID_THEN_SHORT and _S5_THEN_SLOT in _S5_MID_THEN_SHORT
# ladder — '방금 한 답의 대목을 짚어 청한다' · '먼저 물을 것은 리더 본인의 말·행동' · '그다음에 물을 것' 줄 자리에 아래의 차례가 들어간다
_S5_MID_LADDER = _S5_MID_NEXT_RE.sub("", S_KIND_S5["mid"].replace(_S5_MID_Q_OLD, "").replace(ONE_ASK_LINE, _S5_ONE_ASK_FIRST))
S5_PICK_HEAD = ("- 이번에 물을 것은 아래 차례에서 고른다. 위에서부터 차례로 견주어, 이 일의 대화에서 아직 드러나지 않은 첫째 것 하나만 묻는다. "
                "그 아래에 적힌 것은 이번에 묻지 않는다.\n")
S5_PICK_NONE_SAID = "- 리더가 없다, 모른다, 본 적 없다고 답한 것은 드러난 것으로 친다. 다시 묻지 않는다.\n"
# (2026-12-11 P26-11 1) 모델이 말 안에 표지를 적는 방식은 버렸다 — p2610: '[겨냥 번호] 1' · '[겨냥 번호: 3]' · '[1]' 로 적혀 숫자 둘이 리더에게 나갔고,
#   다섯 턴 모두 번호를 읽지 못해 낱말로 짐작했다(하나는 틀리게, 하나는 기록 없이). 고른 것은 말과 다른 칸으로 받는다 — 차례가 있는 턴은 출력이 JSON 한 덩어리이고
#   (shown 이미 드러난 번호들 · aim 이번에 물을 번호 · receive 받는 말 · question 질문), 리더에게는 receive 와 question 만 나간다.
#   shown 이 '무엇이 이미 드러났는지'를 먼저 적는 자리다 — 드러난 것은 그 사례의 원장(v2_shown)에 적어 다음 턴의 차례에서 빼고, 모두 드러났으면 닫는다(P26-11 3).
# (P26-13 6) 방금 답만이 아니라 이 일에서 한 앞의 답들까지 본다 — p2612h 조직 t14: 두 턴 앞 답에 기준과 근거가 있었는데 "그 기준은 어떻게 정해졌습니까"를 물었다
S5_SHOWN_LINE = ("- 리더의 방금 답만이 아니라 이 일에서 한 앞의 답들(두 턴 앞의 답까지)을 함께 본다. 그 가운데 어디에든 그 내용이 한 문장이라도 있으면 드러난 것이다. "
                 "드러난 것은 다시 묻지 않는다 — 턴을 채우려고 이미 들은 것을 되묻지 않는다.\n")
S5_SHOWN_HINT_HEAD = "[앞의 답을 다시 읽을 차례 — 리더가 이 일의 앞선 답에서 이미 말했을 수 있다. 말했으면 shown 에 넣고 다시 묻지 않는다]"
SHOWN_LOOK_BACK = 3      # 방금 답 + 두 턴 앞 답까지
S5_LADDER_OUT_HEAD = (
    "\n\n[출력 — 이 턴]\n"
    "- 이 턴의 출력은 아래 꼴의 JSON 하나다. 코치가 할 말은 receive 와 question 의 값으로만 쓰고, JSON 밖에는 아무것도 쓰지 않는다.\n"
    '{"shown": [이 일의 대화에서 이미 드러난 차례 번호들], "aim": 이번에 물을 차례 번호, "receive": "받는 말 한 문장", "question": "질문 한 문장"}\n'
    "- shown 을 먼저 채운다. 리더가 없다, 모른다고 답한 것도 shown 에 넣는다.\n"
    "- aim 은 shown 에 없는 번호 가운데 가장 위의 것 하나다. receive 와 question 의 값에는 번호, 괄호, 차례의 문구를 넣지 않는다.\n")
S5_LADDER_OUT_ELSE = {
    "close": "- 차례의 것이 모두 드러났으면 aim 은 0 이고, receive 와 question 은 빈 문자열로 둔다.\n",
    "act": "- 차례의 것이 모두 드러났으면 aim 은 0 이고, question 에는 그 일에서 리더가 내린 판단이나 결과의 크기 가운데 덜 드러난 것을 묻는다.\n",
}
S5_PICK_ELSE = {      # 차례가 없는 턴(글 출력)에서만 쓴다
    "close": "- 차례의 것이 모두 드러났으면 질문 대신 [닫음] 이라고 쓴다.\n",
    "act": "- 차례의 것이 모두 드러났으면 그 일에서 리더가 내린 판단이나 결과의 크기 가운데 덜 드러난 것을 묻는다.\n",
}
_S5_WRAP_CLOSE_LINE = "- 물을 것이 없으면 [닫음] 이라고만 쓴다.\n"
assert _S5_WRAP_CLOSE_LINE in S_KIND["wrap"]


def ladder_out_lines(kind: str, can_close: bool) -> str:
    return S5_LADDER_OUT_HEAD + S5_LADDER_OUT_ELSE["close" if (kind == "wrap" or can_close) else "act"]


def parse_ladder(raw: str | None, n_items: int) -> dict | None:
    """차례가 있는 턴의 출력(JSON) — {'shown': [번호…], 'aim': 번호 | 0 | None, 'receive': 글, 'question': 글}. JSON 이 아니면 None(글 출력으로 다룬다)."""
    import json
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(d, dict) or not any(k in d for k in ("question", "aim", "shown")):
        return None

    def _num(v) -> int | None:
        try:
            return int(str(v).strip())
        except (TypeError, ValueError):
            return None
    shown = sorted({n for n in (_num(x) for x in (d.get("shown") if isinstance(d.get("shown"), list) else [])) if n is not None and 1 <= n <= n_items})
    aim = _num(d.get("aim"))
    if aim is not None and not (0 <= aim <= n_items):
        aim = None
    return {"shown": shown, "aim": aim, "receive": clean(str(d.get("receive") or "")).strip(), "question": clean(str(d.get("question") or "")).strip()}


# (P26-11 1) 마지막 거름 — 코치의 말에 안쪽 표지가 남아 있으면 내보내지 않는다: 대괄호 · '겨냥' · '번호' · 끝에 홀로 붙은 숫자
_S5_MARK_RE = re.compile(r"[\[\]［］【】]|겨냥|번호|(?<=[?.!…])\s*\(?\d{1,2}\)?[.)]?\s*$|^\s*\(?\d{1,2}\)?[.)]?\s*$|\s\d{1,2}\s*$", re.M)
_S5_MARK_STRIP_RE = re.compile(r"\s*[\[［【][^\]］】\n]{0,24}[\]］】]\s*(?:[:：]?\s*\d{1,2}\b)?|[\[\]［］【】]|^\s*\(?\d{1,2}\)?[.)]?\s*$", re.M)
_S5_MARK_TAIL_RE = re.compile(r"(?<=[?.!…])\s*\(?\d{1,2}\)?[.)]?\s*$|\s\d{1,2}\s*$")


def mark_leak(text: str | None, leader_texts: list[str] | str | None = None) -> bool:
    """코치의 말에 안쪽 표지가 있는가 — 대괄호 · '겨냥' · '번호' · 끝에 홀로 붙은 숫자. '겨냥'·'번호'는 리더가 이 일에서 쓴 낱말이면 세지 않는다."""
    t = (text or "").strip()
    said = leader_texts if isinstance(leader_texts, str) else " ".join(leader_texts or [])
    for m in _S5_MARK_RE.finditer(t):
        if m.group(0) in ("겨냥", "번호") and m.group(0) in said:
            continue
        return True
    return False


def strip_marks(text: str | None) -> str:
    """안쪽 표지를 뗀다 — 대괄호로 싼 토막(뒤에 붙은 숫자 포함) · 홀로 선 숫자 줄 · 끝에 홀로 붙은 숫자."""
    t = _S5_MARK_STRIP_RE.sub(" ", text or "")
    prev = None
    while prev != t:
        prev = t
        t = _S5_MARK_TAIL_RE.sub("", t.rstrip())
    return re.sub(r"[ \t]{2,}", " ", t).strip()
S5_ALL_ASKED_LINE = "- 그 일 뒤에 관한 것(어디서 나온 방식인지, 그 뒤에 또 쓴 일, 팀이 지금 어떻게 하는지)은 이 일에서 이미 한 번씩 물었다. 같은 것을 다시 묻지 않는다.\n"
S5_ALL_ASKED_ELSE = {
    "close": "- 더 물을 것이 없으면 질문 대신 [닫음] 이라고 쓴다.\n",
    "act": "- 이번에는 그 일에서 리더가 내린 판단이나 결과의 크기 가운데 덜 드러난 것을 묻는다.\n",
}
S5_SPREAD_ASKED_LINE = "- 이 일에서 팀 밖에 관해서는 이미 물었다. 다시 묻지 않는다.\n"
S5_SPREAD_LAST_LINE = "- 팀 밖에 관한 것은 위의 묻는 방향이 모두 드러났을 때에만 묻는다.\n"
S5_BEST_NO_SPREAD_LINE = "- 이 일에서는 팀 밖으로 이어졌는지를 묻지 않는다.\n"
# (2026-12-11 P26-13 3) 여는 답에 '그 뒤'가 이미 있는 짧은 사례(tail)의 꼬리 질문 — p2612h 일 사례(절차서): 여는 답에 '다른 본부들도 따라 쓴다'가 있었는데
#   "그 절차서를 처음 팀에 내놓으셨을 때, 어떻게 하셨습니까"를 물었다(의도 4.5 → 3.0). 리더가 팀 밖을 말했으면 넓어진 데서 리더가 직접 한 일을 묻고(tail_as 'own'),
#   그 밖에는 리더가 꺼낸 것 가운데 아직 비어 있는 가장 아래 칸을 차례에서 고른다(tail_as 'ladder' — 깊은 사례의 ladder 와 같은 차례·출력). 실행력은 P26-9 조립 그대로.
S5_TAIL_OWN_LINE = ("- 리더의 답에 이 방식이 팀 밖에서도 쓰인다는 말이 있다. 이번에 물을 것은 그렇게 넓어진 데서 리더 본인이 직접 한 일 하나다 — "
                    "누가 어떻게 넓혔는지가 답에서 드러나게 열어서 묻는다. 넓힌 뒤에 맡은 일은 그 물음에 함께 묶지 않는다. "
                    "그 방식을 처음 팀 안에서 어떻게 시작했는지는 이번에 묻지 않는다.\n")
_S5_ITEM = {
    "a_origin": "리더가 따른 기준이나 방식이 어떻게 나오게 됐는지 — " + _S5_ORIGIN_OPEN,
    "a_again": "그 방식을 그 뒤에 또 쓴 일 — 누구에게 몇 번인지가 답에서 드러나게 하되, 몇 번 했느냐고 세어 묻지 않는다.",
    "a_team": "그 일 뒤에 팀이 같은 일을 어떻게 하고 있는지 — 팀의 것이 됐는지를 확인하는 꼴로 묻지 않는다.",
    "a_own": "이 방식이 팀 밖에서도 쓰이게 된 데서 리더 본인이 직접 한 일 — 넓힌 뒤에 맡은 일은 함께 묶지 않는다.",
    "a_use": "팀 밖의 그 부서가 지금 그것을 어떤 일에 어떻게 쓰고 있는지 — 누가 넓혔는지는 다시 묻지 않는다.",
    "a_cad": "리더 본인이 지금도 이어 가는 방식 — 언제 어떻게 하고 있는지. 특정한 행동을 했는지를 묻지 않는다.",
    "a_rec": "그렇게 해 온 지 얼마나 됐는지, 또는 하고 나서 남겨 두는 것.",
}
S5_AIMS = tuple(_S5_ITEM) + ("then",)      # 사례 원장(v2_asked)에 적는 열쇠 — 사례당 한 번씩


def s5_items(sub_name: str | None, plan: str, asked: set[str] | list[str] | tuple[str, ...] | None) -> list[tuple[str, str]]:
    """ladder 단계의 차례 — 아래 단계부터. 이 일에서 이미 물은 것(asked)은 뺀다. 실행력(exec)은 차례가 없다(단계가 장애 대응과 달성으로 갈린다 — 머리 줄만).
      여섯(self·best): 지금도 이어 가는 방식 → 기간·남겨 두는 것
      되풀이형(repeat3): 또 쓴 일 → 팀이 지금
      그 밖: 어디서 나왔는지 → (팀원 상대 여섯) 또 쓴 일 → 팀이 지금
      팀 밖(own · use)은 리더가 말한 사례에서만 맨 끝에."""
    typ = s5_type(sub_name)
    if typ == "exec":
        return []
    if typ in ("self", "best"):
        keys = ["a_cad", "a_rec"]
    else:
        keys = ([] if typ == "repeat3" else ["a_origin"]) + (["a_again"] if (typ == "repeat3" or s5_team_facing(sub_name)) else []) + ["a_team"]
        keys += [f"a_{plan}"] if plan in ("own", "use") else []
    done = set(asked or ())
    return [(k, _S5_ITEM[k]) for k in keys if k not in done]


def _ladder_lines_s5(kind: str, sub_name: str | None, plan: str, items: list[tuple[str, str]], can_close: bool) -> str:
    """차례가 있으면 그 차례(출력 꼴은 ladder_out_lines 가 지시문 끝에 붙인다), 없으면 글 출력의 줄."""
    spread = {"best": S5_BEST_NO_SPREAD_LINE, "none": SPREAD_NONE_LINE, "prior": SPREAD_PRIOR_LINE}.get(plan, "")
    if plan in ("own", "use") and not any(k in ("a_own", "a_use") for k, _ in items):
        spread = S5_SPREAD_ASKED_LINE
    other = "close" if (kind == "wrap" or can_close) else "act"
    if not items:
        if s5_type(sub_name) == "exec":
            return S5_LADDER_LINE + S5_WORDS_LINE + S5_PICK_NONE_SAID + spread
        return S5_ALL_ASKED_LINE + ("" if kind == "wrap" else S5_ALL_ASKED_ELSE[other]) + spread      # 마무리 턴에는 닫음 줄이 이미 있다
    rows = "".join(f"  {i}) {t}\n" for i, (_, t) in enumerate(items, 1))
    return S5_PICK_HEAD + rows + S5_PICK_NONE_SAID + S5_SHOWN_LINE + S5_WORDS_LINE + spread


# 여는 답에 '그 뒤'가 이미 들어 있는가 — 지금·요즘·그 뒤로 이어지는 것을 말한 대목
_S5_THEN_SAID_RE = re.compile(r"지금[은도]|요즘[은도]?|현재[는도]?|그\s*(?:뒤|후|이후)(?:로|부터)|이후로|그때부터|아직도|여전히|이어\s*오고|이어지고\s*있"
                              r"|계속\s*(?:쓰|하|이어)|째\s*(?:쓰|하|이어)")


def then_said(answer: str | None) -> bool:
    return bool(_S5_THEN_SAID_RE.search(answer or ""))


def s5_stage(mode: str, case: list[tuple[str, str]] | None, asked: set[str] | list[str] | None, *, single_tail: bool, prior: bool) -> str:
    """이 턴의 단계 — 사례 대화와 이 일에서 이미 물은 것만으로 정한다(슬롯 판정과 동시에 도는 미리 부르는 호출도 같은 값이 나온다).
      'prior' 같은 일을 다시 꺼낸 턴 · 'tail' 짧은 사례의 꼬리 질문(여는 답에 '그 뒤'가 이미 있다) — 둘 다 P26-9 조립
      'then'  '그 뒤' 열린 질문 — 짧은 사례의 꼬리 질문(여는 답에 '그 뒤'가 없다) · 깊은 사례의 둘째 중간 턴 · 아직 묻지 못한 마무리 턴
      'act'   깊은 사례의 첫 중간 턴(여는 답 바로 뒤) · 'ladder' '그 뒤'를 물은 뒤"""
    users = [t for r, t in (case or []) if r == "user"]
    if mode == "mid" and prior:
        return "prior"
    if mode == "mid" and single_tail:
        return "tail" if then_said(users[0] if users else "") else "then"
    if "then" in set(asked or ()):
        return "ladder"
    if mode == "wrap":
        return "then"
    return "act" if len(users) <= 1 else "then"


_S5_AIM_RE = re.compile(r"\[\s*겨냥\s*[:：]?\s*(\d)\s*번?\s*\]")
_S5_AIM_LINE_RE = re.compile(r"^\s*겨냥\s*[:：]?\s*(\d)\s*번?\s*$", re.M)
_S5_AIM_STRIP_RE = re.compile(r"\s*\[\s*겨냥[^\]\n]{0,12}\]\s*|^\s*겨냥\s*[:：]?\s*\d\s*번?\s*$", re.M)


def split_aim(raw: str | None) -> tuple[str, int | None]:
    """(표지를 뗀 글, 고른 번호 | None) — 표지는 어떤 꼴로 남든 리더에게 나가지 않게 뗀다.
    (P26-11 1) 지시문은 이제 이 표지를 청하지 않는다 — 차례가 있는 턴이 JSON 이 아닌 글로 돌아왔을 때만 쓰는 뒷문이다(strip_marks 가 그 밖의 꼴을 뗀다)."""
    t = raw or ""
    m = _S5_AIM_RE.search(t)
    if m is None:
        m2 = _S5_AIM_LINE_RE.search(t)
        n = int(m2.group(1)) if m2 else None
    else:
        n = int(m.group(1))
    return _S5_AIM_STRIP_RE.sub(" ", t).strip(), n


_S5_AIM_GUESS = (      # 표지가 없을 때만 쓰는 낱말 판별(기록 aim 뒤에 '?')
    ("a_use", re.compile(r"(?:부서|본부|전사|다른\s*팀)[^?]*(?:지금|요즘|어떻게\s*쓰|어디에\s*쓰)")),
    ("a_own", re.compile(r"(?:부서|본부|전사|다른\s*팀|팀\s*밖)")),
    ("a_origin", re.compile(r"어디서|어디에서\s*(?:나|왔|가져)|누가[^?]*(?:정|만들|짰)|어떻게\s*(?:정해|만들어|생기|나오|나왔)|처음")),
    ("a_again", re.compile(r"또\s|다시\s*(?:쓰|써)|그\s*뒤에도|다른\s*(?:자리|때|일|팀원|사람|회의|상황)")),
    ("a_team", re.compile(r"팀")),
    ("a_rec", re.compile(r"얼마나\s*(?:됐|되셨|오래)|언제부터|남겨|적어\s*두")),
    ("a_cad", re.compile(r"언제|얼마나\s*자주|어떤\s*때|지금도|요즘")),
)


def s5_aim(stage: str | None, items: list[tuple[str, str]] | None, n: int | None, text: str | None) -> str:
    """이 턴이 겨냥한 것 — act · then · tail · prior · a_*(차례의 열쇠) · '?'(알 수 없음). 표지가 없으면 낱말로 짐작하고 끝에 '?'를 붙인다."""
    if stage != "ladder":
        return stage or ""
    keys = [k for k, _ in (items or [])]
    if n is not None and 1 <= n <= len(keys):
        return keys[n - 1]
    if n == 0 or not keys:
        return "act"
    q = _last_question(text)
    return next((k + "?" for k, rx in _S5_AIM_GUESS if k in keys and rx.search(q)), "?")


# (P26-14 7) 행동을 묻는 턴의 질문이 기준·방식이 어디서 나왔는지를 이미 물은 꼴
_S5_ACT_ORIGIN_RE = re.compile(r"어떤\s*기준|무슨\s*기준|기준(?:은|을|이)\s[^?]{0,16}(?:정|세우|잡)|무엇을\s*보고|뭘\s*보고|어떻게\s*(?:정하|정해|정했|짜|골랐|고르)|어디서\s*(?:나|가져)")


def note_asked(ep: dict, text: str | None, meta: dict | None) -> None:
    """사례 원장에 이 턴이 물은 것을 적는다 — 종전의 팀의 방식·팀 밖(asked_kinds)에 더해, 5점 척도에서는 이 턴이 겨냥한 것(then · a_*)과 '그 뒤' 질문 문장.
    스위치가 꺼져 있으면 종전과 같은 값이다."""
    kinds = set(ep.get("v2_asked") or []) | asked_kinds(text)
    if s5_on():
        aim = str((meta or {}).get("aim") or "").rstrip("?")
        if aim in S5_AIMS:
            kinds.add(aim)
        if aim == "then":
            ep["then_q"] = _last_question(text)
        if aim == "act" and _S5_ACT_ORIGIN_RE.search(_last_question(text)):
            kinds.add("a_origin")      # (P26-14 7) 행동을 묻는 턴이 이미 '무엇을 보고 정했는지'를 물었다 — 차례에서 같은 칸을 다시 묻지 않는다(p2613l 일 t9·t11)
        note_shown(ep, meta)
    ep["v2_asked"] = sorted(kinds)


# (2026-12-11 P26-12 4) 모델이 '드러났다'고 적은 것은 리더의 말에 그 내용이 있을 때만 받아들인다 — p2611: '어디서 나온 방식인지'를 리더가 말하지 않았는데
#   드러났다고 적은 것이 두 건(성과 사례 1 · 사람 갈등관리). 낱말로 본다 — 그 내용을 말할 때 나오는 말이 리더의 답(이 일 전체)에 하나라도 있는가.
#   넉넉하게 잡는다(말했는데 못 알아보면 이미 들은 것을 다시 묻게 된다). 없다·그 한 번뿐이라는 답도 드러난 것이다.
# (P26-15 2) 기억나지 않는다는 말 — '기억이 잘 안 나요' · '생각이 잘 안 납니다'(p2614l 사람 t26: 꾸미는 말 '잘'이 끼어 걸리지 않았다)
_S5_NO_RECALL = (r"기억(?:이|은|도)?\s*(?:잘\s*|별로\s*|딱히\s*|전혀\s*|통\s*)?(?:안|나지)"
                 r"|생각(?:이|은|도)?\s*(?:잘\s*|별로\s*|딱히\s*|전혀\s*|통\s*)?(?:안\s*나|안\s*납|나지\s*않)")
_S5_NONE_SAID = r"따로[^.?!]{0,12}없|아직\s*없|없습니다|없었습니다|한\s*번(?:뿐|입니다|이었)|모르겠|" + _S5_NO_RECALL
_S5_SHOWN_RX: dict[str, "re.Pattern"] = {
    "a_origin": re.compile(
        r"(?:제가|저는|저도)\s*(?:[가-힣]+\s+){0,3}?(?:만들|만든|정했|정한|짰|짠|붙였|넣었|써\s*갔|생각한|생각해서|고안|정리해서|제안해서)"
        r"|직접\s*(?:만들|정했|정한|짰|짠|정리)|내려온|물려받|전임|본떠|배운|배워\s*온|가져온|가져왔|참고(?:했|해서|한)"
        r"|(?:을|를|것을)\s*기준으로\s*(?:삼았|삼고|잡았|잡고|정했|했)|기준(?:은|을)\s[^.?!]{0,30}(?:에서|보고|따져|견줘)\s*(?:정했|잡았|나왔|가져)"      # (P26-13 6)
        r"|(?:규정|기준|절차|양식|틀|방식|지표)(?:에|이|은|는)\s*(?:원래\s*)?(?:있는|있던|있었)"
        r"|(?:팀원들?|같이|함께)(?:과|이|와)?\s[^.?!]{0,16}(?:정했|만들었|짰|고쳤|골랐)"
        r"|(?:기준|방식|방법)[^.?!]{0,24}(?:없|않)"),      # (P26-14 7) 따로 세운 기준·방식이 없다는 답 — 다시 묻지 않는다(p2613l 조직 t15)
    "a_again": re.compile(r"두\s*번|세\s*번|네\s*번|\d+\s*번|번\s*더|[두세네]\s*(?:명|사람)|다른\s*(?:팀원|사람|과정|자리|일)[^.?!]{0,24}(?:에게|에도|에서도|도)"
                          r"|또\s|다시\s*(?:썼|했|적용)|에도\s*(?:같은|그|이)|때마다|분기(?:마다|에도|와)|같은\s*(?:식|순서|방식)으로|" + _S5_NONE_SAID),
    "a_team": re.compile(r"팀원들?(?:이|은|도|끼리)\s|팀\s*규칙|팀에서(?:는|도)?\s|팀(?:이|은)\s|돌아가며|" + _S5_NONE_SAID),
    "a_own": re.compile(r"부서|본부|전사|인사팀|다른\s*팀|[가-힣]{2,}팀(?:장|에|이|과|의|은)"),
    "a_use": re.compile(r"부서|본부|전사|인사팀|다른\s*팀|[가-힣]{2,}팀(?:장|에|이|과|의|은)"),
    "a_cad": re.compile(r"마다|매주|매달|매일|요일|첫\s*주|그때그때|정해\s*(?:둔|놓)|주에\s*한|달에\s*한|분기|" + _S5_NONE_SAID),
    "a_rec": re.compile(r"[가-힣\d]\s*년|개월|달\s*(?:째|쯤|동안|전부터)|주\s*째|째\s|부터|적어|적습|남겨|기록|노트|일지|대장|파일|폴더|" + _S5_NONE_SAID),
}


def shown_ok(key: str, leader_texts: list[str] | str | None) -> bool:
    """차례의 그것(key)이 리더의 말에 실제로 있는가(낱말 기준 — 넉넉하게)."""
    rx = _S5_SHOWN_RX.get(key)
    said = leader_texts if isinstance(leader_texts, str) else " ".join(leader_texts or [])
    return bool(rx and rx.search(said))


def shown_hint(items: list[tuple[str, str]] | None, leader_texts: list[str] | None, look_back: int = SHOWN_LOOK_BACK) -> list[int]:
    """(P26-13 6) 차례 가운데 리더가 방금 답 앞의 답(두 턴 앞까지)에서 이미 말했을 수 있는 것의 번호 — 낱말 기준의 어림이라 코드가 드러났다고 정하지 않고,
    모델이 앞의 답을 다시 읽게 입력에 알린다(판단은 모델이 shown 에 적고, 그것을 shown_ok 가 확인한다)."""
    prev = [t for t in list(leader_texts or [])[-int(look_back):-1] if t]
    if not prev:
        return []
    return [i for i, (k, _) in enumerate(items or [], 1) if shown_ok(k, prev)]


def shown_hint_block(nums: list[int] | None) -> str:
    return (f"{S5_SHOWN_HINT_HEAD}\n- 차례 {', '.join(str(n) for n in nums)}번\n\n") if nums else ""


def note_shown(ep: dict, meta: dict | None) -> None:
    """(P26-11 3) 차례의 것 가운데 모델이 이미 드러났다고 적은 것을 사례 원장(v2_shown)에 적는다 — 다음 턴의 차례에서 빠진다. 5점 척도에서만 부른다."""
    shown = [k for k in ((meta or {}).get("shown") or []) if k in _S5_ITEM]
    if shown:
        ep["v2_shown"] = sorted(set(ep.get("v2_shown") or []) | set(shown))
    if (meta or {}).get("then_none"):
        # (P26-15 5) '그 뒤' 질문의 답이 없다는 답뿐이라 닫았다 — 닫힌 사유를 따로 적는다(p2614l 사람 사례 2: 상태 기계의 값 'stalled'만 남아 '진전 없음'으로 읽혔다).
        #   상태 값(status)은 그대로 둔다 — 매핑과 채점은 종전과 같다.
        ep["close_why"] = "then_none"


def asked_of(ep: dict | None) -> list[str]:
    """이 사례에서 이미 물은 것 — 5점 척도에서는 이미 드러났다고 적힌 것(v2_shown)도 차례에서 빼도록 함께 넘긴다. 꺼져 있으면 v2_asked 그대로."""
    out = list((ep or {}).get("v2_asked") or [])
    if s5_on():
        out += [k for k in ((ep or {}).get("v2_shown") or []) if k not in out]
    return out


def area_then_qs(store: dict | None, chapter: str | None) -> list[str]:
    """이 영역의 사례 원장에 적힌 '그 뒤' 질문들 — '지금' 뼈대의 영역당 횟수를 세는 데 쓴다. 꺼져 있으면 빈 목록."""
    if not s5_on():
        return []
    return [str(e["then_q"]) for e in (((store or {}).get("episodes") or {}).get(chapter or "") or []) if isinstance(e, dict) and e.get("then_q")]


def session_then_qs(store: dict | None) -> list[str]:
    """이 세션의 사례 원장에 적힌 '그 뒤' 열린 질문들(영역을 넘어) — 꺼져 있으면 빈 목록."""
    if not s5_on():
        return []
    return [str(e["then_q"]) for eps in ((store or {}).get("episodes") or {}).values() for e in (eps or []) if isinstance(e, dict) and e.get("then_q")]


def then_avoid_block(qs: list[str] | None) -> str:
    qs = [q for q in (qs or []) if q]
    return ("[앞의 다른 일에서 쓴 질문 — 같은 틀로 쓰지 않는다]\n" + "\n".join(f"- {q}" for q in qs[-4:]) + "\n\n") if qs else ""


# ── 출력 검사 ─────────────────────────────────────────────────────────────────────────────────────────────────
def _cycle_word(t: str | None) -> bool:
    """명사 '주기'(주기적 포함)가 있는가 — '-아/어 주기'(알려 주기, 넘겨주기)의 '주기'는 세지 않는다."""
    t = t or ""
    for m in re.finditer("주기", t):
        if t[m.end():m.end() + 1] == "적":
            return True
        c = t[:m.start()].rstrip()[-1:]
        if c and "가" <= c <= "힣":
            code = ord(c) - 0xAC00
            if code % 28 == 0 and (code // 28) % 21 in (0, 1, 4, 5, 6, 7, 9, 10, 14, 15):      # 받침 없는 ㅏㅐㅓㅔㅕㅖㅘㅙㅝㅞ — 이음 어미 '-아/어'
                continue
        return True
    return False


def _rx(p: str):
    return re.compile(p).search


# 기준 낱말 — 코치가 먼저 쓰지 않는다(리더가 이 일을 말하며 쓴 낱말은 받아도 된다). 앞의 여덟은 지시문(P26-10)의 것, 뒤의 여섯은 같은 뜻으로 쓰이는 말.
S5_CRIT_WORDS: tuple[tuple[str, object], ...] = (
    ("자리 잡다", _rx(r"자리(?:를)?\s*잡")), ("정착", _rx(r"정착")), ("팀의 방식", _rx(r"팀의\s*(?:방식|것)")),
    ("받아들여 쓰다", _rx(r"받아들여(?:서)?\s*(?:쓰|써)")), ("주기", _cycle_word), ("기록", _rx(r"기록")), ("확산", _rx(r"확산")), ("제도", _rx(r"제도")),
    ("뿌리내리다", _rx(r"뿌리\s*(?:를\s*)?내")), ("안착", _rx(r"안착")), ("내재화", _rx(r"내재화")), ("정례", _rx(r"정례")), ("표준", _rx(r"표준")),
    ("공식화", _rx(r"공식화|공식\s*(?:제도|기준|절차)")),
)


def crit_words(text: str | None, leader_texts: list[str] | str | None) -> list[str]:
    """코치의 말에 든 기준 낱말 가운데 리더가 이 일에서 쓰지 않은 것."""
    said = leader_texts if isinstance(leader_texts, str) else " ".join(leader_texts or [])
    return [name for name, hit in S5_CRIT_WORDS if hit(text or "") and not hit(said)]


# 무엇이 확인됐고 무엇이 남았는지를 드러내는 말
_S5_STATE_RE = re.compile(
    r"아직\s*(?:듣지|나오지|드러나지|확인(?:되지|하지)|말씀(?:하지|을\s*듣지)|여쭙지|묻지)|듣지\s*못|들어\s*보지\s*못"
    r"|까지\s*(?:오셨|왔|이르|되셨|됐|가셨|갔)[가-힣]*(?:다니|군요|네요|다면|으니|는데)"
    r"|이\s*정도(?:로|면|까지|라면)|(?:됐|되었|되셨|잡혔|이어졌|퍼졌|굳었)다면"
    r"|확인(?:됐|되었|이\s*됐|했)(?:습니다|네요|군요|으니|고)|남(?:은|아\s*있는)\s*(?:것|부분|대목|질문|하나)"
    r"|충분히\s*(?:들었|나왔|드러났|알겠)|(?:여기|거기|그것)까지는\s*(?:들었|알겠|나왔|확인|분명)|(?:는|은)\s*(?:이미|잘)\s*(?:들었|알겠)(?:습니다|고|으니)")


def state_talk(text: str | None) -> bool:
    return bool(_S5_STATE_RE.search(text or ""))


# 예·아니오로 끝나는 질문 — 끝맺음 꼴로 본다. 의문사가 있어도 '…보신 적이 있습니까' 꼴은 답이 예·아니오로 끝난다.
_S5_WH_RE = re.compile(r"무엇|무슨|뭐|뭘|어떤|어떻|어땠|어떠|어느|어디|언제|누구|누가|누굴|얼마|몇\s|왜|어째서")
_S5_YN_EXIST_RE = re.compile(
    r"(?:적|일|것|게|곳|때|장면|경우|사람|분|사례|부분|변화|계기|순간|점|바)(?:이|가|은|는|도)?\s*(?:따로\s*|혹시\s*|또\s*|더\s*)?"
    r"(?:있(?:습니까|으십니까|으셨습니까|었습니까|나요|으신가요|으셨나요|었나요|을까요|는지요|으세요|어요)|없(?:습니까|으십니까|었습니까|나요|으셨습니까))[?\s]*$")
_S5_YN_WH_HEAD_RE = re.compile(r"(?:무엇|뭐|무슨\s*[가-힣]+|어떤\s*[가-힣]+(?:\s[가-힣]+)?|어느\s*[가-힣]+|누가|누구)(?:이|가|들이|도)?\s*(?:더\s*|또\s*|따로\s*)?(?:있|없)[가-힣]*[?\s]*$")
_S5_YN_KNOW_RE = re.compile(r"(?:는지|은지|인지|을지|던지)[^?]{0,14}(?:아십니까|아시나요|아세요|기억(?:하십니까|나십니까|나시나요|하시나요)|보셨습니까|보셨나요|들으셨습니까|확인하셨습니까)[?\s]*$")


_S5_YN_BE_END_RE = re.compile(r"(?:있|없|됐|되었|되셨|됩|되)(?:습니까|으십니까|으셨습니까|었습니까|셨습니까|니까|나요|으신가요|으셨나요|었나요|을까요|는지요|으세요|어요)[?\s]*$")
# 절이 끝나는 자리 — 잇는 어미 뒤(쉼표가 있든 없든). 부사구 뒤의 쉼표('요즘은 어떤 식으로, …')에서는 끊지 않는다
_S5_CLAUSE_CUT_RE = re.compile(r"(?:는지|은지|인지|을지|던지|는데|은데|인데|지만|으며|면서)[,，]?\s+|(?:[가-힣]고|[가-힣]며|[가-힣]서|[가-힣]니|[가-힣]면)[,，]\s*")


def last_clause(question: str | None) -> str:
    """질문의 마지막 절 — 마지막 쉼표나 잇는 어미('…는지', '…는데', '…지만') 뒤. 끊을 곳이 없거나 남는 절이 두 어절에 못 미치면 질문 전체."""
    q = (question or "").strip()
    cuts = [m.end() for m in _S5_CLAUSE_CUT_RE.finditer(q)]
    for c in reversed(cuts):
        tail = q[c:].strip()
        if len(tail.split()) >= 2:
            return tail
    return q


def yn_end(question: str | None) -> bool:
    """질문이 예·아니오로 답이 끝나는 꼴로 맺었는가."""
    from diag_project.services.turn_checks import _FP_ASK_FOR_RE, is_request_ending
    q = (question or "").strip()
    if not q:
        return False
    if _S5_YN_WH_HEAD_RE.search(q):
        return False      # '어떤 일이 있었습니까' — 의문사가 있는 것 자체를 묻는다
    if _S5_YN_EXIST_RE.search(q) or _S5_YN_KNOW_RE.search(q):
        return True
    if is_request_ending(q) or _FP_ASK_FOR_RE.search(q):
        return False      # 청하는 꼴('…들려주시겠습니까')은 열린 물음이다
    # (P26-11 6) 마지막 절에 의문사가 없고 '있습니까·있었습니까·됐습니까' 류로 끝나면 예·아니오다 — 앞 절의 의문사는 세지 않는다
    #   (p2610 사람 t21: '…어디까지 맡기셨는지, 리더님이 따로 정하신 기준이 있었습니까?' — 앞 절의 '어디까지' 때문에 통과했다)
    last = last_clause(q)
    if last != q and _S5_YN_BE_END_RE.search(last) and not _S5_WH_RE.search(last):
        return True
    return not _S5_WH_RE.search(q)


SAME_Q_RATIO = 0.7


def q_overlap(a: str | None, b: str | None) -> float:
    from difflib import SequenceMatcher
    a, b = re.sub(r"[^가-힣0-9A-Za-z]", "", a or ""), re.sub(r"[^가-힣0-9A-Za-z]", "", b or "")
    return SequenceMatcher(None, a, b).ratio() if (a and b) else 0.0


def same_question(q: str | None, prev: list[str] | None) -> bool:
    return any(q_overlap(q, p) >= SAME_Q_RATIO for p in (prev or []) if p)


# 깨진 끝맺음 — '거시네요', '하시는 거시네요', '계시는 거네요' 류
_S5_BROKEN_RE = re.compile(r"거시(?:네요|군요|지요|죠)|시는\s*거(?:네요|군요|지요|죠|예요|에요)")
# (P26-14 7) '…때문이었다는 거군요' · '…라는 거네요' — 리더의 말을 풀이해 되돌리는 깨진 꼴(5점 척도 검사에서만 본다)
_S5_BROKEN_GEO_RE = re.compile(r"(?:다|라|자|냐)는\s*(?:거|것이|게)\s*(?:군요|네요|로군요|시군요|시네요)"
                               # (P26-15 5) '…요청하셨던 것이네요' · '…하신 것이네요'(p2614l 사람 t13) — 풀이말 뒤의 '것이네요·것이군요'. '그것이·이것이'는 아니다
                               # (P28-3 1) '…하신 거네요·…하신 거군요'는 받는 말의 맺는 꼴로 쓴다(판정) — 걸지 않는다. '…하신 것이네요'와 높임 없는 '…한 거네요'는 그대로 건다
                               r"|[가-힣]신\s*것이\s*(?:네요|군요|로군요)|(?:[던은는을]|[가-힣]한|[가-힣]인|[가-힣]된|[가-힣]른|[가-힣]운|[가-힣]준|[가-힣]본|[가-힣]낸|[가-힣]둔|[가-힣]쓴|[가-힣]긴|[가-힣]진|[가-힣]린)\s*(?:것이|거)\s*(?:네요|군요|로군요)")


# (P26-11 4) 과거·추측 어미 뒤에 높임 '-시-'가 다시 붙은 꼴 — '묶으셨시네요', '하셨시는', '했시니'(p2610 사람 t17). ㅆ 받침 글자 + '시' + 어미
_S5_SSI_TAIL = ("네요", "군요", "지요", "죠", "는", "니", "면", "고", "어", "었", "겠", "ㄴ", "ㄹ", "던", "며", "다", "습")


def _broken_ssi(text: str | None) -> bool:
    t = text or ""
    for m in re.finditer("시", t):
        c, nxt = t[m.start() - 1:m.start()], t[m.end():m.end() + 2]
        if c and "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 == 20 and any(nxt.startswith(x) for x in _S5_SSI_TAIL):
            return True
    return False


def ending_clash(text: str | None) -> str | None:
    """(P26-12 판정) 어미가 겹친 꼴 — conjugation.ending_clash 의 종류 이름 | None. 5점 척도 경로의 코치 말에서만 부른다."""
    from diag_project.services.conjugation import ending_clash as _ec
    return _ec(text)


def broken_end(text: str | None) -> bool:
    return bool(_S5_BROKEN_RE.search(text or "")) or _broken_ssi(text) or bool(ending_clash(text)) or bool(_S5_BROKEN_GEO_RE.search(text or ""))


def gate_clash(text: str | None) -> tuple[str, str | None]:
    """(P26-12 판정) 코치의 말이 나가는 자리의 마지막 거름 — 어미가 겹친 꼴이 든 평서문은 뗀다. 질문 문장에 남은 것은 그대로 두고 기록한다
    (이 자리에서는 다시 부르지 않는다). (글, 기록 '<종류>:cut<n>' | '<종류>:left' | None). 줄바꿈이 있는 글(안내문)은 줄 단위로 본다."""
    t = text or ""
    kind = ending_clash(t)
    if not kind:
        return t, None
    cut, out_lines = 0, []
    for line in t.split("\n"):
        if not ending_clash(line):
            out_lines.append(line)
            continue
        keep = []
        for x in split_sentences(line):
            if x.strip() and not is_question(x) and ending_clash(x):
                cut += 1
                continue
            keep.append(x.strip())
        out_lines.append(" ".join(k for k in keep if k))
    new = "\n".join(out_lines).strip()
    if not new or not cut:
        return t, f"{kind}:left"
    return new, (f"{kind}:cut{cut}" if not ending_clash(new) else f"{kind}:cut{cut}+left")


def recv_guess(recv: str | None) -> bool:
    """받는 말이 리더의 마음·어려움을 짐작하는 꼴(공감형)인가."""
    r = re.sub(r"\s+$", "", recv or "")
    return bool(r) and bool(_RECV_GUESS_END_RE.search(r) or _RECV_GUESS_RE.search(r) or _guess_get(r))


def s5_guess_n(case: list[tuple[str, str]] | None) -> int:
    """이 일에서 코치가 이미 쓴 짐작형 받는 말의 수."""
    return sum(1 for r, t in (case or []) if r == "model" and any(recv_guess(x) for x in recv_of(t)[:1]))


def recv_old(recv: str | None, leader_texts: list[str] | None) -> bool:
    """받는 말이 방금 답이 아니라 그 앞의 답을 받았는가 — 방금 답과 겹치는 내용 낱말이 없고 앞의 답과 둘 이상 겹친다."""
    lt = list(leader_texts or [])
    c = _chunks(recv)
    if not c or len(lt) < 2 or (c & _chunks(lt[-1])):
        return False
    return any(len(c & _chunks(x)) >= 2 for x in lt[:-1])


# 짐작형 받는 말을 이미 한 번 쓴 일 — 방금 답에 어려움을 말한 대목이 있어도 이번에는 답의 한 가지를 받는 꼴로
_S5_PLAIN_NO_HARD = "  · 리더의 방금 답에는 어려움·반대·압박·실패를 말한 대목이 없다. 어려웠겠다거나 부담됐겠다는 식으로, 답에 없는 어려움이나 마음을 지어 붙이지 않는다.\n"
assert _S5_PLAIN_NO_HARD in RECV_PLAIN_LINES
# (2026-12-11 P26-11 4·8) 5점 척도의 받는 말 지시 — p2610: 다시 쓴 11턴 가운데 9턴이 받는 말의 낱말 겹침(recv_copy — 내용 낱말 넷 이상)이었다.
#   지시의 길이·낱말 수를 검사 기준(셋)보다 조금 좁게 준다. 주어를 바꾸지 않는다 · 리더의 '제가'를 옮기지 않는다 · 말하지 않은 사실을 얹지 않는다(원칙만).
# (2026-12-11 P26-12 2) 받는 말의 낱말 검사를 풀었다 — 리더의 낱말을 받는 것은 받는 말의 본래 일이다. p2611: 사례 안 25턴 가운데 9턴이 낱말 겹침(recv_copy —
#   내용 낱말 넷 이상)으로 다시 썼고 5턴은 다시 써도 남았다. 걸리는 것은 리더의 한 문장을 거의 그대로 옮긴 것(60% 이상)과 열두 어절을 넘는 것뿐이다.
#   지시도 그에 맞춘다: 낱말 수 제한('둘까지')·여덟 어절을 걷어내고, '리더가 쓴 낱말로 짚되 문장을 통째로 옮기지 않는다'로.
_S5_RECV_LEN_OLD, _S5_RECV_LEN_NEW = "말하듯 짧게 받는 한 문장. 열 어절 이하.\n", "말하듯 짧게 받는 한 문장. 열 어절 안팎, 길어도 열두 어절.\n"
_S5_RECV_WORDS_OLD, _S5_RECV_WORDS_NEW = "(리더의 내용 낱말은 많아야 셋)", "(리더가 쓴 낱말로 짚되, 리더의 문장을 통째로 옮기지 않는다)"
_S5_RECV_HARD_OLD = ("받는 말: 리더가 방금 답에서 직접 말한 어려움(반대·압박·실패·부담 같은 것)에 반응하는 한 문장. 열다섯 어절 이하.\n",
                     "  · 리더가 쓴 낱말을 옮기지 않는다(리더의 내용 낱말은 많아야 셋). 들은 내용을 간추리지 않고")
_S5_RECV_HARD_NEW = ("받는 말: 리더가 방금 답에서 직접 말한 어려움(반대·압박·실패·부담 같은 것)에 반응하는 한 문장. 열두 어절 이하.\n",
                     "  · 리더의 문장을 통째로 옮기지 않는다. 들은 내용을 간추리지 않고")
assert all(RECV_HARD_LINES.count(x) == 1 for x in _S5_RECV_HARD_OLD)
# (2026-12-11 P26-13 1·2) 주어 — 리더의 답에서 그 일을 한 사람이 리더가 아니면 그 주어를 그대로 두고 높임 없이 받는다. 누가 했는지 확신할 수 없으면
#   행위자를 밝히지 않고 일이 주어인 꼴로. 리더를 어떤 사람·어떤 팀이라고 규정하지 않고 한 일을 받는다(p2612h: "…삼으시는 팀이시네요" · "…넘기시는 분이시네요").
S5_RECV_SUBJECT_LINE = ("  · 주어를 바꾸지 않는다 — 팀원이나 상대가 한 일을 리더가 한 일처럼 받지 않는다. 리더가 자신을 가리킨 말(제가, 저희)을 그대로 옮기지 않는다. "
                        "리더가 말하지 않은 사실을 얹지 않는다 — 리더가 그렇게 말하지 않았는데 남에게 시켰다거나 하게 했다는 꼴로 받지 않는다.\n"
                        "  · 리더의 답에서 그 일을 한 사람이 리더가 아니면(팀원, 팀원들, 다른 팀, 다른 부서) 그 사람을 주어로 두고 높임 없이 받는다. "
                        "리더가 하지 않은 일을 리더가 직접 했다고 받지 않는다. 누가 했는지 분명하지 않으면 누가 했는지를 밝히지 않고, 그 일이 주어인 꼴로 받는다.\n"
                        "  · 리더가 어떤 사람인지, 어떤 팀인지를 규정하는 말로 받지 않는다. 리더가 방금 한 일을 받는다.\n"
                        # (P26-14 1) 하지 않은 일·없다고 한 것·잘 안 된 것은 받지 않는다 — 같은 답에 한 일이 있으면 그것을 받는다
                        "  · 리더가 하지 않은 일, 없다고 한 것, 잘 안 된 것을 문장으로 되짚지 않는다. 같은 답에서 리더가 실제로 한 일 한 가지를 받는다. "
                        "이름씨 뒤에 '-이시네요', '-이시군요'를 붙여 맺지 않는다.\n")
# (P26-14 1) 없다·모르겠다·기억나지 않는다·그때 한 번뿐이라는 답의 턴 — 받는 말은 코드가 짧은 한마디를 붙인다(모델은 질문만 쓴다)
S5_RECV_NONE_LINES = ("- 받는 말: 이번 턴에는 쓰지 않는다 — 정해 둔 짧은 한마디가 질문 앞에 놓인다. 리더가 없다, 모른다, 하지 않았다고 한 것을 "
                      "문장으로 되짚지 않는다. 질문 한 문장만 쓴다.\n")
assert _S5_RECV_LEN_OLD in RECV_PLAIN_LINES and RECV_PLAIN_LINES.count(_S5_RECV_WORDS_OLD) == 1
assert _RECV_COMMON_LINES in RECV_PLAIN_LINES and _RECV_COMMON_LINES in RECV_HARD_LINES
S5_RECV_PLAIN_LINES = (RECV_PLAIN_LINES.replace(_S5_RECV_LEN_OLD, _S5_RECV_LEN_NEW).replace(_S5_RECV_WORDS_OLD, _S5_RECV_WORDS_NEW)
                       .replace(_RECV_COMMON_LINES, S5_RECV_SUBJECT_LINE + _RECV_COMMON_LINES))
S5_RECV_HARD_LINES = (RECV_HARD_LINES.replace(_S5_RECV_HARD_OLD[0], _S5_RECV_HARD_NEW[0]).replace(_S5_RECV_HARD_OLD[1], _S5_RECV_HARD_NEW[1])
                      .replace(_RECV_COMMON_LINES, S5_RECV_SUBJECT_LINE + _RECV_COMMON_LINES))
S5_RECV_AGAIN_LINES = S5_RECV_PLAIN_LINES.replace(
    _S5_PLAIN_NO_HARD, "  · 이 일에서는 어려움을 헤아리는 말을 이미 한 번 했다. 이번에는 어려웠겠다거나 부담됐겠다는 식의 짐작을 붙이지 않는다.\n")
assert _S5_PLAIN_NO_HARD in S5_RECV_PLAIN_LINES

# (P26-11 4) 리더 본인의 어려움인가 — 남들 사이의 갈등('두 팀원이 부딪혔을 때')은 리더가 말한 어려움이 아니다(p2610 사람 t11: 이 낱말로 공감형 지시가 나갔다)
_S5_OTHERS_CLASH_RE = re.compile(
    r"(?:두\s*(?:사람|팀원|명|분|팀|부서)|팀원들?|직원들?|구성원들?|동료들?|서로|둘이|[가-힣]+끼리|사이(?:에|의|에서|가))[^.?!]{0,24}?"
    r"(?:갈등|마찰|충돌|엇갈|부딪|맞서|대립|다투|다퉜|다툼|싸우|싸웠)[가-힣]*")


# (2026-12-11 P26-12 2) 공감형 받는 말의 조건을 좁힌다 — 리더 본인의 어려움·반대·압박·실패가 낱말로 있을 때만. p2611 의 지어 붙인 공감 2건:
#   '급히 다른 방을 구해 … 삼십 분 늦게 시작'(부사)과 팀원의 말 '덜 답답하다고 했습니다'에 종전 낱말 판정(_HARD_SAID_RE)이 걸렸다.
#   ① 때·빠르기를 꾸미는 말(급하게·갑자기·늦어·밀려·촉박·겹쳐·한꺼번에)과 일어난 일의 이름(사고·장애·오류·누락)은 세지 않는다
#   ② 남이 한 말을 옮긴 대목('…다고 했습니다')과 남의 어려움을 말한 대목('지쳐 있던 팀원', '팀원이 힘들어했다')은 빼고 본다.
# 리더가 맞닥뜨린 것(반대·압박) — 남이 주어여도 리더가 겪은 일이다('팀원들이 반대해서 설득했습니다')
_S5_HARD_FACED_RE = re.compile(r"압박|압력|재촉|독촉|반대|반발|이의|항의|거절|거부|반론|문제를?\s*제기|맞서|대립")
# 겪은 어려움·실패·마음 — 남이 주어인 절과 남을 꾸미는 말에 든 것은 세지 않는다
_S5_HARD_OWN_RE = re.compile(
    r"어려(?:웠|움|워)|어렵(?:다|게|고|습)|힘들|힘든|힘겨|버거|벅찼|벅차|부담"
    r"|실패|무산|좌절|못\s*미치|미치지\s*못|미달|쉽지\s*않|만만치|포기"
    r"|난감|곤란|막막|당황|답답|속상|억울|불안|초조|조급|고민|스트레스|번아웃|지쳤|지치|지친")
_S5_OTHER_WHO = r"(?:팀원|직원|구성원|동료|후배|선배|상대|담당자|수강생|강사|고객|그분|그\s*사람|두\s*사람|[가-힣]+(?:팀장|본부장|부서장|담당))(?:님)?(?:들)?"
_S5_REPORTED_RE = re.compile(r"[^.?!,，]{0,60}?(?:다고|라고|냐고|자고|다며|라며|다는\s*(?:말|얘기|이야기|반응|의견))")      # 옮긴 말의 내용만 뺀다(뒤에 이어지는 리더 본인의 말은 남긴다)
_S5_OTHER_HARD_RE = re.compile(
    _S5_OTHER_WHO + r"(?:이|가|은|는|도|에게는|한테는)\s[^.?!,，]{0,30}"      # 남이 주어인 절
    r"|[가-힣]*(?:힘들|힘든|지쳐|지친|지치|버거|부담|불안|답답|속상|어려워)[가-힣\s]{0,12}?(?:팀원|직원|구성원|동료|후배|사람|분)(?=[가-힣]{0,2}[\s,.])")      # 남을 꾸미는 말


def hardship_own(answer: str | None) -> bool:
    """리더의 방금 답에 리더 본인이 겪은 어려움·반대·압박·실패를 말한 대목이 있는가(5점 척도) — 남들 사이의 갈등 · 남이 한 말을 옮긴 대목 ·
    남의 어려움을 말한 대목은 빼고, 때·빠르기를 꾸미는 말과 일어난 일의 이름은 세지 않는다."""
    t = _S5_OTHERS_CLASH_RE.sub(" ", answer or "")
    t = _S5_REPORTED_RE.sub(" ", t)
    if _S5_HARD_FACED_RE.search(t):
        return True
    t = _S5_OTHER_HARD_RE.sub(" ", t)
    return bool(_S5_HARD_OWN_RE.search(t))


# 받는 말이 리더의 1인칭을 옮겼거나, 리더가 말하지 않은 사동(시켰다·하게 했다)을 얹었다
_S5_FIRST_RE = re.compile(r"(?:^|[\s,])(?:제가|저는|저도|저희|저한테|저에게|저를|제\s)")
_S5_CAUS_RE = re.compile(r"(?:게|도록)\s*(?:하셨|하시[었는고네군]|만드셨|시키셨)|시키셨")
_S5_CAUS_SAID_RE = re.compile(r"(?:게|도록)\s*(?:했|하였|하고|하니|해서|하는|한|합|만들)|시켰|시키")


def recv_first(recv: str | None) -> bool:
    return bool(_S5_FIRST_RE.search(recv or ""))


def recv_caus(recv: str | None, last_answer: str | None) -> bool:
    return bool(_S5_CAUS_RE.search(recv or "")) and not _S5_CAUS_SAID_RE.search(last_answer or "")


# (2026-12-11 P26-12 2) 주어 어긋남 — 팀원·상대가 한 일을 리더가 한 것으로 받았는가(넘어가는 턴의 한마디에 건다). 낱말 기준의 어림이다:
#   높임으로 맺은 받는 말의 내용 낱말과 가장 많이 겹치는 리더 답의 절(둘 이상 겹침)이 ① 남이 주어이고 ② 그 절에 리더 본인을 가리키는 말(제가·저는)도
#   ③ 리더가 하게 했다·맡겼다는 말도 없을 때. 남이 주어인 말이 뒤의 명사를 꾸미는 꼴('팀원들이 낸 것에서 골랐습니다')은 뺀다.
_S5_OTHER_SUBJ_RE = re.compile(_S5_OTHER_WHO + r"(?:이|가|은|는|도|끼리)\s")
_S5_OTHER_MOD_RE = re.compile(_S5_OTHER_WHO + r"(?:이|가)\s+(?:\S+\s+){1,2}(?:것|일|안|표|의견|내용|초안|말|방식|순서)(?:에서|을|를|으로|로|에|과|와|도|은|는|이|가|대로)")
_S5_SELF_SUBJ_RE = re.compile(r"제가|저는|저도|저희가|저희는")
_S5_HON_RE = re.compile(r"셨|시(?:네요|군요|는군요|는|고\s*계)|십니")
_S5_LET_RE = re.compile(r"맡겼|맡기|넘겼|넘기|시켰|부탁했|요청했|청했")
_S5_CLAUSE_SPLIT_RE = re.compile(r"[,，]\s*|(?<=[가-힣]고)\s+|(?<=[가-힣]며)\s+|(?<=는데)\s+|(?<=지만)\s+")


def recv_subj(recv: str | None, last_answer: str | None) -> bool:
    """받는 말이 리더의 답에서 남이 한 일을 리더가 한 일처럼 받았는가(낱말 기준의 어림)."""
    r = recv or ""
    if not _S5_HON_RE.search(r):
        return False
    rc = _chunks(r)
    best, best_n = "", 0
    for sent in split_sentences((last_answer or "").replace("\n", " ")):
        for clause in _S5_CLAUSE_SPLIT_RE.split(sent):
            n = len(rc & _chunks(clause))
            if n > best_n:
                best, best_n = clause, n
    if best_n < 2 or not _S5_OTHER_SUBJ_RE.search(best):
        return False
    return not (_S5_SELF_SUBJ_RE.search(best) or _S5_CAUS_SAID_RE.search(best) or _S5_LET_RE.search(best) or _S5_OTHER_MOD_RE.search(best))

# (2026-12-11 P26-13 1) 높임 어긋남 — '-시-'가 리더가 아닌 것에 붙은 꼴. 낱말 기준의 어림이다(문장의 주어를 가려내지는 못한다):
#   ① 사물이 주어일 수밖에 없는 말(정해지다·이어지다·쓰이다·마무리되다 …)에 '-시-' ② 리더가 아닌 주어(팀원이·다른 본부들도·방식이 …)에서 풀이말까지가
#   한 절임이 분명할 때(사이에 목적어·부사·보조 용언으로 이어진 말만 있을 때) 그 풀이말의 '-시-' ③ 높임을 붙인 말을 다시 전하는 꼴('…신다고 하시네요').
#   꾸미는 말이나 잇는 어미가 끼면 뒤의 풀이말은 리더의 것일 수 있어 보지 않는다('팀원들이 낸 의견을 정리하셨군요'). '팀에서는 …하고 계십니까' 꼴도 보지 않는다.
_S5_THING_HON_RE = re.compile(
    r"(?:정해지|만들어지|이루어지|이뤄지|이어지|쓰이|굳어지|퍼지|나눠지|나뉘|자리\s*잡히|마무리되|진행되|해결되|정리되|결정되|확정되|적용되|공유되|반영되|운영되|유지되)"
    r"(?:시|셨|십|고\s*계(?:시|셨|십))")
_S5_NONLEADER_RE = re.compile(
    r"(?<![가-힣])(?:"
    r"(?:팀원|직원|구성원|동료|후배|담당자|강사|수강생|그분|그\s*사람)(?:들)?(?:이|가|끼리)"
    r"|(?:부서|본부|다른\s*팀|인사팀|[가-힣]{2,}팀)(?:들)?(?:이|가|도|끼리)"
    r"|팀(?:이|끼리)"
    r"|(?:방식|기준|규칙|절차|절차서|양식|제도|과정|회의|일정|결과|분위기)(?:이|가)"
    r")(?=\s)")
_S5_HON_PRED_RE = re.compile(r"계시|계셨|계십|[가-힣]시(?:네요|군요|는군요|지요|죠)|[가-힣]셨|[가-힣]십니[다까]|[가-힣]신다|[가-힣]세요")
_S5_HEARSAY_HON_RE = re.compile(r"(?:신다|셨다|시다|신다는|셨다는)고\s*하(?:시|셨|십)")
_S5_LEADER_MARK_RE = re.compile(r"리더님|직접|본인|손수")
_S5_SAME_CLAUSE_ADV = ("먼저", "서로", "스스로", "함께", "같이", "모두", "계속", "지금", "요즘", "여전히", "아직", "따라", "그대로", "어떻게", "그", "이", "잘", "다시", "늘", "매번")
_S5_OBJ_END = ("을", "를", "에", "에게", "한테", "로", "에서", "까지", "부터", "만", "와", "과", "씩", "마다")
_S5_AUX_HEAD = ("보", "주", "오", "가", "두", "놓", "내", "드리", "계시", "계셨", "계십", "있", "봤", "줬", "왔", "갔")


def _open_vowel(w: str) -> bool:
    """어절이 받침 없는 ㅏ·ㅓ·ㅐ·ㅕ·ㅘ·ㅝ·ㅙ 로 끝났는가 — 이음 어미 '-아/어'로 맺은 꼴의 어림('그어', '채워', '넘겨', '해')."""
    if not w or not ("가" <= w[-1] <= "힣"):
        return False
    c = ord(w[-1]) - 0xAC00
    return c % 28 == 0 and (c // 28) % 21 in (0, 4, 1, 6, 9, 14, 10)


def hon_other(text: str | None) -> bool:
    """(P26-13 1) 리더가 아닌 것(사물·방식·팀·팀원)이 주어인 말에 높임 '-시-'가 붙었는가 — 낱말 기준의 어림(조심스럽게: 리더가 주어일 수 있으면 걸지 않는다)."""
    for sent in split_sentences((text or "").replace("\n", " ")):
        if _S5_THING_HON_RE.search(sent) or _S5_HEARSAY_HON_RE.search(sent):
            return True
        for clause in re.split(r"[,，]\s*", sent):
            for m in _S5_NONLEADER_RE.finditer(clause):
                toks = clause[m.end():].split()
                for i, tok in enumerate(toks[:6]):
                    w = re.sub(r"[^가-힣]+$", "", tok)
                    nxt = toks[i + 1] if i + 1 < len(toks) else ""
                    if _S5_LEADER_MARK_RE.search(tok):
                        break      # 리더를 가리키는 말 — 뒤의 풀이말은 리더의 것이다
                    if _S5_HON_PRED_RE.search(tok):
                        return True
                    if w in _S5_SAME_CLAUSE_ADV or w.endswith(_S5_OBJ_END):
                        continue      # 목적어·부사 — 같은 절이 이어진다
                    if w.endswith("고") and nxt.startswith(("계시", "계셨", "계십", "있")):
                        continue      # '-고 있다/계시다'
                    if _open_vowel(w) and nxt.startswith(_S5_AUX_HEAD):
                        continue      # '-아/어' + 보조 용언('그어 보고', '따라 쓰고'는 위의 부사로)
                    break      # 꾸미는 말·잇는 어미 — 여기서 절이 바뀌었을 수 있다
    return False


# 리더를 어떤 사람·어떤 팀이라고 규정하는 받는 말 — '…하시는 분이시네요', '…삼으시는 팀이시네요'
_S5_DEFINE_RE = re.compile(r"[가-힣]+(?:는|은|신|한|던|운|인|긴|른|진)\s+(?:분|팀|리더|스타일|편)이(?:시|셨|십|세요|네요|군요|지요|죠)")
# 값을 매기는 받는 말(5점 척도에서만 더 본다) — p2612h 일 t14: "…견주셨다니 기준이 분명하셨습니다"
_S5_VERDICT_RE = re.compile(
    r"(?:분명|명확|뚜렷|확실|탄탄|단단|일관|적절|정확|현명|탁월|훌륭|꼼꼼|세심|치밀|철저|합리적|체계적|논리적|공정|공평|타당|효과적|인상적)"
    r"(?:하셨|하십니다|하시네요|하시군요|하시는군요|했습니다|했군요|했네요|합니다|하네요|하군요|이셨|이었습니다|이네요|이군요|입니다)")
# 뜻이 통하지 않는 꼴 — '…대로 어떻게 마무리되었습니까'(대로 + 어떻게) · '…다시 따져 본 일은 어떻게 되었습니까'(해 본 일이 어떻게 됐느냐)
_S5_SENSE_RE = re.compile(r"대로\s+(?:[가-힣]+\s+)?어떻게\s*(?:마무리|끝났|끝내|끝이|됐|되었)|[가-힣]+\s*본\s*일은\s*(?:[가-힣]+\s+){0,2}?어떻게\s*(?:됐|되었|되셨)")


def recv_define(recv: str | None) -> bool:
    """(P26-13 1) 받는 말이 리더를 어떤 사람·어떤 팀이라고 규정하는가."""
    return bool(_S5_DEFINE_RE.search(recv or ""))


def s5_verdict(recv: str | None) -> bool:
    """(P26-13 6) 받는 말이 값을 매겼는가 — 종전 검사(receive_eval)에 더해 '기준이 분명하셨습니다' 꼴."""
    return bool(_S5_VERDICT_RE.search(recv or ""))


def q_sense(question: str | None) -> bool:
    """(P26-13 6) 질문이 뜻이 통하지 않는 꼴인가."""
    return bool(_S5_SENSE_RE.search(question or ""))


def recv_direct(recv: str | None, last_answer: str | None) -> bool:
    """(P26-13 2) 리더가 하지 않은 일을 '직접 …하셨군요'로 받았는가 — 받는 말에 '직접'과 높임이 있는데, 리더의 답에는 남이 주어인 말만 있고
    리더 본인을 가리키는 말(제가·저는·직접)이 없다(낱말 기준의 어림)."""
    r, a = recv or "", last_answer or ""
    if "직접" not in r or not _S5_HON_RE.search(r):
        return False
    return bool(_S5_OTHER_SUBJ_RE.search(a)) and not (_S5_SELF_SUBJ_RE.search(a) or "직접" in a)


# (P26-13 4) '그 뒤' 질문의 답 — 리더가 지금 하고 있는 모습을 말한 문장(없다·모른다·그 한 번뿐이라는 문장은 아니다)
_S5_THEN_NEG_RE = re.compile(_S5_NONE_SAID + r"|없(?:어요|었어요|네요|고요|는\s*것\s*같)|떠오르[^.?!]{0,8}(?:않|없)|말씀드릴\s*만한[^.?!]{0,8}없|그때\s*(?:한\s*번)?뿐|그\s*한\s*번|글쎄")
THEN_RESULT_MIN_CHARS = 10


def then_result(ep: dict | None, answer: str | None) -> str | None:
    """(P26-13 4) 짧은 사례의 '그 뒤' 질문에 리더가 지금 하고 있는 모습을 말했으면 그 문장(결과 칸의 근거로 적는다) — 없으면 None.
    그 사례에서 '그 뒤'를 물었고(then_q), 답에 없다·모른다·그 한 번뿐이 아닌 문장이 하나라도 있을 때. 5점 척도에서만 부른다."""
    if not ((ep or {}).get("then_q") or {"a_team", "a_cad"} & set((ep or {}).get("v2_asked") or [])):
        return None      # '그 뒤'를 묻지 않았다(차례에서 고른 꼬리 질문이 팀의 지금·본인이 이어 가는 방식을 물은 것도 '그 뒤'로 친다)
    for x in (t.strip() for t in split_sentences((answer or "").replace("\n", " ")) if t.strip()):
        if len(re.sub(r"\s+", "", x)) >= THEN_RESULT_MIN_CHARS and not _S5_THEN_NEG_RE.search(x):
            return x[:160]
    return None


# ── (2026-12-11 P26-14) ③ 낮은 리더 대화 수정 — 모두 5점 척도(FM_SCALE5=1) · Sonnet 경로에서만 ───────────────────────────────────────
#   p2613l(low 5영역)에 남은 것: 하지 않은 것을 되짚는 받는 말 8("따로 살핀 적은 없다고 하셨군요" · "일주일 늦게 내셨군요") · 깔고 묻는 '그 뒤' 질문 10 ·
#   '그 뒤' 답이 없다는 답인데 그 위 칸을 이어 물음 · 리더를 낮게 간추린 영역 요약 5 · 사례가 없다고 한 하위역량을 '하나만 더'로 다시 물음 3 ·
#   '명사 + 이시네요' 3 · "…때문이었다는 거군요" 1 · 넘김말의 역량 이름 1 · 코치가 '기준'·'방식'을 먼저 씀.
#   ① 없다·모르겠다·기억나지 않는다·그때 한 번뿐이라는 답(none_only)에는 받는 말을 모델이 쓰지 않는다 — 코드가 짧은 한마디(S5_ACKS)를 돌려 붙인다.
#      한 일이 함께 나온 답은 그 한 일을 받게 하고, 받는 말이 하지 않은 일을 되짚으면(recv_lack) 받는 말만 다시 쓰고, 남으면 짧은 한마디로 바꾼다.
#   ② '그 뒤' 질문: 깔고 묻는 꼴(then_presup) · 한 상대로 좁힘(then_one — 깊은 사례에도)을 다시 쓰게 한다. 틀 닫기(then_frame)는 걸지 않는다.
#   ③ '그 뒤' 답이 없다는 답뿐이면 그 사례를 닫는다(render_s 가 모델을 부르지 않고 'close'). '어디서 나온 방식인지'는 리더가 방식을 말했을 때만 차례에 넣는다.
# 리더의 답 한 문장이 '없다·하지 않았다·모른다·그때 한 번뿐'인가 — 낱말 기준. 하지 않았다는 꼴로 한 일을 말한 것('미루지 않았습니다')은 뺀다
_S5_KEPT_RE = re.compile(
    r"(?:포기하|미루|놓치|빠뜨리|빠트리|물러서|흔들리|잊|피하|숨기|굽히|그만두|멈추|거르|쉬|끊기|늦추|어기|지나치|서두르|넘기|밀리|흐트러지)지(?:는|도|를)?\s*(?:않|못)"
    r"|빠짐없|틀림없|어김없|끊임없|다름없|쉽지\s*않|만만치\s*않|적지\s*않|못지\s*않|마지\s*않|없이|없도록|없게|없어서는|않도록|않게|않으면|못지않"
    # 궂은 일이 다시 생기지 않았다는 말('겹친 일은 한 번도 없었습니다' · '다툼이 올라온 적은 없습니다')은 한 일의 결과다 — 없다는 답이 아니다
    r"|(?:겹[친치]|다툼|다투|부딪|충돌|갈등|문제|사고|불만|민원|누락|실수|지연|차질|빠뜨린|빠트린|놓친|밀린|어긋난|틀어진|항의|마찰)[^.?!]{0,16}?없")
_S5_LACK_SENT_RE = re.compile(
    r"없(?:습니다|었|어요|네요|고요|죠|지요|음|는\s*것\s*같|던\s*것\s*같|다고)|않(?:았|습니다|아요)|못\s*(?:했|합니다|해\s*봤)|못했|(?<![가-힣])안\s*(?:했|합니다|해\s*봤)"
    r"|모르겠|모릅니다|몰랐|" + _S5_NO_RECALL + r"|떠오르[^.?!]{0,8}(?:않|없)|한\s*번(?:뿐|입니다|이었)|그때\s*(?:한\s*번)?뿐|그\s*한\s*번|글쎄"
    r"|(?:것이|게)\s*전부|전부(?:입니다|예요|였)|뿐(?:입니다|이에요|이었)")


# (P26-15 3) 없다는 말과 한 일이 한 문장에 함께 있는 답 — '기억은 잘 안 나지만 그때 따로 불러 얘기했습니다'. 절로 나눠, 없다는 말이 없는 절이
#   한 일로 맺었으면(…했습니다 · …합니다) 그 문장은 없다 류 문장이 아니다(짧은 한마디가 아니라 그 한 일을 받는다)
_S5_DEED_SPLIT_RE = re.compile(r"[,，]\s*|(?<=[가-힣])(?:지만|는데|으나|고요)\s+|(?<=[없않])고\s+|(?<=[았었했])고\s+")
_S5_CLAUSE_LACK_RE = re.compile(r"없|않|못\s*[가-힣]|못했|못하|(?<![가-힣])안\s*[가-힣]|모르|몰랐|글쎄|전부|뿐|" + _S5_NO_RECALL)
_S5_DEED_END_RE = re.compile(r"(?:[했였었았렸겼줬봤왔갔냈됐썼쳤혔뒀놨섰졌켰꿨췄웠])(?:습니다|어요|지요|죠)\s*[.!~]*$|(?:합니다|해요|하고\s*있습니다|하고\s*있어요|[가-힣]고\s*있습니다)\s*[.!~]*$")
DEED_CLAUSE_MIN_CHARS = 6


def deed_clause(sentence: str | None) -> bool:
    """(P26-15 3) 이 문장에 리더가 한 일을 말한 절이 따로 있는가 — 없다는 말이 들지 않은 절이 한 일로 맺었을 때."""
    parts = [x.strip() for x in _S5_DEED_SPLIT_RE.split(_S5_KEPT_RE.sub(" ", sentence or "")) if x and x.strip()]
    if len(parts) < 2:
        return False
    return any(len(re.sub(r"[^가-힣]", "", x)) >= DEED_CLAUSE_MIN_CHARS and not _S5_CLAUSE_LACK_RE.search(x) and _S5_DEED_END_RE.search(x) for x in parts)


def lack_sent(sentence: str | None) -> bool:
    """리더의 한 문장이 없다·하지 않았다·모른다·그때 한 번뿐이라는 문장인가. (P26-15 3) 한 일을 말한 절이 함께 있으면 아니다."""
    return bool(_S5_LACK_SENT_RE.search(_S5_KEPT_RE.sub(" ", sentence or ""))) and not deed_clause(sentence)


def _answer_sents(answer: str | None) -> list[str]:
    return [x.strip() for x in split_sentences((answer or "").replace("\n", " ")) if len(re.sub(r"[^가-힣A-Za-z0-9]", "", x)) >= 2]


def none_only(answer: str | None) -> bool:
    """(P26-14 1) 리더의 답이 없다·모르겠다·기억나지 않는다·그때 한 번뿐이라는 말뿐인가 — 답의 문장마다 그런 문장이고, 한 일을 말한 문장이 하나도 없다."""
    sents = _answer_sents(answer)
    return bool(sents) and all(lack_sent(x) for x in sents)


def none_said(answer: str | None) -> bool:
    """리더의 답에 없다·하지 않았다는 문장이 하나라도 있는가."""
    return any(lack_sent(x) for x in _answer_sents(answer))


# 받는 말·한마디가 리더가 하지 않은 일, 없다고 한 것, 잘 안 된 사실을 리더의 행동으로 되짚는 꼴 — '없-·않-·못-·늦-·모르-'
# (P26-15 2) 리더 본인의 행동을 부정으로 받는 꼴만 건다 — p2614l: 팀원의 말·상태를 옮긴 받는 말이 걸렸다("예산이 늘지 않겠느냐는 질문까지 나왔다고
#   하셨군요" · "이 주쯤 말이 없어진 팀원에게 요즘 어떤지 물으셨군요"). 낱말('없-·않-·못-')이 아니라 꼴로 본다:
#   ① 리더를 높인 부정 풀이말(없으셨 · 않으셨 · 못 하셨 · 모르셨 · 늦게 …셨 · 안 …셨) ② 리더의 없다는 말을 전하는 꼴(없다고 하셨 · 없다는 말씀)
#   ③ 리더가 한 적·정해 둔 것이 없다고 맺은 꼴(…적은 없군요). 꾸미는 절 안의 부정(말이 없어진 팀원 · 않겠느냐는 질문 · 못 들은 두 명)은 걸리지 않는다.
_S5_RECV_LACK_RE = re.compile(
    r"없으(?:시|셨|신)|않으(?:시|셨|신)|못\s*하(?:시|셨|신)|못\s*[가-힣]{1,4}(?:셨|시(?:네요|군요|는|었))|모르(?:시|셨|신)"
    r"|늦게\s*[가-힣]{1,6}(?:셨|시(?:네요|군요))|늦으(?:시|셨)|늦어지셨|(?<![가-힣])안\s+[가-힣]{1,4}(?:셨|시(?:네요|군요))"
    r"|(?:없|없었)(?:다고|다는|다던)\s*(?:하셨|하시|말씀|답)"
    r"|(?:적|것|게|건|일|방식|기준|방법|계획|기록|규칙|절차)(?:은|이|도|는)?\s*(?:따로\s*|아직\s*|딱히\s*)?없(?:었)?(?:군요|네요|습니다|어요|으시)")
#   리더가 내린 판단을 받은 말('…로는 고칠 것이 없다고 보셨군요')은 리더가 하지 않은 일을 되짚은 것이 아니다 — high 확인(p2612h 성과 KPI 자리)에서 잘못 걸렸다
_S5_RECV_LACK_OK_RE = re.compile(r"빠짐없|틀림없|어김없|끊임없|다름없|쉽지\s*않|만만치\s*않|적지\s*않|못지\s*않|못지않|가볍지\s*않"
                                 r"|(?:없|않는|않겠|못한|모른)다고\s*(?:보셨|보시|판단하|생각하셨|여기셨|느끼셨)")


#   하지 않았다·못했다는 말을 전하는 꼴('…않았다고 하셨군요') — 받는 말에 다른 사람이 주어로 있으면(팀원들이 따라오지 않았다고 하셨군요) 걸지 않는다
_S5_RECV_LACK_SAID_RE = re.compile(r"(?:않았|않는|못했|못한|몰랐|모른|안\s*했)(?:다고|다는|다던)\s*(?:하셨|하시|말씀|답)")


def recv_lack(recv: str | None) -> bool:
    """(P26-14 1) 받는 말(또는 넘어가는 턴의 한마디)이 리더가 하지 않은 일·없다고 한 것·잘 안 된 사실을 되짚었는가.
    (P26-15 2) 리더 본인의 행동을 부정으로 받는 꼴만 — 팀원의 말·상태를 옮긴 것은 걸지 않는다. 하지 않았다는 꼴로 한 일을 받은 것('미루지 않으셨군요')도 뺀다."""
    t = _S5_RECV_LACK_OK_RE.sub(" ", _S5_KEPT_RE.sub(" ", recv or ""))
    return bool(_S5_RECV_LACK_RE.search(t)) or bool(_S5_RECV_LACK_SAID_RE.search(t) and not _S5_OTHER_SUBJ_RE.search(recv or ""))


# 짧은 한마디 — 없다 류 답을 받는 말. 서너 가지를 돌려 쓴다(가장 오래 쓰지 않은 것부터)
S5_ACKS = {"formal": ("네, 알겠습니다.", "알겠습니다.", "네, 잘 알겠습니다.", "예, 알겠습니다."),      # 합쇼체 코치의 고정 문구에는 '-군요'를 쓰지 않는다
           "polite": ("네, 알겠어요.", "네, 그렇군요.", "알겠어요.", "네, 잘 알겠어요.")}


def pick_ack(persona_name: str | None, coach_said: list[str] | None = None, before: str | None = None) -> str:
    """이번에 쓸 짧은 한마디 — 이 영역에서 코치가 한 말(coach_said)의 첫머리에 가장 오래 쓰지 않은 것. 한 번도 쓰지 않은 것이 있으면 앞의 것부터.
    before — (P26-15 3) 한마디 바로 뒤에 올 문장. 거기에 '잘'이 있으면 '잘'이 든 한마디는 고르지 않는다(p2614l 조직 t16: "네, 잘 알겠습니다. 조직관리 이야기, 잘 들었습니다.")."""
    rows = S5_ACKS["formal" if _formal_line(formal_alias(persona_name)) else "polite"]
    if "잘" in (before or ""):
        rows = tuple(a for a in rows if "잘" not in a) or rows
    said = [(t or "").strip() for t in (coach_said or [])]
    last = {a: max((i for i, t in enumerate(said) if t.startswith(a)), default=-1) for a in rows}
    return min(rows, key=lambda a: (last[a], rows.index(a)))


def is_ack(sentence: str | None) -> bool:
    t = (sentence or "").strip()
    return any(t == a for rows in S5_ACKS.values() for a in rows)


# '그 뒤' 질문이 전제를 깐 꼴 — ① 달라졌다·바뀌었다고 깔고 무엇이 달라졌는지를 물음 ② 그다음 번·그다음 해가 있었다고 깔고 그때 어떻게 했는지를 물음
#   ②는 '…있었다면'처럼 조건을 달았으면 걸지 않는다
_S5_PRESUP_CHANGE_RE = re.compile(r"달라[졌지진]|달라\s|바뀌[었는]|바뀐|바뀌게|변했|변한|변화")
_S5_PRESUP_NEXT_RE = re.compile(
    r"그\s*다음\s*(?:해|번|달|분기|학기|반기|회차)|다음\s*(?:해|번)에(?:는|도)?"
    r"|[가-힣]+(?:을|를)?\s*때(?:는|에는|도)?\s[^?]{0,24}?어떻게\s*[가-힣\s]{0,10}?(?:셨|했)(?:습니까|어요|나요|는지)"
    # (P26-15 4) 지금 일로 물어도 다음 번이 있다고 깐 꼴 — '…일이 또 생겼을 때는 어떻게 알리고 계십니까'(p2614l 사람 t13)
    r"|(?:또|다시)\s[^?,]{0,14}?때(?:는|에는|도|마다|면)?[\s,]")
_S5_COND_RE = re.compile(r"(?:있었|있|생겼|생긴|왔|했|하셨|벌어졌|맡았|맡으셨)(?:다면|으면)|경우가\s*있")
# 한 상대로 좁힌 꼴 — '○○팀과 같이 하는 일은'(리더가 그 상대를 말했어도 답의 범위를 그 상대로 좁힌다)
_S5_NARROW_PARTNER_RE = re.compile(r"(?:[가-힣]{1,6}(?:팀|부서|본부)|그\s*(?:부서|상대|담당자))(?:과|와|하고)(?:는|의)?\s")


def then_presup(q: str | None) -> bool:
    """(P26-14 2) '그 뒤' 질문이 변화나 다음 번이 있었다고 깔고 물었는가."""
    q = q or ""
    if _S5_PRESUP_CHANGE_RE.search(q):
        return True
    return bool(_S5_PRESUP_NEXT_RE.search(q)) and not _S5_COND_RE.search(q)


def then_partner(q: str | None) -> bool:
    """(P26-14 2) '그 뒤' 질문이 그 일에 나온 한 상대(○○팀과)로 좁혀졌는가."""
    return bool(_S5_NARROW_PARTNER_RE.search(q or ""))


# 리더가 방식·기준을 말했는가 — '어디서 나온 방식인지'(a_origin)는 이때만 차례에 넣는다. 없다·하지 않았다는 문장에 든 낱말은 세지 않는다
_S5_METHOD_RE = re.compile(
    r"기준|방식|방법|원칙|규칙|절차|순서|차례|양식|서식|매뉴얼|체크리스트|지표|프로세스|제도|루틴|목록|약속"
    r"|(?<![목발대])표(?:를|로|에|가|는|도|의|대로)|틀(?:을|로|에|이|은)"      # 범위표·차례표·평가표 — 목표·발표·대표는 아니다
    r"|매주|매달|매월|마다|정해\s*(?:둔|놓|두)|항상|늘\s")


def method_said(leader_texts: list[str] | str | None) -> bool:
    said = leader_texts if isinstance(leader_texts, str) else " ".join(leader_texts or [])
    return any(_S5_METHOD_RE.search(x) for x in _answer_sents(said) if not lack_sent(x))


# 코치가 리더보다 먼저 쓴 '기준'·'방식' — 리더가 이 일에서 그 낱말을 쓰지 않았으면 코치도 쓰지 않는다(무엇을 보고 정했는지를 묻는 꼴로)
S5_FIRST_WORDS = ("기준", "방식")


def first_words(text: str | None, leader_texts: list[str] | str | None) -> list[str]:
    said = leader_texts if isinstance(leader_texts, str) else " ".join(leader_texts or [])
    return [w for w in S5_FIRST_WORDS if w in (text or "") and w not in said]


# 짐작을 묻는 질문 — '…어떻게 보였을 것 같습니까'
_S5_Q_GUESS_RE = re.compile(r"것\s*같(?:습니까|으십니까|으세요|나요|아요|은가요)|(?:을|ㄹ)까요\s*\?*$|라고\s*(?:보십니까|보세요|짐작)")


def q_guess(question: str | None) -> bool:
    return bool(_S5_Q_GUESS_RE.search((question or "").strip()))


# '명사 + 이시네요·이시군요' — "방식이시네요" · "말씀이시네요" · "전부이시군요"(P26-14 판정: 이 꼴만 금지. 간접 높임과 팀원을 높이는 낱말은 허용)
_S5_NOUN_HON_RE = re.compile(r"[가-힣](?:이시네요|이시군요|이셨네요|이셨군요)")


def noun_hon(text: str | None) -> bool:
    return bool(_S5_NOUN_HON_RE.search(text or ""))


S5_NOTES = {
    "crit_word": "앞서 쓴 말에는 리더가 이 일을 말하며 쓰지 않은 낱말({w})이 있었다. 그 낱말 없이, 리더가 쓴 말과 일상의 말로 쓴다.",
    "state_talk": ("앞서 쓴 말에는 무엇을 들었고 무엇을 아직 듣지 못했는지, 어디까지 이르렀는지를 드러내는 표현이 있었다. 그런 표현 없이, "
                   "받는 말에는 리더가 방금 한 말의 사실 하나만 담고 질문은 바로 묻는다."),
    "yn_end": "앞서 쓴 질문은 예·아니오로 답이 끝나는 꼴이었다. 있었는지, 했는지를 묻지 말고 무엇을·어떻게·누가·언제로 답하게 되는 물음으로 맺는다.",
    "same_q": "앞서 쓴 질문은 이 일에서 코치가 이미 한 질문과 거의 같았다. 이미 물은 것은 다시 묻지 않고 다른 것을 묻는다.",
    "then_same": "앞서 쓴 질문은 앞의 다른 일에서 쓴 질문과 거의 같은 문장이었다. 이 일에서 리더가 말한 구체적인 것을 리더가 쓴 낱말로 짚어 묻는다.",
    "broken_end": "앞서 쓴 말에는 어미가 겹치거나 끝맺음이 어색한 꼴이 있었다(-는 거네요, -셨시네요 같은 꼴). -셨군요, -시네요, -습니까처럼 바로 맺는다.",
    "recv_old": "앞서 쓴 받는 말은 리더의 방금 답이 아니라 그 앞의 답을 받았다. 방금 답에서 한 가지를 집어 받는다.",
    "recv_guess2": "이 일에서는 어려움을 헤아리는 받는 말을 이미 한 번 했다. 이번에는 짐작하는 말 없이, 리더가 방금 한 일 한 가지를 말하듯 받는다.",
    # (P26-11)
    "mark": "앞서 쓴 말에는 괄호나 번호, 숫자 같은 표지가 섞여 있었다. 코치가 할 말만, 표지 없이 쓴다.",
    "q_long": "앞서 쓴 질문은 한 번 듣고 알아듣기에 길었다. 한 가지만, 쉰 자 안팎의 한 문장으로 줄여 묻는다. 꾸미는 절을 겹치지 않는다.",
    "then_miss": "앞서 쓴 질문은 이번에 물을 것에서 벗어났다. 그 일 안에서 한 것을 다시 묻지 말고, 이번 턴의 안내에 적힌 방향대로 묻는다.",
    "then_narrow": "앞서 쓴 질문은 누구 한 사람이나 어느 한 자리로, 또는 리더가 이 일에서 말하지 않은 대상으로 답의 방향을 좁혔다. 그런 말 없이 열어서 묻는다.",
    "then_frame": "앞서 쓴 질문은 이 영역에서 이미 여러 번 쓴 틀이었다. 이번 턴의 안내에 적힌 다른 방향 가운데 이 일에 맞는 것으로 묻는다.",
    # (P26-12)
    "then_time": "앞서 쓴 질문에는 리더가 이 일에서 쓰지 않은 때 묶음(분기, 반기 같은 말)이 있었다. 그 말 없이 묻는다.",
    "shown_miss": "차례의 {n}번은 리더가 이 일에서 아직 말하지 않았다. 드러난 것으로 치지 말고, 이번에 그것을 묻는다.",
    "recv_first": "앞서 쓴 받는 말은 리더가 자신을 가리킨 말(제가, 저희)을 그대로 옮겼다. 그 말 없이, 리더가 한 일 한 가지를 받는다.",
    "recv_caus": "앞서 쓴 받는 말은 리더가 말하지 않은 사실(남에게 시켰다, 하게 했다)을 얹었다. 리더가 말한 그대로만 받는다.",
    # (P26-13)
    "hon_other": "앞서 쓴 말은 리더가 아닌 것(사물이나 방식, 팀, 팀원)이 주어인 말에 높임을 붙였거나, 높임을 붙인 말을 다시 전하는 꼴로 높임을 겹쳐 썼다. 높임은 리더가 한 일에만 한 번 붙이고, 리더가 하지 않은 일은 높임 없이 쓴다.",
    "recv_define": "앞서 쓴 받는 말은 리더가 어떤 사람인지, 어떤 팀인지를 규정했다. 규정하지 않고 리더가 방금 한 일 한 가지를 받는다.",
    "recv_subj": "앞서 쓴 받는 말은 리더가 하지 않은 일을 리더가 직접 한 일처럼 받았다. 그 일을 한 사람을 주어로 두고 높임 없이 받거나, 누가 했는지를 밝히지 않고 그 일이 주어인 꼴로 받는다.",
    "then_one": "앞서 쓴 질문은 그 한 건이 어떻게 끝났는지, 또는 그 일에 나온 한 사람이나 한 상대로 좁혀 물었다. 좁히지 않고, 그 뒤로는 그런 일을 어떻게 하고 있는지를 묻는다.",
    "q_sense": "앞서 쓴 질문은 뜻이 통하지 않았다. 꾸미는 말을 덜어 내고, 무엇이 어떻게 됐는지를 바로 묻는다.",
    "two_asks": "앞서 쓴 질문은 한 문장에 두 가지를 물었다. 그 가운데 한 가지만 묻는다.",
    # (P26-14)
    "recv_lack": ("앞서 쓴 받는 말은 리더가 하지 않은 일이나 없다고 한 것, 잘 안 된 것을 되짚었다. 그것은 받지 않는다 — "
                  "같은 답에서 리더가 실제로 한 일 한 가지를 받는다."),
    "then_presup": ("앞서 쓴 질문은 그 뒤로 무엇이 달라졌다거나 같은 일이 또 있었다고, 또 생긴다고 깔고 물었다. 깔지 않고, 리더가 말한 그 일을 가리켜 "
                    "그 뒤로는 어떻게 하고 있는지를 묻는다. 다음 번을 물어야 하면 그런 일이 또 있었다면이라는 조건을 단다."),
    "first_word": ("앞서 쓴 말에는 리더가 이 일에서 쓰지 않은 낱말({fw})이 있었다. 그 낱말 없이 쓴다 — 리더가 무엇을 보고 그렇게 정했는지, "
                   "어떻게 했는지를 리더가 쓴 말로 묻는다."),
    "q_guess": "앞서 쓴 질문은 짐작을 물었다. 어땠을 것 같은지를 묻지 말고, 리더가 실제로 한 말이나 행동을 묻는다.",
    "noun_hon": "앞서 쓴 말에는 이름씨 뒤에 '-이시네요', '-이시군요'를 붙인 꼴이 있었다. 리더가 한 일을 풀이말로 받아 -셨군요, -시네요로 맺는다.",
    "direction_low": ("direction 이 리더가 하지 않은 것이나 모자란 것을 말했거나, 리더를 낮추어 간추렸다. 리더가 실제로 한 일만으로 쓴다. "
                      "그렇게 쓸 공통된 방향이 없으면 direction 은 빈 문자열로 둔다."),
}


# (P26-14 4) 영역 요약(공통된 방향 한 문장)의 부정 서술 · 리더를 낮추는 서술 — p2613l: "…이어 가는 방식은 따로 두지 않았습니다" ·
#   "…장치는 보이지 않았습니다" · "…그대로 따르는 방향이 이어집니다". 걸리면 한 번 다시 쓰고, 남으면 요약 없이 잘 들었다는 말만 낸다
# (P26-15 2) 리더를 주어로 한 부정·결핍 서술만 건다 — p2614l 사람 요약: "…바뀐 일이 있으면 회의에서 그대로 알리셨습니다"가 '그대로' 때문에 걸렸다.
#   ① 리더를 높인 부정 풀이말 ② 부정으로 맺은 문장 · 부정으로 이은 절(주절의 주어가 리더) ③ 모자람을 말하는 낱말.
#   꾸미는 절 안의 부정('말이 없는 팀원에게')과 '그대로 · 내려온 · 따르는' 같은 낱말은 걸지 않는다. 하지 않았다는 꼴로 한 일을 말한 것('미루지 않고')도 뺀다.
_S5_DIRECTION_LOW_RE = re.compile(
    r"없으(?:시|셨)|않으(?:시|셨)|못\s*하(?:시|셨)|못\s*[가-힣]{1,4}셨|모르(?:시|셨)"
    r"|(?:없|않|못했|못합|못하|몰랐|모릅)[가-힣]{0,4}(?:니다|어요|아요)\s*[.!]?\s*$"
    r"|지\s*(?:않고|않은\s*채|않아|않았고|않았으며|못하고|못한\s*채|못해|못했고)|(?:없고|없었고|없으며)[\s,]"
    r"|모자라|부족|머물|머무|그치|그쳤|뿐(?:입니다|이었|이에요)|에만\s|만으로|한정|수동|소극")


def direction_low(direction: str | None) -> bool:
    return bool(_S5_DIRECTION_LOW_RE.search(_S5_KEPT_RE.sub(" ", (direction or "").strip())))
# 받는 말의 다시 쓰기 메모 — 종전 메모('그 상황의 무게·어려움에만 반응한다')는 없는 어려움을 지어 붙이게 했다(p2610 사람 t11 · p2611 성과 t20·사람 t16).
#   (P26-12 2) 5점 척도에서는 어려움을 말한 답이든 아니든 이 메모를 쓴다 — 메모는 '리더가 한 말의 사실 하나만, 감정·평가를 얹지 않음'.
S5_PLAIN_NOTES = {
    "recv_copy": "앞서 쓴 받는 말은 리더의 문장을 거의 그대로 옮겼다. 그 가운데 사실 하나만 집어 짧게 받는다.",
    "recv_long": "앞서 쓴 받는 말이 길었다. 열두 어절 이하로 쓴다.",
    "recv_eval": "앞서 쓴 받는 말은 값을 매겼거나 리더의 마음·솜씨를 단정했다. 평가하거나 단정하지 않고, 리더가 한 말의 사실 하나만 그대로 받는다.",
    "recv_other": "앞서 쓴 받는 말은 리더가 아닌 사람의 속마음을 단정했다. 리더 본인이 한 일 한 가지만 받는다.",
}
S5_RECV_ONLY_NOTE = "받는 말에는 리더가 방금 한 말의 사실 하나만 담는다. 감정이나 평가를 얹지 않는다."
Q_MAX_CHARS = 60      # (P26-11 5) 질문 한 문장의 글자 수(띄어쓰기 포함) — 넘으면 한 번 다시 쓴다


def q_long(question: str | None) -> bool:
    return len((question or "").strip()) > Q_MAX_CHARS


def turn_note(issue: str, text: str | None, leader_texts: list[str] | None, *, hard: bool = True) -> str:
    """다시 쓰기 메모 한 줄 — 5점 척도의 것(S5_NOTES · 받는 말의 S5_PLAIN_NOTES)이 먼저, 없으면 종전 메모.
    (P26-12 2) hard(어려움을 말한 답)여도 받는 말의 메모는 S5_PLAIN_NOTES 다 — '상황의 무게에 반응한다'는 메모는 5점 척도에서 쓰지 않는다."""
    if issue in S5_PLAIN_NOTES:
        return S5_PLAIN_NOTES[issue]
    return s5_note(issue, text, leader_texts) if issue in S5_NOTES else RETRY_NOTES.get(issue, "")


def s5_note(issue: str, text: str | None, leader_texts: list[str] | None) -> str:
    return S5_NOTES[issue].replace("{w}", ", ".join(crit_words(text, leader_texts))).replace("{fw}", ", ".join(first_words(text, leader_texts)))


# 팀 밖을 가리키는 말 가운데 종전 판별(_BEYOND_RE — 부서·팀·전사)에 없는 것 — p269h 성과 t15: 첫 중간 턴이 '다른 본부에서 …'를 물었는데 걸리지 않았다
_S5_BEYOND_MORE_RE = re.compile(r"(?:다른|타|여러)\s*[가-힣]{0,4}\s*(?:본부|사업부|지점|조직|회사)")


def s5_issues(text: str | None, *, stage: str | None, leader_texts: list[str] | None, case_qs: list[str] | None, then_qs: list[str] | None,
              recv_again: bool, no_beyond: bool = False, has_again: bool = False, full: list[str] | None = None,
              exec_then: bool = False, short: bool = False) -> list[str]:
    """(P26-10) 5점 척도의 사례 안 턴에서 다시 쓰게 할 것.
    no_beyond — 이 턴에서는 팀 밖을 물을 수 없다(리더가 말하지 않았거나, 아직 아래 단계를 묻는 턴이거나, 이미 물었다). has_again — 종전 검사가 이미 again 을 냈다.
    full — (P26-12 1) 이 영역에서 닫힌 '그 뒤' 틀(then_full) · exec_then — 실행력의 '그 뒤' 질문(그 일이 어떻게 마무리됐는지).
    short — (P26-13 3) 짧은 사례의 꼬리 질문이다('그 뒤' 질문이 그 건·그 사람으로 좁혀졌는지를 본다)."""
    out: list[str] = []
    rs, q = recv_of(text), _last_question(text)
    if no_beyond and not has_again and _S5_BEYOND_MORE_RE.search(q):
        out.append("again")
    if crit_words(text, leader_texts):
        out.append("crit_word")
    if state_talk(text):
        out.append("state_talk")
    if yn_end(q):
        out.append("yn_end")
    if same_question(q, case_qs):
        out.append("same_q")
    elif stage == "then" and same_question(q, then_qs):
        out.append("then_same")
    if broken_end(text):
        out.append("broken_end")
    if rs and recv_old(" ".join(rs), leader_texts):
        out.append("recv_old")
    if rs and recv_again and recv_guess(rs[0]):
        out.append("recv_guess2")
    # (P26-11) 안쪽 표지 · 질문 길이 · '그 뒤' 질문의 뜻·대상·틀 · 받는 말의 1인칭·얹은 사동
    if mark_leak(text, leader_texts):
        out.append("mark")
    if q_long(q):
        out.append("q_long")
    if stage == "then" and q:
        if then_miss(q, exec_then=exec_then):
            out.append("then_miss")
        if then_narrow(q, leader_texts):
            out.append("then_narrow")
        if not exec_then and then_presup(q):
            out.append("then_presup")      # (P26-14 2) 깔고 묻는 꼴 — 영역 안 틀 닫기(then_frame)는 걸지 않는다
        if then_time(q, leader_texts):
            out.append("then_time")      # (P26-12 1) 리더가 쓰지 않은 때 묶음(분기·반기)
    if rs and recv_first(" ".join(rs)):
        out.append("recv_first")
    if rs and recv_caus(" ".join(rs), (leader_texts or [""])[-1]):
        out.append("recv_caus")
    # (P26-13) 짧은 사례의 '그 뒤' 질문이 그 건·그 사람으로 좁혀짐 · 높임 어긋남 · 리더를 규정하는 받는 말 · 값 매김 · 하지 않은 일을 '직접' · 뜻이 통하지 않는 꼴 · 두 물음
    if stage == "then" and not exec_then and q and (then_one(q) or then_partner(q)):
        out.append("then_one")      # (P26-14 2) 깊은 사례의 '그 뒤' 질문에도 — 그 한 건·한 사람·한 상대로 좁히지 않는다
    if hon_other(text):
        out.append("hon_other")
    if rs and recv_define(" ".join(rs)):
        out.append("recv_define")
    if rs and s5_verdict(" ".join(rs)):
        out.append("recv_eval")
    if rs and (recv_direct(" ".join(rs), (leader_texts or [""])[-1]) or recv_subj(" ".join(rs), (leader_texts or [""])[-1])):
        out.append("recv_subj")      # (P26-13 2) 사례 안의 받는 말에도 건다(P26-12 에서는 넘어가는 턴의 한마디에만 걸었다)
    if q_sense(q):
        out.append("q_sense")
    if two_asks_s5(q):
        out.append("two_asks")
    # (P26-14) 하지 않은 것을 되짚는 받는 말 · 코치가 먼저 쓴 '기준'·'방식' · 짐작을 묻는 질문 · '명사 + 이시네요'
    if rs and recv_lack(" ".join(rs)) and not is_ack(" ".join(rs)):
        out.append("recv_lack")
    if first_words(text, leader_texts):
        out.append("first_word")
    if q_guess(q):
        out.append("q_guess")
    if noun_hon(text):
        out.append("noun_hon")
    return out


# (P26-11 8) 받는 말만 걸린 턴 — 질문은 처음 것을 두고 받는 말 한 문장만 다시 쓴다(p2610 성과 t10·t11: 통째로 다시 쓰며 질문이 나빠졌다)
_S5_RECV_ONLY = ("no_recv", "recv_many", "recv_long", "recv_copy", "recv_eval", "recv_other", "recv_self", "recv_invent", "recv_neg", "recv_run",
                 "recv_old", "recv_guess2", "recv_first", "recv_caus", "recv_define", "recv_subj",      # (P26-13) 규정 · 하지 않은 일을 '직접'
                 "recv_lack")      # (P26-14) 하지 않은 것을 되짚음
_S5_RECV_KEEP = ("recv_copy", "recv_long", "recv_run")      # 다시 쓴 받는 말에 남아도 그대로 내는 것(그 밖은 받는 말을 뗀다)


def recv_only_issues(issues: list[str] | None, text: str | None, leader_texts: list[str] | None) -> bool:
    """걸린 것이 모두 받는 말의 것인가 — 기준 낱말·점검 상태·깨진 끝맺음·표지는 질문에 없을 때만 받는 말의 것으로 본다."""
    iss = list(issues or [])
    if not iss or not has_question(text):
        return False
    q = drop_recv(text)      # 받는 말을 뺀 나머지(질문과 그 뒤에 붙은 것)
    part = {"crit_word": lambda: bool(crit_words(q, leader_texts)), "state_talk": lambda: state_talk(q), "broken_end": lambda: broken_end(q),
            "mark": lambda: mark_leak(q, leader_texts), "hon_other": lambda: hon_other(q),
            "first_word": lambda: bool(first_words(q, leader_texts)), "noun_hon": lambda: noun_hon(q)}      # (P26-14)
    return all(i in _S5_RECV_ONLY or (i in part and not part[i]()) for i in iss)


def recv_new_issues(recv: str, *, last_answer: str | None, leader_texts: list[str] | None, prior: list[str] | None, recv_again: bool) -> list[str]:
    """다시 쓴 받는 말 한 문장의 결함."""
    out = recv_list_issues([recv], last_answer, prior, max_eojeol=RECV_MAX_EOJEOL_S5, copy_ratio=RECV_COPY_RATIO_S5)      # (P26-12 2)
    for name, hit in (("crit_word", bool(crit_words(recv, leader_texts))), ("state_talk", state_talk(recv)), ("broken_end", broken_end(recv)),
                      ("mark", mark_leak(recv, leader_texts)), ("recv_old", recv_old(recv, leader_texts)), ("recv_guess2", recv_again and recv_guess(recv)),
                      ("recv_first", recv_first(recv)), ("recv_caus", recv_caus(recv, last_answer)),
                      ("hon_other", hon_other(recv)), ("recv_define", recv_define(recv)), ("recv_subj", recv_direct(recv, last_answer) or recv_subj(recv, last_answer)),      # (P26-13)
                      ("recv_eval", s5_verdict(recv) and "recv_eval" not in out),
                      ("recv_lack", recv_lack(recv)), ("first_word", bool(first_words(recv, leader_texts))), ("noun_hon", noun_hon(recv))):      # (P26-14)
        if hit:
            out.append(name)
    return out


def s5_q_left(text: str | None, issues: list[str] | None, leader_texts: list[str] | None) -> list[str]:
    """다시 쓴 뒤에도 질문에 남은 '0이어야 하는 것' — 한 번 더 다시 쓴다."""
    q = _last_question(text)
    out = [i for i in ("yn_end", "same_q", "then_same", "then_miss", "then_narrow", "then_frame", "then_time", "then_one", "q_sense",
                       "then_presup", "q_guess")      # (P26-14) 깔고 묻는 꼴 · 짐작을 묻는 질문
           if i in (issues or [])]      # (P26-11·12) '그 뒤' 질문의 뜻·대상·틀·때 · (P26-13) 그 건·그 사람으로 좁힘 · 뜻이 통하지 않는 꼴
    if "hon_other" in (issues or []) and hon_other(q):
        out.append("hon_other")
    if "mark" in (issues or []) and mark_leak(drop_recv(text), leader_texts):
        out.append("mark")
    if "crit_word" in (issues or []) and crit_words(q, leader_texts):
        out.append("crit_word")
    if "state_talk" in (issues or []) and state_talk(q):
        out.append("state_talk")
    if "first_word" in (issues or []) and first_words(q, leader_texts):
        out.append("first_word")      # (P26-14 7)
    if "noun_hon" in (issues or []) and noun_hon(q):
        out.append("noun_hon")
    return out


def s5_finish(text: str, issues: list[str] | None, leader_texts: list[str] | None, meta: dict) -> tuple[str, list[str]]:
    """다시 쓴 뒤에도 받는 말에 남은 것(기준 낱말 · 점검 상태 · 깨진 끝맺음 · 앞의 답을 받음 · 두 번째 짐작형)은 받는 말을 뗀다. (글, 남은 결함)."""
    left = list(issues or [])
    body = " ".join(recv_of(text))
    if not body or not has_question(text):
        return text, left
    rest = drop_recv(text)
    drop = [x for x in ("recv_old", "recv_guess2", "recv_first", "recv_caus", "recv_define", "recv_subj", "recv_lack") if x in left]
    for name, hit in (("crit_word", lambda t: bool(crit_words(t, leader_texts))), ("state_talk", state_talk), ("broken_end", broken_end),
                      ("mark", lambda t: mark_leak(t, leader_texts)), ("hon_other", hon_other),
                      ("first_word", lambda t: bool(first_words(t, leader_texts))), ("noun_hon", noun_hon)):      # (P26-14)
        if name in left and hit(body):
            drop.append(name)
            if not hit(rest):
                left.remove(name)
    if not drop:
        return text, left
    meta["s5_recv_drop"] = "+".join(drop)
    return rest, [x for x in left if x == "recv_glued" or not (x.startswith("recv_") or x == "no_recv")]


def build_system_s5(kind: str, persona_name: str | None, *, sub_name: str | None, can_close: bool, single_tail: bool, prior: bool,
                    tail_levels: bool, plan: str, hard: bool, stage: str | None = None, items: list | None = None, recv_again: bool = False,
                    then_full: list[str] | None = None, tail_as: str | None = None, lack: bool = False) -> str:
    """(P26-9) 5점 척도의 사례 중간·마무리 턴 지시문 — 뼈대(받는 말 + 질문, 닫음 표지, 합쇼체 줄, 말투)는 build_system_s 와 같다.
    stage — (P26-10) 'act'(그 일 안의 행동) · 'then'('그 뒤' 열린 질문) · 'ladder'(아직 비어 있는 것만 아래부터 하나). 그 밖('tail' · 'prior' · None)은 P26-9 조립.
    items — ladder 의 차례((열쇠, 문장) — s5_items). recv_again — 이 일에서 짐작형 받는 말을 이미 한 번 썼다(hard 는 False 로 넘어온다).
    then_full — (P26-12 1) 이 영역에서 이미 절반을 채운 '그 뒤' 틀(then_full — 지시문에서 닫는다). 실행력은 '그 뒤' 대신 그 일이 어떻게 마무리됐는지를 묻는다.
    (P26-11 1) 차례가 있는 ladder 턴은 지시문 끝에 출력 꼴(JSON — ladder_out_lines)이 붙고, 글 속의 닫음 표지 줄은 뺀다.
    tail_as — (P26-13 3) 여는 답에 '그 뒤'가 있는 짧은 사례의 꼬리 질문을 어떻게 고르는지: 'own'(넓어진 데서 리더가 직접 한 일) · 'ladder'(차례에서 가장 아래의 빈 것) ·
    None(P26-9 조립 — 실행력)."""
    from diag_project.services.persona_register import register_hint, register_of
    tail = kind == "mid" and single_tail
    recv = S5_RECV_HARD_LINES if hard else S5_RECV_AGAIN_LINES if recv_again else S5_RECV_PLAIN_LINES
    formal = (FORMAL_RECV_LINE if hard else FORMAL_PLAIN_RECV_LINE) if register_of(persona_name) == "formal" else ""
    if lack:      # (P26-14 1) 없다 류 답 — 받는 말은 코드가 붙인다
        recv, formal = S5_RECV_NONE_LINES, ""
    json_out = (stage == "ladder" or (tail and tail_as == "ladder")) and bool(items)
    out_lines = ""
    if tail and tail_as == "own":
        body = _S5_MID_LADDER.replace(_RECV_SLOT, recv) + SINGLE_TAIL_LINE + S5_SHORT_TAIL_LINE + S5_TAIL_OWN_LINE + S5_WORDS_LINE
    elif tail and tail_as == "ladder" and json_out:
        body = (_S5_MID_LADDER.replace(_RECV_SLOT, recv) + SINGLE_TAIL_LINE + S5_SHORT_TAIL_LINE
                + _ladder_lines_s5(kind, sub_name, plan, list(items or []), False))
        out_lines = ladder_out_lines(kind, False)
    elif stage == "act" and kind == "mid":
        body = _S5_MID_ACT.replace(_RECV_SLOT, recv) + S5_ACT_LINE
    elif stage == "then":
        if s5_type(sub_name) == "exec":      # (P26-12 1) 실행력 — 그 일이 어떻게 마무리됐는지
            body = (_S5_MID_THEN_EXEC if kind == "mid" else _S5_WRAP_THEN_EXEC).replace(_RECV_SLOT, recv)
        else:      # (P26-13 3) 짧은 사례의 꼬리 질문은 그 건·그 사람으로 좁히지 않는 줄로
            body = ((_S5_MID_THEN_SHORT if tail else _S5_MID_THEN) if kind == "mid" else _S5_WRAP_THEN).replace(_RECV_SLOT, recv).replace(
                _S5_THEN_SLOT, then_pick_lines(then_full))
        body += (SINGLE_TAIL_LINE + S5_SHORT_TAIL_LINE if tail else "")
    elif json_out:
        base = _S5_MID_LADDER if kind == "mid" else S_KIND_S5["wrap"].replace(_S5_WRAP_CLOSE_LINE, "")
        body = base.replace(_RECV_SLOT, recv) + _ladder_lines_s5(kind, sub_name, plan, list(items or []), can_close)
        out_lines = ladder_out_lines(kind, can_close)
    elif stage == "ladder":
        body = ((_S5_MID_LADDER if kind == "mid" else S_KIND_S5["wrap"]).replace(_RECV_SLOT, recv) + (S_CLOSE_LINE if (kind == "mid" and can_close) else "")
                + _ladder_lines_s5(kind, sub_name, plan, list(items or []), can_close))
    else:
        body = (S_KIND_S5[kind].replace(_RECV_SLOT, recv) + (S_CLOSE_LINE if (kind == "mid" and can_close) else "")
                + (SINGLE_TAIL_LINE + S5_SHORT_TAIL_LINE if tail else "")
                + (S5_PRIOR_LINE if (kind == "mid" and prior) else "")
                + _plan_line_s5(plan, sub_name, tail_levels=bool(tail and tail_levels), prior=bool(kind == "mid" and prior))
                + (S5_SPREAD_LAST_LINE if plan in ("own", "use") else ""))      # (P26-10 2) 위 단계를 아래 단계보다 먼저 묻지 않는다
    return S_COMMON_S5 + body + formal + f"\n[말투] {register_hint(persona_name)} 리더를 부를 때는 '리더님'이라고만 한다." + out_lines


S5_RECV_ONLY_HEAD = ("[이번 턴 — 받는 말 한 문장만 다시 쓴다]\n"
                     "- 질문은 이미 정해졌다(입력의 [다시 쓰기]에 있다). 그 질문 앞에 놓일 받는 말 한 문장만 쓴다. 질문은 쓰지 않는다.\n")


def build_system_recv_s5(persona_name: str | None, *, hard: bool, recv_again: bool) -> str:
    """(P26-11 8) 받는 말만 다시 쓰는 호출의 지시문 — 받는 말 지시(어려움을 말한 답 · 그 밖)와 말투는 그 턴의 것과 같다."""
    from diag_project.services.persona_register import register_hint, register_of
    recv = S5_RECV_HARD_LINES if hard else S5_RECV_AGAIN_LINES if recv_again else S5_RECV_PLAIN_LINES
    formal = (FORMAL_RECV_LINE if hard else FORMAL_PLAIN_RECV_LINE.replace(" 질문은 합쇼체 그대로 쓴다.", "")) if register_of(persona_name) == "formal" else ""
    return (S_COMMON_S5 + S5_RECV_ONLY_HEAD + recv + formal
            + f"\n[말투] {register_hint(persona_name)} 리더를 부를 때는 '리더님'이라고만 한다.")


def build_system_s(kind: str, persona_name: str | None, *, can_close: bool = False, single_tail: bool = False, prior: bool = False,
                   tail_levels: bool = False, spread: bool = False, tail_spread: bool = False, spread_ops: str = "", plan: str | None = None,
                   hard: bool = True, sub_name: str | None = None, s5_ctx: dict | None = None) -> str:
    """plan — (P22-A1) 이 턴에서 팀 밖(확산)을 어떻게 다룰지(spread_plan 의 결과). 넘기지 않으면 종전 표지(spread · tail_spread · spread_ops)에서 옮긴다.
    sub_name — (P26-9) 5점 척도(FM_SCALE5=1)의 사례 중간·마무리 턴에서만 쓴다(유형별 묻는 방향). 꺼져 있으면 쓰이지 않는다.
    hard — (P25 A-3) 리더의 방금 답에 어려움·반대·압박·실패를 말한 대목이 있는가(hardship_said). 있으면 그 어려움에 반응하는 받는 말,
      없으면 답의 한 가지를 말하듯 받는 말로 지시한다(사례 중간·마무리 턴).
    P16-3 실험의 지시문 — kind 'mid' | 'wrap' | 'rapport' | 'align'. 닫음 표지를 쓰는 길은 사례 중간 턴에서 can_close 일 때만 열어 준다(P16-2 조건 그대로)."""
    from diag_project.services.persona_register import register_hint, register_of
    persona_name = formal_alias(persona_name)      # (P24-3 A-5) Lucas 도 합쇼체 기준으로
    if kind in ("mid", "wrap") and s5_on():      # (P26-9) 5점 척도 — 꺼져 있으면 아래 종전 조립 그대로
        return build_system_s5(kind, persona_name, sub_name=sub_name, can_close=can_close, single_tail=single_tail, prior=prior,
                               tail_levels=tail_levels, plan=(plan if plan is not None else "none"), hard=hard, **(s5_ctx or {}))      # (P26-10) 단계·차례
    if plan is None:
        plan = _legacy_plan(kind, single_tail, spread, tail_spread, spread_ops)
    tail = kind == "mid" and single_tail
    body = (S_KIND[kind].replace(_RECV_SLOT, RECV_HARD_LINES if hard else RECV_PLAIN_LINES) + (S_CLOSE_LINE if (kind == "mid" and can_close) else "")
            # (P19-1 · 판정 2) 짧은 사례의 꼬리 질문 — 확산을 물어야 하는 턴과 범위 내 최선형에는 Lv.2·Lv.3 서술 줄 대신 그 줄
            + (SINGLE_TAIL_LINE + SHORT_TAIL_LINE + (TAIL_LEVELS_LINE if (tail_levels and plan not in ("own", "ops", "best")) else "") if tail else "")
            + (PRIOR_LINE if (kind == "mid" and prior) else "")
            # (P22-A1) 팀 밖(확산)을 어떻게 다룰지 — 사례 중간·마무리 턴에만
            + (_plan_line(plan, kind, tail) if kind in ("mid", "wrap") else "")
            # (P23-3) 받는 말 두 자리(라포·영역 정의)는 합쇼체 줄의 세 코치에게 '-시군요' 꼴을 열어 준다. 사례 턴은 종전대로 합쇼체로 맺는다
            + (RECV_SOFT_LINE if (kind in ("rapport", "align") and _formal_line(persona_name))
               else (FORMAL_RECV_LINE if hard else FORMAL_PLAIN_RECV_LINE) if (kind in ("mid", "wrap") and register_of(persona_name) == "formal") else ""))
    return S_COMMON + body + f"\n[말투] {register_hint(persona_name)} 리더를 부를 때는 '리더님'이라고만 한다."


def build_user_s(kind: str, *, chapter: str | None = None, sub_name: str | None = None, case: list[tuple[str, str]] | None = None,
                 next_q: str | None = None, note: str | None = None, prior: str | None = None, tail_levels: str | None = None,
                 recvs: list[str] | None = None, then_avoid: list[str] | None = None, shown_hint: str = "") -> str:
    """입력 — 사례 중간·마무리 턴: 영역 정의 · 하위역량 · 수준 기준 · 지금 다루는 일의 대화. 라포·영역 정의: 지금까지의 대화(라포는 이어질 고정 질문도).
    recvs — (P24-3 → P24-4 3) 이 영역에서 앞서 쓴 받는 말들 — 문장을 그대로 넣지 않고, 직전 세 번의 끝맺음과 이미 두 번 쓴 표현을 '쓰지 않을 꼴'로 넘긴다."""
    convo = "\n".join(f"{'코치' if r == 'model' else '리더'}: {re.sub(chr(10) + '+', ' ', t or '').strip()}" for r, t in (case or []))
    tail = (f"[다시 쓰기] {note}\n\n" if note else "") + "이제 코치가 할 말을 씁니다."
    if kind in ("mid", "wrap"):
        from diag_project.data.competencies import COMPETENCY_FRAMEWORK
        comp = COMPETENCY_FRAMEWORK.get(chapter or "") or {}
        return (
            f"[영역] {comp.get('name', chapter)} — {comp.get('description', '')}\n"
            f"[지금 다루는 하위역량] {sub_name or '(정해지지 않음 — 이 영역의 하위역량 전체를 참고)'}\n\n"
            f"[수준 기준 — 코치만 보는 자료]\n{(level_block_s5 if s5_on() else level_block)(chapter or '', sub_name)}\n\n"      # (P26-9)
            + ((tail_levels or "") if kind == "mid" else "")
            + _prior_block(prior if kind == "mid" else None)
            + f"[지금 다루는 일의 대화 — 마지막 줄이 리더가 방금 한 답]\n{convo}\n\n"
            + recv_avoid_block(recvs)
            + then_avoid_block(then_avoid)      # (P26-10 2) '그 뒤' 열린 질문의 턴에만 — 그 밖에는 빈 문자열
            + (shown_hint or "")      # (P26-13 6) 차례가 있는 턴에만 — 앞의 답에서 이미 말했을 수 있는 차례. 그 밖에는 빈 문자열
            + tail
        )
    return (f"[지금까지의 대화 — 마지막 줄이 리더가 방금 한 답]\n{convo}\n\n"
            + (f"[이어질 질문]\n{next_q}\n\n" if (kind == "rapport" and next_q) else "") + tail)


def split_close(raw: str | None) -> tuple[str, str | None]:
    """(닫음 표지 앞의 글, 이유 줄 | None) — 표지가 없으면 (글, None). 이유 줄은 기록에만 남기고 리더에게 나가지 않는다."""
    t = (raw or "").strip()
    i = t.find(CLOSE_TAG)
    if i >= 0:
        return t[:i].strip(), t[i + len(CLOSE_TAG):].strip()
    if is_close(t):
        return "", re.sub(r"^[\s\[\]'\"‘’“”]*닫음[\s\[\]'\"‘’“”]*", "", t).strip()
    return t, None


def receive_only(text: str | None) -> str:
    """받는 말만 — 첫 질문 문장부터 뒤는 버린다(라포·영역 정의에서 모델이 질문을 덧붙였을 때)."""
    out: list[str] = []
    for x in split_sentences(_LABEL_RE.sub(r"\1", clean(text))):
        x = x.strip()
        if not x:
            continue
        if is_question(x):
            break
        out.append(x)
    return " ".join(out).strip()


def front_long(text: str | None, last_answer: str | None) -> bool:
    """질문의 앞 절이 리더 답을 옮긴 것이고(내용 낱말 둘 이상 겹침) 여섯 어절을 넘는가 — 한 번 다시 쓰게 한다(코드로 떼지 않는다)."""
    from diag_project.services.turn_checks import BORROW_MAX_EOJEOL, question_first_clause, receive_shared_words
    q = next((x.strip() for x in split_sentences(text or "") if x.strip() and is_question(x)), "")
    front = question_first_clause(q) if q else ""
    return bool(front) and len(front.split()) > BORROW_MAX_EOJEOL and len(receive_shared_words(front, last_answer or "")) >= FRONT_SHARED_MAX


def tidy_s(text: str | None, *, mode: str, notice: str | None = None) -> tuple[str, dict]:
    """Sonnet 이 쓴 사례 턴의 최소 정리 — 번호·따옴표·안쪽 표지를 떼고, 마무리 턴은 이해 확인과 질문 사이에 고정 문구를 넣는다(모델이 쓴 알림 문장은 지운다).
    평서문·앞 절·끝맺음은 건드리지 않는다. (결과, 기록 — n_q 질문 문장 수 · parts 마무리 턴이 갖춘 토막)."""
    info: dict = {}
    raw = clean(text)
    t = _LABEL_RE.sub(r"\1", raw)
    if t != raw:
        info["label"] = 1
    sents = [x.strip() for x in split_sentences(t) if x.strip()]
    qs = [x for x in sents if is_question(x)]
    info["n_q"] = len(qs)
    if mode != "wrap":
        return " ".join(sents).strip(), info
    body = [x for x in sents if not is_question(x) and not _NOTICE_RE.search(x)]
    put = notice if (qs and notice) else None
    info["parts"] = ("1" if body else "") + ("2" if put else "") + ("3" if qs else "")
    return " ".join(body + ([put] if put else []) + qs).strip(), info


def turn_issues_s(text: str | None, info: dict | None, *, mode: str, last_answer: str | None, asked: set[str] | None = None,
                  single_tail: bool = False, prior_recv: list[str] | None = None, s5: bool = False) -> list[str]:
    """Sonnet 이 쓴 사례 턴에서 한 번 다시 쓰게 할 것 — again(이 사례에서 이미 물은 팀의 방식·팀 밖) · 받는 말(recv_issues — P24-3) ·
    two_q(질문 문장이 둘) · jeohui(코치 말의 '저희') · alt(P24-1 — 사례 중간 턴이 둘 가운데 고르게 함).
    (P24-3) 마무리 턴의 이해 확인 길이(sum_long·sum_meta)와 사례 중간 턴의 앞 절 길이(front_long)는 보지 않는다 — 이해 확인 문장이 없어졌고 앞 절 규칙은 뺐다."""
    out: list[str] = []
    if set(asked or ()) & asked_kinds(text):
        out.append("again")
    out.extend(recv_issues(text, last_answer, prior_recv, s5=s5))
    if int((info or {}).get("n_q") or 0) >= 2:
        out.append("two_q")
    if mode == "mid" and asks_pick(text):
        # (2026-12-04 P24-1) 꼬리 질문이 둘 가운데 고르게 했다 — 한 번 다시 쓴다(그래도 그러면 그대로 쓴다). 12/4 운영: 고르는 질문 뒤에 읽을 수 없는
        #   입력이 들어오자 다시 묻는 턴이 앞 선택지를 사실처럼 깔았다. P16-2 판정('사례 중간 턴은 고르기를 다시 쓰지 않는다')을 이 항목만 되돌린다.
        out.append("alt")
    if single_tail and mode == "mid" and asks_other_reaction(text):
        out.append("reaction")      # (P19-1) 짧은 사례의 꼬리 질문이 팀원·상대의 반응을 물었다 — 한 번 다시 쓴다(그래도 그러면 그대로 쓴다)
    if "저희" in (text or ""):
        out.append("jeohui")
    if long_sentence(text) and "recv_glued" not in out:
        out.append("long_sent")      # (P25 A-5) 한 문장 마흔 어절 초과
    return out


async def render_s(llm, *, mode: str, chapter: str, sub_name: str | None, case: list[tuple[str, str]], persona_name: str | None = None,
                   coach_said: list[str] | None = None, trace: list | None = None, meta: dict | None = None,
                   asked: tuple[str, ...] | list[str] | set[str] = (), can_close: bool = False, single_tail: bool = False,
                   prior: str | None = None, beyond_n: int | None = None, spread_heard: bool = False,
                   then_qs: list[str] | None = None, then_area: list[str] | None = None, late: bool = False, tail_last: bool = False,
                   emp_session: list[str] | None = None) -> tuple[str | None, str]:
    """emp_session — (P31-1 B-6) 이 세션의 앞선 코치 턴들에 나온 공감 문장. 5점 척도에서만 쓴다.
    tail_last — (P29-4 6) 짧은 사례의 두 번째(마지막) 꼬리 질문. 5점 척도에서만 쓴다.
    late — (P29-1 B-4) 리더가 앞에서 없다고 한 질문의 일을 늦게 떠올려 말한 답을 받는 턴(5점 척도에서만 쓴다).
    then_area — (P26-11 2) 이 영역의 앞선 사례들에서 쓴 '그 뒤' 질문 — '지금' 뼈대를 영역당 두 번까지만 쓰게 한다. 5점 척도에서만 쓴다.
    then_qs — (P26-10) 이 세션의 앞선 사례들에서 쓴 '그 뒤' 열린 질문(호출자가 원장에서 읽어 넘긴다) — 같은 틀을 되풀이하지 않게 한다. 5점 척도에서만 쓴다.
    spread_heard — (P25 A-6) 같은 일에 대해 이 세션의 앞선 대화에서 팀 밖을 이미 묻고 답을 들었다(호출자가 판별해 넘긴다) — 이 턴에서는 묻지 않는다.
    (P16-4) Sonnet 이 쓰는 사례 중간 턴·마무리 턴 — (코치 턴 | None, 기록 'llm' | 'llm_retry' | 'llm_first' | 'close' | 'stub' | 'miss:<사유>').
    확인(빈 턴·질문 없음·말투·누설·쓸 수 없는 닫음 표지)에서 떨어지거나 다시 쓸 것(turn_issues_s)이 있으면 사유를 넘겨 한 번만 다시 부른다.
    다시 쓴 뒤: 이미 물은 것을 다시 묻는 마무리 턴은 내지 않는다('miss:again') · 여전히 긴 이해 확인은 빼고 [고정 문구 + 질문]만 · 그 밖은 그대로 쓴다(meta['left']).
    닫음 표지: 사례 중간 턴은 can_close 일 때만 받아 'close'(받아들이는 것은 호출자), 마무리 턴은 물을 것이 없다는 뜻으로 'close'(호출자가 마무리 턴 없이 넘긴다).
    표지 뒤의 이유 줄은 meta['close_reason'] 에만 남긴다. coach_said 는 마무리 턴의 고정 문구를 고르는 데만 쓴다(입력에는 넣지 않는다)."""
    meta = meta if meta is not None else {}
    meta["model"] = "sonnet"
    if os.getenv("FM_LLM_STUB"):
        return None, "stub"
    if llm is None or not case:
        return None, "miss:no_llm" if llm is None else "miss:no_material"
    if s5_on():
        # (2026-12-14 P28-1) 5점 척도 — 사례 안 턴은 본보기 기준으로 다시 쓴 지시문과 남긴 검사로 쓴다(coach_s5). 이 함수의 아래쪽 5점 척도 갈래는 더 지나지 않는다.
        #   꺼져 있으면 이 줄을 지나지 않는다 — 아래는 글자까지 종전 그대로다.
        from diag_project.services import coach_s5 as _c5
        return await _c5.render(llm, mode=mode, chapter=chapter, sub_name=sub_name, case=case, persona_name=persona_name, coach_said=coach_said,
                                trace=trace, meta=meta, asked=set(asked or ()), can_close=can_close, single_tail=single_tail, prior=prior,
                                spread_heard=spread_heard, late=late, tail_last=tail_last, emp_session=emp_session)
    asked = set(asked or ())
    can_close = bool(can_close) and mode == "mid"
    leader_texts = [t for r, t in case if r == "user"]
    single_tail = bool(single_tail) and mode == "mid"
    persona_name = formal_alias(persona_name)      # (P24-3 A-5) 합쇼체 코치는 질문도 합쇼체로 — Lucas 도 합쇼체 기준으로 쓰고 검사한다
    # (P22-A1) 이 턴에서 팀 밖(확산)을 어떻게 다룰지 — 리더가 팀 밖에서도 쓰인다고 말한 사례에서만 묻는다(own: 본인이 한 일 · ops: 넓힌 뒤 맡은 일).
    #   말하지 않은 사례는 깊은 사례의 마무리 턴에서 영역당 한 번만 '이어졌는지'를 물을 수 있고(free — beyond_n 은 호출자가 원장에서 읽어 넘긴다),
    #   그 밖에는 팀 밖을 쓸 수 없는 물음으로 둔다(asked 에 넣는다 — 물으면 한 번 다시 쓰고, 마무리 턴은 그래도 물으면 내지 않는다).
    _s5 = s5_on()      # (P26-9) 5점 척도 — 팀 밖은 own(누가 넓혔는지) → use(그 부서가 지금 어떻게 쓰는지), 여섯은 best
    plan = (spread_plan_s5 if _s5 else spread_plan)(leader_texts, sub_name, mode=mode, beyond_n=beyond_n)
    if spread_heard and plan != "best":
        plan = "prior"      # (P25 A-6) 앞선 대화에서 이미 들은 답을 그 일의 근거로 잇는다 — 팀 밖은 이 턴에서 고를 수 있는 물음이 아니다
        meta["spread_prior"] = 1
    meta["plan"] = plan
    tail_spread = single_tail and plan == "own"      # (P19 판정 2) 짧은 사례의 하나뿐인 꼬리 질문 — 그 확산에서 리더가 한 일
    if tail_spread:
        meta["tail_spread"] = 1
    _tail_ops = single_tail and plan == "ops"         # (P20-1 판정 4) 넓힌 뒤 본인이 맡고 있는 일
    if _tail_ops:
        meta["tail_ops"] = 1
    levels = tail_levels_block(chapter, sub_name) if (single_tail and plan not in ("own", "ops", "best")) else ""      # (P19-1) 그 하위역량의 Lv.2·Lv.3 서술
    if _s5:
        levels = tail_levels_block_s5(chapter, sub_name) if single_tail else ""      # (P26-9) 아래 단계부터 — 팀 밖을 말한 사례에도 2.0~4.0 기준을 준다
    # (P26-10 2) 5점 척도 — 묻는 순서: 행동(act) → '그 뒤' 열린 질문(then) → 아직 비어 있는 것만 아래부터 하나(ladder). 그 밖(tail·prior)은 P26-9 그대로.
    stage = s5_stage(mode, case, asked, single_tail=single_tail, prior=bool(prior)) if _s5 else None
    if _s5 and "a_origin" not in asked and not method_said(leader_texts):
        asked = asked | {"a_origin"}      # (P26-14 3) '어디서 나온 방식인지'는 리더가 방식·기준을 말했을 때만 차례에 넣는다
        meta["no_origin"] = 1
    items: list[tuple[str, str]] = []
    # (P26-13 3) 여는 답에 '그 뒤'가 있는 짧은 사례 — 팀 밖을 말했으면 넓어진 데서 리더가 직접 한 일, 그 밖에는 차례에서 가장 아래의 빈 것(실행력은 P26-9 그대로)
    tail_as = None
    if _s5 and stage == "tail" and s5_type(sub_name) != "exec":
        tail_as = "own" if plan == "own" else "ladder" if s5_items(sub_name, plan, asked) else None
        if tail_as:
            levels = ""
            meta["tail_as"] = tail_as
    if stage in ("act", "then", "ladder") or tail_as == "ladder":
        items = s5_items(sub_name, plan, asked) if (stage == "ladder" or tail_as == "ladder") else []
        if stage == "then":
            levels = ""
        if any(k in ("a_own", "a_use") for k, _ in items):
            asked = asked - {"beyond"}      # 팀 밖은 리더가 말한 사례에서만, 차례의 맨 끝에서, own·use 한 번씩
            if mode == "wrap":
                meta["spread"] = 1
        else:
            asked = asked | {"beyond"}
    elif mode == "wrap" and plan in ("own", "ops", "use"):
        meta["spread"] = 1
        asked = asked - {"beyond"}      # 이 사례에서 팀 밖을 이미 물었어도 이 물음은 낼 수 있다
    elif plan not in ("own", "ops", "use", "free"):
        asked = asked | {"beyond"}
    last_answer = leader_texts[-1] if leader_texts else ""
    hard = hardship_said(last_answer)      # (P25 A-3) 리더의 방금 답에 어려움을 말한 대목이 있는가 — 받는 말 지시가 갈린다
    if _s5 and hard and not hardship_own(last_answer):
        hard = False      # (P26-11 4) 남들 사이의 갈등만 말한 답 — 리더 본인의 어려움이 아니다
        meta["hard_others"] = 1
    recv_again = bool(_s5 and hard and s5_guess_n(case) >= 1)      # (P26-10 7) 짐작형 받는 말은 한 사례에서 한 번까지
    if recv_again:
        hard = False
        meta["recv_again"] = 1
    meta["hard"] = 1 if hard else 0
    if _s5:
        meta["stage"] = stage
    exec_then = bool(_s5 and stage == "then" and s5_type(sub_name) == "exec")      # (P26-12 1) 실행력 — 그 일이 어떻게 마무리됐는지
    # (2026-12-11 P26-14 1) 없다·모르겠다·기억나지 않는다·그때 한 번뿐이라는 답 — 받는 말은 모델이 쓰지 않고 코드가 짧은 한마디를 붙인다
    lack = bool(_s5 and none_only(last_answer))
    ack = pick_ack(persona_name, coach_said) if _s5 else ""
    if lack:
        meta["lack"] = 1
        hard = False
        meta["hard"] = 0
    # (P26-14 3) '그 뒤' 질문의 답이 없다는 답뿐이다 — 그 위 칸(팀이 쓰는 모습·또 쓴 일·팀 밖·주기와 기록)은 묻지 않고 이 사례를 닫는다.
    #   바로 앞 코치 질문이 이 사례의 '그 뒤' 질문일 때만(호출자가 넘긴 then_qs — 사례 원장의 then_q). 실행력의 '그 뒤' 질문은 그 일의 끝을 묻는 것이라 닫지 않는다.
    if lack and stage == "ladder" and s5_type(sub_name) != "exec":
        _prev_q = next((_last_question(t) for r, t in reversed(case) if r == "model"), "")
        if _prev_q and any(q_overlap(_prev_q, x) >= 0.9 for x in (then_qs or []) if x):
            meta.update({"close": 1, "close_reason": "shown:then_none", "aim": "close", "then_none": 1})
            return None, "close"
    full: list[str] = []      # (P26-14 2) 영역 안 틀 닫기(then_full)는 버렸다 — '그 뒤' 질문의 꼴은 하나다
    short = bool(_s5 and single_tail and stage == "then" and not exec_then)      # (P26-13 3) 짧은 사례의 '그 뒤' 질문 — 그 건·그 사람으로 좁히지 않는다
    if short:
        full = [f for f in full if f in THEN_SHORT_FRAMES]      # 짧은 사례가 고를 수 있는 틀은 둘 — 둘 다 닫히면 닫지 않는다
        full = [] if len(full) >= len(THEN_SHORT_FRAMES) else full
    ladder_json = bool(_s5 and (stage == "ladder" or tail_as == "ladder") and items)      # (P26-11 1) 차례가 있는 턴 — 출력이 JSON(고른 것은 말과 다른 칸으로 받는다)
    hint = shown_hint_block(shown_hint(items, leader_texts)) if ladder_json else ""      # (P26-13 6) 앞의 답(두 턴 앞까지)에서 이미 말했을 수 있는 차례
    if _s5 and stage == "ladder" and not items and s5_type(sub_name) != "exec" and (mode == "wrap" or can_close):
        # (2026-12-11 P26-12 4) 차례가 빈 턴 — 차례의 것을 이미 한 번씩 묻거나 들었다. 더 물을 것이 없으므로 모델을 부르지 않고 닫는다
        #   (p2611 사람 사례 2: 차례를 다 쓴 뒤 2턴을 더 물었다 — 닫는 길이 차례가 있는 JSON 턴에만 있었다). 닫을 수 없는 턴(꼬리 답이 둘에 못 미치거나
        #   행동 칸이 비었다)과 실행력은 종전대로 모델이 쓴다.
        meta.update({"close": 1, "close_reason": "shown:all_asked", "aim": "close", "empty_close": 1})
        return None, "close"
    system = build_system_s(mode, persona_name, can_close=can_close, single_tail=single_tail, prior=bool(prior), tail_levels=bool(levels), plan=plan, hard=hard,
                            sub_name=sub_name, s5_ctx=({"stage": stage, "items": items, "recv_again": recv_again, "then_full": full, "tail_as": tail_as,
                                                        "lack": lack} if _s5 else None))
    case_qs = [q for q in (_last_question(t) for r, t in case if r == "model") if q] if _s5 else []
    then_prev = [q for q in (then_qs or []) if q] if (_s5 and stage == "then") else []
    if _s5 and stage == "then":
        meta["then_branch"] = "exec" if exec_then else "nature"
        if full:
            meta["then_full"] = list(full)

    def _done(t_: str, inf_: dict, iss_: list[str], how_: str) -> tuple[str | None, str]:
        if not _s5:
            return _finish_s(t_, inf_, iss_, how_, meta, mode)
        t_, iss_ = s5_finish(t_, iss_, leader_texts, meta)      # 다시 쓴 뒤에도 받는 말에 남은 것 — 받는 말을 뗀다
        if mark_leak(t_, leader_texts):
            # (P26-11 1) 마지막 거름 — 안쪽 표지가 남은 말은 내보내지 않는다: 표지를 떼고, 그래도 남으면 이 턴을 내지 않는다(호출자가 종전 경로로 쓴다)
            t_ = strip_marks(t_)
            meta["mark_strip"] = 1
            if mark_leak(t_, leader_texts) or not has_question(t_):
                meta["mark_block"] = 1
                return None, "miss:mark"
        iss_ = [x for x in iss_ if x != "mark"]
        res = _finish_s(t_, inf_, iss_, how_, meta, mode)
        if res[0] and not recv_of(res[0]) and lack:
            # (P26-14 1) 없다 류 답 — 짧은 한마디를 질문 앞에 놓는다. (P26-15 3) 한 일이 든 답에는 붙이지 않는다(받는 말을 되짚어 뗐어도 질문만 낸다 —
            #   p2614l 사람 t10: 한 일을 말한 답에 "네, 알겠습니다."만 나갔다)
            res = (f"{ack} {res[0]}", res[1])
            meta["ack"] = ack
            meta["recv"] = 1
        if res[0]:
            _rs = recv_of(res[0])
            meta["recv_guess"] = 1 if (_rs and recv_guess(_rs[0])) else 0
            meta["q_chars"] = len(_last_question(res[0]))
            if stage == "then":
                meta["then_kind"] = then_kind(_last_question(res[0]))
        return res

    async def _recv_again(t0: str, inf0: dict, iss0: list[str]) -> tuple[str | None, str]:
        """(P26-11 8) 받는 말만 다시 쓴다 — 질문은 처음 것 그대로. 다시 쓴 받는 말이 확인에서 떨어지면 받는 말 없이 질문만 낸다."""
        q0 = _last_question(t0)
        # (P26-12 2) 메모는 걸린 까닭 + '리더가 한 말의 사실 하나만, 감정·평가를 얹지 않음' — '상황의 무게에 반응한다' 류는 넣지 않는다
        note_r = (f"질문은 이 문장으로 정해졌다: {q0} 이 질문 앞에 놓일 받는 말 한 문장만 쓴다. "
                  + " ".join(dict.fromkeys(x for x in (turn_note(i, t0, leader_texts, hard=hard) for i in iss0) if x)) + " " + S5_RECV_ONLY_NOTE)
        meta["rewrite_recv"] = 1
        new, bad = "", ["error"]
        try:
            out_r = await llm._generate_with_retry(
                prompt=build_user_s(mode, chapter=chapter, sub_name=sub_name, case=case, note=note_r, prior=prior, tail_levels=levels, recvs=recvs),
                system_instruction=build_system_recv_s5(persona_name, hard=hard, recv_again=recv_again), max_tokens=120, thinking_budget=0,
                call_type=f"coach_v2_{mode}", model=_sonnet_model(), temperature=0.4)
            new = strip_marks(receive_only(split_close(out_r)[0]))
            new = (split_sentences(new) or [""])[0].strip()
            if new and new[-1] not in ".!?…":
                new += "."
            if new and hard:
                new = fit_register(persona_name, new)
            bad = recv_new_issues(new, last_answer=last_answer, leader_texts=leader_texts, prior=recvs, recv_again=recv_again) if new else ["empty"]
            if new and not bad and not check(f"{new} {q0}", mode=mode, persona_name=persona_name, leader_texts=leader_texts)[0]:
                bad = ["check"]
        except Exception as e:  # noqa: BLE001
            logger.warning("coach v2 (sonnet) receive rewrite failed: %s", e)
        keep = bool(new) and all(x in _S5_RECV_KEEP for x in bad)
        if trace is not None and bad:
            trace.append([f"coach_v2:{mode}", f"recv_again:{'+'.join(bad)}", (new or "")[:200]])
        if not keep:
            meta["s5_recv_drop"] = "+".join(bad) or "miss"
        return _done(f"{new} {q0}" if keep else q0, inf0, [x for x in bad if keep], "llm_retry")
    notice = None      # (P24-3) 마무리 턴은 [받는 말] + [확인 질문] — 고정 알림 문구를 끼우지 않는다
    recvs = prior_recvs(coach_said)
    why, note, first, second = "empty", None, None, None
    attempt, limit = -1, 2      # (P26-10) 5점 척도에서 질문에 남은 '0이어야 하는 것'은 한 번 더 다시 쓴다(limit 3) — 그 밖에는 종전대로 두 번
    while attempt + 1 < limit:
        attempt += 1
        user = build_user_s(mode, chapter=chapter, sub_name=sub_name, case=case, note=note, prior=prior, tail_levels=levels, recvs=recvs,
                            then_avoid=None, shown_hint=hint)      # (P26-14 2) [앞의 다른 일에서 쓴 질문] 블록은 넣지 않는다(꼴은 하나 — 검사 then_same 만 본다)
        try:
            out = await llm._generate_with_retry(prompt=user, system_instruction=system, max_tokens=MAX_TOKENS, thinking_budget=0,
                                                 call_type=f"coach_v2_{mode}", model=_sonnet_model(), temperature=0.4)
        except Exception as e:  # noqa: BLE001
            logger.warning("coach v2 (sonnet) render failed: %s", e)
            why = "error"
            continue
        aim_n = None
        if _s5:
            lad = parse_ladder(out, len(items)) if ladder_json else None
            if lad is not None:
                # (P26-11 1) 고른 것은 말과 다른 칸으로 받았다 — 리더에게는 receive 와 question 만 나간다
                aim_n = lad["aim"]
                # (P26-12 4) 드러났다고 적은 것은 리더의 말에 그 내용이 있을 때만 받아들인다 — 없는 것은 원장에 적지 않고 기록(shown_drop)만 남긴다
                _sh_all = [(i, items[i - 1][0]) for i in lad["shown"]]
                _sh_bad = [(i, k) for i, k in _sh_all if not shown_ok(k, leader_texts)]
                meta["shown"] = [k for i, k in _sh_all if (i, k) not in _sh_bad]
                if _sh_bad:
                    meta["shown_drop"] = [k for _, k in _sh_bad]
                    _low = min(i for i, _ in _sh_bad)
                    if attempt == 0 and (not lad["question"] or (aim_n or 0) > _low):
                        # 말하지 않은 것을 건너뛰고 그 위의 것을 물었거나 닫으려 했다 — 한 번 다시 쓰게 한다(그것을 묻게)
                        why = "shown_miss"
                        note = S5_NOTES[why].replace("{n}", str(_low))
                        meta["rewrite"] = why
                        if trace is not None:
                            trace.append([f"coach_v2:{mode}", why, clean(out)[:200]])
                        continue
                if not lad["question"]:
                    if (mode == "wrap" or can_close) and not tail_as:      # (P26-11 3) 차례의 것이 모두 드러났다 — 이미 들은 것을 다시 묻지 않고 닫는다
                        meta["close"] = 1
                        meta["close_reason"] = "shown:" + ",".join(meta["shown"])
                        meta["aim"] = "close"
                        return None, "close"
                    why = "closed_tag"
                    note = RETRY_NOTES[why]
                    if trace is not None:
                        trace.append([f"coach_v2:{mode}", why, clean(out)[:200]])
                    continue
                out = f"{lad['receive']} {lad['question']}".strip()
            else:
                if ladder_json:
                    meta["ladder_plain"] = 1      # JSON 이 아닌 글로 돌아왔다 — 글 출력으로 다루고 겨냥은 낱말로 짐작한다(기록 aim 뒤에 '?')
                out, aim_n = split_aim(out)      # 옛 표지 꼴이 남아 있으면 뗀다 — 리더에게 나가지 않는다
        before, reason = split_close(out)
        if reason is not None and not has_question(before):
            if mode == "wrap" or can_close:
                meta["close"] = 1
                meta["close_reason"] = reason[:200]
                return None, "close"
            why = "closed_tag"      # 길을 열어 주지 않은 턴 — 한 번 더 묻게 한다
            note = RETRY_NOTES[why]
            if trace is not None:
                trace.append([f"coach_v2:{mode}", why, clean(out)[:200]])
            continue
        _src, _n_il, _broken_il = strip_instruction_leak(clean(before if reason is not None else out))      # (P23-A1) 지시문 조각을 먼저 뗀다
        text, info = tidy_s(_src, mode=mode, notice=notice)
        if _n_il:
            info["instr_leak"] = _n_il
        if hard:
            text = fit_register(persona_name, text)      # (P22-A5) 합쇼체 코치 — 공감하는 받는 말은 합쇼체로. (P25) 답의 한 가지를 받는 말은 '-군요/-네요' 그대로
        ok, why = check(text, mode=mode, persona_name=persona_name, leader_texts=leader_texts)
        if not ok:
            note = RETRY_NOTES.get(why)
            if trace is not None:
                trace.append([f"coach_v2:{mode}", why, text[:200]])
            continue
        if lack and has_question(text) and recv_of(text):
            text = drop_recv(text)      # (P26-14 1) 없다 류 답 — 모델이 받는 말을 써 왔어도 쓰지 않는다
            meta["lack_recv_cut"] = 1
        issues = turn_issues_s(text, info, mode=mode, last_answer=last_answer, asked=asked, single_tail=single_tail, prior_recv=recvs, s5=_s5)
        if lack:
            issues = [x for x in issues if x != "no_recv"]
        if _n_il and _broken_il:
            issues.append("instr_leak")      # 뗀 뒤 문장이 성립하지 않는다 — 한 번 다시 쓰고, 그래도 그러면 마무리 턴은 이해 확인을 뺀다
        if _s5:
            issues += s5_issues(text, stage=stage, leader_texts=leader_texts, case_qs=case_qs, then_qs=then_prev, recv_again=recv_again,
                                no_beyond="beyond" in asked, has_again="again" in issues, full=full, exec_then=exec_then, short=short)
            issues = list(dict.fromkeys(issues))      # (P26-13) 값 매김은 종전 검사와 5점 척도 검사가 함께 낼 수 있다
            info["aim"] = s5_aim("ladder" if tail_as == "ladder" else stage, items, aim_n, text)      # (P26-13 3) 차례에서 고른 꼬리 질문은 그 열쇠로 적는다
            if (stage == "ladder" or tail_as == "ladder") and items:
                info["aim_of"] = len(items)
        if issues and attempt == 0:
            first = (text, info, issues)
            note = " ".join((turn_note(i, text, leader_texts, hard=hard) if _s5 else RETRY_NOTES[i]) for i in issues)
            meta["rewrite"] = "+".join(issues)
            if trace is not None:
                trace.append([f"coach_v2:{mode}", f"rewrite:{meta['rewrite']}", text[:200]])
            if _s5 and recv_only_issues(issues, text, leader_texts):
                return await _recv_again(text, info, issues)      # (P26-11 8) 받는 말만 걸렸다 — 질문은 그대로 두고 받는 말만 다시 쓴다
            continue
        _q_left = s5_q_left(text, issues, leader_texts) if (_s5 and attempt == 1 and limit == 2) else []
        if _q_left:
            second = (text, info, issues)
            limit = 3
            note = " ".join(s5_note(i, text, leader_texts) for i in _q_left)
            meta["rewrite2"] = "+".join(_q_left)
            if trace is not None:
                trace.append([f"coach_v2:{mode}", f"rewrite2:{meta['rewrite2']}", text[:200]])
            continue
        return _done(text, info, issues, "llm_retry" if attempt else "llm")
    if second:
        return _done(second[0], second[1], second[2], "llm_retry")      # 세 번째로 쓴 것이 확인에서 떨어졌다 — 두 번째로 쓴 것을 쓴다
    if first:
        return _done(first[0], first[1], first[2], "llm_first")      # 다시 쓴 것이 확인에서 떨어졌다 — 처음 쓴 것을 쓴다
    return None, f"miss:{why}"


def _finish_s(text: str, info: dict, issues: list[str], how: str, meta: dict, mode: str) -> tuple[str | None, str]:
    meta.update(info)
    left = list(issues or [])
    if "again" in left and mode == "wrap":
        meta["again_dropped"] = "again"
        return None, "miss:again"
    # (P24-3) 다시 쓴 뒤에도 남은 받는 말의 결함 — 값 매김·남의 속마음 단정·지시문 조각은 받는 말을 떼고 질문만, 두 문장 이상이면 첫 문장만 둔다
    # (P25 A-1·3·5) 코치 자신의 감각·감정·기억 · 답에 없는 어려움 · 부정이 겹친 꼴 · 마흔 어절을 넘는 받는 말도 뗀다. 질문 앞 절로 붙은 받는 말은 그 절을 뗀다.
    _DROP = ("recv_eval", "recv_other", "instr_leak", "recv_self", "recv_invent", "recv_neg")
    if "recv_glued" in left or ("long_sent" in left and not recv_of(text)):
        _cut = unglue(text)
        if _cut:
            text = _cut
            meta["recv_unglue"] = 1
            left = [x for x in left if x not in ("recv_glued", "long_sent", "no_recv")]
    if "long_sent" in left and any(len(x.split()) > SENT_MAX_EOJEOL for x in recv_of(text)) and has_question(text):
        left.append("recv_long40")
    if any(x in left for x in _DROP + ("recv_long40",)) and has_question(text):
        text = drop_recv(text)
        meta["recv_drop"] = "+".join(x for x in left if x in _DROP + ("recv_long40",))
        left = [x for x in left if not x.startswith("recv_") and x not in ("instr_leak", "long_sent")]
    elif "recv_many" in left:
        text = drop_recv(text, keep_first=True)
        meta["recv_cut"] = 1
        left.remove("recv_many")
    rs = recv_of(text)
    meta["recv"] = 1 if rs else 0
    if rs:
        meta["recv_eojeol"] = len(rs[0].split())
        meta["recv_end"] = recv_end_key(rs[0])
    if left:
        meta["left"] = "+".join(left)
    kinds = asked_kinds(text)
    if kinds:
        meta["asks"] = sorted(kinds)
    if mode == "wrap" and ("beyond" in kinds or (meta.get("spread") and _SPREAD_RE.search(_last_question(text)))):
        meta["beyond"] = 1          # (P19-2) 확산에서 리더가 한 일을 물은 마무리 질문도 영역당 팀 밖 횟수에 센다
    _note_two_asks(text, meta)
    return text, how


def _note_two_asks(text: str | None, meta: dict) -> None:
    """(P18) 한 턴 두 물음 — 질문 문장이 둘 이상이거나 한 문장 안에 물음이 둘이면 기록 two_asks(세션 집계에 쓴다. 이것만으로 다시 쓰지는 않는다)."""
    qs = [x.strip() for x in split_sentences(text or "") if x.strip() and is_question(x)]
    if len(qs) > 1 or any(two_asks(q) and not _ALT_RE.search(q) for q in qs):
        meta["two_asks"] = 1


# (2026-12-03 P23-A4) 받는 말의 '값 매기는 말' — 리더의 답이 어떠했는지를 평가하는 문장(p22h 라포: 짧은 답에 '간단명료하게 말씀해 주셔서 좋습니다.').
#   사례 턴의 값 매기는 말(_EVAL_RE)에 더해, 답하는 태도를 꾸미는 말 + 말씀·답 꼴과 '말씀해 주셔서 좋다' 꼴을 본다. 시간을 내 줘서 고맙다는 인사는 아니다.
_RECV_EVAL_RE = re.compile(r"(간단명료|간결|명료|명확|명쾌|솔직|구체적|분명|깔끔|정확|시원|담백)(하게|히|하고|한)?[^.?!]{0,16}(말씀|답|정리|설명|표현)"
                           r"|(말씀|답|정리|설명|대답)[^.?!]{0,8}주셔서\s*(좋|반갑)|(좋은|멋진|훌륭한|인상적인)\s*(답|말씀|정리|대답|표현)")


# (2026-12-09 P24-4 3) 리더의 마음·성과를 단정하는 꼴 — p243 시뮬의 받는 말 세 건('보람이 크셨습니다', '판단이 빠르셨네요', '그 과정이 꽤 세심했을 것 같아요').
#   ① 리더가 한 일의 솜씨에 값을 매기는 서술어(짐작 꼴로 맺어도 값 매김이다) ② 마음·크기를 사실로 맺는 꼴(높임 과거 + 평서 끝, 짐작의 '-겠-' 없음).
#   짐작으로 맺은 공감('부담이 크셨겠습니다', '쉽지 않았을 것 같습니다')과 리더가 한 일을 그대로 받는 말('…하기로 하셨군요')은 걸지 않는다.
_QUAL = r"(?:세심|꼼꼼|신중|침착|차분|단호|과감|현명|노련|능숙|탁월|철저|치밀|기민|민첩|적절|정확|훌륭|대단)"
_FEEL_ADJ = (r"(?:크|많으|적으|깊으|무거우|가벼우|힘드|어려우|답답하|막막하|난감하|부담스러우|조심스러우|급하|불안하|속상하|뿌듯하|든든하|기쁘|편하|아프|괴로우|외로우|서운하|아쉬우)")
_RECV_VERDICT_RE = re.compile(
    _QUAL + r"(?:했|하셨|하시[었겠네군])"
    r"|빠르셨|빠르시[네군]|뛰어나[셨시]|뛰어났|남다르[셨시]|남달랐"
    r"|[가-힣](?:이|가|도|은|는)\s+(?:꽤\s+|많이\s+|참\s+|무척\s+|상당히\s+|정말\s+)?" + _FEEL_ADJ + r"셨(?:습니다|어요|네요|군요|지요|죠)[.!…~]*$")


def recv_verdict(sentence: str | None) -> bool:
    """받는 말이 리더의 마음이나 성과를 단정하는가."""
    return any(_RECV_VERDICT_RE.search(re.sub(r"\s+$", "", x)) for x in split_sentences(sentence or "") if x.strip())


def receive_eval(sentence: str | None) -> bool:
    """받는 말이 리더의 답을 평가하는가(값 매기는 말) — (P24-4 3) 리더의 마음·성과를 단정하는 꼴도 함께 본다."""
    from diag_project.services.output_guard import find_praise
    t = sentence or ""
    return bool(_EVAL_RE.search(t) or _RECV_EVAL_RE.search(t) or find_praise(t) or recv_verdict(t))


def _receive_check_s(sentence: str, persona_name: str | None, leader_texts: list[str]) -> str:
    """받는 말(라포·영역 정의)의 확인 — 'ok' | 'empty' | 'register' | 'leak' | 'jeohui' | 'eval'(P23-A4 값 매기는 말)."""
    from diag_project.services.leak_lexicon import find_leaks
    from diag_project.services.output_guard import find_state_leak
    from diag_project.services.persona_register import register_violations
    if not sentence:
        return "empty"
    if register_violations(persona_name, sentence, scope="all"):
        return "register"
    if find_leaks(sentence, list(leader_texts or []), strict=True) or find_state_leak(sentence):
        return "leak"
    if receive_eval(sentence):
        return "eval"
    if self_sense(sentence, recv=True):
        return "self"      # (P25 A-1) 코치 자신의 감각·감정·기억
    return "jeohui" if "저희" in sentence else "ok"


async def render_receive_s(llm, *, kind: str, history: list[tuple[str, str]], persona_name: str | None, next_q: str | None = None,
                           trace: list | None = None) -> tuple[str | None, str]:
    """(P16-4) Sonnet 이 쓰는 받는 말 — kind 'rapport'(본론 전의 가벼운 대화, 뒤에 고정 질문 next_q 가 붙는다) | 'align'(영역 정의 답).
    (받는 말 | None, 기록 'llm' | 'llm_retry' | 'stub' | 'skip:empty' | 'miss:<사유>'). 모델이 질문을 덧붙였으면 받는 말만 남긴다.
    확인(빈 문장·말투·누설·'저희')에서 떨어지면 사유를 넘겨 한 번 다시 쓰고, 그래도 떨어지면 None(호출자가 종전의 받는 말을 쓴다)."""
    leader_texts = [t for r, t in (history or []) if r == "user"]
    if not leader_texts or not (leader_texts[-1] or "").strip():
        return None, "skip:empty"
    if os.getenv("FM_LLM_STUB"):
        return None, "stub"
    if llm is None:
        return None, "miss:no_llm"
    system = build_system_s(kind, persona_name)
    why, note = "empty", None
    for attempt in (0, 1):
        try:
            out = await llm._generate_with_retry(prompt=build_user_s(kind, case=history, next_q=next_q, note=note), system_instruction=system, max_tokens=120,
                                                 thinking_budget=0, call_type=f"coach_s_{kind}", model=_sonnet_model(), temperature=0.4)
        except Exception as e:  # noqa: BLE001
            logger.warning("coach receive (sonnet) failed: %s", e)
            return None, "miss:error"
        s = receive_only(split_close(out)[0])
        if s and s[-1] not in ".!?…":
            s += "."
        s, _n_il_r, _ = strip_instruction_leak(s)      # (P23-A1) 지시문 조각
        s, _n_frag = drop_fragment_tail(s)      # (P23-3) 맺은 문장 뒤에 붙은 서술어 없는 토막
        s = fit_register(persona_name, s, keep_gunyo=True)      # (P22-A5 → P23-3) 받는 말 자리 — '-군요'는 그대로, '-네요'만 합쇼체로
        if _formal_line(persona_name):
            s = soften_assert(s)                # (P23-3) 단정 꼴 → '-군요' 꼴(표에 있는 끝만)
        why = _receive_check_s(s, persona_name, leader_texts)
        if why == "ok" and _formal_line(persona_name) and recv_assert(s):
            why = "assert"
        if why == "ok":
            return s, ("llm_retry" if attempt else "llm")
        if trace is not None:
            trace.append([f"coach_s:{kind}", why, s[:200]])
        note = RETRY_NOTES.get(why)
    return None, f"miss:{why}"


def spec_ok(ep: dict | None, store: dict | None, chapter: str | None, all_subs: list[str] | None) -> bool:
    """(P16-4) 사례 중간 턴 호출을 슬롯 판정과 동시에 시작해도 되는가 — 판정 결과와 상관없이 이 턴이 중간 턴이 아닐 것이 미리 확실하면 부르지 않는다:
    마무리 질문의 답이 온 턴 · 턴 상한이나 영역 예산으로 닫힐 턴 · 여섯 가지가 이미 다 나온 사례 · 이번 질문이 마지막 질문이라 마무리 턴으로 갈 턴 ·
    아직 사례로 올리지 않은 훑는 사례. 그 밖에는 부른다(판정 결과 중간 턴이 아니면 호출자가 버린다)."""
    from diag_project.services import bei_engine as B
    if not ep or ep.get("wrap_asked") or ep.get("wrap_skip"):
        return False
    promoted = ep.get("kind") == "sweep" and ep.get("promote") == "promoted"
    if ep.get("kind") == "sweep" and not promoted:
        return False
    reason = (B.promoted_done_reason if promoted else B.episode_done_reason)(ep, store, chapter, list(all_subs or []))
    if reason:
        return False
    return not last_question_next(ep, store, chapter, all_subs)
