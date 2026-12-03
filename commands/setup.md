---
description: Set up reamix on this Mac (or update it) — the bridge in REAPER, Python, the plugin catalog
allowed-tools: Bash(reamix setup:*), Bash(reamix doctor:*)
---

Set up reamix on this Mac. Talk to the user in their language; keep it short and plain.

1. **Explain, then ask.** Before running anything, tell the user what setup changes on this Mac and
   wait for a clear yes:
   - one line is added to REAPER's startup script
     (`~/Library/Application Support/REAPER/Scripts/__startup.lua`), so the reamix bridge starts
     together with REAPER; other lines in that file stay as they are;
   - reamix keeps its files in `~/.reamix`: a copy of the bridge, the folder the bridge exchanges
     requests through, a Python environment, the user's plugin catalog and preferences. The first
     run downloads Python and libraries, about 110 MB;
   - if reamix was installed before with `git clone`, setup moves it over: it removes that
     install's startup line and its links in `~/.claude/skills` and on PATH. The cloned folder
     itself is not touched — the user can delete it afterwards.

   Audio never leaves the Mac: Claude sees numbers, track and plugin names.

2. **uv.** reamix runs its Python through uv. Check for it:
   `command -v uv || ls ~/.local/bin/uv /opt/homebrew/bin/uv /usr/local/bin/uv 2>/dev/null`.
   If uv is missing, ask the user before installing it, then install:
   - with Homebrew, if `brew` is there: `brew install uv`;
   - otherwise with the official installer: `curl -LsSf https://astral.sh/uv/install.sh | sh`.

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

6. **Next.** Tell the user how to start: open a Claude Code session in a song's folder (a folder
   with the multitrack, or with a REAPER project) and ask to build the project or to start mixing.
