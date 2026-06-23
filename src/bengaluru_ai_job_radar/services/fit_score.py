"""Deterministic fit-score calculator for AI job leads."""

from __future__ import annotations

import re


def compute_fit_score(job: dict) -> tuple[int, str]:
    """Compute a 0-100 fit score and short explanation.

    Scoring rubric (max 100):
        +20  location contains Bengaluru / Bangalore
        +20  title contains AI / ML / GenAI / LLM / NLP / Data Scientist keywords
        +15  title indicates internship / intern / trainee / junior / associate / early career
        +15  description/skills mention Python
        +15  description/skills mention LLM / RAG / agents / embeddings / prompt eng / LangChain etc.
        +10  source is a reputable job platform (LinkedIn, Wellfound, Careers Page, etc.)
        +5   compensation / stipend info is present
    """
    score = 0
    reasons: list[str] = []

    # Gather text fields
    title = (job.get("role_title") or job.get("title") or "").lower()
    location = (job.get("location") or "").lower()
    summary = (job.get("description_summary") or job.get("summary") or job.get("content") or "").lower()
    skills_raw = job.get("skills", [])
    skills_text = " ".join(skills_raw).lower() if isinstance(skills_raw, list) else str(skills_raw).lower()
    combined = f"{title} {summary} {skills_text}"
    source = (job.get("source_platform") or "").lower()
    source_url = (job.get("source_url") or "").lower()
    compensation = (job.get("compensation") or "").lower()

    # 1. Location (+20)
    if re.search(r"\b(bengaluru|bangalore|bangalore\s+urban)\b", location, re.IGNORECASE):
        score += 20
        reasons.append("Bengaluru location")

    # 2. AI/ML title keywords (+20)
    ai_title_re = re.compile(
        r"\b(artificial\s+intelligence|AI|machine\s+learning|ML|"
        r"GenAI|generative\s+AI|LLM|NLP|data\s+scien(ce|tist)|"
        r"deep\s+learning)\b",
        re.IGNORECASE,
    )
    if ai_title_re.search(title):
        score += 20
        reasons.append("AI/ML title")

    # 3. Internship / junior level (+15)
    level_re = re.compile(
        r"\b(intern|internship|trainee|junior|jr\.?|associate|early[- ]career|fresher|apprentice)\b",
        re.IGNORECASE,
    )
    if level_re.search(title):
        score += 15
        reasons.append("internship/junior-level role")

    # 4. Python mentioned (+15)
    if re.search(r"\bpython\b", combined, re.IGNORECASE):
        score += 15
        reasons.append("Python skill")

    # 5. LLM / RAG / agents / advanced AI skills (+15)
    advanced_re = re.compile(
        r"\b(LLM|RAG|agents?|agentic|embeddings?|prompt\s+engineering|"
        r"langchain|llamaindex|vector\s+(database|db)|fine[- ]?tun|"
        r"model\s+training)\b",
        re.IGNORECASE,
    )
    if advanced_re.search(combined):
        score += 15
        reasons.append("advanced AI skills (LLM/RAG/agents)")

    # 6. Reputable source (+10)
    reputable = ("linkedin", "wellfound", "careers page", "instahyre", "cutshort", "naukri", "internshala")
    if any(r in source for r in reputable) or any(
        r in source_url for r in ("linkedin.com", "wellfound.com", "instahyre.com", "cutshort.io", "naukri.com", "internshala.com")
    ):
        score += 10
        reasons.append("reputable job source")

    # 7. Compensation present (+5)
    if compensation and compensation not in ("unknown", "not disclosed", "n/a", ""):
        score += 5
        reasons.append("compensation info available")

    # Cap
    score = min(score, 100)

    if reasons:
        why = "Strong match: " + ", ".join(reasons) + "."
    else:
        why = "Low relevance — does not match key criteria for Bengaluru AI early-career roles."

    return score, why
