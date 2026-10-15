"""
Build-time: parse raw dictionary source material into the Postgres schema.


Reads from data/raw/, writes rows matching db/postgres_schema.sql (word,
gloss, part of speech, romanization). Must be idempotent (safe to re-run
against the same source without duplicating rows) and language-agnostic
(no component should hard-code a specific language).
"""


from pathlib import Path


# from app.models.schemas import DictionaryEntry
from app.models.schemas import LexemeRecord, SenseRecord


# used in normalize_gloss
import re
import csv
import hashlib
import unicodedata
import json

def split_senses(english: str) -> list[str]:
    senses: list[str] = []
    current: list[str] = []
    depth = 0
   
    for char in english:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1


            if depth < 0:
                raise ValueError(
                    f"Closing parenthesis had no matching opening: {english!r}"
                )
        if char == ";" and depth == 0:
            sense = "".join(current).strip()
           
            if sense:
                senses.append(sense)
           
            current = []
        else:
            current.append(char)
   
    if depth != 0:
        raise ValueError(
            f"Opening parenthesis has no matching closing: {english!r}"
        )
   
    sense = "".join(current).strip()
   
    if sense:
        senses.append(sense)


    return senses


def normalize_gloss(gloss: str) -> tuple[str, str | None]:

    pattern = r"\(([^()]*)\)"

    qualifier_parts = re.findall(pattern, gloss)

    qualifier = "; ".join(qualifier_parts) or None

    gloss_norm = re.sub(pattern, "", gloss)

    gloss_norm = gloss_norm.lower()

    gloss_norm = " ".join(gloss_norm.split())

    return gloss_norm, qualifier




def parse_dictionary_source(raw_path: Path, language: str) -> list[LexemeRecord]:
    """Parse a raw dictionary source file into DictionaryEntry records.


    Args:
        raw_path: path to the raw dictionary source file under data/raw/.
        language: the target language code these entries belong to.


    Returns:
        Parsed dictionary entries ready to load into Postgres.
    """

    entries: list[LexemeRecord] = []

    valid_pos = {
        "n", "v", "adj", "adv", "prep", "pron",
        "det", "num", "conj", "interj", "dem", "part",
    }

    with raw_path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)

        header = next(reader, None)

        if header is None or len(header) != 4:
            raise ValueError("Expected a dictionary CSV with four columns.")

        for row_number, row in enumerate(reader, start=2):
            if not row or all(not value.strip() for value in row):
                continue

            if len(row) != 4:
                raise ValueError(
                    f"Row {row_number}: expected four columns, got {len(row)}."
                )

            raw_spelling, raw_pron, raw_pos, raw_english = row

            spelling = unicodedata.normalize("NFC", raw_spelling)
            ipa = unicodedata.normalize("NFC", raw_pron.strip("/"))
            pos_code = raw_pos.removesuffix(".")

            if pos_code not in valid_pos:
                raise ValueError(
                    f"Row {row_number}: unknown part of speech {raw_pos!r}."
                )

            glosses = split_senses(raw_english)

            if not glosses:
                raise ValueError(
                    f"Row {row_number}: no English senses found."
                )

            senses: list[SenseRecord] = []

            for sense_order, gloss in enumerate(glosses, start=1):
                gloss_norm, qualifier = normalize_gloss(gloss)

                senses.append(
                    SenseRecord(
                        sense_order=sense_order,
                        gloss=gloss,
                        gloss_norm=gloss_norm,
                        qualifier=qualifier,
                    )
                )

            raw_row_text = (
                f"{language}|{raw_spelling}|{raw_pron}|"
                f"{raw_pos}|{raw_english}"
            )

            source_row_hash = hashlib.sha1(
                raw_row_text.encode("utf-8")
            ).hexdigest()

            entries.append(
                LexemeRecord(
                    lang_code=language,
                    spelling=spelling,
                    ipa=ipa,
                    pos_code=pos_code,
                    raw_english=raw_english,
                    sense_count=len(senses),
                    source="vulgar",
                    source_row_hash=source_row_hash,
                    senses=senses,
                )
            )

    return entries

def parse_recipe(recipe: str) -> list[dict[str, object]]:
    """Split a recipe into ordered bases and affixes."""

    parts: list[dict[str, object]] = []

    for chunk in recipe.split():
        # Spaces separate compound pieces.

        for index, token in enumerate(chunk.split("-")):
            # Hyphens separate pieces within each chunk.
            # Inspect each piece instead of assuming all later ones are affixes.

            if not token:
                raise ValueError(f"Empty token in recipe: {recipe!r}")

            is_affix = re.fullmatch(
                r"[A-Z]+(?:\.[A-Z]+)*", token
            ) is not None
            # Names such as DOER and ACT.OF are affixes.

            if index > 0 and is_affix:
                parts.append(
                    {
                        "part_order": len(parts) + 1,
                        "part_kind": "affix",
                        "ref_text": token,
                        "base_gloss": None,
                        "base_pos": None,
                    }
                )
                # Save a recognized affix following a base.

                continue

            base_text, separator, base_pos = token.rpartition(":")
            # "break:v" separates into meaning "break" and POS "v".

            if not separator:
                base_text = token
                base_pos = None
                # No colon means the base has no POS restriction.

            elif not base_text or not base_pos:
                raise ValueError(f"Invalid base token: {token!r}")

            parts.append(
                {
                    "part_order": len(parts) + 1,
                    "part_kind": "base",
                    "ref_text": token,
                    "base_gloss": base_text.replace("_", " ").lower(),
                    "base_pos": base_pos,
                }
            )
            # Preserve the original token and prepare its lookup meaning.

    if not parts:
        raise ValueError("Recipe cannot be empty.")

    return parts

# derived words are already in the dictionary CSV file. 
# -- discovered by Alec and Ryan
def read_derivation_recipes(
    vulgar_path: Path,
) -> list[dict[str, object]]:
    # Accepts the path to the .vulgar file.
    # Returns the prepared recipe information from that file.

    vulgar = None
    with vulgar_path.open(encoding="utf-8-sig") as file:
        # Opens the file with Unicode support and handles an optional BOM.
        # "with" closes the file automatically when this block finishes.

        vulgar = json.load(file)
        # Converts the JSON file into Python dictionaries and lists.
        # We can then access its named fields.

    source_text = vulgar["derivedWords"]["value"]
    # Finds the derivedWords section, then takes its value field.
    # That field contains the recipe lines as one long string.

    recipes: list[dict[str, object]] = []
    # Starts the list that will hold the prepared recipes.

    seen_lines: set[str] = set()
    # Starts a set of lines already processed.
    # A set lets us check whether an identical line appeared earlier.

    for line_number, raw_line in enumerate(
        source_text.splitlines(), start=1
    ):
        # splitlines() breaks the long string into separate recipe lines.
        # enumerate() supplies each line and its number.
        # The number lets an error tell us where the problem occurred.

        line = raw_line.strip()
        # Removes whitespace surrounding the line.

        if not line or line in seen_lines:
            # Checks for an empty line or an exact duplicate.

            continue
            # Skips this line and moves to the next one.

        seen_lines.add(line)
        # Remembers this line so a later identical copy will be skipped.

        head_and_pos, separator, recipe = line.partition(" = ")
        # Divides the line at the first " = ".
        # "chef, cook : n = cook:v-DOER" becomes:
        # head_and_pos = "chef, cook : n"
        # separator = " = "
        # recipe = "cook:v-DOER"

        if not separator:
            # An empty separator means the expected " = " was missing.

            raise ValueError(
                f"Derivation line {line_number}: missing ' = ': {line!r}"
            )
            # Stops and shows the malformed line.

        english_list, separator, pos_code = head_and_pos.rpartition(" : ")
        # Separates the English names from the resulting word's POS.
        # "chef, cook : n" becomes:
        # english_list = "chef, cook"
        # separator = " : "
        # pos_code = "n"

        if not separator:
            # Checks whether the expected " : " was missing.

            raise ValueError(
                f"Derivation line {line_number}: missing ' : ': {line!r}"
            )
            # Stops because we cannot reliably identify the head and POS.

        english_head = english_list.split(",", 1)[0].strip().lower()
        # split(",", 1) separates at the first comma only.
        # [0] selects the first English name, as the spec requires.
        # strip() removes surrounding whitespace.
        # lower() makes it lowercase.
        # "chef, cook" therefore produces "chef".

        pos_code = pos_code.strip()
        # Removes surrounding whitespace from the resulting word's POS.

        recipe = recipe.strip()
        # Removes surrounding whitespace from the recipe.

        if not english_head or not pos_code:
            # Makes sure neither required value is empty.

            raise ValueError(
                f"Derivation line {line_number}: missing head or POS."
            )
            # Stops and identifies the incomplete line.

        recipes.append(
            # Adds the prepared information for this recipe to our list.

            {
                "english_head": english_head,
                # The first English name, such as "chef".

                "pos_code": pos_code,
                # The resulting word's POS, such as "n".

                "recipe": recipe,
                # Preserves the recipe text, such as "cook:v-DOER".

                "parts": parse_recipe(recipe),
                # Calls the first function to break the recipe into
                # its ordered base and affix pieces.
            }
        )

    return recipes
    # Returns all prepared recipes after removing exact duplicate lines.

# !!! NOTICE !!!
# This func is also unnecessary; see above
def recipe_fits_word(
    derived_ipa: str,
    parts: list[dict[str, object]],
    affix_forms: dict[str, list[dict[str, object]]],
) -> bool:
    """Check whether a recipe's bases and affixes fit the resulting word."""

    word = derived_ipa.replace("ˈ", "").replace("ˌ", "")
    # Remove pronunciation stress marks before comparing.
    # They describe stress, rather than letters forming the word.

    for part in parts:
        # Check every piece of the recipe.

        if part["part_kind"] == "base":
            # A base word must appear somewhere inside the resulting word.

            base_ipa = part.get("base_ipa")
            # The word-matching step supplies this pronunciation.
            # Example: the base "law" resolves to the word with IPA "lik".

            if base_ipa is None:
                continue
            if not isinstance(base_ipa, str) or not base_ipa:
                raise ValueError(f"Invalid base pronunciation: {base_ipa!r}")

            base = base_ipa.replace("ˈ", "").replace("ˌ", "")
            # Remove the base word's stress marks too.

            if base not in word:
                return False
            # This base is absent, so the recipe does not fit.

        elif part["part_kind"] == "affix":
            # An affix must match the appropriate edge of the word.

            affix_name = str(part["ref_text"])
            # Example: "DOER" or "ADVERB".

            forms = affix_forms.get(affix_name)

            if not forms:
                raise ValueError(f"No forms found for affix {affix_name!r}")
            # An unknown affix cannot be checked reliably.

            matches_edge = False
            # Start by assuming none of this affix's forms match.

            for form in forms:
                # An affix can have multiple possible pronunciation forms.

                affix_ipa = str(form["ipa"])
                affix_ipa = affix_ipa.replace("ˈ", "").replace("ˌ", "")
                # Use the form without stress marks.

                position = form["position"]
                # Tells us whether this form is a prefix or suffix.

                if position == "suffix":
                    matches = word.endswith(affix_ipa)
                    # A suffix belongs at the end.

                elif position == "prefix":
                    matches = word.startswith(affix_ipa)
                    # A prefix belongs at the beginning.

                else:
                    raise ValueError(
                        f"Unexpected derivational affix position: {position!r}"
                    )
                    # These recipes expect prefixes or suffixes.

                if matches:
                    matches_edge = True
                    break
                    # One matching form is sufficient for this affix.
                    # Stop checking its remaining forms.

            if not matches_edge:
                return False
            # None of this affix's forms matched the required edge.

        else:
            raise ValueError(f"Unknown recipe part kind: {part['part_kind']!r}")
            # Prevent an invalid part from being silently ignored.

    return True
    # Every base and affix passed its check.

# !!! Again, unnecessary
def choose_derivation_recipe(
    english_head: str,
    derived_ipa: str,
    candidates: list[dict[str, object]],
    affix_forms: dict[str, list[dict[str, object]]],
) -> tuple[dict[str, object], list[str]]:
    """Choose one recipe and return warnings for the ingestion report."""

    if not candidates:
        raise ValueError(f"No recipes supplied for {english_head!r}")
    # We cannot choose from an empty list.

    warnings: list[str] = []
    # Collect messages for the final ingestion report.

    if len(candidates) == 1:
        return candidates[0], warnings
    # A single recipe has no conflict to resolve.

    fitting: list[dict[str, object]] = []
    # Collect the competing recipes that fit the actual word.

    for candidate in candidates:
        parts = candidate["parts"]
        # Get this candidate's already-resolved recipe pieces.

        if not isinstance(parts, list):
            raise ValueError("Recipe parts must be a list.")

        if recipe_fits_word(derived_ipa, parts, affix_forms):
            fitting.append(candidate)
        # Keep this candidate as a possible winner if its pieces fit.

    if len(fitting) == 1:
        chosen = fitting[0]
        # Exactly one recipe fits, so it wins.

        warnings.append(
            f"Conflicting recipes for {english_head!r}: "
            f"kept {chosen['recipe']!r}, the only recipe that fits."
        )
        # Record that the source contained a conflict and how we resolved it.

    else:
        chosen = candidates[0]
        # Section 6.5 says to keep the first when zero or several fit.

        warnings.append(
            f"Conflicting recipes for {english_head!r}: "
            f"{len(fitting)} recipes fit; kept the first, "
            f"{chosen['recipe']!r}."
        )
        # Explain why the choice was a fallback.

    return chosen, warnings
    # Return both the selected recipe and its report messages.

def read_derivational_affix_forms(
    vulgar_path: Path,
) -> dict[str, list[dict[str, object]]]:
    """Read the affix forms needed to check competing recipes."""

    with vulgar_path.open(encoding="utf-8-sig") as file:
        vulgar = json.load(file)

    forms_by_name: dict[str, list[dict[str, object]]] = {}
    # Store forms under their names, such as "DOER".

    for raw_line in vulgar["derivationalAffixes"]["value"].splitlines():
        line = raw_line.strip()

        if not line:
            continue

        name, separator, cell = line.partition(" = ")
        # "ADVERB = IF V# THEN -sk ELSE -isk" separates into
        # its name and the text describing its forms.

        if not separator:
            raise ValueError(f"Invalid derivational affix line: {line!r}")

        conditional = re.fullmatch(
            r"IF\s+(\S+)\s+THEN\s+(\S+)\s+ELSE\s+(\S+)",
            cell.strip(),
        )
        # Recognize a conditional affix with two alternative forms.

        if conditional:
            alternatives = [
                {"if": conditional.group(1), "raw": conditional.group(2)},
                {"else": True, "raw": conditional.group(3)},
            ]
        else:
            alternatives = [{"raw": cell.strip()}]
            # An ordinary affix has one form.

        forms = []

        for alternative in alternatives:
            raw_form = alternative.pop("raw")

            if raw_form.startswith("-") and not raw_form.endswith("-"):
                position = "suffix"
                ipa = raw_form[1:]
                # "-isk" means suffix "isk".

            elif raw_form.endswith("-") and not raw_form.startswith("-"):
                position = "prefix"
                ipa = raw_form[:-1]
                # "hu-" means prefix "hu".

            else:
                raise ValueError(f"Invalid affix form: {raw_form!r}")

            forms.append(
                {
                    **alternative,
                    "ipa": unicodedata.normalize("NFC", ipa),
                    "position": position,
                }
            )
            # Keep the condition, pronunciation, and placement together.

        forms_by_name[name.strip()] = forms

    return forms_by_name

def parse_derivations(
    vulgar_path: Path,
    lexemes: list[dict[str, object]],
) -> tuple[list[dict[str, object]], list[str]]:
    """Match recipes to loaded words and select one recipe per head."""

    warnings: list[str] = []

    lexemes = sorted(lexemes, key=lambda word: word["lexeme_id"])
    # Sorting makes the first match the lowest database ID.
    # Sections 6.2 and 6.4 require that tie-break.

    def find_word(
        meaning: str,
        pos_code: str | None,
        context: str,
    ):
        matches = []

        for word in lexemes:
            if pos_code is not None and word["pos_code"] != pos_code:
                continue
                # Skip words with the wrong POS when one was specified.

            if any(
                sense.gloss.lower() == meaning
                or sense.gloss_norm == meaning
                for sense in word["senses"]
            ):
                matches.append(word)
                # Either the original gloss or normalized gloss may match.

        if not matches:
            warnings.append(f"Unresolved {context}: {meaning!r}")
            return None

        if len(matches) > 1:
            warnings.append(
                f"Ambiguous {context}: {meaning!r}; "
                f"using lexeme_id={matches[0]['lexeme_id']}."
            )
            # Report ambiguity rather than silently choosing.

        return matches[0]

    affix_forms = read_derivational_affix_forms(vulgar_path)
    recipes = read_derivation_recipes(vulgar_path)

    grouped: dict[tuple[int, str], list[dict[str, object]]] = {}
    derived_words: dict[tuple[int, str], dict[str, object]] = {}
    # Group competing recipes by their resulting word ID and English head.

    for candidate in recipes:
        head = candidate["english_head"]

        derived = find_word(
            head,
            candidate["pos_code"],
            "derived word",
        )
        # Find the finished dictionary word, such as the noun for "lawyer".

        if derived is None:
            raise ValueError(f"No dictionary word found for derivation {head!r}")
            # The real source should resolve every derived head.

        for part in candidate["parts"]:
            if part["part_kind"] == "affix":
                part["base_lexeme_id"] = None
                continue
                # Affixes do not point to a base dictionary word.

            base = find_word(
                part["base_gloss"],
                part["base_pos"],
                f"base of {head}",
            )
            # Find the dictionary word used as this recipe's base.

            part["base_lexeme_id"] = (
                base["lexeme_id"] if base is not None else None
            )
            part["base_ipa"] = base["ipa"] if base is not None else None
            # The loader needs the ID.
            # The conflict checker needs the pronunciation.

        key = (derived["lexeme_id"], head)

        grouped.setdefault(key, []).append(candidate)
        # setdefault creates an empty list for a new key.
        # Append competing recipes to the same list.

        derived_words[key] = derived

    selected = []

    for key, candidates in grouped.items():
        derived = derived_words[key]

        chosen, conflict_warnings = choose_derivation_recipe(
            english_head=key[1],
            derived_ipa=derived["ipa"],
            candidates=candidates,
            affix_forms=affix_forms,
        )
        # Reuse the conflict-selection function you already added.

        warnings.extend(conflict_warnings)

        selected.append(
            {
                "derived_lexeme_id": key[0],
                "english_head": key[1],
                "recipe": chosen["recipe"],
                "parts": chosen["parts"],
            }
        )

    return selected, warnings

def prepare_supplement(
    entries: list[LexemeRecord],
    vulgar_entries: list[LexemeRecord],
) -> tuple[list[LexemeRecord], list[str]]:
    """Mark supplement entries and report overlap with the dictionary."""

    warnings = []
    accepted = []

    vulgar_hashes = {
        entry.source_row_hash for entry in vulgar_entries
    }
    # Fingerprints identify rows identical to the original dictionary.

    vulgar_glosses = {
        sense.gloss_norm
        for entry in vulgar_entries
        for sense in entry.senses
    }
    # Collect existing English lookup meanings.

    for entry in entries:
        if entry.source_row_hash in vulgar_hashes:
            warnings.append(
                f"Skipped redundant supplement entry: {entry.spelling!r}"
            )
            continue
            # Section 5.7 says an identical vulgar row must be skipped.

        for sense in entry.senses:
            if sense.gloss_norm in vulgar_glosses:
                warnings.append(
                    f"Supplement overlap: {entry.spelling!r} "
                    f"has existing meaning {sense.gloss_norm!r}."
                )
                # Meaning overlap is allowed, but the team must be told.

        entry.source = "supplement"
        accepted.append(entry)
        # Reuse the same parsed shape; change only its source classification.

    return accepted, warnings


