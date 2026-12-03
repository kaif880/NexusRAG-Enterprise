import logging
from dataclasses import dataclass
from time import perf_counter
from typing import NotRequired, TypedDict

import anyio
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context

from nexusrag.errors import ApiError
from nexusrag.schemas.agents import AgentAction, AgentEvent, AgentRequest, AgentResponse, AgentResult
from nexusrag.services.agent_tools import AgentTools

MAX_STEPS = 2
logger = logging.getLogger("nexusrag")


class AgentState(TypedDict):
    request: AgentRequest
    steps: int
    result: NotRequired[AgentResult]
    tool_event: NotRequired[AgentEvent]


@dataclass(frozen=True)
class RunContext:
    tools: AgentTools


def step(state: AgentState) -> int:
    if state["steps"] >= MAX_STEPS:
        raise ApiError(503, "agent_step_limit", "The agent reached its step limit.")
    return state["steps"] + 1


def log_event(event: str, context: RunContext, action: AgentAction, outcome: str, started: float) -> None:
    logger.info(event, extra={"request_fields": {
        "request_id": str(context.tools.request_id), "action": action, "outcome": outcome,
        "duration_ms": round((perf_counter() - started) * 1000, 2),
    }})


def route(state: AgentState) -> dict[str, int]:
    return {"steps": step(state)}


def choice(state: AgentState) -> AgentAction:
    return state["request"].action


async def execute(state: AgentState, runtime: Runtime[RunContext]) -> dict:
    count = step(state)
    context = runtime.context
    action = choice(state)
    start = perf_counter()
    outcome = "failed"
    try:
        result = await context.tools.run(action, state["request"])
        outcome = "succeeded"
        event = AgentEvent(source="graph", tool=action, outcome=outcome,
                           duration_ms=round((perf_counter() - start) * 1000, 2))
        return {"steps": count, "result": result, "tool_event": event}
    except anyio.get_cancelled_exc_class():
        outcome = "cancelled"
        raise
    except ApiError as error:
        if error.status in {401, 403, 404}:
            outcome = "denied"
        elif error.status == 504:
            outcome = "timed_out"
        raise
    finally:
        log_event("agent_tool_execution", context, action, outcome, start)


builder = StateGraph(AgentState, context_schema=RunContext)
builder.add_node("route", route)
builder.add_node("retrieve", execute)
builder.add_node("answer", execute)
builder.add_node("investigate", execute)
builder.add_edge(START, "route")
builder.add_conditional_edges("route", choice, {"retrieve": "retrieve", "answer": "answer", "investigate": "investigate"})
builder.add_edge("retrieve", END)
builder.add_edge("answer", END)
builder.add_edge("investigate", END)
graph = builder.compile()


async def run_agent(
    body: AgentRequest, tools: AgentTools, timeout: float, *, mcp_events: list[AgentEvent] | None = None,
) -> AgentResponse:
    context = RunContext(tools)
    start = perf_counter()
    outcome = "failed"
    log_event("agent_execution_started", context, body.action, "started", start)
    try:
        with tracing_context(enabled=False), anyio.fail_after(timeout):
            result = await graph.ainvoke({"request": body, "steps": 0},
                                         config={"recursion_limit": MAX_STEPS + 1, "callbacks": []}, context=context)
        if ("result" not in result or "tool_event" not in result or result["steps"] != MAX_STEPS
                or result["result"].action != body.action):
            raise ApiError(500, "agent_execution_failed", "The agent could not complete the request.")
        outcome = "succeeded"
        return AgentResponse(request_id=tools.request_id, steps=result["steps"],
                             result=result["result"], events=[*(mcp_events or []), result["tool_event"]],
                             latency_ms=round((perf_counter() - start) * 1000, 2))
    except TimeoutError:
        outcome = "timed_out"
        raise ApiError(504, "agent_timeout", "The agent reached its execution deadline.") from None
    except GraphRecursionError:
        raise ApiError(503, "agent_step_limit", "The agent reached its step limit.") from None
    except anyio.get_cancelled_exc_class():
        outcome = "cancelled"
        raise
    except ApiError as error:
        if error.status in {401, 403, 404}:
            outcome = "denied"
        elif error.status == 504:
            outcome = "timed_out"
        raise
    except Exception:
        raise ApiError(500, "agent_execution_failed", "The agent could not complete the request.") from None
    finally:
        log_event("agent_execution_finished", context, body.action, outcome, start)
