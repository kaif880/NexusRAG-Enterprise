import asyncio
import json
import logging
import os
import sys
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from threading import BoundedSemaphore
from time import perf_counter

import anyio
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import CallToolResult

from nexusrag.errors import ApiError
from nexusrag.schemas.agents import AgentEvent
from nexusrag.schemas.mcp import BINDING_ENV, MAX_RESULT_BYTES, TOOL_SCHEMAS, LocalBinding

logger = logging.getLogger("nexusrag")
_SLOTS = BoundedSemaphore(1)
_ERRORS = {401: "Authentication required.", 403: "You do not have permission to read documents.",
           404: "The requested document resource was not found.", 422: "The tool arguments were invalid.",
           503: "The local tool is unavailable.", 504: "The local tool timed out."}


def validate_catalog(catalog) -> None:
    names = {tool.name for tool in catalog.tools}
    if catalog.next_cursor is not None or names != TOOL_SCHEMAS.keys() or len(catalog.tools) != len(names):
        raise ValueError("Unexpected tool catalog.")
    for tool in catalog.tools:
        inputs, outputs = TOOL_SCHEMAS[tool.name]
        if (
            tool.input_schema != inputs.model_json_schema() or tool.output_schema != outputs.model_json_schema()
            or tool.annotations is None or tool.annotations.read_only_hint is not True
            or tool.annotations.open_world_hint is not False
        ):
            raise ValueError("Unexpected tool schema.")


@dataclass(frozen=True)
class LocalMcpClient:
    binding: LocalBinding = field(repr=False)
    timeout: float = 30
    on_event: Callable[[AgentEvent], None] | None = field(default=None, repr=False)
    _pending: dict[asyncio.Task, anyio.CancelScope] = field(default_factory=dict, init=False, repr=False, compare=False)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        # The HTTP request owns shutdown even if LangGraph stops waiting for its node.
        with anyio.CancelScope(shield=True):
            pending = list(self._pending.items())
            for _, scope in pending:
                scope.cancel()
            for task, _ in pending:
                with suppress(asyncio.CancelledError, ApiError):
                    await asyncio.shield(task)

    def _finished(self, task: asyncio.Task) -> None:
        self._pending.pop(task)
        if not task.cancelled():
            task.exception()  # Observe errors even if the graph already stopped waiting.

    def parameters(self) -> StdioServerParameters:
        binding = self.binding.model_dump(mode="json")
        binding["database_url"] = self.binding.database_url.get_secret_value()
        return StdioServerParameters(
            command=sys.executable, args=["-E", "-s", "-B", "-m", "nexusrag.mcp_server"],
            cwd=Path(__file__).resolve().parents[1],
            env={BINDING_ENV: json.dumps(binding)},
        )

    async def call(self, name: str, arguments):
        if name not in TOOL_SCHEMAS:
            raise ApiError(422, "mcp_tool_not_allowed", "Choose an allowed tool.")
        input_model, output_model = TOOL_SCHEMAS[name]
        try:
            payload = input_model.model_validate(arguments).model_dump(mode="json")
        except ValueError:
            raise ApiError(422, "invalid_mcp_arguments", _ERRORS[422]) from None
        # LangGraph cancels nodes with asyncio.Task.cancel(). Keep the SDK transport
        # in its own task so the worker's AnyIO shutdown can finish without native cancellation.
        stop = anyio.CancelScope()

        async def dispatch():
            with stop:
                return await self._exchange(name, payload, output_model)

        task = asyncio.create_task(dispatch())
        self._pending[task] = stop
        task.add_done_callback(self._finished)
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            stop.cancel()
            with anyio.CancelScope(shield=True), suppress(asyncio.CancelledError, ApiError):
                await asyncio.shield(task)
            raise

    async def _exchange(self, name, payload, output_model):
        if not _SLOTS.acquire(blocking=False):
            raise ApiError(503, "mcp_busy", "The local tool worker is busy.")
        start, outcome = perf_counter(), "failed"
        try:
            failure = None
            result = None
            with anyio.fail_after(self.timeout):
                with open(os.devnull, "w", encoding="utf-8") as stderr:
                    async with stdio_client(self.parameters(), errlog=stderr) as streams, ClientSession(*streams) as session:
                        await session.initialize()
                        validate_catalog(await session.list_tools())
                        response = await session.call_tool(name, payload)
                        if (
                            not isinstance(response, CallToolResult) or response.structured_content is None
                            or response.content or response.meta is not None
                        ):
                            raise ValueError("Unexpected tool result.")
                        body = response.structured_content
                        if len(json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                               .encode("utf-8")) > MAX_RESULT_BYTES:
                            raise ValueError("Tool result exceeded its limit.")
                        if response.is_error:
                            status = body.get("status")
                            if body.keys() != {"status"} or type(status) is not int or status not in _ERRORS:
                                raise ValueError("Unexpected tool error.")
                            failure = ApiError(status, "mcp_tool_failed", _ERRORS[status])
                        else:
                            result = output_model.model_validate(body)
            if failure is not None:
                raise failure
            if result is None:
                raise ValueError("Missing tool result.")
            outcome = "succeeded"
            return result
        except TimeoutError:
            outcome = "timed_out"
            raise ApiError(504, "mcp_timeout", _ERRORS[504]) from None
        except anyio.get_cancelled_exc_class():
            outcome = "cancelled"
            raise
        except ApiError as error:
            outcome = "denied" if error.status in {401, 403, 404} else "failed"
            raise
        except Exception:
            raise ApiError(503, "mcp_unavailable", _ERRORS[503]) from None
        finally:
            _SLOTS.release()
            duration = round((perf_counter() - start) * 1000, 2)
            if self.on_event is not None:
                self.on_event(AgentEvent(source="mcp", tool=name, outcome=outcome, duration_ms=duration))
            logger.info("mcp_tool_execution", extra={"request_fields": {
                "request_id": str(self.binding.request_id), "tool": name, "outcome": outcome,
                "duration_ms": duration,
            }})
