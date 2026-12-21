import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from examtutor.cli import main
from examtutor.store import Store
from examtutor.tutor import MAX_ARROWS, REFILL_SECONDS, NoArrows, Tutor
from examtutor.web import make_handler


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def wrong_label(item):
    return next(o.label for o in item.options if not o.correct)


def test_session_flow_and_persistence(tmp_path):
    store = Store(tmp_path / "t.sqlite3")
    t = Tutor(store, "nino")
    item = t.next_item()
    assert t.next_item().id == item.id  # an open question stays open
    res = t.answer(item.correct_label)
    assert res["correct"] and res["mastery_after"] > res["mastery_before"]
    t2 = Tutor(store, "nino")  # a new session sees the saved state
    assert t2.step == 1 and t2.model.skills[item.skill].attempts == 1
    assert len(store.attempts("nino")) == 1


def test_latin_letters_are_accepted(tmp_path):
    t = Tutor(Store(tmp_path / "t.sqlite3"), "ana", arrows=False)
    item = t.next_item()
    latin = "abcd"["აბგდ".index(item.correct_label)]
    assert t.answer(latin)["correct"]


def test_arrows_run_out_and_refill(tmp_path):
    clock = Clock()
    t = Tutor(Store(tmp_path / "t.sqlite3"), "gio", clock=clock)
    for _ in range(MAX_ARROWS):
        item = t.next_item()
        t.answer(wrong_label(item))
    assert t.arrows == 0
    with pytest.raises(NoArrows):
        t.next_item()
    clock.t += REFILL_SECONDS + 1
    t.next_item()
    assert t.arrows == 1


def test_two_hints_mean_not_solved_alone(tmp_path):
    t = Tutor(Store(tmp_path / "t.sqlite3"), "luka", arrows=False)
    item = t.next_item()
    t.hint()
    t.hint()
    res = t.answer(item.correct_label)
    assert res["correct"] and res["mastery_after"] < res["mastery_before"] + 0.01


def test_progress_lists_weak_topics(tmp_path):
    t = Tutor(Store(tmp_path / "t.sqlite3"), "mari", arrows=False)
    for _ in range(8):
        t.answer(wrong_label(t.next_item()))
    p = t.progress()
    assert p["answered"] == 8 and p["weak"]
    assert {s["status"] for s in p["skills"]} <= {"mastered", "weak", "learning", "unseen"}


def test_web_api(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Store(tmp_path / "w.sqlite3"), None, None, True))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def post(path, body):
        req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())

    try:
        with urllib.request.urlopen(base + "/") as r:
            assert "AI რეპეტიტორი" in r.read().decode()
        nxt = post("/api/next", {"student": "test"})
        public = nxt["item"]
        assert "answer" not in public and all("correct" not in o for o in public["options"])
        assert post("/api/hint", {"student": "test"})["hint"]
        res = post("/api/answer", {"student": "test", "label": public["options"][0]["label"]})
        assert set(res) >= {"correct", "correct_label", "steps", "arrows"}
        with urllib.request.urlopen(base + "/api/progress?student=test") as r:
            assert json.loads(r.read())["answered"] == 1
    finally:
        server.shutdown()


def test_cli(tmp_path, capsys):
    assert main(["skills"]) == 0
    assert main(["generate", "probability", "-n", "1", "--solution", "--context", "village"]) == 0
    out = capsys.readouterr().out
    assert "ყუთში" in out and "პასუხი" in out
    assert main(["validate", "--seeds", "3"]) == 0
    assert main(["progress", "--db", str(tmp_path / "x.sqlite3"), "--student", "nobody"]) == 0
