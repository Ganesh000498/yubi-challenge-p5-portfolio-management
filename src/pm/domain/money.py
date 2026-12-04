"""Money and ratio primitives.

Conventions:
- Money is stored as integer paise (1 rupee = 100 paise). Never use float for money.
- Ratios use Decimal with explicit rounding (ROUND_HALF_UP) at defined quantization.
"""