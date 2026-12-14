---
name: terminology
description: Use when asked for 建立術語表 (bootstrap a glossary from the rulebook), 術語決定 (choose a contested term), or 術語一致性 (check translated chapters against approved terms).
---

# Terminology

Use **bootstrap** for `init-doc`, **decide** for `/terminology <term>` or a contested reading, and **check** after `translate` or `bilingual-translate`.

## State

| File | Role | Written by |
| --- | --- | --- |
| `glossary.json` | Approved mappings, variants and rationale | `term_edit.py` |
| `style-decisions.json` | Proper-noun policy and first-use gloss language | `style_decisions.py` |
| `.cache/terminology/` | Rebuildable candidates, counts and contexts | Terminology scripts |

## Steps

### 1. Validate before any mode
```bash
uv run python scripts/validate_glossary.py
```
Gate: `validate_glossary.py` exits 0 before using or changing a mapping.

### 2. Bootstrap from source definitions
Read glossary and terminology pages, the index, appendix term lists and mechanics summary tables **before** generating candidates.
Approve obvious mappings directly; use decide mode only for uncertain readings, cultural nuance or ambiguous mechanics.
```bash
uv run python scripts/term_edit.py --term "<TERM>" --set-zh "<ZH>" --status approved --mark-term
```
For many mappings, apply them in one call (one load, one validation, one save; all-or-nothing). `--batch` takes a `.json` list of objects or a `.tsv` with a header row; fields: `term`, `set_zh`, `notes`, `status`, `mark_term`, `unmark_term`, `forbidden` (`|`-separated in TSV), `keep_english`, `set_original_term`, `remove`.
```bash
uv run python scripts/term_edit.py --batch <EDITS.tsv>
```
Terms that become managed in the batch need no evidence; the rest share one corpus scan. Pass `--no-cal` (single or batch) to skip evidence entirely when only `--set-zh`/`--status`/`--notes` change.
Then generate the remaining candidates and calculate their evidence in one batch:
```bash
uv run python scripts/term_generate.py --min-frequency 2
uv run python scripts/term_cal_batch.py
```
Classify each candidate as a managed term or ordinary prose; approve only the former.
When `proper_nouns.mode` is not `keep_original`, manage every proper noun appearing at least twice.
`term_edit.py` reuses the batch cache; rerun `term_cal_batch.py` if the corpus changed.
For evidence on a single unmanaged term, use:
```bash
uv run python scripts/term_edit.py --term "<TERM>" --cal
```
When `translation.term_gloss` names a language other than the source language, record its form from the original work or an approved source:
```bash
uv run python scripts/term_edit.py --term "<TERM>" --set-original-term "<ORIGINAL_TERM>"
```
Gate: `uv run python scripts/validate_glossary.py` and `uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden` both exit 0 before handing back to `init-doc`.

### 3. Decide a contested term
Show the source definition or passage, current variants with locations, two or three candidates with reasons, and the relevant style decisions.
Ask「要採用哪個譯名？哪些語境可以用其他譯名？選擇的理由是什麼？」
Record allowed variants with their contexts and the reason in the notes:
```bash
uv run python scripts/term_edit.py --term "<TERM>" --set-zh "<ZH>" --status approved --mark-term --notes "<REASON>"
```
Preview matches before editing, then replace only occurrences that carry the approved meaning; preserve bilingual source quotations.
If a match could change a rule or conflicts with the naming policy, return to the user with that passage.
Gate: `uv run python scripts/validate_glossary.py` exits 0; run check mode on the edited docs.

### 4. Check translated usage
Audit the requested scope, otherwise all translated docs; use its containing directory for `<docs-dir>` and restrict findings and edits to scope.
Pass the translated directory explicitly: the default corpus prefers the extracted source when present.
```bash
uv run python scripts/term_read.py --fail-on-forbidden --root "<docs-dir>"
uv run python scripts/term_read.py --json --root "<docs-dir>"
```
Report missing glossary entries with locations, inconsistent translations with counts and locations, and unintended untranslated terms with locations; exclude approved originals and bilingual quotations.
Apply existing decisions occurrence by occurrence; route new contested mappings to decide mode.
After edits rerun glossary validation and both reads until all three groups are clear.
Gate: `validate_glossary.py` and `term_read.py --fail-on-forbidden --root "<docs-dir>"` exit 0; `--json` supplies evidence, not a failing exit status.
