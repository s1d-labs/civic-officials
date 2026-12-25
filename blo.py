"""Task `blo`: Booth Level Officers from the public lists of state Chief Electoral Officers. One queue item = one file or page.
Payload: {"url", "kind", "state", ...}. Kinds:
- "ka-ac-json": Karnataka ceo.karnataka.gov.in/blo_data/ac/<AC>.json; parts = [part, station, BLO, phone, supervisor, phone,
  AERO, phone, ERO, phone].
- "html-table": any page whose tables list BLOs (Puducherry, Lakshadweep, ...): rows as in whoswho, tagged with the AC in the payload.
- "pdf": the file goes to the bucket, each page's text becomes a record (parsed later on the box).
Records: one per part ("blo:<state>:<ac>:<part>") with state, ac_no, ac_name, district, part_no, station, blo_name, blo_phone and the
supervising officers. Every answer is kept in the bucket under blo/<state>/.
`python blo.py --local '<payload json>'` runs one item without the hub.
"""
import gzip
import hashlib
import importlib
import io
import json
import os
import re
import signal
import sys
import time

import requests

from certs_trust import trust
import provenance

from forms import aspnet
from officials import normalise, tables

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; s1d-labs public records; +https://labs.s1d.me)"}
PLAIN_UA = "s1d-labs-public-records/1.0 (+https://labs.s1d.me)"
stop = False


def on_signal(*_):
    global stop
    stop = True


def ka_ac(doc, p):
    out = []
    for row in doc.get("parts") or []:
        row = list(row) + [""] * (10 - len(row))
        part = str(row[0])
        out.append((f"blo:KA:{doc.get('no')}:{part}", {
            "type": "blo", "state": "KA", "ac_no": doc.get("no"), "ac_name": doc.get("name"), "district": doc.get("district"),
            "part_no": part, "station": row[1], "blo_name": row[2], "blo_phone": str(row[3]),
            "supervisor_name": row[4], "supervisor_phone": str(row[5]), "aero_name": row[6], "aero_phone": str(row[7]),
            "ero_name": row[8], "ero_phone": str(row[9]), "version": doc.get("version"), "url": p["url"]}))
    return out


PART_K = re.compile(r"part|booth|मतदान केंद्र क्र|भाग", re.I)
STATION_K = re.compile(r"station|polling|केंद्र का नाम|location", re.I)
NAME_K = re.compile(r"blo.*name|name.*blo|officer.*name|^name$|नाम", re.I)
PHONE_K = re.compile(r"mobile|contact|phone|मोबाइल", re.I)


def pick(cells, rx, skip=()):
    for k, v in cells.items():
        if rx.search(k or "") and k not in skip and v:
            return k, v
    return None, ""


def form_rows(p, rows):
    """Rows from a forms/<state>.py reader -> blo records (common fields from whichever columns carry them)."""
    out = []
    for i, r in enumerate(rows):
        c = r.get("cells") or {}
        pk, part = pick(c, PART_K)
        sk, station = pick(c, STATION_K, skip=(pk,))
        _, name = pick(c, NAME_K, skip=(pk, sk))
        _, phone = pick(c, PHONE_K)
        part = r.get("part_no") or part
        rec = {"type": "blo", "state": p["state"], "url": p.get("url", ""), "ac_no": r.get("ac_no", p.get("ac_no")),
               "ac_name": r.get("ac_name", p.get("ac_name")), "district": r.get("district", p.get("district")), "part_no": part,
               "station": r.get("station") or station, "blo_name": r.get("blo_name") or name, "blo_phone": r.get("blo_phone") or phone,
               **({"designation": r["designation"]} if r.get("designation") else {}),
               **{k: r[k] for k in ("ocr", "page") if k in r}, "cells": c,
               **{k: r[k] for k in ("src_pos", "src_url", "src_sha256", "src", "method") if r.get(k)}}
        out.append((f"blo:{p['state']}:{rec['ac_no']}:{part or i}", rec))
    return out


def run_form(item, get=None):
    """forms/<x>.py: read(session, payload, hub) -> (rows, files, why) when the reader saves files (blo2_pdf, blo2_ocr),
    else fetch(session, payload) -> rows."""
    p = item["payload"]
    mod = importlib.import_module("forms." + p["kind"].split("-", 1)[1])
    s = mod.new_session() if hasattr(mod, "new_session") else aspnet.session()
    if getattr(get, "trail", None) is not None:      # the reader's own session: every answer it gets goes into the source trail
        s.hooks["response"].append(provenance.hook(get.trail))
    if hasattr(mod, "read"):
        rows, files, why = mod.read(s, p, getattr(get, "hub", None))
        return form_rows(p, rows), files, "" if rows else (why or "no rows")
    rows = mod.fetch(s, p)
    return form_rows(p, rows), [], "" if rows else "no rows"


def reader_method(p):
    """METHOD of the forms/<x>.py reader of a "form-<x>" item (built-in kinds set "method" on each record)."""
    k = p.get("kind", "")
    if not k.startswith("form-"):
        return ""
    return getattr(sys.modules.get("forms." + k.split("-", 1)[1]), "METHOD", "") or ""


def run(item, get):
    p = item["payload"]
    if p.get("kind", "").startswith("form-"):
        return run_form(item, get)
    r = get(p.get("method", "GET"), p["url"], p.get("data"))
    if r is None:
        return [], [], "no answer"
    key = hashlib.sha1(json.dumps(p, sort_keys=True).encode()).hexdigest()[:16]
    kind, st = p.get("kind", "html-table"), p.get("state", "xx")
    recs = []
    if kind == "pdf":
        files = [(f"blo/{st}/{key}.pdf", r.content, "application/pdf")]
        from pypdf import PdfReader
        try:
            pages = [(pg.extract_text() or "") for pg in PdfReader(io.BytesIO(r.content)).pages]
        except Exception:
            pages = []
        for i, text in enumerate(pages, 1):
            recs.append((f"blo:{st}:{key}:p{i}", {"type": "blo_pdf_page", "state": st, "url": p["url"], "page": i, "text": text,
                                                  "file": files[0][0], **{k: p[k] for k in ("ac_no", "label") if k in p},
                                                  "src_pos": {"page": i}, "method": "pdf text (pypdf, one record per page)"}))
        return recs, files, ""
    files = [(f"blo/{st}/{key}.{'json' if kind.endswith('json') else 'html'}.gz", gzip.compress(r.content), "application/gzip")]
    if kind == "ka-ac-json":
        try:
            recs = ka_ac(r.json(), p)
            for i, (_, d) in enumerate(recs):
                d["src_pos"], d["method"] = {"key": "parts", "index": i}, "json api"
        except ValueError:
            return [], files, "not JSON"
    else:
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding or "utf-8"
        text = r.text
        if kind == "json-html":          # Kerala show_blo: {"selectHtml": "<table>...</table>"}
            try:
                text = r.json().get("selectHtml") or ""
            except ValueError:
                return [], files, "not JSON"
        n = 0
        for t in tables(text):
            for cells, tp in zip(t["rows"], t["pos"]):
                f = normalise(cells)
                rid = f"blo:{st}:{p['booth_id']}:{n}" if p.get("booth_id") else f"blo:{st}:{key}:{n}"
                recs.append((rid, {"type": "blo", "state": st, "url": p["url"], "category": t["caption"],
                                                     **{k: p[k] for k in ("ac_no", "ac_name", "district", "part_no", "station", "booth_id") if k in p},
                                                     "blo_name": f.get("name", ""), "blo_phone": f.get("phone", ""), "cells": cells,
                                                     "src_pos": ({"field": "selectHtml"} if kind == "json-html" else {}) | tp,
                                                     "method": "json api + html table" if kind == "json-html" else "html table"}))
                n += 1
    return recs, files, "" if recs else "no rows"


def main():
    from scrape_hub_client import HubClient
    project = os.environ["SCRAPE_POOL_PROJECT"]
    deadline = time.time() + float(os.environ.get("SCRAPE_MAX_HOURS", "1")) * 3600 - 300
    hub = HubClient(project, job_index=int(os.environ.get("SCRAPE_JOB_INDEX", 0)), total_jobs=int(os.environ.get("SCRAPE_TOTAL_JOBS", 1)))
    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    s = requests.Session()
    s.verify = trust()
    s.headers.update(HEADERS)
    trail = provenance.Trail(os.environ.get("SCRAPE_TASK", "blo"), project, getattr(hub, "run_id", ""), getattr(hub, "known", None))

    def get(method, url, data):
        t = time.time()
        try:
            r = s.request(method, url, data=data, timeout=(20, 120))
            if r.status_code == 406:
                hub.metric("http_406_plain_retry")
                r = s.request(method, url, data=data, timeout=(20, 120), headers={"User-Agent": PLAIN_UA})
        except requests.RequestException:
            hub.metric("http_error")
            hub.error()
            return None
        hub.metric("n_http")
        hub.metric("t_http_s", time.time() - t)
        time.sleep(max(0.5, hub.settings.get("delay_ms", 0) / 1000))
        if r.status_code != 200:
            hub.metric(f"http_{r.status_code}")
            if r.status_code in (403, 429, 503):
                hub.block()
            return None
        trail.note(r, url, method, data)
        return r
    get.hub = hub      # readers that keep their files in the bucket (forms/blo2_ocr.py) read them back through the hub
    get.trail = trail  # forms/*.py readers use their own session: run_form hooks it into the trail

    try:
        while time.time() < deadline and not stop:
            if hub.settings.get("paused"):
                time.sleep(30)
                continue
            try:
                items = hub.claim(1, steal=True, retry_failed=True)
            except requests.RequestException:      # hub slow under load: wait and ask again instead of ending the run
                time.sleep(30)
                continue
            if not items:
                break
            item = items[0]
            if item.get("attempts", 0) > 3:
                hub.failure("blo", item["key"], "gave up after 3 attempts", url=item["payload"].get("url", ""))
                hub.complete([item["key"]], "done", fetched=0)
                continue
            trail.begin(item, item["payload"].get("reader") or item["payload"].get("kind") or "")
            try:
                recs, files, why = run(item, get)
            except Exception as e:
                recs, files, why = [], [], f"{type(e).__name__}: {e}"[:200]
            n_data = len(recs)
            recs, files = trail.finish(recs, files, reader_method(item["payload"]))
            for attempt in range(5):
                try:
                    for i in range(0, len(files), 100):      # source copies can make many files: links in chunks
                        hub.upload_many(files[i:i + 100])
                    for rid, data in recs:
                        hub.record(rid, data)
                    if why and not n_data:
                        hub.failure("blo", item["key"], why, url=item["payload"].get("url", ""))
                        hub.complete([item["key"]], "failed", error=why)
                    else:
                        hub.complete([item["key"]], "done", fetched=n_data)
                    break
                except requests.RequestException:  # same item again after a pause; records are keyed, so a repeat is harmless
                    time.sleep(30 * (attempt + 1))
        hub.close("finished" if not stop else "failed", "" if not stop else "stopped by signal")
    except BaseException as e:
        hub.close("failed", f"{type(e).__name__}: {e}"[:200])
        raise


def local(payload):
    s = requests.Session()
    s.verify = trust()
    s.headers.update(HEADERS)
    recs, files, why = run({"key": "local", "payload": json.loads(payload)}, lambda m, u, d: s.request(m, u, data=d, timeout=(20, 120)))
    print(json.dumps({"why": why, "records": len(recs), "files": [f[0] for f in files]}))
    for rid, d in recs[:3]:
        print(rid, {k: d.get(k) for k in ("ac_name", "part_no", "station", "blo_name", "blo_phone")})


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--local":
        local(sys.argv[2])
    else:
        sys.exit(main())
