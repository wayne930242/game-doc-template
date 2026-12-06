# Chapter translator

Supply only the text to translate and what it needs: the chapter source, its glossary entries and the style rules. Intent stays with the coordinator: no project root, book summary, ownership, licensing or publication wording.

```text
Source: <ABSOLUTE_TARGET_FILE>
Registered draft: <ABSOLUTE_DRAFT_FILE>
Chapter context: <CHAPTER_CONTEXT_JSON>
Full current chapter: <SOURCE_CONTENT>
Applicable glossary: <GLOSSARY_SUBSET_JSON>
Style decisions: <STYLE_CONTENT>
Translator style: <TRANSLATOR_STYLE_CONTENT>

Translate the complete English text into Taiwan Traditional Chinese with Taiwan punctuation, every passage included. Apply exact glossary mappings, translation notes and translator style. Preserve meaning and every rules distinction; never abridge, summarize or substitute explanations.
Keep every block in source order: frontmatter, headings, paragraphs, lists, tables, fences, admonitions, blockquotes, images, HTML/MDX and imports. Preserve frontmatter keys, heading levels, list nesting, table shape, code/dice notation, links, images and MDX syntax. Do not add an overview heading or invent or repeat a page-title heading.
Write only the registered draft, never the source. For genuine ambiguity, use the safest source-faithful wording and report the readings instead of guessing a mapping.

Return JSON:
{
  "draft_path": "<ABSOLUTE_DRAFT_FILE>",
  "uncertain": [{"source_location": "...", "term_or_passage": "...", "readings": ["..."], "impact": "..."}]
}
```
