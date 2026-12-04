"""Every test gets its own machine: tests never touch the real ~/.reamix, REAPER folder or links."""

import os
import threading
import time
from pathlib import Path

import pytest
from lupa import LuaRuntime

from reamix import client, paths, runtime

REPO = Path(__file__).resolve().parents[1]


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
        "USER_CARDS": user / "cards",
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


@pytest.fixture
def backslashes(monkeypatch):
    r"""Relative paths as Windows makes them (..\a.wav): os.path.relpath answers with \, os.sep is \. Lets a
    test on macOS see what reamix writes on Windows; on Windows it changes nothing."""
    relpath = os.path.relpath
    monkeypatch.setattr(os, "sep", "\\")
    monkeypatch.setattr(os.path, "relpath", lambda path, start=os.curdir: relpath(path, start).replace("/", "\\"))


@pytest.fixture
def lua():
    return LuaRuntime(unpack_returned_tuples=True)


@pytest.fixture
def fake(tmp_path, monkeypatch, lua):
    """A running bridge: a fake REAPER whose defer loop is driven by a background thread.
    As in REAPER, it runs the runtime copy in the (test) ~/.reamix/bridge and exchanges through ~/.reamix/.ipc.
    The song folder (the current one) is tmp_path/song, its project main.rpp."""
    runtime.sync()
    song = tmp_path / "song"
    song.mkdir()
    monkeypatch.chdir(song)

    # Paths go into Lua as string literals: on Windows their backslashes must be escaped.
    lua.globals().reaper = lua.execute(f"return dofile({client.lua_string(REPO / 'tests' / 'fake_reaper.lua')})")
    state = lua.globals().reaper._fake
    state.now = time.monotonic
    state.path = str(song / "main.rpp")
    lua.execute(f"dofile({client.lua_string(paths.BRIDGE)})")

    stop = threading.Event()

    def pump():
        while not stop.is_set():
            state.deferred()
            time.sleep(0.002)

    thread = threading.Thread(target=pump, daemon=True)
    thread.start()
    yield state
    stop.set()
    thread.join()
