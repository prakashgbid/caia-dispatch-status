"""Unit tests for the caia_platform.dispatch_status client SDK — verifies
the fail-soft contract (never raises on network errors) using a mocked
transport rather than a live service."""
from __future__ import annotations

import httpx
import pytest

from caia_platform.dispatch_status import complete_task, register_task, update_progress


def _mock_transport(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_register_task_returns_server_id(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/task"
        return httpx.Response(200, json={"id": "server-assigned-id"})

    monkeypatch.setattr(httpx, "post", lambda url, json, timeout: _mock_transport(handler).post(url, json=json))
    task_id = register_task(title="t", model="sonnet", estimated_min=10, base_url="http://x")
    assert task_id == "server-assigned-id"


def test_register_task_network_failure_fails_soft(monkeypatch):
    def raise_error(*args, **kwargs):
        raise httpx.ConnectError("unreachable")

    monkeypatch.setattr(httpx, "post", raise_error)
    task_id = register_task(title="t", model="sonnet", estimated_min=10, task_id="client-id", base_url="http://x")
    assert task_id == "client-id"  # falls back to caller-supplied id, no exception


def test_update_progress_noop_without_task_id():
    # Must not raise or attempt a network call when task_id is falsy.
    update_progress(None, stage="x")


def test_complete_task_network_failure_is_swallowed(monkeypatch):
    def raise_error(*args, **kwargs):
        raise httpx.ConnectError("unreachable")

    monkeypatch.setattr(httpx, "post", raise_error)
    complete_task("some-id", status="success", summary="done", base_url="http://x")  # must not raise
