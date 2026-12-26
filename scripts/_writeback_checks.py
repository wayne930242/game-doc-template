"""Advisory checks printed after a draft lands in docs content.

`draft.py writeback` runs these on the written file: forbidden glossary variants and the
structure defects an LLM reviewer tends to miss (an odd number of `**` markers, a skipped heading
level). They are warnings, not gates: a forbidden variant inside a proper noun or an intentional
`***bold italic***` is legitimate, so writeback still succeeds and the caller decides.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
ESCAPED_RE = re.compile(r"\\[\\*]")
BOLD_MARKER_RE = re.compile(r"(?<!\*)\*\*(?!\*)")
HEADING_RE = re.compile(r"^(#{1,6})\s+\S", re.MULTILINE)
MAX_WARNINGS = 8


def forbidden_term_warnings(content: str, glossary_path: Path) -> list[str]:
    """Return one line per forbidden glossary variant found in content."""
    glossary = json.loads(glossary_path.read_text(encoding="utf-8"))
    entries = {
        term: entry
        for term, entry in glossary.items()
        if term != "_meta" and isinstance(entry, dict) and entry.get("forbidden")
    }
    if not entries:
        return []
    # _term_lib loads spaCy (seconds); import it only when there is something to match.
    from _term_lib import approved_translations, find_forbidden_spans, is_managed_term

    translations = approved_translations(glossary)
    warnings = []
    for term, entry in entries.items():
        if not is_managed_term(term, entry):
            continue
        # Cite the zh translation: the glossary key is usually English and must not go into zh prose.
        approved = entry.get("zh") or term
        for forbidden in entry["forbidden"]:
            hits = find_forbidden_spans(content, forbidden, translations)
            if hits:
                warnings.append(f"「{forbidden}」出現 {len(hits)} 次（術語表核准譯名為「{approved}」，原文 {term}）")
    return warnings


def structure_warnings(content: str) -> list[str]:
    """Return one line per unbalanced bold marker set or skipped heading level."""
    warnings = []
    fence_free = FENCED_CODE_RE.sub("", content)
    bold_count = len(BOLD_MARKER_RE.findall(ESCAPED_RE.sub("", INLINE_CODE_RE.sub("", fence_free))))
    if bold_count % 2:
        warnings.append(f"不平衡的 **粗體** 標記（程式碼外共 {bold_count} 個 **，應為偶數）")
    previous = None
    for match in HEADING_RE.finditer(fence_free):
        level = len(match.group(1))
        if previous is not None and level > previous + 1:
            warnings.append(f"標題階層跳級：H{previous} → H{level}")
        previous = level
    return warnings


def writeback_warnings(path: Path, glossary_path: Path) -> list[str]:
    """Collect warnings for a written file, capped so the message stays readable."""
    content = path.read_text(encoding="utf-8")
    warnings = structure_warnings(content)
    if glossary_path.is_file():
        warnings = forbidden_term_warnings(content, glossary_path) + warnings
    if len(warnings) > MAX_WARNINGS:
        extra = len(warnings) - MAX_WARNINGS
        warnings = [*warnings[:MAX_WARNINGS], f"…另有 {extra} 項，執行 term_read.py 查看完整清單"]
    return warnings
