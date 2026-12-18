"""(2026-12-16 P29-6) 물음 둘을 줄일 때 리더가 한 일을 묻는 쪽을 남긴다 · 꼬리 질문은 열린 꼴 · 이어진 횟수에서 없다는 답의 짧은 호응을 뺀다."""
import sys

import pytest

from diag_project.services import coach_s5 as S
from tests.test_p28_1 import ROOT


@pytest.mark.parametrize("q,formal,want", [
    # 앞은 상대의 말, 뒤는 리더가 한 일 → 뒤
    ("쉬는 시간에 안부를 물으셨을 때, 막내 직원은 무엇이라고 답했고 그 답을 듣고 나서 리더님은 무엇을 바꾸셨습니까?", True, "그 답을 듣고 나서 리더님은 무엇을 바꾸셨습니까?"),
    ("그때 담당자는 뭐라고 했고 어떻게 하셨어요?", False, "그래서 리더님은 어떻게 하셨어요?"),
    ("담당자는 뭐라고 했습니까? 그 뒤에 노선은 어떻게 바꾸셨습니까?", True, "그 뒤에 노선은 어떻게 바꾸셨습니까?"),
    ("그때 담당자가 무엇이라고 했는지, 리더님은 무엇부터 챙기셨는지 들려주시겠습니까?", True, "리더님은 무엇부터 챙기셨는지 들려주시겠습니까?"),
    ("두 분은 무엇이라고 하셨고, 리더님은 무엇부터 챙기셨습니까?", True, "리더님은 무엇부터 챙기셨습니까?"),
    # 앞이 리더가 한 일 → 앞
    ("그 노선을 어떻게 나누셨고 직원들은 뭐라고 했습니까?", True, "그 노선을 어떻게 나누셨습니까?"),
    ("직원들이 해 본 일은 어떻게 파악하셨고, 담당은 어떻게 정하셨어요?", False, "직원들이 해 본 일은 어떻게 파악하셨어요?"),
    ("그때 무슨 말부터 전하시고, 순서는 어떻게 정하셨습니까?", True, "그때 무슨 말부터 전하셨습니까?"),
    ("그 표를 지금은 어떻게 쓰고 계시고, 언제부터 그렇게 쓰셨습니까?", True, "그 표를 지금은 어떻게 쓰고 계십니까?"),
    # 둘 다 아니면 앞
    ("그 일은 어떻게 시작됐고, 두 분은 각각 어떤 입장이었어요?", False, "그 일은 어떻게 시작됐어요?"),
    # 앞 물음 없이는 뒤가 서지 못하면 앞
    ("가장 최근에 푼 건은 어떤 일이었고 그때 이야기는 어떻게 들으며 정리하셨습니까?", True, "가장 최근에 푼 건은 어떤 일이었습니까?"),
    ("그런 일이 있었는지, 있었다면 어떻게 하셨는지 들려주시겠어요?", False, "그런 일이 있었는지 들려주시겠어요?"),
    ("먼저 맡아야 한다고 보신 부분은 무엇이었고 어떻게 골라 두셨습니까?", True, "먼저 맡아야 한다고 보신 부분은 어떻게 골라 두셨습니까?"),
    # 물음이 하나면 그대로
    ("그 표를 본 직원들은 뭐라고 하던가요?", False, "그 표를 본 직원들은 뭐라고 하던가요?"),
    ("직원들은 뭐라고 하고 있었습니까?", True, "직원들은 뭐라고 하고 있었습니까?"),
])
def test_p296_trim_keeps_the_question_about_what_the_leader_did(q, formal, want):
    assert S.trim_second(q, formal) == want


def test_p296_tail_questions_are_open():
    # (2026-12-18 P30-4 1) '꼬리 질문은 있었는지를 묻지 않는다'를 되돌렸다 — 무엇을·어떻게는 리더가 했다고 말한 일을 더 물을 때만, 모르는 일은 있었는지를 묻는다
    for line in (S.TAIL_LINE, S.TAIL_EXEC_LINE, S.TAIL_LAST_LINE, S.TAIL_ONE_LINE):
        assert S._TAIL_FORM in line and line.endswith("\n") and "맺어도 된다" not in line and "있었는지 없었는지를 묻지 않는다" not in line
    assert not hasattr(S, "_TAIL_OPEN") and "리더가 한 일을 묻는 것만 남기고" in S.OUT_LINES


def test_p296_acks_after_no_case_answers_are_left_out_of_the_run():
    sys.path.insert(0, str(ROOT / "tools"))
    import regression_check as RC
    q = "그때 직원들에게는 무엇부터 말씀하셨습니까?"

    def run(answers):
        rows = []
        for i, a in enumerate(answers):
            rows += [{"role": "user", "chapter": "people_management", "content": a},
                     {"t": i, "role": "model", "chapter": "people_management", "instr": "EPISODE_PROBE", "content": f"네, 그러셨군요. {q}", "guard": {"total": 1.0}}]
        return RC.s5_conditions({"status": "completed", "rows": rows})
    told, none = "노선을 낮 시간으로 바꿔 줬습니다.", ("그런 적은 없었습니다.", "기억이 잘 나지 않습니다.", "딱히 떠오르는 일이 없습니다.")
    c = run([told, told, *none])
    assert c["way_run_max"] == 2 and c["way_cnt"]["다"] == 5      # 꼴별 수에는 그대로 센다
    assert run([told, *none, told])["way_run_max"] == 2 and run([told] * 5)["way_run_max"] == 5
