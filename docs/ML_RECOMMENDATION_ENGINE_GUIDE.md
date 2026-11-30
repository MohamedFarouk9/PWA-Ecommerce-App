# Hybrid ML Product Recommendation Engine — Complete Learner & Architecture Guide

> **Project:** PWA E-Commerce Platform (Laravel + React + Python `scikit-learn` + FastAPI + Redis)  
> **Feature #1 of ML Roadmap:** Personalized Hybrid Product Recommendations  
> **Current Status:** **Stage 3 Complete** (Model trained on **552 real products** & **1,680 clean multi-item orders / 5,038 order lines**, **99.1%** co-purchase coverage, **Diversity Re-Ranking** live, **FastAPI `:8001`** live, and **Laravel `RecommendationService` + SQL fallback** wired)

---

## 1. The Big Picture — What Are We Building?

When a shopper opens a product page (for example, **Apple iPhone 15**), most beginner e-commerce stores just run:
```sql
SELECT * FROM products WHERE product_category_id = 1 LIMIT 6;
```
That is **not** smart — it ignores specs, brand, price range, and what real customers actually buy together (like **AirPods Pro** or a **MacBook**).

Instead, we built a **Hybrid Machine Learning Recommendation Engine** — the exact same architecture used by Amazon, Noon, and Shopify:

```mermaid
flowchart LR
    DB[("MySQL Database\n552 Products + Specs + Tags\n1,680 Clean Orders")] --> TRAIN["Python Trainer\ntrain_recommender.py"]
    TRAIN --> ART[("Model Artifact\nrecommender.joblib\n+ metrics.json")]
    ART --> API["FastAPI ML Service\n127.0.0.1:8001"]
    API --> LARAVEL["Laravel API\nRecommendationService\n+ Redis Cache + SQL Fallback"]
    LARAVEL --> REACT["React Storefront\nEnhancedSuggestedProduct.jsx\n(Match % + Reason Badge)"]
    LARAVEL --> ADMIN["Admin ML Inspector\nChart.js Score Breakdown\n(Content vs Co-Purchase)"]
```

### Why Separate Python (`ml-service/`) From Laravel (`backend/`)?
- **PHP/Laravel** is amazing at web APIs, auth, payments, and database transactions — not matrix math.
- **Python (`scikit-learn`, `numpy`, `scipy`)** runs linear algebra in C/C++ under the hood — computing similarity across 552 × 552 products takes **under 1 second**.
- **Resilience (Production Rule):** If the Python ML service is ever down, Laravel **never crashes** — it falls back automatically to its SQL category query!

---

## 2. ML Concepts Explained in the Easiest Possible Way

No scary formulas. Just plain English + simple examples.

### Concept 1: Content-Based Filtering ("Compare the Product Labels")
Imagine you walk into a store holding an **Apple iPhone 15 128GB OLED Smartphone**.  
A salesperson reads the box (Brand, Category, Specs, Tags, Price) and brings you other boxes with similar words — like **Samsung Galaxy S24+ OLED Smartphone** or **Google Pixel 9**.

That is **Content-Based Filtering**: recommending items whose **attributes/text** look similar.

---

### Concept 2: TF-IDF ("Which Words Actually Matter?")
Computers cannot read English sentences — they only understand **numbers**.  
**TF-IDF** (*Term Frequency – Inverse Document Frequency*) converts every product's text into a list of numbers (a **vector**), giving **high scores to rare, meaningful words** and **low scores to boring common words**.

Look at 3 products in our store:

| Product | Words in Product Profile |
|---|---|
| Product A | `apple iphone oled 5g smartphone` |
| Product B | `samsung galaxy oled 5g smartphone` |
| Product C | `nike running shoes breathable` |

How TF-IDF thinks:
- Words like `"the"`, `"with"`, `"for"` → **Ignored** (`stop_words="english"`).
- Words like `"oled"` and `"5g"` appear only in smartphones → **HIGH weight!** (Very useful for matching!)
- Words like `"quality"` or `"standard"` appear in 400 products → **LOW weight!** (Not useful for distinguishing products.)
- With `ngram_range=(1, 2)`, TF-IDF also learns **2-word phrases** like `"noise cancelling"`, `"memory foam"`, and `"apple m3"`.

Result: Every product becomes a row of numbers (a vector of 6,000 word/phrase weights):
```text
iPhone 15    → [oled: 0.42, 5g: 0.38, apple: 0.55, shoes: 0.00, running: 0.00, ...]
Galaxy S24+  → [oled: 0.41, 5g: 0.37, apple: 0.00, shoes: 0.00, running: 0.00, ...]
Nike Pegasus → [oled: 0.00, 5g: 0.00, apple: 0.00, shoes: 0.51, running: 0.49, ...]
```

---

### Concept 3: Cosine Similarity ("How Close Are Two Arrows?")
Once every product is a vector (think of it as an arrow pointing in space), how do we measure how similar two products are?

**Cosine Similarity** measures the **angle** between two arrows:
- **Angle = 0° (pointing the exact same way)** → Score = **1.00** (100% identical)
- **Angle = 45° (partially overlapping words)** → Score = **0.70** (very similar)
- **Angle = 90° (zero words in common)** → Score = **0.00** (completely unrelated)

```text
iPhone 15  vs  Galaxy S24+   →  Cosine Similarity = 0.34  (Same category, OLED, 5G)
iPhone 15  vs  Nike Pegasus  →  Cosine Similarity = 0.00  (Nothing in common)
```

---

### Concept 4: Collaborative Filtering ("What Do Real Shoppers Buy Together?")
Content-Based Filtering has one blind spot:
- An **iPhone 15** and **AirPods Pro** have *different* categories (`Smartphones` vs `Audio`) and different specs (`Camera 48MP` vs `Active Noise Cancelling`).
- Pure TF-IDF thinks they are only weakly related!

**Collaborative Filtering** fixes this by looking at **real order baskets** (`order_items`):

```text
Order #101: [ iPhone 15,  AirPods Pro,  MacBook Pro ]
Order #102: [ iPhone 15,  AirPods Pro ]
Order #103: [ Nike Shoes, Garmin Watch, UA T-Shirt ]
```

We turn all `1,680` clean multi-item orders into a giant binary table (`1` = bought in that order, `0` = not bought):

| Product | Order #101 | Order #102 | Order #103 | ... |
|---|:---:|:---:|:---:|:---:|
| **iPhone 15** | `1` | `1` | `0` | ... |
| **AirPods Pro** | `1` | `1` | `0` | ... |
| **Nike Shoes** | `0` | `0` | `1` | ... |

Then we run **Cosine Similarity** across the rows!
- **Why Cosine Similarity instead of raw co-purchase count?**  
  If a cheap \$5 item is bought in 500 orders, raw count would recommend that \$5 item on *every* product page! Cosine Similarity divides by each item's popularity, so it finds **true pair affinity** instead of just popular items.

---

### Concept 5: Hybrid Blending ("Best of Both Worlds")
Each model alone has a weakness:
- **Only Content-Based:** Misses cross-category pairings (*Tent → Cooler*, *Laptop → Ergonomic Chair*).
- **Only Collaborative Filtering:** Fails on brand-new products with **0 orders** (the famous **Cold-Start Problem**!).

**Hybrid Blending** combines both scores into one final score:
$$\text{Hybrid Score} = (0.55 \times \text{Content Score}) + (0.45 \times \text{Co-Purchase Score})$$

- Brand-new product with 0 orders? `Content Score` still gives accurate recommendations immediately!
- Popular product with lots of orders? `Co-Purchase Score` boosts real accessories & cross-category pairings!

---

### Concept 6: Data Hygiene ("Garbage In, Garbage Out")
In our SQL query inside `train_recommender.py`, we intentionally **exclude**:
- `status = 'cancelled'`
- `payment_status = 'refunded'`
- `notes LIKE 'FLAGGED_HIGH_RISK%'`

**Why?** Fraudsters buy weird bursts of expensive electronics to resell. If you train your recommender on fraud orders, normal shoppers get weird recommendations. Filtering dirty data before training is a hallmark of senior ML engineering.

---

### Concept 7: Diversity Re-Ranking ("Don't Show 4 Copies of the Same Phone!")
In our very first training run, look at what happened for **Apple iPhone 15 128GB**:
```text
#1 Apple iPhone 15 256GB Unlocked        (Content=0.819)  ← same phone!
#2 Apple iPhone 15 1TB Creator Bundle    (Content=0.757)  ← same phone!
#3 Apple iPhone 15 512GB Pro Edition     (Content=0.757)  ← same phone!
#4 Apple iPhone 15 Global Dual-SIM       (Content=0.741)  ← same phone!
#5 Samsung Galaxy S24+ 128GB Unlocked    (Content=0.337, CoBuy=0.158)
```
This is called **Near-Duplicate Dominance** — TF-IDF loves recommending 4 storage variants of the exact same product!

**The Senior Fix (Diversity Re-Ranking — Live in `train_recommender.py`):**  
When picking the Top-12 recommendations, `extract_product_family()` normalizes each product name into a family key (stripping storage/size/edition words like `128GB`, `1TB`, `Creator Bundle`, `Unlocked`, `Edition`) and caps each family to **max 1 slot** (while excluding the source product's own sibling editions).

**Verified Live Result on `Apple iPhone 15 128GB Unlocked` (After Diversity Re-Ranking):**
```text
#1 [6]   Samsung Galaxy S24+ 128GB Unlocked      | Hybrid=0.257 (Content=0.337, CoBuy=0.158) | Frequently bought together & similar specs
#2 [11]  Google Pixel 9 128GB Unlocked           | Hybrid=0.248 (Content=0.321, CoBuy=0.158) | Frequently bought together & similar specs
#3 [21]  Xiaomi 14 Ultra Leica 128GB Unlocked    | Hybrid=0.214 (Content=0.288, CoBuy=0.125) | Frequently bought together & similar specs
#4 [17]  OnePlus 12R 5G 256GB Unlocked           | Hybrid=0.185 (Content=0.193, CoBuy=0.177) | Frequently bought together
#5 [501] MacBook Pro 16" M3 Max - Space Black    | Hybrid=0.108 (Content=0.196, CoBuy=0.000) | Similar product match
```

---

## 3. How Our Code Works (Line-by-Line Walkthrough)

### File 1: `ml-service/config.py`
- Automatically loads `ml-service/.env`, and if missing, falls back to `../backend/.env` so it reuses Laravel's MySQL credentials (`DB_HOST`, `DB_DATABASE`, `DB_USERNAME`, `DB_PASSWORD`).
- Exposes `get_mysql_connection()`, `CONTENT_WEIGHT` (`0.55`), and `COPURCHASE_WEIGHT` (`0.45`).

### File 2: `ml-service/train_recommender.py`
Runs in **4 clear stages**:

```mermaid
flowchart TD
    S1["Step 1: load_data_from_mysql()\nFetch 552 published products + specs + tags\n+ 5,038 clean order_items"] --> S2["Step 2: compute_content_similarity()\nBuild weighted text doc per product\nRun TfidfVectorizer + cosine_similarity"]
    S1 --> S3["Step 3: compute_copurchase_similarity()\nBuild sparse (552 x 1680) binary matrix\nRun item-item cosine_similarity"]
    S2 --> S4["Step 4: Hybrid Blend & Save\n0.55 * Content + 0.45 * CoPurchase\nSave recommender.joblib + metrics.json"]
    S3 --> S4
```

1. **`load_data_from_mysql()`**:
   - Joins `products` + `product_categories` + parent department (`LEFT JOIN product_categories parent_c`).
   - Aggregates all `product_specifications` (`Processor Apple M3`, `RAM 32 GB`) via `GROUP_CONCAT`.
   - Aggregates all `product_tags` (`Wireless`, `Premium`, `Sale`).
   - Pulls clean `order_items` excluding cancelled/refunded/fraud orders.
2. **`build_feature_corpus()` & `compute_content_similarity()`**:
   - Repeats `brand` **2×** and `category_name` **3×** (feature weighting so category/brand matter more than random adjectives).
   - Converts numeric price into a semantic token (`price_budget`, `price_midrange`, `price_premium`, `price_luxury`).
   - Fits `TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=6000, sublinear_tf=True)`.
   - Computes `552 × 552` cosine similarity matrix and zeroes the diagonal (a product never recommends itself).
3. **`compute_copurchase_similarity()`**:
   - Filters to multi-item orders (`>= 2` distinct products).
   - Builds a memory-efficient `scipy.sparse.csr_matrix` of shape `(552, 1680)`.
   - Computes item-item `cosine_similarity` and zeroes the diagonal.
4. **`train_and_save()`**:
   - Blends both matrices (`0.55 * content_sim + 0.45 * copurchase_sim`).
   - Picks top recommendations per product with human-readable `reason` badges (`"Frequently bought together & similar specs"`, `"Frequently bought together"`, `"Very similar specs & category"`).
   - Saves compressed `artifacts/recommender.joblib` (loads in `< 50ms`) and `artifacts/recommender_metrics.json`.

### How to Re-Train Anytime
```powershell
ml-service\.venv\Scripts\python.exe ml-service\train_recommender.py
```

---

## 4. Complete File Map (Stages 2 & 3)

### Python ML Microservice (`ml-service/`)
| File | Responsibility |
|---|---|
| `ml-service/config.py` | Loads `ml-service/.env` (falls back to `backend/.env`), MySQL connection helper, `CONTENT_WEIGHT` (`0.55`), `COPURCHASE_WEIGHT` (`0.45`). |
| `ml-service/train_recommender.py` | Trains TF-IDF Content + Item-Item Co-Purchase + **Diversity Re-Ranking** (`extract_product_family`), writes `artifacts/recommender.joblib` & `artifacts/recommender_metrics.json`. |
| `ml-service/main.py` | FastAPI microservice on `:8001` with thread-safe in-memory `RecommenderStore` and hot-reload (`GET /health`, `GET /metrics`, `GET /recommend/{product_id}`, `POST /retrain`). |
| `ml-service/requirements.txt` | Pinned Python dependencies (`pandas`, `numpy`, `scikit-learn`, `scipy`, `joblib`, `pymysql`, `python-dotenv`, `fastapi`, `uvicorn`). |

### Laravel Backend (`backend/`)
| File | Responsibility |
|---|---|
| `backend/config/services.php` | `services.ml_service` config (`url`, `timeout`, `cache_ttl`, `enabled`). |
| `backend/app/Services/ML/RecommendationService.php` | HTTP client with `1.5s` timeout, `Cache` (caches only valid non-empty ML responses — never caches outages), `health()`, and `retrain()`. |
| `backend/app/Repositories/Eloquent/API/ApiProductRepository.php` | `getRelatedProducts()` calls `RecommendationService` first, preserves ML rank order, attaches `ml_recommendation` metadata, backfills unpublished items, and falls back to SQL if FastAPI is offline. |
| `backend/app/Http/Resources/Product/ProductResource.php` | Conditionally exposes `'recommendation'` (`hybrid_score`, `content_score`, `copurchase_score`, `match_pct`, `reason`, `source`) on related-product responses. |

---

## 5. Step-by-Step Runbook: Setup, Start & Test

### Step 1 — Prerequisites & Environment Variables
1. Make sure **MySQL** (XAMPP) is running on `127.0.0.1:3306` with database `pwa-ecommrce` seeded.
2. *(Optional)* In `backend/.env`, you can customize the ML service settings (these defaults already work out of the box):
   ```env
   ML_SERVICE_URL=http://127.0.0.1:8001
   ML_SERVICE_TIMEOUT=1.5
   ML_RECOMMENDATION_CACHE_TTL=900
   ML_RECOMMENDATION_ENABLED=true
   ```
3. *(First-time Python setup only — already done in `.venv/`):*
   ```powershell
   cd e:\PWA-Ecommerce-App\ml-service
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements.txt
   ```

---

### Step 2 — Train (or Re-Train) the ML Model
Run this whenever you add new products or want the model to learn from fresh orders:
```powershell
cd e:\PWA-Ecommerce-App
ml-service\.venv\Scripts\python.exe ml-service\train_recommender.py
```
**What to verify in the console output:**
- `Loaded 552 products and 5038 clean order_items.`
- `TF-IDF vocabulary size: 6000 features (unigrams + bigrams).`
- `Co-purchase matrix built from 1680 multi-item orders`
- `Coverage: 99.1% of products have co-purchase signal`
- `Artifact saved: ...\ml-service\artifacts\recommender.joblib`

---

### Step 3 — Start the FastAPI ML Microservice (Terminal 1)
```powershell
cd e:\PWA-Ecommerce-App\ml-service
.\.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8001 --reload
```
- Interactive Swagger API Docs will be live at: **http://127.0.0.1:8001/docs**

---

### Step 4 — Start Laravel Backend (Terminal 2)
```powershell
cd e:\PWA-Ecommerce-App\backend
php artisan serve
```
*(Or use your XAMPP Apache / Laragon URL if you run Laravel via Apache.)*

---

### Step 5 — Test Every Endpoint (Copy-Paste PowerShell Commands)

#### A. Test FastAPI Health Check
```powershell
Invoke-RestMethod http://127.0.0.1:8001/health | ConvertTo-Json
```
Expected:
```json
{
  "status": "ok",
  "model_loaded": true,
  "trained_at": "2026-11-28T17:27:03.215915+00:00",
  "catalog_products": 552,
  "copurchase_coverage_pct": 99.1,
  "diversity_reranking": true
}
```

#### B. Test FastAPI Training Metrics
```powershell
Invoke-RestMethod http://127.0.0.1:8001/metrics | ConvertTo-Json -Depth 4
```

#### C. Test FastAPI Recommendations for Product #1 (Apple iPhone 15)
```powershell
Invoke-RestMethod "http://127.0.0.1:8001/recommend/1?limit=5" | ConvertTo-Json -Depth 5
```
Expected: 5 distinct products (`Samsung Galaxy S24+`, `Google Pixel 9`, `Xiaomi 14 Ultra`, `OnePlus 12R 5G`, `MacBook Pro 16"`) with `hybrid_score`, `content_score`, `copurchase_score`, `match_pct`, and `reason`.

#### D. Test Live Hot-Reload Retraining via HTTP (No Restart Needed!)
```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8001/retrain | ConvertTo-Json -Depth 4
```
Expected: `"status": "retrained"` + `"elapsed_ms"` + updated `"metrics"` — the running FastAPI server swaps the model in memory atomically!

#### E. Test End-to-End Laravel API (`/api/related-products/{id}`)
```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/related-products/1" | ConvertTo-Json -Depth 5
```
**What to check in the Laravel JSON response:**
- Each product inside `data.related_products` includes a `recommendation` object:
  ```json
  "recommendation": {
    "hybrid_score": 0.2566,
    "content_score": 0.3372,
    "copurchase_score": 0.1581,
    "match_pct": 26,
    "reason": "Frequently bought together & similar specs",
    "source": "ml_hybrid"
  }
  ```

#### F. Test Resilient SQL Fallback (Prove Zero Downtime!)
1. Stop FastAPI (`Ctrl+C` in Terminal 1).
2. Clear Laravel cache so you don't hit the 15-minute cached ML result:
   ```powershell
   # Or test with a different product ID you haven't queried yet, e.g. product 25:
   Invoke-RestMethod "http://127.0.0.1:8000/api/related-products/25" | ConvertTo-Json -Depth 4
   ```
3. **Expected:** Laravel still returns **HTTP 200 OK** with 6 same-category published products (without the `recommendation` object) and logs a single warning in `backend/storage/logs/laravel.log` (`ML RecommendationService unavailable, falling back to SQL.`).
4. Start FastAPI again — because `RecommendationService` **never caches failures**, the very next request immediately switches back to ML recommendations!

---

## 6. Troubleshooting Quick Reference

| Symptom | Cause | Fix |
|---|---|---|
| `GET /health` returns `"status": "model_missing"` | `recommender.joblib` hasn't been generated yet | Run `ml-service\.venv\Scripts\python.exe ml-service\train_recommender.py` or `POST /retrain`. |
| Laravel returns products **without** `recommendation` field | FastAPI isn't running on `:8001`, or `ML_RECOMMENDATION_ENABLED=false` | Start `uvicorn main:app --port 8001` and verify `http://127.0.0.1:8001/health`. |
| Old recommendations still show after `POST /retrain` | Laravel cached the previous response (`ML_RECOMMENDATION_CACHE_TTL=900`s) | Wait for TTL expiry or flush cache (`Cache::forget("ml:recs:product:{$id}:limit:6")`). |
| `train_recommender.py` fails to connect to MySQL | XAMPP MySQL is stopped or `.env` credentials differ | Start MySQL in XAMPP and verify `DB_HOST`/`DB_DATABASE` in `backend/.env`. |
| Brand-new product returns `404` from FastAPI | Product was added to MySQL after the last training run | Laravel automatically falls back to SQL until you run `POST /retrain`. |

---

## 7. Upcoming Stages (Stages 4 & 5)

```mermaid
sequenceDiagram
    participant React as React Storefront
    participant Laravel as Laravel API (ApiProductRepository)
    participant Cache as Cache (TTL 15 min)
    participant ML as FastAPI ML Service (:8001)

    React->>Laravel: GET /api/related-products/{id}
    Laravel->>Cache: Check cache ml:recs:product:{id}:limit:6
    alt Cache Hit
        Cache-->>Laravel: Return cached ML recs (2ms)
    else Cache Miss
        Laravel->>ML: GET http://127.0.0.1:8001/recommend/{id}?limit=6 (timeout 1.5s)
        alt ML Service Healthy
            ML-->>Laravel: Product IDs + hybrid_score + content_score + copurchase_score + match_pct + reason
            Laravel->>Cache: Cache for 15 minutes
        else ML Service Down / Timeout
            Laravel->>Laravel: Automatic SQL Fallback (same category)
        end
    end
    Laravel-->>React: JSON Products + recommendation (scores & reason badge)
```

1. **Stage 4 — Admin ML Recommender Inspector (Laravel Blade + Chart.js):**
   - Pick any product from a dropdown in the Admin Panel.
   - Displays a **Chart.js Stacked Horizontal Bar Chart** showing **Content Score (Blue)** vs **Co-Purchase Score (Green)** for each of the Top-6 recommendations — visually proving *why* the ML model recommended each item!
   - Shows model health KPIs (`552 products`, `1,680 orders`, `99.1% coverage`, `Last Trained` timestamp) + a **"Retrain Model Now"** button (`POST /retrain`).
2. **Stage 5 — React Storefront (`EnhancedSuggestedProduct.jsx`):**
   - Displays clean recommendation pills on each suggested product card (e.g., `Frequently Bought Together`, `Match %`, `Similar Specs`) powered directly by `product.recommendation` from Laravel.

---

## 8. Senior Interview Cheat Sheet (How to Explain This Feature)

1. **"Why did you use a Hybrid model instead of pure Collaborative Filtering?"**  
   *Answer:* Pure Collaborative Filtering suffers from the **cold-start problem** — newly added products have zero orders and get zero recommendations. Blending TF-IDF content similarity (`0.55`) with item-item co-purchase similarity (`0.45`) guarantees accurate recommendations on day 1 and gets smarter as orders accumulate.
2. **"Why did you use Cosine Similarity for co-purchase instead of raw co-occurrence counts?"**  
   *Answer:* Raw counts are heavily biased toward cheap bestsellers. Cosine similarity normalizes by each item's total purchase frequency, surfacing genuine pair affinity.
3. **"How do you prevent the Python ML service from becoming a single point of failure?"**  
   *Answer:* Laravel caches ML responses (10-minute TTL) and calls FastAPI with a strict 1.5s timeout wrapped in a `try/catch` that automatically falls back to a SQL category query if the ML service is unavailable.
4. **"What real data quality issues did you catch during training?"**  
   *Answer:* Two: (1) We excluded cancelled, refunded, and flagged high-risk fraud orders from the co-purchase matrix so fraud bursts don't corrupt recommendations, and (2) we added **Diversity Re-Ranking** to solve near-duplicate variant dominance where TF-IDF tried to fill all top slots with storage/size editions of the same product.
