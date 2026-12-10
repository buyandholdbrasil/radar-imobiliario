"""Funções de texto: normalização, casamento de termos e similaridade."""
from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TAG = re.compile(r"<[^>]+>")
_NAO_PALAVRA = re.compile(r"[^\w%]+")

STOPWORDS = set(
    """a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela
    pelos pelas para pra com sem sob sobre entre ate e ou que se ao aos à às é
    ser sao foi vai vao tem como mais menos ja nao sim seu sua seus suas
    este esta isso isto esse essa diz apos ante contra the of and to in""".split()
)

_PARAMS_LIXO_PREFIXO = ("utm_",)
_PARAMS_LIXO = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "cmpid", "origin", "from", "amp"}


def limpa_html(s: str | None) -> str:
    s = html.unescape(_TAG.sub(" ", s or ""))
    return " ".join(s.split())


def normaliza(s: str | None) -> str:
    """minúsculas, sem acento, só letras/números/% separados por espaço."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = _NAO_PALAVRA.sub(" ", s.lower().replace("_", " "))
    return " ".join(s.split())


@lru_cache(maxsize=4096)
def _regex_termo(termo: str) -> re.Pattern | None:
    prefixo = termo.endswith("*")
    base = normaliza(termo.rstrip("*"))
    if not base:
        return None
    if not re.search(r"\w", base):  # termo só de símbolos, ex.: "%"
        return re.compile(re.escape(base))
    padrao = r"(?<!\w)" + re.escape(base) + (r"\w*" if prefixo else r"(?!\w)")
    return re.compile(padrao)


def acha_termo(termo: str, texto_normalizado: str) -> bool:
    rx = _regex_termo(termo)
    return bool(rx and rx.search(texto_normalizado))


def normaliza_url(url: str | None) -> str:
    if not url:
        return ""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=False)
             if not k.lower().startswith(_PARAMS_LIXO_PREFIXO) and k.lower() not in _PARAMS_LIXO]
    path = p.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, urlencode(query), ""))


_DATA_URL = re.compile(r"/(20\d{2})/(0[1-9]|1[0-2])(?:/|-|$)")


def mes_na_url(url: str | None) -> tuple[int, int] | None:
    """Ano e mês escritos no caminho da URL (ex.: /2023/06/), se houver."""
    m = _DATA_URL.search(urlsplit(url or "").path)
    return (int(m.group(1)), int(m.group(2))) if m else None


def chave(url: str) -> str:
    return hashlib.sha1(normaliza_url(url).encode("utf-8")).hexdigest()[:16]


def tokens(titulo_normalizado: str) -> frozenset[str]:
    return frozenset(t for t in titulo_normalizado.split() if len(t) > 1 and t not in STOPWORDS)


def parecidos(a: str, b: str, ta: frozenset | None = None, tb: frozenset | None = None) -> bool:
    """Dois títulos (já normalizados) falam da mesma notícia?

    Regras, em ordem:
    1. iguais -> sim;
    2. Jaccard das palavras >= 0,6 -> sim;
    3. um contém quase todas as palavras do outro (>= 85%, mínimo 5 palavras) -> sim;
    4. Jaccard >= 0,3 e semelhança de caracteres (difflib) >= 0,82 -> sim.
    """
    if not a or not b:
        return False
    if a == b:
        return True
    ta = ta if ta is not None else tokens(a)
    tb = tb if tb is not None else tokens(b)
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    if inter == 0:
        return False
    jac = inter / len(ta | tb)
    if jac >= 0.6:
        return True
    menor = min(len(ta), len(tb))
    if menor >= 5 and inter / menor >= 0.85:
        return True
    if jac >= 0.3 and SequenceMatcher(None, a, b).ratio() >= 0.82:
        return True
    return False
