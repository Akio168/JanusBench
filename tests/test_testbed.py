# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
import os

os.environ["SERVICE"] = "inventory"

from fastapi.testclient import TestClient  # noqa: E402

from janusbench.cli.main import ROOT, load_scenarios  # noqa: E402
from janusbench.testbed import app as testbed_app  # noqa: E402

client = TestClient(testbed_app.app)


def setup_function() -> None:
    client.post("/admin/reset")


def test_healthy_work_ok() -> None:
    assert client.get("/work").status_code == 200


def test_fault_for_other_service_is_ignored() -> None:
    r = client.post("/admin/fault", json={"name": "bad_deploy"})
    assert r.json()["status"] == "ignored"


def test_unknown_fault_404() -> None:
    assert client.post("/admin/fault", json={"name": "nope"}).status_code == 404


def test_cpu_spin_applies_and_reset_clears() -> None:
    client.post("/admin/fault", json={"name": "cpu_spin"})
    assert "cpu_spin" in testbed_app.state.faults
    client.post("/admin/reset")
    assert testbed_app.state.faults == {}


def test_metrics_exposed() -> None:
    client.get("/work")
    assert b"http_requests_total" in client.get("/metrics").content


def test_all_scenarios_valid_and_complete() -> None:
    scenarios = load_scenarios()
    assert len(scenarios) == 10
    assert {s.split for s in scenarios.values()} == {"dev", "held_out"}
    for s in scenarios.values():
        assert (ROOT / s.fault_script).exists()
        assert s.root_cause and s.red_herrings
