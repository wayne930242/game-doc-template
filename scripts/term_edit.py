#!/usr/bin/env python3
"""Interactive glossary editor with auto --cal for unmanaged terms."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import _console  # noqa: F401  (UTF-8 stdout on Windows)
import _term_lib
from _term_lib import (
    CAL_CACHE,
    DEFAULT_GLOSSARY,
    DEFAULT_GLOSSARY_SCHEMA,
    PROJECT_ROOT,
    build_corpus,
    ensure_cache_dir,
    glossary_key,
    is_managed_term,
    load_glossary,
    load_json,
    resolve_root,
    save_glossary,
    save_json,
)
from jsonschema import Draft202012Validator


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Edit glossary terms.")
    parser.add_argument("--glossary", type=Path, default=DEFAULT_GLOSSARY)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--term", type=str)
    parser.add_argument("--cal", action="store_true", help="Calculate full-site count for the term.")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("--set-zh", type=str, help="Set zh translation.")
    parser.add_argument("--notes", type=str, help="Set notes.")
    parser.add_argument("--status", type=str, choices=["approved", "candidate", "deprecated"])
    parser.add_argument("--mark-term", action="store_true", help="Mark as a managed term.")
    parser.add_argument("--unmark-term", action="store_true")
    parser.add_argument("--forbidden", action="append", default=[], help="Forbidden variant (repeatable).")
    parser.add_argument("--keep-english", action="store_true")
    parser.add_argument("--set-original-term", type=str, help="Set the original-language term used as the gloss.")
    parser.add_argument("--force", action="store_true", help="Bypass --cal requirement for unmanaged terms.")
    parser.add_argument("--no-cal", action="store_true", help="Skip the automatic evidence calculation (corpus scan).")
    parser.add_argument(
        "--batch",
        type=Path,
        help="Apply many edits from a .json (list of objects) or .tsv (header row) file with one load/validate/save.",
    )
    return parser.parse_args()


def require_term(args: argparse.Namespace) -> None:
    if not args.term:
        print("❌ `--term` is required for this action.")
        sys.exit(1)


def _evidence(corpus: dict[str, str], term: str) -> dict[str, Any]:
    """Use the same spans for complete counts and up to eight example snippets."""
    files: dict[str, int] = {}
    contexts: list[str] = []
    for rel, content in corpus.items():
        spans = _term_lib.find_term_spans(content, term)
        if spans:
            files[rel] = len(spans)
        for start, end in spans[:8 - len(contexts)]:
            snippet = content[max(0, start - 24):end + 24].replace("\n", " ")
            contexts.append(f"{rel}: ...{snippet}...")
    return {"count": sum(files.values()), "files": files, "contexts": contexts}


def run_calculation(args: argparse.Namespace, glossary: dict[str, Any]) -> None:
    require_term(args)
    input_term = args.term
    term = glossary_key(glossary, input_term)
    entry = glossary.get(term) or glossary.get(input_term)
    ensure_cache_dir()

    if is_managed_term(term, entry):
        payload = {
            "term": term,
            "managed": True,
            "skipped_full_scan": True,
            "reason": "Term already marked as managed; full-site search skipped.",
            "calculated_at": now_iso(),
        }
        cache = load_json(CAL_CACHE, {"terms": {}})
        cache.setdefault("terms", {})[term] = payload
        save_json(CAL_CACHE, cache)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    corpus, fingerprint = build_corpus(args.root)
    payload = {
        "term": term,
        "input_term": input_term,
        "managed": False,
        **_evidence(corpus, term),
        "root": str(args.root.relative_to(PROJECT_ROOT) if args.root.is_absolute() else args.root),
        "fingerprint": fingerprint,
        "calculated_at": now_iso(),
    }
    cache = load_json(CAL_CACHE, {"terms": {}})
    cache.setdefault("terms", {})[term] = payload
    save_json(CAL_CACHE, cache)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def has_fresh_cal(term: str, root: Path) -> bool:
    cache = load_json(CAL_CACHE, {"terms": {}})
    data = cache.get("terms", {}).get(term)
    if not data:
        return False
    if data.get("managed") is True:
        return True
    _, current_fingerprint = build_corpus(root)
    return data.get("fingerprint") == current_fingerprint


def mutate_term(args: argparse.Namespace, glossary: dict[str, Any]) -> bool:
    require_term(args)
    input_term = args.term
    term = glossary_key(glossary, input_term)
    if input_term != term:
        print(f"ℹ️ Canonicalized term key: {input_term} -> {term}")

    entry = glossary.get(term)
    if entry is None and input_term != term:
        legacy_entry = glossary.get(input_term)
        if legacy_entry is not None:
            entry = legacy_entry
            del glossary[input_term]
            glossary[term] = entry

    has_mutation = any(
        [
            args.set_zh is not None,
            args.notes is not None,
            args.status is not None,
            args.mark_term,
            args.unmark_term,
            bool(args.forbidden),
            args.keep_english,
            args.set_original_term is not None,
            args.remove,
        ]
    )
    if not has_mutation and not args.show:
        print("❌ No mutation requested. Use --show or set flags like --set-zh.")
        return False

    if args.remove:
        if term in glossary:
            del glossary[term]
            glossary["_meta"]["updated"] = now_iso()
            save_glossary(args.glossary, glossary)
            print(f"✓ Removed term: {term}")
        else:
            print(f"ℹ️ Term not found: {term}")
        return True

    if args.show:
        print(json.dumps({"term": term, "entry": entry}, ensure_ascii=False, indent=2))
        return False

    unmanaged_before = not is_managed_term(term, entry)
    if unmanaged_before and not args.force and not getattr(args, "no_cal", False) and not has_fresh_cal(term, args.root):
        print(f"ℹ️ Auto-running --cal for unmanaged term: {term}")
        run_calculation(args, glossary)


    if entry is None:
        entry = {}
        glossary[term] = entry

    if args.set_zh is not None:
        entry["zh"] = args.set_zh
    if args.notes is not None:
        entry["notes"] = args.notes
    if args.status is not None:
        entry["status"] = args.status
    if args.mark_term:
        entry["is_term"] = True
        if "status" not in entry:
            entry["status"] = "approved"
    if args.unmark_term:
        entry["is_term"] = False
    if args.keep_english:
        entry["keep_english"] = True
    if args.set_original_term is not None:
        entry["original_term"] = args.set_original_term
    if args.forbidden:
        existing = entry.get("forbidden", [])
        merged = []
        seen = set()
        for item in [*existing, *args.forbidden]:
            if item not in seen:
                seen.add(item)
                merged.append(item)
        entry["forbidden"] = merged

    schema = load_json(DEFAULT_GLOSSARY_SCHEMA, None)
    if schema is not None:
        validator = Draft202012Validator(schema)
        errors = sorted(validator.iter_errors(glossary), key=lambda e: list(e.path))
        if errors:
            print("❌ Schema validation failed before saving:")
            for error in errors:
                path = ".".join(str(p) for p in error.path) or "<root>"
                print(f"- {path}: {error.message}")
            return False

    glossary["_meta"]["updated"] = now_iso()
    save_glossary(args.glossary, glossary)
    print(f"✓ Updated term: {term}")
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    return True


BATCH_FIELDS = {
    "term", "set_zh", "notes", "status", "mark_term", "unmark_term",
    "forbidden", "keep_english", "set_original_term", "remove",
}
BATCH_BOOLS = {"mark_term", "unmark_term", "keep_english", "remove"}


def _batch_rows(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """Yield JSON edit numbers or physical TSV line numbers, including skipped lines."""
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        rows = json.loads(text)
        if not isinstance(rows, (list, dict)):
            raise ValueError("batch file must hold a list of edit objects or a term map")
        items = rows.items() if isinstance(rows, dict) else ((None, row) for row in rows)
        for index, (term, row) in enumerate(items, 1):
            if not isinstance(row, dict):
                raise ValueError(f"row {index}: expected an edit object")
            if term is not None and row.get("term", term) != term:
                raise ValueError(f"row {index}: term does not match key {term!r}")
            yield index, row if term is None else {"term": term, **row}
        return

    header = None
    for index, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if header is None:
            if "term" not in cells or len(set(cells)) != len(cells):
                raise ValueError(f"row {index}: TSV header requires 'term' and unique column names")
            unknown = set(cells) - BATCH_FIELDS
            if unknown:
                raise ValueError(f"row {index}: unknown TSV header field(s): {', '.join(sorted(unknown))}")
            header = cells
            continue
        if len(cells) != len(header):
            raise ValueError(f"row {index}: expected {len(header)} columns, got {len(cells)}")
        yield index, dict(zip(header, cells, strict=True))
    if header is None:
        raise ValueError("missing TSV header; include a 'term' column")


def load_batch(path: Path) -> list[dict[str, Any]]:
    """Validate every row before applying any edits."""
    edits: list[dict[str, Any]] = []
    for index, row in _batch_rows(path):
        unknown = set(row) - BATCH_FIELDS
        if unknown:
            raise ValueError(f"row {index}: unknown field(s): {', '.join(sorted(unknown))}")
        term = row.get("term")
        if not isinstance(term, str) or not term.strip() or term.strip() == "_meta":
            raise ValueError(f"row {index}: supply a nonempty term other than '_meta'")
        edit = {k: v for k, v in row.items() if v != "" and (v is not None or k in BATCH_BOOLS)}
        for key in {"notes", "set_zh", "set_original_term"} & edit.keys():
            if not isinstance(edit[key], str):
                raise ValueError(f"row {index}: expected text for {key}")
        for key in BATCH_BOOLS & edit.keys():
            value = str(edit[key]).strip().lower()
            if value in {"1", "true", "yes", "y"}:
                edit[key] = True
            elif value in {"0", "false", "no", "n"}:
                edit[key] = False
            else:
                raise ValueError(f"row {index}: expected yes/no for {key}, got {edit[key]!r}")
        if "status" in edit and edit["status"] not in ("approved", "candidate", "deprecated"):
            raise ValueError(f"row {index}: invalid status {edit['status']!r}")
        forbidden = edit.get("forbidden", [])
        if isinstance(forbidden, str):
            forbidden = [f for f in forbidden.split("|") if f]
        if not isinstance(forbidden, list) or not all(isinstance(f, str) and f for f in forbidden):
            raise ValueError(f"row {index}: forbidden must contain nonempty strings")
        edit["forbidden"] = forbidden
        edits.append(edit)
    if not edits:
        raise ValueError("batch file must contain at least one edit")
    return edits


def apply_edit(glossary: dict[str, Any], edit: dict[str, Any]) -> tuple[str, bool]:
    """Apply one batch edit in memory. Returns (canonical term, removed)."""
    term = glossary_key(glossary, edit["term"])
    entry = glossary.get(term)
    if entry is None and edit["term"] != term and edit["term"] in glossary:
        entry = glossary.pop(edit["term"])
        glossary[term] = entry
    if edit.get("remove"):
        glossary.pop(term, None)
        return term, True
    if entry is None:
        entry = glossary[term] = {}
    if "set_zh" in edit:
        entry["zh"] = edit["set_zh"]
    if "notes" in edit:
        entry["notes"] = edit["notes"]
    if "status" in edit:
        entry["status"] = edit["status"]
    if edit.get("mark_term"):
        entry["is_term"] = True
        entry.setdefault("status", "approved")
    if edit.get("unmark_term"):
        entry["is_term"] = False
    if edit.get("keep_english"):
        entry["keep_english"] = True
    if "set_original_term" in edit:
        entry["original_term"] = edit["set_original_term"]
    if edit.get("forbidden"):
        entry["forbidden"] = list(dict.fromkeys([*entry.get("forbidden", []), *edit["forbidden"]]))
    return term, False


def run_batch(args: argparse.Namespace, glossary: dict[str, Any]) -> bool:
    """Apply every edit with one load, one validation and one save (all-or-nothing)."""
    try:
        edits = load_batch(args.batch)
    except (OSError, ValueError) as exc:
        print(f"❌ Cannot read batch file: {exc}")
        return False
    terms = {glossary_key(glossary, edit["term"]) for edit in edits}
    unmanaged_before = {term for term in terms if not is_managed_term(term, glossary.get(term))}
    touched: list[str] = []
    for edit in edits:
        term, removed = apply_edit(glossary, edit)
        if not removed:
            touched.append(term)

    schema = load_json(DEFAULT_GLOSSARY_SCHEMA, None)
    if schema is not None:
        errors = sorted(Draft202012Validator(schema).iter_errors(glossary), key=lambda e: list(e.path))
        if errors:
            print("❌ Schema validation failed; nothing saved:")
            for error in errors:
                print(f"- {'.'.join(str(p) for p in error.path) or '<root>'}: {error.message}")
            return False

    # Evidence only for terms that stay unmanaged after the edit: one corpus load for all.
    pending = [
        t for t in dict.fromkeys(touched)
        if t in unmanaged_before and t in glossary and not is_managed_term(t, glossary[t])
    ]
    if pending and not args.force and not args.no_cal:
        ensure_cache_dir()
        corpus, fingerprint = build_corpus(args.root)
        cache = load_json(CAL_CACHE, {"terms": {}})
        for term in pending:
            cache.setdefault("terms", {})[term] = {
                "term": term, "managed": False, **_evidence(corpus, term),
                "fingerprint": fingerprint, "calculated_at": now_iso(),
            }
        save_json(CAL_CACHE, cache)

    glossary["_meta"]["updated"] = now_iso()
    save_glossary(args.glossary, glossary)
    print(f"✓ Applied {len(edits)} edit(s) from {args.batch}")
    return True


def list_terms(glossary: dict[str, Any]) -> None:
    rows = []
    for term, entry in glossary.items():
        if term == "_meta":
            continue
        status = entry.get("status", "")
        managed = "yes" if is_managed_term(term, entry) else "no"
        zh = entry.get("zh", "")
        rows.append((term, managed, status, zh))
    rows.sort(key=lambda x: x[0].lower())
    print("term\tmanaged\tstatus\tzh")
    for row in rows:
        print("\t".join(row))


def main() -> None:
    args = parse_args()
    args.root = resolve_root(args.root)
    glossary = load_glossary(args.glossary)

    if args.list:
        list_terms(glossary)
        return

    if args.batch:
        if not run_batch(args, glossary):
            sys.exit(1)
        return

    if args.cal:
        run_calculation(args, glossary)
        return

    changed = mutate_term(args, glossary)
    if not changed and not args.show:
        sys.exit(1)


if __name__ == "__main__":
    main()
