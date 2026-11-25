"""
Output check for English -> target RAG translations.

Nothing in the prompt can force the model to use only the words it was given, so the
translation is checked afterwards, using only the language's own data (no word lists):

  unverified_words  tokens of the translation that are not a retrieved dictionary word, a
                    word or affix form from the grammar rules (particles, pronoun and possessive
                    sets, orthography applied), or a retrieved word with grammar affixes added
                    or removed. Numbers, punctuation and [UNK:...] tags are ignored.
  missing_words     English noun/verb/adjective/adverb that matched the dictionary but none of
                    whose candidates appears in the translation (affixed forms count).

Tokens are split on whitespace and hyphens. The check only warns; see translator.translate for the
optional retry (OUTPUT_CHECK_RETRY).

join_affix_hyphens runs first (translator): affixes are written attached to the stem, so a hyphen next to
a known affix, or one splitting a retrieved word, is removed. Other hyphens stay.
"""

import re
from dataclasses import dataclass, field

from app.controller.foreign_parser import is_punctuation
from app.models.schemas import GrammarRule, Lexeme, WordLookup
from app.prompting.render import affix_spellings, spelled_doc

CONTENT_POS = {"NOUN", "VERB", "ADJ", "ADV"}
MAX_AFFIXES = 2  # prefixes (and suffixes) stacked on one stem, e.g. question + person prefix
UNK_TAG = re.compile(r"\[UNK:[^\]]*\]", re.IGNORECASE)


@dataclass
class OutputCheck:
    unverified_words: list[str] = field(default_factory=list)
    missing_words: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.unverified_words or self.missing_words)


def spellings_in(doc) -> list[str]:
    """Every "spelling" value in a rule doc rendered with spellings (spelled_doc), at any depth."""
    if isinstance(doc, dict):
        found = [doc["spelling"]] if isinstance(doc.get("spelling"), str) else []
        return found + [spelling for value in doc.values() for spelling in spellings_in(value)]
    if isinstance(doc, list):
        return [spelling for item in doc for spelling in spellings_in(item)]
    return []


def grammar_forms(rules: list[GrammarRule]) -> set[str]:
    """Every word or affix form the grammar rules spell out, without hyphens, lower-case."""
    table = next((r.doc.get("ipa_to_spelling") for r in rules if r.kind == "orthography"), None) or []
    forms = set()
    for rule in rules:
        if rule.kind in ("typology", "orthography", "convention"):
            continue
        forms.update(form.strip("-").lower() for form in spellings_in(spelled_doc(rule, table)))
    forms.discard("")
    return forms


def _bare(text: str) -> str:
    """Lower-case, edge punctuation (anything but letters and digits) removed."""
    return re.sub(r"^[\W_]+|[\W_]+$", "", text).lower()


def join_affix_hyphens(text: str, rules: list[GrammarRule], words: list[Lexeme]) -> str:
    """Remove each hyphen whose left part is a known prefix, whose right part is a known suffix (affix
    spellings from `rules`), or that splits a retrieved word (`words`), e.g. "ge-lub" -> "gelub"."""
    prefixes, suffixes = (set(a.lower() for a in forms) for forms in affix_spellings(rules))
    known = {word.spelling.lower() for word in words}

    def join(token: str) -> str:
        parts = token.split("-")
        out = [parts[0]]
        for part in parts[1:]:
            left = out[-1]
            if left and part and (_bare(left) in prefixes or _bare(part) in suffixes
                                  or _bare(left + part) in known):
                out[-1] = left + part
            else:
                out.append(part)
        return "-".join(out)

    return re.sub(r"\S+", lambda m: join(m.group()) if "-" in m.group() else m.group(), text)


def tag_unknown_words(text: str, unknown_words: list[str]) -> str:
    """Make sure every unknown word appears in the translation as [UNK:word]; the prompt asks for it,
    but the model sometimes drops the tag. A word already tagged is left alone, a word left in English
    is wrapped, and a dropped word is added before the final punctuation."""
    tagged = {tag[5:-1].strip().casefold() for tag in UNK_TAG.findall(text)}
    for word in unknown_words:
        if not word.strip() or word.strip().casefold() in tagged:
            continue
        tagged.add(word.strip().casefold())
        tag = f"[UNK:{word.strip()}]"
        bare = re.compile(rf"(?<![\w]){re.escape(word.strip())}(?![\w])", re.IGNORECASE)
        parts = re.split(rf"({UNK_TAG.pattern})", text, flags=re.IGNORECASE)  # odd items are tags
        for i in range(0, len(parts), 2):
            if bare.search(parts[i]):
                parts[i] = bare.sub(tag, parts[i], count=1)
                text = "".join(parts)
                break
        else:
            body, end = re.match(r"(.*?)([.!?…]*)\s*$", text, flags=re.DOTALL).groups()
            text = f"{body.rstrip()} {tag}{end}".lstrip()
    return text


def tokens(text: str, letters=()) -> list[str]:
    """The translation's words: [UNK:..] tags removed, split on whitespace and hyphens, edge punctuation
    stripped (is_punctuation), lower-cased; numbers dropped."""
    out = []
    for raw in re.split(r"[\s-]+", UNK_TAG.sub(" ", text)):
        start, end = 0, len(raw)
        while start < end and is_punctuation(raw[start], letters):
            start += 1
        while end > start and is_punctuation(raw[end - 1], letters):
            end -= 1
        token = raw[start:end].lower()
        if token and not token.replace(".", "").replace(",", "").isdigit():
            out.append(token)
    return out


def roots(token: str, words: set[str], prefixes: list[str], suffixes: list[str]) -> set[str]:
    """The allowed words `token` can be read as: itself, or with up to MAX_AFFIXES known prefixes and
    suffixes taken off, or (the affix removed from the dictionary form) with one affix put on."""
    found = set()

    def strip(rest: str, left: int, right: int) -> None:
        if rest in words:
            found.add(rest)
        if left:
            for p in prefixes:
                if rest.startswith(p) and len(rest) > len(p):
                    strip(rest[len(p):], left - 1, right)
        if right:
            for s in suffixes:
                if rest.endswith(s) and len(rest) > len(s):
                    strip(rest[:-len(s)], left, right - 1)

    strip(token, MAX_AFFIXES, MAX_AFFIXES)
    found |= {p + token for p in prefixes if p + token in words}
    found |= {token + s for s in suffixes if token + s in words}
    return found


def check_output(translation: str, words: list[Lexeme], rules: list[GrammarRule],
                 lookups: list[WordLookup]) -> OutputCheck:
    """Check an English -> target translation against its retrieved `words`, the `rules` and the `lookups`."""
    prefixes, suffixes = affix_spellings(rules)
    prefixes, suffixes = [p.lower() for p in prefixes], [s.lower() for s in suffixes]
    retrieved = {part for word in words for part in (word.spelling.lower(), *word.spelling.lower().split())}
    allowed = retrieved | grammar_forms(rules)
    letters = {char for text in (*allowed, *prefixes, *suffixes) for char in text}

    present, unverified = set(), []
    for token in tokens(translation, letters):
        found = roots(token, allowed, prefixes, suffixes)
        present |= found
        if not found and token not in prefixes and token not in suffixes and token not in unverified:
            unverified.append(token)

    by_id = {word.lexeme_id: word for word in words}
    missing = []
    for lookup in lookups:
        if lookup.pos not in CONTENT_POS or lookup.handling not in ("exact match", "vector match"):
            continue
        candidates = [by_id[i].spelling.lower().split() for i in lookup.lexeme_ids if i in by_id]
        if candidates and not any(all(part in present for part in spelling) for spelling in candidates):
            if lookup.word not in missing:
                missing.append(lookup.word)
    return OutputCheck(unverified, missing)
