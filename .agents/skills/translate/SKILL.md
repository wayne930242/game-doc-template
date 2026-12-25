---
name: translate
description: Use when translating a rulebook chapter, matching files, the next wave, or the whole book into Traditional Chinese.
---

# Translate
Translate complete chapters, never summaries, against a shared reading of the whole book.

## State
| File | Role | Written by |
| --- | --- | --- |
| `data/translation-context.json` | Book and chapter context; no term mappings | `translation_context.py` with context analyst |
| `glossary.json` | Authoritative term mappings | `term_edit.py` |
| `style-decisions.json` | Approved translation and presentation decisions | `style_decisions.py` |
| `chapters.json` | Chapter map and navigation metadata | Coordinator at checkpoint |
| `data/translation-progress.json` | Chapter order and status | `progress_edit.py` |
| `.state/translate/` | Rebuildable drafts and manifest | `draft.py`; workers edit assigned drafts only |

## Steps
### 1. Resolve scope
Require `chapters.json`, `glossary.json`, and `style-decisions.json`; create progress if absent.
Process only matching entries for a file or pattern, one pending wave for `next`, or every pending wave for `all` or no arguments, without a confirmation pause.
```bash
uv run python scripts/progress_edit.py --create-if-missing
uv run python scripts/progress_read.py --next 3 --json
```
Gate: `progress_read.py` exits 0; select `in_progress` before `not_started`, in chapter order within each status.

### 2. Prepare whole-book context
```bash
uv run python scripts/translation_context.py status --json
```
For missing context or `full_refresh_required`, initialize, then have the context analyst cover every unique source in chapter order before drafting.
```bash
uv run python scripts/translation_context.py init
```
Run candidates once across the complete corpus after initialization; for `decision_refresh_required`, keep summaries, reconcile glossary/style decisions, and rerun candidates only if glossary content changed.
```bash
uv run python scripts/term_generate.py --min-frequency 2
uv run python scripts/term_cal_batch.py
uv run python scripts/validate_glossary.py
```
Use `terminology` for direct mappings; group user questions only for competing readings affecting mechanics, meaning, names, wordplay, cultural tone, or cross-chapter consistency.
Persist answers in the glossary and clear resolved context items; finalize new or refreshed context only after every chapter has a summary and role and no ambiguity remains.
```bash
uv run python scripts/translation_context.py finalize
```
For `ready`, reuse context without rereading the corpus; run both guards on every invocation.
```bash
uv run python scripts/validate_glossary.py
uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden
```
Gate: `translation_context.py status --json` reports `ready` and both guards exit 0.

### 3. Draft up to three ready chapters
In chapter order mark **all** wave entries in progress, then register **all** paths sequentially in the same order; never construct a draft path.
```bash
uv run python scripts/progress_edit.py --file <TARGET_FILE> --status in_progress
uv run python scripts/draft.py --skill translate path <TARGET_FILE>
```
Gate: `draft.py --skill translate path <TARGET_FILE>` exits 0 for each draft before fan-out.
Render the translator prompt with the full chapter, its context, matching approved and reference-only entries, style decisions and [translator style](./translator-style.md).
```bash
uv run python scripts/translate_brief.py <TARGET_FILE> --draft <DRAFT_FILE> --out <BRIEF_FILE>
```
Gate: `translate_brief.py` exits 0 for each chapter; dispatch one wave together, each worker reading only its brief.
Collect every return before changing shared state; isolate failed or ambiguous chapters, grouping shared-term questions at the wave boundary before validating affected drafts.

### 4. Validate structure
```bash
uv run python scripts/validate_translation_structure.py <ABSOLUTE_SOURCE_PATH> <ABSOLUTE_DRAFT_PATH> --json
```
Repair only reported structure differences and rerun; the validator compares paragraph counts once the blocks match, so a second run can report a dropped paragraph; independent chapters may validate and review concurrently.
Gate: `validate_translation_structure.py` exits 0 before semantic review.

### 5. Review semantics once
Dispatch one reviewer per validated draft; accept a pass or resolve every finding with direct source evidence.
On failure refine only reported blocks and rerun step 4; request a second semantic review only if a repaired issue still needs judgment.
Pause the affected chapter for genuine source/term ambiguity or an unresolved issue after one targeted repair; continue independent chapters.

### 6. Write back in chapter order
Once wave work settles, write each reviewed draft back **before** marking it complete.
```bash
uv run python scripts/draft.py --skill translate writeback <TARGET_FILE>
```
Gate: `draft.py --skill translate writeback <TARGET_FILE>` exits 0; on failure leave that file `in_progress` and skip its completion bookkeeping.
```bash
uv run python scripts/progress_edit.py --file <TARGET_FILE> --status completed
uv run python scripts/generate_nav.py  # only when navigation metadata changed
```
Update the matching `chapters.json` title/description before regenerating navigation if translated frontmatter changed either value.
At each checkpoint stage only translated chapters, progress, context, glossary/style decisions and changed navigation metadata; commit `progress: X/Y` and continue within scope without asking.

### 7. Verify scope
```bash
uv run python scripts/validate_glossary.py
uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden
```
Gate: both commands exit 0; run `terminology` in check mode, fixing deterministic violations and asking only for real translation decisions.
Report partial scope only; once every entry is completed, run `check-completeness` once and require a pass before the website handoff.
Then fit the source heading levels to the site rules; hidden comments keep the source headings for later comparison.
```bash
uv run python scripts/heading_levels.py normalize
```
```bash
uv run python scripts/translation_completion.py --json
```
Gate: `translation_completion.py --json` exits 0 (final homepage/navigation, glossary/style/terms/context, production `docs/dist/`, search index); report `final-proofread` as a separate next release step, never auto-run it.
Intent stays with the coordinator: it knows why the book is translated and answers any question about it; translator, reviewer and refiner workers get only the text, its glossary entries and the style rules (the briefs below), and run without project context files (for pi: `pi -p --no-context-files --no-skills`). Never add book, ownership, licensing or publication framing to their briefs.
A worker that declines a passage is not a tool failure: rerun only that passage with another available model, one at a time; if it is still declined, keep the English in the draft with `<!-- untranslated: <reason> -->` before it, list it in the report, and finish the chapter.
Stop on unrecoverable structure/writeback/tool failure or user interruption; ask for rare characters, proper names, puns or cultural adaptations when evidence cannot settle the reading.

## Work units
| Unit | Brief file | Exclusive write path | Returns |
| --- | --- | --- | --- |
| Context | [Context analyst](./context-prompt.md) | Initialized context skeleton | Book/chapter context and unresolved readings |
| Draft | [Translator](./translator-prompt.md) | Registered chapter draft | Path and uncertainties |
| Review | [Semantic reviewer](./semantic-reviewer-prompt.md) | None | Verdict and located findings |
| Repair | [Targeted refiner](./targeted-refiner-prompt.md) | Same registered draft | Path, changes and unresolved readings |
