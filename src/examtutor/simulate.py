"""Offline evaluation with synthetic students.

A real tutor cannot be evaluated on its own logs: we never see what a student "really" knows. Synthetic
students fix that. Each one has a hidden known/not-known state per skill (consistent with the prerequisite
graph), answers with its own slip and guess rates, and can learn a skill by practising it, but only once its
prerequisites are known. The tutor sees only the answers, exactly as with a real student, and we score it
against the hidden truth.

The synthetic students deliberately do *not* share the tutor's BKT parameters: their slip, guess and
learning rates are drawn per student, so the model is always somewhat misspecified, as it would be in
real life.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass

from .learner import StudentModel
from .policy import POLICIES, Policy, make_fixed_policy
from .syllabus import Syllabus


class SyntheticStudent:
    def __init__(self, syllabus: Syllabus, rng: random.Random):
        self.syllabus = syllabus
        ability = rng.uniform(0.15, 0.85)
        self.known: dict[str, bool] = {}
        for s in syllabus.order():
            prereqs_ok = all(self.known[p] for p in syllabus.skills[s].prereqs)
            self.known[s] = prereqs_ok and rng.random() < ability
        self.slip = rng.uniform(0.04, 0.16)
        self.guess = rng.uniform(0.2, 0.32)
        self.learn = rng.uniform(0.08, 0.3)

    def answer(self, skill: str, rng: random.Random) -> bool:
        return rng.random() < (1 - self.slip if self.known[skill] else self.guess)

    def practice(self, skill: str, rng: random.Random) -> None:
        if self.known[skill]:
            return
        ready = all(self.known[p] for p in self.syllabus.skills[skill].prereqs)
        if rng.random() < (self.learn if ready else 0.02):
            self.known[skill] = True


@dataclass
class DetectionResult:
    policy: str
    budget: int
    accuracy: float  # share of skills classified correctly (known vs not known)
    weak_recall: float  # of the truly unknown skills, the share flagged as not known
    weak_precision: float  # of the skills flagged as not known, the share truly unknown


def detection(
    syllabus: Syllabus, policy_name: str, budget: int, students: int = 1000, seed: int = 7, propagate: bool = False
) -> DetectionResult:
    """Placement test: no learning during the test; how well does the model recover the hidden state?"""
    policy = _policy(policy_name)
    acc, tp, fn, fp = [], 0, 0, 0
    for i in range(students):
        rng = random.Random(f"{seed}:{i}")
        student = SyntheticStudent(syllabus, rng)
        model = StudentModel(syllabus, propagate=propagate)
        for step in range(budget):
            skill = policy(model, rng, step)
            model.update(skill, student.answer(skill, rng), learn=False)
        right = 0
        for s, truly_known in student.known.items():
            predicted_known = model.mastery(s) >= 0.5
            right += predicted_known == truly_known
            tp += (not truly_known) and (not predicted_known)
            fn += (not truly_known) and predicted_known
            fp += truly_known and (not predicted_known)
        acc.append(right / len(student.known))
    label = policy_name + ("+graph" if propagate else "")
    return DetectionResult(label, budget, statistics.mean(acc), tp / max(tp + fn, 1), tp / max(tp + fp, 1))


@dataclass
class LearningResult:
    policy: str
    budget: int
    known_start: float
    known_end: float  # mean number of skills known after the session
    all_known: float  # share of students who know every skill at the end
    on_known: float  # share of questions on skills the student already knew (confirmation and review)
    not_ready: float  # share of questions on skills whose prerequisites the student did not know yet


def learning(
    syllabus: Syllabus, policy_name: str, budget: int = 120, students: int = 1000, seed: int = 11
) -> LearningResult:
    """Practice session: the student learns while answering. Does the policy spend questions well?"""
    policy = _policy(policy_name)
    start, end, full, on_known, not_ready = [], [], 0, 0, 0
    for i in range(students):
        rng = random.Random(f"{seed}:{i}")
        student = SyntheticStudent(syllabus, rng)
        model = StudentModel(syllabus)
        start.append(sum(student.known.values()))
        for step in range(budget):
            skill = policy(model, rng, step)
            ready = all(student.known[p] for p in syllabus.skills[skill].prereqs)
            on_known += student.known[skill]
            not_ready += (not student.known[skill]) and not ready
            model.update(skill, student.answer(skill, rng))
            student.practice(skill, rng)
        end.append(sum(student.known.values()))
        full += all(student.known.values())
    n = students * budget
    return LearningResult(
        policy_name, budget, statistics.mean(start), statistics.mean(end), full / students, on_known / n, not_ready / n
    )


def _policy(name: str) -> Policy:
    if name == "round-robin":
        return make_fixed_policy(per_skill=1)
    return POLICIES[name]
