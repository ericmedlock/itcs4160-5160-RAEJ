"""
Main Translator (LLM).

Assembles a prompt (via a LangChain PromptTemplate) from retrieved
dictionary entries, grammar rules, a translation direction flag, and the
original source text, then calls the configured LLM backend
(app.llm.client) to generate the translated sentence. This is the final
step in the runtime pipeline, after parsing and retrieval.
"""

from app.models.schemas import DictionaryEntry, GrammarRule, TranslationResult


def translate(
    source_text: str,
    direction: str,
    dictionary_entries: list[DictionaryEntry],
    grammar_rules: list[GrammarRule],
) -> TranslationResult:
    """Generate a translation using the main LLM.

    Args:
        source_text: original input text.
        direction: translation direction flag (e.g. "en_to_target" or
            "target_to_en").
        dictionary_entries: retrieved dictionary entries relevant to the
            source text.
        grammar_rules: retrieved grammar rules relevant to the source text.

    Returns:
        The generated TranslationResult.
    """
    raise NotImplementedError
