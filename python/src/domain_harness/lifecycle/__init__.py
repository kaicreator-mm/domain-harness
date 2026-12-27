"""``domain_harness.lifecycle`` — B01 生命周期（Issue #1961，移植 ``kernel-lifecycle.ts``）。

公开根声明为 ``API.tsv`` 中 ``task == 'B01'`` 的全部 8 项（7 个结构类型 + ``KernelLifecycle``）。
内部异常类 ``LifecycleClosingError`` 也可从本模块导入以便调用方捕获，但不属于 8 项根导出，
也不写入 ``domain_harness`` 顶层包（根包公共导出由 G01 汇合）。

结构类型的 Python 映射
----------------------

- ``CorePackageMetadata`` / ``DomainAppContext`` / ``StaticCorePackage`` / ``LifecycleLogRecord``
  -> ``TypedDict``；字段名保持原样（``appId``、``packageMeta``、``componentId`` 等）。
- ``StaticCorePackage.Init``（TS ``new () => PackageInitElement``）-> 无参工厂可调用
  ``Callable[[], PackageInitElement]``；缺省、``None`` 或 ``UNDEFINED`` 表示该 Core 无 Init。
  运行时 ``KernelLifecycle`` 也接受同名 ``init_factory`` 键/属性作为别名，接受 dict 或带属性的对象。
- ``PackageInitElement`` -> ``Protocol``（``start`` 可同步返回 ``None`` 或异步返回 awaitable；
  ``aclose`` 对应可选 ``[Symbol.asyncDispose]?``，运行时缺失/``None``/``UNDEFINED`` 均跳过）。
- ``LifecycleInitContext`` -> ``TypedDict``（``appId`` + ``enter``）；运行时传给 ``start`` 的是
  ``{**context, "enter": enter_fn}`` 新字典（对应 TS ``{ ...context, enter }``），因此 Python
  通过 ``ctx["appId"]``、``ctx["enter"](element, component_id)`` 读取字段和调用进入回调。
  ``enter`` 的第二参缺省为 ``None``，与省略或 ``UNDEFINED`` 一样触发 ``??`` 回退。
- ``LifecycleLogger`` -> ``Protocol``，``error(record)`` 同步或返回 awaitable 均可。

与 TS 的已解释差异
------------------

1. **awaitable 与同步前缀**：``start``/``execute``/``run``/``aclose`` 是普通 ``def``，返回实现
   ``collections.abc.Coroutine`` 的可重复等待对象（可 ``await``、可传 ``asyncio.run``、
   ``asyncio.create_task``、``asyncio.gather``）。这样 ``start``/``aclose`` 的阶段置位与 flight
   登记在调用当下同步完成（对应 TS 非 async 的 ``start`` 与 ``[Symbol.asyncDispose]``），
   ``aclose()`` 重复调用返回同一个缓存对象且不产生第二次 Exit；``execute`` 在调用当下检查阶段并
   调用 ``business()``（与 TS ``async execute`` 同步前缀一致）。对同一个 ``_Flight`` 多次 ``await``
   不会重复执行底层任务（对齐 JS Promise 语义）。
2. **可选字段缺键**：``LifecycleLogRecord`` 的未出现可选字段（``componentId``/``entryIndex``/
   ``reasonCode``）在 Python ``dict`` 中直接不带键（不带 ``None``/``UNDEFINED`` 键值）。
3. **组件标识清洗**：``component_id`` 经 ``re.fullmatch(r"[a-zA-Z0-9._-]{1,100}", ...)`` 校验，
   与 JS ``/^[a-zA-Z0-9._-]{1,100}$/u.test(id)`` 一致（均拒绝尾随换行与非 ASCII），失败记为
   ``"unknown-component"``；默认回退名取 ``type(element).__name__``（对应 ``element.constructor.name``）。
4. **异步取消与任务检索**：Python ``asyncio`` Task 的异常由内部回调主动 ``exception()`` 标记已检索，
   即使调用方放弃某个返回 awaitable 也不会产生事件循环未检索异常报告；某个调用方对返回对象的
   ``await`` 被取消不会取消共享的启动/关闭/业务底层 Task（对齐 JS Promise 不可取消语义）。
5. **错误编码桥接（仅 oracle 驱动层）**：TS ``LifecycleClosingError`` 用 ``this.name = ...`` 赋值，
   产生实例自有可枚举 ``name`` 属性，故 ``tagged.mjs`` 的 ``Object.keys`` 把它写入 ``err.fields``；
   Python ``tagged.encode`` 对普通异常排除 ``name`` 键。库内 ``LifecycleClosingError`` 保持
   ``name='LifecycleClosingError'`` 与固定 message，测试驱动层仅在把逃逸的 ``LifecycleClosingError``
   交给 ``observe`` 编码前包装为带 ``name`` 字段的 ``TsError``，TS 参照与比较器均原样未改。
   JS 可抛出任意原始值而 Python 只能 ``raise BaseException``：线码 ``err`` 输入经 ``decode`` 得到
   ``TsError`` 后直接 ``raise`` 可完整还原 ``name/message/fields``。
"""

from ._kernel import KernelLifecycle, LifecycleClosingError
from ._types import (
    CorePackageMetadata,
    DomainAppContext,
    LifecycleInitContext,
    LifecycleLogRecord,
    LifecycleLogger,
    PackageInitElement,
    StaticCorePackage,
)

__all__ = [
    "CorePackageMetadata",
    "DomainAppContext",
    "KernelLifecycle",
    "LifecycleInitContext",
    "LifecycleLogRecord",
    "LifecycleLogger",
    "PackageInitElement",
    "StaticCorePackage",
]
