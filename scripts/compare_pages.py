#!/usr/bin/env python3
"""譯完以後逐頁比對譯文與原文的版面：標題、段落方塊、表格、清單與數字。

用法：
    uv run python scripts/compare_pages.py [--json] [頁面或目錄 …]

原文來自 data/source/（draft.py writeback 會保留），所以寫回以後才改動的頁面也檢查得到。列出的項目不一定是錯，
但每一項都要對照原書看過：
- 標題、表格列、清單項目的數量，以及表格的欄數；
- 對應的段落或表格列裡，數字與骰子不一樣（中文數字與英文數字詞視為相同）；
- 原文表格裡的空白儲存格：原書那一格可能是圖示，提取文字時會默默消失。
有項目時 exit 1。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import _console  # noqa: F401  (UTF-8 stdout on Windows)
from _source_pages import DOCS_DIR, Unit, align, is_translated, source_text, units
from heading_levels import restore_headings

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NUMBER = re.compile(r"(?<![\d.])\d+(?:,\d{3})*(?:\.\d+)?")
NOT_TEXT = re.compile(r"<!--.*?-->|!\[[^\]]*\]\([^)]*\)|(?<=\])\([^)]*\)|<[^>]+>|https?://\S+")
ENGLISH = {
    word: number
    for number, words in enumerate(
        "zero no|a an one once single first|two twice double second pair both|three third|four fourth|five fifth|six sixth|seven seventh|"
        "eight eighth|nine ninth|ten tenth|eleven eleventh|twelve twelfth dozen|thirteen|fourteen|fifteen|sixteen|"
        "seventeen|eighteen|nineteen|twenty".split("|")
    )
    for word in words.split()
}
DIGITS = "零一二三四五六七八九"
NAMES = {"heading": "標題", "item": "清單項目", "row": "表格列"}


def chinese(number: int) -> set[str]:
    """How a number under 100, or a round one like 300 or 10,000, can be written in Chinese."""
    if number < 10:
        return {DIGITS[number], *(["兩", "雙"] if number == 2 else [])}
    if number < 100:
        tens, ones = divmod(number, 10)
        return {("" if tens == 1 else DIGITS[tens]) + "十" + (DIGITS[ones] if ones else "")}
    for unit, name in ((10000, "萬"), (1000, "千"), (100, "百")):
        if number % unit == 0 and number // unit < 100:
            return {many + name for many in chinese(number // unit)}
    return set()


def numbers(text: str) -> Counter[str]:
    return Counter(number.replace(",", "") for number in NUMBER.findall(NOT_TEXT.sub(" ", text)))


def number_difference(source: str, translated: str) -> tuple[Counter[str], Counter[str]]:
    """Numbers that only the source has and those that only the translation has."""
    ours, theirs = numbers(source), numbers(translated)
    lost, added = ours - theirs, theirs - ours
    for number in list(lost):
        if number.isdigit() and any(word in translated for word in chinese(int(number))):
            del lost[number]
    words = {ENGLISH[word] for word in re.findall(r"[a-z]+", source.lower()) if word in ENGLISH}
    for number in list(added):
        if number.isdigit() and int(number) in words:
            del added[number]
    return lost, added


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", row.strip().strip("|"))]


def _kinds(found: Sequence[Unit]) -> Counter[str]:
    return Counter(re.sub(r"\d", "", unit.kind) for unit in found)


def blank_cells(text: str) -> list[int]:
    """First line of every table that has a blank cell in its body; the first column may group its rows."""
    lines, found, start = text.split("\n"), [], -1
    for number, line in enumerate([*lines, ""]):
        if line.lstrip().startswith("|"):
            start = number if start < 0 else start
            continue
        if start >= 0:
            body = [_cells(row) for row in lines[start + 2 : number]]
            # A form to fill in is blank all over; an icon leaves single gaps.
            gaps = [cell == "" for row in body for cell in row[1:]]
            if any(gaps) and sum(gaps) <= len(gaps) / 2:
                found.append(start + 1)
        start = -1
    return found


def compare(source: str, page: str) -> list[dict[str, object]]:
    """What to check on one page. Lines count from 1 in the translated page."""
    page = restore_headings(page)
    ours, theirs = units(source), units(page)
    findings: list[dict[str, object]] = []

    def add(kind: str, line: int, message: str) -> None:
        findings.append({"kind": kind, "line": line, "message": message})

    before, after = _kinds(ours), _kinds(theirs)
    for kind, name in NAMES.items():
        if before[kind] != after[kind]:
            add("count", 1, f"{name}：原文 {before[kind]}，譯文 {after[kind]}")
    pairs = align(ours, theirs)
    for index, (target, certain) in pairs.items():
        if not certain:
            continue
        left, right = ours[index], theirs[target]
        if left.kind == right.kind == "row" and len(_cells(left.text)) != len(_cells(right.text)):
            add("columns", right.line + 1, f"表格欄數：原文 {len(_cells(left.text))}，譯文 {len(_cells(right.text))}")
        lost, added = number_difference(left.text, right.text)
        if lost or added:
            parts = [f"{label} {'、'.join(found.elements())}" for label, found in (("譯文少了", lost), ("譯文多了", added)) if found]
            add("numbers", right.line + 1, f"{'，'.join(parts)}　原文：{left.text[:80]}")
    for line in blank_cells(source):
        add("blank-cell", 1, f"原文第 {line} 行的表格有空白儲存格，請對照原書是否為圖示")
    return findings


def main(argv: Sequence[str] | None = None, root: Path = PROJECT_ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="*", type=Path, help="只比對這些頁面或目錄（預設：全部）")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    docs = root / DOCS_DIR
    scopes = [path if path.is_absolute() else root / path for path in args.paths] or [docs]
    if missing := [str(scope) for scope in scopes if not scope.exists()]:
        print(f"❌ 找不到：{'、'.join(missing)}", file=sys.stderr)
        return 2
    report: dict[str, list[dict[str, object]]] = {}
    compared = 0
    for path in sorted({file for scope in scopes for file in ([scope] if scope.is_file() else scope.rglob("*.md"))}):
        name = path.resolve().relative_to(root.resolve()).as_posix()
        text = path.read_text(encoding="utf-8")
        source = source_text(root, name)
        if source is None or not is_translated(text):
            continue
        compared += 1
        if found := compare(source, text):
            report[name.removeprefix(DOCS_DIR)] = found
    if args.json:
        print(json.dumps({"compared": compared, "pages": report}, ensure_ascii=False, indent=2))
    else:
        for name, found in report.items():
            print(name)
            for finding in found:
                print(f"  {finding['line']}　{finding['message']}")
        print(f"比對 {compared} 頁，{len(report)} 頁有要確認的地方")
    return 1 if report else 0


if __name__ == "__main__":
    sys.exit(main())
