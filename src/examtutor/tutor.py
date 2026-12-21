"""A tutoring session: picks the next problem, checks answers, explains, updates the student model.

Used by the terminal (`tutor practice`) and the web app (`tutor serve`). Includes the "arrows" from the
arrownull design: a student has 5 arrows, loses one per wrong answer and gets one back every 4 hours.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable

from .items import make_item
from .learner import StudentModel
from .llm import Provider, hint, rewrite_stem
from .policy import POLICIES
from .store import Store
from .syllabus import load_syllabus
from .types import Item, Option
from .validate import check_item, verify_answer

MAX_ARROWS = 5
REFILL_SECONDS = 4 * 3600
LABEL_ALIASES = {"a": "ა", "b": "ბ", "c": "გ", "d": "დ", "1": "ა", "2": "ბ", "3": "გ", "4": "დ"}


class NoArrows(Exception):
    def __init__(self, seconds_left: float):
        super().__init__(f"no arrows left; next one in {seconds_left / 60:.0f} min")
        self.seconds_left = seconds_left


def item_from_dict(d: dict) -> Item:
    return Item(**{**d, "options": [Option(**o) for o in d["options"]]})


class Tutor:
    def __init__(
        self,
        store: Store,
        student: str,
        provider: Provider | None = None,
        context: str | None = None,
        policy: str = "adaptive",
        arrows: bool = True,
        clock: Callable[[], float] = time.time,
    ):
        self.store, self.student = store, student
        self.provider, self.context = provider, context
        self.policy = POLICIES[policy]
        self.use_arrows = arrows
        self.clock = clock
        self.syllabus = load_syllabus()
        state = store.load(student) or {}
        self.model = StudentModel.from_dict(self.syllabus, state.get("model", {}))
        self.model.history = [tuple(h) for h in state.get("history", [])]
        self.step = state.get("step", 0)
        self.arrows = state.get("arrows", MAX_ARROWS)
        self.arrows_at = state.get("arrows_at", clock())
        self.pending: dict | None = state.get("pending")
        self.hints_used = state.get("hints_used", 0)

    # -- persistence
    def _save(self) -> None:
        self.store.save(
            self.student,
            {
                "model": self.model.to_dict(),
                "history": self.model.history[-50:],
                "step": self.step,
                "arrows": self.arrows,
                "arrows_at": self.arrows_at,
                "pending": self.pending,
                "hints_used": self.hints_used,
            },
        )

    def _refill(self) -> None:
        now = self.clock()
        if self.arrows >= MAX_ARROWS:
            self.arrows_at = now
            return
        gained = int((now - self.arrows_at) // REFILL_SECONDS)
        if gained:
            self.arrows = min(MAX_ARROWS, self.arrows + gained)
            self.arrows_at += gained * REFILL_SECONDS

    # -- session
    def next_item(self) -> Item:
        if self.pending:
            return item_from_dict(self.pending)
        self._refill()
        if self.use_arrows and self.arrows <= 0:
            raise NoArrows(self.arrows_at + REFILL_SECONDS - self.clock())
        rng = random.Random(f"{self.student}:{self.step}")
        skill = self.policy(self.model, rng, self.step)
        difficulty = self.model.difficulty_for(skill)
        base = rng.randrange(10**6)
        for k in range(5):  # never show an item that fails a check; try the next seed instead
            item = make_item(skill, difficulty, base + k)
            if not check_item(item) and not verify_answer(item):
                break
        else:
            raise RuntimeError(f"could not generate a valid item for {skill}")
        if self.provider is not None and self.context:
            rw = rewrite_stem(item, self.provider, self.context)
            if rw.accepted:
                item.stem, item.origin = rw.stem, "llm-rewrite"
        self.pending = item.to_dict()
        self.hints_used = 0
        self._save()
        return item

    def hint(self, level: int | None = None) -> tuple[str, str]:
        if not self.pending:
            raise RuntimeError("no open question")
        self.hints_used += 1
        self._save()
        return hint(item_from_dict(self.pending), level or self.hints_used, self.provider)

    def answer(self, label: str) -> dict:
        if not self.pending:
            raise RuntimeError("no open question")
        label = LABEL_ALIASES.get(label.strip().lower(), label.strip())
        item = item_from_dict(self.pending)
        chosen = item.option(label)
        before = self.model.mastery(item.skill)
        # an answer after two hints is still recorded, but counts as a wrong answer for the model:
        # the student did not solve it alone
        solved_alone = chosen.correct and self.hints_used < 2
        self.model.update(item.skill, solved_alone, chosen.misconception)
        if not chosen.correct and self.use_arrows:
            self._refill()
            if self.arrows == MAX_ARROWS:
                self.arrows_at = self.clock()
            self.arrows -= 1
        self.store.log(
            self.student, self.pending, label, chosen.correct, chosen.misconception, self.hints_used, self.clock()
        )
        self.step += 1
        self.pending = None
        self._save()
        return {
            "correct": chosen.correct,
            "correct_label": item.correct_label,
            "answer": item.answer,
            "feedback": chosen.feedback,
            "misconception": chosen.misconception,
            "steps": item.steps,
            "skill": item.skill,
            "mastery_before": round(before, 3),
            "mastery_after": round(self.model.mastery(item.skill), 3),
            "arrows": self.arrows,
        }

    def progress(self) -> dict:
        skills = []
        for sid in self.syllabus.order():
            s = self.syllabus.skills[sid]
            st = self.model.skills[sid]
            skills.append(
                {
                    "id": sid,
                    "name": s.name,
                    "topic": self.syllabus.topics[s.topic],
                    "mastery": round(st.p_known, 3),
                    "status": self.model.status(sid),
                    "attempts": st.attempts,
                    "correct": st.correct,
                    "misconceptions": self.model.top_misconceptions(sid),
                }
            )
        return {
            "student": self.student,
            "answered": self.step,
            "arrows": self.arrows,
            "skills": skills,
            "weak": [self.syllabus.skills[s].name for s in self.model.weak_skills()],
        }
