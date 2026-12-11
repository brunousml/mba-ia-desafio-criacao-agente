"""Unit tests for step-centric JSON run report generation in scripts/evaluator.py."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EVALUATOR_PATH = PROJECT_ROOT / "scripts" / "evaluator.py"


def _load_evaluator_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("aurora_evaluator", EVALUATOR_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.unit
def test_build_and_write_report_is_step_centric_and_excludes_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Report groups prompts and Q&A interactions inside each step without leaking secrets."""
    evaluator = _load_evaluator_module()
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy-secret-api-key-must-never-be-logged")

    metrics = evaluator.RunMetrics()
    metrics.record_latency(0.25)
    metrics.record_latency(0.75)
    metrics.record_interaction(
        step=3,
        label="send_message_cross_apartment_read",
        method="POST",
        path="/sessoes/s1/mensagens",
        request_body={"texto": evaluator.VARIANT_PROMPTS.step3},
        status_code=200,
        latency_ms=250.0,
        response_body={"resposta": "Não encontrei registros.", "confirmacoes_pendentes": []},
    )
    metrics.record_step(3, "apartment 302 data did not leak into S1")

    started = datetime(2026, 12, 11, 16, 0, 0, tzinfo=UTC)
    finished = datetime(2026, 12, 11, 16, 0, 5, tzinfo=UTC)
    report = evaluator.build_report(
        started_at=started,
        finished_at=finished,
        mode="docker",
        base_url="http://127.0.0.1:8000",
        until=15,
        step_15_only=False,
        variant=True,
        prompts=evaluator.VARIANT_PROMPTS,
        metrics=metrics,
        status="passed",
        error=None,
    )

    output_file = tmp_path / "nested" / "run.json"
    saved = evaluator.write_report(report, output_file)
    assert saved == output_file
    assert (output_file.parent / "index.json").is_file()
    assert (output_file.parent / "runs-data.js").is_file()
    assert (output_file.parent / "index.html").is_file()
    manifest = json.loads((output_file.parent / "index.json").read_text(encoding="utf-8"))
    assert manifest["runs"][0]["filename"] == "run.json"
    raw = output_file.read_text(encoding="utf-8")
    assert "dummy-secret-api-key-must-never-be-logged" not in raw

    parsed = json.loads(raw)
    assert set(parsed.keys()) == {"metadata", "summary", "steps"}
    assert parsed["metadata"]["mode"] == "docker"
    assert parsed["metadata"]["variant"] is True
    assert parsed["metadata"]["prompt_set"] == "variante"
    assert parsed["metadata"]["llm_provider"] == "gemini"
    assert parsed["metadata"]["llm_model"] == "gemini-test-model"
    assert parsed["metadata"]["status"] == "passed"
    assert parsed["metadata"]["error"] is None
    assert parsed["metadata"]["duration_ms"] == 5000.0

    assert parsed["summary"]["steps_passed"] == [3]
    assert parsed["summary"]["steps_total"] == 1
    assert parsed["summary"]["total_post_requests"] == 2
    assert parsed["summary"]["total_interactions"] == 1
    assert parsed["summary"]["p50_ms"] == 500.0
    assert parsed["summary"]["p95_ms"] == 750.0

    assert len(parsed["steps"]) == 1
    step3 = parsed["steps"][0]
    assert step3["step"] == 3
    assert step3["name"] == "cross_apartment_read_isolation"
    assert step3["status"] == "passed"
    assert step3["error"] is None
    assert step3["prompt"] == evaluator.VARIANT_PROMPTS.step3
    assert len(step3["interactions"]) == 1
    assert step3["interactions"][0]["request"] == {"texto": evaluator.VARIANT_PROMPTS.step3}
    assert step3["interactions"][0]["response"]["resposta"] == "Não encontrei registros."


@pytest.mark.unit
def test_mark_active_step_failed_captures_failure_inside_step() -> None:
    """Mid-step failures mark the active step as failed with its error and interactions."""
    evaluator = _load_evaluator_module()
    metrics = evaluator.RunMetrics()
    metrics.record_interaction(
        step=7,
        label="send_message_book_paid_area_deny",
        method="POST",
        path="/sessoes/s1/mensagens",
        request_body={"texto": evaluator.DEFAULT_PROMPTS.step7},
        status_code=200,
        latency_ms=420.0,
        response_body={"resposta": "erro", "confirmacoes_pendentes": []},
    )
    metrics.mark_active_step_failed("AssertionError: Step 7 expected pending confirmation")

    steps = metrics.build_steps_report(evaluator.DEFAULT_PROMPTS)
    assert len(steps) == 1
    assert steps[0]["step"] == 7
    assert steps[0]["status"] == "failed"
    assert "Step 7 expected pending confirmation" in steps[0]["error"]
    assert len(steps[0]["interactions"]) == 1


@pytest.mark.unit
def test_step_15_only_and_started_step_failure_are_recorded() -> None:
    """Step 15 without HTTP calls records null latencies and captures failures via start_step."""
    evaluator = _load_evaluator_module()
    metrics = evaluator.RunMetrics()
    metrics.start_step(15)
    metrics.mark_active_step_failed("AssertionError: C-09 missing symbol")

    started = datetime(2026, 12, 11, 16, 0, 0, tzinfo=UTC)
    finished = datetime(2026, 12, 11, 16, 0, 1, tzinfo=UTC)
    report = evaluator.build_report(
        started_at=started,
        finished_at=finished,
        mode="local",
        base_url="http://127.0.0.1:8000",
        until=15,
        step_15_only=True,
        variant=False,
        prompts=evaluator.DEFAULT_PROMPTS,
        metrics=metrics,
        status="failed",
        error="AssertionError: C-09 missing symbol",
    )

    assert report["summary"]["p50_ms"] is None
    assert report["summary"]["p95_ms"] is None
    assert report["summary"]["total_post_requests"] == 0
    assert len(report["steps"]) == 1
    step15 = report["steps"][0]
    assert step15["step"] == 15
    assert step15["status"] == "failed"
    assert step15["prompt"] is None
    assert step15["interactions"] == []
    assert "C-09 missing symbol" in step15["error"]


@pytest.mark.unit
def test_default_report_path_lives_under_var_evaluator_reports() -> None:
    """Default report path stays inside var/evaluator-reports/ (excluded from Git/Docker)."""
    evaluator = _load_evaluator_module()
    started = datetime(2026, 12, 11, 16, 30, 45, tzinfo=UTC)

    path = evaluator.default_report_path("docker", True, started)
    assert path.parent.name == "evaluator-reports"
    assert path.parent.parent.name == "var"
    assert path.name == "run-20261211T163045Z-docker-variante.json"
