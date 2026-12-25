# Rebalance the TOC draft

Read `<SOURCE_PAGES_FILE>` and the TOC planner’s returned config JSON. Write only `<DRAFT_CONFIG_PATH>` after that planner returns. Preserve `scripts/split_chapters.py` compatibility; return JSON only, without asking whether to split.

- The entries of the printed contents outrank word targets: keep one page per entry, whatever its length between 300 and 4,500 words. Split an entry only above 4,500 words, at its own headings, largest first, into a group with the name of the entry. Without trustworthy subordinate headings, retain an oversized file and record why in `exceptions` or `unresolved_critical`.
- Below about 300 words, move an entry onto the page of the entry it belongs to, as a heading. When all sub-entries of one entry together stay under 1,500 words, they share its page. Never join siblings under a combined title, and never hide only the first of several siblings in the overview. Collapse a thin landing plus one child; a one-page section should be a direct link.
- Keep every `starts_at`; when you move a boundary to a heading in the middle of a page, both files list that page and the later one gets `starts_at`.
- Promote merged nested paths to their parent slug. For subdivisions keep nested semantic paths (`equipment/armor`); numbered titles or slugs are valid only for actual numbered source headings.
- Recheck **every** boundary you move for tables/lists that continue across it: keep the whole table in the earlier file even above target size; failing that, move it whole into the later file. If neither works, record the table name, orphaned item range, chosen boundary and reason in `risk_notes`. Carry the TOC planner's `risk_notes` forward verbatim and append yours.

```json
{
  "draft_config_path": "<DRAFT_CONFIG_PATH>",
  "chapters_config": {
    "source": "<SOURCE_PAGES_FILE>",
    "output_dir": "docs/src/content/docs",
    "chapters": {}
  },
  "wordcount_estimate": [{ "file": "section-slug/subtopic-slug", "words": 1800 }],
  "exceptions": [{ "file": "...", "reason": "TOC constraint" }],
  "risk_notes": [],
  "unresolved_critical": []
}
```
