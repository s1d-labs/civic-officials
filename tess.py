"""One way to start Tesseract for every OCR reader: a single OpenMP thread per process.

Tesseract starts one OpenMP thread per CPU, and those threads spin while they wait for each other. The readers already read
pages in parallel, so with more than one Tesseract at a time the CPUs do little but wait. The limit goes into the environment of
the Tesseract process only: set for the whole process it would also slow down EasyOCR / PyTorch (ocr2.py).
page_text() reads one PDF page and tells a page that failed (None) from a page without text ("").
run() notes the calls that ended with an error in FAILED: most readers take the empty output for a page without text, so the item loop
(councillors.main) empties the list before an item and gives error_reason() when the reader gave no reason.
"""
import os
import subprocess

FAILED = []         # the image names of the calls that ended with an error


def run(args, **kw):
    """`tesseract ARGS`, output captured as text; kw goes to subprocess.run (timeout)."""
    r = subprocess.run(["tesseract", *args], capture_output=True, text=True,
                       env={**os.environ, "OMP_THREAD_LIMIT": "1"}, **kw)
    if r.returncode:
        FAILED.append(os.path.basename(str(args[0])))
    return r


def error_reason():
    """The item's reason for the Tesseract calls that ended with an error, or ""."""
    return f"Tesseract failed on {len(FAILED)} images: {', '.join(FAILED[:5])}" if FAILED else ""


def page_text(pdf, page, tmp, lang, timeout):
    """Text of one PDF page (pdftoppm 300 dpi grey, --psm 6), or None when pdftoppm or Tesseract failed or took too long."""
    base = os.path.join(tmp, f"p{page}")
    try:
        r = subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", "-singlefile", "-f", str(page), "-l", str(page), pdf, base],
                           capture_output=True, timeout=300)
        if r.returncode:
            return None
        r = run([base + ".png", "-", "-l", lang, "--psm", "6"], timeout=timeout)
        return None if r.returncode else r.stdout
    except subprocess.TimeoutExpired:
        return None


def lost_pages(texts):
    """The item's reason for the pages of [(page, text or None)] that were not read, or ""."""
    lost = [str(pg) for pg, t in texts if t is None]
    return f"OCR failed on {len(lost)} of {len(texts)} pages: {', '.join(lost)}" if lost else ""
