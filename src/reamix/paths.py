"""Where things live: the reamix repository, the REAPER folder, user data, reamix's folder inside a song folder."""

import os
from pathlib import Path

# src/reamix/paths.py → repository root
ROOT = Path(os.environ.get("REAMIX_HOME") or Path(__file__).resolve().parents[2])

IPC = ROOT / ".ipc"
BRIDGE = ROOT / "bridge" / "reamix_bridge.lua"
TEMPLATES = ROOT / "templates"
SKILL = ROOT / "skills" / "reamix"
SKILL_ABLETON = ROOT / "skills" / "ableton-to-reaper"
LAUNCHER = ROOT / "bin" / "reamix"

# Per-user data lives outside the repository: everyone has their own plugins and tastes.
USER = Path(os.environ.get("REAMIX_DATA") or Path.home() / ".reamix")
CATALOG = USER / "plugins.tsv"
DEFAULTS = USER / "defaults"
PREFERENCES = USER / "preferences.md"

REAPER = Path(os.environ.get("REAPER_RESOURCE_PATH") or Path.home() / "Library/Application Support/REAPER")
STARTUP = REAPER / "Scripts" / "__startup.lua"
SKILL_LINK = Path.home() / ".claude" / "skills" / "reamix"
SKILL_ABLETON_LINK = Path.home() / ".claude" / "skills" / "ableton-to-reaper"
# Folders on PATH where the command link can go, in order of preference.
BIN_DIRS = [Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]

# reamix's folder inside the song folder: snapshots, renders, analysis reports.
TRACK_DATA = ".reamix"
