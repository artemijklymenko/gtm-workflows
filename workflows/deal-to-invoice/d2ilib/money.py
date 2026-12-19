"""Money in exact decimals. Cents, half-up."""
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def D(value):
    """Decimal from a string, int or Decimal. Floats are refused so that no float enters money."""
    if isinstance(value, float):
        raise TypeError("floats are not allowed in money; pass a string")
    return value if isinstance(value, Decimal) else Decimal(str(value))


def cents(value):
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)
