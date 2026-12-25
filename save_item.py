"""The end of a queue item, the same for every task script: store the files, then the records, then tell the hub how the item went.

- The hub is away (a 5xx or no connection, after the client's own 4 tries): wait and go on from the same place, with the item in memory.
  Files that are stored are not sent again, and a record is given to the client only once.
- The bucket is full (507), or a file is refused: the data records are stored, without the src: / trail: records that point at the files,
  and the item ends "failed". A refused file costs one item. A full bucket ends the run, because no later item can store its files.
- The hub refuses a record (422): the item fails and the worker goes on.
"""
import contextlib
import re
import time

import requests

WAITS = (30, 60, 90, 120)       # seconds between the tries for one item, on top of the client's 15 s per call
# What a full bucket makes of the item. "pending" would give the attempt back, but then the pool hands the same item out without end while
# the bucket is full. Use "pending" only when the hub holds back the projects of a full bucket.
FULL_STATUS = "failed"


class BucketFull(RuntimeError):
    """The hub gives no upload links (507). The item is reported; the run must end as "failed"."""


def hub_status(e):
    """The HTTP code when the client gave up on a 5xx of the hub, else None. The client has only the text "hub <path>: <code>"; an error of
    the file storage ("upload of ...: HTTP 503 ...") is a different thing."""
    m = type(e) is RuntimeError and re.fullmatch(r"hub /\S*: (5\d\d)", str(e))
    return int(m[1]) if m else None


def hub_away(e):
    return isinstance(e, requests.RequestException) or hub_status(e) not in (None, 507)


class Saver:
    """kind: the failure kind of the task. stopped: a function that says whether the runner asked for the end. lock: held while the item is
    reported, for a task with threads."""

    def __init__(self, hub, kind, deadline, stopped, lock=None):
        self.hub, self.kind, self.deadline, self.stopped = hub, kind, deadline, stopped
        self.lock = lock or contextlib.nullcontext()
        self.full = False       # set as soon as the hub says so: a task with threads must not claim another item

    def save(self, item, recs, files, status, error="", fetched=None, **detail):
        """error: the reason for the failures list; without one, the item's old failure is cleared. Raises when the run must end."""
        from scrape_hub_client import HubRejected
        waits, last, full = list(WAITS), False, None
        n_files = n_recs = 0
        told = False
        while True:
            try:
                try:
                    while n_files < len(files):       # source copies can make many files: links in chunks
                        self.hub.upload_many(files[n_files:n_files + 100])
                        n_files += 100
                except Exception as e:
                    if hub_away(e):
                        raise
                    if hub_status(e) == 507:
                        full, self.full = e, True
                        self.hub.metric("bucket_full")
                    error = error or (f"bucket full: {e}" if full else f"upload refused: {type(e).__name__}: {e}")[:200]
                    status, files = FULL_STATUS if full else "failed", []
                    recs = [(rid, d) for rid, d in recs if not rid.startswith(("src:", "trail:"))]
                while n_recs < len(recs):
                    n_recs += 1                       # first: the client keeps a record for its next flush also when this flush fails
                    self.hub.record(*recs[n_recs - 1])
                with self.lock:
                    if not told:
                        self.tell(item, error, detail)
                        told = True
                    self.hub.complete([item["key"]], status, error=error, fetched=fetched)
                break
            except HubRejected as e:
                self.fail(item, recs, f"hub refused: {e}"[:200], detail)
                break
            except (requests.RequestException, RuntimeError) as e:
                if not hub_away(e):
                    raise
                if last:                              # also a batch the hub can never store: it must not wait there for the next item
                    with contextlib.suppress(requests.RequestException, RuntimeError):
                        self.fail(item, recs, f"not stored: {e}"[:200], detail)
                    raise
                last = not self.pause(waits.pop(0)) or not waits
        if full:
            raise BucketFull(str(full))

    def tell(self, item, error, detail):
        if error:
            self.hub.failure(self.kind, item["key"], error, **detail)
        else:
            self.hub.clear_failure(self.kind, item["key"])

    def fail(self, item, recs, error, detail):
        """End the item as failed without its records that still wait in the client."""
        ids = {str(rid) for rid, _ in recs}
        with self.hub.lock:
            self.hub.pending = [r for r in self.hub.pending if r["record_id"] not in ids]
        with self.lock:
            self.tell(item, error, detail)
            self.hub.complete([item["key"]], "failed", error=error)

    def pause(self, seconds):
        """False when the runner asked for the end or the time is up: then one more try, without a wait."""
        for _ in range(0, seconds, 5):
            if self.stopped() or time.time() >= self.deadline:
                return False
            time.sleep(5)
        return True
