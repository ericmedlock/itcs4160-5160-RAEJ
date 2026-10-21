# Yopowi Grammar \& Vocabulary Supplemental Reference

By Alec; polished by Google Gemini

This document serves as an official addendum to the Yopowi language specification, addressing edge cases in English translation, pronoun construction, word-order syntax, expanded numeral formations, and relative clause structures.

\---

## 1\. Pronominal Systems \& Determiners

### 1.1 Demonstratives \& Quantifiers

* **These / Those:** Number distinction is contextually inferred or marked on adjacent nouns. The demonstratives `kits` "this" and `tsedn` "that" are used identically for plural demonstratives (*these / those*).
* **Some:** Left untranslated in general declarative contexts; functions implicitly like the indefinite article "a / an".
* **Another:** Expressed using `lo` "other" as an adjective. When used as a standalone pronoun, it is rendered as `gohi lo` (where `gohi` functions as the pronominal "one").

### 1.2 Indefinites, Negatives, and Reciprocals

* **Neither:** Constructed using `nus` "either" combined with a negative predicate verb phrase.
* **Nobody:** Rendered using `killi` "somebody" combined with a negative predicate.
* **Anyone:** Expressed as `gohi legolp` "any one".
* **Whom:** Merged entirely with the primary interrogative pronoun `yi` "who".
* **Each Other / One Another:** Constructed using the tripartite sequence `gohi` + `lo` + `albi` "each another one".

### 1.3 Standalone Possessives \& Word Order Syntax

* **Standalone Possessives (*mine, yours, his, hers, ours, theirs, its*):** Formed by compounding the pronominal base `gohi` "one" with the regular possessive modifier (conceptually parallel to the Japanese `〜のもの` "thing/one of \~" construction).
* **Word Order Directive:** Contrary to automated default outputs (e.g., VulgarLang's initial mapping), **possessive modifiers strictly follow the governing noun** in standard Yopowi grammar; this fits more naturally with the head-initial tendencies of the rest of the syntax.

### 1.4 Reflexive Pronouns (*"-self / -selves"*)

Reflexive pronouns are formed using a corporal-metaphorical system rooted in `wad` "face; persona", mirroring Semitic reflexive patterns.

|Number|Pattern|Example Construction|English Equivalent|
|-|-|-|-|
|**Singular**|`wad` + Possessive|`wad \\\[possessive]`|*myself / yourself / himself / herself*|
|**Plural**|`otnawad` + Possessive|`otnawad \\\[possessive]`|*ourselves / yourselves / themselves*|

* *Example:* `otnawad lo` (*our faces*) --> **"ourselves"**

\---

## 2\. Modal Auxiliary Particles

* **Shall:** Expressed using the future/modal particle **`mba`** "will / should".

\---

## 3\. Numeral Formation \& Higher-Order Constants

Yopowi uses a base-10 multiplicative-additive counting system governed by the structural formula:

```
otna\\\[place] \\\[value] le \\\[remainder]
```

* **`otna`**: Plural prefix / marker for powers of ten
* **`le`**: Conjunction "and"

### 3.1 Core Number Terms

|Term|Value|Translation|
|-|-|-|
|**hetbok**|0|zero|
|**eyk**|1|one|
|**khuts**|2|two|
|**mbi**|5|five|
|**nik**|6|six|
|**cha**|9|nine|
|**hol**|10|ten|
|**wu**|100|hundred|
|**tsahe**|1,000|thousand|
|**kind**|1,000,000|million|
|**nond**|1,000,000,000|billion|
|**wayk**|1,000,000,000,000|trillion|

### 3.2 Standard Examples

* **21** (*two tens and one*):

> otnahol khuts le eyk



* **256** (*two hundreds, five tens, and six*):

> otnawu khuts le otnahol mbi le nik



* **10,000** (*ten thousands*):

> otnatsahe hol



### 3.3 Large Compound Numbers

For higher orders, place values are grouped by thousands in a structure analogous to English compound grouping.

* **999,999** (*999 thousand and 999*):

> otnatsahe {otnawu cha le otnahol cha le cha} le otnawu cha le otnahol cha le cha



\---

## 4\. Complex Syntax: Relative Clauses ("Nested Sentences")

Relative clauses (embedded modifier sentences) are introduced using the subordinating conjunction **`ke`** "that".

```
\\\[Head Noun] ke \\\[Subordinate Verb Phrase]
```

### Structural Examples

1. **Declarative Relative Phrase:**

> \\\*\\\*koyk ke heninyub kikhkahe\\\*\\\*
> \\\*"The woman that crashed the ship"\\\*



2. **Interrogative Matrix Clause with Embedded Relative:**

> \\\*\\\*Tsedn ndageu koyk ke heninyub kikhkahe?\\\*\\\*
> \\\*"Is that the woman that crashed the ship?"\\\*
> \\\*(Literal: That QUESTION-3SG-be woman that crashed ship?)\\\*

