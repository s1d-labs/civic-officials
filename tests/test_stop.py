"""`stop` is a threading.Event (scrape_hub_client.stop_flag()). An Event object is always true, so `if stop:` ends a crawler at once
and `not stop` never lets its loop start; only `stop.is_set()` tells whether the runner asked for the end. Two checks: no script uses
the flag itself as a value (its own, or another module's such as councillors.stop), and each main() asks the hub for work while the
flag is clear and does not when it is set."""
import ast
import importlib
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TASKS = ["audit", "blo", "bundle", "councillors", "directory", "ocr2", "osm", "render", "whoswho"]
FILES = [p for d in (".", "cforms", "dforms", "forms") for p in sorted((ROOT / d).glob("*.py"))]


def bare_uses(source, own):
    """Lines that read a task module's `stop` other than through an attribute (stop.is_set()). own: `stop` is this file's flag;
    otherwise the name is a local variable of the file and only <task module>.stop counts."""
    tree = ast.parse(source)
    through = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    out = []
    for n in ast.walk(tree):
        if id(n) in through or not isinstance(getattr(n, "ctx", None), ast.Load):
            continue
        if own and isinstance(n, ast.Name) and n.id == "stop":
            out.append(n.lineno)
        if isinstance(n, ast.Attribute) and n.attr == "stop" and isinstance(n.value, ast.Name) and n.value.id in TASKS:
            out.append(n.lineno)
    return sorted(out)


def test_bare_uses_finds_the_fault():
    src = "if stop:\n    pass\nwhile go and not stop:\n    pass\nif stop.is_set() or councillors.stop.is_set():\n    pass\nif councillors.stop:\n    pass\n"
    assert bare_uses(src, True) == [1, 3, 7]
    assert bare_uses(src, False) == [7]


def test_stop_is_only_read_through_is_set():
    bad = {}
    for p in FILES:
        lines = bare_uses(p.read_text(encoding="utf-8"), p.parent == ROOT and p.stem in TASKS)
        if lines:
            bad[str(p.relative_to(ROOT))] = lines
    assert bad == {}


def test_every_flag_is_an_event():
    """A new task script with its own `stop = False` belongs on the list above."""
    flags = {p.stem for p in ROOT.glob("*.py") if any(
        isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "stop" for t in n.targets) for n in ast.parse(p.read_text(encoding="utf-8")).body)}
    assert flags == set(TASKS)
    for t in TASKS:
        assert isinstance(importlib.import_module(t).stop, threading.Event)


class Hub:
    settings = {"threads": 1, "delay_ms": 0}
    run_id = 1

    def __init__(self):
        self.claims, self.closed = 0, None

    def claim(self, n, **k):
        self.claims += 1
        return []                       # an empty queue: main() ends by itself

    def metric(self, *a, **k):
        pass

    def close(self, state, note=""):
        self.closed = (state, note)

    def __getattr__(self, name):        # anything else a main() calls on the way out
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: None


@pytest.mark.parametrize("stopped", [False, True])
@pytest.mark.parametrize("task", TASKS)
def test_main_asks_for_work_unless_stopped(monkeypatch, task, stopped):
    import scrape_hub_client
    m = importlib.import_module(task)
    hub, flag = Hub(), threading.Event()
    if stopped:
        flag.set()
    monkeypatch.setenv("SCRAPE_POOL_PROJECT", f"civic-officials-{task}")
    monkeypatch.setattr(scrape_hub_client, "HubClient", lambda *a, **k: hub)
    monkeypatch.setattr(scrape_hub_client, "stop_flag", lambda *a, **k: flag)
    monkeypatch.setattr(m, "stop", m.stop)              # main() replaces it; put the module's own back afterwards
    if task == "render":                                # no Chromium here
        thing = type("B", (), {"close": lambda self: None, "stop": lambda self: None})()
        monkeypatch.setattr(m, "browser", lambda: (thing, thing, None))
    m.main()
    assert hub.claims == (0 if stopped else 1)
    assert hub.closed == (("failed", "stopped by signal") if stopped else ("finished", ""))
