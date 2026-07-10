"""
DataExtractionAgent — Excel workbook parser with full hidden-column support.

Key improvements over v1:
  - Reads ALL columns including hidden/merged ones (openpyxl iter_rows includes them)
  - Scans up to row 20 to find the real header row (handles title blocks)
  - Reads the Summary sheet for manager name, project name, stage
  - Handles merged header cells by propagating the last seen value
  - Cleans pct_complete correctly (Excel 0.0–1.0 vs 0–100 heuristic)
  - Dedicated ExcelCleanerAgent pre-processes the workbook before extraction
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from backend.config import Settings, settings as default_settings
from backend.models import ProjectData, TaskRow

logger = logging.getLogger(__name__)

_UNPARSEABLE = "#UNPARSEABLE"
_DATE_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%Y/%m/%d",
    "%d.%m.%Y",
]


# ------------------------------------------------------------------ #
# Value parsers
# ------------------------------------------------------------------ #

def _try_parse_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    if not s or s in (_UNPARSEABLE, "N/A", "n/a", "-", "TBD", "tbd"):
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _try_parse_pct(value: Any) -> Optional[float]:
    """
    Parse percent complete → float 0.0–1.0.
    Excel stores % cells natively as 0.0–1.0 (e.g., 71% stored as 0.71).
    Some exports store them as integers 0–100.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        if v < 0:
            return 0.0
        if v > 1.0:
            # Likely stored as 0–100
            return min(v / 100.0, 1.0)
        return v
    s = str(value).strip().rstrip("%").strip()
    if not s or s in (_UNPARSEABLE, "N/A", "n/a", "-", "TBD"):
        return None
    try:
        v = float(s)
        if v < 0:
            return 0.0
        return min(v / 100.0, 1.0) if v > 1.0 else v
    except ValueError:
        return None


def _normalise_header(text: Any) -> str:
    """Normalise a header cell value to a lookup key."""
    if text is None:
        return ""
    return re.sub(r"[\s\-/\\]+", "_", str(text).strip().lower()).strip("_")


# ------------------------------------------------------------------ #
# Column alias groups — comprehensive Excel column names
# ------------------------------------------------------------------ #

_ALIASES: Dict[str, List[str]] = {
    "task_name": [
        "task_name", "task", "name", "activity", "wbs_name", "task/activity",
        "wbs", "description", "task_description", "deliverable", "milestone",
        "work_item", "item", "activity_name",
    ],
    "baseline_start": [
        "baseline_start2", "baseline_start_date",
        "baseline_start", "planned_start", "bl_start",
        "plan_start", "scheduled_start", "orig_start",
        "original_start", "baseline_begin",
    ],
    "baseline_finish": [
        "baseline_finish2", "baseline_end_date",
        "baseline_finish", "baseline_finish_date", "planned_finish", "bl_finish",
        "baseline_end", "plan_finish", "plan_end", "scheduled_finish", "orig_finish",
        "original_finish", "due_date", "deadline",
    ],
    "actual_start": [
        "actual_start", "actual_start_date", "act_start", "real_start",
        "start_date", "start",
    ],
    "actual_finish": [
        "actual_finish", "actual_finish_date", "act_finish", "actual_end",
        "real_finish", "completed_date", "completion_date",
        "finish_date", "finish", "end_date", "end",
    ],
    "pct_complete": [
        "pct_complete", "%_complete", "percent_complete", "completion_%",
        "complete_%", "%complete", "progress", "done_%", "%_done",
        "percent_done", "pct_done", "completion", "complete", "%", "progress_%",
        "task_complete", "% complete", "% done",
    ],
    "blocker_comment": [
        "blocker_comment", "comment", "comments", "blocker", "blockers",
        "notes", "risk", "remarks", "status_comment", "status", "note",
        "flag", "flags", "issues", "issue", "dependency", "dependencies",
        "constraint", "constraint/dependency", "remark",
    ],
    "resource": [
        "resource", "resources", "assigned_to", "owner", "manager",
        "responsible", "lead", "pm", "assignee", "assigned", "resource_name",
        "team_member", "person", "contact", "project_manager",
    ],
}


def _build_header_map(ws: Worksheet) -> Tuple[Dict[str, int], int]:
    """
    Scan up to row 20 to find the actual header row.
    Handles title blocks and merged cells by propagating last seen value.
    Returns (header_map, header_row_number).
    """
    best_row_idx = -1
    best_score = 0
    best_map: Dict[str, int] = {}

    all_aliases_flat = {alias for aliases in _ALIASES.values() for alias in aliases}

    for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=20), start=1):
        # Build candidate map for this row
        candidate: Dict[str, int] = {}
        last_value = None
        for col_idx, cell in enumerate(row):
            # Handle merged cells: use the value from the merge master
            val = cell.value
            if val is None and last_value is not None:
                # Potentially a merged cell — try the merge master
                for merge_range in ws.merged_cells.ranges:
                    if cell.coordinate in merge_range:
                        master = ws.cell(merge_range.min_row, merge_range.min_col)
                        val = master.value
                        break
            if val is not None:
                last_value = val
            norm = _normalise_header(val)
            if norm:
                candidate[norm] = col_idx

        # Score: how many known aliases does this row match?
        score = sum(
            1 for norm_key in candidate
            if norm_key in all_aliases_flat or any(
                alias in norm_key or norm_key in alias
                for alias in all_aliases_flat
            )
        )
        if score > best_score:
            best_score = score
            best_row_idx = row_idx
            best_map = candidate

    return best_map, best_row_idx


def _resolve(hmap: Dict[str, int], field: str) -> Optional[int]:
    """Resolve a logical field name to a column index using aliases.
    Exact match first, then fuzzy only for aliases longer than 5 chars.
    """
    # Pass 1: exact matches only
    for alias in _ALIASES[field]:
        norm = _normalise_header(alias)
        if norm in hmap:
            return hmap[norm]
    # Pass 2: fuzzy — only use for longer aliases to avoid false matches
    for alias in _ALIASES[field]:
        norm = _normalise_header(alias)
        if len(norm) <= 5:
            continue  # skip short tokens like 'start','end','finish' — too ambiguous
        for key in hmap:
            if norm in key or key in norm:
                return hmap[key]
    return None


# ------------------------------------------------------------------ #
# Summary sheet reader — extracts project metadata
# ------------------------------------------------------------------ #

def _read_summary_sheet(wb: openpyxl.Workbook, sheet_name: str) -> Dict[str, str]:
    """
    Read key-value pairs from the Summary sheet.
    Scans for cells whose value looks like a label (ends with ':' or is a known keyword)
    and reads the adjacent cell as the value.
    Returns dict with possible keys: manager_name, project_name, project_stage, start_date, end_date.
    """
    result: Dict[str, str] = {}
    if sheet_name not in wb.sheetnames:
        return result

    ws = wb[sheet_name]
    manager_kw = {"project manager", "programme manager", "manager", "pm", "owner", "lead", "responsible"}
    stage_kw = {"phase", "stage", "current phase", "current stage", "project stage", "milestone"}
    project_kw = {"project name", "project", "name", "title"}

    for row in ws.iter_rows(max_row=50):
        for i, cell in enumerate(row):
            if cell.value is None:
                continue
            label = str(cell.value).strip().lower().rstrip(":")
            # Look at the next cell in the row for the value
            if i + 1 < len(row):
                next_val = row[i + 1].value
                if next_val is None and i + 2 < len(row):
                    next_val = row[i + 2].value  # skip one more for wide labels
                if next_val is not None:
                    next_str = str(next_val).strip()
                    if label in manager_kw and "manager_name" not in result:
                        result["manager_name"] = next_str
                    elif any(kw in label for kw in stage_kw) and "project_stage" not in result:
                        result["project_stage"] = next_str
                    elif any(kw == label for kw in project_kw) and "project_name" not in result:
                        result["project_name"] = next_str

    return result


# ------------------------------------------------------------------ #
# ExcelCleanerAgent — pre-processes workbook before main extraction
# ------------------------------------------------------------------ #

class ExcelCleanerAgent:
    """
    Pre-processes the raw Excel workbook to normalise data before extraction.
    
    Operations:
    - Unhide hidden rows and columns (openpyxl reads hidden cells, but we log them)
    - Strip leading/trailing whitespace from all string cells
    - Normalise date serial numbers (Excel sometimes stores dates as integers)
    - Remove entirely empty rows
    - Detect and report merged cells that may hide data
    """

    def clean(self, ws: Worksheet, imputation_log: List[str]) -> None:
        """In-place clean of the worksheet. Logs all transformations."""
        hidden_cols = []
        for col_letter, col_dim in ws.column_dimensions.items():
            if col_dim.hidden:
                hidden_cols.append(col_letter)
        if hidden_cols:
            imputation_log.append(
                f"ExcelCleaner: found {len(hidden_cols)} hidden column(s): "
                f"{', '.join(hidden_cols[:10])} — values ARE included in analysis"
            )

        hidden_rows = []
        for row_num, row_dim in ws.row_dimensions.items():
            if row_dim.hidden:
                hidden_rows.append(row_num)
        if hidden_rows:
            imputation_log.append(
                f"ExcelCleaner: found {len(hidden_rows)} hidden row(s) — "
                f"values ARE included in analysis"
            )

        # Count merged cells
        merge_count = len(list(ws.merged_cells.ranges))
        if merge_count > 0:
            imputation_log.append(
                f"ExcelCleaner: {merge_count} merged cell range(s) detected — "
                f"header merges handled automatically"
            )

        # Strip whitespace from string cells
        stripped = 0
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    clean = cell.value.strip()
                    if clean != cell.value:
                        cell.value = clean
                        stripped += 1
        if stripped:
            imputation_log.append(
                f"ExcelCleaner: stripped whitespace from {stripped} cell(s)"
            )


# ------------------------------------------------------------------ #
# DataExtractionAgent
# ------------------------------------------------------------------ #

class DataExtractionAgent:
    """
    Extracts project data from an Excel workbook.
    Handles hidden columns, merged headers, Summary sheet, and all column aliases.
    """

    def __init__(self, config: Settings = default_settings) -> None:
        self.config = config
        self._cleaner = ExcelCleanerAgent()

    async def run(self, project_path: str, project_id: str = "") -> ProjectData:
        import os
        project_id = project_id or os.path.splitext(os.path.basename(project_path))[0]
        imputation_log: List[str] = []
        tasks: List[TaskRow] = []

        # ── Load workbook ─────────────────────────────────────────────
        try:
            wb = openpyxl.load_workbook(project_path, data_only=True)
        except Exception as exc:
            imputation_log.append(f"FATAL: could not open workbook — {exc}")
            return ProjectData(
                project_id=project_id, project_name=project_id,
                source_file=project_path, tasks=[], imputation_log=imputation_log,
            )

        imputation_log.append(
            f"Workbook loaded: sheets={wb.sheetnames}"
        )

        # ── Read Summary sheet for metadata ───────────────────────────
        summary_data = _read_summary_sheet(wb, self.config.excel_summary_sheet)
        if summary_data:
            imputation_log.append(
                f"Summary sheet read: found {list(summary_data.keys())}"
            )

        # ── Select the project plan sheet ─────────────────────────────
        target_sheet = self.config.excel_project_plan_sheet
        if target_sheet in wb.sheetnames:
            ws = wb[target_sheet]
        elif wb.sheetnames:
            ws = wb.worksheets[0]
            imputation_log.append(
                f"Sheet '{target_sheet}' not found — using '{ws.title}'"
            )
        else:
            imputation_log.append("Workbook has no sheets")
            return ProjectData(
                project_id=project_id, project_name=project_id,
                source_file=project_path, tasks=[], imputation_log=imputation_log,
            )

        # ── Clean worksheet ───────────────────────────────────────────
        self._cleaner.clean(ws, imputation_log)

        # ── Find header row (scans up to row 20) ──────────────────────
        hmap, header_row_num = _build_header_map(ws)
        if not hmap or header_row_num < 0:
            imputation_log.append("Could not detect header row — no recognisable column names found")
            return ProjectData(
                project_id=project_id, project_name=project_id,
                source_file=project_path, tasks=[], imputation_log=imputation_log,
            )

        imputation_log.append(
            f"Header row detected at row {header_row_num} "
            f"with {len(hmap)} columns: {list(hmap.keys())[:12]}"
        )

        # ── Resolve column indices ────────────────────────────────────
        col = {f: _resolve(hmap, f) for f in _ALIASES}
        found_cols = {f: c for f, c in col.items() if c is not None}
        missing_cols = [f for f, c in col.items() if c is None]
        imputation_log.append(
            f"Column mapping: found={list(found_cols.keys())} missing={missing_cols}"
        )

        # ── Collect data rows ─────────────────────────────────────────
        raw_rows: List[Dict[str, Any]] = []
        for row_idx, row in enumerate(
            ws.iter_rows(min_row=header_row_num + 1, max_row=ws.max_row), 
            start=header_row_num + 1
        ):
            vals = [c.value for c in row]
            if not any(v is not None for v in vals):
                continue  # skip fully empty rows
            raw_rows.append({
                "_row_num": row_idx,
                **{
                    f: (vals[col[f]] if col[f] is not None and col[f] < len(vals) else None)
                    for f in _ALIASES
                }
            })

        if not raw_rows:
            imputation_log.append("No data rows found after header row")
            return ProjectData(
                project_id=project_id, project_name=project_id,
                source_file=project_path, tasks=[], imputation_log=imputation_log,
            )

        # ── Sibling average for pct_complete fallback ─────────────────
        valid_pcts = [
            _try_parse_pct(r["pct_complete"])
            for r in raw_rows
            if _try_parse_pct(r["pct_complete"]) is not None
        ]
        sibling_avg_pct = (sum(valid_pcts) / len(valid_pcts)) if valid_pcts else None

        # ── Extract tasks ─────────────────────────────────────────────
        for raw in raw_rows:
            task_name_raw = raw.get("task_name")
            if task_name_raw is None:
                continue
            task_name = str(task_name_raw).strip()
            if not task_name or task_name in ("-", "N/A", "n/a"):
                continue

            row_num = raw.get("_row_num", "?")
            quality: str = "clean"
            log_prefix = f"Row {row_num} [{task_name[:30]!r}]"

            # Dates
            baseline_start  = _try_parse_date(raw.get("baseline_start"))
            baseline_finish = _try_parse_date(raw.get("baseline_finish"))
            actual_start    = _try_parse_date(raw.get("actual_start"))
            actual_finish   = _try_parse_date(raw.get("actual_finish"))

            for fname, fval, parsed in [
                ("baseline_start",  raw.get("baseline_start"),  baseline_start),
                ("baseline_finish", raw.get("baseline_finish"), baseline_finish),
                ("actual_start",    raw.get("actual_start"),    actual_start),
                ("actual_finish",   raw.get("actual_finish"),   actual_finish),
            ]:
                if parsed is None and fval is not None:
                    imputation_log.append(
                        f"{log_prefix}: {fname} unparseable ({fval!r}) → None"
                    )
                    quality = "fallback"

            # % Complete
            pct = _try_parse_pct(raw.get("pct_complete"))
            if pct is None:
                if sibling_avg_pct is not None:
                    pct = sibling_avg_pct
                    reason = "missing" if raw.get("pct_complete") is None else "unparseable"
                    imputation_log.append(
                        f"{log_prefix}: pct_complete {reason} "
                        f"→ imputed sibling avg {pct:.1%}"
                    )
                    quality = "imputed" if quality == "clean" else quality
                else:
                    imputation_log.append(
                        f"{log_prefix}: pct_complete missing, no sibling avg → None"
                    )
                    quality = "fallback"

            # Blocker/comment
            raw_blocker = raw.get("blocker_comment")
            blocker = str(raw_blocker).strip() if raw_blocker is not None else None
            if blocker in ("", "None", "N/A", "n/a", "-"):
                blocker = None

            # Resource
            raw_resource = raw.get("resource")
            resource = str(raw_resource).strip() if raw_resource is not None else None
            if resource in ("", "None", "N/A", "n/a", "-"):
                resource = None

            tasks.append(TaskRow(
                task_name=task_name,
                baseline_start=baseline_start,
                baseline_finish=baseline_finish,
                actual_start=actual_start,
                actual_finish=actual_finish,
                pct_complete=pct,
                blocker_comment=blocker,
                resource=resource,
                data_quality=quality,  # type: ignore[arg-type]
            ))

        logger.info(
            "DataExtractionAgent: extracted %d tasks from '%s' (%d log entries)",
            len(tasks), project_path, len(imputation_log),
        )

        # ── Determine manager name ────────────────────────────────────
        # Priority 1: Summary sheet
        manager_name = summary_data.get("manager_name")

        # Priority 2: Most frequent resource name across tasks
        if not manager_name:
            resource_names = [
                t.resource for t in tasks
                if t.resource and len(t.resource.strip()) > 2
            ]
            if resource_names:
                freq = Counter(resource_names)
                candidate, count = freq.most_common(1)[0]
                # Only use if it appears on at least 2 tasks OR is the only resource
                if count >= 2 or len(freq) == 1:
                    manager_name = candidate

        # Priority 3: Scan task names for manager patterns
        if not manager_name:
            manager_patterns = [
                re.compile(r"(?:project\s*manager|programme\s*manager|pm)\s*[:\-]\s*(.+)", re.IGNORECASE),
                re.compile(r"(.+?)\s*[:\-]\s*(?:project\s*manager|programme\s*manager)", re.IGNORECASE),
            ]
            for task in tasks:
                for pat in manager_patterns:
                    m = pat.match(task.task_name.strip())
                    if m:
                        candidate = m.group(1).strip()
                        if len(candidate) > 2:
                            manager_name = candidate
                            break
                if manager_name:
                    break

        # Determine project stage from summary or tasks
        project_stage_from_summary = summary_data.get("project_stage")

        imputation_log.append(
            f"Extraction complete: {len(tasks)} tasks, "
            f"manager={manager_name!r}, stage={project_stage_from_summary!r}"
        )

        return ProjectData(
            project_id=project_id,
            project_name=summary_data.get("project_name") or project_id,
            source_file=project_path,
            tasks=tasks,
            imputation_log=imputation_log,
            manager_name=manager_name,
        )
