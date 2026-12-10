#!/bin/sh
set -eu
APP_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$APP_DIR/nixos-env.sh"
ml1860_enter_nixos_shell "$@"
cd "$APP_DIR"
if [ -e /etc/NIXOS ] && [ "${ML1860_BUILD_FROM_SOURCE:-0}" != 1 ]; then
    ml1860_build_nixos_driver
    printf 'Драйвер установлен в кэш NixOS и защищён от удаления сборщиком мусора.\n'
    exit 0
fi
make -C vendor/splix -j2 optimized/rastertoqpdl
CUPS_PPD_DATA="${CUPS_DATADIR:-$(pkg-config --variable=cups_datadir cups)}/ppdc"
(cd vendor/splix/ppd && ./compile.sh samsung.drv.in -I "$CUPS_PPD_DATA" -I . -d ./)
DRIVER_OUTPUT="${ML1860_DRIVER_OUTPUT:-$APP_DIR/driver/rastertoqpdl-ml1865}"
mkdir -p "$(dirname -- "$DRIVER_OUTPUT")"
install -m 755 vendor/splix/optimized/rastertoqpdl "$DRIVER_OUTPUT"
cp vendor/splix/ppd/ml1865.ppd driver/ml1865.ppd
printf 'Драйвер собран: %s\n' "$DRIVER_OUTPUT"
printf 'Запуск: ./start.sh\n'
