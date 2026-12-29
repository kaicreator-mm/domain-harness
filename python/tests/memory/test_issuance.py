"""D04 签发完整性和受控模型接缝。"""
import asyncio
import json

import pytest

from domain_harness.model import ModelElement, _element
from domain_harness.session import StandardWorkflowSession
from domain_harness.session._resource import SessionAbortController
from .test_semantics import _prepare_assembled_fixture, _user_request, memory_mod as m

PROFILE = dict(id="fixture", protocol="openai-chat", model="test",
               endpoint="http://127.0.0.1:1/chat/completions",
               credential=lambda: "synthetic", tokenField="max_tokens",
               features=dict(tools=False, jsonSchema=False, toolsWithJsonSchema=False),
               limits=dict(requestBytes=8192, responseBytes=8192, maxOutputTokens=32, timeoutMs=1000))


@pytest.mark.parametrize("field", ["current", "required", "memory", "ref"])
def test_mutation_invalidates_authority(field):
    fixture, root, memory, p = _prepare_assembled_fixture()
    handle = m.assemble_memory_model_request(root, memory, _user_request(), p)["value"]
    if field == "current":
        fixture.view["planRevision"] += 1
        p.current["planRevision"] = fixture.view["planRevision"]
    elif field == "ref":
        p.memory[0]["revision"] = True
    else:
        getattr(p, field).clear()
    assert not m.current_memory_context(root, p)
    assert m.read_prepared_memory_request(root, handle) is None
    assert m.compact_memory_context(root, memory, p, 4096)["code"] == "SCOPE_DENIED"


class Trap:
    async def _generate(self, *args):
        pytest.fail("private request leaked to override")


class Derived(Trap, ModelElement):
    pass


def test_non_model_cannot_intercept_request():
    _, root, memory, p = _prepare_assembled_fixture()
    handle = m.assemble_memory_model_request(root, memory, _user_request(), p)["value"]
    with pytest.raises(TypeError):
        asyncio.run(m.generate_memory_model(root, Trap(), handle))


@pytest.mark.parametrize("revoke", [False, True])
def test_live_session_checks_after_transport(monkeypatch, revoke):
    fixture, _, memory, _ = _prepare_assembled_fixture()
    calls, results, events = [], [], []

    async def transport(limits, request, signal, controlled):
        calls.append(request["body"])
        await asyncio.sleep(0)
        if revoke:
            fixture.view["factRevision"] += 1
        return dict(status=200, body=json.dumps({
            "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}}))

    monkeypatch.setattr(_element, "request_http", transport)
    control = dict(current=lambda: True, signal=SessionAbortController().signal, observe=events.append,
                   knowledge=dict(current=lambda: {"epoch": 1, "context": {"scope": "root", "revisions": {}}},
                                  equal=lambda key, left, right: left is right, maxItems=0),
                   limits=dict(maxWork=2000000, maxEvents=200, maxActiveScopes=8, maxActiveMs=10000,
                               maxSettlementMs=1000, maxNoProgress=5,
                               model=dict(maxCalls=1, maxRetries=0, maxOutputTokens=32)))
    session = StandardWorkflowSession(dict(maxCalls=50, maxSteps=50, maxDepth=3), control)

    async def run(root):
        detach = m.attach_memory_context(root, memory, fixture.reader(), 4096)
        try:
            sel = {"required": [fixture.registry.by_id["b1"]["ref"]], "optional": []}
            p = m.select_memory_context(root, memory, 2, 4096, sel)["value"]
            h = m.assemble_memory_model_request(root, memory, _user_request(), p)["value"]
            results.append(await m.generate_memory_model(root, Derived(PROFILE), h))
            return {"status": "COMPLETE", "value": None}
        finally:
            detach()

    asyncio.run(session.run(run, dict(goal="test", requiredKnowledge=[], terminalReads=0,
                                     validate=lambda *_: dict(status="COMPLETE", value=None))))
    assert len(calls) == 1 and "Current verified domain facts" in calls[0], results
    assert len([e for e in events if e.get("kind") == "model" and e.get("action") == "result"]) == 1
    if revoke:
        assert results[0]["reason"]["code"] == "MODEL_CONTEXT_STALE"
    else:
        assert results[0]["status"] == "COMPLETE", results
