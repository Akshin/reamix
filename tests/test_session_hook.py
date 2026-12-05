"""The plugin's SessionStart hook: what it tells Claude about the session folder, and silence elsewhere."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SH = shutil.which("sh")
pytestmark = pytest.mark.skipif(SH is None, reason="no sh")


@pytest.fixture
def run(tmp_path):
    home = tmp_path / "home"
    reaper = tmp_path / "REAPER"
    (reaper / "Scripts").mkdir(parents=True)
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "REAMIX_DATA": str(home / ".reamix"),
           "REAPER_RESOURCE_PATH": str(reaper), "CLAUDE_PLUGIN_ROOT": str(REPO)}

    def go(folder: Path) -> str:
        script = REPO / "hooks" / "session-start.sh"
        done = subprocess.run([SH, str(script)], env={**env, "CLAUDE_PROJECT_DIR": str(folder)}, capture_output=True, text=True, encoding="utf-8", timeout=10)
        assert done.returncode == 0, done.stderr
        return done.stdout

    def set_up():
        (home / ".reamix" / "bridge").mkdir(parents=True)
        (home / ".reamix" / "bridge" / "reamix_bridge.lua").write_text("", encoding="utf-8")
        (reaper / "Scripts" / "__startup.lua").write_text('do local f = "/x/.reamix/bridge/reamix_bridge.lua" end\n', encoding="utf-8")

    go.set_up = set_up
    return go


def touch(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")


def test_silent_outside_song_folders(run, tmp_path):
    code = tmp_path / "code"
    touch(code / "main.py")
    touch(code / "reaper" / "render.wav")  # reamix's own folder does not make a multitrack
    touch(code / "references" / "ref.wav")
    assert run(code) == ""
    library = tmp_path / "Music"
    for i in range(301):
        touch(library / f"album {i // 12}" / f"{i}.mp3")
    assert run(library) == ""
    home = tmp_path / "me"
    for i in range(13):
        touch(home / f"folder {i}" / "notes.txt")
    touch(home / "Desktop" / "voice memo.wav")
    touch(home / "Downloads" / "beat.mp3")
    assert run(home) == ""
    stems = tmp_path / "stems"
    touch(stems / "drums" / "kick.wav")
    touch(stems / "vox" / "lead.wav")
    assert "multitrack (2 audio files)" in run(stems)


def test_multitrack_without_setup_asks_once_then_builds(run, tmp_path):
    song = tmp_path / "song"
    for name in ("Song KICK.wav", "gtr/Song GTR.aif", "Backup/old.wav"):
        touch(song / name)
    out = run(song)
    assert out.startswith("reamix: reamix is not set up on this computer yet.") and "ask for one yes" in out
    assert str(REPO / "commands" / "setup.md") in out
    assert "multitrack (2 audio files) with no REAPER project yet" in out and '"New song from a multitrack"' in out

    run.set_up()
    out = run(song)
    assert "not set up" not in out and out.startswith("reamix: This folder is a multitrack (2 audio files)")


def test_song_with_project_starts_the_session(run, tmp_path):
    song = tmp_path / "song"
    touch(song / "Song KICK.wav")
    touch(song / "reaper" / "song.rpp")
    run.set_up()
    out = run(song)
    assert "a song with a REAPER project (reaper/song.rpp)" in out and '"Session start"' in out


def test_ableton_set_alone_points_to_the_import(run, tmp_path):
    song = tmp_path / "set"
    touch(song / "Song.als")
    touch(song / "Samples" / "Imported" / "loop.wav")  # the set's samples are not a multitrack
    out = run(song)
    assert "Ableton Live set (Song.als)" in out and "ableton-to-reaper" in out and "not set up" not in out
    touch(song / "Song KICK.wav")
    assert "next to an Ableton set (Song.als)" in run(song)
