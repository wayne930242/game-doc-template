"""How pages are divided and named: uv run pytest scripts/tests/test_check_menu.py."""

from __future__ import annotations

from pathlib import Path

import pytest

import check_menu
from page_moves import Page


@pytest.mark.parametrize("title, joined", [
    ("武器～護甲", True), ("A ~ C", True), ("1～3 級", False), ("第一～三章", False), ("武器", False),
])
def test_joined_titles(title: str, joined: bool) -> None:
    assert check_menu.joins_entries(title) is joined


def test_skipped_numbers() -> None:
    assert check_menu.skipped_numbers(["場景 1：開場", "場景 2：酒館", "場景 4：逃亡", "附錄"]) == ["場景3"]
    assert check_menu.skipped_numbers(["第九章 冬", "第十一章 春", "第十二章 夏"]) == ["第10章"]
    assert check_menu.skipped_numbers(["4. 前室", "5. 墓室"]) == []
    assert check_menu.skipped_numbers(["第 3 級法術", "2077 年"]) == []


def test_repeated_parts_side_by_side_are_errors_and_further_down_reminders() -> None:
    page = Page("頁", [])
    errors, reminders = check_menu.check({"/a/a/x/": page, "/a/a/y/": page, "/b/c/b/": page}, {"/a/a/": "甲"})
    assert errors == ["/a/a/：網址裡的 a 重複了"]
    assert "/b/c/b/：網址裡的 b 重複了" in reminders


def test_a_short_divided_chapter_is_a_reminder() -> None:
    short, long = Page("頁", ["short text"]), Page("頁", ["字" * 7000])
    labels = {"/rules/": "規則", "/gear/": "裝備"}
    _, reminders = check_menu.check({"/rules/a/": short, "/rules/b/": short, "/gear/a/": short, "/gear/b/": long}, labels)
    assert len(reminders) == 1 and "「規則」分成 2 頁" in reminders[0]


def test_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "docs/src/content/docs/rules/combat"
    folder.mkdir(parents=True)
    (folder / "_meta.yml").write_text("label: 攻擊～防禦\norder: 1\n", encoding="utf-8")
    (folder / "scenes.md").write_text("---\ntitle: 場景\n---\n\n## 場景 1\n\n## **場景 3**\n", encoding="utf-8")
    assert check_menu.main(["rules"], tmp_path) == 1
    out = capsys.readouterr().out
    assert "/rules/combat/：選單名稱「攻擊～防禦」" in out and "頁內標題跳過了場景2" in out
    assert check_menu.main(["other"], tmp_path) == 0
