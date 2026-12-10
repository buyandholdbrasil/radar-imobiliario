"""Filtro, pontuação, urgência e deduplicação. Tudo por regras explícitas."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from .texto import acha_termo, chave, normaliza, parecidos, tokens


# ------------------------------------------------------------- descarte

def motivo_descarte(item: dict, cfg: dict) -> str | None:
    """Retorna o termo que tirou o item do tema, ou None se ele fica."""
    d = cfg.get("descarte") or {}
    veiculo = normaliza(item.get("veiculo"))
    for v in d.get("veiculos", []) or []:
        if veiculo and normaliza(v) == veiculo:
            return f"veículo bloqueado: {v}"
    texto = normaliza(f"{item.get('titulo', '')} {item.get('resumo', '')}")
    for termo in d.get("salvo_se", []) or []:
        if acha_termo(termo, texto):
            return None
    for termo in d.get("palavras", []) or []:
        if acha_termo(termo, texto):
            return termo
    return None


# ------------------------------------------------------------ pontuação

def pontua(item: dict, cfg: dict, agora: datetime | None = None) -> tuple[float, list[str], float]:
    """Retorna (pontos_total, motivos, pontos_so_de_palavras).

    Cada termo de config.pontuacao.palavras soma seu peso se aparecer no
    título, ou peso x peso_resumo se aparecer só no resumo.
    """
    p = cfg.get("pontuacao") or {}
    pesos = p.get("palavras", {}) or {}
    fator_resumo = float(p.get("peso_resumo", 0.5))
    titulo = normaliza(item.get("titulo"))
    resumo = normaliza(item.get("resumo"))
    total_palavras = 0.0
    motivos: list[str] = []
    for termo, peso in pesos.items():
        peso = float(peso)
        if acha_termo(termo, titulo):
            total_palavras += peso
            motivos.append(f"{'+' if peso >= 0 else ''}{peso:g} {termo.rstrip('*')} (título)")
        elif resumo and acha_termo(termo, resumo):
            v = peso * fator_resumo
            total_palavras += v
            motivos.append(f"{'+' if v >= 0 else ''}{v:g} {termo.rstrip('*')} (resumo)")
    total = total_palavras
    pf = float(item.get("peso_fonte", 0) or 0)
    if pf:
        total += pf
        motivos.append(f"+{pf:g} fonte {item.get('fonte_nome')}")
    extras = max(0, len(item.get("fontes", [])) - 1)
    if extras:
        b = extras * float(p.get("bonus_por_fonte_extra", 2))
        total += b
        motivos.append(f"+{b:g} em {extras + 1} fontes")
    if agora and item.get("publicado"):
        try:
            idade = agora - datetime.fromisoformat(item["publicado"])
            if idade <= timedelta(hours=float(p.get("bonus_frescor_h", 2))):
                b = float(p.get("bonus_frescor", 2))
                total += b
                motivos.append(f"+{b:g} recente")
        except ValueError:
            pass
    if item.get("motivo_extra"):
        motivos.append(item["motivo_extra"])
    return round(total, 2), motivos, total_palavras


# ------------------------------------------------------------- urgência

def _grupo_bate(grupo: list[str], texto: str, fonte_id: str) -> bool:
    for termo in grupo:
        termo = str(termo)
        if termo.startswith("fonte:"):
            if fonte_id == termo[6:]:
                return True
        elif acha_termo(termo, texto):
            return True
    return False


def regra_urgente(item: dict, cfg: dict) -> str | None:
    """Nome da primeira regra de urgência que bate, ou None."""
    if item.get("urgente_forcado"):
        return "Dado novo do Banco Central"
    fonte_id = item.get("fonte_id", "")
    titulo = normaliza(item.get("titulo"))
    completo = normaliza(f"{item.get('titulo', '')} {item.get('resumo', '')}")
    for regra in cfg.get("urgencia", []) or []:
        texto = titulo if regra.get("so_no_titulo", True) else completo
        grupos = regra.get("todos", []) or []
        if not grupos:
            continue
        if not all(_grupo_bate(g, texto, fonte_id) for g in grupos):
            continue
        if any(acha_termo(t, texto) for t in regra.get("exceto", []) or []):
            continue
        return regra["nome"]
    return None


# --------------------------------------------------------------- dedupe

class Indice:
    """Índice de títulos (normalizados) para achar duplicatas rapidamente."""

    def __init__(self):
        self.titulos: list[tuple[str, frozenset, str]] = []  # (titulo_norm, tokens, ref)
        self.por_token: dict[str, list[int]] = defaultdict(list)

    def adiciona(self, titulo_norm: str, ref: str):
        tk = tokens(titulo_norm)
        i = len(self.titulos)
        self.titulos.append((titulo_norm, tk, ref))
        for t in tk:
            self.por_token[t].append(i)

    def procura(self, titulo_norm: str) -> str | None:
        tk = tokens(titulo_norm)
        candidatos: dict[int, int] = defaultdict(int)
        for t in tk:
            for i in self.por_token.get(t, ()):
                candidatos[i] += 1
        minimo = 1 if len(tk) <= 3 else 2
        for i, n in sorted(candidatos.items(), key=lambda x: -x[1]):
            if n < minimo:
                break
            tn, ttk, ref = self.titulos[i]
            if parecidos(titulo_norm, tn, tk, ttk):
                return ref
        return None


def chave_item(item: dict) -> str:
    return item.get("chave_extra") or chave(item["link"])


def deduplica(itens: list[dict], indice: Indice | None = None,
              prioridade=lambda it: 0) -> tuple[list[dict], list[tuple[dict, str]]]:
    """Remove duplicatas por URL e por título parecido.

    `indice` traz títulos já vistos (execuções anteriores). Retorna
    (únicos, duplicados) onde duplicados = [(item, ref_do_original)].
    Entre duplicatas da mesma execução fica a de maior `prioridade`, e as
    fontes das outras são anotadas em item["fontes"].
    """
    indice = indice or Indice()
    ordenados = sorted(itens, key=prioridade, reverse=True)
    unicos: dict[str, dict] = {}
    urls: dict[str, str] = {}
    duplicados: list[tuple[dict, str]] = []
    for it in ordenados:
        k = chave_item(it)
        it.setdefault("fontes", [it.get("veiculo") or it.get("fonte_nome")])
        if k in urls:
            duplicados.append((it, urls[k]))
            _anota(unicos.get(urls[k]), it)
            continue
        tn = normaliza(it["titulo"])
        ref = indice.procura(tn)
        if ref is not None:
            duplicados.append((it, ref))
            _anota(unicos.get(ref), it)
            urls[k] = ref
            continue
        it["id"] = k
        unicos[k] = it
        urls[k] = k
        indice.adiciona(tn, k)
    return list(unicos.values()), duplicados


def _anota(original: dict | None, dup: dict):
    if original is None:
        return
    nome = dup.get("veiculo") or dup.get("fonte_nome")
    fontes = original.setdefault("fontes", [])
    if nome and nome not in fontes:
        fontes.append(nome)
