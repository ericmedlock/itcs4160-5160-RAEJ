"""
Build-time: parse raw grammar documentation into grammar_rule documents
(Postgres JSONB).

Reads from data/raw/, writes documents queryable by
app.services.grammar_service (morphology info and grammar rules). Must be
idempotent and language-agnostic.
"""
import re
import unicodedata
import hashlib
import json
from collections import defaultdict

from pathlib import Path

from app.models.schemas import GrammarRule

PERSON_CODES = {
    "1st Singular": "1SG",
    "2nd Singular": "2SG",
    "3rd Singular": "3SG",
    "3rd Singular Masc": "3SG.M",
    "3rd Singular Fem": "3SG.F",
    "1st Plural": "1PL",
    "2nd Plural": "2PL",
    "3rd Plural": "3PL",
}

def parse_allomorphs(cell: str) -> list[dict[str, object]]:
    """Turn an affix-table cell into its possible pronunciation forms."""

    cell = unicodedata.normalize("NFC", cell.strip())
    # strip() removes whitespace around the cell.
    # NFC puts Unicode characters into a consistent representation.

    if not cell:
        raise ValueError("An allomorph cell cannot be empty.")
    # An empty cell gives us no form to interpret.

    if cell == "-":
        return []
    # A hyphen by itself means there is no affix to add.
    # The grammar parser will skip rules with this value.

    def parse_form(form: str) -> dict[str, object]:
        # This small helper interprets ONE form.
        # It is inside this function because only this function needs it.

        form = form.strip()
        # Remove whitespace around the individual form.

        if form.endswith(" -"):
            ipa = form[:-2].strip()
            position = "before_verb"
            # "ᵐba -" represents a standalone particle before the verb.
            # [:-2] removes the final space and hyphen.

        elif form.startswith("-") and not form.endswith("-"):
            ipa = form[1:]
            position = "suffix"
            # "-sk" represents a suffix.
            # [1:] removes the leading hyphen, leaving "sk".

        elif form.endswith("-") and not form.startswith("-"):
            ipa = form[:-1]
            position = "prefix"
            # "ʧa-" represents a prefix.
            # [:-1] removes the trailing hyphen, leaving "ʧa".

        else:
            raise ValueError(f"Unrecognized allomorph form: {form!r}")
            # Stop if the form does not match a supported format.
            # !r makes quotes and hidden whitespace visible in the error.

        if not ipa:
            raise ValueError(f"Allomorph has no pronunciation: {form!r}")
        # A prefix, suffix, or particle must contain a pronunciation.

        return {
            "ipa": ipa,
            "position": position,
        }
        # Return the pronunciation separately from where it belongs.

    conditional = re.fullmatch(
        r"IF\s+(\S+)\s+THEN\s+(.+?)\s+ELSE\s+(.+)",
        cell,
    )
    # Check whether the WHOLE cell is a conditional expression.
    #
    # \s+ means one or more whitespace characters.
    # (\S+) captures the condition, such as "#V".
    # (.+?) captures the THEN form.
    # (.+) captures the ELSE form.
    #
    # The captured values become groups 1, 2, and 3.

    if conditional:
        condition = conditional.group(1)
        # Read the condition, such as "#V" or "V#".

        if condition not in {"#V", "V#"}:
            raise ValueError(f"Unsupported affix condition: {condition!r}")
        # Section 7.3 defines these two conditions:
        # #V = stem begins with a vowel.
        # V# = stem ends with a vowel.

        first_form = parse_form(conditional.group(2))
        # Interpret the form following THEN.

        other_form = parse_form(conditional.group(3))
        # Interpret the form following ELSE.

        return [
            {"if": condition, **first_form},
            {"else": True, **other_form},
        ]
        # Attach the condition to the first form.
        # Mark the second form as the alternative.
        # ** copies the ipa and position fields into each dictionary.

    return [parse_form(cell)]
    # A nonconditional cell has one form.
    # Wrap it in a list so this function always returns the same shape.    

# Section 7.2 specifies these source-label-to-code conversions.
# This dictionary belongs outside all functions.
PERSON_CODES = {
    "1st Singular": "1SG",
    "2nd Singular": "2SG",
    "3rd Singular": "3SG",
    "3rd Singular Masc": "3SG.M",
    "3rd Singular Fem": "3SG.F",
    "1st Plural": "1PL",
    "2nd Plural": "2PL",
    "3rd Plural": "3PL",
}


def flatten_grammar_ops(ops: list[dict]) -> list[dict]:
    """Join editor fragments into lines with their formatting labels."""

    lines = []
    pending = ""
    # Accumulate fragments until a newline finishes the current line.

    for op in ops:
        inserted = op.get("insert")
        attributes = op.get("attributes", {})

        if not isinstance(inserted, str):
            # An embedded object separates sections or tables.

            if pending:
                lines.append({"text": pending, "attributes": {}})
                pending = ""

            lines.append({
                "text": "",
                "attributes": {},
                "section_break": True,
            })
            continue

        pieces = inserted.split("\n")

        for index, piece in enumerate(pieces):
            pending += piece

            if index < len(pieces) - 1:
                # This piece ended with a newline.
                # That operation's attributes describe the completed line.

                lines.append({
                    "text": pending,
                    "attributes": dict(attributes),
                })
                pending = ""

    if pending:
        lines.append({"text": pending, "attributes": {}})
        # Preserve final text even if it has no trailing newline.

    return lines


def make_grammar_rule(
    rule_key: str,
    kind: str,
    concept_tags: list[str],
    doc: dict,
) -> GrammarRule:
    """Create a prepared rule and its document fingerprint."""

    serialized = json.dumps(
        doc,
        sort_keys=True,
        ensure_ascii=False,
    )
    # Section 7.8 specifies this serialization before hashing.

    return GrammarRule(
        rule_key=rule_key,
        kind=kind,
        concept_tags=concept_tags,
        doc=doc,
        source_hash=hashlib.sha1(
            serialized.encode("utf-8")
        ).hexdigest(),
    )
    # rule_id and lang_id remain empty until database loading.

def parse_grammar_table(
    caption: str,
    section: str,
    rows: list[list[str]],
) -> list[GrammarRule]:
    """Interpret a table using the caption immediately before it."""

    if not rows or not rows[0]:
        raise ValueError(f"Empty grammar table: {caption!r}")

    if caption.startswith("Pronoun table"):
        if len(rows[0]) != 3:
            raise ValueError("Expected three pronoun-table columns.")

        doc = {}

        for row in rows[1:]:
            # Skip the first row containing column labels.

            if len(row) != 3:
                raise ValueError(f"Invalid pronoun row: {row!r}")

            person = PERSON_CODES[row[0]]

            doc[person] = {
                "nom": unicodedata.normalize("NFC", row[1]),
                "acc": unicodedata.normalize("NFC", row[2]),
            }
            # Store both forms under the corresponding person code.

        return [
            make_grammar_rule(
                "PRON.SET",
                "pronoun_set",
                ["pronoun"],
                doc,
            )
        ]

    if caption.startswith("Determiner table"):
        if len(rows[0]) != 2:
            raise ValueError("Expected two determiner-table columns.")

        doc = {}

        for row in rows[1:]:
            if len(row) != 2:
                raise ValueError(f"Invalid determiner row: {row!r}")

            person = PERSON_CODES[row[0]]
            doc[person] = unicodedata.normalize("NFC", row[1])

        return [
            make_grammar_rule(
                "POSS.DET.SET",
                "possessive_set",
                ["possessive", "determiner"],
                doc,
            )
        ]

    caption_categories = {
        "Noun affix table": "noun",
        "Verb affix table": "verb",
        "Adjective affix table": "adj",
    }

    pos = None

    for prefix, category in caption_categories.items():
        if caption.startswith(prefix):
            pos = category
            break
            # Determine the grammatical category from the caption.

    if pos is None:
        raise ValueError(f"Unknown table caption: {caption!r}")

    rules = []

    if rows[0][0] == "":
        # A blank top-left cell identifies a person-by-tense matrix.

        tenses = rows[0][1:]

        for row in rows[1:]:
            if len(row) != len(tenses) + 1:
                raise ValueError(f"Invalid agreement row: {row!r}")

            person = PERSON_CODES[row[0]]

            for tense, cell in zip(tenses, row[1:]):
                if cell == "-":
                    continue
                    # No affix means no rule is produced.

                rules.append(
                    make_grammar_rule(
                        f"{pos.upper()}.{tense.upper()}.{person}",
                        "affix",
                        [
                            pos,
                            tense.lower(),
                            person.lower(),
                            "agreement",
                        ],
                        {
                            "pos": pos,
                            "features": {
                                "tense": tense.lower(),
                                "person_number": person,
                            },
                            "allomorphs": parse_allomorphs(cell),
                            "source_section": section,
                        },
                    )
                )
                # Each cell produces a separate rule.
                # Example: VERB.PAST.1SG.

    else:
        # A list table has one category and one form per row.

        for row in rows:
            if len(row) != 2:
                raise ValueError(f"Invalid affix row: {row!r}")

            label, cell = row

            if cell == "-":
                continue

            kind = "particle" if cell.endswith(" -") else "affix"

            rules.append(
                make_grammar_rule(
                    f"{pos.upper()}.{label.upper()}",
                    kind,
                    [pos, label.lower()],
                    {
                        "pos": pos,
                        "features": {"category": label.lower()},
                        "allomorphs": parse_allomorphs(cell),
                        "source_section": section,
                    },
                )
            )
            # Example: NOUN.PLURAL or VERB.FUTURE.

    return rules


def parse_grammar_source(
    raw_path: Path,
    language: str,
    language_name: str | None = None,
) -> list[GrammarRule]:
    """Prepare grammar records from a Vulgar Lang export."""

    with raw_path.open(encoding="utf-8-sig") as file:
        vulgar = json.load(file)

    lines = flatten_grammar_ops(vulgar["grammarEditor"]["ops"])

    rules = []
    notes = defaultdict(list)
    section = "General"
    caption = ""
    index = 0

    while index < len(lines):
        line = lines[index]
        text = line["text"].strip()
        attributes = line["attributes"]

        if "table" in attributes:
            rows = []
            previous_row_id = None

            while (
                index < len(lines)
                and "table" in lines[index]["attributes"]
            ):
                cell = lines[index]
                row_id = cell["attributes"]["table"]

                if row_id != previous_row_id:
                    rows.append([])
                    previous_row_id = row_id
                    # A changed row label starts a new table row.

                rows[-1].append(cell["text"].strip())
                index += 1
                # Add this cell to the most recently created row.

            rules.extend(
                parse_grammar_table(caption, section, rows)
            )
            caption = ""
            continue
            # The table loop already advanced index.
            # Process the following non-table line next.

        if attributes.get("header") == 2:
            section = text
            caption = ""

        elif "code-block" in attributes:
            caption = text
            # The next table uses this caption.

        elif text:
            notes[section].append(
                text.replace(
                    "{{Langname}}",
                    language_name or language,
                )
            )
            # Save descriptive prose in the typology document.

        if line.get("section_break"):
            caption = ""
            # Prevent a caption from leaking into another table.

        index += 1

    for raw_line in vulgar["derivationalAffixes"]["value"].splitlines():
        line = raw_line.strip()

        if not line:
            continue

        name, separator, cell = line.partition(" = ")

        if not separator:
            raise ValueError(
                f"Invalid derivational affix line: {line!r}"
            )

        name = name.strip()

        rules.append(
            make_grammar_rule(
                f"DER.{name}",
                "affix",
                ["derivation", name.lower()],
                {
                    "features": {"derivation": name},
                    "allomorphs": parse_allomorphs(cell),
                },
            )
        )
        # Each named derivational affix gets one rule.

    spelling_rules = []

    for raw_line in vulgar["spellingRules"]["value"].splitlines():
        line = raw_line.strip()

        if not line:
            continue

        ipa, separator, spelling = line.partition(" > ")

        if not separator:
            raise ValueError(f"Invalid spelling rule: {line!r}")

        spelling_rules.append([
            unicodedata.normalize("NFC", ipa.strip()),
            unicodedata.normalize("NFC", spelling.strip()),
        ])
        # Keep these pairs in source order; do not sort them.

    rules.append(
        make_grammar_rule(
            "ORTHOGRAPHY",
            "orthography",
            ["orthography"],
            {
                "ipa_to_spelling": spelling_rules,
                "conditions": {
                    "#V": "stem begins with a vowel",
                    "V#": "stem ends with a vowel",
                },
            },
        )
    )

    adjective_orders = {
        "afterAdjOrder": "after_noun",
        "beforeAdjOrder": "before_noun",
    }

    adjective_setting = vulgar["adjectiveOrder"]["radioID"]

    if adjective_setting not in adjective_orders:
        raise ValueError(
            f"Unsupported adjective order: {adjective_setting!r}"
        )

    adposition = vulgar["prePostPosition"]["radioID"]

    if adposition not in {"preposition", "postposition"}:
        raise ValueError(
            f"Unsupported adposition setting: {adposition!r}"
        )

    article_notes = " ".join(notes.get("Articles", [])).lower()

    if "no definite article" not in article_notes:
        raise ValueError(
            "Article rules require review; cannot assume articles='none'."
        )
        # The current export explicitly states it has no articles.
        # Do not apply that assumption silently to a different export.

    rules.append(
        make_grammar_rule(
            "TYPOLOGY",
            "typology",
            ["typology"],
            {
                "word_order": vulgar["sentenceWordOrder"],
                "adjective": adjective_orders[adjective_setting],
                "adposition": adposition,
                "articles": "none",
                "number_base": int(
                    vulgar["customNumberBase"]["value"]
                ),
                "notes": dict(notes),
            },
        )
    )

    return rules


def compute_collisions(
    rules: list[GrammarRule],
    lexemes: list[dict],
) -> list[GrammarRule]:
    """Find short affix forms that are also dictionary words."""

    rules_by_form = defaultdict(set)

    for rule in rules:
        if rule.kind not in {"affix", "particle"}:
            continue

        for form in rule.doc.get("allomorphs", []):
            ipa = form["ipa"]

            if len(ipa) <= 3:
                rules_by_form[ipa].add(rule.rule_key)
                # One form may appear in several grammar rules.

    collisions = []

    for ipa, rule_keys in sorted(rules_by_form.items()):
        matches = [
            word for word in lexemes
            if word["ipa"] == ipa
        ]
        # Compare IPA exactly, as section 7.7 requires.
        # The supplied words must all belong to the target language.

        if not matches:
            continue

        descriptions = sorted({
            f"{word['spelling']} '{sense.gloss}'"
            for word in matches
            for sense in word["senses"]
        })
        # Keep the spelling and English meanings of colliding words.

        collisions.append(
            make_grammar_rule(
                f"COLLISION.{ipa}",
                "collision",
                ["collision"],
                {
                    "ipa": ipa,
                    "affix_rules": sorted(rule_keys),
                    "lexemes": descriptions,
                },
            )
        )

    return collisions
