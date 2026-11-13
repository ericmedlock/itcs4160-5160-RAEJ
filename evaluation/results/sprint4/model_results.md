# Sprint 4 Word-Language Classifier Results (yopowi)

Predicts whether a single word is Yopowi or English from its letters
(character 2- and 3-grams of `^word$`, multinomial logistic regression).

## Dataset & Metrics
- **Train rows:** 5240
- **Test rows:** 1225
- **Accuracy:** 0.9780
- **Weighted F1:** 0.9780
- **Majority-class baseline:** 0.5478

## Confusion Matrix
| True | Predicted | Count |
| :--- | :--- | ---: |
| english | english | 652 |
| english | yopowi | 19 |
| yopowi | english | 8 |
| yopowi | yopowi | 546 |

## Sample Predictions (10 Test Words)
| Word | True | Predicted | Probabilities |
| :--- | :--- | :--- | :--- |
| ab | yopowi | yopowi | `{'english': 0.4884, 'yopowi': 0.5116}` |
| ability | english | english | `{'english': 0.9271, 'yopowi': 0.0729}` |
| about | english | english | `{'english': 0.9734, 'yopowi': 0.0266}` |
| abrupt | english | english | `{'english': 0.9738, 'yopowi': 0.0262}` |
| abundant | english | english | `{'english': 0.9333, 'yopowi': 0.0667}` |
| access | english | english | `{'english': 0.9858, 'yopowi': 0.0142}` |
| accomplish | english | english | `{'english': 0.998, 'yopowi': 0.002}` |
| ache | english | yopowi | `{'english': 0.3181, 'yopowi': 0.6819}` |
| achowpu | yopowi | yopowi | `{'english': 0.0509, 'yopowi': 0.9491}` |
| achtik | yopowi | yopowi | `{'english': 0.0626, 'yopowi': 0.9374}` |

## Misclassified Test Words (up to 10)
| Word | True | Predicted |
| :--- | :--- | :--- |
| ache | english | yopowi |
| angel | english | yopowi |
| chapter | english | yopowi |
| chidest | yopowi | english |
| gang | english | yopowi |
| gend | yopowi | english |
| gitest | yopowi | english |
| halt | english | yopowi |
| hane | yopowi | english |
| host | english | yopowi |

## Project Relevance
1. **Input-language detection:** tells whether input is Yopowi or English, which could choose the translation direction.
2. **Output check:** flags English words left untranslated in the LLM's Yopowi output.

## Limitations
1. **Single words only:** no sentence context is used.
2. **Shared spellings dropped:** words spelled the same in both languages (e.g. hand, will, chest) were removed from the data, so the model never learns them.
3. **Typical errors:** English words that look Yopowi are the most common mistakes.
