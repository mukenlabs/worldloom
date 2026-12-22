"""Strict validation for the domain-agnostic WorldTrace v1 JSON contract."""

from __future__ import annotations

import math
from typing import Any


VALID_ORDERINGS = {"recorded", "reconstructed", "synthetic"}
VALID_OUTCOMES = {"success", "failure", "unknown", "pending"}
VALID_TONES = {"info", "success", "warning", "danger", "neutral"}


class WorldTraceValidationError(ValueError):
    """Raised when a WorldTrace document violates the v1 schema contract."""


def _check_finite_vec3(pos: Any, ctx: str) -> None:
    if not isinstance(pos, (list, tuple)) or len(pos) != 3:
        raise WorldTraceValidationError(f"{ctx}: position must be a 3-element [x, y, z] list")
    for v in pos:
        if not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise WorldTraceValidationError(f"{ctx}: position coordinate {v!r} must be finite")


def validate_world_trace(trace: dict[str, Any]) -> dict[str, Any]:
    """Validate a WorldTrace v1 dict and return it unchanged if valid."""
    if not isinstance(trace, dict):
        raise WorldTraceValidationError("trace must be a JSON object")

    for req in ("schemaVersion", "traceId", "ordering", "groups", "nodes", "edges", "events"):
        if req not in trace:
            raise WorldTraceValidationError(f"missing required envelope field '{req}'")

    ver = str(trace["schemaVersion"])
    major = ver.split(".")[0]
    if major != "1":
        raise WorldTraceValidationError(f"unsupported schemaVersion '{ver}' (expected major version 1)")

    if not str(trace["traceId"]).strip():
        raise WorldTraceValidationError("traceId must be a non-empty string")

    ordering = str(trace["ordering"])
    if ordering not in VALID_ORDERINGS:
        raise WorldTraceValidationError(f"ordering '{ordering}' must be one of {sorted(VALID_ORDERINGS)}")

    group_ids: set[str] = set()
    for i, grp in enumerate(trace["groups"]):
        if not isinstance(grp, dict) or not str(grp.get("id", "")).strip():
            raise WorldTraceValidationError(f"groups[{i}]: missing non-empty 'id'")
        gid = str(grp["id"])
        if gid in group_ids:
            raise WorldTraceValidationError(f"duplicate group id '{gid}'")
        group_ids.add(gid)
        if "position" in grp and grp["position"] is not None:
            _check_finite_vec3(grp["position"], f"groups[{i}]")

    node_ids: set[str] = set()
    for i, node in enumerate(trace["nodes"]):
        if not isinstance(node, dict) or not str(node.get("id", "")).strip():
            raise WorldTraceValidationError(f"nodes[{i}]: missing non-empty 'id'")
        nid = str(node["id"])
        if nid in node_ids:
            raise WorldTraceValidationError(f"duplicate node id '{nid}'")
        node_ids.add(nid)
        gid = node.get("groupId")
        if gid is not None and str(gid) not in group_ids:
            raise WorldTraceValidationError(f"nodes[{i}] ('{nid}'): unknown groupId '{gid}'")
        if "position" in node and node["position"] is not None:
            _check_finite_vec3(node["position"], f"nodes[{i}]")

    edge_ids: set[str] = set()
    for i, edge in enumerate(trace["edges"]):
        if not isinstance(edge, dict) or not str(edge.get("id", "")).strip():
            raise WorldTraceValidationError(f"edges[{i}]: missing non-empty 'id'")
        eid = str(edge["id"])
        if eid in edge_ids:
            raise WorldTraceValidationError(f"duplicate edge id '{eid}'")
        edge_ids.add(eid)
        src, dst = str(edge.get("source", "")), str(edge.get("target", ""))
        if src not in node_ids or dst not in node_ids:
            raise WorldTraceValidationError(f"edges[{i}] ('{eid}'): dangling endpoint ({src!r} -> {dst!r})")

    event_ids: set[str] = set()
    prev_seq: int | None = None
    for i, ev in enumerate(trace["events"]):
        if not isinstance(ev, dict):
            raise WorldTraceValidationError(f"events[{i}]: must be an object")
        for req in ("id", "seq", "kind", "label"):
            if req not in ev:
                raise WorldTraceValidationError(f"events[{i}]: missing required field '{req}'")
        ev_id = str(ev["id"])
        if not ev_id.strip() or ev_id in event_ids:
            raise WorldTraceValidationError(f"events[{i}]: invalid or duplicate id '{ev_id}'")
        seq = ev["seq"]
        if not isinstance(seq, int) or isinstance(seq, bool):
            raise WorldTraceValidationError(f"events[{i}]: seq must be an integer")
        if prev_seq is not None and seq <= prev_seq:
            raise WorldTraceValidationError(f"events[{i}]: seq {seq} must be strictly greater than {prev_seq}")
        prev_seq = seq

        if "outcome" in ev and ev["outcome"] is not None and str(ev["outcome"]) not in VALID_OUTCOMES:
            raise WorldTraceValidationError(f"events[{i}]: invalid outcome '{ev['outcome']}'")
        for ep_key in ("sourceId", "targetId"):
            ep = ev.get(ep_key)
            if ep is not None and str(ep) not in node_ids:
                raise WorldTraceValidationError(f"events[{i}]: unknown {ep_key} '{ep}'")
        for rel in ev.get("relations") or []:
            ref_id = str(rel.get("eventId", ""))
            if ref_id not in event_ids:
                raise WorldTraceValidationError(f"events[{i}]: relation references unknown/future eventId '{ref_id}'")
        event_ids.add(ev_id)

    return trace
