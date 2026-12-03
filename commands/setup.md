---
description: Set up reamix on this computer (or update it) — the bridge in REAPER, Python, the plugin catalog
allowed-tools: Bash(reamix setup:*), Bash(reamix doctor:*), Bash(reamix permissions)
---

Set up reamix on this computer (macOS, or Windows, where support is new and not yet tested on a real
machine). Talk to the user in their language; keep it short and plain.

1. **Explain, then ask.** Before running anything, tell the user what setup changes on this computer and
   wait for a clear yes:
   - one line is added to REAPER's startup script
     (`~/Library/Application Support/REAPER/Scripts/__startup.lua`; on Windows
     `%APPDATA%\REAPER\Scripts\__startup.lua`), so the reamix bridge starts together with REAPER;
     other lines in that file stay as they are;
   - reamix keeps its files in `~/.reamix`: a copy of the bridge, the folder the bridge exchanges
     requests through, a Python environment, the user's plugin catalog and preferences. The first
     run downloads Python and libraries, about 110 MB;
   - if reamix was installed before with `git clone`, setup moves it over: it removes that
     install's startup line and its links in `~/.claude/skills` and on PATH. The cloned folder
     itself is not touched — the user can delete it afterwards.

   Audio never leaves the computer: Claude sees numbers, track and plugin names.

2. **uv.** reamix runs its Python through uv. Check for it.
   - macOS: `command -v uv || ls ~/.local/bin/uv /opt/homebrew/bin/uv /usr/local/bin/uv 2>/dev/null`.
   - Windows (commands run in Git Bash there; `uname -s` starts with `MINGW` or `MSYS`):
     `command -v uv || ls ~/.local/bin/uv.exe ~/.cargo/bin/uv.exe ~/scoop/shims/uv.exe "$(cygpath -u "$LOCALAPPDATA")/Microsoft/WinGet/Links/uv.exe" 2>/dev/null`.

   If uv is missing, ask the user before installing it, then install:
   - macOS, with Homebrew if `brew` is there: `brew install uv`; otherwise with the official
     installer: `curl -LsSf https://astral.sh/uv/install.sh | sh`;
   - Windows, with winget if `winget` is there: `winget install --id=astral-sh.uv -e`; otherwise
     with the official installer:
     `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.

   A freshly installed uv may not be on this session's PATH yet: reamix looks in those folders itself.

3. **Run** `reamix setup` with a 10-minute timeout (the first run downloads Python and libraries).
   - "REAPER folder not found" — REAPER is not installed or was never opened: ask the user to
     install REAPER and open it once, then run setup again.
   - "invalid choice: 'setup'" — an old reamix from a `git clone` comes first on PATH. Find the
     plugin's own command with `which -a reamix` (the path inside `.claude/plugins`) and run
     `<that path> setup`.

4. **REAPER.** The last lines of setup's output say what is left. Ask the user to restart (or open)
   REAPER only if setup says so, and wait until they confirm. If setup says the bridge is running,
   nothing is needed.

5. **Check:** run `reamix doctor`. Explain each FAIL line in plain words and what fixes it. "info"
   lines are not problems: ffmpeg, for example, is only needed to compare with reference tracks.

6. **Permissions.** Only after setup succeeded. Claude Code asks before each command Claude runs. The
   reamix skill pre-approves the commands that never change the REAPER project, but only for the
   turn the skill is loaded in; in later turns Claude Code asks again. Tell the user this, and that
   these commands can be allowed for good (`reamix permissions` prints them as Claude Code rules):
   - reading the project: `reamix status`, `state`, `fx`, `changes`, `snapshot`;
   - measuring renders: `analyze`, `groove`, `phase`, `gain`, `reference`
     (they write only into the song's `.reamix` folder);
   - playback: `play`, `stop`;
   - reamix's own data and checks: `plugins`, `prefs`, `doctor`, `--version`.

   **Ask** whether to allow them in every session, and wait for a clear answer. Only on yes run
   `reamix permissions --apply`: it adds the rules to `permissions.allow` in `~/.claude/settings.json`,
   keeps everything else there, and the first time saves the old file as
   `~/.claude/settings.json.reamix-backup`. Claude Code may ask once more before running it — that
   is expected. On no, skip it: nothing breaks, Claude Code just asks more often.

   Either way, say that these commands keep asking every time, and what each question means:
   - `reamix do` — an edit to the project: one undo step, Cmd+Z in REAPER (Ctrl+Z on Windows) takes
     it back;
   - `reamix eval` — Lua code in REAPER without an undo block: usually reading, but it can change anything;
   - `reamix undo` — takes back the last edit reamix made;
   - `reamix ab` — switches the last edit between before and after, to compare by ear;
   - `reamix ride` — writes a volume envelope on a track;
   - `reamix trim` — puts a gain plugin first on tracks;
   - `reamix multitrack`, `reamix import-als` — read track files or an Ableton set and build a new
     REAPER project from them;
   - `reamix init` — writes the song notes (`CLAUDE.md`, `docs/`) into the song folder;
   - `reamix clean` — deletes renders and caches in the song's `.reamix` folder (with `--snapshots` or
     `--all`, also the snapshots of older edits);
   - `reamix setup`, `uninstall`, `reload`, `permissions --apply`, `permissions --remove` — install or
     remove reamix, restart the bridge, change these permissions.

7. **Next.** Tell the user how to start: open a Claude Code session in a song's folder (a folder
   with the multitrack, or with a REAPER project) and ask to build the project or to start mixing.
   To remove reamix later: `/reamix:uninstall`, before removing the plugin.
