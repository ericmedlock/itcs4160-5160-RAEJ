"""E2: dictionary word accuracy. Translate the bare English gloss of sampled single-sense nouns/verbs;
correct if the output is that word's spelling or the spelling of any word sharing the gloss."""

import random
import re

from app.registry import LanguageRegistry, Lexeme


def sample_e2_lexemes(registry: LanguageRegistry, n: int = 200, seed: int = 4160) -> list[Lexeme]:
    pool = sorted((lx for lx in registry.lexicon.lexemes.values() if lx.sense_count == 1 and lx.pos_code in ("n", "v")),
                  key=lambda lx: lx.lexeme_id)
    return random.Random(seed).sample(pool, min(n, len(pool)))


def accepted_spellings(lexeme: Lexeme, registry: LanguageRegistry) -> set[str]:
    gloss = lexeme.senses[0].gloss_norm
    return {lx.spelling.lower() for lx, _ in registry.lexicon.by_gloss.get(gloss, [])} | {lexeme.spelling.lower()}


def e2_correct(output: str, lexeme: Lexeme, registry: LanguageRegistry) -> bool:
    cleaned = " ".join(re.findall(r"[^\W\d_]+", (output or "").lower()))
    return cleaned in accepted_spellings(lexeme, registry)
