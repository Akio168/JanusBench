"""Gateway overhead benchmark: the same cheap tool call, direct vs. through the gateway."""

from __future__ import annotations

import asyncio
import statistics
import time
from dataclasses import dataclass

import httpx
from fastmcp import Client

BATCH = 40  # stay under the default per-run call cap (50), resetting between batches


@dataclass(frozen=True)
class Latency:
    label: str
    n: int
    p50_ms: float
    p95_ms: float
    p99_ms: float
    mean_ms: float


def summarize(label: str, samples_ms: list[float]) -> Latency:
    s = sorted(samples_ms)

    def pct(q: float) -> float:
        return s[min(len(s) - 1, int(q * len(s)))]

    return Latency(label, len(s), pct(0.5), pct(0.95), pct(0.99), statistics.fmean(s))


async def _measure(url: str, n: int, admin_url: str | None, tool: str) -> list[float]:
    samples: list[float] = []
    async with Client(url) as client, httpx.AsyncClient() as http:
        for i in range(n + 10):  # first 10 are warmup
            if admin_url and i % BATCH == 0:
                await http.post(f"{admin_url}/admin/new-run")
            t0 = time.perf_counter()
            await client.call_tool(tool, {})
            if i >= 10:
                samples.append((time.perf_counter() - t0) * 1000)
    return samples


async def run(
    direct_url: str, gateway_url: str, gateway_admin: str, n: int = 200, tool: str = "deploys_list"
) -> tuple[Latency, Latency]:
    direct = summarize("direct", await _measure(direct_url, n, None, tool))
    via = summarize("gateway", await _measure(gateway_url, n, gateway_admin, tool))
    return direct, via


def format_report(direct: Latency, via: Latency) -> str:
    rows = [direct, via]
    lines = [f"{'':8} {'n':>5} {'p50':>8} {'p95':>8} {'p99':>8} {'mean':>8}  (ms)"]
    lines += [
        f"{r.label:8} {r.n:>5} {r.p50_ms:>8.2f} {r.p95_ms:>8.2f} {r.p99_ms:>8.2f} {r.mean_ms:>8.2f}"
        for r in rows
    ]
    d50, d95 = via.p50_ms - direct.p50_ms, via.p95_ms - direct.p95_ms
    lines.append(f"overhead p50 +{d50:.2f} ms, p95 +{d95:.2f} ms")
    return "\n".join(lines)


def main(direct_url: str, gateway_url: str, gateway_admin: str, n: int) -> str:
    direct, via = asyncio.run(run(direct_url, gateway_url, gateway_admin, n))
    return format_report(direct, via)
