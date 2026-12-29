"""DomainHarness 0.1.0 public Python API. Resolve capabilities on first use."""

import typing as _typing
from importlib import import_module as _import_module

__version__ = "0.1.0"

if _typing.TYPE_CHECKING:
    from .actor import StandardWorkflowOutcome as StandardWorkflowOutcome
    from .actor import WorkflowElement as WorkflowElement
    from .actor import XStateWorkflowElement as XStateWorkflowElement
    from .cli import CliElement as CliElement
    from .cli import CliRunOptions as CliRunOptions
    from .codec import AcceptedWaitInput as AcceptedWaitInput
    from .codec import AccessRequest as AccessRequest
    from .codec import ArtifactReference as ArtifactReference
    from .codec import ConfirmationView as ConfirmationView
    from .codec import ControlAction as ControlAction
    from .codec import DefinitionPin as DefinitionPin
    from .codec import DueWaitPage as DueWaitPage
    from .codec import DueWaitView as DueWaitView
    from .codec import DurableDeclarationRegistry as DurableDeclarationRegistry
    from .codec import DurableErrorCode as DurableErrorCode
    from .codec import DurableRebindManifest as DurableRebindManifest
    from .codec import DurableReply as DurableReply
    from .codec import DurableResultView as DurableResultView
    from .codec import DurableStoreLimits as DurableStoreLimits
    from .codec import DurableValueCodec as DurableValueCodec
    from .codec import DurableWorkflowDefinition as DurableWorkflowDefinition
    from .codec import EffectiveStorePolicy as EffectiveStorePolicy
    from .codec import KnownStoreIdentity as KnownStoreIdentity
    from .codec import MemoryCandidate as MemoryCandidate
    from .codec import MemoryDomain as MemoryDomain
    from .codec import MemoryField as MemoryField
    from .codec import MemoryFields as MemoryFields
    from .codec import MemoryMetadata as MemoryMetadata
    from .codec import MemoryPage as MemoryPage
    from .codec import MemoryQuery as MemoryQuery
    from .codec import MemoryRecord as MemoryRecord
    from .codec import MemoryRef as MemoryRef
    from .codec import MemoryScope as MemoryScope
    from .codec import MemoryScopeKind as MemoryScopeKind
    from .codec import OperationAdapter as OperationAdapter
    from .codec import OperationObservation as OperationObservation
    from .codec import OperationReadback as OperationReadback
    from .codec import OperationRef as OperationRef
    from .codec import OwnerIncarnation as OwnerIncarnation
    from .codec import PendingWaitView as PendingWaitView
    from .codec import RunPage as RunPage
    from .codec import RunPhase as RunPhase
    from .codec import RunView as RunView
    from .codec import SourceReference as SourceReference
    from .codec import StoreOptions as StoreOptions
    from .codec import TrustedHostPolicy as TrustedHostPolicy
    from .codec import TrustedTime as TrustedTime
    from .codec import WaitEvent as WaitEvent
    from .codec import WaitKind as WaitKind
    from .codec import WaitSource as WaitSource
    from .codec import WaitSpec as WaitSpec
    from .codec import WaitVerification as WaitVerification
    from .codec import default_durable_store_limits as default_durable_store_limits
    from .codec import validate_artifact_reference as validate_artifact_reference
    from .database import SQLiteDatabaseElement as SQLiteDatabaseElement
    from .database import SQLiteDatabaseError as SQLiteDatabaseError
    from .database import SQLiteDatabaseOptions as SQLiteDatabaseOptions
    from .database import SQLiteErrorCode as SQLiteErrorCode
    from .database import SQLiteFailureOrigin as SQLiteFailureOrigin
    from .database import SQLiteNonThenable as SQLiteNonThenable
    from .database import SQLiteScalar as SQLiteScalar
    from .database import SQLiteTerminalFailureDetails as SQLiteTerminalFailureDetails
    from .database import SQLiteTransaction as SQLiteTransaction
    from .decision import CandidateAssessment as CandidateAssessment
    from .decision import CandidateEntry as CandidateEntry
    from .decision import CandidatePreparation as CandidatePreparation
    from .decision import CandidateProjection as CandidateProjection
    from .decision import CandidateSource as CandidateSource
    from .decision import DecisionCondition as DecisionCondition
    from .decision import DecisionDescription as DecisionDescription
    from .decision import DecisionSelection as DecisionSelection
    from .decision import EvidenceContext as EvidenceContext
    from .decision import EvidenceDependency as EvidenceDependency
    from .decision import EvidenceInvalidation as EvidenceInvalidation
    from .decision import EvidenceObservation as EvidenceObservation
    from .decision import EvidenceOrigin as EvidenceOrigin
    from .decision import EvidenceRequirement as EvidenceRequirement
    from .decision import EvidenceResolution as EvidenceResolution
    from .decision import InteractionCandidate as InteractionCandidate
    from .decision import InteractionField as InteractionField
    from .decision import invalidate_evidence as invalidate_evidence
    from .decision import prepare_candidates as prepare_candidates
    from .decision import resolve_evidence as resolve_evidence
    from .decision import select_next_decision as select_next_decision
    from .durable import ClientWorkflowStoreElement as ClientWorkflowStoreElement
    from .durable import DurableWorkflowElement as DurableWorkflowElement
    from .durable import WorkflowMemoryElement as WorkflowMemoryElement
    from .expression import BoundedExpressionElement as BoundedExpressionElement
    from .expression import ExpressionLimits as ExpressionLimits
    from .expression import ExpressionScalar as ExpressionScalar
    from .external import ExternalWorkflowElement as ExternalWorkflowElement
    from .external import WorkflowCall as WorkflowCall
    from .external import WorkflowEndpointElement as WorkflowEndpointElement
    from .external import WorkflowEndpointOptions as WorkflowEndpointOptions
    from .external import WorkflowIdentity as WorkflowIdentity
    from .external import WorkflowReply as WorkflowReply
    from .external import WorkflowTransport as WorkflowTransport
    from .external import http_workflow_transport as http_workflow_transport
    from .files import JsonReader as JsonReader
    from .files import StandardFileOutcome as StandardFileOutcome
    from .files import StandardJsonValue as StandardJsonValue
    from .files import YamlReader as YamlReader
    from .files import read_json as read_json
    from .files import read_yaml as read_yaml
    from .files import write_json as write_json
    from .files import write_yaml as write_yaml
    from .http import HttpElement as HttpElement
    from .http import HttpLimits as HttpLimits
    from .http import HttpRequest as HttpRequest
    from .http import HttpResponse as HttpResponse
    from .interaction import ClarificationElement as ClarificationElement
    from .interaction import ClarificationField as ClarificationField
    from .interaction import ClarificationPreparation as ClarificationPreparation
    from .interaction import ClarificationResponse as ClarificationResponse
    from .interaction import InteractionDecision as InteractionDecision
    from .interaction import InteractionElement as InteractionElement
    from .interaction import InteractionEvent as InteractionEvent
    from .interaction import InteractionPrompt as InteractionPrompt
    from .interaction import InteractionPromptSpec as InteractionPromptSpec
    from .interaction import InteractionRecord as InteractionRecord
    from .interaction import InteractionResponse as InteractionResponse
    from .interaction import InteractionScope as InteractionScope
    from .interaction import InteractionSubmitResult as InteractionSubmitResult
    from .interaction import (
        run_interactive_recognition_handling as run_interactive_recognition_handling,
    )
    from .lifecycle import CorePackageMetadata as CorePackageMetadata
    from .lifecycle import DomainAppContext as DomainAppContext
    from .lifecycle import KernelLifecycle as KernelLifecycle
    from .lifecycle import LifecycleInitContext as LifecycleInitContext
    from .lifecycle import LifecycleLogger as LifecycleLogger
    from .lifecycle import LifecycleLogRecord as LifecycleLogRecord
    from .lifecycle import PackageInitElement as PackageInitElement
    from .lifecycle import StaticCorePackage as StaticCorePackage
    from .memory import ContextProjection as ContextProjection
    from .memory import MemorySelection as MemorySelection
    from .memory import PreparedMemoryModelRequest as PreparedMemoryModelRequest
    from .memory import assemble_memory_model_request as assemble_memory_model_request
    from .memory import compact_memory_context as compact_memory_context
    from .memory import generate_memory_model as generate_memory_model
    from .memory import select_memory_context as select_memory_context
    from .memory import validate_memory_artifact as validate_memory_artifact
    from .model import ModelElement as ModelElement
    from .model import ModelProfile as ModelProfile
    from .model import ModelRequest as ModelRequest
    from .model import ModelToolCall as ModelToolCall
    from .model import ModelToolDescription as ModelToolDescription
    from .model import ModelToolResult as ModelToolResult
    from .model import ModelTurn as ModelTurn
    from .operation import execute_durable_operation as execute_durable_operation
    from .query import BoundedQueryElement as BoundedQueryElement
    from .query import BoundedQueryLimits as BoundedQueryLimits
    from .query import BoundedQueryResult as BoundedQueryResult
    from .query import BoundedQueryTruncationReason as BoundedQueryTruncationReason
    from .query import GraphPath as GraphPath
    from .query import GraphQueryElement as GraphQueryElement
    from .query import GraphQueryLimits as GraphQueryLimits
    from .query import GraphQueryOptions as GraphQueryOptions
    from .query import GraphQueryResult as GraphQueryResult
    from .query import TypedGraphEdge as TypedGraphEdge
    from .query import VectorCandidate as VectorCandidate
    from .query import VectorMatch as VectorMatch
    from .query import VectorQueryElement as VectorQueryElement
    from .query import VectorQueryOptions as VectorQueryOptions
    from .query import VectorQueryResult as VectorQueryResult
    from .region import WorkflowCapability as WorkflowCapability
    from .region import WorkflowEdit as WorkflowEdit
    from .region import WorkflowFunctionBinding as WorkflowFunctionBinding
    from .region import WorkflowNodeProposal as WorkflowNodeProposal
    from .region import WorkflowRegionDefinition as WorkflowRegionDefinition
    from .region import WorkflowRegionLimits as WorkflowRegionLimits
    from .region import WorkflowRegionProposal as WorkflowRegionProposal
    from .region import WorkflowRegionView as WorkflowRegionView
    from .region import WorkflowSlot as WorkflowSlot
    from .region import WorkflowSlotBinding as WorkflowSlotBinding
    from .region import WorkflowSlotReader as WorkflowSlotReader
    from .region import WorkflowSlotWriter as WorkflowSlotWriter
    from .region import bind_workflow_function as bind_workflow_function
    from .region import bind_workflow_region as bind_workflow_region
    from .region import create_workflow_slot as create_workflow_slot
    from .region import run_workflow_region as run_workflow_region
    from .session import ExecutionFlowRecord as ExecutionFlowRecord
    from .session import ExecutionFlowSnapshot as ExecutionFlowSnapshot
    from .session import ModelUsage as ModelUsage
    from .session import NativeWorkflowContext as NativeWorkflowContext
    from .session import StandardWorkflowSession as StandardWorkflowSession
    from .session import WorkflowActorOptions as WorkflowActorOptions
    from .session import WorkflowAttempt as WorkflowAttempt
    from .session import WorkflowCompletionPolicy as WorkflowCompletionPolicy
    from .session import WorkflowContextView as WorkflowContextView
    from .session import WorkflowControlLimits as WorkflowControlLimits
    from .session import WorkflowControlOptions as WorkflowControlOptions
    from .session import WorkflowKnowledgeFrame as WorkflowKnowledgeFrame
    from .session import WorkflowKnowledgePolicy as WorkflowKnowledgePolicy
    from .session import WorkflowLimits as WorkflowLimits
    from .session import WorkflowNode as WorkflowNode
    from .session import WorkflowNodeOptions as WorkflowNodeOptions
    from .session import WorkflowObservation as WorkflowObservation
    from .session import WorkflowOccurrence as WorkflowOccurrence
    from .session import WorkflowRoutes as WorkflowRoutes
    from .session import WorkflowTerminalContext as WorkflowTerminalContext
    from .session import route_workflow_outcome as route_workflow_outcome
    from .session import run_recognition_handling as run_recognition_handling
    from .typed import TypedDecisionAdapter as TypedDecisionAdapter
    from .typed import TypedDecisionElement as TypedDecisionElement
    from .typed import TypedDecisionProjection as TypedDecisionProjection
    from .typed import TypedDecisionRequest as TypedDecisionRequest
    from .typed import TypedDecisionResult as TypedDecisionResult

__all__ = [
    "AcceptedWaitInput",
    "AccessRequest",
    "ArtifactReference",
    "BoundedExpressionElement",
    "BoundedQueryElement",
    "BoundedQueryLimits",
    "BoundedQueryResult",
    "BoundedQueryTruncationReason",
    "CandidateAssessment",
    "CandidateEntry",
    "CandidatePreparation",
    "CandidateProjection",
    "CandidateSource",
    "ClarificationElement",
    "ClarificationField",
    "ClarificationPreparation",
    "ClarificationResponse",
    "CliElement",
    "CliRunOptions",
    "ClientWorkflowStoreElement",
    "ConfirmationView",
    "ContextProjection",
    "ControlAction",
    "CorePackageMetadata",
    "DecisionCondition",
    "DecisionDescription",
    "DecisionSelection",
    "DefinitionPin",
    "DomainAppContext",
    "DueWaitPage",
    "DueWaitView",
    "DurableDeclarationRegistry",
    "DurableErrorCode",
    "DurableRebindManifest",
    "DurableReply",
    "DurableResultView",
    "DurableStoreLimits",
    "DurableValueCodec",
    "DurableWorkflowDefinition",
    "DurableWorkflowElement",
    "EffectiveStorePolicy",
    "EvidenceContext",
    "EvidenceDependency",
    "EvidenceInvalidation",
    "EvidenceObservation",
    "EvidenceOrigin",
    "EvidenceRequirement",
    "EvidenceResolution",
    "ExecutionFlowRecord",
    "ExecutionFlowSnapshot",
    "ExpressionLimits",
    "ExpressionScalar",
    "ExternalWorkflowElement",
    "GraphPath",
    "GraphQueryElement",
    "GraphQueryLimits",
    "GraphQueryOptions",
    "GraphQueryResult",
    "HttpElement",
    "HttpLimits",
    "HttpRequest",
    "HttpResponse",
    "InteractionCandidate",
    "InteractionDecision",
    "InteractionElement",
    "InteractionEvent",
    "InteractionField",
    "InteractionPrompt",
    "InteractionPromptSpec",
    "InteractionRecord",
    "InteractionResponse",
    "InteractionScope",
    "InteractionSubmitResult",
    "JsonReader",
    "KernelLifecycle",
    "KnownStoreIdentity",
    "LifecycleInitContext",
    "LifecycleLogRecord",
    "LifecycleLogger",
    "MemoryCandidate",
    "MemoryDomain",
    "MemoryField",
    "MemoryFields",
    "MemoryMetadata",
    "MemoryPage",
    "MemoryQuery",
    "MemoryRecord",
    "MemoryRef",
    "MemoryScope",
    "MemoryScopeKind",
    "MemorySelection",
    "ModelElement",
    "ModelProfile",
    "ModelRequest",
    "ModelToolCall",
    "ModelToolDescription",
    "ModelToolResult",
    "ModelTurn",
    "ModelUsage",
    "NativeWorkflowContext",
    "OperationAdapter",
    "OperationObservation",
    "OperationReadback",
    "OperationRef",
    "OwnerIncarnation",
    "PackageInitElement",
    "PendingWaitView",
    "PreparedMemoryModelRequest",
    "RunPage",
    "RunPhase",
    "RunView",
    "SQLiteDatabaseElement",
    "SQLiteDatabaseError",
    "SQLiteDatabaseOptions",
    "SQLiteErrorCode",
    "SQLiteFailureOrigin",
    "SQLiteNonThenable",
    "SQLiteScalar",
    "SQLiteTerminalFailureDetails",
    "SQLiteTransaction",
    "SourceReference",
    "StandardFileOutcome",
    "StandardJsonValue",
    "StandardWorkflowOutcome",
    "StandardWorkflowSession",
    "StaticCorePackage",
    "StoreOptions",
    "TrustedHostPolicy",
    "TrustedTime",
    "TypedDecisionAdapter",
    "TypedDecisionElement",
    "TypedDecisionProjection",
    "TypedDecisionRequest",
    "TypedDecisionResult",
    "TypedGraphEdge",
    "VectorCandidate",
    "VectorMatch",
    "VectorQueryElement",
    "VectorQueryOptions",
    "VectorQueryResult",
    "WaitEvent",
    "WaitKind",
    "WaitSource",
    "WaitSpec",
    "WaitVerification",
    "WorkflowActorOptions",
    "WorkflowAttempt",
    "WorkflowCall",
    "WorkflowCapability",
    "WorkflowCompletionPolicy",
    "WorkflowContextView",
    "WorkflowControlLimits",
    "WorkflowControlOptions",
    "WorkflowEdit",
    "WorkflowElement",
    "WorkflowEndpointElement",
    "WorkflowEndpointOptions",
    "WorkflowFunctionBinding",
    "WorkflowIdentity",
    "WorkflowKnowledgeFrame",
    "WorkflowKnowledgePolicy",
    "WorkflowLimits",
    "WorkflowMemoryElement",
    "WorkflowNode",
    "WorkflowNodeOptions",
    "WorkflowNodeProposal",
    "WorkflowObservation",
    "WorkflowOccurrence",
    "WorkflowRegionDefinition",
    "WorkflowRegionLimits",
    "WorkflowRegionProposal",
    "WorkflowRegionView",
    "WorkflowReply",
    "WorkflowRoutes",
    "WorkflowSlot",
    "WorkflowSlotBinding",
    "WorkflowSlotReader",
    "WorkflowSlotWriter",
    "WorkflowTerminalContext",
    "WorkflowTransport",
    "XStateWorkflowElement",
    "YamlReader",
    "assemble_memory_model_request",
    "bind_workflow_function",
    "bind_workflow_region",
    "compact_memory_context",
    "create_workflow_slot",
    "default_durable_store_limits",
    "execute_durable_operation",
    "generate_memory_model",
    "http_workflow_transport",
    "invalidate_evidence",
    "prepare_candidates",
    "read_json",
    "read_yaml",
    "resolve_evidence",
    "route_workflow_outcome",
    "run_interactive_recognition_handling",
    "run_recognition_handling",
    "run_workflow_region",
    "select_memory_context",
    "select_next_decision",
    "validate_artifact_reference",
    "validate_memory_artifact",
    "write_json",
    "write_yaml",
]

_MODULES = {
    "AcceptedWaitInput": "codec",
    "AccessRequest": "codec",
    "ArtifactReference": "codec",
    "BoundedExpressionElement": "expression",
    "BoundedQueryElement": "query",
    "BoundedQueryLimits": "query",
    "BoundedQueryResult": "query",
    "BoundedQueryTruncationReason": "query",
    "CandidateAssessment": "decision",
    "CandidateEntry": "decision",
    "CandidatePreparation": "decision",
    "CandidateProjection": "decision",
    "CandidateSource": "decision",
    "ClarificationElement": "interaction",
    "ClarificationField": "interaction",
    "ClarificationPreparation": "interaction",
    "ClarificationResponse": "interaction",
    "CliElement": "cli",
    "CliRunOptions": "cli",
    "ClientWorkflowStoreElement": "durable",
    "ConfirmationView": "codec",
    "ContextProjection": "memory",
    "ControlAction": "codec",
    "CorePackageMetadata": "lifecycle",
    "DecisionCondition": "decision",
    "DecisionDescription": "decision",
    "DecisionSelection": "decision",
    "DefinitionPin": "codec",
    "DomainAppContext": "lifecycle",
    "DueWaitPage": "codec",
    "DueWaitView": "codec",
    "DurableDeclarationRegistry": "codec",
    "DurableErrorCode": "codec",
    "DurableRebindManifest": "codec",
    "DurableReply": "codec",
    "DurableResultView": "codec",
    "DurableStoreLimits": "codec",
    "DurableValueCodec": "codec",
    "DurableWorkflowDefinition": "codec",
    "DurableWorkflowElement": "durable",
    "EffectiveStorePolicy": "codec",
    "EvidenceContext": "decision",
    "EvidenceDependency": "decision",
    "EvidenceInvalidation": "decision",
    "EvidenceObservation": "decision",
    "EvidenceOrigin": "decision",
    "EvidenceRequirement": "decision",
    "EvidenceResolution": "decision",
    "ExecutionFlowRecord": "session",
    "ExecutionFlowSnapshot": "session",
    "ExpressionLimits": "expression",
    "ExpressionScalar": "expression",
    "ExternalWorkflowElement": "external",
    "GraphPath": "query",
    "GraphQueryElement": "query",
    "GraphQueryLimits": "query",
    "GraphQueryOptions": "query",
    "GraphQueryResult": "query",
    "HttpElement": "http",
    "HttpLimits": "http",
    "HttpRequest": "http",
    "HttpResponse": "http",
    "InteractionCandidate": "decision",
    "InteractionDecision": "interaction",
    "InteractionElement": "interaction",
    "InteractionEvent": "interaction",
    "InteractionField": "decision",
    "InteractionPrompt": "interaction",
    "InteractionPromptSpec": "interaction",
    "InteractionRecord": "interaction",
    "InteractionResponse": "interaction",
    "InteractionScope": "interaction",
    "InteractionSubmitResult": "interaction",
    "JsonReader": "files",
    "KernelLifecycle": "lifecycle",
    "KnownStoreIdentity": "codec",
    "LifecycleInitContext": "lifecycle",
    "LifecycleLogRecord": "lifecycle",
    "LifecycleLogger": "lifecycle",
    "MemoryCandidate": "codec",
    "MemoryDomain": "codec",
    "MemoryField": "codec",
    "MemoryFields": "codec",
    "MemoryMetadata": "codec",
    "MemoryPage": "codec",
    "MemoryQuery": "codec",
    "MemoryRecord": "codec",
    "MemoryRef": "codec",
    "MemoryScope": "codec",
    "MemoryScopeKind": "codec",
    "MemorySelection": "memory",
    "ModelElement": "model",
    "ModelProfile": "model",
    "ModelRequest": "model",
    "ModelToolCall": "model",
    "ModelToolDescription": "model",
    "ModelToolResult": "model",
    "ModelTurn": "model",
    "ModelUsage": "session",
    "NativeWorkflowContext": "session",
    "OperationAdapter": "codec",
    "OperationObservation": "codec",
    "OperationReadback": "codec",
    "OperationRef": "codec",
    "OwnerIncarnation": "codec",
    "PackageInitElement": "lifecycle",
    "PendingWaitView": "codec",
    "PreparedMemoryModelRequest": "memory",
    "RunPage": "codec",
    "RunPhase": "codec",
    "RunView": "codec",
    "SQLiteDatabaseElement": "database",
    "SQLiteDatabaseError": "database",
    "SQLiteDatabaseOptions": "database",
    "SQLiteErrorCode": "database",
    "SQLiteFailureOrigin": "database",
    "SQLiteNonThenable": "database",
    "SQLiteScalar": "database",
    "SQLiteTerminalFailureDetails": "database",
    "SQLiteTransaction": "database",
    "SourceReference": "codec",
    "StandardFileOutcome": "files",
    "StandardJsonValue": "files",
    "StandardWorkflowOutcome": "actor",
    "StandardWorkflowSession": "session",
    "StaticCorePackage": "lifecycle",
    "StoreOptions": "codec",
    "TrustedHostPolicy": "codec",
    "TrustedTime": "codec",
    "TypedDecisionAdapter": "typed",
    "TypedDecisionElement": "typed",
    "TypedDecisionProjection": "typed",
    "TypedDecisionRequest": "typed",
    "TypedDecisionResult": "typed",
    "TypedGraphEdge": "query",
    "VectorCandidate": "query",
    "VectorMatch": "query",
    "VectorQueryElement": "query",
    "VectorQueryOptions": "query",
    "VectorQueryResult": "query",
    "WaitEvent": "codec",
    "WaitKind": "codec",
    "WaitSource": "codec",
    "WaitSpec": "codec",
    "WaitVerification": "codec",
    "WorkflowActorOptions": "session",
    "WorkflowAttempt": "session",
    "WorkflowCall": "external",
    "WorkflowCapability": "region",
    "WorkflowCompletionPolicy": "session",
    "WorkflowContextView": "session",
    "WorkflowControlLimits": "session",
    "WorkflowControlOptions": "session",
    "WorkflowEdit": "region",
    "WorkflowElement": "actor",
    "WorkflowEndpointElement": "external",
    "WorkflowEndpointOptions": "external",
    "WorkflowFunctionBinding": "region",
    "WorkflowIdentity": "external",
    "WorkflowKnowledgeFrame": "session",
    "WorkflowKnowledgePolicy": "session",
    "WorkflowLimits": "session",
    "WorkflowMemoryElement": "durable",
    "WorkflowNode": "session",
    "WorkflowNodeOptions": "session",
    "WorkflowNodeProposal": "region",
    "WorkflowObservation": "session",
    "WorkflowOccurrence": "session",
    "WorkflowRegionDefinition": "region",
    "WorkflowRegionLimits": "region",
    "WorkflowRegionProposal": "region",
    "WorkflowRegionView": "region",
    "WorkflowReply": "external",
    "WorkflowRoutes": "session",
    "WorkflowSlot": "region",
    "WorkflowSlotBinding": "region",
    "WorkflowSlotReader": "region",
    "WorkflowSlotWriter": "region",
    "WorkflowTerminalContext": "session",
    "WorkflowTransport": "external",
    "XStateWorkflowElement": "actor",
    "YamlReader": "files",
    "assemble_memory_model_request": "memory",
    "bind_workflow_function": "region",
    "bind_workflow_region": "region",
    "compact_memory_context": "memory",
    "create_workflow_slot": "region",
    "default_durable_store_limits": "codec",
    "execute_durable_operation": "operation",
    "generate_memory_model": "memory",
    "http_workflow_transport": "external",
    "invalidate_evidence": "decision",
    "prepare_candidates": "decision",
    "read_json": "files",
    "read_yaml": "files",
    "resolve_evidence": "decision",
    "route_workflow_outcome": "session",
    "run_interactive_recognition_handling": "interaction",
    "run_recognition_handling": "session",
    "run_workflow_region": "region",
    "select_memory_context": "memory",
    "select_next_decision": "decision",
    "validate_artifact_reference": "codec",
    "validate_memory_artifact": "memory",
    "write_json": "files",
    "write_yaml": "files",
}


if not _typing.TYPE_CHECKING:

    def __getattr__(name: str) -> object:
        """Only statically declared exports are eligible for resolution."""
        module = _MODULES.get(name)
        if module is None:
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
        value = getattr(_import_module(f".{module}", __name__), name)
        globals()[name] = value
        return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
