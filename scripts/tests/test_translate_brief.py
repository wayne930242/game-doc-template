"""Exercise chapter briefs and the bilingual reference output through the assembler and CLI."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import translate_brief as tb

SCRIPT = Path(__file__).resolve().parents[1] / "translate_brief.py"
TARGET = "docs/src/content/docs/rules/first.md"


def make_project(root: Path) -> None:
    (root / "docs/src/content/docs/rules").mkdir(parents=True)
    (root / TARGET).write_text("---\ntitle: First\n---\n\nRoll a Stress die. The stressed hero rests.\n", encoding="utf-8")
    (root / "glossary.json").write_text(
        json.dumps(
            {
                "_meta": {"updated": ""},
                "Stress (mechanic)": {"zh": "壓力"},
                "Hero": {"zh": "英雄"},
                "Stre": {"zh": "不應命中"},
                "Move": {"zh": "動作"},
            }
        ),
        encoding="utf-8",
    )
    (root / "style-decisions.json").write_text(json.dumps({"voice": "natural"}), encoding="utf-8")
    (root / ".agents/skills/translate").mkdir(parents=True)
    (root / ".agents/skills/translate/translator-style.md").write_text("STYLE-GUIDE", encoding="utf-8")
    prompt = Path(".agents/skills/translate/translator-prompt.md")
    shutil.copyfile(SCRIPT.parents[1] / prompt, root / prompt)
    (root / "data").mkdir()
    (root / "data/translation-context.json").write_text(
        json.dumps({"book_summary": {"subject": "SECRET-BOOK"}, "chapters": {TARGET: {"summary": "CH-SUM"}}}),
        encoding="utf-8",
    )


def test_glossary_subset_strips_qualifier_and_uses_word_boundaries() -> None:
    gl = {"_meta": {}, "Stress (mechanic)": {"zh": "a"}, "Stre": {"zh": "b"}, "Hero": {"zh": "c"}, "Move": {"zh": "d"}}
    got = tb.glossary_subset(gl, "Roll a STRESS die; heroes rest, hero acts.")
    assert set(got) == {"Stress (mechanic)", "Hero"}


def test_subset_matches_inflections_headings_and_original_forms() -> None:
    glossary = {
        "Hit Point": {}, "Move": {}, "Trait (rule)": {},
        "Hot Blood": {"original_term": "Hot Blooded"}, "Pointless": {},
    }
    source = "10 hit points, two moves.\n#### Traits\n**Hot Blooded**"
    assert set(tb.glossary_subset(glossary, source)) == {"Hit Point", "Move", "Trait (rule)", "Hot Blood"}


def test_only_approved_mappings_are_binding(tmp_path: Path) -> None:
    make_project(tmp_path)
    glossary = {
        "Stress": {"zh": "壓力", "status": "approved"},
        "Hero": {"zh": "英雄", "status": "candidate", "is_term": True},
        "die": {"zh": "骰子", "status": "deprecated", "is_term": True},
        "Roll": {"zh": "擲骰"},
    }
    (tmp_path / "glossary.json").write_text(json.dumps(glossary), encoding="utf-8")
    brief = tb.build_brief(tmp_path, tmp_path / TARGET, tmp_path / "draft.md")
    approved, _, inactive = brief.partition("## Unapproved")
    assert "壓力" in approved and "壓力" not in inactive
    for translation in ("英雄", "骰子", "擲骰"):
        assert translation not in approved and translation in inactive


def test_brief_renders_project_prompt_without_rewriting_source(tmp_path: Path) -> None:
    make_project(tmp_path)
    prompt = tmp_path / ".agents/skills/translate/translator-prompt.md"
    template = prompt.read_text(encoding="utf-8").replace("Return JSON:", "CUSTOM: Return JSON:")
    prompt.write_text(template, encoding="utf-8")
    chapter = tmp_path / TARGET
    source = "````text\n<ABSOLUTE_DRAFT_FILE> <STYLE_CONTENT>\n````\n"
    chapter.write_text(source, encoding="utf-8")
    draft = tmp_path / 'draft "first".md'
    brief = tb.build_brief(tmp_path, chapter, draft)
    assert "Translate the complete English text" in brief and "Keep every block" in brief
    assert "CUSTOM: Return JSON:" in brief and '"uncertain"' in brief
    assert json.loads(brief.split("CUSTOM: Return JSON:")[1])["draft_path"] == str(draft.resolve())
    assert f"`````markdown\n{source}`````" in brief
    assert brief.count("<ABSOLUTE_DRAFT_FILE>") == brief.count("<STYLE_CONTENT>") == 1
    assert "<CHAPTER_CONTEXT_JSON>" not in brief and "<SOURCE_CONTENT>" not in brief


def test_bilingual_reference_has_only_glossary_and_style(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    make_project(tmp_path)
    assert tb.main([TARGET, "--reference-only", "--project-root", str(tmp_path)]) == 0
    reference = capsys.readouterr().out
    assert "壓力" in reference and "natural" in reference and "STYLE-GUIDE" in reference
    for excluded in ("CH-SUM", "SECRET-BOOK", "Roll a Stress die", "read-only", "draft", str(tmp_path)):
        assert excluded not in reference


def test_source_cannot_also_be_the_translation_draft(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    make_project(tmp_path)
    draft = str(tmp_path / TARGET)
    assert tb.main([TARGET, "--source", draft, "--draft", draft, "--project-root", str(tmp_path)]) == 1
    assert "--reference-only" in capsys.readouterr().err


def test_brief_is_self_contained(tmp_path: Path) -> None:
    make_project(tmp_path)
    draft = tmp_path / ".state/draft.md"
    brief = tb.build_brief(tmp_path, tmp_path / TARGET, draft)
    assert "壓力" in brief and "英雄" in brief
    assert "不應命中" not in brief and "動作" not in brief
    assert "STYLE-GUIDE" in brief and "CH-SUM" in brief and "natural" in brief
    assert "Roll a Stress die" in brief
    assert "SECRET-BOOK" not in brief
    assert str(tmp_path.resolve()) not in brief.replace(str(draft.resolve()), "").replace(str((tmp_path / TARGET).resolve()), "")


def test_cli_writes_out_file(tmp_path: Path) -> None:
    make_project(tmp_path)
    out = tmp_path / "brief.md"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), TARGET, "--draft", str(tmp_path / "d.md"), "--out", str(out), "--project-root", str(tmp_path)],
        text=True, capture_output=True, check=False, encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    assert "## Full source" in out.read_text(encoding="utf-8")


def test_cli_missing_source_fails(tmp_path: Path) -> None:
    make_project(tmp_path)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "nope.md", "--draft", "d.md", "--project-root", str(tmp_path)],
        text=True, capture_output=True, check=False, encoding="utf-8",
    )
    assert result.returncode == 1
