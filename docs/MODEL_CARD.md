# Model card

The model predicts the fit feedback a reviewer left: small, fit, or large.
It does not predict a return. A bad-fit review (small or large) is only a
proxy return rate (bad-fit reviews: small or large).

Chosen model: **logistic**.
Selection rule: lowest validation log loss after calibration.

Split counts (reviews):

- Train: 197419
- Validation (calibration): 38835
- Test: 39080

Test metrics. Log loss uses the natural log and the three-class probability vector.

| Model | Log loss | Accuracy | Macro F1 | ECE |
|---|---:|---:|---:|---:|
| majority | 0.7904 | 0.7180 | 0.2786 | 0.0052 |
| logistic | 0.6923 | 0.7286 | 0.3822 | 0.0147 |
| lightgbm | 0.6981 | 0.7201 | 0.3094 | 0.0115 |

Each confusion matrix totals 39080 test rows.
The majority baseline's small recall is 0 and its large recall is 0, because it predicts the common class.

Permutation importance (increase in log loss) for logistic puts item_p_large first, at 0.0654.

Per-category accuracy for the chosen model, largest test categories first.

| Category | n | Accuracy |
|---|---:|---:|
| dress | 13065 | 0.7405 |
| gown | 5555 | 0.7937 |
| bottoms | 3909 | 0.6938 |
| tops | 2857 | 0.6899 |
| sheath | 2766 | 0.7567 |
| new | 2048 | 0.6582 |
| outerwear | 1622 | 0.6313 |
| dresses | 1550 | 0.7342 |
| jumpsuit | 795 | 0.7333 |
| top | 772 | 0.7228 |
| shift | 708 | 0.7302 |
| maxi | 532 | 0.7914 |
| romper | 439 | 0.7494 |
| jacket | 395 | 0.7468 |
| sale | 377 | 0.6180 |

Calibration is Platt scaling on the validation split (`CalibratedClassifierCV` with a frozen estimator).
The majority baseline is not calibrated further. Its probabilities are the training class mix.

Features are measurements, the ordered size, category, and history rates computed from training rows only.
The training-time item median fit size leaves the current row out, the same way the user and item rates do.
Review text, reviewer name, length, and quality are not inputs.
