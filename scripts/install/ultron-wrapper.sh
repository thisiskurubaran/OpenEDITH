#!/usr/bin/env bash
# ultron-wrapper.sh — symlinked to ~/.local/bin/edith (and the older ~/.local/bin/ultron).
# Activates the managed venv and execs the real ultron CLI.

OPENJARVIS_HOME="${OPENJARVIS_HOME:-$HOME/.openjarvis}"
VENV="$OPENJARVIS_HOME/.venv"

if [[ ! -d "$VENV" ]]; then
    echo "edith: venv not found at $VENV" >&2
    echo "Re-run the installer: curl -fsSL https://raw.githubusercontent.com/thisiskurubaran/OpenEDITH/main/scripts/install/install.sh | bash" >&2
    exit 1
fi

# Installs from before the rename have only the `ultron` entry point.
if [[ -x "$VENV/bin/edith" ]]; then
    exec "$VENV/bin/edith" "$@"
fi
exec "$VENV/bin/ultron" "$@"
