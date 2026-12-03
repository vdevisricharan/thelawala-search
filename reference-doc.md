# TwoTheta Assignment - Problem Statement

## Thelawala Grocery Search – Problem Statement

**Company:** Two Theta  |  **Type:** Take-home  |  **Language:** Python 3.10+

## 1. Background

Thelawala is an online grocery store. Customers type short searches in the search box and expect to see the right products at the top.

Today the search does not work well. In the last few months of logs, **about 2,800 of 6,500 searches (43%) returned no results.** Customers search the way they talk:

- in English, Telugu and Hindi words (`paalu`, `kandi pappu`, `दूध`)
- with spelling mistakes (`panner`, `choclate`)
- with a brand (`godavari milk`)
- with a budget (`oil under 200`)
- with a pack size (`atta 5kg`)

The business also has its own rules: it sells its own brands, it cannot deliver out-of-stock items, and different teams want different things.

## 2. Your Task

Build a **search engine** for the Thelawala catalog. Given a customer query, return the **best 10 products, best first.** Also build a small app, a batch script, tests and short documentation.

**In one line:** turn what customers type into the products they actually want, while following the business rules.

## 3. Data You Are Given

### 3.1 `catalog.csv` – the products (about 1,100 rows)

| Column | Meaning |
| --- | --- |
| `sku_id` | Unique product id (for example `TW62123`, `MF65069`) |
| `name` | Product name. Casing and spelling are not consistent |
| `brand` | Brand name (for example Godavari Dairy, Deccan Gold, Thela Select) |
| `category` | One of 11 categories (Dairy & Eggs, Atta, Rice & Dal, Oils & Ghee, and so on) |
| `size` | Pack size as text (`1 kg`, `500 ml`, `20LTR`, `4 pcs`) |
| `price` | Price number. Check the unit for each supplier |
| `supplier` | `thela_direct`, `local_vendor` or `metro_feed` |
| `description` | Short text. Often empty |

### 3.2 `inventory.csv` – stock (about 1,070 rows)

| Column | Meaning |
| --- | --- |
| `sku_id` | Links to the catalog |
| `stock_qty` | Units in stock. 0 means out of stock |
| `status` | `active` or `discontinued` |
| `restock_eta` | Expected restock date. Only some rows have it |
| `updated_at` | Time of the stock update |

### 3.3 `search_log.jsonl` – past searches (about 6,500 lines)

One JSON object per search:

```json
{"ts": "2026-08-15T07:10:35+05:30", "session_id": "s_e7d2a0", "query": "curd",
 "results_count": 12,
 "events": [{"sku_id": "TW62910", "action": "click", "source": "search", "position": 7, "sponsored": false}]}
```

| Field | Meaning |
| --- | --- |
| `query` | What the customer typed |
| `results_count` | How many results the old search showed. 0 means it failed |
| `events` | What the customer did next |
| `action` | `click` or `add_to_cart` |
| `source` | `search` (from the results page) or `browse` (from browsing the catalog) |
| `position` | Place in the results list |
| `sponsored` | `true` if it was a paid placement |

### 3.4 Look closely at the data

The data is not clean. Before you build, check at least these:

- Do all suppliers use the same price unit?
- Are there products that should never be shown?
- Does every catalog product have a stock row?
- Are there products with the same name and size?
- Which log events can you trust as a sign of relevance?

What you find, and how you handle it, is part of your answer.

## 4. What You Must Build

### 4.1 Search engine

A function that takes a query and returns **at most 10 SKU ids, best first.**

```python
search("godavari milk")  # → ["TW...", "TW...", ...]   at most 10
```

It must run on your own computer, and a search should feel instant.

### 4.2 What the search must understand

| Customer types | Meaning | Expected behaviour |
| --- | --- | --- |
| `milk`, `rice`, `shampoo` | Plain product | Matching products, most likely type first. Plain milk before chocolate milk or milk powder |
| `paalu`, `kandi pappu`, `दूध`, `పెరుగు` | Local-language word | Same as the English product (milk, toor dal, curd) |
| `panner`, `MILK CHOCOLAATE` | Spelling mistake | Still finds paneer, chocolate milk |
| `godavari milk` | Brand + product | Products of that brand first |
| `oil under 200`, `ghee under 500` | Budget | Nothing above the budget |
| `atta 5kg`, `milk 1 litre` | Pack size | Closest pack sizes first |
| `cheap rice`, `cheapest milk` | Lowest price first | Matching products, cheapest first |
| `fish`, `phone recharge`, `xyz123random` | We do not sell this | Empty list, no error |
| empty or spaces | No query | Empty list, no error |

### 4.3 Business rules

These are real needs from different teams. Some conflict. **You decide, and you explain why.**

| # | Situation | What the teams want |
| --- | --- | --- |
| B1 | **Own brands vs customer's brand.** The business wants to promote its own brands (Thela Select, Thela Fresh). A customer may ask for another brand | Decide which one wins, and when |
| B2 | **Out-of-stock products.** Operations wants them hidden because they cannot be delivered. Category management wants them shown with the restock date | Decide how to show them |
| B3 | **Budget.** A customer says `oil under 200` | Decide if the budget is a rule or only a hint |
| B4 | **Pack size.** A customer says `atta 5kg` and there is no exact 5 kg pack | Decide how close is close enough |
| B5 | **Generic searches.** `milk` can match chocolate, milk powder and bakery items | Decide what the customer most likely wants |
| B6 | **Discontinued and unknown stock.** Some products are discontinued, or have no stock row | Decide what the customer should see |
| B7 | **Search history.** Logs show what customers clicked and added to cart. Some clicks are paid (sponsored) or come from browsing | Decide which signals you trust, and how much |

There is no single right answer. A clear choice with a good reason scores better than a choice with no reason.

### 4.4 Batch search

A command-line script that runs many searches at once.

- **Input:** a text file, one query per line.
- **Output:** a JSONL file, one line per query, in the same order.

```json
{"query": "milk", "results": ["SKU001", "SKU002"]}
{"query": "oil under 200", "results": ["SKU003", "SKU004"]}
```

Rules:

- Keep the original query text.
- At most 10 SKU ids, best first.
- Only real catalog SKU ids.
- An empty list when nothing matches.
- Each line is valid JSON.

### 4.5 Search app

A simple web page (Streamlit is fine) with:

- one search box
- results showing name, brand, category, size and price
- an **In stock / Out of stock** label, and the restock date when known

### 4.6 Tests

Automated tests (pytest) for the main behaviours: blank query, at most 10 results, brand, budget, local-language words, typos, stock order, discontinued products and the batch file.

### 4.7 Documents

- **README.md** – how to run it, how it works, **each business decision with its reason**, and what is still weak.
- **AI_USAGE.md** – which AI tools you used, for what, and what you checked yourself.

## 5. Growth

The catalog will grow from about 1,100 to **about 20,000 products.** Your design should still work. Build the index once, not on every search. Say in the README what you checked or would check.

## 6. Rules and Limits

- Use Python.
- Search must work **from the files you are given**, on your own computer.
- Show at most 10 results.
- Do not copy someone else's solution. You may use AI tools, but you must say how in `AI_USAGE.md`, and you must understand your own code.

## 7. How You Will Be Judged

| Area | What we look for |
| --- | --- |
| **Search quality** | The right products, in the right order, for every query type in section 4.2 |
| **Data care** | You found and handled the problems in the data (section 3.4) |
| **Business decisions** | Clear choices for B1–B7, each with a reason |
| **Engineering** | Clean, readable code, split into sensible files. Tests pass |
| **Batch and app** | Both run. Output format is exact |
| **Honesty** | README matches the code. AI use is stated. Weak points are listed |
| **Bonus** | Quality numbers such as Precision@10 on hand-checked queries. A test with 20,000 products |

## 8. What to Submit

- [ ]  GitHub repository link, with clear commits
- [ ]  Source code, app, batch script and tests
- [ ]  `requirements.txt`
- [ ]  `README.md` with run steps and decisions
- [ ]  `AI_USAGE.md`
- [ ]  A batch result file for a small query list

## 9. Questions to Think About While You Build

- Why can two products with the same name in the catalog hurt the results?
- If a customer types `paalu`, how does your code know it means milk?
- What should happen when two products match equally well?
- Which is worse: showing an unavailable product first, or hiding a product the customer wants?
- How do you know your search is better than before? What number can you show?

## 10. Example Queries to Test

`milk`, `rice`, `paalu`, `दूध`, `kandi pappu`, `munagakaya`, `panner`, `MILK CHOCOLAATE`, `godavari milk`, `deccan gold oil`, `oil under 200`, `ghee under 500`, `atta 5kg`, `cheap rice`, `eggplant`, `red lentils`, `fish`, `phone recharge`, `xyz123random`, and an empty query.