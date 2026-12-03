import json
import logging
import os
import sys
from collections.abc import Callable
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


@dataclass(frozen=True)
class LocalMcpClient:
    binding: LocalBinding = field(repr=False)
    timeout: float = 30
    on_event: Callable[[AgentEvent], None] | None = field(default=None, repr=False)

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
                        discovered = await session.list_tools()
                        if discovered.next_cursor or {tool.name for tool in discovered.tools} != set(TOOL_SCHEMAS):
                            raise ValueError("Unexpected tool catalog.")
                        response = await session.call_tool(name, payload)
                        if not isinstance(response, CallToolResult) or response.structured_content is None:
                            raise ValueError("Missing structured result.")
                        body = response.structured_content
                        if response.is_error:
                            status = body.get("status")
                            if type(status) is not int or status not in _ERRORS:
                                raise ValueError("Unexpected tool error.")
                            failure = ApiError(status, "mcp_tool_failed", _ERRORS[status])
                        else:
                            result = output_model.model_validate(body)
                            if len(result.model_dump_json().encode("utf-8")) > MAX_RESULT_BYTES:
                                raise ValueError("Tool result exceeded its limit.")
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
