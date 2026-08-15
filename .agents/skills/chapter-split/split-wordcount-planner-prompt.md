# Rebalance the TOC draft

Read `<SOURCE_PAGES_FILE>` and the TOC planner’s returned config JSON. Write only `<DRAFT_CONFIG_PATH>` after that planner returns. Preserve `scripts/split_chapters.py` compatibility; return JSON only, without asking whether to split.

- Source TOC order and boundaries outrank word targets. Split distinct major topics at TOC headings or source H2s, never H3 or deeper. Without trustworthy subordinate headings, retain an oversized file and record why in `exceptions` or `unresolved_critical`.
- Target 1,200–3,500 words; below 800 or above 4,500 requires an explicit TOC-based reason. Strongly prefer merging adjacent siblings totaling ≤3,500 words. Collapse a thin landing plus one child; a one-page section should be a direct link.
- Promote merged nested paths to their parent slug. For subdivisions keep nested semantic paths (`equipment/armor`); numbered titles or slugs are valid only for actual numbered source headings.
- Recheck **every** boundary you move for tables/lists that continue across it, using the TOC brief's rule: keep the whole table in the earlier file even above target size; failing that, move it whole into the later file. If neither works, record the table name, orphaned item range, chosen boundary and reason in `risk_notes`. Carry the TOC planner's `risk_notes` forward verbatim and append yours.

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
