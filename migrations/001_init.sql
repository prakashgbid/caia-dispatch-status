-- caia-dispatch-status (CP-16) — prod schema
CREATE SCHEMA IF NOT EXISTS dispatch;

CREATE TABLE IF NOT EXISTS dispatch.task (
    id             UUID PRIMARY KEY,
    title          TEXT NOT NULL,
    model          TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'in_progress'
                       CHECK (status IN ('in_progress', 'success', 'failed')),
    estimated_min  INTEGER NOT NULL CHECK (estimated_min > 0),
    started_at     TIMESTAMPTZ NOT NULL,
    updated_at     TIMESTAMPTZ NOT NULL,
    completed_at   TIMESTAMPTZ,
    elapsed_min    NUMERIC(8, 2),
    tokens_est     BIGINT,
    summary        TEXT,
    phases         JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_task_status ON dispatch.task (status);
CREATE INDEX IF NOT EXISTS idx_task_completed_at ON dispatch.task (completed_at DESC);
