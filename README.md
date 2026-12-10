# Garimpo imobiliário

Robô gratuito, **sem IA**, que garimpa notícias do mercado imobiliário brasileiro
a cada 5 minutos e entrega uma lista curta do que vale a pena virar post.

A ideia é separar **busca** de **escrita**:

- este script faz a parte repetitiva: lê feeds, Google Notícias e dados do Banco Central,
  junta repetidas, joga fora o que não é do tema e dá nota para cada notícia;
- um assistente de IA que acompanha este repositório só é acordado quando aparece
  algo no `outbox/`. Aí ele escolhe as notícias e escreve rascunhos, que **uma pessoa
  aprova** antes de qualquer publicação.

O código **não publica nada em lugar nenhum** e não usa senha, chave ou token de terceiros.

---

## Como funciona

```
a cada 5 min (GitHub Actions)
   │
   ├─ coleta: 25 feeds RSS + buscas no Google Notícias (7 das 20 por vez, em rodízio)
   │          + 4 séries do BCB (Selic meta, IPCA, IGP-M, INCC-M)
   ├─ ignora o que já foi visto (memória de 7 dias) e o que tem mais de 24h
   ├─ descarta o que é fora do tema (esporte, celebridade, crime...) ou não tem palavra do setor
   ├─ junta duplicadas (mesmo link, ou título muito parecido em fontes diferentes)
   ├─ dá pontos por palavra-chave (pesos no config.yaml) e marca URGENTE quando for o caso
   │
   ├─ URGENTE?  ──► grava outbox/urgent-AAAAMMDD-HHMMSS.json na hora
   │                 commit: "URGENTE: <título>"
   │
   └─ passou 30 min desde o último lote? ──► pega as 10 melhores da fila
                     grava outbox/batch-AAAAMMDD-HHMMSS.json e outbox/LATEST.md
                     commit: "batch: N itens"
```

**Só há commit quando há algo para enviar.** Se não apareceu nada relevante, nada muda
no repositório, e o assistente de IA não é acionado.

### O que é URGENTE

Regras no fim do `config.yaml` (seção `urgencia`):

| Regra | Exemplo que dispara | Não dispara |
|---|---|---|
| Decisão do Copom / Selic | "Copom mantém Selic em 13,75%" | "Copom **deve** manter...", "Focus: mercado vê..." |
| Dado novo do Banco Central | IGP-M de novembro saiu na API do BCB; Selic meta mudou | dia novo com a mesma Selic |
| Mudança em regra de financiamento / MCMV | "Governo amplia faixa 3 do MCMV" | "Abrainc **propõe** nova faixa" |
| STJ: condomínio / locação | "STJ decide que condomínio pode proibir Airbnb" | notícia do STJ sobre outro tema |
| Divulgação do FipeZap | "FipeZap: aluguel sobe 0,8% em novembro" | |
| Grande notícia de incorporadora | "MRV tem lucro de R$ 300 milhões" | |

Travas contra excesso de alerta: no máximo 1 alerta por regra em cada execução, no máximo 3
por execução, e as regras de Copom e FipeZap esperam 12h antes de alertar de novo
(`pausa_h`). O que não sai como urgente vai para o lote normal.

### O que sai no `outbox/`

- `LATEST.md`: o último lote em lista legível (título, fonte, link, pontos e o porquê de cada ponto).
- `batch-*.json`: o lote completo, com motivos, fontes onde a notícia também apareceu e resumo.
- `urgent-*.json`: alertas urgentes.
- Arquivos com mais de 14 dias são apagados sozinhos.

Os horários nos nomes dos arquivos são de Brasília.

### Onde fica a memória do robô

O "estado" (o que já foi visto, a fila pendente, os últimos valores do BCB) fica no
**cache do GitHub Actions**, não no repositório. Por isso não há commit a cada 5 minutos.

Se o cache sumir (por exemplo, na primeira execução), o robô recomeça sozinho: nessa
rodada ele só considera notícias das **últimas 3 horas** e só guarda os valores do BCB,
sem alarmar. Assim o outbox não é inundado com notícia velha.

---

## O que conferir no GitHub (uma vez só)

1. **Settings → Actions → General**
   - *Actions permissions*: "Allow all actions and reusable workflows".
   - *Workflow permissions*: marque **"Read and write permissions"** e clique em **Save**.
     Sem isso o robô não consegue gravar o outbox.
2. **Aba Actions**: se aparecer um botão "I understand my workflows, go ahead and enable them",
   clique nele.
3. Ainda na aba **Actions**, abra **garimpo** → **Run workflow** para rodar a primeira vez sem
   esperar o relógio. Marque "Gerar o lote agora" se quiser ver um lote na hora.
4. O repositório precisa ser **público** para o Actions sair de graça.

Observações honestas sobre o GitHub:

- O agendamento de 5 minutos é "melhor esforço": em horários de pico o GitHub atrasa ou pula
  execuções. É normal ver intervalos de 10 a 20 minutos às vezes.
- Em repositório público, o GitHub desliga agendamentos depois de 60 dias sem nenhuma
  atividade no repositório. Os commits do próprio robô contam como atividade; se mesmo assim
  for desligado, é só reativar na aba Actions.

---

## Como mudar fontes e palavras

Tudo fica em **`config.yaml`** (dá para editar pelo próprio site do GitHub, no ícone de lápis).

- **Tirar um feed**: apague a linha dele em `feeds:` ou acrescente `ativo: false` na linha.
- **Pôr um feed**: copie uma linha e troque `id` (sem espaço), `nome` e `url`.
  - `foco: true` = fonte do setor imobiliário (entra mesmo sem palavra-chave).
  - `foco: false` = fonte geral (só entra se bater alguma palavra do setor).
  - `peso` = pontos extras pela fonte.
- **Buscas no Google Notícias**: uma linha por busca em `google_news.buscas`. Para não levar
  bloqueio temporário do Google (erro 429), cada execução faz só `buscas_por_execucao` delas, em
  rodízio; com 7 de 20, cada busca roda a cada ~15 minutos, e como ela cobre as últimas 24h nada se perde.
- **Séries do BCB**: em `bcb_sgs.series`, com o código da série do SGS.
- **Palavras e pesos**: em `pontuacao.palavras`. O termo é comparado sem acento e sem maiúscula;
  `termo*` pega qualquer palavra que comece assim. Peso negativo tira pontos.
- **Descartes**: `descarte.palavras` (fora do tema), `descarte.salvo_se` (exceções) e
  `descarte.veiculos` (veículos do Google Notícias que nunca interessam).
- **Urgência**: em `urgencia`, cada regra precisa de um termo de **cada** grupo em `todos` e de
  nenhum termo de `exceto`.
- **Ritmo**: em `geral` (intervalo do lote, tamanho, nota mínima, janelas de tempo).

Depois de mudar o config, rode os testes (abaixo). Se algum teste quebrar, é sinal de que a
mudança alterou um comportamento combinado.

---

## Rodar no computador

Precisa de Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate          # no Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# uma rodada de verdade, gerando lote na hora, sem mexer no outbox do repositório:
python -m garimpo --estado tmp/estado.json --outbox tmp/outbox --resultado tmp/resultado.json --forcar-lote --sem-semente

# testes
python -m pytest -q
```

Opções:

- `--forcar-lote`: gera o lote agora, sem esperar 30 minutos.
- `--sem-semente`: mesmo sem estado salvo, usa a janela normal de 24h em vez de 3h.

O resumo da rodada aparece no terminal (e, no GitHub, na página de cada execução do Actions).

---

## Arquivos

| Arquivo | Para quê |
|---|---|
| `.github/workflows/garimpo.yml` | agenda e roda o robô no GitHub Actions |
| `config.yaml` | fontes, palavras, pesos e regras |
| `garimpo/fontes.py` | baixa feeds, Google Notícias e séries do BCB |
| `garimpo/processa.py` | descarte, pontuação, urgência e duplicadas |
| `garimpo/nucleo.py` | uma execução completa |
| `garimpo/saida.py` | escreve o outbox e apaga o que é velho |
| `garimpo/estado.py` | memória entre execuções |
| `garimpo/commit.py` | commit e push (só no Actions, só quando há algo novo) |
| `tests/` | testes automáticos (pytest) |

## Limites conhecidos

- Duplicadas são achadas por link e por título parecido. A mesma pauta escrita com títulos bem
  diferentes (ex.: três matérias sobre a "faixa 5 do MCMV") pode aparecer mais de uma vez no lote;
  quem escolhe o post deve juntar.
- Links do Google Notícias são de redirecionamento (`news.google.com/...`); o veículo original
  aparece no campo `veiculo`.
- O robô só lê o que os sites publicam no feed. Sites sem RSS (FipeZap, Abrainc, Secovi-MG,
  Sinduscon-MG, Caixa, Ministério das Cidades) entram pelas buscas do Google Notícias.
- Pontuação por palavra-chave é simples e transparente de propósito: ela erra às vezes, e o
  "Por quê" de cada item mostra exatamente o motivo.
