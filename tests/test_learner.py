import random

from examtutor.learner import MASTERED, StudentModel
from examtutor.policy import adaptive_policy, diagnostic_policy, make_fixed_policy


def test_bkt_moves_in_the_right_direction(syllabus):
    m = StudentModel(syllabus)
    p0 = m.mastery("percent")
    m.update("percent", True)
    assert m.mastery("percent") > p0
    m2 = StudentModel(syllabus)
    m2.update("percent", False)
    assert m2.mastery("percent") < p0


def test_repeated_success_reaches_mastery_and_failure_marks_weak(syllabus):
    m = StudentModel(syllabus)
    for _ in range(6):
        m.update("fractions", True)
    assert m.status("fractions") == "mastered"
    for _ in range(3):
        m.update("ratio", False, "divided_by_part")
    assert m.status("ratio") == "weak"
    assert m.top_misconceptions("ratio") == [("divided_by_part", 3)]
    assert m.status("probability") == "unseen"


def test_weak_skills_list_root_causes_first(syllabus):
    m = StudentModel(syllabus)
    for s in ("percent", "fractions"):
        for _ in range(3):
            m.update(s, False)
    assert m.weak_skills() == ["fractions", "percent"]


def test_graph_propagation(syllabus):
    m = StudentModel(syllabus, propagate=True)
    before = m.mastery("linear_equation")
    m.update("quadratic", True)
    assert m.mastery("linear_equation") > before
    dep_before = m.mastery("percent")
    m.update("fractions", False)
    assert m.mastery("percent") < dep_before


def test_serialization_roundtrip(syllabus):
    m = StudentModel(syllabus)
    m.update("average", True, None)
    m.update("average", False, "median")
    m2 = StudentModel.from_dict(syllabus, m.to_dict())
    assert m2.to_dict() == m.to_dict()


def test_difficulty_follows_mastery(syllabus):
    m = StudentModel(syllabus)
    assert m.difficulty_for("percent") == 1
    m.skills["percent"].p_known = 0.9
    assert m.difficulty_for("percent") == 3


def test_adaptive_waits_for_prerequisites(syllabus):
    m = StudentModel(syllabus)
    rng = random.Random(0)
    picks = [adaptive_policy(m, rng, step) for step in range(1, 40) if step % 6]
    # nothing has been mastered, so only skills without prerequisites are offered
    assert all(not syllabus.skills[s].prereqs for s in picks)
    m.skills["linear_equation"].p_known = MASTERED
    picks = {adaptive_policy(m, rng, 1) for _ in range(200)}
    assert "quadratic" in picks and "percent" not in picks


def test_adaptive_avoids_three_in_a_row(syllabus):
    m = StudentModel(syllabus)
    for s in syllabus.skills:
        m.skills[s].p_known = 0.9
    m.skills["average"].p_known = 0.1
    m.history = [("average", False), ("average", False)]
    assert adaptive_policy(m, random.Random(1), 1) != "average"


def test_diagnostic_picks_the_most_uncertain_skill(syllabus):
    m = StudentModel(syllabus)
    for s in syllabus.skills:
        m.skills[s].p_known = 0.95
    m.skills["pythagoras"].p_known = 0.52
    assert diagnostic_policy(m, random.Random(0), 0) == "pythagoras"


def test_fixed_policy_follows_the_syllabus(syllabus):
    pol = make_fixed_policy(per_skill=2)
    m = StudentModel(syllabus)
    order = syllabus.order()
    assert [pol(m, random.Random(0), i) for i in range(4)] == [order[0], order[0], order[1], order[1]]
