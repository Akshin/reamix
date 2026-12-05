# reamix

A tool Claude uses to mix music in REAPER: it reads the project state, adds plugins, sets
parameters and draws automation. The interface is REAPER itself; the user makes the decisions by ear.
The tool is shared with other people: macOS and Windows (Git Bash only; Windows not yet verified
live, see docs/CURRENT.md), everything in English (Claude talks to the user in the user's language),
nothing personal in the repository.

## Stack
- Bridge: Lua script inside REAPER (ReaScript, Lua 5.4), file exchange through `~/.reamix/.ipc/`
- CLI: Python ≥ 3.11, uv; analysis — numpy, scipy, soundfile, pyloudnorm; tests — pytest + lupa (Lua in Python)
- Distribution: a Claude Code plugin; this repository is both the plugin and its marketplace

## Layout
```
.claude-plugin/           plugin.json and marketplace.json (version = pyproject.toml's)
commands/                 /reamix:setup, /reamix:mix, /reamix:doctor and /reamix:uninstall
.github/                  CI (tests on macOS and Windows) and the bug report template
bin/reamix                launcher: finds uv, picks the Python environment; Claude Code puts it on PATH
bridge/reamix_bridge.lua  background loop in REAPER: take a request, run it, respond
bridge/lib.lua            rx.* functions over the project (reloaded on every request)
bridge/json.lua           Lua → JSON without losing precision
bridge/import.lua         builds FX chains for the Ableton import (loaded by rx.import())
src/reamix/               CLI: client (exchange), runtime (copy of the bridge in ~/.reamix),
                          compat (macOS/Windows differences: locks, links, paths, processes),
                          store (snapshots), fmt (compact view), plugins (catalog),
                          analysis (render metrics), groove (onsets and how they sit on the grid),
                          multitrack (project from a folder of stems),
                          rpp (writing REAPER projects), cards (plugin cards: lookup, views);
                          Ableton import: ableton (.als parsing),
                          importer (conversion and order of work)
~/.reamix/                outside the repo. Runtime: bridge/ (the copy REAPER runs), .ipc/, venv/
                          (the plugin's Python). User data: plugins.tsv (plugin catalog),
                          defaults/ (parameter defaults), preferences.md (how the user likes to mix),
                          cards/ (the user's own plugin cards, over the shipped ones)
skills/reamix/SKILL.md    the mix (questions, automatic mix, listening rounds) and command reference
skills/reamix/choosing/   plugin-selection guides, one per processor family (from research on real mixes)
controls/                 REAPER controls above Claude's prompt: a hooks module (mod) for Claude Code;
                          hooks/hooks.json loads it in the plugin, a checkout links controls/ itself
hooks/session-start.sh    SessionStart hook (plain sh): tells Claude whether the session folder is a multitrack
                          or a song and whether reamix is set up; hooks/session-hooks.json, from plugin.json
skills/ableton-to-reaper/ skill ableton-to-reaper: moving an Ableton project with reamix import-als
templates/                templates: song docs (reamix init), preferences
cards/                    plugin cards: what a plugin is and how to work it, one JSON per plugin,
                          vocabulary.json (docs/features/plugin-cards.md)
tests/fake_reaper.lua     fake REAPER API for tests
```

## Commands
- Tests: `uv run pytest`; plugin manifests: `claude plugin validate .`; the controls mod:
  `claude plugin validate controls` and `claude plugin test controls`
- CLI from the repo: `bin/reamix <command> --any-project` (in a song folder — just `reamix <command>`)
- Development install: `bin/reamix setup` from this checkout. A checkout keeps its own `.venv`, links
  its skills into `~/.claude/skills` and its command onto PATH — no plugin install is needed.
  `claude --plugin-dir .` loads the checkout as a plugin instead (to try `/reamix:setup` and the
  plugin's PATH); with the skill links in place each skill then shows up twice
- Every command that talks to the bridge first copies changed `bridge/*.lua` to `~/.reamix/bridge`:
  edits to `lib.lua` and `import.lua` apply with the next command; a changed `reamix_bridge.lua`
  restarts a running bridge by itself (`reamix reload` does it by hand)
- Is the bridge running? `reamix status`. Environment, versions, REAPER connection: `reamix doctor`
- Version: `pyproject.toml` is the source (`reamix --version`); copy it into `.claude-plugin/plugin.json` and
  `controls/.claude-plugin/plugin.json`, run `uv lock`, add a `CHANGELOG.md` entry — a test checks they match
- Release: users get a tag, not master — `marketplace.json` installs `Akshin/reamix` at `source.ref`. To
  release: in one commit the version as above plus `marketplace.json`'s `ref` (`vX.Y.Z`) and `version`; tag
  that commit `vX.Y.Z`; `git push --atomic origin master vX.Y.Z`. CI checks the tag is the version and the
  marketplace's tag is on GitHub. A pushed tag is never moved. To try the plugin from this checkout use
  `claude --plugin-dir .` (a marketplace added from this folder installs the released tag from GitHub)

## Rules
- Heavy data bypasses Claude: everything lossless goes to disk, command output is a compact summary
- Every project edit goes through `reamix do`: one undo block, rollback on error, snapshots before and after
- Tracks and plugins are numbered from 1 (as in the UI), plugin parameters from 0 (as in the API)
- The fake in tests checks our logic, not REAPER: verify every new API call live
- Undo trial edits in a live project (`reamix undo`); scratch actions go through
  `rx.scratch` so they leave no undo entries
- Change plugin parameters only through `rx.fx_set`: it checks that the plugin accepted the value
- Platform differences go through `compat`; text files are opened with `encoding="utf-8"` (a test checks)
- Commit and push only when the owner asks

## Docs
- [docs/architecture.md](docs/architecture.md) · [docs/DECISIONS.md](docs/DECISIONS.md) · [docs/CURRENT.md](docs/CURRENT.md)
- A project from a multitrack is the main way to start a song: [docs/features/multitrack.md](docs/features/multitrack.md)
- Ableton import: [docs/features/ableton-import.md](docs/features/ableton-import.md) — mapping, formats, what is not verified
- Plugin cards: [docs/features/plugin-cards.md](docs/features/plugin-cards.md) — format, key, vocabulary, how they are checked
