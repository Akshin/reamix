# Architecture

## Overview

```
Claude Code (in the song folder)
   │  reamix <command>
   ▼
CLI (Python) ── ~/.reamix/.ipc/request.lua ──▶ bridge (Lua inside REAPER) ──▶ REAPER API
   ▲                                               │
   └────────── ~/.reamix/.ipc/response.json ◀──────┘
   │
   ▼
<project folder>/.reamix/ snapshots, edit log, renders, analysis reports
```

The bridge is a thin executor: it receives Lua code, runs it in REAPER and returns the result.
All the domain logic lives in `bridge/lib.lua` (the `rx` table) and in the CLI. A batch of commands is
several `rx.*` calls in one request; there is no separate command language.

## Exchange protocol

One pair of files in `~/.reamix/.ipc/`, one request at a time (the CLI holds the `.ipc/lock` lock).
The bridge finds `.ipc` next to its own folder: it runs from `~/.reamix/bridge` (see "Runtime home").

1. The CLI writes `request.tmp` and renames it to `request.lua` — the bridge only ever sees a complete file.
2. On every tick of the defer loop (~30 times a second) the bridge tries to open `request.lua`,
   reads it, deletes it, runs it.
3. The response is `response.json`, also written via rename. The CLI waits for the response with its `id`.

Requests are UTF-8 with `\n` line ends on every system; the bridge reads the file in binary and takes
`\r\n` headers too. Windows is stricter about files in use, and the exchange allows for it (bridge 7):
- the CLI retries `os.replace` for up to 1 s while the bridge holds the target open (`compat.replace`);
  the lock is `flock` on macOS and a byte-range lock through `msvcrt` on Windows (`compat.locked`);
- REAPER's Lua cannot rename over an existing file on Windows, so the bridge removes the old
  `response.json` or `alive.json` and renames the new one in. If even that fails (a reader holds the
  file), the text waits and is written again on the next tick, under `pcall`: a failed write never
  stops the loop. A waiting response is dropped when a new request comes (its client gave up: a client
  waits holding the lock), and an instance displaced by `--@reload` tries its reload response once more
  before it stops. For that moment the heartbeat is missing, so on Windows the CLI rereads it for up to
  0.3 s (`client.REPLACE_GAP`) before it says the bridge is not running;
- a `request.lua` Windows will not delete (a virus scanner holding it) is not run twice: the bridge
  keeps the last request's id in the `reamix/request` ExtState, which an instance started by
  `--@reload` sees too.

A request is Lua code with headers in the first lines:

| Header | What the bridge does |
|---|---|
| `--@id <id>` | returns it in the response, so the CLI doesn't take someone else's response |
| `--@project <folder>` | refuses if the active project does not lie in this folder (or above it) |
| `--@undo <description>` | wraps the code in an undo block "reamix: description"; on error, rolls it back and leaves nothing in redo that would bring it back (`rx.drop_last`) |
| `--@snap <folder>` | snapshots the track state into `<folder>/before` and `<folder>/after` |
| `--@reload` | runs the bridge's own file anew instead of the code: the new instance displaces this one (version 4) |

Response: `{id, ok, result | error, rolled_back, snap_before, snap_after, warnings, project, rev, ms}`.
`warnings` — what `lib.lua` wants to say besides the result (`rx.warnings`); the CLI prints
them to stderr as "warning: …" lines.
`rev` — REAPER's project change counter: it shows whether anything changed between requests.

Every 2 seconds the bridge writes `.ipc/alive.json` (`version`, `file`, project, `rev`, time) — this is how the CLI tells
"bridge is not running" apart from "REAPER is busy". A request the bridge hasn't picked up by the timeout is deleted by the CLI;
one left over from a previous run is deleted by the bridge on startup. A stale edit will not run.

The bridge script runs on REAPER's main thread: during a render and while modal dialogs are open it
doesn't respond, and the CLI waits until the timeout. A request the bridge took but did not answer in
time raises `client.BridgeBusy` (a `BridgeError`): REAPER may still be running it.

### Request environment (bridge version 5)

Request code runs in a whitelist built once when the bridge starts, copied afresh for every request
(`request_env` in `reamix_bridge.lua`): `rx`, `json`, `A`; `reaper` — a copy of the API table without
`ExecProcess`, `CF_ShellExecute`, `BR_Win32_ShellExecute`, `AddRemoveReaScript` and any name with
"Exec" or "Shell" in it; `math`, `string`, `table`, `utf8`, `coroutine` (copies); the base functions
(`pairs` … `print`, `pcall`, `setmetatable`, `getmetatable`, `raw*`); `os` with `time`, `clock`, `date`,
`difftime` only; `load` that takes text only and always loads into the same environment; `_G` — the
environment itself. There is no `io`, `os.execute`, `debug`, `package`/`require`, `dofile`/`loadfile`.
Globals a request sets, and library functions it replaces, do not reach the next request. `lib.lua` and
`import.lua` are loaded by the bridge with the full environment: they read and write files.

This is not a sandbox. It takes away the obvious path from a request to a shell, but the REAPER API
itself writes files (a project saved or rendered anywhere), runs any action — including scripts the
user has registered — and `rx.*` functions write files where they are told. `reamix do` and `reamix eval`
still run arbitrary Lua in REAPER; what protects the user is that Claude Code asks before running them
(see "Claude Code permissions").

Only one bridge instance works at a time: each new one writes its mark into the `reamix/instance`
ExtState, and an instance whose mark is gone stops at its next tick. That is how `--@reload`, a
bridge started by hand and setup's handover replace a running bridge without restarting REAPER.
Requests reach `import.lua` through `rx.import()`; `lib.lua` finds it next to itself.

## Runtime home and setup

An installed plugin lives in Claude Code's cache, in a folder that changes with every version,
while REAPER's startup line needs a path that stays put. So everything that runs lives in
`~/.reamix/` (next to the user data):

| Path | What |
|---|---|
| `bridge/` | the copy of `bridge/*.lua` REAPER runs, and `.manifest.json` — the version and sha256 of each file |
| `.ipc/` | the exchange folder |
| `venv/` | the plugin's Python environment, one for all its versions (a checkout keeps its own `.venv`) |

`runtime.sync()` runs at the start of every request, in `setup`, `reload` and `doctor`: it compares
the files reamix runs from with the manifest and copies what changed (a temporary file + rename,
`reamix_bridge.lua` last, the manifest after it), under the `.ipc/lock` lock. `lib.lua` and `import.lua`
need nothing more — the bridge reads them on every request. A changed `reamix_bridge.lua` restarts a
running bridge (`--@reload`, or running the file as a request for a bridge older than version 4).

`bin/reamix` follows its links to its own folder and finds uv on PATH or in `~/.local/bin`,
`/opt/homebrew/bin`, `/usr/local/bin` (exit code 127 with instructions when there is none). In a git
checkout it runs `uv run` in the repository's `.venv`; in a plugin folder it sets
`UV_PROJECT_ENVIRONMENT=~/.reamix/venv` and `--no-dev`. A folder under `…/plugins/cache/` is never a
checkout, even with `.git` in it.

On Windows the launcher runs in Git Bash (`OSTYPE` msys or cygwin), the shell Claude Code runs commands
in there and the only one reamix supports. It looks for `uv.exe` in `~/.local/bin`, `~/.cargo/bin`,
`~/scoop/shims` and winget's `%LOCALAPPDATA%\Microsoft\WinGet\Links` (`paths.UV_DIRS` for `doctor`), takes
the home folder from `USERPROFILE` (where Python's `Path.home()` is, whatever `HOME` says), hands uv
Windows paths (`cygpath -w`) and sets `MSYS2_ARG_CONV_EXCL='*'` and `MSYS_NO_PATHCONV=1`: otherwise Git
Bash would rewrite any argument that looks like a path, Lua code for `reamix do` that starts with `/`
among them. So the CLI converts its path arguments itself: every argparse argument that is a path has
`type=compat.native_path` (`@file` of Lua code: `cli.code_arg`), which turns `/c/Users/…` (what `~` and
`$PWD` expand to) into `C:\Users\…` and asks `cygpath -w` for other mounts (`/tmp`); a test checks that
every argument whose help names a path, file or folder has it. `PYTHONUTF8=1` keeps Python in UTF-8
whatever the code page.

`reamix setup` (the `/reamix:setup` command; `install` is its old name):
1. stops if there is no REAPER folder;
2. syncs the bridge files;
3. rewrites `Scripts/__startup.lua` in REAPER's resource folder (`paths.REAPER`:
   `~/Library/Application Support/REAPER`, on Windows `%APPDATA%\REAPER`; `REAPER_RESOURCE_PATH` for a
   portable install) atomically: other scripts' lines as they were, plus one line of
   ours that runs `~/.reamix/bridge/reamix_bridge.lua` if the file exists (a reamix removed by hand
   leaves REAPER silent). One function (`cli.reamix_line`) recognises our lines for setup,
   uninstall and doctor: our comment (also the Russian one of older versions) and any line that
   `dofile`s a `…/bridge/reamix_bridge.lua` (either slash; a Windows path in a Lua string comes with
   its backslashes doubled). Lines that run another file are an older install's; they are removed;
4. removes links an older install left: `~/.claude/skills/{reamix,ableton-to-reaper}` and
   `reamix` in `~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin` that point into a reamix folder
   (one with `bridge/reamix_bridge.lua`) or into one that is gone. With the plugin, such skill links
   show each skill twice, and such a command shadows the plugin's (Claude Code adds plugin `bin/`
   at the end of PATH). A checkout keeps links to itself and creates missing ones, as before the plugin.
   On Windows the command goes to `~/.local/bin` or `~/bin` (`paths.BIN_DIRS`). A checkout there links
   its skills with directory junctions (a symlink needs Developer Mode or admin rights, a junction
   does not) and puts the command on PATH as a small marked `#!/bin/sh` script that `exec`s the
   launcher (Git Bash runs an extensionless script by its `#!` line). Setup, uninstall and doctor
   recognise symlinks, junctions and that script alike (`cli.link_target`);
5. user data (preferences template) and the plugin catalog;
6. the bridge: running already — done; an older install's bridge is alive in its own `.ipc` (found
   from the removed startup line) — it is sent `dofile("~/.reamix/bridge/reamix_bridge.lua")`, and the
   new bridge takes over without restarting REAPER; otherwise setup asks to restart (or open) REAPER
   (`pgrep`, on Windows `tasklist`, says which; when neither can tell, it asks to open or restart).

An old install's bridge of version 5 or newer is not asked to run the new file — a request can no
longer `dofile` — so setup asks to restart REAPER instead.

`reamix uninstall` removes the startup line and the links pointing into this reamix (or into folders
that are gone); `--purge` also stops the bridge and removes `bridge/`, `.ipc/` and `venv/`, user data
stays. `--all` is `--purge` plus the user data (`plugins.tsv`, `defaults/`, `preferences.md`) and
reamix's permission rules (`--keep-permissions` leaves those), and then `~/.reamix` itself: a
`.DS_Store`, `Thumbs.db` and `desktop.ini` go with it, any other file stays and is named (reamix does
not delete what it did not make). The order: the bridge is stopped first (its `reamix/instance` ExtState
mark is replaced, a request without `runtime.sync`, so the copy is not written back), then the
settings, the user data, the runtime folders — `venv/` last, a plugin install runs this very command
from it. A file that cannot be removed is named and skipped: the rest still goes, and the command
exits with 1. Windows will not delete the folder a running program comes from, so there `venv/` goes
after the command (`compat.remove_after_exit`): the base interpreter, started detached (`-I -S`, outside
Claude Code's job object where the job allows it, holding none of the command's streams), waits for the
command's process to end, removes `venv/` (retrying for up to 60 s) and then `~/.reamix` if nothing
else is left in it. The command says so and prints the `rm -rf` that finishes the job by hand. Songs
keep their `.reamix`. `/reamix:uninstall` (`commands/uninstall.md`) explains what goes and what stays, asks
about the rules and the data one question at a time and runs the matching command; it has to run
before the plugin is removed, and no reamix command after it — the launcher would create `venv/`
again and any request would sync `bridge/` back. `reamix doctor` starts with a header for bug reports — versions of reamix, the
bridge files, the running bridge, REAPER (on Windows read from `reaper.exe` through PowerShell when the
bridge cannot answer), the system (macOS or Windows), Python and uv, and plugin or checkout with its
commit — and prints paths with `~` instead of the home folder (on Windows in any letter case and with
either slash, doubled backslashes included).

## macOS and Windows

What differs between the systems under the commands lives in `src/reamix/compat.py` (`compat.WINDOWS`):
the file lock, `replace` and `discard` that wait out a file another process holds, UTF-8 standard streams,
`absolute()` (links resolved on macOS; on Windows `abspath`, which keeps a mapped or `subst` drive letter
that `resolve()` would turn into a path REAPER never reports), `relative()` (a relative path with `/` on
every system: what the multitrack scan and layout name, media paths in a built `.rpp` — REAPER on macOS
does not read `..\a.wav` — and the `clean` and `doctor` listings; full paths stay as the system writes
them), `shortcut()` (Cmd+ or Ctrl+ in messages),
folder links (symlinks, or junctions on Windows: `is_link`, `read_link` without the `\\?\` prefix,
`link_dir`, `remove_link`), `writable()` (Windows: a temporary file is tried, `os.access` only reads the
read-only flag), `rmtree()` (read-only files and a file held for a moment), `reaper_running()` (True,
False, or None when there is no `pgrep` or `tasklist` to ask), `reaper_exe()` (the installer's registry
entry or Program Files), `detach()` and `remove_after_exit()`. Paths per system are in `paths.py`.

Every text file is read and written as UTF-8, and the files REAPER reads get `\n` line ends: the
default encoding on Windows is the ANSI code page, which has no `→` or `−`. `tests/test_encoding.py`
finds text I/O without `encoding=` in the code, pytest turns `EncodingWarning` into an error, and CI
runs the tests on `macos-latest` and `windows-latest` (Git Bash) with `PYTHONWARNDEFAULTENCODING=1`. A
Windows-only test runs the real launcher and the command script under Git Bash.

In the bridge (`reaper.GetOS()` starts with "Win"): names are joined to a path with the separator it
already uses, paths are compared case-insensitively with `\` and `/` as one (`rx.same_path`, the
project guard), the bridge opens its files in binary (text mode on Windows would write `\r\n` and
stop reading at a Ctrl-Z byte), a folder is found among its parent's subfolders
(`EnumerateSubdirectories`: Windows does not open a folder as a file), a recording path is absolute
also as `C:\…`, `C:/…`, `\…` or `\\server\…`, and the trim is recognised by its ident with either
slash. `os.remove` takes no folder on Windows: the empty recording folder a render made stays there.

## Claude Code permissions

Claude Code asks before every Bash command. `cli.READ_ONLY` lists the commands that never change the
REAPER project: `status`, `state`, `fx`, `changes`, `snapshot`, `analyze`, `groove`, `phase`, `gain`,
`reference`, `plugins`, `doctor`, `prefs`, `play`, `stop`, `--version` (they read the project, render
into the song's `.reamix`, play and stop, or touch reamix's own data). As rules — `Bash(reamix <name>:*)`:
- `skills/reamix/SKILL.md` has them in `allowed-tools`. That pre-approval holds only for the turn in
  which the skill is loaded;
- `reamix permissions` prints them; `--apply` adds the missing ones to `permissions.allow` in
  `~/.claude/settings.json` (`paths.CLAUDE_SETTINGS`): the file is created if missing, other keys and
  their order stay, the indentation is the file's own, a symlinked file is written at its target, the
  first change saves `settings.json.reamix-backup`; a file that is not valid JSON (or whose
  `permissions.allow` is not a list) is left alone with an explanation and exit code 1;
- `/reamix:setup` explains them after setup and runs `--apply` only if the user says yes;
- `--remove` takes exactly `cli.permission_rules()` out of `permissions.allow` — a rule the user wrote
  for reamix by hand (`Bash(reamix:*)`) stays — with the same care: other keys, their order and the
  file's indentation stay, a missing file or one without reamix's rules is not written, invalid JSON is
  refused; the backup stays. `uninstall --all` does the same.

Everything else asks every time: `do`, `eval`, `undo`, `ab`, `ride`, `trim`, `multitrack`, `import-als`,
`init`, `setup`, `uninstall`, `clean`, `reload`, `permissions --apply` and `--remove`. A test keeps the
skill's `allowed-tools`, `cli.READ_ONLY` and the list in `commands/setup.md` in step. The slash commands
pre-approve what they run, except what changes the user's settings or deletes their data:
`/reamix:setup` leaves `permissions --apply` to a prompt, `/reamix:uninstall` pre-approves only
`reamix permissions` and `reamix uninstall --purge`.

## Three levels of data

| Level | What | When | Command |
|---|---|---|---|
| Skeleton | tracks, folders, volume, pan, plugins in chains, sends, envelopes (counts), markers | every call | `reamix state` |
| Details | plugin parameters, envelope points | targeted request | `reamix fx`, `rx.env_read` |
| Audio | renders and metrics | per task, cached | `reamix analyze` |

Everything is written to disk losslessly; command output gets a compressed view: only the differences
from defaults, formatted parameter values, summaries instead of point lists.

## Snapshots

They live in the song folder, in `.reamix/`:

```
chunks/<sha1>.rtrack     state of one track — REAPER's native chunk (plugins with all their
                         internal state, envelopes, items), keyed by content hash
chunks/<sha1>.params     plugin parameter values of the track in this state: one line per
                         plugin — GUID and numbers in native units ("~" — parameter under
                         an active envelope); a track without plugins has no such file
snapshots/<time>-<N>-<kind>.json   snapshot contents: track → chunk hash, plus the skeleton
edits.tsv                edit log: "after" snapshot, description, "before" snapshot, rev
.lock                    taken while a snapshot is stored or the store is pruned
```

Snapshot kind: `before` and `after` (around `reamix do` and `reamix undo`), `manual` (`reamix snapshot`;
with a label it is a named snapshot, as the skill's stage snapshots are), `check` (`reamix changes`),
`analysis` (`reamix analyze`, the cache key). Identical states are stored once: an edit to one track
adds one chunk. If `rev` hasn't moved since the last "after" snapshot, no "before" snapshot
is taken — the previous one serves as it. `<N>` orders snapshots taken in the same second: it is
the last snapshot's number plus one (not the count, which pruning lowers).

A snapshot JSON carries the whole skeleton, so it grows with the track count: about 0.6 KB per track
(5.8 KB for 9 tracks and the master). An edit adds one or two of them and the chunks of the tracks it
changed — measured live, 8 KB per edit on that song, 6 KB per `reamix undo`. A changed track is stored
whole, its plugin state included: an edit to a track with a sampler stores the sampler's state again.

`store.prune(data, keep)` (`reamix clean --snapshots [--keep N]`, default `cli.SNAPSHOTS_KEPT` = 20) keeps
named snapshots; the newest `keep` "after" snapshots (an undo's count) with the snapshot right before
each — the state the edit was compared with, its "before" or whatever served as one; the latest
snapshot, which `reamix changes` and the next edit compare with; files it cannot read. The rest go,
then every chunk (`.rtrack` and `.params`) no remaining snapshot refers to. `edits.tsv` is not touched:
lines of removed snapshots keep their ids. Pruning and storing take `.lock`, so pruning never takes a
chunk a snapshot being written is about to use. Undo and `ab` don't read snapshots (they go through
REAPER's undo history); returning a track to a stage uses the stage's named snapshot and its chunks,
which stay.

`store.diff` compares two snapshots: skeleton changes line by line, per track. Plugin state
in a chunk is opaque, so moved parameters are found via the `.params` files
(`store.param_moves`), and their names and "was → now" display values come from the live plugin
(`rx.params_describe`, display value for a given value — the parameter is not touched):
`fx 2 ReaComp: Attack 15.0 ms → 30.0 ms`, at most six parameters per plugin. This shows both
our own edits and what the user tweaked themselves. Parameters under automation are not
compared; meters that a plugin exposes as parameters do get into the list — they
really do move. If neither the skeleton nor the parameters changed but the chunk hash differs —
"internal state" (envelope points, items, plugin state outside the parameters).

## Render and analysis

`reamix analyze` → `rx.render` → `analysis.analyze`:

1. **Render** uses REAPER's standard render (action 42230) with temporarily swapped
   project settings: WAV 32-bit float, no tail and no normalization, at the project's sample rate when the
   project forces one, otherwise at the rate most of its audio files have (REAPER's "project rate" would be
   the audio device's, 44.1 kHz while it is closed). A project built from a multitrack forces the stems' rate.
   The mix is one pass, stems of the selected tracks (post-FX and post-fader) — a second one.
   Render settings and track selection are restored as they were. Solo is cleared for the duration
   of the render and then restored: it's a listening state, and with it the "mix" would consist only of the
   soloed tracks, and the stems of the others would be empty. Before rendering, all media
   is put online: while REAPER is inactive it keeps sources offline
   (the "Set media items offline when application is not active" setting), and the render comes out empty.
2. **Metrics** for each file: integrated loudness and LRA (BS.1770 / EBU 3342), momentary
   and short-term series at 0.1 s steps, true peak (×4), crest, stereo correlation and width,
   correlation below 120 Hz, levels in 9 bands and in 30 third-octave bands, loudness per region.
   Band levels are RMS in dBFS.
3. **Masking** is directional: a stem is "masked" if, in the bands that matter to it
   (within 12 dB of its loudest one), another stem is at most 6 dB quieter for more than
   40% of the time. A folder and its tracks, or a send and its destination, are not compared with each other.
   A track's stem is taken before the bus it feeds (a folder or a receiving track instead of
   the master), so before comparison the bus faders and send levels
   on the way to the master are added to it (`cli.bus_gains`); processing and automation on buses are not taken into account.

```
.reamix/renders/<run>/    mix.wav, stem-NN.wav — cache, the last two sets are kept
.reamix/analysis/<run>/   report.json (all metrics), series.npz (loudness series and
                          third-octave spectrogram of each file)
```

Commands that render (`analyze`, `ride`, `phase`, `gain`, `trim`, `groove`) run inside
`cli.rendering`: if the command fails, the folders it created in `renders/`, `analysis/` and `groove/`
are removed; either way `renders/` is pruned to the latest two sets. When the bridge took the request
but did not answer in time (`BridgeBusy`), or the command was interrupted, the new folder stays — REAPER
may still be rendering into it — and the next command's pruning removes it. `reference` converts the
reference in a temporary folder that goes away by itself.

`reamix clean [--dry-run]` removes the caches from the song's `.reamix` (next to the `.rpp`): `renders/`,
`analysis/`, `groove/`, `reference/`, and prints what it removed and how much it freed. Snapshots,
chunks, `edits.tsv`, `multitrack/`, `import/` (with its `chains/`) and `rides/` stay. `--snapshots [--keep N]`
prunes the snapshots instead (see "Snapshots"), `--all` does both. `reamix doctor` run in a song
folder shows the size of its `.reamix`, split into renders and caches and snapshots (`snapshots/` and
`chunks/`), and above 1 GB the `clean` that frees the most: `--all` when each part would free at least
a tenth of that, otherwise plain `clean` or `--snapshots` (a dry run of the prune with the default).

Problems are tied to project time: places above 0 dBFS in the mix (how many, and the
strongest ones) and ranges where at least half of the bands in the frequency range are masked (the three longest).

Cache: the key is the track state hashes + the track list + the range. Rendering itself changes the internal
state of some plugins, so two keys are written to the report — before the render and after it.
By default, top-level tracks are analyzed: a stem weighs about 23 MB per minute.

## Before/after comparison

`reamix ab` toggles the last edit via REAPER's undo/redo: instantly, exactly and without
reloading plugins. In the "before" state the edit sits in redo, and any new entry in the
history would destroy it. So the bridge remembers which edit is being auditioned (ExtState `preview`)
and rejects edits and scratch actions until a verdict is given: `ab after` or `undo`.
`reamix play` sets the loop bounds to a range and starts playback; this creates no entries
in the undo history.

## Routing

`rx.folder` — a new parent track above the given tracks (`ReorderSelectedTracks`); `rx.bus` — a track
the tracks send to, with its master output disabled. `rx.sidechain(src, dst, fx)`
expands `dst` to four channels and sends `src` to channels 3/4 pre-fader. In plugins with
four inputs, pins 3/4 already read those channels; what remains is to enable the external input in the
plugin itself — for Cockos plugins the function does it itself (`SignIn` = 2/1084), for the others it
returns candidate parameters. In the skeleton such a send is marked `sidechain`.

## Volume riding

`reamix ride`: stem render → momentary loudness series (0.4 s window, 0.1 s step) → correction
toward the median of the sounding frames, limited by `--max` and smoothed by `--smooth` → thinning
(Ramer–Douglas–Peucker, tolerance 0.25 dB) → TSV in `.reamix/rides/` → `rx.env_write` with
`add = true` in one undo block → re-render and the loudness spread before and after.
The points go from Python to Lua via a file, bypassing Claude. Frames more than 30 LU below the maximum count
as silence: the correction there is zero, so the noise between phrases is not raised. `add = true` adds
the correction to the existing curve, keeping its points.

With `--vs-mix` the goal is different: a constant distance between the track and the rest of the mix. The rest
of the mix is a render with the track muted inside `rx.scratch`; it doesn't change when the track is edited,
so it is rendered once.

## Scratch actions

`rx.scratch(fn)` runs a temporary change (a track muted or its plugins bypassed for a render) and leaves
no trace in the project or the undo history, the user's redo included. `fn` gets `set(track, key, value)` for
track properties, which `rx.scratch` puts back afterwards; anything else `fn` puts back itself. The block is
closed with flags 0: REAPER then makes an undo point only from changes that notify its undo system, and track
properties, render settings and selection do not. Bypassing a plugin, writing a parameter, adding or deleting a
plugin or a track do, even when put back: such a point is dropped by `rx.drop_last` — undone, and the redo
entry that would replay it replaced by an undone point that only changes a hidden key on the master track
(`P_EXT:reamix_mark`). REAPER cannot delete a history entry, so that harmless redo entry and the loss of the
user's redo are the price. Measured live in REAPER 7.84: docs/CURRENT.md, "Undo and redo".

## Gain staging

`reamix gain` and `reamix trim` (gain staging): pre-fader stems (`rx.render` with `prefader`);
plugins are bypassed only for the duration of the render, inside `rx.scratch`. `trim` bypasses the whole
chain through the track's FX bypass (`I_FXEN`): no undo point at all. `gain` — one render per
chain stage: the input (the chain bypassed the same way), then after each active plugin, taken from the end
of the chain with one more plugin bypassed each time; a chain with one active plugin needs no plugin
bypassed. The renders are deleted once measured. `trim` — one render of all
source tracks with plugins bypassed; buses — each in a separate pass, because
their input receives the sound of other tracks already after those tracks' plugins. Level (`analysis.level`) —
mean square in 0.4 s windows on the louder channel, gated as in BS.1770, without
K-weighting, on the VU scale (a sine with a −18 dBFS peak → −18). The trim correction is the smaller of
"−18 − mean" and "−6 − peak".

## Groove

`reamix groove` (`groove.py`): track stems for the range with a 0.25 s pre-roll → attacks → nearest
grid line → offset in ms. The bridge provides the grid (`rx.grid`): lines from the start of each bar
following REAPER's tempo map (`TimeMap_GetMeasureInfo`, `TimeMap2_QNToTime`), and for each line its step
number within the bar and the beat length; the position in the bar ("beats", "1/8", "1/16", triplets) is computed by the CLI in
units of 1/24 of a quarter note.

Attack: the signal goes through a first-order high-pass filter (1 kHz, one direction — the click
is emphasized and not smeared backwards) → an envelope "maximum over the last 15 ms" (the front stays in place,
the period of a low note is smoothed out) → a twofold rise within 30 ms → the moment the envelope has covered 30 %
of the way from the level before the hit to the peak. The 10–90 % rise time is the "attack" column. Hits more than 15 dB
quieter than the strong ones (95th percentile) are discarded: bleed.

Statistics: the median offset at each position in the bar; "mean" — these medians weighted
by the number of hits; "spread" — half of the 16–84 % interval around the median of the hit's own position, so
swing doesn't count as unevenness. Swing — the position of the weak note in a pair, in percent. A spread
greater than 0.2 of a grid step means the part isn't tied to the grid. With `--anchor`, instead of the grid — the nearest
hit of the anchor track within ±60 ms.

Shifting a track — the track's "Media playback offset" (`I_PLAY_OFFSET_FLAG`, `D_PLAY_OFFSET`) via
`rx.track_set(track, {offset_ms = …})`: the items stay in place, the shift goes into the render and is visible in the
skeleton and in snapshot comparison. It affects the track's own items — on a folder it shifts
nothing, so `rx.track_set` refuses there. The report with every hit is
`.reamix/groove/<run>/report.json`.

## Phase between tracks

`reamix phase`: track stems → cross-correlation within a ±20 ms window (on the signal below 2 kHz).
Returns the correlation as is, the best offset and the correlation at it, the sign (polarity) and
"low end in the sum" — the level of the sum below 200 Hz relative to the sum of the powers: +3 dB in phase,
0 for independent signals, negative when they cancel.

## Comparison with a reference

`reamix reference <file>`: ffmpeg converts a file of any format to float WAV, and the same metrics
as for the mix are applied to it. Bands are compared relative to the overall level
of each file. Reference metrics are cached in `.reamix/reference/`.
Section against section: `--region` / `--range` select the analysis of that range of the mix (it must already
have been run), `--ref-range` cuts a range out of the reference (ffmpeg `-ss … -to …`). If the lengths of
what is being compared differ by more than a factor of two, the command says so.

## Plugin parameters

Third-party plugins expose parameters as 0..1 plus the text they themselves use to display the value.
Only the plugin knows the scale, so a value "as on screen" is set by search:
`rx.fx_set(..., {fmt = '2.5 kHz'})` bisects the 0..1 interval until the plugin's display value
matches the target. The target and the display values are brought to one scale (kHz → Hz, ms → s).
The display value is rounded, and the target covers a whole segment of the scale — the search finds both edges of it and
settles in the middle: at an edge the real value would be off by half a rounding step.
A target beyond the end of the scale is an error that shows the scale, not a clamp to the end: almost always it's the wrong
unit. A number without a unit is read both in the scale's units (12 on a ms scale — 12 ms, 8 on the scale
"3 KCS … 16 KCS" — 8 kHz) and in base units (5000 on a kHz scale — 5000 Hz); the reading that
lies on the scale is taken. If both fit and the ends of the scale are in different units (ms turn into
seconds), it's an error: the caller names the unit.
The display value is obtained via `TrackFX_FormatParamValueNormalized` — the plugin answers how it would display
a value, and the parameter itself is not touched; this works in VST, VST3, AU, CLAP and JS.

Switches ("Bell", "External Input") are set by name: `{text = 'Low Cut'}` walks the
range in 401 steps, collects the distinct display values and sets the middle of the wanted option.

After writing, `set_norm` checks two things. First, that the plugin accepted the value: CLAP plugins
apply changes in the audio stream, with a delay of a few milliseconds, and with the audio device closed
they don't apply them at all. Second, that the value reached the plugin state that
the project and the undo point will save (`settle`): Waves shows the new value right away, but carries it into
the state with the next audio block (VST3 — about 4 ms, AU — about 12). If the
undo block is closed earlier, REAPER doesn't see the change: there is no undo point, the "after" snapshot
is empty, and the edit sticks to the next one — and undo removes the wrong thing. The state is read via
`vst_chunk` / `clap_chunk`, for AU — via the track chunk; for JS there is nothing to wait for.
In the background REAPER keeps the audio device closed, so for both checks it is opened —
once per request; the bridge closes it at the end of the request (`rx.release`, before the undo block
is closed). The first-version bridge doesn't call `rx.release`: `lib.lua` recognizes the new bridge by the
third argument and, with the old one, closes the device right after writing.
A parameter that never reaches the state within 0.25 s (in Waves NLS — the VCA group knobs shared between instances)
produces a warning in the response, not an error: there is nothing to roll back.

Reading parameters: `reamix fx` shows only those that differ from the defaults
(for Pro-Q 4 — 4 lines instead of 740). The REAPER API doesn't expose defaults, so
`rx.fx_defaults` once creates a clean instance of the plugin on a temporary track ("reamix temp",
tag `P_EXT:reamix_temp`) in its own undo block: adding a plugin always makes an undo point. It is removed not by
`rx.fx_defaults` but by `rx.temp_cleanup` in the next request, which the CLI sends a second later: the block at
the top of the history is dropped (`rx.drop_last`), so neither undo nor redo brings the track back. At the start of every request the bridge removes forgotten temporary tracks older than 2 s.
The result is cached in `~/.reamix/defaults/` — one file per plugin, shared by all projects.

## Envelopes

Built-in track envelopes (volume, pan, mute) always exist in REAPER but are disabled;
`rx.envelope(..., create)` enables and shows them. A plugin parameter envelope is created by
`GetFXEnvelope`. Volume values are stored on the fader scale — `rx.env_read` and
`rx.env_write` convert via `ScaleFromEnvelopeMode` / `ScaleToEnvelopeMode`.
When a volume envelope is enabled, REAPER moves the fader level into it, and the fader
becomes a trim on top of the envelope.

## Plugin catalog

The catalog, parameter defaults and preferences are user data; they live in `~/.reamix/`
(`REAMIX_DATA`), not in the plugin folder: everyone has their own plugins.

`reamix plugins scan` reads the lists REAPER itself builds when scanning plugin
folders and checks them against the files in the plugin folders (`plugins.plugin_folders`): on macOS
`/Library/Audio/Plug-Ins` and `~/Library/Audio/Plug-Ins`; on Windows VST3 and CLAP in Common Files and
in `%LOCALAPPDATA%\Programs\Common`, `CLAP_PATH`, the usual VST2 folders, the folders set in REAPER's
preferences (`vstpath64`, `vstpath` and the like in `reaper.ini`, split on `;`, `%VAR%` expanded) and
REAPER's own `Plugins\FX` and `UserPlugins\FX`; file names in any letter case there. REAPER's own plugins
live inside REAPER and are not checked against the disk: on macOS they are `.dylib` files, on Windows
`.dll` files like any VST2, told apart by the vendor Cockos (`plugins.builtin`). On Windows any file
REAPER's VST list mentions counts as seen by REAPER: VST folders hold the plugins' helper `.dll` files
too. One plugin in several formats is one line, with the preference VST3 → VST → CLAP → AU (no AU on
Windows).
Categories come from `reaper-fxtags.ini`, the "recently used" mark — from `reaper-recentfx.ini`.
The `add` column is the string for `rx.fx_add`.

## Project from a multitrack

`reamix multitrack` is the main way to start a song. Scanning the folder with track files gives
a table of measurements and a draft layout; Claude edits the layout together with the user;
`--build` writes `reaper/<name>.rpp` as text (`rpp.py`), without the bridge. Tempo, time signature and regions
are taken from the `.als` if there is one in the folder. The session is open in the song folder, the project is in
`reaper/`: `cli.track_dir` substitutes that folder into the foreign-project guard.
Details — [features/multitrack.md](features/multitrack.md).

## Import from Ableton

`reamix import-als` reads the `.als` (gzipped XML) and writes the `.rpp` as text: tracks, folders,
items, sends, mixer envelopes and tempo don't need the bridge. Plugin blocks are built by a live
REAPER (`bridge/import.lua`): in an empty workbench tab, on a temporary track, the plugins receive
their state from Ableton and their parameter automation, and the finished `<FXCHAIN` goes to a file and
is inserted into the same `.rpp`. At the end the project is opened in place of the workbench and saved.

Here the bridge works without the folder guard: the workbench is an unnamed project. Instead, the tab
is tagged, and every request checks the tag. The "Ableton → REAPER" mapping, the structure of
both formats and the list of what is not verified — [features/ableton-import.md](features/ableton-import.md).

## Documentation in the song folder

`reamix init` puts `CLAUDE.md` and `docs/` (CURRENT, DECISIONS, architecture) into the song folder.
Only what isn't in REAPER goes there: the vision, taste, reasons, rejected attempts.
Levels, parameters and chains are read live via the bridge and are not duplicated in the documentation.
