#!/bin/sh
# SessionStart hook of the reamix plugin: tells Claude, before the user's first message, what the session
# folder is for reamix (a multitrack without a project, a song with a REAPER project) and whether reamix is
# set up on this computer — so the first message, whatever it says, starts from the right step.
# Plain sh, no Python: it runs at the start of every session, in every folder. Silent outside song folders.

folder=${CLAUDE_PROJECT_DIR:-$PWD}
root=${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}
[ -d "$folder" ] || exit 0
cd "$folder" || exit 0
[ "$(pwd -P)" = "$(cd "$HOME" 2>/dev/null && pwd -P)" ] && exit 0  # the home folder is never a song

# Windows paths in Git Bash form (C:\Users\... → /c/Users/...); unchanged without cygpath.
unix_path() { cygpath -u "$1" 2>/dev/null || printf '%s\n' "$1"; }

# A REAPER project here or in reaper/.
project=$(ls ./*.rpp reaper/*.rpp 2>/dev/null | head -n 1)
als=$(ls ./*.als 2>/dev/null | head -n 1)

# Audio files of a multitrack: this folder and its subfolders (gtr/, drums/), without reamix's own folders, reference
# tracks, backups, Ableton's service folders, and Samples/ next to an .als (the samples of the Ableton set).
samples=__none__
[ -n "$als" ] && samples=samples
audio=$(find . -maxdepth 2 \( -type d \( -name '.*' ! -name . \) -prune \) -o \
  \( -type d \( -iname reaper -o -iname references -o -iname backup -o -iname 'ableton project info' \
  -o -iname 'ableton folder info' -o -iname "$samples" \) -prune \) -o \
  \( -type f \( -iname '*.wav' -o -iname '*.aif' -o -iname '*.aiff' -o -iname '*.flac' -o -iname '*.mp3' \
  -o -iname '*.ogg' \) -print \) 2>/dev/null | wc -l | tr -d ' ')
audio=${audio:-0}
if [ -z "$project" ]; then
  # Hundreds of audio files are a library or a downloads folder, not one song's tracks.
  [ "$audio" -gt 300 ] && exit 0
  # Tracks lie in the folder itself, or only in subfolders of a small folder (gtr/, drums/): a few audio
  # files deep inside a home or work folder are not a multitrack.
  top=$(ls -1 | grep -icE '\.(wav|aif|aiff|flac|mp3|ogg)$')
  entries=$(ls -1 | wc -l | tr -d ' ')
  if [ "${top:-0}" -eq 0 ] && { [ "$audio" -lt 2 ] || [ "$entries" -gt 12 ]; }; then
    audio=0
  fi
fi

if [ -z "$project" ] && [ "$audio" -eq 0 ]; then
  if [ -n "$als" ]; then
    printf '%s\n' "reamix: this folder holds an Ableton Live set ($(basename "$als")) and no audio tracks to mix. If the user wants it in REAPER, use the ableton-to-reaper skill."
  fi
  exit 0
fi

# Set up: REAPER's startup script runs reamix's bridge, and the bridge file is in place.
data=${REAMIX_DATA:-$HOME/.reamix}
if [ -n "$REAPER_RESOURCE_PATH" ]; then
  reaper=$(unix_path "$REAPER_RESOURCE_PATH")
elif [ -n "$APPDATA" ]; then
  reaper=$(unix_path "$APPDATA")/REAPER
else
  reaper="$HOME/Library/Application Support/REAPER"
fi
ready=
if [ -f "$data/bridge/reamix_bridge.lua" ] && grep -q 'reamix_bridge.lua' "$reaper/Scripts/__startup.lua" 2>/dev/null; then
  ready=1
fi

setup="reamix is not set up on this computer yet. Before anything else, whatever the user's first message says: tell them in one or two plain sentences what setup does (one line in REAPER's startup script so the bridge starts with REAPER; reamix's files and a Python environment in ~/.reamix, about 110 MB downloaded once; rules that let reamix's read-only commands run without asking) and ask for one yes. On yes, follow $root/commands/setup.md from its step 2 without asking again, then go on with the reamix skill."

if [ -n "$project" ]; then
  what="This folder is a song with a REAPER project ($project). Load the reamix skill and begin with its \"Session start\" section."
elif [ -n "$als" ]; then
  what="This folder is a multitrack ($audio audio files) next to an Ableton set ($(basename "$als")), with no REAPER project yet. Load the reamix skill and build the project right away by its section \"New song from a multitrack\" (tempo and sections come from the set), unless the user asks for something else."
else
  what="This folder is a multitrack ($audio audio files) with no REAPER project yet. Load the reamix skill and build the project right away by its section \"New song from a multitrack\", unless the user asks for something else."
fi

# Built without asking: the folder may still hold something else (downloads, one song's bounces).
[ -z "$project" ] && what="$what If the files don't look like the tracks of one song, ask before building."

if [ -n "$ready" ]; then
  printf 'reamix: %s\n' "$what"
else
  printf 'reamix: %s\nThen: %s\n' "$setup" "$what"
fi
