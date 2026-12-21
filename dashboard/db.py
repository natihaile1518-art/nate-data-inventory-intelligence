"""
db.py — Shared database connection module (PostgreSQL / Neon)
=============================================================
All pages import get_connection(), run_query(), run_insert(),
and run_update() from here.

Credentials are read from st.secrets["postgresql"] —
set in Streamlit Cloud → App Settings → Secrets,
or locally in dashboard/.streamlit/secrets.toml.
"""

import os
import streamlit as st
import psycopg2
import psycopg2.extras
import pandas as pd


# ------------------------------------------------------------------
# CREDENTIAL RESOLUTION
# ------------------------------------------------------------------

def _get_db_config() -> dict:
    """
    Build the psycopg2.connect() keyword-argument dict.
    Reads from st.secrets["postgresql"] first, then os.environ.
    Raises RuntimeError with a clear message if anything is missing.
    """
    def _read(secret_key: str, env_key: str) -> str:
        try:
            val = st.secrets["postgresql"][secret_key]
            if val:
                return str(val)
        except (KeyError, FileNotFoundError):
            pass
        val = os.environ.get(env_key, "").strip()
        if val:
            return val
        raise RuntimeError(
            f"Missing credential '{secret_key}'. "
            f"Add it under [postgresql] in .streamlit/secrets.toml "
            f"or set the environment variable '{env_key}'."
        )

    return {
        "host":            _read("host",     "PG_HOST"),
        "port":            int(_read("port", "PG_PORT")),
        "user":            _read("user",     "PG_USER"),
        "password":        _read("password", "PG_PASSWORD"),
        "dbname":          _read("dbname",   "PG_DBNAME"),
        "sslmode":         "require",   # Neon requires SSL
        "connect_timeout": 30,          # generous timeout for cold starts
    }


# ------------------------------------------------------------------
# CONNECTION FACTORY
# ------------------------------------------------------------------

def get_connection():
    """
    Open and return a new psycopg2 connection.
    Returns None and shows st.error() on failure.
    Caller must close the connection in a finally block.
    """
    try:
        config = _get_db_config()
        conn   = psycopg2.connect(**config)
        return conn
    except RuntimeError as e:
        st.error(f"⚙️ Configuration error: {e}")
        return None
    except psycopg2.Error as e:
        st.error(f"Database connection failed: {e}")
        return None
    except Exception as e:
        st.error(f"Unexpected connection error: {e}")
        return None


# ------------------------------------------------------------------
# QUERY HELPERS
# ------------------------------------------------------------------

def run_query(sql: str, params: tuple = None) -> pd.DataFrame:
    """
    Execute a SELECT and return results as a DataFrame.
    Returns an empty DataFrame on failure.
    """
    conn   = get_connection()
    if conn is None:
        return pd.DataFrame()

    cursor = None
    try:
        # RealDictCursor returns rows as dicts, same as MySQL's dictionary=True
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cursor.execute(sql, params or ())
        rows = cursor.fetchall()
        return pd.DataFrame([dict(r) for r in rows]) if rows else pd.DataFrame()
    except psycopg2.Error as e:
        st.error(f"Query failed: {e}")
        return pd.DataFrame()
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn and conn.closed == 0:
            conn.close()


def run_insert(sql: str, params: tuple) -> int | None:
    """
    Execute an INSERT ... RETURNING id and return the new row's id.
    Returns None on failure.
    Commits on success, rolls back on failure.

    NOTE: PostgreSQL does not have lastrowid. The INSERT queries
    in the page files must end with RETURNING <id_column>.
    """
    conn   = get_connection()
    if conn is None:
        return None

    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        result = cursor.fetchone()
        conn.commit()
        return result[0] if result else None
    except psycopg2.Error as e:
        st.error(f"Insert failed: {e}")
        try:
            conn.rollback()
        except Exception:
            pass
        return None
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn and conn.closed == 0:
            conn.close()


def run_update(sql: str, params: tuple) -> bool:
    """
    Execute an UPDATE or DELETE.
    Returns True on success, False on failure.
    """
    conn   = get_connection()
    if conn is None:
        return False

    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit()
        return True
    except psycopg2.Error as e:
        st.error(f"Update failed: {e}")
        try:
            conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn and conn.closed == 0:
            conn.close()


def test_connection() -> bool:
    """
    Silent health check. Returns True if a connection opens cleanly.
    Used by the sidebar status widget — does not show error messages.
    """
    try:
        config = _get_db_config()
        conn   = psycopg2.connect(**config)
        ok     = conn.closed == 0
        conn.close()
        return ok
    except Exception:
        return False
