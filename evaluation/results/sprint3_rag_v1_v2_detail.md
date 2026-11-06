# Detail report · sprint3_rag_v1_v2

- Date: 2026-11-05T18:29:46+00:00
- Model: lmstudio `openai/gpt-oss-20b`, temperature 0
- Grammar format: `text` · SIMILARITY_THRESHOLD: 0.69
- Prompt versions: `v1` (template_hash `16e7a56aa1a4`), `v2` (template_hash `57fd7e39864d`)
- 25 sentences × 3 run(s) · fact_translation ids 463–612
- Summary metrics: [sprint3_rag_v1_v2.md](sprint3_rag_v1_v2.md)

## Consistency across runs

Every sentence gave the same output (after normalization) in all 3 runs, for every prompt version. The rest of this report uses run 1.

## Per sentence (run 1)

| id | English | gold Yopowi | v1 output | v1 F1 | v2 output | v2 F1 | Δ (v2 − v1) | flags |
|---|---|---|---|---|---|---|---|---|
| gs-001 | My mother will buy a blue umbrella at the market. | `Al kigch mba gelub akhu ngolt khablodi chu.` | `al kigch mba ge-lub akhu ngolt chu khablodi` | 0.875 | `Al kigch mba gelub akhu ngolt chu khablodi.` | 1.000 | +0.125 | v1: I1 H<br>v2: — |
| gs-002 | The old man and his dog walk to the river every morning. | `Chitn yolkh le nohisu ndi naliws khalcho mbil tsewch tsunw tsig.` | `chitn yolkh le nohisu ndi nalios mbil khalcho tsewch tsunw` | 0.857 | `Chitn le nohisu ndi na-liws mbil khalcho tsewch tsunw.` | 0.800 | -0.057 | v1: I1<br>v2: I1 H |
| gs-003 | We should drink water after a long run in the sun. | `Ni imba gakhku yald yumbikhsa chul numb ko wokhi.` | `ni [UNK:should] gakhku yald wokhi mbikhsa chul numb` | 0.706 | `Ni [UNK:should] gakhku yald wokhi mbikhsa chul ko numb.` | 0.778 | +0.072 | v1: U1<br>v2: U1 |
| gs-004 | I never eat salad for breakfast. | `Kid ndins chakhipkhe agu yust li.` | `kid ndins cha-khipkhe agu kud yust` | 0.667 | `Kid cha-khipkhe agu kud yust.` | 0.545 | -0.121 | v1: I1 H<br>v2: I1 H |
| gs-005 | Your children can sing a song before they go to bed. | `Otnane o nakhol uchteots uchte ho nawo ngahomb mbil tsunw.` | `otna-ne khug nutcheteots uchte tsunw ho nawo mbil nghahomb` | 0.526 | `Ho wo mbil ngahomb tsunw uchte.` | 0.625 | +0.099 | v1: I3 H<br>v2: P1 |
| gs-006 | The bee will land on a red flower in our garden. | `Amb mba getsad chiba ndikhu hid ngepkha lo ko.` | `amb mba [UNK:land] hid ndikhu chiba ko lo ngepkha` | 0.889 | `amb mba ge-[UNK:land] hid ndikhu chiba ko lo ngepkha.` | 0.889 | +0.000 | v1: U1<br>v2: U1 I1 |
| gs-007 | They often sail a small boat near the horizon. | `Ho hublolch nambews achowpu yo alkh yeld.` | `ho hublolch nambe achowpu yo yeld alkh.` | 0.857 | `Ho na mbews yo achowpu yeld alkh.` | 0.714 | -0.143 | v1: —<br>v2: P1 |
| gs-008 | She would like a discount on that table. | `Kankh gendets mbo akhuch tsedn awch hid.` | `kankh mba ge-inbudn akhuch hid awch [UNK:that]` | 0.571 | `kankh mba inbudn akhuch hid awch.` | 0.615 | +0.044 | v1: U1 I1 H<br>v2: — |
| gs-009 | You can see the moon from the top of the hill. | `Lus tsekhol gegch ndebsa tsos wetsodyo kis.` | `lus gegch ndebsa kis tsos tsodyo` | 0.769 | `Lus tsgegch ndebsa kis tsos hill.` | 0.615 | -0.154 | v1: —<br>v2: — |
| gs-010 | A young girl will paint a picture of a buffalo. | `Natyi iyatse mba getsendots ngilu anwe hill.` | `natyi iyatse mba ge- [UNK:paint] ngilu hill anw e` | 0.625 | `natyi iyatse mba ge- [UNK:paint] ngilu hill anwe.` | 0.800 | +0.175 | v1: U1 I1<br>v2: U1 I1 |
| gs-011 | I love the smell of rain at night. | `Kid chainbudn wistilp yald hill ye chu.` | `kid inbudn [UNK:smell] hill yald chu ye` | 0.714 | `Kid cha-nogyi [UNK:smell] hill yald chu ye.` | 0.714 | +0.000 | v1: P1 U1<br>v2: U1 I1 H |
| gs-012 | We will cook fish and rice for dinner tonight. | `Ni mba iheb golch le wong gisk li tsimb.` | `Ni mba iheb golch le wong kud gisk tsimb.` | 0.889 | `Ni mba iheb golch le wong kud gisk tsimb.` | 0.889 | +0.000 | v1: —<br>v2: — |
| gs-013 | He could not find his key under the bed. | `Wu nde helest hach yewtsig ndi ngahomb isk.` | `wu hach [UNK:could] [UNK:not] yewtsig isk ngahomb.` | 0.667 | `Wu hehatch yewtsig we isk ngahomb.` | 0.571 | -0.095 | v1: U2<br>v2: I1 |
| gs-014 | The politician will speak to the crowd tomorrow. | `Atilch mba gekog kunas mbil khutn.` | `atilch mba geech mbil kunas khutn` | 0.833 | `atilch mba gegok mbil kunas khutn.` | 0.833 | +0.000 | v1: —<br>v2: — |
| gs-015 | My father should modify the old engine before winter. | `Kulka kigch gemba akh yilb yolkh lils mbok tsunw.` | `kigch kulka mba ge-akh yilb yolkh tsunw lils mbok.` | 0.778 | `Kulka kigch [UNK:should] geakh yilb yolkh tsunw lils mbok.` | 0.778 | +0.000 | v1: P1 I1 H<br>v2: U1 |
| gs-016 | They never drink whiskey on a school night. | `Ho ndins nagakhku ahe ye che hid.` | `ho ndins na-gakhku ahe hid che ye` | 0.857 | `Ho ndins nagakhku ahe hid che ye.` | 1.000 | +0.143 | v1: I1 H<br>v2: — |
| gs-017 | Each student will test the new equipment in the laboratory. | `Albi kak mba gealb adn tsemb gulp ko.` | `[UNK:each] kak mba ge-hu adn ko [UNK:laboratory].` | 0.533 | `Kak mba gehhu adn tsemb ko gulp.` | 0.800 | +0.267 | v1: U2 I1 H<br>v2: — |
| gs-018 | I always glance at the clock during a long class. | `Kid yak chaahkatn tsib chu hitsi chul yuytul.` | `kid chahkatn yak chu tsib hitsi chul yuytul` | 0.875 | `Kid yak chaahkatn tsib chu hitsi chul yuytul.` | 1.000 | +0.125 | v1: —<br>v2: EX |
| gs-019 | The doll and the puppet sit on a shelf in my room. | `Ad le ad nalaws nossi hid khelka kigch ko.` | `otnad le [UNK:puppet] na-laws hid nossi ko gotn kigch` | 0.556 | `ad le [UNK:puppet] na-laws hid nosi ko gotn kigch.` | 0.556 | +0.000 | v1: U1 I1 H<br>v2: U1 I1 H |
| gs-020 | You should soak the rice in water for an hour. | `Lus tsemba ahweb wong yald ko kug ndoll.` | `lus eahweb wong ko yald ndoll kug` | 0.800 | `Lus tsaahweb wong ko yald li kug.` | 0.667 | -0.133 | v1: —<br>v2: I1 |
| gs-021 | Our dog will vanish if you open the gate. | `Nohisu lo mba geach chi lus tselowalots mbesk.` | `nohisu lo mba ge-ach chi lus tse-lowalots mbesk` | 0.750 | `Nohisu lo mba ge-ach chi wamb tse-lowalots mbesk.` | 0.625 | -0.125 | v1: I2 H<br>v2: I2 H |
| gs-022 | She will wake up early and walk to the beach. | `Kankh mba geanda khinsisk le mba geliws tsowso khotn mbil.` | `kankh mba geanda khins le mba gelisw mbil tsowso khotn` | 0.800 | `kankh mba geanda khins le ge liws mbil tsowso khotn.` | 0.700 | -0.100 | v1: I1<br>v2: P1 |
| gs-023 | We can supply food and clothing for the poor. | `Ni ikhol akak anw le apa otnakehiwch kik kud.` | `ni akak anw le apa kud kik` | 0.875 | `Ni [UNK:can] lus anw le apa kud kik.` | 0.706 | -0.169 | v1: —<br>v2: U1 |
| gs-024 | The cat will lick her paw after a meal. | `Ngats mba geagi als ka wopu wokhi.` | `ngats mba geagi als ka wokhi wopu` | 1.000 | `Ngats mba geagi wokhi wopu.` | 0.833 | -0.167 | v1: —<br>v2: — |
| gs-025 | I will convince my brother to visit the museum with me. | `Kid mba chaand tsows kigch khist nilkh ndik kinkh.` | `kid mba cha-and tsows kigch elik nilkh lu kid` | 0.556 | `Kid mba chand tsows kigch elik nilkh kinkh ndik.` | 0.778 | +0.222 | v1: I1 H<br>v2: — |

Mean word F1 over all runs: v1 0.753, v2 0.753.

Flags: `EX` exact match (after normalization); `P<n>` n person-marked verbs missing their person prefix; `U<n>` n [UNK:...] markers; `I<n>` n invalid output words (total − valid: not a dictionary word, even with known affixes); `H` hyphenated affix: a word with "-" between letters; `IPA` IPA characters in the output; `FB` fallback (no output).

## v2 vs v1 (run 1)

- v2 better: 9 (gs-001, gs-003, gs-005, gs-008, gs-010, gs-016, gs-017, gs-018, gs-025)
- Tied: 6 (gs-006, gs-011, gs-012, gs-014, gs-015, gs-019)
- v2 worse: 10 (gs-002, gs-004, gs-007, gs-009, gs-013, gs-020, gs-021, gs-022, gs-023, gs-024)

**Biggest gains**

| id | Δ | v1 | v2 | gold |
|---|---|---|---|---|
| gs-017 | +0.267 | `[UNK:each] kak mba ge-hu adn ko [UNK:laboratory].` (0.533) | `Kak mba gehhu adn tsemb ko gulp.` (0.800) | `Albi kak mba gealb adn tsemb gulp ko.` |
| gs-025 | +0.222 | `kid mba cha-and tsows kigch elik nilkh lu kid` (0.556) | `Kid mba chand tsows kigch elik nilkh kinkh ndik.` (0.778) | `Kid mba chaand tsows kigch khist nilkh ndik kinkh.` |
| gs-010 | +0.175 | `natyi iyatse mba ge- [UNK:paint] ngilu hill anw e` (0.625) | `natyi iyatse mba ge- [UNK:paint] ngilu hill anwe.` (0.800) | `Natyi iyatse mba getsendots ngilu anwe hill.` |
| gs-016 | +0.143 | `ho ndins na-gakhku ahe hid che ye` (0.857) | `Ho ndins nagakhku ahe hid che ye.` (1.000) | `Ho ndins nagakhku ahe ye che hid.` |
| gs-001 | +0.125 | `al kigch mba ge-lub akhu ngolt chu khablodi` (0.875) | `Al kigch mba gelub akhu ngolt chu khablodi.` (1.000) | `Al kigch mba gelub akhu ngolt khablodi chu.` |

**Biggest losses**

| id | Δ | v1 | v2 | gold |
|---|---|---|---|---|
| gs-023 | -0.169 | `ni akak anw le apa kud kik` (0.875) | `Ni [UNK:can] lus anw le apa kud kik.` (0.706) | `Ni ikhol akak anw le apa otnakehiwch kik kud.` |
| gs-024 | -0.167 | `ngats mba geagi als ka wokhi wopu` (1.000) | `Ngats mba geagi wokhi wopu.` (0.833) | `Ngats mba geagi als ka wopu wokhi.` |
| gs-009 | -0.154 | `lus gegch ndebsa kis tsos tsodyo` (0.769) | `Lus tsgegch ndebsa kis tsos hill.` (0.615) | `Lus tsekhol gegch ndebsa tsos wetsodyo kis.` |
| gs-007 | -0.143 | `ho hublolch nambe achowpu yo yeld alkh.` (0.857) | `Ho na mbews yo achowpu yeld alkh.` (0.714) | `Ho hublolch nambews achowpu yo alkh yeld.` |
| gs-020 | -0.133 | `lus eahweb wong ko yald ndoll kug` (0.800) | `Lus tsaahweb wong ko yald li kug.` (0.667) | `Lus tsemba ahweb wong yald ko kug ndoll.` |

## By category (run 1)

Categories come from the gold set; a sentence counts in every category it has. Sorted by v1 word F1, lowest first.

| category | sentences | v1 F1 | v2 F1 |
|---|---|---|---|
| subordinate-clause | 2 | 0.638 | 0.625 |
| negation | 1 | 0.667 | 0.571 |
| past | 1 | 0.667 | 0.571 |
| plural | 2 | 0.701 | 0.665 |
| 1sg | 4 | 0.703 | 0.759 |
| derivation | 7 | 0.708 | 0.725 |
| modal | 8 | 0.712 | 0.669 |
| 3pl | 5 | 0.731 | 0.739 |
| pronoun | 16 | 0.742 | 0.721 |
| present | 14 | 0.743 | 0.722 |
| possessive | 11 | 0.747 | 0.734 |
| postposition | 24 | 0.753 | 0.759 |
| 3sg | 11 | 0.756 | 0.768 |
| 2sg | 3 | 0.773 | 0.636 |
| future | 10 | 0.775 | 0.815 |
| adjective | 10 | 0.787 | 0.826 |
| coordination | 5 | 0.795 | 0.730 |
| compound | 3 | 0.812 | 0.759 |
| 1pl | 3 | 0.823 | 0.791 |

## Error patterns (run 1)

### Hyphenated affixes

| version | outputs with a hyphenated word | ids | word F1 (run 1) | what-if F1, hyphens removed (not the official metric) |
|---|---|---|---|---|
| v1 | 10 of 25 | gs-001, gs-004, gs-005, gs-008, gs-015, gs-016, gs-017, gs-019, gs-021, gs-025 | 0.753 | 0.793 |
| v2 | 5 of 25 | gs-002, gs-004, gs-011, gs-019, gs-021 | 0.753 | 0.779 |

What-if, not the official metric: hyphens between letters are removed (`ge-lub` → `gelub`), then the output is scored with the same normalization and word F1 as run_eval.

### [UNK] markers

| version | markers | sentences | words (count) |
|---|---|---|---|
| v1 | 10 | gs-003, gs-006, gs-008, gs-010, gs-011, gs-013, gs-017, gs-019 | could (1), each (1), laboratory (1), land (1), not (1), paint (1), puppet (1), should (1), smell (1), that (1) |
| v2 | 7 | gs-003, gs-006, gs-010, gs-011, gs-015, gs-019, gs-023 | should (2), can (1), land (1), paint (1), puppet (1), smell (1) |

### Invalid output words

The results file stores only the count per output (total − valid words); which words were invalid needs the dictionary, which this report does not read.

| version | invalid words | sentence (count): output |
|---|---|---|
| v1 | 16 | gs-001 (1): `al kigch mba ge-lub akhu ngolt chu khablodi`<br>gs-002 (1): `chitn yolkh le nohisu ndi nalios mbil khalcho tsewch tsunw`<br>gs-004 (1): `kid ndins cha-khipkhe agu kud yust`<br>gs-005 (3): `otna-ne khug nutcheteots uchte tsunw ho nawo mbil nghahomb`<br>gs-008 (1): `kankh mba ge-inbudn akhuch hid awch [UNK:that]`<br>gs-010 (1): `natyi iyatse mba ge- [UNK:paint] ngilu hill anw e`<br>gs-015 (1): `kigch kulka mba ge-akh yilb yolkh tsunw lils mbok.`<br>gs-016 (1): `ho ndins na-gakhku ahe hid che ye`<br>gs-017 (1): `[UNK:each] kak mba ge-hu adn ko [UNK:laboratory].`<br>gs-019 (1): `otnad le [UNK:puppet] na-laws hid nossi ko gotn kigch`<br>gs-021 (2): `nohisu lo mba ge-ach chi lus tse-lowalots mbesk`<br>gs-022 (1): `kankh mba geanda khins le mba gelisw mbil tsowso khotn`<br>gs-025 (1): `kid mba cha-and tsows kigch elik nilkh lu kid` |
| v2 | 10 | gs-002 (1): `Chitn le nohisu ndi na-liws mbil khalcho tsewch tsunw.`<br>gs-004 (1): `Kid cha-khipkhe agu kud yust.`<br>gs-006 (1): `amb mba ge-[UNK:land] hid ndikhu chiba ko lo ngepkha.`<br>gs-010 (1): `natyi iyatse mba ge- [UNK:paint] ngilu hill anwe.`<br>gs-011 (1): `Kid cha-nogyi [UNK:smell] hill yald chu ye.`<br>gs-013 (1): `Wu hehatch yewtsig we isk ngahomb.`<br>gs-019 (1): `ad le [UNK:puppet] na-laws hid nosi ko gotn kigch.`<br>gs-020 (1): `Lus tsaahweb wong ko yald li kug.`<br>gs-021 (2): `Nohisu lo mba ge-ach chi wamb tse-lowalots mbesk.` |

### Missing person prefixes

| version | verbs | sentences (count) |
|---|---|---|
| v1 | 2 | gs-011 (1), gs-015 (1) |
| v2 | 3 | gs-005 (1), gs-007 (1), gs-022 (1) |

## Retrieval probes (Recall@k)

Vector search at SIMILARITY_THRESHOLD 0.69, top 5.

| probe | expected | rank | top candidates |
|---|---|---|---|
| devour | eat | not found | — |
| consume | eat | not found | — |
| sprint | run | not found | — |
| stroll | walk | not found | — |
| slumber | sleep | not found | — |
| observe | see | not found | kotsnutseyt, hedn, chehbe, nogyi, tseso |
| gaze | look | not found | ahkatn, waws, mbamb, lilts mbamb, gamb |
| conclude | end | 3 | umb, yitslost, umb, umbilp, kol |
| hound | dog | not found | — |
| feline | cat | 1 | ngats, nongats, lots, chohegch, himb |
| dwelling | house | not found | — |
| automobile | car | 1 | ndedn, kulkh, yilb, lots, iws kich |
| physician | doctor | 1 | khows, mbepauyt, atilch, yolt, mbepa |
| pupil | student | not found | — |
| timber | wood | not found | — |
| lad | boy | not found | — |
| steed | horse | not found | — |
| vessel | ship | not found | — |
| blaze | fire | not found | — |
| brook | river | not found | — |
| summit | top | not found | — |
| instructor | teacher | 1 | chelch, kiso, uhil, yolt, ikhsiguk |
| attire | clothes | 1 | apa, gust, tsawch, wilt, mbowts |
| cash | money | 1 | wemb, yayto, hapkha, hub, tsobilt |
| tiny | small | not found | — |
| joyful | happy | not found | — |
| sorrowful | sad | not found | — |
| rapid | fast | not found | — |
| frigid | cold | not found | — |
| youthful | young | 2 | yatse, iyatse, ne, yolkh, indo |

- Found at rank 1: 6 of 30
- Found in top 5: 8 of 30
- No candidate above the threshold: 20 of 30

## Notes

- Lowest-scoring category for v1: subordinate-clause (2 sentences, v1 0.638, v2 0.625).
- Lowest-scoring category for v2: negation (0.571).
- v1: no [UNK] word appears more than once (10 different words).
- Most common [UNK] word in v2: should (2).
- v1: 10 outputs have a hyphenated word; removing the hyphens would move run-1 word F1 from 0.753 to 0.793 (what-if, not the official metric).
- v2: 5 outputs have a hyphenated word; removing the hyphens would move run-1 word F1 from 0.753 to 0.779 (what-if, not the official metric).
- v2 vs v1, run 1: 9 better, 6 tied, 10 worse.
- 20 of 30 probes returned no candidate above the threshold.
