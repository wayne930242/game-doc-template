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


CONFIG_OBJECT_START = re.compile(r"defineConfig\(\s*\{")
# Comments and strings are single tokens, so brackets and names inside them are not counted.
CONFIG_TOKEN = re.compile(
    r"""(?P<comment>//[^\n]*|/\*.*?\*/)
    |(?P<key>(?:\b(?:site|base)\b|'(?:site|base)'|"(?:site|base)")(?=\s*[:,}]))
    |'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`
    |(?P<open>[{(\[])|(?P<close>[})\]])|(?P<comma>,)|\w+|\S""",
    re.DOTALL | re.VERBOSE,
)


def _top_level_keys(config_text: str) -> set[str]:
    """Return which of site/base are keys of the defineConfig object itself, not of nested options."""
    start = CONFIG_OBJECT_START.search(config_text)
    keys: set[str] = set()
    if not start:
        return keys
    depth, at_key = 1, True
    for token in CONFIG_TOKEN.finditer(config_text, start.end()):
        if token["comment"]:
            continue
        if token["key"] and depth == 1 and at_key:
            keys.add(token["key"].strip("'\""))
        if token["open"]:
            depth += 1
        elif token["close"]:
            depth -= 1
            if depth == 0:
                break
        at_key = depth == 1 and bool(token["comma"])
    return keys


def update_astro_site_base(config_text: str, style: dict) -> str:
    """Write or remove the generated `site`/`base` keys per style-decisions.json.deployment.

    Only the generated block (tab-indented, single-quoted, right after `defineConfig({`) is
    rewritten. Hand-managed keys get a warning rather than a duplicate or a silent leftover.
    """
    deployment = style.get("deployment", {})
    target = deployment.get("target")
    hand_managed = _top_level_keys(SITE_BASE_PATTERN.sub(r"\1", config_text, count=1))

    if target not in SUBPATH_TARGETS:
        if hand_managed:
            print(
                "⚠ deployment.target 不是子路徑部署，但 astro.config.mjs 仍含非產生格式的 site/base 設定，"
                "無法自動移除；若為先前部署殘留請手動刪除",
                file=sys.stderr,
            )
        return SITE_BASE_PATTERN.sub(r"\1", config_text, count=1)

    base_path = deployment_base_path(style)
    if not base_path:
        print(f"⚠ deployment.target={target} 但 base_path 未設定，略過 site/base 寫入", file=sys.stderr)
        return config_text
    if not SITE_BASE_PATTERN.search(config_text):
        print("⚠ 在 astro.config.mjs 找不到 defineConfig({ 插入點，略過 site/base 寫入", file=sys.stderr)
        return config_text
    if "base" in hand_managed:
        print(
            "⚠ astro.config.mjs 已含非產生格式的 base 設定，為避免重複鍵不自動改寫；"
            "請移除該設定後重新執行 generate_nav.py",
            file=sys.stderr,
        )
        return config_text

    lines = f"\tbase: '{base_path}',\n"
    # A hand-managed site (such as a custom domain) stays; base does not depend on it.
    if target == "github-pages" and "site" not in hand_managed:
        site_url = _github_pages_site_url(style.get("repository", {}).get("url", ""))
        if site_url:
            lines = f"\tsite: '{site_url}',\n{lines}"
        else:
            print(
                "⚠ repository.url 未設定或不是 github.com 網址，無法推導 GitHub Pages site 網址，"
                "只寫入 base（請先執行 style_decisions.py set-repository --url）",
                file=sys.stderr,
            )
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
