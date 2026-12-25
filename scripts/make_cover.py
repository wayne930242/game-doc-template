#!/usr/bin/env python3
"""把 PDF 的封面存成首頁書架用的圖：docs/src/assets/covers/<slug>.webp。

使用方式：
    uv run python scripts/make_cover.py data/pdfs/<name>.pdf <slug> [--page 1]

slug 是 chapters.json 的頂層章節。封面從中央裁成同一個比例，書架才會整齊。
電子書商店加在頁緣的購買者與訂單編號會先移除；存檔後請打開圖片確認。
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path
from typing import Sequence

import _console  # noqa: F401  (UTF-8 stdout on Windows)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SIZE = (510, 660)
BUYER = "(Order #"


def cover(pdf: Path, number: int):
    """The page as a picture in the shape of the shelf, and how many buyer lines were removed."""
    import pymupdf
    from PIL import Image, ImageOps

    with pymupdf.open(pdf) as document:
        page = document[number - 1]
        marks = [pymupdf.Rect(block[:4]) for block in page.get_text("blocks") if BUYER in block[4]]
        for mark in marks:
            page.add_redact_annot(mark, fill=False)
        if marks:
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        zoom = 2 * SIZE[1] / page.rect.height
        drawn = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        image = Image.open(io.BytesIO(drawn.tobytes("png"))).convert("RGB")
    return ImageOps.fit(image, SIZE, Image.Resampling.LANCZOS), len(marks)


def main(argv: Sequence[str] | None = None, root: Path = PROJECT_ROOT) -> int:
    parser = argparse.ArgumentParser(description="把 PDF 的封面存成首頁書架用的圖。")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("slug", help="chapters.json 的頂層章節 slug")
    parser.add_argument("--page", type=int, default=1, help="封面是 PDF 的第幾頁（預設 1）")
    args = parser.parse_args(argv)
    if not args.pdf.is_file():
        print(f"❌ 找不到檔案：{args.pdf}", file=sys.stderr)
        return 2
    image, removed = cover(args.pdf, args.page)
    target = root / "docs/src/assets/covers" / f"{args.slug}.webp"
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, quality=82, method=6)
    note = f"，已移除 {removed} 行購買者資訊" if removed else ""
    print(f"✓ {target}{note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
