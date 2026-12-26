#!/usr/bin/env python3
"""分批翻譯：一次準備、檢查並寫回多個章節（純中文模式）。

用法：
    uv run python scripts/wave.py start [--size 3] [頁面 …]  登記草稿並產生譯者 brief；上一批還在審校時也能開始下一批
    uv run python scripts/wave.py status                     每個進行中的章節走到哪一步
    uv run python scripts/wave.py terms [--out FILE]         列出譯者提議、術語表還沒有、至少在兩頁出現的詞，格式可直接給 term_edit.py --batch
    uv run python scripts/wave.py review                     檢查譯好的草稿，為通過的產生審校 brief
    uv run python scripts/wave.py finish                     套用審校修正、統一重複句、檢查結構、寫回並標記完成

每份草稿旁邊有兩個檔案：譯者寫的 `<草稿>.report.json`（提議的詞、待確認的名字、疑似原書錯誤）與審校寫的
`<草稿>.review.json`（逐條修正）。審校修正的 old 必須在草稿中剛好出現一次；套用不了、又屬於 critical／major
或需要使用者決定的，該章會留在原地並列出來，處理後執行 finish --settled <頁面>。
完成的章節會把記錄整理進 data/notes/terms-to-confirm.md 與 data/notes/book-errors.md，全書譯完後交給使用者。
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import _console  # noqa: F401  (UTF-8 stdout on Windows)
import draft as drafts
from _source_pages import is_translated, source_text
from _term_lib import count_terms_batch
from progress_edit import load_progress, recalculate_meta, save_progress
from recurring_lines import finished, unify
from validate_translation_structure import compare_paragraphs, compare_structure

SKILL = "translate"
PROGRESS = Path("data/translation-progress.json")
GLOSSARY = Path("glossary.json")
BRIEFS = Path(".state/translate/briefs")
DONE = Path(".state/translate/done")
TERMS_NOTE = Path("data/notes/terms-to-confirm.md")
ERRORS_NOTE = Path("data/notes/book-errors.md")
NOTE_HEADS = {
    TERMS_NOTE: "# 譯名待確認\n\n已經採用並全站統一的譯名。想換哪一個，說英文名就可以。\n\n| 原文 | 目前譯名 | 說明 | 頁面 |\n| --- | --- | --- | --- |\n",
    ERRORS_NOTE: "# 原書疑似錯誤\n\n譯文照原書，沒有替書改規則。\n\n| 頁面 | 位置 | 問題 |\n| --- | --- | --- |\n",
}


class WaveError(RuntimeError):
    pass


def _read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise WaveError(f"{path} 不是有效的 JSON：{exc}") from exc


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _short(page: str) -> str:
    return page.split("content/docs/")[-1]


def _progress(root: Path) -> dict[str, Any]:
    progress = load_progress(root / PROGRESS)
    if not progress:
        raise WaveError(f"找不到 {PROGRESS}，請先執行 progress_edit.py --create-if-missing")
    return progress


def _set_status(root: Path, page: str, status: str) -> None:
    progress = _progress(root)
    next(c for c in progress["chapters"] if c["file"] == page)["status"] = status
    recalculate_meta(progress)
    save_progress(root / PROGRESS, progress)


def differences(root: Path, page: str, path: Path) -> list[str]:
    """Structure differences between the untranslated page and its draft."""
    source, text = (root / page).read_text(encoding="utf-8"), path.read_text(encoding="utf-8")
    return [finding["message"] for finding in compare_structure(source, text) or compare_paragraphs(source, text)]


def open_chapters(root: Path) -> list[tuple[str, Path, str]]:
    """(page, draft, stage) of the chapters in progress, in book order.

    Stages: unregistered, chunks, drafting, invalid, translated, reviewed.
    """
    from translate_brief import review_path

    entries = _read_json(root / f".state/{SKILL}/draft-manifest.json", {}).get("entries", {})
    found = []
    for chapter in _progress(root)["chapters"]:
        page = chapter["file"]
        if chapter.get("status") != "in_progress":
            continue
        entry = entries.get(page, {})
        path = root / entry.get("draft", "")
        if entry.get("chunks"):
            stage = "chunks"
        elif not entry.get("draft") or not path.is_file():
            stage = "unregistered"
        elif not path.read_text(encoding="utf-8").strip():
            stage = "drafting"
        elif review_path(path).is_file():
            stage = "reviewed"
        else:
            stage = "invalid" if differences(root, page, path) else "translated"
        found.append((page, path, stage))
    return found


def start(root: Path, size: int, pages: Sequence[str]) -> list[dict[str, Any]]:
    """Register the next chapters and write their briefs."""
    from translate_brief import build_brief, report_path

    chapters = {c["file"]: c.get("status", "not_started") for c in _progress(root)["chapters"]}
    if unknown := [page for page in pages if page not in chapters]:
        raise WaveError(f"進度檔沒有這些頁面：{'、'.join(unknown)}")
    if done := [page for page in pages if chapters[page] == "completed"]:
        raise WaveError(f"這些頁面已經完成：{'、'.join(done)}")
    # A chapter left in progress without a draft, by an interrupted run, comes first.
    waiting = [page for page, _, stage in open_chapters(root) if stage == "unregistered"]
    chosen = list(pages) or (waiting + [page for page, status in chapters.items() if status == "not_started"])[:size]
    out = []
    for page in chosen:
        text = (root / page).read_text(encoding="utf-8")
        if is_translated(text):
            raise WaveError(f"{page} 已經是中文，不能當成原文")
        _set_status(root, page, "in_progress")
        with contextlib.redirect_stdout(io.StringIO()):
            drafts.cmd_path(page, SKILL)
        path = drafts._draft_path(Path(page), SKILL)
        brief = root / BRIEFS / _short(page)
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text(build_brief(root, root / page, path), encoding="utf-8")
        out.append({"file": page, "draft": str(path), "brief": str(brief), "report": str(report_path(path)), "words": len(text.split())})
    return out


def review(root: Path) -> tuple[list[dict[str, str]], dict[str, list[str]]]:
    """Write a review brief for every sound draft; returns them and the differences of the others."""
    from translate_brief import build_review_brief, review_path

    ready, invalid = [], {}
    for page, path, stage in open_chapters(root):
        if stage == "invalid":
            invalid[page] = differences(root, page, path)
        elif stage == "translated":
            brief = root / BRIEFS / f"{_short(page)}.review.md"
            brief.parent.mkdir(parents=True, exist_ok=True)
            brief.write_text(build_review_brief(root, root / page, path), encoding="utf-8")
            ready.append({"file": page, "brief": str(brief), "review": str(review_path(path))})
    return ready, invalid


def _split_term(source: str, zh: str) -> list[tuple[str, str]]:
    """「Fire / Ice」 with 「火／冰」 is two terms."""
    names, renderings = (re.split(r"\s*[/／]\s*", text) for text in (source, zh))
    return list(zip(names, renderings)) if len(names) == len(renderings) else [(source, zh)]


def on_one_page(root: Path, terms: Sequence[str]) -> set[str]:
    """Terms that the source of the book uses on fewer than two pages."""
    pages = [chapter["file"] for chapter in _progress(root)["chapters"]]
    corpus = {page: text for page in pages if (text := source_text(root, page))}
    counts = count_terms_batch(corpus, list(terms)) if terms else {}
    return {term for term in terms if len(counts.get(term, (0, {}))[1]) < 2}


def proposed_terms(root: Path) -> tuple[list[dict[str, str]], list[str]]:
    """New terms from the open reports, and the proposals that disagree with the glossary or each other."""
    from translate_brief import report_path

    glossary = _read_json(root / GLOSSARY, {})
    known = {key.lower(): entry.get("zh", "") for key, entry in glossary.items() if key != "_meta" and isinstance(entry, dict)}
    new: dict[str, dict[str, str]] = {}
    clashes: list[str] = []
    for page, path, _ in open_chapters(root):
        proposals = [
            (*pair, str(term.get("note", "")).strip())
            for term in _read_json(report_path(path), {}).get("terms", [])
            for pair in _split_term(str(term.get("source", "")).strip(), str(term.get("zh", "")).strip())
        ]
        for source, zh, note in proposals:
            if not source or not zh or known.get(source.lower()) == zh:
                continue
            if known.get(source.lower()):
                clashes.append(f"{source}：{_short(page)} 用「{zh}」，術語表是「{known[source.lower()]}」")
            elif source.lower() not in new:
                new[source.lower()] = {"term": source, "set_zh": zh, "notes": note, "status": "approved", "mark_term": "true"}
            elif new[source.lower()]["set_zh"] != zh:
                clashes.append(f"{source}：{_short(page)} 用「{zh}」，另一頁用「{new[source.lower()]['set_zh']}」")
    return list(new.values()), clashes


def apply_review(path: Path, review_file: Path, settled: bool = False) -> tuple[int, list[dict[str, Any]], bool]:
    """Apply the exact replacements of a review. Returns (applied, open findings, blocked).

    With `settled` the coordinator has dealt with whatever cannot be applied, so nothing blocks.
    """
    data = _read_json(review_file, {})
    if not isinstance(data, dict) or not isinstance(data.get("findings", []), list):
        raise WaveError(f"{review_file} 的格式不對：需要 {{\"findings\": [...]}}")
    text = path.read_text(encoding="utf-8")
    left, applied = [], 0
    for finding in data.get("findings", []):
        old, new = finding.get("old"), finding.get("new")
        if finding.get("requires_user_decision") or not isinstance(old, str) or not old or not isinstance(new, str):
            left.append(finding)
        elif (hits := text.count(old)) != 1:
            left.append(finding | {"not_applied": f"草稿中出現 {hits} 次"})
        else:
            text = text.replace(old, new)
            applied += 1
    path.write_text(text, encoding="utf-8")
    if settled:
        _write_json(review_file, data | {"findings": [], "settled": data.get("settled", []) + left, "applied": data.get("applied", 0) + applied})
        return applied, [], False
    blocked = any(f.get("requires_user_decision") or f.get("severity") != "minor" for f in left)
    _write_json(review_file, data | {"findings": left, "applied": data.get("applied", 0) + applied})
    return applied, left, blocked


def _cell(value: Any) -> str:
    return str(value or "").replace("|", "／").replace("\n", " ").strip()


def add_notes(root: Path, page: str, records: Sequence[dict[str, Any]]) -> None:
    """Put the names to confirm and the suspected errors of a chapter into the lists for the user."""
    for target, head in NOTE_HEADS.items():
        path = root / target
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(head, encoding="utf-8")
        text = path.read_text(encoding="utf-8")
        for record in records:
            for item in record.get("names" if target == TERMS_NOTE else "book_errors", []):
                if target == TERMS_NOTE:
                    if f"| {_cell(item.get('source'))} |" in text:
                        continue
                    row = [item.get("source"), item.get("zh"), item.get("note"), _short(page)]
                else:
                    row = [_short(page), item.get("place"), item.get("problem")]
                line = f"| {' | '.join(map(_cell, row))} |\n"
                if line not in text:
                    text = text.rstrip("\n") + "\n" + line
        path.write_text(text, encoding="utf-8")


def finish(root: Path, settled: Sequence[str] = ()) -> tuple[list[str], list[str]]:
    """Close every reviewed chapter. Returns the finished pages and the remarks to print."""
    from translate_brief import report_path, review_path

    reviewed_pages = {page for page, _, stage in open_chapters(root) if stage == "reviewed"}
    if unknown := [page for page in settled if page not in reviewed_pages]:
        raise WaveError(f"這些頁面不在等待完成的章節裡：{'、'.join(unknown)}")
    ready: list[tuple[str, Path]] = []
    remarks: list[str] = []
    for page, path, stage in open_chapters(root):
        if stage != "reviewed":
            continue
        applied, left, blocked = apply_review(path, review_path(path), page in settled)
        remarks.append(f"{_short(page)}：套用 {applied} 項修正{'，待處理：' if left else ''}")
        remarks += [f"  [{f.get('severity', '?')}] {f.get('problem') or f.get('old')}（{f.get('not_applied', '需要決定或沒有確切的替換文字')}）" for f in left]
        if not blocked:
            ready.append((page, path))
    pages = finished(root) + [(page, path, False) for page, path in ready]
    remarks += unify(root, pages, [path for _, path in ready], write=True)
    done: list[str] = []
    for page, path in ready:
        if found := differences(root, page, path):
            remarks += [f"{_short(page)}：結構不符，未寫回"] + [f"  {message}" for message in found]
            continue
        report, reviewed = report_path(path), review_path(path)
        add_notes(root, page, [_read_json(report, {}), _read_json(reviewed, {})])
        drafts.cmd_writeback(page, SKILL)
        _set_status(root, page, "completed")
        for extra in (report, reviewed):
            if extra.is_file():
                kept = root / DONE / _short(page)
                kept.parent.mkdir(parents=True, exist_ok=True)
                extra.replace(kept.with_name(extra.name))
        done.append(page)
    return done, remarks


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    start_parser = commands.add_parser("start", help="登記草稿並產生譯者 brief")
    start_parser.add_argument("pages", nargs="*", help="指定頁面（預設：接下來未翻譯的章節）")
    start_parser.add_argument("--size", type=int, default=3, help="一批幾章（預設 3）")
    commands.add_parser("status", help="列出進行中章節的階段")
    terms_parser = commands.add_parser("terms", help="列出譯者提議的新詞")
    terms_parser.add_argument("--all", action="store_true", help="連只在一頁出現的詞也列出")
    terms_parser.add_argument("--out", type=Path, help="寫成 TSV，供 term_edit.py --batch 使用")
    commands.add_parser("review", help="產生審校 brief")
    finish_parser = commands.add_parser("finish", help="套用修正、寫回並標記完成")
    finish_parser.add_argument("--settled", nargs="+", default=[], metavar="頁面", help="這些頁面套用不了的審校意見已經處理好，不再擋下")
    args = parser.parse_args(argv)
    root = drafts.ROOT
    try:
        if args.command == "start":
            wave = start(root, args.size, args.pages)
            print(json.dumps(wave, ensure_ascii=False, indent=2) if wave else "沒有未開始的章節")
        elif args.command == "status":
            for page, _, stage in open_chapters(root):
                print(f"{stage:<13}{page}")
        elif args.command == "terms":
            rows, clashes = proposed_terms(root)
            single = set() if args.all else on_one_page(root, [row["term"] for row in rows])
            rows = [row for row in rows if row["term"] not in single]
            if single:
                print(f"略過 {len(single)} 個只在一頁出現的詞（--all 會列出）：{'、'.join(sorted(single))}", file=sys.stderr)
            fields = ("term", "set_zh", "notes", "status", "mark_term")
            table = ["\t".join(fields), *("\t".join(" ".join(row[key].split()) for key in fields) for row in rows)]
            if not rows:
                print("沒有新詞")
            elif args.out:
                args.out.write_text("\n".join(table) + "\n", encoding="utf-8")
                print(f"{len(rows)} 個新詞 → {args.out}")
            else:
                print("\n".join(table))
            for clash in clashes:
                print(f"⚠️ 譯名不一致　{clash}", file=sys.stderr)
        elif args.command == "review":
            ready, invalid = review(root)
            print(json.dumps(ready, ensure_ascii=False, indent=2))
            for page, found in invalid.items():
                print(f"❌ {page} 結構不符：", *found, sep="\n  ", file=sys.stderr)
            return int(bool(invalid))
        else:
            done, remarks = finish(root, args.settled)
            print("\n".join(remarks))
            print(f"✓ 完成 {len(done)} 章")
            return int(any(stage == "reviewed" for _, _, stage in open_chapters(root)))
    except WaveError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
