"""Regression check: CUPS getPrinters() does not return acceptance status."""
import unittest
from unittest.mock import patch

import app


class PrinterDiscoveryTest(unittest.TestCase):
    def test_acceptance_comes_from_full_attributes(self):
        with patch.object(app.cups, "Connection") as connection:
            connection.return_value.getPrinters.return_value = {
                "ML-1860_Series": {"printer-state": 3}
            }
            connection.return_value.getPrinterAttributes.return_value = {
                "printer-is-accepting-jobs": True, "printer-state": 3
            }
            self.assertTrue(app.printers()[0]["accepting"])


if __name__ == "__main__":
    unittest.main()
