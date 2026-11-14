# Predictive AI feeding the translator (Sprint 4 evidence)

`/api/detect-language` scores each word with the weights exported by the Spark ML model (`app/services/word_language_yopowi.json`); the web page uses its answer to set the translation direction.

Four calls against the running app (Docker, LM Studio, `openai/gpt-oss-20b`), captured with curl on 2026-11-14. Translate responses keep only translated_text, words_used, rules_used, unknown_words, latency_ms and is_fallback.

## (a) POST /api/detect-language: English sentence (gold sentence gs-025, English side)

Request:

```json
{
  "text": "I will convince my brother to visit the museum with me.",
  "lang": "yopowi"
}
```

Response (HTTP 200):

```json
{
  "language": "english",
  "p_english": 0.8378,
  "words": [
    {
      "word": "i",
      "label": "yopowi",
      "p_english": 0.2441
    },
    {
      "word": "will",
      "label": "english",
      "p_english": 0.5816
    },
    {
      "word": "convince",
      "label": "english",
      "p_english": 0.997
    },
    {
      "word": "my",
      "label": "english",
      "p_english": 0.9548
    },
    {
      "word": "brother",
      "label": "english",
      "p_english": 0.9994
    },
    {
      "word": "to",
      "label": "english",
      "p_english": 0.7202
    },
    {
      "word": "visit",
      "label": "english",
      "p_english": 0.9839
    },
    {
      "word": "the",
      "label": "english",
      "p_english": 0.8927
    },
    {
      "word": "museum",
      "label": "english",
      "p_english": 0.9988
    },
    {
      "word": "with",
      "label": "english",
      "p_english": 0.9041
    },
    {
      "word": "me",
      "label": "english",
      "p_english": 0.9391
    }
  ]
}
```

## (b) POST /api/detect-language: Yopowi sentence (gold sentence gs-025, Yopowi side)

Request:

```json
{
  "text": "Kid mba chaand tsows kigch khist nilkh ndik kinkh.",
  "lang": "yopowi"
}
```

Response (HTTP 200):

```json
{
  "language": "yopowi",
  "p_english": 0.0992,
  "words": [
    {
      "word": "kid",
      "label": "yopowi",
      "p_english": 0.3783
    },
    {
      "word": "mba",
      "label": "yopowi",
      "p_english": 0.0189
    },
    {
      "word": "chaand",
      "label": "yopowi",
      "p_english": 0.3467
    },
    {
      "word": "tsows",
      "label": "yopowi",
      "p_english": 0.0057
    },
    {
      "word": "kigch",
      "label": "yopowi",
      "p_english": 0.0101
    },
    {
      "word": "khist",
      "label": "yopowi",
      "p_english": 0.0501
    },
    {
      "word": "nilkh",
      "label": "yopowi",
      "p_english": 0.0096
    },
    {
      "word": "ndik",
      "label": "yopowi",
      "p_english": 0.0137
    },
    {
      "word": "kinkh",
      "label": "yopowi",
      "p_english": 0.0595
    }
  ]
}
```

## (c) POST /api/translate: English → Yopowi, the sentence from (a)

Request:

```json
{
  "text": "I will convince my brother to visit the museum with me.",
  "direction": "en_to_target",
  "lang": "yopowi"
}
```

Response (HTTP 200):

```json
{
  "translated_text": "kid mba cha-and tsows kigch elik nilkh kinkh kid",
  "words_used": [
    "and",
    "elik",
    "khist",
    "kid",
    "kigch",
    "kinkh",
    "lu",
    "nilkh",
    "tsows",
    "wibond"
  ],
  "rules_used": [
    "ADJ.COMPARATIVE",
    "ADJ.SUPERLATIVE",
    "DER.ACT.OF",
    "DER.ADVERB",
    "DER.AUG",
    "DER.DIM",
    "DER.DOER",
    "DER.HAVING.QUALITY.OF",
    "DER.NOUN.TO.VERB",
    "DER.PLACE.OF",
    "DER.PRODUCT.OF",
    "DER.QUALITY.OF.BEING",
    "DER.RELATING.TO",
    "DER.RESULT.OF.DOING",
    "DER.TENDING.TO",
    "DER.TO.MAKE",
    "NOUN.PLURAL",
    "NOUN.POSSESSIVE",
    "VERB.IMPERATIVE",
    "VERB.PASSIVE",
    "VERB.PAST.1PL",
    "VERB.PAST.1SG",
    "VERB.PAST.2PL",
    "VERB.PAST.2SG",
    "VERB.PAST.3PL",
    "VERB.PAST.3SG",
    "VERB.PERFECT",
    "VERB.PRESENT.1PL",
    "VERB.PRESENT.1SG",
    "VERB.PRESENT.2PL",
    "VERB.PRESENT.2SG",
    "VERB.PRESENT.3PL",
    "VERB.PRESENT.3SG",
    "VERB.QUESTION",
    "CONV.BE.PREDICATIVE_ADJ",
    "CONV.FUTURE.PERSON",
    "CONV.POSS.ORDER",
    "CONV.VERB.PREFIX_ORDER",
    "ORTHOGRAPHY",
    "VERB.FUTURE",
    "VERB.PROGRESSIVE",
    "POSS.DET.SET",
    "PRON.SET",
    "TYPOLOGY"
  ],
  "unknown_words": [],
  "latency_ms": 8409,
  "is_fallback": false
}
```

## (d) POST /api/translate: Yopowi → English, the sentence from (b)

Request:

```json
{
  "text": "Kid mba chaand tsows kigch khist nilkh ndik kinkh.",
  "direction": "target_to_en",
  "lang": "yopowi"
}
```

Response (HTTP 200):

```json
{
  "translated_text": "[UNK:chaand]",
  "words_used": [
    "and",
    "khist",
    "kid",
    "kid",
    "kigch",
    "kinkh",
    "mba",
    "mba",
    "ndik",
    "ndik",
    "nilkh",
    "tsows"
  ],
  "rules_used": [
    "ADJ.COMPARATIVE",
    "ADJ.SUPERLATIVE",
    "DER.ACT.OF",
    "DER.ADVERB",
    "DER.AUG",
    "DER.DIM",
    "DER.DOER",
    "DER.HAVING.QUALITY.OF",
    "DER.NOUN.TO.VERB",
    "DER.PLACE.OF",
    "DER.PRODUCT.OF",
    "DER.QUALITY.OF.BEING",
    "DER.RELATING.TO",
    "DER.RESULT.OF.DOING",
    "DER.TENDING.TO",
    "DER.TO.MAKE",
    "NOUN.PLURAL",
    "NOUN.POSSESSIVE",
    "VERB.IMPERATIVE",
    "VERB.PASSIVE",
    "VERB.PAST.1PL",
    "VERB.PAST.1SG",
    "VERB.PAST.2PL",
    "VERB.PAST.2SG",
    "VERB.PAST.3PL",
    "VERB.PAST.3SG",
    "VERB.PERFECT",
    "VERB.PRESENT.1PL",
    "VERB.PRESENT.1SG",
    "VERB.PRESENT.2PL",
    "VERB.PRESENT.2SG",
    "VERB.PRESENT.3PL",
    "VERB.PRESENT.3SG",
    "VERB.QUESTION",
    "COLLISION.e",
    "COLLISION.esk",
    "COLLISION.ge",
    "COLLISION.hi",
    "COLLISION.hu",
    "COLLISION.i",
    "COLLISION.ik",
    "COLLISION.ilp",
    "COLLISION.isk",
    "COLLISION.ji",
    "COLLISION.ju",
    "COLLISION.ᵐba",
    "COLLISION.na",
    "COLLISION.ⁿda",
    "COLLISION.ⁿdi",
    "COLLISION.ni",
    "COLLISION.no",
    "COLLISION.ᵑge",
    "COLLISION.otn",
    "COLLISION.oʦ",
    "COLLISION.ʦe",
    "COLLISION.ʦu",
    "COLLISION.ʧa",
    "COLLISION.ʧe",
    "COLLISION.uk",
    "COLLISION.ulʧ",
    "COLLISION.we",
    "COLLISION.wu",
    "CONV.BE.PREDICATIVE_ADJ",
    "CONV.FUTURE.PERSON",
    "CONV.POSS.ORDER",
    "CONV.VERB.PREFIX_ORDER",
    "ORTHOGRAPHY",
    "VERB.FUTURE",
    "VERB.PROGRESSIVE",
    "POSS.DET.SET",
    "PRON.SET",
    "TYPOLOGY"
  ],
  "unknown_words": [
    "chaand"
  ],
  "latency_ms": 3059,
  "is_fallback": false
}
```

Known limitation: Yopowi → English is preliminary (whole-word lookup; morphology parser deferred to SCRUM-112). For gs-025 the model returned only the unknown word; (e) shows a sentence it handles.

## (e) POST /api/translate: Yopowi → English, the Yopowi side of gold sentence gs-001

Request:

```json
{
  "text": "Al kigch mba gelub akhu ngolt khablodi chu.",
  "direction": "target_to_en",
  "lang": "yopowi"
}
```

Response (HTTP 200):

```json
{
  "translated_text": "My mother should [UNK:gelub] an umbrella black market at.",
  "words_used": [
    "akhu",
    "al",
    "chu",
    "khablodi",
    "kigch",
    "lub",
    "mba",
    "mba",
    "ngolt"
  ],
  "rules_used": [
    "ADJ.COMPARATIVE",
    "ADJ.SUPERLATIVE",
    "DER.ACT.OF",
    "DER.ADVERB",
    "DER.AUG",
    "DER.DIM",
    "DER.DOER",
    "DER.HAVING.QUALITY.OF",
    "DER.NOUN.TO.VERB",
    "DER.PLACE.OF",
    "DER.PRODUCT.OF",
    "DER.QUALITY.OF.BEING",
    "DER.RELATING.TO",
    "DER.RESULT.OF.DOING",
    "DER.TENDING.TO",
    "DER.TO.MAKE",
    "NOUN.PLURAL",
    "NOUN.POSSESSIVE",
    "VERB.IMPERATIVE",
    "VERB.PASSIVE",
    "VERB.PAST.1PL",
    "VERB.PAST.1SG",
    "VERB.PAST.2PL",
    "VERB.PAST.2SG",
    "VERB.PAST.3PL",
    "VERB.PAST.3SG",
    "VERB.PERFECT",
    "VERB.PRESENT.1PL",
    "VERB.PRESENT.1SG",
    "VERB.PRESENT.2PL",
    "VERB.PRESENT.2SG",
    "VERB.PRESENT.3PL",
    "VERB.PRESENT.3SG",
    "VERB.QUESTION",
    "COLLISION.e",
    "COLLISION.esk",
    "COLLISION.ge",
    "COLLISION.hi",
    "COLLISION.hu",
    "COLLISION.i",
    "COLLISION.ik",
    "COLLISION.ilp",
    "COLLISION.isk",
    "COLLISION.ji",
    "COLLISION.ju",
    "COLLISION.ᵐba",
    "COLLISION.na",
    "COLLISION.ⁿda",
    "COLLISION.ⁿdi",
    "COLLISION.ni",
    "COLLISION.no",
    "COLLISION.ᵑge",
    "COLLISION.otn",
    "COLLISION.oʦ",
    "COLLISION.ʦe",
    "COLLISION.ʦu",
    "COLLISION.ʧa",
    "COLLISION.ʧe",
    "COLLISION.uk",
    "COLLISION.ulʧ",
    "COLLISION.we",
    "COLLISION.wu",
    "CONV.BE.PREDICATIVE_ADJ",
    "CONV.FUTURE.PERSON",
    "CONV.POSS.ORDER",
    "CONV.VERB.PREFIX_ORDER",
    "ORTHOGRAPHY",
    "VERB.FUTURE",
    "VERB.PROGRESSIVE",
    "POSS.DET.SET",
    "PRON.SET",
    "TYPOLOGY"
  ],
  "unknown_words": [
    "gelub"
  ],
  "latency_ms": 7096,
  "is_fallback": false
}
```
