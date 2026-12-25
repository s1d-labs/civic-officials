"""Offline tests of the readers added for the gaps survey of 2026-11-12: Uttar Pradesh food department contact files
(dforms/food_up_fcs.py, layout text of the two PDFs fetched once on 2026-11-12) and the Assam district and department sites on
the Standardized Website Framework 2.0 (dforms/swf_as.py, pages fetched once on 2026-11-12). No test touches the network."""
import json

from esw_common import DATA, ROOT, check_records, fake_get, mod

FOOD = DATA / "food"


# ---- Uttar Pradesh: food department contact files ----
def test_up_food_contacts():
    m = mod("food_up_fcs")
    recs = m.parse_contacts((FOOD / "up_fcs_contacts_layout.txt").read_text())
    check_records([r for r in recs if r[1].get("name") or r[1].get("phone")], "food_up_fcs", "food_supplies")
    by = {r: d for r, d in recs}
    dso = [d for d in by.values() if d["section"] == "dso"]
    assert len(dso) == 75 and len({d["district_code"] for d in dso}) == 75
    assert len([d for d in by.values() if d["section"] == "dfmo" and d.get("district_code")]) == 75
    d = by["dept:food_up_fcs:contacts:dso:meerut"]
    assert (d["name"], d["phone"], d["district_code"], d["level"]) == ("श्री विनय सिंह", "01212665277, 7839564767", "169", "district")
    assert d["post"] == "District Supply Officer" and d["post_regional"] == "जिला पूर्ति अधिकारी"
    # the district name broken over two lines around its row ("संतकबीर" / "नगर")
    assert by["dept:food_up_fcs:contacts:dso:sant-kabir-nagar"]["name"] == "श्री राजीव शुक्ला"
    # a name one space after the district ("जी0बी0नगर श्री चमन शर्मा")
    assert by["dept:food_up_fcs:contacts:dso:gautam-buddha-nagar"]["name"] == "श्री चमन शर्मा"
    jc = by["dept:food_up_fcs:contacts:jcdc:लखनऊ"]
    assert (jc["name"], jc["post"], jc["phone"]) == ("श्री सत्यदेव", "Joint Commissioner (Food)", "05222613893, 7839564587")
    acc = by["dept:food_up_fcs:contacts:accounts:लखनऊ"]
    assert acc["name"] == "श्री धीरेन्द्र प्रताप सिंह" and acc["post"] == "Divisional Senior Accounts Officer"
    assert by["dept:food_up_fcs:contacts:heads:7"]["phone"] == "0522-2288658"
    # a row without a name is a vacant post and keeps its CUG number
    v = by["dept:food_up_fcs:contacts:rfc:मुरादाबाद"]
    assert v.get("vacant") and v["phone"] == "7839564866" and not v.get("name")


def test_up_food_emails():
    m = mod("food_up_fcs")
    recs = m.parse_emails((FOOD / "up_fcs_emails_layout.txt").read_text())
    check_records(recs, "food_up_fcs", "food_supplies")
    dso = [d for _, d in recs if d["section"] == "dso"]
    assert len(dso) == 75 and len({d["district_code"] for d in dso}) == 75
    by = {r: d for r, d in recs}
    assert by["dept:food_up_fcs:emails:dso:140"]["email"] == "dsofaizabad11@gmail.com"
    assert by["dept:food_up_fcs:emails:dso:140"]["area"] == "Ayodhya"
    assert by["dept:food_up_fcs:emails:rfc:allahabad"]["email"] == "rfcallahabad58@gmail.com"


def test_up_food_emails_join_and_seed():
    m = mod("food_up_fcs")
    recs, rest = m.join_emails(m.parse_contacts((FOOD / "up_fcs_contacts_layout.txt").read_text()),
                               m.parse_emails((FOOD / "up_fcs_emails_layout.txt").read_text()))
    by = dict(recs)
    assert by["dept:food_up_fcs:contacts:dso:ayodhya"]["email"] == "dsofaizabad11@gmail.com"
    assert by["dept:food_up_fcs:contacts:rfc:मेरठ"]["email"] == "rfcmeerut@gmail.com"
    assert sum(1 for d in by.values() if d["section"] in ("dso", "dfmo") and d.get("email")) == 150
    assert len(rest) <= 4                # e-mails without a contact row stay records of their own
    seeds = json.loads((ROOT / "seeds" / "dept_food_up_fcs.json").read_text())
    assert len(seeds) == 1 and seeds[0]["payload"]["emails_url"].endswith("email_id.pdf") and seeds[0]["payload"]["india_only"]
    out, files, why = m.fetch(seeds[0]["payload"], fake_get({}))
    assert why == "no answer" and not out


# ---- Assam: Standardized Website Framework 2.0 sites ----
KAMRUP = {"https://kamrup.assam.gov.in/whos-who": "swf_as/kamrup_whos-who.html",
          "https://kamrup.assam.gov.in/contact-us": "swf_as/kamrup_contact-us.html"}


def test_swf_as_district_site():
    m = mod("swf_as")
    p = next(i["payload"] for i in json.loads((ROOT / "seeds" / "dept_swf_as.json").read_text())
             if i["payload"]["host"] == "kamrup.assam.gov.in")
    assert p["district_code"] == "291" and p["india_only"]
    recs, files, why = m.fetch(p, fake_get(KAMRUP))
    assert why == "" and len(files) == 2 and files[0][0] == "depts/swf_as/kamrup.assam.gov.in/whos-who.html.gz"
    check_records(recs, "swf_as", "administration")
    by = {r: d for r, d in recs}
    assert len(recs) == 21           # 20 Who's Who cards + the District Commissioner (contact page only), merged by name and post
    dc = by["dept:swf_as:kamrup.assam.gov.in:deba-kumar-mishra-acs:district-commissioner"]
    assert (dc["phone"], dc["email"], dc["level"], dc["district_code"]) == ("0361-2684404", "dc-kamrup@nic.in", "district", "291")
    adc = by["dept:swf_as:kamrup.assam.gov.in:pranjit-kr-deb-acs:additional-district-commissioner"]
    assert (adc["email"], adc["category"], adc["last_updated"]) == ("pranjitkumar27@gmail.com", "Additional District Commissioner",
                                                                    "2026-10-30")
    co = by["dept:swf_as:kamrup.assam.gov.in:nabajit-pathak-acs:co-district-commissioner"]
    assert (co["level"], co["area"]) == ("subdivision", "Rangia")
    assert by["dept:swf_as:kamrup.assam.gov.in:niranjan-chandra-baro:nazir"]["phone"] == "9954005806"


def test_swf_as_department_site_is_state_level():
    m = mod("swf_as")
    page = [("https://dhs.assam.gov.in/whos-who", (DATA / "swf_as" / "kamrup_whos-who.html").read_text())]
    p = next(i["payload"] for i in m.items() if i["payload"]["host"] == "dhs.assam.gov.in")
    by = {d["post"]: d for _, d in m.build(page, p)}
    d = by["Additional District Commissioner"]
    assert d["level"] == "state" and d["area"] == "Assam" and "district" not in d
    assert by["Co-District Commissioner"]["level"] == "subdivision"           # a post with an area of its own keeps it


def test_swf_as_missing_page_is_a_reason():
    m = mod("swf_as")
    p = next(i["payload"] for i in m.items() if i["payload"]["host"] == "kamrup.assam.gov.in")
    whos = "https://kamrup.assam.gov.in/whos-who"
    recs, _, why = m.fetch(p, fake_get({whos: KAMRUP[whos]}))
    assert len(recs) == 20 and why == "no answer from /contact-us"


def test_swf_as_placeholders_and_seeds():
    m = mod("swf_as")
    assert m.cards((DATA / "swf_as" / "dhs_whos-who.html").read_text()) == []     # "Shri HOD Name", "Mr Test"
    recs, files, why = m.fetch({"url": "https://dhs.assam.gov.in/", "host": "dhs.assam.gov.in", "dept": "health"},
                               fake_get({"https://dhs.assam.gov.in/whos-who": "swf_as/dhs_whos-who.html"}))
    assert recs == [] and why == "no answer from /contact-us" and len(files) == 1
    seeds = json.loads((ROOT / "seeds" / "dept_swf_as.json").read_text())
    hosts = [s["payload"]["host"] for s in seeds]
    assert len(hosts) == len(set(hosts)) and sum(h.split(".")[0] in m.DISTRICTS for h in hosts) == 35
    assert all(s["payload"]["india_only"] and s["payload"]["reader"] == "swf_as" for s in seeds)
