#!/usr/bin/env python3
"""列出 PDF 書籤裡的目錄：層級、標題與 PDF 頁碼，供 chapter-split 照原書目錄分頁。

使用方式：
    uv run python scripts/pdf_contents.py data/pdfs/<name>.pdf

有些 PDF 沒有書籤，或書籤比印出來的目錄少；這時請對照書前的目錄頁。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

import _console  # noqa: F401  (UTF-8 stdout on Windows)


def contents(pdf: Path) -> list[tuple[int, str, int]]:
    """Level, title and PDF page of every bookmark."""
    import pymupdf

    with pymupdf.open(pdf) as document:
        return [(level, " ".join(title.split()), page) for level, title, page in document.get_toc()]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="列出 PDF 書籤裡的目錄。")
    parser.add_argument("pdf", type=Path)
    args = parser.parse_args(argv)
    if not args.pdf.is_file():
        print(f"❌ 找不到檔案：{args.pdf}", file=sys.stderr)
        return 2
    entries = contents(args.pdf)
    if not entries:
        print("這份 PDF 沒有書籤，請對照書前的目錄頁")
        return 1
    for level, title, page in entries:
        # A bookmark without a target has page -1.
        print(f"{'  ' * (level - 1)}{title}\t{f'PDF 第 {page} 頁' if page > 0 else '沒有頁碼'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
