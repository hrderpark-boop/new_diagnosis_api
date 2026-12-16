"""Claude 구조화 출력용 JSON Schema — 분석·서술 호출 4종 (LLM_PROVIDER=claude 에서만 사용).

Gemini 경로는 response_mime_type=application/json 만 쓰고 이 모듈을 참조하지 않는다.
각 스키마는 llm_service 의 해당 프롬프트에 적힌 JSON 템플릿과 키가 1:1 로 같아야 한다
(템플릿을 바꾸면 여기도 함께 고친다).

Claude 구조화 출력 제약(platform.claude.com/docs/en/build-with-claude/structured-outputs, 2026-10-15 확인):
  - object 는 additionalProperties=false 가 필수 → 동적 키(역량 키·하위역량 이름)는 호출 시점에 전개한다.
  - minimum/maximum·minLength/maxLength 미지원 → 점수 범위는 스키마가 아니라 프롬프트·후처리(클램프)가 지킨다.
  - null 허용은 anyOf 로 표현한다(level: 정수 또는 null).
"""
from typing import Any, Dict, Iterable, List


def _obj(props: Dict[str, Any], required: Iterable[str] | None = None) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": props,
        "required": list(required if required is not None else props.keys()),
        "additionalProperties": False,
    }


def _arr(items: Dict[str, Any]) -> Dict[str, Any]:
    return {"type": "array", "items": items}


_STR: Dict[str, Any] = {"type": "string"}
_NUM: Dict[str, Any] = {"type": "number"}
_INT: Dict[str, Any] = {"type": "integer"}
_BOOL: Dict[str, Any] = {"type": "boolean"}
_INT_OR_NULL: Dict[str, Any] = {"anyOf": [{"type": "integer"}, {"type": "null"}]}


def evidence_extract_schema(competency_keys: Iterable[str]) -> Dict[str, Any]:
    """STEP 1 발화 분류: {역량키: "관련 발언 전문"} — _build_classification_json_template 과 동일 키."""
    keys = list(competency_keys)
    return _obj({k: _STR for k in keys})


def deep_analysis_schema(sub_indicators: List[str] | None) -> Dict[str, Any]:
    """STEP 2 심층분석: _analyze_single_competency 프롬프트의 출력 템플릿.

    sub_assessments 의 키는 하위역량 이름(한글). 비어 있으면 템플릿과 같은 자리표시자를 쓴다
    (_build_sub_scores_json_template 참조).
    """
    # (2026-10-22 P0) sub_assessments 는 '하위역량 이름을 키로 한 object' 가 아니라 '배열'이다.
    #   사람관리(하위역량 9개)에서 키 9개 × object 가 Claude 구조화 출력 grammar 한도를 넘어 400
    #   ("The compiled grammar is too large")이 났다 — 재현: 9개 4,862B 거부, 4개 3,141B 통과, 배열 2,041B 통과.
    #   name 은 자유 문자열(프롬프트가 이름을 지정) → llm_service 가 dict 로 정규화한다(_normalize_sub_assessments).
    del sub_indicators  # 배열 형태는 하위역량 수와 무관
    step = _obj({"description": _STR, "evidence": _arr(_STR)})
    sub = _obj({
        "name": _STR,
        "measured": _BOOL,
        "level": _INT_OR_NULL,
        "evidence": _arr(_STR),
        "consistency_flag": _BOOL,
    })
    return _obj({
        "reasoning_process": _obj({"1_situation": step, "2_action": step, "3_result": step}),
        "score_breakdown": _obj({
            "rubric_base": _NUM, "star_depth_bonus": _NUM,
            "confidence_adj": _NUM, "final": _NUM,
        }),
        "sub_assessments": _arr(sub),
        "strength_point": _STR,
        "growth_point": _STR,
        "gap_analysis": _STR,
        "situational_pattern": _STR,
        "behavior_frequency": {"type": "string", "enum": ["높음", "보통", "낮음"]},
        "score": _NUM,
        "comment": _STR,
    })


def level_gate_schema(half: bool = False, scale5: bool = False) -> Dict[str, Any]:
    """레벨 게이트(services/level_gate._build_gate_prompt): {"results": [{idx, supported_level, category, reason}]}.
    (2026-12-02 P20-1) half=True(FM_HALF_LEVEL=1)면 '윗 단계 일부 확인' 표시(upper_partial)와 그 근거 인용(upper_quote) 칸이 더 있다.
    (2026-12-10 P26-1) scale5=True(FM_SCALE5=1)면 표시 칸에 더해 Lv.4 이상의 인용(level_quote)·팀 밖 대상 낱말(level_target) 칸이 있다."""
    item = _obj({
        "idx": _INT,
        "supported_level": _INT,
        "category": {"type": "string", "enum": ["구체행동", "태도", "일반화", "부재"]},
        "reason": _STR,
        # (P23-2) upper_target — Lv.3 + 표시의 팀 밖 대상(인용 안의 낱말 그대로)
        **({"upper_partial": _BOOL, "upper_quote": _STR, "upper_target": _STR} if (half or scale5) else {}),
        **({"level_quote": _STR, "level_quote2": _STR, "level_target": _STR} if scale5 else {}),      # (P26-5) level_quote2 — 자기인식·회복탄력성의 둘째 수준 인용
    })
    return _obj({"results": _arr(item)})


def evidence_reselect_schema() -> Dict[str, Any]:
    """(2026-10-23 A) 근거 재선택(level_gate.reselect_evidence): {"evidence": [행동 문장 verbatim...]}."""
    return _obj({"evidence": _arr(_STR)})


def slot_judge_schema(with_same: bool = False, with_late: bool = False, late_marked: bool = False) -> Dict[str, Any]:
    """(2026-11-04 BEI) 슬롯 판정(services/slot_judge.judge_slots): 6슬롯 status·quote + no_case·switched_case.
    (2026-11-14 P12e-4) with_same = 앞에서 닫힌 이야기 후보를 함께 넘긴 호출 — same_as(같은 장면이면 그 번호, 아니면 빈 문자열) 항목이 하나 더 있다."""
    slot = _obj({"status": {"type": "string", "enum": ["filled", "partial", "empty"]}, "quote": _STR})
    return _obj({
        **({"same_as": _STR} if with_same else {}),
        **({"now_only": _STR, "now_said": _STR} if (with_late and late_marked) else {}),      # (P29-2 A-2) 떠올렸다는 말로 시작한 답 — 지금 질문에만 있는 조건과 그것을 채운 리더의 말을 먼저 적는다
        **({"answers": {"type": "string", "enum": ["앞 질문", "지금 질문", "애매"]}} if with_late else {}),      # (P29-1 B-4) 방금 없다고 닫은 질문의 답이 늦게 나온 것인가
        "slots": _obj({k: slot for k in ("context", "action", "reaction", "result", "criterion", "reflection")}),
        "no_case": _BOOL,
        "switched_case": _BOOL,
        "specific": _BOOL,   # (2026-11-16 P14-2) 리더의 마지막 답에 구체 표지(숫자·시점·한 말의 인용·산출물이나 장면)가 있는가
        "incident": _BOOL,   # (2026-11-06 P7-1) 리더 답에 시점·인물·구체 행동 중 하나라도 있는가 — 사례 열기 전 판정
    })


def episode_map_schema() -> Dict[str, Any]:
    """(2026-11-04 BEI) 사례→하위역량 다중 라벨(services/slot_judge.map_episode): {"labels": [{sub, strength, confidence, quote}]}. strong 확정은 slot_judge 가 확신도 ≥ 0.8 로 거른다."""
    item = _obj({"sub": _STR, "strength": {"type": "string", "enum": ["strong", "weak", "none"]}, "confidence": {"type": "number"}, "quote": _STR})
    return _obj({"labels": _arr(item)})


def summary_schema() -> Dict[str, Any]:
    """STEP 3 종합(_generate_comprehensive_summary): feedback_summary·archetype·blind_spot·idp·top_keywords."""
    return _obj({
        "feedback_summary": _STR,
        "archetype": _obj({"name": _STR, "description": _STR}),
        "blind_spot": _STR,
        "idp": _arr(_STR),
        "top_keywords": _arr(_obj({"keyword": _STR, "meaning": _STR})),
    })


def assert_claude_compatible(schema: Dict[str, Any], path: str = "$") -> None:
    """테스트용 자가 점검: 모든 object 에 additionalProperties=false 와 required=전체 키가 있는지 재귀 확인."""
    if not isinstance(schema, dict):
        return
    if schema.get("type") == "object":
        assert schema.get("additionalProperties") is False, f"{path}: additionalProperties 는 false 여야 한다"
        props = schema.get("properties") or {}
        assert set(schema.get("required") or []) == set(props.keys()), f"{path}: required 가 전체 키와 다르다"
        for k, v in props.items():
            assert_claude_compatible(v, f"{path}.{k}")
    for bad in ("minimum", "maximum", "minLength", "maxLength", "pattern"):
        assert bad not in schema, f"{path}: {bad} 는 Claude 구조화 출력이 지원하지 않는다"
    if "items" in schema:
        assert_claude_compatible(schema["items"], f"{path}[]")
    for alt in schema.get("anyOf") or []:
        assert_claude_compatible(alt, f"{path}|anyOf")
