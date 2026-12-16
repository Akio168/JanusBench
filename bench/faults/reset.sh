#!/usr/bin/env bash
set -euo pipefail
for p in 8001 8002 8003; do curl -fsS -X POST localhost:$p/admin/reset >/dev/null; done
