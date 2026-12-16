"""Reference solution for the voltage_divider demo task (DO NOT show students)."""


def voltage_divider(vin, r1, r2):
    """Output voltage of a series voltage divider across r2."""
    return vin * r2 / (r1 + r2)
