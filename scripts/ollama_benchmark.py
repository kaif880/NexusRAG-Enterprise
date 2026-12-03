"""Run one isolated Ollama scheduler and sample its Windows process tree."""

import ctypes as ct
from ctypes import wintypes as win
import json
import os
from pathlib import Path
import socket
import subprocess
from threading import Event, Lock, Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

MIB = 1024 * 1024


class MemoryStatus(ct.Structure):
    _fields_ = [("length", win.DWORD), ("load", win.DWORD)] + [
        (name, ct.c_uint64) for name in (
            "total_physical", "available_physical", "total_page", "available_page",
            "total_virtual", "available_virtual", "available_extended",
        )
    ]


class ProcessEntry(ct.Structure):
    _fields_ = [
        ("size", win.DWORD), ("usage", win.DWORD), ("pid", win.DWORD), ("heap", ct.c_size_t),
        ("module", win.DWORD), ("threads", win.DWORD), ("parent", win.DWORD),
        ("priority", win.LONG), ("flags", win.DWORD), ("name", win.WCHAR * 260),
    ]


class ProcessMemory(ct.Structure):
    _fields_ = [("size", win.DWORD), ("faults", win.DWORD)] + [
        (name, ct.c_size_t) for name in (
            "peak_working_set", "working_set", "peak_paged", "paged",
            "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile",
        )
    ]


class WindowsMemory:
    def __init__(self):
        self.kernel = ct.WinDLL("kernel32", use_last_error=True)
        for name, result, arguments in (
            ("GlobalMemoryStatusEx", win.BOOL, [ct.POINTER(MemoryStatus)]),
            ("CreateToolhelp32Snapshot", win.HANDLE, [win.DWORD, win.DWORD]),
            ("Process32FirstW", win.BOOL, [win.HANDLE, ct.POINTER(ProcessEntry)]),
            ("Process32NextW", win.BOOL, [win.HANDLE, ct.POINTER(ProcessEntry)]),
            ("OpenProcess", win.HANDLE, [win.DWORD, win.BOOL, win.DWORD]),
            ("CloseHandle", win.BOOL, [win.HANDLE]),
            ("K32GetProcessMemoryInfo", win.BOOL, [win.HANDLE, ct.POINTER(ProcessMemory), win.DWORD]),
        ):
            function = getattr(self.kernel, name)
            function.restype, function.argtypes = result, arguments

    def available(self):
        status = MemoryStatus(length=ct.sizeof(MemoryStatus))
        if not self.kernel.GlobalMemoryStatusEx(ct.byref(status)):
            raise OSError(ct.get_last_error(), "Could not sample host memory.")
        return status.available_physical

    def tree_working_set(self, root):
        snapshot = self.kernel.CreateToolhelp32Snapshot(2, 0)
        if snapshot == ct.c_void_p(-1).value:
            raise OSError(ct.get_last_error(), "Could not sample the Ollama process tree.")
        entries = []
        try:
            info = ProcessEntry(size=ct.sizeof(ProcessEntry))
            more = self.kernel.Process32FirstW(snapshot, ct.byref(info))
            while more:
                entries.append((info.pid, info.parent))
                more = self.kernel.Process32NextW(snapshot, ct.byref(info))
        finally:
            self.kernel.CloseHandle(snapshot)
        members = {root}
        while True:
            expanded = members | {pid for pid, parent in entries if parent in members}
            if expanded == members:
                break
            members = expanded
        total = 0
        for pid in members:
            process = self.kernel.OpenProcess(0x0410, False, pid)
            if not process:
                continue
            try:
                memory = ProcessMemory(size=ct.sizeof(ProcessMemory))
                if self.kernel.K32GetProcessMemoryInfo(process, ct.byref(memory), memory.size):
                    total += memory.working_set
            finally:
                self.kernel.CloseHandle(process)
        return total


class IsolatedOllama:
    def __init__(self, executable: Path, cache: Path, model: str, development_origin: str):
        if os.name != "nt":
            raise RuntimeError("The process-tree memory pilot currently requires Windows.")
        if not cache.is_dir() or not list(cache.glob(f"manifests/*/library/{model.replace(':', '/')}")):
            raise RuntimeError("The requested model tag is absent from the existing workspace cache.")
        self.memory = WindowsMemory()
        self.http = build_opener(ProxyHandler({}))
        self.executable, self.cache, self.model = executable, cache, model
        if self.get(development_origin + "/api/ps").get("models"):
            raise RuntimeError("The development Ollama already has a resident model.")
        available = self.memory.available()
        if available < 1024 * MIB:
            raise RuntimeError(f"Need 1024 MiB available to benchmark. Found {available // MIB} MiB.")
        self.stop, self.memory_guard = Event(), Event()
        self.process = None
        self.peak_rss = 0
        self.initial_available = available
        self.minimum_available = available
        self.samples = 0
        self.sampling_error = False
        self.trial_lock = Lock()
        self.trial_peak = None
        self.trial_minimum = None

    def get(self, address):
        with self.http.open(address, timeout=3) as response:
            return json.load(response)

    def resident(self):
        return any(row.get("name") == self.model for row in self.get(self.origin + "/api/ps").get("models", []))

    def __enter__(self):
        with socket.socket() as endpoint:
            endpoint.bind(("127.0.0.1", 0))
            port = endpoint.getsockname()[1]
        self.origin = f"http://127.0.0.1:{port}"
        env = os.environ | {"OLLAMA_MODELS": str(self.cache), "OLLAMA_HOST": f"127.0.0.1:{port}",
                            "OLLAMA_NO_CLOUD": "1", "OLLAMA_NUM_PARALLEL": "1",
                            "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_CONTEXT_LENGTH": "1024"}
        self.process = subprocess.Popen([str(self.executable), "serve"], env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        try:
            deadline = monotonic() + 50
            while monotonic() < deadline and self.process.poll() is None:
                try:
                    if self.get(self.origin + "/api/version").get("version"):
                        self.sampler = Thread(target=self._sample, daemon=True)
                        self.sampler.start()
                        return self
                except OSError:
                    sleep(0.25)
            raise RuntimeError("The isolated Ollama server did not become ready.")
        except BaseException:
            self._terminate()
            raise

    def _sample(self):
        low = 0
        while not self.stop.is_set() and self.process.poll() is None:
            try:
                available = self.memory.available()
                rss = self.memory.tree_working_set(self.process.pid)
                self.peak_rss = max(self.peak_rss, rss)
                self.minimum_available = min(self.minimum_available, available)
                self.samples += 1
                with self.trial_lock:
                    if self.trial_peak is not None:
                        self.trial_peak = max(self.trial_peak, rss)
                        self.trial_minimum = min(self.trial_minimum, available)
            except OSError:
                self.sampling_error = True
                self._terminate()
                break
            low = low + 1 if available < 256 * MIB else 0
            if low >= 4:
                self.memory_guard.set()
                self._terminate()
                break
            self.stop.wait(0.5)

    def _terminate(self):
        if self.process and self.process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"], capture_output=True, timeout=10)
            self.process.wait(timeout=10)

    def __exit__(self, _type, _value, _traceback):
        self.stop.set()
        self.sampler.join(timeout=15)
        if self.process.poll() is None:
            request = Request(self.origin + "/api/generate", data=json.dumps(
                {"model": self.model, "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"})
            try:
                with self.http.open(request, timeout=5):
                    pass
            except (OSError, URLError):
                pass
        self._terminate()

    def measurements(self):
        return {"peak_ollama_tree_working_set_mib": round(self.peak_rss / MIB, 1),
                "initial_host_available_mib": round(self.initial_available / MIB, 1),
                "minimum_host_available_mib": round(self.minimum_available / MIB, 1),
                "samples": self.samples, "sample_interval_seconds": 0.5,
                "memory_guard_triggered": self.memory_guard.is_set(), "sampling_failed": self.sampling_error}

    def begin_trial(self):
        with self.trial_lock:
            self.trial_peak = self.memory.tree_working_set(self.process.pid)
            self.trial_minimum = self.memory.available()

    def trial_measurements(self):
        with self.trial_lock:
            result = {"peak_ollama_tree_working_set_mib": round(self.trial_peak / MIB, 1),
                      "minimum_host_available_mib": round(self.trial_minimum / MIB, 1)}
            self.trial_peak = self.trial_minimum = None
        return result
