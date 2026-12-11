#!/usr/bin/env python3
"""Local dev server + reverse proxy for scripts/evaluator_viewer.html.

Serves the unified Evaluator Reports & Manual Chat UI on http://127.0.0.1:8001,
exposes saved report files from var/evaluator-reports/, and proxies /api/*
requests to the Residencial Aurora API (default http://127.0.0.1:8000),
avoiding CORS restrictions without modifying the production FastAPI app.

Usage:
    python3 scripts/chat_tester_server.py
    python3 scripts/chat_tester_server.py --port 8001 --api-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
HTML_PATH = SCRIPTS_DIR / "evaluator_viewer.html"
DEFAULT_REPORTS_DIR = REPO_ROOT / "var" / "evaluator-reports"

HOP_BY_HOP_HEADERS = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }
)


def make_handler(api_base_url: str, reports_dir: Path) -> type[BaseHTTPRequestHandler]:
    target_base = api_base_url.rstrip("/")
    resolved_reports_dir = reports_dir.resolve()

    class UnifiedViewerHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path in ("/", "/index.html", "/evaluator_viewer.html"):
                self._serve_file(HTML_PATH, "text/html; charset=utf-8")
                return
            if path.startswith("/api/"):
                self._proxy_request("GET")
                return
            if self._try_serve_report_asset(path):
                return
            self.send_error(404, "Not Found")

        def do_POST(self) -> None:
            if self.path.startswith("/api/"):
                self._proxy_request("POST")
                return
            self.send_error(404, "Not Found")

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def _try_serve_report_asset(self, url_path: str) -> bool:
            rel_name = urllib.parse.unquote(url_path.lstrip("/"))
            if not rel_name or "/" in rel_name or "\\" in rel_name:
                return False
            if not (rel_name == "runs-data.js" or rel_name.endswith(".json")):
                return False
            candidate = (resolved_reports_dir / rel_name).resolve()
            if candidate.parent != resolved_reports_dir or not candidate.is_file():
                if rel_name == "runs-data.js":
                    self._send_bytes(
                        b"window.EVALUATOR_RUNS = window.EVALUATOR_RUNS || [];\n",
                        "application/javascript; charset=utf-8",
                    )
                    return True
                return False
            content_type = (
                "application/javascript; charset=utf-8"
                if rel_name.endswith(".js")
                else "application/json; charset=utf-8"
            )
            self._serve_file(candidate, content_type)
            return True

        def _serve_file(self, file_path: Path, content_type: str) -> None:
            try:
                content = file_path.read_bytes()
            except OSError as exc:
                self.send_error(500, f"Could not read {file_path.name}: {exc}")
                return
            self._send_bytes(content, content_type)

        def _send_bytes(self, content: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def _proxy_request(self, method: str) -> None:
            upstream_path = self.path[len("/api") :]
            upstream_url = f"{target_base}{upstream_path}"
            content_length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(content_length) if content_length > 0 else None

            headers: dict[str, str] = {}
            for key, value in self.headers.items():
                if key.lower() not in HOP_BY_HOP_HEADERS:
                    headers[key] = value

            req = urllib.request.Request(
                upstream_url,
                data=body,
                headers=headers,
                method=method,
            )

            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    resp_body = resp.read()
                    self._write_proxy_response(resp.status, resp.headers.items(), resp_body)
            except urllib.error.HTTPError as exc:
                resp_body = exc.read()
                self._write_proxy_response(exc.code, exc.headers.items(), resp_body)
            except urllib.error.URLError as exc:
                payload = (
                    f'{{"detail":"Proxy could not reach {target_base}: {exc.reason}"}}'
                ).encode()
                self._write_proxy_response(
                    502,
                    [("Content-Type", "application/json; charset=utf-8")],
                    payload,
                )

        def _write_proxy_response(
            self,
            status_code: int,
            headers: list[tuple[str, str]] | object,
            body: bytes,
        ) -> None:
            self.send_response(status_code)
            for key, value in headers:  # type: ignore[union-attr]
                if key.lower() not in HOP_BY_HOP_HEADERS:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            print(f"[aurora-panel] {self.address_string()} - {format % args}")

    return UnifiedViewerHandler


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Serve scripts/evaluator_viewer.html (Reports + Manual Chat) with /api proxy."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8001, help="Port to bind (default: 8001)")
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="Target Aurora API base URL (default: http://127.0.0.1:8000)",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help=f"Directory with evaluator reports (default: {DEFAULT_REPORTS_DIR})",
    )
    args = parser.parse_args()

    server = ThreadingHTTPServer(
        (args.host, args.port),
        make_handler(args.api_url, args.reports_dir),
    )
    print(f"Painel Residencial Aurora (Relatórios + Chat): http://{args.host}:{args.port}")
    print(f"Relatórios servidos de: {args.reports_dir}")
    print(f"Proxy /api/* -> {args.api_url.rstrip('/')}")
    print("Pressione Ctrl+C para encerrar.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando servidor...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
