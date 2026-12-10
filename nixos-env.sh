# Sourced by the project entry points after APP_DIR has been set.

ml1860_enter_nixos_shell() {
    [ -e /etc/NIXOS ] || return 0
    ML1860_NIXOS_BUILD=1
    export ML1860_NIXOS_BUILD
    [ "${ML1860_NIX_ENV:-0}" = 1 ] && return 0

    if [ -n "${IN_NIX_SHELL:-}" ]; then
        ML1860_NIX_ENV=1
        export ML1860_NIX_ENV
        return 0
    fi

    if ! command -v nix >/dev/null 2>&1; then
        printf 'Nix не найден; на NixOS установите Nix и повторите запуск.\n' >&2
        return 1
    fi

    script_name=$(basename -- "$0")
    exec nix --extra-experimental-features 'nix-command flakes' develop "$APP_DIR" \
        --command env ML1860_NIX_ENV=1 ML1860_NIXOS_BUILD=1 "$APP_DIR/$script_name" "$@"
}

ml1860_build_nixos_driver() {
    cache_dir="${XDG_CACHE_HOME:-$HOME/.cache}/samsung-ml1860"
    mkdir -p "$cache_dir"
    nix --extra-experimental-features 'nix-command flakes' build \
        "$APP_DIR#checks.x86_64-linux.driver" --out-link "$cache_dir/nix-driver"
}

ml1860_ensure_nixos_driver() {
    [ -e /etc/NIXOS ] || return 0
    [ "${ML1860_NIX_ENV:-0}" = 1 ] || return 0

    cache_dir="${XDG_CACHE_HOME:-$HOME/.cache}/samsung-ml1860"
    mkdir -p "$cache_dir"
    driver="$cache_dir/nix-driver/bin/rastertoqpdl-ml1865"
    ML1860_QPDL_DRIVER="$driver"
    export ML1860_QPDL_DRIVER

    [ -x "$driver" ] || interpreter=""
    if [ -x "$driver" ]; then
        interpreter=$(patchelf --print-interpreter "$driver" 2>/dev/null || true)
    fi
    case "$interpreter" in
        /nix/store/*) return 0 ;;
    esac

    printf 'Собираю QPDL-драйвер для NixOS из vendor/splix в Nix store…\n'
    ml1860_build_nixos_driver
}
