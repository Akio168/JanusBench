"""MCP tools the agent uses to investigate: Prometheus, Loki, deploy history, postmortems.

All tools are read-only. Backends are injected so tests use httpx.MockTransport.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx
from fastmcp import FastMCP

MAX_CHARS = 8000


def _clip(text: str) -> str:
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n...[truncated]"


def build_server(
    prometheus_url: str,
    loki_url: str,
    deploys_path: Path,
    postmortems_dir: Path,
    client: httpx.AsyncClient | None = None,
) -> FastMCP:
    http = client or httpx.AsyncClient(timeout=10.0)
    mcp = FastMCP("janusbench-tools")

    @mcp.tool
    async def prometheus_query(promql: str) -> str:
        """Run an instant PromQL query and return the JSON result."""
        r = await http.get(f"{prometheus_url}/api/v1/query", params={"query": promql})
        return _clip(r.text)

    @mcp.tool
    async def prometheus_alerts() -> str:
        """List currently firing and pending alerts."""
        r = await http.get(f"{prometheus_url}/api/v1/alerts")
        return _clip(r.text)

    @mcp.tool
    async def loki_query(logql: str, minutes: int = 10, limit: int = 100) -> str:
        """Query recent logs with LogQL (e.g. '{service="orders"} |= "error"')."""
        end = time.time_ns()
        params: dict[str, Any] = {
            "query": logql,
            "start": end - minutes * 60 * 1_000_000_000,
            "end": end,
            "limit": min(limit, 500),
        }
        r = await http.get(f"{loki_url}/loki/api/v1/query_range", params=params)
        return _clip(r.text)

    @mcp.tool
    def deploys_list(limit: int = 20) -> str:
        """List recent deploys and config changes, newest first."""
        if not deploys_path.exists():
            return "[]"
        rows = [json.loads(x) for x in deploys_path.read_text(encoding="utf-8").splitlines() if x]
        return json.dumps(rows[-limit:][::-1])

    @mcp.tool
    def postmortems_search(query: str) -> str:
        """Search past postmortems by keyword. Returns matching documents."""
        if not postmortems_dir.exists():
            return "[]"
        terms = query.lower().split()
        hits: list[dict[str, str]] = []
        for path in sorted(postmortems_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            if all(t in text.lower() for t in terms):
                hits.append({"file": path.name, "text": text[:2000]})
        return json.dumps(hits)

    return mcp
