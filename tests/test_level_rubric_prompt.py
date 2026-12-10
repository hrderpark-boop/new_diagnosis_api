"""(2026-10-23, 2번) 레벨 기준 일원화 — 심층분석 프롬프트에 하위역량 루브릭 주입, STEP A 는 근거 충분성만.
캐시 키는 바뀌지 않아야 한다(420f1341 gemini 캐시 보존): 변경 전 산출한 키와 바이트 동일."""
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from diag_project import llm_service as L  # noqa: E402
from diag_project.services.level_gate import GATE_PROMPT_VERSION, _persist_key  # noqa: E402

SUBS = ["비전 제시 및 공유", "전략적 사고", "변화관리(변화지향)", "혁신적 사고"]


def test_rubric_block_has_all_subs_and_levels():
    b = L._build_rubric_block("organization_management", SUBS)
    for s in SUBS:
        assert f"[{s}]" in b
    assert b.count("· Lv.3:") == 4 and "환경 변화 및 데이터를 근거로 전략을 수립" in b      # 전략적 사고 Lv.3 원문
    assert "시장, 고객, 경쟁 데이터를 수집" in b                                             # examples 도 포함
    assert L._build_rubric_block("organization_management", []) == "" and L._build_rubric_block("없는키", SUBS) == ""


def test_prompt_uses_rubric_not_step_a_for_levels():
    src = inspect.getsource(L.GeminiService._analyze_single_competency)
    assert "{_rubric_block}{_role_block}{_focus_block}" in src
    assert "STEP A — 근거 충분성" in src and "하위역량 level 결정에는 쓰지 않는다" in src
    # (2026-12-10 P26-1) 수준의 범위가 변수(_lvr)로 들어간다 — 5점 척도가 꺼져 있으면 "1~4"(만들어진 지시문은 종전과 같다)
    assert "[하위역량 루브릭] 의 그 하위역량 Lv.{_lvr} 서술·예시와 대조" in src and '_lvr = "1~5" if _scale5_on() else "1~4"' in src
    assert "STEP A 루브릭(Lv1 증거 없음~Lv4 시스템화)을 그대로 적용" not in src


def test_cache_keys_unchanged_bytes():
    """변경 전(커밋 5cfed1c) 같은 입력으로 산출한 키. 프롬프트 버전·키 성분을 바꾸면 여기서 깨진다."""
    assert L._ANALYSIS_PROMPT_VERSION == "2026-08-20.v2-e2a" and GATE_PROMPT_VERSION == "2026-11-06.v4-scope"
    ks = L._deep_cache_keys("organization_management", "리더: 테스트 발언", "코치: 안녕\n리더: 테스트 발언",
                            {"전략적 사고", "비전 제시 및 공유"}, 1, provider="gemini")
    assert ks == ["32d6ed9afbc2fc0853093deac6cda2928baf89b738b4de117f9e85b34bb81fa7"]   # (2026-11-05 P4-8) 게이트 버전 성분이 바뀌어 새 키(이전 32d6ed9a…) — 의도된 무효화
    kc = L._deep_cache_keys("organization_management", "리더: 테스트 발언", "코치: 안녕\n리더: 테스트 발언",
                            {"전략적 사고", "비전 제시 및 공유"}, 1, provider="claude")
    # (2026-10-29 P2-4) claude 키는 _DEEP_PROMPT_VERSION_CLAUDE 성분이 더해져 바뀌었다(의도된 변경: 재배치된 프롬프트의 결과는 새 키). gemini 키는 그대로.
    # (2026-12-04 P24-1) _DEEP_PROMPT_VERSION_CLAUDE v6-role-context-register → 새 키(이전 be10157b…) — 담당 업무 맥락·문장 끝 말투 줄이 들어가 의도된 무효화
    # (2026-12-07 P24c) _DEEP_PROMPT_VERSION_CLAUDE v7-talent-digital-criteria → 새 키(이전 a0ae15ba…) — 루브릭의 인재육성·디지털 활용 능력 서술이 바뀌어 의도된 무효화
    assert kc == ["be77fa63b3e0f1d648046e6ea36e5aa788f7492c89d6c7631aae65b3fd9d0ac2"]
    assert _persist_key("organization_management", "전략적 사고", ["발화 A"], 3, "gemini") == \
        "83c443ab3227d1d0406969b1f0004a313355e761feb428ff8582c25584a34a28"   # (2026-11-05 P4-8) 게이트 규칙 6 → 새 키(이전 2c4b011d…)


def test_split_deep_prompt_is_text_preserving():
    """(2026-11-02 P2-4) 캐시 경계 분할은 프롬프트 텍스트를 바꾸지 않는다."""
    from diag_project.llm_service import _split_deep_prompt, _DEEP_SPLIT_LOG, _DEEP_SPLIT_ACC
    p = "머리\n역량 블록\n" + _DEEP_SPLIT_LOG + " (맥락)]\n로그 본문\n\n" + _DEEP_SPLIT_ACC + "\n꼬리"
    blocks, tail = _split_deep_prompt(p)
    assert len(blocks) == 2 and "".join(blocks) + tail == p and blocks[1].startswith(_DEEP_SPLIT_LOG) and tail.startswith(_DEEP_SPLIT_ACC)
    assert _split_deep_prompt("표식 없음") == (None, "표식 없음")
