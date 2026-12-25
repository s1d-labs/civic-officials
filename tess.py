"""One way to start Tesseract for every OCR reader: a single OpenMP thread per process.

Tesseract starts one OpenMP thread per CPU, and those threads spin while they wait for each other. The readers already read
pages in parallel, so with more than one Tesseract at a time the CPUs do little but wait. The limit goes into the environment of
the Tesseract process only: set for the whole process it would also slow down EasyOCR / PyTorch (ocr2.py).
"""
import os
import subprocess


def run(args, **kw):
    """`tesseract ARGS`, output captured as text; kw goes to subprocess.run (timeout)."""
    return subprocess.run(["tesseract", *args], capture_output=True, text=True,
                          env={**os.environ, "OMP_THREAD_LIMIT": "1"}, **kw)
