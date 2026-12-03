"""Talks to the bridge in REAPER through files in .ipc/ (protocol: docs/architecture.md)."""

import fcntl
import json
import os
import sys
import time
import uuid
from pathlib import Path

from . import paths


class BridgeError(Exception):
    pass


BRIDGE_VERSION = 3  # VERSION in bridge/reamix_bridge.lua: the running bridge may be older than the code


def alive() -> dict | None:
    """The bridge's last heartbeat, or None if the bridge is not running."""
    try:
        data = json.loads((paths.IPC / "alive.json").read_text(errors="replace"))
    except (OSError, ValueError):
        return None
    data["age"] = time.time() - data.get("time", 0)
    return data


def request(
    code: str,
    *,
    undo: str | None = None,
    project: Path | None = None,
    snap: Path | None = None,
    timeout: float = 15.0,
) -> dict:
    """Runs Lua code in REAPER and returns the bridge's whole response.

    undo — edit description: the code runs as one undo block and is rolled back on error.
    project — folder the active project must be in (otherwise the bridge refuses).
    snap — folder where the bridge puts state snapshots taken before and after the edit.
    """
    if alive() is None:
        raise BridgeError("bridge is not running: open REAPER (the bridge starts by itself) or run reamix_bridge.lua in it")
    req, resp = paths.IPC / "request.lua", paths.IPC / "response.json"
    rid = uuid.uuid4().hex[:12]
    headers = [f"--@id {rid}"]
    for name, value in (("undo", undo), ("project", project), ("snap", snap)):
        if value is not None:
            headers.append(f"--@{name} {str(value).replace(chr(10), ' ')}")

    with open(paths.IPC / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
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
        raise BridgeError(
            f"the bridge took the request but did not answer within {timeout:g} s — REAPER is busy "
            "(rendering, an open dialog); the result is unknown, check the state"
        )
    beat = alive()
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
