"""Offline tests of the ward / zone office readers of corporations that had no ward-level officers before (2026-11-13, branch ward-staff) (dforms/ward3_<city>.py) and their seeds
(seeds/dept_ward3_<city>.json). Same case format as test_ward_cities.py, with the files in tests/data/ward3/:
  {"module": "ward3_<city>", "payload": {...queue item payload...},
   "routes": {"<url>" or "POST <url>": "<saved file in tests/data/ward3/>"},  # answers for fake_get (other urls answer None)
   or "pages": "<file>.pages"              # a PDF reader: its parse(pages, payload) on the page texts (a JSON list)
   "min_records": n, "min_wards": n,
   "expect": [{"post": "<regex>", "name": "<regex>", "wards": ["31", ...], "level": "ward"}]}
The saved files are small cuts of the archive.s1d.me copies (or one live answer).
"""
import json
import re

import pytest
from esw_common import DATA, fake_get, mod

WARD = DATA / "ward3"
CASES = sorted(WARD.glob("*.json"))
LEVELS = {"zone", "ward", "body", "division", "circle"}


def routes_of(case):
    out = {}
    for k, v in case.get("routes", {}).items():
        out[("POST", k[5:]) if k.startswith("POST ") else k] = f"ward3/{v}"
    return out


def check(recs, module):
    ids = [r for r, _ in recs]
    assert len(ids) == len(set(ids)), "duplicate record ids"
    for rid, d in recs:
        assert rid.startswith(f"dept:{module}:"), rid
        assert d["type"] == "dept_office" and d["dept"] == "town_body", d
        assert d.get("level") in LEVELS and d.get("source") and d.get("state") and d.get("body") and d.get("local_body_code"), d
        assert d.get("post") and d.get("area"), d
        assert d.get("name") or d.get("name_regional") or d.get("phone") or d.get("email") or d.get("address") or d.get("vacant"), d
        assert all(isinstance(w, str) and re.fullmatch(r"\d{1,3}[A-Z]?(-[A-Z0-9]+)?", w) for w in d.get("wards") or []), d
        if d["level"] == "ward":    # a ward office lists its wards, or says why it cannot (wards_note)
            assert d.get("wards") or d.get("wards_note"), d


@pytest.mark.parametrize("path", CASES, ids=[p.stem for p in CASES])
def test_reader(path):
    case = json.loads(path.read_text())
    m = mod(case["module"])
    if case.get("pages"):
        recs, why = m.parse(json.loads((WARD / case["pages"]).read_text()), case["payload"]), ""
    else:
        recs, files, why = m.fetch(case["payload"], fake_get(routes_of(case)))
    assert len(recs) >= case.get("min_records", 1), (why, len(recs))
    check(recs, case["module"])
    wards = {w for _, d in recs for w in d.get("wards") or []}
    assert len(wards) >= case.get("min_wards", 0), sorted(wards)
    for e in case.get("expect", []):
        hit = [d for _, d in recs
               if re.search(e.get("post", ""), d.get("post", ""), re.I) and re.search(e.get("name", ""), d.get("name", ""), re.I)
               and (not e.get("level") or d["level"] == e["level"]) and set(e.get("wards", [])) <= set(d.get("wards") or [])]
        assert hit, e


def test_kamrc_staff_keeps_clerical_rows():
    """Kalaburagi city staff page, the full saved page (tests/data/audit/ward3_kamrc_staff.html = bucket copy 9e20b975...): 97 staff
    rows with a name (96 with a mobile). Before, the 24 clerical rows (office managers, office assistants ...) were left out (73)."""
    from dforms import ward3_kamrc_staff as m
    html = (DATA / "audit" / "ward3_kamrc_staff.html").read_text(encoding="utf-8")
    recs = m.parse(html, {"city": "kalaburagi", "url": "http://www.kalaburagicity.mrc.gov.in/en/city-staff"})
    assert len(recs) == 97 and len({r for r, _ in recs}) == 97
    cl = [d for _, d in recs if d.get("clerical")]
    assert len(cl) == 24 and all(d["role"] == "staff" and d.get("name") for d in cl)
    assert sum(1 for d in cl if d.get("phone")) == 23         # one office manager has no number on the page
    assert any(d["name"] == "ಶ್ರೀ ನೀಲಕಂಠರಾಯ" and d["phone"] == "9980881996" for d in cl)


def test_ahmedabad_sections_and_portfolios_over_a_page_end():
    """The 21 saved pages: 7 officers lost the portfolio lines after a page end, and titles such as "Tax Department" in the middle of
    a page were not seen, so 118 of 135 officers had a wrong section ("SRFDCL", "GKM", "Officer Co-Ordination")."""
    from dforms import ward3_ahmedabad as m
    recs = m.parse(json.loads((WARD / "ahmedabad_directory.pages").read_text()), {"url": "u"})
    d = {r.split(":", 2)[2]: x for r, x in recs}
    assert d["zone:amrutesh"]["portfolio"].endswith("Mission (SBM); Central Workshop; Central Store; SRFDCL")
    assert d["body:bcparmar"]["portfolio"].startswith("Dy. MC- SOUTH; ZONE; HEALTH")
    assert d["body:arjavjshah"]["section"] == "MUNICIPAL COMMISSIONER & DEPUTY MUNICIPAL COMMISSIONER"
    assert d["ward:hemantbalat"]["section"] == "Assistant Municipal Commissioner" and "portfolio" not in d["body:amishshah"]
    assert [d[k]["section"] for k in ("body:dbanerjee", "body:cewrm", "body:planningofficer", "body:manishtrivedi")] == [
        "Tax Department", "Engineering Department", "Planning Department", "AMC (MET)"]
    assert len({x["section"] for x in d.values()}) == 31
    # the mobile ran into the email cell
    assert (d["zone:rpjoshi"]["email"], d["zone:rpjoshi"]["phone"]) == ("rpjoshi@ahmedabadcity.gov.in", "9978404994")
