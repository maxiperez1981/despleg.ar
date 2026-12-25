"""Recorridos relacionales del mapa contextual."""

from .utils import pretty_text, safe_float


def _node_labels(s):
    return {n.get("id"): n.get("label", "?") for n in s.get("nodes", [])}


def _node_kind_bonus(node):
    kind = (node.get("node_type") or "").lower()
    if kind in {"recurso", "condicion", "proceso", "herramienta", "dato"}:
        return 0.12
    if kind in {"persona", "institucion", "organizacion"}:
        return 0.08
    return 0.0


def derive_relation_walks(s, max_paths=30, max_confluences=24):
    nodes = {n.get("id"): n for n in s.get("nodes", []) if n.get("id")}
    edges = []
    for c in s.get("connections", []):
        src = c.get("source_node_id")
        dst = c.get("target_node_id")
        if src in nodes and dst in nodes and src != dst:
            edges.append(c)
    outgoing = {}
    incoming = {}
    for c in edges:
        outgoing.setdefault(c.get("source_node_id"), []).append(c)
        incoming.setdefault(c.get("target_node_id"), []).append(c)

    def label(node_id):
        return pretty_text((nodes.get(node_id) or {}).get("label") or node_id)

    paths = []
    seen_paths = set()
    for first in edges:
        mid = first.get("target_node_id")
        for second in outgoing.get(mid, []):
            start = first.get("source_node_id")
            end = second.get("target_node_id")
            if not start or not end or start == end:
                continue
            key = (start, mid, end, first.get("relation_type"), second.get("relation_type"))
            if key in seen_paths:
                continue
            seen_paths.add(key)
            c1 = pretty_text((first.get("relation_type") or "se vincula con").replace("_", " "))
            c2 = pretty_text((second.get("relation_type") or "se vincula con").replace("_", " "))
            base = (safe_float(first.get("confidence"), 0.55) + safe_float(second.get("confidence"), 0.55)) / 2
            score = round(min(1.0, base + _node_kind_bonus(nodes.get(mid, {}))), 3)
            paths.append({
                "source_node_id": start,
                "target_node_id": end,
                "via_node_ids": [mid],
                "relation_chain": c1 + " / " + c2,
                "path_text": f"{label(start)} -> {c1} -> {label(mid)} -> {c2} -> {label(end)}",
                "score": score,
                "generated_by": "postgres_graph_walk",
            })
    paths.sort(key=lambda x: (-x["score"], x["path_text"]))

    confluences = []
    seen_conf = set()
    for meeting, incs in incoming.items():
        if len(incs) < 2:
            continue
        for i in range(len(incs)):
            for j in range(i + 1, len(incs)):
                a = incs[i].get("source_node_id")
                b = incs[j].get("source_node_id")
                if not a or not b or a == b:
                    continue
                key = tuple(sorted([a, b]) + [meeting])
                if key in seen_conf:
                    continue
                seen_conf.add(key)
                r1 = pretty_text((incs[i].get("relation_type") or "se vincula con").replace("_", " "))
                r2 = pretty_text((incs[j].get("relation_type") or "se vincula con").replace("_", " "))
                base = (safe_float(incs[i].get("confidence"), 0.55) + safe_float(incs[j].get("confidence"), 0.55)) / 2
                score = round(min(1.0, base + _node_kind_bonus(nodes.get(meeting, {}))), 3)
                confluences.append({
                    "node_a_id": a,
                    "node_b_id": b,
                    "meeting_node_id": meeting,
                    "description": f"{label(a)} ({r1}) y {label(b)} ({r2}) confluyen en {label(meeting)}.",
                    "score": score,
                    "generated_by": "postgres_graph_walk",
                })
    confluences.sort(key=lambda x: (-x["score"], x["description"]))
    return {"paths": paths[:max_paths], "confluences": confluences[:max_confluences]}

def context_graph_profile(s, derived=None):
    nodes = s.get("nodes", []) or []
    conns = s.get("connections", []) or []
    labels = _node_labels(s)
    degree = {}
    incoming = {}
    outgoing = {}
    for c in conns:
        src = c.get("source_node_id")
        dst = c.get("target_node_id")
        if not src or not dst:
            continue
        degree[src] = degree.get(src, 0) + 1
        degree[dst] = degree.get(dst, 0) + 1
        outgoing[src] = outgoing.get(src, 0) + 1
        incoming[dst] = incoming.get(dst, 0) + 1
    hubs = sorted(degree.items(), key=lambda kv: (-kv[1], labels.get(kv[0], kv[0])))[:8]
    node_types = {}
    for n in nodes:
        kind = n.get("node_type") or "sin_tipo"
        node_types[kind] = node_types.get(kind, 0) + 1
    derived = derived or derive_relation_walks(s)
    density = round((len(conns) / max(1, len(nodes))), 2)
    return {
        "node_count": len(nodes),
        "connection_count": len(conns),
        "path_count": len(derived.get("paths", [])),
        "confluence_count": len(derived.get("confluences", [])),
        "density": density,
        "node_types": node_types,
        "hubs": [
            {
                "node": pretty_text(labels.get(node_id, node_id)),
                "degree": count,
                "incoming": incoming.get(node_id, 0),
                "outgoing": outgoing.get(node_id, 0),
            }
            for node_id, count in hubs
        ],
    }
