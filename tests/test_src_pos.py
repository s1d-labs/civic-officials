"""The source trail of the readers that walk HTML tables themselves: "table" and "row" of src_pos count from 1, the header row included, as
in dforms/_trail.py, so that a check of a record against the saved page finds the same person. Until 2026-12-25 they counted from 0."""
import re

import pytest
from bs4 import BeautifulSoup

from dforms import (police3_an, police3_ar, police3_cg, police3_ga, police3_hr, police3_jh, police3_jk, police3_mz, police3_od,
                    police3_tab, police3_tg, th_jk)
from esw_common import DATA

PAGES = [
    ("police3_an/n-m-district.html", lambda h: police3_an.parse(h, "u", "N")),
    ("police3_ar/contactdir.html", police3_ar.parse),
    ("police3_cg/mahasamund.html", lambda h: police3_cg.tables(h, "u", "D")),
    ("police3_cg/sukma.html", lambda h: police3_cg.tables(h, "u", "D")),
    ("police3_ga/phone.html", police3_ga.parse),
    ("police3_hr/fatehabad.html", lambda h: police3_hr.parse(h, "u", "Fatehabad")),
    ("police3_jh/imp-contacts.html", police3_jh.parse),
    ("police3_jk/stations.html", police3_jk.parse_stations),
    ("police3_jk/women.html", police3_jk.parse_women),
    ("police3_mh/jalna_impcon.html", lambda h: police3_tab.tables(h, "u", "m", "D", "MH")),
    ("police3_mz/senior-police-officers.html", police3_mz.parse),
    ("police3_od/important-contact-number.html", police3_od.parse),
    ("police3_tg/hyd_important_contacts.html", lambda h: police3_tg.hyd_dir_parse(h, "u")),
    ("th_jk_jammu_whoswho.html", th_jk.parse_jammu),
]


@pytest.mark.parametrize("page, parse", PAGES, ids=[p for p, _ in PAGES])
def test_src_pos_names_the_row_of_the_record(page, parse):
    html = (DATA / page).read_text(encoding="utf-8", errors="replace")
    tables = BeautifulSoup(html, "lxml").find_all("table")
    recs = parse(html)
    assert recs
    for rid, d in recs:
        t = tables[d["src_pos"]["table"] - 1]
        tr = [x for x in t.find_all("tr") if x.find_parent("table") is t][d["src_pos"]["row"] - 1]
        row = re.sub(r"\W+", "", tr.get_text(" ")).lower()
        said = [re.sub(r"\W+", "", str(d.get(k) or "")).lower() for k in ("name", "post", "area", "std")]
        assert any(x and x in row for x in said), (rid, d["src_pos"])
