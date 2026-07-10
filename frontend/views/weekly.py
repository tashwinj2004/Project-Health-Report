"""
Weekly Project Health — standalone Streamlit page.
Shows rich metrics card + structured LLM narrative.
"""
from __future__ import annotations
import time
from datetime import datetime
import streamlit as st
from frontend.api_client import (authenticated_get, authenticated_post,
                                  get_projects_cached, get_report_cached, invalidate_cache)

# ── Page styles ───────────────────────────────────────────────────
st.markdown("""
<style>
[data-testid="stAppViewContainer"] {
    background: linear-gradient(160deg, #0a1628 0%, #0d1b2a 70%, #101e2e 100%);
}
div[data-testid="stMetric"] {
    background: #1b2b3c; border-radius: 8px; padding: 10px 14px;
    border: 1px solid #1e3a5a44;
}
div[data-testid="stMetric"] label { color: #5a8aaa !important; }
div[data-testid="stMetric"] div[data-testid="stMetricValue"] { color: #e0f0ff !important; }
.stProgress > div > div { background: linear-gradient(90deg,#0070cc,#00aaff) !important; }
</style>
""", unsafe_allow_html=True)

# ── Color maps ──────────────────────────────────────────────────────
_BADGE_BG   = {"GREEN": "#27ae60", "AMBER": "#f39c12", "RED": "#e74c3c"}
_CARD_BG    = {"GREEN": "#0d2e1a", "AMBER": "#2e200a", "RED": "#2e0d0d"}
_SENT_FG    = {"Green": "#2ecc71", "Amber": "#f1c40f",  "Red": "#e74c3c",  "Neutral": "#aaa"}
_SENT_BG    = {"Green": "#0d2e1a", "Amber": "#2e200a",  "Red": "#2e0d0d",  "Neutral": "#222"}

def _badge(text, color, small=False):
    bg   = _BADGE_BG.get(color, "#555")
    size = "0.75em" if small else "0.9em"
    return (
        f'<span style="background:{bg};color:#fff;padding:3px 12px;'
        f'border-radius:12px;font-size:{size};font-weight:700;">{text}</span>'
    )

def _metric(label, value, badge_text="", badge_color=""):
    badge = f'&nbsp;{_badge(badge_text, badge_color, small=True)}' if badge_text else ""
    return (
        f'<div style="min-width:140px;padding:0 8px;">'
        f'<div style="font-size:0.7em;color:#7a9abc;margin-bottom:3px;'
        f'text-transform:uppercase;letter-spacing:.04em;">{label}</div>'
        f'<div style="font-size:1.05em;font-weight:700;color:#e0ecf8;">{value}{badge}</div>'
        f'</div>'
    )

def _render_narrative(narrative: str):
    """Render ## HEALTH SUMMARY and ## KEY FINDINGS sections with styled HTML."""
    if "## HEALTH SUMMARY" not in narrative and "## KEY FINDINGS" not in narrative:
        st.markdown(narrative)
        return

    sections = narrative.split("##")
    for section in sections:
        section = section.strip()
        if not section:
            continue
        lines   = section.split("\n", 1)
        heading = lines[0].strip()
        body    = lines[1].strip() if len(lines) > 1 else ""

        st.markdown(
            f'<h3 style="color:#e0ecf8;font-size:1em;letter-spacing:.06em;'
            f'text-transform:uppercase;margin:18px 0 8px 0;">{heading}</h3>',
            unsafe_allow_html=True,
        )

        if "KEY FINDINGS" in heading.upper():
            for line in body.split("\n"):
                line = line.strip().lstrip("*-• ").strip()
                if not line:
                    continue
                st.markdown(
                    f'<div style="display:flex;gap:10px;margin:5px 0;align-items:flex-start;">'
                    f'<span style="color:#4a9eda;font-size:1.1em;line-height:1.4;">●</span>'
                    f'<span style="color:#c8d8e8;line-height:1.6;font-size:0.93em;">{line}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown(
                f'<p style="color:#c8d8e8;line-height:1.7;font-size:0.93em;margin:0;">'
                f'{body.replace(chr(10),"<br>")}</p>',
                unsafe_allow_html=True,
            )

# ── Main page ────────────────────────────────────────────────────────
st.markdown(
    '<h1 style="margin-bottom:4px;">📅 Weekly Project Health</h1>',
    unsafe_allow_html=True,
)

token = st.session_state.get("token", "")

# Use cached project list for instant page switching
projects_resp = authenticated_get("/projects/list")
projects      = projects_resp.json() if projects_resp.status_code == 200 else []
# Also warm up the cache
if token:
    projects = get_projects_cached(token) or projects
project_map   = {p["project_id"]: p for p in projects}

if not projects:
    st.info("No projects registered yet. Go to **Admin** to upload your first file.")
    st.stop()

# Dropdown with blank default
options  = ["— Select a project —"] + list(project_map.keys())
selected = st.selectbox("Select Project", options=options, index=0)

if selected == "— Select a project —":
    st.markdown(
        '<div style="text-align:center;color:#4a6a8a;margin-top:80px;font-size:1.05em;">'
        '👆 Pick a project from the dropdown above to view its health report.'
        '</div>',
        unsafe_allow_html=True,
    )
    st.stop()

# ── Load report (cached for speed) ───────────────────────────────────
result_resp = authenticated_get(f"/report/result/{selected}")
rep_data = result_resp.json() if result_resp.status_code == 200 else None
if rep_data is None and token:
    rep_data = get_report_cached(token, selected)

if rep_data is None:
    st.markdown(
        '<div style="background:#111e2d;border-radius:10px;padding:28px;'
        'text-align:center;color:#6a8aaa;margin:20px 0;">'
        '📊 No health report found yet.<br>'
        '<span style="font-size:0.85em;">Click <b>Generate Report</b> below to run the pipeline.</span>'
        '</div>',
        unsafe_allow_html=True,
    )
else:
    report      = rep_data
    rag         = report.get("rag_color", "GREEN")
    m           = report.get("metrics", {})
    narrative   = report.get("narrative", "")
    source_file = report.get("source_file", "")
    ts_raw      = report.get("timestamp", "")
    try:
        ts = datetime.fromisoformat(ts_raw).strftime("%Y-%m-%d") if ts_raw else ""
    except Exception:
        ts = ts_raw[:10] if ts_raw else ""

    # Pull rich metrics with sensible defaults
    manager     = m.get("manager_name")  or "—"
    stage       = m.get("project_stage") or "—"
    completion  = m.get("completion_rate", 0.0)  or 0.0
    expected    = m.get("expected_completion_rate", completion) or completion
    velocity    = m.get("velocity_deficit", 0.0) or 0.0
    at_risk     = m.get("at_risk_tasks", 0)      or 0
    on_hold     = m.get("tasks_on_hold", 0)      or 0
    max_delay   = m.get("max_delay_days", 0)     or 0
    sent_score  = m.get("sentiment_score", 0.5)  or 0.5
    sent_label  = m.get("sentiment_label", "Neutral") or "Neutral"
    blockers    = m.get("active_blockers", [])   or []

    card_bg   = _CARD_BG.get(rag, "#111e2d")
    sent_fg   = _SENT_FG.get(sent_label, "#aaa")
    sent_bg   = _SENT_BG.get(sent_label, "#222")

    # ── Title row ─────────────────────────────────────────────────────
    c_title, c_badge = st.columns([6, 1])
    with c_title:
        st.markdown(
            f'<h2 style="margin:0;color:#e8f0f8;font-size:1.5em;">'
            f'{selected.replace("_"," ").title()}</h2>',
            unsafe_allow_html=True,
        )
    with c_badge:
        st.markdown(
            f'<div style="text-align:right;padding-top:4px;">{_badge(rag, rag)}</div>',
            unsafe_allow_html=True,
        )

    # ── Metric card ───────────────────────────────────────────────────
    row1 = (
        _metric("Manager",             manager)
        + _metric("Stage",             stage)
        + _metric("Completion",        f"{completion*100:.0f}%")
        + _metric("Schedule (max delay)", f"{max_delay}d", rag, rag)
    )
    vel_sign = f"{velocity*100:+.1f}%"
    row2 = (
        _metric("Velocity deficit", vel_sign)
        + _metric("At-Risk tasks",  str(at_risk))
        + _metric("On Hold",        str(on_hold))
        + f'<div style="min-width:140px;padding:0 8px;">'
          f'<div style="font-size:0.7em;color:#7a9abc;margin-bottom:3px;'
          f'text-transform:uppercase;letter-spacing:.04em;">Sentiment</div>'
          f'<div style="display:flex;align-items:center;gap:8px;">'
          f'<span style="font-size:1.05em;font-weight:700;color:#e0ecf8;">{sent_score:.1f}</span>'
          f'<span style="background:{sent_bg};color:{sent_fg};padding:2px 10px;'
          f'border-radius:10px;font-size:0.75em;font-weight:700;">{sent_label}</span>'
          f'</div></div>'
    )

    st.markdown(
        f'<div style="background:{card_bg};border-radius:10px;'
        f'border:1px solid #1e3040;padding:18px 16px;margin:10px 0 4px 0;">'
        f'<div style="display:flex;flex-wrap:wrap;gap:0;'
        f'border-bottom:1px solid #1e3040;padding-bottom:14px;margin-bottom:14px;">'
        f'{row1}</div>'
        f'<div style="display:flex;flex-wrap:wrap;gap:0;">{row2}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Project Trajectory Line Chart ────────────────────────────────
    traj_data = m.get("trajectory_data", [])
    st.divider()
    st.markdown(
        '<h3 style="color:#e0ecf8;font-size:1em;letter-spacing:.06em;'
        'text-transform:uppercase;margin:4px 0 8px 0;">📈 Project Trajectory</h3>',
        unsafe_allow_html=True,
    )
    if traj_data and len(traj_data) >= 2:
        import plotly.graph_objects as go_traj
        from datetime import datetime as _dt

        # Parse data series
        all_dates   = [pt["date"]    for pt in traj_data if not pt.get("is_forecast")]
        all_planned = [pt["planned"] for pt in traj_data if not pt.get("is_forecast")]
        act_dates   = [pt["date"]    for pt in traj_data
                       if not pt.get("is_future") and pt.get("actual") is not None]
        act_vals    = [pt["actual"]  for pt in traj_data
                       if not pt.get("is_future") and pt.get("actual") is not None]
        fc_pts    = [pt for pt in traj_data if pt.get("is_forecast")]
        fc_date   = fc_pts[0]["date"] if fc_pts else None
        today_str = _dt.utcnow().strftime("%Y-%m-%d")

        # Anchor today
        if act_dates and today_str not in act_dates:
            act_dates.append(today_str)
            act_vals.append(round(completion * 100, 1))

        # Corporate color spec
        planned_col = "#7F8C8D"
        actual_col  = "#E74C3C" if rag == "RED" else "#2ECC71"

        fig_t = go_traj.Figure()

        # Slippage shading between planned and actual
        if act_dates and all_dates:
            plan_map = {d: p for d, p in zip(all_dates, all_planned)}
            act_map  = {d: a for d, a in zip(act_dates, act_vals)}
            shade_d  = sorted(set(all_dates) & set(act_dates) & {d for d in all_dates if d <= today_str})
            if shade_d:
                sp = [plan_map.get(d, 0) for d in shade_d]
                sa = [act_map.get(d, 0)  for d in shade_d]
                fig_t.add_trace(go_traj.Scatter(
                    x=shade_d + shade_d[::-1],
                    y=[max(p,a) for p,a in zip(sp,sa)] + [min(p,a) for p,a in zip(sp,sa)][::-1],
                    fill="toself", fillcolor="rgba(231,76,60,0.15)",
                    line=dict(color="rgba(0,0,0,0)"),
                    showlegend=True, hoverinfo="skip",
                    name="Schedule Gap",
                ))

        # Planned S-curve (dashed grey)
        fig_t.add_trace(go_traj.Scatter(
            x=all_dates, y=all_planned, mode="lines",
            name="Planned (Baseline)",
            line=dict(color=planned_col, width=3, dash="dash"),
            hovertemplate="Planned: %{y:.1f}%<extra></extra>",
        ))

        # Actual EV line (solid RAG colour, no fill, clean)
        if act_dates:
            fig_t.add_trace(go_traj.Scatter(
                x=act_dates, y=act_vals, mode="lines",
                name="Actual Progress (EV)",
                line=dict(color=actual_col, width=4),
                hovertemplate="Actual: %{y:.1f}%<extra></extra>",
            ))

        # Forecast dotted line
        if fc_date and act_dates:
            fig_t.add_trace(go_traj.Scatter(
                x=[today_str, fc_date], y=[round(completion * 100, 1), 100.0],
                mode="lines", name=f"Forecast → {fc_date}",
                line=dict(color="#95A5A6", width=2, dash="dot"),
                hovertemplate="Forecast: %{y:.1f}%<extra></extra>",
            ))

        # Today vertical line (dotted black)
        try:
            fig_t.add_vline(x=today_str, line=dict(color="#f0c040", width=1.5, dash="dot"),
                            annotation_text="Today",
                            annotation_position="top right",
                            annotation_font=dict(color="#f0c040", size=11))
        except Exception:
            pass

        # Corporate white background styling
        fig_t.update_layout(
            height=360,
            paper_bgcolor="#0d1b2a", plot_bgcolor="#0d1b2a",
            font=dict(color="#c0d0e0", size=12, family="Calibri, Arial"),
            legend=dict(
                bgcolor="rgba(13,27,42,0.9)",
                bordercolor="#1e3a5a", borderwidth=1,
                font=dict(color="#c0d0e0", size=11),
                orientation="h", y=-0.22, x=0,
            ),
            xaxis=dict(
                title=dict(text="Date", font=dict(color="#7a9abc")),
                gridcolor="#1a2a3a", gridwidth=1,
                color="#8aa0bc", tickangle=-30,
                showline=True, linecolor="#1e3a5a",
                zeroline=False,
            ),
            yaxis=dict(
                title=dict(text="Cumulative Completion %", font=dict(color="#7a9abc")),
                gridcolor="#1a2a3a", gridwidth=1,
                color="#8aa0bc", range=[0, 108],
                ticksuffix="%", showline=True, linecolor="#1e3a5a",
                zeroline=False,
            ),
            margin=dict(l=20, r=20, t=20, b=80),
            hovermode="x unified",
        )
        st.plotly_chart(fig_t, use_container_width=True)

        traj_label   = m.get("timeline_trajectory", "STABLE")
        traj_col_map = {"IMPROVING": "#27ae60", "STABLE": "#f39c12", "DETERIORATING": "#e74c3c"}
        tc  = traj_col_map.get(traj_label, "#888")
        gap = round(completion * 100 - (expected * 100), 1)
        fc_note = f" &nbsp;|&nbsp; Forecast 100%: {fc_date}" if fc_date else ""
        st.markdown(
            f'<div style="display:flex;gap:12px;align-items:center;'
            f'margin-top:-6px;flex-wrap:wrap;">'
            f'<span style="background:{tc};color:#fff;padding:4px 16px;'
            f'border-radius:12px;font-size:0.83em;font-weight:700;">'
            f'Trajectory: {traj_label}</span>'
            f'<span style="color:#8aa0bc;font-size:0.82em;">'
            f'Actual {completion*100:.1f}% vs Planned {expected*100:.1f}%'
            f' &nbsp;|&nbsp; Gap: {gap:+.1f}%'
            f' &nbsp;|&nbsp; Max delay: {max_delay}d{fc_note}'
            f'</span></div>',
            unsafe_allow_html=True,
        )

        # ── Donut Chart: Task Status Breakdown ────────────────────────
        status_breakdown = m.get("task_status_breakdown") or m.get("metric_breakdown", {}).get("task_status_breakdown", {})
        if status_breakdown and any(status_breakdown.values()):
            st.divider()
            st.markdown(
                '<h3 style="color:#e0ecf8;font-size:1em;letter-spacing:.06em;'
                'text-transform:uppercase;margin:4px 0 8px 0;">🍩 Task Status Breakdown</h3>',
                unsafe_allow_html=True,
            )
            labels = list(status_breakdown.keys())
            values = list(status_breakdown.values())
            total_t = sum(values)
            d_colors = {"Completed":"#2ECC71","In Progress":"#3498DB",
                        "Not Started":"#95A5A6","On Hold":"#E74C3C"}
            fig_d = go_traj.Figure(go_traj.Pie(
                labels=labels, values=values, hole=0.55,
                marker=dict(colors=[d_colors.get(l,"#888") for l in labels],
                            line=dict(color="#0d1b2a", width=2)),
                textinfo="label+percent",
                textfont=dict(size=12, color="#e0ecf8"),
                hovertemplate="%{label}: %{value} tasks (%{percent})<extra></extra>",
            ))
            fig_d.update_layout(
                height=300, paper_bgcolor="#0d1b2a", plot_bgcolor="#0d1b2a",
                font=dict(color="#c0d0e0", size=12), showlegend=True,
                legend=dict(orientation="h", y=-0.12, x=0,
                            font=dict(color="#c0d0e0", size=11),
                            bgcolor="rgba(0,0,0,0)"),
                annotations=[dict(text=f"<b>{total_t}</b><br><span style='font-size:10px'>Tasks</span>",
                                  x=0.5, y=0.5, font_size=18,
                                  showarrow=False, font=dict(color="#e0ecf8"))],
                margin=dict(l=20, r=20, t=10, b=40),
            )
            st.plotly_chart(fig_d, use_container_width=True)
    else:
        # Not enough date data for trajectory — show a simple note, don't alarm
        if traj_data is not None:  # data was fetched but insufficient
            st.markdown(
                '<div style="color:#4a6a8a;font-size:0.82em;font-style:italic;'
                'padding:8px 0;text-align:center;">'
                'ℹ️ Trajectory chart not available — insufficient date data in this project\'s Excel file.'
                '</div>',
                unsafe_allow_html=True,
            )

    # ── Narrative ─────────────────────────────────────────────────────
    if narrative:
        st.markdown(
            '<div style="background:#0b1622;border-radius:10px;'
            'border:1px solid #1e3040;padding:20px 24px;margin:12px 0;">',
            unsafe_allow_html=True,
        )
        _render_narrative(narrative)
        st.markdown("</div>", unsafe_allow_html=True)

    # ── Blockers ──────────────────────────────────────────────────────
    if blockers:
        with st.expander(f"🚧 Active Blockers ({len(blockers)})", expanded=False):
            for b in blockers:
                st.markdown(
                    f'<div style="background:#200a0a;border-left:3px solid #e74c3c;'
                    f'padding:8px 14px;margin:4px 0;border-radius:4px;'
                    f'color:#f0c0c0;font-size:0.9em;">{b}</div>',
                    unsafe_allow_html=True,
                )

    # ── Footer ────────────────────────────────────────────────────────
    footer = " &nbsp;|&nbsp; ".join(filter(None, [
        f"Generated: {ts}" if ts else "",
        source_file,
    ]))
    if footer:
        st.markdown(
            f'<div style="color:#3a5a7a;font-size:0.76em;margin-top:14px;'
            f'border-top:1px solid #1a2a3a;padding-top:8px;">{footer}</div>',
            unsafe_allow_html=True,
        )

# ── Generate Report button ────────────────────────────────────────────
st.divider()
if st.button("🚀 Generate Report", type="primary"):
    proj_meta = project_map.get(selected, {})
    file_path = proj_meta.get("file_path", "")
    if not file_path:
        st.error("No file linked to this project. Re-upload in Admin.")
        st.stop()

    trig = authenticated_post(
        "/report/trigger",
        json={"project_id": selected, "file_path": file_path},
    )
    if trig.status_code != 202:
        st.error(f"Trigger failed: {trig.text}")
        st.stop()

    job_id   = trig.json().get("job_id")
    progress = st.progress(0, text="Starting pipeline…")
    steps    = [
        (20,  "📂 Extracting data from Excel…"),
        (45,  "📐 Computing RAG scores and rich metrics…"),
        (70,  "🤖 Generating AI health narrative…"),
        (90,  "💾 Saving report to database…"),
    ]
    step_idx = 0

    for poll in range(90):
        sr  = authenticated_get(f"/report/status/{job_id}")
        pct = min(10 + poll * 2, 95)
        if step_idx < len(steps) and pct >= steps[step_idx][0]:
            progress.progress(pct, text=steps[step_idx][1])
            step_idx += 1
        if sr.status_code == 200:
            st_val = sr.json().get("status", "pending")
            if st_val == "completed":
                progress.progress(100, text="✅ Report ready!")
                invalidate_cache()  # force fresh data on next load
                time.sleep(0.6)
                st.rerun()
                break
            elif st_val == "failed":
                st.error("Pipeline failed — check server logs.")
                st.stop()
        time.sleep(2)
    else:
        st.warning("Report is taking longer than usual. Please refresh the page in a moment.")
