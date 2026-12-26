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


@pytest.mark.parametrize(("text", "fails"), [("恢復生命值。", False), ("恢復生命值，失去生命。", True)])
def test_forbidden_gate_ignores_hits_inside_the_approved_translation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text: str, fails: bool
) -> None:
    glossary = {"Hit Points": {"zh": "生命值", "status": "approved", "forbidden": ["生命"]}}
    monkeypatch.setattr(sys, "argv", ["term_read.py", "--fail-on-forbidden", "--no-schema-validate"])
    monkeypatch.setattr(tr, "load_glossary", lambda _path: glossary)
    monkeypatch.setattr(tr, "load_or_build_index", lambda _root, force: ({"a.md": text}, "fp"))

    if fails:
        with pytest.raises(SystemExit):
            tr.main()
        assert "生命 (for Hit Points): 1" in capsys.readouterr().out
    else:
        tr.main()


@pytest.mark.parametrize(("source", "fails"), [("Recover Hit Points.", False), ("Nothing here.", True)])
def test_missing_terms_are_looked_up_in_the_kept_source(
    monkeypatch: pytest.MonkeyPatch, tmp_path, source: str, fails: bool
) -> None:
    (tmp_path / "rules.md").write_text(source, encoding="utf-8")
    monkeypatch.setattr(tr, "SOURCE_ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["term_read.py", "--fail-on-missing", "--no-schema-validate"])
    monkeypatch.setattr(tr, "load_glossary", lambda _path: {"Hit Points": {"zh": "生命值", "status": "approved"}})
    monkeypatch.setattr(tr, "load_or_build_index", lambda _root, force: ({"a.md": "恢復生命值。"}, "fp"))
    if fails:
        with pytest.raises(SystemExit):
            tr.main()
    else:
        tr.main()
