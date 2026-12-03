# Importing a project from Ableton Live

`reamix import-als <file.als>` builds a REAPER project from an Ableton project: tracks, groups,
clips, plugins with their settings, automation. For Claude — the `ableton-to-reaper` skill
(`skills/ableton-to-reaper/SKILL.md`).

## How it works

```
.als (gzipped XML) ──▶ ableton.py: model ──▶ importer.py: conversion ──▶ rpp.py: .rpp text
                                                   │                        ▲
                                                   ▼                        │
                              bridge/import.lua in an empty REAPER tab: FX chains
```

1. **Parsing** (`src/reamix/ableton.py`). The file is read in full: it holds everything Ableton
   saves about the project, including the state of every plugin. A script inside Ableton would give
   less: its API exposes neither plugin state nor arrangement automation.
2. **Conversion** (`src/reamix/importer.py`). Beats → seconds via the tempo map, clips → items,
   automation → envelope points, sends and sidechain → receives on tracks.
3. **Plugins** (`bridge/import.lua`). A plugin block in `.rpp` is a header with the input layout
   plus the state; only REAPER knows the header. So each track's chain is built
   in a live REAPER on a temporary track, and its `<FXCHAIN` block is taken as text.
4. **Writing** (`src/reamix/rpp.py`). The project is written as a single file and opened in place of the
   workbench; REAPER immediately saves it in its full form.

The project goes to `<Ableton project folder>/reaper/<name>.rpp`. Samples are not copied: the paths to
them are relative (`../Samples/...`, `..\Samples\...` on Windows), and both projects read the same
files. The import's service data is in `reaper/.reamix/import/<name>/`: `report.json`, `native.json`
(parameters of native devices), `plan.json`, plugin states, envelope points, chain blocks.

## Workbench

Plugins are loaded into the user's REAPER, so:

- an **empty active tab** is required — the temporary tracks are created in it, and the finished project
  is later opened in it too. The user opens the tab: the "New project tab" action
  shows the modal project settings window, and the bridge stalls on it;
- the import doesn't start if any tab has **unsaved changes**: a crashing
  plugin takes all of REAPER down with it (`--unsaved-ok` lifts this restriction);
- the tab is tagged (`SetProjExtState`), and every request checks the tag: if the user
  has switched tabs, the plugins won't land in someone else's project;
- plugin instances **live until the end of the import**. Creating and deleting a plugin in one call
  is not possible: Hammer Mk2 (Kush Audio) then crashes REAPER from a deferred handler
  that fires after the deletion.

## Mapping

| Ableton | REAPER | Accuracy |
|---|---|---|
| group | folder (`ISBUS`) | exact |
| return and send | track and `AUXRECV` receive; "pre" on the return → mode 3 | exact |
| track volume, pan, on/off switch | `VOLPAN`, `MUTESOLO` | exact |
| pan law (0 dB in the center, +3 dB at the sides) | −3 dB with compensation, sine curve (`VOLPAN … 1.414`) | per Ableton's documentation |
| track color | `PEAKCOL` from the Live 10–12 palette | exact |
| output to another track | a receive on that track, master output disabled | exact |
| plugin sidechain | a receive on channels 3/4, track widened to 4 channels | routing exact; the input inside the plugin is enabled by its state |
| clip without warp | item: position, length, offset in the file | exact |
| warped clip | playback rate; on tempo changes or with internal warp markers — stretch markers | positions exact, sound — a different algorithm |
| looped clip | one item per loop pass | exact |
| gain, transpose, fades, clip deactivation | take volume and pitch, fades, item mute | exact; fade shape is the default one |
| MIDI clip | MIDI item: notes, velocity, muted notes | exact |
| controller envelopes in a MIDI clip (sustain, modulation, pitch bend, pressure) | MIDI messages in the item | smooth sections — up to 32 messages per beat |
| tempo and its automation | `TEMPO` and `TEMPOENVEX` points | smooth sections — as steps |
| markers (locators) | `MARKER` | exact |
| automation of volume, pan, on/off switch, sends | `VOLENV2`, `PANENV2` (sign inverted), `MUTEENV`, `AUXVOLENV` | curves — as eight segments |
| VST3, VST2, AU plugin | the same plugin with the same state; on Windows (no AU) an AU becomes its VST3 — see AU → VST3 below | exact |
| automation of a plugin parameter, of a plugin's on/off switch | parameter envelope, bypass envelope | exact; the parameter is matched by name |
| frozen track | the freeze audio, plugins bypassed | as in Ableton |
| rack with one chain | plugins in series | chain volume is not carried over |

Not carried over: Ableton's native devices and their automation (parameters — in `native.json`),
racks with parallel chains (the plugins are placed bypassed), ARA plugins, Session
view clips and take lane clips, envelopes inside audio clips (volume and pitch modulation), time signature
changes within the song, track delay, outputs to external channels, split stereo
panning, the crossfader.

## The Ableton format: what matters

- Time in the arrangement is in beats (quarter notes). For a warped clip the loop bounds (`Loop/*`) and
  fades are in clip beats; for a clip without warp — in seconds of the file.
- Warp markers are pairs "file second ↔ clip beat"; linear between them, beyond the ends — by the
  outermost segment. Ableton places the last marker itself; it continues the slope.
- The first point of any automation sits at time `-63072000` — the value before the start.
  Curvature is stored in the point where the segment starts (`CurveControl*` — Bézier control
  points as fractions of the segment).
- Automation is bound to its target by number (`PointeeId` ↔ `AutomationTarget Id`).
- A controller envelope in a MIDI clip points to the track's `MidiControllers/ControllerTargets.N`:
  `N = 0` — pitch bend (−8192…8191), `1` — channel pressure, then — controller
  `N − 2` (so `ControllerTargets.66` is sustain, CC 64).
- Volume is linear gain; `0.0003162` (−70 dB) means "off".
- A plugin parameter is stored in the `LastUserRange` range, not 0..1; the value `0.1234567687`
  is a placeholder for "unknown".
- VST3 state is `ProcessorState` and `ControllerState`; AU — the `ClassInfo` plist; VST2 — a chunk.
- The time signature is stored as one number: `numerator − 1 + 99 × denominator's power of two` (201 — 4/4).
- The relative sample path is the more reliable one (`RelativePath` with `RelativePathType` 3):
  the project may have been moved to another machine.
- A project saved on the other system — a full path `C:\…` or `\\server\…` read on a Mac, `/Users/…`
  read on Windows (`ableton._foreign`) — finds its samples only by `RelativePath`, with either
  separator. A sample not found that way keeps its original path and is reported missing.

## The REAPER format: what was found out live (REAPER 7.81)

- REAPER accepts **VST3 state** via `TrackFX_SetNamedConfigParm(…, 'vst_chunk', base64)`.
  Layout: `length, 1, processor state, length, 0, controller state` (lengths are
  uint32). This is exactly what Ableton stores. Verified on UADx 175-B, Pro-Q 4, Hammer Mk2:
  the parameters after loading matched the values from the `.als`.
- **AU state** can't be read or written via `vst_chunk`. It lives in the track chunk:
  `version (1001), 0, number of inputs, 8 bytes per input, number of outputs, 8 bytes per output,
  plist length, plist, 10-byte tail`. Only the plist and its length change
  (`import.lua: au_with_state`). Verified on Pro-Q 4, UADx API 2500, MHB Green.
- **AU → VST3**, when there is no AU version but there is a VST3 one (`importer.au_state_for_vst3`); on
  Windows, which has no AU, always. Converted only where both formats store the same thing inside:
  - FabFilter: the plist key `FabFilterPluginState` = an `FFBS` block (`'FFBS', 1, N, N × float32`), and
    after it what VST3 keeps in the controller (`FQ4p…`, `FS2a…`: preset name, metadata). VST3
    appends tails: `FFpr 01 00 00 00 00 00 00 00` to the processor, `FFed` and 8
    zeros to the controller. Without the controller tail `vst_chunk` returns true and the sound changes, but the parameters
    stay at their defaults. Verified on Pro-Q 4 (×19) and Saturn 2 from a real project: the state
    read back after loading matched the `.als` byte for byte.
  - JUCE: the plist key `jucePluginState` is the VST3 processor state as is, the controller
    is empty; the plugin appends the service block `JUCEPrivateData` (bypass) itself. Verified on
    Addictive Drums 2. The `data` key in the same plist (AU parameters) is not needed.
  Other AU formats are opaque — such a plugin is placed bypassed with default settings.
- An AU's name in REAPER is "Manufacturer: Name", and both are in the `.als`. Waves names differ — those
  are looked up by component codes in `reaper-auplugins*-bc.ini`.
- VST3 is matched by GUID (`Uid/Fields.0–3` in the `.als` ↔ `{…}` in `reaper-vstplugins*.ini`),
  VST2 — by numeric ID.
- REAPER loads **ARA plugins** (Vovious, Melodyne) through ARA: the state from Ableton isn't applied to them,
  and a second such plugin on a track is not inserted — REAPER shows a modal
  window instead. So they are not placed at all; the sign is the string `ARA Main Factory Class` in the VST3's
  code: `Contents/MacOS/*` of the bundle on macOS; on Windows `Contents/<arch>-win/*` (`x86_64-win`,
  `arm64ec-win`…) or, in older plugins, the single `.vst3` file.
- The master chain in the project file is the `<MASTERFXLIST` block, with the same content as `<FXCHAIN`;
  master envelopes — `<MASTERVOLENV2`, `<MASTERPANENV2`.
- The pan envelope is inverted: `−1` is right. The mute envelope: `1` — playing, `0` — muted.
- With `VOLTYPE 1` the volume envelope in the file stores gain, not the fader scale.
- Color: `0x1000000 | R | G << 8 | B << 16` (verified on macOS; Windows' COLORREF has the same byte order,
  not verified live).
- REAPER opens relative paths with `..`; `.mp4` and `.m4a` are a `VIDEO` source.
- Tempo points in the file are given by time. Steps instead of smooth transitions make the calculation
  match REAPER's map exactly: on a project with 33 tempo changes the discrepancy is 0.000 ms.
- Stretch markers are written as the line `SM position source + …`; with `SOFFS 0` and rate 1
  the position is seconds from the start of the item.

## Not verified

- How warped clips sound by ear: marker positions were checked by calculation, there was no comparison with an
  Ableton render.
- The fade units of warped clips (beats) were inferred from data: four clips with a fade of
  `0.006` at 90 BPM — that's the standard 4 ms.
- Pan law — per Ableton's documentation, not measured.
- Projects from Live 11 and older: in Live 10 file paths are stored differently.
- AU → VST3 is verified only on FabFilter and one JUCE plugin; VST3 → AU and VST2 ↔ VST3 are not converted.
- AU plugins with ARA are not recognized (the sign is looked for only in VST3).
- VST2 without chunk support: the state is stored as a parameter list and is not carried over.
- Nothing on Windows has been run live yet: the ARA sign in Windows VST3 files, which slash Ableton
  writes in `RelativePath` there, the FabFilter and JUCE conversion with the Windows VST3 builds, the
  track colour, the workbench and opening the project (docs/CURRENT.md, "Windows").
