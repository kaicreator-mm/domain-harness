"""M01 API.tsv / inventory surface verification (7 declarations, members, package isolation)."""
from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import sys
from pathlib import Path
import typing

import dh_oracle.inventory as oracle_inventory
from domain_harness.model import (
    ModelElement,
    ModelProfile,
    ModelRequest,
    ModelToolCall,
    ModelToolDescription,
    ModelToolResult,
    ModelTurn,
)
from testkit import assert_task_exports, task_export_probe

EXPECTED_ROWS = 7
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _m01_rows() -> list[dict[str, str]]:
    api_path = _repo_root() / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
    rows = [r for r in oracle_inventory.load_api_tsv(api_path) if r["task"] == "M01"]
    assert len(rows) == EXPECTED_ROWS
    assert {r["ts"] for r in rows} == {
        "ModelElement", "ModelProfile", "ModelRequest", "ModelToolCall", "ModelToolDescription", "ModelToolResult", "ModelTurn",
    }
    return rows


def test_api_tsv_rows_match_inventory_members_and_sources() -> None:
    rows = _m01_rows()
    inv = oracle_inventory.load_inventory(_repo_root() / "python" / "validation" / "oracle" / "reference" / "inventory.json")
    by_name = inv.by_name()
    module = importlib.import_module("domain_harness.model")
    assert module.__all__ == [
        "ModelElement",
        "ModelProfile",
        "ModelRequest",
        "ModelToolCall",
        "ModelToolDescription",
        "ModelToolResult",
        "ModelTurn",
    ]
    for row in rows:
        assert row["python"] == row["ts"], f"M01 Python mapping renamed {row['ts']}?"
        assert hasattr(module, row["python"])
        obj = getattr(module, row["python"])
        export = by_name[row["ts"]]
        assert export["form"] == row["kind"]
        assert export["family"] == "workflow"
        if row["kind"] == "class":
            assert export.get("access") == "public"
        members = oracle_inventory.member_index(export)
        for scope, member_name in oracle_inventory.api_members(row):
            if scope is None:
                assert any(k[1] == member_name for k in members), (row["ts"], member_name)
            else:
                assert (scope, member_name) in members
        assert row["source"].startswith(("model.ts:", "model-contract.ts:"))


def test_model_element_class_members_signature_and_privacy() -> None:
    assert isinstance(ModelElement, type) and callable(ModelElement)
    inv = oracle_inventory.load_inventory(
        _repo_root() / "python" / "validation" / "oracle" / "reference" / "inventory.json"
    ).by_name()["ModelElement"]
    member_names = {(m["scope"], m["name"], m["kind"]) for m in inv["members"]}
    assert ("instance", "generate", "method") in member_names

    sig = inspect.signature(ModelElement.generate)
    params = list(sig.parameters.values())
    assert [p.name for p in params] == ["self", "root", "request"]
    assert params[1].default is inspect.Parameter.empty
    assert params[2].default is inspect.Parameter.empty
    assert inspect.iscoroutinefunction(ModelElement.generate)

    element = ModelElement({
        "id": "openai-chat", "protocol": "openai-chat", "endpoint": "http://127.0.0.1:9/v1/chat/completions",
        "model": "fixture-model", "credential": lambda: "test-credential",
        "features": {"tools": True, "jsonSchema": True, "toolsWithJsonSchema": True},
        "limits": {"requestBytes": 4096, "responseBytes": 4096, "maxOutputTokens": 32, "timeoutMs": 1000},
        "tokenField": "max_completion_tokens",
    })
    public_attrs = sorted(a for a in dir(element) if not a.startswith("_"))
    assert public_attrs == ["generate"]


def test_typed_dict_shapes_annotations_and_not_required_runtime() -> None:
    inv_exports = oracle_inventory.load_inventory(
        _repo_root() / "python" / "validation" / "oracle" / "reference" / "inventory.json"
    ).by_name()
    mapping = {
        "ModelProfile": ModelProfile,
        "ModelRequest": ModelRequest,
        "ModelToolCall": ModelToolCall,
        "ModelToolDescription": ModelToolDescription,
        "ModelToolResult": ModelToolResult,
    }
    for name, td in mapping.items():
        assert typing.is_typeddict(td)
        export = inv_exports[name]
        assert export["form"] == "type"
        contract_members = [m for m in export["members"] if m["scope"] == "contract"]
        expected_names = {m["name"] for m in contract_members}
        assert set(td.__annotations__.keys()) == expected_names, name
        req_keys = set(td.__required_keys__)
        opt_keys = set(td.__optional_keys__)
        assert req_keys.isdisjoint(opt_keys)
        assert req_keys | opt_keys == expected_names
        hints_extra = typing.get_type_hints(td, include_extras=True)
        for m in contract_members:
            if m["optional"]:
                assert m["name"] in opt_keys
                assert typing.get_origin(hints_extra[m["name"]]) is typing.NotRequired
            else:
                assert m["name"] in req_keys

    profile_required = {"id", "protocol", "endpoint", "model", "credential", "features", "limits"}
    profile_optional = {"thinking", "tokenField", "anthropicVersion"}
    assert set(ModelProfile.__required_keys__) == profile_required
    assert set(ModelProfile.__optional_keys__) == profile_optional
    assert set(ModelToolCall.__required_keys__) == {"id", "name", "input"}
    assert set(ModelToolDescription.__required_keys__) == {"name", "description", "inputSchema"}
    assert set(ModelToolResult.__required_keys__) == {"callId", "value", "error"}
    request_hints = typing.get_type_hints(ModelRequest)
    for field_name in ("system", "input", "tools", "output", "maxOutputTokens", "requestKey", "action", "reason"):
        assert field_name in request_hints


def test_model_turn_value_shape_is_frozen_and_identity_keyed() -> None:
    """ModelTurn 是运行值类型：冻结 dataclass，可弱引用，字段与 inventory 一致。"""
    assert dataclasses.is_dataclass(ModelTurn)
    turn = ModelTurn(requestId="req-1", attempt=2, text="ok", calls=(), usage={"input": None, "output": None, "total": None, "kind": "unavailable"})
    inv_exports = oracle_inventory.load_inventory(
        _repo_root() / "python" / "validation" / "oracle" / "reference" / "inventory.json"
    ).by_name()["ModelTurn"]
    contract_members = [m for m in inv_exports["members"] if m["scope"] == "contract"]
    assert {m["name"] for m in contract_members} == {"requestId", "attempt", "text", "json", "calls", "usage"}
    with __import__("pytest").raises(dataclasses.FrozenInstanceError):
        turn.text = "mutated"  # type: ignore[misc]
    import weakref

    ref = weakref.ref(turn)
    assert ref() is turn
    # 字段名保持 TS 原名（camelCase），json 缺省等价 TS 可选键缺省。
    assert turn.json is None
    assert turn.requestId == "req-1" and turn.attempt == 2


def test_importing_model_subpackage_does_not_touch_root_public_surface() -> None:
    """导入本模块子包不触碰根公开面，子解释器前后快照零新增。"""
    import os
    import re
    import subprocess

    expected = assert_task_exports("M01", "model")
    if not expected:
        root_source = (_repo_root() / "python" / "src" / "domain_harness" / "__init__.py").read_text(encoding="utf-8")
        for name in ("ModelElement", "ModelProfile", "ModelRequest", "ModelTurn"):
            assert re.search(rf"\b{name}\b", root_source) is None, f"root package re-exports {name}"

    script = (
        "import json\n"
        "import domain_harness\n"
        "before = set(dir(domain_harness))\n"
        "import domain_harness.model\n"
        "after = set(dir(domain_harness))\n"
        "names = ('ModelElement', 'ModelProfile', 'ModelRequest', 'ModelToolCall',"
        " 'ModelToolDescription', 'ModelToolResult', 'ModelTurn')\n"
        "print(json.dumps({'added': sorted(after - before),"
        " 'leaked': sorted(n for n in names if hasattr(domain_harness, n))}))\n"
    )
    completed = subprocess.run(
        [sys.executable, "-B", "-c", script + task_export_probe("M01", "model")],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(_repo_root() / "python" / "src")},
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    api_names = {"ModelElement", "ModelProfile", "ModelRequest", "ModelToolCall", "ModelToolDescription", "ModelToolResult", "ModelTurn"}
    assert set(payload["leaked"]) == expected
    assert not (set(payload["added"]) & api_names), payload["added"]


def test_module_inventory_docstring_lists_internal_seams() -> None:
    import domain_harness.model as module

    doc = module.__doc__ or ""
    seams = (
        "capture_profile", "prepare", "usage", "decode", "unavailable",
        "begin_model_plan", "end_model_plan", "model_plan",
        "register_model_json", "is_model_json", "consume_model_json", "consumed_model_origin",
        "set_prepared_request_reader",
    )
    for seam in seams:
        assert seam in doc, f"module docstring must document internal seam {seam}"
    for name in seams:
        attribute = getattr(module, name)
        if name == "unavailable":
            assert hasattr(attribute, "__getitem__") and not isinstance(attribute, dict)
        else:
            assert callable(attribute), name


def test_fixed_ts_sha_matches_oracle_inventory_baseline() -> None:
    from .conftest import TS_SHA

    inventory = json.loads(
        (_repo_root() / "python" / "validation" / "oracle" / "reference" / "inventory.json").read_text(encoding="utf-8")
    )
    assert inventory["ts_sha"] == TS_SHA
