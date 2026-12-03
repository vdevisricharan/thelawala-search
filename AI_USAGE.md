# AI Usage Documentation

## 1. Overview

AI coding assistants were used during planning, implementation, debugging, test authoring, and documentation for the Thelawala Grocery Search project. All code, data assumptions, ranking trade-offs, and test outputs were verified directly against the provided datasets and test suite.

## 2. AI Tools Used

| AI Tool | How It Was Used |
| --- | --- |
| **ChatGPT / Claude / Gemini (Antigravity)** | Analyzed `reference-doc.md` requirements, audited `catalog.csv` / `inventory.csv` / `search_log.jsonl`, designed the postings-based hybrid retrieval and ranking rules, debugged failing edge cases, generated expanded pytest cases and `scripts/evaluate.py`, and drafted/reconciled `README.md`. |

## 3. Concrete Human & Empirical Checks Performed

Rather than accepting AI-generated code or prose at face value, every component was checked against the actual data and execution outputs:

1. **Catalog & Inventory Data Audit:**
   - Verified supplier pricing conventions (`metro_feed` paise, 6 `Fruits & Vegetables` 100× outliers, and 11 `Bath Soap` 4-pack `₹5` rows kept untouched).
   - Confirmed 41 catalog SKUs missing from `inventory.csv` and 82 `discontinued` SKUs, and caught the mismatch where `data_loader.py` retained unknown-inventory rows while `test_search.py` asserted `engine.df["inventory_known"].all()`.
   - Identified unpatched catalog typos (`ltrime`, `biscuts`, `corriander`, `sun flower`) and 19 duplicate/near-duplicate product pairs.
2. **Search Quality Bug Discovery & Fixes:**
   - Caught and fixed `cheap rice` / `cheap dal` returning `Iodised Salt` (via category text `"Atta, Rice & Dal"`), `cheapest atta` returning `Instant Noodles - Atta`, and `cheap oil` returning `Coconut Hair Oil` / `Face Wash - Oil Control`.
   - Caught and fixed `fuzz.WRatio` matching `"xyz123random"` to `"and"` (`90.0`) and `fuzz.ratio` at cutoff `80` matching `"phone"` (`phone recharge`) to `"honey"`, switching to Levenshtein `fuzz.ratio` (`>= 84` / `88`) with digit skipping and multi-token gating.
   - Caught and fixed `re.sub(r"[^\w\s.'-]", ...)` stripping Unicode Indic vowel marks/viramas from Telugu and Hindi queries (`కంి పప్పు`, `మజజ్జిగ`, `दूध`), and fixed `GENERIC_INTENT_RULES` comparing `"bakery & snacks"` against `&`-stripped `clean_category`.
3. **Automated & Quantitative Verification:**
   - Verified `python -m pytest tests/ -v` (**37/37 passed**).
   - Verified `python -m src.thelawala_search.batch sample_queries.txt -o batch_results.jsonl` output line alignment, valid JSONL schema, SKU validity, and blank/out-of-catalog `[]` results.
   - Ran `python scripts/evaluate.py` confirming `P@10 = 1.0000`, `NDCG@10 = 0.9959`, zero-result log replay drop from `42.3%` to `4.0%`, and `3.22 ms` p50 / `10.96 ms` p95 latency on a synthetic ~20,000-SKU catalog.
   - Confirmed every parameter, boost/penalty constant, and CLI flag in `README.md` matches the final Python source files.
