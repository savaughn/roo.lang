#!/usr/bin/env bash
# Set up the contributor GUI; the SH-2 compiler has its own toolchain/build.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

if [[ "${1:-}" == "--help" ]]; then
    echo 'Usage: ./setup.sh'
    echo 'macOS: installs Homebrew Python 3.11, Tk, and FFmpeg, then creates .venv.'
    echo 'Other platforms: uses python3; install Python 3.11+ and Tk first.'
    echo 'Set PYTHON=/path/to/python to use an existing Tk-enabled interpreter.'
    exit 0
fi
if [[ $# -ne 0 ]]; then
    echo 'Unknown argument. Usage: ./setup.sh [--help]' >&2
    exit 1
fi

if [[ -n "${PYTHON:-}" ]]; then
    EDITOR_PYTHON="$PYTHON"
elif [[ "$(uname -s)" == Darwin ]]; then
    if ! command -v brew >/dev/null 2>&1; then
        echo 'Install Homebrew from https://brew.sh, then rerun ./setup.sh.' >&2
        exit 1
    fi
    brew install python-tk@3.11 ffmpeg
    # Bypass pyenv shims: Tk is installed for Homebrew's Python only.
    EDITOR_PYTHON="$(brew --prefix python@3.11)/bin/python3.11"
else
    EDITOR_PYTHON=python3
fi

check_python() {
    "$1" -c 'import sys
if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 or newer is required")
import tkinter, tkinter.ttk, tomllib, venv
print("Python", sys.version.split()[0], "| Tk", tkinter.TkVersion)
'
}

if ! check_python "$EDITOR_PYTHON"; then
    echo 'Install Python 3.11+ with Tk support, then rerun setup.' >&2
    echo 'On Debian/Ubuntu, install python3-tk and python3-venv for your Python version.' >&2
    echo 'You can select an interpreter with PYTHON=/path/to/python ./setup.sh.' >&2
    exit 1
fi

if [[ -e "$ROOT/.venv" ]]; then
    if ! check_python "$ROOT/.venv/bin/python"; then
        echo 'Existing .venv lacks Python 3.11+ or Tk support.' >&2
        echo 'Move it aside and rerun ./setup.sh to create a compatible environment.' >&2
        exit 1
    fi
else
    "$EDITOR_PYTHON" -m venv "$ROOT/.venv"
    check_python "$ROOT/.venv/bin/python"
fi

echo 'Setup complete. From the repository root, launch the editor with:'
echo '  .venv/bin/python tools/translation_gui.py'
echo 'Game previews require ffmpeg and ffprobe on PATH.'
echo 'Pack builds also require the SH-2 toolchain; see README.md.'
