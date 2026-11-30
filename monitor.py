"""Monitor de novos eventos da Foco Market.

Busca todos os eventos futuros, filtra SC/PR/RS sem "treino" e avisa no Telegram.
Primeira execução (sem vistos.json): envia todos. Depois: só os novos.
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API = "https://www.focomarket.com.br/next-api/competition/future-list?page={}"
UFS = {"SC", "PR", "RS"}
ARQ_VISTOS = "vistos.json"
LINK = "https://www.focomarket.com.br/competition/future"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": LINK,
}


def get_json(url):
    for tentativa in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if tentativa == 2:
                raise RuntimeError(f"Falha ao acessar {url}: {e}") from e
            time.sleep(5)


def buscar_eventos():
    primeira = get_json(API.format(1))
    itens = list(primeira["items"])
    paginas = primeira["_meta"]["pageCount"]
    for p in range(2, paginas + 1):
        itens.extend(get_json(API.format(p))["items"])
    return itens


def relevante(e):
    uf = (e.get("state") or {}).get("abbreviation")
    nome = e.get("name") or ""
    tipo = (e.get("sport") or {}).get("name") or ""
    return uf in UFS and not re.search("treino", nome, re.I) and not re.search("treino", tipo, re.I)


def formatar(e):
    a, m, d = (e.get("date") or "????-??-??").split("-")
    uf = e["state"]["abbreviation"]
    tipo = (e.get("sport") or {}).get("name") or ""
    return f"📅 {d}/{m}/{a} — {e['name']}\n📍 {e.get('place', '')}/{uf} · {tipo}"


def enviar_telegram(texto):
    token = os.environ["TELEGRAM_TOKEN"]
    chat = os.environ["TELEGRAM_CHAT_ID"]
    dados = urllib.parse.urlencode({
        "chat_id": chat, "text": texto, "disable_web_page_preview": "true",
    }).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=dados)
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()
    time.sleep(1)


def enviar_lista(titulo, eventos):
    """Envia em blocos para respeitar o limite de 4096 caracteres do Telegram."""
    blocos, atual = [], titulo + "\n"
    for linha in (formatar(e) for e in eventos):
        if len(atual) + len(linha) + 2 > 3800:
            blocos.append(atual)
            atual = ""
        atual += "\n" + linha + "\n"
    atual += f"\n🔗 {LINK}"
    blocos.append(atual)
    for b in blocos:
        enviar_telegram(b)


def main():
    eventos = [e for e in buscar_eventos() if relevante(e)]
    eventos.sort(key=lambda e: (e.get("date") or "", e.get("name") or ""))

    primeira_vez = not os.path.exists(ARQ_VISTOS)
    vistos = set() if primeira_vez else set(json.load(open(ARQ_VISTOS)))

    if primeira_vez:
        enviar_lista(f"📋 Foco Market — {len(eventos)} eventos em SC/PR/RS (sem treinos):", eventos)
    else:
        novos = [e for e in eventos if e["id"] not in vistos]
        if novos:
            enviar_lista(f"🆕 {len(novos)} novo(s) evento(s) na Foco Market:", novos)
        print(f"{len(novos)} novo(s) de {len(eventos)} relevantes")

    todos = sorted(vistos | {e["id"] for e in eventos})
    with open(ARQ_VISTOS, "w") as f:
        json.dump(todos, f)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"ERRO: {e}", file=sys.stderr)
        sys.exit(1)
