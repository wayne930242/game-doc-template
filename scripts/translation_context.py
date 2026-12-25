#!/usr/bin/env python3
"""建立並驗證可重用的全書翻譯脈絡。"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import _console  # noqa: F401  (UTF-8 stdout on Windows)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONTEXT_PATH = Path("data/translation-context.json")
CHAPTERS_PATH = Path("chapters.json")
PROGRESS_PATH = Path("data/translation-progress.json")
GLOSSARY_PATH = Path("glossary.json")
STYLE_PATH = Path("style-decisions.json")
BOOK_SUMMARY_FIELDS = (
    "subject",
    "structure",
    "tone",
    "core_concepts",
    "translation_priorities",
)


# Entries of chapters.json that only concern the site.
IGNORED_MAP_KEYS = frozenset({"sidebar_links", "page_offset", "book_name"})


class ContextError(RuntimeError):
    """翻譯脈絡無法建立或驗證。"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="管理全書翻譯脈絡。")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="建立翻譯脈絡骨架。")
    init_parser.add_argument("--force", action="store_true", help="覆寫既有脈絡。")
    _add_project_root(init_parser)

    extend_parser = subparsers.add_parser("extend", help="中途加書：補上新章節並更新指紋，既有摘要不變。")
    _add_project_root(extend_parser)

    status_parser = subparsers.add_parser("status", help="檢查脈絡是否可重用。")
    status_parser.add_argument("--json", action="store_true", help="輸出 JSON。")
    status_parser.add_argument(
        "--require-ready",
        action="store_true",
        help="脈絡不是 ready 時以非零狀態結束。",
    )
    _add_project_root(status_parser)

    finalize_parser = subparsers.add_parser("finalize", help="驗證並完成翻譯脈絡。")
    _add_project_root(finalize_parser)

    book_parser = subparsers.add_parser(
        "set-book", help="合併 book_summary 欄位（可含 unresolved）。"
    )
    _add_json_source(book_parser)
    _add_project_root(book_parser)

    chapter_parser = subparsers.add_parser(
        "set-chapter", help="合併單一章節的 summary/role/key_terms/depends_on/ambiguities。"
    )
    chapter_parser.add_argument("file", help="章節目標路徑（context 內的 key）。")
    _add_json_source(chapter_parser)
    _add_project_root(chapter_parser)

    chapters_parser = subparsers.add_parser(
        "set-chapters", help="一次合併多章：JSON 物件 {目標路徑: {欄位…}}。"
    )
    _add_json_source(chapters_parser)
    _add_project_root(chapters_parser)
    return parser.parse_args()


def _add_json_source(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--json", dest="json_text", help="JSON 字串。")
    group.add_argument("--json-file", type=Path, help="JSON 檔案（utf-8）。")


def _add_project_root(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--project-root",
        type=Path,
        default=PROJECT_ROOT,
        help=argparse.SUPPRESS,
    )


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ContextError(f"找不到必要檔案：{path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContextError(f"無法讀取 JSON：{path}（{exc}）") from exc
    if not isinstance(payload, dict):
        raise ContextError(f"JSON 根節點必須是物件：{path}")
    return payload


def _canonical_json(payload: Any) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _json_fingerprint(path: Path) -> str:
    return _sha256(_canonical_json(_read_json(path)))


def _ordered_chapters(progress: dict[str, Any]) -> list[dict[str, Any]]:
    chapters = progress.get("chapters")
    if not isinstance(chapters, list):
        raise ContextError("translation-progress.json 的 chapters 必須是陣列。")

    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, chapter in enumerate(chapters):
        if not isinstance(chapter, dict):
            raise ContextError(f"translation-progress.json chapters[{index}] 必須是物件。")
        path = chapter.get("file")
        if not isinstance(path, str) or not path.strip():
            raise ContextError(f"translation-progress.json chapters[{index}].file 不可為空。")
        if path in seen:
            raise ContextError(f"translation-progress.json 有重複的章節路徑：{path}")
        seen.add(path)
        ordered.append(chapter)
    return ordered


def _without_labels(node: Any) -> Any:
    """Drop titles, descriptions and what only concerns the site: they do not change what the context describes."""
    if isinstance(node, dict):
        return {
            key: _without_labels(value)
            for key, value in node.items()
            if key not in IGNORED_MAP_KEYS and not (key in {"title", "description"} and isinstance(value, str))
        }
    return node


def _chapter_mapping_payload(
    chapters_config: dict[str, Any], ordered: list[dict[str, Any]], *, legacy: bool = False
) -> dict[str, Any]:
    return {
        "chapters_json": chapters_config if legacy else _without_labels(chapters_config),
        "progress_order": [
            {
                "id": chapter.get("id", ""),
                "file": chapter.get("file", ""),
                "source": chapter.get("source", ""),
                "source_pages": chapter.get("source_pages", ""),
            }
            for chapter in ordered
        ],
    }


def _source_fingerprint(
    root: Path, ordered: list[dict[str, Any]], *, legacy: bool = False
) -> str:
    corpus: list[dict[str, str]] = []
    hashes: dict[Path, str] = {}  # many chapters share one source file
    for chapter in ordered:
        source = chapter.get("source", "")
        if not isinstance(source, str) or not source.strip():
            raise ContextError(f"章節 {chapter.get('file', '')} 缺少 source。")
        source_path = Path(source)
        if not source_path.is_absolute():
            source_path = root / source_path
        if not source_path.is_file():
            raise ContextError(f"找不到章節來源：{source_path}")
        if source_path not in hashes:
            content = source_path.read_bytes()
            if not legacy:
                # Git may check the same source out with CRLF on Windows and LF elsewhere.
                content = content.replace(b"\r\n", b"\n")
            hashes[source_path] = _sha256(content)
        corpus.append(
            {
                "source": source,
                "source_pages": str(chapter.get("source_pages", "")),
                "content_fingerprint": hashes[source_path],
            }
        )
    return _sha256(_canonical_json(corpus))


def current_fingerprints(root: Path) -> dict[str, str]:
    chapters_config = _read_json(root / CHAPTERS_PATH)
    progress = _read_json(root / PROGRESS_PATH)
    ordered = _ordered_chapters(progress)
    return {
        "source_fingerprint": _source_fingerprint(root, ordered),
        "chapters_fingerprint": _sha256(
            _canonical_json(_chapter_mapping_payload(chapters_config, ordered))
        ),
        "glossary_fingerprint": _json_fingerprint(root / GLOSSARY_PATH),
        "style_fingerprint": _json_fingerprint(root / STYLE_PATH),
    }


def changed_sources(root: Path, meta: dict[str, Any]) -> list[str]:
    """Name the recorded source fingerprints that no longer match the project.

    Contexts recorded before labels and line endings were ignored still match their old form,
    so updating the scripts does not ask for a rebuild that would clear every summary.
    """
    ordered = _ordered_chapters(_read_json(root / PROGRESS_PATH))
    chapters_config = _read_json(root / CHAPTERS_PATH)
    current = current_fingerprints(root)
    legacy = {
        "source_fingerprint": _source_fingerprint(root, ordered, legacy=True),
        "chapters_fingerprint": _sha256(
            _canonical_json(_chapter_mapping_payload(chapters_config, ordered, legacy=True))
        ),
    }
    return [name for name in legacy if meta.get(name) not in (current[name], legacy[name])]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_context(root: Path) -> dict[str, Any]:
    chapters_config = _read_json(root / CHAPTERS_PATH)
    progress = _read_json(root / PROGRESS_PATH)
    ordered = _ordered_chapters(progress)
    fingerprints = {
        "source_fingerprint": _source_fingerprint(root, ordered),
        "chapters_fingerprint": _sha256(
            _canonical_json(_chapter_mapping_payload(chapters_config, ordered))
        ),
        "glossary_fingerprint": _json_fingerprint(root / GLOSSARY_PATH),
        "style_fingerprint": _json_fingerprint(root / STYLE_PATH),
    }

    chapters: dict[str, dict[str, Any]] = {}
    for chapter in ordered:
        target = str(chapter["file"])
        chapters[target] = {
            "id": str(chapter.get("id", "")),
            "source": str(chapter.get("source", "")),
            "source_pages": str(chapter.get("source_pages", "")),
            "summary": "",
            "role": "",
            "key_terms": [],
            "depends_on": [],
            "ambiguities": [],
        }

    return {
        "_meta": {
            "schema_version": 1,
            "status": "draft",
            **fingerprints,
            "updated": _now(),
        },
        "book_summary": {field: [] if field in {"core_concepts", "translation_priorities"} else "" for field in BOOK_SUMMARY_FIELDS},
        "chapters": chapters,
        "unresolved": [],
    }


def _write_context(path: Path, context: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(context, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def init_context(root: Path, *, force: bool = False) -> Path:
    output = root / CONTEXT_PATH
    if output.exists() and not force:
        raise ContextError(f"翻譯脈絡已存在：{output}（如需重建，請加上 --force）")
    _write_context(output, build_context(root))
    return output


def extend_context(root: Path) -> int:
    """Add the chapters a new book brought in; everything recorded for the others stays. Returns how many."""
    path = root / CONTEXT_PATH
    context = _read_json(path)
    fresh = build_context(root)
    recorded = context.get("chapters", {})
    context["chapters"] = {target: recorded.get(target, entry) for target, entry in fresh["chapters"].items()}
    context["_meta"] = fresh["_meta"]
    _write_context(path, context)
    return len(fresh["chapters"].keys() - recorded.keys())


def context_status(root: Path) -> dict[str, Any]:
    context_path = root / CONTEXT_PATH
    if not context_path.is_file():
        return {"status": "full_refresh_required", "reasons": ["context_missing"]}

    context = _read_json(context_path)
    meta = context.get("_meta")
    if not isinstance(meta, dict):
        return {"status": "full_refresh_required", "reasons": ["context_metadata"]}

    current = current_fingerprints(root)
    full_reasons = changed_sources(root, meta)
    if full_reasons:
        return {"status": "full_refresh_required", "reasons": full_reasons}

    decision_reasons = [
        name
        for name in ("glossary_fingerprint", "style_fingerprint")
        if meta.get(name) != current[name]
    ]
    if decision_reasons:
        return {"status": "decision_refresh_required", "reasons": decision_reasons}

    if meta.get("status") != "ready":
        return {"status": "full_refresh_required", "reasons": ["context_not_ready"]}
    return {"status": "ready", "reasons": []}


def _is_populated(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return value is not None


def _validation_errors(
    context: dict[str, Any], expected_targets: list[str]
) -> list[str]:
    errors: list[str] = []
    summary = context.get("book_summary")
    if not isinstance(summary, dict):
        errors.append("book_summary")
    else:
        for field in BOOK_SUMMARY_FIELDS:
            if not _is_populated(summary.get(field)):
                errors.append(f"book_summary.{field}")

    chapters = context.get("chapters")
    if not isinstance(chapters, dict):
        errors.append("chapters")
    else:
        for target in expected_targets:
            if target not in chapters:
                errors.append(f"{Path(target).name}.missing")
        for target, chapter in chapters.items():
            label = Path(str(target)).name
            if not isinstance(chapter, dict):
                errors.append(str(target))
                continue
            for field in ("summary", "role"):
                if not _is_populated(chapter.get(field)):
                    errors.append(f"{label}.{field}")
            if chapter.get("ambiguities"):
                errors.append(f"{label}.ambiguities")

    if context.get("unresolved"):
        errors.append("unresolved")
    return errors


def finalize_context(root: Path) -> Path:
    path = root / CONTEXT_PATH
    context = _read_json(path)
    meta = context.get("_meta")
    if not isinstance(meta, dict):
        raise ContextError("translation-context.json 缺少 _meta。")

    current = current_fingerprints(root)
    changed_source_fields = changed_sources(root, meta)
    if changed_source_fields:
        raise ContextError(
            "來源或章節結構已變更，請先執行 init --force：" + ", ".join(changed_source_fields)
        )

    progress = _read_json(root / PROGRESS_PATH)
    expected_targets = [str(chapter["file"]) for chapter in _ordered_chapters(progress)]
    errors = _validation_errors(context, expected_targets)
    if errors:
        raise ContextError("翻譯脈絡尚未完成：" + ", ".join(errors))

    meta.update(current)
    meta["schema_version"] = 1
    meta["status"] = "ready"
    meta["updated"] = _now()
    _write_context(path, context)
    return path


CHAPTER_STRING_FIELDS = ("summary", "role")
CHAPTER_LIST_FIELDS = ("key_terms", "depends_on", "ambiguities")
BOOK_LIST_FIELDS = {"core_concepts", "translation_priorities"}


def _load_payload(args: argparse.Namespace) -> Any:
    try:
        text = args.json_text if args.json_text is not None else args.json_file.read_text(encoding="utf-8-sig")
        return json.loads(text)
    except (OSError, json.JSONDecodeError) as exc:
        raise ContextError(f"無法讀取 JSON 輸入：{exc}") from exc


def _check_str(label: str, value: Any) -> None:
    if not isinstance(value, str):
        raise ContextError(f"{label} 必須是字串。")


def _check_str_list(label: str, value: Any) -> None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ContextError(f"{label} 必須是字串陣列。")


def _load_editable(root: Path) -> tuple[Path, dict[str, Any]]:
    path = root / CONTEXT_PATH
    return path, _read_json(path)


def _save_edited(path: Path, context: dict[str, Any]) -> None:
    meta = context.setdefault("_meta", {})
    meta["status"] = "draft"  # 內容已變更，需重新 finalize
    meta["updated"] = _now()
    _write_context(path, context)


def _merge_book(context: dict[str, Any], payload: Any) -> None:
    if not isinstance(payload, dict):
        raise ContextError("set-book 的 JSON 必須是物件。")
    allowed = set(BOOK_SUMMARY_FIELDS) | {"unresolved"}
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ContextError("未知欄位：" + ", ".join(unknown) + "（允許：" + ", ".join(sorted(allowed)) + "）")
    summary = context.setdefault("book_summary", {})
    for field, value in payload.items():
        if field == "unresolved":
            if not isinstance(value, list):
                raise ContextError("unresolved 必須是陣列。")
            context["unresolved"] = value
        elif field in BOOK_LIST_FIELDS:
            _check_str_list(f"book_summary.{field}", value)
            summary[field] = value
        else:
            _check_str(f"book_summary.{field}", value)
            summary[field] = value


def _merge_chapter(context: dict[str, Any], target: str, payload: Any) -> None:
    chapters = context.get("chapters")
    if not isinstance(chapters, dict) or target not in chapters:
        raise ContextError(f"context 內沒有此章節：{target}")
    if not isinstance(payload, dict):
        raise ContextError(f"{target} 的 JSON 必須是物件。")
    allowed = set(CHAPTER_STRING_FIELDS) | set(CHAPTER_LIST_FIELDS)
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ContextError(f"{target} 有未知欄位：" + ", ".join(unknown) + "（允許：" + ", ".join(sorted(allowed)) + "）")
    for field, value in payload.items():
        label = f"{target}.{field}"
        if field in CHAPTER_STRING_FIELDS:
            _check_str(label, value)
        else:
            _check_str_list(label, value)
        if field == "depends_on":
            missing = [v for v in value if v not in chapters]
            if missing:
                raise ContextError(f"{label} 指向不存在的章節：" + ", ".join(missing))
            if target in value:
                raise ContextError(f"{label} 不可依賴自己。")
        chapters[target][field] = value


def _normalize_target(root: Path, raw: str) -> str:
    path = Path(raw)
    if path.is_absolute():
        try:
            path = path.resolve().relative_to(root.resolve())
        except ValueError:
            pass
    return path.as_posix()


def main() -> int:
    args = parse_args()
    root = args.project_root.resolve()
    try:
        if args.command == "init":
            path = init_context(root, force=args.force)
            print(f"已建立翻譯脈絡：{path}")
        elif args.command == "extend":
            print(f"已補上 {extend_context(root)} 個章節（status=draft，填好摘要後請執行 finalize）")
        elif args.command == "status":
            report = context_status(root)
            if args.json:
                print(json.dumps(report, ensure_ascii=False))
            else:
                reasons = ", ".join(report["reasons"])
                print(report["status"] + (f"：{reasons}" if reasons else ""))
            if args.require_ready and report["status"] != "ready":
                return 1
        elif args.command == "finalize":
            path = finalize_context(root)
            print(f"翻譯脈絡已就緒：{path}")
        elif args.command in {"set-book", "set-chapter", "set-chapters"}:
            payload = _load_payload(args)
            path, context = _load_editable(root)
            if args.command == "set-book":
                _merge_book(context, payload)
            elif args.command == "set-chapter":
                _merge_chapter(context, _normalize_target(root, args.file), payload)
            else:
                if not isinstance(payload, dict):
                    raise ContextError("set-chapters 的 JSON 必須是 {目標路徑: {欄位…}} 物件。")
                for target, fields in payload.items():
                    _merge_chapter(context, _normalize_target(root, target), fields)
            _save_edited(path, context)
            print(f"已更新翻譯脈絡（status=draft，完成後請執行 finalize）：{path}")
        return 0
    except ContextError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
