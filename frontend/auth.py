"""JWT login / logout with beautiful animated UI."""
from __future__ import annotations
import httpx
import streamlit as st
from frontend.config import BACKEND_URL


def login_page() -> None:
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"] {
        background: linear-gradient(135deg, #0d1b2a 0%, #1b2b3c 40%, #0a1628 100%);
    }
    [data-testid="stHeader"] { background: transparent; }
    .login-card {
        background: rgba(27,43,60,0.85);
        border: 1px solid #00aaff44;
        border-radius: 18px;
        padding: 40px 36px 32px 36px;
        box-shadow: 0 8px 40px #00aaff22, 0 2px 8px #000a;
        backdrop-filter: blur(10px);
    }
    .login-title {
        font-size: 2.2em; font-weight: 800; color: #e0f0ff;
        text-align: center; margin-bottom: 4px; letter-spacing: 1px;
    }
    .login-sub {
        font-size: 0.95em; color: #5090b0;
        text-align: center; margin-bottom: 28px;
    }
    .glow-dot { color: #00aaff; }
    input[type="text"], input[type="password"] {
        background: #0d1b2a !important;
        border: 1.5px solid #1e3a5a !important;
        border-radius: 8px !important;
        color: #e0f0ff !important;
    }
    .stButton button {
        background: linear-gradient(90deg,#0070cc,#00aaff) !important;
        color: white !important; font-weight: 700 !important;
        border-radius: 8px !important; border: none !important;
        padding: 10px 0 !important; font-size: 1em !important;
        width: 100% !important;
        box-shadow: 0 4px 20px #00aaff44 !important;
        transition: all 0.2s !important;
    }
    .stButton button:hover {
        background: linear-gradient(90deg,#0090ee,#00ccff) !important;
        box-shadow: 0 6px 28px #00aaff66 !important;
    }
    </style>
    """, unsafe_allow_html=True)

    # Animated header
    st.markdown("""
    <div style="text-align:center;padding:40px 0 10px 0;">
      <div style="font-size:3.5em;">📊</div>
      <div style="font-size:1.6em;font-weight:800;color:#e0f0ff;letter-spacing:2px;">
        ZYCUS <span style="color:#00aaff;">HEALTH</span> DASHBOARD
      </div>
      <div style="color:#4a7a9a;font-size:0.9em;margin-top:4px;">
        AI-Powered Project Health Reporting Agent
      </div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 1.4, 1])
    with col2:
        st.markdown('<div class="login-card">', unsafe_allow_html=True)
        st.markdown('<div class="login-title">🔐 Sign In</div>', unsafe_allow_html=True)
        st.markdown('<div class="login-sub">Enter your credentials to continue</div>', unsafe_allow_html=True)

        with st.form("login_form"):
            username = st.text_input("Username", placeholder="Enter username")
            password = st.text_input("Password", type="password", placeholder="Enter password")
            submitted = st.form_submit_button("Sign In →", use_container_width=True)

        if submitted:
            _do_login(username, password)

        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("""
    <div style="text-align:center;color:#2a4a6a;font-size:0.78em;margin-top:30px;">
      Zycus Professional Services · Project Health Intelligence Platform · Confidential
    </div>
    """, unsafe_allow_html=True)


def _do_login(username: str, password: str) -> None:
    if not username or not password:
        st.error("Please enter both username and password.")
        return
    try:
        resp = httpx.post(
            f"{BACKEND_URL}/auth/token",
            data={"username": username, "password": password},
            timeout=10,
        )
        if resp.status_code == 200:
            token = resp.json()["access_token"]
            st.session_state["token"] = token
            st.session_state["username"] = username
            # Get user role
            me = httpx.get(f"{BACKEND_URL}/auth/me",
                           headers={"Authorization": f"Bearer {token}"}, timeout=5)
            if me.status_code == 200:
                st.session_state["role"] = me.json().get("role", "viewer")
            st.rerun()
        else:
            st.error("Invalid username or password.")
    except Exception as exc:
        st.error(f"Could not reach the backend: {exc}")


def logout() -> None:
    for key in ["token", "username", "role"]:
        st.session_state.pop(key, None)
    st.rerun()


def is_logged_in() -> bool:
    return bool(st.session_state.get("token"))


def is_admin() -> bool:
    return st.session_state.get("role", "viewer") == "admin"
