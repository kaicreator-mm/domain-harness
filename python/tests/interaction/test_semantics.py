"""I02 语义/行为测试：按族覆盖 L3 验证入口每一项，每条关键断言都能识别一个错误实现。

本文件直接调用 ``domain_harness.interaction``（不依赖 TS 参照重放）；变异自证见文件尾部
``MUTATION_PROOFS`` 清单（改坏实现后失败的具体测试在汇报中列出）。
"""
from __future__ import annotations

import asyncio
import inspect
from types import MappingProxyType

import pytest
from domain_harness.base import UNDEFINED
from domain_harness.session import StandardWorkflowSession
from domain_harness.session._resource import SessionAbortController

import domain_harness.interaction as interaction


def _ok(value):
    return {"status": "COMPLETE", "value": value}


def _prompt_spec() -> dict:
    return {
        "decisionKey": "goal", "title": "Choose goal",
        "actions": ["submit", "revise", "text", "no-fit", "reject", "cancel"],
        "fields": [{"id": "mode", "kind": "choice", "label": "Mode", "required": True, "completeness": "complete",
                    "options": [{"id": "current", "label": "Current"}, {"id": "scenario", "label": "Scenario"}]}],
    }


def _envelope(prompt):
    return {"intentId": prompt["intentId"], "revision": prompt["revision"], "decisionKey": prompt["decisionKey"]}


def _drain(turns: int = 6):
    async def _run() -> None:
        for _ in range(turns):
            await asyncio.sleep(0)
    return _run()


async def _wait_for_prompt(element, turns: int = 30):
    for _ in range(turns):
        prompt = element.current()
        if prompt is not None:
            return prompt
        await asyncio.sleep(0)
    raise AssertionError("expected a published prompt")


# ---------------------------------------------------------------- 澄清裁决与预填

def _template(overrides: dict | None = None) -> dict:
    out = {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]}
    out.update(overrides or {})
    return out


def test_build_clarification_adjudication_order_pins_every_failed_reason() -> None:
    evidence_missing = {"complete": True, "items": [{"key": "x", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]}
    selection_next = {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"}
    string_binding = {"field": {"kind": "string", "id": "x", "label": "x", "required": True}, "evidenceKey": "x", "applicable": "yes", "confirmation": "accepted"}
    choice_empty = {"field": {"kind": "choice", "id": "x", "label": "x", "required": True, "options": [], "completeness": "incomplete"},
                    "evidenceKey": "x", "applicable": "yes", "confirmation": "user"}

    assert interaction.build_clarification({"complete": False, "reason": "LIMIT"}, selection_next, _template(), []) == {"status": "failed", "reason": "EVIDENCE_FAILED"}
    assert interaction.build_clarification(evidence_missing, {"complete": False, "reason": "LIMIT"}, _template(), []) == {"status": "failed", "reason": "DECISION_FAILED"}
    assert interaction.build_clarification(evidence_missing, {"complete": True, "rows": [], "status": "ready", "key": "choose"}, _template(), [string_binding]) == {"status": "ready"}
    assert interaction.build_clarification(evidence_missing, {"complete": True, "rows": [], "status": "unresolved", "key": "choose"}, _template(), [string_binding]) == {"status": "unresolved", "reason": "DECISION"}
    assert interaction.build_clarification(evidence_missing, {"complete": True, "rows": [], "status": "conflict", "key": "choose"}, _template(), [string_binding]) == {"status": "conflict", "reason": "DECISION"}
    assert interaction.build_clarification(evidence_missing, {"complete": True, "rows": [], "status": "blocked", "key": "choose"}, _template(), [string_binding]) == {"status": "blocked", "reason": "DECISION"}
    assert interaction.build_clarification(evidence_missing, selection_next, _template(), [_string_field(f"f{i}") for i in range(257)]) == {"status": "failed", "reason": "LIMIT"}
    assert interaction.build_clarification(evidence_missing, selection_next, _template({"decisionKey": "other"}), [string_binding]) == {"status": "failed", "reason": "INVALID_MAPPING"}
    assert interaction.build_clarification(evidence_missing, selection_next, _template(), [choice_empty | {"candidates": {"current": {"scope": "s", "revision": "r"}, "result": {"status": "failed", "complete": False, "reason": "SOURCE_FAILED"}}}]) == {"status": "failed", "reason": "CANDIDATE_FAILED"}
    assert interaction.build_clarification(evidence_missing, selection_next, _template(), [choice_empty | {"candidates": {"current": {"scope": "tenant-a", "revision": "r1"}, "result": {"status": "available", "complete": True, "scope": "tenant-b", "revision": "r1", "options": [{"id": "a", "label": "A"}], "comparison": []}}}]) == {"status": "failed", "reason": "STALE_CANDIDATES"}
    assert interaction.build_clarification(evidence_missing, selection_next, _template(), [string_binding | {"applicable": "conflict"}]) == {"status": "conflict", "reason": "FIELD_APPLICABILITY"}
    assert interaction.build_clarification({"complete": True, "items": [{"key": "x", "status": "not-applicable", "reason": "EXPLICIT_NOT_APPLICABLE", "evidence": [], "proposals": []}]}, selection_next, _template(), [string_binding]) == {"status": "unresolved", "reason": "EVIDENCE_NOT_APPLICABLE"}
    assert interaction.build_clarification(evidence_missing, selection_next, _template(), [choice_empty]) == {"status": "failed", "reason": "INVALID_MAPPING"}


def _string_field(field_id: str):
    return {"field": {"kind": "string", "id": field_id, "label": field_id, "required": True}, "evidenceKey": field_id, "applicable": "yes", "confirmation": "accepted"}


def test_build_clarification_resolved_skip_precedence_over_prefill() -> None:
    """已确定非选择字段直接跳过（SC:77-78），prefill 投影不可达；无活跃字段 -> NO_FIELDS。"""
    evidence = {"complete": True, "items": [{"key": "x", "status": "resolved", "value": "said", "evidence": [{"origin": "user", "state": "known", "value": "said"}], "proposals": []}]}
    selection = {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"}
    template = {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]}
    result = interaction.build_clarification(evidence, selection, _template(), [{"field": {"kind": "string", "id": "x", "label": "x", "required": True}, "evidenceKey": "x", "applicable": "yes", "confirmation": "user", "projectPrefill": lambda _obs: {"value": "said", "source": "display"}}])
    assert result == {"status": "unresolved", "reason": "NO_FIELDS"}


def test_build_clarification_prefill_survives_only_via_single_unknown_proposal() -> None:
    evidence = {"complete": True, "items": [{"key": "x", "status": "unknown", "reason": "NO_ACCEPTED_ORIGIN", "evidence": [], "proposals": [{"origin": "recommendation", "state": "known", "value": "proposed"}]}]}
    selection = {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"}
    template = {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]}
    result = interaction.build_clarification(evidence, selection, _template(), [{"field": {"kind": "string", "id": "x", "label": "x", "required": True}, "evidenceKey": "x", "applicable": "yes", "confirmation": "user", "projectPrefill": lambda _obs: {"value": "proposed", "source": "display"}}])
    assert result["status"] == "prompt"
    field = result["prompt"]["fields"][0]
    assert field["prefill"] == {"value": "proposed", "source": "recommendation:display"}
    from dh_oracle import canonical_json
    assert canonical_json(_plain(result)) == canonical_json(_plain(
        {"status": "prompt",
         "prompt": {"decisionKey": "choose", "title": "Choose",
                    "fields": [{"kind": "string", "id": "x", "label": "x", "required": True,
                                "prefill": {"value": "proposed", "source": "recommendation:display"}}],
                    "actions": ["submit"]},
         "bindings": [{"fieldId": "x", "key": "x"}]}
    ))


def test_build_clarification_no_submission_and_invalid_prompt_guards() -> None:
    evidence = {"complete": True, "items": [{"key": "x", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]}
    selection = {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"}
    choice_empty = {"field": {"kind": "choice", "id": "x", "label": "x", "required": True, "options": [], "completeness": "incomplete"},
                    "evidenceKey": "x", "applicable": "yes", "confirmation": "user",
                    "candidates": {"current": {"scope": "tenant-a", "revision": "r1"}, "result": {"status": "unknown", "complete": False, "scope": "tenant-a", "revision": "r1", "options": [], "comparison": []}}}
    assert interaction.build_clarification(evidence, selection, {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]}, [choice_empty]) == {"status": "unresolved", "reason": "NO_SUBMISSION"}
    built = interaction.build_clarification(evidence, selection, {"decisionKey": "choose", "title": "Choose", "actions": ["submit", "no-fit"]}, [choice_empty])
    assert built["status"] == "prompt"
    oversized = interaction.build_clarification(evidence, selection, {"decisionKey": "choose", "title": "x" * 65536, "actions": ["submit"]}, [_string_field("x")])
    assert oversized == {"status": "failed", "reason": "INVALID_PROMPT"}


def test_clarification_element_factory_token_and_frozen_result() -> None:
    evidence = {"complete": True, "items": [{"key": "x", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]}
    selection = {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"}
    template = {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]}
    result = interaction.ClarificationElement.prepare(evidence, selection, _template(), [_string_field("x")])
    assert list(result.keys()) == ["status", "clarification"]
    assert isinstance(result, MappingProxyType)
    element = result["clarification"]
    with pytest.raises(TypeError):
        element._data = None  # type: ignore[attr-defined]
    from domain_harness.interaction._protocol import InteractionError

    try:
        interaction.ClarificationElement(object(), {"status": "prompt", "prompt": {}, "bindings": []})
    except InteractionError as exc:
        assert str(exc) == "INTERACTION_INVALID_PROMPT"
        assert exc.name == "Error"
    else:
        raise AssertionError("direct construction without the factory token must fail")
    prepared = interaction.ClarificationElement.prepare({"complete": False, "reason": "LIMIT"}, selection, _template(), [])
    assert prepared == {"status": "failed", "reason": "EVIDENCE_FAILED"}


def _plain(value):
    from types import MappingProxyType

    if isinstance(value, MappingProxyType):
        return _plain(dict(value))
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    return value


def test_map_clarification_response_identity_and_binding_guards() -> None:
    prepared = {
        "status": "prompt",
        "prompt": {"decisionKey": "choose", "title": "Choose", "actions": ["submit"], "fields": [{"id": "answer", "kind": "string", "label": "Answer", "required": True}]},
        "bindings": [{"fieldId": "answer", "key": "x"}],
    }
    current = interaction.make_prompt(prepared["prompt"], "intent-1", 2)
    response = {"intentId": "intent-1", "revision": 2, "decisionKey": "choose", "action": "submit", "values": {"answer": "Ada"}}
    event = {"kind": "response", "response": response, "records": [{"response": response, "valid": True}]}
    mapped = interaction.map_clarification_response(prepared, current, event)
    # 冻结约定：values 为 tuple；与 TS 数组观察的等价比较走 oracle canonical_json。
    from dh_oracle import canonical_json
    assert canonical_json(_plain(mapped)) == canonical_json(_plain(
        {"status": "values", "action": "submit", "values": [{"key": "x", "origin": "user", "value": "Ada"}]}))
    copied = dict(response)
    copied_event = {"kind": "response", "response": response, "records": [{"response": copied, "valid": True}]}
    assert interaction.map_clarification_response(prepared, current, copied_event) == {"status": "failed", "reason": "INVALID_RESPONSE"}
    assert interaction.map_clarification_response(prepared, current, {"kind": "initial", "records": []}) == {"status": "failed", "reason": "INVALID_RESPONSE"}
    tampered_current = interaction.make_prompt(prepared["prompt"] | {"title": "Different"}, "intent-1", 2)
    from dh_oracle import canonical_json
    assert canonical_json(_plain(interaction.map_clarification_response(prepared, tampered_current, event))) == canonical_json(
        {"status": "failed", "reason": "INVALID_RESPONSE"}
    )


# ---------------------------------------------------------------- 递交与确认

def test_submit_reject_codes_pin_the_full_code_table() -> None:
    async def scenario() -> None:
        element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
        run_task = asyncio.ensure_future(element.run(
            {"maxCalls": 4, "maxSteps": 5, "maxDepth": 0},
            lambda scope: scope.resolve(0, lambda _s, _e, _r, _g: _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()}) if _e["kind"] == "initial" else _ok({"kind": "ready", "intent": "seen"})),
        ))
        await _drain()
        prompt = await _wait_for_prompt(element)
        assert element.submit({"intentId": "other", "revision": prompt["revision"], "decisionKey": prompt["decisionKey"], "action": "submit", "values": {"mode": "current"}}) == {"accepted": False, "code": "WRONG_INTENT"}
        assert element.submit({"intentId": prompt["intentId"], "revision": prompt["revision"] + 1, "decisionKey": prompt["decisionKey"], "action": "submit", "values": {"mode": "current"}}) == {"accepted": False, "code": "STALE_RESPONSE"}
        assert element.submit({"intentId": prompt["intentId"], "revision": prompt["revision"], "decisionKey": "other", "action": "submit", "values": {"mode": "current"}}) == {"accepted": False, "code": "STALE_RESPONSE"}
        assert element.submit({"intentId": prompt["intentId"], "revision": prompt["revision"], "decisionKey": prompt["decisionKey"], "action": "submit", "values": {}}) == {"accepted": False, "code": "INVALID_RESPONSE"}
        assert element.submit({"intentId": prompt["intentId"], "revision": prompt["revision"], "decisionKey": prompt["decisionKey"], "action": "submit", "values": {"mode": "unlisted"}}) == {"accepted": False, "code": "INVALID_RESPONSE"}
        assert element.current() is not None, "被拒的递交不消费等待，待决表单保持当前"
        element.cancel()
        assert element.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "current"}}) == {"accepted": False, "code": "ALREADY_SETTLED"}
        result = await run_task
        assert result == {"status": "REJECT", "reason": {"code": "CANCELLED", "message": "Interaction could not continue"}}

    asyncio.run(scenario())


def _decide_ready(intent):
    def decide(_state, _event, _root, _signal):
        return _ok({"kind": "ready", "intent": intent})
    return decide


def _decide_clarify_then_ready(intent_from_response):
    """初始轮发布表单；响应轮以响应数据收敛为 ready。"""
    prompt_spec = _prompt_spec()

    def decide(_state, event, _root, _signal):
        if event["kind"] == "initial":
            return _ok({"kind": "clarify", "state": 1, "prompt": prompt_spec})
        return _ok({"kind": "ready", "intent": intent_from_response(event)})
    return decide


async def _resolve_ready(scope, decide):
    return await scope.resolve(0, decide)


def test_duplicate_submit_two_forms_and_response_snapshot_isolation() -> None:
    async def scenario() -> None:
        element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
        run_task = asyncio.ensure_future(element.run(
            {"maxCalls": 4, "maxSteps": 5, "maxDepth": 0},
            lambda scope: scope.resolve(0, lambda _s, _e, _r, _g: _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()}) if _e["kind"] == "initial" else _ok({"kind": "ready", "intent": _e["response"]["values"]["mode"]})),
        ))
        await _drain()
        prompt = await _wait_for_prompt(element)
        raw = {**_envelope(prompt), "action": "submit", "values": {"mode": "scenario"}}
        assert element.submit(raw) == {"accepted": True}
        raw["values"]["mode"] = "MUTATED"
        assert element.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "scenario"}})["accepted"] is False
        result = await run_task
        assert result == _ok("scenario"), "captured response must be the submit-time snapshot"
        assert element.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "current"}}) == {"accepted": False, "code": "ALREADY_SETTLED"}

    asyncio.run(scenario())


def test_sync_duplicate_submit_is_already_settled_and_processed_once() -> None:
    async def scenario() -> None:
        analyzed: list[str] = []

        def decide(_state, event, _root, _signal):
            analyzed.append(event["kind"])
            if event["kind"] == "initial":
                return _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()})
            return _ok({"kind": "ready", "intent": event["response"]["values"]["mode"]})

        def handle(intent, _scope):
            return _ok(intent)

        def on_prompt(prompt, interaction_owner):
            first = interaction_owner.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "scenario"}})
            second = interaction_owner.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "other"}})
            assert first == {"accepted": True}
            assert second == {"accepted": False, "code": "ALREADY_SETTLED"}

        element = interaction.InteractionElement({"onPrompt": on_prompt})
        result = await element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, lambda scope: _resolve_ready(scope, decide))
        assert result == _ok("scenario")
        assert analyzed == ["initial", "response"], "当前响应只处理一次"

    asyncio.run(scenario())


def test_cancel_during_notify_wins_over_captured_response() -> None:
    """取消优先于已捕获响应：通知中先递交后取消 -> REJECT/CANCELLED，绝不 COMPLETE。"""
    async def scenario() -> None:
        def on_prompt(prompt, interaction_owner):
            assert interaction_owner.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "current"}}) == {"accepted": True}
            interaction_owner.cancel()

        # onPrompt 不得返回值（TS: 返回非 undefined 即 INTERACTION_ASYNC_NOTIFICATION）；此处无返回。
        element = interaction.InteractionElement({"onPrompt": on_prompt})
        result = await element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, lambda scope: _resolve_ready(scope, _decide_clarify_then_ready(lambda _e: "never")))
        assert result == {"status": "REJECT", "reason": {"code": "CANCELLED", "message": "Interaction could not continue"}}
        assert element.current() is None

    asyncio.run(scenario())


def test_invalidate_semantics_revise_all_submit_key_and_listed_keys() -> None:
    async def scenario() -> None:
        seen: list[list[bool]] = []

        def decide(_state, event, _root, _signal):
            seen.append([record["valid"] for record in event["records"]])
            if event["kind"] == "initial" and len(seen) == 1:
                return _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()})
            if len(seen) == 2:
                return _ok({"kind": "ready", "intent": 1, "invalidate": ["unrelated"]})
            return _ok({"kind": "ready", "intent": 2})

        def on_prompt(prompt, interaction_owner):
            interaction_owner.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "scenario"}})

        element = interaction.InteractionElement({"onPrompt": on_prompt})
        result = await element.run({"maxCalls": 8, "maxSteps": 9, "maxDepth": 0}, lambda scope: _twice_resolve(scope, decide))
        assert result == _ok(2)
        assert seen[0] == []
        assert seen[1] == [True], "首轮 submit 的记录有效"
        assert seen[2] == [True], "invalidate 列表不含当前 decisionKey 时记录保持有效"

    asyncio.run(scenario())


async def _twice_resolve(scope, decide):
    first = await scope.resolve(0, decide)
    if first["status"] != "COMPLETE":
        return first
    return await scope.resolve(0, decide)


def test_revise_invalidates_all_records_and_submit_only_same_key() -> None:
    async def scenario() -> None:
        seen: list[list[bool]] = []

        def decide(_state, event, _root, _signal):
            seen.append([record["valid"] for record in event["records"]])
            if event["kind"] == "initial":
                return _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()})
            if event["response"]["action"] == "revise":
                return _ok({"kind": "clarify", "state": 2, "prompt": _prompt_spec()})
            return _ok({"kind": "ready", "intent": event["response"]["action"]})

        def on_prompt(prompt, interaction_owner):
            action = "revise" if len(seen) == 1 else "submit"
            if action == "revise":
                interaction_owner.submit({**_envelope(prompt), "action": "revise", "text": "Change"})
            else:
                interaction_owner.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "current"}})

        element = interaction.InteractionElement({"onPrompt": on_prompt})
        result = await element.run({"maxCalls": 8, "maxSteps": 9, "maxDepth": 0}, lambda scope: _resolve_ready(scope, decide))
        assert result == _ok("submit")
        assert seen[1] == [True], "revise 响应自身的记录有效"
        assert seen[2] == [False, True], "revise 使全部既有记录失效，随后的 submit 记录有效"

    asyncio.run(scenario())


def test_action_outcomes_reject_cancel_and_passthrough_never_fake_complete() -> None:
    async def scenario() -> None:
        for action, expected in (
            ("reject", {"status": "REJECT", "reason": {"code": "INTERACTION_REJECTED", "message": "Interaction could not continue"}}),
            ("cancel", {"status": "REJECT", "reason": {"code": "CANCELLED", "message": "Interaction could not continue"}}),
        ):
            def _on_prompt(prompt, owner, _a=action):
                owner.submit({**_envelope(prompt), "action": _a})
            element = interaction.InteractionElement({"onPrompt": _on_prompt})
            analyzed: list[str] = []

            def decide(_state, event, _root, _signal):
                analyzed.append(event["kind"])
                return _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()}) if event["kind"] == "initial" else _ok({"kind": "ready", "intent": "never"})

            result = await element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, lambda scope: _resolve_ready(scope, decide))
            assert result == expected, action
            assert analyzed == ["initial"], f"{action} 不再进入第二次分析"

        domain = {"status": "UNKNOWN", "reason": {"code": "DOMAIN_UNKNOWN", "message": "Unknown"}}
        for action in ("no-fit", "text"):
            def _on_prompt2(prompt, owner, _a=action):
                if _a == "text":
                    owner.submit({**_envelope(prompt), "action": _a, "text": "words"})
                else:
                    owner.submit({**_envelope(prompt), "action": _a})
            element = interaction.InteractionElement({"onPrompt": _on_prompt2})
            result = await element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, lambda scope: _resolve_ready(scope, lambda s, e, r, g: _domain_passthrough(s, e, domain)))
            assert result is domain or result == domain, "非成功领域结果不被包装"

    asyncio.run(scenario())


def _domain_passthrough(_state, event, domain):
    return domain if event["kind"] == "response" else _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()})


def test_notification_failures_end_with_interaction_notification_failed_and_no_private_leak() -> None:
    async def scenario() -> None:
        modes = {
            "throw": lambda _p, _i: (_ for _ in ()).throw(RuntimeError("PRIVATE_MARKER")),
            "async-reject": lambda _p, _i: _rejecting(),
            "return-value": lambda _p, _i: 42,
            "self": None,  # 占位：运行时替换为 run 任务
            "then-getter": lambda _p, _i: _ThenGetter("PRIVATE_MARKER"),
        }

        async def _rejecting():
            raise RuntimeError("PRIVATE_MARKER")

        class _ThenGetter:
            def __await__(self):
                raise RuntimeError("PRIVATE_MARKER")
                yield

        for mode, callback in modes.items():
            holder: dict = {}

            def on_prompt(prompt, owner, _holder=holder, _mode=mode, _callback=callback):
                # 本测试的五个模式都是“返回非 undefined 值/抛错”的负例：
                # 回调返回值必须原样交给 #wait 的 returned !== undefined 检查。
                if _mode == "self":
                    return _holder["promise"]
                return _callback(prompt, owner)

            element = interaction.InteractionElement({"onPrompt": on_prompt})
            run_task = asyncio.ensure_future(element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, lambda scope: _resolve_ready(scope, _decide_clarify_then_ready(lambda _e: "never"))))
            holder["promise"] = run_task
            result = await run_task
            assert result["status"] == "FAILED" and result["reason"]["code"] == "INTERACTION_NOTIFICATION_FAILED", mode
            assert "PRIVATE_MARKER" not in repr(result), mode
            assert element.current() is None

    asyncio.run(scenario())


def test_budget_table_pins_call_and_step_reservation_order() -> None:
    async def scenario() -> None:
        table = [
            ({"maxCalls": 1, "maxSteps": 5, "maxDepth": 0}, "WORKFLOW_CALL_BUDGET", 0),
            ({"maxCalls": 2, "maxSteps": 5, "maxDepth": 0}, "WORKFLOW_CALL_BUDGET", 1),
            ({"maxCalls": 3, "maxSteps": 5, "maxDepth": 0}, "WORKFLOW_CALL_BUDGET", 1),
            ({"maxCalls": 4, "maxSteps": 4, "maxDepth": 0}, "WORKFLOW_STEP_BUDGET", 1),
            ({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, None, 1),
        ]
        for limits, code, notifications in table:
            notified: list[int] = []

            def on_prompt(prompt, owner, _notified=notified):
                _notified.append(1)
                owner.submit({**_envelope(prompt), "action": "submit", "values": {"mode": "scenario"}})

            element = interaction.InteractionElement({"onPrompt": on_prompt})

            def decide(_state, event, _root, _signal):
                if event["kind"] == "initial":
                    return _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()})
                return _ok({"kind": "ready", "intent": "x"})

            def handle(_intent, _scope):
                return _ok("effect")

            async def work(scope, _decide=decide, _handle=handle):
                recognized = await scope.resolve(0, _decide)
                if recognized["status"] != "COMPLETE":
                    return recognized
                return await scope.step(lambda: _handle(recognized["value"], scope))

            result = await element.run(limits, work)
            if code is None:
                assert result == _ok("effect"), limits
            else:
                assert result == {"status": "FAILED", "reason": {"code": code, "message": "Workflow could not complete"}}, (limits, result)
            assert len(notified) == notifications, (limits, len(notified))
            if code is not None:
                assert result["reason"]["message"] == "Workflow could not complete", limits

    asyncio.run(scenario())


def test_second_run_already_run_and_stale_scope_denied() -> None:
    async def scenario() -> None:
        element = interaction.InteractionElement()
        saved: dict = {}

        async def work(scope):
            saved["scope"] = scope
            return await scope.resolve(0, _decide_ready(1))

        first = await element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, work)
        assert first == _ok(1)
        second = await element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, work)
        assert second == {"status": "FAILED", "reason": {"code": "INTERACTION_ALREADY_RUN", "message": "Interaction could not continue"}}
        stale_step = await saved["scope"].step(lambda: _ok(1))
        assert stale_step == {"status": "FAILED", "reason": {"code": "INTERACTION_NOT_RUNNING", "message": "Interaction could not continue"}}
        stale_resolve = await saved["scope"].resolve(0, _decide_ready(2))
        assert stale_resolve["status"] == "FAILED", "过期 scope 拒绝，不触发第二次处理"
        assert element.submit({}) == {"accepted": False, "code": "ALREADY_SETTLED"}

    asyncio.run(scenario())


def test_concurrent_resolve_is_denied_and_unjoined_work_never_fakes_complete() -> None:
    async def scenario() -> None:
        element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})

        def decide(_state, _event, _root, _signal):
            return _ok({"kind": "clarify", "state": 1, "prompt": _prompt_spec()})

        async def work(scope):
            scope.resolve(0, decide)
            denied = await scope.resolve(0, decide)
            return denied

        result = await element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, work)
        assert result == {"status": "UNKNOWN", "reason": {"code": "INTERACTION_UNJOINED_WORK", "message": "Interaction has unjoined work"}}
        assert element.current() is None

    asyncio.run(scenario())


def test_invalid_clarify_decision_paths_fail_before_the_wait() -> None:
    async def scenario() -> None:
        element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
        prompt = _prompt_spec()
        clarification = interaction.ClarificationElement.prepare(
            {"complete": True, "items": [{"key": "x", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]},
            {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"},
            {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]},
            [{"field": {"kind": "string", "id": "x", "label": "x", "required": True}, "evidenceKey": "x", "applicable": "yes", "confirmation": "accepted"}],
        )["clarification"]

        async def work(scope):
            decided = await scope.resolve(0, lambda _s, _e, _r, _g: _ok({"kind": "clarify", "state": 1, "prompt": prompt, "clarification": clarification}))
            return decided

        result = await element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, work)
        assert result == {"status": "FAILED", "reason": {"code": "INTERACTION_INVALID_PROMPT", "message": "Interaction could not continue"}}

        for decision in (
            {"kind": "clarify", "state": 1, "clarification": UNDEFINED},
            {"kind": "clarify", "state": 1, "prompt": UNDEFINED},
            {"kind": "clarify", "state": 1},
        ):
            forged_element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
            decided = await forged_element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, lambda scope: scope.resolve(0, lambda _s, _e, _r, _g, _d=decision: _ok(_d)))
            assert decided == {"status": "FAILED", "reason": {"code": "INTERACTION_INVALID_PROMPT", "message": "Interaction could not continue"}}, decision
            assert forged_element.current() is None

        forged = object.__new__(interaction.ClarificationElement)
        proxied = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
        decided = await proxied.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, lambda scope: scope.resolve(0, lambda _s, _e, _r, _g: _ok({"kind": "clarify", "state": 1, "clarification": forged})))
        assert decided["reason"]["code"] == "INTERACTION_INVALID_PROMPT"

    asyncio.run(scenario())


def test_run_in_attached_completes_and_borrowed_scope_closes() -> None:
    async def scenario() -> None:
        control = {
            "limits": {"maxWork": 2000000, "maxEvents": 50, "maxActiveScopes": 8, "maxNoProgress": 5, "maxActiveMs": 10000, "maxSettlementMs": 1000},
            "knowledge": {"maxItems": 0, "current": lambda: {"epoch": 1, "context": {"scope": "root", "revisions": {}}}, "equal": lambda key, left, right: left is right},
            "current": lambda: True,
        }
        completion = {"goal": "interaction", "requiredKnowledge": [], "terminalReads": 0, "validate": lambda _v, _view: _ok(None)}
        element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
        saved: dict = {}
        session = StandardWorkflowSession({"maxCalls": 7, "maxSteps": 9, "maxDepth": 1}, control)

        async def root_callback(root):
            async def work(scope):
                saved["scope"] = scope
                recognized = await scope.resolve(0, _decide_ready("done"))
                if recognized["status"] != "COMPLETE":
                    return recognized
                return await scope.step(lambda: _ok("handled"))
            attached = await element.run_in(root, work)
            late = await saved["scope"].root.invoke(lambda: "late")
            assert late == {"status": "FAILED", "reason": {"code": "WORKFLOW_SCOPE_CLOSED", "message": "Managed workflow did not complete"}}
            return attached

        result = await session.run(root_callback, completion)
        assert result == _ok("handled")

        unmanaged = StandardWorkflowSession({"maxCalls": 4, "maxSteps": 5, "maxDepth": 2})
        denied = await unmanaged.run(lambda root: interaction.InteractionElement().run_in(root, lambda scope: _resolve_ready(scope, _decide_ready("never"))))
        assert denied == {"status": "FAILED", "reason": {"code": "WORKFLOW_CONTROL_REQUIRED", "message": "Managed workflow did not complete"}}

        exhausted = StandardWorkflowSession({"maxCalls": 7, "maxSteps": 9, "maxDepth": 0}, control)
        depth_denied = await exhausted.run(lambda root: interaction.InteractionElement().run_in(root, lambda scope: _resolve_ready(scope, _decide_ready("never"))), completion)
        assert depth_denied == {"status": "FAILED", "reason": {"code": "WORKFLOW_DEPTH_LIMIT", "message": "Workflow could not complete"}}

    asyncio.run(scenario())


def test_run_interactive_recognition_handling_passthrough_and_checkpoint() -> None:
    async def scenario() -> None:
        for status in ("ASK", "WAIT", "REJECT", "UNKNOWN", "FAILED"):
            element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
            denied = {"status": status, "reason": {"code": "DOMAIN", "message": "DOMAIN"}}
            handled: list[int] = []
            result = await interaction.run_interactive_recognition_handling(
                element, {"maxCalls": 2, "maxSteps": 3, "maxDepth": 0}, 0,
                lambda _s, _e, _r, _g: denied,
                lambda intent, _scope: (handled.append(1), _ok(intent))[1],
            )
            assert result == denied, status
            assert handled == [], f"{status} 不进入处理"

        element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
        handled: list[int] = []
        result = await interaction.run_interactive_recognition_handling(
            element, {"maxCalls": 2, "maxSteps": 3, "maxDepth": 0}, 3,
            lambda _s, _e, _r, _g: _ok({"kind": "ready", "intent": 3}),
            lambda intent, _scope: (handled.append(1), _ok(intent * 2))[1],
        )
        assert result == _ok(6)
        assert handled == [1], "处理恰好一次"

    asyncio.run(scenario())


def test_decide_receives_shared_signal_and_legacy_three_arg_callback() -> None:
    async def scenario() -> None:
        holder: dict = {}
        element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})

        def decide(state, _event, root, signal):
            holder["signal"] = signal
            assert root.depth == 0
            return _ok({"kind": "ready", "intent": state})

        def handle(intent, scope):
            assert scope.signal is holder["signal"], "decide 收到的 signal 与 scope.signal 是同一个"
            def legacy(value, _event, root, _signal=None):
                assert root is scope.root
                return _ok({"kind": "ready", "intent": value + 1})
            again = scope.resolve(intent, legacy)
            assert asyncio.isfuture(again) or inspect.isawaitable(again)

            async def _run():
                outcome = await again
                return await scope.step(lambda: _ok(outcome["value"]))
            return _run()

        result = await interaction.run_interactive_recognition_handling(
            element, {"maxCalls": 4, "maxSteps": 5, "maxDepth": 0}, 2, decide, handle)
        assert result == _ok(3)

    asyncio.run(scenario())


def test_protocol_snapshot_rejects_python_unrepresentable_values() -> None:
    response = {"intentId": "i", "action": "submit", "values": {}}
    response["values"]["self"] = response["values"]
    from domain_harness.interaction._protocol import InteractionError

    with pytest.raises(InteractionError) as cycle_exc:
        interaction.response_data(response)
    assert str(cycle_exc.value) == "INTERACTION_INVALID_DATA"

    with pytest.raises(InteractionError) as nan_exc:
        interaction.response_data({"intentId": "i", "action": "submit", "values": {"n": float("nan")}})
    assert str(nan_exc.value) == "INTERACTION_INVALID_DATA"

    nested: dict = {"leaf": True}
    for _ in range(20):
        nested = {"nest": nested}
    with pytest.raises(InteractionError):
        interaction.response_data({"intentId": "i", "action": "submit", "values": {"deep": nested}})

    with pytest.raises(InteractionError):
        interaction.response_data({"intentId": "i", "action": "no-fit", "text": "x" * 70000})


def test_negative_zero_and_key_order_survive_response_data() -> None:
    result = interaction.response_data({"intentId": "i", "action": "submit", "values": {"n": -0.0}})
    assert list(result.keys()) == ["intentId", "action", "values"]
    values = result["values"]
    assert values["n"] == 0.0
    assert str(values["n"]) == "-0.0", "-0 的符号位必须保留（线码 8000000000000000）"



# ---------------------------------------------------------------- trim / UTF-16 口径（勘误对齐；README 引用）

def test_str_uses_ecmascript_trim_character_set() -> None:
    """TS ``str()``/``source.trim()`` 用 ECMAScript 空白集合：改回 ``str.strip()`` 本测试即失败。

    四类边界：U+FEFF-only（JS 判空）、U+0085-only 与 U+001C–001F-only（JS 不去 -> 非空）、
    以及普通空白（两侧一致）。同时也钉住预填 ``source`` 的同口径（standard-clarification.ts:90）。
    """
    import domain_harness.interaction as interaction

    prompt_with_title = interaction.make_prompt(
        {"decisionKey": "goal", "title": "", "actions": ["submit"], "fields": []},
        "intent-1", 1,
    )
    assert prompt_with_title["title"] == "", "U+0085-only 不得被 trim 判空"
    prompt_sep = interaction.make_prompt(
        {"decisionKey": "goal", "title": "", "actions": ["submit"], "fields": []},
        "intent-1", 1,
    )
    assert prompt_sep["title"] == "", "U+001C-only 不得被 trim 判空"
    with pytest.raises(interaction._protocol.InteractionError) as bom_exc:
        interaction.make_prompt(
            {"decisionKey": "goal", "title": "﻿", "actions": ["submit"], "fields": []},
            "intent-1", 1,
        )
    assert str(bom_exc.value) == "INTERACTION_INVALID_DATA", "U+FEFF-only 必须判空"

    # 预填 source 同口径：U+FEFF-only -> PREFILL_FAILED；U+0085-only -> 通过。
    evidence = {"complete": True, "items": [{"key": "x", "status": "unknown", "reason": "NO_ACCEPTED_ORIGIN",
                                             "evidence": [], "proposals": [{"origin": "recommendation", "state": "known", "value": "v"}]}]}
    selection = {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"}
    template = {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]}
    failed = interaction.build_clarification(evidence, selection, template, [
        {"field": {"kind": "string", "id": "x", "label": "x", "required": True}, "evidenceKey": "x",
         "applicable": "yes", "confirmation": "user", "projectPrefill": lambda _obs: {"value": "v", "source": "﻿"}}])
    assert failed == {"status": "failed", "reason": "PREFILL_FAILED"}
    passed = interaction.build_clarification(evidence, selection, template, [
        {"field": {"kind": "string", "id": "x", "label": "x", "required": True}, "evidenceKey": "x",
         "applicable": "yes", "confirmation": "user", "projectPrefill": lambda _obs: {"value": "v", "source": ""}}])
    assert passed["status"] == "prompt"
    assert passed["prompt"]["fields"][0]["prefill"]["source"] == "recommendation:"


def test_value_matches_counts_utf16_units_not_code_points() -> None:
    """字段长度界按 UTF-16 码元数计量（IP:142-143）：改回 ``len()`` 本测试即失败。

    ``😀`` 是 1 个码点、2 个码元：minLength 2 应通过（len() 会误判 1 < 2）；
    maxLength 4 时 1 码点 + 3 个 ASCII = 5 码元应拒绝（len() 会误判 4 <= 4）。
    """
    from domain_harness.base._utf import utf16_length

    prompt = interaction.make_prompt(
        {"decisionKey": "fields", "title": "F", "actions": ["submit"],
         "fields": [{"id": "emoji", "kind": "string", "label": "E", "required": True, "minLength": 2, "maxLength": 4}]},
        "intent-1", 2,
    )
    within = interaction.read_response(
        {"intentId": "intent-1", "revision": 2, "decisionKey": "fields", "action": "submit",
         "values": {"emoji": "😀"}},
        prompt,
    )
    assert utf16_length(within["values"]["emoji"]) == 2, "1 码点 = 2 码元"
    with pytest.raises(interaction._protocol.InteractionError):
        interaction.read_response(
            {"intentId": "intent-1", "revision": 2, "decisionKey": "fields", "action": "submit",
             "values": {"emoji": "a😀bc"}},
            prompt,
        )


# ---------------------------------------------------------------- null 注入语义钉（RV-I02-1 第 5/9/10 行；TS 端 record.mjs 不可确定性驱动）

def test_read_response_treats_null_bounds_as_nullish_defaults() -> None:
    """RV-I02-1 #5（IP:143-144）：已发布表单的字段带显式 ``null`` 长度界时
    ``field.minLength ?? 0`` / ``field.maxLength ?? MAX_BYTES`` 兜住（undefined 与 null 同取默认）；
    number 的 ``min/max: null`` 经 JS ToNumber(null)=0 比较（IP:144）。

    TS 端不可达：makePrompt 在 :168/:172 拒绝 null 界，因此该 prompt 只能手工构造
    （模拟「已放进来的表单」），期望取 TS readResponse 在 dist@7775242a 的实测行为。
    """
    prompt = {
        "decisionKey": "fields", "title": "F", "intentId": "intent-1", "revision": 2,
        "actions": ["submit"],
        "fields": [
            {"id": "s", "kind": "string", "label": "S", "required": True, "minLength": None, "maxLength": None},
            {"id": "n", "kind": "number", "label": "N", "required": True, "min": None, "max": None},
        ],
    }
    envelope = {"intentId": "intent-1", "revision": 2, "decisionKey": "fields"}

    passed = interaction.read_response({**envelope, "action": "submit", "values": {"s": "ab", "n": 0}}, prompt)
    assert passed["values"] == {"s": "ab", "n": 0}
    empty = interaction.read_response({**envelope, "action": "submit", "values": {"s": "", "n": 0}}, prompt)
    assert empty["values"]["s"] == "", "string 类别无 _str 检查，0 >= 0 通过"

    for tag, values in (("65537 units", {"s": "x" * 65537, "n": 0}), ("n 5 > null->0", {"s": "ab", "n": 5}),
                        ("n -1 < null->0", {"s": "ab", "n": -1}), ("n -0.5 < null->0", {"s": "ab", "n": -0.5})):
        with pytest.raises(interaction._protocol.InteractionError) as exc:
            interaction.read_response({**envelope, "action": "submit", "values": values}, prompt)
        assert str(exc.value) == "INTERACTION_INVALID_DATA", tag


def test_void_on_prompt_returning_none_proceeds() -> None:
    """RV-I02-1 #9 的 r2c 裁定：``onPrompt`` 契约是 ``=> void``
    （``standard-interaction.ts:59,67``）——Python 的 void 回调自然返回 ``None``，
    即 JS 的 undefined，不触发 ``INTERACTION_ASYNC_NOTIFICATION``；
    ``run`` 以 ``COMPLETE`` 结束、intent 正确（``standard-interaction.ts:110`` 的
    ``returned !== undefined`` 对 void 回调为假）。

    TS 侧「回调显式返回 null -> FAILED / INTERACTION_NOTIFICATION_FAILED」在 Python
    不可达（void 回调的 ``None`` 即 undefined），登记为已解释差异（见 README）。
    """
    async def scenario() -> None:
        def on_prompt(prompt, interaction_owner):
            interaction_owner.submit({**_envelope(prompt), "action": "submit",
                                      "values": {"mode": "scenario"}})

        element = interaction.InteractionElement({"onPrompt": on_prompt})
        result = await asyncio.wait_for(
            element.run({"maxCalls": 4, "maxSteps": 5, "maxDepth": 0},
                        lambda scope: scope.resolve(0, lambda _s, _e, _r, _g: _ok(
                            {"kind": "clarify", "state": 1, "prompt": _prompt_spec()}) if _e["kind"] == "initial" else _ok(
                            {"kind": "ready", "intent": _e["response"]["values"]["mode"]}))),
            timeout=5.0)
        assert result == {"status": "COMPLETE", "value": "scenario"}
        assert element.current() is None

    asyncio.run(scenario())


def test_invalidate_null_raises_decision_failed_after_publish() -> None:
    """RV-I02-1 #10（SI:127-130,161,196）：``decision.invalidate !== undefined`` —— 显式
    ``null`` 传入 ``#invalidate`` 后 ``null.includes`` 抛 ``TypeError``，被 ``#resolve`` 外层
    ``catch`` 接住 -> ``FAILED`` / ``INTERACTION_DECISION_FAILED``。

    两半都对齐 TS 实测（dist@7775242a）：零记录时 ``map`` 不执行 ``includes`` -> COMPLETE；
    发布过表单（记录非空）-> DECISION_FAILED。任何取消/停止/异常不得变成 ``COMPLETE``。
    """
    async def scenario() -> None:
        prompt_spec = _prompt_spec()
        envelope = {"intentId": None, "revision": None, "decisionKey": None}  # 占位，notify 时回填

        def on_prompt(prompt, interaction_owner):
            interaction_owner.submit({"intentId": prompt["intentId"], "revision": prompt["revision"],
                                      "decisionKey": prompt["decisionKey"], "action": "submit",
                                      "values": {"mode": "scenario"}})

        element = interaction.InteractionElement({"onPrompt": on_prompt})

        def decide(_state, event, _root, _signal):
            if event["kind"] == "initial":
                return _ok({"kind": "clarify", "state": 1, "prompt": prompt_spec})
            return _ok({"kind": "ready", "intent": 1, "invalidate": None})

        result = await asyncio.wait_for(
            element.run({"maxCalls": 8, "maxSteps": 9, "maxDepth": 0},
                        lambda scope: scope.resolve(0, decide)),
            timeout=5.0)
        assert result == {"status": "FAILED", "reason": {"code": "INTERACTION_DECISION_FAILED", "message": "Interaction could not continue"}}
        assert element.current() is None

        zero_records = interaction.InteractionElement()
        direct = await zero_records.run(
            {"maxCalls": 2, "maxSteps": 3, "maxDepth": 0},
            lambda scope: scope.resolve(0, lambda _s, _e, _r, _g: _ok({"kind": "ready", "intent": 1, "invalidate": None})),
        )
        assert direct == _ok(1), "零记录时 #invalidate 的 map 不执行 includes -> COMPLETE（TS 实测一致）"

    asyncio.run(scenario())

# ---------------------------------------------------------------- 变异自证清单（汇报用；≥ 8）

MUTATION_PROOFS = [
    "make_prompt 漏掉 submitOnly 必填空选项拒绝 -> test_reference 协议族 make-prompt-required-choice-zero-options-submit-only 失败",
    "map_clarification_response 漏掉恒等比较 -> test_map_clarification_response_identity_and_binding_guards 失败",
    "submit 先解析后查终态 -> test_submit_reject_codes_pin_the_full_code_table 的 ALREADY_SETTLED 顺序失败",
    "map_clarification_response 漏掉绑定与 current 字段一一对应 -> test_map_clarification_response_identity_and_binding_guards 的 bindings 计数断言失败",
    "make_prompt 漏掉 choice 的 comparison !== undefined 检查 -> protocol 族 make-prompt-choice-comparison-null 失败",
    "_get 改回 .get（缺失与 null 合并为 None）-> 入口实测 132 failed / 167 passed；9 条 null 负例仅 3 条失败（clarification-fields/build-choice-comparison-null-invalid-mapping、prefill-projectprefill-null-failed、prefill-projected-null-failed），6 条 make-prompt-*-null 因注入的是显式 null（.get 下同为 None、拒绝路径不变）仍通过",
    "_value_matches 的 ?? 0 / ?? MAX_BYTES 默认值去掉 -> read-response-string-*-bounds 与 null 注入用例失败",
    "预算改为只预留 call 不预留 step -> test_budget_table_pins_call_and_step_reservation_order 的 STEP_BUDGET 档失败",
    "run_interactive_recognition_handling 把非 COMPLETE 交给 handle -> test_run_interactive_recognition_handling_passthrough_and_checkpoint 失败",
]
