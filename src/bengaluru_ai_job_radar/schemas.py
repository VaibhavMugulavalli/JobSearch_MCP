"""Pydantic schemas for request/response validation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------------------
# Allowed values
# ---------------------------------------------------------------------------
ALLOWED_STATUSES = (
    "not_applied",
    "saved",
    "applied",
    "followed_up",
    "interviewing",
    "offer",
    "rejected",
    "closed",
)

ALLOWED_PRIORITIES = ("low", "medium", "high", "urgent")

ALLOWED_CHANNELS = ("linkedin", "email", "other")

ALLOWED_ROLE_TYPES = ("internship", "junior", "full_time", "unknown")

ALLOWED_WORK_MODES = ("in_office", "hybrid", "remote", "unknown")

UPDATABLE_JOB_FIELDS = {
    "role_title",
    "role_type",
    "location",
    "work_mode",
    "fit_score",
    "priority",
    "status",
    "compensation",
    "description_summary",
    "skills",
    "archived",
}


# ---------------------------------------------------------------------------
# Input schemas
# ---------------------------------------------------------------------------
class SearchAIJobsInput(BaseModel):
    """Validated input for search_ai_jobs."""

    role_query: str = Field(..., min_length=1, description="Search query for AI roles.")
    location: str = Field(default="Bengaluru", description="Target city.")
    max_results: int = Field(default=10, ge=1, le=20, description="Max Tavily results.")
    include_junior_roles: bool = Field(default=True)
    include_internships: bool = Field(default=True)


class JobCreatePayload(BaseModel):
    """Payload for create_job operation."""

    company: str = Field(..., min_length=1)
    company_website: str | None = None
    role_title: str = Field(..., min_length=1)
    role_type: str = Field(default="unknown")
    location: str = Field(default="Bengaluru")
    work_mode: str = Field(default="unknown")
    skills: list[str] = Field(default_factory=list)
    fit_score: int = Field(default=0, ge=0, le=100)
    priority: str = Field(default="medium")
    status: str = Field(default="not_applied")
    compensation: str = Field(default="unknown")
    description_summary: str = Field(default="")
    source_platform: str = Field(default="unknown")
    source_url: str = Field(default="")

    @field_validator("role_type")
    @classmethod
    def validate_role_type(cls, v: str) -> str:
        if v not in ALLOWED_ROLE_TYPES:
            return "unknown"
        return v

    @field_validator("work_mode")
    @classmethod
    def validate_work_mode(cls, v: str) -> str:
        if v not in ALLOWED_WORK_MODES:
            return "unknown"
        return v

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str) -> str:
        if v not in ALLOWED_PRIORITIES:
            return "medium"
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        if v not in ALLOWED_STATUSES:
            return "not_applied"
        return v


class JobUpdatePayload(BaseModel):
    """Payload for update_job operation."""

    job_id: str = Field(..., min_length=1)
    updates: dict = Field(default_factory=dict)

    @field_validator("updates")
    @classmethod
    def validate_updates(cls, v: dict) -> dict:
        invalid = set(v.keys()) - UPDATABLE_JOB_FIELDS
        if invalid:
            raise ValueError(f"Cannot update fields: {invalid}")
        if "fit_score" in v:
            score = int(v["fit_score"])
            v["fit_score"] = max(0, min(100, score))
        if "status" in v and v["status"] not in ALLOWED_STATUSES:
            raise ValueError(f"Invalid status: {v['status']}")
        if "priority" in v and v["priority"] not in ALLOWED_PRIORITIES:
            raise ValueError(f"Invalid priority: {v['priority']}")
        return v


class StatusUpdatePayload(BaseModel):
    """Payload for update_status operation."""

    job_id: str = Field(..., min_length=1)
    new_status: str
    event_note: str | None = None

    @field_validator("new_status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        if v not in ALLOWED_STATUSES:
            raise ValueError(f"Invalid status '{v}'. Allowed: {ALLOWED_STATUSES}")
        return v


class NotePayload(BaseModel):
    """Payload for add_note operation."""

    job_id: str = Field(..., min_length=1)
    note: str = Field(..., min_length=1)


class OutreachDraftPayload(BaseModel):
    """Payload for create_outreach_draft operation."""

    job_id: str = Field(..., min_length=1)
    channel: str = Field(default="linkedin")
    draft_text: str = Field(..., min_length=1)

    @field_validator("channel")
    @classmethod
    def validate_channel(cls, v: str) -> str:
        if v not in ALLOWED_CHANNELS:
            raise ValueError(f"Invalid channel '{v}'. Allowed: {ALLOWED_CHANNELS}")
        return v
