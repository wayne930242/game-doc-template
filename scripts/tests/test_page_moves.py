"""Old addresses lead to where their text is now: uv run pytest scripts/tests/test_page_moves.py."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import page_moves

DOCS = "docs/src/content/docs"
OPENING = "這一章說明戰鬥怎麼進行，每個人輪流行動。"
DAMAGE = "受到傷害時，先減去護甲，再扣掉體力。"
REST = "休息一晚可以恢復全部的體力與意志。"


def write(root: Path, page: str, title: str, body: str) -> None:
    path = root / DOCS / page
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntitle: {title}\ndescription: 說明\n---\n\n{body}\n", encoding="utf-8")


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    write(tmp_path, "index.mdx", "首頁", "歡迎")
    write(tmp_path, "combat/index.md", "戰鬥", OPENING)
    write(tmp_path, "combat/damage.md", "傷害", DAMAGE)
    write(tmp_path, "combat/rest.md", "休息", REST)
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "published")
    return tmp_path


def move(root: Path) -> None:
    """Damage becomes a section of the combat page; rest becomes a page of its own chapter."""
    for page in ("damage.md", "rest.md"):
        (root / DOCS / "combat" / page).unlink()
    write(root, "combat/index.md", "戰鬥", f"{OPENING}\n\n## 傷害\n\n### 護甲\n\n{DAMAGE}")
    write(root, "travel/rest.md", "過夜", f"## 過夜\n\n{REST}")


def redirects(root: Path) -> dict[str, str]:
    return json.loads((root / page_moves.REDIRECTS).read_text(encoding="utf-8"))


def test_addresses() -> None:
    assert [page_moves.route_of(page) for page in ("index.mdx", "rules/index.md", "rules/book-index.md")] == ["/", "/rules/", "/rules/book-index/"]


def test_merged_and_moved_pages_are_found_by_their_text(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    move(root)
    assert page_moves.main(["--since", "HEAD"], root) == 0
    assert "/combat/damage/ → /combat/#傷害" in capsys.readouterr().out
    assert not (root / page_moves.REDIRECTS).exists()
    assert page_moves.main(["--since", "HEAD", "--write"], root) == 0
    assert redirects(root) == {"/combat/damage/": "/combat/#傷害", "/combat/rest/": "/travel/rest/"}


def test_a_second_move_leads_the_first_address_on(root: Path) -> None:
    move(root)
    page_moves.main(["--since", "HEAD", "--write"], root)
    git(root, "add", ".")
    git(root, "commit", "-qm", "second")
    (root / DOCS / "travel/rest.md").unlink()
    write(root, "journey/night.md", "過夜", REST)
    write(root, "combat/damage.md", "傷害", DAMAGE)
    page_moves.main(["--since", "HEAD", "--write"], root)
    assert redirects(root) == {"/combat/rest/": "/journey/night/", "/travel/rest/": "/journey/night/"}


def test_a_page_whose_text_is_gone_is_named_by_hand(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (root / DOCS / "combat/rest.md").unlink()
    assert page_moves.main(["--since", "HEAD", "--write"], root) == 1
    assert "/combat/rest/：找不到新的位置" in capsys.readouterr().out
    assert page_moves.main(["--since", "HEAD", "--set", "combat/rest", "combat#傷害", "--write"], root) == 0
    assert redirects(root) == {"/combat/rest/": "/combat/#傷害"}


def test_a_redirect_whose_page_vanished_is_kept_and_reported(root: Path) -> None:
    page_moves.write_redirects(root, {"/old/": "/gone/"})
    assert page_moves.main(["--write"], root) == 1
    assert redirects(root) == {"/old/": "/gone/"}


def test_unknown_commit(root: Path) -> None:
    assert page_moves.main(["--since", "nope"], root) == 2
