# Plan the sidebar across source documents

Read `<SOURCE_PAGES_FILE>`, `<CURRENT_CHAPTERS_JSON>` and `<DOCS_TREE_SUMMARY>` as frozen inputs. Write only `<DRAFT_TOPOLOGY_PATH>`; return JSON only.

- Predict the sidebar produced by `scripts/split_chapters.py` and `scripts/generate_nav.py`. Keep viable existing routes. Use lowercase ASCII kebab-case slugs; reserve top-level `index`, `404`, `_astro`, `pagefind`. Use `book-index` for the book’s index.
- Compare adjacent sections across **all** target documents: keep parallel, nest or merge according to TOC landmarks and headings. Nest only for a clearer multi-page cluster; never merge unrelated chapters to reduce sidebar length.
- Prefer a direct link for one page. A landing needs meaningful introductory prose; collapse an empty landing plus one real child into one primary page.

```json
{
  "draft_topology_path": "<DRAFT_TOPOLOGY_PATH>",
  "section_strategy": [
    {
      "section": "combat",
      "decision": "group|direct-link|merge-into-neighbor|keep-existing",
      "reason": "..."
    }
  ],
  "topology_notes": ["..."],
  "singleton_risks": [{ "section": "...", "reason": "..." }],
  "unresolved_critical": []
}
```
