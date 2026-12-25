"""Readers that miss a part of their item (a page, a file, a request without an answer) say so in the reason: the pool loop then stores
what was read and tries the item again (councillors.main). Before 2026-12-25 these readers gave no reason, so the items ended as done."""
from types import SimpleNamespace

import pytest

from cforms import ka
from dforms import _esw, civic_health_in, pri_br, st_ap_portal, sub2_ap, water_dl
from esw_common import Answer


def answers(pages):
    """get() that knows these addresses only."""
    def get(url, method="GET", data=None, headers=None):
        return Answer(pages[url], url) if url in pages else None
    return get


# ---- Karnataka town sites
@pytest.mark.parametrize("down, reason, status", [("/en/", "en page did not answer", []), ("/kn/", "kn page did not answer", []),
                                                  ("/none/", "", ["no members listed"])])
def test_ka_makes_no_statement_when_a_page_is_down(down, reason, status):
    p = {"host": "x.mrc.gov.in", "url": "http://x.mrc.gov.in/en/council-members", "slug": "x-tmc", "body": "X"}
    recs, _, why = ka.fetch(p, lambda url, **k: None if down in url or url.endswith("/en") else Answer(b"<html><p>Page</p></html>", url))
    assert (why, [d["status"] for _, d in recs]) == (reason, status)


# ---- seed lists
def test_health_layers_missing_layer_fails_the_seed_item():
    ok = b'{"features": [{"attributes": {"m": 3000}}]}'
    assert len(civic_health_in.items(lambda url: Answer(ok, url))) == 4
    with pytest.raises(RuntimeError, match="centres"):
        civic_health_in.items(lambda url: Answer(ok, url) if "Hospital_Directory" in url else None)


# ---- Bihar panchayat results
OPTIONS = {"ddlDistrict": [("1", "A")], "ddlBlock": [("10", "B1"), ("11", "B2")], "ddlPanchayat": [("100", "P")]}


@pytest.fixture
def bihar(monkeypatch):
    """down: ids of the select values whose postback gets no answer; empty: those that give an answer without a row."""
    down, empty = set(), set()

    def post(get, url, h, target, form, resp=False):
        r = None if down & set(form.values()) else "page " + " ".join(form.values())
        return (r, SimpleNamespace(content=b"x", url=url)) if resp else r

    def result(html):
        rows = [] if empty & set(html.split()) else [{"जिला": "A", "प्रत्याशी का नाम": "X", "कुल प्राप्त मत": "5", "f": html}]
        return ("" if rows else "No Record"), rows, None
    monkeypatch.setattr(pri_br, "_post", post)
    monkeypatch.setattr(pri_br, "options", lambda h, name: OPTIONS.get(name, []))
    monkeypatch.setattr(pri_br, "_result", result)
    monkeypatch.setattr(pri_br, "winner", lambda rows: (rows[0], "votes"))
    monkeypatch.setattr(pri_br, "indirect_records", lambda html, resp, p, f: [] if empty & set(html.split()) else [(html, {})])
    return down, empty


def test_pri_br_names_the_postbacks_without_an_answer(bihar):
    down, empty = bihar
    get = answers({"u": b""})
    p = {"url": "u", "posts": ["3"], "district_value": "1", "phase": 1}
    q = {"url": "u", "mode": "indirect", "post": "3"}
    assert [pri_br.fetch(x, get)[2] for x in (p, q)] == ["", ""]
    empty.add("11")                       # the site answered: this block has no result row
    assert [(len(r), why) for r, _, why in (pri_br.fetch(x, get) for x in (p, q))] == [(1, ""), (1, "")]
    empty.clear()
    down.add("11")
    recs, _, why = pri_br.fetch(p, get)
    assert len(recs) == 1 and why == "block 11: no answer"
    recs, _, why = pri_br.fetch(q, get)
    assert len(recs) == 1 and "no answer" in why and "11" in why


# ---- Andhra Pradesh state portal
def test_ap_portal_gives_no_officers_without_their_departments():
    api = st_ap_portal.API
    child = b'{"dataList": [{"id": 4, "name": "A", "designation": "Collector", "masterId": 1, "contactDetails": "Phone: 0861-2331999"}]}'
    master = b'{"dataList": [{"id": 1, "name": "Nellore"}]}'
    pages = {api + "ApDistrictOfficialsChilds": child, api + "ApDistrictOfficials": master}
    (_, d), = st_ap_portal.fetch({"group": "district"}, answers(pages))[0]
    assert d["district_code"] == "515"
    for bad in (None, b"<html>error</html>", b'{"isSuccess": false, "dataList": null}'):
        got = {k: v for k, v in {**pages, api + "ApDistrictOfficials": bad}.items() if v}
        recs, _, why = st_ap_portal.fetch({"group": "district"}, answers(got))
        assert recs == [] and why == "no list ApDistrictOfficials"


# ---- AP / TG / KA district portals
def test_sub2_names_the_linked_pages_without_an_answer(monkeypatch):
    monkeypatch.setattr(sub2_ap, "links", lambda *a: [("http://x/mpdos", "block", ""), ("http://x/rdos", "subdivision", "")])
    monkeypatch.setattr(sub2_ap, "rows", lambda html, k, where: [html])
    monkeypatch.setattr(sub2_ap, "build", lambda *a: [("r", {})])
    p = {"url": "http://x/", "host": "x", "district": "D"}
    pages = {"http://x/": b"home", "http://x/mpdos": b"a", "http://x/rdos": b"b"}
    assert sub2_ap.fetch(p, answers(pages))[2] == ""
    del pages["http://x/rdos"]
    recs, _, why = sub2_ap.fetch(p, answers(pages))
    assert len(recs) == 1 and why == "1 of 2 linked pages did not answer: http://x/rdos"


# ---- Delhi Jal Board: 68 files, one record per officer
def test_water_dl_names_the_files_without_officers(monkeypatch):
    monkeypatch.setattr(_esw, "pdf_pages", lambda content: [] if content == b"bad" else [content.decode()])
    monkeypatch.setattr(water_dl, "parse", lambda pages, p: [] if pages == ["none"] else
                        [(f"r{p['ac']}", {"name": "Sh. A", "post": "SE", "ac": f"DL-AC-{p['ac']}"})])
    urls = [f"http://x/ac_{n}_a.pdf" for n in (1, 2, 3)]
    pages = dict(zip(urls, (b"ok", b"ok", b"ok")))
    assert water_dl.fetch({"urls": urls}, answers(pages))[2] == ""
    pages.update({urls[1]: b"bad", urls[2]: b"none"})
    recs, _, why = water_dl.fetch({"urls": urls}, answers(pages))
    assert len(recs) == 1 and why == "ac_2_a.pdf: not a readable pdf; ac_3_a.pdf: no officer table"
    del pages[urls[1]]
    assert water_dl.fetch({"urls": urls}, answers(pages))[0] == []
