from __future__ import annotations

import pytest

import heading_levels
from heading_levels import is_level_gap, normalize_headings, restore_headings


def page(*body: str, title: str = "動物夥伴") -> str:
    return "\n".join(["---", f'title: "{title}"', "---", "", *body, ""])


@pytest.mark.parametrize("first", ["# 動物夥伴", "## 動物夥伴", "## 動物夥伴（Animal Companion）"])
def test_first_heading_repeating_the_title_becomes_a_comment(first: str) -> None:
    source = page(first, "內文", "### 馬", "內文")
    result = normalize_headings(source)
    assert f"<!-- src-heading: {first} -->" in result
    assert "## 馬 <!-- src-heading: h3 -->" in result
    assert restore_headings(result) == source


def test_title_printed_twice_in_a_row_is_removed_twice() -> None:
    page = "---\ntitle: 戰鬥\n---\n\n# 戰鬥\n\n## 戰鬥\n\n內文\n\n## 戰鬥\n"
    result = heading_levels.normalize_headings(page)
    assert result.count("<!-- src-heading: ") == 2
    assert result.endswith("內文\n\n## 戰鬥\n")  # a later section of that name stays
    assert heading_levels.restore_headings(result) == page


def test_heading_matching_the_title_after_its_appendix_label_is_removed() -> None:
    source = page("# 講義（Handout）", "內文", title="附錄 D：講義")
    assert "<!-- src-heading: # 講義（Handout） -->" in normalize_headings(source)


def test_heading_that_adds_information_to_the_title_is_kept() -> None:
    source = page("## 蠻橫區（第二紀元）", "內文", title="蠻橫區")
    assert normalize_headings(source) == source


def test_skipped_levels_are_closed_and_siblings_stay_level() -> None:
    source = page("## 線人", "#### 數據", "##### 特性", "## 商人", "#### 數據", title="敵手")
    lines = normalize_headings(source).split("\n")
    assert [line.split(" ")[0] for line in lines if line.startswith("#")] == ["##", "###", "####", "##", "###"]
    assert restore_headings("\n".join(lines)) == source


def test_small_headings_before_the_first_larger_one_stay_smaller() -> None:
    source = page("#### 引言", "### 規則", "#### 例外", "## 戰鬥", "#### 突襲", "### 先攻", title="第三章")
    lines = normalize_headings(source).split("\n")
    marks = [line.split(" ")[0] for line in lines if line.startswith("#")]
    assert marks == ["####", "###", "####", "##", "####", "###"]
    levels = [len(mark) for mark in marks]
    assert not any(is_level_gap(levels, at) for at in range(len(levels)))


@pytest.mark.parametrize(("levels", "gaps"), [([2, 4, 2], [1]), ([3, 2], []), ([4, 2], [0]), ([2, 4, 3], []), ([3, 3], [0])])
def test_gaps(levels: list[int], gaps: list[int]) -> None:
    assert [at for at in range(len(levels)) if is_level_gap(levels, at)] == gaps


def test_single_opening_h1_does_not_push_its_sections_down() -> None:
    source = page("# 角色創造", "## 陸沙德", "### 訓練", title="角色創造步驟")
    lines = [line for line in normalize_headings(source).split("\n") if line.startswith("#")]
    assert lines == ["## 角色創造 <!-- src-heading: h1 -->", "## 陸沙德", "### 訓練"]


def test_several_h1_sections_keep_their_nesting() -> None:
    source = page("# 物品", "#### 地雷", "# 永恆尖刺", "#### 打造神祇", title="附錄 B–C")
    lines = [line.split(" ")[0] for line in normalize_headings(source).split("\n") if line.startswith("#")]
    assert lines == ["##", "###", "##", "###"]


def test_normalizing_twice_changes_nothing_and_fences_are_left_alone() -> None:
    source = page("# 動物夥伴", "```", "# 註解", "```", "#### 馬")
    once = normalize_headings(source)
    assert "\n# 註解\n" in once
    assert normalize_headings(once) == once
    assert once.count("\n") == source.count("\n")


def test_cli_restores_copies_outside_the_site(tmp_path, monkeypatch, capsys) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    source = page("# 動物夥伴", "#### 馬")
    target = docs / "a.md"
    target.write_bytes(source.encode("utf-8"))
    monkeypatch.setattr(heading_levels, "DOCS_ROOT", docs)
    assert heading_levels.main(["check"]) == 1
    assert heading_levels.main(["normalize"]) == 0
    assert heading_levels.main(["check"]) == 0
    assert heading_levels.main(["restore", "--out", str(docs / "copy")]) == 2
    assert heading_levels.main(["restore", "--out", str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "a.md").read_bytes().decode("utf-8") == source
    capsys.readouterr()


def test_cli_rejects_mdx_pages_because_html_comments_break_them(tmp_path, capsys) -> None:
    target = tmp_path / "a.mdx"
    target.write_text("# 動物夥伴\n", encoding="utf-8")
    assert heading_levels.main(["normalize", str(target)]) == 2
    assert target.read_text(encoding="utf-8") == "# 動物夥伴\n"
    assert "MDX" in capsys.readouterr().err
