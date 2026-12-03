from typing import Literal
from uuid import UUID

from pydantic import BaseModel

Operation = Literal["search_api", "retrieval", "answer_api", "generation", "agent", "investigation",
                    "mcp", "approval_execution"]
Outcome = Literal["succeeded", "failed", "denied", "timed_out", "cancelled", "resource_limited"]
Tool = Literal["knowledge_search", "document_lookup", "service_health", "incident_details",
               "similar_incidents", "resolution_history", "incident_knowledge"]
Model = Literal["Gemma 3", "Other local model"]


class Trace(BaseModel):
    request_id: UUID
    operation: Operation
    outcome: Outcome
    duration_ms: float
    tool: Tool | None = None
    model: Model | None = None


class OperationMetrics(BaseModel):
    operation: Operation
    count: int
    succeeded: int
    failed: int
    success_rate: float | None
    timeouts: int
    resource_limits: int
    p50_ms: float | None
    p95_ms: float | None


class ModelMetrics(BaseModel):
    model: Model
    calls: int
    input_tokens: int | None
    input_samples: int
    output_tokens: int | None
    output_samples: int


class MonitoringSnapshot(BaseModel):
    retention_seconds: int
    sample_limit: int
    operations: list[OperationMetrics]
    models: list[ModelMetrics]
    traces: list[Trace]
