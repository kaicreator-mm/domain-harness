"""``domain_harness.codec`` 公开值的类型样例（标准库 ``typing``，mypy/pyright 可直接检查）。

以 ``assert_type`` / ``get_type_hints`` / ``TypedDict`` 运行时元数据核对 49 项声明的注解形态；
定义 ``TypedDict`` 的 ``_types`` 模块没有 ``from __future__ import annotations``
（该标记会让 ``__required_keys__`` 判断出错，这里直接核对源文件头）。
"""
from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any, Literal, assert_type, get_args, get_origin, get_type_hints, is_typeddict

from domain_harness.base import JsonValue
from domain_harness.codec import (
    AcceptedWaitInput,
    ArtifactReference,
    ControlAction,
    DefinitionPin,
    DurableErrorCode,
    DurableRebindManifest,
    DurableReply,
    DurableStoreLimits,
    MemoryScope,
    RunPhase,
    WaitKind,
    WaitSpec,
    artifact_identity,
    default_durable_store_limits,
    validate_artifact_reference,
)
from domain_harness.codec._types import AcceptedReply, RejectedReply

TYPES_DIR = Path(__file__).resolve().parents[2] / "src" / "domain_harness" / "codec"


def test_typeddict_defining_module_has_no_future_annotations() -> None:
    """定义 ``TypedDict`` 的 ``_types.py`` 不得使用 ``from __future__ import annotations``
    （按 AST 核对真实 import 语句；不含 TypedDict 的实现模块不受此限）。"""
    import ast

    tree = ast.parse((TYPES_DIR / "_types.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module != "__future__", "_types.py must not import from __future__"


def test_runtime_values_have_return_annotations() -> None:
    hints = get_type_hints(default_durable_store_limits)
    assert hints["return"] is not None
    hints_internal = get_type_hints(artifact_identity)
    assert hints_internal["return"] is not None
    # TS artifactIdentity 同步（durable-artifact.ts:7）；validateArtifactReference 是 async。
    assert not inspect.iscoroutinefunction(artifact_identity)
    assert inspect.iscoroutinefunction(validate_artifact_reference)
    assert get_type_hints(validate_artifact_reference)["return"] is not None
    static_hints = get_type_hints(DurableRebindManifest.definition_digest)
    assert static_hints["return"] is not None
    declare_hints = get_type_hints(DurableRebindManifest.declare)
    assert declare_hints["return"] is not None


def test_assert_type_samples() -> None:
    limits = default_durable_store_limits()
    assert_type(limits, dict[str, Any])
    pin: DefinitionPin = {
        "definitionId": "d", "version": "1", "packageId": "p", "packageDigest": "a" * 64,
        "schemaVersion": 1, "codecId": "c", "codecVersion": 1, "codecManifestDigest": "b" * 64,
    }
    assert_type(pin["definitionId"], str)
    assert_type(pin["schemaVersion"], int)
    snapshot = default_durable_store_limits()
    assert_type(snapshot["maxRecordBytes"], int)
    accepted_reply: AcceptedReply = {"kind": "accepted", "value": "x"}
    assert_type(accepted_reply["value"], JsonValue)
    rejected_reply: RejectedReply = {"kind": "rejected", "code": "PIN_MISMATCH"}
    assert_type(rejected_reply["code"], DurableErrorCode)
    spec: WaitSpec = {
        "kind": "approval", "sourceId": "s", "correlation": "c", "decisionKey": "d",
        "inputCodecId": "i", "prompt": None,
    }
    assert_type(spec["correlation"], str)
    spec["expiresAt"] = 1.0
    artifact: ArtifactReference = {
        "id": "a", "owner": {"kind": "app", "id": "app"}, "runId": "r",
        "occurrenceId": "r", "resourceKind": "file", "version": "v",
    }
    assert_type(artifact["owner"], MemoryScope)
    artifact["digest"] = "d" * 64
    manifest = DurableRebindManifest.declare(lambda registry: None)
    assert_type(manifest, DurableRebindManifest)


def test_typeddict_metadata_matches_contract() -> None:
    assert is_typeddict(DurableStoreLimits)
    assert set(DurableStoreLimits.__required_keys__) == set(DurableStoreLimits.__annotations__)
    assert DurableStoreLimits.__optional_keys__ == set()
    assert is_typeddict(WaitSpec)
    assert set(WaitSpec.__optional_keys__) == {"expiresAt", "dueAt"}
    assert is_typeddict(AcceptedWaitInput)
    assert AcceptedWaitInput.__optional_keys__ == set()
    assert is_typeddict(ArtifactReference)
    assert ArtifactReference.__optional_keys__ == {"digest"}


def test_literal_unions_cover_ts_unions() -> None:
    assert set(get_args(DurableErrorCode)) == {
        "INVALID_DEFINITION", "PIN_MISMATCH", "CODEC_INVALID", "BOUND_EXCEEDED", "SCOPE_DENIED",
        "REVISION_CONFLICT", "OWNER_UNPROVEN", "OWNER_BUSY", "STALE_EPOCH", "CONTROL_STOPPED",
        "WAIT_MISMATCH", "WAIT_EXPIRED", "CONFLICT_ACTIVE", "STORE_UNADMITTED", "STORE_CORRUPT",
        "STORE_IO", "STORE_BUSY", "COMMIT_UNKNOWN", "RESTORE_UNPROVEN", "PROVIDER_UNKNOWN",
        "MODEL_UNKNOWN", "ARTIFACT_STALE", "CLOCK_UNPROVEN", "DEADLINE_EXPIRED", "BUDGET_EXHAUSTED",
    }
    assert set(get_args(WaitKind)) == {
        "user", "approval", "child", "external-job", "time", "dependency", "readback"}
    assert set(get_args(ControlAction)) == {"pause", "resume", "cancel"}
    assert set(get_args(RunPhase)) == {
        "CREATED", "RUNNING", "WAITING", "PAUSED", "RECOVERING", "UNKNOWN",
        "SUCCEEDED", "FAILED", "REJECTED", "CANCELLED", "TIMED_OUT"}
    assert get_args(DurableReply)[0] is not None
    assert get_origin(DurableReply) is not Literal
