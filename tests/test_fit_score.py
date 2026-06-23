"""Tests for the fit-score calculator."""

import sys
from pathlib import Path

# Ensure src is on the path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bengaluru_ai_job_radar.services.fit_score import compute_fit_score


def test_bengaluru_ai_intern_scores_high():
    """A Bengaluru-based AI Intern role with Python & LLM should score high."""
    job = {
        "role_title": "AI Intern",
        "location": "Bengaluru",
        "description_summary": "Work on LLM-based agents using Python and RAG pipelines.",
        "skills": ["Python", "LLM", "RAG"],
        "source_platform": "LinkedIn",
        "compensation": "₹25,000/month",
    }
    score, why = compute_fit_score(job)
    assert score >= 80, f"Expected >=80, got {score}: {why}"
    assert "Bengaluru" in why


def test_unrelated_role_scores_low():
    """A non-AI, non-Bengaluru role should score very low."""
    job = {
        "role_title": "Marketing Manager",
        "location": "New York",
        "description_summary": "Lead brand campaigns and partnerships.",
        "skills": ["Marketing", "Excel"],
        "source_platform": "unknown",
        "compensation": "unknown",
    }
    score, why = compute_fit_score(job)
    assert score <= 20, f"Expected <=20, got {score}: {why}"


def test_llm_rag_keywords_boost():
    """LLM/RAG keywords in description should add to the score."""
    base = {
        "role_title": "Software Engineer",
        "location": "Bengaluru",
        "description_summary": "Build APIs.",
        "skills": [],
        "source_platform": "unknown",
        "compensation": "unknown",
    }
    score_base, _ = compute_fit_score(base)

    boosted = {**base, "description_summary": "Build LLM pipelines with RAG and vector database."}
    score_boosted, _ = compute_fit_score(boosted)
    assert score_boosted > score_base


def test_score_capped_at_100():
    """Score should never exceed 100 no matter how many criteria match."""
    job = {
        "role_title": "AI Intern — Junior ML Engineer Trainee",
        "location": "Bengaluru, Bangalore Urban",
        "description_summary": "LLM RAG agents embeddings prompt engineering Python LangChain",
        "skills": ["Python", "LLM", "RAG", "Agents", "LangChain"],
        "source_platform": "LinkedIn",
        "compensation": "₹30,000/month",
    }
    score, _ = compute_fit_score(job)
    assert score <= 100, f"Score exceeded 100: {score}"


def test_internship_level_adds_points():
    """Intern/junior in title should contribute points."""
    job_intern = {
        "role_title": "GenAI Intern",
        "location": "Bengaluru",
        "skills": [],
        "source_platform": "unknown",
        "compensation": "unknown",
    }
    job_senior = {
        "role_title": "GenAI Staff Engineer",
        "location": "Bengaluru",
        "skills": [],
        "source_platform": "unknown",
        "compensation": "unknown",
    }
    score_intern, _ = compute_fit_score(job_intern)
    score_senior, _ = compute_fit_score(job_senior)
    assert score_intern > score_senior, "Intern title should score higher than senior for early-career tracker"
