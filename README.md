# caia-dispatch-status (CP-16)

> Get live visibility into your subagent fleet — register, progress, complete + Discord digest every 15min.

[![CI](https://github.com/prakashgbid/caia-dispatch-status/actions/workflows/ci.yml/badge.svg)](https://github.com/prakashgbid/caia-dispatch-status/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)

**Status: alpha (pre-v1.0.0)** — API may change. Core-team-only PRs until
the [Stable v1.0.0 milestone](../../milestones) criteria are met (see
[CONTRIBUTING.md](CONTRIBUTING.md)).

A tiny FastAPI service that lets any subagent register an in-flight task,
post progress, and mark it complete — so the operator never again hits
"no update for hours." A background loop posts a compact digest to
Discord on an interval; `GET /tasks/for-operator` gives the same picture
on demand as Markdown, ready to paste into chat.

Extracted from the [CAIA Software Factory](https://github.com/prakashgbid/caia-platform)
control-plane (CP-16 of 15 control-plane components) as a standalone,
reusable service.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/task` | Register a new in-flight task: `{id?, title, model, estimated_min, started_at?}` |
| POST | `/task/{id}/progress` | Post a progress update: `{stage, detail?, eta_min?}` |
| POST | `/task/{id}/complete` | Mark done: `{status: success\|failed, summary, elapsed_min?, tokens_est?}` |
| GET | `/tasks/active` | All in-flight tasks with full phase history |
| GET | `/tasks/recent?limit=20` | Last N completed tasks |
| GET | `/tasks/for-operator` | Markdown digest, ready to paste into operator chat |
| POST | `/tasks/discord-digest-now` | Manually trigger the Discord post |
| GET | `/health` | Liveness |

Every interval (`DISPATCH_STATUS_DISCORD_INTERVAL_SECONDS`, default 900 =
15 min) a background loop posts the same digest to Discord via
`DISPATCH_STATUS_DISCORD_WEBHOOK_URL`.

## Storage

`dispatch.task` in Postgres (`migrations/001_init.sql`) when
`DISPATCH_STATUS_DATABASE_URL` is set. Falls back to an in-process,
thread-safe `InMemoryStore` otherwise — used automatically by `pytest` and
by local `uvicorn` runs with no DB configured. Same semantics both ways;
`app/store.py` defines the `Store` ABC both implementations satisfy.

## Quickstart

```bash
pip install -e ".[dev]"
pytest tests/ -v
uvicorn app.main:app --reload --port 9160
```

```bash
docker build -t caia-dispatch-status:0.1.0 .
docker run -p 9160:8080 caia-dispatch-status:0.1.0
```

Or pull the published image:

```bash
docker pull ghcr.io/prakashgbid/caia-dispatch-status:0.1.0
```

See `deploy/docker-compose.example.yml` for a full deployment example.
Credentials (`DATABASE_URL`, `DISCORD_WEBHOOK_URL`) are never literals in
compose/Dockerfile — inject them via your own secrets manager at container
start (`deploy/entrypoint.sh`).

## Client SDK

```python
from caia_platform.dispatch_status import register_task, update_progress, complete_task

task_id = register_task(title="Fix retry loop", model="opus", estimated_min=90)
update_progress(task_id, stage="phase 2 of 4", detail="editing app/foo.py", eta_min=45)
complete_task(task_id, status="success", summary="filter deployed")
```

```bash
pip install "caia-dispatch-status-client @ git+https://github.com/prakashgbid/caia-dispatch-status@v0.1.0#subdirectory=sdk/python"
```

All three calls fail soft — network errors are logged and swallowed so a
dead dispatch-status service never blocks the caller's real work. Point
the client at a non-default deployment with `CAIA_DISPATCH_STATUS_URL` or
the `base_url=` kwarg.

## License

Apache-2.0 — see [LICENSE](LICENSE).
