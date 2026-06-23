"""SQLite-backed storage for the Bengaluru AI Job Radar.

Uses parameterized SQL exclusively. Returns dicts, not tuples. Stores timestamps
in ISO 8601 UTC and skills as JSON text.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from bengaluru_ai_job_radar.services.normalization import (
    make_job_id,
    normalize_company_name,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS companies (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    website TEXT,
    industry TEXT,
    location TEXT,
    company_size TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    role_title TEXT NOT NULL,
    role_type TEXT NOT NULL,
    location TEXT NOT NULL,
    work_mode TEXT,
    fit_score INTEGER DEFAULT 0,
    priority TEXT DEFAULT 'medium',
    status TEXT DEFAULT 'not_applied',
    compensation TEXT,
    description_summary TEXT,
    skills TEXT,
    archived INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(company_id) REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS job_sources (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    source_platform TEXT,
    source_url TEXT NOT NULL,
    found_at TEXT NOT NULL,
    FOREIGN KEY(job_id) REFERENCES jobs(id)
);

CREATE TABLE IF NOT EXISTS job_notes (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    note TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(job_id) REFERENCES jobs(id)
);

CREATE TABLE IF NOT EXISTS application_events (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL,
    event_note TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(job_id) REFERENCES jobs(id)
);

CREATE TABLE IF NOT EXISTS outreach_drafts (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    channel TEXT NOT NULL,
    draft_text TEXT NOT NULL,
    status TEXT DEFAULT 'drafted',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(job_id) REFERENCES jobs(id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_fit_score ON jobs(fit_score);
CREATE INDEX IF NOT EXISTS idx_jobs_company_id ON jobs(company_id);
CREATE INDEX IF NOT EXISTS idx_job_sources_job_id ON job_sources(job_id);
CREATE INDEX IF NOT EXISTS idx_job_notes_job_id ON job_notes(job_id);
"""

# Allowed fields for updates (safety filter)
_UPDATABLE_FIELDS = {
    "role_title", "role_type", "location", "work_mode",
    "fit_score", "priority", "status", "compensation",
    "description_summary", "skills", "archived",
}

_ALLOWED_STATUSES = {
    "not_applied", "saved", "applied", "followed_up",
    "interviewing", "offer", "rejected", "closed",
}

_ALLOWED_PRIORITIES = {"low", "medium", "high", "urgent"}

_ALLOWED_CHANNELS = {"linkedin", "email", "other"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uuid() -> str:
    return uuid.uuid4().hex[:12]


class JobRadarStore:
    """Full CRUD store backed by a single SQLite file."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    # ------------------------------------------------------------------
    # Connection helpers
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def init_db(self) -> None:
        """Create tables and indexes if they don't exist."""
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)

    # ------------------------------------------------------------------
    # Company helpers
    # ------------------------------------------------------------------
    def _get_or_create_company(
        self, conn: sqlite3.Connection, name: str, website: str | None = None, location: str | None = None
    ) -> str:
        """Return company ID, creating the company record if needed."""
        norm_name = normalize_company_name(name)
        row = conn.execute(
            "SELECT id FROM companies WHERE name = ?", (norm_name,)
        ).fetchone()
        if row:
            return row["id"]
        company_id = _uuid()
        now = _now()
        conn.execute(
            "INSERT INTO companies (id, name, website, location, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (company_id, norm_name, website, location, now, now),
        )
        return company_id

    def _company_dict(self, conn: sqlite3.Connection, company_id: str) -> dict | None:
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------------
    # CRUD: create_job
    # ------------------------------------------------------------------
    def create_job(self, payload: dict) -> dict:
        """Create (or upsert) a job record. Returns the job dict."""
        company_name = payload.get("company", "unknown")
        role_title = payload.get("role_title", "unknown")
        location = payload.get("location", "Bengaluru")
        job_id = make_job_id(company_name, role_title, location)

        skills = payload.get("skills", [])
        skills_json = json.dumps(skills) if isinstance(skills, list) else str(skills)

        now = _now()

        with self._connect() as conn:
            company_id = self._get_or_create_company(
                conn,
                company_name,
                website=payload.get("company_website"),
                location=location,
            )

            existing = conn.execute("SELECT id FROM jobs WHERE id = ?", (job_id,)).fetchone()

            if existing:
                # Upsert
                conn.execute(
                    """UPDATE jobs SET
                        role_type = ?, work_mode = ?, fit_score = ?, priority = ?,
                        compensation = ?, description_summary = ?, skills = ?, updated_at = ?
                    WHERE id = ?""",
                    (
                        payload.get("role_type", "unknown"),
                        payload.get("work_mode", "unknown"),
                        payload.get("fit_score", 0),
                        payload.get("priority", "medium"),
                        payload.get("compensation", "unknown"),
                        payload.get("description_summary", ""),
                        skills_json,
                        now,
                        job_id,
                    ),
                )
            else:
                conn.execute(
                    """INSERT INTO jobs
                        (id, company_id, role_title, role_type, location, work_mode,
                         fit_score, priority, status, compensation, description_summary,
                         skills, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        job_id, company_id, role_title,
                        payload.get("role_type", "unknown"),
                        location,
                        payload.get("work_mode", "unknown"),
                        payload.get("fit_score", 0),
                        payload.get("priority", "medium"),
                        payload.get("status", "not_applied"),
                        payload.get("compensation", "unknown"),
                        payload.get("description_summary", ""),
                        skills_json,
                        now, now,
                    ),
                )

            # Add source
            source_url = payload.get("source_url", "")
            if source_url:
                exists = conn.execute(
                    "SELECT id FROM job_sources WHERE job_id = ? AND source_url = ?",
                    (job_id, source_url),
                ).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO job_sources (id, job_id, source_platform, source_url, found_at) VALUES (?, ?, ?, ?, ?)",
                        (_uuid(), job_id, payload.get("source_platform", "unknown"), source_url, now),
                    )

            return self._read_job_internal(conn, job_id)

    # ------------------------------------------------------------------
    # CRUD: read_job
    # ------------------------------------------------------------------
    def _read_job_internal(self, conn: sqlite3.Connection, job_id: str) -> dict:
        job_row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not job_row:
            return {"error": f"Job '{job_id}' not found."}

        job = dict(job_row)
        job["skills"] = json.loads(job["skills"]) if job.get("skills") else []

        company = self._company_dict(conn, job["company_id"])
        sources = [dict(r) for r in conn.execute("SELECT * FROM job_sources WHERE job_id = ?", (job_id,)).fetchall()]
        notes = [dict(r) for r in conn.execute("SELECT * FROM job_notes WHERE job_id = ?", (job_id,)).fetchall()]
        events = [dict(r) for r in conn.execute("SELECT * FROM application_events WHERE job_id = ? ORDER BY created_at DESC", (job_id,)).fetchall()]
        drafts = [dict(r) for r in conn.execute("SELECT * FROM outreach_drafts WHERE job_id = ?", (job_id,)).fetchall()]

        return {
            "job": job,
            "company": company,
            "sources": sources,
            "notes": notes,
            "application_events": events,
            "outreach_drafts": drafts,
        }

    def read_job(self, job_id: str) -> dict:
        with self._connect() as conn:
            return self._read_job_internal(conn, job_id)

    # ------------------------------------------------------------------
    # CRUD: list_jobs
    # ------------------------------------------------------------------
    def list_jobs(self, filters: dict | None = None) -> list[dict]:
        filters = filters or {}
        conditions: list[str] = []
        params: list = []

        if not filters.get("include_archived", False):
            conditions.append("j.archived = 0")

        if "status" in filters and filters["status"]:
            conditions.append("j.status = ?")
            params.append(filters["status"])

        if "min_fit_score" in filters:
            conditions.append("j.fit_score >= ?")
            params.append(int(filters["min_fit_score"]))

        where = " AND ".join(conditions) if conditions else "1=1"
        limit = min(int(filters.get("limit", 50)), 200)

        sql = f"""
            SELECT j.*, c.name as company_name, c.website as company_website,
                   (SELECT COUNT(*) FROM job_sources WHERE job_id = j.id) as source_count
            FROM jobs j
            LEFT JOIN companies c ON j.company_id = c.id
            WHERE {where}
            ORDER BY j.fit_score DESC, j.created_at DESC
            LIMIT ?
        """
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            result = []
            for row in rows:
                d = dict(row)
                d["skills"] = json.loads(d["skills"]) if d.get("skills") else []
                result.append(d)
            return result

    # ------------------------------------------------------------------
    # CRUD: update_job
    # ------------------------------------------------------------------
    def update_job(self, job_id: str, updates: dict) -> dict:
        safe_updates = {k: v for k, v in updates.items() if k in _UPDATABLE_FIELDS}
        if not safe_updates:
            return {"error": "No valid fields to update."}

        if "skills" in safe_updates and isinstance(safe_updates["skills"], list):
            safe_updates["skills"] = json.dumps(safe_updates["skills"])

        if "status" in safe_updates and safe_updates["status"] not in _ALLOWED_STATUSES:
            return {"error": f"Invalid status: {safe_updates['status']}"}

        if "priority" in safe_updates and safe_updates["priority"] not in _ALLOWED_PRIORITIES:
            return {"error": f"Invalid priority: {safe_updates['priority']}"}

        if "fit_score" in safe_updates:
            safe_updates["fit_score"] = max(0, min(100, int(safe_updates["fit_score"])))

        set_clauses = ", ".join(f"{k} = ?" for k in safe_updates)
        values = list(safe_updates.values())
        values.append(_now())
        values.append(job_id)

        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE jobs SET {set_clauses}, updated_at = ? WHERE id = ?",
                values,
            )
            if cursor.rowcount == 0:
                return {"error": f"Job '{job_id}' not found."}
            return self._read_job_internal(conn, job_id)

    # ------------------------------------------------------------------
    # CRUD: delete_job
    # ------------------------------------------------------------------
    def delete_job(self, job_id: str) -> dict:
        with self._connect() as conn:
            job = conn.execute("SELECT company_id FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job:
                return {"error": f"Job '{job_id}' not found."}

            company_id = job["company_id"]

            # Delete related records
            conn.execute("DELETE FROM outreach_drafts WHERE job_id = ?", (job_id,))
            conn.execute("DELETE FROM application_events WHERE job_id = ?", (job_id,))
            conn.execute("DELETE FROM job_notes WHERE job_id = ?", (job_id,))
            conn.execute("DELETE FROM job_sources WHERE job_id = ?", (job_id,))
            conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))

            # Clean up orphan company
            remaining = conn.execute(
                "SELECT COUNT(*) as cnt FROM jobs WHERE company_id = ?", (company_id,)
            ).fetchone()
            if remaining["cnt"] == 0:
                conn.execute("DELETE FROM companies WHERE id = ?", (company_id,))

            return {"success": True, "deleted_job_id": job_id}

    # ------------------------------------------------------------------
    # archive_job
    # ------------------------------------------------------------------
    def archive_job(self, job_id: str, reason: str | None = None) -> dict:
        now = _now()
        with self._connect() as conn:
            job = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job:
                return {"error": f"Job '{job_id}' not found."}

            old_status = job["status"]
            conn.execute(
                "UPDATE jobs SET archived = 1, status = 'closed', updated_at = ? WHERE id = ?",
                (now, job_id),
            )
            conn.execute(
                "INSERT INTO application_events (id, job_id, old_status, new_status, event_note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (_uuid(), job_id, old_status, "closed", reason or "Archived", now),
            )
            return self._read_job_internal(conn, job_id)

    # ------------------------------------------------------------------
    # update_status
    # ------------------------------------------------------------------
    def update_status(self, job_id: str, new_status: str, event_note: str | None = None) -> dict:
        if new_status not in _ALLOWED_STATUSES:
            return {"error": f"Invalid status '{new_status}'. Allowed: {sorted(_ALLOWED_STATUSES)}"}

        now = _now()
        with self._connect() as conn:
            job = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job:
                return {"error": f"Job '{job_id}' not found."}

            old_status = job["status"]
            conn.execute(
                "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, now, job_id),
            )
            conn.execute(
                "INSERT INTO application_events (id, job_id, old_status, new_status, event_note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (_uuid(), job_id, old_status, new_status, event_note, now),
            )
            return self._read_job_internal(conn, job_id)

    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------
    def add_note(self, job_id: str, note: str) -> dict:
        now = _now()
        note_id = _uuid()
        with self._connect() as conn:
            job = conn.execute("SELECT id FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job:
                return {"error": f"Job '{job_id}' not found."}

            conn.execute(
                "INSERT INTO job_notes (id, job_id, note, created_at) VALUES (?, ?, ?, ?)",
                (note_id, job_id, note, now),
            )
            return {"success": True, "note_id": note_id, "job_id": job_id, "note": note}

    def list_notes(self, job_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM job_notes WHERE job_id = ? ORDER BY created_at DESC", (job_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------
    def add_source(self, job_id: str, source_platform: str, source_url: str) -> dict:
        now = _now()
        with self._connect() as conn:
            job = conn.execute("SELECT id FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job:
                return {"error": f"Job '{job_id}' not found."}

            exists = conn.execute(
                "SELECT id FROM job_sources WHERE job_id = ? AND source_url = ?",
                (job_id, source_url),
            ).fetchone()
            if exists:
                return {"success": True, "message": "Source already exists.", "source_id": exists["id"]}

            source_id = _uuid()
            conn.execute(
                "INSERT INTO job_sources (id, job_id, source_platform, source_url, found_at) VALUES (?, ?, ?, ?, ?)",
                (source_id, job_id, source_platform, source_url, now),
            )
            return {"success": True, "source_id": source_id}

    # ------------------------------------------------------------------
    # Deduplication
    # ------------------------------------------------------------------
    def deduplicate_jobs(self) -> dict:
        """Merge duplicate jobs (same company + role + location). Keep highest fit score."""
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT id, company_id, role_title, location, fit_score, created_at
                FROM jobs WHERE archived = 0
                ORDER BY fit_score DESC, created_at ASC
            """).fetchall()

            seen: dict[str, str] = {}  # key -> keeper job_id
            merged_count = 0

            for row in rows:
                key = f"{row['company_id']}|{row['role_title'].lower().strip()}|{row['location'].lower().strip()}"
                if key not in seen:
                    seen[key] = row["id"]
                else:
                    keeper_id = seen[key]
                    dup_id = row["id"]

                    # Move sources to keeper
                    conn.execute(
                        "UPDATE job_sources SET job_id = ? WHERE job_id = ? AND source_url NOT IN (SELECT source_url FROM job_sources WHERE job_id = ?)",
                        (keeper_id, dup_id, keeper_id),
                    )

                    # Archive duplicate
                    conn.execute(
                        "UPDATE jobs SET archived = 1, status = 'closed', updated_at = ? WHERE id = ?",
                        (_now(), dup_id),
                    )
                    merged_count += 1

            return {"success": True, "merged_count": merged_count}

    # ------------------------------------------------------------------
    # Outreach drafts
    # ------------------------------------------------------------------
    def create_outreach_draft(self, job_id: str, channel: str, draft_text: str) -> dict:
        if channel not in _ALLOWED_CHANNELS:
            return {"error": f"Invalid channel '{channel}'. Allowed: {sorted(_ALLOWED_CHANNELS)}"}

        now = _now()
        draft_id = _uuid()
        with self._connect() as conn:
            job = conn.execute("SELECT id FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job:
                return {"error": f"Job '{job_id}' not found."}

            conn.execute(
                """INSERT INTO outreach_drafts
                    (id, job_id, channel, draft_text, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'drafted', ?, ?)""",
                (draft_id, job_id, channel, draft_text, now, now),
            )
            return {"success": True, "draft_id": draft_id, "channel": channel}

    def list_outreach_drafts(self, job_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM outreach_drafts WHERE job_id = ? ORDER BY created_at DESC", (job_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Dashboard data aggregation
    # ------------------------------------------------------------------
    def get_dashboard_data(self, include_archived: bool = False) -> dict:
        """Aggregate dashboard summary, job list, recent events, top skills, and status counts."""
        with self._connect() as conn:
            archive_filter = "" if include_archived else "WHERE j.archived = 0"

            # Jobs with company info
            jobs_sql = f"""
                SELECT j.*, c.name as company_name, c.website as company_website
                FROM jobs j LEFT JOIN companies c ON j.company_id = c.id
                {archive_filter}
                ORDER BY j.fit_score DESC, j.created_at DESC
            """
            jobs = []
            for row in conn.execute(jobs_sql).fetchall():
                d = dict(row)
                d["skills"] = json.loads(d["skills"]) if d.get("skills") else []
                # Attach sources
                sources = [dict(s) for s in conn.execute("SELECT * FROM job_sources WHERE job_id = ?", (d["id"],)).fetchall()]
                d["sources"] = sources
                jobs.append(d)

            # Summary stats
            total = len(jobs)
            status_counts: dict[str, int] = {}
            fit_scores: list[int] = []
            high_priority_count = 0
            all_skills: dict[str, int] = {}

            for j in jobs:
                st = j.get("status", "not_applied")
                status_counts[st] = status_counts.get(st, 0) + 1
                fit_scores.append(j.get("fit_score", 0))
                if j.get("priority") in ("high", "urgent"):
                    high_priority_count += 1
                for skill in j.get("skills", []):
                    all_skills[skill] = all_skills.get(skill, 0) + 1

            avg_fit = round(sum(fit_scores) / max(len(fit_scores), 1))

            # Recent events
            recent_events = [
                dict(r) for r in conn.execute(
                    "SELECT ae.*, j.role_title FROM application_events ae JOIN jobs j ON ae.job_id = j.id ORDER BY ae.created_at DESC LIMIT 10"
                ).fetchall()
            ]

            # Top skills
            top_skills = sorted(all_skills.items(), key=lambda x: x[1], reverse=True)[:15]

            summary = {
                "total_jobs": total,
                "not_applied": status_counts.get("not_applied", 0),
                "applied": status_counts.get("applied", 0),
                "interviewing": status_counts.get("interviewing", 0),
                "average_fit_score": avg_fit,
                "high_priority_count": high_priority_count,
            }

            return {
                "summary": summary,
                "jobs": jobs,
                "recent_events": recent_events,
                "top_skills": [{"skill": s, "count": c} for s, c in top_skills],
                "status_counts": [{"status": s, "count": c} for s, c in sorted(status_counts.items())],
            }
