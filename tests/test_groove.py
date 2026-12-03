"""Groove: hits and how they land on the grid, on signals with a known offset."""

import numpy as np
import pytest

from reamix import groove
from reamix.analysis import Audio

SR = 48000
PRE = groove.PREROLL
STEP = 0.125  # a sixteenth at 120 bpm
LINES = np.arange(64) * STEP  # four bars of 4/4
LABELS = groove.line_levels(np.arange(64) % 16, [1.0] * 64, 6)


def kick():
    t = np.arange(int(0.25 * SR)) / SR
    return np.sin(2 * np.pi * 60 * t) * np.exp(-t / 0.08)


def burst(seed=0):
    t = np.arange(int(0.06 * SR)) / SR
    return 0.5 * np.random.default_rng(seed).standard_normal(len(t)) * np.exp(-t / 0.015)


def swell():
    # A note with a 20 ms rise: its "start" is blurred.
    t = np.arange(int(0.3 * SR)) / SR
    return np.sin(2 * np.pi * 110 * t) * np.minimum(t / 0.02, 1) * np.exp(-np.maximum(t - 0.15, 0) / 0.03)


def track(times, sound, gains=None, seconds=8.0):
    """Hits at the given times in the range; a preroll before the range, as in the command's render."""
    out = np.zeros(int((PRE + seconds) * SR))
    for i, at in enumerate(times):
        a = int(round((PRE + at) * SR))
        s = sound()[: len(out) - a]
        out[a : a + len(s)] += s * (1 if gains is None else gains[i])
    return Audio(np.column_stack([out, out]), SR)


def hits_of(audio, **kw):
    hits = groove.onsets(audio, **kw)
    return hits | {"t": hits["t"] - PRE}


def test_hits_on_the_grid_read_zero():
    row = groove.against_grid(hits_of(track(np.arange(16) * 0.5, kick)), LINES, LABELS, 6)
    assert row["hits"] == 16 and list(row["levels"]) == ["beats"]
    assert row["offset"] == pytest.approx(0, abs=0.3) and row["spread"] < 0.1
    assert row["attack"] < 1 and not row["loose"] and row["swing"] is None


def test_laid_back_snare_reads_its_delay_and_jitter_reads_as_spread():
    late = np.arange(8) + 0.5 + 0.012
    row = groove.against_grid(hits_of(track(late, burst)), LINES, LABELS, 6)
    assert row["hits"] == 8 and row["offset"] == pytest.approx(12, abs=0.3) and row["spread"] < 0.1
    jitter = np.random.default_rng(3).normal(0, 0.004, 64)
    row = groove.against_grid(hits_of(track(LINES[4:] + 0.012 + jitter[4:], burst)), LINES, LABELS, 6)
    assert row["offset"] == pytest.approx(12, abs=2) and row["spread"] == pytest.approx(4, abs=1.5)


def test_swing_is_not_sloppiness():
    # Weak sixteenths 15 ms late: the pair lasts 250 ms, the weak one sits at 56 %.
    swung = LINES + np.where(np.arange(64) % 2 == 1, 0.015, 0)
    row = groove.against_grid(hits_of(track(swung, burst)), LINES, LABELS, 6)
    assert {k: (v["hits"], round(v["offset"])) for k, v in row["levels"].items()} == {"beats": (16, 0), "1/8": (16, 0), "1/16": (32, 15)}
    assert row["offset"] == pytest.approx(7.5, abs=0.3) and row["spread"] < 0.2
    assert row["swing"][0] == "1/16" and row["swing"][1] == pytest.approx(56, abs=0.2)


def test_triplet_shuffle_needs_its_own_grid():
    # Shuffle: the weak eighth on the third triplet. The 1/8 grid reads it as 67 % swing,
    # the triplet grid as hitting the line.
    beats = np.arange(16) * 0.5
    shuffle = np.sort(np.concatenate([beats, beats + 1 / 3]))
    hits = hits_of(track(shuffle, burst))
    eighths = np.arange(32) * 0.25
    row = groove.against_grid(hits, eighths, groove.line_levels(np.arange(32) % 8, [1.0] * 32, 12), 12)
    assert row["swing"][0] == "1/8" and row["swing"][1] == pytest.approx(66.7, abs=0.3)
    triplets = np.arange(48) / 6
    row = groove.against_grid(hits, triplets, groove.line_levels(np.arange(48) % 12, [1.0] * 48, 8), 8)
    assert row["levels"]["1/8t"]["offset"] == pytest.approx(0, abs=0.3) and row["swing"] is None


def test_quiet_bleed_between_hits_is_not_counted():
    gains = np.where(np.arange(64) % 4 == 0, 1.0, 0.05)  # bleed at −26 dB between the hits
    audio = track(LINES, burst, gains)
    assert len(groove.onsets(audio)["t"]) == 16
    assert len(groove.onsets(audio, floor_db=40)["t"]) == 64


def test_slow_attack_is_measured_late_and_says_so():
    row = groove.against_grid(hits_of(track(np.arange(16) * 0.5, swell)), LINES, LABELS, 6)
    assert row["hits"] == 16 and 3 < row["offset"] < 12
    assert row["attack"] > groove.SLOW_ATTACK_MS
    assert "slow attack" in groove.table("groove", [{"n": 4, "name": "Bass"} | row])


def test_sustained_and_silent_tracks_have_no_hits(tmp_path):
    import soundfile

    t = np.arange(8 * SR) / SR
    tone = np.sin(2 * np.pi * 80 * t)
    # A steady sound gives no hits, except the file edge if the render started mid-sound.
    assert list(groove.onsets(Audio(np.column_stack([tone, tone])[SR:], SR))["t"]) == pytest.approx([0], abs=0.001)
    assert len(groove.onsets(Audio(np.zeros((SR, 2)), SR))["t"]) == 0
    # The command renders with a preroll and ignores the edge.
    soundfile.write(tmp_path / "pad.wav", np.column_stack([tone, tone]), SR, subtype="FLOAT")
    hits, silent = groove.read_onsets(tmp_path / "pad.wav", 16.0 - PRE, PRE)
    assert len(hits["t"]) == 0 and not silent
    soundfile.write(tmp_path / "empty.wav", np.zeros((SR, 2)), SR, subtype="FLOAT")
    assert groove.read_onsets(tmp_path / "empty.wav", 0.0, 0.0)[1]


def test_hits_beyond_the_range_are_dropped():
    # A hit half a step before the range and a hit on its right edge do not belong to the range.
    row = groove.against_grid(hits_of(track([-0.1, 0.0, 0.5, 1.0, 1.5, 2.0], burst)), LINES[:16], LABELS[:16], 6)
    assert row["hits"] == 4


def test_levels_follow_the_time_signature():
    assert LABELS[:8] == ["beats", "1/16", "1/8", "1/16", "beats", "1/16", "1/8", "1/16"]
    # In 6/8 the beat is an eighth: there are no weak eighths.
    assert groove.line_levels(range(4), [0.5] * 4, 6) == ["beats", "1/16", "beats", "1/16"]
    assert groove.line_levels(range(6), [1.0] * 6, 4) == ["beats", "1/16t", "1/8t", "1/8", "1/8t", "1/16t"]
    assert groove.line_levels(range(2), [2.0] * 2, 24) == ["beats", "1/4"]


def test_anchor_compares_coinciding_hits_only():
    hat = hits_of(track(LINES, burst))
    snare = hits_of(track(np.arange(8) + 0.5 + 0.007, burst))
    row = groove.against_anchor(snare, hat["t"])
    assert row["hits"] == 8 and row["matched"] == 8
    assert row["offset"] == pytest.approx(7, abs=0.3) and row["spread"] < 0.1
    # The anchor plays rarely: hits between its hits have nothing to compare with.
    rare = groove.against_anchor(hat, snare["t"])
    assert rare["hits"] == 64 and rare["matched"] == 8 and rare["offset"] == pytest.approx(-7, abs=0.3)
    assert "offset" not in groove.against_anchor(snare, hat["t"][:1])


def test_part_off_the_grid_is_flagged_and_its_places_are_not_shown():
    # Hits at random times: the spread is about a third of the grid step.
    free = np.sort(np.random.default_rng(5).uniform(0.2, 7.8, 40))
    free = free[np.concatenate([[True], np.diff(free) > 0.08])]
    row = groove.against_grid(hits_of(track(free, burst)), LINES, LABELS, 6)
    assert row["loose"] and row["spread"] > 0.2 * 125
    line = groove.table("groove", [{"n": 5, "name": "Vox"} | row]).splitlines()[2]
    assert "not locked to the grid" in line and "swing" not in line and line.count("—") == 3


def test_table_shows_levels_and_names_what_is_left_out():
    swung = LINES + np.where(np.arange(64) % 2 == 1, 0.015, 0)
    rows = [
        {"n": 2, "name": "Kick"} | groove.against_grid(hits_of(track(np.arange(16) * 0.5, kick)), LINES, LABELS, 6),
        {"n": 5, "name": "Hat", "shift": 3.0} | groove.against_grid(hits_of(track(swung, burst)), LINES, LABELS, 6),
        {"n": 7, "name": "Pad"} | groove.against_grid(groove.onsets(Audio(np.zeros((SR, 2)), SR)), LINES, LABELS, 6),
        {"n": 9, "name": "FX", "silent": True, "hits": 0},
    ]
    assert groove.table("groove · " + groove.tempo(LINES, 6), rows).splitlines() == [
        "groove · 120 bpm · grid 1/16 = 125 ms",
        "             hits     mean   spread    beats      1/8     1/16   attack",
        "  2 Kick       16     +0.1     ±0.0     +0.1        —        —       <1",
        "  5 Hat        64     +7.6     ±0.0     +0.1     +0.1    +15.1        1  · swing 1/16 56% · track shifted by +3 ms",
        "fewer than 4 hits, not in the table: 7 Pad",
        "silent in the range: 9 FX",
    ]
