#!/usr/bin/env python3
"""Assemble a self-contained translator brief for one chapter.

Usage:
    uv run python scripts/translate_brief.py <target_file> --draft <draft_path> [--out <file>]

The brief freezes the chapter source, the glossary subset whose English keys occur in
the source, style decisions, translator style and chapter context. It carries no
project root, book summary or ownership framing (see "Intent stays with the
coordinator" in the translate skill). Without --out the brief goes to stdout.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import _console  # noqa: F401  (UTF-8 stdout on Windows)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONTEXT_PATH = Path("data/translation-context.json")
GLOSSARY_PATH = Path("glossary.json")
STYLE_PATH = Path("style-decisions.json")
STYLE_GUIDE_PATH = Path(".agents/skills/translate/translator-style.md")
QUALIFIER = re.compile(r"\s*\([^()]*\)\s*$")


class BriefError(RuntimeError):
    pass


def _load_json(path: Path) -> Any:
    if not path.is_file():
        raise BriefError(f"missing file: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BriefError(f"invalid JSON in {path}: {exc}") from exc


def term_base(key: str) -> str:
    """English key without a trailing "(qualifier)"."""
    return QUALIFIER.sub("", key).strip()


def glossary_subset(glossary: dict[str, Any], source: str) -> dict[str, Any]:
    """Entries whose English key occurs in `source` (case-insensitive, word boundary)."""
    subset: dict[str, Any] = {}
    for key, entry in glossary.items():
        if key == "_meta" or not isinstance(entry, dict):
            continue
        base = term_base(key)
        if not base:
            continue
        if re.search(r"(?<!\w)" + re.escape(base) + r"(?!\w)", source, re.IGNORECASE):
            subset[key] = entry
    return subset


def chapter_context(root: Path, target: Path) -> dict[str, Any] | None:
    path = root / CONTEXT_PATH
    if not path.is_file():
        return None
    chapters = _load_json(path).get("chapters", {})
    try:
        rel = target.resolve().relative_to(root).as_posix()
    except ValueError:
        rel = target.as_posix()
    return chapters.get(rel)


def build_brief(root: Path, target: Path, draft: Path, source: Path | None = None) -> str:
    source_path = (source or target).resolve()
    if not source_path.is_file():
        raise BriefError(f"source not found: {source_path}")
    text = source_path.read_text(encoding="utf-8")
    subset = glossary_subset(_load_json(root / GLOSSARY_PATH), text)
    style = _load_json(root / STYLE_PATH)
    style_guide_path = root / STYLE_GUIDE_PATH
    if not style_guide_path.is_file():
        raise BriefError(f"missing file: {style_guide_path}")
    context = chapter_context(root, target)

    def block(value: Any) -> str:
        return "```json\n" + json.dumps(value, ensure_ascii=False, indent=2) + "\n```"

    fence = "`" * max(4, max((len(m) for m in re.findall(r"`+", text)), default=0) + 1)
    return "\n".join(
        [
            f"# Translation brief: {target.name}",
            "",
            f"Source (read-only): {source_path}",
            f"Registered draft (write the whole translated file here): {draft.resolve()}",
            "",
            "## Chapter context",
            block(context),
            "",
            "## Applicable glossary (English -> zh-TW, use exactly)",
            block(subset),
            "",
            "## Style decisions",
            block(style),
            "",
            "## Translator style",
            style_guide_path.read_text(encoding="utf-8").strip(),
            "",
            "## Full source",
            f"{fence}markdown",
            text.rstrip("\n"),
            fence,
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("target_file", type=Path, help="chapter file being translated")
    parser.add_argument("--draft", type=Path, required=True, help="registered draft path (draft.py path)")
    parser.add_argument("--source", type=Path, help="text to freeze and match glossary against (default: target_file)")
    parser.add_argument("--out", type=Path, help="write the brief here instead of stdout")
    parser.add_argument("--project-root", type=Path, default=PROJECT_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = args.project_root.resolve()
    target = args.target_file if args.target_file.is_absolute() else root / args.target_file
    try:
        brief = build_brief(root, target, args.draft, args.source)
    except BriefError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(brief, encoding="utf-8")
        print(args.out)
    else:
        sys.stdout.write(brief)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
