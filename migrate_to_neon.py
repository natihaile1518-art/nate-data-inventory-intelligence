"""
migrate_to_neon.py
==================
One-time migration script: reads every row from your Railway MySQL
database and writes it into your Neon PostgreSQL database.

HOW TO USE
----------
1.  Install dependencies (run once in your terminal):
        pip install mysql-connector-python psycopg2-binary

2.  Fill in YOUR credentials in the two CONFIG blocks below.
    - MYSQL_CONFIG  → your Railway MySQL connection details
    - PG_CONFIG     → your Neon PostgreSQL connection details

3.  Run the script:
        python migrate_to_neon.py

4.  The script will:
    - Connect to both databases
    - Copy every table in dependency order
    - Skip rows that already exist (safe to re-run)
    - Print a progress summary for each table
    - Report any errors without stopping the whole migration

5.  After it finishes successfully, update your app to use
    the Neon credentials and deploy.

SAFETY NOTES
------------
- This script only READs from Railway — it never deletes anything.
- It uses INSERT ... ON CONFLICT DO NOTHING for PostgreSQL, so
  running it twice will not create duplicate rows.
- Keep Railway running until you have confirmed the app works
  on Neon. Only then can you delete the Railway service.
"""

import sys
import mysql.connector
import psycopg2
import psycopg2.extras
from decimal import Decimal
from datetime import date, datetime

# ==============================================================
# STEP 1 — FILL IN YOUR CREDENTIALS HERE
# ==============================================================

MYSQL_CONFIG = {
    "host":     "YOUR_RAILWAY_HOST",
    "port":     3306,
    "user":     "root",
    "password": "YOUR_RAILWAY_PASSWORD",
    "database": "railway",
    ...
}




PG_CONFIG = {
    "host":     "ep-shy-paper-bhevtn3v-pooler.c-10.eu-central-1.aws.neon.tech",
    "port":     5432,
    "user":     "neondb_owner",
    "password": "YOUR_NEON_PASSWORD",
    "dbname":   "neondb",
    ...
}

# ==============================================================
# MIGRATION ENGINE — do not edit below this line
# ==============================================================

def connect_mysql():
    print("Connecting to Railway MySQL...")
    try:
        conn = mysql.connector.connect(**MYSQL_CONFIG)
        print("  ✓ Railway MySQL connected")
        return conn
    except Exception as e:
        print(f"  ✗ Railway MySQL connection failed: {e}")
        sys.exit(1)


def connect_postgres():
    print("Connecting to Neon PostgreSQL...")
    try:
        conn = psycopg2.connect(**PG_CONFIG)
        conn.autocommit = False
        print("  ✓ Neon PostgreSQL connected")
        return conn
    except Exception as e:
        print(f"  ✗ Neon PostgreSQL connection failed: {e}")
        sys.exit(1)


def fetch_all_mysql(mysql_conn, sql):
    """Read all rows from MySQL and return as a list of dicts."""
    cursor = mysql_conn.cursor(dictionary=True)
    cursor.execute(sql)
    rows = cursor.fetchall()
    cursor.close()
    return rows


def coerce_row(row):
    """
    Convert MySQL-specific types to Python-native types that
    psycopg2 can safely pass to PostgreSQL.
    - bytearray → int  (MySQL returns TINYINT as bytearray sometimes)
    - Decimal   → float
    - datetime  → keep as-is (psycopg2 handles it)
    """
    clean = {}
    for k, v in row.items():
        if isinstance(v, bytearray):
            clean[k] = int.from_bytes(v, "little")
        elif isinstance(v, Decimal):
            clean[k] = float(v)
        else:
            clean[k] = v
    return clean


def migrate_table(mysql_conn, pg_conn, table, sql_select, sql_insert, conflict_cols):
    """
    Copy one table from MySQL to PostgreSQL.

    Parameters
    ----------
    table         : table name string (for display only)
    sql_select    : SELECT query to run against MySQL
    sql_insert    : INSERT ... ON CONFLICT DO NOTHING query for PostgreSQL
    conflict_cols : column names that form the natural key (for conflict detection)
    """
    print(f"\n  Migrating {table}...")

    rows = fetch_all_mysql(mysql_conn, sql_select)
    if not rows:
        print(f"    → 0 rows in MySQL (table is empty, skipping)")
        return

    print(f"    → {len(rows)} rows found in MySQL")

    pg_cursor = pg_conn.cursor()
    inserted  = 0
    skipped   = 0
    errors    = 0

    for row in rows:
        row = coerce_row(row)
        try:
            pg_cursor.execute(sql_insert, row)
            if pg_cursor.rowcount == 1:
                inserted += 1
            else:
                skipped += 1   # ON CONFLICT DO NOTHING → rowcount = 0
        except Exception as e:
            pg_conn.rollback()
            errors += 1
            print(f"    ✗ Row failed: {row} — {e}")
            # Re-open cursor after rollback
            pg_cursor = pg_conn.cursor()
            continue

    pg_conn.commit()
    pg_cursor.close()
    print(f"    ✓ Inserted: {inserted}  |  Already existed: {skipped}  |  Errors: {errors}")


def reset_sequences(pg_conn):
    """
    After bulk-inserting rows with explicit IDs into SERIAL columns,
    PostgreSQL's internal sequences are out of sync.
    This resets each sequence to max(id)+1 so the next INSERT
    gets the correct next ID.
    """
    print("\n  Resetting PostgreSQL sequences...")
    sequences = [
        ("locations",             "location_id"),
        ("categories",            "category_id"),
        ("users",                 "user_id"),
        ("purchases",             "purchase_id"),
        ("purchase_items",        "item_id"),
        ("sales",                 "sale_id"),
        ("sale_items",            "item_id"),
        ("inventory_adjustments", "adjustment_id"),
    ]
    pg_cursor = pg_conn.cursor()
    for table, col in sequences:
        try:
            pg_cursor.execute(f"""
                SELECT setval(
                    pg_get_serial_sequence('{table}', '{col}'),
                    COALESCE(MAX({col}), 1)
                )
                FROM {table}
            """)
            pg_conn.commit()
            print(f"    ✓ {table}.{col} sequence reset")
        except Exception as e:
            pg_conn.rollback()
            print(f"    ✗ Could not reset {table}.{col}: {e}")
    pg_cursor.close()


def main():
    print("=" * 60)
    print("  Nate Data — Railway MySQL → Neon PostgreSQL Migration")
    print("=" * 60)

    # Validate that placeholders were replaced
    if "YOUR_RAILWAY" in MYSQL_CONFIG["host"] or \
       "YOUR_NEON" in PG_CONFIG["host"]:
        print("\n✗ ERROR: You must fill in your credentials in the")
        print("  MYSQL_CONFIG and PG_CONFIG blocks at the top of")
        print("  this file before running the migration.\n")
        sys.exit(1)

    mysql_conn = connect_mysql()
    pg_conn    = connect_postgres()

    print("\nMigrating tables in dependency order...")

    # ----------------------------------------------------------
    # 1. locations  (no dependencies)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "locations",
        sql_select = "SELECT location_id, location_name, location_type, city, is_active FROM locations",
        sql_insert = """
            INSERT INTO locations (location_id, location_name, location_type, city, is_active)
            VALUES (%(location_id)s, %(location_name)s, %(location_type)s, %(city)s, %(is_active)s)
            ON CONFLICT (location_id) DO NOTHING
        """,
        conflict_cols = ["location_id"],
    )

    # ----------------------------------------------------------
    # 2. categories  (no dependencies)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "categories",
        sql_select = "SELECT category_id, category_name, is_active FROM categories",
        sql_insert = """
            INSERT INTO categories (category_id, category_name, is_active)
            VALUES (%(category_id)s, %(category_name)s, %(is_active)s)
            ON CONFLICT (category_id) DO NOTHING
        """,
        conflict_cols = ["category_id"],
    )

    # ----------------------------------------------------------
    # 3. products  (needs categories)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "products",
        sql_select = "SELECT product_id, product_name, category_id, specification, is_active, created_at FROM products",
        sql_insert = """
            INSERT INTO products (product_id, product_name, category_id, specification, is_active, created_at)
            VALUES (%(product_id)s, %(product_name)s, %(category_id)s, %(specification)s, %(is_active)s, %(created_at)s)
            ON CONFLICT (product_id) DO NOTHING
        """,
        conflict_cols = ["product_id"],
    )

    # ----------------------------------------------------------
    # 4. users  (needs locations)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "users",
        sql_select = "SELECT user_id, full_name, role, location_id, is_active, created_at FROM users",
        sql_insert = """
            INSERT INTO users (user_id, full_name, role, location_id, is_active, created_at)
            VALUES (%(user_id)s, %(full_name)s, %(role)s, %(location_id)s, %(is_active)s, %(created_at)s)
            ON CONFLICT (user_id) DO NOTHING
        """,
        conflict_cols = ["user_id"],
    )

    # ----------------------------------------------------------
    # 5. inventory_snapshots  (needs products + locations)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "inventory_snapshots",
        sql_select = "SELECT snapshot_id, product_id, location_id, quantity, count_date, notes, created_at FROM inventory_snapshots",
        sql_insert = """
            INSERT INTO inventory_snapshots (snapshot_id, product_id, location_id, quantity, count_date, notes, created_at)
            VALUES (%(snapshot_id)s, %(product_id)s, %(location_id)s, %(quantity)s, %(count_date)s, %(notes)s, %(created_at)s)
            ON CONFLICT (product_id, location_id, count_date) DO NOTHING
        """,
        conflict_cols = ["product_id", "location_id", "count_date"],
    )

    # ----------------------------------------------------------
    # 6. purchases  (needs locations + users)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "purchases",
        sql_select = "SELECT purchase_id, location_id, user_id, purchase_date, supplier_name, notes, created_at FROM purchases",
        sql_insert = """
            INSERT INTO purchases (purchase_id, location_id, user_id, purchase_date, supplier_name, notes, created_at)
            VALUES (%(purchase_id)s, %(location_id)s, %(user_id)s, %(purchase_date)s, %(supplier_name)s, %(notes)s, %(created_at)s)
            ON CONFLICT (purchase_id) DO NOTHING
        """,
        conflict_cols = ["purchase_id"],
    )

    # ----------------------------------------------------------
    # 7. purchase_items  (needs purchases + products)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "purchase_items",
        sql_select = "SELECT item_id, purchase_id, product_id, quantity, purchase_price_etb FROM purchase_items",
        sql_insert = """
            INSERT INTO purchase_items (item_id, purchase_id, product_id, quantity, purchase_price_etb)
            VALUES (%(item_id)s, %(purchase_id)s, %(product_id)s, %(quantity)s, %(purchase_price_etb)s)
            ON CONFLICT (purchase_id, product_id) DO NOTHING
        """,
        conflict_cols = ["purchase_id", "product_id"],
    )

    # ----------------------------------------------------------
    # 8. sales  (needs locations + users)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "sales",
        sql_select = "SELECT sale_id, location_id, user_id, sale_date, notes, created_at FROM sales",
        sql_insert = """
            INSERT INTO sales (sale_id, location_id, user_id, sale_date, notes, created_at)
            VALUES (%(sale_id)s, %(location_id)s, %(user_id)s, %(sale_date)s, %(notes)s, %(created_at)s)
            ON CONFLICT (sale_id) DO NOTHING
        """,
        conflict_cols = ["sale_id"],
    )

    # ----------------------------------------------------------
    # 9. sale_items  (needs sales + products)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "sale_items",
        sql_select = "SELECT item_id, sale_id, product_id, quantity_sold, selling_price_etb FROM sale_items",
        sql_insert = """
            INSERT INTO sale_items (item_id, sale_id, product_id, quantity_sold, selling_price_etb)
            VALUES (%(item_id)s, %(sale_id)s, %(product_id)s, %(quantity_sold)s, %(selling_price_etb)s)
            ON CONFLICT (item_id) DO NOTHING
        """,
        conflict_cols = ["item_id"],
    )

    # ----------------------------------------------------------
    # 10. inventory_adjustments  (needs products + locations + users)
    # ----------------------------------------------------------
    migrate_table(
        mysql_conn, pg_conn,
        table      = "inventory_adjustments",
        sql_select = "SELECT adjustment_id, product_id, location_id, user_id, quantity, reason, notes, adjustment_date, created_at FROM inventory_adjustments",
        sql_insert = """
            INSERT INTO inventory_adjustments
                (adjustment_id, product_id, location_id, user_id, quantity, reason, notes, adjustment_date, created_at)
            VALUES
                (%(adjustment_id)s, %(product_id)s, %(location_id)s, %(user_id)s, %(quantity)s,
                 %(reason)s, %(notes)s, %(adjustment_date)s, %(created_at)s)
            ON CONFLICT (adjustment_id) DO NOTHING
        """,
        conflict_cols = ["adjustment_id"],
    )

    # ----------------------------------------------------------
    # Reset sequences so future INSERTs get correct IDs
    # ----------------------------------------------------------
    reset_sequences(pg_conn)

    # ----------------------------------------------------------
    # Clean up
    # ----------------------------------------------------------
    mysql_conn.close()
    pg_conn.close()

    print("\n" + "=" * 60)
    print("  Migration complete.")
    print("  Next steps:")
    print("  1. Verify row counts look correct (see summary above)")
    print("  2. Update Streamlit Cloud Secrets with Neon credentials")
    print("  3. Push the updated code to GitHub")
    print("  4. Confirm the app works on Neon")
    print("  5. Then you can safely delete the Railway service")
    print("=" * 60)


if __name__ == "__main__":
    main()
