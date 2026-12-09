"""Executa a matriz do spike (S-1 a S-8 e S-10 a S-12).

Sem argumentos: varre as 6 combinações com ModeloFalso.
Com --gemini: roda só a combinação vencedora (C4) com o Gemini do .env.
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

from aurora.config import carregar_config
from aurora.modelo import criar_modelo
from spike.api import criar_app_spike
from spike.modelo_falso import ModeloFalso

BASE_DIR = Path("var/spike")
TODOS_CENARIOS = frozenset({"S-1", "S-2", "S-3", "S-4", "S-5", "S-6", "S-7", "S-8", "S-10", "S-11", "S-12"})
CENARIOS_GEMINI = "S-1,S-2,S-3,S-4,S-5,S-6,S-7,S-8"  # S-10 a S-12 só registram comportamento e dependem do ModeloFalso


@dataclass
class Combinacao:
    nome: str
    disallow_transfer: bool
    is_resumable: bool
    passar_invocation_id: bool
    modo_confirmacao: str = "require_confirmation"


async def _client_for(api: Any) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=api)
    return httpx.AsyncClient(transport=transport, base_url="http://spike.local")


def _limpar_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


async def rodar_combinacao(
    comb: Combinacao,
    *,
    fabrica_modelo: Callable[[], Any] = ModeloFalso,
    cenarios: frozenset[str] = TODOS_CENARIOS,
    sufixo: str = "",
) -> dict[str, Any]:
    real = fabrica_modelo is not ModeloFalso
    work_dir = BASE_DIR / (comb.nome + sufixo)
    _limpar_dir(work_dir)
    cond_db = work_dir / "condominio.db"
    sess_db = work_dir / "sessoes.db"

    modelo = fabrica_modelo()
    api, _runner, sess_svc, gravar_tool = criar_app_spike(
        model=modelo,
        condominio_db=cond_db,
        sessoes_db=sess_db,
        disallow_transfer=comb.disallow_transfer,
        is_resumable=comb.is_resumable,
        passar_invocation_id=comb.passar_invocation_id,
        modo_confirmacao=comb.modo_confirmacao,
    )

    resultados: dict[str, Any] = {
        "combinacao": comb.nome,
        "adk_version": google.adk.__version__,
        "config": {
            "disallow_transfer": comb.disallow_transfer,
            "is_resumable": comb.is_resumable,
            "passar_invocation_id": comb.passar_invocation_id,
            "modo_confirmacao": comb.modo_confirmacao,
        },
        "cenarios": {},
        "extra": {},
    }

    # Checar declaracao da tool (tool_context some?)
    decl = gravar_tool._get_declaration()
    decl_dict = decl.model_dump(exclude_none=True, by_alias=True) if decl else {}
    resultados["extra"]["tool_declaration"] = decl_dict
    resultados["extra"]["event_loop_thread"] = threading.current_thread().name

    async with await _client_for(api) as client:
        # ---------- S-1: Pedir, aprovar ----------
        r = await client.post("/sessoes", json={"apartamento": "101"})
        sid_s1 = r.json()["session_id"]
        r1 = await client.post(
            f"/sessoes/{sid_s1}/mensagens",
            json={"mensagem": "quero reservar area=salao data=2026-12-20"},
        )
        pends_s1 = r1.json()["confirmacoes_pendentes"]
        if len(pends_s1) != 1:
            resultados["cenarios"]["S-1"] = {
                "passou": False,
                "evidencia": f"esperava 1 pendencia, veio {pends_s1}",
            }
            conf_id_s1 = None
        else:
            conf_id_s1 = pends_s1[0]["id"]
            r2 = await client.post(
                f"/sessoes/{sid_s1}/confirmacoes",
                json={"id": conf_id_s1, "confirmado": True},
            )
            reservas = (await client.get("/reservas-teste")).json()
            ev_s1 = (await client.get(f"/sessoes/{sid_s1}/eventos")).json()
            resultados["extra"]["s1_sample_event_request"] = next(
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
                and len(reservas) == 1
                and reservas[0]["area"] == "salao"
                and reservas[0]["apartamento"] == "101"
                and len(r2.json()["confirmacoes_pendentes"]) == 0
            )
            resultados["cenarios"]["S-1"] = {
                "passou": ok_s1,
                "evidencia": {
                    "status": r2.status_code,
                    "autores": r2.json().get("autores"),
                    "resposta": r2.json().get("resposta"),
                    "reservas_count": len(reservas),
                    "reserva_0": reservas[0] if reservas else None,
                    "pendentes_pos": len(r2.json().get("confirmacoes_pendentes", [])),
                },
            }

        # ---------- S-4: Reenviar mesma confirmacao apos S-1 ----------
        if conf_id_s1:
            r4 = await client.post(
                f"/sessoes/{sid_s1}/confirmacoes",
                json={"id": conf_id_s1, "confirmado": True},
            )
            reservas_s4 = (await client.get("/reservas-teste")).json()
            resultados["cenarios"]["S-4"] = {
                "passou": r4.status_code == 409 and len(reservas_s4) == 1,
                "evidencia": {
                    "status": r4.status_code,
                    "reservas_count": len(reservas_s4),
                },
            }
        else:
            resultados["cenarios"]["S-4"] = {"passou": False, "evidencia": "S-1 sem conf_id"}

        # ---------- S-5: Mensagem nova depois da confirmacao ----------
        r5 = await client.post(
            f"/sessoes/{sid_s1}/mensagens",
            json={"mensagem": "oi tudo bem?"},
        )
        resultados["cenarios"]["S-5"] = {
            "passou": r5.status_code == 200 and bool(r5.json().get("resposta")),
            "evidencia": {
                "status": r5.status_code,
                "autores": r5.json().get("autores"),
                "resposta": r5.json().get("resposta"),
            },
        }

        # ---------- S-6: Apos transferencia, assunto que e do principal ----------
        r6 = await client.post(
            f"/sessoes/{sid_s1}/mensagens",
            json={"mensagem": "tenho um assunto geral para o principal"},
        )
        autores_s6 = r6.json().get("autores", [])
        resp_s6 = r6.json().get("resposta", "")
        resultados["cenarios"]["S-6"] = {
            "passou": r6.status_code == 200
            and "principal" in autores_s6
            and (real or "Principal respondeu" in resp_s6),
            "evidencia": {
                "autores": autores_s6,
                "resposta": resp_s6,
            },
        }

        # ---------- S-2: Pedir, negar ----------
        r = await client.post("/sessoes", json={"apartamento": "102"})
        sid_s2 = r.json()["session_id"]
        reservas_antes_s2 = len((await client.get("/reservas-teste")).json())
        r2_ask = await client.post(
            f"/sessoes/{sid_s2}/mensagens",
            params={"user_id": "102"},
            json={"mensagem": "quero reservar area=churrasqueira data=2026-12-21"},
        )
        pends_s2 = r2_ask.json()["confirmacoes_pendentes"]
        if len(pends_s2) != 1:
            resultados["cenarios"]["S-2"] = {
                "passou": False,
                "evidencia": f"esperava 1 pendencia, veio {pends_s2}",
            }
        else:
            r2_deny = await client.post(
                f"/sessoes/{sid_s2}/confirmacoes",
                params={"user_id": "102"},
                json={"id": pends_s2[0]["id"], "confirmado": False},
            )
            reservas_depois_s2 = len((await client.get("/reservas-teste")).json())
            ev_s2 = (
                await client.get(f"/sessoes/{sid_s2}/eventos", params={"user_id": "102"})
            ).json()
            fr_gravar = [
                p["functionResponse"]
                for e in ev_s2
                for p in (e.get("content") or {}).get("parts", [])
                if p.get("functionResponse", {}).get("name") == "gravar"
            ]
            resultados["cenarios"]["S-2"] = {
                "passou": (
                    r2_deny.status_code == 200
                    and reservas_depois_s2 == reservas_antes_s2
                    and len(r2_deny.json()["confirmacoes_pendentes"]) == 0
                    and bool(r2_deny.json().get("resposta"))
                ),
                "evidencia": {
                    "autores": r2_deny.json().get("autores"),
                    "resposta": r2_deny.json().get("resposta"),
                    "reservas_delta": reservas_depois_s2 - reservas_antes_s2,
                    "fr_gravar_negada": fr_gravar,
                },
            }

        # ---------- S-3 (Parte 1): Criar pendencia antes do reinicio ----------
        r = await client.post("/sessoes", json={"apartamento": "201"})
        sid_s3 = r.json()["session_id"]
        reservas_antes_s3 = len((await client.get("/reservas-teste")).json())
        r3_ask = await client.post(
            f"/sessoes/{sid_s3}/mensagens",
            params={"user_id": "201"},
            json={"mensagem": "quero reservar area=gourmet data=2026-12-22"},
        )
        pends_s3 = r3_ask.json()["confirmacoes_pendentes"]
        conf_id_s3 = pends_s3[0]["id"] if len(pends_s3) == 1 else None

    # Encerrar engine antigo para simular reinicio real do processo
    await sess_svc.db_engine.dispose()

    # ---------- S-3 (Parte 2): Novo Runner/API/DatabaseSessionService no mesmo SQLite ----------
    modelo2 = fabrica_modelo()
    api2, _runner2, sess_svc2, _ = criar_app_spike(
        model=modelo2,
        condominio_db=cond_db,
        sessoes_db=sess_db,
        disallow_transfer=comb.disallow_transfer,
        is_resumable=comb.is_resumable,
        passar_invocation_id=comb.passar_invocation_id,
        modo_confirmacao=comb.modo_confirmacao,
    )

    async with await _client_for(api2) as client2:
        if conf_id_s3:
            r3_ok = await client2.post(
                f"/sessoes/{sid_s3}/confirmacoes",
                params={"user_id": "201"},
                json={"id": conf_id_s3, "confirmado": True},
            )
            reservas_s3 = (await client2.get("/reservas-teste")).json()
            nova = reservas_s3[-1] if len(reservas_s3) > reservas_antes_s3 else None
            resultados["cenarios"]["S-3"] = {
                "passou": (
                    r3_ok.status_code == 200
                    and len(reservas_s3) == reservas_antes_s3 + 1
                    and nova is not None
                    and nova["area"] == "gourmet"
                    and nova["apartamento"] == "201"
                ),
                "evidencia": {
                    "status": r3_ok.status_code,
                    "autores": r3_ok.json().get("autores"),
                    "resposta": r3_ok.json().get("resposta"),
                    "reserva_criada": nova,
                },
            }
        else:
            resultados["cenarios"]["S-3"] = {"passou": False, "evidencia": "sem pendencia antes do reinicio"}

        # ---------- S-7: Pergunta para o AgentTool ----------
        r = await client2.post("/sessoes", json={"apartamento": "301"})
        sid_s7 = r.json()["session_id"]
        r7 = await client2.post(
            f"/sessoes/{sid_s7}/mensagens",
            params={"user_id": "301"},
            json={"mensagem": "qual o horario de silencio no regulamento?"},
        )
        ev_s7 = (
            await client2.get(f"/sessoes/{sid_s7}/eventos", params={"user_id": "301"})
        ).json()
        ev_s7_str = json.dumps(ev_s7)
        tem_ler_regra = "ler_regra" in ev_s7_str
        tem_segredo = "SEGREDO_INTERNO_CAPITULO_1" in ev_s7_str
        tem_consulta = "consulta" in ev_s7_str
        resultados["cenarios"]["S-7"] = {
            "passou": (
                r7.status_code == 200
                and tem_consulta
                and not tem_ler_regra
            ),
            "evidencia": {
                "autores": r7.json().get("autores"),
                "resposta": r7.json().get("resposta"),
                "tem_consulta_nos_eventos": tem_consulta,
                "tem_ler_regra_nos_eventos": tem_ler_regra,
                "tem_segredo_no_texto_final": tem_segredo,
                "num_eventos": len(ev_s7),
            },
        }

        # ---------- S-8: Duas sessoes aprovando ao mesmo tempo ----------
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
            reservas_antes_s8 = len((await client2.get("/reservas-teste")).json())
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
            reservas_depois_s8 = len((await client2.get("/reservas-teste")).json())
            resultados["cenarios"]["S-8"] = {
                "passou": (
                    res_a.status_code == 200
                    and res_b.status_code == 200
                    and reservas_depois_s8 == reservas_antes_s8 + 2
                ),
                "evidencia": {
                    "status_a": res_a.status_code,
                    "status_b": res_b.status_code,
                    "reservas_delta": reservas_depois_s8 - reservas_antes_s8,
                },
            }
        else:
            resultados["cenarios"]["S-8"] = {"passou": False, "evidencia": "pendencias nao criadas"}

        if cenarios & {"S-10", "S-11", "S-12"}:
            # ---------- S-10: Mensagem nova com pendencia aberta, depois aprovar ----------
            s10 = (await client2.post("/sessoes", json={"apartamento": "501"})).json()["session_id"]
            reservas_antes_s10 = len((await client2.get("/reservas-teste")).json())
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
                reservas_meio_s10 = len((await client2.get("/reservas-teste")).json())
                pends_meio_s10 = r10_msg.json()["confirmacoes_pendentes"]
                r10_ok = await client2.post(
                    f"/sessoes/{s10}/confirmacoes",
                    params={"user_id": "501"},
                    json={"id": p10[0]["id"], "confirmado": True},
                )
                reservas_fim_s10 = len((await client2.get("/reservas-teste")).json())
                resultados["cenarios"]["S-10"] = {
                    "passou": reservas_meio_s10 == reservas_antes_s10,
                    "evidencia": {
                        "executou_sem_aprovacao": reservas_meio_s10 != reservas_antes_s10,
                        "pendencia_listada_apos_msg": len(pends_meio_s10),
                        "status_aprovacao_posterior": r10_ok.status_code,
                        "executou_na_aprovacao_posterior": reservas_fim_s10 - reservas_meio_s10,
                        "autores_aprovacao": r10_ok.json().get("autores") if r10_ok.status_code == 200 else None,
                    },
                }
            else:
                resultados["cenarios"]["S-10"] = {"passou": False, "evidencia": "sem pendencia"}

            # ---------- S-11: Modelo falha na retomada ----------
            s11 = (await client2.post("/sessoes", json={"apartamento": "502"})).json()["session_id"]
            reservas_antes_s11 = len((await client2.get("/reservas-teste")).json())
            p11 = (
                await client2.post(
                    f"/sessoes/{s11}/mensagens",
                    params={"user_id": "502"},
                    json={"mensagem": "reservar area=quadra data=2026-12-25"},
                )
            ).json()["confirmacoes_pendentes"]
            if len(p11) == 1:
                modelo2.armar_falha()
                erro_s11 = None
                try:
                    await client2.post(
                        f"/sessoes/{s11}/confirmacoes",
                        params={"user_id": "502"},
                        json={"id": p11[0]["id"], "confirmado": True},
                    )
                except Exception as exc:
                    erro_s11 = f"{type(exc).__name__}: {exc}"
                finally:
                    modelo2.resetar_falha()
                reservas_pos_s11 = len((await client2.get("/reservas-teste")).json())
                ev_s11 = (
                    await client2.get(f"/sessoes/{s11}/eventos", params={"user_id": "502"})
                ).json()
                fr_conf_gravada = any(
                    p.get("functionResponse", {}).get("name") == "adk_request_confirmation"
                    for e in ev_s11
                    for p in (e.get("content") or {}).get("parts", [])
                )
                resultados["cenarios"]["S-11"] = {
                    "passou": True,  # informativo/comportamental
                    "evidencia": {
                        "erro_capturado": erro_s11,
                        "tool_executou_antes_do_llm": reservas_pos_s11 - reservas_antes_s11,
                        "fr_confirmacao_gravada_no_banco": fr_conf_gravada,
                    },
                }
            else:
                resultados["cenarios"]["S-11"] = {"passou": False, "evidencia": "sem pendencia"}

            # ---------- S-12: Duas confirmacoes simultaneas na mesma sessao (sem trava nossa) ----------
            s12 = (await client2.post("/sessoes", json={"apartamento": "503"})).json()["session_id"]
            reservas_antes_s12 = len((await client2.get("/reservas-teste")).json())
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
                reservas_pos_s12 = len((await client2.get("/reservas-teste")).json())
                resultados["cenarios"]["S-12"] = {
                    "passou": True,  # informativo
                    "evidencia": {
                        "respostas": [
                            r.status_code if isinstance(r, httpx.Response) else f"{type(r).__name__}: {r}"
                            for r in r12_results
                        ],
                        "execucoes_tool": reservas_pos_s12 - reservas_antes_s12,
                    },
                }
            else:
                resultados["cenarios"]["S-12"] = {"passou": False, "evidencia": "sem pendencia"}

    await sess_svc2.db_engine.dispose()
    return resultados


def _filtrar(res: dict[str, Any], cenarios: frozenset[str]) -> None:
    res["cenarios"] = {k: v for k, v in res["cenarios"].items() if k in cenarios}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gemini", action="store_true", help="roda só C4 com o Gemini do .env")
    parser.add_argument("--repeticoes", type=int, default=1)
    parser.add_argument("--cenarios", default=None, help="ex.: S-1,S-2,S-3")
    args = parser.parse_args()

    if args.gemini:
        os.environ["LLM_PROVIDER"] = "gemini"
        modelo = criar_modelo(carregar_config())
        cenarios = frozenset((args.cenarios or CENARIOS_GEMINI).split(","))
        desconhecidos = cenarios - TODOS_CENARIOS
        if desconhecidos:
            parser.error(f"cenários desconhecidos: {sorted(desconhecidos)}")
        c4 = Combinacao("C4_sem_bloqueio_nao_resumable", disallow_transfer=False, is_resumable=False, passar_invocation_id=False)
        todos = []
        for i in range(1, args.repeticoes + 1):
            print(f"\n=== Gemini: C4, rodada {i}/{args.repeticoes} ===")
            res = await rodar_combinacao(c4, fabrica_modelo=lambda: modelo, cenarios=cenarios, sufixo=f"_gemini_r{i}")
            _filtrar(res, cenarios)
            todos.append(res)
            for cid, data in sorted(res["cenarios"].items()):
                print(f"  {cid}: {'PASS' if data['passou'] else 'FAIL'} | {json.dumps(data['evidencia'], ensure_ascii=False)[:300]}")
        out_path = BASE_DIR / "matriz_gemini.json"
        out_path.write_text(json.dumps(todos, indent=2, ensure_ascii=False))
        print(f"\nSalvo em {out_path}")
        return

    combinacoes = [
        # 1. Bloqueios ligados + resumable=True + invocation_id
        Combinacao("C1_bloqueio_resumable_inv", disallow_transfer=True, is_resumable=True, passar_invocation_id=True),
        # 2. Bloqueios desligados + resumable=True + invocation_id
        Combinacao("C2_sem_bloqueio_resumable_inv", disallow_transfer=False, is_resumable=True, passar_invocation_id=True),
        # 3. Bloqueios ligados + resumable=False
        Combinacao("C3_bloqueio_nao_resumable", disallow_transfer=True, is_resumable=False, passar_invocation_id=False),
        # 4. Bloqueios desligados + resumable=False
        Combinacao("C4_sem_bloqueio_nao_resumable", disallow_transfer=False, is_resumable=False, passar_invocation_id=False),
        # 5. Bloqueios desligados + resumable=True + SEM passar invocation_id
        Combinacao("C5_sem_bloqueio_resumable_sem_inv", disallow_transfer=False, is_resumable=True, passar_invocation_id=False),
        # 6. Bloqueios desligados + resumable=True + request_confirmation manual
        Combinacao("C6_sem_bloqueio_resumable_manual", disallow_transfer=False, is_resumable=True, passar_invocation_id=True, modo_confirmacao="request_confirmation"),
    ]

    todos = []
    for comb in combinacoes:
        print(f"\n=== Rodando {comb.nome} ===")
        res = await rodar_combinacao(comb)
        todos.append(res)
        for cid, data in res["cenarios"].items():
            status = "PASS" if data["passou"] else "FAIL"
            print(f"  {cid}: {status} | {data['evidencia']}")

    out_path = BASE_DIR / "matriz_resultados.json"
    out_path.write_text(json.dumps(todos, indent=2, ensure_ascii=False))
    print(f"\nSalvo em {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
