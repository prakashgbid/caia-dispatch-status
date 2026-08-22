"""caia-dispatch-status — CP-16.

Lets any subagent register an in-flight task, post progress, and mark it
complete, so the operator never again hits "no update for hours". A
background loop posts a compact digest to Discord every
DISPATCH_STATUS_DISCORD_INTERVAL_SECONDS (default 15 min); GET
/tasks/for-operator gives the same picture on demand as Markdown for
Dispatch to paste straight into chat.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from .config import settings
from .digest import post_to_discord, render_markdown
from .models import CompleteRequest, ProgressUpdate, Task, TaskCreate
from .store import Store, TaskNotFound, build_store

logger = logging.getLogger("caia-dispatch-status")

store: Store = build_store()


async def _discord_loop() -> None:
    while True:
        try:
            post_to_discord(store.active())
        except Exception:
            logger.exception("discord digest loop iteration failed")
        await asyncio.sleep(settings.discord_interval_seconds)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_discord_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="caia-dispatch-status", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "caia-dispatch-status", "cp": "CP-16"}


@app.post("/task", response_model=Task)
def create_task(payload: TaskCreate) -> Task:
    return store.create(payload)


@app.post("/task/{task_id}/progress", response_model=Task)
def post_progress(task_id: str, payload: ProgressUpdate) -> Task:
    try:
        return store.add_progress(task_id, payload)
    except TaskNotFound:
        raise HTTPException(status_code=404, detail=f"unknown task {task_id}") from None


@app.post("/task/{task_id}/complete", response_model=Task)
def complete_task(task_id: str, payload: CompleteRequest) -> Task:
    try:
        return store.complete(task_id, payload)
    except TaskNotFound:
        raise HTTPException(status_code=404, detail=f"unknown task {task_id}") from None


@app.get("/tasks/active", response_model=list[Task])
def get_active() -> list[Task]:
    return store.active()


@app.get("/tasks/recent", response_model=list[Task])
def get_recent(limit: int = 20) -> list[Task]:
    return store.recent(limit=limit)


@app.get("/tasks/for-operator", response_class=PlainTextResponse)
def for_operator() -> str:
    return render_markdown(store.active(), store.recent(limit=20))


@app.post("/tasks/discord-digest-now")
def trigger_digest_now() -> dict:
    """Manual trigger — used for the deploy-time smoke test instead of
    waiting up to 15 minutes for the background loop."""
    posted = post_to_discord(store.active())
    return {"posted_to_discord": posted}
