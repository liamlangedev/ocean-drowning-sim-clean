"""Loopback-only local review API for saved assistance runs."""

from __future__ import annotations

from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

from ocean_sim.ui import asset, pipeline_page
from ..storage import RunStore


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path.name}:{number}: invalid JSONL") from exc
        if not isinstance(value, dict):
            raise ValueError(f"{path.name}:{number}: record must be an object")
        rows.append(value)
    return rows


class AssistHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, root: Path, **kwargs):
        self.root = root.resolve()
        self.store = RunStore(self.root)
        super().__init__(*args, **kwargs)

    def _reply(self, status: int, value: dict):
        body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._bytes(body, "application/json; charset=utf-8", status)

    def _bytes(self, body: bytes, mime: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _static(self, path: Path, mime: str):
        self._bytes(path.read_bytes(), mime)

    def do_GET(self):
        route = urlsplit(self.path).path
        try:
            if route == "/api/run":
                path = self.root / "run.json"
                self._reply(200, {"run": json.loads(path.read_text(encoding="utf-8"))})
            elif route == "/api/events":
                self._reply(200, {"events": _jsonl(self.root / "events.jsonl")})
            elif route == "/api/frames":
                self._reply(200, {"frames": _jsonl(self.root / "frames.jsonl")})
            elif route == "/api/decisions":
                self._reply(200, {"decisions": _jsonl(self.root / "decisions.jsonl")})
            elif route in ("/", "/index.html"):
                self._static(Path(__file__).with_name("index.html"), "text/html; charset=utf-8")
            elif route == "/runtime/assist_web/app.js":
                self._static(Path(__file__).with_name("app.js"), "text/javascript; charset=utf-8")
            elif route == "/pipeline.html":
                page, mime = pipeline_page()
                self._bytes(page, mime)
            elif route.startswith("/ui/"):
                name = route.removeprefix("/ui/")
                data, mime = asset(name)
                self._bytes(data, mime)
            else:
                self._reply(404, {"error": "not found"})
        except FileNotFoundError:
            self._reply(404, {"error": "run metadata missing"})
        except (OSError, ValueError, TypeError) as exc:
            self._reply(500, {"error": str(exc)})

    def do_POST(self):
        if urlsplit(self.path).path != "/api/decisions":
            self._reply(404, {"error": "not found"})
            return
        origin = self.headers.get("Origin")
        expected = f"http://{self.headers.get('Host', '')}"
        if not origin or origin != expected or not expected.startswith("http://127.0.0.1:"):
            self._reply(403, {"error": "same-origin loopback requests only"})
            return
        if self.headers.get_content_type() != "application/json":
            self._reply(415, {"error": "application/json required"})
            return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if length < 0 or length > 16_384:
                self._reply(413, {"error": "invalid request size"})
                return
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict) or set(data) - {"event_id", "action", "comment"}:
                raise ValueError("invalid decision schema")
            event_ids = {row.get("event_id") for row in _jsonl(self.root / "events.jsonl")}
            if data.get("event_id") not in event_ids:
                raise ValueError("unknown event_id")
            decision = self.store.record_decision(data.get("event_id"), data.get("action"), data.get("comment", ""))
            self._reply(201, {"decision": decision})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._reply(400, {"error": str(exc)})
        except OSError:
            self._reply(500, {"error": "decision could not be saved"})


def serve(root: str | Path, port: int = 8094) -> ThreadingHTTPServer:
    root = Path(root).resolve()
    return ThreadingHTTPServer(("127.0.0.1", port), partial(AssistHandler, root=root))
