"""Readers that miss a part of their item (a page, a file, a request without an answer) say so in the reason: the pool loop then stores
what was read and tries the item again (councillors.main). Before 2026-12-25 these readers gave no reason, so the items ended as done."""
from types import SimpleNamespace

import pytest

import directory
from cforms import ka, pri_ka
from dforms import (_esw, civic_health_in, court_dcourts, leg_od, pri_br, pri_mp, st_ap_portal, st_br_police, sub2_ap, sub2_cg, ulb2_as,
                    ulb_as, water_dl)
from esw_common import DATA, Answer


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


# ---- eGramSwaraj members (Karnataka)
def test_pri_ka_counts_the_failed_member_lists():
    member = b'[{"electedname": "A", "designationname": "President"}]'

    def get(failing):
        def g(url, method="GET", data=None, headers=None):
            if "ElectedStateReport" in url:
                return Answer(b'[{"code": "30", "maleCount": "1", "femaleCount": "1"}]', url)
            return None if failing in url else Answer(member if "code=506&" in url else b"[]", url)
        return g
    p = {"state": "GA", "state_code": "30", "lgd_code": "506", "district": "North Goa"}
    assert [(len(r), why) for r, _, why in [pri_ka.fetch(p, get("none"))]] == [(1, "")]
    recs, _, why = pri_ka.fetch(p, get("level=V"))
    assert len(recs) == 1 and why.endswith("member lists did not answer") and not why.startswith("0 ")


# ---- district courts
def test_court_names_the_page_without_an_answer():
    p = {"url": "https://x.dcourts.gov.in/", "state": "CG", "district": "X"}
    judges, contact = (p["url"] + x for x in ("list-of-judges/", "contact-us/"))
    pages = {contact: (DATA / "court_dcourts_kabirdham_contact.html").read_bytes(), judges: b"<html></html>"}
    recs, _, why = court_dcourts.fetch(p, answers(pages))
    assert recs and why == ""                       # the judges page answered: it lists nobody
    del pages[judges]
    recs, _, why = court_dcourts.fetch(p, answers(pages))
    assert recs and why == "no answer /list-of-judges/"


# ---- lists of several pages
def test_leg_od_names_the_page_without_an_answer():
    page = (DATA / "leg" / "od_p1.html").read_bytes()
    recs, _, why = leg_od.fetch({"url": "u"}, lambda url, method="GET", data=None: Answer(page, url) if method == "GET" else None)
    assert recs and why == "no answer to page 2"


@pytest.mark.parametrize("bad, note", [(None, "page 2: no answer"), (b"<html>error</html>", "page 2: not json")])
def test_br_police_names_the_page_without_an_answer(monkeypatch, bad, note):
    monkeypatch.setattr(st_br_police.time, "sleep", lambda s: None)
    pages = {st_br_police.URLS["phq"].format(1): (DATA / "st_br_police_phq_p1.json").read_bytes()}
    if bad:
        pages[st_br_police.URLS["phq"].format(2)] = bad
    recs, _, why = st_br_police.fetch({"which": "phq"}, answers(pages))
    assert len(recs) == 20 and why == note


# ---- Madhya Pradesh panchayats
def test_pri_mp_names_the_bodies_without_an_answer(monkeypatch):
    monkeypatch.setattr(pri_mp, "search_page", lambda get, typ: ("s", {}))
    monkeypatch.setattr(pri_mp, "records", lambda html, *a: [(html, {})] if html else [])
    home = '<input name="ctl00$ContentPlaceHolder1$HdnOffieID" value="%s">'
    down = set()

    def get(url, method="GET", data=None):
        if "GpZones" in url:
            return Answer(b'{"rows": [[1, "A"], [2, "B"], [3, "C"]]}', url)
        if method == "POST":
            gp = data["ctl00$ContentPlaceHolder1$hdnGp"]
            return None if gp in down else Answer((home % (0 if gp == "2" else gp)).encode(), url)
        return None if "OID=1&" in url and "cards" in down else Answer(b"" if "OID=3&" in url else b"r", url)
    p = {"kind": "janpad", "district_id": 33, "janpad_id": 24235}
    assert pri_mp.fetch(p, get)[2] == ""               # 2 has no office, 3 has no cards: these are answers
    down.add("3")
    recs, _, why = pri_mp.fetch(p, get)
    assert len(recs) == 1 and why == "gp 3: no answer"
    down.add("cards")
    recs, _, why = pri_mp.fetch(p, get)
    assert recs == [] and why == "gp 1: no answer; gp 2: no body page; gp 3: no answer"


# ---- Chhattisgarh revenue officers
def test_sub2_cg_names_the_post_lists_without_an_answer(monkeypatch):
    monkeypatch.setattr(sub2_cg, "designations", lambda html: list(sub2_cg.POSTS))
    monkeypatch.setattr(sub2_cg, "rows", lambda html, where: [("", "A", "9425000000")])
    monkeypatch.setattr(sub2_cg, "build", lambda *a: [("r", {})])
    down = {"008"}

    def get(url, method="GET", data=None):
        return None if (data or {}).get("ddlDesignation") in down else Answer(b"<html></html>", url)
    p = {"district_id": "44"}
    recs, _, why = sub2_cg.fetch(p, get)
    assert len(recs) == len(sub2_cg.POSTS) - 1 and why == "no answer for the lists of Tahsildar"
    down.clear()
    assert sub2_cg.fetch(p, get)[2] == ""


# ---- Assam town bodies
@pytest.mark.parametrize("m", [ulb_as, ulb2_as])
def test_assam_bodies_name_the_members_page_without_an_answer(m):
    p = {"url": "u/office-staff", "members": "u/members", "body": "Silchar MB", "district": "Cachar"}
    pages = {p["url"]: (DATA / "ulb_as_silchar_office_staff.html").read_bytes(), p["members"]: b"<html>No members found.</html>"}
    recs, _, why = m.fetch(p, answers(pages))
    assert recs and why == ""
    del pages[p["members"]]
    recs, _, why = m.fetch(p, answers(pages))
    assert recs and why == "no answer /members"


# ---- one-answer sources
def test_directory_json_source_that_answers_with_an_error_page_fails():
    item = {"key": "k", "payload": {"url": "u", "fmt": "json"}}
    recs, files, why = directory.run(item, lambda *a: Answer(b"<html>Service unavailable</html>", "u"))
    assert recs == [] and files and why == "not json"
    recs, _, why = directory.run(item, lambda *a: Answer(b"[]", "u"))
    assert [d["type"] for _, d in recs] == ["source"] and why == ""
