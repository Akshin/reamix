"""REAPER project from a multitrack folder: reamix multitrack.

Two steps. Scan: what files are in the folder (length, channels, level, where they play,
spectrum), tempo, time signature and regions from the .als if there is one, and a draft
layout. Build: from the layout Claude has edited together with the user, writes
reaper/<name>.rpp — tracks in folders, files stay where they are. No plugins; REAPER is only
needed to open the project.
"""

import json
import os
import re
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import ableton, client, compat, fmt, paths, rpp

AUDIO = {".wav", ".aif", ".aiff", ".flac", ".mp3", ".ogg"}
# Folders that never hold the multitrack: our project, references, Ableton's own folders.
SKIP_DIRS = {"reaper", "references", "backup", "ableton project info", "ableton folder info"}
REFERENCES = "references"  # where the user puts reference tracks
SILENT_DB = -80.0  # a file peaking below this is empty: the track was switched off
ACTIVE_BELOW_PEAK = 50.0  # dB: this far below the peak counts as a pause
LOW_HZ, HIGH_HZ = 250.0, 4000.0
# Tempo from the audio, when there is no .als: see groove.estimate_tempo.
RHYTHM_BUSES = ("DRUMS", "PERC")  # files the tempo is taken from, found by name
PERCUSSIVE_CREST = 15.0  # dB: without such names, files this percussive
TEMPO_SURE = 0.5  # confidence from which the estimate goes into the layout; below it, "tempo ?" and a guess
# Below TEMPO_SURE but hits this periodic (groove.estimate_tempo's pulse; random hits stay under 0.35):
# a real beat that drifts — played without a click, or the tempo changes.
PULSE_CLEAR = 0.4
OFF_GRID_MS = 20.0  # beats further than this from REAPER's grid lines are worth telling the user
TEMPO_VERSION = 1  # part of the cache key: a changed estimator measures again

# Mix buses in their order down the project, with one muted palette: equal saturation and lightness,
# the hue running warm to cool from drums to effects, so the colors read as one set on a dark theme.
# A bus keeps its color in every song; the tracks inside it take the same one.
BUS_COLORS = {
    "DRUMS": (193, 102, 87),  # brick
    "PERC": (195, 133, 85),  # copper
    "BASS": (189, 157, 76),  # ochre
    "GUITARS": (130, 166, 89),  # sage
    "KEYS": (84, 156, 134),  # sea green
    "SYNTHS": (90, 146, 181),  # steel blue
    "VOCALS": (145, 125, 191),  # lavender
    "FX": (178, 118, 166),  # mauve
    "SENDS": (112, 125, 143),  # slate
}
# Folders that are none of the buses, in order: the same saturation and lightness, other hues.
EXTRA_COLORS = [(97, 158, 105), (83, 155, 162), (116, 124, 180), (182, 114, 136)]
NEUTRAL = (156, 145, 129)  # a top-level track that names no bus
# Words in a name that point to a bus. Checked bus by bus in this order (a synth bass is a bass, a
# vocal effect is a vocal); a word matches by its start, two-letter ones only whole.
BUS_WORDS = {
    "SENDS": ("SEND", "RETURN", "AUX"),
    "VOCALS": ("VOC", "VOX", "BV", "BVS", "BACKS", "ADLIB", "CHOIR", "HARMON"),
    "BASS": ("BASS", "SUB", "808"),
    "DRUMS": ("DRUM", "KICK", "SNARE", "TOM", "HAT", "HH", "OH", "OVERHEAD", "CYMBAL"),
    "PERC": ("PERC", "SHAKER", "TAMB", "CONGA", "BONGO", "CLAP"),
    "GUITARS": ("GUIT", "GTR"),
    "KEYS": ("KEY", "PIANO", "PNO", "ORGAN", "RHODES", "EP", "WURLI"),
    "SYNTHS": ("SYNTH", "PAD", "ARP", "PLUCK"),
    "FX": ("FX", "SFX", "RISER", "IMPACT"),
}
# The bus for return tracks: last in the project, it holds the shared reverbs and delays that the
# tracks reach through sends. In the layout its lines are return names without a file.
SENDS = "SENDS"
DEFAULT_RETURNS = ["Verb Short", "Verb Long", "Delay"]

# Legacy: layouts written by older versions use Russian keywords; they must still parse.
LEGACY_KEYWORDS = {"темп": "tempo", "размер": "timesig", "регион": "region"}
KEYWORDS = {"tempo": "tempo", "timesig": "timesig", "region": "region", **LEGACY_KEYWORDS}


class MultitrackError(client.BridgeError):
    """An error the CLI shows as a single line."""


# ── Scan ─────────────────────────────────────────────────────────────────────


def find_files(folder: Path) -> list[Path]:
    """Multitrack audio files, relative to the folder. Samples/ is skipped only in an Ableton project folder."""
    skip = set(SKIP_DIRS)
    if any(folder.glob("*.als")):
        skip.add("samples")
    found = []

    def walk(directory: Path, top: bool):
        for entry in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                if not (top and entry.name.lower() in skip):
                    walk(entry, False)
            elif entry.suffix.lower() in AUDIO:
                found.append(entry.relative_to(folder))

    walk(folder, True)
    return found


def measure(path: Path) -> dict:
    """What we need to know about a file to tell what track it is without listening to it."""
    import numpy as np
    import soundfile
    from scipy import signal

    data, sr = soundfile.read(str(path), dtype="float32", always_2d=True)
    seconds = len(data) / sr
    info = {"seconds": seconds, "sr": sr, "channels": data.shape[1]}
    peak = float(np.max(np.abs(data))) if len(data) else 0.0
    info["peak_db"] = float(20 * np.log10(peak)) if peak > 0 else -200.0
    if info["peak_db"] < SILENT_DB:
        return info | {"silent": True}

    mono = data.mean(axis=1)
    rms = float(np.sqrt(np.mean(mono**2)))
    info["rms_db"] = float(20 * np.log10(max(rms, 1e-10)))
    info["crest"] = info["peak_db"] - info["rms_db"]  # high: percussive; low: steady sound
    # Stereo with identical channels is a mono source.
    info["dual_mono"] = bool(data.shape[1] >= 2 and float(np.max(np.abs(data[:, 0] - data[:, 1]))) < peak * 1e-3)

    step = max(int(sr * 0.1), 1)
    frames = np.sqrt(np.mean(mono[: len(mono) // step * step].reshape(-1, step) ** 2, axis=1)) if len(mono) >= step else np.array([rms])
    active = np.nonzero(20 * np.log10(np.maximum(frames, 1e-10)) > info["peak_db"] - ACTIVE_BELOW_PEAK)[0]
    info["start"] = float(active[0] * 0.1) if len(active) else 0.0
    info["end"] = min(float((active[-1] + 1) * 0.1), seconds) if len(active) else seconds
    info["active_share"] = len(active) / max(len(frames), 1)

    freqs, power = signal.welch(mono, sr, nperseg=min(8192, len(mono)))
    total = float(power.sum()) or 1.0
    info["low"] = float(power[freqs < LOW_HZ].sum()) / total
    info["high"] = float(power[freqs >= HIGH_HZ].sum()) / total
    return info


def clean_name(stem: str, prefix: str) -> str:
    """Track name from the file name, without the shared prefix (Ableton's export puts the project name there)."""
    name = stem[len(prefix):] if prefix and stem.startswith(prefix) and len(stem) > len(prefix) else stem
    return name.strip(" -_") or stem


def common_prefix(stems: list[str]) -> str:
    """Prefix up to a word boundary shared by almost all names: "Song KICK", "Song SNARE" → "Song ".
    A couple of stray files in the folder do not matter: four names out of five are enough."""
    counts: dict[str, int] = {}
    for stem in stems:
        for m in re.finditer(r"[ _-]+", stem):
            counts[stem[: m.end()]] = counts.get(stem[: m.end()], 0) + 1
    shared = [p for p, n in counts.items() if n >= 2 and n >= 0.8 * len(stems)]
    return max(shared, key=len, default="")


def read_als(folder: Path) -> dict | None:
    """Tempo, time signature, regions and track groups from the Ableton project, if it is in the folder."""
    files = sorted(folder.glob("*.als"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return None
    try:
        project = ableton.load(files[0])
    except ableton.AlsError as e:
        return {"file": files[0].name, "error": str(e)}
    master = project.master
    tempo_id = next((tid for tid, t in master.targets.items() if t == ("tempo",)), None)
    values = [p.value for p in master.automation.get(tempo_id, [])] or [project.tempo]
    bpm = round(values[0], 3)
    by_id = {t.id: t for t in project.tracks}

    def group_path(track: ableton.Track) -> list[str]:
        out = []
        while track.group in by_id:
            track = by_id[track.group]
            out.insert(0, track.name)
        return out

    beats = [(beat, name) for beat, name in project.locators if beat >= 0]
    return {
        "file": files[0].name, "others": [f.name for f in files[1:]], "live": project.creator,
        "tempo": bpm, "tempo_changes": len({round(v, 3) for v in values}) > 1, "timesig": list(project.timesig),
        # An Ableton locator is a point; a region runs from it to the next locator.
        "locators": [{"time": beat * 60 / bpm, "name": name} for beat, name in beats],
        "tracks": [{"name": t.name, "kind": t.kind, "groups": group_path(t), "on": t.on} for t in project.tracks + project.returns],
    }


def rhythm_files(files: list[dict]) -> tuple[str, list[dict]]:
    """Files the tempo is taken from: drums and percussion by name (the track's or its folder's),
    else files that sound percussive, else all of them. Returns what they are and the files."""
    usable = good(files)
    named = [f for f in usable if bus_of(f["name"]) in RHYTHM_BUSES or bus_of(" ".join(PurePosixPath(f["path"]).parts[:-1])) in RHYTHM_BUSES]
    if named:
        return "drums", named
    hard = [f for f in usable if f.get("crest", 0) >= PERCUSSIVE_CREST]
    return ("percussive", hard) if hard else ("all", usable)


def file_hits(path: Path):
    """Hits of a file (groove.onsets) and the strength of each: the file's peak just after the hit,
    so a loud kick counts for more than a quiet shaker, as in the mix."""
    import numpy as np
    import soundfile

    from . import groove
    from .analysis import Audio

    data, sr = soundfile.read(str(path), dtype="float32", always_2d=True)
    t = groove.onsets(Audio(data, sr))["t"]
    loud = np.abs(data).max(axis=1)
    window = int(groove.PEAK_WINDOW * sr)
    w = np.array([loud[int(s * sr) : int(s * sr) + window].max(initial=0.0) for s in t])
    return t, w


def estimate_tempo(folder: Path, files: list[dict]) -> dict:
    """Tempo from the audio (groove.estimate_tempo) over the rhythm files. bpm is None when there is no
    steady beat to find; source says which files were used."""
    import numpy as np

    from . import groove

    source, chosen = rhythm_files(files)
    out = {"bpm": None, "source": source, "files": len(chosen)}
    if not chosen:
        return out
    hits = []
    for f in chosen:
        try:
            hits.append(file_hits(folder / f["path"]))
        except Exception:  # read once by measure already; a file that fails now just does not count
            continue
    if not hits:
        return out
    t = np.concatenate([h[0] for h in hits])
    w = np.concatenate([h[1] for h in hits])
    found = groove.estimate_tempo(t, w, max(f["seconds"] for f in chosen))
    return out | (found or {})


def scan(folder: Path) -> dict:
    files = find_files(folder)
    if not files:
        raise MultitrackError(f"no audio files in the folder: {folder}")
    data = folder / "reaper" / paths.TRACK_DATA / "multitrack"
    data.mkdir(parents=True, exist_ok=True)
    cache_file = data / "scan.json"
    try:
        previous = json.loads(cache_file.read_text(encoding="utf-8"))
        cache = {f["path"]: f for f in previous["files"]}
    except (OSError, ValueError, KeyError, TypeError):
        previous, cache = {}, {}

    prefix = common_prefix([f.stem for f in files])
    out = []
    for rel in files:
        stat = (folder / rel).stat()
        stamp = [stat.st_size, int(stat.st_mtime)]
        path = rel.as_posix()  # gtr/Song GTR.wav on Windows too: the layout names files this way
        entry = cache.get(path)
        if not entry or entry.get("stamp") != stamp:
            try:
                entry = measure(folder / rel)
            except Exception as e:  # libsndfile words the reason differently for each format
                entry = {"unreadable": str(e)[:120]}
            entry |= {"path": path, "stamp": stamp}
        entry.pop("als", None)
        entry["name"] = clean_name(rel.stem, prefix)
        out.append(entry)

    als = read_als(folder)
    if als and "tracks" in als:
        names: dict[str, list[dict]] = {}
        for t in als["tracks"]:
            names.setdefault(t["name"].casefold(), []).append(t)
        for entry in out:
            found = names.get(entry["name"].casefold(), [])
            if len(found) == 1:  # same-named tracks cannot be told apart by file name
                entry["als"] = found[0]
    # The .als tempo is exact: the audio is listened to only without it. The estimate is kept until a file changes.
    tempo = None
    if not (als and "tracks" in als):
        key = [TEMPO_VERSION] + [[f["path"], *f["stamp"]] for f in out]
        tempo = previous.get("tempo") if isinstance(previous, dict) else None
        if not isinstance(tempo, dict) or tempo.get("key") != key:
            tempo = estimate_tempo(folder, out) | {"key": key}
    result = {"folder": str(folder), "files": out, "als": als, "tempo": tempo}
    cache_file.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def good(files: list[dict]) -> list[dict]:
    return [f for f in files if not f.get("silent") and not f.get("unreadable")]


def bus_of(name: str) -> str | None:
    """The mix bus a folder or track name points to: DRUMS for "Drums" or "Kick In", None if none."""
    words = re.findall(r"[A-Z0-9]+", name.upper())
    for bus, keys in BUS_WORDS.items():
        if any(w == k or (len(k) > 2 and w.startswith(k)) for w in words for k in keys):
            return bus
    return None


def bus_color(name: str, folder: bool, extra: int) -> tuple[int, int, int]:
    """Color of a top-level row: the bus's color; else, for a folder, the next extra color."""
    bus = bus_of(name)
    if bus:
        return BUS_COLORS[bus]
    return EXTRA_COLORS[extra % len(EXTRA_COLORS)] if folder else NEUTRAL


def tempo_sure(est: dict | None) -> bool:
    """Whether the tempo from the audio is trusted enough to go into the layout."""
    return bool(est) and est.get("bpm") is not None and est.get("confidence", 0) >= TEMPO_SURE


def off_grid(est: dict) -> bool:
    return abs(est.get("offset", 0.0)) > OFF_GRID_MS


def _offset(est: dict) -> str:
    """Where the beats are against the grid: "37 ms after" or "12 ms before"."""
    return f"{abs(est['offset']):.0f} ms {'after' if est['offset'] > 0 else 'before'}"


def _stamp(seconds: float) -> str:
    """Time for the layout: with milliseconds, so a region lands exactly on the beat."""
    return f"{int(seconds // 60)}:{seconds % 60:06.3f}"


def draft(result: dict) -> str:
    """Draft layout: tempo and regions from the .als, tracks grouped by Ableton groups or by subfolders."""
    als = result["als"] if result["als"] and "tracks" in result["als"] else None
    files = good(result["files"])
    length = max((f["seconds"] for f in files), default=0.0)
    lines = [
        '# Project layout. A line without "<-" is a folder; a two-space indent nests it.',
        '# "Name <- file" is a track: the name can be changed, the file cannot. Lines starting with # are ignored.',
    ]
    if als:
        lines.append(f"tempo {als['tempo']:g}")
    else:
        est = result.get("tempo")
        lines.append("# tempo " + tempo_words(est, short=True))
        if tempo_sure(est) and off_grid(est):
            lines.append(f"# the beats land {_offset(est)} REAPER's grid lines: the stems may not start on a bar line")
        lines.append(f"tempo {est['bpm']:g}" if tempo_sure(est) else "tempo ?")
    lines.append(f"timesig {als['timesig'][0]}/{als['timesig'][1]}" if als else "timesig 4/4")
    if als and als["locators"]:
        marks = als["locators"]
        if marks[0]["time"] > 0.5:
            marks = [{"time": 0.0, "name": "start"}] + marks
        for mark, nxt in zip(marks, marks[1:] + [{"time": length}]):
            if nxt["time"] - mark["time"] > 0.05:
                lines.append(f"region {_stamp(mark['time'])} {_stamp(nxt['time'])} {mark['name'] or '?'}")
    lines.append("")

    tree: dict = {}
    for f in files:
        groups = f["als"]["groups"] if f.get("als") else list(PurePosixPath(f["path"]).parts[:-1])
        node = tree
        for g in groups:
            node = node.setdefault(g, {})
        node.setdefault("", []).append(f)

    def emit(node: dict, depth: int):
        for f in node.get("", []):
            lines.append("  " * depth + f"{f['name']} <- {f['path']}")
        for name, child in node.items():
            if name:
                lines.append("  " * depth + name)
                emit(child, depth + 1)

    emit(tree, 0)
    lines += ["", "# Return tracks for shared reverbs and delays: names without a file, no plugins yet."]
    lines += [SENDS] + [f"  {name}" for name in DEFAULT_RETURNS]
    return "\n".join(lines) + "\n"


def _channels(f: dict) -> str:
    if f["channels"] == 1:
        return "mono"
    return "stereo=mono" if f.get("dual_mono") else "stereo" if f["channels"] == 2 else f"{f['channels']} ch"


def tempo_words(est: dict | None, short: bool = False) -> str:
    """What the audio says about the tempo, for the report (and, short, for the layout's comment)."""
    if not est or est.get("bpm") is None:
        return "? — no steady beat in the audio: ask the user"
    kind = {"drums": "drum ", "percussive": "percussive "}.get(est["source"], "")
    used = f"{est['files']} {kind}file{'s' if est['files'] != 1 else ''}"
    sure = f"confidence {est['confidence']:.0%}"
    if tempo_sure(est):
        return f"{est['bpm']:g} estimated from the audio ({used}), {sure}" if short else f"{est['bpm']:g} from the audio ({used}, {sure}) · timesig 4/4 assumed"
    if est.get("pulse", 0) >= PULSE_CLEAR:
        return f"? — a clear beat, but not one steady tempo (about {est['bpm']:g} from {used}, {sure}): played without a click or the tempo changes; ask the user"
    return f"? — best guess from the audio {est['bpm']:g} ({used}, {sure}, too low): ask the user"


def report(result: dict, layout: Path) -> str:
    files, usable = result["files"], good(result["files"])
    length = max((f["seconds"] for f in usable), default=0.0)
    rates = sorted({f["sr"] for f in usable})
    lines = [f"multitrack: {result['folder']} · files {len(files)} · {fmt.clock(length)} · {'/'.join(str(r) for r in rates)} Hz"]
    als = result["als"]
    if als and "error" in als:
        lines.append(f".als: {als['file']} could not be read — {als['error']}; tempo " + tempo_words(result.get("tempo")))
    elif als:
        lines.append(f".als: {als['file']} · tempo {als['tempo']:g} · timesig {als['timesig'][0]}/{als['timesig'][1]} · locators {len(als['locators'])}")
    else:
        lines.append("no .als in the folder: tempo " + tempo_words(result.get("tempo")) + "; no regions")

    width = min(max((len(f["path"]) for f in files), default=10), 46)
    lines.append(f" #  {'file':<{width}}  length  channels      peak    RMS  crest  audible       low/high %" + ("  in Ableton" if als and "tracks" in als else ""))
    for i, f in enumerate(files, 1):
        path = f["path"] if len(f["path"]) <= width else "…" + f["path"][-(width - 1):]
        if f.get("unreadable"):
            lines.append(f"{i:>3} {path:<{width}}  unreadable: {f['unreadable']}")
            continue
        if f.get("silent"):
            lines.append(f"{i:>3} {path:<{width}}  {fmt.clock(f['seconds']):>5}  empty")
            continue
        heard = f"{fmt.clock(f['start'])}–{fmt.clock(f['end'])}"
        origin = ("  " + " › ".join(f["als"]["groups"] + [f["als"]["kind"]]) if f.get("als") else "") if als and "tracks" in als else ""
        lines.append(
            f"{i:>3} {path:<{width}}  {fmt.clock(f['seconds']):>5}  {_channels(f):<11} {f['peak_db']:>6.1f} {f['rms_db']:>6.1f} {f['crest']:>6.1f}  "
            f"{heard:<13} {f['low'] * 100:>3.0f}/{f['high'] * 100:<3.0f}{origin}"
        )

    notes = []
    empty = [f["path"] for f in files if f.get("silent")]
    if empty:
        notes.append(f"empty, left out of the layout ({len(empty)}): " + ", ".join(empty[:8]) + (" …" if len(empty) > 8 else ""))
    broken = [f["path"] for f in files if f.get("unreadable")]
    if broken:
        notes.append(f"unreadable ({len(broken)}): " + ", ".join(broken[:8]))
    hot = [f["path"] for f in usable if f["peak_db"] > 0.05]
    if hot:
        notes.append(f"peak above 0 dBFS ({len(hot)}): " + ", ".join(hot[:6]) + " — not distortion in float files, but headroom is needed")
    if len(rates) > 1:
        notes.append("sample rates differ: " + ", ".join(f"{r} Hz — {sum(f['sr'] == r for f in usable)}" for r in rates))
    odd = [f for f in usable if abs(f["seconds"] - length) > 1.0]
    if odd and len(odd) < len(usable):
        notes.append(f"shorter than the rest ({len(odd)}) — check that they start at the top of the song: " + ", ".join(f"{f['path']} {fmt.clock(f['seconds'])}" for f in odd[:6]))
    if als and als.get("tempo_changes"):
        notes.append("the .als changes tempo during the song — took the initial tempo; the REAPER grid will drift from the recording")
    est = result.get("tempo")
    if tempo_sure(est) and off_grid(est):
        notes.append(
            f"the beats land {_offset(est)} REAPER's grid lines at {est['bpm']:g} bpm — the stems may not start on a bar line;"
            " nothing was shifted: tell the user (the grid, and reamix groove's offsets, are off by this much)"
        )
    if als and als.get("others"):
        notes.append(f"several .als files in the folder — took the newest; others: {', '.join(als['others'])}")
    if notes:
        lines.append("attention:")
        lines += ["  " + n for n in notes]
    lines.append(f"draft layout: {layout}")
    return "\n".join(lines)


# ── Layout ───────────────────────────────────────────────────────────────────


@dataclass
class Layout:
    tempo: float | None = None
    timesig: tuple[int, int] = (4, 4)
    regions: list[tuple[float, float, str]] = field(default_factory=list)
    rows: list[tuple[int, str, str | None]] = field(default_factory=list)  # depth, name, file (None: folder)


def _seconds(text: str) -> float:
    m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", text)
    if not m:
        raise ValueError(text)
    return int(m.group(1) or 0) * 60 + float(m.group(2))


def parse_layout(text: str) -> Layout:
    layout = Layout()
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fail = lambda why: MultitrackError(f'layout, line {n}: {why} — "{raw.strip()}"')  # noqa: E731
        indent = len(line) - len(line.lstrip(" \t"))
        body = line.strip()
        word, _, rest = body.partition(" ")
        key = KEYWORDS.get(word.lower()) if indent == 0 and "<-" not in body else None
        try:
            if key == "tempo":
                layout.tempo = None if rest.strip() == "?" else float(rest.replace(",", "."))
                continue
            if key == "timesig":
                num, den = rest.split("/")
                layout.timesig = (int(num), int(den))
                continue
            if key == "region":
                start, end, *name = rest.split(None, 2)
                layout.regions.append((_seconds(start), _seconds(end), name[0] if name else ""))
                continue
        except ValueError:
            raise fail("cannot parse") from None
        depth = line[:indent].count("\t") + line[:indent].count(" ") // 2
        if "<-" in body:
            name, _, file = body.partition("<-")
            file = file.strip()
            if not file:
                raise fail('no file after "<-"')
            layout.rows.append((depth, name.strip() or PurePosixPath(file.replace("\\", "/")).stem, file))
        else:
            layout.rows.append((depth, body, None))
        parent = next((r for r in reversed(layout.rows[:-1]) if r[0] < depth), None)
        if depth > 0 and (parent is None or parent[0] != depth - 1 or parent[2] is not None):
            raise fail("indent is not under a folder")
    return layout


def assemble(layout: Layout, result: dict, out_dir: Path) -> tuple[rpp.Project, list[str]]:
    """REAPER project from the layout. Returns the project and notes."""
    folder = Path(result["folder"])
    known = {f["path"]: f for f in result["files"]}
    if layout.tempo is None:
        raise MultitrackError('the layout has no tempo ("tempo ?"): ask the user and fill it in')
    used, notes = set(), []
    project = rpp.Project(layout.tempo, layout.timesig, regions=sorted(layout.regions))
    # Kept: tracks, folders with something inside, and return tracks (lines without a file in SENDS).
    rows, top_name = [], ""
    for i, (depth, name, file) in enumerate(layout.rows):
        top_name = name if depth == 0 else top_name
        parent = i + 1 < len(layout.rows) and layout.rows[i + 1][0] > depth
        if file is not None or parent or (depth > 0 and top_name.upper() == SENDS):
            rows.append((depth, name, file))
    if len(rows) < len(layout.rows):
        notes.append("empty folders skipped: " + ", ".join(r[1] for r in layout.rows if r not in rows))
    extra, color, returns = 0, None, []
    for i, (depth, name, file) in enumerate(rows):
        after = rows[i + 1][0] if i + 1 < len(rows) else 0
        if depth == 0:
            folder_row = after > depth
            color = bus_color(name, folder_row, extra)
            extra += folder_row and bus_of(name) is None
        elif file is None and after <= depth:
            returns.append(name)
        track = rpp.Track(name, color, folder=(1, 1) if after > depth else (2, after - depth) if after < depth else (0, 0))
        if file is not None:
            # The scan names files with /; a layout written with \ (by hand on Windows) names the same file.
            path = file if file in known else file.replace("\\", "/")
            info = known.get(path)
            if info is None or not (folder / path).is_file():
                raise MultitrackError(f"file from the layout is not in the folder: {file}")
            if path in used:
                raise MultitrackError(f"file appears twice in the layout: {file}")
            if info.get("silent") or info.get("unreadable"):
                raise MultitrackError(f"file is empty or unreadable, remove it from the layout: {file}")
            used.add(path)
            track.items.append(rpp.Item(0.0, info["seconds"], name, file=compat.relative(folder / path, out_dir)))
        project.tracks.append(track)
    if returns:
        notes.append("return tracks: " + ", ".join(returns))
    left = [f["path"] for f in good(result["files"]) if f["path"] not in used]
    if left:
        notes.append(f"not in the layout ({len(left)}): " + ", ".join(left[:8]) + (" …" if len(left) > 8 else ""))
    if not used:
        raise MultitrackError("the layout has no tracks")
    # The project runs at the stems' rate: otherwise REAPER plays and renders them resampled to the
    # audio device's rate. Mixed rates: the one most files have.
    rates = [known[file]["sr"] for file in used]
    project.srate = max(set(rates), key=lambda rate: (rates.count(rate), rate))
    if len(set(rates)) > 1:
        notes.append(f"sample rates differ: the project runs at {project.srate} Hz, REAPER resamples the other files")
    return project, notes


# ── Command ──────────────────────────────────────────────────────────────────


LAUNCH_WAIT = 90.0  # seconds for REAPER to start and the bridge to come up


# Whether REAPER is running: True, False, or None when the system cannot say. Tests replace it.
reaper_running = compat.reaper_running


def launch_reaper(rpp_path: Path) -> bool:
    """Starts REAPER with the project. macOS: open -a REAPER. Windows: reaper.exe where its installer
    put it, otherwise whatever program .rpp files open with."""
    if not compat.WINDOWS:
        return subprocess.run(["open", "-a", "REAPER", str(rpp_path)], capture_output=True).returncode == 0
    exe = compat.reaper_exe()
    if exe is not None:
        return compat.detach([str(exe), str(rpp_path)], cwd=str(rpp_path.parent))
    try:
        os.startfile(str(rpp_path))
    except OSError:
        return False
    return True


def open_in_reaper(rpp_path: Path, timeout: float) -> tuple[dict | None, str]:
    """Opens and saves the project in REAPER. Returns the bridge response and what happened.

    REAPER is closed: it is launched with this project. It is open with a blank active tab:
    the project goes into it. Another project is in the tab: we leave it alone; the user opens the file.
    """
    load = "local imp = rx.import() "
    path = str(rpp_path).replace("\\", "\\\\").replace('"', '\\"')
    running = reaper_running()
    if running is None:  # the system cannot say: a bridge with a fresh heartbeat runs in a running REAPER
        beat = client.alive()
        running = beat is not None and beat["age"] < client.STALE
    if not running:
        if not launch_reaper(rpp_path):
            return None, "REAPER did not start"
        deadline = time.monotonic() + LAUNCH_WAIT
        while time.monotonic() < deadline:
            beat = client.alive()
            if beat and beat["age"] < 5 and str(beat.get("project", "")).lower() == str(rpp_path).lower():
                try:
                    return client.call(load + f'return imp.settle("{path}", {{}})', project=rpp_path.parent, timeout=max(timeout, 60)), "launched"
                except client.BridgeError:
                    break
            time.sleep(0.5)
        return None, f"REAPER started with the project, but the bridge did not respond — save the project yourself ({compat.shortcut('S')})"
    if client.alive() is None:
        return None, "REAPER is open, but the bridge is not running — open the file yourself (File → Open project) and save it"
    token = uuid.uuid4().hex
    try:
        client.call(load + f'return imp.workbench("{token}")', timeout=timeout)
        return client.call(load + f'return imp.open("{token}", "{path}", {{}})', timeout=max(timeout, 300)), "opened"
    except client.BridgeError:
        return None, "another project is in REAPER's active tab — open a blank tab (File → New project tab) and rerun with --force, or open the file yourself and save it"


def run(args) -> int:
    folder = compat.absolute(Path(args.folder).expanduser())
    if not folder.is_dir():
        raise MultitrackError(f"folder not found: {folder}")
    out_dir = folder / "reaper"
    layout_file = Path(args.layout).expanduser() if args.layout else out_dir / paths.TRACK_DATA / "multitrack" / "layout.txt"
    result = scan(folder)

    if not args.build:
        if args.layout is None and (not layout_file.exists() or args.force):
            layout_file.write_text(draft(result), encoding="utf-8", newline="\n")
        print(report(result, layout_file))
        return 0

    if not layout_file.is_file():
        raise MultitrackError(f"no layout: {layout_file} — run reamix multitrack without --build first")
    rpp_path = out_dir / f"{folder.name}.rpp"
    if rpp_path.exists() and not args.force:
        raise MultitrackError(f"the project already exists: {rpp_path} — it may hold a mix in progress. To overwrite, use --force")
    project, notes = assemble(parse_layout(layout_file.read_text(encoding="utf-8")), result, out_dir)
    rpp_path.write_text(rpp.render(project), encoding="utf-8", newline="\n")
    (folder / REFERENCES).mkdir(exist_ok=True)

    tracks = sum(1 for t in project.tracks if t.items)
    folders = sum(1 for t in project.tracks if t.folder[0] == 1)
    returns = len(project.tracks) - tracks - folders
    print(f"{rpp_path}")
    print(
        f"tracks {tracks} · folders {folders}" + (f" · returns {returns}" if returns else "") + f" · tempo {project.tempo:g} · timesig {project.timesig[0]}/{project.timesig[1]}"
        f" · regions {len(project.regions)}"
    )
    for note in notes:
        print("  " + note)
    print(f"put reference tracks in {folder / REFERENCES}")
    if args.no_open:
        return 0
    opened, how = open_in_reaper(rpp_path, args.timeout)
    if opened:
        where = "REAPER launched, project opened" if how == "launched" else "project opened in REAPER"
        state = "and saved" if opened.get("saved", True) else "but marked as modified — save it"
        print(f"{where} {state}: tracks {opened['tracks']}, items {opened['items']}")
        if opened["offline"]:
            print(f"  REAPER could not open files ({len(list(opened['offline']))}): " + ", ".join(Path(f).name for f in list(opened["offline"])[:6]))
    else:
        print(f"project not opened in REAPER: {how}")
    return 0
