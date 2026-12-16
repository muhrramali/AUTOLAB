"""Synthetic faulted network topology generator (NET family, RQ2/RQ3).

Builds small campus-lab style topologies with networkx, injects one fault
from a fixed catalogue, renders a labelled figure with the fault highlighted,
and exports GraphML + adjacency so diagnosis code can be evaluated against
machine-readable ground truth.

Topologies: star, ring, mesh, tree, bus
Faults:     cut_link, dead_node, isolated_subnet, duplicate_address,
            wrong_gateway
"""
from __future__ import annotations

import random
from pathlib import Path

import networkx as nx

FAMILIES = ["star", "ring", "mesh", "tree", "bus"]

FAULTS = ["cut_link", "dead_node", "isolated_subnet", "duplicate_address",
          "wrong_gateway"]

FAULT_INFO = {
    "cut_link": ("A network link is down: the two devices it connects cannot "
                 "talk directly.",
                 "Re-crimp/replace the cable or re-enable the interface."),
    "dead_node": ("A device (switch/router/host) is powered off or failed: "
                  "all of its links are effectively down.",
                  "Check power then replace the failed device."),
    "isolated_subnet": ("A whole group of devices is cut off from the rest of "
                        "the network (backbone link(s) missing).",
                        "Restore the backbone uplink connecting the segment."),
    "duplicate_address": ("Two devices are configured with the same IP "
                          "address, causing intermittent conflicts.",
                          "Re-address one of the two hosts."),
    "wrong_gateway": ("A host points to a gateway address that is not a "
                      "router on its segment, so it cannot reach other "
                      "networks.",
                      "Correct the default-gateway setting."),
}


def _build(topology: str, rng: random.Random) -> nx.Graph:
    if topology == "star":
        return nx.star_graph(rng.randint(4, 6))
    if topology == "ring":
        return nx.cycle_graph(rng.randint(5, 7))
    if topology == "mesh":
        return nx.complete_graph(rng.randint(4, 5))
    if topology == "tree":
        return nx.balanced_tree(2, 2)
    if topology == "bus":
        return nx.path_graph(rng.randint(5, 7))
    raise ValueError(f"unknown topology '{topology}'")


def generate_topology(topology: str = "random", fault: str = "random",
                      seed: int | None = None,
                      out_path: str | Path | None = None) -> dict:
    rng = random.Random(seed)
    topology = rng.choice(FAMILIES) if topology in ("random", None) else topology
    fault = rng.choice(FAULTS) if fault in ("random", None) else fault
    G = _build(topology, rng)
    G = nx.convert_node_labels_to_integers(G)
    # node 0 acts as the gateway/router in every topology
    gateway = 0

    fault_element: str = ""
    if fault == "cut_link":
        edges = [e for e in G.edges if gateway not in e] or list(G.edges)
        u, v = rng.choice(edges)
        G.remove_edge(u, v)
        # GraphML only supports scalar attributes -> store as "u,v" string
        G.graph["fault_edge"] = f"{int(u)},{int(v)}"
        fault_element = f"edge {u}-{v}"
    elif fault == "dead_node":
        leaves = [n for n in G.nodes if n != gateway and G.degree(n) <= 2]
        node = rng.choice(leaves) if leaves else rng.choice(
            [n for n in G.nodes if n != gateway])
        G.graph["dead_node"] = int(node)
        fault_element = f"node {node}"
    elif fault == "isolated_subnet":
        # remove edges around a cut so >=2 nodes separate from the gateway
        removed = []
        if topology == "star":
            for u, v in list(G.edges)[1:3]:
                G.remove_edge(u, v)
                removed.append((int(u), int(v)))
        else:
            # cut the boundary edge of a low-degree tail so >=2 nodes separate
            nodes_sorted = sorted(G.nodes, key=lambda n: -G.degree(n))
            tail = nodes_sorted[-2:]
            for n in tail:
                for e in list(G.edges(n)):
                    G.remove_edge(*e)
                    removed.append((int(e[0]), int(e[1])))
                    break
        # GraphML-safe string encoding: "u,v;u2,v2"
        G.graph["removed_edges"] = ";".join(f"{a},{b}" for a, b in removed)
        fault_element = f"edges {removed}"
    elif fault == "duplicate_address":
        nodes = [n for n in G.nodes if n != gateway]
        a, b = rng.sample(nodes, 2) if len(nodes) >= 2 else (nodes[0], nodes[0])
        ip = "192.168.1.50"
        G.nodes[a]["ip"] = ip
        G.nodes[b]["ip"] = ip
        G.graph["duplicate_ip"] = ip
        fault_element = f"nodes {a},{b} share {ip}"
    elif fault == "wrong_gateway":
        nodes = [n for n in G.nodes if n != gateway]
        h = rng.choice(nodes)
        G.nodes[h]["gateway"] = "10.0.0.999"  # not any node on the segment
        G.graph["wrong_gateway_host"] = int(h)
        fault_element = f"host {h}"

    if out_path is None:
        from autolab import config
        out_path = (config.SYNTHETIC_DIR / "topologies" /
                    f"topo_{topology}_{fault}_{seed}.png")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    graphml_path = out_path.with_suffix(".graphml")
    nx.write_graphml(G, str(graphml_path))

    _render(G, gateway, fault, out_path)
    desc, fix = FAULT_INFO[fault]
    return {
        "image": str(out_path),
        "graphml": str(graphml_path),
        "topology": topology,
        "fault": fault,
        "fault_element": fault_element,
        "description": f"[{topology}] {desc}",
        "fix": fix,
        "seed": seed,
        "gateway": gateway,
    }


def _render(G: nx.Graph, gateway: int, fault: str, out_path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    pos = nx.spring_layout(G, seed=7)
    fig, ax = plt.subplots(figsize=(6.5, 5.2), constrained_layout=True)
    node_colors, node_edge = [], []
    dead = G.graph.get("dead_node")
    dup = G.graph.get("duplicate_ip")
    wg = G.graph.get("wrong_gateway_host")
    for n in G.nodes:
        if n == gateway:
            node_colors.append("#2e7d32")  # green gateway
        elif n == dead:
            node_colors.append("#9e9e9e")  # grey = dead
        elif (dup and G.nodes[n].get("ip") == dup) or n == wg:
            node_colors.append("#f9a825")  # amber = misconfigured
        else:
            node_colors.append("#4472c4")
    removed = []
    raw_removed = G.graph.get("removed_edges", "")
    if raw_removed:
        for pair in str(raw_removed).split(";"):
            if "," in pair:
                a, b = (int(x) for x in pair.split(","))
                removed.append((a, b))
    # draw removed edges as dashed red
    for u, v in removed:
        xs = [pos[u][0], pos[v][0]]
        ys = [pos[u][1], pos[v][1]]
        ax.plot(xs, ys, linestyle="--", color="red", lw=2, alpha=0.85)
    nx.draw_networkx_edges(G, pos, ax=ax, edge_color="#666666", width=1.6)
    if G.graph.get("fault_edge"):
        u, v = (int(x) for x in str(G.graph["fault_edge"]).split(","))
        if G.has_edge(u, v):
            G.remove_edge(u, v)
        ax.plot([pos[u][0], pos[v][0]], [pos[u][1], pos[v][1]],
                linestyle="--", color="red", lw=2, alpha=0.85)
    nx.draw_networkx_nodes(G, pos, ax=ax, node_color=node_colors,
                           edgecolors="black", node_size=520)
    labels = {n: f"{n}\n{G.nodes[n].get('ip', '')}".strip() for n in G.nodes}
    nx.draw_networkx_labels(G, pos, ax=ax, labels=labels, font_size=8)
    if dead is not None:
        ax.annotate("X", pos[dead], fontsize=18, color="red",
                    ha="center", va="center", weight="bold")
    ax.set_title(f"{fault.replace('_', ' ')} (green = gateway, red dashed = "
                 "down link, grey = dead, amber = misconfigured)")
    ax.axis("off")
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def generate_batch(n: int, seed: int, out_dir: str | Path) -> list[dict]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(n):
        out.append(generate_topology("random", "random", seed=seed + i,
                                     out_path=out_dir / f"topo_{i:04d}.png"))
    return out
