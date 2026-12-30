"""Contextos de rede social (Youtube, Instagram, Kwai, TikTok, X, Facebook).

Cada rede tem uma lista de ambientacoes (#hashtags) preferidas. O contexto e
apenas uma direcao para o agente de IA montar roteiros: nunca bloqueia nem
impede um pedido do usuario. Editavel pela GUI ou a mao em meta/contextos.json.
"""
import json
import os

PATH = os.path.join("meta", "contextos.json")

REDES = {
    "youtube": "YouTube",
    "instagram": "Instagram",
    "kwai": "Kwai",
    "tiktok": "TikTok",
    "x": "X",
    "facebook": "Facebook",
}
KEY_POR_NOME = {v: k for k, v in REDES.items()}

DEFAULT_REDES = {
    "youtube": ["#festejo", "#romantico", "#motivacional"],
    "instagram": ["#romantico", "#festejo", "#sensual"],
    "kwai": ["#festejo", "#infantil"],
    "tiktok": ["#festejo", "#sensual", "#motivacional"],
    "x": ["#motivacional", "#triste"],
    "facebook": ["#romantico", "#religioso", "#infantil"],
}


def _defaults():
    return {"ativa": "livre", "redes": {k: list(v) for k, v in DEFAULT_REDES.items()}}


def carregar(path=PATH):
    dados = _defaults()
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fp:
                salvo = json.load(fp)
            if isinstance(salvo, dict):
                if isinstance(salvo.get("redes"), dict):
                    for k, v in salvo["redes"].items():
                        if k in REDES and isinstance(v, list):
                            dados["redes"][k] = list(v)
                if salvo.get("ativa") in list(REDES) + ["livre"]:
                    dados["ativa"] = salvo["ativa"]
        except Exception:
            pass
    return dados


def salvar(dados, path=PATH):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(dados, fp, ensure_ascii=False, indent=2)


def rede_ativa(path=PATH):
    return carregar(path).get("ativa", "livre")


def set_rede_ativa(rede, path=PATH):
    dados = carregar(path)
    dados["ativa"] = rede if rede in REDES else "livre"
    salvar(dados, path)
    return dados["ativa"]


def ambientacoes(rede, dados=None):
    from . import tags
    dados = carregar() if dados is None else dados
    if rede not in REDES:
        return []
    return tags.normalizar_tags(dados.get("redes", {}).get(rede) or [])


def resumo(rede, dados=None):
    """Texto para o prompt da IA (vazio quando livre/sem rede)."""
    if rede not in REDES:
        return ""
    amb = ambientacoes(rede, dados)
    nome = REDES.get(rede, rede)
    if not amb:
        return f"{nome} (sem ambientacoes definidas)"
    return f"{nome} (ambientacoes preferidas: {' '.join(amb)})"
