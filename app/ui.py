"""Small helpers shared by all Streamlit pages."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
for p in (APP_DIR, ROOT / "ai", ROOT / "db"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import db_utils as db  # noqa: E402


@st.cache_resource
def _con_for(path: str):
    return db.get_conn()


def get_con():
    """One shared SQLite connection per database file (tests use a copy via JETKIZ_DB)."""
    return _con_for(str(db.db_path()))


def header(title: str, role: str, caption: str = "") -> None:
    st.title(title)
    st.caption(f"Role: **{role}** · {caption}" if caption else f"Role: **{role}**")


def money(x) -> str:
    return f"{x:,.0f} KZT".replace(",", " ") if x is not None else "-"


def pct(x) -> str:
    return f"{100 * x:.1f}%" if x is not None else "-"
