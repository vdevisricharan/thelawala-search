from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import pytest

from src.thelawala_search.batch import run_batch
from src.thelawala_search.data_loader import clean_text_for_index
from src.thelawala_search.engine import ThelawalaSearchEngine


@pytest.fixture(scope="module")
def engine() -> ThelawalaSearchEngine:
    return ThelawalaSearchEngine(
        catalog_path="data/catalog.csv",
        inventory_path="data/inventory.csv",
        log_path="data/search_log.jsonl",
    )


def test_blank_query_returns_empty(engine: ThelawalaSearchEngine) -> None:
    assert engine.search("") == []
    assert engine.search("   ") == []


def test_result_limit_never_exceeds_ten(engine: ThelawalaSearchEngine) -> None:
    assert len(engine.search("milk", limit=50)) <= 10


def test_generic_milk_prioritizes_plain_dairy(engine: ThelawalaSearchEngine) -> None:
    results = engine.search_with_details("milk", limit=10)
    assert results
    for item in results[:5]:
        assert item["category"] == "Dairy & Eggs"
        assert not any(word in item["name"].lower() for word in ("chocolate", "flavoured", "powder"))


def test_explicit_brand_beats_private_label(engine: ThelawalaSearchEngine) -> None:
    results = engine.search_with_details("godavari milk", limit=10)
    assert results
    assert results[0]["brand"].lower() == "godavari dairy"

    oil_results = engine.search_with_details("deccan gold oil", limit=10)
    assert oil_results
    assert oil_results[0]["brand"].lower() == "deccan gold"


def test_budget_is_a_hard_upper_bound(engine: ThelawalaSearchEngine) -> None:
    for query, budget in (("oil under 200", 200.0), ("ghee under 500", 500.0)):
        results = engine.search_with_details(query, limit=10)
        assert results
        assert all(item["price"] <= budget for item in results)


def test_cheap_queries_return_relevant_cheapest_first(engine: ThelawalaSearchEngine) -> None:
    rice_results = engine.search_with_details("cheap rice", limit=10)
    assert rice_results
    assert all("rice" in item["name"].lower() for item in rice_results[:5])
    assert all("salt" not in item["name"].lower() for item in rice_results)

    atta_results = engine.search_with_details("cheapest atta", limit=10)
    assert atta_results
    assert atta_results[0]["category"] == "Atta, Rice & Dal"
    assert "noodles" not in atta_results[0]["name"].lower()

    oil_results = engine.search_with_details("cheap oil", limit=10)
    assert oil_results
    assert oil_results[0]["category"] == "Oils & Ghee"

    milk_results = engine.search_with_details("cheapest milk", limit=10)
    assert milk_results
    in_stock_prices = [item["price"] for item in milk_results if item["in_stock"]]
    assert in_stock_prices == sorted(in_stock_prices)


def test_pack_size_proximity_ordering(engine: ThelawalaSearchEngine) -> None:
    atta_results = engine.search_with_details("atta 5kg", limit=10)
    assert atta_results
    assert "5 kg" in atta_results[0]["size"].lower()

    milk_results = engine.search_with_details("milk 1 litre", limit=10)
    assert milk_results
    assert any(unit in milk_results[0]["size"].lower() for unit in ("1ltr", "1 l"))


@pytest.mark.parametrize(("query", "expected"), [
    ("paalu", "milk"),
    ("दूध", "milk"),
    ("పెరుగు", "curd"),
    ("kandi pappu", "toor dal"),
    ("munagakaya", "drumstick"),
    ("panner", "paneer"),
    ("MILK CHOCOLAATE", "chocolate"),
    ("venna", "butter"),
    ("neyyi", "ghee"),
    ("biyyam pindi", "rice flour"),
    ("eggplant", "brinjal"),
    ("red lentils", "masoor dal"),
    ("egg", "eggs"),
    ("potatoes", "potato"),
    ("verusenaga nune", "groundnut oil"),
    ("nuvvula nune", "gingelly oil"),
    ("belllam", "jaggery"),
    ("toomoto", "tomato"),
    ("కంి పప్పు", "toor dal"),
    ("మజజ్జిగ", "buttermilk"),
])
def test_multilingual_synonyms_and_typos(engine: ThelawalaSearchEngine, query: str, expected: str) -> None:
    results = engine.search_with_details(query, limit=5)
    assert results, f"No results for {query!r}"
    assert any(expected in clean_text_for_index(item["name"]) for item in results[:3])


@pytest.mark.parametrize("query", ["fish", "phone recharge", "xyz123random", "flowers", "paracetamol"])
def test_out_of_catalog_queries_return_empty(engine: ThelawalaSearchEngine, query: str) -> None:
    assert engine.search(query, limit=10) == []


def test_discontinued_and_unknown_inventory_are_not_returned(engine: ThelawalaSearchEngine) -> None:
    assert engine.df["inventory_known"].all()
    assert (engine.df["status"] != "discontinued").all()
    known = set(engine.df["sku_id"].astype(str))
    for query in ("milk", "rice", "dal", "oil", "tea powder"):
        returned = set(engine.search(query, limit=10))
        assert returned.issubset(known)


def test_in_stock_ranked_before_out_of_stock_with_restock_eta(engine: ThelawalaSearchEngine) -> None:
    results = engine.search_with_details("munagakaya", limit=10)
    assert len(results) >= 2
    assert results[0]["in_stock"] is True
    assert results[1]["in_stock"] is False
    assert results[1]["restock_eta"] is not None

    for query in ("milk", "rice", "dal", "lemon"):
        items = engine.search_with_details(query, limit=10)
        seen_oos = False
        for item in items:
            if not item["in_stock"]:
                seen_oos = True
            else:
                assert not seen_oos, f"In-stock item ranked after out-of-stock for {query!r}"


def test_variant_deduplication_prevents_duplicate_top_results(engine: ThelawalaSearchEngine) -> None:
    for query in ("baby wipes", "tea powder", "bath soap"):
        results = engine.search_with_details(query, limit=10)
        keys = [
            (clean_text_for_index(r["brand"]), clean_text_for_index(r["name"]), r["size"].lower().replace(" ", ""))
            for r in results
        ]
        assert len(keys) == len(set(keys))


def test_batch_output_is_valid_jsonl_and_preserves_lines(tmp_path: Path) -> None:
    catalog_skus = set(pd.read_csv("data/catalog.csv", dtype={"sku_id": str})["sku_id"])
    queries = tmp_path / "queries.txt"
    output = tmp_path / "results.jsonl"
    queries.write_text("milk\n\noil under 200\n   \npaalu\nxyz123random\n", encoding="utf-8")

    run_batch(queries, output, limit=100)
    lines = output.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 6

    expected_queries = ["milk", "", "oil under 200", "   ", "paalu", "xyz123random"]
    for line, expected_q in zip(lines, expected_queries):
        item = json.loads(line)
        assert set(item) == {"query", "results"}
        assert item["query"] == expected_q
        assert isinstance(item["results"], list)
        assert len(item["results"]) <= 10
        assert all(isinstance(sku, str) and sku in catalog_skus for sku in item["results"])
    assert json.loads(lines[1])["results"] == []
    assert json.loads(lines[3])["results"] == []
    assert json.loads(lines[5])["results"] == []


def test_scales_to_20000_products_with_low_query_latency(tmp_path: Path) -> None:
    cat = pd.read_csv("data/catalog.csv", dtype={"sku_id": str})
    inv = pd.read_csv("data/inventory.csv", dtype={"sku_id": str})
    big_cat = pd.concat([cat.assign(sku_id=cat["sku_id"] + f"_{i}") for i in range(19)], ignore_index=True)
    big_inv = pd.concat([inv.assign(sku_id=inv["sku_id"] + f"_{i}") for i in range(19)], ignore_index=True)
    cat_path, inv_path = tmp_path / "catalog_20k.csv", tmp_path / "inventory_20k.csv"
    big_cat.to_csv(cat_path, index=False)
    big_inv.to_csv(inv_path, index=False)

    big_engine = ThelawalaSearchEngine(cat_path, inv_path, "data/search_log.jsonl")
    assert len(big_engine.df) > 18000

    for query in ("milk", "oil under 200", "panner", "xyz123random"):
        started = time.perf_counter()
        results = big_engine.search(query, limit=10)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        assert elapsed_ms < 50.0, f"20k query {query!r} took {elapsed_ms:.1f} ms"
        if query == "xyz123random":
            assert results == []
        else:
            assert len(results) > 0
