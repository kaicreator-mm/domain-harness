"""``durable-artifact.ts`` 的 Python 移植：工件引用身份、登记 runner 与引用核验。

逐行对照 TS 基线 ``7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`` 的
``packages/domain-harness/src/durable-artifact.ts``（行号引用见各 docstring）。
"""
from __future__ import annotations

import json
import weakref
from typing import Any

from domain_harness.base import UNDEFINED
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined

from ._codec import canonical_durable_json
from ._contract import accepted
from ._js import freeze, is_plain_mapping, js_trim, utf8_len

_LIVE_ARTIFACTS: dict[int, tuple[Any, Any]] = {}


class _ArtifactScopeError(Exception):
    """TS ``Error('DH_ARTIFACT_SCOPE')``（``name='Error'``，无自有字段）。"""

    name = "Error"


def _live_runner(root: Any) -> Any:
    """TS ``liveArtifacts.get(root)``（身份键；弱引用尽力而为——普通 ``dict`` 根不可弱引用时
    持强引用，见 README 已解释差异）。"""
    entry = _LIVE_ARTIFACTS.get(id(root))
    if entry is None:
        return None
    ref, runner = entry
    if ref is None:
        return runner
    if ref() is not root:
        _LIVE_ARTIFACTS.pop(id(root), None)
        return None
    return runner


def _key_ok(value: Any, limits: Any) -> bool:
    """``durable-artifact.ts:11`` ``key``：字符串、JS trim 后非空、不含 NUL、字节 ≤ maxKeyBytes。"""
    return (
        is_type_instance(value, str)
        and bool(js_trim(value))
        and "\0" not in value
        and utf8_len(value) <= limits["maxKeyBytes"]
    )


def artifact_identity(ref: Any, run_id: Any, scope: Any, limits: Any) -> dict[str, Any]:
    """``durable-artifact.ts:7-17`` ``artifactIdentity``：只接受完整规范化引用；
    引用不包含文件内容或访问凭据。多余字段、错误归属、非法键一律 ``ARTIFACT_STALE``。"""
    try:
        canonical = canonical_durable_json(ref, limits, limits["maxRecordBytes"])
        if canonical["kind"] != "accepted":
            return canonical
        x = json.loads(canonical["value"])
        if (
            not x or not is_plain_mapping(x) or not x.get("owner") or x["owner"].get("kind") != "app"
            or x["owner"].get("id") != scope
            or x.get("runId") != run_id
            or x.get("occurrenceId") != run_id
            or not all(_key_ok(x.get(k), limits)
                       for k in ("id", "runId", "occurrenceId", "resourceKind", "version"))
            or not _key_ok(x["owner"].get("id"), limits)
            or (not is_undefined(x.get("digest", UNDEFINED))
                and not _key_ok(x.get("digest", UNDEFINED), limits))
        ):
            return {"kind": "rejected", "code": "ARTIFACT_STALE"}
        safe: dict[str, Any] = {
            "id": x["id"],
            "owner": {"kind": "app", "id": x["owner"]["id"]},
            "runId": x["runId"],
            "occurrenceId": x["occurrenceId"],
            "resourceKind": x["resourceKind"],
            "version": x["version"],
        }
        if not is_undefined(x.get("digest", UNDEFINED)):
            safe["digest"] = x["digest"]
        exact = canonical_durable_json(freeze(safe), limits, limits["maxRecordBytes"])
        if exact["kind"] == "accepted" and exact["value"] == canonical["value"]:
            return accepted({"ref": freeze(safe), "json": exact["value"]})
        return {"kind": "rejected", "code": "ARTIFACT_STALE"}
    except Exception:
        return {"kind": "rejected", "code": "ARTIFACT_STALE"}


def attach_durable_artifacts(root: Any, runner: Any) -> Any:
    """``durable-artifact.ts:20-22`` ``attachDurableArtifacts``（D03 登记；重复登记抛
    ``DH_ARTIFACT_SCOPE``）；返回取消挂钩。"""
    if _live_runner(root) is not None:
        raise _ArtifactScopeError("DH_ARTIFACT_SCOPE")
    try:
        ref: Any = weakref.ref(root, lambda _r, key=id(root): _LIVE_ARTIFACTS.pop(key, None))
    except TypeError:
        ref = None  # 普通 dict 等不可弱引用的根：身份登记持强引用，detach/覆盖时清理
    _LIVE_ARTIFACTS[id(root)] = (ref, runner)

    def detach() -> None:
        _LIVE_ARTIFACTS.pop(id(root), None)

    return detach


async def validate_artifact_reference(root: Any, ref: Any, verify: Any) -> dict[str, Any]:
    """``durable-artifact.ts:27-29`` ``validateArtifactReference``（根导出，async）：
    没有登记的 runner → ``rejected('CONTROL_STOPPED')``；否则 ``runner(ref, verify)``。
    每次使用必须通过真实外部当前性验证。"""
    runner = _live_runner(root)
    if runner is None:
        return {"kind": "rejected", "code": "CONTROL_STOPPED"}
    return await runner(ref, verify)


__all__ = [
    "artifact_identity",
    "attach_durable_artifacts",
    "validate_artifact_reference",
]
