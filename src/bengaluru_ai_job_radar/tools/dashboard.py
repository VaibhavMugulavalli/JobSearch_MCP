"""MCP Tool: render_job_dashboard — FastMCP Prefab UI dashboard for saved jobs.

This tool returns a Prefab component tree that renders as a rich dashboard
inside any MCP host that supports FastMCP Apps / Prefab.

If Prefab components are unavailable, it falls back to returning structured
JSON data with a message explaining the limitation.
"""

from __future__ import annotations

import logging

from bengaluru_ai_job_radar.storage.json_store import JobRadarStore

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Try to import Prefab components — graceful degradation if missing
# ---------------------------------------------------------------------------
_PREFAB_AVAILABLE = False
try:
    from prefab_ui.components import (
        Badge,
        Card,
        CardContent,
        CardHeader,
        Column,
        DataTable,
        DataTableColumn,
        Heading,
        Row,
        Text,
    )
    _PREFAB_AVAILABLE = True
except ImportError:
    logger.warning("prefab_ui not installed — dashboard will return JSON fallback.")

try:
    from prefab_ui.components.charts import BarChart
    _BAR_CHART_AVAILABLE = True
except ImportError:
    _BAR_CHART_AVAILABLE = False


# ---------------------------------------------------------------------------
# Priority/status badge variants
# ---------------------------------------------------------------------------
_PRIORITY_VARIANT = {
    "urgent": "destructive",
    "high": "destructive",
    "medium": "secondary",
    "low": "outline",
}

_STATUS_VARIANT = {
    "not_applied": "outline",
    "saved": "secondary",
    "applied": "default",
    "followed_up": "default",
    "interviewing": "default",
    "offer": "success",
    "rejected": "destructive",
    "closed": "secondary",
}


def register_dashboard_tool(mcp, store: JobRadarStore) -> None:
    """Register the render_job_dashboard tool on the given FastMCP instance."""

    if _PREFAB_AVAILABLE:
        @mcp.tool(app=True)
        def render_job_dashboard(
            include_archived: bool = False,
            min_fit_score: int = 0,
        ) -> Column:
            """Render a Prefab UI dashboard showing saved AI job leads from JSON.

            Displays summary metrics, top matches, a full job table, recent
            activity, and skill frequency.

            Args:
                include_archived: Include archived/closed jobs.
                min_fit_score: Minimum fit score filter (0-100).

            Returns:
                A Prefab Column component tree rendered as an interactive dashboard.
            """
            data = store.get_dashboard_data(include_archived=include_archived)
            summary = data["summary"]
            jobs = data["jobs"]
            recent_events = data["recent_events"]
            top_skills = data["top_skills"]
            status_counts = data["status_counts"]

            # Apply min_fit_score filter
            if min_fit_score > 0:
                jobs = [j for j in jobs if j.get("fit_score", 0) >= min_fit_score]

            with Column(gap=6) as root:

                # ── Header ──────────────────────────────────────
                with Card():
                    with CardHeader():
                        Heading("🎯 Bengaluru AI Job Radar", level=1)
                    with CardContent():
                        Text(
                            "Local AI internship and early-career job tracker "
                            "powered by Tavily + JSON + FastMCP Prefab."
                        )

                # ── Summary cards ────────────────────────────────
                with Row(gap=4):
                    with Card():
                        with CardContent():
                            Heading(str(summary["total_jobs"]), level=2)
                            Text("Total Jobs")
                    with Card():
                        with CardContent():
                            Heading(str(summary["not_applied"]), level=2)
                            Text("Not Applied")
                    with Card():
                        with CardContent():
                            Heading(str(summary["applied"]), level=2)
                            Text("Applied")
                    with Card():
                        with CardContent():
                            Heading(str(summary["interviewing"]), level=2)
                            Text("Interviewing")
                    with Card():
                        with CardContent():
                            Heading(str(summary["average_fit_score"]), level=2)
                            Text("Avg Fit Score")
                    with Card():
                        with CardContent():
                            Heading(str(summary["high_priority_count"]), level=2)
                            Text("High Priority")

                # ── Top matches ──────────────────────────────────
                top_matches = sorted(jobs, key=lambda j: j.get("fit_score", 0), reverse=True)[:5]
                if top_matches:
                    with Card():
                        with CardHeader():
                            Heading("⭐ Top Matches", level=3)
                        with CardContent():
                            for job in top_matches:
                                with Row(gap=3):
                                    Badge(str(job.get("fit_score", 0)), variant="default")
                                    Text(f"{job.get('company_name', 'unknown').title()} — {job.get('role_title', '')}")
                                    Badge(
                                        job.get("priority", "medium"),
                                        variant=_PRIORITY_VARIANT.get(job.get("priority", "medium"), "secondary"),
                                    )
                                    source_url = ""
                                    if job.get("sources"):
                                        source_url = job["sources"][0].get("source_url", "")
                                    if source_url:
                                        Text(f"🔗 {source_url[:60]}...")

                # ── Main job table ───────────────────────────────
                if jobs:
                    table_rows = []
                    for j in jobs:
                        source_url = ""
                        if j.get("sources"):
                            source_url = j["sources"][0].get("source_url", "")
                        skills_str = ", ".join(j.get("skills", [])[:5])
                        table_rows.append({
                            "Company": (j.get("company_name") or "unknown").title(),
                            "Role": j.get("role_title", ""),
                            "Type": j.get("role_type", "unknown"),
                            "Location": j.get("location", ""),
                            "Work Mode": j.get("work_mode", "unknown"),
                            "Fit Score": str(j.get("fit_score", 0)),
                            "Priority": j.get("priority", "medium"),
                            "Status": j.get("status", "not_applied"),
                            "Skills": skills_str,
                            "Compensation": j.get("compensation", "unknown"),
                            "Source": source_url[:80] if source_url else "—",
                        })

                    with Card():
                        with CardHeader():
                            Heading("📋 All Job Leads", level=3)
                        with CardContent():
                            DataTable(
                                columns=[
                                    DataTableColumn(key="Company", header="Company"),
                                    DataTableColumn(key="Role", header="Role"),
                                    DataTableColumn(key="Type", header="Type"),
                                    DataTableColumn(key="Location", header="Location"),
                                    DataTableColumn(key="Work Mode", header="Work Mode"),
                                    DataTableColumn(key="Fit Score", header="Fit"),
                                    DataTableColumn(key="Priority", header="Priority"),
                                    DataTableColumn(key="Status", header="Status"),
                                    DataTableColumn(key="Skills", header="Skills"),
                                    DataTableColumn(key="Compensation", header="Compensation"),
                                    DataTableColumn(key="Source", header="Source"),
                                ],
                                rows=table_rows,
                            )

                # ── Recent activity ──────────────────────────────
                if recent_events:
                    with Card():
                        with CardHeader():
                            Heading("🕐 Recent Activity", level=3)
                        with CardContent():
                            for evt in recent_events[:5]:
                                with Row(gap=2):
                                    Badge(
                                        evt.get("new_status", ""),
                                        variant=_STATUS_VARIANT.get(evt.get("new_status", ""), "outline"),
                                    )
                                    Text(
                                        f"{evt.get('role_title', '')} — "
                                        f"{evt.get('old_status', '?')} → {evt.get('new_status', '?')}"
                                    )
                                    if evt.get("event_note"):
                                        Text(f"Note: {evt['event_note']}")

                # ── Status distribution ──────────────────────────
                if status_counts and _BAR_CHART_AVAILABLE:
                    with Card():
                        with CardHeader():
                            Heading("📊 Status Distribution", level=3)
                        with CardContent():
                            try:
                                BarChart(
                                    data=[{"name": sc["status"], "value": sc["count"]} for sc in status_counts],
                                    x_key="name",
                                    y_key="value",
                                )
                            except Exception:
                                # Fallback if BarChart API differs
                                for sc in status_counts:
                                    with Row(gap=2):
                                        Badge(sc["status"], variant="outline")
                                        Text(f"× {sc['count']}")
                elif status_counts:
                    with Card():
                        with CardHeader():
                            Heading("📊 Status Distribution", level=3)
                        with CardContent():
                            for sc in status_counts:
                                with Row(gap=2):
                                    Badge(sc["status"], variant="outline")
                                    Text(f"× {sc['count']}")

                # ── Top skills ───────────────────────────────────
                if top_skills:
                    with Card():
                        with CardHeader():
                            Heading("🛠️ Top Skills", level=3)
                        with CardContent():
                            with Row(gap=2):
                                for skill_item in top_skills[:10]:
                                    Badge(
                                        f"{skill_item['skill']} ({skill_item['count']})",
                                        variant="secondary",
                                    )

                # ── Footer ───────────────────────────────────────
                with Card():
                    with CardContent():
                        Text(
                            "Dashboard generated by Bengaluru AI Job Radar "
                            "• Data source: local JSON • Search: Tavily API"
                        )

            return root

    else:
        # Fallback: no Prefab available
        @mcp.tool
        def render_job_dashboard(
            include_archived: bool = False,
            min_fit_score: int = 0,
        ) -> dict:
            """Render job dashboard data as structured JSON (Prefab UI not available).

            Returns summary metrics, job list, recent activity, and skill frequency
            as a JSON dict. Install 'prefab-ui' for the full interactive dashboard.

            Args:
                include_archived: Include archived/closed jobs.
                min_fit_score: Minimum fit score filter (0-100).
            """
            data = store.get_dashboard_data(include_archived=include_archived)

            if min_fit_score > 0:
                data["jobs"] = [
                    j for j in data["jobs"] if j.get("fit_score", 0) >= min_fit_score
                ]

            data["_note"] = (
                "prefab-ui is not installed. Install it with: pip install 'fastmcp[apps]' prefab-ui. "
                "This JSON fallback contains the same data that would appear in the Prefab dashboard."
            )
            return data
