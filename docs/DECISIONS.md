# Architecture decisions

## 2026-10-01 — Control from Claude Code through a CLI, without an artifact and without MCP
An artifact is a sandboxed page on claude.ai; it cannot reach a local REAPER. The interface
for mixing already exists — REAPER itself. The CLI is called from any song folder with a regular command.
Rejected: an artifact (no access to the local machine), an MCP server (in Claude Code it adds nothing
to the CLI, and it is harder to debug).

## 2026-10-01 — The bridge is a Lua script in REAPER, exchanging files
Lua is built into REAPER and gives the whole ReaScript API without installing anything. REAPER's
Lua has no sockets; files with atomic rename are the simplest reliable channel.
Rejected: REAPER's web interface and OSC (a small part of the API), reapy/Python ReaScript (needs
Python set up inside REAPER), editing the .rpp on disk (not the live state, conflicts with the
open project).

## 2026-10-01 — The bridge runs arbitrary Lua, not a fixed set of commands
A batch of actions is several `rx.*` calls in one request: one trip to REAPER, one
undo block. The function set grows in `lib.lua` without changing the protocol or restarting the bridge.
Rejected: a custom command language in the CLI (each new action means edits in three places).

## 2026-10-01 — State is read on request, not on a schedule
The data is always fresh; a full dump every N seconds would load REAPER's main thread, and
most of it is not needed. Changes between requests are visible via the `rev` counter.

## 2026-10-01 — Lossless to disk, compact to output
The owner needs high precision in saved data, Claude needs few tokens. Snapshots store
REAPER's native chunks in full; commands print a summary and the differences from default values.

## 2026-10-01 — Edits apply immediately, as one undo block
An edit can only be checked by ear; undo is one step. Ask beforehand only about
routing, deletion and the master bus. On an error mid-edit the bridge rolls the block back itself.

## 2026-10-01 — Snapshots are track chunks stored by content hash
A chunk restores a track exactly, even when undo is no longer available. Storing by hash makes
a snapshot before and after each edit cheap: usually only one track changes.
Rejected: a copy of the .rpp for each edit (on disk is the last saved state, not the live
one; a single track cannot be restored).

## 2026-10-01 — Parameter values are set by searching against the plugin's display value
A general method for any plugin, without hand-made mapping tables. Plugin profiles (which
10–15 parameters out of hundreds matter) are still needed, but for reading, not for writing.

## 2026-10-01 — The plugin catalog comes from REAPER's lists, checked against the disk
REAPER already scans the plugin folders and knows the names under which plugins can be added.
Walking the folders ourselves would give files, but neither names nor categories.
Choosing a plugin for an edit: first what is already on the track, then a suitable one from the catalog.

## 2026-10-01 — Stems via REAPER's standard render with swapped settings
We need the sound after the plugins and the fader; the audio accessor gives only the pre-plugin signal.
The project's render settings are saved and restored; the format is 32-bit float, to see
overs above 0 dBFS on stems.
Rejected: real-time recording (slow), reading audio from Lua (pre-plugin).

## 2026-10-01 — Masking is directional, in the bands that matter for the masked track
The first version ("both stems sound in a band at a similar level") found noise at −51 dB and
missed a kick under a bass that was 20 dB louder. The useful question is "what covers what
matters most for this track".

## 2026-10-01 — Only plugin parameters that differ from the defaults are shown
Replaces hand-made "plugin profiles": works for any plugin without a description. Defaults
are taken from a clean instance on a temporary track; the trace is erased by undoing the undo block.
Rejected: hand-made lists of significant parameters for each plugin.

## 2026-10-01 — Scratch actions leave no entries in undo
An "Add FX" entry from a scratch action landed on top of someone else's edit — `reamix undo` would have
refused to undo it. Everything that changes the project temporarily goes through `rx.scratch`.

## 2026-10-01 — Riding is a correction to the existing curve; the target is the track's own median
Writing absolute values would erase hand-drawn automation. A target "relative to the mix"
is more accurate in meaning, but requires rendering the mix without the track; for now — leveling the track itself.

## 2026-10-01 — An undo is written to the edit log as a separate line
The log is append-only: both the edit and the fact that it was undone are visible.

## 2026-10-01 — Before/after comparison via undo/redo, with edits blocked
Restoring tracks from snapshots would reload plugins and click. Undo/redo are instant,
but in the "before" state the edit lives only in redo — so while it is being listened to, the bridge rejects
anything that would create a new history entry.
Rejected: switching by restoring chunks; storing a marker in the project file.

## 2026-10-01 — The plugin's display value is queried without changing the parameter
"Set and read back" on CLAP lagged and lied. `TrackFX_FormatParamValueNormalized`
works in all formats and leaves no traces. Writing a value is checked separately.

## 2026-10-01 — User data lives in `~/.reamix`, not in the repository
The tool is distributed to other people: the plugin catalog, the defaults cache and the preferences are
different for everyone. The repository holds only code, templates and documentation. macOS only, Russian language.

## 2026-10-01 — Guard against editing the wrong project
The CLI passes the current folder; the bridge refuses if REAPER's active project is not in it.
Otherwise, with several tabs open, an edit would go to the wrong track. Bypass — `--any-project`.

## 2026-10-01 — Song documentation follows the same scheme as in code projects
CLAUDE.md + docs/CURRENT.md, DECISIONS.md, architecture.md in the song folder. Nothing that
can be read from REAPER is written there: recorded levels go stale after the first fader move.

## 2026-10-01 — The Ableton import reads the .als file instead of asking Ableton
The `.als` holds everything: clips, warp, automation, the state of every plugin. It works without
Ableton running and the same way for everyone.
Rejected: a script inside Ableton (its API does not expose plugin state or arrangement
automation); interchange formats (Live does not write DAWproject; AAF and existing converters do not
carry plugins).

## 2026-10-01 — The REAPER project is written as text; plugin blocks are built by live REAPER
Tracks, items and envelopes are plain text, testable without REAPER. A plugin block
(a header with the input layout) is known only to REAPER: the chain is built on a temporary track and
taken from the track chunk.
Rejected: building the whole project through the API (slow, hundreds of calls); writing plugin blocks
ourselves (every plugin has its own header).

## 2026-10-01 — The import workbench is an empty tab that the user opens
Plugins cannot be assembled in the user's open project: undo entries remain, and a crashing
plugin takes unsaved work with it. Opening the tab ourselves is not possible either: "New project tab"
shows the modal project settings window, and the bridge stalls on it.
Rejected: a temporary track in the open project with rollback (`rx.scratch`) — a plugin instance
created and removed within one call crashed REAPER (Hammer Mk2: a deferred handler
fired after the removal); the bridge itself opening the finished project in a new tab.

## 2026-10-01 — ARA plugins and Ableton's native devices are not substituted
An ARA plugin (Melodyne, Vovious) in REAPER works through ARA and will not accept state from Ableton;
a second one on a track causes a modal window. REAPER has no Ableton native devices.
The converter does not insert them and does not pick a replacement on its own: it lists them in the report and puts
the native devices' parameters into `native.json`. Claude makes the replacement together with the user, by ear.
The exact path for such tracks is freezing them in Ableton: the converter takes the frozen audio.

## 2026-10-02 — The main entry point is a multitrack, not a project transfer
The owner mixes in REAPER but writes in another program: what they need is a rendered multitrack,
not live plugins and clips. The render is done by the source program itself — the sound is exact, and it does not
matter whether that program is Ableton. Transferring the `.als` with plugins remains a fallback.
An `.als` in the multitrack folder is only a source of tempo, time signature, regions and a hint about groups.

## 2026-10-02 — Claude decides the folder layout; the code only builds it
What a track is and which bus to put it in is not always clear from the file name (`new`, `+12`);
rules in code would be fragile. Inspection gives measurements (spectrum, crest, where it plays) and
a draft; Claude writes the layout as text and agrees on it with the user; the build checks the formal side.
Rejected: automatic classification by keywords in names.

## 2026-10-02 — A song's project from a multitrack lives in reaper/, the session in the song folder
The user opens Claude where the files are; the song documentation is there too. The project and its
auxiliary folder are in `reaper/`, so they do not get mixed up with the multitrack. Commands find the project
themselves: the wrong-project guard checks the active project against `reaper/`.

## 2026-10-02 — After building from a multitrack, analysis is run but not recounted
The raw material is not mixed: analysis will find masking and loudness imbalances everywhere, and a list
of "problems" is just noise. Claude needs the analysis as a reference point (and in the cache); the user gets one
question: what is the first task for the song.

## 2026-10-02 — Mixing goes in stages; the skill sets the order
The owner is not a mixing specialist: they need an order of work, not "what is the first task".
Stages: Setup → Vision → Editing → Tone & dynamics → Space → Automation →
Check & premaster. Before a stage — 3–5 questions about it; at the end — a report, a verdict and a snapshot.
The stage number is stored in the song's `docs/CURRENT.md`. All of this is text in the skill and the templates; there is no code.
This replaces "one question about the first task" after building: now the vision questions go there.
What was refined against the owner's first plan:
- phase and alignment come before balance: polarity and offsets change the level of the low end in the sum;
- the bass is not moved to the kick by transients: they are different parts, and an offset changes the groove. What gets aligned is
  mics on one source and samples to live hits;
- mastering headroom is set by levels at the editing stage (master peaks around −6 dBFS),
  not with the master fader at the end;
- the result is always a premaster without a limiter; mastering and a loud version — only on request:
  this step depends on ears and the room more than any other;
- automation (after space) and a check before export were added.
Rejected: a `reamix stage` command and stage state in code — the user changes the stage by saying so,
and the song documentation remembers it.

## 2026-10-02 — Gain staging: a trim as the first plugin, plugins do not change the level
The owner wants plugins to work at a "comfortable" level. That is −18 dBFS average
(0 VU, the calibration of analog emulations), peaks no higher than −6 dBFS. At the editing stage, before balance,
`JS:utility/volume` with a correction goes on every track as the first plugin; after that every
plugin outputs the same level it received, and loudness in the mix is changed only by the fader.
It is measured with the existing `reamix analyze` on the loudest section, while there are no plugins yet: the stem
then equals the source. The average level is taken as LUFS (it ignores pauses); for drums
the peaks decide, for low instruments `TP − crest`: K-weighting underestimates the low end.
Rejected: item volume instead of a plugin — the owner asked for a plugin, it is visible in the chain;
a separate `reamix gain` command — measuring before the plugins on a track with processing requires bypassing
them, and in the main flow (multitrack, no plugins yet) analysis is enough.

## 2026-10-02 — Gain staging got commands: reamix trim and reamix gain
Through `reamix analyze` the level check took several passes: analysis before the edit, analysis
after, comparing by eye, plus rendering the whole mix along the way; Claude computed the trim corrections by hand.
Now `reamix gain <track>` shows the level after each plugin in one call, and
`reamix trim` measures the sources itself and sets the trims in one edit. The measurement uses pre-fader stems
with the plugins temporarily bypassed (`rx.scratch`), so it also works where processing
is already in place. This cancels "rejected: a separate command" from the previous entry.
The average level for the trim is not LUFS but unweighted, on the VU scale: K-weighting underestimates
the kick and the bass by several dB (live: kick −9.9 vs −14.2 LUFS). A plugin's loudness shift,
on the contrary, is computed in LUFS: there what matters is what the user hears when comparing.
Tracks that already have plugins after the trim are left alone by `reamix trim` without `--with-fx`:
a trim would change how compressors and saturation behave.
Rejected: automatically compensating a plugin's output — every plugin has its own output
parameter, and Claude picks it; compensating with the fader when trimming — in the main flow the trim comes
before balance.

## 2026-10-02 — Vision: an open question last, and a section plan
Questions with answer options only learn what Claude thought to ask about. So the first
batch of vision questions ends with an open one: the user describes the song in their own words.
There, Claude itself proposes a section plan — how the verse, the chorus and the other sections differ
in width, frequency response, density and space: without it, contrast between sections appears by accident, at
the automation stage, when panning and space are already done. The plan is the vision in
the song's `docs/architecture.md`; it is carried out in stages 2–5 and checked by per-region analysis.
Strong transitions are not a rule: the user decides what they should be.

## 2026-10-02 — Stage questions — one at a time, with answer options
The owner does not want to read and answer a list of five questions in one message, and
an open question requires composing an answer. Questions are asked one at a time, each with 2–4 options
with an explanation of what the option means for the sound; the next question takes the answer into account. In Claude Code
this is the AskUserQuestion tool: there one can always type one's own answer instead of an option.
Without options — only the open question about the song at the end of the "Vision" stage.

## 2026-10-03 — Groove is a separate stage after vision; it is fixed by moving the whole track
The owner asked for a stage that shows who is how many milliseconds off the beat, and where it is decided
who plays laid back. Before, the skill steered around timing ("do not move the bass to the kick"). The stage comes
second, before editing: the groove questions continue the conversation about genre, and the offset has to happen before
balance, compression, sidechain and automation. The other stages shifted by one number: in the
entries above, "stages 2–5" are the current 3–6.
What was refined against the first idea:
- the single number "timing accuracy in ms" is split into three: mean (laid-back feel — fixed with an offset),
  spread (tightness — not fixed) and deviation by position in the bar (swing — not unevenness);
- a recording without a click is measured relative to an anchor track (`--anchor`), not the grid;
- for sounds with a slow attack, a tolerance is shown next to the number;
- genre conventions are text in the skill, a starting point for answer options, not presets
  in code: the reference and the ear decide.
The offset is the track's "Media playback offset": the items stay in place, undo is one edit, comparison
via `reamix ab`. Mics on one source are moved only together; a live setup with
bleed is not moved one mic at a time.
Rejected: editing individual hits (stretch markers, quantize) — artifacts and phase breaking apart
on multi-mic drums; the user does that in REAPER; moving items — it spoils the editing and is
hard to undo by ear; estimating the grid from the anchor track (beat tracking) — more complex than
comparing coincident hits, and not needed yet.

## 2026-10-03 — Real-song feedback: first, what was silently wrong
The chat that mixed a real song named six things that got in the way: no "ears", homemade
measurements, the reference only as a whole, unreliable parameter setting, a dishonest project
state, "before and after" comparison only for the last edit. It named "ears" as the main one.
A different order was chosen: the user does the listening, and the tool must not silently do the wrong thing — such
errors are the cheapest to fix, and they spoil the mix without either of them noticing.
- A search by display value (`fmt`) beyond the end of the scale is an error, not clamping to the edge: that is how a reverb got
  a 500 ms predelay instead of 12 (a target without a unit was read as seconds).
- Solo is cleared for the duration of the render. Rejected: refusing and asking to clear solo — an extra round
  for something that is always resolved the same way; a subset of tracks is set with `--tracks`.
- The change list names the knob and the display values "old → new". Before, both our own edit and
  the user's tweak looked like "internal state": that a parameter had landed in the wrong place
  was not visible.
- The snapshot holds parameter values in native units, not 0..1: for AUDelay the frequency scale
  depends on the sample rate, and the same value read as a different one after reopening the audio device.
- Rejected: remembering parameters that "move by themselves" (shifted during the
  render) and hiding them as meter noise. In the live check, Ratio on
  Pro-C 2 (CLAP) got into such a list: it shifted during the render — apparently a write
  deferred because of the closed audio device was applied. A real knob would have disappeared from the changes
  forever; a meter line in the list is the lesser evil.
- Masking accounts for bus faders: the stems are taken before them, and conflicts between tracks inside a quiet
  bus were overstated.

## 2026-10-03 — A parameter write waits until the plugin's state reflects it
Waves plugins display the written value immediately, but carry it into the state that the project
and undo save only with the next audio block. The edit's undo block closed earlier: REAPER did not
see the change, no undo point was created, the edit stuck to the next one. Hence the
complaint from the real song: "settings are lost on the next edit or undo".
`set_norm` now waits until the plugin's state changes, and opens the audio device
if REAPER closed it in the background.
Rejected: stretching the undo block over several defer-loop ticks — the state is updated by the
audio thread, not the main one, so waiting is possible inside the request as well, and a block left open between ticks
would swallow the user's actions. Rejected: treating a state that was not written as an error —
undoing the edit would not bring it back (nothing changed in the state), and the rest of the edit's changes
would be lost; it is a warning in the response.
The audio device is opened once per request, not once per parameter: opening and
closing it resets the meters and takes time.

## 2026-12-03 — The clean plugin instance is removed by the next request, a second later
`reamix fx` learns a plugin's defaults from a clean instance on a temporary track. Creating and
removing it in one Lua call is dangerous: Hammer Mk2 called its deferred handler after
the instance had already been removed, and REAPER crashed. Now `rx.fx_defaults` leaves the track
("reamix temp", tagged `P_EXT:reamix_temp` with the creation time) in its own undo block, and a second later the CLI
sends `rx.temp_cleanup()`: if the block is on top of the history, it is undone; otherwise the track is
deleted directly. At the start of every request the bridge removes such tracks older than 2 s — in case
the CLI was interrupted between requests. The bridge is version 3.
Rejected: finding the defaults without an instance — the API does not expose them; keeping the instance until the end
of the session — the track would end up in the saved project and in the snapshots.

## 2026-12-03 — Public release: Claude Code plugin, English only, MIT
reamix is shared beyond its first three testers (all on macOS, installed by `git clone`).
It will be distributed as a Claude Code plugin: the GitHub repository is both the marketplace
and the plugin, installed from the Claude app's Code tab without a terminal. Everything —
CLI output, skills, templates, docs — is in English, and the skill tells Claude to talk to the
user in the user's language, so no translation layer is needed. License: MIT. This replaces
"Russian language" from the 2026-10-01 entry on user data.
Rejected: an MCP server / Claude Desktop extension (the chat has no file access, so song docs
and the skill's stages would have to be rebuilt inside the server; numpy/scipy are hard to
bundle); keeping `git clone` + `install.sh` (users see git and PATH, updates are manual);
Windows in this release (no tester, macOS paths and tools throughout).

## 2026-12-03 — The plugin runs from a stable home: ~/.reamix
REAPER's `__startup.lua` needs a path to the bridge that does not move, and the CLI and the bridge
need one exchange folder. A plugin installed by Claude Code lives in
`~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`: every update makes a new folder and
orphans the old one. So the plugin folder holds only code; everything that runs lives in
`~/.reamix/` next to the user data: `bridge/` (a copy of `bridge/*.lua`, brought up to date by every
command — a manifest of hashes, so an unchanged file is not rewritten), `.ipc/`, and `venv/` — one
Python environment for all plugin versions, so the ~110 MB download happens once. The bridge finds
`.ipc` from its own location, so the Lua side did not change for this. A changed `reamix_bridge.lua`
restarts a running bridge by itself (`--@reload`, bridge version 4); requests load `import.lua`
through `rx.import()` and no longer need the path to the bridge. `reamix install` became
`reamix setup` (`/reamix:setup`); it also moves an older `git clone` install over: removes its
startup line and its links (with the plugin they would show each skill twice and shadow the
plugin's command — Claude Code puts plugin `bin/` last on PATH) and, if its bridge is running,
has it start the new one, so REAPER does not need a restart. A git checkout keeps its own `.venv`
and its skill and command links: the owner develops without installing the plugin.
Rejected: `CLAUDE_PLUGIN_DATA` / `CLAUDE_PLUGIN_ROOT` (not set inside the Bash tool, where the CLI runs,
and REAPER knows nothing about Claude Code); the plugin folder itself (changes with every update,
the startup line would point at a deleted folder); a symlink `~/.reamix/current` to the plugin folder
(still breaks when Claude Code removes an old version while REAPER runs it, and `lib.lua` edits in the
cache would not be ours to make); a `.venv` per plugin version (110 MB on every update); asking
users to restart REAPER after every update (the copy plus `--@reload` makes it unnecessary).

## 2026-12-03 — Requests run in a whitelisted environment; it is not a sandbox
A request is Lua that the CLI sends and Claude largely writes. Until bridge 4 it saw all of the
bridge's globals (`__index = _G`): `os.execute`, `io.popen`, `reaper.ExecProcess` were one line away,
so `reamix eval` or `reamix do` could start any program. Bridge 5 gives requests a whitelist instead:
`rx`, `json`, `A`, the REAPER API without the functions that start programs or register scripts
(`ExecProcess`, SWS `CF_ShellExecute` and `BR_Win32_ShellExecute`, `AddRemoveReaScript`, any name with
"Exec" or "Shell"), the pure Lua libraries, `os` with the clock only, and `load` that takes text only
into the same environment (no bytecode, no other environment). Each request gets fresh copies, so a
request cannot leave globals or replaced functions behind for the next one. `lib.lua` and `import.lua`
keep the full environment — they are ours and need files. Requests no longer need `dofile`: the bridge
reloads itself (`--@reload`) and loads `import.lua` (`rx.import()`); an old install's bridge of
version 5 is no longer handed over by a request — setup asks to restart REAPER.
What it closes: the direct path from a request to a shell, which a prompt injection in a song's notes
or a careless edit would take first. What it does not close: the REAPER API itself writes files (saves
a project or renders anywhere), runs any action including scripts the user registered, and `rx.*`
writes where it is told. The real guard stays Claude Code's permission prompt before `do` and `eval`.
Rejected: a full sandbox (it would have to wrap hundreds of REAPER functions by what they touch, and
`rx.*` takes paths by design — a sandbox with holes would promise more than it keeps); a fixed command
set instead of Lua (decided against on 2026-10-01: every new action would mean changes in three places,
and a batch would no longer be one undo block).

## 2026-12-03 — Read-only commands are allowed by name; edits keep asking
Claude Code asks before every `reamix` command, and a mixing session runs dozens of `state`, `fx` and
`analyze`. The commands that never change the REAPER project (`cli.READ_ONLY`: reading, measuring
renders, playback, reamix's own data) are allowed by name as `Bash(reamix <command>:*)`: the reamix
skill pre-approves them in `allowed-tools` — which holds only for the turn the skill is loaded in — and
`/reamix:setup` offers to add the same rules to `~/.claude/settings.json` (`reamix permissions --apply`)
and does it only on the user's yes. The file is merged, not rewritten: other settings stay, a backup is
saved once, a file that is not valid JSON is left alone. `do`, `eval`, `undo`, `ab`, `ride`, `trim`,
building and importing, `init`, `clean` and the install commands keep asking, and setup explains in one
line what each question means.
Rejected: a blanket `Bash(reamix:*)` — it would also allow `eval` and `do`, which run arbitrary Lua in
REAPER (see the entry above: the environment is not a sandbox), so the permission prompt is the guard
that matters; writing to `settings.json` during setup without asking — it is the user's file, and the
rules outlive reamix.

## 2026-12-03 — Renders do not outlive a failed command; reamix clean removes caches
A stem weighs about 23 MB per minute, and a command that failed after rendering (a crash in the
metrics, a missing file) used to leave its whole render set: only a successful command pruned
`renders/`. Now the commands that render run inside `cli.rendering`: on failure the folders they
created are removed, and the cache is pruned either way. Not when REAPER did not answer in time
(`BridgeBusy`) or the command was interrupted: REAPER may still be rendering into the folder, and
taking it away under a running render is worse than leaving it to the next pruning.
`reamix clean` removes the caches that commands rebuild (`renders/`, `analysis/`, `groove/`,
`reference/`) and nothing that is history (snapshots, chunks, the edit log, layouts, import data,
ride tables). `doctor` shows the size of the song's `.reamix` and points to `clean` above 1 GB.
Rejected: pruning snapshots and chunks by age — they are the way back to any earlier state, and the
user decides when a song is done.

## 2026-12-03 — Scratch actions make no undo point; one they cannot avoid is dropped, not undone
An end-to-end run found that `rx.scratch` closed its undo block and undid it: that cleared the user's
redo and left the scratch state there, so Cmd+Shift+Z after `reamix trim --dry-run` bypassed every plugin
on the measured tracks; the same for the defaults' temporary track and for a failed `reamix do`. What REAPER
does was measured live (CURRENT.md, "Undo and redo after an end-to-end run"): a block closed with flags 0
makes a point only from changes that notify the undo system, and track properties, render settings and the
render do not. So `rx.scratch` closes its block with flags 0, hands `fn` a `set` for track properties and puts
them back itself; `trim` and the input stage of `gain` bypass the chain with `I_FXEN` instead of each plugin,
and `gain` bypasses plugins from the end of the chain, so a chain with one active plugin needs none. These
leave no trace at all, the user's redo included.
Bypassing a plugin, writing a parameter and adding a plugin notify, so a point can still appear (`gain` with
several plugins, `fx_options` on a plugin that cannot format a value, every clean instance for defaults), and
a failed edit has one too. Such a point is dropped (`rx.drop_last`): undone, then a point that only sets a
key on the master track (`P_EXT:reamix_mark`) is made and undone too — a new point is the only thing that
clears redo, and redo is left holding a change nobody sees. The user's redo is lost in these cases: the
point being dropped already cleared it. The bridge is version 6.
Rejected: restoring inside the block with flags −1 so the state compares equal — a plugin bypassed and enabled
again still made a point when a render ran in between; `Undo_OnStateChange*` to clear redo — it makes no point
for an unchanged state; changes outside any undo block — bypassing and adding a plugin make points of their
own there, one per call; the defaults' instance from a plugin block without state (`SetTrackStateChunk` makes
no point) — it is not a clean instance (ReaEQ comes up without bands, the user's default preset is skipped);
the monitoring FX chain for that instance — it is global, audible and outlives a crash; only telling the user
not to press redo after a failed edit — the dropped point makes it safe instead.

## 2026-12-03 — A project from a multitrack forces the stems' sample rate; renders follow the files
Without a `SAMPLERATE` line REAPER saved `44100 0 0`: the project followed the audio device, rendered "at the
project rate" at 44.1 kHz while the device was closed, and every analysis of 48 kHz stems was resampled. A
project's rate means something to REAPER only when it is forced (`PROJECT_SRATE_USE`), so the build writes
`SAMPLERATE <rate> 1 0` with the rate most stems have: playback, the mixdown and analysis run at the stems' rate,
as a session in another DAW would. `rx.render` sets the render rate itself: the forced rate, otherwise the rate
most of the project's audio files have (projects not built by reamix), otherwise REAPER's default.
Rejected: leaving the project unforced and only fixing the render rate — the user would mix at the device's rate
and REAPER would resample the stems in real time; forcing in `rx.render` — it would switch the user's audio device.

## 2026-12-03 — Snapshots of older edits are pruned on request; named ones and the latest state stay
Every edit stores a snapshot (two when the project changed since the last one) and the whole state of
each track it changed, and nothing ever removed them: on a long mix the store only grows. Measured live
on a 9-track song: a snapshot is 5.8 KB (about 0.6 KB per track: it carries the skeleton), an edit costs
8 KB with its chunks, an undo 6 KB. So a few hundred edits on a 60-track song come to tens of megabytes,
and much more when the edited tracks hold large plugin states, which are stored again with every change.
`reamix clean --snapshots [--keep N]` (also part of `clean --all`) keeps what is used: named snapshots (the
skill's stage snapshots, `reamix snapshot "<label>"`), the newest N edits with the state each was compared
with, and the latest state (the baseline of `reamix changes` and of the next edit's change list); then it
removes the chunks nothing refers to. Undo and `ab` go through REAPER's history and need none of it.
Default N = 20: older edits are reachable through the stage snapshot that closed their stage, and REAPER's
own undo covers the session; 20 edits cost about 0.2 MB on the measured song and a megabyte or two on a
60-track one, while the window still bounds the worst case, a large plugin state stored again per edit.
An undo counts as an edit. It runs only when asked: `doctor` shows how much of `.reamix` is snapshots and
points to `--snapshots` when that frees the most. This revises "Rejected: pruning snapshots and chunks by
age" in the entry on `reamix clean` above: still nothing is pruned on its own, and not by age — by count,
with the named return points kept.
Rejected: pruning on its own after N edits (the user decides when history can go); by age (a paused
song would lose its history on return); keeping every snapshot newer than the Nth edit (`analyze` adds
two per run and `changes` one, so the window would not be bounded by edits); rewriting `edits.tsv` (it is
the log of what happened, ids of removed snapshots are harmless there).

## 2026-12-03 — Uninstall is a command that asks, and runs before the plugin goes
The `reamix` command exists only while the plugin is installed, and until now nothing removed the
permission rules or the user data: an uninstall left `~/.reamix` and `Bash(reamix …)` rules behind.
`/reamix:uninstall` explains what goes and what stays, asks whether to remove the rules and whether to
delete the data (one question at a time: the preferences are the one thing that cannot be rebuilt),
runs the matching command, tells how to remove a song's `.reamix`, and leaves the plugin removal to
the user as the last step. `reamix uninstall --all` removes everything reamix keeps on the Mac outside
the songs: the startup line, the links, the runtime, the user data, the rules (`--keep-permissions`
leaves those) — `~/.reamix` is gone, except files reamix did not make, which it names.
`reamix permissions --remove` takes out exactly the rules `--apply` adds. The command file pre-approves
only `reamix permissions` and `reamix uninstall --purge`: `--all` and `--remove` delete the user's data
or change their settings, so Claude Code asks once more, as `/reamix:setup` does for `--apply`.
Rejected: removing songs' `.reamix` folders (they are part of the song, and reamix does not know where
all the songs are); deleting the whole `~/.reamix` tree whatever is in it (`REAMIX_DATA` can point
anywhere); a `--purge` that also removes data (it keeps its meaning from 0.2.0); deleting the
`settings.json.reamix-backup` (it is the user's old settings).

## 2026-12-03 — Windows: Git Bash only, junctions, the environment removed after the command
reamix now runs on Windows too (0.3.0), shipped before a live test there: the README calls it new and
untested on a real machine, and docs/CURRENT.md ("Windows") lists what has to be verified live. This
replaces "macOS only" in the 2026-10-01 entry on user data and "Rejected: Windows in this release" in
the public release entry.
- **Git Bash only.** Claude Code on Windows needs Git for Windows and runs its Bash tool in Git Bash,
  so the `#!/bin/sh` launcher and the bare `reamix` command work there as on macOS. The launcher hands
  uv Windows paths (`cygpath -w`), takes the home folder from `USERPROFILE` and turns off Git Bash's
  argument conversion: Lua code starting with `/` would otherwise reach REAPER as a Windows path. Path
  arguments are converted by the CLI instead (`compat.native_path`, set as the argparse `type`): only
  it knows which arguments are paths.
  Rejected: a `.cmd` or PowerShell launcher (Claude Code does not run commands there, and two launchers
  would have to be kept in step).
- **Links without special rights.** A symlink on Windows needs Developer Mode or admin rights. A
  checkout links its skills with directory junctions and puts the command on PATH as a small marked
  script that runs the launcher; setup, uninstall and doctor recognise symlinks, junctions and that
  script. An installed plugin makes no links, as on macOS.
- **The environment goes after the command.** Windows will not delete the folder of a running program,
  and `reamix uninstall` runs from `~/.reamix/venv`. A detached base interpreter waits for the
  command's process to end and deletes the folder (and `~/.reamix` if nothing else is left), retrying
  for a minute; the command still prints the `rm -rf` to finish by hand, and `/reamix:uninstall` checks
  whether the folder is gone and runs it if not.
- **The bridge never stops over a file.** REAPER's Lua cannot rename over an existing file on Windows,
  and a file another process holds can neither be replaced nor deleted for a moment (a reader, a virus
  scanner). The bridge removes the old response or heartbeat and renames the new one in; when that
  fails the text is kept and written again on the next tick, under `pcall`, instead of an `assert` that
  would end the loop inside REAPER. A request file that cannot be deleted is not run twice (its id is
  kept in an ExtState). The CLI retries a replace for a second and a missing heartbeat for 0.3 s.
  Bridge 7.
- **UTF-8 everywhere.** The default encoding on Windows is the ANSI code page: every text file is
  opened with `encoding="utf-8"`, standard streams are switched to UTF-8, and a test plus
  `EncodingWarning` as an error keep it so; requests use `\n` on every system.
- **One module for the differences.** What differs (locks, replacing files, links, full paths,
  processes, removing folders in use) is in `compat.py`, and the rest of the code calls it; what is
  left elsewhere is where things are (paths, plugin folders, plugin files). Full paths keep their drive
  letter on Windows (`abspath`, not `resolve()`, which turns a mapped drive into a UNC path REAPER never
  reports). CI runs the tests on macOS and Windows.

## 2026-12-04 — Plugin cards: what a plugin is and how to work it, written ahead of time
Mixing went wrong on the choice of plugin and on its controls: unfamiliar plugins were passed over for
ReaComp and ReaEQ, and unintuitive knobs (reversed scales, two parameters with one name, auto-gain off)
were set wrong. A card per plugin ([features/plugin-cards.md](features/plugin-cards.md)) says what it is
(roles, type, color, tone from a fixed vocabulary), its main controls by exact name, starting points and
traps. Cards hold facts only; taste stays in the user's preferences, so cards can be shared as they are.
- **Written ahead of time and shipped in `cards/`**, not made while mixing: no wait during a session, and
  the owner does not need every plugin. Stock REAPER plugins first, checked against their live parameter
  lists; popular third-party plugins next, their names marked unchecked until a machine that has them
  checks them.
- **The key is vendor + name** (`plugins.card_id`): one card for every format of a plugin, the same on
  macOS and Windows; JS plugins by their path. One JSON file per card, the key is the file name.
- **JSON with a vocabulary**: tags can be searched and checked, free text only in `sound`, `does`, `aim`
  and traps. Genres are not tags: a genre becomes tone and color through the song's vision.
- **The live plugin decides**: `checked.fingerprint` (the parameter names) shows when a plugin changed and
  its card's names must be checked again.
This revises "only parameters that differ from the defaults" (2026-10-01): hand-made profiles were
rejected as work per plugin by us; cards are written in bulk, checked by a test against the live
parameter lists, and only the main controls are listed.
Rejected: cards made on the user's machine at first use (a wait in the middle of mixing); a service with
plugin documentation (hosting, upkeep, and the user's plugin list leaving the computer); storing manuals
(copyright); genre tags (subjective).
Cards for a vendor's plugins are written from the vendor's official manuals (Universal Audio first, read
through its help center's public API): the manual is read to write the card and is not kept, the card
says it in its own words, and the names are checked against the live plugins on a machine that has them.

## 2026-12-05 — Opening the folder is enough: a session hook, setup on one yes, the project built at once
The usual start is a session opened in a folder of stems. It stalled in three places: the skill loaded
only when the first message was about mixing, a machine without setup was told to open REAPER (the bridge
never starts without the autostart line), and the build waited for the layout to be approved.
- **A SessionStart hook** (`hooks/session-start.sh`, plain sh, no Python: it runs in every session) leaves a
  one-line note: multitrack or song, set up or not. It is silent elsewhere: no audio, the home folder, more
  than 300 audio files (a library), or audio only deep in a big folder. A hooks module and a command hook
  sit in separate files: `hooks/hooks.json` holds the module, `plugin.json` names `hooks/session-hooks.json`.
- **Setup asks once**, the permission rules included, and the session goes on to the build by itself.
  Setup still asks: it writes REAPER's startup script and downloads about 110 MB.
- **`status` and every command tell "not set up" from "REAPER is closed"** by the startup line.
- **The build does not wait for the layout**: the tree is shown after, and a rebuild with `--force` is free
  until mixing starts. A tempo it does not know is estimated from the audio (`multitrack` scan).
Still a stop: another project in REAPER's active tab. Opening a tab from the bridge can show the project
settings window, which blocks the bridge (import.lua, workbench).

## 2026-12-05 — One automatic mix instead of stages: questions, the mix to the end, listening rounds
The owner: users who spent half an hour on a song mix up the stages — they hear something from the third
step and complain about it in the second; and the rule "3–5 questions before each stage" added up to about
thirty questions a song. The tests on Sound On Sound's articles (research/eval, local) showed where Claude is
strong: its first pass on a track already agrees with professional engineers' choices as often as engineers
agree with each other (0.53 against 0.43 on Inside Track), and reacting to a complaint is what the skill
improves. So the stages are gone for the user. The mix is one flow: (1) before the mix — Claude's own
analysis, five to ten questions in two or three calls of the question tool (independent ones together, each
still its own card with options — the 2026-10-02 rule against a list of questions in a message stands), then
one plain message asking for the song in the user's words and reference files; (2) the automatic mix, started
by the user's reply and run to the premaster with no questions, confirmations or stops — the old stages'
technical content kept as its internal order (phase, groove, gain staging, balance, tone, space, automation,
check), Claude deciding every fork by the answers and writing each such decision down for the final report;
(3) listening rounds: complaints through "From a complaint to a fix".
No confirmations needs permissions: `reamix permissions --song` writes reamix's editing commands (`do`, `trim`,
`ride`, `undo`, `redo`, `ab`), its reading commands and `Edit(/CLAUDE.md)`, `Edit(/docs/**)` into the song
folder's `.claude/settings.local.json` (the git root's, if the folder is in a repository: Claude Code reads it
there). Claude Code asks about that command once, before the mix, while the user is there. Song folder only:
a prompt injection elsewhere gets no edits without asking; `eval` and the commands that build, clean or install
still ask. `reamix reference --add` copies a reference dropped into the chat into `references/` (a `cp` from
another folder would ask).
The mix starts only when the user asks ("mix it", "сведи мне всё", `/reamix:mix`): opening the folder builds
the project and ends with a one-line hint, not with questions. `/reamix:setup` ends with a guide of a few
lines — where to put the tracks, "mix it", complaining in plain words, undo, compare, doctor.
Rejected: keeping the step-by-step stages as a second mode (users would pick it and hit the same mix-up);
pre-approving edits in the skill's `allowed-tools` (the grant ends with the turn, and the mix starts on the
user's next message); edits allowed in `~/.claude/settings.json` for every folder (wider than a song needs);
asking the user to confirm the section plan (the plan is Claude's and goes into the final report).
Not verified live: the whole flow on a real song; what the desktop app gives Claude for an audio file dropped
into the chat (a path, or nothing usable); whether the one-line `reamix do` form never prompts under the rule.

## 2026-12-05 — The marketplace installs a release tag, not master
The marketplace's plugin source was `./`: whatever was on master reached users at once, and CI ran after
the push, gating nothing. Now `marketplace.json` names `Akshin/reamix` at a tag (`source.ref`, `vX.Y.Z`,
with the same `version`): master can move on, and users get a release only when that ref changes. A
release is one commit (the version everywhere and the marketplace's ref), its tag, and
`git push --atomic origin master vX.Y.Z`. CI checks that a pushed tag is the version it names and that
master's marketplace points at a tag that is on GitHub.
Checked live with the CLI in an isolated config: a marketplace naming `v0.2.0` installed 0.2.0 from
GitHub; moving its ref to a newer one and `claude plugin update` brought 0.3.0.
Rejected: a release branch as the default branch (the repository's front page would show old code);
pinning by commit `sha` (safer against a moved tag, but a hash nobody reads; tags are never moved instead).
Not verified: an install of 0.3.0 (source `./`) updating to a tagged 0.4.0 — the source type changes.
