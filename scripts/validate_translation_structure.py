#!/usr/bin/env python3
"""Compare protected Markdown/MDX block structure between source and translation."""

from __future__ import annotations

import _console  # noqa: F401  (UTF-8 stdout on Windows)
import argparse
from bisect import bisect_right
from dataclasses import dataclass
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from typing import Any, Sequence

from _markdown_utils import MARKDOWN_IMAGE_RE, extract_markdown_image_targets


HEADING_RE = re.compile(r"^(#{1,6})[ \t]+\S")
LIST_ITEM_RE = re.compile(r"^(?P<indent>[ \t]*)(?P<marker>[-+*]|\d+[.)])[ \t]+")
FENCE_RE = re.compile(r"^[ \t]*(?P<fence>`{3,}|~{3,})[ \t]*(?P<info>.*)$")
ADMONITION_OPEN_RE = re.compile(
    r"^[ \t]*:::[ \t]*(?P<name>[A-Za-z][\w-]*)(?:\[[^\]]*\])?(?:\{.*\})?[ \t]*$"
)
ADMONITION_CLOSE_RE = re.compile(r"^[ \t]*:::[ \t]*$")
FRONTMATTER_KEY_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<list>-[ \t]+)?(?P<key>[A-Za-z0-9_.-]+)[ \t]*:(?P<value>.*)$"
)
FRONTMATTER_SEQUENCE_RE = re.compile(r"^(?P<indent>[ \t]*)-[ \t]+")
IMPORT_RE = re.compile(r"^[ \t]*import\b")
JSX_TAG_RE = re.compile(
    r"<(?P<closing>/)?(?P<name>[A-Za-z][A-Za-z0-9_.:-]*)(?P<attrs>[^<>]*?)(?P<self>/)?>"
)
JSX_PROP_RE = re.compile(r"(?:^|\s)([A-Za-z_:][A-Za-z0-9_.:-]*)(?=\s*=|\s|$)")
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
TABLE_SEPARATOR_CELL_RE = re.compile(r"^:?-{3,}:?$")


@dataclass(frozen=True)
class StructureToken:
    """One protected structural block in source order."""

    kind: str
    detail: tuple[tuple[str, Any], ...]
    line: int

    @classmethod
    def create(cls, kind: str, line: int, **detail: Any) -> StructureToken:
        return cls(kind=kind, detail=tuple(sorted(detail.items())), line=line)

    def signature(self) -> str:
        return json.dumps(
            {"kind": self.kind, "detail": dict(self.detail)},
            ensure_ascii=False,
            sort_keys=True,
        )

    def to_json(self, path: Path) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "detail": dict(self.detail),
            "line": self.line,
            "location": f"{path.name}:{self.line}",
        }

    def describe(self) -> str:
        detail = dict(self.detail)
        if self.kind == "heading":
            return f"heading(level={detail['level']})"
        if self.kind == "list_item":
            return f"list_item(type={detail['type']}, depth={detail['depth']})"
        if self.kind == "table":
            return f"table(rows={detail['rows']}, columns={detail['columns']})"
        if self.kind == "fence":
            language = detail.get("info") or "plain"
            return f"fence(language={language}, closed={detail['closed']})"
        if self.kind == "frontmatter":
            return "frontmatter(keys/shape)"
        if self.kind == "paragraphs":
            return f"{detail['count']} paragraph(s)"
        if detail:
            rendered = ", ".join(f"{key}={value}" for key, value in self.detail)
            return f"{self.kind}({rendered})"
        return self.kind


def _indent_columns(indent: str) -> int:
    return len(indent.expandtabs(4))


def _value_shape(value: str) -> str:
    value = value.strip()
    if not value:
        return "container"
    if value.startswith("["):
        return "inline_sequence"
    if value.startswith("{"):
        return "inline_mapping"
    if value[0] in "|>":
        return "block_scalar"
    return "scalar"


def _frontmatter_shape(lines: Sequence[str]) -> tuple[list[list[Any]], int]:
    """Return normalized YAML-like shape and the first body-line index."""
    if not lines or lines[0].lstrip("\ufeff") != "---":
        return [], 0

    closing_index = next(
        (index for index in range(1, len(lines)) if lines[index].strip() == "---"),
        None,
    )
    if closing_index is None:
        return [["unclosed"]], len(lines)

    raw_items: list[tuple[str, int, str, str]] = []
    for line in lines[1:closing_index]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key_match = FRONTMATTER_KEY_RE.match(line)
        if key_match:
            raw_items.append(
                (
                    "list_key" if key_match.group("list") else "key",
                    _indent_columns(key_match.group("indent")),
                    key_match.group("key"),
                    _value_shape(key_match.group("value")),
                )
            )
            continue
        sequence_match = FRONTMATTER_SEQUENCE_RE.match(line)
        if sequence_match:
            raw_items.append(
                (
                    "sequence_item",
                    _indent_columns(sequence_match.group("indent")),
                    "",
                    "scalar",
                )
            )

    indent_levels = {
        indent: depth for depth, indent in enumerate(sorted({item[1] for item in raw_items}))
    }
    shape = [
        [kind, indent_levels[indent], key, value_shape]
        for kind, indent, key, value_shape in raw_items
    ]
    if not shape:
        shape = [["empty"]]
    return shape, closing_index + 1


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]

    cells: list[str] = []
    current: list[str] = []
    escaped = False
    code_delimiter: str | None = None
    for char in stripped:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if char == "\\":
            current.append(char)
            escaped = True
            continue
        if char == "`":
            code_delimiter = None if code_delimiter else "`"
            current.append(char)
            continue
        if char == "|" and code_delimiter is None:
            cells.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    cells.append("".join(current).strip())
    return cells


def _is_table_start(lines: Sequence[str], index: int) -> bool:
    if index + 1 >= len(lines) or "|" not in lines[index]:
        return False
    separator_cells = _split_table_row(lines[index + 1])
    return bool(separator_cells) and all(
        TABLE_SEPARATOR_CELL_RE.fullmatch(cell) for cell in separator_cells
    )


def _is_blank_placeholder_table(column_counts: Sequence[list[str]]) -> bool:
    """True for a header+separator-only, single empty-cell table (e.g. `| |` / `|---|`).

    PDF card-border boxes with no legible text extract as this exact shape; it
    carries zero content on either side of a translation, so requiring it to
    match structurally between source and draft only produces noise that can
    also confuse `SequenceMatcher` into pairing a real heading with one of these
    interchangeable blanks. A genuine table always has at least one data row
    after the header/separator, or more than one column.
    """
    return (
        len(column_counts) == 2
        and all(len(cells) == 1 for cells in column_counts)
        and not column_counts[0][0]
    )


def _image_tokens(line: str, line_number: int) -> list[StructureToken]:
    tokens: list[StructureToken] = []
    for match in MARKDOWN_IMAGE_RE.finditer(line):
        targets = extract_markdown_image_targets(match.group(0))
        if targets:
            tokens.append(
                StructureToken.create("image", line_number, target=targets[0])
            )
    return tokens


def _normalized_import(lines: Sequence[str], index: int) -> tuple[str, int]:
    parts = [lines[index].strip()]
    end_index = index
    while end_index + 1 < len(lines):
        combined = " ".join(parts)
        side_effect_import = re.fullmatch(
            r"import\s+['\"][^'\"]+['\"]\s*;?", combined
        )
        if (
            ";" in combined
            or side_effect_import
            or re.search(r"\bfrom\s+['\"][^'\"]+['\"]\s*$", combined)
        ):
            break
        end_index += 1
        parts.append(lines[end_index].strip())
    normalized = " ".join(" ".join(parts).split())
    normalized = re.sub(r"\s*([{},])\s*", r"\1", normalized)
    normalized = normalized.replace(",}", "}")
    return normalized, end_index


def _contains_unquoted_tag_end(text: str) -> bool:
    quote: str | None = None
    escaped = False
    for char in text:
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if quote:
            if char == quote:
                quote = None
            continue
        if char in "'\"":
            quote = char
        elif char == ">":
            return True
    return False


def _collect_mdx_tag(lines: Sequence[str], index: int) -> tuple[str, int]:
    """Collect a block-level MDX opening tag that may span several lines."""
    first = lines[index].lstrip()
    if not first.startswith("<") or first.startswith("<!--"):
        return lines[index], index

    parts = [lines[index].strip()]
    end_index = index
    while not _contains_unquoted_tag_end(" ".join(parts)) and end_index + 1 < len(lines):
        end_index += 1
        parts.append(lines[end_index].strip())
    return " ".join(parts), end_index


def _mdx_tokens(line: str, line_number: int) -> list[StructureToken]:
    tokens: list[StructureToken] = []
    for match in JSX_TAG_RE.finditer(line):
        name = match.group("name")
        if name.lower() in {"http", "https", "mailto"}:
            continue
        if match.group("closing"):
            tokens.append(StructureToken.create("mdx_close", line_number, name=name))
            continue
        prop_names = sorted(set(JSX_PROP_RE.findall(match.group("attrs"))))
        kind = "mdx_self" if match.group("self") else "mdx_open"
        tokens.append(
            StructureToken.create(kind, line_number, name=name, props=prop_names)
        )
    return tokens


def extract_structure(text: str) -> list[StructureToken]:
    """Extract protected Markdown/MDX block shape while ignoring prose."""
    lines = text.splitlines()
    tokens: list[StructureToken] = []
    frontmatter_shape, index = _frontmatter_shape(lines)
    if frontmatter_shape:
        tokens.append(
            StructureToken.create(
                "frontmatter",
                1,
                shape=frontmatter_shape,
            )
        )

    list_indents: list[int] = []
    while index < len(lines):
        line = lines[index]
        line_number = index + 1

        fence_match = FENCE_RE.match(line)
        if fence_match:
            fence = fence_match.group("fence")
            closing_index = index + 1
            while closing_index < len(lines):
                candidate = lines[closing_index].strip()
                closing_pattern = rf"{re.escape(fence[0])}{{{len(fence)},}}"
                if re.fullmatch(closing_pattern, candidate):
                    break
                closing_index += 1
            closed = closing_index < len(lines)
            tokens.append(
                StructureToken.create(
                    "fence",
                    line_number,
                    marker=fence[0],
                    info=" ".join(fence_match.group("info").split()),
                    closed=closed,
                )
            )
            index = closing_index + 1 if closed else len(lines)
            list_indents = []
            continue

        if ADMONITION_CLOSE_RE.match(line):
            tokens.append(StructureToken.create("admonition_close", line_number))
            index += 1
            list_indents = []
            continue

        admonition_match = ADMONITION_OPEN_RE.match(line)
        if admonition_match:
            tokens.append(
                StructureToken.create(
                    "admonition_open",
                    line_number,
                    type=admonition_match.group("name"),
                )
            )
            index += 1
            list_indents = []
            continue

        if IMPORT_RE.match(line):
            statement, end_index = _normalized_import(lines, index)
            tokens.append(
                StructureToken.create("import", line_number, statement=statement)
            )
            index = end_index + 1
            list_indents = []
            continue

        mdx_text, mdx_end_index = _collect_mdx_tag(lines, index)
        mdx_tokens = _mdx_tokens(mdx_text, line_number)
        if mdx_tokens:
            tokens.extend(_image_tokens(mdx_text, line_number))
            tokens.extend(mdx_tokens)
            index = mdx_end_index + 1
            list_indents = []
            continue

        heading_match = HEADING_RE.match(line)
        if heading_match:
            tokens.append(
                StructureToken.create(
                    "heading", line_number, level=len(heading_match.group(1))
                )
            )
            index += 1
            list_indents = []
            continue

        if _is_table_start(lines, index):
            table_lines = [line]
            end_index = index + 1
            while end_index < len(lines) and "|" in lines[end_index]:
                table_lines.append(lines[end_index])
                end_index += 1
            column_counts = [_split_table_row(row) for row in table_lines]
            if not _is_blank_placeholder_table(column_counts):
                tokens.append(
                    StructureToken.create(
                        "table",
                        line_number,
                        rows=len(table_lines),
                        columns=[len(cells) for cells in column_counts],
                    )
                )
            for offset, table_line in enumerate(table_lines):
                tokens.extend(_image_tokens(table_line, line_number + offset))
            index = end_index
            list_indents = []
            continue

        list_match = LIST_ITEM_RE.match(line)
        if list_match:
            indent = _indent_columns(list_match.group("indent"))
            while list_indents and indent < list_indents[-1]:
                list_indents.pop()
            if not list_indents or indent > list_indents[-1]:
                list_indents.append(indent)
            marker = list_match.group("marker")
            tokens.append(
                StructureToken.create(
                    "list_item",
                    line_number,
                    type="unordered" if marker in "-+*" else "ordered",
                    depth=len(list_indents) - 1,
                )
            )
            tokens.extend(_image_tokens(line, line_number))
            tokens.extend(_mdx_tokens(line, line_number))
            index += 1
            continue

        tokens.extend(_image_tokens(line, line_number))
        tokens.extend(_mdx_tokens(line, line_number))
        if line.strip() and not line[:1].isspace():
            list_indents = []
        index += 1

    return tokens


def _finding(
    expected: StructureToken | None,
    actual: StructureToken | None,
    source_path: Path,
    draft_path: Path,
) -> dict[str, Any]:
    if expected and actual:
        message = (
            f"expected {expected.describe()} at {source_path.name}:{expected.line}; "
            f"found {actual.describe()} at {draft_path.name}:{actual.line}"
        )
    elif expected:
        message = (
            f"missing {expected.describe()} from {source_path.name}:{expected.line} "
            "in draft"
        )
    else:
        assert actual is not None
        message = (
            f"unexpected {actual.describe()} at {draft_path.name}:{actual.line} "
            "in draft"
        )
    return {
        "message": message,
        "expected": expected.to_json(source_path) if expected else None,
        "actual": actual.to_json(draft_path) if actual else None,
    }


def _anchor_key(token: StructureToken, *, heading_level_sensitive: bool) -> str:
    """回傳供錨點比對用的簽章；`heading_level_sensitive=False` 時，標題只比對種類、
    忽略層級，讓譯者既有、層級與來源不同的標題仍可當作錨點（見 `align_equal_tokens`）。"""
    if not heading_level_sensitive and token.kind == "heading":
        return json.dumps({"kind": "heading"}, ensure_ascii=False, sort_keys=True)
    return token.signature()


def align_equal_tokens(
    source_tokens: Sequence[StructureToken],
    draft_tokens: Sequence[StructureToken],
    *,
    heading_level_sensitive: bool = True,
) -> list[tuple[StructureToken, StructureToken]]:
    """Return source/draft token pairs the structure matcher treats as equal (same shape, same order).

    Reused by tooling that needs to locate a specific source structural position inside an
    already-translated draft, without re-implementing the shape-based sequence alignment.

    `heading_level_sensitive=False` treats any pair of headings (regardless of level) as an
    anchor. Callers that only need a reliable position (not a validity check) — the paragraph-
    continuation and symbol-glyph sync tools — should pass this, because a translator's own,
    already-committed heading may use a different level than the source's raw extraction level
    without that being wrong; requiring an exact level match there just shatters anchor coverage
    into large gaps. The structure gate itself (`compare_structure`) never calls this function and
    is unaffected: it still flags every heading-level difference.
    """
    matcher = SequenceMatcher(
        a=[_anchor_key(token, heading_level_sensitive=heading_level_sensitive) for token in source_tokens],
        b=[_anchor_key(token, heading_level_sensitive=heading_level_sensitive) for token in draft_tokens],
        autojunk=False,
    )
    pairs: list[tuple[StructureToken, StructureToken]] = []
    for opcode, source_start, source_end, draft_start, draft_end in matcher.get_opcodes():
        if opcode != "equal":
            continue
        pairs.extend(zip(source_tokens[source_start:source_end], draft_tokens[draft_start:draft_end]))
    return pairs


def build_alignment_windows(
    source_tokens: Sequence[StructureToken],
    draft_tokens: Sequence[StructureToken],
    *,
    heading_level_sensitive: bool = True,
) -> list[tuple[int, int | None, int, int | None]]:
    """回傳依序排列的結構錨點區間，每項為 (來源下界, 來源上界, 譯文下界, 譯文上界)。

    下界為含首行的下一行（1-based），上界為不含的下一個錨點所在行；最後一區間上界為
    `None`，代表延伸到檔尾。錨點取自 `align_equal_tokens` 判定為形狀相同的結構標記
    （標題、清單、表格等），一般段落文字不在其中。`heading_level_sensitive` 轉呼叫
    `align_equal_tokens`，見其說明。

    供需要在來源與已翻譯譯文之間，依結構錨點定位對應行號範圍的工具共用（例如合併已
    誤斷的段落續句、轉換裝飾符號字元），避免各自重複實作同一套錨點區間邏輯。
    """
    aligned = align_equal_tokens(
        source_tokens, draft_tokens, heading_level_sensitive=heading_level_sensitive
    )
    anchors: list[tuple[int, int]] = [(0, 0)] + [
        (source_token.line, draft_token.line) for source_token, draft_token in aligned
    ]
    windows: list[tuple[int, int | None, int, int | None]] = []
    for index, (source_lo, draft_lo) in enumerate(anchors):
        if index + 1 < len(anchors):
            source_hi, draft_hi = anchors[index + 1]
        else:
            source_hi, draft_hi = None, None
        windows.append((source_lo + 1, source_hi, draft_lo + 1, draft_hi))
    return windows


def find_alignment_window(
    windows: Sequence[tuple[int, int | None, int, int | None]], source_line: int
) -> tuple[int, int | None, int, int | None] | None:
    """回傳 `source_line`（1-based）所在的結構錨點區間，見 `build_alignment_windows`。"""
    for source_lo, source_hi, draft_lo, draft_hi in windows:
        if source_line >= source_lo and (source_hi is None or source_line < source_hi):
            return source_lo, source_hi, draft_lo, draft_hi
    return None


def realign_heading_levels(
    source_tokens: Sequence[StructureToken],
    draft_tokens: Sequence[StructureToken],
    draft_text: str,
) -> tuple[str, int]:
    """把譯文中的標題層級改成與來源一致（只改 `#` 數量，不動標題文字），讓標題層級一律
    以來源為準，不論這個標題是裝飾符號轉換產生，還是譯者原本就有的一般標題——兩者用
    同一條規則決定層級，避免各自獨立推算而分歧。回傳更新後的譯文與改動筆數。

    標題本身不能拿來當錨點：同一份文件裡常有多個標題共用同樣的種類特徵（例如同一物種
    的多張卡片標題重複出現），若把「任意標題」都視為可互相配對的錨點，一旦譯文缺少某個
    標題，`SequenceMatcher` 可能把來源的某個標題誤配到譯文中位置錯誤、但層級剛好不同
    的另一個標題，把原本正確的層級改錯。因此改用非標題結構標記（圖片、清單、表格，兩側
    須完全同形）先切出可信區間，再只在每個區間內、雙方標題數量剛好相同時，依序配對；
    數量不同（例如譯文遺漏或多出標題）就不動，留給人工確認，不用猜的。

    供 `convert_translated_symbol_glyphs.py` 在完成裝飾符號標題轉換之後，對整份文件套用
    同一套「層級以來源為準」規則。
    """
    non_heading_source = [token for token in source_tokens if token.kind != "heading"]
    non_heading_draft = [token for token in draft_tokens if token.kind != "heading"]
    windows = build_alignment_windows(non_heading_source, non_heading_draft)

    lines = draft_text.split("\n")
    count = 0
    for source_lo, source_hi, draft_lo, draft_hi in windows:
        source_headings = [
            token
            for token in source_tokens
            if token.kind == "heading"
            and token.line >= source_lo
            and (source_hi is None or token.line < source_hi)
        ]
        draft_headings = [
            token
            for token in draft_tokens
            if token.kind == "heading"
            and token.line >= draft_lo
            and (draft_hi is None or token.line < draft_hi)
        ]
        if len(source_headings) != len(draft_headings):
            continue
        for source_token, draft_token in zip(source_headings, draft_headings):
            source_level = dict(source_token.detail)["level"]
            draft_level = dict(draft_token.detail)["level"]
            if source_level == draft_level:
                continue
            line_index = draft_token.line - 1
            stripped = lines[line_index].lstrip("#")
            lines[line_index] = "#" * source_level + stripped
            count += 1
    return "\n".join(lines), count


def compare_structure(
    source_text: str,
    draft_text: str,
    source_path: Path = Path("source.md"),
    draft_path: Path = Path("draft.md"),
) -> list[dict[str, Any]]:
    """Return structured findings for every protected-shape difference."""
    source_tokens = extract_structure(source_text)
    draft_tokens = extract_structure(draft_text)
    matcher = SequenceMatcher(
        a=[token.signature() for token in source_tokens],
        b=[token.signature() for token in draft_tokens],
        autojunk=False,
    )
    findings: list[dict[str, Any]] = []
    for opcode, source_start, source_end, draft_start, draft_end in matcher.get_opcodes():
        if opcode == "equal":
            continue
        expected = source_tokens[source_start:source_end]
        actual = draft_tokens[draft_start:draft_end]
        paired_count = min(len(expected), len(actual))
        for offset in range(paired_count):
            findings.append(
                _finding(expected[offset], actual[offset], source_path, draft_path)
            )
        for token in expected[paired_count:]:
            findings.append(_finding(token, None, source_path, draft_path))
        for token in actual[paired_count:]:
            findings.append(_finding(None, token, source_path, draft_path))
    return findings


def _paragraph_lines(text: str, tokens: Sequence[StructureToken]) -> list[int]:
    """Return the first line of each prose paragraph; comments and text inside other blocks do not count."""
    lines = COMMENT_RE.sub(lambda match: "\n" * match.group(0).count("\n"), text).splitlines()
    kinds: dict[int, str] = {}
    for token in tokens:
        kinds.setdefault(token.line, token.kind)
    _, index = _frontmatter_shape(lines)
    found: list[int] = []
    open_block = False
    while index < len(lines):
        line, kind = lines[index].strip(), kinds.get(index + 1)
        if kind == "fence":
            marker = FENCE_RE.match(lines[index]).group("fence")
            index += 1
            while index < len(lines) and not re.fullmatch(rf"{re.escape(marker[0])}{{{len(marker)},}}", lines[index].strip()):
                index += 1
            open_block = False
        elif kind in {"list_item", "table"} or line.startswith("|"):
            open_block = True  # wrapped text right below belongs to the item or table
        elif not line.strip("> ") or kind in {"heading", "admonition_open", "admonition_close"}:
            open_block = False
        elif kind == "import":
            _, index = _normalized_import(lines, index)
            open_block = False
        elif line.startswith("<") and not JSX_TAG_RE.sub("", (tag := _collect_mdx_tag(lines, index))[0]).strip():
            index = tag[1]  # a component; a sentence that opens with <b> is prose
            open_block = False
        elif re.fullmatch(r"(?:[-*_]\s*){3,}", line):
            open_block = False
        elif not open_block:
            found.append(index + 1)
            open_block = True
        index += 1
    return found


def compare_paragraphs(
    source_text: str,
    draft_text: str,
    source_path: Path = Path("source.md"),
    draft_path: Path = Path("draft.md"),
) -> list[dict[str, Any]]:
    """Compare the number of paragraphs between each two structural blocks.

    Only meaningful once `compare_structure` finds no difference, because the blocks are the anchors.
    A draft that dropped or merged a paragraph has the same blocks and passes that comparison.
    """
    source_tokens, draft_tokens = extract_structure(source_text), extract_structure(draft_text)

    def grouped(text: str, tokens: Sequence[StructureToken]) -> dict[int, list[int]]:
        starts = [token.line for token in tokens]
        groups: dict[int, list[int]] = {}
        for line in _paragraph_lines(text, tokens):
            groups.setdefault(bisect_right(starts, line), []).append(line)
        return groups

    source_groups, draft_groups = grouped(source_text, source_tokens), grouped(draft_text, draft_tokens)

    def token_for(groups: dict[int, list[int]], tokens: Sequence[StructureToken], at: int) -> StructureToken:
        lines = groups.get(at, [])
        line = lines[0] if lines else tokens[at - 1].line if at else 1
        return StructureToken.create("paragraphs", line, count=len(lines))

    return [
        _finding(
            token_for(source_groups, source_tokens, at),
            token_for(draft_groups, draft_tokens, at),
            source_path,
            draft_path,
        )
        for at in range(len(source_tokens) + 1)
        if len(source_groups.get(at, [])) != len(draft_groups.get(at, []))
    ]


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare protected Markdown block shape between source and draft."
    )
    parser.add_argument("source", type=Path, help="Source Markdown/MDX path")
    parser.add_argument("draft", type=Path, help="Translated draft Markdown/MDX path")
    parser.add_argument("--json", action="store_true", help="Print structured JSON")
    return parser.parse_args(argv)


def _print_error(args: argparse.Namespace, code: str, message: str) -> None:
    if args.json:
        print(
            json.dumps(
                {
                    "valid": False,
                    "source": str(args.source),
                    "draft": str(args.draft),
                    "error": {"code": code, "message": message},
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"❌ {message}")


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    for path in (args.source, args.draft):
        if not path.is_file():
            _print_error(args, "file_not_found", f"Markdown file not found: {path}")
            return 2

    try:
        source_text = args.source.read_text(encoding="utf-8")
        draft_text = args.draft.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        _print_error(args, "invalid_utf8", f"Markdown must be UTF-8: {error}")
        return 2

    texts, names = (source_text, draft_text), {"source_path": args.source, "draft_path": args.draft}
    findings = compare_structure(*texts, **names) or compare_paragraphs(*texts, **names)
    payload = {
        "valid": not findings,
        "source": str(args.source),
        "draft": str(args.draft),
        "finding_count": len(findings),
        "findings": findings,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif findings:
        print(f"❌ Markdown structure mismatch ({len(findings)} finding(s)):")
        for finding in findings:
            print(f"- {finding['message']}")
    else:
        print(f"✓ Markdown structure matches: {args.source} → {args.draft}")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
