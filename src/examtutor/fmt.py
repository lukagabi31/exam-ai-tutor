"""Number formatting the way Georgian school maths writes it (decimal comma, a/b fractions)."""

from __future__ import annotations

import re
from fractions import Fraction

MINUS = "−"


def num(x: Fraction | int, style: str = "auto") -> str:
    """Format a number. styles: auto (integer or decimal comma), frac (a/b), percent."""
    x = Fraction(x)
    if style == "percent":
        return num(x) + "%"
    if x.denominator == 1:
        s = str(abs(x.numerator))
    elif style == "frac":
        s = f"{abs(x.numerator)}/{x.denominator}"
    else:
        d = x.denominator
        while d % 2 == 0:
            d //= 2
        while d % 5 == 0:
            d //= 5
        if d != 1:  # not a terminating decimal
            s = f"{abs(x.numerator)}/{x.denominator}"
        else:
            s = f"{abs(float(x)):.6f}".rstrip("0").rstrip(".").replace(".", ",")
    return (MINUS if x < 0 else "") + s


def par(x: Fraction | int, style: str = "auto") -> str:
    """A number inside an expression: negative numbers get brackets, (−3)² and 5 · (−2)."""
    s = num(x, style)
    return f"({s})" if Fraction(x) < 0 else s


def signed_term(coef: int, var: str = "", first: bool = False) -> str:
    """Render one term of a polynomial: signed_term(-3, 'x') -> ' − 3x'."""
    mag = abs(coef)
    body = (var if mag == 1 and var else f"{mag}{var}") if mag else "0"
    if first:
        return (MINUS if coef < 0 else "") + body
    return f" {MINUS if coef < 0 else '+'} {body}"


_NUM = re.compile(r"(?<![\w])[−-]?\d+(?:[.,]\d+)?(?:/\d+)?")


def numbers_in(text: str) -> list[str]:
    """Numbers in a text, normalized (minus sign, decimal comma), for comparing two versions of a problem."""
    out = []
    for m in _NUM.findall(text):
        out.append(m.replace("−", "-").replace(".", ","))
    return sorted(out)
