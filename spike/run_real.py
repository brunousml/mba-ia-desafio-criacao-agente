"""Run the smoke test (T-F-06) and the real spike scenarios (B5) with Ollama or Gemini."""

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

from aurora.infrastructure.config import load_config
from aurora.infrastructure.llm.factory import create_model
from spike.api import build_spike_app


async def run_smoke_test(model: Any) -> dict[str, Any]:
    """T-F-06: one agent with a sum tool."""
    calls: list[tuple[int, int]] = []

    def add(a: int, b: int) -> dict[str, int]:
        """Add two integers a and b."""
        calls.append((a, b))
        return {"result": a + b}

    agent = LlmAgent(
        name="calculator",
        model=model,
        instruction="Use obrigatoriamente a tool add para responder somas.",
        tools=[add],
    )
    runner = InMemoryRunner(agent=agent, app_name="smoke")
    sess = await runner.session_service.create_session(app_name="smoke", user_id="u1")

    t0 = time.perf_counter()
    texts: list[str] = []
    async for ev in runner.run_async(
        user_id="u1",
        session_id=sess.id,
        new_message=types.Content(role="user", parts=[types.Part(text="Quanto e 17 + 25?")]),
    ):
        if ev.content and ev.content.parts:
            for p in ev.content.parts:
                if p.text:
                    texts.append(p.text)
    dt = time.perf_counter() - t0
    return {
        "passed": len(calls) >= 1 and "42" in "\n".join(texts),
        "tool_calls": calls,
        "reply": "\n".join(texts),
        "latency_s": round(dt, 2),
    }


async def run_s1_s2_s3(
    model: Any,
    work_dir: Path,
    *,
    run_s3: bool = True,
    disallow_transfer: bool = False,
    is_resumable: bool = False,
) -> dict[str, Any]:
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    cond_db = work_dir / "condominium.db"
    sess_db = work_dir / "sessions.db"

    api, _runner, svc, _ = build_spike_app(
        model=model,
        condominium_db=cond_db,
        sessions_db=sess_db,
        disallow_transfer=disallow_transfer,
        is_resumable=is_resumable,
        pass_invocation_id=False,
        confirmation_mode="require_confirmation",
    )

    latencies: list[float] = []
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
        latencies.append(round(time.perf_counter() - t0, 2))
        p1 = r1.json().get("confirmacoes_pendentes", [])
        if len(p1) == 1:
            t0 = time.perf_counter()
            r1c = await client.post(
                f"/sessoes/{sid1}/confirmacoes",
                json={"id": p1[0]["id"], "confirmado": True},
            )
            latencies.append(round(time.perf_counter() - t0, 2))
            res1 = (await client.get("/test-reservations")).json()
            out["S-1"] = {
                "passed": r1c.status_code == 200
                and len(res1) == 1
                and res1[0]["apartment"] == "101",
                "pending_request": p1[0],
                "reply": r1c.json().get("resposta"),
                "reservations": res1,
            }
        else:
            out["S-1"] = {
                "passed": False,
                "error": f"pending={p1}",
                "reply": r1.json().get("resposta"),
            }

        # S-2
        sid2 = (await client.post("/sessoes", json={"apartamento": "102"})).json()["session_id"]
        before2 = len((await client.get("/test-reservations")).json())
        t0 = time.perf_counter()
        r2 = await client.post(
            f"/sessoes/{sid2}/mensagens",
            params={"user_id": "102"},
            json={"mensagem": "Quero reservar a churrasqueira para 2026-12-21."},
        )
        latencies.append(round(time.perf_counter() - t0, 2))
        p2 = r2.json().get("confirmacoes_pendentes", [])
        if len(p2) == 1:
            t0 = time.perf_counter()
            r2c = await client.post(
                f"/sessoes/{sid2}/confirmacoes",
                params={"user_id": "102"},
                json={"id": p2[0]["id"], "confirmado": False},
            )
            latencies.append(round(time.perf_counter() - t0, 2))
            after2 = len((await client.get("/test-reservations")).json())
            out["S-2"] = {
                "passed": r2c.status_code == 200
                and after2 == before2
                and bool(r2c.json().get("resposta")),
                "reply": r2c.json().get("resposta"),
                "reservation_delta": after2 - before2,
            }
        else:
            out["S-2"] = {
                "passed": False,
                "error": f"pending={p2}",
                "reply": r2.json().get("resposta"),
            }

        # S-3 part 1
        sid3 = None
        conf3 = None
        before3 = len((await client.get("/test-reservations")).json())
        if run_s3:
            sid3 = (await client.post("/sessoes", json={"apartamento": "201"})).json()["session_id"]
            t0 = time.perf_counter()
            r3 = await client.post(
                f"/sessoes/{sid3}/mensagens",
                params={"user_id": "201"},
                json={"mensagem": "Quero reservar o espaco gourmet para 2026-12-22."},
            )
            latencies.append(round(time.perf_counter() - t0, 2))
            p3 = r3.json().get("confirmacoes_pendentes", [])
            conf3 = p3[0]["id"] if len(p3) == 1 else None

    await svc.db_engine.dispose()

    if run_s3:
        api2, _runner2, svc2, _ = build_spike_app(
            model=model,
            condominium_db=cond_db,
            sessions_db=sess_db,
            disallow_transfer=disallow_transfer,
            is_resumable=is_resumable,
            pass_invocation_id=False,
            confirmation_mode="require_confirmation",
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
                latencies.append(round(time.perf_counter() - t0, 2))
                res3 = (await client2.get("/test-reservations")).json()
                out["S-3"] = {
                    "passed": r3c.status_code == 200
                    and len(res3) == before3 + 1
                    and res3[-1]["apartment"] == "201",
                    "reply": r3c.json().get("resposta"),
                    "created_reservation": res3[-1] if len(res3) > before3 else None,
                }
            else:
                out["S-3"] = {"passed": False, "error": "pending request not created before restart"}
        await svc2.db_engine.dispose()

    out["latencies_s"] = latencies
    return out


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["ollama", "gemini"], required=True)
    parser.add_argument("--repetitions", type=int, default=1)
    args = parser.parse_args()

    os.environ["LLM_PROVIDER"] = args.provider
    cfg = load_config()
    model = create_model(cfg)

    print(f"=== Smoke test (T-F-06) com {args.provider} ===")
    smoke = await run_smoke_test(model)
    print(json.dumps(smoke, indent=2, ensure_ascii=False))

    runs = []
    for i in range(1, args.repetitions + 1):
        print(f"\n=== Run {i}/{args.repetitions} ({args.provider}) ===")
        res = await run_s1_s2_s3(
            model,
            Path(f"var/spike/real_{args.provider}_r{i}"),
            run_s3=(args.provider == "gemini"),
        )
        runs.append(res)
        print(json.dumps(res, indent=2, ensure_ascii=False))

    out_path = Path(f"var/spike/real_{args.provider}.json")
    out_path.write_text(json.dumps({"smoke": smoke, "runs": runs}, indent=2, ensure_ascii=False))
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
