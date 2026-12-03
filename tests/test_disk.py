"""What reamix leaves on disk in a song folder: render folders don't outlive a failed command,
reamix clean removes caches and nothing else, --snapshots prunes the snapshots of older edits and
keeps what changes, undo and a return to a stage need, doctor tells how big .reamix has grown."""

import hashlib
from pathlib import Path

import pytest

from reamix import cli, client, fmt, store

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
    (folder / "reaper" / "song.rpp").write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    data = folder / "reaper" / ".reamix"
    for name, size in (CACHE_FILES | KEPT_FILES).items():
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        (data / name).write_bytes(b"x" * size)
    monkeypatch.chdir(folder)
    return data


def files(data: Path) -> set[str]:
    return {p.relative_to(data).as_posix() for p in data.rglob("*") if p.is_file()}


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


def test_listings_have_forward_slashes_on_every_system(song, backslashes, capsys):
    r"""Windows makes reaper\.reamix: clean and doctor print reaper/.reamix on both systems."""
    assert cli.main(["clean", "--dry-run"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "would remove reaper/.reamix/renders/ (5 KB)"
    assert size_line(capsys).startswith("  info this song's reaper/.reamix folder: ")


def test_clean_outside_a_song_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["clean"]) == 1
    assert "run reamix clean in a song folder" in capsys.readouterr().out


def size_line(capsys) -> str:
    cli.main(["doctor"])
    return next(line for line in capsys.readouterr().out.splitlines() if "this song's" in line)


def test_doctor_shows_the_size_of_the_song_data(song, monkeypatch, capsys):
    assert size_line(capsys) == "  info this song's reaper/.reamix folder: 5 KB (renders and caches 5 KB, snapshots 27 B)"
    monkeypatch.setattr(cli, "CLEAN_HINT", 1000)
    assert size_line(capsys).endswith("snapshots 27 B) — reamix clean frees 5 KB (renders and caches)")


def test_doctor_points_to_the_clean_that_frees_the_most(history_song, monkeypatch, capsys):
    """Old edit snapshots outweigh the caches: --snapshots; both worth freeing: --all."""
    monkeypatch.setattr(cli, "CLEAN_HINT", 100)
    freed = store.prune(history_song, cli.SNAPSHOTS_KEPT, dry_run=True)["bytes"]
    assert cli.main(["clean"]) == 0
    capsys.readouterr()
    assert size_line(capsys).endswith(f" — reamix clean --snapshots frees {fmt.size(freed)} (snapshots of older edits)")
    (history_song / "renders" / "run").mkdir(parents=True)
    (history_song / "renders" / "run" / "mix.wav").write_bytes(b"x" * 3000)
    assert size_line(capsys).endswith(f" — reamix clean --all frees {fmt.size(3000 + freed)}")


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
    (data / "renders" / ".DS_Store").write_text("", encoding="utf-8")  # Finder's file is not a render set
    with cli.rendering(data):
        pass
    assert names(data / "renders") == [".DS_Store", "20261202-1", "20261203-1"]


def test_sizes_read_like_finder():
    assert [fmt.size(n) for n in (0, 999, 5160, 23_400_000, 1_250_000_000)] == ["0 B", "999 B", "5 KB", "23 MB", "1.2 GB"]


# ── Snapshots ────────────────────────────────────────────────────────────────


def sha(chunk: str) -> str:
    return hashlib.sha1(chunk.encode()).hexdigest()


def put(data: Path, kind: str, label: str = "", **states: str) -> str:
    """A snapshot as the bridge leaves it, moved into the store; states: track → its chunk. Returns its id."""
    src = data / "staging" / "now" / kind
    src.mkdir(parents=True)
    tracks = []
    for n, (name, chunk) in enumerate(states.items()):
        (src / f"{n:03d}.rtrack").write_text(chunk, encoding="utf-8")
        (src / f"{n:03d}.params").write_text(f"{{FX}}\t0.{n}", encoding="utf-8")
        tracks.append({"n": n, "guid": f"{{{name}}}", "name": name, "file": f"{n:03d}.rtrack", "bytes": len(chunk)})
    (src / "skeleton.json").write_text("{}", encoding="utf-8")
    record = store.ingest({"dir": str(src), "rev": 1, "tracks": tracks}, data, kind, label)
    store.cleanup_staging(data)
    return record["id"]


def build_history(data: Path) -> list[str]:
    """A stage snapshot, then edits, an analysis, a change by hand, an undo. Chunks A* belong to the kick, B* to the bass."""
    return [
        put(data, "manual", "stage 1 done", kick="A1", bass="B1"),
        put(data, "before", "kick eq", kick="A1", bass="B1"),
        put(data, "after", "kick eq", kick="A2", bass="B1"),
        put(data, "analysis", kick="A2", bass="B1"),
        put(data, "check", kick="A2", bass="B2"),  # the user turned the bass by hand
        put(data, "before", "kick comp", kick="A2", bass="B2"),
        put(data, "after", "kick comp", kick="A3", bass="B2"),
        put(data, "manual", kick="A3", bass="B2"),  # no name: it served as the next edit's "before"
        put(data, "after", "kick louder", kick="A4", bass="B2"),
        put(data, "after", "undo: kick louder", kick="A3", bass="B2"),
        put(data, "check", kick="A3", bass="B3"),  # the latest state
    ]


@pytest.fixture
def history(tmp_path) -> tuple[Path, list[str]]:
    data = tmp_path / ".reamix"
    return data, build_history(data)


@pytest.fixture
def history_song(song) -> Path:
    """The song with real snapshots instead of the stand-in files."""
    (song / "snapshots" / "20261203-110000-00001-before.json").unlink()
    (song / "chunks" / "0a1b.rtrack").unlink()
    build_history(song)
    return song


def stored(data: Path) -> tuple[list[str], set[str]]:
    """Snapshot ids, and the track states in chunks/ (each with its .params next to it)."""
    chunks = data / "chunks"
    states = {p.stem for p in chunks.glob("*.rtrack")}
    assert states == {p.stem for p in chunks.glob("*.params")}
    return [p.stem for p in store.snapshots(data)], states


def test_prune_keeps_named_snapshots_the_newest_edits_and_the_latest_state(history):
    data, ids = history
    gone = [ids[i] for i in (1, 2, 3, 4, 5, 6)]
    size = sum((data / "snapshots" / f"{i}.json").stat().st_size for i in gone)
    size += sum(p.stat().st_size for p in (data / "chunks").glob(f"{sha('A2')}.*"))
    expected = {"snapshots": 11, "removed": 6, "named": 1, "edits": 4, "chunks": 1, "bytes": size}

    assert store.prune(data, 2, dry_run=True) == expected
    assert stored(data)[0] == ids
    assert store.prune(data, 2) == expected
    # The two newest edits with the state each was compared with (for "kick louder", the unnamed
    # snapshot taken right before it), the stage snapshot, the latest state.
    assert stored(data) == ([ids[i] for i in (0, 7, 8, 9, 10)], {sha(c) for c in ("A1", "B1", "A3", "A4", "B2", "B3")})
    assert store.prune(data, 2)["removed"] == 0

    # Numbers go on from the last snapshot: a new one sorts last even though the count went down.
    new = put(data, "after", "kick quieter", kick="A5", bass="B3")
    assert stored(data)[0][-1] == new and int(new.split("-")[2]) == int(ids[-1].split("-")[2]) + 1


def test_prune_to_nothing_keeps_the_stage_and_the_latest_state(history):
    data, ids = history
    unreadable = data / "snapshots" / "20261201-000000-00000-after.json"
    unreadable.write_text("{", encoding="utf-8")
    done = store.prune(data, 0)
    assert done["removed"] == 9 and done["chunks"] == 3
    assert stored(data) == ([unreadable.stem, ids[0], ids[10]], {sha(c) for c in ("A1", "B1", "A3", "B3")})


def test_clean_snapshots(history_song, capsys):
    data = history_song
    before = cli.tree_size(data)
    freed = store.prune(data, 2, dry_run=True)["bytes"]
    assert cli.main(["clean", "--snapshots", "--keep", "2", "--dry-run"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"would remove 6 of 11 snapshots and 1 track state ({fmt.size(freed)}): kept 1 named, the newest 2 of 4 edits and the latest state",
        f"would free {fmt.size(freed)} · kept {fmt.size(before - freed)}: renders and caches, named snapshots, the newest 2 edits, "
        "the edit log, layouts and rides",
    ]
    assert len(store.snapshots(data)) == 11

    assert cli.main(["clean", "--snapshots", "--keep", "2"]) == 0
    assert capsys.readouterr().out.splitlines()[0].startswith("removed 6 of 11 snapshots and 1 track state")
    assert len(store.snapshots(data)) == 5 and cli.tree_size(data) == before - freed
    assert files(data) >= set(CACHE_FILES) | set(KEPT_FILES) - {"snapshots/20261203-110000-00001-before.json", "chunks/0a1b.rtrack"}

    assert cli.main(["clean", "--snapshots", "--keep", "2"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "no snapshots to remove: 5 snapshots, 1 named, 2 edits (the newest 2 are kept)"


def test_clean_all_removes_caches_and_old_snapshots_and_keeps_the_log(history_song, capsys):
    data = history_song
    freed = store.prune(data, cli.SNAPSHOTS_KEPT, dry_run=True)["bytes"]
    assert cli.main(["clean", "--all"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[:4] == [
        "removed reaper/.reamix/renders/ (5 KB)",
        "removed reaper/.reamix/analysis/ (100 B)",
        "removed reaper/.reamix/groove/ (50 B)",
        "removed reaper/.reamix/reference/ (10 B)",
    ]
    # 4 edits, fewer than 20: only the analysis and the change by hand between them go.
    assert out[4] == f"removed 2 of 11 snapshots and 0 track states ({fmt.size(freed)}): kept 1 named, the newest 4 of 4 edits and the latest state"
    assert out[5].endswith(": named snapshots, the newest 20 edits, the edit log, layouts and rides")
    assert not any((data / name).exists() for name in cli.CACHES)
    for name in ("edits.tsv", "multitrack/layout.txt", "import/song/report.json", "rides/20261203-1-5.tsv"):
        assert (data / name).is_file()


def test_keep_goes_with_snapshots(song, capsys):
    assert cli.main(["clean", "--keep", "5"]) == 1
    assert capsys.readouterr().err.strip() == "--keep goes with --snapshots or --all"
    with pytest.raises(SystemExit):
        cli.main(["clean", "--snapshots", "--keep", "-1"])
    assert files(song) == set(CACHE_FILES) | set(KEPT_FILES)


def test_pruned_snapshots_still_serve_changes_undo_and_a_return_to_a_stage(fake, capsys, tmp_path):
    """After pruning, reamix changes and the next edit compare with the latest state, undo works, and the
    stage snapshot's chunks bring a track back with rx.restore_track, as the skill does."""
    data = tmp_path / "song" / ".reamix"
    assert cli.main(["snapshot", "stage 3 done"]) == 0
    stage = store.latest(data)
    for db in (-1, -2, -3, -4):
        assert cli.main(["do", f"kick {db} dB", f'rx.track_set("Kick", {{vol_db = {db}}})']) == 0
    assert cli.main(["clean", "--snapshots", "--keep", "1"]) == 0
    kept = [(r["kind"], r["label"]) for r in map(store.load, store.snapshots(data))]
    assert kept == [("manual", "stage 3 done"), ("after", "kick -3 dB"), ("after", "kick -4 dB")]
    capsys.readouterr()

    assert cli.main(["changes"]) == 0
    assert capsys.readouterr().out.startswith("no changes since ")
    assert cli.main(["undo"]) == 0
    assert cli.main(["changes"]) == 0
    assert capsys.readouterr().out.splitlines() == ["undone: reamix: kick -4 dB", f"no changes since {store.latest(data)['id']}"]

    kick = next(t for t in stage["tracks"] if t["name"] == "Kick")
    chunk = data / "chunks" / f"{kick['sha']}.rtrack"
    assert cli.main(["do", "kick as at stage 3", f"rx.restore_track('Kick', {client.lua_string(str(chunk))})"]) == 0
    assert capsys.readouterr().out.splitlines() == ["changed:", "  2 Kick: vol -3.0 → +0.0dB"]
    assert client.call('return rx.track_info("Kick").vol') == 1
    assert len((data / "edits.tsv").read_text(encoding="utf-8").splitlines()) == 6  # the log keeps every edit
