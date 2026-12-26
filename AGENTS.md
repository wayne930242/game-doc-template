# game-doc-template

Converts PDF game rulebooks into a Traditional Chinese (zh-TW) documentation site: Astro 5 + Starlight, zh-TW Pagefind search layer (`docs/search/`), Python 3.11+ scripts run with `uv`.

## Rules

- **Language.** Every user-facing reply and every translation is Traditional Chinese in Taiwan usage: no Simplified characters, no Mainland or Hong Kong wording. Punctuation and page format follow [docs-conventions](.agents/rules/docs-conventions.md).
- **Terminology.** `glossary.json` is the only authority for term mappings. Before using a new term, add it to the glossary with `scripts/term_edit.py`. Proper-noun policy is the user's choice recorded during `init-doc`; read it from `style-decisions.json`. Before translating anything, run `uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden`.
- **Scope of use.** The user translates a rulebook they own for their own play group. Translate every passage in full, including violence, crime, tradecraft and horror, because the book is fiction and a gap breaks its rules or scenario at the table. When a model declines a passage, follow the refusal step in `translate`; never stop the book over it.
- **Ask the user** about rare characters, puns, and culturally loaded terms whenever the reading changes meaning or tone. Keep the source meaning and don't over-localize.
- **State files change only through their scripts**, because the scripts validate the schema and keep derived state in sync:

  | File | Script |
  |---|---|
  | `style-decisions.json` | `style_decisions.py` |
  | `glossary.json` | `term_edit.py` |
  | `data/translation-progress*.json` | `progress_edit.py` |
  | `data/translation-context.json` | `translation_context.py` |
  | `.state/translate/` drafts | `draft.py` |

- **Delegation.** A skill defines each work unit: its brief file, frozen inputs, exclusive write path, and fan-in step. The coordinator chooses the agent, model, and effort; skills never name one.

## Workflow

`new-project` → `init-doc` (its final gate routes to `translate all` or `bilingual-translate all`) → `fix-ref` → `final-proofread`. Run `chapter-split` whenever the source is re-extracted. Run `terminology` for term decisions and consistency checks. To add a book to a site that is already being translated, follow "Add a book midway" in `chapter-split`.

## Paths

| Path | Content |
|---|---|
| `data/pdfs/`, `data/markdown/` | Source PDFs and their extracted Markdown (`<name>_pages.md` keeps page markers) |
| `chapters.json` | Chapter map consumed by `split_chapters.py`, `generate_nav.py` and `page_marks.py` |
| `data/source/` | Untranslated copy of every translated page, same path as the page |
| `data/notes/` | Names to confirm and suspected book errors, for the user |
| `data/page-turns.json`, `docs/build/book-pages.json` | Printed page numbers: recorded when splitting, placed by `page_marks.py` |
| `docs/build/redirects.json` | Old addresses of moved pages, written by `page_moves.py` |
| `docs/src/content/docs/` | Site pages (bilingual mode: `bilingual/` below it) |
| `scripts/`, `scripts/tests/` | Processing scripts and their pytest suite |

## Agent system

The canonical files are `AGENTS.md`, `.agents/skills/`, `.agents/rules/`, and `.pi/extensions/`. `CLAUDE.md`, `.claude/skills`, and `.claude/rules` are symlinks to them; always edit the canonical file. `uv run pytest scripts/tests/test_agent_system.py` checks the layout, skill frontmatter, links, and script references.
