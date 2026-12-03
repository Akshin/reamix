"""Every test gets its own machine: tests never touch the real ~/.reamix, REAPER folder or links."""

import pytest

from reamix import paths


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """The runtime home, user data, REAPER folder, skills and command folders — all under tmp_path."""
    user = tmp_path / "reamix-home"
    reaper = tmp_path / "REAPER"
    for name, value in {
        "USER": user,
        "CATALOG": user / "plugins.tsv",
        "DEFAULTS": user / "defaults",
        "PREFERENCES": user / "preferences.md",
        "BRIDGE": user / "bridge" / "reamix_bridge.lua",
        "IPC": user / ".ipc",
        "VENV": user / "venv",
        "REAPER": reaper,
        "STARTUP": reaper / "Scripts" / "__startup.lua",
        "CLAUDE_SKILLS": tmp_path / ".claude" / "skills",
        "CLAUDE_SETTINGS": tmp_path / ".claude" / "settings.json",
        "BIN_DIRS": [tmp_path / "bin"],
    }.items():
        monkeypatch.setattr(paths, name, value)
    return user
