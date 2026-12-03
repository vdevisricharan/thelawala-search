from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.thelawala_search.engine import ThelawalaSearchEngine
from src.thelawala_search.ui_helpers import (
    build_category_svg,
    build_product_svg,
    cart_summary,
    filter_and_sort_results,
    format_display_name,
    format_rupees,
    get_category_items,
    summarize_parsed_constraints,
)

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


@pytest.fixture(scope="module")
def engine() -> ThelawalaSearchEngine:
    return ThelawalaSearchEngine(
        catalog_path="data/catalog.csv",
        inventory_path="data/inventory.csv",
        log_path="data/search_log.jsonl",
    )


def test_format_rupees_and_display_name() -> None:
    assert format_rupees(64.0) == "₹64"
    assert format_rupees(1563.0) == "₹1,563"
    assert format_rupees(10.22) == "₹10.22"

    assert format_display_name("GOMATHA FULL CREAM MILK 1LTR") == "Gomatha Full Cream Milk 1LTR"
    assert format_display_name("DECCAN GOLD TOOR DAL 1 KG") == "Deccan Gold Toor Dal 1 Kg"
    assert format_display_name("  Thela Select   White Bread 400 g ") == "Thela Select White Bread 400 g"


def test_filter_and_sort_results() -> None:
    sample = [
        {"sku_id": "A", "brand": "Gomatha", "category": "Dairy & Eggs", "price": 80.0, "in_stock": True},
        {"sku_id": "B", "brand": "Thela Select", "category": "Dairy & Eggs", "price": 50.0, "in_stock": True},
        {"sku_id": "C", "brand": "Thela Fresh", "category": "Fruits & Vegetables", "price": 30.0, "in_stock": False},
    ]

    assert [x["sku_id"] for x in filter_and_sort_results(sample, in_stock_only=True)] == ["A", "B"]
    assert [x["sku_id"] for x in filter_and_sort_results(sample, own_brand_only=True)] == ["B", "C"]
    assert [x["sku_id"] for x in filter_and_sort_results(sample, category="Fruits & Vegetables")] == ["C"]
    assert [x["sku_id"] for x in filter_and_sort_results(sample, sort_mode="Price ↑")] == ["B", "A", "C"]
    assert [x["sku_id"] for x in filter_and_sort_results(sample, sort_mode="Price ↓")] == ["A", "B", "C"]


def test_summarize_parsed_constraints(engine: ThelawalaSearchEngine) -> None:
    paalu_chips = [text for text, _ in summarize_parsed_constraints(engine.parser.parse("paalu"))]
    assert "Interpreted: milk" in paalu_chips

    budget_chips = [text for text, _ in summarize_parsed_constraints(engine.parser.parse("oil under 200"))]
    assert "Under ₹200" in budget_chips

    brand_chips = [text for text, _ in summarize_parsed_constraints(engine.parser.parse("godavari milk"))]
    assert "Brand: Godavari Dairy" in brand_chips

    pack_chips = [text for text, _ in summarize_parsed_constraints(engine.parser.parse("atta 5kg"))]
    assert "Pack: 5 kg" in pack_chips

    cheap_chips = [text for text, _ in summarize_parsed_constraints(engine.parser.parse("cheap rice"))]
    assert "Cheapest first" in cheap_chips


def test_category_items_and_svgs(engine: ThelawalaSearchEngine) -> None:
    items = get_category_items(engine.df, "Dairy & Eggs", limit=12)
    assert len(items) == 12
    assert items[0]["in_stock"] is True

    svg_ok = build_product_svg("Drumstick Local Farm", "Fruits & Vegetables", in_stock=True)
    svg_oos = build_product_svg("Milk & <Special>", "Dairy & Eggs", in_stock=False)
    svg_cat = build_category_svg("Atta, Rice & Dal")
    assert svg_ok.startswith("<svg") and svg_ok.endswith("</svg>")
    assert 'opacity="0.62"' in svg_oos
    assert "&lt;Special&gt;" not in svg_oos  # category escaped; name not injected raw
    assert svg_cat.startswith("<svg") and svg_cat.endswith("</svg>")


def test_cart_summary() -> None:
    cart = {
        "SKU1": {"item": {"price": 62.0}, "qty": 2},
        "SKU2": {"item": {"price": 26.5}, "qty": 1},
    }
    assert cart_summary(cart) == (3, 150.5)


def test_app_landing_search_cart_and_dialogs() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=15).run()
    assert not at.exception
    assert [s.value for s in at.subheader] == ["Shop by category", "Smart search capabilities"]

    # Clicking a trending search chip populates results immediately.
    at.button(key="chip_1").click().run()
    assert not at.exception
    assert at.session_state["search_query"] == "paalu"
    assert at.subheader[0].value == 'Results for "paalu"'

    # Add first in-stock result, verify stepper, header cart, and bottom checkout bar.
    add_buttons = [btn for btn in at.button if btn.key and btn.key.startswith("add_")]
    assert len(add_buttons) == 10
    first_sku = add_buttons[0].key.removeprefix("add_")
    add_buttons[0].click().run()
    assert not at.exception
    assert at.session_state["cart"][first_sku]["qty"] == 1
    assert "Cart (1)" in at.button(key="header_cart_btn").label
    assert at.bottom.button(key="bottom_view_cart_btn").label == "View cart"

    # Increment and decrement via card stepper buttons.
    at.button(key=f"inc_{first_sku}").click().run()
    assert not at.exception
    assert at.session_state["cart"][first_sku]["qty"] == 2
    at.button(key=f"dec_{first_sku}").click().run()
    assert not at.exception
    assert at.session_state["cart"][first_sku]["qty"] == 1

    # Open product quick-view dialog.
    at.button(key=f"info_{first_sku}").click().run()
    assert not at.exception

    # Open cart drawer and clear cart.
    at.button(key="header_cart_btn").click().run()
    assert not at.exception
    at.button(key="cart_clear_btn").click().run()
    assert not at.exception
    assert at.session_state["cart"] == {}


def test_app_out_of_stock_empty_state_and_category_browse() -> None:
    # Out-of-stock item shows disabled button alongside in-stock ADD button.
    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.query_params["search_query"] = "munagakaya"
    at.run()
    assert not at.exception
    add_btns = [btn for btn in at.button if btn.key and btn.key.startswith("add_")]
    oos_btns = [btn for btn in at.button if btn.key and btn.key.startswith("oos_")]
    assert len(add_btns) == 1
    assert len(oos_btns) == 1
    assert oos_btns[0].disabled is True

    # Out-of-catalog query renders empty state cleanly.
    at.text_input(key="search_query").set_value("xyz123random").run()
    assert not at.exception
    assert any("No matching products found" in s.value for s in at.subheader)

    # Reset back home, then browse a category aisle.
    at.button(key="reset_search_btn").click().run()
    assert not at.exception
    assert at.session_state["search_query"] == ""

    at.button(key="browse_Dairy & Eggs").click().run()
    assert not at.exception
    assert at.subheader[0].value == "Dairy & Eggs"
    at.button(key="back_to_categories").click().run()
    assert not at.exception
    assert [s.value for s in at.subheader] == ["Shop by category", "Smart search capabilities"]
