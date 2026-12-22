"""Pure, deterministic state-patch reducer for WorldTrace v1 replays."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .schema import validate_world_trace


def reduce_world_trace(trace: dict[str, Any], cursor: int) -> dict[str, Any]:
    """Deterministically compute node/group state after applying the first `cursor` events.

    Applies `initialState` followed by each event's explicit `updates[].set` and `unset`
    patches strictly once in `seq` order. Seeking forward or backward to the same `cursor`
    is guaranteed to produce identical state.
    """
    validate_world_trace(trace)
    events = trace["events"]
    clamped = max(0, min(len(events), int(cursor)))

    nodes_state: dict[str, dict[str, Any]] = {}
    for node in trace["nodes"]:
        nid = str(node["id"])
        nodes_state[nid] = deepcopy(node.get("initialState") or {})

    groups_state: dict[str, dict[str, Any]] = {}
    for grp in trace["groups"]:
        gid = str(grp["id"])
        groups_state[gid] = deepcopy(grp.get("initialState") or {})

    for ev in events[:clamped]:
        for upd in ev.get("updates") or []:
            etype = str(upd.get("entityType") or "node")
            eid = str(upd.get("entityId") or "")
            target_map = nodes_state if etype == "node" else groups_state
            if eid not in target_map:
                continue
            state_obj = target_map[eid]
            for k, v in (upd.get("set") or {}).items():
                state_obj[k] = deepcopy(v)
            for k in upd.get("unset") or []:
                state_obj.pop(k, None)

    return {
        "traceId": trace["traceId"],
        "cursor": clamped,
        "totalEvents": len(events),
        "lastEvent": deepcopy(events[clamped - 1]) if clamped > 0 else None,
        "nodes": nodes_state,
        "groups": groups_state,
    }
