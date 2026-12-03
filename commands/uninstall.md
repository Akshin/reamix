---
description: Remove reamix from this computer before removing the plugin — the bridge in REAPER, its files, optionally your data and the permission rules
allowed-tools: Bash(reamix permissions), Bash(reamix uninstall --purge)
---

Remove reamix from this computer. Talk to the user in their language; keep it short and plain. This has
to happen before the plugin is removed: the `reamix` command comes with the plugin.

Run only the reamix commands named here, and none at all once the uninstall has run: each would set
`~/.reamix` up again (the first one downloads Python again).

1. **Explain what goes and what stays**, before running anything:
   - always removed: reamix's line in REAPER's startup script
     (`~/Library/Application Support/REAPER/Scripts/__startup.lua`, on Windows
     `%APPDATA%\REAPER\Scripts\__startup.lua`; other lines stay), so the bridge stops now and does
     not start again; reamix's runtime files in `~/.reamix` — the bridge copy (`bridge/`), the exchange
     folder (`.ipc/`), the Python environment (`venv/`, about 110 MB); reamix's skill and command
     links, if there are any;
   - asked about next: the permission rules for reamix's read-only commands in
     `~/.claude/settings.json`, and the user's reamix data in `~/.reamix`: the plugin catalog
     (`plugins.tsv`, rebuilt by a scan), plugin defaults (`defaults/`, read again when needed) and
     `preferences.md` — how they like to mix, written over their sessions, the one part that cannot be
     rebuilt;
   - stays in any case: the songs — their REAPER projects, notes (`CLAUDE.md`, `docs/`) and `.reamix`
     folders (snapshots, the edit log, renders); REAPER itself; uv and the Python it downloaded.

   If the user wants reamix to clean up a song's `.reamix` first, that has to happen now, before the
   uninstall: `reamix clean --all` run in that song's folder removes renders, caches and the snapshots
   of older edits, and keeps named snapshots, the edit log and the notes. Afterwards the only way is to
   delete the `.reamix` folder itself.

2. **Permission rules.** Run `reamix permissions`. If its last line says the rules are there ("all of
   them are allowed", or "not in …: N of 16" with N below 16), ask whether to remove them too, as a
   question with options (AskUserQuestion; no such tool — numbered options in text):
   - "Remove them (recommended)" — without reamix they serve no purpose;
   - "Keep them" — only useful if reamix will be installed again.

   Wait for the answer. If none are there ("16 of 16"), skip the question. If it says the settings file
   is not valid Claude Code settings, skip it too and go on as if the user chose to keep the rules:
   reamix leaves that file alone, and the user can delete any `Bash(reamix …)` lines in it by hand.

3. **User data.** Then ask, one question, with options, whether to delete the user's data too:
   - "Keep it (recommended)" — a later install picks up the catalog, defaults and preferences as they were;
   - "Delete it" — `~/.reamix` goes entirely, `preferences.md` included.

   Wait for the answer.

4. **Run** what the answers ask for, one command at a time:

   | Rules | Data | Run |
   |---|---|---|
   | keep, or none there | keep | `reamix uninstall --purge` |
   | remove | keep | `reamix permissions --remove`, then `reamix uninstall --purge` |
   | remove, or none there | delete | `reamix uninstall --all` |
   | keep | delete | `reamix uninstall --all --keep-permissions` |

   Claude Code may ask once more before `reamix uninstall --all` and `reamix permissions --remove`:
   they delete the user's data and change their settings file. That is expected.

   Tell the user what the output says, in plain words. If it says `~/.claude/settings.json` is not
   valid JSON, nothing was changed there: the user can delete the `Bash(reamix …)` lines from
   `permissions.allow` by hand. If it names files left in `~/.reamix` that reamix did not make, they
   are the user's: say so and leave them. If it mentions `settings.json.reamix-backup`, that is the
   settings file as it was before reamix first changed it; the user can delete it.

   If it says `could not remove …` (exit code 1), everything else was removed; another program holds
   that file — on Windows often REAPER or another reamix command. Ask the user to close that program,
   then run the `rm -rf "…"` the line ends with (Claude Code asks first). A line without one (on a Mac,
   for the user's data): delete the named file or folder with `rm -rf` (`~` is the user's home). Do not
   run reamix again for it: that would set `~/.reamix` up again, its Python environment first.

   **Windows: the Python environment goes after the command.** Windows does not delete the folder of a
   running program, and the uninstall runs from `~/.reamix/venv`. The output says it goes a few seconds
   after the command ends (`~/.reamix` with it, after `--all` with nothing else left), in a line that
   ends with `rm -rf "C:/…"`. Wait a few seconds and check whether that path is still there
   (`ls -d "C:/…"` with the printed path); if it is, run the printed `rm -rf` (Claude Code asks first).
   If it is gone, nothing is left to do.

5. **Songs.** Say that every song folder keeps its `.reamix` folder, next to the REAPER project
   (`reaper/.reamix` for a song built from a multitrack). The REAPER project does not need it: to free
   the space, the user deletes that folder (Finder hides it, Cmd+Shift+. shows it; File Explorer shows
   it). `reamix clean --all` in a song does most of it while keeping the edit log, but only while
   reamix is installed.

6. **Last step — the user's.** Tell them to remove the plugin now: in the Claude app, the Code tab →
   plugins (**+** next to the prompt box → **Plugins**), or in a terminal
   `claude plugin uninstall reamix@reamix` (and `claude plugin marketplace remove reamix` to drop the
   marketplace too). REAPER can keep running or be restarted, as they like: the bridge is already
   stopped and REAPER will not start it again. To come back later: install the plugin and run
   `/reamix:setup`.
