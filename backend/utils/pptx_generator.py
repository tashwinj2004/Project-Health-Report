"""
BusinessPPTXGenerator — generates a Microsoft PowerPoint (.pptx) executive presentation.
Presidential/board-room quality with charts, KPIs, and business language.
"""
from __future__ import annotations
import io, json, logging, os
from datetime import datetime
from typing import Any, Dict, List, Optional

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE

from backend.models import HealthReport

logger = logging.getLogger(__name__)

# ── Brand palette ──────────────────────────────────────────────────────
_DARK_BG    = RGBColor(0x0D, 0x1B, 0x2A)   # deep navy
_MID_BG     = RGBColor(0x1B, 0x2B, 0x3C)   # navy
_ACCENT     = RGBColor(0x00, 0x7A, 0xCC)   # corporate blue
_WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
_LIGHT_GREY = RGBColor(0xD0, 0xDC, 0xEA)
_GREEN      = RGBColor(0x27, 0xAE, 0x60)
_AMBER      = RGBColor(0xF3, 0x9C, 0x12)
_RED        = RGBColor(0xE7, 0x4C, 0x3C)
_GOLD       = RGBColor(0xF0, 0xC0, 0x40)
_RAG        = {"GREEN": _GREEN, "AMBER": _AMBER, "RED": _RED}
_SLIDE_W    = Inches(13.33)
_SLIDE_H    = Inches(7.5)


# ── Helper functions ───────────────────────────────────────────────────

def _rgb(r, g, b): return RGBColor(r, g, b)

def _fill(shape, color: RGBColor):
    shape.fill.solid()
    shape.fill.fore_color.rgb = color

def _add_rect(slide, left, top, width, height, color: RGBColor):
    shape = slide.shapes.add_shape(1, left, top, width, height)  # MSO_SHAPE_TYPE.RECTANGLE
    _fill(shape, color)
    shape.line.fill.background()
    return shape

def _add_text(slide, text: str, left, top, width, height,
              font_size=18, bold=False, color: RGBColor = _WHITE,
              align=PP_ALIGN.LEFT, wrap=True):
    txb = slide.shapes.add_textbox(left, top, width, height)
    tf  = txb.text_frame
    tf.word_wrap = wrap
    p   = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size  = Pt(font_size)
    run.font.bold  = bold
    run.font.color.rgb = color
    run.font.name  = "Calibri"
    return txb

def _slide_bg(slide, color: RGBColor = _DARK_BG):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color

def _add_divider(slide, top, color: RGBColor = _ACCENT):
    _add_rect(slide, Inches(0.5), top, Inches(12.33), Pt(2), color)

def _kpi_card(slide, left, top, width, height, label, value, sub="", rag_color=None):
    bg_col = _MID_BG
    _add_rect(slide, left, top, width, height, bg_col)
    # Left accent bar
    bar_color = _RAG.get(rag_color, _ACCENT) if rag_color else _ACCENT
    _add_rect(slide, left, top, Inches(0.07), height, bar_color)
    # Label
    _add_text(slide, label.upper(), left+Inches(0.12), top+Inches(0.06),
              width-Inches(0.2), Inches(0.3), font_size=10, color=_LIGHT_GREY)
    # Value — bumped from 22 to 28pt
    _add_text(slide, value, left+Inches(0.12), top+Inches(0.32),
              width-Inches(0.2), Inches(0.6), font_size=28, bold=True,
              color=_RAG.get(rag_color, _WHITE) if rag_color else _WHITE)
    # Sub-label
    if sub:
        _add_text(slide, sub, left+Inches(0.12), top+Inches(0.88),
                  width-Inches(0.2), Inches(0.28), font_size=10, color=_LIGHT_GREY)


class BusinessPPTXGenerator:
    """Generates a presidential-quality .pptx health report."""

    def generate(self, reports: List[HealthReport], output_dir: str) -> str:
        os.makedirs(output_dir, exist_ok=True)
        prs = Presentation()
        prs.slide_width  = _SLIDE_W
        prs.slide_height = _SLIDE_H

        primary = reports[0] if reports else None
        if not primary:
            return ""

        self._slide_title(prs, primary)
        self._slide_executive_summary(prs, primary)
        self._slide_kpi_dashboard(prs, primary)
        self._slide_trajectory(prs, primary)
        self._slide_evm_scurve(prs, primary)        # NEW — EVM S-curve
        self._slide_task_donut(prs, primary)         # NEW — Task Status Donut
        self._slide_schedule_chart(prs, primary)
        self._slide_risk_register(prs, primary)
        self._slide_portfolio(prs, reports)
        self._slide_recommendations(prs, primary)
        self._slide_appendix(prs, primary)

        out = os.path.join(output_dir, "presentation.pptx")
        prs.save(out)
        logger.info("BusinessPPTXGenerator: saved %s (%d slides)", out, 9)
        return out

    # ── Slide 1: Title ──────────────────────────────────────────────
    def _slide_title(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
        _slide_bg(slide, _DARK_BG)
        m = report.metrics
        rag = report.rag_color
        rag_col = _RAG.get(rag, _ACCENT)

        # Full-left navy stripe
        _add_rect(slide, Inches(0), Inches(0), Inches(0.6), _SLIDE_H, rag_col)

        # Company logo placeholder
        _add_rect(slide, Inches(10.5), Inches(0.3), Inches(2.5), Inches(0.8), _MID_BG)
        _add_text(slide, "ZYCUS", Inches(10.5), Inches(0.3), Inches(2.5), Inches(0.8),
                  font_size=22, bold=True, color=_ACCENT, align=PP_ALIGN.CENTER)

        # RAG badge
        _add_rect(slide, Inches(10.5), Inches(1.3), Inches(2.5), Inches(0.55), rag_col)
        _add_text(slide, f"● {rag}", Inches(10.5), Inches(1.3), Inches(2.5), Inches(0.55),
                  font_size=16, bold=True, color=_WHITE, align=PP_ALIGN.CENTER)

        _add_text(slide, "PROJECT HEALTH REPORT",
                  Inches(0.9), Inches(1.5), Inches(9.5), Inches(0.5),
                  font_size=13, color=_ACCENT)
        _add_text(slide, report.project_id.replace("_"," ").upper(),
                  Inches(0.9), Inches(2.1), Inches(9.5), Inches(1.2),
                  font_size=40, bold=True, color=_WHITE)
        _add_divider(slide, Inches(3.5))

        manager = m.get("manager_name") or "—"
        stage   = m.get("project_stage") or "—"
        date_str = datetime.utcnow().strftime("%B %d, %Y")

        _add_text(slide, f"Project Manager: {manager}",
                  Inches(0.9), Inches(3.75), Inches(5), Inches(0.4),
                  font_size=14, color=_LIGHT_GREY)
        _add_text(slide, f"Current Phase: {stage}",
                  Inches(0.9), Inches(4.2), Inches(8), Inches(0.4),
                  font_size=14, color=_LIGHT_GREY)
        _add_text(slide, f"Report Date: {date_str}",
                  Inches(0.9), Inches(4.65), Inches(5), Inches(0.4),
                  font_size=14, color=_LIGHT_GREY)
        _add_text(slide, "CONFIDENTIAL — FOR EXECUTIVE USE ONLY",
                  Inches(0.9), Inches(6.8), Inches(11), Inches(0.4),
                  font_size=9, color=_rgb(0x60,0x80,0xA0))


    # ── Slide 2: Executive Summary ──────────────────────────────────
    def _slide_executive_summary(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m = report.metrics
        rag = report.rag_color

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "EXECUTIVE SUMMARY",
                  Inches(0.4), Inches(0.2), Inches(8), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)
        _add_rect(slide, Inches(10.5), Inches(0.2), Inches(2.5), Inches(0.65),
                  _RAG.get(rag, _ACCENT))
        _add_text(slide, f"OVERALL STATUS: {rag}",
                  Inches(10.5), Inches(0.2), Inches(2.5), Inches(0.65),
                  font_size=11, bold=True, color=_WHITE, align=PP_ALIGN.CENTER)

        # Narrative box
        narrative = report.narrative or ""
        # Extract HEALTH SUMMARY section only
        summary_text = ""
        if "## HEALTH SUMMARY" in narrative:
            parts = narrative.split("##")
            for part in parts:
                if part.strip().startswith("HEALTH SUMMARY"):
                    summary_text = part.split("\n",1)[1].strip() if "\n" in part else ""
                    break
        if not summary_text:
            summary_text = narrative[:600] if narrative else "No narrative available."

        _add_rect(slide, Inches(0.4), Inches(1.25), Inches(12.5), Inches(2.5), _MID_BG)
        _add_text(slide, summary_text,
                  Inches(0.6), Inches(1.35), Inches(12.1), Inches(2.3),
                  font_size=15, color=_LIGHT_GREY, wrap=True)

        # 4 KPI cards across the bottom
        completion = m.get("completion_rate", 0) * 100
        max_delay  = m.get("max_delay_days", 0)
        at_risk    = m.get("at_risk_tasks", 0)
        velocity   = m.get("velocity_deficit", 0) * 100

        card_y = Inches(4.0)
        card_h = Inches(1.2)
        for i, (lbl, val, sub, rc) in enumerate([
            ("Task Completion",   f"{completion:.0f}%",  "Overall progress",    rag),
            ("Max Schedule Delay", f"{max_delay}d",      "Single-task slippage", rag),
            ("At-Risk Tasks",     str(at_risk),          "Requiring attention",  rag),
            ("Velocity Deficit",  f"{velocity:+.1f}%",  "vs planned baseline",  rag),
        ]):
            _kpi_card(slide, Inches(0.4 + i*3.15), card_y, Inches(3.0), card_h,
                      lbl, val, sub, rc)

        _add_text(slide, f"Source: {report.source_file or 'N/A'}  |  Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
                  Inches(0.4), Inches(7.1), Inches(12), Inches(0.3),
                  font_size=8, color=_rgb(0x60,0x80,0xA0))


    # ── Slide 3: KPI Dashboard ──────────────────────────────────────
    def _slide_kpi_dashboard(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m = report.metrics
        rag = report.rag_color

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "KPI DASHBOARD",
                  Inches(0.4), Inches(0.2), Inches(10), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)
        _add_text(slide, report.project_id.replace("_"," ").upper(),
                  Inches(9), Inches(0.2), Inches(4), Inches(0.7),
                  font_size=14, color=_ACCENT, align=PP_ALIGN.RIGHT)

        completion = m.get("completion_rate", 0) * 100
        expected   = m.get("expected_completion_rate", 0) * 100
        velocity   = m.get("velocity_deficit", 0) * 100
        max_delay  = m.get("max_delay_days", 0)
        at_risk    = m.get("at_risk_tasks", 0)
        on_hold    = m.get("tasks_on_hold", 0)
        behind     = m.get("tasks_behind_schedule", 0)
        sentiment  = m.get("sentiment_score", 0.5)
        sentiment_l = m.get("sentiment_label", "Neutral")
        confidence = m.get("confidence", 1.0) * 100
        traj       = m.get("timeline_trajectory", "STABLE")
        blockers   = m.get("active_blockers", [])

        # Row 1 — 4 primary KPIs
        row1_y = Inches(1.3)
        kpis_r1 = [
            ("Completion Rate",    f"{completion:.1f}%",   f"Target: {expected:.0f}%",  rag),
            ("Schedule Delay",     f"{max_delay}d",        "Maximum single-task",        rag),
            ("Velocity Deficit",   f"{velocity:+.1f}%",   "vs planned baseline",        rag),
            ("Confidence Score",   f"{confidence:.0f}%",  "Data quality",               None),
        ]
        for i, (lbl, val, sub, rc) in enumerate(kpis_r1):
            _kpi_card(slide, Inches(0.3 + i*3.2), row1_y, Inches(3.1), Inches(1.25),
                      lbl, val, sub, rc)

        # Row 2 — 4 secondary KPIs
        row2_y = Inches(2.75)
        kpis_r2 = [
            ("At-Risk Tasks",      str(at_risk),           "Blocker / overdue",          rag),
            ("Tasks On Hold",      str(on_hold),           "Awaiting action",            rag if on_hold > 0 else None),
            ("Behind Schedule",    str(behind),            "Past baseline finish",       rag),
            ("Trajectory",         traj,                   "Direction of travel",        None),
        ]
        for i, (lbl, val, sub, rc) in enumerate(kpis_r2):
            _kpi_card(slide, Inches(0.3 + i*3.2), row2_y, Inches(3.1), Inches(1.25),
                      lbl, val, sub, rc)

        # Sentiment bar
        bar_y = Inches(4.2)
        _add_rect(slide, Inches(0.3), bar_y, Inches(12.7), Inches(0.6), _MID_BG)
        _add_text(slide, f"SENTIMENT INDICATOR  —  Score: {sentiment:.2f}  ({sentiment_l})",
                  Inches(0.4), bar_y, Inches(8), Inches(0.6),
                  font_size=12, bold=True, color=_LIGHT_GREY)
        sent_col = {"Green": _GREEN, "Amber": _AMBER, "Red": _RED}.get(sentiment_l, _ACCENT)
        bar_fill_w = Inches(12.7 * float(sentiment))
        _add_rect(slide, Inches(0.3), bar_y+Inches(0.45), bar_fill_w, Inches(0.08), sent_col)

        # ── Native Donut chart: Task Status Breakdown ─────────────────
        status_bd = m.get("task_status_breakdown") or m.get("metric_breakdown", {}).get("task_status_breakdown", {})
        if status_bd and any(status_bd.values()):
            from pptx.chart.data import ChartData as _CD
            donut_data = _CD()
            donut_data.categories = list(status_bd.keys())
            donut_data.add_series("Tasks", tuple(status_bd.values()))
            donut_chart = slide.shapes.add_chart(
                XL_CHART_TYPE.DOUGHNUT,
                Inches(0.3), Inches(4.95), Inches(5.5), Inches(2.3),
                donut_data,
            ).chart
            donut_chart.has_legend = True
            donut_chart.has_title  = True
            donut_chart.chart_title.text_frame.text = "Task Status"
            donut_chart.chart_title.text_frame.paragraphs[0].font.size = Pt(11)
            donut_chart.chart_title.text_frame.paragraphs[0].font.color.rgb = _WHITE
            try:
                donut_chart.legend.position = 4  # bottom
                donut_chart.legend.include_in_layout = False
                donut_chart.legend.font.size  = Pt(9)
                donut_chart.legend.font.color.rgb = _WHITE
                # Colour slices
                status_colors = {
                    "Completed":   _GREEN,
                    "In Progress": _rgb(0x34,0x98,0xDB),
                    "Not Started": _rgb(0x95,0xA5,0xA6),
                    "On Hold":     _RED,
                }
                keys = list(status_bd.keys())
                for si, pt_obj in enumerate(donut_chart.series[0].points):
                    col = status_colors.get(keys[si] if si < len(keys) else "", _ACCENT)
                    pt_obj.format.fill.solid()
                    pt_obj.format.fill.fore_color.rgb = col
            except Exception:
                pass
        else:
            # Fallback: text list of blockers
            _add_text(slide, "ACTIVE BLOCKERS",
                      Inches(0.3), Inches(5.0), Inches(4), Inches(0.35),
                      font_size=10, bold=True, color=_ACCENT)
            for idx, b in enumerate(blockers[:5]):
                _add_text(slide, f"  ▸  {b}",
                          Inches(0.3), Inches(5.4 + idx*0.36), Inches(12.5), Inches(0.35),
                          font_size=10, color=_LIGHT_GREY)
            if not blockers:
                _add_text(slide, "  ✓  No active blockers",
                          Inches(0.3), Inches(5.4), Inches(12.5), Inches(0.35),
                          font_size=10, color=_GREEN)

        # Active blockers — right panel
        _add_text(slide, "ACTIVE BLOCKERS",
                  Inches(6.0), Inches(5.0), Inches(7.0), Inches(0.35),
                  font_size=10, bold=True, color=_ACCENT)
        for idx, b in enumerate(blockers[:4]):
            _add_text(slide, f"▸  {b}",
                      Inches(6.0), Inches(5.4 + idx*0.36), Inches(7.0), Inches(0.35),
                      font_size=9, color=_LIGHT_GREY)
        if not blockers:
            _add_text(slide, "✓  No active blockers",
                      Inches(6.0), Inches(5.4), Inches(7.0), Inches(0.35),
                      font_size=10, color=_GREEN)


    # ── Slide 4: Schedule & Completion Chart ────────────────────────
    def _slide_schedule_chart(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m = report.metrics

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "SCHEDULE PERFORMANCE ANALYSIS",
                  Inches(0.4), Inches(0.2), Inches(12), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)

        completion = m.get("completion_rate", 0) * 100
        expected   = m.get("expected_completion_rate", 0) * 100

        # Completion vs Expected bar chart
        chart_data = ChartData()
        chart_data.categories = ["Actual Completion", "Expected Completion"]
        chart_data.add_series("Progress (%)", (completion, expected))

        chart = slide.shapes.add_chart(
            XL_CHART_TYPE.BAR_CLUSTERED,
            Inches(0.4), Inches(1.2), Inches(6.0), Inches(4.5),
            chart_data
        ).chart

        chart.has_legend = False
        chart.has_title = True
        chart.chart_title.text_frame.text = "Completion vs Plan (%)"
        chart.chart_title.text_frame.paragraphs[0].font.size = Pt(12)
        chart.chart_title.text_frame.paragraphs[0].font.color.rgb = _WHITE

        # Colour the bars
        try:
            series = chart.series[0]
            pts = series.points
            pts[0].format.fill.solid()
            pts[0].format.fill.fore_color.rgb = _RAG.get(report.rag_color, _ACCENT)
            pts[1].format.fill.solid()
            pts[1].format.fill.fore_color.rgb = _rgb(0x40, 0x70, 0xA0)
        except Exception:
            pass

        # Right panel — text KPIs
        kpis = [
            ("Actual Completion",  f"{completion:.1f}%"),
            ("Planned Completion", f"{expected:.1f}%"),
            ("Velocity Deficit",   f"{m.get('velocity_deficit',0)*100:+.1f}%"),
            ("Max Task Delay",     f"{m.get('max_delay_days',0)} days"),
            ("Tasks Behind",       str(m.get('tasks_behind_schedule', 0))),
        ]
        _add_text(slide, "KEY SCHEDULE METRICS",
                  Inches(7.0), Inches(1.2), Inches(5.8), Inches(0.4),
                  font_size=11, bold=True, color=_ACCENT)
        for i, (lbl, val) in enumerate(kpis):
            y = Inches(1.75 + i * 0.72)
            _add_rect(slide, Inches(7.0), y, Inches(5.8), Inches(0.6), _MID_BG)
            _add_text(slide, lbl, Inches(7.1), y+Inches(0.05), Inches(3.5), Inches(0.55),
                      font_size=10, color=_LIGHT_GREY)
            _add_text(slide, val, Inches(10.5), y+Inches(0.05), Inches(2.2), Inches(0.55),
                      font_size=14, bold=True, color=_WHITE, align=PP_ALIGN.RIGHT)

        # Trajectory box
        traj = m.get("timeline_trajectory", "STABLE")
        traj_col = {"IMPROVING": _GREEN, "STABLE": _AMBER, "DETERIORATING": _RED}.get(traj, _ACCENT)
        _add_rect(slide, Inches(7.0), Inches(5.55), Inches(5.8), Inches(0.7), traj_col)
        _add_text(slide, f"TRAJECTORY: {traj}",
                  Inches(7.0), Inches(5.55), Inches(5.8), Inches(0.7),
                  font_size=16, bold=True, color=_WHITE, align=PP_ALIGN.CENTER)

        _add_text(slide, "Data derived from project plan baseline vs actuals",
                  Inches(0.4), Inches(6.9), Inches(12), Inches(0.3),
                  font_size=8, color=_rgb(0x60, 0x80, 0xA0))


    # ── Slide 5 (NEW): Project Trajectory ──────────────────────────
    def _slide_trajectory(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m = report.metrics
        rag = report.rag_color

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "PROJECT TRAJECTORY ANALYSIS",
                  Inches(0.4), Inches(0.2), Inches(9), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)
        traj = m.get("timeline_trajectory", "STABLE")
        traj_col = {"IMPROVING": _GREEN, "STABLE": _AMBER, "DETERIORATING": _RED}.get(traj, _ACCENT)
        _add_rect(slide, Inches(10.5), Inches(0.2), Inches(2.5), Inches(0.65), traj_col)
        _add_text(slide, traj, Inches(10.5), Inches(0.2), Inches(2.5), Inches(0.65),
                  font_size=16, bold=True, color=_WHITE, align=PP_ALIGN.CENTER)

        traj_data = m.get("trajectory_data", [])

        if traj_data and len(traj_data) >= 2:
            # Build weekly EVM line chart — native editable PowerPoint chart
            dates   = [pt["date"][:10] for pt in traj_data if not pt.get("is_forecast")]
            planned = [float(pt.get("planned", 0)) for pt in traj_data
                       if not pt.get("is_forecast")]
            actual  = [float(pt["actual"]) if pt.get("actual") is not None else None
                       for pt in traj_data if not pt.get("is_forecast")]
            # Replace None with last known value for chart continuity
            last_v = 0.0
            actual_clean = []
            for v in actual:
                if v is not None: last_v = v
                actual_clean.append(last_v)

            from pptx.chart.data import ChartData as _CDA
            cd = _CDA()
            cd.categories = dates
            cd.add_series("Planned (Baseline)", tuple(planned))
            cd.add_series("Actual Progress (EV)", tuple(actual_clean))

            line_chart = slide.shapes.add_chart(
                XL_CHART_TYPE.LINE,
                Inches(0.4), Inches(1.2), Inches(12.5), Inches(4.8),
                cd
            ).chart

            line_chart.has_legend = True
            line_chart.has_title  = False
            try:
                # Legend at bottom
                line_chart.legend.position          = 4   # xlBottom
                line_chart.legend.include_in_layout = False
                line_chart.legend.font.size         = Pt(12)
                line_chart.legend.font.color.rgb    = _WHITE
                # Series 0 — Planned: grey dashed, no markers
                s0 = line_chart.series[0]
                s0.format.line.color.rgb = _rgb(0x7F, 0x8C, 0x8D)
                s0.format.line.width     = Pt(3)
                s0.format.line.dash_style = 4          # dashed
                s0.marker.style          = -4096       # no marker (xlMarkerStyleNone)
                # Series 1 — Actual: RAG colour solid, no markers
                s1 = line_chart.series[1]
                act_color = _RED if rag == "RED" else _GREEN
                s1.format.line.color.rgb = act_color
                s1.format.line.width     = Pt(4)
                s1.marker.style          = -4096
                # Value axis
                line_chart.value_axis.tick_labels.font.size  = Pt(10)
                line_chart.category_axis.tick_labels.font.size = Pt(9)
                line_chart.category_axis.tick_labels.number_format = "mmm-yy"
            except Exception:
                pass
        else:
            # Fallback: show text summary
            _add_rect(slide, Inches(0.4), Inches(1.3), Inches(12.5), Inches(4.5), _MID_BG)
            completion = m.get("completion_rate", 0) * 100
            expected   = m.get("expected_completion_rate", 0) * 100
            velocity   = m.get("velocity_deficit", 0) * 100
            summary = (
                f"Completion:       {completion:.1f}%  (planned: {expected:.1f}%)\n"
                f"Velocity Deficit: {velocity:+.1f}%\n"
                f"Trajectory:       {traj}\n"
                f"Max Delay:        {m.get('max_delay_days',0)} days\n"
                f"Tasks Behind:     {m.get('tasks_behind_schedule',0)}"
            )
            _add_text(slide, summary, Inches(0.6), Inches(1.6),
                      Inches(12), Inches(3.5), font_size=18, color=_LIGHT_GREY, wrap=True)

        # Bottom insight strip
        completion = m.get("completion_rate", 0) * 100
        expected   = m.get("expected_completion_rate", 0) * 100
        velocity   = m.get("velocity_deficit", 0) * 100
        _add_rect(slide, Inches(0), Inches(6.7), _SLIDE_W, Inches(0.8), _MID_BG)
        insight = (f"At {completion:.0f}% completion vs {expected:.0f}% planned  |  "
                   f"Velocity deficit: {velocity:+.1f}%  |  "
                   f"Max delay: {m.get('max_delay_days',0)}d  |  Trajectory: {traj}")
        _add_text(slide, insight, Inches(0.4), Inches(6.72), Inches(12.5), Inches(0.7),
                  font_size=13, color=_LIGHT_GREY, align=PP_ALIGN.CENTER)

    # ── Slide 5 (original): Risk Register ──────────────────────────
    def _slide_risk_register(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m = report.metrics

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "RISK REGISTER & BLOCKER ANALYSIS",
                  Inches(0.4), Inches(0.2), Inches(12), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)

        blockers   = m.get("active_blockers", [])
        at_risk    = m.get("at_risk_tasks", 0)
        on_hold    = m.get("tasks_on_hold", 0)
        rag        = report.rag_color

        # Risk summary cards
        for i, (lbl, val, col) in enumerate([
            ("Active Blockers",  str(len(blockers)), _RED if blockers else _GREEN),
            ("Tasks On Hold",    str(on_hold),       _AMBER if on_hold > 0 else _GREEN),
            ("At-Risk Tasks",    str(at_risk),       _RAG.get(rag, _AMBER)),
        ]):
            _add_rect(slide, Inches(0.4 + i*4.3), Inches(1.25), Inches(4.1), Inches(1.1), _MID_BG)
            _add_rect(slide, Inches(0.4 + i*4.3), Inches(1.25), Inches(0.08), Inches(1.1), col)
            _add_text(slide, lbl, Inches(0.6 + i*4.3), Inches(1.3), Inches(3.8), Inches(0.35),
                      font_size=9, color=_LIGHT_GREY)
            _add_text(slide, val, Inches(0.6 + i*4.3), Inches(1.6), Inches(3.8), Inches(0.6),
                      font_size=26, bold=True, color=col)

        # Blocker table header
        _add_rect(slide, Inches(0.4), Inches(2.6), Inches(12.5), Inches(0.42), _ACCENT)
        for x, w, lbl in [(0.4, 0.6, "#"), (1.0, 7.5, "Blocker Description"), (8.5, 2.0, "Category"), (10.5, 2.4, "Priority")]:
            _add_text(slide, lbl, Inches(x+0.05), Inches(2.62), Inches(w-0.1), Inches(0.38),
                      font_size=12, bold=True, color=_WHITE)

        # Classify blockers
        def _classify(b):
            bl = b.lower()
            if any(k in bl for k in ["sign", "approval", "otk"]): return "Approval", "HIGH"
            if any(k in bl for k in ["vendor", "third", "external"]):  return "Vendor", "HIGH"
            if any(k in bl for k in ["resource", "team", "staff"]):    return "Resource", "MEDIUM"
            if any(k in bl for k in ["depend", "tbd", "wait"]):        return "Dependency", "MEDIUM"
            return "Operational", "MEDIUM"

        row_colors = [_MID_BG, _rgb(0x16, 0x26, 0x36)]
        for idx, b in enumerate(blockers[:8]):
            y = Inches(3.05 + idx * 0.45)
            _add_rect(slide, Inches(0.4), y, Inches(12.5), Inches(0.43), row_colors[idx % 2])
            category, priority = _classify(b)
            pri_col = _RED if priority == "HIGH" else _AMBER
            _add_text(slide, str(idx+1), Inches(0.45), y+Inches(0.04), Inches(0.5), Inches(0.38),
                      font_size=11, color=_LIGHT_GREY)
            _add_text(slide, b[:80], Inches(1.0), y+Inches(0.04), Inches(7.4), Inches(0.38),
                      font_size=11, color=_LIGHT_GREY)
            _add_text(slide, category, Inches(8.5), y+Inches(0.04), Inches(1.9), Inches(0.38),
                      font_size=11, color=_LIGHT_GREY)
            _add_rect(slide, Inches(10.5), y+Inches(0.06), Inches(1.5), Inches(0.3), pri_col)
            _add_text(slide, priority, Inches(10.5), y+Inches(0.06), Inches(1.5), Inches(0.3),
                      font_size=10, bold=True, color=_WHITE, align=PP_ALIGN.CENTER)

        if not blockers:
            _add_rect(slide, Inches(0.4), Inches(3.05), Inches(12.5), Inches(0.45), _MID_BG)
            _add_text(slide, "✓  No active blockers identified — project progressing without impediments",
                      Inches(0.5), Inches(3.1), Inches(12), Inches(0.38),
                      font_size=11, color=_GREEN)


    # ── Slide 6: Portfolio Overview with Trends ─────────────────────
    def _slide_portfolio(self, prs, reports: List[HealthReport]):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "PORTFOLIO HEALTH OVERVIEW & CROSS-PROJECT TRENDS",
                  Inches(0.4), Inches(0.2), Inches(12), Inches(0.7),
                  font_size=20, bold=True, color=_WHITE)

        # RAG summary counts
        counts = {"GREEN": 0, "AMBER": 0, "RED": 0}
        for r in reports:
            counts[r.rag_color] = counts.get(r.rag_color, 0) + 1

        for i, (col_name, col_rgb) in enumerate([("GREEN", _GREEN), ("AMBER", _AMBER), ("RED", _RED)]):
            cx = Inches(0.5 + i * 4.3)
            _add_rect(slide, cx, Inches(1.3), Inches(4.0), Inches(1.2), _MID_BG)
            _add_rect(slide, cx, Inches(1.3), Inches(0.1), Inches(1.2), col_rgb)
            _add_text(slide, col_name, cx+Inches(0.15), Inches(1.35),
                      Inches(3.7), Inches(0.35), font_size=10, color=_LIGHT_GREY)
            _add_text(slide, str(counts[col_name]), cx+Inches(0.15), Inches(1.65),
                      Inches(3.7), Inches(0.75), font_size=30, bold=True, color=col_rgb)

        # Cross-project comparison table
        _add_rect(slide, Inches(0.4), Inches(2.7), Inches(12.5), Inches(0.4), _ACCENT)
        for x, w, lbl in [(0.4, 3.0, "Project"), (3.4, 1.2, "RAG"), (4.6, 2.0, "Completion"),
                           (6.6, 1.8, "Max Delay"), (8.4, 2.0, "At-Risk"), (10.4, 2.5, "Trajectory")]:
            _add_text(slide, lbl, Inches(x+0.05), Inches(2.72), Inches(w-0.1), Inches(0.36),
                      font_size=9, bold=True, color=_WHITE)

        row_colors = [_MID_BG, _rgb(0x16, 0x26, 0x36)]
        for idx, rep in enumerate(reports[:4]):
            mr = rep.metrics
            y  = Inches(3.12 + idx * 0.42)
            _add_rect(slide, Inches(0.4), y, Inches(12.5), Inches(0.40), row_colors[idx % 2])
            rag_c = _RAG.get(rep.rag_color, _ACCENT)
            for x, w, txt, c in [
                (0.4,  3.0, rep.project_id.replace("_"," ")[:22], _LIGHT_GREY),
                (4.6,  2.0, f"{mr.get('completion_rate',0)*100:.0f}%", _WHITE),
                (6.6,  1.8, f"{mr.get('max_delay_days',0)}d",          _WHITE),
                (8.4,  2.0, str(mr.get('at_risk_tasks',0)),            _WHITE),
                (10.4, 2.5, mr.get('timeline_trajectory','—'),         _LIGHT_GREY),
            ]:
                _add_text(slide, txt, Inches(x+0.05), y+Inches(0.04),
                          Inches(w-0.1), Inches(0.36), font_size=9, color=c)
            _add_rect(slide, Inches(3.45), y+Inches(0.06), Inches(1.0), Inches(0.26), rag_c)
            _add_text(slide, rep.rag_color, Inches(3.45), y+Inches(0.06),
                      Inches(1.0), Inches(0.26), font_size=7, bold=True,
                      color=_WHITE, align=PP_ALIGN.CENTER)

        # ── Trend analysis ────────────────────────────────────────────
        trend_y = Inches(4.88)
        _add_rect(slide, Inches(0.4), trend_y, Inches(12.5), Inches(0.3), _rgb(0x0A,0x1A,0x2A))
        _add_text(slide, "KEY TRENDS & INSIGHTS",
                  Inches(0.5), trend_y+Inches(0.04), Inches(6), Inches(0.24),
                  font_size=9, bold=True, color=_ACCENT)

        # Build trend bullets dynamically from report data
        trend_bullets = []
        red_projs   = [r for r in reports if r.rag_color == "RED"]
        green_projs = [r for r in reports if r.rag_color == "GREEN"]
        avg_delay   = sum(r.metrics.get("max_delay_days",0) for r in reports) / max(len(reports),1)
        avg_comp    = sum(r.metrics.get("completion_rate",0) for r in reports) / max(len(reports),1) * 100
        behind_total = sum(r.metrics.get("tasks_behind_schedule",0) for r in reports)
        det_projs   = [r for r in reports if r.metrics.get("timeline_trajectory") == "DETERIORATING"]

        if red_projs:
            trend_bullets.append(
                f"⚠  {len(red_projs)}/{len(reports)} projects are RED — "
                f"portfolio is at high risk; executive intervention required."
            )
        if avg_delay > 14:
            trend_bullets.append(
                f"⏱  Average schedule delay across portfolio is {avg_delay:.0f}d — "
                f"systematic planning or resourcing issue identified."
            )
        if det_projs:
            trend_bullets.append(
                f"📉  {len(det_projs)} project(s) show DETERIORATING trajectory — "
                f"velocity is declining and corrective action is overdue."
            )
        if behind_total > 0:
            trend_bullets.append(
                f"📋  {behind_total} total tasks behind schedule across portfolio — "
                f"review dependencies and critical path immediately."
            )
        if green_projs:
            trend_bullets.append(
                f"✅  {len(green_projs)} project(s) are GREEN — "
                f"best-practice patterns should be shared across the portfolio."
            )
        if not trend_bullets:
            trend_bullets.append("Portfolio health data is insufficient for trend analysis — generate reports for all projects.")

        for i, bullet in enumerate(trend_bullets[:4]):
            by = Inches(5.22 + i * 0.46)
            _add_rect(slide, Inches(0.4), by, Inches(12.5), Inches(0.44), row_colors[i % 2])
            _add_text(slide, bullet[:130], Inches(0.5), by+Inches(0.04),
                      Inches(12.3), Inches(0.38), font_size=10, color=_LIGHT_GREY)

    # ── Slide 7: Strategic Recommendations ─────────────────────────
    def _slide_recommendations(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m = report.metrics
        rag = report.rag_color

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "STRATEGIC ACTIONS & RECOMMENDATIONS",
                  Inches(0.4), Inches(0.2), Inches(12), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)

        # Extract key findings bullets from narrative
        narrative = report.narrative or ""
        bullets = []
        if "## KEY FINDINGS" in narrative:
            parts = narrative.split("##")
            for part in parts:
                if "KEY FINDINGS" in part.upper():
                    lines = part.split("\n")[1:]
                    for l in lines:
                        l = l.strip().lstrip("*-•● ").strip()
                        if l and len(l) > 10:
                            bullets.append(l)
        if not bullets:
            bullets = [
                f"Review all {m.get('at_risk_tasks',0)} at-risk tasks with {m.get('manager_name','project manager')} immediately",
                f"Address maximum schedule delay of {m.get('max_delay_days',0)} days on critical path",
                f"Resolve {len(m.get('active_blockers',[]))} active blockers to restore project velocity",
                f"Current velocity deficit of {m.get('velocity_deficit',0)*100:+.1f}% requires corrective action",
                "Schedule executive steering committee review within 5 business days",
            ]

        priorities = ["IMMEDIATE", "SHORT-TERM", "MEDIUM-TERM", "STRATEGIC", "ONGOING"]
        pri_colors = [_RED, _AMBER, _AMBER, _ACCENT, _GREEN]

        for idx, (bullet, priority, col) in enumerate(zip(bullets[:5], priorities, pri_colors)):
            y = Inches(1.3 + idx * 1.1)
            _add_rect(slide, Inches(0.4), y, Inches(12.5), Inches(1.0), _MID_BG)
            _add_rect(slide, Inches(0.4), y, Inches(0.08), Inches(1.0), col)
            _add_rect(slide, Inches(0.5), y+Inches(0.1), Inches(1.4), Inches(0.3), col)
            _add_text(slide, priority, Inches(0.5), y+Inches(0.1), Inches(1.4), Inches(0.3),
                      font_size=7, bold=True, color=_WHITE, align=PP_ALIGN.CENTER)
            _add_text(slide, bullet[:120], Inches(2.1), y+Inches(0.08),
                      Inches(10.7), Inches(0.8), font_size=14, color=_LIGHT_GREY, wrap=True)
            _add_text(slide, f"Action owner: {m.get('manager_name','TBD')}",
                      Inches(0.5), y+Inches(0.62), Inches(1.6), Inches(0.3),
                      font_size=9, color=_rgb(0x80, 0xA0, 0xC0))


    # ── Slide 8: Appendix — Raw Metrics ────────────────────────────
    def _slide_appendix(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m = report.metrics

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "APPENDIX: DETAILED METRICS",
                  Inches(0.4), Inches(0.2), Inches(12), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)

        rows = [
            ("Project ID",            report.project_id),
            ("Project Manager",       m.get("manager_name") or "—"),
            ("Current Phase / Stage", m.get("project_stage") or "—"),
            ("Overall RAG Status",    report.rag_color),
            ("Task Completion Rate",  f"{m.get('completion_rate',0)*100:.1f}%"),
            ("Expected Completion",   f"{m.get('expected_completion_rate',0)*100:.1f}%"),
            ("Velocity Deficit",      f"{m.get('velocity_deficit',0)*100:+.1f}%"),
            ("Maximum Delay (days)",  str(m.get("max_delay_days", 0))),
            ("Tasks Behind Schedule", str(m.get("tasks_behind_schedule", 0))),
            ("At-Risk Tasks",         str(m.get("at_risk_tasks", 0))),
            ("Tasks On Hold",         str(m.get("tasks_on_hold", 0))),
            ("Active Blockers",       str(len(m.get("active_blockers", [])))),
            ("Timeline Trajectory",   m.get("timeline_trajectory", "—")),
            ("Sentiment Score",       f"{m.get('sentiment_score', 0):.2f} ({m.get('sentiment_label','—')})"),
            ("Data Confidence",       f"{m.get('confidence',1.0)*100:.0f}%"),
            ("Source File",           report.source_file or "—"),
            ("Report Generated",      datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")),
        ]

        row_colors = [_MID_BG, _rgb(0x16, 0x26, 0x36)]
        col_split = 9  # rows per column
        for idx, (label, value) in enumerate(rows):
            col_offset = Inches(0) if idx < col_split else Inches(6.5)
            row_idx = idx if idx < col_split else idx - col_split
            y = Inches(1.3 + row_idx * 0.56)
            w = Inches(6.0)
            _add_rect(slide, Inches(0.4)+col_offset, y, w, Inches(0.5), row_colors[idx%2])
            _add_text(slide, label, Inches(0.5)+col_offset, y+Inches(0.05),
                      Inches(3.2), Inches(0.42), font_size=9, color=_LIGHT_GREY)
            _add_text(slide, value, Inches(3.7)+col_offset, y+Inches(0.05),
                      Inches(2.6), Inches(0.42), font_size=9, bold=True, color=_WHITE)

        _add_text(slide, "This document is confidential and prepared for executive review only.",
                  Inches(0.4), Inches(7.1), Inches(12), Inches(0.3),
                  font_size=8, color=_rgb(0x60, 0x80, 0xA0))


    # ── EVM S-Curve Slide ──────────────────────────────────────────
    def _slide_evm_scurve(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m   = report.metrics
        mb  = m.get("metric_breakdown", {})
        td  = m.get("trajectory_data", mb.get("trajectory_data", []))
        rag = report.rag_color

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "EVM S-CURVE — PLANNED vs ACTUAL COMPLETION",
                  Inches(0.4), Inches(0.2), Inches(9), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)
        traj_col = {"IMPROVING": _GREEN, "STABLE": _AMBER, "DETERIORATING": _RED}.get(
            m.get("timeline_trajectory", "STABLE"), _ACCENT)
        _add_rect(slide, Inches(10.5), Inches(0.2), Inches(2.5), Inches(0.65), traj_col)
        _add_text(slide, m.get("timeline_trajectory", "STABLE"),
                  Inches(10.5), Inches(0.2), Inches(2.5), Inches(0.65),
                  font_size=14, bold=True, color=_WHITE, align=PP_ALIGN.CENTER)

        if td and len(td) >= 2:
            dates   = [pt["date"][:10] for pt in td if not pt.get("is_forecast")]
            planned = [float(pt.get("planned", 0)) for pt in td if not pt.get("is_forecast")]
            actual_raw = [pt.get("actual") for pt in td if not pt.get("is_forecast")]
            # Fill None with last known value
            actual = []
            last = 0.0
            for v in actual_raw:
                if v is not None: last = float(v)
                actual.append(last)

            chart_data = ChartData()
            chart_data.categories = dates
            chart_data.add_series("Planned (Baseline)", tuple(planned))
            chart_data.add_series("Actual Progress (EV)", tuple(actual))

            chart = slide.shapes.add_chart(
                XL_CHART_TYPE.LINE,
                Inches(0.4), Inches(1.2), Inches(12.5), Inches(4.8),
                chart_data
            ).chart

            chart.has_legend = True
            chart.has_title  = False
            try:
                chart.legend.position          = 4
                chart.legend.include_in_layout = False
                chart.legend.font.size         = Pt(12)
                chart.legend.font.color.rgb    = _WHITE
                s0 = chart.series[0]
                s0.format.line.color.rgb  = _rgb(0x7F, 0x8C, 0x8D)
                s0.format.line.width      = Pt(3)
                s0.format.line.dash_style = 4
                s0.marker.style           = -4096
                s1 = chart.series[1]
                s1.format.line.color.rgb  = _RED if rag == "RED" else _GREEN
                s1.format.line.width      = Pt(4)
                s1.marker.style           = -4096
                chart.value_axis.tick_labels.font.size = Pt(10)
            except Exception:
                pass

            # Key metrics strip
            cr  = m.get("completion_rate", 0) * 100
            exp = m.get("expected_completion_rate", 0) * 100
            gap = cr - exp
            _add_rect(slide, Inches(0), Inches(6.2), _SLIDE_W, Inches(0.5), _MID_BG)
            _add_text(slide,
                f"Actual: {cr:.1f}%  |  Planned: {exp:.1f}%  |  Gap: {gap:+.1f}%  |  Max Delay: {m.get('max_delay_days', 0)}d",
                Inches(0.4), Inches(6.22), Inches(12.5), Inches(0.42),
                font_size=13, color=_LIGHT_GREY, align=PP_ALIGN.CENTER)
        else:
            _add_rect(slide, Inches(0.4), Inches(1.3), Inches(12.5), Inches(4.5), _MID_BG)
            _add_text(slide,
                "Insufficient baseline date data to generate S-curve.\n"
                "Ensure your Excel file has Baseline Start2 / Baseline Finish2 columns populated.",
                Inches(0.6), Inches(2.5), Inches(12), Inches(2.0),
                font_size=16, color=_LIGHT_GREY, wrap=True)

    # ── Task Status Donut Slide ────────────────────────────────────
    def _slide_task_donut(self, prs, report: HealthReport):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _slide_bg(slide, _DARK_BG)
        m   = report.metrics
        mb  = m.get("metric_breakdown", {})
        tsb = m.get("task_status_breakdown", mb.get("task_status_breakdown", {}))
        rag = report.rag_color

        _add_rect(slide, Inches(0), Inches(0), _SLIDE_W, Inches(1.1), _MID_BG)
        _add_text(slide, "TASK STATUS BREAKDOWN",
                  Inches(0.4), Inches(0.2), Inches(9), Inches(0.7),
                  font_size=22, bold=True, color=_WHITE)

        if tsb and any(tsb.values()):
            labels = list(tsb.keys())
            values = [int(v) for v in tsb.values()]
            total  = sum(values)

            chart_data = ChartData()
            chart_data.categories = labels
            chart_data.add_series("Tasks", tuple(values))

            donut = slide.shapes.add_chart(
                XL_CHART_TYPE.DOUGHNUT,
                Inches(1.0), Inches(1.2), Inches(7.0), Inches(5.8),
                chart_data
            ).chart

            donut.has_legend = True
            donut.has_title  = True
            donut.chart_title.text_frame.text = f"{total} Total Tasks"
            donut.chart_title.text_frame.paragraphs[0].font.size  = Pt(16)
            donut.chart_title.text_frame.paragraphs[0].font.bold  = True
            donut.chart_title.text_frame.paragraphs[0].font.color.rgb = _WHITE
            try:
                donut.legend.position          = 4
                donut.legend.include_in_layout = False
                donut.legend.font.size         = Pt(12)
                donut.legend.font.color.rgb    = _WHITE
                status_colors = {
                    "Completed":   _GREEN,
                    "In Progress": _rgb(0x34, 0x98, 0xDB),
                    "Not Started": _rgb(0x95, 0xA5, 0xA6),
                    "On Hold":     _RED,
                }
                for si, pt in enumerate(donut.series[0].points):
                    col = status_colors.get(labels[si] if si < len(labels) else "", _ACCENT)
                    pt.format.fill.solid()
                    pt.format.fill.fore_color.rgb = col
            except Exception:
                pass

            # Right panel — stats
            _add_text(slide, "BREAKDOWN",
                      Inches(8.5), Inches(1.5), Inches(4.5), Inches(0.4),
                      font_size=12, bold=True, color=_ACCENT)
            status_colors_rgb = {
                "Completed":   _GREEN,
                "In Progress": _rgb(0x34, 0x98, 0xDB),
                "Not Started": _rgb(0x95, 0xA5, 0xA6),
                "On Hold":     _RED,
            }
            for i, (lbl, val) in enumerate(zip(labels, values)):
                y = Inches(2.0 + i * 0.85)
                _add_rect(slide, Inches(8.5), y, Inches(4.5), Inches(0.75), _MID_BG)
                _add_rect(slide, Inches(8.5), y, Inches(0.08), Inches(0.75),
                          status_colors_rgb.get(lbl, _ACCENT))
                pct = f"{val/total*100:.1f}%" if total else "0%"
                _add_text(slide, lbl, Inches(8.65), y+Inches(0.04),
                          Inches(3.0), Inches(0.35), font_size=12, color=_LIGHT_GREY)
                _add_text(slide, f"{val} ({pct})", Inches(8.65), y+Inches(0.38),
                          Inches(3.8), Inches(0.32), font_size=14, bold=True, color=_WHITE)
        else:
            _add_rect(slide, Inches(0.4), Inches(1.3), Inches(12.5), Inches(3.0), _MID_BG)
            _add_text(slide, "No task status data available.",
                      Inches(0.6), Inches(2.5), Inches(12), Inches(1.0),
                      font_size=16, color=_LIGHT_GREY)
