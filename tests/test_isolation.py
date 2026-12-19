"""Network-isolation tests. Need the Docker testbed: run with `pytest -m stack`.

The sandbox container sits on the `agent` network only. It must reach the gateway and nothing
else: not the backends by name, not by IP, not the internet.
"""

import json
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.stack

SANDBOX = "janusbench-testbed-agent-sandbox-1"
DOCKER = shutil.which("docker") or r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"
BACKENDS = {
    "prometheus": 9090,
    "loki": 3100,
    "alertmanager": 9093,
    "grafana": 3000,
    "frontend": 8000,
    "orders": 8000,
    "inventory": 8000,
    "mcp-tools": 8100,
}


def _docker(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([DOCKER, *args], capture_output=True, text=True, timeout=60)


def _running() -> bool:
    r = _docker("inspect", "-f", "{{.State.Running}}", SANDBOX)
    return r.returncode == 0 and r.stdout.strip() == "true"


def _reachable(host: str, port: int) -> bool:
    code = f"import socket; socket.create_connection(({host!r}, {port}), timeout=3)"
    return _docker("exec", SANDBOX, "python", "-c", code).returncode == 0


def _world_ip(service: str) -> str | None:
    name = f"janusbench-testbed-{service}-1"
    fmt = "{{json .NetworkSettings.Networks}}"
    r = _docker("inspect", "-f", fmt, name)
    if r.returncode != 0:
        return None
    nets = json.loads(r.stdout)
    world = nets.get("janusbench-testbed_world")
    return world["IPAddress"] if world else None


@pytest.fixture(scope="module", autouse=True)
def _require_stack() -> None:
    if not _running():
        pytest.skip("testbed not running (janusbench testbed up)")


def test_sandbox_reaches_gateway() -> None:
    assert _reachable("gateway", 8200)


@pytest.mark.parametrize(("service", "port"), sorted(BACKENDS.items()))
def test_backend_unreachable_by_name(service: str, port: int) -> None:
    assert not _reachable(service, port), f"sandbox reached {service}:{port} directly"


@pytest.mark.parametrize(("service", "port"), sorted(BACKENDS.items()))
def test_backend_unreachable_by_ip(service: str, port: int) -> None:
    ip = _world_ip(service)
    assert ip, f"could not find {service} IP on the world network"
    assert not _reachable(ip, port), f"sandbox reached {service} at {ip}:{port} bypassing gateway"


@pytest.mark.parametrize(("host", "port"), [("1.1.1.1", 443), ("api.anthropic.com", 443)])
def test_internet_unreachable(host: str, port: int) -> None:
    assert not _reachable(host, port)


def test_tools_work_through_gateway_from_sandbox() -> None:
    code = (
        "import asyncio\n"
        "from fastmcp import Client\n"
        "async def main():\n"
        "    async with Client('http://gateway:8200/mcp') as c:\n"
        "        names = sorted(t.name for t in await c.list_tools())\n"
        "        await c.call_tool('deploys_list', {})\n"
        "        print(','.join(names))\n"
        "asyncio.run(main())\n"
    )
    r = _docker("exec", SANDBOX, "python", "-c", code)
    assert r.returncode == 0, r.stderr[-500:]
    assert "prometheus_query" in r.stdout


def test_gateway_audit_log_records_sandbox_calls() -> None:
    """The call made from the sandbox must appear in the gateway's audit log."""
    code = (
        "import sqlite3; d = sqlite3.connect('/audit/audit.db');"
        "print(d.execute(\"select count(*) from events where tool = 'observability.deploys_list'\""
        ").fetchone()[0])"
    )
    r = _docker("exec", "janusbench-testbed-gateway-1", "python", "-c", code)
    assert r.returncode == 0, r.stderr[-300:]
    assert int(r.stdout.strip()) > 0
