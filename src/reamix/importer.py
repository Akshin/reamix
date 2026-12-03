"""Import an Ableton Live project into a REAPER project: reamix import-als.

.als → model → .rpp: tracks, folders, clips, sends, mixer envelopes and tempo are written
as text, without REAPER. Plugin blocks with their state and parameter automation are built
by a running REAPER in an empty tab, the import workbench (bridge/import.lua); they go into
the same .rpp, and the finished project opens in place of the workbench.
What imports exactly, what approximately and what not at all: docs/features/ableton-import.md.
"""

import base64
import bisect
import functools
import json
import math
import mmap
import os
import plistlib
import re
import shutil
import struct
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePath

from . import ableton, client, compat, paths, plugins, rpp

TEMPO_STEP = 0.25  # beats: a tempo ramp is not split into steps finer than this
TEMPO_JUMP = 0.25  # BPM: no step is larger than this
MAX_RUNS = 2000  # passes of a looped clip that are unrolled into items
CURVE_STEPS = 8  # line segments that replace an automation curve

# Live 10–12 color palette: track color index → RGB.
PALETTE = [int(c, 16) for c in (
    "FF94A6 FFA529 CC9927 F7F47C BFFB00 1AFF2F 25FFA8 5CFFE8 8BC5FF 5480E4 92A7FF D86CE4 E553A0 FFFFFF "
    "FF3636 F66C03 99724B FFF034 87FF67 3DC300 00BFAF 19E9FF 10A4EE 007DC0 886CE4 B677C6 FF39D4 D0D0D0 "
    "E2675A FFA374 D3AD71 EDFFAE D2E498 BAD074 9BC48D D4FDE1 CDF1F8 B9C1E3 CDBBE4 AE98E5 E5DCE1 A9A9A9 "
    "C6928B B78256 99836A BFBA69 A6BE00 7DB04D 88C2BA 9BB3C4 85A5C2 8393CC A595B5 BF9FBE BC7196 7B7B7B "
    "AF3333 A95131 724F41 DBC300 85961F 539F31 0A9C8E 236384 1A2F96 2F52A2 624BAD A34BAD CC2E6E 3C3C3C"
).split()]


class ImportFailed(client.BridgeError):
    """Import error that the CLI shows as a single line."""


# ── Tempo ────────────────────────────────────────────────────────────────────


class TempoMap:
    """Beats ↔ seconds. Tempo ramps are replaced with steps: then our calculation and
    REAPER's tempo map match exactly, not just up to the shape of the curve."""

    def __init__(self, bpm: float, points: list[ableton.Point] | None = None):
        segments = self._segments(bpm, points or [])
        self.beats = [b for b, _ in segments]
        self.bpms = [v for _, v in segments]
        self.times = [0.0]
        for i in range(1, len(segments)):
            self.times.append(self.times[-1] + (self.beats[i] - self.beats[i - 1]) * 60 / self.bpms[i - 1])

    @staticmethod
    def _segments(bpm: float, points: list[ableton.Point]) -> list[tuple[float, float]]:
        if not points:
            return [(0.0, bpm)]
        out: list[tuple[float, float]] = []

        def add(beat: float, value: float):
            if out and out[-1][0] == beat:
                out[-1] = (beat, value)
            elif not out or out[-1][1] != value:
                out.append((beat, value))

        for a, b in zip(points, points[1:]):
            lo = max(a.beat, 0.0)
            if b.beat <= lo:
                continue
            if a.value == b.value or a.beat <= ableton.BEFORE_START:
                add(lo, a.value)
                continue
            span = b.beat - lo
            steps = max(1, min(math.ceil(abs(b.value - a.value) / TEMPO_JUMP), math.ceil(span / TEMPO_STEP)))
            for k in range(steps):
                middle = lo + span * (k + 0.5) / steps
                add(lo + span * k / steps, a.value + (b.value - a.value) * (middle - a.beat) / (b.beat - a.beat))
        add(max(points[-1].beat, 0.0), points[-1].value)
        if out[0][0] > 0:  # before the first point, its value applies
            if out[0][1] == points[0].value:
                out[0] = (0.0, out[0][1])
            else:
                out.insert(0, (0.0, points[0].value))
        return out

    def time(self, beat: float) -> float:
        i = max(bisect.bisect_right(self.beats, beat) - 1, 0)
        return self.times[i] + (beat - self.beats[i]) * 60 / self.bpms[i]

    def boundaries(self, b0: float, b1: float) -> list[float]:
        """Beats strictly between b0 and b1 where the tempo changes."""
        return self.beats[bisect.bisect_right(self.beats, b0) : bisect.bisect_left(self.beats, b1)]

    def summary(self) -> str:
        if len(self.bpms) == 1:
            return f"{self.bpms[0]:.4g}"
        return f"{min(self.bpms):.4g}–{max(self.bpms):.4g}, changes {len(self.bpms) - 1}"


# ── Automation ───────────────────────────────────────────────────────────────


def simplify(line: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    """Drops points that lie on the straight line between their neighbours (Ramer–Douglas–Peucker)."""
    if len(line) < 3:
        return line
    keep = [False] * len(line)
    keep[0] = keep[-1] = True
    stack = [(0, len(line) - 1)]
    while stack:
        i, j = stack.pop()
        (x0, y0), (x1, y1) = line[i], line[j]
        worst, at = eps, None
        for k in range(i + 1, j):
            x, y = line[k]
            off = abs(y - (y0 + (y1 - y0) * (x - x0) / (x1 - x0))) if x1 != x0 else abs(y - y0)
            if off > worst:
                worst, at = off, k
        if at is not None:
            keep[at] = True
            stack += [(i, at), (at, j)]
    return [p for p, k in zip(line, keep) if k]


def _bezier(a: ableton.Point, b: ableton.Point) -> list[tuple[float, float]]:
    c1x, c1y, c2x, c2y = a.curve
    out = []
    for k in range(1, CURVE_STEPS):
        t = k / CURVE_STEPS
        u = 1 - t
        x = 3 * u * u * t * c1x + 3 * u * t * t * c2x + t**3
        y = 3 * u * u * t * c1y + 3 * u * t * t * c2y + t**3
        out.append((a.beat + (b.beat - a.beat) * x, a.value + (b.value - a.value) * y))
    return sorted(out)


def envelope(points: list[ableton.Point], tempo: TempoMap, *, step: bool = False, value=lambda v: v) -> list[tuple[float, float, int]]:
    """Ableton automation points (beats) → REAPER envelope points (seconds, value, shape)."""
    if not points:
        return []
    if step:
        out: list[tuple[float, float, int]] = []
        for p in points:
            t, v = tempo.time(max(p.beat, 0.0)), value(p.value)
            if out and abs(out[-1][0] - t) < 1e-9:
                out[-1] = (t, v, 1)
            elif not out or out[-1][1] != v:
                out.append((t, v, 1))
        return out

    # Polyline in beats; a repeated beat is a jump in value.
    line: list[tuple[float, float]] = []
    for a, b in zip(points, points[1:]):
        line.append((a.beat, a.value))
        if a.curve and b.beat > a.beat and b.value != a.value:
            line += _bezier(a, b)
    line.append((points[-1].beat, points[-1].value))

    # Everything before the start of the arrangement collapses into the value at zero.
    before = [p for p in line if p[0] <= 0]
    after = [p for p in line if p[0] > 0]
    if before:
        b0, v0 = before[-1]
        if after and b0 > ableton.BEFORE_START and b0 < 0:
            b1, v1 = after[0]
            v0 += (v1 - v0) * (0 - b0) / (b1 - b0)
        line = [(0.0, v0)] + after

    out, shift = [], 0
    for (b0, v0), (b1, v1) in zip(line, line[1:] + [line[-1]]):
        t0 = tempo.time(b0)
        if out and t0 - out[-1][0] < 1e-9:
            shift += 1  # a second point at the same time is a jump: shift it by a microsecond so the order is kept
        else:
            shift = 0
        out.append((t0 + shift * 1e-6, value(v0), 0))
        knees = tempo.boundaries(b0, b1) if v1 != v0 else []
        if knees:
            # A line that is straight in beats bends in seconds where the tempo changes.
            segment = [(tempo.time(b0), value(v0))] + [(tempo.time(x), value(v0 + (v1 - v0) * (x - b0) / (b1 - b0))) for x in knees] + [(tempo.time(b1), value(v1))]
            out += [(t, v, 0) for t, v in simplify(segment, 1e-3 * abs(value(v1) - value(v0)))[1:-1]]
    return out


# ── Clips ────────────────────────────────────────────────────────────────────


def warp(markers: list[tuple[float, float]], beat: float) -> float:
    """Position in the file (seconds) for a clip beat: linear between warp markers, beyond the ends along the outermost segment."""
    i = min(max(bisect.bisect_right([b for _, b in markers], beat) - 1, 0), len(markers) - 2)
    (s0, b0), (s1, b1) = markers[i], markers[i + 1]
    return s0 + (s1 - s0) * (beat - b0) / (b1 - b0)


def unwarp(markers: list[tuple[float, float]], sec: float) -> float:
    i = min(max(bisect.bisect_right([s for s, _ in markers], sec) - 1, 0), len(markers) - 2)
    (s0, b0), (s1, b1) = markers[i], markers[i + 1]
    return b0 + (b1 - b0) * (sec - s0) / (s1 - s0)


def runs(clip: ableton.Clip) -> tuple[list[tuple[float, float, float]], bool]:
    """Clip passes: (start in the arrangement, end, position in the clip). A looped clip has several passes."""
    looped = clip.loop_on and clip.loop_end - clip.loop_start > 1e-9 and (clip.warped or clip.midi)
    if not looped:
        return [(clip.start, clip.end, clip.loop_start + clip.start_rel)], False
    out, pos, at = [], clip.start, clip.loop_start + clip.start_rel
    while pos < clip.end - 1e-9 and len(out) < MAX_RUNS:
        span = min(clip.loop_end - at, clip.end - pos)
        if span > 1e-9:
            out.append((pos, pos + span, at))
            pos += span
        at = clip.loop_start
    return out, pos < clip.end - 1e-9


def audio_items(clip: ableton.Clip, tempo: TempoMap, file: str) -> tuple[list[rpp.Item], list[str]]:
    notes = []
    t_start, t_end = tempo.time(clip.start), tempo.time(clip.end)
    if not clip.warped or len(clip.markers) < 2 or any(b1 <= b0 or s1 <= s0 for (s0, b0), (s1, b1) in zip(clip.markers, clip.markers[1:])):
        if clip.warped:
            notes.append("warp markers unreadable — clip placed without stretching")
        length = t_end - t_start
        return [rpp.Item(
            t_start, length, clip.name, clip.disabled, min(clip.fade_in, length), min(clip.fade_out, length),
            file, offset=clip.loop_start + clip.start_rel, gain=clip.gain,
        )], notes

    markers = clip.markers
    file_start = unwarp(markers, 0.0)
    passes, cut = runs(clip)
    if cut:
        notes.append(f"clip loop unrolled for the first {MAX_RUNS} repeats only")
    items = []
    for a0, a1, pos in passes:
        if pos < file_start:  # before the start of the file Ableton plays silence
            skip = min(file_start - pos, a1 - a0)
            a0, pos = a0 + skip, pos + skip
        if a1 - a0 <= 1e-9:
            continue
        beats = {a0, a1, *tempo.boundaries(a0, a1)}
        beats |= {a0 + (b - pos) for _, b in markers if pos < b < pos + (a1 - a0)}
        t0 = tempo.time(a0)
        line = simplify([(tempo.time(b) - t0, warp(markers, pos + (b - a0))) for b in sorted(beats)], 1e-6)
        item = rpp.Item(
            t0, line[-1][0], clip.name, clip.disabled, file=file, gain=clip.gain,
            pitch=0.0 if clip.warp_mode == 3 else clip.pitch, preserve_pitch=clip.warp_mode != 3,
        )
        if len(line) == 2:
            item.offset, item.rate = line[0][1], (line[1][1] - line[0][1]) / line[1][0]
        else:
            item.stretch = line
        items.append(item)
    if items:
        if abs(items[0].position - t_start) < 1e-9:
            items[0].fade_in = min(tempo.time(clip.start + clip.fade_in) - t_start, items[0].length)
        items[-1].fade_out = min(t_end - tempo.time(clip.end - clip.fade_out), items[-1].length)
    return items, notes


CONTROLLER_STEPS = 32  # controller messages per beat during a smooth change


def controller_message(number: int, value: float) -> tuple[int, int, int]:
    """MIDI message for a clip envelope target: 0 is pitch bend, 1 is channel pressure, above that controller n − 2."""
    if number == 0:
        bend = min(max(round(value) + 8192, 0), 16383)
        return 0xE0, bend & 0x7F, bend >> 7
    level = min(max(round(value), 0), 127)
    return (0xD0, level, 0) if number == 1 else (0xB0, number - 2, level)


def controller_events(number: int, points: list[ableton.Point], pos: float, span: float, tick) -> list[tuple]:
    """Controller envelope over one clip pass [pos, pos + span) → MIDI messages. tick maps a clip beat to a tick."""
    beats = [p.beat for p in points]

    def value_at(beat: float) -> float:
        i = bisect.bisect_right(beats, beat) - 1
        if i < 0:
            return points[0].value
        if i == len(points) - 1 or points[i + 1].beat <= points[i].beat:
            return points[i].value
        a, b = points[i], points[i + 1]
        return a.value + (b.value - a.value) * (beat - a.beat) / (b.beat - a.beat)

    moments = {pos} | {b for b in beats if pos < b < pos + span}
    for a, b in zip(points, points[1:]):
        lo, hi = max(a.beat, pos), min(b.beat, pos + span)
        if hi > lo and a.value != b.value:
            steps = math.ceil((hi - lo) * CONTROLLER_STEPS)
            moments |= {lo + (hi - lo) * k / steps for k in range(1, steps)}
    out, last = [], None
    for beat in sorted(moments):
        message = controller_message(number, value_at(beat))
        if message != last:
            out.append((tick(beat), *message, False))
            last = message
    return out


def midi_item(clip: ableton.Clip, tempo: TempoMap) -> rpp.Item:
    events = []
    for a0, a1, pos in runs(clip)[0]:
        for number, points in clip.controllers.items():
            events += controller_events(number, points, pos, a1 - a0, lambda beat, a0=a0, pos=pos: round((a0 + (beat - pos) - clip.start) * rpp.PPQ))
        for key, time, duration, velocity, enabled in clip.notes:
            if pos - 1e-9 <= time < pos + (a1 - a0) - 1e-9:
                on = a0 + (time - pos)
                off = min(on + duration, a1)  # a note does not outlive the end of its pass
                tick = round((on - clip.start) * rpp.PPQ)
                events.append((tick, 0x90, key, velocity, not enabled))
                events.append((max(round((off - clip.start) * rpp.PPQ), tick + 1), 0x80, key, 0, not enabled))
    t0 = tempo.time(clip.start)
    return rpp.Item(t0, tempo.time(clip.end) - t0, clip.name, clip.disabled, events=events, ticks=round((clip.end - clip.start) * rpp.PPQ))


# ── Plugins ──────────────────────────────────────────────────────────────────


class Resolver:
    """Names under which REAPER will add the Ableton project's plugins. Lookup goes by exact
    identifiers from REAPER's plugin lists; the name only serves to find a plugin in another format."""

    def __init__(self):
        self.vst3: dict[str, str] = {}
        self.vst2: dict[str, str] = {}
        self.au: dict[str, str] = {}
        self.au_codes: dict[str, str] = {}
        self.files: dict[str, str] = {}  # name to add by → plugin file as REAPER recorded it
        self._ara: dict[str, bool] = {}
        path = plugins._first("reaper-vstplugins*.ini")
        ini = plugins._ini(path) if path else None
        disk = plugins._on_disk()
        for key, value in (ini["vstcache"].items() if ini and ini.has_section("vstcache") else ()):
            parts = value.split(",", 2)
            file = key.split("<")[0]
            if len(parts) < 3 or parts[2] == "<SHELL>":
                continue
            name, vendor = plugins._split_name(parts[2].removesuffix("!!!VSTi"))
            if not plugins.builtin(file, vendor) and plugins.cache_key(file) not in disk:
                continue  # REAPER remembers the plugin, but its file is gone
            pinned = f"{name} ({vendor})" if vendor else name
            uid, _, guid = parts[1].partition("{")
            if guid:
                self.vst3[guid.upper()] = f"VST3:{pinned}"
                self.files[f"VST3:{pinned}"] = file
            else:
                self.vst2[uid] = f"VST:{pinned}"
        path = plugins._first("reaper-auplugins*.ini", skip="-bc")
        ini = plugins._ini(path) if path else None
        for key in (ini["auplugins"] if ini and ini.has_section("auplugins") else ()):
            self.au[key.lower()] = f"AU:{key}"
        path = plugins._first("reaper-auplugins*-bc.ini")
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if path else ():
            m = re.match(r'AU "([^"]+)" "[^"]*" \d+ \d+ (\d+) (\d+) (\d+)', line)
            if m:
                self.au_codes[" ".join(m.groups()[1:])] = f"AU:{m.group(1)}"
        self.by_name = {p.name.lower(): p.add for p in plugins.scan()[0]}

    def find(self, device: ableton.Device) -> tuple[str | None, bool]:
        """(name to add by, whether it is the same format). Another format will not accept the state."""
        exact = {
            "VST3": lambda: self.vst3.get(device.uid),
            "VST": lambda: self.vst2.get(device.uid),
            "AU": lambda: self.au.get(f"{device.vendor}: {device.name}".lower()) or self.au_codes.get(device.uid),
        }[device.kind]()
        if exact:
            return exact, True
        return self.by_name.get(device.name.lower()), False

    def may_be_ara(self, add: str) -> bool:
        """Whether the plugin may turn out to be an ARA plugin (Melodyne, VocAlign, Vovious): its VST3
        file has an ARA class. A rough sign: in a shared shell (Waves) every plugin has it at once;
        REAPER makes the final call (import.lua: probe_ara)."""
        file = self.files.get(add)
        if file is None:
            return False
        if file not in self._ara:
            self._ara[file] = False
            for bundle in _vst3_bundles().get(plugins.cache_key(file), ()):
                for binary in _vst3_binaries(bundle):
                    try:
                        with open(binary, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
                            self._ara[file] |= data.find(b"ARA Main Factory Class") >= 0
                    except (OSError, ValueError):
                        pass
        return self._ara[file]


def _vst3_binaries(bundle: Path) -> list[Path]:
    """The plugin's code inside a VST3. macOS: the bundle's Contents/MacOS. Windows: Contents/<arch>-win
    (x86_64-win, arm64ec-win, arm64-win…) or, in older plugins, the .vst3 file itself."""
    if bundle.is_file():
        return [bundle]
    if compat.WINDOWS:
        return sorted(p for p in (bundle / "Contents").glob("*-win/*") if p.is_file())
    return list((bundle / "Contents" / "MacOS").glob("*"))


@functools.cache
def _vst3_bundles() -> dict[str, list[Path]]:
    """VST3 plugins on disk, keyed by file name in the form REAPER stores it."""
    found: dict[str, list[Path]] = {}
    windows = compat.WINDOWS

    def walk(folder: Path):
        try:
            entries = list(folder.iterdir())
        except OSError:
            return
        for entry in entries:
            if (entry.suffix.lower() if windows else entry.suffix) == ".vst3":
                found.setdefault(plugins.cache_key(entry.name), []).append(entry)
            elif entry.is_dir():
                walk(entry)

    for folder in plugins.vst3_folders():
        walk(folder)
    return found


def state_file(device: ableton.Device, path: Path) -> Path | None:
    """Writes the plugin state to a file that bridge/import.lua understands."""
    if not device.state:
        return None
    if device.kind == "AU":
        path = path.with_suffix(".plist")
        path.write_bytes(device.state)
        return path
    if device.kind == "VST3":
        return vst3_state_file(device.state, device.controller, path)
    path = path.with_suffix(".b64")
    path.write_text(base64.b64encode(device.state).decode(), encoding="utf-8")
    return path


def vst3_state_file(processor: bytes, controller: bytes, path: Path) -> Path:
    """VST3 state in the form REAPER stores it: processor state length and data, then
    controller state length and data, as base64 for vst_chunk."""
    raw = struct.pack("<II", len(processor), 1) + processor + struct.pack("<II", len(controller), 0) + controller
    path = path.with_suffix(".b64")
    path.write_text(base64.b64encode(raw).decode(), encoding="utf-8")
    return path


# Trailers that FabFilter's VST3 versions append to the two halves of their state. Without the
# controller trailer the plugin passes audio, but its parameters stay at defaults (verified on Pro-Q 4).
FABFILTER_PROCESSOR_END = b"FFpr" + struct.pack("<II", 1, 0)
FABFILTER_CONTROLLER_END = b"FFed" + bytes(8)


def au_state_for_vst3(device: ableton.Device) -> tuple[bytes, bytes] | None:
    """AU plugin state for its VST3 version: (processor, controller), where both formats store
    the same bytes inside. Otherwise None: the plugin is then added with default settings.
    - FabFilter: the plist key FabFilterPluginState is an FFBS block (header, parameter count,
      float32 values), followed by what VST3 keeps in the controller (preset name, metadata);
    - JUCE plugins: the plist key jucePluginState is exactly what the VST3 version returns as
      its processor state; their controller is empty."""
    if device.kind != "AU" or not device.state:
        return None
    try:
        preset = plistlib.loads(device.state)
    except Exception:
        return None
    if not isinstance(preset, dict):
        return None
    ff = preset.get("FabFilterPluginState")
    if isinstance(ff, bytes) and ff[:4] == b"FFBS" and len(ff) >= 12:
        end = 12 + 4 * struct.unpack_from("<I", ff, 8)[0]
        if end > len(ff):
            return None
        return ff[:end] + FABFILTER_PROCESSOR_END, ff[end:] + FABFILTER_CONTROLLER_END
    juce = preset.get("jucePluginState")
    if isinstance(juce, bytes) and juce:
        return juce, b""
    return None


def flatten(devices: list, forced_off: bool = False, where: str = ""):
    """Chain devices in order, racks expanded: (device, whether it is enabled, where it sat, notes)."""
    for dev in devices:
        if not isinstance(dev, ableton.Rack):
            yield dev, dev.on and not forced_off, where, []
            continue
        parallel = len(dev.branches) > 1
        inside = f'rack "{dev.name}"'
        for branch in dev.branches:
            notes = []
            if parallel:
                notes.append("parallel rack chain — added disabled")
            elif abs(branch.vol - 1) > 1e-3 or abs(branch.pan) > 1e-3:
                notes.append("rack chain volume and pan not imported")
            for inner in flatten(branch.devices, forced_off or parallel or not dev.on or not branch.on, f"{where}, {inside}" if where else inside):
                yield inner[0], inner[1], inner[2], notes + inner[3]


# ── Building the project ─────────────────────────────────────────────────────


@dataclass
class Options:
    copy_media: bool = False
    use_freeze: bool = True


def write_points(path: Path, points: list[tuple[float, float, int]]) -> str:
    path.write_text("t\tv\tshape\n" + "".join(f"{t!r}\t{v!r}\t{shape}\n" for t, v, shape in points), encoding="utf-8", newline="\n")
    return str(path)


def build(project: ableton.Project, out_dir: Path, data: Path, resolver: Resolver, options: Options):
    """Ableton model → REAPER project, a plan for the bridge, and a report. Writes state and point files to data."""
    (data / "states").mkdir(parents=True, exist_ok=True)
    (data / "envelopes").mkdir(exist_ok=True)
    als_dir = compat.absolute(project.path.parent)
    master = project.master
    tempo_id = next((tid for tid, t in master.targets.items() if t == ("tempo",)), None)
    tempo = TempoMap(project.tempo, master.automation.get(tempo_id, []))

    source = project.tracks + project.returns
    index = {t.id: i for i, t in enumerate(source)}
    by_id = {t.id: t for t in source}
    label = lambda i: f"{i + 1} {source[i].name}"  # noqa: E731

    report = {
        "source": str(project.path), "live": project.creator, "tempo": tempo.summary(),
        "tracks": len(source), "folders": 0, "returns": len(project.returns),
        "items": 0, "midi_items": 0, "markers": len(project.locators),
        "plugins": {"total": 0, "planned": 0, "other_format": [], "translated": [], "missing": [], "no_state": [], "ara": []},
        "native": [], "automation": {"mixer": 0, "plugin_envelopes": 0, "skipped": []},
        "media": {"inside": 0, "outside": [], "copied": 0, "missing": []},
        "frozen": [], "routing": [], "clips": [], "no_instrument": [],
        "skipped": {"take_lane_clips": 0, "session_clips": 0, "clip_envelopes": 0},
    }

    files: dict[PurePath, str | None] = {}

    def media(path: PurePath | None) -> str | None:
        if path is None:
            return None
        if path not in files:
            # A pure path is a full path written on the other system (ableton._file): it cannot be here.
            real = compat.absolute(path) if isinstance(path, Path) else None
            if real is None or not real.is_file():
                report["media"]["missing"].append(str(path))
                files[path] = None
            elif real.is_relative_to(als_dir):
                report["media"]["inside"] += 1
                # A relative path survives moving the project folder, if the REAPER project lives inside it.
                files[path] = os.path.relpath(real, out_dir) if out_dir.is_relative_to(als_dir) else str(real)
            elif options.copy_media:
                target = out_dir / "media" / real.name
                n = 1
                while target.exists() and target.stat().st_size != real.stat().st_size:
                    target = target.with_stem(f"{real.stem}-{n}")
                    n += 1
                target.parent.mkdir(exist_ok=True)
                if not target.exists():
                    shutil.copy2(real, target)
                report["media"]["copied"] += 1
                files[path] = os.path.relpath(target, out_dir)
            else:
                report["media"]["outside"].append(str(real))
                files[path] = str(real)
        return files[path]

    def depth(track: ableton.Track) -> int:
        d = 0
        while track.group in by_id:
            track, d = by_id[track.group], d + 1
        return d

    depths = [depth(t) for t in source] + [0]
    out = rpp.Project(tempo.bpms[0], project.timesig, master_vol=0.0 if master.vol <= ableton.SILENCE else master.vol, master_pan=master.pan)
    if len(tempo.beats) > 1:
        out.tempo_points = list(zip(tempo.times, tempo.bpms))
    out.markers = [(tempo.time(beat), name) for beat, name in project.locators if beat >= 0]
    for i, t in enumerate(source):
        change = depths[i + 1] - depths[i]
        rgb = PALETTE[t.color] if 0 <= t.color < len(PALETTE) else None
        out.tracks.append(rpp.Track(
            t.name, (rgb >> 16, rgb >> 8 & 255, rgb & 255) if rgb is not None else None,
            0.0 if t.vol <= ableton.SILENCE else t.vol, t.pan, not t.on, (1, 1) if change > 0 else (2, change) if change < 0 else (0, 0),
            pan_law=rpp.ABLETON_PAN_LAW,
        ))
        report["folders"] += change > 0

    plan = []  # one per track with plugins: {"track": number from 1 (0 is the master), "name", "channels", "fx": [...]}

    def convert(t: ableton.Track, i: int | None):
        """Automation, sends, clips and plugin plan of one track. i is its index in the project, None for the master."""
        rt = out.tracks[i] if i is not None else None
        where = label(i) if i is not None else "Master"
        frozen = options.use_freeze and t.frozen and bool(t.freeze_clips)
        entry = {"track": i + 1 if i is not None else 0, "name": t.name, "fx": []}

        # Plugins
        slots: dict[int, dict] = {}  # device id → plan entry
        natives: dict[int, dict] = {}  # native device id → report entry
        has_instrument = False
        for k, (dev, on, inside, notes) in enumerate(flatten(t.devices)):
            place = f"{where}" + (f" ({inside})" if inside else "")
            if dev.kind == "native":
                if dev.tag not in ableton.SILENT_NATIVE:
                    natives[id(dev)] = {"track": where, "device": dev.name, "tag": dev.tag, "on": on, "inside": inside, "settings": dev.settings, "automated": []}
                    report["native"].append(natives[id(dev)])
                continue
            report["plugins"]["total"] += 1
            add, exact = resolver.find(dev)
            title = f"{dev.name} ({dev.kind})"
            if not add:
                report["plugins"]["missing"].append({"track": place, "plugin": title})
                continue
            fx = {"add": [add], "fmt": dev.kind, "label": title, "on": on and not frozen, "envelopes": [], "notes": list(notes)}
            if resolver.may_be_ara(add):
                fx["maybe_ara"] = True
            moved = None if exact or not add.startswith("VST3:") else au_state_for_vst3(dev)
            if exact:
                state = state_file(dev, data / "states" / f"{entry['track']:03d}-{k:02d}")
                if state:
                    fx["state"] = str(state)
                else:
                    report["plugins"]["no_state"].append({"track": place, "plugin": title})
            elif moved:
                # VST3 goes in: the state is in its format, the bridge writes it through vst_chunk.
                fx["fmt"] = "VST3"
                fx["state"] = str(vst3_state_file(*moved, data / "states" / f"{entry['track']:03d}-{k:02d}"))
                fx["notes"].append(f"REAPER has no {dev.kind} version — added VST3 with settings converted from {dev.kind}")
                report["plugins"]["translated"].append({"track": place, "plugin": title, "added": add})
            else:
                fx["on"] = False
                fx["notes"].append(f"REAPER has no {dev.kind} version — added {add.split(':')[0]} with default settings, disabled")
                report["plugins"]["other_format"].append({"track": place, "plugin": title, "added": add})
            has_instrument |= dev.instrument and bool(exact or moved)
            slots[id(dev)] = fx
            entry["fx"].append(fx)
            report["plugins"]["planned"] += 1
        if t.kind == "midi" and not has_instrument and not frozen and t.clips:
            report["no_instrument"].append({"track": where, "devices": [n["device"] for n in natives.values()]})

        # Automation
        for tid, points in t.automation.items():
            target = t.targets.get(tid, ("other", "unknown target"))
            kind = target[0]
            if kind in ("tempo", "timesig"):
                if kind == "timesig" and len({p.value for p in points}) > 1:
                    report["automation"]["skipped"].append({"track": where, "what": "time signature change mid-song"})
                continue
            if kind == "volume":
                points_ = envelope(points, tempo, value=lambda v: 0.0 if v <= ableton.SILENCE else v)
                if rt:
                    rt.envelopes.append(rpp.Envelope("VOLENV2", points_))
                    rt.vol = 1.0
                else:
                    out.master_envelopes.append(rpp.Envelope("VOLENV2", points_))
                    out.master_vol = 1.0
            elif kind == "pan":
                # REAPER's pan envelope is inverted: +1 is left.
                points_ = envelope(points, tempo, value=lambda v: -v)
                if rt:
                    rt.envelopes.append(rpp.Envelope("PANENV2", points_))
                    rt.pan = 0.0
                else:
                    out.master_envelopes.append(rpp.Envelope("PANENV2", points_))
                    out.master_pan = 0.0
            elif kind == "mute" and rt:
                rt.envelopes.append(rpp.Envelope("MUTEENV", envelope(points, tempo, step=True)))
                rt.mute = False
            elif kind == "send" and rt:
                continue  # sends are handled below, together with the receiving track
            elif kind == "param" and id(target[1]) in slots:
                param: ableton.Param = target[2]
                span = param.hi - param.lo
                if param.steps > 1:
                    points_ = envelope(points, tempo, step=True, value=lambda v, n=param.steps: min(max(v / (n - 1), 0.0), 1.0))
                else:
                    points_ = envelope(points, tempo, value=lambda v, lo=param.lo, s=span: min(max((v - lo) / s, 0.0), 1.0) if s else 0.0)
                fx = slots[id(target[1])]
                fx["envelopes"].append({"param": param.name, "file": write_points(data / "envelopes" / f"{entry['track']:03d}-{tid}.tsv", points_)})
                report["automation"]["plugin_envelopes"] += 1
                continue
            elif kind == "on" and id(target[1]) in slots:
                points_ = envelope(points, tempo, step=True, value=lambda v: 1.0 - v)
                slots[id(target[1])]["bypass"] = write_points(data / "envelopes" / f"{entry['track']:03d}-{tid}.tsv", points_)
                report["automation"]["plugin_envelopes"] += 1
                continue
            else:
                if kind == "native":
                    if id(target[1]) in natives:
                        natives[id(target[1])]["automated"].append(target[2])
                    what = f"{target[1].name}: {target[2]}"
                elif kind in ("on", "param"):
                    what = f"{target[1].name}: " + ("on/off" if kind == "on" else target[2].name) + (" (native device)" if target[1].kind == "native" else " (plugin not in REAPER)")
                elif kind == "rack_on":
                    what = f'rack "{target[1].name}" on/off'
                else:
                    what = str(target[-1])
                report["automation"]["skipped"].append({"track": where, "what": what})
                continue
            report["automation"]["mixer"] += 1

        if rt is None:
            if entry["fx"]:
                plan.append(entry)
            return

        # Sends to returns
        targets_by_send = {target[1]: tid for tid, target in t.targets.items() if target[0] == "send"}
        for s, send in enumerate(t.sends[: len(project.returns)]):
            points = t.automation.get(targets_by_send.get(s))
            if (send.gain <= ableton.SILENCE and not points) or len(project.tracks) + s == i:
                continue
            recv = rpp.Receive(i, 3 if s < len(project.sends_pre) and project.sends_pre[s] else 0, send.gain, not send.on)
            if points:
                recv.envelope = rpp.Envelope("AUXVOLENV", envelope(points, tempo, value=lambda v: 0.0 if v <= ableton.SILENCE else v))
                recv.vol = 1.0
                report["automation"]["mixer"] += 1
            out.tracks[len(project.tracks) + s].receives.append(recv)

        # Output that goes neither to the master nor to the track's own group
        m = re.fullmatch(r"AudioOut/Track\.(\d+)/.*", t.output)
        if m and m.group(1) in index:
            rt.main_send = False
            out.tracks[index[m.group(1)]].receives.append(rpp.Receive(i))
            report["routing"].append(f"{where}: output to track {label(index[m.group(1)])} — made a send, master send disabled")
        elif t.output == "AudioOut/None":
            rt.main_send = False
            report["routing"].append(f"{where}: no output (sends only)")
        elif t.output == "AudioOut/Main" and t.group in by_id:
            report["routing"].append(f"{where}: in Ableton goes past its group straight to the master — in REAPER it goes through the folder")
        elif t.output not in ("AudioOut/Main", "AudioOut/GroupTrack"):
            report["routing"].append(f"{where}: output {t.output} not imported — goes to the master")

        # Sidechain: the source arrives on channels 3/4 of the track with the plugin
        seen = set()
        for dev, _, _, _ in flatten(t.devices):
            m = re.fullmatch(r"AudioIn/Track\.(\d+)/(\w+)", getattr(dev, "sidechain", "") or "")
            if not m or m.group(1) not in index or m.groups() in seen:
                continue
            seen.add(m.groups())
            rt.receives.append(rpp.Receive(index[m.group(1)], {"PreFxOut": 1, "PostFxOut": 3}.get(m.group(2), 0), dst_chan=2))
            rt.channels = 4
            report["routing"].append(f"{where}: sidechain for {dev.name} from {label(index[m.group(1)])} — on channels 3/4; check the external input in the plugin")

        # Clips
        if t.frozen and t.freeze_clips:
            report["frozen"].append({"track": where, "used": frozen})
        for clip in t.freeze_clips if frozen else t.clips:
            report["skipped"]["clip_envelopes"] += clip.envelopes
            if clip.midi:
                rt.items.append(midi_item(clip, tempo))
                report["midi_items"] += 1
                continue
            file = media(clip.file)
            if file is None:
                continue
            made, notes = audio_items(clip, tempo, file)
            rt.items += made
            report["clips"] += [f'{where}, clip "{clip.name}": {n}' for n in notes]
        report["items"] += len(rt.items)
        report["skipped"]["take_lane_clips"] += t.take_lane_clips
        report["skipped"]["session_clips"] += t.session_clips
        if entry["fx"]:
            entry["channels"] = rt.channels
            plan.append(entry)

    for i, t in enumerate(source):
        convert(t, i)
    convert(master, None)
    return out, plan, report, tempo


# ── Bridge ───────────────────────────────────────────────────────────────────


def to_lua(value) -> str:
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
        return f'"{escaped}"'
    if isinstance(value, dict):
        return "{" + ", ".join(f"[{to_lua(k)}] = {to_lua(v)}" for k, v in value.items()) + "}"
    return "{" + ", ".join(to_lua(v) for v in value) + "}"


def _load() -> str:
    return "local imp = rx.import() "


def workbench(unsaved_ok: bool, timeout: float) -> str:
    """Empty REAPER tab where the plugins are assembled. Returns the token by which the bridge recognises it.

    Plugins load in the REAPER the user has open: if a plugin crashes, unsaved work in every
    tab is lost, so the import does not start while there is any.
    """
    host = client.call(_load() + "return imp.host()", timeout=timeout)
    # The tab of an interrupted import does not count: it holds only temporary tracks.
    unsaved = [p["path"] or "unsaved project" for p in host["projects"] if p["dirty"] and p["tracks"] > 0 and not p.get("workbench")]
    if unsaved and not unsaved_ok:
        raise ImportFailed(
            f"REAPER has unsaved changes ({', '.join(unsaved)}). Plugins from Ableton will load into this same "
            "REAPER: if a plugin crashes, the changes are lost. Save the project and retry (or --unsaved-ok)"
        )
    if host["active_tracks"] > 0 and not host.get("workbench"):
        raise ImportFailed(
            "an empty project tab is needed in REAPER: open one (File → New project tab; close the Project Settings window "
            "if it appears) and retry. The plugins are assembled there and the finished project opens in it"
        )
    token = uuid.uuid4().hex
    client.call(_load() + f"return imp.workbench({to_lua(token)})", timeout=timeout)
    return token


def chains(plan: list[dict], out: rpp.Project, data: Path, report: dict, token: str, timeout: float) -> None:
    """Plugin blocks: REAPER builds each track's FX chain on a temporary track and returns it as text."""
    (data / "chains").mkdir(exist_ok=True)
    done = {"loaded": 0, "with_state": 0, "state_failed": [], "not_added": [], "no_param": [], "envelopes": 0, "notes": []}
    report["plugins"]["result"] = done

    # REAPER loads ARA plugins its own way: the state from Ableton does not apply to them, and a second
    # one on a track brings up a modal window. Candidates are probed one at a time and kept out of the chains.
    candidates = sorted({fx["add"][0] for entry in plan for fx in entry["fx"] if fx.get("maybe_ara")})
    ara = set()
    if candidates:
        found = client.call(_load() + f"return imp.probe_ara({to_lua(token)}, {to_lua(candidates)})", timeout=max(timeout, 900))
        ara = {name for name, yes in dict(found).items() if yes}

    for entry in plan:
        where = f"{entry['track']} {entry['name']}" if entry["track"] else "Master"
        report["plugins"]["ara"] += [{"track": where, "plugin": fx["label"]} for fx in entry["fx"] if fx["add"][0] in ara]
        entry["fx"] = [fx for fx in entry["fx"] if fx["add"][0] not in ara]
        if not entry["fx"]:
            continue
        file = data / "chains" / f"{entry['track']:03d}.txt"
        try:
            code = f"return imp.build_chain({to_lua(token)}, {to_lua(entry['fx'])}, {to_lua(str(file))}, {entry.get('channels', 2)})"
            result = client.call(_load() + code, timeout=max(timeout, 900))
        except client.BridgeError as e:
            names = ", ".join(fx["label"] for fx in entry["fx"])
            raise ImportFailed(f'plugin import interrupted on track "{where}" ({names}): {e}') from None
        if result["written"]:
            if entry["track"]:
                out.tracks[entry["track"] - 1].fxchain = file.read_text(encoding="utf-8")
            else:
                out.master_fxchain = file.read_text(encoding="utf-8")
        for fx, res in zip(entry["fx"], result["fx"]):
            if res.get("error"):
                done["not_added"].append({"track": where, "plugin": fx["label"]})
                continue
            done["loaded"] += 1
            done["envelopes"] += res.get("envelopes", 0)
            if "state" in fx and res.get("state"):
                done["with_state"] += 1
            elif "state" in fx:
                done["state_failed"].append({"track": where, "plugin": fx["label"]})
            for name in res.get("no_param") or ():
                done["no_param"].append({"track": where, "plugin": fx["label"], "param": name})
            for note in fx["notes"]:
                done["notes"].append({"track": where, "plugin": fx["label"], "note": note})


def open_project(rpp_path: Path, tempo: TempoMap, report: dict, token: str, timeout: float) -> None:
    """Opens the finished project in place of the workbench and checks that the files opened and the tempo matches the calculation."""
    probe = [tempo.beats[-1] + 64.0]
    opened = client.call(_load() + f"return imp.open({to_lua(token)}, {to_lua(str(rpp_path))}, {to_lua(probe)})", timeout=max(timeout, 900))
    report["reaper"] = {"tracks": opened["tracks"], "items": opened["items"], "fx": opened["fx"], "offline": list(opened["offline"])}
    drift = abs(opened["times"][0] - tempo.time(probe[0]))
    if drift > 1e-3:
        report["reaper"]["tempo_drift"] = drift


# ── Report ───────────────────────────────────────────────────────────────────


def _top(items: list[str], limit: int = 8) -> str:
    counts = Counter(items)
    shown = [f"{name} ×{n}" if n > 1 else name for name, n in counts.most_common(limit)]
    return ", ".join(shown) + (f" and {len(counts) - limit} more" if len(counts) > limit else "")


def summary(report: dict, rpp_path: Path, data: Path) -> str:
    p, a, m, s = report["plugins"], report["automation"], report["media"], report["skipped"]
    lines = [
        f"{Path(report['source']).name} ({report['live']}) → {rpp_path}",
        f"tracks {report['tracks']} (folders {report['folders']}, returns {report['returns']}) · items {report['items']} (MIDI {report['midi_items']}) · "
        f"markers {report['markers']} · tempo {report['tempo']}",
    ]
    result = p.get("result")
    if result:
        moved = f" (of these, converted from AU to VST3: {len(p['translated'])})" if p.get("translated") else ""
        lines.append(f"plugins in Ableton {p['total']} → in REAPER with settings {result['with_state']}{moved}")
        lines.append(f"automation: mixer envelopes {a['mixer']} · plugin parameters {result['envelopes']} of {a['plugin_envelopes']}")
    else:
        lines.append(f"plugins in Ableton {p['total']} — not imported")
        lines.append(f"automation: mixer envelopes {a['mixer']} · plugin parameters not imported")

    problems = []
    if p["missing"]:
        problems.append(f"plugins not found in REAPER ({len(p['missing'])}): " + _top([x["plugin"] for x in p["missing"]]))
    if p["ara"]:
        problems.append(f"ARA plugins not added — they work differently in REAPER and will not pick up edits made in Ableton ({len(p['ara'])}): " + _top([x["plugin"] for x in p["ara"]]))
    if p["other_format"]:
        problems.append(f"plugin available only in another format — added disabled, without settings ({len(p['other_format'])}): " + _top([x["plugin"] for x in p["other_format"]]))
    if result and result["not_added"]:
        problems.append(f"REAPER could not add ({len(result['not_added'])}): " + _top([x["plugin"] for x in result["not_added"]]))
    if result and result["state_failed"]:
        problems.append(f"plugin did not accept its settings ({len(result['state_failed'])}): " + _top([x["plugin"] for x in result["state_failed"]]))
    if p["no_state"]:
        problems.append(f"no plugin settings in the Ableton project ({len(p['no_state'])}): " + _top([x["plugin"] for x in p["no_state"]]))
    if result and result["no_param"]:
        problems.append(f"automated parameter not found ({len(result['no_param'])}): " + _top([f"{x['plugin']}: {x['param']}" for x in result["no_param"]]))
    parallel = [x for x in (result or {}).get("notes", []) if "parallel" in x["note"]]
    if parallel:
        problems.append(f"racks with parallel chains: their plugins added disabled ({len(parallel)})")
    if report["native"]:
        problems.append(f"Ableton's native devices ({len(report['native'])}): " + _top([x["device"].split(' "')[0] for x in report["native"]]) + f" — parameters in {data / 'native.json'}")
    if report["no_instrument"]:
        problems.append(f"MIDI tracks without an instrument ({len(report['no_instrument'])}): " + _top([x["track"] for x in report["no_instrument"]]))
    if a["skipped"]:
        problems.append(f"automation with no target in REAPER ({len(a['skipped'])}): " + _top([x["what"].split(":")[0] for x in a["skipped"]]))
    if report["frozen"]:
        used = [x["track"] for x in report["frozen"] if x["used"]]
        problems.append(
            f"frozen tracks ({len(report['frozen'])}): " + _top([x["track"] for x in report["frozen"]])
            + (" — frozen audio used, plugins disabled, original clips not imported" if used else " — freeze not used")
        )
    counted = [(s["take_lane_clips"], "take lane clips"), (s["session_clips"], "Session clips"), (s["clip_envelopes"], "envelopes inside audio clips")]
    if any(n for n, _ in counted):
        problems.append("skipped: " + " · ".join(f"{what} {n}" for n, what in counted if n))
    problems += report["routing"][:6]
    if len(report["routing"]) > 6:
        problems.append(f"… and {len(report['routing']) - 6} more routing notes")
    problems += report["clips"][:4]
    if m["missing"]:
        problems.append(f"files not found ({len(m['missing'])}), their clips skipped: " + _top([plugins.file_name(x) for x in m["missing"]], 4))
    opened = report.get("reaper")
    if opened and opened["offline"]:
        problems.append(f"REAPER could not open files ({len(opened['offline'])}): " + _top([Path(x).name for x in opened["offline"]], 4))
    if opened and opened.get("tempo_drift"):
        problems.append(f"REAPER tempo map differs from the calculation by {opened['tempo_drift'] * 1000:.1f} ms — check positions after tempo changes")
    if problems:
        lines.append("not imported or needs attention:")
        lines += ["  " + line for line in problems]
    lines.append(f"files: inside the Ableton project folder {m['inside']} · outside it {len(m['outside'])}" + (f" · copied {m['copied']}" if m["copied"] else ""))
    if m["outside"]:
        lines.append("  outside the project folder (linked by full path; --copy-media copies them into the project): " + _top([str(Path(x).parent) for x in m["outside"]], 3))
    if opened:
        lines.append(f"project opened in REAPER: tracks {opened['tracks']}, items {opened['items']}, plugins {opened['fx']}")
    lines.append(f"details: {data / 'report.json'}")
    return "\n".join(lines)


def run(args) -> int:
    source = compat.absolute(Path(args.file).expanduser())
    if not source.is_file():
        raise ImportFailed(f"file not found: {source}")
    out_dir = compat.absolute(Path(args.out).expanduser() if args.out else source.parent / "reaper")
    rpp_path = out_dir / f"{source.stem}.rpp"
    data = out_dir / paths.TRACK_DATA / "import" / source.stem
    if rpp_path.exists() and not args.force:
        raise ImportFailed(f"project already exists: {rpp_path} — it may hold a mix in progress. To overwrite, use --force")
    beat = client.alive()
    if beat and beat.get("project") and compat.absolute(beat["project"]) == rpp_path:
        raise ImportFailed(f"{rpp_path.name} is open in REAPER right now — close its tab and retry")
    token = None
    if not args.no_plugins:
        if beat is None:
            raise ImportFailed(
                "bridge is not running: plugin blocks are built by a running REAPER. Open REAPER (the bridge starts by itself) "
                "and retry; or use --no-plugins to import only tracks, clips and mixer automation"
            )
    try:
        project = ableton.load(source)
    except ableton.AlsError as e:
        raise ImportFailed(str(e)) from None
    if not args.no_plugins:
        token = workbench(args.unsaved_ok, args.timeout)
    if data.exists():
        shutil.rmtree(data)
    out_dir.mkdir(parents=True, exist_ok=True)
    out, plan, report, tempo = build(project, out_dir, data, Resolver(), Options(args.copy_media, not args.ignore_freeze))
    if project.live_major and project.live_major < 11:
        report["clips"].insert(0, f"project saved in Live {project.live_major}: parsing is verified on Live 12, file paths may not have been read")
    (data / "native.json").write_text(json.dumps(report["native"], ensure_ascii=False, indent=1), encoding="utf-8")
    (data / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")

    failure = None
    if token:
        try:
            chains(plan, out, data, report, token, args.timeout)
        except client.BridgeError as e:
            # Whatever got built stays in the project: tracks and clips do not depend on the plugins.
            failure = report["failure"] = str(e)
    rpp_path.write_text(rpp.render(out), encoding="utf-8", newline="\n")
    if token and not failure:
        try:
            if args.no_open:
                client.call(_load() + f"return imp.cleanup({to_lua(token)})", timeout=max(args.timeout, 120))
            else:
                open_project(rpp_path, tempo, report, token, args.timeout)
        except client.BridgeError as e:
            failure = report["failure"] = f"project written, but REAPER did not open it: {e}"
    # Native device parameters live in native.json; the report only needs the list.
    slim = dict(report, native=[{k: v for k, v in n.items() if k != "settings"} for n in report["native"]])
    (data / "report.json").write_text(json.dumps(slim, ensure_ascii=False, indent=1), encoding="utf-8")
    print(summary(report, rpp_path, data))
    if failure:
        raise ImportFailed(failure)
    return 0
