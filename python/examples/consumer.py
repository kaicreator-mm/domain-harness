"""Offline consumer. Run with python -I after installation."""

import asyncio

from domain_harness import (
    StandardWorkflowSession,
    WorkflowLimits,
    read_json,
    read_yaml,
    write_json,
)


async def main() -> None:
    limits: WorkflowLimits = {"maxCalls": 1, "maxSteps": 3, "maxDepth": 0}
    doc = read_yaml("project: demo")
    assert doc["kind"] == "SUCCEEDED"
    encoded = write_json(doc["value"])
    assert encoded["kind"] == "SUCCEEDED"
    assert read_json(encoded["value"]) == doc
    session = StandardWorkflowSession(limits)
    result = await session.run(lambda _: {"status": "COMPLETE", "value": doc["value"]})
    assert result == {"status": "COMPLETE", "value": {"project": "demo"}}
    print("DOMAIN_HARNESS_CONSUMER_OK")


if __name__ == "__main__":
    asyncio.run(main())
