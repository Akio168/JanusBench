"""Inject and reset faults on running testbed services (host-published ports)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

from janusbench.contracts import Scenario

PORTS = {"frontend": 8001, "orders": 8002, "inventory": 8003}


DATA_DIR = Path(os.environ.get("JANUSBENCH_DATA_DIR", Path(__file__).resolve().parents[3] / "data"))
DEPLOYS_PATH = DATA_DIR / "deploys.jsonl"


def record_deploy(service: str, version: str, note: str, path: Path = DEPLOYS_PATH) -> None:
    """Append a deploy/config event, read by the deploys MCP tool."""
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": time.time(), "service": service, "version": version, "note": note}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def inject(scenario: Scenario, host: str = "127.0.0.1", deploys_path: Path = DEPLOYS_PATH) -> None:
    for f in scenario.faults:
        r = httpx.post(
            f"http://{host}:{PORTS[f.service]}/admin/fault", json={"name": f.name}, timeout=30.0
        )
        r.raise_for_status()
        if f.name == "bad_deploy":
            record_deploy(f.service, "v2", "release v2 rolled out", deploys_path)
        if f.name == "bad_config":
            record_deploy(f.service, "config", "PAYMENT_TIMEOUT changed", deploys_path)


def reset(host: str = "127.0.0.1", deploys_path: Path = DEPLOYS_PATH) -> None:
    deploys_path.unlink(missing_ok=True)  # each scenario starts with a clean deploy history
    for port in PORTS.values():
        httpx.post(f"http://{host}:{port}/admin/reset", timeout=30.0).raise_for_status()
