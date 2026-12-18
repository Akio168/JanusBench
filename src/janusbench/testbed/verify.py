"""Docker-free verification: run the three services locally and check every fault.

For each scenario, `rounds` times: healthy baseline -> inject -> load -> check the alert's
symptom (mirroring testbed/observability/alerts.yml thresholds) -> reset -> healthy again.
"""

from __future__ import annotations

import asyncio
import os
import re
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass

import httpx

from janusbench.contracts import Scenario
from janusbench.testbed.faults import PORTS, inject

LOAD_REQUESTS = 40
LOAD_RPS = 40.0
ERROR_RATE_THRESHOLD = 0.2
P99_THRESHOLD_S = 0.25
LEAK_THRESHOLD_MB = 100.0
LOG_RATE_THRESHOLD = 500.0


@dataclass
class Symptoms:
    error_rate: float
    p99_s: float
    leaked_mb: float
    log_rate: float


def alert_name(scenario: Scenario) -> str:
    m = re.search(r"\((\w+) firing\)", scenario.alert)
    if not m:
        raise ValueError(f"no alert name in {scenario.id}")
    return m.group(1)


def alert_fires(name: str, s: Symptoms) -> bool:
    return {
        "HighErrorRate": s.error_rate > ERROR_RATE_THRESHOLD,
        "HighLatency": s.p99_s > P99_THRESHOLD_S,
        "MemoryGrowth": s.leaked_mb > LEAK_THRESHOLD_MB,
        "LogVolumeHigh": s.log_rate > LOG_RATE_THRESHOLD,
    }[name]


def _metric(text: str, name: str, service: str) -> float:
    total = 0.0
    for line in text.splitlines():
        if line.startswith(name) and f'service="{service}"' in line:
            total += float(line.rsplit(" ", 1)[1])
    return total


async def _measure(client: httpx.AsyncClient) -> Symptoms:
    base = {s: f"http://127.0.0.1:{p}" for s, p in PORTS.items()}
    before = (await client.get(f"{base['frontend']}/metrics")).text
    start = time.perf_counter()

    async def one(i: int) -> tuple[int, float]:
        await asyncio.sleep(i / LOAD_RPS)  # steady arrival, not a cold burst
        t0 = time.perf_counter()
        try:
            r = await client.get(f"{base['frontend']}/work", timeout=15.0)
            return r.status_code, time.perf_counter() - t0
        except httpx.HTTPError:
            return 599, time.perf_counter() - t0

    results = await asyncio.gather(*(one(i) for i in range(LOAD_REQUESTS)))
    elapsed = time.perf_counter() - start
    after = (await client.get(f"{base['frontend']}/metrics")).text
    orders = (await client.get(f"{base['orders']}/metrics")).text
    lat = sorted(d for _, d in results)
    errors = sum(1 for c, _ in results if c >= 500)
    log_delta = _metric(after, "log_lines_total", "frontend") - _metric(
        before, "log_lines_total", "frontend"
    )
    return Symptoms(
        error_rate=errors / len(results),
        p99_s=lat[min(len(lat) - 1, int(0.99 * len(lat)))],
        leaked_mb=_metric(orders, "process_leaked_memory_mb", "orders"),
        log_rate=log_delta / elapsed,
    )


async def _reset(client: httpx.AsyncClient) -> None:
    for p in PORTS.values():
        await client.post(f"http://127.0.0.1:{p}/admin/reset", timeout=30.0)


async def verify(scenarios: list[Scenario], rounds: int = 3) -> dict[str, list[bool]]:
    procs: list[subprocess.Popen[bytes]] = []
    env_base = dict(os.environ)
    for svc, port in PORTS.items():
        env = {
            **env_base,
            "SERVICE": svc,
            "ORDERS_URL": f"http://127.0.0.1:{PORTS['orders']}",
            "INVENTORY_URL": f"http://127.0.0.1:{PORTS['inventory']}",
        }
        procs.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "janusbench.testbed.app:app",
                    "--port",
                    str(port),
                    "--log-level",
                    "error",
                ],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )
    outcomes: dict[str, list[bool]] = {}
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            for _ in range(60):
                try:
                    for p in PORTS.values():
                        await client.get(f"http://127.0.0.1:{p}/healthz")
                    break
                except httpx.HTTPError:
                    await asyncio.sleep(0.5)
            for sc in scenarios:
                name = alert_name(sc)
                oks: list[bool] = []
                for _ in range(rounds):
                    await _reset(client)
                    healthy = not alert_fires(name, await _measure(client))
                    await _reset(client)
                    await asyncio.to_thread(inject, sc)
                    fired = alert_fires(name, await _measure(client))
                    await _reset(client)
                    recovered = not alert_fires(name, await _measure(client))
                    oks.append(healthy and fired and recovered)
                outcomes[sc.id] = oks
    finally:
        for pr in procs:
            pr.terminate()
    return outcomes


def summarize(outcomes: dict[str, list[bool]]) -> str:
    rows = [f"{k:18} {sum(v)}/{len(v)}" for k, v in outcomes.items()]
    rate = statistics.mean(all(v) for v in outcomes.values()) if outcomes else 0.0
    return "\n".join([*rows, f"fully reproducible: {rate:.0%}"])
