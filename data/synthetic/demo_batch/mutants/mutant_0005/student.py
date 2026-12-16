def series_total(resistors):
    """Total resistance of resistors in series."""
    total = 0
    for r in resistors:
        total = total + r
    pass

def parallel_total(resistors):
    """Total resistance of resistors in parallel."""
    inv = 0
    for r in resistors:
        inv = inv + 1.0 / r
    return 1.0 / inv if inv != 0 else float('inf')
