"""Every seed file and every reader, checked in one place: the rules that hold for all of them. A new seed file needs no test of its own
for these; write one only for a rule that is special to that file (one file per AC, a site left out on purpose)."""
import csv
import importlib
import inspect
import io
import json
import socket
import sys

from esw_common import ROOT

LOCAL = {"audit_items.json", "bundle_items.json"}      # written by seeds/build_*.py, not committed
SEEDS = {f.name: json.loads(f.read_text(encoding="utf-8")) for f in sorted((ROOT / "seeds").glob("*.json")) if f.name not in LOCAL}
ITEMS = {n: v for n, v in SEEDS.items() if isinstance(v, list) and v and "payload" in v[0]}
READERS = {f"{d}.{f.stem}" for d in ("dforms", "cforms", "forms") for f in (ROOT / d).glob("*.py") if not f.stem.startswith("_")}

EMPTY = {"pri_py.json"}                                # Puducherry: no panchayat poll result on the site
ALL_INDIA = {"dept_central_social_security.json"}      # items without a state
# groups where every item says how it is fetched (the first three also say india_only)
ROUTED = ("councillors_gap_", "dept_div", "dept_st_", "dept_pri_", "dept_vil_", "pri_")
ROUTES = (None, "", "abroad", "proxy", "direct", "india", "india_only")
# family.py sends an item to the project with Indian proxies only when it says india_only: these files need it on every item
INDIA = {"dept_civic_fps2_gj.json", "dept_civic_fps2_rj.json", "dept_power_apcpdcl.json", "dept_power_dhbvn.json",
         "dept_power_hpsebl.json", "dept_power_uhbvn.json", "dept_vil_tn_ddmp.json"}
DISTRICT = {"court_dcourts", "psall_s3waas", "sub_s3waas", "ulb2_s3waas"}      # readers of district sites

# the file is not what items() gives today: say why, or write the file again
DRIFT = {
    "dept_civic_pollst_hr.json",      # 22 items in the file, 8 other keys from items()
    "dept_rj_jankalyan.json",         # the railway police of Ajmer and Jodhpur are in items() only
    "dept_st_tn.json",                # items() gives the 4 start pages, the file the 460 pages found from them
}
COMPARED = 373      # files that items() makes again from other data, without the network; fewer means that a reader lost its items()

# files that nothing makes again: made by hand, from a saved answer, or items() only reads the file itself (then file == items()
# says nothing). A changed count must be on purpose.
COUNTS = {
    "councillors_ce_jh26.json": 24, "councillors_cp_tn.json": 154, "councillors_cw_ga_listed.json": 7, "councillors_gap_jh.json": 7,
    "councillors_kl_heads.json": 93, "dept_central_banking.json": 36, "dept_central_gst.json": 21,
    "dept_central_social_security.json": 1, "dept_central_transport.json": 17, "dept_civic_anganwadi_kl.json": 108,
    "dept_civic_csc_s3waas.json": 36, "dept_civic_fire_s3waas.json": 11, "dept_civic_fps2_gj.json": 1, "dept_civic_fps2_ml.json": 1,
    "dept_civic_fps2_mn.json": 18, "dept_civic_fps2_od.json": 30, "dept_civic_fps2_rj.json": 41, "dept_civic_fps2_up.json": 75,
    "dept_civic_fps2_wb.json": 29, "dept_civic_pollst_hr.json": 22, "dept_civic_post_s3waas.json": 372,
    "dept_court_dcourts.json": 731, "dept_div3_as.json": 1, "dept_div3_br.json": 1, "dept_div3_cg.json": 2, "dept_div3_gj.json": 1,
    "dept_div3_hp.json": 1, "dept_div3_hr.json": 5, "dept_div3_jh.json": 4, "dept_div3_mh.json": 1, "dept_div3_ml.json": 1,
    "dept_div3_od.json": 2, "dept_div3_pb.json": 4, "dept_div3_wb.json": 2, "dept_div4.json": 7, "dept_emerg_ddma_kl.json": 1,
    "dept_emerg_ddma_s3waas.json": 610, "dept_emerg_ddma_sk.json": 1, "dept_emerg_fire_dl.json": 1, "dept_emerg_fire_ga.json": 1,
    "dept_emerg_fire_ka.json": 1, "dept_emerg_fire_kl.json": 7, "dept_emerg_fire_ml.json": 1, "dept_emerg_fire_nagpur.json": 1,
    "dept_emerg_fire_tr.json": 1, "dept_emerg_help_s3waas.json": 111, "dept_emerg_hg_up.json": 1,
    "dept_emerg_hosp_s3waas.json": 471, "dept_emerg_osc_mp.json": 1, "dept_field_education_s3waas.json": 17,
    "dept_field_food_dl.json": 2, "dept_field_food_s3waas.json": 1, "dept_field_health_s3waas.json": 58,
    "dept_field_health_tr.json": 1, "dept_field_icds_s3waas.json": 9, "dept_field_revenue_s3waas.json": 68,
    "dept_police2n_up.json": 101, "dept_police3_dl.json": 59, "dept_police3_hp.json": 5, "dept_police3_hr.json": 4,
    "dept_police3_jk.json": 4, "dept_police3_uk.json": 1, "dept_police3_up.json": 8, "dept_power2_pspcl_offices.json": 3,
    "dept_power_apdcl.json": 1, "dept_power_arunachal.json": 1, "dept_power_goa.json": 1, "dept_power_jvvnl.json": 1,
    "dept_power_mepdcl.json": 2, "dept_power_msedcl.json": 18, "dept_power_tgspdcl.json": 1, "dept_pri_hr.json": 187,
    "dept_pri_rj.json": 457, "dept_psall_ar.json": 3, "dept_psall_jk.json": 2, "dept_psall_ml.json": 2, "dept_psall_mn.json": 2,
    "dept_psall_mz.json": 2, "dept_psall_nl.json": 1, "dept_psall_tg.json": 4, "dept_psall_tn.json": 12, "dept_psall_tr.json": 2,
    "dept_psall_wb.json": 2, "dept_rj_jankalyan.json": 94, "dept_rj_jankalyan_pdf.json": 282, "dept_st_an.json": 1,
    "dept_st_ap.json": 7, "dept_st_cg.json": 2, "dept_st_ka.json": 1, "dept_st_kl.json": 1, "dept_st_ld.json": 2,
    "dept_st_mp.json": 33, "dept_st_od.json": 82, "dept_st_py.json": 9, "dept_st_rj.json": 53, "dept_st_tg.json": 2,
    "dept_st_tn.json": 460, "dept_st_wb.json": 4, "dept_sub4_mp.json": 52, "dept_sub_s3waas.json": 786, "dept_th_kl.json": 93,
    "dept_ulb2_s3waas.json": 428, "dept_vil_kl_asha.json": 1027, "dept_vil_kl_s3waas.json": 11, "dept_vil_mh_talathi.json": 15,
    "dept_vil_portal.json": 141, "dept_vil_rev_north.json": 10, "dept_vil_tn_ddmp.json": 38, "dept_vil_up_asha.json": 75,
    "dept_vil_up_gp_contacts.json": 1, "ocr_councillors_cw_cg.json": 11, "ocr_councillors_cw_dd.json": 79,
    "ocr_councillors_cw_mp.json": 122, "ocr_councillors_mh_div.json": 20, "pri_ka.json": 31, "pri_kl.json": 1108,
    "wm2_harsac.json": 3, "wm2_wbamrut.json": 3,
}

# left out on purpose
LEFT_OUT = {
    "dept_ulb2_s3waas.json": "satara",                            # dforms/ulb_mh.py reads it
    "dept_town2_tgcdma.json": "jangoanmunicipality",              # dforms/ulb2_tg.py reads it
    "dept_ward2n_mumbai_water.json": "ward2n_mumbai_water-kn",    # K/North has no documents page
}


def reader_of(name, p):
    """The module that reads this item: dforms.<reader>, or cforms.<x> / forms.<x> for kind form-<x>. "" when the kind is built in."""
    if p.get("reader"):
        return "dforms." + p["reader"]
    kind = p.get("kind") or ""
    if not kind.startswith("form-"):
        return ""
    return ("forms." if name.startswith("blo2") else "cforms.") + kind.removeprefix("form-")


def faults(name, item):
    key, p = item["key"], item["payload"]
    if not 0 < len(key) <= 200:
        yield "key length"
    if name == f"dept_{p.get('reader')}.json" and not key.startswith(p["reader"]):
        yield "key prefix"
    if reader_of(name, p) and reader_of(name, p) not in READERS:
        yield "no such reader"
    if p.get("route") not in ROUTES or p.get("india_only", False) not in (None, True, False, "unchecked"):
        yield "route / india_only"
    if name.startswith(ROUTED) and not p.get("route"):
        yield "no route"
    if name.startswith(ROUTED[:3]) and "india_only" not in p:
        yield "no india_only"
    if name in INDIA and p.get("india_only") is not True:
        yield "not india_only"
    if p.get("route") and isinstance(p.get("india_only"), bool) and not name.startswith("dept_st_"):
        if p["india_only"] == (p["route"] == "abroad"):
            yield "route against india_only"
    if p.get("reader") in DISTRICT and not p.get("district"):
        yield "no district"
    urls = [p["url"]] if "url" in p else p.get("urls") or []
    if isinstance(urls, list) and not all(str(u).startswith(("http://", "https://")) for u in urls):
        yield "url"
    if "seed" in (p.get("kind"), p.get("mode")):      # an item that lists other items
        return
    if not p.get("state") and name not in ALL_INDIA:
        yield "no state"
    if not p.get("reader") and (name.startswith("dept_") or not p.get("kind")):
        yield "no reader"
    if not any(p.get(k) for k in ("url", "urls", "office", "pages", "division")):
        yield "no url"


def maker(name, used):
    """items() of the module that writes this seed file, None when there is none or when it needs an answer of the site."""
    stem = name.removesuffix(".json")
    mods = ["dforms." + stem.removeprefix("dept_"), "forms." + stem, "cforms." + stem.removeprefix("councillors_"), "cforms." + stem]
    if len(used[name]) == 1 and sum(used[name] <= u for u in used.values()) == 1:      # the only file of its reader
        mods += used[name]
    m = next((importlib.import_module(x) for x in mods if x in READERS), None)
    make = getattr(m, "items", None) or getattr(m, "seed_items", None)
    if make and all(a.default is not a.empty for a in inspect.signature(make).parameters.values()):
        return make


def plain(items):
    """As the seed file holds them, without "expected", a row count that some files have and items() does not give."""
    items = json.loads(json.dumps(items))
    for i in items:
        i["payload"].pop("expected", None)
    return items


def test_no_seed_file_is_empty_or_gone():
    assert {n for n, v in SEEDS.items() if not v} == EMPTY
    assert len(ITEMS) >= 743      # lower it when a seed file is removed on purpose


def test_items_are_well_formed():
    assert not sorted({(name, f) for name, items in ITEMS.items() for i in items for f in faults(name, i)})


def test_a_key_is_queued_once():
    """Inside each file, and over all dept_ files (they share the depts projects)."""
    assert not [n for n, items in ITEMS.items() if len({i["key"] for i in items}) != len(items)]
    seen = {}
    assert not [(i["key"], n) for n, items in ITEMS.items() if n.startswith("dept_") for i in items if seen.setdefault(i["key"], n) != n]


def test_hand_made_files_keep_their_items():
    assert {n: len(ITEMS[n]) for n in COUNTS} == COUNTS


def test_left_out_on_purpose():
    assert not [n for n, word in LEFT_OUT.items() if word in json.dumps(ITEMS[n])]


def test_seed_file_is_what_the_reader_makes(monkeypatch):
    def offline(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(socket.socket, "connect", offline)
    used = {n: {reader_of(n, i["payload"]) for i in items} for n, items in ITEMS.items()}
    makers = {n: make for n in ITEMS if (make := maker(n, used))}
    opened, real = set(), io.open

    def spy(f, *a, **k):
        opened.add(str(f).rpartition("/")[2])
        return real(f, *a, **k)
    monkeypatch.setattr(io, "open", spy)      # Path.read_text() and read_bytes() open files with it
    monkeypatch.setattr("builtins.open", spy)
    made, itself = {}, set()
    for n, make in makers.items():
        opened.clear()
        made[n] = make()
        if n in opened:
            itself.add(n)
    made = {n: v for n, v in made.items() if v}      # sub2_up_prd gives [] without the site
    assert {n for n, v in made.items() if plain(v) != plain(ITEMS[n])} == DRIFT
    assert not itself - set(COUNTS), "items() reads its own seed file: put the count in COUNTS"
    assert len(made) - len(itself) >= COMPARED


def test_every_reader_names_its_method():
    mods = [importlib.import_module(r) for r in sorted(READERS)]
    assert not [m.__name__ for m in mods if (hasattr(m, "fetch") or hasattr(m, "read")) and not getattr(m, "METHOD", "")]


def test_every_dept_reader_has_fetch():
    used = {reader_of(n, i["payload"]) for n, items in ITEMS.items() for i in items}
    assert not [r for r in sorted(used) if r.startswith("dforms.") and not hasattr(importlib.import_module(r), "fetch")]


def test_found_and_big_city_pages_name_no_single_body_when_several_share_them():
    """whoswho.py writes a site's name, state and LGD code on every row of its pages."""
    sys.path.insert(0, str(ROOT / "seeds"))
    import build_found
    found, big = (list(csv.DictReader(io.StringIO((ROOT / f).read_text(encoding="utf-8")))) for f in ("found_sites.csv", "big_sites.csv"))
    many = build_found.shared()
    for r in found + big:
        assert (r["name"] == r["lgd_code"] == "") == (build_found.address(r["url"]) in many), r
    shared = {r["domain"] for r in found + big if not r["lgd_code"]}
    assert {"udd.gujarat.gov.in/corporations.php", "localbodies.up.nic.in/listnn.htm"} <= shared
    assert not any("amcmizoram" in d or "imc.arunachal" in d for d in shared)       # one corporation, two LGD entries
    states = json.loads((ROOT / "seeds/raw/search/lgd_state.json").read_text())
    assert all(r["jurisdiction"] == states[r["state_code"]]["name"] for r in found)
