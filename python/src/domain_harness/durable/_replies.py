"""Internal typed projections of durable replies, including non-JSON handles."""

from typing import Generic, Literal, NotRequired, TypeAlias, TypedDict, TypeVar

from domain_harness.codec import MemoryMetadata, PendingWaitView
from domain_harness.codec._types import RejectedReply

_T = TypeVar("_T")


class _Accepted(TypedDict, Generic[_T]):
    kind: Literal["accepted"]
    value: _T


Reply: TypeAlias = _Accepted[_T] | RejectedReply


class PendingPage(TypedDict):
    records: list[PendingWaitView]
    complete: bool
    nextCursor: NotRequired[str]


class MetadataPage(TypedDict):
    records: list[MemoryMetadata]
    examined: int
    complete: bool
    nextCursor: NotRequired[str]
