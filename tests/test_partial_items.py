"""An item whose reader gives records and also a reason ("9 of 21 offices", "GP page 5: no answer") is partial: the records are stored, the
item is tried again, and after its last attempt it ends "done" with the reason in the failures (2026-12-25: it ended "done" at once)."""
import json
import zlib
from types import SimpleNamespace

import pytest

import councillors
import tess

PROJECT = "civic-officials-test"


@pytest.fixture
def work(tmp_path, monkeypatch):
    """work(run, **payload) -> (queue item, records, failure reasons, attempts used) after the pool loop, on the local stand-in hub."""
    import scrape_hub_client
    from scrape_hub_client.testhub import TestHub
    hub = TestHub(store_dir=tmp_path / "up")
    hub.start()
    for k, v in {"SCRAPE_HUB_URL": hub.url, "SCRAPE_HUB_TOKEN": "x", "SCRAPE_POOL_PROJECT": PROJECT, "SCRAPE_MAX_HOURS": "1"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("ARCHIVE_FIRST", raising=False)
    monkeypatch.setattr(scrape_hub_client, "HUB_URL", hub.url, raising=False)
    monkeypatch.setattr(councillors.time, "sleep", lambda s: None)
    monkeypatch.setattr(councillors, "stop", councillors.stop)      # main() may replace it
    failures = []
    monkeypatch.setattr(scrape_hub_client.HubClient, "failure", lambda self, kind, key, reason="", **k: failures.append(reason))
    monkeypatch.setattr(scrape_hub_client.HubClient, "clear_failure", lambda self, kind, key: failures.append(f"cleared {kind} {key}"))

    def go(run, **payload):
        item = {"key": "a-1", "payload": {"reader": "t", "url": "http://a.test/", **payload}, "status": "pending", "attempts": 0,
                "fetched": 0, "error": "", "partition_id": zlib.crc32(b"a-1") % 1_000_000, "order": 0}
        hub.state["projects"][PROJECT] = {"settings": {}}
        hub.state["queue"][PROJECT] = {"a-1": item}
        tries = []

        def run_fn(it, get):
            tries.append(it["attempts"])
            go.get = get
            return run(len(tries))
        for _ in range(8):      # one worker after the other, as the pool starts them; each ends when nothing is left to claim
            councillors.main(run_fn, "depts")
            if item["status"] == "done":
                break
            item["status"] = "pending"      # the stand-in hub does not hand failed items out again; the real one does, after 3 minutes
        return item, json.dumps(hub.state["records"].get(PROJECT, {}), default=str), failures, tries
    yield go
    hub.stop()


def offices(n):
    return [(f"t:{i}", {"type": "dept_office", "name": f"Office {i}"}) for i in range(n)]


def test_partial_item_is_tried_again_until_complete(work):
    q, recs, failures, tries = work(lambda n: (offices(2), [], "only 2 of 3 offices") if n == 1 else (offices(3), [], ""))
    assert tries == [1, 2] and failures == ["only 2 of 3 offices", "cleared depts a-1"]
    assert q["status"] == "done" and q["fetched"] == 3 and "Office 2" in recs


def test_item_that_is_never_complete_ends_after_its_attempts(work):
    q, recs, failures, tries = work(lambda n: (offices(2), [], "only 2 of 3 offices"))
    assert tries == [1, 2, 3] and q["status"] == "done" and q["fetched"] == 2 and "Office 1" in recs
    assert q["error"] == "partial after 3 attempts: only 2 of 3 offices"
    assert failures == ["only 2 of 3 offices"] * 2 + ["partial after 3 attempts: only 2 of 3 offices"]


def test_one_attempt_item_is_not_fetched_twice(work):
    q, _, failures, tries = work(lambda n: (offices(2), [], "only 2 of 3 offices"), max_attempts=1)
    assert tries == [1] and q["status"] == "done" and q["fetched"] == 2 and failures == ["partial after 1 attempts: only 2 of 3 offices"]


def test_records_of_a_partial_attempt_stay_counted(work):
    q, recs, failures, tries = work(lambda n: (offices(2), [], "only 2 of 3 offices") if n == 1 else ([], [], "no answer"))
    assert tries == [1, 2, 3] and q["status"] == "done" and q["fetched"] == 2 and "Office 1" in recs
    assert failures[-1] == "gave up after 3 attempts"


def test_failed_tesseract_is_a_reason_when_the_reader_gives_none(work, monkeypatch):
    monkeypatch.setattr(tess.subprocess, "run", lambda cmd, **kw: SimpleNamespace(returncode=codes.pop(0), stdout=""))
    codes = [0, 1, 0, 0]          # the second page of the first attempt fails

    def read(n):
        for page in (1, 2):
            tess.run([f"/tmp/p{page}.png", "-"])
        return offices(n), [], ""
    q, recs, failures, tries = work(read)
    assert tries == [1, 2] and q["status"] == "done" and q["fetched"] == 2
    assert failures == ["Tesseract failed on 1 images: p2.png", "cleared depts a-1"]


def test_failed_tesseract_of_a_saved_copy_does_not_count_for_the_live_read(work, monkeypatch):
    af = SimpleNamespace(used=[], reset=lambda: af.used.clear())
    monkeypatch.setattr(councillors.archive_first, "from_env", lambda: af)

    def read(n):
        tess.FAILED.extend(["p1.png"] if n == 1 else [])
        af.used.extend(["2026-01-01"] if n == 1 else [])
        return ([], [], "no rows") if n == 1 else (offices(2), [], "")
    q, _, failures, tries = work(read)
    assert tries == [1, 1] and q["status"] == "done" and failures == ["cleared depts a-1"]


@pytest.mark.parametrize("live,stored", [(3, 3), (1, 2)])
def test_lost_postback_of_a_saved_copy_is_asked_live(work, monkeypatch, live, stored):
    """The form fields of a saved page 1 are too old for the postback to page 2: the item runs once more on the live site. When that
    gives less, the records of the saved copies stay."""
    af = SimpleNamespace(used=[], reset=lambda: af.used.clear())
    monkeypatch.setattr(councillors.archive_first, "from_env", lambda: af)

    def down(self, method, url, **k):
        raise councillors.requests.ConnectionError("down")

    def read(n):
        if n > 1:
            return offices(live), [], "" if live == 3 else "no answer to page 2"
        af.used.append("2026-01-01")
        with monkeypatch.context() as mp:
            mp.setattr(councillors.requests.Session, "request", down)
            assert work.get("http://a.test/", method="POST", data={"page": 2}) is None
        return offices(2), [], "no answer to page 2"
    q, recs, _, tries = work(read, max_attempts=1)
    assert tries == [1, 1] and q["status"] == "done" and q["fetched"] == stored and ("archived_at" in recs) == (live < 3)


def test_kl_body_names_the_member_pages_it_did_not_read():
    class Resp:
        def __init__(self, text):
            self.text, self.content, self.url = text, text.encode(), "http://a.test/"
            self.status_code, self.headers = 200, {}

    base = "http://a.test/public/wyrw/1"
    table = "<table>" + "".join(f'<tr><td>{i}</td><td><a href="/public/wyr/view/{i}">x</a></td></tr>' for i in (1, 2, 3)) + "</table>"
    pages = {base: table, **{f"http://a.test/public/wyr/view/{i}": "<p>Ward Number / Name</p><p>Ward No. %d (A)</p>" % i for i in (1, 3)}}
    recs, _, why = councillors.kl_body({"url": base, "lb_id": "1"}, lambda u, **k: Resp(pages[u]) if u in pages else None)
    assert len(recs) == 2 and why == "1 of 3 member pages were not read"


def test_kl_body_keeps_the_record_ids_when_a_member_page_is_missing():
    class Resp:
        def __init__(self, text):
            self.text, self.content, self.url = text, text.encode(), "http://a.test/"
            self.status_code, self.headers = 200, {}

    base = "http://a.test/public/wyrw/1"
    table = "<table>" + "".join(f'<tr><td>{i}</td><td><a href="/public/wyr/view/{i}">x</a></td></tr>' for i in (1, 2, 3)) + "</table>"
    pages = {base: table, **{f"http://a.test/public/wyr/view/{i}": "<p>no ward label</p>" for i in (1, 2, 3)}}

    def ids(missing=""):
        return [rid for rid, _ in councillors.kl_body({"url": base, "lb_id": "1"}, lambda u, **k: None if u == missing else Resp(pages[u]))[0]]
    assert ids() == ["councillor:KL:1:0", "councillor:KL:1:1", "councillor:KL:1:2"]
    assert ids("http://a.test/public/wyr/view/2") == ["councillor:KL:1:0", "councillor:KL:1:2"]
