from __future__ import annotations

import json

import pytest

import draft as dr

SOURCE_REL = "docs/src/content/docs/rules/basic.md"
DRAFT_REL = ".state/translate/drafts/docs/src/content/docs/rules/basic.md"


def _write_manifest(root, draft_rel: str) -> None:
    manifest_path = root / ".state" / "translate" / "draft-manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "entries": {
                    SOURCE_REL: {
                        "source": SOURCE_REL,
                        "draft": draft_rel,
                        "updated": "2026-03-09T00:00:00+00:00",
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_cmd_path_creates_empty_draft_and_manifest_entry(monkeypatch, tmp_path):
    monkeypatch.setattr(dr, "ROOT", tmp_path)

    dr.cmd_path(SOURCE_REL, "translate")

    draft = tmp_path / DRAFT_REL
    assert draft.exists()
    assert draft.read_text(encoding="utf-8") == ""

    manifest = json.loads(
        (tmp_path / ".state" / "translate" / "draft-manifest.json").read_text(encoding="utf-8")
    )
    assert SOURCE_REL in manifest["entries"]
    assert manifest["entries"][SOURCE_REL]["draft"] == DRAFT_REL


def test_cmd_writeback_restores_source_and_clears_manifest(monkeypatch, tmp_path):
    monkeypatch.setattr(dr, "ROOT", tmp_path)

    draft = tmp_path / DRAFT_REL
    draft.parent.mkdir(parents=True, exist_ok=True)
    expected = (
        "---\n"
        "title: 測試\n"
        "---\n"
        "段落前。\n\n"
        "![第 1 頁插圖](../../assets/extracted/book/page001_img00.png)\n\n"
        "段落後。\n"
    )
    draft.write_text(expected, encoding="utf-8")
    _write_manifest(tmp_path, DRAFT_REL)

    dr.cmd_writeback(SOURCE_REL, "translate")

    source = tmp_path / SOURCE_REL
    # Image markdown must survive writeback untouched.
    assert source.read_text(encoding="utf-8") == expected
    assert not draft.exists()

    manifest = json.loads(
        (tmp_path / ".state" / "translate" / "draft-manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["entries"] == {}


def test_cmd_writeback_uses_manifest_draft_path(monkeypatch, tmp_path):
    monkeypatch.setattr(dr, "ROOT", tmp_path)

    draft = tmp_path / "custom-drafts" / "basic.md"
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text("內容\n", encoding="utf-8")
    _write_manifest(tmp_path, "custom-drafts/basic.md")

    dr.cmd_writeback(SOURCE_REL, "translate")

    source = tmp_path / SOURCE_REL
    assert source.read_text(encoding="utf-8") == "內容\n"
    assert not draft.exists()


def test_cmd_writeback_fails_without_manifest_entry(monkeypatch, tmp_path):
    monkeypatch.setattr(dr, "ROOT", tmp_path)

    draft = tmp_path / DRAFT_REL
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text("內容\n", encoding="utf-8")

    with pytest.raises(SystemExit):
        dr.cmd_writeback(SOURCE_REL, "translate")


def _writeback(monkeypatch, tmp_path, content: str, glossary: dict | None = None) -> None:
    monkeypatch.setattr(dr, "ROOT", tmp_path)
    if glossary is not None:
        (tmp_path / "glossary.json").write_text(json.dumps(glossary, ensure_ascii=False), encoding="utf-8")
    draft = tmp_path / DRAFT_REL
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text(content, encoding="utf-8")
    _write_manifest(tmp_path, DRAFT_REL)
    dr.cmd_writeback(SOURCE_REL, "translate")


def test_writeback_warns_about_structure_defects_but_still_writes(monkeypatch, tmp_path, capsys):
    content = "---\ntitle: 測試\n---\n## 一\n\n**粗體未關閉。\n\n#### 跳級\n"
    _writeback(monkeypatch, tmp_path, content)

    err = capsys.readouterr().err
    assert "不平衡的 **粗體** 標記" in err
    assert "H2 → H4" in err
    assert (tmp_path / SOURCE_REL).read_text(encoding="utf-8") == content


def test_writeback_warns_about_forbidden_glossary_variants(monkeypatch, tmp_path, capsys):
    glossary = {
        "_meta": {"description": "", "updated": ""},
        "Stress": {"zh": "壓力", "status": "approved", "forbidden": ["Strain"]},
    }
    _writeback(monkeypatch, tmp_path, "---\ntitle: 測試\n---\n承受 Strain 時。\n", glossary)

    err = capsys.readouterr().err
    assert "「Strain」出現 1 次" in err
    assert "核准譯名為「壓力」" in err


def test_writeback_accepts_approved_translation_containing_a_forbidden_variant(monkeypatch, tmp_path, capsys):
    glossary = {
        "_meta": {"description": "", "updated": ""},
        "Hit Points": {"zh": "生命值", "status": "approved", "forbidden": ["生命"]},
    }
    _writeback(monkeypatch, tmp_path, "---\ntitle: 測試\n---\n恢復生命值。\n", glossary)

    assert "「生命」" not in capsys.readouterr().err


def test_clean_writeback_prints_no_warning(monkeypatch, tmp_path, capsys):
    _writeback(monkeypatch, tmp_path, "---\ntitle: 測試\n---\n## 一\n\n**粗體**。\n")

    assert "⚠️" not in capsys.readouterr().err


def test_writeback_ignores_footnote_asterisks_inside_bold(monkeypatch, tmp_path, capsys):
    _writeback(monkeypatch, tmp_path, "---\ntitle: 測試\n---\n## 一\n\n**能力\\***：說明。\n")

    assert "⚠️" not in capsys.readouterr().err


def test_super_translate_skill_is_retired():
    assert dr.VALID_SKILLS == ("translate",)


def test_writeback_survives_a_broken_glossary(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(dr, "ROOT", tmp_path)
    (tmp_path / "glossary.json").write_text("{not json", encoding="utf-8")
    draft = tmp_path / DRAFT_REL
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text("內容\n", encoding="utf-8")
    _write_manifest(tmp_path, DRAFT_REL)

    dr.cmd_writeback(SOURCE_REL, "translate")

    assert (tmp_path / SOURCE_REL).read_text(encoding="utf-8") == "內容\n"
    assert "警告檢查失敗" in capsys.readouterr().err
