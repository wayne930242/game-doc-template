from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import progress_edit


def _sample() -> dict:
    return {
        "_meta": {"total_chapters": 0, "completed": 0, "updated": ""},
        "chapters": [
            {"id": "a", "file": "docs/a.md", "status": "not_started"},
            {"id": "b", "file": "docs/b.md", "status": "completed"},
        ],
    }


def test_recalculate_meta_counts():
    data = _sample()
    progress_edit.recalculate_meta(data)
    assert data["_meta"]["total_chapters"] == 2
    assert data["_meta"]["completed"] == 1


def test_find_entry_by_file_and_id():
    data = _sample()
    assert progress_edit.find_entry(data, "docs/a.md")["id"] == "a"
    assert progress_edit.find_entry(data, "b")["id"] == "b"
    assert progress_edit.find_entry(data, "missing") is None


def test_cli_status_update(tmp_path: Path):
    progress = tmp_path / "progress.json"
    progress.write_text(json.dumps(_sample(), ensure_ascii=False), encoding="utf-8")
    script = Path(progress_edit.__file__)
    proc = subprocess.run(
        [sys.executable, str(script), "--progress-file", str(progress),
         "--file", "docs/a.md", "--status", "completed"],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(progress.read_text(encoding="utf-8"))
    assert data["chapters"][0]["status"] == "completed"
    assert data["_meta"]["completed"] == 2


def test_progress_read_next_prioritizes_in_progress(tmp_path: Path):
    progress = tmp_path / "progress.json"
    payload = {
        "_meta": {"total_chapters": 3, "completed": 0, "updated": ""},
        "chapters": [
            {"id": "new-a", "file": "docs/new-a.md", "status": "not_started"},
            {"id": "resume", "file": "docs/resume.md", "status": "in_progress"},
            {"id": "new-b", "file": "docs/new-b.md", "status": "not_started"},
        ],
    }
    progress.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    script = Path(progress_edit.__file__).with_name("progress_read.py")

    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--progress-file",
            str(progress),
            "--next",
            "2",
            "--json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert proc.returncode == 0, proc.stderr
    selected = json.loads(proc.stdout)["chapters"]
    assert [entry["id"] for entry in selected] == ["resume", "new-a"]


def _docs_repo(tmp_path: Path, uncommitted: int) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    docs = tmp_path / "docs" / "src" / "content" / "docs" / "rules"
    docs.mkdir(parents=True)
    for index in range(uncommitted):
        (docs / f"chapter-{index}.md").write_text("內容\n", encoding="utf-8")
    progress = tmp_path / "progress.json"
    progress.write_text(json.dumps(_sample(), ensure_ascii=False), encoding="utf-8")
    return progress


def _complete(monkeypatch, tmp_path: Path, progress: Path) -> None:
    monkeypatch.setattr(progress_edit, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        sys, "argv",
        ["progress_edit.py", "--progress-file", str(progress), "--file", "docs/a.md", "--status", "completed"],
    )
    progress_edit.main()


def test_completion_warns_when_uncommitted_docs_pile_up(monkeypatch, tmp_path: Path, capsys):
    progress = _docs_repo(tmp_path, progress_edit.CHECKPOINT_WARN_THRESHOLD + 1)
    _complete(monkeypatch, tmp_path, progress)

    err = capsys.readouterr().err
    assert f"{progress_edit.CHECKPOINT_WARN_THRESHOLD + 1} 個已修改但尚未 commit" in err


def test_completion_is_quiet_within_one_batch(monkeypatch, tmp_path: Path, capsys):
    progress = _docs_repo(tmp_path, 3)
    _complete(monkeypatch, tmp_path, progress)

    assert "尚未 commit" not in capsys.readouterr().err


def test_uncommitted_count_includes_chinese_and_spaced_filenames(tmp_path: Path):
    _docs_repo(tmp_path, 1)
    docs = tmp_path / "docs" / "src" / "content" / "docs"
    (docs / "戰鬥.md").write_text("內容", encoding="utf-8")
    (docs / "戰鬥 規則.mdx").write_text("內容", encoding="utf-8")
    (docs / "notes.txt").write_text("skip", encoding="utf-8")

    assert progress_edit.uncommitted_docs_count(tmp_path) == 3
