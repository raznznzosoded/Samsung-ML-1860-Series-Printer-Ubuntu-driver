#!/bin/sh
set -eu
cd "$(dirname "$0")"
make -C vendor/splix -j2 optimized/rastertoqpdl
(cd vendor/splix/ppd && ./compile.sh samsung.drv.in -I . -d ./)
install -m 755 vendor/splix/optimized/rastertoqpdl driver/rastertoqpdl-ml1865
cp vendor/splix/ppd/ml1865.ppd driver/ml1865.ppd
printf 'Драйвер собран. Запуск: ./start.sh\n'
