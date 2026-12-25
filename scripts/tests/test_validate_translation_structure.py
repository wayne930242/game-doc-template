"""Public CLI tests for deterministic Markdown structure validation."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from validate_translation_structure import (
    build_alignment_windows,
    extract_structure,
    find_alignment_window,
    realign_heading_levels,
)


SCRIPT = Path(__file__).parents[1] / "validate_translation_structure.py"


def run_validator(
    tmp_path: Path,
    source: str,
    draft: str,
    *,
    json_output: bool = True,
) -> subprocess.CompletedProcess[str]:
    source_path = tmp_path / "source.md"
    draft_path = tmp_path / "draft.md"
    source_path.write_text(source, encoding="utf-8")
    draft_path.write_text(draft, encoding="utf-8")

    command = [sys.executable, str(SCRIPT), str(source_path), str(draft_path)]
    if json_output:
        command.append("--json")
    return subprocess.run(command, capture_output=True, text=True, check=False)


SOURCE_DOCUMENT = """---
title: Original title
description: Original description
sidebar:
  order: 2
tags:
  - rules
  - reference
---
import RuleCard from '../../../components/RuleCard.astro';

# First chapter

Introductory prose.

## Procedure

- Choose an action.
  - Apply one option.
- Resolve it.

1. Roll.
   1. Add modifiers.
2. Read the result.

| Roll | Result |
| --- | --- |
| 1 | Miss |
| 2 | Hit |

:::note[Remember]
Keep the fictional position clear.
:::

```python
print("source prose")
```

![Map](../../assets/map.webp)

<RuleCard title="Example" mode="compact">
  Original prose
</RuleCard>
"""


DRAFT_DOCUMENT = """---
title: 第一章
description: 本章說明
sidebar:
  order: 2
tags:
  - 規則
  - 參考
---
import RuleCard from '../../../components/RuleCard.astro';

# 第一章

這是翻譯後的引言。

## 流程

- 選擇一項行動。
  - 套用一個選項。
- 處理行動。

1. 擲骰。
   1. 加上調整值。
2. 查看結果。

| 骰值 | 結果 |
| --- | --- |
| 1 | 失敗 |
| 2 | 成功 |

:::note[提醒]
清楚交代角色當下的處境。
:::

```python
print("translated prose")
```

![地圖](../../assets/map.webp)

<RuleCard title="範例" mode="compact">
  翻譯後的文字
</RuleCard>
"""


def finding_kinds(payload: dict) -> set[str]:
    kinds: set[str] = set()
    for finding in payload["findings"]:
        for side in ("expected", "actual"):
            token = finding.get(side)
            if token:
                kinds.add(token["kind"])
    return kinds


def test_cli_accepts_equivalent_translated_block_shape(tmp_path):
    result = run_validator(tmp_path, SOURCE_DOCUMENT, DRAFT_DOCUMENT)

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["valid"] is True
    assert payload["finding_count"] == 0
    assert payload["findings"] == []


@pytest.mark.parametrize(
    ("changed_draft", "protected_kind"),
    [
        (DRAFT_DOCUMENT.replace("description: 本章說明\n", ""), "frontmatter"),
        (DRAFT_DOCUMENT.replace("## 流程", "### 流程"), "heading"),
        (DRAFT_DOCUMENT.replace("  - 套用一個選項。", "- 套用一個選項。"), "list_item"),
        (DRAFT_DOCUMENT.replace("1. 擲骰。", "- 擲骰。"), "list_item"),
        (DRAFT_DOCUMENT.replace("| 2 | 成功 |\n", ""), "table"),
        (DRAFT_DOCUMENT.replace("| 2 | 成功 |", "| 2 | 成功 | 額外 |"), "table"),
        (DRAFT_DOCUMENT.replace("```python", "```javascript"), "fence"),
        (DRAFT_DOCUMENT.replace(":::note[提醒]", ":::caution[提醒]"), "admonition_open"),
        (DRAFT_DOCUMENT.replace("../../assets/map.webp", "../../assets/other.webp"), "image"),
        (
            DRAFT_DOCUMENT.replace(
                "../../../components/RuleCard.astro",
                "../../../components/OtherCard.astro",
            ),
            "import",
        ),
        (DRAFT_DOCUMENT.replace("RuleCard", "OtherCard"), "mdx_open"),
    ],
)
def test_cli_rejects_each_protected_shape_change(
    tmp_path,
    changed_draft,
    protected_kind,
):
    result = run_validator(tmp_path, SOURCE_DOCUMENT, changed_draft)

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["valid"] is False
    assert payload["finding_count"] >= 1
    assert protected_kind in finding_kinds(payload)


def test_cli_rejects_changed_major_block_order(tmp_path):
    draft = DRAFT_DOCUMENT.replace(
        "## 流程\n\n- 選擇一項行動。",
        "- 選擇一項行動。\n\n## 流程",
    )

    result = run_validator(tmp_path, SOURCE_DOCUMENT, draft)

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["valid"] is False
    assert payload["findings"]


def test_empty_frontmatter_is_still_a_protected_block(tmp_path):
    result = run_validator(tmp_path, "---\n---\n# Title\n", "# 標題\n")

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert "frontmatter" in finding_kinds(payload)


def test_multiline_import_and_mdx_formatting_may_differ(tmp_path):
    source = """import {
  RuleCard,
  RuleTable,
} from '../../../components/rules';

<RuleCard
  title="Original title"
  compact
>
  Original prose
</RuleCard>
"""
    draft = """import { RuleCard, RuleTable } from '../../../components/rules';

<RuleCard title="翻譯標題" compact>
  翻譯後的文字
</RuleCard>
"""

    result = run_validator(tmp_path, source, draft)

    assert result.returncode == 0, result.stdout


def test_multiline_mdx_component_name_change_is_rejected(tmp_path):
    source = """<RuleCard
  title="Original"
>
  Prose
</RuleCard>
"""
    draft = """<OtherCard
  title="翻譯"
>
  文字
</OtherCard>
"""

    result = run_validator(tmp_path, source, draft)

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert "mdx_open" in finding_kinds(payload)


def test_human_output_identifies_expected_and_actual_blocks(tmp_path):
    result = run_validator(
        tmp_path,
        "# Title\n\n## Section\n",
        "# 標題\n\n### 小節\n",
        json_output=False,
    )

    assert result.returncode == 1
    assert "Markdown structure mismatch" in result.stdout
    assert "heading(level=2)" in result.stdout
    assert "heading(level=3)" in result.stdout
    assert "source.md:3" in result.stdout
    assert "draft.md:3" in result.stdout


def test_missing_input_returns_machine_readable_error(tmp_path):
    missing = tmp_path / "missing.md"
    draft = tmp_path / "draft.md"
    draft.write_text("# 標題\n", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(missing), str(draft), "--json"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    payload = json.loads(result.stdout)
    assert payload["valid"] is False
    assert payload["error"]["code"] == "file_not_found"
    assert str(missing) in payload["error"]["message"]


# ---------------------------------------------------------------------------
# build_alignment_windows / find_alignment_window
#
# Shared by tools that locate a specific source structural position inside an
# already-translated draft (paragraph-continuation merges, symbol-glyph
# ornament conversion), scoped by the same heading/list/table anchors the
# structure validator itself treats as equal.
# ---------------------------------------------------------------------------


class TestBlankPlaceholderTables:
    """PDF card-border boxes with no legible text extract as a header+separator-only,
    single empty-cell table (`| |` / `|---|`). Both source and draft sides carry these
    identically shaped, content-free artifacts; requiring them to match structurally
    only risks `SequenceMatcher` pairing a real heading with one of many interchangeable
    blanks nearby, as seen in a real repro chapter (minimized here)."""

    def test_blank_placeholder_table_is_excluded_from_structure(self):
        text = "###### Title\n\n| |\n|---|\n"
        tokens = extract_structure(text)
        assert [t.kind for t in tokens] == ["heading"]

    def test_reordered_blank_tables_around_headings_do_not_conflict(self, tmp_path):
        source = (
            "###### WalkinG CorPse\n\n###### musiC\n\n"
            "Kedamono of bone and rotting flesh.\n\n"
            "| |\n|---|\n\n| |\n|---|\n"
        )
        draft = (
            "外典\n\n外典\n\n| |\n|---|\n\n| |\n|---|\n\n"
            "# 行屍\n\n# 音樂\n\n由骨骸與腐肉構成的暗獸。\n"
        )
        result = run_validator(tmp_path, source, draft)
        payload = json.loads(result.stdout)
        assert "table" not in finding_kinds(payload)

    def test_a_real_data_table_difference_is_still_rejected(self, tmp_path):
        source = "# Title\n\n| Roll | Result |\n| --- | --- |\n| 1 | Miss |\n"
        draft = "# 標題\n\n| 骰值 | 結果 |\n| --- | --- |\n"
        result = run_validator(tmp_path, source, draft)
        payload = json.loads(result.stdout)
        assert payload["valid"] is False
        assert "table" in finding_kinds(payload)


class TestBuildAlignmentWindows:
    def test_windows_span_between_matching_headings(self):
        source = "## Chapter\n\nfirst paragraph here.\n\n## Next Chapter\n\nlast paragraph here.\n"
        draft = "## 章節\n\n第一段在此。\n\n## 下一章\n\n最後一段在此。\n"

        windows = build_alignment_windows(extract_structure(source), extract_structure(draft))

        assert windows == [(1, 1, 1, 1), (2, 5, 2, 5), (6, None, 6, None)]

    def test_no_shared_structure_yields_a_single_open_window(self):
        source = "just some prose.\n"
        draft = "只是一些文字。\n"

        windows = build_alignment_windows(extract_structure(source), extract_structure(draft))

        assert windows == [(1, None, 1, None)]


class TestFindAlignmentWindow:
    def test_finds_the_window_containing_a_source_line(self):
        source = "## Chapter\n\nfirst paragraph here.\n\n## Next Chapter\n\nlast paragraph here.\n"
        draft = "## 章節\n\n第一段在此。\n\n## 下一章\n\n最後一段在此。\n"
        windows = build_alignment_windows(extract_structure(source), extract_structure(draft))

        assert find_alignment_window(windows, 3) == (2, 5, 2, 5)

    def test_finds_the_final_open_ended_window(self):
        source = "## Chapter\n\nfirst paragraph here.\n\n## Next Chapter\n\nlast paragraph here.\n"
        draft = "## 章節\n\n第一段在此。\n\n## 下一章\n\n最後一段在此。\n"
        windows = build_alignment_windows(extract_structure(source), extract_structure(draft))

        assert find_alignment_window(windows, 7) == (6, None, 6, None)

    def test_returns_none_for_a_line_on_an_anchor_itself(self):
        source = "## Chapter\n\nfirst paragraph here.\n\n## Next Chapter\n\nlast paragraph here.\n"
        draft = "## 章節\n\n第一段在此。\n\n## 下一章\n\n最後一段在此。\n"
        windows = build_alignment_windows(extract_structure(source), extract_structure(draft))

        assert find_alignment_window(windows, 1) is None


class TestRealignHeadingLevels:
    """Both the paragraph-continuation and symbol-glyph translation-side tools rely on
    this to make an already-committed draft heading's level follow the source's, so a
    translator's own pre-existing heading (not just a glyph-converted one) that merely
    uses a different level than the source is not flagged as a structure mismatch."""

    def test_realigns_a_mismatched_level_pair(self):
        source = "# Title\n\nintro paragraph text here.\n\n###### Card Name\n\nmore text.\n"
        draft = "# 標題\n\n介紹段落文字在此。\n\n# 卡片名稱\n\n更多文字。\n"

        result, count = realign_heading_levels(
            extract_structure(source), extract_structure(draft), draft
        )

        assert count == 1
        assert "###### 卡片名稱" in result

    def test_leaves_unchanged_when_already_matching(self):
        source = "###### Card Name\n\nmore text.\n"
        draft = "###### 卡片名稱\n\n更多文字。\n"

        result, count = realign_heading_levels(
            extract_structure(source), extract_structure(draft), draft
        )

        assert count == 0
        assert result == draft

    def test_does_not_misalign_a_correct_heading_when_an_earlier_one_is_missing_from_draft(self):
        # Minimized from a real repro (dreadhare): the source has two extra
        # headings (a species subheading, twice) that never made it into the
        # draft at all (no glyph residue left to recover them from). Naively
        # pairing "any heading" to "any heading" by document order (ignoring
        # level) then shifts every later pairing by two and corrupts an
        # already-correct, unrelated heading further down the document.
        # Anchors (the image) must bound the pairing so the missing headings'
        # window is left alone instead of corrupting the next window.
        source = (
            "# Species\n\n"
            "#### Subheading One\n\nsome species prose.\n\n"
            "#### Subheading Two\n\nmore species prose.\n\n"
            "![img](x.png)\n\n"
            "###### Card Title\n\ncard prose.\n"
        )
        draft = (
            "# 物種\n\n"
            "some species prose 已翻譯但遺漏子標題。\n\n"
            "more species prose 同樣遺漏。\n\n"
            "![img](x.png)\n\n"
            "###### 卡片標題\n\ncard prose 已翻譯。\n"
        )

        result, count = realign_heading_levels(
            extract_structure(source), extract_structure(draft), draft
        )

        assert "# 物種" in result
        assert "###### 卡片標題" in result
        assert count == 0


PROSE = "---\ntitle: T\n---\n\n## A\n\nFirst.\n\n- item\n  wrapped\n\n<b>Second</b> one.\n\n> quote\n>\n> more\n\nLast.\n"


@pytest.mark.parametrize(
    ("draft", "message"),
    [
        (PROSE.replace("\n\nLast.\n", "\n"), "4 paragraph(s)"),
        (PROSE.replace("First.\n\n", ""), "1 paragraph(s)"),
        (PROSE.replace("Last.", "Last.\n\nNew."), "5 paragraph(s)"),
    ],
)
def test_cli_rejects_a_changed_number_of_paragraphs(tmp_path, draft, message):
    result = run_validator(tmp_path, PROSE, draft)
    findings = json.loads(result.stdout)["findings"]
    assert result.returncode == 1 and len(findings) == 1
    assert message in findings[0]["message"]


def test_cli_allows_comments_and_rewrapped_lines(tmp_path):
    draft = PROSE.replace("Last.", "<!-- untranslated: reason -->\nLast\nline.").replace("item\n  wrapped", "item")
    assert run_validator(tmp_path, PROSE, draft).returncode == 0
