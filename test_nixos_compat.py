"""Regression tests for running the printer scripts on NixOS."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent


class NixOSCompatibilityTest(unittest.TestCase):
    def test_driver_build_uses_nixos_shell(self):
        source = (ROOT / "build-driver.sh").read_text(encoding="utf-8")
        self.assertIn("nixos-env.sh", source)
        self.assertIn("ML1860_DRIVER_OUTPUT", source)

    def test_app_uses_nixos_cached_driver_override(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("ML1860_QPDL_DRIVER", source)

    def test_nixos_driver_links_the_jbig85_library(self):
        module = (ROOT / "vendor/splix/module.mk").read_text(encoding="utf-8")
        self.assertIn("ML1860_NIXOS_BUILD", module)
        self.assertIn("-ljbig85", module)

    def test_driver_build_finds_cups_ppdc_data(self):
        source = (ROOT / "build-driver.sh").read_text(encoding="utf-8")
        self.assertIn("pkg-config --variable=cups_datadir cups", source)
        self.assertIn("/ppdc", source)

    def test_nixos_driver_cache_keeps_a_nix_store_root(self):
        helper = (ROOT / "nixos-env.sh").read_text(encoding="utf-8")
        self.assertIn("'nix-command flakes' build", helper)
        self.assertIn("--out-link", helper)
        self.assertIn("checks.x86_64-linux.driver", helper)

    def test_nixos_driver_check_exercises_raster_to_qpdl(self):
        flake = (ROOT / "flake.nix").read_text(encoding="utf-8")
        self.assertIn("imagetoraster", flake)
        self.assertIn("CUPS_SERVERBIN", flake)
        self.assertIn("application/vnd.cups-raster", flake)
        self.assertIn("output.spl", flake)

    def test_nixos_shell_supplies_runtime_and_build_tools(self):
        flake = ROOT / "flake.nix"
        self.assertTrue(flake.is_file(), "A Nix flake must provide the NixOS environment")
        if not flake.is_file():
            return
        source = flake.read_text(encoding="utf-8")
        for package in ("pycups", "pillow", "cups-filters", "ghostscript", "libreoffice", "poppler-utils", "jbigkit"):
            with self.subTest(package=package):
                self.assertIn(package, source)

    def test_interactive_launcher_uses_python_from_the_environment(self):
        source = (ROOT / "start.sh").read_text(encoding="utf-8")
        self.assertNotIn("/usr/bin/python3", source)
        self.assertIn("python3", source)

    def test_background_launcher_uses_python_from_the_environment(self):
        source = (ROOT / "start-printer.sh").read_text(encoding="utf-8")
        self.assertNotIn("/usr/bin/python3", source)
        self.assertIn("python3", source)


if __name__ == "__main__":
    unittest.main()
