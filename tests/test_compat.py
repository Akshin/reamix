"""What differs on Windows below the commands. Windows branches are checked on any system by switching
compat.WINDOWS; what only a real Windows can show is listed in docs as needing a live check."""

import argparse
import errno
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import types
from pathlib import Path, PurePosixPath

import pytest

from reamix import cli, client, compat, paths


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(compat, "WINDOWS", True)


@pytest.fixture
def macos(monkeypatch):
    """The macOS branches, also when the tests run on Windows."""
    monkeypatch.setattr(compat, "WINDOWS", False)


# ── Locks ────────────────────────────────────────────────────────────────────


def test_lock_keeps_out_another_holder(tmp_path):
    """The real lock of this system: a second holder waits until the first lets go."""
    lock, taken, events = tmp_path / "lock", threading.Event(), []

    def first():
        with compat.locked(lock):
            taken.set()
            time.sleep(0.2)
            events.append("first out")

    thread = threading.Thread(target=first)
    thread.start()
    taken.wait()
    with compat.locked(lock):
        events.append("second in")
    thread.join()
    assert events == ["first out", "second in"]


@pytest.fixture
def msvcrt(monkeypatch, windows):
    """msvcrt.locking that finds the byte taken twice before it gets it."""
    calls = []

    def locking(fd, mode, size):
        calls.append(mode)
        if mode == fake.LK_NBLCK and calls.count(fake.LK_NBLCK) <= fake.busy:
            raise OSError(errno.EACCES, "locked")

    fake = types.SimpleNamespace(LK_NBLCK=2, LK_UNLCK=0, locking=locking, busy=2, calls=calls)
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    monkeypatch.setattr(compat, "LOCK_POLL", 0)
    return fake


def test_lock_on_windows_polls_until_free_and_unlocks(msvcrt, tmp_path):
    with compat.locked(tmp_path / "lock"):
        inside = list(msvcrt.calls)
    assert inside == [msvcrt.LK_NBLCK] * 3 and msvcrt.calls == inside + [msvcrt.LK_UNLCK]


def test_lock_on_windows_unlocks_after_an_error_and_passes_other_failures(msvcrt, tmp_path):
    with pytest.raises(RuntimeError), compat.locked(tmp_path / "lock"):
        raise RuntimeError
    assert msvcrt.calls[-1] == msvcrt.LK_UNLCK

    def broken(fd, mode, size):
        raise OSError(errno.EBADF, "bad file")

    msvcrt.locking = broken
    with pytest.raises(OSError), compat.locked(tmp_path / "lock"):
        pass


# ── Replacing and removing files another process holds ──────────────────────


@pytest.fixture
def held(monkeypatch):
    """os.replace and Path.unlink that find the file held by another process twice."""
    misses = {"replace": 2, "unlink": 2}
    real_replace, real_unlink = compat.os.replace, Path.unlink

    def replace(src, dst):
        if misses["replace"]:
            misses["replace"] -= 1
            raise PermissionError(errno.EACCES, "in use")
        real_replace(src, dst)

    def unlink(self, missing_ok=False):
        if misses["unlink"]:
            misses["unlink"] -= 1
            raise PermissionError(errno.EACCES, "in use")
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(compat.os, "replace", replace)
    monkeypatch.setattr(Path, "unlink", unlink)
    return misses


def test_replace_and_discard_wait_for_a_held_file_on_windows(held, windows, tmp_path):
    src, dst = tmp_path / "new", tmp_path / "file"
    src.write_text("new", encoding="utf-8")
    dst.write_text("old", encoding="utf-8")
    compat.replace(src, dst)
    assert dst.read_text(encoding="utf-8") == "new" and not src.exists()
    compat.discard(dst)
    assert not dst.exists() and held == {"replace": 0, "unlink": 0}


def test_replace_and_discard_do_not_wait_on_macos(held, monkeypatch, tmp_path):
    monkeypatch.setattr(compat, "WINDOWS", False)
    (tmp_path / "new").write_text("new", encoding="utf-8")
    with pytest.raises(PermissionError):
        compat.replace(tmp_path / "new", tmp_path / "file")
    with pytest.raises(PermissionError):
        compat.discard(tmp_path / "new")


def test_discard_on_windows_leaves_a_file_that_stays_held(windows, monkeypatch, tmp_path):
    def unlink(self, missing_ok=False):
        raise PermissionError(errno.EACCES, "in use")

    monkeypatch.setattr(compat, "BUSY_WAIT", 0.05)
    monkeypatch.setattr(Path, "unlink", unlink)
    compat.discard(tmp_path / "response.json")  # no error: request ids tell a stale answer apart


# ── Console ──────────────────────────────────────────────────────────────────


def test_console_in_a_windows_code_page_becomes_utf8(monkeypatch):
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="backslashreplace")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    monkeypatch.setattr(sys, "stdin", None)  # pythonw has none
    compat.utf8_console()
    print("vol −3 → −6 dB")
    out.flush()
    # Line ends stay the system's: \r\n on Windows, as any program there writes them to a pipe.
    assert out.buffer.getvalue().decode("utf-8") == "vol −3 → −6 dB" + os.linesep
    assert (err.encoding, err.errors) == ("utf-8", "backslashreplace")


# ── Paths ────────────────────────────────────────────────────────────────────


def test_absolute_keeps_the_path_as_given_on_windows(monkeypatch, tmp_path):
    """A mapped or subst drive resolves to its UNC or real path, which REAPER never reports: Windows keeps
    the path as it is (made absolute); macOS resolves links as before (/tmp is /private/tmp)."""
    real = tmp_path / "real"
    real.mkdir()
    try:
        (tmp_path / "drive").symlink_to(real)
    except OSError:  # Windows without Developer Mode or admin rights
        pytest.skip("this system does not let the tests make a symlink")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(compat, "WINDOWS", False)
    assert compat.absolute("drive/song") == (tmp_path / "real" / "song").resolve()
    monkeypatch.setattr(compat, "WINDOWS", True)
    assert compat.absolute("drive/song") == Path.cwd() / "drive" / "song"
    assert cli.track_dir() == Path.cwd()


def test_relative_paths_have_forward_slashes_on_every_system(backslashes, monkeypatch, tmp_path):
    r"""Windows makes ..\gtr\a.wav: reamix writes and prints ../gtr/a.wav on both systems."""
    song = tmp_path / "song"
    assert compat.relative(song / "gtr" / "Song GTR.wav", song / "reaper") == "../gtr/Song GTR.wav"
    monkeypatch.chdir(tmp_path)
    assert compat.relative(song / "reaper" / ".reamix") == "song/reaper/.reamix"


def test_reaper_folder_and_uv_folders_on_windows(monkeypatch, tmp_path):
    monkeypatch.delenv("REAPER_RESOURCE_PATH", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert paths.reaper_resources(windows=True) == tmp_path / "Roaming" / "REAPER"
    assert paths.reaper_resources(windows=False) == Path.home() / "Library/Application Support/REAPER"
    monkeypatch.setenv("REAPER_RESOURCE_PATH", str(tmp_path / "portable"))
    assert paths.reaper_resources(windows=True) == paths.reaper_resources(windows=False) == tmp_path / "portable"
    monkeypatch.delenv("APPDATA")
    monkeypatch.delenv("REAPER_RESOURCE_PATH")
    assert paths.reaper_resources(windows=True) == Path.home() / "AppData" / "Roaming" / "REAPER"

    assert paths.uv_dirs(windows=True)[-1] == tmp_path / "Local" / "Microsoft" / "WinGet" / "Links"
    assert paths.uv_dirs(windows=False) == [Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    assert Path.home() / ".local/bin" in paths.bin_dirs(windows=True)


def test_tilde_hides_a_windows_home_however_it_is_written(windows, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: Path("C:\\Users\\Ann")))
    assert cli.tilde("C:\\Users\\Ann\\.reamix\\bridge") == "~\\.reamix\\bridge"
    line = 'do local f = "C:\\\\Users\\\\Ann\\\\.reamix\\\\bridge\\\\reamix_bridge.lua" end'
    assert cli.tilde(line) == 'do local f = "~\\\\.reamix\\\\bridge\\\\reamix_bridge.lua" end'
    assert cli.tilde("c:/users/ann/AppData/Roaming/REAPER") == "~/AppData/Roaming/REAPER"
    assert cli.tilde("C:\\Users\\Anna\\x") == "C:\\Users\\Anna\\x"


def test_tilde_on_macos_is_a_plain_replace(macos, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: PurePosixPath("/Users/ann")))
    assert cli.tilde("/Users/ann/Library/Application Support/REAPER") == "~/Library/Application Support/REAPER"
    assert cli.tilde("/users/ann/x") == "/users/ann/x"


# Git Bash's mounts as its cygpath knows them.
MOUNTS = {"/tmp": "C:\\Users\\Ann\\AppData\\Local\\Temp", "/usr": "C:\\Program Files\\Git\\usr"}


@pytest.fixture
def cygpath(monkeypatch):
    """cygpath -w as in Git Bash, for the paths under MOUNTS; anything else it refuses. Returns what it was asked."""
    asked = []

    def run(command, **kwargs):
        assert command[:2] == ["cygpath", "-w"] and kwargs["capture_output"]
        asked.append(command[2])
        for mount, folder in MOUNTS.items():
            if command[2] == mount or command[2].startswith(mount + "/"):
                out = folder + command[2][len(mount):].replace("/", "\\") + "\n"
                return subprocess.CompletedProcess(command, 0, out.encode(), b"")
        return subprocess.CompletedProcess(command, 1, b"", b"cygpath: cannot convert")

    monkeypatch.setattr(compat.subprocess, "run", run)
    return asked


@pytest.mark.parametrize(
    ("given", "native"),
    [
        ("/c/Users/Ann/Music/song/song.als", "C:\\Users\\Ann\\Music\\song\\song.als"),  # ~/… and $PWD in Git Bash
        ("/d", "D:\\"),
        ("/D/Takes/", "D:\\Takes\\"),
        ("/tmp/edit.lua", "C:\\Users\\Ann\\AppData\\Local\\Temp\\edit.lua"),  # a mount: cygpath knows it
        ("/usr/share/x", "C:\\Program Files\\Git\\usr\\share\\x"),
        ("/cd/x", "/cd/x"),  # not a drive, and cygpath refuses it: as given
        ("C:\\Users\\Ann\\song.als", "C:\\Users\\Ann\\song.als"),
        ("C:/Users/Ann/song.als", "C:/Users/Ann/song.als"),
        ("song.als", "song.als"),
        ("../songs/a", "../songs/a"),
        ("~/song.als", "~/song.als"),  # quoted, so bash did not expand it: expanduser does
        ("//server/share/a.als", "//server/share/a.als"),
        ("\\\\server\\share\\a.als", "\\\\server\\share\\a.als"),
        ("-", "-"),
        ("", ""),
    ],
)
def test_native_path_turns_git_bash_paths_into_windows_ones(windows, cygpath, given, native):
    assert compat.native_path(given) == native
    assert cygpath == ([given] if given.startswith(("/tmp", "/usr", "/cd")) else [])


@pytest.mark.parametrize("failure", [FileNotFoundError("cygpath"), subprocess.TimeoutExpired("cygpath", 10)])
def test_native_path_without_cygpath_leaves_the_path_as_given(windows, monkeypatch, failure):
    def run(command, **kwargs):
        raise failure

    monkeypatch.setattr(compat.subprocess, "run", run)
    assert compat.native_path("/tmp/edit.lua") == "/tmp/edit.lua"
    assert compat.native_path("/c/x") == "C:\\x"


def test_native_path_on_macos_is_the_text_as_given(macos, monkeypatch):
    monkeypatch.setattr(compat.subprocess, "run", lambda *a, **k: pytest.fail("cygpath asked on macOS"))
    for text in ("/c/Users/ann/song.als", "/tmp/edit.lua", "/Users/ann/Music", "song.als", "@x"):
        assert compat.native_path(text) == text


def test_path_arguments_in_git_bash_form_reach_the_commands_as_windows_paths(windows, cygpath):
    parse = cli.build_parser().parse_args
    args = parse(["import-als", "/c/Users/Ann/Music/song/song.als", "--out", "/c/Users/Ann/Music/song/reaper 2"])
    assert (args.file, args.out) == ("C:\\Users\\Ann\\Music\\song\\song.als", "C:\\Users\\Ann\\Music\\song\\reaper 2")
    args = parse(["multitrack", "/c/Songs/a", "--layout", "/tmp/layout.txt"])
    assert (args.folder, args.layout) == ("C:\\Songs\\a", "C:\\Users\\Ann\\AppData\\Local\\Temp\\layout.txt")
    assert parse(["multitrack"]).folder == "." and parse(["import-als", "song.als"]).out is None
    assert parse(["reference", "/c/refs/song.wav"]).file == "C:\\refs\\song.wav" and parse(["reference"]).file is None
    # Lua code stays as written, a / at its start too; only the path of @file is converted.
    assert parse(["do", "edit", "@/tmp/edit.lua"]).code == "@C:\\Users\\Ann\\AppData\\Local\\Temp\\edit.lua"
    assert [parse(["eval", code]).code for code in ("/c/x", "-", "return 1")] == ["/c/x", "-", "return 1"]


def test_every_path_argument_takes_git_bash_paths():
    """An argument whose help speaks of a path, a file or a folder is converted, a new command's too."""
    not_paths = {("reference", "ref_range")}  # "without it, the whole file": a time range
    commands = next(a for a in cli.build_parser()._actions if isinstance(a, argparse._SubParsersAction)).choices
    found = {
        (name, action.dest): action.type
        for name, parser in commands.items()
        for action in parser._actions
        if action.nargs != 0 and re.search(r"\b(path|file|folder)\b", action.help or "") and (name, action.dest) not in not_paths
    }
    assert {key for key, kind in found.items() if kind not in (compat.native_path, cli.code_arg)} == set()
    assert set(found) >= {
        ("eval", "code"), ("do", "code"), ("reference", "file"), ("multitrack", "folder"), ("multitrack", "layout"),
        ("import-als", "file"), ("import-als", "out"),
    }


# ── Exchange with the bridge ─────────────────────────────────────────────────


def test_heartbeat_being_replaced_on_windows_is_not_a_stopped_bridge(windows, tmp_path):
    """The bridge on Windows removes alive.json before renaming the new one in: a reader can miss it for a moment."""
    beat = tmp_path / "alive.json"
    later = threading.Timer(0.05, lambda: beat.write_text(json.dumps({"time": time.time(), "version": 7}), encoding="utf-8"))
    later.start()
    found = client.alive(tmp_path)
    later.join()
    assert found and found["version"] == 7 and found["age"] < 5


def test_missing_heartbeat_on_macos_is_answered_at_once(macos, tmp_path):
    started = time.monotonic()
    assert client.alive(tmp_path) is None and time.monotonic() - started < client.REPLACE_GAP


def test_request_is_utf8_with_bare_newlines(monkeypatch, tmp_path):
    """Whatever the system's code page and line endings: the bridge reads headers up to \\n."""
    sent = []
    real_replace = compat.replace

    def capture(src, dst):
        sent.append(Path(src).read_bytes())
        real_replace(src, dst)

    monkeypatch.setattr(compat, "replace", capture)
    monkeypatch.setattr(client, "alive", lambda ipc=None: {"time": time.time(), "age": 0})
    with pytest.raises(client.BridgeError):
        client.request("return '→'\n", undo="vol −3\r\ndB", project=Path("song"), ipc=tmp_path, timeout=0.05)
    head, code = sent[0].split(b"\n", 3)[1:3], sent[0].split(b"\n", 3)[3]
    assert head == ["--@undo vol −3  dB".encode(), b"--@project song"] and code == "return '→'\n".encode()
    assert b"\r" not in sent[0]
