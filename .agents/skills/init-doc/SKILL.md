---
name: init-doc
description: Use when initializing a rulebook PDF for whole-book translation.
---

# Initialize a rulebook

Prepare the source, site, glossary, chapter map and translation context. Initialization ends with the translation result, not with a ready tracker.

## State

| File | Role | Written by |
| --- | --- | --- |
| `style-decisions.json` | Site and translation choices | `style_decisions.py` |
| `glossary.json` | Approved terminology | `terminology` via glossary scripts |
| `chapters.json` | Publication map | `chapter-split` |
| `data/translation-progress.json` | Chapter queue | `init_create_progress.py` |
| `data/translation-context.json` | Book and chapter context | `translation_context.py` |

## Steps

### 1. Clean and extract
```bash
uv run python scripts/clean_sample_data.py --yes
```
Resolve the PDF under `data/pdfs/` from `$ARGUMENTS`, or ask「來源 PDF 在哪裡？」 Before extraction ask「是否要保留 PDF 內的圖片，並在切分後的 Markdown 文件中保留對應圖片連結？」 Carry `preserve_images` through site setup and chapter splitting. Run only the selected variant:
```bash
uv run python scripts/extract_pdf.py <pdf_path> --include-images
```
```bash
uv run python scripts/extract_pdf.py <pdf_path> --no-include-images
```
Gate: the selected extraction exits 0; `<name>.md` and `<name>_pages.md` under `data/markdown/` are nonempty, as is `images/<name>/` when preserving images. Check cropping, garbled text and truncation; split and re-extract unreadable parts.

### 2. Set document format and translation policy
Show「書本內容概覽」with content types, special structures and suggested components. Ask「版面要用自動、單欄還是雙欄？各類提示框（含遊戲範例）、卡片、分頁、表格與骰表要怎麼用？」 Follow the docs conventions for examples. Confirm the proper-noun policy rather than guessing:「專有名詞要保留原文，還是翻成中文？」 Reuse an existing decision unless the user changes it. Any mode other than `keep_original` makes repeated proper nouns managed glossary terms.
```bash
uv run python scripts/style_decisions.py init
uv run python scripts/style_decisions.py set-document-format \
  --layout-profile "<auto|single-column|double-column>" \
  --aside-note "<note_component>" \
  --aside-tip "<tip_component>" \
  --aside-caution "<caution_component>" \
  --aside-danger "<danger_component>" \
  --cards-usage "<cards_usage_note>" \
  --tabs-usage "<tabs_usage_note>" \
  --tables-convention "<table_note>" \
  --dice-tables-convention "<dice_table_note>"
uv run python scripts/style_decisions.py merge-json \
  --patch '{"proper_nouns": {"mode": "<keep_original|translate>", "reason": "<USER_INPUT>"}}'
uv run python scripts/validate_style_decisions.py
```
請選擇翻譯模式：A. 純中文翻譯：完整翻譯所有內容，僅保留中文；B. 雙語模式：中文翻譯為主，英文原文以 blockquote 附於每段之後。
```bash
uv run python scripts/style_decisions.py set-translation-mode \
  --mode "<full|bilingual>" \
  --reason "使用者在 init-doc 選擇翻譯模式"
```
術語首次出現時，括號內要附哪種語言的原文？A. 來源文本的語言（預設，例：<source_language>）；B. 作品原文語言（來源為譯本時，例：<original_language>）；C. 不附原文。 Record the BCP 47 tag or `none`.
```bash
uv run python scripts/style_decisions.py set-term-gloss --language "<tag|none>"
```
Gate: `uv run python scripts/validate_style_decisions.py` exits 0.

### 3. Configure theme, homepage and translation notes
If preserving images, ask「首頁主圖、背景圖和分享預覽圖要各用哪一張？」 Copy and resize the selections; otherwise skip image assignment. Ask「背景色相、亮度和強調色要用哪些？」 Update `docs/src/styles/custom.css`: layers derive from `--bg-h` and additive dark-mode `--bg-l` (5–16%). Keep `--overlay-opacity` at 0 unless `docs/public/bg.jpg` exists; otherwise it only darkens the page.
```bash
uv run python scripts/style_decisions.py set-theme \
  --mode dark-forced \
  --bg-h "<0-360>" \
  --bg-l "<5%-16%>" \
  --overlay "<0_unless_background_image_used>" \
  --palette "<色票說明>"
```
```bash
uv run python scripts/style_decisions.py set-images --preserve-images <true_or_false>
```
Ask「網站標題、首頁描述（一句）、副標語（一行）與內容簡介（一到兩句）要寫什麼？」
```bash
uv run python scripts/style_decisions.py set-site \
  --title "<USER_INPUT>" \
  --description "<USER_INPUT>" \
  --tagline "<USER_INPUT>" \
  --intro "<USER_INPUT>"
```
Replace the blue globe in `docs/public/favicon.svg` with an icon of this site. Draw three or four candidates from the book (the initial of its logo, a symbol, an object) as simple 32x32 SVG shapes on a filled tile, render them at 16 and 32 pixels on a light and a dark ground, show them together and let the user pick:「分頁圖示要用哪一個？」

The home page lists the books (or chapters), then 「遊戲時常查」, then the tools of `sidebar_links`. For a site with several books save each cover under its top-level slug; the picture must not show the buyer's name or order number:
```bash
uv run python scripts/make_cover.py data/pdfs/<name>.pdf <slug>
```
If `site.original_title` is empty, record the source-language title:
```bash
uv run python scripts/style_decisions.py set-site --original-title "<title>"
```
Preserve the deployment settings from `new-project`.
Ask「版權宣告要寫什麼？製作名單有哪些職務與姓名？致謝有哪些參考對象與說明？哪些區塊要放在首頁？」 Credits are contributors; acknowledgements are people whose work was consulted.
```bash
uv run python scripts/style_decisions.py set-copyright \
  --text "<USER_INPUT>" \
  --show-on-homepage <true_or_false>
uv run python scripts/style_decisions.py set-credits \
  --entry "原作者:..." \
  --entry "翻譯:..." \
  --acknowledgement "名稱:說明" \
  --show-on-homepage <true_or_false>
```
Ask「有哪些翻譯注意事項適用於整本書？哪些只適用於特定文件？」 Record each note with the appropriate scope:
```bash
uv run python scripts/style_decisions.py add-translation-note \
  --key "<short_key>" \
  --topic "<optional_topic>" \
  --note "<USER_INPUT>"
```
```bash
uv run python scripts/style_decisions.py add-translation-note \
  --document-key "<pdf_stem_or_doc_id>" \
  --key "<short_key>" \
  --note "<USER_INPUT>"
```
Gate: `uv run python scripts/validate_style_decisions.py` exits 0.

### 4. Bootstrap terminology
Hand this extraction and the style decisions to `terminology` in bootstrap mode. Start with glossary, index, appendix term lists and playbook/move summary tables. Prefill obvious mappings; ask only about uncertain readings, cultural nuance or ambiguous mechanics. Then generate remaining candidates:
```bash
uv run python scripts/term_generate.py --min-frequency 2
uv run python scripts/term_cal_batch.py
uv run python scripts/validate_glossary.py
uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden
```
Gate: `uv run python scripts/term_read.py --fail-on-missing --fail-on-forbidden` exits 0 after glossary validation; await the handoff before splitting.

### 5. Map chapters and initialize progress
Hand this run’s `_pages.md`, image choice, format and terminology to `chapter-split`. Require `chapters.json`, split pages and regenerated navigation; resolve critical issues before creating the tracker.

Then choose the start button (usually character creation), one line on what each book or section is for, and six to eight pages that players look up during play, such as basic moves, conditions, equipment or opponents. Regenerate the home page; the user can change the choice later.
```bash
uv run python scripts/style_decisions.py set-home \
  --start "創造角色|/<route>/" \
  --section "<slug>:<一句說明>" \
  --common "<標題>|/<route>/|<說明>"
uv run python scripts/generate_nav.py
```
```bash
uv run python scripts/init_create_progress.py --force
```
Gate: `uv run python scripts/init_create_progress.py --force` exits 0; every path-derived chapter ID has its mapped page range and `not_started` status; `_meta` includes `updated`, `total_chapters`, `completed`.

### 6. Build reusable context
```bash
uv run python scripts/translation_context.py init
```
Follow [the context brief](../translate/context-prompt.md): write the book summary and every chapter’s summary, role, dependencies and applicable terms. Reuse extraction and planning findings; read only uncovered sections. Queue genuine ambiguities, resolve them through `terminology`, update the glossary and clear resolved entries before finalizing. Do not translate chapters here.
```bash
uv run python scripts/translation_context.py finalize
uv run python scripts/translation_context.py status --require-ready
```
Gate: `uv run python scripts/translation_context.py status --require-ready` exits 0 with every tracker entry covered and no unresolved ambiguities.

### 7. Dispatch the pending book
```bash
uv run python scripts/init_handoff_gate.py
```
Gate: `uv run python scripts/init_handoff_gate.py` exits 0. Stop on failure, interruption or missing/invalid `translation_mode.mode`. Otherwise dispatch without another confirmation: `full` → `/translate all`; `bilingual` → `/bilingual-translate all`. Wait for its progress, completion checks and final website result; report that result as the outcome.
