"""Synthetic faulty circuit generator (CIRC family, RQ2/RQ3).

Draws schematic diagrams with schemdraw (BSD licensed, zero-budget) and
injects one of a fixed catalogue of faults. Every sample carries machine-
readable ground truth (fault type, description, correct fix) so it can be
used to evaluate fault-diagnosis methods (RQ2) or to substitute for scarce
departmental data (RQ3 - always reported separately from your own data).

Families: led, divider, rc_filter, rectifier
Faults:  open_resistor, shorted_resistor, wrong_resistor_value, reversed_diode,
         reversed_led, shorted_capacitor, open_capacitor, wrong_capacitor_polarity,
         missing_switch, open_ground
"""
from __future__ import annotations

import random
from pathlib import Path

import schemdraw
import schemdraw.elements as elm

FAMILIES = ["led", "divider", "rc_filter", "rectifier"]

FAULTS = [
    "open_resistor", "shorted_resistor", "wrong_resistor_value",
    "reversed_diode", "reversed_led", "shorted_capacitor",
    "open_capacitor", "wrong_capacitor_polarity", "missing_switch",
    "open_ground",
]

# which faults make sense in which family
FAMILY_FAULTS = {
    "led": ["open_resistor", "shorted_resistor", "wrong_resistor_value",
            "reversed_led", "missing_switch", "open_ground"],
    "divider": ["open_resistor", "shorted_resistor", "wrong_resistor_value",
                "open_ground"],
    "rc_filter": ["open_resistor", "shorted_resistor",
                  "wrong_resistor_value", "shorted_capacitor",
                  "open_capacitor", "wrong_capacitor_polarity",
                  "open_ground"],
    "rectifier": ["reversed_diode", "shorted_capacitor", "open_capacitor",
                  "open_resistor", "open_ground"],
}

FAULT_INFO = {
    "open_resistor": ("A resistor is broken: the path is interrupted and no "
                      "current can flow through it.",
                      "Replace the open resistor (check continuity with a "
                      "multimeter)."),
    "shorted_resistor": ("A resistor is short-circuited: it behaves like a "
                         "plain wire, so current is unlimited on that branch.",
                         "Remove the short and reinstall the correct "
                         "resistor value."),
    "wrong_resistor_value": ("The installed resistor value does not match the "
                             "design specification, shifting operating point "
                             "and voltages.",
                             "Replace with the specified resistance."),
    "reversed_diode": ("The diode is installed backwards: it blocks current "
                       "in the intended direction and conducts in the wrong "
                       "one.",
                       "Reinstall the diode with correct polarity."),
    "reversed_led": ("The LED is installed backwards, so it cannot light.",
                     "Flip the LED (long leg to the resistor side)."),
    "shorted_capacitor": ("The capacitor behaves like a wire: no filtering or "
                          "charge storage, DC path where there should be "
                          "none.",
                          "Replace the shorted capacitor."),
    "open_capacitor": ("The capacitor path is broken: the branch is "
                       "effectively absent.",
                       "Replace the open capacitor."),
    "wrong_capacitor_polarity": ("An electrolytic capacitor is installed with "
                                 "reversed polarity; it will not filter "
                                 "correctly and may be damaged.",
                                 "Reinstall the electrolytic capacitor with "
                                 "correct polarity."),
    "missing_switch": ("The switch is absent/bypassed by a wire: the circuit "
                       "is always on and cannot be controlled.",
                       "Install the switch in series."),
    "open_ground": ("The ground return connection is broken: no return path "
                    "for current, nothing works.",
                    "Reconnect the ground node."),
}


def _res(d, label, fault, value):
    """Draw a resistor, possibly faulted."""
    if fault == "open_resistor":
        d += elm.Gap().right().label(f"{label} ({value}) OPEN",
                                     loc="bottom", color="red")
    elif fault == "shorted_resistor":
        d += elm.Line().right().label(f"{label} SHORTED",
                                      loc="bottom", color="red")
    elif fault == "wrong_resistor_value":
        wrong = {"220": "330", "1k": "10k", "10k": "1k", "4.7k": "470"}.get(value, "1M")
        d += elm.Resistor().right().label(f"{label} {wrong}\n(SPEC {value})",
                                          loc="bottom", color="red")
    else:
        d += elm.Resistor().right().label(f"{label} {value}")


def _cap(d, label, value, fault, orient="down"):
    if fault == "shorted_capacitor":
        d += elm.Line(  # type: ignore[arg-type]
        ).down().label(f"{label} SHORTED", loc="bottom", color="red")
    elif fault == "open_capacitor":
        d += elm.Gap().down().label(f"{label} OPEN", loc="bottom", color="red")
    elif fault == "wrong_capacitor_polarity":
        d += elm.Capacitor2(  # type: ignore[arg-type]
        ).down().label(f"{label} {value}\nPOLARITY REVERSED",
                       loc="bottom", color="red")
    else:
        d += elm.Capacitor().down().label(f"{label} {value}")


def _draw_led(d, fault, rng):
    d += (V := elm.SourceV().up().label("5 V"))
    if fault == "missing_switch":
        d += elm.Line().right().label("S1 MISSING\n(wire bridge)",
                                      loc="bottom", color="red")
    else:
        d += elm.Switch().right().label("S1")
    _res(d, "R1", fault, "220")
    if fault == "reversed_led":
        d += elm.LED().reverse().down().label("D1 REVERSED",
                                              loc="bottom", color="red")
    else:
        d += elm.LED().down().label("D1")
    d += elm.Line().left().tox(V.start)
    if fault == "open_ground":
        d += elm.Dot(open=True).label("GND OPEN", loc="right", color="red")
    else:
        d += elm.Ground()


def _draw_divider(d, fault, rng):
    d += (V := elm.SourceV().up().label("12 V"))
    _res(d, "R1", fault, "10k")
    d += (tap := elm.Dot())
    _res(d, "R2", fault, "10k")
    d += elm.Line().left().tox(V.start)
    if fault == "open_ground":
        d += elm.Dot(open=True).label("GND OPEN", loc="right", color="red")
    else:
        d += elm.Ground()
    d += elm.Line().right().at(tap.center).length(0.6)
    d += elm.Dot(open=True).label("Vout", loc="right")


def _draw_rc(d, fault, rng):
    d += (V := elm.SourceV().up().label("9 V"))
    _res(d, "R1", fault, "4.7k")
    d += (tap := elm.Dot())
    _cap(d, "C1", "100u", fault)
    d += elm.Line().left().tox(V.start)
    if fault == "open_ground":
        d += elm.Dot(open=True).label("GND OPEN", loc="right", color="red")
    else:
        d += elm.Ground()
    d += elm.Line().right().at(tap.center).length(0.6)
    d += elm.Dot(open=True).label("Vout", loc="right")


def _draw_rectifier(d, fault, rng):
    d += (V := elm.SourceSin().up().label("9 V\nAC"))
    if fault == "reversed_diode":
        d += elm.Diode().reverse().right().label("D1 REVERSED",
                                                 loc="bottom", color="red")
    else:
        d += elm.Diode().right().label("D1")
    d += (tap := elm.Dot())
    _cap(d, "C1", "470u", fault)
    d += elm.Line().left().tox(V.start)
    if fault == "open_ground":
        d += elm.Dot(open=True).label("GND OPEN", loc="right", color="red")
    else:
        d += elm.Ground()
    d += elm.Line().right().at(tap.center).length(0.6)
    d += elm.Resistor().down().label("RL 1k")
    d += elm.Line().left().tox(V.start)


_DRAWERS = {"led": _draw_led, "divider": _draw_divider,
            "rc_filter": _draw_rc, "rectifier": _draw_rectifier}


def generate_circuit(family: str = "random", fault: str = "random",
                     seed: int | None = None,
                     out_path: str | Path | None = None) -> dict:
    """Draw one (possibly faulty) circuit. Returns metadata with ground truth."""
    rng = random.Random(seed)
    family = rng.choice(FAMILIES) if family in ("random", None) else family
    if family not in _DRAWERS:
        raise ValueError(f"unknown family '{family}'; choose from {FAMILIES}")
    fault = (rng.choice(FAMILY_FAULTS[family])
             if fault in ("random", None) else fault)
    if fault not in FAMILY_FAULTS[family]:
        raise ValueError(f"fault '{fault}' not valid for family '{family}'; "
                         f"valid: {FAMILY_FAULTS[family]}")

    d = schemdraw.Drawing(show=False)
    _DRAWERS[family](d, fault, rng)

    if out_path is None:
        from autolab import config
        out_path = config.SYNTHETIC_DIR / "circuits" / f"circuit_{family}_{fault}_{seed}.png"
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(out_path), dpi=140)

    desc, fix = FAULT_INFO[fault]
    return {
        "image": str(out_path),
        "family": family,
        "fault": fault,
        "description": f"[{family}] {desc}",
        "fix": fix,
        "seed": seed,
    }


def generate_batch(n: int, seed: int, out_dir: str | Path) -> list[dict]:
    """Generate n random samples (families and faults sampled uniformly)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    samples = []
    for i in range(n):
        s = generate_circuit("random", "random", seed=seed + i,
                             out_path=out_dir / f"circuit_{i:04d}.png")
        samples.append(s)
    return samples
