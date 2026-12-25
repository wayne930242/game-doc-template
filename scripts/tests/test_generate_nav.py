from __future__ import annotations

import json

import pytest

import generate_nav as gn
from generate_nav import first_file_description


class TestFirstFileDescriptionRecursive:
    def test_flat_files(self):
        section = {
            "files": {
                "index": {"order": 0, "description": "Overview", "pages": [1, 1]},
                "combat": {"order": 1, "description": "Combat rules", "pages": [2, 3]},
            }
        }
        assert first_file_description(section) == "Overview"

    def test_nested_finds_leaf(self):
        section = {
            "files": {
                "combat": {
                    "order": 0,
                    "files": {
                        "actions": {"order": 0, "description": "Action rules", "pages": [1, 2]},
                    },
                },
            }
        }
        assert first_file_description(section) == "Action rules"

    def test_empty_files(self):
        assert first_file_description({"files": {}}) == ""

    def test_no_description_returns_empty(self):
        section = {"files": {"index": {"order": 0, "pages": [1, 1]}}}
        assert first_file_description(section) == ""


class TestGenerateIndexNestedLinks:
    def test_hero_links_resolve_to_first_leaf(self):
        chapters = {
            "core-rules": {
                "title": "Core Rules",
                "order": 1,
                "files": {
                    "combat": {
                        "title": "Combat",
                        "order": 0,
                        "files": {
                            "actions": {"order": 0, "pages": [5, 7], "description": "Action rules"},
                        },
                    },
                },
            },
            "expansion": {
                "title": "Expansion",
                "order": 2,
                "files": {
                    "new-classes": {"order": 0, "pages": [1, 8], "description": "New classes"},
                },
            },
        }
        style = {"site": {"title": "Test", "description": "Test site"}}
        result = gn.generate_index(chapters, style)
        assert "/core-rules/combat/actions/" in result
        assert 'href="/core-rules/combat/actions/"' in result

    def test_hero_links_flat_files_unchanged(self):
        chapters = {
            "combat": {
                "title": "Combat",
                "order": 1,
                "files": {
                    "index": {"order": 0, "pages": [1, 2], "description": "Combat rules"},
                },
            },
        }
        style = {"site": {"title": "Test"}}
        result = gn.generate_index(chapters, style)
        assert "/combat/index/" in result or "/combat/" in result


class TestGenerateIndex:
    def test_yaml_quotes_frontmatter_strings_with_colons(self):
        chapters = {
            "quick-start": {
                "title": "快速開始：玩家",
                "order": 1,
                "files": {
                    "index": {
                        "order": 1,
                        "description": "從這裡開始：建立角色",
                    }
                },
            },
            "gm-guide": {
                "title": "主持人：指南",
                "order": 2,
                "files": {},
            },
        }
        style = {
            "site": {
                "title": "測試站：首頁",
                "description": "規則整理：快速導覽",
                "tagline": "查閱：規則、角色與裝備",
            }
        }

        result = gn.generate_index(chapters, style)

        assert 'title: "測試站：首頁"' in result
        assert 'description: "規則整理：快速導覽"' in result
        assert '  tagline: "查閱：規則、角色與裝備"' in result
        assert '    - text: "快速開始：玩家"' in result
        assert '    - text: "主持人：指南"' in result

    def test_uses_primary_file_route_for_sections_without_index(self):
        chapters = {
            "combat": {
                "title": "戰鬥",
                "order": 1,
                "files": {
                    "maps-and-zones": {
                        "title": "地圖與區域",
                        "order": 0,
                        "description": "戰鬥地圖與區域規則",
                    },
                    "actions": {
                        "title": "行動",
                        "order": 1,
                        "description": "戰鬥行動規則",
                    },
                },
            },
            "travel": {
                "title": "旅行",
                "order": 2,
                "files": {
                    "travel-rules": {
                        "title": "旅行規則",
                        "order": 0,
                        "description": "旅行與移動規則",
                    },
                },
            },
        }

        result = gn.generate_index(chapters, {}, mode="bilingual")

        assert "      link: /bilingual/combat/maps-and-zones/" in result
        assert '  <LinkCard title="戰鬥" href="/bilingual/combat/maps-and-zones/" description="戰鬥地圖與區域規則" />' in result
        assert '  <LinkCard title="旅行" href="/bilingual/travel/travel-rules/" description="旅行與移動規則" />' in result


class TestGenerateSidebarEntries:
    def test_single_file_section_becomes_direct_slug_link(self):
        chapters = {
            "introduction": {
                "title": "簡介",
                "order": 1,
                "files": {
                    "index": {
                        "title": "簡介",
                        "order": 0,
                    }
                },
            },
            "combat": {
                "title": "戰鬥",
                "order": 2,
                "files": {
                    "maps-and-zones": {
                        "title": "地圖與區域",
                        "order": 0,
                    },
                    "actions": {
                        "title": "行動",
                        "order": 1,
                    },
                },
            },
        }

        result = gn.generate_sidebar_entries(chapters, mode="bilingual")

        assert "label: '簡介'" in result
        assert "slug: 'bilingual/introduction'" in result
        assert "autogenerate: { directory: 'bilingual/combat' }" in result
        assert "autogenerate: { directory: 'bilingual/introduction' }" not in result

    def test_single_group_with_multiple_leaves_stays_autogenerate(self):
        chapters = {
            "core": {
                "title": "核心規則",
                "order": 1,
                "files": {
                    "combat": {
                        "title": "戰鬥",
                        "order": 0,
                        "files": {
                            "actions": {
                                "title": "行動",
                                "order": 0,
                                "pages": [1, 2],
                            },
                            "damage": {
                                "title": "傷害",
                                "order": 1,
                                "pages": [3, 4],
                            },
                        },
                    },
                },
            },
        }

        result = gn.generate_sidebar_entries(chapters)

        assert "label: '核心規則'" in result
        assert "autogenerate: { directory: 'core' }" in result
        assert "slug: 'core/combat/actions'" not in result


SAMPLE_CHAPTERS = {
    "introduction": {
        "title": "簡介",
        "order": 1,
        "files": {"index": {"title": "簡介", "order": 0, "description": "簡介說明"}},
    },
    "combat": {
        "title": "戰鬥",
        "order": 2,
        "files": {
            "maps-and-zones": {"title": "地圖與區域", "order": 0, "description": "地圖規則"},
            "actions": {"title": "行動", "order": 1, "description": "行動規則"},
        },
    },
}


class TestGenerateIndexHeroImage:
    """Starlight resolves hero.image.file through Astro's image() helper, so the
    key must only appear when the asset is actually on disk."""

    def test_omits_image_block_when_hero_asset_missing(self, monkeypatch, tmp_path):
        monkeypatch.setattr(gn, "HERO_IMAGE", tmp_path / "assets" / "hero.jpg")

        result = gn.generate_index(SAMPLE_CHAPTERS, {})

        assert "image:" not in result
        assert "hero.jpg" not in result
        assert "hero:" in result
        assert "  actions:" in result

    def test_emits_image_block_when_hero_asset_present(self, monkeypatch, tmp_path):
        hero = tmp_path / "assets" / "hero.jpg"
        hero.parent.mkdir(parents=True)
        hero.write_bytes(b"\xff\xd8\xff\xe0")
        monkeypatch.setattr(gn, "HERO_IMAGE", hero)

        result = gn.generate_index(SAMPLE_CHAPTERS, {})

        assert "  image:\n    file: ../../assets/hero.jpg\n" in result


class TestGenerateIndexCredits:
    def credits_style(self, **credits):
        return {"credits": {"show_on_homepage": True, **credits}}

    def test_acknowledgements_follow_role_table(self):
        style = self.credits_style(
            entries=[{"role": "翻譯", "name": "譯者甲"}],
            acknowledgements=[{"name": "Reference Author", "note": "參考了先前的社群翻譯"}],
        )

        result = gn.generate_index(SAMPLE_CHAPTERS, style)

        assert (
            "## 製作名單\n\n| 職責 | 人員 |\n| --- | --- |\n| 翻譯 | 譯者甲 |\n\n"
            "### 致謝\n\n- Reference Author：參考了先前的社群翻譯\n"
        ) in result
        assert "Reference Author |" not in result

    def test_acknowledgements_alone_render_without_table(self):
        style = self.credits_style(acknowledgements=[{"name": "Reference Author", "note": "說明"}])

        result = gn.generate_index(SAMPLE_CHAPTERS, style)

        assert "## 製作名單\n\n### 致謝\n\n- Reference Author：說明\n" in result
        assert "| 職責 | 人員 |" not in result

    def test_acknowledgements_hidden_when_credits_not_on_homepage(self):
        style = {
            "credits": {
                "show_on_homepage": False,
                "entries": [{"role": "翻譯", "name": "譯者甲"}],
                "acknowledgements": [{"name": "Reference Author", "note": "說明"}],
            }
        }

        result = gn.generate_index(SAMPLE_CHAPTERS, style)

        assert "致謝" not in result
        assert "製作名單" not in result

    def test_no_acknowledgement_block_without_acknowledgements(self):
        style = self.credits_style(entries=[{"role": "翻譯", "name": "譯者甲"}])

        assert "致謝" not in gn.generate_index(SAMPLE_CHAPTERS, style)


COLLAPSED_CONFIG = (
    "export default defineConfig({\n"
    "\tintegrations: [\n"
    "\t\tstarlight({\n"
    "\t\t\ttitle: SITE_CONFIG.title,\n"
    "\t\t\tsidebar: [],\n"
    "\t\t\tplugins: [starlightAutoSidebar()],\n"
    "\t\t\tcustomCss: ['./src/styles/custom.css'],\n"
    "\t\t}),\n"
    "\t],\n"
    "});\n"
)

POPULATED_CONFIG = (
    "export default defineConfig({\n"
    "\tintegrations: [\n"
    "\t\tstarlight({\n"
    "\t\t\ttitle: SITE_CONFIG.title,\n"
    "\t\t\tsidebar: [\n"
    "\t\t\t\t{\n"
    "\t\t\t\t\tlabel: '舊章節',\n"
    "\t\t\t\t\tautogenerate: { directory: 'legacy' },\n"
    "\t\t\t\t},\n"
    "\t\t\t],\n"
    "\t\t\tplugins: [starlightAutoSidebar()],\n"
    "\t\t\tcustomCss: ['./src/styles/custom.css'],\n"
    "\t\t}),\n"
    "\t],\n"
    "});\n"
)


def _assert_sidebar_patched(result: str) -> None:
    assert "label: '簡介'" in result
    assert "slug: 'introduction'" in result
    assert "autogenerate: { directory: 'combat' }" in result
    # The match must stop at the sidebar array's own `],`.
    assert "plugins: [starlightAutoSidebar()]," in result
    assert "customCss: ['./src/styles/custom.css'" in result
    assert result.rstrip().endswith("});")
    assert result.count("integrations: [") == 1


class TestUpdateAstroSidebar:
    def test_patches_collapsed_empty_sidebar(self):
        result = gn.update_astro_sidebar(COLLAPSED_CONFIG, SAMPLE_CHAPTERS)

        assert result != COLLAPSED_CONFIG
        assert "sidebar: []," not in result
        _assert_sidebar_patched(result)

    def test_patches_populated_multiline_sidebar(self):
        result = gn.update_astro_sidebar(POPULATED_CONFIG, SAMPLE_CHAPTERS)

        assert "legacy" not in result
        _assert_sidebar_patched(result)

    def test_patches_shipped_astro_config(self):
        """The blank-template config that ships in this repo must be patchable."""
        config_text = gn.ASTRO_CONFIG.read_text(encoding="utf-8")

        result = gn.update_astro_sidebar(config_text, SAMPLE_CHAPTERS)

        assert result != config_text
        _assert_sidebar_patched(result)

    def test_replaces_nested_groups_whole(self):
        nested = POPULATED_CONFIG.replace(
            "autogenerate: { directory: 'legacy' },",
            "items: [\n\t\t\t\t\t\t{ label: '舊頁', slug: 'legacy' },\n\t\t\t\t\t],",
        )
        assert gn.update_astro_sidebar(nested, SAMPLE_CHAPTERS) == gn.update_astro_sidebar(
            POPULATED_CONFIG, SAMPLE_CHAPTERS
        )

    def test_extra_links_survive_a_rerun(self):
        links = [{"label": "填寫角色卡", "link": "/character-sheet/"}]
        once = gn.update_astro_sidebar(COLLAPSED_CONFIG, SAMPLE_CHAPTERS, links=links)
        assert 'link: "/character-sheet/",' in once
        _assert_sidebar_patched(once)
        assert once == gn.update_astro_sidebar(once, SAMPLE_CHAPTERS, links=links)

    def test_help_changes_nothing(self, monkeypatch):
        monkeypatch.setattr(gn, "regenerate", lambda root: pytest.fail("--help regenerated the site"))
        with pytest.raises(SystemExit):
            gn.main(["--help"])

    def test_result_is_idempotent(self):
        once = gn.update_astro_sidebar(COLLAPSED_CONFIG, SAMPLE_CHAPTERS)
        twice = gn.update_astro_sidebar(once, SAMPLE_CHAPTERS)

        assert once == twice

    def test_missing_sidebar_fails_loudly(self):
        config_text = "export default defineConfig({\n\tintegrations: [],\n});\n"

        with pytest.raises(gn.SidebarPatchError):
            gn.update_astro_sidebar(config_text, SAMPLE_CHAPTERS)


class TestGenerateIndexHeadTitle:
    def test_homepage_title_not_duplicated(self):
        chapters = {
            "rules": {"title": "Rules", "order": 1, "files": {"index": {"order": 0, "pages": [1, 2]}}},
        }
        style = {"site": {"title": "My Game", "description": "d"}}
        result = gn.generate_index(chapters, style)
        frontmatter = result.split("---")[1]
        assert "head:\n  - tag: title\n    content: My Game\n" in frontmatter


TEMPLATE_CONFIG = (
    "export default defineConfig({\n"
    "\tmarkdown: {\n"
    "\t\tsmartypants: false,\n"
    "\t},\n"
    "\tintegrations: [],\n"
    "});\n"
)

MANUAL_SITE_BASE_CONFIG = (
    "export default defineConfig({\n"
    "\tintegrations: [],\n"
    "  site: 'https://someone.github.io',\n"
    "  base: '/my-repo',\n"
    "});\n"
)


class TestDeploymentBasePath:
    def test_empty_when_deployment_unset(self):
        assert gn.deployment_base_path({}) == ""

    def test_empty_when_target_root_even_with_stale_base_path(self):
        style = {"deployment": {"target": "root", "base_path": "/old-repo"}}
        assert gn.deployment_base_path(style) == ""

    def test_normalizes_leading_and_trailing_slashes(self):
        style = {"deployment": {"target": "github-pages", "base_path": "my-repo/"}}
        assert gn.deployment_base_path(style) == "/my-repo"


class TestUpdateAstroSiteBase:
    GH_STYLE = {
        "deployment": {"target": "github-pages", "base_path": "/my-repo"},
        "repository": {"url": "https://github.com/someone/my-repo"},
    }

    def test_inserts_site_and_base_for_github_pages(self):
        result = gn.update_astro_site_base(TEMPLATE_CONFIG, self.GH_STYLE)

        assert "\tsite: 'https://someone.github.io',\n" in result
        assert "\tbase: '/my-repo',\n" in result

    def test_rewrites_existing_generated_block_without_duplicates(self):
        once = gn.update_astro_site_base(TEMPLATE_CONFIG, self.GH_STYLE)
        renamed = {
            "deployment": {"target": "github-pages", "base_path": "/renamed"},
            "repository": {"url": "https://github.com/someone/renamed"},
        }

        twice = gn.update_astro_site_base(once, renamed)

        assert twice.count("site:") == 1
        assert twice.count("base:") == 1
        assert "base: '/renamed'" in twice
        assert "/my-repo" not in twice

    def test_strips_generated_block_when_target_root(self):
        once = gn.update_astro_site_base(TEMPLATE_CONFIG, self.GH_STYLE)

        stripped = gn.update_astro_site_base(once, {"deployment": {"target": "root"}})

        assert "site:" not in stripped
        assert "base:" not in stripped

    def test_writes_base_only_and_warns_when_repository_url_unusable(self, capsys):
        style = {"deployment": {"target": "github-pages", "base_path": "/my-repo"}}

        result = gn.update_astro_site_base(TEMPLATE_CONFIG, style)

        assert "\tbase: '/my-repo',\n" in result
        assert "site:" not in result
        assert "repository.url" in capsys.readouterr().err

    def test_never_duplicates_manually_placed_site_base(self, capsys):
        # A hand-edited/reformatted site/base block does not match the generated
        # pattern; inserting a second pair would leave duplicate JS object keys.
        result = gn.update_astro_site_base(MANUAL_SITE_BASE_CONFIG, self.GH_STYLE)

        assert result == MANUAL_SITE_BASE_CONFIG
        assert result.count("site:") == 1
        assert capsys.readouterr().err

    def test_warns_when_stale_base_cannot_be_stripped(self, capsys):
        result = gn.update_astro_site_base(
            MANUAL_SITE_BASE_CONFIG, {"deployment": {"target": "root"}}
        )

        assert result == MANUAL_SITE_BASE_CONFIG
        assert capsys.readouterr().err

    def test_nested_and_commented_keys_do_not_block_the_top_level_base(self, capsys):
        config = TEMPLATE_CONFIG.replace(
            "integrations: []",
            "// base: '/c',\n\t/*\n\tsite: 'x',\n\t*/\n\tintegrations: [plug({\n\t\tbase: '/x',\n\t\tnote: 'a } b',\n\t})]",
        )
        assert "plug" in config

        result = gn.update_astro_site_base(config, self.GH_STYLE)

        assert result.startswith("export default defineConfig({\n\tsite: 'https://someone.github.io',\n\tbase: '/my-repo',\n")
        assert "\t\tbase: '/x',\n" in result
        assert capsys.readouterr().err == ""

    @pytest.mark.parametrize("line", ["base: \"/hand\"", "'base': '/hand'", "base"])
    def test_top_level_base_after_nested_options_is_hand_managed(self, line, capsys):
        config = TEMPLATE_CONFIG.replace("});", f"\t{line},\n}});")

        assert gn.update_astro_site_base(config, self.GH_STYLE) == config
        assert capsys.readouterr().err

    def test_hand_managed_site_keeps_its_value_and_gets_base(self):
        config = TEMPLATE_CONFIG.replace("});", "\tsite: 'https://books.example',\n});")

        result = gn.update_astro_site_base(config, self.GH_STYLE)

        assert result.count("site:") == 1
        assert "https://books.example" in result
        assert "\tbase: '/my-repo',\n" in result


class TestHomePage:
    CHAPTERS = {
        "core": {"title": "核心規則", "order": 1, "files": {"index": {"order": 0, "description": "所有規則", "pages": [1, 2]}}},
        "gm": {"title": "主持人指南", "order": 2, "files": {"index": {"order": 0, "description": "主持建議", "pages": [1, 2]}}},
        "extras": {"title": "附錄", "order": 3, "files": {"index": {"order": 0, "description": "表格", "pages": [3, 4]}}},
    }
    STYLE = {
        "home": {
            "start": {"title": "創造角色", "link": "/core/characters/"},
            "common": [{"title": "動作", "link": "/core/moves/", "description": "擲骰與“結果”"}],
            "sections": {"core": "玩家要看的 {一切}"},
        }
    }
    LINKS = [{"label": "填寫角色卡", "link": "/character-sheet/", "description": "可以列印"}]

    def project(self, root):
        for name, data in {"chapters.json": {"chapters": self.CHAPTERS, "sidebar_links": self.LINKS}, "style-decisions.json": self.STYLE}.items():
            (root / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        covers = root / "docs/src/assets/covers"
        covers.mkdir(parents=True)
        for name in ("core.webp", "gm.png"):
            (covers / name).write_bytes(b"x")
        (root / "docs/astro.config.mjs").write_text(COLLAPSED_CONFIG, encoding="utf-8")
        gn.regenerate(root)
        return root / "docs/src/content/docs/index.mdx"

    def test_shelf_then_other_sections_then_common_pages_then_tools(self, tmp_path):
        text = self.project(tmp_path).read_text(encoding="utf-8")
        assert "import cover1 from '../../assets/covers/core.webp';\nimport cover2 from '../../assets/covers/gm.png';" in text
        assert '<a href="/core/"><Image src={cover1} alt="" /><strong>核心規則</strong><small>玩家要看的 &#123;一切}</small></a>' in text
        assert [line for line in text.splitlines() if line.startswith("## ")][:5] == ["## 內容簡介", "## 書籍", "## 其他內容", "## 遊戲時常查", "## 工具"]
        assert "    - text: 創造角色\n      link: /core/characters/" in text
        assert "    - text: 填寫角色卡\n      link: /character-sheet/\n      icon: pencil" in text

    def test_base_path_reaches_every_link(self):
        style = self.STYLE | {"deployment": {"target": "blog", "base_path": "/books/demo"}}
        text = gn.generate_index(self.CHAPTERS, style, links=self.LINKS)
        assert 'href="/books/demo/core/moves/"' in text and 'href="/books/demo/character-sheet/"' in text
        assert 'href="/c' not in text

    def test_an_edited_page_is_kept_until_asked_for(self, tmp_path):
        page = self.project(tmp_path)
        generated = page.read_text(encoding="utf-8")
        gn.regenerate(tmp_path)
        assert page.read_text(encoding="utf-8") == generated

        page.write_text(generated.replace("所有規則", "").replace("## 書籍", "## 規則與案件"), encoding="utf-8")
        edited = page.read_text(encoding="utf-8")
        gn.regenerate(tmp_path)
        assert page.read_text(encoding="utf-8") == edited
        gn.regenerate(tmp_path, rewrite_home=True)
        assert page.read_text(encoding="utf-8") == generated

    def test_the_shipped_placeholder_is_replaced(self):
        assert gn.is_generated_home(gn.INDEX_FILE.read_text(encoding="utf-8"))
        assert not gn.is_generated_home("---\ntitle: 我的首頁\n---\n")

    def test_a_hand_built_menu_is_kept(self, tmp_path):
        self.project(tmp_path)
        config = tmp_path / "docs/astro.config.mjs"
        own = "import { sidebar } from './build/sidebar.mjs';\n" + COLLAPSED_CONFIG.replace("sidebar: [],", "sidebar,")
        config.write_text(own, encoding="utf-8")
        gn.regenerate(tmp_path)
        assert "sidebar," in config.read_text(encoding="utf-8")
