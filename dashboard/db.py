"""
db.py — Shared database connection module (PostgreSQL / Neon)
Uses psycopg version 3 (import name: psycopg) which has pre-built
wheels for Python 3.14 and works on Streamlit Community Cloud.
"""

import os
import streamlit as st
import psycopg
import psycopg.rows
import pandas as pd


def _get_connection_string() -> str:
    """
    Build connection string. Tries three sources in order:
    1. st.secrets["postgresql"]["url"] — a full connection string
    2. st.secrets["postgresql"] individual fields
    3. Environment variable DATABASE_URL
    """
    # Try full connection string first
    try:
        url = st.secrets["postgresql"]["url"]
        if url:
            return str(url)
    except (KeyError, FileNotFoundError, AttributeError):
        pass

    # Try environment variable
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url

    # Try individual fields
    try:
        db   = st.secrets["postgresql"]
        host = str(db["host"])
        port = str(db.get("port", 5432))
        user = str(db["user"])
        pwd  = str(db["password"])
        name = str(db["dbname"])
        return f"postgresql://{user}:{pwd}@{host}:{port}/{name}?sslmode=require"
    except (KeyError, FileNotFoundError, AttributeError):
        pass

    raise RuntimeError(
        "Database credentials not found. "
        "Add [postgresql] with host/user/password/dbname to Streamlit Secrets."
    )


def _get_db_config() -> dict:
    try:
        db = st.secrets["postgresql"]
        return {
            "host":            str(db["host"]),
            "port":            int(db.get("port", 5432)),
            "user":            str(db["user"]),
            "password":        str(db["password"]),
            "dbname":          str(db["dbname"]),
            "sslmode":         "require",
            "connect_timeout": 30,
        }
    except (KeyError, FileNotFoundError, AttributeError):
        pass

    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return {"conninfo": url}

    raise RuntimeError(
        "Database credentials not found. "
        "Add [postgresql] with host/user/password/dbname to Streamlit Secrets."
    )


def get_connection():
    try:
        config = _get_db_config()
        conn   = psycopg.connect(**config)
        return conn
    except RuntimeError as e:
        st.error(f"⚙️ Configuration error: {e}")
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
        if not conn.closed:
            conn.close()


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
        if not conn.closed:
            conn.close()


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
        if not conn.closed:
            conn.close()


def test_connection() -> bool:
    try:
        config = _get_db_config()
        conn   = psycopg.connect(**config)
        ok     = not conn.closed
        conn.close()
        return ok
    except Exception:
        return False
