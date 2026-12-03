"""Render analysis: loudness, peaks, band spectrum, stereo, conflicts between stems.

Full data goes to disk (report.json, series.npz), a summary goes to the output (summary).
Band levels are RMS in dBFS: a sine peaking at 0 dBFS gives −3 dB in its band.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyloudnorm
import soundfile
from scipy import signal

from . import fmt

# Summary bands: edges in Hz.
BANDS = [20, 60, 120, 250, 500, 1000, 2000, 4000, 8000, 20000]
BAND_LABELS = ["20-60", "60-120", "120-250", "250-500", "500-1k", "1-2k", "2-4k", "4-8k", "8-20k"]

# Third-octave bands for the spectrogram and the conflict search.
THIRD_CENTERS = 1000 * 2.0 ** (np.arange(-16, 14) / 3)  # 25 Hz … 20 kHz

FRAME = 16384  # FFT window: 341 ms at 48 kHz, frequency step 2.9 Hz
HOP_SEC = 0.1
SILENCE_DB = -90.0


def to_db(power) -> np.ndarray:
    return 10 * np.log10(np.maximum(power, 1e-20))


@dataclass
class Audio:
    data: np.ndarray  # (samples, 2)
    sr: int

    @classmethod
    def read(cls, path) -> "Audio":
        data, sr = soundfile.read(str(path), dtype="float64", always_2d=True)
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
        return cls(data[:, :2], sr)

    @property
    def seconds(self) -> float:
        return len(self.data) / self.sr


# ── Loudness ─────────────────────────────────────────────────────────────────


def k_weighted(audio: Audio) -> np.ndarray:
    """Signal after the K-weighting filters (ITU-R BS.1770)."""
    out = audio.data.copy()
    for stage in pyloudnorm.Meter(audio.sr)._filters.values():
        for ch in range(out.shape[1]):
            out[:, ch] = stage.apply_filter(out[:, ch])
    return out


def loudness_series(weighted: np.ndarray, sr: int, window: float) -> np.ndarray:
    """Loudness in LUFS over a sliding window (0.4 s: momentary, 3 s: short-term), step 0.1 s."""
    energy = np.concatenate([[0.0], np.cumsum((weighted**2).sum(axis=1))])
    size, hop = int(window * sr), int(HOP_SEC * sr)
    if len(weighted) < size:
        return np.array([])
    starts = np.arange(0, len(weighted) - size + 1, hop)
    return -0.691 + to_db((energy[starts + size] - energy[starts]) / size)


def integrated(audio: Audio) -> float | None:
    """Gated integrated loudness; None for silence or a too-short excerpt."""
    if audio.seconds < 0.5:
        return None
    value = pyloudnorm.Meter(audio.sr).integrated_loudness(audio.data)
    return float(value) if np.isfinite(value) else None


def loudness_range(short_term: np.ndarray) -> float | None:
    """LRA per EBU Tech 3342: short-term spread between the 10th and 95th percentiles after gating."""
    st = short_term[short_term > -70]
    if len(st) < 2:
        return None
    gate = to_db(np.mean(10 ** (st / 10))) - 20
    st = st[st > gate]
    if len(st) < 2:
        return None
    return float(np.percentile(st, 95) - np.percentile(st, 10))


# ── Peaks and stereo ─────────────────────────────────────────────────────────


def true_peak_db(audio: Audio) -> float:
    """Inter-sample peak: ×4 oversampling."""
    over = signal.resample_poly(audio.data, 4, 1, axis=0)
    return float(20 * np.log10(max(np.abs(over).max(), 1e-10)))


# Stereo correlation below this is out of phase. Between it and zero the channels are nearly
# unrelated: a very wide sound (reverb, wideners), not one that cancels itself.
OUT_OF_PHASE = -0.2


def correlation(left: np.ndarray, right: np.ndarray) -> float | None:
    denom = np.sqrt((left**2).sum() * (right**2).sum())
    return float((left * right).sum() / denom) if denom > 1e-12 else None


def stereo(audio: Audio) -> dict:
    left, right = audio.data[:, 0], audio.data[:, 1]
    mid, side = (left + right) / 2, (left - right) / 2
    low = signal.sosfiltfilt(signal.butter(4, 120, "lowpass", fs=audio.sr, output="sos"), audio.data, axis=0)
    return {
        "correlation": correlation(left, right),
        "correlation_low": correlation(low[:, 0], low[:, 1]),
        # Width is the side-to-mid ratio; a mono signal gives −inf.
        "width_db": float(to_db((side**2).mean()) - to_db((mid**2).mean())) if (mid**2).mean() > 1e-12 else None,
        "balance_db": float(to_db((left**2).mean()) - to_db((right**2).mean())),
    }


# ── Spectrum ─────────────────────────────────────────────────────────────────


def spectrogram(audio: Audio) -> tuple[np.ndarray, np.ndarray]:
    """Power by frequency and frame, averaged over channels. The sum over a frame's frequencies
    equals the mean square of the signal in the window."""
    window = signal.get_window("hann", FRAME)
    freqs, _, z = signal.stft(
        audio.data.T, fs=audio.sr, window=window, nperseg=FRAME,
        noverlap=FRAME - int(HOP_SEC * audio.sr), boundary=None, padded=False, scaling="spectrum",
    )
    power = (np.abs(z) ** 2).mean(axis=0)
    power[1:-1] *= 2  # one-sided spectrum
    # scaling="spectrum" normalises to sine amplitude; the window correction turns it into mean square.
    power *= window.sum() ** 2 / (FRAME * (window**2).sum())
    return freqs, power


def band_power(freqs: np.ndarray, power: np.ndarray, edges) -> np.ndarray:
    """Power in bands (bands × frames)."""
    return np.array([power[(freqs >= lo) & (freqs < hi)].sum(axis=0) for lo, hi in zip(edges[:-1], edges[1:])])


def third_octave_edges() -> np.ndarray:
    return np.concatenate([THIRD_CENTERS / 2 ** (1 / 6), [THIRD_CENTERS[-1] * 2 ** (1 / 6)]])


# ── One file ─────────────────────────────────────────────────────────────────


def measure(audio: Audio, regions: list[dict]) -> tuple[dict, dict]:
    """Metrics of one render and its time series. regions are {name, start, end} in seconds from the start of the file."""
    rms = float(to_db((audio.data**2).mean()))
    peak = float(20 * np.log10(max(np.abs(audio.data).max(), 1e-10)))
    metrics = {"seconds": audio.seconds, "rms_db": rms, "peak_db": peak, "silent": rms < SILENCE_DB}
    if metrics["silent"]:
        return metrics, {}

    weighted = k_weighted(audio)
    short_term = loudness_series(weighted, audio.sr, 3.0)
    momentary = loudness_series(weighted, audio.sr, 0.4)
    freqs, power = spectrogram(audio)
    thirds = band_power(freqs, power, third_octave_edges())

    metrics |= {
        "lufs": integrated(audio),
        "lra": loudness_range(short_term),
        "momentary_max": float(momentary.max()) if len(momentary) else None,
        "true_peak_db": true_peak_db(audio),
        "crest_db": peak - rms,
        "dc": float(np.abs(audio.data.mean(axis=0)).max()),
        "bands_db": [float(v) for v in to_db(band_power(freqs, power, BANDS).mean(axis=1))],
        "thirds_db": [float(v) for v in to_db(thirds.mean(axis=1))],
        "stereo": stereo(audio),
        "regions": {},
    }
    for region in regions:
        a, b = int(region["start"] * audio.sr), int(region["end"] * audio.sr)
        metrics["regions"][region["name"]] = integrated(Audio(audio.data[a:b], audio.sr))
    series = {"short_term": short_term, "momentary": momentary, "thirds": to_db(thirds).astype(np.float32)}
    return metrics, series


# ── Where exactly ────────────────────────────────────────────────────────────


def segments(mask: np.ndarray, step: float, gap: float = 0.5, shortest: float = 1.0, limit: int = 3) -> list[list[float]]:
    """Time ranges where mask is true: neighbours merge across gaps up to gap seconds, ranges
    shorter than shortest are dropped, the limit longest remain, in time order."""
    found, start, last = [], None, None
    for i in np.flatnonzero(mask):
        if start is None:
            start = last = i
        elif (i - last) * step <= gap + 1e-9:
            last = i
        else:
            found.append((start, last))
            start = last = i
    if start is not None:
        found.append((start, last))
    spans = [[float(a * step), float((b + 1) * step)] for a, b in found if (b + 1 - a) * step >= shortest]
    return sorted(sorted(spans, key=lambda x: x[0] - x[1])[:limit])


def clipping(audio: Audio, limit: int = 5) -> dict:
    """Spots where the signal goes above 0 dBFS: how many and the strongest ones."""
    peaks = np.abs(audio.data).max(axis=1)
    over = np.flatnonzero(peaks > 1.0)
    if not len(over):
        return {"count": 0, "events": []}
    # Overs closer than 50 ms to each other are one event.
    breaks = np.flatnonzero(np.diff(over) > 0.05 * audio.sr)
    starts = np.concatenate([[0], breaks + 1])
    ends = np.concatenate([breaks, [len(over) - 1]])
    events = []
    for a, b in zip(starts, ends):
        chunk = peaks[over[a] : over[b] + 1]
        events.append({"t": float(over[a] / audio.sr), "peak_db": float(20 * np.log10(chunk.max()))})
    strongest = sorted(events, key=lambda e: -e["peak_db"])[:limit]
    return {"count": len(events), "events": sorted(strongest, key=lambda e: e["t"])}


# ── Conflicts between stems ──────────────────────────────────────────────────


def conflicts(series: dict[str, dict], skip: set[frozenset], offsets: dict[str, float] | None = None, limit: int = 8) -> list[dict]:
    """Where one stem is masked by another: in bands that matter to the first, the second is no quieter.

    series maps stem name → series from measure; skip holds pairs not to compare
    (a folder and its tracks, a send and its destination); offsets is how many dB a stem changes
    on its way into the mix (bus faders after it). The result is directional: victim is masked by masker.
    """
    edges = third_octave_edges()
    names = [n for n, s in series.items() if "thirds" in s]
    offsets = offsets or {}
    found = []
    for victim in names:
        lv = series[victim]["thirds"].astype(np.float64) + offsets.get(victim, 0.0)
        mean_v = to_db((10 ** (lv / 10)).mean(axis=1))
        # Important bands are within 12 dB of this stem's loudest band.
        important = (mean_v > mean_v.max() - 12) & (mean_v > -60)
        for masker in names:
            if masker == victim or frozenset((victim, masker)) in skip:
                continue
            lm = series[masker]["thirds"].astype(np.float64) + offsets.get(masker, 0.0)
            frames = min(lv.shape[1], lm.shape[1])
            a, b = lv[:, :frames], lm[:, :frames]
            sounding = a > np.maximum(mean_v[:, None] - 10, -70)
            masked = sounding & (b > a - 6)
            share = np.where(sounding.sum(axis=1) > 0, masked.sum(axis=1) / np.maximum(sounding.sum(axis=1), 1), 0)
            hot = important & (share > 0.4)

            k = 0
            while k < len(hot):
                if not hot[k]:
                    k += 1
                    continue
                first = k
                while k < len(hot) and hot[k]:
                    k += 1
                band = slice(first, k)
                diff = float((b[band] - a[band])[masked[band]].mean())
                overlap = float(share[band].mean())
                found.append({
                    "victim": victim, "masker": masker, "lo": float(edges[first]), "hi": float(edges[k]),
                    "overlap": overlap, "diff_db": diff,
                    # Where at least half the bands of the span are masked, as time from the start of the range.
                    "where": segments(masked[band].mean(axis=0) >= 0.5, HOP_SEC),
                    # Most noticeable: long, by a wide margin, in a loud band.
                    "score": overlap * (min(max(diff, -6), 20) + 6) * (float(mean_v[band].max()) + 80),
                })
    found.sort(key=lambda c: -c["score"])
    return found[:limit]


# ── Gain staging ─────────────────────────────────────────────────────────────

WORK_LEVEL_DB = -18.0  # plugin operating level: 0 VU on analog emulations
WORK_PEAK_DB = -6.0
TRIM_STEP_DB = 1.0  # a smaller correction is not needed: the operating level is a zone, not a point


def level(audio: Audio) -> dict:
    """Level for gain staging. avg is the average over the sounding parts, unweighted, on the
    louder channel, on a VU scale: a sine peaking at −18 dBFS reads −18.
    Pauses are gated out as in BS.1770. None means silence."""
    peak = float(20 * np.log10(max(np.abs(audio.data).max(), 1e-10)))
    if peak < SILENCE_DB:
        return {"avg": None, "peak": peak, "lufs": None}
    size, hop = int(0.4 * audio.sr), int(HOP_SEC * audio.sr)
    if len(audio.data) >= size:
        energy = np.concatenate([np.zeros((1, 2)), np.cumsum(audio.data**2, axis=0)])
        starts = np.arange(0, len(audio.data) - size + 1, hop)
        blocks = ((energy[starts + size] - energy[starts]) / size).max(axis=1)
    else:
        blocks = (audio.data**2).mean(axis=0).max(keepdims=True)
    blocks = 2 * blocks  # sine with peak P: mean square P²/2 → reading P
    loud = blocks[to_db(blocks) > -70]
    if not len(loud):
        return {"avg": None, "peak": peak, "lufs": None}
    loud = loud[to_db(loud) > to_db(loud.mean()) - 10]
    return {"avg": float(to_db(loud.mean())), "peak": peak, "lufs": integrated(audio)}


def trim_gain(avg: float, peak: float, target: float = WORK_LEVEL_DB, ceiling: float = WORK_PEAK_DB) -> tuple[float, bool]:
    """Trim correction in dB: average level to target, but peaks no higher than ceiling.
    The second value says whether the peak limit decided it (drums)."""
    by_peak = ceiling - peak < target - avg
    return round(min(target - avg, ceiling - peak), 1), by_peak


# ── Volume riding ────────────────────────────────────────────────────────────

MOMENTARY_WINDOW = 0.4


def active_frames(momentary: np.ndarray) -> np.ndarray:
    """Frames where the track sounds rather than rests between phrases."""
    return momentary > max(momentary.max() - 30, -60)


def spread(momentary: np.ndarray) -> float:
    """Loudness spread over sounding frames, LU: how uneven the track is."""
    active = momentary[active_frames(momentary)]
    return float(active.std()) if len(active) else 0.0


def simplify(times: np.ndarray, values: np.ndarray, tolerance: float) -> list[int]:
    """Polyline simplification (Ramer-Douglas-Peucker): indices of the points without which
    the curve would deviate by more than tolerance."""
    keep = [0, len(values) - 1]
    stack = [(0, len(values) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        line = values[a] + (values[b] - values[a]) * (times[a + 1 : b] - times[a]) / (times[b] - times[a])
        errors = np.abs(values[a + 1 : b] - line)
        worst = int(errors.argmax())
        if errors[worst] > tolerance:
            mid = a + 1 + worst
            keep.append(mid)
            stack += [(a, mid), (mid, b)]
    return sorted(keep)


def ride_curve(momentary: np.ndarray, max_db: float, smooth: float = 0.6, tolerance: float = 0.25) -> list[tuple[float, float]]:
    """Volume correction (s from the start of the range, dB) pulling the sounding parts to
    their median level. In pauses the correction is zero, so noise between phrases is not raised."""
    active = active_frames(momentary)
    if active.sum() < 2:
        return []
    target = float(np.median(momentary[active]))
    correction = np.where(active, np.clip(target - momentary, -max_db, max_db), 0.0)
    width = max(1, int(round(smooth / HOP_SEC)))
    if width > 1:
        kernel = np.hanning(width + 2)[1:-1]
        correction = np.convolve(np.pad(correction, width // 2, mode="edge"), kernel / kernel.sum(), mode="same")[width // 2 : width // 2 + len(momentary)]
    # A frame measures a 0.4 s window, so the correction applies to its middle.
    times = np.arange(len(momentary)) * HOP_SEC + MOMENTARY_WINDOW / 2
    return [(float(times[i]), float(correction[i])) for i in simplify(times, correction, tolerance)]


def ride_curve_vs(track: np.ndarray, rest: np.ndarray, max_db: float, offset: float = 0.0, smooth: float = 0.6, tolerance: float = 0.25) -> list[tuple[float, float]]:
    """Correction keeping the track at a constant distance from the rest of the mix.
    track and rest are momentary series; the distance is the median over sounding frames plus offset."""
    frames = min(len(track), len(rest))
    track, rest = track[:frames], rest[:frames]
    active = active_frames(track) & (rest > -70)
    if active.sum() < 2:
        return []
    distance = track - rest
    target = float(np.median(distance[active])) + offset
    correction = np.where(active, np.clip(target - distance, -max_db, max_db), 0.0)
    width = max(1, int(round(smooth / HOP_SEC)))
    if width > 1:
        kernel = np.hanning(width + 2)[1:-1]
        correction = np.convolve(np.pad(correction, width // 2, mode="edge"), kernel / kernel.sum(), mode="same")[width // 2 : width // 2 + frames]
    times = np.arange(frames) * HOP_SEC + MOMENTARY_WINDOW / 2
    return [(float(times[i]), float(correction[i])) for i in simplify(times, correction, tolerance)]


def distance_spread(track: np.ndarray, rest: np.ndarray) -> float:
    """How much the distance between the track and the rest of the mix wanders, LU."""
    frames = min(len(track), len(rest))
    track, rest = track[:frames], rest[:frames]
    active = active_frames(track) & (rest > -70)
    return float((track - rest)[active].std()) if active.any() else 0.0


# ── Phase between tracks ─────────────────────────────────────────────────────


def phase(a: Audio, b: Audio, max_ms: float = 20.0) -> dict:
    """Phase relation of two tracks of one source: correlation as is, the best time offset
    and low-end loss when summed. A positive offset means b is later than a."""
    n = min(len(a.data), len(b.data))
    sos = signal.butter(4, 2000, "lowpass", fs=a.sr, output="sos")
    x = signal.sosfiltfilt(sos, a.data[:n].mean(axis=1))
    y = signal.sosfiltfilt(sos, b.data[:n].mean(axis=1))
    norm = np.sqrt((x**2).sum() * (y**2).sum())
    if norm < 1e-12:
        return {"silent": True}
    size = 1 << (2 * n - 1).bit_length()
    cross = np.fft.irfft(np.conj(np.fft.rfft(x, size)) * np.fft.rfft(y, size), size) / norm
    reach = int(max_ms / 1000 * a.sr)
    lags = np.arange(-reach, reach + 1)
    window = cross[lags % size]
    best = int(np.abs(window).argmax())

    low = signal.butter(4, 200, "lowpass", fs=a.sr, output="sos")
    xl, yl = signal.sosfiltfilt(low, x), signal.sosfiltfilt(low, y)
    apart = (xl**2).mean() + (yl**2).mean()
    return {
        "silent": False,
        "correlation": float(window[reach]),
        "best_lag_samples": int(lags[best]),
        "best_lag_ms": float(lags[best] / a.sr * 1000),
        "best_correlation": float(window[best]),
        # 0 dB: they sum as independent signals, +3: in phase, negative: the lows cancel.
        "low_sum_db": float(to_db(((xl + yl) ** 2).mean()) - to_db(apart)) if apart > 1e-14 else None,
    }


def phase_verdict(p: dict) -> str:
    if p["silent"]:
        return "one of the tracks is silent"
    corr, best, lag = p["correlation"], p["best_correlation"], p["best_lag_ms"]
    if abs(best) < 0.3:
        return "the tracks are barely related — no phase to compare"
    flip = best < 0
    aligned = abs(lag) < 0.05
    if aligned and not flip:
        return "in phase"
    if aligned and flip:
        return "out of phase: flip the polarity of one of the tracks"
    move = f"offset {abs(lag):.2f} ms ({abs(p['best_lag_samples'])} samples): the second is {'later' if lag > 0 else 'earlier'} than the first"
    if abs(best) - abs(corr) < 0.1:
        return f"nearly in phase; {move}, little to gain from aligning"
    return move + ("; after aligning, also flip the polarity" if flip else "; once aligned, correlation becomes " + f"{best:+.2f}")


# ── Comparison with a reference ──────────────────────────────────────────────


def compare(mix: dict, ref: dict, ref_name: str) -> str:
    """The mix next to a reference. Bands are compared relative to each one's overall level:
    the reference is usually mastered and louder, so the balance matters, not absolute numbers."""

    def row(name, m):
        st = m["stereo"]
        return (
            f"{name}  {_num(m['lufs'])} LUFS  LRA {_num(m['lra'])}  TP {m['true_peak_db']:+.1f}  "
            f"crest {m['crest_db']:.1f}  corr {_num(st['correlation'], '{:.2f}')}  width {_width(st['width_db'])}"
        )

    def balance(m):
        return np.array(m["bands_db"]) - m["rms_db"]

    diff = balance(mix) - balance(ref)
    width = max(len("mix"), len(ref_name) + 5)
    return "\n".join([
        row("mix".ljust(width), mix),
        row(f"ref: {ref_name}".ljust(width), ref),
        "band balance, mix minus ref (aligned by overall level), Hz: " + " | ".join(BAND_LABELS),
        " " * width + "  " + " | ".join(fmt.signed(v, 0) for v in diff),
    ])


# ── Report ───────────────────────────────────────────────────────────────────


def analyze(
    files: dict[str, Path], regions: list[dict], skip: set[frozenset], out: Path, meta: dict,
    offsets: dict[str, float] | None = None,
) -> dict:
    """Measures all renders, finds conflicts, writes report.json and series.npz to out.
    offsets are stem level corrections for the conflict search (see conflicts)."""
    out.mkdir(parents=True, exist_ok=True)
    report = {**meta, "files": {}, "band_labels": BAND_LABELS}
    all_series, arrays = {}, {}
    for name, path in files.items():
        audio = Audio.read(path)
        metrics, series = measure(audio, regions)
        if name == "mix" and not metrics["silent"]:
            metrics["clipping"] = clipping(audio)
            metrics["loudest_at"] = float(series["momentary"].argmax() * HOP_SEC) if len(series["momentary"]) else None
        report["files"][name] = metrics
        if name != "mix":
            all_series[name] = series
        for key, value in series.items():
            arrays[f"{name}/{key}"] = value
    report["conflicts"] = conflicts(all_series, skip, offsets)
    report["warnings"] = warnings(report)
    np.savez_compressed(out / "series.npz", third_centers=THIRD_CENTERS, hop_sec=HOP_SEC, **arrays)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    return report


def warnings(report: dict) -> list[str]:
    out = []
    for name, m in report["files"].items():
        if m["silent"]:
            out.append(f"{name}: silent")
            continue
        if name == "mix" and m["true_peak_db"] > -0.1:
            clip = m.get("clipping") or {"count": 0, "events": []}
            start = report["range"][0]
            where = ", ".join(f"{fmt.clock(start + e['t'])} ({e['peak_db']:+.1f})" for e in clip["events"])
            detail = f" · spots above 0 dBFS: {clip['count']}, strongest: {where}" if clip["count"] else ""
            out.append(f"mix: true peak {m['true_peak_db']:+.1f} dBTP — clipping at the output{detail}")
        low = m["stereo"]["correlation_low"]
        if low is not None and low < 0.5 and m["bands_db"][0] > -60:
            out.append(f"{name}: correlation below 120 Hz {low:.2f} — the lows drop out in mono")
        corr = m["stereo"]["correlation"]
        if corr is not None and corr < OUT_OF_PHASE:
            out.append(f"{name}: correlation {corr:+.2f} — out of phase: the channels cancel in mono")
        elif corr is not None and corr < 0:
            out.append(f"{name}: correlation {corr:+.2f} — nearly uncorrelated, very wide: check it in mono")
        if m["dc"] > 0.01:
            out.append(f"{name}: DC offset {m['dc']:.3f}")
    return out


def _num(value, pattern="{:.1f}", none="-") -> str:
    return none if value is None else pattern.format(value)


def _width(value) -> str:
    return "mono" if value is None or value < -60 else f"{value:.1f}"


def _hz(value: float) -> str:
    return f"{value / 1000:.1f}k" if value >= 1000 else f"{value:.0f}"


def summary(report: dict) -> str:
    """A few-line summary of the report, the part Claude reads."""
    rng = report["range"]
    lines = [f"analysis {report['id']} · {fmt.clock(rng[0])}–{fmt.clock(rng[1])} · bands Hz: " + " | ".join(report["band_labels"])]
    width = max(len(n) for n in report["files"])
    for name, m in report["files"].items():
        if m["silent"]:
            lines.append(f"{name:<{width}}  silent")
            continue
        st = m["stereo"]
        head = (
            f"{name:<{width}}  {_num(m['lufs'])} LUFS  LRA {_num(m['lra'])}  TP {m['true_peak_db']:+.1f}  "
            f"crest {m['crest_db']:.1f}  corr {_num(st['correlation'], '{:.2f}')}  width {_width(st['width_db'])}"
        )
        lines.append(head)
        lines.append(" " * width + "  bands " + " | ".join(f"{v:.0f}" for v in m["bands_db"]))
        if len(m["regions"]) > 1:
            lines.append(" " * width + "  " + " · ".join(f"{k} {_num(v)}" for k, v in m["regions"].items()))
    if report["conflicts"]:
        lines.append("masking (who is masked by whom, in bands that matter to the masked track; dB — masker's excess):")
        for c in report["conflicts"]:
            where = ", ".join(f"{fmt.clock(rng[0] + a)}–{fmt.clock(rng[0] + b)}" for a, b in c.get("where", []))
            lines.append(
                f"  {c['victim']} masked by {c['masker']}  {_hz(c['lo'])}-{_hz(c['hi'])} Hz  "
                f"{c['overlap'] * 100:.0f}% of time  {c['diff_db']:+.0f} dB" + (f"  · longest: {where}" if where else "")
            )
    if report["warnings"]:
        lines.append("warnings:")
        lines += [f"  {w}" for w in report["warnings"]]
    lines += report.get("notes", [])
    return "\n".join(lines)
