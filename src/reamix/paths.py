"""Where things live: reamix's own files, the runtime home, the REAPER folder, user data, reamix's folder inside a song folder."""

import os
from pathlib import Path

# src/reamix/paths.py → the folder reamix runs from: a git checkout, or the plugin folder Claude Code installed.
ROOT = Path(os.environ.get("REAMIX_HOME") or Path(__file__).resolve().parents[2])


def installed_plugin(root: Path) -> bool:
    """Claude Code keeps installed plugins in <config>/plugins/cache/… and catalogs in …/plugins/marketplaces/…"""
    parts = root.parts
    return any(a == "plugins" and b in ("cache", "marketplaces") for a, b in zip(parts, parts[1:]))


# A git checkout (the developer's clone, or an install from before the plugin) keeps its own skill and
# command links. An installed plugin never counts as one, even if .git was copied along with it.
IS_CHECKOUT = (ROOT / ".git").exists() and not installed_plugin(ROOT)

BRIDGE_SRC = ROOT / "bridge"
SKILLS = ROOT / "skills"
TEMPLATES = ROOT / "templates"
LAUNCHER = ROOT / "bin" / "reamix"

# Per-user home outside the plugin folder, which changes with every plugin update. User data:
# everyone has their own plugins and tastes. Runtime: REAPER's startup line needs a path that stays put.
USER = Path(os.environ.get("REAMIX_DATA") or Path.home() / ".reamix")
CATALOG = USER / "plugins.tsv"
DEFAULTS = USER / "defaults"
PREFERENCES = USER / "preferences.md"
# The bridge REAPER runs: a copy of BRIDGE_SRC (runtime.sync). It finds .ipc next to its own folder.
BRIDGE = USER / "bridge" / "reamix_bridge.lua"
IPC = USER / ".ipc"
# Python environment of the installed plugin, shared by all its versions (bin/reamix sets it).
VENV = Path(os.environ.get("REAMIX_VENV") or USER / "venv")

REAPER = Path(os.environ.get("REAPER_RESOURCE_PATH") or Path.home() / "Library/Application Support/REAPER")
STARTUP = REAPER / "Scripts" / "__startup.lua"
# Skills of a checkout are linked here; an installed plugin brings its own.
CLAUDE_SKILLS = Path.home() / ".claude" / "skills"
# Claude Code's user settings: reamix permissions --apply adds its read-only commands to permissions.allow.
CLAUDE_SETTINGS = Path.home() / ".claude" / "settings.json"
# Folders on PATH where the command link can go, in order of preference.
BIN_DIRS = [Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]

# reamix's folder inside the song folder: snapshots, renders, analysis reports.
TRACK_DATA = ".reamix"
