"""AC01. The same probe runs against source and a separately installed wheel."""

import inspect
import re
from pathlib import Path

import domain_harness as sdk
import pytest
from dh_oracle.inventory import load_api_tsv, load_inventory, verify_inventory
from testkit import assert_task_exports

PYTHON = Path(__file__).resolve().parents[2]
ROWS = load_api_tsv(PYTHON.parent / "docs/implementation/python/0.1.0/API.tsv")
INV = load_inventory(PYTHON / "validation/oracle/reference/inventory.json")
BY_NAME = INV.by_name()


def method_name(name):
    if name == "[Symbol.asyncDispose]":
        return "aclose"
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def arity(sig):
    """Count top-level TS arguments without splitting generic or callback types."""
    parts = []
    depth = 0
    text = ""
    for i, char in enumerate(sig):
        if char in "(<[{":
            if char == "(" and not depth:
                parts = []
                depth = 1
                text = ""
                continue
            depth += 1
        elif char in ")]}>" and not (char == ">" and sig[i - 1] == "="):
            depth -= 1
            if not depth and char == ")":
                if text.strip():
                    parts.append(text)
                break
        if depth == 1 and char == ",":
            parts.append(text)
            text = ""
        elif depth:
            text += char
    return sum("?" not in a.split(":")[0] for a in parts), len(parts)


def check_signature(fn, signatures, receiver=False):
    parameters = list(inspect.signature(fn).parameters.values())[int(receiver) :]
    positional = [
        p for p in parameters if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
    ]
    required = sum(p.default is p.empty for p in positional)
    for sig in signatures:
        lo, hi = arity(sig)
        assert required <= lo and (
            len(positional) >= hi or any(p.kind == p.VAR_POSITIONAL for p in parameters)
        ), (fn, sig, required, len(positional), lo, hi)
        if inspect.iscoroutinefunction(fn):
            assert "Promise" in sig


def check_member(cls, m):
    name = method_name(m["name"])
    if cls is sdk.SQLiteDatabaseError:
        instance = cls("SQL", "open", {"primaryCode": "SQL", "rollbackCode": "BUSY"})
        assert hasattr(instance, m["name"])
        return
    raw = inspect.getattr_static(cls, name)
    if cls is not sdk.WorkflowElement:
        assert not getattr(raw, "__isabstractmethod__", False)
    static = m["scope"] == "static"
    if m["kind"] == "property":
        assert isinstance(raw, property) and raw.fset is None
        return
    assert isinstance(raw, (staticmethod, classmethod)) == static
    check_signature(getattr(cls, name), m["calls"], not static)


def test_inventory():
    assert not verify_inventory(INV, ROWS)
    assert len(INV.values()) == 49 and len(INV.types()) == 157
    assert len(set(sdk.__all__)) == len(sdk.__all__) == 206
    assert set(sdk.__all__) == {r["python"] for r in ROWS}
    assert (Path(sdk.__file__).parent / "py.typed").is_file()
    assert sdk.__version__ == "0.1.0"
    namespace = {}
    exec("from domain_harness import *", namespace)  # noqa: S102 - fixed import statement
    assert namespace.keys() - {"__builtins__"} == set(sdk.__all__)
    assert not {
        n
        for n in dir(sdk)
        if not n.startswith("_")
        and n not in sdk.__all__
        and not inspect.ismodule(getattr(sdk, n))
    }
    for name in (
        "UNDEFINED",
        "_BoundDefinition",
        "ManagedRuntime",
        "execute_declared_child",
        "WorkflowResourceLedger",
    ):
        assert not hasattr(sdk, name)
    for task, module in {r["task"]: sdk._MODULES[r["python"]] for r in ROWS}.items():
        assert_task_exports(task, module)


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["python"])
def test_export(row):
    entry = BY_NAME[row["ts"]]
    obj = getattr(sdk, row["python"])
    assert obj is not None
    if row["kind"] == "type":
        assert entry["kind"] == "type"
        return
    if row["kind"] == "function":
        assert inspect.isfunction(obj)
        check_signature(obj, entry["signatures"])
        return
    assert inspect.isclass(obj)
    if entry["access"] == "factory":
        with pytest.raises((TypeError, ValueError, RuntimeError)):
            obj()
    elif entry["access"] == "public":
        check_signature(obj, entry["signatures"])
    for m in entry["members"]:
        check_member(obj, m)


def test_deleted_member_is_detected(monkeypatch):
    entry = BY_NAME["ClientWorkflowStoreElement"]
    member = next(m for m in entry["members"] if m["name"] == "bind")
    monkeypatch.delattr(sdk.ClientWorkflowStoreElement, "bind")
    with pytest.raises(AttributeError):
        check_member(sdk.ClientWorkflowStoreElement, member)


def test_static_exports_match_runtime():
    """Keep the dynamic loader invisible to static import resolution."""
    import ast

    tree = ast.parse(Path(sdk.__file__).read_text(encoding="utf8"))
    guarded = [node for node in tree.body if isinstance(node, ast.If)]
    static = next(n for n in guarded if ast.unparse(n.test) == "_typing.TYPE_CHECKING")
    actual = {
        a.asname: n.module
        for n in static.body
        if isinstance(n, ast.ImportFrom)
        for a in n.names
        if a.asname == a.name
    }
    assert actual == sdk._MODULES
    runtime = next(
        n for n in guarded if ast.unparse(n.test) == "not _typing.TYPE_CHECKING"
    )
    assert [
        n.name
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef)
        and n.name == "__getattr__"
        and n in runtime.body
    ] == ["__getattr__"]
    assert not any(
        isinstance(n, ast.FunctionDef) and n.name == "__getattr__" for n in tree.body
    )


def test_inherited_abstract_method_is_not_an_implementation(monkeypatch):
    entry = BY_NAME["XStateWorkflowElement"]
    member = next(m for m in entry["members"] if m["name"] == "run")
    monkeypatch.delattr(sdk.XStateWorkflowElement, "run")
    with pytest.raises(AssertionError):
        check_member(sdk.XStateWorkflowElement, member)


def test_external_index_is_current():
    from .index_api import render

    lines = list(render())
    assert len(lines[5:]) == 206
    assert (PYTHON / "examples/API.md").read_text(encoding="utf8").splitlines() == [
        line for idx, v in enumerate(lines) for line in ([v, ""] if idx < 3 else [v])
    ]
