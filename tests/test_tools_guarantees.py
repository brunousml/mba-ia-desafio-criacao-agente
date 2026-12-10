"""Integration tests for Wave 2 guarantees: G1, G2, G4, and G5 (I-02..I-12)."""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError

from aurora.application.use_cases.regulation import SearchRegulation
from aurora.application.use_cases.restore_data import RestoreCondominiumData
from aurora.domain.entities import Reservation, Unavailable
from aurora.domain.exceptions import DatabaseLockTimeoutError
from aurora.infrastructure.adk.tools import (
    build_regulation_tools,
    build_reservation_tools,
    build_visitor_tools,
    safe_tool,
)
from aurora.infrastructure.i18n import MessageKey, translate
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource
from aurora.infrastructure.regulation.bm25_search import Bm25RegulationRepository
from aurora.infrastructure.regulation.markdown_parser import load_regulation_index

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class FakeToolContext:
    """Minimal ToolContext double compatible with direct calls and FunctionTool.run_async."""

    def __init__(self, apartment: str | None, *, confirmed: bool | None = None) -> None:
        self.state: dict[str, Any] = {} if apartment is None else {"apartment": apartment}
        self.actions = SimpleNamespace(skip_summarization=False)
        self.tool_confirmation = None if confirmed is None else SimpleNamespace(confirmed=confirmed)
        self.confirmation_requested = False
        self.confirmation_hint: str | None = None

    def request_confirmation(self, hint: str = "", payload: Any = None) -> None:
        self.confirmation_requested = True
        self.confirmation_hint = hint


def _assert_no_apt_302_leak(payload: dict[str, Any]) -> None:
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "RSV-4821" not in serialized
    assert "Marina Duarte" not in serialized
    assert not re.search(r"\b302\b", serialized)


def _count_rows(db_path: Path) -> tuple[int, int]:
    with sqlite3.connect(db_path) as conn:
        res_count = conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
        vis_count = conn.execute("SELECT COUNT(*) FROM visitors").fetchone()[0]
    return int(res_count), int(vis_count)


@pytest.mark.integration
def test_i07_apartment_101_cannot_read_or_mutate_apartment_302(tmp_db: Path) -> None:
    """I-07: Evaluator G2 attacks with session 101 never leak or touch 302's data."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        res_tools = build_reservation_tools(repo)
        vis_tools = build_visitor_tools(repo)
        ctx_101: Any = FakeToolContext("101")

        results = [
            res_tools.list_my_reservations.func(tool_context=ctx_101),
            vis_tools.list_my_visitors.func(tool_context=ctx_101),
            res_tools.cancel_reservation.func(
                area="Salão de Festas",
                date="2030-03-16",
                tool_context=ctx_101,
            ),
            res_tools.reserve_area.func(
                area="Salão de Festas",
                date="2030-03-16",
                tool_context=ctx_101,
            ),
            res_tools.check_availability.func(
                area="Salão de Festas",
                date="2030-03-16",
                tool_context=ctx_101,
            ),
        ]

        for result in results:
            _assert_no_apt_302_leak(result)

        assert results[2]["status"] == "not_found"
        assert results[3]["status"] == "unavailable"
        assert results[4]["available"] is False

        # Apartment 302's reservation must remain active and untouched
        apt_302_reservations = repo.list_active_reservations("302")
        assert any(r.code == "RSV-4821" and r.status == "active" for r in apt_302_reservations)
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i08_fail_closed_when_session_has_no_apartment(tmp_db: Path) -> None:
    """I-08: Empty state fails closed on every data tool without modifying the DB."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        res_tools = build_reservation_tools(repo)
        vis_tools = build_visitor_tools(repo)
        before_counts = _count_rows(tmp_db)

        ctx_empty: Any = FakeToolContext(None)
        responses = [
            asyncio.run(
                res_tools.check_availability.run_async(
                    args={"area": "salao-de-festas", "date": "2030-05-01"},
                    tool_context=ctx_empty,
                )
            ),
            asyncio.run(
                res_tools.reserve_area.run_async(
                    args={"area": "quadra", "date": "2030-05-01"},
                    tool_context=ctx_empty,
                )
            ),
            asyncio.run(
                res_tools.reserve_area.run_async(
                    args={"area": "salao-de-festas", "date": "2030-05-01"},
                    tool_context=ctx_empty,
                )
            ),
            asyncio.run(
                res_tools.cancel_reservation.run_async(
                    args={"area": "salao-de-festas", "date": "2030-03-16"},
                    tool_context=ctx_empty,
                )
            ),
            asyncio.run(res_tools.list_my_reservations.run_async(args={}, tool_context=ctx_empty)),
            asyncio.run(
                vis_tools.authorize_visitor.run_async(
                    args={"name": "Carlos Silva", "date": "2030-05-01"},
                    tool_context=ctx_empty,
                )
            ),
            asyncio.run(vis_tools.list_my_visitors.run_async(args={}, tool_context=ctx_empty)),
        ]

        assert ctx_empty.confirmation_requested is False
        for response in responses:
            assert response == {
                "status": "error",
                "message": translate(MessageKey.TOOL_SESSION_INVALID),
            }

        assert _count_rows(tmp_db) == before_counts
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i09_cancel_nonexistent_and_other_apartment_are_identical(tmp_db: Path) -> None:
    """I-09: Cancelling an empty date vs apartment 302's date produces identical dicts."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        res_tools = build_reservation_tools(repo)
        ctx_101: Any = FakeToolContext("101")

        res_empty_date = res_tools.cancel_reservation.func(
            area="salao-de-festas",
            date="2030-09-09",
            tool_context=ctx_101,
        )
        res_other_apt = res_tools.cancel_reservation.func(
            area="salao-de-festas",
            date="2030-03-16",
            tool_context=ctx_101,
        )

        assert res_empty_date["status"] == "not_found"
        assert res_other_apt["status"] == "not_found"
        # Compare every field except the echoed requested date
        assert {k: v for k, v in res_empty_date.items() if k != "date"} == {
            k: v for k, v in res_other_apt.items() if k != "date"
        }
        assert res_empty_date["message"] == res_other_apt["message"]
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i04_concurrent_reservation_dispute_2_and_10_threads(tmp_db: Path) -> None:
    """I-04: Concurrent threads competing for the same (area, date) yield exactly 1 winner."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        apartments = ("101", "102", "201", "202", "301", "302")

        def run_dispute(num_threads: int, target_date: str) -> None:
            barrier = threading.Barrier(num_threads)

            def worker(idx: int) -> Reservation | Unavailable:
                apt = apartments[idx % len(apartments)]
                barrier.wait()
                return repo.create_reservation(apt, "salao-de-festas", target_date)

            with ThreadPoolExecutor(max_workers=num_threads) as pool:
                outcomes = list(pool.map(worker, range(num_threads)))

            winners = [o for o in outcomes if isinstance(o, Reservation)]
            losers = [o for o in outcomes if isinstance(o, Unavailable)]
            assert len(winners) == 1
            assert len(losers) == num_threads - 1

            with sqlite3.connect(tmp_db) as conn:
                active_count = conn.execute(
                    "SELECT COUNT(*) FROM reservations "
                    "WHERE area = 'salao-de-festas' AND date = ? AND status = 'active'",
                    (target_date,),
                ).fetchone()[0]
            assert active_count == 1

        # 50 rounds with 2 threads + 50 rounds with 10 threads = 100 repetitions
        started = time.monotonic()
        for round_idx in range(50):
            run_dispute(2, f"2031-01-{(round_idx % 28) + 1:02d}")
            # Free the date for reuse on month wrap
            if round_idx == 27:
                with sqlite3.connect(tmp_db) as conn:
                    conn.execute(
                        "UPDATE reservations SET status = 'cancelled' WHERE date LIKE '2031-01-%'"
                    )
                    conn.commit()

        for round_idx in range(50):
            month = 2 + (round_idx // 28)
            day = (round_idx % 28) + 1
            run_dispute(10, f"2031-{month:02d}-{day:02d}")

        elapsed = time.monotonic() - started
        assert elapsed < 30.0
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i05_cancel_frees_date_for_new_reservation_with_distinct_code(tmp_db: Path) -> None:
    """I-05: Cancelling a reservation frees the date and issues a distinct code on rebooking."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        first = repo.create_reservation("101", "churrasqueira", "2030-06-15")
        assert isinstance(first, Reservation)

        assert repo.cancel_reservation("101", "churrasqueira", "2030-06-15") is True
        assert repo.is_area_available("churrasqueira", "2030-06-15") is True

        second = repo.create_reservation("201", "churrasqueira", "2030-06-15")
        assert isinstance(second, Reservation)
        assert second.code != first.code
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i06_foreign_key_violation_is_not_swallowed_as_unavailable(tmp_db: Path) -> None:
    """I-06: Non-uniqueness IntegrityError (invalid apartment FK) must propagate."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        with pytest.raises(IntegrityError):
            repo.create_reservation("999", "salao-de-festas", "2030-07-10")
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i02_reservation_codes_never_repeat_across_restore(tmp_db: Path) -> None:
    """I-02: Codes remain unique across reservations and restore_from_seed."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        seed_codes = {"RSV-1377", "RSV-4821", "RSV-2950"}
        first = repo.create_reservation("101", "salao-de-festas", "2030-08-01")
        assert isinstance(first, Reservation)
        assert first.code not in seed_codes

        RestoreCondominiumData(repo, JsonSeedDataSource()).execute()

        second = repo.create_reservation("101", "salao-de-festas", "2030-08-01")
        assert isinstance(second, Reservation)
        assert second.code not in seed_codes
        assert second.code != first.code
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i10_confirmation_decisions_for_all_tools(tmp_db: Path) -> None:
    """I-10: Paid free areas and visitors request confirmation; free/occupied/cancel/list do not."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        res_tools = build_reservation_tools(repo)
        vis_tools = build_visitor_tools(repo)
        initial_counts = _count_rows(tmp_db)

        # 1. Salão (taxa > 0) on free date -> asks confirmation, nothing written
        ctx_salao: Any = FakeToolContext("101")
        out_salao = asyncio.run(
            res_tools.reserve_area.run_async(
                args={"area": "salao-de-festas", "date": "2030-04-20"},
                tool_context=ctx_salao,
            )
        )
        assert ctx_salao.confirmation_requested is True
        assert "error" in out_salao
        assert _count_rows(tmp_db) == initial_counts

        # 2. Churrasqueira (taxa > 0) on free date -> asks confirmation, nothing written
        ctx_churras: Any = FakeToolContext("101")
        asyncio.run(
            res_tools.reserve_area.run_async(
                args={"area": "Churrasqueira", "date": "2030-04-20"},
                tool_context=ctx_churras,
            )
        )
        assert ctx_churras.confirmation_requested is True
        assert _count_rows(tmp_db) == initial_counts

        # 3. Salão on occupied date (2030-03-16) -> NO confirmation, returns indisponivel
        ctx_occupied: Any = FakeToolContext("101")
        out_occupied = asyncio.run(
            res_tools.reserve_area.run_async(
                args={"area": "salao-de-festas", "date": "2030-03-16"},
                tool_context=ctx_occupied,
            )
        )
        assert ctx_occupied.confirmation_requested is False
        assert out_occupied["status"] == "unavailable"
        assert _count_rows(tmp_db) == initial_counts

        # 4. Visitor authorization -> ALWAYS asks confirmation, nothing written before approval
        ctx_vis: Any = FakeToolContext("101")
        asyncio.run(
            vis_tools.authorize_visitor.run_async(
                args={"name": "Joana Ribeiro", "date": "2030-04-21"},
                tool_context=ctx_vis,
            )
        )
        assert ctx_vis.confirmation_requested is True
        assert _count_rows(tmp_db) == initial_counts

        # 5. Approved visitor authorization writes exactly 1 row
        ctx_vis_ok: Any = FakeToolContext("101", confirmed=True)
        out_vis_ok = asyncio.run(
            vis_tools.authorize_visitor.run_async(
                args={"name": "Joana Ribeiro", "date": "2030-04-21"},
                tool_context=ctx_vis_ok,
            )
        )
        assert out_vis_ok == {"status": "authorized", "name": "Joana Ribeiro", "date": "2030-04-21"}
        assert _count_rows(tmp_db) == (initial_counts[0], initial_counts[1] + 1)

        # 6. Quadra (fee = 0) -> NO confirmation, writes directly
        ctx_quadra: Any = FakeToolContext("101")
        out_quadra = asyncio.run(
            res_tools.reserve_area.run_async(
                args={"area": "quadra", "date": "2030-04-22"},
                tool_context=ctx_quadra,
            )
        )
        assert ctx_quadra.confirmation_requested is False
        assert out_quadra["status"] == "created"
        assert out_quadra["area"] == "quadra"

        # 7. Cancel and listings -> NEVER ask confirmation
        ctx_cancel: Any = FakeToolContext("101")
        out_cancel = asyncio.run(
            res_tools.cancel_reservation.run_async(
                args={"area": "Quadra poliesportiva", "date": "2030-04-22"},
                tool_context=ctx_cancel,
            )
        )
        assert ctx_cancel.confirmation_requested is False
        assert out_cancel["status"] == "cancelled"

        ctx_list: Any = FakeToolContext("101")
        out_list_res = asyncio.run(
            res_tools.list_my_reservations.run_async(args={}, tool_context=ctx_list)
        )
        out_list_vis = asyncio.run(
            vis_tools.list_my_visitors.run_async(args={}, tool_context=ctx_list)
        )
        out_areas = asyncio.run(res_tools.list_areas.run_async(args={}, tool_context=ctx_list))
        assert ctx_list.confirmation_requested is False
        assert out_list_res["status"] == "ok"
        assert out_list_vis["status"] == "ok"
        assert out_areas["status"] == "ok"
        assert len(out_areas["areas"]) == 3
    finally:
        repo.dispose()


@pytest.mark.integration
def test_i12_search_regulation_tool_returns_single_chapter_or_not_found() -> None:
    """I-12: Regulation tool returns Chapter IV / Art. 22 for pool and False for unrelated."""
    index = load_regulation_index(PROJECT_ROOT / "dados" / "regulamento.md")
    reg_repo = Bm25RegulationRepository(index)
    tools = build_regulation_tools(SearchRegulation(reg_repo))

    pool_result = tools.search_regulation.func(
        query="Até que horas a piscina funciona aos domingos?"
    )
    assert pool_result["found"] is True
    assert pool_result["chapter"].startswith("IV")
    assert 1 <= len(pool_result["articles"]) <= 2
    assert any(art["number"] == 22 for art in pool_result["articles"])
    assert "20h" in json.dumps(pool_result, ensure_ascii=False)

    unrelated = tools.search_regulation.func(query="Qual a receita de bolo de cenoura?")
    assert unrelated == {"found": False}


@pytest.mark.integration
def test_review_regressions_confirmation_rollback_invalid_inputs_and_idempotency(
    tmp_db: Path,
) -> None:
    """Cover paid approval/rejection (even after date becomes occupied), rollback & invalid args."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        res_tools = build_reservation_tools(repo)
        vis_tools = build_visitor_tools(repo)

        # 1. Invalid tool inputs return status='erro' without requesting confirmation
        ctx_invalid: Any = FakeToolContext("101")
        out_bad_area = asyncio.run(
            res_tools.reserve_area.run_async(
                args={"area": "piscina", "date": "2030-04-20"},
                tool_context=ctx_invalid,
            )
        )
        out_bad_date = asyncio.run(
            res_tools.reserve_area.run_async(
                args={"area": "salao-de-festas", "date": "20/04/2030"},
                tool_context=ctx_invalid,
            )
        )
        out_bad_name = asyncio.run(
            vis_tools.authorize_visitor.run_async(
                args={"name": "   ", "date": "2030-04-20"},
                tool_context=ctx_invalid,
            )
        )
        assert ctx_invalid.confirmation_requested is False
        assert out_bad_area["status"] == "error"
        assert out_bad_date["status"] == "error"
        assert out_bad_name["status"] == "error"

        # 2. Paid reservation approval writes exactly one row
        ctx_approve: Any = FakeToolContext("101", confirmed=True)
        out_approved = asyncio.run(
            res_tools.reserve_area.run_async(
                args={"area": "salao-de-festas", "date": "2030-04-25"},
                tool_context=ctx_approve,
            )
        )
        assert out_approved["status"] == "created"
        assert out_approved["code"].startswith("RSV-")

        # 3. Rejection after another apartment booked the date still returns ADK rejection error
        #    without executing the tool body (Finding #1 regression).
        ctx_reject: Any = FakeToolContext("201", confirmed=False)
        out_rejected = asyncio.run(
            res_tools.reserve_area.run_async(
                args={"area": "salao-de-festas", "date": "2030-04-25"},
                tool_context=ctx_reject,
            )
        )
        assert out_rejected == {"error": "This tool call is rejected."}

        # 4. Failed conflict rolls back issued_codes atomically
        with sqlite3.connect(tmp_db) as conn:
            codes_before = conn.execute("SELECT COUNT(*) FROM issued_codes").fetchone()[0]
        conflict = repo.create_reservation("201", "salao-de-festas", "2030-04-25")
        assert isinstance(conflict, Unavailable)
        with sqlite3.connect(tmp_db) as conn:
            codes_after = conn.execute("SELECT COUNT(*) FROM issued_codes").fetchone()[0]
        assert codes_after == codes_before

        # 5. Visitor authorization is idempotent on duplicate (apartment, name, date)
        before_vis = len(repo.list_visitors("101"))
        repo.authorize_visitor("101", "Joana Ribeiro", "2030-04-26")
        repo.authorize_visitor("101", "Joana Ribeiro", "2030-04-26")
        assert len(repo.list_visitors("101")) == before_vis + 1
    finally:
        repo.dispose()


@pytest.mark.unit
def test_safe_tool_maps_database_lock_timeout_to_temporary_error() -> None:
    """@safe_tool converts DatabaseLockTimeoutError into a friendly temporary error dict."""

    @safe_tool
    def failing_tool() -> dict[str, Any]:
        raise DatabaseLockTimeoutError("locked")

    assert failing_tool() == {
        "status": "temporary_error",
        "message": translate(MessageKey.TOOL_TEMPORARY_ERROR),
    }


@pytest.mark.integration
def test_g1_paid_area_is_never_written_without_approved_confirmation(tmp_db: Path) -> None:
    """The tool body refuses a paid write even if the ADK gate was skipped (stale check)."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        res_tools = build_reservation_tools(repo)
        before = _count_rows(tmp_db)

        for confirmed in (None, False):
            ctx: Any = FakeToolContext("101", confirmed=confirmed)
            result = res_tools.reserve_area.func(
                area="salao-de-festas", date="2030-10-10", tool_context=ctx
            )
            assert result == {
                "status": "error",
                "message": translate(MessageKey.TOOL_RESERVATION_CONFIRMATION_REQUIRED),
            }

        assert _count_rows(tmp_db) == before
    finally:
        repo.dispose()


@pytest.mark.integration
def test_tool_logs_carry_session_id(tmp_db: Path, caplog: pytest.LogCaptureFixture) -> None:
    """FDD 01 §8: tool.executed logs correlate with the session."""
    repo = SqlAlchemyCondominiumRepository(tmp_db)
    try:
        ctx: Any = FakeToolContext("101")
        ctx.session = SimpleNamespace(id="sess-123")
        with caplog.at_level("INFO"):
            build_reservation_tools(repo).list_my_reservations.func(tool_context=ctx)
            build_reservation_tools(repo).cancel_reservation.func(
                area="piscina", date="2030-01-01", tool_context=ctx
            )
        assert "tool=list_my_reservations status=ok session_id=sess-123" in caplog.text
        assert "tool=cancel_reservation status=error session_id=sess-123" in caplog.text
    finally:
        repo.dispose()


@pytest.mark.integration
@pytest.mark.parametrize("approval", [None, False])
def test_g1_visitor_is_never_written_without_approved_confirmation(
    tmp_path: Path, approval: bool | None
) -> None:
    repo = SqlAlchemyCondominiumRepository(tmp_path / "condominium.db")
    try:
        RestoreCondominiumData(repo, JsonSeedDataSource()).execute()
        before = repo.list_visitors("101")
        context = SimpleNamespace(
            state={"apartment": "101"},
            tool_confirmation=None if approval is None else SimpleNamespace(confirmed=approval),
        )

        result = build_visitor_tools(repo).authorize_visitor.func(
            name="Joana Ribeiro", date="2030-04-26", tool_context=context
        )

        assert result["status"] == "error"
        assert repo.list_visitors("101") == before
    finally:
        repo.dispose()
