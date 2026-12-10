"""Uma execução completa do garimpo: coleta -> filtra -> deduplica -> fila -> outbox."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import estado as est_mod
from . import fontes, saida
from .processa import Indice, chave_item, deduplica, motivo_descarte, pontua, regra_urgente
from .texto import mes_na_url, normaliza


def _iso(s):
    try:
        return datetime.fromisoformat(s) if s else None
    except ValueError:
        return None


def processa_itens(brutos: list[dict], estado: dict, cfg: dict, agora: datetime,
                   primeira_vez: bool) -> tuple[list[dict], list[dict], dict]:
    """Filtra, pontua, deduplica e marca urgência.

    Atualiza `estado` (vistos, títulos, fontes extras de pendentes).
    Retorna (urgentes, novos_para_fila, estatisticas).
    """
    g = cfg.get("geral", {})
    agora_iso = agora.isoformat()
    st = {"coletados": len(brutos), "ja_vistos": 0, "antigos": 0, "descartados": 0,
          "deduplicados": 0, "mantidos": 0, "urgentes": 0, "motivos_descarte": {}}
    horas = g.get("janela_semente_h", 3) if primeira_vez else g.get("idade_maxima_item_h", 24)
    limite = agora - timedelta(hours=float(horas))
    # Depois da 1ª execução, nunca aceitar nada anterior à janela da semente
    # (senão notícias de 3-24h atrás que chegam por links novos vazariam).
    criado = _iso(estado.get("criado_em"))
    if criado:
        limite = max(limite, criado - timedelta(hours=float(g.get("janela_semente_h", 3))))
    vistos = estado["vistos"]

    candidatos = []
    chaves_rodada = set()
    for it in brutos:
        k = chave_item(it)
        if k in vistos or k in chaves_rodada:
            st["ja_vistos"] += 1
            continue
        chaves_rodada.add(k)
        vistos[k] = agora_iso
        pub = _iso(it.get("publicado"))
        if pub is None:
            if primeira_vez:
                st["antigos"] += 1
                continue
            it["publicado"] = agora_iso  # sem data: considera "agora"
        elif pub < limite:
            st["antigos"] += 1
            continue
        # Alguns feeds reaproveitam páginas antigas com data nova (ex.: link
        # com /2023/06/ publicado "hoje"). Se a URL diz que é de mais de um mês
        # atrás, trata como antigo.
        mu = mes_na_url(it.get("link"))
        if mu and (agora.year * 12 + agora.month) - (mu[0] * 12 + mu[1]) > 1:
            st["antigos"] += 1
            continue
        if pub and pub > agora + timedelta(hours=1):
            it["publicado"] = agora_iso  # data no futuro: corrige
        termo = motivo_descarte(it, cfg)
        if termo:
            st["descartados"] += 1
            rotulo = termo if termo.startswith("veículo") else f"fora do tema ({termo})"
            st["motivos_descarte"][rotulo] = st["motivos_descarte"].get(rotulo, 0) + 1
            continue
        it["fontes"] = [it.get("veiculo") or it.get("fonte_nome")]
        pts, motivos, so_palavras = pontua(it, cfg, agora)
        if not it.get("foco") and so_palavras <= 0:
            st["descartados"] += 1
            st["motivos_descarte"]["sem palavra-chave do setor"] = st["motivos_descarte"].get("sem palavra-chave do setor", 0) + 1
            continue
        if so_palavras < 0 and pts <= 0:
            st["descartados"] += 1
            st["motivos_descarte"]["pontuação negativa"] = st["motivos_descarte"].get("pontuação negativa", 0) + 1
            continue
        it["pontos"], it["motivos"] = pts, motivos
        candidatos.append(it)

    # índice com o que já foi visto nas execuções anteriores
    indice = Indice()
    for t in estado["titulos"]:
        indice.adiciona(t["t"], t["k"])
    pendentes_por_id = {p["id"]: p for p in estado["pendentes"]}

    unicos, dups = deduplica(candidatos, indice,
                             prioridade=lambda it: (it.get("pontos", 0), it.get("peso_fonte", 0)))
    st["deduplicados"] = len(dups)
    for dup, ref in dups:
        p = pendentes_por_id.get(ref)
        if p is not None:  # mesma notícia já na fila: só soma a fonte nova
            nome = dup.get("veiculo") or dup.get("fonte_nome")
            if nome and nome not in p.setdefault("fontes", []):
                p["fontes"].append(nome)
                p["pontos"], p["motivos"], _ = pontua(p, cfg, agora)

    urgentes, fila = [], []
    pausas = estado.setdefault("urgencias", {})
    for it in unicos:
        estado["titulos"].append({"k": it["id"], "t": normaliza(it["titulo"]), "ts": agora_iso})
        it["pontos"], it["motivos"], _ = pontua(it, cfg, agora)  # recalcula com as fontes extras
        it["entrou_em"] = agora_iso
        regra = regra_urgente(it, cfg)
        if regra:
            it["urgente"] = regra
            it["motivos"].insert(0, f"URGENTE: {regra}")
            pausa_h = _pausa(cfg, regra)
            ultimo = _iso(pausas.get(regra))
            if pausa_h and ultimo and agora - ultimo < timedelta(hours=pausa_h):
                it["motivos"].insert(1, f"(urgência em pausa: já saiu '{regra}' há menos de {pausa_h:g}h)")
                fila.append(it)
                continue
            urgentes.append(it)
        else:
            fila.append(it)
    urgentes.sort(key=lambda i: -i["pontos"])
    # no máximo 1 alerta por regra em cada execução (o resto vai para o lote)
    por_regra, sobra = {}, []
    for it in urgentes:
        if it["urgente"] in por_regra:
            it["motivos"].insert(1, f"(já saiu outro alerta '{it['urgente']}' nesta execução)")
            sobra.append(it)
        else:
            por_regra[it["urgente"]] = it
    urgentes = list(por_regra.values())
    maximo = int(g.get("max_urgentes_por_execucao", 3))
    sobra.extend(urgentes[maximo:])
    urgentes = urgentes[:maximo]
    fila.extend(sobra)
    for it in urgentes:
        pausas[it["urgente"]] = agora_iso
    st["mantidos"] = len(unicos)
    st["urgentes"] = len(urgentes)
    return urgentes, fila, st


def _pausa(cfg: dict, nome_regra: str) -> float:
    for r in cfg.get("urgencia", []) or []:
        if r.get("nome") == nome_regra:
            return float(r.get("pausa_h", 0) or 0)
    return 0.0


def lote_vencido(estado: dict, cfg: dict, agora: datetime) -> bool:
    ultimo = _iso(estado.get("ultimo_lote"))
    if ultimo is None:
        return True
    intervalo = float(cfg.get("geral", {}).get("intervalo_lote_min", 30))
    # 2 min de folga: o cron do GitHub atrasa um pouco
    return agora - ultimo >= timedelta(minutes=max(1.0, intervalo - 2))


def escolhe_lote(estado: dict, cfg: dict) -> list[dict]:
    g = cfg.get("geral", {})
    minimo = float(g.get("pontos_minimos_lote", 6))
    n = int(g.get("tamanho_lote", 10))
    elegiveis = [p for p in estado["pendentes"] if p.get("pontos", 0) >= minimo]
    elegiveis.sort(key=lambda p: (p.get("pontos", 0), p.get("publicado") or ""), reverse=True)
    escolhidos = elegiveis[:n]
    ids = {p["id"] for p in escolhidos}
    estado["pendentes"] = [p for p in estado["pendentes"] if p["id"] not in ids]
    return escolhidos


def executa(cfg: dict, caminho_estado: str, outbox: str, agora: datetime | None = None,
            forcar_lote: bool = False, coletor=None, coletor_sgs=None,
            ignorar_semente: bool = False) -> dict:
    agora = agora or datetime.now(timezone.utc)
    g = cfg.get("geral", {})
    estado, primeira_vez = est_mod.carrega(caminho_estado, agora)
    if ignorar_semente and primeira_vez:
        primeira_vez = False
        # finge que o estado já existia há tempo suficiente para valer a janela normal
        recuo = float(g.get("idade_maxima_item_h", 24)) - float(g.get("janela_semente_h", 3))
        estado["criado_em"] = (agora - timedelta(hours=max(0.0, recuo))).isoformat()

    estado["rodada"] = int(estado.get("rodada", 0)) + 1
    brutos, info = (coletor or fontes.coleta_feeds)({**cfg, "_rodada": estado["rodada"]})
    sgs_itens, novo_sgs, falhas_sgs = (coletor_sgs or fontes.coleta_sgs)(cfg, estado.get("sgs", {}), agora)
    estado["sgs"] = novo_sgs
    falhas = {**info.get("falhas", {}), **falhas_sgs}
    for fid in list(info.get("por_fonte", {})) + [f"bcb_sgs_{s['codigo']}" for s in (cfg.get("bcb_sgs") or {}).get("series", [])]:
        s = estado["saude"].setdefault(fid, {"falhas_seguidas": 0})
        if fid in falhas:
            s["falhas_seguidas"] = s.get("falhas_seguidas", 0) + 1
            s["ultimo_erro"] = falhas[fid]
        else:
            s["falhas_seguidas"] = 0
            s["ultimo_ok"] = agora.isoformat()

    urgentes, fila, st = processa_itens(brutos + sgs_itens, estado, cfg, agora, primeira_vez)
    estado["pendentes"].extend(fila)
    poda_info = est_mod.poda(estado, agora, float(g.get("memoria_vistos_dias", 7)),
                             float(g.get("validade_pendente_h", 12)))

    commits = []
    if urgentes:
        arq = saida.escreve_urgente(urgentes, outbox, agora)
        titulo = urgentes[0]["titulo"]
        if len(urgentes) > 1:
            titulo += f" (+{len(urgentes) - 1})"
        commits.append({"mensagem": f"URGENTE: {titulo}"[:200], "arquivos": [arq]})

    lote = []
    if forcar_lote or lote_vencido(estado, cfg, agora):
        estado["ultimo_lote"] = agora.isoformat()
        lote = escolhe_lote(estado, cfg)
        if lote:
            arqs = saida.escreve_lote(lote, outbox, agora)
            commits.append({"mensagem": f"batch: {len(lote)} itens", "arquivos": arqs})

    apagados = saida.poda_outbox(outbox, agora, float(g.get("manter_outbox_dias", 14))) if commits else []
    est_mod.salva(estado, caminho_estado)

    return {
        "agora": agora.isoformat(),
        "primeira_vez": primeira_vez,
        "fontes_total": info.get("total_fontes"),
        "falhas": falhas,
        "itens_por_fonte": info.get("por_fonte", {}),
        "estatisticas": st,
        "pendentes_na_fila": len(estado["pendentes"]),
        "pendentes_vencidos": poda_info["pendentes_vencidos"],
        "urgentes": [{"titulo": u["titulo"], "regra": u["urgente"], "link": u["link"]} for u in urgentes],
        "lote": [{"titulo": i["titulo"], "pontos": i["pontos"], "fonte": i.get("veiculo") or i.get("fonte_nome"),
                  "motivos": i["motivos"]} for i in lote],
        "outbox_apagados": apagados,
        "commits": commits,
    }
