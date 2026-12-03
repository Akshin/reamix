# Changelog

All notable changes to reamix. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `/reamix:uninstall`: explains what goes and what stays, asks whether to remove the permission rules
  and whether to delete your data, runs the matching command, and tells you to remove the plugin last.
- `reamix uninstall --all`: everything `--purge` does, plus your data in `~/.reamix` (plugin catalog,
  defaults, preferences) and reamix's permission rules; `~/.reamix` is gone afterwards.
  `--keep-permissions` leaves the rules.
- `reamix permissions --remove`: takes reamix's rules out of `~/.claude/settings.json` and nothing else.
- `reamix clean --snapshots [--keep N]`: removes the snapshots of older edits and the track states only
  they used; named snapshots (stage snapshots included), the newest 20 edits and the latest state stay.
  `reamix clean --all` removes renders, caches and old snapshots together.

### Changed

- `reamix doctor` in a song folder splits the size of `.reamix` into renders and caches and snapshots,
  and above 1 GB suggests the `reamix clean` that frees the most.
- `reamix uninstall` and `--purge` say when the permission rules stay in your settings.

### Fixed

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

## [0.2.0] - 2026-12-03

The first public version: a Claude Code plugin, in English, under the MIT license.

### Added

- Distribution as a Claude Code plugin: this repository is both the plugin and its marketplace
  (`.claude-plugin/plugin.json`, `marketplace.json`), with the `/reamix:setup` and `/reamix:doctor`
  commands.
- `reamix setup`, which replaces `reamix install` (kept as an alias). It moves an older `git clone`
  install over: replaces its REAPER startup line, removes its skill and command links, and hands a
  running bridge over without restarting REAPER where it can.
- `reamix permissions [--apply]`: the Claude Code rules for the commands that never change the
  project; `--apply` merges them into `~/.claude/settings.json` (backup saved once). The reamix
  skill pre-approves the same commands.
- `reamix clean [--dry-run]`: removes renders and caches from a song's `.reamix` folder;
  snapshots and the edit log stay.
- `reamix --version`; `reamix doctor` starts with a header for bug reports (versions of reamix,
  the bridge files, the running bridge, REAPER, macOS, Python, uv; plugin or checkout) and prints
  `~` instead of the home folder. It shows the size of the song's `.reamix` and suggests
  `reamix clean` above 1 GB.
- `reamix uninstall --purge`: also stops the bridge and removes `~/.reamix/bridge`, `.ipc`, `venv`.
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

### Security

- Bridge 5: request code runs in a whitelisted environment: no `io`, `os.execute`, `debug`,
  `require`, `dofile`/`loadfile`; the REAPER API without `ExecProcess`, the shell-execute functions
  and `AddRemoveReaScript`. This is not a sandbox: the REAPER API can still write files and run
  actions, so Claude Code's permission prompt before `reamix do` and `reamix eval` stays the guard.

## [0.1.0] - 2026-10-01

Private versions shared with a few testers and installed with `git clone`: the bridge and CLI,
render analysis, projects from a multitrack, the mixing stages, groove, gain staging and the
Ableton import.
