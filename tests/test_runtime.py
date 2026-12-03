"""The runtime copy of the bridge in ~/.reamix: copied when the source changes, and only then."""

import json
import shutil
from pathlib import Path

import pytest

from reamix import client, paths, runtime

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def source(tmp_path, monkeypatch):
    """Bridge files this reamix runs from (a plugin version or a checkout), editable by the test."""
    src = tmp_path / "plugin" / "bridge"
    shutil.copytree(REPO / "bridge", src)
    monkeypatch.setattr(paths, "BRIDGE_SRC", src)
    return src


@pytest.fixture
def reloads(source, monkeypatch):
    """Bridge files already set up from the source, and a running bridge that records its restarts."""
    runtime.sync()
    done = []
    monkeypatch.setattr(client, "alive", lambda ipc=None: {"version": client.BRIDGE_VERSION, "age": 0.5})
    monkeypatch.setattr(client, "reload", lambda timeout=15.0: done.append(timeout))
    return done


def test_first_sync_copies_everything(source):
    assert runtime.sync() == list(runtime.FILES)
    home = paths.BRIDGE.parent
    for name in runtime.FILES:
        assert (home / name).read_bytes() == (source / name).read_bytes()
    manifest = json.loads((home / runtime.MANIFEST).read_text(encoding="utf-8"))
    assert manifest["version"] == runtime.version()
    assert manifest["files"] == {name: runtime.digest(source / name) for name in runtime.FILES}
    assert sorted(p.name for p in home.iterdir()) == sorted([*runtime.FILES, runtime.MANIFEST])  # no .tmp left


def test_unchanged_sync_writes_nothing(reloads):
    home = paths.BRIDGE.parent
    stamps = {p.name: p.stat().st_mtime_ns for p in home.iterdir()}
    assert runtime.sync() == []
    assert {p.name: p.stat().st_mtime_ns for p in home.iterdir()} == stamps
    assert reloads == []


def test_library_change_is_copied_without_a_restart(source, reloads):
    (source / "lib.lua").write_text((source / "lib.lua").read_text(encoding="utf-8") + "\n-- edited\n", encoding="utf-8")
    assert runtime.sync() == ["lib.lua"]
    assert (paths.BRIDGE.parent / "lib.lua").read_text(encoding="utf-8").endswith("-- edited\n")
    assert reloads == []  # the bridge reads lib.lua anew on every request


def test_bridge_change_restarts_a_running_bridge(source, reloads):
    (source / "reamix_bridge.lua").write_text((source / "reamix_bridge.lua").read_text(encoding="utf-8") + "\n-- edited\n", encoding="utf-8")
    assert runtime.sync() == ["reamix_bridge.lua"]
    assert len(reloads) == 1
    assert runtime.sync() == [] and len(reloads) == 1
    assert not list(paths.BRIDGE.parent.glob("*.tmp"))


def test_bridge_change_leaves_a_stopped_bridge_alone(source, monkeypatch):
    """REAPER is closed (or crashed and left a stale heartbeat): the new file is picked up at its next start."""
    runtime.sync()
    monkeypatch.setattr(client, "alive", lambda ipc=None: {"version": 3, "age": 600})
    monkeypatch.setattr(client, "reload", lambda timeout=15.0: pytest.fail("a stopped bridge was restarted"))
    (source / "reamix_bridge.lua").write_text((source / "reamix_bridge.lua").read_text(encoding="utf-8") + "\n-- edited\n", encoding="utf-8")
    assert runtime.sync() == ["reamix_bridge.lua"]


def test_missing_runtime_file_is_restored(reloads):
    (paths.BRIDGE.parent / "import.lua").unlink()
    assert runtime.sync() == ["import.lua"]


def test_requests_bring_the_bridge_files_up_to_date(source):
    """Any command that talks to the bridge syncs first, even when the bridge turns out not to run."""
    with pytest.raises(client.BridgeError, match="bridge is not running"):
        client.request("return 1")
    assert paths.BRIDGE.read_bytes() == (source / "reamix_bridge.lua").read_bytes()
