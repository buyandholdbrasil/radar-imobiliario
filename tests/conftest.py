import os
import sys

import pytest
import yaml

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)


@pytest.fixture(scope="session")
def cfg():
    with open(os.path.join(RAIZ, "config.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def item(titulo, link=None, fonte_id="valor", fonte_nome="Valor Econômico", resumo="",
         foco=False, peso=0, publicado=None, veiculo=None):
    return {"titulo": titulo, "link": link or f"https://exemplo.com/{abs(hash(titulo))}",
            "resumo": resumo, "fonte_id": fonte_id, "fonte_nome": fonte_nome, "veiculo": veiculo,
            "foco": foco, "peso_fonte": peso, "publicado": publicado, "tipo": "rss"}
