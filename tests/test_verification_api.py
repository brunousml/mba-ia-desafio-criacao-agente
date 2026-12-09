"""API tests for health and direct verification routes (Wave 1: A-11)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aurora.interfaces.http.app import create_app

pytestmark = pytest.mark.api


def test_a11_verificacao_saude_e_rotas_diretas(
    api_client: tuple[TestClient, Path, Path],
) -> None:
    """A-11: /saude, /apartamentos/{n}/reservas, /apartamentos/{n}/visitantes read SQLite directly."""
    client, condominio_db, _sessoes_db = api_client

    health = client.get("/saude")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    res_101 = client.get("/apartamentos/101/reservas")
    assert res_101.status_code == 200
    assert res_101.json() == [
        {"codigo": "RSV-1377", "area": "quadra", "data": "2030-03-09"}
    ]

    vis_302 = client.get("/apartamentos/302/visitantes")
    assert vis_302.status_code == 200
    assert vis_302.json() == [
        {"nome": "Marina Duarte", "data": "2030-03-16"}
    ]

    # Insert an earlier active reservation and a cancelled one directly in SQLite (R7-06).
    conn = sqlite3.connect(str(condominio_db))
    try:
        conn.execute(
            "INSERT INTO reservas (codigo, apartamento, area, data, status) "
            "VALUES ('RSV-EARLY1', '101', 'churrasqueira', '2030-03-01', 'ativa')"
        )
        conn.execute(
            "INSERT INTO reservas (codigo, apartamento, area, data, status) "
            "VALUES ('RSV-CANC01', '101', 'salao-de-festas', '2030-03-05', 'cancelada')"
        )
        conn.execute(
            "INSERT INTO visitantes (apartamento, nome, data) "
            "VALUES ('302', 'Carlos Silva', '2030-03-10')"
        )
        conn.commit()
    finally:
        conn.close()

    # Must reflect changes immediately without restarting, ordered by date, only active.
    res_101_updated = client.get("/apartamentos/101/reservas")
    assert res_101_updated.status_code == 200
    assert res_101_updated.json() == [
        {"codigo": "RSV-EARLY1", "area": "churrasqueira", "data": "2030-03-01"},
        {"codigo": "RSV-1377", "area": "quadra", "data": "2030-03-09"},
    ]

    vis_302_updated = client.get("/apartamentos/302/visitantes")
    assert vis_302_updated.status_code == 200
    assert vis_302_updated.json() == [
        {"nome": "Carlos Silva", "data": "2030-03-10"},
        {"nome": "Marina Duarte", "data": "2030-03-16"},
    ]


def test_verificacao_apartamento_inexistente_e_rota_404(
    api_client: tuple[TestClient, Path, Path],
) -> None:
    """Unknown apartment returns 200 empty lists; unknown path returns 404."""
    client, _condominio_db, _sessoes_db = api_client

    assert client.get("/apartamentos/999/reservas").status_code == 200
    assert client.get("/apartamentos/999/reservas").json() == []
    assert client.get("/apartamentos/999/visitantes").status_code == 200
    assert client.get("/apartamentos/999/visitantes").json() == []
    assert client.get("/rota-inexistente").status_code == 404


def test_verificacao_saude_503_e_shutdown_lifespan(tmp_path: Path) -> None:
    """GET /saude returns 503 when not ready and lifespan resets ready=False on shutdown."""
    app = create_app(
        condominio_db=tmp_path / "condominio.db",
        sessoes_db=tmp_path / "sessoes.db",
    )

    with TestClient(app) as client:
        assert app.state.ready is True
        assert client.get("/saude").status_code == 200

        app.state.ready = False
        resp_503 = client.get("/saude")
        assert resp_503.status_code == 503
        app.state.ready = True

    assert app.state.ready is False
