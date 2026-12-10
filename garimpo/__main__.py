"""Uso: python -m garimpo [--config config.yaml] [--estado estado/state.json]
                          [--outbox outbox] [--resultado tmp/resultado.json] [--forcar-lote]"""
from __future__ import annotations

import argparse
import json
import os
import sys

import yaml

from .nucleo import executa


def resumo_texto(r: dict) -> str:
    st = r["estatisticas"]
    linhas = [
        f"Garimpo {r['agora']} (primeira execução: {'sim' if r['primeira_vez'] else 'não'})",
        f"Fontes: {r['fontes_total']} feeds/buscas + BCB SGS; falharam: {len(r['falhas'])}",
        f"Coletados {st['coletados']} | já vistos {st['ja_vistos']} | antigos {st['antigos']} | "
        f"descartados {st['descartados']} | duplicados {st['deduplicados']} | mantidos {st['mantidos']} | "
        f"urgentes {st['urgentes']}",
        f"Fila pendente: {r['pendentes_na_fila']} (vencidos agora: {r['pendentes_vencidos']})",
    ]
    for k, v in sorted(st["motivos_descarte"].items(), key=lambda x: -x[1])[:10]:
        linhas.append(f"  descarte: {k} = {v}")
    for fid, erro in sorted(r["falhas"].items()):
        linhas.append(f"  FALHA {fid}: {erro}")
    for u in r["urgentes"]:
        linhas.append(f"  URGENTE [{u['regra']}] {u['titulo']}")
    if r["lote"]:
        linhas.append(f"Lote com {len(r['lote'])} itens:")
        for n, i in enumerate(r["lote"], 1):
            linhas.append(f"  {n:2d}. ({i['pontos']:g}) {i['titulo']} [{i['fonte']}]")
    linhas.append("Commits: " + (" / ".join(c["mensagem"] for c in r["commits"]) or "nenhum (nada a enviar)"))
    return "\n".join(linhas)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="garimpo")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--estado", default="estado/state.json")
    ap.add_argument("--outbox", default="outbox")
    ap.add_argument("--resultado", default="tmp/resultado.json")
    ap.add_argument("--forcar-lote", action="store_true", help="gera o lote agora, sem esperar 30 min")
    ap.add_argument("--sem-semente", action="store_true",
                    help="mesmo sem estado, usa a janela normal (24h) em vez da janela de semente")
    a = ap.parse_args(argv)
    with open(a.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    r = executa(cfg, a.estado, a.outbox, forcar_lote=a.forcar_lote, ignorar_semente=a.sem_semente)
    os.makedirs(os.path.dirname(os.path.abspath(a.resultado)), exist_ok=True)
    with open(a.resultado, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)
    texto = resumo_texto(r)
    print(texto)
    resumo_gh = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo_gh:
        with open(resumo_gh, "a", encoding="utf-8") as f:
            f.write("```\n" + texto + "\n```\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
