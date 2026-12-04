"""Unit tests for integer-paise money and Decimal ratio rounding."""

from decimal import Decimal

import pytest

from pm.domain.money import apply_ratio, as_ratio, paise_to_rupees, rupees_to_paise


def test_rupees_to_paise_rounds_half_up() -> None:
    assert rupees_to_paise(Decimal("1.005")) == 101
    assert rupees_to_paise(Decimal("1.004")) == 100
    assert rupees_to_paise(Decimal("0.015")) == 2
    assert rupees_to_paise(Decimal("0.014")) == 1
    assert rupees_to_paise(0) == 0


def test_paise_to_rupees_is_exact() -> None:
    assert paise_to_rupees(101) == Decimal("1.01")
    assert paise_to_rupees(0) == Decimal("0")


def test_apply_ratio_rounds_to_whole_paise() -> None:
    assert apply_ratio(1000, Decimal("0.3333")) == 333
    assert apply_ratio(3, Decimal("0.5")) == 2  # 1.5 -> 2 (half up)
    assert apply_ratio(1, Decimal("0.5")) == 1  # 0.5 -> 1 (half up)
    assert apply_ratio(0, Decimal("0.9")) == 0


def test_as_ratio_quantizes_eight_dp() -> None:
    assert as_ratio(Decimal("0.123456789")) == Decimal("0.12345679")
    assert as_ratio("0.5") == Decimal("0.50000000")


def test_float_is_rejected_for_money_and_ratios() -> None:
    with pytest.raises(TypeError):
        rupees_to_paise(1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        apply_ratio(100, 0.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        as_ratio(0.1)  # type: ignore[arg-type]