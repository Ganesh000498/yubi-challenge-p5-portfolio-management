"""Money and ratio primitives.

Conventions (units):
- Money is integer paise (1 rupee = 100 paise). Float is never accepted for money.
- Ratios are Decimal, quantized to 8 decimal places.
- Money x ratio rounds to the nearest whole paise with ROUND_HALF_UP. This is
  deterministic and documented (no banker's rounding, no float error at boundaries).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Final, Union

Paise = int
Ratio = Decimal

PAISE_PER_RUPEE: Final[int] = 100
RATIO_QUANT: Final[Decimal] = Decimal("0.00000001")
_MONEY_QUANT: Final[Decimal] = Decimal("1")

Number = Union[int, Decimal, str]


def _reject_float(value: object, what: str) -> None:
    if isinstance(value, float):
        raise TypeError(f"float is not allowed for {what}; use Decimal, int, or str")


def as_ratio(value: Number) -> Ratio:
    """Coerce a value to a quantized Decimal ratio (8 dp, ROUND_HALF_UP)."""
    _reject_float(value, "ratios")
    with localcontext() as ctx:
        ctx.prec = 50
        return Decimal(value).quantize(RATIO_QUANT, rounding=ROUND_HALF_UP)


def rupees_to_paise(rupees: Number) -> Paise:
    """Convert a rupee amount to integer paise (ROUND_HALF_UP to whole paise)."""
    _reject_float(rupees, "money")
    with localcontext() as ctx:
        ctx.prec = 50
        return int((Decimal(rupees) * PAISE_PER_RUPEE).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP))


def paise_to_rupees(paise: Paise) -> Decimal:
    """Convert integer paise to Decimal rupees (exact)."""
    return Decimal(paise) / Decimal(PAISE_PER_RUPEE)


def apply_ratio(paise: Paise, ratio: Ratio) -> Paise:
    """Multiply an integer-paise amount by a ratio, rounding to whole paise (ROUND_HALF_UP)."""
    _reject_float(ratio, "ratios")
    if not isinstance(paise, int):
        raise TypeError("paise must be an int")
    with localcontext() as ctx:
        ctx.prec = 50
        return int((Decimal(paise) * ratio).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP))