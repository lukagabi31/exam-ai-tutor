from examtutor.evaluate import gate, guard_eval, item_quality, run_all, write_report
from examtutor.simulate import SyntheticStudent, detection, learning


def test_synthetic_students_respect_the_graph(syllabus):
    import random

    for i in range(200):
        st = SyntheticStudent(syllabus, random.Random(i))
        for s, known in st.known.items():
            if known:
                assert all(st.known[p] for p in syllabus.skills[s].prereqs)


def test_diagnostic_beats_random_on_detection(syllabus):
    rnd = detection(syllabus, "random", 26, students=300)
    diag = detection(syllabus, "diagnostic", 26, students=300, propagate=True)
    assert diag.accuracy > rnd.accuracy + 0.04


def test_adaptive_beats_random_on_learning(syllabus):
    rnd = learning(syllabus, "random", 120, students=300)
    ada = learning(syllabus, "adaptive", 120, students=300)
    assert ada.known_end > rnd.known_end + 1.0
    assert ada.not_ready < rnd.not_ready


def test_guard_eval_shape():
    g = guard_eval(seeds=3)
    assert g["clean_rewrites_accepted"] == 1.0
    assert g["rewrite_faults"]["change_number"]["rate"] == 1.0
    # documented blind spot: a flipped question keeps every number
    assert g["rewrite_faults"]["flip_question"]["rate"] == 0.0
    assert g["hint_faults"]["points_to_option"]["rate"] == 0.0


def test_full_eval_and_report(tmp_path):
    results = run_all(students=250, item_seeds=10)
    assert gate(results) == []
    path = write_report(results, tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "Weak-topic detection" in text and "PASS" in text
    assert (tmp_path / "results.json").exists()


def test_item_quality_counts():
    q = item_quality(seeds=5)
    assert q["items"] == 13 * 3 * 5
    assert q["structural_fail"] == 0 and q["checker_disagree"] == 0
