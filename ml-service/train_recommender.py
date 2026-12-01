"""
Stage 2 — Hybrid Product Recommendation Engine Trainer
======================================================
Trains a two-signal Hybrid Recommender on your live Laravel MySQL catalog & orders:

  1. Content-Based Filtering (TF-IDF + Cosine Similarity)
     Learns product similarity from Name, Brand, Category, Parent Department,
     Short Description, Technical Specs, Semantic Tags, and Price Tier.

  2. Collaborative Filtering (Item-Item Co-Purchase Cosine Similarity)
     Learns "Customers who bought X also bought Y" from real multi-item orders
     (automatically filtering out cancelled/refunded/high-risk fraud orders).

  3. Hybrid Blending
     final_score = (CONTENT_WEIGHT * content_score) + (COPURCHASE_WEIGHT * copurchase_score)

Outputs:
  - artifacts/recommender.joblib       (FastAPI inference artifact)
  - artifacts/recommender_metrics.json (Training stats for Admin Dashboard)
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config import (
    ARTIFACTS_DIR,
    CONTENT_WEIGHT,
    COPURCHASE_WEIGHT,
    get_mysql_connection,
)

TOP_K = 12


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"<[^>]+>", " ", str(text))


def price_tier(price: float) -> str:
    """Bucket numeric price into a semantic token so TF-IDF understands price range."""
    if price < 40:
        return "price_budget"
    if price < 150:
        return "price_midrange"
    if price < 500:
        return "price_premium"
    return "price_luxury"


def load_data_from_mysql() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch published products (with categories, specs, tags) and clean paid orders."""
    conn = get_mysql_connection()
    try:
        with conn.cursor() as cur:
            # 1. Published products + category + parent department
            cur.execute(
                """
                SELECT
                    p.id,
                    p.name,
                    COALESCE(p.brand, '') AS brand,
                    COALESCE(p.short_description, '') AS short_description,
                    COALESCE(p.description, '') AS description,
                    COALESCE(p.special_price, p.price) AS effective_price,
                    p.price,
                    p.view_count,
                    COALESCE(c.name, '') AS category_name,
                    COALESCE(parent_c.name, '') AS department_name
                FROM products p
                JOIN product_statuses ps ON ps.id = p.product_status_id
                LEFT JOIN product_categories c ON c.id = p.product_category_id
                LEFT JOIN product_categories parent_c ON parent_c.id = c.parent_id
                WHERE p.deleted_at IS NULL
                  AND ps.name = 'published'
                ORDER BY p.id ASC
                """
            )
            products_df = pd.DataFrame(cur.fetchall())

            # 2. Structured technical specifications (e.g., "Processor Apple M3", "RAM 32 GB")
            cur.execute(
                """
                SELECT
                    ps.product_id,
                    GROUP_CONCAT(
                        CONCAT(pa.name, ' ', ps.value, ' ', COALESCE(ps.unit, ''))
                        SEPARATOR ' '
                    ) AS specs_text
                FROM product_specifications ps
                JOIN product_attributes pa ON pa.id = ps.product_attribute_id
                GROUP BY ps.product_id
                """
            )
            specs_df = pd.DataFrame(cur.fetchall())

            # 3. Semantic product tags
            cur.execute(
                """
                SELECT
                    pt.product_id,
                    GROUP_CONCAT(t.name SEPARATOR ' ') AS tags_text
                FROM product_tag pt
                JOIN product_tags t ON t.id = pt.product_tag_id
                GROUP BY pt.product_id
                """
            )
            tags_df = pd.DataFrame(cur.fetchall())

            # 4. Clean multi-item order_items (exclude cancelled/refunded/flagged fraud orders!)
            cur.execute(
                """
                SELECT
                    oi.order_id,
                    oi.product_id,
                    oi.quantity
                FROM order_items oi
                JOIN orders o ON o.id = oi.order_id
                WHERE o.status != 'cancelled'
                  AND o.payment_status != 'refunded'
                  AND (o.notes IS NULL OR o.notes NOT LIKE 'FLAGGED_HIGH_RISK%')
                """
            )
            orders_df = pd.DataFrame(cur.fetchall())
    finally:
        conn.close()

    if products_df.empty:
        raise RuntimeError("No published products found in MySQL. Run `php artisan db:seed` first.")

    if not specs_df.empty:
        products_df = products_df.merge(specs_df, left_on="id", right_on="product_id", how="left").drop(columns=["product_id"])
    else:
        products_df["specs_text"] = ""

    if not tags_df.empty:
        products_df = products_df.merge(tags_df, left_on="id", right_on="product_id", how="left").drop(columns=["product_id"])
    else:
        products_df["tags_text"] = ""

    products_df["specs_text"] = products_df["specs_text"].fillna("")
    products_df["tags_text"] = products_df["tags_text"].fillna("")
    products_df["effective_price"] = products_df["effective_price"].astype(float)

    return products_df, orders_df


def build_feature_corpus(products_df: pd.DataFrame) -> list[str]:
    """
    Combine structured & unstructured product fields into one rich text document per product.
    Repeating category and brand gives them higher TF-IDF weight than generic description words.
    """
    corpus = []
    for row in products_df.itertuples(index=False):
        tier = price_tier(row.effective_price)
        doc = " ".join(
            [
                row.name,
                row.brand,
                row.brand,               # 2x brand signal
                row.category_name,
                row.category_name,
                row.category_name,       # 3x category signal
                row.department_name,
                row.specs_text,
                row.tags_text,
                tier,
                strip_html(row.short_description),
                strip_html(row.description),
            ]
        )
        corpus.append(doc)
    return corpus


def compute_content_similarity(products_df: pd.DataFrame) -> tuple[np.ndarray, int]:
    """Model A: TF-IDF Vectorizer + Cosine Similarity."""
    corpus = build_feature_corpus(products_df)

    vectorizer = TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 2),      # Learns both single words ("OLED") and 2-word phrases ("noise cancelling")
        max_features=6000,
        sublinear_tf=True,       # Dampens repeated words with 1 + log(tf)
        min_df=1,
    )
    tfidf_matrix = vectorizer.fit_transform(corpus)
    content_sim = cosine_similarity(tfidf_matrix, dense_output=True)
    np.fill_diagonal(content_sim, 0.0)  # Never recommend a product to itself

    return content_sim, len(vectorizer.vocabulary_)


def compute_copurchase_similarity(
    products_df: pd.DataFrame, orders_df: pd.DataFrame
) -> tuple[np.ndarray, int, int]:
    """
    Model B: Item-Item Collaborative Filtering via Co-Purchase Cosine Similarity.
    Builds a sparse (products x orders) binary matrix so popular items don't dominate unfairly.
    """
    n_products = len(products_df)
    if orders_df.empty:
        return np.zeros((n_products, n_products), dtype=np.float32), 0, 0

    id_to_idx = {int(pid): idx for idx, pid in enumerate(products_df["id"].tolist())}

    # Keep only order items whose product exists in our published catalog
    valid = orders_df[orders_df["product_id"].isin(id_to_idx)].copy()
    if valid.empty:
        return np.zeros((n_products, n_products), dtype=np.float32), 0, 0

    # Keep only multi-item orders (single-item orders have zero co-purchase pairs)
    order_sizes = valid.groupby("order_id")["product_id"].nunique()
    multi_item_orders = order_sizes[order_sizes >= 2].index
    valid = valid[valid["order_id"].isin(multi_item_orders)]

    if valid.empty:
        return np.zeros((n_products, n_products), dtype=np.float32), 0, 0

    unique_orders = valid["order_id"].unique()
    order_to_col = {int(oid): col for col, oid in enumerate(unique_orders)}

    rows = valid["product_id"].map(id_to_idx).to_numpy()
    cols = valid["order_id"].map(order_to_col).to_numpy()
    data = np.ones(len(valid), dtype=np.float32)

    # Sparse matrix: shape = (n_products, n_multi_item_orders)
    item_order_matrix = csr_matrix(
        (data, (rows, cols)),
        shape=(n_products, len(unique_orders)),
    )
    # Collapse duplicate lines inside the same order to 1.0
    item_order_matrix.data = np.ones_like(item_order_matrix.data)

    copurchase_sim = cosine_similarity(item_order_matrix, dense_output=True)
    np.fill_diagonal(copurchase_sim, 0.0)

    return copurchase_sim, len(unique_orders), len(valid)


def extract_product_family(name: str, brand: str = "") -> str:
    """
    Normalize a product name into a family key so Diversity Re-Ranking can prevent
    sibling editions (e.g., 'Sony WH-1000XM5 - Edition 1' vs 'Edition 2' or '128GB' vs '256GB')
    from hogging multiple recommendation slots.
    """
    text = name.lower()
    # Remove parentheticals like "(2025 Edition)" or "(Black)"
    text = re.sub(r"\([^)]*\)", " ", text)
    # Remove trailing edition/series markers like "- Edition 2", "— Gen 3", "#4"
    text = re.sub(r"[\-—–]\s*(edition|ed\.?|series|v\d+|gen\s*\d+)\s*\d*.*$", " ", text)
    text = re.sub(r"\b(edition|ed\.?)\s*\d+\b", " ", text)
    text = re.sub(r"#\d+\b", " ", text)
    # Remove common capacity / size / pack tokens and edition/variant descriptors
    text = re.sub(r"\b\d+(\.\d+)?\s*(gb|tb|mb|ml|l|oz|kg|g|mm|cm|in|inch|w|mah|pack|pcs)\b", " ", text)
    text = re.sub(
        r"\b(unlocked|creator|bundle|global|dual|sim|edition|compact|slim|regular|relaxed|fit|trade|paperback|hardcover|value)\b",
        " ",
        text,
    )
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    tokens = [tok for tok in text.split() if tok]
    # Use brand + first 3 core model tokens as the family signature (e.g. "apple iphone 15")
    family_tokens = tokens[:3] if tokens else [name.lower().strip()]
    prefix = brand.lower().strip()
    if prefix and (not family_tokens or family_tokens[0] != prefix):
        return f"{prefix}:{' '.join(family_tokens)}"
    return " ".join(family_tokens)


def explain_reason(content_score: float, copurchase_score: float) -> str:
    """Human-readable explanation badge for React storefront & Admin Inspector."""
    if content_score >= 0.25 and copurchase_score >= 0.10:
        return "Frequently bought together & similar specs"
    if copurchase_score >= 0.12:
        return "Frequently bought together"
    if content_score >= 0.35:
        return "Very similar specs & category"
    return "Similar product match"


def train_and_save() -> None:
    print("[1/4] Loading published products, specs, tags, and clean orders from MySQL...")
    products_df, orders_df = load_data_from_mysql()
    print(f"      Loaded {len(products_df)} products and {len(orders_df)} clean order_items.")

    print("[2/4] Training Model A: Content-Based TF-IDF + Cosine Similarity...")
    content_sim, vocab_size = compute_content_similarity(products_df)
    print(f"      TF-IDF vocabulary size: {vocab_size} features (unigrams + bigrams).")

    print("[3/4] Training Model B: Collaborative Item-Item Co-Purchase Similarity...")
    copurchase_sim, n_orders, n_items = compute_copurchase_similarity(products_df, orders_df)
    print(f"      Co-purchase matrix built from {n_orders} multi-item orders ({n_items} order lines).")

    print(f"[4/4] Blending Hybrid Scores ({CONTENT_WEIGHT:.2f} Content + {COPURCHASE_WEIGHT:.2f} Co-Purchase)...")
    hybrid_sim = (CONTENT_WEIGHT * content_sim) + (COPURCHASE_WEIGHT * copurchase_sim)

    product_ids = products_df["id"].astype(int).tolist()
    product_families = [
        extract_product_family(row.name, row.brand)
        for row in products_df.itertuples(index=False)
    ]
    product_meta = {
        int(row.id): {
            "id": int(row.id),
            "name": row.name,
            "brand": row.brand,
            "category": row.category_name,
            "department": row.department_name,
            "price": round(float(row.effective_price), 2),
        }
        for row in products_df.itertuples(index=False)
    }

    recommendations: dict[int, list[dict]] = {}
    top_hybrid_scores = []
    products_with_copurchase = 0
    diversity_filtered_slots = 0

    for i, pid in enumerate(product_ids):
        scores = hybrid_sim[i]
        # Scan a wider candidate pool so Diversity Re-Ranking can skip sibling editions
        candidate_indices = np.argsort(scores)[::-1][: TOP_K * 4]

        source_family = product_families[i]
        family_counts: dict[str, int] = {source_family: 1}  # Exclude source's own sibling editions first
        recs = []
        deferred = []
        has_copurchase = False

        for j in candidate_indices:
            h_score = float(scores[j])
            if h_score <= 0.0:
                continue
            c_score = float(content_sim[i, j])
            p_score = float(copurchase_sim[i, j])
            rec_item = {
                "product_id": product_ids[j],
                "hybrid_score": round(h_score, 4),
                "content_score": round(c_score, 4),
                "copurchase_score": round(p_score, 4),
                "match_pct": min(99, max(1, int(round(h_score * 100)))),
                "reason": explain_reason(c_score, p_score),
            }

            fam = product_families[j]
            if family_counts.get(fam, 0) >= 1:
                diversity_filtered_slots += 1
                deferred.append(rec_item)
                continue

            family_counts[fam] = 1
            if p_score > 0:
                has_copurchase = True
            recs.append(rec_item)
            if len(recs) >= TOP_K:
                break

        # Backfill only if fewer than TOP_K diverse candidates exist
        if len(recs) < TOP_K and deferred:
            for item in deferred:
                if item["copurchase_score"] > 0:
                    has_copurchase = True
                recs.append(item)
                if len(recs) >= TOP_K:
                    break

        if has_copurchase:
            products_with_copurchase += 1
        if recs:
            top_hybrid_scores.append(recs[0]["hybrid_score"])

        recommendations[pid] = recs

    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "model_type": "Hybrid (TF-IDF Content-Based + Item-Item Co-Purchase Collaborative Filtering + Diversity Re-Ranking)",
        "diversity_reranking": True,
        "diversity_filtered_duplicates": diversity_filtered_slots,
        "weights": {
            "content": CONTENT_WEIGHT,
            "copurchase": COPURCHASE_WEIGHT,
        },
        "catalog_products": len(product_ids),
        "tfidf_vocabulary_size": vocab_size,
        "multi_item_orders_used": n_orders,
        "order_items_used": n_items,
        "products_with_copurchase_signal": products_with_copurchase,
        "copurchase_coverage_pct": round((products_with_copurchase / max(1, len(product_ids))) * 100, 1),
        "avg_top1_hybrid_score": round(float(np.mean(top_hybrid_scores)) if top_hybrid_scores else 0.0, 4),
    }

    artifact_path = ARTIFACTS_DIR / "recommender.joblib"
    metrics_path = ARTIFACTS_DIR / "recommender_metrics.json"

    joblib.dump(
        {
            "recommendations": recommendations,
            "product_meta": product_meta,
            "metrics": metrics,
        },
        artifact_path,
        compress=3,
    )
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    print("\nTraining Complete!")
    print(f"  Artifact saved : {artifact_path}")
    print(f"  Metrics saved  : {metrics_path}")
    print(f"  Coverage       : {metrics['copurchase_coverage_pct']}% of products have co-purchase signal")
    print(f"  Avg Top-1 Score: {metrics['avg_top1_hybrid_score']}")

    # Preview 4 sample products from diverse categories so you can inspect the ML output immediately
    print("\n" + "=" * 82)
    print("SAMPLE HYBRID RECOMMENDATIONS PREVIEW")
    print("=" * 82)

    seen_depts = set()
    sample_ids = []
    for row in products_df.itertuples(index=False):
        if row.department_name not in seen_depts and len(recommendations.get(int(row.id), [])) >= 5:
            seen_depts.add(row.department_name)
            sample_ids.append(int(row.id))
        if len(sample_ids) == 4:
            break

    for pid in sample_ids:
        src = product_meta[pid]
        print(f"\nSOURCE [{pid}] {src['name']}  ({src['department']} > {src['category']} | ${src['price']})")
        for rank, rec in enumerate(recommendations[pid][:5], start=1):
            tgt = product_meta[rec["product_id"]]
            print(
                f"  #{rank} [{tgt['id']}] {tgt['name'][:48]:<48} "
                f"| Hybrid={rec['hybrid_score']:.3f} (Content={rec['content_score']:.3f}, CoBuy={rec['copurchase_score']:.3f}) "
                f"| {rec['reason']}"
            )


if __name__ == "__main__":
    train_and_save()
