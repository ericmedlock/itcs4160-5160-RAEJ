# UI test report (2026-11-25 11:54)

App: http://localhost:8000. HARD = asserted; SOFT = exact model text, recorded only (it can drift across model reloads).

## HARD checks

| Test | Result |
|---|---|
| test_each_chrf_value_reads_the_same_everywhere_it_is_shown[chromium] | passed |
| test_poster_benchmark_tile_shows_no_chrf_and_names_its_benchmark[chromium] | passed |
| test_focus_starts_in_the_sentence_box[chromium] | passed |
| test_trackpad_swipe_cannot_navigate_back_or_forward[chromium] | passed |
| test_nav_links_are_in_the_same_place_on_both_pages[chromium-1280x720] | passed |
| test_nav_links_are_in_the_same_place_on_both_pages[chromium-1920x1080] | passed |
| test_demo_path[chromium-1] | passed |
| test_demo_video[chromium] | passed |
| test_each_working_example_shows_its_translation_and_evidence[chromium-ex1_en] | passed |
| test_each_working_example_shows_its_translation_and_evidence[chromium-ex1_yo] | passed |
| test_each_working_example_shows_its_translation_and_evidence[chromium-ex2_en] | passed |
| test_each_working_example_shows_its_translation_and_evidence[chromium-ex2_yo] | passed |
| test_unknown_word_is_tagged_and_counted[chromium] | passed |
| test_round_trip_back_to_english[chromium] | passed |
| test_empty_input_sends_nothing[chromium] | passed |
| test_whitespace_only_says_nothing_to_translate[chromium] | passed |
| test_very_long_input_is_capped_at_500_characters[chromium] | passed |
| test_unicode_and_special_characters_reach_the_api_unchanged[chromium] | passed |
| test_rapid_repeat_submits_each_send_one_request[chromium] | passed |
| test_switching_tabs_many_times_lands_on_the_right_page[chromium] | passed |
| test_back_and_forward_keep_both_pages_working[chromium] | passed |
| test_reload_after_a_translation_starts_clean[chromium] | passed |
| test_results_page_loads_with_the_poster_and_no_console_errors[chromium] | passed |
| test_hero_tiles_show_the_values_from_the_json[chromium] | passed |
| test_poster_fits_one_screen_at_1280x800[chromium] | passed |
| test_details_are_collapsed_and_expand_on_click[chromium] | passed |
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
| test_empty_state_then_result[chromium] | passed |
| test_button_is_disabled_and_says_translating_while_busy[chromium] | passed |
| test_double_click_sends_one_request[chromium] | passed |
| test_still_working_hint_then_friendly_time_limit[chromium] | passed |
| test_errors_are_plain_language_with_details_tucked_away[chromium-llm_down] | passed |
| test_errors_are_plain_language_with_details_tucked_away[chromium-db_down] | passed |
| test_errors_are_plain_language_with_details_tucked_away[chromium-retrieval_down] | passed |
| test_errors_are_plain_language_with_details_tucked_away[chromium-server_error] | passed |
| test_errors_are_plain_language_with_details_tucked_away[chromium-llm_rejected] | passed |
| test_errors_are_plain_language_with_details_tucked_away[chromium-bad_gateway] | passed |
| test_network_failure_is_plain_language[chromium] | passed |
| test_unreadable_model_reply_is_plain_language[chromium] | passed |
| test_whole_dictionary_refused_says_why[chromium] | passed |
| test_translating_shows_before_the_language_check_answers[chromium] | passed |
| test_a_stuck_language_check_does_not_block_translating[chromium] | passed |
| test_screen_matches_baseline[chromium-results-1920-1080] | passed |
| test_screen_matches_baseline[chromium-results-1280-720] | passed |
| test_screen_matches_baseline[chromium-translate_empty-1920-1080] | passed |
| test_screen_matches_baseline[chromium-translate_empty-1280-720] | passed |
| test_screen_matches_baseline[chromium-translate_result-1920-1080] | passed |
| test_screen_matches_baseline[chromium-translate_result-1280-720] | passed |

## SOFT checks

| Test | Check | Match | Expected | Actual | Note |
|---|---|---|---|---|---|
| test_demo_path[chromium-1] | demo run 1: round trip | no | you all ran to the tree | you all ran towards the tree |  |
| test_02_example_buttons[chromium] | en_to_target: You all ran to the tree. | yes | tsi itkimbikhsa ughotte mbil | tsi itkimbikhsa ughotte mbil |  |
| test_02_example_buttons[chromium] | target_to_en: Tsi itkimbikhsa ughotte mbil. | no | you all ran to the tree | you all ran towards the tree |  |
| test_02_example_buttons[chromium] | en_to_target: I eat bread. | yes | kid chakhipkhe ngahki | kid chakhipkhe ngahki |  |
| test_02_example_buttons[chromium] | target_to_en: Kid chakhipkhe ngahki. | yes | i eat bread | i eat bread |  |
| test_03_round_trip[chromium] | round trip | no | you all ran to the tree | you all ran towards the tree | via: tsi itkimbikhsa ughotte mbil |
| test_04_unknown_word[chromium] | output marks pizza as [UNK:pizza] | yes | yes | yes | kid khipkhe [UNK:pizza] |
| test_07_gold_sentence_and_evidence[chromium] | gold: The old man and his dog walk to the river every morning. | no | chitn yolkh le nohisu ndi naliws khalcho mbil tsewch tsunw tsig | chitn yolkh le nohisu ndi liws khalcho mbil tsig tsewch tsunw |  |
| test_08_edge_inputs[chromium] | 2,000-character input | (observation) |  | the box kept 500 characters; the page showed: chitn yolkh gelisw khalcho mbil tsig tsewch tsunw nohisu ndi kinkh [UNK:riv] |  |
| test_10_repeatability[chromium] | repeatability x3 | yes | tsi itkimbikhsa ughotte mbil | tsi itkimbikhsa ughotte mbil |  |

## Demo video

- demo_backup.mp4: 3.2 MB
- demo_backup.webm: 11.9 MB

Screenshots: `<test>__<step>.png` in this folder (git-ignored).
