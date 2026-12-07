# ShopPulse ML Service — Hybrid Product Recommendation Engine

A Python **FastAPI** microservice that trains and serves product recommendations for the ShopPulse storefront. It blends **content-based filtering** and **collaborative filtering**, then applies **diversity re-ranking** so customers see genuinely different alternatives instead of near-duplicate variants.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.5-F7931E?logo=scikitlearn&logoColor=white)

---

## Table of Contents

- [How It Works](#how-it-works)
- [Current Model Metrics](#current-model-metrics)
- [Project Structure](#project-structure)
- [Setup](#setup)
- [Configuration](#configuration)
- [Training](#training)
- [Running the API](#running-the-api)
- [API Reference](#api-reference)
- [Laravel Integration](#laravel-integration)
- [Troubleshooting](#troubleshooting)

---

## How It Works

```mermaid
flowchart LR
    DB[("MySQL<br/>Products · Specs · Tags · Orders")] --> TRAIN["train_recommender.py"]
    TRAIN --> A["Content Model<br/>TF-IDF + Cosine Similarity"]
    TRAIN --> B["Collaborative Model<br/>Item-Item Co-Purchase Similarity"]
    A --> BLEND["Hybrid Blend<br/>0.55 Content + 0.45 Co-Purchase"]
    B --> BLEND
    BLEND --> DIV["Diversity Re-Ranking<br/>Max 1 item per product family"]
    DIV --> ART[("artifacts/recommender.joblib")]
    ART --> API["FastAPI :8001"]
    API --> LARAVEL["Laravel RecommendationService"]
```

| Stage | Technique | Purpose |
|---|---|---|
| **Content similarity** | TF-IDF (unigrams + bigrams, 6,000 features) over name, brand, category, department, specs, tags, price tier, and descriptions; cosine similarity | Recommends similar products — works for brand-new items with no sales (cold start) |
| **Collaborative similarity** | Sparse product × order matrix; item-item cosine similarity | Captures "frequently bought together" relationships across categories |
| **Hybrid blend** | Weighted sum (`CONTENT_WEIGHT`, `COPURCHASE_WEIGHT`) | Combines both signals |
| **Diversity re-ranking** | Product-family normalisation (strips storage, size, and edition tokens); one slot per family | Prevents near-duplicate variants (e.g. four storage sizes of one phone) from dominating |
| **Data hygiene** | Excludes cancelled, refunded, and `FLAGGED_HIGH_RISK` orders | Keeps fraudulent or reversed purchases out of the training signal |

Recommendations are **precomputed** at training time, so inference is an in-memory lookup.

---

## Current Model Metrics

| Metric | Value |
|---|---|
| Catalog products | 552 |
| Multi-item orders used | 1,680 |
| Order lines used | 5,038 |
| TF-IDF vocabulary | 6,000 features |
| Co-purchase coverage | 99.1% of products |
| Diversity re-ranking | Enabled |

The latest values are written to `artifacts/recommender_metrics.json` after every training run.

---

## Project Structure

```text
ml-service/
├── config.py                 # Environment loading, MySQL connection, blend weights
├── train_recommender.py      # Training pipeline (content + collaborative + diversity)
├── main.py                   # FastAPI application
├── requirements.txt
├── .env.example
└── artifacts/
    ├── recommender.joblib        # Trained model (git-ignored)
    └── recommender_metrics.json  # Training metrics
```

---

## Setup

Requires **Python 3.12+** and access to the ShopPulse MySQL database.

```bash
cd ml-service
python -m venv .venv

# Windows
.venv\Scripts\pip install -r requirements.txt

# macOS / Linux
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Configuration

Copy `.env.example` to `.env` and adjust as needed. If a variable is missing, the service automatically falls back to `../backend/.env`, so database credentials don't need to be duplicated.

| Variable | Default | Description |
|---|---|---|
| `DB_HOST` | `127.0.0.1` | MySQL host |
| `DB_PORT` | `3306` | MySQL port |
| `DB_DATABASE` | `pwa-ecommrce` | Database name |
| `DB_USERNAME` | `root` | Database user |
| `DB_PASSWORD` | *(empty)* | Database password |
| `CONTENT_WEIGHT` | `0.55` | Weight of the content-based score |
| `COPURCHASE_WEIGHT` | `0.45` | Weight of the co-purchase score |

> [!TIP]
> Keep `CONTENT_WEIGHT + COPURCHASE_WEIGHT = 1.0` so hybrid scores stay comparable between training runs.

---

## Training

```bash
# Windows
.venv\Scripts\python train_recommender.py

# macOS / Linux
python train_recommender.py
```

The script loads data from MySQL, trains both models, blends and re-ranks results, saves the artifact, and prints a sample of recommendations for several departments.

Retrain whenever products are added or meaningful new order data accumulates — or call `POST /retrain` on the running service.

---

## Running the API

```bash
# Windows
.venv\Scripts\uvicorn main:app --host 127.0.0.1 --port 8001 --reload

# macOS / Linux
uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

Interactive API docs: **http://127.0.0.1:8001/docs**

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service status, model load state, training timestamp, coverage |
| `GET` | `/metrics` | Full training metrics |
| `GET` | `/recommend/{product_id}?limit=6` | Ranked recommendations (`limit` 1–12) |
| `POST` | `/retrain` | Retrain from MySQL and hot-swap the in-memory model without a restart |

### Example

```bash
curl "http://127.0.0.1:8001/recommend/1?limit=3"
```

```json
{
  "source_product_id": 1,
  "source_product": { "id": 1, "name": "Apple iPhone 15 128GB Unlocked", "category": "Smartphones", "price": 799.0 },
  "model_version": "hybrid-v1-diverse",
  "weights": { "content": 0.55, "copurchase": 0.45 },
  "recommendations": [
    {
      "product_id": 6,
      "name": "Samsung Galaxy S24+ 128GB Unlocked",
      "hybrid_score": 0.2566,
      "content_score": 0.3372,
      "copurchase_score": 0.1581,
      "match_pct": 26,
      "reason": "Frequently bought together & similar specs"
    }
  ]
}
```

| Status | Meaning |
|---|---|
| `200` | Success |
| `404` | Product not in the trained catalog (e.g. added after the last training run) |
| `503` | Model artifact not loaded — train first |

---

## Laravel Integration

The backend consumes this service through `App\Services\ML\RecommendationService` on `GET /api/related-product/{id}`:

- **Timeout** — requests are capped at `ML_SERVICE_TIMEOUT` (default 1.5 s).
- **Caching** — successful responses are cached for `ML_RECOMMENDATION_CACHE_TTL` seconds; failures are never cached.
- **Fallback** — if the service is offline, slow, or returns `404`, Laravel serves same-category products instead, so the storefront never breaks.
- **Metadata** — each recommended product includes a `recommendation` object with scores, `match_pct`, and `reason`.

See [backend/README.md](../backend/README.md#ml-recommendations) for backend configuration.

---

## Troubleshooting

| Issue | Resolution |
|---|---|
| `/health` reports `model_missing` | Run `train_recommender.py` or `POST /retrain`. |
| Cannot connect to MySQL | Ensure MySQL is running and credentials in `.env` (or `backend/.env`) are correct. |
| `404` for a product | The product was created after the last training run — retrain. |
| Laravel shows old results after retraining | Laravel's cache is still valid — wait for the TTL to expire or clear the cache. |

For a step-by-step learning walkthrough, testing runbook, and interview notes, see the [ML Recommendation Engine Guide](../docs/ML_RECOMMENDATION_ENGINE_GUIDE.md).
