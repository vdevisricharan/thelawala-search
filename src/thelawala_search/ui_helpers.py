from __future__ import annotations

import html
import re
from typing import Any

import pandas as pd

from .query_parser import ParsedQuery

PRIVATE_LABEL_BRANDS = frozenset({"thela select", "thela fresh"})

DELIVERY_ZONES = (
    ("Home · Banjara Hills, Hyderabad", "10 mins", "Road No. 12, 500034"),
    ("Work · Madhapur HITEC City", "11 mins", "Cyber Towers, 500081"),
    ("Gachibowli · Financial District", "12 mins", "Nanakramguda, 500032"),
    ("Jubilee Hills · Checkpost", "9 mins", "Road No. 36, 500033"),
)

TRENDING_SEARCHES: tuple[tuple[str, str], ...] = (
    ("milk", "Staples"),
    ("paalu", "Telugu"),
    ("oil under 200", "Budget"),
    ("kandi pappu", "Pulses"),
    ("godavari milk", "Brand"),
    ("panner", "Typo fix"),
    ("apple under 250", "Produce"),
    ("atta 5kg", "Pack size"),
    ("cheap rice", "Lowest price"),
    ("munagakaya", "Stock ETA"),
)

CATEGORY_META: dict[str, dict[str, str]] = {
    "Fruits & Vegetables": {
        "bg": "#EAF8F0",
        "accent": "#15803D",
        "soft": "#DCFCE7",
        "icon": ":material/nutrition:",
        "subtitle": "Farm-fresh produce",
    },
    "Dairy & Eggs": {
        "bg": "#EFF6FF",
        "accent": "#1D4ED8",
        "soft": "#DBEAFE",
        "icon": ":material/egg_alt:",
        "subtitle": "Milk, curd, paneer & eggs",
    },
    "Atta, Rice & Dal": {
        "bg": "#FEF7E6",
        "accent": "#B45309",
        "soft": "#FEF3C7",
        "icon": ":material/grain:",
        "subtitle": "Everyday pantry staples",
    },
    "Oils & Ghee": {
        "bg": "#FFF3E6",
        "accent": "#C2410C",
        "soft": "#FFEDD5",
        "icon": ":material/water_drop:",
        "subtitle": "Cold-pressed & cow ghee",
    },
    "Masala & Spices": {
        "bg": "#FEF2F2",
        "accent": "#B91C1C",
        "soft": "#FEE2E2",
        "icon": ":material/local_fire_department:",
        "subtitle": "Whole spices & pickles",
    },
    "Bakery & Snacks": {
        "bg": "#FDF2F8",
        "accent": "#9D174D",
        "soft": "#FCE7F3",
        "icon": ":material/bakery_dining:",
        "subtitle": "Breads, biscuits & treats",
    },
    "Beverages": {
        "bg": "#ECFEFF",
        "accent": "#0E7490",
        "soft": "#CFFAFE",
        "icon": ":material/local_cafe:",
        "subtitle": "Tea, coffee & cold drinks",
    },
    "Frozen": {
        "bg": "#F0F9FF",
        "accent": "#0369A1",
        "soft": "#E0F2FE",
        "icon": ":material/ac_unit:",
        "subtitle": "Ice creams & parottas",
    },
    "Personal Care": {
        "bg": "#F5F3FF",
        "accent": "#6D28D9",
        "soft": "#EDE9FE",
        "icon": ":material/spa:",
        "subtitle": "Bath, hair & skin essentials",
    },
    "Household": {
        "bg": "#F1F5F9",
        "accent": "#334155",
        "soft": "#E2E8F0",
        "icon": ":material/cleaning_services:",
        "subtitle": "Cleaners, detergent & puja",
    },
    "Baby Care": {
        "bg": "#FFF1F2",
        "accent": "#BE123C",
        "soft": "#FFE4E6",
        "icon": ":material/child_care:",
        "subtitle": "Diapers, cereals & wipes",
    },
}

DEFAULT_CATEGORY_STYLE = {
    "bg": "#F3F4F6",
    "accent": "#374151",
    "soft": "#E5E7EB",
    "icon": ":material/shopping_bag:",
    "subtitle": "Everyday essentials",
}


def format_rupees(value: float) -> str:
    """Format an amount in Indian rupees cleanly."""
    amount = float(value)
    if amount.is_integer():
        return f"₹{int(amount):,}"
    return f"₹{amount:,.2f}"


def format_display_name(name: str) -> str:
    """Normalize ALL-CAPS feed titles without altering mixed-case names."""
    cleaned = " ".join(str(name or "").split())
    if not cleaned:
        return ""
    if cleaned.isupper():
        words = []
        for token in cleaned.split():
            if re.fullmatch(r"\d+(?:KG|G|GM|LTR|L|ML|PCS|NOS)", token):
                words.append(token.lower() if token.endswith(("G", "ML")) else token)
            elif token in {"XL", "XXL", "L", "S", "M"}:
                words.append(token)
            else:
                words.append(token.capitalize())
        return " ".join(words)
    return cleaned


def is_private_label_brand(brand: str) -> bool:
    return str(brand or "").strip().lower() in PRIVATE_LABEL_BRANDS


def format_pack_size(size_val: float | None, size_unit: str | None) -> str | None:
    if size_val is None or not size_unit:
        return None
    if size_unit == "g" and size_val >= 1000 and size_val % 1000 == 0:
        return f"{int(size_val // 1000)} kg"
    if size_unit == "ml" and size_val >= 1000 and size_val % 1000 == 0:
        return f"{int(size_val // 1000)} L"
    return f"{size_val:g} {size_unit}"


def build_catalog_lookups(df: pd.DataFrame) -> tuple[dict[str, str], dict[str, int]]:
    """Precompute SKU description lookup and category SKU counts."""
    descriptions = dict(zip(df["sku_id"].astype(str), df["description"].fillna("").astype(str)))
    counts = {str(k): int(v) for k, v in df["category"].value_counts().to_dict().items()}
    return descriptions, counts


def get_category_items(df: pd.DataFrame, category: str, limit: int = 24) -> list[dict[str, Any]]:
    """Return deduplicated deliverable items in a category, in-stock first."""
    subset = df[df["category"] == category]
    if subset.empty:
        return []

    ordered = subset.sort_values(
        by=["in_stock", "is_private_label", "effective_price", "name"],
        ascending=[False, False, True, True],
    )
    items: list[dict[str, Any]] = []
    seen_variants: set[str] = set()
    for row in ordered.itertuples(index=False):
        variant_key = str(row.variant_key)
        if variant_key in seen_variants:
            continue
        seen_variants.add(variant_key)
        items.append(
            {
                "sku_id": str(row.sku_id),
                "name": str(row.name),
                "brand": str(row.brand),
                "category": str(row.category),
                "size": str(row.size),
                "price": float(row.effective_price),
                "raw_price": float(row.price),
                "supplier": str(row.supplier),
                "in_stock": bool(row.in_stock),
                "stock_qty": int(row.stock_qty),
                "restock_eta": str(row.restock_eta) or None,
                "score": 0.0,
            }
        )
        if len(items) >= limit:
            break
    return items


def filter_and_sort_results(
    results: list[dict[str, Any]],
    *,
    in_stock_only: bool = False,
    own_brand_only: bool = False,
    category: str | None = None,
    sort_mode: str = "Best match",
) -> list[dict[str, Any]]:
    """Apply optional storefront filters and sorting while preserving default engine ranking."""
    filtered = list(results)
    if in_stock_only:
        filtered = [item for item in filtered if item["in_stock"]]
    if own_brand_only:
        filtered = [item for item in filtered if is_private_label_brand(item["brand"])]
    if category and category != "All":
        filtered = [item for item in filtered if item["category"] == category]

    if sort_mode in {"Price: Low to high", "Price ↑"}:
        filtered.sort(key=lambda item: (not item["in_stock"], float(item["price"])))
    elif sort_mode in {"Price: High to low", "Price ↓"}:
        filtered.sort(key=lambda item: (not item["in_stock"], -float(item["price"])))
    return filtered


def summarize_parsed_constraints(parsed: ParsedQuery) -> list[tuple[str, str]]:
    """Build user-friendly interpretation badges from a ParsedQuery."""
    chips: list[tuple[str, str]] = []
    if parsed.expanded_query and parsed.expanded_query != parsed.normalized_query:
        chips.append((f"Interpreted: {parsed.expanded_query}", "green"))
    if parsed.explicit_brand:
        chips.append((f"Brand: {parsed.explicit_brand.title()}", "orange"))
    if parsed.min_price is not None and parsed.max_price is not None:
        chips.append((f"₹{parsed.min_price:g}–₹{parsed.max_price:g}", "blue"))
    elif parsed.max_price is not None:
        chips.append((f"Under ₹{parsed.max_price:g}", "blue"))
    elif parsed.min_price is not None:
        chips.append((f"Above ₹{parsed.min_price:g}", "blue"))
    pack_label = format_pack_size(parsed.target_size_val, parsed.target_size_unit)
    if pack_label:
        chips.append((f"Pack: {pack_label}", "violet"))
    if parsed.sort_by_price_asc:
        chips.append(("Cheapest first", "orange"))
    return chips


def cart_summary(cart: dict[str, dict[str, Any]]) -> tuple[int, float]:
    """Return total item count and subtotal in rupees."""
    total_qty = sum(entry["qty"] for entry in cart.values())
    subtotal = sum(float(entry["item"]["price"]) * int(entry["qty"]) for entry in cart.values())
    return total_qty, round(subtotal, 2)


def _motif_shapes(name_lower: str, category: str, accent: str) -> str:
    """Return crisp vector illustration shapes matched to product keywords or category."""
    if "powder" in name_lower and "milk" in name_lower:
        return (
            f'<rect x="108" y="48" width="64" height="90" rx="12" fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
            f'<rect x="104" y="40" width="72" height="14" rx="6" fill="{accent}"/>'
            f'<circle cx="140" cy="94" r="18" fill="{accent}" opacity="0.18"/>'
            f'<circle cx="140" cy="94" r="8" fill="{accent}"/>'
        )
    if any(k in name_lower for k in ("milk", "buttermilk", "curd", "lassi")):
        badge_fill = "#F59E0B" if "full cream" in name_lower else "#6366F1" if "buffalo" in name_lower else accent
        return (
            f'<rect x="114" y="42" width="52" height="96" rx="10" fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
            f'<path d="M122 42 L130 26 H150 L158 42 Z" fill="{badge_fill}" opacity="0.9"/>'
            f'<rect x="122" y="72" width="36" height="36" rx="6" fill="{badge_fill}" opacity="0.18"/>'
            f'<circle cx="140" cy="90" r="10" fill="{badge_fill}" opacity="0.88"/>'
        )
    if any(k in name_lower for k in ("paneer", "butter", "cheese", "khoa")):
        return (
            f'<rect x="92" y="64" width="96" height="58" rx="12" fill="#FFFBEB" stroke="{accent}" stroke-width="4"/>'
            f'<path d="M106 80 H174 M106 96 H158" stroke="{accent}" stroke-width="4" stroke-linecap="round" opacity="0.45"/>'
            f'<circle cx="164" cy="76" r="6" fill="{accent}"/>'
        )
    if "egg" in name_lower:
        return (
            f'<ellipse cx="116" cy="92" rx="20" ry="26" fill="#FEF3C7" stroke="{accent}" stroke-width="3.5"/>'
            f'<ellipse cx="144" cy="84" rx="20" ry="26" fill="#FFFFFF" stroke="{accent}" stroke-width="3.5"/>'
            f'<ellipse cx="168" cy="94" rx="20" ry="26" fill="#FDE68A" stroke="{accent}" stroke-width="3.5"/>'
        )
    if any(k in name_lower for k in ("oil", "ghee")) or category == "Oils & Ghee":
        return (
            f'<path d="M118 52 H162 L172 76 V132 C172 138 167 142 161 142 H119 C113 142 108 138 108 132 V76 Z" '
            f'fill="#FFFBEB" stroke="{accent}" stroke-width="4"/>'
            f'<rect x="128" y="34" width="24" height="16" rx="4" fill="{accent}"/>'
            f'<path d="M140 84 C140 84 154 100 154 109 A14 14 0 1 1 126 109 C126 100 140 84 140 84 Z" '
            f'fill="{accent}" opacity="0.8"/>'
        )
    if any(k in name_lower for k in ("apple", "mango", "banana", "tomato", "lemon", "coconut", "onion", "potato", "brinjal", "chilli", "ginger", "garlic", "leaves", "spinach", "peas", "cucumber", "drumstick", "gourd", "lady finger")) or category == "Fruits & Vegetables":
        if "banana" in name_lower:
            return (
                f'<path d="M96 116 C118 128 164 114 176 62 C180 48 168 44 162 56 C150 90 120 104 96 104 Z" '
                f'fill="#FACC15" stroke="#A16207" stroke-width="3.5"/>'
                f'<path d="M110 126 C132 134 172 118 184 74" stroke="#A16207" stroke-width="3.5" fill="none" stroke-linecap="round"/>'
            )
        if "coconut" in name_lower:
            return (
                f'<circle cx="140" cy="94" r="36" fill="#78350F" stroke="{accent}" stroke-width="4"/>'
                f'<circle cx="140" cy="94" r="24" fill="#ECFDF5"/>'
                f'<circle cx="140" cy="94" r="14" fill="#FFFFFF"/>'
            )
        if "lemon" in name_lower:
            return (
                f'<ellipse cx="140" cy="94" rx="34" ry="27" fill="#FDE047" stroke="#15803D" stroke-width="3.5"/>'
                f'<path d="M158 68 C166 56 178 58 176 70 C172 78 162 76 158 68 Z" fill="#22C55E"/>'
            )
        if "mango" in name_lower:
            return (
                f'<path d="M112 96 C106 66 134 48 162 60 C178 68 178 102 156 122 C136 138 116 124 112 96 Z" '
                f'fill="#FBBF24" stroke="#B45309" stroke-width="3.5"/>'
                f'<path d="M148 56 C154 44 166 42 172 50 C164 58 156 60 148 56 Z" fill="#16A34A"/>'
            )
        if "brinjal" in name_lower:
            return (
                f'<ellipse cx="140" cy="98" rx="28" ry="36" fill="#7E22CE" stroke="#581C87" stroke-width="3.5"/>'
                f'<path d="M124 68 C134 52 146 52 156 68 L140 60 Z" fill="#16A34A"/>'
            )
        if "onion" in name_lower:
            return (
                f'<circle cx="140" cy="100" r="32" fill="#E9D5FF" stroke="#9333EA" stroke-width="3.5"/>'
                f'<path d="M140 68 C140 54 146 44 140 38 C134 44 140 54 140 68 Z" stroke="#16A34A" stroke-width="4" fill="none"/>'
            )
        if any(k in name_lower for k in ("potato", "ginger", "garlic")):
            return (
                f'<ellipse cx="136" cy="96" rx="34" ry="24" fill="#FDE68A" stroke="#92400E" stroke-width="3.5"/>'
                f'<circle cx="122" cy="92" r="3" fill="#92400E" opacity="0.5"/>'
                f'<circle cx="148" cy="102" r="3" fill="#92400E" opacity="0.5"/>'
            )
        if any(k in name_lower for k in ("drumstick", "lady finger", "chilli", "cucumber", "gourd", "spinach", "leaves", "peas")):
            return (
                f'<path d="M98 120 C114 96 146 64 182 48" stroke="#16A34A" stroke-width="11" stroke-linecap="round" fill="none"/>'
                f'<path d="M112 132 C130 108 158 78 190 62" stroke="#22C55E" stroke-width="9" stroke-linecap="round" fill="none"/>'
                f'<circle cx="124" cy="108" r="5" fill="#DCFCE7"/>'
            )
        return (
            f'<circle cx="140" cy="96" r="34" fill="#EF4444" opacity="0.88" stroke="{accent}" stroke-width="3.5"/>'
            f'<path d="M140 62 C142 48 154 44 162 50 C154 58 146 62 140 62 Z" fill="#16A34A"/>'
            f'<circle cx="128" cy="84" r="7" fill="#FFFFFF" opacity="0.45"/>'
        )
    if any(k in name_lower for k in ("rice", "atta", "dal", "besan", "rava", "poha", "maida", "jaggery", "sugar", "salt")) or category == "Atta, Rice & Dal":
        return (
            f'<path d="M104 54 H176 L184 132 C184 139 178 144 171 144 H109 C102 144 96 139 96 132 Z" '
            f'fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
            f'<path d="M114 54 C118 40 162 40 166 54" fill="{accent}" opacity="0.25" stroke="{accent}" stroke-width="3.5"/>'
            f'<circle cx="140" cy="96" r="18" fill="{accent}" opacity="0.2"/>'
            f'<path d="M132 96 L140 84 L148 96 L140 108 Z" fill="{accent}" opacity="0.85"/>'
        )
    if category == "Masala & Spices":
        return (
            f'<rect x="110" y="54" width="60" height="84" rx="12" fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
            f'<rect x="118" y="38" width="44" height="16" rx="5" fill="{accent}"/>'
            f'<rect x="120" y="76" width="40" height="36" rx="6" fill="#FEE2E2"/>'
            f'<circle cx="140" cy="94" r="10" fill="{accent}" opacity="0.85"/>'
        )
    if any(k in name_lower for k in ("tea", "coffee", "cola", "water", "drink", "juice")) or category == "Beverages":
        return (
            f'<path d="M112 66 H166 L158 128 C157 135 151 140 144 140 H134 C127 140 121 135 120 128 Z" '
            f'fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
            f'<path d="M166 78 H176 C183 78 186 98 174 104 H162" fill="none" stroke="{accent}" stroke-width="4"/>'
            f'<path d="M128 48 Q132 38 128 30 M142 46 Q146 36 142 28 M154 48 Q158 38 154 30" '
            f'stroke="{accent}" stroke-width="3" fill="none" stroke-linecap="round" opacity="0.7"/>'
        )
    if category == "Bakery & Snacks":
        return (
            f'<rect x="96" y="64" width="88" height="64" rx="18" fill="#FFFBEB" stroke="{accent}" stroke-width="4"/>'
            f'<circle cx="122" cy="90" r="6" fill="{accent}" opacity="0.75"/>'
            f'<circle cx="152" cy="84" r="5" fill="{accent}" opacity="0.75"/>'
            f'<circle cx="140" cy="108" r="6" fill="{accent}" opacity="0.75"/>'
        )
    if category == "Frozen":
        return (
            f'<rect x="104" y="64" width="72" height="68" rx="14" fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
            f'<rect x="98" y="54" width="84" height="16" rx="8" fill="{accent}" opacity="0.85"/>'
            f'<path d="M140 82 V118 M124 91 L156 109 M156 91 L124 109" stroke="{accent}" stroke-width="3.5" stroke-linecap="round"/>'
        )
    if category == "Personal Care":
        return (
            f'<rect x="116" y="58" width="48" height="82" rx="14" fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
            f'<path d="M140 34 V58 M128 34 H156" stroke="{accent}" stroke-width="4" stroke-linecap="round"/>'
            f'<circle cx="140" cy="98" r="14" fill="{accent}" opacity="0.22"/>'
        )
    if category == "Household":
        return (
            f'<path d="M114 62 H166 L174 136 H106 Z" fill="#FFFFFF" stroke="{accent}" stroke-width="4" stroke-linejoin="round"/>'
            f'<rect x="128" y="42" width="24" height="20" rx="5" fill="{accent}"/>'
            f'<circle cx="140" cy="98" r="15" fill="{accent}" opacity="0.2"/>'
        )
    if category == "Baby Care":
        return (
            f'<rect x="116" y="56" width="48" height="82" rx="16" fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
            f'<path d="M126 56 C126 42 154 42 154 56" fill="#FDE68A" stroke="{accent}" stroke-width="3.5"/>'
            f'<circle cx="140" cy="98" r="12" fill="{accent}" opacity="0.24"/>'
        )
    return (
        f'<rect x="108" y="56" width="64" height="80" rx="14" fill="#FFFFFF" stroke="{accent}" stroke-width="4"/>'
        f'<circle cx="140" cy="96" r="16" fill="{accent}" opacity="0.25"/>'
    )


def build_product_svg(name: str, category: str, *, in_stock: bool = True) -> str:
    """Generate a crisp, category-tinted SVG illustration for a grocery product."""
    style = CATEGORY_META.get(category, DEFAULT_CATEGORY_STYLE)
    bg = "#F1F3F6" if not in_stock else style["bg"]
    accent = "#6B7280" if not in_stock else style["accent"]
    soft = "#E5E7EB" if not in_stock else style["soft"]
    shapes = _motif_shapes(str(name or "").lower(), category, accent)
    opacity = ' opacity="0.62"' if not in_stock else ""
    safe_cat = html.escape(category)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 176" role="img" aria-label="{safe_cat} illustration">'
        f'<rect width="280" height="176" rx="16" fill="{bg}"/>'
        f'<circle cx="44" cy="34" r="24" fill="{soft}" opacity="0.75"/>'
        f'<circle cx="240" cy="142" r="32" fill="{soft}" opacity="0.75"/>'
        f'<g{opacity}>{shapes}</g>'
        f'</svg>'
    )


def build_category_svg(category: str) -> str:
    """Generate a compact square SVG tile graphic for a grocery aisle/category."""
    style = CATEGORY_META.get(category, DEFAULT_CATEGORY_STYLE)
    shapes = _motif_shapes("", category, style["accent"])
    safe_cat = html.escape(category)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 176" role="img" aria-label="{safe_cat}">'
        f'<rect width="280" height="176" rx="18" fill="{style["bg"]}"/>'
        f'<circle cx="228" cy="38" r="28" fill="{style["soft"]}"/>'
        f'{shapes}'
        f'</svg>'
    )
