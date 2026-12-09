"""Unit tests for strict HTTP Pydantic schemas (FDD 04 §5.3 and §5.7)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from aurora.interfaces.http.schemas import (
    ConfirmActionRequest,
    ConversationResponse,
    CreateSessionRequest,
    PendingConfirmationResponse,
    ReservationResponse,
    SendMessageRequest,
    VisitorResponse,
)

pytestmark = pytest.mark.unit


def test_input_schemas_accept_pt_br_contract_and_strict_types() -> None:
    session_req = CreateSessionRequest.model_validate({"apartamento": "101"})
    assert session_req.apartment == "101"

    msg_req = SendMessageRequest.model_validate({"texto": "Olá"})
    assert msg_req.text == "Olá"

    confirm_req = ConfirmActionRequest.model_validate({"id": "conf-1", "confirmado": True})
    assert confirm_req.id == "conf-1"
    assert confirm_req.confirmed is True


@pytest.mark.parametrize(
    ("schema_cls", "payload"),
    [
        (CreateSessionRequest, {"apartment": "101"}),
        (CreateSessionRequest, {"apartamento": 101}),
        (CreateSessionRequest, {"apartamento": ""}),
        (SendMessageRequest, {"text": "Olá"}),
        (SendMessageRequest, {"texto": 123}),
        (ConfirmActionRequest, {"id": "c1", "confirmed": True}),
        (ConfirmActionRequest, {"id": "c1", "confirmado": "false"}),
        (ConfirmActionRequest, {"id": "c1", "confirmado": "true"}),
        (ConfirmActionRequest, {"id": "c1", "confirmado": 1}),
        (ConfirmActionRequest, {"id": "c1", "confirmado": 0}),
    ],
)
def test_input_schemas_reject_invalid_types_or_english_keys(schema_cls, payload: dict) -> None:
    with pytest.raises(ValidationError):
        schema_cls.model_validate(payload)


def test_output_schemas_serialize_with_pt_br_aliases() -> None:
    res = ReservationResponse(code="RSV-1377", area="quadra", date="2030-03-09")
    assert res.model_dump(by_alias=True) == {
        "codigo": "RSV-1377",
        "area": "quadra",
        "data": "2030-03-09",
    }

    vis = VisitorResponse(name="Marina Duarte", date="2030-03-16")
    assert vis.model_dump(by_alias=True) == {
        "nome": "Marina Duarte",
        "data": "2030-03-16",
    }

    conv = ConversationResponse(
        reply="",
        pending_confirmations=[
            PendingConfirmationResponse(id="c1", action="reservar_area", details={"taxa": 80.0})
        ],
    )
    assert conv.model_dump(by_alias=True) == {
        "resposta": "",
        "confirmacoes_pendentes": [
            {"id": "c1", "acao": "reservar_area", "detalhes": {"taxa": 80.0}}
        ],
    }
