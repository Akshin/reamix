---
name: ableton-to-reaper
description: Moves an Ableton Live project (.als) into a REAPER project with the command reamix import-als — tracks, groups, warped clips, MIDI, plugins with their settings, automation. Use when the user asks to move, convert, import, transfer or open an Ableton project in REAPER (in any language), or names an .als file.
---

# Moving an Ableton project into REAPER

The command `reamix import-als` reads an `.als` file and builds a REAPER project next to it:
`<Ableton project folder>/reaper/<name>.rpp`. The audio is shared — both projects point at the same
`Samples/` folder, samples are not copied. The import is one-way: it is a snapshot of the `.als` at
the moment of the run; later edits in Ableton will not reach REAPER.

If the user only needs to mix the song, this import is not needed: it is simpler and more accurate
to export the tracks from Ableton as files (a multitrack) and build the project with the `reamix`
skill — section "New song from a multitrack". Import the `.als` when REAPER needs the live plugins,
clips and MIDI.

You cannot hear the sound. Your part is to run the import, report honestly what came across exactly
and what did not, and help close the gaps.

## Steps

1. **Find the `.als`.** The path from the user's message; if there is none — `ls *.als` in the
   current folder. Leave the `Backup/` folder alone. Several files — ask which one.
2. **Check REAPER:** `reamix status`. "bridge is not running" — ask the user to open REAPER. No
   `reamix` command — reamix is not set up yet: ask the user to run `/reamix:setup`.
3. **Prepare the user** in one message, before the run:
   - an **empty tab** must be active in REAPER: File → New project tab (close the Project Settings
     window if it appears). The plugins are assembled there and the finished project opens in it;
   - open REAPER projects must be **saved**: the plugins load into this same REAPER, and if one of
     them crashes, unsaved work is lost;
   - a large project takes minutes to load: REAPER does not respond meanwhile — that is normal. If
     it shows a window from some plugin (licence, warning), the window has to be closed and the
     import continues.
4. **Run:** `reamix import-als "<file.als>"`. Give the command a generous timeout (10 minutes).
   The command explains its own refusals — pass the reason to the user and retry after the fix:

   | Refusal | What to do |
   |---|---|
   | "an empty project tab is needed in REAPER" | the user opens a tab, you retry |
   | "REAPER has unsaved changes" | the user saves; `--unsaved-ok` — only if the user decided so themselves |
   | "project already exists" | `reaper/` holds an earlier import, possibly with a mix in progress: ask. `--force` overwrites, `--out <folder>` puts it alongside |
   | "plugin import interrupted on track …" | REAPER did not respond: it crashed on a plugin from the list or is waiting on its window. The project with tracks, clips and the plugins already assembled is written. Name the plugins, ask the user to look at REAPER, offer to retry with `--force`; if that does not help — `--no-plugins` |

5. **Summarise the result** in your own words, briefly: how many tracks, items and plugins came
   across; then whatever in the "not imported or needs attention" block affects the sound. Do not
   quote paths or long lists. What the lines mean — in the section below.
6. **The project is already open in REAPER** (in that empty tab) and saved. Ask the user to start
   playback and compare it with Ableton by ear.
7. **Next — mixing.** Go into the `reaper/` folder and work with the `reamix` skill: there
   `reamix init` sets up the song docs, `reamix state` shows the project.

## Flags

| Flag | When |
|---|---|
| `--out <folder>` | put the project somewhere other than `reaper/` next to the `.als` |
| `--force` | overwrite an existing `.rpp` (only with the user's consent) |
| `--copy-media` | copy files that lie outside the Ableton project folder (Downloads, Splice) into the project: otherwise they are linked by full path, and the project breaks when the files are moved |
| `--ignore-freeze` | for frozen tracks, take the source clips and live plugins rather than the freeze audio |
| `--no-plugins` | only tracks, clips and mixer automation; REAPER not needed |
| `--no-open` | don't open the finished project in REAPER |
| `--unsaved-ok` | don't stop because of unsaved projects in REAPER |

## What comes across

| Exactly | Approximately | Not imported |
|---|---|---|
| tracks, groups → folders, returns and sends | warp: the same markers, but a different algorithm stretches (élastique Pro) | Ableton's native devices and their automation |
| volume, pan, mute, colours, names | automation curves — as short straight lines | racks with parallel chains (plugins are added disabled) |
| VST3, VST2 and AU (macOS) with their settings | gradual tempo changes — as small steps | Session view clips, take lanes |
| mixer and plugin parameter automation | pan law (as in Ableton: +3 dB at the edges) | ARA plugins (Melodyne, VocAlign, Vovious) |
| | | volume and pitch envelopes inside audio clips |
| clips, fades, clip gain, transposition | | time signature changes within the song, track delay |
| MIDI: notes, sustain pedal and other controllers, pitch bend | | |
| tempo and its automation, markers | | outputs to external audio interface channels |
| sidechain (via a send to channels 3/4) | | |

## How to read the result and what to do about it

The full data is in `reaper/.reamix/import/<name>/`: `report.json` (everything per track),
`native.json` (parameters of native devices), `plan.json` (which plugins went where).
Do not pull them into context whole: take the track you need with `jq` or `grep`.

- **"Ableton's native devices (N)"** — Echo, EQ Eight, Glue Compressor, Utility, Simpler and the
  rest do not exist in REAPER. Options, from exact to simple:
  1. *Freeze the track in Ableton* (Freeze Track), save and rerun the import: the converter takes
     the freeze audio — it already has all the devices in it. The track's plugins are added
     disabled. For instruments (Simpler, Drum Rack, Operator) this is the only exact way.
  2. *Build a replacement in REAPER.* The device parameters are in `native.json`
     (`jq '.[] | select(.track == "5 Vocal")' native.json`): EQ Eight has bands
     `Bands.N/ParameterA/{IsOn,Mode,Freq,Gain,Q}`, Utility has `Gain`, `StereoWidth`,
     compressors have threshold, ratio, attack, release. Add the replacement through `reamix do`
     with a plugin the user prefers (`reamix prefs`, `reamix plugins find`), one track at a time,
     and ask the user to listen. Utility is easier to replace with the track's own volume, pan and
     width: `rx.track_set`.
  3. *Leave it as is* if the device was off or does not affect the sound.
  The `automated` field in `native.json` lists parameters that had automation: it is lost.
- **"plugins not found in REAPER"** — REAPER does not see the plugin in the format used in Ableton,
  nor in any other. If the plugin is installed: REAPER → Settings → Plug-ins → VST → Re-scan (on
  Windows: Options → Preferences → Plug-ins → VST → Re-scan), then `reamix plugins scan` and rerun the
  import. If it is not installed — name it.
- **"ARA plugins not added"** — Melodyne, VocAlign, Vovious and the like work through ARA in
  REAPER: they will not pick up edits made in Ableton. The exact way is to freeze the track in
  Ableton and rerun the import; otherwise the user adds the plugin in REAPER themselves and redoes
  the edits.
- **"converted from AU to VST3"** — Ableton had an AU, REAPER has only the VST3 (always so on
  Windows, which has no AU: the project was made on a Mac). FabFilter and JUCE-based plugins
  (Addictive Drums and many others) keep the same settings inside: the plugin is added enabled, with
  the settings from Ableton. Nothing to do.
- **"plugin available only in another format"** — Ableton had, say, a VST3, and REAPER sees only
  the AU (or an AU whose settings do not convert to VST3). The plugin is added in its place,
  disabled, with default settings. On macOS the exact way is to install the missing format
  (installers usually let you choose AU and VST3), rescan plugins and rerun the import. On Windows
  an AU cannot be installed: the user enables the plugin and sets it up again, by ear or from a
  preset saved in that plugin on the Mac.
- **"plugin did not accept its settings" / "REAPER could not add"** — a rare case; name the
  plugins, they will have to be set up by hand.
- **"racks with parallel chains"** — an Audio Effect Rack with several chains does not fit into a
  REAPER FX chain. The plugins are added disabled; offer to build the parallel path by hand (a send
  to a separate track) and enable them.
- **"MIDI tracks without an instrument"** — the instrument was an Ableton native device or a plugin
  that is not there. The notes are in place, there is no sound: freeze in Ableton or another
  instrument.
- **"frozen tracks"** — the freeze audio is used, the source clips and MIDI are not imported, the
  plugins are disabled. If live plugins are needed — rerun with `--ignore-freeze`.
- **"sidechain … on channels 3/4"** — the routing is done; ask the user to check that the external
  input is enabled in the plugin itself.
- **"files not found"** — clips of these files are skipped. In Ableton: File → Manage Files → find
  what is missing, then Collect All and Save, and rerun the import. A project made on the other
  system (on a Mac, opened on Windows, or the other way round) finds only the samples that travelled
  inside its folder: Collect All and Save on the original computer before copying it over.
- **"outside the project folder"** — files from Downloads, Splice and the like. The most reliable
  is Collect All and Save in Ableton before the import; or rerun with `--copy-media`.
- **"REAPER tempo map differs"** — should not appear; if it does, positions after tempo changes
  are wrong: tell the user and do not continue with the mix.

## What to expect from the sound

Not everything will sound the same. Causes of differences, from common to rare: Ableton's native
devices (they are missing), warp (a different stretching algorithm — most noticeable on drums in
Beats mode), plugins with their own random behaviour. To check objectively: ask the user to export
the mix from Ableton to a file, then in the `reaper/` folder run `reamix analyze` and
`reamix reference <export.wav>` — the comparison shows the difference in loudness, peaks and band
balance. A difference in a single band usually points to a track with a lost device.

## What not to do

- Do not rerun with `--force` if the user has already worked in the REAPER project: the import
  wipes the mix. Ask and offer `--out`.
- Do not get around the refusal about unsaved projects silently.
- Do not edit the `.als` and do not change anything in the Ableton project folder except the
  `reaper/` folder.
