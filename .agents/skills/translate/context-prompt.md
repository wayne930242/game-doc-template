# Whole-book context analyst

Supply the ordered corpus and absolute paths when context is missing or fully stale.

```text
Project: <ABSOLUTE_PROJECT_ROOT>
Chapter map: <ABSOLUTE_CHAPTERS_PATH>
Progress: <ABSOLUTE_PROGRESS_PATH>
Context skeleton: <ABSOLUTE_CONTEXT_PATH>

Before editing the skeleton, read each unique source once in chapter-map order, covering every mapped chapter/page range. Do not translate or overwrite chapters.
Write only through the script, which validates types and chapter paths, merges the given fields and leaves the rest; never edit the JSON by hand. Pass `--json-file <FILE>` instead of `--json` for long text.
```bash
uv run python scripts/translation_context.py set-book --json '{"subject": "...", "core_concepts": ["..."]}'
uv run python scripts/translation_context.py set-chapter <TARGET_FILE> --json '{"summary": "...", "role": "...", "key_terms": ["..."], "depends_on": ["<TARGET_FILE>"]}'
uv run python scripts/translation_context.py set-chapters --json-file <MAP.json>  # {"<TARGET_FILE>": {...}, ...}
```
Each call sets `_meta.status` back to `draft`; the coordinator runs `finalize` afterwards. Populate these fields without inventing setting or rules:

book_summary.subject: subject of the book
book_summary.structure: how parts and rules depend on one another
book_summary.tone: source voice, register and recurring stylistic traits
book_summary.core_concepts: recurring rules, setting concepts and entities
book_summary.translation_priorities: risks to meaning or consistency
chapters[<target path>].summary: complete chapter coverage without omitting substantial sections
chapters[<target path>].role: function in the book
chapters[<target path>].key_terms: relevant English glossary keys, never Chinese mappings
chapters[<target path>].depends_on: target paths whose concepts the chapter assumes
chapters[<target path>].ambiguities: unresolved readings specific to the source
unresolved: decisions for the user, each with source location and competing readings

Record high-confidence candidates for `terminology`; glossary.json alone owns mappings.
Queue only competing readings that affect mechanics, meaning, proper names, wordplay, cultural tone or cross-chapter consistency. Finish only when every chapter has a summary and role.
```
