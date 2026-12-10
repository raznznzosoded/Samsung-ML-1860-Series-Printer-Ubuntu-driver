{
  description = "NixOS runtime and build environment for the Samsung ML-1865 QPDL v5 printer app";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
      pythonEnv = pkgs.python3.withPackages (ps: with ps; [ pillow pycups ]);
      buildTools = [ pkgs.stdenv.cc pkgs.gnumake pkgs.pkg-config ];
      driverInputs = [ pkgs.cups.dev pkgs.jbigkit ];
      sourceCopy = ''
        cp -r ${self} source
        chmod -R u+w source
      '';
    in
    {
      devShells.${system}.default = pkgs.mkShell {
        CUPS_DATADIR = "${pkgs.cups}/share/cups";
        packages = [
          pythonEnv
          pkgs.cups
          pkgs.cups-filters
          pkgs.ghostscript
          pkgs.libreoffice
          pkgs.poppler-utils
          pkgs.curl
          pkgs.psmisc
          pkgs.xdg-utils
          pkgs.coreutils
          pkgs.patchelf
        ] ++ buildTools ++ driverInputs;
      };

      checks.${system} = {
        tests = pkgs.runCommand "ml1860-printer-tests" {
          nativeBuildInputs = [ pythonEnv pkgs.bash pkgs.coreutils ];
        } ''
          ${sourceCopy}
          cd source
          python3 -m unittest discover -v
          for script in *.sh; do sh -n "$script"; done
          touch "$out"
        '';

        driver = pkgs.runCommand "ml1860-nixos-driver" {
          CUPS_DATADIR = "${pkgs.cups}/share/cups";
          CUPS_SERVERBIN = "${pkgs.cups-filters}/lib/cups";
          nativeBuildInputs = buildTools ++ [
            pkgs.patchelf
            pkgs.coreutils
            pkgs.cups
            pkgs.cups-filters
            pythonEnv
          ];
          buildInputs = driverInputs;
        } ''
          ${sourceCopy}
          cd source
          ML1860_BUILD_FROM_SOURCE=1 ML1860_NIXOS_BUILD=1 ./build-driver.sh
          interpreter="$(patchelf --print-interpreter driver/rastertoqpdl-ml1865)"
          case "$interpreter" in
            /nix/store/*) ;;
            *) echo "Driver was not linked to the NixOS loader: $interpreter" >&2; exit 1 ;;
          esac
          python3 - <<'PY'
          from PIL import Image
          Image.new("RGB", (32, 32), "white").save("input.png")
          PY
          CONTENT_TYPE=image/png FINAL_CONTENT_TYPE=application/vnd.cups-raster \
            PPD="$PWD/driver/ml1865.ppd" \
            CUPS_DATADIR="${pkgs.cups}/share/cups" \
            CUPS_SERVERBIN="${pkgs.cups-filters}/lib/cups" \
            "${pkgs.cups-filters}/lib/cups/filter/imagetoraster" \
            1 printer input.png 1 "PageSize=A4 print-scaling=none" input.png > input.raster
          PPD="$PWD/driver/ml1865.ppd" "$PWD/driver/rastertoqpdl-ml1865" \
            1 photo-printer Photo 1 PageSize=A4 input.raster > output.spl
          python3 - <<'PY'
          from pathlib import Path
          raster = Path("input.raster")
          qpdl = Path("output.spl").read_bytes()
          assert raster.stat().st_size > 0, "cupsfilter produced an empty raster"
          assert qpdl.startswith(b"\x1b%-12345X@PJL"), "SpliX output is not QPDL/PJL"
          print(f"CUPS raster: {raster.stat().st_size} bytes; QPDL: {len(qpdl)} bytes")
          PY
          mkdir -p "$out/bin"
          cp driver/rastertoqpdl-ml1865 "$out/bin/"
        '';
      };
    };
}
