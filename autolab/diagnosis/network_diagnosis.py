"""Network topology fault diagnosis (NET family, RQ2).

Deterministic graph analysis - no ML needed, fully explainable:
  * partition detection (isolated segments)
  * dead-device detection (degree-0 / flagged-down nodes)
  * gateway reachability (BFS from the gateway)
  * duplicate IP address detection (node attributes)
  * default-gateway misconfiguration detection (node attributes)
Each finding carries a severity, the localized element and a concrete fix,
mirroring how a lab instructor would trace faults. Renders a highlighted
figure for the report.
"""
from __future__ import annotations

from pathlib import Path

import networkx as nx


def diagnose_graph(G: nx.Graph, gateway: int | str | None = 0) -> dict:
    findings: list[dict] = []

    if gateway is not None and gateway not in G:
        gateway = next(iter(G.nodes), None)

    # 1) isolated nodes / dead devices
    for n in G.nodes:
        if G.degree(n) == 0:
            findings.append({
                "severity": "critical", "element": f"node {n}",
                "fault": "dead_node",
                "description": f"Device {n} has no active links (powered off or failed).",
                "fix": "Check power and device status; replace if failed."})

    # 2) partitions
    if G.number_of_nodes() > 1 and not nx.is_connected(G):
        comps = list(nx.connected_components(G))
        findings.append({
            "severity": "critical", "element": f"{len(comps)} segments",
            "fault": "isolated_subnet",
            "description": (f"Network is partitioned into {len(comps)} isolated "
                            f"segments: sizes {[len(c) for c in comps]}."),
            "fix": "Restore the backbone uplink(s) between the segments."})

    # 3) gateway reachability
    if gateway is not None:
        unreachable = set(G.nodes) - set(
            nx.single_source_shortest_path_length(G, gateway)) if gateway in G else set(G.nodes)
        unreachable.discard(gateway)
        if unreachable:
            findings.append({
                "severity": "critical",
                "element": f"nodes {sorted(unreachable)}",
                "fault": "cut_link",
                "description": (f"{len(unreachable)} device(s) cannot reach the "
                                f"gateway {gateway}: at least one link on every "
                                "path is down."),
                "fix": "Trace the path to the gateway and repair the down link(s)."})

    # 4) duplicate IP addresses
    seen_ip: dict[str, list] = {}
    for n, data in G.nodes(data=True):
        ip = data.get("ip")
        if ip:
            seen_ip.setdefault(str(ip), []).append(n)
    for ip, nodes in seen_ip.items():
        if len(nodes) > 1:
            findings.append({
                "severity": "major", "element": f"nodes {nodes}",
                "fault": "duplicate_address",
                "description": f"IP address {ip} is configured on {len(nodes)} devices.",
                "fix": "Re-address one of the conflicting devices."})

    # 5) gateway misconfiguration
    valid_gateways = {str(n) for n in G.nodes}
    for n, data in G.nodes(data=True):
        gw = data.get("gateway")
        if gw is not None and str(gw) not in valid_gateways:
            findings.append({
                "severity": "major", "element": f"node {n}",
                "fault": "wrong_gateway",
                "description": (f"Host {n} uses gateway '{gw}', which is not a "
                                "device on this topology."),
                "fix": f"Point host {n} at a real router (e.g. node {gateway})."})

    if not findings:
        findings.append({"severity": "info", "element": "-",
                         "fault": "none",
                         "description": "No structural faults detected.",
                         "fix": "-"})
    return {"n_nodes": G.number_of_nodes(), "n_edges": G.number_of_edges(),
            "gateway": gateway, "findings": findings}


def load_topology(path: str | Path) -> nx.Graph:
    path = Path(path)
    if path.suffix.lower() == ".graphml":
        return nx.read_graphml(path)
    # edge-list CSV: u,v (optionally with header)
    import csv
    G = nx.Graph()
    with path.open(encoding="utf-8") as fh:
        for row in csv.reader(fh):
            if not row or len(row) < 2:
                continue
            u, v = row[0].strip(), row[1].strip()
            if u.lower() == "u" and v.lower() == "v":
                continue  # header
            try:
                u = int(u)
                v = int(v)
            except ValueError:
                pass
            if row and row[0] and row[1]:
                G.add_edge(u, v)
    return G


def highlight_image(G: nx.Graph, diag: dict, out_path: str | Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pos = nx.spring_layout(G, seed=7)
    fig, ax = plt.subplots(figsize=(6.5, 5.2), constrained_layout=True)
    gateway = diag.get("gateway")
    colors = []
    fault_nodes = set()
    for f in diag["findings"]:
        el = str(f["element"])
        for tok in el.replace("nodes", "").replace("node", "").split():
            tok = tok.strip("[](),")
            if tok in {str(n) for n in G.nodes}:
                fault_nodes.add(tok)
    for n in G.nodes:
        if n == gateway:
            colors.append("#2e7d32")
        elif str(n) in fault_nodes:
            colors.append("#c62828")
        else:
            colors.append("#4472c4")
    nx.draw_networkx_edges(G, pos, ax=ax, edge_color="#666666", width=1.6)
    nx.draw_networkx_nodes(G, pos, ax=ax, node_color=colors,
                           edgecolors="black", node_size=520)
    labels = {n: f"{n}\n{G.nodes[n].get('ip', '')}".strip() for n in G.nodes}
    nx.draw_networkx_labels(G, pos, ax=ax, labels=labels, font_size=8)
    faults = ", ".join(sorted({f["fault"] for f in diag["findings"]}))
    ax.set_title(f"Diagnosis: {faults} (red = fault, green = gateway)")
    ax.axis("off")
    fig.savefig(out_path, dpi=140)
    plt.close(fig)
    return out_path


def findings_markdown(diag: dict) -> str:
    lines = [f"**Topology**: {diag['n_nodes']} nodes, {diag['n_edges']} links, "
             f"gateway = {diag['gateway']}", "",
             "| Severity | Fault | Element | Description | Fix |",
             "|---|---|---|---|---|"]
    for f in diag["findings"]:
        lines.append(f"| {f['severity']} | {f['fault']} | {f['element']} | "
                     f"{f['description']} | {f['fix']} |")
    return "\n".join(lines)
