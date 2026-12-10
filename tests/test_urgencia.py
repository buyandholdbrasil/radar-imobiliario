from datetime import datetime, timezone

from conftest import item

from garimpo.fontes import avalia_serie
from garimpo.processa import regra_urgente


def test_decisao_do_copom_e_urgente(cfg):
    assert regra_urgente(item("Copom mantém Selic em 13,75% ao ano"), cfg) == "Decisão do Copom / Selic"
    assert regra_urgente(item("Copom corta a Selic para 13,25%"), cfg) == "Decisão do Copom / Selic"


def test_expectativa_do_copom_nao_e_urgente(cfg):
    assert regra_urgente(item("Copom deve manter Selic em 13,75%, dizem analistas"), cfg) is None
    assert regra_urgente(item("Focus: mercado vê Selic mais alta em 2027"), cfg) is None


def test_mudanca_regra_mcmv_e_financiamento(cfg):
    assert regra_urgente(item("Governo amplia faixa 3 do Minha Casa Minha Vida"), cfg) == \
        "Mudança em regra de financiamento / MCMV"
    assert regra_urgente(item("Caixa muda regras do financiamento imobiliário com SBPE"), cfg) == \
        "Mudança em regra de financiamento / MCMV"
    assert regra_urgente(item("Minha Casa Minha Vida entrega 500 casas no Piauí"), cfg) is None


def test_stj_condominio_locacao(cfg):
    assert regra_urgente(item("STJ decide que condomínio pode proibir locação por temporada"), cfg) == \
        "STJ: condomínio / locação"
    # notícia do próprio feed do STJ: basta falar de locação
    it = item("Locador pode cobrar multa proporcional, decide Terceira Turma", fonte_id="stj")
    assert regra_urgente(it, cfg) == "STJ: condomínio / locação"
    assert regra_urgente(item("STJ sedia encontro sobre crianças no ambiente digital", fonte_id="stj"), cfg) is None


def test_fipezap_e_incorporadora(cfg):
    assert regra_urgente(item("Índice FipeZap: preço do aluguel sobe 0,8% em novembro"), cfg) == "Divulgação do FipeZap"
    assert regra_urgente(item("MRV tem lucro de R$ 300 milhões no 3º trimestre"), cfg) == "Grande notícia de incorporadora"
    assert regra_urgente(item("Cyrela anuncia aquisição de terreno em SP"), cfg) == "Grande notícia de incorporadora"
    assert regra_urgente(item("Aluguel residencial sobe em São Paulo"), cfg) is None


def test_dado_novo_do_bcb_vira_item_urgente(cfg):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    serie = {"codigo": 189, "nome": "IGP-M", "unidade": "% no mês", "modo": "nova_data", "acumular_12m": True}
    pontos = [{"data": f"01/{m:02d}/2026", "valor": "0.50"} for m in range(1, 12)]
    pontos.append({"data": "01/12/2026", "valor": "1.00"})
    # primeira vez: só guarda, não alarma
    it, est = avalia_serie(serie, pontos, None, agora, 6, True)
    assert it is None and est["data"] == "01/12/2026"
    # mesmo dado: nada
    it, _ = avalia_serie(serie, pontos, est, agora, 6, True)
    assert it is None
    # novo mês
    it, _ = avalia_serie(serie, pontos, {"data": "01/11/2026", "valor": "0.50"}, agora, 6, True)
    assert it is not None and "dezembro/2026" in it["titulo"] and "12 meses: 6,70%" in it["titulo"]
    assert regra_urgente(it, cfg) == "Dado novo do Banco Central"


def test_selic_meta_so_alarma_quando_muda(cfg):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    serie = {"codigo": 432, "nome": "Selic meta", "unidade": "% ao ano", "modo": "mudanca_valor"}
    ant = {"data": "09/12/2026", "valor": "13.75"}
    it, _ = avalia_serie(serie, [{"data": "10/12/2026", "valor": "13.75"}], ant, agora, 6, True)
    assert it is None  # dia novo, mesmo valor
    it, _ = avalia_serie(serie, [{"data": "11/12/2026", "valor": "13.25"}], ant, agora, 6, True)
    assert it["titulo"].startswith("Selic meta cai de 13,75% para 13,25%")


def test_proposta_nao_e_mudanca_de_regra(cfg):
    assert regra_urgente(item("Abrainc propõe nova faixa de imóveis no Minha Casa, Minha Vida"), cfg) is None


def test_resumo_do_dia_nao_e_alerta_de_incorporadora(cfg):
    assert regra_urgente(item("Radar corporativo destaca novos proventos da Cury e aquisição bilionária da Weg"), cfg) is None
