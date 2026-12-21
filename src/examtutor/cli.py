"""Command line: tutor skills | generate | validate | practice | progress | serve | eval"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .evaluate import gate, item_quality, run_all, write_report
from .items import make_item
from .llm import CONTEXTS, MockLLM, ProviderError, get_provider, rewrite_stem
from .store import Store
from .syllabus import load_syllabus
from .tutor import NoArrows, Tutor

STATUS = {"mastered": "ათვისებულია", "weak": "სუსტი", "learning": "სწავლობს", "unseen": "ჯერ არ გიცდია"}


def _provider(spec: str | None):
    if spec and spec != "mock":
        print(f"[provider] {spec}: rewrites and hints go through this model, behind the guards", file=sys.stderr)
    return get_provider(spec)


def cmd_skills(args) -> int:
    syl = load_syllabus()
    for sid in syl.order():
        s = syl.skills[sid]
        pre = f"  ← {', '.join(s.prereqs)}" if s.prereqs else ""
        print(f"{sid:24} {s.name} ({syl.topics[s.topic]}){pre}")
    return 0


def cmd_generate(args) -> int:
    provider = _provider(args.provider) if args.context else None
    out = []
    for k in range(args.n):
        item = make_item(args.skill, args.difficulty, args.seed + k)
        if provider is not None:
            rw = rewrite_stem(item, provider, args.context)
            if rw.accepted:
                item.stem, item.origin = rw.stem, "llm-rewrite"
            elif not isinstance(provider, MockLLM):
                print(f"[rewrite rejected, original kept] {'; '.join(rw.problems)}", file=sys.stderr)
        if args.json:
            out.append(item.to_dict())
            continue
        print(f"\n[{item.id}] {item.stem}")
        for o in item.options:
            print(f"  {o.label}) {o.text}")
        if args.solution:
            print(f"  პასუხი: {item.correct_label}) {item.answer}")
            for s in item.steps:
                print(f"    - {s}")
            for o in item.options:
                if o.misconception:
                    print(f"    {o.label}) [{o.misconception}] {o.feedback}")
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_validate(args) -> int:
    q = item_quality(args.seeds)
    for r in q["per_skill"]:
        flag = "ok " if not (r["structural_fail"] or r["checker_disagree"]) else "ERR"
        print(
            f"{flag} {r['skill']:24} {r['items']:5} items  {r['unique_stems']:5} unique  "
            f"check fails {r['structural_fail']}  checker disagrees {r['checker_disagree']}"
        )
    bad = q["structural_fail"] + q["checker_disagree"]
    print(f"\n{q['items']} items, {bad} problems")
    return 1 if bad else 0


def cmd_practice(args) -> int:
    tutor = Tutor(
        Store(args.db),
        args.student,
        _provider(args.provider) if args.context else None,
        args.context,
        arrows=not args.no_arrows,
    )
    print("პასუხისთვის აკრიფეთ ა/ბ/გ/დ (ან a/b/c/d), მინიშნებისთვის ?, გასასვლელად q.\n")
    for _ in range(args.n):
        try:
            item = tutor.next_item()
        except NoArrows as exc:
            print(f"ისრები ამოგეწურათ. შემდეგი ისარი {exc.seconds_left / 60:.0f} წუთში დაბრუნდება.")
            break
        name = tutor.syllabus.skills[item.skill].name
        print(f"── {name} · სირთულე {item.difficulty} · ისრები {'🏹' * tutor.arrows}")
        print(item.stem)
        for o in item.options:
            print(f"  {o.label}) {o.text}")
        while True:
            try:
                choice = input("> ").strip()
            except EOFError:
                choice = "q"
            if choice.lower() == "q":
                _print_progress(tutor.progress())
                return 0
            if choice == "?":
                text, _ = tutor.hint()
                print(f"💡 {text}")
                continue
            try:
                res = tutor.answer(choice)
                break
            except KeyError:
                print("აკრიფეთ ა, ბ, გ ან დ.")
        if res["correct"]:
            print("✅ სწორია!")
        else:
            print(f"❌ სწორი პასუხია {res['correct_label']}) {res['answer']}.")
            if res["feedback"]:
                print(f"   {res['feedback']}")
        for s in res["steps"]:
            print(f"   - {s}")
        print(f"   ათვისება: {res['mastery_before']:.0%} → {res['mastery_after']:.0%}\n")
    _print_progress(tutor.progress())
    return 0


def _print_progress(p: dict) -> None:
    print(f"\n{p['student']}: ნაპასუხები {p['answered']}")
    for s in p["skills"]:
        bar = "█" * round(s["mastery"] * 10) + "░" * (10 - round(s["mastery"] * 10))
        miss = f"  ხშირი შეცდომა: {', '.join(m for m, _ in s['misconceptions'])}" if s["misconceptions"] else ""
        print(f"  {bar} {s['mastery']:4.0%}  {s['name']} ({STATUS[s['status']]}){miss}")
    if p["weak"]:
        print(f"\nსუსტი თემები (ჯერ ეს გაიმეორეთ): {', '.join(p['weak'])}")


def cmd_progress(args) -> int:
    _print_progress(Tutor(Store(args.db), args.student).progress())
    return 0


def cmd_serve(args) -> int:
    from .web import serve

    serve(
        Store(args.db),
        args.host,
        args.port,
        _provider(args.provider) if args.context else None,
        args.context,
        arrows=not args.no_arrows,
    )
    return 0


def cmd_eval(args) -> int:
    results = run_all(students=args.students, seed=args.seed, item_seeds=args.item_seeds)
    path = write_report(results, Path(args.out))
    print(path.read_text(encoding="utf-8"))
    fails = gate(results)
    if args.gate and fails:
        print("GATE FAILED:\n" + "\n".join(f"- {f}" for f in fails), file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tutor", description=__doc__)
    p.add_argument("--version", action="version", version=f"exam-ai-tutor {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("skills", help="list the skill graph").set_defaults(fn=cmd_skills)

    g = sub.add_parser("generate", help="generate problems for one skill")
    g.add_argument("skill")
    g.add_argument("-d", "--difficulty", type=int, default=2, choices=[1, 2, 3])
    g.add_argument("-n", type=int, default=3)
    g.add_argument("--seed", type=int, default=0)
    g.add_argument("--solution", action="store_true", help="show answer, steps and misconception feedback")
    g.add_argument("--json", action="store_true")
    g.add_argument("--context", choices=sorted(CONTEXTS), help="retell the problem in this context (LLM)")
    g.add_argument(
        "--provider", default="mock", help="mock | openai:MODEL | anthropic:MODEL | gemini:MODEL | ollama:MODEL"
    )
    g.set_defaults(fn=cmd_generate)

    v = sub.add_parser("validate", help="generate many items and check every one")
    v.add_argument("--seeds", type=int, default=200, help="seeds per skill and difficulty")
    v.set_defaults(fn=cmd_validate)

    for name, fn, hlp in (
        ("practice", cmd_practice, "practise in the terminal"),
        ("serve", cmd_serve, "run the web app"),
    ):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("--db", default="tutor.sqlite3")
        s.add_argument("--context", choices=sorted(CONTEXTS))
        s.add_argument("--provider", default="mock")
        s.add_argument("--no-arrows", action="store_true", help="unlimited mistakes")
        if name == "practice":
            s.add_argument("--student", default="student")
            s.add_argument("-n", type=int, default=10)
        else:
            s.add_argument("--host", default="127.0.0.1")
            s.add_argument("--port", type=int, default=8000)
        s.set_defaults(fn=fn)

    pr = sub.add_parser("progress", help="show a student's mastery per skill")
    pr.add_argument("--student", default="student")
    pr.add_argument("--db", default="tutor.sqlite3")
    pr.set_defaults(fn=cmd_progress)

    e = sub.add_parser("eval", help="run all offline experiments and write a report")
    e.add_argument("--out", default="reports/latest")
    e.add_argument("--students", type=int, default=1000)
    e.add_argument("--seed", type=int, default=101)
    e.add_argument("--item-seeds", type=int, default=200)
    e.add_argument("--gate", action="store_true", help="exit 1 if a regression threshold is broken")
    e.set_defaults(fn=cmd_eval)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except ProviderError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
