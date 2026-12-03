"""Talks to the bridge in REAPER through files in ~/.reamix/.ipc/ (protocol: docs/architecture.md)."""

import fcntl
import json
import os
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import paths


class BridgeError(Exception):
    pass


class BridgeBusy(BridgeError):
    """The bridge took the request but did not answer in time: REAPER may still be running it (a render)."""


BRIDGE_VERSION = 5  # VERSION in bridge/reamix_bridge.lua: the running bridge may be older than the code
STALE = 10.0  # s: a heartbeat older than this is a bridge that stopped (heartbeats come every 2 s)


def lua_string(text) -> str:
    """A Lua string literal."""
    escaped = str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
    return f'"{escaped}"'


def alive(ipc: Path | None = None) -> dict | None:
    """The bridge's last heartbeat, or None if the bridge is not running."""
    try:
        data = json.loads(((ipc or paths.IPC) / "alive.json").read_text(errors="replace"))
    except (OSError, ValueError):
        return None
    data["age"] = time.time() - data.get("time", 0)
    return data


@contextmanager
def locked(ipc: Path | None = None):
    """One reamix process at a time talks to the bridge and touches its files; the others wait."""
    ipc = ipc or paths.IPC
    ipc.mkdir(parents=True, exist_ok=True)
    with open(ipc / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def request(
    code: str,
    *,
    undo: str | None = None,
    project: Path | None = None,
    snap: Path | None = None,
    timeout: float = 15.0,
    reload: bool = False,
    ipc: Path | None = None,
    sync: bool = True,
) -> dict:
    """Runs Lua code in REAPER and returns the bridge's whole response.

    undo — edit description: the code runs as one undo block and is rolled back on error.
    project — folder the active project must be in (otherwise the bridge refuses).
    snap — folder where the bridge puts state snapshots taken before and after the edit.
    reload — the bridge runs its own file anew instead of the code (bridge version 4 and newer).
    ipc — another bridge's exchange folder (an old install's bridge, while setup moves it over).
    sync — first bring the bridge files in ~/.reamix up to date (runtime.sync).
    """
    if sync and ipc is None:
        from . import runtime

        try:
            runtime.sync()
        except OSError as e:
            raise BridgeError(f"cannot update the bridge files in {paths.BRIDGE.parent}: {e}") from e
    ipc = ipc or paths.IPC
    if alive(ipc) is None:
        raise BridgeError("bridge is not running: open REAPER (the bridge starts by itself) or run reamix_bridge.lua in it")
    req, resp = ipc / "request.lua", ipc / "response.json"
    rid = uuid.uuid4().hex[:12]
    headers = [f"--@id {rid}"] + (["--@reload"] if reload else [])
    for name, value in (("undo", undo), ("project", project), ("snap", snap)):
        if value is not None:
            headers.append(f"--@{name} {str(value).replace(chr(10), ' ')}")

    with locked(ipc):
        resp.unlink(missing_ok=True)
        tmp = req.with_suffix(".tmp")
        tmp.write_text("\n".join(headers) + "\n" + code)
        os.replace(tmp, req)

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data = json.loads(resp.read_text(errors="replace"))
            except (OSError, ValueError):
                time.sleep(0.01)
                continue
            resp.unlink(missing_ok=True)
            if data.get("id") == rid:
                return data

        # A request the bridge never picked up must not stay: the next bridge start
        # would run it when nobody needs the edit any more.
        try:
            req.unlink()
            picked_up = False
        except FileNotFoundError:
            picked_up = True

    if picked_up:
        raise BridgeBusy(
            f"the bridge took the request but did not answer within {timeout:g} s — REAPER is busy "
            "(rendering, an open dialog); the result is unknown, check the state"
        )
    beat = alive(ipc)
    ago = f"last heartbeat {beat['age']:.0f} s ago" if beat else "no heartbeat"
    raise BridgeError(f"bridge is not responding ({ago}) — REAPER is busy or closed")


def warn(data: dict) -> None:
    """Prints what the bridge had to say besides the result."""
    for text in data.get("warnings", []):
        print(f"warning: {text}", file=sys.stderr)


def call(code: str, **kwargs):
    """Like request, but returns only the result and raises the bridge's error."""
    data = request(code, **kwargs)
    warn(data)
    if not data.get("ok"):
        note = " (edit rolled back)" if data.get("rolled_back") else ""
        raise BridgeError(str(data.get("error")) + note)
    return data.get("result")


def reload(timeout: float = 15.0) -> None:
    """Restarts the bridge from its file: the new instance displaces the old one."""
    beat = alive()
    if beat is None:
        raise BridgeError("bridge is not running: open REAPER (the bridge starts by itself)")
    if beat.get("version", 1) >= 4:
        call("return true", reload=True, sync=False, timeout=timeout)
    else:
        # Bridges before version 4 don't know --@reload: they run the file as an ordinary request.
        call(f"dofile({lua_string(paths.BRIDGE)})", sync=False, timeout=timeout)
