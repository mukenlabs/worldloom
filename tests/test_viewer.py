"""Tests for the domain-agnostic WorldLoom WorldTrace v1 viewer package."""

from __future__ import annotations

from pathlib import Path

import pytest

from worldloom.viewer import (
    WorldTraceValidationError,
    export_viewer_bundle,
    reduce_world_trace,
    render_orbital_html,
    validate_world_trace,
)


def _sample_order_workflow_trace() -> dict:
    """Non-security business workflow fixture verifying WorldLoom viewer has zero domain lock-in."""
    return {
        "schemaVersion": "1.0",
        "traceId": "order-flow-42",
        "title": "Order Processing Workflow",
        "ordering": "recorded",
        "groups": [{"id": "ops", "label": "Operations", "position": [0, 0, 0]}],
        "nodes": [
            {"id": "client", "label": "Customer", "visual": {"mesh": "beacon"}},
            {
                "id": "orders",
                "groupId": "ops",
                "label": "Orders API",
                "kind": "service",
                "initialState": {"status": "unknown", "retries": 0},
                "visual": {"mesh": "building"},
            },
        ],
        "edges": [
            {"id": "req", "source": "client", "target": "orders", "kind": "request", "directed": True},
        ],
        "events": [
            {
                "id": "e1",
                "seq": 1,
                "lane": "customer",
                "kind": "request.started",
                "sourceId": "client",
                "targetId": "orders",
                "label": "Order submitted",
                "outcome": "pending",
                "updates": [{"entityType": "node", "entityId": "orders", "set": {"status": "degraded", "retries": 1}}],
            },
            {
                "id": "e2",
                "seq": 2,
                "lane": "operations",
                "kind": "request.completed",
                "targetId": "orders",
                "label": "Order accepted",
                "outcome": "success",
                "relations": [{"eventId": "e1", "kind": "responds_to", "confidence": "observed"}],
                "updates": [{"entityType": "node", "entityId": "orders", "set": {"status": "healthy"}, "unset": ["retries"]}],
            },
        ],
    }


def test_validate_and_reduce_order_workflow():
    trace = _sample_order_workflow_trace()
    validate_world_trace(trace)

    s0 = reduce_world_trace(trace, 0)
    assert s0["nodes"]["orders"] == {"status": "unknown", "retries": 0}

    s1 = reduce_world_trace(trace, 1)
    assert s1["nodes"]["orders"] == {"status": "degraded", "retries": 1}

    s2 = reduce_world_trace(trace, 2)
    assert s2["nodes"]["orders"] == {"status": "healthy"}
    assert "retries" not in s2["nodes"]["orders"]

    # Deterministic rewind produces identical state
    assert reduce_world_trace(trace, 1) == s1


def test_validation_rejects_bad_schema_and_dangling_refs():
    bad = _sample_order_workflow_trace()
    bad["schemaVersion"] = "2.0"
    with pytest.raises(WorldTraceValidationError, match="unsupported schemaVersion"):
        validate_world_trace(bad)

    bad_edge = _sample_order_workflow_trace()
    bad_edge["edges"].append({"id": "e-bad", "source": "client", "target": "missing"})
    with pytest.raises(WorldTraceValidationError, match="dangling endpoint"):
        validate_world_trace(bad_edge)


def test_render_and_export_viewer_bundle(tmp_path: Path):
    trace = _sample_order_workflow_trace()
    html = render_orbital_html(trace)
    assert "Order Processing Workflow" in html
    assert "createOrbitalViewer" in html

    files = export_viewer_bundle([trace], tmp_path / "bundle")
    assert any(p.name == "order-flow-42.html" for p in files)
    assert any(p.name == "order-flow-42.worldtrace.json" for p in files)
    assert any(p.name == "manifest.json" for p in files)
