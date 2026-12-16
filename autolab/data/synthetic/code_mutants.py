"""Mutation-based buggy-program generator (CODE family, RQ1/RQ3).

Starts from a bank of small, correct lab programs (with unit tests) and
applies semantic mutations via the AST. Each mutant is a realistic "student
bug" carrying ground truth (which mutation, what it breaks) and is verified
to fail at least one test before being emitted, so the CODE-grading and
bug-localisation components can be evaluated without any real student data
(RQ3 - always reported separately from your own data).
"""
from __future__ import annotations

import ast
import copy
import random
from pathlib import Path

# --------------------------------------------------------------------- #
# task bank: correct reference solutions + tests (extend with YOUR tasks)
# --------------------------------------------------------------------- #
TASK_BANK = {
    "voltage_divider": {
        "code": (
            "def voltage_divider(vin, r1, r2):\n"
            "    \"\"\"Output voltage of a series voltage divider.\"\"\"\n"
            "    return vin * r2 / (r1 + r2)\n"
        ),
        "tests": (
            "import unittest\n"
            "from student import voltage_divider\n\n"
            "class TestVDiv(unittest.TestCase):\n"
            "    def test_basic(self):\n"
            "        self.assertAlmostEqual(voltage_divider(12, 10000, 10000), 6.0)\n"
            "    def test_top_resistor(self):\n"
            "        self.assertAlmostEqual(voltage_divider(9, 8000, 1000), 1.0)\n"
            "    def test_zero(self):\n"
            "        self.assertAlmostEqual(voltage_divider(5, 1000, 0), 0.0)\n"
        ),
    },
    "fibonacci": {
        "code": (
            "def fib(n):\n"
            "    \"\"\"n-th Fibonacci number (fib(0)=0, fib(1)=1).\"\"\"\n"
            "    if n < 2:\n"
            "        return n\n"
            "    a, b = 0, 1\n"
            "    for _ in range(2, n + 1):\n"
            "        a, b = b, a + b\n"
            "    return b\n"
        ),
        "tests": (
            "import unittest\n"
            "from student import fib\n\n"
            "class TestFib(unittest.TestCase):\n"
            "    def test_base(self):\n"
            "        self.assertEqual(fib(0), 0)\n"
            "        self.assertEqual(fib(1), 1)\n"
            "    def test_small(self):\n"
            "        self.assertEqual(fib(6), 8)\n"
            "        self.assertEqual(fib(10), 55)\n"
        ),
    },
    "rc_time_constant": {
        "code": (
            "def tau(resistance, capacitance):\n"
            "    \"\"\"RC time constant in seconds.\"\"\"\n"
            "    return resistance * capacitance\n\n"
            "def charge_time(resistance, capacitance, tau_mult=5):\n"
            "    \"\"\"Time to (approximately) fully charge, ~5*tau.\"\"\"\n"
            "    return tau_mult * tau(resistance, capacitance)\n"
        ),
        "tests": (
            "import unittest\n"
            "from student import tau, charge_time\n\n"
            "class TestRC(unittest.TestCase):\n"
            "    def test_tau(self):\n"
            "        self.assertAlmostEqual(tau(10000, 100e-6), 1.0)\n"
            "    def test_charge(self):\n"
            "        self.assertAlmostEqual(charge_time(1000, 1e-3), 5.0)\n"
            "        self.assertAlmostEqual(charge_time(1000, 1e-3, 3), 3.0)\n"
        ),
    },
    "celsius_fahrenheit": {
        "code": (
            "def c_to_f(celsius):\n"
            "    \"\"\"Convert Celsius to Fahrenheit.\"\"\"\n"
            "    return celsius * 9.0 / 5.0 + 32.0\n"
        ),
        "tests": (
            "import unittest\n"
            "from student import c_to_f\n\n"
            "class TestConv(unittest.TestCase):\n"
            "    def test_freezing(self):\n"
            "        self.assertAlmostEqual(c_to_f(0), 32)\n"
            "    def test_boiling(self):\n"
            "        self.assertAlmostEqual(c_to_f(100), 212)\n"
            "    def test_negative(self):\n"
            "        self.assertAlmostEqual(c_to_f(-40), -40)\n"
        ),
    },
    "series_resistance": {
        "code": (
            "def series_total(resistors):\n"
            "    \"\"\"Total resistance of resistors in series.\"\"\"\n"
            "    total = 0\n"
            "    for r in resistors:\n"
            "        total = total + r\n"
            "    return total\n\n"
            "def parallel_total(resistors):\n"
            "    \"\"\"Total resistance of resistors in parallel.\"\"\"\n"
            "    inv = 0\n"
            "    for r in resistors:\n"
            "        inv = inv + 1.0 / r\n"
            "    return 1.0 / inv if inv != 0 else float('inf')\n"
        ),
        "tests": (
            "import unittest\n"
            "from student import series_total, parallel_total\n\n"
            "class TestRes(unittest.TestCase):\n"
            "    def test_series(self):\n"
            "        self.assertAlmostEqual(series_total([100, 220, 470]), 790)\n"
            "    def test_parallel_equal(self):\n"
            "        self.assertAlmostEqual(parallel_total([100, 100]), 50)\n"
            "    def test_parallel_one(self):\n"
            "        self.assertAlmostEqual(parallel_total([330]), 330)\n"
        ),
    },
}

MUTATION_INFO = {
    "swap_comparison": "A comparison operator is flipped (e.g. < becomes <=).",
    "wrong_constant": "A numeric literal is off by one from the specification.",
    "off_by_one": "A loop range bound is shifted by one.",
    "dropped_return": "A return statement is missing, so the function yields None.",
    "swapped_division": "Numerator and denominator are swapped in a division.",
}


# --------------------------------------------------------------------- #
# AST mutation transformers
# --------------------------------------------------------------------- #
class _CmpSwap(ast.NodeTransformer):
    SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
            ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}

    def visit_Compare(self, node):
        self.generic_visit(node)
        node.ops = [self.SWAP[type(op)]() if type(op) in self.SWAP else op
                    for op in node.ops]
        return node


class _WrongConst(ast.NodeTransformer):
    def visit_Constant(self, node):
        if (isinstance(node.value, (int, float)) and not isinstance(node.value, bool)
                and node.value not in (0, 1, 2)):
            node = copy.copy(node)
            node.value = node.value + 1
        return node


class _OffByOne(ast.NodeTransformer):
    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "range" and node.args:
            arg = node.args[-1]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, (int, float)) \
                    and not isinstance(arg.value, bool):
                node.args[-1] = ast.Constant(value=arg.value + 1)
        return node


class _DropReturn(ast.NodeTransformer):
    def __init__(self):
        self.dropped = False

    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        for i, stmt in enumerate(node.body):
            if isinstance(stmt, ast.Return) and not self.dropped:
                node.body[i] = ast.Pass()
                self.dropped = True
                break
        return node


class _DivSwap(ast.NodeTransformer):
    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Div):
            node.left, node.right = node.right, node.left
        return node


MUTATORS = {
    "swap_comparison": _CmpSwap,
    "wrong_constant": _WrongConst,
    "off_by_one": _OffByOne,
    "dropped_return": _DropReturn,
    "swapped_division": _DivSwap,
}


def make_mutant(task_id: str, mutation: str) -> dict | None:
    """Apply one mutation to one task. Returns None if the mutation produces
    identical code (nothing changed)."""
    if task_id not in TASK_BANK:
        raise ValueError(f"unknown task '{task_id}'; choose from {list(TASK_BANK)}")
    if mutation not in MUTATORS:
        raise ValueError(f"unknown mutation '{mutation}'; choose from {list(MUTATORS)}")
    src = TASK_BANK[task_id]["code"]
    tree = ast.parse(src)
    mutator = MUTATORS[mutation]()
    new_tree = mutator.visit(tree)
    ast.fix_missing_locations(new_tree)
    code = ast.unparse(new_tree) + "\n"
    if code.strip() == ast.unparse(ast.parse(src)).strip():
        return None  # mutation had no effect on this task
    return {
        "task_id": task_id,
        "mutation": mutation,
        "description": MUTATION_INFO[mutation],
        "code": code,
        "tests": TASK_BANK[task_id]["tests"],
        "reference": src,
    }


def verify_mutant_breaks_tests(mutant: dict, timeout: int = 10) -> bool:
    """True if the mutant FAILS at least one unit test (a real bug)."""
    from autolab.grading.code_grader import grade_code
    report = grade_code(mutant["code"], mutant["tests"], timeout=timeout)
    return report["total_tests"] > 0 and report["passed"] < report["total_tests"]


def generate_mutants(n: int, seed: int = 42, verify: bool = True) -> list[dict]:
    """Generate n verified mutants (skips no-op mutants and, when verify=True,
    mutants that still pass all tests)."""
    rng = random.Random(seed)
    combos = [(t, m) for t in TASK_BANK for m in MUTATORS]
    rng.shuffle(combos)
    out, i = [], 0
    while len(out) < n and i < len(combos) * 4:
        task_id, mutation = combos[i % len(combos)]
        i += 1
        m = make_mutant(task_id, mutation)
        if m is None:
            continue
        if verify:
            try:
                if not verify_mutant_breaks_tests(m):
                    continue
                m["verified_failing_test"] = True
            except Exception:
                m["verified_failing_test"] = None  # unknown (no runner here)
        out.append(m)
    return out


def save_mutants(mutants: list[dict], out_dir: str | Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, m in enumerate(mutants):
        d = out_dir / f"mutant_{i:04d}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "student.py").write_text(m["code"], encoding="utf-8")
        (d / "tests.py").write_text(m["tests"], encoding="utf-8")
        meta = {k: v for k, v in m.items() if k not in ("code", "tests")}
        (d / "meta.json").write_text(
            __import__("json").dumps(meta, indent=2), encoding="utf-8")
    return out_dir
