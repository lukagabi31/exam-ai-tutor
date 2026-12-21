"""Turn generator drafts and hand-written bank entries into multiple-choice items."""

from __future__ import annotations

import random
from fractions import Fraction

from .fmt import num
from .generators import GENERATORS, Draft
from .syllabus import load_bank, load_syllabus
from .types import LABELS, Item, Option

NEAR_MISS = "near_miss"


def make_item(skill: str, difficulty: int = 2, seed: int = 0) -> Item:
    """Deterministic: the same (skill, difficulty, seed) always gives the same item."""
    if difficulty not in (1, 2, 3):
        raise ValueError("difficulty must be 1, 2 or 3")
    syl = load_syllabus()
    if skill not in syl.skills:
        raise KeyError(f"unknown skill {skill!r}")
    rng = random.Random(f"{skill}:{difficulty}:{seed}")
    item_id = f"{skill}-d{difficulty}-s{seed}"
    if syl.skills[skill].source == "bank":
        return _bank_item(skill, rng, item_id, difficulty)
    draft = GENERATORS[skill](rng, difficulty)
    return _from_draft(skill, draft, rng, item_id, difficulty)


def _from_draft(skill: str, draft: Draft, rng: random.Random, item_id: str, difficulty: int) -> Item:
    def text(v) -> str:
        return v if isinstance(v, str) else num(Fraction(v), draft.style)

    answer = text(draft.answer)
    options = [Option("", answer, True)]
    seen = {answer}
    for w in draft.wrong:
        t = text(w.value)
        if t not in seen:
            seen.add(t)
            options.append(Option("", t, False, w.misconception, w.feedback))
    # Two misconceptions can lead to the same number, or to the right answer by accident. Fill the gaps with
    # near misses so every item still has four distinct options.
    if len(options) < 4 and draft.near:
        for v in draft.near(Fraction(draft.answer)):
            t = text(v)
            if t not in seen and len(options) < 4:
                seen.add(t)
                options.append(Option("", t, False, NEAR_MISS, "გამოთვლის შეცდომა. გადაამოწმეთ თითოეული ნაბიჯი."))
    k = 2
    while len(options) < 4:  # last resort, keeps the invariant even for unusual parameters
        t = text(Fraction(draft.answer) + k)
        k += 1
        if t not in seen:
            seen.add(t)
            options.append(Option("", t, False, NEAR_MISS, "გამოთვლის შეცდომა. გადაამოწმეთ თითოეული ნაბიჯი."))
    options = options[:4]
    rng.shuffle(options)
    for label, o in zip(LABELS, options, strict=True):
        o.label = label
    return Item(item_id, skill, difficulty, draft.stem, options, draft.steps, answer, draft.params)


def _bank_item(skill: str, rng: random.Random, item_id: str, difficulty: int) -> Item:
    bank = load_bank(skill)
    idx = rng.randrange(len(bank["items"]))
    entry = bank["items"][idx]
    opts = []
    for o in entry["options"]:
        why = o.get("why", "")
        fb = f"ამ წყვილში სხვა მიმართებაა: {why}. მოცემულ წყვილში კი — {entry['relation']}." if why else ""
        opts.append(Option("", o["text"], bool(o.get("correct")), None if o.get("correct") else "wrong_relation", fb))
    rng.shuffle(opts)
    for label, o in zip(LABELS, opts, strict=True):
        o.label = label
    answer = next(o.text for o in opts if o.correct)
    steps = [
        f"დავადგინოთ მიმართება მოცემულ წყვილში ({entry['pair']}): {entry['relation']}.",
        "შევამოწმოთ, რომელ წყვილშია იგივე მიმართება და იგივე რიგი.",
        f"პასუხი: {answer}.",
    ]
    stem = bank["stem"].format(pair=entry["pair"])
    return Item(f"{skill}-b{idx}", skill, difficulty, stem, opts, steps, answer, {"bank_index": idx}, origin="bank")
