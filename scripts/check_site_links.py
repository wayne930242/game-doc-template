#!/usr/bin/env python3
"""檢查建置結果（docs/dist）裡的站內連結與錨點是否都存在，以及內文裡的網址有沒有把後面的中文也吃進去。

用法：
    (cd docs && bun run build) && uv run python scripts/check_site_links.py

網站建在子路徑（style-decisions.json 的 deployment.base_path）時，連結必須帶上該路徑。
有壞連結時 exit 1；找不到 docs/dist 時 exit 2。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from html import unescape
from pathlib import Path
from urllib.parse import SplitResult, unquote, urljoin, urlsplit

import _console  # noqa: F401  (UTF-8 stdout on Windows)
from generate_nav import deployment_base_path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ID = re.compile(r"""\b(?:id|name)=(?:"([^"]*)"|'([^']*)')""")
LINK = re.compile(r"""<a\b[^>]*?\bhref=(?:"([^"]*)"|'([^']*)')[^>]*>(.*?)</a>""", re.S)


def base_path(root: Path) -> str:
    style = root / "style-decisions.json"
    return deployment_base_path(json.loads(style.read_text(encoding="utf-8"))).rstrip("/") if style.is_file() else ""


def swallowed_text(url: SplitResult, label: str) -> bool:
    """Whether a bare address in the text, which Markdown makes a link by itself, ran on into the words after it.
    Those are part of the address and of what the link shows; 「[網址](https://…)」 may lead to an address in Chinese."""
    shown = unquote(re.sub(r"<[^>]*>|^https?://", "", unescape(label).strip()))
    bare = unquote(url.geturl()).partition("//")[2]
    return not unquote(url.netloc).isascii() or (shown == bare and not bare.isascii())


def broken_links(dist: Path, base: str = "") -> tuple[int, list[str]]:
    """Return the number of pages and one line per broken link."""
    pages: dict[str, tuple[str, set[str]]] = {}
    for path in dist.rglob("*.html"):
        relative = path.relative_to(dist).as_posix()
        if relative.startswith("_preview/"):
            continue  # copies for link previews
        text = path.read_text(encoding="utf-8")
        ids = {unescape(a or b) for a, b in ID.findall(text)}
        pages[f"/{relative.removesuffix('index.html')}"] = (text, ids)

    bad: list[str] = []
    for route, (text, _) in sorted(pages.items()):
        for href, label in sorted({unescape(a or b): label for a, b, label in LINK.findall(text)}.items()):
            url = urlsplit(href)
            if url.scheme or url.netloc:
                if url.scheme in ("http", "https", "") and swallowed_text(url, label):
                    bad.append(f"{route}: 網址把後面的文字也吃進去了，請寫成 [文字](網址)：{unquote(href)}")
                continue
            target, anchor = unquote(url.path), unquote(url.fragment)
            if not target:
                target = route
            elif target.startswith("/"):
                if base and target != base and not target.startswith(f"{base}/"):
                    bad.append(f"{route}: 連結少了 {base}：{unquote(href)}")
                    continue
                target = target[len(base):] or "/"
            else:
                target = urljoin(route, target)
            page = pages.get(target) or pages.get(f"{target}/") or pages.get(f"{target}.html")
            if page is None:
                if not (dist / target.lstrip("/")).is_file():
                    bad.append(f"{route}: 找不到頁面 {unquote(href)}")
            elif anchor and anchor not in page[1] and anchor != "top":
                bad.append(f"{route}: 找不到錨點 {unquote(href)}")
    return len(pages), bad


def main(argv: Sequence[str] | None = None, root: Path = PROJECT_ROOT) -> int:
    argparse.ArgumentParser(description=__doc__.split("\n\n")[0]).parse_args(argv)
    dist = root / "docs" / "dist"
    if not (dist / "index.html").is_file():
        print("找不到 docs/dist，請先建置網站", file=sys.stderr)
        return 2
    count, bad = broken_links(dist, base_path(root))
    for line in bad:
        print(line)
    print(f"{count} 頁，{len(bad)} 個壞連結")
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
