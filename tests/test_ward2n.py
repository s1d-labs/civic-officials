"""Offline tests of the ward / zone office readers of North and West India corporations (dforms/ward2n_<city>.py) and their seeds
(seeds/dept_ward2n_<city>.json). Same case format as test_ward_cities.py, with the files in tests/data/ward2n/:
  {"module": "ward2n_<city>", "payload": {...queue item payload...},
   "routes": {"<url>" or "POST <url>": "<saved file in tests/data/ward2n/>"},  # answers for fake_get (other urls answer None)
   or "pages": "<file>.pages"              # a PDF reader: its parse(pages, payload) on the page texts (a JSON list)
   "min_records": n, "min_wards": n,
   "expect": [{"post": "<regex>", "name": "<regex>", "wards": ["31", ...], "level": "ward"}]}
The saved files are small cuts of the archive.s1d.me copies (or one live answer).
"""
import json
import re

import pytest
from esw_common import ROOT, DATA, fake_get, mod

WARD = DATA / "ward2n"
CASES = sorted(WARD.glob("*.json"))
LEVELS = {"zone", "ward", "body", "division", "circle"}


def routes_of(case):
    out = {}
    for k, v in case.get("routes", {}).items():
        out[("POST", k[5:]) if k.startswith("POST ") else k] = f"ward2n/{v}"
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


def test_every_reader_has_a_case_and_a_seed():
    readers = {p.stem for p in (ROOT / "dforms").glob("ward*.py")}
    cased = {json.loads(p.read_text())["module"] for d in ("ward", "ward2n", "ward2s", "ward3") for p in (DATA / d).glob("*.json")}
    seeded = {p.stem[len("dept_"):] for p in (ROOT / "seeds").glob("dept_ward*.json")}
    assert not readers - cased and not readers - seeded


def test_mcd_west_title_row_tables():
    """MCD West zone Key Contacts, the full saved answer (bucket copy 92ee73b8..., 2026-11-12): the DC's box and 15 tables whose
    first row is the department title and second row the header. Before, only the box was read (1 record); now 1 + 37."""
    import gzip
    body = gzip.decompress((DATA / "ward2n_mcd" / "west_key_contacts_full.json.gz").read_bytes())

    class A:
        def __init__(self, b):
            self.content, self.text = b, b.decode("utf-8")

        def json(self):
            return json.loads(self.content)
    sub = json.dumps({"x": [{"menuGuide": "c8fed5c6-830c-4416-b39c-7b2b35f26a8f", "menuName": "Key Contacts"}]}).encode()
    m = mod("ward2n_mcd")
    p = {"zone": "West Zone", "url": "https://mcdonline.nic.in/portal/showSubMenu?menuguide=3e636f52-ae9f-48c6-80dc-70763595b80f"}
    recs, files, why = m.fetch(p, lambda u, *a, **k: A(sub if "showSubMenu" in u else body))
    d = [x for _, x in recs]
    assert why == "" and len(recs) == 38 and len({r for r, _ in recs}) == 38
    assert sum(1 for x in d if x.get("section") == "Engineering Department") == 12
    assert any(x.get("name") == "Col. Vinod Atri" and x["post"] == "Deputy Commissioner" for x in d)
    r = next(x for x in d if x.get("name") == "Sh. Ranjan Kumar")
    assert r["section"] == "Assessment and Collection Department" and "9868134231" in r["phone"]


def pdf(**meta):
    import io
    from pypdf import PdfWriter
    w, out = PdfWriter(), io.BytesIO()
    w.add_blank_page(72, 72)
    w.add_metadata({f"/{k}": v for k, v in meta.items()})
    w.write(out)
    return out.getvalue()


def test_the_date_of_a_list_comes_from_its_pdf(monkeypatch):
    """The corporations replace these files at the same address: the date must be the fetched file's, not the sample's."""
    from dforms import _ward, ward2n_kota, ward2n_lucknow
    pages = {m: json.loads((WARD / f).read_text()) for m, f in ((ward2n_lucknow, "lucknow_doorbhas.pages"), (ward2n_kota, "kota_north.pages"))}

    def dates(m, field, content):
        monkeypatch.setattr(_ward, "layout_pages", lambda c: pages[m])
        return {d.get(field) for _, d in m.fetch({"url": "u"}, lambda url: type("R", (), {"content": content}))[0]}
    title, made = "Doorbhas Suchi 01-02-2027.xlsx", "D:20270203101500+05'30'"
    assert dates(ward2n_lucknow, "last_updated", pdf(Title=title, CreationDate=made)) == {"2027-02-01"}
    assert dates(ward2n_lucknow, "last_updated", pdf(CreationDate=made)) == {"2027-02-03"}
    assert dates(ward2n_kota, "file_date", pdf(CreationDate=made)) == {"2027-02-03"}
    assert dates(ward2n_kota, "file_date", b"%PDF broken") == {None}


def test_marathi_assistant_posts_in_every_spelling():
    from dforms import _ward, ward2n_ahilyanagar, ward2n_amravati, ward2n_jalgaon, ward2n_kolhapur, ward2n_mirabhayandar as mira
    for a in ("सहाय्यक ", "सहायक ", "सहा. ", "सहा.", "सहा "):
        assert mira.en_post(a + "आयुक्त") == "Assistant Commissioner" and mira.en_post(a + "अभियंता") == "Assistant Engineer"
        en = [next(e for rx, e in ward2n_kolhapur.POSTS if re.search(rx, _ward.hi_norm(a + post))) for post in ("आयुक्त", "आरोग्य निरीक्षक")]
        assert en == ["Assistant Commissioner", "Assistant Health Inspector"]
        html = f"<table><tr><td>विभाग प्रमुखाचे नाव</td><td>अ ब</td></tr><tr><td>पदनाम</td><td>{a}आयुक्त</td></tr></table>"
        (_, d), = ward2n_ahilyanagar.parse(html, {"office": 1, "url": "u"})
        assert d["post"] == "Assistant Commissioner"
        html = f"<table><tr><th>Name</th><th>Designation</th><th>Mobile</th></tr><tr><td>अ ब</td><td>{a}आयुक्त झोन क्र. 1</td><td>9</td></tr></table>"
        (_, d), = ward2n_amravati.parse(html, {"url": "u"})
        assert d["post"] == "Assistant Commissioner"
        html = f"<table><tr><td>नाव</td><td>अ ब</td></tr><tr><td>हुद्दा</td><td>{a}आयुक्त तथा प्रभाग अधिकारी</td></tr></table>"
        (_, d), = ward2n_jalgaon.parse(html, {"office": 1, "url": "u"})
        assert d["post"] == "Assistant Commissioner and Ward Officer"
    assert mira.en_post("कनिष्ठ अभियंता") == "Junior Engineer"
