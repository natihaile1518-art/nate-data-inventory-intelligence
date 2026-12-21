import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from db import run_query, test_connection

st.set_page_config(
    page_title="Nate Data v2 — Live Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
    <style>
    .main { background-color: #0F172A; color: #F1F5F9; }
    [data-testid="stSidebar"] { background-color: #1E293B; }
    .kpi-card {
        background-color: #1E293B; border-radius: 12px;
        padding: 20px; text-align: center;
        border: 1px solid #334155; margin-bottom: 10px;
    }
    .kpi-value  { font-size: 26px; font-weight: 700; color: #38BDF8; }
    .kpi-label  { font-size: 12px; color: #94A3B8; margin-top: 4px; }
    .metric-positive { font-size: 26px; font-weight: 700; color: #22C55E; }
    .metric-negative { font-size: 26px; font-weight: 700; color: #EF4444; }
    .section-header {
        color: #38BDF8; font-size: 17px; font-weight: 600;
        margin-bottom: 8px; padding-bottom: 6px;
        border-bottom: 1px solid #334155;
    }
    .version-badge {
        background-color: #22C55E; color: white;
        padding: 2px 10px; border-radius: 20px;
        font-size: 11px; font-weight: 600;
    }
    </style>
""", unsafe_allow_html=True)

# -------------------------------------------------------
# DATA LOADING
# PostgreSQL note: || for string concat, CASE WHEN for IF()
# -------------------------------------------------------

@st.cache_data(ttl=300, show_spinner="Loading products…")
def load_products() -> pd.DataFrame:
    return run_query("""
        SELECT p.product_id, p.product_name,
               c.category_name, p.specification, p.is_active
        FROM products p
        JOIN categories c ON p.category_id = c.category_id
        WHERE p.is_active = 1
        ORDER BY c.category_name, p.product_name
    """)


@st.cache_data(ttl=300, show_spinner="Loading inventory…")
def load_current_inventory() -> pd.DataFrame:
    return run_query("""
        SELECT
            p.product_id,
            p.product_name,
            c.category_name,
            p.specification,
            pi.purchase_price_etb                        AS unit_cost_etb,
            COALESCE(snap.opening_qty, 0)
            + COALESCE(purch.purchased_qty, 0)
            - COALESCE(sold.sold_qty, 0)                 AS current_stock,
            COALESCE(snap.opening_qty, 0)                AS opening_stock,
            COALESCE(purch.purchased_qty, 0)             AS total_purchased,
            COALESCE(sold.sold_qty, 0)                   AS total_sold,
            (COALESCE(snap.opening_qty, 0)
             + COALESCE(purch.purchased_qty, 0)
             - COALESCE(sold.sold_qty, 0))
            * pi.purchase_price_etb                      AS stock_value_etb
        FROM products p
        JOIN categories c      ON p.category_id  = c.category_id
        JOIN purchase_items pi ON p.product_id   = pi.product_id
        JOIN purchases pu      ON pi.purchase_id = pu.purchase_id
        LEFT JOIN (
            SELECT product_id, SUM(quantity) AS opening_qty
            FROM inventory_snapshots
            WHERE location_id = 1
            GROUP BY product_id
        ) snap  ON p.product_id = snap.product_id
        LEFT JOIN (
            SELECT pi2.product_id, SUM(pi2.quantity) AS purchased_qty
            FROM purchase_items pi2
            JOIN purchases pu2 ON pi2.purchase_id = pu2.purchase_id
            WHERE pu2.location_id = 1
              AND pu2.supplier_name != 'Opening Stock'
            GROUP BY pi2.product_id
        ) purch ON p.product_id = purch.product_id
        LEFT JOIN (
            SELECT si.product_id, SUM(si.quantity_sold) AS sold_qty
            FROM sale_items si
            JOIN sales s ON si.sale_id = s.sale_id
            WHERE s.location_id = 1
            GROUP BY si.product_id
        ) sold  ON p.product_id = sold.product_id
        WHERE pu.supplier_name = 'Opening Stock'
          AND p.is_active = 1
        ORDER BY c.category_name, p.product_name
    """)


@st.cache_data(ttl=300, show_spinner="Loading sales…")
def load_sales_summary() -> pd.DataFrame:
    return run_query("""
        SELECT
            s.sale_date,
            l.location_name                                   AS shop,
            COUNT(DISTINCT s.sale_id)                         AS transactions,
            SUM(si.quantity_sold)                             AS units_sold,
            SUM(si.quantity_sold * si.selling_price_etb)      AS revenue_etb,
            SUM(si.quantity_sold * pi.purchase_price_etb)     AS cost_etb,
            SUM(si.quantity_sold * si.selling_price_etb)
            - SUM(si.quantity_sold * pi.purchase_price_etb)   AS profit_etb
        FROM sales s
        JOIN sale_items si     ON s.sale_id      = si.sale_id
        JOIN locations l       ON s.location_id  = l.location_id
        JOIN purchase_items pi ON si.product_id  = pi.product_id
        JOIN purchases pu      ON pi.purchase_id = pu.purchase_id
        WHERE pu.supplier_name = 'Opening Stock'
        GROUP BY s.sale_date, l.location_name
        ORDER BY s.sale_date DESC
    """)


@st.cache_data(ttl=300, show_spinner="Loading locations…")
def load_locations() -> pd.DataFrame:
    return run_query("""
        SELECT location_id, location_name, location_type
        FROM locations WHERE is_active = 1 ORDER BY location_id
    """)


df_products  = load_products()
df_inventory = load_current_inventory()
df_sales     = load_sales_summary()
df_locations = load_locations()

# -------------------------------------------------------
# SIDEBAR
# -------------------------------------------------------
with st.sidebar:
    st.markdown("""
        <div style='text-align:center; padding: 10px 0;'>
            <h2 style='color:#38BDF8; margin:0;'>⚡ Nate Data</h2>
            <p style='color:#94A3B8; font-size:12px; margin:4px 0;'>
                Business Intelligence v2
            </p>
            <span class='version-badge'>● LIVE DATABASE</span>
        </div>
    """, unsafe_allow_html=True)
    st.divider()

    st.subheader("📦 Category")
    if not df_inventory.empty:
        all_categories     = sorted(df_inventory['category_name'].unique().tolist())
        selected_categories = st.multiselect(
            "Filter by category", options=all_categories, default=all_categories
        )
    else:
        selected_categories = []

    st.divider()
    st.subheader("🔍 Search")
    search_term = st.text_input("Search product name", placeholder="e.g. Tesla, Breaker…")

    st.divider()
    st.subheader("⚠️ Stock Alert Threshold")
    low_stock_threshold = st.slider(
        "Flag products below this quantity", min_value=1, max_value=20, value=5
    )

    st.divider()
    st.subheader("🗄️ Data Source")
    if test_connection():
        st.success("● Connected to Neon")
    else:
        st.error("● Database unreachable")
    st.markdown("""
        <div style='font-size:12px; color:#94A3B8;'>
            <p>🏪 Neon PostgreSQL</p>
            <p>🔄 Refreshes every 5 minutes</p>
        </div>
    """, unsafe_allow_html=True)

    st.divider()
    st.caption("© 2026 Nate Data")
    st.caption("Bahir Dar University")

# -------------------------------------------------------
# APPLY FILTERS
# -------------------------------------------------------
filtered_inventory = df_inventory.copy() if not df_inventory.empty else pd.DataFrame()

if not filtered_inventory.empty:
    if selected_categories:
        filtered_inventory = filtered_inventory[
            filtered_inventory['category_name'].isin(selected_categories)
        ]
    if search_term:
        filtered_inventory = filtered_inventory[
            filtered_inventory['product_name'].str.contains(search_term, case=False, na=False)
        ]

# -------------------------------------------------------
# HEADER
# -------------------------------------------------------
st.markdown("""
    <div style='text-align:center; padding:20px 0 10px 0;'>
        <h1 style='color:#38BDF8; font-size:34px; margin-bottom:4px;'>⚡ Nate Data</h1>
        <p style='color:#94A3B8; font-size:15px; margin:0;'>
            Small Business Intelligence System — Version 2
        </p>
        <p style='color:#475569; font-size:12px; margin-top:4px;'>
            Dessie, Ethiopia ● Live Neon Database ● Real Transactions
        </p>
    </div>
""", unsafe_allow_html=True)
st.divider()

# -------------------------------------------------------
# KPI CALCULATIONS
# -------------------------------------------------------
total_products  = len(filtered_inventory)
total_units     = int(filtered_inventory['current_stock'].sum())     if not filtered_inventory.empty else 0
total_value     = filtered_inventory['stock_value_etb'].sum()        if not filtered_inventory.empty else 0
total_cats      = filtered_inventory['category_name'].nunique()      if not filtered_inventory.empty else 0
out_of_stock    = int((filtered_inventory['current_stock'] == 0).sum()) if not filtered_inventory.empty else 0
low_stock_count = int(
    ((filtered_inventory['current_stock'] > 0) &
     (filtered_inventory['current_stock'] <= low_stock_threshold)).sum()
) if not filtered_inventory.empty else 0

total_revenue = df_sales['revenue_etb'].sum() if not df_sales.empty else 0
total_profit  = df_sales['profit_etb'].sum()  if not df_sales.empty else 0
profit_margin = round((total_profit / total_revenue * 100), 1) if total_revenue > 0 else 0

# -------------------------------------------------------
# KPI CARDS — Inventory
# -------------------------------------------------------
st.markdown("<div class='section-header'>📦 Inventory Overview</div>", unsafe_allow_html=True)
c1, c2, c3, c4, c5, c6 = st.columns(6)

for col, val, label, color in [
    (c1, f"{total_products:,}",   "Products",           "#38BDF8"),
    (c2, f"{total_units:,}",      "Units in Stock",     "#38BDF8"),
    (c3, f"{total_value:,.0f}",   "Stock Value (ETB)",  "#38BDF8"),
    (c4, f"{total_cats}",         "Categories",         "#38BDF8"),
    (c5, f"{out_of_stock}",       "Out of Stock",       "#EF4444"),
    (c6, f"{low_stock_count}",    f"Low Stock (≤{low_stock_threshold})", "#FCD34D"),
]:
    with col:
        st.markdown(f"""
            <div class='kpi-card'>
                <div class='kpi-value' style='color:{color};'>{val}</div>
                <div class='kpi-label'>{label}</div>
            </div>""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# -------------------------------------------------------
# KPI CARDS — Sales
# -------------------------------------------------------
st.markdown("<div class='section-header'>💰 Sales Performance</div>", unsafe_allow_html=True)
s1, s2, s3, s4 = st.columns(4)

with s1:
    st.markdown(f"""
        <div class='kpi-card'>
            <div class='kpi-value'>{total_revenue:,.0f}</div>
            <div class='kpi-label'>Total Revenue (ETB)</div>
        </div>""", unsafe_allow_html=True)
with s2:
    pc = 'metric-positive' if total_profit >= 0 else 'metric-negative'
    st.markdown(f"""
        <div class='kpi-card'>
            <div class='{pc}'>{total_profit:,.0f}</div>
            <div class='kpi-label'>Total Profit (ETB)</div>
        </div>""", unsafe_allow_html=True)
with s3:
    st.markdown(f"""
        <div class='kpi-card'>
            <div class='metric-positive'>{profit_margin}%</div>
            <div class='kpi-label'>Profit Margin</div>
        </div>""", unsafe_allow_html=True)
with s4:
    total_transactions = int(df_sales['transactions'].sum()) if not df_sales.empty else 0
    st.markdown(f"""
        <div class='kpi-card'>
            <div class='kpi-value'>{total_transactions:,}</div>
            <div class='kpi-label'>Total Transactions</div>
        </div>""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)
