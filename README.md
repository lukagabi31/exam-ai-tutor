# exam-ai-tutor

[![CI](https://github.com/lukagabi31/exam-ai-tutor/actions/workflows/ci.yml/badge.svg)](https://github.com/lukagabi31/exam-ai-tutor/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**An AI tutor for the Georgian national university entrance exams (ერთიანი ეროვნული გამოცდები).** It
generates practice problems in Georgian, explains every solution step by step, tells the student *which
mistake* a wrong answer comes from, and tracks each student's weak topics to decide what to practise next.

It is the technical core of **arrownull**, a planned exam-prep platform for students in Georgia's villages and
regions, where a private tutor costs 200–300 GEL per subject per month.

```text
$ tutor practice --student nino
── პროცენტები · სირთულე 2 · ისრები 🏹🏹🏹🏹🏹
პროდუქტის ფასი 600 ლარი იყო. ფასი 40%-ით გაიზარდა. რამდენი ლარი ღირს პროდუქტი ახლა?
  ა) 640
  ბ) 360
  გ) 840
  დ) 240
> დ
❌ სწორი პასუხია გ) 840.
   მხოლოდ ცვლილების ოდენობა გამოთვალეთ და საწყის ფასს არ მიუმატეთ.
   - 600-ის 40% = 600 · 40/100 = 240 ლარი.
   - ფასი გაიზარდა: 600 + 240 = 840 ლარი.
   - შემოწმება: 600 · 1,4 = 840.
   - პასუხი: 840 ლარი.
   ათვისება: 30% → 20%
```

## The design rule: the LLM never decides what is correct

An exam tutor that is wrong 2% of the time teaches 2% wrong maths, and a student preparing alone cannot tell
which 2%. So the parts that must be right are not left to a language model:

| Job | Done by | Why |
|---|---|---|
| Problem and answer key | Parametric generators (12 skills) and a hand-written bank | Exact arithmetic, reproducible from a seed |
| Checking the answer key | An **independent checker** per skill that re-solves by another method | A bug in one method shows up as a disagreement |
| Wrong options | Named **misconceptions** ("added the percentages", "forgot to divide by 2") | A wrong answer becomes a diagnosis with targeted feedback |
| What to practise next | Bayesian Knowledge Tracing over a prerequisite graph | Explainable, works from the first answer |
| Retelling a problem as a story about the student's village, football team or market | LLM, behind a deterministic guard (+ an optional solver check) | Engaging, and the guard keeps the maths unchanged |
| Socratic hints | LLM, behind an answer-leak guard, with a step-based fallback | Helpful, never gives the answer away |

Everything runs offline with no API key: generators, checker, student model, terminal and web app, and the
evaluation. A real model (OpenAI, Anthropic, Gemini or a local Ollama model) only adds the story rewrites and
the hints.

## How it works

```mermaid
flowchart LR
    S[Skill graph<br/>13 skills · 5 topics<br/>prerequisites] --> P{Policy<br/>diagnostic / adaptive}
    M[Student model<br/>BKT per skill<br/>+ misconception counts] --> P
    P -->|skill + difficulty| G[Generator<br/>problem · key · steps ·<br/>misconception distractors]
    G --> V{Checks<br/>structure + independent<br/>re-solve}
    V -->|fails: next seed| G
    V --> R[LLM story rewrite<br/>optional]
    R --> RG{Rewrite guard<br/>numbers · language ·<br/>question · no answer}
    RG -->|rejected: original| Q[Question]
    RG --> Q
    Q --> A[Student answers<br/>or asks for a hint]
    A --> H[Hint: LLM + leak guard<br/>or solution steps]
    A --> F[Feedback: the mistake +<br/>step-by-step solution]
    F --> M
```

1. **Skill graph** (`src/examtutor/data/syllabus.yaml`): fractions, percentages, successive percentage changes,
   ratio, linear and quadratic equations, arithmetic progressions, work-rate problems, Pythagoras, probability,
   averages, number sequences and verbal analogies (the last two from the general-skills paper). Prerequisites
   form a DAG: percentages need fractions, quadratics need linear equations, and so on.
2. **Generators** (`generators.py`): each skill produces a problem at difficulty 1–3 from a seed, the exact
   answer (Python `Fraction`, never floats), a Georgian step-by-step solution and three wrong answers, each
   computed from a *named mistake* with feedback for the student who makes it.
3. **Independent checkers**: each generator has a second solver that uses a different method: substitution
   over a range for equations, enumerating all 36 outcomes for dice, brute-force splitting for ratios, the
   textbook "units" method for work-rate problems, fitting second differences for sequences. An item is shown
   only if both agree and it passes the structural checks (4 distinct options, exactly one correct, Georgian
   text, the last step states the answer, every wrong option has feedback).
4. **Student model** (`learner.py`): Bayesian Knowledge Tracing per skill, plus per-skill counts of the
   misconceptions behind the student's wrong answers. Weak topics are listed root causes first: if both
   fractions and percentages are weak, fractions come first.
5. **Policies** (`policy.py`): `diagnostic` for a placement test (ask where the model is least certain),
   `adaptive` for practice (mastery learning: a skill unlocks when its prerequisites are mastered; the least
   mastered unlocked skill goes next; spaced review of mastered skills).
6. **Arrows** 🏹: as in the arrownull design, a student has 5 arrows, loses one per mistake and gets one back
   every 4 hours (`--no-arrows` turns this off).

## Results

All numbers are from `tutor eval` (seed 101, 1,000 synthetic students per experiment), the report is in
[`reports/sample/report.md`](reports/sample/report.md), and CI reruns it on every push.

**Item quality.** 7,800 generated items (13 skills × 3 difficulties × 200 seeds): **0** structural failures,
**0** disagreements between answer key and independent checker. 94% of wrong options come from a named
misconception; the rest are near-miss fillers used when two misconceptions lead to the same number.

**Weak-topic detection** (placement test; synthetic students with a known hidden state):

| Questions | Random | Round-robin | Diagnostic | Diagnostic + graph |
|---:|---:|---:|---:|---:|
| 13 (1 per skill) | 76% | 80% | 78% | **82%** |
| 26 | 84% | 89% | 92% | **93%** |
| 39 | 89% | 90% | 95% | **96%** |

Share of skills classified correctly as known / not known. With one question per skill, asking each skill
once (round-robin) beats chasing uncertainty; from two questions per skill on, the diagnostic policy wins,
and soft evidence along the prerequisite graph adds 1–4 points.

**Learning** (120-question practice session; synthetic students learn a skill only once its prerequisites are
known):

| Policy | Skills known at the end (of 13) | Students who know all 13 | Questions on not-yet-learnable skills |
|---|---:|---:|---:|
| Random | 10.40 | 21% | 15% |
| Fixed workbook order | 10.96 | 29% | 6% |
| **Adaptive (mastery learning)** | **12.40** | **75%** | **1%** |

**LLM guards** (fault injection: clean rewrites and hints are corrupted the way a model might corrupt them):

| Fault | Caught |
|---|---:|
| Rewrite drops, changes or adds a number | 100% |
| Rewrite switches to English, states the answer, or loses the question | 100% |
| Rewrite keeps every number but changes the question ("larger" → "smaller") | **0%** |
| Hint states the answer value or the option letter | 100% |
| Hint points at the answer by position ("look at the second option") | **0%** |
| Clean rewrites wrongly rejected | 0% |

The two 0% rows are the point of measuring: a deterministic guard cannot see a flipped question, which is why
`rewrite_stem(..., solver=...)` exists. A second model call must solve the rewritten problem and pick the same
option as the answer key, or the original statement is used. That check needs a real model, so it is tested
with a scripted fake model, not measured here.

Real-model results are not included: they depend on the model and the day. Run them with your own keys (below).

## Quickstart

```bash
git clone https://github.com/lukagabi31/exam-ai-tutor.git
cd exam-ai-tutor
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

tutor skills                                   # the skill graph
tutor generate quadratic -d 3 -n 2 --solution  # problems with answers, steps and misconception feedback
tutor practice --student nino                  # practise in the terminal
tutor serve                                    # web app on http://127.0.0.1:8000
tutor progress --student nino                  # mastery per skill and weak topics
tutor validate                                 # generate and check 7,800 items
tutor eval --out reports/latest --gate         # all experiments + report
pytest
```

### With a real model

```bash
export OPENAI_API_KEY=...   # or ANTHROPIC_API_KEY / GEMINI_API_KEY; Ollama needs no key
tutor generate percent -n 3 --context village --provider openai:gpt-4o-mini
tutor serve --context football --provider anthropic:claude-haiku-4-5
tutor practice --context travel --provider ollama:llama3.1
```

With `--context`, problems are retold in that setting (`village`, `football`, `market`, `travel`) and hints come
from the model. Rejected rewrites and leaky hints fall back to the original problem and the solution steps.

### Web app

`tutor serve` runs a single-page app on the Python standard library (no framework, no build step): one problem
at a time, hints, the solution after each answer, arrows, and mastery bars per skill with weak topics marked.
The API (`/api/next`, `/api/answer`, `/api/hint`, `/api/progress`) never sends the answer key or the solution
before the student answers. Progress is kept in a local SQLite file.

## Project structure

```text
src/examtutor/
  data/             syllabus.yaml (skill graph), verbal_analogy.yaml (hand-written items)
  generators.py     12 parametric generators with misconception distractors + independent checkers
  items.py          drafts -> 4-option items (ა ბ გ დ), dedup, near-miss fallback
  validate.py       structural checks, re-solving, rewrite guard, answer-leak guard
  learner.py        Bayesian Knowledge Tracing, graph propagation, weak topics, misconceptions
  policy.py         random / fixed / adaptive / diagnostic
  llm.py            providers (mock, OpenAI, Anthropic, Gemini, Ollama), guarded rewrite and hints, fault injection
  tutor.py          a tutoring session (used by the terminal and the web app), arrows
  store.py          SQLite progress
  web.py, web/      web app
  simulate.py       synthetic students, detection and learning experiments
  evaluate.py       `tutor eval`: all experiments, report, CI gate
  cli.py            tutor skills | generate | validate | practice | progress | serve | eval
tests/              81 tests
docs/methodology.md how each part works, the experiments, and where the tool can be wrong
```

## Limitations

- **Synthetic students are a model, not children.** They show that the policies do what they are designed to
  do under stated assumptions; they cannot show that real students learn more. The BKT parameters are
  defaults, not fitted to real answer logs. See [methodology](docs/methodology.md#limitations) for what a study
  with real students would need.
- **Coverage.** 13 skills from the maths and general-skills papers. Georgian language and literature, the first
  subject planned for arrownull, needs a different approach (a reviewed item bank plus LLM-generated items with
  human review) and is not here yet.
- **All items are original.** Problems are generated or written for this project; none come from past exam papers.
- **Number sequences** can have more than one defensible next term; the generator only uses five rule types and
  shows five terms so the intended rule is the simplest one, but a clever student may find another.

## License

MIT
