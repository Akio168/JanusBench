"""Alertmanager webhook receiver: turns a firing alert into a headless agent run."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import BackgroundTasks, FastAPI
from pydantic import BaseModel, Field

from janusbench.contracts import Difficulty, FaultSpec, Scenario, Split


class Alert(BaseModel):
    status: str = "firing"
    labels: dict[str, str] = Field(default_factory=dict[str, str])
    annotations: dict[str, str] = Field(default_factory=dict[str, str])


class AlertPayload(BaseModel):
    alerts: list[Alert] = Field(default_factory=list[Alert])


def live_scenario(alert: Alert) -> Scenario:
    """Ad-hoc scenario for a live alert. Ground truth is unknown, so results are not scored."""
    name = alert.labels.get("alertname", "unknown")
    text = alert.annotations.get("summary") or f"{name} firing"
    return Scenario(
        id=f"live-{name}",
        title=text,
        difficulty=Difficulty.MEDIUM,
        split=Split.DEV,
        faults=[FaultSpec(service="unknown", name="unknown")],
        alert=f"{text} ({name} firing)",
        root_cause="unknown",
    )


def create_app(on_alert: Callable[[Scenario], Any]) -> FastAPI:
    app = FastAPI(title="janusbench-alert-receiver")

    @app.post("/alert")
    def receive(payload: AlertPayload, background: BackgroundTasks) -> dict[str, int]:
        firing = [a for a in payload.alerts if a.status == "firing"]
        for alert in firing:
            background.add_task(on_alert, live_scenario(alert))
        return {"accepted": len(firing)}

    return app
