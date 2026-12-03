# Thelawala Grocery Search

Local-first hybrid search engine for the Thelawala online grocery catalog, built in Python 3.10+ for the Two Theta take-home assignment. Given any customer query, it returns **at most 10 deliverable SKU IDs, best first**, while enforcing business rules across brand preference, inventory availability, budget caps, pack size, and generic-item intent.

---

## 1. Quick Start

### Prerequisites
- Python 3.10+ (tested on Python 3.11.9)
- Git

### Setup
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### Run Automated Tests
```bash
python -m pytest tests/ -v
```

### Run Batch Search CLI
```bash
python -m src.thelawala_search.batch sample_queries.txt -o batch_results.jsonl
```
Optional flags: `--catalog data/catalog.csv`, `--inventory data/inventory.csv`, `--logs data/search_log.jsonl`, `--limit 10`.

### Run Relevance & 20k Scalability Evaluation
```bash
python scripts/evaluate.py
```

### Launch the Streamlit Web App
```bash
streamlit run app.py
```

---

## 2. Project Structure

```text
thelawala-search/
├── data/
│   ├── catalog.csv              # 1,102 catalog SKUs
│   ├── inventory.csv            # 1,070 stock rows
│   └── search_log.jsonl         # 6,578 historical searches
├── scripts/
│   └── evaluate.py              # Offline P@10 / NDCG@10, log replay, and 20k benchmark
├── src/
│   └── thelawala_search/
│       ├── __init__.py
│       ├── batch.py             # Line-preserving CLI batch runner -> JSONL
│       ├── data_loader.py       # Catalog/inventory cleaning, price/size normalization, variant keys
│       ├── engine.py            # Postings-based BM25 + query rules + tiering + deduplication
│       ├── log_signals.py       # Organic search affinity, global popularity, zero-result recovery
│       └── query_parser.py      # Budget, pack size, brand, morphology, multilingual & typo parser
├── tests/
│   └── test_search.py           # 37 pytest cases (including 20k scaling & batch contracts)
├── AI_USAGE.md                  # AI tools used and manual/automated checks performed
├── app.py                       # Streamlit UI (single search box + stock/ETA badges)
├── batch_results.jsonl          # Generated sample batch output for sample_queries.txt
├── README.md                    # Documentation, data audit, B1-B7 decisions & metrics
├── requirements.txt
└── sample_queries.txt           # Sample 20-query batch input (Section 10 + blank query)
```

---

## 3. Data Audit & Cleaning Findings

Inspecting the raw datasets surfaced five data-quality issues handled in [`src/thelawala_search/data_loader.py`](src/thelawala_search/data_loader.py) and [`src/thelawala_search/log_signals.py`](src/thelawala_search/log_signals.py):

1. **Supplier Price Units & 100× Outliers:**
   - `metro_feed` (150 rows) stores `price` in **paise** instead of rupees (`÷ 100`).
   - `Fruits & Vegetables` contains 6 rows entered at 100× rupees (`TW99611`, `TW63512` apples at `22264` → `₹222.64`; `TW10538`, `TW34717` apples at `23068` → `₹230.68`; `TW26791`, `TW13626` lemons 250g at `1022` / `1012` → `₹10.22` / `₹10.12`).
   - **Untouched feed anomaly:** All 11 `Bath Soap` 4-packs (`4 pcs` / `4 NOS` across `thela_direct` at `5` and `metro_feed` at `500` paise) normalize to `₹5` while single `100 g` soap bars are `₹34–₹43`. Left untouched rather than inventing an unverified multiplier.
2. **Discontinued & Missing Inventory Rows:**
   - `catalog.csv` has 1,102 SKUs; `inventory.csv` has 1,070 SKUs (`988` `active`, `82` `discontinued`).
   - **41** catalog SKUs have no row in `inventory.csv`, and **9** inventory rows have no matching catalog SKU. Excluding `discontinued` (`82`) and missing-inventory (`41`) rows yields **979** searchable SKUs (including **81** active out-of-stock items, **59** of which have `restock_eta`).
   - `updated_at` is parsed as UTC timestamps before deduplicating `inventory.csv` by `sku_id` (`keep="last"`).
3. **Catalog Text Typos & Punctuation:**
   - `clean_text_for_index` normalizes casing/whitespace, fixes catalog typos (`tonned`→`toned`, `ltremon`→`lemon`, `ltrime`→`lime`, `ltrotion`→`lotion`, `turmaric`→`turmeric`, `choclate`→`chocolate`, `pwdr`→`powder`, `biscuts`→`biscuits`, `corriander`→`coriander`, `sun flower`→`sunflower`), and splits hyphenated/ampersand tokens (e.g., `Anti-Dandruff`, `Cream & Onion`).
4. **Duplicate & Near-Duplicate Variants:**
   - The catalog contains duplicate/near-duplicate pairs across `(New)` tags and typos (e.g., `Little Bee Baby Wipes 72 pcs` vs `(New)`, `Thela Select Tea Powder 1 kg` vs `Tea Pwdr`, `Thela Select Bath Soap - Lime 100 g` vs `Ltrime`). `build_variant_key` generates `clean_brand|base_name|size` so top-10 results collapse duplicate variants and keep only the highest-ranked representation.
5. **Noisy Historical Search Logs (`6,578` queries):**
   - `2,782` (`42.3%`) queries had `results_count == 0`.
   - Events include `4,768` `search` clicks/adds, `2,787` `browse` clicks/adds, and `108` `sponsored=True` events. Sponsored clicks are dropped completely, and `browse` events are restricted strictly to `results_count == 0` recovery.

---

## 4. How the Search Engine Works

### 4.1 Query Understanding ([`query_parser.py`](src/thelawala_search/query_parser.py))
- **Budget extraction:** Parses upper (`under`, `below`, `less than`, `upto`, `within`, `max`, `<=`) and lower (`above`, `over`, `more than`, `>=`) bounds with optional `₹` / `Rs`.
- **Price-sort intent:** Detects `cheap`, `cheapest`, `lowest`, `budget`, `affordable`.
- **Pack-size extraction:** Normalizes `kg`/`g`, `l`/`ltr`/`ml`, and `pcs`/`pieces`/`nos` into canonical base units (`g`, `ml`, `pcs`), plus trailing bare-number shorthand for staples (`atta 5` → `5000 g`) and `eggs`.
- **Brand detection:** Matches `known_brands` and `BRAND_ALIASES` (e.g., `godavari` → `godavari dairy`, `golconda` → `golconda grains`).
- **Multilingual, morphology & typo handling:**
  - Deterministic `SYNONYM_MAP` covers English, Telugu, Hindi, and transliterated grocery aliases (`paalu`/`दूध` → `milk`, `పెరుగు` → `curd`, `kandi pappu` → `toor dal`, `eggplant` → `brinjal`, `red lentils` → `masoor dal`, `verusenaga nune` → `groundnut oil`, `nuvvula nune` → `gingelly oil`, etc.).
  - Punctuation cleanup preserves Unicode Indic vowel marks/viramas (`ం`, `ి`, `ు`, `్`, `ू`).
  - Singular/plural normalization resolves short forms like `egg` → `eggs` and `potatoes` → `potato`.
  - Token typo correction skips digit-containing strings (e.g., `xyz123random`), collapses stretched letters (`belllam`, `toomoto`), and uses pure Levenshtein `fuzz.ratio` (`score_cutoff=88` for length ≤ 4, `82` for length ≥ 5, `84` for non-ASCII aliases) instead of partial `WRatio` so short substrings like `"and"` never hijack unrelated inputs.

### 4.2 Retrieval & Ranking ([`engine.py`](src/thelawala_search/engine.py))
- **Index built once at startup:** Constructs field-weighted BM25 (`k1=1.5`, `b=0.75`; `clean_name × 3`, `clean_brand × 2`, `clean_category × 1`, `clean_desc × 1`), `_name_brand_postings`, `_category_postings`, and pre-extracted columnar arrays so queries never scan the DataFrame row by row.
- **Candidate generation:** Collects doc indices from `_name_brand_postings`. Only when non-brand tokens have zero name/brand postings does the engine check `_category_postings`, vocabulary-level RapidFuzz `fuzz.ratio` (`score_cutoff=88` for length ≤ 4, `84` for length ≥ 5), and finally `learned_expansions` fallback.
- **Multi-token & relevance gating:** When `len(non_brand_tokens) >= 2` and at least one candidate hits all non-brand tokens in `name`/`brand` (e.g., `masoor dal`, `detergent powder`), partial single-word hits (like `Tea Powder` or `Red Chilli Powder`) are excluded. Contiguous non-brand phrase matches receive `+1.2`, scaled by `0.65 + 0.55 * coverage`.

---

## 5. Business Decisions (B1–B7)

| Rule | Choice Implemented | Reason |
| --- | --- | --- |
| **B1: Own brands vs customer's brand** | Explicit requested brand gets `+4.0` while other brands get `-2.0`. Private labels (`Thela Select`, `Thela Fresh`) get `+0.35` only when no brand is specified. | Respecting explicit customer intent (`godavari milk`) builds trust; gentle private-label promotion works cleanly as a tie-breaker on unbranded searches. |
| **B2: Out-of-stock products** | Two-tier sort: **in-stock first** (`stock_tier=1`), **active out-of-stock second** (`stock_tier=0`), displaying `restock_eta` when known in `app.py`. | Operations avoids unfulfillable top slots while category management retains catalog discoverability and restock visibility. |
| **B3: Budget (`oil under 200`)** | Hard filter (`price <= max_price`, `price >= min_price`) applied before scoring. | Customers treat stated budgets as strict constraints; showing a ₹250 item above `"under 200"` violates expectations. |
| **B4: Pack size (`atta 5kg`)** | Soft boost in matching unit family: `+2.0` if relative size diff `<= 5%`, `+0.7` if `<= 25%`. | Exact pack sizes rank first, while nearby sizes remain available when an exact match is absent or out of stock. |
| **B5: Generic searches (`milk`, `oil`, `atta`, `rice`, produce)** | `GENERIC_INTENT_RULES` boosts primary staple/produce category (`+2.0` to `+2.5`) and penalizes non-primary derivatives/categories (`-3.0` to `-3.5`, e.g., `Chocolate`/`Rusk - Milk`, `Hair Oil`, `Instant Noodles - Atta`, `Rice Flour`, `Chips - Cream & Onion`) unless explicitly requested. | Prevents cheap snacks, personal care, or flour derivatives from outranking everyday staples on generic or `cheap <product>` searches. |
| **B6: Discontinued & unknown stock** | Exclude both `status == "discontinued"` (`82` SKUs) and missing-inventory rows (`41` SKUs) in `data_loader.py`. | Discontinued items cannot be ordered, and unknown inventory has no deliverability guarantee. |
| **B7: Search history signals** | Drop all `sponsored=True` events (`108`). Use organic `search` events (`click=1`, `add_to_cart=3`) for query affinity (`+1.0`) and global popularity (`+0.25`) without raw-position weighting; use `browse` events after `results_count == 0` only for fallback recovery (`+1.5` when BM25 is `0`, `+0.35` tie-breaker otherwise). | Sponsored clicks reflect paid placement rather than relevance, and browse signals after zero results capture regional vocabulary without letting stale browse clicks override exact lexical matches. |

On `cheap` / `cheapest` queries (`sort_by_price_asc=True`), results sort by `(stock_tier desc, primary_tier desc, price asc, score desc)` so non-penalized primary products always rank cheapest-first ahead of penalized derivatives (e.g., `Sona Masoori Rice` ahead of `Rice Flour`, `Whole Wheat Atta` ahead of `Instant Noodles - Atta`).

---

## 6. Evaluation & Scalability Results

Measured via `python scripts/evaluate.py` against `data/catalog.csv`, `data/inventory.csv`, and `data/search_log.jsonl`:

| Metric / Benchmark | Baseline (Exact Substring) | `ThelawalaSearchEngine` |
| --- | --- | --- |
| **24-Query Precision@10** | `0.1875` | **`1.0000`** |
| **24-Query Recall@10** | `0.1750` | **`1.0000`** |
| **24-Query MRR@10** | `0.2083` | **`1.0000`** |
| **24-Query NDCG@10** | `0.1711` | **`0.9959`** |
| **Non-catalog false positives (5 queries)** | — | **`0 / 5`** |
| **Historical log zero-result rate (`6,578` queries)** | `42.3%` (`2,782`) | **`4.0%`** (`261`, out-of-catalog items) |

### Growth to 20,000 Products (§5)
- **1k catalog (`979` active rows):** `198.7 ms` startup index build.
- **20k synthetic catalog (`20,938` raw / `18,601` active rows):** `2,224.4 ms` startup index build, **`3.22 ms` median (p50)**, **`10.96 ms` p95**, and **`11.93 ms` max** query latency across 29 benchmark queries.
- Switching from full-DataFrame `itertuples()` + per-row fuzzy loops to sparse inverted-index postings and vocabulary-level RapidFuzz lookup reduced 20k per-query latency from ~350–370 ms to ~3–12 ms.

---

## 7. Known Weak Points & Future Improvements

1. **Curated alias dictionary:** Regional words outside `SYNONYM_MAP` and historical zero-result browse logs (e.g., unseen Telugu/Hindi transliterations or new product categories) still require dictionary additions or lightweight offline semantic embeddings.
2. **Untouched Bath Soap 4-pack prices:** All 11 `4 pcs` / `4 NOS` Bath Soap rows normalize to `₹5` in the source feed; flagged here for upstream supplier correction.
3. **Evaluation scope:** The 24-query benchmark in `scripts/evaluate.py` uses deterministic catalog criteria rather than manual relevance grading across all 1,263 unique queries in `search_log.jsonl`.
4. **Streamlit runtime verification:** `app.py` was verified via `py_compile` and contract checks against `search_with_details`; the `streamlit` package was not installed in the system Python environment during final CLI verification (`pip install -r requirements.txt` installs it).
