#!/bin/sh
# Installs reamix from a downloaded repository: installs uv if it is missing and runs
# reamix install. Safe to run again: what is already done is left alone.
set -e

root=$(cd "$(dirname "$0")" && pwd)

if [ "$(uname)" != "Darwin" ]; then
  echo "reamix runs on macOS only"
  exit 1
fi

if [ ! -d "${REAPER_RESOURCE_PATH:-$HOME/Library/Application Support/REAPER}" ]; then
  echo "REAPER not found: install it and run it once, then run the installation again"
  exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then
    echo "installing uv with Homebrew"
    brew install uv
  else
    echo "installing uv with the installer from astral.sh"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    # The installer puts uv in ~/.local/bin and adds it to the shell profile;
    # the current process has to extend PATH itself.
    PATH="$HOME/.local/bin:$PATH"
    export PATH
  fi
fi

"$root/bin/reamix" install
