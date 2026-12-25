"""What compare_pages.py reports, and what it leaves alone."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import compare_pages

SOURCE = """---
title: Rules
---

## Attack

Roll two dice and add 3. A hero of 100 years rolls once.

| Weapon | Damage | Hands |
| --- | --- | --- |
| Sword | 2d6 |  |
| Axe | 1d10 | 2 |

- One
- Two
"""
PAGE = """---
title: 規則
---

## 攻擊

擲 2 顆骰，加 3。一百歲的英雄擲 1 次。

| 武器 | 傷害 | 手 |
| --- | --- | --- |
| 劍 | 2d6 |  |
| 斧 | 1d10 | 2 |

- 一
- 二
"""


def kinds(source: str, page: str) -> list[str]:
    return [str(finding["kind"]) for finding in compare_pages.compare(source, page)]


def test_number_words_and_moved_heading_levels_are_not_reported() -> None:
    page = PAGE.replace("## 攻擊", "### 攻擊 <!-- src-heading: h2 -->")
    assert kinds(SOURCE.replace("|  |", "| 1 |"), page.replace("|  |", "| 1 |")) == []


def test_a_blank_cell_may_be_a_lost_icon() -> None:
    assert kinds(SOURCE, PAGE) == ["blank-cell"]
    form = "| 名稱 | 甲 | 乙 |\n| --- | --- | --- |\n| 力量 |  |  |\n"
    assert compare_pages.blank_cells(form) == []


@pytest.mark.parametrize(("old", "new", "kind", "text"), [
    ("加 3", "加 4", "numbers", "譯文少了 3，譯文多了 4"),
    ("| 斧 | 1d10 | 2 |", "| 斧 | 1d10 | 2 | 3 |", "columns", "原文 3，譯文 4"),
    ("- 二\n", "", "count", "清單項目：原文 2，譯文 1"),
])
def test_differences_are_reported(old: str, new: str, kind: str, text: str) -> None:
    found = [f for f in compare_pages.compare(SOURCE, PAGE.replace(old, new)) if f["kind"] == kind]
    assert found and text in str(found[0]["message"])


def test_cli_reads_the_kept_source(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for name, text in {"docs/src/content/docs/rules.md": PAGE.replace("加 3", "加 5"), "data/source/rules.md": SOURCE}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert compare_pages.main(["--json"], tmp_path) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["compared"] == 1
    assert {finding["kind"] for finding in report["pages"]["rules.md"]} == {"numbers", "blank-cell"}
    assert compare_pages.main(["no/such"], tmp_path) == 2
