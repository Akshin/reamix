"""What reamix leaves on disk in a song folder: render folders don't outlive a failed command,
reamix clean removes caches and nothing else, doctor tells how big .reamix has grown."""

from pathlib import Path

import pytest

from reamix import cli, client, fmt

# A song built from a multitrack: the project and its .reamix in reaper/. Sizes in bytes.
CACHE_FILES = {
    "renders/20261203-120000-rev5/mix.wav": 3000,
    "renders/20261203-120000-rev5/stem-01.wav": 2000,
    "analysis/20261203-120000-rev5/report.json": 100,
    "groove/20261203-121000-rev5/report.json": 50,
    "reference/ref.json": 10,
}
KEPT_FILES = {
    "snapshots/20261203-110000-00001-before.json": 7,
    "chunks/0a1b.rtrack": 20,
    "edits.tsv": 5,
    "multitrack/layout.txt": 3,
    "import/song/report.json": 4,
    "rides/20261203-1-5.tsv": 6,
}


@pytest.fixture
def song(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / "song"
    (folder / "reaper").mkdir(parents=True)
    (folder / "reaper" / "song.rpp").write_text("<REAPER_PROJECT\n>\n")
    data = folder / "reaper" / ".reamix"
    for name, size in (CACHE_FILES | KEPT_FILES).items():
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        (data / name).write_bytes(b"x" * size)
    monkeypatch.chdir(folder)
    return data


def files(data: Path) -> set[str]:
    return {str(p.relative_to(data)) for p in data.rglob("*") if p.is_file()}


def names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def test_clean_removes_caches_and_keeps_history(song, capsys):
    assert cli.main(["clean", "--dry-run"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "would remove reaper/.reamix/renders/ (5 KB)"
    assert out[-1] == "would free 5 KB · kept 45 B: snapshots, the edit log, layouts and rides"
    assert files(song) == set(CACHE_FILES) | set(KEPT_FILES)

    assert cli.main(["clean"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "removed reaper/.reamix/renders/ (5 KB)",
        "removed reaper/.reamix/analysis/ (100 B)",
        "removed reaper/.reamix/groove/ (50 B)",
        "removed reaper/.reamix/reference/ (10 B)",
        "freed 5 KB · kept 45 B: snapshots, the edit log, layouts and rides",
    ]
    assert files(song) == set(KEPT_FILES)

    assert cli.main(["clean"]) == 0
    assert capsys.readouterr().out.strip() == "nothing to clean: reaper/.reamix has no renders or caches (45 B)"


def test_clean_outside_a_song_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["clean"]) == 1
    assert "run reamix clean in a song folder" in capsys.readouterr().out


def test_doctor_shows_the_size_of_the_song_data(song, monkeypatch, capsys):
    cli.main(["doctor"])
    assert "  info this song's reaper/.reamix folder: 5 KB" in capsys.readouterr().out.splitlines()
    monkeypatch.setattr(cli, "CLEAN_HINT", 1000)
    cli.main(["doctor"])
    lines = capsys.readouterr().out.splitlines()
    assert "  info this song's reaper/.reamix folder: 5 KB — reamix clean frees 5 KB (renders and caches)" in lines


def test_failed_command_leaves_no_render_folders(tmp_path):
    data = tmp_path / ".reamix"
    for old in ("renders/20261201-100000-rev1", "analysis/20261201-100000-rev1"):
        (data / old).mkdir(parents=True)
    with pytest.raises(RuntimeError, match="metrics failed"):
        with cli.rendering(data):
            (data / "renders" / "20261203-120000-rev5").mkdir()
            (data / "analysis" / "20261203-120000-rev5").mkdir()
            (data / "groove" / "20261203-120000-rev5").mkdir(parents=True)
            raise RuntimeError("metrics failed")
    assert names(data / "renders") == names(data / "analysis") == ["20261201-100000-rev1"]
    assert names(data / "groove") == []


def test_render_reaper_may_still_write_into_stays(tmp_path):
    """REAPER took the request and did not answer in time: it may still be rendering into the folder."""
    data = tmp_path / ".reamix"
    with pytest.raises(client.BridgeBusy):
        with cli.rendering(data):
            (data / "renders" / "20261203-120000-rev5").mkdir(parents=True)
            raise client.BridgeBusy("the bridge took the request but did not answer")
    assert names(data / "renders") == ["20261203-120000-rev5"]


def test_render_cache_keeps_the_latest_two_sets(tmp_path):
    data = tmp_path / ".reamix"
    with cli.rendering(data):  # nothing rendered yet: no renders/ to prune
        pass
    for name in ("20261201-1", "20261202-1", "20261203-1"):
        (data / "renders" / name).mkdir(parents=True)
    (data / "renders" / ".DS_Store").write_text("")  # Finder's file is not a render set
    with cli.rendering(data):
        pass
    assert names(data / "renders") == [".DS_Store", "20261202-1", "20261203-1"]


def test_sizes_read_like_finder():
    assert [fmt.size(n) for n in (0, 999, 5160, 23_400_000, 1_250_000_000)] == ["0 B", "999 B", "5 KB", "23 MB", "1.2 GB"]
