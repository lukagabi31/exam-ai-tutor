"""Loading and validating the skill graph."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from importlib import resources

import yaml

from .types import Skill


class SyllabusError(ValueError):
    pass


@dataclass(frozen=True)
class Syllabus:
    topics: dict[str, str]
    skills: dict[str, Skill]

    def order(self) -> list[str]:
        """Skills in a prerequisite-respecting order (stable: file order among ready skills)."""
        done: list[str] = []
        pending = list(self.skills)
        while pending:
            ready = [s for s in pending if all(p in done for p in self.skills[s].prereqs)]
            if not ready:
                raise SyllabusError(f"prerequisite cycle among: {', '.join(pending)}")
            done.append(ready[0])
            pending.remove(ready[0])
        return done

    def dependents(self, skill: str) -> list[str]:
        return [s.id for s in self.skills.values() if skill in s.prereqs]


def _read(name: str) -> dict:
    return yaml.safe_load(resources.files("examtutor").joinpath("data", name).read_text(encoding="utf-8"))


@cache
def load_syllabus() -> Syllabus:
    raw = _read("syllabus.yaml")
    topics = dict(raw["topics"])
    skills: dict[str, Skill] = {}
    for entry in raw["skills"]:
        sid = entry["id"]
        if sid in skills:
            raise SyllabusError(f"duplicate skill {sid}")
        if entry["topic"] not in topics:
            raise SyllabusError(f"{sid}: unknown topic {entry['topic']}")
        skills[sid] = Skill(
            sid, entry["name"], entry["topic"], tuple(entry.get("prereqs", [])), entry.get("source", "generator")
        )
    for s in skills.values():
        for p in s.prereqs:
            if p not in skills:
                raise SyllabusError(f"{s.id}: unknown prerequisite {p}")
    syl = Syllabus(topics, skills)
    syl.order()  # raises on cycles
    return syl


@cache
def load_bank(skill: str) -> dict:
    return _read(f"{skill}.yaml")
