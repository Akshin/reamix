"""State snapshots in the song folder: .reamix/chunks (track states by hash, with plugin
parameter values next to them) and .reamix/snapshots (what each snapshot contained).
Identical states are stored once; prune() removes the snapshots of older edits and the chunks
no snapshot needs any more."""

import fcntl
import hashlib
import json
import math
import shutil
import time
from contextlib import contextmanager
from pathlib import Path

from . import fmt, paths


def data_dir(project_path: str) -> Path:
    return Path(project_path).parent / paths.TRACK_DATA


def staging(data: Path) -> Path:
    return data / "staging" / time.strftime("%Y%m%d-%H%M%S")


@contextmanager
def locked(data: Path):
    """One process at a time writes the store or prunes it: pruning must not take a chunk that a
    snapshot being written is about to reference."""
    data.mkdir(parents=True, exist_ok=True)
    with open(data / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def ingest(result: dict, data: Path, kind: str, label: str) -> dict:
    """Moves a snapshot the bridge left in a folder into the store. Returns the snapshot record."""
    with locked(data):
        return _ingest(result, data, kind, label)


def _ingest(result: dict, data: Path, kind: str, label: str) -> dict:
    src = Path(result["dir"])
    chunks = data / "chunks"
    chunks.mkdir(parents=True, exist_ok=True)
    tracks = []
    for t in result["tracks"]:
        file = src / t["file"]
        sha = hashlib.sha1(file.read_bytes()).hexdigest()
        target = chunks / f"{sha}.rtrack"
        if target.exists():
            file.unlink()
        else:
            file.rename(target)
        params = file.with_suffix(".params")
        if params.exists() and not target.with_suffix(".params").exists():
            params.rename(target.with_suffix(".params"))
        tracks.append({"n": t["n"], "guid": t["guid"], "name": t["name"], "sha": sha, "bytes": t["bytes"]})
    out = data / "snapshots"
    out.mkdir(exist_ok=True)
    # The sequence number tells apart "before" and "after" snapshots taken in the same second. It follows
    # the last snapshot's, not the count: after pruning the count goes down.
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{next_number(data):05d}-{kind}"
    record = {
        "id": name,
        "kind": kind,
        "label": label,
        "rev": result["rev"],
        "tracks": tracks,
        "skeleton": json.loads((src / "skeleton.json").read_text(errors="replace")),
    }
    (out / f"{name}.json").write_text(json.dumps(record, ensure_ascii=False))
    shutil.rmtree(src)
    return record


def cleanup_staging(data: Path) -> None:
    root = data / "staging"
    if root.is_dir() and not any(p.is_file() for p in root.rglob("*")):
        shutil.rmtree(root)


def snapshots(data: Path) -> list[Path]:
    return sorted((data / "snapshots").glob("*.json"))


def next_number(data: Path) -> int:
    files = snapshots(data)
    try:
        return int(files[-1].name.split("-")[2]) + 1
    except (IndexError, ValueError):
        return len(files) + 1


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def latest(data: Path) -> dict | None:
    files = snapshots(data)
    return load(files[-1]) if files else None


def named(record: dict) -> bool:
    """A snapshot someone gave a name: reamix snapshot "<label>", the stage snapshots of the skill."""
    return record.get("kind") == "manual" and bool(str(record.get("label") or "").strip())


def prune(data: Path, keep: int, dry_run: bool = False) -> dict:
    """Removes the snapshots nothing needs, then the chunks no remaining snapshot refers to.

    Kept: named snapshots; the newest `keep` edits (an "after" snapshot, an undo's included) together
    with the snapshot right before each of them — the state the edit was compared with, its "before"
    or the snapshot that served as one; the latest snapshot, which reamix changes and the next edit
    compare with. A file that cannot be read stays. The edit log is not touched: lines of removed
    snapshots keep their ids. Returns counts and the bytes freed."""

    def run() -> dict:
        files = snapshots(data)
        records: dict[Path, dict | None] = {}
        for path in files:
            try:
                records[path] = load(path)
            except (OSError, ValueError):
                records[path] = None
        kept = {path for path, record in records.items() if record is None or named(record)}
        if files:
            kept.add(files[-1])
        edits = [i for i, path in enumerate(files) if records[path] and records[path].get("kind") == "after"]
        for i in edits[max(0, len(edits) - keep):]:
            kept.update(files[max(0, i - 1) : i + 1])
        removed = [path for path in files if path not in kept]

        needed = {t["sha"] for path in kept if records[path] for t in records[path].get("tracks", [])}
        chunks = data / "chunks"
        stale = [p for p in (chunks.iterdir() if chunks.is_dir() else []) if p.suffix in (".rtrack", ".params") and p.stem not in needed]
        freed = sum(p.stat().st_size for p in removed + stale)
        if not dry_run:
            for path in removed + stale:  # snapshots first: one left behind still finds its chunks
                path.unlink(missing_ok=True)
        return {
            "snapshots": len(files),
            "removed": len(removed),
            "named": sum(1 for r in records.values() if r is not None and named(r)),
            "edits": len(edits),
            "chunks": len({p.stem for p in stale}),  # track states: a chunk and its parameter values
            "bytes": freed,
        }

    if dry_run:
        return run()
    with locked(data):
        return run()


def log_edit(data: Path, label: str, before: dict | None, after: dict | None) -> None:
    """An edit log line: when, what, snapshots before and after (if taken)."""
    data.mkdir(exist_ok=True)
    stamp = after["id"] if after else time.strftime("%Y%m%d-%H%M%S")
    line = "\t".join([stamp, label, before["id"] if before else "", str(after["rev"]) if after else ""])
    with open(data / "edits.tsv", "a") as f:
        f.write(line + "\n")


# ── Comparing snapshots ──────────────────────────────────────────────────────


def _track_changes(old: dict, new: dict) -> list[str]:
    out = []
    if old["name"] != new["name"]:
        out.append(f"name \"{old['name']}\" → \"{new['name']}\"")
    if abs(old["vol"] - new["vol"]) > 1e-6:
        out.append(f"vol {fmt.db(old['vol'])} → {fmt.db(new['vol'])}dB")
    if abs(old["pan"] - new["pan"]) > 1e-6:
        out.append(f"pan {fmt.pan(old['pan'])} → {fmt.pan(new['pan'])}")
    for key in ("mute", "solo", "phase", "main_send", "channels", "width"):
        if old[key] != new[key]:
            out.append(f"{key} {old[key]} → {new[key]}")

    # Snapshots taken before the offset existed don't have it: there it is zero.
    if abs(old.get("offset_ms", 0) - new.get("offset_ms", 0)) > 1e-6:
        out.append(f"offset {old.get('offset_ms', 0):+g} → {new.get('offset_ms', 0):+g} ms")

    old_fx = {fx["guid"]: fx for fx in old["fx"]}
    new_fx = {fx["guid"]: fx for fx in new["fx"]}
    for guid, fx in new_fx.items():
        if guid not in old_fx:
            out.append(f"+fx {fx['i']} {fmt.fx_short(fx['name'])}")
        else:
            was = old_fx[guid]
            if fmt.fx_label(was) != fmt.fx_label(fx):
                out.append(f"fx {fmt.fx_label(was)} → {fmt.fx_label(fx)}")
            if was.get("preset") != fx.get("preset"):
                out.append(f"fx {fmt.fx_short(fx['name'])}: preset \"{fx.get('preset') or ''}\"")
    for guid, fx in old_fx.items():
        if guid not in new_fx:
            out.append(f"-fx {fmt.fx_short(fx['name'])}")
    kept_old = [g for g in old_fx if g in new_fx]
    kept_new = [g for g in new_fx if g in old_fx]
    if kept_old != kept_new:
        out.append("FX order changed")

    def send_key(s):
        # The receiver's number changes when tracks are reordered, its GUID does not.
        return s.get("dest_guid") or s.get("dest", s["dest_name"]), s.get("dst_chan", 0)

    old_sends = {send_key(s): s for s in old["sends"]}
    new_sends = {send_key(s): s for s in new["sends"]}
    for key, s in new_sends.items():
        was = old_sends.get(key)
        if was is None:
            out.append(f"+send -> {s['dest_name']} {fmt.db(s['vol'])}dB")
        elif abs(was["vol"] - s["vol"]) > 1e-6 or was["mute"] != s["mute"] or was["mode"] != s["mode"]:
            out.append(f"send -> {s['dest_name']} {fmt.db(was['vol'])} → {fmt.db(s['vol'])}dB" + (" mute" if s["mute"] else ""))
    for key, s in old_sends.items():
        if key not in new_sends:
            out.append(f"-send -> {s['dest_name']}")

    old_env = {e["name"]: e for e in old["envelopes"]}
    new_env = {e["name"]: e for e in new["envelopes"]}
    for name, e in new_env.items():
        was = old_env.get(name)
        if was is None:
            out.append(f"+env {name}({e['points']})")
        elif was["points"] != e["points"] or was["active"] != e["active"]:
            out.append(f"env {name} {was['points']} → {e['points']} points")
    for name in old_env:
        if name not in new_env:
            out.append(f"-env {name}")

    def extent(t):
        return t["items"], t.get("items_start"), t.get("items_end")

    if extent(old) != extent(new):
        out.append(f"items {old['items']} → {new['items']}")
    return out


def _params(data: Path, sha: str) -> dict[str, list[float | None]]:
    """Plugin parameter values of the track in this state: plugin GUID → numbers in the
    parameter's native units; None means the parameter is automated."""
    path = data / "chunks" / f"{sha}.params"
    if not path.is_file():
        return {}
    rows = (line.split("\t") for line in path.read_text().splitlines())
    return {row[0]: [None if v == "~" else float(v) for v in row[1].split()] for row in rows if len(row) == 2}


def param_moves(data: Path, old: dict, new: dict) -> dict[str, dict[str, list[tuple[int, float, float]]]]:
    """Plugin parameters that moved between snapshots: track → plugin → (index, was, now).
    Automated parameters don't count: the envelope moves them."""
    was = {t["guid"]: t["sha"] for t in old["tracks"]}
    moves = {}
    for t in new["tracks"]:
        sha = was.get(t["guid"])
        if sha is None or sha == t["sha"]:
            continue
        before, after = _params(data, sha), _params(data, t["sha"])
        per_fx = {}
        for fx, now in after.items():
            moved = [
                (p, a, b) for p, (a, b) in enumerate(zip(before.get(fx, []), now))
                if a is not None and b is not None and math.isfinite(a) and math.isfinite(b)
                and abs(a - b) > 1e-6 * max(1.0, abs(a), abs(b))
            ]
            if moved:
                per_fx[fx] = moved
        if per_fx:
            moves[t["guid"]] = per_fx
    return moves


def diff(old: dict, new: dict, params: dict[str, list[str]] | None = None) -> list[str]:
    """What changed between two snapshots, one line per track. params — ready-made lines about
    moved plugin parameters by track GUID (only REAPER knows their names)."""
    lines = []
    op, np_ = old["skeleton"]["project"], new["skeleton"]["project"]
    if op["bpm"] != np_["bpm"]:
        lines.append(f"tempo {op['bpm']:g} → {np_['bpm']:g}")
    if old["skeleton"]["markers"] != new["skeleton"]["markers"]:
        lines.append("markers or regions changed")

    def tracks_of(snap):
        sk = snap["skeleton"]
        sha = {t["guid"]: t["sha"] for t in snap["tracks"]}
        return {t["guid"]: (t, sha.get(t["guid"])) for t in [sk["master"], *sk["tracks"]]}

    old_tracks, new_tracks = tracks_of(old), tracks_of(new)
    for guid, (t, sha) in new_tracks.items():
        title = "MASTER" if t["n"] == 0 else f"{t['n']} {t['name']}"
        if guid not in old_tracks:
            lines.append(f"+track {title}")
            continue
        was, was_sha = old_tracks[guid]
        changes = _track_changes(was, t) + (params or {}).get(guid, [])
        if not changes and sha != was_sha:
            changes = ["internal state (envelopes, items, or plugin state outside its parameters)"]
        if changes:
            lines.append(f"{title}: " + "; ".join(changes))
    for guid, (t, _) in old_tracks.items():
        if guid not in new_tracks:
            lines.append(f"-track {t['n']} {t['name']}")
    order_old = [g for g in old_tracks if g in new_tracks]
    order_new = [g for g in new_tracks if g in old_tracks]
    if order_old != order_new:
        lines.append("track order changed")
    return lines
