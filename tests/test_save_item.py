"""The end of an item in every task, on the local stand-in hub with the real client: a full bucket (507), a hub that is away (502), a batch
the hub can never store (500) and a refused file (422) must not lose parsed records, and no item may stay claimed.
On 1-2 December 2026, 773 runs ended on a 507 with the item in hand."""
import importlib
import threading
import zlib

import pytest

import save_item

PROJECT = "civic-officials-test"
N = 60                          # records per item, more than the client keeps back
TASKS = ["councillors", "blo", "directory", "render", "ocr2", "whoswho"]
UPLOADS = [t for t in TASKS if t != "ocr2"]


@pytest.fixture
def world(tmp_path, monkeypatch):
    """world(task, answer) runs the task's main() on 3 items; answer(endpoint, body) gives the HTTP code of a hub error, or None."""
    import scrape_hub_client
    from scrape_hub_client import testhub

    class Hub(testhub.TestHub):
        answer = staticmethod(lambda endpoint, body: None)

        def handle(self, method, path, doc):
            code = self.answer(path.rsplit("/", 1)[-1], doc)
            if code:
                raise testhub.Reject(code, "test")
            return super().handle(method, path, doc)

    def go(task, answer, threads=1, keys="abc"):
        hub = Hub(store_dir=tmp_path / "up", threads=threads)
        hub.answer = answer
        hub.start()
        for k, v in {"SCRAPE_HUB_URL": hub.url, "SCRAPE_HUB_TOKEN": "x", "SCRAPE_POOL_PROJECT": PROJECT, "SCRAPE_MAX_HOURS": "1"}.items():
            monkeypatch.setenv(k, v)
        monkeypatch.setattr(scrape_hub_client, "HUB_URL", hub.url)
        hub.state["projects"][PROJECT] = {"settings": {}}
        q = hub.state["queue"][PROJECT] = {
            k: {"key": k, "payload": {"reader": "t", "url": f"http://{k}.test/", "doc": k, "pages": [1] * N}, "status": "pending",
                "attempts": 0, "fetched": 0, "error": "", "partition_id": zlib.crc32(k.encode()), "order": i} for i, k in enumerate(keys)}
        m = importlib.import_module(task)
        monkeypatch.setattr(m, "stop", m.stop)          # main() may replace it
        error = None
        try:
            m.main(*([reader, "depts"] if task == "councillors" else []))
        except Exception as e:
            error = e
        hub.stop()
        data = [r for r in hub.state["records"].get(PROJECT, {}) if not r.startswith(("src:", "trail:"))]
        return q, data, error, hub.state

    def parsed(key):
        return [(f"{key}:{i}", {"type": "row", "name": f"n{i}"}) for i in range(N)], [(f"{key}.html", b"x", "text/html")]

    def reader(item, *_):
        return (*parsed(item["key"]), "")

    monkeypatch.delenv("ARCHIVE_FIRST", raising=False)
    monkeypatch.setattr(scrape_hub_client.HubClient, "_egress_ip", staticmethod(lambda: ""))
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr("signal.signal", lambda *a: None)
    for t in ("blo", "directory"):
        monkeypatch.setattr(importlib.import_module(t), "run", reader)
    render, ocr2, whoswho = (importlib.import_module(t) for t in ("render", "ocr2", "whoswho"))
    thing = type("B", (), {"close": lambda self: None, "stop": lambda self: None})()
    monkeypatch.setattr(render, "browser", lambda: (thing, thing, None))
    monkeypatch.setattr(render, "render_site", lambda page, item, *a: (True, "", *parsed(item["key"]), N))
    monkeypatch.setattr(ocr2, "fetch_doc", lambda hub, key: key)
    monkeypatch.setattr(ocr2, "read_item", lambda p, key: (parsed(key)[0], ""))

    def site_run(self):
        self.records, self.files = parsed(self.item["key"])
        self.n_rows = N
        return True, ""
    monkeypatch.setattr(whoswho.Site, "run", site_run)
    return go


def first(n, *endpoints, code=502):
    """An error on the first n calls of these endpoints. The client itself tries a call 4 times."""
    calls = []

    def answer(endpoint, body):
        if endpoint in endpoints and (endpoint != "batches" or body.get("records")) and len(calls) < n:
            calls.append(endpoint)
            return code
    return answer


@pytest.mark.parametrize("task", UPLOADS)
def test_full_bucket_keeps_the_records_and_ends_the_run(world, task):
    q, data, error, state = world(task, first(10**6, "upload-urls", code=507))
    assert len(data) == N and isinstance(error, save_item.BucketFull)
    assert [i["status"] for i in q.values()] == ["failed", "pending", "pending"] and q["b"]["attempts"] == 0
    assert "bucket full" in q["a"]["error"] and state["metrics"][PROJECT]["bucket_full"] == 1
    assert not [r for r in state["records"][PROJECT] if r.startswith(("src:", "trail:"))]       # they name files that are not stored
    assert state["runs"][1]["state"] == "failed"


@pytest.mark.parametrize("task", TASKS)
def test_hub_away_for_a_while_loses_nothing(world, task):
    q, data, error, state = world(task, first(10, "upload-urls", "batches", "complete"))
    assert error is None and [i["status"] for i in q.values()] == ["done"] * 3 and len(data) == 3 * N
    assert state["runs"][1]["state"] == "finished"


def test_blo_item_with_a_part_missing_is_tried_again(world, monkeypatch):
    """Records and a reason (an OCR page that failed): the records are stored and the item is not done before its last attempt."""
    import blo
    whole = blo.run
    monkeypatch.setattr(blo, "run", lambda item, get: (*whole(item, get)[:2], "page 2 failed"))
    q, data, error, _ = world("blo", first(0), keys="a")
    assert error is None and q["a"]["status"] == "failed" and q["a"]["error"] == "page 2 failed" and len(data) == N
    assert q["a"]["fetched"] == N


def test_a_repeat_does_not_send_the_files_again(world):
    q, data, error, state = world("blo", first(10, "batches"))
    assert error is None and state["metrics"][PROJECT]["uploaded_files"] == 3


@pytest.mark.parametrize("task", TASKS)
def test_a_batch_the_hub_can_never_store_ends_the_run(world, task):
    tries = []

    def answer(endpoint, body):
        if endpoint == "batches" and any(r["record_id"] == "a:3" for r in body.get("records") or []):
            tries.append(1)
            return 500
    q, data, error, state = world(task, answer)
    assert "500" in str(error) and q["a"]["status"] == "failed" and "not stored" in q["a"]["error"]
    assert state["runs"][1]["state"] == "failed" and len(tries) == 4 * (len(save_item.WAITS) + 1)
    assert [q[k]["status"] for k in "bc"] == ["pending"] * 2


@pytest.mark.parametrize("task", UPLOADS)
def test_a_refused_file_costs_one_item_and_no_records(world, task):
    q, data, error, state = world(task, lambda endpoint, body: 422 if endpoint == "upload-urls" and body["files"][0]["path"] == "a.html" else None)
    assert error is None and [i["status"] for i in q.values()] == ["failed", "done", "done"] and len(data) == 3 * N


@pytest.mark.parametrize("task", ["councillors", "blo", "directory", "whoswho"])
def test_the_trail_hears_that_its_copies_are_not_stored(world, monkeypatch, task):
    """Else the same page in a later item gets no copy and no src: record, but its trail names the copy."""
    import provenance
    told = []
    monkeypatch.setattr(provenance.Trail, "forget", lambda self, recs: told.append({rid[0] for rid, _ in recs if rid[1] == ":"}))
    world(task, lambda endpoint, body: 422 if endpoint == "upload-urls" and body["files"][0]["path"] == "a.html" else None)
    assert told == [{"a"}]


@pytest.mark.parametrize("task", TASKS)
def test_a_refused_record_costs_one_item(world, task):
    bad = lambda endpoint, body: 422 if endpoint == "batches" and any(r["record_id"] == "a:3" for r in body.get("records") or []) else None  # noqa: E731
    q, data, error, state = world(task, bad)
    # "done": client 0.11 leaves the one record out and reports it; before, the item failed
    assert error is None and q["a"]["status"] in ("failed", "done") and [q[k]["status"] for k in "bc"] == ["done"] * 2


@pytest.mark.parametrize("value,ends_run", [(float("nan"), False), ({1}, True)])
@pytest.mark.parametrize("task", TASKS)
def test_a_record_that_is_no_json_leaves_no_item_claimed(world, monkeypatch, task, value, ends_run):
    """NaN costs one item. A type the encoder does not know is a bug in the reader: the run ends, with the item reported."""
    real = save_item.Saver.save

    def save(self, item, recs, *a, **k):
        return real(self, item, [(rid, {**d, "x": value}) if rid == "a:3" else (rid, d) for rid, d in recs], *a, **k)
    monkeypatch.setattr(save_item.Saver, "save", save)
    q, data, error, state = world(task, lambda *a: None)
    # "done": client 0.11 leaves the one record out and reports it
    if ends_run and q["a"]["status"] != "done":
        assert isinstance(error, TypeError) and [i["status"] for i in q.values()] == ["failed", "pending", "pending"]
    else:
        assert error is None and q["a"]["status"] in ("failed", "done") and [q[k]["status"] for k in "bc"] == ["done"] * 2


def test_full_bucket_stops_every_whoswho_thread(world):
    gate = threading.Barrier(4, timeout=20)

    def answer(endpoint, body):
        if endpoint == "upload-urls":
            return 507
    import whoswho
    run = whoswho.Site.run

    def together(self):         # 4 threads hold an item each before the first one hears of the full bucket
        gate.wait()
        return run(self)
    whoswho.Site.run = together
    q, data, error, state = world("whoswho", answer, threads=4, keys="abcdefgh")
    assert sorted(i["status"] for i in q.values()) == ["failed"] * 4 + ["pending"] * 4 and len(data) == 4 * N
    assert isinstance(error, save_item.BucketFull) and state["runs"][1]["state"] == "failed"


@pytest.mark.parametrize("stopped,left", [(True, 3600), (False, -1)])
def test_no_wait_after_a_stop_or_the_deadline(monkeypatch, stopped, left):
    import time

    class Hub:
        lock, pending, tries = threading.Lock(), [], 0

        def record(self, rid, data):
            self.tries += 1
            raise RuntimeError("hub /api/v1/runs/1/batches: 502")

        def clear_failure(self, *a, **k):
            pass
        failure = complete = clear_failure
    slept = []
    monkeypatch.setattr(save_item.time, "sleep", slept.append)
    hub = Hub()
    hub.complete = lambda *a, **k: hub.record(0, 0) if hub.tries < 2 else None
    with pytest.raises(RuntimeError, match="502"):
        save_item.Saver(hub, "t", time.time() + left, lambda: stopped).save({"key": "a"}, [("r", {}), ("r2", {})], [], "done")
    assert slept == [] and hub.tries == 2


def test_only_the_hub_itself_counts_as_a_hub_error():
    assert save_item.hub_status(RuntimeError("hub /api/v1/runs/7/upload-urls: 507")) == 507

    class HubError(RuntimeError):           # a later client: its own class, and the hub's reason after the code
        status = 507

    assert save_item.hub_status(HubError('hub /api/v1/runs/7/upload-urls: 507 {"detail":"bucket is full"}')) == 507
    assert save_item.hub_away(HubError("hub /api/v1/runs/7/batches: 502 Bad Gateway"))
    for text in ("upload of a.html: HTTP 503, etag - vs md5 0", "hub /api/v1/runs/7/complete: 409", "x hub /a: 500"):
        assert save_item.hub_status(RuntimeError(text)) is None
