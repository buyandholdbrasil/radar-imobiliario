"""Coleta: feeds RSS/Atom, Google Notícias e séries do Banco Central (SGS)."""
from __future__ import annotations

import calendar
import concurrent.futures as cf
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import feedparser
import requests

from .texto import limpa_html, normaliza

BRT = ZoneInfo("America/Sao_Paulo")

_MESES = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
          "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
# Ex. do STJ: "Qua, dez 9 2026 16:50:00" (sem fuso; é horário de Brasília)
_DATA_PT = re.compile(r"(?:\w+,\s*)?(\w{3})\w*\s+(\d{1,2})\s+(\d{4})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?")


def _data_pt(texto: str | None) -> datetime | None:
    if not texto:
        return None
    m = _DATA_PT.search(texto.lower())
    if not m or m.group(1)[:3] not in _MESES:
        return None
    mes = _MESES[m.group(1)[:3]]
    try:
        d = datetime(int(m.group(3)), mes, int(m.group(2)), int(m.group(4)), int(m.group(5)),
                     int(m.group(6) or 0), tzinfo=BRT)
    except ValueError:
        return None
    return d.astimezone(timezone.utc)


def data_da_entrada(e) -> datetime | None:
    for campo in ("published_parsed", "updated_parsed"):
        t = e.get(campo)
        if t:
            try:
                return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc)
            except (OverflowError, ValueError):
                pass
    return _data_pt(e.get("published") or e.get("updated"))


def url_google_news(busca: str, periodo: str = "1d") -> str:
    q = quote_plus(f"{busca} when:{periodo}")
    return f"https://news.google.com/rss/search?q={q}&hl=pt-BR&gl=BR&ceid=BR:pt-419"


def _limpa_titulo_google(titulo: str, veiculo: str | None) -> str:
    if veiculo and titulo.endswith(" - " + veiculo):
        return titulo[: -len(veiculo) - 3].strip()
    return re.sub(r"\s+-\s+[^-]{2,60}$", "", titulo).strip()


def baixa(url: str, cfg_geral: dict, sessao: requests.Session | None = None) -> bytes:
    s = sessao or requests
    r = s.get(url, timeout=cfg_geral.get("timeout_s", 20),
              headers={"User-Agent": cfg_geral.get("user_agent", "garimpo-imobiliario/1.0"),
                       "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    r.raise_for_status()
    return r.content


def parse_feed(conteudo: bytes, fonte: dict) -> list[dict]:
    d = feedparser.parse(conteudo)
    if not d.entries and d.bozo:
        raise ValueError(f"feed inválido: {d.get('bozo_exception')!r}")
    itens = []
    for e in d.entries:
        titulo = limpa_html(e.get("title"))
        link = (e.get("link") or e.get("id") or "").strip()
        if not titulo or not link:
            continue
        veiculo = None
        if fonte.get("tipo") == "google_news":
            src = e.get("source") or {}
            veiculo = (src.get("title") if isinstance(src, dict) else None) or None
            titulo = _limpa_titulo_google(titulo, veiculo)
        resumo = limpa_html(e.get("summary") or e.get("description"))
        if fonte.get("tipo") == "google_news":
            resumo = ""  # o resumo do Google só repete o título
        dt = data_da_entrada(e)
        itens.append({
            "titulo": titulo,
            "link": link,
            "resumo": resumo[:400],
            "publicado": dt.isoformat() if dt else None,
            "fonte_id": fonte["id"],
            "fonte_nome": fonte["nome"],
            "veiculo": veiculo,
            "tipo": fonte.get("tipo", "rss"),
            "foco": bool(fonte.get("foco", False)),
            "peso_fonte": float(fonte.get("peso", 0)),
        })
    return itens


def lista_fontes(cfg: dict) -> list[dict]:
    fontes = []
    for f in cfg.get("feeds", []) or []:
        if f.get("ativo", True) is False:
            continue
        fontes.append({**f, "tipo": "rss"})
    gn = cfg.get("google_news") or {}
    buscas = list(gn.get("buscas", []) or [])
    # Rodízio: só parte das buscas em cada execução, para não levar
    # "429 Too Many Requests" do Google. Com 7 de 20, cada busca roda a cada
    # 3 execuções (~15 min); como a busca cobre as últimas 24h, nada se perde.
    por_vez = int(gn.get("buscas_por_execucao", 0) or 0)
    if 0 < por_vez < len(buscas):
        inicio = (int(cfg.get("_rodada", 0)) * por_vez) % len(buscas)
        buscas = [buscas[(inicio + i) % len(buscas)] for i in range(por_vez)]
    for busca in buscas:
        fid = "gn_" + normaliza(busca).replace(" ", "_")
        fontes.append({"id": fid, "nome": f"Google Notícias: {busca}", "tipo": "google_news",
                       "url": url_google_news(busca, gn.get("periodo", "1d")),
                       "foco": gn.get("foco", False), "peso": gn.get("peso", 1)})
    return fontes


def coleta_feeds(cfg: dict, max_workers: int = 12) -> tuple[list[dict], dict]:
    """Baixa todas as fontes em paralelo. Retorna (itens, falhas{id: erro})."""
    fontes = lista_fontes(cfg)
    geral = cfg.get("geral", {})
    itens, falhas, contagem = [], {}, {}
    sessao = requests.Session()

    def um(f):
        try:
            return f, parse_feed(baixa(f["url"], geral, sessao), f), None
        except Exception as ex:  # noqa: BLE001 - uma fonte ruim não derruba o resto
            return f, [], f"{type(ex).__name__}: {str(ex)[:160]}"

    with cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
        for f, its, erro in ex.map(um, fontes):
            contagem[f["id"]] = len(its)
            if erro:
                falhas[f["id"]] = erro
            elif not its:
                falhas[f["id"]] = "0 itens"
            itens.extend(its)
    return itens, {"falhas": falhas, "por_fonte": contagem, "total_fontes": len(fontes)}


# ----------------------------------------------------------------- BCB SGS

def _sgs_url(codigo: int, n: int) -> str:
    return f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados/ultimos/{n}?formato=json"


def _num(v: str) -> float:
    return float(str(v).replace(",", "."))


def _fmt(v: float, casas: int = 2) -> str:
    return f"{v:.{casas}f}".replace(".", ",")


_MESES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
               "agosto", "setembro", "outubro", "novembro", "dezembro"]


def avalia_serie(serie: dict, pontos: list[dict], anterior: dict | None, agora: datetime,
                 peso: float, urgente: bool) -> tuple[dict | None, dict]:
    """Compara o último ponto da série com o que estava guardado.

    Retorna (item_ou_None, novo_estado_da_serie). Sem estado anterior, só guarda
    (não gera item), para a primeira execução não disparar alarme falso.
    """
    if not pontos:
        return None, anterior or {}
    ultimo = pontos[-1]
    novo = {"data": ultimo["data"], "valor": ultimo["valor"]}
    if not anterior:
        return None, novo
    modo = serie.get("modo", "nova_data")
    codigo = serie["codigo"]
    nome = serie["nome"]
    unidade = serie.get("unidade", "")
    v = _num(ultimo["valor"])
    if modo == "mudanca_valor":
        if _num(anterior.get("valor", ultimo["valor"])) == v:
            return None, {**anterior, "data": ultimo["data"]}
        va = _num(anterior["valor"])
        verbo = "sobe" if v > va else "cai"
        titulo = f"{nome} {verbo} de {_fmt(va)}% para {_fmt(v)}% ({unidade})"
        motivo = f"mudança na série {codigo} do BCB"
    else:
        if anterior.get("data") == ultimo["data"]:
            return None, anterior
        dd, mm, aaaa = ultimo["data"].split("/")
        mes = f"{_MESES_NOME[int(mm) - 1]}/{aaaa}"
        titulo = f"{nome} de {mes}: {_fmt(v)}% ({unidade})"
        if serie.get("acumular_12m") and len(pontos) >= 12:
            acum = 1.0
            for p in pontos[-12:]:
                acum *= 1 + _num(p["valor"]) / 100
            titulo += f"; 12 meses: {_fmt((acum - 1) * 100)}%"
        motivo = f"novo dado na série {codigo} do BCB ({ultimo['data']})"
    item = {
        "titulo": titulo,
        "link": _sgs_url(codigo, 13),
        "resumo": "Dado oficial (API SGS do Banco Central). Confira o valor na fonte antes de publicar.",
        "publicado": agora.astimezone(timezone.utc).isoformat(),
        "fonte_id": f"bcb_sgs_{codigo}",
        "fonte_nome": "Banco Central (SGS)",
        "veiculo": None,
        "tipo": "bcb_sgs",
        "foco": True,
        "peso_fonte": float(peso),
        "dado_oficial": True,
        "urgente_forcado": bool(urgente),
        "motivo_extra": motivo,
        # chave única por dado: evita repetir o mesmo dado
        "chave_extra": f"sgs:{codigo}:{ultimo['data']}:{ultimo['valor']}",
    }
    return item, novo


def coleta_sgs(cfg: dict, estado_sgs: dict, agora: datetime) -> tuple[list[dict], dict, dict]:
    sgs = cfg.get("bcb_sgs") or {}
    geral = cfg.get("geral", {})
    itens, falhas, novo_estado = [], {}, dict(estado_sgs or {})
    for serie in sgs.get("series", []) or []:
        cod = str(serie["codigo"])
        try:
            r = requests.get(_sgs_url(serie["codigo"], 13), timeout=geral.get("timeout_s", 20),
                             headers={"User-Agent": geral.get("user_agent", "garimpo")})
            r.raise_for_status()
            pontos = r.json()
            if not isinstance(pontos, list):
                raise ValueError("resposta não é lista")
        except Exception as ex:  # noqa: BLE001
            falhas[f"bcb_sgs_{cod}"] = f"{type(ex).__name__}: {str(ex)[:160]}"
            continue
        item, est = avalia_serie(serie, pontos, estado_sgs.get(cod), agora,
                                 sgs.get("peso", 6), sgs.get("urgente", True))
        novo_estado[cod] = est
        if item:
            itens.append(item)
    return itens, novo_estado, falhas
