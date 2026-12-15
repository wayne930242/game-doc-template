from __future__ import annotations

import pytest

import _term_lib as tl


def test_canonical_term_key_collapses_whitespace_and_singularizes_last_token(monkeypatch):
    monkeypatch.setattr(tl, "_singularize_token", lambda _token: "Move")
    assert tl.canonical_term_key("  Basic   Moves  ") == "Basic Move"


@pytest.mark.skipif(not tl.SPACY_AVAILABLE, reason="spaCy is not installed")
@pytest.mark.parametrize(
    ("term", "expected"),
    [
        ("Shade-wolf", "Shade-wolf"),
        ("Shade-wolves", "Shade-wolf"),
        ("Mimir-strix", "Mimir-strix"),
        ("Dread-hare", "Dread-hare"),
        ("Goliath's Mimic", "Goliath's Mimic"),
    ],
)
def test_canonical_term_key_keeps_every_part_of_hyphenated_words(term, expected):
    assert tl.canonical_term_key(term) == expected


def test_canonical_term_key_returns_empty_for_blank():
    assert tl.canonical_term_key("   ") == ""


def test_parse_doc_expands_nlp_max_length_for_large_text(monkeypatch):
    class FakeNLP:
        def __init__(self) -> None:
            self.max_length = 1_000_000

        def __call__(self, text: str) -> dict[str, int]:
            if len(text) > self.max_length:
                raise ValueError("text exceeds max_length")
            return {"length": len(text)}

    large_text = "a" * 1_000_010
    fake_nlp = FakeNLP()

    monkeypatch.setattr(tl, "SPACY_AVAILABLE", True)
    monkeypatch.setattr(tl, "get_nlp", lambda: fake_nlp)
    monkeypatch.setattr(tl, "_DOC_CACHE", {})

    doc = tl.parse_doc(large_text)

    assert doc == {"length": len(large_text)}
    assert fake_nlp.max_length >= len(large_text)


def test_extract_candidates_fallback_without_spacy(monkeypatch):
    monkeypatch.setattr(tl, "SPACY_AVAILABLE", False)
    result = tl.extract_candidates({"docs/a.md": "Move move harm move"}, min_frequency=2)
    assert "move" in {item["normalized"] for item in result}


def test_count_term_fallback_case_insensitive(monkeypatch):
    monkeypatch.setattr(tl, "SPACY_AVAILABLE", False)
    monkeypatch.setattr(tl, "INFLECT_AVAILABLE", False)

    total, files = tl.count_term({"docs/a.md": "move MOVE moves"}, "move")

    assert total == 2
    assert files["docs/a.md"] == 2


def test_is_managed_term_requires_flag_or_approved_status():
    assert tl.is_managed_term("Move", {"is_term": True}) is True
    assert tl.is_managed_term("Move", {"status": "approved"}) is True
    assert tl.is_managed_term("Move", {"status": "candidate"}) is False
    assert tl.is_managed_term("Move", None) is False


def test_count_term_matches_term_inside_markdown_table_cell():
    if not tl.SPACY_AVAILABLE:
        import pytest

        pytest.skip("spaCy not available")

    corpus = {
        "docs/a.md": (
            "| Faction | Ally |\n"
            "| --- | --- |\n"
            "| Bolia | Naus |\n"
        )
    }

    total, files = tl.count_term(corpus, "Bolia")

    assert total == 1
    assert files["docs/a.md"] == 1


def test_normalized_tokens_strips_markdown_table_pipes_from_edges(monkeypatch):
    if not tl.SPACY_AVAILABLE:
        import pytest

        pytest.skip("spaCy not available")

    doc = tl.parse_doc("| Bolia | Naus |")
    tokens = tl._normalized_tokens(doc)
    norms = [t["norm"] for t in tokens]

    assert "bolia" in norms
    assert "naus" in norms
    assert not any(norm.startswith("|") or norm.endswith("|") for norm in norms)


def test_count_term_matches_heading_and_bold_inflections():
    if not tl.SPACY_AVAILABLE:
        import pytest

        pytest.skip("spaCy not available")
    corpus = {
        "a.md": "#### Traits\n\n- **Traits:** Works in teams.\n- **Increased damage** — +1.\nHit Points are tracked. Sailor Scouts rock.",
    }
    assert tl.count_term(corpus, "Traits")[0] >= 2
    assert tl.count_term(corpus, "Increased damage")[0] == 1
    assert tl.count_term(corpus, "Hit Points")[0] == 1
    assert tl.count_term(corpus, "Sailor Scouts")[0] == 1
    batch = tl.count_terms_batch(corpus, ["Traits", "Increased damage", "Hit Points"])
    assert batch["Traits"][0] >= 2 and batch["Increased damage"][0] == 1


def _simulate_spacy_lemma_miss(monkeypatch):
    """Lemmas are context-dependent ("resting die" -> "rest die" alone, but not in prose)."""
    monkeypatch.setattr(tl, "SPACY_AVAILABLE", True)
    monkeypatch.setattr(tl, "parse_doc", lambda _content: None)
    monkeypatch.setattr(tl, "_normalized_tokens", lambda _doc: [{"norm": "x", "start": 0, "end": 1}] * 3)
    monkeypatch.setattr(tl, "_term_norms", lambda _term: ["no-match"])


def test_find_term_spans_falls_back_to_surface_form_when_lemma_misses(monkeypatch):
    _simulate_spacy_lemma_miss(monkeypatch)
    content = "Roll the resting die. Two resting dice remain."

    spans = tl.find_term_spans(content, "resting die")

    assert [content[s:e].lower() for s, e in spans] == ["resting die", "resting dice"]


def test_count_terms_batch_falls_back_to_surface_form_when_lemma_misses(monkeypatch):
    _simulate_spacy_lemma_miss(monkeypatch)
    corpus = {"docs/a.md": "Roll the resting die.", "docs/b.md": "nothing here"}

    results = tl.count_terms_batch(corpus, ["resting die", "absent term"])

    assert results["resting die"] == (1, {"docs/a.md": 1})
    assert results["absent term"] == (0, {})
