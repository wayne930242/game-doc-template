"""Shared access to the source text of a translated page and to the lines both versions have in common.

`draft.py writeback` puts the translation where the source text was. The source is copied to
`data/source/` first, so later checks, page marks and fixes can still read both side by side.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from heading_levels import restore_headings

DOCS_DIR = "docs/src/content/docs/"
SOURCE_DIR = "data/source/"

_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
_COMMENT = re.compile(r"<!--.*?-->")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_HAN = re.compile(r"[\u3400-\u9fff]")
_KANA = re.compile(r"[\u3041-\u30ff]")
_LATIN = re.compile(r"[A-Za-z]")


def is_translated(text: str) -> bool:
    """Whether a page holds Chinese text and no longer the (Latin-script or Japanese) source."""
    body = _IMAGE.sub("", _COMMENT.sub("", _FRONTMATTER.sub("", text)))
    han, kana, latin = (len(pattern.findall(body)) for pattern in (_HAN, _KANA, _LATIN))
    return han > 0 and kana <= 0.2 * (han + kana) and han >= 0.1 * (han + latin)


def source_copy(root: Path, page: str) -> Path:
    """Path of the kept source of a page given as `docs/src/content/docs/…`."""
    return root / SOURCE_DIR / page.removeprefix(DOCS_DIR)


def keep_source(root: Path, page: str) -> Path | None:
    """Copy a page that is about to be overwritten to data/source/. A translated page is not a source."""
    path = root / page
    if not page.startswith(DOCS_DIR) or not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    if is_translated(text):
        return None
    kept = source_copy(root, page)
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(text, encoding="utf-8")
    return kept


def source_text(root: Path, page: str) -> str | None:
    """Source text of a page: the page itself until it is translated, then the kept copy."""
    path, kept = root / page, source_copy(root, page)
    if path.is_file() and not is_translated(text := path.read_text(encoding="utf-8")):
        return text
    return kept.read_text(encoding="utf-8") if kept.is_file() else None


def plain(line: str) -> str:
    """Letters and digits of a line; a heading keeps one #. Same as plain() in docs/build/book-pages.mjs."""
    text = re.sub(r"<!--.*?-->|</?[a-z][^>]*>", "", line, flags=re.I)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    return ("#" if re.match(r"#{1,6} ", line) else "") + "".join(c for c in text if c.isalnum())


@dataclass(frozen=True)
class Unit:
    """One block of text: a heading, paragraph, list item, table row, quote or aside title."""

    line: int  # index in the whole file
    kind: str
    text: str
    end: int = -1  # last line, when wrapped text continues below


def unit_key(unit: Unit) -> str:
    """What a unit is recognised by, whatever its heading level, list marker or quote sign."""
    return ("#" if unit.kind.startswith("heading") else "") + plain(re.sub(r"^\s*(?:#+ |> ?)", "", unit.text))


def beginnings(text: str, count: int = 3, length: int = 40) -> list[str]:
    """How a stretch of source text starts: the keys of its first units."""
    return [key[:length] for key in map(unit_key, units(text)) if key][:count]


_BLOCK_START = re.compile(r"\s*(?:(?P<heading>#{1,6}) |(?P<item>[-*+]|\d+[.)])\s|(?P<row>\|)|(?P<aside>:::)|(?P<quote>>)|(?P<fence>```|~~~))")


def units(text: str) -> list[Unit]:
    """Blocks of a page in order. Blank lines, comments, pictures and lone HTML tags are left out,
    because a finished page has more of them than its source."""
    lines = restore_headings(text).split("\n")
    body = lines.index("---", 1) + 1 if lines and lines[0] == "---" and "---" in lines[1:] else 0
    found: list[Unit] = []
    open_paragraph = False
    for index in range(body, len(lines)):
        line = _IMAGE.sub("", _COMMENT.sub("", lines[index]))
        bare = re.sub(r"</?[A-Za-z][^>]*>", "", line).strip()
        if not bare or re.fullmatch(r"[|\s:-]+", bare) or bare == ":::":
            open_paragraph = False
            continue
        match = _BLOCK_START.match(line)
        if match:
            kind = match.lastgroup or ""
            found.append(Unit(index, kind + (match["heading"] or ""), bare))
            open_paragraph = kind in ("item", "quote")
        elif open_paragraph:
            last = found.pop()
            found.append(Unit(last.line, last.kind, f"{last.text} {bare}", index))
        else:
            found.append(Unit(index, "text", bare))
            open_paragraph = True
    return found


def align(source: list[Unit], translated: list[Unit]) -> dict[int, tuple[int, bool]]:
    """Map each source unit to its translation: {source index: (translated index, certain)}."""
    matcher = SequenceMatcher(a=[u.kind for u in source], b=[u.kind for u in translated], autojunk=False)
    even = len(source) == len(translated)
    pairs: dict[int, tuple[int, bool]] = {}
    if even and sum(a.kind == b.kind for a, b in zip(source, translated)) >= 0.9 * len(source):
        return {i: (i, True) for i in range(len(source))}
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        same = tag == "equal" or a2 - a1 == b2 - b1
        for i in range(a1, a2):
            j = b1 + (i - a1 if same else min(i - a1, max(b2 - b1 - 1, 0)))
            if j < len(translated):
                pairs[i] = (j, same)
    return pairs
