"""
Stage 3 — FastAPI Hybrid ML Recommendation Microservice
=======================================================
Serves sub-5ms precomputed Hybrid Recommendations (TF-IDF Content + Item-Item
Co-Purchase + Diversity Re-Ranking) from `artifacts/recommender.joblib`.

Run locally:
    .venv/Scripts/uvicorn.exe main:app --host 127.0.0.1 --port 8001 --reload
"""

from __future__ import annotations

import threading
import time
from contextlib import asynccontextmanager
from typing import Any

import joblib
from fastapi import FastAPI, HTTPException, Query

from config import ARTIFACTS_DIR
from train_recommender import train_and_save

ARTIFACT_PATH = ARTIFACTS_DIR / "recommender.joblib"


class RecommenderStore:
    """Thread-safe in-memory holder for the trained recommender artifact."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.recommendations: dict[int, list[dict[str, Any]]] = {}
        self.product_meta: dict[int, dict[str, Any]] = {}
        self.metrics: dict[str, Any] = {}
        self.loaded: bool = False

    def load(self) -> bool:
        if not ARTIFACT_PATH.is_file():
            return False
        payload = joblib.load(ARTIFACT_PATH)
        with self._lock:
            self.recommendations = payload.get("recommendations", {})
            self.product_meta = payload.get("product_meta", {})
            self.metrics = payload.get("metrics", {})
            self.loaded = True
        return True

    def get_recommendations(self, product_id: int, limit: int) -> dict[str, Any]:
        with self._lock:
            if not self.loaded:
                raise HTTPException(
                    status_code=503,
                    detail="Recommender model not loaded. Run train_recommender.py or POST /retrain.",
                )
            if product_id not in self.product_meta:
                raise HTTPException(
                    status_code=404,
                    detail=f"Product ID {product_id} not found in trained catalog.",
                )

            raw_recs = self.recommendations.get(product_id, [])[:limit]
            enriched = []
            for rec in raw_recs:
                target = self.product_meta.get(rec["product_id"], {})
                enriched.append(
                    {
                        "product_id": rec["product_id"],
                        "name": target.get("name", ""),
                        "brand": target.get("brand", ""),
                        "category": target.get("category", ""),
                        "department": target.get("department", ""),
                        "price": target.get("price", 0.0),
                        "hybrid_score": rec["hybrid_score"],
                        "content_score": rec["content_score"],
                        "copurchase_score": rec["copurchase_score"],
                        "match_pct": rec.get(
                            "match_pct",
                            min(99, max(1, int(round(rec["hybrid_score"] * 100)))),
                        ),
                        "reason": rec["reason"],
                    }
                )

            return {
                "source_product_id": product_id,
                "source_product": self.product_meta[product_id],
                "model_version": "hybrid-v1-diverse",
                "weights": self.metrics.get("weights", {}),
                "recommendations": enriched,
            }

    def retrain_and_reload(self) -> dict[str, Any]:
        started = time.perf_counter()
        with self._lock:
            train_and_save()
            self.load()
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            return {
                "status": "retrained",
                "elapsed_ms": elapsed_ms,
                "metrics": self.metrics,
            }


store = RecommenderStore()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.load()
    yield


app = FastAPI(
    title="ShopPulse ML Recommendation Service",
    version="1.0.0",
    description="Hybrid Content (TF-IDF) + Collaborative (Item-Item Co-Purchase) + Diversity Re-Ranking API",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok" if store.loaded else "model_missing",
        "model_loaded": store.loaded,
        "trained_at": store.metrics.get("trained_at"),
        "catalog_products": store.metrics.get("catalog_products", 0),
        "copurchase_coverage_pct": store.metrics.get("copurchase_coverage_pct", 0.0),
        "diversity_reranking": store.metrics.get("diversity_reranking", False),
    }


@app.get("/metrics")
def get_metrics() -> dict[str, Any]:
    if not store.loaded:
        raise HTTPException(status_code=503, detail="Model artifact not loaded.")
    return store.metrics


@app.get("/recommend/{product_id}")
def recommend(
    product_id: int,
    limit: int = Query(default=6, ge=1, le=12),
) -> dict[str, Any]:
    return store.get_recommendations(product_id=product_id, limit=limit)


@app.post("/retrain")
def retrain() -> dict[str, Any]:
    try:
        return store.retrain_and_reload()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Retraining failed: {exc}") from exc
