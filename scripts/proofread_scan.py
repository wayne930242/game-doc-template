"""校對 Markdown 文件：uv run python scripts/proofread_scan.py [PATH ...] [--json]。"""

from __future__ import annotations

import _console  # noqa: F401  (UTF-8 stdout on Windows)
import argparse
from collections.abc import Callable, Iterator, Sequence
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline, backtick, image, link
from markdown_it.token import Token
import yaml

from _style_decisions_lib import load_style_decisions
from heading_levels import is_level_gap

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCS = Path('docs/src/content/docs')
SUFFIXES = ('.md', '.mdx')
NUMBER = r'\d+(?:\s*[-–—~～至到]\s*\d+)?'
PAGE = re.compile(rf'(?:(?:參見|見)\s*)?(?:第\s*)?{NUMBER}\s*頁|'
                  rf'(?<![a-z0-9])(?:pages?\s+|pp?\.\s*){NUMBER}', re.I)
CJK = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\U00020000-\U000323af]')
WORD = r"[a-z]+(?:['’-][a-z]+)*"
ENGLISH = re.compile(rf'\b{WORD}(?:[\s,;:.!?]+{WORD}){{5,}}\b', re.I | re.ASCII)


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    check: str
    severity: str
    detail: str


def settings() -> tuple[bool, str]:
    try:
        config = load_style_decisions(PROJECT_ROOT / 'style-decisions.json')
    except (ValueError, OSError) as exc:
        raise ValueError(f'style-decisions.json：{exc}') from exc
    if not isinstance(config, dict):
        raise ValueError('請確認 style-decisions.json 存在且內容為 JSON 物件')

    def option(section: str, key: str, default: str) -> str:
        obj = config.get(section, {})
        if not isinstance(obj, dict) or not isinstance(obj.get(key, default), str):
            raise ValueError(f'請檢查 style-decisions.json 的 {section}.{key}')
        return obj.get(key, default)

    return option('translation_mode', 'mode', 'full') == 'bilingual', option('deployment', 'base_path', '').strip('/')


def pages(paths: Sequence[Path], root: Path, bilingual: bool) -> list[Path]:
    selected: set[Path] = set()
    for path in paths or [root]:
        path = path.resolve()
        if not path.is_relative_to(root) or not path.exists():
            raise ValueError(f'請指定 {root} 內存在的文件或目錄：{path}')
        if not path.is_dir() and path.suffix not in SUFFIXES:
            raise ValueError(f'請指定 .md 或 .mdx 文件：{path}')
        for p in path.rglob('*') if path.is_dir() else [path]:
            if not bilingual and p.is_relative_to(root / 'bilingual'):
                continue
            if p.suffix in SUFFIXES and p.is_file() and p.resolve().is_relative_to(root):
                selected.add(p)
    return sorted(selected)


def frontmatter(lines: list[str]) -> tuple[int, str, list[str]]:
    """Return the body offset, title and any frontmatter defects."""
    if not lines or lines[0].rstrip() != '---':
        return 0, '', ['缺少 YAML 前置資料']
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == '---'), None)
    if end is None:
        return len(lines), '', ['前置資料缺少結束的 ---']
    try:
        data = yaml.safe_load('\n'.join(lines[1:end]))
    except (yaml.YAMLError, ValueError) as exc:
        return end + 1, '', [f'無法解析 YAML：{getattr(exc, "problem", str(exc))}']
    if not isinstance(data, dict):
        return end + 1, '', ['前置資料必須是 YAML 對照表']
    errors = [f'{k} 必須是非空白文字' for k in ('title', 'description')
              if not isinstance(data.get(k), str) or not data[k].strip()]
    title = data.get('title')
    return end + 1, title.strip() if isinstance(title, str) else '', errors


InlineRule = Callable[[StateInline, bool], bool]


def track_end(rule: InlineRule) -> InlineRule:
    """Markdown tokens lack inline source maps. Retain lines consumed by multiline markup."""
    def tracked(state: StateInline, silent: bool) -> bool:
        start, size = state.pos, len(state.tokens)
        matched = rule(state, silent)
        if matched and not silent and len(state.tokens) > size and '\n' in state.src[start:state.pos]:
            state.tokens[-1].meta['end_line'] = state.src.count('\n', 0, state.pos)
        return matched
    return tracked


# Do not swallow Markdown children of a block-level MDX component.
MARKDOWN = MarkdownIt('commonmark').disable('html_block')
for name, rule in [('backticks', backtick), ('image', image), ('link', link)]:
    MARKDOWN.inline.ruler.at(name, track_end(rule))


@dataclass
class Page:
    findings: list[Finding] = field(default_factory=list)
    anchors: set[str] = field(default_factory=set)
    links: list[tuple[int, str]] = field(default_factory=list)


def add_anchor(anchors: set[str], text: str) -> str:
    base = ''.join(c for c in text.lower() if c.isalnum() or c in '- ').replace(' ', '-')
    slug, n = base, 0
    while slug in anchors:
        n += 1
        slug = f'{base}-{n}'
    anchors.add(slug)
    return slug


def heading_text(block: Token) -> str:
    return ''.join(' ' if t.type == 'softbreak' else t.content
                   for t in block.children or [] if t.type != 'html_inline').strip()


def inline_lines(block: Token, first: int) -> Iterator[tuple[int, list[Token]]]:
    line = first
    row = []
    for token in block.children or []:
        if token.type not in ('softbreak', 'hardbreak'):
            row.append(token)
        advance = token.content.count('\n') if token.type == 'html_inline' else int(token.type in ('softbreak', 'hardbreak'))
        next_line = first + token.meta['end_line'] if 'end_line' in token.meta else line + advance
        if next_line != line:
            yield line, row
            line, row = next_line, []
    yield line, row


AddFinding = Callable[[int, str, str, str], None]


def scan_inline(block: Token, first: int, path: Path, skip_english: bool,
                page: Page, add: AddFinding) -> None:
    in_link = False
    for number, tokens in inline_lines(block, first):
        prose, unlinked = [], []
        for t in tokens:
            if t.type == 'link_open':
                in_link = True
                page.links.append((number, str(t.attrs['href'])))
                unlinked.append('\0')
            elif t.type == 'link_close':
                in_link = False
            elif t.type == 'image':
                target = str(t.attrs['src'])
                if not t.content.strip():
                    add(number, 'image_alt', 'WARN', f'圖片缺少替代文字：{target}')
                if not target.startswith('/') and not re.match(r'^[a-z][a-z0-9+.-]*:', target, re.I):
                    if not (path.parent / unquote(urlsplit(target).path)).is_file():
                        add(number, 'image', 'FAIL', f'找不到圖片：{target}')
            elif t.type in ('text', 'code_inline'):
                content = t.content if t.type == 'text' else '\0'
                prose.append(content)
                if not in_link:
                    unlinked.append(content)
        text = ''.join(prose)
        for match in PAGE.finditer(''.join(unlinked)):
            add(number, 'page_ref', 'WARN', match.group())
        if CJK.search(text):
            if '...' in text:
                add(number, 'ellipsis', 'WARN', '中文刪節號請用「……」')
        elif not skip_english and (m := ENGLISH.search(text)):
            add(number, 'english_prose', 'WARN', m.group())


def parse_page(path: Path, bilingual: bool) -> Page:
    page = Page()
    filename = path.relative_to(PROJECT_ROOT).as_posix()

    def add(line: int, check: str, severity: str, detail: str) -> None:
        page.findings.append(Finding(filename, line, check, severity, detail))

    lines = path.read_text(encoding='utf-8-sig').splitlines()
    offset, title, errors = frontmatter(lines)
    for error in errors:
        add(1, 'frontmatter', 'FAIL', error)
    seen: set[tuple[int, str]] = set()
    level, quote_depth = 0, 0
    blocks = MARKDOWN.parse('\n'.join(lines[offset:]))
    levels = [int(block.tag[1:]) for block in blocks if block.type == 'heading_open']
    headings = 0
    for block in blocks:
        if block.tag == 'blockquote':
            quote_depth += block.nesting
        if block.type == 'heading_open':
            level = int(block.tag[1:])
        elif block.type == 'heading_close':
            level = 0
        elif block.type == 'inline' and block.map:
            first = offset + block.map[0] + 1
            if level:
                text = heading_text(block)
                if title and text == title:
                    add(first, 'title_heading', 'FAIL', f'內文標題與頁面標題相同：{text}')
                if is_level_gap(levels, headings):
                    add(first, 'heading_skip', 'FAIL', f'標題從 H{levels[headings - 1] if headings else 1} 跳到 H{level}')
                if (level, text) in seen:
                    add(first, 'duplicate_heading', 'WARN', f'H{level} 標題重複：{text}')
                seen.add((level, text))
                add_anchor(page.anchors, text)
                headings += 1
            scan_inline(block, first, path, bilingual and quote_depth > 0, page, add)
    return page


def resolve_route(route: str, docs: Path, base: str) -> Path | None:
    if '\0' in route:
        return None
    route = route.strip('/')
    if base and (route == base or route.startswith(base + '/')):
        route = route[len(base):].strip('/')
    for stem in ([route, f'{route}/index'] if route else ['index']):
        for ext in SUFFIXES:
            candidate = (docs / (stem + ext)).resolve()
            if candidate.is_relative_to(docs) and candidate.is_file():
                return candidate
    return None


def is_astro_page(route: str, docs: Path, base: str) -> bool:
    """網站程式頁（例如角色卡）放在 docs/src/pages，不在文件目錄裡。"""
    route = route.strip('/')
    if base and route.startswith(base + '/'):
        route = route[len(base):].strip('/')
    if not route or '\0' in route:
        return False
    page = docs.parents[1] / 'pages' / route
    return page.with_name(f'{page.name}.astro').is_file() or (page / 'index.astro').is_file()


def page_anchors(file: Path, docs: Path) -> set[str]:
    """原書頁碼標記的錨點（#p60），由 docs/build/book-pages.json 在建置時加上。"""
    record = docs.parents[2] / 'build' / 'book-pages.json'
    if not record.is_file():
        return set()
    marks = json.loads(record.read_text(encoding='utf-8')).get(file.relative_to(docs).with_suffix('').as_posix(), [])
    return {f'p{mark[0]}' for mark in marks}


def scan_files(files: list[Path], docs: Path, base: str, bilingual: bool) -> list[Finding]:
    result = []
    anchors: dict[Path, set[str]] = {}
    references: list[tuple[Path, int, str]] = []
    for file in files:
        page = parse_page(file, bilingual)
        result.extend(page.findings)
        anchors[file] = page.anchors
        references.extend((file, n, href) for n, href in page.links if href.startswith('/') and not href.startswith('//'))
    for file, n, href in references:
        url = urlsplit(href)
        target = resolve_route(unquote(url.path), docs, base)
        filename = file.relative_to(PROJECT_ROOT).as_posix()
        if target is None:
            if is_astro_page(unquote(url.path), docs, base):
                continue
            result.append(Finding(filename, n, 'internal_link', 'FAIL', f'找不到站內頁面：{unquote(href)}'))
        elif url.fragment:
            if target not in anchors:
                anchors[target] = parse_page(target, bilingual).anchors
            if unquote(url.fragment) not in anchors[target] | page_anchors(target, docs):
                result.append(Finding(filename, n, 'anchor', 'WARN', f'找不到目標標題：{unquote(href)}'))
    return sorted(result, key=lambda f: (f.file, f.line))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='*', type=Path, help='要檢查的文件或目錄')
    parser.add_argument('--json', action='store_true', help='以 JSON 輸出結果')
    args = parser.parse_args(argv)
    try:
        bilingual, base = settings()
        docs = PROJECT_ROOT / DOCS
        root = docs / 'bilingual' if bilingual else docs
        files = pages(args.paths, root, bilingual)
        findings = scan_files(files, docs, base, bilingual)
    except (ValueError, OSError) as exc:
        print(f'無法完成掃描：{exc}', file=sys.stderr)
        return 2
    fail = sum(f.severity == 'FAIL' for f in findings)
    warn = len(findings) - fail
    if args.json:
        print(json.dumps({'content_root': root.relative_to(PROJECT_ROOT).as_posix(),
                          'files_scanned': len(files), 'findings': [asdict(f) for f in findings],
                          'summary': {'fail': fail, 'warn': warn}}, ensure_ascii=False))
    else:
        for f in findings:
            print(f'{f.file}:{f.line} {f.check} [{f.severity}] {f.detail}')
        print(f'掃描 {len(files)} 個檔案，FAIL={fail}，WARN={warn}')
    return int(bool(fail))


if __name__ == '__main__':
    raise SystemExit(main())
