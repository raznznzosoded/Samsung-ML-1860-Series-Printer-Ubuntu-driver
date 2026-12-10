#!/bin/sh
set -eu
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$APP_DIR/nixos-env.sh"
ml1860_enter_nixos_shell "$@"
cd "$APP_DIR"
exec python3 - <<'PY'
import os
import signal
from pathlib import Path

app = Path("app.py").resolve()
stopped = 0
for process in Path("/proc").iterdir():
    if not process.name.isdigit():
        continue
    try:
        args = (process / "cmdline").read_bytes().split(b"\0")
        if len(args) < 2 or "python" not in Path(os.fsdecode(args[0])).name:
            continue
        script = Path(os.fsdecode(args[1]))
        if not script.is_absolute():
            script = (process / "cwd").resolve() / script
        if script.resolve() == app:
            os.kill(int(process.name), signal.SIGTERM)
            stopped += 1
    except (OSError, ValueError):
        continue
print("Программа остановлена." if stopped else "Программа уже остановлена.")
print("Уже отправленные задания остаются в CUPS.")
PY
