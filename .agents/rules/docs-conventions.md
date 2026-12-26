---
paths:
  - "docs/src/content/docs/**/*.{md,mdx}"
---

# Documentation conventions

## Language and punctuation

- Traditional Chinese only, Taiwan usage.
- Full-width punctuation in Chinese prose: ，。、；：「」『』（）. Ellipsis is `……`, never `...`.
- Half-width for numbers, English, code, and dice notation.
- Arabic numerals for dice (2d6), stats, and modifiers; keep source notation exactly (+1, -2, 1d6+3). Chinese numerals for counts in prose: 一個、兩次、三種.

## Frontmatter and headings

- Every page has a Traditional Chinese `title` and `description`.
- The sidebar order comes from the `_meta.yml` files that `split_chapters.py` writes (starlight-auto-sidebar). Add `sidebar.order` only to override that order.
- The frontmatter `title` is the page title, so no body heading (H1 or any other level) repeats it.
- Use H2 for sections and H3 for subsections, and never skip a level (no H2 → H4). Sibling headings have the same level. One exception, taken from the book: small headings that stand before the first larger heading of a page or section keep their smaller size, so they do not look like its equals.
- A stat block, trait box or example stands one level below the section it belongs to, never beside or above it.
- `<!-- src-heading: … -->` on a heading line, or in place of a removed heading, records the source heading. Keep these comments and the line count. After adding or changing headings in a translated `.md` page run `uv run python scripts/heading_levels.py normalize <page>`; `restore --out <dir>` writes copies with the source headings for a line-by-line comparison.

## Links, images, components

- Internal links are absolute from the docs root (`/rules/combat/`), prefixed with `style-decisions.json.deployment.base_path` only when `deployment.target` is `blog` or `github-pages`.
- Write an outside address as `[text](https://…)`, never bare: Markdown makes a link of a bare `www.…` or `https://…` by itself and takes the Chinese after it along. `check_site_links.py` reports those.
- Images live in `docs/src/assets/`, are referenced by relative path (`../../assets/image-name.jpg`), and need descriptive alt text.
- A click enlarges a large image on the same page, with its caption or alt text. Several images in one paragraph stand side by side; an *italic line* right below an image is its caption; `<div class="book-side">` around an image (blank lines inside) floats it beside the text (add `left` for the left side); `<div class="no-zoom">` keeps it from opening.
- An illustration less than half as wide as it is tall goes in `<div class="book-side tall">`, next to the text of its own printed page. Take the side from the book; use the right where a heading or a long list runs past the end of the picture. Cards, diagrams and maps stay centered.
- Tool pages (character sheet, calculators) live in `docs/src/pages/` and are listed in `sidebar_links` of `chapters.json`; never link them from the sidebar by hand.
- Printed page numbers come from `docs/build/book-pages.json`. Never type them into a page; after text edits run `uv run python scripts/page_marks.py --write`. Link to a printed page with `#p60`.
- Asides use `:::note[標題]`, `:::tip`, `:::caution`, `:::danger`. Game examples always render as asides.
- Import card components from `@astrojs/starlight/components`.

## Dice tables

- Use Markdown tables with standard notation (`1d6`, `2d6`), and keep roll ranges contiguous: no gaps and no overlaps.
- When one cell holds several results, give each its own line with a bold number: `**1–2**：……<br>**3–4**：……` (`<br />` in `.mdx`).
