"""Build found_sites.csv from the search agents' results (seeds/raw/search/out_g*.csv): bodies whose site or officials page answered
from India (HTTP 200). The start address is the officials page when there is one, else the site. Each row keeps its LGD code, and
its state comes from that code (seeds/raw/search/lgd_state.json). A page that lists several bodies (shared()) gets no name and no
LGD code: whoswho.py writes both on every row of the page, so all the officials went to the first body of the list.
Rajasthan's lsg.rajasthan.gov.in/<vdir> shell answers 200 for any address (an Angular app): those rows are left out here."""
import csv
import glob
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).parent
OUT = HERE.parent / "found_sites.csv"
DIRS = HERE.parent / "directories.json"


def ok(code_text, which):
    """Agents wrote the check either as codes ("webs:200 offi:200") or as a plain yes / no / 200 for the row."""
    t = (code_text or "").strip().lower()
    if t in ("yes", "y", "200", "ok", "true") or re.match(r"yes\b", t):
        return True
    if which == "webs" and re.match(r"200\b", t):                      # "200; RTI page 200": the first code is the site's
        return True
    if which == "offi" and re.search(r"(rti page|offi:)\s*200", t):
        return True
    m = re.search(rf"{which}:(\d+)", t)
    return bool(m and m.group(1) == "200")


# two LGD entries for one corporation (Itanagar with Naharlagun, Aizawl): their pages are not shared
SAME_BODY = {"249701": "276621", "249702": "276621", "249770": "277318"}


def address(url):
    return url.strip().split("://", 1)[-1].removeprefix("www.").rstrip("/").lower()


def shared():
    """Addresses that the search results (found sites and big cities) give for more than one body."""
    bodies = {}
    for f in glob.glob(str(HERE / "raw/search/out_*.csv")):
        for r in csv.DictReader(open(f, newline="", encoding="utf-8")):
            for url in (r.get("officials_url"), r.get("website"), r.get("url")):
                if url:
                    code = r["local_body_code"]
                    bodies.setdefault(address(url), set()).add(SAME_BODY.get(code, code))
    return {a for a, codes in bodies.items() if len(codes) > 1}


def main():
    many = shared()
    states = json.loads((HERE / "raw/search/lgd_state.json").read_text())
    state_of = {c: s for s, d in states.items() for c in d["bodies"]}
    out, seen, pdfs = [], set(), set()
    for f in sorted(glob.glob(str(HERE / "raw/search/out_g*.csv"))):
        for r in csv.DictReader(open(f, newline="", encoding="utf-8")):
            v = r.get("verified_from_india", "")
            if "(sh" in v or "lsg.rajasthan.gov.in" in (r.get("website") or ""):
                continue
            start, read_start = "", False
            if (r.get("officials_url") or "").lower().split("?")[0].endswith(".pdf"):
                pdfs.add(r["officials_url"])          # statewide PDF lists go to the directory task (directories.json)
                r = {**r, "officials_url": ""}
            if r.get("officials_url") and ok(v, "offi"):
                start, read_start = r["officials_url"], True
            elif r.get("website") and ok(v, "webs"):
                start = r["website"]
            if not start or not start.startswith("http"):
                continue
            u = urlsplit(start)
            key = (u.netloc + u.path).rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            st = state_of[r["local_body_code"]]
            one = address(start) not in many
            out.append({"domain": key, "url": start, "name": r["name"] if one else "", "kind": "Urban local body (search)",
                        "state_code": st, "jurisdiction": states[st]["name"], "lgd_code": r["local_body_code"] if one else "",
                        "read_start": "1" if read_start else ""})
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["domain", "url", "name", "kind", "state_code", "jurisdiction", "lgd_code", "read_start"])
        w.writeheader()
        w.writerows(out)
    print(len(out), "sites;", sum(1 for x in out if x["read_start"]), "start at an officials page")
    d = json.loads(DIRS.read_text())
    have = {i["payload"]["url"] for i in d}
    new = [u for u in sorted(pdfs) if u not in have]
    for u in new:
        d.append({"key": "pdf-" + hashlib.sha1(u.encode()).hexdigest()[:12], "payload": {"url": u, "method": "GET", "data": None,
                  "fmt": "pdf", "state": "", "source": "search", "label": "officials list (PDF) found by search"}})
    DIRS.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    print(len(new), "new PDF lists added to directories.json")


if __name__ == "__main__":
    main()
