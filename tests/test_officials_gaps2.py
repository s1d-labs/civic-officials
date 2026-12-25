import re
"""Offline tests of the readers added for the second gaps round of 2026-11-12 (district health, education, rural development
officers): pages saved once from archive.s1d.me or fetched once by hand, in tests/data/gaps2/. No test touches the network."""
import gzip
import json

from esw_common import DATA, ROOT, check_records, fake_get, mod

G = DATA / "gaps2"


def _text(name):
    b = (G / name).read_bytes()
    return (gzip.decompress(b) if name.endswith(".gz") else b).decode("utf-8")


# ---- Andhra Pradesh: hmfw.ap.gov.in (DMHOs, state officers, CHC / area hospital superintendents) ----
def test_ap_hmfw_contact():
    m = mod("health_ap_hmfw")
    recs = m.parse_contact(_text("ap_hmfw_contact.html"))
    check_records(recs, "health_ap_hmfw", "health")
    by = dict(recs)
    dmho = [d for d in by.values() if d["level"] == "district"]
    assert len(dmho) == 28 and len({d["district"] for d in dmho}) == 28
    d = by["dept:health_ap_hmfw:dmho:vizianagaram"]
    assert (d["name"], d["phone"], d["email"]) == ("Dr.S.V.Ramana Kumari", "9849902278", "dmhovzm@gmail.com")
    assert d["post"] == "District Medical & Health Officer"
    st = [d for d in by.values() if d["level"] == "state"]
    assert len(st) == 11 and all("|" not in d["post"] for d in st)


def test_ap_hmfw_csms():
    m = mod("health_ap_hmfw")
    recs = m.parse_csms(_text("ap_hmfw_csms.html"))
    check_records(recs, "health_ap_hmfw", "health")
    assert len(recs) == 115 and len({d["district"] for _, d in recs}) == 13
    d = dict(recs)["dept:health_ap_hmfw:hospital:srikakulam:chc-pathapatnam"]
    assert (d["name"], d["phone"], d["email"], d["level"]) == ("Dr. L. Ram Mohan", "800-855-3372", "chcpathapatnam@gmail.com", "facility")
    ic = dict(recs)["dept:health_ap_hmfw:hospital:srikakulam:chc-kotturu"]
    assert ic["post"] == "Medical Superintendent (in charge)" and ic["name"] == "Dr. J. Krishna Mohan"


def test_ap_hmfw_fetch():
    m = mod("health_ap_hmfw")
    get = fake_get({m.CONTACT: "gaps2/ap_hmfw_contact.html", m.CSMS: "gaps2/ap_hmfw_csms.html"})
    recs, files, why = m.fetch(m.items()[0]["payload"], get)
    assert not why and len(recs) == 154 and len(files) == 2


# ---- Rajasthan: Jankalyan portals (districtfrontwebapi GetDepartmentContactDetail, answers saved 2026-11-12) ----
def _rj_payload(label):
    m = mod("rj_jankalyan")
    return next(i["payload"] for i in m.items() if i["key"] == f"rj_jankalyan:{label}")


def test_rj_jankalyan_items():
    m = mod("rj_jankalyan")
    its = m.items()
    assert len(its) == len({i["key"] for i in its}) == 96
    p = _rj_payload("jaipur")
    assert (p["code"], p["district"], p["dept"], p["india_only"]) == ("37", "Jaipur", "administration", True)
    assert _rj_payload("nhm")["level"] == "state" and _rj_payload("jaipurruralpolice")["dept"] == "police"
    assert json.dumps(m.body("37"))[:60].startswith('{"Page": 1, "PageSize": 10000')


def test_rj_jankalyan_parse_kota():
    m = mod("rj_jankalyan")
    recs, files = m.parse(json.loads((G / "rj_jankalyan_kota.json").read_text()), _rj_payload("kota"))
    by = dict(recs)
    d = by[next(r for r, x in recs if x.get("post") == "DISTRICT COLLECTOR")]
    assert (d["name"], d["dept"], d["level"], d["district"]) == ("SHRI PIYUSH SAMARIYA", "administration", "district", "Kota")
    assert d["phone"] == "9982910228, 0744-2451200"
    sdm = [x for x in by.values() if x["level"] == "subdivision"]
    assert len(sdm) == 6 and all(x["dept"] == "administration" for x in sdm)
    assert len([x for x in by.values() if x.get("category") == "Pradhan" and x["level"] == "block"]) == 5
    assert len(files) == 17 and all(u.startswith("https://jankalyanfile.rajasthan.gov.in/") for _, u, _ in files)
    assert len(recs) == 41 and len(by) == 41


def test_rj_jankalyan_parse_barmer():
    m = mod("rj_jankalyan")
    recs, files = m.parse(json.loads((G / "rj_jankalyan_barmer.json").read_text()), _rj_payload("barmer"))
    by = dict(recs)
    dso = [x for x in by.values() if x["dept"] == "food_supplies"]
    assert len(dso) == 1 and dso[0]["email"] == "dsofood-bar-rj@nic.in" and dso[0]["phone"] == "02982 220164"
    sp = [x for x in by.values() if x["dept"] == "police"]
    assert sp and sp[0]["post"].startswith("SUPERINTENDENT OF POLICE")
    rti = [x for x in by.values() if x.get("category") == "Right to Information"]
    assert rti and all(x["dept"] == "administration" for x in rti)
    assert all("DateOfBirth" not in json.dumps(x) for x in by.values())      # the API field name is not copied as is
    dobs = [x["date_of_birth"] for x in by.values() if x.get("date_of_birth")]
    assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) for d in dobs if d[:1].isdigit())
    assert all(x["birth_year"] == x["date_of_birth"][:4] for x in by.values() if x.get("date_of_birth", "")[:1].isdigit())


def test_rj_jankalyan_fetch():
    m = mod("rj_jankalyan")
    p = _rj_payload("kota")
    get = fake_get({("POST", m.API): "gaps2/rj_jankalyan_kota.json",
                    (lambda u, meth, d: u.startswith("https://jankalyanfile.rajasthan.gov.in/")): "gaps2/tiny.pdf"})
    recs, files, why = m.fetch(p, get)
    assert not why
    srcs = [d for _, d in recs if d["type"] == "source_file"]
    assert len(srcs) == 17 and all(d["fetched"] and d["stored"].startswith("depts/rj_jankalyan/kota/") for d in srcs)
    assert len(files) == 18 and files[0][0] == "depts/rj_jankalyan/kota/contact-detail.json.gz"
    post = [c for c in get.calls if c[0] == "POST"][0]
    assert json.loads(post[2])["AdvanceSearchModel"]["DepartmentCode"] == 44
    check_records([r for r in recs if r[1]["type"] == "dept_office" and r[1]["dept"] == "administration"], "rj_jankalyan",
                  "administration")


def test_rj_jankalyan_police_api():
    """Police portals ask their own API base (policedepartment.rajasthan.gov.in/webapi); an empty directory ends done with a note."""
    m = mod("rj_jankalyan")
    p = _rj_payload("jaipurpolice")
    assert m.api_for(p) == m.API_POLICE and m.api_for(_rj_payload("rdprd")) == m.API_LSG and m.api_for(_rj_payload("kota")) == m.API
    assert _rj_payload("grpajmerpolice")["code"] == "448"
    get = fake_get({("POST", m.API_POLICE): "gaps2/rj_jankalyan_jaipurpolice_empty.json"})
    recs, files, why = m.fetch(p, get)
    assert not why and [d["type"] for _, d in recs] == ["note"] and recs[0][0] == "dept:rj_jankalyan:410:note"
    assert json.loads(get.calls[0][2])["AdvanceSearchModel"]["DepartmentCode"] == 410
    a = _rj_payload("ajmerpolice")
    recs, _ = m.parse(json.loads((G / "rj_jankalyan_ajmerpolice.json").read_text()), a)
    assert len(recs) == 4 and all(d["dept"] == "police" and d["src_url"] == m.API_POLICE for _, d in recs)
    assert dict(recs)["dept:rj_jankalyan:411:12612"]["post"] == "SUPERINTENDENT OF POLICE"


# ---- Bihar: State Health Society phone directory (district and block tabs, Patna answers saved 2026-11-12) ----
def test_br_shs_parse():
    m = mod("health_br_shs")
    d = m.parse((G / "br_shs_district_28.html").read_text(), "district", "28", "Patna")
    b = m.parse((G / "br_shs_block_28.html").read_text(), "block", "28", "Patna")
    check_records([r for r in d if r[1]["dept"] == "health"] + b, "health_br_shs", "health")
    assert len(d) == 16 and len(b) == 46
    cs = dict(d)["dept:health_br_shs:district:28:civil-surgeon:dr-vibha-kumari-singh"]
    assert (cs["phone"], cs["email"], cs["level"], cs["district"]) == ("9470003600", "cspatna2015@gmail.com", "district", "Patna")
    dm = [x for _, x in d if x["post"] == "DISTRICT MAGISTRATE"][0]
    assert dm["dept"] == "administration"
    moic = dict(b)["dept:health_br_shs:block:28:athmalgola:moic:dr-b-n-sharma"]
    assert (moic["level"], moic["area"], moic["phone"]) == ("block", "Athmalgola", "9470003616")
    assert m.pages((G / "br_shs_district_28.html").read_text()) == 1
    assert m.pages('<a class="page-link" data-page_number="2">2</a><a class="page-link" data-page_number="3">') == 3


def test_br_shs_fetch():
    m = mod("health_br_shs")
    its = m.items()
    assert len(its) == 38 and len({i["payload"]["district"] for i in its}) == 38
    p = next(i["payload"] for i in its if i["payload"]["district_id"] == "28")
    get = fake_get({("POST", m.BASE + m.KINDS["district"]): "gaps2/br_shs_district_28.html",
                    ("POST", m.BASE + m.KINDS["block"]): "gaps2/br_shs_block_28.html"})
    recs, files, why = m.fetch(p, get)
    assert not why and len(recs) == 62 and len(files) == 2
    assert get.calls[1][2] == {"page": "1", "query": "", "district": "28", "blockid": ""}


def test_rj_jankalyan_keeps_full_date_of_birth():
    m = mod("rj_jankalyan")
    d = json.loads((G / "rj_jankalyan_barmer.json").read_text())
    rows = [r for r in d["Data"]["Data"] if r.get("OfficerName") and (r.get("MobileNo") or r.get("Email"))]
    rows[0]["DateOfBirth"] = "1972-05-24T00:00:00"
    recs, _ = m.parse(d, _rj_payload("barmer"))
    got = [x for _, x in recs if x.get("date_of_birth")]
    assert got and got[0]["date_of_birth"] == "1972-05-24" and got[0]["birth_year"] == "1972"


def test_honorific_is_cut_only_as_a_word():
    """A name that begins with the letters of an honorific stays whole: श्रीकांत was stored as कांत."""
    from cforms import cp_gj, pri_mh, tn_heads
    from dforms import sub4_tr, ulb_uk, ward2n_kota, ward2s_shillong
    assert pri_mh.plain_name("Shri. Shrikant Patil") == "Shrikant Patil" and pri_mh.plain_name("Mrunal Mane") == "Mrunal Mane"
    assert pri_mh.plain_name("Mr.A. B. Rao") == "A. B. Rao" and pri_mh.plain_name("श्रीमती सुनीता") == "सुनीता"
    assert cp_gj.name_of("શ્રી શ્રીકાંત પટેલ", gu=True) == "શ્રીકાંત પટેલ" and cp_gj.name_of("શ્રીમતી ગીતા", gu=True) == "ગીતા"
    assert tn_heads.name_clean("திருநாவுக்கரசு") == "திருநாவுக்கரசு" and tn_heads.name_clean("திரு. ராஜா") == "ராஜா"
    assert tn_heads.name_clean("திருமதி கலா") == "கலா" and tn_heads.name_clean("Thiru.K. Rajan") == "K. Rajan"
    assert sub4_tr.person("Drupad Das")[0] == "Drupad Das" and sub4_tr.person("Dr. R. Das")[0] == "R. Das"
    assert ward2s_shillong._name("Kumar Lama") == "Kumar Lama" and ward2s_shillong._name("Smti. A. Lama") == "A. Lama"
    for rx in (ulb_uk.HONORIFIC, ward2n_kota.HONOR):
        assert rx.sub("", "श्रीकांत शर्मा") == "श्रीकांत शर्मा" and rx.sub("", "श्री राम") == "राम" and rx.sub("", "श्री") == ""


def test_honorific_is_cut_only_as_a_word_in_the_other_readers():
    """Telangana's site gives "SRINIVAS REDDY PARIGE" without a title: it was stored as "NIVAS REDDY PARIGE"."""
    from cforms import cw_mh_csmc
    from dforms import _leg_neva, leg_kalc, leg_tg, ward2n_mumbai, ward3_siliguri
    assert leg_tg.honorific("SRINIVAS REDDY PARIGE") == "SRINIVAS REDDY PARIGE" and leg_tg.honorific("Sri Srinivas Goud") == "Srinivas Goud"
    assert leg_tg.honorific("SMT.KOVA LAXMI") == "KOVA LAXMI" and leg_tg.honorific("KUMAR RAO") == "KUMAR RAO"
    assert _leg_neva.name("श्री श्रीकांत शर्मा") == "श्रीकांत शर्मा" and _leg_neva.name("श्री. डॉ. राम") == "राम"
    assert leg_kalc.HONORIFIC.sub("", "ಶ್ರೀನಿವಾಸ ರಾವ್") == "ಶ್ರೀನಿವಾಸ ರಾವ್" and leg_kalc.HONORIFIC.sub("", "ಶ್ರೀ ಎಂ. ರವಿ") == "ಎಂ. ರವಿ"
    assert ward2n_mumbai.HONORIFIC_MR.sub("", "कुणाल राव") == "कुणाल राव" and ward2n_mumbai.HONORIFIC_MR.sub("", "कु. आरती") == "आरती"
    assert cw_mh_csmc.split_name("श्रीकांत पाटील, रो-हाऊस")[:2] == ("", "श्रीकांत पाटील")
    assert cw_mh_csmc.split_name("श्री.अशोक पाटील, रो-हाऊस")[:2] == ("श्री", "अशोक पाटील")
    html = "<div class='workingTextsWraper'>Name of the Borough Officer : %s Mobile : 9832012345</div>"
    for shown, name in (("Srikanta Das", "Srikanta Das"), ("Sri Ajay Mahato", "Ajay Mahato")):
        assert ward3_siliguri.head(ward3_siliguri._esw.soup(html % shown))[0] == name
