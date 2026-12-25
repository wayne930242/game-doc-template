"""A wave from the untranslated pages to the finished ones, through the same calls the coordinator makes."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import draft
import recurring_lines
import wave

DOCS = "docs/src/content/docs"
REPO = Path(__file__).resolve().parents[2]
SHARED = "When a hero falls, every ally may act at once."
SHARED_ZH = "英雄倒下時，每名盟友都可以立刻行動。"


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(draft, "ROOT", tmp_path)
    names = ("one", "two", "three", "four")
    files = {
        f"{DOCS}/rules/{name}.md": f"---\ntitle: {name.title()}\n---\n\n## The {name} rule\n\n{SHARED}\n\nRoll {index} dice.\n"
        for index, name in enumerate(names, 1)
    }
    chapters = [{"id": name, "file": f"{DOCS}/rules/{name}.md", "status": "not_started"} for name in names]
    files |= {
        "data/translation-progress.json": json.dumps({"_meta": {}, "chapters": chapters}),
        "glossary.json": json.dumps({"_meta": {}, "Hero": {"zh": "英雄", "status": "approved"}}),
        "style-decisions.json": "{}",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    shutil.copytree(REPO / ".agents/skills/translate", tmp_path / ".agents/skills/translate")
    return tmp_path


def draft_of(root: Path, name: str) -> Path:
    return root / f".state/translate/drafts/{DOCS}/rules/{name}.md"


def translate(root: Path, name: str, shared: str = SHARED_ZH, report: dict | None = None) -> None:
    draft_of(root, name).write_text(f"---\ntitle: 規則 {name}\n---\n\n## 規則 {name}\n\n{shared}\n\n擲骰子。\n", encoding="utf-8")
    if report is not None:
        Path(f"{draft_of(root, name)}.report.json").write_text(json.dumps(report), encoding="utf-8")


def judge(root: Path, name: str, *findings: dict, **extra: list) -> None:
    Path(f"{draft_of(root, name)}.review.json").write_text(json.dumps({"findings": findings} | extra), encoding="utf-8")


def stages(root: Path) -> dict[str, str]:
    return {Path(page).stem: stage for page, _, stage in wave.open_chapters(root)}


def status(root: Path) -> list[str]:
    return [c["status"] for c in json.loads((root / "data/translation-progress.json").read_text(encoding="utf-8"))["chapters"]]


def test_two_overlapping_waves(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert wave.main(["start", "--size", "2"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert [Path(c["file"]).stem for c in first] == ["one", "two"]
    brief = Path(first[0]["brief"]).read_text(encoding="utf-8")
    assert first[0]["report"] in brief and SHARED in brief and "None." in brief
    assert stages(root) == {"one": "drafting", "two": "drafting"}

    translate(root, "one", report={
        "terms": [{"source": "Ally", "zh": "盟友", "note": "同陣營"}, {"source": "Hero", "zh": "勇者"}],
        "names": [{"source": "Fallen", "zh": "倒下者", "note": "也可譯殞落者"}],
        "book_errors": [{"place": "The one rule", "problem": "骰數與表格不同"}],
    })
    translate(root, "two", shared="英雄倒地時，所有盟友可以馬上行動。")
    assert wave.main(["terms", "--out", str(root / "terms.tsv")]) == 0
    assert (root / "terms.tsv").read_text(encoding="utf-8").splitlines() == [
        "term\tset_zh\tnotes\tstatus\tmark_term", "Ally\t盟友\t同陣營\tapproved\ttrue"]
    assert "Hero" in capsys.readouterr().err

    assert wave.main(["review"]) == 0
    briefs = json.loads(capsys.readouterr().out)
    text = Path(briefs[0]["brief"]).read_text(encoding="utf-8")
    assert SHARED in text and SHARED_ZH in text and briefs[0]["review"] in text

    assert wave.main(["start", "--size", "1"]) == 0  # the next wave while the first is in review
    assert stages(root) == {"one": "translated", "two": "translated", "three": "drafting"}

    judge(root, "one", {"severity": "major", "problem": "漏了數量", "old": "擲骰子。", "new": "擲 1 顆骰子。"})
    judge(root, "two")
    assert wave.main(["finish"]) == 0
    assert status(root) == ["completed", "completed", "in_progress", "not_started"]
    done = [(root / f"{DOCS}/rules/{name}.md").read_text(encoding="utf-8") for name in ("one", "two")]
    assert "擲 1 顆骰子。" in done[0]
    assert all(SHARED_ZH in text for text in done)  # the recurring line has one translation now
    assert SHARED in (root / "data/source/rules/one.md").read_text(encoding="utf-8")
    assert "| Fallen | 倒下者 | 也可譯殞落者 | rules/one.md |" in (root / wave.TERMS_NOTE).read_text(encoding="utf-8")
    assert "| rules/one.md | The one rule | 骰數與表格不同 |" in (root / wave.ERRORS_NOTE).read_text(encoding="utf-8")
    assert not Path(f"{draft_of(root, 'one')}.review.json").exists()

    capsys.readouterr()
    assert wave.main(["start", "--size", "1"]) == 0  # finished pages hand their wording on
    later = json.loads(capsys.readouterr().out)
    assert f"- {SHARED}\n  {SHARED_ZH}" in Path(later[0]["brief"]).read_text(encoding="utf-8")


def test_unsettled_findings_keep_the_chapter_open(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    wave.main(["start", "--size", "2"])
    for name in ("one", "two"):
        translate(root, name)
    judge(root, "one",
          {"severity": "minor", "problem": "語氣", "old": "擲骰子。", "new": "擲骰。"},
          {"severity": "major", "problem": "誤譯", "old": "不在草稿裡", "new": "x"})
    judge(root, "two", {"severity": "minor", "problem": "可省略"})
    assert wave.main(["finish"]) == 1
    assert status(root)[:2] == ["in_progress", "completed"]
    assert "擲骰。" in draft_of(root, "one").read_text(encoding="utf-8")
    left = json.loads(Path(f"{draft_of(root, 'one')}.review.json").read_text(encoding="utf-8"))
    assert [f["problem"] for f in left["findings"]] == ["誤譯"] and left["applied"] == 1
    judge(root, "one")
    assert wave.main(["finish"]) == 0
    assert status(root)[0] == "completed"


def test_dropped_paragraph_never_reaches_the_reviewer(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    wave.main(["start", "--size", "1"])
    path = draft_of(root, "one")
    path.write_text(f"---\ntitle: 一\n---\n\n## 規則\n\n{SHARED_ZH}\n", encoding="utf-8")
    assert stages(root) == {"one": "invalid"}
    capsys.readouterr()
    assert wave.main(["review"]) == 1
    assert json.loads(capsys.readouterr().out) == []


def test_start_refuses_finished_and_unknown_pages(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (root / f"{DOCS}/rules/one.md").write_text("已經翻好的規則。\n", encoding="utf-8")
    assert wave.main(["start", f"{DOCS}/rules/one.md"]) == 1
    assert wave.main(["start", f"{DOCS}/rules/none.md"]) == 1
    assert status(root) == ["not_started"] * 4


def test_second_writeback_does_not_replace_the_kept_source(root: Path) -> None:
    page = f"{DOCS}/rules/one.md"
    for text in ("第一次的譯文。\n", "第二次的譯文。\n"):
        draft.cmd_path(page, "translate")
        draft_of(root, "one").write_text(text, encoding="utf-8")
        draft.cmd_writeback(page, "translate")
    assert (root / page).read_text(encoding="utf-8") == "第二次的譯文。\n"
    assert SHARED in (root / "data/source/rules/one.md").read_text(encoding="utf-8")


def test_glosses_stay_where_each_page_had_them() -> None:
    old = "擲骰時加上*強韌*（Toughness）的數值"
    assert recurring_lines.bare(old) == "擲骰時加上*強韌*的數值"
    assert recurring_lines.with_glosses("擲骰並加上*強韌*的數值", old) == "擲骰並加上*強韌*（Toughness）的數值"


def test_unify_leaves_linked_lines_for_a_person(root: Path) -> None:
    pages = []
    for name, text in (("one", SHARED_ZH), ("two", SHARED_ZH), ("three", "英雄倒下時，[盟友](/x/)全體立刻行動。")):
        page = f"{DOCS}/rules/{name}.md"
        kept = root / f"data/source/rules/{name}.md"
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text((root / page).read_text(encoding="utf-8"), encoding="utf-8")
        (root / page).write_text(f"---\ntitle: 一\n---\n\n## 規則 {name}\n\n{text}\n\n擲骰子。\n", encoding="utf-8")
        pages.append((page, root / page, True))
    remarks = recurring_lines.unify(root, pages, [path for _, path, _ in pages], write=True)
    assert "請手動修改" in "".join(remarks)
    assert "[盟友](/x/)" in pages[2][1].read_text(encoding="utf-8")


def test_a_settled_finding_no_longer_blocks(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert wave.main(["start", "--size", "1"]) == 0
    translate(root, "one")
    judge(root, "one", {"severity": "critical", "problem": "整段順序不對"}, {"severity": "minor", "problem": "用詞", "old": "擲骰子。", "new": "擲一顆骰。"})
    assert wave.main(["finish"]) == 1
    page = f"{DOCS}/rules/one.md"
    assert wave.main(["finish", "--settled", page]) == 0
    assert "擲一顆骰。" in (root / page).read_text(encoding="utf-8")
    kept = json.loads((root / ".state/translate/done/rules/one.md.review.json").read_text(encoding="utf-8"))
    assert [finding["problem"] for finding in kept["settled"]] == ["整段順序不對"]
    assert wave.main(["finish", "--settled", page]) == 1


def test_terms_of_one_page_are_left_out_and_pairs_are_split(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert wave.main(["start", "--size", "1"]) == 0
    translate(root, "one", report={"terms": [{"source": "Ally / Rule", "zh": "盟友／規則"}, {"source": "One", "zh": "其一"}]})
    capsys.readouterr()
    assert wave.main(["terms"]) == 0
    shown = capsys.readouterr()
    assert [line.split("\t")[:2] for line in shown.out.splitlines()[1:]] == [["Ally", "盟友"], ["Rule", "規則"]]
    assert "One" in shown.err
    assert wave.main(["terms", "--all"]) == 0
    assert "One\t其一" in capsys.readouterr().out


def test_headings_are_listed_but_not_unified(root: Path) -> None:
    for name, title in (("one", "行動"), ("two", "行動表")):
        page = root / f"{DOCS}/rules/{name}.md"
        kept = root / f"data/source/rules/{name}.md"
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(f"---\ntitle: X\n---\n\n## Actions\n\n{SHARED}\n", encoding="utf-8")
        page.write_text(f"---\ntitle: 甲\n---\n\n## {title}\n\n{SHARED_ZH}\n", encoding="utf-8")
    paths = [root / f"{DOCS}/rules/{name}.md" for name in ("one", "two")]
    pages = [(path.relative_to(root).as_posix(), path, True) for path in paths]
    remarks = recurring_lines.unify(root, pages, paths, write=True)
    assert any("標題只列出不改" in remark for remark in remarks)
    assert ["行動" in path.read_text(encoding="utf-8") for path in paths] == [True, True]
    assert "## 行動表" in paths[1].read_text(encoding="utf-8")
