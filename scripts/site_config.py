"""Deployment path and Astro config updates shared by navigation and export."""

from __future__ import annotations

import re
import sys

SUBPATH_TARGETS = ("blog", "github-pages")


def deployment_base_path(style: dict) -> str:
    deployment = style.get("deployment", {})
    if deployment.get("target") not in SUBPATH_TARGETS:
        return ""
    base_path = (deployment.get("base_path", "") or "").rstrip("/")
    if base_path and not base_path.startswith("/"):
        base_path = f"/{base_path}"
    return base_path


SITE_BASE_PATTERN = re.compile(
    r"(export default defineConfig\(\{\n)(\tsite: '[^']*',\n)?(\tbase: '[^']*',\n)?",
)


def _github_pages_site_url(repo_url: str) -> str | None:
    """Derive https://<user>.github.io from a github.com repo URL, or None if underivable."""
    match = re.search(r"github\.com[:/]([^/]+)/", repo_url)
    return f"https://{match.group(1)}.github.io" if match else None


# site:/base: keys left after removing the generated block, i.e. hand-edited or
# reformatted ones that SITE_BASE_PATTERN cannot see.
FOREIGN_KEY_PATTERN = re.compile(r"^\s*(site|base)\s*:", re.MULTILINE)


def update_astro_site_base(config_text: str, style: dict) -> str:
    """Write or remove the generated `site`/`base` keys per style-decisions.json.deployment.

    Only the generated block (tab-indented, single-quoted, right after `defineConfig({`) is
    rewritten. Hand-managed keys get a warning rather than a duplicate or a silent leftover.
    """
    deployment = style.get("deployment", {})
    target = deployment.get("target")
    stripped = SITE_BASE_PATTERN.sub(r"\1", config_text, count=1)
    foreign_keys = set(FOREIGN_KEY_PATTERN.findall(stripped))

    if target not in SUBPATH_TARGETS:
        if foreign_keys:
            print(
                "⚠ deployment.target 不是子路徑部署，但 astro.config.mjs 仍含非產生格式的 site/base 設定，"
                "無法自動移除；若為先前部署殘留請手動刪除",
                file=sys.stderr,
            )
        return stripped

    base_path = deployment_base_path(style)
    if not base_path:
        print(f"⚠ deployment.target={target} 但 base_path 未設定，略過 site/base 寫入", file=sys.stderr)
        return config_text
    block = {"base": base_path}
    if target == "github-pages":
        site_url = _github_pages_site_url(style.get("repository", {}).get("url", ""))
        if site_url is None:
            print(
                "⚠ repository.url 未設定或不是 github.com 網址，無法推導 GitHub Pages site 網址，"
                "略過 site/base 寫入（請先執行 style_decisions.py set-repository --url）",
                file=sys.stderr,
            )
            return config_text
        block = {"site": site_url, "base": base_path}
    if not SITE_BASE_PATTERN.search(config_text):
        print("⚠ 在 astro.config.mjs 找不到 defineConfig({ 插入點，略過 site/base 寫入", file=sys.stderr)
        return config_text
    if foreign_keys & block.keys():
        print(
            "⚠ astro.config.mjs 已含非產生格式的 site/base 設定，為避免重複鍵不自動改寫；"
            "請移除該設定後重新執行 generate_nav.py",
            file=sys.stderr,
        )
        return config_text
    lines = "".join(f"\t{key}: '{value}',\n" for key, value in block.items())
    return SITE_BASE_PATTERN.sub(lambda match: match.group(1) + lines, config_text, count=1)


SITE_TITLE_PATTERN = re.compile(
    r"^(?P<lead>[\t ]*title:\s*)(?P<quote>['\"])(?:[^\\\n]|\\.)*?(?P=quote),$",
    re.MULTILINE,
)


def update_astro_site_title(config_text: str, style: dict) -> str:
    title = style.get("site", {}).get("title")
    if not title:
        return config_text
    def replace(match: re.Match[str]) -> str:
        quote = match["quote"]
        literal = title.replace("\\", "\\\\").replace(quote, f"\\{quote}")
        return f"{match['lead']}{quote}{literal}{quote},"

    return SITE_TITLE_PATTERN.sub(replace, config_text, count=1)
