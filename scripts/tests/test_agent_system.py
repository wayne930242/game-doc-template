"""Structural checks for the agent system: one canonical copy, valid skills, live references."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / ".agents" / "skills"
RULES = ROOT / ".agents" / "rules"
SKILL_LINE_BUDGET = 250
RETIRED_SKILLS = re.compile(r"\b(super-translate|md-review|term-decision|terminology-management|check-consistency)\b")

PROVIDER_ASSIGNMENT = re.compile(
    r"\b(haiku|sonnet|opus|codex|gpt-[\w.]+|gemini|lower-cost|Task tool|Agent tool)\b|\bmodel:",
    re.IGNORECASE,
)
SCRIPT_REF = re.compile(r"\bscripts/([\w/]+\.py)\b")
MD_LINK = re.compile(r"\]\(([^)\s]+)\)")


def agent_documents() -> list[Path]:
    return [ROOT / "AGENTS.md", *sorted(SKILLS.rglob("*.md")), *sorted(RULES.rglob("*.md"))]


def skill_dirs() -> list[Path]:
    return sorted(path.parent for path in SKILLS.glob("*/SKILL.md"))


def frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    assert match, f"{path.relative_to(ROOT)}: missing frontmatter"
    return yaml.safe_load(match.group(1))


def test_canonical_locations_are_real_and_compat_paths_are_symlinks() -> None:
    assert (ROOT / "AGENTS.md").is_file() and not (ROOT / "AGENTS.md").is_symlink()
    assert SKILLS.is_dir() and not SKILLS.is_symlink()
    assert RULES.is_dir() and not RULES.is_symlink()
    links = {
        ROOT / "CLAUDE.md": "AGENTS.md",
        ROOT / ".claude" / "skills": "../.agents/skills",
        ROOT / ".claude" / "rules": "../.agents/rules",
    }
    for link, target in links.items():
        assert link.is_symlink(), f"{link.relative_to(ROOT)} must be a symlink"
        assert link.readlink().as_posix() == target


def test_no_per_agent_copies() -> None:
    for path in (".gemini", ".codex", ".claude/hooks", "openspec", "plans", ".rcc"):
        assert not (ROOT / path).exists(), f"{path} duplicates the canonical agent system"
    assert not list(SKILLS.glob("*/agents/*.yaml"))


@pytest.mark.parametrize("skill", skill_dirs(), ids=lambda path: path.name)
def test_skill_frontmatter_and_size(skill: Path) -> None:
    meta = frontmatter(skill / "SKILL.md")
    assert meta.get("name") == skill.name
    description = meta.get("description") or ""
    assert 0 < len(description) <= 1024
    lines = len((skill / "SKILL.md").read_text(encoding="utf-8").splitlines())
    assert lines <= SKILL_LINE_BUDGET, f"{skill.name}/SKILL.md has {lines} lines; move reference out"


def doc_id(path: Path) -> str:
    return str(path.relative_to(ROOT))


@pytest.mark.parametrize("doc", agent_documents(), ids=doc_id)
def test_relative_links_resolve(doc: Path) -> None:
    broken = [
        target
        for target in MD_LINK.findall(doc.read_text(encoding="utf-8"))
        if not target.startswith(("http://", "https://", "#", "mailto:", "/"))
        and "<" not in target
        and not (doc.parent / target.split("#", 1)[0]).exists()
    ]
    assert broken == []


@pytest.mark.parametrize("doc", agent_documents(), ids=doc_id)
def test_referenced_scripts_exist(doc: Path) -> None:
    text = doc.read_text(encoding="utf-8")
    missing = sorted({name for name in SCRIPT_REF.findall(text) if not (ROOT / "scripts" / name).is_file()})
    assert missing == []


@pytest.mark.parametrize("doc", agent_documents(), ids=doc_id)
def test_skills_leave_model_choice_to_the_coordinator(doc: Path) -> None:
    hits = [
        f"{number}: {line.strip()}"
        for number, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1)
        if PROVIDER_ASSIGNMENT.search(line)
    ]
    assert hits == []


@pytest.mark.parametrize("doc", [*agent_documents(), ROOT / "README.md"], ids=doc_id)
def test_no_references_to_retired_skills(doc: Path) -> None:
    hits = [
        f"{number}: {line.strip()}"
        for number, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1)
        if RETIRED_SKILLS.search(line)
    ]
    assert hits == []
