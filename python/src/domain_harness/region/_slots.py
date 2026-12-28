"""类型化槽位与私有租约（TS ``workflow-slots.ts`` 的逐行移植）。

三通道失败纪律：``fail(code)`` 是受控 FAILED（``managedFailure``）；同步异常以
``_RegionError`` 抛出（构造期 throw，由上层 try/except 收敛）；``stale()`` 是明文
UNKNOWN，见 ``_region``。模块同步入口 ``_sync`` 复刻 TS ``sync``：async 回调抛
``WORKFLOW_SLOT_ASYNC``；回调返回 awaitable 时先安静消费（协程 ``close()``，不得留下
"never awaited" 警告）再抛同一码。
"""
from __future__ import annotations

import inspect
import weakref
from typing import Any, Callable

from domain_harness.base._sentinel import UNDEFINED, is_undefined
from domain_harness.base._utf import utf16_length
from domain_harness.session._resource import valid
from domain_harness.session._runtime import managed_failure, snapshot_outcome

from domain_harness.region._common import MAX_SAFE_INTEGER, byte_length, freeze, is_plain_object, js_trim

FAIL_DEFAULT = "WORKFLOW_SLOT_INVALID"

#: TS ``issued``（模块级 ``WeakSet``）：只有 ``create_workflow_slot`` 的产物在册。
_issued: "weakref.WeakSet[Any]" = weakref.WeakSet()


class _RegionError(Exception):
    """与 JS ``new Error(code)`` 等价的同步业务异常（message 即合同停止码）。"""


def fail(code: str = FAIL_DEFAULT) -> dict:
    """受控 FAILED 通道（``workflow-slots.ts:9``）。"""
    return managed_failure(code)


def ok(value: Any) -> dict:
    return {"status": "COMPLETE", "value": value}


def _name_valid(name: Any) -> bool:
    """``workflow-slots.ts:11-12``：字符串、trim 后非空、UTF-8 ≤ 128 字节、不含 ``/``。"""
    return (
        isinstance(name, str)
        and utf16_length(js_trim(name)) > 0
        and byte_length(name) <= 128
        and "/" not in name
    )


def _consume_quietly(value: Any) -> None:
    """把不想要的 awaitable 安静消费掉，避免 runtime warning。"""
    if inspect.iscoroutine(value):
        value.close()
        return
    add_done = getattr(value, "add_done_callback", None)
    if callable(add_done_callback := add_done):
        def _swallow(future: Any) -> None:
            try:
                if not future.cancelled():
                    future.exception()
            except Exception:
                pass

        add_done_callback(_swallow)
        return
    closer = getattr(value, "close", None)
    if callable(closer):
        try:
            closer()
        except Exception:
            pass


def _sync(callback: Callable[[], Any]) -> Any:
    """TS ``sync``（``workflow-slots.ts:14-22``）。"""
    if inspect.iscoroutinefunction(callback):
        raise _RegionError("WORKFLOW_SLOT_ASYNC")
    value = callback()
    if inspect.isawaitable(value):
        _consume_quietly(value)
        raise _RegionError("WORKFLOW_SLOT_ASYNC")
    return value


def create_workflow_slot(id: str, accepts: Any) -> Any:  # noqa: A002 - TS 字段名保持原样
    """``workflow-slots.ts:53-58``：守卫必须是同步函数；身份在模块级登记。"""
    if not _name_valid(id) or not callable(accepts) or inspect.iscoroutinefunction(accepts):
        raise _RegionError("WORKFLOW_SLOT_INVALID")
    slot = freeze({"id": id, "accepts": accepts})
    _issued.add(slot)
    return slot


def slot_declarations(input: Any, max: int, handles: bool = False) -> dict[str, Any]:  # noqa: A002
    """``workflow-slots.ts:85-95``：声明表的有限规范化，保持键序。

    TS 的访问器属性拒绝（``!d || !('value' in d)``）在 Python 由普通对象门先行完成：
    dict 键全部是自有数据属性，带 property 的类实例不是普通对象（已解释差异见 README）。
    """
    if not valid(max, 2048) or is_undefined(input) or input is None or not is_plain_object(input):
        raise _RegionError("WORKFLOW_SLOT_INVALID")
    out: dict[str, Any] = {}
    for key, value in input.items():
        if len(out) >= max or not _declaration_key_ok(key, handles) or not _issued_has(value):
            raise _RegionError("WORKFLOW_SLOT_INVALID")
        out[key] = value
    return out


def _declaration_key_ok(key: Any, handles: bool) -> bool:
    if not isinstance(key, str):
        return False
    if handles:
        parts = key.split("/")
        return len(parts) == 2 and all(_name_valid(part) for part in parts)
    return _name_valid(key)


def _issued_has(value: Any) -> bool:
    try:
        return value in _issued
    except TypeError:
        return False


def _applicable(source: Any, frame: dict) -> bool:
    """``workflow-slots.ts:96-100``：scope 相同、修订匹配、时间窗覆盖 ``asOf``。

    ``validity === undefined``（键缺失）走无时间窗分支；显式 ``null`` 与 TS 一致在
    ``time.from`` 读取处抛 TypeError（JSON null 是显式值，走它自己的路径）。
    """
    context = frame["context"]
    if source.get("scope") != context.get("scope"):
        return False
    revisions = context.get("revisions")
    if (revisions.get(source.get("id")) if revisions is not None else None) != source.get("revision"):
        return False
    validity = source.get("validity", UNDEFINED)
    if is_undefined(validity):
        return True
    as_of = context.get("asOf", UNDEFINED)
    if is_undefined(as_of):
        return False
    return validity["from"] <= as_of < validity["until"]


def _same_frame(left: dict, right: dict) -> bool:
    """``workflow-slots.ts:101-104``：epoch、scope 与逐 id 修订全部相等。"""
    left_ctx, right_ctx = left["context"], right["context"]
    if left["epoch"] != right["epoch"] or left_ctx.get("scope") != right_ctx.get("scope"):
        return False
    left_rev = left_ctx.get("revisions") or {}
    right_rev = right_ctx.get("revisions") or {}
    if len(left_rev) != len(right_rev):
        return False
    return all(right_rev.get(k) == v for k, v in left_rev.items())


def _accepted(slot: Any, value: Any) -> bool:
    """``workflow-slots.ts:105-108``：只有明确 ``True`` 接纳原生值（不同步？TS 用 sync 包装）。"""
    return _sync(lambda: slot["accepts"](value)) is True


class _ViewLease:
    """``viewLease`` 的返回对象（``reader``/``close``/``valid``）。"""

    def __init__(self, reader: Any, close: Callable[[], None], valid_fn: Callable[[], bool]) -> None:
        self.reader = reader
        self._close = close
        self._valid = valid_fn

    def close(self) -> None:
        self._close()

    def valid(self) -> bool:
        return self._valid()


class SlotLeaseScope:
    """每个实际区域独立持有的私有租约与记录身份（``workflow-slots.ts:114-377``）。"""

    def __init__(self, current: Callable[[], Any]) -> None:
        import weakref

        self._current = current
        self._entries: "weakref.WeakSet[Any]" = weakref.WeakSet()
        self._stages: "weakref.WeakKeyDictionary[Any, Any]" = weakref.WeakKeyDictionary()
        self._closed = False
        self._busy = False
        self._violated = False

    # -- close / frame / execute -------------------------------------------

    def close(self) -> None:
        self._closed = True

    def frame(self) -> dict:
        """``workflow-slots.ts:125-130``：epoch=0 合法（CTRL-ERR-10：``valid(n, max)`` 非「正整数」）。"""
        current = _sync(self._current)
        if current is None or is_undefined(current):
            raise _RegionError("WORKFLOW_SLOT_CURRENTNESS")
        context = current["context"]
        scope = context.get("scope")
        if (
            self._closed
            or not valid(current.get("epoch"), MAX_SAFE_INTEGER)
            or not isinstance(scope, str)
            or utf16_length(scope) == 0
            or utf16_length(scope) > 1024
            or len(context["revisions"]) > 4096
        ):
            raise _RegionError("WORKFLOW_SLOT_CURRENTNESS")
        return {
            "epoch": current["epoch"],
            "context": {**context, "revisions": dict(context["revisions"])},
        }

    def _execute(self, action: Callable[[dict], dict]) -> dict:
        """``workflow-slots.ts:132-142``：重入置 violated；异常收敛为默认码。"""
        if self._busy:
            self._violated = True
            return fail("WORKFLOW_SLOT_REENTRY")
        if self._closed:
            return fail("WORKFLOW_SLOT_CLOSED")
        self._busy = True
        self._violated = False
        try:
            result = action(self.frame())
            return fail("WORKFLOW_SLOT_CLOSED") if self._violated or self._closed else result
        except Exception:
            return fail()
        finally:
            self._busy = False

    def _registered(self, entry: Any) -> bool:
        """``WeakSet.has``：不可哈希/非登记对象一律 False（TS 对非对象返回 false）。"""
        try:
            return entry in self._entries
        except TypeError:
            return False

    def _usable(self, entry: Any, slot: Any, frame: dict) -> bool:
        """``workflow-slots.ts:144-147``。"""
        return (
            self._registered(entry)
            and entry.get("slot") is slot
            and entry.get("epoch") == frame["epoch"]
            and entry.get("scope") == frame["context"].get("scope")
            and all(_applicable(s, frame) for s in entry.get("sources", ()))
        )

    def entries_current(self, entries: Any, frame: dict) -> bool:
        """``workflow-slots.ts:150-163``：用节点刚捕获的可信 frame 检查，不触发用户回调。"""
        if self._closed or len(entries) > 2048:
            return False
        links = 0
        checked: set[int] = set()
        for entry in entries.values():
            if not self._registered(entry) or entry.get("epoch") != frame["epoch"] \
                    or entry.get("scope") != frame["context"].get("scope"):
                return False
            sources = entry.get("sources", ())
            if id(sources) in checked:
                continue
            checked.add(id(sources))
            for source in sources:
                links += 1
                if links > 16384 or not _applicable(source, frame):
                    return False
        return True

    # -- literal / retain ----------------------------------------------------

    def literal(self, slot: Any, value: Any) -> dict:
        """``workflow-slots.ts:166-174``：提案 JSON 字面量只能经目标 token 守卫接纳。"""

        def action(frame: dict) -> dict:
            if slot not in _issued or not _accepted(slot, value) or not _same_frame(frame, self.frame()):
                return fail()
            entry = freeze({
                "slot": slot, "value": value, "epoch": frame["epoch"], "scope": frame["context"]["scope"],
                "evidenceKeys": freeze([]), "sources": freeze([]),
            })
            self._entries.add(entry)
            return ok(entry)

        return self._execute(action)

    def retain(self, entries: Any, changed: Any) -> dict:
        """``workflow-slots.ts:177-190``：只在可信刷新后把未受影响的旧记录绑到当前 frame。"""

        def action(frame: dict) -> dict:
            out: dict[str, Any] = {}
            if len(entries) > 2048:
                return fail()
            for name, entry in entries.items():
                if not self._registered(entry) or entry.get("scope") != frame["context"].get("scope") \
                        or any(k in changed for k in entry.get("evidenceKeys", ())) \
                        or any(not _applicable(s, frame) for s in entry.get("sources", ())):
                    return fail()
                out[name] = freeze({**entry, "epoch": frame["epoch"]})
            if not _same_frame(frame, self.frame()):
                return fail()
            for entry in out.values():
                self._entries.add(entry)
            return ok(out)

        return self._execute(action)

    # -- viewLease -------------------------------------------------------------

    def view_lease(self, supplied: Any, max_bindings: int, guard: Callable[[Callable[[], Any]], Any]) -> _ViewLease:
        """``workflow-slots.ts:193-215``：先 ``frame()``（会抛）；limit 违约是**抛**不是 Outcome。

        笔记第 8 条已核实：这里的 ``WORKFLOW_SLOT_LIMIT`` 以同步异常穿出，与 ``read``
        的 ``reader.read`` 超限码（``WORKFLOW_SLOT_LIMIT`` Outcome）是两条不同路径。
        """
        frame = self.frame()
        if not valid(max_bindings, 2048) or len(supplied) > max_bindings:
            raise _RegionError("WORKFLOW_SLOT_LIMIT")
        state = {"open": True, "failed": False, "count": 0, "checking": False}

        def read(name: str, slot: Any) -> dict:
            if not state["open"] or self._closed or state["checking"]:
                state["failed"] = True
                return fail("WORKFLOW_SLOT_CLOSED")
            state["count"] += 1
            if state["count"] > max_bindings:
                state["failed"] = True
                return fail("WORKFLOW_SLOT_CLOSED")
            state["checking"] = True
            try:
                value = guard(lambda: self._lookup_supplied(supplied, name, slot, frame))
                if value["status"] != "COMPLETE":
                    state["failed"] = True
                return value
            except Exception:
                state["failed"] = True
                return fail()
            finally:
                state["checking"] = False

        reader = freeze({"read": read})

        def _close() -> None:
            state["open"] = False

        return _ViewLease(
            reader,
            close=_close,
            valid_fn=lambda: not state["failed"] and not self._closed and _same_frame(frame, self.frame()),
        )

    def _lookup_supplied(self, supplied: Any, name: str, slot: Any, frame: dict) -> dict:
        entry = supplied.get(name)
        if not entry or not self._usable(entry, slot, frame) or not _accepted(slot, entry.get("value")):
            return fail()
        return ok(entry.get("value"))

    # -- read -------------------------------------------------------------------

    def read(
        self,
        declared: Any,
        supplied: Any,
        max_bindings: int,
        callback: Callable[[Any], Any],
        require_all: bool = False,
        handles: bool = False,
        late: Callable[[], None] | None = None,
    ) -> dict:
        """``workflow-slots.ts:218-250``：已声明名称与已接纳记录绑定；回调结束即关闭。"""

        def action(frame: dict) -> dict:
            names = slot_declarations(declared, max_bindings, handles)
            state = {"open": True, "failed": False, "count": 0, "checking": False}
            # TS ``Set<SlotEntry>``（workflow-slots.ts:223,247）：按对象身份去重。
            seen: dict[int, Any] = {}
            read_names: dict[str, None] = {}

            def read(name: str, slot: Any) -> dict:
                if not state["open"] or self._closed:
                    if late is not None:
                        late()
                    return fail("WORKFLOW_SLOT_CLOSED")
                if state["checking"]:
                    state["failed"] = True
                    return fail("WORKFLOW_SLOT_LIMIT")
                state["count"] += 1
                if state["count"] > max_bindings:
                    state["failed"] = True
                    return fail("WORKFLOW_SLOT_LIMIT")
                state["checking"] = True
                try:
                    entry = supplied.get(name)
                    if names.get(name) is not slot or not entry \
                            or not self._usable(entry, slot, frame) or not _accepted(slot, entry.get("value")):
                        state["failed"] = True
                        return fail()
                    seen[id(entry)] = entry
                    read_names[name] = None
                    return ok(entry.get("value"))
                except Exception:
                    state["failed"] = True
                    return fail()
                finally:
                    state["checking"] = False

            reader = freeze({"read": read})
            try:
                if inspect.iscoroutinefunction(callback):
                    return fail("WORKFLOW_SLOT_ASYNC")
                result = snapshot_outcome(_sync(lambda: callback(reader)))
            finally:
                state["open"] = False
            fresh = self.frame()
            if state["failed"] or (require_all and len(read_names) != len(names)) \
                    or not _same_frame(frame, fresh) \
                    or any(not self._usable(e, e.get("slot"), fresh) for e in seen.values()):
                return fail("WORKFLOW_SLOT_CURRENTNESS")
            return result

        return self._execute(action)

    # -- write --------------------------------------------------------------------

    def write(
        self,
        declared: Any,
        max_bindings: int,
        callback: Callable[[Any], Any],
        require_all: bool = False,
        late: Callable[[], None] | None = None,
    ) -> dict:
        """``workflow-slots.ts:253-283``：只暂存输出；每个声明名最多写入一次。"""

        def action(frame: dict) -> dict:
            names = slot_declarations(declared, max_bindings)
            values: dict[str, Any] = {}
            state = {"open": True, "failed": False, "count": 0, "checking": False}

            def put(name: str, slot: Any, value: Any) -> dict:
                if not state["open"] or self._closed:
                    if late is not None:
                        late()
                    return fail("WORKFLOW_SLOT_CLOSED")
                if state["checking"]:
                    state["failed"] = True
                    return fail("WORKFLOW_SLOT_LIMIT")
                state["count"] += 1
                if state["count"] > max_bindings:
                    state["failed"] = True
                    return fail("WORKFLOW_SLOT_LIMIT")
                state["checking"] = True
                try:
                    if names.get(name) is not slot or name in values or not _accepted(slot, value):
                        state["failed"] = True
                        return fail()
                    values[name] = freeze({"slot": slot, "value": value})
                    return ok(None)
                except Exception:
                    state["failed"] = True
                    return fail()
                finally:
                    state["checking"] = False

            writer = freeze({"put": put})
            try:
                if inspect.iscoroutinefunction(callback):
                    return fail("WORKFLOW_SLOT_ASYNC")
                result = snapshot_outcome(_sync(lambda: callback(writer)))
            finally:
                state["open"] = False
            if state["failed"] or (require_all and len(values) != len(names)) \
                    or not _same_frame(frame, self.frame()):
                return fail("WORKFLOW_SLOT_CURRENTNESS")
            if result["status"] != "COMPLETE":
                return result
            stage = freeze({"result": result["value"]})
            self._stages[stage] = {"frame": frame, "values": values}
            return ok(stage)

        return self._execute(action)

    # -- resultEntries / contextEntries --------------------------------------------

    def result_entries(
        self,
        stage: Any,
        inputs: Any,
        resolution: Any,
        extra: Any = UNDEFINED,
        capture: Callable[[Any], None] | None = None,
    ) -> dict:
        """``workflow-slots.ts:286-324``：取出即删除（一次性）；继承实际已接纳输入的依赖。"""

        def action(frame: dict) -> dict:
            staged = self._stages.get(stage)
            if staged is None:
                return fail()
            del self._stages[stage]
            # TS ``resolution.items.length``：缺失/非法在 Python 以 KeyError/TypeError 复刻，
            # 由 execute 收敛为默认码（与 TS 的 TypeError → fail() 同路径）。
            complete = resolution["complete"]
            items = resolution["items"]
            if not _same_frame(staged["frame"], frame) or not complete or len(items) > 4096 or len(inputs) > 2048:
                return fail()
            keys: dict[str, None] = {}
            sources: dict[int, Any] = {}
            children: dict[int, Any] = {}
            links = 0
            for entry in inputs.values():
                if not self._usable(entry, entry.get("slot"), frame):
                    return fail()
                for child in entry.get("children") or ():
                    children[id(child)] = child
                    if len(children) > 256:
                        return fail()
                for key in entry.get("evidenceKeys", ()):
                    links += 1
                    if links > 16384:
                        return fail()
                    keys[key] = None
                for source in entry.get("sources", ()):
                    links += 1
                    if links > 16384:
                        return fail()
                    sources[id(source)] = source
            if not is_undefined(extra) and extra is not None:
                children[id(extra)] = extra
                if len(children) > 256:
                    return fail()
            for item in items:
                if item.get("status") != "resolved" or not item.get("evidence"):
                    return fail()
                keys[item["key"]] = None
                for evidence in item["evidence"]:
                    links += 1
                    if links > 16384 or not _applicable(evidence["source"], frame):
                        return fail()
                    sources[id(evidence["source"])] = evidence["source"]
            fresh = self.frame()
            if not _same_frame(frame, fresh) or any(not _applicable(s, fresh) for s in sources.values()):
                return fail()
            proof = freeze({
                "epoch": frame["epoch"], "scope": frame["context"]["scope"],
                "evidenceKeys": freeze(list(keys)), "sources": freeze(list(sources.values())),
                **({"children": freeze(list(children.values()))} if children else {}),
            })
            out: dict[str, Any] = {}
            for name, value in staged["values"].items():
                entry = freeze({**value, **proof})
                self._entries.add(entry)
                out[name] = entry
            if capture is not None:
                capture(proof)
            return ok(out)

        return self._execute(action)

    def context_entries(self, stage: Any, slot_evidence: Any, resolution: Any) -> dict:
        """``workflow-slots.ts:329-376``：暂存值必须对应真实 resolver 的已解决来源键。"""

        def action(frame: dict) -> dict:
            staged = self._stages.get(stage)
            if staged is None:
                return fail()
            del self._stages[stage]
            # 与 result_entries 同口径：resolution 缺键 → KeyError/TypeError → execute 收敛。
            complete = resolution["complete"]
            items = resolution["items"]
            if (
                not _same_frame(staged["frame"], frame)
                or not complete
                or len(items) > 4096
                or is_undefined(slot_evidence) or slot_evidence is None
                or not is_plain_object(slot_evidence)
            ):
                return fail()
            by_key: dict[str, Any] = {}
            for item in items:
                if item["key"] in by_key:
                    return fail()
                by_key[item["key"]] = item
            out: dict[str, Any] = {}
            links = 0
            for name in slot_evidence:
                value = staged["values"].get(name)
                if not value or name in out or not isinstance(name, str):
                    return fail()
                keys_list = slot_evidence[name]
                # TS ``Array.isArray(keys)``（workflow-slots.ts:351，slotEvidence 类型
                # ``readonly string[]`` :329）：Object.freeze 后的数组仍是 Array.isArray=true；
                # Python 冻结数组以 ``tuple`` 表达（``_common.freeze``），故接受
                # (list, tuple) 是同一判定的忠实镜像。
                if not isinstance(keys_list, (list, tuple)) or not keys_list or len(keys_list) > 4096:
                    return fail()
                entry_sources: list[Any] = []
                evidence_keys: list[str] = []
                seen: dict[str, None] = {}
                for key in keys_list:
                    if not isinstance(key, str) or key in seen:
                        return fail()
                    seen[key] = None
                    links += 1
                    if links > 16384:
                        return fail()
                    evidence_keys.append(key)
                    item = by_key.get(key)
                    if item is None or item.get("status") != "resolved" \
                            or not item.get("evidence") or len(item["evidence"]) > 4096:
                        return fail()
                    for evidence in item["evidence"]:
                        links += 1
                        if links > 16384 or evidence.get("state") != "known" \
                                or not _applicable(evidence["source"], frame):
                            return fail()
                        entry_sources.append(evidence["source"])
                out[name] = freeze({
                    **value, "epoch": frame["epoch"], "scope": frame["context"]["scope"],
                    "evidenceKeys": freeze(evidence_keys), "sources": freeze(entry_sources),
                })
            if len(out) != len(staged["values"]):
                return fail()
            fresh = self.frame()
            if not _same_frame(frame, fresh) \
                    or any(not _applicable(s, fresh) for entry in out.values() for s in entry["sources"]):
                return fail()
            for entry in out.values():
                self._entries.add(entry)
            return ok(out)

        return self._execute(action)
