"""Tests for merge_multi module."""

import json
import subprocess
import pytest
from pathlib import Path

from merge_multi import merge_configs, validate_merge


class TestMergeConfigs:
    def _make_config(self, slug, title, order, source, chapters=None):
        return {
            "slug": slug,
            "title": title,
            "order": order,
            "source": source,
            "output_dir": "docs/src/content/docs",
            "mode": "bilingual",
            "chapters": chapters or {},
        }

    def test_single_config_produces_one_chapter(self):
        configs = [
            self._make_config("core", "Core Rules", 1, "core_pages.md", {
                "combat": {
                    "title": "Combat",
                    "order": 1,
                    "files": {"actions": {"title": "Actions", "pages": [5, 7], "order": 0}},
                }
            })
        ]
        result = merge_configs(configs)
        assert "core" in result["chapters"]
        assert result["chapters"]["core"]["source"] == "core_pages.md"
        assert result["chapters"]["core"]["title"] == "Core Rules"
        # Original chapters become files (demoted one level)
        assert "combat" in result["chapters"]["core"]["files"]
        assert "actions" in result["chapters"]["core"]["files"]["combat"]["files"]

    def test_two_configs_both_present(self):
        configs = [
            self._make_config("core", "Core", 1, "core.md"),
            self._make_config("exp", "Expansion", 2, "exp.md"),
        ]
        result = merge_configs(configs)
        assert "core" in result["chapters"]
        assert "exp" in result["chapters"]

    def test_inherits_mode_from_first(self):
        c1 = self._make_config("a", "A", 1, "a.md")
        c1["mode"] = "bilingual"
        c2 = self._make_config("b", "B", 2, "b.md")
        c2["mode"] = "zh_only"
        result = merge_configs([c1, c2])
        assert result["mode"] == "bilingual"

    def test_inherits_output_dir_from_first(self):
        c1 = self._make_config("a", "A", 1, "a.md")
        c1["output_dir"] = "custom/path"
        result = merge_configs([c1])
        assert result["output_dir"] == "custom/path"

    def test_chapter_level_clean_patterns(self):
        c1 = self._make_config("core", "Core", 1, "core.md")
        c1["clean_patterns"] = ["\\[footer\\]"]
        result = merge_configs([c1])
        assert result["chapters"]["core"]["clean_patterns"] == ["\\[footer\\]"]

    def test_chapter_level_images(self):
        c1 = self._make_config("core", "Core", 1, "core.md")
        c1["images"] = {"enabled": True, "assets_dir": "docs/src/assets"}
        result = merge_configs([c1])
        assert result["chapters"]["core"]["images"]["enabled"] is True

    def test_source_injected_into_chapter(self):
        configs = [self._make_config("core", "Core", 1, "core_pages.md")]
        result = merge_configs(configs)
        assert result["chapters"]["core"]["source"] == "core_pages.md"

    def test_mode_override(self):
        configs = [self._make_config("a", "A", 1, "a.md")]
        result = merge_configs(configs, mode_override="zh_only")
        assert result["mode"] == "zh_only"

    def test_output_dir_override(self):
        configs = [self._make_config("a", "A", 1, "a.md")]
        result = merge_configs(configs, output_dir_override="custom")
        assert result["output_dir"] == "custom"

    def test_missing_order_is_omitted_not_a_crash(self):
        config = self._make_config("a", "A", 1, "a.md")
        del config["order"]
        result = merge_configs([config])
        assert "order" not in result["chapters"]["a"]

    def test_missing_required_field_raises_value_error(self):
        config = self._make_config("a", "A", 1, "a.md")
        del config["title"]
        with pytest.raises(ValueError, match="a"):
            merge_configs([config])


class TestValidateMerge:
    def test_duplicate_slugs_raises(self):
        configs = [
            {"slug": "core", "title": "A", "order": 1, "source": "a.md", "chapters": {}},
            {"slug": "core", "title": "B", "order": 2, "source": "b.md", "chapters": {}},
        ]
        with pytest.raises(ValueError, match="core"):
            validate_merge(configs)

    def test_duplicate_orders_warns(self, capsys):
        configs = [
            {"slug": "a", "title": "A", "order": 1, "source": "a.md", "chapters": {}},
            {"slug": "b", "title": "B", "order": 1, "source": "b.md", "chapters": {}},
        ]
        validate_merge(configs)  # Should not raise
        captured = capsys.readouterr()
        assert "order" in captured.err.lower() or "order" in captured.out.lower()

    def test_valid_configs_pass(self):
        configs = [
            {"slug": "a", "title": "A", "order": 1, "source": "a.md", "chapters": {}},
            {"slug": "b", "title": "B", "order": 2, "source": "b.md", "chapters": {}},
        ]
        validate_merge(configs)  # Should not raise


class TestMergeMultiCLI:
    def test_merge_two_files_produces_output(self, tmp_path):
        c1 = {"slug": "core", "title": "Core", "order": 1, "source": "core_pages.md",
              "output_dir": "docs/src/content/docs", "mode": "bilingual", "chapters": {}}
        c2 = {"slug": "exp", "title": "Expansion", "order": 2, "source": "exp_pages.md",
              "output_dir": "docs/src/content/docs", "mode": "bilingual", "chapters": {}}
        f1 = tmp_path / "chapters_core.json"; f2 = tmp_path / "chapters_exp.json"
        out = tmp_path / "chapters.json"
        f1.write_text(json.dumps(c1), encoding="utf-8")
        f2.write_text(json.dumps(c2), encoding="utf-8")
        result = subprocess.run(
            ["uv", "run", "python", "scripts/merge_multi.py", str(f1), str(f2), "-o", str(out)],
            capture_output=True, text=True, cwd=str(Path(__file__).resolve().parents[2]))
        assert result.returncode == 0, f"stderr: {result.stderr}"
        merged = json.loads(out.read_text(encoding="utf-8"))
        assert "core" in merged["chapters"]
        assert "exp" in merged["chapters"]


def test_add_to_keeps_the_map_in_use(tmp_path: Path, monkeypatch, capsys):
    import merge_multi

    current = {"source": "core.md", "page_offset": 2, "chapters": {"rules": {"title": "規則", "files": {"index": {"title": "規則總覽", "pages": [1, 2]}}}}}
    addition = {"slug": "atlas", "title": "地圖集", "source": "atlas.md", "page_offset": 4, "book_name": "地圖集", "chapters": {"index": {"title": "Atlas", "pages": [1, 3]}}}
    (tmp_path / "chapters.json").write_text(json.dumps(current), encoding="utf-8")
    (tmp_path / "chapters_atlas.json").write_text(json.dumps(addition), encoding="utf-8")
    args = ["merge_multi.py", str(tmp_path / "chapters_atlas.json"), "--add-to", str(tmp_path / "chapters.json")]
    monkeypatch.setattr("sys.argv", args)
    merge_multi.main()
    result = json.loads((tmp_path / "chapters.json").read_text(encoding="utf-8"))
    assert result | {"chapters": {"rules": result["chapters"]["rules"]}} == current
    atlas = result["chapters"]["atlas"]
    assert (atlas["source"], atlas["page_offset"], atlas["book_name"]) == ("atlas.md", 4, "地圖集")

    with pytest.raises(SystemExit):  # a second run must not replace the section
        merge_multi.main()
    assert json.loads((tmp_path / "chapters.json").read_text(encoding="utf-8")) == result
