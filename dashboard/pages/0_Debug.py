import streamlit as st
import os

st.title("Debug — Secrets Check")

st.subheader("st.secrets contents")
try:
    st.write(dict(st.secrets))
except Exception as e:
    st.error(f"Cannot read st.secrets: {e}")

st.subheader("DATABASE_URL environment variable")
url = os.environ.get("DATABASE_URL", "NOT SET")
st.write(url)

st.subheader("All environment variables (filtered)")
for k, v in os.environ.items():
    if any(x in k.upper() for x in ["DB", "PG", "POST", "NEON", "SQL"]):
        st.write(f"{k} = {v[:30]}...")
