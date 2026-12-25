"""Stops the test run at once when poppler is missing. Without this, PDF tests fail one by one, and a reader that a test calls
(dforms/pri_od.py, for example) runs `sudo -n apt-get install poppler-utils` on the machine, because readers do that on a pool runner."""
import shutil

import pytest


def pytest_configure(config):
    missing = [t for t in ("pdftotext", "pdftoppm") if not shutil.which(t)]
    if missing:
        raise pytest.UsageError(f"the tests need {' and '.join(missing)}: install poppler-utils (macOS: brew install poppler)")
