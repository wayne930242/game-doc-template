# Map source headings to physical pages

Read `<SOURCE_PAGES_FILE>`, the accepted topology, `style-decisions.json` (document format and proper nouns), and existing map/tree evidence when available. Write only `<DRAFT_CONFIG_PATH>`; return JSON only.

- Build a `scripts/split_chapters.py` config without asking whether to split. The printed contents decide the pages: one content page per entry, in the order of the book, nested as the contents nest it. Read the contents pages at the front of the book and, when the PDF has bookmarks, `uv run python scripts/pdf_contents.py <pdf>`. Use actual headings, not invented topics.
- Every entry must be findable by its own name in the menu. Never put several entries of the same level under a joined title (「甲、乙與丙」, 「甲 – 丙」), and never leave the first one inside the overview page while its siblings have pages. Sub-entries stay together on the page of the entry they belong to, as its headings, while the whole entry stays under about 4,500 words.
- Items that stand on their own, which a reader looks up one at a time (optional rules, artifacts, monsters, settlements), get a page each when the book gives each its own heading and at least a few paragraphs. Their group opens with the overview table or list of the book, or a short one in its place.
- Never cut a list of abilities, powers, spells or similar rules entries in the middle, however long it is: the whole list is one page with an entry per heading.
- A box, table or picture printed beside another item belongs to the page of its own item.
- Map each heading to its enclosing `<!-- PAGE N -->` marker: print page numbers drift. Cover the full physical range. When an entry starts in the middle of a page, let both files list that page and give the later one `"starts_at": "<the heading as printed>"`; the splitter ends the earlier file there. Otherwise ranges do not overlap.
- Use lowercase ASCII kebab-case slugs, and never repeat a part of the address right below itself (`the-tomb/the-tomb`). Reserve top-level `index`, `404`, `_astro`, `pagefind`; use `book-index` for the book’s index. Subdivide long chapters with nested semantic paths, not generic numbered parts unless those are real headings. An entry too long for one page becomes a group with the name of the entry; its first page keeps that name and the others are named after the headings they start with. Without reliable subheadings, keep one file and report the risk. If no split is needed, use one section and one full-range `index` file.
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
            "pages": [10, 16],
            "starts_at": "Heading as printed on page 10",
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
