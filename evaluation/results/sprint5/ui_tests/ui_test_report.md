# UI test report (2026-11-22 11:11)

App: http://localhost:8000. HARD = asserted; SOFT = exact model text, recorded only (it can drift across model reloads).

## HARD checks

| Test | Result |
|---|---|
| test_demo_video[chromium] | passed |
| test_results_page_loads_with_every_card[chromium] | passed |
| test_headline_shows_the_official_chrf_from_the_json[chromium] | passed |
| test_nav_works_both_ways[chromium] | passed |
| test_explorer_toggles_direction[chromium] | passed |
| test_01_page_load[chromium] | passed |
| test_02_example_buttons[chromium] | passed |
| test_03_round_trip[chromium] | passed |
| test_04_unknown_word[chromium] | passed |
| test_05_direction_guard[chromium] | passed |
| test_06_auto_detect[chromium] | passed |
| test_07_gold_sentence_and_evidence[chromium] | passed |
| test_08_edge_inputs[chromium] | passed |
| test_08b_punctuation_only[chromium] | passed |
| test_08c_never_a_blank_result[chromium] | passed |
| test_09_server_errors[chromium] | passed |
| test_10_repeatability[chromium] | passed |

## SOFT checks

| Test | Check | Match | Expected | Actual | Note |
|---|---|---|---|---|---|
| test_02_example_buttons[chromium] | en_to_target: You all ran to the tree. | yes | tsi itkimbikhsa ughotte mbil | tsi itkimbikhsa ughotte mbil |  |
| test_02_example_buttons[chromium] | target_to_en: Tsi itkimbikhsa ughotte mbil. | no | you all ran to the tree | you all ran towards the tree |  |
| test_02_example_buttons[chromium] | en_to_target: I eat bread. | yes | kid chakhipkhe ngahki | kid chakhipkhe ngahki |  |
| test_02_example_buttons[chromium] | target_to_en: Kid chakhipkhe ngahki. | yes | i eat bread | i eat bread |  |
| test_03_round_trip[chromium] | round trip | no | you all ran to the tree | you all ran towards the tree | via: tsi itkimbikhsa ughotte mbil |
| test_04_unknown_word[chromium] | output marks pizza as [UNK:pizza] | yes | yes | yes | kid khipkhe [UNK:pizza] |
| test_07_gold_sentence_and_evidence[chromium] | gold: The old man and his dog walk to the river every morning. | no | chitn yolkh le nohisu ndi naliws khalcho mbil tsewch tsunw tsig | chitn yolkh le nohisu ndi nalws khalcho mbil tsig tsewch tsunw |  |
| test_08_edge_inputs[chromium] | 2,000-character input | (observation) |  | the box kept 500 characters; the page showed: chitn yolkh gelisw mbil khalcho tsig tsewch tsunw nohisu ndi kinkh |  |
| test_10_repeatability[chromium] | repeatability x3 | yes | tsi itkimbikhsa ughotte mbil | tsi itkimbikhsa ughotte mbil |  |

## Demo video

- demo_backup.mp4: 2.2 MB
- demo_backup.webm: 8.6 MB

Screenshots: `<test>__<step>.png` in this folder (git-ignored).
