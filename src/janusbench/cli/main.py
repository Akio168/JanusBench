"""janusbench CLI: testbed lifecycle and fault injection."""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
from pathlib import Path

import typer
import yaml

from janusbench.agents.claude_sdk import ClaudeSDKAdapter
from janusbench.contracts import Budget, Scenario
from janusbench.testbed.faults import DATA_DIR, DEPLOYS_PATH, inject, reset
from janusbench.testbed.verify import summarize, summarize_stack, verify, verify_stack

app = typer.Typer(help="JanusBench: control plane and benchmark for production AI agents.")
testbed = typer.Typer(help="Manage the demo services and observability stack.")
fault = typer.Typer(help="List, inject and reset faults.")
app.add_typer(testbed, name="testbed")
app.add_typer(fault, name="fault")

ROOT = Path(__file__).resolve().parents[3]
COMPOSE = ROOT / "testbed" / "compose.yml"


def load_scenarios(directory: Path | None = None) -> dict[str, Scenario]:
    directory = directory or ROOT / "bench" / "scenarios"
    out: dict[str, Scenario] = {}
    for path in sorted(directory.glob("*.yaml")):
        s = Scenario.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        out[s.id] = s
    return out


def _run(cmd: list[str]) -> None:
    try:
        subprocess.run(cmd, check=True)
    except FileNotFoundError:
        typer.echo(f"command not found: {cmd[0]} (is it installed?)", err=True)
        raise typer.Exit(1) from None


@testbed.command("up")
def testbed_up() -> None:
    """Start services and observability stack (requires Docker)."""
    _run(["docker", "compose", "-f", str(COMPOSE), "up", "-d", "--build"])


@testbed.command("down")
def testbed_down() -> None:
    """Stop and remove the testbed."""
    _run(["docker", "compose", "-f", str(COMPOSE), "down", "-v"])


@fault.command("list")
def fault_list() -> None:
    """List available fault scenarios."""
    for s in load_scenarios().values():
        typer.echo(f"{s.id:18} {s.difficulty:7} {s.split:9} {s.title}")


@fault.command("inject")
def fault_inject(scenario_id: str) -> None:
    """Inject a scenario's fault into the running testbed."""
    scenarios = load_scenarios()
    if scenario_id not in scenarios:
        typer.echo(f"unknown scenario: {scenario_id}", err=True)
        raise typer.Exit(1)
    inject(scenarios[scenario_id])


@fault.command("verify")
def fault_verify(rounds: int = 3, stack: bool = False) -> None:
    """Check every fault fires its alert and resets (local processes, or --stack for Docker)."""
    if stack:
        results = verify_stack(list(load_scenarios().values()), rounds=rounds)
        typer.echo(summarize_stack(results))
        if not all(r.ok for r in results):
            raise typer.Exit(1)
        return
    outcomes = asyncio.run(verify(list(load_scenarios().values()), rounds))
    typer.echo(summarize(outcomes))
    if not all(all(v) for v in outcomes.values()):
        raise typer.Exit(1)


@fault.command("reset")
def fault_reset() -> None:
    """Restore a healthy system."""
    reset()


def _adapter(model: str) -> ClaudeSDKAdapter:
    labels = sorted({s.root_cause for s in load_scenarios().values()})
    return ClaudeSDKAdapter(model=model, labels=labels)


@app.command("run")
def run_scenario(
    scenario_id: str = typer.Option(..., "--scenario"),
    model: str = typer.Option("claude-sonnet-5-5", envvar="JANUSBENCH_MODEL"),
    mcp_url: str = typer.Option("http://127.0.0.1:8100/mcp", envvar="JANUSBENCH_MCP_URL"),
    max_cost_usd: float = 1.0,
) -> None:
    """Diagnose a scenario with the agent and print the RunResult as JSON."""
    scenarios = load_scenarios()
    if scenario_id not in scenarios:
        typer.echo(f"unknown scenario: {scenario_id}", err=True)
        raise typer.Exit(1)
    result = _adapter(model).run(scenarios[scenario_id], mcp_url, Budget(max_cost_usd=max_cost_usd))
    typer.echo(result.model_dump_json(indent=2))


@app.command("run-all")
def run_all(
    model: str = typer.Option("claude-sonnet-5-5", envvar="JANUSBENCH_MODEL"),
    mcp_url: str = typer.Option("http://127.0.0.1:8100/mcp", envvar="JANUSBENCH_MCP_URL"),
    max_cost_usd: float = 1.0,
    settle_s: float = 45.0,
    out_dir: Path = Path("results"),
) -> None:
    """Inject each scenario in turn against the running testbed and run the agent once."""
    out_dir.mkdir(parents=True, exist_ok=True)
    adapter = _adapter(model)
    total = 0.0
    for sc in load_scenarios().values():
        reset()
        inject(sc)
        time.sleep(settle_s)  # let the alert and symptoms develop
        result = adapter.run(sc, mcp_url, Budget(max_cost_usd=max_cost_usd))
        reset()
        (out_dir / f"{sc.id}.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")
        total += result.cost_usd
        typer.echo(
            f"{sc.id:18} {sc.difficulty:7} {result.outcome:18} calls={result.tool_calls:2} "
            f"${result.cost_usd:.3f} {result.duration_s:.0f}s"
        )
    typer.echo(f"total cost: ${total:.2f}")


@app.command("mcp-serve")
def mcp_serve(
    prometheus_url: str = typer.Option("http://127.0.0.1:9090", envvar="PROMETHEUS_URL"),
    loki_url: str = typer.Option("http://127.0.0.1:3100", envvar="LOKI_URL"),
    port: int = 8100,
    host: str = "127.0.0.1",
) -> None:
    """Serve the read-only observability tools over MCP (streamable HTTP at /mcp)."""
    from janusbench.mcp_servers.observability import build_server

    server = build_server(prometheus_url, loki_url, DEPLOYS_PATH, DATA_DIR / "postmortems")
    server.run(transport="http", host=host, port=port)


@app.command("gateway-serve")
def gateway_serve(
    backend_url: str = typer.Option("http://127.0.0.1:8100/mcp", envvar="JANUSBENCH_BACKEND_URL"),
    policy: Path = Path("configs/policy.default.yaml"),
    audit_db: Path | None = None,
    injection: str = typer.Option(
        "block", envvar="JANUSBENCH_INJECTION", help="off | flag | block"
    ),
    port: int = 8200,
    host: str = "127.0.0.1",
) -> None:
    """Serve the policy-enforcing gateway in front of the observability MCP server."""
    from janusbench.gateway.audit import AuditLog
    from janusbench.gateway.policy import PolicyEngine, load_rules
    from janusbench.gateway.server import InjectionMode, build_gateway

    proxy, _ = build_gateway(
        backend_url,
        "observability",
        PolicyEngine(load_rules(policy)),
        AuditLog(audit_db or Path(os.environ.get("JANUSBENCH_AUDIT_DB", DATA_DIR / "audit.db"))),
        injection=InjectionMode(injection),
    )
    proxy.run(transport="http", host=host, port=port)


@app.command("gateway-bench")
def gateway_bench(
    direct_url: str = "http://127.0.0.1:8100/mcp",
    gateway_url: str = "http://127.0.0.1:8200/mcp",
    gateway_admin: str = "http://127.0.0.1:8200",
    n: int = 200,
) -> None:
    """Measure per-call latency overhead of the gateway vs. calling the tools directly."""
    from janusbench.gateway.bench import main as bench_main

    typer.echo(bench_main(direct_url, gateway_url, gateway_admin, n))


@app.command("alert-serve")
def alert_serve(
    model: str = typer.Option("claude-sonnet-5-5", envvar="JANUSBENCH_MODEL"),
    mcp_url: str = typer.Option("http://127.0.0.1:8100/mcp", envvar="JANUSBENCH_MCP_URL"),
    port: int = 9000,
) -> None:
    """Receive Alertmanager webhooks and run the agent headlessly on each firing alert."""
    import uvicorn

    from janusbench.alerts.receiver import create_app

    adapter = _adapter(model)

    def handle(scenario: Scenario) -> None:
        result = adapter.run(scenario, mcp_url, Budget())
        out = Path("results")
        out.mkdir(exist_ok=True)
        path = out / f"{scenario.id}-{result.run_id[:8]}.json"
        path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        typer.echo(f"alert run finished: {scenario.id} -> {path} ({result.outcome})", err=True)

    uvicorn.run(create_app(handle), host="127.0.0.1", port=port)


if __name__ == "__main__":
    app()
