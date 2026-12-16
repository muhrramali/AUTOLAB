"""Synthetic generator tests (RQ3): circuits, topologies, code mutants."""
import json
from pathlib import Path

import pytest

from autolab.data.synthetic import circuits, code_mutants, topologies


@pytest.mark.parametrize("family", circuits.FAMILIES)
def test_every_family_generates_all_faults(tmp_path, family):
    for fault in circuits.FAMILY_FAULTS[family]:
        meta = circuits.generate_circuit(family, fault, seed=1,
                                         out_path=tmp_path / f"{family}_{fault}.png")
        assert Path(meta["image"]).exists()
        assert Path(meta["image"]).stat().st_size > 2000
        assert meta["fault"] == fault and meta["family"] == family
        assert meta["description"].startswith(f"[{family}]")
        assert meta["fix"]


def test_circuit_random_seed_reproducible(tmp_path):
    a = circuits.generate_circuit("random", "random", seed=99,
                                  out_path=tmp_path / "a.png")
    b = circuits.generate_circuit("random", "random", seed=99,
                                  out_path=tmp_path / "b.png")
    assert (a["family"], a["fault"]) == (b["family"], b["fault"])


def test_circuit_rejects_invalid(tmp_path):
    with pytest.raises(ValueError):
        circuits.generate_circuit("led", "reversed_diode", 1,
                                  out_path=tmp_path / "x.png")


@pytest.mark.parametrize("topo", topologies.FAMILIES)
def test_every_topology_generates(tmp_path, topo):
    for fault in ["cut_link", "dead_node", "isolated_subnet",
                  "duplicate_address", "wrong_gateway"]:
        meta = topologies.generate_topology(topo, fault, seed=3,
                                            out_path=tmp_path / f"{topo}_{fault}.png")
        assert Path(meta["image"]).exists()
        assert Path(meta["graphml"]).exists()
        assert meta["fault"] == fault


def test_topology_ground_truth_recoverable(tmp_path):
    meta = topologies.generate_topology("star", "cut_link", seed=5,
                                        out_path=tmp_path / "t.png")
    import networkx as nx
    G = nx.read_graphml(meta["graphml"])
    u, v = (int(x) for x in G.graph["fault_edge"].split(","))
    assert not G.has_edge(str(u), str(v)) and not G.has_edge(u, v)


def test_mutants_are_valid_python_and_differ():
    for task in code_mutants.TASK_BANK:
        for mutation in code_mutants.MUTATORS:
            m = code_mutants.make_mutant(task, mutation)
            if m is None:
                continue  # mutation has no effect on this task - allowed
            compile(m["code"], "<mutant>", "exec")  # syntax check
            assert m["code"].strip() != m["reference"].strip()


def test_mutants_actually_fail_tests():
    muts = code_mutants.generate_mutants(6, seed=7, verify=True)
    assert len(muts) >= 4
    for m in muts:
        assert m.get("verified_failing_test") is True


def test_save_mutants_layout(tmp_path):
    muts = code_mutants.generate_mutants(3, seed=11, verify=False)
    d = code_mutants.save_mutants(muts, tmp_path / "muts")
    assert (d / "mutant_0000" / "student.py").exists()
    meta = json.loads((d / "mutant_0000" / "meta.json").read_text())
    assert "mutation" in meta and "task_id" in meta
