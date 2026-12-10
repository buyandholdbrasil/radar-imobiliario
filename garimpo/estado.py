"""Estado entre execuções (fica no cache do GitHub Actions, não no repositório)."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta

VERSAO = 1


def novo_estado(agora: datetime) -> dict:
    return {
        "versao": VERSAO,
        "criado_em": agora.isoformat(),
        "vistos": {},        # chave_url -> iso de quando foi visto
        "titulos": [],       # [{"k": chave, "t": titulo_normalizado, "ts": iso}]
        "pendentes": [],     # fila de itens que ainda não saíram em lote
        "ultimo_lote": None,  # iso da última checagem de lote
        "urgencias": {},     # nome_da_regra -> iso do último envio urgente
        "sgs": {},           # codigo -> {"data", "valor"}
        "saude": {},
        "rodada": 0,         # contador de execuções (rodízio das buscas do Google)         # fonte_id -> {"falhas_seguidas": n, "ultimo_erro": str}
    }


def carrega(caminho: str, agora: datetime) -> tuple[dict, bool]:
    """Retorna (estado, primeira_vez). Arquivo ausente ou corrompido = primeira vez."""
    try:
        with open(caminho, encoding="utf-8") as f:
            est = json.load(f)
        if not isinstance(est, dict) or est.get("versao") != VERSAO:
            raise ValueError("versão diferente")
    except (OSError, ValueError):
        return novo_estado(agora), True
    base = novo_estado(agora)
    base.update(est)
    return base, False


def salva(estado: dict, caminho: str) -> None:
    pasta = os.path.dirname(os.path.abspath(caminho))
    os.makedirs(pasta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=pasta, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, caminho)


def _iso(s: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(s) if s else None
    except ValueError:
        return None


def poda(estado: dict, agora: datetime, dias_vistos: float, horas_pendente: float) -> dict:
    """Esquece o que foi visto há mais de `dias_vistos` e tira da fila o que venceu."""
    corte = agora - timedelta(days=dias_vistos)
    estado["vistos"] = {k: v for k, v in estado["vistos"].items() if (_iso(v) or agora) >= corte}
    estado["titulos"] = [t for t in estado["titulos"] if (_iso(t.get("ts")) or agora) >= corte]
    corte_p = agora - timedelta(hours=horas_pendente)
    antes = len(estado["pendentes"])
    estado["pendentes"] = [p for p in estado["pendentes"] if (_iso(p.get("entrou_em")) or agora) >= corte_p]
    return {"pendentes_vencidos": antes - len(estado["pendentes"])}
