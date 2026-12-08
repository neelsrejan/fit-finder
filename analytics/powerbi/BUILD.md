# Build the Power BI report

The .pbix is built on Neel's Windows laptop. This repo does not contain one. Streamlit and Dash are not substitutes. The dashboard tool for this project is Power BI.

A free Power BI license cannot create a Publish to web embed code, and it cannot share the report with another person (Microsoft Learn, "Features available to free users"). Publish to web also does not support reports that contain report-level DAX measures, which is how `measures.dax` is written. Power BI Pro is a paid license. This project does not buy it. There is no durable $0 public interactive report. The public artifact is the CSV extracts, also copied to GitHub Pages under `/extracts/`. `analytics/powerbi/public.html` says the same thing for someone who does not open the repo.

## 1. Open the extracts

1. Install Power BI Desktop if it is not already installed.
2. Get Data → Text/CSV, and load every file in `analytics/extracts/`:
   - `fact_arm.csv`
   - `fact_model_score.csv`
   - `dim_category.csv`
   - `dim_arm.csv`
   - `assumptions.csv`
3. Set `design_mock` on `fact_arm` to True/False.

`summary.json` is for people reading the repo. Power BI does not need it.

## 2. Model view

Create the relationships in `DATA_MODEL.md`. Check that the filter direction is single, from the dimension to the fact.

Confirm `fact_model_score` is not joined to `fact_arm`. One is a review score. The other is a design-mock arm.

## 3. Measures

Open `measures.dax` and create each measure. A home for them is a measure table. Fit Accuracy and Mean Confidence use `fact_model_score`. Proxy Return Rate uses `fact_arm`.

## 4. Pages

Two pages. Put "Design mock, not live traffic" on the page that uses `fact_arm`.

1. **Held-out fit.** Clustered column of `fit_actual` with a legend of `fit_pred`, plus the Fit Accuracy and Mean Confidence cards. This page uses `fact_model_score` only.
2. **Design mock.** Proxy Return Rate with `dim_arm` on the axis. A card for Design Mock Savings. The subtitle says the knobs in `assumptions` are assumption/placeholder, not measured.

## 5. Your own view, not a public link

1. Sign in to Power BI with a free Microsoft account.
2. Publish the file to My workspace and look at it there.
3. Do not buy Pro to force a share. A free license cannot create the public embed, and these measures are report-level DAX, which Publish to web does not support.

The deliverable other people can open is this folder plus the CSV extracts.
