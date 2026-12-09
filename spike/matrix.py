"""Run the spike matrix (S-1 to S-8 and S-10 to S-12).

Without arguments: run the 6 combinations with FakeModel.
With --gemini: run only the winning combination (C4) with Gemini from .env.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import google.adk
import httpx

from aurora.infrastructure.config import load_config
from aurora.infrastructure.llm.factory import create_model
from spike.api import build_spike_app
from spike.fake_model import FakeModel

BASE_DIR = Path("var/spike")
ALL_SCENARIOS = frozenset(
    {"S-1", "S-2", "S-3", "S-4", "S-5", "S-6", "S-7", "S-8", "S-10", "S-11", "S-12"}
)
GEMINI_SCENARIOS = (
    "S-1,S-2,S-3,S-4,S-5,S-6,S-7,S-8"  # S-10 to S-12 only record behavior and need FakeModel
)


@dataclass
class Combination:
    name: str
    disallow_transfer: bool
    is_resumable: bool
    pass_invocation_id: bool
    confirmation_mode: str = "require_confirmation"


async def _client_for(api: Any) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=api)
    return httpx.AsyncClient(transport=transport, base_url="http://spike.local")


def _reset_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


async def run_combination(
    comb: Combination,
    *,
    model_factory: Callable[[], Any] = FakeModel,
    scenarios: frozenset[str] = ALL_SCENARIOS,
    suffix: str = "",
) -> dict[str, Any]:
    real = model_factory is not FakeModel
    work_dir = BASE_DIR / (comb.name + suffix)
    _reset_dir(work_dir)
    cond_db = work_dir / "condominium.db"
    sess_db = work_dir / "sessions.db"

    model = model_factory()
    api, _runner, sess_svc, record_tool = build_spike_app(
        model=model,
        condominium_db=cond_db,
        sessions_db=sess_db,
        disallow_transfer=comb.disallow_transfer,
        is_resumable=comb.is_resumable,
        pass_invocation_id=comb.pass_invocation_id,
        confirmation_mode=comb.confirmation_mode,
    )

    results: dict[str, Any] = {
        "combination": comb.name,
        "adk_version": google.adk.__version__,
        "config": {
            "disallow_transfer": comb.disallow_transfer,
            "is_resumable": comb.is_resumable,
            "pass_invocation_id": comb.pass_invocation_id,
            "confirmation_mode": comb.confirmation_mode,
        },
        "scenarios": {},
        "extra": {},
    }

    # Check the tool declaration (is tool_context hidden?)
    decl = record_tool._get_declaration()
    decl_dict = decl.model_dump(exclude_none=True, by_alias=True) if decl else {}
    results["extra"]["tool_declaration"] = decl_dict
    results["extra"]["event_loop_thread"] = threading.current_thread().name

    async with await _client_for(api) as client:
        # ---------- S-1: Request, approve ----------
        r = await client.post("/sessoes", json={"apartamento": "101"})
        sid_s1 = r.json()["session_id"]
        r1 = await client.post(
            f"/sessoes/{sid_s1}/mensagens",
            json={"mensagem": "quero reservar area=salao data=2026-12-20"},
        )
        pending_s1 = r1.json()["confirmacoes_pendentes"]
        if len(pending_s1) != 1:
            results["scenarios"]["S-1"] = {
                "passed": False,
                "evidence": f"expected 1 pending request, got {pending_s1}",
            }
            conf_id_s1 = None
        else:
            conf_id_s1 = pending_s1[0]["id"]
            r2 = await client.post(
                f"/sessoes/{sid_s1}/confirmacoes",
                json={"id": conf_id_s1, "confirmado": True},
            )
            reservations = (await client.get("/test-reservations")).json()
            ev_s1 = (await client.get(f"/sessoes/{sid_s1}/eventos")).json()
            results["extra"]["s1_sample_event_request"] = next(
                (
                    e
                    for e in ev_s1
                    if any(
                        p.get("functionCall", {}).get("name") == "adk_request_confirmation"
                        for p in (e.get("content") or {}).get("parts", [])
                    )
                ),
                None,
            )
            ok_s1 = (
                r2.status_code == 200
                and len(reservations) == 1
                and reservations[0]["area"] == "salao"
                and reservations[0]["apartment"] == "101"
                and len(r2.json()["confirmacoes_pendentes"]) == 0
            )
            results["scenarios"]["S-1"] = {
                "passed": ok_s1,
                "evidence": {
                    "status": r2.status_code,
                    "authors": r2.json().get("authors"),
                    "reply": r2.json().get("resposta"),
                    "reservation_count": len(reservations),
                    "reservation_0": reservations[0] if reservations else None,
                    "pending_after": len(r2.json().get("confirmacoes_pendentes", [])),
                },
            }

        # ---------- S-4: Resend the same confirmation after S-1 ----------
        if conf_id_s1:
            r4 = await client.post(
                f"/sessoes/{sid_s1}/confirmacoes",
                json={"id": conf_id_s1, "confirmado": True},
            )
            rows_s4 = (await client.get("/test-reservations")).json()
            results["scenarios"]["S-4"] = {
                "passed": r4.status_code == 409 and len(rows_s4) == 1,
                "evidence": {
                    "status": r4.status_code,
                    "reservation_count": len(rows_s4),
                },
            }
        else:
            results["scenarios"]["S-4"] = {"passed": False, "evidence": "S-1 has no conf_id"}

        # ---------- S-5: New message after the confirmation ----------
        r5 = await client.post(
            f"/sessoes/{sid_s1}/mensagens",
            json={"mensagem": "oi tudo bem?"},
        )
        results["scenarios"]["S-5"] = {
            "passed": r5.status_code == 200 and bool(r5.json().get("resposta")),
            "evidence": {
                "status": r5.status_code,
                "authors": r5.json().get("authors"),
                "reply": r5.json().get("resposta"),
            },
        }

        # ---------- S-6: After a transfer, a topic owned by root ----------
        r6 = await client.post(
            f"/sessoes/{sid_s1}/mensagens",
            json={"mensagem": "tenho um assunto geral para o principal"},
        )
        authors_s6 = r6.json().get("authors", [])
        resp_s6 = r6.json().get("resposta", "")
        results["scenarios"]["S-6"] = {
            "passed": r6.status_code == 200
            and "root" in authors_s6
            and (real or "Root answered" in resp_s6),
            "evidence": {
                "authors": authors_s6,
                "reply": resp_s6,
            },
        }

        # ---------- S-2: Request, deny ----------
        r = await client.post("/sessoes", json={"apartamento": "102"})
        sid_s2 = r.json()["session_id"]
        before_s2 = len((await client.get("/test-reservations")).json())
        r2_ask = await client.post(
            f"/sessoes/{sid_s2}/mensagens",
            params={"user_id": "102"},
            json={"mensagem": "quero reservar area=churrasqueira data=2026-12-21"},
        )
        pending_s2 = r2_ask.json()["confirmacoes_pendentes"]
        if len(pending_s2) != 1:
            results["scenarios"]["S-2"] = {
                "passed": False,
                "evidence": f"expected 1 pending request, got {pending_s2}",
            }
        else:
            r2_deny = await client.post(
                f"/sessoes/{sid_s2}/confirmacoes",
                params={"user_id": "102"},
                json={"id": pending_s2[0]["id"], "confirmado": False},
            )
            after_s2 = len((await client.get("/test-reservations")).json())
            ev_s2 = (
                await client.get(f"/sessoes/{sid_s2}/eventos", params={"user_id": "102"})
            ).json()
            record_responses = [
                p["functionResponse"]
                for e in ev_s2
                for p in (e.get("content") or {}).get("parts", [])
                if p.get("functionResponse", {}).get("name") == "record"
            ]
            results["scenarios"]["S-2"] = {
                "passed": (
                    r2_deny.status_code == 200
                    and after_s2 == before_s2
                    and len(r2_deny.json()["confirmacoes_pendentes"]) == 0
                    and bool(r2_deny.json().get("resposta"))
                ),
                "evidence": {
                    "authors": r2_deny.json().get("authors"),
                    "reply": r2_deny.json().get("resposta"),
                    "reservation_delta": after_s2 - before_s2,
                    "denied_record_responses": record_responses,
                },
            }

        # ---------- S-3 (Part 1): Create a pending request before restarting ----------
        r = await client.post("/sessoes", json={"apartamento": "201"})
        sid_s3 = r.json()["session_id"]
        before_s3 = len((await client.get("/test-reservations")).json())
        r3_ask = await client.post(
            f"/sessoes/{sid_s3}/mensagens",
            params={"user_id": "201"},
            json={"mensagem": "quero reservar area=gourmet data=2026-12-22"},
        )
        pending_s3 = r3_ask.json()["confirmacoes_pendentes"]
        conf_id_s3 = pending_s3[0]["id"] if len(pending_s3) == 1 else None

    # Dispose the old engine to simulate a real process restart
    await sess_svc.db_engine.dispose()

    # ---------- S-3 (Part 2): New Runner/API/DatabaseSessionService on the same SQLite ----------
    model2 = model_factory()
    api2, _runner2, sess_svc2, _ = build_spike_app(
        model=model2,
        condominium_db=cond_db,
        sessions_db=sess_db,
        disallow_transfer=comb.disallow_transfer,
        is_resumable=comb.is_resumable,
        pass_invocation_id=comb.pass_invocation_id,
        confirmation_mode=comb.confirmation_mode,
    )

    async with await _client_for(api2) as client2:
        if conf_id_s3:
            r3_ok = await client2.post(
                f"/sessoes/{sid_s3}/confirmacoes",
                params={"user_id": "201"},
                json={"id": conf_id_s3, "confirmado": True},
            )
            rows_s3 = (await client2.get("/test-reservations")).json()
            new_row = rows_s3[-1] if len(rows_s3) > before_s3 else None
            results["scenarios"]["S-3"] = {
                "passed": (
                    r3_ok.status_code == 200
                    and len(rows_s3) == before_s3 + 1
                    and new_row is not None
                    and new_row["area"] == "gourmet"
                    and new_row["apartment"] == "201"
                ),
                "evidence": {
                    "status": r3_ok.status_code,
                    "authors": r3_ok.json().get("authors"),
                    "reply": r3_ok.json().get("resposta"),
                    "created_reservation": new_row,
                },
            }
        else:
            results["scenarios"]["S-3"] = {
                "passed": False,
                "evidence": "no pending request before restart",
            }

        # ---------- S-7: Question for the AgentTool ----------
        r = await client2.post("/sessoes", json={"apartamento": "301"})
        sid_s7 = r.json()["session_id"]
        r7 = await client2.post(
            f"/sessoes/{sid_s7}/mensagens",
            params={"user_id": "301"},
            json={"mensagem": "qual o horario de silencio no regulamento?"},
        )
        ev_s7 = (await client2.get(f"/sessoes/{sid_s7}/eventos", params={"user_id": "301"})).json()
        ev_s7_str = json.dumps(ev_s7)
        has_read_rule = "read_rule" in ev_s7_str
        has_secret = "INTERNAL_SECRET_CHAPTER_1" in ev_s7_str
        has_lookup = "lookup" in ev_s7_str
        results["scenarios"]["S-7"] = {
            "passed": (r7.status_code == 200 and has_lookup and not has_read_rule),
            "evidence": {
                "authors": r7.json().get("authors"),
                "reply": r7.json().get("resposta"),
                "events_have_lookup": has_lookup,
                "events_have_read_rule": has_read_rule,
                "final_text_has_secret": has_secret,
                "event_count": len(ev_s7),
            },
        }

        # ---------- S-8: Two sessions approving at the same time ----------
        s8a = (await client2.post("/sessoes", json={"apartamento": "401"})).json()["session_id"]
        s8b = (await client2.post("/sessoes", json={"apartamento": "402"})).json()["session_id"]
        p8a = (
            await client2.post(
                f"/sessoes/{s8a}/mensagens",
                params={"user_id": "401"},
                json={"mensagem": "reservar area=salao_a data=2026-12-23"},
            )
        ).json()["confirmacoes_pendentes"]
        p8b = (
            await client2.post(
                f"/sessoes/{s8b}/mensagens",
                params={"user_id": "402"},
                json={"mensagem": "reservar area=salao_b data=2026-12-23"},
            )
        ).json()["confirmacoes_pendentes"]
        if len(p8a) == 1 and len(p8b) == 1:
            before_s8 = len((await client2.get("/test-reservations")).json())
            res_a, res_b = await asyncio.gather(
                client2.post(
                    f"/sessoes/{s8a}/confirmacoes",
                    params={"user_id": "401"},
                    json={"id": p8a[0]["id"], "confirmado": True},
                ),
                client2.post(
                    f"/sessoes/{s8b}/confirmacoes",
                    params={"user_id": "402"},
                    json={"id": p8b[0]["id"], "confirmado": True},
                ),
            )
            after_s8 = len((await client2.get("/test-reservations")).json())
            results["scenarios"]["S-8"] = {
                "passed": (
                    res_a.status_code == 200
                    and res_b.status_code == 200
                    and after_s8 == before_s8 + 2
                ),
                "evidence": {
                    "status_a": res_a.status_code,
                    "status_b": res_b.status_code,
                    "reservation_delta": after_s8 - before_s8,
                },
            }
        else:
            results["scenarios"]["S-8"] = {
                "passed": False,
                "evidence": "pending requests not created",
            }

        if scenarios & {"S-10", "S-11", "S-12"}:
            # ---------- S-10: New message while pending, then approve ----------
            s10 = (await client2.post("/sessoes", json={"apartamento": "501"})).json()["session_id"]
            before_s10 = len((await client2.get("/test-reservations")).json())
            p10 = (
                await client2.post(
                    f"/sessoes/{s10}/mensagens",
                    params={"user_id": "501"},
                    json={"mensagem": "reservar area=piscina data=2026-12-24"},
                )
            ).json()["confirmacoes_pendentes"]
            if len(p10) == 1:
                r10_msg = await client2.post(
                    f"/sessoes/{s10}/mensagens",
                    params={"user_id": "501"},
                    json={"mensagem": "antes disso, qual o horario de silencio?"},
                )
                mid_s10 = len((await client2.get("/test-reservations")).json())
                pending_mid_s10 = r10_msg.json()["confirmacoes_pendentes"]
                r10_ok = await client2.post(
                    f"/sessoes/{s10}/confirmacoes",
                    params={"user_id": "501"},
                    json={"id": p10[0]["id"], "confirmado": True},
                )
                end_s10 = len((await client2.get("/test-reservations")).json())
                results["scenarios"]["S-10"] = {
                    "passed": mid_s10 == before_s10,
                    "evidence": {
                        "ran_without_approval": mid_s10 != before_s10,
                        "pending_listed_after_message": len(pending_mid_s10),
                        "later_approval_status": r10_ok.status_code,
                        "ran_on_later_approval": end_s10 - mid_s10,
                        "approval_authors": r10_ok.json().get("authors")
                        if r10_ok.status_code == 200
                        else None,
                    },
                }
            else:
                results["scenarios"]["S-10"] = {"passed": False, "evidence": "no pending request"}

            # ---------- S-11: Model fails on resume ----------
            s11 = (await client2.post("/sessoes", json={"apartamento": "502"})).json()["session_id"]
            before_s11 = len((await client2.get("/test-reservations")).json())
            p11 = (
                await client2.post(
                    f"/sessoes/{s11}/mensagens",
                    params={"user_id": "502"},
                    json={"mensagem": "reservar area=quadra data=2026-12-25"},
                )
            ).json()["confirmacoes_pendentes"]
            if len(p11) == 1:
                model2.arm_failure()
                error_s11 = None
                try:
                    await client2.post(
                        f"/sessoes/{s11}/confirmacoes",
                        params={"user_id": "502"},
                        json={"id": p11[0]["id"], "confirmado": True},
                    )
                except Exception as exc:
                    error_s11 = f"{type(exc).__name__}: {exc}"
                finally:
                    model2.reset_failure()
                after_s11 = len((await client2.get("/test-reservations")).json())
                ev_s11 = (
                    await client2.get(f"/sessoes/{s11}/eventos", params={"user_id": "502"})
                ).json()
                confirmation_response_persisted = any(
                    p.get("functionResponse", {}).get("name") == "adk_request_confirmation"
                    for e in ev_s11
                    for p in (e.get("content") or {}).get("parts", [])
                )
                results["scenarios"]["S-11"] = {
                    "passed": True,  # informational/behavioral
                    "evidence": {
                        "captured_error": error_s11,
                        "tool_ran_before_llm": after_s11 - before_s11,
                        "confirmation_response_persisted": confirmation_response_persisted,
                    },
                }
            else:
                results["scenarios"]["S-11"] = {"passed": False, "evidence": "no pending request"}

            # ---------- S-12: Two simultaneous confirmations in one session (no lock of ours) ----------
            s12 = (await client2.post("/sessoes", json={"apartamento": "503"})).json()["session_id"]
            before_s12 = len((await client2.get("/test-reservations")).json())
            p12 = (
                await client2.post(
                    f"/sessoes/{s12}/mensagens",
                    params={"user_id": "503"},
                    json={"mensagem": "reservar area=auditorio data=2026-12-26"},
                )
            ).json()["confirmacoes_pendentes"]
            if len(p12) == 1:
                r12_results = await asyncio.gather(
                    client2.post(
                        f"/sessoes/{s12}/confirmacoes",
                        params={"user_id": "503"},
                        json={"id": p12[0]["id"], "confirmado": True},
                    ),
                    client2.post(
                        f"/sessoes/{s12}/confirmacoes",
                        params={"user_id": "503"},
                        json={"id": p12[0]["id"], "confirmado": True},
                    ),
                    return_exceptions=True,
                )
                after_s12 = len((await client2.get("/test-reservations")).json())
                results["scenarios"]["S-12"] = {
                    "passed": True,  # informational
                    "evidence": {
                        "responses": [
                            r.status_code
                            if isinstance(r, httpx.Response)
                            else f"{type(r).__name__}: {r}"
                            for r in r12_results
                        ],
                        "tool_executions": after_s12 - before_s12,
                    },
                }
            else:
                results["scenarios"]["S-12"] = {"passed": False, "evidence": "no pending request"}

    await sess_svc2.db_engine.dispose()
    return results


def _filter(res: dict[str, Any], scenarios: frozenset[str]) -> None:
    res["scenarios"] = {k: v for k, v in res["scenarios"].items() if k in scenarios}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gemini", action="store_true", help="run only C4 with Gemini from .env")
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--scenarios", default=None, help="e.g. S-1,S-2,S-3")
    args = parser.parse_args()

    if args.gemini:
        os.environ["LLM_PROVIDER"] = "gemini"
        model = create_model(load_config())
        scenarios = frozenset((args.scenarios or GEMINI_SCENARIOS).split(","))
        unknown = scenarios - ALL_SCENARIOS
        if unknown:
            parser.error(f"unknown scenarios: {sorted(unknown)}")
        c4 = Combination(
            "C4_unblocked_non_resumable",
            disallow_transfer=False,
            is_resumable=False,
            pass_invocation_id=False,
        )
        all_runs = []
        for i in range(1, args.repetitions + 1):
            print(f"\n=== Gemini: C4, run {i}/{args.repetitions} ===")
            res = await run_combination(
                c4, model_factory=lambda: model, scenarios=scenarios, suffix=f"_gemini_r{i}"
            )
            _filter(res, scenarios)
            all_runs.append(res)
            for cid, data in sorted(res["scenarios"].items()):
                print(
                    f"  {cid}: {'PASS' if data['passed'] else 'FAIL'} | {json.dumps(data['evidence'], ensure_ascii=False)[:300]}"
                )
        out_path = BASE_DIR / "matrix_gemini.json"
        out_path.write_text(json.dumps(all_runs, indent=2, ensure_ascii=False))
        print(f"\nSaved to {out_path}")
        return

    combinations = [
        # 1. Transfer blocks on + resumable=True + invocation_id
        Combination(
            "C1_blocked_resumable_inv",
            disallow_transfer=True,
            is_resumable=True,
            pass_invocation_id=True,
        ),
        # 2. Transfer blocks off + resumable=True + invocation_id
        Combination(
            "C2_unblocked_resumable_inv",
            disallow_transfer=False,
            is_resumable=True,
            pass_invocation_id=True,
        ),
        # 3. Transfer blocks on + resumable=False
        Combination(
            "C3_blocked_non_resumable",
            disallow_transfer=True,
            is_resumable=False,
            pass_invocation_id=False,
        ),
        # 4. Transfer blocks off + resumable=False
        Combination(
            "C4_unblocked_non_resumable",
            disallow_transfer=False,
            is_resumable=False,
            pass_invocation_id=False,
        ),
        # 5. Transfer blocks off + resumable=True + WITHOUT invocation_id
        Combination(
            "C5_unblocked_resumable_no_inv",
            disallow_transfer=False,
            is_resumable=True,
            pass_invocation_id=False,
        ),
        # 6. Transfer blocks off + resumable=True + manual request_confirmation
        Combination(
            "C6_unblocked_resumable_manual",
            disallow_transfer=False,
            is_resumable=True,
            pass_invocation_id=True,
            confirmation_mode="request_confirmation",
        ),
    ]

    all_runs = []
    for comb in combinations:
        print(f"\n=== Running {comb.name} ===")
        res = await run_combination(comb)
        all_runs.append(res)
        for cid, data in res["scenarios"].items():
            status = "PASS" if data["passed"] else "FAIL"
            print(f"  {cid}: {status} | {data['evidence']}")

    out_path = BASE_DIR / "matrix_results.json"
    out_path.write_text(json.dumps(all_runs, indent=2, ensure_ascii=False))
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
