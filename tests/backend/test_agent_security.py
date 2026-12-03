import ctypes
import json
import logging
import os
import sys
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from threading import Event
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

import anyio
import pytest
from mcp.client.stdio import StdioServerParameters
from pydantic import SecretStr

from nexusrag.api.execution import while_connected
from nexusrag.config.logging import configure_logging
from nexusrag.config.settings import WORKSPACE
from nexusrag.errors import ApiError
from nexusrag.mcp_client import LocalMcpClient
from nexusrag.schemas.agents import AgentRequest
from nexusrag.schemas.mcp import HealthArguments, LocalBinding
from nexusrag.security.permissions import RoleCode
from nexusrag.services.agent_tools import AgentTools
from nexusrag.services.agents import run_agent


@pytest.fixture
def worker_factory(tmp_path):
    configure_logging("INFO")
    binding = LocalBinding(database_url=SecretStr("unused"), user_id=uuid4(), family_id=uuid4(),
                           request_id=uuid4(), embeddings_enabled=False)
    worker_path = Path(__file__).with_name("agent_evaluation_worker.py")

    def start(mode, on_event=None):
        pid_file = tmp_path / f"{mode}.pid"

        class TestWorker(LocalMcpClient):
            def parameters(self):
                return StdioServerParameters(
                    command=sys.executable, cwd=WORKSPACE / "backend",
                    args=["-E", "-s", "-B", "-c", "import runpy, sys; runpy.run_path(sys.argv.pop(1), run_name='__main__')",
                          str(worker_path), mode, str(pid_file)],
                )

        return TestWorker(binding, on_event=on_event), pid_file

    return start


def assert_exited(pid_file):
    pid = int(pid_file.read_text(encoding="ascii"))
    if os.name != "nt":
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        assert ctypes.get_last_error() == 87  # Process already reaped
        return
    try:
        assert kernel.WaitForSingleObject(handle, 0) == 0
    finally:
        kernel.CloseHandle(handle)


@pytest.mark.parametrize("mode", ["schema", "content", "oversize", "invalid-frame", "unterminated", "peer-request"])
def test_malformed_peer_fails_closed_and_reaps_worker(mode, worker_factory, caplog):
    events = []
    worker, pid = worker_factory(mode, events.append)
    caplog.set_level(logging.DEBUG, logger="mcp.client.stdio")
    with pytest.raises(ApiError) as error:
        anyio.run(worker.call, "service_health", HealthArguments())
    frame_violation = mode in {"invalid-frame", "unterminated", "peer-request"}
    assert error.value.code == ("mcp_frame_rejected" if frame_violation else "mcp_unavailable")
    assert "synthetic-private-frame-marker" not in error.value.message + caplog.text
    assert events[0].outcome == ("rejected" if frame_violation else "failed")
    assert_exited(pid)
    print(json.dumps({mode: events[0].duration_ms}))


def test_worker_allowlist_saturation_disconnect_and_recovery(worker_factory):
    events = []
    disconnected_at = []
    worker, pid = worker_factory("stall", events.append)
    healthy, healthy_pid = worker_factory("ready", events.append)

    async def exercise():
        class Disconnected:
            async def is_disconnected(self):
                with anyio.fail_after(15):
                    while not Path(str(pid) + ".called").exists():
                        await anyio.sleep(0.05)
                with pytest.raises(ApiError) as busy:
                    await healthy.call("service_health", HealthArguments())
                assert busy.value.code == "mcp_busy" and not healthy_pid.exists()
                disconnected_at.append(perf_counter())
                return True

        async def tool(action, body):
            await worker.call("service_health", HealthArguments())

        with pytest.raises(ApiError) as invalid:
            await healthy.call("launch_command", {})
        assert invalid.value.code == "mcp_tool_not_allowed" and not healthy_pid.exists()
        with pytest.raises(ApiError) as disconnected:
            async with worker:
                await while_connected(
                    Disconnected(), lambda: run_agent(
                        AgentRequest(query="Synthetic disconnect."), SimpleNamespace(request_id=uuid4(), run=tool), 20,
                    ), ApiError(499, "agent_cancelled", "Cancelled."),
                )
        assert disconnected.value.status == 499
        assert_exited(pid)
        assert perf_counter() - disconnected_at[0] < 8
        assert (await healthy.call("service_health", HealthArguments())).status == "ready"
        assert_exited(healthy_pid)

    anyio.run(exercise)
    assert [event.outcome for event in events] == ["cancelled", "succeeded"]
    print(json.dumps({event.outcome: event.duration_ms for event in events}))


def test_timed_out_worker_is_reaped(worker_factory):
    events = []
    worker, pid = worker_factory("stall", events.append)
    with pytest.raises(ApiError) as timeout:
        anyio.run(replace(worker, timeout=8).call, "service_health", HealthArguments())
    assert timeout.value.code == "mcp_timeout" and Path(str(pid) + ".called").exists()
    assert_exited(pid)
    assert events[0].outcome == "timed_out"
    print(json.dumps({"timed_out": events[0].duration_ms}))


def test_database_admission_rejects_fifth_reader_and_recovers():
    db = SimpleNamespace(execute=lambda statement: None, expire_all=lambda: None)
    actor = SimpleNamespace(roles=[SimpleNamespace(code=RoleCode.IT_ENGINEER)])
    tools = AgentTools(SimpleNamespace(sessions=lambda: nullcontext(db)), lambda session: actor, uuid4(),
                       model=None, provider=None, embeddings_enabled=False)

    async def exercise():
        ready = [anyio.Event() for _ in range(4)]
        release = Event()

        async def occupy(started):
            def block(session, user):
                anyio.from_thread.run_sync(started.set)
                assert release.wait(5)

            await tools.read(block)

        async with anyio.create_task_group() as group:
            try:
                for started in ready:
                    group.start_soon(occupy, started)
                with anyio.fail_after(4):
                    for started in ready:
                        await started.wait()
                with pytest.raises(ApiError) as busy:
                    await tools.read(lambda session, user: None)
                assert busy.value.code == "agent_busy"
            finally:
                release.set()
        assert await tools.read(lambda session, user: user) is actor

    anyio.run(exercise)
