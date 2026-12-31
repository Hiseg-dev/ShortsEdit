"""Links do YouTube salvos em meta/links.json.

Guarda a URL original de cada video/clipe/letra baixado (por arquivo e por id
do YouTube) para rebaixar letras ou corrigir depois sem precisar procurar o link.
"""
import json
import os
import re
import sys
import time

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

LINKS_PATH = os.path.join("meta", "links.json")


def _vazio():
    return {"ids": {}, "arquivos": {}}


def carregar(path=LINKS_PATH):
    if not os.path.isfile(path):
        return _vazio()
    try:
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
    except Exception:
        return _vazio()
    if not isinstance(data, dict):
        return _vazio()
    data.setdefault("ids", {})
    data.setdefault("arquivos", {})
    return data


def salvar(data, path=LINKS_PATH):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)


def youtube_id(url):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else None


def registrar_rec(rec, arquivo=None, path=LINKS_PATH):
    """Salva o link/id de um download (video, clipe ou letra) em meta/links.json."""
    rec = rec or {}
    url = rec.get("url") or ""
    vid = rec.get("id") or youtube_id(url)
    if vid and not url:
        url = f"https://www.youtube.com/watch?v={vid}"
    if not url and not vid:
        return None
    info = {
        "url": url,
        "id": vid or "",
        "title": rec.get("title") or "",
        "channel": rec.get("channel") or "",
        "salvo_em": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    data = carregar(path)
    if vid:
        data["ids"][vid] = {k: v for k, v in info.items() if k != "arquivo"}
    if arquivo:
        data["arquivos"][os.path.basename(str(arquivo))] = dict(info, arquivo=os.path.basename(str(arquivo)))
    salvar(data, path)
    return info


def registrar(arquivo, url=None, rec=None, path=LINKS_PATH):
    base = rec or {"url": url}
    return registrar_rec(base, arquivo=arquivo, path=path)


def obter(arquivo, path=LINKS_PATH):
    """Retorna {url, id, title, channel} salvo para um video/trecho, ou None."""
    data = carregar(path)
    base = os.path.basename(str(arquivo))
    if base in data["arquivos"]:
        return data["arquivos"][base]
    stem = os.path.splitext(base)[0]
    tokens = [stem] + stem.split("_")
    for cand in tokens:
        if cand in data["ids"]:
            return data["ids"][cand]
    # fallback: metadados em meta/youtube (nome novo ou antigo por id)
    for vid in tokens:
        meta = meta_path_por_id(vid)
        if meta:
            try:
                with open(meta, encoding="utf-8") as fp:
                    r = json.load(fp)
                url = r.get("url") or (f"https://www.youtube.com/watch?v={r.get('id') or vid}")
                return {"url": url, "id": r.get("id") or vid,
                        "title": r.get("title") or "", "channel": r.get("channel") or ""}
            except Exception:
                pass
    return None


def meta_path_por_id(vid):
    idx = os.path.join("meta", "youtube", "index.json")
    if os.path.isfile(idx):
        try:
            with open(idx, encoding="utf-8") as fp:
                arr = json.load(fp)
            for r in arr:
                if r.get("id") == vid:
                    mp = r.get("meta")
                    if mp and os.path.isfile(mp):
                        return mp
        except Exception:
            pass
    p = os.path.join("meta", "youtube", str(vid) + ".json")
    return p if os.path.isfile(p) else None


def meta_do_video(arquivo):
    """Caminho do meta/youtube/*.json do video (nome igual ao do mp4, ou por id)."""
    stem = os.path.splitext(os.path.basename(str(arquivo)))[0]
    p = os.path.join("meta", "youtube", stem + ".json")
    if os.path.isfile(p):
        return p
    info = obter(arquivo)
    vid = (info or {}).get("id") or stem.split("_")[0]
    return meta_path_por_id(vid)


def id_do_arquivo(arquivo, path=LINKS_PATH):
    """Id do YouTube de um video local (aceita nome antigo por id ou novo NNNENT_...)."""
    info = obter(arquivo, path)
    if info and info.get("id"):
        return info["id"]
    stem = os.path.splitext(os.path.basename(str(arquivo)))[0]
    return stem.split("_")[0]


def url_para(arquivo, path=LINKS_PATH):
    info = obter(arquivo, path)
    return info.get("url") if info else None


def sincronizar_dos_metadados(path=LINKS_PATH):
    """Importa para meta/links.json os links dos metadados existentes em meta/youtube/."""
    data = carregar(path)
    yd = os.path.join("meta", "youtube")
    if os.path.isdir(yd):
        for f in sorted(os.listdir(yd)):
            if not f.endswith(".json") or f == "index.json":
                continue
            try:
                with open(os.path.join(yd, f), encoding="utf-8") as fp:
                    rec = json.load(fp)
            except Exception:
                continue
            if not isinstance(rec, dict) or not rec.get("id"):
                continue
            vid = rec["id"]
            info = {
                "url": rec.get("url") or f"https://www.youtube.com/watch?v={vid}",
                "id": vid,
                "title": rec.get("title") or "",
                "channel": rec.get("channel") or "",
                "salvo_em": data["ids"].get(vid, {}).get("salvo_em") or time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            data["ids"][vid] = info
    if os.path.isdir("videos"):
        for f in sorted(os.listdir("videos")):
            if not f.lower().endswith((".mp4", ".mov", ".mkv", ".webm", ".m4v")):
                continue
            stem = os.path.splitext(f)[0]
            vid = None
            for cand in [stem] + stem.split("_"):
                if cand in data["ids"]:
                    vid = cand
                    break
            if vid and f not in data["arquivos"]:
                data["arquivos"][f] = dict(data["ids"][vid], arquivo=f)
    salvar(data, path)
    return data


def main():
    from . import paths
    paths.init_workdir()
    data = sincronizar_dos_metadados()
    print(f"{len(data['ids'])} link(s) em {LINKS_PATH}")
    for vid, info in sorted(data["ids"].items()):
        print(f"  {vid}: {info.get('title', '')[:50]} -> {info.get('url', '')}")
    for arq, info in sorted(data["arquivos"].items()):
        print(f"  {arq}: {info.get('url', '')}")


if __name__ == "__main__":
    main()
