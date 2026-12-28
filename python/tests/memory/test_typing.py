"""``domain_harness.memory`` 公开值的类型样例（标准库 ``typing``，mypy/pyright 可直接检查）。

以 ``assert_type`` / ``get_type_hints`` / ``TypedDict`` 运行时元数据核对 8 项声明的注解形态；
定义 ``TypedDict`` 的 ``_memory.py`` 没有 ``from __future__ import annotations``
（该标记会让 ``__required_keys__`` 判断出错，这里按 AST 核对源文件头）。
"""
from __future__ import annotations

import ast
import inspect
from pathlib import Path
from typing import Any, assert_type, get_type_hints, is_typeddict

import domain_harness.memory as memory_mod
from domain_harness.memory import (
    ContextProjection,
    MemorySelection,
    PreparedMemoryModelRequest,
)

MEMORY_DIR = Path(__file__).resolve().parents[2] / "src" / "domain_harness" / "memory"


def test_typeddict_defining_module_has_no_future_annotations() -> None:
    """定义 ``TypedDict`` 的 ``_memory.py`` 不得使用 ``from __future__ import annotations``。"""
    tree = ast.parse((MEMORY_DIR / "_memory.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module != "__future__", "_memory.py must not import from __future__"


def test_memory_selection_is_typeddict_with_two_required_keys() -> None:
    assert is_typeddict(MemorySelection)
    hints = get_type_hints(MemorySelection)
    assert set(hints) == {"required", "optional"}
    assert set(MemorySelection.__required_keys__) == {"required", "optional"}
    assert MemorySelection.__optional_keys__ == set()


def test_context_projection_fields_match_ts_interface() -> None:
    """``ContextProjection extends MemoryFacts``：四个事实字段 + current/两个 revision。"""
    import dataclasses

    assert dataclasses.is_dataclass(ContextProjection)
    fields = {f.name for f in dataclasses.fields(ContextProjection)}
    assert fields == {"memory", "required", "text", "complete", "current",
                      "projectionRevision", "sharedRevision"}
    assert all(f.type is not None for f in dataclasses.fields(ContextProjection))


def test_prepared_request_is_opaque_class() -> None:
    """``PreparedMemoryModelRequest`` 不公开任何字段（TS ``never`` 品牌 + 私有构造）。"""
    assert inspect.isclass(PreparedMemoryModelRequest)
    assert not is_typeddict(PreparedMemoryModelRequest)
    annotations = getattr(PreparedMemoryModelRequest, "__annotations__", {})
    assert annotations == {}
    slots = set(getattr(PreparedMemoryModelRequest, "__slots__", ()))
    assert slots == {"__weakref__"}


def test_typeddict_runtime_values_accept_contract_shapes() -> None:
    """类型样例：可接受与应拒绝的形状（运行时以字典构造，类型检查器按 TypedDict 校验）。"""
    good: MemorySelection = {"required": [], "optional": []}
    assert_type(good, MemorySelection)
    fact: memory_mod.MemoryFacts = {"memory": [], "required": [], "text": "[]", "complete": True}
    assert_type(fact, memory_mod.MemoryFacts)
    # 拒绝形状：TypedDict 不接受缺键/多键的构造（静态层；运行时以 __required_keys__ 钉住）
    hints = get_type_hints(memory_mod.MemoryFacts)
    assert set(hints) == {"memory", "required", "text", "complete"}


def test_function_annotations_are_present() -> None:
    for function in (memory_mod.select_memory_context, memory_mod.compact_memory_context,
                     memory_mod.validate_memory_artifact, memory_mod.assemble_memory_model_request,
                     memory_mod.generate_memory_model, memory_mod.project_memory_facts,
                     memory_mod.project_memory_records):
        hints = get_type_hints(function)
        assert hints.get("return") is not None, function.__name__


def test_dataclass_field_types_are_runtime_objects() -> None:
    """``current`` 注解是 W02 的 WorkflowContextView（运行时真实对象，非字符串）。"""
    import dataclasses

    fields = {f.name: f for f in dataclasses.fields(ContextProjection)}
    assert not isinstance(fields["current"].type, str)
    assert not isinstance(fields["projectionRevision"].type, str)
