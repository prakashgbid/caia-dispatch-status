"""End-to-end smoke test: register -> progress -> complete -> read back,
plus the Discord/Markdown digest formatters. Runs against InMemoryStore
(no DATABASE_URL set), which is exactly what happens when the container
starts without Vault creds — see deploy/entrypoint.sh.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_full_task_cycle():
    client = TestClient(app)

    create_resp = client.post(
        "/task",
        json={"title": "status-service", "model": "sonnet", "estimated_min": 60},
    )
    assert create_resp.status_code == 200
    task = create_resp.json()
    task_id = task["id"]
    assert task["status"] == "in_progress"

    active = client.get("/tasks/active").json()
    assert any(t["id"] == task_id for t in active)

    progress_resp = client.post(
        f"/task/{task_id}/progress",
        json={"stage": "phase 1 of 1", "detail": "building app + tests", "eta_min": 10},
    )
    assert progress_resp.status_code == 200
    assert progress_resp.json()["phases"][-1]["stage"] == "phase 1 of 1"

    complete_resp = client.post(
        f"/task/{task_id}/complete",
        json={"status": "success", "summary": "service built and smoke-tested", "elapsed_min": 42, "tokens_est": 55000},
    )
    assert complete_resp.status_code == 200
    completed = complete_resp.json()
    assert completed["status"] == "success"
    assert completed["elapsed_min"] == 42

    active_after = client.get("/tasks/active").json()
    assert not any(t["id"] == task_id for t in active_after)

    recent = client.get("/tasks/recent").json()
    assert any(t["id"] == task_id for t in recent)

    operator_md = client.get("/tasks/for-operator")
    assert operator_md.status_code == 200
    assert "status-service" in operator_md.text


def test_progress_on_unknown_task_is_404():
    client = TestClient(app)
    resp = client.post("/task/does-not-exist/progress", json={"stage": "x"})
    assert resp.status_code == 404


def test_digest_no_webhook_configured_logs_only(caplog):
    """Confirms the digest formatter + no-webhook fallback both work without
    a real Discord endpoint (this sandbox has no outbound network access)."""
    from app.digest import post_to_discord, render_discord
    from app.models import Task
    from app.store import InMemoryStore
    from app.models import TaskCreate

    store = InMemoryStore()
    store.create(TaskCreate(title="fix-loop", model="opus", estimated_min=90))
    tasks = store.active()

    text = render_discord(tasks)
    assert "In-flight tasks (1)" in text
    assert "fix-loop" in text

    with caplog.at_level("INFO"):
        posted = post_to_discord(tasks)
    assert posted is False  # no DISCORD_WEBHOOK_URL set in test env
    assert any("digest logged only" in r.message for r in caplog.records)
