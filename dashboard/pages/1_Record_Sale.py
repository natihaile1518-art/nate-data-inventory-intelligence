import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import pandas as pd
from datetime import date
from db import run_query, run_insert, test_connection

st.set_page_config(
    page_title="Record Sale — Nate Data",
    page_icon="🛒",
    layout="wide"
)

st.markdown("""
    <style>
    .main { background-color: #0F172A; color: #F1F5F9; }
    [data-testid="stSidebar"] { background-color: #1E293B; }
    .page-header {
        color: #38BDF8; font-size: 28px;
        font-weight: 700; margin-bottom: 4px;
    }
    .success-box {
        background-color: #14532D;
        border-radius: 8px;
        padding: 12px 16px;
        color: #86EFAC;
        font-weight: 500;
        margin: 10px 0;
    }
    </style>
""", unsafe_allow_html=True)

# -------------------------------------------------------
# LOAD REFERENCE DATA
# PostgreSQL note: CONCAT with CASE WHEN replaces MySQL's IF()
# -------------------------------------------------------
@st.cache_data(ttl=300, show_spinner="Loading products…")
def load_products_for_sale() -> pd.DataFrame:
    sql = """
        SELECT
            p.product_id,
            p.product_name ||
                CASE
                    WHEN p.specification IS NOT NULL
                     AND p.specification != 'N/A'
                    THEN ' (' || p.specification || ')'
                    ELSE ''
                END AS display_name,
            c.category_name
        FROM products p
        JOIN categories c ON p.category_id = c.category_id
        WHERE p.is_active = 1
        ORDER BY c.category_name, p.product_name
    """
    return run_query(sql)


@st.cache_data(ttl=600, show_spinner="Loading workers…")
def load_users() -> pd.DataFrame:
    return run_query(
        "SELECT user_id, full_name, role FROM users WHERE is_active = 1"
    )


products_df = load_products_for_sale()
users_df    = load_users()

# -------------------------------------------------------
# PAGE HEADER
# -------------------------------------------------------
st.markdown("<div class='page-header'>🛒 Record Daily Sale</div>",
            unsafe_allow_html=True)
st.markdown("""
    <p style='color:#94A3B8; margin-bottom:20px;'>
    Workers enter the day's sales here at the end of each working day.
    Each sale is saved directly to the database and the dashboard
    updates automatically.
    </p>
""", unsafe_allow_html=True)

st.divider()

if 'sale_items' not in st.session_state:
    st.session_state.sale_items = []
if 'sale_submitted' not in st.session_state:
    st.session_state.sale_submitted = False

# -------------------------------------------------------
# STEP 1 — SALE DETAILS
# -------------------------------------------------------
st.subheader("Step 1 — Sale Details")

col1, col2, col3 = st.columns(3)

with col1:
    sale_date = st.date_input(
        "Sale Date",
        value=date.today(),
        help="The date the products were sold to the customer"
    )

with col2:
    if not users_df.empty:
        worker_options = {
            row['full_name']: row['user_id']
            for _, row in users_df.iterrows()
        }
        selected_worker_name = st.selectbox(
            "Worker (who is entering this sale?)",
            options=list(worker_options.keys())
        )
        selected_user_id = worker_options[selected_worker_name]
    else:
        st.error("No workers found in database.")
        selected_user_id = None

with col3:
    shop_options = {'Shop 1': 1, 'Shop 2': 2}
    selected_shop_name = st.selectbox("Shop", options=list(shop_options.keys()))
    selected_location_id = shop_options[selected_shop_name]

st.divider()

# -------------------------------------------------------
# STEP 2 — ADD PRODUCTS TO THE SALE
# -------------------------------------------------------
st.subheader("Step 2 — Add Products Sold")

if not products_df.empty:
    product_options = {
        row['display_name']: row['product_id']
        for _, row in products_df.iterrows()
    }

    add_col1, add_col2, add_col3, add_col4 = st.columns([3, 1, 1, 1])

    with add_col1:
        selected_product_name = st.selectbox(
            "Product", options=list(product_options.keys()), key="product_select"
        )
        selected_product_id = product_options[selected_product_name]

    with add_col2:
        qty_sold = st.number_input(
            "Quantity Sold", min_value=1, max_value=9999, value=1, step=1, key="qty_input"
        )

    with add_col3:
        selling_price = st.number_input(
            "Selling Price (ETB)", min_value=1.0, max_value=999999.0,
            value=100.0, step=10.0, key="price_input"
        )

    with add_col4:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("➕ Add Item", use_container_width=True):
            st.session_state.sale_items.append({
                'product_id'       : selected_product_id,
                'product_name'     : selected_product_name,
                'quantity_sold'    : qty_sold,
                'selling_price_etb': selling_price,
                'line_total'       : qty_sold * selling_price
            })
else:
    st.error("No products found. Check database connection.")

# -------------------------------------------------------
# STEP 3 — REVIEW
# -------------------------------------------------------
if st.session_state.sale_items:
    st.divider()
    st.subheader("Step 3 — Review Sale Items")

    sale_df = pd.DataFrame(st.session_state.sale_items)
    st.dataframe(
        sale_df[['product_name', 'quantity_sold', 'selling_price_etb', 'line_total']],
        use_container_width=True, hide_index=True
    )

    total_units   = int(sale_df['quantity_sold'].sum())
    total_revenue = float(sale_df['line_total'].sum())

    m1, m2, m3 = st.columns(3)
    with m1: st.metric("Total Items",   len(sale_df))
    with m2: st.metric("Total Units",   total_units)
    with m3: st.metric("Total Revenue", f"{total_revenue:,.0f} ETB")

    st.divider()
    st.subheader("Step 4 — Submit or Clear")

    btn1, btn2 = st.columns(2)

    with btn1:
        if st.button("✅ Submit Sale", use_container_width=True, type="primary"):
            if selected_user_id is None:
                st.error("No worker selected.")
            else:
                # PostgreSQL INSERT uses RETURNING to get the new ID
                sale_id = run_insert(
                    """INSERT INTO sales (location_id, user_id, sale_date, notes)
                       VALUES (%s, %s, %s, %s)
                       RETURNING sale_id""",
                    (selected_location_id, selected_user_id,
                     sale_date.strftime('%Y-%m-%d'),
                     'Daily sale entry via Nate Data app')
                )

                if sale_id:
                    all_inserted = True
                    for item in st.session_state.sale_items:
                        result = run_insert(
                            """INSERT INTO sale_items
                               (sale_id, product_id, quantity_sold, selling_price_etb)
                               VALUES (%s, %s, %s, %s)
                               RETURNING item_id""",
                            (sale_id, item['product_id'],
                             item['quantity_sold'], item['selling_price_etb'])
                        )
                        if result is None:
                            all_inserted = False
                            break

                    if all_inserted:
                        st.session_state.sale_submitted = True
                        st.session_state.sale_items = []
                        st.cache_data.clear()
                        st.success(
                            f"Sale recorded! Sale ID: {sale_id} | "
                            f"Revenue: {total_revenue:,.0f} ETB"
                        )
                        st.balloons()
                    else:
                        st.error("Some items failed to save. Please try again.")

    with btn2:
        if st.button("🗑️ Clear All Items", use_container_width=True):
            st.session_state.sale_items = []
            st.rerun()

else:
    st.info("No items added yet. Use Step 2 above to add products to this sale.")

# -------------------------------------------------------
# SIDEBAR
# -------------------------------------------------------
with st.sidebar:
    st.markdown("### 🛒 Record Sale")
    st.markdown("""
        <div style='font-size:13px; color:#94A3B8;'>
        <p><b>How to use:</b></p>
        <ol>
            <li>Set the sale date and worker</li>
            <li>Select each product sold</li>
            <li>Enter quantity and selling price</li>
            <li>Click Add Item</li>
            <li>Repeat for each product</li>
            <li>Review totals</li>
            <li>Click Submit Sale</li>
        </ol>
        <p style='color:#FCD34D;'>
        ⚠️ Submit only once per sale.<br>
        Check the review table before submitting.
        </p>
        </div>
    """, unsafe_allow_html=True)
    st.divider()
    st.markdown("### 🗄️ Database")
    if test_connection():
        st.success("● Connected to Neon")
    else:
        st.error("● Database unreachable")
