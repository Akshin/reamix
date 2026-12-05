# Project from a multitrack

The main way to start a song: the user puts the track files into a folder, and `reamix multitrack`
builds a REAPER project from them for mixing. For Claude — the "New song from a multitrack" section
in `skills/reamix/SKILL.md`.

## Flow

```
song folder/
  Song KICK.wav, Song VOX.wav, gtr/Song GTR L.wav …   the multitrack, as the user put it
  Song.als                                             optional: tempo, time signature, regions
  reaper/song folder.rpp                               the project for mixing
  reaper/.reamix/multitrack/scan.json, layout.txt      scan and layout
  references/                                          reference tracks: the build creates the folder
  CLAUDE.md, docs/                                     memory about the song (reamix init)
```

1. `reamix multitrack` — scan: a table of files and a draft layout.
2. Claude rewrites the layout for mixing (folder buses, clear names, regions). It asks for the tempo only
   when neither the `.als` nor the audio gave a trustworthy one (`tempo ?` in the draft).
3. `reamix multitrack --build` right away — writes the `.rpp`, opens it in REAPER and saves it. Claude
   shows the tree after the build; a change before mixing starts is a rebuild with `--force`.

A session opened in such a folder starts this by itself: the plugin's SessionStart hook
(`hooks/session-start.sh`) tells Claude that the folder is a multitrack without a project, and whether
reamix still has to be set up (DECISIONS.md, 2026-12-05).
4. `reamix init`, `reamix analyze` — the analysis stays with Claude as a baseline: the material is
   raw, and there is no point retelling its "problems". To the user — the first question of the "Vision" stage
   (the mixing stages are in the skill).

The Claude session is open in the song folder, while the project lies in `reaper/`: `reamix` commands find
it on their own (`cli.track_dir`), and the foreign-project guard checks the active project against `reaper/`.

## Scan

What is measured for each file (`multitrack.measure`) and why:

| Field | What it is | What it shows |
|---|---|---|
| channels | mono, stereo, `stereo=mono` (the channels are identical) | a mono source in a stereo file |
| peak, RMS | dBFS | level headroom, empty files (peak below −80) |
| crest | peak minus RMS | percussive (above 15) or steady sound (below 8) |
| audible | the first and last place louder than "peak − 50 dB" | where the track plays in the song |
| low/high | share of energy below 250 Hz and above 4 kHz | kick and bass versus cymbals |

This is enough to sort out tracks with names like `new` or `Audio 12` without listening to them.
Measurements are cached in `scan.json` by file size and modification time: a repeat scan is instant.

Not scanned: `reaper/`, `references/`, `Backup/`, Ableton's service folders, and, in a folder with an `.als`, also
`Samples/` (it holds the project's samples, not the multitrack). The common prefix of the file names is removed:
when exporting tracks, Ableton puts the project name there.

## Tempo from the audio

Without an `.als` (or with one that cannot be read) the scan estimates the tempo from the stems
(`multitrack.estimate_tempo`, `groove.estimate_tempo`). An `.als` tempo always wins: with one, the audio is
not listened to for tempo.

1. Which files: drums and percussion by name — the track's or its subfolder's (`bus_of` → DRUMS or PERC:
   kick, snare, hat, overheads, perc, shaker, clap…); without such names, files with crest ≥ 15 dB; else all.
2. Hits: `groove.onsets` — the same detector as `reamix groove` — on each file, every hit weighted by the file's
   peak just after it, so a loud kick counts for more than a quiet shaker, as in the mix.
3. Period: the hits are smeared (10 ms) into an envelope; its autocorrelation shows the periods at which they
   repeat. The strongest one between 60 and 200 bpm wins, weighed towards 80–160 (every steady pulse has a
   level in that octave: a ballad at 70 keeps 70 only when its 8ths are clearly weaker than its beats). If the
   hits half a beat off are at least half as strong as those on the beat, the pulse is twice as fast — kick
   and snare alternating at 174 is 174, not 87.
4. Exact tempo and phase: a weighted straight line through the hits on the beats. The tempo is rounded to a
   whole or half bpm when the measurement cannot tell it from one (within 0.03 bpm or three standard errors),
   else kept to two decimals — a rounded tempo would drift off the recording.

**Confidence** (0–100 %) is how much of the hit strength lands on the grid of 16ths and 8th triplets at that
tempo for the whole song, scaled so that hits at random times score 0 (they stay under 40 %); fewer than
16 beats with a hit lower it further. A hit counts as on the grid within 1/32 of a beat or 12 ms. Programmed
drums score near 100 %, a part played to a click with ±10 ms of jitter 60–90 % (measured on synthetic parts). A tempo that moves — played without a click, rubato, a
tempo change mid-song — scores near 0, because one fixed grid cannot follow it; the estimator also measures how
periodic the hits are locally (`pulse`), so the report can tell "a clear beat that drifts" from "no beat".

| Confidence | Draft layout | Report, second line |
|---|---|---|
| ≥ 50 % | `# tempo 124 estimated from the audio (5 drum files), confidence 93%` and `tempo 124` | `tempo 124 from the audio (5 drum files, confidence 93%) · timesig 4/4 assumed` |
| lower, clear beat | `tempo ?`, the comment: `a clear beat, but not one steady tempo (about 120 …): played without a click or the tempo changes; ask the user` | the same words |
| lower | `tempo ?`, the comment: `best guess from the audio 116 (…, confidence 40%, too low): ask the user` | the same words |
| no hits | `tempo ?`, the comment: `no steady beat in the audio: ask the user` | the same words |

The time signature stays 4/4: the hits alone do not tell 3/4 from 4/4 reliably, so the report says
"timesig 4/4 assumed".

**Grid phase.** REAPER's grid starts at 0:00, and stems exported from a DAW usually start on bar 1. The scan
measures where the beats sit against that grid; beyond 20 ms it adds an `attention:` note
(`the beats land 60 ms after REAPER's grid lines at 120 bpm — the stems may not start on a bar line`) and a
comment in the draft. Nothing is shifted: Claude tells the user. Only the beat is checked, not the bar: stems
that start on beat 2 land on the grid with their bars off by a beat.

The estimate is cached in `scan.json` with a key of every file's size and modification time (and the
estimator's version): a repeat scan is instant, a changed file measures again.

Limits: half-time and double-time feels are a matter of convention (a trap beat at 140 with the snare on 3
reads as 70); a song with tempo changes or played without a click gets `tempo ?` — its tempo map has to be
built by hand; swing finer than 8th triplets lowers the confidence; drums missing from the stems (a song
carried by a strummed guitar) leave the estimate to all files, which is less sure.

## From the .als

If there is an Ableton project in the folder (the newest one is taken), the following is read from it:

- tempo and time signature — into the layout header. The tempo is treated as constant: with tempo automation
  the initial value is taken, and the scan warns about it;
- locators → regions: a locator is a point, a region runs from it to the next one, the last one — to
  the end of the recording; the range before the first locator is the region "start";
- track groups — a hint for the layout, if a file name unambiguously matched a track name.
  Tracks with the same name (`new`, `new`) can't be told apart by file name.

## Layout

A text file that Claude edits:

```
tempo 92
timesig 4/4
region 0:00.000 0:20.870 Intro

DRUMS
  Kick <- Song KICK.wav
Bass <- Song BASS.wav
```

A line without `<-` is a folder, a two-space indent is nesting, `Name <- file` is a track. A file is named
relative to the multitrack folder with `/` on every system, as the scan writes it (`gtr/Song GTR.wav`);
a name written with `\` (as Windows writes paths) finds the same file.
`SENDS` is the bus for return tracks: under it a line without `<-` is an empty return track, not a
folder. The draft ends with `SENDS` and three returns (`Verb Short`, `Verb Long`, `Delay`); elsewhere an
empty folder is skipped.
Region time is in seconds or `m:ss.mmm`. `tempo ?` — the tempo is unknown, and the build will refuse; the
comment above it carries what the audio suggested.
The scan writes the draft once and doesn't overwrite an edited layout (`--force` — from scratch).

The folder structure is decided by Claude together with the user, not by the code: the rules are in the skill. The build
checks only formal things: the file exists, isn't empty, isn't listed twice; files left out of the
layout are listed.

## Project

One track per file, an item from zero over the whole file length, faders at zero, pan in the center:
the balance is already in the files. Every mix bus has its own color, the same in every song (`multitrack.BUS_COLORS`): one muted palette
with equal saturation and lightness, the hue running warm to cool down the project — DRUMS brick, PERC
copper, BASS ochre, GUITARS sage, KEYS sea green, SYNTHS steel blue, VOCALS lavender, FX mauve, SENDS
slate. The tracks inside a bus take its color. The bus is found by words in the name (`bus_of`: "Kick In"
→ DRUMS, "Synth Bass" → BASS), so a lone top-level track gets its bus's color too; a folder that names no
bus gets the next of four extra colors in the same palette, a lone track that names none a neutral one.
`rx.track_add` gives a track added inside a folder the folder's color. Paths to
files are relative, with `/` on every system (`../Song KICK.wav`): REAPER on Windows reads them, and REAPER
on macOS would take `..\Song KICK.wav` for a file name, so a project built on Windows opens on a Mac too.
There are no plugins, so the build doesn't need REAPER.
The project forces the stems' sample rate (`SAMPLERATE 48000 1 0`; mixed rates — the one most files have):
REAPER plays and renders at it instead of resampling to the audio device's rate (DECISIONS.md).

Opening (`multitrack.open_in_reaper`):

| REAPER | What the command does |
|---|---|
| closed | launches it with the project (`open -a REAPER file`; on Windows `reaper.exe file` — found through its installer's registry entry or in Program Files — or the program `.rpp` files open with), waits for the bridge, saves |
| open, the active tab is empty | opens the project in it via `bridge/import.lua` and saves |
| open, another project in the tab | touches nothing: the user opens a tab or the file |

Saving right after opening is needed because REAPER considers a project opened from a file
written as text to be modified. When the system cannot say whether REAPER runs (no `pgrep` or
`tasklist`), a bridge with a fresh heartbeat counts as a running REAPER.

## References

The build creates `references/` in the song folder. `reamix reference` looks for the file there: by name or
part of the name, and without a name it takes the only file in the folder.

## Verified live (REAPER 7.81, test folder)

Build with REAPER closed: it launched with the project, the bridge came up, the project was saved — all
within 2 seconds. REAPER got the nested folders, 10 regions from the `.als`, items over the whole length of the
files; `reamix state` run from the song folder found the project in `reaper/`.

## Not verified

- A real export from Ableton: how it names the files of tracks with the same name and whether
  the file names match the track names in the `.als`.
- Formats other than WAV: `.m4a` can't be read (libsndfile), `.mp3` depends on the library version.
- Windows: starting REAPER with `reaper.exe <rpp>`, finding it through the registry, REAPER on Windows
  opening relative paths written with `/`.
