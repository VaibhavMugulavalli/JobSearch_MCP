"""Tests for the SQLite store (uses a temporary database)."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest

from bengaluru_ai_job_radar.storage.sqlite_store import JobRadarStore


@pytest.fixture
def store(tmp_path):
    """Create a fresh JobRadarStore with a temporary SQLite file."""
    db_path = str(tmp_path / "test.db")
    return JobRadarStore(db_path)


@pytest.fixture
def sample_payload():
    return {
        "company": "Sarvam AI",
        "company_website": "https://sarvam.ai",
        "role_title": "AI Intern",
        "role_type": "internship",
        "location": "Bengaluru",
        "work_mode": "in_office",
        "skills": ["Python", "LLM", "RAG"],
        "fit_score": 85,
        "priority": "high",
        "status": "not_applied",
        "compensation": "₹25,000/month",
        "description_summary": "Work on LLM-based products.",
        "source_platform": "LinkedIn",
        "source_url": "https://linkedin.com/jobs/view/123",
    }


# ---------------------------------------------------------------------------
# create_job
# ---------------------------------------------------------------------------
def test_create_job(store, sample_payload):
    result = store.create_job(sample_payload)
    assert "job" in result
    assert result["job"]["role_title"] == "AI Intern"
    assert result["job"]["fit_score"] == 85
    assert len(result["sources"]) == 1


def test_create_job_upsert(store, sample_payload):
    """Creating the same job twice should upsert, not duplicate."""
    r1 = store.create_job(sample_payload)
    job_id = r1["job"]["id"]

    # Update fit_score via upsert
    sample_payload["fit_score"] = 90
    r2 = store.create_job(sample_payload)
    assert r2["job"]["id"] == job_id
    assert r2["job"]["fit_score"] == 90
    # Source should not be duplicated
    assert len(r2["sources"]) == 1


# ---------------------------------------------------------------------------
# list_jobs
# ---------------------------------------------------------------------------
def test_list_jobs(store, sample_payload):
    store.create_job(sample_payload)
    jobs = store.list_jobs()
    assert len(jobs) == 1
    assert jobs[0]["role_title"] == "AI Intern"


def test_list_jobs_filter_status(store, sample_payload):
    store.create_job(sample_payload)
    jobs = store.list_jobs({"status": "applied"})
    assert len(jobs) == 0  # default status is not_applied


# ---------------------------------------------------------------------------
# read_job
# ---------------------------------------------------------------------------
def test_read_job(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    result = store.read_job(job_id)
    assert result["job"]["id"] == job_id
    assert result["company"]["name"] == "sarvam ai"


def test_read_job_not_found(store):
    result = store.read_job("nonexistent")
    assert "error" in result


# ---------------------------------------------------------------------------
# update_job
# ---------------------------------------------------------------------------
def test_update_job(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    result = store.update_job(job_id, {"fit_score": 95, "priority": "urgent"})
    assert result["job"]["fit_score"] == 95
    assert result["job"]["priority"] == "urgent"


def test_update_job_invalid_field(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    result = store.update_job(job_id, {"id": "hacked", "company_id": "bad"})
    assert "error" in result


# ---------------------------------------------------------------------------
# update_status
# ---------------------------------------------------------------------------
def test_update_status(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    result = store.update_status(job_id, "applied", "Applied through careers page")
    assert result["job"]["status"] == "applied"
    assert len(result["application_events"]) >= 1


def test_update_status_invalid(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    result = store.update_status(job_id, "invalid_status")
    assert "error" in result


# ---------------------------------------------------------------------------
# add_note / list_notes
# ---------------------------------------------------------------------------
def test_add_and_list_notes(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    store.add_note(job_id, "Great company culture.")
    store.add_note(job_id, "Follow up next week.")
    notes = store.list_notes(job_id)
    assert len(notes) == 2


# ---------------------------------------------------------------------------
# add_source
# ---------------------------------------------------------------------------
def test_add_source(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    result = store.add_source(job_id, "Wellfound", "https://wellfound.com/l/ai-intern")
    assert result["success"]

    # Re-read to verify
    job_data = store.read_job(job_id)
    assert len(job_data["sources"]) == 2  # original + new


# ---------------------------------------------------------------------------
# archive_job
# ---------------------------------------------------------------------------
def test_archive_job(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    result = store.archive_job(job_id, "Role closed")
    assert result["job"]["archived"] == 1
    assert result["job"]["status"] == "closed"


# ---------------------------------------------------------------------------
# delete_job
# ---------------------------------------------------------------------------
def test_delete_job(store, sample_payload):
    created = store.create_job(sample_payload)
    job_id = created["job"]["id"]
    result = store.delete_job(job_id)
    assert result["success"]
    assert result["deleted_job_id"] == job_id
    # Verify it's gone
    read_result = store.read_job(job_id)
    assert "error" in read_result


# ---------------------------------------------------------------------------
# get_dashboard_data
# ---------------------------------------------------------------------------
def test_get_dashboard_data(store, sample_payload):
    store.create_job(sample_payload)
    data = store.get_dashboard_data()
    assert data["summary"]["total_jobs"] == 1
    assert data["summary"]["not_applied"] == 1
    assert len(data["jobs"]) == 1


def test_dashboard_data_empty(store):
    data = store.get_dashboard_data()
    assert data["summary"]["total_jobs"] == 0
    assert data["jobs"] == []
