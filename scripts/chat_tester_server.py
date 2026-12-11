#!/usr/bin/env python3
"""Local dev server + reverse proxy + evaluator runner for scripts/evaluator_viewer.html.

Modes:
  1. Standalone on host (default): serves evaluator_viewer.html, saved reports,
     proxies /api/* to Aurora API, and runs scripts/evaluator.py locally via /eval/*.
  2. Panel with sidecar (--eval-url http://evaluator:8002): serves the HTML and
     proxies /api/* to Aurora API and /eval/* to the evaluator sidecar.
  3. Evaluator sidecar (--eval-only): exposes only /saude and /eval/* endpoints
     to execute scripts/evaluator.py in an isolated container.

Usage:
    python3 scripts/chat_tester_server.py
    python3 scripts/chat_tester_server.py --port 8001 --api-url http://127.0.0.1:8000
    python3 scripts/chat_tester_server.py --eval-only --host 0.0.0.0 --port 8002
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
HTML_PATH = SCRIPTS_DIR / "evaluator_viewer.html"
EVALUATOR_PATH = SCRIPTS_DIR / "evaluator.py"
DEFAULT_REPORTS_DIR = REPO_ROOT / "var" / "evaluator-reports"

MAX_LOG_LINES = 400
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


def _is_writable_dir(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    return os.access(directory, os.W_OK)


class EvaluatorRunner:
    """Thread-safe subprocess manager for executing scripts/evaluator.py from the UI."""

    def __init__(self, reports_dir: Path) -> None:
        self._reports_dir = reports_dir.resolve()
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._logs: deque[str] = deque(maxlen=MAX_LOG_LINES)
        self._started_at: str | None = None
        self._finished_at: str | None = None
        self._exit_code: int | None = None
        self._command: list[str] = []
        self._report_filename: str | None = None

    def capabilities(self) -> dict[str, Any]:
        has_script = EVALUATOR_PATH.is_file()
        has_uv = shutil.which("uv") is not None
        has_httpx = importlib.util.find_spec("httpx") is not None
        has_docker = shutil.which("docker") is not None
        writable = _is_writable_dir(self._reports_dir)

        available_modes: list[str] = []
        if has_script and writable and (has_uv or has_httpx):
            if has_docker:
                available_modes.append("docker")
            if has_uv:
                available_modes.append("local")

        reason: str | None = None
        if not has_script:
            reason = "scripts/evaluator.py não encontrado."
        elif not writable:
            reason = (
                "Diretório de relatórios está somente-leitura. "
                "Rode `docker compose --profile panel up` (com o sidecar evaluator) "
                "ou `python3 scripts/chat_tester_server.py` no host."
            )
        elif not available_modes:
            reason = (
                "uv/docker não disponíveis neste ambiente. "
                "Rode `docker compose --profile panel up` (com o sidecar evaluator) "
                "ou `python3 scripts/chat_tester_server.py` no host."
            )

        return {
            "can_run": bool(available_modes),
            "available_modes": available_modes,
            "has_uv": has_uv,
            "has_docker": has_docker,
            "reports_writable": writable,
            "reason": reason,
        }

    def status(self) -> dict[str, Any]:
        with self._lock:
            running = self._process is not None and self._process.poll() is None
            return {
                "capabilities": self.capabilities(),
                "running": running,
                "exit_code": self._exit_code,
                "started_at": self._started_at,
                "finished_at": self._finished_at,
                "command": list(self._command),
                "logs": list(self._logs),
                "report_filename": self._report_filename,
            }

    def start(
        self,
        *,
        mode: str,
        until: int,
        variante: bool,
        step_15_only: bool,
    ) -> tuple[int, dict[str, Any]]:
        caps = self.capabilities()
        if not caps["can_run"]:
            return 501, {"detail": caps["reason"] or "Execução indisponível neste ambiente."}
        if mode not in ("docker", "local"):
            return 400, {"detail": "Parâmetro 'mode' deve ser 'docker' ou 'local'."}
        if mode not in caps["available_modes"]:
            return 400, {"detail": f"Modo '{mode}' indisponível neste ambiente."}
        if not (1 <= until <= 15):
            return 400, {"detail": "Parâmetro 'until' deve estar entre 1 e 15."}

        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return 409, {"detail": "Já existe uma execução do evaluator em andamento."}

            now = datetime.now(UTC)
            stamp = now.strftime("%Y%m%dT%H%M%SZ")
            variant_label = "variante" if variante else "default"
            report_name = f"run-{stamp}-{mode}-{variant_label}.json"
            output_path = self._reports_dir / report_name

            prefix = ["uv", "run", "python"] if caps["has_uv"] else [sys.executable]
            cmd = [
                *prefix,
                str(EVALUATOR_PATH),
                "--mode",
                mode,
                "--until",
                str(until),
                "--output",
                str(output_path),
            ]
            if variante:
                cmd.append("--variante")
            if step_15_only:
                cmd.append("--step-15-only")

            self._logs.clear()
            self._logs.append(f"$ {' '.join(cmd)}")
            self._started_at = now.isoformat()
            self._finished_at = None
            self._exit_code = None
            self._command = cmd
            self._report_filename = report_name

            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            for db_var in ("CONDOMINIUM_DB", "SESSIONS_DB"):
                db_path = env.get(db_var)
                if db_path:
                    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

            self._process = subprocess.Popen(
                cmd,
                cwd=REPO_ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=env,
            )

            thread = threading.Thread(
                target=self._stream_output,
                args=(self._process,),
                daemon=True,
            )
            thread.start()

        return 202, self.status()

    def stop(self) -> tuple[int, dict[str, Any]]:
        with self._lock:
            proc = self._process
            if proc is None or proc.poll() is not None:
                return 409, {"detail": "Nenhuma execução em andamento."}
            self._logs.append("[panel] Solicitando encerramento (SIGTERM)...")
            proc.terminate()
        return 200, self.status()

    def _stream_output(self, proc: subprocess.Popen[str]) -> None:
        try:
            if proc.stdout is not None:
                for line in proc.stdout:
                    with self._lock:
                        self._logs.append(line.rstrip("\r\n"))
        finally:
            code = proc.wait()
            with self._lock:
                self._exit_code = code
                self._finished_at = datetime.now(UTC).isoformat()
                self._logs.append(f"[panel] Processo encerrado com código {code}.")


def make_handler(
    api_base_url: str,
    reports_dir: Path,
    eval_runner: EvaluatorRunner | None,
    eval_proxy_url: str | None = None,
    eval_only: bool = False,
) -> type[BaseHTTPRequestHandler]:
    target_base = api_base_url.rstrip("/")
    eval_target = eval_proxy_url.rstrip("/") if eval_proxy_url else None
    resolved_reports_dir = reports_dir.resolve()

    class UnifiedViewerHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path == "/saude" and eval_only:
                self._send_json(200, {"status": "ok"})
                return
            if path.startswith("/eval/"):
                if eval_target:
                    self._proxy_to(eval_target, path, "GET")
                    return
                if path == "/eval/status" and eval_runner is not None:
                    self._send_json(200, eval_runner.status())
                    return
                self.send_error(404, "Not Found")
                return
            if eval_only:
                self.send_error(404, "Not Found")
                return

            if path in ("/", "/index.html", "/evaluator_viewer.html"):
                self._serve_file(HTML_PATH, "text/html; charset=utf-8")
                return
            if path.startswith("/api/"):
                self._proxy_to(target_base, self.path[len("/api") :], "GET")
                return
            if self._try_serve_report_asset(path):
                return
            self.send_error(404, "Not Found")

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path.startswith("/eval/"):
                if eval_target:
                    self._proxy_to(eval_target, path, "POST")
                    return
                if path == "/eval/run" and eval_runner is not None:
                    self._handle_eval_run(eval_runner)
                    return
                if path == "/eval/stop" and eval_runner is not None:
                    status_code, payload = eval_runner.stop()
                    self._send_json(status_code, payload)
                    return
                self.send_error(404, "Not Found")
                return
            if eval_only:
                self.send_error(404, "Not Found")
                return
            if path.startswith("/api/"):
                self._proxy_to(target_base, self.path[len("/api") :], "POST")
                return
            self.send_error(404, "Not Found")

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def _handle_eval_run(self, runner: EvaluatorRunner) -> None:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(content_length) if content_length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"detail": "JSON inválido."})
                return
            if not isinstance(body, dict):
                self._send_json(400, {"detail": "Corpo deve ser um objeto JSON."})
                return

            mode = str(body.get("mode", "docker"))
            try:
                until = int(body.get("until", 15))
            except (TypeError, ValueError):
                self._send_json(400, {"detail": "Parâmetro 'until' inválido."})
                return
            variante = bool(body.get("variante", False))
            step_15_only = bool(body.get("step_15_only", False))

            status_code, payload = runner.start(
                mode=mode,
                until=until,
                variante=variante,
                step_15_only=step_15_only,
            )
            self._send_json(status_code, payload)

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

        def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, content: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def _proxy_to(self, upstream_base: str, upstream_path: str, method: str) -> None:
            upstream_url = f"{upstream_base}{upstream_path}"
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
                    f'{{"detail":"Proxy could not reach {upstream_base}: {exc.reason}"}}'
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
            prefix = "[aurora-evaluator]" if eval_only else "[aurora-panel]"
            print(f"{prefix} {self.address_string()} - {format % args}")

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
        "--eval-url",
        default=None,
        help="Optional evaluator sidecar URL to proxy /eval/* requests (e.g. http://evaluator:8002)",
    )
    parser.add_argument(
        "--eval-only",
        action="store_true",
        help="Run only /saude and /eval/* endpoints (evaluator sidecar mode).",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help=f"Directory with evaluator reports (default: {DEFAULT_REPORTS_DIR})",
    )
    args = parser.parse_args()

    eval_runner = None if args.eval_url else EvaluatorRunner(args.reports_dir)
    server = ThreadingHTTPServer(
        (args.host, args.port),
        make_handler(
            args.api_url,
            args.reports_dir,
            eval_runner,
            eval_proxy_url=args.eval_url,
            eval_only=args.eval_only,
        ),
    )
    if args.eval_only:
        print(f"Aurora Evaluator Sidecar: http://{args.host}:{args.port}")
        print(f"Relatórios gravados em: {args.reports_dir}")
    else:
        print(f"Painel Residencial Aurora (Relatórios + Chat): http://{args.host}:{args.port}")
        print(f"Relatórios servidos de: {args.reports_dir}")
        print(f"Proxy /api/* -> {args.api_url.rstrip('/')}")
        if args.eval_url:
            print(f"Proxy /eval/* -> {args.eval_url.rstrip('/')}")
        else:
            print("Endpoints do runner local: GET /eval/status, POST /eval/run, POST /eval/stop")
    print("Pressione Ctrl+C para encerrar.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando servidor...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
