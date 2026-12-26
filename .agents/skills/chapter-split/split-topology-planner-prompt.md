# Plan the sidebar across source documents

Read `<SOURCE_PAGES_FILE>`, `<CURRENT_CHAPTERS_JSON>` and `<DOCS_TREE_SUMMARY>` as frozen inputs. Write only `<DRAFT_TOPOLOGY_PATH>`; return JSON only.

- Predict the sidebar produced by `scripts/split_chapters.py` and `scripts/generate_nav.py`. Keep viable existing routes. Use lowercase ASCII kebab-case slugs; reserve top-level `index`, `404`, `_astro`, `pagefind`. Use `book-index` for the book’s index.
- Follow the printed contents of each book: its parts, chapters and entries become the groups and pages of the sidebar, as deep as the contents go. Do not flatten a level to shorten the sidebar (nested groups start closed) and do not invent one. Compare adjacent sections across **all** target documents, and keep parallel chapters of different books parallel. Never merge unrelated chapters.
- With several books, give each its own top-level section. Two short booklets may share one as groups when they belong together.
- Prefer a direct link for one page. A landing needs meaningful introductory prose; collapse an empty landing plus one real child into one primary page. The menu shows a nested group with one page as a link, and calls the first page of a group 「總覽」 when both have the same title.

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
