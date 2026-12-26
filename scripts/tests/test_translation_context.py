from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import translation_context


SCRIPT = Path(__file__).resolve().parents[1] / "translation_context.py"


def write_project(root: Path) -> None:
    (root / "data" / "markdown").mkdir(parents=True, exist_ok=True)
    (root / "data" / "markdown" / "book.md").write_text(
        "# First\n\nAlpha.\n\n# Second\n\nBeta.\n", encoding="utf-8"
    )
    (root / "chapters.json").write_text(
        json.dumps(
            {
                "source": "data/markdown/book.md",
                "output_dir": "docs/src/content/docs",
                "chapters": {
                    "rules": {
                        "order": 1,
                        "files": {
                            "second": {"title": "Second", "pages": [3, 4], "order": 2},
                            "first": {"title": "First", "pages": [1, 2], "order": 1},
                        },
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "data" / "translation-progress.json").write_text(
        json.dumps(
            {
                "_meta": {"total_chapters": 2},
                "chapters": [
                    {
                        "id": "first",
                        "file": "docs/src/content/docs/rules/first.md",
                        "source": "data/markdown/book.md",
                        "source_pages": "1-2",
                        "status": "not_started",
                    },
                    {
                        "id": "second",
                        "file": "docs/src/content/docs/rules/second.md",
                        "source": "data/markdown/book.md",
                        "source_pages": "3-4",
                        "status": "not_started",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    (root / "glossary.json").write_text(
        json.dumps({"terms": [{"source": "Move", "target": "行動"}]}), encoding="utf-8"
    )
    (root / "style-decisions.json").write_text(
        json.dumps({"voice": "natural zh-TW"}), encoding="utf-8"
    )


def run_cli(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args, "--project-root", str(root)],
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )


def load_context(root: Path) -> dict:
    return json.loads((root / "data" / "translation-context.json").read_text(encoding="utf-8"))


def complete_context(root: Path) -> None:
    context = load_context(root)
    context["book_summary"] = {
        "subject": "A rules reference.",
        "structure": "Rules in play order.",
        "tone": "Direct and practical.",
        "core_concepts": ["Moves", "outcomes"],
        "translation_priorities": ["Preserve mechanical distinctions"],
    }
    for chapter in context["chapters"].values():
        chapter["summary"] = f"Summary for {chapter['id']}"
        chapter["role"] = "Introduces one part of the rules."
    (root / "data" / "translation-context.json").write_text(
        json.dumps(context, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def test_init_creates_ordered_context_without_copying_glossary_mappings(tmp_path: Path) -> None:
    write_project(tmp_path)

    result = run_cli(tmp_path, "init")

    assert result.returncode == 0, result.stderr
    context = load_context(tmp_path)
    assert list(context) == ["_meta", "book_summary", "chapters", "unresolved"]
    assert context["_meta"]["schema_version"] == 1
    assert context["_meta"]["status"] == "draft"
    assert all(context["_meta"][name].startswith("sha256:") for name in (
        "source_fingerprint",
        "chapters_fingerprint",
        "glossary_fingerprint",
        "style_fingerprint",
    ))
    assert list(context["chapters"]) == [
        "docs/src/content/docs/rules/first.md",
        "docs/src/content/docs/rules/second.md",
    ]
    assert context["chapters"]["docs/src/content/docs/rules/first.md"] == {
        "id": "first",
        "source": "data/markdown/book.md",
        "source_pages": "1-2",
        "summary": "",
        "role": "",
        "key_terms": [],
        "depends_on": [],
        "ambiguities": [],
    }
    assert "行動" not in json.dumps(context, ensure_ascii=False)


def test_init_refuses_to_overwrite_existing_context_without_force(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0

    result = run_cli(tmp_path, "init")

    assert result.returncode != 0
    assert "已存在" in result.stderr


def test_finalize_marks_complete_context_ready_and_status_reports_ready(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0
    complete_context(tmp_path)

    finalized = run_cli(tmp_path, "finalize")
    status = run_cli(tmp_path, "status", "--json")

    assert finalized.returncode == 0, finalized.stderr
    assert load_context(tmp_path)["_meta"]["status"] == "ready"
    assert status.returncode == 0, status.stderr
    assert json.loads(status.stdout) == {"status": "ready", "reasons": []}


def test_status_require_ready_fails_for_draft_context(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0

    status = run_cli(tmp_path, "status", "--require-ready")

    assert status.returncode != 0
    assert "full_refresh_required" in status.stdout


def test_finalize_rejects_incomplete_or_unresolved_context(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0
    context = load_context(tmp_path)
    context["book_summary"]["subject"] = "Rules"
    context["chapters"]["docs/src/content/docs/rules/first.md"]["summary"] = "Summary"
    context["chapters"]["docs/src/content/docs/rules/first.md"]["role"] = "Opening"
    context["unresolved"] = ["What does Move mean here?"]
    (tmp_path / "data" / "translation-context.json").write_text(
        json.dumps(context), encoding="utf-8"
    )

    result = run_cli(tmp_path, "finalize")

    assert result.returncode != 0
    assert "book_summary.structure" in result.stderr
    assert "second.md.summary" in result.stderr
    assert "unresolved" in result.stderr
    assert load_context(tmp_path)["_meta"]["status"] == "draft"


def test_finalize_rejects_a_context_that_dropped_a_progress_chapter(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0
    complete_context(tmp_path)
    context = load_context(tmp_path)
    del context["chapters"]["docs/src/content/docs/rules/second.md"]
    (tmp_path / "data" / "translation-context.json").write_text(
        json.dumps(context), encoding="utf-8"
    )

    result = run_cli(tmp_path, "finalize")

    assert result.returncode != 0
    assert "second.md" in result.stderr


def test_status_requires_full_refresh_for_source_or_chapter_changes(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0
    complete_context(tmp_path)
    assert run_cli(tmp_path, "finalize").returncode == 0

    (tmp_path / "data" / "markdown" / "book.md").write_text("changed", encoding="utf-8")
    source_status = json.loads(run_cli(tmp_path, "status", "--json").stdout)
    assert source_status == {
        "status": "full_refresh_required",
        "reasons": ["source_fingerprint"],
    }

    write_project(tmp_path)
    chapters = json.loads((tmp_path / "chapters.json").read_text(encoding="utf-8"))
    chapters["chapters"]["rules"]["files"]["first"]["pages"] = [1, 3]
    (tmp_path / "chapters.json").write_text(json.dumps(chapters), encoding="utf-8")
    chapter_status = json.loads(run_cli(tmp_path, "status", "--json").stdout)
    assert chapter_status == {
        "status": "full_refresh_required",
        "reasons": ["chapters_fingerprint"],
    }


def test_translated_labels_and_line_endings_keep_the_context_ready(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0
    complete_context(tmp_path)
    assert run_cli(tmp_path, "finalize").returncode == 0

    chapters = json.loads((tmp_path / "chapters.json").read_text(encoding="utf-8"))
    chapters["chapters"]["rules"]["title"] = "規則"
    chapters["chapters"]["rules"]["files"]["first"].update(title="第一章", description="開場規則")
    (tmp_path / "chapters.json").write_text(json.dumps(chapters), encoding="utf-8")
    book = tmp_path / "data" / "markdown" / "book.md"
    book.write_bytes(book.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

    assert json.loads(run_cli(tmp_path, "status", "--json").stdout) == {"status": "ready", "reasons": []}


def test_context_recorded_with_the_old_fingerprints_stays_valid(tmp_path: Path) -> None:
    write_project(tmp_path)
    book = tmp_path / "data" / "markdown" / "book.md"
    book.write_bytes(b"# First\r\n\r\nAlpha.\r\n")
    assert run_cli(tmp_path, "init").returncode == 0
    complete_context(tmp_path)
    context = load_context(tmp_path)
    ordered = translation_context._ordered_chapters(
        json.loads((tmp_path / "data" / "translation-progress.json").read_text(encoding="utf-8"))
    )
    config = json.loads((tmp_path / "chapters.json").read_text(encoding="utf-8"))
    old = {
        "source_fingerprint": translation_context._source_fingerprint(tmp_path, ordered, legacy=True),
        "chapters_fingerprint": translation_context._sha256(
            translation_context._canonical_json(
                translation_context._chapter_mapping_payload(config, ordered, legacy=True)
            )
        ),
    }
    current = translation_context.current_fingerprints(tmp_path)
    assert all(old[name] != current[name] for name in old)
    context["_meta"].update(old)
    (tmp_path / "data" / "translation-context.json").write_text(json.dumps(context), encoding="utf-8")

    assert run_cli(tmp_path, "finalize").returncode == 0

    meta = load_context(tmp_path)["_meta"]
    assert {name: meta[name] for name in old} == {name: current[name] for name in old}


def test_status_requires_only_decision_refresh_for_glossary_or_style_changes(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0
    complete_context(tmp_path)
    assert run_cli(tmp_path, "finalize").returncode == 0

    (tmp_path / "glossary.json").write_text(json.dumps({"terms": []}), encoding="utf-8")
    glossary_status = json.loads(run_cli(tmp_path, "status", "--json").stdout)
    assert glossary_status == {
        "status": "decision_refresh_required",
        "reasons": ["glossary_fingerprint"],
    }

    write_project(tmp_path)
    (tmp_path / "glossary.json").write_text(json.dumps({"terms": []}), encoding="utf-8")
    (tmp_path / "style-decisions.json").write_text(json.dumps({"voice": "formal"}), encoding="utf-8")
    both_status = json.loads(run_cli(tmp_path, "status", "--json").stdout)
    assert both_status == {
        "status": "decision_refresh_required",
        "reasons": ["glossary_fingerprint", "style_fingerprint"],
    }

    refreshed = run_cli(tmp_path, "finalize")

    assert refreshed.returncode == 0, refreshed.stderr
    assert json.loads(run_cli(tmp_path, "status", "--json").stdout) == {
        "status": "ready",
        "reasons": [],
    }


FIRST = "docs/src/content/docs/rules/first.md"
SECOND = "docs/src/content/docs/rules/second.md"


def test_set_book_and_set_chapter_merge_and_finalize(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0

    book = {
        "subject": "A rules reference.",
        "structure": "Rules in play order.",
        "tone": "Direct.",
        "core_concepts": ["Moves"],
        "translation_priorities": ["Keep distinctions"],
    }
    assert run_cli(tmp_path, "set-book", "--json", json.dumps(book)).returncode == 0
    first = {"summary": "S1", "role": "R1", "key_terms": ["Move"]}
    second = {"summary": "S2", "role": "R2", "depends_on": [FIRST]}
    assert run_cli(tmp_path, "set-chapter", FIRST, "--json", json.dumps(first)).returncode == 0
    assert run_cli(tmp_path, "set-chapters", "--json", json.dumps({SECOND: second})).returncode == 0

    context = load_context(tmp_path)
    assert context["book_summary"]["core_concepts"] == ["Moves"]
    assert context["chapters"][FIRST]["key_terms"] == ["Move"]
    assert context["chapters"][SECOND]["depends_on"] == [FIRST]
    assert context["chapters"][FIRST]["id"] == "first"  # untouched fields survive
    assert context["_meta"]["status"] == "draft"
    assert run_cli(tmp_path, "finalize").returncode == 0
    assert run_cli(tmp_path, "status", "--require-ready").returncode == 0


def test_set_chapter_partial_merge_keeps_other_fields_and_resets_ready(tmp_path: Path) -> None:
    write_project(tmp_path)
    run_cli(tmp_path, "init")
    complete_context(tmp_path)
    assert run_cli(tmp_path, "finalize").returncode == 0

    result = run_cli(tmp_path, "set-chapter", str(tmp_path / FIRST), "--json", '{"role": "New role"}')

    assert result.returncode == 0, result.stderr
    chapter = load_context(tmp_path)["chapters"][FIRST]
    assert chapter["role"] == "New role" and chapter["summary"] == "Summary for first"
    assert run_cli(tmp_path, "status", "--require-ready").returncode != 0


def test_set_commands_reject_bad_input_without_writing(tmp_path: Path) -> None:
    write_project(tmp_path)
    run_cli(tmp_path, "init")
    before = (tmp_path / "data" / "translation-context.json").read_text(encoding="utf-8")

    bad = [
        ("set-book", "--json", '{"mood": "x"}'),
        ("set-book", "--json", '{"core_concepts": "not a list"}'),
        ("set-book", "--json", "not json"),
        ("set-chapter", FIRST, "--json", '{"summary": 3}'),
        ("set-chapter", FIRST, "--json", '{"depends_on": ["nope.md"]}'),
        ("set-chapter", FIRST, "--json", '{"depends_on": ["%s"]}' % FIRST),
        ("set-chapter", "missing.md", "--json", '{"summary": "x"}'),
        ("set-chapters", "--json", '{"%s": {"summary": "ok"}, "%s": {"bogus": 1}}' % (FIRST, SECOND)),
    ]
    for args in bad:
        result = run_cli(tmp_path, *args)
        assert result.returncode == 1, args
        assert "錯誤" in result.stderr
    assert (tmp_path / "data" / "translation-context.json").read_text(encoding="utf-8") == before


def test_extend_adds_new_chapters_and_keeps_what_was_written(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0
    complete_context(tmp_path)
    before = load_context(tmp_path)

    (tmp_path / "data/markdown/second_pages.md").write_text("<!-- PAGE 1 -->\n\nSecond\n", encoding="utf-8")
    for name, change in (
        ("chapters.json", lambda data: data["chapters"].update(second={"source": "data/markdown/second_pages.md", "files": {"index": {"title": "Second", "pages": [1, 1]}}})),
        ("data/translation-progress.json", lambda data: data["chapters"].append({"id": "second", "file": "docs/src/content/docs/second/index.md", "source": "data/markdown/second_pages.md", "source_pages": "1-1", "status": "not_started"})),
    ):
        data = json.loads((tmp_path / name).read_text(encoding="utf-8"))
        change(data)
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")

    assert run_cli(tmp_path, "extend").returncode == 0
    after = load_context(tmp_path)
    assert after["book_summary"] == before["book_summary"]
    assert {key: after["chapters"][key] for key in before["chapters"]} == before["chapters"]
    assert after["chapters"]["docs/src/content/docs/second/index.md"]["summary"] == ""
    assert run_cli(tmp_path, "finalize").returncode != 0  # the new summary is still missing


def test_page_number_settings_do_not_make_the_context_stale(tmp_path: Path) -> None:
    write_project(tmp_path)
    assert run_cli(tmp_path, "init").returncode == 0
    complete_context(tmp_path)
    assert run_cli(tmp_path, "finalize").returncode == 0
    config = json.loads((tmp_path / "chapters.json").read_text(encoding="utf-8")) | {"page_offset": 2}
    (tmp_path / "chapters.json").write_text(json.dumps(config), encoding="utf-8")
    assert json.loads(run_cli(tmp_path, "status", "--json").stdout)["status"] == "ready"
