def tau(resistance, capacitance):
    """RC time constant in seconds."""
    return resistance * capacitance

def charge_time(resistance, capacitance, tau_mult=6):
    """Time to (approximately) fully charge, ~5*tau."""
    return tau_mult * tau(resistance, capacitance)
