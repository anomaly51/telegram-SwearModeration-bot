"""Bilingual word recognition. Never save message text or unmatched fragments."""

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from bad_words_list import (
    COMMON_FORMS,
    ENGLISH_MAP,
    ENGLISH_SOFT,
    ENGLISH_SWEARS,
    EXACT_WORDS,
    LEETSPEAK_MAP,
    MASKED_WORDS,
    NEUTRAL_WORDS,
    RARE_RU,
    ROOT_WORDS,
    TRANSLITERATIONS,
)


MAX_RECORDED_WORD_LENGTH = 100
MAX_JOIN = 32
LETTERS = "а-яёa-zі0-9"
TOKEN = re.compile(rf"[{LETTERS}@$]+")
SEPARATOR = re.compile(r"[._*·•–—\-~|/]+")
REPEATED = re.compile(r"(.)\1+")
STRETCHED = re.compile(r"(.)\1{2,}")
LINK = re.compile(
    r"(?<!\w)(?:(?:https?://|www\.|t\.me/)\S+|[\w.+-]{1,64}@[\w.-]{1,253}\.\w+|@[a-z0-9_]+)"
)
MASKS = re.compile(rf"(?<![{LETTERS}])(?:{'|'.join(map(re.escape, MASKED_WORDS))})(?![{LETTERS}])")
PHRASES = {
    word: soft
    for words, soft in ((EXACT_WORDS, False), (NEUTRAL_WORDS, True))
    for word in words
    if " " in word
}
PHRASE = re.compile(
    rf"(?<![{LETTERS}])(?:"
    + "|".join(r"\s+".join(map(re.escape, phrase.split())) for phrase in PHRASES)
    + rf")(?![{LETTERS}])"
)
ROOTS = tuple(dict.fromkeys(root.replace("ё", "е") for root in ROOT_WORDS))


@dataclass(frozen=True)
class SwearCheckResult:
    swear_count: int
    swear_words: list[str]
    neutral_count: int
    neutral_words: list[str]


@dataclass(frozen=True, slots=True)
class Match:
    word: str
    soft: bool = False
    whole: bool = True


def _dictionary(hard, soft):
    words = {word: Match(word, True) for word in soft if " " not in word}
    words.update({word: Match(word) for word in hard if " " not in word})
    for word, found in list(words.items()):
        words.setdefault(word.replace("ё", "е"), found)
    return words


RUSSIAN = _dictionary(EXACT_WORDS + RARE_RU, NEUTRAL_WORDS)
for form in COMMON_FORMS:
    RUSSIAN[form] = Match(form)
    plain = form.replace("ё", "е")
    RUSSIAN.setdefault(plain, Match(plain))
ENGLISH = _dictionary(ENGLISH_SWEARS, ENGLISH_SOFT)
ENGLISH.update({key: Match(value) for key, value in TRANSLITERATIONS.items()})


def _compact_forms(words):
    # Only consult these aliases after seeing a repetition. "as" alone isn't "ass".
    return {REPEATED.sub(r"\1", word): found for word, found in words.items()}


RU_COMPACT = _compact_forms(RUSSIAN)
EN_COMPACT = _compact_forms(ENGLISH)


def _lookup(word: str, dictionary: dict[str, Match], compact: dict[str, Match]) -> Match | None:
    if word in dictionary:
        return dictionary[word]
    if REPEATED.search(word):
        shortened = STRETCHED.sub(r"\1\1", word)
        single = REPEATED.sub(r"\1", word)
        return dictionary.get(shortened) or dictionary.get(single) or compact.get(single)
    return None


def _classify(word: str) -> Match | None:
    # Prices and identifiers like 455 can look like "ass" after substitution.
    if not any(char.isalpha() for char in word):
        return None
    # The two alphabets need different substitutions (e.g. 3 -> е or з).
    if found := _lookup(word.translate(ENGLISH_MAP), ENGLISH, EN_COMPACT):
        return found
    ru = word.translate(LEETSPEAK_MAP)
    if found := _lookup(ru, RUSSIAN, RU_COMPACT):
        return found
    if not ru.isalpha() or ru.isascii():
        return None
    ru = STRETCHED.sub(r"\1", ru)
    if ru.replace("ё", "е").startswith(ROOTS):
        return Match(ru, whole=False)
    compact = REPEATED.sub(r"\1", ru)
    if compact != ru and compact.replace("ё", "е").startswith(ROOTS):
        return Match(compact, whole=False)
    return None


def _prefixes(words):
    return {word[:stop] for word in words for stop in range(1, len(word))}


RU_PREFIXES = _prefixes((*RUSSIAN, *ROOTS))
EN_PREFIXES = _prefixes(ENGLISH)


def _possible_prefix(word: str) -> bool:
    ru = word.translate(LEETSPEAK_MAP).replace("ё", "е")
    en = word.translate(ENGLISH_MAP)
    return (
        ru in RU_PREFIXES
        or en in EN_PREFIXES
        or REPEATED.sub(r"\1", ru) in RU_PREFIXES
        or REPEATED.sub(r"\1", en) in EN_PREFIXES
    )


def _joinable(gap, previous, part):
    if gap.isspace():
        return len(previous) == len(part) == 1
    return SEPARATOR.fullmatch(gap)


def _joined_matches(text, tokens, index, singles, classify, prefix):
    """Try bounded fragments. Spaces join only individually spelled letters."""
    word = tokens[index][0]
    complete = singles[index]
    for end in range(index + 1, min(len(tokens), index + MAX_JOIN)):
        part = tokens[end][0]
        gap = text[tokens[end - 1].end() : tokens[end].start()]
        if len(word) + len(part) > MAX_JOIN or singles[end]:
            break
        if not _joinable(gap, tokens[end - 1][0], part):
            break
        word += part
        found = classify(word) if len(word) >= 3 else None
        if found and found.whole:
            complete = found
            yield end + 1, found
        elif found and not complete:
            yield end + 1, found
        elif not prefix(word):
            break


def _score(found, rest):
    # Maximize letters covered by known spellings. On ties keep compounds intact.
    covered, compounds, roots = rest
    size = len(found.word)
    if found.whole:
        return covered + size, compounds - 1, roots
    return covered, compounds, roots + size


def _choice(text, tokens, index, singles, classify, scores, prefix):
    best = scores[index + 1]
    choice = None
    if single := singles[index]:
        best = _score(single, best)
        choice = index + 1, single
    for end, found in _joined_matches(text, tokens, index, singles, classify, prefix):
        score = _score(found, scores[end])
        if score > best:
            best, choice = score, (end, found)
    return best, choice


def _scan(text: str, classify):
    prefix = lru_cache(maxsize=512)(_possible_prefix)
    tokens = list(TOKEN.finditer(text))
    singles = [classify(token[0]) for token in tokens]
    scores = [(0, 0, 0)] * (len(tokens) + 1)
    choices = {}
    for i in reversed(range(len(tokens))):
        scores[i], choice = _choice(text, tokens, i, singles, classify, scores, prefix)
        if choice:
            choices[i] = choice
    index = 0
    while index < len(tokens):
        if index in choices:
            index, found = choices[index]
            yield found
        else:
            index += 1


def _matches(text: str):
    text = unicodedata.normalize("NFKC", text.casefold())
    text = "".join(char for char in text if unicodedata.category(char) not in {"Cf", "Mn"})
    text = LINK.sub(" , ", text)
    text = MASKS.sub(lambda match: MASKED_WORDS[match[0]], text)
    # Cache only for this message, never retain other users' text.
    classify = lru_cache(maxsize=1024)(_classify)
    start = 0
    for phrase in PHRASE.finditer(text):
        yield from _scan(text[start : phrase.start()], classify)
        yield Match(phrase[0], PHRASES[" ".join(phrase[0].split())])
        start = phrase.end()
    yield from _scan(text[start:], classify)


def check_text_for_swears_detailed(text: str) -> SwearCheckResult:
    swear_words, neutral_words = [], []
    for match in _matches(text or ""):
        group = neutral_words if match.soft else swear_words
        group.append(match.word[:MAX_RECORDED_WORD_LENGTH])
    return SwearCheckResult(len(swear_words), swear_words, len(neutral_words), neutral_words)


def check_text_for_swears(text: str) -> tuple[int, list[str]]:
    result = check_text_for_swears_detailed(text)
    return result.swear_count, result.swear_words
