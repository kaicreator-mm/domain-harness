"""Typing samples for the N01 external-workflow types (assert_type executed at runtime)."""
from __future__ import annotations

import asyncio
from typing import Any, assert_type

from domain_harness.external import (
    ExternalWorkflowElement,
    WorkflowCall,
    WorkflowEndpointElement,
    WorkflowEndpointOptions,
    WorkflowIdentity,
    WorkflowReply,
    WorkflowTransport,
    http_workflow_transport,
)
from domain_harness.http import HttpElement
from domain_harness.session import StandardWorkflowSession

_IDENTITY: WorkflowIdentity = {"contract": "c", "revision": "r", "packagePin": "a" * 64}


def sample_identity_and_call_types() -> WorkflowCall:
    call: WorkflowCall = {
        "contract": "c", "revision": "r", "packagePin": "a" * 64,
        "correlation": "corr-1", "parentRun": "run-1", "parentScope": "scope-1", "input": {"k": 1},
    }
    assert_type(call["contract"], str)
    assert_type(call["input"], Any)
    identity: WorkflowIdentity = call
    assert_type(identity, WorkflowIdentity)
    return call


def sample_reply_and_options_types(reply: WorkflowReply, options: WorkflowEndpointOptions) -> None:
    assert_type(reply["childRun"], str)
    assert_type(reply["outcome"], Any)
    assert_type(options["identity"], WorkflowIdentity)
    assert_type(options["authorize"], Any)
    call = sample_identity_and_call_types()
    authorize = options["authorize"]
    assert_type(authorize(call), bool)


def sample_transport_type(transport: WorkflowTransport, call: WorkflowCall) -> None:
    assert_type(transport, WorkflowTransport)
    pending = transport(call, None)
    assert_type(pending, Any)


def sample_constructors(element_http: HttpElement) -> None:
    endpoint: WorkflowEndpointElement = WorkflowEndpointElement({
        "identity": _IDENTITY,
        "limits": {"maxCalls": 2, "maxSteps": 4, "maxDepth": 1},
        "authorize": lambda request: True,
        "handle": lambda input, root: {"status": "COMPLETE", "value": None},
    })
    assert_type(endpoint, WorkflowEndpointElement)
    transport = http_workflow_transport(element_http, "http://127.0.0.1:0/workflow")
    assert_type(transport, WorkflowTransport)
    external: ExternalWorkflowElement = ExternalWorkflowElement(_IDENTITY, transport)
    assert_type(external, ExternalWorkflowElement)


def sample_invoke_outcome_type(root: Any) -> None:
    session: StandardWorkflowSession = StandardWorkflowSession({"maxCalls": 2, "maxSteps": 4, "maxDepth": 1})
    assert_type(session, StandardWorkflowSession)


async def check_async_invoke_types(call: WorkflowCall) -> None:
    async def transport(request: WorkflowCall, signal: Any) -> WorkflowReply:
        return {
            "contract": request["contract"], "revision": request["revision"],
            "packagePin": request["packagePin"], "correlation": request["correlation"],
            "parentRun": request["parentRun"], "parentScope": request["parentScope"],
            "childRun": "child", "childScope": "scope",
            "outcome": {"status": "COMPLETE", "value": 1},
        }

    session = StandardWorkflowSession({"maxCalls": 2, "maxSteps": 4, "maxDepth": 1})
    external = ExternalWorkflowElement(_IDENTITY, transport)

    async def run(root: Any) -> Any:
        outcome = await external.invoke(root, {"k": 1}, lambda: True, lambda value, reply: True)
        assert_type(outcome, dict)
        return outcome

    outcome = await session.run(run)
    assert outcome["status"] == "COMPLETE"
    await asyncio.sleep(0)
