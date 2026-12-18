"""(2026-12-14 P28-1) 5점 척도(FM_SCALE5=1) 경로의 사례 안 턴·넘어가는 턴 — 본보기 대화를 기준으로 다시 쓴 지시문과 남긴 검사.

배경: 12/12 실세션 검토(받는 말이 앵무새 같다 · 질문이 짧고 직선적이다 · 없다고 하면 대안이 없다). P26-9~P26-15 에서 쌓은 지시 줄과 검사가 원인이었다.
방향: 금지 줄과 검사를 쌓지 않는다. 지시문은 방향과 본보기의 꼴로 짧게 쓰고, 검사는 '유지할 것'에 필요한 것만 남긴다.

  · 받는 방식 셋(가 되짚기+공감 · 나 정리 · 다 짧은 호응)을 모델이 답의 내용을 보고 고른다 — 코드는 차례를 정하지 않는다(앞서 쓴 방식을 입력으로만 준다).
  · 질문은 맥락 한 절을 담아 구체적으로, 길이 제한 없이, 한 가지를. 순서는 상황 → 한 일 → 반응 → 결과 → 그 뒤.
  · 출력은 JSON(ask · way · pick · receive · question) — 리더에게는 receive 와 question 만 나간다.
  · 걸리면 한 번 다시 쓴다. 그래도 받는 말에 남으면 받는 말을 떼지 않고 짧은 호응으로 바꾼다(질문만 나가는 턴을 만들지 않는다).

꺼진 경로(FM_SCALE5 없음)는 이 모듈을 지나지 않는다 — coach_v2.render_s · coach_s1.render_bridge 의 맨 앞에서 5점 척도일 때만 넘어온다.

(2026-12-14 P28-2) 시뮬 p281 판정 반영 — 결함 넷(받는 방식 입력 · 보기 베낌 검사의 대상 · 코치 자신의 감각 검사 · 앞 절이 붙은 질문의 세 단계)과 받는 말 다듬기.
  · 받는 방식 입력: 공감은 '-셨겠습니다·-셨겠어요' 꼴 가운데 리더의 마음·어려움을 말한 문장만 센다(empathy_sents). 건너가는 말·영역 시작 문장은 받는 말로 세지 않는다.
  · 되짚기는 답에서 한 가지만 짧게(한 문장, 열 어절 안팎). 짧은 호응은 한마디만. 받는 말에서 한 말을 질문에서 다시 풀지 않는다. 한 턴에 한 가지, 열린 꼴로.
  · 넘어가는 턴: 짧게 받는 말 + 이음말 한 문장 + 여는 질문. 걸린 토막은 두 번 쓴 것 가운데 깨끗한 쪽을 쓰고, 고정 문장은 사례가 없다는 답이 세 번 이어진 뒤에만.

(2026-12-16 P28-3) 시뮬 p282 판정 반영 — 받는 말 마무리. 검사를 새로 쌓지 않고 지시문·보기·입력으로만.
  · 되짚기 26 가운데 25가 '~군요'로 끝났다 — 보기의 되짚기가 모두 '~군요'였다. 맺는 꼴을 섞은 보기로 바꾸고, 앞 턴의 맺는 꼴을 입력에 함께 준다.
  · 받는 말을 질문 앞 절에 녹인 꼴(receive 가 비고 질문의 앞 절이 방금 답을 받음)도 받은 것으로 친다(recv_in_question).
  · 같은 방식이 세 번 이어졌으면 입력에서 알리고 모델이 다른 방식을 고른다.
  · '그 일이 전부입니다' 뒤에는 들을 것이 없으면 닫을 수 있다(호출자가 can_close 를 준다). 팀원을 높이는 말은 걸지 않는다.

(2026-12-16 P28-4) 시뮬 p283 판정 반영 — 마무리.
  · 받는 말은 한 일을 다시 말하는 것이지 그 일의 크기를 재는 것이 아니다 — 한계·결과·속마음을 재는 문장은 빼고(recv_size) 남는 것이 없으면 짧은 호응.
  · 없다·기억나지 않는다고만 한 답에는 코드가 짧은 호응을 붙인다(P26-14 1 의 규칙 — P28-1 에서 지시문을 새로 쓰며 코드 쪽이 빠져 있었다).
  · '그 뒤'의 답에 이어지는 것이 없으면 모델을 부르지 않고 닫는다(no_follow — P26-14 3 의 규칙, 역시 빠져 있었다). '그 뒤' 다음의 물음은 리더가 이름만 말한
    구체적인 것이 있을 때만(named 로 리더의 말을 옮겨 적게 하고 코드가 확인한다) — 없으면 닫는다. 수준 기준의 차례를 고르게 하던 줄은 없앴다.
  · 어려움이 담긴 답이면 입력에서 알린다(hard_answer) — 고르는 것은 모델이다.
  · 한 문장에 두 물음이면 뒤의 것을 뗀다(trim_second) — 다시 쓰지 않는다.

(2026-12-16 P28-5) 저장된 첫 출력(p283 · p284)에서 잘못 걸린 검사를 바로잡음 — 멀쩡한 문장을 다시 쓰게 하던 것.
  · 받는 말 없음: 앞 절이 '바꾸실 때' · '팀원이 물었을 때' · 쉼표가 든 긴 절이어도, 받는 말을 question 칸에 쓴 것도 받은 것으로 친다(recv_in_question · split_lead).
  · 높임(hon_thing · noun_hon): 리더의 마음이 주어인 말('마음이 쓰이셨겠어요')과 '-이-'로 끝난 풀이말('붙이셨네요')은 걸지 않는다. 깨진 꼴(broken_end): '보셨던 거네요'는 걸지 않는다.
  · 공감은 리더 본인이 느꼈을 어려움만 — 장면을 짐작하는 문장('…였겠네요')은 크기를 재는 말과 같이 뺀다(scene_guess). 어려움 표시는 늘 하는 일을 말한 절을 보지 않는다.
  · '더'는 '그 뒤'를 묻기 전에도 named 가 있을 때만. 조건을 달아 되묻는 질문('…있었다면 …들려주시겠습니까')은 쓰지 않는다(cond_question).

(2026-12-16 P29-1) 12/16 실세션 판정 반영 — 공감이 스무 번 안팎 나갔고 거의 모두 한 꼴이었다. 넘어가는 턴마다 같은 틀의 이음말이 붙었다.
  · 공감(가)은 정말 어려운 상황에만(일이 크게 틀어짐 · 다툼이나 불만을 마주함 · 압박이나 부당한 요구 · 실패). 어려움 표시가 붙은 답에만 쓰고, 한 사례에 한 번,
    영역에 두 번(사람관리 세 번)까지만 표시를 붙인다. 상황을 짚는 부분은 열 어절 안팎, 꼴을 섞는다.
  · 넘어가는 턴은 한 번 걸러 이음말 없이 받는 말 뒤에 바로 여는 질문을 놓는다. 나머지는 앞 이야기의 한 대목을 짚어 건너간다.
  · 물음을 맺고 '아니면'으로 다른 물음이나 청을 잇지 않는다. 방금 없다고 한 질문의 일을 늦게 떠올린 답에는 정해 둔 받는 말을 붙인다(late).

(2026-12-16 P29-4) 시뮬 p293l 판정 반영 — 되짚는 말이 스무 번 넘게 이어지고 이음말이 한 틀이었다. 검사를 쌓지 않고 지시문·보기·입력의 방향으로.
  · 받는 방식은 넷(가 공감 · 나 되짚기 · 다 짧은 호응 · 라 바로 질문). 되짚기는 세 턴에 한 번쯤 — 바로 앞 두 턴 안에 썼으면 입력에서 알린다. 이미 되짚은 말도 입력에 준다.
  · 넘어가는 턴은 방금 답만 받는다. 이음말은 주제가 크게 바뀔 때만, 영역에 두 번까지, 모델이 틀 없이 쓴다(정해 둔 이음말 LINKS 는 없앴다).
  · 팀원이 눈에 띄게 처지거나 힘들어하는 것을 마주한 일에도 어려움 표시를 붙인다(상한은 그대로).
  · 반응은 그 장면의 사람과 일을 넣어 묻는다. 짧은 사례는 리더가 듣고 알아차린 데까지면 그래서 무엇을 했는지를 묻고, 그래도 없으면 한 번 더 묻는다(tail_again).

(2026-12-16 P29-5) 시뮬 p294e 판정 반영.
  · '그럴 수 있습니다'는 사례가 없다거나 기억나지 않는다는 답에만(none_or_forgot). 한 일 없이 없다·못했다만 있는 답은 되짚지 않고 짧은 호응으로 받는다(no_deed_answer).
  · 넘어가는 턴에서 방금 답이 한 일을 담은 긴 답이면 짧은 호응 대신 한 줄로 되짚는다. 이 영역에서 쓴 짧은 호응과 횟수를 입력에 준다(acks_block).
  · 두 번째 꼬리 질문: 주어 없이 이어진 상태를 말한 절('같은 과정을 계속 맡았습니다')은 리더가 한 일로 세지 않고, 낱말로 모르면 칸 판정을 본다. 하지 못했다는 답에도 한 번 더 묻는다.
  · 받는 말에 물음꼴이 섞인 것은 깨진 꼴이다. 물음을 하나로 줄일 때는 지난 일을 묻는 꼴로 맺는다. 보기의 질문은 그 장면의 낱말 없이는 설 수 없게 고쳤다.
(2026-12-18 P30-3) 12/17 실세션 · p302 시뮬에서 남은 것 다섯:
  · 계획·의도로만 답했으면(plan_answer) 입력에 PLAN_BLOCK — 그 가운데 실제로 해 본 것을 지난 일로 묻는다. 꼬리 질문의 답도 계획뿐이면 한 번 더(사례당 둘까지).
  · '…신 것(일·적)이 있습니까'로 맺은 꼬리 질문은 코드가 '…은 무엇이었습니까'로 고쳐 쓴다 — P30-4 에서 뺐다(지시가 잘못이었다).
  · '그럴 수 있습니다'는 여는 질문에 사례가 없다·떠오르지 않는다고 한 답에만 — 이야기하던 일 안의 답(in_story)에는 고르지 않는다.
  · '하나만 더'는 꼬리 질문을 둘 쓴 사례의 하위역량과 앞의 이야기를 되풀이해 답한 하위역량을 고르지 않는다(final_rank 의 tails · retold).
  · 상대의 말·반응만 전한 답(other_only)은 짧은 호응으로 받는다 — 상대의 반응을 리더가 한 일처럼 바꿔 말하지 않는다.

(2026-12-16 P29-6) 물음 둘을 하나로 줄일 때 리더가 한 일을 묻는 쪽을 남긴다(asks_deed). 꼬리 질문은 있었는지를 묻지 않고 무엇을·어떻게로 묻는다 — 이 줄은 P30-4 에서 바뀌었다(아래).
(2026-12-18 P30-4) 되돌림 둘 + 손질 하나:
  · 닫힌 꼴 꼬리 질문을 코드가 고쳐 쓰던 것(P30-3 open_tail)을 뺐다. 있었는지 모르는 일은 '~신 것이 있습니까' 꼴로 묻는 것이 맞다 — 무엇을·어떻게는 리더가 이미 했다고 말한 일을 더 물을 때만(_TAIL_FORM).
    하지 않았다고 한 일을 한 것으로 깔고 묻지 않는다(p303 t26).
  · 두 번째 꼬리 질문(tail_again)은 첫 꼬리 질문의 답에 리더가 한 일에 대한 말이 없을 때(상대의 말·반응만 전한 답)와 계획뿐일 때만. 따로 한 것이 없다·하지 못했다고 한 답(said_undone)이면 묻지 않고 닫는다 — 그 답이 근거다.
  · 처음 쓴 것에서 받는 말만 검사에 걸렸으면 다시 쓰지 않고 받는 말만 짧은 호응으로 바꾼다(render 의 recv_only — 질문은 그대로).
  · 조건을 달아 되묻는 꼴(cond_q)은 방금 답에 없다·하지 않았다는 말이 있을 때만 건다 — '…신 적이 있다면 그때 무엇을 하셨는지'는 지난 일을 묻는 꼴이다."""
from __future__ import annotations

import json
import logging
import re

from diag_project.services import coach_v2 as C
from diag_project.services.output_guard import split_sentences

logger = logging.getLogger(__name__)

ASKS = ("상황", "행동", "반응", "결과", "그 뒤", "더", "닫음")
WAYS = ("가", "나", "다", "라")
EXAMPLE_COPY_RUN = 12      # 이보다 짧은 문장(글자, 띄어쓰기 빼고)은 보기 베낌을 보지 않는다(짧은 호응)
EXAMPLE_COPY_RATIO = 0.8   # 코치 말의 한 문장이 보기의 한 문장과 이만큼 같으면 베낀 것으로 본다

HEAD = "당신은 경험 많은 역량 면접관입니다. 리더와 마주 앉아 말하듯 자연스럽게 말합니다. 조서를 받는 말투가 되지 않게 합니다.\n\n"

RECV_LINES = (
    "[받는 말 — 리더가 바로 앞에 한 답을 받는다. 아래 넷 가운데 그 답에 맞는 것을 고른다. 사람이 마주 앉아 나누는 말처럼 대개는 다)나 라)로 가볍게 받고, 나)는 세 턴에 한 번쯤만 쓴다]\n"
    "가) 공감: 입력에 '이 답에는 어려움이 담겨 있음'이라고 적힌 답에만 쓴다. 정말 어려운 상황을 말한 답이다 — 일이 크게 틀어졌거나, 사람 사이의 다툼이나 불만을 마주했거나, "
    "팀원이 눈에 띄게 처지거나 힘들어하는 것을 마주했거나, 압박이나 부당한 요구를 받았거나, 실패한 일. "
    "일의 순서를 정하거나 말을 꺼낼 방법을 고르는 것 같은 평범한 업무 판단에는 붙이지 않는다. 한 사례에서 한 번만 쓴다. "
    "어려움을 말한 바로 그 답 뒤에만 붙인다 — 지나간 답의 어려움을 뒤늦게 꺼내지 않는다. "
    "그 상황에서 리더가 느꼈을 어려움을 짐작하는 말을 '~셨겠습니다' 꼴로 쓴다. 상황을 짚는 부분은 한 대목만, 열 어절 안팎이다 — 답을 통째로 다시 말한 뒤에 공감을 붙이지 않는다. "
    "공감은 한 문장으로 끝낸다 — 상황과 마음을 두 문장으로 나누거나 공감 뒤에 다른 공감을 잇지 않는다. "
    "꼴을 섞는다: 마음을 먼저 말하고 리더가 한 일을 뒤에 붙이기, 상황을 이름씨로만 가리키고 마음을 말하기. "
    "까닭을 대는 절('~으니', '~라서') 뒤에 마음을 잇는 꼴은 이 영역에서 한 번까지만 쓴다. "
    "짐작하는 것은 리더 본인의 마음뿐이다(당황, 난처함, 무거움 같은 것). 문장은 그 상황에 맞게 새로 쓴다. "
    "팀원이나 상대의 마음, 그 자리의 분위기, 일이 어떻게 흘러갔을지, 리더가 무엇을 했을지를 짐작하는 말은 공감이 아니다 — 어느 방식에서도 쓰지 않는다. "
    "상황은 리더가 말한 그대로 가리킨다 — 누가 무엇을 했는지, 무엇이 먼저였는지를 바꾸지 않고, 리더가 말하지 않은 까닭이나 속뜻을 보태지 않는다. "
    "이 영역에서 이미 쓴 공감 표현은 다시 쓰지 않는다.\n"
    "나) 되짚기: 방금 답에서 처음 나온 것 하나만 골라 코치의 말로 다시 말한다. 한 문장, 열 어절 안팎이다. 리더가 쓴 낱말을 차례로 늘어놓지 않는다 — 들은 사람이 제 말로 짧게 확인하는 말이다. "
    "앞 턴에서 되짚은 내용은 다시 되짚지 않는다. 풀이말은 리더가 한 일이다. "
    "그 일의 크기를 재지 않는다 — 어디까지였는지, 얼마나 작거나 큰지, 얼마나 잘됐는지, 상대가 속으로 어떻게 여겼을지는 말하지 않는다. "
    "맺는 꼴을 섞는다 — '~셨네요' 하나로 굳지 않게 '~하신 거네요', '~셨군요'로도 맺는다.\n"
    "다) 짧은 호응: '네.', '그러셨군요.', '아, 그랬군요.'처럼 한두 어절로만 받고 바로 묻는다. 답의 내용은 옮기지 않는다. 앞에서 쓴 호응과 다른 말로 한다 — 같은 호응은 한 영역에서 세 번을 넘기지 않는다. '네,' 뒤에 답의 내용을 붙이면 그것은 나)다.\n"
    "받는 말에는 묻는 꼴('~던가요', '~나요')을 섞지 않는다.\n"
    "라) 바로 질문: 받는 말을 따로 두지 않는다. receive 를 비우고, 방금 답에 나온 사람이나 물건, 일을 질문 안에서 가리켜('그 ~', '그때', '그 말을 듣고') 말이 이어지게 묻는다. "
    "질문 앞에 답을 다시 풀어 놓지 않는다.\n"
    "- 리더의 문장을 그대로 옮기지 않는다. 리더의 문장 끝에 '~라고 하셨습니다', '~다는 말씀입니다', '~는군요'만 붙인 꼴은 받는 말이 아니다.\n"
    "- 바로 앞 답만 받는다. 두세 턴 전의 답을 다시 받지 않는다. 그 답에 없는 것을 얹지 않는다 — 리더가 말하지 않은 행동이나 자리를 한 것처럼 말하지 않는다. 리더가 하지 않은 말을 '~라고 하셨는데', '~라고 하셨지요' 하고 리더가 한 말처럼 옮기지도 않는다.\n"
    "- 받는 말에서 한 말을 질문에서 다시 풀어 말하지 않는다. 질문은 '그때', '그 자리에서', '그 뒤로'처럼 가리키는 말로 잇고, 새로 궁금한 것만 담는다.\n"
    "- 리더가 없다, 하지 않았다, 하지 못했다, 모르겠다, 기억나지 않는다고만 답했으면 짧은 호응만 쓴다. 그 앞의 답을 끌어와 받지 않는다. "
    "'그럴 수 있습니다'는 여는 질문에 그런 일이 없었다거나 떠오르지 않는다고 한 답에만 쓴다 — 이야기하던 일 안에서 하지 못했다거나 따로 한 것이 없다고 한 답, 리더가 한 일을 말한 답에는 쓰지 않는다. "
    "리더가 하지 않았다고 한 것, 두지 않았다고 한 것, 거기까지였다고 한 것은 받는 말에 옮기지 않는다 — 같은 답에 한 일이 있으면 그 일만 받고, 없으면 짧은 호응만 쓴다.\n"
    "- 방금 답이 팀원이나 상대가 한 말, 보인 반응만 전한 답이면 짧은 호응만 쓴다. 상대의 말이나 반응을 리더가 그렇게 되게 한 일처럼 바꿔 말하지 않는다.\n"
    "- 받는 말은 리더가 한 일이나 겪은 상황을 받는 데서 끝낸다. 그 일이 어떤 뜻이었는지 풀이하거나 잘됐다고 값을 매기는 문장을 덧붙이지 않는다. 리더가 어떤 사람인지 규정하지 않는다.\n"
    "- 코치 자신의 감각이나 감정(들린다, 남는다, 느껴진다)을 말하지 않는다.\n"
    "- 무엇을 들었고 무엇이 남았는지, 리더의 일이 어느 정도에 이르렀는지를 말하지 않는다.\n\n"
)

Q_LINES = (
    "[질문]\n"
    "- 한 턴에 한 가지만 묻는다. 두 가지가 떠오르면 아래 순서에서 앞선 것 하나만 묻고 나머지는 다음 턴으로 미룬다. 한 문장 안에 물음 둘을 '-고', '-며'로 잇지 않는다. "
    "묻는 말(어떤, 어떻게, 무엇, 무슨)은 질문에 한 번만 나온다 — 상대의 반응을 물었으면 거기서 맺고, 그다음에 리더가 한 일은 덧붙이지 않는다. "
    "'어떻게 ~하고 어떤 ~를 ~했는지', '어떻게 ~하고 어떻게 ~했는지'처럼 풀이말 둘을 한 문장에 묶은 것도 물음 둘이다 — 하나만 남긴다. "
    "물음을 한 번 맺은 뒤 '아니면'으로 다른 물음이나 들려 달라는 청을 잇지 않는다.\n"
    "- 무엇이 궁금한지 드러나게 구체적으로 묻는다. 짧게 줄이려 하지 않는다. 다만 받는 말에서 이미 말한 내용은 질문에서 되풀이하지 않고 가리키는 말로 잇는다.\n"
    "- 리더가 이미 했다고 말한 일을 더 물을 때는 열린 꼴로 묻는다 — 어떻게, 무엇을, 어떤, 누가로 묻거나 들려 달라고 청한다. "
    "있었는지 아직 듣지 못한 일은 '~신 것이 있습니까', '~신 적이 있습니까' 꼴로 있었는지부터 묻는다 — 그런 일을 '무엇을 ~셨습니까', '언제였습니까' 하고 이미 한 것으로 깔고 묻지 않는다.\n"
    "- 묻는 순서: 상황 → 리더가 직접 한 일(한 말) → 상대의 반응 → 결과 → 그 뒤. 이미 들은 것은 건너뛴다. "
    "'그 뒤'(그 일이 지금은 어떻게 이어지고 있는지)는 결과까지 들은 다음에, 이 일에서 한 번만 묻는다. "
    "'그 뒤'를 물을 때는 리더가 이 일에서 만들거나 바꾸거나 정한 것을 리더의 말로 짚어 그것으로 묻는다 — '경험'이나 '일'이라고 뭉뚱그리지 않고, 이 영역에서 앞서 쓴 '그 뒤' 질문과 다르게 시작한다.\n"
    "- 상대의 반응을 물을 때는 그 장면에 있던 사람과 그 사람이 보거나 들은 것을 넣어 묻는다 — 누가 무엇을 보고, 또는 듣고 뭐라고 했는지. "
    "'어떤 반응을 보였는지'라고 뭉뚱그려 묻는 꼴은 이 영역에서 두 번을 넘기지 않는다.\n"
    "- 실제로 한 일만 묻는다. '또 생긴다면', '그랬다면 어떻게 하시겠습니까' 같은 가정으로 묻지 않는다. 다음 번이 궁금하면 그 뒤에 실제로 있었던 일을 청한다.\n"
    "- 한 일과 있었던 일만 묻는다. 그 일을 리더가 어떻게 여기는지, 무엇 덕분이라고 풀이하는지, 앞의 일과 뒤의 일이 무슨 관계인지는 묻지 않는다.\n"
    "- 리더가 말하지 않은 일을 있었던 것으로 깔고 묻지 않는다. 이미 답한 것, 없다고 한 것을 다시 묻지 않는다. 이 일에서 앞서 한 질문을 되풀이하지 않는다. "
    "리더가 하지 않았다거나 혼자만 했다고 한 것을 '~한 일이 있었다면' 하고 조건을 달아 되묻지도 않는다. "
    "묻기 전에 대화를 처음부터 훑는다 — 여는 답에 이미 상대의 반응이나 결과가 들어 있으면 그것은 들은 것이다. 기억나지 않는다고 한 장면은 말을 바꿔서도 다시 묻지 않는다. "
    "그 장면 대신 리더가 꺼내지 않은 다른 사람이나 다른 때로 옮겨 묻지도 않는다.\n"
    "- [수준 기준]은 무엇을 더 들어야 하는지 가늠하는 데만 쓴다. 거기 적힌 낱말을 받는 말에도 질문에도 옮겨 쓰지 않는다. 필요한 것은 위 순서 안에서 묻는다 — "
    "한 일을 물을 때 그것을 어떻게 정했는지를, '그 뒤'를 물을 때 팀원들이 지금 실제로 어떻게 하고 있는지를.\n"
    "- 팀 밖(다른 부서)의 일은 리더가 먼저 말했을 때만 묻는다.\n"
)

# (P28-5 3) '그 뒤'를 묻기 전에도 '더'는 리더가 이름만 말한 것이 있을 때만
MORE_LINE = ("- ask 를 '더'로 하는 것은 리더의 답에 이름만 나오고 내용은 듣지 못한 구체적인 것이 있을 때뿐이다 — named 에 리더의 답에서 그것이 나온 대목을 그대로 서너 어절 옮긴다. "
             "리더가 없다, 하지 않았다, 알리지 않았다고 한 것과 이미 말한 것은 여기에 들지 않는다. 그런 것이 없으면 위 순서에서 아직 듣지 못한 것을 묻는다.\n")
MID_CLOSE_LINE = "- 상황, 한 일, 반응, 결과, 그 뒤를 모두 들었으면 ask 를 '닫음'으로 하고 receive 와 question 을 비운다.\n"
# (P29-4 6) 리더가 한 일이 묻기·듣기·알아차리기까지뿐이면 아직 한 일을 듣지 못한 것이다 — 상대의 반응이 아니라 그래서 무엇을 했는지를 묻는다
_TAIL_HEARD = ("리더가 한 일이 묻고, 듣고, 알아차린 데까지뿐이면 아직 한 일을 듣지 못한 것이다 — 상대의 반응이 아니라 그래서 리더가 무엇을 했는지를 묻는다.")
# (P29-6 2) 꼬리 질문은 있었는지를 묻지 않게 했었다 → (2026-12-18 P30-4 1) 되돌림: 있었는지 모르는 일은 있었는지를 묻는 것이 맞다.
#   무엇을·어떻게로 물으면 하지 않은 일을 한 것으로 깔게 된다(p303 t26 · p296e t25)
_TAIL_FORM = (" 리더가 했다고 말한 일을 더 물을 때는 무엇을, 어떻게로 묻는다. 했는지 아직 듣지 못한 일은 '~신 것이 있습니까' 꼴로 있었는지를 묻는다 — "
              "리더가 하지 않았다고 한 일, 했다고 말하지 않은 일을 한 것으로 깔고 묻지 않는다.")
TAIL_LINE = ("- 이 일에서는 질문을 한 번만 할 수 있다. 여는 답에 리더가 직접 한 일(한 말)이 없으면 그것을 묻고, 있으면 '그 뒤'를 묻는다. " + _TAIL_HEARD + _TAIL_FORM + "\n")
TAIL_EXEC_LINE = ("- 이 일에서는 질문을 한 번만 할 수 있다. 여는 답에 리더가 직접 한 일(한 말)이 없으면 그것을 묻고, 있으면 그 일이 끝내 어떻게 마무리됐는지를 묻는다. " + _TAIL_HEARD + _TAIL_FORM + "\n")
TAIL_LAST_LINE = ("- 이 일의 마지막 질문이다. 지금까지의 답에 리더가 직접 한 일이 아직 나오지 않았다. 그 상황을 듣거나 알아차린 다음 리더가 무엇을 했는지(무슨 말을 했는지) 하나만 묻는다. "
                  "앞 질문을 되풀이하지 않고, 방금 답에 나온 사람이나 일에서 이어 묻는다." + _TAIL_FORM + "\n")
WRAP_LINE = ("- 이 일의 마지막 질문이다. '그 뒤'를 아직 묻지 않았으니 그것을 묻는다. "
             "리더의 답에 이미 '그 뒤'가 들어 있으면 ask 를 '닫음'으로 하고 receive 와 question 을 비운다.\n")
# (P28-4 2) '그 뒤'를 물은 다음 — 닫는 것이 먼저다. 리더가 이름만 말한 구체적인 것이 있을 때만 그것 하나를 묻는다(named — 코드가 리더의 말인지 확인한다)
THEN_DONE_LINE = ("- '그 뒤'는 이 일에서 이미 물었다. 이제 이 일은 닫는 것이 먼저다 — ask 를 '닫음'으로 하고 receive 와 question 을 비운다. 남은 질문을 채우려고 묻지 않는다.\n"
                  "- 다만 리더의 답에 이름만 나오고 내용은 듣지 못한 구체적인 것(어떻게 했는지 말하지 않은 행동, 누구인지만 나온 사람, 어떻게 됐는지 말하지 않은 결과)이 있으면 "
                  "ask 를 '더'로 하고 그것 하나만 묻는다. named 에는 리더의 답에서 그것이 나온 대목을 그대로 서너 어절 옮긴다. "
                  "리더가 없다, 하지 않았다, 확인하지 못했다, 기억나지 않는다고 한 것과 이미 말한 것은 여기에 들지 않는다.\n")
PRIOR_LINE = ("- 리더가 앞에서 들려준 일을 다시 꺼냈거나, 그 일이 전부라고 했다. 그대로 받아들이고, [앞에서 이미 들은 같은 일]에 나온 그 일에서 아직 듣지 못한 것 하나를 묻는다. "
              "거기서 답한 것은 다시 묻지 않는다. 리더가 말하지 않은 사람이나 부서, 일을 있었다면 하고 조건으로 달아 묻지 않는다.\n")
PRIOR_CLOSE_LINE = "- 그 일에서 더 들을 것이 없으면 억지로 묻지 않는다 — ask 를 '닫음'으로 하고 receive 와 question 을 비운다.\n"
TAIL_ONE_LINE = "- 이 일에서는 질문을 한 번만 할 수 있다." + _TAIL_FORM + "\n"      # 앞의 일을 다시 꺼낸 자리 — 무엇을 물을지는 PRIOR_LINE 이 정한다
# (P28-3 7) 팀원을 높이는 말('두 분이 해내셨군요')은 허용한다 — 종전 줄(C.S5_HON_LINE)은 팀원에게도 붙이지 말라고 했다
HON_LINE = ("- 리더가 한 일은 높여 말한다('-시-'). 팀원이나 상대가 한 일은 높여도 되고 높이지 않아도 된다. 방식이나 기준, 표 같은 사물이 주어인 말에는 붙이지 않는다.\n")

OUT_LINES = (
    "\n[출력] JSON 하나만 쓴다. 다른 말을 붙이지 않는다.\n"
    '{"ask": "상황 | 행동 | 반응 | 결과 | 그 뒤 | 더 | 닫음 가운데 이번에 묻는 것", "way": "가 | 나 | 다 | 라", "named": "ask 가 더일 때만 — 리더의 말에서 옮긴 대목", "receive": "받는 말", "question": "질문"}\n'
    "- receive 와 question 은 리더에게 그대로 나가는 말이다. 기호나 번호, 괄호를 넣지 않는다. 물음표는 question 에 하나만 쓴다. receive 는 라)일 때만 빈 문자열로 둔다.\n"
    "- 다 쓴 다음 question 을 한 번 더 읽는다. 리더가 답할 것이 하나여야 한다. 물음 둘이 이어져 있으면 리더가 한 일을 묻는 것만 남기고, 둘 다 아니면 앞의 것만 남긴다.\n"
)

# 보기 — 본보기 대화(교육 운영)·시뮬 프로필·실제 발화와 겹치지 않는 분야로 지었다(CLAUDE.md: 보기는 그대로 베낀다). 여덟 가지 서로 다른 상황.
#   보기의 받는 말·질문 문장이 그대로 나오면 한 번 다시 쓴다(example_copy).
#   (P28-2) 되짚기는 한 가지만 짧게 · 공감은 리더의 마음에 대한 짐작(두 상황) · 질문은 가리키는 말로 잇고 한 가지를 열린 꼴로.
#   (P29-4) 되짚기는 여덟 가운데 둘이고 맺는 꼴이 다르다. 짧은 호응 둘, 받는 말 없이 바로 묻는 것 둘. 반응은 그 장면의 사람과 일로 묻는다.
_EX_FORMAL = (
    ("야간 조에서 두 명이 빠진 주에 출고 물량까지 몰렸습니다. 낮 조에서 한 명을 돌리자고 했더니 낮 조 반장이 크게 반대했습니다.",
     "가", "반장의 반대 앞에서 꽤 난처하셨겠습니다.",
     "낮 조 반장이 그렇게 버티는데 출고 물량은 누구 손으로 채우셨습니까?"),
    ("발주 실수가 잦아서 품목마다 확인할 것을 적은 목록을 만들었고, 매장 직원 세 명이 마감 때 그 목록을 채우게 했습니다.",
     "나", "마감 일과에 확인하는 순서를 넣으신 거네요.",
     "품목마다 확인할 것은 어떻게 추리셨습니까?"),
    ("분실물을 찾으러 오는 분이 많아서 보관함을 층마다 하나씩 따로 놓았습니다.",
     "라", "",
     "그 보관함을 처음 본 경비 직원들은 뭐라고 했습니까?"),
    ("정비 일지를 석 달쯤 그렇게 썼더니 같은 고장으로 설비가 멈추는 일이 절반으로 줄었습니다.",
     "다", "아, 그랬군요.",
     "그 일지를 정비 반에서는 요즘 어떻게 쓰고 있습니까?"),
    ("배달 나간 봉투가 자꾸 젖어서 온다는 말을 듣고, 나가기 전에 제가 봉투를 하나하나 만져 보고 내보냈습니다.",
     "다", "그러셨군요.",
     "젖은 봉투를 받던 단골들은 그다음 배달을 받고 무슨 말을 했습니까?"),
    ("오래 거래한 곳에서 다음 달부터 계약을 끊겠다는 통보가 와서 그날 바로 찾아갔습니다.",
     "가", "마음이 꽤 무거우셨겠습니다. 그런데도 그날로 찾아가셨네요.",
     "계약을 끊겠다던 그 거래처에는 어떤 조건을 들고 가셨습니까?"),
    ("주방 막내가 제 말투가 무서워서 아침마다 가게 앞을 서성인다는 얘기를 건너서 들었습니다.",
     "라", "",
     "가게 앞을 서성이던 주방 막내를 다음 날 아침에는 어떻게 맞으셨습니까?"),
    ("창고 열쇠를 누가 쥐고 있는지 아무도 몰라서, 벽에 고리를 달고 가져가는 사람이 이름표를 걸게 했습니다.",
     "나", "열쇠를 찾아다니지 않아도 되게 하셨군요.",
     "이름표를 거는 것을 자꾸 잊는 사람에게는 어떻게 하셨습니까?"),
)
_EX_POLITE = (
    ("야간 조에서 두 명이 빠진 주에 출고 물량까지 몰렸습니다. 낮 조에서 한 명을 돌리자고 했더니 낮 조 반장이 크게 반대했습니다.",
     "가", "반장의 반대 앞에서 꽤 난처하셨겠어요.",
     "낮 조 반장이 그렇게 버티는데 출고 물량은 누구 손으로 채우셨어요?"),
    ("발주 실수가 잦아서 품목마다 확인할 것을 적은 목록을 만들었고, 매장 직원 세 명이 마감 때 그 목록을 채우게 했습니다.",
     "나", "마감 일과에 확인하는 순서를 넣으신 거네요.",
     "품목마다 확인할 것은 어떻게 추리셨어요?"),
    ("분실물을 찾으러 오는 분이 많아서 보관함을 층마다 하나씩 따로 놓았습니다.",
     "라", "",
     "그 보관함을 처음 본 경비 직원들은 뭐라고 했어요?"),
    ("정비 일지를 석 달쯤 그렇게 썼더니 같은 고장으로 설비가 멈추는 일이 절반으로 줄었습니다.",
     "다", "아, 그랬군요.",
     "그 일지를 정비 반에서는 요즘 어떻게 쓰고 있어요?"),
    ("배달 나간 봉투가 자꾸 젖어서 온다는 말을 듣고, 나가기 전에 제가 봉투를 하나하나 만져 보고 내보냈습니다.",
     "다", "그러셨군요.",
     "젖은 봉투를 받던 단골들은 그다음 배달을 받고 무슨 말을 했어요?"),
    ("오래 거래한 곳에서 다음 달부터 계약을 끊겠다는 통보가 와서 그날 바로 찾아갔습니다.",
     "가", "마음이 꽤 무거우셨겠어요. 그런데도 그날로 찾아가셨네요.",
     "계약을 끊겠다던 그 거래처에는 어떤 조건을 들고 가셨어요?"),
    ("주방 막내가 제 말투가 무서워서 아침마다 가게 앞을 서성인다는 얘기를 건너서 들었습니다.",
     "라", "",
     "가게 앞을 서성이던 주방 막내를 다음 날 아침에는 어떻게 맞으셨어요?"),
    ("창고 열쇠를 누가 쥐고 있는지 아무도 몰라서, 벽에 고리를 달고 가져가는 사람이 이름표를 걸게 했습니다.",
     "나", "열쇠를 찾아다니지 않아도 되게 하셨군요.",
     "이름표를 거는 것을 자꾸 잊는 사람에게는 어떻게 하셨어요?"),
)


def _formal(persona_name: str | None) -> bool:
    return C._formal_line(C.formal_alias(persona_name))


def examples(persona_name: str | None) -> tuple:
    return _EX_FORMAL if _formal(persona_name) else _EX_POLITE


def example_block(persona_name: str | None) -> str:
    rows = "\n".join(f"리더: {a}\n코치({w if r else w + ', 바로 질문'}): {f'{r} {q}'.strip()}\n" for a, w, r, q in examples(persona_name))
    return "\n[보기 — 꼴만 본다. 서로 다른 여덟 가지 상황이다. 보기의 낱말과 문장을 그대로 가져다 쓰지 않는다]\n" + rows


def example_sentences() -> list[str]:
    """보기의 받는 말·질문 문장 — 베낌 검사의 대상. (P28-2) 넘어가는 턴 보기의 건너가는 말(이음말)은 넣지 않는다:
    p281 에서 "이어서 다른 장면을 하나 여쭙겠습니다." 같은 흔한 틀이 일곱 번 걸려 넘어가는 턴 11 가운데 8턴을 다시 썼다."""
    out: list[str] = []
    for rows in (_EX_FORMAL, _EX_POLITE):
        for row in rows:
            for part in row[2:]:
                out += [x.strip() for x in split_sentences(part) if x.strip()]
    for rows in (_BR_EX_FORMAL, _BR_EX_POLITE):
        for row in rows:
            out += [x.strip() for x in split_sentences(row[2]) if x.strip()]      # 받는 말(closing)만
    return out


def _squash(t: str | None) -> str:
    return re.sub(r"[^가-힣0-9A-Za-z]", "", t or "")


def example_copy(text: str | None, leader_texts: list[str] | None = None) -> bool:
    """코치의 말이 보기 문장을 그대로 옮겼는가 — 코치 말의 한 문장이 보기의 한 문장과 거의 같다(글자 기준 EXAMPLE_COPY_RATIO 이상).
    짧은 호응('그럴 수 있습니다' 류)은 세지 않는다. 건너가는 말(이음말)은 대상이 아니다 — 보기의 받는 말·질문 문장이 통째로 나갔을 때만 건다."""
    from difflib import SequenceMatcher
    exs = [e for e in (_squash(x) for x in example_sentences()) if len(e) >= EXAMPLE_COPY_RUN]
    for sent in split_sentences((text or "").replace("\n", " ")):
        t = _squash(sent)
        if len(t) < EXAMPLE_COPY_RUN:
            continue
        if any(SequenceMatcher(None, t, e, autojunk=False).ratio() >= EXAMPLE_COPY_RATIO for e in exs):
            return True
    return False


def register_lines(persona_name: str | None) -> str:
    from diag_project.services.persona_register import register_hint
    extra = ("질문과 공감하는 말은 합쇼체로 맺는다. 되짚는 말은 '-셨네요', '-신 거네요', '-군요'로 맺어도 된다. " if _formal(persona_name) else "")
    return f"\n[말투] {register_hint(C.formal_alias(persona_name))} {extra}리더를 부를 때는 '리더님'이라고만 한다.\n"


def _voiced(lines: str, persona_name: str | None) -> str:
    """지시문 안의 보기 꼴을 코치 말투에 맞춘다 — 해요체 코치에게 합쇼체 꼴('~셨겠습니다')을 보여 주면 그대로 쓴다."""
    if _formal(persona_name):
        return lines
    return lines.replace("'~셨겠습니다'", "'~셨겠어요'").replace("'그럴 수 있습니다'", "'그럴 수 있어요'").replace(
        "'~라고 하셨습니다', '~다는 말씀입니다'", "'~라고 하셨어요', '~다는 말씀이네요'").replace(
        "'~신 것이 있습니까'", "'~신 것이 있으세요'").replace("'~신 적이 있습니까'", "'~신 적이 있으세요'").replace(
        "'무엇을 ~셨습니까', '언제였습니까'", "'무엇을 ~셨어요', '언제였어요'").replace("'그랬다면 어떻게 하시겠습니까'", "'그랬다면 어떻게 하시겠어요'")


def build_system(mode: str, persona_name: str | None, *, sub_name: str | None, can_close: bool, single_tail: bool, prior: bool,
                 then_asked: bool, tail_last: bool = False) -> str:
    """사례 중간 턴(mid) · 마지막 질문(wrap)의 지시문. 짧은 사례의 꼬리 질문(single_tail)은 질문이 한 번뿐이다.
    tail_last — (P29-4 6) 꼬리 질문의 답에도 리더가 한 일이 없어 한 번만 더 묻는 턴."""
    q = Q_LINES
    prior = bool(prior) and mode == "mid"
    if mode == "mid" and single_tail:
        q += TAIL_ONE_LINE if prior else TAIL_LAST_LINE if tail_last else (TAIL_EXEC_LINE if C.s5_type(sub_name) == "exec" else TAIL_LINE)
    elif then_asked:
        q += THEN_DONE_LINE
    elif mode == "wrap":
        q += WRAP_LINE
    else:
        q += ("" if prior else MORE_LINE) + (MID_CLOSE_LINE if can_close else "")
    if prior:
        q += PRIOR_LINE + (PRIOR_CLOSE_LINE if can_close else "")
    return HEAD + _voiced(RECV_LINES, persona_name) + _voiced(q, persona_name) + HON_LINE + register_lines(persona_name) + example_block(persona_name) + OUT_LINES


# ── 앞서 쓴 받는 방식 — 입력용 기록 ──────────────────────────────────────────────────────────────────────────
# (P28-2) p281: '-겠습니다'로 끝나는 문장("네, 알겠습니다."·"…여쭙겠습니다.")을 모두 공감 꼴로 세어, 입력 54건 모두에 넘김말이 '이미 쓴 공감 표현'으로 들어갔고
#   사례의 첫 턴 17건에 '바로 앞 턴이 가'라고 들어갔다. 공감은 '-셨겠습니다·-셨겠어요' 꼴 가운데 리더의 마음·어려움을 말한 문장만 센다.
_EMP_END_RE = re.compile(r"셨겠(?:습니다|어요|네요|군요|지요|죠)[.!…~]*$")
_EMP_FEEL_RE = re.compile(
    r"당황|당혹|난처|난감|곤란|부담|버거|벅차|힘드|힘들|고단|고되|지치|쉽지\s*않|어려우|어렵|만만치|무거우|무겁|막막|답답|속상|속이\s*타|애가\s*타|애타"
    r"|진땀|조마조마|초조|불안|걱정|고민|긴장|조심스러|망설|마음|아찔|철렁|허탈|아쉬|억울|서운|섭섭|미안|착잡|안타까|편치\s*않|불편|급하|다급|조급"
    r"|쫓기|괴로|심란|신경|두려|떨리|한숨|속을\s*끓|속앓이|애를\s*먹|애먹|곤혹|민망|머쓱|부대끼")
# 받는 말이 아닌 문장 — 건너가는 말·사례 없음 단계의 안내·영역 시작과 마무리의 말
_NOT_RECV_RE = re.compile(r"잘\s*들었|여쭙|여쭤|넘어가(?:겠|\s*보겠|\s*볼게)|듣겠습니다|들을게요|청해\s*듣|들어가\s*(?:보겠|볼게)|짚어\s*?(?:보겠|볼게)"
                          r"|최근\s*일이\s*아니어도|영역|부터\s*갑니다")
SHORT_ACK_EOJEOL = 5      # 받는 말이 한 문장에 이 어절 수 이하면 짧은 호응(다)으로 센다


def empathy_sents(sents: list[str] | None) -> list[str]:
    """공감 문장 — '-셨겠습니다·-셨겠어요' 꼴이고 리더의 마음·어려움을 말한 것. 사실을 넘겨짚은 말('…가셨겠습니다')과 '알겠습니다'·'여쭙겠습니다'는 아니다."""
    return [x.strip() for x in (sents or []) if x and _EMP_END_RE.search(x.strip()) and _EMP_FEEL_RE.search(x)]


def receive_sents(coach_turn: str | None) -> list[str]:
    """코치 턴에서 리더의 답을 받은 문장들 — 첫 질문 앞의 평서문 가운데 건너가는 말·안내 문장을 뺀 것. 영역 시작 턴(정의·목록이 든 여러 줄)은 받는 말이 없다."""
    t = (coach_turn or "").strip()
    if not t or "\n" in t or not C.has_question(t):
        return []
    return [x.strip() for x in C.recv_of(t) if x.strip() and (x.strip() in LATE_RECV.values() or not _NOT_RECV_RE.search(x))]      # (P29-5) 늦은 답의 고정 받는 말에 든 '여쭤'는 건너가는 말이 아니다


# (P28-3 1) 받는 말을 질문의 앞 절에 녹인 꼴 — '보관함을 층마다 따로 놓으셨을 때, …' · '직접 찾아가셨다니, …'. 앞 절이 리더를 높인 풀이말로 끝나고 뒤에 물음이 온다
#   (P28-5 1) 쉼표가 든 긴 절 · '바꾸실 때' · 팀원이나 상대가 주어인 절('팀원이 물었을 때')도 본다 — p284 에서 멀쩡한 질문 셋을 다시 썼다
_MELT_TAIL = r"(?:뒤(?:에|로)?|후(?:에)?|다음(?:에)?|날(?:에)?|자리(?:에서)?)"
_MELT_RE = re.compile(r"^(?P<front>[^?.!]{4,110}?(?:셨(?:을\s*때(?:는|도)?|는데(?:도)?|다니|다가|더니)|실\s*때(?:는|도)?|신\s*" + _MELT_TAIL + r"))[,，]?\s+\S")
_MELT_OTHER_RE = re.compile(r"^(?P<front>[^?.!]{4,110}?(?:[았었였했됐갔왔났졌렸켰]을\s*때(?:는|도)?|[했었았였]다니|[가-힣]\s*때(?:는|도)?[,，]|[가-힣]\s+" + _MELT_TAIL + r"[,，]))[,，]?\s+\S")
_ONE_STOP = set("그이저때것수일분명네두세한다더안못및등건개번")


def _touches(front: str, answer: str | None) -> int:
    """앞 절과 리더의 답에 함께 든 내용 낱말의 수 — 두 글자 이상 덩이와, 조사를 뗀 한 글자 이름씨('조')."""
    one = lambda t: {w for w in (re.sub(r"(?:으로|에게|에서|[은는이가을를의에로와과도만씩])$", "", re.sub(r"[^가-힣]", "", x)) for x in (t or "").split())      # noqa: E731
                     if len(w) == 1 and w not in _ONE_STOP}
    return len(C._chunks(front) & C._chunks(answer or "")) + len(one(front) & one(answer))


def melt_front(question: str | None) -> str:
    """질문의 앞 절에 녹인 받는 말 — 없으면 빈 문자열(글로만 본다. 방금 답을 받았는지는 recv_in_question)."""
    q = (question or "").strip()
    m = _MELT_RE.match(q) or _MELT_OTHER_RE.match(q)
    f = m.group("front").strip() if m else ""
    return f if (len(f.split()) >= 3 or (f.endswith("다니") and len(f.split()) >= 2)) else ""


_POINT_RE = re.compile(r"(?:^|\s)(?:그(?:때|날|뒤|분|걸|것|게|렇게|래서|런)?|거기|이후로?)(?=[\s가-힣,，])")


def carries_on(question: str | None, last_answer: str | None) -> bool:
    """(P29-4 2) 받는 말 없이 바로 묻는 질문이 방금 답에서 이어지는가 — 앞 절이 답을 받았거나, 가리키는 말이 있거나, 답의 내용 낱말이 들어 있다."""
    if C.none_only(last_answer) or not (question or "").strip():
        return False
    return recv_in_question(question, last_answer) or bool(_POINT_RE.search(question or "")) or _touches(question or "", last_answer) >= 1


def recv_in_question(question: str | None, last_answer: str | None) -> bool:
    """질문의 앞 절이 리더의 바로 앞 답을 받았는가 — 앞 절에 그 답의 내용 낱말이 하나라도 있다. 없다·모르겠다뿐인 답에는 해당하지 않는다."""
    f = melt_front(question)
    if not f or C.none_only(last_answer):
        return False
    return _touches(f, last_answer) >= (1 if _MELT_RE.match((question or "").strip()) else 2)      # 리더를 높이지 않은 절은 겹친 낱말이 둘은 있어야 받은 것이다


def split_lead(recv: str, question: str) -> tuple[str, str]:
    """(P28-5 1) 모델이 받는 말을 question 칸의 앞 문장으로 쓴 것 — receive 가 비었을 때만 받는 말 자리로 옮긴다."""
    if (recv or "").strip():
        return recv, question
    sents = [x.strip() for x in split_sentences((question or "").replace("\n", " ")) if x.strip()]
    k = next((i for i, x in enumerate(sents) if C.is_question(x)), 0)
    return (" ".join(sents[:k]), " ".join(sents[k:])) if k else (recv, question)


def _first_question(coach_turn: str | None) -> str:
    return next((x.strip() for x in split_sentences((coach_turn or "").replace("\n", " ")) if x.strip() and C.is_question(x)), "")


# 짧은 호응 — 답의 내용을 옮기지 않은 한마디. 짧아도 리더가 한 일을 다시 말한 것('일정부터 짜셨네요')은 되짚기다(P29-4)
_SHORT_ACK_RE = re.compile(r"^(?:네|예|아|음)?[,，.]?\s*(?:(?:그러셨|그랬|그렇|그러시|그런\s*(?:일|얘기|이야기|말|사정|마음)[이가을를]?|그럴\s*수|그\s*정도|이해[했됐]|알겠|잘\s*알겠|말씀\s*감사|감사)[가-힣\s]{0,10})?[.!~…]*$")


def way_of(coach_turn: str | None) -> str | None:
    """앞서 나간 코치 턴의 받는 방식 — 공감 문장이 있으면 가, 짧은 호응 한마디면 다, 받는 말 없이 질문으로 이은 턴은 라, 그 밖은 나.
    여러 줄 턴(영역 시작·마무리)과 건너가는 말뿐인 턴은 None(입력·보고용 — 글로 본 실제 기록)."""
    recv = receive_sents(coach_turn)
    if not recv:
        t = (coach_turn or "").strip()
        return "라" if (t and "\n" not in t and not C.recv_of(t) and _first_question(t)) else None
    if empathy_sents(recv):
        return "가"
    return "다" if (len(recv) == 1 and len(recv[0].split()) <= SHORT_ACK_EOJEOL and _SHORT_ACK_RE.match(recv[0])) else "나"


_RECV_END = (("군요", r"군요[.!…~]*$"), ("거네요", r"거네요[.!…~]*$"), ("네요", r"네요[.!…~]*$"), ("셨겠", r"셨겠(?:습니다|어요)[.!…~]*$"))


def recv_end(coach_turn: str | None) -> str | None:
    """받는 말이 맺은 꼴 — 군요 · 거네요 · 네요 · 셨겠 · 바로(받는 말 없이 질문) · 그 밖. 받는 말이 없으면 None(입력·보고용)."""
    recv = receive_sents(coach_turn)
    if not recv:
        return "바로" if way_of(coach_turn) else None
    return next((k for k, rx in _RECV_END if re.search(rx, recv[-1])), "그 밖")


WAY_RUN = 3      # 같은 방식이 이만큼 이어졌으면 이번에는 다른 방식을 고르라고 입력에서 알린다
RESTATE_GAP = 2      # (P29-4 2) 바로 앞 이만큼의 턴 안에 되짚기가 있었으면 이번에는 되짚지 않는다(세 턴에 한 번쯤)
_END_LABEL = {"군요": "~군요", "거네요": "~거네요", "네요": "~네요", "셨겠": "~셨겠"}


def ack_core(t: str | None) -> str:
    """짧은 호응의 알맹이 — '네, 그러셨군요'와 '아, 그러셨군요'는 같은 호응이다."""
    return re.sub(r"^(?:네|예|아|음)(?=[,，\s])[,，]?\s*", "", (t or "").strip()).rstrip(".!~… ")


def acks_used(coach_said: list[str] | None) -> dict[str, int]:
    out: dict[str, int] = {}
    for t in coach_said or []:
        if way_of(t) == "다":
            k = ack_core(receive_sents(t)[0])
            out[k] = out.get(k, 0) + 1
    return out


ACK_MAX = 3      # (P29-5 3) 같은 짧은 호응은 한 영역에서 이만큼까지 — 검사하지 않고 입력에서 알린다


def acks_block(coach_said: list[str] | None) -> str:
    used = acks_used(coach_said)
    if not used:
        return ""
    over = [k for k, n in used.items() if n >= ACK_MAX]
    return ("[이 영역에서 이미 쓴 짧은 호응] " + ", ".join(f"{k}({n}번)" for k, n in used.items()) + "\n"
            + (f"- {', '.join(over)}: 더 쓰지 않는다. 다른 말로 받는다.\n" if over else ""))


def ways_block(coach_said: list[str] | None, *, crossing: bool = False) -> str:
    """입력 — 이 영역에서 앞서 쓴 받는 방식(오래된 것부터 최근 다섯, 맨 끝이 바로 앞 턴) · 이번에 되짚기를 쓸 자리인가 · 이미 되짚은 말 · 이미 쓴 공감 표현.
    고르는 것은 모델이다. crossing — 넘어가는 턴(받는 말을 늘 쓴다 — 라가 없다)."""
    said = [(way_of(t), t) for t in (coach_said or [])]
    rows = [(w, recv_end(t) if w in ("가", "나") else None) for w, t in said if w][-5:]
    used = [x for _, t in said for x in empathy_sents(receive_sents(t))][-4:]
    again = [" ".join(receive_sents(t)) for w, t in said if w == "나"][-3:]
    if not rows:
        return ""
    out = "[이 영역에서 앞서 쓴 받는 방식 — 오래된 것부터, 맨 끝이 바로 앞 턴] " + ", ".join(f"{w}({_END_LABEL[e]})" if e in _END_LABEL else w for w, e in rows) + "\n"
    ways = [w for w, _ in rows]
    if crossing:      # (P29-5 3) 닫는 답을 무엇으로 받을지는 앞에서 쓴 방식이 아니라 그 답의 내용으로 정한다
        out += "- 이번은 한 이야기를 닫는 자리다. 방금 답에 리더가 한 일이 길게 담겼으면 나)로 한 줄 되짚고, 한 일이 없거나 짧은 답이면 다)로 받는다.\n"
    elif "나" in ways[-RESTATE_GAP:]:
        out += "- 되짚기를 쓴 지 얼마 되지 않았다. 이번에는 나)를 쓰지 않고 다)나 라)로 받는다.\n"
    else:
        last_end = next((e for w, e in reversed(rows) if w == "나"), None)
        out += "- 이번 답에 새로 나온 일이 있으면 나)를 써도 되는 자리다." + (f" 앞의 되짚기가 '{_END_LABEL[last_end]}'로 끝났으니 다른 꼴로 맺는다." if last_end in _END_LABEL else "") + "\n"
        if len(ways) >= WAY_RUN and len(set(ways[-WAY_RUN:])) == 1:
            out += f"- {ways[-1]})가 세 번 이어졌다. 이번에는 다른 방식으로 받는다 — 없다, 기억나지 않는다고만 한 답이면 짧은 호응 그대로 쓴다.\n"
    if again:
        out += "[이 영역에서 이미 되짚은 말 — 같은 내용을 다시 되짚지 않는다]\n" + "".join(f"- {g}\n" for g in again)
    out += acks_block(coach_said)
    return out + ("[이 영역에서 이미 쓴 공감 표현 — 다시 쓰지 않는다]\n" + "".join(f"- {g}\n" for g in used) if used else "") + "\n"


_THEN_Q_RE = re.compile(r"뒤로|이후로|지금|요즘")


def thens_block(coach_said: list[str] | None) -> str:
    """입력 — 이 영역에서 이미 쓴 '그 뒤' 질문(같은 앞 절로 시작하지 않게). (P28-4 5) p283: '그 경험을 하고 난 뒤로'가 네 번 나갔다."""
    used = [q for q in (_first_question(t) for t in (coach_said or []) if "\n" not in (t or "").strip()) if _THEN_Q_RE.search(q)][-4:]
    return ("[이 영역에서 이미 쓴 '그 뒤' 질문 — 같은 앞 절로 시작하지 않는다]\n" + "".join(f"- {g}\n" for g in used) + "\n") if used else ""


_REACT_Q_RE = re.compile(r"반응")


def reacts_block(coach_said: list[str] | None) -> str:
    """(P29-4 5) 입력 — 이 영역에서 '반응'이라는 말로 물은 질문. 다음에 반응을 물을 때 그 장면의 사람과 일로 묻게 한다."""
    used = [q for q in (_first_question(t) for t in (coach_said or []) if "\n" not in (t or "").strip()) if _REACT_Q_RE.search(q)][-4:]
    return ("[이 영역에서 이미 쓴 반응 질문 — 같은 꼴로 다시 묻지 않는다. 반응을 묻는다면 그 장면의 사람이 무엇을 보거나 듣고 뭐라고 했는지로 묻는다]\n"
            + "".join(f"- {g}\n" for g in used) + "\n") if used else ""


# (P28-4 3) 어려움이 담긴 답인가 — 입력에 알린다. (2026-12-16 P29-1 C-9) 기준을 좁혔다: 일이 크게 틀어짐 · 사람 사이의 다툼이나 불만을 마주함 · 압박이나 부당한 요구 · 실패.
#   12/16 실세션에서 '고민'·'부담'·'부족' 같은 낱말에도 표시가 붙어 평범한 업무 판단에 공감이 나갔다. 종전 낱말(coach_v2._HARD_SAID_RE)은 여기서 쓰지 않는다.
_HARD_REAL_RE = re.compile(
    r"틀어졌|틀어져|틀어진|무산|폐강|취소[됐되]|엎어졌|어그러|손해|적자|(?:일정|약속|기한|납기|마감)[을를은]?\s*(?:못\s*(?:지|맞)|지키지\s*못|맞추지\s*못|넘겼)"
    r"|반대(?!로|편|쪽|말)|반발|불만|불평|항의|민원|다퉜|다투|다툰|다툼|언성|부딪|(?<![가-힣])화[가를]\s|거칠|맞서|맞섰|대립|갈등|충돌|마찰|거절|거부|틀렸다|싫다|못\s*하겠|받아들이지\s*(?:않|못)|따졌|따지"
    r"|압박|압력|재촉|독촉|부당|무리한\s*(?:요구|요청|일정|지시)|질책|혼났|지적(?:을|받)|끊겠|통보"
    r"|실패|좌절|(?:크게|한참|훨씬)\s*못\s*미|미치지\s*못|미달|절반도|퇴사|나가겠|그만두겠|그만둔"
    r"|힘들었|버거웠|막막했|당황(?:했|스러)|난감했|억울|속상|곤혹"
    # (P29-4 4) 팀원이 눈에 띄게 처지거나 힘들어하는 것을 마주한 일
    r"|힘들어\s*(?:하|했|한|보)|힘들다고|버거워\s*(?:하|했|보)|(?<![가-힣])처(?:져|진|졌|지는|지고)|축\s*처|지쳐|지친|지쳤|기운이?\s*(?:없|빠)|풀이?\s*죽|의기소침|주눅|침울|울먹|눈물|표정이?\s*(?:어두|굳)|말수가\s*줄")
EMPATHY_MAX = 2      # 한 영역에서 공감이 이만큼 나갔으면 더 알리지 않는다
EMPATHY_MAX_BY = {"people_management": 3}      # 하위역량이 아홉인 긴 영역
HARD_BLOCK = ("[이 답에는 어려움이 담겨 있음] 이번에는 가)를 쓸 수 있다 — 그 대목을 짧게 가리키고, 그때 리더 본인이 느꼈을 어려움을 짐작하는 말을 한다. "
              "다만 읽어 보니 리더가 정말 힘들었을 대목이 아니면 다른 방식으로 받는다.\n\n")
PLAIN_BLOCK = "[이번 답은 가)를 쓰는 자리가 아니다] 나)나 다)로 받는다.\n\n"


# (P28-5 2) 어려움이 아닌 대목 — 늘 하는 일을 말한 절('부딪히는 일이 생기면' · '밀릴 때마다'), 때·빠르기를 꾸미는 말('급하게'), 맡은 자리의 이름(부담당)
_HARD_NOISE_RE = re.compile(r"[^.?!,，]*?(?:(?:생기|일어나|나오|나타나|있으)면|있을\s*때(?:는|면|마다|에는)?|[가-힣]+\s*때마다)|급하게|급히|갑자기|갑작스럽게|부담당")


def hard_answer(answer: str | None) -> bool:
    """리더의 방금 답에 어려운 상황이 담겼는가(낱말 기준) — 없다고 한 문장('차질이 생긴 것은 없었습니다')은 보지 않는다."""
    t = " ".join(x for x in C._answer_sents(answer) if not _lackish(x) and not _NO_TROUBLE_RE.search(x))
    t = _HARD_NOISE_RE.sub(" ", t).strip()
    return bool(t) and bool(_HARD_REAL_RE.search(t))


_NO_TROUBLE_RE = re.compile(r"(?:차질|문제|불만|갈등|다툼|누락|오류|지연|어려움)[^.?!]{0,12}없")


def hard_hint(answer: str | None, coach_said: list[str] | None, *, chapter: str | None = None, case: list[tuple[str, str]] | None = None) -> bool:
    """어려움 표시를 붙일 턴인가 — 바로 앞 턴이 공감이었거나, 이 사례에서 이미 썼거나(한 사례에 한 번), 이 영역에서 상한까지 썼으면 붙이지 않는다."""
    ways = [w for w in (way_of(t) for t in (coach_said or [])) if w]
    in_case = any(way_of(t) == "가" for r, t in (case or [])[1:] if r == "model")      # 사례를 연 턴의 공감은 앞 사례의 마지막 답을 받은 것이다
    return hard_answer(answer) and not (ways and ways[-1] == "가") and not in_case and ways.count("가") < EMPATHY_MAX_BY.get(chapter or "", EMPATHY_MAX)


# ── (P28-4 1·6) 받는 말 다듬기 — 모델을 다시 부르지 않는다 ───────────────────────────────────────────────────────────
#   그 일의 한계·범위를 긋거나, 결과를 재거나, 상대의 속을 넘겨짚는 문장(p283: 조직 t12·t13·t17·t18, 일 t11, 사람 t12·t18·t25)
_SIZE_RE = re.compile(r"그치지\s*않|전부(?:였|이었|네|군|이네|이군|입|인)|까지(?:가|였|이었|네요|군요|이네|이군|인\s*거)|몫(?:을|이)|(?:^|[\s,])아직\s|혼자[^.?!]{0,14}(?:계신|계시|있으신)"
                      r"|한\s*번(?:뿐|\s*(?:쓰신|하신|해\s*보신|있으셨))|(?:모양|셈)(?:이네|이군|입니다|이에요|이었)|기대와|생각보다|예상(?:과|보다)"
                      r"|(?:자리|방식|일|경우|순간|시간|과정|계기|기회)(?:이|였|이었)(?:네요|군요|습니다|어요)[.!~…]*$|(?:자리|일|방식|기회|계기)(?:입니다|예요|이에요)[.!~…]*$")
_SIZE_EVAL_RE = re.compile(r"제\s*(?:역할|몫)|역할을\s*(?:했|하셨|해\s*냈)|잘\s*(?:마무리|풀[렸린]|끝[났난]|됐|되었|넘[겼긴])|차질\s*없|효과|덕분|드러[났난]|큰\s*도움|성과가|빛을")


def scene_guess(sentence: str | None) -> bool:
    """(P28-5 2) 장면이나 다른 사람을 짐작하는 문장인가 — '…였겠네요' · '…했겠습니다'처럼 높임 없이 지난 일을 짐작해 맺은 꼴(리더의 마음을 짐작한 '-셨겠-'은 아니다)."""
    m = re.search(r"([가-힣])겠(?:네요|군요|습니다|어요|지요|죠)[.!~…]*$", (sentence or "").strip())
    return bool(m) and m.group(1) != "셨" and (ord(m.group(1)) - 0xAC00) % 28 == 20


def recv_size(sentence: str | None, last_answer: str | None = None) -> bool:
    """받는 말이 리더가 한 일의 크기를 쟀는가 — 한계·범위를 긋는 말, 결과를 재는 말, 넘겨짚는 말."""
    return scene_guess(sentence) or bool(_SIZE_RE.search((sentence or "").strip())) or bool(_SIZE_EVAL_RE.search(sentence or ""))


LACK_ACKS = {"formal": ("네, 알겠습니다.", "그럴 수 있습니다.", "네, 잘 알겠습니다."), "polite": ("네, 알겠어요.", "그럴 수 있어요.", "네, 잘 알겠어요.")}
SHORT_ACKS = {"formal": ("네, 그러셨군요.", "네, 이해했습니다.", "아, 그랬군요.", "네, 그런 일이 있었군요.", "그러셨군요.", "네."),
              "polite": ("네, 그러셨군요.", "네, 이해했어요.", "아, 그랬군요.", "네, 그런 일이 있었네요.", "그러셨군요.", "네.")}
ACK_GAP = 4      # (P29-4) 짧은 호응이 잦아졌다 — 같은 한마디는 이만큼의 턴을 띄우고 다시 쓸 수 있다
_BARE_ACK_RE = re.compile(r"^(?:네|예|아|음)?[,，]?\s*(?:그러셨|그랬|그렇|그런\s*일이\s*있|그렇게\s*(?:하셨|된)|이해[했됐]|알겠|잘\s*알겠)[가-힣\s]{0,6}[.!~…]*$")


_CAN_BE_RE = re.compile(r"^(?:네|예|아)?[,，]?\s*그럴\s*수(?:도)?\s*있")
_FORGOT_RE = re.compile(C._S5_NO_RECALL + r"|떠오르[^.?!]{0,8}(?:않|없)|모르겠|글쎄|(?:기억|생각)[^.?!]{0,10}(?:없|않|안\s*나)")
_NO_CASE_RE = re.compile(r"(?:(?:그런|그럴|그러한|이런|비슷한)\s*(?:[가-힣]+\s*)?(?:것|게|건|일|적|경우|경험|사례)|(?:적|경험|사례)|(?:딱히|특별히|따로)\s*(?:떠오르는\s*)?(?:일|건|것))(?:은|이|도|는)?[^.?!]{0,8}없")


def none_or_forgot(answer: str | None) -> bool:
    """(P29-5 1) 그런 일이 없었다거나 기억나지 않는다고만 한 답인가 — '그럴 수 있습니다'는 이 답에만 붙는다."""
    sents = C._answer_sents(answer)
    return no_follow(answer) and any(_FORGOT_RE.search(x) or _NO_CASE_RE.search(x) for x in sents)


def in_story(leader_texts: list[str] | None) -> bool:
    """(P30-3 3) 방금 답이 이야기하던 일 안에서 한 답인가 — 이 일에서 앞서 리더가 무엇이든 들려준 답(없다고만 한 답이 아닌 것)이 있다."""
    return any(not C.none_only(t) for t in (leader_texts or [])[:-1])


def ack_for(persona_name: str | None, coach_said: list[str] | None, *, lack: bool, before: str | None = None, answer: str | None = None,
            in_case: bool = False) -> str:
    """정해 둔 짧은 호응 가운데 이 영역에서 가장 오래 쓰지 않은 것 — lack: 없다는 답을 받는 말 · 그 밖: 한 일이나 있었던 일을 받는 말.
    answer — (P29-5 1) 리더의 방금 답. 사례가 없다거나 기억나지 않는다는 답이 아니면 '그럴 수 있습니다'는 고르지 않는다.
    in_case — (P30-3 3) 이야기하던 일 안의 답. '바꾸지 못했다 · 따로 한 일은 기억나지 않는다'는 답에도 '그럴 수 있습니다'는 고르지 않는다(p296e t26 · p302 Jessica t27)."""
    rows = (LACK_ACKS if lack else SHORT_ACKS)["formal" if _formal(persona_name) else "polite"]
    if in_case or not none_or_forgot(answer):
        rows = tuple(a for a in rows if not _CAN_BE_RE.search(a))
    if not lack and other_only(answer):      # (P30-3 5) 상대의 말·반응만 전한 답 — 리더가 한 일을 받는 꼴('그러셨군요')은 고르지 않는다
        rows = tuple(a for a in rows if "그러셨" not in a) or rows
    if not lack and plan_answer(answer):      # (P30-4 3) 하려는 것만 말한 답 — 지난 일을 받는 꼴('그러셨군요 · 그랬군요 · 그런 일이 있었군요')은 고르지 않는다(p303 t33)
        rows = tuple(a for a in rows if not re.search(r"그러셨|그랬|있었", a)) or rows
    if "잘" in (before or ""):
        rows = tuple(a for a in rows if "잘" not in a)
    said = [(t or "").strip() for t in (coach_said or [])]
    last = {a: max((i for i, t in enumerate(said) if t.startswith(a)), default=-1) for a in rows}
    n_used = acks_used(coach_said)
    return min(rows, key=lambda a: (n_used.get(ack_core(a), 0) >= ACK_MAX, last[a], rows.index(a)))


def no_deed_answer(answer: str | None) -> bool:
    """(P29-5 6) 없다·하지 않았다·하지 못했다는 말이 들어 있고 리더가 한 일은 없는 답인가 — 되짚을 것이 없으니 짧은 호응으로 받는다."""
    return any(_lackish(x) for x in C._answer_sents(answer)) and not own_deeds(answer)      # 팀원이 '몰랐다고 했다'는 말은 리더가 하지 못한 일이 아니다


def other_only(answer: str | None) -> bool:
    """(P30-3 5) 상대의 말·반응만 전한 답인가 — 문장마다 팀원이나 상대가 주어이고(또는 그 사람의 말을 이어 옮긴 것이고) 리더가 한 일은 없다.
    리더가 묻거나 들은 것으로 맺은 문장, 없다·못했다는 문장이 있으면 아니다(그 답은 종전 규칙이 받는다)."""
    sents = C._answer_sents(answer)
    if not sents or own_deeds(answer):
        return False
    other = False
    for x in sents:
        if _LEADER_SUBJ_RE.search(x) or _lackish(x) or _LEADER_HEARD_END_RE.search(x) or _NOD_RE.search(x):
            return False
        if not (_OTHER_SUBJ_RE.search(x) or (other and _QUOTE_RE.search(x))):
            return False
        other = True
    return True


def fit_receive(recv: str, *, last_answer: str | None, persona_name: str | None, coach_said: list[str] | None, meta: dict, before: str | None = None,
                in_case: bool = False) -> str:
    """모델이 쓴 받는 말을 다듬는다 — ① 없다고만 한 답이면 정해 둔 짧은 호응 ② 크기를 재는 문장은 빼고, 남는 것이 없으면 짧은 호응 ③ 바로 앞 몇 턴에서 쓴 짧은 호응이면 다른 것으로.
    (P29-5) ④ 한 일 없이 없다·못했다만 있는 답이면 공감 문장 말고는 짧은 호응으로 ⑤ '그럴 수 있습니다'는 사례가 없다·기억나지 않는다는 답에만.
    (P30-3) ⑥ in_case — 이야기하던 일 안의 답이면 '그럴 수 있습니다'를 쓰지 않는다 ⑦ 상대의 말·반응만 전한 답이면 공감 문장 말고는 짧은 호응으로."""
    _ack = lambda lack: ack_for(persona_name, coach_said, lack=lack, before=before, answer=last_answer, in_case=in_case)      # noqa: E731
    if no_follow(last_answer):
        meta["lack_ack"] = 1
        return _ack(True)
    sents = [x.strip() for x in split_sentences((recv or "").replace("\n", " ")) if x.strip()]
    if not sents:
        return recv
    emp = set(empathy_sents(sents))
    if emp and len(sents) > 1:      # (P30-1 11) 공감은 한 문장 — 처음 나온 공감 문장만 남긴다(12/18 실세션 갈등 턴: 공감이 두 문장이었다)
        meta["emp_cut"] = " ".join(x for x in sents if x != next(y for y in sents if y in emp))[:120]
        sents = [next(y for y in sents if y in emp)]
    _undone, _other = no_deed_answer(last_answer), other_only(last_answer)
    if (_undone or _other) and any(x not in emp and not _SHORT_ACK_RE.match(x) for x in sents):
        meta["undone_cut" if _undone else "other_cut"] = " ".join(x for x in sents if x not in emp)[:120]
        return " ".join(x for x in sents if x in emp) or _ack(False)
    if any(_CAN_BE_RE.search(x) for x in sents):      # no_follow 가 아닌 답 — 있었던 일을 말했다
        meta["canbe_swap"] = 1
        sents = [x for x in sents if not _CAN_BE_RE.search(x)] or [_ack(False)]
    kept = [x for x in sents if x in emp or not recv_size(x, last_answer)]
    if len(kept) < len(sents):
        meta["size_cut"] = " ".join(x for x in sents if x not in kept)[:120]
        if not kept:
            return _ack(False)
    if len(kept) == 1 and _BARE_ACK_RE.match(kept[0]) and any((t or "").strip().startswith(kept[0]) for t in (coach_said or [])[-ACK_GAP:]):
        meta["ack_turn"] = 1
        return _ack(False)
    return " ".join(kept)


# ── (P28-4 2) 닫기 — '그 뒤'에 이어지는 것이 없다는 답 ───────────────────────────────────────────────────────────────
_NO_FOLLOW_RE = re.compile(r"(?:것은|건|것도|게)\s*아닙니다|(?:데|거기|여기|그때)까지(?:였|입니다|예요)|거기서\s*끝|(?:정해\s*둔|정해\s*놓은|이어\s*가는)[^.?!]{0,16}아닙니다")
_NO_CHECK_RE = re.compile(r"(?:확인|알아보|살펴보)[가-힣\s]{0,6}못\s*했")
# 팀원이나 상대가 '몰랐다고 · 없다고 했다'는 말은 리더에게 이어지는 것이 없다는 답이 아니다(p283 사람 t25: 팀원의 반응)
_SAID_BY_OTHER_RE = re.compile(r"(?:다고|라고|냐고|자고)\s*(?:[가-힣]+\s+)?(?:했|말했|하였|답했|하더|합니다|말합니다)")


def _lackish(x: str) -> bool:
    """리더의 한 문장이 없다 · 그때뿐이다 · 거기까지였다 · 기억나지 않는다 · 확인하지 못했다는 문장인가(한 일을 말한 절이 함께 있으면 아니다)."""
    if _SAID_BY_OTHER_RE.search(x):
        return False
    return C.lack_sent(x) or bool(_NO_FOLLOW_RE.search(x)) or (bool(_NO_CHECK_RE.search(x)) and not C.deed_clause(x))


# ── (P29-4 6) 리더가 한 일이 묻기·듣기·알아차리기까지뿐인가 — 짧은 사례의 꼬리 질문을 고르고, 한 번 더 물을지 정하는 데 쓴다 ──────────────────
_SS = "".join(chr(0xAC00 + i) for i in range(20, 11172, 28))      # 받침이 ㅆ 인 글자 — 지난 일의 풀이말
_PRED_RE = re.compile(r"([가-힣]*[" + _SS + r"])(?=습니다|어요|지요|고|는데|지만|으며|더니|다가|[.,，])|([가-힣]+)(?=합니다|해요|하고\s*있)")
_HEARD_VERB_RE = re.compile(r"(?:물었|물어\s*봤|물어봤|여쭸|여쭤봤|들었|들어\s*줬|들어\s*봤|알았|알아챘|알아차렸|눈치챘|느꼈|봤|보였|살폈|살펴봤|지켜봤|확인했|파악했|깨달았|생각했|걱정했|있었|없었|같았|이었|(?<![붙줄높직모먹속녹숙쌓섞덮들벌])였|됐|되었|들렸|나왔|몰랐)$")
_TALK_OPEN_RE = re.compile(r"(?:말|안부|인사)(?:을|를)?\s*(?:건넸|걸었)")      # 말을 건 데까지 — 무엇을 했는지는 아직 없다
_OTHER_SUBJ_RE = re.compile(r"(?:팀원|직원|동료|본인|그\s*친구|그분|담당자|강사|상대|두\s*사람|두\s*분|한\s*(?:명|분|사람))(?:들|\s*(?:한|두|세|네)\s*(?:명|분|사람))?(?:은|는|이|가|도|께서)(?=\s)")


_OTHER_TOPIC_RE = re.compile(_OTHER_SUBJ_RE.pattern.replace("(?:은|는|이|가|도|께서)", "(?:은|는|도|께서)"))      # (P30-4 2) 상대를 화제로 세운 꼴만('팀원은')
_ASKED_THEN_RE = re.compile(r"(?:물어|물었|들어|들었|여쭤|여쭸|얘기해|이야기해|만나)\s*(?:보니|봤더니|보았더니|더니|보니까)")
_LET_RE = re.compile(r"게\s*(?:했|하였|하고(?=[\s,，])|해\s*(?:줬|주었|뒀))")
# (P29-5 4) 주어 없이는 누구의 일인지 모르는 말 — 하던 일이 그대로 이어진 것('연말까지 같은 과정을 계속 맡았습니다'). '제가·저는'이 있을 때만 리더가 한 일로 본다
_STAY_VERB_RE = re.compile(r"(?:맡았|맡고\s*있|지냈|일했|다녔|근무했|남았|버텼|계속했|쉬었|이어\s*갔|이어졌|끝났|넘어갔|나아졌|좋아졌|줄었|늘었)$")
_ONCE_RE = re.compile(r"(\S+)\s+(?:일|적|경험)이\s*(?:있습니다|있어요|있었)")      # '…에게 맡긴 일이 있습니다' — 한 일을 말한 여는 답의 꼴
_ONCE_HEARD_RE = re.compile(r"(?:물은|물어본|들은|들어본|[^가-힣]본|^본|된|느낀|생긴|있던|있었던|부딪힌|틀어진|겪은|난|보인|그런|이런|비슷한)$")
_QUOTE_RE = re.compile(r"(?:다고|라고|냐고|자고)(?:도|만|는)?\s*(?:말|답|대답|얘기|이야기)?\s*(?:했|하였|합니다)")
_NOD_RE = re.compile(r"(?:알겠|기억하겠|두겠|그러겠)다고(?:도|만|는)?\s*(?:말|답|대답)?\s*(?:했|하였)")      # 알겠다고 한 것은 들은 데까지다
_NOT_DONE_RE = re.compile(r"(?:지(?:는|도|를)?\s*(?:않|못)|못\s*)[가-힣]*(?:았|했|었)(?:습니다|어요|고|는데|지만|으며)?[.\s]*$")      # 하지 못했다 · 하지 않았다로 맺은 절
_LEADER_SUBJ_RE = re.compile(r"(?<![가-힣])(?:제가|저는|저도|저\s*혼자|제\s*손으로|직접)(?=\s)")
# (P30-3 5) 묻거나 듣거나 살핀 것으로 맺은 문장 — 주어가 없어도 리더가 한 것이다('그 팀원이 처져 보여서 따로 불러 물어봤습니다')
_LEADER_HEARD_END_RE = re.compile(r"(?:물었|물어\s*봤|물어봤|여쭸|여쭤봤|들었|들어\s*줬|들어\s*봤|살폈|살펴봤|지켜봤|확인했|파악했)(?:습니다|어요|지요)?[.\s]*$")


# (P30-3 1) '맡겨 봤습니다 · 바꿔 봤습니다' — 해 본 일이다(본 것이 아니다). '표를 봤습니다 · 물어봤습니다 · 살펴봤습니다'는 종전대로 보고 들은 것
_TRIED_RE = re.compile(r"([가-힣]+?)\s*봤(?:습니다|어요|지요|고|는데|지만|으며|더니|다가)?[.,，\s]*$")
_TRIED_NOT_RE = re.compile(r"(?:물어|들어|살펴|지켜|여쭤|알아|찾아|돌아|둘러|바라|쳐다|들여다|내다|훑어|읽어|만나|먼저)$")


def _tried(part: str) -> bool:
    m = _TRIED_RE.search((part or "").strip())
    if not m:
        return False
    w = m.group(1)
    k = ord(w[-1]) - 0xAC00      # 앞말이 '-아/-어'로 이어진 꼴만('맡겨 · 해 · 바꿔 · 써') — '-다고 봤습니다 · 중요하게 봤습니다'는 본 것이다
    return k % 28 == 0 and (k // 28) % 21 in (0, 1, 4, 6, 9, 10, 14) and w[-1] not in "가나다와서" and not _TRIED_NOT_RE.search(w)


def own_deeds(answer: str | None) -> list[str]:
    """리더가 묻고 듣고 알아차린 것을 넘어 한 일을 말한 절들 — 상대가 주어인 절과 없다는 문장은 뺀다(낱말 기준)."""
    out, other, asked = [], False, False      # asked — 앞 문장이 물어보니 들은 말이었는가('물어보니 …다고 했습니다. …도 …다고 했습니다') · other — 앞 문장이 상대를 주어로 한 말이었는가('그 팀원은 …했습니다. …라고도 했습니다')
    for sent in C._answer_sents(answer):
        other = False if _LEADER_SUBJ_RE.search(sent) else (True if _OTHER_SUBJ_RE.search(sent) else other)
        if _lackish(sent):
            continue
        asked = not _LEADER_SUBJ_RE.search(sent) and asked
        told = bool(_ASKED_THEN_RE.search(sent)) or (asked and "다고" in sent)      # '들어 보니 …다고 했습니다' · '물었더니 …라고 했습니다' — 상대가 한 말이다
        asked = asked or told
        for part in re.split(r"[,，]\s*|(?<=[고며])(?<![다라냐자]고)\s+(?=[가-힣])|(?<=는데)\s+|(?<=지만)\s+", sent):
            if _LET_RE.search(part):      # 상대에게 무엇을 하게 한 것은 리더가 한 일이다
                out.append(part.strip())
                continue
            if _NOT_DONE_RE.search(C._S5_KEPT_RE.sub(" ", part)):
                continue
            if _NOD_RE.search(part) or ((told or other) and _QUOTE_RE.search(part) and not _LEADER_SUBJ_RE.search(part)):
                continue
            if _OTHER_SUBJ_RE.search(part) and not re.search(r"(?:제가|저는|저도|제\s)", part):
                continue
            if (m1 := _ONCE_RE.search(part)):
                if not _ONCE_HEARD_RE.search(m1.group(1)):
                    out.append(part.strip())
                continue
            if not _LEADER_SUBJ_RE.search(part) and _STAY_VERB_RE.search(re.sub(r"(?:습니다|어요|고|는데|지만|으며)?[.\s]*$", "", part.strip())):
                continue
            w = [m.group(1) or (m.group(2) + "합") for m in _PRED_RE.finditer(part.strip() + ".")]
            if w and w[-1] == "있" and not re.search(r"고\s*있", part):      # '규칙이 있습니다'는 한 일이 아니다('풀고 있습니다'는 한 일이다)
                continue
            if w and (not _HEARD_VERB_RE.search(w[-1]) or _tried(part)) and not _TALK_OPEN_RE.search(part):
                out.append(part.strip())
    return out


def heard_only(answer: str | None) -> bool:
    """있었던 일을 말했는데 리더가 한 일은 묻기·듣기·알아차리기까지뿐인가 — 없다는 답은 아니다."""
    return bool(C._answer_sents(answer)) and not no_follow(answer) and not own_deeds(answer)


def tail_again(slots: dict | None, answers: list[str] | None) -> bool:
    """짧은 사례에서 꼬리 질문을 한 번 더 할 것인가.
    (2026-12-18 P30-4 2) 첫 꼬리 질문의 답이 상대의 말·반응만 전하고 리더가 한 일에 대해서는 아무 말이 없을 때만 묻는다 — 두 답 어디에도 리더가 한 일을 말한 절이 없고,
    하지 않았다는 말도 없을 때다. 칸 판정이 한 일을 비워 두었으면 낱말이 잡았어도 한 일이 없는 것이다.
    리더가 따로 한 것이 없다 · 하지 못했다 · 바꾸지 못했다고 분명히 말했으면 묻지 않고 닫는다 — 그 답이 근거다(P29-5 4 의 '하지 못했다는 답에도 한 번 더'를 거뒀다).
    기억나지 않는다는 답, 사례가 없다는 답에도 묻지 않는다. 칸 판정이 한 일을 잡았고 그 인용이 묻기·듣기가 아니면 들은 것으로 본다.
    (P30-3 1) 여는 답도 꼬리 질문의 답도 계획·의도뿐이면 실제로 해 본 것을 한 번 더 묻는다 — 이것은 그대로다."""
    last = (answers or [""])[-1]
    if not (last or "").strip() or _FORGOT_RE.search(last) or (no_follow(last) and not _UNDONE_RE.search(last)) or said_undone(last):
        return False      # 상대가 못 한 것을 전한 답('그 직원은 끝내 … 못했습니다')은 리더가 하지 못했다는 말이 아니다 — 아래로 내려간다
    if plan_answer(last) and not done_deeds(answers):
        return True      # 칸 판정이 계획을 한 일로 적었어도
    act = (slots or {}).get("action") or {}
    if act.get("status") == "filled" and not heard_only(act.get("quote")):
        return False
    if act.get("status") == "empty":
        return True
    return all(not own_deeds(a) for a in (answers or []))


def said_undone(answer: str | None) -> bool:
    """(P30-4 2) 리더가 따로 한 것이 없다 · 하지 못했다 · 바꾸지 못했다고 분명히 말한 문장이 있는가.
    상대가 한 말로 옮긴 것('못 했다고 했습니다')과 상대를 화제로 세운 문장('그 팀원은 끝내 … 못했습니다')은 아니다.
    '그 팀원이 맡은 일을 바꾸지는 못했습니다'의 '팀원이'는 안긴 절의 주어다 — 리더가 못 한 것이다(p296e t25 · p302 t26)."""
    for x in C._answer_sents(answer):
        hits = list(_UNDONE_RE.finditer(x)) + list(_APART_NOT_RE.finditer(x)) + [m for m in _APART_NONE_RE.finditer(x) if (ord(m.group(1)[-1]) - 0xAC00) % 28 == 4]
        for m in hits:
            if re.match(r"[가-힣]{0,4}(?:다고|라고|다는|다며)", x[m.end():]):
                continue
            if _OTHER_TOPIC_RE.search(x[: m.start()]) and not _LEADER_SUBJ_RE.search(x):
                continue
            return True
    return False


# '따로 · 딱히'를 앞세운 꼴만 더 본다 — '따로 손본 것이 없습니다 · 따로 챙기지 않았습니다'. 그 말 없이 '-ㄴ 것이 없다 · -지 않았다'까지 넓히면
#   '차질이 생긴 것은 없었습니다 · 말이 끊기지 않았습니다'(일이 잘된 것)가 잡힌다(저장된 답 425개로 확인)
_APART_NONE_RE = re.compile(r"(?:따로|딱히|별도로|달리)\s+(?:[가-힣]+\s+){0,2}?([가-힣]+)\s*(?:것|게|건|일)(?:은|이|도)?\s*없")      # 앞말이 '-ㄴ'으로 꾸미는 꼴만
_APART_NOT_RE = re.compile(r"(?:따로|딱히|별도로|달리)\s+[가-힣]+(?:\s+[가-힣]+)?지(?:는|도)?\s*않았")


_UNDONE_RE = re.compile(r"못\s*(?:했|해)|(?:한|해\s*본|해\s*준|손\s*쓴|한\s*일)\s*(?:것|게|건|일)?(?:은|이|도)?\s*(?:따로\s*|딱히\s*)?없|(?:하지|않)\s*않았|안\s*했")


_THEN_LAST_RE = re.compile(r"(?:뒤로|이후로|지금|요즘|그\s*뒤)[^?]*|(?:팀|일)에서[^?]*이어(?:졌|지)")
_NOT_THEN_RE = re.compile(r"반응|표정|어떤\s*(?:말|이야기|모습)")


def no_follow(answer: str | None) -> bool:
    """이어지는 것이 없다는 답인가 — 문장마다 없다·그때뿐이다·다시 쓴 적 없다·기억나지 않는다·거기까지였다는 말이고, 한 일을 말한 문장이 없다."""
    sents = C._answer_sents(answer)
    return bool(sents) and all(_lackish(x) for x in sents)


def then_question(q: str | None) -> bool:
    """코치의 질문이 '그 뒤'를 물은 것인가(글로 본다 — 모델이 ask 를 '결과'로 적은 것도 잡는다)."""
    return bool(_THEN_LAST_RE.search(q or "")) and not _NOT_THEN_RE.search(q or "")


_NAMED_LACK_RE = re.compile(r"없[가-힣]|않[가-힣]|못\s*(?:했|한|하)|안\s*했|모르|몰랐")
# (P28-5 3) 조건을 달아 되묻는 질문 — '…쓰인 일이 있었다면 어떻게 쓰였는지 들려주시겠습니까'. '그렇다면'은 잇는 말이라 아니다
_COND_Q_RE = re.compile(r"(?:있었|있으셨|하셨|했|됐|되었|있)다면(?=[\s,，])[^?.!]*\?")


def cond_question(question: str | None, last_answer: str | None) -> bool:
    """리더가 없다 · 하지 않았다고 한 일을 조건을 달아 되묻는 질문인가.
    (2026-12-18 P30-4) 방금 답에 없다 · 하지 않았다는 말이 있을 때만 건다 — 있었는지 모르는 지난 일을 '…신 적이 있다면 그때 무엇을 하셨는지'로 묻는 것은 가정 질문이 아니다(p303 t33)."""
    return bool(_COND_Q_RE.search(question or "")) and bool(_NAMED_LACK_RE.search(last_answer or ""))


# (2026-12-18 P30-1 11) 리더의 생각·풀이를 묻는 질문 — '…와 어떻게 이어져 있다고 보십니까'. 그때 무엇을 보고 정했는지를 묻는 것('보시고 정하셨습니까')은 한 일이다
_THINK_Q_RE = re.compile(r"(?:다고|라고|거라고|지)\s*(?:보|생각하|여기|느끼)(?:십니까|세요|시나요|시는지|시는가요|시는지요)[^?]*\?|(?:어떤|무슨)\s*(?:의미|뜻)(?!이라고)[^?]*\?")


def think_question(question: str | None) -> bool:
    return bool(_THINK_Q_RE.search(question or ""))


def named_ok(named: str | None, leader_texts: list[str] | None) -> bool:
    """'더' 물음이 가리킨 것이 리더가 실제로 한 말인가 — 리더의 문장에 그 대목이 있고, 그 문장이 없다·하지 않았다는 문장이 아니다."""
    from difflib import SequenceMatcher
    n = _squash(named)
    if len(n) < 4 or _NAMED_LACK_RE.search(named or ""):      # (P28-5 3) 없다·하지 않았다고 한 대목을 옮긴 것은 물을 것이 아니다
        return False
    for t in leader_texts or []:
        for x in C._answer_sents(t):
            y = _squash(x)
            if _lackish(x):
                continue
            if n in y or SequenceMatcher(None, n, y, autojunk=False).find_longest_match(0, len(n), 0, len(y)).size >= 0.7 * len(n):
                return True
    return False


# ── (P28-4 4 · P29-6 1) 한 문장에 두 물음 — 리더가 한 일을 묻는 쪽만, 둘 다 아니면 앞의 것만 남긴다 ─────────────────────────────────────────────────────────────────
_WH_RE = re.compile(r"어떤|어떻게|무엇|(?<![가-힣])뭐|무슨|누가|누구|언제|어디|얼마|어느|왜|몇\s")


def _stem_to_question(w: str, formal: bool, now: bool = False) -> str:
    """이음 어미로 끝난 풀이말('바꾸셨고' · '무엇이었고')을 묻는 꼴로 — 바꿀 수 없으면 빈 문자열.
    (P29-5 5) '-시고'는 때가 뒤의 풀이말에 달려 있던 꼴이다 — 지난 일을 묻는 꼴로 맺는다(p294e: '꺼내시고'가 '꺼내세요'로 나갔다). now: 지금 어떻게 하는지를 물은 질문."""
    for end in ("으며", "고"):
        stem = w[: -len(end)]
        if w.endswith(end) and stem and "가" <= stem[-1] <= "힣" and (ord(stem[-1]) - 0xAC00) % 28 == 20:
            return stem + ("습니까?" if formal else "어요?")
    if w.endswith("시고") and len(w) >= 3:
        if now:
            return w[:-2] + ("십니까?" if formal else "세요?")
        return w[:-2] + ("셨습니까?" if formal else "셨어요?")
    return ""


_OR_Q_RE = re.compile(r"^(.{6,}?(?:니까|어요|아요|예요|세요|까요|나요|가요|지요|죠))\s*[?,，]\s*아니면\s+\S.*\?$")


# (P29-6 1) 물음 하나가 리더가 한 일을 묻는 것인가 — 앞에 깔린 때('…물으셨을 때,')를 떼고 마지막 절의 주어와 풀이말로 본다
_CLAUSE_LEAD_RE = re.compile(r"(?:때(?:에|에는|는)?|뒤(?:에|에는|로)?|후(?:에|에는)?|다음(?:에|에는)?|동안(?:에)?)[,，]?\s+|[,，]\s*")
_ASK_END_RE = re.compile(r"\s*(?:들려|말씀해|얘기해|이야기해|알려|설명해)\s*주[가-힣]*[.?\s]*$")      # '…하셨는지 들려주시겠습니까'의 청하는 말
_Q_LEADER_RE = re.compile(r"리더님(?:은|이|께서|께서는|도)(?=\s)")
_Q_OTHER_RE = re.compile(r"(?:팀원|직원|구성원|동료|본인|고객|담당자|강사|상대|사람|임원|상사|부서장|조장|반장|친구|분)(?:들|님)?(?:은|는|이|가|도|께서|께서는)(?=\s)")
_Q_DEED_RE = re.compile(r"셨|십니까|세요|[가-힣]신\s*(?:말|일|것|게|건|행동)|한\s*(?:말|일)(?:은|이)\s")
_Q_NOT_DEED_RE = re.compile(r"(?:들으|느끼|아|되|(?<!고\s)계|있으|없으|떠오르|어떠|마음이|기분이|생각이|심정이)(?:셨|십|세)[가-힣]*[.?\s]*$")
_Q_INNER_RE = re.compile(r"(?:이|가)\s(?:\S+\s+){0,4}?\S*[은는던할본한]\s*(?:일|것|말|이야기|얘기|내용|부분|안)(?:은|는|을|를)(?=\s)")      # '팀원들이 해 본 일은 어떻게 파악하셨' — 안긴 절의 주어
# 앞 물음 없이는 설 수 없는 뒤 물음 — 앞이 무슨 일이었는지를 물었거나, 뒤가 '있다면'으로 앞에 기댄다
_WHICH_RE = re.compile(r"(?:어떤|무슨)\s*(?:일|건|경우|상황)이(?:었|셨|고)")
_IF_BACK_RE = re.compile(r"^\S{0,6}다면(?=[\s,，])")
_TOPIC_RE = re.compile(r"^(.+[은는])\s+(?:무엇|뭐)(?:이었|였)고[,，]?$")


def asks_deed(part: str | None) -> bool:
    t = _ASK_END_RE.sub("", (part or "").strip())
    last = [x for x in _CLAUSE_LEAD_RE.split(t) if x.strip()][-1:] or [""]
    x = last[0].strip()
    ours = max((m.start() for m in _Q_LEADER_RE.finditer(x)), default=-1)
    theirs = max((m.start() for m in _Q_OTHER_RE.finditer(x)), default=-1)
    if theirs > ours and not _Q_INNER_RE.search(x[theirs:]):
        return False
    return bool(_Q_DEED_RE.search(x)) and not _Q_NOT_DEED_RE.search(x)


def _keep_back(front: str, back: str) -> bool:
    """뒤 물음을 남길 것인가 — 뒤만 리더가 한 일을 묻고, 앞 물음 없이도 설 수 있을 때."""
    return asks_deed(back) and not asks_deed(front) and not _WHICH_RE.search(front) and not _IF_BACK_RE.search(back.strip())


def _back_alone(front: str, back: str) -> str:
    """뒤 물음만 남길 때 — 무엇을 두고 묻는지가 앞에만 있으면('…보신 부분은 무엇이었고 어떻게 골라 두셨습니까') 그것을 잇고, 두 어절뿐이면('어떻게 하셨습니까?') 주어를 붙인다."""
    m = _TOPIC_RE.match(front)
    if m and not re.search(r"[은는을를](?=\s)", back):
        return f"{m.group(1)} {back}"
    return back if (len(back.split()) >= 3 or "리더님" in back) else f"그래서 리더님은 {back}"


def trim_second(question: str | None, formal: bool) -> str:
    """질문에 물음이 둘이면 하나만 남긴다 — 리더가 한 일을 묻는 쪽, 둘 다 그렇거나 둘 다 아니면 앞의 것(P29-6 1). 남길 수 없으면(뜻이 깨지면) 그대로 둔다."""
    q = (question or "").strip()
    qs = [x.strip() for x in split_sentences(q) if x.strip()]
    marks = [i for i, x in enumerate(qs) if C.is_question(x)]
    if len(marks) > 1:
        k = next((i for i in marks[1:] if _keep_back(qs[marks[0]], qs[i])), marks[0])
        q = " ".join(qs[: marks[0]] + [qs[k]])
    m_or = _OR_Q_RE.match(q)
    if m_or:      # (P29-1 C-11) 물음을 맺고 '아니면'으로 다른 물음이나 청을 이은 꼴
        return m_or.group(1).rstrip(" ?,，") + "?"
    toks = q.split()
    for i, tok in enumerate(toks[:-2]):
        w = tok.rstrip(",，")
        front = " ".join(toks[: i + 1])
        back = " ".join(toks[i + 1:])
        aux = toks[i + 1].startswith(("싶", "있", "계", "나서", "나면", "난"))      # '확인하고 있습니까' — 보조 용언 앞의 '-고'는 물음을 잇는 말이 아니다
        if not aux and _WH_RE.search(front) and (_WH_RE.search(back) or tok.endswith((",", "，"))):
            new = _stem_to_question(w, formal, now=bool(re.search(r"지금|요즘|현재", q)))
            if new and _keep_back(" ".join(toks[:i] + [new]), back):
                return _keep(_back_alone(front, back), q)
            if new and i >= 1:
                return _keep(" ".join(toks[:i] + [new]), q)
        # '…있었는지, …하셨는지 들려주시겠습니까' — 안긴 물음 둘을 쉼표로 이은 꼴
        if tok.endswith(("는지,", "은지,", "을지,", "인지,")) and i >= 2:
            j = next((k for k in range(len(toks) - 1, i, -1) if toks[k].rstrip(",，").endswith(("는지", "은지", "을지", "인지"))), None)
            if j is not None and j < len(toks) - 1:
                if _keep_back(" ".join(toks[: i + 1]).rstrip(",，"), " ".join(toks[i + 1: j + 1])):
                    return _keep(back, q)
                return _keep(" ".join(toks[:i] + [w] + toks[j + 1:]), q)
    return q


def _keep(new: str, old: str) -> str:
    return new if (C.has_question(new) and len(new.split()) >= 3 and not C.broken_end(new)) else old


def links_block(coach_said: list[str] | None) -> str:
    """넘어가는 턴의 입력 — 이 영역에서 이미 쓴 이음말(같은 문장을 되풀이하지 않게)."""
    used = [x.strip() for t in (coach_said or []) for x in C.recv_of(t) if _LINK_SENT_RE.search(x)][-4:]
    return ("[이 영역에서 이미 쓴 이음말 — 같은 문장을 되풀이하지 않는다]\n" + "".join(f"- {g}\n" for g in used) + "\n") if used else ""


_LINK_SENT_RE = re.compile(r"(?:여쭙|여쭤|넘어가(?:겠|\s*보겠|\s*볼게)|듣겠습니다|들을게요|청해\s*듣)")


# ── 코치 자신의 감각 — 리더의 말을 되짚은 것은 걸지 않는다 ──────────────────────────────────────────────────────
# (P28-2) p281: 리더가 팀원에게 한 말을 되짚은 "기억해 두겠다고 답하셨지만"이 걸려, 공감 꼴 받는 말("마음에 걸리셨겠습니다")이 떨어져 나갔다.
#   그 꼴 뒤에 전하는 말('-다고', '-다는')이 붙었으면 리더의 말을 옮긴 것이다 — 코치 자신의 감각이 아니다.
_QUOTED_SELF_RE = re.compile(r"(?:" + C._SELF_SENSE_RE.pattern + r")[가-힣]{0,6}?(?:다고|다는|다며|다던|라고|노라고)")


def lack_echo(recv: str | None) -> bool:
    """받는 말이 리더가 하지 않은 일·없다고 한 것을 되짚었는가 — 공감 문장('마음이 편치 않으셨겠습니다')의 '않으셨'은 하지 않은 일을 되짚은 것이 아니다."""
    sents = [x.strip() for x in split_sentences((recv or "").replace("\n", " ")) if x.strip()]
    emp = set(empathy_sents(sents))
    t = _GOT_LACK_RE.sub(" ", " ".join(x for x in sents if x not in emp))
    return C.recv_lack(t) or bool(_LACK_MID_RE.search(t))


# (P29-5 6) 없었던 것을 앞 절에 옮긴 꼴 — '자료가 따로 쓰인 기록은 없고, …'
_LACK_MID_RE = re.compile(r"(?:적|것|방식|기준|방법|계획|기록|규칙|절차)(?:은|이|도)\s*(?:따로\s*|아직\s*|딱히\s*)?없(?:었)?(?:고|지만)(?=[\s,，])")


# (P28-5 1) 상대에게서 들은 '없다'는 답을 리더가 받거나 적은 것 — 리더가 한 일이다("자리를 비울 수 없다는 답을 세 줄로 적어 두셨네요", p283 자기 t14)
_GOT_LACK_RE = re.compile(r"(?:없|않는|못한|못\s*한)다는\s*(?:답|말|이야기|얘기|의견)(?:을|까지|도)\s+(?:[가-힣]+\s+){0,4}?(?:적|받|들|모|정리|옮|남기|확인|물)[가-힣]*(?:\s*[가-힣]{1,3})?(?:셨|시)")


def coach_self(text: str | None, leader_texts: list[str] | None = None) -> bool:
    """코치가 주어인 감각·감정·기억을 말했는가('귀에 남습니다' 류). 리더의 말을 전하거나 되짚은 것은 아니다."""
    for x in split_sentences((text or "").replace("\n", " ")):
        x = x.strip()
        if not x:
            continue
        y = _QUOTED_SELF_RE.sub(" ", x)
        if C._SELF_SENSE_RE.search(y):
            return True
        if not C.is_question(x) and C._SELF_PERCEIVE_END_RE.search(y):
            return True
    return False


_TAIL_MARK = "이제 코치가 할 말을 씁니다."


def build_user(mode: str, *, chapter: str, sub_name: str | None, case: list[tuple[str, str]], coach_said: list[str] | None,
               note: str | None = None, prior: str | None = None, single_tail: bool = False, late: bool = False, tail_last: bool = False) -> str:
    """입력 — 영역 정의 · 하위역량 · 수준 기준 · 이 일의 대화(종전 조립 그대로) + 앞서 쓴 받는 방식."""
    levels = C.tail_levels_block_s5(chapter, sub_name) if single_tail else ""
    base = C.build_user_s(mode, chapter=chapter, sub_name=sub_name, case=case, note=None, prior=prior, tail_levels=levels, recvs=None)
    head = base[: -len(_TAIL_MARK)] if base.endswith(_TAIL_MARK) else base
    last = next((t for r_, t in reversed(case or []) if r_ == "user"), "")
    return head + ways_block(coach_said) + thens_block(coach_said) + reacts_block(coach_said) + (
        PLAN_BLOCK if (mode == "mid" and not late and plan_answer(last)) else
        HEARD_BLOCK if (single_tail and not prior and not tail_last and heard_only(last)) else "") + (
        LATE_BLOCK if late else HARD_BLOCK if hard_hint(last, coach_said, chapter=chapter, case=case) else PLAIN_BLOCK) + (f"[다시 쓰기] {note}\n\n" if note else "") + "이제 JSON 으로 씁니다."


HEARD_BLOCK = ("[이 답에서 리더가 한 일은 묻고, 듣고, 알아차린 데까지다] 그래서 리더가 무엇을 했는지를 묻는다.\n\n")
# (2026-12-18 P30-3 1) 하려는 것·계획한 것·하려고 했던 것만 말한 답 — 12/17 실세션 인재육성: 계획만 들은 채 닫혀 2.0 에 머물렀다(3.0 은 직접 만들어 적용한 것)
PLAN_BLOCK = ("[이 답은 아직 한 일이 아니다 — 하려는 것, 계획한 것, 하려고 했던 것이다] 계획의 내용을 되짚거나 더 캐묻지 않는다. "
              "그 가운데 지금까지 실제로 해 본 것이 무엇이었는지를 지난 일로, 무엇을·어떻게의 열린 꼴로 묻는다.\n\n")

# (2026-12-16 P29-1 B-4) 방금 없다고 한 질문의 일을 늦게 떠올린 답 — 받는 말은 코드가 붙인다
LATE_RECV = {"formal": "아, 앞에서 여쭌 일이 떠오르셨군요.", "polite": "아, 앞에서 여쭤본 일이 떠오르셨군요."}
LATE_BLOCK = ("[늦게 떠올린 일] 리더가 앞에서 떠오르지 않는다고 했던 일을 지금 떠올려 말했다. 받는 말은 코드가 붙인다 — receive 를 비우고, "
              "리더가 방금 들려준 그 일에서 아직 듣지 못한 것 하나를 question 에 묻는다.\n\n")


def parse(raw: str | None) -> dict | None:
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(d, dict):
        return None
    ask = re.sub(r"\s+", " ", str(d.get("ask") or "")).strip()
    ask = next((a for a in ASKS if a.replace(" ", "") == ask.replace(" ", "")), "")
    way = str(d.get("way") or "").strip()[:1]
    return {"ask": ask, "way": way if way in WAYS else "", "named": str(d.get("named") or "").strip(),
            "receive": C.clean(str(d.get("receive") or "")).strip(), "question": C.clean(str(d.get("question") or "")).strip()}


NOTES = {
    "parse": "앞서 쓴 것은 JSON 이 아니었다. 정해진 JSON 하나만 쓴다.",
    "no_question": "앞서 쓴 것에는 질문이 없었다. question 에 물음 하나를 쓴다.",
    "no_recv": "앞서 쓴 것에는 받는 말이 없었고 질문도 방금 답에서 이어지지 않았다. receive 에 짧은 호응을 쓰거나, 방금 답에 나온 사람이나 일을 질문 안에서 가리켜 묻는다.",
    "closed_tag": "이 턴에서는 닫을 수 없다. 순서에서 아직 듣지 못한 것 하나를 묻는다.",
    "register": "앞서 쓴 것은 말투가 어긋났다. [말투]대로 쓴다.",
    "leak": "앞서 쓴 것에는 이 안내나 자료에만 있는 말이 들어갔다. 리더와 나누는 말로만 쓴다.",
    "same_q": "앞서 쓴 질문은 이 일에서 이미 한 질문과 거의 같았다. 이미 물은 것은 다시 묻지 않고 순서의 다음 것을 묻는다.",
    "again": "앞서 쓴 질문은 리더가 말하지 않은 팀 밖의 일을 물었다. 그것 말고 순서에서 아직 듣지 못한 것을 묻는다.",
    "crit_word": "앞서 쓴 말에는 [수준 기준]에만 있는 낱말({w})이 있었다. 그 낱말 없이 리더가 쓴 말과 일상의 말로 쓴다.",
    "state_talk": "앞서 쓴 말은 무엇을 들었고 무엇이 남았는지를 드러냈다. 그런 말 없이 받는 말과 질문만 쓴다.",
    "recv_self": "앞서 쓴 받는 말은 코치 자신의 감각이나 감정을 말했다. 리더가 한 일이나 겪은 상황만 말한다.",
    "recv_lack": "앞서 쓴 받는 말은 리더가 하지 않은 일이나 없다고 한 것을 되짚었다. 짧은 호응만 쓴다.",
    "recv_eval": "앞서 쓴 받는 말은 리더가 한 일에 값을 매기거나 리더를 규정했다. 값을 매기지 않고 받는다.",
    "mark": "앞서 쓴 말에는 기호나 번호가 섞였다. 리더에게 하는 말만 쓴다.",
    "broken_end": "앞서 쓴 말에는 끝맺음이 깨진 문장이 있었다. 온전한 문장으로 쓴다.",
    "hon": "앞서 쓴 말은 사물(방식, 기준, 표 같은 것)에 높임을 붙였거나 이름씨 뒤에 높임을 붙여 맺었다. 높임은 사람이 한 일에만 붙인다.",
    "instr_leak": "앞서 쓴 말에는 이 안내의 문구가 섞였다. 코치가 할 말만 쓴다.",
    "example_copy": "앞서 쓴 말은 [보기]의 문장을 그대로 옮겼다. 보기의 낱말을 쓰지 않고, 리더가 방금 한 말에서 출발해 새로 쓴다.",
    "cond_q": "앞서 쓴 질문은 리더가 말하지 않았거나 없다고 한 일을 조건을 달아 되물었다. 조건을 달지 않고, 리더가 실제로 했다고 말한 일에서 아직 듣지 못한 것 하나를 묻는다.",
    "more_none": "앞서 쓴 것은 ask 가 '더'인데 리더가 이름만 말한 구체적인 것을 가리키지 못했다. 순서에서 아직 듣지 못한 것 하나를 묻는다.",
    "two_q": "앞서 쓴 것에는 물음이 둘이었다. 한 가지만 묻는다.",
    "think_q": "앞서 쓴 질문은 리더의 생각이나 풀이를 물었다. 그 일에서 리더가 실제로 한 일이나 있었던 일 가운데 아직 듣지 못한 것 하나를 묻는다.",
}
_RECV_ISSUES = ("recv_self", "recv_lack", "recv_eval", "no_recv")
_STATE_OK_RE = re.compile(r"잘\s*들었(?:습니다|어요)")


def _state_talk(text: str | None) -> bool:
    return C.state_talk(_STATE_OK_RE.sub(" ", text or ""))


# (P28-3 7) 팀원·상대를 높이는 말은 걸지 않는다 — 사람이 주어인 말을 지우고 사물이 주어인 말만 종전 검사로 본다
_PEOPLE_SUBJ_RE = re.compile(r"(?<![가-힣])(?:팀원|직원|구성원|동료|후배|담당자|강사|수강생|그분|그\s*사람|부서|본부|다른\s*팀|[가-힣]{0,6}팀)(?:들)?(?:이|가|도|끼리)(?=\s)")


def hon_thing(text: str | None) -> bool:
    """사물(방식·기준·표·회의)이 주어인 말에 높임이 붙었는가 — 팀원이나 상대를 높인 말은 걸지 않는다."""
    kept = []
    for x in split_sentences((text or "").replace("\n", " ")):
        # (P28-5 1) 공감 문장의 마지막 절은 리더의 마음이 주어다('마음이 꽤 쓰이셨겠어요') — 높임이 맞다. 앞 절은 그대로 본다
        kept.append((re.split(r"[,，]\s*", x)[:-1] and ", ".join(re.split(r"[,，]\s*", x)[:-1])) or "" if empathy_sents([x.strip()]) else x)
    t = _SAID_HON_RE.sub("다고 말", _MIND_HON_RE.sub(" ", " ".join(k for k in kept if k)))
    return C.hon_other(_PEOPLE_SUBJ_RE.sub("", t))


_MIND_HON_RE = re.compile(r"(?:마음|신경)(?:이|도|은|까지)?\s*(?:[가-힣]+\s+){0,2}?쓰이(?:시|셨)[가-힣]*")
_SAID_HON_RE = re.compile(r"다고\s*하(?=(?:시|셨|십))")      # '설명하셨다고 하셨는데' — 사람이 한 말을 높여 전한 것은 사물 높임이 아니다
# '-이-'로 끝난 풀이말에 높임을 붙인 것('붙이셨네요' · '줄이셨군요')은 이름씨 뒤에 '-이시네요'를 붙인 꼴이 아니다
_VERB_I_RE = re.compile(r"(?:붙|줄|높|기울|움직|모|먹|속|녹|숙|끓|쌓|보|벌|섞|꺾|덮|망설|(?:받아|맞아|끌어|불러|공들|사)들|(?:공|힘|시간|정성|품)(?:을|도)?\s*들)이(?:시|셨)(?:네요|군요)")


def noun_hon(text: str | None) -> bool:
    return C.noun_hon(_VERB_I_RE.sub(" ", text or ""))


def broken_end(text: str | None) -> bool:
    """깨진 끝맺음 — '보셨던 거네요' · '몰랐던 거군요'는 온전한 말이다(P28-5 1). '…던 것이네요'와 그 밖의 꼴은 종전 그대로.
    (P29-5 5) 묻는 꼴 뒤에 다른 말을 쉼표로 이은 것('…몰랐다고 하던가요, 아, 그랬군요')도 깨진 꼴이다."""
    return bool(_MID_Q_RE.search(text or "")) or C.broken_end(re.sub(r"던\s*거(?=네요|군요)", "신 거", text or ""))


_MID_Q_RE = re.compile(r"(?:던가요|나요|까요|가요|습니까|[가-힣]니까|던가)[,，]\s*\S")


_SEEN_RE = re.compile(r"눈에\s*[띄띕띈띌][가-힣]*")


def recv_evals(recv: str | None, leader_texts: list[str] | None) -> bool:
    """받는 말이 값을 매겼는가 — 리더가 먼저 쓴 '눈에 띄게'를 옮긴 것은 값 매김이 아니다(P28-4: '눈에 띄게 처져 있던 팀원'을 받은 공감이 떨어져 나갔다)."""
    r = _SEEN_RE.sub(" ", recv or "") if any(_SEEN_RE.search(t or "") for t in (leader_texts or [])) else (recv or "")
    return C.receive_eval(r) or C.s5_verdict(r) or C.recv_define(r)


def text_issues(recv: str, question: str, *, leader_texts: list[str], case_qs: list[str], asked: set[str], plan: str) -> list[str]:
    """남긴 검사 — '유지할 것'(판정·점검 상태를 말하지 않음 · 판정 낱말 · 코치 자신의 감각 · 같은 질문 · 하지 않은 일 되짚기 · 내부 표지 · 깨진 꼴 · 높임)과
    보기 베낌. 길이·겹침·받는 말의 꼴은 보지 않는다."""
    out: list[str] = []
    both = f"{recv} {question}".strip()
    if not recv and not carries_on(question, (leader_texts or [""])[-1]):      # (P29-4 2) 받는 말 없이 바로 물어도 방금 답에서 이어지면 된다
        out.append("no_recv")
    if sum(1 for x in split_sentences(question) if x.strip() and C.is_question(x)) + sum(1 for x in split_sentences(recv) if x.strip() and C.is_question(x)) > 1:
        out.append("two_q")
    if C.same_question(question, case_qs):
        out.append("same_q")
    kinds = C.asked_kinds(question)
    if "beyond" in kinds and plan in ("none", "best"):      # 리더가 말하지 않은 팀 밖의 일을 물었다(같은 질문의 되풀이는 same_q 가 본다)
        out.append("again")
    if C.crit_words(both, leader_texts):
        out.append("crit_word")
    if _state_talk(both):
        out.append("state_talk")
    if recv and coach_self(recv, leader_texts):
        out.append("recv_self")
    if recv and lack_echo(recv):
        out.append("recv_lack")
    if recv and recv_evals(recv, leader_texts):
        out.append("recv_eval")
    if C.mark_leak(both, leader_texts):
        out.append("mark")
    if broken_end(both):
        out.append("broken_end")
    if cond_question(question, (leader_texts or [""])[-1]):
        out.append("cond_q")
    if think_question(question):
        out.append("think_q")
    if hon_thing(both) or noun_hon(both):
        out.append("hon")
    if example_copy(both, leader_texts):
        out.append("example_copy")
    return out


def note_for(issues: list[str], text: str, leader_texts: list[str]) -> str:
    out = []
    for i in dict.fromkeys(issues):
        n = NOTES.get(i, "")
        if i == "crit_word":
            n = n.replace("{w}", ", ".join(C.crit_words(text, leader_texts)[:3]))
        if n:
            out.append(n)
    return " ".join(out)


def _aim(ask: str) -> str:
    return {"행동": "act", "그 뒤": "then"}.get(ask, ask or "?")


async def render(llm, *, mode: str, chapter: str, sub_name: str | None, case: list[tuple[str, str]], persona_name: str | None,
                 coach_said: list[str] | None, trace: list | None, meta: dict, asked: set[str], can_close: bool, single_tail: bool,
                 prior: str | None, spread_heard: bool = False, late: bool = False, tail_last: bool = False) -> tuple[str | None, str]:
    """(코치 턴 | None, 기록 'llm' | 'llm_retry' | 'llm_first' | 'close' | 'miss:<사유>'). 호출자와의 약속(meta 의 aim · stage · close_reason)은 종전과 같다."""
    asked = set(asked or ())
    can_close = bool(can_close) and mode == "mid"
    single_tail = bool(single_tail) and mode == "mid"
    persona = C.formal_alias(persona_name)
    leader_texts = [t for r, t in case if r == "user"]
    last_answer = leader_texts[-1] if leader_texts else ""
    plan = "prior" if spread_heard else C.spread_plan_s5(leader_texts, sub_name, mode=mode)
    then_asked = "then" in asked
    case_qs = [q for q in (C._last_question(t) for r, t in case if r == "model") if q][1:]      # 여는 질문은 뺀다(사전 문안)
    meta.update({"p28": 1, "plan": plan, "stage": "tail" if single_tail else ("prior" if prior else mode), "lack": 1 if no_follow(last_answer) else 0})
    if late:
        meta["late"] = 1
    elif hard_hint(last_answer, coach_said, chapter=chapter, case=case):
        meta["hard"] = 1      # 입력에 '이 답에는 어려움이 담겨 있음'을 붙인 턴(보고용)

    def _close(reason: str) -> tuple[None, str]:
        # 닫음 — 종전 약속대로: 마지막 질문(wrap) 호출 없이 넘어간다(stage 'ladder' + 'shown:' 은 호출자가 그렇게 읽는 값)
        meta.update({"close": 1, "close_reason": f"shown:{reason}", "aim": "close", "stage": "ladder", "ask": "닫음"})
        return None, "close"
    last_q = next((C._last_question(t) for r, t in reversed(case) if r == "model"), "")
    if not single_tail and not prior and no_follow(last_answer) and (then_asked or (case_qs and then_question(last_q))):
        # (P28-4 2) '그 뒤'에 이어지는 것이 없다는 답(또는 그다음 물음에 없다는 답) — 모델을 부르지 않고 닫는다
        meta["then_none"] = 1
        return _close("then_none")
    done = then_asked and not single_tail and not prior      # '그 뒤'까지 물은 일 — 닫는 것이 먼저이고 언제든 닫을 수 있다
    system = build_system(mode, persona, sub_name=sub_name, can_close=can_close, single_tail=single_tail, prior=bool(prior), then_asked=then_asked, tail_last=tail_last)
    note, first, why = None, None, "empty"
    for attempt in (0, 1):
        user = build_user(mode, chapter=chapter, sub_name=sub_name, case=case, coach_said=coach_said, note=note, prior=prior, single_tail=single_tail, late=late, tail_last=tail_last)
        try:
            raw = await llm._generate_with_retry(prompt=user, system_instruction=system, max_tokens=C.MAX_TOKENS, thinking_budget=0,
                                                 call_type=f"coach_v2_{mode}", model=C._sonnet_model(), temperature=0.4)
        except Exception as e:  # noqa: BLE001
            logger.warning("coach s5 render failed: %s", e)
            why = "error"
            continue
        o = parse(raw)
        if o is None:
            why, note = "parse", NOTES["parse"]
            if trace is not None:
                trace.append([f"coach_v2:{mode}", why, C.clean(raw)[:200]])
            if attempt == 0:
                meta["rewrite"] = why
            continue
        if o["ask"] == "닫음" or not o["question"]:
            if (mode == "wrap" or can_close or done) and o["ask"] == "닫음":
                return _close("model")
            why = "closed_tag" if o["ask"] == "닫음" else "no_question"
            note = NOTES[why]
            if trace is not None:
                trace.append([f"coach_v2:{mode}", why, C.clean(raw)[:200]])
            if attempt == 0:
                meta["rewrite"] = why
            continue
        recv, n_il, broken_il = C.strip_instruction_leak(o["receive"])
        recv, q0 = split_lead(recv, o["question"])
        q = trim_second(q0, _formal(persona))
        # (P28-5 3) '더'는 '그 뒤'를 묻기 전에도 같은 규칙 — 가리킨 것이 없거나 조건을 달아 되묻는 것이면 닫고, 아직 닫을 수 없는 턴이면 한 번 다시 쓴다
        more = done or (o["ask"] == "더" and not single_tail and not prior)
        more_bad = more and (not named_ok(o["named"], leader_texts) or cond_question(q, last_answer))
        if more_bad and (done or can_close):
            meta["more_drop"] = f"{o['ask']}|{o['named']}|{o['question']}"[:200]
            return _close("no_named")
        if more and not more_bad:
            o["ask"], meta["named"] = "더", o["named"][:60]
        if q != q0:
            meta["q_trim"] = q0[:200]
        recv = (LATE_RECV["formal" if _formal(persona) else "polite"] if late else
                fit_receive(recv, last_answer=last_answer, persona_name=persona, coach_said=coach_said, meta=meta, in_case=in_story(leader_texts)))
        text = f"{recv} {q}".strip()
        ok, why_c = C.check(text, mode=mode, persona_name=persona, leader_texts=leader_texts)
        issues = ([] if ok else [why_c]) + text_issues(recv, q, leader_texts=leader_texts, case_qs=case_qs, asked=asked, plan=plan)
        if n_il and broken_il:
            issues.append("instr_leak")
        if more_bad and "cond_q" not in issues:
            issues.append("more_none")
        info = {"ask": o["ask"], "way": o["way"], "aim": _aim(o["ask"]), "q_chars": len(q), "recv": 1 if (recv or carries_on(q, last_answer)) else 0}
        if not issues:
            return _done(text, info, [], "llm_retry" if attempt else "llm", meta)
        if trace is not None:
            trace.append([f"coach_v2:{mode}", f"{'left' if attempt else 'rewrite'}:{'+'.join(issues)}", text[:200]])
        if attempt == 0:
            # (2026-12-18 P30-4 3) 받는 말만 걸렸으면 다시 쓰지 않는다 — 질문은 그대로 두고 받는 말만 짧은 호응으로 바꾼다(p303 t33: 다시 쓰며 멀쩡한 질문까지 바뀌었다)
            ack = None if (late or more_bad or not recv) else recv_only(recv, q, mode=mode, persona=persona, coach_said=coach_said, leader_texts=leader_texts,
                                                                       case_qs=case_qs, asked=asked, plan=plan)
            if ack:
                meta["recv_swap"] = "+".join(issues)
                return _done(f"{ack} {q}", {**info, "way": "다", "recv": 1}, [], "llm", meta)
            first = (recv, q, info, issues, ok)
            note = note_for(issues, text, leader_texts)
            meta["rewrite"] = "+".join(issues)
            continue
        return _settle(recv, q, info, issues, ok, "llm_retry", meta, persona, coach_said, leader_texts, mode)
    if first:
        return _settle(*first, "llm_first", meta, persona, coach_said, leader_texts, mode)      # 다시 쓴 것을 쓰지 못했다 — 처음 쓴 것을 쓴다
    return None, f"miss:{why}"


def _done(text: str, info: dict, left: list[str], how: str, meta: dict) -> tuple[str | None, str]:
    meta.update(info)
    if left:
        meta["left"] = "+".join(left)
    meta["way_seen"] = way_of(text)      # 글로 본 받는 방식(모델이 적은 way 와 다를 수 있다 — '네,' 뒤에 되짚기를 붙이면 나)
    meta["empathy"] = len(empathy_sents(receive_sents(text)))
    meta["recv_guess"] = 1 if meta["empathy"] else 0      # 종전 열쇠 — 공감 문장이 있었는가(끝이 '-겠습니다'인 문장을 세던 것을 바꿨다)
    return text, how


def _settle(recv: str, q: str, info: dict, issues: list[str], ok: bool, how: str, meta: dict, persona: str | None, coach_said: list[str] | None,
            leader_texts: list[str], mode: str) -> tuple[str | None, str]:
    """다시 쓴 뒤에도 남은 것 — 받는 말에 남았으면 받는 말을 떼지 않고 짧은 호응으로 바꾼다. 안쪽 표지는 뗀다. 질문에 남은 것은 그대로 내고 기록한다(left).
    통과 확인(빈 턴·말투·누설)에서 떨어진 것은 내지 않는다(호출자가 종전 길로 쓴다)."""
    if "mark" in issues:
        recv, q = C.strip_marks(recv), C.strip_marks(q)
        issues = [x for x in issues if x != "mark"] + (["mark"] if C.mark_leak(f"{recv} {q}", leader_texts) else [])
        meta["mark_strip"] = 1
    recv_bad = [x for x in issues if x in _RECV_ISSUES] or (["example_copy"] if ("example_copy" in issues and example_copy(recv, leader_texts)) else [])
    _soft = any(x in issues for x in ("crit_word", "state_talk", "broken_end", "hon", "instr_leak")) and _recv_only_bad(recv, q, leader_texts)
    if recv_bad or (not ok) or _soft:
        _la = leader_texts[-1] if leader_texts else ""
        ack = ack_for(persona, coach_said, lack=no_follow(_la), answer=_la, in_case=in_story(leader_texts))
        meta["recv_swap"] = "+".join(recv_bad or [x for x in issues if x not in ("same_q", "again", "two_q")] or ["check"])
        recv = ack
        info = {**info, "way": "다", "recv": 1}
    text = f"{recv} {q}".strip()
    ok2, why2 = C.check(text, mode=mode, persona_name=persona, leader_texts=leader_texts)
    if not ok2 or "mark" in issues or not C.has_question(text):
        meta["dropped"] = why2 if not ok2 else "mark"
        return None, f"miss:{why2 if not ok2 else 'mark'}"
    left = [x for x in text_issues(recv, q, leader_texts=leader_texts, case_qs=[], asked=set(), plan="own") if x != "no_recv"]
    left += [x for x in issues if x in ("same_q", "again") and x not in left]
    return _done(text, info, left, how, meta)


def recv_only(recv: str, q: str, *, mode: str, persona: str | None, coach_said: list[str] | None, leader_texts: list[str],
              case_qs: list[str], asked: set[str], plan: str) -> str | None:
    """(P30-4 3) 걸린 것이 받는 말뿐인가 — 받는 말을 짧은 호응으로 바꾼 글이 같은 검사를 모두 지나면 그 호응을 돌려준다(아니면 None).
    질문에 걸린 것이 하나라도 남으면 종전대로 한 번 다시 쓴다."""
    last = leader_texts[-1] if leader_texts else ""
    ack = ack_for(persona, coach_said, lack=no_follow(last), answer=last, in_case=in_story(leader_texts))
    if not ack or ack.strip() == (recv or "").strip():
        return None
    ok, _ = C.check(f"{ack} {q}", mode=mode, persona_name=persona, leader_texts=leader_texts)
    if not ok or text_issues(ack, q, leader_texts=leader_texts, case_qs=case_qs, asked=asked, plan=plan):
        return None
    return ack


def _recv_only_bad(recv: str, q: str, leader_texts: list[str]) -> bool:
    """걸린 것이 받는 말에만 있는가 — 질문만 놓고 보면 같은 검사에 걸리지 않는다."""
    return not (C.crit_words(q, leader_texts) or _state_talk(q) or broken_end(q) or hon_thing(q) or noun_hon(q))


# ── 넘어가는 턴 ───────────────────────────────────────────────────────────────────────────────────────────
BRIDGE_SYSTEM = (
    HEAD
    + "한 이야기를 마치고 다음 이야기로 넘어가는 턴입니다. 리더의 방금 답을 받고, 그 뒤에 다음 질문이 이어집니다. 두 토막을 씁니다.\n\n"
    "[closing — 리더가 방금 한 답을 받는 말. 입력의 '리더가 방금 한 답'만 받는다. 그보다 앞의 답으로 돌아가지 않는다]\n"
    "- 방금 답이 리더가 한 일을 담은 긴 답이면 나) 되짚기로 받는다 — 한 이야기를 길게 들은 끝에 짧은 호응만 하면 흘려들은 것처럼 들린다. "
    "그 답에서 리더가 한 일 하나를 코치의 말로, 한 문장 열 어절 안팎으로. 리더가 쓴 낱말을 차례로 늘어놓지 않는다. "
    "맺는 꼴을 섞는다 — '~셨네요' 하나로 굳지 않게 '~하신 거네요', '~셨군요'로도 맺는다. "
    "그 일의 크기를 재지 않는다 — 어디까지였는지, 얼마나 작거나 큰지, 얼마나 잘됐는지, 상대가 속으로 어떻게 여겼을지는 말하지 않는다.\n"
    "- 짧은 답이거나, 상대의 말이나 반응만 담긴 답이거나, 리더가 한 일이 없는 답이면 다) 짧은 호응이다: '네.', '그러셨군요.', '아, 그랬군요.'처럼 한두 어절로 받고 답의 내용은 옮기지 않는다. "
    "상대의 말이나 반응을 리더가 그렇게 되게 한 일처럼 바꿔 말하지 않는다. "
    "같은 호응은 한 영역에서 세 번을 넘기지 않는다. 받는 말에는 묻는 꼴('~던가요', '~나요')을 섞지 않는다.\n"
    "- 가) 공감은 입력에 '이 답에는 어려움이 담겨 있음'이라고 적혀 있을 때만: 그 상황에서 리더가 느꼈을 어려움을 짐작하는 말을 '~셨겠습니다' 꼴로 써도 된다. "
    "한 문장으로 끝내고 상황은 한 대목만 짧게 가리킨다. 짐작하는 것은 리더 본인의 마음뿐이다. 팀원이나 상대의 마음, 그 자리의 분위기, 일이 어떻게 흘러갔을지는 짐작하지 않는다. "
    "상황은 리더가 말한 그대로 가리키고 사실을 바꾸지 않는다. 그렇게 적혀 있지 않은 답에는 붙이지 않는다.\n"
    "- 리더가 없다, 하지 못했다, 기억나지 않는다고만 답했으면 짧은 호응만 쓴다 — 그 앞의 답을 끌어와 받지 않는다. "
    "'그럴 수 있습니다'는 여는 질문에 그런 일이 없었다거나 떠오르지 않는다고 한 답에만 쓴다 — 이야기하던 일 안에서 하지 못했다거나 따로 한 것이 없다고 한 답, 리더가 한 일을 말한 답에는 쓰지 않는다.\n"
    "- 리더의 문장을 그대로 옮기지 않는다. 그 답에 없는 것을 얹지 않는다 — 리더가 말하지 않은 행동을 한 것처럼 말하지 않는다. "
    "리더가 하지 않았다고 한 것, 두지 않았다고 한 것은 옮기지 않는다 — 한 일만 받는다.\n"
    "- 그 일이 어떤 뜻이었는지 풀이하거나 잘됐다고 값을 매기는 문장을 덧붙이지 않는다. 리더가 어떤 사람인지 규정하지 않는다. 코치 자신의 감각이나 감정을 말하지 않는다.\n\n"
    "[bridge — 건너가는 말]\n"
    "- 빈 문자열로 둔다. 받는 말 뒤에 질문이 바로 이어지는 것이 자연스럽다.\n"
    "- 다만 입력에 '건너가는 말을 써도 되는 자리'라고 적혀 있고, 방금 이야기와 [이어질 질문]이 아주 다른 쪽의 일이라 바로 물으면 리더가 갑작스러워할 때만 한 문장을 쓴다. "
    "그 자리에서 사람이 할 법한 말로 새로 쓴다. 앞 이야기의 이름을 대고 거기에 이어 묻겠다고 하거나, 하나 더 묻겠다고 미리 알리는 말은 쓰지 않는다.\n"
    "- 다음 질문은 [이어질 질문] 그대로 뒤에 붙는다. 그 질문의 내용이나 주제를 미리 말하지 않는다. 질문을 쓰지 않는다.\n"
    "- 역량이나 하위역량의 이름을 말하지 않는다. 무엇을 들었고 무엇이 남았는지, 리더의 일이 어느 정도에 이르렀는지를 말하지 않는다.\n"
)
BRIDGE_OUT = ("\n[출력] JSON 하나만 쓴다. 다른 말을 붙이지 않는다.\n"
              '{"closing": "받는 말", "bridge": "빈 문자열 또는 건너가는 말 한 문장"}\n')
# 보기에 건너가는 말을 넣지 않는다 — p293l 에서 보기의 이음말 틀이 넘어가는 턴마다 그대로 나왔다(P29-4 3)
_BR_EX_FORMAL = (
    ("지금은 교대 시간마다 인수인계 장부를 먼저 펴 놓고 시작합니다.", "",
     "네, 그러시군요.", ""),
    ("거래처 두 곳이 한꺼번에 납기를 당겨 달라고 해서 한 주 내내 조율만 했습니다. 결국 한 곳은 일정을 지키지 못했습니다.", "",
     "두 곳의 요구가 한 주에 몰려 마음이 편치 않으셨겠습니다.", ""),
    ("기사님들이 배차표를 제각각 적어서, 한 장에 모아 벽에 붙이고 바뀐 것은 그 위에만 고치게 했습니다.", "",
     "배차는 벽에 붙인 한 장만 보면 되게 하신 거네요.", ""),
    ("그때 기사님들이 뭐라고 했는지는 기억이 나지 않습니다.", "",
     "네, 알겠습니다.", ""),
)
_BR_EX_POLITE = tuple((a, b, c.replace("않으셨겠습니다", "않으셨겠어요").replace("네, 알겠습니다.", "네, 알겠어요."), d) for a, b, c, d in _BR_EX_FORMAL)
# 고정 문장 — 사례가 없다는 답이 세 번 이어진 뒤에만 쓴다(P28-2 판정). 그 밖에 정해진 말이 필요한 자리(없다는 답이 세 번에 못 미친 채 닫힌 이야기 ·
#   두 번 쓴 이음말이 모두 걸린 턴)에는 이음말을 붙이지 않는다(P29-4 — 정해 둔 이음말 셋은 없앴다).
NONE_BRIDGE = {"formal": "그러면 다음 이야기로 넘어가겠습니다.", "polite": "그러면 다음 이야기로 넘어가 볼게요."}
BRIDGE_NOTES = {
    **NOTES,
    "parse": "앞서 쓴 것은 JSON 이 아니었다. closing 과 bridge 두 칸의 JSON 하나만 쓴다.",
    "empty": "앞서 쓴 것은 closing 이 비어 있었다. 리더의 마지막 답을 받는 말을 쓴다.",
    "question": "앞서 쓴 것에는 질문이 들어 있었다. 질문은 뒤에 붙는다. closing 과 bridge 에는 질문을 쓰지 않는다.",
    "sub_name": "앞서 쓴 말은 역량의 이름을 말했다. 이름 없이 쓴다.",
    "ahead": "앞서 쓴 bridge 는 [이어질 질문]의 내용을 미리 말했다. 무엇을 물을지는 말하지 않고 건너가는 말만 쓴다.",
}


def bridge_system(persona_name: str | None) -> str:
    rows = _BR_EX_FORMAL if _formal(persona_name) else _BR_EX_POLITE
    ex = "\n[보기 — 꼴만 본다. 보기의 낱말과 문장을 그대로 가져다 쓰지 않는다]\n" + "".join(
        f"리더: {a}\nclosing: {c}\nbridge: {b or '(빈 문자열)'}\n\n" for a, _, c, b in rows)
    return _voiced(BRIDGE_SYSTEM, persona_name) + HON_LINE + register_lines(persona_name) + ex + BRIDGE_OUT


LINK_MAX = 2      # (P29-4 3) 이음말은 한 영역에 이만큼까지


def link_turn(n_link: int, prev_link: bool = False, q_lead: str | None = None) -> bool:
    """이 넘어가는 턴에 이음말을 써도 되는가 — 이 영역에서 쓴 이음말이 상한 아래이고, 바로 앞 넘어가는 턴에 쓰지 않았고, 질문 앞에 코드가 붙이는 절이 없을 때.
    써도 되는 자리에서 쓸지는 모델이 정한다(주제가 크게 바뀔 때만)."""
    return int(n_link or 0) < LINK_MAX and not prev_link and not q_lead


NO_LINK_BLOCK = "[이번에는 이음말 없이] bridge 를 빈 문자열로 둔다. 받는 말 뒤에 질문이 바로 이어진다.\n\n"
LINK_BLOCK = "[건너가는 말을 써도 되는 자리] 방금 이야기와 이어질 질문이 아주 다른 쪽의 일일 때만 쓴다. 그렇지 않으면 빈 문자열로 둔다.\n\n"


def bridge_user(case: list[tuple[str, str]], next_q: str, coach_said: list[str] | None, note: str | None, *, chapter: str | None = None, link: bool = True) -> str:
    convo = "\n".join(f"{'코치' if r == 'model' else '리더'}: {re.sub(chr(10) + '+', ' ', t or '').strip()}" for r, t in (case or []))
    last = next((t for r_, t in reversed(case or []) if r_ == "user"), "")
    return (f"[방금 마친 이야기]\n{convo}\n\n[리더가 방금 한 답 — closing 은 이것만 받는다]\n{re.sub(chr(10) + '+', ' ', last or '').strip()}\n\n[이어질 질문 — 코드가 뒤에 붙인다. 쓰지 않는다]\n{next_q}\n\n"
            + ways_block(coach_said, crossing=True) + (links_block(coach_said) + LINK_BLOCK if link else NO_LINK_BLOCK)
            + (HARD_BLOCK if hard_hint(last, coach_said, chapter=chapter, case=case) else PLAIN_BLOCK) + (f"[다시 쓰기] {note}\n\n" if note else "") + "이제 JSON 으로 씁니다.")


def _piece_issues(t: str, kind: str, *, leader_texts: list[str], next_q: str, sub_names: list[str], persona: str | None) -> list[str]:
    """넘어가는 턴의 한 토막(closing | bridge)의 결함 — 사례 안 턴과 같은 검사에 넘김말의 것(역량 이름 · 다음 질문 미리 말하기)을 더한다.
    보기 베낌은 받는 말(closing)에서만 본다(P28-2: 이음말의 흔한 틀은 대상이 아니다)."""
    from diag_project.services import coach_s1 as S1
    from diag_project.services.leak_lexicon import find_leaks
    from diag_project.services.persona_register import register_violations
    out: list[str] = []
    if not t:
        return ["empty"]
    if C.has_question(t):
        out.append("question")
    if register_violations(persona, t, scope="all"):
        out.append("register")
    if find_leaks(t, list(leader_texts or []), strict=True):
        out.append("leak")
    if any(n and n in t for n in (sub_names or [])):
        out.append("sub_name")
    if C.crit_words(t, leader_texts):
        out.append("crit_word")
    if _state_talk(t):
        out.append("state_talk")
    if coach_self(t, leader_texts):
        out.append("recv_self")
    if C.mark_leak(t, leader_texts):
        out.append("mark")
    if broken_end(t):
        out.append("broken_end")
    if hon_thing(t) or noun_hon(t):
        out.append("hon")
    if kind == "closing":
        if example_copy(t, leader_texts):
            out.append("example_copy")
        if lack_echo(t):
            out.append("recv_lack")
        if recv_evals(t, leader_texts):
            out.append("recv_eval")
    elif S1.bridge_ahead(t, next_q, leader_texts) == "repeat":      # 넘김말이 다음 질문을 미리 말했다
        out.append("ahead")
    return out


def bridge_piece_issues(closing: str, bridge: str, *, leader_texts: list[str], next_q: str, sub_names: list[str], persona: str | None) -> tuple[list[str], list[str]]:
    """(closing 의 결함, bridge 의 결함)."""
    kw = dict(leader_texts=leader_texts, next_q=next_q, sub_names=sub_names, persona=persona)
    return _piece_issues(closing, "closing", **kw), _piece_issues(bridge, "bridge", **kw)


def _salvage(piece: str, kind: str, **kw) -> str:
    """걸린 토막에서 깨끗한 문장만 남긴다 — 남는 것이 없으면 빈 문자열."""
    kept = [x.strip() for x in split_sentences(piece or "") if x.strip() and not _piece_issues(x.strip(), kind, **kw)]
    return " ".join(kept if kind == "closing" else kept[:1]).strip()


async def render_bridge(llm, *, case: list[tuple[str, str]], next_q: str, persona_name: str | None, coach_said: list[str] | None,
                        sub_names: list[str] | None, trace: list | None, meta: dict, q_lead: str | None, chapter: str | None = None,
                        n_link: int = 0, prev_link: bool = False) -> tuple[str | None, str]:
    """넘어가는 턴 — [마지막 답을 짧게 받는 말] + [이음말 — 주제가 크게 바뀔 때만, 영역에 두 번까지(link_turn)] + 사전 질문(코드가 붙인다).
    n_link — 이 영역의 넘어가는 턴에서 이미 쓴 이음말의 수 · prev_link — 바로 앞 넘어가는 턴에 이음말이 있었는가.
    걸리면 한 번 다시 쓴다. 그래도 남은 토막은 ① 두 번 쓴 것 가운데 깨끗한 쪽 ② 걸린 문장만 뺀 것 ③ 정해진 말(받는 말 → 짧은 호응 · 이음말 → 뺀다) 차례로 쓴다.
    고정 문장 '그러면 다음 이야기로 넘어가겠습니다'는 사례가 없다는 답이 세 번 이어진 뒤에만 나간다."""
    from diag_project.services import coach_s1 as S1
    persona = C.formal_alias(persona_name)
    reg = "formal" if _formal(persona_name) else "polite"
    leader_texts = [t for r, t in case if r == "user"]
    question = S1.with_lead(q_lead, (next_q or "").strip())
    meta.update({"p28": 1, "question": (next_q or "").strip()})
    link_on = link_turn(n_link, prev_link, q_lead)
    meta["link_ok"] = 1 if link_on else 0      # 이음말을 써도 되는 자리였는가(썼는지는 link)
    if hard_hint(leader_texts[-1] if leader_texts else "", coach_said, chapter=chapter, case=case):
        meta["hard"] = 1

    def _out(closing: str, bridge: str, how: str) -> tuple[str | None, str]:
        meta["closing"], meta["bridge"], meta["link"] = closing, bridge, 1 if bridge else 0
        return " ".join(x for x in (closing, bridge, question) if x).strip(), how
    if leader_texts and all(C.none_only(t) for t in leader_texts):
        # 사례가 없다고만 한 이야기에서 넘어가는 턴 — 받을 내용이 없다. 모델을 부르지 않는다: 짧은 호응 + 넘어간다는 말 + 다음 여는 질문
        meta["no_case_fixed"] = 1
        if len(leader_texts) > NONE_MAX:      # 세 번 물었고 세 번 다 없다고 했다 — 받아들이는 고정 문장
            return _out(C.pick_ack(persona, coach_said, before=NONE_BRIDGE[reg]), NONE_BRIDGE[reg], "fixed:none")
        return _out(C.pick_ack(persona, coach_said, before=""), "", "fixed:none_short")
    system = bridge_system(persona)
    kw = dict(leader_texts=leader_texts, next_q=next_q, sub_names=list(sub_names or []), persona=persona)
    note, why, tries = None, "empty", []
    for attempt in (0, 1):
        try:
            o = await S1._call(llm, system, bridge_user(case, next_q, coach_said, note, chapter=chapter, link=link_on), "coach_s1_bridge")
        except Exception as e:  # noqa: BLE001
            logger.warning("coach s5 bridge failed: %s", e)
            why = "error"
            continue
        closing = C.clean(str((o or {}).get("closing") or "")).strip()
        bridge = C.clean(str((o or {}).get("bridge") or "")).strip() if link_on else ""      # 이음말 없이 가는 턴에 모델이 썼어도 쓰지 않는다
        if closing:
            closing = fit_receive(closing, last_answer=leader_texts[-1] if leader_texts else "", persona_name=persona, coach_said=coach_said, meta=meta, before=bridge,
                                  in_case=in_story(leader_texts))
        if not o or (not closing and not bridge):
            why, note = "parse", BRIDGE_NOTES["parse"]
            if attempt == 0:
                meta["rewrite"] = why
            continue
        c_iss, b_iss = _piece_issues(closing, "closing", **kw), (_piece_issues(bridge, "bridge", **kw) if bridge else [])      # 이음말은 비어 있어도 된다
        tries.append((closing, bridge, c_iss, b_iss))
        if not c_iss and not b_iss:
            return _out(closing, bridge, "llm_retry" if attempt else "llm")
        if trace is not None:
            trace.append(["coach_s1_bridge", f"{'left' if attempt else 'rewrite'}:{'+'.join(c_iss + b_iss)}", f"{closing} / {bridge}"[:200]])
        if attempt == 0:
            note = " ".join(dict.fromkeys(BRIDGE_NOTES.get(i, "") for i in c_iss + b_iss if BRIDGE_NOTES.get(i)))
            if "crit_word" in c_iss + b_iss:
                note = note.replace("{w}", ", ".join(C.crit_words(f"{closing} {bridge}", leader_texts)[:3]))
            meta["rewrite"] = "+".join(c_iss + b_iss)
    if not tries:
        return None, f"miss:{why}"
    return _bridge_settle(tries, "llm_retry" if len(tries) > 1 else "llm_first", meta, persona, reg, coach_said, _out, kw)


def _bridge_settle(tries: list[tuple], how: str, meta: dict, persona: str | None, reg: str, coach_said: list[str] | None, out, kw: dict) -> tuple[str | None, str]:
    """다시 쓴 뒤에도 걸린 토막이 있다 — 토막마다 ① 나중에 쓴 것부터 깨끗한 것 ② 걸린 문장만 뺀 것 ③ 정해진 말."""
    def _pick(idx: int, kind: str) -> tuple[str, str]:
        for t in reversed(tries):
            if not t[idx + 2]:
                return t[idx], ("" if t is tries[-1] else "first")
        for t in reversed(tries):
            kept = _salvage(t[idx], kind, **kw)
            if kept:
                return kept, "part"
        return "", "swap"
    bridge, b_how = _pick(1, "bridge")
    if b_how == "swap":
        meta["bridge_swap"] = "+".join(tries[-1][3])
        bridge = ""      # (P29-1 C-10) 정해 둔 이음말로 바꾸지 않고 뺀다 — 받는 말 뒤에 질문이 바로 이어진다
    elif b_how:
        meta["bridge_kept"] = b_how
    closing, c_how = _pick(0, "closing")
    if c_how == "swap":
        meta["closing_swap"] = "+".join(tries[-1][2])
        _la = (kw.get("leader_texts") or [""])[-1]
        closing = ack_for(persona, coach_said, lack=no_follow(_la), before=bridge, answer=_la, in_case=in_story(kw.get("leader_texts")))
    elif c_how:
        meta["closing_kept"] = c_how
    return out(closing, bridge, how)


# ── (P29-5 2) 여는 질문 문안이 이 영역에서 이미 나갔는가 ─────────────────────────────────────────────────────────────
OPENER_USED_RATIO = 0.75      # 문안의 내용 낱말 가운데 이만큼이 한 질문에 들어 있으면 나간 문안이다(끝맺음은 코치마다 달라진다). p293l·p294e: 나간 것 0.80 이상, 나가지 않은 것 0.60 이하


def opener_rows(key: str | None) -> list[str]:
    """하위역량의 여는 질문 문안 — 넓힌 문안(있으면) · 사전 문안 둘."""
    from diag_project.data.competencies import WIDE_ANCHOR_QUESTIONS_S5 as W, get_anchor_questions
    from diag_project.services.output_guard import strip_frame_lead
    return [x for x in dict.fromkeys(strip_frame_lead(q) for q in ([W[key]] if key in W else []) + (get_anchor_questions(key) if key else [])) if x]


def opener_used(row: str, questions: list[str] | None) -> bool:
    from diag_project.services.output_guard import anchor_overlap
    return any(anchor_overlap(q, row) >= OPENER_USED_RATIO * max(1, anchor_overlap(row, row)) for q in (questions or []))


# ── 사례가 없다고 할 때 — 세 번까지 묻고 넘어간다 ──────────────────────────────────────────────────────────────
#   ① 넓힌 첫 질문(또는 문안 1) → 없다 → ② 다른 장면의 대체 질문 → 없다 → ③ 시기를 넓힌 질문 → 없다 → 받아들이고 다음으로.
NONE_STEP2 = {"formal": "그럴 수 있습니다. 그러면 조금 다른 장면으로 여쭙겠습니다.", "polite": "그럴 수 있어요. 그러면 조금 다른 장면으로 여쭤볼게요."}
NONE_STEP3 = {"formal": "네, 알겠습니다. 최근 일이 아니어도 좋습니다. 예전 일 가운데에서라도 {scene} 경험이 떠오르시면 들려주시겠습니까?",
              "polite": "네, 알겠어요. 최근 일이 아니어도 좋아요. 예전 일 가운데에서라도 {scene} 경험이 떠오르시면 들려주시겠어요?"}
NONE_MAX = 2      # 첫 질문 뒤에 더 묻는 횟수(② · ③)


def none_step_text(n: int, persona_name: str | None, *, alt_question: str, scene: str) -> str:
    """n — 이 하위역량에서 이미 더 물은 횟수(0 이면 ②, 1 이면 ③)."""
    reg = "formal" if _formal(persona_name) else "polite"
    if n <= 0:
        return f"{NONE_STEP2[reg]} {alt_question}".strip()
    return NONE_STEP3[reg].format(scene=scene)


# (P28-2) 앞 절('앞에서 들려주신 일 말고' 류)이 붙은 여는 질문의 답 — 리더가 앞의 일을 가리켜 그것뿐이라고 했는가.
#   그렇게 말했을 때만 앞의 그 일을 받아들인다(P26-9). 그냥 없다고 한 답은 사례 없음 세 단계로 간다(p281: 공감 칸에서 세 단계가 나가지 않았다).
_ONLY_THAT_RE = re.compile(
    r"(?:아까|앞에서|앞서|방금|이미|먼저)[^.?!]{0,24}?(?:말고는|말곤|외에는|외엔|밖에|뿐|전부|다입니다|다예요)"
    r"|(?:말씀드린|말한|얘기한|이야기한|들려드린)\s*(?:그\s*)?(?:것|게|일|건|사례)[^.?!]{0,8}?(?:말고는|말곤|외에는|외엔|밖에|뿐|전부|다입니다|다예요)"
    r"|(?:그\s*일|그것|그게|그거|그\s*건|그\s*한\s*번|그때\s*일|그\s*사례)(?:이|가)?\s*(?:뿐|밖에|전부|다입니다|다예요|말고는|말곤|외에는|외엔)")


def only_that(answer: str | None) -> bool:
    """리더의 답이 앞에서 말한 일을 가리켜 그것뿐이라고 했는가('아까 말씀드린 것 말고는 없습니다' · '그 일이 전부입니다')."""
    return bool(_ONLY_THAT_RE.search(re.sub(r"\s+", " ", answer or "")))


# 같은 답이 한 번 더 들어왔을 때 — 종전 문구("앞에서 하신 이야기와 같습니다. 다시 여쭙니다.")를 부드럽게
REPEAT_NOTICE = {"formal": "방금 답과 같은 내용이 한 번 더 들어온 것 같습니다. 다시 여쭙겠습니다."}


def repeat_notice(persona_name: str | None) -> str | None:
    """합쇼체 코치(Lucas·Jessica·Daniel)의 부드러운 문구 — 해요체 코치는 종전 문구를 그대로 쓴다(None)."""
    return REPEAT_NOTICE["formal"] if _formal(persona_name) else None


# ── (2026-12-18 P30-1) 시간대 인사 · 평소 방식으로 답한 여는 답 · '하나만 더'의 대상 · 쉬어 가기 뒤 ─────────────────────────────────
# 6) 시간대는 05~11 아침 · 11~14 점심 · 14~18 오후 · 18~21 저녁 · 21~05 늦은 시간(한국 시각 — time_greeting 이 정한다).
#    식사를 묻지 않고, 늦은 시간에는 시간대로 안부를 묻지 않는다
GREETINGS = {
    "polite": {"오전": "오늘 아침은 어떻게 시작하셨어요?", "점심": "오늘 오전은 어떻게 보내셨어요?", "오후": "오늘 오후는 어떻게 보내고 계세요?",
               "저녁": "오늘 하루는 어떻게 보내셨어요?", "늦은 시간": "늦은 시간에 시간 내 주셨군요. 오늘 하루는 어떠셨어요?"},
    "formal": {"오전": "오늘 아침은 어떻게 시작하셨습니까?", "점심": "오늘 오전은 어떻게 보내셨습니까?", "오후": "오늘 오후는 어떻게 보내고 계십니까?",
               "저녁": "오늘 하루는 어떻게 보내셨습니까?", "늦은 시간": "늦은 시간에 시간 내 주셨군요. 오늘 하루는 어떠셨습니까?"},
}
# 둘째 잡담 — 식사·시간대·일을 넘겨짚지 않는다
SMALLTALKS = {
    "polite": ("요즘은 어떻게 지내고 계세요?", "쉬는 날에는 주로 어떻게 보내세요?", "요즘 일 말고 즐겨 하시는 게 있으세요?"),
    "formal": ("요즘은 어떻게 지내고 계십니까?", "쉬는 날에는 주로 어떻게 보내십니까?", "요즘 일 말고 즐겨 하시는 것이 있으십니까?"),
}
SMALLTALK_SKIP_EOJEOL = 4      # 첫 안부의 답이 이 어절 수 이하면 둘째 잡담 없이 하는 일을 묻는다


def _reg(persona_name: str | None) -> str:
    return "formal" if _formal(persona_name) else "polite"


def greeting(part: str | None, persona_name: str | None) -> str:
    return GREETINGS[_reg(persona_name)].get(part or "") or GREETINGS[_reg(persona_name)]["저녁"]


def smalltalk(persona_name: str | None, variant: int = 0) -> str:
    rows = SMALLTALKS[_reg(persona_name)]
    return rows[int(variant) % len(rows)]


def skip_smalltalk(answer: str | None) -> bool:
    return len((answer or "").split()) <= SMALLTALK_SKIP_EOJEOL


def smalltalk_skipped(msgs: list) -> int:
    """첫 안부의 답이 짧아 둘째 잡담 없이 하는 일을 물은 세션이면 1(라포 턴 수를 한 칸 당긴다), 아니면 0. msgs — 시간순.
    종전 순서는 이름 · 안부의 답 · 잡담의 답 뒤에 하는 일을 묻는다(리더 답 셋) — 건너뛴 세션은 그 앞의 리더 답이 둘이다."""
    if not C.s5_on():
        return 0
    role = lambda m: getattr(m.role, "value", m.role)      # noqa: E731
    k = next((i for i, m in enumerate(msgs or []) if role(m) == "model" and m.probe_type_used == "ROLE_ASK"), None)
    return 1 if (k is not None and sum(1 for m in msgs[:k] if role(m) == "user") == 2) else 0


# 7) 여는 질문에 한 일을 말했지만 특정한 한 번이 아닌 답 — 사례 없음이 아니다. 같은 하위역량에서 그 가운데 한 번을 묻는다(세 단계 횟수에 세지 않는다)
USUAL_ASKS = {
    "polite": ("평소 그렇게 해 오셨군요. 그 가운데 기억나는 한 번을 들려주시겠어요?", "늘 그렇게 하고 계시는군요. 그 가운데 가장 최근에 있었던 한 번은 어떤 일이었어요?"),
    "formal": ("평소 그렇게 해 오셨군요. 그 가운데 기억나는 한 번을 들려주시겠습니까?", "늘 그렇게 하고 계시는군요. 그 가운데 가장 최근에 있었던 한 번은 어떤 일이었습니까?"),
}


def usual_way(judged: dict | None, answer: str | None) -> bool:
    """여는 답이 평소의 방식을 말한 것인가 — 칸 판정이 특정한 일이 아니라고 했지만(incident=false) 한 일 칸은 비어 있지 않고, 없다는 답도 아닐 때."""
    j = judged or {}
    if j.get("error") or j.get("no_case") or j.get("incident") is not False or C.none_only(answer):
        return False
    return (((j.get("slots") or {}).get("action") or {}).get("status")) in ("partial", "filled")


def usual_ask(persona_name: str | None, coach_said: list[str] | None = None) -> str:
    rows = USUAL_ASKS[_reg(persona_name)]
    return next((r for r in rows if not any(r in (t or "") for t in coach_said or [])), rows[0])


# 8) '하나만 더'의 대상 — 분석에서 미확인이거나 낮게 나올 하위역량
DEEP_TURNS = 4      # 이만큼 물었거나 깊은 사례로 연 하위역량은 고르지 않는다
_PLAN_RE = re.compile(r"(?:려고|려|기로|자고|도록)\s*(?:했|하였|합니다|하고\s*있|계획|생각|마음)|계획(?:한|했|하고|입니다|이)|할\s*(?:예정|생각|계획)|예정(?:입니다|이)")


# (P30-3 1) 계획·의도로 맺은 문장 — '…하려고 합니다 · …할 계획입니다 · …하려고 했습니다 · …하려고 계획한 적이 있습니다'. '-기로 했습니다'(정한 일)는 아니다
_PLAN_END_RE = re.compile(r"(?:(?<!않으)(?:려고\s*|려\s+)(?:했습니다|했어요|합니다|해요|하고\s*있습니다|하고\s*있어요|하는\s*중입니다|계획한\s*적이\s*있습니다|계획했습니다|계획하고\s*있습니다)|계획(?:입니다|이에요|이었습니다|이었어요)|[가-힣]\s*(?:예정|생각)(?:입니다|이에요))[.\s]*$")


def plan_answer(answer: str | None) -> bool:
    """(P30-3 1) 계획·의도로만 답했는가 — 하려고 한다 · 할 계획이다 · 하려고 했다는 말이 있고, 실제로 한 일을 말한 절은 없다(없다고만 한 답은 아니다)."""
    sents = C._answer_sents(answer)
    if not sents or no_follow(answer) or not any(_PLAN_END_RE.search(x) for x in sents):
        return False
    rest = [x for x in sents if not _PLAN_END_RE.search(x)]      # 계획으로 맺은 문장은 앞 절까지 계획이다('…부터 시작하게 하고, … 넓히려고 했습니다')
    # 나머지 문장이 한 일로 맺었으면('…맡기고, …말해 주고 있습니다 · …물어봤어요') 계획뿐인 답이 아니다 — 상대가 주어인 문장과 없다는 문장은 한 일이 아니다
    return not done_deeds(rest) and not any(C._S5_DEED_END_RE.search(x) and not _lackish(x) and not (_OTHER_SUBJ_RE.search(x) and not _LEADER_SUBJ_RE.search(x))
                                            for x in rest)


def done_deeds(answers: list[str] | None) -> list[str]:
    """리더가 실제로 한 일을 말한 절 — 하려고 한 것·하기로 한 것(계획·의도)은 뺀다."""
    return [d for a in (answers or []) for d in own_deeds(a) if not _PLAN_RE.search(d) and not re.match(r"^(?:했|하였)(?:습니다|어요|고|는데|지만)?[.\s]*$", d)]      # '넓히려고 했습니다'의 잘린 끝


def final_rank(row: dict) -> int | None:
    """row = {sub, turns, deep, said_none, spent, strong, answers, tails, retold}. 작을수록 먼저 묻는다. None 이면 고르지 않는다.
    (P30-3 4) 꼬리 질문을 둘 쓴 사례의 하위역량(tails ≥ 2 — 이미 두 번 더 물었다)과 리더가 앞의 이야기를 되풀이해 답한 하위역량(retold)은 고르지 않는다.
    0 근거 문장이 하나도 거름을 통과하지 못함 · 1 한 일이 없이 계획·의도뿐 · 2 그 하위역량으로 연 사례가 강한 근거로 잡히지 않음 · 3 꼬리 질문 하나로 닫혀 한 일이 하나뿐."""
    from diag_project.services.case_match import _told_sents
    if row.get("said_none") or row.get("spent") or row.get("deep") or int(row.get("turns") or 0) >= DEEP_TURNS:
        return None
    if int(row.get("tails") or 0) >= 2 or row.get("retold"):
        return None
    answers = [a for a in row.get("answers") or [] if a]
    if not any(_told_sents(a) for a in answers):
        return 0
    deeds = done_deeds(answers)
    if not deeds:
        return 1
    if not row.get("strong"):
        return 2
    return 3 if (len(deeds) == 1 and int(row.get("turns") or 0) <= 2) else None


def final_target(rows: list[dict]) -> tuple[str | None, list[list]]:
    """(물을 하위역량 | None, 기록 [[하위역량, 순위]]) — 순위가 같으면 리더 턴이 적은 것, 그래도 같으면 정의 순서의 앞쪽."""
    ranked = [(final_rank(r), int(r.get("turns") or 0), i, r["sub"]) for i, r in enumerate(rows or [])]
    ok = [x for x in ranked if x[0] is not None]
    return (min(ok)[3] if ok else None), [[x[3], x[0]] for x in ranked]


def final_lead_kind(rank: int | None, last_sub: str | None, sub: str | None) -> str | None:
    """(2026-12-18 P30-5 1) '하나만 더'의 문안 앞에 다른 때의 일을 청하는 절을 붙일 것인가 — 이미 사례를 들은 하위역량일 때만.
    rank = final_rank 의 순위. 1 이상이면 그 하위역량으로 연 사례에서 근거 문장을 들었다(사례를 들음). 0 은 하나도 듣지 못함, None 은 고르지 않은 하위역량 — 붙이지 않는다.
    last_sub = 이 영역에서 바로 앞에 닫힌 사례를 연 하위역량. 같으면 recent('방금 들려주신 일 말고'), 다르면 earlier('앞에서 들려주신 일 말고')."""
    if not rank or not sub:
        return None
    return "recent" if last_sub == sub else "earlier"


def final_only(answer: str | None) -> bool:
    """(P30-5 1) 다른 때의 일을 청한 '하나만 더'에 '그 일뿐입니다'라고만 한 짧은 답인가 — 없다는 답으로 보고 그대로 마무리한다.
    길이는 없다는 답의 결정론 판별(bei_engine.is_no_case_text)과 같이 40자 안 — 그 일 말고 다른 일을 길게 들려준 답은 아니다."""
    t = re.sub(r"\s+", "", answer or "")
    return bool(t) and len(t) <= 40 and only_that(answer)


def ask_only(coach_turn: str | None) -> str:
    """(P30-1 9) 쉬어 가기 뒤 이어 가는 턴 — 질문 앞의 받는 말·건너가는 말을 떼고 질문만. 질문이 없거나 여러 줄 턴이면 그대로 둔다."""
    t = (coach_turn or "").strip()
    if not t or "\n" in t:
        return t
    sents = [x.strip() for x in split_sentences(t) if x.strip()]
    k = next((i for i, x in enumerate(sents) if C.is_question(x)), None)
    return " ".join(sents[k:]) if k else t
