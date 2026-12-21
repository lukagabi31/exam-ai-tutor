# exam-ai-tutor evaluation report

13 skills · 7800 generated items · 1000 synthetic students per experiment · seed 101 · 20.9 s

## 1. Item quality

- Structural check failures: **0 / 7800**
- Answer keys that disagree with the independent checker: **0 / 7800**
- Wrong options that come from a named misconception (rest are near-miss fillers): **94%**

| Skill | Source | Items | Unique problems | Check fails | Checker disagrees | Named distractors |
|---|---|---:|---:|---:|---:|---:|
| წილადები (`fractions`) | generator | 600 | 341 | 0 | 0 | 96% |
| პროცენტები (`percent`) | generator | 600 | 241 | 0 | 0 | 98% |
| თანმიმდევრული პროცენტული ცვლილება (`successive_percent`) | generator | 600 | 60 | 0 | 0 | 80% |
| შეფარდება და პროპორცია (`ratio`) | generator | 600 | 352 | 0 | 0 | 96% |
| წრფივი განტოლება (`linear_equation`) | generator | 600 | 581 | 0 | 0 | 98% |
| კვადრატული განტოლება (`quadratic`) | generator | 600 | 221 | 0 | 0 | 96% |
| არითმეტიკული პროგრესია (`arithmetic_progression`) | generator | 600 | 537 | 0 | 0 | 97% |
| ერთობლივი მუშაობის ამოცანები (`work_rate`) | generator | 600 | 171 | 0 | 0 | 94% |
| პითაგორას თეორემა (`pythagoras`) | generator | 600 | 72 | 0 | 0 | 99% |
| ალბათობა (`probability`) | generator | 600 | 206 | 0 | 0 | 97% |
| საშუალო არითმეტიკული (`average`) | generator | 600 | 599 | 0 | 0 | 97% |
| რიცხვითი მიმდევრობები (`number_sequence`) | generator | 600 | 237 | 0 | 0 | 74% |
| ვერბალური ანალოგიები (`verbal_analogy`) | bank | 600 | 10 | 0 | 0 | 100% |

## 2. Weak-topic detection (placement test, no learning)

Accuracy = share of skills classified correctly as known / not known. Weak recall = share of truly unknown skills the tutor flags. Weak precision = share of flagged skills that are truly unknown.

| Questions | Policy | Accuracy | Weak recall | Weak precision |
|---:|---|---:|---:|---:|
| 13 | random | 76% | 88% | 77% |
| 13 | round-robin | 80% | 73% | 93% |
| 13 | diagnostic | 78% | 94% | 77% |
| 13 | diagnostic+graph | 82% | 93% | 81% |
| 26 | random | 84% | 90% | 86% |
| 26 | round-robin | 89% | 93% | 90% |
| 26 | diagnostic | 92% | 95% | 92% |
| 26 | diagnostic+graph | 93% | 96% | 94% |
| 39 | random | 89% | 93% | 90% |
| 39 | round-robin | 90% | 98% | 87% |
| 39 | diagnostic | 95% | 97% | 95% |
| 39 | diagnostic+graph | 96% | 98% | 96% |

## 3. Learning (120-question practice session)

| Policy | Skills known at start | Skills known at end | Students who know all 13 | Questions on already-known skills | Questions on not-yet-learnable skills |
|---|---:|---:|---:|---:|---:|
| random | 4.90 | **10.40** | 21% | 62% | 15% |
| fixed | 4.90 | **10.96** | 29% | 68% | 6% |
| round-robin | 4.90 | **10.68** | 26% | 62% | 13% |
| adaptive | 4.90 | **12.40** | 75% | 64% | 1% |

## 4. LLM guards (fault injection)

Clean rewrites accepted: **100%** of 240.

| Rewrite fault | Injected | Caught by the deterministic guard |
|---|---:|---:|
| `drop_number` | 240 | 100% |
| `change_number` | 240 | 100% |
| `add_number` | 240 | 100% |
| `english` | 240 | 100% |
| `leak_answer` | 240 | 100% |
| `no_question` | 240 | 100% |
| `flip_question` | 200 | 0% |

| Hint fault | Injected | Caught by the answer-leak guard |
|---|---:|---:|
| `states_answer` | 260 | 100% |
| `states_label` | 260 | 100% |
| `points_to_option` | 260 | 0% |

## Gate

PASS
