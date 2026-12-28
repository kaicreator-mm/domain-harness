"""单次有界非对话推理元素（移植 ``standard-typed-decision.ts:44-112`` ``TypedDecisionElement``）。

裁决顺序、失败码与两次 ``record_decision`` 的记录形状逐行对齐 TS 源码；
``reason.code == reason.message == 码``。非有限的 ``score`` 在响应快照层（A02
``snapshot_json``）即被拒绝，走 ``FAILED/TYPED_DECISION_INFERENCE_FAILED``（CTRL-ERR-8），
不是 ``UNKNOWN``。任何取消、超时、陈旧、未验证结果或异常都不得变成 ``COMPLETE``。
"""
import asyncio
import inspect
import uuid
from dataclasses import dataclass
from typing import Any, Callable

from domain_harness.base import UNDEFINED, is_finite, is_safe_integer, snapshot_json, utf16_length
from domain_harness.base._sentinel import is_undefined

from ._types import DecisionHost, TypedDecisionProjection

TYPED_DECISION_ADAPTER_INVALID = "TYPED_DECISION_ADAPTER_INVALID"
TYPED_DECISION_CANCELLED = "TYPED_DECISION_CANCELLED"
TYPED_DECISION_CONTROL_REQUIRED = "TYPED_DECISION_CONTROL_REQUIRED"
TYPED_DECISION_INFERENCE_FAILED = "TYPED_DECISION_INFERENCE_FAILED"
TYPED_DECISION_INVALID_RESULT = "TYPED_DECISION_INVALID_RESULT"
TYPED_DECISION_REQUEST_INVALID = "TYPED_DECISION_REQUEST_INVALID"
TYPED_DECISION_STALE = "TYPED_DECISION_STALE"
TYPED_DECISION_TIMEOUT = "TYPED_DECISION_TIMEOUT"

_MAX_ID_LENGTH = 1024
_MAX_TIMEOUT_MS = 2147483647

#: ECMAScript WhiteSpace（TAB/VT/FF/SP/NBSP/ZWNBSP + Zs 类）与 LineTerminator（LF/CR/LS/PS）全集
#: （ECMA-262 ``String.prototype.trim``；与 ``decision/_js.py`` 的集合一致，模块私有副本不跨模块导入）。
#: 与 Python ``str.strip()`` 缺省集合双向不同：本集合去 U+FEFF、不去 U+0085 与 U+001C–U+001F。
_JS_TRIM_CHARS = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


class TypedDecisionAdapterInvalidError(ValueError):
    """对应 TS ``Error('TYPED_DECISION_ADAPTER_INVALID')``（standard-typed-decision.ts:59）。

    ``name = "Error"`` 为类属性、``code`` 存于 ``__slots__``：oracle 对 ``err`` 的编码
    （``name`` 属性 + ``vars(exc)`` 去掉 ``name``）得到 ``fields == []``，与 TS 普通
    ``Error`` 逐字段一致。
    """

    __slots__ = ("code",)
    name = "Error"

    def __init__(self) -> None:
        super().__init__(TYPED_DECISION_ADAPTER_INVALID)
        self.code = TYPED_DECISION_ADAPTER_INVALID


def _stop(status: str, code: str) -> dict[str, Any]:
    """复现 ``stop``（:44）：非完成终态，``reason.code == reason.message == 码``。"""
    return {"status": status, "reason": {"code": code, "message": code}}


def _is_positive(value: Any) -> bool:
    """复现 ``positive``（:46）：``Number.isSafeInteger(v) && v > 0``（布尔不是数）。"""
    return is_safe_integer(value) and value > 0


class _TimeoutSignal:
    """``AbortSignal.timeout(ms)``（:86）的等价物：到时置位 ``aborted`` 并唤醒一次性监听。

    定时器只负责把信号置为已取消；适配器遵守取消合同自行收敛后，元素再按
    ``timer.aborted`` 分类。未触发的到时回调可在结算后取消（不影响已发生的中止）。
    """

    def __init__(self, timeout_ms: int) -> None:
        self._aborted = False
        self._listeners: list[tuple[Any, bool]] = []
        self._handle = asyncio.get_running_loop().call_later(timeout_ms / 1000.0, self._fire)

    def _fire(self) -> None:
        if self._aborted:
            return
        self._aborted = True
        for listener, once in list(self._listeners):
            if once:
                self.remove_event_listener("abort", listener)
            listener()

    @property
    def aborted(self) -> bool:
        return self._aborted

    def add_event_listener(self, event: str, listener: Any, *, once: bool = False) -> None:
        self._listeners.append((listener, bool(once)))

    def remove_event_listener(self, event: str, listener: Any) -> None:
        self._listeners = [(cb, flag) for cb, flag in self._listeners if cb is not listener]

    def cancel(self) -> None:
        if not self._aborted and self._handle is not None:
            self._handle.cancel()
            self._handle = None


class _CombinedSignal:
    """``AbortSignal.any([root.signal, timer])``（:86）的等价物。

    任一部分已取消或随后取消，本信号即取消；对缺少监听 API 的部分只做属性查询，
    仍保证 ``aborted`` 的即时正确性。TS 原生 ``AbortSignal.any`` 内部弱引用、不在被
    组合的信号上累积监听——Python 组合信号在结算后经 :meth:`unsubscribe` 退订，
    使长生命周期根信号上的强引用监听不随 ``decide`` 次数增长（RV2-M02-3）。
    """

    def __init__(self, *parts: Any) -> None:
        self._parts = list(parts)
        self._listeners: list[tuple[Any, bool]] = []
        self._woken = False
        # 绑定方法每次属性访问都是新对象：注册与退订必须共用同一引用（部件按恒等移除）。
        self._on_part_aborted = self._part_aborted
        for part in self._parts:
            listener_api = getattr(part, "add_event_listener", None)
            if callable(listener_api):
                listener_api("abort", self._on_part_aborted, once=True)
        if self.aborted:
            self._part_aborted()

    def _part_aborted(self) -> None:
        if self._woken:
            return
        self._woken = True
        for listener, once in list(self._listeners):
            if once:
                self.remove_event_listener("abort", listener)
            listener()

    @property
    def aborted(self) -> bool:
        return self._woken or any(part.aborted for part in self._parts)

    def add_event_listener(self, event: str, listener: Any, *, once: bool = False) -> None:
        self._listeners.append((listener, bool(once)))

    def remove_event_listener(self, event: str, listener: Any) -> None:
        self._listeners = [(cb, flag) for cb, flag in self._listeners if cb is not listener]

    def unsubscribe(self) -> None:
        """从提供监听 API 的部件上退订本组合信号的回调；无监听 API 的部件本就只做属性查询。"""
        for part in self._parts:
            remove = getattr(part, "remove_event_listener", None)
            if callable(remove):
                remove("abort", self._on_part_aborted)

    async def wait_aborted(self) -> None:
        """供遵守取消合同的适配器等待组合信号取消（一次性监听 + 竞态兜底）。"""
        if self.aborted:
            return
        woken = asyncio.Event()
        self.add_event_listener("abort", woken.set, once=True)
        if self.aborted:
            woken.set()
        await woken.wait()


@dataclass(frozen=True)
class _FrozenLimits:
    """适配器限额的冻结副本（:60 ``Object.freeze({...limits})``）。"""

    requestBytes: int
    responseBytes: int
    timeoutMs: int


@dataclass(frozen=True)
class _FrozenAdapter:
    """适配器的冻结副本（:60-61）；``infer`` 以绑定方法保存。

    ``scoreSemantics`` 未声明时为 ``UNDEFINED`` 哨兵（HYG2：TS
    ``...(adapter.scoreSemantics === undefined ? {} : {scoreSemantics: …})``，:60）；
    声明为 null 的适配器在构造期已被拒绝，不会进入冻结副本。
    """

    id: str
    revision: str
    limits: _FrozenLimits
    infer: Callable[[TypedDecisionProjection, Any], Any]
    scoreSemantics: Any = UNDEFINED


def _declared_semantics(adapter: Any) -> Any:
    """读取 ``scoreSemantics`` 原值：缺失/undefined 为 ``UNDEFINED``（HYG2 口径）。

    TS ``adapter.scoreSemantics !== undefined``（:58）只豁免缺失；显式 null（None）是
    「已声明的非法语义」，由构造期校验拒绝，这里原样返回。
    """
    return getattr(adapter, "scoreSemantics", UNDEFINED)


class TypedDecisionElement:
    """单次有界非对话推理；使用原根 Workflow 预算与记录，不增加模型 token 账本（:49-112）。"""

    __slots__ = ("_adapter",)

    def _is_id(self, value: Any) -> bool:
        """复现 ``id``（:45）：``typeof v==='string' && v.trim().length>0 && v.length<=1024``。

        三处逐字对齐 TS：① 长度按 **UTF-16 码元**（``base._utf.utf16_length``）；
        ② 上限量的是**未裁剪的原串** ``v.length``；③ ``trim`` 用 ECMAScript 空白集合
        ``_JS_TRIM_CHARS``（去 U+FEFF；不去 U+0085 与 U+001C–U+001F——Python
        ``str.strip()`` 缺省集合恰好相反）。只校验不回写；适配器 ``id``/``revision``/
        ``scoreSemantics`` 与请求 ``decisionId``/``revision``/``goal``/``factsRef``/
        ``planRef``/``assetRefs`` 项/候选 ``id`` 全部经由本判据。
        """
        if not isinstance(value, str):
            return False
        if value.strip(_JS_TRIM_CHARS) == "":
            return False
        return utf16_length(value) <= _MAX_ID_LENGTH

    def __init__(self, adapter: Any) -> None:
        limits = getattr(adapter, "limits", UNDEFINED)
        semantics = _declared_semantics(adapter)

        def limit_value(name: str) -> Any:
            # TS `![limits.requestBytes, limits.responseBytes, limits.timeoutMs].every(positive)`
            # （:57）：id / revision / infer 的判定先短路，只有它们合法才触达 limits 的属性
            # 读取；limits 缺失（undefined）/ null 时属性读取抛裸 TypeError（V8 同文案，
            # Node 实测：`new TypedDecisionElement({id,revision,infer})` →
            # TypeError: Cannot read properties of undefined (reading 'requestBytes')；
            # limits: null → 同文案 null 版）。RV3-M02-OBS-1：旧实现此处抛原生 AttributeError。
            # HYG4（RV-HYG3b-1）：limits 为非 dict（字符串 / 数字 / 布尔 / 数组 / 函数 /
            # 任意无该属性的对象）时 TS 的 `limits.requestBytes` 读出 undefined →
            # `positive(undefined)` 假 → `TYPED_DECISION_ADAPTER_INVALID`（Node v22.23.3
            # 逐形态实测）；与本文件 `getattr(adapter, name, UNDEFINED)` 同口径——
            # dict（含子类）→ `.get(name, UNDEFINED)`，装箱原始值 / list / tuple / 函数
            # 没有该属性 → UNDEFINED，其它对象 → getattr 缺省 UNDEFINED。旧实现
            # `limits.get(name)` 对非 dict 抛裸 AttributeError（缺陷）。
            if is_undefined(limits) or limits is None:
                raise TypeError(
                    "Cannot read properties of "
                    + ("undefined" if is_undefined(limits) else "null")
                    + " (reading '" + name + "')"
                )
            if isinstance(limits, dict):
                return limits.get(name, UNDEFINED)
            if isinstance(limits, (list, tuple, str, int, float, bool)):
                return UNDEFINED
            return getattr(limits, name, UNDEFINED)

        # TS `!id(adapter.id)||!id(adapter.revision)||typeof adapter.infer!=='function'||…`
        # （:57-58）逐项短路：缺 id / revision / infer 属性读出 undefined → 同一合同错误
        # TYPED_DECISION_ADAPTER_INVALID（Node 实测 `{}` 亦然——属性读取先于 limits 解构的
        # 属性访问）。属性存在且为 None 仍是 None（JSON null 是显式值，`_is_id(None)` 假）。
        if not self._is_id(getattr(adapter, "id", UNDEFINED)) \
                or not self._is_id(getattr(adapter, "revision", UNDEFINED)) \
                or not callable(getattr(adapter, "infer", None)) \
                or not _is_positive(limit_value("requestBytes")) \
                or not _is_positive(limit_value("responseBytes")) \
                or not _is_positive(limit_value("timeoutMs")) \
                or limit_value("timeoutMs") > _MAX_TIMEOUT_MS \
                or (not is_undefined(semantics) and not self._is_id(semantics)):
            raise TypedDecisionAdapterInvalidError()
        # 冻结副本（:60-61）：infer 以绑定方法保存；scoreSemantics 未声明则不携带（UNDEFINED）。
        self._adapter = _FrozenAdapter(
            id=adapter.id,
            revision=adapter.revision,
            limits=_FrozenLimits(
                requestBytes=limits["requestBytes"],
                responseBytes=limits["responseBytes"],
                timeoutMs=limits["timeoutMs"],
            ),
            infer=adapter.infer,
            scoreSemantics=semantics,
        )

    async def decide(self, root: DecisionHost, request: Any, current: Callable[[], bool]) -> dict[str, Any]:
        """裁决一次类型化决策，返回 ``StandardWorkflowOutcome[TypedDecisionResult]`` 形状的字典。"""
        adapter = self._adapter
        if root.signal.aborted:
            return _stop("FAILED", TYPED_DECISION_CANCELLED)
        if not self._is_fresh(current):
            return _stop("UNKNOWN", TYPED_DECISION_STALE)
        try:
            r = snapshot_json(request, adapter.limits.requestBytes)
            self._validate_request(r)
            projection = self._build_projection(r)
        except Exception:
            return _stop("FAILED", TYPED_DECISION_REQUEST_INVALID)
        return await root.invoke_outcome(lambda: self._settle(root, r, projection, current))

    def _is_fresh(self, current: Callable[[], bool]) -> bool:
        """复现 ``fresh``（:65）：``current() === true``，抛错或非严格真一律视为不新鲜。"""
        try:
            return current() is True
        except Exception:
            return False

    def _build_projection(self, r: Any) -> TypedDecisionProjection:
        """隔离投影（:75-76）：只带 ``decisionId/goal/context/candidates[{id,definition}]`` 的全新对象。

        TS ``context: r.context`` 在键缺失时读出 undefined——Python 用未定义哨兵镜像
        （键存在时取值不变；null 是合法 JSON 值原样保留）。
        """
        return {
            "decisionId": r["decisionId"],
            "goal": r["goal"],
            "context": r.get("context", UNDEFINED),
            "candidates": [{"id": c["id"], "definition": c["definition"]} for c in r["candidates"]],
        }

    def _validate_request(self, r: Any) -> None:
        """结构校验（:71-74）；任何不合法都抛 :class:`ValueError`，由 :meth:`decide` 统一捕获。

        ``r`` 是 ``snapshot_json`` 的全新副本：键访问失败（非对象/缺键）与 TS 读属性得到
        ``undefined`` 的 TypeError/失败同走 ``TYPED_DECISION_REQUEST_INVALID``。
        """
        if not self._is_id(r["decisionId"]) or not self._is_id(r["revision"]) or not self._is_id(r["goal"]) \
                or not self._is_id(r["factsRef"]) or not self._is_id(r["planRef"]):
            raise ValueError(TYPED_DECISION_REQUEST_INVALID)
        asset_refs = r["assetRefs"]
        if not isinstance(asset_refs, list) or not all(self._is_id(item) for item in asset_refs):
            raise ValueError(TYPED_DECISION_REQUEST_INVALID)
        candidates = r["candidates"]
        if not isinstance(candidates, list) or len(candidates) == 0:
            raise ValueError(TYPED_DECISION_REQUEST_INVALID)
        for candidate in candidates:
            if not isinstance(candidate, dict) or not self._is_id(candidate.get("id")) \
                    or not self._is_id(candidate.get("definition")):
                raise ValueError(TYPED_DECISION_REQUEST_INVALID)
        if len({candidate["id"] for candidate in candidates}) != len(candidates):
            raise ValueError(TYPED_DECISION_REQUEST_INVALID)
        # TS ``r.context === undefined``：快照不会产生 undefined，但缺键在 JS 读出 undefined
        # 同样失败——Python 对应「键必须存在」（null 是合法 JSON 值，允许）。
        if "context" not in r:
            raise ValueError(TYPED_DECISION_REQUEST_INVALID)

    def _record_selected(self, root: DecisionHost, record: dict[str, Any]) -> dict[str, Any]:
        """selected 阶段记录（:84）；宿主非 COMPLETE ⇒ 控制层拒绝（:85）。"""
        return root.record_decision(record)

    @staticmethod
    def _selected_status(admitted: Any) -> Any:
        """读宿主 selected 记录的状态（TS :84-85 ``admitted.status !== 'COMPLETE'``）。

        Node v22.23.3 实测（TS 基线 ``7775242a``）：缺 ``status`` 键读出 undefined、非对象
        原始值（字符串/数字/布尔）读 undefined 属性同样得到 undefined —— 都判
        ``CONTROL_REQUIRED``；``null``/``undefined`` 让属性读取抛 ``TypeError``
        （``Cannot read properties of null/undefined (reading 'status')``）并向外传播
        （直通宿主 decide 整体 throw；W02 形态宿主由 ``invoke_outcome`` 收敛为失败）。
        只有违反六态合同的宿主可达，属合同数据路径——不放宽其它校验。
        """
        if not isinstance(admitted, dict):
            if admitted is None:
                raise TypeError("Cannot read properties of null (reading 'status')")
            if is_undefined(admitted):
                raise TypeError("Cannot read properties of undefined (reading 'status')")
            return getattr(admitted, "status", None)
        return admitted.get("status")

    def _record_verification(self, root: DecisionHost, record: dict[str, Any]) -> dict[str, Any]:
        """verification 阶段记录（:106-108）：只记录合同接纳，不声称领域验证通过。"""
        return root.record_decision(record)

    @staticmethod
    def _failure_code(root_aborted: bool, timer_aborted: bool) -> str:
        """catch 路径的失败码优先级（:103）：取消 > 超时 > 推理失败。"""
        if root_aborted:
            return TYPED_DECISION_CANCELLED
        if timer_aborted:
            return TYPED_DECISION_TIMEOUT
        return TYPED_DECISION_INFERENCE_FAILED

    def _admit_result(self, raw: Any, r: Any) -> dict[str, Any] | None:
        """响应快照（:95）与结果裁决（:96-100）；``None`` ⇒ ``UNKNOWN/INVALID_RESULT``。

        非有限 ``score`` 与非 JSON 结果在快照层抛出，由 catch 归 ``INFERENCE_FAILED``
        （CTRL-ERR-8：不是 ``UNKNOWN``）。
        """
        value = snapshot_json(raw, self._adapter.limits.responseBytes)
        return self._classify(value, r["candidates"], self._adapter.scoreSemantics)

    def _classify(self, value: Any, candidates: Any, semantics: str | None) -> dict[str, Any] | None:
        """结果裁决（:96-100）。返回 ``COMPLETE`` 结果，或 ``None``（→ ``UNKNOWN/INVALID_RESULT``）。

        ``abstain`` 要求恰好一个键（:96）；``choice`` 键 ⊆ {kind, candidateId, score}（:97）、
        ``candidateId`` 必须在候选内（:98）、带 ``score`` 时适配器必须已声明 ``scoreSemantics``
        且分值有限（:99，``Number.isFinite`` 不做布尔/字符串强转）。``null.kind`` 在 TS 抛
        TypeError、被 catch 归为 ``INFERENCE_FAILED``，此处镜像。
        """
        if value is None:
            raise TypeError("Cannot read properties of null (reading 'kind')")
        if not isinstance(value, dict):
            return None
        keys = set(value.keys())
        if value.get("kind") == "abstain" and len(keys) == 1:
            return {"status": "COMPLETE", "value": value}
        if value.get("kind") == "choice" and keys <= {"kind", "candidateId", "score"}:
            candidate_id = value.get("candidateId")
            if not any(candidate["id"] == candidate_id for candidate in candidates):
                return None
            if "score" not in value:
                return {"status": "COMPLETE", "value": value}
            # TS `a.scoreSemantics !== undefined && Number.isFinite(value.score)`（:99）：
            # 只有缺失豁免；冻结副本的 null 已在构造期拒绝，此处 UNDEFINED 即未声明（HYG2）。
            if not is_undefined(semantics) and is_finite(value["score"]):
                return {"status": "COMPLETE", "value": value}
            return None
        return None

    def _post_inference_result(self, root: DecisionHost, timer: Any,
                               current: Callable[[], bool]) -> dict[str, Any] | None:
        """推理后的结算优先级（:91-93）：根取消 > 超时 > 不新鲜；``None`` 表示继续结果裁决。"""
        if root.signal.aborted:
            return _stop("FAILED", TYPED_DECISION_CANCELLED)
        if timer.aborted:
            return _stop("FAILED", TYPED_DECISION_TIMEOUT)
        if not self._is_fresh(current):
            return _stop("UNKNOWN", TYPED_DECISION_STALE)
        return None

    def _release_signal(self, signal: Any) -> None:
        """结算后释放组合信号（RV2-M02-3）：退订各部件上的监听，长生命周期根信号不累积强引用
        （TS :87 原生 ``AbortSignal.any`` 内部弱引用、不累积；取消传播语义不变）。"""
        signal.unsubscribe()

    async def _settle(self, root: DecisionHost, r: Any, projection: TypedDecisionProjection,
                      current: Callable[[], bool]) -> dict[str, Any]:
        """在 ``invoke_outcome`` 内结算：复查 → selected 记录 → 有界推理 → 裁决 → verification 记录。"""
        adapter = self._adapter
        if root.signal.aborted:
            return _stop("FAILED", TYPED_DECISION_CANCELLED)
        if not self._is_fresh(current):
            return _stop("UNKNOWN", TYPED_DECISION_STALE)
        metadata = {
            "rule": r["decisionId"],
            "version": r["revision"],
            "applicability": "eligible",
            "strategy": adapter.id,
            "strategyVersion": adapter.revision,
            "factsRef": r["factsRef"],
            "guardRef": r["planRef"],
            "occurrenceRef": str(uuid.uuid4()),
        }
        admitted = self._record_selected(root, {**metadata, "selected": adapter.id,
                                                "reason": "typed-inference-admitted", "phase": "selected"})
        if self._selected_status(admitted) != "COMPLETE":
            return _stop("FAILED", TYPED_DECISION_CONTROL_REQUIRED)
        timer = _TimeoutSignal(adapter.limits.timeoutMs)
        signal = _CombinedSignal(root.signal, timer)
        try:
            # 不以抢跑协程代替真实结算；宿主适配器必须遵循取消信号合同（:89）。
            # JS ``await`` 对普通值原样通过：Python 对应「非 awaitable 的 infer 返回值不解包等待」。
            raw = adapter.infer(projection, signal)
            if inspect.isawaitable(raw):
                raw = await raw
            result = self._post_inference_result(root, timer, current)
            if result is None:
                result = self._admit_result(raw, r) or _stop("UNKNOWN", TYPED_DECISION_INVALID_RESULT)
        except Exception:
            result = _stop("FAILED", self._failure_code(root.signal.aborted, timer.aborted))
        finally:
            timer.cancel()
            self._release_signal(signal)
        # 记录返回结果是否被合同接纳，不能声称领域验证已经通过（:105-108）。
        if result["status"] == "COMPLETE":
            selected = result["value"]["candidateId"] if result["value"]["kind"] == "choice" else "abstain"
            reason = "typed-result-contract-valid"
        else:
            selected = adapter.id
            reason = result["reason"]["code"]
        self._record_verification(root, {**metadata, "phase": "verification", "verification": "unknown",
                                         "selected": selected, "reason": reason,
                                         "outcomeStatus": result["status"]})
        return result
