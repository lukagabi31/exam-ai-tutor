"""`tutor serve`: a small web app on the standard library (no framework, no build step).

API (JSON): POST /api/next, /api/answer, /api/hint with {"student": ...}; GET /api/progress?student=...
Answers and solutions are sent only after the student answers.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs, urlparse

from .llm import Provider
from .store import Store
from .tutor import NoArrows, Tutor


def make_handler(store: Store, provider: Provider | None, context: str | None, arrows: bool):
    lock = threading.Lock()
    page = resources.files("examtutor").joinpath("web", "index.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:  # keep the console quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data: dict) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode())

        def _tutor(self, student: str) -> Tutor:
            student = (student or "").strip()[:40]
            if not student:
                raise ValueError("student name is required")
            return Tutor(store, student, provider, context, arrows=arrows)

        def do_GET(self) -> None:
            url = urlparse(self.path)
            if url.path == "/":
                return self._send(200, page, "text/html; charset=utf-8")
            if url.path == "/api/progress":
                try:
                    with lock:
                        return self._json(200, self._tutor(parse_qs(url.query).get("student", [""])[0]).progress())
                except ValueError as exc:
                    return self._json(400, {"error": str(exc)})
            self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            try:
                length = min(int(self.headers.get("Content-Length", 0)), 10_000)
                body = json.loads(self.rfile.read(length) or b"{}")
                with lock:
                    tutor = self._tutor(body.get("student", ""))
                    if self.path == "/api/next":
                        item = tutor.next_item()
                        return self._json(
                            200,
                            {
                                "item": item.to_dict(reveal=False),
                                "arrows": tutor.arrows,
                                "skill_name": tutor.syllabus.skills[item.skill].name,
                            },
                        )
                    if self.path == "/api/answer":
                        return self._json(200, tutor.answer(str(body.get("label", ""))))
                    if self.path == "/api/hint":
                        text, source = tutor.hint()
                        return self._json(200, {"hint": text, "source": source})
            except NoArrows as exc:
                return self._json(429, {"error": "no_arrows", "minutes": round(exc.seconds_left / 60)})
            except (ValueError, KeyError, RuntimeError) as exc:
                return self._json(400, {"error": str(exc)})
            self._json(404, {"error": "not found"})

    return Handler


def serve(
    store: Store,
    host: str = "127.0.0.1",
    port: int = 8000,
    provider: Provider | None = None,
    context: str | None = None,
    arrows: bool = True,
) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(store, provider, context, arrows))
    print(f"exam-ai-tutor: http://{host}:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
