"""Groove: where a track's hits are and how they sit on the project grid or on another track;
and the steady tempo a song's hits imply (estimate_tempo, for a multitrack without an .als).

A hit is placed where the transient envelope has covered a third of the way from the level
before the hit to its peak. For drums that is a fraction of a millisecond from the start of the
sound; for slow-attack sounds the "start" is a matter of definition, so take the numbers with a margin.
"""

import numpy as np
from scipy import ndimage, signal

from . import fmt
from .analysis import SILENCE_DB, Audio

HOLD = 0.015  # s: the envelope holds the peak, so a half-cycle of a low note does not read as a hit
LOOKBACK = 0.03  # s: the span over which the envelope must rise
RISE = 2.0  # by how many times it must rise (6 dB)
NOISE_DB = 50.0  # this far below the strongest hit is noise, not level
GAP = 0.05  # s: hits closer than this are one hit (flam, bounce)
PEAK_WINDOW = 0.05  # s: the hit peak is searched no further than this from the start of the rise
ONSET_AT = 0.3  # share of the way from the pre-hit level to the peak where the hit is placed
FLOOR_DB = 15.0  # hits this much quieter than the strong ones do not count: bleed, ghost sounds
MIN_HITS = 4  # fewer: not a rhythmic part, the statistics cannot be trusted
PREROLL = 0.25  # s: the render starts before the range so the first hit is seen whole
SLOW_ATTACK_MS = 10.0
LOOSE = 0.2  # spread above this share of the grid step: the part is not locked to the grid
ANCHOR_WINDOW = 0.06  # s: a hit further than this from an anchor hit is not compared with it

# Grid step in 1/24 of a quarter note: whole numbers for both straight and triplet divisions.
GRIDS = {"4": 24, "8": 12, "16": 6, "32": 3, "8t": 8, "16t": 4}
BEATS = "beats"
LEVELS = [("1/4", 24), ("1/8", 12), ("1/8t", 8), ("1/16", 6), ("1/16t", 4), ("1/32", 3)]
ORDER = [BEATS] + [label for label, _ in LEVELS]


def grid_name(key: str) -> str:
    return "1/" + key


# ── Hits ─────────────────────────────────────────────────────────────────────


def onsets(audio: Audio, floor_db: float = FLOOR_DB) -> dict[str, np.ndarray]:
    """Hits in a recording: t is seconds from the start of the file, level is the hit strength
    relative to the track's strong hits (dB), attack is the 10-90 % rise time (ms)."""
    empty = {key: np.array([]) for key in ("t", "level", "attack")}
    sr = audio.sr
    back = int(LOOKBACK * sr)
    if len(audio.data) <= back:
        return empty
    # First-order, one-directional filter: emphasises the click and does not smear it backwards.
    sos = signal.butter(1, 1000, "highpass", fs=sr, output="sos")
    sharp = np.abs(signal.sosfilt(sos, audio.data, axis=0)).max(axis=1)
    top = float(sharp.max())
    if 20 * np.log10(max(top, 1e-10)) < SILENCE_DB:
        return empty
    # Maximum over the last HOLD seconds: the rising edge stays in place, the decay lags.
    half = int(HOLD * sr / 2)
    env = ndimage.maximum_filter1d(np.concatenate([np.zeros(half), sharp]), 2 * half + 1, mode="constant")[: len(sharp)]
    before = np.full(len(env), np.inf)  # nothing to compare with in the first LOOKBACK seconds
    before[back:] = np.maximum(env[:-back], top * 10 ** (-NOISE_DB / 20))
    rising = env >= RISE * before
    starts = []
    for s in np.flatnonzero(rising[1:] & ~rising[:-1]) + 1:
        if not starts or s - starts[-1] >= GAP * sr:
            starts.append(int(s))

    window = int(PEAK_WINDOW * sr)
    times, peaks, attacks = [], [], []
    for i, s in enumerate(starts):
        end = min(s + window, starts[i + 1] if i + 1 < len(starts) else len(env))
        p = s + int(env[s:end].argmax())
        lo, base, peak = s - back, before[s], env[p]
        front = env[lo : p + 1]
        t10, at, t90 = (lo + int(np.argmax(front >= base + share * (peak - base))) for share in (0.1, ONSET_AT, 0.9))
        times.append(at / sr)
        peaks.append(peak)
        attacks.append((t90 - t10) / sr * 1000)
    if not times:
        return empty
    level = 20 * np.log10(np.array(peaks))
    level -= np.percentile(level, 95)
    keep = level >= -floor_db
    return {"t": np.array(times)[keep], "level": level[keep], "attack": np.array(attacks)[keep]}


def read_onsets(path, start: float, preroll: float, floor_db: float = FLOOR_DB) -> tuple[dict[str, np.ndarray], bool]:
    """Hits of a render in project time, and whether it is silent. start is the project time at
    the start of the file, preroll is how many seconds of the file precede the range."""
    audio = Audio.read(path)
    silent = not len(audio.data) or bool(20 * np.log10(max(np.abs(audio.data).max(), 1e-10)) < SILENCE_DB)
    hits = onsets(audio, floor_db)
    hits["t"] = hits["t"] + start
    # A render started mid-sound reads its own edge as a hit: hits early in the preroll are not trusted.
    keep = hits["t"] >= start + preroll / 2
    return {key: value[keep] for key, value in hits.items()}, silent


# ── Grid ─────────────────────────────────────────────────────────────────────


def tempo(lines: np.ndarray, step: int) -> str:
    """Tempo and grid step for the header: "120 bpm · grid 1/16 = 125 ms"."""
    gaps = np.diff(lines) * 1000
    lo, hi = float(gaps.min()), float(gaps.max())
    name = next(grid_name(key) for key, units in GRIDS.items() if units == step)
    if hi - lo < 0.005 * hi:
        return f"{60000 * step / 24 / np.median(gaps):.4g} bpm · grid {name} = {np.median(gaps):.4g} ms"
    return f"{60000 * step / 24 / hi:.4g}–{60000 * step / 24 / lo:.4g} bpm · grid {name} = {lo:.4g}–{hi:.4g} ms"



def line_levels(k, beat, step: int) -> list[str]:
    """Place of each grid line in the bar: "beats" or the largest note value it falls on.
    k is the step number from the start of the bar, beat is the beat length in quarter notes."""
    out = []
    for i, b in zip(k, beat):
        pos = int(i) * step
        if pos % round(b * 24) == 0:
            out.append(BEATS)
        else:
            out.append(next(label for label, units in LEVELS if units % step == 0 and pos % units == 0))
    return out


def nearest(t: np.ndarray, marks: np.ndarray) -> np.ndarray:
    """Index of the nearest mark for each time; there must be at least two marks."""
    i = np.clip(np.searchsorted(marks, t), 1, len(marks) - 1)
    return np.where(t - marks[i - 1] <= marks[i] - t, i - 1, i)


def spread(values: np.ndarray) -> float:
    """Half the interval holding two thirds of the values: outliers do not inflate it."""
    lo, hi = np.percentile(values, [16, 84])
    return float(hi - lo) / 2


def swing(levels: dict, total: int, step: int, quarter_ms: float) -> tuple[str, float] | None:
    """Swing of the smallest straight note value: where the weak note of a "strong-weak" pair
    sits, as a percentage of the pair length. 50 is straight, 67 is a triplet shuffle."""
    if step not in (12, 6, 3):
        return None
    found = [(label, units) for label, units in LEVELS if units in (12, 6, 3) and label in levels]
    if not found:
        return None
    label, units = found[-1]
    weak = levels[label]
    if weak["hits"] < max(MIN_HITS, 0.15 * total):
        return None
    # Triplet places ("1/8t", "1/16t") are not part of a straight pair.
    strong = [levels[name] for name in ORDER[: ORDER.index(label)] if name in levels and not name.endswith("t")]
    hits = sum(s["hits"] for s in strong)
    on = sum(s["hits"] * s["offset"] for s in strong) / hits if hits else 0.0
    return label, 50 + 100 * (weak["offset"] - on) / (2 * units / 24 * quarter_ms)


def against_grid(hits: dict, lines: np.ndarray, labels: list[str], step: int) -> dict:
    """How hits land on the grid. Offsets are in ms, plus is later than the line. The mean is built
    from medians per place in the bar and the spread is measured around them: swing is not sloppiness."""
    row = {"hits": 0, "at": []}
    if not len(hits["t"]):
        return row
    j = nearest(hits["t"], lines)
    offset = (hits["t"] - lines[j]) * 1000
    gaps = np.diff(lines)
    room = np.minimum(np.concatenate([[np.inf], gaps]), np.concatenate([gaps, [np.inf]]))[j] * 500
    inside = np.abs(offset) <= room  # the rest are hits beyond the edges of the range
    j, offset = j[inside], offset[inside]
    place = np.array(labels)[j]
    row |= {
        "hits": len(offset),
        "at": [[float(a), float(b), str(c), float(d), float(e)] for a, b, c, d, e in zip(hits["t"][inside], offset, place, hits["level"][inside], hits["attack"][inside])],
    }
    if len(offset) < MIN_HITS:
        return row
    levels, rest = {}, np.empty_like(offset)
    for label in ORDER:
        here = place == label
        if here.any():
            levels[label] = {"hits": int(here.sum()), "offset": float(np.median(offset[here]))}
            rest[here] = offset[here] - levels[label]["offset"]
    quarter_ms = float(np.median(gaps)) * 1000 * 24 / step
    row |= {
        "offset": sum(v["hits"] * v["offset"] for v in levels.values()) / len(offset),
        "spread": spread(rest),
        "levels": levels,
        "attack": float(np.median(hits["attack"][inside])),
        "swing": swing(levels, len(offset), step, quarter_ms),
    }
    row["loose"] = bool(row["spread"] > LOOSE * quarter_ms * step / 24)
    return row


def against_anchor(hits: dict, anchor: np.ndarray) -> dict:
    """Track hits relative to the nearest hits of the anchor track: for recordings where the grid cannot be trusted."""
    row = {"hits": len(hits["t"]), "matched": 0, "at": []}
    if not len(hits["t"]) or len(anchor) < 2:
        return row
    window = min(ANCHOR_WINDOW, float(np.median(np.diff(anchor))) / 2) * 1000
    j = nearest(hits["t"], anchor)
    offset = (hits["t"] - anchor[j]) * 1000
    near = np.abs(offset) <= window
    row |= {
        "matched": int(near.sum()),
        "at": [[float(a), float(b), "", float(c), float(d)] for a, b, c, d in zip(hits["t"][near], offset[near], hits["level"][near], hits["attack"][near])],
    }
    if row["matched"] >= MIN_HITS:
        row |= {"offset": float(np.median(offset[near])), "spread": spread(offset[near]), "attack": float(np.median(hits["attack"][near]))}
    return row


# ── Tempo ────────────────────────────────────────────────────────────────────

TEMPO_RANGE = (60.0, 200.0)  # bpm an estimate may come out at
# Every steady pulse has a metrical level in this octave; levels outside it lose to the one inside unless
# they repeat clearly better (a ballad at 70 keeps 70 when its 8ths are weaker than its beats).
TEMPO_PREFERRED = (80.0, 160.0)
PRIOR_WIDTH = 0.5  # octaves: how fast the preference falls off outside TEMPO_PREFERRED
ENV_RATE = 200  # Hz: frame rate of the hit envelope
ENV_BLUR = 0.01  # s: hits are smeared this much, so a played part's jitter still repeats
DOUBLE_AT = 0.5  # hits half a beat off at least this strong against the beats: the pulse is twice as fast
MIN_BEATS = 16  # beats with a hit on them a tempo needs: four bars of 4/4
# Places in a beat that count as the grid: 16ths and 8th triplets (a shuffle is on the grid too).
GRID_PLACES = np.array([0, 1 / 4, 1 / 3, 1 / 2, 2 / 3, 3 / 4])
GRID_TOLERANCE = 1 / 32  # of a beat: a hit this close to a place is on it…
GRID_TOLERANCE_MIN = 0.012  # s: …or this close: a drummer playing to a click strays about this much


def _wrap(x, period):
    """Distance to the nearest multiple of the period, signed, in [-period/2, period/2)."""
    return (x + period / 2) % period - period / 2


def _prior(bpm: np.ndarray) -> np.ndarray:
    lo, hi = TEMPO_PREFERRED
    out = np.log2(np.maximum(lo / bpm, bpm / hi).clip(min=1.0))
    return np.exp(-0.5 * (out / PRIOR_WIDTH) ** 2)


def _beat_phase(t: np.ndarray, w: np.ndarray, period: float) -> float:
    """Where in the beat the hits are strongest: a weighted histogram of phases, smoothed around the circle."""
    bins = 64
    hist = np.bincount((t % period / period * bins).astype(int) % bins, weights=w, minlength=bins)
    return (int(ndimage.gaussian_filter1d(hist, 1.0, mode="wrap").argmax()) + 0.5) / bins * period


def _near(t: np.ndarray, w: np.ndarray, period: float, at: float, width: float) -> float:
    return float(w[np.abs(_wrap(t - at, period)) <= width].sum())


def _fit(t: np.ndarray, w: np.ndarray, period: float, phase: float) -> tuple[float, float, np.ndarray, np.ndarray]:
    """Beat period and the time of the first beat, by a weighted straight line through the hits on the beats.
    Returns them with the beat numbers and residuals (s) of those hits."""
    k = d = np.array([])
    for width in (period / 8, period / 16):
        k = np.round((t - phase) / period)
        d = t - phase - k * period
        on = np.abs(d) <= width
        if len(np.unique(k[on])) < MIN_BEATS:
            return period, phase, k[on], d[on]
        sw = np.sqrt(w[on])
        phase, period = np.linalg.lstsq(np.column_stack([np.ones(on.sum()), k[on]]) * sw[:, None], t[on] * sw, rcond=None)[0]
        k, d = k[on], t[on] - phase - k[on] * period
    return float(period), float(phase), k, d


def _on_grid(t: np.ndarray, w: np.ndarray, period: float, phase: float) -> float:
    """Share of the hit strength on the grid places of the beat, scaled so that hits at random times score 0."""
    tolerance = max(GRID_TOLERANCE * period, GRID_TOLERANCE_MIN)
    chance = min(1.0, len(GRID_PLACES) * 2 * tolerance / period)
    if chance >= 1:
        return 0.0
    off = np.abs(_wrap((t - phase)[:, None] - GRID_PLACES[None, :] * period, period)).min(axis=1)
    share = float(w[off <= tolerance].sum() / w.sum())
    return max(0.0, (share - chance) / (1 - chance))


def round_bpm(bpm: float, error: float) -> float:
    """A whole or half bpm when the measurement cannot tell the tempo from it, else two decimals."""
    tolerance = max(0.03, 3 * error)
    for step in (1.0, 0.5):
        if abs(bpm - round(bpm / step) * step) <= tolerance:
            return round(bpm / step) * step
    return round(bpm, 2)


def estimate_tempo(t: np.ndarray, w: np.ndarray, seconds: float) -> dict | None:
    """Steady tempo of a song from its hits: t in seconds, w the strength of each (the louder, the more it counts).

    The hits are smeared into an envelope; its autocorrelation shows the periods at which they repeat, and the
    strongest one in TEMPO_RANGE, weighed towards TEMPO_PREFERRED, is the beat. If the hits half a beat off are
    as strong as those on the beat, the beat is twice as fast. A straight line through the hits on the beats
    then gives the exact period and where the first beat is.

    Returns bpm (rounded for the layout), exact, confidence 0..1 — the share of the hit strength on the grid
    of 16ths and 8th triplets at that tempo, above what random hits would score, times min(1, beats / MIN_BEATS) —
    offset (ms: where the beats sit against a grid that starts at 0, within half a beat, plus is later),
    spread (ms: how far the hits on the beats stray from a steady tempo) and beats (beats with a hit).
    None: too few hits to tell.
    """
    if len(t) < MIN_BEATS or seconds <= 0:
        return None
    n = int(seconds * ENV_RATE) + 1
    env = np.zeros(n)
    np.add.at(env, np.clip(np.round(t * ENV_RATE).astype(int), 0, n - 1), w)
    env = ndimage.gaussian_filter1d(env, ENV_BLUR * ENV_RATE)
    acf = np.fft.irfft(np.abs(np.fft.rfft(env, 2 * n)) ** 2)[:n]
    if acf[0] <= 0:
        return None
    acf = acf / acf[0] * n / (n - np.arange(n))  # a long lag overlaps less of the song
    lags = np.arange(int(ENV_RATE * 60 / TEMPO_RANGE[1]), int(ENV_RATE * 60 / TEMPO_RANGE[0]) + 2)
    lags = lags[lags < n // 2]
    if len(lags) < 3:
        return None
    i = int(np.argmax(acf[lags] * _prior(60 * ENV_RATE / lags)))
    lag = float(lags[i])
    if 0 < i < len(lags) - 1:  # the peak between frames
        y0, y1, y2 = acf[lags[i] - 1 : lags[i] + 2]
        if y0 - 2 * y1 + y2 < 0:
            lag += 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)
    period = lag / ENV_RATE
    pulse = float(acf[lags[i]])
    phase = _beat_phase(t, w, period)
    if 120 / period <= TEMPO_RANGE[1] and _near(t, w, period, phase + period / 2, period / 16) >= DOUBLE_AT * _near(t, w, period, phase, period / 16):
        period /= 2
        phase %= period
    period, phase, k, d = _fit(t, w, period, phase)
    period, phase = float(period), float(phase)
    beats = len(np.unique(k))

    # 32nds of a half-time reading are 16ths of the beat twice as fast: the grid of half a beat counts too.
    confidence = max(_on_grid(t, w, period / div, phase) for div in (1, 2)) * min(1.0, beats / MIN_BEATS)

    exact = 60 / period
    error = 0.0
    if len(k) > 2 and np.ptp(k) > 0:  # standard error of the slope, in bpm
        error = float(np.std(d) / (np.sqrt(len(k)) * np.std(k)) * 60 / period**2)
    return {
        "bpm": round_bpm(exact, error),
        "exact": round(exact, 4),
        "confidence": round(confidence, 3),
        "offset": round(float(_wrap(phase, period)) * 1000, 1),
        "spread": round(spread(d) * 1000, 1) if len(d) else 0.0,
        "beats": beats,
        "pulse": round(min(pulse, 1.0), 3),
    }


# ── Table ────────────────────────────────────────────────────────────────────


def _remarks(row: dict) -> list[str]:
    out = []
    if row.get("swing") and abs(row["swing"][1] - 50) >= 2 and not row.get("loose"):
        out.append(f"swing {row['swing'][0]} {row['swing'][1]:.0f}%")
    if row["attack"] >= SLOW_ATTACK_MS:
        out.append(f"slow attack: accurate to ±{row['attack'] / 2:.0f} ms")
    if row.get("loose"):
        out.append("not locked to the grid")
    if row.get("shift"):
        out.append(f"track shifted by {row['shift']:+g} ms")
    return out


def table(head: str, rows: list[dict], anchor: bool = False) -> str:
    """Groove table, the part Claude reads. rows are tracks with fields n, name and the result of
    against_grid or against_anchor; tracks without numbers go to a line below the table."""
    measured = [r for r in rows if "offset" in r]
    levels = [label for label in ORDER if any(label in r["levels"] for r in measured)] if not anchor else []
    columns = ["hits"] + (["matched", "offset", "spread"] if anchor else ["mean", "spread", *levels]) + ["attack"]
    widths = [max(7, len(c)) for c in columns]
    names = [f"{r['n']} {r['name']}" for r in measured]
    indent = max(map(len, names), default=0)
    lines = [head]
    if measured:
        lines.append("  " + " " * indent + "".join(f"  {c:>{w}}" for c, w in zip(columns, widths)))
    for name, r in zip(names, measured):
        cells = [str(r["hits"])]
        if anchor:
            cells += [str(r["matched"]), f"{r['offset']:+.1f}", f"±{r['spread']:.1f}"]
        else:
            cells += [f"{r['offset']:+.1f}", f"±{r['spread']:.1f}"]
            # A couple of hits on a place where the part usually does not play is a fill, not groove.
            # For a part not locked to the grid, places in the bar are random.
            shown = float("inf") if r["loose"] else max(MIN_HITS, 0.05 * r["hits"])
            cells += [f"{r['levels'][l]['offset']:+.1f}" if l in r["levels"] and r["levels"][l]["hits"] >= shown else "—" for l in levels]
        cells.append("<1" if r["attack"] < 1 else f"{r['attack']:.0f}")
        remarks = _remarks(r)
        lines.append("  " + name.ljust(indent) + "".join(f"  {c:>{w}}" for c, w in zip(cells, widths)) + ("  · " + " · ".join(remarks) if remarks else ""))
    rest = [f"{r['n']} {r['name']}" for r in rows if "offset" not in r and not r.get("silent")]
    if rest:
        lines.append((f"fewer than {MIN_HITS} hits matched the anchor: " if anchor else f"fewer than {MIN_HITS} hits, not in the table: ") + ", ".join(rest))
    silent = [f"{r['n']} {r['name']}" for r in rows if r.get("silent")]
    if silent:
        lines.append("silent in the range: " + ", ".join(silent))
    if len(measured) > 1 and sum(bool(r.get("loose")) for r in measured) > len(measured) / 2:
        lines.append("most tracks are not locked to the grid: recorded without a click or the project tempo is wrong — measure against a track (--anchor)")
    return "\n".join(lines)
