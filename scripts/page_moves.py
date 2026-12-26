#!/usr/bin/env python3
"""Keep old addresses working after pages were moved, renamed or merged: writes docs/build/redirects.json.

Usage:
    uv run python scripts/page_moves.py --since <commit>              list where the pages of that commit are now
    uv run python scripts/page_moves.py --since <commit> --write      write them
    uv run python scripts/page_moves.py --set /old/ /new/#heading --write   name one by hand (repeatable)

`<commit>` is the state the readers have bookmarks of, usually the last one that was published. A page that is gone
since then is looked up by its text: the address leads to the page where the text starts now, and to the heading
above it when that is not the top of the page. Addresses that moved earlier are followed to their present place.
docs/build/redirects.mjs turns the list into pages when the site is built. Exit 1: some address has no new place yet.
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tarfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import _console  # noqa: F401  (UTF-8 stdout on Windows)
from _source_pages import DOCS_DIR, plain
from proofread_scan import MARKDOWN, SUFFIXES, add_anchor, frontmatter, heading_text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REDIRECTS = Path("docs/build/redirects.json")
MIN_LINE = 6  # letters; shorter lines stand on many pages
MIN_SHARE = 0.2  # of the old text that a page must hold to count as its new place


def route_of(page: str) -> str:
    """「rules/combat/index.md」 → 「/rules/combat/」"""
    path = f"/{page.rsplit('.', 1)[0]}/".removesuffix("/index/").strip("/")
    return f"/{path}/" if path else "/"


@dataclass(frozen=True)
class Page:
    title: str
    lines: list[str]  # below the frontmatter


def read_page(text: str) -> Page:
    lines = text.splitlines()
    start, title, _ = frontmatter(lines)
    return Page(title, lines[start:])


def current_pages(root: Path) -> dict[str, Page]:
    docs = root / DOCS_DIR
    files = sorted(path for path in docs.rglob("*") if path.suffix in SUFFIXES)
    return {route_of(path.relative_to(docs).as_posix()): read_page(path.read_text(encoding="utf-8-sig")) for path in files}


def pages_at(root: Path, commit: str) -> dict[str, Page]:
    result = subprocess.run(["git", "archive", commit, DOCS_DIR], cwd=root, capture_output=True, check=False)
    if result.returncode:
        raise ValueError(f"讀不到 {commit} 的頁面：{result.stderr.decode(errors='replace').strip()}")
    pages = {}
    with tarfile.open(fileobj=io.BytesIO(result.stdout)) as archive:
        for entry in archive:
            if entry.isfile() and entry.name.endswith(SUFFIXES) and (file := archive.extractfile(entry)):
                pages[route_of(entry.name.removeprefix(DOCS_DIR))] = read_page(file.read().decode("utf-8-sig"))
    return pages


def anchor_above(lines: list[str], at: int, title: str = "") -> str:
    """The anchor of the last heading at or above a line, or of the one that has the title of the old page.
    Empty when that heading opens the page."""
    blocks = MARKDOWN.parse("\n".join(lines))
    seen: set[str] = set()
    last = named = None
    for block, text in zip(blocks, blocks[1:]):
        if block.type == "heading_open" and block.map and block.map[0] <= at:
            name = heading_text(text)
            anchor = add_anchor(seen, name)
            last = f"#{anchor}" if any(line.strip() for line in lines[:block.map[0]]) else ""
            if name == title:
                named = last
    return next((anchor for anchor in (named, last) if anchor is not None), "")


def find_moves(old: dict[str, Page], new: dict[str, Page]) -> tuple[dict[str, str], list[str]]:
    """Return the new address of every old page that is gone, and the pages whose text was not found."""
    places: dict[str, dict[str, int]] = defaultdict(dict)
    for route, page in new.items():
        for number, line in enumerate(page.lines):
            places[plain(line)].setdefault(route, number)
    moves, lost = {}, []
    for route in sorted(old.keys() - new.keys()):
        lines = [text for text in map(plain, old[route].lines) if len(text) >= MIN_LINE]
        weight: Counter[str] = Counter()
        for text in lines:
            for place in places.get(text, ()):
                weight[place] += len(text)
        enough = MIN_SHARE * sum(map(len, lines))
        holders = {place for place, letters in weight.items() if letters >= enough}
        first = next((text for text in lines if holders & places.get(text, {}).keys()), None)
        if first is None:
            lost.append(route)
            continue
        target = max(holders & places[first].keys(), key=lambda place: weight[place])
        moves[route] = target + anchor_above(new[target].lines, places[first][target], old[route].title)
    return moves, lost


def merge(kept: dict[str, str], moves: dict[str, str], present: set[str]) -> tuple[dict[str, str], list[str]]:
    """Add moves to the redirects in use, lead older ones on to the present place, and drop those that are
    pages again. Also returns the addresses that still lead nowhere."""
    result, lost = {}, []
    for start, target in {**kept, **moves}.items():
        if start in present:
            continue
        seen = {start}
        while (route := target.partition("#")[0]) not in present and route in moves | kept and route not in seen:
            seen.add(route)
            onward, anchor = (moves | kept)[route], target.partition("#")[2]
            target = onward if "#" in onward or not anchor else f"{onward}#{anchor}"
        if route in present:
            result[start] = target
        else:
            lost.append(start)
            if start in kept:
                result[start] = kept[start]
    return dict(sorted(result.items())), lost


def read_redirects(root: Path) -> dict[str, str]:
    path = root / REDIRECTS
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def write_redirects(root: Path, redirects: dict[str, str]) -> None:
    path = root / REDIRECTS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(redirects, ensure_ascii=False, indent="\t") + "\n", encoding="utf-8")


def address(text: str) -> str:
    """「old/page#x」 → 「/old/page/#x」"""
    route, mark, anchor = text.partition("#")
    route = route.strip("/")
    return (f"/{route}/" if route else "/") + mark + anchor


def main(argv: Sequence[str] | None = None, root: Path = PROJECT_ROOT) -> int:
    parser = argparse.ArgumentParser(description="列出或寫入已搬動頁面的新網址，讓舊網址自動轉過去。")
    parser.add_argument("--since", metavar="COMMIT", help="讀者手上的舊網址屬於哪個 commit（通常是上次發布的版本）")
    parser.add_argument("--set", dest="pairs", nargs=2, action="append", default=[], metavar=("OLD", "NEW"), help="自行指定一個舊網址的新位置")
    parser.add_argument("--write", action="store_true", help=f"寫入 {REDIRECTS.as_posix()}")
    args = parser.parse_args(argv)
    new = current_pages(root)
    try:
        moves, lost = find_moves(pages_at(root, args.since), new) if args.since else ({}, [])
    except ValueError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2
    by_hand = {address(old): address(target) for old, target in args.pairs}
    kept = read_redirects(root)
    redirects, dangling = merge(kept, moves | by_hand, set(new))
    for old, target in redirects.items():
        if kept.get(old) != target:
            print(f"{old} → {target}")
    missing = sorted(set(lost) - redirects.keys() | set(dangling))
    for old in missing:
        print(f"⚠️ {old}：找不到新的位置，請用 --set {old} <新網址> 指定")
    if args.write:
        write_redirects(root, redirects)
        print(f"✓ {REDIRECTS.as_posix()}：{len(redirects)} 個舊網址")
    else:
        print(f"{len(redirects)} 個舊網址；加上 --write 寫入")
    return int(bool(missing))


if __name__ == "__main__":
    sys.exit(main())
