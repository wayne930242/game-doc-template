#!/usr/bin/env python3
"""Assemble a self-contained translator brief for one chapter.

Usage:
    uv run python scripts/translate_brief.py <target_file> --draft <draft_path> [--out <file>]
    uv run python scripts/translate_brief.py <target_file> --draft <draft_path> --review [--out <file>]
    uv run python scripts/translate_brief.py <bilingual_draft> --reference-only [--out <file>]

Render the chapter translator prompt, the reviewer prompt with the finished draft, or just the glossary
and style for a bilingual filler. Without --out the result goes to stdout. `wave.py` renders the first two
for a whole wave.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import _console  # noqa: F401  (UTF-8 stdout on Windows)
from _source_pages import DOCS_DIR
from _term_lib import count_terms_batch
from recurring_lines import known_lines

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONTEXT_PATH = Path("data/translation-context.json")
GLOSSARY_PATH = Path("glossary.json")
STYLE_PATH = Path("style-decisions.json")
STYLE_GUIDE_PATH = Path(".agents/skills/translate/translator-style.md")
PROMPT_PATH = Path(".agents/skills/translate/translator-prompt.md")
REVIEW_PROMPT_PATH = Path(".agents/skills/translate/semantic-reviewer-prompt.md")
PLACEHOLDER = re.compile(r"<([A-Z_]+)>")
QUALIFIER = re.compile(r"\s*\([^()]*\)\s*$")


class BriefError(RuntimeError):
    pass


def _read(path: Path) -> str:
    if not path.is_file():
        raise BriefError(f"missing file: {path}")
    return path.read_text(encoding="utf-8")


def _load_json(path: Path) -> Any:
    try:
        return json.loads(_read(path))
    except json.JSONDecodeError as exc:
        raise BriefError(f"invalid JSON in {path}: {exc}") from exc


def term_base(key: str) -> str:
    """English key without a trailing "(qualifier)"."""
    return QUALIFIER.sub("", key).strip()


def glossary_subset(glossary: dict[str, Any], source: str) -> dict[str, Any]:
    """Match unqualified keys and original spellings with the terminology gate's matcher."""
    forms = {
        key: (term_base(key), entry.get("original_term"))
        for key, entry in glossary.items() if key != "_meta" and isinstance(entry, dict)
    }
    terms = list(dict.fromkeys(form for pair in forms.values() for form in pair if form))
    counts = count_terms_batch({"chapter": source}, terms)
    hits = {term for term, (total, _) in counts.items() if total}
    return {key: glossary[key] for key, pair in forms.items() if hits.intersection(pair)}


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


def _block(value: Any) -> str:
    return "```json\n" + json.dumps(value, ensure_ascii=False, indent=2) + "\n```"


def _reference(root: Path, text: str) -> str:
    subset = glossary_subset(_load_json(root / GLOSSARY_PATH), text)
    approved = {key: entry for key, entry in subset.items() if entry.get("status") == "approved"}
    inactive = {key: entry for key, entry in subset.items() if key not in approved}
    return "\n".join([
        "## Approved glossary (English -> zh-TW, use exactly)",
        _block(approved),
        "## Unapproved entries (reference only; do not apply as mappings)",
        _block(inactive),
        "## Style decisions",
        _block(_load_json(root / STYLE_PATH)),
        "## Translator style",
        _read(root / STYLE_GUIDE_PATH).strip(),
    ])


def report_path(draft: Path) -> Path:
    """Where the translator writes proposed terms, names to confirm and suspected errors in the book."""
    return draft.with_name(f"{draft.name}.report.json")


def review_path(draft: Path) -> Path:
    """Where the reviewer writes findings with exact replacements."""
    return draft.with_name(f"{draft.name}.review.json")


def scratch_dir(draft: Path) -> Path:
    """A folder for the helper files of one translator, so that parallel workers do not overwrite each other's."""
    path = draft.with_name(f"{draft.name}.scratch")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _fenced(text: str) -> str:
    fence = "`" * max(4, max((len(m) for m in re.findall(r"`+", text)), default=0) + 1)
    return f"{fence}markdown\n{text}{'' if text.endswith(chr(10)) else chr(10)}{fence}"


def _render(root: Path, prompt: Path, fields: dict[str, str]) -> str:
    template = _read(root / prompt)
    if set(PLACEHOLDER.findall(template)) != fields.keys():
        raise BriefError(f"check template placeholders in {root / prompt}: expected {', '.join(fields)}")
    # Substitute once: source and glossary text may themselves contain placeholders.
    return PLACEHOLDER.sub(lambda match: fields[match[1]], template)


def _relative(root: Path, target: Path) -> str:
    try:
        return target.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return target.as_posix()


def build_review_brief(root: Path, target: Path, draft: Path) -> str:
    text = _read(target)
    return _render(root, REVIEW_PROMPT_PATH, {
        "ABSOLUTE_TARGET_FILE": str(target.resolve()),
        "ABSOLUTE_DRAFT_FILE": str(draft.resolve()),
        "ABSOLUTE_REVIEW_FILE": str(review_path(draft.resolve())),
        "CHAPTER_CONTEXT_JSON": _block(chapter_context(root, target)),
        "GLOSSARY_AND_STYLE": _reference(root, text),
        "SOURCE_CONTENT": _fenced(text),
        "DRAFT_CONTENT": _fenced(_read(draft)),
    })


def build_brief(root: Path, target: Path, draft: Path | None, source: Path | None = None) -> str:
    source_path = (source or target).resolve()
    if draft is not None and source_path == draft.resolve():
        raise BriefError("source and draft must differ; use --reference-only for a bilingual draft")
    text = _read(source_path)
    reference = _reference(root, text)
    if draft is None:
        return reference + "\n"

    known = known_lines(root, _relative(root, target)) if _relative(root, target).startswith(DOCS_DIR) else {}
    return _render(root, PROMPT_PATH, {
        "ABSOLUTE_TARGET_FILE": str(source_path),
        "ABSOLUTE_DRAFT_FILE": str(draft.resolve()),
        "ABSOLUTE_REPORT_FILE": str(report_path(draft.resolve())),
        "ABSOLUTE_SCRATCH_DIR": str(scratch_dir(draft.resolve())),
        "DRAFT_PATH_JSON": json.dumps(str(draft.resolve()), ensure_ascii=False),
        "CHAPTER_CONTEXT_JSON": _block(chapter_context(root, target)),
        "GLOSSARY_AND_STYLE": reference,
        "KNOWN_LINES": "\n".join(f"- {source}\n  {translated}" for source, translated in known.items()) or "None.",
        "SOURCE_CONTENT": _fenced(text),
    })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("target_file", type=Path, help="chapter file being translated")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--draft", type=Path, help="registered draft path (draft.py path)")
    mode.add_argument("--reference-only", action="store_true", help="emit only glossary and style for a bilingual filler")
    parser.add_argument("--review", action="store_true", help="with --draft: emit the reviewer brief for the finished draft")
    parser.add_argument("--source", type=Path, help="text to freeze and match glossary against (default: target_file)")
    parser.add_argument("--out", type=Path, help="write the brief here instead of stdout")
    parser.add_argument("--project-root", type=Path, default=PROJECT_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = args.project_root.resolve()
    target = args.target_file if args.target_file.is_absolute() else root / args.target_file
    if args.review and not args.draft:
        parser.error("--review needs --draft")
    try:
        brief = build_review_brief(root, target, args.draft) if args.review else build_brief(root, target, args.draft, args.source)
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
