import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from showcase import showcase
from store import connect

HOST = "127.0.0.1"
PORT = int(os.environ.get("V2_PORT") or 8776)
STATIC = Path(__file__).resolve().parent / "static" / "index.html"


def page() -> bytes:
    conn = connect()
    tasks, found = showcase(conn)
    conn.close()
    rows = []
    for row in found:
        item = dict(row)
        item["location"] = item.pop("raw_location", "")
        if item.get("carried") and item.get("last_ok_at"):
            item["location"] = f"{item['location']} · проверено {item['last_ok_at']}"
        item["url"] = item.pop("canonical_url", "")
        item["reason_codes"] = json.loads(item["reason_codes"] or "[]")
        item["sort_rank"] = item.get("sort_rank", 8)
        item["evidence"] = [
            {"code": evidence.get("code", ""), "quote": (evidence.get("quote") or "")[:180]}
            for evidence in json.loads(item["evidence"] or "[]")
        ]
        item.pop("raw_description", None)
        rows.append(item)
    template = STATIC.read_text(encoding="utf-8")
    payload = json.dumps(
        {"rows": rows, "tasks": [dict(task) for task in tasks]},
        ensure_ascii=False,
    ).replace("<", "\\u003c")
    return template.replace("/*DATA*/{}", payload).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        if self.path not in {"/", "/index.html"}:
            self.send_error(404)
            return
        raw = page()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)


def serve() -> None:
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    print(f"cursor search v2 http://{HOST}:{PORT}/", flush=True)
    serve()
