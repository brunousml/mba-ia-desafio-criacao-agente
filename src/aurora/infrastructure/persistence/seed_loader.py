"""Read-only seed data loader reading JSON files from dados/."""

from __future__ import annotations

import json
import os
from pathlib import Path

from aurora.domain.entities import (
    Apartment,
    Area,
    Reservation,
    SeedSnapshot,
    Visitor,
)


def resolve_data_dir(explicit: Path | None = None) -> Path:
    """Resolve the read-only `dados/` directory path."""
    if explicit is not None:
        return explicit

    env_dir = os.environ.get("AURORA_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir)

    cwd_candidate = Path.cwd() / "dados"
    if cwd_candidate.is_dir():
        return cwd_candidate

    # Fallback relative to repository/package root (/app/src/aurora/... -> /app/dados)
    repo_candidate = Path(__file__).resolve().parents[4] / "dados"
    if repo_candidate.is_dir():
        return repo_candidate

    return cwd_candidate


class JsonSeedDataSource:
    """SeedDataSource implementation reading `dados/*.json` without ever writing to them."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = resolve_data_dir(data_dir)

    @property
    def data_dir(self) -> Path:
        return self._data_dir

    def _read_json(self, filename: str) -> list[dict]:
        path = self._data_dir / filename
        return json.loads(path.read_text(encoding="utf-8"))

    def load_snapshot(self) -> SeedSnapshot:
        apartments = tuple(
            Apartment(number=str(row["numero"]), resident=str(row["morador"]))
            for row in self._read_json("apartamentos.json")
        )
        areas = tuple(
            Area(id=str(row["id"]), name=str(row["nome"]), fee=float(row["taxa"]))
            for row in self._read_json("areas.json")
        )
        reservations = tuple(
            Reservation(
                code=str(row["codigo"]),
                apartment=str(row["apartamento"]),
                area=str(row["area"]),
                date=str(row["data"]),
                status="active",
            )
            for row in self._read_json("reservas.json")
        )
        visitors = tuple(
            Visitor(
                apartment=str(row["apartamento"]),
                name=str(row["nome"]),
                date=str(row["data"]),
            )
            for row in self._read_json("visitantes.json")
        )
        return SeedSnapshot(
            apartments=apartments,
            areas=areas,
            reservations=reservations,
            visitors=visitors,
        )
