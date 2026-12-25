"""Exercise the proofread CLI contract: uv run pytest scripts/tests/test_proofread_scan.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import proofread_scan as scan


DOCS = Path('docs/src/content/docs')
HEADER = '---\ntitle: 規則\ndescription: 說明\n---\n'


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(scan, 'PROJECT_ROOT', tmp_path)
    (tmp_path / DOCS).mkdir(parents=True)
    (tmp_path / 'style-decisions.json').write_text('{}', encoding='utf-8')
    return tmp_path


def page(root: Path, name: str, body: str, header: str = HEADER) -> Path:
    path = root / DOCS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + body, encoding='utf-8')
    return path


def report(cap: pytest.CaptureFixture[str], status: int, *paths: Path) -> dict[str, Any]:
    assert scan.main(['--json', *map(str, paths)]) == status
    data = json.loads(cap.readouterr().out)
    assert set(data) == {'content_root', 'files_scanned', 'findings', 'summary'}
    for f in data['findings']:
        assert set(f) == {'file', 'line', 'check', 'severity', 'detail'}
        assert f['detail'] and f['line'] > 0 and not Path(f['file']).is_absolute()
    return data


@pytest.mark.parametrize('header', [
    '', '---\ntitle: 規則\n', '---\ntitle: [\n---\n', '---\n- 非對照表\n---\n',
    '---\ntitle: " "\ndescription: 說明\n---\n', '---\ntitle: 規則\ndescription:\n---\n',
])
def test_bad_frontmatter(root: Path, capsys: pytest.CaptureFixture[str], header: str) -> None:
    page(root, 'bad.md', '內文', header)
    data = report(capsys, 1)
    assert [(f['check'], f['severity']) for f in data['findings']] == [('frontmatter', 'FAIL')]


def test_headings(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    page(root, 'rules.md', '## **規則**\n#### 擲骰\n### 擲骰\n### 擲骰\n')
    data = report(capsys, 1)
    assert [(f['line'], f['check'], f['severity']) for f in data['findings']] == [
        (5, 'title_heading', 'FAIL'), (6, 'heading_skip', 'FAIL'), (8, 'duplicate_heading', 'WARN'),
    ]
    assert data['summary'] == {'fail': 2, 'warn': 1}


def test_routes_images_and_anchors(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (root / 'style-decisions.json').write_text('{"deployment":{"base_path":"/book/"}}')
    page(root, 'roll/index.mdx', '## 擲骰：Roll Now!\n## 擲骰：Roll Now!\n')
    page(root, 'booklet.md', '')
    page(root, 'index.md', '')
    assets = root / 'docs/src/assets'
    assets.mkdir()
    (assets / 'map (1).jpg').touch()
    p = page(root, 'rules/start.mdx', '\n'.join([
        '[一](/book/roll/#擲骰roll-now) [二](/book/roll#擲骰roll-now-1)',
        '[三](/booklet) [首頁](/book/) ![圖](<../../../assets/map (1).jpg>)',
        '[外部](https://example.org/no) ![遠端](//example.org/img.jpg)',
        '[目標不存在](/book/missing/) [小節不存在](/book/roll/#missing)',
        '![](missing.jpg)',
        '[不能連到內容目錄外](/../outside/)',
    ]))
    (root / DOCS.parent / 'outside.md').touch()
    data = report(capsys, 1, p)
    assert data['files_scanned'] == 1
    assert {f['file'] for f in data['findings']} == {(DOCS / 'rules/start.mdx').as_posix()}
    assert sorted((f['line'], f['check'], f['severity']) for f in data['findings']) == [
        (8, 'anchor', 'WARN'), (8, 'internal_link', 'FAIL'), (9, 'image', 'FAIL'),
        (9, 'image_alt', 'WARN'), (10, 'internal_link', 'FAIL'),
    ]


@pytest.mark.parametrize('wording', [
    '第 12 頁', '第12頁', '見第 12 頁', '參見 12 頁', '12–13 頁', '第 12 至 13 頁',
    'page 12', 'pages 12-13', 'p. 12', 'pp. 12–13', 'P.12',
])
def test_printed_pages(root: Path, capsys: pytest.CaptureFixture[str], wording: str) -> None:
    page(root, 'refs.md', f'[{wording}](https://example.org/) 及 {wording}。')
    data = report(capsys, 0)
    assert [(f['line'], f['check'], f['detail']) for f in data['findings']] == [(5, 'page_ref', wording)]
    assert data['summary'] == {'fail': 0, 'warn': 1}


def test_prose_lines(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    page(root, 'prose.md', '\n'.join([
        '## One two three four five six', '> One two three four five six',
        'One two three four five', '混合 one two three four five six',
        '純中文...還沒說完', '...', '中文……', '2d6 + 1d4',
    ]))
    data = report(capsys, 0)
    assert [(f['line'], f['check']) for f in data['findings']] == [
        (5, 'english_prose'), (6, 'english_prose'), (9, 'ellipsis'),
    ]


def test_clean_markdown_and_preserved_line_numbers(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    header = '---\ntitle: "章節：範例"\ndescription: >\n  文件內容。\n---\n'
    page(root, 'clean.mdx', '\n'.join([
        '## 段落', '### 細節', '````md', '```', '## 章節：範例',
        '###### 跳級', '中...第1頁 [連結](/壞) ![](/壞)', 'one two three four five six', '````',
        '~~~', '中...見第1頁', '~~~', '``第一行 `', '中...第1頁 [連結](/壞) ![](壞)``',
        '`one two three four five six`', '[第1頁][ref]', '', '[ref]: https://example.org',
    ]), header)
    assert report(capsys, 0) == {
        'content_root': DOCS.as_posix(), 'files_scanned': 1,
        'findings': [], 'summary': {'fail': 0, 'warn': 0},
    }


def test_mode_scopes_and_english_quotes(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    page(root, 'chapter.md', '')
    page(root, 'other.mdx', '')
    page(root, 'bilingual/chapter.md', '> One two three four five six\n\n'
         'One two three four five six\n\n[同一站的非雙語頁](/chapter/)')
    (root / DOCS / 'skip.txt').touch()
    data = report(capsys, 0)
    assert data['files_scanned'] == 2 and not data['findings']
    (root / 'style-decisions.json').write_text('{"translation_mode":{"mode":"bilingual"}}')
    data = report(capsys, 0)
    assert data['content_root'] == (DOCS / 'bilingual').as_posix()
    assert data['files_scanned'] == 1
    assert [(f['check'], f['line']) for f in data['findings']] == [('english_prose', 7)]


def test_text_report_grouped_in_file_order(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    b = page(root, 'b.md', '後...')
    a = page(root, 'a.md', '## 規則')
    assert scan.main([str(b), str(a)]) == 1
    output = capsys.readouterr().out.splitlines()
    assert 'a.md:5' in output[0] and 'title_heading' in output[0]
    assert 'b.md:5' in output[1] and 'ellipsis' in output[1]
    assert 'FAIL=1' in output[-1] and 'WARN=1' in output[-1]


@pytest.mark.parametrize('bad', [None, '{', '[]', '{"translation_mode":null}'])
def test_unreadable_configuration(root: Path, capsys: pytest.CaptureFixture[str], bad: str | None) -> None:
    config = root / 'style-decisions.json'
    if bad is None:
        config.unlink()
    else:
        config.write_text(bad)
    assert scan.main([]) == 2
    assert 'style-decisions.json' in capsys.readouterr().err


def test_printed_page_anchor_is_known(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    page(root, 'a.md', '見[第 60 頁](/b/#p60)與[第 61 頁](/b/#p61)。')
    page(root, 'b.md', '內文')
    (root / 'docs/build').mkdir()
    (root / 'docs/build/book-pages.json').write_text('{"b": [[60]]}', encoding='utf-8')
    data = report(capsys, 0)
    assert [f['detail'] for f in data['findings']] == ['找不到目標標題：/b/#p61']
