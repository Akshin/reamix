"""The runtime copy of the bridge in ~/.reamix/bridge, kept in step with the files reamix runs from.

REAPER's startup line needs a path that stays put, while an installed plugin lives in a folder that
changes with every update. So REAPER runs a copy, and every command that talks to the bridge first
brings the copy up to date (docs/DECISIONS.md, 2026-12-03). In a checkout, an edit to bridge/lib.lua
reaches REAPER with the next command, as before.
"""

import hashlib
import json
import re
import sys
from importlib import metadata
from pathlib import Path

from . import client, compat, paths

# The bridge itself goes last: a bridge that restarts mid-copy must find its libraries already new.
FILES = ("json.lua", "lib.lua", "import.lua", "reamix_bridge.lua")
MANIFEST = ".manifest.json"


def version() -> str:
    """reamix's version: pyproject.toml is the only source."""
    try:
        return metadata.version("reamix")
    except metadata.PackageNotFoundError:
        found = re.search(r'^version = "([^"]+)"', (paths.ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
        return found.group(1) if found else "unknown"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest() -> dict:
    """What the runtime copy was made from: {version, files: {name: sha256}}."""
    try:
        return json.loads((paths.BRIDGE.parent / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_atomic(path: Path, data: bytes) -> None:
    """A reader (REAPER loading the bridge) sees either the old file or the new one, never half of it."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    compat.replace(tmp, path)


def sync(reload: bool = True) -> list[str]:
    """Copies the bridge files that differ from the runtime copy; returns their names.

    lib.lua and import.lua need nothing more: the bridge reads them anew on every request. A new
    reamix_bridge.lua only takes effect when the bridge restarts: a running bridge is restarted at once.
    """
    home = paths.BRIDGE.parent
    with client.locked():
        known = manifest()
        wanted = {name: digest(paths.BRIDGE_SRC / name) for name in FILES}
        changed = [name for name in FILES if known.get("files", {}).get(name) != wanted[name] or not (home / name).is_file()]
        if changed or known.get("version") != version():
            home.mkdir(parents=True, exist_ok=True)
            for name in changed:
                write_atomic(home / name, (paths.BRIDGE_SRC / name).read_bytes())
            write_atomic(home / MANIFEST, json.dumps({"version": version(), "files": wanted}, indent=1).encode())

    beat = client.alive()
    if reload and "reamix_bridge.lua" in changed and beat and beat["age"] < client.STALE:
        try:
            client.reload(timeout=10)
        except client.BridgeError as e:
            print(f"warning: the bridge was updated but not restarted ({e}): reamix reload", file=sys.stderr)
    return changed
