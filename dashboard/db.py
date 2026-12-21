"""
db.py — Shared database connection module (PostgreSQL / Neon)
Connects using a full connection URL string for maximum compatibility.
"""

import os
import streamlit as st
import psycopg
import psycopg.rows
import pandas as pd


def _get_url() -> str:
    """
    Returns a PostgreSQL connection URL.
    Tries st.secrets["postgresql"] first, then DATABASE_URL env var.
    """
    try:
        db = st.secrets["postgresql"]
        host     = str(db["host"])
        port     = str(db.get("port", 5432))
        user     = str(db["user"])
        password = str(db["password"])
        dbname   = str(db["dbname"])
        return f"postgresql://{user}:{password}@{host}:{port}/{dbname}?sslmode=require&connect_timeout=30"
    except Exception:
        pass

    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url

    raise RuntimeError(
        "Database credentials not found. "
        "Add [postgresql] section to Streamlit App Settings → Secrets."
    )


def get_connection():
    try:
        url  = _get_url()
        conn = psycopg.connect(url)
        return conn
    except RuntimeError as e:
        st.error(f"⚙️ {e}")
        return None
    except Exception as e:
        st.error(f"Database connection failed: {e}")
        return None


def run_query(sql: str, params: tuple = None) -> pd.DataFrame:
    conn = get_connection()
    if conn is None:
        return pd.DataFrame()
    try:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cursor:
            cursor.execute(sql, params or ())
            rows = cursor.fetchall()
            return pd.DataFrame(rows) if rows else pd.DataFrame()
    except Exception as e:
        st.error(f"Query failed: {e}")
        return pd.DataFrame()
    finally:
        try:
            conn.close()
        except Exception:
            pass


def run_insert(sql: str, params: tuple):
    conn = get_connection()
    if conn is None:
        return None
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
            result = cursor.fetchone()
            conn.commit()
            return result[0] if result else None
    except Exception as e:
        st.error(f"Insert failed: {e}")
        try:
            conn.rollback()
        except Exception:
            pass
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def run_update(sql: str, params: tuple) -> bool:
    conn = get_connection()
    if conn is None:
        return False
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
            conn.commit()
            return True
    except Exception as e:
        st.error(f"Update failed: {e}")
        try:
            conn.rollback()
        except Exception:
            pass
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def test_connection() -> bool:
    try:
        url  = _get_url()
        conn = psycopg.connect(url)
        conn.close()
        return True
    except Exception:
        return False
