"""Bengaluru AI Job Radar — FastMCP server entrypoint.

This module initializes the FastMCP server, the JSON store, and registers
all three MCP tools:
    1. search_ai_jobs    — Internet search via Tavily
    2. job_tracker_db    — CRUD operations on local JSON
    3. render_job_dashboard — Prefab UI dashboard
"""

from __future__ import annotations

import logging
import sys

from fastmcp import FastMCP

from bengaluru_ai_job_radar.config import get_database_path
from bengaluru_ai_job_radar.storage.json_store import JobRadarStore
from bengaluru_ai_job_radar.tools.search import register_search_tool
from bengaluru_ai_job_radar.tools.database import register_database_tool
from bengaluru_ai_job_radar.tools.dashboard import register_dashboard_tool

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)-30s  %(levelname)-7s  %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# FastMCP server
# ---------------------------------------------------------------------------
mcp = FastMCP("Bengaluru AI Job Radar")

# ---------------------------------------------------------------------------
# Initialize storage
# ---------------------------------------------------------------------------
db_path = get_database_path()
logger.info("JSON database path: %s", db_path)
store = JobRadarStore(db_path)

# ---------------------------------------------------------------------------
# Register tools
# ---------------------------------------------------------------------------
register_search_tool(mcp)
register_database_tool(mcp, store)
register_dashboard_tool(mcp, store)

logger.info("Registered MCP tools: search_ai_jobs, job_tracker_db, render_job_dashboard")

# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    mcp.run()
