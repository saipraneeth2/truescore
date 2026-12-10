# TrueScore

A product rating app that tells you which product is best in its category, with a
score you can check. Every TrueScore opens to show each sub-score, its weight, the
sources behind it, how many reviews were counted, and how many were thrown out as
fake. When the data is too thin, the app says **Insufficient data** and why. It never
estimates a number.

- **Backend**: FastAPI, SQLAlchemy 2, PostgreSQL, Pydantic 2, Python 3.11 (`backend/`)
- **Mobile**: Expo SDK 58, React Native, TypeScript (strict), React Navigation, Zustand, expo-camera (`mobile/`)
- **MVP data**: 60 fictional products (20 food, 20 electronics, 20 personal care) and
  1,500 synthetic reviews, about one in eight a planted fake. No live scraping.

All brands, products, labs and marketplaces in the seed data are invented. Barcodes use
the GS1 `20` prefix, reserved for in-store numbering, so none of them belongs to a real
product.

---

## Run it

### 1. Backend (Docker)

```bash
cd truescore
docker compose up -d --build
docker compose exec api python -m app.seed.seed_data
```

The API is now on <http://localhost:8000> (interactive docs at
<http://localhost:8000/docs>). The seed command drops and recreates the tables, loads
the synthetic dataset, and stores a score for every product. Run it again at any time
to reset; add `--keep` to upsert into the existing tables instead.

```bash
curl localhost:8000/health
curl localhost:8000/api/v1/products/barcode/2000000000039
```

### 1b. Backend without Docker

Needs Python 3.11+ and a PostgreSQL you can reach.

```bash
cd truescore/backend
python3.11 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://truescore:truescore@localhost:5432/truescore
.venv/bin/python -m app.seed.seed_data
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

`--host 0.0.0.0` lets a phone on the same Wi-Fi reach the API.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://truescore:truescore@localhost:5432/truescore` | Database |
| `TRUESCORE_WEIGHTS_PATH` | `app/scoring/weights.yaml` | Methodology file to score with |
| `TRUESCORE_CORS_ORIGINS` | `*` | Comma-separated allowed origins |

### 2. Mobile app

Needs Node 22.13+ (or 24+).

```bash
cd truescore/mobile
npm install
npx expo start
```

Open it in Expo Go or a development build on a phone (press `i` or `a` for a
simulator, `w` for the web build). The app finds the API by itself: on a device it
uses the machine Metro runs on, port 8000; on web, the page's host. To point it
somewhere else:

```bash
EXPO_PUBLIC_API_URL=http://192.168.1.20:8000 npx expo start
```

Scanning needs a real camera, so use a phone or type a barcode into the search box
(a typed barcode opens the product directly). Simulators have no camera.

### Demo barcodes

| Barcode | Product | What it shows |
| --- | --- | --- |
| `2000000000039` | Ancient Grain Granola | **Insufficient data: missing ingredients** (no number) |
| `2000000000299` | Voltix Sound Buds | 42 Fair: 20 templated and burst reviews removed; real user score 75 → 50 |
| `2000000000237` | Kestrin Phone X | 88 Good: a 10-review one-star bombing removed; real user score 61 → 82 |
| `2000000000275` | Echoline Air 2 | Insufficient data: 28 of 32 reviews were fake, too few authentic left |
| `2000000000343` | Quillon Note Air | Insufficient data: no independent benchmarks yet |
| `2000000000459` | Scalp Care Shampoo | Insufficient data: only 4 reviews |
| `2000000000091` | Kids Fruit Yogurt Tubes | 35 Poor: a polarized 5-star spike down-weighted |
| `2000000000015` | Oat Harvest Rolled Oats | 94 Good |

The seed command prints every barcode with its score.

---

## Tests

```bash
cd truescore/backend && .venv/bin/python -m pytest
cd truescore/mobile && npm test
```

Type checks:

```bash
cd truescore/backend && .venv/bin/python -m mypy app tests
cd truescore/mobile && npm run typecheck
```

Backend tests run on in-memory SQLite by default. To run the same suite against
PostgreSQL (it drops and recreates the tables in that database):

```bash
TRUESCORE_TEST_DATABASE_URL=postgresql+psycopg://truescore:truescore@localhost:5432/truescore_test .venv/bin/python -m pytest
```

### Where each acceptance criterion is checked

| # | Criterion | Test |
| --- | --- | --- |
| 1 | Compose + seed gives a running API; the app loads a product by barcode | `backend/tests/test_api.py::test_barcode_lookup_returns_a_scored_product`, `mobile/__tests__/ScanScreen.test.tsx` |
| 2 | Each planted fake pattern is flagged; a flagged cluster moves the score | `backend/tests/test_authenticity.py`, `backend/tests/test_seed.py::test_each_planted_pattern_is_flagged_by_its_signal` |
| 3 | Missing ingredients gives "Insufficient data" and the field names | `test_engine.py::test_missing_ingredients_returns_insufficient_data_not_a_number`, `test_api.py::test_missing_ingredients_returns_insufficient_data`, `ProductScreen.test.tsx` |
| 4 | Breakdown renders every sub-score, weight, source count and excluded count from the API | `mobile/__tests__/BreakdownScreen.test.tsx` (including a payload with invented labels) |
| 5 | Alternatives: same category, sorted descending, modal closes with state intact | `test_api.py::test_alternatives_are_same_category_better_and_sorted`, `ProductScreen.test.tsx`, `CompetitorModal.test.tsx` |
| 6 | Editing `weights.yaml` changes the score with no code edit | `test_engine.py::test_changing_a_weight_in_the_yaml_file_changes_the_score`, `test_api.py::test_editing_weights_yaml_changes_the_served_score` |
| 7 | All tests pass | the commands above |

---

## How a TrueScore is made

```
reviews ──► Review Authenticity Filter ──► Real User Score ─┐
                                                           ├─► category adapter ──► TrueScore, band, verdict
product data (label, spec sheet, labs, brand record) ──────┘
```

### Review Authenticity Filter (`backend/app/scoring/authenticity.py`)

Every review starts at weight 1.0. Each signal that fires multiplies it by that
signal's multiplier from `weights.yaml`:

| Signal | Fires when |
| --- | --- |
| Unverified purchase | the marketplace could not confirm a purchase |
| New account | the account was under 30 days old when it posted |
| No review history | the reviewer has no other reviews |
| Posting burst | the review sits in a 48-hour window holding at least 5 reviews and 4× the product's normal rate |
| Near-duplicate text | its character-shingle similarity to 2+ other reviews of the product is at least 0.7 |
| Rating spike | the product's ratings are polarized (85%+ are 1 or 5 stars, the smaller side 10%+), and this review is on the lower-trust side |
| Incentivized | a free or discounted product was disclosed, by flag or in the text |
| Single-brand reviewer | at least 80% of the reviewer's reviews are for this brand |

A review whose final weight is below **0.3** is excluded and counted in the excluded
tally the app shows. The rest count in proportion to their weight. The **Real User
Score** is the authenticity-weighted mean rating mapped to 0-100, with
`confidence = n_eff / (n_eff + 10)`, where `n_eff = (Σw)² / Σw²` is the effective
sample size. Under 5 effective reviews, the review-based sub-scores are missing, not
guessed.

In the seed data the filter flags every one of the 193 planted fakes with the signal
its pattern targets, excludes 137 of them outright, and excludes none of the 1,307
genuine reviews.

### Category adapters (`backend/app/scoring/adapters/`)

All three implement one interface, `score_product(product) -> AdapterResult` with
`sub_scores`, `weights`, `total`, `confidence`, `missing_fields`.

| Adapter | Sub-scores |
| --- | --- |
| Food | additive and preservative risk, processing level (NOVA), nutrient density, ingredient quality and origin, allergen clarity, serving-size honesty, real user score |
| Electronics | component tier, independent benchmarks, build material quality, repairability, thermal and failure reports (mined from weighted reviews), warranty and support, real user score |
| Generic (personal care and anything else) | real user score, durability, value for money (both mined from weighted reviews), brand service record |

Every sub-score with a weight above 0 is required. If any of them has no data, the
product's status is `insufficient_data`, `trueScore` is `null`, and the response names
the missing fields and the reasons.

### The methodology file (`backend/app/scoring/weights.yaml`)

Every weight, multiplier, threshold, band, phrase list and verdict rule lives here;
none is hardcoded in the scoring code. The API re-reads the file when it changes, so
an edit takes effect on the next request with no restart (with Docker the scoring
folder is mounted from the host for this reason). An invalid edit makes the API answer
503 with the validation error instead of scoring with stale weights.

Each stored score keeps the `methodology_version`, a hash of the parsed weights, and the
full breakdown it was served with, so an old score stays explainable after the weights
move (`GET /api/v1/products/{id}/score/history`). **Bump `methodology_version` whenever
you change a weight or the scoring code.**

### Scoring is pure

`app/scoring/` does no I/O: `compute_true_score(product, config)` takes plain
dataclasses and a parsed config and returns a result. `app/services/scoring.py`
builds those inputs from database rows and stores the results.

---

## API

| Endpoint | Returns |
| --- | --- |
| `GET /api/v1/products?q=&category=&limit=` | search by name, brand, type or barcode, each with its score |
| `GET /api/v1/products/barcode/{barcode}` | one product and its score |
| `GET /api/v1/products/{id}` | one product and its score |
| `GET /api/v1/products/{id}/score` | the full breakdown |
| `GET /api/v1/products/{id}/score/history` | every stored score for the product |
| `GET /api/v1/products/{id}/alternatives?limit=3` | better products in the same category, best first |
| `GET /api/v1/products/{id}/reviews?excludedOnly=true` | each review's authenticity weight and the signals that fired |
| `GET /api/v1/methodology` | the live weights file |
| `GET /health` | status, methodology version, product count |

Every score payload carries `sources`, `excludedReviewCount`, `confidence` and
`methodologyVersion`, along with `trueScore`, `band`, `bandLabel`, `verdict`,
`reviewCount`, `missingFields`, `insufficientReasons` and `lastUpdated`.

---

## Adding a real data source

`backend/app/ingestion/base.py` defines `ProductSource`: four methods that yield
brands, products, reviewers and reviews as plain records. `ingest(session, source)`
upserts them on natural keys (brand name, barcode, reviewer and review ids), so
re-running a source updates rows in place, and unchanged data writes nothing. The seed
data is one such source (`SyntheticSource` in `app/seed/seed_data.py`). A marketplace
feed or a lab-results import implements the same four methods; nothing downstream
changes.

---

## Layout

```
truescore/
├── docker-compose.yml
├── backend/
│   ├── Dockerfile, requirements.txt, requirements-dev.txt, pyproject.toml
│   ├── app/
│   │   ├── main.py, models.py, schemas.py, db.py, settings.py
│   │   ├── api/            products.py, scores.py, deps.py
│   │   ├── scoring/        authenticity.py, engine.py, config.py, types.py, text.py, weights.yaml
│   │   │   └── adapters/   food.py, electronics.py, generic.py, base.py, registry.py
│   │   ├── services/       scoring.py, alternatives.py, config_store.py
│   │   ├── ingestion/      base.py, loader.py
│   │   └── seed/           seed_data.py, catalog.py, review_text.py
│   └── tests/
└── mobile/
    ├── App.tsx, app.json
    ├── src/
    │   ├── screens/        ScanScreen, ProductScreen, BreakdownScreen, MethodologyScreen
    │   ├── components/     ScoreRing, SubScoreBar, CompetitorModal, BandBadge, ProductRow, ...
    │   ├── api/            client.ts, types.ts, config.ts
    │   ├── store/          productStore.ts, searchStore.ts, methodologyStore.ts
    │   ├── navigation/, theme/, utils/
    └── __tests__/          Jest + React Native Testing Library, fixtures captured from the API
```

## Accessibility

- The band colour is never shown alone: the ring, badges and list rows always carry the
  band's text label ("Poor", "Fair", "Good") or "Insufficient data".
- Every text colour meets 4.5:1 contrast on every background it is drawn on;
  `mobile/__tests__/colors.test.ts` enforces it.
- The score ring has one spoken label ("TrueScore 72 out of 100, Good"), and every
  sub-score, alternative and button has a screen-reader label.

## Troubleshooting

- **The app says it can't reach the server.** Start the API with `--host 0.0.0.0`,
  allow incoming connections if macOS asks, and make sure the phone is on the same
  network. Or set `EXPO_PUBLIC_API_URL`.
- **`npm install` fails with `--allow-scripts is not allowed in project-scoped
  installs`.** A user-level `allow-scripts` setting in `~/.npmrc` causes this on npm
  11.17+. Run the install with that file ignored:
  `NPM_CONFIG_USERCONFIG=/dev/null npm install`.
