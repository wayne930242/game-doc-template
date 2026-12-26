from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import project_status as ps


@pytest.fixture
def project(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(ps, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(ps, "GLOSSARY_PATH", tmp_path / "glossary.json")
    monkeypatch.setattr(ps, "STYLE_PATH", tmp_path / "style-decisions.json")
    monkeypatch.setattr(
        ps,
        "PROGRESS_PATHS",
        {
            "full": tmp_path / "data" / "translation-progress.json",
            "bilingual": tmp_path / "data" / "translation-progress-bilingual.json",
        },
    )
    (tmp_path / "data").mkdir()
    return tmp_path


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _chapters(statuses: list[str]) -> dict:
    return {
        "chapters": [
            {"id": f"c{index}", "title": f"章{index}", "file": f"docs/c{index}.md", "status": status}
            for index, status in enumerate(statuses)
        ]
    }


def test_empty_project_reports_what_is_missing(project: Path) -> None:
    text = ps.status_text()

    assert "glossary.json: not initialized" in text
    assert "style-decisions.json: not initialized" in text
    assert "data/translation-progress.json: missing" in text


def test_counts_terms_and_lists_in_progress_with_capped_preview(project: Path) -> None:
    _write(project / "glossary.json", {"_meta": {}, "Move": {"status": "approved"}, "Hold": {"status": "candidate"}})
    _write(project / "style-decisions.json", {"translation_mode": {"mode": "full"}})
    _write(project / "data" / "translation-progress.json", _chapters(["completed", "in_progress", *["not_started"] * 7]))

    text = ps.status_text()

    assert "2 terms (1 approved, 1 candidate)" in text
    assert "translation_mode: full" in text
    assert "1/9 chapters completed" in text
    assert "章1 (c1.md)" in text
    assert f"not_started (7), next {ps.NOT_STARTED_PREVIEW}:" in text
    assert "章8" not in text


def test_bilingual_mode_reads_bilingual_progress(project: Path) -> None:
    _write(project / "style-decisions.json", {"translation_mode": {"mode": "bilingual"}})
    _write(project / "data" / "translation-progress-bilingual.json", _chapters(["completed", "completed"]))

    assert "data/translation-progress-bilingual.json: 2/2 chapters completed" in ps.status_text()


def test_claude_hook_flag_wraps_status_as_session_start_json() -> None:
    proc = subprocess.run(
        [sys.executable, str(Path(ps.__file__)), "--claude-hook"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    payload = json.loads(proc.stdout)

    assert payload["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "glossary.json" in payload["hookSpecificOutput"]["additionalContext"]


def test_unrecognized_and_missing_statuses_are_listed(project: Path):
    data = _chapters(["completed", "blocked", "completed"])
    del data["chapters"][2]["status"]
    _write(ps.PROGRESS_PATHS["full"], data)

    text = ps.status_text()

    assert "unrecognized status (2):" in text
    assert "章1 (c1.md) [status: blocked]" in text
    assert "章2 (c2.md) [status: (missing)]" in text
