"""V01 fixed consumer probes. Invoke with the wheel interpreter, API.tsv and report path.

Run mypy in an empty directory. Fixtures are explicit, independent of the candidate.
TypedDict probes override one typed field of an otherwise valid value, preserving
the other fields, including optional ones, without using casts or generated Any.
"""

from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# Value to substitute and the fixed names and fields which accept it.
_FIELDS = {
    "'example'": """
CorePackageMetadata.id DomainAppContext.appId LifecycleInitContext.appId LifecycleLogRecord.message
GraphQueryOptions.start TypedGraphEdge.from VectorCandidate.id VectorMatch.id CliRunOptions.stdin
HttpRequest.url HttpResponse.body AcceptedWaitInput.waitId AccessRequest.runId ArtifactReference.occurrenceId
DefinitionPin.codecId KnownStoreIdentity.storeId MemoryDomain.id MemoryRef.id MemoryScope.id OperationRef.operationId
OwnerIncarnation.id PendingWaitView.waitId RunView.id SourceReference.sourceId StoreOptions.path TrustedTime.sourceId
WaitEvent.waitId WaitSpec.decisionKey WaitVerification.evidenceRef CandidateEntry.id CandidateProjection.label
CandidateSource.revision DecisionDescription.key DecisionSelection.key EvidenceContext.scope EvidenceDependency.key
EvidenceObservation.key EvidenceRequirement.key InteractionCandidate.label InteractionField.label
ClarificationField.evidenceKey InteractionPrompt.title InteractionPromptSpec.title InteractionResponse.intentId
ModelProfile.model ModelRequest.action ModelToolCall.name ModelToolDescription.name ModelToolResult.callId
TypedDecisionProjection.goal TypedDecisionRequest.goal WorkflowCall.parentRun WorkflowIdentity.revision
WorkflowReply.contract ExecutionFlowRecord.scopeId WorkflowCompletionPolicy.goal WorkflowContextView.scopeId
WorkflowOccurrence.scopeId WorkflowCapability.id WorkflowFunctionBinding.id WorkflowNodeProposal.alias
WorkflowRegionDefinition.id WorkflowRegionProposal.regionId WorkflowRegionView.scopeId
""",
    "3": """
BoundedQueryLimits.maxReturned BoundedQueryResult.visited GraphQueryLimits.maxVisited GraphQueryResult.visited
VectorQueryOptions.topK VectorQueryResult.visited ExpressionLimits.maxAstDepth SQLiteDatabaseOptions.busyTimeoutMs
HttpLimits.timeoutMs ConfirmationView.confirmedAt DueWaitView.expectedRevision DurableResultView.resultRevision
DurableStoreLimits.maxRuns EffectiveStorePolicy.revision MemoryMetadata.retentionUntil MemoryPage.examined
MemoryQuery.limit MemoryRecord.validUntil ModelUsage.total WorkflowActorOptions.maxProjections
WorkflowControlLimits.maxEvents WorkflowKnowledgeFrame.epoch WorkflowKnowledgePolicy.maxItems
WorkflowLimits.maxDepth WorkflowNodeOptions.planRevision WorkflowRegionLimits.maxWork
""",
    "False": """
DueWaitPage.complete RunPage.complete CandidatePreparation.complete EvidenceInvalidation.complete
EvidenceResolution.complete InteractionRecord.valid InteractionSubmitResult.accepted
""",
    "[]": "GraphPath.nodes MemorySelection.required InteractionEvent.records",
    "'SQL'": "SQLiteTerminalFailureDetails.primaryCode",
    "'authority'": "MemoryCandidate.origin",
    "'eligible'": "CandidateAssessment.status",
    "'unresolved'": "ClarificationPreparation.status",
    "'failed'": "ClarificationResponse.status",
    "'ready'": "InteractionDecision.kind",
    "'complete'": "ExecutionFlowSnapshot.status",
    "lambda: True": "WorkflowControlOptions.current",
    "lambda x: x": "WorkflowTerminalContext.read WorkflowRoutes.COMPLETE",
    "{'id':'foo','role':'core','order':0}": "StaticCorePackage.packageMeta",
    "{'maxRecordBytes':1024}": "DurableWorkflowDefinition.durableLimits",
    "{'maxCalls':1,'maxDepth':2,'maxSteps':3}": "WorkflowEndpointOptions.limits",
    """{'operationId':'k1','inputDigest':'sha','operationSlot':'foo','providerId':'p',
        'resourceKey':'r','resourceNamespace':'n'}""".replace(
        "\n", ""
    ): "OperationReadback.original",
}
_PAIRS = {
    "StandardFileOutcome": (
        "{'kind':'SUCCEEDED','value':'yes'}",
        "{'kind':'SUCCEEDED','value':12}",
    ),
    "StandardJsonValue": ("{'a':[1,True,None]}", "b'bytes'"),
    "ExpressionScalar": ("1.0", "[1]"),
    "SQLiteNonThenable": ("'ready'", "1"),
    "SQLiteScalar": ("b'row'", "['row']"),
    "DurableReply": (
        "{'kind':'rejected','code':'SCOPE_DENIED'}",
        "{'kind':'rejected'}",
    ),
    "MemoryFields": ("{}", "{'test':42}"),
    "OperationObservation": (
        "{'kind':'unknown','operationId':'op','code':'PROVIDER_UNKNOWN'}",
        "{'kind':'unknown'}",
    ),
    "TypedDecisionResult": ("{'kind':'abstain'}", "{'kind':'choose'}"),
    "StandardWorkflowOutcome": (
        "{'status':'COMPLETE','value':'ok'}",
        "{'status':'COMPLETE','value':42}",
    ),
    "WorkflowAttempt": ("{'kind':'timeout','code':'expired'}", "{'kind':'timeout'}"),
    "WorkflowEdit": ("{'kind':'skip','node':'N'}", "{'kind':'skip'}"),
    "WorkflowSlotBinding": ("{'kind':'context','slot':'a'}", "{'kind':'context'}"),
    "WorkflowObservation": (
        "{'runId':'R','scopeId':'S','seq':1,'factRevision':1,'kind':'scope','stage':'start'}",
        "['runId']",
    ),
}
_LITERALS = {
    "BoundedQueryTruncationReason": "RESULT_LIMIT",
    "SQLiteErrorCode": "BUSY",
    "SQLiteFailureOrigin": "SQL",
    "ControlAction": "cancel",
    "DurableErrorCode": "PIN_MISMATCH",
    "MemoryScopeKind": "user",
    "RunPhase": "RUNNING",
    "WaitKind": "approval",
    "DecisionCondition": "yes",
    "EvidenceOrigin": "authority",
}
# Check structural member access or callable inputs without instantiating host-issued objects.
_MEMBERS = {
    "LifecycleLogger": ("x.error(log)", "x.error(42)"),
    "PackageInitElement": ("callback = x.start", "callback = x.not_registered"),
    "SQLiteTransaction": ("x.run('SELECT ?', [42])", "x.run(42, [])"),
    "DurableDeclarationRegistry": ("x.wait(source)", "x.wait('source')"),
    "DurableValueCodec": ("v: int = x.version", "v: str = x.version"),
    "MemoryField": ("v: int = x.maxEntries", "v: str = x.maxEntries"),
    "OperationAdapter": ("v: str = x.providerId", "v: int = x.providerId"),
    "TrustedHostPolicy": (
        "v: dh.OwnerIncarnation = x.currentOwner()",
        "x.currentOwner(1)",
    ),
    "WaitSource": ("v: dh.DurableValueCodec = x.codec", "v: int = x.codec"),
    "InteractionScope": ("x.step(lambda: 1)", "x.step()"),
    "TypedDecisionAdapter": ("v: str = x.id", "v: int = x.id"),
    "WorkflowTransport": ("x(call, None)", "x(42, None)"),
    "WorkflowNode": ("v: str = x.goal", "v: int = x.goal"),
    "WorkflowSlot": ("v: bool = x.accepts('v')", "x.accepts()"),
    "WorkflowSlotReader": ("x.read('field', None)", "x.read(None, None)"),
    "WorkflowSlotWriter": ("x.put('field', None, 1)", "x.put(1, None, 1)"),
    "ContextProjection": ("v: str = x.text", "v: int = x.text"),
    "ModelTurn": ("v: str = x.requestId", "v: int = x.requestId"),
    "PreparedMemoryModelRequest": (
        "await dh.generate_memory_model(root,None,x)",
        "await dh.generate_memory_model(root,None,{})",
    ),
}
_ONE = {
    "StandardFileOutcome",
    "SQLiteNonThenable",
    "BoundedQueryResult",
    "VectorCandidate",
    "VectorMatch",
    "VectorQueryResult",
    "CandidateEntry",
    "CandidatePreparation",
    "CandidateSource",
    "DecisionDescription",
    "DecisionSelection",
    "EvidenceDependency",
    "EvidenceInvalidation",
    "EvidenceRequirement",
    "ClarificationPreparation",
    "ClarificationResponse",
    "StandardWorkflowOutcome",
}
_TWO = {"EvidenceObservation", "EvidenceResolution", "ClarificationField"}


def cases():
    probes = dict(_MEMBERS)
    for value, fields in _FIELDS.items():
        for pair in fields.split():
            n, key = pair.split(".", 1)
            assert n not in probes, n
            probes[n] = (
                f"v: TYPE = {{**x, {key!r}: {value}}}",
                f"v: TYPE = {{**x, {key!r}: object()}}",
            )
    for n, v in _LITERALS.items():
        probes[n] = (f"v: TYPE = {v!r}", "v: TYPE = '__invalid__'")
    for n, (good, bad) in _PAIRS.items():
        probes[n] = (f"v: TYPE = {good}", f"v: TYPE = {bad}")
    return probes


def command(python, api, report):
    probes = cases()
    with api.open(encoding="utf8") as f:
        names = [
            r["python"]
            for r in csv.DictReader(f, delimiter="\t")
            if r["kind"] == "type"
        ]
    if set(names) != set(probes) or len(names) != 157:
        raise ValueError(sorted(set(names) ^ set(probes)))
    source = ["import domain_harness as dh"]
    rows = {}
    for n in names:
        t = (
            "dh."
            + n
            + (
                "[str, object]"
                if n == "WorkflowObservation"
                else "[str]"
                if n in _ONE
                else "[str, str]"
                if n in _TWO
                else ""
            )
        )
        for i, body in enumerate(probes[n]):
            source.append(
                f"async def probe_{n}_{i}(x: {t}, log: dh.LifecycleLogRecord, source: dh.WaitSource, call: dh.WorkflowCall, root: dh.NativeWorkflowContext) -> None:"
            )
            source.append("    " + body.replace("TYPE", t))
            rows[len(source)] = (n, i)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "consumer.py"
        path.write_text("\n".join(source) + "\n", encoding="utf8")
        (Path(d) / "mypy.ini").write_text("[mypy]\n", encoding="utf8")
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("PYTHONPATH", "MYPYPATH", "PYTHONHOME")
        }
        res = subprocess.run(
            [
                sys.executable,
                "-B",
                "-P",
                "-m",
                "mypy",
                "--strict",
                "--follow-imports=silent",
                "--python-executable",
                str(python),
                "--no-incremental",
                "--no-error-summary",
                "--no-pretty",
                "--no-color-output",
                "consumer.py",
            ],
            cwd=d,
            env=env,
            check=False,
            capture_output=True,
            text=True,
            timeout=180,
        )
    errors = {}
    for line in res.stdout.splitlines():
        if "error:" not in line:
            continue
        match = re.fullmatch(r"consumer.py:(\d+): error: (.*)", line)
        if not match or int(match[1]) not in rows:
            raise ValueError(line)
        errors.setdefault(int(match[1]), []).append(match[2])
    results = {n: {} for n in names}
    for line, (n, kind) in rows.items():
        issues = errors.get(line, [])
        valid_diagnostics = all(
            re.search(
                r"\[(typeddict-item|assignment|arg-type|call-arg|attr-defined|dict-item)\]$",
                msg,
            )
            for msg in issues
        )
        results[n]["negative" if kind else "positive"] = {
            "statement": source[line - 1].strip(),
            "errors": issues,
            "pass": bool(issues) == bool(kind) and valid_diagnostics,
        }
    report.write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    failed = [
        name
        for name, result in results.items()
        if not all(p["pass"] for p in result.values())
    ]
    if failed or res.returncode != 1:
        raise SystemExit(f"Type probe failed: {failed} {res.stderr}")
    print("157 positive and 157 negative consumer probes passed")


if __name__ == "__main__":
    command(*(Path(p).absolute() for p in sys.argv[1:]))
