from __future__ import annotations

import html
import time
from pathlib import Path
from typing import Any

import streamlit as st

from src.thelawala_search.engine import ThelawalaSearchEngine
from src.thelawala_search.ui_helpers import (
    CATEGORY_META,
    DEFAULT_CATEGORY_STYLE,
    DELIVERY_ZONES,
    TRENDING_SEARCHES,
    build_catalog_lookups,
    build_category_svg,
    build_product_svg,
    cart_summary,
    filter_and_sort_results,
    format_display_name,
    format_rupees,
    get_category_items,
    is_private_label_brand,
    summarize_parsed_constraints,
)

st.set_page_config(
    page_title="Thelawala Instamart | Grocery Search",
    page_icon=":material/shopping_bag:",
    layout="wide",
)

DATA = {
    "catalog": Path("data/catalog.csv"),
    "inventory": Path("data/inventory.csv"),
    "logs": Path("data/search_log.jsonl"),
}


def file_signature(path: Path) -> tuple[str, int, int]:
    try:
        stat = path.stat()
        return str(path), stat.st_mtime_ns, stat.st_size
    except FileNotFoundError:
        return str(path), 0, 0


@st.cache_resource(show_spinner="Loading the latest grocery catalog…")
def get_engine(
    _catalog_sig: tuple[str, int, int],
    _inventory_sig: tuple[str, int, int],
    _logs_sig: tuple[str, int, int],
) -> ThelawalaSearchEngine:
    return ThelawalaSearchEngine(DATA["catalog"], DATA["inventory"], DATA["logs"])


engine = get_engine(
    file_signature(DATA["catalog"]),
    file_signature(DATA["inventory"]),
    file_signature(DATA["logs"]),
)
descriptions_by_sku, category_counts = build_catalog_lookups(engine.df)

# Initialize per-session state cleanly in one place.
st.session_state.setdefault("search_query", "")
st.session_state.setdefault("selected_category", None)
st.session_state.setdefault("delivery_zone", DELIVERY_ZONES[0][0])
st.session_state.setdefault("cart", {})
st.session_state.setdefault("filter_in_stock", False)
st.session_state.setdefault("filter_own_brand", False)
st.session_state.setdefault("sort_mode", "Best match")

# Targeted CSS using only .st-key-* wrappers and custom HTML snippets.
st.html(
    """
<style>
.st-key-page_shell {
    max-width: 1180px;
    width: 100%;
    margin: 0 auto;
    box-sizing: border-box;
}
.st-key-im_topbar {
    background: #FFFFFF;
    border: 1px solid #E5E7EE;
    border-radius: 18px;
    padding: 0.72rem 1.15rem;
    box-shadow: 0 2px 12px rgba(17, 24, 39, 0.04);
    box-sizing: border-box;
    max-width: 100%;
}
.st-key-im_hero {
    background: linear-gradient(128deg, #FFF3E8 0%, #FFFFFF 56%, #ECFDF3 100%);
    border: 1px solid #F6D8BE;
    border-radius: 20px;
    padding: 1.15rem 1.35rem 1.1rem;
    box-shadow: 0 8px 24px rgba(217, 78, 4, 0.06);
    box-sizing: border-box;
    max-width: 100%;
}
.st-key-search_query input {
    min-height: 3.05rem;
    font-size: 0.98rem;
    font-weight: 500;
}
[class*="st-key-chip_"] button {
    border-radius: 999px !important;
    background: #FFFFFF !important;
    border: 1px solid #E2E5EE !important;
    font-size: 0.83rem !important;
    font-weight: 600 !important;
    padding: 0.32rem 0.82rem !important;
    color: #1F2937 !important;
}
[class*="st-key-chip_"] button:hover {
    border-color: #D94E04 !important;
    color: #B84300 !important;
    background: #FFF7F0 !important;
}
[class*="st-key-card_"] {
    background: #FFFFFF;
    border-radius: 16px !important;
    transition: transform 140ms ease, box-shadow 140ms ease, border-color 140ms ease;
}
[class*="st-key-card_"]:hover {
    transform: translateY(-2px);
    box-shadow: 0 10px 24px rgba(17, 24, 39, 0.08);
    border-color: #D7DBE6 !important;
}
[class*="st-key-catcard_"] {
    background: #FFFFFF;
    border-radius: 16px !important;
    transition: transform 140ms ease, box-shadow 140ms ease, border-color 140ms ease;
}
[class*="st-key-catcard_"]:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 20px rgba(217, 78, 4, 0.09);
    border-color: #F4B489 !important;
}
[class*="st-key-add_"] button,
.st-key-qv_add button {
    background: #FFFFFF !important;
    border: 1.5px solid #15803D !important;
    color: #126E33 !important;
    font-weight: 800 !important;
    letter-spacing: 0.03em;
}
[class*="st-key-add_"] button:hover,
.st-key-qv_add button:hover {
    background: #ECFDF3 !important;
    border-color: #126E33 !important;
}
[class*="st-key-stepper_"] {
    background: #15803D;
    border: 1.5px solid #15803D;
    border-radius: 10px;
    padding: 0 0.25rem;
}
[class*="st-key-inc_"] button,
[class*="st-key-inc_"] button *,
[class*="st-key-dec_"] button,
[class*="st-key-dec_"] button * {
    background: transparent !important;
    border: none !important;
    color: #FFFFFF !important;
    font-weight: 800 !important;
}
[class*="st-key-inc_"] button,
[class*="st-key-dec_"] button {
    min-height: 2.25rem !important;
}
[class*="st-key-inc_"] button:hover,
[class*="st-key-dec_"] button:hover {
    background: rgba(255, 255, 255, 0.14) !important;
}
.st-key-qv_inc button,
.st-key-qv_inc button *,
.st-key-qv_dec button,
.st-key-qv_dec button * {
    color: #FFFFFF !important;
}
.st-key-qv_inc button,
.st-key-qv_dec button {
    background: #15803D !important;
    border: 1.5px solid #15803D !important;
    font-weight: 800 !important;
}
.st-key-qv_inc button:hover,
.st-key-qv_dec button:hover {
    background: #126E33 !important;
    border-color: #126E33 !important;
}
.im-stepper-qty {
    color: #FFFFFF;
    font-weight: 800;
    font-size: 0.95rem;
    padding: 0 0.35rem;
    text-align: center;
}
.st-key-bottom_cart_bar {
    background: #126E33;
    border-radius: 16px;
    padding: 0.65rem 1.1rem;
    box-shadow: 0 12px 28px rgba(18, 110, 51, 0.28);
}
.st-key-bottom_view_cart_btn button {
    background: #FFFFFF !important;
    color: #126E33 !important;
    border: 1px solid #FFFFFF !important;
    font-weight: 800 !important;
}
.st-key-bottom_view_cart_btn button * {
    color: #126E33 !important;
}
.st-key-bottom_view_cart_btn button:hover {
    background: #ECFDF3 !important;
    color: #0F5B2A !important;
}
.im-brand-lockup {
    display: flex;
    align-items: center;
    gap: 0.65rem;
}
.im-logo-mark {
    width: 38px;
    height: 38px;
    border-radius: 11px;
    background: linear-gradient(145deg, #FC8019, #D94E04);
    color: #FFFFFF;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 1.05rem;
    flex-shrink: 0;
    box-shadow: 0 4px 10px rgba(217, 78, 4, 0.26);
}
.im-wordmark {
    font-size: 1.12rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    color: #16181F;
    line-height: 1.1;
}
.im-submark {
    font-size: 0.72rem;
    font-weight: 800;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #C44200;
}
.im-eta-chip {
    display: inline-flex;
    align-items: center;
    gap: 0.28rem;
    background: #ECFDF3;
    color: #126E33;
    border: 1px solid #BBF7D0;
    border-radius: 999px;
    padding: 0.16rem 0.58rem;
    font-size: 0.74rem;
    font-weight: 700;
}
.im-hero-title {
    font-size: 1.55rem;
    font-weight: 800;
    letter-spacing: -0.025em;
    color: #16181F;
    margin: 0;
    line-height: 1.2;
}
.im-hero-sub {
    font-size: 0.9rem;
    color: #4B5563;
    margin: 0.25rem 0 0.85rem;
}
.im-card-meta-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.35rem;
    min-height: 1.45rem;
}
.im-pill {
    display: inline-flex;
    align-items: center;
    border-radius: 6px;
    padding: 0.12rem 0.44rem;
    font-size: 0.69rem;
    font-weight: 700;
    line-height: 1.3;
    letter-spacing: 0.01em;
}
.im-pill-eta {
    background: #ECFDF3;
    color: #126E33;
}
.im-pill-own {
    background: #FFF4ED;
    color: #B84300;
}
.im-pill-best {
    background: #FEF3C7;
    color: #92400E;
}
.im-pill-low {
    background: #FEF2F2;
    color: #B91C1C;
}
.im-pill-oos {
    background: #F3F4F6;
    color: #4B5563;
}
.im-brand-label {
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #6B7280;
    margin-top: 0.1rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.im-product-title {
    font-size: 0.93rem;
    font-weight: 700;
    color: #16181F;
    line-height: 1.3;
    min-height: 2.42rem;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    margin: 0.12rem 0 0.28rem;
}
.im-pack-pill {
    display: inline-block;
    background: #F3F4F6;
    color: #374151;
    border-radius: 7px;
    padding: 0.18rem 0.5rem;
    font-size: 0.76rem;
    font-weight: 600;
}
.im-price {
    font-size: 1.15rem;
    font-weight: 800;
    color: #16181F;
    letter-spacing: -0.01em;
}
.im-cat-name {
    font-size: 0.9rem;
    font-weight: 700;
    color: #16181F;
    line-height: 1.25;
    margin-top: 0.15rem;
}
.im-cat-sub {
    font-size: 0.76rem;
    color: #6B7280;
    margin-top: 0.1rem;
}
.im-bottom-copy {
    color: #FFFFFF;
    font-weight: 700;
    font-size: 0.95rem;
}
.im-bottom-sub {
    color: #D1FAE5;
    font-size: 0.78rem;
    font-weight: 500;
}
</style>
"""
)


def set_search_query(value: str) -> None:
    st.session_state["search_query"] = value
    st.session_state["selected_category"] = None


def select_category(category: str) -> None:
    st.session_state["selected_category"] = category
    st.session_state["search_query"] = ""


def clear_browse_and_search() -> None:
    st.session_state["search_query"] = ""
    st.session_state["selected_category"] = None
    st.session_state["filter_in_stock"] = False
    st.session_state["filter_own_brand"] = False
    st.session_state["sort_mode"] = "Best match"


def add_to_cart(item: dict[str, Any]) -> None:
    sku = item["sku_id"]
    cart = st.session_state["cart"]
    stock_qty = int(item["stock_qty"])
    current = cart.get(sku, {}).get("qty", 0)
    if current < stock_qty:
        cart[sku] = {"item": item, "qty": current + 1}
        if current == 0:
            st.toast(f"Added {format_display_name(item['name'])} to cart", icon=":material/check_circle:")


def decrement_cart(sku_id: str) -> None:
    cart = st.session_state["cart"]
    if sku_id not in cart:
        return
    next_qty = int(cart[sku_id]["qty"]) - 1
    if next_qty <= 0:
        del cart[sku_id]
    else:
        cart[sku_id]["qty"] = next_qty


def clear_cart() -> None:
    st.session_state["cart"] = {}


def active_zone_eta() -> str:
    zone = st.session_state.get("delivery_zone", DELIVERY_ZONES[0][0])
    for name, eta, _ in DELIVERY_ZONES:
        if name == zone:
            return eta
    return "10 mins"


@st.dialog("Your Instamart cart", position="right", width="small", on_dismiss="rerun")
def show_cart_dialog() -> None:
    cart: dict[str, dict[str, Any]] = st.session_state["cart"]
    eta = active_zone_eta()
    st.badge(f"Delivery in {eta}", icon=":material/bolt:", color="green")
    st.caption(f"Delivering to {st.session_state['delivery_zone']}")

    if not cart:
        st.info("Your cart is empty. Tap ADD on any in-stock grocery item to build an order.", title="Nothing in cart yet")
        return

    for sku_id, entry in list(cart.items()):
        item = entry["item"]
        qty = int(entry["qty"])
        line_total = float(item["price"]) * qty
        with st.container(border=True, key=f"cart_row_{sku_id}"):
            top_left, top_right = st.columns([2.2, 1], vertical_alignment="center")
            top_left.markdown(f"**{format_display_name(item['name'])}**")
            top_left.caption(f"{item['size']} · {item['brand']}")
            top_right.markdown(f"**{format_rupees(line_total)}**", text_alignment="right")

            c_dec, c_qty, c_inc, c_spacer = st.columns([0.9, 0.8, 0.9, 2.2], gap="xsmall", vertical_alignment="center", wrap=False)
            c_dec.button("", icon=":material/remove:", key=f"cart_dec_{sku_id}", width="stretch", on_click=decrement_cart, args=(sku_id,))
            c_qty.markdown(f"**{qty}**", text_alignment="center")
            c_inc.button(
                "",
                icon=":material/add:",
                key=f"cart_inc_{sku_id}",
                width="stretch",
                disabled=(qty >= int(item["stock_qty"])),
                on_click=add_to_cart,
                args=(item,),
            )

    total_qty, subtotal = cart_summary(cart)
    with st.container(border=True, key="cart_bill_box"):
        st.markdown("**Bill summary**")
        b1, b2 = st.columns([2, 1])
        b1.caption(f"Items ({total_qty})")
        b2.markdown(format_rupees(subtotal), text_alignment="right")
        b3, b4 = st.columns([2, 1])
        b3.caption("Instant delivery fee")
        b4.markdown(":green[**FREE**]", text_alignment="right")
        b5, b6 = st.columns([2, 1])
        b5.markdown("**To pay**")
        b6.markdown(f"**{format_rupees(subtotal)}**", text_alignment="right")

    act1, act2 = st.columns(2, gap="small")
    if act1.button("Clear cart", key="cart_clear_btn", width="stretch", icon=":material/delete:"):
        clear_cart()
        st.rerun()
    if act2.button("Place demo order", key="cart_checkout_btn", type="primary", width="stretch", icon=":material/shopping_bag:"):
        clear_cart()
        st.toast(f"Demo order placed for {format_rupees(subtotal)} · Arriving in {eta}", icon=":material/check_circle:")
        st.success(f"Order confirmed ({total_qty} items, {format_rupees(subtotal)}). Arriving in {eta}.")


@st.dialog("Product details", position="right", width="small", on_dismiss="rerun")
def show_product_dialog(item: dict[str, Any]) -> None:
    sku_id = item["sku_id"]
    display_name = format_display_name(item["name"])
    st.image(
        build_product_svg(item["name"], item["category"], in_stock=item["in_stock"]),
        width="stretch",
        alt=f"Illustration for {display_name}",
    )

    with st.container(horizontal=True):
        if item["in_stock"]:
            st.badge(f"{active_zone_eta()} delivery", icon=":material/bolt:", color="green")
        else:
            st.badge("Out of stock", icon=":material/schedule:", color="orange")
        if is_private_label_brand(item["brand"]):
            st.badge("Thelawala label", color="orange")

    st.subheader(display_name)
    st.caption(f"{item['brand']} · {item['category']} · {item['size']}")

    desc = descriptions_by_sku.get(sku_id, "").strip()
    if desc:
        st.markdown(desc)

    with st.container(border=True):
        p_col, s_col = st.columns(2)
        p_col.metric("Price", format_rupees(item["price"]))
        if item["in_stock"]:
            s_col.metric("Stock", f"{item['stock_qty']} units")
        else:
            s_col.metric("Restock ETA", item["restock_eta"] or "Unavailable")

        st.caption(f"SKU `{sku_id}` · Supplier `{item['supplier']}` · Relevance score `{item.get('score', 0.0):.2f}`")
        if abs(float(item["raw_price"]) - float(item["price"])) > 0.01:
            st.caption(
                f"Feed normalization applied: raw `{item['raw_price']:g}` -> normalized `{format_rupees(item['price'])}`"
            )

    if item["in_stock"]:
        qty = st.session_state["cart"].get(sku_id, {}).get("qty", 0)
        if qty == 0:
            st.button(
                f"ADD · {format_rupees(item['price'])}",
                key="qv_add",
                width="stretch",
                on_click=add_to_cart,
                args=(item,),
            )
        else:
            c_dec, c_qty, c_inc = st.columns([1, 1.2, 1], gap="small", vertical_alignment="center", wrap=False)
            c_dec.button("", icon=":material/remove:", key="qv_dec", width="stretch", on_click=decrement_cart, args=(sku_id,))
            c_qty.markdown(f"**{qty} in cart**", text_alignment="center")
            c_inc.button(
                "",
                icon=":material/add:",
                key="qv_inc",
                width="stretch",
                disabled=(qty >= int(item["stock_qty"])),
                on_click=add_to_cart,
                args=(item,),
            )


def render_product_card(
    item: dict[str, Any],
    *,
    position: int,
    show_rank_badge: bool,
) -> None:
    sku_id = item["sku_id"]
    display_name = format_display_name(item["name"])
    in_stock = bool(item["in_stock"])
    stock_qty = int(item["stock_qty"])
    qty_in_cart = int(st.session_state["cart"].get(sku_id, {}).get("qty", 0))
    eta = active_zone_eta().upper()

    with st.container(border=True, height="stretch", key=f"card_{sku_id}"):
        st.image(
            build_product_svg(item["name"], item["category"], in_stock=in_stock),
            width="stretch",
            alt=f"Illustration for {display_name} ({item['category']})",
        )

        pills: list[str] = []
        if in_stock:
            pills.append(f'<span class="im-pill im-pill-eta">⚡ {html.escape(eta)}</span>')
            if show_rank_badge and position == 1:
                pills.append('<span class="im-pill im-pill-best">Top match</span>')
            elif is_private_label_brand(item["brand"]):
                pills.append('<span class="im-pill im-pill-own">Thela label</span>')
            if stock_qty <= 15:
                pills.append(f'<span class="im-pill im-pill-low">{stock_qty} left</span>')
        else:
            restock = html.escape(str(item["restock_eta"] or "Restock soon"))
            pills.append(f'<span class="im-pill im-pill-oos">Out of stock · {restock}</span>')

        safe_brand = html.escape(str(item["brand"]))
        safe_title = html.escape(display_name)
        safe_size = html.escape(str(item["size"]))
        st.html(
            f"""
            <div class="im-card-meta-row">{"".join(pills)}</div>
            <div class="im-brand-label">{safe_brand}</div>
            <div class="im-product-title" title="{safe_title}">{safe_title}</div>
            <span class="im-pack-pill">{safe_size}</span>
            """
        )

        st.space("stretch")

        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.html(f'<div class="im-price">{html.escape(format_rupees(item["price"]))}</div>')
            if st.button(
                "",
                icon=":material/info:",
                key=f"info_{sku_id}",
                help="View product details",
                width="content",
            ):
                show_product_dialog(item)

        if not in_stock:
            st.button("Out of stock", key=f"oos_{sku_id}", disabled=True, width="stretch")
        elif qty_in_cart == 0:
            st.button(
                "ADD",
                key=f"add_{sku_id}",
                width="stretch",
                on_click=add_to_cart,
                args=(item,),
            )
        else:
            with st.container(
                horizontal=True,
                horizontal_alignment="distribute",
                vertical_alignment="center",
                gap="xsmall",
                wrap=False,
                key=f"stepper_{sku_id}",
            ):
                st.button(
                    "",
                    icon=":material/remove:",
                    key=f"dec_{sku_id}",
                    width="content",
                    on_click=decrement_cart,
                    args=(sku_id,),
                )
                st.html(f'<div class="im-stepper-qty">{qty_in_cart}</div>', width="content")
                st.button(
                    "",
                    icon=":material/add:",
                    key=f"inc_{sku_id}",
                    width="content",
                    disabled=(qty_in_cart >= stock_qty),
                    on_click=add_to_cart,
                    args=(item,),
                )


def render_product_grid(items: list[dict[str, Any]], *, show_rank_badge: bool) -> None:
    grid = st.grid(4, min_column_width=225, gap="medium")
    for position, item in enumerate(items, start=1):
        with grid:
            render_product_card(item, position=position, show_rank_badge=show_rank_badge)


with st.container(key="page_shell"):
    # 1. Swiggy Instamart-style top location & cart bar
    with st.container(key="im_topbar"):
        head_left, head_mid, head_right = st.columns([2.1, 2.3, 1.3], vertical_alignment="center")
        eta_now = active_zone_eta()
        head_left.html(
            f"""
            <div class="im-brand-lockup">
              <div class="im-logo-mark">T</div>
              <div>
                <div class="im-wordmark">thelawala <span class="im-eta-chip">⚡ {html.escape(eta_now.upper())}</span></div>
                <div class="im-submark">instamart search</div>
              </div>
            </div>
            """
        )

        with head_mid:
            with st.popover(
                st.session_state["delivery_zone"],
                icon=":material/location_on:",
                width="stretch",
            ):
                st.markdown("**Choose delivery address**")
                chosen_zone = st.radio(
                    "Delivery address",
                    options=[zone[0] for zone in DELIVERY_ZONES],
                    key="delivery_zone",
                    label_visibility="collapsed",
                )
                for zone_name, zone_eta, zone_detail in DELIVERY_ZONES:
                    if zone_name == chosen_zone:
                        st.caption(f"ETA {zone_eta} · {zone_detail}")

        total_cart_qty, total_cart_price = cart_summary(st.session_state["cart"])
        cart_label = (
            f"Cart ({total_cart_qty}) · {format_rupees(total_cart_price)}"
            if total_cart_qty > 0
            else "Cart"
        )
        if head_right.button(
            cart_label,
            key="header_cart_btn",
            icon=":material/shopping_bag:",
            type="primary" if total_cart_qty > 0 else "secondary",
            width="stretch",
        ):
            show_cart_dialog()

    st.space("small")

    # 2. Search hero & live search box
    with st.container(key="im_hero"):
        st.html(
            f"""
            <div class="im-hero-title">Groceries delivered in {html.escape(eta_now)}</div>
            <div class="im-hero-sub">
              Search {len(engine.df):,} deliverable items by product, brand, Telugu or Hindi alias, pack size, or budget.
            </div>
            """
        )

        query = st.text_input(
            "Search groceries",
            key="search_query",
            type="search",
            live="300ms",
            bind="query-params",
            on_change=lambda: st.session_state.__setitem__("selected_category", None),
            placeholder="Search milk, oil under 200, paalu, kandi pappu, godavari milk, atta 5kg…",
            label_visibility="collapsed",
        )

        st.caption("Trending searches")
        with st.container(horizontal=True, gap="xsmall"):
            for index, (demo_q, _tag) in enumerate(TRENDING_SEARCHES):
                st.button(
                    demo_q,
                    key=f"chip_{index}",
                    on_click=set_search_query,
                    args=(demo_q,),
                )

    st.space("small")

    active_query = str(query or "").strip()
    active_category = st.session_state.get("selected_category")

    # 3A. Search results mode
    if active_query:
        started = time.perf_counter()
        parsed = engine.parser.parse(active_query)
        raw_results = engine.search_with_details(active_query, limit=10)
        elapsed_ms = (time.perf_counter() - started) * 1000.0

        # Build query understanding strip + filter toolbar.
        summary_left, summary_right = st.columns([2.4, 1.4], vertical_alignment="center")
        summary_left.subheader(f'Results for "{active_query}"')
        with summary_right:
            with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="small"):
                st.caption(f"{len(raw_results)} matches · {elapsed_ms:.1f} ms")
                st.button(
                    "Home",
                    key="reset_search_btn",
                    icon=":material/home:",
                    on_click=clear_browse_and_search,
                )

        chips = summarize_parsed_constraints(parsed)
        if chips:
            with st.container(horizontal=True, gap="xsmall"):
                for chip_text, chip_color in chips:
                    st.badge(chip_text, color=chip_color)

        if raw_results:
            categories_in_results = sorted({item["category"] for item in raw_results})
            f1, f2, f3, f4 = st.columns([1.2, 1.2, 1.5, 2.3], vertical_alignment="center")
            in_stock_only = f1.toggle("In stock only", key="filter_in_stock")
            own_brand_only = f2.toggle("Thela label", key="filter_own_brand")
            cat_filter = (
                f3.selectbox(
                    "Category filter",
                    options=["All"] + categories_in_results,
                    key="result_cat_filter",
                    label_visibility="collapsed",
                )
                if len(categories_in_results) > 1
                else "All"
            )
            with f4:
                with st.container(horizontal=True, horizontal_alignment="right"):
                    sort_mode = st.segmented_control(
                        "Sort results",
                        options=["Best match", "Price ↑", "Price ↓"],
                        key="sort_mode",
                        required=True,
                        label_visibility="collapsed",
                        width="content",
                    )

            filtered_results = filter_and_sort_results(
                raw_results,
                in_stock_only=in_stock_only,
                own_brand_only=own_brand_only,
                category=cat_filter,
                sort_mode=sort_mode or "Best match",
            )

            if not filtered_results:
                st.info(
                    "All matching items were hidden by your active filters. Turn off a filter to see all results.",
                    title="No items match current filters",
                )
            else:
                render_product_grid(
                    filtered_results,
                    show_rank_badge=(sort_mode == "Best match" and not in_stock_only and not own_brand_only and cat_filter == "All"),
                )
        else:
            with st.container(border=True):
                st.subheader("No matching products found", icon=":material/search_off:")
                st.markdown(
                    f"We couldn't find any deliverable items matching **{active_query}**. "
                    "Try relaxing your price cap, checking spelling, or picking a trending search above."
                )

        dev_expander = st.expander("Developer & ranking diagnostics", icon=":material/terminal:", on_change="rerun")
        if dev_expander.open:
            with dev_expander:
                st.json(
                    {
                        "raw_query": parsed.raw_query,
                        "normalized_query": parsed.normalized_query,
                        "expanded_query": parsed.expanded_query,
                        "tokens": parsed.tokens,
                        "explicit_brand": parsed.explicit_brand,
                        "min_price": parsed.min_price,
                        "max_price": parsed.max_price,
                        "sort_by_price_asc": parsed.sort_by_price_asc,
                        "target_size": (parsed.target_size_val, parsed.target_size_unit),
                        "latency_ms": round(elapsed_ms, 2),
                    }
                )
                if raw_results:
                    st.dataframe(
                        raw_results,
                        width="stretch",
                        hide_index=True,
                        alt="Ranked search results table with SKU, price, stock quantity, and relevance score",
                        column_config={
                            "sku_id": "SKU",
                            "name": "Product",
                            "brand": "Brand",
                            "category": "Category",
                            "size": "Pack size",
                            "price": st.column_config.NumberColumn("Price", format="₹%.2f"),
                            "raw_price": st.column_config.NumberColumn("Raw price", format="%.2f"),
                            "in_stock": st.column_config.CheckboxColumn("In stock"),
                            "stock_qty": st.column_config.NumberColumn("Qty", format="%d"),
                            "restock_eta": "Restock ETA",
                            "score": st.column_config.NumberColumn("Score", format="%.3f"),
                        },
                    )

    # 3B. Category browse mode
    elif active_category:
        cat_style = CATEGORY_META.get(active_category, DEFAULT_CATEGORY_STYLE)
        b_left, b_right = st.columns([3, 1], vertical_alignment="center")
        b_left.subheader(active_category, icon=cat_style["icon"])
        b_left.caption(f"{cat_style['subtitle']} · Showing top deliverable items in stock first")
        b_right.button(
            "All categories",
            key="back_to_categories",
            icon=":material/arrow_back:",
            width="stretch",
            on_click=clear_browse_and_search,
        )

        cat_items = get_category_items(engine.df, active_category, limit=24)
        f1, f2, f3 = st.columns([1.2, 1.2, 2.5], vertical_alignment="center")
        in_stock_only = f1.toggle("In stock only", key="filter_in_stock")
        own_brand_only = f2.toggle("Thela label", key="filter_own_brand")
        with f3:
            with st.container(horizontal=True, horizontal_alignment="right"):
                sort_mode = st.segmented_control(
                    "Sort category items",
                    options=["Best match", "Price ↑", "Price ↓"],
                    key="sort_mode",
                    required=True,
                    label_visibility="collapsed",
                    width="content",
                )
        filtered_cat = filter_and_sort_results(
            cat_items,
            in_stock_only=in_stock_only,
            own_brand_only=own_brand_only,
            sort_mode=sort_mode or "Best match",
        )
        if not filtered_cat:
            st.info("No items match your active filters in this aisle.", title="Try clearing filters")
        else:
            render_product_grid(filtered_cat, show_rank_badge=False)

    # 3C. Zero-query Instamart discovery storefront
    else:
        st.subheader("Shop by category", icon=":material/grid_view:")
        cat_grid = st.grid(4, min_column_width=210, gap="medium")
        for category, meta in CATEGORY_META.items():
            count = category_counts.get(category, 0)
            if count == 0:
                continue
            with cat_grid:
                with st.container(border=True, height="stretch", key=f"catcard_{category.lower().replace(' ', '_').replace('&', 'and').replace(',', '')}"):
                    st.image(
                        build_category_svg(category),
                        width="stretch",
                        alt=f"{category} aisle illustration",
                    )
                    st.html(
                        f"""
                        <div class="im-cat-name">{html.escape(category)}</div>
                        <div class="im-cat-sub">{html.escape(meta['subtitle'])} · {count} items</div>
                        """
                    )
                    st.space("stretch")
                    st.button(
                        "Browse aisle",
                        key=f"browse_{category}",
                        width="stretch",
                        on_click=select_category,
                        args=(category,),
                    )

        st.space("medium")
        st.subheader("Smart search capabilities", icon=":material/auto_awesome:")
        with st.grid(3, min_column_width=240, gap="medium"):
            with st.container(border=True, height="stretch"):
                st.markdown("**Regional & multilingual**")
                st.caption("Understands Telugu, Hindi, and transliterated staples like `paalu`, `kandi pappu`, `పెరుగు`, and `दूध`.")
                st.space("stretch")
                st.button("Try kandi pappu", key="cap_alias", width="stretch", on_click=set_search_query, args=("kandi pappu",))

            with st.container(border=True, height="stretch"):
                st.markdown("**Typos & pack sizes**")
                st.caption("Fixes noisy spelling (`panner`, `toomoto`) and boosts matching pack sizes like `atta 5kg` or `milk 1 litre`.")
                st.space("stretch")
                st.button("Try atta 5kg", key="cap_pack", width="stretch", on_click=set_search_query, args=("atta 5kg",))

            with st.container(border=True, height="stretch"):
                st.markdown("**Budgets & brand respect**")
                st.caption("Enforces hard budget caps (`oil under 200`), cheapest-first sorting (`cheap rice`), and explicit brands.")
                st.space("stretch")
                st.button("Try oil under 200", key="cap_budget", width="stretch", on_click=set_search_query, args=("oil under 200",))

# 4. Sticky Swiggy Instamart bottom cart bar when cart has items
bottom_qty, bottom_total = cart_summary(st.session_state["cart"])
if bottom_qty > 0:
    with st.bottom:
        with st.container(key="bottom_cart_bar"):
            b_info, b_btn = st.columns([3.5, 1.3], vertical_alignment="center")
            item_word = "item" if bottom_qty == 1 else "items"
            b_info.html(
                f"""
                <div class="im-bottom-copy">{bottom_qty} {item_word} · {html.escape(format_rupees(bottom_total))}</div>
                <div class="im-bottom-sub">Free instant delivery · Arriving in {html.escape(active_zone_eta())}</div>
                """
            )
            if b_btn.button(
                "View cart",
                key="bottom_view_cart_btn",
                icon=":material/arrow_forward:",
                width="stretch",
            ):
                show_cart_dialog()
