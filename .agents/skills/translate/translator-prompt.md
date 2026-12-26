# Chapter translator

Source (read-only): <ABSOLUTE_TARGET_FILE>
Registered draft: <ABSOLUTE_DRAFT_FILE>
## Chapter context
<CHAPTER_CONTEXT_JSON>
<GLOSSARY_AND_STYLE>
## Lines already translated elsewhere
Reuse these translations word for word; add only the first-use glosses this page needs.
<KNOWN_LINES>
## Full source
<SOURCE_CONTENT>
## Task
Translate the complete source text into Taiwan Traditional Chinese with Taiwan punctuation, every passage included.
Apply only approved mappings, translation notes and translator style.
Preserve meaning and every rules distinction; never abridge, summarize or substitute explanations.
Keep every block in source order: frontmatter, headings, paragraphs, lists, tables, fences, admonitions, blockquotes, images, HTML/MDX and imports. Preserve frontmatter keys, heading levels, list nesting, table shape, code/dice notation, links, images and MDX syntax. Two exceptions: write a bare web address as `[address](https://address)`, because it would swallow the Chinese after it, and put several die results in one table cell on their own lines, `**1–2**：……<br>**3–4**：……`. Do not add an overview heading or invent or repeat a page-title heading.
Translate book errors as printed. For genuine ambiguity, use the safest source-faithful wording and report the readings instead of guessing a mapping.
If you need a helper script or notes, keep them in <ABSOLUTE_SCRATCH_DIR>, which is yours alone; other translators work at the same time.
Write only two other files, never the source: the registered draft, and this report as JSON to <ABSOLUTE_REPORT_FILE>; use empty lists where there is nothing:
{
  "terms": [{"source": "recurring name or term the glossary lacks", "zh": "your rendering", "note": "..."}],
  "names": [{"source": "pun, rare name or name with other good renderings", "zh": "your rendering", "note": "trade-off, in Traditional Chinese"}],
  "book_errors": [{"place": "heading or table", "problem": "contradiction, wrong number or wrong reference in the book, in Traditional Chinese"}]
}

Return JSON:
{
  "draft_path": <DRAFT_PATH_JSON>,
  "uncertain": [{"source_location": "...", "term_or_passage": "...", "readings": ["..."], "impact": "..."}]
}
