"""Where things live: reamix's own files, the runtime home, the REAPER folder, user data, reamix's folder inside a song folder."""

import os
from pathlib import Path

from .compat import WINDOWS

# src/reamix/paths.py → the folder reamix runs from: a git checkout, or the plugin folder Claude Code installed.
ROOT = Path(os.environ.get("REAMIX_HOME") or Path(__file__).resolve().parents[2])


def installed_plugin(root: Path) -> bool:
    """Claude Code keeps installed plugins in <config>/plugins/cache/… and catalogs in …/plugins/marketplaces/…"""
    parts = root.parts
    return any(a == "plugins" and b in ("cache", "marketplaces") for a, b in zip(parts, parts[1:]))


def reaper_resources(windows: bool = WINDOWS) -> Path:
    """REAPER's resource folder (Options → Show REAPER resource path); REAPER_RESOURCE_PATH for a portable install."""
    if os.environ.get("REAPER_RESOURCE_PATH"):
        return Path(os.environ["REAPER_RESOURCE_PATH"])
    if windows:
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "REAPER"
    return Path.home() / "Library/Application Support/REAPER"


def uv_dirs(windows: bool = WINDOWS) -> list[Path]:
    """Where uv's installers put it, in the order bin/reamix looks (Claude Code may start without the shell's PATH)."""
    if windows:
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return [Path.home() / ".local/bin", Path.home() / ".cargo/bin", Path.home() / "scoop/shims", local / "Microsoft/WinGet/Links"]
    return [Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]


def bin_dirs(windows: bool = WINDOWS) -> list[Path]:
    """Folders on PATH where the command link can go, in order of preference. Windows: uv's installer puts
    ~/.local/bin on PATH, Git Bash puts ~/bin there."""
    if windows:
        return [Path.home() / ".local/bin", Path.home() / "bin"]
    return [Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]


# A git checkout (the developer's clone, or an install from before the plugin) keeps its own skill and
# command links. An installed plugin never counts as one, even if .git was copied along with it.
IS_CHECKOUT = (ROOT / ".git").exists() and not installed_plugin(ROOT)

BRIDGE_SRC = ROOT / "bridge"
SKILLS = ROOT / "skills"
# REAPER controls above Claude's prompt: a plugin folder of its own, so a checkout can link it (the plugin
# carries the same module through hooks/hooks.json).
CONTROLS = ROOT / "controls"
TEMPLATES = ROOT / "templates"
# Plugin cards shipped with reamix (docs/features/plugin-cards.md); the user's own are in USER_CARDS.
CARDS = ROOT / "cards"
LAUNCHER = ROOT / "bin" / "reamix"

# Per-user home outside the plugin folder, which changes with every plugin update. User data:
# everyone has their own plugins and tastes. Runtime: REAPER's startup line needs a path that stays put.
USER = Path(os.environ.get("REAMIX_DATA") or Path.home() / ".reamix")
CATALOG = USER / "plugins.tsv"
DEFAULTS = USER / "defaults"
PREFERENCES = USER / "preferences.md"
# The user's plugin cards: one with the same id replaces the shipped card.
USER_CARDS = USER / "cards"
# The bridge REAPER runs: a copy of BRIDGE_SRC (runtime.sync). It finds .ipc next to its own folder.
BRIDGE = USER / "bridge" / "reamix_bridge.lua"
IPC = USER / ".ipc"
# Python environment of the installed plugin, shared by all its versions (bin/reamix sets it).
VENV = Path(os.environ.get("REAMIX_VENV") or USER / "venv")

REAPER = reaper_resources()
STARTUP = REAPER / "Scripts" / "__startup.lua"
# Skills of a checkout are linked here; an installed plugin brings its own.
CLAUDE_SKILLS = Path.home() / ".claude" / "skills"
# Claude Code's user settings: reamix permissions --apply adds its read-only commands to permissions.allow.
CLAUDE_SETTINGS = Path.home() / ".claude" / "settings.json"
# Where the command link goes; where uv is looked for when it is not on PATH, and its file name.
BIN_DIRS = bin_dirs()
UV_DIRS = uv_dirs()
UV = "uv.exe" if WINDOWS else "uv"

# reamix's folder inside the song folder: snapshots, renders, analysis reports.
TRACK_DATA = ".reamix"
