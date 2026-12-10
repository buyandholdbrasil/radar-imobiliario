"""Usado só no GitHub Actions: faz commit do outbox SOMENTE quando há algo novo.

python -m garimpo.commit tmp/resultado.json
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    print("+ git", " ".join(args), flush=True)
    return subprocess.run(["git", *args], check=check, text=True)


def main(caminho: str) -> int:
    with open(caminho, encoding="utf-8") as f:
        r = json.load(f)
    commits = r.get("commits") or []
    if not commits:
        print("Nada a enviar: nenhum commit.")
        return 0
    git("config", "user.name", "garimpo-bot")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    for i, c in enumerate(commits):
        if i == len(commits) - 1:
            git("add", "-A", "outbox")  # inclui LATEST.md e arquivos antigos apagados
        else:
            git("add", *c["arquivos"])
        git("commit", "-m", c["mensagem"])
    ramo = os.environ.get("GITHUB_REF_NAME") or subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], text=True, capture_output=True).stdout.strip()
    for tentativa in range(1, 5):
        git("pull", "--rebase", "origin", ramo, check=False)
        if git("push", "origin", f"HEAD:{ramo}", check=False).returncode == 0:
            print("Enviado.")
            return 0
        time.sleep(5 * tentativa)
    print("ERRO: não consegui fazer push depois de 4 tentativas.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "tmp/resultado.json"))
