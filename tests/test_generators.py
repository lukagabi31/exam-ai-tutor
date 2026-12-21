from fractions import Fraction

import pytest

from examtutor.fmt import num, numbers_in, par, signed_term
from examtutor.generators import CHECKS, GENERATORS
from examtutor.items import NEAR_MISS, make_item
from examtutor.syllabus import load_syllabus
from examtutor.validate import check_item, verify_answer

SKILLS = list(load_syllabus().skills)


def test_every_generated_skill_has_an_independent_checker(syllabus):
    generated = {s for s, sk in syllabus.skills.items() if sk.source == "generator"}
    assert generated == set(GENERATORS) == set(CHECKS)


@pytest.mark.parametrize("skill", SKILLS)
@pytest.mark.parametrize("difficulty", [1, 2, 3])
def test_items_pass_all_checks(skill, difficulty):
    for seed in range(120):
        item = make_item(skill, difficulty, seed)
        assert check_item(item) == [], (item.id, item.stem)
        assert verify_answer(item) == [], (item.id, item.stem)


def test_items_are_deterministic():
    assert make_item("quadratic", 3, 42).to_dict() == make_item("quadratic", 3, 42).to_dict()
    assert make_item("quadratic", 3, 42).stem != make_item("quadratic", 3, 43).stem


def test_generators_produce_variety():
    stems = {make_item("percent", 2, s).stem for s in range(100)}
    assert len(stems) > 50


def test_known_fraction_item_and_misconceptions():
    # find a 1/4 + 1/6 item to check the misconception arithmetic against hand-computed values
    item = next(i for i in (make_item("fractions", 1, s) for s in range(500)) if i.stem.endswith("1/4 + 1/6"))
    by_tag = {o.misconception: o.text for o in item.options}
    assert item.answer == "5/12"
    assert by_tag["add_across"] == "1/5"  # (1+1)/(4+6)
    assert by_tag["multiplied_instead"] == "1/24"


def test_wrong_options_explain_the_mistake():
    item = make_item("work_rate", 2, 3)
    for o in item.options:
        if not o.correct:
            assert o.misconception and o.feedback


def test_named_misconceptions_dominate():
    wrong = [o for s in SKILLS for seed in range(30) for o in make_item(s, 2, seed).options if not o.correct]
    named = [o for o in wrong if o.misconception not in (None, NEAR_MISS)]
    assert len(named) / len(wrong) > 0.85


def test_verify_answer_catches_a_wrong_key():
    item = make_item("linear_equation", 2, 5)
    item.params["c"] += 1  # the stated equation no longer has the keyed root
    assert verify_answer(item)


def test_bank_item_has_one_correct_pair():
    item = make_item("verbal_analogy", 2, 0)
    assert sum(o.correct for o in item.options) == 1
    assert item.origin == "bank"


def test_unknown_skill_and_difficulty():
    with pytest.raises(KeyError):
        make_item("calculus", 2, 0)
    with pytest.raises(ValueError):
        make_item("percent", 4, 0)


def test_number_formatting():
    assert num(Fraction(5, 2)) == "2,5"
    assert num(Fraction(1, 3)) == "1/3"
    assert num(Fraction(6, 4), "frac") == "3/2"
    assert num(-7) == "−7"
    assert num(Fraction(63), "percent") == "63%"
    assert par(-2) == "(−2)" and par(3) == "3"
    assert signed_term(-3, "x") == " − 3x" and signed_term(1, "x", first=True) == "x"
    assert numbers_in("ფასი 450 ლარი, 18%-ით, x² − 5x + 6 = 0") == sorted(["450", "18", "5", "6", "0"])
