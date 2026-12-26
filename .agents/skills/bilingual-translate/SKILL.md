---
name: bilingual-translate
description: Use when translating a chapter, wave, or whole book in bilingual mode, with Chinese paragraphs above the original English blockquotes.
---

# Bilingual translation

Fill prepared drafts in one pass; self-review the Chinese without changing any English blockquote line.

## State
| File | Role | Written by |
| --- | --- | --- |
| `style-decisions.json`, `glossary.json` | Mode, style and approved terms | `style_decisions.py`, `term_edit.py` respectively |
| `chapters.json` | Bilingual source and output map | `init-doc` before translation |
| `data/translation-progress-bilingual.json` | Authoritative bilingual chapter status | `progress_edit.py` |
| `.state/bilingual-translate/drafts/` | Isolated placeholder drafts | `bilingual_prep.py`, then assigned filler |

## Steps

### 1. Resolve scope
Require the glossary, `style-decisions.json` with `translation_mode.mode == "bilingual"`, and `chapters.json` with `mode == "bilingual"`; if missing or mismatched, stop and ask the user to run `/init-doc`.
Create progress if absent, then resolve `$ARGUMENTS` or select the next wave (`in_progress` before `not_started`, preserving chapter order).
```bash
uv run python scripts/progress_edit.py --progress-file data/translation-progress-bilingual.json --create-if-missing
uv run python scripts/progress_read.py --progress-file data/translation-progress-bilingual.json --next 3 --json
```
Gate: `progress_read.py` exits 0; for `all` or invocation from `init-doc`, continue across waves without scope confirmation.

### 2. Check terminology
```bash
uv run python scripts/validate_glossary.py
uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden
```
Gate: both commands exit 0; stop and fix blocking terminology conflicts before translating.

### 3. Prepare up to three drafts
Resolve each `data/markdown/` English `_pages.md` source and `docs/src/content/docs/bilingual/<section>/<file>.md` destination from the chapter map; stop for missing or unreadable source.
Register every draft sequentially in chapter order before dispatch.
```bash
uv run python scripts/bilingual_prep.py <SOURCE_FILE> <DRAFT_FILE>
```
Gate: `bilingual_prep.py` exits 0 and each draft contains `<!-- TODO: 翻譯 -->` placeholders.

### 4. Fill and write back
Insert `uv run python scripts/translate_brief.py <DRAFT_FILE> --reference-only` output into each filler prompt as `<GLOSSARY_AND_STYLE>`.
Dispatch the wave together after all commands exit 0; collect every return before changing shared state.
Add names the user should confirm to `data/notes/terms-to-confirm.md` and suspected book errors to `data/notes/book-errors.md`, in Traditional Chinese.
Group shared questions and revalidate affected drafts; failures block only those chapters.
Require `self_review_pass: true`, then write successful drafts in chapter order to their bilingual destinations; only then mark each completed.
```bash
uv run python scripts/progress_edit.py --progress-file data/translation-progress-bilingual.json --file <TARGET_FILE> --status completed
```
Gate: `progress_edit.py` exits 0 for each written file.

### 5. Commit each batch
Check scope before staging; stage only this batch's bilingual outputs, bilingual progress, and changed glossary/style decisions.
Read the current completion count for X/Y before committing.
```bash
git status --short
uv run python scripts/progress_read.py --progress-file data/translation-progress-bilingual.json --json
git commit -m "progress (bilingual): X/Y"
```
Gate: `git log -1` shows the batch's progress commit.

### 6. Verify scope
```bash
uv run python scripts/validate_glossary.py
uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden
```
Gate: both commands exit 0; run `terminology` in check mode and verify requested entries are completed.
For partial scope skip website handoff; only when every bilingual entry is completed, run `check-completeness`, then:
```bash
uv run python scripts/translation_completion.py --progress-file data/translation-progress-bilingual.json --json
```
Gate: `translation_completion.py` exits 0 with `docs/dist/` built and search verified before reporting the book/site complete.

## Work units

| Unit | Brief file | Exclusive write path | Returns |
| --- | --- | --- | --- |
| Fill one draft | [Bilingual filler](./filler-prompt.md) | Assigned bilingual draft | Path, self-review verdict and uncertainties |
