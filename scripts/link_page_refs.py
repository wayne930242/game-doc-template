#!/usr/bin/env python3
"""把「第 60 頁」「第 207 頁的「隱形」」這類原書頁碼變成站內連結。

用法：
    (cd docs && bun run build) && uv run python scripts/link_page_refs.py [--write] [頁面或目錄 …]

需要原書頁碼標記（page_marks.py --write）與最新的建置結果。頁碼會連到那一頁裡句子提到的標題，
沒有提到標題就連到該頁的標記（#p60）。已經是連結的文字不會更動，因此可以重複執行。
沒有 --write 時只列出結果。清單裡「請確認」的連結是推測的，「找不到」的頁碼維持原樣，要人工處理。
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path

import _console  # noqa: F401  (UTF-8 stdout on Windows)
from _source_pages import DOCS_DIR
from check_site_links import base_path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOKEN = re.compile(
    r'<(?P<tag>div|span)\b(?P<mark>[^>]*\bclass="book-page"[^>]*)>'
    r'|<h[2-6]\b[^>]*?\bid="(?P<id>[^"]+)"[^>]*>(?P<name>.*?)</h[2-6]>',
    re.S,
)
PAGE = r"第 ?(?P<page>\d+)(?: ?[-–—~～至到] ?(?P<last>\d+))? ?頁"
REF = re.compile(rf"(?:《(?P<book>[^《》]+)》(?:的)?)?{PAGE}(?:的?「(?P<title>[^「」]*(?:「[^「」]*」)?[^「」]*)」)?")
KEEP = re.compile(r"!?\[[^\[\]]*\]\([^)]*\)|`[^`]*`|<!--.*?-->|<[^>]*>")
LABELS = {"part": "標題只有部分相同", "elsewhere": "標題在別的頁碼", "title-missing": "找不到標題，連到頁首標記", "before": "那一頁沒有標記，連到前面最近的標記"}


def norm(text: str) -> str:
    """Letters and digits of a name, without markup and without glosses in brackets."""
    text = re.sub(r"<[^>]+>|[*_]", "", unescape(text))
    text = re.sub(r"（[^（）]*）|\([^()]*\)|〔[^〕]*〕", "", text)
    return "".join(c for c in text if c.isalnum()).lower()


@dataclass
class Book:
    """Where the printed pages and the headings of one book are on the site."""

    heads: dict[int, list[tuple[str, str]]] = field(default_factory=lambda: defaultdict(list))
    marks: dict[int, str] = field(default_factory=dict)

    def find(self, page: int, title: str | None, before: str) -> tuple[str | None, str]:
        """Return the address and how it was found."""
        if title:
            want = norm(title)
            near = [head for number in (page, page + 1, page - 1) for head in self.heads.get(number, [])]
            for name, url in near:
                if want and name == want:
                    return url, "title"
            for name, url in near:
                if len(want) > 1 and len(name) > 1 and (want in name or name in want):
                    return url, "part"
            far = [url for heads in self.heads.values() for name, url in heads if name == want]
            if len(far) == 1:
                return far[0], "elsewhere"
        else:
            tail = norm(before[-60:])[-24:]
            named = [head for head in self.heads.get(page, []) if len(head[0]) > 1 and tail.endswith(head[0])]
            if named:
                return max(named, key=lambda head: len(head[0]))[1], "name"
        if page not in self.marks and (earlier := [number for number in self.marks if page - 3 <= number < page]):
            return self.marks[max(earlier)], "before"  # a picture page, or its text was joined to another page
        return self.marks.get(page), "title-missing" if title else "page"


def read_site(dist: Path) -> tuple[dict[str, Book], dict[str, str]]:
    """Read the built pages: books by name, and the book of every route."""
    books: dict[str, Book] = defaultdict(Book)
    book_of: dict[str, str] = {}
    for path in sorted(dist.rglob("index.html")):
        relative = path.parent.relative_to(dist).as_posix()
        if relative.startswith("_preview"):
            continue
        url = "/" if relative == "." else f"/{relative}/"
        html = path.read_text(encoding="utf-8")
        shown = re.search(r'<div\b[^>]*\bclass="book-range"[^>]*>', html)
        if not shown:
            continue
        first = re.search(r'data-pages="(\d+)', shown[0])
        name = re.search(r'data-book="([^"]*)"', shown[0])
        book_of[url] = unescape(name[1]) if name else ""
        book = books[book_of[url]]
        page = int(first[1]) if first else None
        if page and (title := re.search(r'<h1\b[^>]*\bid="_top"[^>]*>(.*?)</h1>', html, re.S)):
            book.heads[page].append((norm(title[1]), url))
            book.marks.setdefault(page, url)
        # The search index puts a copy of the text at the end of the page.
        for match in TOKEN.finditer(html.split("data-search-mirror")[0], shown.end()):
            if match["mark"]:
                page = int(re.search(r'data-page="(\d+)"', match["mark"])[1])
                if f'id="p{page}"' in match["mark"]:
                    book.marks.setdefault(page, f"{url}#p{page}")
            elif page:
                book.heads[page].append((norm(match["name"]), f"{url}#{unescape(match['id'])}"))
    return dict(books), book_of


def route(page: str) -> str:
    """Route of a content file given relative to the docs root."""
    stem = re.sub(r"(?:^|/)index$", "", re.sub(r"\.mdx?$", "", page))
    return f"/{stem}/" if stem else "/"


def link_page(text: str, here: str, books: dict[str, Book], own: str, base: str) -> tuple[str, list[tuple[str, str, str | None]]]:
    """Link the references of one page. Returns the text and (how, reference, address) of each."""
    done: list[tuple[str, str, str | None]] = []
    lines = text.split("\n")
    start = lines.index("---", 1) + 1 if lines[0] == "---" and "---" in lines[1:] else 0
    fence = ""
    for index in range(start, len(lines)):
        line = lines[index]
        if marker := re.match(r"\s*(```+|~~~+)", line):
            fence = "" if fence and marker[1].startswith(fence) else fence or marker[1]
            continue
        if fence or re.match(r"#{1,6} |:::|import ", line) or (here.startswith("/bilingual/") and line.startswith(">")):
            continue
        kept = [match.span() for match in KEEP.finditer(line)]

        def swap(match: re.Match[str]) -> str:
            if any(a < match.end() and match.start() < b for a, b in kept):
                return match[0]
            before = line[: match.start()]
            name = match["book"]
            if name is None and (named := re.search(r"《([^《》]+)》(?:（[^（）]*）)?[^。；《》]{0,12}$", before)):
                name = named[1]
            book = own
            if name is not None:
                book = next((key for key in books if key and norm(key) == norm(name)), None)
                if book is None:
                    done.append(("other-book", match[0], None))
                    return match[0]
            url, how = books[book].find(int(match["page"]), match["title"], before) if book in books else (None, "")
            if url is None:
                done.append(("missing", match[0], None))
                return match[0]
            path, _, anchor = url.partition("#")
            target = f"#{anchor}" if path == here and anchor else f"{base}{url}"
            done.append((how, match[0], target))
            return f"[{match[0]}]({target})"

        lines[index] = REF.sub(swap, line)
    return "\n".join(lines), done


def main(argv: Sequence[str] | None = None, root: Path = PROJECT_ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="*", type=Path, help="只處理這些頁面或目錄（預設：全部）")
    parser.add_argument("--write", action="store_true", help="寫入連結")
    args = parser.parse_args(argv)
    docs, dist = root / DOCS_DIR, root / "docs" / "dist"
    if not dist.is_dir():
        print("找不到 docs/dist，請先建置網站", file=sys.stderr)
        return 2
    books, book_of = read_site(dist)
    if not books:
        print("網站上沒有原書頁碼標記：請在 chapters.json 設定 page_offset，執行 page_marks.py --write 後重新建置", file=sys.stderr)
        return 2
    scopes = [path if path.is_absolute() else root / path for path in args.paths] or [docs]
    files = sorted({file for scope in scopes for file in ([scope] if scope.is_file() else scope.rglob("*.md*")) if file.suffix in (".md", ".mdx")})
    base, count = base_path(root), Counter()
    for file in files:
        name = file.resolve().relative_to(docs.resolve()).as_posix()
        here = route(name)
        text = file.read_text(encoding="utf-8")
        new, done = link_page(text, here, books, book_of.get(here, next(iter(books)) if len(books) == 1 else ""), base)
        for how, reference, url in done:
            count["linked" if url else "left"] += 1
            if how in LABELS:
                print(f"請確認（{LABELS[how]}）　{name}：{reference} → {url}")
            elif url is None:
                print(f"{'未連結（別本書）' if how == 'other-book' else '找不到'}　{name}：{reference}")
        if args.write and new != text:
            file.write_text(new, encoding="utf-8")
    print(f"{'已連結' if args.write else '可連結'} {count['linked']} 處，{count['left']} 處維持原樣")
    return 0


if __name__ == "__main__":
    sys.exit(main())
