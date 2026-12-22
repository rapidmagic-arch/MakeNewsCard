"""HTTP transport, local authorization and static asset delivery."""

import json
import re
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, urlsplit

from meditip.core.messages import MessageError, error_payload, exception_payload


class LocalHandler(BaseHTTPRequestHandler):
    context = None
    get_routes = {}
    post_routes = {}

    def _respond(
        self,
        status,
        body,
        content_type="application/json; charset=utf-8",
        download=None,
    ):
        if isinstance(body, str):
            body = body.encode("utf8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'",
        )
        if download:
            fallback = (
                download.encode("ascii", "replace").decode("ascii").replace("?", "_")
            )
            disposition = f'attachment; filename="{fallback}"'
            if fallback != download:
                disposition += "; filename*=UTF-8''" + quote(download, safe="")
            self.send_header("Content-Disposition", disposition)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status=200):
        self._respond(status, json.dumps(obj, ensure_ascii=False).encode("utf8"))

    def _local_host(self):
        port = self.context.port
        return self.headers.get("Host", "") in (
            f"127.0.0.1:{port}",
            f"localhost:{port}",
        )

    def do_GET(self):
        ctx = self.context
        if not self._local_host():
            self._json(error_payload("LOCALHOST_ONLY"), 403)
            return
        p = urlsplit(self.path).path
        if (
            p.startswith("/export/")
            or (
                p == "/api/library/html"
                and parse_qs(urlsplit(self.path).query).get("download") == ["1"]
            )
        ) and self.headers.get("Sec-Fetch-Site") == "cross-site":
            self._json(error_payload("CROSS_SITE_EXPORT_BLOCKED"), 403)
            return
        try:
            if p == "/":
                self._respond(
                    200,
                    ctx.editor.replace("__LOCAL_TOKEN__", ctx.token),
                    "text/html; charset=utf-8",
                )
                return
            if p == "/assets/editor.css":
                self._respond(200, ctx.editor_css, "text/css; charset=utf-8")
                return
            if p == "/assets/editor.js":
                self._respond(
                    200, ctx.editor_js, "application/javascript; charset=utf-8"
                )
                return
            cover_match = re.fullmatch(
                r"/assets/covers/month-(0[1-9]|1[0-2])-week-(0[1-4])\.svg", p
            )
            if cover_match:
                cover_path = (
                    ctx.root
                    / "assets"
                    / "covers"
                    / (
                        "month-"
                        + cover_match.group(1)
                        + "-week-"
                        + cover_match.group(2)
                        + ".svg"
                    )
                )
                if cover_path.is_file():
                    self._respond(200, cover_path.read_bytes(), "image/svg+xml")
                    return
                self._json(error_payload("COVER_NOT_FOUND"), 404)
                return
            route = self.get_routes.get(p)
            if route is None:
                self._json(error_payload("RESOURCE_NOT_FOUND"), 404)
                return
            route(self, ctx, p)
        except OSError as exc:
            self._json(
                exception_payload(
                    exc, context=urlsplit(self.path).path, fallback="FILE_IO_FAILED"
                ),
                500,
            )
        except (ValueError, KeyError, TypeError) as exc:
            self._json(exception_payload(exc, context=urlsplit(self.path).path), 400)

    def do_POST(self):
        ctx = self.context
        port = ctx.port
        token = ctx.token
        if not self._local_host():
            self._json(error_payload("LOCALHOST_ONLY"), 403)
            return
        if (
            self.headers.get("X-Local-Token") != token
            or self.headers.get("Content-Type", "").split(";")[0].strip()
            != "application/json"
        ):
            self._json(error_payload("LOCAL_EDIT_UNAUTHORIZED"), 403)
            return
        origin = self.headers.get("Origin", "")
        if origin and origin not in (
            f"http://127.0.0.1:{port}",
            f"http://localhost:{port}",
        ):
            self._json(error_payload("ORIGIN_UNEXPECTED"), 403)
            return
        try:
            n = int(self.headers.get("Content-Length", "0") or 0)
            p = urlsplit(self.path).path
            max_payload = (
                4_200_000
                if p == "/api/branding/save"
                else (
                    4_000_000
                    if p in ("/api/approval/import", "/api/mail/recipients/csv-preview", "/api/mail/recipients/csv-import")
                    else (1_500_000 if p == "/api/ai/import" else 100_000)
                )
            )
            if not 0 < n <= max_payload:
                raise MessageError("PAYLOAD_SIZE_INVALID")
            obj = json.loads(self.rfile.read(n))
            if not isinstance(obj, dict):
                raise MessageError("JSON_OBJECT_REQUIRED")
            p = urlsplit(self.path).path
            route = self.post_routes.get(p)
            if route is None:
                self._json(error_payload("ENDPOINT_UNKNOWN"), 404)
                return
            route(self, ctx, p, obj)
        except OSError as exc:
            self._json(
                exception_payload(
                    exc, context=urlsplit(self.path).path, fallback="FILE_IO_FAILED"
                ),
                500,
            )
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            self._json(exception_payload(exc, context=urlsplit(self.path).path), 400)

    def log_message(self, *args):
        pass
