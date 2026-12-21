"""`tutor eval`: every offline experiment in one run, written as report.md + results.json.

1. Item quality: structural checks and independent re-solving of thousands of generated items.
2. Weak-topic detection: placement tests on synthetic students with a known hidden state.
3. Learning: practice sessions where synthetic students learn; how many skills do they end up knowing?
4. LLM guards: corrupted rewrites and hints (fault injection); how many does each guard stop?
"""

from __future__ import annotations

import json
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .items import NEAR_MISS, make_item
from .llm import FAULTS, HINT_FAULTS, MockLLM, inject, inject_hint, rewrite_stem, step_hint
from .simulate import detection, learning
from .syllabus import load_syllabus
from .validate import answer_leaks, check_item, check_rewrite, verify_answer

DETECTION_POLICIES = [("random", False), ("round-robin", False), ("diagnostic", False), ("diagnostic", True)]
LEARNING_POLICIES = ["random", "fixed", "round-robin", "adaptive"]


def item_quality(seeds: int = 200) -> dict:
    syl = load_syllabus()
    rows, total = [], Counter()
    for sid, skill in syl.skills.items():
        c = Counter()
        stems = set()
        for d in (1, 2, 3):
            for seed in range(seeds):
                item = make_item(sid, d, seed)
                c["items"] += 1
                c["structural_fail"] += bool(check_item(item))
                c["checker_disagree"] += bool(verify_answer(item))
                stems.add(item.stem)
                wrong = [o for o in item.options if not o.correct]
                c["distractors"] += len(wrong)
                c["named"] += sum(o.misconception not in (None, NEAR_MISS) for o in wrong)
        rows.append(
            {
                "skill": sid,
                "name": skill.name,
                "source": skill.source,
                "items": c["items"],
                "unique_stems": len(stems),
                "structural_fail": c["structural_fail"],
                "checker_disagree": c["checker_disagree"],
                "named_distractors": round(c["named"] / c["distractors"], 3),
            }
        )
        total.update(c)
    return {
        "per_skill": rows,
        "items": total["items"],
        "structural_fail": total["structural_fail"],
        "checker_disagree": total["checker_disagree"],
        "named_distractors": round(total["named"] / total["distractors"], 3),
    }


def guard_eval(seeds: int = 20) -> dict:
    syl = load_syllabus()
    mock = MockLLM()
    clean_ok, clean_n = 0, 0
    caught, applied = Counter(), Counter()
    hint_caught, hint_n = Counter(), Counter()
    for sid, skill in syl.skills.items():
        for seed in range(seeds):
            item = make_item(sid, 2, seed)
            h = step_hint(item, 2)
            for fault in HINT_FAULTS:
                hint_n[fault] += 1
                hint_caught[fault] += answer_leaks(inject_hint(fault, h, item), item)
            if skill.source == "bank":
                continue
            rw = rewrite_stem(item, mock, context=["village", "football", "market", "travel"][seed % 4])
            clean_n += 1
            clean_ok += rw.accepted
            for fault in FAULTS:
                bad = inject(fault, rw.stem, item)
                if bad is None:
                    continue
                applied[fault] += 1
                caught[fault] += bool(check_rewrite(item.stem, bad))
    return {
        "clean_rewrites_accepted": round(clean_ok / clean_n, 3),
        "clean_rewrites": clean_n,
        "rewrite_faults": {
            f: {"injected": applied[f], "caught": caught[f], "rate": round(caught[f] / applied[f], 3)}
            for f in FAULTS
            if applied[f]
        },
        "hint_faults": {
            f: {"injected": hint_n[f], "caught": hint_caught[f], "rate": round(hint_caught[f] / hint_n[f], 3)}
            for f in HINT_FAULTS
        },
    }


def run_all(students: int = 1000, seed: int = 101, item_seeds: int = 200) -> dict:
    syl = load_syllabus()
    t0 = time.time()
    det = [
        asdict(detection(syl, p, b, students, seed=seed, propagate=g))
        for b in (13, 26, 39)
        for p, g in DETECTION_POLICIES
    ]
    learn = [asdict(learning(syl, p, 120, students, seed=seed + 1)) for p in LEARNING_POLICIES]
    return {
        "config": {
            "students": students,
            "seed": seed,
            "item_seeds_per_difficulty": item_seeds,
            "skills": len(syl.skills),
        },
        "items": item_quality(item_seeds),
        "detection": det,
        "learning": learn,
        "guards": guard_eval(),
        "seconds": round(time.time() - t0, 1),
    }


def gate(results: dict) -> list[str]:
    """Regression thresholds for CI. Set below the observed values, so a real regression fails the build."""
    fails = []
    it = results["items"]
    if it["structural_fail"] or it["checker_disagree"]:
        fails.append(f"{it['structural_fail']} items failed checks, {it['checker_disagree']} disagree with checker")
    det = {(r["policy"], r["budget"]): r for r in results["detection"]}
    if det[("diagnostic+graph", 26)]["accuracy"] < det[("random", 26)]["accuracy"] + 0.05:
        fails.append("diagnostic placement is no longer clearly better than random at 26 questions")
    lrn = {r["policy"]: r for r in results["learning"]}
    if lrn["adaptive"]["known_end"] < lrn["random"]["known_end"] + 1.0:
        fails.append("adaptive practice is no longer clearly better than random")
    g = results["guards"]
    if g["clean_rewrites_accepted"] < 0.99:
        fails.append("the rewrite guard rejects clean rewrites")
    for f, r in g["rewrite_faults"].items():
        if f != "flip_question" and r["rate"] < 0.99:
            fails.append(f"rewrite guard misses {f}")
    for f in ("states_answer", "states_label"):
        if g["hint_faults"][f]["rate"] < 0.99:
            fails.append(f"hint guard misses {f}")
    return fails


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def write_report(results: dict, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    it, g = results["items"], results["guards"]
    cfg = results["config"]
    lines = [
        "# exam-ai-tutor evaluation report",
        "",
        f"{cfg['skills']} skills · {it['items']} generated items · {cfg['students']} synthetic students per "
        f"experiment · seed {cfg['seed']} · {results['seconds']} s",
        "",
        "## 1. Item quality",
        "",
        f"- Structural check failures: **{it['structural_fail']} / {it['items']}**",
        f"- Answer keys that disagree with the independent checker: **{it['checker_disagree']} / {it['items']}**",
        f"- Wrong options that come from a named misconception (rest are near-miss fillers): "
        f"**{_pct(it['named_distractors'])}**",
        "",
        "| Skill | Source | Items | Unique problems | Check fails | Checker disagrees | Named distractors |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in it["per_skill"]:
        lines.append(
            f"| {r['name']} (`{r['skill']}`) | {r['source']} | {r['items']} | {r['unique_stems']} | "
            f"{r['structural_fail']} | {r['checker_disagree']} | {_pct(r['named_distractors'])} |"
        )
    lines += [
        "",
        "## 2. Weak-topic detection (placement test, no learning)",
        "",
        "Accuracy = share of skills classified correctly as known / not known. Weak recall = share of truly "
        "unknown skills the tutor flags. Weak precision = share of flagged skills that are truly unknown.",
        "",
        "| Questions | Policy | Accuracy | Weak recall | Weak precision |",
        "|---:|---|---:|---:|---:|",
    ]
    for r in results["detection"]:
        lines.append(
            f"| {r['budget']} | {r['policy']} | {_pct(r['accuracy'])} | {_pct(r['weak_recall'])} | "
            f"{_pct(r['weak_precision'])} |"
        )
    lines += [
        "",
        "## 3. Learning (120-question practice session)",
        "",
        "| Policy | Skills known at start | Skills known at end | Students who know all 13 | "
        "Questions on already-known skills | Questions on not-yet-learnable skills |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in results["learning"]:
        lines.append(
            f"| {r['policy']} | {r['known_start']:.2f} | **{r['known_end']:.2f}** | {_pct(r['all_known'])} | "
            f"{_pct(r['on_known'])} | {_pct(r['not_ready'])} |"
        )
    lines += [
        "",
        "## 4. LLM guards (fault injection)",
        "",
        f"Clean rewrites accepted: **{_pct(g['clean_rewrites_accepted'])}** of {g['clean_rewrites']}.",
        "",
        "| Rewrite fault | Injected | Caught by the deterministic guard |",
        "|---|---:|---:|",
    ]
    for f, r in g["rewrite_faults"].items():
        lines.append(f"| `{f}` | {r['injected']} | {_pct(r['rate'])} |")
    lines += ["", "| Hint fault | Injected | Caught by the answer-leak guard |", "|---|---:|---:|"]
    for f, r in g["hint_faults"].items():
        lines.append(f"| `{f}` | {r['injected']} | {_pct(r['rate'])} |")
    fails = gate(results)
    lines += ["", "## Gate", "", "PASS" if not fails else "FAIL:\n\n" + "\n".join(f"- {f}" for f in fails), ""]
    path = out / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
