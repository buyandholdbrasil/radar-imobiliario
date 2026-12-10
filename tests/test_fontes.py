from datetime import timezone

from garimpo.fontes import _data_pt, lista_fontes, parse_feed


def test_rodizio_das_buscas_do_google(cfg):
    from garimpo.fontes import lista_fontes
    vistas = set()
    for rodada in range(3):
        gn = [f for f in lista_fontes({**cfg, "_rodada": rodada}) if f["tipo"] == "google_news"]
        assert len(gn) == cfg["google_news"]["buscas_por_execucao"]
        vistas |= {f["id"] for f in gn}
    assert len(vistas) == len(cfg["google_news"]["buscas"])  # 3 rodadas cobrem todas



def test_data_em_portugues_do_stj():
    d = _data_pt("Qua, dez 9 2026 16:50:00")
    assert d.tzinfo == timezone.utc and (d.year, d.month, d.day, d.hour) == (2026, 12, 9, 19)


def test_parse_google_news_tira_nome_do_veiculo_do_titulo():
    xml = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
    <item><title>Copom mant\xc3\xa9m Selic em 13,75% - Valor Econ\xc3\xb4mico</title>
    <link>https://news.google.com/rss/articles/abc</link>
    <pubDate>Wed, 09 Dec 2026 22:01:13 GMT</pubDate>
    <source url="https://valor.globo.com">Valor Econ\xc3\xb4mico</source></item></channel></rss>"""
    fonte = {"id": "gn_x", "nome": "Google Not\u00edcias: x", "tipo": "google_news", "foco": False, "peso": 1}
    it = parse_feed(xml, fonte)[0]
    assert it["titulo"] == "Copom mant\u00e9m Selic em 13,75%"
    assert it["veiculo"] == "Valor Econ\u00f4mico"
    assert it["publicado"].startswith("2026-12-09T22:01:13")
