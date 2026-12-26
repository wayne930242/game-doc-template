---
name: final-proofread
description: Use when translations are complete and the site needs a final check of labels, content, page references and search before publication.
---

# Final proofread

Collect findings from all four gates before changing the site; a clean scan alone does not verify translation or search.

## State

| File | Role | Written by |
| --- | --- | --- |
| `style-decisions.json`, `glossary.json` | Translation mode, proper-noun policy and approved terms | `style_decisions.py`, `term_edit.py` respectively |
| `data/translation-progress*.json` | Completed and unfinished chapters | `progress_edit.py` |
| `docs/search/verify-cases.json` | Corpus-specific search expectations | Coordinator after user confirmation |

## Steps

### 1. Select progress and content by mode
For `translation_mode.mode == "bilingual"`, use `data/translation-progress-bilingual.json` and `docs/src/content/docs/bilingual/`; otherwise use `data/translation-progress.json` and `docs/src/content/docs/`.
If the progress file, style decisions or glossary is missing, stop and ask the user to run `/init-doc`.
```bash
uv run python scripts/progress_read.py --json --progress-file <progress-file>
```
Omit `--progress-file` only for the default tracker. Audit the selected content root unless `$ARGUMENTS` narrows it; flag `not_started` and `in_progress` chapters, excluding them from Gates 2–3 unless requested.
Gate: `progress_read.py` exits 0.

### 2. Gate 1a: inspect the site labels by hand
Check `docs/astro.config.mjs` sidebar group labels and the site homepage at `docs/src/content/docs/index.mdx` (or `index.md`) **regardless of mode or chapter scope**.
Check that 「遊戲時常查」 and 「工具」 on the homepage list the pages players need and that every book has its cover or card. Change the choice with `style_decisions.py set-home` and `generate_nav.py`; a homepage edited by hand is kept as it is.
The tab icon `docs/public/favicon.svg` must be the site's own; the blue globe of the template is a WARN.
Run `uv run python scripts/check_menu.py`: what it marks ❌ is a FAIL; compare its reminders (skipped numbers, short chapters that are divided) with the book.
Untranslated sidebar labels, hero `actions[].text`, and `LinkCard` or `Card` titles are FAILs; untranslated card descriptions are WARNs.
Allow English names only where the glossary or naming policy supports them.

### 3. Gates 1b, 2 and 3: scan once, then classify
```bash
uv run python scripts/proofread_scan.py --json [scope ...]
```
Pass paths under the selected root, or omit them for the whole root. Exit 1 returns findings; exit 2 means the scan did not complete.
- **Page metadata (1b):** Record frontmatter failures; check `title`, `description` and any `sidebar.label` for unapproved English (WARN) and blank labels (FAIL).
- **Content (2):** Record heading, link, anchor and image findings. Check `english_prose` in context against glossary entries and proper-noun policy: untranslated body prose is a FAIL; original bilingual quotations are not translation targets.
- **References (3):** Classify each `page_ref` and any reversed `12 page` forms the scanner misses. Reader directions in the translation are FAILs for `fix-ref`; retain verbatim source quotations, literal citations, print notes and non-navigational index entries, recording the reason. Ask about ambiguous targets or uses.
- Triage every WARN by file and line; a zero exit does not clear a missing anchor, untranslated text or a navigational page reference.

### 4. Gate 4: build and verify search
```bash
cd docs && bun install && bun run build && bun run verify-search && cd .. && uv run python scripts/check_site_links.py
```
Gate: the chain exits 0; otherwise record the failed stage, each search failure line and each broken link.
Without `docs/search/verify-cases.json`, only generic checks run; propose corpus-specific cases per `docs/search/README.md`「驗收（verify-search）」and create them only after confirmation.
Never change a threshold without user confirmation, even if the corpus changed.

### 5. Report before fixing
Give one zh-TW report with located findings and totals, using these sections:
```text
最終校對報告
一、頁面資料與站台設定（必修／建議）
二、內容完整性（問題與位置）
三、頁碼參照（須改連結／保留原因／待確認）
四、搜尋驗收（失敗項目／通用或專書案例）
整體結論（各項數量與未完成章節）
```

### 6. Fix and verify
Run `fix-ref` on navigational references; escalate unresolved destinations rather than guessing.
For manual Gate 1–2 FAILs, obtain the user's decision on each before applying the fix.
Rescan each edited page under the selected content root, checking new routes and anchors; recheck changed site labels by hand and rerun Gate 4 if its inputs changed.
```bash
uv run python scripts/proofread_scan.py --json <edited-paths>
uv run python scripts/validate_glossary.py
uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden
```
Gate: all three commands exit 0, every WARN has a disposition, and the report distinguishes verified fixes from unresolved findings.
