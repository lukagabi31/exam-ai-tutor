"""Which skill to ask about next.

- `random`: any skill, uniformly. The baseline.
- `fixed`: the syllabus in prerequisite order, a fixed number of questions per skill (a typical workbook).
- `adaptive`: practice mode (mastery learning). A skill unlocks once its prerequisites are mastered; among
  unlocked skills pick the least-mastered one;
  never the same skill three times in a row; every 6th question reviews the weakest mastered skill.
- `diagnostic`: placement mode. Pick the skill whose mastery estimate is most uncertain (closest to 0.5),
  so each answer tells us as much as possible.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from .learner import MASTERED, StudentModel

Policy = Callable[[StudentModel, random.Random, int], str]


def random_policy(model: StudentModel, rng: random.Random, step: int) -> str:
    return rng.choice(list(model.skills))


def make_fixed_policy(per_skill: int = 8) -> Policy:
    def fixed(model: StudentModel, rng: random.Random, step: int) -> str:
        order = model.syllabus.order()
        return order[(step // per_skill) % len(order)]

    return fixed


def adaptive_policy(model: StudentModel, rng: random.Random, step: int) -> str:
    skills = list(model.skills)
    recent = [s for s, _ in model.history[-2:]]
    blocked = recent[0] if len(recent) == 2 and recent[0] == recent[1] else None
    mastered = [s for s in skills if model.mastery(s) >= MASTERED]
    if step and step % 6 == 0 and mastered:
        return min(mastered, key=model.mastery)
    open_ = [s for s in skills if model.mastery(s) < MASTERED and s != blocked]
    ready = [s for s in open_ if model.ready(s, threshold=MASTERED)]
    pool = ready or open_ or skills
    low = min(model.mastery(s) for s in pool)
    return rng.choice([s for s in pool if model.mastery(s) <= low + 1e-9])


def diagnostic_policy(model: StudentModel, rng: random.Random, step: int) -> str:
    def uncertainty(s: str) -> float:
        return -abs(model.mastery(s) - 0.5) - 0.02 * model.skills[s].attempts

    best = max(uncertainty(s) for s in model.skills)
    return rng.choice([s for s in model.skills if uncertainty(s) >= best - 1e-9])


POLICIES: dict[str, Policy] = {
    "random": random_policy,
    "fixed": make_fixed_policy(),
    "adaptive": adaptive_policy,
    "diagnostic": diagnostic_policy,
}
