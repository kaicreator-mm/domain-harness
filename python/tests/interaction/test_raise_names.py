"""raise 名字静态守卫（RV-I02-6）：``raise Name(...)`` 的 Name 必须是模块顶层已绑定的名字。

背景：``_element.py`` 曾四处 ``raise InteractionError(...)`` 却未从 ``_protocol`` 导入，
运行时靠外层 ``except Exception`` 吞掉 ``NameError`` 才偶然得到相同失败码。本测试用
``ast`` 遍历 ``python/src/domain_harness/interaction/*.py``，防止未绑定的 raise 名字再次混入。
"""
from __future__ import annotations

import ast
import builtins
from pathlib import Path

_INTERACTION_SRC = Path(__file__).resolve().parents[2] / "src" / "domain_harness" / "interaction"


def _top_level_bindings(tree: ast.Module) -> set[str]:
    """模块顶层 import / 赋值 / class / def 绑定的名字集合（内建名字运行时必已绑定，不在守卫范围）。"""
    bound: set[str] = set(vars(builtins))
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                bound.add(alias.asname or alias.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bound.add(target.id)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name):
                bound.add(node.target.id)
        elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            bound.add(node.name)
    return bound


def test_every_raise_name_is_bound_at_module_top_level() -> None:
    offenders: list[str] = []
    for path in sorted(_INTERACTION_SRC.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        bound = _top_level_bindings(tree)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Raise)
                and isinstance(node.exc, ast.Call)
                and isinstance(node.exc.func, ast.Name)
                and node.exc.func.id not in bound
            ):
                offenders.append(f"{path.name}:{node.lineno}:{node.exc.func.id}")
    assert offenders == [], f"raise 引用了模块顶层未绑定的名字: {offenders}"
