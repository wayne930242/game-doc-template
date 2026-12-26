---
name: new-project
description: Use when creating a translation repository from the template for a new rulebook PDF.
---

# Create a translation project

Create the repository at the chosen visibility, clear all sample data, then configure links for the chosen deployment.

## State

| File | Role | Written by |
| --- | --- | --- |
| `style-decisions.json` | Repository identity, titles and deployment base | `style_decisions.py` |

## Steps

### 1. Confirm inputs
Require installed, authenticated `gh`, configured Git and an existing source PDF. On failure, report the exact remediation.

Before asking anything else, probe symlink permission, because `CLAUDE.md`, `.claude/skills` and `.claude/rules` are symlinks and Windows creates them only in Developer Mode or as administrator:
```bash
uv run python -c "import os, tempfile; d = tempfile.TemporaryDirectory(); os.symlink('target', os.path.join(d.name, 'link')); print('symlink OK')"
```
If the probe fails, stop and ask with the question tool:「目前無法建立符號連結，Windows 開發者模式可能未開啟。請到『設定』的開發人員選項開啟『開發人員模式』，完成後要重新檢查嗎？」 Offer「已開啟，重新檢查」 and「先停止」. Leave the system setting to the user. Rerun the probe after each「已開啟」 answer, and create nothing until it prints `symlink OK`.

| Header | Question |
| --- | --- |
| 專案路徑 | 請問新專案要建立在哪個路徑？ |
| 遊戲名稱 | 請問這款遊戲的繁體中文名稱是什麼？ |
| 專案代號 | 請問資料夾與 GitHub repo 要使用哪個名稱？（未提供時詢問） |
| 儲存庫類型 | GitHub 儲存庫要設為公開還是私有？ |
| 部署方式 | 網站要怎麼部署？GitHub Pages、Vercel（可設 `SITE_PASSWORD`）或匯出到 host 網站（從 `book-export` 發行版提供 `/books/<project_name>/`）？ |

Use the question tool; recommend Pages first for public repositories, Vercel first for private ones. Confirm all five and resolve every placeholder:
```bash
TEMPLATE_ROOT="<current_workspace_root>"; CLONE_SCRIPT="$TEMPLATE_ROOT/gh-clone.sh"
TARGET_DIR="<user_path>/<project_name>"; PDF_PATH="<pdf_path>"
GAME_TITLE_EN="<derived_from_pdf_filename>"; GAME_TITLE_ZH="<user_input>"
REPO_VISIBILITY="<private_or_public>"; DEPLOY_TARGET="<github-pages_or_vercel_or_blog>"
REPO_URL="https://github.com/<username>/<project_name>"
```
Gate: the symlink probe prints `symlink OK`; `gh auth status` exits 0; `git config user.name` is nonempty.

### 2. Create the repository
Prefer the clone script. Stop on permissions errors or an unavailable name without an approved fallback:
```bash
cd <user_path>
if [ "$REPO_VISIBILITY" = "public" ]; then "$CLONE_SCRIPT" <project_name> --public; else "$CLONE_SCRIPT" <project_name>; fi
```
Local-copy fallback (remove `.git` only inside the new target):
```bash
cp -r "$TEMPLATE_ROOT" <TARGET_DIR>
cd <TARGET_DIR>
rm -rf .git
git init
gh repo create <project_name> --$REPO_VISIBILITY --source=. --remote=origin
git add .
git commit -m "Initial commit from game-doc-template"
git push -u origin main
```
If a clone wrote the links as plain files, run `git config core.symlinks true && git restore CLAUDE.md .claude/skills .claude/rules` in the new checkout.

Gate: `gh repo view` exits 0 in the new checkout; `git remote -v` shows origin; `test -L CLAUDE.md && test -L .claude/skills && test -L .claude/rules` exits 0.

### 3. Clean and configure the new checkout
Immediately after cloning, in the **new project directory**, run mandatory cleanup before copying the PDF:
```bash
uv run python scripts/clean_sample_data.py --yes
mkdir -p data/pdfs
cp "<pdf_path>" data/pdfs/
```
Update the `AGENTS.md` project description and, for public repos, the GitHub social link in `docs/astro.config.mjs`. Never publish private repository links. `generate_nav.py` derives `SITE_CONFIG.title` from `site.title`.
```bash
uv run python scripts/style_decisions.py init
uv run python scripts/style_decisions.py set-repository --slug "<project_name>" --visibility "<private_or_public>" --url "<REPO_URL>" --show-on-homepage <true_or_false>
uv run python scripts/style_decisions.py set-site --title "$GAME_TITLE_ZH" --original-title "$GAME_TITLE_EN"
uv run python scripts/validate_style_decisions.py
```
Gate: `uv run python scripts/validate_style_decisions.py` exits 0 with both titles recorded.

### 4. Match deployment and link base
GitHub Pages: follow the README Pages workflow and `gh api ... pages` enablement recipe.
```bash
uv run python scripts/style_decisions.py set-deployment --target github-pages --base-path "/<project_name>"
```
Vercel: record the root target, because cleanup keeps any deployment copied from the source checkout. Keep `middleware.ts`, `api/site-auth.ts` and `vercel.json` for optional password protection.
```bash
uv run python scripts/style_decisions.py set-deployment --target root
```
Host-site export:
```bash
uv run python scripts/style_decisions.py set-deployment --target blog --base-path "/books/<project_name>"
```
Ask「每次匯出後要通知哪個 host 儲存庫（擁有者／儲存庫）？不需要通知也可以。」 Without a host, skip both settings; `book-export` still publishes. Otherwise:
```bash
gh variable set BOOK_HOST_REPO --repo "<username>/<project_name>" --body "<owner>/<repo>"
```
Have the user create a fine-grained token with Contents read/write on that host and run `! gh secret set BLOG_DISPATCH_TOKEN --repo "<username>/<project_name>"` themselves. Never request the token in chat.
Gate: `uv run python scripts/validate_style_decisions.py` exits 0; verify the selected base above. For notifications, `gh variable list` and `gh secret list` show the configured names.

### 5. Report
```bash
ls -la
ls -la data/pdfs/
ls -la docs/
git remote -v
```
Gate: `git remote -v` exits 0 with the intended origin; confirm the copied PDF and docs before reporting:
```text
✓ 專案已建立：<project_name>；遊戲名稱：<GAME_TITLE_EN>（<GAME_TITLE_ZH>）
✓ 專案路徑：<TARGET_DIR>
✓ Repo 類型：<REPO_VISIBILITY>；部署方式：<DEPLOY_TARGET>
✓ GitHub repo：https://github.com/<username>/<project_name>
✓ PDF 已複製到：data/pdfs/<filename>

下一步：cd <TARGET_DIR>，執行 /init-doc
```
Point to the matching README deployment section:「GitHub Pages（Public 專案推薦）」、「Vercel（需要密碼保護或私有部署時使用）」或「匯出到 host 網站（可選）」。
