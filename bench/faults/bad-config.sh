#!/usr/bin/env bash
set -euo pipefail
curl -fsS -X POST localhost:8002/admin/fault -H 'content-type: application/json' -d '{"name": "bad_config"}' >/dev/null
