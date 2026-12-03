from asyncio import CancelledError
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps
from math import ceil
from threading import Lock
from time import monotonic, perf_counter
from typing import get_args
from uuid import UUID

from nexusrag.errors import ApiError
from nexusrag.schemas.observability import (
    Model, ModelMetrics, MonitoringSnapshot, Operation, OperationMetrics, Outcome, Tool, Trace,
)

RESOURCE_CODES = frozenset({
    "ai_request_busy", "ai_rate_limited", "ai_prompt_budget", "agent_busy", "agent_step_limit",
    "answer_provider_busy", "agent_body_too_large", "answer_body_too_large", "search_body_too_large",
    "mcp_call_limit", "mcp_busy", "mcp_frame_budget", "embedding_busy",
})


def classify(status: int, code: str = "") -> Outcome:
    if code in RESOURCE_CODES or status in {413, 429}:
        return "resource_limited"
    if status in {408, 504}:
        return "timed_out"
    if status == 499:
        return "cancelled"
    if status in {401, 403}:
        return "denied"
    return "succeeded" if status < 400 else "failed"


@dataclass(frozen=True)
class Sample:
    time: float
    trace: Trace
    input_tokens: int | None
    output_tokens: int | None


class Observability:
    def __init__(self, seconds: int, limit: int):
        self.seconds = seconds
        self.samples: deque[Sample] = deque(maxlen=limit)
        self.limit = limit
        self.lock = Lock()

    def _prune(self, now: float):
        while self.samples and self.samples[0].time <= now - self.seconds:
            self.samples.popleft()

    def add(self, trace: Trace, input_tokens=None, output_tokens=None):
        with self.lock:
            now = monotonic()
            self._prune(now)
            self.samples.append(Sample(now, trace, input_tokens, output_tokens))

    def snapshot(self) -> MonitoringSnapshot:
        with self.lock:
            self._prune(monotonic())
            samples = list(self.samples)
        rows = []
        for operation in get_args(Operation):
            entries = [item.trace for item in samples if item.trace.operation == operation]
            durations = sorted(item.duration_ms for item in entries)
            count = len(entries)
            succeeded = sum(item.outcome == "succeeded" for item in entries)
            rows.append(OperationMetrics(
                operation=operation, count=count, succeeded=succeeded, failed=count - succeeded,
                success_rate=succeeded / count if count else None,
                timeouts=sum(item.outcome == "timed_out" for item in entries),
                resource_limits=sum(item.outcome == "resource_limited" for item in entries),
                p50_ms=durations[ceil(count * .50) - 1] if count else None,
                p95_ms=durations[ceil(count * .95) - 1] if count else None,
            ))
        models = []
        for name in get_args(Model):
            entries = [item for item in samples if item.trace.model == name]
            if entries:
                inputs = [item.input_tokens for item in entries if item.input_tokens is not None]
                outputs = [item.output_tokens for item in entries if item.output_tokens is not None]
                models.append(ModelMetrics(model=name, calls=len(entries), input_tokens=sum(inputs) if inputs else None,
                                           input_samples=len(inputs), output_tokens=sum(outputs) if outputs else None,
                                           output_samples=len(outputs)))
        return MonitoringSnapshot(retention_seconds=self.seconds, sample_limit=self.limit, operations=rows,
                                  models=models, traces=[sample.trace for sample in samples[:-51:-1]])


current: ContextVar[tuple[Observability, UUID] | None] = ContextVar("observability", default=None)


def record(operation: Operation, outcome: Outcome, duration_ms: float, *, tool: Tool | None = None,
           model: Model | None = None, input_tokens: int | None = None, output_tokens: int | None = None):
    if (context := current.get()) is not None:
        service, request_id = context
        service.add(Trace(request_id=request_id, operation=operation, outcome=outcome,
                          duration_ms=round(duration_ms, 2), tool=tool, model=model), input_tokens, output_tokens)


@dataclass
class Span:
    input_tokens: int | None = None
    output_tokens: int | None = None


@contextmanager
def measure(operation: Operation, *, model: Model | None = None):
    metrics = Span()
    start = perf_counter()
    outcome: Outcome = "succeeded"
    try:
        yield metrics
    except BaseException as error:
        if isinstance(error, ApiError):
            outcome = classify(error.status, error.code)
        elif isinstance(error, CancelledError):
            outcome = "cancelled"
        else:
            outcome = "failed"
        raise
    finally:
        record(operation, outcome, (perf_counter() - start) * 1000, model=model,
               input_tokens=metrics.input_tokens, output_tokens=metrics.output_tokens)


def measure_retrieval(function):
    @wraps(function)
    def measured(*args, **kwargs):
        with measure("retrieval"):
            return function(*args, **kwargs)
    return measured
