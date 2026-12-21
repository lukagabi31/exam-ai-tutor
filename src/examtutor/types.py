"""Core data types shared by generators, the learner model and the tutor."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

LABELS = ("ა", "ბ", "გ", "დ")


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    topic: str
    prereqs: tuple[str, ...] = ()
    source: str = "generator"  # "generator" (parametric, verified) or "bank" (hand-written items)


@dataclass
class Option:
    label: str
    text: str
    correct: bool
    misconception: str | None = None  # tag of the typical mistake that produces this wrong answer
    feedback: str = ""  # what to tell a student who picked it


@dataclass
class Item:
    id: str
    skill: str
    difficulty: int
    stem: str
    options: list[Option]
    steps: list[str]  # step-by-step solution, last step states the answer
    answer: str  # text of the correct option
    params: dict = field(default_factory=dict)  # generator parameters, used by the independent verifier
    origin: str = "generator"  # generator | bank | llm-rewrite

    @property
    def correct_label(self) -> str:
        return next(o.label for o in self.options if o.correct)

    def option(self, label: str) -> Option:
        for o in self.options:
            if o.label == label:
                return o
        raise KeyError(label)

    def to_dict(self, reveal: bool = True) -> dict:
        d = asdict(self)
        if not reveal:
            d.pop("steps")
            d.pop("answer")
            d.pop("params")
            for o in d["options"]:
                o.pop("correct")
                o.pop("misconception")
                o.pop("feedback")
        return d
