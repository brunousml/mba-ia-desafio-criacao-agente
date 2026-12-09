"""Evaluator script for Residencial Aurora (Wave 1: Step 1; Waves 4-5: Steps 2-15).

Usage:
    uv run python scripts/evaluator.py --until 1                 # Docker Compose (default)
    uv run python scripts/evaluator.py --until 1 --mode local    # Local subprocess (uv run)
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

BASE_URL = "http://127.0.0.1:8000"
REPO_ROOT = Path(__file__).resolve().parents[1]


def _wait_for_health(base_url: str, timeout_s: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_error: str = ""
    while time.monotonic() < deadline:
        try:
            response = httpx.get(f"{base_url}/saude", timeout=2.0)
            if response.status_code == 200:
                return
            last_error = f"HTTP {response.status_code}: {response.text}"
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(0.5)
    raise RuntimeError(f"API did not become healthy within {timeout_s}s ({last_error})")


def _run_step_1(base_url: str) -> None:
    """Step 1 (E-01): Verify initial seed via direct apartment verification routes."""
    res_101 = httpx.get(f"{base_url}/apartamentos/101/reservas", timeout=5.0)
    assert res_101.status_code == 200, f"Expected 200, got {res_101.status_code}"
    reservations = res_101.json()
    codes = [item["codigo"] for item in reservations]
    assert "RSV-1377" in codes, f"Expected RSV-1377 in apartment 101 reservations: {reservations}"

    vis_302 = httpx.get(f"{base_url}/apartamentos/302/visitantes", timeout=5.0)
    assert vis_302.status_code == 200, f"Expected 200, got {vis_302.status_code}"
    visitors = vis_302.json()
    names = [item["nome"] for item in visitors]
    assert "Marina Duarte" in names, f"Expected Marina Duarte in apartment 302 visitors: {visitors}"
    print(
        "  ok   Step 1: /apartamentos/101/reservas (RSV-1377) "
        "and /apartamentos/302/visitantes (Marina Duarte)"
    )


def _run_local(until: int) -> None:
    env = os.environ.copy()
    env.setdefault("AURORA_HOST", "127.0.0.1")

    subprocess.run(
        ["uv", "run", "aurora-restaurar"],
        cwd=REPO_ROOT,
        env=env,
        check=True,
    )

    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as log_file:
        proc = subprocess.Popen(
            ["uv", "run", "aurora-api"],
            cwd=REPO_ROOT,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            _wait_for_health(BASE_URL, timeout_s=30.0)
            if until >= 1:
                _run_step_1(BASE_URL)
        except Exception:
            log_file.seek(0)
            output = log_file.read().strip()
            if output:
                print("--- aurora-api logs ---", file=sys.stderr)
                print(output, file=sys.stderr)
            raise
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


def _run_docker(until: int) -> None:
    subprocess.run(
        ["docker", "compose", "run", "--rm", "api", "aurora-restaurar"],
        cwd=REPO_ROOT,
        check=True,
    )
    subprocess.run(
        ["docker", "compose", "up", "-d", "--wait"],
        cwd=REPO_ROOT,
        check=True,
    )
    try:
        _wait_for_health(BASE_URL, timeout_s=30.0)
        if until >= 1:
            _run_step_1(BASE_URL)
    finally:
        subprocess.run(
            ["docker", "compose", "stop"],
            cwd=REPO_ROOT,
            check=False,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Residencial Aurora evaluator checks.")
    parser.add_argument(
        "--mode",
        choices=("docker", "local"),
        default="docker",
        help="How to run the API (default: docker).",
    )
    parser.add_argument(
        "--until",
        type=int,
        default=1,
        help="Run up to step N (Wave 1 implements step 1).",
    )
    args = parser.parse_args()

    if args.until > 1:
        print(
            f"Warning: Wave 1 implements step 1 only (requested --until {args.until}).",
            file=sys.stderr,
        )

    print(f"Running evaluator (mode={args.mode}, until={args.until})...")
    if args.mode == "local":
        _run_local(args.until)
    else:
        _run_docker(args.until)

    print("Evaluator passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
