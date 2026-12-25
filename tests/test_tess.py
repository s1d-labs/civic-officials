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


def direct_calls(source):
    """Lines of source with a ["tesseract", ...] command that is not one of the INFO calls."""
    out = []
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, (ast.List, ast.Tuple)) and len(n.elts) > 1:
            v = [e.value if isinstance(e, ast.Constant) else None for e in n.elts]
            if v[0] == "tesseract" and v[1] not in INFO:
                out.append(n.lineno)
    return out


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


def test_every_reader_starts_tesseract_through_tess():
    assert direct_calls('subprocess.run(["tesseract", png, "-"])\nsubprocess.run(["tesseract", "--version"])') == [1]
    files = [f for f in ROOT.rglob("*.py") if f != ROOT / "tess.py" and f.relative_to(ROOT).parts[0] != "tests"
             and not any(x.startswith(".") for x in f.relative_to(ROOT).parts)]
    bad = [f"{f.relative_to(ROOT)}:{n}" for f in files for n in direct_calls(f.read_text(encoding="utf-8"))]
    assert not bad, "start Tesseract with tess.run([...]): " + ", ".join(bad)
