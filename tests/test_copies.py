"""copies.py, and how audit.py and bundle.py end an item when the bucket answers 503 for a while, against the client's TestHub.
2026-12-01: 23,783 downloads got a 503 or 500; each was reported as 'copy not in the bucket' and its item closed as done."""
import gzip
import hashlib
import json
import os
import signal
import threading
import time
import zlib
from collections import Counter

import pytest

import audit
import bundle
import copies

PROJECT = "civic-officials-audit"
PAGES = [f"<table><tr><td>{i}</td><td>Shri Ram Kumar</td><td>98123456{i:02d}</td></tr></table>".encode() for i in range(20)]
SHAS = [hashlib.sha256(p).hexdigest() for p in PAGES]
SOURCES = [{"sha256": sha, "project": "civic-officials-depts", "file": f"sources/{sha[:2]}/{sha}.html.gz", "content_type": "text/html",
            "bytes": len(p), "recs": [["1", "Ram Kumar", f"98123456{i:02d}", ""]]} for i, (sha, p) in enumerate(zip(SHAS, PAGES))]


@pytest.fixture
def pool(tmp_path, monkeypatch):
    """pool.run(item) -> the queue item after the task's pool loop. pool.faults: {sha256: [status of each answer before a 200]}."""
    import scrape_hub_client
    from scrape_hub_client.testhub import TestHub

    class Hub(TestHub):
        faults, calls, before_get = {}, Counter(), staticmethod(lambda sha: None)

        def _store(self, h, method, key, body):
            sha = key.rsplit("/", 1)[-1].split(".")[0]
            if method == "GET":
                self.before_get(sha)
                if self.faults.get(sha):
                    return h._send(self.faults[sha].pop(0), {})
            return super()._store(h, method, key, body)

        def _run_call(self, run_id, what, doc):
            self.calls[what] += 1
            return super()._run_call(run_id, what, doc)

        def run(self, task, project, item, attempts=0):
            q = {"key": "k", "status": "pending", "attempts": attempts, "fetched": 0, "error": "", "partition_id": zlib.crc32(b"k"),
                 "order": 0, **item}
            self.state["projects"][project], self.state["queue"][project] = {"settings": {}}, {"k": q}
            monkeypatch.setenv("SCRAPE_POOL_PROJECT", project)
            task.main()
            return q

    hub = Hub(store_dir=tmp_path / "store")
    hub.faults, hub.calls = {}, Counter()
    for s, p in zip(SOURCES, PAGES):
        f = tmp_path / "store" / s["project"] / s["file"]
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(gzip.compress(p))
    hub.start()
    for k, v in {"SCRAPE_HUB_URL": hub.url, "SCRAPE_HUB_TOKEN": "x", "SCRAPE_MAX_HOURS": "1", "BUNDLE_DIR": str(tmp_path)}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(scrape_hub_client, "HUB_URL", hub.url, raising=False)
    monkeypatch.setattr(copies, "PAUSES", (0, 0))
    for task in (audit, bundle):
        monkeypatch.setattr(task, "stop", task.stop)
    handlers = {n: signal.getsignal(n) for n in (signal.SIGINT, signal.SIGTERM)}      # main() sets its own
    yield hub
    for n, h in handlers.items():
        signal.signal(n, h)
    hub.stop()


def records(hub):
    out = {rid: dict(r["data"]) for rid, r in hub.state["records"].get(PROJECT, {}).items()}
    for d in out.values():
        d.pop("audited_at")
    return out


def test_audit_same_records_as_one_by_one_with_one_link_call(pool):
    want = {}
    for s, p in zip(SOURCES, PAGES):
        rid, d = audit.audit_item_source(s, p)
        d.pop("audited_at")
        want[rid] = json.loads(json.dumps(d))
    pool.faults = {SHAS[3]: [503], SHAS[7]: [500, 429]}         # these come at a later try
    q = pool.run(audit, PROJECT, {"payload": {"sources": SOURCES}})
    assert q["status"] == "done" and q["fetched"] == 20 and records(pool) == want
    assert pool.calls["read-urls"] == 1 and not pool.state["failures"].get(PROJECT)


def test_audit_item_with_a_temporary_loss_is_tried_again(pool):
    pool.faults = {SHAS[3]: [503] * 99}
    q = pool.run(audit, PROJECT, {"payload": {"sources": SOURCES}})
    assert q["status"] == "failed" and q["error"] == "1 of 20 sources not read: the bucket answered 503"
    assert pool.state["failures"][PROJECT] == {("audit", f"audit:{SHAS[3]}"): "the bucket answered 503"}
    assert len(records(pool)) == 19
    q = pool.run(audit, PROJECT, {"payload": {"sources": SOURCES}}, attempts=audit.MAX_ATTEMPTS - 1)      # the last attempt
    assert q["status"] == "done" and q["fetched"] == 19 and "503" in q["error"]


def test_audit_item_with_a_copy_that_does_not_exist_is_done(pool):
    gone = {**SOURCES[0], "sha256": "0" * 64, "file": f"sources/00/{'0' * 64}.html.gz"}
    q = pool.run(audit, PROJECT, {"payload": {"sources": [gone, *SOURCES[1:]]}})
    assert q["status"] == "done" and q["fetched"] == 19 and q["error"] == ""
    assert list(pool.state["failures"][PROJECT].values()) == ["copy not in the bucket"]


def test_audit_item_cut_by_a_signal_is_not_done(pool):
    pool.before_get = lambda sha: os.kill(os.getpid(), signal.SIGTERM) if sha == SHAS[2] else None
    q = pool.run(audit, PROJECT, {"payload": {"sources": SOURCES}})
    assert q["status"] == "failed" and q["error"].startswith("stopped by signal after") and q["error"].endswith("of 20 sources")


def test_bundle_shard_with_a_temporary_loss_fails_without_a_state(pool, tmp_path):
    rows = [bundle.row(s["sha256"], f"{s['project']}/{s['file']}", f"https://a.gov.in/{i}", "", "text/html", s["bytes"], "",
                       s["project"], "", 1, [], "") for i, s in enumerate(SOURCES)]
    item = {"payload": {"kind": "shard", "shard": "s00001", "list_hash": bundle.list_hash(rows), "cols": bundle.COLS, "rows": rows}}
    pool.faults = {SHAS[3]: [503] * 99}
    q = pool.run(bundle, "civic-officials-bundle", item)
    assert q["status"] == "failed" and "the bucket answered 503" in q["error"] and not pool.state["uploads"]
    pool.faults = {}
    q = pool.run(bundle, "civic-officials-bundle", item)
    assert q["status"] == "done" and q["fetched"] == 20
    assert json.loads((tmp_path / "store/civic-officials-bundle/bundle/shards/s00001.json").read_text())["missing"] == 0


class FakeHub:
    """Links that name their number, so an old link and a new one differ."""
    def __init__(self):
        self.asked, self.settings, self.metric, self.error = [], {}, lambda *a: None, lambda *a: None

    def read_urls(self, project, keys):
        self.asked.append((project, keys))
        return {k: f"{k}#{len(self.asked)}" for k in keys}


class Answer:
    def __init__(self, status, content=b""):
        self.status_code, self.content = status, content


def test_read_keeps_the_order_and_limits_downloads_and_bytes(monkeypatch):
    monkeypatch.setattr(copies, "MAX_HELD", 100)
    sizes = [10] * 30 + [500, 60, 60] + [1] * 90        # 500 is over the limit: alone
    wanted = [(f"p{i % 2}/{i}", n) for i, n in enumerate(sizes)]
    lock, now, most, held = threading.Lock(), set(), [], []

    class Session:
        def get(self, url, timeout):
            i = int(url.split("/")[1].split("#")[0])
            with lock:
                now.add(i)
                most.append(len(now))
                held.append(sum(sizes[k] for k in now))
            time.sleep(0.002 * (i % 3))
            with lock:
                now.discard(i)
            return Answer(200, str(i).encode())
    hub = FakeHub()
    assert [(k, int(b)) for k, b in copies.read(hub, Session(), wanted)] == [(k, i) for i, (k, _) in enumerate(wanted)]
    assert max(most) <= copies.THREADS and max(most) > 1 and max(h for h in held if h != 500) <= 100 and 500 in held
    assert [(p, len(ks)) for p, ks in hub.asked] == [("p0", 50), ("p1", 50), ("p0", 12), ("p1", 11)]


def test_one_download_at_once_while_the_hub_throttles():
    hub, lock, now, most = FakeHub(), threading.Lock(), [], []

    class Session:
        def get(self, url, timeout):
            with lock:
                now.append(url)
                most.append(len(now))
            time.sleep(0.002)
            with lock:
                now.remove(url)
            return Answer(200, b"x")
    wanted = [(f"p/{i}", 1) for i in range(40)]
    hub.settings = {"throttled": True}
    assert [k for k, _ in copies.read(hub, Session(), wanted)] == [k for k, _ in wanted] and max(most) == 1
    hub.settings, most[:] = {"throttled": False}, []
    assert len(list(copies.read(hub, Session(), wanted))) == 40 and max(most) > 1


def test_an_old_link_is_replaced(monkeypatch):
    monkeypatch.setattr(copies, "PAUSES", (0, 0))

    class Session:
        def get(self, url, timeout):
            return Answer(200, b"x") if url.endswith("#2") else Answer(403)
    assert list(copies.read(FakeHub(), Session(), [("p/a", 1)])) == [("p/a", b"x")]


def test_no_new_try_after_the_time_limit(monkeypatch):
    """The limit is for the whole call: 40 copies that never come must not take 40 times the pauses."""
    monkeypatch.setattr(copies, "RETRY_S", 1)
    tries = []

    class Session:
        def get(self, url, timeout):
            tries.append(url)
            return Answer(503)
    got = list(copies.read(FakeHub(), Session(), [(f"p/{i}", 1) for i in range(40)]))
    assert len(tries) == 40 and all(isinstance(c, copies.Unavailable) for _, c in got)
