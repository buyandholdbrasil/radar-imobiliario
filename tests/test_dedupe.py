from conftest import item

from garimpo.processa import Indice, deduplica
from garimpo.texto import normaliza, normaliza_url, parecidos


def test_url_normalizada_ignora_utm_www_e_barra():
    a = "https://www.valor.globo.com/noticia/abc/?utm_source=x&utm_medium=y#topo"
    b = "http://valor.globo.com/noticia/abc"
    assert normaliza_url(a) == normaliza_url(b)


def test_mesma_url_vira_um_so_item():
    a = item("Caixa muda regra do financiamento", link="https://g1.globo.com/a?utm_source=tw")
    b = item("Caixa muda regras de financiamento imobiliário", link="https://g1.globo.com/a")
    unicos, dups = deduplica([a, b])
    assert len(unicos) == 1 and len(dups) == 1


def test_titulos_parecidos_de_fontes_diferentes():
    a = item("Copom mantém Selic em 13,75% ao ano pela quarta vez seguida", fonte_nome="g1")
    b = item("Copom mantém a Selic em 13,75% ao ano pela 4ª vez seguida", fonte_nome="Valor")
    c = item("Caixa amplia teto do financiamento do Minha Casa Minha Vida", fonte_nome="Folha")
    unicos, dups = deduplica([a, b, c])
    assert len(unicos) == 2
    original = [u for u in unicos if "Copom" in u["titulo"]][0]
    assert set(original["fontes"]) == {"g1", "Valor"}


def test_titulo_do_google_com_sufixo_ja_limpo_bate():
    assert parecidos(normaliza("IGP-M sobe 1,24% em novembro e pressiona aluguéis"),
                     normaliza("IGP-M sobe 1,24% em novembro e pressiona aluguéis, diz FGV"))


def test_noticias_diferentes_nao_sao_duplicatas():
    assert not parecidos(normaliza("IGP-M sobe 1,24% em novembro"),
                         normaliza("IGP-M cai 0,50% em dezembro"))
    assert not parecidos(normaliza("MRV lucra R$ 200 milhões no trimestre"),
                         normaliza("Cyrela lança 3 empreendimentos em São Paulo"))


def test_duplicata_de_execucao_anterior():
    idx = Indice()
    idx.adiciona(normaliza("STJ decide que condomínio pode proibir aluguel por temporada"), "k_antigo")
    novo = item("STJ decide que condomínio pode proibir aluguel por temporada via Airbnb")
    unicos, dups = deduplica([novo], idx)
    assert unicos == [] and dups[0][1] == "k_antigo"


def test_fica_a_versao_de_maior_prioridade():
    a = item("Abrainc: vendas de imóveis sobem 12% no ano", fonte_nome="Fraca")
    a["pontos"] = 5
    b = item("Abrainc: vendas de imóveis sobem 12% no ano", fonte_nome="Forte",
             link="https://outra.com/x")
    b["pontos"] = 9
    unicos, _ = deduplica([a, b], prioridade=lambda it: it["pontos"])
    assert unicos[0]["fonte_nome"] == "Forte"


def test_mes_na_url():
    from garimpo.texto import mes_na_url
    assert mes_na_url("https://valor.globo.com/financas/ao-vivo/2023/06/16/x.ghtml") == (2023, 6)
    assert mes_na_url("https://www1.folha.uol.com.br/mercado/2026/12/x.shtml") == (2026, 12)
    assert mes_na_url("https://cbic.org.br/juros-seguem-em-1375/") is None

