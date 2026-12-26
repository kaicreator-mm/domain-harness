"""「宿主调用为零」证明：静态 AST 审计、进程内钩子零触发、独立子进程 sys.addaudithook 审计。"""
from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from dh_oracle import specials

from domain_harness.expression import BoundedExpressionElement, ExpressionError
from .helpers import (
    EVAL,
    INPUT,
    INVALID,
    LIMIT,
    REPO_ROOT,
    close_if_coroutine,
    default_tmp_base,
    getter_object_as_plain_object,
)

PKG_SRC_DIR = REPO_ROOT / "python" / "src" / "domain_harness" / "expression"
LIT_TRUE = '{"op":"literal","value":true}'
LIT_ONE = '{"op":"literal","value":1}'


@pytest.fixture
def b04_tmp_dir():
    base_dir = default_tmp_base()
    base_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="b04-sec-", dir=str(base_dir)))
    resolved = work.resolve()
    assert resolved != REPO_ROOT and REPO_ROOT not in resolved.parents, resolved
    try:
        yield resolved
    finally:
        shutil.rmtree(work, ignore_errors=True)


def test_static_ast_audit_of_production_sources() -> None:
    """生产包源码只允许 stdlib 与 ``domain_harness.base``，禁止动态代码执行与宿主属性读写内建。"""
    py_files = sorted(PKG_SRC_DIR.glob("*.py"))
    assert py_files, "expression package must contain python files"
    forbidden_calls = {"eval", "exec", "compile", "__import__", "getattr", "setattr", "delattr", "open"}
    allowed_import_roots = {"__future__", "typing", "collections", "re", "domain_harness"}

    for path in py_files:
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(path))
        for node in ast.walk(tree):
            assert not isinstance(node, ast.Pass), f"empty pass statement in {path.name}:{node.lineno}"
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root in allowed_import_roots, f"unexpected import {alias.name} in {path.name}"
            elif isinstance(node, ast.ImportFrom):
                if node.level and node.level > 0:
                    assert node.level == 1, f"relative import must stay within package in {path.name}"
                    continue
                mod = node.module or ""
                root = mod.split(".")[0]
                assert root in allowed_import_roots, f"unexpected import from {mod} in {path.name}"
                if root == "domain_harness":
                    assert mod.startswith("domain_harness.base"), f"must only depend on base, got {mod}"
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    assert node.func.id not in forbidden_calls, f"forbidden call {node.func.id} in {path.name}"
            if isinstance(node, ast.Attribute):
                assert node.attr != "setrecursionlimit", "must not change process recursion limit"


class HostAttributeTrap(Exception):
    pass


class SpoofedClass:
    """``__class__`` 伪装成 dict 的恶意对象：若实现用 isinstance 或读属性即会触发钩子。"""

    def __init__(self, log: list) -> None:
        object.__setattr__(self, "_log", log)

    @property
    def __class__(self):  # noqa: N805
        self._log.append("__class__")
        return dict

    def __getattr__(self, name):
        self._log.append(("getattr", name))
        raise HostAttributeTrap(name)

    def __getitem__(self, key):
        self._log.append(("getitem", key))
        raise HostAttributeTrap(key)

    def keys(self):
        self._log.append("keys")
        raise HostAttributeTrap("keys")

    def items(self):
        self._log.append("items")
        raise HostAttributeTrap("items")


class AllMethodTrap:
    """所有方法/属性访问（含 ``__str__``、``__len__``、``encode``）都记录并抛错的不可信对象。"""

    def __init__(self, log: list) -> None:
        object.__setattr__(self, "_log", log)

    def __getattribute__(self, name):
        if name in ("_log",):
            return object.__getattribute__(self, name)
        if name.startswith("__") and name.endswith("__") and name != "__getattribute__":
            # 让 str 类型判定无需触碰实例（type(obj) 在 C 层直接取类型，不走这里）。
            return object.__getattribute__(self, name)
        log = object.__getattribute__(self, "_log")
        log.append(name)
        raise HostAttributeTrap(name)

    def __str__(self):
        object.__getattribute__(self, "_log").append("__str__")
        raise HostAttributeTrap("__str__")

    def __len__(self):
        object.__getattribute__(self, "_log").append("__len__")
        raise HostAttributeTrap("__len__")


def test_spoofed_class_and_hostile_objects_trigger_zero_hooks() -> None:
    el = BoundedExpressionElement()
    log1: list = []
    s = SpoofedClass(log1)
    for call, expected in [
        (lambda: el.evaluate(s, "{}"), INVALID),
        (lambda: el.evaluate(LIT_ONE, s), INPUT),
        (lambda: el.evaluate(LIT_ONE, "{}", s), INPUT),
    ]:
        with pytest.raises(ExpressionError) as info:
            call()
        assert str(info.value) == expected
    assert log1 == [], f"spoofed __class__/getattr traps fired: {log1!r}"

    log2: list = []
    h = AllMethodTrap(log2)
    for call, expected in [
        (lambda: el.evaluate(h, "{}"), INVALID),
        (lambda: el.evaluate(LIT_ONE, h), INPUT),
        (lambda: el.evaluate(LIT_ONE, "{}", h), INPUT),
    ]:
        with pytest.raises(ExpressionError) as info:
            call()
        assert str(info.value) == expected
    assert log2 == [], f"poison methods fired: {log2!r}"


def test_dict_subclass_options_never_call_overridden_mapping_methods() -> None:
    el = BoundedExpressionElement()
    trap_calls: list = []

    class TrapDict(dict):
        def __getitem__(self, key):
            trap_calls.append(("getitem", key))
            raise HostAttributeTrap("getitem")

        def __contains__(self, key):
            trap_calls.append(("contains", key))
            raise HostAttributeTrap("contains")

        def keys(self):
            trap_calls.append("keys")
            raise HostAttributeTrap("keys")

        def items(self):
            trap_calls.append("items")
            raise HostAttributeTrap("items")

        def values(self):
            trap_calls.append("values")
            raise HostAttributeTrap("values")

        def get(self, key, default=None):
            trap_calls.append(("get", key))
            raise HostAttributeTrap("get")

        def __iter__(self):
            trap_calls.append("__iter__")
            raise HostAttributeTrap("__iter__")

    td = TrapDict(maxOperations=2, maxStringBytes=10)
    assert el.evaluate(LIT_ONE, "{}", td) == 1
    assert trap_calls == [], f"limits_of invoked dict overrides: {trap_calls!r}"


def test_oracle_specials_poison_values_rejected_without_touching_traps(monkeypatch) -> None:
    el = BoundedExpressionElement()
    proxy = specials.build("proxy")
    # proxy 替身任何非下划线属性读取都会抛 Error('get')；limitsOf 按类型识别不经属性访问。
    for call, expected in [
        (lambda: el.evaluate(proxy, "{}"), INVALID),
        (lambda: el.evaluate(LIT_ONE, proxy), INPUT),
        (lambda: el.evaluate(LIT_ONE, "{}", proxy), INPUT),
    ]:
        with pytest.raises(ExpressionError) as info:
            call()
        assert str(info.value) == expected, str(info.value)

    # getter-object 的 'op' 不是限额键：TS 走默认限额并成功。产品代码零夹具知识（非映射对象
    # 一律拒绝），故按测试边界约定把替身转换为等价的空映射后再传给候选（理由与等价性证明见
    # helpers.getter_object_as_plain_object）；两边都永不读 'op'。
    assert el.evaluate(LIT_TRUE, "{}", getter_object_as_plain_object()) is True

    # 产品侧新规则的直接证明：未经边界转换的 getter-object 替身是非映射对象，在触碰任何实例
    # 属性前即被拒（其 TS 可观察行为已由参照用例经转换后的空映射逐条核对）。
    with pytest.raises(ExpressionError) as raw_info:
        el.evaluate(LIT_TRUE, "{}", specials.build("getter-object"))
    assert str(raw_info.value) == INPUT

    # getter-limits 的 'maxOperations' 是访问器：原样传入非映射替身，抛 EXPRESSION_INPUT；
    # 把替身类的 property 换成先记录再委托的记录型 property，证明候选从未触发 getter
    # （若触发，getter_reads 非空且记录先于异常）。
    getter_limits = specials.build("getter-limits")
    standin_cls = type(getter_limits)
    original_property = standin_cls.__dict__["maxOperations"]
    getter_reads: list[str] = []

    def recording_max_operations(self):
        getter_reads.append("maxOperations")
        return original_property.__get__(self, standin_cls)

    monkeypatch.setattr(standin_cls, "maxOperations", property(recording_max_operations))
    with pytest.raises(ExpressionError) as info:
        el.evaluate(LIT_TRUE, "{}", getter_limits)
    assert str(info.value) == INPUT
    assert getter_reads == [], f"candidate must never invoke the accessor: {getter_reads!r}"

    # map（JsMap）原型对应非普通对象 -> INPUT；JsMap.items 不被调用。
    js_map = specials.build("map")
    with pytest.raises(ExpressionError) as info:
        el.evaluate(LIT_TRUE, "{}", js_map)
    assert str(info.value) == INPUT

    coro = specials.build("promise")
    try:
        with pytest.raises(ExpressionError) as info:
            el.evaluate(LIT_ONE, "{}", coro)
        assert str(info.value) == INPUT
    finally:
        close_if_coroutine(coro)


def test_get_never_traverses_host_attributes_even_on_non_dict_json_values() -> None:
    el = BoundedExpressionElement()
    # 字符串/数字/布尔在路径中途都不是 record，因此绝不访问 Python 对象的 __class__ 等属性。
    for inp in ['{"a":"hello"}', '{"a":123}', '{"a":true}', '{"a":0.5}']:
        for path in [["a", "__class__"], ["a", "__globals__"], ["a", "upper"], ["a", "__dict__"]]:
            ast = json.dumps({"op": "get", "path": path})
            with pytest.raises(ExpressionError) as info:
                el.evaluate(ast, inp)
            assert str(info.value) == INPUT

    # 输入根是数组时也不读取数组/列表下标或 length（即使 input 来自 JSON.parse 的数组）。
    for path in [["0"], ["length"], ["__class__"], ["__getitem__"]]:
        ast = json.dumps({"op": "get", "path": path})
        with pytest.raises(ExpressionError) as info:
            el.evaluate(ast, "[10,20]")
        assert str(info.value) == INPUT


AUDIT_SCRIPT = r'''
import json
import sys

SRC_PATH = json.loads(sys.argv[1])
CANARY = sys.argv[2]
sys.path.insert(0, SRC_PATH)

violations = []
armed = False
FORBIDDEN_PREFIXES = (
    "subprocess.", "socket.", "os.system", "os.exec", "os.spawn", "os.fork",
    "os.posix_spawn", "pty.", "os.startfile",
)
FORBIDDEN_EXACT = {
    "os.remove", "os.unlink", "os.rename", "os.replace", "os.mkdir", "os.rmdir",
    "os.chmod", "os.chown", "os.link", "os.symlink", "os.truncate", "os.utime",
    "compile", "exec", "import", "open",
}


def hook(event, args):
    if not armed:
        return
    if event.startswith(FORBIDDEN_PREFIXES) or event in FORBIDDEN_EXACT:
        violations.append((event, repr(args)[:160]))


sys.addaudithook(hook)

from domain_harness.expression import BoundedExpressionElement, ExpressionError  # noqa: E402

el = BoundedExpressionElement()


class LocalPoison:
    @property
    def maxOperations(self):
        raise RuntimeError("getter trap executed")

    def __getattr__(self, name):
        raise RuntimeError("attribute trap executed: " + name)


run_count = 0
# 先在审计布防前预热 Python 标准库惰性编解码器缓存（首次使用 utf-16-le 编解码器时 Python
# 运行时会按需加载标准库 encodings.utf_16_le 模块）。预热后 evaluate 运行期不应再产生任何
# import/open/exec/compile 或任何文件/网络/子进程审计事件。
_ = el.evaluate('{"op":"literal","value":"\\ud800"}', '{"中":"😀"}')
_ = el.evaluate('{"op":"get","path":["中"]}', '{"中":"值"}')
try:
    el.evaluate('{"op":"div","args":[{"op":"literal","value":1},{"op":"literal","value":0}]}', '{}')
except ExpressionError:
    pass

armed = True


def expect_error(code, fn):
    global run_count
    run_count += 1
    try:
        fn()
    except ExpressionError as e:
        if str(e) != code:
            raise AssertionError(f"wrong code: {str(e)} != {code}")
        return
    raise AssertionError(f"expected ExpressionError({code})")


lit1 = '{"op":"literal","value":1}'
# 合法求值（含嵌套、算术、短路、深输入）。
for _ in range(25):
    assert el.evaluate('{"op":"add","args":[{"op":"literal","value":3},{"op":"literal","value":4}]}', '{}') == 7
    run_count += 1
    assert el.evaluate(lit1, '[' * 10000 + ']' * 10000) == 1
    run_count += 1
    assert el.evaluate(lit1, '{"__class__":"json-own","__globals__":42}', {"maxStringBytes":50}) == 1
    run_count += 1

# 试图代码注入/命令执行的字符串只作为 JSON 文本被解析/拒绝或作为普通字符串数据返回。
payloads = [
    '__import__("os").system("touch ' + CANARY + '")',
    'import os; open("' + CANARY + '", "w").write("x")',
    '__proto__.x = 1; while(true){}',
    'eval("1+1")',
]
for p in payloads:
    expect_error("EXPRESSION_INVALID", lambda p=p: el.evaluate(p, '{}'))
    assert el.evaluate(json.dumps({"op": "literal", "value": p}), '{}') == p
    run_count += 1

# 各种非法与拒绝路径。
expect_error("EXPRESSION_INVALID", lambda: el.evaluate('{"op":"get","path":["__proto__"]}', '{}'))
expect_error("EXPRESSION_INVALID", lambda: el.evaluate('{"op":"get","path":["constructor"]}', '{}'))
expect_error("EXPRESSION_INPUT", lambda: el.evaluate(lit1, '{"__proto__":1}'))
expect_error("EXPRESSION_INPUT", lambda: el.evaluate('{"op":"get","path":["__class__"]}', '{}'))
expect_error("EXPRESSION_INPUT", lambda: el.evaluate('{"op":"get","path":["__globals__"]}', '{}'))
expect_error("EXPRESSION_INPUT", lambda: el.evaluate('{"op":"get","path":["a","__class__"]}', '{"a":"s"}'))
expect_error("EXPRESSION_EVALUATION", lambda: el.evaluate('{"op":"div","args":[{"op":"literal","value":1},{"op":"literal","value":0}]}', '{}'))
expect_error("EXPRESSION_LIMIT", lambda: el.evaluate(lit1, '{}', {"maxOperations": 0}))
expect_error("EXPRESSION_INPUT", lambda: el.evaluate(lit1, '{}', LocalPoison()))

armed = False
import os
if os.path.exists(CANARY):
    print("AUDIT_FAIL canary file created", CANARY)
    sys.exit(3)
if violations:
    print("AUDIT_FAIL violations:", json.dumps(violations[:20]))
    sys.exit(2)
print("AUDIT_OK count=" + str(run_count))
sys.exit(0)
'''


def test_subprocess_sys_addaudithook_proves_zero_host_calls_and_no_bytecode_writes(b04_tmp_dir: Path) -> None:
    script_path = b04_tmp_dir / "audit_runner.py"
    canary_path = b04_tmp_dir / "CANARY_PWNED.txt"
    script_path.write_text(AUDIT_SCRIPT, encoding="utf-8", newline="\n")

    src_dir = str((REPO_ROOT / "python" / "src").resolve())
    expr_src_dir = PKG_SRC_DIR.resolve()
    pycache_before = set(expr_src_dir.glob("__pycache__"))

    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONHASHSEED"] = "0"
    # 去除代理与 PYTHONPATH，子进程以 -I 隔离运行，仅由脚本内显式加入 src 路径。
    env.pop("PYTHONPATH", None)
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        env.pop(k, None)

    proc = subprocess.run(
        [sys.executable, "-I", "-B", str(script_path), json.dumps(src_dir), str(canary_path)],
        cwd=str(b04_tmp_dir),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, f"audit subprocess failed rc={proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    assert "AUDIT_OK count=" in proc.stdout, proc.stdout
    assert "AUDIT_FAIL" not in proc.stdout

    # 临时目录内只应留下脚本本身（无 pyc、无 canary、无其他产物）。
    assert sorted(p.name for p in b04_tmp_dir.iterdir()) == ["audit_runner.py"]
    pycache_after = set(expr_src_dir.glob("__pycache__"))
    assert pycache_after == pycache_before, f"__pycache__ created in source package: {pycache_after}"


def test_python_source_uses_no_dynamic_execution_builtins() -> None:
    import importlib

    el = BoundedExpressionElement()
    for mod_name in ("_element", "_core", "_json_parse", "_limits", "_errors", "_types"):
        mod = importlib.import_module(f"domain_harness.expression.{mod_name}")
        glb = vars(mod)
        for forbidden_name in ("eval", "exec", "compile"):
            assert forbidden_name not in glb, f"unexpected global binding {forbidden_name} in {mod_name}"
        for _name, val in list(glb.items()):
            if callable(val) and getattr(val, "__module__", None) == mod.__name__:
                f_glb = getattr(val, "__globals__", {})
                for forbidden_name in ("eval", "exec", "compile"):
                    assert forbidden_name not in f_glb
    assert el.evaluate(LIT_ONE, "{}") == 1
