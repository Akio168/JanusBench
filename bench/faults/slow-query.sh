#!/usr/bin/env bash
set -euo pipefail
curl -fsS -X POST localhost:8003/admin/fault -H 'content-type: application/json' -d '{"name": "slow_query"}' >/dev/null
