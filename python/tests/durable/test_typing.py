"""Public signatures of issued workflow, store and memory handles."""

from inspect import signature
from typing import TYPE_CHECKING, assert_type, get_type_hints

from domain_harness.codec import DurableWorkflowDefinition, RunView, StoreOptions
from domain_harness.durable import (
    ClientWorkflowStoreElement,
    DurableWorkflowElement,
    WorkflowMemoryElement,
)


def test_public_methods_have_resolvable_annotations() -> None:
    for cls, methods in (
        (
            ClientWorkflowStoreElement,
            "open inspect_identity inspect_limits configure_limits bind memory observe_operation control inspect list list_due close",
        ),
        (
            DurableWorkflowElement,
            "start resume acknowledge_result read_result pending_wait list_pending_waits acknowledge_wait_publication resolve_wait",
        ),
        (
            WorkflowMemoryElement,
            "read query capture correct metadata query_metadata revoke remove handoff",
        ),
    ):
        for name in methods.split():
            member = getattr(cls, name)
            assert set(get_type_hints(member)) == (
                set(signature(member).parameters) - {"self"}
            ) | {"return"}


if TYPE_CHECKING:

    async def _consumer(
        options: StoreOptions,
        definition: DurableWorkflowDefinition,
        memory: WorkflowMemoryElement,
    ) -> None:
        opened = ClientWorkflowStoreElement.open(options, "create-new")
        if opened["kind"] != "accepted":
            return
        store = assert_type(opened["value"], ClientWorkflowStoreElement)
        bound = store.bind(definition)
        if bound["kind"] != "accepted":
            return
        workflow = assert_type(bound["value"], DurableWorkflowElement)
        started = await workflow.start("order", 12)
        if started["kind"] == "accepted":
            view = assert_type(started["value"], RunView)
            await workflow.resume(view["id"], view["revision"])
            store.control(view["id"], view["controlRevision"], "pause")

        # mypy --strict requires each ignore to be used.
        await workflow.resume([], "str")  # type: ignore[arg-type]
        store.control("order", 0, "invalid")  # type: ignore[arg-type]
        memory.read("key", None)  # type: ignore[arg-type]
        await workflow.resolve_wait("order", {})  # type: ignore[typeddict-item]
        ClientWorkflowStoreElement.open(options, "reset")  # type: ignore[arg-type]
