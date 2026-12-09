"""(2026-12-09 P24-5) push 전 두 가지 — ① 깊은 사례 중간 턴의 선행 호출(_v2_spec_mid)에 받는 말 이력을 넘기고 되풀이 검사를 건다
② 같은 답 안내 턴은 [안내 문구] + [직전 코치 턴의 질문 문장]만 낸다(넘어가는 턴의 한마디·잇는 말을 다시 붙이지 않는다).

LLM 은 부르지 않는다(가짜 LLM · FM_LLM_STUB=1 라우트). ②의 입력은 지시대로 p244 Lucas 세션의 그 턴(성과관리·실행력으로 넘어가는 턴)이다.
"""
import asyncio
import inspect
import os
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from diag_project.services import coach_s1 as S
from diag_project.services import coach_v2 as V

TEMPLATE_ID = "10000000-0000-0000-0000-000000000008"
CH = "organization_management"

# p244 Lucas — 성과관리에서 실행력으로 넘어간 턴의 세 토막과, 그 뒤 같은 답 안내 턴에 실제로 나간 글
P244_CLOSING = "교안을 문서로 되살리는 일부터 시작하셨다는 점, 그대로 새겨 두겠습니다."
P244_BRIDGE = "복구 쪽 이야기를 마치고, 이번에는 일이 뜻대로 굴러가지 않는 쪽으로 눈을 돌려 보면,"
P244_Q = "올해 들어 계획이 틀어졌는데도 끝까지 밀고 나가 보셨던 일이 있으십니까?"
P244_TURN = f"{P244_CLOSING} {P244_BRIDGE} {P244_Q}"
P244_NOTICE_WAS = f"앞에서 하신 이야기와 같습니다. 다시 여쭙니다. {P244_BRIDGE} {P244_Q}"


def _drive(client: TestClient, monkeypatch, coach_key: str, *, pick=None, stop=None, max_turns: int = 60):
    """조직관리 영역을 스텁 라우트로 진행 — [(리더 말, 코치 말, 응답 meta)]. pick(coach_text, meta, 이 영역에서 리더가 한 말들) 이 글을 돌려주면
    스텁 리더의 답 대신 그 글을 보낸다. stop(coach_text, meta) 이 참이면 거기서 멈춘다(없으면 영역이 닫힐 때까지)."""
    monkeypatch.setenv("FM_LLM_STUB", "1")
    monkeypatch.setenv("FM_PREWARM", "0")
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    from diag_project.routes.diagnoses import COACH_UUID_TO_KEY
    from tools.sim_leader import ONBOARDING, Leader, _load_profile
    coach_uuid = {v: k for k, v in COACH_UUID_TO_KEY.items()}[coach_key]
    leader = Leader(_load_profile(str(Path(__file__).resolve().parents[1] / "tools/sim_profiles/edu_team_lead.json")), stub=True, provider="claude")
    login = client.post("/api/v1/participants/token", json={
        "email": f"p24f-{coach_key}-{uuid.uuid4().hex[:6]}@example.com", "password": "password", "name": "박기진", "group_code": "G-TEST"})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = client.post("/api/v1/diagnoses/start", json={"coach_id": coach_uuid, "participant_id": login.json()["participant_id"],
                                                         "template_id": TEMPLATE_ID, "force_new": True}, headers=hdr)
    assert start.status_code == 201, start.text
    sid = start.json()["session_id"]
    coach_text, queue, meta, turns, said = start.json().get("coach_response_message") or "", list(ONBOARDING), {}, [], []
    for i in range(1, max_turns):
        u = pick(coach_text, meta, said) if (pick and not queue) else None
        if u is None:
            u = queue.pop(0) if queue else asyncio.run(leader.answer(coach_text, chapter=meta.get("chapter"), instr=meta.get("instruction_used"),
                                                                     target_sub=meta.get("target"), bei_state=meta.get("bei_state"),
                                                                     probe=meta.get("probe_type_used"), bei=meta.get("bei")))
        if meta.get("chapter") == CH:
            said.append(u)
        r = client.post("/api/v1/diagnoses/submit_message", json={"session_id": sid, "diagnosis_id": sid, "content": u}, headers=hdr)
        assert r.status_code in (200, 201), f"턴 {i} HTTP {r.status_code}: {r.text[:300]}"
        body = r.json()
        assert body.get("llm_error") is not True, body
        coach_text = body.get("coach_response_message") or ""
        assert coach_text.strip(), f"턴 {i} 빈 응답"
        meta = body.get("_phase3a_metadata") or {}
        turns.append((u, coach_text, meta))
        if (stop and stop(coach_text, meta)) or (body.get("is_topic_completed") and body.get("has_next_chapter")):
            break
    return sid, turns


# ── 1. 선행 호출에 받는 말 이력 ────────────────────────────────────────────────────────────────────────
def test_p24f_spec_call_passes_coach_said_wiring():
    from diag_project.routes import diagnoses as D
    src = inspect.getsource(D._submit_message_phase3a)
    spec = src[src.index("async def _v2_spec_mid("):src.index('if chapter and instruction_used in ("COMPETENCY_ALIGN", "EPISODE_PROBE"):')]
    assert "coach_said=[(m.content or \"\") for m in _ch_msgs_b if (m.role == MessageRole.MODEL or m.role == \"model\")]" in spec


def test_p24f_route_spec_call_gets_history_and_repeat_check(client: TestClient, seed_data, monkeypatch, capsys):
    """스텁 라우트에서 선행 호출만 진짜 render_s + 가짜 LLM 으로 돌린다 — 가짜 LLM 은 처음에는 늘 같은 꼴의 받는 말을 쓰고,
    다시 쓰라는 지시가 오면 다른 끝맺음으로 쓴다. 이력이 넘어가면 (P25 A-4) 바로 앞 두 번이 같은 꼴일 때 입력에 '쓰지 않을 꼴'이 들어가고,
    세 번 연달아 같은 꼴이 되풀이 검사에 걸려 다시 쓴다."""
    QS = ["그때 리더님이 가장 먼저 하신 일은 무엇입니까?", "그 뒤에 리더님은 무엇을 하셨습니까?", "그 일의 결과는 어떻게 나왔습니까?",
          "그 과정에서 리더님이 직접 정하신 것은 무엇입니까?", "그 일을 지나며 무엇을 배우셨습니까?", "그때 리더님이 따로 챙기신 것은 무엇입니까?",
          "그 자리에서 리더님이 꺼내신 말은 무엇이었습니까?", "그 주에 리더님이 손수 고치신 것은 무엇입니까?"]
    FIRST = "그 일을 먼저 하기로 정해 두셨군요."      # 답의 한 가지를 받는 꼴 — 어려움을 말하지 않은 답에서도 걸리지 않는다
    ALT = ["거기서부터 손을 대셨네요.", "그 순서를 따르신 것이네요.", "그쪽을 먼저 보신 것이네요.", "그렇게 나누어 맡기셨네요."]
    spec: list[dict] = []

    class _Fake:
        def __init__(self, n):
            self.n, self.prompts = n, []

        async def _generate_with_retry(self, **kw):
            self.prompts.append(kw["prompt"])
            recv = ALT[self.n % len(ALT)] if "[다시 쓰기]" in kw["prompt"] else FIRST
            return f"{recv} {QS[self.n % len(QS)]}"

    real = V.render_s

    async def _render_s(llm, **kw):
        if kw.get("mode") != "mid" or "single_tail" in kw:      # 선행 호출(_v2_spec_mid)만 — 그 밖(_v2_render)은 스텁 그대로
            return await real(llm, **kw)
        fake = _Fake(len(spec))
        stub = os.environ.pop("FM_LLM_STUB", None)              # 가짜 LLM 은 기다리지 않는다 — 이 사이에 다른 작업이 끼어들지 않는다
        try:
            out = await real(fake, **kw)
        finally:
            if stub is not None:
                os.environ["FM_LLM_STUB"] = stub
        spec.append({"coach_said": list(kw.get("coach_said") or []), "prompts": fake.prompts, "meta": dict(kw.get("meta") or {}), "out": out})
        return out

    monkeypatch.setattr(V, "render_s", _render_s)
    sid, turns = _drive(client, monkeypatch, "6")
    assert len(spec) >= 3, f"선행 호출 {len(spec)}회"
    # 이력이 넘어간다 — 호출마다 이 영역에서 코치가 한 말이 들어 있고, 바로 앞 두 번의 받는 말이 같은 꼴이면 처음 입력에 '쓰지 않을 꼴' 토막이 들어간다
    assert all(c["coach_said"] for c in spec)
    with_hist = [c for c in spec if V.recv_avoid_block(V.prior_recvs(c["coach_said"]))]
    assert with_hist, [V.prior_recvs(c["coach_said"])[-2:] for c in spec]
    for c in spec:
        block = V.recv_avoid_block(V.prior_recvs(c["coach_said"]))
        if block:
            assert block.startswith("[이번 받는 말에 쓰지 않을 꼴") and block in c["prompts"][0], c["prompts"][0][-400:]
        else:
            assert "[이번 받는 말에 쓰지 않을 꼴" not in c["prompts"][0]
    # 되풀이 검사가 걸린다 — 바로 앞 두 번과 같은 꼴로 쓴 턴(세 번 연달아)은 다시 쓴다
    rew = [c for c in spec if "recv_run" in (c["meta"].get("rewrite") or "")]
    assert rew, [c["meta"].get("rewrite") for c in spec]
    assert all(len(c["prompts"]) == 2 and c["out"][1] == "llm_retry" and "정해 두셨" not in c["out"][0] for c in rew)
    # 다시 쓴 글이 그대로 코치 턴으로 나갔다
    coach_texts = [t for _, t, _ in turns]
    assert any(c["out"][0] in coach_texts for c in rew)
    with capsys.disabled():
        print(f"\n[P24-5 1] 선행 호출 {len(spec)}회 · 이력이 있던 호출 {len(with_hist)}회 · 되풀이 검사로 다시 쓴 호출 {len(rew)}회"
              f"\n  입력 토막 예: {V.recv_avoid_block(V.prior_recvs(with_hist[-1]['coach_said'])).strip()!r}"
              f"\n  다시 쓴 까닭: {[c['meta'].get('rewrite') for c in rew]}")


def test_p24f_render_s_history_check_unit(monkeypatch):
    """이력이 있을 때와 없을 때 — 같은 출력이 이력이 있으면 되풀이 검사에 걸려 다시 쓰고, 없으면 그대로 나간다."""
    monkeypatch.setenv("FM_COACH_V2", "1")
    monkeypatch.setenv("FM_COACH_MODEL", "sonnet")
    monkeypatch.delenv("FM_LLM_STUB", raising=False)

    class _LLM:
        def __init__(self, outs):
            self.outs, self.calls = list(outs), []

        async def _generate_with_retry(self, **kw):
            self.calls.append(kw)
            return self.outs.pop(0)

    case = [("model", "최근에 창고 배치를 바꾸신 일이 있으셨습니까?"),
            ("user", "지난 분기에 출고가 자꾸 밀려서 선반 순서를 출고 빈도대로 다시 놓았습니다. 제가 동선을 직접 그렸습니다.")]
    Q = "동선을 그리실 때 무엇을 먼저 보셨습니까?"
    first, second = f"혼자 그리기에 품이 많이 드셨겠습니다. {Q}", f"혼자 그리기에 품이 많이 드셨을 듯합니다. {Q}"
    # (P25 A-4) 바로 앞 두 번이 모두 '-겠습니다'로 맺었다 — 세 번째도 같은 끝맺음이면 다시 쓴다
    said = ["말씀하신 관점도 함께 두고 듣겠습니다. 최근에 창고 배치를 바꾸신 일이 있으셨습니까?", "일을 벌이기까지 망설임도 있으셨겠습니다. 그때 무엇을 하셨습니까?",
            "손이 모자라 애를 먹으셨겠습니다. 그다음에는 무엇을 하셨습니까?"]
    kw = dict(mode="mid", chapter="work_management", sub_name="업무계획 및 조직력", case=case, persona_name="Jessica")
    llm, meta = _LLM([first, second]), {}
    assert asyncio.run(V.render_s(llm, coach_said=said, meta=meta, **kw)) == (second, "llm_retry") and meta["rewrite"] == "recv_run"
    llm1, meta1 = _LLM([first]), {}                                                                         # 바로 앞 한 번만 같은 끝맺음이면 그대로 낸다
    assert asyncio.run(V.render_s(llm1, coach_said=said[:2], meta=meta1, **kw)) == (first, "llm") and "rewrite" not in meta1
    assert "- 끝맺음: …겠습니다" in llm.calls[0]["prompt"]
    llm2, meta2 = _LLM([first]), {}
    assert asyncio.run(V.render_s(llm2, meta=meta2, **kw)) == (first, "llm") and "rewrite" not in meta2      # 이력이 없으면 걸 것이 없다


# ── 2. 같은 답 안내 턴 — 질문 문장만 ───────────────────────────────────────────────────────────────────
def test_p24f_question_only_from_p244_turn():
    from diag_project.services.input_anomaly import last_question_of
    meta: dict = {}
    text = S._bridge_finish({"closing": P244_CLOSING, "bridge": P244_BRIDGE, "question": P244_Q}, [], meta)
    assert text == P244_TURN and meta["question"] == P244_Q
    assert last_question_of(text) == f"{P244_BRIDGE} {P244_Q}"                      # 문장 단위로 뽑으면 잇는 말이 딸려 온다(p244 에서 나간 꼴)
    assert S.question_only(text, meta["question"]) == P244_Q                        # 적어 둔 질문 문장만
    assert S.question_only(text, None) is None and S.question_only(text, "") is None
    assert S.question_only("그 뒤에 무엇을 하셨습니까?", P244_Q) is None             # 직전 코치 턴이 그 넘어가는 턴이 아니면(꼬리 질문 턴) 쓰지 않는다
    assert S.question_only(f"앞에서 하신 이야기와 같습니다. 다시 여쭙니다. {P244_Q}", P244_Q) == P244_Q
    assert S.question_only(text, "복구 쪽 이야기를 마치고.") is None                 # 질문이 아닌 것은 쓰지 않는다


def test_p24f_route_repeat_notice_reattaches_question_only(client: TestClient, seed_data, monkeypatch, capsys):
    """넘어가는 턴(p244 의 그 턴) 바로 뒤에 리더가 이 영역의 앞 답을 그대로 다시 보낸다 — 안내 턴은 [안내 문구] + [질문 문장]뿐이다."""
    from diag_project.database import async_session
    from diag_project.models.diagnosis_session import DiagnosisSession
    from diag_project.services import bei_engine as B
    real, n = S.render_bridge, {"bridge": 0}

    async def _bridge(llm, **kw):
        if n["bridge"]:
            return await real(llm, **kw)      # 첫 넘어가는 턴만 p244 의 글로 — 그 뒤는 스텁 그대로
        n["bridge"] += 1
        meta = kw["meta"] if kw.get("meta") is not None else {}
        return S._bridge_finish({"closing": P244_CLOSING, "bridge": P244_BRIDGE, "question": P244_Q}, [], meta), "llm"

    monkeypatch.setattr(S, "render_bridge", _bridge)
    sent = {}

    def pick(coach_text, meta, said):
        if coach_text == P244_TURN and "u" not in sent:
            sent["u"] = next(x for x in said[:-1] if len(x) >= 40)      # 이 영역의 더 앞 답(직전 답 말고)을 글자 그대로
            return sent["u"]
        return None

    sid, turns = _drive(client, monkeypatch, "6", pick=pick, stop=lambda t, m: m.get("instruction_used") in ("INPUT_DUPLICATE", "INPUT_REPEATED"))
    assert "u" in sent, "넘어가는 턴이 p244 의 글로 나가지 않음"
    u, notice, meta = turns[-1]
    assert u == sent["u"] and meta.get("instruction_used") == "INPUT_DUPLICATE", meta
    assert notice == f"앞에서 하신 이야기와 같습니다. 다시 여쭙니다. {P244_Q}", notice
    assert notice != P244_NOTICE_WAS and "복구 쪽 이야기" not in notice and "새겨 두겠습니다" not in notice

    async def _q():
        async with async_session() as db:
            return dict((await db.get(DiagnosisSession, uuid.UUID(sid))).self_assessment_data or {})
    store = client.portal.call(_q)
    assert (B.current_episode(store, CH) or {}).get("open_q") == P244_Q      # 넘어가는 턴을 쓸 때 사례에 적어 둔 질문 문장
    with capsys.disabled():
        print(f"\n[P24-5 2] 같은 답 안내 턴(p244 Lucas 의 그 턴 입력)\n  고치기 전: {P244_NOTICE_WAS}\n  고친 뒤 : {notice}")


def test_p24f_route_repeat_notice_wiring():
    from diag_project.routes import diagnoses as D
    src = inspect.getsource(D._submit_message_phase3a)
    assert src.count("{_reask_q_an(_q_a)}") == 2 and '_bei_ep["open_q"] = str(_meta_s1["question"])' in src
    assert "_cs1_an.question_only(_prev_coach_text, (_ep_an or {}).get(\"open_q\"))" in src
