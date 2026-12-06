import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from scout.job_identity import load_applications
from scout.post_triage import load as load_posts
from scout.post_triage import save as save_posts
from scout.source_triage import OUT, load, save, store_shot


ROOT = str(OUT)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 6_000_000:
            return None
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/api/applied":
            self._json(200, {"applications": load_applications()})
            return
        super().do_GET()

    def do_POST(self):
        try:
            payload = self._read()
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            self._json(400, {"ok": False})
            return
        if payload is None:
            self._json(400, {"ok": False})
            return
        if self.path == "/api/post-triage":
            current = load_posts()
            incoming = payload.get("posts") or {}
            if isinstance(incoming, dict):
                current.update(incoming)
            posts = save_posts(current)
            self._json(200, {"ok": True, "posts": len(posts)})
            return
        if self.path == "/api/source-triage":
            sites = save(payload.get("sites") or {})
            self._json(200, {"ok": True, "sites": len(sites)})
            return
        if self.path == "/api/source-triage-shot":
            try:
                shot = store_shot(payload.get("url") or "", payload.get("image") or "")
            except (ValueError, OSError):
                self._json(400, {"ok": False})
                return
            sites = load()
            url = payload["url"]
            row = sites.get(url) or {}
            row["shot"] = shot
            if payload.get("name"):
                row["name"] = str(payload["name"])[:200]
            sites[url] = row
            save(sites)
            self._json(200, {"ok": True, "shot": shot})
            return
        self._json(404, {"ok": False})


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 8766), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
