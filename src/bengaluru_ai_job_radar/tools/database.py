"""MCP Tool: job_tracker_db — CRUD operations on the local JSON job tracker."""

from __future__ import annotations

import logging

from bengaluru_ai_job_radar.storage.json_store import JobRadarStore

logger = logging.getLogger(__name__)

# Supported operations
_OPERATIONS = {
    "create_job",
    "read_job",
    "list_jobs",
    "update_job",
    "delete_job",
    "archive_job",
    "update_status",
    "add_note",
    "list_notes",
    "add_source",
    "deduplicate_jobs",
    "create_outreach_draft",
    "list_outreach_drafts",
    "get_dashboard_data",
}


def register_database_tool(mcp, store: JobRadarStore) -> None:
    """Register the job_tracker_db tool on the given FastMCP instance."""

    @mcp.tool
    def job_tracker_db(operation: str, payload: dict | None = None) -> dict:
        """Perform CRUD operations on the local JSON job tracker database.

        Supported operations:
            create_job, read_job, list_jobs, update_job, delete_job,
            archive_job, update_status, add_note, list_notes, add_source,
            deduplicate_jobs, create_outreach_draft, list_outreach_drafts,
            get_dashboard_data.

        Args:
            operation: The operation to perform (see list above).
            payload: Operation-specific data (dict). Contents vary by operation.

        Returns:
            Dict with the operation result or an error message.
        """
        if operation not in _OPERATIONS:
            return {
                "error": f"Unknown operation '{operation}'. Allowed: {sorted(_OPERATIONS)}"
            }

        payload = payload or {}

        try:
            if operation == "create_job":
                return {"success": True, "result": store.create_job(payload)}

            elif operation == "read_job":
                job_id = payload.get("job_id", "")
                if not job_id:
                    return {"error": "read_job requires 'job_id' in payload."}
                return {"success": True, "result": store.read_job(job_id)}

            elif operation == "list_jobs":
                jobs = store.list_jobs(payload)
                return {"success": True, "count": len(jobs), "jobs": jobs}

            elif operation == "update_job":
                job_id = payload.get("job_id", "")
                updates = payload.get("updates", {})
                if not job_id:
                    return {"error": "update_job requires 'job_id' in payload."}
                result = store.update_job(job_id, updates)
                if "error" in result:
                    return result
                return {"success": True, "result": result}

            elif operation == "delete_job":
                job_id = payload.get("job_id", "")
                if not job_id:
                    return {"error": "delete_job requires 'job_id' in payload."}
                return store.delete_job(job_id)

            elif operation == "archive_job":
                job_id = payload.get("job_id", "")
                reason = payload.get("reason")
                if not job_id:
                    return {"error": "archive_job requires 'job_id' in payload."}
                result = store.archive_job(job_id, reason)
                if "error" in result:
                    return result
                return {"success": True, "result": result}

            elif operation == "update_status":
                job_id = payload.get("job_id", "")
                new_status = payload.get("new_status", "")
                event_note = payload.get("event_note")
                if not job_id or not new_status:
                    return {"error": "update_status requires 'job_id' and 'new_status'."}
                result = store.update_status(job_id, new_status, event_note)
                if "error" in result:
                    return result
                return {"success": True, "result": result}

            elif operation == "add_note":
                job_id = payload.get("job_id", "")
                note = payload.get("note", "")
                if not job_id or not note:
                    return {"error": "add_note requires 'job_id' and 'note'."}
                return store.add_note(job_id, note)

            elif operation == "list_notes":
                job_id = payload.get("job_id", "")
                if not job_id:
                    return {"error": "list_notes requires 'job_id'."}
                notes = store.list_notes(job_id)
                return {"success": True, "count": len(notes), "notes": notes}

            elif operation == "add_source":
                job_id = payload.get("job_id", "")
                source_platform = payload.get("source_platform", "unknown")
                source_url = payload.get("source_url", "")
                if not job_id or not source_url:
                    return {"error": "add_source requires 'job_id' and 'source_url'."}
                return store.add_source(job_id, source_platform, source_url)

            elif operation == "deduplicate_jobs":
                return store.deduplicate_jobs()

            elif operation == "create_outreach_draft":
                job_id = payload.get("job_id", "")
                channel = payload.get("channel", "linkedin")
                draft_text = payload.get("draft_text", "")
                if not job_id or not draft_text:
                    return {"error": "create_outreach_draft requires 'job_id' and 'draft_text'."}
                return store.create_outreach_draft(job_id, channel, draft_text)

            elif operation == "list_outreach_drafts":
                job_id = payload.get("job_id", "")
                if not job_id:
                    return {"error": "list_outreach_drafts requires 'job_id'."}
                drafts = store.list_outreach_drafts(job_id)
                return {"success": True, "count": len(drafts), "drafts": drafts}

            elif operation == "get_dashboard_data":
                include_archived = payload.get("include_archived", False)
                return {"success": True, "result": store.get_dashboard_data(include_archived)}

        except Exception as e:
            logger.exception("job_tracker_db operation '%s' failed", operation)
            return {"error": f"Operation '{operation}' failed: {str(e)}"}

        return {"error": "Unexpected code path."}
