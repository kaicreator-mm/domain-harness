"""N01 API.tsv / inventory surface verification (8 declarations, members, TypedDicts, Protocol)."""
from __future__ import annotations

import collections.abc
import importlib
import inspect
import json
import subprocess
import sys
from pathlib import Path
import typing

import dh_oracle.inventory as oracle_inventory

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

from .helpers import API_TSV_PATH, INVENTORY_PATH

EXPECTED_ROWS = {
    "ExternalWorkflowElement": "ExternalWorkflowElement",
    "WorkflowCall": "WorkflowCall",
    "WorkflowEndpointElement": "WorkflowEndpointElement",
    "WorkflowEndpointOptions": "WorkflowEndpointOptions",
    "WorkflowIdentity": "WorkflowIdentity",
    "WorkflowReply": "WorkflowReply",
    "WorkflowTransport": "WorkflowTransport",
    "httpWorkflowTransport": "http_workflow_transport",
}


def _n01_rows() -> list[dict[str, str]]:
    rows = [r for r in oracle_inventory.load_api_tsv(API_TSV_PATH) if r["task"] == "N01"]
    assert len(rows) == 8
    assert {r["ts"] for r in rows} == set(EXPECTED_ROWS)
    return rows


def test_api_tsv_rows_match_inventory_members_and_form() -> None:
    rows = _n01_rows()
    inv = oracle_inventory.load_inventory(INVENTORY_PATH)
    by_name = inv.by_name()
    rel_api = Path("docs/implementation/python/0.1.0/API.tsv")
    if rel_api.is_file():
        rel_rows = [r for r in oracle_inventory.load_api_tsv(rel_api) if r["task"] == "N01"]
        assert rel_rows == rows

    module = importlib.import_module("domain_harness.external")
    for row in rows:
        assert row["python"] == EXPECTED_ROWS[row["ts"]]
        assert hasattr(module, row["python"])
        obj = getattr(module, row["python"])
        export = by_name[row["ts"]]
        assert export["form"] == row["kind"]
        assert export["family"] == "workflow"
        assert export.get("access") in ("public", None)
        members = oracle_inventory.member_index(export)
        for scope, member_name in oracle_inventory.api_members(row):
            if scope is None:
                assert any(k[1] == member_name for k in members), (row["ts"], member_name)
            else:
                assert (scope, member_name) in members
        assert row["source"].startswith("standard-external-workflow.ts:") or row["source"].startswith(
            "standard-workflow-http.ts:"
        )


def test_module_all_is_exactly_the_eight_declarations() -> None:
    module = importlib.import_module("domain_harness.external")
    assert set(module.__all__) == set(EXPECTED_ROWS.values())
    assert len(module.__all__) == 8


def test_root_package_does_not_reexport_n01_names() -> None:
    """本模块的公开名字没有被根包重导出（不写死兄弟模块集合）。"""
    import domain_harness

    for name in EXPECTED_ROWS.values():
        assert not hasattr(domain_harness, name), f"root package unexpectedly re-exports {name}"


def test_importing_module_only_binds_declared_names(tmp_path: Path) -> None:
    """子解释器前后快照：导入本模块只新增本模块绑定的属性（无根公开面泄漏）。"""
    python_dir = Path(__file__).resolve().parents[2]
    src_dir = python_dir / "src"
    code_body = (
        "import sys, json;"
        "before = set(sys.modules);"
        "import domain_harness.external as m;"
        "after = set(sys.modules);"
        "new = sorted(n for n in after - before if n.startswith('domain_harness'));"
        "print(json.dumps(new));"
        "import domain_harness as root;"
        "names = ['ExternalWorkflowElement', 'WorkflowCall', 'WorkflowEndpointElement',"
        " 'WorkflowEndpointOptions', 'WorkflowIdentity', 'WorkflowReply', 'WorkflowTransport',"
        " 'http_workflow_transport'];"
        "assert all(not hasattr(root, n) for n in names);"
        "assert len(m.__all__) == 8"
    )
    full_code = f"import sys; sys.path.insert(0, {str(src_dir)!r}); " + code_body
    env = dict(__import__("os").environ)
    env.pop("PYTHONPATH", None)
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-c", full_code],
        cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    new_modules = json.loads(proc.stdout.strip().splitlines()[-1])
    unexpected = {
        n for n in new_modules
        if not n.startswith(("domain_harness.external", "domain_harness.base", "domain_harness.session",
                             "domain_harness.http", "domain_harness.actor", "domain_harness.decision",
                             "domain_harness.query"))
    }
    unexpected.discard("domain_harness")
    assert not unexpected, f"unexpected domain_harness imports: {sorted(unexpected)}"


def test_endpoint_class_members_signature_and_awaitable_handle() -> None:
    assert isinstance(WorkflowEndpointElement, type) and callable(WorkflowEndpointElement)
    inv = oracle_inventory.load_inventory(INVENTORY_PATH).by_name()["WorkflowEndpointElement"]
    assert inv["form"] == "class"
    assert inv["signatures"] == ["(options: WorkflowEndpointOptions): WorkflowEndpointElement"]
    member_names = {(m["scope"], m["name"], m["kind"]) for m in inv["members"]}
    assert ("instance", "handle", "method") in member_names
    sig = inspect.signature(WorkflowEndpointElement.handle)
    assert list(sig.parameters) == ["self", "raw"]
    assert inspect.iscoroutinefunction(WorkflowEndpointElement.handle)
    el_sig = inspect.signature(WorkflowEndpointElement.__init__)
    assert list(el_sig.parameters) == ["self", "options"]

    instance = WorkflowEndpointElement(
        {
            "identity": {"contract": "c", "revision": "r", "packagePin": "a" * 64},
            "limits": {"maxCalls": 1, "maxSteps": 1, "maxDepth": 1},
            "authorize": lambda request: True,
            "handle": lambda input, root: {"status": "COMPLETE", "value": None},
        }
    )
    public_attrs = sorted(a for a in dir(instance) if not a.startswith("_"))
    assert public_attrs == ["handle"]
    assert callable(instance.handle)


def test_caller_class_members_signature_and_awaitable_invoke() -> None:
    inv = oracle_inventory.load_inventory(INVENTORY_PATH).by_name()["ExternalWorkflowElement"]
    assert inv["signatures"] == ["(identity: WorkflowIdentity, transport: WorkflowTransport): ExternalWorkflowElement"]
    member_names = {(m["scope"], m["name"], m["kind"]) for m in inv["members"]}
    assert ("instance", "invoke", "method") in member_names
    sig = inspect.signature(ExternalWorkflowElement.invoke)
    assert list(sig.parameters) == ["self", "root", "input", "current", "verify"]
    assert inspect.iscoroutinefunction(ExternalWorkflowElement.invoke)

    def transport(request, signal):
        return {
            "contract": request["contract"], "revision": request["revision"], "packagePin": request["packagePin"],
            "correlation": request["correlation"], "parentRun": request["parentRun"],
            "parentScope": request["parentScope"], "childRun": "child", "childScope": "scope",
            "outcome": {"status": "COMPLETE", "value": None},
        }

    instance = ExternalWorkflowElement(
        {"contract": "c", "revision": "r", "packagePin": "a" * 64}, transport
    )
    public_attrs = sorted(a for a in dir(instance) if not a.startswith("_"))
    assert public_attrs == ["invoke"]


def test_http_workflow_transport_signature_and_closure() -> None:
    assert callable(http_workflow_transport)
    assert inspect.iscoroutinefunction(http_workflow_transport) is False
    fn_sig = inspect.signature(http_workflow_transport)
    params = list(fn_sig.parameters.values())
    assert [p.name for p in params] == ["http", "url", "headers"]
    assert params[2].default is not inspect.Parameter.empty

    element = object()
    transport = http_workflow_transport(element, "http://127.0.0.1:0/workflow")
    assert callable(transport)
    assert inspect.iscoroutinefunction(transport)
    t_sig = inspect.signature(transport)
    assert list(t_sig.parameters) == ["request", "signal"]


def test_typed_dict_shapes_annotations_and_required_keys() -> None:
    inv_exports = oracle_inventory.load_inventory(INVENTORY_PATH).by_name()
    mapping = {
        "WorkflowIdentity": WorkflowIdentity,
        "WorkflowCall": WorkflowCall,
        "WorkflowReply": WorkflowReply,
        "WorkflowEndpointOptions": WorkflowEndpointOptions,
    }
    for name, td in mapping.items():
        assert typing.is_typeddict(td)
        export = inv_exports[name]
        assert export["form"] == "type"
        contract_members = [m for m in export["members"] if m["scope"] == "contract"]
        expected_names = {m["name"] for m in contract_members}
        assert set(td.__annotations__.keys()) == expected_names, name
        hints = typing.get_type_hints(td)
        assert set(hints.keys()) == expected_names, name
        assert set(td.__required_keys__) == expected_names, name
        assert set(td.__optional_keys__) == set(), name

    identity_hints = typing.get_type_hints(WorkflowIdentity)
    assert identity_hints == {"contract": str, "revision": str, "packagePin": str}
    call_hints = typing.get_type_hints(WorkflowCall)
    assert call_hints["correlation"] is str and call_hints["parentRun"] is str
    assert call_hints["parentScope"] is str
    reply_hints = typing.get_type_hints(WorkflowReply)
    assert reply_hints["childRun"] is str and reply_hints["childScope"] is str
    options_hints = typing.get_type_hints(WorkflowEndpointOptions)
    assert options_hints["identity"] is WorkflowIdentity
    assert typing.get_origin(options_hints["authorize"]) is collections.abc.Callable
    assert set(WorkflowReply.__required_keys__) == {
        "contract", "revision", "packagePin", "correlation", "parentRun", "parentScope",
        "childRun", "childScope", "outcome",
    }
    # TypedDict 继承：WorkflowCall/WorkflowReply 继承 WorkflowIdentity 的三字段。
    assert set(WorkflowIdentity.__annotations__) <= set(WorkflowCall.__annotations__)
    assert set(WorkflowIdentity.__annotations__) <= set(WorkflowReply.__annotations__)


def test_workflow_transport_protocol_runtime_checkable_callable() -> None:
    # runtime_checkable Protocol：任何带 __call__ 的对象都通过 isinstance 检查。
    assert isinstance(lambda request, signal: None, WorkflowTransport)

    async def async_transport(request, signal):  # 形参签名照合同
        return None

    assert isinstance(async_transport, WorkflowTransport)
    assert not isinstance("not-callable", WorkflowTransport)
    sig = inspect.signature(WorkflowTransport.__call__)
    assert list(sig.parameters) == ["self", "request", "signal"]
