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
- **Real food**: scan a packaged food the database doesn't have and the API looks it up
  on [Open Food Facts](https://world.openfoodfacts.org), stores it, and scores it with a
  clearly labelled **label-only** method. When that data has gaps, or nobody has the
  product, the app can photograph the label and Claude reads it (see
  [Real products](#real-products)).

All brands, products, labs and marketplaces in the seed data are invented. Barcodes use
the GS1 `20` prefix, reserved for in-store numbering, so none of them belongs to a real
product.

---

## Run it

Every command below starts from the repository root.

### 1. Backend (Docker)

```bash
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
cd backend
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
| `TRUESCORE_OPEN_FOOD_FACTS` | `on` | Look up unknown barcodes on Open Food Facts (`off` to disable) |
| `TRUESCORE_OPEN_FOOD_FACTS_URL` | `https://world.openfoodfacts.org` | Open Food Facts server |
| `TRUESCORE_OPEN_FOOD_FACTS_USER_AGENT` | `TrueScore/0.1 (open product-rating MVP)` | How the API identifies itself; Open Food Facts asks apps to name themselves, and you can add a contact address here |
| `TRUESCORE_OPEN_FOOD_FACTS_TIMEOUT` | `8` | Seconds to wait for Open Food Facts |
| `TRUESCORE_LABEL_READER` | `auto` | Read label photos with Claude: `on`, `off`, or `auto` (on when Anthropic credentials are present) |
| `TRUESCORE_LABEL_READER_MODEL` | `claude-opus-5-5` | Model that reads label photos |
| `TRUESCORE_LABEL_READER_EFFORT` | `low` | Effort for reading (`low` to `max`); reading printed text needs little |

**Upgrading from methodology `2026.12-1`:** products now record their data source in a
new column. Re-run the seed command once; it recreates the tables.

### 2. Mobile app

Needs Node 22.13+ (or 24+).

```bash
cd mobile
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

### Real products

Scan (or type) the barcode of a packaged food. If it isn't stored yet, the API fetches
it from Open Food Facts through its official API, stores it, and scores it. The next
scan is served from the database. Electronics and personal care have no open barcode
database with what their methods need, so a real non-food barcode answers "isn't in
TrueScore or Open Food Facts yet".

Open Food Facts has label data but no reviews, no ingredient quality flags, no check
that the allergen statement is complete, and no reference serving size. So its products
get the **Food (label only)** method: additive risk, processing level and nutrient
density only, with the app saying reviews are not part of the score. Its rules never
guess a value, and a gap can only lower a score, never raise it:

- An additive EFSA has not rated for overexposure (lecithins, citric acid, E471) counts
  as **low risk**. A sub-code with no rating of its own (E340iii) takes its group's
  rating (E340). The tier is `unrated_additive_risk` in `weights.yaml`.
- **Zeros the label implies:** when total fat is 0 g, saturated fat is 0 g; when total
  carbohydrate is 0 g, sugars and fibre are 0 g. The breakdown says when this applied.
- **Protein and fibre only add points**, so a blank one earns none. A blank sugar,
  saturated fat, sodium or energy still means Insufficient data, because treating it as
  0 would flatter the product.
- **Processing level from the ingredients:** when Open Food Facts has no NOVA group,
  TrueScore assigns one from the English ingredient list with the marker words and
  E-number ranges in `nova_from_ingredients` (`app/scoring/nova.py`), and names the
  markers that decided it.

- **Single fresh foods:** a product with no ingredient list that is recognisably one fresh
  food (potatoes, onions, apples and 17 more) is its own single ingredient: no additives,
  processing group 1. The match uses its Open Food Facts category or its name, never when
  the name has a word suggesting processing ("powder", "chips", "frozen", "salt", ...)
  or names two foods. If the package has no usable nutrition panel, the
  [USDA FoodData Central](https://fdc.nal.usda.gov/) reference values for that raw food
  are used instead, never mixed with the label's own values. The breakdown says so, and
  the sub-score's confidence is lower. The values (public domain) are in
  `backend/app/ingestion/reference/usda_fresh_produce.json`, generated from the FDC API by
  FDC ID.

Products stored by an older version of the Open Food Facts mapping are fetched again on
their next scan, so these rules reach products scanned before them.

What some real products got when this was written (Open Food Facts data changes, so
yours may differ):

| Barcode | Product | Result |
| --- | --- | --- |
| `0028400090858` | Lay's Classic Potato Chips | 59 Fair |
| `0038000138416` | Pringles Original | 44 Fair: E471 counted as low risk |
| `3017620422003` | Nutella | 40 Fair |
| `0016000275287` | Cheerios | 58 Fair: NOVA 3 assigned from the ingredients |
| `0049000028911` | Diet Coke | 29 Poor: blank sugar and saturated fat are 0 because carbohydrate and fat are 0 |
| `0856904000376` | Organic plain yogurt | 78 Good: NOVA 1 assigned from the ingredients |
| `0022000005120` | 5 Gum | Insufficient data: only calories recorded; take a label photo |
| `0028000648503` | Maggi ketchup | Insufficient data: no ingredient list; take a label photo |
| `0815222010559` | Onions (bag) | Scored: single fresh food, USDA reference nutrients |

#### Label photos

When a food has gaps, or no source has the barcode at all, the app offers **Fill in from
a label photo** (or **Photograph the label instead** after a failed scan). You take one
to three photos of the nutrition panel and the ingredient list; the API sends them to
Claude (`claude-opus-5-5`, structured output, low effort), which reports only what is
printed. Everything after that is TrueScore's own code: per-serving values become per
100 g, the rules above apply, additive E-numbers get their EFSA ratings from Open Food
Facts, and the photo's fields are laid over the stored product. A product created from
photos alone is scored with the same label-only method. The photos are not stored. A
reading costs roughly 3 US cents.

The reader needs Anthropic credentials on the machine running the API. On a Mac:

```bash
brew install anthropics/tap/ant
```

```bash
ant auth login
```

The second command opens platform.claude.com in your browser to sign in (or create a
Console account) and saves the sign-in under `~/.config/anthropic/`; usage is billed to
that Console organization. Restart the API afterwards. Without credentials the API
reports `labelReader: false` at `GET /api/v1/features` and the app hides the photo
option. On a server, set `ANTHROPIC_API_KEY` instead.

Better options only compares products scored by the same method, so a label-only score
is never ranked against a full Food score.

Open Food Facts data is © Open Food Facts contributors, under the
[Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). The app names
the source on every product from it and links to its page there.

---

## Tests

```bash
(cd backend && .venv/bin/python -m pytest)
(cd mobile && npm test)
```

Type checks:

```bash
(cd backend && .venv/bin/python -m mypy app tests)
(cd mobile && npm run typecheck)
```

Backend tests never touch the network: the Open Food Facts tests use real API responses
saved in `backend/tests/fixtures/open_food_facts/` (ODbL), and the label reader runs
against a fake Claude client. Backend tests run on
in-memory SQLite by default. To run the same suite against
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

All four implement one interface, `score_product(product) -> AdapterResult` with
`sub_scores`, `weights`, `total`, `confidence`, `missing_fields`. `weights.yaml` picks
one per product: `source_adapters` by data source first, then `category_adapters` by
category, then the generic fallback.

| Adapter | Sub-scores |
| --- | --- |
| Food | additive and preservative risk, processing level (NOVA), nutrient density, ingredient quality and origin, allergen clarity, serving-size honesty, real user score |
| Food (label only), for Open Food Facts products | additive and preservative risk, processing level (NOVA), nutrient density; no reviews |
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
| `GET /api/v1/products/barcode/{barcode}` | one product and its score; a barcode not stored yet is looked up on Open Food Facts (404 if it has none either, 502 if it can't be reached) |
| `POST /api/v1/products/barcode/{barcode}/label` | body `{"images": [{"mediaType": "image/jpeg", "data": "<base64>"}]}` (1 to 3): reads the label photos and returns the product rescored (422 with a reason when a photo can't be used, 503 when the reader isn't set up) |
| `GET /api/v1/features` | whether Open Food Facts lookup and the label reader are on |
| `GET /api/v1/products/{id}` | one product and its score |
| `GET /api/v1/products/{id}/score` | the full breakdown |
| `GET /api/v1/products/{id}/score/history` | every stored score for the product |
| `GET /api/v1/products/{id}/alternatives?limit=3` | better products in the same category scored by the same method, best first |
| `GET /api/v1/products/{id}/reviews?excludedOnly=true` | each review's authenticity weight and the signals that fired |
| `GET /api/v1/methodology` | the live weights file |
| `GET /health` | status, methodology version, product count |

Every score payload carries `sources`, `excludedReviewCount`, `confidence` and
`methodologyVersion`, along with `trueScore`, `band`, `bandLabel`, `verdict`,
`reviewCount`, `missingFields`, `insufficientReasons` and `lastUpdated`, plus the method
that made it (`adapter`, `adapterLabel`, `usesReviews`). Products carry `dataSource`,
`dataSourceLabel` and `sourceUrl`.

---

## Adding a real data source

`backend/app/ingestion/base.py` defines `ProductSource`: four methods that yield
brands, products, reviewers and reviews as plain records. `ingest(session, source)`
upserts them on natural keys (brand name, barcode, reviewer and review ids), so
re-running a source updates rows in place, and unchanged data writes nothing. The seed
data is one such source (`SyntheticSource` in `app/seed/seed_data.py`). A marketplace
feed or a lab-results import implements the same four methods; nothing downstream
changes.

A source that is asked one barcode at a time implements `ProductLookup.find(barcode)`
instead, returning a one-product `ProductSource` (or `None`). Open Food Facts works this
way (`app/ingestion/open_food_facts.py`): `map_product()` turns its record into
TrueScore's attributes and is unit-tested against saved responses, and the client is
the only code that touches the network. To score a new source's products with their
own method, name it under `source_adapters` in `weights.yaml`.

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
│   │   ├── scoring/        authenticity.py, engine.py, config.py, types.py, text.py, nova.py, weights.yaml
│   │   │   └── adapters/   food.py, electronics.py, generic.py, base.py, registry.py
│   │   ├── services/       scoring.py, alternatives.py, lookup.py, label_photo.py, config_store.py
│   │   ├── ingestion/      base.py, loader.py, open_food_facts.py, label_photo.py, nutrition.py, whole_foods.py, sources.py
│   │   │   └── reference/  usda_fresh_produce.json (USDA reference values for 20 raw foods)
│   │   └── seed/           seed_data.py, catalog.py, review_text.py
│   └── tests/          fixtures/open_food_facts/ holds saved API responses
└── mobile/
    ├── App.tsx, app.json
    ├── src/
    │   ├── screens/        ScanScreen, ProductScreen, BreakdownScreen, MethodologyScreen, LabelCaptureScreen
    │   ├── components/     ScoreRing, SubScoreBar, CompetitorModal, BandBadge, ProductRow, ...
    │   ├── api/            client.ts, types.ts, config.ts
    │   ├── store/          productStore.ts, searchStore.ts, methodologyStore.ts, featuresStore.ts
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
- **The API fails with `column products.data_source does not exist`.** The database
  predates real-product lookup. Re-run the seed command (it recreates the tables).
- **A real barcode says "Couldn't reach Open Food Facts".** The API needs internet
  access for products it hasn't stored yet; stored ones keep working offline.
- **The app shows no label-photo option.** The API found no Anthropic credentials when it
  started (`GET /api/v1/features` says `labelReader: false`). Sign in with
  `ant auth login` or set `ANTHROPIC_API_KEY`, then restart the API.
- **`npm install` fails with `--allow-scripts is not allowed in project-scoped
  installs`.** A user-level `allow-scripts` setting in `~/.npmrc` causes this on npm
  11.17+. Run the install with that file ignored:
  `NPM_CONFIG_USERCONFIG=/dev/null npm install`.

## License

The code is under the [MIT License](LICENSE). Data that ships with it keeps its own
terms: the Open Food Facts records in `backend/tests/fixtures/open_food_facts/` are
© Open Food Facts contributors under the
[Open Database License](https://opendatacommons.org/licenses/odbl/1-0/), and the USDA
FoodData Central values in `backend/app/ingestion/reference/usda_fresh_produce.json` are in
the public domain.
