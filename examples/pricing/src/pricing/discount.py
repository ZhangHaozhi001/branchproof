"""Demo target: a PR adds tiered discounts; existing tests only cover one tier."""


def discount_rate(subtotal: float, member: bool) -> float:
    if subtotal < 0:
        raise ValueError("subtotal must be non-negative")
    if subtotal >= 500:
        rate = 0.20
    elif subtotal >= 100:
        rate = 0.10
    elif subtotal >= 50:
        rate = 0.05
    else:
        rate = 0.0
    if member and subtotal >= 100:
        rate += 0.02
    return rate


def final_price(subtotal: float, member: bool = False) -> float:
    try:
        rate = discount_rate(subtotal, member)
    except ValueError:
        return 0.0
    return round(subtotal * (1 - rate), 2)
