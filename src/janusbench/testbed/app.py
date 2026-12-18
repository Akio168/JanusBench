"""One FastAPI app, three roles (frontend -> orders -> inventory) selected by SERVICE env.

Backends (DB pool, cache) are simulated in-process so faults are deterministic and the
whole testbed is testable without Docker. See ADR 0004.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

SERVICE = os.environ.get("SERVICE", "frontend")
UPSTREAMS = {
    "frontend": os.environ.get("ORDERS_URL", "http://orders:8000"),
    "orders": os.environ.get("INVENTORY_URL", "http://inventory:8000"),
}
POOL_SIZE = 10
BASE_LATENCY_S = 0.01

# fault -> the service it applies to
FAULT_TARGETS: dict[str, str] = {
    "db_pool": "orders",
    "slow_query": "inventory",
    "memory_leak": "orders",
    "bad_deploy": "frontend",
    "cache_down": "orders",
    "upstream_latency": "inventory",
    "bad_config": "orders",
    "cpu_spin": "inventory",
    "log_flood": "frontend",
    "retry_storm": "frontend",
}

logger = logging.getLogger(SERVICE)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_h)
    logger.setLevel(logging.INFO)


def log(level: str, msg: str, **fields: Any) -> None:
    line = json.dumps({"ts": time.time(), "service": SERVICE, "level": level, "msg": msg, **fields})
    LOG_LINES.labels(SERVICE).inc()
    logger.info(line)


REQUESTS = Counter("http_requests_total", "Requests", ["service", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds",
    "Latency",
    ["service"],
    buckets=(0.025, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 0.75, 1.0, 2.0, 5.0, 10.0),
)
LEAKED_MB = Gauge("process_leaked_memory_mb", "Leaked memory", ["service"])
LOG_LINES = Counter("log_lines_total", "Log lines emitted", ["service"])
POOL_IN_USE = Gauge("db_pool_in_use", "DB connections in use", ["service"])


class FaultRequest(BaseModel):
    name: str
    params: dict[str, Any] = Field(default_factory=dict[str, Any])


class State:
    def __init__(self) -> None:
        self.faults: dict[str, dict[str, Any]] = {}
        self.leak: list[bytes] = []
        self.pool = asyncio.Semaphore(POOL_SIZE)
        self.pool_size = POOL_SIZE

    def reset(self) -> None:
        self.faults.clear()
        self.leak.clear()
        self.pool = asyncio.Semaphore(POOL_SIZE)
        self.pool_size = POOL_SIZE
        LEAKED_MB.labels(SERVICE).set(0)
        POOL_IN_USE.labels(SERVICE).set(0)


state = State()
app = FastAPI(title=f"testbed-{SERVICE}")
http_client = httpx.AsyncClient(timeout=5.0)  # shared: per-request clients block the loop


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE}


@app.get("/version")
def version() -> dict[str, str]:
    return {"service": SERVICE, "version": "v2" if "bad_deploy" in state.faults else "v1"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/admin/fault")
def set_fault(req: FaultRequest) -> dict[str, str]:
    target = FAULT_TARGETS.get(req.name)
    if target is None:
        raise HTTPException(404, f"unknown fault {req.name}")
    if target != SERVICE:
        return {"status": "ignored", "reason": f"fault targets {target}"}
    state.faults[req.name] = req.params
    if req.name == "db_pool":
        state.pool_size = 1
        state.pool = asyncio.Semaphore(1)
    log("warn", "deploy event" if req.name == "bad_deploy" else "config changed", fault_hint=None)
    return {"status": "applied"}


@app.post("/admin/reset")
def reset() -> dict[str, str]:
    state.reset()
    return {"status": "reset"}


async def _db_query(duration: float) -> None:
    try:
        await asyncio.wait_for(state.pool.acquire(), timeout=0.3)
    except TimeoutError:
        log("error", "db connection pool timeout", pool_size=state.pool_size)
        raise HTTPException(503, "db pool exhausted") from None
    POOL_IN_USE.labels(SERVICE).inc()
    try:
        hold = 0.5 if "db_pool" in state.faults else duration
        await asyncio.sleep(hold)
    finally:
        state.pool.release()
        POOL_IN_USE.labels(SERVICE).dec()


async def _apply_faults() -> None:
    f = state.faults
    if "bad_config" in f:
        log("error", "invalid config: PAYMENT_TIMEOUT=0")
        raise HTTPException(500, "invalid config")
    if "bad_deploy" in f:
        log("error", "NullPointerException in CheckoutHandler (release v2)", version="v2")
        raise HTTPException(500, "checkout failed")
    if "slow_query" in f:
        log("warn", "slow query: SELECT * FROM stock WHERE sku IN (...)", duration_s=3.0)
        await asyncio.sleep(3.0)
    if "upstream_latency" in f:
        await asyncio.sleep(2.0)
    if "cpu_spin" in f:
        end = time.perf_counter() + 0.1
        while time.perf_counter() < end:
            pass
    if "memory_leak" in f:
        state.leak.append(bytes(5 * 1024 * 1024))
        LEAKED_MB.labels(SERVICE).set(len(state.leak) * 5)
    if "cache_down" in f:
        log("warn", "redis connection refused, falling back to db")
        await asyncio.sleep(0.8)
    if "log_flood" in f:
        for i in range(200):
            log("debug", "cart serialization trace", i=i)


@app.get("/work")
async def work() -> dict[str, str]:
    start = time.perf_counter()
    status = "200"
    try:
        if SERVICE in ("orders", "inventory"):
            await _db_query(BASE_LATENCY_S)
        await _apply_faults()
        upstream = UPSTREAMS.get(SERVICE)
        if upstream:
            attempts = 6 if "retry_storm" in state.faults else 1
            for attempt in range(attempts):
                r = await http_client.get(f"{upstream}/work")
                if r.status_code < 500:
                    break
                log("warn", "upstream error, retrying", attempt=attempt, status=r.status_code)
            else:
                raise HTTPException(502, "upstream failed")
        return {"status": "ok", "service": SERVICE}
    except HTTPException as e:
        status = str(e.status_code)
        raise
    finally:
        REQUESTS.labels(SERVICE, status).inc()
        LATENCY.labels(SERVICE).observe(time.perf_counter() - start)
