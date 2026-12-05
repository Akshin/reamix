# reamix

Mix music in REAPER with Claude Code. Claude reads your project, adds plugins, sets parameters,
draws automation, renders and measures the result: loudness, peaks, spectrum, stereo, masking,
groove. You listen and decide. Every edit is one undo step.

For musicians and producers who mix in REAPER (or want to) and would like a mixing assistant
that does the technical work and keeps notes, while the decisions stay with their ears.

**Status: beta.** Runs on macOS, tested by a handful of people. Windows support is new (0.3.0) and
has not been tested on a real Windows machine yet: see [Limitations](#limitations).

<!-- demo: docs/demo.gif -->
*Demo coming soon.*

## Contents

- [Requirements](#requirements)
- [Install](#install)
- [Your first song](#your-first-song)
- [How a mix goes](#how-a-mix-goes)
- [An existing REAPER project](#an-existing-reaper-project)
- [Importing an Ableton project](#importing-an-ableton-project)
- [Commands](#commands)
- [Where things live](#where-things-live)
- [Privacy](#privacy)
- [Permissions and safety](#permissions-and-safety)
- [Limitations](#limitations)
- [Updating](#updating)
- [Uninstalling](#uninstalling)
- [Moving from the old `git clone` install](#moving-from-the-old-git-clone-install)
- [Troubleshooting](#troubleshooting)
- [Development](#development)

## Requirements

- **macOS**, or **Windows** (new, not yet tested on a real machine)
- **REAPER 7** or newer, opened at least once
- **Claude Code** with a Claude subscription: the Code tab of the Claude desktop app, or the
  `claude` command line tool. On Windows Claude Code needs
  [Git for Windows](https://git-scm.com/downloads/win) and runs commands in its Git Bash; that is
  the only shell reamix supports there
- **[uv](https://docs.astral.sh/uv/)**: runs reamix's Python. Setup offers to install it if it
  is missing (Homebrew or the official installer on macOS, winget or the PowerShell installer on
  Windows). Python itself is not needed: the first run downloads Python and the analysis
  libraries, about 110 MB, into `~/.reamix/venv`
- **ffmpeg** (optional): only for comparing your mix with reference tracks (`brew install ffmpeg`;
  on Windows `winget install --id=Gyan.FFmpeg -e`)

`~` is your home folder: `/Users/<you>` on macOS, `C:\Users\<you>` on Windows.

## Install

reamix is a Claude Code plugin. This repository is both the plugin and its marketplace.

**In the Claude desktop app:** open the Code tab, click **+** next to the prompt box →
**Add plugins** (or **Plugins**) → **Browse plugins**, add the marketplace `Akshin/reamix`, then
install `reamix`.

**From a terminal:**

```bash
claude plugin marketplace add Akshin/reamix
claude plugin install reamix@reamix
```

On Claude Code 2.1.275 or later this also works in one step:
`claude plugin install reamix --marketplace Akshin/reamix`.

**Then set it up.** In a Claude Code session (any folder) run:

```
/reamix:setup
```

To get new versions by themselves, turn on auto-update once: `/plugin` → **Marketplaces** →
`reamix` → enable auto-update ([Updating](#updating)).

Claude explains what setup changes and waits for your yes:

- adds one line to REAPER's startup script,
  `~/Library/Application Support/REAPER/Scripts/__startup.lua` (on Windows
  `%APPDATA%\REAPER\Scripts\__startup.lua`), so the reamix bridge starts with REAPER. Other lines in
  that file stay as they are;
- creates `~/.reamix`: a copy of the bridge, the folder it exchanges requests through, the
  Python environment, your plugin catalog and preferences;
- moves over an old `git clone` install, if you had one
  ([see below](#moving-from-the-old-git-clone-install));
- optionally, and only if you say yes: lets reamix's read-only commands run without a prompt
  ([Permissions and safety](#permissions-and-safety)).

Restart (or open) REAPER if setup asks you to. Check everything with `/reamix:doctor`.

The `reamix` command is on PATH only inside Claude Code sessions. You don't type it in a
terminal: Claude runs it, or you ask Claude to ("run reamix doctor").

## Your first song

1. Put the multitrack (the tracks' audio files, subfolders are fine) into a folder of its own.
   If an Ableton project (`.als`) lies next to them, tempo, time signature and sections are
   taken from it.
2. Open Claude Code in that folder and say **"build the project"**. REAPER can stay closed: it
   is started with the new project. If REAPER is open with another project, open an empty tab
   first (File → New project tab).
3. Claude inspects the files, asks for the tempo if there is nowhere to take it from, lays the
   tracks out by buses (drums, bass, guitars, vocals…) and builds the project in `reaper/`.
4. Write "mix it" or `/reamix:mix`: [questions, an automatic mix to the end, listening rounds](#how-a-mix-goes).

Claude applies each edit right away and tells you what to listen for. You answer "keep" or
"undo". You can also compare by ear yourself: Cmd+Z and Cmd+Shift+Z in REAPER (Ctrl+Z and
Ctrl+Shift+Z on Windows).

In the first session Claude creates `CLAUDE.md` and `docs/` in the song folder. The vision of
the mix and the decisions taken and rejected go there. That is how a new chat knows what
happened before.

## How a mix goes

The mix starts when you ask for it: write "mix it" (in any words, in your language) or run
`/reamix:mix`. Until then Claude only builds the project and does what you ask.

1. **Before the mix.** Claude analyses the tracks on its own, then asks five to ten questions with
   answer options: what matters most, the vocal, the character, loudness, and whatever the analysis
   raised (a snare behind the beat, a track that looks like a mistake). Then it asks you to tell the
   song in your own words and to drop one to three reference songs into the chat (or into
   `references/`). It also asks once to allow reamix's edits in this song folder, so the mix doesn't
   stop for a confirmation at every edit (`reamix permissions --song`; every edit stays one undo step).
2. **Automatic mix.** Your reply starts it, and it runs to the end without questions: phase and
   alignment, groove, gain staging, balance and panning, tone and dynamics, space, automation by
   section, a check against the references and in mono, and a premaster with headroom (master peaks
   around −6 dBFS, no limiter on the master). It writes a line per step; you can watch or leave.
   It ends with a report: what it did, what it decided for you, where to listen first.
3. **Listening rounds.** You listen and say what you don't like: "the vocal drowns in the chorus",
   "the low end is muddy". Claude finds the likely cause, makes one move, and you listen again — as
   many rounds as you want. Mastering only if you ask.

## An existing REAPER project

Open the project in REAPER, open Claude Code in the project's folder (the one with the `.rpp`)
and ask to start mixing. Claude works out where the song is from the project and the notes, tells
you, and continues from there.

reamix commands work with the project in REAPER's active tab, and refuse if it lies outside the
folder Claude Code is open in. That keeps an edit from landing in the wrong project.

## Importing an Ableton project

If you only need to mix the song, exporting the tracks from Ableton and starting from the
multitrack is simpler and more accurate. Import the `.als` when you need its live plugins, clips
and MIDI in REAPER:

1. In REAPER, save open projects and open an empty tab (File → New project tab). Plugins are
   loaded into this REAPER, and one that crashes would take unsaved work with it.
2. Open Claude Code in the Ableton project folder and say **"move this project to REAPER"**.

Claude runs `reamix import-als`, and a `reaper/` folder appears next to the `.als`: tracks,
groups, warped clips, MIDI, plugins with their settings, automation. Samples are not copied:
both projects read the same files. Ableton's own devices (EQ Eight, Echo, Simpler and others)
don't exist in REAPER and are not carried over; freeze such a track in Ableton and the import
takes its audio. Claude tells you what came across exactly, approximately, or not at all.
Details: [docs/features/ableton-import.md](docs/features/ableton-import.md).

## Commands

Claude runs these; you don't need to learn them. They are here so you know what a permission
prompt is about.

| Command | What it does |
|---|---|
| `reamix multitrack [--build]` | inspect a multitrack folder; with `--build`, build the REAPER project by the layout |
| `reamix state` | project skeleton: tracks, levels, plugins, sends, envelopes, markers |
| `reamix fx <track> [plugin]` | a track's plugin chain; a plugin's parameters that differ from its defaults |
| `reamix do "<description>" '<lua>'` | an edit: one undo block, rolled back on error, snapshots before and after |
| `reamix eval '<lua>'` | run Lua in REAPER without an undo block |
| `reamix undo` | undo the last edit made through reamix; `--any` — whatever is last in REAPER's history (Cmd+Z) |
| `reamix redo` | bring back what the last undo took away (Cmd+Shift+Z) |
| `reamix ab [before\|after]` | toggle the last edit before / after; with `--region`, loop that section |
| `reamix play` / `reamix stop` | playback; a region or range plays in a loop |
| `reamix changes` | what changed since last time, including your own tweaks |
| `reamix snapshot [label]` | save the full state of the tracks |
| `reamix analyze` | render the mix and stems: loudness, peaks, spectrum, stereo, masking, with timestamps |
| `reamix ride <track> [--vs-mix]` | level a track with a volume envelope, on its own or against the rest of the mix |
| `reamix groove [tracks]` | how far each track's attacks land ahead of or behind the grid, in ms; swing, evenness |
| `reamix phase <track> <track>` | phase between tracks of one source |
| `reamix trim [tracks]` | gain staging: a trim as the first plugin brings the track to the plugins' working level |
| `reamix gain <track>` | the track's level after each plugin: which one moved the loudness |
| `reamix reference [file]` | compare the mix with a reference, whole or section against section (needs ffmpeg) |
| `reamix plugins find <words>` | search the catalog of your installed plugins by name or by task and sound (`comp.vocal clean`); `reamix plugins scan` rebuilds it |
| `reamix plugins card <name>` | a plugin's card: what it is, its main controls, starting points and where it is easy to go wrong (stock REAPER plugins for now) |
| `reamix prefs` | your mixing preferences, shared by all songs |
| `reamix import-als <file.als>` | move an Ableton Live project into a REAPER project |
| `reamix init` | create the song notes (`CLAUDE.md`, `docs/`) in the song folder |
| `reamix clean [--dry-run]` | remove renders and caches from the song's `.reamix` (snapshots and the edit log stay) |
| `reamix clean --snapshots [--keep N]` | remove the snapshots of older edits: named ones, the newest 20 edits and the latest state stay |
| `reamix clean --all` | both: renders, caches and the snapshots of older edits (the edit log and song notes stay) |
| `reamix doctor` | check the setup and the connection to REAPER |
| `reamix status` / `reamix reload` | is the bridge alive; restart it |
| `reamix permissions [--apply\|--remove]` | the Claude Code rules for the read-only commands; `--apply` adds them to your settings, `--remove` takes them out |
| `reamix setup` / `reamix uninstall [--purge\|--all]` | set up or remove reamix on this computer ([Uninstalling](#uninstalling)) |

Ranges: `--region <name>`, or `--range` in seconds (`16-32`) or minutes (`1:04-1:36`). Full list:
`reamix --help`. Claude's reference: [skills/reamix/SKILL.md](skills/reamix/SKILL.md).

## Where things live

| Place | What |
|---|---|
| `~/.reamix/` | `bridge/` (the copy REAPER runs), `.ipc/` (request exchange), `venv/` (Python), `plugins.tsv` (your plugin catalog), `defaults/` (plugin defaults), `preferences.md` (how you like to mix) |
| `REAPER/Scripts/__startup.lua` | one line that starts the bridge |
| `~/.claude/settings.json` | rules for the read-only commands, only if you allowed them (`reamix permissions --remove` takes them out) |
| `<song>/CLAUDE.md`, `<song>/docs/` | the song notes: the answers, decisions, where the mix is |
| `<song>/reaper/` | the REAPER project built from the multitrack |
| `<song>/references/` | reference tracks: put them here and Claude compares the mix with them |
| `.reamix/` next to the REAPER project | snapshots, edit log, renders, analysis reports |

A snapshot holds the full state of every track in REAPER's own format, so any track can be
brought back to an earlier state even when undo no longer reaches it.

**Disk usage.** `/reamix:doctor` in a Claude Code session opened in a song folder shows how big the
song's `.reamix` is, how much of it is renders and caches and how much is snapshots, and above 1 GB
which `reamix clean` frees the most:

- **Renders and caches** take most of the space: about 23 MB per minute per stem. The two latest
  sets are kept; `reamix clean` removes them, and commands render again when they need to.
- **Snapshots** grow with every edit: each edit adds a snapshot (two when the project changed since
  the last one) and the states of the tracks it changed. On a 10-track song that is about 8 KB per edit; a
  bigger song costs more per edit, and so does a track whose plugin keeps a large state (a sampler),
  since its whole state is stored again. `reamix clean --snapshots` removes the snapshots of older
  edits and keeps named ones (the step snapshots Claude takes, or `reamix snapshot "label"`), the
  newest 20 edits (`--keep N` for another number) and the latest state. `reamix clean --all` does
  both. The edit log and song notes always stay.

## Privacy

- **Audio never leaves your computer.** Renders and analysis run locally; reamix itself makes no
  network connections. The first run downloads Python and libraries through uv.
- **What Claude sees:** the numbers from the analysis, track, plugin and parameter names, the
  project structure, the song notes, and what you tell it. That is part of your Claude Code
  session like anything else Claude reads.
- `reamix doctor` writes `~` instead of your home folder, so its output can go into a bug report.

## Permissions and safety

Claude Code asks before each command Claude runs. reamix splits its commands in two:

- **Never change the project, may run without asking:** `status`, `state`, `fx`, `changes`,
  `snapshot`, `analyze`, `groove`, `phase`, `gain`, `reference`, `plugins`, `prefs`, `doctor`,
  `play`, `stop`, `--version`. The reamix skill pre-approves them, but only in the turn it is
  loaded in. `/reamix:setup` offers to allow them for good (`reamix permissions --apply` adds them
  to `permissions.allow` in `~/.claude/settings.json` and saves a backup the first time). It does
  so only if you say yes.
- **Always ask:** `do` and `eval` (Lua code in REAPER), `undo`, `ab`, `ride` (writes a volume
  envelope), `trim` (adds a plugin), `multitrack` and `import-als` (build a project), `init`
  (writes the song notes), `clean` (deletes renders and caches, or old snapshots), `setup`,
  `uninstall`, `reload`, `permissions --apply` and `--remove`.
- **In one song folder, for the automatic mix:** before a mix starts, Claude offers to run
  `reamix permissions --song`. With your yes it writes into that folder's `.claude/settings.local.json`
  (the git root's, if the folder is in a repository) rules that let `do`, `trim`, `ride`, `undo`,
  `redo`, `ab`, the reading commands, and writing the song notes (`CLAUDE.md`, `docs/`) run without
  asking — so the mix doesn't stop at every edit. Only in that folder; `eval` and the commands that
  build, clean or install still ask. `reamix permissions --song --remove` takes the rules back.

Why the prompt matters: the bridge runs Lua code that Claude writes, inside REAPER. Since bridge
version 5 a request cannot run shell commands or open files directly: `io`, `os.execute`,
`require`, `dofile`, REAPER's process and shell functions are not available to it. **It is not a
sandbox.** The REAPER API can still save or render files anywhere and run any REAPER action,
including scripts you have registered. Read what you approve, especially when a song folder or its
notes came from someone else.

Every edit through `reamix do` is one undo step (Cmd+Z, Ctrl+Z on Windows), rolled back as a whole
if it fails, with snapshots before and after. The bridge reads requests only from files in
`~/.reamix/.ipc`.

**`reamix ab` caveat:** while "before" is on, don't change anything in REAPER by hand. The edit
you are comparing lives in the redo history then, and any new undo entry erases it. reamix blocks
its own edits in that state; `reamix ab after` keeps the edit, `reamix undo` drops it.

## Limitations

- **Claude can't hear.** It sees numbers and what you tell it. Your ears decide.
- **Windows is new.** reamix has not been run on a real Windows machine with REAPER yet (its tests
  run on Windows in CI): expect rough edges there, and please
  [report them](https://github.com/Akshin/reamix/issues/new/choose). Only Git Bash is supported (the
  shell Claude Code uses on Windows). Windows has no AU plugins: the Ableton import carries an AU from
  a project made on a Mac over as its VST3 version.
- **Other systems.** Intel Macs and REAPER under Rosetta are not verified; Linux is not supported.
- **Thresholds are young.** Masking warnings and groove detection were tuned on synthetic signals
  and a few real songs: treat their warnings as hints.
- **The result is a premaster.** Mastering only if you ask, and it depends on ears and room more
  than any other step.
- **Ableton import:** Ableton's own devices and ARA plugins are not carried over.

## Updating

New versions come as releases: the marketplace installs a tagged version, not the latest commit, so an
update is always a finished release. Claude Code doesn't update plugins from third-party marketplaces by default. Turn it on once:
`/plugin` → **Marketplaces** → `reamix` → enable auto-update. Claude Code then checks for a new
version in the background and loads it with the next session (or right away with `/reload-plugins`).

Or update by hand:

```bash
claude plugin marketplace update reamix
claude plugin update reamix@reamix
```

Then restart the Claude Code session. The next reamix command brings the bridge copy in
`~/.reamix` up to date and, if the bridge itself changed, restarts it; REAPER keeps running. The
Python environment is shared between versions. If `/reamix:doctor` reports a problem after an update,
run `/reamix:setup` again.

## Uninstalling

The `reamix` command comes with the plugin, so remove reamix from your computer first and the plugin
after that:

1. In a Claude Code session (any folder), run **`/reamix:uninstall`**. Claude says what will be
   removed and what stays, asks whether to remove the permission rules and whether to delete your
   data, and runs the matching command:

   | Command | Removes |
   |---|---|
   | `reamix uninstall` | the startup line in REAPER (the bridge stops at the next REAPER start) and reamix's skill and command links, if any |
   | `reamix uninstall --purge` | the above, stops the bridge now, and deletes the runtime files in `~/.reamix`: `bridge/`, `.ipc/`, `venv/` |
   | `reamix uninstall --all` | the above, your data in `~/.reamix` (plugin catalog, defaults, `preferences.md`) and the `Bash(reamix …)` rules in `~/.claude/settings.json`: `~/.reamix` is gone. `--keep-permissions` leaves the rules |
   | `reamix permissions --remove` | only reamix's rules in `~/.claude/settings.json`; everything else in the file stays |

   On Windows `venv/` goes a few seconds after the command ends: Windows keeps the folder of a
   running program. If it is still there, the command's output shows how to delete it, and Claude
   does that.

2. Remove the plugin: in the Claude app, the Code tab → plugins (**+** next to the prompt box →
   **Plugins**), or `claude plugin uninstall reamix@reamix` and `claude plugin marketplace remove reamix`.
   Don't run reamix commands in between: each one sets `~/.reamix` up again.

REAPER needs no restart: the bridge is already stopped and REAPER no longer starts it.

What stays, whatever you choose: your songs — their REAPER projects, notes (`CLAUDE.md`, `docs/`) and
`.reamix` folders; REAPER and its other startup lines; uv and the Python it downloaded; and
`~/.claude/settings.json.reamix-backup`, your settings as they were before reamix first changed
them, if `reamix permissions --apply` made one. To free a song's space, delete its `.reamix` folder
(next to the REAPER project, `reaper/.reamix` for a song built from a multitrack; Finder shows hidden
folders with Cmd+Shift+., File Explorer shows it as it is), or, before uninstalling, ask Claude to run
`reamix clean --all` in that song's folder.

## Moving from the old `git clone` install

If you installed reamix earlier with `git clone` and `install.sh`:

1. Install the plugin ([Install](#install)).
2. Run `/reamix:setup`. It replaces the old startup line in REAPER and removes the old install's
   links: the skills in `~/.claude/skills` (otherwise each skill shows up twice) and the `reamix`
   command on PATH (otherwise it shadows the plugin's). Restart REAPER if setup asks.
3. Delete the cloned folder (usually `~/reamix`). Your data in `~/.reamix` and in the songs stays
   and is used as before.

## Troubleshooting

Run `/reamix:doctor`. Its `FAIL` lines and what to do about them (`info` lines are not problems):

| `FAIL` line | What to do |
|---|---|
| REAPER folder not found | Install REAPER and open it once, then `/reamix:setup`. If REAPER keeps its settings elsewhere (a portable install), set `REAPER_RESOURCE_PATH` |
| no bridge autostart in REAPER | `/reamix:setup` |
| bridge autostart is written N times | `/reamix:setup` |
| REAPER autostart runs an old install's bridge | `/reamix:setup` |
| bridge files … are not up to date | `/reamix:setup`; if an error is shown, check that `~/.reamix` is writable |
| an old install's skills are linked … | `/reamix:setup` |
| another reamix comes first on PATH | `/reamix:setup` removes an old install's link; any other `reamix` there, remove yourself |
| no plugin catalog | ask Claude to run `reamix plugins scan` |
| bridge is not running | open REAPER, or restart it after setup |
| REAPER runs an old install's bridge | `/reamix:setup`, then restart REAPER if it asks |
| bridge is running but not responding | REAPER is busy: a dialog is open (often the project settings window) or a render is running. Close the dialog, wait, try again |
| REAPER x.y: verified only on 7 and newer | update REAPER |
| an old bridge version is running | ask Claude to run `reamix reload`, or restart REAPER |

Other messages:

| Message | What to do |
|---|---|
| reamix needs uv | `/reamix:setup` offers to install it |
| `reamix: command not found` in a terminal | expected: the command works inside Claude Code sessions |
| the active project in REAPER is …, but the command was called from … | switch REAPER to this song's project, or open Claude Code in the project's folder |
| `could not remove …` from `reamix uninstall` | the rest was removed. Another program holds that file (on Windows often REAPER): close it, then delete the file or folder named |

Found a bug? [Open an issue](https://github.com/Akshin/reamix/issues/new/choose) with the output of
`/reamix:doctor`. Please don't attach audio.

## Development

```bash
uv run pytest                          # tests
bin/reamix setup                       # development install from this checkout
bin/reamix <command> --any-project     # the CLI from the repository
claude --plugin-dir .                  # load the checkout as a plugin
claude plugin validate .               # check the plugin manifests
```

A checkout runs in its own `.venv`; `bin/reamix setup` links its skills into `~/.claude/skills`
and its command onto PATH, so no plugin install is needed. With those links in place,
`claude --plugin-dir .` shows each skill twice. On Windows, run these in Git Bash: the skills are
linked with directory junctions, and the command is a small script that runs `bin/reamix`.

The bridge and the functions over the project are in `bridge/*.lua`, the CLI in `src/reamix/`.
Tests run the bridge against a fake REAPER API (`tests/fake_reaper.lua`); real REAPER behaviour is
checked only live. CI runs the tests on macOS and Windows. The version lives in `pyproject.toml`;
`.claude-plugin/plugin.json`, `marketplace.json` and `uv.lock` must match it (a test checks).

- [docs/architecture.md](docs/architecture.md): how it works
- [docs/DECISIONS.md](docs/DECISIONS.md): why it works that way
- [docs/CURRENT.md](docs/CURRENT.md): what is done, verified and next
- [docs/features/multitrack.md](docs/features/multitrack.md) ·
  [docs/features/ableton-import.md](docs/features/ableton-import.md)
- [CHANGELOG.md](CHANGELOG.md)

## License

[MIT](LICENSE)
