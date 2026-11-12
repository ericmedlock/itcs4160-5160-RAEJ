# Sprint 4 POS Classifier Results (yopowi)

## Dataset & Metrics
- **Train rows:** 2289
- **Test rows:** 513
- **Accuracy:** 0.4269
- **Weighted F1:** 0.4331
- **Majority-class baseline (nouns):** 0.5867

## Confusion Matrix
| True | Predicted | Count |
| :--- | :--- | ---: |
| adj | adj | 12 |
| adj | n | 34 |
| adj | v | 24 |
| n | adj | 46 |
| n | n | 166 |
| n | v | 89 |
| v | adj | 19 |
| v | n | 82 |
| v | v | 41 |

## Sample Predictions (10 Test Words)
| Spelling | True | Predicted | Probabilities |
| :--- | :--- | :--- | :--- |
| ach | v | adj | `{'n': 0.0, 'v': 0.0, 'adj': 1.0}` |
| adn | n | n | `{'n': 1.0, 'v': 0.0, 'adj': 0.0}` |
| agu | n | adj | `{'n': 0.0, 'v': 0.0005, 'adj': 0.9995}` |
| ahoumb | adj | v | `{'n': 0.4945, 'v': 0.5055, 'adj': 0.0}` |
| akhu | n | v | `{'n': 0.1476, 'v': 0.8524, 'adj': 0.0}` |
| alkh | n | v | `{'n': 0.332, 'v': 0.668, 'adj': 0.0}` |
| and | v | v | `{'n': 0.3006, 'v': 0.6994, 'adj': 0.0}` |
| ans | n | v | `{'n': 0.1771, 'v': 0.8229, 'adj': 0.0}` |
| atn | adj | n | `{'n': 1.0, 'v': 0.0, 'adj': 0.0}` |
| atna | n | n | `{'n': 1.0, 'v': 0.0, 'adj': 0.0}` |

## Limitations
1. **Class imbalance:** Nouns make up roughly 60% of the dictionary, biasing predictions toward the majority class.
2. **Uninflected training data:** The model trains on dictionary lemmas rather than inflected surface forms, so it cannot yet leverage Yopowi's verbal or nominal inflectional prefixes.
