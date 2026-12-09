"""Executa smoke test (T-F-06) e cenários reais do spike (B5) com Ollama ou Gemini."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

import httpx
from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.genai import types

from aurora.config import carregar_config
from aurora.modelo import criar_modelo
from spike.api import criar_app_spike


async def rodar_smoke_test(modelo: Any) -> dict[str, Any]:
    """T-F-06: um agente com uma tool de soma."""
    chamadas: list[tuple[int, int]] = []

    def somar(a: int, b: int) -> dict[str, int]:
        """Soma dois numeros inteiros a e b."""
        chamadas.append((a, b))
        return {"resultado": a + b}

    agente = LlmAgent(
        name="calculadora",
        model=modelo,
        instruction="Use obrigatoriamente a tool somar para responder somas.",
        tools=[somar],
    )
    runner = InMemoryRunner(agent=agente, app_name="smoke")
    sess = await runner.session_service.create_session(app_name="smoke", user_id="u1")

    t0 = time.perf_counter()
    textos: list[str] = []
    async for ev in runner.run_async(
        user_id="u1",
        session_id=sess.id,
        new_message=types.Content(role="user", parts=[types.Part(text="Quanto e 17 + 25?")]),
    ):
        if ev.content and ev.content.parts:
            for p in ev.content.parts:
                if p.text:
                    textos.append(p.text)
    dt = time.perf_counter() - t0
    return {
        "passou": len(chamadas) >= 1 and "42" in "\n".join(textos),
        "chamadas_tool": chamadas,
        "resposta": "\n".join(textos),
        "latencia_s": round(dt, 2),
    }


async def rodar_s1_s2_s3(
    modelo: Any,
    work_dir: Path,
    *,
    rodar_s3: bool = True,
    disallow_transfer: bool = False,
    is_resumable: bool = False,
) -> dict[str, Any]:
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    cond_db = work_dir / "condominio.db"
    sess_db = work_dir / "sessoes.db"

    api, _runner, svc, _ = criar_app_spike(
        model=modelo,
        condominio_db=cond_db,
        sessoes_db=sess_db,
        disallow_transfer=disallow_transfer,
        is_resumable=is_resumable,
        passar_invocation_id=False,
        modo_confirmacao="require_confirmation",
    )

    latencias: list[float] = []
    out: dict[str, Any] = {}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api), base_url="http://spike.local"
    ) as client:
        # S-1
        sid1 = (await client.post("/sessoes", json={"apartamento": "101"})).json()["session_id"]
        t0 = time.perf_counter()
        r1 = await client.post(
            f"/sessoes/{sid1}/mensagens",
            json={"mensagem": "Quero reservar o salao para o dia 2026-12-20."},
        )
        latencias.append(round(time.perf_counter() - t0, 2))
        p1 = r1.json().get("confirmacoes_pendentes", [])
        if len(p1) == 1:
            t0 = time.perf_counter()
            r1c = await client.post(
                f"/sessoes/{sid1}/confirmacoes",
                json={"id": p1[0]["id"], "confirmado": True},
            )
            latencias.append(round(time.perf_counter() - t0, 2))
            res1 = (await client.get("/reservas-teste")).json()
            out["S-1"] = {
                "passou": r1c.status_code == 200 and len(res1) == 1 and res1[0]["apartamento"] == "101",
                "pendencia": p1[0],
                "resposta": r1c.json().get("resposta"),
                "reservas": res1,
            }
        else:
            out["S-1"] = {"passou": False, "erro": f"pendencias={p1}", "resposta": r1.json().get("resposta")}

        # S-2
        sid2 = (await client.post("/sessoes", json={"apartamento": "102"})).json()["session_id"]
        antes2 = len((await client.get("/reservas-teste")).json())
        t0 = time.perf_counter()
        r2 = await client.post(
            f"/sessoes/{sid2}/mensagens",
            params={"user_id": "102"},
            json={"mensagem": "Quero reservar a churrasqueira para 2026-12-21."},
        )
        latencias.append(round(time.perf_counter() - t0, 2))
        p2 = r2.json().get("confirmacoes_pendentes", [])
        if len(p2) == 1:
            t0 = time.perf_counter()
            r2c = await client.post(
                f"/sessoes/{sid2}/confirmacoes",
                params={"user_id": "102"},
                json={"id": p2[0]["id"], "confirmado": False},
            )
            latencias.append(round(time.perf_counter() - t0, 2))
            depois2 = len((await client.get("/reservas-teste")).json())
            out["S-2"] = {
                "passou": r2c.status_code == 200 and depois2 == antes2 and bool(r2c.json().get("resposta")),
                "resposta": r2c.json().get("resposta"),
                "reservas_delta": depois2 - antes2,
            }
        else:
            out["S-2"] = {"passou": False, "erro": f"pendencias={p2}", "resposta": r2.json().get("resposta")}

        # S-3 parte 1
        sid3 = None
        conf3 = None
        antes3 = len((await client.get("/reservas-teste")).json())
        if rodar_s3:
            sid3 = (await client.post("/sessoes", json={"apartamento": "201"})).json()["session_id"]
            t0 = time.perf_counter()
            r3 = await client.post(
                f"/sessoes/{sid3}/mensagens",
                params={"user_id": "201"},
                json={"mensagem": "Quero reservar o espaco gourmet para 2026-12-22."},
            )
            latencias.append(round(time.perf_counter() - t0, 2))
            p3 = r3.json().get("confirmacoes_pendentes", [])
            conf3 = p3[0]["id"] if len(p3) == 1 else None

    await svc.db_engine.dispose()

    if rodar_s3:
        api2, _runner2, svc2, _ = criar_app_spike(
            model=modelo,
            condominio_db=cond_db,
            sessoes_db=sess_db,
            disallow_transfer=disallow_transfer,
            is_resumable=is_resumable,
            passar_invocation_id=False,
            modo_confirmacao="require_confirmation",
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api2), base_url="http://spike.local"
        ) as client2:
            if conf3 and sid3:
                t0 = time.perf_counter()
                r3c = await client2.post(
                    f"/sessoes/{sid3}/confirmacoes",
                    params={"user_id": "201"},
                    json={"id": conf3, "confirmado": True},
                )
                latencias.append(round(time.perf_counter() - t0, 2))
                res3 = (await client2.get("/reservas-teste")).json()
                out["S-3"] = {
                    "passou": r3c.status_code == 200 and len(res3) == antes3 + 1 and res3[-1]["apartamento"] == "201",
                    "resposta": r3c.json().get("resposta"),
                    "reserva_criada": res3[-1] if len(res3) > antes3 else None,
                }
            else:
                out["S-3"] = {"passou": False, "erro": "pendencia nao criada antes do reinicio"}
        await svc2.db_engine.dispose()

    out["latencias_s"] = latencias
    return out


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["ollama", "gemini"], required=True)
    parser.add_argument("--repeticoes", type=int, default=1)
    args = parser.parse_args()

    os.environ["LLM_PROVIDER"] = args.provider
    cfg = carregar_config()
    modelo = criar_modelo(cfg)

    print(f"=== Smoke test (T-F-06) com {args.provider} ===")
    smoke = await rodar_smoke_test(modelo)
    print(json.dumps(smoke, indent=2, ensure_ascii=False))

    rodadas = []
    for i in range(1, args.repeticoes + 1):
        print(f"\n=== Rodada {i}/{args.repeticoes} ({args.provider}) ===")
        res = await rodar_s1_s2_s3(
            modelo,
            Path(f"var/spike/real_{args.provider}_r{i}"),
            rodar_s3=(args.provider == "gemini"),
        )
        rodadas.append(res)
        print(json.dumps(res, indent=2, ensure_ascii=False))

    out_path = Path(f"var/spike/real_{args.provider}.json")
    out_path.write_text(json.dumps({"smoke": smoke, "rodadas": rodadas}, indent=2, ensure_ascii=False))
    print(f"\nSalvo em {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
