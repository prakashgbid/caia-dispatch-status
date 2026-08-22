"""Client helper for caia-dispatch-status (CP-16).

Every subagent that runs longer than a couple of minutes should call
register_task() at the start, update_progress() roughly every 5 minutes,
and complete_task() at the end — that's the entire fix for "no update for
hours". See tools/subagent-preamble.md for the exact prompt wording handed
to subagents, and [[dispatch-status-usage]] for the operator-facing memory
note.

Usage:
    from caia_platform.dispatch_status import register_task, update_progress, complete_task

    task_id = register_task(title="Fix retry loop in caia-slice", model="opus", estimated_min=90)
    update_progress(task_id, stage="phase 2 of 4", detail="editing app/foo.py", eta_min=45)
    complete_task(task_id, status="success", summary="filter deployed, tests green")

Fails soft by design: a dead/unreachable dispatch-status service must
never block or crash the subagent doing the real work. Every call swallows
network errors, logs a warning, and returns None instead of raising.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

import httpx

logger = logging.getLogger("caia_platform.dispatch_status")

DEFAULT_BASE_URL = os.environ.get("CAIA_DISPATCH_STATUS_URL", "http://caia-dispatch-status:8080")
_TIMEOUT = 5.0


def _post(path: str, payload: dict, base_url: str) -> dict | None:
    try:
        resp = httpx.post(f"{base_url}{path}", json=payload, timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as exc:
        logger.warning("caia-dispatch-status call to %s failed (non-fatal): %s", path, exc)
        return None


def register_task(
    title: str,
    model: str,
    estimated_min: int,
    task_id: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
) -> str | None:
    """Registers a new in-flight task. Returns the task id (server-assigned
    if task_id wasn't supplied), or None if the service was unreachable —
    callers should keep working either way."""
    payload = {
        "id": task_id,
        "title": title,
        "model": model,
        "estimated_min": estimated_min,
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    result = _post("/task", payload, base_url)
    if result is None:
        return task_id  # let the caller keep using its own id even if registration failed
    return result["id"]


def update_progress(
    task_id: str | None,
    stage: str,
    detail: str | None = None,
    eta_min: int | None = None,
    base_url: str = DEFAULT_BASE_URL,
) -> None:
    if not task_id:
        return
    _post(f"/task/{task_id}/progress", {"stage": stage, "detail": detail, "eta_min": eta_min}, base_url)


def complete_task(
    task_id: str | None,
    status: str,
    summary: str,
    elapsed_min: float | None = None,
    tokens_est: int | None = None,
    base_url: str = DEFAULT_BASE_URL,
) -> None:
    if not task_id:
        return
    payload = {"status": status, "summary": summary, "elapsed_min": elapsed_min, "tokens_est": tokens_est}
    _post(f"/task/{task_id}/complete", payload, base_url)
