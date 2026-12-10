from datetime import datetime, timedelta, timezone

from conftest import item

from garimpo.processa import motivo_descarte, pontua
from garimpo.texto import acha_termo, normaliza


def test_normaliza_tira_acento_e_maiuscula():
    assert normaliza("Condomínio: AÇÃO no STJ!") == "condominio acao no stj"


def test_termo_com_asterisco_e_fronteira_de_palavra():
    t = normaliza("Incorporadoras lançam menos; tendas na praia")
    assert acha_termo("incorporador*", t)
    assert not acha_termo("tenda", t)  # "tendas" não é "tenda"
    assert acha_termo("%", normaliza("alta de 1,24%"))


def test_titulo_vale_mais_que_resumo(cfg):
    no_titulo = item("Aluguel residencial sobe 1% em novembro")
    no_resumo = item("Inflação de novembro", resumo="O aluguel residencial subiu 1%")
    p1, m1, _ = pontua(no_titulo, cfg)
    p2, m2, _ = pontua(no_resumo, cfg)
    assert p1 > p2 > 0
    assert any("aluguel (título)" in m for m in m1)
    assert any("aluguel (resumo)" in m for m in m2)


def test_pontos_transparentes_somam_pesos_do_config(cfg):
    it = item("Financiamento imobiliário com recursos do SBPE cai 10%")
    pts, motivos, so_palavras = pontua(it, cfg)
    pesos = cfg["pontuacao"]["palavras"]
    esperado = pesos["financiamento imobiliario"] + pesos["financiamento*"] + pesos["imobiliari*"] + pesos["sbpe"]
    assert so_palavras == esperado
    assert pts == esperado


def test_bonus_de_fonte_varias_fontes_e_frescor(cfg):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    it = item("Aluguel sobe", peso=2, publicado=(agora - timedelta(minutes=30)).isoformat())
    base, _, _ = pontua(it, cfg)
    it["fontes"] = ["A", "B", "C"]
    com_tudo, motivos, _ = pontua(it, cfg, agora)
    assert com_tudo == base + 2 * cfg["pontuacao"]["bonus_por_fonte_extra"] + cfg["pontuacao"]["bonus_frescor"]
    assert any("em 3 fontes" in m for m in motivos)


def test_sem_tema_nao_pontua(cfg):
    _, _, so_palavras = pontua(item("Governo anuncia novo programa para a indústria automotiva"), cfg)
    assert so_palavras == 0


def test_descarte_fora_do_tema(cfg):
    assert motivo_descarte(item("Flamengo vence e lidera o Brasileirão"), cfg) == "brasileirao"
    assert motivo_descarte(item("Polícia investiga assassinato em bairro nobre"), cfg).startswith("assassin")
    assert motivo_descarte(item("Ex-BBB compra mansão"), cfg) == "bbb"


def test_descarte_tem_excecao_para_tema_imobiliario(cfg):
    # fala de futebol, mas é sobre imóvel: fica
    assert motivo_descarte(item("Jogador de futebol vende imóvel de R$ 40 milhões"), cfg) is None
    assert motivo_descarte(item("Caixa muda regra do financiamento"), cfg) is None


def test_veiculo_bloqueado(cfg):
    it = item("Centro anuncia o aluguel de 3 imóveis", veiculo="Vietnam.vn")
    assert motivo_descarte(it, cfg) == "veículo bloqueado: Vietnam.vn"


def test_estadio_arena_mrv_nao_e_noticia_de_incorporadora(cfg):
    assert motivo_descarte(item("Como a torcida do Atlético-MG leva problemas da Arena MRV à direção?"), cfg) is not None
