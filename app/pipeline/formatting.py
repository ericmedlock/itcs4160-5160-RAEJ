"""Pure text helpers shared by the Spark Gold job and its tests."""

MAX_SIBLINGS = 3


def format_embed_text(pos_label: str, gloss: str, siblings: list[str]) -> str:
    """'<pos label>: <gloss> (<up to 3 sibling glosses>)'."""
    text = f"{pos_label}: {gloss}"
    if siblings:
        text += f" ({', '.join(siblings[:MAX_SIBLINGS])})"
    return text


def polysemy_bucket(sense_count: int) -> str:
    if sense_count <= 1:
        return "1"
    if sense_count <= 3:
        return "2-3"
    if sense_count <= 9:
        return "4-9"
    return "10+"
