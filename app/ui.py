"""Shared helpers for all Streamlit pages: connection, login state, role check, mobile CSS."""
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

BRAND = "#1f7a4d"


@st.cache_resource
def _con_for(path: str):
    return db.get_conn()


def get_con():
    """One shared SQLite connection per database file (tests/cloud can use another file via JETKIZ_DB)."""
    db.ensure_db()
    return _con_for(str(db.db_path()))


# ---------------------------------------------------------------- login state
def current_user() -> dict | None:
    return st.session_state.get("user")


def require_role(*roles: str) -> dict:
    """Role check on EVERY page (not only in the menu). Stops the page if the user may not see it."""
    user = current_user()
    if user is None:
        st.warning("Please log in first.")
        st.stop()
    if user["role"] not in roles:
        st.error(f"⛔ Access denied. This page is for: {', '.join(roles)}. You are logged in as **{user['role']}**.")
        st.stop()
    return user


def logout() -> None:
    for k in list(st.session_state.keys()):
        del st.session_state[k]


# ---------------------------------------------------------------- cart (customer)
def cart() -> dict[int, int]:
    return st.session_state.setdefault("cart", {})


def cart_count() -> int:
    return sum(cart().values())


# ---------------------------------------------------------------- formatting
def money(x) -> str:
    return f"{x:,.0f} ₸".replace(",", " ") if x is not None else "-"


def pct(x) -> str:
    return f"{100 * x:.1f}%" if x is not None else "-"


def header(title: str, role: str, caption: str = "") -> None:
    st.title(title)
    st.caption(f"Role: **{role}**" + (f" · {caption}" if caption else ""))


def inject_css() -> None:
    st.markdown(f"""
<style>
/* mobile-first: big touch targets, no tiny text */
.stButton > button, .stFormSubmitButton > button {{ min-height: 2.9rem; font-size: 1.02rem; border-radius: 10px; }}
div[data-testid="stMetricValue"] {{ font-size: 2.1rem; }}
.jm-badge {{ display:inline-block; padding:2px 10px; border-radius:12px; font-size:0.85rem; font-weight:600; }}
.jm-ok {{ background:#d9f2e3; color:#14532d; }} .jm-low {{ background:#ffe9c7; color:#7a4a00; }}
.jm-out {{ background:#fde0e0; color:#8a1c1c; }} .jm-info {{ background:#e3edff; color:#173d8a; }}
.jm-test {{ background:#fff3cd; border:2px dashed #b58900; padding:10px 14px; border-radius:10px; font-weight:700; color:#6b4e00; }}
.jm-step-done {{ color:#14532d; }} .jm-step-todo {{ color:#9a9a9a; }}
@media (max-width: 640px) {{ h1 {{ font-size: 1.6rem !important; }} .block-container {{ padding: 1rem 0.8rem 3rem; }} }}
</style>""", unsafe_allow_html=True)


def badge(text: str, kind: str = "info") -> str:
    return f'<span class="jm-badge jm-{kind}">{text}</span>'


def test_mode_banner() -> None:
    st.markdown('<div class="jm-test">🧪 TEST MODE — no real money. Use test card 4242 4242 4242 4242. '
                'Kaspi is simulated. Real card data is never stored.</div>', unsafe_allow_html=True)


def timeline(steps: list[tuple[str, str | None]]) -> None:
    for label, t in steps:
        if t:
            st.markdown(f'<div class="jm-step-done">✅ <b>{label}</b> · {t[11:16]} <span style="color:#777">({t[:10]})</span></div>',
                        unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="jm-step-todo">⬜ {label}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------- AI forecast (cached)
@st.cache_data(show_spinner="Training the demand model…", ttl=900)
def ai_forecast(db_file: str, day: str):
    """Demand forecast for the next 21 days (cached; the key contains the day)."""
    import forecast
    return forecast.forecast_demand(db.get_conn(), horizon=21)


@st.cache_data(show_spinner="Testing the model on the last 3 weeks…", ttl=3600)
def ai_evaluation(db_file: str, day: str):
    import forecast
    return forecast.evaluate(db.get_conn())


def forecast_by_product() -> dict[int, list[float]]:
    import forecast
    fc = ai_forecast(str(db.db_path()), db.today_str())
    return forecast.forecast_dict(fc)
