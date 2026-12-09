#!/usr/bin/env python
"""(2026-12-02 P22 B-3) 중간 점수 기준 문장 26개를 한 파일로 — docs/half_level_criteria_2026-12.md 를 코드(data/half_levels.py)에서 뽑아 쓴다.
문장을 고치면 코드를 고치고 이 스크립트를 다시 돌린다(문서를 손으로 고치지 않는다). LLM 호출 없음.
용법: python tools/make_half_level_doc.py [--check]   (--check: 파일이 코드와 같은지만 확인, 다르면 종료 코드 1)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "half_level_criteria_2026-12.md"


def build() -> str:
    from diag_project.data.competencies import COMPETENCY_FRAMEWORK as F
    from diag_project.data import half_levels as H
    L = [
        "# 중간 점수 기준 문장 — 26개 하위역량 (2026-12-03, 사용자 검토용)",
        "",
        "이 파일은 `diag_project/data/half_levels.py` 에서 뽑아 만든다(`python tools/make_half_level_doc.py`). 문장은 코드와 글자가 같다.",
        "`FM_HALF_LEVEL=1` 경로에서만 쓰인다. 성과관리·사람관리 14개의 1.5·2.5·3.5 문장은 채택(2026-12-02), 조직관리·일관리·자기관리 12개는 **임시 채택 — 사용자 검토 전**이다.",
        "",
        "## 공통 틀",
        "",
        "| 점수 | 기준 |",
        "|---|---|",
        f"| 1.5 | {H.HALF_COMMON[1]} |",
        f"| 2.5 | {H.HALF_COMMON[2]} |",
        f"| 3.5 — (가) 확산형 | {H.HALF_COMMON[3]} |",
        "| 4.0 — (가) 확산형 | 시범이나 두 부서 사이의 합의를 넘어 조직의 공식 제도·정책으로 정해지고 여러 부서로 퍼짐(게이트 규칙 9). |",
        f"| 3.5 — (나) 범위 내 최선형 | {H.BEST_COMMON[3]} |",
        f"| 4.0 — (나) 범위 내 최선형 | {H.BEST_COMMON[4]} |",
        "",
        "- (가) 확산형: 그 방식이 팀 밖으로 넓어지는 것이 윗 단계인 하위역량. 3.5 표시의 인용에는 팀 밖 대상이 드러나야 한다.",
        "- (나) 범위 내 최선형: 확산이 어울리지 않는 하위역량 — 자기관리 셋으로 한정한다(사용자 결정 2026-12-03). 규칙 9(팀 밖·공식 제도)를 적용하지 않고, 3.5 표시의 인용에 팀 밖 대상을 요구하지 않는다.",
        "- (나)의 Lv.4 이름표는 'Lv.4 체계적 실천'이다(자기관리 영역의 영역 이름표도). 그 밖의 Lv.4 는 'Lv.4 조직 확산'.",
        "- '넓힌 뒤의 운영'은 넓힌 뒤에도 본인이 계속 맡는 일(진행·집계·점검·보완)이다. 넓히는 과정의 설명·안내·교육은 운영으로 세지 않는다.",
        "- (가)의 4.0 문장은 게이트가 규칙 9 로 판정하는 것을 하위역량별로 풀어 쓴 것이다(게이트 본문에는 싣지 않는다). (나)의 4.0 문장은 게이트 본문에 실린다.",
        # (2026-12-07 P24c) 3.5 를 팀 안에서 보는 하위역량 — 3.5 문장에 팀 밖 조건이 없다
        f"- 3.5 를 팀 안에서 보는 하위역량({' · '.join(sorted(H.HALF3_IN_TEAM_SUBS))} — 검토자 결정 2026-12-07): (가) 확산형이지만 3.5 문장에 팀 밖 조건이 없다. "
        "3.5 표시의 인용에 팀 밖 대상을 요구하지 않는다. 4.0 은 (가)와 같이 게이트 규칙 9 다.",
        "",
        f"## (나) 범위 내 최선형 목록 ({len(H.BEST_IN_SCOPE_SUBS)}개)",
        "",
    ]
    order = [(cv["name"], ind["name"]) for cv in F.values() for ind in cv["indicators"].values()]
    L.append(" · ".join(f"{sub}({ch})" for ch, sub in order if sub in H.BEST_IN_SCOPE_SUBS))
    L += ["", "자기관리 셋(자기인식·회복탄력성·중심성)만 (나)다(사용자 결정 2026-12-03). 2026-12-02 에 함께 넣었던 변화관리·업무분장·전략적 사고는 (가) 확산형으로 되돌렸다 — "
              "변화관리의 3.5·4.0 문장은 사용자가 준 기준이고, 업무분장·전략적 사고는 같은 틀로 다시 썼다(임시 채택).",
          "", "## 확인 필요 — 임의로 정하지 않은 것", ""]
    for sub, why in H.NEEDS_REVIEW_SUBS.items():
        L.append(f"- **{sub}**: {why}")
    L += ["", "혁신적 사고(Lv.4 '제도화')와 그 밖의 성과관리·사람관리·일관리 하위역량은 (가) 확산형으로 두었다.", ""]
    # (2026-12-07 P24c) 검토자 확정으로 고친 기준 — 중간 문장이 기대는 Lv 서술(data/competencies.py)도 함께 적는다
    _td = F["people_management"]["indicators"]["talent_development"]
    _dl = F["work_management"]["indicators"]["digital_literacy"]
    _ex = lambda ind, lv: " / ".join(x.strip("・ ").strip() for x in str(ind["examples"][lv]).split("\n") if x.strip())   # noqa: E731
    L += ["## 2026-12-07 에 고친 기준 (검토자 확정)", "",
          f"- **인재육성 Lv.1 서술**: {_td['levels'][1]}",
          f"- **인재육성 Lv.2 서술**: {_td['levels'][2]} (예: {_ex(_td, 2)})",
          f"- **인재육성 2.5**: {H.half_criteria('인재육성')[2]}",
          f"- **디지털 활용 능력 Lv.3 서술**: {_dl['levels'][3]} (예: {_ex(_dl, 3)})",
          f"- **디지털 활용 능력 3.5**: {H.half_criteria('디지털 활용 능력')[3]}",
          "- 인재육성 Lv.3·3.5·4.0, 디지털 활용 능력 Lv.2·4.0 은 그대로다.", "",
          # (2026-12-09 P24-4) 디지털 활용 능력 2.5 — 새 Lv.3(도입해 팀에 정착)에 맞춘 문장
          "## 2026-12-09 에 고친 기준 (검토자 확정)", "",
          f"- **디지털 활용 능력 2.5**: {H.half_criteria('디지털 활용 능력')[2]}", ""]
    for cv in F.values():
        L += [f"## {cv['name']}", "", "| 하위역량 | 유형 | 1.5 | 2.5 | 3.5 | 4.0 | 상태 |", "|---|---|---|---|---|---|---|"]
        for ind in cv["indicators"].values():
            sub = ind["name"]
            c = H.half_criteria(sub)
            kind = "(나) 범위 내 최선" if H.is_best_in_scope(sub) else ("(가) 확산 · 3.5 는 팀 안" if H.half3_in_team(sub) else "(가) 확산")
            state = "임시 채택 — 사용자 검토 전" if sub in H.PROVISIONAL_SUBS else "채택(4.0 문장은 검토용)"
            if sub in H.NEEDS_REVIEW_SUBS:
                state += " · **확인 필요**"
            L.append(f"| {sub} | {kind} | {c.get(1, '')} | {c.get(2, '')} | {c.get(3, '')} | {H.level4_criterion(sub)} | {state} |")
        L.append("")
    return "\n".join(L).rstrip() + "\n"


def main() -> int:
    text = build()
    if "--check" in sys.argv:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("같음" if ok else "다름 — python tools/make_half_level_doc.py 를 다시 돌릴 것")
        return 0 if ok else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"{OUT} — {len(text.splitlines())}줄")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
