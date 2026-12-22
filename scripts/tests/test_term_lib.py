"""Check terminology matching and counting with uv run pytest scripts/tests/test_term_lib.py."""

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


@pytest.mark.skipif(not tl.SPACY_AVAILABLE, reason="spaCy is not installed")
@pytest.mark.parametrize("term", ["flesh wound", "crew", "one-shot", "burning", "agenda", "opera", "stamina", "brass"])
def test_canonical_term_key_keeps_words_that_are_not_plural(term):
    assert tl.canonical_term_key(term) == term


@pytest.mark.skipif(not (tl.SPACY_AVAILABLE and tl.INFLECT_AVAILABLE), reason="spaCy or inflect is not installed")
@pytest.mark.parametrize(
    ("term", "expected"),
    [("basic moves", "basic move"), ("wolves", "wolf"), ("cities", "city"), ("desperados", "desperado"), ("children", "child")],
)
def test_canonical_term_key_still_singularizes_plurals(term, expected):
    assert tl.canonical_term_key(term) == expected


@pytest.mark.parametrize(("key", "text"), [("Founder's Key", "The Founder\u2019s Key."), ("Founder\u2019s Key", "The Founder's Key.")])
def test_term_matching_ignores_the_apostrophe_style(key, text):
    assert tl.find_term_spans(text, key) == [(4, 17)]


def test_glossary_key_reuses_an_entry_with_the_other_apostrophe():
    glossary = {"_meta": {}, "Founder\u2019s Key": {"zh": "創始者之鑰"}}
    assert tl.glossary_key(glossary, "Founder's Key") == "Founder\u2019s Key"
    assert tl.glossary_key({"_meta": {}}, "Founder's Key") == "Founder's Key"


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


def test_wound_matches_noun_forms_but_not_wind() -> None:
    corpus = {"weather.md": "The Wind blows.", "injury.md": "Mark two wounds."}
    expected = (1, {"injury.md": 1})
    assert tl.count_term(corpus, "Wound") == expected
    assert tl.count_terms_batch(corpus, ["Wound"])["Wound"] == expected


@pytest.mark.parametrize("term", ["+1", "6+", "AC (Base)"])
def test_punctuation_trimmed_lemma_does_not_duplicate_surface_hit(term: str) -> None:
    assert tl.find_term_spans(term, term) == [(0, len(term))]


def test_batch_counts_each_query_once_even_with_duplicate_keys() -> None:
    corpus = {"a.md": "Roll one die.", "b.md": "Roll two dice."}
    assert tl.count_terms_batch(corpus, ["die", "die"]) == {"die": (2, {"a.md": 1, "b.md": 1})}


def test_batch_counts_heading_bold_and_prose_in_each_file() -> None:
    corpus = {"a.md": "#### Traits", "b.md": "Pick a trait.", "c.md": "**Traits:** Pick a trait."}
    expected = (4, {"a.md": 1, "b.md": 1, "c.md": 2})
    assert tl.count_term(corpus, "trait") == expected
    assert tl.count_terms_batch(corpus, ["trait"])["trait"] == expected


@pytest.mark.skipif(not tl.SPACY_AVAILABLE, reason="spaCy is not installed")
def test_batch_includes_surface_only_files_alongside_lemma_hits() -> None:
    # The tokenizer can leave a compact Markdown row in one token.
    corpus = {"a.md": "|Name|Moves|", "b.md": "Keep moving."}
    expected = (2, {"a.md": 1, "b.md": 1})
    assert tl.count_term(corpus, "move") == expected
    assert tl.count_terms_batch(corpus, ["move", "Name"])["move"] == expected


@pytest.mark.skipif(not tl.SPACY_AVAILABLE, reason="spaCy is not installed")
def test_mixed_surface_and_lemma_hits_have_unique_ordered_offsets() -> None:
    content = "|Name|Moves|\nKeep moving. Make a move.\n|Name|Moves|"
    spans = tl.find_term_spans(content, "move")
    assert [content[start:end] for start, end in spans] == ["Moves", "moving", "move", "Moves"]
    corpus = {"a.md": content}
    assert tl.count_terms_batch(corpus, ["move", "Name"])["move"] == (4, {"a.md": 4})


def test_batch_without_spacy_uses_only_surface_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tl, "SPACY_AVAILABLE", False)
    corpus = {"a.md": "Roll the resting die. Two resting dice remain."}
    assert tl.count_terms_batch(corpus, ["resting die", "die", "die"]) == {
        "resting die": (2, {"a.md": 2}),
        "die": (2, {"a.md": 2}),
    }


def test_unexpected_lemma_errors_are_not_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_text: str) -> None:
        raise RuntimeError("broken lemmatizer")

    monkeypatch.setattr(tl, "SPACY_AVAILABLE", True)
    monkeypatch.setattr(tl, "parse_doc", fail)
    with pytest.raises(RuntimeError, match="broken lemmatizer"):
        tl.canonical_term_key("Moves")


def test_find_term_spans_matches_cjk_term_inside_cjk_prose():
    # Chinese prose has no inter-word spaces; token-based matching must not be
    # used for CJK terms or embedded occurrences are invisible.
    content = "每位冒險者都會獲得一個屬性值。冒險者可以行動。"
    spans = tl.find_term_spans(content, "冒險者")
    assert [content[start:end] for start, end in spans] == ["冒險者", "冒險者"]


def test_find_term_spans_cjk_matches_without_spacy(monkeypatch):
    monkeypatch.setattr(tl, "SPACY_AVAILABLE", False)
    spans = tl.find_term_spans("這裡出現典獄長一詞。", "典獄長")
    assert len(spans) == 1


def test_count_terms_batch_counts_cjk_terms():
    corpus = {"docs/a.md": "冒險者前進。冒險者休息。守密人觀察。"}
    results = tl.count_terms_batch(corpus, ["冒險者", "守密人"])
    assert results["冒險者"][0] == 2
    assert results["冒險者"][1] == {"docs/a.md": 2}
    assert results["守密人"][0] == 1


@pytest.mark.parametrize(
    ("content", "term", "expected"),
    [
        ("擲d6骰子。", "骰子", ["骰子"]),
        ("失去3點生命。", "點", ["點"]),
        ("扣除HP值。", "hp值", ["HP值"]),
        ("扣除HP值。", "P值", []),
        ("使用守密人GMs。", "守密人GM", []),
    ],
)
def test_cjk_terms_match_beside_latin_text_and_keep_latin_boundaries(content, term, expected):
    assert [content[s:e] for s, e in tl.find_term_spans(content, term)] == expected


def test_forbidden_variant_inside_approved_translation_is_not_a_hit():
    content = "恢復生命值。失去生命。"
    spans = tl.find_forbidden_spans(content, "生命", ["生命值"])
    assert spans == [(8, 10)]
    assert tl.find_forbidden_spans(content, "生命", ["生命"]) == [(2, 4), (8, 10)]
