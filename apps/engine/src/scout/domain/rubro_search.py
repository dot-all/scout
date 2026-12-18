import re
from dataclasses import dataclass
from difflib import get_close_matches
from functools import cache

from scout.domain.catalogs import Rubro, Segment, rubros, segments
from scout.domain.text import normalize

NAME_WEIGHT = 3
FAMILY_WEIGHT = 2
SEGMENT_WEIGHT = 1
SHORT_WORD = 3
TYPO_CUTOFF = 0.85
LEADING_WORD_BONUS = 2
MAX_SEGMENT_HITS = 3

# Everyday words people type that the official catalog never uses, mapped to
# terms that do appear in it. Every target is checked by a test.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "camion": ("vehiculos", "carga"),
    "bus": ("pasajeros carretera",),
    "microbus": ("pasajeros carretera",),
    "taxi": ("pasajeros carretera",),
    "pasaje": ("pasajeros",),
    "flete": ("carga",),
    "comida": ("comedor banquetes", "catering", "alimentos"),
    "almuerzo": ("comedor banquetes", "catering", "alimentos"),
    "colacion": ("comedor banquetes", "catering", "alimentos"),
    "vivere": ("alimentos",),
    "aseo": ("limpieza",),
    "notebook": ("computadores",),
    "laptop": ("computadores",),
    "pc": ("computadores",),
    "toner": ("impresora",),
    "libreria": ("papel escritura",),
    "papeleria": ("papel escritura",),
    "remedio": ("medicamentos", "farmaceuticos"),
    "farmaco": ("medicamentos", "farmaceuticos"),
    "uniforme": ("vestuario", "ropa"),
    "guardia": ("seguridad", "vigilancia"),
    "arriendo": ("alquiler",),
    "bencina": ("combustibles",),
    "petroleo": ("combustibles",),
    "asesoria": ("consultoria",),
    "curso": ("capacitacion", "educacion"),
    "mueble": ("mobiliario",),
    "luz": ("electricidad", "electrica"),
    "area verde": ("jardineria",),
    "marketing": ("publicidad",),
}


@dataclass(frozen=True)
class RubroHit:
    code: str
    name: str
    path: str
    kind: str
    reason: str


@dataclass(frozen=True)
class RubroSearchResult:
    hits: tuple[RubroHit, ...]
    did_you_mean: str | None = None


def stem(word: str) -> str:
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def stems(text: str) -> list[str]:
    return [stem(word) for word in re.findall(r"[a-z0-9]+", normalize(text))]


def covers(token: str, words: list[str]) -> bool:
    if len(token) <= SHORT_WORD:
        return token in words
    return any(word.startswith(token) for word in words)


@dataclass(frozen=True)
class _Indexed:
    rubro: Rubro
    name: list[str]
    family: list[str]
    segment: list[str]


@cache
def _index() -> tuple[_Indexed, ...]:
    return tuple(_Indexed(r, stems(r.name), stems(r.family), stems(r.segment)) for r in rubros())


@cache
def _vocabulary() -> tuple[str, ...]:
    words: set[str] = set()
    for entry in _index():
        words.update(entry.name, entry.family, entry.segment)
    return tuple(sorted(word for word in words if len(word) > 3))


def _score(tokens: list[str], entry: _Indexed) -> int:
    total = 0
    for token in tokens:
        if covers(token, entry.name):
            total += NAME_WEIGHT
            if entry.name[0].startswith(token):
                total += LEADING_WORD_BONUS
        elif covers(token, entry.family):
            total += FAMILY_WEIGHT
        elif covers(token, entry.segment):
            total += SEGMENT_WEIGHT
        else:
            return 0
    return total


def _matching(query: str, reason: str) -> list[RubroHit]:
    tokens = stems(query)
    if not tokens:
        return []
    scored = [(_score(tokens, entry), entry.rubro) for entry in _index()]
    ranked = sorted(
        ((score, rubro) for score, rubro in scored if score),
        key=lambda pair: (-pair[0], pair[1].name),
    )
    hits = [_class_hit(rubro, reason) for _, rubro in ranked]
    return _segment_hits(tokens, reason) + hits


def _class_hit(rubro: Rubro, reason: str) -> RubroHit:
    return RubroHit(
        code=rubro.code,
        name=rubro.name,
        path=f"{rubro.segment} / {rubro.family}",
        kind="class",
        reason=reason,
    )


def _segment_hits(tokens: list[str], reason: str) -> list[RubroHit]:
    found: list[Segment] = [
        segment for segment in segments() if all(covers(t, stems(segment.name)) for t in tokens)
    ]
    return [
        RubroHit(segment.code, segment.name, "Toda la categoría", "segment", reason)
        for segment in found[:MAX_SEGMENT_HITS]
    ]


def _unique(hits: list[RubroHit]) -> list[RubroHit]:
    seen: set[tuple[str, str]] = set()
    unique = []
    for hit in hits:
        if (hit.kind, hit.code) not in seen:
            seen.add((hit.kind, hit.code))
            unique.append(hit)
    return unique


def _correct(query: str) -> str | None:
    vocabulary = _vocabulary()
    corrected = []
    changed = False
    for token in stems(query):
        if token in vocabulary or any(word.startswith(token) for word in vocabulary):
            corrected.append(token)
            continue
        close = get_close_matches(token, vocabulary, n=1, cutoff=TYPO_CUTOFF)
        if not close:
            return None
        corrected.append(close[0])
        changed = True
    return " ".join(corrected) if changed else None


def search_rubros(query: str, limit: int = 15) -> RubroSearchResult:
    """Find rubros by what the user types, falling back to synonyms and typo fixes."""
    direct = _unique(_matching(query, "match"))
    if direct:
        return RubroSearchResult(tuple(direct[:limit]))

    tokens = stems(query)
    phrase = " ".join(tokens)
    related = [phrase] if phrase in SYNONYMS else [t for t in tokens if t in SYNONYMS]
    synonym_hits = _unique(
        [
            hit
            for word in related
            for target in SYNONYMS[word]
            for hit in _matching(target, "synonym")
        ]
    )
    if synonym_hits:
        return RubroSearchResult(tuple(synonym_hits[:limit]))

    corrected = _correct(query)
    if corrected:
        similar = _unique(_matching(corrected, "similar"))
        if similar:
            return RubroSearchResult(tuple(similar[:limit]), did_you_mean=corrected)
    return RubroSearchResult(())
