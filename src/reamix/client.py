"""Talks to the bridge in REAPER through files in ~/.reamix/.ipc/ (protocol: docs/architecture.md)."""

import json
import sys
import time
import uuid
from pathlib import Path

from . import compat, paths


class BridgeError(Exception):
    pass


class BridgeBusy(BridgeError):
    """The bridge took the request but did not answer in time: REAPER may still be running it (a render)."""


BRIDGE_VERSION = 7  # VERSION in bridge/reamix_bridge.lua: the running bridge may be older than the code
STALE = 10.0  # s: a heartbeat older than this is a bridge that stopped (heartbeats come every 2 s)
# Windows cannot rename over an existing file: the bridge removes its old heartbeat first. A heartbeat
# missing for less than this is one being replaced, not a stopped bridge.
REPLACE_GAP = 0.3  # s


def lua_string(text) -> str:
    """A Lua string literal."""
    escaped = str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
    return f'"{escaped}"'


def alive(ipc: Path | None = None) -> dict | None:
    """The bridge's last heartbeat, or None if the bridge is not running."""
    path = (ipc or paths.IPC) / "alive.json"
    deadline = time.monotonic() + (REPLACE_GAP if compat.WINDOWS else 0)
    while True:
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            break
        except (OSError, ValueError):
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.02)
    data["age"] = time.time() - data.get("time", 0)
    return data


def locked(ipc: Path | None = None):
    """One reamix process at a time talks to the bridge and touches its files; the others wait."""
    ipc = ipc or paths.IPC
    ipc.mkdir(parents=True, exist_ok=True)
    return compat.locked(ipc / "lock")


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
            headers.append(f"--@{name} " + str(value).replace("\r", " ").replace("\n", " "))

    with locked(ipc):
        compat.discard(resp)
        tmp = req.with_suffix(".tmp")
        # UTF-8 with bare \n on every system: the bridge reads headers up to \n.
        tmp.write_text("\n".join(headers) + "\n" + code, encoding="utf-8", newline="\n")
        compat.replace(tmp, req)

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data = json.loads(resp.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                # Not there yet, or (Windows) being replaced by the bridge this very moment.
                time.sleep(0.01)
                continue
            compat.discard(resp)
            if data.get("id") == rid:
                return data

        # A request the bridge never picked up must not stay: the next bridge start
        # would run it when nobody needs the edit any more.
        try:
            req.unlink()
            picked_up = False
        except FileNotFoundError:
            picked_up = True
        except PermissionError:
            if not compat.WINDOWS:
                raise
            picked_up = True  # the bridge holds it open: it is reading it right now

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
