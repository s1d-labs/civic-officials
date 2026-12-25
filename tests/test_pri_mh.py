"""cforms/pri_mh.py: Maharashtra ZP office bearers, ZP members and panchayat samiti chairpersons from Zilla Parishad websites
(fixtures: www.punezp.gov.in, zpnagpur.maharashtra.gov.in, zpkolhapur.gov.in, fetched 2026-11-13)."""
from pathlib import Path

import councillors
from cforms import pri_mh

D = Path(__file__).parent / "data" / "pri_mh"
P = {"kind": "form-pri_mh", "state": "MH", "district": "Pune", "lgd_code": "446", "url": "https://www.punezp.gov.in/", "pages": []}


def page(name):
    return (D / name).read_text(encoding="utf-8")


def test_links_on_pune_home():
    kinds = [k for k, _, _ in pri_mh.links(page("pune_home.html"), "https://www.punezp.gov.in/")]
    assert kinds == ["bearers", "members", "ps_heads"]


def test_bearers():
    recs = dict(pri_mh.records(page("pune_bearers.html"), "u", "bearers", P))
    assert len(recs) == 6
    d = recs["pri:MH:zp:446:head"]
    assert d["type"] == "pri_member" and d["post"] == "President" and d["name"] == "विरधवल जगदाळे" and d["head_rank"] == 1
    assert d["name_as_written"].startswith("श्री.") and d["page_updated"] == "29.04.2026" and d["src_pos"]["row"] >= 2
    assert recs["pri:MH:zp:446:vice"]["post_regional"].startswith("उपाध्यक्ष")
    assert sum(1 for k in recs if ":chair-" in k) == 4


def test_members_taluka_filled_down():
    recs = dict(pri_mh.records(page("pune_members.html"), "u", "members", P))
    assert len(recs) == 73 and all(d["level"] == "zp" and d["lgd_code"] == "446" for d in recs.values())
    d = recs["pri:MH:zp:446:w2"]
    assert d["block"] == "जुन्नर" and d["ward_no"] == "2" and d["ward_name"] == "ओतूर" and d["name"] == "छाया अतुल तांबे"
    assert recs["pri:MH:zp:446:w73"]["block"] == "इंदापूर"


def test_ps_heads_matched_to_lgd():
    recs = dict(pri_mh.records(page("pune_ps_heads.html"), "u", "ps_heads", P))
    assert len(recs) == 13 and all(d["level"] == "ps" and d["head"] for d in recs.values())
    assert recs["pri:MH:ps:4872:head"]["block"] == "जुन्नर"          # Junnar
    assert "pri:MH:ps:4874:head" in recs                              # मावळ = LGD मवाळ (Maval)


def test_whoswho_officers_dropped_and_pdf_links():
    assert pri_mh.records(page("nagpur_whoswho.html"), "u", "whoswho", {"district": "Nagpur", "lgd_code": "440"}) == []
    pdfs = pri_mh.pdf_links(page("kolhapur_home.html"), "https://zpkolhapur.gov.in/")
    assert len(pdfs) == 1 and "राजपत्र" in pdfs[0][1]


def test_fetch_and_dispatch():
    pages = {"https://www.punezp.gov.in/": "pune_home.html"}
    for k, u, _ in pri_mh.links(page("pune_home.html"), "https://www.punezp.gov.in/"):
        pages[u] = {"bearers": "pune_bearers.html", "members": "pune_members.html", "ps_heads": "pune_ps_heads.html"}[k]

    class R:
        def __init__(self, url):
            self.url, self.text = url, page(pages[url])
            self.content = self.text.encode()

    recs, files, why = councillors.run({"key": "k", "payload": P}, lambda u, **kw: R(u) if u in pages else None)
    assert why == "" and files == [] and len(recs) == 6 + 73 + 13


def table(*rows, head=("अ.क्र.", "नाव", "पदनाम")):
    return "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in (head, *rows)) + "</table>"


def test_deputy_chairperson_is_not_the_chairperson():
    html = table(("1", "श्री. अशोक पवार", "सभापती, पंचायत समिती जुन्नर"), ("2", "श्री. बाळू शिंदे", "उपसभापती, पंचायत समिती जुन्नर"))
    head, vice = pri_mh.records(html, "u", "bearers", P)
    assert head[0] == "pri:MH:ps:4872:head" and head[1]["head_rank"] == 1 and head[1]["name"] == "अशोक पवार"
    assert vice[0] == "pri:MH:ps:4872:vice" and vice[1]["head_rank"] == 2 and vice[1]["post"].startswith("Deputy Chairperson")
    assert [d["head_rank"] for _, d in pri_mh.records(html, "u", "ps_heads", P)] == [1, 2]
    assert pri_mh.post_of("उप सभापती, आरोग्य समिती")[2:] == ("Deputy Chairperson, subject committee", 0)


def test_fetch_keeps_two_people_of_one_id_and_names_the_page_without_an_answer():
    u = "https://www.punezp.gov.in/"
    member = ("अ.क्र.", "सदस्याचे नाव")
    pages = {u: f'<a href="{u}b">पदाधिकारी</a><a href="{u}m">जिल्हा परिषद सदस्य</a><a href="{u}n">सदस्य</a>',
             u + "b": table(("1", "श्री. अ पवार", "सभापती, विषय समिती"), ("2", "श्री. ब शिंदे", "सभापती, विषय समिती")),
             u + "m": table(("1", "क कदम"), head=member), u + "n": table(("1", "ड देसाई"), head=member)}

    class R:
        def __init__(self, url):
            self.url, self.text = url, pages[url]

    recs, _, why = pri_mh.fetch(P, lambda x: R(x) if x in pages else None)
    assert why == "" and len(recs) == len(dict(recs)) == 4
    assert sorted(d["name"] for _, d in recs) == ["अ पवार", "क कदम", "ड देसाई", "ब शिंदे"]
    pages[u + "n"] = pages[u + "m"]                 # the same list on two pages: one record
    assert len(pri_mh.fetch(P, lambda x: R(x))[0]) == 3
    del pages[u + "n"]
    recs, _, why = pri_mh.fetch(P, lambda x: R(x) if x in pages else None)
    assert len(recs) == 3 and why == f"no answer {u}n"
