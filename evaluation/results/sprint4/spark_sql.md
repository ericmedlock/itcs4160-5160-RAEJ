# Spark SQL queries (SCRUM-110)

Language `yopowi`, run 2026-11-08T16:06:29+00:00, with `python -m app.pipeline.sql_queries --lang-code yopowi`.
Views: `lexeme`, `sense`, `derivation`, `derivation_part` (Silver); `pos_features`, `lexicon_stats` (Gold).

## 1. Which parts of speech have the most meanings per word (polysemy by POS)?

```sql
SELECT pos_code, words, meanings, avg_meanings_per_word
FROM lexicon_stats
ORDER BY avg_meanings_per_word DESC, words DESC
```

| pos_code | words | meanings | avg_meanings_per_word |
|---|---|---|---|
| v | 790 | 1396 | 1.767 |
| adj | 336 | 514 | 1.53 |
| adv | 75 | 101 | 1.347 |
| n | 1676 | 2231 | 1.331 |
| prep | 44 | 57 | 1.295 |
| conj | 15 | 18 | 1.2 |
| pron | 46 | 51 | 1.109 |
| det | 25 | 26 | 1.04 |
| num | 19 | 19 | 1.0 |
| interj | 7 | 7 | 1.0 |
| dem | 4 | 4 | 1.0 |

11 row(s).

## 2. How many English glosses map to more than one Yopowi word, and which have the most?

```sql
WITH shared AS (
    SELECT s.gloss_norm,
           count(DISTINCT s.lexeme_id) AS yopowi_words,
           concat_ws(', ', sort_array(collect_set(x.spelling))) AS spellings
    FROM sense AS s
    JOIN lexeme AS x ON x.lexeme_id = s.lexeme_id
    GROUP BY s.gloss_norm
    HAVING count(DISTINCT s.lexeme_id) > 1
)
SELECT gloss_norm, yopowi_words, spellings,
       count(*) OVER () AS glosses_with_several_words
FROM shared
ORDER BY yopowi_words DESC, gloss_norm
LIMIT 15
```

| gloss_norm | yopowi_words | spellings | glosses_with_several_words |
|---|---|---|---|
| work | 6 | ib, kamb, nel, tsakh, tsate | 594 |
| be | 4 | kho, og, u, wa | 594 |
| bow | 4 | guch, kayk, lohwa, ndal | 594 |
| call | 4 | chupkhu, nda, ngung, tsug | 594 |
| clutch | 4 | is, kitn, kult, lagdiku | 594 |
| cook | 4 | heb, hebulch, kand, tsuns | 594 |
| fixture | 4 | adn, khodn, yambak, yupnupwe | 594 |
| great | 4 | go, kha, mbani, ndualt | 594 |
| it | 4 | higch, ka, kankh, wu | 594 |
| keep | 4 | chedye, igch, tsowkuls, yuhkewts | 594 |
| light | 4 | ild, lopyo, ndolt, numb | 594 |
| mock | 4 | holp, hotn, huho, tses | 594 |
| pretty | 4 | khewch, natn, tsald, yiwts | 594 |
| skim | 4 | kabi, lons, yokhsipto, yuchipkho | 594 |
| state | 4 | khas, kog, kungi, ndu | 594 |

15 row(s).

## 3. Which affixes build the most derived words?

```sql
SELECT p.ref_text AS affix,
       count(DISTINCT d.derived_lexeme_id) AS derived_words,
       concat_ws(', ', slice(sort_array(collect_set(x.spelling)), 1, 5)) AS examples
FROM derivation_part AS p
JOIN derivation AS d ON d.derivation_id = p.derivation_id
JOIN lexeme AS x ON x.lexeme_id = d.derived_lexeme_id
WHERE p.part_kind = 'affix'
GROUP BY p.ref_text
ORDER BY derived_words DESC, affix
LIMIT 15
```

| affix | derived_words | examples |
|---|---|---|
| ACT.OF | 56 | yalb, yibsi, yilp, yobsal, yok |
| DOER | 40 | atilch, chelch, chibalch, gitkhachulch, habelch |
| QUALITY.OF.BEING | 30 | huchols, huchul, huelt, huhel, huheli |
| HAVING.QUALITY.OF | 29 | chund, ichuhing, igeng, ihalkh, ihilts |
| NOUN.TO.VERB | 20 | chekhaots, gewtsots, iwchots, kabots, kenwots |
| PRODUCT.OF | 17 | chipechik, chuswek, gombik, ingaltsak, isollek |
| RELATING.TO | 14 | atiuyt, changuyt, chenguyt, cheuyt, cheykuyt |
| ADVERB | 12 | chunchisk, gapkhondusk, khunsisk, kinchagisk, kipwichisk |
| PLACE.OF | 8 | chokuk, hitnuk, ikuk, kechuk, mbiduk |
| TENDING.TO | 8 | gambi, gewtsotsi, hinsi, kottai, loldi |
| RESULT.OF.DOING | 6 | chubilp, hanbailp, ledilp, mbuchilp, umbilp |
| AUG | 4 | khiknawchedya, ndiltsedya, ndutgudya, yolkhedya |
| DIM | 4 | nochikha, nokhablodi, nongats, nonohisu |

13 row(s).
