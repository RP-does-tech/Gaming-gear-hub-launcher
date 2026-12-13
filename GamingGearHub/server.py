"""
Unified local server for the Gaming Gear Hub.

Serves:
  /                -> hub landing page
  /mouse/          -> WLmouse Web Hub (static mirror) + beastx page
  /keyboard/       -> QMK GearHub (static mirror)
  /api/beastx/*    -> Beast X 4K local HID bridge API

Both web apps connect to their devices from the browser (WebHID) separately.
The Beast X 4K bridge is handled locally by Python/hidapi.
"""
from __future__ import annotations

import json
import mimetypes
import os
import socket
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Make beastx.py importable from WLmouseWeb folder (keeps single source of truth)
ROOT = os.path.dirname(os.path.abspath(__file__))
WLMOUSE_ROOT = os.path.abspath(os.path.join(ROOT, "..", "WLmouseWeb"))
if WLMOUSE_ROOT not in sys.path:
    sys.path.insert(0, WLMOUSE_ROOT)
import beastx  # noqa: E402

HUB = os.path.join(ROOT, "hub")
MOUSE = os.path.join(WLMOUSE_ROOT, "site")
KEYBOARD = os.path.abspath(os.path.join(ROOT, "..", "qmk-top-v4"))
DEFAULT_PORT = 8787

for ext, mime in {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".wasm": "application/wasm",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".html": "text/html; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".map": "application/json",
    ".hex": "application/octet-stream",
    ".bin": "application/octet-stream",
    ".zip": "application/zip",
    ".exe": "application/vnd.microsoft.portable-executable",
}.items():
    mimetypes.add_type(mime, ext)


def posixpath_norm(path: str) -> str:
    parts = []
    for part in path.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/" + "/".join(parts)


def safe_join(base: str, url_path: str) -> str | None:
    path = urllib.parse.unquote(url_path.split("?", 1)[0].split("#", 1)[0])
    path = posixpath_norm(path)
    if not path.startswith("/"):
        path = "/" + path
    rel = path.lstrip("/")
    full = os.path.normpath(os.path.join(base, rel))
    base_norm = os.path.normpath(base)
    if not (full == base_norm or full.startswith(base_norm + os.sep)):
        return None
    return full


class Handler(BaseHTTPRequestHandler):
    server_version = "GamingGearHub/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send_bytes(self, body: bytes, status=200, content_type="application/octet-stream", extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        return body

    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(body, status=status, content_type="application/json; charset=utf-8")
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 65536:
            raise ValueError("Invalid request body.")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _serve_file(self, full_path: str, head=False):
        if os.path.isdir(full_path):
            index_path = os.path.join(full_path, "index.html")
            if os.path.exists(index_path):
                full_path = index_path
            else:
                return False
        if not os.path.exists(full_path) or not os.path.isfile(full_path):
            return False
        ctype = mimetypes.guess_type(full_path)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            if "charset" not in ctype:
                ctype += "; charset=utf-8"
        with open(full_path, "rb") as f:
            data = f.read()
        self._send_bytes(data, status=200, content_type=ctype)
        if not head:
            self.wfile.write(data)
        return True

    def _serve_mount(self, base: str, url_path: str, head=False, spa_fallback=False):
        full = safe_join(base, url_path)
        if full is None:
            return False
        if self._serve_file(full, head=head):
            return True
        if spa_fallback:
            _, ext = os.path.splitext(url_path.split("?", 1)[0])
            if not ext:
                index_path = os.path.join(base, "index.html")
                if os.path.exists(index_path):
                    return self._serve_file(index_path, head=head)
        return False

    def _redirect(self, location: str):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _handle_beastx_get(self):
        try:
            return self._json({"ok": True, **beastx.status()})
        except beastx.BeastXNotFound as exc:
            return self._json({"ok": False, "error": str(exc)}, 404)
        except beastx.BeastXUnavailable as exc:
            return self._json({"ok": False, "error": str(exc)}, 501)
        except beastx.BeastXError as exc:
            return self._json({"ok": False, "error": str(exc)}, 503)
        except Exception as exc:
            return self._json({"ok": False, "error": str(exc)}, 500)

    def _handle_beastx_apply(self):
        try:
            payload = self._read_json_body()
            return self._json({"ok": True, **beastx.apply(payload)})
        except ValueError as exc:
            return self._json({"ok": False, "error": str(exc)}, 400)
        except json.JSONDecodeError:
            return self._json({"ok": False, "error": "The request body is not valid JSON."}, 400)
        except beastx.BeastXNotFound as exc:
            return self._json({"ok": False, "error": str(exc)}, 404)
        except beastx.BeastXUnavailable as exc:
            return self._json({"ok": False, "error": str(exc)}, 501)
        except beastx.BeastXError as exc:
            return self._json({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:
            return self._json({"ok": False, "error": str(exc)}, 500)

    def do_GET(self, head_only=False):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/beastx/status":
            return self._handle_beastx_get()

        # Convenience redirects
        if path == "/mouse":
            return self._redirect("/mouse/")
        if path == "/keyboard":
            return self._redirect("/keyboard/")
        if path == "/beastx.html":
            return self._redirect("/mouse/beastx.html")
        # Legacy beastx assets referenced by absolute paths in beastx.html
        if path in ("/beastx.css", "/beastx.js", "/topnav_logo.png"):
            if self._serve_mount(MOUSE, path.lstrip("/"), head=head_only):
                return

        # Mounts
        if path == "/" or path == "/index.html":
            if self._serve_file(os.path.join(HUB, "index.html"), head=head_only):
                return

        if path.startswith("/hub/"):
            sub = path[len("/hub/"):]
            if self._serve_mount(HUB, sub, head=head_only):
                return
            return self._json({"ok": False, "error": "Not found."}, 404)

        if path.startswith("/mouse/"):
            sub = path[len("/mouse/"):] or "index.html"
            if self._serve_mount(MOUSE, sub, head=head_only, spa_fallback=True):
                return
            # WLmouse runtime sometimes references /public/...
            if sub.startswith("public/"):
                if self._serve_mount(MOUSE, sub[len("public/"):], head=head_only, spa_fallback=False):
                    return
            return self._json({"ok": False, "error": "Not found."}, 404)

        if path.startswith("/keyboard/"):
            sub = path[len("/keyboard/"):] or "index.html"
            if self._serve_mount(KEYBOARD, sub, head=head_only, spa_fallback=False):
                return
            return self._json({"ok": False, "error": "Not found."}, 404)

        # Hub assets referenced from root (e.g. /hub.css)
        hub_candidate = safe_join(HUB, path.lstrip("/"))
        if hub_candidate and os.path.isfile(hub_candidate):
            return self._serve_file(hub_candidate, head=head_only)

        # Fallback: some mouse assets use absolute paths
        mouse_candidate = safe_join(MOUSE, path.lstrip("/"))
        if mouse_candidate and os.path.isfile(mouse_candidate):
            return self._serve_file(mouse_candidate, head=head_only)

        self._json({"ok": False, "error": "Not found."}, 404)

    def do_HEAD(self):
        return self.do_GET(head_only=True)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/beastx/apply":
            return self._handle_beastx_apply()
        return self._json({"ok": False, "error": "Not found."}, 404)


def pick_port(start):
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit("No free port found on 127.0.0.1")


def open_browser(url):
    candidates = [
        os.environ.get("GAMING_HUB_BROWSER", ""),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for exe in candidates:
        if exe and os.path.exists(exe):
            try:
                subprocess.Popen([exe, "--app=" + url, "--start-maximized"])
                return
            except Exception:
                pass
    webbrowser.open(url)


def main():
    for name, path in [("Hub UI", HUB), ("WLmouse site", MOUSE), ("QMK GearHub site", KEYBOARD)]:
        if not os.path.isdir(path):
            raise SystemExit(f"{name} not found: {path}")

    port = int(os.environ.get("GAMING_HUB_PORT", DEFAULT_PORT))
    port = pick_port(port)
    base_url = f"http://127.0.0.1:{port}"
    url = base_url + "/"

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("=" * 64)
    print("  Gaming Gear Hub is running locally")
    print(f"  Hub:      {base_url}/")
    print(f"  Mouse:    {base_url}/mouse/")
    print(f"  Keyboard: {base_url}/keyboard/")
    print("  Beast X:  {base_url}/mouse/beastx.html")
    print("  Keep this window open. Press Ctrl+C to stop.")
    print("=" * 64)
    if not os.environ.get("GAMING_HUB_NO_BROWSER"):
        threading.Timer(0.7, lambda: open_browser(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
