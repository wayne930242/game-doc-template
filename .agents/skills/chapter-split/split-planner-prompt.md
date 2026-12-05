# Map source headings to physical pages

Read `<SOURCE_PAGES_FILE>`, the accepted topology, `style-decisions.json` (document format and proper nouns), and existing map/tree evidence when available. Write only `<DRAFT_CONFIG_PATH>`; return JSON only.

- Build a `scripts/split_chapters.py` config without asking whether to split. Preserve source TOC order and cross-document balance; use actual headings, not invented topics. Map each heading to its enclosing `<!-- PAGE N -->` marker: print page numbers drift. Cover the full physical range with contiguous, non-overlapping ranges.
- Use lowercase ASCII kebab-case slugs. Reserve top-level `index`, `404`, `_astro`, `pagefind`; use `book-index` for the book’s index. Subdivide long chapters with nested semantic paths, not generic numbered parts unless those are real headings. Without reliable subheadings, keep one file and report the risk. If no split is needed, use one section and one full-range `index` file.
- Use a section `index` for ≥150 words of introduction before the first subsection or a necessary navigation overview. Omit title-only or nearly empty (<100 words) landings: map the first subsection directly. Collapse a thin landing plus one child into a primary page; singletons become direct links.
- Inspect both sides of **every** boundary for continuing numbered or lettered tables/lists. A next file opening at item 91 signals a cut. Extend the earlier range to include the entire table even above target size; failing that, move the whole table into the later file. If neither works, put the table name, orphaned item range, chosen boundary and reason in `risk_notes`.

```json
{
  "draft_config_path": "<DRAFT_CONFIG_PATH>",
  "chapters_config": {
    "source": "<SOURCE_PAGES_FILE>",
    "output_dir": "docs/src/content/docs",
    "chapters": {
      "section-slug": {
        "title": "...",
        "order": 1,
        "files": {
          "index": {
            "title": "...",
            "description": "...",
            "pages": [1, 10],
            "order": 0
          },
          "subtopic-slug/detail-slug": {
            "title": "...",
            "description": "...",
            "pages": [11, 16],
            "order": 1
          }
        }
      }
    }
  },
  "planning_notes": ["..."],
  "toc_evidence": [{ "toc_item": "...", "start_page": 1, "end_page": 10 }],
  "risk_notes": ["..."]
}
```
