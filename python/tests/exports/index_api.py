"""Generate the distribution index from installed public objects and A01 declarations."""

import csv
import inspect
import json
import re
import sys
from pathlib import Path

import domain_harness as sdk


def render():
    python_dir = Path(__file__).resolve().parents[2]
    mapping = python_dir.parent / "docs/implementation/python/0.1.0/API.tsv"
    inv = json.loads(
        (python_dir / "validation/oracle/reference/inventory.json").read_text(
            encoding="utf8"
        )
    )
    catalog = {item["name"]: item for item in inv["exports"]}
    with mapping.open(encoding="utf8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    yield "# Python SDK 0.1.0 · API 索引和语言差异"
    yield (
        "TS 0.11.11 基线为 `"
        + inv["ts_sha"]
        + "`。每行对应一个声明。Python 的类型约束以 py.typed 为准。数据字段保留合同原名，异步调用须 await。"
    )
    yield "成员和参数检查覆盖调用入口及位置参数数量。它们不能单独证明行为等价。V01 另行验证契约和行为。"
    yield "| TS | Python | 来源 | 类别 | 语言差异及访问方式 |"
    yield "|---|---|---|---|---|"
    for r in rows:
        n = r["python"]
        obj = getattr(sdk, n)
        decl = catalog[r["ts"]]
        if r["kind"] == "class":
            desc = [
                {
                    "public": "公开构造",
                    "abstract": "抽象基类",
                    "borrowed": "借用作用域",
                    "factory": "由工厂签发",
                }[decl["access"]]
            ]
            for item in decl["members"]:
                ts = item["name"]
                method = (
                    "aclose"
                    if ts == "[Symbol.asyncDispose]"
                    else re.sub(r"(?<!^)(?=[A-Z])", "_", ts).lower()
                )
                if obj is sdk.SQLiteDatabaseError:
                    method = ts
                if method != ts or item["scope"] == "static":
                    desc.append(
                        ("静态 " if item["scope"] == "static" else "")
                        + ts
                        + " → "
                        + method
                    )
            diff = "，".join(desc)
        elif r["kind"] == "type":
            diff = "类型声明，保留字段名" if decl["members"] else "类型别名或联合类型"
        else:
            diff = ("异步 " if inspect.iscoroutinefunction(obj) else "") + "蛇形函数名"
        yield f"| `{r['ts']}` | `{n}` | {r['source']} | {r['kind']} | {diff} |"


if __name__ == "__main__":
    lines = list(render())
    print("\n\n".join(lines[:3]) + "\n\n" + "\n".join(lines[3:]), file=sys.stdout)
