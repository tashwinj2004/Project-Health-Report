"""
Streamlit app entry point with beautiful UI and role-based navigation.
Run: python app.py  (or directly: streamlit run frontend/main.py)
"""
import streamlit as st

st.set_page_config(
    page_title="Zycus Health Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Global styles
st.markdown("""
<style>
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0a1628 0%, #0d1b2a 100%);
    border-right: 1px solid #1e3a5a33;
}
[data-testid="stSidebarContent"] { padding: 16px 12px; }
[data-testid="stAppViewContainer"] {
    background: linear-gradient(160deg, #0a1628 0%, #0d1b2a 70%, #101e2e 100%);
}
[data-testid="stHeader"] { background: transparent; }
section[data-testid="stSidebar"] .stButton button {
    background: transparent !important;
    border: 1px solid #1e3a5a !important;
    color: #7aaac8 !important;
    border-radius: 8px !important;
    width: 100% !important;
    text-align: left !important;
}
section[data-testid="stSidebar"] .stButton button:hover {
    background: #1b2b3c !important;
    color: #e0f0ff !important;
    border-color: #00aaff44 !important;
}
.metric-label { color: #5a8aaa !important; font-size: 0.75em !important; }
.metric-value { color: #e0f0ff !important; }
div[data-testid="stMetric"] label { color: #5a8aaa !important; }
div[data-testid="stMetric"] div { color: #e0f0ff !important; }
</style>
""", unsafe_allow_html=True)

from frontend.auth import is_logged_in, login_page, logout, is_admin

if not is_logged_in():
    login_page()
    st.stop()

# ── Sidebar ───────────────────────────────────────────────────────
username = st.session_state.get("username", "User")
role     = st.session_state.get("role", "viewer")
role_badge = "🔴 Admin" if role == "admin" else "🔵 Viewer"

with st.sidebar:
    st.markdown(f"""
    <div style="text-align:center;padding:8px 0 16px 0;">
      <div style="font-size:2.5em;">📊</div>
      <div style="font-size:1.1em;font-weight:800;color:#e0f0ff;letter-spacing:1px;">
        ZYCUS HEALTH
      </div>
      <div style="color:#00aaff;font-size:0.72em;letter-spacing:2px;">
        AI REPORTING AGENT
      </div>
    </div>
    <div style="background:#1b2b3c;border-radius:8px;padding:10px 12px;margin-bottom:14px;
    border:1px solid #1e3a5a44;">
      <div style="color:#5a8aaa;font-size:0.72em;">LOGGED IN AS</div>
      <div style="color:#e0f0ff;font-weight:700;font-size:0.95em;">{username}</div>
      <div style="color:#00aaff;font-size:0.72em;margin-top:2px;">{role_badge}</div>
    </div>
    """, unsafe_allow_html=True)
    st.divider()

# ── Pages ─────────────────────────────────────────────────────────
pages = [
    st.Page("views/weekly.py",  title="Weekly View",  icon="📅", default=True),
    st.Page("views/monthly.py", title="Monthly View", icon="📈"),
]
if role == "admin":
    pages.append(st.Page("views/admin.py", title="Admin", icon="⚙️"))

pg = st.navigation({"Dashboard": pages[:2], "Settings": pages[2:]},
                   position="sidebar")

with st.sidebar:
    st.divider()
    if st.button("🚪 Logout", use_container_width=True):
        logout()

pg.run()
