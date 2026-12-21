"""Student model: Bayesian Knowledge Tracing (BKT) per skill, plus a prerequisite-aware view of the graph.

BKT treats each skill as a hidden binary state (known / not known). After every answer it updates
P(known) with Bayes' rule, using a slip rate (wrong answer although known) and a guess rate (right answer
although not known; 0.25 for four options), then applies a learning transition. It is small, explainable
and works from the first answer, which matters for a student who has answered five questions, not five
hundred.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .syllabus import Syllabus

MASTERED = 0.95
WEAK = 0.4


@dataclass(frozen=True)
class BKTParams:
    p_init: float = 0.3
    p_learn: float = 0.15
    p_slip: float = 0.1
    p_guess: float = 0.25


@dataclass
class SkillState:
    p_known: float
    attempts: int = 0
    correct: int = 0
    misconceptions: dict[str, int] = field(default_factory=dict)


class StudentModel:
    def __init__(self, syllabus: Syllabus, params: BKTParams | None = None, propagate: bool = False):
        self.syllabus = syllabus
        self.params = params or BKTParams()
        self.propagate = propagate
        self.skills = {s: SkillState(self.params.p_init) for s in syllabus.skills}
        self.history: list[tuple[str, bool]] = []

    # -- inference
    def update(self, skill: str, correct: bool, misconception: str | None = None, learn: bool = True) -> None:
        st = self.skills[skill]
        pr = self.params
        p = st.p_known
        if correct:
            post = p * (1 - pr.p_slip) / (p * (1 - pr.p_slip) + (1 - p) * pr.p_guess)
        else:
            post = p * pr.p_slip / (p * pr.p_slip + (1 - p) * (1 - pr.p_guess))
        st.p_known = post + (1 - post) * pr.p_learn if learn else post
        st.attempts += 1
        st.correct += int(correct)
        if misconception:
            st.misconceptions[misconception] = st.misconceptions.get(misconception, 0) + 1
        self.history.append((skill, correct))
        if self.propagate:
            self._propagate(skill, correct)

    def _propagate(self, skill: str, correct: bool) -> None:
        """Soft evidence along the graph: solving a skill suggests its prerequisites are known,
        failing a prerequisite suggests skills that build on it are not known yet."""
        if correct:
            for pre in self.syllabus.skills[skill].prereqs:
                st = self.skills[pre]
                st.p_known += 0.3 * (1 - st.p_known) * self.skills[skill].p_known
        else:
            for dep in self.syllabus.dependents(skill):
                st = self.skills[dep]
                st.p_known -= 0.2 * st.p_known * (1 - self.skills[skill].p_known)

    # -- views
    def mastery(self, skill: str) -> float:
        return self.skills[skill].p_known

    def ready(self, skill: str, threshold: float = 0.6) -> bool:
        return all(self.mastery(p) >= threshold for p in self.syllabus.skills[skill].prereqs)

    def status(self, skill: str) -> str:
        st = self.skills[skill]
        if st.p_known >= MASTERED:
            return "mastered"
        if st.attempts == 0:
            return "unseen"
        if st.p_known < WEAK and st.attempts >= 2:
            return "weak"
        return "learning"

    def weak_skills(self) -> list[str]:
        """Weak skills, root causes first: a weak skill whose own prerequisite is weak is listed after it."""
        weak = [s for s in self.syllabus.order() if self.status(s) == "weak"]
        return sorted(weak, key=lambda s: (any(p in weak for p in self.syllabus.skills[s].prereqs), self.mastery(s)))

    def top_misconceptions(self, skill: str, n: int = 2) -> list[tuple[str, int]]:
        m = self.skills[skill].misconceptions
        return sorted(((k, v) for k, v in m.items() if v >= 2 and k != "near_miss"), key=lambda kv: -kv[1])[:n]

    def difficulty_for(self, skill: str) -> int:
        p = self.mastery(skill)
        return 1 if p < 0.45 else 2 if p < 0.8 else 3

    def to_dict(self) -> dict:
        return {
            s: {
                "p_known": round(st.p_known, 4),
                "attempts": st.attempts,
                "correct": st.correct,
                "misconceptions": st.misconceptions,
            }
            for s, st in self.skills.items()
        }

    @classmethod
    def from_dict(cls, syllabus: Syllabus, data: dict, **kw) -> StudentModel:
        m = cls(syllabus, **kw)
        for s, d in data.items():
            if s in m.skills:
                m.skills[s] = SkillState(d["p_known"], d["attempts"], d["correct"], dict(d.get("misconceptions", {})))
        return m
