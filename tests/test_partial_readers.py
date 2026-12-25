"""Readers that miss a part of their item (a page, a file, a request without an answer) say so in the reason: the pool loop then stores
what was read and tries the item again (councillors.main). Before 2026-12-25 these readers gave no reason, so the items ended as done."""
from types import SimpleNamespace

import pytest

import councillors
import directory
from cforms import br, br_head, cp_gj, ka, pri_ka, pri_kl, tn_heads
from dforms import (_civic_fps, _esw, civic_fps2_pb, civic_fps2_rj, civic_health_in, court_dcourts, emerg_fire_dl, health_ap_hmfw, health_br_shs,
                    health_od_cdmo, leg_od, leg_tg, police2n_dir, police2s_kl, police2s_mh_old, police3_cg, police_ar, police_gj, police_pb,
                    police_s3waas, pri_br, pri_mp, pri_uk, psall_s3waas, sho_ka, st_ap_portal, st_br_police, st_div_pages,
                    st_div_s3waas, st_jk_gad, st_sk_portal, st_wb_police, sub2_ap, sub2_cg, sub2_mh_zp, sub4_kl_lsg, sub4_mp_jp, town3_od_wp, th_tn,
                    ulb2_as, ulb_as, ulb_kl, ward2n_bhavnagar, ward2n_pimprichinchwad, ward3_agra, ward3_erode, ward3_prayagraj, ward3_pune,
                    ward3_siliguri, ward3_thoothukudi, water_dl)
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


@pytest.mark.parametrize("m", [ulb_kl, sub4_kl_lsg, pri_kl])
def test_kerala_index_page_without_an_answer_fails_the_seed_item(m):
    first = (DATA / "ulb_kl_index.html").read_bytes()             # it links the next page
    with pytest.raises(RuntimeError, match="index page 2 did not answer"):
        m.items(answers({m.INDEX: first}))
    m.items(answers({m.INDEX: first, m.INDEX + "?page=%2C%2C%2C1": b"<html></html>"}))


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


# ---- Bihar municipal results
@pytest.fixture
def bihar_town(monkeypatch):
    """ward (or post) -> the candidate rows of its answer; None = no answer. pages: page -> why it has no form."""
    wards, pages = {}, {}

    def post(get, url, h, target, form, resp=False):
        rows = wards[form.get("ddlWard") or form["ddl_Post"]]
        return (None, None) if rows is None else (rows, SimpleNamespace(content=b"x", url=url))
    monkeypatch.setattr(br, "body_form", lambda get, page, p: (None, pages[page]) if page in pages else ("h", list(wards)))
    monkeypatch.setattr(br_head, "head_form", lambda get, page, p, post: (None, pages[page]) if page in pages else ("h", {"ddl_Post": post}))
    for m in (br, br_head):
        monkeypatch.setattr(m, "_post", post)
        monkeypatch.setattr(m, "_result", lambda rows: ("", rows, ""))
        monkeypatch.setattr(m, "_label", lambda h: "L")
    return wards, pages


@pytest.mark.parametrize("m, missed", [(br, "P1: no answer for ward 2"), (br_head, "P1/2: no answer")])
def test_br_names_the_wards_and_pages_without_an_answer(bihar_town, m, missed):
    wards, pages = bihar_town
    p = {"slug": "t", "pages": ["P1", "P3"], "district_value": "7", "type": "2", "body_value": "290"}
    won = [{"प्रत्याशी का नाम": "A (विजेता)", "कुल प्राप्त मत": "5"}]
    wards.update({"1": won, "2": won})
    assert [(len(r), why) for r, _, why in [m.fetch(p, None)]] == [(2, "")]
    pages["P3"] = "body 290 not on P3"               # an answer: this page has no poll of the body
    assert m.fetch(p, None)[2] == ""
    wards["2"] = None
    recs, _, why = m.fetch(p, None)
    assert len(recs) == 1 and why == missed
    pages.update({"P1": "postback did not answer"})
    recs, _, why = m.fetch(p, None)
    assert recs == [] and "postback did not answer" in why and "not on P3" in why


# ---- Kerala panchayats: the detail page of each member
def test_pri_kl_counts_the_members_after_a_stop(monkeypatch):
    url = "https://sec.kerala.gov.in/public/wyrw/2338"
    monkeypatch.setattr(councillors, "stop", False)
    monkeypatch.setattr(councillors, "kl_member", lambda html: {})
    first = []

    def get(u, **_):
        if u == url:
            return Answer((DATA / "pri_kl" / "wyrw_2338.html").read_bytes(), u)
        first.append(u)
        councillors.stop = len(first) == 3
        return Answer(b"member", u)
    recs, _, why = pri_kl.fetch({"part": "sec", "url": url, "level": "gp", "district": "Thiruvananthapuram", "lb_id": "2338"}, get)
    assert len(recs) == 3 and why == "21 of 24 member pages were not read"


# ---- a second source of the same records
def test_delhi_fire_names_the_phone_list_without_an_answer(monkeypatch):
    monkeypatch.setattr(emerg_fire_dl, "pdf_parts", lambda content: ["page"])
    monkeypatch.setattr(emerg_fire_dl, "records", lambda *a: [("r", {})])
    monkeypatch.setattr(emerg_fire_dl, "phone_list", lambda content: {"a": ("A", "1", {})} if content == b"ok" else {})
    pages = {emerg_fire_dl.URL: b"list", emerg_fire_dl.PHONES_URL: b"ok"}
    assert emerg_fire_dl.fetch({}, answers(pages))[2] == ""
    pages[emerg_fire_dl.PHONES_URL] = b"html"
    assert emerg_fire_dl.fetch({}, answers(pages))[2] == "no phones read from the station phone list"
    del pages[emerg_fire_dl.PHONES_URL]
    assert emerg_fire_dl.fetch({}, answers(pages))[2] == "no answer (station phone list)"
    assert emerg_fire_dl.fetch({"phones_url": ""}, answers(pages))[2] == ""


def test_leg_tg_counts_every_profile_without_an_answer():
    p = leg_tg.items()[1]["payload"]
    pages = {}

    def get(url, **_):
        if "MemberDetails" not in url:
            return Answer((DATA / "leg_tg" / "tg_clist.html").read_bytes(), url)
        pages[url] = 1
        return None if len(pages) == 1 else Answer((DATA / "leg_tg" / "tg_cmem1.html").read_bytes(), url)
    recs, _, why = leg_tg.fetch(p, get)
    assert len(recs) == 39 and why == "1 of 39 profiles did not answer"


def test_pimpri_names_the_pages_without_an_answer(monkeypatch):
    m = ward2n_pimprichinchwad
    monkeypatch.setattr(m, "zones", lambda html: {"A": {}} if html == "zones" else {})
    monkeypatch.setattr(m, "parse", lambda zone_html, hods, p: [("r", {})])
    pages = {m.URL: b"zones", **{f"{m.BASE}/departments-details?Id={i}": b"h" for i in m.HOD_IDS}}
    p = m.items()[0]["payload"]
    assert m.fetch(p, answers(pages))[2] == ""
    pages[m.URL] = b"error page"
    assert m.fetch(p, answers(pages))[2] == "no zone tables on /ward_info"
    del pages[m.URL], pages[f"{m.BASE}/departments-details?Id=21"]
    assert m.fetch(p, answers(pages))[2] == "no answer /ward_info; no answer /departments-details?Id=21"


# ---- Uttarakhand panchayats: pages without a result table
def test_pri_uk_gives_a_reason_when_no_page_has_a_result_table():
    def get(url, method="GET", data=None, headers=None):
        return Answer(b'{"d": [{"Value": "1", "Text": "B"}]}' if "GetBlocks" in url else b"<html><p>new layout</p></html>", url)
    assert pri_uk.fetch({"district_code": "045", "district": "Almora"}, get)[2] == "no result table with a WardCode column"


# ---- Madhya Pradesh janpads
def test_mp_janpads_counts_the_pages_without_an_answer():
    posts = []

    def get(url, method="GET", data=None):
        if method == "POST":
            posts.append(data)
            return None if len(posts) == 1 else Answer((DATA / "sub4" / "mp_jp_agar.html").read_bytes(), url)
        return Answer((DATA / "sub4" / ("mp_search.html" if url == sub4_mp_jp.SEARCH else "mp_jp_list_51.json")).read_bytes(), url)
    recs, _, why = sub4_mp_jp.fetch({"district_id": "51"}, get)
    assert len(recs) == 3 and why == "1 of 4 janpad pages did not answer"


# ---- division portals
@pytest.mark.parametrize("m", [st_div_pages, st_div_s3waas])
def test_division_portals_name_the_pages_without_an_answer(monkeypatch, m):
    block = {"ajaxurl": "https://x/ajax", "action": "ww_pages", "nonce": "n", "profile": "", "filter": "",
             "blocks": [{"slug": "s", "name": "S", "pages": 3}]}
    monkeypatch.setattr(m.officials, "pager_blocks", lambda html, k: block if k == "ww" and "pager" in html else None)
    monkeypatch.setattr(m.officials, "ajax_rows", lambda text: [{"Name": "B"}])
    monkeypatch.setattr(m, "parse_page", lambda p, html, url, src=None: [(url, {})])
    monkeypatch.setattr(m, "rows_records", lambda p, rows, section, ids, *a: [(i, {}) for i in ids])
    p = {"key": "k", "host": "x", "state": "MP", "division": "D", "urls": ["https://x/a", "https://x/b"]}
    pages = {"https://x/a": b"pager", "https://x/b": b"page", "https://x/ajax": b"{}"}
    assert [(len(r), why) for r, _, why in [m.fetch(p, answers(pages))]] == [(4, "")]
    del pages["https://x/b"], pages["https://x/ajax"]
    recs, _, why = m.fetch(p, answers(pages))
    assert len(recs) == 1 and why == "no answer https://x/a (s, page 1), https://x/b"


# ---- one-answer sources
def test_directory_json_source_that_answers_with_an_error_page_fails():
    item = {"key": "k", "payload": {"url": "u", "fmt": "json"}}
    recs, files, why = directory.run(item, lambda *a: Answer(b"<html>Service unavailable</html>", "u"))
    assert recs == [] and files and why == "not json"
    recs, _, why = directory.run(item, lambda *a: Answer(b"[]", "u"))
    assert [d["type"] for _, d in recs] == ["source"] and why == ""


# ---- police contact pages on S3WaaS
S3_POLICE = "https://x.gov.in/public-utility-category/police-station/"
S3_CARD = '<div class="public-utlty-catg"><h2>{} Police Station</h2><ul><li><strong>Phone :</strong> 9876543210</li></ul></div>'


@pytest.mark.parametrize("reader", [police_s3waas, police2n_dir, psall_s3waas, police3_cg])
def test_s3waas_police_reads_the_pages_after_a_missing_one(reader):
    pager = "".join(f'<a href="{S3_POLICE}page/{n}/">{n}</a>' for n in (2, 3))
    pages = {S3_POLICE: S3_CARD.format("Alpha") + pager, S3_POLICE + "page/2/": S3_CARD.format("Beta"),
             S3_POLICE + "page/3/": S3_CARD.format("Gamma")}
    pages = {u: f"<html><body>{h}</body></html>".encode() for u, h in pages.items()}
    p = {"url": S3_POLICE, "state": "CG", "district": "X"}
    recs, _, why = reader.fetch(p, answers(pages))
    assert len(recs) == 3 and why == ""
    del pages[S3_POLICE + "page/2/"]
    recs, _, why = reader.fetch(p, answers(pages))
    assert [d["area"].split()[0] for _, d in recs] == ["Alpha", "Gamma"] and why == f"no answer from page 2 of {S3_POLICE}"


# ---- Gujarat councillor contacts
def test_cp_gj_names_the_pages_without_an_answer():
    page = "<a onclick=\"openModel('p', '', 'A B', 'Ward 1', 'X', '', '9876543210', '', '')\">".encode()
    p = {"body": "Bhavnagar", "layout": "bmc", "url": "u"}
    recs, _, why = cp_gj.fetch(p, answers({"u?page=1": page, "u?page=2": b"<html>"}))
    assert len(recs) == 1 and why == ""
    recs, _, why = cp_gj.fetch(p, answers({"u?page=1": page}))
    assert len(recs) == 1 and why == "no answer from page 2"
    assert cp_gj.fetch(p, answers({}))[2] == "no answer from page 1"


def test_cp_gj_counts_the_surat_members_without_an_answer():
    d = {k: (DATA / "cp" / f"cp_gj_smc_{k}.html").read_bytes() for k in ("list", "nav", "detail")}
    details = []

    def get(url, method="GET", data=None, headers=None):
        k = "list" if url.endswith("Corp_list") else "nav" if url.endswith("Navigate") else "detail"
        if k == "detail":
            details.append(url)
            if len(details) == 1:
                return None
        return Answer(d[k], url)
    p = {"body": "Surat", "layout": "smc", "url": "https://x/Corporation/Corp_list"}
    n = len(cp_gj.smc_list(d["list"].decode()))
    recs, _, why = cp_gj.fetch(p, get)
    assert len(recs) == n - 1 and why == f"1 of {n} member pages did not answer"


# ---- town office staff on two pages
def test_town3_names_the_staff_page_without_an_answer():
    p = next(i["payload"] for i in town3_od_wp.items() if i["payload"]["site"] == "dhenkanalmunicipality.com")
    pages = {u: (DATA / "town3" / f"od_dhenkanal_{n}.html").read_bytes() for u, n in zip(p["pages"], (171, 173))}
    del pages[p["pages"][1]]
    recs, _, why = town3_od_wp.fetch(p, answers(pages))
    assert recs and why == f"no answer from {p['pages'][1]}"
    # both staff pages are down and a link of the home page gives rows: that page is not the two missing ones
    home = f'<a href="{p["url"].rstrip("/")}/officers-contact/">Officers</a>'.encode()
    pages = {p["url"]: home, p["url"].rstrip("/") + "/officers-contact/": pages[p["pages"][0]]}
    recs, _, why = town3_od_wp.fetch(dict(p, pages=p["pages"][:1]), answers(pages))
    assert recs and why == f"no answer from {p['pages'][0]}"


# ---- Punjab and Karnataka police
def test_police_pb_names_the_office_type_without_an_answer():
    url = police_pb.details_url("25883", "PSOC")
    recs, _, why = police_pb.fetch({"district_code": "25883"}, answers({url: (DATA / "police_pb_psoc.json").read_bytes()}))
    assert recs and why == "WOMEN_PS: no answer"


def test_sho_ka_names_the_page_without_an_answer():
    base = "https://haveripolice.karnataka.gov.in"
    p = {"site": "haveripolice", "url": base + "/en", "district": "Haveri", "pages": ["/a/en", "/b/en"]}
    pages = {base + "/a/en": (DATA / "sho" / "ka_haveri_officers.html").read_bytes()}
    recs, _, why = sho_ka.fetch(p, answers(pages))
    assert recs and why == f"no answer from {base}/b/en"
    pages[base + "/b/en"] = b"<html></html>"
    assert sho_ka.fetch(p, answers(pages))[2] == ""


# ---- Jammu and Kashmir IAS / JKAS lists
@pytest.mark.parametrize("kind, down, reason", [("kas", 3, "no answer: page 3"), ("ias", 1, "no answer: cadre A"), ("kas", 0, "")])
def test_jk_gad_names_the_cadre_or_page_without_an_answer(kind, down, reason):
    html, posts = (DATA / "st_jk_kas_p100.html").read_bytes(), []

    def get(url, method="GET", data=None, headers=None):
        if method == "POST":
            posts.append(data)
        return None if method == "POST" and len(posts) == down else Answer(html, url)
    recs, _, why = st_jk_gad.fetch({"url": "u", "list": kind, "cadres": ["A", "B"]}, get)
    assert recs and why == reason


# ---- Agra
def test_agra_zones_page_without_an_answer():
    contact = ("<table><tr><td></td><td>नाम</td><td>पदनाम</td><td>मोबाइल</td></tr>"
               "<tr><td></td><td>श्री क</td><td>जोनल अधिकारी छत्ता जोन</td><td>9876543210</td></tr></table>").encode()
    pages = {ward3_agra.URL: contact}
    recs, _, why = ward3_agra.fetch({"url": ward3_agra.URL}, answers(pages))
    assert why == "no answer from the zones-wards page" and recs[0][1]["wards_note"] == "zones-wards page did not answer"
    pages[ward3_agra.ZONES_URL] = b"<html></html>"
    recs, _, why = ward3_agra.fetch({"url": ward3_agra.URL}, answers(pages))
    assert why == "" and recs[0][1]["wards_note"] == "zone not on the zones-wards page"


# ---- lists that ended at the first page without an answer
def test_lists_name_the_page_that_ended_them():
    card = (DATA / "police_ar_tirap.html").read_bytes()
    p = {"url": "https://x/a/", "district": "Tirap", "form": "cards"}
    assert police_ar.fetch(p, answers({p["url"]: card}))[2] == ""
    nxt = card.replace(b"</body>", b'<a class="next page-numbers" href="https://x/a/page/2/">Next</a></body>')
    recs, _, why = police_ar.fetch(p, answers({p["url"]: nxt}))
    assert recs and why == "no answer from https://x/a/page/2/"
    p1 = (DATA / "st_wb_police_p1.html").read_bytes()
    recs, _, why = st_wb_police.fetch({"url": "u"}, lambda url, method="GET", data=None, headers=None: Answer(p1, url) if method == "GET" else None)
    assert recs and why == "no answer from page 2"


def test_sub2_mh_zp_names_the_pages_without_an_answer():
    url = "https://zpyavatmal.gov.in/en/directory/"
    html = (DATA / "sub2" / "mh_zp_yavatmal_dir.html").read_bytes()
    more = b"".join(b'<a href="%spage/%d/">%d</a>' % (url.encode(), n, n) for n in (2, 3))
    pages = {url: html.replace(b"</body>", more + b"</body>"), url + "page/3/": b"<html></html>"}
    recs, files, why = sub2_mh_zp.fetch({"url": url, "district": "Yavatmal"}, answers(pages))
    assert recs and len(files) == 2 and why == f"no answer: {url}page/2/"


# ---- readers with a fixed list of pages (or a pager) that left out a page without a word
def body(name):
    return (DATA / name).read_bytes()


def test_health_lists_name_the_page_without_an_answer():
    p = {"district_id": "28"}
    recs, _, why = health_br_shs.fetch(p, answers({health_br_shs.BASE + health_br_shs.KINDS["district"]: body("gaps2/br_shs_district_28.html")}))
    assert len(recs) == 16 and why == "block page 1: no answer"
    recs, _, why = health_od_cdmo.fetch({}, answers({health_od_cdmo.URL: body("west/od_cdmo_p0.html")}))
    assert recs and why == "page 1: no answer"
    recs, _, why = health_ap_hmfw.fetch({}, answers({health_ap_hmfw.CONTACT: body("gaps2/ap_hmfw_contact.html")}))
    assert recs and why == "no answer from csms"


def test_police_lists_name_the_pages_without_an_answer(monkeypatch):
    rec = [("dept:x:1", {"name": "A", "area": "X"})]
    monkeypatch.setitem(police2s_kl.PARSE, "cards", lambda html, u, p: [(f"dept:x:{u}", {"name": u})])
    recs, _, why = police2s_kl.fetch({"url": "https://x/a"}, answers({"https://x/a": b'<a href="?page=2">2</a><a href="?page=3">3</a>',
                                                                      "https://x/a?page=3": b"<html>"}))
    assert len(recs) == 2 and why == "no answer from page 2"
    base = "https://hingolipolice.gov.in/"
    monkeypatch.setattr(police2s_mh_old, "hingoli_stations", lambda h, u: [base + "1", base + "2"])
    monkeypatch.setattr(police2s_mh_old, "hingoli_station", lambda h, p, r, u: rec)
    recs, _, why = police2s_mh_old.fetch({"url": base + "en/about/police-station-incharge"}, answers({base + "PoliceStation": b"-", base + "2": b"-"}))
    assert recs and why == "1 of 2 station pages did not answer"
    org = police_gj.ORG.format(u="cpahmedabad")
    one = org.split("CMS.aspx")[0] + "CMS.aspx?orgchart=true&designation_id=1852"
    recs, _, why = police_gj.fetch({"unit": "cpahmedabad"}, answers({org: body("police_gj_ahd_org.html"), one: body("police_gj_ahd_1852.html")}))
    assert len(recs) == 1 and why.endswith("designation pages did not answer")


def test_shop_lists_name_the_district_without_an_answer(monkeypatch):
    def get(url, method="GET", data=None, headers=None):
        return None if "2" in (data or {}).values() else Answer(b"{}", url)
    monkeypatch.setattr(_civic_fps, "jsp_districts", lambda h: [("1", "A"), ("2", "B")])
    monkeypatch.setattr(_civic_fps, "sp_districts", lambda g, b: [("1", "A"), ("2", "B")])
    monkeypatch.setattr(civic_fps2_rj, "districts", lambda h: [("1", "A"), ("2", "B")])
    monkeypatch.setattr(civic_fps2_rj, "form_fields", lambda h: {"__VIEWSTATE": "x"})
    for fetch in (_civic_fps.jsp_fetch, _civic_fps.sp_fetch):
        assert fetch({"url": "https://x"}, get, "x", "MP")[2] == "no answer for B"
    assert civic_fps2_rj.fetch({"url": "https://x"}, get)[2] == "no answer for B"


@pytest.mark.parametrize("m, parser, p, pages, missing", [
    (ward3_erode, "parse", {"pages": ["https://x/a/", "https://x/b/"]}, ["https://x/a/"], "https://x/b/"),
    (ward3_prayagraj, "parse", {}, [ward3_prayagraj.url(n) for n in ward3_prayagraj.PAGES if n != "zone_wards"], "zone_wards"),
    (ward3_thoothukudi, "parse", {}, [ward3_thoothukudi.URL, ward3_thoothukudi.SAN_URL], "wards"),
    (ward3_siliguri, None, {}, [ward3_siliguri.BASE + x for _, x in ward3_siliguri.BOROUGHS], "pwd")])
def test_ward_offices_name_the_page_without_an_answer(m, parser, p, pages, missing, monkeypatch):
    if parser:
        monkeypatch.setattr(m, parser, lambda *a: ([], []) if m is ward3_prayagraj else [])
    assert m.fetch(p, answers({u: b"<html></html>" for u in pages}))[2] == f"no answer from {missing}"


def test_bhavnagar_ward_offices_name_the_page_without_an_answer(monkeypatch):
    monkeypatch.setitem(ward2n_bhavnagar.PARSERS, "drainage-ward-offices", lambda h, p, seen: [("dept:x:1", {})])
    p = {"page": "drainage-ward-offices", "url": "https://x/d"}
    pages = {"https://x/d": b'<a href="?page=2">2</a><a href="?page=3">3</a>', "https://x/d?page=3": b"-"}
    recs, _, why = ward2n_bhavnagar.fetch(p, answers(pages))
    assert len(recs) == 2 and why == "no answer from page 2"


def test_punjab_shops_name_the_office_without_an_answer():
    def get(url, method="GET", data=None, headers=None):
        if url.endswith("afso_fps_details.action"):
            return Answer(body("fps2/fps2_pb_afso.html"), url)
        return Answer(body("fps2/fps2_pb_fps.html"), url) if data["office_code"] == "1036001" else None
    recs, _, why = civic_fps2_pb.fetch({"dist_code": "036"}, get)
    assert recs and why == "no answer for " + civic_fps2_pb.offices(body("fps2/fps2_pb_afso.html").decode())[1][1]


@pytest.mark.parametrize("down, reason", [
    (["TEL"], "telephone-directory"), (["HOD"], "head-of-departments"), (["DC", "EMP_FIRST"], "district-collectors, employees"), ([], "")])
def test_sikkim_reads_the_other_pages_after_a_missing_one(down, reason):
    pages = {"TEL": "st_sk_tel.html", "HOD": "st_sk_hod.html", "DC": "st_sk_dc.html", "EMP_FIRST": "st_sk_emp_p6.html"}
    get = answers({getattr(st_sk_portal, k): body(v).replace(b'id="totalRec"', b"") for k, v in pages.items() if k not in down})
    recs, files, why = st_sk_portal.fetch({}, get)
    assert why == (f"no answer from {reason}" if reason else "") and len(files) == 4 - len(down)
    assert any(":dc:" in rid for rid, _ in recs) == ("DC" not in down)


def test_tamil_nadu_towns_name_the_search_without_an_answer():
    p, en = {"site": "ambur"}, body("th_tn_ambur_en.json")
    assert th_tn.fetch(p, answers({th_tn.search_url("ambur", "commissioner"): en}))[2] == "no answer to the search for ஆணையாளர்"
    assert tn_heads.fetch(p, answers({tn_heads.search_url("ambur", "chair"): b"[]"}))[2] == "no answer to the search for mayor, தலைவர்"


def test_pune_names_the_list_that_is_missing():
    zones = b'[{"title": "Zone 1", "officers": [{"name": "A", "phone": "9876543210"}]}]'
    p = {"url": ward3_pune.ZONES}
    recs, _, why = ward3_pune.fetch(p, answers({ward3_pune.ZONES: zones}))
    assert len(recs) == 1 and why == "ward-offices: no answer"
    assert ward3_pune.fetch(p, answers({ward3_pune.ZONES: zones, ward3_pune.WARDS: b"<html>"}))[2] == "ward-offices: not a json list"
