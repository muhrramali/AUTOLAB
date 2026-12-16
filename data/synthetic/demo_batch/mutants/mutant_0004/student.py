def tau(resistance, capacitance):
    """RC time constant in seconds."""
    pass

def charge_time(resistance, capacitance, tau_mult=5):
    """Time to (approximately) fully charge, ~5*tau."""
    return tau_mult * tau(resistance, capacitance)
