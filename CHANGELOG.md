# Changelog

All notable changes to reamix. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.0] - 2026-12-05

### Added

- `/reamix:mix`: mix the song in this folder (questions, then the automatic mix), with optional wishes.
- `reamix permissions --song`: allows reamix's edits and the song notes in one song folder (its
  `.claude/settings.local.json`), so the automatic mix doesn't stop at every edit; `--song --remove` takes it back.
- `reamix reference --add <file>…`: copies reference songs (dropped into the chat, or anywhere) into the
  song's `references/` folder.
- Opening a session in a song's folder is enough: the plugin's SessionStart hook tells Claude whether the
  folder is a multitrack without a project or a song with one, and whether reamix is set up. Whatever the
  first message says, Claude sets reamix up if needed (one yes) and builds the project or starts the session.
- `reamix multitrack`: a `SENDS` folder at the bottom of the project with three empty return tracks
  (`Verb Short`, `Verb Long`, `Delay`) for shared reverbs and delays; in the layout, a line without a file
  under `SENDS` is a return track.
- `rx.track_add` gives a track added inside a folder the folder's color.
- `reamix multitrack` without an `.als` estimates the tempo from the drum stems (or the percussive files, or
  all of them) with a confidence: from 50 % the draft layout gets `tempo 124` and a comment saying it came from
  the audio; below that, `tempo ?` with the best guess in the comment, so the user is asked only then. The scan
  also reports when the beats do not land on REAPER's grid (the stems may not start on a bar line). The
  estimate is cached in `scan.json`; an `.als` tempo still wins.

- Plugin cards for 28 stock REAPER plugins (`cards/`): what each plugin is, how it sounds, its main
  controls by exact name, starting points and the places where it is easy to go wrong. Your own cards go
  in `~/.reamix/cards/` and replace a shipped card with the same id.
- `reamix fx <track> <plugin>` prints the plugin's card above its parameters: its traps, starting points
  and the parameters for sidechain, output and meters; a renamed plugin still finds its card. When the
  live plugin's parameter names differ from the ones the card was checked against, it says so.
- `reamix plugins find` also matches card roles, type, color, tone and emulated hardware
  (`reamix plugins find comp.vocal clean`) and shows a card's roles, color and tone on the plugin's line.
- `reamix plugins card <id or words>` shows one card whole.
- `reamix plugins find` shows a plugin once: its channel layouts and formats (Waves' VST3 Mono and Stereo,
  AU (m) and (s)) collapse into one line, the VST3 Stereo one, with the other layouts named.
- Plugin cards for 72 Universal Audio UADx effects (UAD Spark): compressors, EQs, channel strips, tape,
  reverbs, delays, modulation, amps, mic models and the Topline vocal tools, written from UA's manuals and
  checked against the live plugins.
- Plugin cards for 79 Waves plugins (SSL, API, Abbey Road, Renaissance, C6, L4, de-essers, Clarity Vx,
  restoration, reverbs, doublers, saturation, stereo and meters), written from Waves' manuals and checked
  against the live plugins. Mono, Stereo and Mono/Stereo versions of a plugin share one card. Latency in
  the cards of Waves and UA plugins is measured on live instances.
- Plugin cards for iZotope, every version apart (the version is part of the plugin's name): Ozone 9–12,
  Neutron 3–5, Nectar 3–4, RX 7–12 and their module plugins, Trash, Trash 2, Vinyl, Neoverb, Aurora,
  Cascadia, Plasma, Velvet, VocalSynth 2, Tonal Balance Control 2, Insight 2, Stutter Edit 2, Equinox, and
  Exponential Audio's Stratus and Symphony — 228 cards from iZotope's manuals, written without the plugins
  at hand: their parameter names are checked once a plugin is installed (`reamix fx` lists the ones it
  lacks). A card is found under a vendor written longer or shorter ("iZotope, Inc.").
- Plugin cards for every FabFilter plugin: 20 effects (Pro-Q 2/3/4, Pro-C 2/3, Pro-MB, Pro-DS, Pro-G,
  Pro-L, Pro-L 2, Pro-R, Pro-R 2, Saturn, Saturn 2, Timeless 2/3, Volcano 2/3, Simplon, Micro) and the
  synths One, Twin 2 and Twin 3 (the first instrument cards: role `synth`, type `subtractive`), written
  from FabFilter's manuals and checked against the live plugins; their starting points were applied to
  live instances.
  A layout in parentheses (`FabFilter Micro (Mono)`) shares the plugin's card and line in `plugins find`.
- Plugin cards for every third-party plugin installed on the reference machine beyond Waves, UA and
  FabFilter: Soundtoys (23), Kush Audio (20), oeksound, Sly-Fi, Styx Audio, Newfangled Audio, Tone Projects,
  Sage Audio, UnitedPlugins Cyberdrive, XLN Audio DB-30, Serum 2 FX, Waves B360 (one card for its layouts),
  and the instruments: UADx synths and keys, Waves Bass Fingers / Bass Slapper / Clavinet, Serum 2,
  Kontakt 8, Analog Lab V, Addictive Drums 2, Pendulate, Splice. Written from the vendors' manuals and
  checked against the live plugins; their starting points were applied to live instances.
- The `reamix` skill chooses a plugin by the user's preferences and the cards' roles and tones instead of
  falling back to stock plugins, and reads a plugin's card before setting it.
- Plugin-selection guides (`skills/reamix/choosing/`) for compressors, EQ, dynamic EQ and de-essers,
  saturation, reverb, delay, limiters and clippers, transient shapers and gates, width and modulation:
  which kind of processor for which source and problem, starting ranges, what to listen for and the usual
  mistakes, drawn from what mix engineers do in about 240 published professional and amateur mixes. The
  skill reads a guide before choosing a processor of its family and then searches by that kind
  (`reamix plugins find fet`).
- REAPER controls above Claude's prompt: play, stop, undo, redo and A/B of the last edit, with what is
  playing and which edit is heard "before". They show while the bridge runs, come with the plugin, and a
  checkout's `reamix setup` links them (`controls/`).
- `reamix redo` brings back what the last undo took away (Cmd+Shift+Z); while `reamix ab before` is on it is
  the same as `ab after`. `reamix undo --any` undoes whatever is last in REAPER's history, a change made by
  hand too (Cmd+Z). Both keep the snapshots and the edit log in step.

### Changed

- The reamix skill has a "From a complaint to a fix" section: the user's complaint ("the vocal gets lost",
  "the kick has no weight") goes to its likely cause and one first move — the part itself, polarity, level
  and pan before a plugin, then the processing engineers reached for first. Checked against Sound On Sound's
  Mix Rescue fixes on articles it was not written from: the first move matched the engineer's more often,
  and the number of moves per complaint fell from 2.0 to 1.4.
- One automatic mix instead of mixing stages. Claude analyses the tracks, asks five to ten questions
  (what matters most, the vocal, the character, loudness, and what the analysis raised), asks for the song
  in your words and reference files, then mixes to a premaster in one go — no questions, no confirmations —
  and ends with a report of what it did and decided. After that you listen and say what you don't like.
  The mix starts when you ask: write "mix it" in any words, or run `/reamix:mix`.
- `/reamix:setup` ends with a short guide: where to put the tracks, how to start the mix, what to say after.
- Updates come with releases: the marketplace installs a tagged version of reamix, not the latest commit.
- `reamix status` and every command that needs the bridge tell "reamix is not set up" from "REAPER is
  closed": without setup the bridge never starts, and opening REAPER would not help.
- `/reamix:setup` asks once, the permission rules for read-only commands included, and goes on to the song.
- The project from a multitrack is built without waiting for the layout to be approved; Claude shows the
  tree after the build, and a rebuild is free until mixing starts.
- `reamix multitrack` colors a mix bus by its name, the same in every song, in one muted palette running
  warm to cool down the project (DRUMS brick … VOCALS lavender, FX mauve, SENDS slate), not by its place
  in the list; a lone top-level track takes its bus's color too.
- `/reamix:setup` ends by pointing to Claude Code's auto-update switch for the reamix marketplace
  (`/plugin` → Marketplaces → reamix), which Claude Code leaves off for third-party marketplaces.

### Fixed

- `rx.fx_set` with `fmt` on a scale that ends in words (Attack "OFF" then 1–7 on a 1176, "Min" … "Max" on
  an LA-2A): the value is now searched between the words instead of failing.
- A switch text is matched exactly even with a space at its edge (Waves writes "Off ").
- Redo was lost after an undo: the undo brought back a temporary track of the plugin-defaults lookup, and
  removing it cleared REAPER's redo history. The track is now removed without touching the history while
  redo holds something, an undo steps over the history's scratch points, and temporary tracks no longer
  show in `reamix state`, snapshots or the change list.

## [0.3.0] - 2026-12-03

Windows support. It is new and has not been tested on a real Windows machine yet: treat it as a beta
and please report what goes wrong. On macOS reamix works as before; what changes there is the Ableton
import of projects saved on Windows and the uninstall fix below.

### Added

- Windows: reamix runs in Claude Code on Windows through Git Bash, the shell Claude Code uses there (it
  comes with Git for Windows); other shells are not supported. REAPER's folder is `%APPDATA%\REAPER`
  (`REAPER_RESOURCE_PATH` still wins), user data and the Python environment live in `%USERPROFILE%\.reamix`.
- The launcher finds `uv.exe` where winget, the official installer, Scoop and Cargo put it, and when uv is
  missing explains how to install it with winget or PowerShell. `/reamix:setup` does the same.
- Windows: paths in Git Bash's form — `~/…` and `$PWD`, which bash turns into `/c/Users/…`, or `/tmp/…` —
  work as arguments: `import-als`, `multitrack`, `reference`, `--out`, `--layout` and `@file` for `do` and
  `eval` read them as Windows paths.
- `reamix setup` from a checkout on Windows links the skills with directory junctions and puts the command
  on PATH as a small script, so neither Developer Mode nor admin rights are needed; setup, uninstall and
  `doctor` recognise these links.
- `reamix uninstall --purge` and `--all` on Windows: Windows will not delete the Python environment the
  command runs from, so it goes a few seconds after the command ends (with `~/.reamix`, if nothing else is
  left there). The output prints the `rm -rf` to finish by hand if the folder is still there. `--all` also
  removes the `Thumbs.db` and `desktop.ini` Explorer leaves.
- `reamix doctor` on Windows: the Windows version, and REAPER's version read from `reaper.exe` when the
  bridge cannot answer. The ffmpeg hint suggests winget.
- `reamix multitrack --build` on Windows starts REAPER with `reaper.exe` (found through its installer's
  registry entry or in Program Files), or with whatever program opens `.rpp` files.
- The plugin catalog on Windows: VST3 and CLAP in Common Files and in the user's own folder, the usual
  VST2 folders, the folders set in REAPER's preferences, `CLAP_PATH`, and REAPER's own plugins.
- Ableton import on Windows: Windows has no AU, so an AU from a project made on a Mac becomes its VST3
  version, with its settings for FabFilter and JUCE-based plugins, added disabled otherwise. ARA plugins
  are recognised in Windows VST3 files.
- Ableton import: a project saved on the other system (made on Windows and opened on a Mac, or the other
  way round) finds its samples by their path relative to the project; samples that did not travel with it
  are reported missing.

### Changed

- Bridge 7: paths with either slash and with drive letters; a response or heartbeat it cannot write is
  tried again on the next tick instead of stopping the bridge; a request file the system will not delete
  is not run twice. A running bridge restarts itself with the next command, as before.
- Text files, requests to the bridge and command output are UTF-8 on every system (Windows' default code
  page would garble `→`, `−` and names in other languages).
- Shortcuts in messages, skills and docs name Ctrl on Windows (Ctrl+Z, Ctrl+S) and Cmd on macOS.
- Relative paths are written with `/` on Windows too: the multitrack scan and layout, media paths in the
  projects `reamix multitrack` and `reamix import-als` build, and what `clean`, `doctor` and `init` print.
  A project built on Windows opens on a Mac, and a layout line written with `\` still finds its file.
- CI runs the tests on macOS and Windows.

### Fixed

- `reamix uninstall` no longer stops at a file it cannot remove: it removes the rest, names that file
  and exits with code 1. On Windows, and for the runtime files anywhere, it prints the `rm -rf` that
  removes the file by hand, since running reamix again would set its Python environment up again.

## [0.2.0] - 2026-12-03

The first public version: a Claude Code plugin, in English, under the MIT license.

### Added

- Distribution as a Claude Code plugin: this repository is both the plugin and its marketplace
  (`.claude-plugin/plugin.json`, `marketplace.json`), with the `/reamix:setup`, `/reamix:doctor` and
  `/reamix:uninstall` commands. `/reamix:uninstall` explains what goes and what stays, asks whether to
  remove the permission rules and whether to delete your data, runs the matching command, and tells you
  to remove the plugin last.
- `reamix setup`, which replaces `reamix install` (kept as an alias). It moves an older `git clone`
  install over: replaces its REAPER startup line, removes its skill and command links, and hands a
  running bridge over without restarting REAPER where it can.
- `reamix permissions [--apply]`: the Claude Code rules for the commands that never change the
  project; `--apply` merges them into `~/.claude/settings.json` (backup saved once). The reamix
  skill pre-approves the same commands. `--remove` takes reamix's rules out of `~/.claude/settings.json`
  and nothing else.
- `reamix clean [--dry-run]`: removes renders and caches from a song's `.reamix` folder;
  snapshots and the edit log stay. `--snapshots [--keep N]` removes the snapshots of older edits and
  the track states only they used; named snapshots (stage snapshots included), the newest 20 edits and
  the latest state stay. `--all` removes renders, caches and old snapshots together.
- `reamix --version`; `reamix doctor` starts with a header for bug reports (versions of reamix,
  the bridge files, the running bridge, REAPER, macOS, Python, uv; plugin or checkout) and prints
  `~` instead of the home folder. In a song folder it shows the size of `.reamix`, split into renders
  and caches and snapshots, and above 1 GB suggests the `reamix clean` that frees the most.
- `reamix uninstall --purge`: also stops the bridge and removes `~/.reamix/bridge`, `.ipc`, `venv`.
  `--all`: everything `--purge` does, plus your data in `~/.reamix` (plugin catalog, defaults,
  preferences) and reamix's permission rules; `~/.reamix` is gone afterwards. `--keep-permissions`
  leaves the rules. `reamix uninstall` says when the permission rules stay in your settings.
- `bin/reamix` finds uv outside PATH and explains how to install it when it is missing.
- Ableton import: AU plugin settings are carried into the VST3 version when the AU is not
  available in REAPER (FabFilter and JUCE-based plugins).

### Changed

- Everything is in English: CLI output, the bridge, skills, templates, docs. The skills tell
  Claude to talk to the user in the user's language.
- Runtime home `~/.reamix`: the copy of the bridge that REAPER runs (brought up to date by every
  command), the `.ipc` exchange folder and one Python environment shared by all plugin versions.
- Bridge 4: restarts itself when `reamix_bridge.lua` changes (`--@reload`); requests load the
  import code through `rx.import()`.
- Skills moved to `skills/reamix` and `skills/ableton-to-reaper`.
- License: MIT.
- `reamix eval` help no longer calls it read-only.

### Removed

- `install.sh` and `INSTALL.md`: installation goes through the plugin and `/reamix:setup`.

### Fixed

- `reamix fx` could crash REAPER (seen with Hammer Mk2): the clean plugin instance used to learn
  the defaults is now removed by the next request, a second later (bridge 3).
- Commands that render remove their render folders when they fail; pruning old renders no longer
  trips on a missing `renders/` folder or a `.DS_Store` in it.
- Scratch actions (`trim`, `gain`, the defaults behind `reamix fx`, `ride --vs-mix`) no longer leave
  their temporary state in REAPER's redo: Cmd+Shift+Z after `reamix trim --dry-run` bypassed every
  plugin on the measured tracks. `trim` and most of `gain` now leave no undo or redo entry at all and
  keep the user's redo (bridge 6).
- A failed `reamix do` no longer leaves the half-applied edit in redo.
- A project built with `reamix multitrack` forces the stems' sample rate (it was 44.1 kHz for 48 kHz
  stems); renders for analysis use the project's forced rate or the files' rate.
- `reamix undo` and `reamix ab` with an empty history say there is nothing to undo.
- `reamix changes` after `reamix undo` no longer reports the undone edit as a change by hand.
- No "-0" in numbers; peaks carry a sign in `trim` and `gain`; a stereo correlation just below zero is
  reported as very wide, not out of phase; `gain` deletes its renders once measured.
- "bridge is not running" no longer appears at random while the bridge rewrites its heartbeat file.

### Security

- Bridge 5: request code runs in a whitelisted environment: no `io`, `os.execute`, `debug`,
  `require`, `dofile`/`loadfile`; the REAPER API without `ExecProcess`, the shell-execute functions
  and `AddRemoveReaScript`. This is not a sandbox: the REAPER API can still write files and run
  actions, so Claude Code's permission prompt before `reamix do` and `reamix eval` stays the guard.

## [0.1.0] - 2026-10-01

Private versions shared with a few testers and installed with `git clone`: the bridge and CLI,
render analysis, projects from a multitrack, the mixing stages, groove, gain staging and the
Ableton import.
