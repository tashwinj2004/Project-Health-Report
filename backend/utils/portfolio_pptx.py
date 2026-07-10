"""
PortfolioPPTXGenerator — Cross-project synthesis presentation.

Phase 3 requirement: identify TRENDS ACROSS projects (not just per-project summaries).
Generates one combined executive .pptx covering all registered projects together.

Slide structure (7 slides):
  1. Title / Portfolio Overview
  2. Portfolio Health Scorecard (all projects side-by-side)
  3. Cross-Project Trend Analysis
  4. Schedule & Velocity Comparison (chart)
  5. Emerging Risks & Common Blockers
  6. Strategic Recommendations (portfolio-level)
  7. Appendix: Per-Project Metrics
"""
from __future__ import annotations
import logging, os
from datetime import datetime
from typing import Any, Dict, List, Optional

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE

from backend.models import HealthReport

logger = logging.getLogger(__name__)

# ── Palette ────────────────────────────────────────────────────────
_DARK   = RGBColor(0x0D, 0x1B, 0x2A)
_MID    = RGBColor(0x1B, 0x2B, 0x3C)
_ACCENT = RGBColor(0x00, 0x7A, 0xCC)
_WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
_GREY   = RGBColor(0xD0, 0xDC, 0xEA)
_GREEN  = RGBColor(0x27, 0xAE, 0x60)
_AMBER  = RGBColor(0xF3, 0x9C, 0x12)
_RED    = RGBColor(0xE7, 0x4C, 0x3C)
_RAG    = {"GREEN": _GREEN, "AMBER": _AMBER, "RED": _RED}
_W      = Inches(13.33)
_H      = Inches(7.5)
_ROWS   = [_MID, RGBColor(0x16, 0x26, 0x36)]


def _rgb(r, g, b): return RGBColor(r, g, b)

def _bg(slide, col=_DARK):
    f = slide.background.fill; f.solid(); f.fore_color.rgb = col

def _rect(slide, l, t, w, h, col):
    s = slide.shapes.add_shape(1, l, t, w, h)
    s.fill.solid(); s.fill.fore_color.rgb = col; s.line.fill.background(); return s

def _txt(slide, text, l, t, w, h, sz=12, bold=False, col=_WHITE,
         align=PP_ALIGN.LEFT, wrap=True):
    tb = slide.shapes.add_textbox(l, t, w, h)
    tf = tb.text_frame; tf.word_wrap = wrap
    p  = tf.paragraphs[0]; p.alignment = align
    run = p.add_run(); run.text = str(text)
    run.font.size = Pt(sz); run.font.bold = bold
    run.font.color.rgb = col; run.font.name = "Calibri"
    return tb

def _hdr(slide, title):
    _rect(slide, Inches(0), Inches(0), _W, Inches(1.1), _MID)
    _txt(slide, title, Inches(0.4), Inches(0.2), Inches(12), Inches(0.7),
         sz=22, bold=True, col=_WHITE)


class PortfolioPPTXGenerator:
    """Generates a cross-project synthesis presentation (Phase 3)."""

    def generate(self, reports: List[HealthReport], output_dir: str) -> str:
        os.makedirs(output_dir, exist_ok=True)
        prs = Presentation()
        prs.slide_width = _W; prs.slide_height = _H

        self._s1_title(prs, reports)
        self._s2_scorecard(prs, reports)
        self._s3_trends(prs, reports)
        self._s4_comparison_chart(prs, reports)
        self._s5_evm_scurve(prs, reports)           # NEW — EVM S-curve per project
        self._s6_task_donut(prs, reports)            # NEW — Task Status Donut per project
        self._s7_risks(prs, reports)
        self._s8_recommendations(prs, reports)
        self._s9_appendix(prs, reports)

        out = os.path.join(output_dir, "portfolio_synthesis.pptx")
        prs.save(out)
        logger.info("PortfolioPPTXGenerator: saved %s (%d slides)", out, len(prs.slides))
        return out

    # ── Slide 1: Title ─────────────────────────────────────────────
    def _s1_title(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide)
        n = len(reports)
        red   = sum(1 for r in reports if r.rag_color == "RED")
        amber = sum(1 for r in reports if r.rag_color == "AMBER")
        green = sum(1 for r in reports if r.rag_color == "GREEN")

        _rect(slide, Inches(0), Inches(0), Inches(0.6), _H, _RED if red else _AMBER)
        _rect(slide, Inches(10.5), Inches(0.3), Inches(2.5), Inches(0.8), _MID)
        _txt(slide, "ZYCUS", Inches(10.5), Inches(0.3), Inches(2.5), Inches(0.8),
             sz=22, bold=True, col=_ACCENT, align=PP_ALIGN.CENTER)

        _txt(slide, "MONTHLY PORTFOLIO SYNTHESIS REPORT",
             Inches(0.9), Inches(1.5), Inches(9.5), Inches(0.5), sz=13, col=_ACCENT)
        _txt(slide, "CROSS-PROJECT HEALTH ANALYSIS",
             Inches(0.9), Inches(2.1), Inches(9.5), Inches(1.0), sz=36, bold=True)

        # divider
        _rect(slide, Inches(0.9), Inches(3.3), Inches(11), Pt(2), _ACCENT)

        _txt(slide, f"Projects Reviewed: {n}",
             Inches(0.9), Inches(3.55), Inches(4), Inches(0.4), sz=14, col=_GREY)
        _txt(slide, f"Report Date: {datetime.utcnow().strftime('%B %d, %Y')}",
             Inches(0.9), Inches(4.0), Inches(5), Inches(0.4), sz=14, col=_GREY)

        # RAG summary boxes
        for i, (lbl, cnt, col) in enumerate([
            ("RED", red, _RED), ("AMBER", amber, _AMBER), ("GREEN", green, _GREEN)
        ]):
            x = Inches(0.9 + i * 3.5)
            _rect(slide, x, Inches(4.7), Inches(3.2), Inches(1.2), _MID)
            _rect(slide, x, Inches(4.7), Inches(0.08), Inches(1.2), col)
            _txt(slide, lbl, x+Inches(0.15), Inches(4.75),
                 Inches(3), Inches(0.35), sz=10, col=_GREY)
            _txt(slide, str(cnt), x+Inches(0.15), Inches(5.05),
                 Inches(3), Inches(0.75), sz=30, bold=True, col=col)

        _txt(slide, "CONFIDENTIAL — FOR EXECUTIVE USE ONLY",
             Inches(0.9), Inches(6.8), Inches(11), Inches(0.4),
             sz=9, col=_rgb(0x60,0x80,0xA0))

    # ── Slide 2: Portfolio Health Scorecard ────────────────────────
    def _s2_scorecard(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide); _hdr(slide, "PORTFOLIO HEALTH SCORECARD — ALL PROJECTS")

        cols = ["Project", "Manager", "RAG", "Completion", "Max Delay", "At-Risk", "Trajectory", "Sentiment"]
        widths = [2.2, 2.0, 0.9, 1.1, 1.1, 0.9, 1.3, 1.1]
        xs = [0.4]
        for w in widths[:-1]: xs.append(xs[-1] + w)

        # Header row
        _rect(slide, Inches(0.4), Inches(1.25), Inches(12.5), Inches(0.4), _ACCENT)
        for i, (col, x) in enumerate(zip(cols, xs)):
            _txt(slide, col, Inches(x+0.05), Inches(1.27), Inches(widths[i]-0.1),
                 Inches(0.36), sz=9, bold=True)

        for idx, rep in enumerate(reports):
            m  = rep.metrics
            y  = Inches(1.68 + idx * 0.52)
            _rect(slide, Inches(0.4), y, Inches(12.5), Inches(0.5), _ROWS[idx % 2])
            rag_col = _RAG.get(rep.rag_color, _ACCENT)
            cr  = m.get("completion_rate", 0) * 100
            dly = m.get("max_delay_days", 0)
            ar  = m.get("at_risk_tasks", 0)
            traj = m.get("timeline_trajectory", "—")
            sent = m.get("sentiment_label", "—")
            values = [
                rep.project_id.replace("_"," ").title()[:20],
                (m.get("manager_name") or "—")[:18],
                rep.rag_color,
                f"{cr:.0f}%",
                f"{dly}d",
                str(ar),
                traj,
                sent,
            ]
            for i, (val, x) in enumerate(zip(values, xs)):
                col = rag_col if i == 2 else (_WHITE if i > 1 else _GREY)
                _txt(slide, val, Inches(x+0.05), y+Inches(0.07),
                     Inches(widths[i]-0.1), Inches(0.4), sz=9, col=col,
                     bold=(i == 2))

        # Key observation strip
        avg_comp = sum(r.metrics.get("completion_rate",0) for r in reports)/max(len(reports),1)*100
        avg_delay = sum(r.metrics.get("max_delay_days",0) for r in reports)/max(len(reports),1)
        note = (f"Portfolio average: {avg_comp:.0f}% completion  |  "
                f"{avg_delay:.0f}d average max delay  |  "
                f"{sum(1 for r in reports if r.rag_color=='RED')} of {len(reports)} projects at RED status")
        _rect(slide, Inches(0.4), Inches(6.8), Inches(12.5), Inches(0.45), _rgb(0x0A,0x1A,0x2A))
        _txt(slide, note, Inches(0.5), Inches(6.85), Inches(12.3), Inches(0.36),
             sz=10, col=_ACCENT, align=PP_ALIGN.CENTER)

    # ── Slide 3: Cross-Project Trend Analysis ──────────────────────
    def _s3_trends(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide); _hdr(slide, "CROSS-PROJECT TREND ANALYSIS")

        # Dynamically derive trends from data
        trends = []
        n = len(reports)
        red_proj  = [r for r in reports if r.rag_color == "RED"]
        det_proj  = [r for r in reports if r.metrics.get("timeline_trajectory") == "DETERIORATING"]
        imp_proj  = [r for r in reports if r.metrics.get("timeline_trajectory") == "IMPROVING"]
        neg_vel   = [r for r in reports if (r.metrics.get("velocity_deficit") or 0) < -0.05]
        avg_delay = sum(r.metrics.get("max_delay_days",0) for r in reports)/max(n,1)
        tot_risk  = sum(r.metrics.get("at_risk_tasks",0) for r in reports)
        neg_sent  = [r for r in reports if r.metrics.get("sentiment_label") in ("Red","Amber")]
        all_blocker_comments = []
        for r in reports:
            all_blocker_comments.extend(r.metrics.get("active_blockers",[]))

        # Sign-off/approval trend
        approval_blockers = [b for b in all_blocker_comments
                             if any(k in b.lower() for k in ["sign","approval","otk","sign off"])]
        vendor_blockers   = [b for b in all_blocker_comments
                             if any(k in b.lower() for k in ["vendor","third","external"])]

        if red_proj:
            trends.append({
                "icon": "🔴", "title": "Portfolio-Wide RED Status",
                "detail": (f"All {len(red_proj)}/{n} projects are at RED RAG status, indicating "
                           f"systemic delivery risk across the entire portfolio — not isolated incidents. "
                           f"Executive-level intervention is required.")
            })
        if det_proj:
            names = ", ".join(r.project_id.replace("_"," ").title() for r in det_proj)
            trends.append({
                "icon": "📉", "title": "Deteriorating Velocity Trend",
                "detail": (f"{names} show a DETERIORATING trajectory — task completion rate "
                           f"is declining over time. Without corrective action, delays will compound.")
            })
        if neg_vel:
            avg_v = sum((r.metrics.get("velocity_deficit") or 0)*100 for r in neg_vel)/len(neg_vel)
            trends.append({
                "icon": "⏱", "title": "Consistent Velocity Deficit Across Projects",
                "detail": (f"{len(neg_vel)}/{n} projects show negative velocity (avg {avg_v:.1f}%). "
                           f"Resources are being consumed without proportional task delivery — "
                           f"a systemic planning or capacity issue.")
            })
        if avg_delay > 20:
            trends.append({
                "icon": "📅", "title": f"Portfolio-Wide Schedule Slippage ({avg_delay:.0f}d avg)",
                "detail": (f"Average maximum task delay across the portfolio is {avg_delay:.0f} days. "
                           f"This pattern indicates baseline schedules were too optimistic "
                           f"or dependencies were underestimated at planning stage.")
            })
        if approval_blockers:
            trends.append({
                "icon": "✍", "title": "Sign-Off & Approval Bottleneck (Common Pattern)",
                "detail": (f"{len(approval_blockers)} tasks across projects are blocked waiting for "
                           f"approvals or sign-offs. This is a recurring pattern — a streamlined "
                           f"approval process would unblock multiple projects simultaneously.")
            })
        if imp_proj:
            names = ", ".join(r.project_id.replace("_"," ").title() for r in imp_proj)
            trends.append({
                "icon": "✅", "title": "Positive Velocity in Select Projects",
                "detail": (f"{names} show IMPROVING trajectory. Their delivery practices "
                           f"(resource allocation, blocker resolution) should be documented "
                           f"and shared as best practice across the portfolio.")
            })
        if not trends:
            trends.append({
                "icon": "ℹ", "title": "Insufficient Cross-Project History",
                "detail": "Generate reports for all projects to enable meaningful trend analysis."
            })

        for i, t in enumerate(trends[:5]):
            y = Inches(1.3 + i * 1.08)
            _rect(slide, Inches(0.4), y, Inches(12.5), Inches(1.0), _ROWS[i%2])
            _rect(slide, Inches(0.4), y, Inches(0.08), Inches(1.0), _ACCENT)
            _txt(slide, f"{t['icon']}  {t['title']}",
                 Inches(0.6), y+Inches(0.05), Inches(12), Inches(0.3),
                 sz=12, bold=True, col=_WHITE)
            _txt(slide, t["detail"],
                 Inches(0.6), y+Inches(0.38), Inches(12), Inches(0.56),
                 sz=10, col=_GREY, wrap=True)

    # ── Slide 4: Schedule & Velocity Comparison Chart ──────────────
    def _s4_comparison_chart(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide); _hdr(slide, "SCHEDULE & VELOCITY COMPARISON ACROSS PROJECTS")

        names = [r.project_id.replace("_"," ").title()[:18] for r in reports]
        completion = [r.metrics.get("completion_rate",0)*100 for r in reports]
        expected   = [r.metrics.get("expected_completion_rate",0)*100 for r in reports]
        delays     = [r.metrics.get("max_delay_days",0) for r in reports]

        # Completion vs Expected clustered bar chart
        cd = ChartData()
        cd.categories = names
        cd.add_series("Actual Completion %", completion)
        cd.add_series("Expected Completion %", expected)
        chart = slide.shapes.add_chart(
            XL_CHART_TYPE.BAR_CLUSTERED,
            Inches(0.4), Inches(1.2), Inches(6.2), Inches(4.5), cd
        ).chart
        chart.has_legend = True
        chart.has_title  = True
        chart.chart_title.text_frame.text = "Completion vs Plan (%)"
        chart.chart_title.text_frame.paragraphs[0].font.size = Pt(11)
        try:
            chart.series[0].format.fill.solid()
            chart.series[0].format.fill.fore_color.rgb = _RED
            chart.series[1].format.fill.solid()
            chart.series[1].format.fill.fore_color.rgb = _rgb(0x40,0x70,0xA0)
        except Exception: pass

        # Max delay comparison
        cd2 = ChartData()
        cd2.categories = names
        cd2.add_series("Max Delay (days)", delays)
        chart2 = slide.shapes.add_chart(
            XL_CHART_TYPE.COLUMN_CLUSTERED,
            Inches(6.9), Inches(1.2), Inches(6.0), Inches(4.5), cd2
        ).chart
        chart2.has_legend = False
        chart2.has_title  = True
        chart2.chart_title.text_frame.text = "Max Schedule Delay (days)"
        chart2.chart_title.text_frame.paragraphs[0].font.size = Pt(11)
        try:
            for i, pt in enumerate(chart2.series[0].points):
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = _RAG.get(reports[i].rag_color, _AMBER)
        except Exception: pass

        # Insight strip
        worst = max(reports, key=lambda r: r.metrics.get("max_delay_days",0))
        best  = min(reports, key=lambda r: r.metrics.get("max_delay_days",0))
        note  = (f"Worst delay: {worst.project_id.replace('_',' ').title()} ({worst.metrics.get('max_delay_days',0)}d)  |  "
                 f"Best schedule: {best.project_id.replace('_',' ').title()} ({best.metrics.get('max_delay_days',0)}d)")
        _rect(slide, Inches(0.4), Inches(5.95), Inches(12.5), Inches(0.4), _rgb(0x0A,0x1A,0x2A))
        _txt(slide, note, Inches(0.5), Inches(5.98), Inches(12.3), Inches(0.34),
             sz=10, col=_ACCENT, align=PP_ALIGN.CENTER)

    # ── Slide 7: Emerging Risks (was _s5) ─────────────────────────
    def _s7_risks(self, prs, reports):
        return self._s5_risks_impl(prs, reports)

    def _s5_risks_impl(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide); _hdr(slide, "EMERGING RISKS & COMMON BLOCKERS ACROSS PORTFOLIO")

        # Aggregate all blockers
        all_blockers = []
        for r in reports:
            for b in r.metrics.get("active_blockers", []):
                all_blockers.append({"project": r.project_id.replace("_"," ").title(), "blocker": b})

        # Left: risk heat map by project
        _txt(slide, "PROJECT RISK HEAT MAP",
             Inches(0.4), Inches(1.2), Inches(5.5), Inches(0.3),
             sz=10, bold=True, col=_ACCENT)
        risk_metrics = [
            ("Max Delay", lambda r: r.metrics.get("max_delay_days",0), 100, 20),
            ("At-Risk Tasks", lambda r: r.metrics.get("at_risk_tasks",0), 10, 3),
            ("Velocity Gap", lambda r: abs((r.metrics.get("velocity_deficit") or 0)*100), 50, 10),
        ]
        _rect(slide, Inches(0.4), Inches(1.55), Inches(5.5), Inches(0.35), _ACCENT)
        _txt(slide, "Project", Inches(0.45), Inches(1.57), Inches(2), Inches(0.3), sz=9, bold=True)
        for i, (lbl,_,_,_) in enumerate(risk_metrics):
            _txt(slide, lbl, Inches(2.5+i*1.1), Inches(1.57), Inches(1.0), Inches(0.3), sz=8, bold=True)

        for ri, rep in enumerate(reports):
            y = Inches(1.93 + ri*0.52)
            _rect(slide, Inches(0.4), y, Inches(5.5), Inches(0.5), _ROWS[ri%2])
            _txt(slide, rep.project_id.replace("_"," ").title()[:16],
                 Inches(0.45), y+Inches(0.07), Inches(2.0), Inches(0.38), sz=9, col=_GREY)
            for i, (_, fn, max_v, red_v) in enumerate(risk_metrics):
                val = fn(rep)
                col = _RED if val >= red_v else (_AMBER if val > red_v*0.5 else _GREEN)
                _rect(slide, Inches(2.5+i*1.1), y+Inches(0.1), Inches(0.9), Inches(0.28), col)
                _txt(slide, str(int(val)), Inches(2.5+i*1.1), y+Inches(0.1),
                     Inches(0.9), Inches(0.28), sz=8, bold=True, align=PP_ALIGN.CENTER)

        # Right: common blockers
        _txt(slide, "ACTIVE BLOCKERS BY PROJECT",
             Inches(6.2), Inches(1.2), Inches(6.8), Inches(0.3),
             sz=10, bold=True, col=_ACCENT)
        if all_blockers:
            _rect(slide, Inches(6.2), Inches(1.55), Inches(6.8), Inches(0.35), _ACCENT)
            _txt(slide, "Project", Inches(6.25), Inches(1.57), Inches(2.0), Inches(0.3), sz=9, bold=True)
            _txt(slide, "Blocker", Inches(8.3), Inches(1.57), Inches(4.5), Inches(0.3), sz=9, bold=True)
            for bi, item in enumerate(all_blockers[:8]):
                y = Inches(1.93 + bi*0.52)
                _rect(slide, Inches(6.2), y, Inches(6.8), Inches(0.5), _ROWS[bi%2])
                pri_col = _RED if any(k in item["blocker"].lower() for k in ["sign","block","critical"]) else _AMBER
                _rect(slide, Inches(6.2), y, Inches(0.06), Inches(0.5), pri_col)
                _txt(slide, item["project"][:16], Inches(6.28), y+Inches(0.07),
                     Inches(2.0), Inches(0.38), sz=9, col=_GREY)
                _txt(slide, item["blocker"][:55], Inches(8.3), y+Inches(0.07),
                     Inches(4.6), Inches(0.38), sz=9, col=_WHITE)
        else:
            _txt(slide, "✓  No active blockers across the portfolio",
                 Inches(6.2), Inches(2.0), Inches(6.8), Inches(0.4), sz=11, col=_GREEN)

    # ── Slide 8: Strategic Recommendations (was _s6) ───────────────
    def _s8_recommendations(self, prs, reports):
        return self._s6_recommendations_impl(prs, reports)

    def _s6_recommendations_impl(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide); _hdr(slide, "STRATEGIC RECOMMENDATIONS — PORTFOLIO LEVEL")

        n = len(reports)
        red   = [r for r in reports if r.rag_color == "RED"]
        det   = [r for r in reports if r.metrics.get("timeline_trajectory") == "DETERIORATING"]
        delays = [r.metrics.get("max_delay_days",0) for r in reports]

        recs = []
        if len(red) == n:
            recs.append(("CRITICAL", _RED,
                "Convene emergency steering committee for all active projects. "
                "All projects are RED — this is a portfolio-level delivery crisis requiring "
                "C-suite visibility and resource reallocation decisions within 5 days."))
        if det:
            names = ", ".join(r.project_id.replace("_"," ").title() for r in det)
            recs.append(("IMMEDIATE", _RED,
                f"Assign a dedicated recovery manager to {names}. "
                "DETERIORATING trajectory means delays are accelerating — "
                "each week of inaction increases recovery cost exponentially."))
        if max(delays, default=0) > 50:
            worst = max(reports, key=lambda r: r.metrics.get("max_delay_days",0))
            recs.append(("SHORT-TERM", _AMBER,
                f"Re-baseline the schedule for {worst.project_id.replace('_',' ').title()} "
                f"(current max delay: {worst.metrics.get('max_delay_days',0)} days). "
                "Original timeline is no longer achievable — a revised plan with client sign-off is needed."))
        recs.append(("SHORT-TERM", _AMBER,
            "Implement a portfolio-wide blocker escalation process. "
            "Common approval/sign-off blockers appear across multiple projects — "
            "a centralised escalation path would unblock several projects simultaneously."))
        recs.append(("STRATEGIC", _ACCENT,
            "Introduce weekly cross-project stand-ups between PMs to share delivery patterns, "
            "surface shared risks early, and replicate practices from higher-performing projects."))
        recs.append(("ONGOING", _GREEN,
            "Continue automated weekly health reporting via the APScheduler pipeline. "
            "Establish a monthly VP review cadence using this presentation as the standing agenda."))

        priority_order = ["CRITICAL","IMMEDIATE","SHORT-TERM","STRATEGIC","ONGOING"]
        recs.sort(key=lambda x: priority_order.index(x[0]) if x[0] in priority_order else 99)

        for i, (prio, col, text) in enumerate(recs[:6]):
            y = Inches(1.25 + i*0.97)
            _rect(slide, Inches(0.4), y, Inches(12.5), Inches(0.9), _ROWS[i%2])
            _rect(slide, Inches(0.4), y, Inches(0.08), Inches(0.9), col)
            _rect(slide, Inches(0.55), y+Inches(0.1), Inches(1.2), Inches(0.28), col)
            _txt(slide, prio, Inches(0.55), y+Inches(0.1), Inches(1.2), Inches(0.28),
                 sz=7, bold=True, align=PP_ALIGN.CENTER)
            _txt(slide, text, Inches(1.9), y+Inches(0.08), Inches(11.0), Inches(0.76),
                 sz=11, col=_GREY, wrap=True)

    # ── Slide 9: Appendix (was _s7) ────────────────────────────────
    def _s9_appendix(self, prs, reports):
        return self._s7_appendix_impl(prs, reports)

    def _s7_appendix_impl(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide); _hdr(slide, "APPENDIX: DETAILED METRICS PER PROJECT")

        fields = [
            ("RAG Status",          lambda r: r.rag_color),
            ("Manager",             lambda r: r.metrics.get("manager_name") or "—"),
            ("Stage",               lambda r: str(r.metrics.get("project_stage") or "—")[:30]),
            ("Completion",          lambda r: f"{r.metrics.get('completion_rate',0)*100:.1f}%"),
            ("Expected",            lambda r: f"{r.metrics.get('expected_completion_rate',0)*100:.1f}%"),
            ("Velocity Deficit",    lambda r: f"{(r.metrics.get('velocity_deficit') or 0)*100:+.1f}%"),
            ("Max Delay",           lambda r: f"{r.metrics.get('max_delay_days',0)}d"),
            ("Tasks Behind",        lambda r: str(r.metrics.get('tasks_behind_schedule',0))),
            ("At-Risk Tasks",       lambda r: str(r.metrics.get('at_risk_tasks',0))),
            ("On Hold",             lambda r: str(r.metrics.get('tasks_on_hold',0))),
            ("Blockers",            lambda r: str(len(r.metrics.get('active_blockers',[])))),
            ("Trajectory",          lambda r: r.metrics.get('timeline_trajectory','—')),
            ("Sentiment",           lambda r: f"{r.metrics.get('sentiment_score',0):.2f} ({r.metrics.get('sentiment_label','—')})"),
            ("Confidence",          lambda r: f"{r.metrics.get('confidence',1.0)*100:.0f}%"),
            ("Source File",         lambda r: r.source_file or "—"),
            ("Generated",           lambda r: datetime.utcnow().strftime("%Y-%m-%d")),
        ]

        # Column headers
        col_w = Inches(3.0)
        _rect(slide, Inches(0.4), Inches(1.25), Inches(3.2), Inches(0.38), _ACCENT)
        _txt(slide, "Metric", Inches(0.45), Inches(1.27), Inches(3.1), Inches(0.34), sz=9, bold=True)
        for ci, rep in enumerate(reports[:3]):
            cx = Inches(3.65 + ci * 3.05)
            _rect(slide, cx, Inches(1.25), Inches(2.95), Inches(0.38), _ACCENT)
            _txt(slide, rep.project_id.replace("_"," ").title()[:20],
                 cx+Inches(0.05), Inches(1.27), Inches(2.9), Inches(0.34), sz=9, bold=True)

        for ri, (label, fn) in enumerate(fields):
            y = Inches(1.66 + ri*0.32)
            _rect(slide, Inches(0.4), y, Inches(3.2), Inches(0.30), _ROWS[ri%2])
            _txt(slide, label, Inches(0.45), y+Inches(0.02), Inches(3.1), Inches(0.26),
                 sz=8, col=_GREY)
            for ci, rep in enumerate(reports[:3]):
                try: val = fn(rep)
                except Exception: val = "—"
                cx = Inches(3.65 + ci*3.05)
                _rect(slide, cx, y, Inches(2.95), Inches(0.30), _ROWS[ri%2])
                _txt(slide, val, cx+Inches(0.05), y+Inches(0.02),
                     Inches(2.85), Inches(0.26), sz=8, col=_WHITE)

    # ── Slide 5: EVM S-Curve (one chart per project) ───────────────
    def _s5_evm_scurve(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide); _hdr(slide, "EVM S-CURVE — PLANNED VS ACTUAL COMPLETION BY PROJECT")

        valid = [r for r in reports if r.metrics.get("metric_breakdown", {}).get("trajectory_data") or r.metrics.get("trajectory_data")]
        if not valid:
            _txt(slide, "Insufficient date data to render S-curves. Ensure project Excel files have Baseline Start/Finish columns.",
                 Inches(0.5), Inches(2.0), Inches(12), Inches(1.0), sz=14, col=_GREY)
            return

        # Divide slide width across projects
        n = min(len(valid), 3)
        chart_w = Inches(12.5 / n)

        for ci, rep in enumerate(valid[:n]):
            m  = rep.metrics
            mb = m.get("metric_breakdown", {})
            td = m.get("trajectory_data", mb.get("trajectory_data", []))
            rag = rep.rag_color

            # Project label
            cx = Inches(0.3 + ci * (12.5 / n))
            _txt(slide, rep.project_id.replace("_", " ").title()[:20],
                 cx, Inches(1.15), chart_w, Inches(0.3),
                 sz=11, bold=True, col=_RAG.get(rag, _ACCENT))

            if len(td) < 2:
                _txt(slide, "Insufficient date data",
                     cx, Inches(1.5), chart_w, Inches(0.4), sz=9, col=_GREY)
                continue

            dates   = [pt["date"][:10] for pt in td if not pt.get("is_forecast")]
            planned = [float(pt.get("planned", 0)) for pt in td if not pt.get("is_forecast")]
            actual  = []
            for pt in td:
                if pt.get("is_forecast"):
                    continue
                v = pt.get("actual")
                actual.append(float(v) if v is not None else (actual[-1] if actual else 0.0))

            if len(dates) < 2:
                continue

            from pptx.chart.data import ChartData as _CD
            cd = _CD()
            cd.categories = dates
            cd.add_series("Planned", tuple(planned))
            cd.add_series("Actual", tuple(actual))

            chart = slide.shapes.add_chart(
                XL_CHART_TYPE.LINE,
                cx, Inches(1.5), chart_w - Inches(0.1), Inches(5.6),
                cd
            ).chart

            chart.has_legend = True
            chart.has_title  = False
            try:
                chart.legend.position          = 4
                chart.legend.include_in_layout = False
                chart.legend.font.size         = Pt(8)
                chart.legend.font.color.rgb    = _WHITE
                # Planned = grey dashed
                s0 = chart.series[0]
                s0.format.line.color.rgb = _rgb(0x7F, 0x8C, 0x8D)
                s0.format.line.width     = Pt(2)
                s0.format.line.dash_style = 4
                s0.marker.style          = -4096
                # Actual = RAG colour
                s1 = chart.series[1]
                s1.format.line.color.rgb = _RAG.get(rag, _ACCENT)
                s1.format.line.width     = Pt(3)
                s1.marker.style          = -4096
            except Exception:
                pass

        # Summary strip
        _rect(slide, Inches(0), Inches(7.1), _W, Inches(0.4), _MID)
        summary = " | ".join(
            f"{r.project_id.replace('_',' ').title()}: {r.metrics.get('completion_rate',0)*100:.0f}% actual vs {r.metrics.get('expected_completion_rate',0)*100:.0f}% planned"
            for r in valid[:3]
        )
        _txt(slide, summary, Inches(0.3), Inches(7.12), Inches(12.7), Inches(0.3),
             sz=9, col=_GREY, align=PP_ALIGN.CENTER)

    # ── Slide 6: Task Status Donut (one per project) ────────────────
    def _s6_task_donut(self, prs, reports):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _bg(slide); _hdr(slide, "TASK STATUS BREAKDOWN BY PROJECT")

        n = min(len(reports), 3)

        for ci, rep in enumerate(reports[:n]):
            m   = rep.metrics
            mb  = m.get("metric_breakdown", {})
            tsb = m.get("task_status_breakdown", mb.get("task_status_breakdown", {}))
            rag = rep.rag_color

            cx = Inches(0.3 + ci * (13.0 / n))
            cw = Inches(13.0 / n - 0.2)

            # Project label
            _txt(slide, rep.project_id.replace("_", " ").title()[:22],
                 cx, Inches(1.15), cw, Inches(0.35),
                 sz=12, bold=True, col=_RAG.get(rag, _ACCENT))

            if not tsb or not any(tsb.values()):
                _txt(slide, "No task data available",
                     cx, Inches(1.6), cw, Inches(0.4), sz=10, col=_GREY)
                continue

            labels = list(tsb.keys())
            values = [int(v) for v in tsb.values()]
            total  = sum(values)

            from pptx.chart.data import ChartData as _CD
            cd = _CD()
            cd.categories = labels
            cd.add_series("Tasks", tuple(values))

            donut = slide.shapes.add_chart(
                XL_CHART_TYPE.DOUGHNUT,
                cx, Inches(1.55), cw, Inches(5.5),
                cd
            ).chart

            donut.has_legend = True
            donut.has_title  = True
            donut.chart_title.text_frame.text = f"{total} Tasks"
            donut.chart_title.text_frame.paragraphs[0].font.size  = Pt(14)
            donut.chart_title.text_frame.paragraphs[0].font.bold  = True
            donut.chart_title.text_frame.paragraphs[0].font.color.rgb = _WHITE
            try:
                donut.legend.position          = 4
                donut.legend.include_in_layout = False
                donut.legend.font.size         = Pt(9)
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

            # Breakdown text below
            y_off = Inches(7.1)
            for lbl, val in zip(labels, values):
                pct = f"{val/total*100:.0f}%" if total else "0%"
                _txt(slide, f"{lbl}: {val} ({pct})",
                     cx, y_off, cw, Inches(0.25), sz=8, col=_GREY)
                y_off += Inches(0.26)

    def _rgb_local(self, r, g, b): return RGBColor(r, g, b)
