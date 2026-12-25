---
name: check-completeness
description: Use when checking whether translated chapters retain every source rule, table, list and example, or when translation requests a whole-book completeness check.
---

# Check completeness

Compare the published chapters with the page-marked source, not the progress count.

## State

| File | Role | Written by |
| --- | --- | --- |
| `chapters.json` | Source, page ranges and output paths | `chapter-split` |
| `style-decisions.json` | Translation mode and approved scope | `style_decisions.py` |

## Steps

### 1. Compare each mapped range
Use `$ARGUMENTS` or all chapters; align `data/markdown/<name>_pages.md` to its outputs under `docs/src/content/docs/` via `chapters.json`.
The untranslated copy of each page is in `data/source/` under the same path; use it for a block-by-block comparison.
```bash
uv run python scripts/compare_pages.py <output-paths>
```
It lists pages whose headings, table rows, columns or list items differ from the source, blocks whose numbers differ, and source tables with a blank cell, where the extraction may have dropped an icon. Look at each entry in the book before you change anything; exit 1 only means there is something to look at.
Render the PDF page and compare it with the published page wherever the book has several columns, boxes beside the text or tables across a page turn: text can be complete and still stand in the wrong place. Check the order of the paragraphs, which box or heading each belongs to, and which heading is the larger one. When a passage moves to another page, move it in `data/source/` too and rerun `page_marks.py --write`.
Account for every source page in scope, including gaps between mapped ranges.
Compare rules and H2/H3 sections in order, table and list counts (including list nesting), and each worked example; in bilingual mode compare the translation, not just the reproduced English.
Record each gap with source page, destination path and expected versus actual content.

### 2. Check references in the same scope
```bash
uv run python scripts/proofread_scan.py --json <output-paths>
```
Use `internal_link` and `anchor` findings for absolute routes; check fragment-only links against their target headings because the scanner checks only links starting with `/`.
Report unresolved targets by file and line, including anchor WARNs even on exit 0; exit 2 means no scan completed.

### 3. Restore and recheck
Restore missing rules, structures and examples from the mapped source; repair links against the actual destination.
Ask before assigning unmappable content, splitting a passage whose meaning could change, or restoring material intentionally omitted under an approved `summary` mode.
Repeat the comparison and scoped scan after repairs.
Gate: every entry of `compare_pages.py` is explained or repaired, `proofread_scan.py --json <output-paths>` reports no broken references, every source range is accounted for, and no rule, structure or required example remains missing.
