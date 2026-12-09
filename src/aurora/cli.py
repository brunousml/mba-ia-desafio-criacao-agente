"""Pontos de entrada CLI do pacote aurora."""

from __future__ import annotations

from aurora.config import carregar_config


def api() -> None:
    """Inicia a API HTTP do Residencial Aurora (corpo real na Onda 4).

    Valida a configuração antes de aceitar requisições (F-07) e escuta em
    `AURORA_HOST`:8000 (a imagem define `0.0.0.0`).
    """
    cfg = carregar_config()
    _ = (cfg.aurora_host, 8000)  # uvicorn.run(app, host=cfg.aurora_host, port=8000) na Onda 4
    raise NotImplementedError("aurora-api será implementado na Onda 4.")


def restaurar() -> None:
    """Restaura reservas e visitantes a partir de dados/ (implementado na Onda 1)."""
    raise NotImplementedError("aurora-restaurar será implementado na Onda 1.")
