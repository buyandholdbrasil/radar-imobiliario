"""Escreve o outbox (lotes e urgentes) e apaga arquivos antigos."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BRT = ZoneInfo("America/Sao_Paulo")
NOTA = ("Itens coletados automaticamente por regras simples (sem IA). Nada foi publicado. "
        "Escolha os que valem post, confira cada dado na fonte original e escreva rascunhos "
        "para aprovação humana.")
_ARQ = re.compile(r"^(batch|urgent)-(\d{8})-(\d{6})\.json$")


def carimbo(agora: datetime) -> str:
    return agora.astimezone(BRT).strftime("%Y%m%d-%H%M%S")


def _item_publico(it: dict) -> dict:
    return {
        "titulo": it["titulo"],
        "link": it["link"],
        "fonte": it.get("fonte_nome"),
        "veiculo": it.get("veiculo"),
        "tambem_em": [f for f in it.get("fontes", []) if f not in (it.get("veiculo"), it.get("fonte_nome"))],
        "publicado": it.get("publicado"),
        "pontos": it.get("pontos"),
        "motivos": it.get("motivos", []),
        "urgente": bool(it.get("urgente")),
        "regra_urgente": it.get("urgente"),
        "dado_oficial": bool(it.get("dado_oficial")),
        "resumo": it.get("resumo") or "",
    }


def _escreve_json(caminho: str, dados: dict) -> None:
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
        f.write("\n")


def escreve_urgente(itens: list[dict], outbox: str, agora: datetime) -> str:
    caminho = os.path.join(outbox, f"urgent-{carimbo(agora)}.json")
    _escreve_json(caminho, {
        "tipo": "urgente",
        "gerado_em": agora.astimezone(BRT).isoformat(),
        "quantidade": len(itens),
        "nota": NOTA,
        "itens": [_item_publico(i) for i in itens],
    })
    # Arquivo fixo que muda a cada urgente: a rotina do Grok Bot vigia esta página.
    linhas = [f"# Último urgente: {agora.astimezone(BRT).strftime('%d/%m/%Y %H:%M:%S')} (horário de Brasília)", "",
              f"Arquivo completo: `{os.path.basename(caminho)}`.", ""]
    for it in itens:
        linhas.append(f"- **{it.get('titulo', '')}** ({it.get('veiculo') or it.get('fonte') or ''})")
        linhas.append(f"  - Link: {it.get('link', '')}")
    with open(os.path.join(outbox, "URGENTE.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")
    return caminho


def _quando(iso: str | None) -> str:
    if not iso:
        return "sem data"
    try:
        return datetime.fromisoformat(iso).astimezone(BRT).strftime("%d/%m %H:%M")
    except ValueError:
        return iso


def escreve_lote(itens: list[dict], outbox: str, agora: datetime) -> list[str]:
    caminho = os.path.join(outbox, f"batch-{carimbo(agora)}.json")
    _escreve_json(caminho, {
        "tipo": "lote",
        "gerado_em": agora.astimezone(BRT).isoformat(),
        "quantidade": len(itens),
        "nota": NOTA,
        "itens": [_item_publico(i) for i in itens],
    })
    md = [f"# Último lote: {agora.astimezone(BRT).strftime('%d/%m/%Y %H:%M')} (horário de Brasília)", "",
          f"{len(itens)} itens, do mais pontuado para o menos. Arquivo completo: "
          f"`{os.path.basename(caminho)}`.", "",
          "> " + NOTA, ""]
    for n, it in enumerate(itens, 1):
        fonte = it.get("veiculo") or it.get("fonte_nome")
        outras = [f for f in it.get("fontes", []) if f != fonte]
        extra = f" (também em: {', '.join(outras)})" if outras else ""
        selo = " **[URGENTE]**" if it.get("urgente") else ""
        md += [f"{n}. **{it['titulo']}**{selo}",
               f"   - Fonte: {fonte}{extra} · publicado {_quando(it.get('publicado'))} · **{it.get('pontos'):g} pontos**",
               f"   - Link: {it['link']}",
               f"   - Por quê: {'; '.join(it.get('motivos', [])) or 'fonte do setor'}",
               ""]
    with open(os.path.join(outbox, "LATEST.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    return [caminho, os.path.join(outbox, "LATEST.md")]


def poda_outbox(outbox: str, agora: datetime, dias: float) -> list[str]:
    if not os.path.isdir(outbox):
        return []
    corte = (agora - timedelta(days=dias)).astimezone(BRT).replace(tzinfo=None)
    apagados = []
    for nome in sorted(os.listdir(outbox)):
        m = _ARQ.match(nome)
        if not m:
            continue
        quando = datetime.strptime(m.group(2) + m.group(3), "%Y%m%d%H%M%S")
        if quando < corte:
            os.remove(os.path.join(outbox, nome))
            apagados.append(nome)
    return apagados
