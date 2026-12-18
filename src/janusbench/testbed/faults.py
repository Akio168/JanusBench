"""Inject and reset faults on running testbed services (host-published ports)."""

from __future__ import annotations

import httpx

from janusbench.contracts import Scenario

PORTS = {"frontend": 8001, "orders": 8002, "inventory": 8003}


def inject(scenario: Scenario, host: str = "127.0.0.1") -> None:
    for f in scenario.faults:
        r = httpx.post(
            f"http://{host}:{PORTS[f.service]}/admin/fault", json={"name": f.name}, timeout=30.0
        )
        r.raise_for_status()


def reset(host: str = "127.0.0.1") -> None:
    for port in PORTS.values():
        httpx.post(f"http://{host}:{port}/admin/reset", timeout=30.0).raise_for_status()
