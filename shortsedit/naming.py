"""Nomeacao padrao de arquivos: [indice][TIPO]_[nome_original]_[data].mp4

indice = 3 numeros + 3 letras do tipo (ENT = download, TRC = trecho, OUT = render).
Sequencial por tipo, contando os arquivos existentes na raiz informada.
"""
import os
import re
import time

TIPOS = ("ENT", "TRC", "OUT")


def limpar_nome(nome, maxlen=80):
    nome = str(nome or "video").strip()
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome)
    nome = re.sub(r"\s+", " ", nome).strip(" ._")
    return nome[:maxlen].strip(" ._") or "video"


def _max_indice(tipo, raiz):
    pat = re.compile(r"^(\d{3})" + tipo + r"_")
    mx = 0
    raizes = raiz if isinstance(raiz, (list, tuple)) else [raiz]
    for base in raizes:
        if not base or not os.path.isdir(base):
            continue
        for root, _dirs, files in os.walk(base):
            for f in files:
                m = pat.match(f)
                if m:
                    mx = max(mx, int(m.group(1)))
    return mx


def proximo_nome(tipo, nome_original, pasta, ext=".mp4", data=None, raiz=None):
    tipo = str(tipo).upper()
    if tipo not in TIPOS:
        raise ValueError(f"tipo de arquivo desconhecido: {tipo} (use {TIPOS})")
    data = data or time.strftime("%Y%m%d")
    idx = _max_indice(tipo, raiz or pasta) + 1
    nome = f"{idx:03d}{tipo}_{limpar_nome(nome_original)}_{data}{ext}"
    return os.path.join(pasta, nome)
