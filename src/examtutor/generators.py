"""Parametric problem generators.

Every generator returns a `Draft`: a Georgian problem statement, the exact answer, wrong answers built from
*named misconceptions* (the mistake a student makes to arrive at them), and a step-by-step solution. Each
generator also has an independent `check` that recomputes the answer by a different method (substitution,
enumeration, brute force), so a bug in the solution text cannot silently produce a wrong answer key.

Difficulty 1-3 changes the size of the numbers and, for some skills, the question itself.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import product

from .fmt import MINUS, num, par, signed_term


@dataclass
class Wrong:
    value: Fraction | int | str
    misconception: str
    feedback: str


@dataclass
class Draft:
    stem: str
    answer: Fraction | int | str
    wrong: list[Wrong]
    steps: list[str]
    params: dict
    style: str = "auto"  # how numbers are written in the options (see fmt.num)
    near: Callable[[Fraction], list[Fraction]] | None = None  # fallback distractors if misconceptions collide
    extra: dict = field(default_factory=dict)


# how each skill writes its answer (must match the Draft.style the generator uses)
ANSWER_STYLE = {"fractions": "frac", "probability": "frac", "successive_percent": "percent"}

GENERATORS: dict[str, Callable[[random.Random, int], Draft]] = {}
CHECKS: dict[str, Callable[[dict], Fraction | int | str]] = {}


def generator(skill: str):
    def wrap(fn):
        GENERATORS[skill] = fn
        return fn

    return wrap


def checker(skill: str):
    def wrap(fn):
        CHECKS[skill] = fn
        return fn

    return wrap


def F(x, d: int = 1) -> Fraction:
    return Fraction(x, d)


# --------------------------------------------------------------------------- fractions


@generator("fractions")
def gen_fractions(rng: random.Random, difficulty: int) -> Draft:
    top = {1: 6, 2: 9, 3: 12}[difficulty]
    while True:
        b, d = rng.randint(2, top), rng.randint(2, top)
        a, c = rng.randint(1, b - 1), rng.randint(1, d - 1)
        if b != d and math.gcd(a, b) == 1 and math.gcd(c, d) == 1:
            break
    op = "+" if difficulty < 3 or rng.random() < 0.5 else "-"
    sg = 1 if op == "+" else -1
    ans = F(a, b) + sg * F(c, d)
    lcm = b * d // math.gcd(b, d)
    ea, ec = a * (lcm // b), c * (lcm // d)  # numerators over the common denominator
    sign = "+" if op == "+" else MINUS
    stem = f"გამოთვალეთ: {a}/{b} {sign} {c}/{d}"
    wrong = [
        Wrong(
            F(a + sg * c, b + sg * d),
            "add_across",
            "მრიცხველები და მნიშვნელები ცალ-ცალკე "
            + ("შეკრიბეთ" if sg > 0 else "გამოაკელით")
            + ". ჯერ წილადები საერთო მნიშვნელზე უნდა მიიყვანოთ.",
        ),
        Wrong(
            F(ea + sg * c, lcm),
            "common_denominator_slip",
            "საერთო მნიშვნელზე მიყვანისას მეორე წილადის მრიცხველი არ გაამრავლეთ დამატებით მამრავლზე.",
        ),
        Wrong(
            F(a * c, b * d),
            "multiplied_instead",
            "წილადები ერთმანეთზე გაამრავლეთ, ამოცანა კი " + ("შეკრებას" if sg > 0 else "გამოკლებას") + " ითხოვს.",
        ),
    ]
    reduced = "" if ans.denominator == lcm else f" შევკვეცოთ: {num(ans, 'frac')}."
    steps = [
        f"საერთო მნიშვნელი — {b} და {d} რიცხვების უმცირესი საერთო ჯერადი: {lcm}.",
        f"{a}/{b} = {ea}/{lcm}, {c}/{d} = {ec}/{lcm}.",
        f"{ea}/{lcm} {sign} {ec}/{lcm} = {num(ea + sg * ec)}/{lcm}.{reduced}",
        f"პასუხი: {num(ans, 'frac')}.",
    ]
    return Draft(
        stem,
        ans,
        wrong,
        steps,
        {"a": a, "b": b, "c": c, "d": d, "op": op},
        style="frac",
        near=lambda x: [x + F(1, lcm), x - F(1, lcm), x + 1],
    )


@checker("fractions")
def check_fractions(p: dict) -> Fraction:
    # cross-multiplication on integers, without Fraction arithmetic on the parts
    num_ = p["a"] * p["d"] + (1 if p["op"] == "+" else -1) * p["c"] * p["b"]
    return Fraction(num_, p["b"] * p["d"])


# --------------------------------------------------------------------------- percentages


@generator("percent")
def gen_percent(rng: random.Random, difficulty: int) -> Draft:
    if difficulty == 1:
        x = rng.choice([40, 60, 80, 120, 200, 240, 300, 400, 500])
        p = rng.choice([5, 10, 15, 20, 25, 30, 40, 75])
        ans = F(x * p, 100)
        stem = f"რისი ტოლია {x}-ის {p}%?"
        wrong = [
            Wrong(F(x, p), "divided_by_percent", f"{x} გაყავით {p}-ზე. პროცენტი ნიშნავს ასედს: {x} · {p}/100."),
            Wrong(F(x * p, 10), "wrong_power_of_ten", "100-ის ნაცვლად 10-ზე გაყავით."),
            Wrong(F(x * (100 - p), 100), "complement", f"ეს არის {x}-ის {100 - p}%, ანუ დარჩენილი ნაწილი."),
        ]
        steps = [f"{p}% = {p}/100.", f"{x} · {p}/100 = {num(ans)}.", f"პასუხი: {num(ans)}."]
        return Draft(stem, ans, wrong, steps, {"kind": "of", "x": x, "p": p}, near=lambda v: [v + 10, v - 5, v * 2])
    x = rng.choice([80, 120, 150, 200, 250, 320, 400, 450, 600, 750, 800])
    p = rng.choice([10, 12, 15, 20, 25, 30, 35, 40] if difficulty == 2 else [6, 8, 12, 15, 18, 24, 35, 45])
    up = difficulty == 2 or rng.random() < 0.5
    ans = F(x) * (100 + p if up else 100 - p) / 100
    verb = "გაიზარდა" if up else "შემცირდა"
    stem = f"პროდუქტის ფასი {x} ლარი იყო. ფასი {p}%-ით {verb}. რამდენი ლარი ღირს პროდუქტი ახლა?"
    change = F(x * p, 100)
    wrong = [
        Wrong(
            change,
            "change_only",
            "მხოლოდ ცვლილების ოდენობა გამოთვალეთ და საწყის ფასს არ " + ("მიუმატეთ." if up else "გამოაკელით."),
        ),
        Wrong(
            F(x + p if up else x - p),
            "added_percent_as_number",
            f"{p}% ლარებად ჩათვალეთ და პირდაპირ " + ("მიუმატეთ." if up else "გამოაკელით."),
        ),
        Wrong(F(x) * (100 - p if up else 100 + p) / 100, "wrong_direction", "ფასი საპირისპირო მიმართულებით შეცვალეთ."),
    ]
    steps = [
        f"{x}-ის {p}% = {x} · {p}/100 = {num(change)} ლარი.",
        f"ფასი {verb}: {x} {'+' if up else MINUS} {num(change)} = {num(ans)} ლარი.",
        f"შემოწმება: {x} · {num(F(100 + p if up else 100 - p, 100))} = {num(ans)}.",
        f"პასუხი: {num(ans)} ლარი.",
    ]
    return Draft(
        stem, ans, wrong, steps, {"kind": "change", "x": x, "p": p, "up": up}, near=lambda v: [v + 10, v - 10, v + 5]
    )


@checker("percent")
def check_percent(p: dict) -> Fraction:
    if p["kind"] == "of":
        return Fraction(p["x"]) * Fraction(p["p"], 100)
    # step through one percent at a time: the result must match the closed form
    total = Fraction(p["x"])
    one = Fraction(p["x"], 100)
    for _ in range(p["p"]):
        total += one if p["up"] else -one
    return total


@generator("successive_percent")
def gen_successive(rng: random.Random, difficulty: int) -> Draft:
    a = rng.choice([10, 20, 25, 30, 40, 50] if difficulty < 3 else [5, 15, 20, 25, 30, 60])
    b = rng.choice([10, 20, 25, 30, 40, 50] if difficulty < 3 else [5, 10, 15, 20, 40, 50])
    if difficulty == 1:
        b = a
    ans = F(100 + a) * (100 - b) / 100
    stem = (
        f"ფასი ჯერ {a}%-ით გაიზარდა, შემდეგ კი {b}%-ით შემცირდა. საწყისი ფასის რამდენ პროცენტს შეადგენს საბოლოო ფასი?"
    )
    wrong = [
        Wrong(
            F(100 + a - b),
            "added_percents",
            "პროცენტები უბრალოდ შეკრიბეთ. მეორე ცვლილება უკვე შეცვლილი ფასიდან ითვლება.",
        ),
        Wrong(
            F(100 - a) * (100 + b) / 100,
            "swapped_changes",
            f"ზრდა და კლება ადგილებით შეცვალეთ: ფასი {a}%-ით უნდა გაიზარდოს და {b}%-ით შემცირდეს.",
        ),
        Wrong(
            F(100 + a) * b / 100,
            "kept_only_discount",
            "გამოთვალეთ რამდენით შემცირდა ფასი, მაგრამ ეს საბოლოო ფასი არ არის.",
        ),
    ]
    if a == b:
        wrong[1] = Wrong(F(100), "cancel_out", f"ჩათვალეთ, რომ +{a}% და −{b}% ერთმანეთს აბათილებს.")
    steps = [
        f"აღვნიშნოთ საწყისი ფასი 100-ით. {a}%-ით ზრდის შემდეგ: 100 · {num(F(100 + a, 100))} = {100 + a}.",
        f"{b}%-ით კლება ითვლება ახალი ფასიდან: {100 + a} · {num(F(100 - b, 100))} = {num(ans)}.",
        f"პასუხი: {num(ans, 'percent')}.",
    ]
    return Draft(stem, ans, wrong, steps, {"a": a, "b": b}, style="percent", near=lambda v: [v + 1, v - 1, v + 2])


@checker("successive_percent")
def check_successive(p: dict) -> Fraction:
    price = Fraction(1000)  # any starting price gives the same percentage
    price = price + price * p["a"] / 100
    price = price - price * p["b"] / 100
    return price / 1000 * 100


# --------------------------------------------------------------------------- ratio


@generator("ratio")
def gen_ratio(rng: random.Random, difficulty: int) -> Draft:
    m, n = rng.choice([(2, 1), (3, 1), (3, 2), (4, 1), (5, 2), (5, 3), (7, 3), (4, 3), (7, 5)])
    k = rng.randint(2, {1: 10, 2: 30, 3: 60}[difficulty]) * (1 if difficulty < 3 else 5)
    total = (m + n) * k
    ask_big = difficulty < 3 or rng.random() < 0.5
    ans = F(m * k if ask_big else n * k)
    who = "მეტი" if ask_big else "ნაკლები"
    stem = f"{total} ლარი ორ ძმას შორის {m}:{n} შეფარდებით გაიყო. რამდენი ლარი ერგო {who} წილის მქონე ძმას?"
    wrong = [
        Wrong(
            F(total, m if ask_big else n),
            "divided_by_part",
            f"მთელი თანხა გაყავით {m if ask_big else n}-ზე. ჯერ ნაწილების რაოდენობა ({m + n}) უნდა იპოვოთ.",
        ),
        Wrong(F(n * k if ask_big else m * k), "other_share", "ეს მეორე ძმის წილია."),
        Wrong(F(total, 2), "equal_split", "თანხა თანაბრად გაყავით, შეფარდება არ გაითვალისწინეთ."),
    ]
    steps = [
        f"სულ ნაწილების რაოდენობაა {m} + {n} = {m + n}.",
        f"ერთი ნაწილი: {total} : {m + n} = {k} ლარი.",
        f"{who} წილი: {m if ask_big else n} · {k} = {num(ans)} ლარი.",
        f"პასუხი: {num(ans)} ლარი.",
    ]
    return Draft(
        stem,
        ans,
        wrong,
        steps,
        {"m": m, "n": n, "total": total, "big": ask_big},
        near=lambda v: [v + k, v - k, v + 2 * k],
    )


@checker("ratio")
def check_ratio(p: dict) -> int:
    # brute force: the only split x + y = total with x:y = m:n
    for x in range(p["total"] + 1):
        y = p["total"] - x
        if x * p["n"] == y * p["m"]:
            return x if p["big"] else y
    raise ValueError("no split")


# --------------------------------------------------------------------------- linear equation


@generator("linear_equation")
def gen_linear(rng: random.Random, difficulty: int) -> Draft:
    x = rng.randint(-9, 12) if difficulty > 1 else rng.randint(1, 12)
    a = rng.choice([2, 3, 4, 5, 6, 7] if difficulty < 3 else [-5, -3, -2, 3, 4, 6, 7, 8])
    b = rng.randint(-15, 20) or 4
    if difficulty < 3:
        c = a * x + b
        lhs = signed_term(a, "x", first=True) + signed_term(b)
        stem = f"ამოხსენით განტოლება: {lhs} = {num(c)}"
        params = {"a": a, "b": b, "c": c, "d": 0}
        steps = [
            f"გადავიტანოთ {num(b)} მარჯვენა მხარეს ნიშნის შეცვლით: {signed_term(a, 'x', True)} = {num(c)}"
            f"{signed_term(-b)} = {num(c - b)}.",
            f"გავყოთ ორივე მხარე {num(a)}-ზე: x = {num(c - b)} : {par(a)} = {num(x)}.",
            f"შემოწმება: {num(a)} · {par(x)}{signed_term(b)} = {num(c)}.",
            f"პასუხი: x = {num(x)}.",
        ]
        wrong = [
            Wrong(F(c + b, a), "sign_when_moving", "წევრის მეორე მხარეს გადატანისას ნიშანი არ შეცვალეთ."),
            Wrong(F(c - b) * a, "multiplied_instead", f"{num(a)}-ზე გაყოფის ნაცვლად გაამრავლეთ."),
            Wrong(F(c, a) - b, "divided_first", "ჯერ მარჯვენა მხარე გაყავით, მერე თავისუფალი წევრი გამოაკელით."),
        ]
    else:
        d = rng.choice([v for v in (1, 2, -1, -2, 3) if v not in (a, -a)])
        c = (a - d) * x + b
        lhs = signed_term(a, "x", first=True) + signed_term(b)
        rhs = signed_term(d, "x", first=True) + signed_term(c)
        stem = f"ამოხსენით განტოლება: {lhs} = {rhs}"
        params = {"a": a, "b": b, "c": c, "d": d}
        steps = [
            f"x-იანი წევრები გადავიტანოთ მარცხნივ, რიცხვები მარჯვნივ: {signed_term(a, 'x', True)}"
            f"{signed_term(-d, 'x')} = {num(c)}{signed_term(-b)}.",
            f"{signed_term(a - d, 'x', True)} = {num(c - b)}.",
            f"x = {num(c - b)} : {par(a - d)} = {num(x)}.",
            f"პასუხი: x = {num(x)}.",
        ]
        wrong = [
            Wrong(F(c - b, a + d), "sign_when_moving", "x-იანი წევრის გადატანისას ნიშანი არ შეცვალეთ."),
            Wrong(F(c + b, a - d), "sign_when_moving_const", "რიცხვის გადატანისას ნიშანი არ შეცვალეთ."),
            Wrong(F(c - b, a), "dropped_term", f"მარჯვენა მხარის x-იანი წევრი ({num(d)}x) დაგრჩათ."),
        ]
    return Draft(stem, F(x), wrong, steps, params, near=lambda v: [v + 1, v - 1, -v if v else v + 2])


@checker("linear_equation")
def check_linear(p: dict) -> int:
    # substitution over a search range instead of algebra
    for x in range(-200, 201):
        if p["a"] * x + p["b"] == p["d"] * x + p["c"]:
            return x
    raise ValueError("no integer root")


# --------------------------------------------------------------------------- quadratic


@generator("quadratic")
def gen_quadratic(rng: random.Random, difficulty: int) -> Draft:
    while True:
        r1, r2 = rng.randint(-9, 9), rng.randint(-9, 9)
        if r1 != r2 and (difficulty > 1 or (r1 > 0 and r2 > 0)) and r1 + r2 != 0 and r1 * r2 != 0:
            break
    p, q = -(r1 + r2), r1 * r2
    eq = "x²" + signed_term(p, "x") + signed_term(q) + " = 0"
    if difficulty < 3:
        ans = F(r1 + r2)
        stem = f"რისი ტოლია {eq} განტოლების ფესვების ჯამი?"
        wrong = [
            Wrong(F(p), "vieta_sign", "ვიეტის თეორემით ფესვების ჯამი −p-ს უდრის, თქვენ კი ნიშანი არ შეცვალეთ."),
            Wrong(F(q), "vieta_product", "ეს ფესვების ნამრავლია და არა ჯამი."),
            Wrong(F(max(r1, r2)), "one_root", "მხოლოდ ერთი ფესვი აიღეთ."),
        ]
        steps = [
            f"დისკრიმინანტი: D = {par(p)}² − 4 · {par(q)} = {p * p - 4 * q} > 0, ფესვები ორია.",
            f"ვიეტის თეორემით x² + px + q = 0 განტოლებისთვის x₁ + x₂ = −p = {num(-p)}.",
            f"შემოწმება: ფესვებია {num(min(r1, r2))} და {num(max(r1, r2))}, მათი ჯამი {num(r1 + r2)}.",
            f"პასუხი: {num(ans)}.",
        ]
    else:
        ans = F(max(r1, r2))
        stem = f"იპოვეთ {eq} განტოლების უდიდესი ფესვი."
        wrong = [
            Wrong(F(min(r1, r2)), "smaller_root", "ეს უმცირესი ფესვია."),
            Wrong(F(-max(r1, r2)), "root_sign", "ფესვს ნიშანი შეეშალა: (x − a) მამრავლის ფესვია a და არა −a."),
            Wrong(F(r1 + r2), "vieta_sum", "ეს ფესვების ჯამია."),
        ]
        steps = [
            f"D = {par(p)}² − 4 · {par(q)} = {p * p - 4 * q}, √D = {abs(r1 - r2)}.",
            f"x = ({num(-p)} ± {abs(r1 - r2)}) / 2, ანუ x₁ = {num(min(r1, r2))}, x₂ = {num(max(r1, r2))}.",
            f"პასუხი: {num(ans)}.",
        ]
    return Draft(
        stem,
        ans,
        wrong,
        steps,
        {"p": p, "q": q, "ask": "sum" if difficulty < 3 else "max"},
        near=lambda v: [v + 1, v - 1, v + 2],
    )


@checker("quadratic")
def check_quadratic(p: dict) -> int:
    roots = [x for x in range(-50, 51) if x * x + p["p"] * x + p["q"] == 0]
    if len(roots) != 2:
        raise ValueError(f"expected two integer roots, got {roots}")
    return sum(roots) if p["ask"] == "sum" else max(roots)


# --------------------------------------------------------------------------- arithmetic progression


@generator("arithmetic_progression")
def gen_ap(rng: random.Random, difficulty: int) -> Draft:
    a1 = rng.randint(-10, 15) if difficulty > 1 else rng.randint(1, 15)
    d = rng.choice([2, 3, 4, 5, 6, 7]) if difficulty == 1 else rng.choice([-4, -3, -2, 2, 3, 5, 6])
    n = rng.randint(8, 15) if difficulty < 3 else rng.randint(10, 20)
    if difficulty < 3:
        ans = F(a1 + (n - 1) * d)
        stem = f"არითმეტიკული პროგრესიის პირველი წევრია {num(a1)}, სხვაობა კი — {num(d)}. რისი ტოლია მისი {n}-ე წევრი?"
        wrong = [
            Wrong(F(a1 + n * d), "off_by_one", f"n-ე წევრის ფორმულაა a₁ + (n − 1)d. თქვენ d {n}-ჯერ დაუმატეთ."),
            Wrong(F(n * d), "forgot_first", "პირველი წევრი არ გაითვალისწინეთ."),
            Wrong(F(a1 * n), "geometric_confusion", "პირველი წევრი n-ზე გაამრავლეთ: ეს არ არის პროგრესიის ფორმულა."),
        ]
        steps = [
            "n-ე წევრის ფორმულა: aₙ = a₁ + (n − 1)d.",
            f"a{_sub(n)} = {num(a1)} + ({n} − 1) · {par(d)} = {num(a1)}{signed_term((n - 1) * d)} = {num(ans)}.",
            f"პასუხი: {num(ans)}.",
        ]
        kind = "term"
    else:
        an = a1 + (n - 1) * d
        ans = F((a1 + an) * n, 2)
        stem = (
            f"არითმეტიკული პროგრესიის პირველი წევრია {num(a1)}, სხვაობა კი — {num(d)}. "
            f"რისი ტოლია მისი პირველი {n} წევრის ჯამი?"
        )
        wrong = [
            Wrong(
                F((a1 + a1 + n * d) * n, 2), "off_by_one", "ბოლო წევრი a₁ + nd-ით გამოთვალეთ, უნდა იყოს a₁ + (n − 1)d."
            ),
            Wrong(F((a1 + an) * n), "forgot_half", "ჯამის ფორმულაში 2-ზე გაყოფა დაგავიწყდათ."),
            Wrong(F(an), "term_not_sum", "ეს n-ე წევრია და არა ჯამი."),
        ]
        steps = [
            f"ჯერ ვიპოვოთ {n}-ე წევრი: a{_sub(n)} = {num(a1)} + {n - 1} · {par(d)} = {num(an)}.",
            f"ჯამი: Sₙ = (a₁ + aₙ) · n / 2 = ({num(a1)} + {par(an)}) · {n} / 2 = {num(ans)}.",
            f"პასუხი: {num(ans)}.",
        ]
        kind = "sum"
    return Draft(
        stem, ans, wrong, steps, {"a1": a1, "d": d, "n": n, "kind": kind}, near=lambda v: [v + d, v - d, v + 1]
    )


def _sub(n: int) -> str:
    return "".join("₀₁₂₃₄₅₆₇₈₉"[int(ch)] for ch in str(n))


@checker("arithmetic_progression")
def check_ap(p: dict) -> int:
    terms = [p["a1"]]
    while len(terms) < p["n"]:
        terms.append(terms[-1] + p["d"])
    return terms[-1] if p["kind"] == "term" else sum(terms)


# --------------------------------------------------------------------------- work / rate


def _rate_pairs(integer: bool) -> list[tuple[int, int]]:
    """Pairs of filling times whose joint time is a whole number of hours, or a short decimal (2,4 / 7,5)."""
    out = []
    for a in range(2, 41):
        for b in range(a + 1, 61):
            t = F(a * b, a + b)
            if (t.denominator == 1) if integer else (t.denominator in (2, 4, 5)):
                out.append((a, b))
    return out


_RATE_PAIRS = _rate_pairs(integer=True)
_RATE_PAIRS_HARD = _rate_pairs(integer=False)


@generator("work_rate")
def gen_work(rng: random.Random, difficulty: int) -> Draft:
    pool = {1: [p for p in _RATE_PAIRS if p[1] <= 30], 2: _RATE_PAIRS, 3: _RATE_PAIRS_HARD}[difficulty]
    a, b = rng.choice(pool)
    if rng.random() < 0.5:
        a, b = b, a
    ans = F(a * b, a + b)
    stem = f"პირველი ონკანი აუზს {a} საათში ავსებს, მეორე — {b} საათში. რამდენ საათში აავსებს აუზს ორივე ონკანი ერთად?"
    wrong = [
        Wrong(
            F(a + b, 2), "averaged_times", "დროების საშუალო აიღეთ. ერთად მუშაობისას შეიკრიბება სიჩქარეები, არა დროები."
        ),
        Wrong(F(a + b), "added_times", "დროები შეკრიბეთ: ორი ონკანი ერთზე ნელა ვერ აავსებს."),
        Wrong(F(abs(a - b)) if a != b else F(a, 4), "subtracted_times", "დროები ერთმანეთს გამოაკელით."),
    ]
    steps = [
        f"პირველი ონკანი 1 საათში ავსებს აუზის 1/{a}-ს, მეორე — 1/{b}-ს.",
        f"ერთად 1 საათში: 1/{a} + 1/{b} = {num(F(1, a) + F(1, b), 'frac')} აუზი.",
        f"მთელ აუზს დასჭირდება 1 : {num(F(1, a) + F(1, b), 'frac')} = {num(ans)} საათი.",
        f"პასუხი: {num(ans)} საათი.",
    ]
    return Draft(stem, ans, wrong, steps, {"a": a, "b": b}, near=lambda v: [v + 1, v + F(1, 2), v - F(1, 2)])


@checker("work_rate")
def check_work(p: dict) -> Fraction:
    # the textbook "units" method: take a pool of lcm(a, b) units and count units per hour
    pool = p["a"] * p["b"] // math.gcd(p["a"], p["b"])
    per_hour = pool // p["a"] + pool // p["b"]
    return Fraction(pool, per_hour)


# --------------------------------------------------------------------------- Pythagoras

_TRIPLES = [(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (20, 21, 29), (9, 40, 41)]


@generator("pythagoras")
def gen_pythagoras(rng: random.Random, difficulty: int) -> Draft:
    a, b, c = rng.choice(_TRIPLES[:3] if difficulty == 1 else _TRIPLES)
    k = 1 if difficulty == 1 else rng.choice([1, 2, 3])
    a, b, c = a * k, b * k, c * k
    if rng.random() < 0.5:
        a, b = b, a
    if difficulty < 3:
        ans = F(c)
        stem = f"მართკუთხა სამკუთხედის კათეტებია {a} სმ და {b} სმ. რისი ტოლია ჰიპოტენუზა (სმ-ში)?"
        wrong = [
            Wrong(
                F(a + b), "added_legs", "კათეტები უბრალოდ შეკრიბეთ. ჰიპოტენუზის კვადრატია კათეტების კვადრატების ჯამი."
            ),
            Wrong(F(a * a + b * b), "forgot_root", "კვადრატების ჯამი იპოვეთ, მაგრამ ფესვი არ ამოიღეთ."),
            Wrong(
                F(abs(b - a)) * 2 if a != b else F(a),
                "difference",
                "კათეტების სხვაობას ჰიპოტენუზასთან კავშირი არ აქვს.",
            ),
        ]
        steps = [
            "პითაგორას თეორემა: c² = a² + b².",
            f"c² = {a}² + {b}² = {a * a} + {b * b} = {c * c}.",
            f"c = √{c * c} = {c}.",
            f"პასუხი: {c} სმ.",
        ]
        params = {"a": a, "b": b, "ask": "hyp"}
    else:
        ans = F(b)
        stem = f"მართკუთხა სამკუთხედის ჰიპოტენუზაა {c} სმ, ერთ-ერთი კათეტი კი — {a} სმ. იპოვეთ მეორე კათეტი (სმ-ში)."
        wrong = [
            Wrong(F(c - a), "subtracted_sides", "გვერდები უბრალოდ გამოაკელით. გამოაკელით კვადრატები."),
            Wrong(F(c * c - a * a), "forgot_root", "კვადრატების სხვაობა იპოვეთ, მაგრამ ფესვი არ ამოიღეთ."),
            Wrong(F(c + a), "added_sides", "ჰიპოტენუზა ყველაზე დიდი გვერდია, კათეტი მასზე დიდი ვერ იქნება."),
        ]
        steps = [
            "პითაგორას თეორემიდან b² = c² − a².",
            f"b² = {c}² − {a}² = {c * c} − {a * a} = {b * b}.",
            f"b = √{b * b} = {b}.",
            f"პასუხი: {b} სმ.",
        ]
        params = {"a": a, "c": c, "ask": "leg"}
    return Draft(stem, ans, wrong, steps, params, near=lambda v: [v + 1, v - 1, v + 2])


@checker("pythagoras")
def check_pythagoras(p: dict) -> int:
    if p["ask"] == "hyp":
        s = p["a"] ** 2 + p["b"] ** 2
        r = math.isqrt(s)
        assert r * r == s
        return r
    s = p["c"] ** 2 - p["a"] ** 2
    r = math.isqrt(s)
    assert r * r == s
    return r


# --------------------------------------------------------------------------- probability


@generator("probability")
def gen_probability(rng: random.Random, difficulty: int) -> Draft:
    if difficulty < 3:
        r, b = rng.randint(2, 9), rng.randint(2, 9)
        while r == b:
            b = rng.randint(2, 9)
        g = rng.randint(1, 6) if difficulty == 2 else 0
        total = r + b + g
        ans = F(r, total)
        box = f"{r} წითელი და {b} ლურჯი" if not g else f"{r} წითელი, {b} ლურჯი და {g} მწვანე"
        stem = f"ყუთში {box} ბურთია. შემთხვევით იღებენ ერთ ბურთს. რისი ტოლია ალბათობა იმისა, რომ ის წითელი იქნება?"
        wrong = [
            Wrong(
                F(r, total - r),
                "favourable_over_unfavourable",
                "ხელსაყრელი შემთხვევები არახელსაყრელებზე გაყავით. უნდა გაყოთ ყველა შემთხვევაზე.",
            ),
            Wrong(F(total - r, total), "complement", "ეს იმის ალბათობაა, რომ ბურთი წითელი არ იქნება."),
            Wrong(
                F(1, 2 if not g else 3),
                "equally_likely_colours",
                "ჩათვალეთ, რომ ყველა ფერი თანაბრად სავარაუდოა, ბურთების რაოდენობა კი განსხვავებულია.",
            ),
        ]
        steps = [
            f"სულ ბურთების რაოდენობა: {' + '.join(str(v) for v in (r, b, g) if v)} = {total}.",
            f"ხელსაყრელი შემთხვევები (წითელი ბურთები): {r}.",
            f"P = {r}/{total}" + (f" = {num(ans, 'frac')}." if ans != F(r, total) or math.gcd(r, total) > 1 else "."),
            f"პასუხი: {num(ans, 'frac')}.",
        ]
        params = {"kind": "balls", "r": r, "b": b, "g": g}
    else:
        s = rng.choice([4, 5, 6, 8, 9, 10])
        ways = sum(1 for x, y in product(range(1, 7), repeat=2) if x + y == s)
        ans = F(ways, 36)
        stem = f"აგდებენ ორ კამათელს. რისი ტოლია ალბათობა იმისა, რომ მოსულ ქულათა ჯამი {s} იქნება?"
        wrong = [
            Wrong(F(1, 11), "sums_equally_likely", "ჯამის 11 შესაძლო მნიშვნელობა თანაბრად სავარაუდოდ ჩათვალეთ."),
            Wrong(
                F(ways, 6), "one_die_space", "ორი კამათლის შემთხვევაში ელემენტარულ ხდომილებათა რაოდენობა 36-ია, არა 6."
            ),
            Wrong(
                F((ways + 1) // 2, 36) if (ways + 1) // 2 != ways else F(ways + 1, 36),
                "unordered_pairs",
                "წყვილები (1; 3) და (3; 1) ერთ შემთხვევად ჩათვალეთ, ისინი კი სხვადასხვაა.",
            ),
        ]
        pairs = [f"({x}; {y})" for x, y in product(range(1, 7), repeat=2) if x + y == s]
        steps = [
            "ორი კამათლის აგდებისას შესაძლო შედეგია 6 · 6 = 36.",
            f"ჯამი {s} მოდის {ways} შემთხვევაში: {', '.join(pairs)}.",
            f"P = {ways}/36 = {num(ans, 'frac')}.",
            f"პასუხი: {num(ans, 'frac')}.",
        ]
        params = {"kind": "dice", "s": s}
    return Draft(stem, ans, wrong, steps, params, style="frac", near=lambda v: [v + F(1, 36), v + F(1, 12), v / 2])


@checker("probability")
def check_probability(p: dict) -> Fraction:
    if p["kind"] == "balls":
        balls = ["r"] * p["r"] + ["b"] * p["b"] + ["g"] * p["g"]
        return Fraction(balls.count("r"), len(balls))
    outcomes = list(product(range(1, 7), repeat=2))
    return Fraction(sum(1 for o in outcomes if sum(o) == p["s"]), len(outcomes))


# --------------------------------------------------------------------------- average


@generator("average")
def gen_average(rng: random.Random, difficulty: int) -> Draft:
    k = 4 if difficulty == 1 else 5
    if difficulty == 1:
        mean = rng.randint(5, 30)
        nums = [mean + rng.randint(-6, 6) for _ in range(k - 1)]
        nums.append(mean * k - sum(nums))
        rng.shuffle(nums)
        ans = F(mean)
        stem = f"იპოვეთ რიცხვების საშუალო არითმეტიკული: {', '.join(num(v) for v in nums)}."
        wrong = [
            Wrong(F(sum(nums)), "forgot_divide", "რიცხვები შეკრიბეთ, მაგრამ მათ რაოდენობაზე არ გაყავით."),
            Wrong(F(sorted(nums)[1] + sorted(nums)[2], 2), "median", "ეს მედიანაა და არა საშუალო არითმეტიკული."),
            Wrong(F(sum(nums), k - 1), "wrong_count", f"ჯამი {k - 1}-ზე გაყავით, რიცხვები კი {k}-ია."),
        ]
        steps = [
            f"ჯამი: {' + '.join(num(v) for v in nums)} = {sum(nums)}.",
            f"რიცხვების რაოდენობაა {k}: {sum(nums)} : {k} = {mean}.",
            f"პასუხი: {mean}.",
        ]
        params = {"kind": "mean", "nums": nums}
    else:
        mean = rng.randint(10, 40 if difficulty == 2 else 90)
        known = [mean + rng.randint(-9, 9) for _ in range(k - 1)]
        missing = mean * k - sum(known)
        ans = F(missing)
        stem = (
            f"{k} რიცხვის საშუალო არითმეტიკულია {mean}. ოთხი მათგანია {', '.join(num(v) for v in known)}. "
            f"იპოვეთ მეხუთე რიცხვი."
        )
        wrong = [
            Wrong(F(mean), "assumed_mean", "ჩათვალეთ, რომ მეხუთე რიცხვი საშუალოს ტოლია."),
            Wrong(
                F(mean * (k - 1) - sum(known)) if mean * (k - 1) != sum(known) else F(mean * 2),
                "wrong_total",
                f"ჯამი {mean} · {k - 1}-ით გამოთვალეთ, უნდა იყოს {mean} · {k}.",
            ),
            Wrong(F(sum(known), k - 1), "mean_of_known", "ეს ცნობილი ოთხი რიცხვის საშუალოა."),
        ]
        steps = [
            f"ხუთივე რიცხვის ჯამი = საშუალო · რაოდენობა = {mean} · {k} = {mean * k}.",
            f"ცნობილი ოთხის ჯამი: {' + '.join(num(v) for v in known)} = {sum(known)}.",
            f"მეხუთე რიცხვი: {mean * k} − {sum(known)} = {num(missing)}.",
            f"პასუხი: {num(missing)}.",
        ]
        params = {"kind": "missing", "known": known, "mean": mean, "k": k}
    return Draft(stem, ans, wrong, steps, params, near=lambda v: [v + 1, v - 1, v + 5])


@checker("average")
def check_average(p: dict) -> Fraction:
    if p["kind"] == "mean":
        return Fraction(sum(p["nums"]), len(p["nums"]))
    for x in range(-1000, 1001):  # search for the value that gives the stated mean
        if Fraction(sum(p["known"]) + x, p["k"]) == p["mean"]:
            return x
    raise ValueError("no value")


# --------------------------------------------------------------------------- number sequences (general skills)


@generator("number_sequence")
def gen_sequence(rng: random.Random, difficulty: int) -> Draft:
    kinds = {1: ["add", "mul"], 2: ["add", "mul", "alt", "square"], 3: ["alt", "square", "fib", "growing"]}[difficulty]
    kind = rng.choice(kinds)
    if kind == "add":
        a, d = rng.randint(1, 20), rng.choice([3, 4, 6, 7, 9, 11])
        seq = [a + i * d for i in range(6)]
        rule = f"ყოველი წევრი წინაზე {d}-ით მეტია"
    elif kind == "mul":
        a, q = rng.randint(1, 5), rng.choice([2, 3])
        seq = [a * q**i for i in range(6)]
        rule = f"ყოველი წევრი წინაზე {q}-ჯერ მეტია"
    elif kind == "alt":
        a, u, v = rng.randint(1, 10), rng.randint(3, 9), rng.randint(1, 4)
        seq = [a]
        for i in range(5):
            seq.append(seq[-1] + (u if i % 2 == 0 else -v))
        rule = f"მონაცვლეობით ემატება {u} და აკლდება {v}"
    elif kind == "square":
        c, s0 = rng.choice([0, 1, 2, -1, 3]), rng.randint(1, 3)
        seq = [(s0 + i) ** 2 + c for i in range(6)]
        tail = "" if c == 0 else (f", დამატებული {c}" if c > 0 else f", გამოკლებული {-c}")
        rule = f"წევრები ზედიზედ მდგომი რიცხვების კვადრატებია{tail}"
    elif kind == "fib":
        seq = [rng.randint(1, 5), rng.randint(2, 7)]
        while len(seq) < 6:
            seq.append(seq[-1] + seq[-2])
        rule = "ყოველი წევრი წინა ორის ჯამია"
    else:  # growing differences: +d, +2d, +3d ...
        a, d = rng.randint(1, 10), rng.randint(1, 3)
        seq = [a]
        for i in range(1, 6):
            seq.append(seq[-1] + i * d)
        rule = f"სხვაობები ყოველ ჯერზე {d}-ით იზრდება"
    shown, nxt = seq[:5], seq[5]
    stem = f"იპოვეთ მიმდევრობის შემდეგი წევრი: {', '.join(num(v) for v in shown)}, ..."
    wrong = [
        Wrong(
            F(shown[-1] + (shown[-1] - shown[-2])),
            "assumed_constant_difference",
            "ჩათვალეთ, რომ ბოლო სხვაობა მეორდება. შეამოწმეთ ყველა მეზობელი წევრის სხვაობა.",
        ),
        Wrong(F(shown[-1] + (shown[1] - shown[0])), "first_difference_only", "მხოლოდ პირველი სხვაობა გამოიყენეთ."),
        Wrong(F(shown[-1] * 2), "doubled", "ბოლო წევრი გააორმაგეთ, მიმდევრობის წესი კი სხვაა."),
    ]
    steps = [
        f"მეზობელი წევრების სხვაობები: {', '.join(num(shown[i + 1] - shown[i]) for i in range(4))}.",
        f"წესი: {rule}.",
        f"შემდეგი წევრი: {num(nxt)}.",
        f"პასუხი: {num(nxt)}.",
    ]
    return Draft(stem, F(nxt), wrong, steps, {"kind": kind, "seq": shown}, near=lambda v: [v + 1, v - 1, v + 3])


@checker("number_sequence")
def check_sequence(p: dict) -> int:
    """Fit the pattern from the shown terms only: ratio, alternation, Fibonacci or second differences."""
    s = p["seq"]
    d1 = [s[i + 1] - s[i] for i in range(len(s) - 1)]
    if p["kind"] == "fib":
        assert all(s[i] == s[i - 1] + s[i - 2] for i in range(2, len(s)))
        return s[-1] + s[-2]
    if p["kind"] == "mul":
        q = s[1] // s[0]
        assert all(s[i + 1] == s[i] * q for i in range(len(s) - 1))
        return s[-1] * q
    if p["kind"] == "alt":
        assert all(d1[i] == d1[i % 2] for i in range(len(d1)))
        return s[-1] + d1[len(d1) % 2]
    d2 = [d1[i + 1] - d1[i] for i in range(len(d1) - 1)]
    assert len(set(d2)) == 1, "expected a polynomial pattern of degree <= 2"
    return s[-1] + d1[-1] + d2[0]
