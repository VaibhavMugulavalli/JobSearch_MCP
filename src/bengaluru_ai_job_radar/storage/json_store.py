"""JSON-file backed storage for the Bengaluru AI Job Radar.

Uses a standard JSON file to store data, providing a drop-in replacement
for the SQLite store. This eliminates external C-library DLL dependencies
and works seamlessly in Anaconda and standard virtual environments.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from bengaluru_ai_job_radar.services.normalization import (
    make_job_id,
    normalize_company_name,
)

logger = logging.getLogger(__name__)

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
    """Full CRUD store backed by a single JSON file."""

    def __init__(self, db_path: str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.data = self._load()

    def _load(self) -> dict:
        if not self.db_path.exists():
            return {
                "companies": {},
                "jobs": {},
                "job_sources": {},
                "job_notes": {},
                "application_events": {},
                "outreach_drafts": {}
            }
        try:
            with open(self.db_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            logger.warning(f"Corrupted JSON in {self.db_path}. Resetting database.")
            return {
                "companies": {},
                "jobs": {},
                "job_sources": {},
                "job_notes": {},
                "application_events": {},
                "outreach_drafts": {}
            }

    def _save(self) -> None:
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)

    # ------------------------------------------------------------------
    # Company helpers
    # ------------------------------------------------------------------
    def _get_or_create_company(
        self, name: str, website: str | None = None, location: str | None = None
    ) -> str:
        """Return company ID, creating the company record if needed."""
        norm_name = normalize_company_name(name)
        
        for c_id, c in self.data["companies"].items():
            if c["name"] == norm_name:
                return c_id
                
        company_id = _uuid()
        now = _now()
        self.data["companies"][company_id] = {
            "id": company_id,
            "name": norm_name,
            "website": website,
            "location": location,
            "industry": None,
            "company_size": None,
            "notes": None,
            "created_at": now,
            "updated_at": now
        }
        return company_id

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
        if not isinstance(skills, list):
            skills = []

        now = _now()
        company_id = self._get_or_create_company(
            company_name,
            website=payload.get("company_website"),
            location=location,
        )

        existing = self.data["jobs"].get(job_id)

        if existing:
            # Upsert
            existing.update({
                "role_type": payload.get("role_type", "unknown"),
                "work_mode": payload.get("work_mode", "unknown"),
                "fit_score": payload.get("fit_score", 0),
                "priority": payload.get("priority", "medium"),
                "compensation": payload.get("compensation", "unknown"),
                "description_summary": payload.get("description_summary", ""),
                "skills": skills,
                "updated_at": now
            })
        else:
            self.data["jobs"][job_id] = {
                "id": job_id,
                "company_id": company_id,
                "role_title": role_title,
                "role_type": payload.get("role_type", "unknown"),
                "location": location,
                "work_mode": payload.get("work_mode", "unknown"),
                "fit_score": payload.get("fit_score", 0),
                "priority": payload.get("priority", "medium"),
                "status": payload.get("status", "not_applied"),
                "compensation": payload.get("compensation", "unknown"),
                "description_summary": payload.get("description_summary", ""),
                "skills": skills,
                "archived": 0,
                "created_at": now,
                "updated_at": now
            }

        # Add source
        source_url = payload.get("source_url", "")
        if source_url:
            source_exists = False
            for src in self.data["job_sources"].values():
                if src["job_id"] == job_id and src["source_url"] == source_url:
                    source_exists = True
                    break
            
            if not source_exists:
                src_id = _uuid()
                self.data["job_sources"][src_id] = {
                    "id": src_id,
                    "job_id": job_id,
                    "source_platform": payload.get("source_platform", "unknown"),
                    "source_url": source_url,
                    "found_at": now
                }

        self._save()
        return self.read_job(job_id)

    # ------------------------------------------------------------------
    # CRUD: read_job
    # ------------------------------------------------------------------
    def read_job(self, job_id: str) -> dict:
        job = self.data["jobs"].get(job_id)
        if not job:
            return {"error": f"Job '{job_id}' not found."}

        company = self.data["companies"].get(job["company_id"])
        
        sources = [s for s in self.data["job_sources"].values() if s["job_id"] == job_id]
        notes = [n for n in self.data["job_notes"].values() if n["job_id"] == job_id]
        
        events = [e for e in self.data["application_events"].values() if e["job_id"] == job_id]
        events.sort(key=lambda x: x["created_at"], reverse=True)
        
        drafts = [d for d in self.data["outreach_drafts"].values() if d["job_id"] == job_id]

        return {
            "job": job,
            "company": company,
            "sources": sources,
            "notes": notes,
            "application_events": events,
            "outreach_drafts": drafts,
        }

    # ------------------------------------------------------------------
    # CRUD: list_jobs
    # ------------------------------------------------------------------
    def list_jobs(self, filters: dict | None = None) -> list[dict]:
        filters = filters or {}
        include_archived = filters.get("include_archived", False)
        status_filter = filters.get("status")
        min_fit_score = int(filters.get("min_fit_score", 0))
        limit = min(int(filters.get("limit", 50)), 200)

        results = []
        for j in self.data["jobs"].values():
            if not include_archived and j["archived"] == 1:
                continue
            if status_filter and j["status"] != status_filter:
                continue
            if j["fit_score"] < min_fit_score:
                continue

            d = j.copy()
            comp = self.data["companies"].get(j["company_id"])
            d["company_name"] = comp["name"] if comp else "unknown"
            d["company_website"] = comp["website"] if comp else None
            d["source_count"] = sum(1 for s in self.data["job_sources"].values() if s["job_id"] == j["id"])
            results.append(d)

        # Sort by fit_score DESC, created_at DESC
        results.sort(key=lambda x: (x["fit_score"], x["created_at"]), reverse=True)
        
        return results[:limit]

    # ------------------------------------------------------------------
    # CRUD: update_job
    # ------------------------------------------------------------------
    def update_job(self, job_id: str, updates: dict) -> dict:
        job = self.data["jobs"].get(job_id)
        if not job:
            return {"error": f"Job '{job_id}' not found."}

        safe_updates = {k: v for k, v in updates.items() if k in _UPDATABLE_FIELDS}
        if not safe_updates:
            return {"error": "No valid fields to update."}

        if "status" in safe_updates and safe_updates["status"] not in _ALLOWED_STATUSES:
            return {"error": f"Invalid status: {safe_updates['status']}"}

        if "priority" in safe_updates and safe_updates["priority"] not in _ALLOWED_PRIORITIES:
            return {"error": f"Invalid priority: {safe_updates['priority']}"}

        if "fit_score" in safe_updates:
            safe_updates["fit_score"] = max(0, min(100, int(safe_updates["fit_score"])))

        job.update(safe_updates)
        job["updated_at"] = _now()
        
        self._save()
        return self.read_job(job_id)

    # ------------------------------------------------------------------
    # CRUD: delete_job
    # ------------------------------------------------------------------
    def delete_job(self, job_id: str) -> dict:
        job = self.data["jobs"].get(job_id)
        if not job:
            return {"error": f"Job '{job_id}' not found."}

        company_id = job["company_id"]

        # Delete related records
        self.data["outreach_drafts"] = {k: v for k, v in self.data["outreach_drafts"].items() if v["job_id"] != job_id}
        self.data["application_events"] = {k: v for k, v in self.data["application_events"].items() if v["job_id"] != job_id}
        self.data["job_notes"] = {k: v for k, v in self.data["job_notes"].items() if v["job_id"] != job_id}
        self.data["job_sources"] = {k: v for k, v in self.data["job_sources"].items() if v["job_id"] != job_id}
        
        del self.data["jobs"][job_id]

        # Clean up orphan company
        remaining_jobs = [j for j in self.data["jobs"].values() if j["company_id"] == company_id]
        if not remaining_jobs:
            if company_id in self.data["companies"]:
                del self.data["companies"][company_id]

        self._save()
        return {"success": True, "deleted_job_id": job_id}

    # ------------------------------------------------------------------
    # archive_job
    # ------------------------------------------------------------------
    def archive_job(self, job_id: str, reason: str | None = None) -> dict:
        job = self.data["jobs"].get(job_id)
        if not job:
            return {"error": f"Job '{job_id}' not found."}

        old_status = job["status"]
        now = _now()
        
        job["archived"] = 1
        job["status"] = "closed"
        job["updated_at"] = now
        
        event_id = _uuid()
        self.data["application_events"][event_id] = {
            "id": event_id,
            "job_id": job_id,
            "old_status": old_status,
            "new_status": "closed",
            "event_note": reason or "Archived",
            "created_at": now
        }
        
        self._save()
        return self.read_job(job_id)

    # ------------------------------------------------------------------
    # update_status
    # ------------------------------------------------------------------
    def update_status(self, job_id: str, new_status: str, event_note: str | None = None) -> dict:
        if new_status not in _ALLOWED_STATUSES:
            return {"error": f"Invalid status '{new_status}'. Allowed: {sorted(_ALLOWED_STATUSES)}"}

        job = self.data["jobs"].get(job_id)
        if not job:
            return {"error": f"Job '{job_id}' not found."}

        old_status = job["status"]
        now = _now()
        
        job["status"] = new_status
        job["updated_at"] = now
        
        event_id = _uuid()
        self.data["application_events"][event_id] = {
            "id": event_id,
            "job_id": job_id,
            "old_status": old_status,
            "new_status": new_status,
            "event_note": event_note,
            "created_at": now
        }
        
        self._save()
        return self.read_job(job_id)

    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------
    def add_note(self, job_id: str, note: str) -> dict:
        if job_id not in self.data["jobs"]:
            return {"error": f"Job '{job_id}' not found."}

        now = _now()
        note_id = _uuid()
        
        self.data["job_notes"][note_id] = {
            "id": note_id,
            "job_id": job_id,
            "note": note,
            "created_at": now
        }
        
        self._save()
        return {"success": True, "note_id": note_id, "job_id": job_id, "note": note}

    def list_notes(self, job_id: str) -> list[dict]:
        notes = [n for n in self.data["job_notes"].values() if n["job_id"] == job_id]
        notes.sort(key=lambda x: x["created_at"], reverse=True)
        return notes

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------
    def add_source(self, job_id: str, source_platform: str, source_url: str) -> dict:
        if job_id not in self.data["jobs"]:
            return {"error": f"Job '{job_id}' not found."}

        for src in self.data["job_sources"].values():
            if src["job_id"] == job_id and src["source_url"] == source_url:
                return {"success": True, "message": "Source already exists.", "source_id": src["id"]}

        now = _now()
        source_id = _uuid()
        self.data["job_sources"][source_id] = {
            "id": source_id,
            "job_id": job_id,
            "source_platform": source_platform,
            "source_url": source_url,
            "found_at": now
        }
        
        self._save()
        return {"success": True, "source_id": source_id}

    # ------------------------------------------------------------------
    # Deduplication
    # ------------------------------------------------------------------
    def deduplicate_jobs(self) -> dict:
        """Merge duplicate jobs (same company + role + location). Keep highest fit score."""
        jobs_list = [j for j in self.data["jobs"].values() if j["archived"] == 0]
        jobs_list.sort(key=lambda x: (x["fit_score"], x["created_at"]), reverse=True)

        seen: dict[str, str] = {}  # key -> keeper job_id
        merged_count = 0
        now = _now()

        for j in jobs_list:
            key = f"{j['company_id']}|{j['role_title'].lower().strip()}|{j['location'].lower().strip()}"
            if key not in seen:
                seen[key] = j["id"]
            else:
                keeper_id = seen[key]
                dup_id = j["id"]

                # Move sources to keeper
                keeper_sources = {s["source_url"] for s in self.data["job_sources"].values() if s["job_id"] == keeper_id}
                
                for src in self.data["job_sources"].values():
                    if src["job_id"] == dup_id:
                        if src["source_url"] not in keeper_sources:
                            src["job_id"] = keeper_id
                            keeper_sources.add(src["source_url"])
                        else:
                            # source already exists on keeper, delete it
                            pass # we can just leave it pointing to dup or delete it
                            
                # Archive duplicate
                dup_job = self.data["jobs"][dup_id]
                dup_job["archived"] = 1
                dup_job["status"] = "closed"
                dup_job["updated_at"] = now
                merged_count += 1

        if merged_count > 0:
            self._save()
            
        return {"success": True, "merged_count": merged_count}

    # ------------------------------------------------------------------
    # Outreach drafts
    # ------------------------------------------------------------------
    def create_outreach_draft(self, job_id: str, channel: str, draft_text: str) -> dict:
        if channel not in _ALLOWED_CHANNELS:
            return {"error": f"Invalid channel '{channel}'. Allowed: {sorted(_ALLOWED_CHANNELS)}"}

        if job_id not in self.data["jobs"]:
            return {"error": f"Job '{job_id}' not found."}

        now = _now()
        draft_id = _uuid()
        self.data["outreach_drafts"][draft_id] = {
            "id": draft_id,
            "job_id": job_id,
            "channel": channel,
            "draft_text": draft_text,
            "status": "drafted",
            "created_at": now,
            "updated_at": now
        }
        
        self._save()
        return {"success": True, "draft_id": draft_id, "channel": channel}

    def list_outreach_drafts(self, job_id: str) -> list[dict]:
        drafts = [d for d in self.data["outreach_drafts"].values() if d["job_id"] == job_id]
        drafts.sort(key=lambda x: x["created_at"], reverse=True)
        return drafts

    # ------------------------------------------------------------------
    # Dashboard data aggregation
    # ------------------------------------------------------------------
    def get_dashboard_data(self, include_archived: bool = False) -> dict:
        """Aggregate dashboard summary, job list, recent events, top skills, and status counts."""
        jobs = []
        status_counts: dict[str, int] = {}
        fit_scores: list[int] = []
        high_priority_count = 0
        all_skills: dict[str, int] = {}

        for j in self.data["jobs"].values():
            if not include_archived and j["archived"] == 1:
                continue
                
            d = j.copy()
            comp = self.data["companies"].get(j["company_id"])
            d["company_name"] = comp["name"] if comp else "unknown"
            d["company_website"] = comp["website"] if comp else None
            
            # Attach sources
            d["sources"] = [s for s in self.data["job_sources"].values() if s["job_id"] == d["id"]]
            jobs.append(d)

            # Stats aggregation
            st = d.get("status", "not_applied")
            status_counts[st] = status_counts.get(st, 0) + 1
            fit_scores.append(d.get("fit_score", 0))
            if d.get("priority") in ("high", "urgent"):
                high_priority_count += 1
            for skill in d.get("skills", []):
                all_skills[skill] = all_skills.get(skill, 0) + 1

        jobs.sort(key=lambda x: (x["fit_score"], x["created_at"]), reverse=True)

        avg_fit = round(sum(fit_scores) / max(len(fit_scores), 1))

        # Recent events
        recent_events = []
        for e in self.data["application_events"].values():
            if e["job_id"] in self.data["jobs"]:
                e_copy = e.copy()
                e_copy["role_title"] = self.data["jobs"][e["job_id"]]["role_title"]
                recent_events.append(e_copy)
        recent_events.sort(key=lambda x: x["created_at"], reverse=True)
        recent_events = recent_events[:10]

        # Top skills
        top_skills = sorted(all_skills.items(), key=lambda x: x[1], reverse=True)[:15]

        summary = {
            "total_jobs": len(jobs),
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
