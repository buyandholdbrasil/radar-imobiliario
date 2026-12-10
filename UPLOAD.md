# Como subir estes arquivos no GitHub (pelo site)

Repositório: https://github.com/buyandholdbrasil/radar-imobiliario

## 1. Subir os arquivos

1. Descompacte o `garimpo-imobiliario.zip` no computador.
2. No GitHub, abra o repositório e clique em **Add file → Upload files**.
3. Arraste **todo o conteúdo** da pasta descompactada (as pastas `garimpo`, `tests`, `outbox`
   e os arquivos `config.yaml`, `README.md`, `requirements.txt`, `requirements-dev.txt`,
   `UPLOAD.md`, `.gitignore`).
   O README que já existe no repositório será substituído; tudo bem.
4. Embaixo, em "Commit changes", clique em **Commit changes**.

## 2. Criar o arquivo do robô (o mais importante)

O Finder (Mac) e o Explorer (Windows) costumam **esconder pastas que começam com ponto**,
então a pasta `.github` quase nunca vai junto no arrastar. O jeito garantido:

1. No repositório, clique em **Add file → Create new file**.
2. No campo do nome, digite exatamente:

   ```
   .github/workflows/garimpo.yml
   ```

   (ao digitar cada `/`, o GitHub cria a pasta sozinho).
3. Abra o arquivo `.github/workflows/garimpo.yml` que veio no zip com um editor de texto
   (Bloco de Notas, TextEdit em modo texto puro ou VS Code), copie **tudo** e cole na caixa
   grande do GitHub.
   - Se não conseguir ver a pasta `.github`: no Mac, aperte **Cmd + Shift + .** no Finder;
     no Windows, no Explorer, vá em **Exibir → Mostrar → Itens ocultos**.
4. Clique em **Commit changes**.

Confira se ficou certo: na página inicial do repositório tem de aparecer a pasta `.github`,
e dentro dela `workflows/garimpo.yml`.

## 3. Ligar as permissões (uma vez só)

1. **Settings → Actions → General**.
2. Em *Actions permissions*: "Allow all actions and reusable workflows".
3. Em *Workflow permissions*: **Read and write permissions** → **Save**.

## 4. Primeira execução

1. Aba **Actions** (se pedir, clique em "I understand my workflows, go ahead and enable them").
2. Clique em **garimpo → Run workflow**, marque "Gerar o lote agora" e confirme.
3. Em 1 ou 2 minutos deve aparecer `outbox/LATEST.md` no repositório, com um commit
   "batch: N itens". Depois disso ele roda sozinho a cada 5 minutos.

Se a execução ficar vermelha, abra-a e veja a mensagem; o erro mais comum é a permissão do
passo 3 não ter sido salva.
