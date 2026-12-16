#!/usr/bin/env bash
set -euo pipefail
curl -fsS -X POST localhost:8001/admin/fault -H 'content-type: application/json' -d '{"name": "retry_storm"}' >/dev/null
curl -fsS -X POST localhost:8002/admin/fault -H 'content-type: application/json' -d '{"name": "db_pool"}' >/dev/null
