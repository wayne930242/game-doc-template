"""pdf_contents.py and make_cover.py on a small PDF made for the test."""

from pathlib import Path

import pymupdf
import pytest
from PIL import Image

import make_cover
import pdf_contents


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    document = pymupdf.open()
    for text in ("COVER", "Combat", "Damage"):
        page = document.new_page(width=600, height=600)
        page.insert_text((200, 200), text, fontsize=40)
        page.insert_text((20, 590), "Jane Doe (Order #12345)", fontsize=10)
    document.set_toc([[1, "Combat", 2], [2, "Damage\r", 3]])
    path = tmp_path / "book.pdf"
    document.save(path)
    return path


def test_contents_show_levels_and_pages(pdf: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert pdf_contents.main([str(pdf)]) == 0
    assert capsys.readouterr().out == "Combat\tPDF 第 2 頁\n  Damage\tPDF 第 3 頁\n"


def test_no_bookmarks(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    document = pymupdf.open()
    document.new_page()
    document.save(tmp_path / "plain.pdf")
    assert pdf_contents.main([str(tmp_path / "plain.pdf")]) == 1
    assert "沒有書籤" in capsys.readouterr().out


def test_cover_has_the_shape_of_the_shelf_and_no_buyer_line(pdf: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert make_cover.main([str(pdf), "core"], root=tmp_path) == 0
    assert "已移除 1 行" in capsys.readouterr().out
    with Image.open(tmp_path / "docs/src/assets/covers/core.webp") as image:
        assert image.size == make_cover.SIZE
        bottom = image.convert("L").crop((0, 600, *make_cover.SIZE))
        assert bottom.getextrema()[0] > 240
        assert image.convert("L").getextrema()[0] < 80
