"""Execução completa com fontes falsas (sem internet)."""
import json
import os
from datetime import datetime, timedelta, timezone

from conftest import item

from garimpo.nucleo import executa


def _coletor(itens):
    return lambda cfg: ([dict(i) for i in itens], {"falhas": {}, "por_fonte": {"x": len(itens)}, "total_fontes": 1})


def _sgs_vazio(cfg, est, agora):
    return [], est, {}


def test_primeira_execucao_so_pega_o_recente_e_depois_nao_repete(cfg, tmp_path):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    velho = item("Financiamento imobiliário bate recorde", publicado=(agora - timedelta(hours=10)).isoformat())
    novo = item("Aluguel residencial sobe 1,2% em novembro", publicado=(agora - timedelta(hours=1)).isoformat())
    estado, outbox = str(tmp_path / "estado.json"), str(tmp_path / "outbox")
    r = executa(cfg, estado, outbox, agora=agora, coletor=_coletor([velho, novo]), coletor_sgs=_sgs_vazio)
    assert r["primeira_vez"] and r["estatisticas"]["antigos"] == 1
    assert [i["titulo"] for i in r["lote"]] == [novo["titulo"]]
    assert r["commits"][0]["mensagem"] == "batch: 1 itens"
    assert os.path.exists(os.path.join(outbox, "LATEST.md"))
    # 5 minutos depois, mesmos itens: nada novo, nada de commit
    r2 = executa(cfg, estado, outbox, agora=agora + timedelta(minutes=5),
                 coletor=_coletor([velho, novo]), coletor_sgs=_sgs_vazio)
    assert r2["estatisticas"]["ja_vistos"] == 2 and r2["commits"] == []


def test_urgente_sai_na_hora_e_lote_espera_30_min(cfg, tmp_path):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    estado, outbox = str(tmp_path / "estado.json"), str(tmp_path / "outbox")
    executa(cfg, estado, outbox, agora=agora, coletor=_coletor([]), coletor_sgs=_sgs_vazio)  # semente
    t = agora + timedelta(minutes=10)
    its = [item("Copom mantém Selic em 13,75% ao ano", publicado=t.isoformat()),
           item("Aluguel residencial sobe 1,2% em novembro", publicado=t.isoformat())]
    r = executa(cfg, estado, outbox, agora=t, coletor=_coletor(its), coletor_sgs=_sgs_vazio)
    assert [c["mensagem"] for c in r["commits"]] == ["URGENTE: Copom mantém Selic em 13,75% ao ano"]
    urg = [f for f in os.listdir(outbox) if f.startswith("urgent-")]
    dados = json.load(open(os.path.join(outbox, urg[0]), encoding="utf-8"))
    assert dados["itens"][0]["regra_urgente"] == "Decisão do Copom / Selic"
    r = executa(cfg, estado, outbox, agora=agora + timedelta(minutes=30),
                coletor=_coletor([]), coletor_sgs=_sgs_vazio)
    assert r["commits"] == [{"mensagem": "batch: 1 itens", "arquivos": r["commits"][0]["arquivos"]}]


def test_outbox_velho_e_apagado(cfg, tmp_path):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    outbox = tmp_path / "outbox"
    outbox.mkdir()
    (outbox / "batch-20261101-120000.json").write_text("{}")
    (outbox / "batch-20261205-120000.json").write_text("{}")
    novo = item("Aluguel residencial sobe 1,2% em novembro", publicado=agora.isoformat())
    r = executa(cfg, str(tmp_path / "e.json"), str(outbox), agora=agora,
                coletor=_coletor([novo]), coletor_sgs=_sgs_vazio)
    assert r["outbox_apagados"] == ["batch-20261101-120000.json"]
    assert (outbox / "batch-20261205-120000.json").exists()


def test_um_alerta_por_regra_por_execucao(cfg, tmp_path):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    estado, outbox = str(tmp_path / "e.json"), str(tmp_path / "o")
    executa(cfg, estado, outbox, agora=agora, coletor=_coletor([]), coletor_sgs=_sgs_vazio)
    t = agora + timedelta(minutes=5)
    its = [item("Copom mantém Selic em 13,75% ao ano", publicado=t.isoformat()),
           item("Por que o Copom manteve a Selic pela segunda vez seguida", publicado=t.isoformat())]
    r = executa(cfg, estado, outbox, agora=t, coletor=_coletor(its), coletor_sgs=_sgs_vazio)
    assert len(r["urgentes"]) == 1 and r["pendentes_na_fila"] == 1


def test_link_com_data_antiga_na_url_e_ignorado(cfg, tmp_path):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    velho = item("Copom mantém a Selic em 13,75% ao ano", publicado=agora.isoformat(),
                 link="https://valor.globo.com/financas/ao-vivo/2023/06/16/x.ghtml")
    r = executa(cfg, str(tmp_path / "e.json"), str(tmp_path / "o"), agora=agora,
                coletor=_coletor([velho]), coletor_sgs=_sgs_vazio)
    assert r["estatisticas"]["antigos"] == 1 and r["urgentes"] == []


def test_depois_da_semente_nao_vaza_noticia_antiga_por_link_novo(cfg, tmp_path):
    agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    estado, outbox = str(tmp_path / "e.json"), str(tmp_path / "o")
    executa(cfg, estado, outbox, agora=agora, coletor=_coletor([]), coletor_sgs=_sgs_vazio)
    t = agora + timedelta(minutes=5)
    antiga = item("Aluguel residencial sobe 1,2% em novembro", publicado=(agora - timedelta(hours=8)).isoformat())
    r = executa(cfg, estado, outbox, agora=t, coletor=_coletor([antiga]), coletor_sgs=_sgs_vazio)
    assert r["estatisticas"]["antigos"] == 1
