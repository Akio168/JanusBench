"""janusbench CLI: testbed lifecycle and fault injection."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import typer
import yaml

from janusbench.contracts import Scenario
from janusbench.testbed.faults import inject, reset
from janusbench.testbed.verify import summarize, verify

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
def fault_verify(rounds: int = 3) -> None:
    """Run services locally (no Docker) and check every fault fires its alert and resets."""
    outcomes = asyncio.run(verify(list(load_scenarios().values()), rounds))
    typer.echo(summarize(outcomes))
    if not all(all(v) for v in outcomes.values()):
        raise typer.Exit(1)


@fault.command("reset")
def fault_reset() -> None:
    """Restore a healthy system."""
    reset()


if __name__ == "__main__":
    app()
