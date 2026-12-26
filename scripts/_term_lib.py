#!/usr/bin/env python3
"""Shared helpers for terminology scripts."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from json import JSONDecodeError
from pathlib import Path
from typing import Any

try:
    import spacy
    from spacy.lang.en import English
    from spacy.lang.en.stop_words import STOP_WORDS as SPACY_STOP_WORDS
    from spacy.tokens import Doc
    SPACY_AVAILABLE = True
except ImportError:
    spacy = None  # type: ignore[assignment]
    English = Any  # type: ignore[assignment]
    SPACY_STOP_WORDS = set()  # type: ignore[assignment]
    Doc = Any  # type: ignore[assignment]
    SPACY_AVAILABLE = False

try:
    import inflect
    INFLECT = inflect.engine()
    INFLECT_AVAILABLE = True
except ImportError:
    INFLECT = None
    INFLECT_AVAILABLE = False

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DOCS_ROOT = PROJECT_ROOT / "docs" / "src" / "content" / "docs"
DEFAULT_MARKDOWN_ROOT = PROJECT_ROOT / "data" / "markdown"
DEFAULT_GLOSSARY = PROJECT_ROOT / "glossary.json"
DEFAULT_GLOSSARY_SCHEMA = PROJECT_ROOT / "glossary.schema.json"
CACHE_DIR = PROJECT_ROOT / ".cache" / "terminology"
CAL_CACHE = CACHE_DIR / "calculation.json"
INDEX_CACHE = CACHE_DIR / "index.json"
CANDIDATE_CACHE = CACHE_DIR / "candidates.json"

WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'_-]{2,}")
# CJK prose has no inter-word spaces, so both the spaCy-English and the
# word-boundary-regex matching paths see a whole Han run as one token and can
# never find a term embedded mid-sentence. Terms containing any CJK character
# must be matched by plain substring search instead.
CJK_CHAR_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "you", "your",
    "not", "can", "all", "any", "into", "use", "using", "each", "when", "then",
    "will", "its", "they", "their", "but", "was", "have", "has", "had", "were",
}
FUNCTION_POS = {
    "ADP",   # prepositions
    "AUX",   # auxiliary verbs
    "CCONJ", # coordinating conjunctions
    "DET",   # determiners/articles
    "PART",  # particles
    "PRON",  # pronouns
    "SCONJ", # subordinating conjunctions
    "PUNCT",
    "SPACE",
}

# Singular in English although the lookup table and inflect treat them as Latin plurals.
SINGULAR_LATIN = {"agenda", "opera", "stamina"}
APOSTROPHES = str.maketrans("\u2018\u2019", "''")

_NLP: English | None = None
_DOC_CACHE: dict[str, Doc] = {}
_NORM_CACHE: dict[int, list[dict[str, Any]]] = {}


def get_nlp() -> English:
    if not SPACY_AVAILABLE:
        raise RuntimeError("spaCy is not available")
    global _NLP
    if _NLP is not None:
        return _NLP
    try:
        _NLP = spacy.load("en_core_web_sm", disable=["ner", "parser", "textcat"])  # type: ignore[arg-type]
        return _NLP
    except OSError:  # Optional en_core_web_sm package is not installed.
        nlp = English()
        nlp.add_pipe("lemmatizer", config={"mode": "lookup"})
        nlp.initialize()
        _NLP = nlp
        return _NLP


def ensure_cache_dir() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)


def resolve_root(root: Path | None) -> Path:
    if root is not None:
        return root.resolve()
    # Prefer extracted markdown during init flow; fall back to docs content.
    if any(DEFAULT_MARKDOWN_ROOT.rglob("*.md")):
        return DEFAULT_MARKDOWN_ROOT.resolve()
    return DEFAULT_DOCS_ROOT.resolve()


def list_markdown_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(p for p in root.rglob("*.md") if p.is_file())


def read_file(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_corpus(root: Path) -> tuple[dict[str, str], str]:
    root = root.resolve()
    files = list_markdown_files(root)
    corpus: dict[str, str] = {}
    digest = hashlib.sha256()
    for path in files:
        abs_path = path.resolve()
        rel = str(abs_path.relative_to(PROJECT_ROOT))
        content = read_file(path)
        corpus[rel] = content
        digest.update(rel.encode("utf-8"))
        digest.update(b"\n")
        digest.update(sha256_text(content).encode("utf-8"))
        digest.update(b"\n")
    return corpus, digest.hexdigest()


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except JSONDecodeError:
        # Corrupted cache should not break workflows.
        return default


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_glossary(path: Path) -> dict[str, Any]:
    data = load_json(path, {"_meta": {"description": "術語表", "updated": ""}})
    if "_meta" not in data:
        data["_meta"] = {"description": "術語表", "updated": ""}
    return data


def save_glossary(path: Path, glossary: dict[str, Any]) -> None:
    save_json(path, glossary)


def is_managed_term(term: str, entry: dict[str, Any] | None) -> bool:
    if not entry:
        return False
    if entry.get("is_term") is True:
        return True
    status = str(entry.get("status", "")).lower()
    return status == "approved"


def _match_case(source: str, target: str) -> str:
    if source.isupper():
        return target.upper()
    if source.istitle():
        return target.title()
    return target


def _is_plural_of(word: str, singular: str) -> bool:
    """Tell a plural from an unrelated lemma: the lookup table maps crew to crow and shot to shoot."""
    word, singular = word.lower(), singular.lower()
    if word in SINGULAR_LATIN:
        return False
    if word.endswith("s") and word.startswith(singular):
        return True
    return bool(INFLECT_AVAILABLE and INFLECT is not None and INFLECT.plural_noun(singular) == word)


def _singularize_token(token: str) -> str:
    if SPACY_AVAILABLE:
        doc = parse_doc(token)
        # Hyphenated or apostrophized words split into several tokens
        # (e.g. Shade-wolf); only the last word takes the plural.
        words = [tok for tok in doc if not (tok.is_space or tok.is_punct)]
        if words:
            last = words[-1]
            lemma = (last.lemma_ or last.text).strip()
            if not lemma or not _is_plural_of(last.text, lemma):
                return token
            end = last.idx + len(last.text)
            return token[: last.idx] + _match_case(last.text, lemma) + token[end:]

    if INFLECT_AVAILABLE and INFLECT is not None:
        singular = INFLECT.singular_noun(token)
        if isinstance(singular, str) and singular:
            if singular.lower() != token.lower():
                cmp = INFLECT.compare_nouns(singular, token)
                if cmp in {"s:p", "eq"}:
                    return _match_case(token, singular)
    return token


def canonical_term_key(term: str) -> str:
    cleaned = " ".join(term.strip().split())
    if not cleaned:
        return cleaned
    parts = cleaned.split(" ")
    parts[-1] = _singularize_token(parts[-1])
    return " ".join(parts)


def fold_apostrophes(text: str) -> str:
    """Spell curly apostrophes straight; the length stays the same, so spans still fit the text."""
    return text.translate(APOSTROPHES)


def glossary_key(glossary: dict[str, Any], term: str) -> str:
    """Return the key for a term, reusing an entry that differs only in its apostrophes."""
    key = canonical_term_key(term)
    if key in glossary:
        return key
    folded = fold_apostrophes(key)
    return next((name for name in glossary if fold_apostrophes(name) == folded), key)


def _doc_key(text: str) -> str:
    return sha256_text(text)


def parse_doc(text: str) -> Doc:
    if not SPACY_AVAILABLE:
        raise RuntimeError("spaCy is not available")
    key = _doc_key(text)
    cached = _DOC_CACHE.get(key)
    if cached is not None:
        return cached
    nlp = get_nlp()
    required_max_length = len(text) + 1
    if getattr(nlp, "max_length", 0) < required_max_length:
        nlp.max_length = required_max_length
    doc = nlp(text)
    _DOC_CACHE[key] = doc
    return doc


def _strip_non_alnum_edges(text: str) -> tuple[str, int, int]:
    """Strip leading/trailing non-alphanumeric characters (e.g. Markdown table
    pipes) that spaCy's tokenizer leaves attached, such as ``|Bolia|``."""
    first: int | None = None
    last: int | None = None
    for i, ch in enumerate(text):
        if ch.isalnum():
            if first is None:
                first = i
            last = i
    if first is None:
        return "", 0, len(text)
    return text[first : last + 1], first, len(text) - last - 1


def _normalized_tokens(doc: Doc) -> list[dict[str, Any]]:
    key = id(doc)
    cached = _NORM_CACHE.get(key)
    if cached is not None:
        return cached
    tokens: list[dict[str, Any]] = []
    for tok in doc:
        if tok.is_space or tok.is_punct:
            continue
        text = tok.text
        core, lead, trail = _strip_non_alnum_edges(text)
        if not core:
            continue
        # Keep the original lemma: reparsing a lowercased "Wound" yields "wind".
        # A token with attached Markdown punctuation has no useful lemma.
        norm = core.lower() if lead or trail else (tok.lemma_ or tok.lower_).lower()
        tokens.append({"norm": norm, "start": tok.idx + lead, "end": tok.idx + len(text) - trail})
    _NORM_CACHE[key] = tokens
    return tokens


def _term_norms(term: str) -> list[str]:
    doc = parse_doc(term)
    parts = _normalized_tokens(doc)
    return [p["norm"] for p in parts]


def _token_variants_inflect(token: str) -> set[str]:
    variants = {token}
    if not INFLECT_AVAILABLE or INFLECT is None:
        return variants

    plural = INFLECT.plural_noun(token)
    if isinstance(plural, str) and plural and plural.lower() != token.lower():
        cmp = INFLECT.compare_nouns(token, plural)
        if cmp in {"s:p", "eq"}:
            variants.add(plural)

    singular = INFLECT.singular_noun(token)
    if isinstance(singular, str) and singular and singular.lower() != token.lower():
        cmp = INFLECT.compare_nouns(singular, token)
        if cmp in {"s:p", "eq"}:
            variants.add(singular)

    return variants


def _surface_forms(term: str) -> set[str]:
    tokens = term.split()
    if not tokens:
        return set()
    tails = _token_variants_inflect(tokens[-1])
    if len(tokens) == 1:
        return tails
    head = " ".join(tokens[:-1])
    return {f"{head} {tail}" for tail in tails} | {term}


# Match the fallback's word boundaries independently of spaCy: an entire
# Markdown row such as |Name|Moves| can be a single spaCy token.
_SURFACE_START = re.compile(r"(?<![A-Za-z0-9_])(?:[A-Za-z0-9_]+|\S)", re.IGNORECASE)


def _contains_cjk(text: str) -> bool:
    return bool(CJK_CHAR_RE.search(text))


def _cjk_pattern(term: str) -> re.Pattern[str]:
    """Match a CJK term anywhere in a Han run, but keep word boundaries on its Latin edges."""
    tail = term.split()[-1]
    forms = {term} if _contains_cjk(tail) else _surface_forms(term)
    union = "|".join(re.escape(form) for form in sorted(forms, key=len, reverse=True))
    start = r"(?<![A-Za-z0-9_])" if re.match(r"[A-Za-z0-9_]", term) else ""
    end = r"(?![A-Za-z0-9_])" if re.search(r"[A-Za-z0-9_]$", term) else ""
    return re.compile(rf"{start}(?:{union}){end}", re.IGNORECASE)


class _TermMatcher:
    """Index both kinds of matches once, then merge by source span per file."""

    def __init__(self, terms: Iterable[str]) -> None:
        self.lemmas: dict[str, list[tuple[str, list[str]]]] = defaultdict(list)
        self.surfaces: dict[str, dict[str, re.Pattern[str]]] = defaultdict(dict)
        self.cjk: dict[str, re.Pattern[str]] = {}
        for term in terms:
            spelling = fold_apostrophes(term)
            if _contains_cjk(term):
                self.cjk[term] = _cjk_pattern(spelling)
                continue
            if SPACY_AVAILABLE:
                norms = _term_norms(spelling)
                if not norms:
                    continue
                self.lemmas[norms[0]].append((term, norms))

            forms = _surface_forms(spelling)
            union = "|".join(re.escape(form) for form in sorted(forms, key=len, reverse=True))
            pattern = re.compile(rf"(?:{union})(?![A-Za-z0-9_])", re.IGNORECASE)
            for form in forms:
                if first := _SURFACE_START.match(form):
                    self.surfaces[first.group().lower()][term] = pattern

    def find(self, content: str) -> dict[str, set[tuple[int, int]]]:
        content = fold_apostrophes(content)
        hits: dict[str, set[tuple[int, int]]] = defaultdict(set)
        for term, pattern in self.cjk.items():
            spans = {match.span() for match in pattern.finditer(content)}
            if spans:
                hits[term] = spans
        if self.lemmas:
            tokens = _normalized_tokens(parse_doc(content))
            norms = [token["norm"] for token in tokens]
            for i, norm in enumerate(norms):
                for term, expected in self.lemmas.get(norm, ()):
                    end = i + len(expected)
                    if norms[i:end] == expected:
                        hits[term].add((tokens[i]["start"], tokens[end - 1]["end"]))

        # A lemma hit cannot rule out other occurrences with different lemmas
        # in the same file (for example, a capitalized heading and body text).
        if not self.surfaces:
            return hits
        for first in _SURFACE_START.finditer(content):
            candidates = self.surfaces.get(first.group().lower())
            if not candidates:
                continue
            for term, pattern in candidates.items():
                match = pattern.match(content, first.start())
                if not match:
                    continue
                # Prefer the complete spelling over a punctuation-trimmed
                # lemma span at this position (e.g. "+1" versus "1").
                start, end = match.span()
                if not content[start].isalnum() or not content[end - 1].isalnum():
                    _, lead, trail = _strip_non_alnum_edges(match.group())
                    hits[term].discard((start + lead, end - trail))
                hits[term].add((start, end))
        return hits


def find_term_spans(content: str, term: str) -> list[tuple[int, int]]:
    return sorted(_TermMatcher([term]).find(content).get(term, ()))


def approved_translations(glossary: dict[str, Any]) -> list[str]:
    """Return the zh translations of all managed glossary entries."""
    return [
        entry["zh"] for term, entry in glossary.items()
        if term != "_meta" and is_managed_term(term, entry) and entry.get("zh")
    ]


def find_forbidden_spans(content: str, forbidden: str, approved: Iterable[str]) -> list[tuple[int, int]]:
    """Find a forbidden variant, ignoring hits inside a longer approved translation.

    Forbidding 生命 must not flag the approved 生命值.
    """
    spans = find_term_spans(content, forbidden)
    needle = forbidden.casefold()
    longer = {zh for zh in approved if needle in zh.casefold() and needle != zh.casefold()}
    if not spans or not longer:
        return spans
    covers = [span for zh in longer for span in find_term_spans(content, zh)]
    return [(s, e) for s, e in spans if not any(cs <= s and e <= ce for cs, ce in covers)]


def count_term(corpus: dict[str, str], term: str) -> tuple[int, dict[str, int]]:
    return count_terms_batch(corpus, [term])[term]


def count_terms_batch(
    corpus: dict[str, str], terms: list[str]
) -> dict[str, tuple[int, dict[str, int]]]:
    """Count each distinct query once, regardless of how many entries use it."""
    files: dict[str, dict[str, int]] = {term: {} for term in terms}
    matcher = _TermMatcher(files)
    for rel, content in corpus.items():
        for term, spans in matcher.find(content).items():
            files[term][rel] = len(spans)
    return {term: (sum(counts.values()), counts) for term, counts in files.items()}


def sample_contexts(corpus: dict[str, str], term: str, limit: int = 5) -> list[str]:
    contexts: list[str] = []
    for rel, content in corpus.items():
        for start_idx, end_idx in find_term_spans(content, term):
            start = max(0, start_idx - 24)
            end = min(len(content), end_idx + 24)
            snippet = content[start:end].replace("\n", " ")
            contexts.append(f"{rel}: ...{snippet}...")
            if len(contexts) >= limit:
                return contexts
    return contexts


def extract_candidates(corpus: dict[str, str], min_frequency: int = 2) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    surfaces: defaultdict[str, Counter[str]] = defaultdict(Counter)
    if SPACY_AVAILABLE:
        combined_stopwords = {w.lower() for w in SPACY_STOP_WORDS} | STOPWORDS
        for content in corpus.values():
            doc = parse_doc(content)
            for tok in doc:
                if tok.is_space or tok.is_punct:
                    continue
                # If POS is available, keep only noun-like candidates.
                # If POS is unavailable (lightweight pipeline), fall back to lexical filtering.
                if tok.pos_:
                    if tok.pos_ in FUNCTION_POS:
                        continue
                    if tok.pos_ not in {"NOUN", "PROPN"}:
                        continue
                lemma = (tok.lemma_ or tok.text).strip().lower()
                if not lemma or lemma in combined_stopwords:
                    continue
                if len(lemma) < 3:
                    continue
                if not re.match(r"^[a-z][a-z0-9'_-]*$", lemma):
                    continue
                counts[lemma] += 1
                surfaces[lemma][tok.text] += 1
    else:
        for content in corpus.values():
            for token in WORD_RE.findall(content):
                key = token.lower()
                if key in STOPWORDS:
                    continue
                counts[key] += 1
                surfaces[key][token] += 1
    results: list[dict[str, Any]] = []
    for key, cnt in counts.items():
        if cnt < min_frequency:
            continue
        surface = surfaces[key].most_common(1)[0][0]
        results.append({"term": surface, "normalized": key, "count": cnt})
    results.sort(key=lambda x: (-x["count"], x["normalized"]))
    return results
