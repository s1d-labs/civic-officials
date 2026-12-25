"""South / north-east police readers (dforms/police3_*.py) on saved samples (tests/data/police3_*): no network."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_police2n import FakeGet  # noqa: E402

from dforms import police3_tg  # noqa: E402

TG = "police3_tg/"
HYD = police3_tg.HYD
CYB = police3_tg.CYB


def one(recs):
    assert len(recs) == 1
    return recs[0][1]


def test_tg_items():
    get = FakeGet({HYD + "know_your_ps.html": TG + "hyd_know_your_ps.html", CYB + "Preview?page_id=273": TG + "cyb_273.html"})
    items = police3_tg.items(get)
    forms = {}
    for i in items:
        forms[i["payload"]["form"]] = forms.get(i["payload"]["form"], 0) + 1
        assert i["payload"]["reader"] == "police3_tg"
    assert forms == {"hyd_dir": 1, "s3waas": 6, "si_table": 1, "hyd": 106, "cyb": 33}
    assert len({i["key"] for i in items}) == len(items)
    kinds = [i["payload"]["kind"] for i in items if i["payload"]["form"] == "cyb"]
    assert kinds.count("ps") == 23 and kinds.count("acp") == 7 and kinds.count("dcp") == 3


def test_tg_hyd_station():
    url = HYD + "ps/charminar_ps.html"
    recs, files, why = police3_tg.fetch({"form": "hyd", "kind": "ps", "url": url}, FakeGet({url: TG + "hyd_ps_charminar.html"}))
    d = one(recs)
    assert why == "" and files[0][0].startswith("depts/police/police3_tg/")
    assert d["area"] == "Charminar" and d["level"] == "police_station" and d["district"] == "Hyderabad"
    assert d["name"] == "T. Rambabu" and d["rank"] == "Inspector of Police"
    assert d["phone"] == "8712660310, 040-27854787, 040-27854953, 8712661283"
    assert d["email"] == "sho-cmnr-hyd@tspolice.gov.in" and d["patrol_cars"] == "8712664337, 8712664338"
    assert d["officers"][0] == {"post": "Detective Inspector", "name": "K. Narsing Rathod", "phone": "8712660311"}
    assert len(d["officers"]) == 7 and d["strength"]["Constables"] == 55 and d["src_pos"]


def test_tg_hyd_acp_dcp_dir():
    u1, u2, u3 = HYD + "acp/malakpet_acp.html", HYD + "dcp/charminarzone_dcp.html", HYD + "Important_Contacts.html"
    get = FakeGet({u1: TG + "hyd_acp_malakpet.html", u2: TG + "hyd_dcp_charminarzone.html", u3: TG + "hyd_important_contacts.html"})
    a = one(police3_tg.fetch({"form": "hyd", "kind": "acp", "url": u1}, get)[0])
    assert a["level"] == "circle" and a["area"] == "Malakpet" and a["name"] == "L Raja Venkat Reddy"
    assert a["phone"] == "040-27854713, 8712660507" and a["jurisdiction"] == ["Malakpet", "Chaderghat", "Dabeerpura"]
    d = one(police3_tg.fetch({"form": "hyd", "kind": "dcp", "url": u2}, get)[0])
    assert d["level"] == "district" and d["area"] == "Charminar Zone" and d["name"] == "Sri. Khare Kiran Prabhakar, IPS"
    assert d["officers"][0]["name"] == "Sri. Md Majeed" and d["email"] == "dcp-cmnrzn-hyd@tspolice.gov.in"
    recs, _, why = police3_tg.fetch({"form": "hyd_dir", "url": u3}, get)
    assert len(recs) == 29
    cp = recs[0][1]
    assert cp["post"] == "Commissioner of Police, Hyderabad City" and cp["name"] == "Sri. V.C. Sajjanar, IPS"
    assert cp["email"] == "cp-hyderabad@tspolice.gov.in" and cp["src_pos"] == {"table": 1, "row": 2}


def test_tg_cyberabad():
    u = CYB + "Preview?page_id="
    get = FakeGet({u + "106": TG + "cyb_106.html", u + "130": TG + "cyb_130.html", u + "34": TG + "cyb_34.html"})
    s = one(police3_tg.fetch({"form": "cyb", "kind": "ps", "url": u + "106"}, get)[0])
    assert s["area"] == "Jagadgirigutta PS" and s["district"] == "Medchal Malkajgiri" and s["name"] == "N Suresh"
    assert s["phone"] == "8712663230, 8712663229" and s["email"] == "shojagadgirigutta@gmail.com"
    assert s["officers"][0]["name"] == "P. Narendra Reddy" and s["cyber_warrior"] == "8712512867"
    a = one(police3_tg.fetch({"form": "cyb", "kind": "acp", "url": u + "130"}, get)[0])
    assert a["area"] == "RC - Puram" and a["name"] == "CH. Y. Srinivas Kumar" and a["phone"] == "8712663460, 040-27853445"
    d = one(police3_tg.fetch({"form": "cyb", "kind": "dcp", "url": u + "34"}, get)[0])
    assert d["area"] == "SERILINGAMPALLY" and d["name"] == "CH. Srinivas, IPS" and d["phone"] == "8712663004, 040-27853423"


def test_tg_cyberabad_page_without_a_station_is_no_record():
    u = CYB + "Preview?page_id=106"
    page = SimpleNamespace(text="<p>Under maintenance</p>", content=b"<p>Under maintenance</p>", url=u)
    for kind in ("ps", "acp", "dcp"):
        recs, files, why = police3_tg.fetch({"form": "cyb", "kind": kind, "url": u}, lambda url: page)
        assert recs == [] and why == "no rows" and len(files) == 1


def test_tg_district_pages():
    u1 = "https://mahabubabad.telangana.gov.in/police/"
    u2 = "https://hanumakonda.telangana.gov.in/public-utility-category/police-stations/"
    get = FakeGet({u1: TG + "mahabubabad_police.html", u2: TG + "hanumakonda_ps.html"})
    recs, _, why = police3_tg.fetch({"form": "si_table", "url": u1, "district": "Mahabubabad"}, get)
    assert len(recs) == 45 and all(d.get("phone") and d.get("name") for _, d in recs)
    first = recs[0][1]
    assert first["area"] == "Mahabubabad Town" and first["post"] == "SI-I" and first["phone"] == "9440795238"
    recs, _, why = police3_tg.fetch({"form": "s3waas", "url": u2, "district": "Hanumakonda"}, get)
    assert len(recs) == 10 and all(d["state"] == "TG" for _, d in recs)


from dforms import police3_an  # noqa: E402


def test_an_contact_pages():
    get = FakeGet({police3_an.BASE + k + ".html": f"police3_an/{k}.html" for k in police3_an.PAGES})
    out = {}
    for it in police3_an.items():
        recs, files, why = police3_an.fetch(it["payload"], get)
        assert why == "" and files
        out[it["payload"]["district"]] = recs
    sho = {d: [r for _, r in v if r["level"] == "police_station"] for d, v in out.items()}
    assert {d: len(v) for d, v in sho.items()} == {"South Andamans": 9, "North And Middle Andaman": 7, "Nicobars": 5}
    a = sho["South Andamans"][0]
    assert a["area"] == "Aberdeen" and a["name"] == "Sh.Vijay Kumar, Inspr" and a["phone"] == "03192-232400, 9531856156"
    assert a["email"] == "shoaberdeen.and@nic.in" and a["src_pos"] == {"table": 8, "row": 7}
    sp = out["Nicobars"][0][1]
    assert sp["level"] == "district" and sp["post"] == "SP (D) Nicobar" and sp["name"] == "Shri Rahul L Nair, IPS"
    assert sum(r["level"] == "subdivision" for _, r in out["South Andamans"]) == 4


from dforms import police3_ar  # noqa: E402


def test_ar_contact_directory():
    recs, files, why = police3_ar.fetch({"url": police3_ar.URL}, FakeGet({police3_ar.URL: "police3_ar/contactdir.html"}))
    assert why == "" and len(recs) == 201
    by = {rid: d for rid, d in recs}
    sp = by["dept:police3_ar:upper-subansiri:supdt-of-police"]
    assert sp["level"] == "district" and sp["office_type"] == "office" and sp["name"] == "Pawan Kumar Yadav, IPS"
    assert sp["phone"] == "03792-223255, 03792-223275, 8375097536" and sp["fax"] == "03792-223238"
    assert sp["email"] == "spdaporijo@gmail.com" and sp["src_pos"] == {"table": 36, "row": 3}
    sps = {d["district"] for d in by.values() if d["level"] == "district" and d.get("office_type") == "office"}
    assert len(sps) == 26 and "Upper Siang" not in sps
    assert by["dept:police3_ar:east-kameng:control-room"]["office_type"] == "control_room"
    assert sum(d["level"] == "subdivision" for d in by.values()) == 11
    assert police3_ar.district_of("LEPA RADA DISTRICT, Basar") == "Leparada"
    assert police3_ar.district_of("PAPUMPARE DISTRICT, ITANAGAR (ICR)") == "Papum Pare"


from dforms import police3_mz  # noqa: E402


def test_mz_senior_officers():
    recs, files, why = police3_mz.fetch({"url": police3_mz.URL}, FakeGet({police3_mz.URL: "police3_mz/senior-police-officers.html"}))
    by = dict(recs)
    sps = [d for d in by.values() if d["level"] == "district"]
    assert why == "" and len(sps) == 11 and {d["district"] for d in sps} == set(police3_mz.DISTRICTS)
    a = by["dept:police3_mz:aizawl"]
    assert a["name"] == "Pu Zosangliana, IPS" and a["phone"] == "0389-2315877" and a["post"] == "SP Aizawl"
    assert by["dept:police3_mz:sp-traffic"]["office_type"] == "traffic"
    assert "dept:police3_mz:addl-dgp" not in by          # vacant: no name, no number
