"""Bounded stdio plumbing for the fixed local MCP peer."""

import os
import sys
from contextlib import asynccontextmanager, contextmanager, suppress

import anyio
from mcp.client.stdio import StdioServerParameters
from mcp.os.posix.utilities import terminate_posix_process_tree
from mcp.os.win32.utilities import (
    close_process_job, create_windows_process, rebind_std_handle_to_fd, terminate_windows_process_tree,
)
from mcp.shared.message import SessionMessage
from mcp.types import JSONRPCError, JSONRPCResponse, jsonrpc_message_adapter

READ_SIZE = 4096
FRAME_LIMIT = 64 * 1024
SESSION_LIMIT = 8 * FRAME_LIMIT


class RejectedFrame(ValueError):
    pass


class Frames:
    def __init__(self, limit: int):
        self.limit = limit
        self.total = 0
        self.pending = bytearray()

    def feed(self, chunk: bytes):
        self.total += len(chunk)
        if self.total > SESSION_LIMIT:
            raise RejectedFrame("MCP byte budget exceeded.")
        for index, part in enumerate(chunk.split(b"\n")):
            if index:
                yield bytes(self.pending)
                self.pending.clear()
            if len(self.pending) + len(part) > self.limit:
                raise RejectedFrame("MCP frame budget exceeded.")
            self.pending.extend(part)


@contextmanager
def bounded_worker_stdin(frame_limit: int):
    # Retain a non-inheritable pipe and keep stdin diverted for handlers and descendants.
    with os.fdopen(os.dup(0), "rb", buffering=0) as pipe, open(os.devnull, "rb") as empty:
        os.dup2(empty.fileno(), 0)
        rebind_std_handle_to_fd(0)

        async def lines():
            frames = Frames(frame_limit)
            while data := await anyio.to_thread.run_sync(pipe.read, READ_SIZE, abandon_on_cancel=True):
                for frame in frames.feed(data):
                    yield frame.decode("utf-8")
            if frames.pending:
                raise RejectedFrame("Incomplete MCP frame.")

        yield lines()


@asynccontextmanager
async def bounded_stdio_client(server: StdioServerParameters, stderr, *, frame_limit: int):
    # The fixed absolute Python executable needs only OS startup and temporary directory variables.
    allowed = {"SYSTEMROOT", "WINDIR", "TMP", "TEMP", "TMPDIR", "LANG", "LC_ALL"}
    environment = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    environment.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    environment.update(server.env or {})
    incoming, read = anyio.create_memory_object_stream[SessionMessage | Exception](0)
    write, outgoing = anyio.create_memory_object_stream[SessionMessage](0)

    with anyio.CancelScope(shield=True):
        if sys.platform == "win32":
            process = await create_windows_process(server.command, server.args, environment, stderr, server.cwd)
        else:
            process = await anyio.open_process(
                [server.command, *server.args], env=environment, cwd=server.cwd, stderr=stderr, start_new_session=True,
            )

    async def receive():
        frames = Frames(frame_limit)
        async with incoming:
            try:
                while True:
                    data = await process.stdout.receive(READ_SIZE)
                    if not data:
                        break
                    for frame in frames.feed(data):
                        try:
                            message = jsonrpc_message_adapter.validate_json(frame)
                        except ValueError:
                            raise RejectedFrame("Invalid MCP frame.") from None
                        if not isinstance(message, (JSONRPCResponse, JSONRPCError)):
                            raise RejectedFrame("Unexpected MCP peer message.")
                        await incoming.send(SessionMessage(message))
            except (anyio.EndOfStream, anyio.ClosedResourceError, anyio.BrokenResourceError):
                pass
            if frames.pending:
                raise RejectedFrame("Incomplete MCP frame.")

    async def send():
        async with outgoing:
            with suppress(anyio.ClosedResourceError, anyio.BrokenResourceError, OSError):
                async for item in outgoing:
                    data = item.message.model_dump_json(by_alias=True, exclude_unset=True).encode("utf-8")
                    if len(data) > frame_limit:
                        raise RejectedFrame("MCP outbound frame budget exceeded.")
                    await process.stdin.send(data + b"\n")

    async def shutdown():
        with anyio.CancelScope(shield=True):
            with anyio.move_on_after(1), suppress(OSError, anyio.ClosedResourceError, anyio.BrokenResourceError):
                await process.stdin.aclose()
                while process.returncode is None:
                    await anyio.sleep(0.025)
            if sys.platform == "win32":
                if process.returncode is None:
                    await terminate_windows_process_tree(process)
                close_process_job(process)
            else:
                await terminate_posix_process_tree(process, timeout_seconds=1)
            for stream in (process.stdout, read, write):
                with anyio.move_on_after(1), suppress(OSError, anyio.ClosedResourceError):
                    await stream.aclose()
            with anyio.move_on_after(1):
                await process.wait()

    async with anyio.create_task_group() as group:
        group.start_soon(receive)
        group.start_soon(send)
        try:
            yield read, write
        finally:
            group.cancel_scope.cancel()
            await shutdown()


def frame_rejected(error: BaseException) -> bool:
    if isinstance(error, BaseExceptionGroup):
        return any(frame_rejected(item) for item in error.exceptions)
    return isinstance(error, RejectedFrame)
