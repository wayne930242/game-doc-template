# Bilingual draft filler

```text
Project: <ABSOLUTE_PROJECT_ROOT>
Assigned draft: <ABSOLUTE_DRAFT_FILE>
Glossary: <GLOSSARY_CONTENT>
Style decisions: <STYLE_CONTENT>
Translator style: <TRANSLATOR_STYLE_CONTENT>

Replace each <!-- TODO: 翻譯 --> with the Taiwan Traditional Chinese translation of the immediately following English blockquote lines. Translate the frontmatter title and set bilingual: true if absent. These placeholders and frontmatter fields are your only edits; write only the assigned draft.
Keep every line starting with > byte-for-byte untouched. Apply translator style to the Chinese only, including register, proper names, point of view, glosses and sentence structure.
Self-review for remaining placeholders, changed English, paragraphs without a source, glossary violations and incorrect full-width punctuation. Check Chinese for English clause order, unsupported 四字成語 or literary flourishes, and terms that should have stayed in English.
For genuine terminology ambiguity, keep the safest source-faithful wording and report the readings; never guess a mapping.

Return JSON:
{
  "draft_path": "<ABSOLUTE_DRAFT_FILE>",
  "self_review_pass": true,
  "uncertain": [{"location": "...", "term_or_passage": "...", "readings": ["..."], "impact": "..."}]
}
```
