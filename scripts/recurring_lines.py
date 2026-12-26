#!/usr/bin/env python3
"""讓原文中重複出現的句子與標題，在每一頁都用同一種譯法。

用法：
    uv run python scripts/recurring_lines.py [目錄或頁面 …]        列出譯法不一致的句子
    uv run python scripts/recurring_lines.py --write [目錄或頁面 …] 把已完成的頁面改成最常用的譯法

原文來自 data/source/（draft.py writeback 會保留）。只比對標題與 30 個字元以上的整行文字，標題只列出、不改寫；
各頁首次出現的術語原文括註（例如「強韌（Toughness）」）不列入比較，也不會被移動。
分批翻譯時 wave.py 會自動統一當批草稿，並把已有的譯法附在譯者 brief 裡。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import _console  # noqa: F401  (UTF-8 stdout on Windows)
from _source_pages import DOCS_DIR, align, source_text, units
from heading_levels import normalize_headings, restore_headings

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROGRESS = Path("data/translation-progress.json")
MIN_LENGTH = 30
HAN = re.compile(r"[\u3400-\u9fff]")
LINK = re.compile(r"(?<!!)\[([^\[\]]*)\]\([^)]*\)")
GLOSS = re.compile(r"[（〔][A-Za-z][^（）〔〕\u3400-\u9fff]*[）〕]")
GLOSSED = re.compile(r"([\u3400-\u9fff．]+)([」*]*)([（〔][A-Za-z][^（）〔〕\u3400-\u9fff]*[）〕])")


@dataclass(frozen=True)
class Use:
    path: Path
    line: int
    text: str  # translation without glosses and links
    done: bool
    heading: bool = False


def _spaced(left: str, right: str) -> str:
    """Join two parts after the gloss between them is gone; Chinese keeps a space before Latin text and digits."""
    gap = HAN.search(left[-1:]) and re.match(r"[A-Za-z0-9\[+−-]", right)
    return left + (" " if gap else "") + right


def bare(line: str) -> str:
    line = LINK.sub(r"\1", line)
    while match := GLOSS.search(line):
        line = _spaced(line[: match.start()], line[match.end() :])
    return line.strip()


def with_glosses(plain: str, old: str) -> str:
    """Put the glosses of the old line back after the same Chinese term, where it still occurs."""
    for run, closers, gloss in GLOSSED.findall(old):
        for size in range(min(len(run), 12), 1, -1):
            term = run[-size:] + closers
            if term in plain:
                left, right = plain.split(term, 1)
                plain = left + term + gloss + re.sub(r"^ (?=[A-Za-z0-9\[+−-])", "", right)
                break
    return plain


def _recurring(line: str, kind: str) -> bool:
    return kind != "aside" and bool(re.search(r"[A-Za-z]{3}|[\u3041-\u30ff]{2}", line)) and (kind.startswith("heading") or len(line) >= MIN_LENGTH)


def source_lines(text: str) -> list[tuple[int, str]]:
    """Index among units() and text of every line worth comparing."""
    lines = text.split("\n")
    return [(i, lines[u.line].strip()) for i, u in enumerate(units(text)) if u.end < 0 and _recurring(lines[u.line].strip(), u.kind)]


def collect(root: Path, pages: Iterable[tuple[str, Path, bool]]) -> dict[str, list[Use]]:
    """Translations of every recurring source line; pages are (page, translated file, finished)."""
    found: dict[str, list[Use]] = defaultdict(list)
    for page, path, done in pages:
        source = source_text(root, page)
        if source is None or not path.is_file():
            continue
        text = restore_headings(path.read_text(encoding="utf-8"))
        lines, ours, theirs = text.split("\n"), units(source), units(text)
        pairs = align(ours, theirs)
        for index, line in source_lines(source):
            target, certain = pairs.get(index, (0, False))
            if not certain or theirs[target].end >= 0 or theirs[target].kind != ours[index].kind:
                continue
            if HAN.search(translated := lines[theirs[target].line]):
                found[line].append(Use(path, theirs[target].line, bare(translated), done, ours[index].kind.startswith("heading")))
    return found


def best(uses: Sequence[Use]) -> str:
    """The most used translation; finished pages outvote drafts."""
    return Counter(use.text for use in ([u for u in uses if u.done] or uses)).most_common(1)[0][0]


def finished(root: Path) -> list[tuple[str, Path, bool]]:
    path = root / PROGRESS
    if not path.is_file():
        return []
    chapters = json.loads(path.read_text(encoding="utf-8"))["chapters"]
    return [(c["file"], root / c["file"], True) for c in chapters if c.get("status") == "completed" and c["file"].startswith(DOCS_DIR)]


def known_lines(root: Path, page: str) -> dict[str, str]:
    """Lines of an untranslated page that finished pages already translate."""
    source = source_text(root, page)
    if source is None:
        return {}
    wanted = {line for _, line in source_lines(source)}
    uses = collect(root, [entry for entry in finished(root) if entry[0] != page]) if wanted else {}
    return {line: best(uses[line]) for line in wanted & uses.keys()}


def unify(root: Path, pages: Iterable[tuple[str, Path, bool]], change: Iterable[Path], write: bool) -> list[str]:
    """Rewrite the lines that differ in the files of `change`; returns what differs.

    Headings are only listed. One English heading often needs two names, 「行動」 for the rules and 「行動表」 for the table.
    """
    changeable, remarks = set(change), []
    edits: dict[Path, dict[int, str]] = defaultdict(dict)
    for line, uses in collect(root, pages).items():
        if len({use.text for use in uses}) < 2:
            continue
        chosen = best(uses)
        others = [use for use in uses if use.text != chosen and use.path in changeable]
        if others:
            remarks.append(f"{line[:120]}\n  = {chosen}")
        for use in others:
            remarks.append(f"  {use.path.relative_to(root).as_posix().split('content/docs/')[-1]}:{use.line + 1}　{use.text}")
            if use.heading:
                remarks[-1] += "（標題只列出不改：譯者可能刻意區分，請自行判斷）"
            elif LINK.search(restore_headings(use.path.read_text(encoding="utf-8")).split("\n")[use.line]):
                remarks[-1] += "（這行有連結，請手動修改）"
            else:
                edits[use.path][use.line] = chosen
    for path, changed in edits.items() if write else ():
        lines = restore_headings(path.read_text(encoding="utf-8")).split("\n")
        for index, chosen in changed.items():
            old = lines[index]
            lines[index] = old[: len(old) - len(old.lstrip())] + with_glosses(chosen, old)
        text = "\n".join(lines)
        # Finished pages may carry fitted heading levels, which restore_headings() undid.
        path.write_text(normalize_headings(text) if "<!-- src-heading:" in path.read_text(encoding="utf-8") else text, encoding="utf-8")
    return remarks


def main(argv: Sequence[str] | None = None, root: Path = PROJECT_ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="*", type=Path, help="只改這些頁面或目錄（比對仍涵蓋全部已完成的頁面）")
    parser.add_argument("--write", action="store_true", help="寫入統一後的譯法")
    args = parser.parse_args(argv)
    pages = finished(root)
    scopes = [(path if path.is_absolute() else root / path).resolve() for path in args.paths]
    change = [path for _, path, _ in pages if not scopes or any(path.resolve().is_relative_to(scope) for scope in scopes)]
    remarks = unify(root, pages, change, args.write)
    print("\n".join(remarks))
    print(f"{sum(not r.startswith('  ') for r in remarks)} 句譯法不一致{'，已統一' if args.write and remarks else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
