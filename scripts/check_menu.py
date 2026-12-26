#!/usr/bin/env python3
"""Check how the pages of the site are divided and named, as a reader sees them in the menu.

Usage:
    uv run python scripts/check_menu.py            every page
    uv run python scripts/check_menu.py rules      one chapter

Must be fixed (exit 1):
- an address that repeats a part right after itself, such as /the-tomb/the-tomb/;
- a title that joins several entries of the book, such as 「甲～乙」.
Reminders, to compare with the book (exit 0):
- an address that repeats a part further down, such as /capital/history/capital/;
- a number missing in a row, such as scene 4 followed by scene 6. Often the book itself skips it;
- a chapter short enough for one page that is divided, unless its pages are items of their own.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Sequence

import yaml

import _console  # noqa: F401  (UTF-8 stdout on Windows)
from _source_pages import DOCS_DIR
from page_moves import Page, current_pages

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ONE_PAGE = 4500  # words of the source; the paging rules of chapter-split use the same limit
HAN_PER_WORD = 1.55  # Chinese characters that one English word becomes, measured on a finished translation

CHINESE_DIGITS = "零一二三四五六七八九"
CHINESE_NUMBER = "[零一二三四五六七八九十]"
NUMBER = rf"(?:\d+|{CHINESE_NUMBER}+)"
# 「場景 4」「第四章」「Scene 4」「4. 前室」「4：前室」
NUMBERED = re.compile(rf"^(?P<lead>第|[^\W\d_]*?)\s*(?P<number>{NUMBER})(?P<tail>[章節幕場部卷冊篇回]|(?=\s*[.、：:－–—-])|(?=\s)|$)")
JOINED = re.compile(r"(?P<left>\S)\s*[~～〜]\s*(?P<right>\S)")


def number_of(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    tens, ten, ones = text.rpartition("十")
    if any(len(part) > 1 or part not in CHINESE_DIGITS for part in (tens, ones)):
        return None
    return (10 * (CHINESE_DIGITS.index(tens) if tens else 1) if ten else 0) + (CHINESE_DIGITS.index(ones) if ones else 0)


def repeated_parts(routes: Iterable[str]) -> dict[str, bool]:
    """The shortest addresses that repeat a part of themselves, and whether both stand side by side."""
    found = {}
    for route in routes:
        parts = [part for part in route.split("/") if part]
        for index, part in enumerate(parts):
            if part in parts[:index]:
                found[f"/{'/'.join(parts[:index + 1])}/"] = parts[index - 1] == part
                break
    return found


def joins_entries(title: str) -> bool:
    """「甲～乙」 joins two entries; 「1～3 級」 is a range."""
    number = re.compile(rf"\d|{CHINESE_NUMBER}")
    return any(not (number.match(m["left"]) and number.match(m["right"])) for m in JOINED.finditer(title))


def skipped_numbers(titles: Iterable[str]) -> list[str]:
    """Numbers missing between the lowest and the highest one of each numbered row among sibling titles."""
    rows: dict[tuple[str, str], set[int]] = defaultdict(set)
    for title in titles:
        if (match := NUMBERED.match(title)) and (number := number_of(match["number"])) is not None:
            rows[match["lead"], match["tail"]].add(number)
    return [
        f"{lead}{number}{tail}"
        for (lead, tail), found in rows.items() if len(found) > 1 and max(found) - min(found) < 3 * len(found)
        for number in range(min(found), max(found)) if number not in found
    ]


def words(page: Page) -> int:
    """Length of a page in words of the source, translated or not."""
    text = re.sub(r"<!--.*?-->|\]\([^)]*\)", "", "\n".join(page.lines), flags=re.S)
    return round(len(re.findall(r"[\u3400-\u9fff]", text)) / HAN_PER_WORD) + len(re.findall(r"[A-Za-z][A-Za-z'’-]*", text))


def check(pages: dict[str, Page], labels: dict[str, str]) -> tuple[list[str], list[str]]:
    """Return what must be fixed and the reminders. `labels` are the group names of the `_meta.yml` files by route."""
    errors, reminders = [], []
    below: dict[str, list[str]] = defaultdict(list)
    for route, adjacent in repeated_parts([*pages, *labels]).items():
        name = route.rstrip("/").rpartition("/")[2]
        (errors if adjacent else reminders).append(f"{route}：網址裡的 {name} 重複了")
    for route, page in pages.items():
        if joins_entries(page.title):
            errors.append(f"{route}：標題「{page.title}」把幾個項目併在一起，請一項一頁，或用它們共同的名稱")
        if skipped := skipped_numbers(re.sub(r"<!--.*?-->|[*_]", "", line).lstrip("# ") for line in page.lines if re.match(r"#{2,6} ", line)):
            reminders.append(f"{route}：頁內標題跳過了{'、'.join(skipped)}")
    for route, label in labels.items():
        if joins_entries(label):
            errors.append(f"{route}：選單名稱「{label}」把幾個項目併在一起")
    for route in {**pages, **labels}:
        if route != "/":
            below[route.rstrip("/").rpartition("/")[0] + "/"].append(route)
    for parent, children in sorted(below.items()):
        titles = [labels.get(child) or pages[child].title for child in children]
        if skipped := skipped_numbers(titles):
            reminders.append(f"{parent}：選單跳過了{'、'.join(skipped)}")
        inside = [child for child in children if child in pages] + ([parent] if parent in pages else [])
        if parent != "/" and len(inside) > 1 and not any(child in below for child in children):
            total = sum(words(pages[route]) for route in inside)
            if total <= ONE_PAGE:
                name = labels.get(parent) or (pages[parent].title if parent in pages else parent)
                reminders.append(f"{parent}：「{name}」分成 {len(inside)} 頁，合計約 {round(total, -2)} 個英文字；若不是各自獨立的項目，可以合成一頁")
    return errors, reminders


def group_labels(root: Path) -> dict[str, str]:
    docs = root / DOCS_DIR
    labels = {}
    for path in sorted(docs.rglob("_meta.yml")):
        meta = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        folder = path.parent.relative_to(docs).as_posix()
        if folder != "." and meta.get("label"):
            labels[f"/{folder}/"] = str(meta["label"])
    return labels


def main(argv: Sequence[str] | None = None, root: Path = PROJECT_ROOT) -> int:
    parser = argparse.ArgumentParser(description="檢查分頁與選單：重複的網址、併在一起的標題、跳號、過度切分的短章。")
    parser.add_argument("chapters", nargs="*", help="只檢查這些章節（網址開頭），例如 rules/combat")
    args = parser.parse_args(argv)
    starts = tuple(f"/{chapter.strip('/')}/" for chapter in args.chapters) or ("/",)
    pages = {route: page for route, page in current_pages(root).items() if route.startswith(starts)}
    errors, reminders = check(pages, {route: label for route, label in group_labels(root).items() if route.startswith(starts)})
    for line in errors:
        print(f"❌ {line}")
    for line in reminders:
        print(f"💡 {line}")
    print(f"{len(pages)} 頁：{len(errors)} 處要修正，{len(reminders)} 個提醒（請對照原書）")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
