#!/bin/sh
set -eu
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$APP_DIR/nixos-env.sh"
ml1860_enter_nixos_shell "$@"
ml1860_ensure_nixos_driver
exec python3 "$APP_DIR/app.py" "$@"
