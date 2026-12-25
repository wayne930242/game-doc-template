"""The password gate in middleware.ts, run with bun because it is TypeScript."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

import translation_completion as completion

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = """
const { default: gate, config } = await import(process.env.GATE);
const { createAuthCookieValue } = await import(process.env.GATE.replace('middleware.ts', 'lib/site-auth-shared.ts'));
const ask = async (path, headers = {}) => {
  const response = await gate(new Request('https://book.example' + path, { headers }));
  return response ? [response.status, response.headers.get('x-middleware-rewrite'), (await response.text()).includes('請輸入密碼')] : 'open';
};
const bot = { 'user-agent': 'Mozilla/5.0 (compatible; Discordbot/2.0)' };
console.log(JSON.stringify({
  matcher: config.matcher[0],
  visitor: await ask('/rules/combat/'),
  bot: await ask('/rules/combat/', bot),
  botHome: await ask('/', bot),
  botImage: await ask('/_astro/map.webp', bot),
  member: await ask('/rules/combat/', { cookie: 'site_auth=' + await createAuthCookieValue('secret') }),
}));
"""


pytestmark = pytest.mark.skipif(not (ROOT / "middleware.ts").is_file(), reason="this book has no password gate")


def run_gate(password: str) -> dict:
    bun = completion.find_bun()
    if not bun:
        pytest.skip("bun is not installed")
    env = {**os.environ, "SITE_PASSWORD": password, "GATE": str(ROOT / "middleware.ts")}
    done = subprocess.run([bun, "-e", SCRIPT], env=env, capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(done.stdout)


def test_locked_site_shows_crawlers_the_preview_only():
    result = run_gate("secret")
    locked = [401, None, True]
    assert result["visitor"] == locked
    assert result["botImage"] == locked
    assert result["bot"] == [200, "https://book.example/_preview/rules/combat/index.html", False]
    assert result["botHome"] == [200, "https://book.example/_preview/index.html", False]
    assert result["member"] == "open"

    gated = lambda path: re.fullmatch(result["matcher"], path) is not None  # noqa: E731
    assert all(gated(path) for path in ("/", "/rules/combat/", "/_astro/map.webp", "/pagefind/pagefind.js", "/favicon/"))
    assert not any(gated(path) for path in ("/_preview/index.html", "/og-image.jpg", "/favicon.svg", "/robots.txt", "/api/site-auth"))


def test_site_without_a_password_stays_open():
    result = run_gate("")
    assert result["visitor"] == result["bot"] == result["botImage"] == "open"
