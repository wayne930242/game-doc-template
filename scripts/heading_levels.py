#!/usr/bin/env python3
"""整理網站頁面的標題層級，並以 HTML 註解保留原檔的標題，供日後逐行比對。

網站規則：頁面標題由 frontmatter 的 title 顯示，內文標題從 H2 開始、不跳級，也不重複頁面標題。
同一節裡，排在第一個大標題前面的小標題維持較小的層級，不會變成和大標題同級。
原書的標題階層不符合這項規則，所以改動過的標題都在同一行留下不會顯示的標記：

- 層級改過的標題：`### 特性 <!-- src-heading: h4 -->`
- 與頁面標題重複而移除的標題：`<!-- src-heading: # 動物夥伴 -->`

標記不增減行數，因此還原後的檔案可以和英文原檔逐行比對。

使用方式：
    uv run python scripts/heading_levels.py normalize [路徑 ...]      整理標題（可重複執行）
    uv run python scripts/heading_levels.py restore --out <目錄> [路徑 ...]  把還原後的副本寫到另一個目錄
    uv run python scripts/heading_levels.py check [路徑 ...]          列出尚未整理的頁面
"""

from __future__ import annotations

import _console  # noqa: F401  (UTF-8 stdout on Windows)
import argparse
import re
import sys
from pathlib import Path
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCS_ROOT = PROJECT_ROOT / "docs" / "src" / "content" / "docs"

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
MOVED_RE = re.compile(r"^#{1,6}([ \t]+.*?) <!-- src-heading: h([1-6]) -->$")
REMOVED_RE = re.compile(r"^<!-- src-heading: (#{1,6} .*) -->$")
TITLE_RE = re.compile(r"^title:\s*(.+?)\s*$")
GLOSS_RE = re.compile(r"（[A-Za-z][A-Za-z ’'-]*）$")  # an English gloss, not （第二紀元）


def restore_headings(text: str) -> str:
    """Return the page with every heading as it was in the source structure."""
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if match := MOVED_RE.match(line):
            lines[index] = "#" * int(match.group(2)) + match.group(1)
        elif match := REMOVED_RE.match(line):
            lines[index] = match.group(1)
    return "\n".join(lines)


def _body_start(lines: Sequence[str]) -> int:
    if lines and lines[0] == "---":
        return lines.index("---", 1) + 1
    return 0


def _page_title(lines: Sequence[str], body: int) -> str:
    for line in lines[:body]:
        if match := TITLE_RE.match(line):
            return match.group(1).strip("\"'")
    return ""


def _headings(lines: Sequence[str], body: int) -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    fence = ""
    for index in range(body, len(lines)):
        if match := FENCE_RE.match(lines[index]):
            marker = match.group(1)
            if not fence:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = ""
            continue
        if not fence and (match := HEADING_RE.match(lines[index])):
            found.append((index, len(match.group(1)), match.group(2)))
    return found


def _repeats_title(name: str, title: str) -> bool:
    """講義 repeats both 講義 and 附錄 D：講義; an English gloss does not make it a new heading."""
    return bool(title) and any(text == title or title.endswith(f"：{text}") for text in (name, GLOSS_RE.sub("", name)))


def target_levels(levels: Sequence[int], top: int = 2) -> list[int]:
    """Levels without gaps, from H2 on. Headings of one section that were equal stay equal.

    A small heading that stands before the first larger one of its section keeps its smaller size, as in the
    book, so it does not look like the equal of what follows: H4, H3 become H3, H2.
    """
    if not levels:
        return []
    largest = min(levels)
    targets: list[int] = []
    below: list[int] = []
    for level in levels:
        if level == largest:
            targets += target_levels(below, top + 1) + [top]
            below = []
        else:
            below.append(level)
    return targets + target_levels(below, top + 1)


def is_level_gap(levels: Sequence[int], at: int, title: int = 1) -> bool:
    """Whether the heading at this position skips a level. A small heading before the first larger one of its
    section does not."""
    above, lowest = levels[at - 1] if at else title, levels[at]
    for later in levels[at + 1 :]:
        if later <= above or later < lowest - 1:
            break
        lowest = min(lowest, later)
    return lowest > above + 1


def normalize_headings(text: str) -> str:
    """Start at H2, never skip a level, drop a first heading that repeats the page title."""
    lines = restore_headings(text).split("\n")
    body = _body_start(lines)
    headings = _headings(lines, body)
    if not headings:
        return "\n".join(lines)

    first, level, name = headings[0]
    title = _page_title(lines, body)
    if _repeats_title(name, title):
        lines[first] = f"<!-- src-heading: {'#' * level} {name} -->"
        headings = headings[1:]
        # A chapter opener and the page after it can print the same title twice in a row.
        while headings and _repeats_title(headings[0][2], title) and not any(
            line.strip() for line in lines[first + 1 : headings[0][0]]
        ):
            first, level, name = headings[0]
            lines[first] = f"<!-- src-heading: {'#' * level} {name} -->"
            headings = headings[1:]
    elif level == 1 and [item[1] for item in headings].count(1) == 1 and any(item[1] == 2 for item in headings):
        # The only H1 introduces the page; its H2 sections stay H2 so the page contents keep their depth.
        lines[first] = f"## {name} <!-- src-heading: h1 -->"
        headings = headings[1:]

    for (index, level, name), target in zip(headings, target_levels([item[1] for item in headings])):
        if target != level:
            lines[index] = f"{'#' * target} {name} <!-- src-heading: h{level} -->"
    return "\n".join(lines)


def _pages(paths: Sequence[str]) -> list[Path]:
    roots = [Path(raw).resolve() for raw in paths] or [DOCS_ROOT]
    pages: list[Path] = []
    for root in roots:
        if not root.exists():
            raise ValueError(f"找不到路徑：{root}")
        if root.is_file() and root.suffix != ".md":
            raise ValueError(f"只處理 .md 頁面，MDX 不能使用 HTML 註解：{root}")
        pages.extend(sorted(root.rglob("*.md")) if root.is_dir() else [root])
    return pages


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="整理標題層級，或還原成原檔的標題結構。")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("normalize", "整理標題"), ("restore", "輸出還原後的副本"), ("check", "列出尚未整理的頁面")):
        command = commands.add_parser(name, help=text)
        command.add_argument("paths", nargs="*", help="頁面或目錄；預設為整個網站內容目錄")
        if name == "restore":
            command.add_argument("--out", required=True, help="副本的輸出目錄，不能是網站內容目錄")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        pages = _pages(args.paths)
    except ValueError as error:
        print(f"✗ {error}", file=sys.stderr)
        return 2

    if args.command == "restore":
        out = Path(args.out).resolve()
        if out.is_relative_to(DOCS_ROOT):
            print("✗ --out 不能放在網站內容目錄裡。", file=sys.stderr)
            return 2
        for page in pages:
            name = page.relative_to(DOCS_ROOT) if page.is_relative_to(DOCS_ROOT) else Path(page.name)
            _write(out / name, restore_headings(_read(page)))
        print(f"✓ 已輸出 {len(pages)} 頁：{out}")
        return 0

    changed = [page for page in pages if normalize_headings(_read(page)) != _read(page)]
    if args.command == "check":
        for page in changed:
            print(page)
        print(f"{'✗' if changed else '✓'} {len(changed)} 頁尚未整理標題")
        return 1 if changed else 0
    for page in changed:
        _write(page, normalize_headings(_read(page)))
    print(f"✓ 已整理 {len(changed)} 頁的標題（共 {len(pages)} 頁）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
