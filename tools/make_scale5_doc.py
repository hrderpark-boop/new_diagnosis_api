#!/usr/bin/env python
"""(2026-12-10 P26-1) 5점 척도 기준 문장 26개 × 1.0~5.0 을 한 파일로 — docs/criteria_5scale_2026-12.md 를 코드(data/scale5.py)에서 뽑아 쓴다.
문장을 고치면 코드를 고치고 이 스크립트를 다시 돌린다(문서를 손으로 고치지 않는다). LLM 호출 없음.
용법: python tools/make_scale5_doc.py [--check] [--also <경로>]
  --check        파일이 코드와 글자까지 같은지만 확인(다르면 종료 코드 1)
  --also <경로>  같은 내용을 그 경로에도 쓴다(검토용 사본). --check 와 함께 주면 그 사본도 확인한다
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "criteria_5scale_2026-12.md"


def build() -> str:
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    from diag_project.data import scale5 as S
    from diag_project.services import scoring as SC
    by_type: dict[str, list[str]] = {}
    for sub, t in S.SUB_TYPES.items():
        by_type.setdefault(t, []).append(sub)
    L = [
        "# 채점 기준 5점 척도 — 26개 하위역량 × 1.0~5.0 (2026-12-10, P26-2·P26-3 판정 반영)",
        "",
        "이 파일은 `diag_project/data/scale5.py` 에서 뽑아 만든다(`python tools/make_scale5_doc.py`). 문장은 코드와 글자가 같다.",
        f"`FM_SCALE5=1` 경로에서만 쓰인다. 기준 문장 버전 `{S.SCALE5_VERSION}`.",
        "",
        "## 공통 틀 (사용자 결정 2026-12-10)",
        "",
        "| 점수 | 이름표 | 뜻 |",
        "|---|---|---|",
        f"| 1.0 | {SC.LEVEL_LABELS_S5[1]} | 사례가 확인되지 않음, 또는 기본 행동이 보이지 않음 |",
        "| 1.5 | | 기본 행동 하나가 확인됨 |",
        f"| 2.0 | {SC.LEVEL_LABELS_S5[2]} | 기본 행동을 수행함 |",
        "| 2.5 | | 스스로 되풀이해 하고 있으나 본인이 만든 기준·방식은 발화에 없음 |",
        f"| 3.0 | {SC.LEVEL_LABELS_S5[3]} | 리더가 기준이나 방식을 직접 만들었고 실제로 적용해 봄(한 번이어도 됨). 팀원에게 넓히려는 행동은 발화에 없음 |",
        "| 3.5 | | 그 기준·방식을 팀의 것으로 만들려는 행동(공유·설명·설득·시범 적용·점검 가운데 하나 이상)이 발화에 있음. 팀이 그 방식을 받아들여 쓰게 됐는지는 발화에 없음 |",
        f"| 4.0 | {SC.LEVEL_LABELS_S5[4]} | 팀의 방식으로 자리 잡음(종전 3.0 문장 글자 그대로). 팀이 그 방식을 받아들여 쓰게 된 것이 발화에 있으면 충분(팀이 그렇게 하기로 함, 회의·점검·업무가 그 방식으로 진행됨 가운데 하나). 기간이나 '계속'의 증거는 요구하지 않음 |",
        "| 4.5 | | 팀 밖으로 나감 — 다른 부서가 실제로 씀(운영 여부 무관) 또는 한두 부서의 공식 제도. 결과 전달에 그치면 4.0 |",
        f"| 5.0 | {SC.LEVEL_LABELS_S5[5]} | 공식 제도, 세 부서 이상 또는 전사 |",
        "",
        "- '노력함'은 판정 낱말로 쓰지 않는다. 위의 행동이 발화에 있는지로만 판정한다.",
        "- 4.5·5.0 에는 그 방식의 출발에 리더 본인의 행동(제안·설계)이 발화에 있어야 한다. 없으면 팀 안 근거로만 판정한다.",
        "- 리더가 기준·절차를 제안해 팀의 방식이 된 것은 4.0 의 충분조건이다.",
        f"- 이름표: 자기관리 셋과 신뢰형성·동기부여·공감은 '{SC.LEVEL_LABELS_S5_OWN[4]}' / '{SC.LEVEL_LABELS_S5_OWN[5]}'. 나머지는 위 공통 이름표(디지털 포함).",
        "- 1.0 문장은 역량 정의서(`data/competencies.py`)의 Lv.1 서술이다.",
        f"- 팀원을 상대로 하는 일곱({', '.join(s for s in S.SUB_TYPES if s in S.TEAM_FACING_SUBS)}): 3.0 = 직접 만든 기준·방식을 한 사람 또는 한 건에 적용, "
        "3.5 = 두 사람 이상 또는 두 번 이상 적용했거나 팀에 기준으로 알림(팀의 정해진 방식이 됐는지는 발화에 없음).",
        "- 낱말: '일부 부서' = 팀 밖 한두 부서, '여러 부서' = 세 부서 이상 또는 전사 공식. '한두 사람' = 1~2명, '여러 사람' = 3명 이상 또는 팀 전체.",
        "- 4.5 표시의 근거는 4.0 의 근거와 다른 행동이어야 한다(한 행동을 두 번 세지 않는다). 예외: 그 한 행동이 처음부터 팀 밖을 포함한 것(부서 간 절차를 만들어 다른 부서가 실제로 씀)이면 4.0 은 충족된 것으로 본다.",
        "- 변화관리는 받아들여져야 하는 것이 변화 추진 방식이 아니라 변화 자체다 — 4.0 은 대상자들(팀)이 바뀐 방식을 쓰게 된 것, 4.5 는 변화의 대상이 팀 밖인 것.",
        "- 팀 안에서 자리 잡은 것은 4.0 이 상한이라는 말은 5.0 을 두고 하는 말이다 — 비전·디지털의 4.5(팀 안 조건)와 자기관리 셋·신뢰형성·동기부여·공감의 4.5·5.0 은 그 항목의 문장을 따른다.",
        "",
        "## 유형",
        "",
    ]
    notes = {
        "spread": "위 공통 틀.",
        "repeat3": "3.0 = 그 행동을 반복해서 했거나, 기준·방식을 만들어 적용. 나머지는 공통 틀.",
        "best": "2.5 는 공통 틀. 3.0 = 신뢰형성·공감은 종전 3.0 문장, 동기부여는 공통 틀. 3.5 = 그 행동을 되풀이해(여러 번 또는 여러 사람에게) 실천하고 있으나 주기·기록은 드러나지 않음. "
                "4.0 = 본인의 방식이 구체적으로 세워져 실천 중(주기·기록), 4.5·5.0 = 그로 인한 상대의 변화. 팀 밖 확산을 보지 않는다.",
        "self": "종전 문장 그대로(자기인식 3.5·4.0 은 '둘 다'로 읽히지 않게 정리). 4.0 = 주기·구체가 드러나는 실천, 4.5·5.0 = 그로 인한 주변의 긍정적 변화.",
        "defn": "3.0·3.5 는 공통 틀, 4.0 = 종전 3.0 문장(그 행동이 팀의 계획·과제에 반영된 것이 발화에 있으면 충분), 4.5 = 종전 3.5·4.0·4.5 를 합침"
                "(비전은 방향을 다시 정함 + 목표·기준·평가를 고침, 둘 다), 5.0 = 역량 정의서 최고 단계 서술 글자 그대로.",
        "exec": "한 줄기 — 2.5 = 되풀이해 추진하나 장애 대응 사례 없음, 3.0 = 장애에 직접 대응했으나 목표를 그대로 달성하지는 못함, 3.5 = 장애를 치웠고 일정이나 범위를 조정해 목표 달성, "
                "4.0 = 종전 3.0 문장(장애를 치우고 목표 달성), 4.5 = 종전 3.5·4.0·4.5 를 합침(팀 밖 이해관계자 = 사내 다른 부서·상위 조직, 이해가 엇갈리는 외부 상대. 구매·섭외·계약은 4.0), 5.0 그대로.",
        "digital": "3.0 = 도구와 쓰는 방식을 직접 정해 써 봄, 3.5 = 팀이 쓰게 하려는 행동, 4.0 = 팀의 일하는 방식이 바뀌어 정착, 4.5 = 자동화(팀 안 포함)·다른 부서로 넓힘·한두 부서의 공식 기준, 5.0 그대로.",
    }
    for t, label in S.TYPE_LABELS.items():
        subs = by_type.get(t) or []
        L.append(f"- {label}({len(subs)}개 — {', '.join(subs)}): {notes[t]}")
    if S.PROVISIONAL_SUBS:
        L += ["", f"사용자 확인 전: {', '.join(sorted(S.PROVISIONAL_SUBS))}."]
    L.append("")
    for cv in F.values():
        inds = [ind["name"] for ind in cv["indicators"].values() if ind["name"] in S.CRITERIA]
        if not inds:
            continue
        L += ["", f"## {cv['name']}", ""]
        for sub in inds:
            L += [f"### {sub}", "", f"유형: {S.TYPE_LABELS[S.SUB_TYPES[sub]]}", "", "| 점수 | 기준 |", "|---|---|"]
            for k in S.LEVELS:
                L.append(f"| {k} | {S.CRITERIA[sub][k]} |")
            L.append("")
    return "\n".join(L).rstrip("\n") + "\n"


def main() -> int:
    args = sys.argv[1:]
    also = Path(args[args.index("--also") + 1]) if "--also" in args else None
    text = build()
    targets = [OUT] + ([also] if also else [])
    if "--check" in args:
        bad = [str(p) for p in targets if not p.exists() or p.read_text(encoding="utf-8") != text]
        if bad:
            print("문서가 코드와 다르다:", ", ".join(bad))
            return 1
        print(f"문서 = 코드 (글자 일치, {len(text)}자, {len(targets)}개 파일)")
        return 0
    for p in targets:
        p.write_text(text, encoding="utf-8")
        print("씀 →", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
