"""The reference node script must stay in step with what the API accepts."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

NODE_PATH = Path(__file__).resolve().parents[2] / "probe-node" / "node.py"


@pytest.fixture
def node_module():
    spec = importlib.util.spec_from_file_location("probe_node_script", NODE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_measure_summarises_replies_and_loss(node_module, monkeypatch) -> None:
    replies = iter([10.0, 12.0, None, 14.0, 11.0])
    monkeypatch.setattr(node_module, "ping_once", lambda host: next(replies))

    result = node_module.measure("192.168.1.20")

    assert result["rtt_ms"] == 11.5
    assert result["loss_ratio"] == pytest.approx(0.2)
    assert result["rtt_jitter_ms"] > 0


def test_total_loss_reports_no_latency(node_module, monkeypatch) -> None:
    monkeypatch.setattr(node_module, "ping_once", lambda host: None)

    assert node_module.measure("192.168.1.20") == {
        "rtt_ms": None,
        "rtt_jitter_ms": None,
        "loss_ratio": 1.0,
    }


@pytest.mark.asyncio
async def test_a_batch_in_the_scripts_shape_is_accepted(
    node_module, api_client, anonymous_api_client, monkeypatch
) -> None:
    from tests.test_probe_nodes import register

    node = await register(api_client)
    await api_client.post(
        "/api/v1/snapshots",
        json={
            "schema_version": "1.0",
            "idempotency_key": "router-1",
            "captured_at": "2026-01-01T00:00:00Z",
            "source": {"source_key": "router-x", "name": "r", "kind": "router_ui_visible"},
            "clients": [{"mac": "AA-BB-CC-DD-EE-FF", "ip": "192.168.1.20"}],
        },
    )
    monkeypatch.setattr(node_module, "ping_once", lambda host: 8.0)
    targets = (
        await anonymous_api_client.get(
            "/api/v1/probe-nodes/targets", headers={"X-Probe-Key": node["key"]}
        )
    ).json()["targets"]
    clients = [
        {"mac": t["mac"], "ip": t["ip"], **node_module.measure(t["ip"])} for t in targets
    ]
    payload = {
        "schema_version": node_module.SCHEMA_VERSION,
        "idempotency_key": "node-round-1",
        "captured_at": "2020-01-01T00:00:00+00:00",
        "source": {"source_key": node["source_key"], "name": "Probe node", "kind": "remote_probe"},
        "clients": clients,
    }

    response = await anonymous_api_client.post(
        "/api/v1/snapshots", json=payload, headers={"X-Probe-Key": node["key"]}
    )

    assert response.status_code == 201, response.text
    assert response.json()["observation_count"] == 1
