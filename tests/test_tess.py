"""tess.py: every Tesseract OCR call of the repo runs with OMP_THREAD_LIMIT=1. No Tesseract needed."""
import ast
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tess  # noqa: E402

INFO = {"--list-langs", "--version"}     # these read no page
SHELL = {"run", "Popen", "call", "check_call", "check_output", "system", "popen", "sh"}


def direct_calls(source):
    """Lines of source with a ["tesseract", ...] list or a "tesseract ..." shell command that is not one of the INFO calls."""
    out = set()
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.List):
            v = [e.value if isinstance(e, ast.Constant) else None for e in n.elts]
            if v[:1] == ["tesseract"] and (len(v) == 1 or v[1] not in INFO):
                out.add(n.lineno)
        elif isinstance(n, ast.Call) and n.args and getattr(n.func, "attr", getattr(n.func, "id", "")) in SHELL:
            if any(isinstance(e, ast.Constant) and str(e.value).startswith("tesseract ") for e in ast.walk(n.args[0])):
                out.add(n.lineno)
    return sorted(out)


def test_limit_is_set_for_the_tesseract_process_only(monkeypatch):
    monkeypatch.delenv("OMP_THREAD_LIMIT", raising=False)
    monkeypatch.setenv("TESSDATA_PREFIX", "/x")
    seen = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: seen.append((cmd, kw)))
    tess.run(["a.png", "-", "-l", "tam"], timeout=5)
    (cmd, kw), = seen
    assert cmd == ["tesseract", "a.png", "-", "-l", "tam"]
    assert (kw["env"]["OMP_THREAD_LIMIT"], kw["env"]["TESSDATA_PREFIX"], kw["timeout"]) == ("1", "/x", 5)
    assert "OMP_THREAD_LIMIT" not in os.environ


def test_direct_calls_are_found():
    for bad in ('subprocess.run(["tesseract", png, "-"])', 'cmd = ["tesseract"] + args', 'subprocess.run(["tesseract", *args])',
                'sh(f"tesseract {png} -")'):
        assert direct_calls(bad) == [1], bad
    for good in ('subprocess.run(["tesseract", "--version"])', 'shutil.which("tesseract")', 'x = "tesseract not available"',
                 'sh("apt-get install -y tesseract-ocr")', 'for t in ("tesseract", "pdftoppm"): pass', 'tess.run([png, "-"])'):
        assert direct_calls(good) == [], good


def test_every_reader_starts_tesseract_through_tess():
    files = [f for f in ROOT.rglob("*.py") if f != ROOT / "tess.py" and f.relative_to(ROOT).parts[0] != "tests"
             and not any(x.startswith(".") for x in f.relative_to(ROOT).parts)]
    bad = [f"{f.relative_to(ROOT)}:{n}" for f in files for n in direct_calls(f.read_text(encoding="utf-8"))]
    assert not bad, "start Tesseract with tess.run([...]): " + ", ".join(bad)
