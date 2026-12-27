"""B07 API.tsv / inventory surface verification (members, signatures, TypedDicts, callability)."""
from __future__ import annotations

import collections.abc
import importlib
import inspect
from pathlib import Path
import typing

import dh_oracle.inventory as oracle_inventory
from domain_harness.base import UNDEFINED
from domain_harness.http import (
    HttpElement,
    HttpLimits,
    HttpRequest,
    HttpResponse,
    request_http,
)

from .helpers import API_TSV_PATH, INVENTORY_PATH


def _b07_rows() -> list[dict[str, str]]:
    all_rows = oracle_inventory.load_api_tsv(API_TSV_PATH)
    rows = [r for r in all_rows if r["task"] == "B07"]
    assert len(rows) == 4
    assert {r["ts"] for r in rows} == {"HttpElement", "HttpLimits", "HttpRequest", "HttpResponse"}
    return rows


def test_api_tsv_rows_match_inventory_members_and_form() -> None:
    rows = _b07_rows()
    inv = oracle_inventory.load_inventory(INVENTORY_PATH)
    by_name = inv.by_name()
    rel_api = Path("docs/implementation/python/0.1.0/API.tsv")
    if rel_api.is_file():
        rel_rows = [r for r in oracle_inventory.load_api_tsv(rel_api) if r["task"] == "B07"]
        assert rel_rows == rows

    module = importlib.import_module("domain_harness.http")
    for row in rows:
        assert row["python"] == row["ts"], f"B07 Python mapping renamed {row['ts']}?"
        assert hasattr(module, row["python"])
        obj = getattr(module, row["python"])
        export = by_name[row["ts"]]
        assert export["form"] == row["kind"]
        assert export["family"] == "http"
        if row["kind"] in ("class", "function"):
            assert export.get("access") == "public"
        else:
            assert export.get("access") in (None, "public")
        members = oracle_inventory.member_index(export)
        for scope, member_name in oracle_inventory.api_members(row):
            if scope is None:
                assert any(k[1] == member_name for k in members), (row["ts"], member_name)
            else:
                assert (scope, member_name) in members
        # Exact TS declaration location in API.tsv points at standard-http.ts.
        assert row["source"].startswith("standard-http.ts:")


def test_http_element_class_members_signature_and_constructibility() -> None:
    assert isinstance(HttpElement, type) and callable(HttpElement)
    inv = oracle_inventory.load_inventory(INVENTORY_PATH).by_name()["HttpElement"]
    assert inv["form"] == "class"
    assert inv["access"] == "public" and inv["signatures"], "HttpElement is publicly constructible"
    member_names = {(m["scope"], m["name"], m["kind"]) for m in inv["members"]}
    assert ("instance", "request", "method") in member_names

    sig = inspect.signature(HttpElement.request)
    params = list(sig.parameters.values())
    assert [p.name for p in params] == ["self", "input", "signal"]
    assert params[1].default is inspect.Parameter.empty
    assert params[2].default is UNDEFINED
    assert inspect.iscoroutinefunction(HttpElement.request)
    hints = typing.get_type_hints(HttpElement.request)
    assert hints["input"] is HttpRequest
    assert hints["return"] is HttpResponse

    el = HttpElement({"requestBytes": 4, "responseBytes": 8, "timeoutMs": 100})
    public_attrs = sorted(a for a in dir(el) if not a.startswith("_"))
    assert public_attrs == ["request"]
    assert not hasattr(el, "limits")


def test_typed_dict_shapes_annotations_and_not_required_runtime() -> None:
    inv_exports = oracle_inventory.load_inventory(INVENTORY_PATH).by_name()
    mapping = {"HttpLimits": HttpLimits, "HttpRequest": HttpRequest, "HttpResponse": HttpResponse}
    for name, td in mapping.items():
        assert typing.is_typeddict(td)
        export = inv_exports[name]
        assert export["form"] == "type"
        contract_members = [m for m in export["members"] if m["scope"] == "contract"]
        expected_names = {m["name"] for m in contract_members}
        assert set(td.__annotations__.keys()) == expected_names
        hints = typing.get_type_hints(td)
        assert set(hints.keys()) == expected_names
        hints_extra = typing.get_type_hints(td, include_extras=True)
        req_keys = set(td.__required_keys__)
        opt_keys = set(td.__optional_keys__)
        assert req_keys.isdisjoint(opt_keys)
        assert req_keys | opt_keys == expected_names
        for m in contract_members:
            if m["optional"]:
                assert m["name"] in opt_keys
                assert typing.get_origin(hints_extra[m["name"]]) is typing.NotRequired
            else:
                assert m["name"] in req_keys

    limits_hints = typing.get_type_hints(HttpLimits)
    assert limits_hints == {
        "requestBytes": int,
        "responseBytes": int,
        "timeoutMs": int,
        "allowTrustedHttp": bool,
    }
    req_hints = typing.get_type_hints(HttpRequest)
    assert req_hints["url"] is str
    assert typing.get_origin(req_hints["method"]) is typing.Literal
    assert set(typing.get_args(req_hints["method"])) == {"GET", "POST"}
    assert typing.get_origin(req_hints["headers"]) is collections.abc.Mapping
    assert typing.get_args(req_hints["headers"]) == (str, str)
    assert req_hints["body"] is str
    resp_hints = typing.get_type_hints(HttpResponse)
    assert resp_hints == {"status": int, "body": str}

    assert set(HttpLimits.__required_keys__) == {"requestBytes", "responseBytes", "timeoutMs"}
    assert set(HttpLimits.__optional_keys__) == {"allowTrustedHttp"}
    assert set(HttpRequest.__required_keys__) == {"url", "method"}
    assert set(HttpRequest.__optional_keys__) == {"headers", "body"}
    assert set(HttpResponse.__required_keys__) == {"status", "body"}
    assert set(HttpResponse.__optional_keys__) == set()


def test_request_http_module_seam_for_m01_exists_and_awaitable() -> None:
    module = importlib.import_module("domain_harness.http")
    fn = module.request_http
    assert fn is request_http
    assert inspect.iscoroutinefunction(fn)
    params = inspect.signature(fn).parameters
    assert list(params) == ["limits", "input", "signal", "model"]
    assert params["model"].default is False
    hints = typing.get_type_hints(fn)
    assert hints["limits"] is HttpLimits
    assert hints["input"] is HttpRequest
    assert hints["return"] is HttpResponse
