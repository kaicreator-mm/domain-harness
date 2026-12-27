"""``domain_harness.cli`` 的公开类型声明（无 ``__future__.annotations``，保留运行时类型标记）。"""
from typing import Callable, Protocol, TypedDict


class CliAbortSignal(Protocol):
    """窄取消信号协议（与 TS ``AbortSignal`` 的子集对应）。

    实现方约定：
    - ``aborted``：布尔属性，``True`` 表示已取消；
    - ``add_callback(callback, once=True)``：注册无参数回调，``once`` 默认 ``True``（触发一次后不再触发）；
      若注册时已取消，实现可在注册时立即触发回调，``CliElement`` 也会在注册后复查 ``aborted``；
    - ``remove_callback(callback)``：移除先前注册的同一回调对象。

    此外 ``CliElement.run`` 也直接接受 ``asyncio.Event``（``is_set()`` 为已取消）。
    """

    aborted: bool

    def add_callback(self, callback: Callable[[], None], once: bool = True) -> None:
        """注册取消回调（``once=True`` 时只触发一次）。"""
        ...

    def remove_callback(self, callback: Callable[[], None]) -> None:
        """移除取消回调。"""
        ...


class CliRunOptions(TypedDict, total=False):
    """可信调用方前台命令可选输入、取消信号与输入字节上限（键名与 TS 字段名一致）。

    - ``stdin``：写入子进程 stdin 并关闭的字符串（按 UTF-8 编码，孤立代理项编码为 U+FFFD）；
      缺省（或 ``UNDEFINED``）表示不提供 stdin（子进程 stdin 接 DEVNULL）；``None`` 非字符串，拒绝为
      ``CLI_INVALID_INPUT``。
    - ``signal``：实现 ``CliAbortSignal`` 的信号对象或 ``asyncio.Event``。
    - ``maxInputBytes``：stdin UTF-8 字节数上限，缺省或 ``None`` 时为 ``65_536``，合法范围
      ``[1, 2_147_483_647]`` 内的安全整数。
    """

    stdin: str
    signal: CliAbortSignal
    maxInputBytes: int
