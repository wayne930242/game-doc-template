"""Printed page numbers: from the split source to the marks in the translation, and the links built on them."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import check_site_links
import link_page_refs
import page_marks
from _source_pages import align, is_translated, units

DOCS = "docs/src/content/docs"
SOURCE = """---
title: Rules
---

Opening words of the chapter.

## Attack

Roll two dice.

- One
- Two

## Attack

Roll three dice when you are angry at the dragon.
"""
TRANSLATED = """---
title: 規則
---

本章的開場。

![圖](a.png)

## 攻擊

擲兩顆骰。

- 一
- 二

## 攻擊

對巨龍發怒時，擲三顆骰。
"""
TURNS = [
    [11, ["Openingwordsofthechapter"]],
    [12, ["#Attack", "Rolltwodice", "One"]],
    [13, ["#Attack", "Rollthreedicewhenyouareangryatthedragon"]],
]


def project(root: Path, config: dict | None = None, translated: str = TRANSLATED) -> Path:
    for name, text in {
        "chapters.json": json.dumps({"page_offset": 10, "chapters": {"rules": {"title": "規則"}}} if config is None else config),
        "data/page-turns.json": json.dumps({"rules/index": TURNS}),
        "data/source/rules/index.md": SOURCE,
        f"{DOCS}/rules/index.md": translated,
        "docs/build/book-pages.json": "{}\n",
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def test_repeated_headings_get_the_right_page(tmp_path: Path) -> None:
    marks, remarks = page_marks.build(project(tmp_path))
    assert remarks == []
    assert marks == {"rules/index": [[1], [2, "#攻擊"], [3, "#攻擊"]]}


def test_a_picture_at_the_top_of_a_page_stands_below_its_mark(tmp_path: Path) -> None:
    picture = "![{}](../../assets/extracted/book/page{:03d}_img01_occ01_x0_y0_w90_h300.png)"
    above = f'{picture.format("城門", 11)}\n\n<div class="book-side tall">\n\n{picture.format("高塔", 12)}\n\n</div>'
    marks, _ = page_marks.build(project(tmp_path, translated=TRANSLATED.replace("![圖](a.png)", above)))
    assert marks == {"rules/index": [[1], [2, "高塔"], [3, "#攻擊", 2]]}


def test_a_picture_without_alt_text_leaves_the_mark_at_the_text(tmp_path: Path) -> None:
    picture = "![](../../assets/extracted/book/page012_img01_occ01.png)"
    marks, _ = page_marks.build(project(tmp_path, translated=TRANSLATED.replace("![圖](a.png)", picture)))
    assert marks == {"rules/index": [[1], [2, "#攻擊"], [3, "#攻擊"]]}


def test_nothing_is_marked_without_an_offset(tmp_path: Path) -> None:
    root = project(tmp_path, {"chapters": {"rules": {"title": "規則"}}})
    assert page_marks.build(root) == ({}, [])
    assert page_marks.main(["--write"], root) == 0
    assert (root / "docs/build/book-pages.json").read_text(encoding="utf-8") == "{}\n"


def test_front_matter_without_printed_numbers_is_skipped(tmp_path: Path) -> None:
    marks, _ = page_marks.build(project(tmp_path, {"page_offset": 11, "chapters": {"rules": {}}}))
    assert marks == {"rules/index": [[1, "#攻擊"], [2, "#攻擊"]]}


def test_lost_pages_are_reported(tmp_path: Path) -> None:
    root = project(tmp_path)
    (root / "data/source/rules/index.md").write_text(SOURCE.replace("## Attack\n\nRoll three dice when you are angry at the dragon.", "Other text"), encoding="utf-8")
    marks, remarks = page_marks.build(root)
    assert [mark[0] for mark in marks["rules/index"]] == [1, 2]
    assert len(remarks) == 1 and "第 3 頁" in remarks[0]


def test_heading_mentioned_before_it_starts() -> None:
    keys = ["Seeattackbelowformore", "#Attack", "Rolltwodiceandaddthem"]
    assert page_marks.locate([(5, ["See"]), (6, ["#Attack", "Rolltwodiceandaddthem"])], [k.replace("attack", "Attack") for k in keys])[6] == 1


def test_bilingual_page_is_marked_above_the_translation(tmp_path: Path) -> None:
    root = project(tmp_path, {"mode": "bilingual", "page_offset": 10, "chapters": {"rules": {}}})
    text = "---\ntitle: 規則\n---\n\n本章的開場。\n\n> Opening words of the chapter.\n\n對巨龍發怒時，擲三顆骰。\n\n> Roll three dice when you are angry at the dragon.\n"
    path = root / DOCS / "bilingual/rules/index.md"
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    turns = [TURNS[0], [13, ["Rollthreedicewhenyouareangryatthedragon"]]]
    (root / "data/page-turns.json").write_text(json.dumps({"bilingual/rules/index": turns}), encoding="utf-8")
    marks, _ = page_marks.build(root)
    assert marks == {"bilingual/rules/index": [[1], [3, "對巨龍發怒時擲三顆骰"]]}


def test_books_are_named_only_when_there_are_several() -> None:
    one = {"source": "a.md", "chapters": {"rules": {"title": "規則"}, "gear": {"title": "裝備"}}}
    assert page_marks.book_names(one) == {}
    several = {"chapters": {"core": {"source": "a.md", "title": "核心"}, "atlas": {"source": "b.md", "title": "地圖", "book_name": "地圖集"}}}
    assert page_marks.book_names(several) == {"core": "核心", "atlas": "地圖集"}


def test_writing_drops_the_cached_pages(tmp_path: Path) -> None:
    root = project(tmp_path)
    cache = root / page_marks.RENDER_CACHES[0]
    cache.parent.mkdir(parents=True)
    cache.write_text("{}", encoding="utf-8")
    page_marks.main(["--write"], root)
    assert json.loads((root / "docs/build/book-pages.json").read_text(encoding="utf-8"))["rules/index"][1] == [2, "#攻擊"]
    assert not cache.exists()


@pytest.mark.parametrize("text, expected", [
    ("---\ntitle: 規則\n---\n\nRoll the dice.\n\n![第 3 頁插圖](a.png)\n", False),
    ("擲骰（roll the dice）。", True),
    ("ダイスを振る。判定に成功する。", False),
])
def test_is_translated(text: str, expected: bool) -> None:
    assert is_translated(text) is expected


def test_align_survives_an_extra_block() -> None:
    source, translated = units("## A\n\none\n\n- x\n- y\n"), units("## 甲\n\n一\n\n一之二\n\n- 甲\n- 乙\n")
    pairs = align(source, translated)
    assert [pairs[i][0] for i in (0, 2, 3)] == [0, 3, 4]


def site(root: Path, base: str = "") -> Path:
    project(root)
    style = {"deployment": {"target": "blog", "base_path": base}} if base else {}
    (root / "style-decisions.json").write_text(json.dumps(style), encoding="utf-8")
    pages = {
        "index.html": f'<a href="{base}/rules/#攻擊">規則</a>',
        "rules/index.html": '<h1 id="_top">規則</h1><div class="book-range" data-pages="1–3"></div><p>…</p>'
        '<div class="book-page" role="doc-pagebreak" data-page="2" id="p2"></div><h2 id="攻擊">攻擊</h2>'
        '<div class="book-page" data-page="3" id="p3"></div>',
    }
    for name, html in pages.items():
        (root / "docs/dist" / name).parent.mkdir(parents=True, exist_ok=True)
        (root / "docs/dist" / name).write_text(html, encoding="utf-8")
    return root


@pytest.mark.parametrize("base", ["", "/books/demo"])
def test_links_go_to_the_named_heading_or_the_page(tmp_path: Path, base: str) -> None:
    root = site(tmp_path, base)
    page = root / DOCS / "gear.md"
    page.write_text(
        "---\ntitle: 見第 2 頁\n---\n\n見第 2 頁的「攻擊」、[第 2 頁](/x/)與攻擊（第 2 頁）。\n\n"
        "第 3 頁有例子；見《別本書》第 3 頁與第 9 頁。\n\n```\n第 3 頁\n```\n", encoding="utf-8")
    assert link_page_refs.main(["--write"], root) == 0
    text = page.read_text(encoding="utf-8")
    assert "title: 見第 2 頁\n" in text and "```\n第 3 頁\n```" in text
    assert f"見[第 2 頁的「攻擊」]({base}/rules/#攻擊)、[第 2 頁](/x/)與攻擊（[第 2 頁]({base}/rules/#攻擊)）。" in text
    assert f"[第 3 頁]({base}/rules/#p3)有例子；見《別本書》第 3 頁與第 9 頁。" in text
    link_page_refs.main(["--write"], root)
    assert page.read_text(encoding="utf-8") == text


def test_link_on_the_same_page_has_no_route(tmp_path: Path) -> None:
    root = site(tmp_path)
    page = root / DOCS / "rules/index.md"
    page.write_text(page.read_text(encoding="utf-8") + "\n見第 3 頁。\n", encoding="utf-8")
    link_page_refs.main(["--write"], root)
    assert "見[第 3 頁](#p3)。" in page.read_text(encoding="utf-8")


def test_whole_site_link_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = site(tmp_path, "/books/demo")
    assert check_site_links.main([], root) == 0
    (root / "docs/dist/index.html").write_text(
        '<a href="/books/demo/rules/#p9">a</a><a href="/rules/">b</a><a href="/books/demo/none/">c</a>'
        '<a href="https://example.com/x">d</a><a href="rules/">e</a><a href="#nope">f</a>', encoding="utf-8")
    assert check_site_links.main([], root) == 1
    out = capsys.readouterr().out
    assert "找不到錨點 /books/demo/rules/#p9" in out and "連結少了 /books/demo：/rules/" in out
    assert "找不到頁面 /books/demo/none/" in out and "找不到錨點 #nope" in out and "4 個壞連結" in out


def test_an_address_that_swallowed_the_text_after_it_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = site(tmp_path)
    (root / "docs/dist/index.html").write_text(
        '<a href="http://www.example.com%E3%80%82%E5%BE%8C%E9%9D%A2">www.example.com。後面</a>'
        '<a href="https://example.com/a%E8%AB%8B%E8%A6%8B">https://example.com/a請見</a>'
        '<a href="https://example.com/a">https://example.com/a</a><a href="mailto:a@example.com">寫信</a>'
        '<a href="https://zh.wikipedia.org/wiki/%E9%BE%8D">維基百科的龍</a>', encoding="utf-8")
    assert check_site_links.main([], root) == 1
    out = capsys.readouterr().out
    assert "www.example.com。後面" in out and "example.com/a請見" in out and "2 個壞連結" in out


def test_books_are_named_without_page_numbers_too(tmp_path: Path) -> None:
    config = {"chapters": {"core": {"source": "a.md", "title": "核心"}, "atlas": {"source": "b.md", "title": "地圖集"}}}
    root = project(tmp_path, config)
    assert page_marks.main(["--write"], root) == 0
    marks = json.loads((root / "docs/build/book-pages.json").read_text(encoding="utf-8"))
    assert marks == {"_books": {"core": "核心", "atlas": "地圖集"}}


def test_two_books_in_one_chapter_have_their_own_names_and_numbers(tmp_path: Path) -> None:
    config = {"chapters": {"starter": {"title": "新手套組", "files": {
        "players": {"title": "玩家", "page_offset": 10, "book_name": "玩家手冊", "files": {"rules": {"pages": [11, 13]}}},
        "gm": {"title": "主持人", "page_offset": 9, "book_name": "主持人手冊", "files": {"rules": {"pages": [11, 13]}}},
    }}}}
    root = project(tmp_path, config)
    (root / "data/page-turns.json").write_text(json.dumps({"starter/players/rules": TURNS, "starter/gm/rules": TURNS}))
    for key in ("starter/players/rules", "starter/gm/rules"):
        for folder, text in ((DOCS, TRANSLATED), ("data/source", SOURCE)):
            (root / folder / key).parent.mkdir(parents=True, exist_ok=True)
            (root / folder / f"{key}.md").write_text(text, encoding="utf-8")
    marks, remarks = page_marks.build(root)
    assert remarks == []
    assert marks["_books"] == {"starter/players": "玩家手冊", "starter/gm": "主持人手冊"}
    assert [marks[f"starter/{book}/rules"][0] for book in ("players", "gm")] == [[1], [2]]


def test_a_nameless_chapter_among_several_books_is_reported(tmp_path: Path) -> None:
    config = {"page_offset": 10, "chapters": {
        "rules": {"title": "規則", "source": "a.md"}, "magic": {"title": "魔法", "source": "a.md"},
        "monsters": {"title": "怪物", "source": "b.md"},
    }}
    _, remarks = page_marks.build(project(tmp_path, config))
    assert len(remarks) == 1 and "rules" in remarks[0] and "book_name" in remarks[0]
