"""Diagnosis tests (RQ2): network, embedded, circuit checklist."""
from pathlib import Path

import networkx as nx

from autolab.diagnosis import circuit_diagnosis, embedded_diagnosis, network_diagnosis

DEMO = Path(__file__).resolve().parent.parent / "autolab" / "data" / "demo_tasks"


# ----------------------------- network -------------------------------- #
def test_diagnose_healthy_topology():
    G = nx.path_graph(5)  # connected bus
    diag = network_diagnosis.diagnose_graph(G, gateway=0)
    assert diag["findings"][0]["fault"] == "none"


def test_diagnose_cut_link():
    G = nx.path_graph(5)
    G.remove_edge(1, 2)
    diag = network_diagnosis.diagnose_graph(G, gateway=0)
    faults = {f["fault"] for f in diag["findings"]}
    assert "isolated_subnet" in faults
    unreachable = any("cannot reach the gateway" in f["description"]
                      for f in diag["findings"])
    assert unreachable


def test_diagnose_dead_node():
    G = nx.star_graph(4)
    G.add_node(99)  # isolated node
    diag = network_diagnosis.diagnose_graph(G, gateway=0)
    assert any(f["fault"] == "dead_node" and "99" in f["element"]
               for f in diag["findings"])


def test_diagnose_duplicate_ip():
    G = nx.path_graph(4)
    G.nodes[1]["ip"] = "10.0.0.5"
    G.nodes[2]["ip"] = "10.0.0.5"
    diag = network_diagnosis.diagnose_graph(G, gateway=0)
    assert any(f["fault"] == "duplicate_address" for f in diag["findings"])


def test_diagnose_wrong_gateway():
    G = nx.path_graph(3)
    G.nodes[2]["gateway"] = "192.0.2.77"
    diag = network_diagnosis.diagnose_graph(G, gateway=0)
    assert any(f["fault"] == "wrong_gateway" for f in diag["findings"])


def test_edge_list_loader(tmp_path):
    p = tmp_path / "edges.csv"
    p.write_text("u,v\n0,1\n1,2\n2,3\n")
    G = network_diagnosis.load_topology(p)
    assert G.number_of_edges() == 3 and G.number_of_nodes() == 4


def test_highlight_image(tmp_path):
    G = nx.path_graph(4)
    G.remove_edge(1, 2)
    diag = network_diagnosis.diagnose_graph(G, gateway=0)
    img = network_diagnosis.highlight_image(G, diag, tmp_path / "h.png")
    assert Path(img).exists() and Path(img).stat().st_size > 3000


# ----------------------------- embedded ------------------------------- #
def test_analyze_demo_sketch_finds_faults():
    code = (DEMO / "arduino" / "sample_sketch.ino").read_text()
    findings = embedded_diagnosis.analyze_ino(code)
    msgs = " ".join(f["message"] for f in findings)
    assert "pinMode" in msgs          # pin 9 without pinMode
    assert "delay(600)" in msgs or "blocks the board" in msgs
    assert "float" in msgs            # float equality


def test_analyze_clean_sketch():
    code = ("void setup() {\n  Serial.begin(9600);\n  pinMode(9, OUTPUT);\n}\n"
            "void loop() {\n  digitalWrite(9, HIGH);\n  delay(50);\n}\n")
    findings = embedded_diagnosis.analyze_ino(code)
    assert findings[0]["severity"] == "info"


def test_analyze_serial_log():
    log = (DEMO / "arduino" / "serial_log.csv").read_text()
    rep = embedded_diagnosis.analyze_serial_log(
        log, value_range=(0, 125), stuck_run=10, gap_ms=2000)
    msgs = " ".join(f["message"] for f in rep["findings"])
    assert rep["n_samples"] > 20
    assert "Non-finite" in msgs            # the nan row
    assert "outside expected range" in msgs  # the 150.0 spike
    assert "Sensor stuck" in msgs          # 16 identical 24.2 readings
    assert "Sampling gap" in msgs          # 4400 -> 9000 ms gap


# ----------------------------- circuit -------------------------------- #
def test_checklists_exist_for_all_families():
    from autolab.data.synthetic.circuits import FAMILIES
    for fam in FAMILIES:
        qs = circuit_diagnosis.guided_checklist(fam)
        assert len(qs) >= 4
    # fallback for unknown family
    assert len(circuit_diagnosis.guided_checklist("unknown")) >= 3


def test_evaluate_against_ground_truth():
    diag = {"suspected_faults": [
        {"question": "Is the diode pointing correctly?",
         "answer": "No, the diode is reversed."}]}
    r = circuit_diagnosis.evaluate_against_ground_truth(diag, "reversed_diode")
    assert r["correct"] is True
    r2 = circuit_diagnosis.evaluate_against_ground_truth(diag, "open_ground")
    assert r2["correct"] is False
