# REFERENCE ONLY - NOT PRODUCTION CODE.
# Throwaway validation loader used on 2026-10-10 to verify the schema and the expected
# counts in INGESTION_SPEC.txt. Paths and DB connection are hard-coded to that test
# environment (Postgres on /tmp socket, port 5433). Read it for logic; rebuild test-first.
# Usage at the time: python3 proto_load.py postgres_schema.sql analytics_schema.sql

"""Prototype loader used only to validate the proposed schema against real Yopowi data."""
import csv, hashlib, json, re, sys, unicodedata, collections
import psycopg2
from psycopg2.extras import Json

SRC = "/mnt/user-data/uploads/itcs4160-5160-RAEJ/data/conlang/"
conn = psycopg2.connect(host="/tmp", port=5433, user="postgres", dbname="raej")
cur = conn.cursor()
cur.execute(open(sys.argv[1]).read())
cur.execute(open(sys.argv[2]).read())

POS = [("n","noun",True),("v","verb",True),("adj","adjective",True),("adv","adverb",True),
       ("prep","preposition/postposition",False),("pron","pronoun",False),("det","determiner",False),
       ("num","numeral",False),("conj","conjunction",False),("interj","interjection",False),
       ("dem","demonstrative",False),("part","particle",False)]
cur.executemany("INSERT INTO pos VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", POS)

vul = json.load(open(SRC + "Yopowi.vulgar"))
cur.execute("""INSERT INTO lang(code,name,source_meta) VALUES ('yopowi','Yopowi',%s)
               ON CONFLICT (code) DO UPDATE SET source_meta=EXCLUDED.source_meta RETURNING lang_id""",
            (Json({"files": ["YopowiDictionary.csv", "Yopowi.vulgar"], "vulgar_version": vul.get("version")}),))
LANG = cur.fetchone()[0]

nfc = lambda s: unicodedata.normalize("NFC", s)
def split_senses(eng):
    """Split on ';' only at parenthesis depth 0 ('station (railroad; bus)' is ONE sense)."""
    out, buf, depth = [], "", 0
    for ch in eng:
        depth += (ch == "(") - (ch == ")")
        if ch == ";" and depth == 0:
            out.append(buf); buf = ""
        else:
            buf += ch
    out.append(buf)
    return [x.strip() for x in out if x.strip()]
def norm_gloss(g):
    q = re.findall(r"\((.*?)\)", g)
    base = re.sub(r"\s*\(.*?\)", "", g).strip().lower()
    return re.sub(r"\s+", " ", base), ("; ".join(q) if q else None)

# ---------------- lexicon
rows = list(csv.DictReader(open(SRC + "YopowiDictionary.csv", encoding="utf-8-sig")))
lex_ids = {}
by_gloss_pos = collections.defaultdict(list)
for r in rows:
    raw = "|".join([r["Yopowi"], r["Pronunciation"], r["Part of speech"], r["English"]])
    h = hashlib.sha1(("yopowi|" + raw).encode()).hexdigest()
    senses = split_senses(r["English"])
    pos = r["Part of speech"].rstrip(".")
    cur.execute("""INSERT INTO lexeme(lang_id,spelling,ipa,pos_code,raw_english,sense_count,source_row_hash)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (lang_id,source_row_hash) DO UPDATE SET sense_count=EXCLUDED.sense_count
                   RETURNING lexeme_id""",
                (LANG, nfc(r["Yopowi"]), nfc(r["Pronunciation"].strip("/")), pos, r["English"], len(senses), h))
    lid = cur.fetchone()[0]
    for i, g in enumerate(senses, 1):
        gn, q = norm_gloss(g)
        cur.execute("""INSERT INTO sense(lexeme_id,sense_order,gloss,gloss_norm,qualifier)
                       VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""", (lid, i, g, gn, q))
        by_gloss_pos[(gn, pos)].append(lid)
        by_gloss_pos[(g.lower(), pos)].append(lid)

# ---------------- derivations
VPOS = {"n": "n", "v": "v", "adj": "adj", "adv": "adv", "pron": "pron", "det": "det", "dem": "dem",
        "prep": "prep", "num": "num", "conj": "conj", "interj": "interj"}
def resolve(token):
    """'cook:v' / 'need_(require):v' / 'night' -> lexeme_id or None"""
    word, _, p = token.partition(":")
    word = word.replace("_", " ").strip().lower()
    gn, _q = norm_gloss(word)
    cands = by_gloss_pos.get((word, p), []) or by_gloss_pos.get((gn, p), []) if p else \
            [l for (g, _), ls in by_gloss_pos.items() if g in (word, gn) for l in ls]
    return cands[0] if len(set(cands)) == 1 else (cands[0] if cands else None)

stats = collections.Counter(); REJECTED = []
# derivational affix surface forms, for checking a recipe against the real word
DER_FORMS = {}
for l in vul["derivationalAffixes"]["value"].splitlines():
    n, c = [x.strip() for x in l.split("=", 1)]
    DER_FORMS[n] = re.findall(r"-?[^\s-]+-?", c.replace("IF #V THEN", "").replace("IF V# THEN", "").replace("ELSE", ""))
cur.execute("SELECT lexeme_id, ipa FROM lexeme WHERE lang_id=%s", (LANG,))
IPA = {i: re.sub("[ˈˌ]", "", x) for i, x in cur.fetchall()}
def recipe_fits(lid, recipe):
    affixes = [p for chunk in recipe.split() for j, p in enumerate(chunk.split("-")) if j and p.isupper()]
    w = IPA[lid]
    for a in affixes:
        forms = DER_FORMS.get(a, [])
        if not any((f.startswith("-") and w.endswith(f.strip("-"))) or
                   (f.endswith("-") and w.startswith(f.strip("-"))) for f in forms):
            return False
    for chunk in recipe.split():                 # every resolvable base must appear in the word
        base = chunk.split("-")[0]
        bid = resolve(base)
        if bid is not None and IPA[bid] not in w:
            return False
    return True

recipes = collections.OrderedDict()           # (lexeme_id, head) -> [recipe, ...] (deduped)
for line in vul["derivedWords"]["value"].splitlines():
    if " = " not in line: continue
    left, recipe = line.split(" = ", 1)
    eng, _, pos = left.rpartition(" : ")
    head = eng.split(",")[0].strip().lower()
    hn, _ = norm_gloss(head)
    derived = by_gloss_pos.get((head, pos.strip()), []) or by_gloss_pos.get((hn, pos.strip()), [])
    if not derived:
        stats["recipe_unmatched_word"] += 1; continue
    lst = recipes.setdefault((derived[0], head), [])
    if recipe in lst: stats["recipe_exact_duplicate"] += 1
    else: lst.append(recipe)

for (did, head), lst in recipes.items():
    if len(lst) > 1:
        fits = [r for r in lst if recipe_fits(did, r)]
        keep = fits[0] if len(fits) == 1 else lst[0]
        stats["recipe_conflict_resolved_by_form" if len(fits) == 1 else "recipe_conflict_unresolved"] += 1
        REJECTED += [(head, r) for r in lst if r != keep]
    else:
        keep = lst[0]
    cur.execute("""INSERT INTO derivation(derived_lexeme_id,english_head,recipe) VALUES (%s,%s,%s)
                   ON CONFLICT (derived_lexeme_id,english_head) DO UPDATE SET recipe=EXCLUDED.recipe
                   RETURNING derivation_id""", (did, head, keep))
    drv = cur.fetchone()[0]
    cur.execute("DELETE FROM derivation_part WHERE derivation_id=%s", (drv,))
    cur.execute("UPDATE lexeme SET is_derived=true WHERE lexeme_id=%s", (did,))
    order = 0
    for chunk in keep.split():
        for j, p in enumerate(chunk.split("-")):
            order += 1
            is_affix = j > 0 and p.isupper()
            base = None if is_affix else resolve(p)
            stats["affix_parts" if is_affix else ("base_resolved" if base else "base_unresolved")] += 1
            cur.execute("INSERT INTO derivation_part VALUES (%s,%s,%s,%s,%s)",
                        (drv, order, "affix" if is_affix else "base", base, p))
stats["derivations"] = len(recipes)
fit_all = sum(recipe_fits(d, r) for (d, h), l in recipes.items() for r in l[:1])
stats["recipes_whose_affix_matches_word_form"] = fit_all

# ---------------- grammar
def allomorphs(cell):
    cell = cell.strip()
    m = re.match(r"IF (#V|V#) THEN (\S+) ELSE (\S+)$", cell)
    forms = [(m.group(1), m.group(2)), (None, m.group(3))] if m else [(None, cell)]
    out = []
    for cond, f in forms:
        if f.endswith(" -") or re.match(r"^\S+ -$", f): pass
        position = "prefix" if f.endswith("-") else "suffix" if f.startswith("-") else "word"
        out.append({**({"if": cond} if cond else {"else": True} if m else {}),
                    "ipa": nfc(f.strip("-").strip()), "position": position})
    return out

PERSON = {"1st Singular": "1SG", "2nd Singular": "2SG", "3rd Singular": "3SG", "3rd Singular Masc": "3SG.M",
          "3rd Singular Fem": "3SG.F", "1st Plural": "1PL", "2nd Plural": "2PL", "3rd Plural": "3PL"}
CAPTION_POS = {"Noun affix table": "NOUN", "Verb affix table": "VERB", "Adjective affix table": "ADJ"}

ops = vul["grammarEditor"]["ops"]
lines, buf = [], ""
for o in ops:
    ins = o["insert"]
    if not isinstance(ins, str): lines.append(("<embed>", {})); continue
    parts = ins.split("\n")
    for i, p in enumerate(parts):
        buf += p
        if i < len(parts) - 1:
            lines.append((buf, o.get("attributes", {}))); buf = ""

rules = []
section, caption, table, notes = None, None, [], collections.defaultdict(list)
def flush():
    global table
    if not table: return
    rowsd = collections.OrderedDict()
    for t, rid in table: rowsd.setdefault(rid, []).append(t)
    grid = list(rowsd.values())
    cap = caption or ""
    if cap.startswith("Pronoun table"):
        cols = [c.lower()[:3] for c in grid[0][1:]]
        rules.append(("PRON.SET", "pronoun_set", ["pronoun"],
                      {PERSON[r[0]]: dict(zip(cols, map(nfc, r[1:]))) for r in grid[1:]}))
    elif cap.startswith("Determiner table"):
        rules.append(("POSS.DET.SET", "possessive_set", ["possessive", "determiner"],
                      {PERSON[r[0]]: nfc(r[1]) for r in grid[1:]}))
    else:
        pos = next((v for k, v in CAPTION_POS.items() if cap.startswith(k)), "X")
        if grid[0][0] == "":                       # matrix: rows=person, cols=tense
            cols = grid[0][1:]
            for r in grid[1:]:
                for c, cell in zip(cols, r[1:]):
                    key = f"{pos}.{c.upper()}.{PERSON[r[0]]}"
                    rules.append((key, "affix", [pos.lower(), c.lower(), PERSON[r[0]].lower(), "agreement"],
                                  {"pos": pos.lower(), "features": {"tense": c.lower(), "person_number": PERSON[r[0]]},
                                   "allomorphs": allomorphs(cell), "source_section": section}))
        else:
            for label, cell in grid:
                if cell.strip() == "-": continue
                kind = "particle" if cell.strip().endswith(" -") else "affix"
                form = cell.strip()[:-2] if kind == "particle" else cell
                rules.append((f"{pos}.{label.upper()}", kind, [pos.lower(), label.lower()],
                              {"pos": pos.lower(), "features": {"category": label.lower()},
                               "allomorphs": allomorphs(form) if kind == "affix" else
                                             [{"ipa": nfc(form.strip()), "position": "before_verb"}],
                               "source_section": section}))
    table = []

for t, a in lines:
    if "table" in a:
        table.append((t, a["table"])); continue
    flush()
    if a.get("header"): section = t; caption = None
    elif a.get("code-block"): caption = t
    elif t and t != "<embed>": notes[section].append(t.replace("{{Langname}}", "Yopowi"))
flush()

for line in vul["derivationalAffixes"]["value"].splitlines():
    name, cell = [x.strip() for x in line.split("=", 1)]
    rules.append((f"DER.{name}", "affix", ["derivation", name.lower()],
                  {"features": {"derivation": name}, "allomorphs": allomorphs(cell)}))
rules.append(("ORTHOGRAPHY", "orthography", ["spelling"],
              {"ipa_to_spelling": [[nfc(a.strip()), b.strip()] for a, b in
                                   (l.split(">") for l in vul["spellingRules"]["value"].splitlines())],
               "conditions": {"#V": "stem begins with a vowel", "V#": "stem ends with a vowel"}}))
rules.append(("TYPOLOGY", "typology", ["word_order", "syntax"],
              {"word_order": vul["sentenceWordOrder"], "adjective": "after_noun", "adposition": "postposition",
               "articles": "none", "number_base": int(vul["customNumberBase"]["value"]),
               "notes": {k: v for k, v in notes.items() if v}}))

for key, kind, tags, doc in rules:
    h = hashlib.sha1(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cur.execute("""INSERT INTO grammar_rule(lang_id,rule_key,kind,concept_tags,doc,source_hash)
                   VALUES (%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (lang_id,rule_key) DO UPDATE
                   SET kind=EXCLUDED.kind, concept_tags=EXCLUDED.concept_tags,
                       doc=EXCLUDED.doc, source_hash=EXCLUDED.source_hash""",
                (LANG, key, kind, tags, Json(doc), h))

# collisions: affix / particle forms that are also standalone words
cur.execute("""
  WITH forms AS (
    SELECT g.rule_key, a->>'ipa' AS ipa
    FROM grammar_rule g, jsonb_array_elements(g.doc->'allomorphs') a
    WHERE g.lang_id=%s AND g.kind IN ('affix','particle') AND length(a->>'ipa') <= 3)
  SELECT f.ipa, array_agg(DISTINCT f.rule_key), array_agg(DISTINCT x.spelling || ' ''' || split_part(x.raw_english,';',1) || '''')
  FROM forms f JOIN lexeme x ON x.ipa = f.ipa AND x.lang_id=%s
  GROUP BY f.ipa""", (LANG, LANG))
for ipa, keys, lexs in cur.fetchall():
    cur.execute("""INSERT INTO grammar_rule(lang_id,rule_key,kind,concept_tags,doc,source_hash)
                   VALUES (%s,%s,'collision','{collision}',%s,%s)
                   ON CONFLICT (lang_id,rule_key) DO UPDATE SET doc=EXCLUDED.doc""",
                (LANG, f"COLLISION.{ipa}", Json({"ipa": ipa, "affix_rules": keys, "lexemes": lexs}),
                 hashlib.sha1(ipa.encode()).hexdigest()))
conn.commit()
print(dict(stats)); print('rejected:', REJECTED)
