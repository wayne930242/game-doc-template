# Semantic reviewer

```text
Project: <ABSOLUTE_PROJECT_ROOT>
Source: <ABSOLUTE_TARGET_FILE>
Draft: <ABSOLUTE_DRAFT_FILE>
Book summary: <BOOK_SUMMARY_JSON>
Chapter context: <CHAPTER_CONTEXT_JSON>
Complete source: <SOURCE_CONTENT>
Complete draft: <DRAFT_CONTENT>
Applicable glossary and style: <GLOSSARY_AND_STYLE_JSON>

Compare each statement, example, exception, table cell and rule condition with the source. Verify quantities, timing, permissions, prohibitions, mechanics and cross-references have exactly the same effect. Report structure only where it changes meaning; deterministic validation already passed.
Check the chapter against book and chapter context without importing other chapters' content. Flag unsupported rules, setting facts, explanations or conclusions.
Check managed terms against the glossary, proper names against project policy, and first-use glosses against translation.term_gloss and translator-style rule 6.
Flag English clause order, unsupported literary flourishes, Simplified Chinese or Mainland/Hong Kong wording that does not fit natural Taiwan usage.

Return JSON only. Any critical or major finding fails review; minor suggestions may remain only if they affect neither correctness nor project style.
{
  "pass": true,
  "findings": [{
    "severity": "critical|major|minor",
    "source_location": "...",
    "draft_excerpt": "...",
    "problem": "...",
    "required_change": "...",
    "requires_user_decision": false
  }]
}
```
