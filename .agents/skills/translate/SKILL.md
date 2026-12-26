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
| `.state/translate/` | Rebuildable drafts, briefs, reports, reviews and manifest | `draft.py`, `wave.py`; workers edit assigned files only |
| `data/source/` | Untranslated copy of every translated page | `draft.py writeback` |
| `data/notes/` | Names to confirm and suspected book errors, for the user | `wave.py finish`; coordinator edits the wording |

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

### 3. Draft a wave
```bash
uv run python scripts/wave.py start --size 3   # or name the pages
```
It marks the next chapters in progress, registers their drafts in book order and writes one brief per chapter: the full source, its context, approved and reference-only terms, style decisions, [translator style](./translator-style.md) and the lines finished pages already translate. Never construct a draft path.
Gate: `wave.py start` exits 0; dispatch one wave together, each worker reading only its brief.
`start` also works while the previous wave is in review, so two waves can overlap; `wave.py status` shows the stage of every open chapter.
When translators return, settle their proposed terms before the next `start`. `terms` leaves out words that the book uses on one page only. Check each line: delete ordinary words, keep what must read the same everywhere, resolve every ⚠️ clash, then add them and refresh the context.
```bash
uv run python scripts/wave.py terms --out .state/translate/terms.tsv
uv run python scripts/term_edit.py --batch .state/translate/terms.tsv --no-cal
uv run python scripts/translation_context.py finalize
```
Isolate failed or ambiguous chapters; group shared-term questions at the wave boundary.
For a chapter too long for one draft, use `draft.py chunk-path` and `writeback` by hand; `wave.py` leaves it alone.

### 4. Validate structure
```bash
uv run python scripts/wave.py review
```
It validates every translated draft and writes a reviewer brief for each sound one. Repair only the reported structure differences and rerun; paragraph counts are compared once the blocks match, so a second run can report a dropped paragraph.
Gate: `wave.py review` exits 0 before the semantic review of the chapters it listed as invalid.

### 5. Review semantics once
Dispatch one reviewer per brief; it writes its findings, with exact replacements, to the path in the brief.
Request a second semantic review only if a repaired issue still needs judgment.

### 6. Write back
```bash
uv run python scripts/wave.py finish
```
For every reviewed chapter it applies the replacements, gives recurring lines one translation (headings that differ are only listed), validates again, keeps the source in `data/source/`, writes the draft back in book order, marks the chapter completed and adds to the lists in `data/notes/`.
Exit 1 means a chapter stayed open: a critical or major finding could not be applied or needs a decision. Repair only those blocks with the refiner or ask the user, then run `wave.py finish --settled <page>`; pause the chapter after one targeted repair and continue independent chapters.
```bash
uv run python scripts/generate_nav.py  # only when navigation metadata changed
```
Update the matching `chapters.json` title/description before regenerating navigation if translated frontmatter changed either value.
At each checkpoint stage only translated chapters, `data/source/`, `data/notes/`, progress, context, glossary/style decisions and changed navigation metadata; commit `progress: X/Y` and continue within scope without asking.

### 7. Verify scope
```bash
uv run python scripts/validate_glossary.py
uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden
```
Gate: both commands exit 0; run `terminology` in check mode, fixing deterministic violations and asking only for real translation decisions.
Report partial scope only; once every entry is completed, run `check-completeness` once and require a pass before the website handoff.
Read `uv run python scripts/recurring_lines.py`; with `--write` it gives the listed lines the most used translation. It never changes a heading: decide yourself whether two names for one source heading are meant.
Then fit the source heading levels to the site rules; hidden comments keep the source headings for later comparison.
```bash
uv run python scripts/heading_levels.py normalize
```
```bash
uv run python scripts/translation_completion.py --json
```
Gate: `translation_completion.py --json` exits 0 (final homepage/navigation, glossary/style/terms/context, production `docs/dist/`, search index); report `final-proofread` as a separate next release step, never auto-run it.
Edit both lists in `data/notes/` for a reader who has not seen the work (merge duplicates, drop trivia) and give them to the user with the report, also when they are empty.
Intent stays with the coordinator: it knows why the book is translated and answers any question about it; translator, reviewer and refiner workers get only the text, its glossary entries and the style rules (the briefs below), and run without project context files (for pi: `pi -p --no-context-files --no-skills`). Never add book, ownership, licensing or publication framing to their briefs.
A worker that declines a passage is not a tool failure: rerun only that passage with another available model, one at a time; if it is still declined, keep the English in the draft with `<!-- untranslated: <reason> -->` before it, list it in the report, and finish the chapter.
Stop on unrecoverable structure/writeback/tool failure or user interruption; ask for rare characters, proper names, puns or cultural adaptations when evidence cannot settle the reading.

## Work units
| Unit | Brief file | Exclusive write path | Returns |
| --- | --- | --- | --- |
| Context | [Context analyst](./context-prompt.md) | Initialized context skeleton | Book/chapter context and unresolved readings |
| Draft | [Translator](./translator-prompt.md) | Registered chapter draft and its report | Path and uncertainties |
| Review | [Semantic reviewer](./semantic-reviewer-prompt.md) | Review file of the draft | Number of findings; details in the file |
| Repair | [Targeted refiner](./targeted-refiner-prompt.md) | Same registered draft | Path, changes and unresolved readings |
