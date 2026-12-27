"""B05 public surface check driven by API.tsv (`task == 'B05'`) and inventory.json members.

Checks importability from `domain_harness.database`, member completeness (properties via
`typing.get_type_hints`/`__annotations__`, methods via callable class/instance attributes and
signatures), callability for class/function kinds, factory-only trusted provenance, and type alias
structure — never mere export counts.
"""
from __future__ import annotations

import inspect
import os
import subprocess
import sys
import typing
from pathlib import Path
from typing import Any, get_type_hints

import dh_oracle
import pytest
from dh_oracle import inventory as oracle_inventory

import domain_harness
import domain_harness.database as db_mod

DB_TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = DB_TESTS_DIR.parents[2]
API_TSV_REL = "docs/implementation/python/0.1.0/API.tsv"
INVENTORY_PATH = REPO_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"


def _b05_rows(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    # Dispatch-specified call uses a path relative to worktree root; pin CWD for the call explicitly.
    monkeypatch.chdir(REPO_ROOT)
    rows = [r for r in dh_oracle.inventory.load_api_tsv("docs/implementation/python/0.1.0/API.tsv") if r["task"] == "B05"]
    return rows


def _member_matches_inventory_kind(py_cls: type, member_name: str, inv_member_kind: str, scope: str) -> bool:
    if inv_member_kind == "method":
        attr = getattr(py_cls, member_name, None)
        return callable(attr)
    # property: present in type hints or a Python property descriptor (or non-callable attr on Protocol/TypedDict)
    hints = get_type_hints(py_cls)
    if member_name in hints:
        return True
    attr = getattr(py_cls, member_name, None)
    return isinstance(attr, property) or (attr is not None and not callable(attr))


def test_b05_api_tsv_surface_complete(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = _b05_rows(monkeypatch)
    assert len(rows) == 9
    assert {r["kind"] for r in rows} == {"class", "type"}
    assert sum(1 for r in rows if r["kind"] == "class") == 2
    assert sum(1 for r in rows if r["kind"] == "type") == 7
    assert set(db_mod.__all__) == {r["python"] for r in rows}
    assert set(r["ts"] for r in rows) == set(r["python"] for r in rows)  # B05 names identical on both sides

    inv = oracle_inventory.load_inventory(INVENTORY_PATH)
    inv_by_name = inv.by_name()
    # Verify oracle reference inventory itself agrees with frozen API.tsv on all 206 exports.
    api_tsv_path = REPO_ROOT / API_TSV_REL
    assert oracle_inventory.verify_inventory(inv, oracle_inventory.load_api_tsv(api_tsv_path)) == []

    db_instance: db_mod.SQLiteDatabaseElement | None = None
    try:
        db_instance = db_mod.SQLiteDatabaseElement(":memory:")

        for row in rows:
            py_name = row["python"]
            assert hasattr(db_mod, py_name), f"{py_name} not importable from domain_harness.database"
            obj = getattr(db_mod, py_name)
            kind = row["kind"]
            members = dh_oracle.inventory.api_members(row)
            inv_entry = inv_by_name[row["ts"]]
            assert inv_entry["form"] == kind
            inv_members = oracle_inventory.member_index(inv_entry)

            if kind in ("class", "function"):
                assert callable(obj), f"{py_name} ({kind}) must be callable"
            if kind == "class":
                assert isinstance(obj, type)
                for scope, _member in members:
                    assert scope is None or scope == "static"
                if py_name == "SQLiteDatabaseElement":
                    # Members: select, transaction, close — all callable on class and live instance.
                    assert {m for _s, m in members} == {"select", "transaction", "close"}
                    for _scope, m in members:
                        assert callable(getattr(obj, m, None)), f"class member {m} missing on class"
                        inst_attr = getattr(db_instance, m, None)
                        assert callable(inst_attr), f"{m} not callable on instance"
                    sig_select = inspect.signature(obj.select)
                    assert list(sig_select.parameters) == ["self", "sql", "parameters", "limit"]
                    assert get_type_hints(obj.select).get("limit") is int
                    sig_tx = inspect.signature(obj.transaction)
                    assert list(sig_tx.parameters) == ["self", "work"]
                    assert get_type_hints(obj.transaction).get("return") is not None
                    sig_close = inspect.signature(obj.close)
                    assert list(sig_close.parameters) == ["self"]
                    assert get_type_hints(obj.close).get("return") is type(None)
                elif py_name == "SQLiteDatabaseError":
                    hints = get_type_hints(obj)
                    assert {m for _s, m in members} == {"primaryCode", "rollbackCode", "code", "stage"}
                    for _scope, m in members:
                        assert m in hints and m in obj.__annotations__
                    # Property existence semantics: code/stage on instances, details only when supplied.
                    e1 = obj("BUSY", "read")
                    assert e1.code == "BUSY" and e1.stage == "read" and e1.name == "SQLiteDatabaseError"
                    assert not hasattr(e1, "primaryCode") and not hasattr(e1, "rollbackCode")
                    e2 = obj("ROLLBACK_FAILED", "transaction", {"primaryCode": "IO", "rollbackCode": "BUSY"})
                    assert e2.primaryCode == "IO" and e2.rollbackCode == "BUSY"
                    assert str(e2) == "DH_STD_SQLITE_ROLLBACK_FAILED (transaction)" and e2.message == str(e2)
                # Cross-check every declared inventory member is present on the Python class.
                for (mscope, mname), mdata in inv_members.items():
                    if mscope in ("instance", "static", "constructor"):
                        mapped = "aclose" if mname == "[Symbol.asyncDispose]" else mname
                        if mscope == "constructor":
                            assert callable(obj)
                        else:
                            assert _member_matches_inventory_kind(obj, mapped, mdata["kind"], mscope), (
                                f"{py_name}.{mname} ({mdata['kind']}) missing"
                            )
            else:
                # kind == 'type': prove existence via get_type_hints / __annotations__ / TypeAliasType.
                assert obj is not None and (isinstance(obj, (type, typing.TypeAliasType)) or typing.get_origin(obj) is not None)
                mod_ann = getattr(db_mod, "__annotations__", {})
                typed_dict_like = isinstance(obj, type) and (typing.is_typeddict(obj) or get_type_hints(obj) != {})
                if members:
                    assert typed_dict_like or obj is db_mod.SQLiteTransaction
                    hints = get_type_hints(obj)
                    for _scope, m in members:
                        mapped = "aclose" if m == "[Symbol.asyncDispose]" else m
                        assert mapped in hints or callable(getattr(obj, mapped, None)), f"{py_name}.{mapped} type member missing"
                # Specific per-type structural assertions:
                if py_name == "SQLiteDatabaseOptions":
                    hints = get_type_hints(obj)
                    assert set(hints) == {"readOnly", "busyTimeoutMs"}
                    assert obj.__optional_keys__ == frozenset({"readOnly", "busyTimeoutMs"})
                    assert obj.__required_keys__ == frozenset()
                    assert hints["readOnly"] is bool
                elif py_name == "SQLiteTerminalFailureDetails":
                    hints = get_type_hints(obj)
                    assert set(hints) == {"primaryCode", "rollbackCode"}
                    assert obj.__optional_keys__ == frozenset({"primaryCode", "rollbackCode"})
                    assert obj.__required_keys__ == frozenset()
                elif py_name == "SQLiteTransaction":
                    hints = get_type_hints(obj)
                    assert hints.get("active") is bool
                    for m in ("run", "get"):
                        fn = getattr(obj, m)
                        assert callable(fn)
                        fhints = get_type_hints(fn)
                        assert "sql" in fhints and "return" in fhints
                    assert "active" in obj.__annotations__
                elif py_name == "SQLiteScalar":
                    assert "SQLiteScalar" in mod_ann
                    args = typing.get_args(obj)
                    assert {str(a) for a in args} == {str(typing.get_args(db_mod.SQLiteScalar)[i]) for i in range(len(args))}
                    assert str in args and float in args and int in args and bytes in args and type(None) in args
                elif py_name == "SQLiteErrorCode":
                    assert "SQLiteErrorCode" in mod_ann
                    vals = typing.get_args(obj)
                    assert len(vals) == 16 and len(set(vals)) == 16
                    expected_vals = {
                        "INVALID_INPUT", "CLOSED", "BUSY", "LOCKED", "READONLY", "CONSTRAINT", "IO", "OPEN",
                        "AUTH", "SQL", "REENTRANT", "INACTIVE_TX", "ASYNC_TX", "LIMIT", "COMMIT_UNKNOWN", "ROLLBACK_FAILED",
                    }
                    assert set(vals) == expected_vals
                elif py_name == "SQLiteFailureOrigin":
                    assert "SQLiteFailureOrigin" in mod_ann
                    assert set(typing.get_args(obj)) == set(typing.get_args(db_mod.SQLiteErrorCode)) | {"BUSINESS"}
                elif py_name == "SQLiteNonThenable":
                    assert isinstance(obj, typing.TypeAliasType) and obj.__name__ == "SQLiteNonThenable"
                    assert obj[int] is not None  # generic conditional-type stand-in is subscriptable

                # Also check `inventory.json` contract-scope property members exist in type hints / attrs:
                for (mscope, mname), mdata in inv_members.items():
                    if mscope == "contract":
                        assert mname in get_type_hints(obj) or mname in getattr(obj, "__annotations__", {}) or hasattr(obj, mname)
    finally:
        if db_instance is not None:
            db_instance.close()


def test_inventory_definitions_match_type_shapes() -> None:
    inv = oracle_inventory.load_inventory(INVENTORY_PATH).by_name()
    # TS definition text for `SQLiteErrorCode` and `SQLiteFailureOrigin` matches runtime Literal args.
    code_def = inv["SQLiteErrorCode"]["definition"]
    for code in typing.get_args(db_mod.SQLiteErrorCode):
        assert f"'{code}'" in code_def
    assert "'BUSINESS'" in inv["SQLiteFailureOrigin"]["definition"]
    assert "pageSize" not in inv["SQLiteDatabaseOptions"]["definition"]
    assert "busyTimeoutMs" in inv["SQLiteDatabaseOptions"]["definition"]
    assert inv["SQLiteTransaction"]["definition"].find("readonly active: boolean") >= 0


def test_trusted_provenance_only_via_factory_and_no_root_pollution() -> None:
    # Public constructor instance is NOT trusted (tested behaviorally here and in fault scenarios).
    from domain_harness.database._errors import _trusted_of, _sdk_error, _failure_origin

    pub = db_mod.SQLiteDatabaseError("SQL", "open")
    assert _trusted_of(pub) is None and _failure_origin(pub) == "BUSINESS"
    internal = _sdk_error("SQL", "open")
    assert _trusted_of(internal) == ("SQL", "open") and _failure_origin(internal) == "SQL"
    pub2 = db_mod.SQLiteDatabaseError("BUSY", "write")
    assert _failure_origin(pub2) == "BUSINESS"

    root_public = [n for n in dir(domain_harness) if not n.startswith("_")]
    assert "SQLiteDatabaseElement" not in root_public and "SQLiteDatabaseError" not in root_public
    assert len(db_mod.__all__) == 9 and all(n.startswith("SQLite") for n in db_mod.__all__)


def test_submodule_imports_cleanly_without_dh_oracle(tmp_path: Path) -> None:
    """Fresh isolated interpreter: production module never imports test-only dh_oracle."""
    python_dir = DB_TESTS_DIR.parents[1]
    src_dir = python_dir / "src"
    code_body = (
        "import domain_harness.database as d; "
        "assert 'dh_oracle' not in sys.modules; "
        "assert len(d.__all__) == 9; "
        "db = d.SQLiteDatabaseElement(':memory:'); "
        "assert db.select('SELECT 42 AS v', [], 1) == [{'v': 42}]; "
        "db.close(); "
        "import domain_harness; "
        "assert not hasattr(domain_harness, 'SQLiteDatabaseElement'); "
        "print('STANDALONE_OK')"
    )
    full_code = f"import sys; sys.path.insert(0, {str(src_dir)!r}); " + code_body
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-c", full_code],
        cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "STANDALONE_OK"
