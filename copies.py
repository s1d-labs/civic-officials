"""Saved source copies from the family bucket, for the tasks that read many of them (audit.py, bundle.py).

THREADS downloads run at once, and the copies come back in the order asked, so a task parses and reports in one thread. Read links
are asked once per project for up to LINKS_PER_CALL keys. Only a 404 says that a copy is not in the bucket. Any other answer, or no
answer, is a temporary fault: the download is tried again after a growing pause, until RETRY_S after the first fault of the call.
A copy that then still does not come is an Unavailable, and the task must end its item as failed, so that the hub gives it out again.
While the hub throttles the project (many 403 / 429 / 503 answers in the last minutes, all workers counted), one download runs at once.
"""
import random
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import requests

THREADS = 8                     # per worker; up to 8 workers run, and the bucket has answered 503 to fewer downloads than that
LINKS_PER_CALL = 100            # the hub's read-urls takes at most 100 keys
MAX_HELD = 64 << 20             # original bytes asked for and not used yet; a larger copy is read alone
PAUSES = (2, 4, 8, 16, 30, 60)  # seconds before each new try
RETRY_S = 120


class Unavailable(Exception):
    """The bucket did not give the copy, for a temporary reason."""


def read(hub, session, wanted, stopped=lambda: False):
    """(key, copy) for each (key, size) in `wanted`, in that order. key: '<project>/...'; size: the original bytes, 0 = not known.
    copy: the stored bytes, None (not in the bucket) or an Unavailable."""
    clock, closed = {}, threading.Event()

    def links(keys):
        by_project = {}
        for k in dict.fromkeys(keys):
            by_project.setdefault(k.split("/", 1)[0], []).append(k)
        return {k: url for project, ks in by_project.items() for k, url in hub.read_urls(project, ks).items()}

    def download(key, url):
        for pause in (*PAUSES, None):
            t, status = time.time(), None
            try:
                r = session.get(url, timeout=(20, 300))
                status = r.status_code
                hub.metric("n_http")
                hub.metric("t_http_s", time.time() - t)
                if status == 200:
                    return r.content
                if status == 404:
                    return None
                hub.metric(f"http_{status}")
                why = f"the bucket answered {status}"
            except requests.RequestException as e:
                hub.metric("http_error")
                hub.error()
                why = f"no answer from the bucket: {type(e).__name__}"
            end = clock.setdefault("end", time.time() + RETRY_S)
            if pause is None or time.time() + pause > end:
                return Unavailable(why)
            for _ in range(round(pause * random.uniform(0.5, 1.5))):
                if stopped() or closed.wait(1):
                    return Unavailable(why)
            if status == 403:       # the link can be too old
                url = links([key])[key]

    pool = ThreadPoolExecutor(THREADS)
    try:
        for i in range(0, len(wanted), LINKS_PER_CALL):
            todo, running, held = deque(wanted[i:i + LINKS_PER_CALL]), deque(), 0
            urls = links([k for k, _ in todo])
            while todo or running:
                ahead = 1 if hub.settings.get("throttled") else 2 * THREADS
                while todo and len(running) < ahead and (not running or held + todo[0][1] <= MAX_HELD):
                    key, size = todo.popleft()
                    running.append((key, size, pool.submit(download, key, urls[key])))
                    held += size
                key, size, job = running.popleft()
                yield key, job.result()
                held -= size
    finally:
        closed.set()
        pool.shutdown(wait=False, cancel_futures=True)
