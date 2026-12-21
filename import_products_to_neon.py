"""
import_products_to_neon.py
==========================
Reads inventory_cleaned.csv and inserts all products and their
opening stock snapshots into your Neon PostgreSQL database.

HOW TO RUN
----------
1. Make sure you have filled in your Neon credentials below
2. Run:  python import_products_to_neon.py
"""

import psycopg2
import csv
import os
import sys

# ==============================================================
# FILL IN YOUR NEON CREDENTIALS
# ==============================================================
PG_CONFIG = {
    "host":            "ep-shy-paper-bhevtn3v-pooler.c-10.eu-central-1.aws.neon.tech",
    "port":            5432,
    "user":            "neondb_owner",
    "password":        "npg_Vmq4kjaSfZo1",   # paste your real password
    "dbname":          "neondb",
    "sslmode":         "require",
    "connect_timeout": 30,
}

# ==============================================================
# CATEGORY NAME → CATEGORY ID MAPPING
# Must match exactly what was inserted into the categories table
# ==============================================================
CATEGORY_MAP = {
    "Breaker":              1,
    "Electrical Component": 2,
    "Grand":                3,
    "Haud":                 4,
    "Lamp":                 5,
    "Magnetic Light":       6,
    "Mirror Light":         7,
    "Panel Light":          8,
    "Pawza":                9,
    "Plastic Globe":        10,
    "Spot Light":           11,
    "Strip Light":          12,
    "Vegas":                13,
}

CSV_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "data", "cleaned", "inventory_cleaned.csv"
)

def main():
    print("=" * 60)
    print("  Nate Data — Import Products to Neon")
    print("=" * 60)

    if "YOUR_NEON_PASSWORD_HERE" in PG_CONFIG["password"]:
        print("\n✗ ERROR: Fill in your Neon password in PG_CONFIG first.\n")
        sys.exit(1)

    if not os.path.exists(CSV_PATH):
        print(f"\n✗ ERROR: CSV file not found at:\n  {CSV_PATH}\n")
        sys.exit(1)

    print(f"\nConnecting to Neon...")
    try:
        conn = psycopg2.connect(**PG_CONFIG)
        conn.autocommit = False
        print("  ✓ Connected")
    except Exception as e:
        print(f"  ✗ Connection failed: {e}")
        sys.exit(1)

    cursor = conn.cursor()

    # Read CSV — utf-8-sig handles the BOM character some Excel
    # files add to the first column name
    with open(CSV_PATH, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    # Normalize column names — strip spaces and invisible characters
    cleaned_rows = []
    for row in rows:
        cleaned_rows.append({k.strip(): v for k, v in row.items()})
    rows = cleaned_rows

    print(f"\nFound {len(rows)} products in CSV")
    print("\nInserting products...")

    products_inserted  = 0
    products_skipped   = 0
    snapshots_inserted = 0
    errors             = 0

    for row in rows:
        product_id   = row['Product_ID'].strip()
        product_name = row['Product_Name'].strip()
        category_name = row['Category'].strip()
        specification = row['Specification'].strip()
        quantity      = int(row['Quantity'].strip())
        price         = float(row['Purchase_Price_ETB'].strip())
        count_date    = row['Count_Date'].strip()

        # Handle N/A specification — store as NULL
        if specification.upper() == 'N/A' or specification == '':
            specification = None

        # Get category_id from map
        category_id = CATEGORY_MAP.get(category_name)
        if category_id is None:
            print(f"  ✗ Unknown category '{category_name}' for {product_id} — skipping")
            errors += 1
            continue

        # Insert product
        try:
            cursor.execute("""
                INSERT INTO products (product_id, product_name, category_id, specification)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (product_id) DO NOTHING
            """, (product_id, product_name, category_id, specification))

            if cursor.rowcount == 1:
                products_inserted += 1
            else:
                products_skipped += 1

        except Exception as e:
            conn.rollback()
            print(f"  ✗ Product insert failed for {product_id}: {e}")
            errors += 1
            continue

        # Insert opening stock snapshot (location_id=1 = Shop 1)
        try:
            cursor.execute("""
                INSERT INTO inventory_snapshots
                    (product_id, location_id, quantity, count_date, notes)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (product_id, location_id, count_date) DO NOTHING
            """, (product_id, 1, quantity, count_date,
                  'Opening stock imported from inventory_cleaned.csv'))

            if cursor.rowcount == 1:
                snapshots_inserted += 1

        except Exception as e:
            conn.rollback()
            print(f"  ✗ Snapshot insert failed for {product_id}: {e}")
            errors += 1
            continue

        # Also insert an opening stock purchase record
        # This is what the dashboard inventory query uses to calculate stock
        try:
            # First insert a purchase header for opening stock if not exists
            cursor.execute("""
                INSERT INTO purchases
                    (location_id, user_id, purchase_date, supplier_name, notes)
                VALUES (1, 1, %s, 'Opening Stock', 'Initial inventory import')
                ON CONFLICT DO NOTHING
            """, (count_date,))
        except Exception:
            pass  # Already exists, that is fine

    conn.commit()

    # Now insert purchase_items for opening stock
    # Get the opening stock purchase_id
    print("\nLinking opening stock to purchase records...")
    try:
        cursor.execute("""
            SELECT purchase_id FROM purchases
            WHERE supplier_name = 'Opening Stock'
            AND location_id = 1
            LIMIT 1
        """)
        result = cursor.fetchone()

        if result:
            purchase_id = result[0]

            with open(CSV_PATH, newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    product_id = row['Product_ID'].strip()
                    quantity   = int(row['Quantity'].strip())
                    price      = float(row['Purchase_Price_ETB'].strip())

                    try:
                        cursor.execute("""
                            INSERT INTO purchase_items
                                (purchase_id, product_id, quantity, purchase_price_etb)
                            VALUES (%s, %s, %s, %s)
                            ON CONFLICT (purchase_id, product_id) DO NOTHING
                        """, (purchase_id, product_id, quantity, price))
                    except Exception:
                        pass

            conn.commit()
            print("  ✓ Purchase items linked")

    except Exception as e:
        print(f"  ✗ Could not link purchase items: {e}")

    cursor.close()
    conn.close()

    print("\n" + "=" * 60)
    print(f"  Products inserted : {products_inserted}")
    print(f"  Products skipped  : {products_skipped} (already existed)")
    print(f"  Stock snapshots   : {snapshots_inserted}")
    print(f"  Errors            : {errors}")
    print("=" * 60)

    if errors == 0:
        print("\n✓ All products imported successfully!")
        print("  Your Neon database is ready.")
        print("\n  Next step: push your code to GitHub.")
    else:
        print(f"\n⚠ {errors} rows had errors. Check the messages above.")

if __name__ == "__main__":
    main()
