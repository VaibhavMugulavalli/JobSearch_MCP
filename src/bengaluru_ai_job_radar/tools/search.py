"""MCP Tool: search_ai_jobs — Internet search via Tavily for AI roles in Bengaluru."""

from __future__ import annotations

import asyncio
import logging

from bengaluru_ai_job_radar.services.tavily_service import search_tavily

logger = logging.getLogger(__name__)


def register_search_tool(mcp) -> None:
    """Register the search_ai_jobs tool on the given FastMCP instance."""

    @mcp.tool
    def search_ai_jobs(
        role_query: str,
        location: str = "Bengaluru",
        max_results: int = 10,
        include_junior_roles: bool = True,
        include_internships: bool = True,
    ) -> dict:
        """Search the internet via Tavily for companies hiring AI Interns, ML Interns,
        GenAI Interns, LLM Engineer Interns, Junior AI Engineers, or early-career AI
        Engineers in Bengaluru.

        Args:
            role_query: Search intent, e.g. "AI Intern", "GenAI Intern", "LLM Engineer".
            location: Target city (default: Bengaluru).
            max_results: Number of results to return (1–20, default 10).
            include_junior_roles: Include junior AI engineer roles.
            include_internships: Include internship roles.

        Returns:
            Dict with success flag, query used, count, and structured job results.
        """
        try:
            # Run the async Tavily search synchronously for MCP compatibility
            loop = asyncio.new_event_loop()
            try:
                result = loop.run_until_complete(
                    search_tavily(
                        role_query=role_query,
                        location=location,
                        max_results=max_results,
                        include_junior_roles=include_junior_roles,
                        include_internships=include_internships,
                    )
                )
            finally:
                loop.close()
            return result
        except Exception as e:
            logger.exception("search_ai_jobs failed")
            return {
                "success": False,
                "error": f"Search failed: {str(e)}",
                "results": [],
            }
