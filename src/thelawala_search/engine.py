from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz, process

from .data_loader import load_catalog_and_inventory
from .log_signals import extract_log_signals, normalize_query_key
from .query_parser import ParsedQuery, QueryParser


@dataclass(frozen=True)
class GenericIntentRule:
    preferred_category: str
    preferred_boost: float
    penalized_terms: tuple[str, ...]
    penalized_categories: tuple[str, ...]
    penalty: float


# B5: When customers type a broad product term without qualifiers, prioritize the
# primary grocery staple over flavoured/non-food/derivative variants.
GENERIC_INTENT_RULES: dict[str, GenericIntentRule] = {
    "milk": GenericIntentRule(
        preferred_category="dairy & eggs",
        preferred_boost=2.5,
        penalized_terms=("chocolate", "flavoured", "flavored", "powder", "buttermilk", "badam", "strawberry", "rusk"),
        penalized_categories=("bakery & snacks",),
        penalty=3.0,
    ),
    "oil": GenericIntentRule(
        preferred_category="oils & ghee",
        preferred_boost=2.2,
        penalized_terms=("hair", "face", "wash", "control", "body", "lotion"),
        penalized_categories=("personal care",),
        penalty=3.5,
    ),
    "atta": GenericIntentRule(
        preferred_category="atta, rice & dal",
        preferred_boost=2.2,
        penalized_terms=("noodles", "instant", "biscuits", "bread"),
        penalized_categories=("bakery & snacks",),
        penalty=3.5,
    ),
    "rice": GenericIntentRule(
        preferred_category="atta, rice & dal",
        preferred_boost=2.0,
        penalized_terms=("flour", "bran", "oil", "cereal", "idli", "poha"),
        penalized_categories=("oils & ghee", "baby care"),
        penalty=3.5,
    ),
    "onion": GenericIntentRule(
        preferred_category="fruits & vegetables",
        preferred_boost=2.2,
        penalized_terms=("chips", "cream", "namkeen", "masala"),
        penalized_categories=("bakery & snacks",),
        penalty=3.5,
    ),
    "tomato": GenericIntentRule(
        preferred_category="fruits & vegetables",
        preferred_boost=2.2,
        penalized_terms=("ketchup", "sauce", "chips", "soup", "tangy"),
        penalized_categories=("bakery & snacks", "packaged foods"),
        penalty=3.2,
    ),
    "lemon": GenericIntentRule(
        preferred_category="fruits & vegetables",
        preferred_boost=2.2,
        penalized_terms=("tea", "premix", "dishwash", "soap", "cleaner", "liquid", "bar"),
        penalized_categories=("beverages", "household", "personal care"),
        penalty=3.5,
    ),
    "mango": GenericIntentRule(
        preferred_category="fruits & vegetables",
        preferred_boost=2.2,
        penalized_terms=("pickle", "yogurt", "drink", "juice", "ice", "cream"),
        penalized_categories=("dairy & eggs", "bakery & snacks", "masala & spices"),
        penalty=3.0,
    ),
    "garlic": GenericIntentRule(
        preferred_category="fruits & vegetables",
        preferred_boost=2.2,
        penalized_terms=("pickle", "paste", "powder"),
        penalized_categories=("masala & spices",),
        penalty=3.2,
    ),
    "ginger": GenericIntentRule(
        preferred_category="fruits & vegetables",
        preferred_boost=2.2,
        penalized_terms=("tea", "pickle", "paste", "powder"),
        penalized_categories=("beverages", "masala & spices"),
        penalty=3.2,
    ),
    "coconut": GenericIntentRule(
        preferred_category="fruits & vegetables",
        preferred_boost=2.2,
        penalized_terms=("oil", "water", "hair", "biscuits", "cookies"),
        penalized_categories=("oils & ghee", "personal care", "beverages", "bakery & snacks"),
        penalty=3.5,
    ),
}


class ThelawalaSearchEngine:
    """Local hybrid grocery search: postings-based BM25 + query parsing + fuzzy/log signals."""

    def __init__(
        self,
        catalog_path: str | Path = "data/catalog.csv",
        inventory_path: str | Path = "data/inventory.csv",
        log_path: str | Path = "data/search_log.jsonl",
    ) -> None:
        self.catalog_path = Path(catalog_path)
        self.inventory_path = Path(inventory_path)
        self.log_path = Path(log_path)
        self.reload()

    def reload(self) -> None:
        self.df = load_catalog_and_inventory(self.catalog_path, self.inventory_path)
        valid_skus = set(self.df["sku_id"].astype(str))
        self.global_pop, self.query_affinity, self.learned_expansions = extract_log_signals(
            self.log_path, valid_skus
        )
        self._build_bm25_index()

        vocabulary: set[str] = set()
        for column in ("clean_name", "clean_brand", "clean_category", "clean_desc"):
            for value in self.df[column].tolist():
                vocabulary.update(token for token in value.split() if len(token) >= 3 and not token.isdigit())
        brands = set(self.df["clean_brand"].unique())
        self.parser = QueryParser(known_brands=brands, vocabulary=vocabulary)

    def _build_bm25_index(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.n_docs = len(self.df)
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self._name_brand_postings: dict[str, list[int]] = defaultdict(list)
        self._category_postings: dict[str, list[int]] = defaultdict(list)
        self._sku_to_idx: dict[str, int] = {}

        if not self.n_docs:
            self.avgdl = 1.0
            self.doc_lengths: list[int] = []
            self.idf: dict[str, float] = {}
            self._name_vocab: list[str] = []
            return

        # Pre-extract column arrays so search never pays DataFrame/itertuples overhead.
        self._sku_ids = self.df["sku_id"].astype(str).tolist()
        self._names = self.df["name"].tolist()
        self._brands = self.df["brand"].tolist()
        self._categories = self.df["category"].tolist()
        self._sizes = self.df["size"].tolist()
        self._prices = [float(p) for p in self.df["effective_price"].tolist()]
        self._raw_prices = [float(p) for p in self.df["price"].tolist()]
        self._suppliers = self.df["supplier"].tolist()
        self._in_stock = [bool(v) for v in self.df["in_stock"].tolist()]
        self._stock_qty = [int(v) for v in self.df["stock_qty"].tolist()]
        self._restock_eta = [str(v or "") for v in self.df["restock_eta"].tolist()]
        self._size_vals = self.df["size_val"].tolist()
        self._size_units = self.df["size_unit"].tolist()
        self._clean_names = self.df["clean_name"].tolist()
        self._clean_brands = self.df["clean_brand"].tolist()
        self._clean_categories = self.df["clean_category"].tolist()
        self._clean_descs = self.df["clean_desc"].tolist()
        self._variant_keys = self.df["variant_key"].tolist()
        self._is_private_label = [bool(v) for v in self.df["is_private_label"].tolist()]

        self._name_token_sets: list[set[str]] = []
        self._name_brand_token_sets: list[set[str]] = []
        self._category_token_sets: list[set[str]] = []

        doc_lengths: list[int] = []
        document_frequency: Counter[str] = Counter()
        name_vocab_set: set[str] = set()

        for idx in range(self.n_docs):
            self._sku_to_idx[self._sku_ids[idx]] = idx
            name_tokens = self._clean_names[idx].split()
            brand_tokens = self._clean_brands[idx].split()
            cat_tokens = self._clean_categories[idx].split()
            desc_tokens = self._clean_descs[idx].split()

            name_set = set(name_tokens)
            nb_set = name_set | set(brand_tokens)
            cat_set = set(cat_tokens)
            self._name_token_sets.append(name_set)
            self._name_brand_token_sets.append(nb_set)
            self._category_token_sets.append(cat_set)

            for tok in nb_set:
                self._name_brand_postings[tok].append(idx)
                if len(tok) >= 3 and not tok.isdigit():
                    name_vocab_set.add(tok)
            for tok in cat_set:
                self._category_postings[tok].append(idx)

            weighted_tokens = name_tokens * 3 + brand_tokens * 2 + cat_tokens + desc_tokens
            doc_lengths.append(len(weighted_tokens))
            term_counts = Counter(weighted_tokens)
            document_frequency.update(term_counts.keys())
            for token, frequency in term_counts.items():
                self.postings[token].append((idx, frequency))

        self.doc_lengths = doc_lengths
        self.avgdl = (sum(doc_lengths) / self.n_docs) or 1.0
        self.idf = {
            token: math.log(1.0 + (self.n_docs - frequency + 0.5) / (frequency + 0.5))
            for token, frequency in document_frequency.items()
        }
        self._name_vocab = sorted(word for word in name_vocab_set if len(word) >= 4 and word.isascii())

    def _score_bm25_candidates(self, tokens: list[str], candidate_set: set[int]) -> dict[int, float]:
        """Score only candidate doc indices via sparse postings lookups."""
        scores: dict[int, float] = defaultdict(float)
        if not candidate_set:
            return scores
        for token in set(tokens):
            postings = self.postings.get(token)
            if not postings:
                continue
            idf = self.idf[token]
            for doc_idx, frequency in postings:
                if doc_idx not in candidate_set:
                    continue
                length = self.doc_lengths[doc_idx]
                denom = frequency + self.k1 * (1.0 - self.b + self.b * length / self.avgdl)
                scores[doc_idx] += idf * frequency * (self.k1 + 1.0) / denom
        return scores

    def _gather_candidates(
        self,
        parsed: ParsedQuery,
        non_brand_tokens: list[str],
        learned_skus: set[str],
    ) -> tuple[set[int], dict[int, float], dict[int, set[str]], bool]:
        """Collect candidate doc indices via postings, vocab-level fuzzy expansion, and log recovery."""
        candidates: set[int] = set()
        fuzzy_bonuses: dict[int, float] = defaultdict(float)
        fuzzy_matched_query_tokens: dict[int, set[str]] = defaultdict(set)
        allow_category_only = False

        for tok in parsed.tokens:
            candidates.update(self._name_brand_postings.get(tok, ()))

        # Vocab-level fuzzy expansion (constant in vocab size, never O(N) over catalog rows).
        if non_brand_tokens:
            nb_hits_any = any(self._name_brand_postings.get(tok) for tok in non_brand_tokens)
            if not nb_hits_any:
                for tok in non_brand_tokens:
                    cat_hits = self._category_postings.get(tok)
                    if cat_hits:
                        candidates.update(cat_hits)
                        allow_category_only = True

                for tok in non_brand_tokens:
                    if len(tok) < 4 or not tok.isascii() or any(c.isdigit() for c in tok):
                        continue
                    cutoff = 88 if len(tok) <= 4 else 84
                    matches = process.extract(
                        tok, self._name_vocab, scorer=fuzz.ratio, score_cutoff=cutoff, limit=3
                    )
                    for matched_tok, sim, _ in matches:
                        bonus = (sim - 78.0) * 0.08
                        for idx in self._name_brand_postings.get(matched_tok, ()):
                            candidates.add(idx)
                            fuzzy_matched_query_tokens[idx].add(tok)
                            if bonus > fuzzy_bonuses[idx]:
                                fuzzy_bonuses[idx] = bonus

        if not candidates and learned_skus:
            for sku in learned_skus:
                idx = self._sku_to_idx.get(sku)
                if idx is not None:
                    candidates.add(idx)

        return candidates, fuzzy_bonuses, fuzzy_matched_query_tokens, allow_category_only

    @staticmethod
    def _generic_intent_adjustment(
        idx_name: str,
        idx_cat: str,
        non_brand_tokens: list[str],
        query_tokens: set[str],
        is_flavor_or_sweet_milk: bool,
    ) -> tuple[float, bool]:
        """Apply B5 generic-product prioritization and report if candidate is a penalized variant."""
        delta = 0.0
        penalized = False
        for trigger, rule in GENERIC_INTENT_RULES.items():
            if trigger not in non_brand_tokens:
                continue
            if trigger == "milk" and is_flavor_or_sweet_milk:
                continue
            if any(term in query_tokens for term in rule.penalized_terms):
                continue

            is_penalized_term = any(term in idx_name for term in rule.penalized_terms)
            is_penalized_cat = idx_cat in rule.penalized_categories
            if is_penalized_term or is_penalized_cat:
                delta -= rule.penalty
                penalized = True
            elif idx_cat == rule.preferred_category:
                delta += rule.preferred_boost
        return delta, penalized

    def search_with_details(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        if not str(query or "").strip() or self.n_docs == 0:
            return []
        limit = max(0, min(int(limit), 10))
        if limit == 0:
            return []

        parsed: ParsedQuery = self.parser.parse(query)
        if not parsed.tokens:
            return []

        original_key = normalize_query_key(query)
        expanded_key = normalize_query_key(parsed.expanded_query)
        brand_token_set = set(parsed.explicit_brand.split()) if parsed.explicit_brand else set()

        non_brand_tokens = [tok for tok in parsed.tokens if tok not in brand_token_set]
        content_tokens = non_brand_tokens if non_brand_tokens else list(parsed.tokens)

        learned = self.learned_expansions.get(original_key, set()) | self.learned_expansions.get(expanded_key, set())
        affinity = self.query_affinity.get(original_key, self.query_affinity.get(expanded_key, {}))

        candidate_indices, fuzzy_bonuses, fuzzy_matched_tokens, allow_category_only = self._gather_candidates(
            parsed, non_brand_tokens, learned
        )
        if not candidate_indices:
            return []

        # Filter by price budget early before scoring.
        filtered_indices: set[int] = set()
        for idx in candidate_indices:
            price = self._prices[idx]
            if parsed.max_price is not None and price > parsed.max_price:
                continue
            if parsed.min_price is not None and price < parsed.min_price:
                continue
            filtered_indices.add(idx)
        if not filtered_indices:
            return []

        # Require name+brand hits for product tokens unless the query only matches a category.
        hit_counts: dict[int, int] = {}
        max_hits = 0
        if non_brand_tokens:
            for idx in filtered_indices:
                nb_set = self._name_brand_token_sets[idx]
                matched = {tok for tok in non_brand_tokens if tok in nb_set}
                matched.update(fuzzy_matched_tokens.get(idx, set()))
                hits = len(matched)
                if hits == 0 and allow_category_only:
                    cat_set = self._category_token_sets[idx]
                    hits = sum(tok in cat_set for tok in non_brand_tokens)
                hit_counts[idx] = hits
                if hits > max_hits:
                    max_hits = hits

            # If at least one candidate matches all non-brand product tokens (e.g. "masoor dal",
            # "detergent powder"), drop partial single-word false positives like "Tea Powder".
            require_all = len(non_brand_tokens) >= 2 and max_hits == len(non_brand_tokens)
            kept: set[int] = set()
            for idx in filtered_indices:
                hits = hit_counts[idx]
                if require_all and hits < max_hits:
                    continue
                if hits == 0 and self._sku_ids[idx] not in learned:
                    continue
                if len(non_brand_tokens) >= 2 and hits < len(non_brand_tokens) and fuzzy_bonuses.get(idx, 0.0) > 0.0:
                    continue
                kept.add(idx)
            filtered_indices = kept
            if not filtered_indices:
                return []

        content_scores = self._score_bm25_candidates(content_tokens, filtered_indices)
        full_scores = (
            self._score_bm25_candidates(parsed.tokens, filtered_indices)
            if content_tokens != parsed.tokens
            else content_scores
        )

        query_token_set = set(parsed.tokens)
        phrase = " ".join(non_brand_tokens)
        scored_candidates: list[tuple[int, int, float, float, str, dict[str, Any]]] = []

        for idx in filtered_indices:
            sku_id = self._sku_ids[idx]
            base = max(content_scores.get(idx, 0.0), 0.75 * full_scores.get(idx, 0.0))
            fuzzy_bonus = fuzzy_bonuses.get(idx, 0.0)
            recovered = sku_id in learned
            if base <= 0.0 and fuzzy_bonus <= 0.0 and not recovered:
                continue

            if non_brand_tokens:
                hits = hit_counts.get(idx, 0)
                coverage = hits / len(non_brand_tokens)
            else:
                coverage = 1.0

            score = base + fuzzy_bonus + (1.5 if recovered and base <= 0.0 else 0.35 if recovered else 0.0)
            name = self._clean_names[idx]
            brand = self._clean_brands[idx]
            cat = self._categories[idx].lower()

            if non_brand_tokens:
                score *= 0.65 + 0.55 * coverage
                if len(phrase) >= 3 and phrase in name:
                    score += 1.2

            intent_delta, is_penalized = self._generic_intent_adjustment(
                name, cat, non_brand_tokens, query_token_set, parsed.is_flavor_or_sweet_milk
            )
            score += intent_delta

            if parsed.explicit_brand:
                score += 4.0 if brand == parsed.explicit_brand else -2.0
            elif self._is_private_label[idx]:
                score += 0.35

            size_val = self._size_vals[idx]
            size_unit = self._size_units[idx]
            if parsed.target_size_val is not None and parsed.target_size_unit == size_unit and size_val is not None:
                rel_diff = abs(float(size_val) - parsed.target_size_val) / max(parsed.target_size_val, 1.0)
                if rel_diff <= 0.05:
                    score += 2.0
                elif rel_diff <= 0.25:
                    score += 0.7

            score += 1.0 * affinity.get(sku_id, 0.0)
            score += 0.25 * self.global_pop.get(sku_id, 0.0)

            price = self._prices[idx]
            if parsed.sort_by_price_asc:
                score += max(0.0, 1.5 - price / 200.0)
            if score <= 0.0:
                continue

            in_stock = self._in_stock[idx]
            stock_tier = 1 if in_stock else 0
            primary_tier = 0 if is_penalized else 1
            metadata = {
                "sku_id": sku_id,
                "name": self._names[idx],
                "brand": self._brands[idx],
                "category": self._categories[idx],
                "size": self._sizes[idx],
                "price": price,
                "raw_price": self._raw_prices[idx],
                "supplier": self._suppliers[idx],
                "in_stock": in_stock,
                "stock_qty": self._stock_qty[idx],
                "restock_eta": self._restock_eta[idx] or None,
                "score": round(score, 4),
            }
            scored_candidates.append((stock_tier, primary_tier, score, price, self._variant_keys[idx], metadata))

        if parsed.sort_by_price_asc:
            scored_candidates.sort(key=lambda item: (-item[0], -item[1], item[3], -item[2]))
        else:
            scored_candidates.sort(key=lambda item: (-item[0], -item[2], item[3]))

        # Collapse duplicate/typo-variant SKUs (same brand, base product, and pack size)
        # while keeping the highest-ranked representation up to `limit`.
        results: list[dict[str, Any]] = []
        seen_variants: set[str] = set()
        for _, _, _, _, variant_key, metadata in scored_candidates:
            if variant_key in seen_variants:
                continue
            seen_variants.add(variant_key)
            results.append(metadata)
            if len(results) >= limit:
                break
        return results

    def search(self, query: str, limit: int = 10) -> list[str]:
        return [item["sku_id"] for item in self.search_with_details(query, limit=limit)]
