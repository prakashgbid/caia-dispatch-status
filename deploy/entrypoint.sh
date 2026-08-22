#!/bin/sh
# DISPATCH_STATUS_DATABASE_URL is supplied via env_file
# (/home/s903/.stolution-vault/caia-dispatch-status.env), materialized from
# Vault secret/caia/prod/dispatch-status at deploy time — same pattern as
# caia-scheduler.env / caia-hourly-reporter.env. DISPATCH_STATUS_DISCORD_WEBHOOK_URL
# maps from DISCORD_WEBHOOK_INFO (/home/s903/.stolution-discord.env), the
# same Discord channel caia-hourly-reporter/caia-scheduler already post
# through — no new webhook, no literal secret baked into compose/Dockerfile.
# Per [[all-credentials-in-vault]].
set -eu

: "${DISPATCH_STATUS_DISCORD_WEBHOOK_URL:=${DISCORD_WEBHOOK_INFO:-}}"
export DISPATCH_STATUS_DISCORD_WEBHOOK_URL

exec uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1
