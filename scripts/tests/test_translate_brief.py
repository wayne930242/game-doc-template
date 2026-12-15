from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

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
    (root / "data").mkdir()
    (root / "data/translation-context.json").write_text(
        json.dumps({"book_summary": {"subject": "SECRET-BOOK"}, "chapters": {TARGET: {"summary": "CH-SUM"}}}),
        encoding="utf-8",
    )


def test_glossary_subset_strips_qualifier_and_uses_word_boundaries() -> None:
    gl = {"_meta": {}, "Stress (mechanic)": {"zh": "a"}, "Stre": {"zh": "b"}, "Hero": {"zh": "c"}, "Move": {"zh": "d"}}
    got = tb.glossary_subset(gl, "Roll a STRESS die; heroes rest, hero acts.")
    assert set(got) == {"Stress (mechanic)", "Hero"}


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
