"""reamix command line. Command reference for Claude: skills/reamix/SKILL.md."""

import argparse
import functools
import hashlib
import json
import math
import os
import platform
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from . import cards, client, compat, fmt, paths, plugins, runtime, store

def lua(value) -> str:
    """A Lua literal: a number as is, anything else as a quoted string."""
    return repr(value) if isinstance(value, (int, float)) else client.lua_string(value)


def ref(text: str):
    """A track or plugin reference from the command line: number or name."""
    return int(text) if text.isdigit() else text


def count(text: str) -> int:
    """A number of things for an option: 0 or more."""
    if not text.isdigit():
        raise argparse.ArgumentTypeError(f"not a whole number of 0 or more: {text}")
    return int(text)


def code_arg(text: str) -> str:
    """Lua code, @file or - from the command line: the file's path as path arguments take it (compat.native_path)."""
    return "@" + compat.native_path(text[1:]) if text.startswith("@") else text


def read_code(arg: str) -> str:
    if arg == "-":
        return sys.stdin.read()
    if arg.startswith("@"):
        return Path(arg[1:]).read_text(encoding="utf-8")
    return arg


def track_dir() -> Path:
    """Folder with this song's REAPER project: the current one, or reaper/ inside it for a song built from a multitrack."""
    cwd = compat.absolute(Path.cwd())
    nested = cwd / "reaper"
    has_project = lambda folder: folder.is_dir() and any(p.suffix.lower() == ".rpp" for p in folder.iterdir())  # noqa: E731
    return nested if not has_project(cwd) and has_project(nested) else cwd


def guard(args) -> Path | None:
    """Folder the active REAPER project must be in."""
    return None if args.any_project else track_dir()


def show(value) -> None:
    if value is not None:
        print(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


def project_data(args) -> Path:
    path = client.call("return rx.project().path", project=guard(args), timeout=args.timeout)
    if not path:
        raise client.BridgeError("the project in REAPER is not saved: nowhere to put snapshots")
    return store.data_dir(path)


# ── Commands ─────────────────────────────────────────────────────────────────


def cmd_status(args):
    beat = client.alive()
    if beat is None:
        print(not_running())
        return 1
    try:
        client.call("return true", timeout=3)
        state = "responding"
    except client.BridgeError:
        state = f"not responding, last heartbeat {beat['age']:.0f} s ago"
    print(f"bridge {state} · {beat['project'] or '(project not saved)'} · rev {beat['rev']}")
    if beat.get("version", 1) < client.BRIDGE_VERSION:
        print("an old bridge version is running — reamix reload")


def not_running() -> str:
    """Why the bridge is silent: reamix was never set up here, or REAPER is closed."""
    ok, why = startup_state()
    return "bridge is not running: open REAPER (the bridge starts by itself)" if ok else f"reamix is not set up: {why}"


def cmd_reload(args):
    """Restarts the bridge from its file in ~/.reamix: the new instance displaces the old one."""
    runtime.sync(reload=False)
    client.reload(timeout=args.timeout)
    print("bridge restarted")


def cmd_state(args):
    sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
    print(json.dumps(sk, ensure_ascii=False) if args.json else fmt.skeleton(sk))


def cmd_fx(args):
    if args.fx is None:
        info = client.call(f"return rx.track_info({lua(ref(args.track))})", project=guard(args), timeout=args.timeout)
        for fx in info["fx"]:
            print(f"{fx['i']:>2}  {fmt.fx_label(fx)}  · {fx['name']} · params {fx['params']}" + (f" · preset \"{fx['preset']}\"" if fx.get("preset") else ""))
        return
    match = lua(args.match) if args.match else "nil"
    target = f"{lua(ref(args.track))}, {lua(ref(args.fx))}"
    info = client.call(f"return rx.fx_params({target}, {match})", project=guard(args), timeout=args.timeout)
    if args.match:
        print(fmt.fx_params(info))
        return
    # The plugin's card goes above its parameters; the live names (all of them, before any filtering)
    # are checked against the card's fingerprint.
    card = cards.load(cards.for_fx(info.get("fx_name") or info["name"], info["ident"]))
    names = [p["name"] for p in info["params"]]
    above = cards.brief(card, names) if card else ([] if args.all else [cards.NO_CARD])
    if args.all:
        print(fmt.fx_params(info, above=above))
        return
    # By default only what someone has touched: plugins can have hundreds of parameters.
    defaults = fx_defaults(args, target, info)
    if defaults is None or len(defaults) != info["total"]:
        print(fmt.fx_params(info, " (defaults unknown, showing all)", above))
        return
    info["params"] = [p for p in info["params"] if abs(p["norm"] - defaults[p["p"]]) > 1e-6]
    print(fmt.fx_params(info, f", {len(info['params'])} differ from defaults (all with --all)", above))


TEMP_TRACK_DELAY = 1.0  # s: how long the temporary plugin instance lives before removal


def fx_defaults(args, target: str, info: dict) -> list[float] | None:
    """Default parameter values: read once per plugin, then taken from the defaults cache."""
    # The ident is a file path for VST and CLAP plugins: backslashes on Windows.
    name = re.sub(r"[^A-Za-z0-9.]+", "_", re.split(r"[\\/]", info["ident"])[-1]) or "unknown"
    cache = paths.DEFAULTS / f"{name}.json"
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))["norms"]
    try:
        found = client.call(f"return rx.fx_defaults({target})", project=guard(args), timeout=max(args.timeout, 60))
    except client.BridgeError:
        found = None
    # The temporary track with the clean instance is removed by a separate request, and not at once:
    # a plugin deleted in the same call that created it can crash REAPER (docs/DECISIONS.md).
    time.sleep(TEMP_TRACK_DELAY)
    try:
        client.call("return rx.temp_cleanup()", project=guard(args), timeout=args.timeout)
    except client.BridgeError as e:
        print(f"warning: temporary track \"reamix temp\" not removed: {e}", file=sys.stderr)
    if found is None:
        return None
    paths.DEFAULTS.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
    return found["norms"]


def cmd_eval(args):
    show(client.call(read_code(args.code), project=guard(args), timeout=args.timeout))


def apply_edit(args, data: Path, label: str, code: str, snapshot: bool = True):
    """An edit as one undo block with snapshots before and after. Returns the result and the change list."""
    snap = store.staging(data) if snapshot else None
    resp = client.request(code, undo=label, project=guard(args), snap=snap, timeout=args.timeout)
    client.warn(resp)
    before = store.latest(data) if snap else None
    if resp.get("snap_before"):
        before = store.ingest(resp["snap_before"], data, "before", label)
    if not resp.get("ok"):
        if snap:
            store.cleanup_staging(data)
        note = " (edit rolled back)" if resp.get("rolled_back") else ""
        raise client.BridgeError(str(resp.get("error")) + note)
    changes, after = None, None
    if snap:
        after = store.ingest(resp["snap_after"], data, "after", label)
        store.cleanup_staging(data)
        changes = changes_between(args, data, before, after) if before else []
    store.log_edit(data, label, before, after)
    return resp.get("result"), changes


PARAMS_SHOWN = 6  # moved parameters per plugin in the change list


def changes_between(args, data: Path, old: dict, new: dict) -> list[str]:
    """Change list between snapshots; new is the current state: parameter display values
    ("was" and "now", as the plugin writes them) are asked from the live plugin."""
    moves = [(track, fx, moved) for track, per_fx in store.param_moves(data, old, new).items() for fx, moved in per_fx.items()]
    lines: dict[str, list[str]] = {}
    if moves:
        ask = ", ".join(
            f"{{track = {lua(track)}, fx = {lua(fx)}, params = {{"
            + ", ".join(f"{{{p}, {a!r}, {b!r}}}" for p, a, b in moved[:PARAMS_SHOWN]) + "}}"
            for track, fx, moved in moves
        )
        try:
            found = client.call(f"return rx.params_describe({{{ask}}})", project=guard(args), timeout=args.timeout)
        except client.BridgeError:
            found = []  # the edit is already applied: the change list is needed even without parameter names
        for (track, _, moved), entry in zip(moves, found):
            if "name" not in entry:
                continue
            shown = [f"{p['name']} {p['was']} → {p['now']}" for p in entry["params"]]
            more = f" … and {len(moved) - len(shown)} more" if len(moved) > len(shown) else ""
            lines.setdefault(track, []).append(f"fx {entry['i']} {fmt.fx_short(entry['name'])}: " + ", ".join(shown) + more)
    return store.diff(old, new, lines)


def cmd_do(args):
    result, changes = apply_edit(args, project_data(args), args.label, read_code(args.code), not args.no_snapshot)
    show(result)
    if changes is not None:
        print("changed:\n  " + "\n  ".join(changes) if changes else "no changes in state")


def step_history(args, code: str, kind: str) -> str:
    """Undo or redo one history step. The state after it is snapshotted: reamix changes compares with it,
    otherwise the undone (or redone) edit would look like a change made by hand."""
    data = project_data(args)
    snap = store.staging(data)
    resp = client.request(code, project=guard(args), snap=snap, timeout=args.timeout)
    client.warn(resp)
    before = store.ingest(resp["snap_before"], data, "before", kind) if resp.get("snap_before") else None
    if not resp.get("ok"):
        store.cleanup_staging(data)
        raise client.BridgeError(str(resp.get("error")))
    label = resp["result"]
    entry = f"{kind}: {label.removeprefix('reamix: ')}"
    after = store.ingest(resp["snap_after"], data, "after", entry)
    store.cleanup_staging(data)
    # The log is append-only: an undo is a separate entry, not the removal of the edit.
    store.log_edit(data, entry, before, after)
    return label


def cmd_undo(args):
    print(f"undone: {step_history(args, 'return rx.undo_edit(' + ('true' if args.any else '') + ')', 'undo')}")


def cmd_redo(args):
    print(f"redone: {step_history(args, 'return rx.redo_edit()', 'redo')}")


def play_code(sk: dict, args) -> str:
    if not (args.region or args.range):
        return "rx.play()"
    t0, t1 = pick_range(sk, args)
    return f"rx.play({{{t0!r}, {t1!r}}}, {'false' if getattr(args, 'once', False) else 'true'})"


def cmd_ab(args):
    """Toggles the last edit between "before" and "after"; with a range, starts looping it right away."""
    want = lua(args.state) if args.state else "nil"
    code = f"local res = rx.ab({want})"
    if args.region or args.range:
        sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
        code += " " + play_code(sk, args)
    res = client.call(code + " return res", project=guard(args), timeout=args.timeout)
    name = res["label"].removeprefix("reamix: ")
    print(f"now: {'BEFORE the edit' if res['state'] == 'before' else 'AFTER the edit'} \"{name}\"")
    if res["state"] == "before":
        print("while \"before\" is on, edits are blocked: reamix ab after to keep the edit, reamix undo to undo it")


def cmd_play(args):
    sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout) if (args.region or args.range) else {}
    client.call(play_code(sk, args), project=guard(args), timeout=args.timeout)
    print("playing" + (f", looping {args.region or args.range}" if (args.region or args.range) and not args.once else ""))


def cmd_stop(args):
    client.call("rx.stop()", project=guard(args), timeout=args.timeout)
    print("stopped")


def take_snapshot(args, kind: str, label: str) -> tuple[Path, dict]:
    data = project_data(args)
    result = client.call(f"return rx.snapshot({lua(str(store.staging(data) / kind))})", project=guard(args), timeout=args.timeout)
    record = store.ingest(result, data, kind, label)
    store.cleanup_staging(data)
    return data, record


def cmd_snapshot(args):
    _, record = take_snapshot(args, "manual", args.label)
    size = sum(t["bytes"] for t in record["tracks"])
    print(f"snapshot {record['id']} · tracks {len(record['tracks'])} · {size / 1e3:.0f} KB")


def cmd_changes(args):
    data = project_data(args)
    previous = store.latest(data)
    if previous is None:
        print("no snapshots yet: nothing to compare with")
        return
    if client.call("return rx.project().rev", project=guard(args), timeout=args.timeout) == previous["rev"]:
        print(f"no changes since {previous['id']}")
        return
    _, now = take_snapshot(args, "check", "")
    changes = changes_between(args, data, previous, now)
    print(f"since {previous['id']}:\n  " + "\n  ".join(changes) if changes else "no changes in track state")


def pick_tracks(sk: dict, spec: str | None) -> list[dict]:
    """Tracks for stems: top-level ones by default, "all" for all, otherwise a list of numbers and names."""
    tracks = sk["tracks"]
    if spec is None:
        return [t for t in tracks if t["depth"] == 0]
    if spec == "all":
        return tracks
    chosen = []
    for item in (part.strip() for part in spec.split(",")):
        if item.isdigit():
            found = [t for t in tracks if t["n"] == int(item)]
        else:
            found = [t for t in tracks if t["name"] == item] or [t for t in tracks if item.lower() in t["name"].lower()]
        if len(found) != 1:
            raise client.BridgeError(f"track \"{item}\": {len(found)} found")
        chosen += found
    return chosen


def parse_span(text: str) -> tuple[float, float]:
    """A range "start-end": in seconds (16-32) or minutes (1:04-1:36.5)."""
    m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)-(?:(\d+):)?(\d+(?:\.\d+)?)", text.strip())
    if not m:
        raise client.BridgeError(f"a range is start-end, in seconds or minutes: 16-32, 1:04-1:36 (got \"{text}\")")
    a, b = int(m.group(1) or 0) * 60 + float(m.group(2)), int(m.group(3) or 0) * 60 + float(m.group(4))
    if b <= a:
        raise client.BridgeError(f"range end is not after its start: {text}")
    return a, b


def pick_range(sk: dict, args) -> tuple[float, float]:
    if args.range:
        return parse_span(args.range)
    if args.region:
        regions = [m for m in sk["markers"] if m["region"]]
        found = [m for m in regions if str(m["n"]) == args.region] or [m for m in regions if args.region.lower() in m["name"].lower()]
        if not found:
            raise client.BridgeError(f"no region \"{args.region}\"")
        return found[0]["pos"], found[0]["end"]
    return 0.0, sk["project"]["length"]


def unrelated_pairs(sk: dict, label: dict) -> set[frozenset]:
    """Track pairs whose overlap is not a conflict: a folder and its tracks, a send and its receiver."""
    skip, parents = set(), []
    for t in sk["tracks"]:
        del parents[t["depth"]:]
        skip |= {frozenset((label[p], label[t["n"]])) for p in parents if p in label and t["n"] in label}
        parents.append(t["n"])
        for send in t["sends"]:
            if send.get("dest") in label and t["n"] in label:
                skip.add(frozenset((label[t["n"]], label[send["dest"]])))
    return skip


def bus_gains(sk: dict) -> dict[int, float]:
    """How many dB buses move a track on its way into the mix: its stem is taken before them. A bus
    is a folder, or a track the track is sent to instead of the master. Only bus faders and the send
    level count: processing on the bus and its automation are not part of the correction."""
    by_n = {t["n"]: t for t in sk["tracks"]}
    parent, stack = {}, []
    for t in sk["tracks"]:
        del stack[t["depth"]:]
        if stack:
            parent[t["n"]] = stack[-1]
        stack.append(t["n"])

    def db(gain: float) -> float:
        return 20 * math.log10(max(gain, 1e-6))

    def onward(n: int, seen: tuple = ()) -> float:
        t = by_n[n]
        if n in seen:
            return 0.0
        if t["main_send"]:
            up = parent.get(n)
            return 0.0 if up is None else db(by_n[up]["vol"]) + onward(up, seen + (n,))
        sends = [s for s in t["sends"] if s.get("dst_chan", 0) < 2 and not s["mute"] and s.get("dest") in by_n]
        if len(sends) != 1:
            return 0.0
        return db(sends[0]["vol"]) + db(by_n[sends[0]["dest"]]["vol"]) + onward(sends[0]["dest"], seen + (n,))

    return {n: gain for n in by_n if abs(gain := onward(n)) >= 0.05}


def prune_renders(data: Path, keep: int = 2) -> None:
    """Renders are a cache: the latest sets stay, metrics are stored separately."""
    folder = data / "renders"
    if folder.is_dir():
        for old in sorted(p for p in folder.iterdir() if p.is_dir())[:-keep]:
            shutil.rmtree(old, ignore_errors=True)


# Where commands that render write: renders (the cache), and the reports of analyze and groove.
RENDER_OUTPUT = ("renders", "analysis", "groove")


def entries(folder: Path) -> set[Path]:
    return set(folder.iterdir()) if folder.is_dir() else set()


@contextmanager
def rendering(data: Path):
    """A command that fails leaves no render folders and no half-written reports; the render cache is
    pruned to the latest sets either way. When REAPER did not answer in time, or the command was
    interrupted, the new folders stay: REAPER may still be rendering into them. The next command prunes them."""
    before = {name: entries(data / name) for name in RENDER_OUTPUT}
    try:
        yield
    except client.BridgeBusy:
        raise
    except Exception:
        for name in RENDER_OUTPUT:
            for path in entries(data / name) - before[name]:
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    path.unlink(missing_ok=True)
        raise
    finally:
        prune_renders(data)


def renders(command):
    """A command that renders: it gets the song's data folder and runs inside rendering()."""

    @functools.wraps(command)
    def run(args):
        data = project_data(args)
        with rendering(data):
            return command(args, data)

    return run


@renders
def cmd_analyze(args, data: Path):
    """Renders the mix and stems, computes metrics, prints a summary; full data goes to .reamix/analysis."""
    from . import analysis  # numpy and scipy are only needed here

    sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
    t0, t1 = pick_range(sk, args)
    if t1 - t0 < 0.5:
        raise client.BridgeError("range shorter than 0.5 s: nothing to analyze")
    wanted = pick_tracks(sk, args.tracks)
    tracks = [t for t in wanted if not t["mute"]]
    notes = []
    if len(tracks) < len(wanted):
        notes.append("skipped (mute): " + ", ".join(f"{t['n']} {t['name']}" for t in wanted if t["mute"]))

    # The same range of the same tracks in the same state was already measured: reuse that report.
    def state_key() -> tuple[str, dict]:
        _, snap = take_snapshot(args, "analysis", "")
        state = sorted(t["sha"] for t in snap["tracks"])
        return hashlib.sha1(json.dumps([state, [t["n"] for t in tracks], t0, t1]).encode()).hexdigest(), snap

    key, snap = state_key()
    for path in sorted((data / "analysis").glob("*/report.json")):
        report = json.loads(path.read_text(encoding="utf-8"))
        if key in report.get("keys", []) and not args.fresh:
            print(analysis.summary(report) + "\n(from cache: state unchanged)")
            return

    run = f"{time.strftime('%Y%m%d-%H%M%S')}-rev{sk['project']['rev']}"
    render_dir = data / "renders" / run
    numbers = ", ".join(str(t["n"]) for t in tracks)
    result = client.call(
        f"return rx.render({{dir = {lua(str(render_dir))}, mix = true, tracks = {{{numbers}}}, range = {{{t0!r}, {t1!r}}}}})",
        project=guard(args), timeout=max(args.timeout, 1800),
    )
    if result["offline"]:
        notes.append("sources that did not open (missing from the render): " + ", ".join(sorted(set(result["offline"]))))
    if result.get("unsoloed"):
        notes.append("solo lifted for the render (still on in the project): " + ", ".join(result["unsoloed"]))
    label = {t["n"]: f"{t['n']} {t['name']}" for t in tracks}
    files = {}
    for path in map(Path, result["files"]):
        if not path.is_file():
            raise client.BridgeError(f"REAPER did not write {path.name}: render cancelled?")
        m = re.fullmatch(r"stem-(\d+)", path.stem)
        files[label[int(m.group(1))] if m else "mix"] = path

    regions, seen = [], {}
    for m in (m for m in sk["markers"] if m["region"]):
        start, end = max(m["pos"], t0) - t0, min(m["end"], t1) - t0
        if end - start >= 0.5:
            seen[m["name"]] = seen.get(m["name"], 0) + 1
            name = m["name"] if seen[m["name"]] == 1 else f"{m['name']} {seen[m['name']]}"
            regions.append({"name": name, "start": start, "end": end})

    # Rendering itself changes the internal state of some plugins (meters, delays):
    # for the cache, the "after" state is the same as "before".
    offsets = {label[n]: gain for n, gain in bus_gains(sk).items() if n in label}
    if offsets:
        notes.append("masking accounts for bus faders (not for processing and automation on buses)")
    meta = {"id": run, "keys": [key, state_key()[0]], "range": [t0, t1], "snapshot": snap["id"], "notes": notes}
    report = analysis.analyze(files, regions, unrelated_pairs(sk, label), data / "analysis" / run, meta, offsets)
    print(analysis.summary(report))


def render_stems(args, data: Path, tracks: list[dict], t0: float, t1: float, tag: str) -> dict[int, Path]:
    """Track stems over a range: track number → file."""
    render_dir = data / "renders" / f"{time.strftime('%Y%m%d-%H%M%S')}-{tag}"
    numbers = ", ".join(str(t["n"]) for t in tracks)
    result = client.call(
        f"return rx.render({{dir = {lua(str(render_dir))}, tracks = {{{numbers}}}, range = {{{t0!r}, {t1!r}}}}})",
        project=guard(args), timeout=max(args.timeout, 1800),
    )
    files = {}
    for path in map(Path, result["files"]):
        if not path.is_file():
            raise client.BridgeError(f"REAPER did not write {path.name}: render cancelled?")
        files[int(re.fullmatch(r"stem-(\d+)", path.stem).group(1))] = path
    return files


def render_stem(args, data: Path, track: dict, t0: float, t1: float, tag: str) -> Path:
    return render_stems(args, data, [track], t0, t1, tag)[track["n"]]


def render_rest(args, data: Path, track: dict, t0: float, t1: float, tag: str) -> Path:
    """The mix without one track: the track is muted for the render, leaving no trace."""
    render_dir = data / "renders" / f"{time.strftime('%Y%m%d-%H%M%S')}-{tag}"
    code = (
        "return rx.scratch(function(set) "
        f"set({track['n']}, 'B_MUTE', 1) "
        f"return rx.render({{dir = {lua(str(render_dir))}, mix = true, range = {{{t0!r}, {t1!r}}}}}) end)"
    )
    result = client.call(code, project=guard(args), timeout=max(args.timeout, 1800))
    path = Path(result["files"][0])
    if not path.is_file():
        raise client.BridgeError("REAPER did not write the mix: render cancelled?")
    return path


@renders
def cmd_ride(args, data: Path):
    """Levels a track's loudness with an envelope: render → correction curve → writing points."""
    from . import analysis

    sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
    track = pick_tracks(sk, args.track)[0]
    t0, t1 = pick_range(sk, args)
    title = f"{track['n']} {track['name']}"

    def momentary(path):
        audio = analysis.Audio.read(path)
        return analysis.loudness_series(analysis.k_weighted(audio), audio.sr, analysis.MOMENTARY_WINDOW), analysis.integrated(audio)

    before, lufs_before = momentary(render_stem(args, data, track, t0, t1, "ride-before"))
    rest = None
    if args.vs_mix:
        # The rest of the mix does not change with the track's edit: render it once.
        rest, _ = momentary(render_rest(args, data, track, t0, t1, "ride-rest"))
        curve = analysis.ride_curve_vs(before, rest, args.max, args.offset, args.smooth) if len(before) else []
    else:
        curve = analysis.ride_curve(before, args.max, args.smooth) if len(before) else []
    if not curve or max(abs(v) for _, v in curve) < 0.5:
        print(f"riding {title}: correction under 0.5 dB, the track is already even, nothing written")
        return
    # The range edges get no correction, so the curve outside the range does not move.
    points = [(t0, 0.0)] + [(t0 + t, v) for t, v in curve if 0 < t < t1 - t0] + [(t1, 0.0)]
    rides = data / "rides"
    rides.mkdir(exist_ok=True)
    table = rides / f"{time.strftime('%Y%m%d-%H%M%S')}-{track['n']}.tsv"
    table.write_text("t\tv\n" + "".join(f"{t!r}\t{v!r}\n" for t, v in points), encoding="utf-8", newline="\n")

    lo, hi = min(v for _, v in points), max(v for _, v in points)
    kind = "riding against the mix" if args.vs_mix else "loudness riding"
    label = f"{kind}: {track['name']} {lo:+.1f}…{hi:+.1f} dB"
    code = f"return rx.env_write({track['n']}, 'volume', {lua(str(table))}, {{db = true, add = true, clear = {{{t0!r}, {t1!r}}}}})"
    result, _ = apply_edit(args, data, label, code)
    print(f"{kind} {title} · {fmt.clock(t0)}–{fmt.clock(t1)} · points {len(points)} (in the envelope {result['points']}) · correction {lo:+.1f}…{hi:+.1f} dB")
    if not args.no_verify:
        after, lufs_after = momentary(render_stem(args, data, track, t0, t1, "ride-after"))
        if args.vs_mix:
            print(
                f"distance to the rest of the mix varies by {analysis.distance_spread(before, rest):.1f} → "
                f"{analysis.distance_spread(after, rest):.1f} LU · track LUFS {analysis._num(lufs_before)} → {analysis._num(lufs_after)}"
            )
        else:
            print(
                f"loudness spread {analysis.spread(before):.1f} → {analysis.spread(after):.1f} LU · "
                f"LUFS {analysis._num(lufs_before)} → {analysis._num(lufs_after)}"
            )


@renders
def cmd_phase(args, data: Path):
    """Phase between tracks of one source: correlation, time offset, low-end loss."""
    from . import analysis

    sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
    tracks = pick_tracks(sk, ",".join(args.tracks))
    if len(tracks) < 2:
        raise client.BridgeError("need at least two tracks")
    t0, t1 = pick_range(sk, args)
    files = render_stems(args, data, tracks, t0, t1, "phase")
    audio = {t["n"]: analysis.Audio.read(files[t["n"]]) for t in tracks}
    print(f"phase · {fmt.clock(t0)}–{fmt.clock(t1)}")
    for i, a in enumerate(tracks):
        for b in tracks[i + 1 :]:
            p = analysis.phase(audio[a["n"]], audio[b["n"]])
            head = f"{a['n']} {a['name']} <> {b['n']} {b['name']}"
            if p["silent"]:
                print(f"{head}: {analysis.phase_verdict(p)}")
                continue
            print(
                f"{head}: correlation {p['correlation']:+.2f} · best offset {p['best_lag_ms']:+.2f} ms → {p['best_correlation']:+.2f} · "
                f"low end in the sum {'-' if p['low_sum_db'] is None else fmt.signed(p['low_sum_db'])} dB · {analysis.phase_verdict(p)}"
            )


def chain_levels(args, data: Path, track: dict, t0: float, t1: float) -> dict:
    """Pre-fader track level at each stage of the FX chain."""
    from . import analysis

    render_dir = data / "renders" / f"{time.strftime('%Y%m%d-%H%M%S')}-gain"
    result = client.call(
        f"return rx.chain_render({track['n']}, {lua(str(render_dir))}, {{{t0!r}, {t1!r}}})",
        project=guard(args), timeout=max(args.timeout, 1800),
    )
    for step in result["steps"]:
        path = Path(step.pop("file"))
        if not path.is_file():
            raise client.BridgeError(f"REAPER did not write {path.name}: render cancelled?")
        step |= analysis.level(analysis.Audio.read(path))
    shutil.rmtree(render_dir, ignore_errors=True)  # a measurement, not a cache: one stem per plugin
    return result


@renders
def cmd_gain(args, data: Path):
    """Gain staging of a track: level at the chain input and after each plugin."""
    from . import analysis

    sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
    track = pick_tracks(sk, args.track)[0]
    t0, t1 = pick_range(sk, args)
    chain = chain_levels(args, data, track, t0, t1)
    steps = chain["steps"]
    entry = steps[1] if chain["trim"] and len(steps) > 1 else steps[0]
    need = None
    if entry["avg"] is not None:
        gain, _ = analysis.trim_gain(entry["avg"], entry["peak"])
        need = gain if abs(gain) >= analysis.TRIM_STEP_DB else None
    print(fmt.gain_ladder(track, (t0, t1), chain, need))


def input_levels(args, data: Path, tracks: list[dict], t0: float, t1: float) -> dict[int, dict]:
    """Source level (before plugins and fader) per track: number → level, existing trim, other plugins."""
    from . import analysis

    # Sources don't affect each other's input, so they are measured in one render. A bus receives
    # other tracks' sound already processed by their plugins: each bus gets its own pass.
    buses = [t for t in tracks if t["folder"] or t["receives"]]
    passes = [[t for t in tracks if t not in buses]] + [[t] for t in buses]
    out = {}
    for i, group in enumerate(p for p in passes if p):
        render_dir = data / "renders" / f"{time.strftime('%Y%m%d-%H%M%S')}-trim-{i}"
        numbers = ", ".join(str(t["n"]) for t in group)
        result = client.call(
            f"return rx.input_render({{{numbers}}}, {lua(str(render_dir))}, {{{t0!r}, {t1!r}}})",
            project=guard(args), timeout=max(args.timeout, 1800),
        )
        info = {t["n"]: t for t in result["tracks"]}
        for path in map(Path, result["files"]):
            if not path.is_file():
                raise client.BridgeError(f"REAPER did not write {path.name}: render cancelled?")
            n = int(re.fullmatch(r"stem-(\d+)", path.stem).group(1))
            out[n] = info[n] | analysis.level(analysis.Audio.read(path))
        shutil.rmtree(render_dir, ignore_errors=True)  # stems of all tracks for the whole song: gigabytes
    return out


@renders
def cmd_trim(args, data: Path):
    """Puts a trim as the first plugin: brings the source to the plugins' working level."""
    from . import analysis

    sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
    if args.tracks:
        wanted = pick_tracks(sk, ",".join(args.tracks))
    else:
        wanted = [t for t in sk["tracks"] if t["items"] and not t["folder"]]
    tracks = [t for t in wanted if not t["mute"]]
    if not tracks:
        raise client.BridgeError("no tracks to trim")
    t0, t1 = pick_range(sk, args)
    levels = input_levels(args, data, tracks, t0, t1)

    rows, edits = [], []
    for t in tracks:
        m = levels[t["n"]]
        row = {"n": t["n"], "name": t["name"], "avg": m["avg"], "peak": m["peak"], "old": m.get("trim")}
        rows.append(row)
        if m["avg"] is None:
            row["note"] = "silent in the range"
            continue
        gain, row["by_peak"] = analysis.trim_gain(m["avg"], m["peak"], args.target, args.peak)
        if row["old"] is not None and abs(gain - row["old"]) < analysis.TRIM_STEP_DB:
            row["new"] = row["old"]
            continue
        row["new"] = 0.0 if abs(gain) < analysis.TRIM_STEP_DB else gain
        if m["others"] and not args.with_fx:
            row["note"] = "left alone — the trim would change how the plugins after it work: --with-fx"
        else:
            edits.append(row)

    muted = [f"{t['n']} {t['name']}" for t in wanted if t["mute"]]
    print(fmt.trim_table((t0, t1), rows, args.target, args.peak, muted))
    if args.dry_run or not edits:
        return
    code = "\n".join(f"rx.trim({row['n']}, {row['new']!r})" for row in edits)
    _, changes = apply_edit(args, data, f"trim: {len(edits)} tracks to {args.target:g} dBFS", code)
    print("changed:\n  " + "\n  ".join(changes) if changes else "no changes in state")


@renders
def cmd_groove(args, data: Path):
    """Groove: track attacks and how they land on the project grid or on an anchor track's hits."""
    import numpy as np

    from . import groove

    sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
    wanted = pick_tracks(sk, ",".join(args.tracks)) if args.tracks else [t for t in sk["tracks"] if t["items"] and not t["folder"]]
    anchor = pick_tracks(sk, args.anchor)[0] if args.anchor else None
    if anchor and anchor["mute"]:
        raise client.BridgeError(f"anchor track {anchor['n']} {anchor['name']} is muted")
    tracks = [t for t in wanted if not t["mute"] and t is not anchor]
    if not tracks:
        raise client.BridgeError("no tracks to measure")
    t0, t1 = pick_range(sk, args)
    step = groove.GRIDS[args.grid]
    grid = client.call(f"return rx.grid({t0!r}, {t1!r}, {step / 24!r})", project=guard(args), timeout=args.timeout)
    if len(grid["t"]) < 2:
        raise client.BridgeError("range shorter than two grid steps: nothing to measure")
    lines, labels = np.array(grid["t"]), groove.line_levels(grid["k"], grid["beat"], step)

    pre = min(groove.PREROLL, t0)
    files = render_stems(args, data, tracks + ([anchor] if anchor else []), t0 - pre, t1, "groove")
    onsets = {n: groove.read_onsets(path, t0 - pre, pre, args.floor) for n, path in files.items()}
    shutil.rmtree(next(iter(files.values())).parent, ignore_errors=True)  # stems of all tracks: gigabytes

    if anchor and len(onsets[anchor["n"]][0]["t"]) < 2:
        raise client.BridgeError(f"anchor track {anchor['n']} {anchor['name']} has fewer than two attacks in the range")
    rows = []
    for t in tracks:
        hits, silent = onsets[t["n"]]
        found = groove.against_anchor(hits, onsets[anchor["n"]][0]["t"]) if anchor else groove.against_grid(hits, lines, labels, step)
        rows.append({"n": t["n"], "name": t["name"], "silent": silent, "shift": t.get("offset_ms") or None} | found)

    span = f"{fmt.clock(t0)}–{fmt.clock(t1)}"
    if anchor:
        head = f"groove · {span} · against {anchor['n']} {anchor['name']} ({len(onsets[anchor['n']][0]['t'])} hits) · \"+\" later than the anchor, \"−\" earlier, ms"
    else:
        head = f"groove · {span} · {groove.tempo(lines, step)} · \"+\" later than the grid, \"−\" earlier, ms"
    print(groove.table(head, rows, anchor is not None))
    if len(tracks) < len(wanted) - (anchor in wanted):
        print("skipped (mute): " + ", ".join(f"{t['n']} {t['name']}" for t in wanted if t["mute"]))
    if any(t["solo"] for t in sk["tracks"]):
        print("solo is on in the project: the other tracks' stems are empty")

    run = data / "groove" / f"{time.strftime('%Y%m%d-%H%M%S')}-rev{sk['project']['rev']}"
    run.mkdir(parents=True)
    report = {
        "id": run.name, "range": [t0, t1], "grid": args.grid, "anchor": anchor and anchor["n"], "floor_db": args.floor,
        "hit": ["time, s", "offset, ms", "position in bar", "strength, dB below the strong hits", "attack, ms"], "tracks": rows,
    }
    (run / "report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")


def reference_file(name: str | None) -> Path:
    """Reference: a path as is, a file name from references/ in the song folder, or with no name the only file there."""
    if name and Path(name).expanduser().is_file():
        return Path(name).expanduser()
    folder = song_folder() / "references"
    found = sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")) if folder.is_dir() else []
    if name:
        match = [p for p in found if p.name == name or p.stem == name] or [p for p in found if name.lower() in p.name.lower()]
        if len(match) == 1:
            return match[0]
        raise client.BridgeError(f"no such file: {name}" + (f" (in references/: {', '.join(p.name for p in found)})" if found else ""))
    if len(found) == 1:
        return found[0]
    if not found:
        raise client.BridgeError(f"no references: put a file in {folder} or give a path")
    raise client.BridgeError("references/ has several files, name one: " + ", ".join(p.name for p in found))


def song_folder() -> Path:
    """The song folder: the one with the project, or the one above reaper/ for a song built from a multitrack."""
    project = track_dir()
    return project.parent if project.name == "reaper" else project


def add_references(files: list) -> int:
    """Copies reference songs into references/ under their own names: a file dropped into the chat lies
    elsewhere, and copying it with reamix needs no permission prompt of its own."""
    files = [Path(f) for f in files]
    folder = song_folder() / "references"
    missing = [f for f in files if not f.expanduser().is_file()]
    if missing:
        print("no such file: " + ", ".join(str(f) for f in missing), file=sys.stderr)
        return 1
    folder.mkdir(exist_ok=True)
    for f in files:
        source, target = f.expanduser(), folder / f.expanduser().name
        if target.exists() and target.stat().st_size == source.stat().st_size:
            print(f"already in references/: {target.name}")
            continue
        if target.exists():
            target = folder / f"{source.stem} ({source.parent.name}){source.suffix}"
        shutil.copy2(source, target)
        print(f"copied into references/: {target.name}")
    return 0


def cmd_reference(args):
    """Compares the mix analysis with a reference file: whole, or part against part."""
    import subprocess
    import tempfile

    from . import analysis

    if args.add:
        return add_references(args.add)
    data = project_data(args)
    reports = sorted((data / "analysis").glob("*/report.json"))
    mixes = [r for r in (json.loads(p.read_text(encoding="utf-8")) for p in reports) if "mix" in r["files"] and not r["files"]["mix"]["silent"]]
    if not mixes:
        raise client.BridgeError("no mix analysis yet: run reamix analyze first")
    if args.region or args.range:
        sk = client.call("return rx.skeleton()", project=guard(args), timeout=args.timeout)
        t0, t1 = pick_range(sk, args)
        mixes = [r for r in mixes if abs(r["range"][0] - t0) < 0.01 and abs(r["range"][1] - t1) < 0.01]
        if not mixes:
            raise client.BridgeError(f"no analysis of the range {fmt.clock(t0)}–{fmt.clock(t1)}: run reamix analyze with the same range first")
    span = parse_span(args.ref_range) if args.ref_range else None
    source = reference_file(args.file)
    cache = data / "reference" / (source.stem + (f"-{span[0]:g}-{span[1]:g}" if span else "") + ".json")
    if cache.is_file() and not args.fresh:
        ref = json.loads(cache.read_text(encoding="utf-8"))
    else:
        # ffmpeg reads any format (mp3, m4a, flac) and converts it to float WAV.
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "ref.wav"
            cut = ["-ss", f"{span[0]:g}", "-to", f"{span[1]:g}"] if span else []
            done = subprocess.run(
                ["ffmpeg", "-v", "error", "-y", *cut, "-i", str(source), "-ac", "2", "-c:a", "pcm_f32le", str(wav)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if done.returncode != 0:
                raise client.BridgeError(f"ffmpeg could not read the file: {done.stderr.strip()[:200]}")
            audio = analysis.Audio.read(wav)
            if audio.seconds < 0.5:
                raise client.BridgeError(f"the reference has no sound in this range: {args.ref_range} (file shorter?)")
            ref, _ = analysis.measure(audio, [])
        cache.parent.mkdir(exist_ok=True)
        cache.write_text(json.dumps(ref, ensure_ascii=False), encoding="utf-8")
    if ref["silent"]:
        raise client.BridgeError("the reference is silence")
    latest = mixes[-1]
    mix_len = latest["range"][1] - latest["range"][0]
    ref_part = f"{fmt.clock(span[0])}–{fmt.clock(span[1])}" if span else f"whole, {fmt.clock(ref['seconds'])}"
    print(f"analysis {latest['id']} · {fmt.clock(latest['range'][0])}–{fmt.clock(latest['range'][1])} vs {source.name} ({ref_part})")
    print(analysis.compare(latest["files"]["mix"], ref, source.stem[:24]))
    # A range and a whole song are different things: a quiet reference intro shifts both the balance and LRA.
    if max(mix_len, ref["seconds"]) > 2 * min(mix_len, ref["seconds"]):
        print(
            f"lengths differ ({fmt.clock(mix_len)} and {fmt.clock(ref['seconds'])}): for part against part use "
            "--region/--range for the mix and --ref-range for the reference"
        )


def cmd_plugins(args):
    if args.action == "scan":
        print(scan_plugins())
        return
    if args.action == "card":
        return show_card(args.terms)
    if not paths.CATALOG.is_file():
        print("no catalog: run reamix plugins scan first")
        return 1
    rows = plugins.find(plugins.load(), args.terms, args.inst)
    for row in rows:
        print(plugins.line(row, cards.load(plugins.card_id(row["add"]))))
    print(f"found {len(rows)}" + (" · * — used recently" if rows else ""))


def show_card(terms: list[str]) -> int:
    """One plugin's card: by its id, else the first catalog match that has a card, else the first card
    whose id, name or tags hold every word."""
    if not terms:
        print("which card: reamix plugins card <id or words>")
        return 1
    card = cards.load(" ".join(terms))
    rows = plugins.find(plugins.load(), terms, instruments=True) if card is None and paths.CATALOG.is_file() else []
    for row in rows:
        card = card or cards.load(plugins.card_id(row["add"]))
    if card is None:
        found = cards.search(terms)
        card = found[0] if found else None
    if card is None:
        names = ", ".join(r["name"] for r in rows[:3]) + (f" and {len(rows) - 3} more" if len(rows) > 3 else "")
        print(f"no card for {names}" if rows else f"no card matches: {' '.join(terms)}")
        return 1
    print(cards.full(card))
    return 0


def cmd_import_als(args):
    """Moves an Ableton Live project into a REAPER project; the bridge loads the plugins."""
    from . import importer

    return importer.run(args)


def cmd_multitrack(args):
    """A REAPER project from a multitrack folder: inspect the files, then build by the layout."""
    from . import multitrack

    return multitrack.run(args)


def cmd_init(args):
    """Sets up documentation for Claude and reamix's data folder in the song folder."""
    cwd, project = compat.absolute(Path.cwd()), track_dir()
    if not any(p.suffix.lower() == ".rpp" for p in project.iterdir()):
        print("no REAPER project (.rpp) in this folder: neither here nor in reaper/")
        return 1
    for src in sorted((paths.TEMPLATES / "track").rglob("*")):
        dst = cwd / src.relative_to(paths.TEMPLATES / "track")
        if src.is_dir():
            dst.mkdir(exist_ok=True)
        elif dst.exists():
            print(f"exists, leaving it alone: {dst.relative_to(cwd).as_posix()}")
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, dst)
            print(f"created: {dst.relative_to(cwd).as_posix()}")
    (project / paths.TRACK_DATA).mkdir(exist_ok=True)


def scan_plugins() -> str:
    found, summary = plugins.scan()
    plugins.save(found)
    lines = [f"plugins {summary['plugins']} → {paths.CATALOG}"]
    if summary["missing"]:
        lines.append(f"in REAPER's lists but the file is missing ({len(summary['missing'])}): " + ", ".join(summary["missing"]))
    if summary["unscanned"]:
        lines.append(f"on disk but REAPER does not see them ({len(summary['unscanned'])}): " + ", ".join(summary["unscanned"]))
    return "\n".join(lines)


# ── Song folder data ─────────────────────────────────────────────────────────

# What reamix clean removes from a song's .reamix: caches that commands rebuild when they need them.
# Snapshots, chunks, the edit log, multitrack layouts, import data and ride tables stay.
CACHES = ("renders", "analysis", "groove", "reference")
# Snapshots and the track states they refer to: reamix clean --snapshots prunes them (store.prune).
SNAPSHOT_DIRS = ("snapshots", "chunks")
SNAPSHOTS_KEPT = 20  # edits whose snapshots reamix clean --snapshots keeps by default (docs/DECISIONS.md)
CLEAN_HINT = 1e9  # bytes: above this, doctor suggests reamix clean


def song_data() -> Path:
    """This song's .reamix folder: next to its REAPER project."""
    return track_dir() / paths.TRACK_DATA


def tree_size(path: Path) -> int:
    """Bytes in the files under a folder; links are not followed."""
    total = 0
    for folder, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                pass
    return total


def cmd_clean(args):
    """Removes renders and caches from the song's .reamix folder; --snapshots removes the snapshots of
    older edits instead, --all both. Named snapshots, the edit log, layouts and rides always stay."""
    data = song_data()
    if not data.is_dir():
        print("no .reamix folder here: run reamix clean in a song folder")
        return 1
    if args.keep is not None and not (args.snapshots or args.all):
        print("--keep goes with --snapshots or --all", file=sys.stderr)
        return 1
    caches, snaps = args.all or not args.snapshots, args.all or args.snapshots
    keep = SNAPSHOTS_KEPT if args.keep is None else args.keep
    did = "would remove" if args.dry_run else "removed"
    freed = 0
    if caches:
        found = [(data / name, tree_size(data / name)) for name in CACHES if (data / name).is_dir()]
        if not found and not snaps:
            print(f"nothing to clean: {compat.relative(data)} has no renders or caches ({fmt.size(tree_size(data))})")
            return
        for folder, size in found:
            if not args.dry_run:
                compat.rmtree(folder)
            print(f"{did} {compat.relative(folder)}/ ({fmt.size(size)})")
        if not found:
            print(f"no renders or caches in {compat.relative(data)}")
        freed += sum(size for _, size in found)
    if snaps:
        done = store.prune(data, keep, args.dry_run)
        freed += done["bytes"]
        edits = f", the newest {min(keep, done['edits'])} of {done['edits']} edits and " if keep else " and "
        if done["removed"] or done["chunks"]:
            print(
                f"{did} {done['removed']} of {done['snapshots']} snapshots and {done['chunks']} track state{'' if done['chunks'] == 1 else 's'} "
                f"({fmt.size(done['bytes'])}): kept {done['named']} named{edits}the latest state"
            )
        else:
            print(f"no snapshots to remove: {done['snapshots']} snapshots, {done['named']} named, {done['edits']} edits (the newest {keep} are kept)")
    kept = tree_size(data) - (freed if args.dry_run else 0)
    newest = f"the newest {keep} edits" if keep else "the latest state"
    what = "snapshots" if not snaps else ("" if caches else "renders and caches, ") + f"named snapshots, {newest}"
    print(f"{'would free' if args.dry_run else 'freed'} {fmt.size(freed)} · kept {fmt.size(kept)}: {what}, the edit log, layouts and rides")


def clean_hint(data: Path, total: int, caches: int) -> str:
    """Above CLEAN_HINT: the reamix clean that frees the most; both parts worth it — clean --all."""
    if total <= CLEAN_HINT:
        return ""
    snaps = store.prune(data, SNAPSHOTS_KEPT, dry_run=True)["bytes"]
    worth = CLEAN_HINT / 10
    if caches >= worth and snaps >= worth:
        return f" — reamix clean --all frees {fmt.size(caches + snaps)}"
    if caches >= snaps and caches:
        return f" — reamix clean frees {fmt.size(caches)} (renders and caches)"
    if snaps:
        return f" — reamix clean --snapshots frees {fmt.size(snaps)} (snapshots of older edits)"
    return ""


# ── Setup ────────────────────────────────────────────────────────────────────

STARTUP_COMMENT = "-- reamix: bridge for mixing with Claude"
# Older versions wrote this comment above the startup line; setup and uninstall still recognise it.
LEGACY_STARTUP_COMMENT = "-- reamix: мост для сведения с Claude"
# The bridge file a reamix startup line runs: this install's, or an old one's in a git clone. The path is
# a Lua string: on Windows its backslashes come doubled.
STARTUP_BRIDGE = re.compile(r'"([^"\n]*[/\\]bridge[/\\]+reamix_bridge\.lua)"')


def setup_hint() -> str:
    return "reamix setup" if paths.IS_CHECKOUT else "/reamix:setup"


def tilde(value) -> str:
    """A path without the user's name in it: doctor's output goes into bug reports."""
    home = str(Path.home())
    if home == "/":
        return str(value)
    if compat.WINDOWS:
        # C:\Users\name comes back with backslashes doubled (Lua strings) or turned into slashes, in any case.
        parts = [re.escape(part) for part in re.split(r"[\\/]+", home.rstrip("\\/"))]
        return re.sub(r"[\\/]+".join(parts) + r"(?![\w.-])", "~", str(value), flags=re.I)
    return str(value).replace(home, "~")


def startup_line() -> str:
    """Runs the bridge if its file is there: a reamix removed by hand leaves REAPER silent."""
    return (
        f"do local f = {client.lua_string(paths.BRIDGE)} if reaper.file_exists(f) then local ok, err = pcall(dofile, f) "
        'if not ok then reaper.ShowConsoleMsg("reamix: " .. tostring(err) .. "\\n") end end end'
    )


def reamix_line(line: str) -> str | None:
    """A line of __startup.lua: the bridge file it runs if it is reamix's, "" for our comment, None for someone else's line."""
    if line.strip() in (STARTUP_COMMENT, LEGACY_STARTUP_COMMENT):
        return ""
    found = STARTUP_BRIDGE.search(line)
    return re.sub(r"\\(.)", r"\1", found.group(1)) if found and "dofile" in line else None


def startup_lines() -> list[str]:
    # surrogateescape: other scripts' lines go back byte for byte, whatever their encoding.
    return paths.STARTUP.read_bytes().decode("utf-8", "surrogateescape").splitlines() if paths.STARTUP.exists() else []


def read_startup() -> tuple[list[str], list[Path]]:
    """__startup.lua: other scripts' lines, and the bridge files reamix's lines run."""
    foreign, bridges = [], []
    for line in startup_lines():
        found = reamix_line(line)
        if found is None:
            foreign.append(line)
        elif found:
            bridges.append(Path(found))
    return foreign, bridges


def write_startup(foreign: list[str], ours: bool) -> bool:
    """__startup.lua with other scripts' lines as they were, plus ours. Returns whether the file changed."""
    lines = foreign + ([STARTUP_COMMENT, startup_line()] if ours else [])
    if lines == startup_lines():
        return False
    if not any(line.strip() for line in lines):
        paths.STARTUP.unlink(missing_ok=True)
        return True
    paths.STARTUP.parent.mkdir(parents=True, exist_ok=True)
    runtime.write_atomic(paths.STARTUP, ("\n".join(lines) + "\n").encode("utf-8", "surrogateescape"))
    return True


def startup_state() -> tuple[bool, str]:
    """Whether REAPER starts this bridge, once, and nothing older."""
    _, bridges = read_startup()
    old = [b for b in bridges if b != paths.BRIDGE]
    if old:
        return False, "REAPER autostart runs an old install's bridge: " + ", ".join(map(str, old)) + f" — {setup_hint()}"
    if not bridges:
        return False, f"no bridge autostart in REAPER: {setup_hint()}"
    if len(bridges) > 1:
        return False, f"bridge autostart is written {len(bridges)} times: {setup_hint()}"
    return True, f"bridge autostart is set up: {paths.STARTUP}"


def skill_links() -> list[tuple[Path, Path]]:
    """reamix's skills and its REAPER controls, with where a checkout links them for Claude Code. The controls
    are a plugin folder: Claude Code loads one from ~/.claude/skills too (the plugin carries them itself)."""
    links = [(paths.CLAUDE_SKILLS / s.name, s) for s in sorted(paths.SKILLS.iterdir()) if (s / "SKILL.md").is_file()]
    if (paths.CONTROLS / ".claude-plugin" / "plugin.json").is_file():
        links.append((paths.CLAUDE_SKILLS / "reamix-controls", paths.CONTROLS))
    return links


# Windows: the command a checkout puts on PATH is this script, not a symlink (those need Developer Mode
# or admin rights). Git Bash, where Claude Code runs commands, runs an extensionless script by its #! line.
COMMAND_MARK = "# reamix: the command of a reamix checkout, written by reamix setup"
COMMAND_RUN = re.compile(r"^exec '((?:[^']|'\\'')*)' \"\$@\"$", re.M)


def command_script(launcher: Path) -> str:
    """The script that runs the launcher: its path in the C:/… form both Git Bash and Cygwin take, shell-quoted."""
    quoted = launcher.as_posix().replace("'", "'\\''")
    return f"#!/bin/sh\n{COMMAND_MARK}\nexec '{quoted}' \"$@\"\n"


def script_target(path: Path) -> Path | None:
    """The launcher a command script reamix wrote runs; None for anything else (links, other files)."""
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
            return None
        text = path.read_bytes().decode("utf-8", "replace")
    except OSError:
        return None
    found = COMMAND_RUN.search(text)
    return Path(found.group(1).replace("'\\''", "'")) if COMMAND_MARK in text and found else None


def link_command(link: Path, launcher: Path) -> None:
    """The reamix command on PATH: a symlink to the launcher; on Windows the command script."""
    if not compat.WINDOWS:
        link.symlink_to(launcher)
        return
    link.write_bytes(command_script(launcher).encode("utf-8"))
    link.chmod(0o755)


def link_target(link: Path) -> Path | None:
    """Where a link reamix may have made points: a symlink, a junction (Windows' folder link) or the
    command script (Windows' command link). None for anything else."""
    if compat.is_link(link):
        return Path(os.path.normpath(link.parent / compat.read_link(link)))
    return script_target(link)


def same_path(a: Path, b: Path) -> bool:
    """The same file or folder once links (junctions too) are followed; Windows ignores case."""
    return os.path.normcase(a.resolve()) == os.path.normcase(b.resolve())


def leads_to(link: Path, own: Path) -> bool:
    """Whether the link (or the command script) leads to this reamix's own file or folder."""
    end = script_target(link) or link
    return end.exists() and same_path(end, own)


def reamix_tree(link: Path) -> Path | None:
    """The reamix folder a link points into, if the link is one reamix made: <root>/bin/reamix,
    <root>/skills/<name>, <root>/controls, or <root>/skill and <root>/skill-ableton from before skills/. A link into
    a folder that is gone counts too: a deleted clone left it."""
    target = link_target(link)
    if target is None:
        return None
    if (target.parent.name == "bin" and target.name == "reamix") or target.parent.name == "skills":
        root = target.parent.parent
    elif target.name in ("skill", "skill-ableton", "controls"):
        root = target.parent
    else:
        return None
    return root if not root.exists() or (root / "bridge" / "reamix_bridge.lua").is_file() else None


def own_links() -> list[tuple[Path, Path]]:
    """Each link reamix may own, with what it points to in this reamix."""
    return skill_links() + [(folder / "reamix", paths.LAUNCHER) for folder in paths.BIN_DIRS]


def migrate_links() -> list[str]:
    """Removes links an older install left. With the plugin, a clone's skill links show each skill twice and
    its command link shadows the plugin's command (Claude Code puts plugin commands last on PATH).
    A checkout keeps its links to itself."""
    notes = []
    for link, own in own_links():
        if reamix_tree(link) is None:
            continue  # someone else's, or not a link
        if paths.IS_CHECKOUT and leads_to(link, own):
            continue
        target = link_target(link)
        compat.remove_link(link)
        notes.append(f"removed a link of an old install: {tilde(link)} → {tilde(target)}")
    return notes


def same_dir(entry: str, folder: Path) -> bool:
    """A PATH entry is this folder. Windows: in any case, with or without a trailing backslash or quotes."""
    if not compat.WINDOWS:
        return Path(entry) == folder
    key = lambda p: os.path.normcase(os.path.normpath(os.path.abspath(str(p).strip('"'))))  # noqa: E731
    return key(entry) == key(folder)


def bin_link() -> Path | None:
    """Where the reamix command link is (or can be). Windows: Git Bash puts ~/bin on PATH even before it exists."""
    on_path = os.environ.get("PATH", "").split(os.pathsep)
    for folder in paths.BIN_DIRS:
        if (folder / "reamix").is_symlink() or script_target(folder / "reamix") is not None:
            return folder / "reamix"
    for folder in paths.BIN_DIRS:
        listed = any(entry and same_dir(entry, folder) for entry in on_path) if compat.WINDOWS else str(folder) in on_path
        if listed and (compat.writable(folder) or (compat.WINDOWS and not folder.exists())):
            return folder / "reamix"
    return None


def link_checkout() -> list[str]:
    """A checkout links its skills into ~/.claude/skills and its command onto PATH, as before the plugin.
    Windows: the skills by directory junctions, the command by a script that runs the launcher."""
    notes = []
    for link, folder in skill_links():
        if compat.is_link(link) or link.exists():
            notes.append(f"skill already present: {tilde(link)}")
        else:
            link.parent.mkdir(parents=True, exist_ok=True)
            compat.link_dir(link, folder)
            notes.append(f"skill linked: {tilde(link)} → {tilde(folder)}")
    link = bin_link()
    if link is None:
        notes.append(f"no writable folder on PATH: call {tilde(paths.LAUNCHER)} by its full path")
    elif link.is_symlink() or link.exists():
        notes.append(f"command already present: {tilde(link)}")
    else:
        link.parent.mkdir(parents=True, exist_ok=True)
        link_command(link, paths.LAUNCHER)
        notes.append(f"command on PATH: {tilde(link)} → {tilde(paths.LAUNCHER)}")
    return notes


# Whether REAPER is running: True, False, or None when the system cannot say. Tests replace it.
reaper_running = compat.reaper_running


def fresh(beat: dict | None) -> bool:
    return beat is not None and beat["age"] < client.STALE


def hand_over(old: list[Path]) -> str:
    """Brings up the bridge from ~/.reamix without restarting REAPER where it can. Returns what is left for the user."""
    beat = client.alive()
    if fresh(beat):
        if beat.get("version", 1) < client.BRIDGE_VERSION:
            try:
                client.reload()
            except client.BridgeError:
                return "Restart REAPER: an old bridge version is running."
        return "the bridge is running"
    # An old install's bridge is still running in REAPER: it starts the new one, which displaces it.
    for bridge in old:
        ipc = bridge.parent.parent / ".ipc"
        theirs = client.alive(ipc)
        # From version 5 a request cannot run a file (no dofile): such a bridge goes with a REAPER restart.
        if not fresh(theirs) or theirs.get("version", 1) >= 5:
            continue
        try:
            client.call(f"dofile({client.lua_string(paths.BRIDGE)})", ipc=ipc, timeout=15)
        except client.BridgeError as e:
            print(f"the old bridge did not hand over: {e}")
            continue
        if fresh(client.alive()):
            return f"the bridge moved to {tilde(paths.BRIDGE.parent)} without restarting REAPER"
    running = reaper_running()
    if running is None:
        return "Open REAPER, or restart it if it is open: the bridge starts with it."
    if running:
        return "Restart REAPER: the bridge starts with it."
    return "Open REAPER: the bridge starts with it."


def ffmpeg_hint() -> str:
    return "winget install --id=Gyan.FFmpeg -e" if compat.WINDOWS else "brew install ffmpeg"


def cmd_setup(args):
    """Bridge autostart in REAPER, moving over from an older install, user data, plugin catalog."""
    if not paths.REAPER.is_dir():
        print(
            f"REAPER folder not found: {tilde(paths.REAPER)}\n"
            "install REAPER and open it once, then run setup again; if REAPER keeps its settings elsewhere, set REAPER_RESOURCE_PATH"
        )
        return 1
    changed = runtime.sync()
    print(f"bridge files: {tilde(paths.BRIDGE.parent)}" + (f" (updated: {', '.join(changed)})" if changed else " (up to date)"))

    foreign, bridges = read_startup()
    old = list(dict.fromkeys(b for b in bridges if b != paths.BRIDGE))
    written = write_startup(foreign, True)
    print(f"autostart {'set up' if written else 'already set up'}: {tilde(paths.STARTUP)}")
    for bridge in old:
        print(f"removed the autostart line of an old install: {tilde(bridge)}")
    for note in migrate_links() + (link_checkout() if paths.IS_CHECKOUT else []):
        print(note)

    paths.USER.mkdir(parents=True, exist_ok=True)
    if not paths.PREFERENCES.exists():
        shutil.copy(paths.TEMPLATES / "preferences.md", paths.PREFERENCES)
        print(f"preferences: {tilde(paths.PREFERENCES)} (an empty template for now)")
    print(scan_plugins())
    if not shutil.which("ffmpeg"):
        print(f"ffmpeg not found: only needed for reamix reference ({ffmpeg_hint()})")
    print("\n" + hand_over(old) + "\nCheck with: reamix doctor")


def stop_bridge() -> None:
    """A bridge whose folder vanished would fail on its next heartbeat: it is stopped first
    (a bridge stops when the instance mark in ExtState is no longer its own)."""
    if fresh(client.alive()):
        try:
            client.call("reaper.SetExtState('reamix', 'instance', 'stopped', false)", sync=False, timeout=5)
            time.sleep(0.5)
        except client.BridgeError:
            pass


def remove(path: Path) -> None:
    if path.is_dir() and not compat.is_link(path):
        compat.rmtree(path)
    elif path.exists() or compat.is_link(path):
        compat.remove_link(path)
    else:
        return
    print(f"removed: {tilde(path)}")


# What Finder and Explorer leave in a folder someone looked at: not the user's files.
FOLDER_JUNK = (".DS_Store", "Thumbs.db", "desktop.ini")


def drop_junk(folder: Path) -> None:
    for name in FOLDER_JUNK:
        try:
            (folder / name).unlink(missing_ok=True)
        except PermissionError:  # Windows: desktop.ini is read-only; Explorer may hold Thumbs.db
            try:
                os.chmod(folder / name, stat.S_IWRITE)
                (folder / name).unlink()
            except OSError:
                pass  # then it stays, and is named among what is left


def runs_from(folder: Path) -> bool:
    """Whether this very Python comes from the folder (a plugin install's venv): Windows will not delete it
    while the command runs. macOS deletes it like any other folder."""
    return compat.WINDOWS and folder.is_dir() and same_path(Path(sys.prefix), folder)


def remove_later(folder: Path, parent: Path | None) -> str:
    """Windows: the environment this command runs from goes after it ends (with ~/.reamix, if that is all
    that is left in it). Returns what to tell the user, the exact command to finish by hand included."""
    what = tilde(folder) + (f" and {tilde(parent)}" if parent else "")
    by_hand = f'rm -rf "{(parent or folder).as_posix()}"'
    if compat.remove_after_exit(folder, parent):
        go = "go" if parent else "goes"
        return f"{what} {go} a few seconds after this command ends (Windows keeps the folder a running program comes from); if still there then: {by_hand}"
    stay = "stay" if parent else "stays"
    return f"{what} {stay} for now: this command runs from {tilde(folder)} and Windows keeps it — once the command ends: {by_hand}"


def not_removed_hint(path: Path, runtime_file: bool) -> str:
    """What follows "could not remove …": the exact command to remove it by hand, on Windows and for the
    runtime files anywhere. Not "run this again": the next reamix command would set ~/.reamix up again,
    its Python environment (~110 MB) first. User data on a Mac gets no hint, as before."""
    by_hand = f'rm -rf "{path.as_posix()}"'
    if compat.WINDOWS:
        return f" — close what uses it (REAPER, another reamix command), then remove it by hand: {by_hand}"
    return f" — remove it by hand: {by_hand}" if runtime_file else ""


def cmd_uninstall(args):
    """Removes the autostart and reamix's links; --purge also stops the bridge and removes the runtime
    files in ~/.reamix, --all removes ~/.reamix whole and the permission rules. Songs keep their .reamix."""
    if args.keep_permissions and not args.all:
        print("--keep-permissions goes with --all", file=sys.stderr)
        return 1
    purge = args.purge or args.all
    rules = args.all and not args.keep_permissions
    foreign, _ = read_startup()
    if write_startup(foreign, False):
        print(f"autostart removed: {tilde(paths.STARTUP)}")
    for link, _ in own_links():
        root = reamix_tree(link)
        if root is not None and (not root.exists() or same_path(root, paths.ROOT)):
            compat.remove_link(link)
            print(f"link removed: {tilde(link)}")
    code = 0
    if purge:
        stop_bridge()
    if rules:
        code = remove_permissions()
    # The Python environment goes last: this very command runs from it in a plugin install. Windows
    # will not delete it while the command runs: it goes after the command ends.
    later = paths.VENV if purge and runs_from(paths.VENV) else None
    runtime_files = (paths.BRIDGE.parent, paths.IPC, paths.VENV)
    failed = []
    for path in ((paths.CATALOG, paths.DEFAULTS, paths.PREFERENCES) if args.all else ()) + (runtime_files if purge else ()):
        if path == later:
            continue
        try:
            remove(path)
        except OSError as e:  # the rest still goes; Windows will not delete a file another program holds open
            print(f"could not remove {tilde(path)}: {e.strerror or e}{not_removed_hint(path, path in runtime_files)}")
            failed.append(path)
            code = 1
    empty = False
    if args.all and paths.USER.is_dir():
        drop_junk(paths.USER)
        mine = [p for p in (later, *failed) if p is not None]  # reamix's, already named above
        left = sorted(p.name for p in paths.USER.iterdir() if not any(same_path(p, m) for m in mine))
        empty = not left and not failed
        if left:  # files reamix did not make are not its to delete
            print(f"left in {tilde(paths.USER)}, not made by reamix: {', '.join(left)}")
        elif empty and later is None:
            paths.USER.rmdir()
            print(f"removed: {tilde(paths.USER)}")
    if later is not None:
        print(remove_later(later, paths.USER if empty else None))

    print("the bridge is stopped" if purge else "the bridge stops at the next REAPER start")
    if args.all:
        print("songs keep their .reamix folders (snapshots, the edit log, renders) and their notes: delete them by hand if you want them gone")
    else:
        print(f"your data stays in {tilde(paths.USER)}: plugin catalog, defaults, preferences; songs keep their .reamix folders")
        if not purge:
            print("runtime files stay there too (bridge/, .ipc/, venv/): reamix uninstall --purge removes them")
        print(f"reamix uninstall --all removes {tilde(paths.USER)} entirely, and the permission rules")
    if not rules and reamix_rules_allowed():
        print(f"the rules for reamix's read-only commands stay in {tilde(paths.CLAUDE_SETTINGS)}: reamix permissions --remove takes them out")
    if not paths.IS_CHECKOUT:
        print(
            "now remove the plugin itself: the plugin manager in Claude Code (/plugin), or claude plugin uninstall reamix@reamix; "
            "until then the next reamix command sets ~/.reamix up again"
        )
    return code


# ── Claude Code permissions ──────────────────────────────────────────────────

# Commands that never change the REAPER project: they read it, render into the song's .reamix cache,
# play and stop, or read and write reamix's own data. Claude Code may run them without asking: the
# reamix skill pre-approves them (allowed-tools in skills/reamix/SKILL.md, only for the turn the skill
# is loaded in), and reamix permissions --apply allows them in every session. The rest — do, eval,
# undo, ab, ride, trim, multitrack, import-als, init, setup, uninstall, clean, reload — ask every time.
READ_ONLY = (
    "status", "state", "fx", "changes", "snapshot", "analyze", "groove", "phase", "gain",
    "reference", "plugins", "doctor", "prefs", "play", "stop", "--version",
)


def permission_rules() -> list[str]:
    return [f"Bash(reamix {name}:*)" for name in READ_ONLY]


# The automatic mix runs without a confirmation per edit: in one song folder only, the editing commands
# and the song docs are allowed too. eval stays out (Lua without an undo block), and so do the commands
# that build, clean or install.
SONG_EDITS = ("do", "trim", "ride", "undo", "redo", "ab")


def song_rules() -> list[str]:
    return [f"Bash(reamix {name}:*)" for name in READ_ONLY + SONG_EDITS] + ["Edit(/CLAUDE.md)", "Edit(/docs/**)"]


def song_settings_path() -> Path:
    """Claude Code reads a folder's local settings at the root of its git repository, if it is in one."""
    folder = song_folder()
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=folder, capture_output=True,
                             text=True, encoding="utf-8", errors="replace")
        if top.returncode == 0 and top.stdout.strip():
            folder = Path(top.stdout.strip())
    except OSError:
        pass
    return folder / ".claude" / "settings.local.json"


def song_permissions(remove: bool) -> int:
    path, rules = song_settings_path(), song_rules()
    shown = tilde(path)
    try:
        text, settings = read_settings(path)
    except (OSError, ValueError) as e:
        return settings_refused(e, "add the rules from reamix permissions --song by hand")
    allow = settings.get("permissions", {}).get("allow", [])
    if remove:
        left = [rule for rule in allow if rule not in rules]
        if len(left) == len(allow):
            print(f"no reamix rules in {shown}: nothing changed")
            return 0
        settings["permissions"]["allow"] = left
        write_settings(path, text, settings)
        print(f"removed from {shown}: {len(allow) - len(left)} reamix rules; everything else stays")
        return 0
    missing = [rule for rule in rules if rule not in allow]
    if not missing:
        print(f"already allowed in {shown}: nothing changed")
        return 0
    settings.setdefault("permissions", {}).setdefault("allow", []).extend(missing)
    write_settings(path, text, settings)
    print(f"allowed in this song folder ({shown}): reamix's edits ({', '.join(SONG_EDITS)}), its reading "
          "commands, and writing CLAUDE.md and docs/ — without asking. Every edit stays one undo step; "
          "eval and the commands that build, clean or install still ask. "
          "reamix permissions --song --remove takes this back")
    return 0


def read_settings(path: Path) -> tuple[str, dict]:
    """Claude Code's settings: the file's text and its JSON. ValueError when reamix cannot change it safely."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    settings = json.loads(text) if text.strip() else {}
    if not isinstance(settings, dict):
        raise ValueError("the file is not a JSON object")
    permissions = settings.get("permissions", {})
    if not isinstance(permissions, dict):
        raise ValueError('"permissions" is not an object')
    if not isinstance(permissions.get("allow", []), list):
        raise ValueError('"permissions.allow" is not a list')
    return text, settings


def write_settings(path: Path, text: str, settings: dict) -> None:
    """Other keys and their order stay; the indentation is the file's own; settings kept in a dotfiles
    repo (the file is a symlink) stay there."""
    found = re.search(r'^([ \t]+)"', text, re.M)
    target = path.resolve() if path.is_symlink() else path
    target.parent.mkdir(parents=True, exist_ok=True)
    out = json.dumps(settings, indent=found.group(1) if found else 2, ensure_ascii=False) + "\n"
    runtime.write_atomic(target, out.encode())


def settings_refused(error: Exception, by_hand: str) -> int:
    print(
        f"{tilde(paths.CLAUDE_SETTINGS)} is not valid Claude Code settings ({error}). Nothing was changed: fix the file, or {by_hand}",
        file=sys.stderr,
    )
    return 1


def reamix_rules_allowed() -> bool:
    try:
        _, settings = read_settings(paths.CLAUDE_SETTINGS)
    except (OSError, ValueError):
        return False
    allow = settings.get("permissions", {}).get("allow", [])
    return any(rule in allow for rule in permission_rules())


def remove_permissions() -> int:
    """Takes reamix's rules out of permissions.allow; everything else in the file stays as it was."""
    path = paths.CLAUDE_SETTINGS
    try:
        text, settings = read_settings(path)
    except (OSError, ValueError) as e:
        return settings_refused(e, "remove the Bash(reamix …) rules from permissions.allow by hand")
    rules = permission_rules()
    allow = settings.get("permissions", {}).get("allow", [])
    left = [rule for rule in allow if rule not in rules]
    if len(left) == len(allow):
        print(f"no reamix rules in {tilde(path)}: nothing changed")
        return 0
    settings["permissions"]["allow"] = left
    write_settings(path, text, settings)
    print(f"removed from permissions.allow in {tilde(path)}: {len(allow) - len(left)} reamix rules; everything else stays")
    backup = path.with_name(path.name + ".reamix-backup")
    if backup.exists():
        print(f"the copy saved before reamix first changed the file stays: {tilde(backup)}")
    return 0


def cmd_permissions(args):
    """The rules for the read-only commands; --apply adds them to permissions.allow in ~/.claude/settings.json, --remove takes them out."""
    if args.song:
        return song_permissions(args.remove)
    if args.remove:
        return remove_permissions()
    rules, path = permission_rules(), paths.CLAUDE_SETTINGS
    shown = tilde(path)
    try:
        text, settings = read_settings(path)
    except (OSError, ValueError) as e:
        return settings_refused(e, "add the rules from reamix permissions to permissions.allow by hand")
    allow = settings.get("permissions", {}).get("allow", [])
    missing = [rule for rule in rules if rule not in allow]
    if not args.apply:
        print("reamix commands that never change the REAPER project, as Claude Code rules:")
        print("\n".join(f"  {rule}" for rule in rules))
        if missing:
            print(f"not in {shown}: {len(missing)} of {len(rules)} — reamix permissions --apply adds them")
        else:
            print(f"all of them are allowed in {shown} · reamix permissions --remove takes them out")
        return
    if not missing:
        print(f"already allowed in {shown}: nothing changed")
        return
    # Once: the backup keeps the file as it was before reamix first touched it.
    backup = path.with_name(path.name + ".reamix-backup")
    if path.exists() and not backup.exists():
        shutil.copy2(path, backup)
    settings.setdefault("permissions", {}).setdefault("allow", []).extend(missing)
    write_settings(path, text, settings)
    print(f"added to permissions.allow in {shown}: {len(missing)} rules" + (f" · backup: {tilde(backup)}" if backup.exists() else ""))
    print("new Claude Code sessions run these commands without asking; do, eval, undo and the other edits still ask")


# ── Doctor ───────────────────────────────────────────────────────────────────


def install_kind() -> str:
    """plugin, or checkout with its commit: which code a bug report is about."""
    if not paths.IS_CHECKOUT:
        return "plugin"
    git = ["git", "-C", str(paths.ROOT)]
    try:
        sha = subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).stdout.strip()
        dirty = subprocess.run(
            git + ["status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "checkout"
    return f"checkout {sha or '?'}" + (" with local changes" if dirty else "")


def uv_version() -> str:
    """bin/reamix passes the uv it found in REAMIX_UV; otherwise it is looked for where the launcher looks."""
    found = os.environ.get("REAMIX_UV") or shutil.which("uv")
    if not found:
        found = next((str(d / paths.UV) for d in paths.UV_DIRS if (d / paths.UV).is_file()), None)
    if not found:
        return "not found"
    try:
        words = subprocess.run([found, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return "?"
    return words[1] if len(words) > 1 else "?"


def reaper_app_version() -> str | None:
    """REAPER's version from the app itself, when the bridge cannot ask it."""
    if compat.WINDOWS:
        return reaper_exe_version()
    for app in (Path("/Applications"), Path.home() / "Applications"):
        for name in ("REAPER.app", "REAPER64.app"):
            try:
                with open(app / name / "Contents" / "Info.plist", "rb") as f:
                    info = plistlib.load(f)
            except (OSError, ValueError, plistlib.InvalidFileException):
                continue
            return str(info.get("CFBundleShortVersionString") or info.get("CFBundleVersion") or "?")
    return None


def reaper_exe_version() -> str | None:
    """Windows: the version reaper.exe carries in its file properties ("?" when it cannot be read)."""
    exe = compat.reaper_exe()
    if exe is None:
        return None
    script = "$v = (Get-Item -LiteralPath $env:REAMIX_REAPER_EXE).VersionInfo; if ($v.ProductVersion) { $v.ProductVersion } else { $v.FileVersion }"
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env=os.environ | {"REAMIX_REAPER_EXE": str(exe)},
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return "?"
    return done.stdout.strip() or "?"


def os_version() -> str:
    """The system, for a bug report."""
    if compat.WINDOWS:
        return f"Windows {platform.win32_ver()[1] or platform.version() or '?'}"
    return f"macOS {platform.mac_ver()[0] or '?'}"


def find_command(name: str, search: str) -> str | None:
    """The file a shell runs for the command. Windows: what Git Bash finds — the extensionless script or
    name.exe, folder by folder; shutil.which goes by PATHEXT, which misses the one and finds .cmd files bash ignores."""
    if not compat.WINDOWS:
        return shutil.which(name, path=search)
    for folder in filter(None, search.split(os.pathsep)):
        for candidate in (Path(folder) / name, Path(folder) / f"{name}.exe"):
            if candidate.is_file():
                return str(candidate)
    return None


def cmd_doctor(args):
    """Environment check: versions for a bug report, what is set up, what runs, what is missing."""
    problems = 0

    def say(text: str):
        print(tilde(text))

    def check(ok: bool, good: str, bad: str):
        nonlocal problems
        problems += not ok
        say(("  ok   " if ok else "  FAIL ") + (good if ok else bad))

    try:
        runtime.sync()
        sync_error = None
    except OSError as e:
        sync_error = str(e)

    beat = client.alive()
    info, call_error = None, None
    if fresh(beat):
        try:
            info = client.call(
                "return {version = reaper.GetAppVersion(), offline = ({reaper.get_config_var_string('offlineinact')})[2]}",
                timeout=3,
            )
        except client.BridgeError as e:
            call_error = str(e)
    running = f"bridge {beat.get('version', 1)}" if fresh(beat) else "bridge not running"
    say(f"reamix {runtime.version()} · {install_kind()} · bridge files {runtime.manifest().get('version', 'none')} · {running}")
    reaper_version = (info or {}).get("version") or reaper_app_version() or "not found"
    say(f"REAPER {reaper_version} · {os_version()} · Python {platform.python_version()} · uv {uv_version()}")

    check(paths.REAPER.is_dir(), f"REAPER folder: {paths.REAPER}", f"REAPER folder not found: {paths.REAPER}")
    ok, text = startup_state()
    check(ok, text, text)
    try:
        expected = {name: runtime.digest(paths.BRIDGE_SRC / name) for name in runtime.FILES}
    except OSError as e:
        expected, sync_error = None, sync_error or str(e)
    check(
        sync_error is None and runtime.manifest().get("files") == expected,
        f"bridge files are up to date: {paths.BRIDGE.parent}",
        f"bridge files in {paths.BRIDGE.parent} are not up to date: {sync_error or setup_hint()}",
    )
    if paths.IS_CHECKOUT:
        for link, folder in skill_links():
            check(leads_to(link, folder), f"skill linked: {link}", f"skill {link.name} is not linked to this checkout: reamix setup")
    else:
        stale = [link for link, _ in skill_links() if reamix_tree(link) is not None]
        check(not stale, "skills come with the plugin", f"an old install's skills are linked in {paths.CLAUDE_SKILLS} (each skill shows up twice): /reamix:setup")
    # uv run puts this environment's own reamix first on PATH: what matters is what a shell finds.
    own_bin = Path(sys.prefix) / ("Scripts" if compat.WINDOWS else "bin")
    search = os.pathsep.join(d for d in os.environ.get("PATH", "").split(os.pathsep) if d and not same_dir(d, own_bin))
    found = find_command("reamix", search)
    # Windows: the command a checkout puts on PATH is a script that runs the launcher.
    runs = (script_target(Path(found)) or Path(found)) if found else None
    if found and not same_path(runs, paths.LAUNCHER):
        check(False, "", f"another reamix comes first on PATH: {found} → {runs.resolve()}: {setup_hint()}")
    elif found:
        check(True, "reamix command on PATH", "")
    elif paths.IS_CHECKOUT:
        check(False, "", f"command not on PATH: call {paths.LAUNCHER}")
    else:
        say("  info the reamix command is on PATH inside Claude Code sessions only")
    if not shutil.which("ffmpeg"):
        say(f"  info ffmpeg not found: only reamix reference needs it ({ffmpeg_hint()})")
    check(paths.CATALOG.is_file(), f"plugin catalog: {paths.CATALOG}", "no plugin catalog: reamix plugins scan")
    data = song_data()
    if data.is_dir():
        total = tree_size(data)
        caches = sum(tree_size(data / name) for name in CACHES)
        snaps = sum(tree_size(data / name) for name in SNAPSHOT_DIRS)
        say(
            f"  info this song's {compat.relative(data)} folder: {fmt.size(total)} "
            f"(renders and caches {fmt.size(caches)}, snapshots {fmt.size(snaps)}){clean_hint(data, total, caches)}"
        )

    if not fresh(beat):
        _, bridges = read_startup()
        legacy = [b for b in bridges if b != paths.BRIDGE and fresh(client.alive(b.parent.parent / ".ipc"))]
        if legacy:
            check(False, "", f"REAPER runs an old install's bridge ({legacy[0]}): {setup_hint()} moves it over")
        else:
            check(False, "", "bridge is not running: open REAPER (or restart it after setup)")
    elif info is None:
        check(False, "", f"bridge is running but not responding: {call_error}")
    else:
        version = info["version"]
        project = Path(beat["project"]).name if beat.get("project") else "project not saved"
        check(True, f"bridge is responding · REAPER {version} · {project}", "")
        major = int(re.match(r"\d+", version).group())
        check(major >= 7, "REAPER version is supported", f"REAPER {version}: verified only on 7 and newer")
        check(beat.get("version", 1) >= client.BRIDGE_VERSION, "bridge is up to date", "an old bridge version is running — reamix reload")
        if info.get("offline") == "1":
            say("  info REAPER sets media offline when inactive; rendering brings it back online")
    return 1 if problems else 0


def cmd_prefs(args):
    """User preferences shared by all songs."""
    if not paths.PREFERENCES.exists():
        paths.USER.mkdir(parents=True, exist_ok=True)
        shutil.copy(paths.TEMPLATES / "preferences.md", paths.PREFERENCES)
    print(paths.PREFERENCES if args.path else f"{paths.PREFERENCES}\n\n" + paths.PREFERENCES.read_text(encoding="utf-8").rstrip())


def build_parser() -> argparse.ArgumentParser:
    # Every argument that is a path takes type=compat.native_path (Lua code: code_arg): on Windows Git Bash
    # hands paths over in its own form (/c/Users/…), and they are converted here, once for all commands.
    path = compat.native_path
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--any-project", action="store_true", help="don't check that the active REAPER project is in the current folder")
    common.add_argument("--timeout", type=float, default=15.0, help="seconds to wait for the bridge's response")

    parser = argparse.ArgumentParser(prog="reamix", description="Mixing in REAPER with Claude")
    parser.add_argument("--version", action="version", version=f"reamix {runtime.version()}")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func, help):
        p = sub.add_parser(name, help=help, parents=[common])
        p.set_defaults(func=func)
        return p

    add("status", cmd_status, "is the bridge alive and which project is open")
    add("reload", cmd_reload, "restart the bridge after editing reamix_bridge.lua")
    p = add("state", cmd_state, "project skeleton: tracks, plugins, sends, envelopes, markers")
    p.add_argument("--json", action="store_true", help="full data instead of the compact view")
    p = add("fx", cmd_fx, "a track's FX chain or one plugin's parameters")
    p.add_argument("track")
    p.add_argument("fx", nargs="?")
    p.add_argument("--match", help="only parameters with this substring in the name")
    p.add_argument("--all", action="store_true", help="all parameters, not only those that differ from defaults")
    p = add("eval", cmd_eval, "run Lua without an undo block (edits go through do)")
    p.add_argument("code", type=code_arg, help="code, @file or - (stdin)")
    p = add("do", cmd_do, "edit: Lua as one undo block, with snapshots before and after")
    p.add_argument("label", help="edit description: goes into the undo history and the edit log")
    p.add_argument("code", type=code_arg, help="code, @file or - (stdin)")
    p.add_argument("--no-snapshot", action="store_true")
    p = add("undo", cmd_undo, "undo the last edit if it was made through reamix")
    p.add_argument("--any", action="store_true", help="undo whatever is last in REAPER's history, a change by hand too (Cmd+Z)")
    add("redo", cmd_redo, "bring back what the last undo took away (Cmd+Shift+Z); while ab before is on, the same as ab after")
    p = add("ab", cmd_ab, "toggle the last edit: before / after (to compare by ear)")
    p.add_argument("state", nargs="?", choices=["before", "after"], help="without an argument, switch to the other state")
    p.add_argument("--region", help="loop this region")
    p.add_argument("--range", help="loop a range: 16-32 or 1:04-1:36")
    p = add("play", cmd_play, "playback; with a range, in a loop")
    p.add_argument("--region")
    p.add_argument("--range")
    p.add_argument("--once", action="store_true", help="play the range once, without looping")
    add("stop", cmd_stop, "stop playback")
    p = add("snapshot", cmd_snapshot, "save the full state of the tracks")
    p.add_argument("label", nargs="?", default="")
    add("changes", cmd_changes, "what changed since the last snapshot")
    p = add("analyze", cmd_analyze, "render the mix and stems + metrics: loudness, peaks, spectrum, stereo, conflicts")
    p.add_argument("--tracks", help="numbers and names, comma-separated, or all; top-level tracks by default")
    p.add_argument("--region", help="region name or number")
    p.add_argument("--range", help="range: 16-32 (seconds) or 1:04-1:36")
    p.add_argument("--fresh", action="store_true", help="don't take the report from the cache")
    p = add("ride", cmd_ride, "level a track's loudness with an envelope that follows its own loudness curve")
    p.add_argument("track", help="track number or name")
    p.add_argument("--region", help="region name or number")
    p.add_argument("--range", help="range: 16-32 (seconds) or 1:04-1:36")
    p.add_argument("--max", type=float, default=4.0, help="correction limit, dB (default 4)")
    p.add_argument("--smooth", type=float, default=0.6, help="smoothing, s (default 0.6)")
    p.add_argument("--no-verify", action="store_true", help="don't render again to verify")
    p.add_argument("--vs-mix", action="store_true", help="keep the track at a constant distance from the rest of the mix")
    p.add_argument("--offset", type=float, default=0.0, help="with --vs-mix: shift the distance, dB (plus makes the track louder)")
    p = add("phase", cmd_phase, "phase between tracks of one source")
    p.add_argument("tracks", nargs="+", help="two or more tracks: numbers or names")
    p.add_argument("--region", help="region name or number")
    p.add_argument("--range", help="range: 16-32 (seconds) or 1:04-1:36")
    p = add("gain", cmd_gain, "track level at the chain input and after each plugin")
    p.add_argument("track", help="track number or name")
    p.add_argument("--region", help="region name or number")
    p.add_argument("--range", help="range: 16-32 (seconds) or 1:04-1:36")
    p = add("trim", cmd_trim, "trim as the first plugin: bring the source to the plugins' working level")
    p.add_argument("tracks", nargs="*", help="numbers or names; without them, all tracks with audio except folders")
    p.add_argument("--region", help="region name or number")
    p.add_argument("--range", help="range: 16-32 (seconds) or 1:04-1:36")
    p.add_argument("--target", type=float, default=-18.0, help="average level, dBFS (default −18)")
    p.add_argument("--peak", type=float, default=-6.0, help="peak limit, dBFS (default −6)")
    p.add_argument("--with-fx", action="store_true", help="also add it where plugins already follow the trim")
    p.add_argument("--dry-run", action="store_true", help="only show the corrections")
    p = add("groove", cmd_groove, "groove: how track attacks land on the project grid or an anchor track's hits, ms")
    p.add_argument("tracks", nargs="*", help="numbers or names; without them, all tracks with audio except folders")
    p.add_argument("--region", help="region name or number")
    p.add_argument("--range", help="range: 16-32 (seconds) or 1:04-1:36")
    p.add_argument("--grid", choices=["4", "8", "16", "32", "8t", "16t"], default="16", help="grid step: 16 is sixteenths (default), 8t is eighth-note triplets")
    p.add_argument("--anchor", help="measure against this track's hits instead of the grid (recorded without a click)")
    p.add_argument("--floor", type=float, default=15.0, help="ignore hits this many dB quieter than the strong ones (default 15)")
    p = add("reference", cmd_reference, "compare the mix analysis with a reference file: whole, or part against part")
    p.add_argument("file", nargs="?", type=path, help="path or file name from references/; without it, the only file in references/")
    p.add_argument("--region", help="use the analysis of this mix region, not the latest one")
    p.add_argument("--range", help="use the analysis of this mix range: 16-32 or 1:04-1:36")
    p.add_argument("--ref-range", help="reference range: 62-93 or 1:02-1:33; without it, the whole file")
    p.add_argument("--fresh", action="store_true", help="measure the reference again")
    p.add_argument("--add", nargs="+", type=path, metavar="FILE", help="copy reference songs into the song's references/ folder, nothing else")
    p = add("plugins", cmd_plugins, "catalog of installed plugins")
    p.add_argument("action", choices=["scan", "find", "card"], help="scan the plugins; find by words; card: one plugin's card by id or words")
    p.add_argument("terms", nargs="*")
    p.add_argument("--inst", action="store_true", help="include instruments")
    p = add("multitrack", cmd_multitrack, "REAPER project from a multitrack folder: inspect; with --build, build by the layout")
    p.add_argument("folder", nargs="?", default=".", type=path, help="multitrack folder (default: the current one)")
    p.add_argument("--build", action="store_true", help="build the project by the layout")
    p.add_argument("--layout", type=path, help="layout file (default reaper/.reamix/multitrack/layout.txt)")
    p.add_argument("--force", action="store_true", help="inspect: recreate the draft layout; build: overwrite the .rpp")
    p.add_argument("--no-open", action="store_true", help="don't open the finished project in REAPER")
    p = add("import-als", cmd_import_als, "move an Ableton Live project (.als) into a REAPER project")
    p.add_argument("file", type=path, help="path to the .als")
    p.add_argument("--out", type=path, help="folder for the REAPER project (default reaper/ next to the .als)")
    p.add_argument("--force", action="store_true", help="overwrite an existing .rpp")
    p.add_argument("--no-plugins", action="store_true", help="only tracks, clips and mixer automation; REAPER not needed")
    p.add_argument("--unsaved-ok", action="store_true", help="load plugins even if REAPER has unsaved changes")
    p.add_argument("--no-open", action="store_true", help="don't open the finished project in REAPER")
    p.add_argument("--copy-media", action="store_true", help="copy files that lie outside the Ableton project folder into the project")
    p.add_argument("--ignore-freeze", action="store_true", help="for frozen tracks, use the source clips and live plugins instead of the freeze audio")
    add("init", cmd_init, "set up documentation and reamix's data folder in the song folder")
    add("setup", cmd_setup, "set up or update: bridge autostart in REAPER, user data, plugin catalog; moves over an older install")
    p = add("uninstall", cmd_uninstall, "remove the bridge autostart and reamix's links; --purge, --all remove more")
    p.add_argument("--purge", action="store_true", help="also stop the bridge and remove the runtime files in ~/.reamix: bridge/, .ipc/, venv/")
    p.add_argument("--all", action="store_true", help="everything --purge does, plus your data in ~/.reamix (plugin catalog, defaults, preferences) and the permission rules")
    p.add_argument("--keep-permissions", action="store_true", help="with --all: leave the permission rules in ~/.claude/settings.json")
    add("doctor", cmd_doctor, "check the environment and the connection to REAPER")
    p = add("clean", cmd_clean, "remove renders and caches from the song's .reamix folder (snapshots and the edit log stay)")
    p.add_argument("--snapshots", action="store_true", help="remove the snapshots of older edits instead (named ones stay)")
    p.add_argument("--all", action="store_true", help="renders, caches and the snapshots of older edits")
    p.add_argument("--keep", type=count, metavar="N", help=f"with --snapshots or --all: the newest edits whose snapshots stay (default {SNAPSHOTS_KEPT})")
    p.add_argument("--dry-run", action="store_true", help="only show what would be removed")
    p = add("permissions", cmd_permissions, "Claude Code rules that let reamix's read-only commands run without asking")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--apply", action="store_true", help="add them to permissions.allow in ~/.claude/settings.json")
    which.add_argument("--remove", action="store_true", help="take reamix's rules out of permissions.allow (nothing else)")
    p.add_argument("--song", action="store_true", help="for the automatic mix: allow reamix's edits and the song docs in this song folder only (its .claude/settings.local.json); with --remove, take that back")
    p = add("prefs", cmd_prefs, "user preferences shared by all songs")
    p.add_argument("--path", action="store_true", help="only the file path")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    compat.utf8_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["install"]:
        argv[0] = "setup"  # the command's name before 0.2.0, kept for old instructions
    args = parser.parse_args(argv)
    try:
        return args.func(args) or 0
    except client.BridgeError as e:
        # Without setup the bridge never starts: say so instead of sending the user to open REAPER.
        silent = str(e).startswith("bridge is not running") and not startup_state()[0]
        print(f"error: {not_running() if silent else e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
