"""Defense in depth for Python APIs used by the private worker."""

import os
import sys
import sysconfig
from pathlib import Path

_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_DENIED = {
    "socket.bind", "socket.connect", "socket.sendto", "socket.getaddrinfo", "socket.getnameinfo",
    "socket.gethostbyname", "socket.gethostbyaddr",
    "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile",
    "os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.link", "os.symlink", "os.chmod", "os.truncate",
}


def access_policy(model_directory: Path):
    paths = sysconfig.get_paths()
    roots = tuple(Path(path).resolve() for path in (
        paths["stdlib"], paths["platstdlib"], paths["purelib"], paths["platlib"],
        Path(__file__).parents[1], model_directory,
    ))

    def check(event, args):
        if event in _DENIED:
            raise PermissionError("The MCP worker operation is restricted.")
        if event == "open":
            path, _, flags = args
            # The SDK wraps already-open stdio handles as files.
            if isinstance(path, int):
                return
            if flags & _WRITE_FLAGS:
                raise PermissionError("The MCP worker has read-only file access.")
            if os.fsdecode(path).casefold() == os.devnull.casefold():
                return
            resolved = Path(os.fsdecode(path)).resolve()
            if not any(resolved.is_relative_to(root) for root in roots):
                raise PermissionError("The MCP worker file is outside its runtime and model paths.")

    return check


def restrict_python_access(model_directory: Path) -> None:
    sys.addaudithook(access_policy(model_directory))
