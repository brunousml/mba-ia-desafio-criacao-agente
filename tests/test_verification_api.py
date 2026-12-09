"""API tests for health and direct verification routes (Wave 1: A-11)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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
