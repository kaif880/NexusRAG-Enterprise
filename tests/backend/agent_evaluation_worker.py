"""Synthetic MCP peer for transport and process cleanup tests."""

import os
import sys
from pathlib import Path
from threading import Timer

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from nexusrag.schemas.mcp import TOOL_SCHEMAS

mode, pid_file = sys.argv[1:]
marker = "synthetic-private-frame-marker"


async def list_tools(ctx, params):
    tools = [
        types.Tool(name=name, input_schema=inputs.model_json_schema(), output_schema=outputs.model_json_schema(),
                   annotations=types.ToolAnnotations(read_only_hint=True, open_world_hint=False))
        for name, (inputs, outputs) in TOOL_SCHEMAS.items()
    ]
    if mode == "schema":
        tools[0].input_schema = {"type": "object"}
    return types.ListToolsResult(tools=tools)


async def call_tool(ctx, params):
    if mode == "stall":
        # Bound the fixture even if transport shutdown regresses.
        watchdog = Timer(20, os._exit, args=(3,))
        watchdog.daemon = True
        watchdog.start()
        Path(pid_file + ".called").touch()
        await anyio.sleep_forever()
    body = {"status": "ready"}
    if mode == "oversize":
        body = {"status": 404, "details": marker * 1600}
        return types.CallToolResult(content=[], is_error=True, structured_content=body)
    if mode == "content":
        return types.CallToolResult(content=[types.TextContent(type="text", text=marker)], structured_content=body)
    return types.CallToolResult(content=[], structured_content=body)


async def main():
    Path(pid_file).write_text(str(os.getpid()), encoding="ascii")
    if mode == "unterminated":
        sys.stdout.write(" " * (70 * 1024))
        sys.stdout.flush()
        await anyio.sleep_forever()
    if mode == "peer-request":
        print('{"jsonrpc":"2.0","id":99,"method":"roots/list"}', flush=True)
        await anyio.sleep_forever()
    if mode == "invalid-frame":
        print(marker, flush=True)
        return
    server = Server("synthetic-evaluation", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    anyio.run(main)
