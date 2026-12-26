#!/usr/bin/env python3
"""Mark where the printed book turns a page: writes docs/build/book-pages.json.

Usage:
    uv run python scripts/page_marks.py offset <book.pdf>   suggest page_offset from the printed numbers
    uv run python scripts/page_marks.py                     list the marks that would be written
    uv run python scripts/page_marks.py --write             write them

`split_chapters.py` records in data/page-turns.json how the text of every PDF page begins. This script
finds those beginnings in the source text, goes to the same place in the translation and writes down the
printed page number there. The printed number is the PDF page minus `page_offset` in chapters.json, set for
the whole book, per top-level chapter or per group inside one. Without `page_offset` nothing is marked and the site shows no numbers;
the names of the books are still written when there are several, for the links that lead from one book into another.
Run it again after text edits; translation_completion.py does so before it builds the site.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from bisect import bisect_right
from collections import Counter
from itertools import accumulate
from pathlib import Path
from typing import Any, Sequence

import _console  # noqa: F401  (UTF-8 stdout on Windows)
from _source_pages import DOCS_DIR, Unit, align, is_translated, plain, source_text, unit_key, units
from split_chapters import normalize_files

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHAPTERS = Path("chapters.json")
TURNS = Path("data/page-turns.json")
MARKS = Path("docs/build/book-pages.json")
# Astro keeps rendered pages here and does not notice that the marks changed.
RENDER_CACHES = (Path("docs/node_modules/.astro/data-store.json"), Path("docs/.astro/data-store.json"))

BOOK_KEYS = ("page_offset", "book_name")

Turns = list[tuple[int, list[str]]]


PREFIXES = (40, 24, 14)  # a repaired source often differs somewhere, so shorter beginnings are tried too
WINDOW = 900  # letters within which the second and third beginning of a page confirm the first


def _occurrences(stream: str, start: str) -> list[int]:
    for length in PREFIXES:
        if length > PREFIXES[-1] and len(start) <= length // 2:
            continue
        hits = [match.start() for match in re.finditer(re.escape(start[:length]), stream)]
        if hits:
            return hits
    return []


def locate(turns: Turns, keys: Sequence[str]) -> dict[int, int]:
    """Find the block that starts each PDF page; keys are the unit_key() of every block of the page.

    Beginnings are searched in the joined text, so it does not matter when a repair split or merged blocks.
    Pages must follow each other in the order they were recorded, which settles beginnings that occur more
    than once. Page numbers may jump back where the site joins a story that the book splits.
    """
    texts = [key.lstrip("#") for key in keys]
    offsets = [0, *accumulate(map(len, texts))]
    stream = "".join(texts)
    chain: list[tuple[float, int, int, int]] = []  # score, page, block, previous link
    for page, starts in turns:
        spots = [_occurrences(stream, start.lstrip("#")) if start.lstrip("#") else [] for start in starts]
        options: dict[int, float] = {}
        for number, hits in enumerate(spots):
            for spot in hits:
                block = bisect_right(offsets, spot) - 1
                whole = spot == offsets[block]
                if not whole:
                    block += 1  # the page turns inside a block: the next one is the first that starts on the page
                score = min(len(starts[number]), 30) / 30 - 0.2 * number + 0.3 * whole
                for later, others in enumerate(spots[number + 1 :], number + 1):
                    gap = min((other - spot for other in others if other > spot), default=WINDOW)
                    # A heading that is also mentioned a little earlier is farther from what follows it.
                    score += min(len(starts[later]), 30) / 30 * max(0, 1 - gap / WINDOW)
                if block < len(texts) and score > 0.4:
                    options[block] = max(options.get(block, 0), score)
        found = []
        for block, score in options.items():
            before = [i for i, link in enumerate(chain) if link[1] != page and link[2] < block]
            best = max(before, key=lambda i: chain[i][0], default=-1)
            # Among equal beginnings the one nearest to the previous page wins.
            far = 0.05 * (block - (chain[best][2] if best >= 0 else 0)) / len(texts)
            found.append((score - far + (chain[best][0] if best >= 0 else 0), page, block, best))
        chain += found
    out: dict[int, int] = {}
    link = max(range(len(chain)), key=lambda i: chain[i][0], default=-1)
    while link >= 0:
        _, page, block, link = chain[link]
        out[page] = block
    return out


_PICTURE = re.compile(r"!\[[^\]]*\]\([^)]*/page(\d{3,})_[^)]*\)")


def _above_pictures(lines: Sequence[str], line: int, pdf_page: int) -> int:
    """The first picture of the page when pictures stand right above its text, or else the line itself.

    extract_pdf.py names a picture after its PDF page. A picture without alt text cannot carry the mark."""
    top = line
    for at in range(line - 1, -1, -1):
        rest = re.sub(r"<!--.*?-->|</?div\b[^>]*>", "", lines[at]).strip()
        pages = {int(number) for number in _PICTURE.findall(rest)}
        if _PICTURE.sub("", rest).strip() or (pages and pages != {pdf_page}):
            break
        if pages and plain(lines[at]):
            top = at
    return top


def _entry(printed: int, texts: Sequence[str], line: int, last: int) -> list[Any]:
    """A mark as docs/build/book-pages.mjs reads it: page, start of the line, nth later line that starts so."""
    full, start, nth = texts[line], "", 1
    for length in (14, 24, 40, len(full)):
        start = full[:length]
        nth = sum(text.startswith(start) for text in texts[last + 1 : line + 1])
        if nth == 1:
            break
    return [printed, start] + ([nth] if nth > 1 else [])


def page_entries(turns: Turns, source: str, page: str, offset: int) -> tuple[list[list[Any]], list[int], list[int]]:
    """Marks of one content page, the printed pages it lost and those placed by estimate."""
    theirs: list[Unit] = units(page)
    bilingual = source == page and is_translated(page)
    ours = theirs if bilingual else units(source)
    found = locate(turns, [unit_key(unit) for unit in ours])
    pairs = align(ours, theirs)
    lines = page.split("\n")
    body = lines.index("---", 1) + 1 if lines[0] == "---" and "---" in lines[1:] else 0
    texts = [""] * body + [plain(line) for line in lines[body:]]

    entries: list[list[Any]] = []
    lost, guessed = [], []
    last = -1
    for number, (pdf_page, _) in enumerate(turns):
        printed = pdf_page - offset
        if printed < 1:
            continue
        if number == 0:
            entries.append([printed])
            last = next((i for i, text in enumerate(texts) if text), 0)
            continue
        at = found.get(pdf_page)
        if at is None or at not in pairs:
            lost.append(printed)
            continue
        target, certain = pairs[at]
        if bilingual and theirs[target].kind == "quote" and target and theirs[target - 1].kind != "quote":
            target -= 1  # the translation stands above the quoted source
        line = theirs[target].line
        while line < len(texts) and not texts[line]:
            line += 1
        if line < len(texts):
            line = _above_pictures(lines, line, pdf_page)
        if line >= len(texts) or line <= last:
            lost.append(printed)
            continue
        entries.append(_entry(printed, texts, line, last))
        if not certain:
            guessed.append(printed)
        last = line
    return entries, lost, guessed


def book_settings(config: dict[str, Any], key: str) -> dict[str, Any]:
    """page_offset and book_name of a content page: those of the folder nearest to it win, so that two books
    can share a top-level chapter."""
    settings = {name: config[name] for name in BOOK_KEYS if name in config}
    files = config.get("chapters", {})
    for part in key.removeprefix("bilingual/").split("/"):
        entry = files.get(part)
        if not isinstance(entry, dict):
            break
        settings |= {name: entry[name] for name in BOOK_KEYS if name in entry}
        files = normalize_files(entry.get("files", {}))
    return settings


def _named_folders(files: dict[str, Any], path: str) -> dict[str, str]:
    names = {}
    for slug, entry in normalize_files(files).items():
        if "files" in entry:
            here = f"{path}/{slug}"
            if name := entry.get("book_name"):
                names[here] = name
            names |= _named_folders(entry["files"], here)
    return names


def _sources(config: dict[str, Any]) -> Counter[str]:
    """How many top-level chapters come from each source file."""
    chapters = [entry for entry in config.get("chapters", {}).values() if isinstance(entry, dict)]
    return Counter(entry.get("source", config.get("source", "")) for entry in chapters)


def book_names(config: dict[str, Any]) -> dict[str, str]:
    """Names shown beside the numbers and on links into another book when one site holds several, by folder: `book_name`, or the title of
    a top-level chapter that is the only one from its source."""
    chapters = {slug: entry for slug, entry in config.get("chapters", {}).items() if isinstance(entry, dict)}
    sources = _sources(config)
    names = {}
    for slug, entry in chapters.items():
        alone = len(sources) > 1 and sources[entry.get("source", config.get("source", ""))] == 1
        if name := entry.get("book_name") or (entry.get("title") if alone else None):
            names[slug] = name
        names |= _named_folders(entry.get("files", {}), slug)
    return names


def build(root: Path) -> tuple[dict[str, Any], list[str]]:
    """Return the content of book-pages.json and the remarks to print."""
    config = json.loads((root / CHAPTERS).read_text(encoding="utf-8"))
    names = book_names(config)
    books = {"_books": names} if names else {}
    if not (root / TURNS).is_file():
        return books, [f"沒有 {TURNS}：請執行 split_chapters.py --turns-only"] if _any_offset(config) else []
    recorded = json.loads((root / TURNS).read_text(encoding="utf-8"))
    marks: dict[str, Any] = {}
    remarks: list[str] = []
    for key, turns in recorded.items():
        offset = book_settings(config, key).get("page_offset")
        path = root / DOCS_DIR / f"{key}.md"
        if offset is None or not turns:
            continue
        if not path.is_file():
            remarks.append(f"{key}：找不到頁面")
            continue
        page = path.read_text(encoding="utf-8")
        source = page if key.startswith("bilingual/") else source_text(root, f"{DOCS_DIR}{key}.md")
        if source is None:
            remarks.append(f"{key}：data/source/ 沒有原文，無法對照頁碼")
            continue
        entries, lost, guessed = page_entries([(p, starts) for p, starts in turns], source, page, offset)
        if entries:
            marks[key] = entries
        if lost:
            remarks.append(f"{key}：原書第 {'、'.join(map(str, lost))} 頁找不到開頭，未標示")
        if guessed:
            remarks.append(f"{key}：原書第 {'、'.join(map(str, guessed))} 頁的位置是推算的，請確認")
    pages = [key.removeprefix("bilingual/") for key in marks]
    if len(_sources(config)) > 1 or names:
        for slug in sorted({page.split("/")[0] for page in pages if not any(page.startswith(f"{folder}/") for folder in names)}):
            remarks.append(f"{slug}：網站收錄多本書，但這一章沒有書名，頁面只會顯示「原書」；請在 chapters.json 設定 book_name")
    return books | marks, remarks


def _any_offset(config: dict[str, Any]) -> bool:
    return '"page_offset":' in json.dumps(config)


def dump(marks: dict[str, Any]) -> str:
    rows = ",\n".join(f"\t{json.dumps(key, ensure_ascii=False)}: {json.dumps(value, ensure_ascii=False)}" for key, value in marks.items())
    return "{\n" + rows + "\n}\n" if rows else "{}\n"


def suggest_offset(pdf: Path) -> list[tuple[int, int]]:
    """Count, over all pages, PDF page minus a number standing alone at the top or bottom edge."""
    import pymupdf

    votes: Counter[int] = Counter()
    with pymupdf.open(pdf) as document:
        for number, page in enumerate(document, start=1):
            height = page.rect.height
            seen = {
                number - int(word[4])
                for word in page.get_text("words")
                if re.fullmatch(r"\d{1,4}", word[4]) and (word[3] < height * 0.12 or word[1] > height * 0.88)
            }
            votes.update(seen)
    return votes.most_common(3)


def main(argv: Sequence[str] | None = None, root: Path = PROJECT_ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", nargs="?", choices=["offset"], help="offset：從 PDF 頁緣的數字推算 page_offset")
    parser.add_argument("pdf", nargs="?", type=Path)
    parser.add_argument("--write", action="store_true", help=f"寫入 {MARKS}")
    args = parser.parse_args(argv)
    if args.command == "offset":
        if not args.pdf or not args.pdf.is_file():
            parser.error("請指定 PDF 檔")
        votes = suggest_offset(args.pdf)
        if not votes:
            print("頁緣沒有可讀的頁碼，請翻開 PDF 對照後自行填寫 page_offset")
            return 1
        for offset, count in votes:
            print(f"page_offset {offset}：{count} 頁符合")
        return 0

    marks, remarks = build(root)
    count = sum(len(value) for key, value in marks.items() if key != "_books")
    for remark in remarks:
        print(f"⚠️ {remark}")
    if not count:
        print("沒有頁碼可標示（chapters.json 沒有 page_offset 時，網站不顯示原書頁碼）")
    if args.write:
        text = dump(marks)
        target = root / MARKS
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8")
            for cache in RENDER_CACHES:
                (root / cache).unlink(missing_ok=True)
        print(f"✓ {MARKS}：{count} 個頁碼標記")
    elif count:
        print(f"{count} 個頁碼標記；加上 --write 寫入")
    return 0


if __name__ == "__main__":
    sys.exit(main())
