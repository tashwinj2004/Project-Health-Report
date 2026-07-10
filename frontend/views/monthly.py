"""
Monthly portfolio overview — standalone Streamlit page.
With caching for fast switching and default 'Select a project' dropdowns.
"""
from __future__ import annotations
import plotly.graph_objects as go
import streamlit as st
from frontend.api_client import get_projects_cached, get_report_cached, authenticated_get

_COLOR_NUM = {"GREEN": 1, "AMBER": 2, "RED": 3}
_COLOR_HEX = {"GREEN": "#27ae60", "AMBER": "#f39c12", "RED": "#e74c3c"}
_COLOR_BG  = {"GREEN": "#0d2e1a", "AMBER": "#2e200a", "RED": "#2e0d0d"}

st.title("📈 Monthly Portfolio Overview")

token = st.session_state.get("token", "")
if not token:
    st.error("Not logged in."); st.stop()

# ── Load projects (cached) ────────────────────────────────────────────
projects = get_projects_cached(token)
if not projects:
    st.info("No projects registered yet. Go to **Admin** to add one.")
    st.stop()

project_ids = [p["project_id"] for p in projects]

# ── Cross-project summary table ───────────────────────────────────────
st.subheader("📊 Cross-Project Health Summary")
rows = []
for p in projects:
    pid = p["project_id"]
    rep = get_report_cached(token, pid)
    if rep:
        m = rep.get("metrics", {})
        rag = rep.get("rag_color", "—")
        rows.append({
            "Project":      pid.replace("_", " ").title(),
            "RAG":          rag,
            "Manager":      m.get("manager_name") or "—",
            "Stage":        (m.get("project_stage") or "—")[:35],
            "Completion":   f"{m.get('completion_rate', 0)*100:.0f}%",
            "Velocity":     f"{(m.get('velocity_deficit') or 0)*100:+.1f}%",
            "Max Delay":    f"{m.get('max_delay_days', 0)}d",
            "At-Risk":      m.get("at_risk_tasks", 0),
            "Trajectory":   m.get("timeline_trajectory", "—"),
        })

if rows:
    st.dataframe(rows, use_container_width=True, hide_index=True)
else:
    st.info("No reports generated yet. Go to Weekly View → Generate Report.")

# ── RAG History Chart ─────────────────────────────────────────────────
st.divider()
st.subheader("📉 RAG Status History")

hist_options = ["— Select a project —"] + project_ids
hist_sel = st.selectbox("Project for history", options=hist_options, index=0, key="hist_sel")

if hist_sel != "— Select a project —":
    rep = get_report_cached(token, hist_sel)
    if rep:
        rag = rep.get("rag_color", "GREEN")
        m   = rep.get("metrics", {})
        ts_raw = rep.get("timestamp", "")
        # Format timestamp properly
        try:
            from datetime import datetime
            ts = datetime.fromisoformat(ts_raw).strftime("%Y-%m-%d") if ts_raw else "Latest"
        except Exception:
            ts = ts_raw[:10] if ts_raw else "Latest"

        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=[ts],
            y=[_COLOR_NUM.get(rag, 1)],
            marker_color=_COLOR_HEX.get(rag, "#888"),
            name=rag,
            width=0.4,
        ))
        fig.update_layout(
            yaxis=dict(
                tickvals=[1, 2, 3],
                ticktext=["🟢 GREEN", "🟡 AMBER", "🔴 RED"],
                range=[0, 3.8],
                gridcolor="#1e3040",
                color="#c0d0e0",
            ),
            xaxis=dict(color="#c0d0e0", gridcolor="#1e3040"),
            xaxis_title="Report Date",
            yaxis_title="RAG Status",
            height=320,
            paper_bgcolor="#0b1622",
            plot_bgcolor="#0b1622",
            font=dict(color="#c0d0e0", size=12),
            showlegend=False,
            margin=dict(l=20, r=20, t=30, b=20),
        )
        st.plotly_chart(fig, use_container_width=True)

        # KPI summary below chart
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Completion",    f"{m.get('completion_rate',0)*100:.0f}%")
        c2.metric("Max Delay",     f"{m.get('max_delay_days',0)}d")
        c3.metric("At-Risk Tasks", m.get("at_risk_tasks", 0))
        c4.metric("Velocity",      f"{(m.get('velocity_deficit') or 0)*100:+.1f}%")
    else:
        st.info(f"No report found for '{hist_sel}'. Generate one in Weekly View.")
else:
    st.markdown(
        '<div style="color:#4a6a8a;text-align:center;padding:30px;font-size:0.95em;">'
        '👆 Select a project to view its RAG history chart.'
        '</div>', unsafe_allow_html=True
    )

# ── Download Presentation (.pptx) ────────────────────────────────────
st.divider()
st.subheader("📥 Download Executive Presentation")
st.caption("Downloads a business-grade Microsoft PowerPoint (.pptx) file — ready to present to executives.")

# ── Portfolio Synthesis (cross-project) ──────────────────────────
st.markdown(
    '<div style="background:#0e1e2e;border:1px solid #1e3040;border-radius:8px;'
    'padding:14px 18px;margin-bottom:16px;">'
    '<div style="color:#00aaff;font-weight:700;font-size:1em;margin-bottom:6px;">'
    '📊 Portfolio Synthesis (All Projects Combined)</div>'
    '<div style="color:#8ab0cc;font-size:0.85em;line-height:1.5;">'
    'One combined executive presentation covering <b>all projects</b> — '
    'identifies trends, emerging risks, and strategic recommendations <b>across the portfolio</b>. '
    'This is the Phase 3 deliverable.'
    '</div></div>',
    unsafe_allow_html=True,
)
if st.button("📊 Download Portfolio Synthesis (.pptx)", type="primary", use_container_width=True):
    with st.spinner("Generating cross-project synthesis presentation..."):
        dr = authenticated_get("/report/portfolio/download")
    if dr.status_code == 200:
        st.download_button(
            label="💾 Save zycus_portfolio_synthesis.pptx",
            data=dr.content,
            file_name="zycus_portfolio_synthesis.pptx",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            key="portfolio_dl",
        )
        st.success("✅ Cross-project portfolio presentation ready — click above to save!")
    else:
        st.error(f"Failed: {dr.text}")

st.divider()
st.subheader("📥 Individual Project Presentation")

dl_options = ["— Select a project —"] + project_ids
dl_proj = st.selectbox("Project", options=dl_options, index=0, key="dl_proj")

if dl_proj == "— Select a project —":
    st.markdown(
        '<div style="color:#4a6a8a;text-align:center;padding:20px;font-size:0.95em;">'
        '👆 Select a project to download its presentation.'
        '</div>', unsafe_allow_html=True
    )
else:
    col_btn1, col_btn2 = st.columns([1, 1])
    with col_btn1:
        if st.button("📊 Download .pptx (PowerPoint)", type="primary", use_container_width=True):
            dr = authenticated_get(f"/report/download/{dl_proj}")
            if dr.status_code == 200:
                ct = dr.headers.get("content-type", "")
                is_pptx = "presentationml" in ct or len(dr.content) > 20000
                ext  = "pptx" if is_pptx else "html"
                mime = ("application/vnd.openxmlformats-officedocument"
                        ".presentationml.presentation" if is_pptx else "text/html")
                fname = f"{dl_proj}_health_report.{ext}"
                st.download_button(
                    label=f"💾 Save {fname}",
                    data=dr.content,
                    file_name=fname,
                    mime=mime,
                    key="save_pptx",
                )
                if is_pptx:
                    st.success(f"✅ **PowerPoint ready** — click above to save `{fname}`")
                else:
                    st.warning("PPTX not ready — downloading HTML version. Generate a report first.")
            else:
                st.error("Presentation not found. Go to **Weekly View** → select this project → **Generate Report** first.")
    with col_btn2:
        st.markdown(
            '<div style="background:#0e1e2e;border-radius:8px;padding:12px;'
            'font-size:0.82em;color:#8ab0cc;border:1px solid #1e3040;">'
            '<b>📋 What\'s inside the PowerPoint:</b><br>'
            '• Title slide with RAG status<br>'
            '• Executive summary + narrative<br>'
            '• KPI dashboard (8 metrics)<br>'
            '• Schedule performance chart<br>'
            '• Risk register & blockers<br>'
            '• Strategic recommendations<br>'
            '• Appendix with full metrics'
            '</div>',
            unsafe_allow_html=True,
        )
