from __future__ import annotations

import json
import math
import statistics
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.thelawala_search.data_loader import clean_text_for_index
from src.thelawala_search.engine import ThelawalaSearchEngine


@dataclass(frozen=True)
class QuerySpec:
    query: str
    grader: Callable[[pd.Series], int]
    category_label: str


def _has(row: pd.Series, *terms: str) -> bool:
    name = row["clean_name"]
    return all(term in name for term in terms)


def build_benchmark() -> list[QuerySpec]:
    """24 objective relevance specs covering all query types from reference-doc.md."""
    return [
        QuerySpec(
            "milk",
            lambda r: (
                2 if r["category"] == "Dairy & Eggs" and "milk" in r["clean_name"]
                and not any(x in r["clean_name"] for x in ("chocolate", "flavoured", "powder", "buttermilk"))
                else (1 if r["category"] == "Dairy & Eggs" and "milk" in r["clean_name"] else 0)
            ),
            "plain",
        ),
        QuerySpec(
            "rice",
            lambda r: (
                2 if r["category"] == "Atta, Rice & Dal" and "rice" in r["clean_name"] and "flour" not in r["clean_name"]
                else (1 if "rice" in r["clean_name"] and r["category"] == "Atta, Rice & Dal" else 0)
            ),
            "plain",
        ),
        QuerySpec(
            "paalu",
            lambda r: (
                2 if r["category"] == "Dairy & Eggs" and "milk" in r["clean_name"]
                and not any(x in r["clean_name"] for x in ("chocolate", "flavoured", "powder", "buttermilk"))
                else 0
            ),
            "multilingual",
        ),
        QuerySpec(
            "दूध",
            lambda r: (
                2 if r["category"] == "Dairy & Eggs" and "milk" in r["clean_name"]
                and not any(x in r["clean_name"] for x in ("chocolate", "flavoured", "powder", "buttermilk"))
                else 0
            ),
            "multilingual",
        ),
        QuerySpec(
            "పెరుగు",
            lambda r: 2 if "curd" in r["clean_name"] else 0,
            "multilingual",
        ),
        QuerySpec(
            "kandi pappu",
            lambda r: 2 if _has(r, "toor", "dal") else 0,
            "multilingual",
        ),
        QuerySpec(
            "munagakaya",
            lambda r: 2 if "drumstick" in r["clean_name"] else 0,
            "multilingual",
        ),
        QuerySpec(
            "verusenaga nune",
            lambda r: 2 if _has(r, "groundnut", "oil") else 0,
            "multilingual",
        ),
        QuerySpec(
            "nuvvula nune",
            lambda r: 2 if _has(r, "gingelly", "oil") else 0,
            "multilingual",
        ),
        QuerySpec(
            "panner",
            lambda r: 2 if "paneer" in r["clean_name"] else 0,
            "typo",
        ),
        QuerySpec(
            "MILK CHOCOLAATE",
            lambda r: (
                2 if _has(r, "milk", "chocolate")
                else (1 if "chocolate" in r["clean_name"] and "milk" in r["clean_name"] else 0)
            ),
            "typo",
        ),
        QuerySpec(
            "belllam",
            lambda r: 2 if "jaggery" in r["clean_name"] else 0,
            "typo",
        ),
        QuerySpec(
            "toomoto",
            lambda r: 2 if "tomato" in r["clean_name"] and r["category"] == "Fruits & Vegetables" else (1 if "tomato" in r["clean_name"] else 0),
            "typo",
        ),
        QuerySpec(
            "godavari milk",
            lambda r: (
                2 if r["clean_brand"] == "godavari dairy" and "milk" in r["clean_name"]
                else (1 if "milk" in r["clean_name"] and r["category"] == "Dairy & Eggs" else 0)
            ),
            "brand",
        ),
        QuerySpec(
            "deccan gold oil",
            lambda r: (
                2 if r["clean_brand"] == "deccan gold" and "oil" in r["clean_name"]
                else (1 if r["category"] == "Oils & Ghee" and "oil" in r["clean_name"] else 0)
            ),
            "brand",
        ),
        QuerySpec(
            "oil under 200",
            lambda r: 2 if r["category"] == "Oils & Ghee" and "oil" in r["clean_name"] and r["effective_price"] <= 200 else 0,
            "budget",
        ),
        QuerySpec(
            "ghee under 500",
            lambda r: 2 if "ghee" in r["clean_name"] and r["effective_price"] <= 500 else 0,
            "budget",
        ),
        QuerySpec(
            "atta 5kg",
            lambda r: (
                2 if _has(r, "atta") and r["category"] == "Atta, Rice & Dal" and r["size_val"] == 5000.0 and r["size_unit"] == "g"
                else (1 if _has(r, "atta") and r["category"] == "Atta, Rice & Dal" else 0)
            ),
            "pack_size",
        ),
        QuerySpec(
            "milk 1 litre",
            lambda r: (
                2 if "milk" in r["clean_name"] and r["category"] == "Dairy & Eggs"
                and not any(x in r["clean_name"] for x in ("chocolate", "flavoured", "powder", "buttermilk"))
                and r["size_val"] == 1000.0 and r["size_unit"] == "ml"
                else (1 if "milk" in r["clean_name"] and r["category"] == "Dairy & Eggs" else 0)
            ),
            "pack_size",
        ),
        QuerySpec(
            "cheap rice",
            lambda r: (
                2 if r["category"] == "Atta, Rice & Dal" and "rice" in r["clean_name"] and "flour" not in r["clean_name"]
                else 0
            ),
            "price_asc",
        ),
        QuerySpec(
            "cheapest milk",
            lambda r: (
                2 if r["category"] == "Dairy & Eggs" and "milk" in r["clean_name"]
                and not any(x in r["clean_name"] for x in ("chocolate", "flavoured", "powder", "buttermilk"))
                else 0
            ),
            "price_asc",
        ),
        QuerySpec(
            "eggplant",
            lambda r: 2 if "brinjal" in r["clean_name"] else 0,
            "synonym",
        ),
        QuerySpec(
            "red lentils",
            lambda r: 2 if _has(r, "masoor", "dal") else 0,
            "synonym",
        ),
        QuerySpec(
            "egg",
            lambda r: 2 if "eggs" in r["clean_name"] else 0,
            "morphology",
        ),
    ]


def naive_baseline_search(df: pd.DataFrame, query: str, limit: int = 10) -> list[str]:
    """Simple case-insensitive literal substring baseline matching old search behaviour."""
    q = clean_text_for_index(query)
    if not q:
        return []
    tokens = q.split()
    matched = df[df["clean_name"].apply(lambda n: all(t in n for t in tokens))]
    return matched["sku_id"].astype(str).head(limit).tolist()


def compute_metrics(
    ranked_skus: list[str],
    grades_by_sku: dict[str, int],
    k: int = 10,
) -> tuple[float, float, float, float]:
    top_k = ranked_skus[:k]
    relevant_total = sum(1 for g in grades_by_sku.values() if g > 0)
    if not top_k:
        return 0.0, 0.0, 0.0, 0.0

    gains = [grades_by_sku.get(sku, 0) for sku in top_k]
    hits = sum(1 for g in gains if g > 0)
    precision_at_k = hits / len(top_k)
    recall_at_k = hits / min(relevant_total, k) if relevant_total else 0.0

    mrr = 0.0
    for idx, g in enumerate(gains, start=1):
        if g > 0:
            mrr = 1.0 / idx
            break

    dcg = sum(((2 ** g - 1) / math.log2(idx + 1)) for idx, g in enumerate(gains, start=1))
    ideal_gains = sorted([g for g in grades_by_sku.values() if g > 0], reverse=True)[:k]
    idcg = sum(((2 ** g - 1) / math.log2(idx + 1)) for idx, g in enumerate(ideal_gains, start=1))
    ndcg = dcg / idcg if idcg > 0 else 0.0
    return precision_at_k, recall_at_k, mrr, ndcg


def evaluate_system() -> None:
    t0 = time.perf_counter()
    engine = ThelawalaSearchEngine("data/catalog.csv", "data/inventory.csv", "data/search_log.jsonl")
    init_1k_ms = (time.perf_counter() - t0) * 1000.0

    benchmark = build_benchmark()
    df = engine.df

    baseline_scores = []
    engine_scores = []
    print("=== PER-QUERY EVALUATION (Precision@10 / NDCG@10) ===")
    for spec in benchmark:
        grades = {
            str(row["sku_id"]): spec.grader(row)
            for _, row in df.iterrows()
        }
        base_skus = naive_baseline_search(df, spec.query, limit=10)
        eng_skus = engine.search(spec.query, limit=10)

        b_metrics = compute_metrics(base_skus, grades)
        e_metrics = compute_metrics(eng_skus, grades)
        baseline_scores.append(b_metrics)
        engine_scores.append(e_metrics)
        print(
            f"  {spec.query:18} [{spec.category_label:12}] "
            f"Base P@10={b_metrics[0]:.2f} NDCG@10={b_metrics[3]:.2f} | "
            f"Engine P@10={e_metrics[0]:.2f} R@10={e_metrics[1]:.2f} MRR={e_metrics[2]:.2f} NDCG@10={e_metrics[3]:.2f}"
        )

    def mean_tuple(rows: list[tuple[float, float, float, float]]) -> tuple[float, ...]:
        return tuple(statistics.mean(col) for col in zip(*rows))

    bm = mean_tuple(baseline_scores)
    em = mean_tuple(engine_scores)
    print("\n=== AGGREGATE BENCHMARK (24 queries) ===")
    print(f"Baseline (exact substring): P@10={bm[0]:.4f}, R@10={bm[1]:.4f}, MRR@10={bm[2]:.4f}, NDCG@10={bm[3]:.4f}")
    print(f"ThelawalaSearchEngine:      P@10={em[0]:.4f}, R@10={em[1]:.4f}, MRR@10={em[2]:.4f}, NDCG@10={em[3]:.4f}")

    neg_queries = ["fish", "phone recharge", "xyz123random", "flowers", "paracetamol"]
    neg_fp = sum(1 for q in neg_queries if engine.search(q))
    print(f"Negative-query false positives: {neg_fp}/{len(neg_queries)}")

    # Measure zero-result reduction on search_log.jsonl
    logs = [json.loads(line) for line in Path("data/search_log.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    old_zero = sum(1 for rec in logs if (rec.get("results_count") or 0) == 0)
    unique_queries = sorted({str(rec.get("query", "")).strip() for rec in logs if str(rec.get("query", "")).strip()})
    query_hits = {q: len(engine.search(q, limit=10)) > 0 for q in unique_queries}
    new_zero = sum(1 for rec in logs if not query_hits.get(str(rec.get("query", "")).strip(), False))
    print(f"\n=== SEARCH LOG REPLAY ({len(logs)} searches) ===")
    print(f"Old search zero-result count: {old_zero}/{len(logs)} ({old_zero/len(logs):.1%})")
    print(f"New engine zero-result count: {new_zero}/{len(logs)} ({new_zero/len(logs):.1%}) [includes non-grocery queries]")

    # 20,000-product scalability benchmark
    cat = pd.read_csv("data/catalog.csv", dtype={"sku_id": str})
    inv = pd.read_csv("data/inventory.csv", dtype={"sku_id": str})
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        big_cat = pd.concat([cat.assign(sku_id=cat["sku_id"] + f"_{i}") for i in range(19)], ignore_index=True)
        big_inv = pd.concat([inv.assign(sku_id=inv["sku_id"] + f"_{i}") for i in range(19)], ignore_index=True)
        c_path, i_path = td_path / "catalog_20k.csv", td_path / "inventory_20k.csv"
        big_cat.to_csv(c_path, index=False)
        big_inv.to_csv(i_path, index=False)

        t1 = time.perf_counter()
        big_engine = ThelawalaSearchEngine(c_path, i_path, "data/search_log.jsonl")
        init_20k_ms = (time.perf_counter() - t1) * 1000.0

        latencies = []
        for spec in benchmark:
            qs = time.perf_counter()
            big_engine.search(spec.query, limit=10)
            latencies.append((time.perf_counter() - qs) * 1000.0)
        for nq in neg_queries:
            qs = time.perf_counter()
            big_engine.search(nq, limit=10)
            latencies.append((time.perf_counter() - qs) * 1000.0)

        latencies.sort()
        p50 = statistics.median(latencies)
        p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))]
        print(f"\n=== SCALABILITY BENCHMARK ===")
        print(f"1k catalog ({len(df)} active rows): init={init_1k_ms:.1f} ms")
        print(f"20k catalog ({len(big_cat)} raw / {len(big_engine.df)} active rows): init={init_20k_ms:.1f} ms, p50={p50:.2f} ms, p95={p95:.2f} ms, max={max(latencies):.2f} ms")


if __name__ == "__main__":
    evaluate_system()
