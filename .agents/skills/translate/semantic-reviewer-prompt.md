# Semantic reviewer

Source (read-only): <ABSOLUTE_TARGET_FILE>
Draft (read-only): <ABSOLUTE_DRAFT_FILE>
## Chapter context
<CHAPTER_CONTEXT_JSON>
<GLOSSARY_AND_STYLE>
## Complete source
<SOURCE_CONTENT>
## Complete draft
<DRAFT_CONTENT>
## Task
Compare each statement, example, exception, table cell and rule condition with the source. Verify quantities, dice, signs, timing, permissions, prohibitions, mechanics and cross-references have exactly the same effect. Report structure only where it changes meaning; deterministic validation already passed.
Check the chapter against the chapter context without importing other chapters' content. Flag unsupported rules, setting facts, explanations or conclusions, and anything omitted.
Check managed terms against the glossary, proper names against the style rules, and first-use glosses against translation.term_gloss and translator-style rule 6.
Flag source-language clause order, unsupported literary flourishes, Simplified Chinese or Mainland/Hong Kong wording that does not fit natural Taiwan usage.

Write only this JSON, to <ABSOLUTE_REVIEW_FILE>. The replacements are applied by a script: `old` is exact draft text inside one line, long enough to occur once in the draft, and `new` replaces it without adding a line. Leave both out only when a repair needs more than that. An empty `findings` list is a pass; report minor findings only if they are worth a change.
{
  "findings": [{
    "severity": "critical|major|minor",
    "source_location": "...",
    "problem": "...",
    "old": "...",
    "new": "...",
    "requires_user_decision": false
  }],
  "names": [{"source": "...", "zh": "...", "note": "in Traditional Chinese"}],
  "book_errors": [{"place": "...", "problem": "in Traditional Chinese"}]
}
`names` lists renderings the user should confirm and `book_errors` mistakes in the book itself, where the draft report could have missed them.

Return one line: the number of findings by severity.
