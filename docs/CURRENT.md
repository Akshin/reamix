# Current status

## Done (2026-10-01)
- **Bridge** `bridge/reamix_bridge.lua` — requests via files, undo block with rollback on error,
  wrong-project guard, snapshots before and after an edit, an "alive" signal.
- **`rx.*` functions** `bridge/lib.lua` — project skeleton, plugin parameters, setting a
  parameter by the plugin's display value, track properties, plugins (add, remove, bypass),
  sends, reading and writing envelopes, track snapshot and restore, render.
- **CLI** — `status`, `doctor`, `reload`, `state`, `fx`, `eval`, `do`, `undo`, `ab`, `play`, `stop`,
  `snapshot`, `changes`, `analyze`, `ride`, `groove`, `phase`, `trim`, `gain`, `reference`, `plugins scan|find`, `prefs`, `init`,
  `multitrack`, `import-als`, `setup`, `uninstall`, `clean`, `permissions`.
- **Plugin catalog** and other user data — in `~/.reamix/`.
- **Installation** — a Claude Code plugin since 0.2.0: `/reamix:setup` (`reamix setup`), `/reamix:uninstall`
  (`reamix uninstall`), `doctor` (see "Plugin" and "Uninstall and snapshot pruning" below). Public docs: README, CHANGELOG, issue template, CI (see "Public docs" below).
- **Analysis** `src/reamix/analysis.py` — render metrics and masking detection.
- **Windows** — since 0.3.0 (bridge 7), not verified live yet: see "Windows" below.
- **Tests** — 285: the bridge against a fake REAPER API (including what a request cannot reach),
  accuracy of analysis and groove measurement, catalog, import, multitrack, setup, uninstall, permissions
  and the runtime copy, what stays on disk and snapshot pruning, the release, the Windows branches
  (`uv run pytest`; on macOS 2 of them are skipped: they need a real Windows).

## Verified in live REAPER (2026-10-01, REAPER 7.81, test project)
- Bridge via Load ReaScript; a request round trip — about 50 ms; `reamix reload` restarts
  the bridge from within itself.
- `do`: undo block, rollback on an error mid-edit, snapshots before and after, change list.
- `rx.fx_add` by catalog names — VST, VST3, AU, CLAP, JS.
- `rx.fx_set` with `fmt` — exact hits on ReaEQ, ReaComp and Pro-Q 4 (740 parameters).
- Track properties, send (the destination is resolved by number), volume, pan,
  mute and plugin parameter envelopes; reading points to a file.
- Snapshot of 7 tracks — 4 ms; `rx.restore_track` brings the track back together with the plugins'
  internal state. `undo`, `changes`, wrong-project guard, `init` from a song folder.

- `reamix analyze`: rendering the mix and stems (7 files of 32 s each — about a second), metrics,
  masking, loudness per region, cache. Metric accuracy is covered by tests on signals with a
  known answer (EBU −23 LUFS reference signal, sines).

- `reamix fx`: only parameters that differ from the defaults — verified on VST, VST3, AU, CLAP, JS.
- `reamix ride`: on the test project's vocal the spread went 3.7 → 1.9 LU, old envelope points
  kept; the edit was undone with `reamix undo`.
- `reamix reference` on an mp3 file.
- The skill in a new chat: the owner opened a chat in the test project's folder; that chat added analysis
  and the edit "piano −5 dB" without hints from this development session.

- Bridge autostart from `__startup.lua` when REAPER starts.
- `reamix ab` with looped playback of a range and edits blocked in the "before" state.
- `rx.folder`, `rx.bus`, `rx.sidechain`: bass ducked under the kick via ReaComp — RMS of the bass stem dropped
  from −5.9 to −26 dB; the external input of Pro-C 2 (CLAP) enabled via `{text = "Ext"}`.

- Timestamps in analysis: clipping locations and masking ranges.
- `reamix phase` (matching and unrelated tracks) and `reamix ride --vs-mix`: the distance of the
  vocal to the rest of the mix wandered by 5.4 LU, now 2.8.

## Mixing stages (2026-10-02)
Replaced on 2026-12-05 by one automatic mix ("Automatic mix and evaluations" below); kept as history.

The "Mixing stages" section in the `reamix` skill: Setup → Vision → Groove → Editing → Tone & dynamics →
Space → Automation → Check & premaster; before each stage 3–5 questions (one at a time, with
answer options), at the end a report,
verdict and snapshot; headroom for mastering from the editing stage on. Gain staging: `reamix trim` puts
a trim (`JS:utility/volume`) as the first plugin, to −18 dBFS average with peaks no higher than −6;
`reamix gain` shows the level after each plugin. The "Vision" stage ends with an open
question about the song and a section plan: how the sections differ in width, frequency response, density and
space (the song's `docs/architecture.md`, "Sections and transitions"). Song templates: the stage — in
`docs/CURRENT.md`, answers about the vision — in `CLAUDE.md`. After building from a multitrack, Claude
asks the vision questions right away. Why — in [DECISIONS.md](DECISIONS.md).

Verified live (test project, edits undone): a region from `reaper.AddProjectMarker2` and
deleting markers; pre-fader stems (`RENDER_SETTINGS & 8192`: a −5 dB fader and a volume
envelope did not get into the stem); `reamix gain` — four renders of a 16 s range in 1.2 s, plugins
re-enabled as they were after the measurement; `reamix trim` — measurement, trims on two tracks in one edit,
a second run changes nothing, `reamix undo` removes both.

Not verified: the whole scheme on a real song in a new chat; `reamix trim` on a real
multitrack (time and size of rendering all tracks for the whole song, sensibility of the corrections) and on
a bus; `reamix gain` on a track with an instrument (VSTi) and with heavy plugins.
Returning to a stage snapshot — only one track at a time (`rx.restore_track`); there is no command for the whole
snapshot.

## "Groove" stage (2026-10-03)
The second mixing stage: `reamix groove` measures how many milliseconds each track's attacks are
ahead of or behind the grid (mean, spread, by position in the bar, swing; `--anchor` — relative to
another track), Claude asks who should play on the grid and who laid back, suggests
options by genre and moves the whole track: `rx.track_set(track, {offset_ms = …})`.
How it works — [architecture.md](architecture.md), "Groove"; why — [DECISIONS.md](DECISIONS.md).
The stages after it shifted by one number.

Verified live (REAPER 7.81, test project, edits undone):
- `rx.grid`: the bar number from `TimeMap2_timeToBeats` and the bar from `TimeMap_GetMeasureInfo`
  agree; sixteenth-note lines at 174 BPM are 86.21 ms apart;
- a programmed kick reads as +0.0 ±0.0 ms; after `offset_ms = 12` — as +12.0, after
  −7.5 — as −7.5: plus means later, the offset gets into the render, in the track chunk — `PLAYOFFS`;
- the offset is visible in `reamix state` and in the change list, `reamix undo` removes it; a new
  track has the offset disabled (`I_PLAY_OFFSET_FLAG` = 1);
- an offset on a folder does not move its tracks;
- the whole song (8 minutes, 4 tracks) — 11 s, stems are deleted after the measurement.

Not verified: a real multitrack — live drums with bleed (the −15 dB threshold and the hit
window were tuned on synthetic material), bass and guitars, swing in real material; tempo and
time signature changes within a range; an offset on a track with MIDI and an instrument; the whole stage in a new chat.

## Edits from real-song feedback (2026-10-03)
The first real song is mixed; the chat that mixed it named what got in the way. Done: the cases where
the tool silently did the wrong thing (why in this order — [DECISIONS.md](DECISIONS.md)):
- `rx.fx_set` with `fmt`: a target beyond the end of the scale is an error that shows the scale; a number without a unit on
  a millisecond scale is milliseconds; the search lands in the middle of the interval that the plugin
  displays as the target, not on its edge;
- `rx.render` clears solo for the duration of the render and restores it — for all commands that render;
- the change list (`reamix do`, `reamix changes`) names the plugin parameter and the display values
  "old → new": both our own edits and the user's tweaks are visible;
- `reamix reference`: section against section (`--region` / `--range`, `--ref-range`); ranges in
  all commands — in seconds or minutes (`1:04-1:36`);
- masking takes into account bus faders after the stem (folders, and buses fed by sends).

Verified live (REAPER 7.81, test project, edits not saved):
- solo (mode 2) on a track: the mix and the other tracks' stems are not empty, after the render the solo mode
  is the same, no entries in the undo history, the project is not marked as modified;
- target 5000 for ReaComp's Attack — error `is off the scale: … runs from "0.00 ms" to "500 ms"`, target 30 without
  a unit — 30.0 ms; Ratio on Pro-C 2 (CLAP) — 6.00:1 and 8.00:1;
- change list: `fx 1 Pro-C 2: Ratio 6.00:1 → 8.00:1` after `do`; a tweak outside `do`
  — `fx 2 ReaComp: Ratio 3.00 :1 → 5.95 :1, Attack 15.0 ms → 30.0 ms`; a ReaEQ parameter under
  an envelope does not get into the list; snapshot of 8 tracks with parameters — 8 ms.

Not verified: snapshot time with parameters on a large project (hundreds of plugins, instruments
with thousands of parameters — the first 2048 are read); `reference --ref-range` on mp3 (the test uses
WAV); bus handling in masking on a real project (the calculation is covered by a test).

Found live:
- `Main_openProject('noprompt:…')` on the test project showed the modal project settings
  window (`ViewProjectSettings`); the bridge stalled until it was closed. The cause is in the project itself,
  see below about `<NOTES 1 1`.
- An AU's normalized parameter value depends on the sample rate: AUDelay's
  "Lowpass Cutoff Frequency" at 15000 Hz read as 0.62, and after reopening the
  audio device — as 1.25. In native units the value is the same.
- `set_norm` for CLAP with the audio device closed opens and closes it: meters
  on other tracks reset and get into the edit's change list.
- `TrackFX_SetParamNormalized` outside an undo block leaves an "Edit FX
  parameter" entry in the history — like a user's tweak; `reamix undo` refuses after it, and that is correct.
- `TrackFX_FormatParamValueNormalized` on ReaComp writes the unit ("15.0 ms"),
  `TrackFX_GetFormattedParamValue` does not ("15.0").

### Waves and UADx: settings were lost on the next edit or undo
Reproduced and fixed. Waves carries a written parameter into its state only with the
next audio block, while REAPER keeps the audio device closed in the background: the undo block
closed with the old state, no undo point was created, the "after" snapshot was empty,
the change stuck to the next edit. `rx.fx_set` now waits for the state
(the device is opened once per request), the bridge is version 2, and the response now carries
warnings. How it works — [architecture.md](architecture.md), "Plugin parameters".

Verified live (REAPER 7.81, copy of the test project, edits not saved):
- RVox (VST3 and AU), Magma BB Tubes, RDeEsser, Abbey Road Chambers with the audio device
  closed: the edit creates its own undo point and is visible in the change list; undoing
  a neighbouring edit (UADx, fader) does not touch it, its own undo restores the previous value;
- before the fix: after `fx_set` on RVox — "no changes in state", no undo point,
  undoing the next edit returned RVox to the default;
- UADx (Neve 1073, Pultec EQP-1A, Studer A800, dbx 160): the state updates immediately,
  undos are exact; stepped scales — 8 on "3 KCS … 16 KCS" lands on "8 KCS", 100 — on
  "100 CPS", `{fmt = 4}` on dbx 160 — on "4.0:1";
- NLS Channel, VCA group knobs: never get into the state (15 s, playback,
  opening the window, `TrackFX_EndParamEdit`), the render does not change after them — a
  warning is issued, the edit takes 0.6 s.

Not reproduced: the error "the plugin did not accept the value" while the sound did change. A possible
cause: the old search landed on the boundary between two steps, and the plugin rounded the wrong
way; now the search lands in the middle of a step. Which plugin it happened on is unknown.

Found live:
- A project with `<NOTES 1 1` in its header (that is how the test project is saved) shows
  the modal project settings window on load — the bridge stalls until it is closed. A copy with `<NOTES 0 2`
  opens without the window. The first launch of the day did not show the window — why is not known.
- `Audio_Quit` closes the device immediately, but after an edit with an undo block REAPER itself
  opens it again and closes it after a few seconds of idle.
- Writing a parameter outside an undo block leaves "Edit FX parameter" after a second or two; inside
  a reamix block there is no such entry.

Left from the feedback:
1. Envelopes for the master, send level and track width (`rx.envelope` only knows volume,
   pan and mute); track width depends on the pan mode — verify live.
2. A "before and after" comparison for the user: named pairs of states with loudness
   matching (`reamix ab` only toggles the last edit).
3. Ready-made measurements instead of one-off scripts: hit tail and attack, drum pitch, losses
   in mono, note transcription.
4. "Ears": what a plugin did to the sound — comparing the render before and after it (spectrum, peaks,
   distortion, "pumping"), a spectrogram as an image; an external model that accepts audio —
   only after a trial on a case the user rejected by ear.

## Project from a multitrack (2026-10-02)
`reamix multitrack` and the "New song from a multitrack" section in the `reamix` skill — the main way to
start a song: [features/multitrack.md](features/multitrack.md). Working from a song folder with
the project in `reaper/` (`cli.track_dir`, `reamix init`).

Verified live on a trial folder (synthetic files, the `.als` of a real project):
inspection, tempo, time signature, regions and groups from `.als`, layout, building with REAPER closed —
the command launched it with the project itself and saved it; folders and 10 regions in place, commands
from the song folder find the project in `reaper/`.

Not verified: a real track export from Ableton (file names and how they match `.als`),
opening into an empty tab of an already running REAPER specifically for a multitrack (the same code that
passed in the `.als` import).

## Import from Ableton (2026-10-01)
`reamix import-als` and the `ableton-to-reaper` skill — [features/ableton-import.md](features/ableton-import.md).

Verified live (REAPER 7.81, copy of a project with 9 tracks, 10 plugins, 33 tempo changes):
- full pass: workbench in an empty tab → chains → `.rpp` → open and save, 3 s;
- VST3 state (via `vst_chunk`) and AU state (by replacing the plist in the track chunk): parameters of Pro-Q 4,
  Hammer Mk2, UADx 175-B, UADx API 2500, MHB Green matched `.als` after the transfer;
- master chain (`<MASTERFXLIST`), a plugin parameter envelope with a curve and a jump,
  a bypassed plugin, folders, colors, pan law, relative paths `../Samples`, `.mp4`;
- tempo map: discrepancy between the calculation and REAPER 0.000 ms on all checked beats.

Verified live on a large project (68 tracks, 411 items, 106 plugins, 44 tempo
changes), full pass in 34 s:
- the project opened in REAPER with the same contents as in the report: 18 folders, 7 receives (including
  a sidechain to channels 3/4 — four tracks with 4 channels each), 18 mixer envelopes, 11 plugin
  parameter envelopes, 45 tempo points, all files opened, no tempo discrepancy;
- 8 items with stretch markers and 39 MIDI items (866 notes, 3294 controller messages)
  loaded;
- 67 plugins got their settings; the ARA probe (`probe_ara`) filtered out Vovious and let through
  the false candidates (Waves, MiniMeters); there were no modal windows.

Not verified live:
1. Taking over the tab of an interrupted import, master envelopes (`<MASTERVOLENV2`), a receive with
   a send envelope: the checked projects had none.
2. Sound: there was no comparison with Ableton's render; how stretch markers and warp landed by ear is
   for the owner to judge.

Found live:
- The "New project tab" action (40859) shows the modal project settings window even with
  `newprojdo = 0`; the bridge stalls on it. That is why the user opens the empty tab.
- A plugin created and removed within one Lua call can crash REAPER: Hammer Mk2
  called a deferred handler after the instance was removed. `rx.fx_defaults` did this
  (`reamix fx`) — and it was exactly there that REAPER crashed; in the import, instances live until the end.
  Since 2026-12-03 the temporary track is removed by the next request (DECISIONS.md). Verified live
  (REAPER 7.84, Hammer Mk2, unsaved project): 20 runs of `reamix fx` with the defaults cache
  cleared — no crash, the track count and the top of the undo history unchanged, 26 s for all of them;
  a forgotten temporary track was removed by the bridge at the start of a request after 3 s.
- REAPER does not insert a second ARA plugin on a track and shows a modal window
  (`ARAWarnCannotInsertFx`). An ARA plugin's state via `vst_chunk` is not applied.
- REAPER may remember a plugin whose file is gone (Melodyne.vst3): such plugin-list
  entries must be checked against the disk.
- A project opened from an `.rpp` written as text is considered modified by REAPER — that is why
  the import saves it right away.

## Plugin (2026-12-03, 0.2.0)
Done: `.claude-plugin/plugin.json` + `marketplace.json` (`source: "./"`), `commands/setup.md` and
`commands/doctor.md`; the runtime home `~/.reamix` (`bridge/` copy with a manifest, `.ipc/`, `venv/`) and
`runtime.sync()` before every request; bridge version 4 (`--@reload`, `rx.import()`, `file` in
`alive.json`); `reamix setup` with the move-over from a `git clone` install (startup line, skill and
command links, handing over a running bridge); `uninstall --purge`; `doctor` with a header for bug
reports; `reamix --version`; `bin/reamix` finds uv outside PATH and explains its absence (exit 127).
`install.sh` and `INSTALL.md` are gone.

Verified: tests (fake REAPER: `--@reload`, `rx.import()`, handover from an old bridge's `.ipc`, purge
stops the bridge first; setup idempotent, foreign lines and links kept, old install moved over in
plugin and checkout modes; sync copies only what changed and restarts only for a new bridge;
the launcher without uv, with uv only in `~/.local/bin`, in a plugin folder and in a checkout);
`claude plugin validate .` passes (warnings: CLAUDE.md at the root is not plugin context — it is
the repository's; no icon); `doctor` and `--version` on the owner's machine in checkout mode, and in
plugin mode from a copy under a `plugins/cache/` path (shared venv created, plugin folder untouched).

Not verified yet:
- `reamix setup` on the owner's machine (old install: startup line → repository, skill links,
  `/opt/homebrew/bin/reamix`) — the move-over and the handover to a running bridge without
  restarting REAPER were only tested against the fake REAPER;
- `--@reload`, `rx.import()` and `reaper.file_exists` in the startup line in a live REAPER;
- installing the plugin from the marketplace (local folder, then GitHub) and an update to a new version;
- whether `${CLAUDE_PLUGIN_ROOT}` is substituted in command files (setup.md does not rely on it);
- a clean macOS user without Homebrew, uv and git.

## Plugin packaging, live (2026-12-03, REAPER 7.84)
Migration of the owner's checkout install with REAPER closed: `bin/reamix setup` replaced the old
`__startup.lua` line (legacy Russian comment included) with the guarded `~/.reamix/bridge` line and
kept the checkout's skill and command links. After a cold REAPER start the new line launched bridge 4;
`doctor` all ok, `reload` (`--@reload`), `rx.import()`, `fx` on Hammer Mk2 with defaults and temp
track cleanup work. Not verified live: handing over from a running old bridge without restarting
REAPER (REAPER was closed), install from the GitHub marketplace, a clean Mac.

## Safety (2026-12-03, bridge 5)
Done (why — [DECISIONS.md](DECISIONS.md), how — [architecture.md](architecture.md)):
- requests run in a whitelisted environment: no `io`, `os.execute`, `debug`, `require`, `dofile`/`loadfile`;
  `load` text-only into the same environment; `reaper.*` without `ExecProcess`, `CF_ShellExecute`,
  `BR_Win32_ShellExecute`, `AddRemoveReaScript` and names with "Exec"/"Shell"; fresh copies per request.
  Not a sandbox — the REAPER API still writes files and runs actions; said so in the bridge and the docs;
- `reamix eval` help: "run Lua without an undo block", not "for reading";
- `allowed-tools` in the reamix skill for the read-only commands (`cli.READ_ONLY`); `reamix permissions`
  prints the rules, `--apply` merges them into `~/.claude/settings.json` (backup once, invalid JSON refused);
  `/reamix:setup` explains the permissions, asks, and applies only on yes;
- commands that render remove their render folders and partial reports when they fail
  (`cli.rendering`), except on `BridgeBusy` or an interrupt; pruning no longer trips on a missing
  `renders/` or a `.DS_Store` in it;
- `reamix clean [--dry-run]` removes `renders/`, `analysis/`, `groove/`, `reference/` from the song's
  `.reamix`; `doctor` shows the size of that folder in a song folder and suggests `clean` above 1 GB;
- setup no longer asks an old install's bridge of version 5 to run a file (it can't): restart REAPER.

Verified: tests — a request cannot reach `os.execute`, `io`, `require`, `debug`, `dofile`/`loadfile`,
`ExecProcess` and the other removed functions directly, through `_G`/`_ENV`, `load` (also with its own
environment or bytecode), metatables (`_G`, `reaper`, `rx`, strings, error objects) or `rx.import()`;
globals and replaced library functions don't leak to the next request; `rx.import()`, `--@reload` and the
old-bridge handover still work. `claude plugin validate .` passes (same two warnings as before).
Live (REAPER 7.84, empty unsaved project, no SWS): `doctor` restarted the bridge to version 5 by itself;
`eval` gets `nil` for `os.execute`, `io`, `reaper.ExecProcess`, `reaper.AddRemoveReaScript`, `require`,
`debug`; the test's whole escape probe returns nothing; `reaper` in a request has 740 of REAPER's 742
functions; `rx.import()` returns its table; `state` works; the project's `rev` did not move.

Not verified:
- that `allowed-tools` in the skill really spares the prompts in a live Claude Code session, and whether a
  running session picks up `reamix permissions --apply` or only new sessions do;
- `reamix permissions --apply` on a real `~/.claude/settings.json` (only on test files) and the
  permissions step of `/reamix:setup` in a real setup conversation;
- removal of render folders after a failure with a live REAPER (only the fake and unit tests);
  `reamix clean` and the size line of `doctor` on a real song folder;
- SWS functions: SWS is not installed here, `CF_ShellExecute` / `BR_Win32_ShellExecute` were checked
  only against the fake.

## Public docs and repo hygiene (2026-12-03)
Done: `README.md` rewritten in English for the plugin install (requirements, install from the app and
the CLI, `/reamix:setup`, first song, stages, existing project, Ableton import, commands, where things
live, privacy, permissions and safety, limitations, updating, uninstalling, moving from `git clone`,
troubleshooting by `doctor`'s FAIL lines, development); a demo placeholder (`docs/demo.gif`, not made yet).
`CHANGELOG.md` (0.2.0, 0.1.0). `.github/ISSUE_TEMPLATE/bug_report.md` (asks for `/reamix:doctor`, no audio)
and `config.yml`; `.github/workflows/test.yml`: `uv run pytest -q` on `macos-latest` for every push and
pull request. `astral-sh/setup-uv` has no floating major tag since v8, so the workflow pins v10.4.2 by
commit.

Verified: the suite needs nothing from the owner's machine — a fresh copy (new git repo, no `.venv`),
an empty `HOME` and a PATH without Homebrew (no ffmpeg, no `reamix` link): 175 passed, 1 skipped
(`reference` needs ffmpeg). `claude plugin validate .` passes; the README install line cleared its
advice (warnings left: CLAUDE.md at the root, no icon).

Not verified: the workflow on GitHub (not pushed yet); the README's install steps against the live
marketplace and the desktop app's menus.

## Undo and redo after an end-to-end run (2026-12-03, bridge 6, REAPER 7.84)
Fixed from a live end-to-end run on a test song:
- Scratch actions (`trim`, `gain`, `fx` defaults, `ride --vs-mix`) used to close an undo block and undo
  it: that cleared the user's redo and left "reamix: scratch" there, and Cmd+Shift+Z replayed the
  scratch state — after `reamix trim Pad --dry-run` it bypassed every plugin on the measured tracks.
  Now `rx.scratch` closes its block with flags 0 and puts back what it changed (`set`); a point it
  cannot avoid is dropped by `rx.drop_last` (DECISIONS.md). `trim` bypasses chains with `I_FXEN`.
- A failed `reamix do` was rolled back with an undo, and redo re-applied half of the failed edit. The
  rollback now drops the point the same way.
- A project built from a multitrack had no sample rate: REAPER saved `SAMPLERATE 44100 0 0`, `state` showed
  44100 Hz for 48 kHz stems and every analysis render was resampled to 44.1 kHz. The project now forces the
  stems' rate; renders use the forced rate or the rate most of the project's files have.
- `undo` and `ab` with an empty history say "nothing to undo"; `changes` after `undo` compares with the state
  after the undo (it is snapshotted), not with the undone edit; numbers never print as "-0" (reference band
  balance, phase low end, gain deltas); peaks carry a sign in `trim` and `gain` as in `analyze`; stereo
  correlation between −0.2 and 0 reads "nearly uncorrelated, very wide", only below −0.2 "out of phase";
  `gain` deletes its renders once measured; the song template says where `.reamix/` is.
- The bridge wrote `alive.json` by removing it and renaming the new one in: a CLI reading in between
  said "bridge is not running". The rename alone replaces it.

Verified live (test song, all edits undone, the project reopened from disk at the end):
- `reamix do 'rx.fx_add("Pad","VST:ReaEQ (Cockos)")'`, then `reamix trim Pad --dry-run`: undo/redo
  before `{u: "reamix: add eq", r: false}`, after — the same. With a user's undone edit in redo
  (`r: "reamix: user-like edit"`) it is still there after `trim --dry-run` and after `gain` (one and two
  active plugins), and redo brings back that edit with ReaEQ on. `trim` with a +12 dB plugin after ReaEQ:
  input −17.9 as without it; `gain`: input −17.9, ReaEQ +0.0, Volume Adjustment +12.0; the renders folder
  is empty afterwards.
- A failed `reamix do` (fader −6 dB, then a missing plugin): "(edit rolled back)", redo holds
  "reamix: scratch", and redoing it changes only `P_EXT:reamix_mark` on the master; the fader stays at 0 dB.
- `rx.fx_defaults` then `rx.temp_cleanup()`: the temporary track is gone, redo holds "reamix: scratch",
  redoing it does not bring the track back (9 tracks). The user's redo is lost here: adding a plugin
  always makes a point.
- The mix without a track (`ride --vs-mix`'s render): mute put back, history untouched, rendered at 48 kHz.
- A copy of the song rebuilt with `reamix multitrack --build`: `SAMPLERATE 48000 1 0`, kept by REAPER's save,
  `PROJECT_SRATE_USE` 1, `state` 48000 Hz, `analyze` renders at 48 kHz; no dialog on load with the
  audio device closed. The original test song still has `SAMPLERATE 44100 0 0` (built before the fix).
- `reamix undo` and `reamix ab` on a freshly opened project: "nothing to undo: the undo history is empty".
- `reamix do` (ReaEQ on Kick), `reamix undo`, `reamix changes`: "no changes since …".

Found live (REAPER 7.84):
- An undo block makes a point when what it compares differs from the last point. With flags −1 it compares
  everything: a mute toggled and put back makes no point (unless something else already differs from the
  last point: the first try on the test song made one). With flags 0 it compares only what notified the
  undo system: `SetMediaTrackInfo_Value` (mute, `I_FXEN`), track names and `P_EXT`, render settings,
  selection and the render itself notify nothing — no point even when a change is left in place, and the
  project's change counter does not move.
- `TrackFX_SetEnabled`, `TrackFX_AddByName`, `TrackFX_SetParam` (`:bypass`), `SetTrackStateChunk`,
  `InsertTrackAtIndex` and `DeleteTrack` notify: inside a flags-0 block they make a point, often even when
  put back. A plugin bypassed and enabled again made a point with flags 0, with flags −1 when a render
  ran in between (the track chunks before and after were identical) and in one of two tries without one;
  `gain` in the run made none. Restoring is no guarantee against a point.
- Outside any block `TrackFX_SetEnabled` makes "FX bypass toggle: Track N …" and `TrackFX_AddByName` makes
  "Add FX: Track N …" at once; `InsertTrackAtIndex`, `DeleteTrack` and `SetTrackStateChunk` make none.
- `Undo_OnStateChange2` and `Undo_OnStateChangeEx2(…, -1, -1)` make no point when nothing changed: a no-op
  point cannot be made to clear redo. A change to a `P_EXT` key on the master inside a −1 block does make one,
  and undoing it removes the key.
- Render with `RENDER_SRATE` 0: the project rate only with `PROJECT_SRATE_USE` 1; without it 44.1 kHz with
  the audio device closed, even with `PROJECT_SRATE` 48000.
- A plugin block without state through `SetTrackStateChunk` instantiates the plugin, but not as
  `TrackFX_AddByName` does: ReaEQ came up with 3 parameters (no bands) instead of 19.
- `GetProjectStateChangeCount` does not move on `SetMediaTrackInfo_Value` from `reamix eval`, so
  `reamix changes` reports no change after it (a change by hand in REAPER does move it).

Not verified: the point-dropping path of `rx.scratch` live (`gain` with two plugins made no point in the run;
`rx.drop_last` itself was checked through the failed `do` and the defaults cleanup); a forced 48 kHz
project while the audio interface is locked to another rate.

## Uninstall and snapshot pruning (2026-12-03)
Done (why — [DECISIONS.md](DECISIONS.md), how — [architecture.md](architecture.md)):
- `/reamix:uninstall` (`commands/uninstall.md`): explains what goes and what stays, asks about the
  permission rules (only when there are some) and the user data, one question at a time, runs
  `uninstall --purge`, `permissions --remove` then `--purge`, `--all` or `--all --keep-permissions`,
  tells how to remove a song's `.reamix`, and sends the user to remove the plugin last;
- `reamix uninstall --all [--keep-permissions]`: `--purge` plus the user data, the rules and `~/.reamix`
  itself (files reamix did not make stay and are named); plain `uninstall` and `--purge` say when the
  rules stay;
- `reamix permissions --remove`: exactly reamix's rules out of `permissions.allow`, the rest of the file as
  it was, nothing written when there is nothing to remove, invalid JSON refused;
- `reamix clean --snapshots [--keep N]` and `clean --all` (`store.prune`, default 20 edits); `.lock` around
  storing and pruning; snapshot numbers go on from the last one, not from the count;
- `doctor` in a song folder: the size of `.reamix` split into renders and caches and snapshots; above
  1 GB, the `clean` that frees the most.

Verified: tests — pruning keeps named snapshots, the newest edits with the state each was compared
with, the latest state and unreadable files, and removes only chunks nothing refers to; `clean` output
and dry runs; against the fake REAPER, after pruning `changes`, `undo`, the next edit's change list and
`rx.restore_track` from the stage snapshot work; `uninstall --all` stops a running bridge before its
files go and leaves no `~/.reamix`, startup line, links or rules, while other scripts' lines, links and
settings stay; `permissions --remove` keeps a hand-written `Bash(reamix:*)`, key order and indentation.
Live (REAPER 7.84, the end-to-end test song, 9 tracks and the master): 10 `reamix do` edits (volume, pan,
width, ReaEQ added and a band moved, ReaComp added and its threshold set) added 12 snapshot files
(69,846 B) and 15 chunk files (11,527 B) — 8.1 KB per edit; the 10 `reamix undo` after them 6.2 KB each;
the project came back chunk for chunk. `doctor`: 721 KB, snapshots 713 KB. `clean --snapshots` removed
92 of 115 snapshots and 19 track states (556 KB) and kept 23; after it `changes`, a `do`, `undo` and
`rx.restore_track` of a track from the named snapshot (undone) worked, numbering went on from 115. The
song's `.reamix` was put back from a copy afterwards.

Not verified: `/reamix:uninstall` in a real conversation, and `uninstall --all` and `permissions --remove`
on a real `~/.reamix` and `~/.claude/settings.json` (tests only: the owner's machine was not touched);
whether Claude Code takes an exact rule such as `Bash(reamix uninstall --purge)` in a command's
`allowed-tools`; bytes per edit on a large song and with sampler states; the doctor hint above 1 GB on a
real song.

## Windows (2026-12-03, 0.3.0, bridge 7)
Done (why — [DECISIONS.md](DECISIONS.md), how — [architecture.md](architecture.md), "macOS and Windows"):
- `compat.py`: the lock (`flock` / `msvcrt`), `replace` and `discard` that wait out a held file, UTF-8
  streams, `absolute()` keeping drive letters, `native_path()` for path arguments in Git Bash form
  (`/c/…`, `/tmp/…`; applied in argparse, `type=`), `shortcut()`, junctions (`is_junction`, `read_link`,
  `link_dir`, `remove_link`), `writable()`, `rmtree()`, `reaper_running()` (True / False / None),
  `reaper_exe()`, `detach()`, `remove_after_exit()`;
- UTF-8 everywhere: `tests/test_encoding.py`, `EncodingWarning` as an error, `PYTHONWARNDEFAULTENCODING=1`
  in CI; `.gitattributes` (LF for text, CRLF for `.bat`/`.cmd`, binary for audio, `.als`, images);
- `paths.py`: `%APPDATA%\REAPER` (`REAPER_RESOURCE_PATH` still wins), `BIN_DIRS` `~/.local/bin`, `~/bin`,
  `UV_DIRS` per system;
- `bin/reamix` in Git Bash: `uv.exe` in `~/.local/bin`, `~/.cargo/bin`, `~/scoop/shims`, WinGet `Links`;
  winget/PowerShell hint; home from `USERPROFILE`; `cygpath -w`; `MSYS2_ARG_CONV_EXCL='*'`,
  `MSYS_NO_PATHCONV=1`, `PYTHONUTF8=1`;
- IPC and bridge 7: requests UTF-8 with `\n`, `\r\n` headers read; response and heartbeat written
  remove + rename, a failed write retried next tick under `pcall` (a waiting response is dropped when a
  new request comes; a displaced instance tries its reload response once more); heartbeat reread up to
  0.3 s; a request Windows won't delete is not run twice (`reamix/request` ExtState); `GetOS()`,
  `join()`, `rx.same_path`, `path_exists` through `EnumerateSubdirectories`, absolute recording paths
  `C:\` `C:/` `\` `\\server`, trim ident with `\`;
- setup, uninstall, doctor: junctions and the marked command script; the `__startup.lua` line with
  doubled backslashes recognised; doctor shows the Windows version and reads REAPER's version from
  `reaper.exe` through PowerShell; uninstall goes on past a file it cannot remove (exit 1; the `rm -rf`
  for it on Windows and for runtime files, as running reamix again would rebuild the venv), `--all` also
  takes `Thumbs.db` and `desktop.ini`, the venv it runs from is removed after the command
  (`remove_after_exit`) and the manual `rm -rf` is printed; `/reamix:uninstall` checks and runs it;
  `/reamix:setup` installs uv with winget or PowerShell;
- multitrack: `reaper.exe <rpp>` detached, or `os.startfile`; Ctrl+S in the hint; relative paths with `/`
  on both systems (`compat.relative`: scan, layout, media in the `.rpp`, `clean`/`doctor` listings; a
  layout line written with `\` finds its file);
- plugin catalog: Windows folders, `reaper.ini` plugin paths, `.dll` built in only from Cockos, every file
  in REAPER's VST list counts as seen; Ableton import: AU → VST3 always on Windows, ARA in Windows VST3
  layouts, samples of a project from the other system found by the relative path;
- CI: `macos-latest` and `windows-latest` (Git Bash).

Verified: tests on macOS — 312 passed, 2 skipped (a real junction, the launcher and the command script
under a real Git Bash); the Windows branches run on macOS with `compat.WINDOWS` switched on and the bridge
against the fake REAPER with `GetOS()` "Win64". The same suite runs on `windows-latest` in CI (its first
run found relative paths written with `\` and host-dependent tests; fixed). Nothing has run on a real
Windows machine with REAPER and Claude Code.

Needs live verification on Windows (REAPER 7, Claude Code with Git for Windows):

Launcher and Git Bash
- [ ] `OSTYPE` is `msys`/`cygwin` in Claude Code's Git Bash; `cygpath` is there
- [ ] `[ -x ]` finds `uv.exe` in each install location: winget (`WinGet\Links`), the PowerShell installer
  (`~/.local/bin`), Scoop, Cargo
- [ ] `MSYS2_ARG_CONV_EXCL='*'` keeps arguments that start with `/` as they are (Lua code for
  `reamix do` and `reamix eval`)
- [ ] verify Git Bash paths (`~`, `$PWD`, `/tmp`) work as arguments: `reamix import-als ~/…/song.als`,
  `multitrack "$PWD"`, `reference /c/…`, `--out ~/…`, `reamix do label @/tmp/edit.lua`
  (`compat.native_path`: `/c/…` → `C:\…`, other mounts through `cygpath -w`)
- [ ] uv accepts `--project C:\…` and the venv in `%USERPROFILE%\.reamix`, also when `HOME` is not the
  user profile
- [ ] `~/.local/bin` or `~/bin` is on PATH inside Claude Code; the extensionless command script runs
- [ ] `/reamix:setup` end to end: uv check and install with winget and with PowerShell

IPC
- [ ] two reamix processes take turns on the lock
- [ ] the 1 s replace retries and the 0.3 s heartbeat wait are enough (with an antivirus scanning)
- [ ] `→` and `−` reach Claude Code intact; non-ASCII code through `reamix eval -`
- [ ] a user name with non-ASCII letters in paths (REAPER Lua `io.open`, `dofile`)

Bridge
- [ ] the exact `reaper.GetOS()` text, ARM Windows included
- [ ] `os.rename` fails over an existing file and remove + rename works; a held file is retried next tick
- [ ] `EnumerateSubdirectories(path, -1)` re-reads the folder; `io.open` fails on a folder; `os.remove`
  on a folder
- [ ] the JS ident with `/` or `\`; adding `JS:utility/volume` (`reamix trim`)
- [ ] `EnumProjects` path form against the CLI folder: separators, drive-letter case, mapped and `subst`
  drives (the project guard)
- [ ] render with `\` paths and the returned file list (`reamix analyze`)
- [ ] `%.17g` keeps a decimal point under a comma-decimal locale
- [ ] the script path when the bridge starts from `__startup.lua`

Setup, uninstall, doctor
- [ ] junction creation in a checkout, also when the target is missing
- [ ] the detached venv removal survives the end of the command inside Claude Code; `/reamix:uninstall`
  end to end (the check after it, the printed `rm -rf`, a file REAPER holds → `could not remove`)
- [ ] `tasklist` output on a non-English system; `reaper.exe` found through the registry and Program
  Files; its `ProductVersion`
- [ ] `reaper.exe <rpp>` opens the project (`reamix multitrack --build` with REAPER closed)
- [ ] REAPER finds the media at relative paths written with `/` (`../Song KICK.wav`; multitrack and
  import-als), and saving keeps them working
- [ ] default and portable REAPER resource folders
- [ ] `doctor` hides the user name in every path; the encoding of REAPER's ini files

Plugins and Ableton import
- [ ] `reaper.ini` key names (`vstpath64` by default? the CLAP path key)
- [ ] `reaper-vstplugins64.ini` lists built-ins as `reaeq.dll=…,ReaEQ (Cockos)`; its `_` replacement in
  file names; non-plugin DLLs listed there
- [ ] formats of `reaper-recentfx.ini`, `reaper-jsfx.ini`, `reaper-clap-win64.ini`
- [ ] the ARA marker in Windows VST3 files
- [ ] which slash Ableton writes in `RelativePath` on Windows
- [ ] FabFilter and JUCE settings conversion with the Windows VST3 builds
- [ ] track colour (`PEAKCOL`) matches Ableton's
- [ ] a full `reamix import-als` pass: the workbench tab, chains, opening and saving the project
  (`rx.same_path` in `import.settle`)

## Selection guides and REAPER controls (2026-12-05)

1. Research data (local only, `research/` is in `.git/info/exclude`): 100 SOS Inside Track articles and
   137 SOS Mix Rescue articles mined into ~7300 records (which processor on what, why, settings; problem →
   fix), Pestana & Reiss's tested mixing rules, SAFE and MixParams statistics. Evidence per family in
   `research/guides-data/<family>.md`; the guides cite counts of articles from it.
2. Nine guides in `skills/reamix/choosing/` (compressor, eq, dynamic-eq, saturation, reverb, delay,
   limiter, transient, width), checked against each other and SKILL.md (one owner per overlapping topic).
   SKILL.md "Choosing a plugin" step 3 names them. A test keeps each under 175 lines, linked from SKILL.md,
   naming only real commands and rx functions. Not yet measured: whether the guides change Claude's
   choices — the next step is a scenario set (Mix Rescue problems as test cases).
3. REAPER controls above Claude's prompt (`controls/hooks/controls.tsx`, a Claude Code hooks module):
   play, stop, undo (`reamix undo --any`), redo (`reamix redo`), A/B, and a status line. Shown only while
   the bridge's heartbeat is fresh; the heartbeat now carries playback, the undo and redo labels and the
   "before" edit, and is written at once when playback or the project changes. The plugin loads the
   module through `hooks/hooks.json`; a checkout's `reamix setup` links `controls/` into
   `~/.claude/skills/reamix-controls` (Claude Code loads a plugin folder from there). Validated and
   tested with `claude plugin validate` / `claude plugin test controls` (5 tests); every command the
   buttons run checked live on REAPER 7.84. Not seen on screen yet: the band itself in the desktop app.
4. Found live: after an undo, the next request cleared REAPER's redo. `do` leaves a scratch point with
   a temporary track (rx.fx_defaults for the change list) under the edit; undoing the edit restores that
   state, the temporary track comes back, and temp_cleanup dropped it with rx.drop_last, which clears redo.
   Now temp_cleanup deletes the track directly while redo holds something, undo and redo step over
   scratch points, and temporary tracks are left out of the skeleton and snapshots.

## Automatic mix and evaluations (2026-12-05, 0.4.0)
1. Evaluations on Sound On Sound's articles, in `research/eval/` (local, like all of `research/`; DECISIONS
   2026-12-05). `eval.py`: 137 Mix Rescue articles → 2889 complaints in a listener's words; Claude answers
   bare (A) and with the skill (B); scored by problem kind and processor family, the first move the main
   number; articles split dev/test (`--split`). `firstpass.py`: 100 Inside Track articles, Claude's
   first-pass chain per track against the engineer's. The model is called through the CLI the desktop app
   installs, outside the repository and without auto-memory (inside it Claude sees the project's memory).
2. Results (Sonnet 5.5, test half): the skill before today did not change answers (first move 0.55 vs bare
   0.53). "From a complaint to a fix", written from the dev half: 0.58, moves matching 38 → 46 %, moves per
   complaint 2.0 → 1.4 (engineer 1.1). After the rewrite into the automatic mix: 0.57, no loss.
   First pass: bare Claude matches engineers at 0.53, engineers match each other at 0.43 — no headroom, so
   no first-pass section was written.
3. The stages are gone for the user: questions (five to ten) → automatic mix to the premaster with no
   questions or confirmations → listening rounds. It starts only on the user's word ("mix it", any
   language) or `/reamix:mix`. `/reamix:setup` ends with a short guide.
4. `reamix permissions --song` (edits and song docs allowed in the song folder's `.claude/settings.local.json`,
   the git root's if it is in a repository) and `reamix reference --add` — covered by tests, not run live.

## Not verified
1. Installing from scratch on someone else's machine as a plugin (see "Plugin" above); the old
   `git clone` install was verified on three testers' Macs.
2. Large project: snapshot time (chunks with samplers — tens of megabytes), render time and size,
   usefulness of the analysis summary on a real mix.
3. Masking and warning thresholds were tuned on synthetic material — refine them on real songs.
4. Intel Macs and REAPER under Rosetta: the plugin lists are named differently there; the most recent one is used.
5. The automatic mix on a real song, end to end: that it reaches the premaster in one turn without losing
   its way, how the result sounds, how the final report and the listening rounds go.
6. That a one-line `reamix do` runs without a prompt under `reamix permissions --song` (a heredoc, `&&` or a
   pipe may still prompt: the skill forbids them in the automatic mix), and that the rules take effect in
   the running session.
7. What the desktop app gives Claude for an audio file dropped into the chat: a path `reamix reference --add`
   can copy, or nothing usable (then the skill asks for `references/` or a pasted path).

## Found live
- Built-in track envelopes (volume, pan, mute) always exist but are disabled.
  `GetTrackEnvelopeByChunkName` returns them even when disabled, so "create" means
  enable and show via `GetSetEnvelopeInfo_String` (`ACTIVE`, `VISIBLE`).
- When a volume or pan envelope is enabled, REAPER moves the fader value into the
  envelope and resets the fader; from then on the fader is a trim on top of the envelope. Vocal riding
  has to account for this: `rx.env_write` points are absolute.
- In Pro-Q 4 the parameters of all 24 bands are named the same way ("Band 1 Gain" … "Band 24 Gain"):
  search by exact name, otherwise the reference is ambiguous.

- While REAPER is inactive, it keeps media offline (`offlineinact=1`): a render without
  "Set all media online" (40101) comes out empty.
- `GetProjectPath` and rendering create the project's recording folder. If the default recording path
  is left over from another system (e.g. a Windows path), a folder with
  that name appears in the project folder; `rx.render` removes it if it is empty and did not exist before the render.
- The `RENDER_SETTINGS` value for stems of selected tracks is 3, not 2.
- CLAP plugins accept parameter values only in the audio thread: the display value right after
  the write is stale, and with the audio device closed the write is lost. `rx.fx_set` checks this.
- A scratch action through the API (`TrackFX_AddByName` etc.) leaves an entry in the undo
  history even if its result is deleted immediately — hence `rx.scratch` (what does and does not make an
  undo point: "Undo and redo after an end-to-end run" above).
- Changing render settings bumps the `rev` counter, so the analysis cache relies on
  track state hashes, not on `rev`.

## Next
Release 0.4.0 (the repository is public and its history rewritten; `master` and the tag `v0.4.0` are not
pushed yet):
1. The owner's live run of the automatic mix on a real song ("Not verified" 5–7), fixes from it.
2. `git push --atomic origin master v0.4.0` (the marketplace installs the tag); the CI run on macOS,
   Windows and the release check; a GitHub Release on the tag.
3. A clean Mac: install from the GitHub marketplace (app and CLI), `/reamix:setup` without Homebrew and
   uv, the short guide at its end, an update from 0.3.0 (source `./`) to the tagged 0.4.0 with auto-update on.
4. Windows: the owner's live check by the list in "Windows" above (released as beta until then).
5. A demo for the README.

Plugin cards ([features/plugin-cards.md](features/plugin-cards.md), DECISIONS 2026-12-04):
1. Stock REAPER plugins: 28 cards in `cards/`, names checked against the live lists (REAPER 7.84,
   `tests/data/live_params.json`). Universal Audio UADx: 72 effect cards (every UADx effect in UAD Spark;
   instruments left out), written from UA's manuals (help.uaudio.com, read through its public API, not
   kept) and checked against the live plugins. Open in them: a few scales whose direction the manuals do
   not give (Avalon attack/release, Manley attack, A-Type knee), Hemisphere's controls with Source Mic
   NONE, hardware names some cards infer (Showtime '64, Paradise 2 amps, Hemisphere models).
   Waves: 79 cards (every Waves effect installed here but B360; WaveShell 17.1), written from Waves'
   manuals (waves.com's manuals sitemap, PDFs on assets.wavescdn.com; not kept); REDD.17 and REDD.37.51
   have no published manual and are written from knowledge. Mono and Stereo versions share a card (same
   parameters, checked). Open in them: which L/R controls follow each other through the host when the
   window links them (cards say to set both), EV2's Bypass naming, Reel ADT In Source numbers, external
   sidechains that are switched in the window only.
   FabFilter: 23 cards, every FabFilter plugin installed here (all of FabFilter's current line plus the
   older Pro-Q 2/3, Pro-C 2, Pro-L, Pro-R, Saturn, Timeless 2, Volcano 2, Twin 2): 20 effects and the synths
   One, Twin 2, Twin 3 — the first instrument cards (role `synth`, type `subtractive`). Written from
   FabFilter's manuals (fabfilter.com help and PDFs; not kept), names checked against the live plugins
   (VST3; Micro VST), and every starting point applied with `rx.fx_set` to a fresh instance and read back.
   Latency measured per mode (48 kHz): Pro-Q Natural Phase 320 samples, Linear Phase 3072–66560 by
   resolution; Pro-L 2 3115 fresh; Pro-MB 960 (Linear Phase 4032); Pro-DS 720; lookahead in Pro-C 2/3 and
   Pro-G 960/≤960/480. Open in them: Pro-Q 2's two auto-gain switches (Auto Gain "On (Deprecated)" and
   Ex Auto Gain), Volcano's Routing numbers, which split Saturn's Band N Crossover Frequency moves,
   Timeless 3's default modulation (XY 1 ducking, XY 2 wobble), Pro-G's Ex Style ducking switch.
   Other third-party plugins (2026-12-04): a card for every installed one (stock JSFX, Cockos and Apple AU
   left out by the owner's choice): Soundtoys, Kush Audio, oeksound, Sly-Fi, Styx Audio, Newfangled,
   Tone Projects, Sage Audio, Cyberdrive (JMGSound VST3 and UnitedPlugins AU: one card, alias), XLN DB-30,
   Serum 2 FX, Waves B360 (one card, its layouts as aliases) and the instruments (UADx, Waves, Serum 2,
   Kontakt 8, Analog Lab V, Addictive Drums 2, Pendulate, Splice). Kontakt and Analog Lab expose automation
   slots rather than the sound's own controls: their cards are mostly about use and traps.
   Crash found while reading them: the AU Cyberdrive (UnitedPlugins, MeldaProduction engine) crashed
   REAPER 7.84 about 2 s after its temporary instance was removed (its timer ran a pending bank load on
   the freed instance). `reamix fx` removes the defaults instance after 1 s (`TEMP_TRACK_DELAY`), so it may
   hit this too, as Hammer Mk2 did with a same-call delete; the VST3 Cyberdrive did not crash.
   Sly-Fi plugins and Kush Audio's VST3s format only the value they hold (asked for another value's text they return the current
   one), so `rx.fx_set` by displayed value cannot search their scales: they are set by normalized value and
   read back (their cards give the mapping where it is known). Kush's AU "Electra" is Electra DSP's AU
   build: two cards, their parameter names differ, and the AU formats any value. Sly-Fi, Styx Audio, Sage Audio and Splice publish no
   manuals: those cards rest on product pages and knowledge.
   Found by applying the cards' starting points live: Cyberdrive (VST3) takes values only by normalized
   number and only while audio runs (by text or display value `rx.fx_set` says "did not accept"); Soundtoys
   Little Radiator applies Mix a moment later, so `rx.fx_set` reads back the old value (100 %) though the
   write lands. `rx.fx_set` may need to wait for such plugins before it judges the value.
   Latency of every Waves and UA plugin measured on fresh instances (REAPER 7.84): UADx 31–714 samples
   (most 86), Waves 0–35248 (DeBreath 35248, Z-Noise 34702, TG Mastering 8305, X-Noise 5120); tagged in
   the cards.
   iZotope (2026-12-04): 228 cards, written without the plugins (none installed here; `checked` null):
   Ozone 9–12 (15/17/18/21), Neutron 3–5 (8/9/12), Nectar 3–4 (1/14), RX 7–12 (13/15/16/17/18/19), Trash,
   Trash 2, Vinyl, Neoverb, Aurora, Cascadia, Plasma, Velvet, VocalSynth 2, TBC 2, Insight 2, Stutter Edit
   2, Equinox, Stratus, Symphony. Each older version's card checked against its own manual (versions differ:
   Ozone 9–10 Maximizer has Threshold/Ceiling, no IRC 5 before 12, RX Breath Control has no Algorithm before
   12…). Source: iZotope's manuals, downloaded by the owner (`izotope/`, kept out of git through
   `.git/info/exclude`). Open: every parameter name, plugin names and vendor string as REAPER lists them,
   which RX plugins REAPER can load (Music Rebalance and Spectral Editor are ARA), latency figures.
2. Read by commands (src/reamix/cards.py): `reamix fx` prints the card above the parameters with the
   fingerprint check against the live names, `plugins find` matches card tags, `plugins card` shows one.
   The skill's plugin choice: preferences, then cards' roles and tones, stock plugins last; the card is
   read before setting a plugin. Verified live on ReaComp and JS:utility/volume, renamed too.
   Not done yet: `rx.sidechain` and `reamix gain` from the card, explicit prefer/ban in preferences,
   cards for popular third-party plugins.
3. Found while checking the cards live (REAPER 7.84): ReaLimit reports 480 samples of latency and
   ReaFir 4096 on a fresh instance, the others none — but a JSFX may set its latency only once audio
   runs (utility/phase_adjust reports its FFT size from its processing code), so 0 is not proof; a
   parameter name that is not valid UTF-8 in the plugin (`Attack (µs)` in JS loser/masterLimiter, a code
   page byte) comes back with U+FFFD, and `rx.fx_set` by that name cannot find it — only its index works.
   `rx.fx_set` with `fmt` failed on scales that end in words (UA 1176 Attack "OFF" 1…7, LA-2A "Min" …
   "Max"): fixed, the search runs between the words (verified live on UADx 1176 Rev A and LA-2A). Still
   not searchable by number: a pan shown as "100 L" … "100 R" (the same number at both ends).
   UADx plugins expose their GR meters only in the window, and their external sidechain switch only on the
   window's control bar: rx.sidechain routes the key, the user switches it on. The test fixture keeps every parameter's names and
   the texts of its stepped values (`tests/data/live_params.json`).
4. `rx.trim` puts `JS:utility/volume`, which REAPER marks as a deprecated legacy version (not sample
   accurate); `JS:utility/volume_pan_sample_accurate_auto` replaces it.

Mixing:
1. A trial on a real song: multitrack → `reamix multitrack` → first analysis, first
   edits; based on it — layout rules in the skill, masking and warning thresholds.
2. Phase on real multi-mic tracks: checked on synthetic material and on a
   "folder — its track" pair.

## Notes
- Commit and push only when the owner asks.
