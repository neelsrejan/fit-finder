# Power BI data model

The report has two grains. Do not plot them on the same visual as if they were one fact.

## Held-out model scores

`fact_model_score` is a sample of test-split predictions from the trained size model.

| Column | Meaning |
|---|---|
| source | renttherunway or modcloth |
| category | cleaned category, joins to dim_category |
| fit_actual | the reviewer's label |
| fit_pred | the model's class |
| p_small, p_fit, p_large | calibrated probabilities |
| confidence | max probability |
| model | chosen model name |

There is no user id, no measurement, and no date. It is not a time series. The relationship to `dim_category` is many-to-one on `category`.

## Design mock arms

`fact_arm` is one row per warning group from the held-out replay. It is not live traffic.

| Column | Meaning |
|---|---|
| arm | A, B, or C. Joins to dim_arm |
| proxy_return_rate | proxy return rate (bad-fit reviews: small or large) |
| wilson_low, wilson_high | Wilson 95% interval |
| warning_rate | share of test rows warned |
| false_alarm_rate | share of test rows that fit and were warned |
| net_savings | dollars at the assumption knobs |
| design_mock | always true |
| label | the proxy return rate (bad-fit reviews: small or large) label |

## Dimensions

- `dim_category` on `category`
- `dim_arm` on `arm`
- `assumptions` is a parameter table. It does not need a relationship. Every row is labeled assumption/placeholder, not measured.

## Relationships to create

- fact_arm[arm] to dim_arm[arm], many to one, single direction
- fact_model_score[category] to dim_category[category]

Do not relate fact_model_score to fact_arm. One is a held-out review score. The other is a design-mock summary.

## What each visual is allowed to say

- Fit class predicted versus actual: fact_model_score only. Title it as held-out fit feedback.
- Proxy return rate (bad-fit reviews: small or large) by arm: fact_arm only. Title it "Design mock, not live traffic".
- Dollars: fact_arm[net_savings], and the subtitle names the assumption knobs.
