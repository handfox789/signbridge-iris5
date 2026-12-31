#!/usr/bin/env python3
"""SignBridge local server (Python stdlib only).

Serves the single-page app and proxies translation requests to the
Sign-Speak IRIS 5 API so the API key never reaches the browser.

Credential resolution, in order:
  1. SIGN_SPEAK_API_KEY environment variable (for judges / standalone use)
  2. The Muse custom-connector helper at
     ~/workspace/custom-connectors/custom.sign-speak/bin/inference.py
     (surrogate auth; the real key stays in the Secure Vault)

Run:  python3 server.py [--port 8765]
Then open http://127.0.0.1:8765
"""
import argparse
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API_BASE = "https://api.sign-speak.com"
MODELS = {"iris.5.glimpse", "iris.5.glance", "iris.5.view", "iris.5.gaze"}
MAX_BODY = 60 * 1024 * 1024  # 60 MB upload cap (base64 inflates ~33%)

_helper_call = None


def _load_helper():
    global _helper_call
    if _helper_call is not None:
        return _helper_call
    helper_dir = Path.home() / "workspace/custom-connectors/custom.sign-speak/bin"
    if (helper_dir / "inference.py").exists():
        sys.path.insert(0, str(helper_dir))
        from inference import call  # noqa: E402

        _helper_call = call
    return _helper_call


def api_call(path, payload=None):
    """POST/GET the Sign-Speak API. Returns (status, parsed_json_or_text)."""
    key = os.environ.get("SIGN_SPEAK_API_KEY")
    if key:
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            API_BASE + path,
            data=data,
            method="POST" if data else "GET",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")[:2000]
    helper = _load_helper()
    if helper is None:
        return 500, {
            "error": "No API credential available. Set SIGN_SPEAK_API_KEY "
            "or run inside the Muse workspace with the sign-speak connector."
        }
    return helper(path, payload)


def translate(payload):
    """Submit a translation job and poll until it completes (<= ~100 s)."""
    model = payload.get("model", "iris.5.glance")
    if model not in MODELS:
        model = "iris.5.glance"
    if payload.get("url"):
        api_input = {"url": payload["url"]}
    elif payload.get("data"):
        api_input = {
            "data": payload["data"],
            "mime_type": payload.get("mime_type", "video/mp4"),
        }
    else:
        return 400, {"error": "Provide either 'url' or base64 'data'."}

    status, out = api_call(
        "/v1/sign/translations",
        {
            "model": model,
            "input": api_input,
            "sign_language": "ase",  # ASL
            "language": "en",
        },
    )
    if not isinstance(out, dict) or not out.get("id"):
        return status if status >= 400 else 502, {
            "error": "Sign-Speak API did not accept the job.",
            "detail": out if isinstance(out, str) else json.dumps(out)[:1000],
        }

    job_id = out["id"]
    deadline = time.time() + 100
    while time.time() < deadline:
        if out.get("status") in ("completed", "failed", "error"):
            break
        time.sleep(2.5)
        status, out = api_call(f"/v1/sign/translations/{job_id}")
        if not isinstance(out, dict):
            return 502, {"error": "Unexpected API response while polling."}

    if out.get("status") != "completed":
        return 504, {
            "error": f"Translation did not finish in time (status: {out.get('status')}).",
            "id": job_id,
        }
    return 200, {
        "id": job_id,
        "model": out.get("model", model),
        "text": out.get("text") or "",
        "segments": out.get("segments") or [],
        "confidence": out.get("confidence"),
        "usage": out.get("usage"),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "SignBridge/1.0"

    def log_message(self, fmt, *args):  # keep console quiet-ish
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send_json(self, status, obj):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path):
        if not path.is_file():
            self._send_json(404, {"error": "not found"})
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        route = self.path.split("?", 1)[0]
        if route in ("/", "/index.html"):
            self._send_file(ROOT / "index.html")
        elif route == "/api/health":
            self._send_json(
                200,
                {
                    "ok": True,
                    "credential": "env"
                    if os.environ.get("SIGN_SPEAK_API_KEY")
                    else "connector-helper",
                },
            )
        elif route.startswith("/samples/"):
            name = Path(route).name  # basename only: no path traversal
            self._send_file(ROOT / "samples" / name)
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/api/translate":
            self._send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            self._send_json(413, {"error": "Body empty or larger than 60 MB."})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode())
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "Invalid JSON."})
            return
        try:
            status, result = translate(payload)
        except Exception as exc:  # never leak internals/keys to the client
            status, result = 500, {"error": f"Server error: {type(exc).__name__}"}
        self._send_json(status, result)


def main():
    ap = argparse.ArgumentParser(description="SignBridge local server")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"SignBridge running at http://{args.host}:{args.port}  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
