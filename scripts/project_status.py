"""Print a short project status for agent sessions: glossary, style decisions, translation progress.

The pi extension `.pi/extensions/game-doc-status.ts` injects this text into the system prompt;
Claude Code's SessionStart hook calls it with `--claude-hook`. Output stays bounded as the corpus
grows: only in_progress chapters and a short preview of the next ones are listed.

Usage:
    uv run python scripts/project_status.py
    uv run python scripts/project_status.py --claude-hook
"""

from __future__ import annotations

import _console  # noqa: F401  (UTF-8 stdout on Windows)
import argparse
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GLOSSARY_PATH = PROJECT_ROOT / "glossary.json"
STYLE_PATH = PROJECT_ROOT / "style-decisions.json"
PROGRESS_PATHS = {
    "full": PROJECT_ROOT / "data" / "translation-progress.json",
    "bilingual": PROJECT_ROOT / "data" / "translation-progress-bilingual.json",
}
NOT_STARTED_PREVIEW = 5
KNOWN_STATUSES = {"completed", "in_progress", "not_started"}


def _load(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def glossary_line() -> str:
    glossary = _load(GLOSSARY_PATH)
    if glossary is None:
        return "glossary.json: not initialized"
    terms = [entry for key, entry in glossary.items() if not key.startswith("_") and isinstance(entry, dict)]
    approved = sum(1 for entry in terms if entry.get("status") == "approved")
    candidate = sum(1 for entry in terms if entry.get("status") == "candidate")
    return f"glossary.json: {len(terms)} terms ({approved} approved, {candidate} candidate)"


def style_lines(style: dict | None) -> list[str]:
    if style is None:
        return ["style-decisions.json: not initialized"]
    lines = ["style-decisions.json:"]
    for key, value in style.items():
        if key.startswith("_") or not isinstance(value, dict):
            continue
        summary = value.get("decision") or value.get("mode")
        if summary:
            lines.append(f"  {key}: {summary}")
    return lines if len(lines) > 1 else ["style-decisions.json: no decisions recorded"]


def progress_lines(style: dict | None) -> list[str]:
    mode = ((style or {}).get("translation_mode") or {}).get("mode", "full")
    path = PROGRESS_PATHS.get(mode, PROGRESS_PATHS["full"])
    rel = path.relative_to(PROJECT_ROOT).as_posix()
    progress = _load(path)
    if progress is None:
        return [f"{rel}: missing (init-doc creates it)"]
    chapters = progress.get("chapters", [])
    if not chapters:
        return [f"{rel}: no chapters tracked"]

    def label(chapter: dict) -> str:
        name = Path(chapter.get("file", "")).name
        return f"  {chapter.get('title', chapter.get('id', '?'))} ({name})"

    completed = sum(1 for chapter in chapters if chapter.get("status") == "completed")
    in_progress = [chapter for chapter in chapters if chapter.get("status") == "in_progress"]
    not_started = [chapter for chapter in chapters if chapter.get("status") == "not_started"]
    # List missing or hand-edited statuses too, so the counts and the listing agree.
    other = [chapter for chapter in chapters if chapter.get("status") not in KNOWN_STATUSES]
    lines = [f"{rel}: {completed}/{len(chapters)} chapters completed"]
    if in_progress:
        lines.append(f"in_progress ({len(in_progress)}):")
        lines.extend(label(chapter) for chapter in in_progress)
    if not_started:
        shown = not_started[:NOT_STARTED_PREVIEW]
        lines.append(f"not_started ({len(not_started)}), next {len(shown)}:")
        lines.extend(label(chapter) for chapter in shown)
    if other:
        lines.append(f"unrecognized status ({len(other)}):")
        lines.extend(f"{label(chapter)} [status: {chapter.get('status', '(missing)')}]" for chapter in other)
    return lines


def status_text() -> str:
    style = _load(STYLE_PATH)
    lines = [glossary_line(), *style_lines(style), *progress_lines(style)]
    lines.append("Full lists: uv run python scripts/progress_read.py; terms: uv run python scripts/term_read.py")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Print the project status for agent sessions.")
    parser.add_argument(
        "--claude-hook",
        action="store_true",
        help="Wrap the status as Claude Code SessionStart hook JSON.",
    )
    args = parser.parse_args()
    text = status_text()
    if args.claude_hook:
        payload = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
