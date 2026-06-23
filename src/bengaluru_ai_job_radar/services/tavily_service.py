"""Tavily internet search service for AI job discovery."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from bengaluru_ai_job_radar.config import get_tavily_api_key
from bengaluru_ai_job_radar.services.normalization import (
    extract_skills,
    infer_role_type,
    infer_source_platform,
    infer_work_mode,
)
from bengaluru_ai_job_radar.services.fit_score import compute_fit_score

logger = logging.getLogger(__name__)


def _build_query(
    role_query: str,
    location: str,
    include_junior_roles: bool,
    include_internships: bool,
) -> str:
    """Build an effective Tavily search query string."""
    base_roles: list[str] = []
    if include_internships:
        base_roles.extend([
            "AI Intern",
            "Machine Learning Intern",
            "GenAI Intern",
            "LLM Engineer Intern",
            "AI Engineer Intern",
        ])
    if include_junior_roles:
        base_roles.extend([
            "Junior AI Engineer",
            "Junior ML Engineer",
            "Entry Level AI Engineer",
        ])

    # Include user query if it adds specificity
    if role_query and role_query.lower() not in ("ai intern", "ai interns"):
        base_roles.append(role_query)

    roles_part = " OR ".join(f'"{r}"' for r in base_roles) if base_roles else role_query
    return f"({roles_part}) {location} hiring apply 2025 2026"


def _extract_company_from_result(result: dict) -> str:
    """Best-effort company name extraction from a Tavily result."""
    title = result.get("title", "")
    url = result.get("url", "")
    content = result.get("content", "")

    # Common patterns in job listing titles:
    # "Software Engineer - Company Name"
    # "Company Name is hiring..."
    # "Company Name | Role"
    for sep in (" - ", " | ", " at ", " — "):
        if sep in title:
            parts = title.split(sep)
            # The company is usually the second part after " - " or first before " | "
            if sep in (" - ", " — "):
                candidate = parts[-1].strip()
            else:
                candidate = parts[0].strip()
            # Filter out obvious non-company parts
            if len(candidate) > 2 and len(candidate) < 60:
                return candidate

    # Try " is hiring" pattern
    if " is hiring" in title.lower():
        return title.lower().split(" is hiring")[0].strip().title()

    # Try to extract from domain
    if url:
        from urllib.parse import urlparse
        domain = urlparse(url).netloc.replace("www.", "")
        # Skip job boards
        job_boards = {"linkedin.com", "indeed.com", "glassdoor.com", "naukri.com",
                      "instahyre.com", "cutshort.io", "internshala.com", "wellfound.com"}
        if domain not in job_boards:
            name = domain.split(".")[0]
            if len(name) > 2:
                return name.title()

    return "unknown"


def _extract_role_from_result(result: dict) -> str:
    """Best-effort role title extraction from a Tavily result."""
    title = result.get("title", "")
    content = result.get("content", "")

    # Try separators
    for sep in (" - ", " | ", " — "):
        if sep in title:
            parts = title.split(sep)
            candidate = parts[0].strip()
            if len(candidate) > 3:
                return candidate

    # Fallback: use full title
    return title[:100] if title else "AI Role"


def _deduplicate_results(results: list[dict]) -> list[dict]:
    """Remove obvious duplicates by source_url."""
    seen_urls: set[str] = set()
    deduped: list[dict] = []
    for r in results:
        url = r.get("source_url", "")
        if url and url in seen_urls:
            continue
        if url:
            seen_urls.add(url)
        deduped.append(r)
    return deduped


async def search_tavily(
    role_query: str,
    location: str = "Bengaluru",
    max_results: int = 10,
    include_junior_roles: bool = True,
    include_internships: bool = True,
) -> dict:
    """Search Tavily for AI job postings and return structured results."""
    api_key = get_tavily_api_key()
    if not api_key:
        return {
            "success": False,
            "error": "TAVILY_API_KEY is missing. Add it to .env.",
            "results": [],
        }

    query = _build_query(role_query, location, include_junior_roles, include_internships)
    max_results = min(max(max_results, 1), 20)

    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=api_key)
        response = client.search(
            query=query,
            max_results=max_results,
            search_depth="advanced",
            include_answer=True,
            include_raw_content=False,
        )
    except ImportError:
        # Fallback: use httpx directly
        import httpx

        async with httpx.AsyncClient(timeout=20.0) as http_client:
            resp = await http_client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": api_key,
                    "query": query,
                    "max_results": max_results,
                    "search_depth": "advanced",
                    "include_answer": True,
                    "include_raw_content": False,
                },
            )
            resp.raise_for_status()
            response = resp.json()
    except Exception as e:
        logger.error("Tavily search failed: %s", str(e))
        return {
            "success": False,
            "error": f"Tavily search failed: {str(e)}",
            "results": [],
        }

    # Parse results
    raw_results = response.get("results", [])
    if not raw_results:
        return {
            "success": True,
            "query": query,
            "location": location,
            "count": 0,
            "results": [],
            "message": "No results found for the query.",
        }

    now = datetime.now(timezone.utc).isoformat()
    structured: list[dict] = []

    for item in raw_results:
        title = item.get("title", "")
        content = item.get("content", "")
        url = item.get("url", "")
        combined_text = f"{title} {content}"

        company = _extract_company_from_result(item)
        role_title = _extract_role_from_result(item)
        skills = extract_skills(combined_text)
        role_type = infer_role_type(title, content)
        work_mode = infer_work_mode(combined_text)
        source_platform = infer_source_platform(url)

        job_dict = {
            "company": company,
            "role_title": role_title,
            "location": location,
            "role_type": role_type,
            "work_mode": work_mode,
            "skills": skills,
            "compensation": "unknown",
            "source_platform": source_platform,
            "source_url": url,
            "summary": content[:500] if content else title,
            "fit_score": 0,
            "why_fit": "",
            "found_at": now,
        }

        # Compute fit score
        score, why = compute_fit_score(job_dict)
        job_dict["fit_score"] = score
        job_dict["why_fit"] = why

        structured.append(job_dict)

    # Deduplicate
    structured = _deduplicate_results(structured)

    return {
        "success": True,
        "query": query,
        "location": location,
        "count": len(structured),
        "results": structured,
        "message": f"Found {len(structured)} AI job leads in {location}.",
    }
