"""A whoswho project must always run out of work. The hub offers a project to workers while it has pending items or failed items with
attempts left, so a task that leaves failed items alone is started again and again for nothing (2026-12-25)."""
import signal
import sys
import threading
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import whoswho  # noqa: E402

HUB_MAX_ATTEMPTS = 40       # RETRY_MAX_ATTEMPTS in s1d-labs/scrape-hub


class Hub:
    """The hub's queue rules: pending first; failed ones only with retry_failed. The 3-minute wait before a retry is left out."""
    settings = {"threads": 1, "delay_ms": 0}
    run_id = 1

    def __init__(self, keys):
        self.q = {k: {"status": "pending", "attempts": 0} for k in keys}
        self.gave_up = []

    def claimable(self):
        return [k for k, i in self.q.items() if i["status"] == "pending" or (i["status"] == "failed" and i["attempts"] < HUB_MAX_ATTEMPTS)]

    def claim(self, n, steal=False, retry_failed=False):
        ready = [k for k, i in self.q.items() if i["status"] == "pending"]
        if not ready and steal and retry_failed:
            ready = self.claimable()
        out = []
        for k in ready[:n]:
            self.q[k]["status"] = "claimed"
            self.q[k]["attempts"] += 1
            out.append({"key": k, "payload": {"url": f"https://{k}/"}, "attempts": self.q[k]["attempts"]})
        return out

    def complete(self, keys, status, **_):
        for k in keys:
            self.q[k]["status"] = status

    def failure(self, kind, key, reason, **_):
        if reason.startswith("gave up"):
            self.gave_up.append(key)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: None


@pytest.mark.parametrize("project", ["civic-officials-ulbs", "civic-officials-dm-abroad", "civic-officials-in"])
def test_no_claimable_item_is_left_when_every_site_is_down(monkeypatch, project):
    hub, visits = Hub(["a.gov.in", "b.gov.in"]), []

    def down(self):
        visits.append(self.item["key"])
        return False, "ConnectTimeout"

    client = types.SimpleNamespace(HubClient=lambda *a, **k: hub, HubRejected=RuntimeError, stop_flag=threading.Event)
    monkeypatch.setitem(sys.modules, "scrape_hub_client", client)
    monkeypatch.setenv("SCRAPE_POOL_PROJECT", project)
    monkeypatch.setattr(whoswho.Site, "run", down)
    monkeypatch.setattr(whoswho, "stop", whoswho.stop)      # main() may replace it
    monkeypatch.setattr(signal, "signal", lambda *a: None)
    whoswho.main()
    assert hub.claimable() == []
    assert sorted(hub.gave_up) == ["a.gov.in", "b.gov.in"]
    assert len(visits) == 2 * whoswho.MAX_ATTEMPTS


class Page:
    status_code, encoding, headers = 200, "utf-8", {"content-type": "text/html"}

    def __init__(self, url):
        self.url, self.content = url, b"<html><title>Town</title></html>"
        self.text = self.content.decode()


def test_site_stopped_by_the_runner_is_not_done(monkeypatch):
    """The runner's stop signal ends the page loop early: the item must be tried again, with the pages read so far kept."""
    monkeypatch.setattr(whoswho, "stop", False)
    session = types.SimpleNamespace(request=lambda method, url, **k: Page(url))
    item = {"key": "a", "payload": {"url": "https://a.gov.in/"}}
    site = whoswho.Site(None, session, item, 0)
    assert site.run() == (True, "") and len(site.records) > 1
    site = whoswho.Site(None, session, item, 0)
    monkeypatch.setattr(whoswho, "candidate_links", lambda *a, **k: setattr(whoswho, "stop", True) or [])
    assert site.run() == (False, "stopped before the last page") and len(site.records) == 1


def test_worker_completes_certificate_chains(monkeypatch):
    """The pool worker uses the bundle with certs/, as --local does; without it such sites were read without a certificate check."""
    hub, seen = Hub(["a.gov.in"]), []
    client = types.SimpleNamespace(HubClient=lambda *a, **k: hub, HubRejected=RuntimeError, stop_flag=threading.Event)
    monkeypatch.setitem(sys.modules, "scrape_hub_client", client)
    monkeypatch.setenv("SCRAPE_POOL_PROJECT", "civic-officials-ulbs")
    monkeypatch.setattr(whoswho.Site, "run", lambda self: seen.append(self.s.verify) or (True, ""))
    monkeypatch.setattr(whoswho, "stop", False)
    monkeypatch.setattr(signal, "signal", lambda *a: None)
    whoswho.main()
    assert seen == [whoswho.trust()] and seen[0] is not True
