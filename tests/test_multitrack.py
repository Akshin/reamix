"""Project from a multitrack: folder scan, tempo and regions from the .als or from the audio, layout, building the .rpp."""

import gzip
import json

import numpy as np
import pytest
import soundfile

from reamix import cli, client, compat, multitrack, paths, rpp

SR = 48000


def tone(freq: float, seconds: float = 4.0, start: float = 0.0, level: float = 0.25) -> np.ndarray:
    t = np.arange(int(SR * seconds)) / SR
    return level * np.sin(2 * np.pi * freq * t) * (t >= start)


def write(path, left, right=None, sr=SR):
    path.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(str(path), left if right is None else np.stack([left, right], axis=1), sr, subtype="FLOAT")


def als(folder, tempo=92.0, locators=((8, "Verse"), (24, "Chorus"))):
    """Ableton project with a DRUMS group (KICK inside) and a VOX track — as much as the scan reads."""

    def track(tag, tid, name, group=-1):
        return (
            f'<{tag} Id="{tid}"><Name><EffectiveName Value="{name}"/></Name><TrackGroupId Value="{group}"/>'
            f'<DeviceChain><Mixer><Speaker><Manual Value="true"/></Speaker></Mixer></DeviceChain></{tag}>'
        )

    master = (
        '<MainTrack Id="0"><Name><EffectiveName Value="Main"/></Name><DeviceChain><Mixer>'
        f'<Tempo><Manual Value="{tempo}"/></Tempo><TimeSignature><Manual Value="200"/></TimeSignature></Mixer></DeviceChain></MainTrack>'
    )
    marks = "".join(f'<Locator Id="{i}"><Time Value="{beat}"/><Name Value="{name}"/></Locator>' for i, (beat, name) in enumerate(locators))
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?><Ableton Creator="Ableton Live 12.1"><LiveSet><Tracks>'
        + track("GroupTrack", 1, "DRUMS") + track("AudioTrack", 2, "KICK", 1) + track("AudioTrack", 3, "VOX") + track("AudioTrack", 4, "VOX")
        + f"</Tracks>{master}<Locators><Locators>{marks}</Locators></Locators></LiveSet></Ableton>"
    )
    (folder / "Song.als").write_bytes(gzip.compress(xml.encode()))


@pytest.fixture
def stems(tmp_path):
    folder = tmp_path / "My Song"
    write(folder / "Song KICK.wav", tone(60), tone(60))  # both channels identical
    write(folder / "Song VOX.wav", tone(440, start=2.0), tone(440, start=2.0) * 0.5)
    write(folder / "Song HAT.wav", tone(9000, level=0.1))  # mono
    write(folder / "Song muted.wav", np.zeros(SR * 4))
    write(folder / "gtr" / "Song GTR.wav", tone(330, seconds=2.0), tone(660, seconds=2.0), sr=44100)
    (folder / "reaper" / "media").mkdir(parents=True)
    write(folder / "reaper" / "media" / "render.wav", tone(100))
    write(folder / "Backup" / "old.wav", tone(100))
    write(folder / "references" / "ref.wav", tone(100))  # references are not part of the multitrack
    write(folder / "Samples" / "sample.wav", tone(100, seconds=4.0))
    return folder


def by_name(result):
    return {f["name"]: f for f in result["files"]}


def test_scan_measures_files_and_skips_own_folders(stems):
    result = multitrack.scan(stems)
    files = by_name(result)
    # The shared name prefix ("Song ") is removed; our own and service folders are not scanned, Samples without an .als is an ordinary folder.
    assert sorted(files) == ["GTR", "HAT", "KICK", "VOX", "muted", "sample"]
    kick, vox, hat = files["KICK"], files["VOX"], files["HAT"]
    assert kick["dual_mono"] and not vox["dual_mono"] and hat["channels"] == 1
    assert kick["low"] > 0.99 and hat["high"] > 0.99 and vox["low"] < 0.01 and vox["high"] < 0.01
    assert (vox["start"], vox["end"]) == pytest.approx((2.0, 4.0), abs=0.11) and kick["start"] == 0
    assert kick["peak_db"] == pytest.approx(-12.04, abs=0.05) and kick["crest"] == pytest.approx(3.0, abs=0.1)
    assert files["muted"]["silent"] and files["GTR"]["sr"] == 44100 and files["GTR"]["path"] == "gtr/Song GTR.wav"
    assert result["als"] is None
    # A repeat scan takes measurements from the cache: a file is not re-read until it changes.
    cached = json.loads((stems / "reaper/.reamix/multitrack/scan.json").read_text(encoding="utf-8"))
    cached["files"][0]["peak_db"] = 123.0
    (stems / "reaper/.reamix/multitrack/scan.json").write_text(json.dumps(cached), encoding="utf-8")
    assert multitrack.scan(stems)["files"][0]["peak_db"] == 123.0


def test_als_gives_tempo_regions_and_groups(stems):
    als(stems)
    result = multitrack.scan(stems)
    info = result["als"]
    assert (info["file"], info["tempo"], info["timesig"], info["tempo_changes"]) == ("Song.als", 92.0, [3, 4], False)
    assert [(round(m["time"], 3), m["name"]) for m in info["locators"]] == [(5.217, "Verse"), (15.652, "Chorus")]
    files = by_name(result)
    assert "sample" not in files  # next to an .als, Samples holds the Ableton project's samples, not the multitrack
    assert files["KICK"]["als"]["groups"] == ["DRUMS"]
    assert "als" not in files["VOX"]  # the project has two VOX tracks: the file name cannot tell them apart

    draft = multitrack.draft(result).splitlines()
    assert draft[2:4] == ["tempo 92", "timesig 3/4"]
    # A locator is a point: a region runs from it to the next one, the last one to the end of the recording.
    assert draft[4:7] == ["region 0:00.000 0:05.217 start", "region 0:05.217 0:15.652 Verse", ""]
    body = draft[7:]
    assert body[:6] == ["HAT <- Song HAT.wav", "VOX <- Song VOX.wav", "gtr", "  GTR <- gtr/Song GTR.wav", "DRUMS", "  KICK <- Song KICK.wav"]


# ── Tempo from the audio ─────────────────────────────────────────────────────

BEAT_SR = 16000  # low rate and short files: the tempo tests stay fast


def hits_track(times, kind: str, seconds: float = 16.0, gain: float = 1.0) -> np.ndarray:
    """A drum part: a kick (low sine thump), a snare (noise burst) or a hat (short quiet noise) at the given times."""
    rng = np.random.default_rng(len(times))
    t = np.arange(int(0.2 * BEAT_SR)) / BEAT_SR
    sound = {
        "kick": np.sin(2 * np.pi * 55 * t) * np.exp(-t / 0.06),
        "snare": 0.5 * rng.standard_normal(len(t)) * np.exp(-t / 0.03),
        "hat": 0.15 * rng.standard_normal(len(t)) * np.exp(-t / 0.008),
    }[kind]
    out = np.zeros(int(seconds * BEAT_SR))
    for at in times:
        a = int(at * BEAT_SR + 0.5)
        if 0 <= a < len(out):
            out[a : a + len(sound)] += sound[: len(out) - a] * gain
    return out


def drum_folder(folder, bpm: float, shift: float = 0.0, names=("KICK", "SNARE", "HAT"), pad: bool = False, seconds: float = 16.0):
    """A rock beat: kick on 1 and 3, snare on 2 and 4, hats on 8ths; shift moves it all later."""
    beat = 60 / bpm
    beats = np.arange(0, seconds, beat) + shift
    write(folder / f"Song {names[0]}.wav", hits_track(beats[::2], "kick", seconds), sr=BEAT_SR)
    write(folder / f"Song {names[1]}.wav", hits_track(beats[1::2], "snare", seconds), sr=BEAT_SR)
    write(folder / f"Song {names[2]}.wav", hits_track(np.arange(0, seconds, beat / 2) + shift, "hat", seconds, 0.6), sr=BEAT_SR)
    if pad:  # a sustained chord that changes off the beat: not a drum, it must not throw the tempo off
        t = np.arange(int(seconds * BEAT_SR)) / BEAT_SR
        write(folder / "Song PAD.wav", 0.2 * np.sin(2 * np.pi * np.where(t < 7.3, 220, 247) * t), sr=BEAT_SR)
    return folder


@pytest.mark.parametrize("pad", [False, True])
@pytest.mark.parametrize("bpm", [90, 124, 140, 174])
def test_tempo_is_estimated_from_the_drums(tmp_path, bpm, pad):
    folder = drum_folder(tmp_path / "Song", bpm, pad=pad)
    result = multitrack.scan(folder)
    est = result["tempo"]
    # Within a beat per minute and no octave error: kick and snare alternating is not half the tempo.
    assert est["bpm"] == pytest.approx(bpm, abs=1) and est["confidence"] >= multitrack.TEMPO_SURE
    assert (est["source"], est["files"]) == ("drums", 3) and abs(est["offset"]) < 5
    draft = multitrack.draft(result).splitlines()
    assert draft[2:5] == [f"# tempo {est['bpm']:g} estimated from the audio (3 drum files), confidence {est['confidence']:.0%}", f"tempo {est['bpm']:g}", "timesig 4/4"]
    report = multitrack.report(result, folder / "layout.txt")
    assert f"no .als in the folder: tempo {est['bpm']:g} from the audio (3 drum files, confidence" in report and "grid lines" not in report


def test_tempo_from_percussive_files_without_drum_names(tmp_path):
    folder = drum_folder(tmp_path / "Song", 128, names=("Audio 1", "Audio 2", "Audio 3"), pad=True)
    est = multitrack.scan(folder)["tempo"]
    assert est["bpm"] == 128 and (est["source"], est["files"]) == ("percussive", 3)  # the steady pad is left out


def test_no_steady_beat_leaves_the_tempo_to_the_user(tmp_path):
    folder = tmp_path / "Ambient"
    for i, (freq, start) in enumerate([(110, 0.0), (165, 1.3), (220, 4.1), (330, 9.7)]):
        write(folder / f"Pad {i}.wav", tone(freq, seconds=12.0, start=start), sr=SR)
    result = multitrack.scan(folder)
    assert not multitrack.tempo_sure(result["tempo"])
    draft = multitrack.draft(result).splitlines()
    assert draft[3] == "tempo ?" and draft[2].startswith("# tempo ? — ") and draft[2].endswith("ask the user")
    assert "no .als in the folder: tempo ? — " in multitrack.report(result, folder / "layout.txt")


def test_beats_off_the_grid_are_reported(tmp_path):
    folder = drum_folder(tmp_path / "Song", 120, shift=0.06)
    result = multitrack.scan(folder)
    est = result["tempo"]
    assert est["bpm"] == 120 and est["offset"] == pytest.approx(60, abs=3)
    report = multitrack.report(result, folder / "layout.txt")
    assert "attention:" in report and "the beats land 60 ms after REAPER's grid lines at 120 bpm" in report
    draft = multitrack.draft(result).splitlines()
    assert draft[3:5] == ["# the beats land 60 ms after REAPER's grid lines: the stems may not start on a bar line", "tempo 120"]


def test_als_tempo_wins_over_the_audio(tmp_path):
    folder = drum_folder(tmp_path / "Song", 124)
    als(folder, tempo=92.0)
    result = multitrack.scan(folder)
    assert result["tempo"] is None and multitrack.draft(result).splitlines()[2] == "tempo 92"


def test_tempo_estimate_is_cached_until_a_file_changes(tmp_path, monkeypatch):
    folder = drum_folder(tmp_path / "Song", 100)
    first = multitrack.scan(folder)["tempo"]
    assert first["bpm"] == 100

    def fail(*args):
        raise AssertionError("the files did not change: the estimate comes from scan.json")

    monkeypatch.setattr(multitrack, "estimate_tempo", fail)
    assert multitrack.scan(folder)["tempo"] == first
    monkeypatch.undo()
    drum_folder(folder, 110, seconds=15.0)  # other files: other sizes
    assert multitrack.scan(folder)["tempo"]["bpm"] == 110


def test_tempo_confidence_tells_a_steady_grid_from_drift_and_noise():
    from reamix import groove

    def eighths(bpm_at, seconds=180.0, jitter=0.005):
        """Hits on 8ths, strong on the beats, with a drummer's jitter; bpm_at gives the tempo at a time."""
        t = [0.0]
        while t[-1] < seconds:
            t.append(t[-1] + 30 / bpm_at(t[-1]))
        t = np.array(t[:-1])
        return t + np.random.default_rng(1).normal(0, jitter, len(t)), np.where(np.arange(len(t)) % 2, 0.3, 1.0)

    steady = groove.estimate_tempo(*eighths(lambda x: 120.0, jitter=0.012), 180.0)
    assert steady["bpm"] == 120 and steady["confidence"] > 0.6 and steady["spread"] == pytest.approx(12, abs=2)
    # Played without a click: the beat is clear, but a fixed grid drifts off it by a quarter of a second.
    drift = groove.estimate_tempo(*eighths(lambda x: 120 + np.sin(x / 30)), 180.0)
    assert drift["confidence"] < 0.2 and drift["pulse"] >= multitrack.PULSE_CLEAR
    change = groove.estimate_tempo(*eighths(lambda x: 120.0 if x < 90 else 130.0), 180.0)
    assert change["confidence"] < 0.2
    rng = np.random.default_rng(0)
    noise = groove.estimate_tempo(np.sort(rng.uniform(0, 120, 300)), rng.uniform(0.2, 1, 300), 120.0)
    assert noise["confidence"] < 0.3 and noise["pulse"] < multitrack.PULSE_CLEAR
    assert groove.estimate_tempo(np.arange(5.0), np.ones(5), 5.0) is None  # too few hits to tell


def test_tempo_is_rounded_only_as_far_as_the_measurement_allows():
    from reamix import groove

    assert groove.round_bpm(123.98, 0.001) == 124 and groove.round_bpm(92.52, 0.001) == 92.5
    assert groove.round_bpm(123.27, 0.001) == 123.27  # a tempo between: rounding would drift off the beat
    assert groove.round_bpm(123.8, 0.1) == 124  # a rough measurement cannot tell 123.8 from 124


def test_tempo_words_for_every_verdict():
    base = {"source": "drums", "files": 4, "offset": 0.0}
    words = lambda **est: multitrack.tempo_words(base | est)  # noqa: E731
    assert words(bpm=124.0, confidence=0.93) == "124 from the audio (4 drum files, confidence 93%) · timesig 4/4 assumed"
    # A clear beat that a fixed grid does not fit: played without a click, or the tempo changes.
    assert words(bpm=120.0, confidence=0.07, pulse=0.8) == (
        "? — a clear beat, but not one steady tempo (about 120 from 4 drum files, confidence 7%): played without a click or the tempo changes; ask the user"
    )
    assert words(bpm=116.0, confidence=0.4, pulse=0.2) == "? — best guess from the audio 116 (4 drum files, confidence 40%, too low): ask the user"
    assert multitrack.tempo_words({"bpm": None, "source": "all", "files": 3}) == "? — no steady beat in the audio: ask the user"
    assert multitrack.tempo_words(None) == "? — no steady beat in the audio: ask the user"


def test_report_is_compact_and_flags_problems(stems):
    result = multitrack.scan(stems)
    text = multitrack.report(result, stems / "layout.txt")
    lines = text.splitlines()
    assert lines[0].endswith("My Song · files 6 · 0:04.0 · 44100/48000 Hz") and "no .als in the folder" in lines[1]
    assert any("Song KICK.wav" in line and "stereo=mono" in line and "100/0" in line for line in lines)
    assert "empty, left out of the layout (1): Song muted.wav" in text
    assert "sample rates differ: 44100 Hz — 1, 48000 Hz — 4" in text
    assert "shorter than the rest (1)" in text and "gtr/Song GTR.wav 0:02.2" in text


LAYOUT = """\
# comment
tempo 92.5
timesig 6/8
region 0:00 0:05.217 Intro
region 5.217 1:02 Verse 1

DRUMS
  Kick <- Song KICK.wav
  CYMBALS
    <- Song HAT.wav
Lead Vox <- Song VOX.wav
"""


def test_layout_is_parsed():
    layout = multitrack.parse_layout(LAYOUT)
    assert (layout.tempo, layout.timesig) == (92.5, (6, 8))
    assert layout.regions == [(0.0, 5.217, "Intro"), (5.217, 62.0, "Verse 1")]
    assert layout.rows == [(0, "DRUMS", None), (1, "Kick", "Song KICK.wav"), (1, "CYMBALS", None), (2, "Song HAT", "Song HAT.wav"), (0, "Lead Vox", "Song VOX.wav")]
    assert multitrack.parse_layout("tempo ?\nA <- a.wav\n").tempo is None
    with pytest.raises(multitrack.MultitrackError, match="line 2: indent is not under a folder"):
        multitrack.parse_layout("A <- a.wav\n  B <- b.wav\n")
    with pytest.raises(multitrack.MultitrackError, match="line 1: cannot parse"):
        multitrack.parse_layout("region start end\n")


def test_layout_with_legacy_russian_keywords_still_parses():
    # Layouts written by older versions use Russian keywords and a decimal comma.
    layout = multitrack.parse_layout("темп 92,5\nразмер 6/8\nрегион 0:00 0:05.217 Intro\nA <- a.wav\n")
    assert (layout.tempo, layout.timesig, layout.regions) == (92.5, (6, 8), [(0.0, 5.217, "Intro")])
    assert layout.rows == [(0, "A", "a.wav")]
    assert multitrack.parse_layout("темп ?\nA <- a.wav\n").tempo is None


def test_project_is_assembled_from_layout(stems):
    result = multitrack.scan(stems)
    project, notes = multitrack.assemble(multitrack.parse_layout(LAYOUT), result, stems / "reaper")
    assert [(t.name, t.folder) for t in project.tracks] == [("DRUMS", (1, 1)), ("Kick", (0, 0)), ("CYMBALS", (1, 1)), ("Song HAT", (2, -2)), ("Lead Vox", (0, 0))]
    drums, kick, _, hat, vox = project.tracks
    # A bus has its own color in every song, the tracks inside take it; a lone track gets its bus's color.
    assert drums.color == kick.color == hat.color == multitrack.BUS_COLORS["DRUMS"] and vox.color == multitrack.BUS_COLORS["VOCALS"]
    assert (kick.items[0].file, kick.items[0].position, kick.items[0].length) == ("../Song KICK.wav", 0.0, 4.0)
    assert kick.vol == 1.0 and kick.pan_law == -1.0  # the balance is already in the files, pan law as in REAPER
    assert notes == ["not in the layout (2): gtr/Song GTR.wav, Samples/sample.wav"]

    text = rpp.render(project)
    assert "TEMPO 92.5 6 8" in text and 'MARKER 2 5.217 "Verse 1" 1' in text and 'MARKER 2 62 "" 1' in text
    # The project runs at the stems' rate, forced: otherwise REAPER plays and renders at the device's.
    assert project.srate == 48000 and "SAMPLERATE 48000 1 0" in text
    assert "SAMPLERATE" not in rpp.render(rpp.Project())

    fail = lambda body: multitrack.assemble(multitrack.parse_layout("tempo 90\n" + body), result, stems / "reaper")  # noqa: E731
    with pytest.raises(multitrack.MultitrackError, match="file from the layout is not in the folder: nope.wav"):
        fail("X <- nope.wav\n")
    with pytest.raises(multitrack.MultitrackError, match="appears twice in the layout"):
        fail("A <- Song KICK.wav\nB <- Song KICK.wav\n")
    with pytest.raises(multitrack.MultitrackError, match="empty or unreadable"):
        fail("A <- Song muted.wav\n")
    with pytest.raises(multitrack.MultitrackError, match="has no tempo"):
        multitrack.assemble(multitrack.parse_layout("tempo ?\nA <- Song KICK.wav\n"), result, stems / "reaper")


def test_bus_colors_follow_names_not_order():
    assert multitrack.bus_of("Drums") == multitrack.bus_of("Kick In") == "DRUMS"
    assert multitrack.bus_of("Synth Bass") == "BASS" and multitrack.bus_of("Vox FX") == "VOCALS"
    assert multitrack.bus_of("BVs") == "VOCALS" and multitrack.bus_of("Gtr Rhythm L") == "GUITARS"
    assert multitrack.bus_of("Ohm") is None and multitrack.bus_of("Lead") is None  # two-letter words only whole
    assert multitrack.bus_color("STRINGS", True, 0) == multitrack.EXTRA_COLORS[0]
    assert multitrack.bus_color("Theremin", False, 0) == multitrack.NEUTRAL


def test_sends_bus_holds_return_tracks(stems):
    result = multitrack.scan(stems)
    assert multitrack.draft(result).endswith("SENDS\n  Verb Short\n  Verb Long\n  Delay\n")
    body = "tempo 90\nBASS\n  Bass <- Song KICK.wav\nSTRINGS\n  Vln <- Song VOX.wav\nEMPTY\nSENDS\n  Vox Plate\n  Delay\n"
    project, notes = multitrack.assemble(multitrack.parse_layout(body), result, stems / "reaper")
    names = [(t.name, t.folder, t.color, len(t.items)) for t in project.tracks]
    slate = multitrack.BUS_COLORS["SENDS"]
    assert names[-3:] == [("SENDS", (1, 1), slate, 0), ("Vox Plate", (0, 0), slate, 0), ("Delay", (2, -1), slate, 0)]
    assert project.tracks[0].color == multitrack.BUS_COLORS["BASS"] and project.tracks[2].color == multitrack.EXTRA_COLORS[0]
    assert "empty folders skipped: EMPTY" in notes and "return tracks: Vox Plate, Delay" in notes


def test_mixed_rates_take_the_rate_most_files_have(stems):
    result = multitrack.scan(stems)
    build = lambda body: multitrack.assemble(multitrack.parse_layout("tempo 90\n" + body), result, stems / "reaper")  # noqa: E731
    project, notes = build("Gtr <- gtr/Song GTR.wav\nKick <- Song KICK.wav\nVox <- Song VOX.wav\n")
    assert project.srate == 48000 and "sample rates differ: the project runs at 48000 Hz, REAPER resamples the other files" in notes
    project, _ = build("Gtr <- gtr/Song GTR.wav\n")
    assert project.srate == 44100


def test_paths_have_forward_slashes_on_every_system(stems, backslashes):
    r"""The scan names files with /, the .rpp points to them with / (REAPER on macOS takes ..\Song KICK.wav for
    a file name; REAPER on Windows reads ../Song KICK.wav), and a layout written with \ names the same file."""
    result = multitrack.scan(stems)
    assert "gtr/Song GTR.wav" in {f["path"] for f in result["files"]}
    build = lambda body: multitrack.assemble(multitrack.parse_layout("tempo 90\n" + body), result, stems / "reaper")  # noqa: E731
    project, notes = build("Gtr <- gtr\\Song GTR.wav\n<- Song KICK.wav\n")
    gtr, kick = project.tracks
    assert (gtr.items[0].file, kick.items[0].file, kick.name) == ("../gtr/Song GTR.wav", "../Song KICK.wav", "Song KICK")
    assert "\\" not in rpp.render(project) and notes[0] == "not in the layout (3): Samples/sample.wav, Song HAT.wav, Song VOX.wav"
    with pytest.raises(multitrack.MultitrackError, match=r"file appears twice in the layout: gtr\\Song GTR.wav"):
        build("A <- gtr/Song GTR.wav\nB <- gtr\\Song GTR.wav\n")


def test_cli_scan_then_build(stems, monkeypatch, capsys):
    monkeypatch.setattr(paths, "IPC", stems.parent / ".ipc")  # no bridge
    monkeypatch.setattr(multitrack, "reaper_running", lambda: True)
    monkeypatch.chdir(stems)
    layout = stems / "reaper/.reamix/multitrack/layout.txt"
    assert cli.main(["multitrack"]) == 0
    assert f"draft layout: {layout.resolve()}" in capsys.readouterr().out and "tempo ?" in layout.read_text(encoding="utf-8")

    # No tempo yet: the build explains what to do; a scan does not overwrite a hand-edited layout.
    assert cli.main(["multitrack", "--build"]) == 1
    assert "has no tempo" in capsys.readouterr().err
    layout.write_text(LAYOUT, encoding="utf-8")
    assert cli.main(["multitrack"]) == 0 and layout.read_text(encoding="utf-8") == LAYOUT
    capsys.readouterr()

    assert cli.main(["multitrack", "--build"]) == 0
    out = capsys.readouterr().out
    project = stems / "reaper" / "My Song.rpp"
    assert str(project.resolve()) in out and "tracks 3 · folders 2 · tempo 92.5 · timesig 6/8 · regions 2" in out
    assert "project not opened in REAPER: REAPER is open, but the bridge is not running" in out
    text = project.read_text(encoding="utf-8")
    assert text.count("<TRACK") == 5 and text.count("<ITEM") == 3 and 'FILE "../Song VOX.wav"' in text
    assert (stems / "references").is_dir() and f"put reference tracks in {(stems / 'references').resolve()}" in out

    project.write_text("my mix", encoding="utf-8")
    assert cli.main(["multitrack", "--build"]) == 1 and project.read_text(encoding="utf-8") == "my mix"
    assert cli.main(["multitrack", "--build", "--force"]) == 0 and project.read_text(encoding="utf-8") == text


def test_built_project_opens_in_blank_reaper_tab(stems, monkeypatch, capsys):
    monkeypatch.chdir(stems)
    cli.main(["multitrack"])
    (stems / "reaper/.reamix/multitrack/layout.txt").write_text(LAYOUT, encoding="utf-8")
    calls = []

    def call(code, **kwargs):
        calls.append(code.split("return imp.")[1].split("(")[0])
        return {"project": "x", "tracks": 5, "items": 3, "fx": 0, "offline": {}, "times": {}}

    monkeypatch.setattr(multitrack, "reaper_running", lambda: True)
    monkeypatch.setattr(client, "alive", lambda: {"project": "", "age": 0})
    monkeypatch.setattr(client, "call", call)
    assert cli.main(["multitrack", "--build"]) == 0
    assert calls == ["workbench", "open"] and "project opened in REAPER and saved: tracks 5, items 3" in capsys.readouterr().out

    def busy(code, **kwargs):
        raise client.BridgeError("REAPER's active tab is not blank")

    monkeypatch.setattr(client, "call", busy)
    assert cli.main(["multitrack", "--build", "--force"]) == 0
    assert "another project is in REAPER's active tab" in capsys.readouterr().out


def test_closed_reaper_is_launched_with_the_project(stems, monkeypatch, capsys):
    monkeypatch.chdir(stems)
    cli.main(["multitrack"])
    (stems / "reaper/.reamix/multitrack/layout.txt").write_text(LAYOUT, encoding="utf-8")
    project = (stems / "reaper" / "My Song.rpp").resolve()
    launched, calls = [], []
    monkeypatch.setattr(multitrack, "reaper_running", lambda: False)
    if compat.WINDOWS:  # reaper.exe where the installer put it
        exe = stems / "REAPER (x64)" / "reaper.exe"
        monkeypatch.setattr(compat, "reaper_exe", lambda: exe)
        monkeypatch.setattr(compat, "detach", lambda cmd, **kw: launched.append(cmd) or True)
        expected = [str(exe), str(project)]
    else:
        monkeypatch.setattr(multitrack.subprocess, "run", lambda cmd, **kw: launched.append(cmd) or type("Done", (), {"returncode": 0})())
        expected = ["open", "-a", "REAPER", str(project)]
    # The bridge starts with REAPER and reports that the built project is the active one.
    monkeypatch.setattr(client, "alive", lambda: {"project": str(project), "age": 0} if launched else None)

    def call(code, **kwargs):
        calls.append((code.split("return imp.")[1].split("(")[0], kwargs.get("project")))
        return {"tracks": 5, "items": 3, "offline": {}, "saved": True}

    monkeypatch.setattr(client, "call", call)
    assert cli.main(["multitrack", "--build"]) == 0
    assert launched == [expected] and calls == [("settle", project.parent)]
    assert "REAPER launched, project opened and saved: tracks 5, items 3" in capsys.readouterr().out


def test_session_in_multitrack_folder_works_with_project_in_reaper(stems, monkeypatch, capsys):
    monkeypatch.chdir(stems)
    assert cli.main(["init"]) == 1  # no project yet
    assert cli.track_dir() == stems.resolve()
    (stems / "reaper" / "My Song.rpp").write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    # The "project is in the folder the command runs from" guard accepts reaper/ inside the song folder.
    assert cli.track_dir() == (stems / "reaper").resolve()
    capsys.readouterr()
    assert cli.main(["init"]) == 0
    assert (stems / "CLAUDE.md").is_file() and (stems / "docs" / "CURRENT.md").is_file() and (stems / "reaper" / ".reamix").is_dir()
    assert not (stems / "reaper" / "CLAUDE.md").exists()


def test_reference_is_found_in_references_folder(stems, monkeypatch):
    monkeypatch.chdir(stems)
    (stems / "reaper" / "My Song.rpp").write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    refs = stems / "references"
    (refs / "ref.wav").unlink()
    with pytest.raises(client.BridgeError, match="no references: put a file in"):
        cli.reference_file(None)
    write(refs / "Daft Punk.wav", tone(100))
    assert cli.reference_file(None) == refs / "Daft Punk.wav"  # a single file is taken without a name
    write(refs / "Other.wav", tone(100))
    with pytest.raises(client.BridgeError, match="references/ has several files, name one: Daft Punk.wav, Other.wav"):
        cli.reference_file(None)
    assert cli.reference_file("daft") == refs / "Daft Punk.wav" and cli.reference_file("Other.wav") == refs / "Other.wav"
    assert cli.reference_file(str(refs / "Other.wav")) == refs / "Other.wav"
    with pytest.raises(client.BridgeError, match=r"no such file: nope \(in references/: Daft Punk.wav, Other.wav\)"):
        cli.reference_file("nope")
