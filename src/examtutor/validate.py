"""Checks every item must pass before a student sees it.

`check_item` is structural and works for any item. `verify_answer` re-solves a generated item with the
generator's independent checker. `check_rewrite` guards an LLM rewrite of a problem: a rewrite may change the
story, never the maths.
"""

from __future__ import annotations

import re
from fractions import Fraction

from .fmt import num, numbers_in
from .generators import ANSWER_STYLE, CHECKS
from .types import LABELS, Item

_GEORGIAN = re.compile(r"[\u10D0-\u10FF]")
_LATIN = re.compile(r"[A-Za-z]")
_ASKS = re.compile(r"\?|იპოვეთ|გამოთვალეთ|ამოხსენით|აირჩიეთ|განსაზღვრეთ")
_ANSWER_WORDS = re.compile(r"პასუხი|სწორი ვარიანტი|answer", re.I)


def georgian_share(text: str) -> float:
    g = len(_GEORGIAN.findall(text))
    lat = len(_LATIN.findall(text.replace("x", "")))  # the unknown x is allowed
    return g / (g + lat) if g + lat else 0.0


def check_item(item: Item) -> list[str]:
    problems = []
    if len(item.options) != 4:
        problems.append(f"expected 4 options, got {len(item.options)}")
    if [o.label for o in item.options] != list(LABELS[: len(item.options)]):
        problems.append("labels must be ა, ბ, გ, დ in order")
    texts = [o.text for o in item.options]
    if len(set(texts)) != len(texts):
        problems.append("duplicate option texts")
    correct = [o for o in item.options if o.correct]
    if len(correct) != 1:
        problems.append(f"expected exactly one correct option, got {len(correct)}")
    elif correct[0].text != item.answer:
        problems.append("answer key does not match the correct option")
    if not item.steps or item.answer not in item.steps[-1]:
        problems.append("the last solution step must state the answer")
    if georgian_share(item.stem) < 0.8:
        problems.append("stem is not in Georgian")
    if not _ASKS.search(item.stem):
        problems.append("stem does not ask anything")
    for o in item.options:
        if not o.correct and not o.feedback:
            problems.append(f"option {o.label} has no feedback for students who pick it")
    return problems


def verify_answer(item: Item) -> list[str]:
    """Recompute the answer of a generated item by the checker's independent method."""
    if item.origin == "bank":
        return []
    checker = CHECKS.get(item.skill)
    if checker is None:
        return [f"no independent checker for {item.skill}"]
    try:
        expected = checker(item.params)
    except (AssertionError, ValueError) as exc:
        return [f"checker failed: {exc}"]
    style = ANSWER_STYLE.get(item.skill, "auto")
    if num(Fraction(expected), style) != item.answer:
        return [f"answer key says {item.answer}, independent check says {num(Fraction(expected), style)}"]
    return []


def check_rewrite(original: str, rewritten: str) -> list[str]:
    """Deterministic guard for an LLM rewrite of a problem statement."""
    problems = []
    if numbers_in(original) != numbers_in(rewritten):
        problems.append(f"numbers changed: {numbers_in(original)} -> {numbers_in(rewritten)}")
    if georgian_share(rewritten) < 0.8:
        problems.append("rewrite is not in Georgian")
    if not _ASKS.search(rewritten):
        problems.append("rewrite does not ask a question")
    if _ANSWER_WORDS.search(rewritten):
        problems.append("rewrite mentions the answer")
    if len(rewritten) > 3 * len(original) + 80:
        problems.append("rewrite is too long")
    return problems


def answer_leaks(hint: str, item: Item) -> bool:
    """True if a hint gives away the correct option's value or label."""
    if re.search(rf"(?<![\w/,]){re.escape(item.answer)}(?![\w/,])", hint):
        return True
    return bool(re.search(rf"(?:პასუხ|ვარიანტ)\w*\s*[:\-—]?\s*{item.correct_label}(?!\w)", hint))
