"""Normalization utilities for company names, role titles, IDs, and field extraction."""

from __future__ import annotations

import re
import hashlib
from urllib.parse import urlparse


# ---------------------------------------------------------------------------
# Company name normalization
# ---------------------------------------------------------------------------
_COMPANY_SUFFIXES = re.compile(
    r"\s*\b(pvt\.?\s*ltd\.?|private\s+limited|inc\.?|llc\.?|corp\.?|corporation"
    r"|ltd\.?|limited|co\.?|technologies|technology|tech|solutions|services"
    r"|consulting|consultancy|group|labs|lab)\b",
    re.IGNORECASE,
)


def normalize_company_name(name: str) -> str:
    """Normalize a company name: strip suffixes, lowercase, collapse whitespace."""
    if not name:
        return "unknown"
    name = _COMPANY_SUFFIXES.sub("", name)
    name = re.sub(r"[^\w\s]", "", name)
    name = re.sub(r"\s+", " ", name).strip().lower()
    return name or "unknown"


# ---------------------------------------------------------------------------
# Role title normalization
# ---------------------------------------------------------------------------
def normalize_role_title(title: str) -> str:
    """Lowercase, collapse whitespace."""
    if not title:
        return "unknown"
    return re.sub(r"\s+", " ", title).strip().lower()


# ---------------------------------------------------------------------------
# Slug / deterministic ID
# ---------------------------------------------------------------------------
def slugify_id(value: str) -> str:
    """Create a short deterministic slug from arbitrary text."""
    value = value.lower().strip()
    value = re.sub(r"[^\w\s-]", "", value)
    value = re.sub(r"[\s-]+", "-", value)
    # Keep it short but unique-ish via a hash suffix
    digest = hashlib.sha256(value.encode()).hexdigest()[:8]
    slug = value[:60].strip("-")
    return f"{slug}-{digest}" if slug else digest


def make_job_id(company: str, role_title: str, location: str) -> str:
    """Generate a deterministic job ID from company + role + location."""
    key = f"{normalize_company_name(company)}|{normalize_role_title(role_title)}|{location.lower().strip()}"
    return slugify_id(key)


# ---------------------------------------------------------------------------
# Role type inference
# ---------------------------------------------------------------------------
_INTERNSHIP_PATTERNS = re.compile(
    r"\b(intern|internship|trainee|apprentice|co-?op)\b", re.IGNORECASE
)
_JUNIOR_PATTERNS = re.compile(
    r"\b(junior|jr\.?|associate|entry[- ]level|early[- ]career|fresher|graduate)\b",
    re.IGNORECASE,
)


def infer_role_type(title: str, content: str = "") -> str:
    """Infer internship / junior / full_time / unknown from title and content."""
    combined = f"{title} {content}"
    if _INTERNSHIP_PATTERNS.search(combined):
        return "internship"
    if _JUNIOR_PATTERNS.search(combined):
        return "junior"
    if title.strip():
        return "full_time"
    return "unknown"


# ---------------------------------------------------------------------------
# Work mode inference
# ---------------------------------------------------------------------------
_REMOTE_PATTERNS = re.compile(r"\b(remote|work from home|wfh)\b", re.IGNORECASE)
_HYBRID_PATTERNS = re.compile(r"\b(hybrid)\b", re.IGNORECASE)
_OFFICE_PATTERNS = re.compile(r"\b(in[- ]office|on[- ]?site|office[- ]based)\b", re.IGNORECASE)


def infer_work_mode(content: str) -> str:
    """Infer in_office / hybrid / remote / unknown from text."""
    if _REMOTE_PATTERNS.search(content):
        return "remote"
    if _HYBRID_PATTERNS.search(content):
        return "hybrid"
    if _OFFICE_PATTERNS.search(content):
        return "in_office"
    return "unknown"


# ---------------------------------------------------------------------------
# Source platform inference
# ---------------------------------------------------------------------------
_PLATFORM_MAP = {
    "linkedin.com": "LinkedIn",
    "wellfound.com": "Wellfound",
    "angel.co": "Wellfound",
    "workatastartup.com": "Y Combinator",
    "instahyre.com": "Instahyre",
    "cutshort.io": "Cutshort",
    "naukri.com": "Naukri",
    "internshala.com": "Internshala",
    "indeed.com": "Indeed",
    "glassdoor.com": "Glassdoor",
    "lever.co": "Careers Page",
    "greenhouse.io": "Careers Page",
    "ashbyhq.com": "Careers Page",
    "workable.com": "Careers Page",
    "jobs.lever.co": "Careers Page",
    "boards.greenhouse.io": "Careers Page",
}


def infer_source_platform(url: str) -> str:
    """Identify the source platform from a URL domain."""
    if not url:
        return "unknown"
    try:
        domain = urlparse(url).netloc.lower().replace("www.", "")
        for pattern, platform in _PLATFORM_MAP.items():
            if pattern in domain:
                return platform
        # Check if it looks like a careers page
        path = urlparse(url).path.lower()
        if any(kw in path for kw in ("/careers", "/jobs", "/openings", "/positions")):
            return "Careers Page"
    except Exception:
        pass
    return "unknown"


# ---------------------------------------------------------------------------
# Skill extraction
# ---------------------------------------------------------------------------
_SKILL_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("Python", re.compile(r"\bPython\b", re.IGNORECASE)),
    ("Machine Learning", re.compile(r"\b(machine\s+learning|ML)\b", re.IGNORECASE)),
    ("Deep Learning", re.compile(r"\b(deep\s+learning|DL)\b", re.IGNORECASE)),
    ("NLP", re.compile(r"\b(NLP|natural\s+language\s+processing)\b", re.IGNORECASE)),
    ("LLM", re.compile(r"\b(LLM|large\s+language\s+model)s?\b", re.IGNORECASE)),
    ("RAG", re.compile(r"\bRAG\b")),
    ("Agents", re.compile(r"\b(AI\s+agents?|agentic)\b", re.IGNORECASE)),
    ("Prompt Engineering", re.compile(r"\bprompt\s+engineering\b", re.IGNORECASE)),
    ("LangChain", re.compile(r"\bLangChain\b", re.IGNORECASE)),
    ("LlamaIndex", re.compile(r"\bLlamaIndex\b", re.IGNORECASE)),
    ("Embeddings", re.compile(r"\bembeddings?\b", re.IGNORECASE)),
    ("Vector Database", re.compile(r"\b(vector\s+(database|db|store)|pinecone|weaviate|qdrant|chroma)\b", re.IGNORECASE)),
    ("Fine-tuning", re.compile(r"\b(fine[- ]?tun(e|ing))\b", re.IGNORECASE)),
    ("PyTorch", re.compile(r"\bPyTorch\b", re.IGNORECASE)),
    ("TensorFlow", re.compile(r"\bTensorFlow\b", re.IGNORECASE)),
    ("FastAPI", re.compile(r"\bFastAPI\b", re.IGNORECASE)),
    ("MLOps", re.compile(r"\bMLOps\b", re.IGNORECASE)),
    ("Docker", re.compile(r"\bDocker\b", re.IGNORECASE)),
    ("Kubernetes", re.compile(r"\b(Kubernetes|k8s)\b", re.IGNORECASE)),
    ("SQL", re.compile(r"\bSQL\b", re.IGNORECASE)),
    ("Computer Vision", re.compile(r"\b(computer\s+vision|CV|image\s+recognition)\b", re.IGNORECASE)),
    ("Generative AI", re.compile(r"\b(generative\s+AI|GenAI|gen\s+AI)\b", re.IGNORECASE)),
]


def extract_skills(text: str) -> list[str]:
    """Extract recognized skills from text using pattern matching."""
    if not text:
        return []
    found: list[str] = []
    for skill_name, pattern in _SKILL_PATTERNS:
        if pattern.search(text):
            if skill_name not in found:
                found.append(skill_name)
    return found
