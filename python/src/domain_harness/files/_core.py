"""公开函数与 Reader Element（``standard-files.ts:127-159``）。"""
from __future__ import annotations

from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import utf8_byte_length

from ._json_io import invalid_outcome, ok_outcome, parse_json_source, serialize_json, unknown_outcome
from ._snapshot import LIMIT, LimitExceeded, snapshot
from ._types import StandardFileOutcome, StandardJsonValue
from ._yaml_emit import stringify_yaml
from ._yaml_load import parse_yaml_source


def read_json(source: str) -> StandardFileOutcome[StandardJsonValue]:
    """解析 JSON 文本（原生 ``JSON.parse`` 口径 + 1MiB 源字节上限 + ``snapshot`` 预算与值域检查）。"""
    return parse_json_source(source)  # type: ignore[return-value]


def read_yaml(source: str) -> StandardFileOutcome[StandardJsonValue]:
    """受限 YAML core 1.2 解析（不读取文件、不执行标签构造器，别名预算 32，结果过 ``snapshot``）。"""
    return parse_yaml_source(source)  # type: ignore[return-value]


def _serialize_yaml(value: object):
    if is_undefined(value):
        return unknown_outcome()
    try:
        safe = snapshot(value)
        text = stringify_yaml(safe)
        if utf8_byte_length(text) > LIMIT:
            return invalid_outcome(True)
        return ok_outcome(text)
    except LimitExceeded:
        return invalid_outcome(True)
    except Exception:
        return invalid_outcome(False)


def write_json(value: StandardJsonValue) -> StandardFileOutcome[str]:
    """将标准 JSON 值序列化为 2 空格缩进 JSON 文本（以 ``"\\n"`` 结尾；纯字符串变换，不读写文件）。"""
    return serialize_json(value)  # type: ignore[return-value]


def write_yaml(value: StandardJsonValue) -> StandardFileOutcome[str]:
    """将标准 JSON 值序列化为 YAML 1.2 core 文本（块风格、npm ``yaml`` 字节口径、自带结尾换行）。"""
    return _serialize_yaml(value)  # type: ignore[return-value]


class JsonReader:
    """应用级 JSON Reader Element，可在不同资源间复用同一实例（``standard-files.ts:148-151``）。"""

    def read(self, source: str) -> StandardFileOutcome[StandardJsonValue]:
        return read_json(source)

    def write(self, value: StandardJsonValue) -> StandardFileOutcome[str]:
        return write_json(value)


class YamlReader:
    """应用级 YAML Reader Element，基于 PyYAML 受限事件解析与受限发射器（``standard-files.ts:156-159``）。"""

    def read(self, source: str) -> StandardFileOutcome[StandardJsonValue]:
        return read_yaml(source)

    def write(self, value: StandardJsonValue) -> StandardFileOutcome[str]:
        return write_yaml(value)
