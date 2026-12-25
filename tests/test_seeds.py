"""Every seed file and every reader, checked in one place: the rules that hold for all of them. A new seed file needs no test of its own
for these; write one only for a rule that is special to that file (one file per AC, a site left out on purpose)."""
import importlib
import inspect
import json
import socket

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

# the file is not what items() gives today: say why, or write the file again
DRIFT = {
    "dept_civic_pollst_hr.json",      # 22 items in the file, 8 other keys from items()
    "dept_rj_jankalyan.json",         # the railway police of Ajmer and Jodhpur are in items() only
    "dept_st_tn.json",                # items() gives the 4 start pages, the file the 460 pages found from them
}
COMPARED = 413      # files that items() can make again without the network; a lower number means that a reader lost its items()

# files made by hand or from a saved answer (nothing makes them again): a changed count must be on purpose
COUNTS = {
    "councillors_ce_jh26.json": 24, "councillors_cw_ga_listed.json": 7, "councillors_gap_jh.json": 7,
    "councillors_kl_heads.json": 93, "dept_civic_fps2_gj.json": 1, "dept_civic_fps2_ml.json": 1, "dept_civic_fps2_mn.json": 18,
    "dept_civic_fps2_od.json": 30, "dept_civic_fps2_rj.json": 41, "dept_civic_fps2_up.json": 75, "dept_civic_fps2_wb.json": 29,
    "dept_court_dcourts.json": 731, "dept_div3_as.json": 1, "dept_div3_br.json": 1, "dept_div3_cg.json": 2,
    "dept_div3_gj.json": 1, "dept_div3_hp.json": 1, "dept_div3_hr.json": 5, "dept_div3_jh.json": 4, "dept_div3_mh.json": 1,
    "dept_div3_ml.json": 1, "dept_div3_od.json": 2, "dept_div3_pb.json": 4, "dept_div3_wb.json": 2, "dept_div4.json": 7,
    "dept_police3_dl.json": 59, "dept_police3_hp.json": 5, "dept_police3_hr.json": 4, "dept_police3_jk.json": 4,
    "dept_police3_uk.json": 1, "dept_police3_up.json": 8, "dept_power2_pspcl_offices.json": 3, "dept_power_apdcl.json": 1,
    "dept_power_arunachal.json": 1, "dept_power_goa.json": 1, "dept_power_jvvnl.json": 1, "dept_power_mepdcl.json": 2,
    "dept_power_msedcl.json": 18, "dept_power_tgspdcl.json": 1, "dept_pri_hr.json": 187, "dept_pri_rj.json": 457,
    "dept_psall_ar.json": 3, "dept_psall_jk.json": 2, "dept_psall_ml.json": 2, "dept_psall_mn.json": 2, "dept_psall_mz.json": 2,
    "dept_psall_nl.json": 1, "dept_psall_tg.json": 4, "dept_psall_tn.json": 12, "dept_psall_tr.json": 2, "dept_psall_wb.json": 2,
    "dept_st_an.json": 1, "dept_st_ap.json": 7, "dept_st_cg.json": 2, "dept_st_ka.json": 1, "dept_st_kl.json": 1,
    "dept_st_ld.json": 2, "dept_st_mp.json": 33, "dept_st_od.json": 82, "dept_st_py.json": 9, "dept_st_rj.json": 53,
    "dept_st_tg.json": 2, "dept_st_tn.json": 460, "dept_st_wb.json": 4, "dept_sub4_mp.json": 52, "dept_th_kl.json": 93,
    "dept_vil_kl_s3waas.json": 11, "dept_vil_mh_talathi.json": 15, "dept_vil_portal.json": 141, "dept_vil_tn_ddmp.json": 38,
    "dept_vil_up_asha.json": 75, "ocr_councillors_cw_cg.json": 11, "ocr_councillors_cw_dd.json": 79,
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


def test_no_seed_file_is_empty():
    assert {n for n, v in SEEDS.items() if not v} == EMPTY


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
    made = {n: make() for n in ITEMS if (make := maker(n, used))}
    made = {n: v for n, v in made.items() if v}      # sub2_up_prd gives [] without the site
    assert {n for n, v in made.items() if plain(v) != plain(ITEMS[n])} == DRIFT
    assert len(made) >= COMPARED


def test_every_reader_names_its_method():
    mods = [importlib.import_module(r) for r in sorted(READERS)]
    assert not [m.__name__ for m in mods if (hasattr(m, "fetch") or hasattr(m, "read")) and not getattr(m, "METHOD", "")]
