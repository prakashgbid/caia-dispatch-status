"""Compact operator-facing digest: Discord message body + Markdown for
GET /tasks/for-operator. One formatter, two renderers, so the two surfaces
never drift out of sync.
"""
from __future__ import annotations

import logging

import httpx

from .config import settings
from .models import Task

logger = logging.getLogger("caia-dispatch-status.digest")


def _line(task: Task) -> str:
    stage = task.current_stage()
    return (
        f"[{task.estimated_min}m box, {task.elapsed_now_min():.0f}m elapsed] "
        f"{task.title} ({task.model.title()}) — {stage}"
    )


def render_discord(tasks: list[Task]) -> str:
    if not tasks:
        return "No in-flight subagent tasks right now."
    lines = [f"In-flight tasks ({len(tasks)})"]
    for i, task in enumerate(tasks):
        branch = "└" if i == len(tasks) - 1 else "├"
        lines.append(f"  {branch} {_line(task)}")
    return "\n".join(lines)


def render_markdown(active: list[Task], recent: list[Task]) -> str:
    out = [f"### In-flight tasks ({len(active)})"]
    if active:
        for task in active:
            out.append(f"- {_line(task)}")
    else:
        out.append("_none_")
    out.append(f"\n### Recently completed ({len(recent)})")
    if recent:
        for task in recent:
            icon = "✅" if task.status.value == "success" else "❌"
            out.append(f"- {icon} **{task.title}** ({task.model}) — {task.elapsed_min or 0:.0f}m — {task.summary or ''}")
    else:
        out.append("_none_")
    return "\n".join(out)


def post_to_discord(tasks: list[Task]) -> bool:
    """Returns True if a webhook was configured and the POST succeeded (2xx)."""
    if not settings.discord_webhook_url:
        logger.info("DISCORD_WEBHOOK_URL not set — digest logged only:\n%s", render_discord(tasks))
        return False
    content = render_discord(tasks)
    try:
        resp = httpx.post(settings.discord_webhook_url, json={"content": content}, timeout=10.0)
        resp.raise_for_status()
        return True
    except httpx.HTTPError:
        logger.exception("Discord webhook post failed")
        return False
