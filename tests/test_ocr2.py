"""ocr2.py: a page on which Tesseract failed is not a page without text (no Tesseract, EasyOCR or OpenCV needed)."""
from types import SimpleNamespace

import pytest

import ocr2
import tess


@pytest.fixture
def pages(monkeypatch):
    """page -> (exit code, TSV output) of Tesseract."""
    out = {}
    for f in ("need_poppler", "need_easyocr"):
        monkeypatch.setattr(ocr2, f, lambda: True)

    def render(pdf, page, tmp):
        png = f"{tmp}/p{page}.png"
        open(png, "w").close()
        return png
    monkeypatch.setattr(ocr2, "render", render)
    monkeypatch.setattr(ocr2, "need_best", lambda script, d: d)
    monkeypatch.setattr(ocr2, "unruled", lambda png, tmp: png)
    monkeypatch.setattr(ocr2, "page_size_pt", lambda png: (595, 842))
    monkeypatch.setattr(tess, "run", lambda args, **kw: SimpleNamespace(
        **dict(zip(("returncode", "stdout"), out[int(args[0].rsplit("/p", 1)[1][:-4])]))))
    return out


def test_failed_page_is_no_second_read(pages):
    word = "head\n5\t1\t1\t1\t1\t1\t300\t300\t100\t50\t96.0\tગુજરાત\n"
    pages.update({1: (0, word), 2: (0, "head\n"), 3: (1, "")})
    p = {"doc": "d", "engine": "tesseract", "langs": "Gujarati", "pages": [1, 2]}
    recs, why = ocr2.read_item(p, b"%PDF")
    assert why == "" and [len(d["segs"]) for _, d in recs] == [1, 0]          # page 2 has no text: a valid read
    recs, why = ocr2.read_item({**p, "pages": [1, 2, 3]}, b"%PDF")
    assert [d["page"] for _, d in recs] == [1, 2] and why == "OCR failed on pages 3"


def test_a_cut_off_model_file_is_not_used_again(monkeypatch, tmp_path):
    answer = SimpleNamespace(content=b"model", raise_for_status=lambda: None)
    monkeypatch.setattr(ocr2.requests, "get", lambda *a, **k: answer)
    monkeypatch.setattr(ocr2.os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("stopped")))
    with pytest.raises(OSError):
        ocr2.need_best("Gujarati", str(tmp_path))
    assert not (tmp_path / "Gujarati.traineddata").exists()
