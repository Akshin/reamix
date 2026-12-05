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
2. Claude asks for the tempo and time signature if there is nowhere to take them from, rewrites the layout for
   mixing (folder buses, clear names, regions) and shows it to the user.
3. `reamix multitrack --build` — writes the `.rpp`, opens it in REAPER and saves it.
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
Region time is in seconds or `m:ss.mmm`. `tempo ?` — the tempo is unknown, and the build will refuse.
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
