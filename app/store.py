"""Storage abstraction for dispatch tasks.

Two backends behind one interface:
  * PostgresStore — prod (`DATABASE_URL` set), table `dispatch.task`,
    schema in ../migrations/001_init.sql. Uses psycopg (sync, pooled).
  * InMemoryStore — no DATABASE_URL set. Used by tests and by anyone
    running the service outside the stolution Postgres network. Keeps
    the exact same phases/status semantics so behavior is identical.

Reuses psycopg (already a dependency of decision-history-registry, see
[[stolution-reuse-doctrine]]) rather than adding SQLAlchemy.
"""
from __future__ import annotations

import json
import threading
from abc import ABC, abstractmethod

from .config import settings
from .models import CompleteRequest, ProgressEntry, ProgressUpdate, Task, TaskCreate, TaskStatus, new_id, now_utc


class TaskNotFound(KeyError):
    pass


class Store(ABC):
    @abstractmethod
    def create(self, payload: TaskCreate) -> Task: ...

    @abstractmethod
    def add_progress(self, task_id: str, update: ProgressUpdate) -> Task: ...

    @abstractmethod
    def complete(self, task_id: str, payload: CompleteRequest) -> Task: ...

    @abstractmethod
    def get(self, task_id: str) -> Task: ...

    @abstractmethod
    def active(self) -> list[Task]: ...

    @abstractmethod
    def recent(self, limit: int = 20) -> list[Task]: ...


class InMemoryStore(Store):
    """Thread-safe process-local store. Default backend when DATABASE_URL unset."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: dict[str, Task] = {}
        self._order: list[str] = []  # insertion order, for recent()

    def create(self, payload: TaskCreate) -> Task:
        with self._lock:
            task_id = payload.id or new_id()
            started = payload.started_at or now_utc()
            task = Task(
                id=task_id,
                title=payload.title,
                model=payload.model,
                estimated_min=payload.estimated_min,
                started_at=started,
                updated_at=started,
            )
            self._tasks[task_id] = task
            self._order.append(task_id)
            return task

    def _get_locked(self, task_id: str) -> Task:
        task = self._tasks.get(task_id)
        if task is None:
            raise TaskNotFound(task_id)
        return task

    def add_progress(self, task_id: str, update: ProgressUpdate) -> Task:
        with self._lock:
            task = self._get_locked(task_id)
            entry = ProgressEntry(ts=now_utc(), stage=update.stage, detail=update.detail, eta_min=update.eta_min)
            task.phases.append(entry)
            task.updated_at = entry.ts
            return task

    def complete(self, task_id: str, payload: CompleteRequest) -> Task:
        with self._lock:
            task = self._get_locked(task_id)
            task.status = payload.status
            task.summary = payload.summary
            task.completed_at = now_utc()
            task.elapsed_min = payload.elapsed_min if payload.elapsed_min is not None else task.elapsed_now_min()
            task.tokens_est = payload.tokens_est
            task.updated_at = task.completed_at
            return task

    def get(self, task_id: str) -> Task:
        with self._lock:
            return self._get_locked(task_id)

    def active(self) -> list[Task]:
        with self._lock:
            return [t for t in self._tasks.values() if t.status == TaskStatus.in_progress]

    def recent(self, limit: int = 20) -> list[Task]:
        with self._lock:
            done = [self._tasks[i] for i in reversed(self._order) if self._tasks[i].status != TaskStatus.in_progress]
            return done[:limit]


class PostgresStore(Store):
    """Prod backend — table `dispatch.task`, phases stored as jsonb array."""

    def __init__(self, dsn: str) -> None:
        import psycopg  # imported lazily so InMemoryStore works with zero extra deps

        self._psycopg = psycopg
        self._dsn = dsn

    def _conn(self):
        return self._psycopg.connect(self._dsn, autocommit=True)

    def create(self, payload: TaskCreate) -> Task:
        task_id = payload.id or new_id()
        started = payload.started_at or now_utc()
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO dispatch.task
                    (id, title, model, status, estimated_min, started_at, updated_at, phases)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                """,
                (task_id, payload.title, payload.model, TaskStatus.in_progress.value,
                 payload.estimated_min, started, started, json.dumps([])),
            )
        return self.get(task_id)

    def add_progress(self, task_id: str, update: ProgressUpdate) -> Task:
        entry = ProgressEntry(ts=now_utc(), stage=update.stage, detail=update.detail, eta_min=update.eta_min)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE dispatch.task
                SET phases = phases || %s::jsonb, updated_at = %s
                WHERE id = %s
                RETURNING id
                """,
                (json.dumps([json.loads(entry.model_dump_json())]), entry.ts, task_id),
            )
            if cur.fetchone() is None:
                raise TaskNotFound(task_id)
        return self.get(task_id)

    def complete(self, task_id: str, payload: CompleteRequest) -> Task:
        completed_at = now_utc()
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE dispatch.task
                SET status = %s, summary = %s, completed_at = %s, updated_at = %s,
                    elapsed_min = COALESCE(%s, EXTRACT(EPOCH FROM (%s - started_at)) / 60.0),
                    tokens_est = %s
                WHERE id = %s
                RETURNING id
                """,
                (payload.status.value, payload.summary, completed_at, completed_at,
                 payload.elapsed_min, completed_at, payload.tokens_est, task_id),
            )
            if cur.fetchone() is None:
                raise TaskNotFound(task_id)
        return self.get(task_id)

    def _row_to_task(self, row: tuple) -> Task:
        (id_, title, model, status, estimated_min, started_at, updated_at,
         completed_at, elapsed_min, tokens_est, summary, phases) = row
        return Task(
            id=str(id_), title=title, model=model, status=status, estimated_min=estimated_min,
            started_at=started_at, updated_at=updated_at, completed_at=completed_at,
            elapsed_min=elapsed_min, tokens_est=tokens_est, summary=summary,
            phases=[ProgressEntry(**p) for p in (phases or [])],
        )

    _COLUMNS = (
        "id, title, model, status, estimated_min, started_at, updated_at, "
        "completed_at, elapsed_min, tokens_est, summary, phases"
    )

    def get(self, task_id: str) -> Task:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {self._COLUMNS} FROM dispatch.task WHERE id = %s", (task_id,))
            row = cur.fetchone()
            if row is None:
                raise TaskNotFound(task_id)
            return self._row_to_task(row)

    def active(self) -> list[Task]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {self._COLUMNS} FROM dispatch.task WHERE status = %s ORDER BY started_at DESC",
                (TaskStatus.in_progress.value,),
            )
            return [self._row_to_task(r) for r in cur.fetchall()]

    def recent(self, limit: int = 20) -> list[Task]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {self._COLUMNS} FROM dispatch.task WHERE status != %s "
                "ORDER BY completed_at DESC NULLS LAST LIMIT %s",
                (TaskStatus.in_progress.value, limit),
            )
            return [self._row_to_task(r) for r in cur.fetchall()]


def build_store() -> Store:
    if settings.database_url:
        return PostgresStore(settings.database_url)
    return InMemoryStore()
