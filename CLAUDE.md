# reamix

A tool Claude uses to mix music in REAPER: it reads the project state, adds plugins, sets
parameters and draws automation. The interface is REAPER itself; the user makes the decisions by ear.
The tool is shared with other people: macOS only, everything in English (Claude talks to the
user in the user's language), nothing personal in the repository.

## Stack
- Bridge: Lua script inside REAPER (ReaScript, Lua 5.4), file exchange through `.ipc/`
- CLI: Python ≥ 3.11, uv; analysis — numpy, scipy, soundfile, pyloudnorm; tests — pytest + lupa (Lua in Python)

## Layout
```
bridge/reamix_bridge.lua  background loop in REAPER: take a request, run it, respond
bridge/lib.lua            rx.* functions over the project (reloaded on every request)
bridge/json.lua           Lua → JSON without losing precision
bridge/import.lua         builds FX chains for the Ableton import (loaded by a request)
src/reamix/               CLI: client (exchange), store (snapshots), fmt (compact view), plugins (catalog),
                          analysis (render metrics), groove (onsets and how they sit on the grid),
                          multitrack (project from a folder of stems),
                          rpp (writing REAPER projects); Ableton import: ableton (.als parsing),
                          importer (conversion and order of work)
~/.reamix/                user data, outside the repo: plugins.tsv (plugin catalog),
                          defaults/ (parameter defaults), preferences.md (how the user likes to mix)
skills/reamix/SKILL.md    mixing stages and command reference for sessions in song folders
skills/ableton-to-reaper/ skill ableton-to-reaper: moving an Ableton project with reamix import-als
templates/                templates: song docs (reamix init), preferences
tests/fake_reaper.lua     fake REAPER API for tests
```

## Commands
- Tests: `uv run pytest`
- CLI from the repo: `bin/reamix <command> --any-project` (in a song folder — just `reamix <command>`)
- Is the bridge running? `reamix status`. Edits to `bridge/lib.lua` apply without a restart;
  after editing `reamix_bridge.lua` — `reamix reload`
- Environment and REAPER connection check: `reamix doctor`

## Rules
- Heavy data bypasses Claude: everything lossless goes to disk, command output is a compact summary
- Every project edit goes through `reamix do`: one undo block, rollback on error, snapshots before and after
- Tracks and plugins are numbered from 1 (as in the UI), plugin parameters from 0 (as in the API)
- The fake in tests checks our logic, not REAPER: verify every new API call live
- Undo trial edits in a live project (`reamix undo`); scratch actions go through
  `rx.scratch` so they leave no undo entries
- Change plugin parameters only through `rx.fx_set`: it checks that the plugin accepted the value
- Commit and push only when the owner asks

## Docs
- [docs/architecture.md](docs/architecture.md) · [docs/DECISIONS.md](docs/DECISIONS.md) · [docs/CURRENT.md](docs/CURRENT.md)
- A project from a multitrack is the main way to start a song: [docs/features/multitrack.md](docs/features/multitrack.md)
- Ableton import: [docs/features/ableton-import.md](docs/features/ableton-import.md) — mapping, formats, what is not verified
