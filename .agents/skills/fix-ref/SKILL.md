---
name: fix-ref
description: Use when printed page references such as 第 12 頁, pages 12–13 or p. 12 should take the reader to a rulebook section on the site.
---

# Fix page references

Replace reader directions, not every number that denotes a printed page.

## State

| File | Role | Written by |
| --- | --- | --- |
| `style-decisions.json` | Deployment target and route prefix | `style_decisions.py` |
| `chapters.json` | Source pages and destination chapters | `chapter-split` |

## Steps

### 1. Find navigational references
Scan the requested files or the active docs root:
```bash
uv run python scripts/proofread_scan.py --json [scope ...]
```
Inspect `page_ref` hits such as `第 12 頁`, `第12頁`, `見第 12 頁`, `見 12 頁`, `參見 12 頁`, `page 12`, `pages 12-13`, `p. 12`, `P.12` and `pp. 12-13`; also search for reversed `12 page` forms, which the scanner misses.
Skip existing links, literal citations, print-layout notes, index entries and examples where the page number is content.
Ignore filenames, image names and table values unless the sentence directs the reader somewhere; leave bilingual source blockquotes verbatim.

### 2. Resolve the printed page before linking
Use the surrounding sentence and headings, the chapter map and the page-marked source; consult the contents or PDF if the destination is unclear.
Link a whole section to its page route, a subsection to its heading, and a range spanning sections to the one or few destinations the sentence needs.
For same-page links use `#heading`; for other pages use the absolute route, with `#heading` when needed.
If several targets still fit, report the passage and ask rather than guessing.

### 3. Replace and verify one occurrence at a time
Use the destination title as link text rather than 「第 12 頁」 unless the number itself matters.
Preserve the rule's meaning, frontmatter and Markdown structure; reread each changed sentence.
```bash
uv run python scripts/proofread_scan.py --json <edited-paths>
```
Check fragment-only targets against their headings and recheck reversed page references separately.
Gate: `proofread_scan.py --json <edited-paths>` reports no broken new routes or anchors; check WARNs even on exit 0, and treat exit 2 as an incomplete scan.
Report files changed, references converted and any unresolved destinations, including remaining navigational `page_ref` hits.

## Invariants

- Read `style-decisions.json.deployment` before writing an absolute link: prefix `base_path` for `blog` or `github-pages`, otherwise use an empty prefix. Literal Markdown routes do not acquire Astro's base automatically; a missing prefix gives a 404 on subpath deployments and `export_site.py` rejects the export. Same-page fragments never need the prefix.
