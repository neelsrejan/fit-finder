# fit-finder

A one-page readout for a retailer question: should we use shopper fit ratings to cut returns? The page scores public fit reviews (small, fit, or large) with a majority baseline, a calibrated logistic regression, and a calibrated LightGBM. A bad-fit review is a proxy return rate (bad-fit reviews: small or large), not a counted return. A FastAPI service scores one row. A Power BI build guide sits on the held-out scores and the design mock. Hosting is in `docs/HOSTING.md`.

## Scope change (Dec 2026)

The page is one Streamlit screen, in this order: the question, data quality, a data explorer, the three models, confusion matrices, permutation importance, editable assumptions, an A/B/C design mock, a recommendation, and an agent grounded in those numbers. There is no shopper persona and no size call. The purchase ranker and the purchase-history adapter live in `archive/` and are not imported by the app or the tests. Group A sends no warning. Group B warns from the logistic model and group C from LightGBM when P(small)+P(large) is at least the threshold. The banner on that section is "Design mock, not live traffic".

This is a public portfolio project for product, program, and analytics roles. It has not been used by shoppers, and it has not run on a retail site.

## What is real, and what is simulated

Real, from the public UCSD Rent the Runway and ModCloth fit reviews, scored on a held-out split:

- Fit-class log loss, accuracy, macro F1, calibration error, confusion matrices, and permutation importance.
- Missing shares by retailer, and the Rent the Runway rating gap between fit and bad-fit reviews.
- The held-out bad-fit share that group A uses as its proxy return rate (bad-fit reviews: small or large).

Design mock, not live traffic:

- Groups B and C, which warn from calibrated probabilities on the same held-out rows.
- Dollar savings, which use the assumption knobs on the page.

The model does not predict returns. Those datasets do not have a return flag. "Fit" is the reviewer's word.

Numbers in `docs/MODEL_CARD.md`, `docs/EVAL_REPORT.md`, and `docs/RESUME_BULLETS.md` are written by `scripts/build_metrics.py` from `docs/metrics/*.json`.

## Architecture

```mermaid
flowchart LR
  raw[Public UCSD JSON lines] --> clean[Clean to one review table]
  clean --> features[Train-only history features]
  features --> models[Majority, logistic, LightGBM]
  models --> choice[Pick lowest validation log loss]
  choice --> api[FastAPI on Render free]
  catalog[Item catalog aggregate] --> api
  clean --> neon[Neon free Postgres]
  api --> page[GitHub Pages fixture]
  choice --> guide[Streamlit readout]
  api --> ext[Chrome extension on the fixture]
  replay[Held-out warning replay] --> extracts[Power BI extracts on Pages]
  choice --> extracts
```

The extension reads the demo page only. It is not registered for retailer hosts. CI still trains on the synthetic fixture and does not download the lab files.

## Quickstart

```bash
python -m pip install -e ".[dev]"
python -m pytest
streamlit run streamlit_app.py
```

The app is one page. It opens on the question, then data quality, the data explorer, the three models, the confusion matrices, feature importance, the assumptions, the A/B/C design mock, the recommendation, and the agent. The agent answers from the numbers on the page. The page does not call a size.

`fit-finder-api` is still the service. It listens on `127.0.0.1:8000` when `PORT` is unset. The tour calls `FIT_FINDER_PUBLIC_API_URL` when that is set, otherwise the origin in `deploy/public.json` (`https://fit-finder-27yw.onrender.com`). `FIT_FINDER_GUIDE_BACKEND=public_artifact` stays on the committed files. `FIT_FINDER_GUIDE_BACKEND=synthetic` is the CI fixture, and the banner says so. The synthetic fixture is not the hosted table.

The free Render instance sleeps after 15 idle minutes. The tour says it is waking the free server, which takes about a minute. If the API does not answer, the tour uses the committed public-review artifact. It does not switch to the synthetic fixture on its own.

The page the extension reads is still the fixture. From `demo-store`:

```bash
python -m http.server 8080
```

Open `http://127.0.0.1:8080/`. On localhost that page calls the local API. The public fixture is `https://neelsrejan.github.io/fit-finder/demo/`. The hiring-manager tour is the Streamlit app. After Streamlit Community Cloud is connected from `main`, its URL is the one that deploy prints. The main file is `streamlit_app.py`. The tour runs with no secrets. Visitor notes need `FIT_FINDER_DATABASE_URL` in the Streamlit secrets editor, the same Neon project the API uses. Do not commit that URL. The Render service keeps its own copy.

Download the public reviews and, when `FIT_FINDER_DATABASE_URL` is set, load them into Neon:

```bash
fit-finder-pipeline
```

Raw files land in `data/raw/` and are gitignored. The committed fixture is `data/fixtures/reviews.csv`, which is synthetic and is what CI trains on. The pipeline refuses to publish that fixture as the hosted table.

Rebuild the held-out metrics from the cleaned parquet:

```bash
python scripts/build_metrics.py
```

## Learning site

Session pages, line-by-line walkthroughs, and architecture quizzes live in `academy/`. See `academy/README.md`. The Pages workflow deploys the site from `main`.

## What is blocked on Neel

The full checklist, with free-tier limits, is `docs/HOSTING.md`.

| Block | What he needs to do |
|---|---|
| Render API | Live at `https://fit-finder-27yw.onrender.com` on the free plan. `/health` is the health check. Do not add a credit card. |
| Neon database | Loaded. `GET /data/profile` reports 275,334 hosted rows from the public UCSD files. The connection string stays in `FIT_FINDER_DATABASE_URL` on Render, not in git. |
| GitHub Pages, if the workflow has not been enabled | Settings → Pages → Build and deployment → GitHub Actions. The workflow is `.github/workflows/pages.yml`. The URL will be `https://neelsrejan.github.io/fit-finder/`. |
| Power BI public report | Not available on the free license. Follow `analytics/powerbi/BUILD.md` for a private My workspace view. The public files are the CSV extracts. The Streamlit tour links to them. It is not a second dashboard. |
| Streamlit Community Cloud | Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub. Deploy this repo from `main`. Main file: `streamlit_app.py`. Paste `FIT_FINDER_DATABASE_URL` in the secrets editor for visitor notes. Do not commit it. |
| H&M purchase file | Not part of the public API. The license is non-commercial and academic research, with no redistribution. The comparison uses `SyntheticHMSource`. |

## Layout

- `src/fit_finder/data` cleans the two UCSD files into one table.
- `src/fit_finder/model` trains the baseline, logistic regression, and LightGBM.
- `src/fit_finder/recommend` ranks items by fit rate and size closeness.
- `src/fit_finder/api` is the FastAPI service.
- `src/fit_finder/store.py` loads the cleaned public table into Neon when `FIT_FINDER_DATABASE_URL` is set.
- `src/fit_finder/events` is the simulated experiment. Demo events go to Neon when the URL is set, and to a local file otherwise.
- `src/fit_finder/hm` is the purchase-history adapter. The public path is closed on the license. The Kaggle download stays behind the allow flag for a private run.
- `app/streamlit_app.py` is the guided tour. `streamlit_app.py` is the Community Cloud entry.
- `extension/` and `demo-store/` are the fixture the extension is allowed to read.
- `analytics/` is the Power BI star schema, DAX, and build guide.
- `docs/` holds the PRD, model card, eval report, and resume bullets.

## License

Code is MIT. Dataset terms are in `DATA_LICENSES.md`.
