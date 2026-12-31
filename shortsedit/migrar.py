"""Migra videos baixados e metadados antigos (nomeados por id) para o padrao
[indice][TIPO]_[nome_original]_[data].

Uso: python -m shortsedit.migrar
"""
import json
import os
import re
import shutil
import sys
import time
import zipfile

from . import links
from .naming import limpar_nome, proximo_nome

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
NOVO = re.compile(r"^\d{3}(ENT|TRC|OUT)_")


def _ler_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fp:
            return json.load(fp)
    except Exception:
        return default


def _salvar_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)


def _id_do_video(video, meta_dir):
    info = links.obter(video)
    if info and info.get("id"):
        return info["id"]
    stem = os.path.splitext(os.path.basename(video))[0]
    cands = [stem] + stem.split("_")
    if "." in stem:
        cands.append(stem.split(".")[0])
    for c in cands:
        if os.path.isfile(os.path.join(meta_dir, c + ".json")):
            return c
    return None


def _backup(workdir="."):
    ts = time.strftime("%Y%m%d_%H%M%S")
    dst = os.path.join("meta", f"backup_nomes_{ts}.zip")
    os.makedirs("meta", exist_ok=True)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in ("meta/links.json", "meta/tags.json", "meta/thumbs_map.json"):
            if os.path.isfile(rel):
                zf.write(rel, rel)
        if os.path.isdir("meta/youtube"):
            for f in os.listdir("meta/youtube"):
                p = os.path.join("meta/youtube", f)
                if os.path.isfile(p):
                    zf.write(p, p)
    return dst


def migrar_nomes(backup=True):
    if not os.path.isdir("videos"):
        return {"videos": 0, "metas": 0, "backup": None}
    meta_dir = os.path.join("meta", "youtube")
    os.makedirs(meta_dir, exist_ok=True)
    bak = _backup() if backup else None
    mapa = {}          # nome antigo do mp4 -> nome novo
    mapa_stem = {}     # stem antigo -> stem novo
    id_thumb = {}      # id -> novo thumbnail
    ids_migrados = set()
    posts = {}         # id -> rec de metadado antigo

    arquivos = sorted(os.listdir("videos"))
    for f in arquivos:
        old_path = os.path.join("videos", f)
        if not os.path.isfile(old_path):
            continue
        if not f.lower().endswith(VIDEO_EXTS):
            continue
        old_stem = os.path.splitext(f)[0]
        if NOVO.match(old_stem):
            continue
        vid = _id_do_video(old_path, meta_dir)
        if not vid:
            continue
        meta_path = os.path.join(meta_dir, f"{vid}.json")
        rec = _ler_json(meta_path)
        if not isinstance(rec, dict):
            continue
        posts[vid] = rec
        title = rec.get("title") or old_stem
        data = time.strftime("%Y%m%d", time.localtime(os.path.getmtime(old_path)))
        novo = proximo_nome("ENT", title, "videos", ".mp4", data=data,
                            raiz=["videos", meta_dir])
        new_base = os.path.splitext(novo)[0]
        new_stem = os.path.basename(new_base)
        old_base = os.path.splitext(old_path)[0]
        os.replace(old_path, novo)
        for ext in (".srt", ".lrc"):
            if os.path.isfile(old_base + ext) and not os.path.isfile(new_base + ext):
                os.replace(old_base + ext, new_base + ext)
        # copia meta + thumb com o nome novo
        novo_rec = dict(rec)
        old_thumb = rec.get("thumbnail") or os.path.join(meta_dir, f"{vid}.jpg")
        new_thumb = os.path.join(meta_dir, new_stem + ".jpg")
        if os.path.isfile(old_thumb):
            shutil.copyfile(old_thumb, new_thumb)
            novo_rec["thumbnail"] = new_thumb
        _salvar_json(os.path.join(meta_dir, new_stem + ".json"), novo_rec)
        id_thumb[vid] = new_thumb
        ids_migrados.add(vid)
        mapa[f] = os.path.basename(novo)
        mapa_stem[old_stem] = new_stem

    # metadados sem video correspondente tambem saem do nome por id
    for f in sorted(os.listdir(meta_dir)):
        if not f.endswith(".json") or f == "index.json":
            continue
        stem = os.path.splitext(f)[0]
        if NOVO.match(stem) or stem in ids_migrados:
            continue
        p = os.path.join(meta_dir, f)
        rec = _ler_json(p)
        if not isinstance(rec, dict):
            continue
        vid = rec.get("id") or stem
        title = rec.get("title") or stem
        data = time.strftime("%Y%m%d", time.localtime(os.path.getmtime(p)))
        novo = proximo_nome("ENT", title, "videos", ".mp4", data=data,
                            raiz=["videos", meta_dir])
        new_stem = os.path.splitext(os.path.basename(novo))[0]
        novo_rec = dict(rec)
        old_thumb = rec.get("thumbnail") or os.path.join(meta_dir, f"{vid}.jpg")
        new_thumb = os.path.join(meta_dir, new_stem + ".jpg")
        if os.path.isfile(old_thumb):
            os.replace(old_thumb, new_thumb)
            novo_rec["thumbnail"] = new_thumb
        _salvar_json(os.path.join(meta_dir, new_stem + ".json"), novo_rec)
        if os.path.abspath(p) != os.path.abspath(os.path.join(meta_dir, new_stem + ".json")):
            try:
                os.remove(p)
            except OSError:
                pass
        id_thumb[vid] = new_thumb
        ids_migrados.add(vid)
        posts[vid] = rec

    # remove metadados/thumb antigos por id (apos copiar para os novos nomes)
    for vid in ids_migrados:
        for p in (os.path.join(meta_dir, f"{vid}.json"), os.path.join(meta_dir, f"{vid}.jpg")):
            if os.path.isfile(p) and not any(
                    os.path.abspath(p) == os.path.abspath(os.path.join(
                        meta_dir, os.path.splitext(v)[0] + os.path.splitext(p)[1]))
                    for v in mapa.values()):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def troca_nome(texto):
        texto = str(texto or "")
        base = os.path.basename(texto)
        if base in mapa:
            return texto[:-len(base)] + mapa[base]
        stem = os.path.splitext(base)[0]
        if stem in mapa_stem:
            novo_base = mapa_stem[stem] + os.path.splitext(base)[1]
            return texto[:-len(base)] + novo_base
        return texto

    # tags.json
    tags_path = os.path.join("meta", "tags.json")
    dados = _ler_json(tags_path)
    if isinstance(dados, dict):
        novo_tags = {}
        for k, v in dados.items():
            base = os.path.basename(k)
            stem = os.path.splitext(base)[0]
            if k in mapa:
                novo_tags[mapa[k]] = v
            elif stem in mapa_stem and base == stem + ".mp4":
                novo_tags[mapa_stem[stem] + ".mp4"] = v
            else:
                novo_tags[k] = v
        _salvar_json(tags_path, novo_tags)

    # trechos/*.json: campo video
    if os.path.isdir("trechos"):
        for root, _dirs, files in os.walk("trechos"):
            for f in files:
                if not f.endswith(".json"):
                    continue
                p = os.path.join(root, f)
                rec = _ler_json(p)
                if not isinstance(rec, dict) or not rec.get("video"):
                    continue
                novo_v = troca_nome(rec["video"])
                if novo_v != rec["video"]:
                    rec["video"] = novo_v
                    _salvar_json(p, rec)

    # roteiros: fontes dos clipes
    if os.path.isdir(os.path.join("meta", "roteiros")):
        for f in os.listdir(os.path.join("meta", "roteiros")):
            if not f.endswith(".json"):
                continue
            p = os.path.join("meta", "roteiros", f)
            data = _ler_json(p)
            alterou = False

            def atualiza_plano(pl):
                nonlocal alterou
                for c in pl.get("clipes") or []:
                    for key in ("fonte", "video", "arquivo"):
                        if key in c:
                            nv = troca_nome(c[key])
                            if nv != c[key]:
                                c[key] = nv
                                alterou = True

            if isinstance(data, dict):
                if isinstance(data.get("plano"), dict):
                    atualiza_plano(data["plano"])
                else:
                    atualiza_plano(data)
                if alterou:
                    _salvar_json(p, data)

    # links.json (secao arquivos / campos arquivo)
    lk = links.carregar()
    arqs = lk.get("arquivos", {})
    for old_b, new_b in mapa.items():
        if old_b in arqs:
            item = arqs.pop(old_b)
            item["arquivo"] = new_b
            arqs[new_b] = item
    for k, item in arqs.items():
        if isinstance(item, dict) and item.get("arquivo") in mapa:
            item["arquivo"] = mapa[item["arquivo"]]
    links.salvar(lk)

    # thumbs_map.json: aponta para o novo thumb
    tm_path = os.path.join("meta", "thumbs_map.json")
    tm = _ler_json(tm_path)
    if isinstance(tm, dict):
        mudou = False
        for k, v in list(tm.items()):
            stem = os.path.splitext(os.path.basename(str(v)))[0]
            if stem in id_thumb:
                tm[k] = id_thumb[stem]
                mudou = True
        if mudou:
            _salvar_json(tm_path, tm)

    # index.json reconstruido
    index = []
    for f in sorted(os.listdir(meta_dir)):
        if not f.endswith(".json") or f == "index.json":
            continue
        p = os.path.join(meta_dir, f)
        rec = _ler_json(p)
        if not isinstance(rec, dict) or not rec.get("id"):
            continue
        index.append({"id": rec.get("id"), "title": rec.get("title"),
                      "channel": rec.get("channel"), "duration_s": rec.get("duration_s"),
                      "meta": p, "thumbnail": rec.get("thumbnail")})
    _salvar_json(os.path.join(meta_dir, "index.json"), index)
    return {"videos": len(mapa), "metas": len(ids_migrados), "backup": bak}


def main():
    from . import paths
    paths.init_workdir()
    res = migrar_nomes()
    print(f"{res['videos']} video(s) e {res['metas']} metadado(s) migrados")
    if res.get("backup"):
        print(f"backup: {res['backup']}")


if __name__ == "__main__":
    main()
