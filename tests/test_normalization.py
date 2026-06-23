"""Tests for normalization utilities."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bengaluru_ai_job_radar.services.normalization import (
    normalize_company_name,
    normalize_role_title,
    slugify_id,
    make_job_id,
    infer_role_type,
    infer_work_mode,
    infer_source_platform,
    extract_skills,
)


# ---------------------------------------------------------------------------
# Company name normalization
# ---------------------------------------------------------------------------
def test_normalize_company_strips_suffixes():
    assert normalize_company_name("Sarvam AI Pvt. Ltd.") == "sarvam ai"
    assert normalize_company_name("Google LLC") == "google"
    assert normalize_company_name("Acme Technologies Inc.") == "acme"


def test_normalize_company_handles_empty():
    assert normalize_company_name("") == "unknown"
    assert normalize_company_name("   ") == "unknown"


# ---------------------------------------------------------------------------
# Role title normalization
# ---------------------------------------------------------------------------
def test_normalize_role_title():
    assert normalize_role_title("  AI  Intern  ") == "ai intern"
    assert normalize_role_title("") == "unknown"


# ---------------------------------------------------------------------------
# Slug ID
# ---------------------------------------------------------------------------
def test_slugify_id_deterministic():
    a = slugify_id("hello world")
    b = slugify_id("hello world")
    assert a == b
    assert len(a) > 8


def test_make_job_id_deterministic():
    id1 = make_job_id("Sarvam AI", "AI Intern", "Bengaluru")
    id2 = make_job_id("Sarvam AI", "AI Intern", "Bengaluru")
    assert id1 == id2


def test_make_job_id_different_inputs():
    id1 = make_job_id("Sarvam AI", "AI Intern", "Bengaluru")
    id2 = make_job_id("Google", "ML Engineer", "Bengaluru")
    assert id1 != id2


# ---------------------------------------------------------------------------
# Role type inference
# ---------------------------------------------------------------------------
def test_infer_role_type_internship():
    assert infer_role_type("AI Intern", "") == "internship"
    assert infer_role_type("ML Internship", "") == "internship"
    assert infer_role_type("Graduate Trainee", "") == "internship"


def test_infer_role_type_junior():
    assert infer_role_type("Junior AI Engineer", "") == "junior"
    assert infer_role_type("Associate ML Engineer", "") == "junior"


def test_infer_role_type_full_time():
    assert infer_role_type("Senior AI Engineer", "") == "full_time"


def test_infer_role_type_unknown():
    assert infer_role_type("", "") == "unknown"


# ---------------------------------------------------------------------------
# Work mode inference
# ---------------------------------------------------------------------------
def test_infer_work_mode():
    assert infer_work_mode("This is a remote position") == "remote"
    assert infer_work_mode("Hybrid role in Bengaluru") == "hybrid"
    assert infer_work_mode("In-office at our HQ") == "in_office"
    assert infer_work_mode("Great opportunity") == "unknown"


# ---------------------------------------------------------------------------
# Source platform inference
# ---------------------------------------------------------------------------
def test_infer_source_platform():
    assert infer_source_platform("https://www.linkedin.com/jobs/view/123") == "LinkedIn"
    assert infer_source_platform("https://wellfound.com/company/acme") == "Wellfound"
    assert infer_source_platform("https://naukri.com/job/123") == "Naukri"
    assert infer_source_platform("https://example.com/careers/ai-intern") == "Careers Page"
    assert infer_source_platform("https://random-blog.com/post") == "unknown"
    assert infer_source_platform("") == "unknown"


# ---------------------------------------------------------------------------
# Skill extraction
# ---------------------------------------------------------------------------
def test_extract_skills_basic():
    text = "We need Python, Machine Learning, and LLM experience."
    skills = extract_skills(text)
    assert "Python" in skills
    assert "Machine Learning" in skills
    assert "LLM" in skills


def test_extract_skills_advanced():
    text = "RAG pipelines, LangChain, embeddings, fine-tuning models, Docker and Kubernetes."
    skills = extract_skills(text)
    assert "RAG" in skills
    assert "LangChain" in skills
    assert "Embeddings" in skills
    assert "Fine-tuning" in skills
    assert "Docker" in skills
    assert "Kubernetes" in skills


def test_extract_skills_empty():
    assert extract_skills("") == []
    assert extract_skills("No relevant skills mentioned here.") == []
