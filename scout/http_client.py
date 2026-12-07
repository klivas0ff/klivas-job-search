import ssl
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen


class HttpClient:
    def __init__(self, timeout=8, per_host=2):
        self.timeout = timeout
        self.per_host = per_host
        self._ctx = ssl.create_default_context()
        self._guard = threading.Lock()
        self._host = {}
        self._cookies = {}
        self.user_agent = (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        )

    def _slot(self, host):
        with self._guard:
            slot = self._host.get(host)
            if slot is None:
                slot = threading.Semaphore(self.per_host)
                self._host[host] = slot
            return slot

    def _store_cookies(self, host, headers):
        if headers is None or not hasattr(headers, "get_all"):
            return
        with self._guard:
            jar = self._cookies.setdefault(host, {})
            for item in headers.get_all("Set-Cookie") or []:
                pair = item.split(";", 1)[0]
                if "=" not in pair:
                    continue
                name, value = pair.split("=", 1)
                jar[name.strip()] = value.strip()

    def _cookie_header(self, host):
        with self._guard:
            jar = dict(self._cookies.get(host) or {})
        if not jar:
            return ""
        return "; ".join(f"{name}={value}" for name, value in jar.items())

    def get(self, url, limit=900_000, timeout=None):
        host = urlparse(url).netloc.lower()
        if getattr(self, "progress_channel", None):
            from scout.run_control import publish_progress

            publish_progress(channel=self.progress_channel, label="Источник: " + host)
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/json,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        cookie = self._cookie_header(host)
        if cookie:
            headers["Cookie"] = cookie
        with self._slot(host):
            request = Request(url, headers=headers)
            try:
                with urlopen(request, timeout=timeout or self.timeout, context=self._ctx) as response:
                    self._store_cookies(host, response.headers)
                    raw = response.read(limit)
                    return {
                        "status": response.status,
                        "url": response.geturl(),
                        "body": raw.decode("utf-8", "replace"),
                        "error": "",
                    }
            except HTTPError as exc:
                self._store_cookies(host, exc.headers)
                return {"status": exc.code, "url": url, "body": "", "error": f"http {exc.code}"}
            except URLError as exc:
                return {"status": 0, "url": url, "body": "", "error": str(exc.reason)}
            except Exception as exc:
                return {"status": 0, "url": url, "body": "", "error": type(exc).__name__}

    def post_form(self, url, fields, referer="", limit=900_000, timeout=None):
        host = urlparse(url).netloc.lower()
        payload = urlencode({key: "" if value is None else str(value) for key, value in fields.items()}).encode("utf-8")
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        if referer:
            headers["Referer"] = referer
        cookie = self._cookie_header(host)
        if cookie:
            headers["Cookie"] = cookie
        with self._slot(host):
            request = Request(url, data=payload, headers=headers)
            try:
                with urlopen(request, timeout=timeout or self.timeout, context=self._ctx) as response:
                    self._store_cookies(host, response.headers)
                    raw = response.read(limit)
                    return {
                        "status": response.status,
                        "url": response.geturl(),
                        "body": raw.decode("utf-8", "replace"),
                        "error": "",
                    }
            except HTTPError as exc:
                self._store_cookies(host, exc.headers)
                raw = exc.read(limit) if exc.fp else b""
                return {
                    "status": exc.code,
                    "url": url,
                    "body": raw.decode("utf-8", "replace"),
                    "error": f"http {exc.code}",
                }
            except URLError as exc:
                return {"status": 0, "url": url, "body": "", "error": str(exc.reason)}
            except Exception as exc:
                return {"status": 0, "url": url, "body": "", "error": type(exc).__name__}
