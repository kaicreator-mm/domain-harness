"""DomainHarness 结构化文件标准（B02，Issue #1959）。

移植 ``packages/domain-harness/src/standard-files.ts``：纯字符串解析与序列化（不读写文件），
输出三态文件结果 ``StandardFileOutcome``（``SUCCEEDED`` / ``UNKNOWN`` / ``FAILED``），与六态工作流状态无关。
运行依赖 ``PyYAML==6.0.5``（受限 ``SafeLoader`` 子类事件流 + 自研 core 1.2 组合与发射器）。
"""
from ._core import JsonReader, YamlReader, read_json, read_yaml, write_json, write_yaml
from ._types import StandardFileOutcome, StandardJsonValue

__all__ = [
    "JsonReader",
    "StandardFileOutcome",
    "StandardJsonValue",
    "YamlReader",
    "read_json",
    "read_yaml",
    "write_json",
    "write_yaml",
]
