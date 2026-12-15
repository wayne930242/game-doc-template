"""Exercise glossary reports with the real matcher: uv run pytest scripts/tests/test_term_read.py."""

from __future__ import annotations

import json
import sys

import pytest

import term_read as tr


def test_original_term_equal_to_key_counts_each_die_once(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    glossary = {"die": {"status": "approved", "original_term": "die"}}
    corpus = {"a.md": "Roll one die."}
    monkeypatch.setattr(sys, "argv", ["term_read.py", "--json", "--no-schema-validate"])
    monkeypatch.setattr(tr, "load_glossary", lambda _path: glossary)
    monkeypatch.setattr(tr, "load_or_build_index", lambda _root, force: (corpus, "fp"))

    tr.main()

    report = json.loads(capsys.readouterr().out)
    assert report["term_usage"] == [{"term": "die", "count": 1, "files": {"a.md": 1}}]
