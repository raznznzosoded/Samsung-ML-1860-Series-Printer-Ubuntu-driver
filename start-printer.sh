#!/bin/sh
set -eu
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$APP_DIR/nixos-env.sh"
ml1860_enter_nixos_shell "$@"
ml1860_ensure_nixos_driver
cd "$APP_DIR"
if curl -fsS http://127.0.0.1:8765/ >/dev/null 2>&1; then
    xdg-open http://127.0.0.1:8765 >/dev/null 2>&1 || true
    exit 0
fi
nohup python3 "$APP_DIR/app.py" --no-browser \
    >>"$APP_DIR/photo-printer.log" 2>&1 </dev/null &
for _ in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:8765/ >/dev/null 2>&1; then
        xdg-open http://127.0.0.1:8765 >/dev/null 2>&1 || true
        exit 0
    fi
    sleep 1
done
printf 'Не удалось запустить программу. Смотрите журнал: %s/photo-printer.log\n' "$APP_DIR" >&2
exit 1
