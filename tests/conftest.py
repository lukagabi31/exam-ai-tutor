import pytest

from examtutor.syllabus import load_syllabus


@pytest.fixture(scope="session")
def syllabus():
    return load_syllabus()


class FakeLLM:
    """A scripted model: returns canned text per system prompt, records calls."""

    name = "fake:model"

    def __init__(self, rewrite=None, hint=None, solve=None):
        self.replies = {"rewrite": rewrite, "hint": hint, "solve": solve}
        self.calls = []

    def complete(self, system: str, user: str) -> str:
        from examtutor.llm import HINT_SYSTEM, REWRITE_SYSTEM, SOLVE_SYSTEM

        kind = {REWRITE_SYSTEM: "rewrite", HINT_SYSTEM: "hint", SOLVE_SYSTEM: "solve"}[system]
        self.calls.append((kind, user))
        reply = self.replies[kind]
        return reply(user) if callable(reply) else reply


@pytest.fixture
def fake_llm():
    return FakeLLM
