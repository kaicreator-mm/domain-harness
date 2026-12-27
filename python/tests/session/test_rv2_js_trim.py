"""RV2-W02-6（TS trim 的空白集合 ≠ Python str.strip()）的「改回原样即失败」测试。

TS `!reason.trim()`（native-workflow-composition.ts:345）用 ECMAScript 空白集合：
裁 U+0009–U+000D、U+0020、U+00A0、U+1680、U+2000–U+200A、U+2028、U+2029、U+202F、
U+205F、U+3000、U+FEFF；不去 U+0085 与 U+001C–U+001F。Python `str.strip()` 相反
（去 U+0085 / U+001C–U+001F，不去 U+FEFF）。每个断言都先在 TS 基线 dist
（TS_BASELINE_SHA 7775242a，Node v22.23.3）实测后照抄（_tmp 探针 probe4.mjs）：
BOM-only reason → MODEL_INVALID_REQUEST；NEL-only / U+001C-only / 前后普通空白 → 接受。
"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from domain_harness.session._composition import (
    StandardWorkflowSession,
    managed_model_call,
)

from .test_semantics_session import COMPLETION, CONTROL, ok

MANAGED_LIMITS = {"maxCalls": 10, "maxSteps": 12, "maxDepth": 3}

_PROFILE = {
    "id": "p1", "protocol": "openai-chat", "model": "model-p1",
    "credential": lambda: "test-credential",
    "features": {"tools": False, "jsonSchema": False, "toolsWithJsonSchema": False},
    "limits": {"requestBytes": 2048, "responseBytes": 2048, "maxOutputTokens": 100, "timeoutMs": 30000},
}


def _model_control() -> dict:
    return {
        "limits": {**CONTROL["limits"], "model": {"maxCalls": 8, "maxRetries": 4, "maxOutputTokens": 100}},
        "knowledge": CONTROL["knowledge"],
        "current": CONTROL["current"],
    }


def _run_model_call(reason: str) -> dict:
    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, _model_control())

        async def action(root: Any) -> Any:
            request = {
                "system": "test", "input": [], "tools": [], "output": {"kind": "text"},
                "maxOutputTokens": 16, "requestKey": "k1", "action": "initial", "reason": reason,
            }
            usage = {"input": None, "output": None, "total": None, "kind": "unavailable"}

            async def action_fn(id_: str, attempt: int, check: Any, signal: Any, stamp: str, prepared: Any) -> Any:
                return {"outcome": ok("v2"), "usage": usage, "retryable": False}

            def prepare(stamp: str, output: int) -> Any:
                return ok(None)

            return await managed_model_call(root, _PROFILE, request, prepare, action_fn)

        return await session.run(action, COMPLETION)

    return asyncio.run(go())


@pytest.mark.parametrize(
    "reason,expect_complete",
    [
        pytest.param("\ufeff", False, id="reason-bom-only"),
        pytest.param("\u0085", True, id="reason-nel-only"),
        pytest.param("\u001c", True, id="reason-fs-only-u001c"),
        pytest.param("  need completion  ", True, id="reason-padded-spaces"),
        pytest.param("need completion", True, id="reason-plain"),
    ],
)
def test_model_reason_trim_follows_ecmascript_whitespace_set(reason: str, expect_complete: bool) -> None:
    result = _run_model_call(reason)
    if expect_complete:
        assert result == ok("v2"), result
    else:
        assert result == {
            "status": "FAILED",
            "reason": {"code": "MODEL_INVALID_REQUEST", "message": "Managed workflow did not complete"},
        }, result


def test_model_reason_byte_limit_measures_untrimmed_original() -> None:
    # TS `Buffer.byteLength(reason)` 量未裁剪原串：1023 个 ASCII 字符加前后空白仍 ≤ 1024 字节。
    padded = " " + "x" * 1022 + " "
    assert len(padded.encode("utf-8")) == 1024
    result = _run_model_call(padded)
    assert result == ok("v2"), result
    # 超过 1024 字节（按原串计）仍然拒绝。
    oversize = "x" * 1025
    assert _run_model_call(oversize) == {
        "status": "FAILED",
        "reason": {"code": "MODEL_INVALID_REQUEST", "message": "Managed workflow did not complete"},
    }
