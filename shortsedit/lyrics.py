import difflib
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

OUT = os.path.join("meta", "lyrics")

_TITLE_STOP = {
    "official", "oficial", "video", "videoclip", "music", "musical", "feat", "ft",
    "lyric", "lyrics", "letra", "audio", "visualizer", "hd", "4k", "remaster",
    "remastered", "the", "de", "da", "do", "dos", "das", "e", "y", "a", "o", "em",
    "in", "on", "un", "una", "el", "la", "los", "las", "con", "por", "para", "vs",
    "ao", "aos", "com", "sem", "seu", "sua", "my", "my", "me", "te", "feat.",
}


def _norm_txt(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    return texto


def title_tokens(texto):
    """Palavras significativas de um titulo (ignora 'official video', 'feat', etc.)."""
    palavras = re.findall(r"[a-z0-9]{2,}", _norm_txt(texto))
    return {p for p in palavras if p not in _TITLE_STOP}


def titulos_batem(a, b):
    """Compara dois titulos (link x arquivo/letra). True, False ou None (sem palavras para comparar)."""
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return None
    inter = ta & tb
    if inter and len(inter) / min(len(ta), len(tb)) >= 0.5:
        return True
    na, nb = " ".join(sorted(ta)), " ".join(sorted(tb))
    return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.6


def youtube_id(url):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else None


def _id_do_arquivo(video_path):
    try:
        from . import links
        return links.id_do_arquivo(video_path)
    except Exception:
        return os.path.splitext(os.path.basename(video_path))[0].split("_")[0]


def _titulo_do_arquivo(video_path):
    """Titulos conhecidos do video local: metadados do YouTube e nome do arquivo."""
    stem = os.path.splitext(os.path.basename(video_path))[0]
    out = []
    try:
        from . import links
        meta_path = links.meta_do_video(video_path)
    except Exception:
        meta_path = None
    if meta_path and os.path.isfile(meta_path):
        try:
            with open(meta_path, encoding="utf-8") as fp:
                t = json.load(fp).get("title")
            if t:
                out.append(("titulo salvo do video", t))
        except Exception:
            pass
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", stem):
        out.append(("nome do arquivo", stem))
    return out


def conferir_titulo(video_path, link_titulo, link_id=None):
    """Confere se o titulo do link bate com o video local. Retorna (True/False/None, motivo)."""
    vid_arquivo = _id_do_arquivo(video_path)
    if link_id and vid_arquivo == link_id:
        return True, "mesmo id do YouTube"
    candidatos = _titulo_do_arquivo(video_path)
    if not candidatos:
        return None, "video sem titulo salvo nem nome descritivo para comparar"
    resultados = [(rotulo, titulo, titulos_batem(titulo, link_titulo))
                  for rotulo, titulo in candidatos]
    if any(r[2] is True for r in resultados):
        return True, next(f"{rot} confere" for rot, _t, ok in resultados if ok is True)
    if all(r[2] is False for r in resultados):
        det = "; ".join(f"{rot}: '{t}'" for rot, t, _ in resultados)
        return False, f"titulo do link ('{link_titulo}') nao bate com o arquivo ({det})"
    return None, "sem dados suficientes para comparar titulos"


def search(q):
    url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q})
    req = urllib.request.Request(url, headers={"User-Agent": "ShortsEdit/1.0 (local tool)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _clean(q):
    return q.split("(")[0].split("|")[0].strip()


def find_and_save(q, duration=None):
    res = []
    base = _clean(q)
    song = base.split(" - ", 1)[-1].split(" ft.")[0].split(" FT.")[0].strip()
    for query in dict.fromkeys([q, base, song]):
        if not query:
            continue
        got = search(query)
        res += got
        if any(r.get("syncedLyrics") for r in got):
            break
    if not res:
        return None
    synced = [r for r in res if r.get("syncedLyrics")]
    pool = synced or res
    if duration:
        qw = {w.strip(".,!?()|").lower() for w in q.split() if w.strip(".,!?()|")}
        pool.sort(key=lambda r: (
            abs((r.get("duration") or 0) - float(duration)),
            -len(qw & {w.strip(".,!?()|").lower()
                       for w in f"{r.get('trackName') or ''} {r.get('artistName') or ''}".split()}),
        ))
    else:
        pool.sort(key=lambda r: not r.get("syncedLyrics"))
    best = pool[0]
    os.makedirs(OUT, exist_ok=True)
    slug = "".join(
        c if c.isalnum() or c in " -_" else "_"
        for c in f"{best.get('artistName', '')} - {best.get('trackName', '')}"
    ).strip()[:60] or "lyrics"
    rec = {k: best.get(k) for k in (
        "id", "trackName", "artistName", "albumName", "duration",
        "instrumental", "plainLyrics", "syncedLyrics",
    )}
    with open(os.path.join(OUT, slug + ".json"), "w", encoding="utf-8") as fp:
        json.dump(rec, fp, ensure_ascii=False, indent=2)
    lrc = None
    if rec["syncedLyrics"]:
        lrc = os.path.join(OUT, slug + ".lrc")
        with open(lrc, "w", encoding="utf-8") as fp:
            fp.write(rec["syncedLyrics"])
    if rec["plainLyrics"]:
        with open(os.path.join(OUT, slug + ".txt"), "w", encoding="utf-8") as fp:
            fp.write(rec["plainLyrics"])
    return {"slug": slug, "lrc": lrc, "record": rec}


def srt_time(t):
    ms = int(round(max(t, 0.0) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(video, lrc, offset=0.0):
    import re
    ts = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
    entries = []
    with open(lrc, encoding="utf-8-sig") as fp:
        for line in fp:
            stamps = ts.findall(line)
            txt = ts.sub("", line).strip()
            for m, s in stamps:
                entries.append((int(m) * 60 + float(s) + float(offset), txt))
    entries.sort(key=lambda x: x[0])
    out = os.path.splitext(video)[0] + ".srt"
    n = 0
    with open(out, "w", encoding="utf-8-sig") as fp:
        for i, (t, txt) in enumerate(entries):
            if not txt:
                continue
            start = max(t, 0.0)
            end = entries[i + 1][0] if i + 1 < len(entries) else t + 4.0
            end = max(end, start + 0.5)
            n += 1
            fp.write(f"{n}\n{srt_time(start)} --> {srt_time(end)}\n{txt}\n\n")
    return out


def _texto_linhas(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as fp:
            txt = fp.read()
    except OSError:
        return set()
    if path.endswith(".lrc"):
        txt = re.sub(r"\[\d+:\d+(?:\.\d+)?\]", "", txt)
    if path.endswith(".srt"):
        linhas = []
        for bloco in txt.split("\n\n"):
            partes = [l.strip() for l in bloco.strip().splitlines()]
            partes = [l for l in partes if l and not l.isdigit() and "-->" not in l]
            linhas += partes
        txt = "\n".join(linhas)
    return {_norm_txt(l).strip() for l in txt.splitlines() if len(l.strip()) >= 3}


def conferir_existentes():
    """Procura videos cujo .srt parece ter vindo da letra de outra musica."""
    if not os.path.isdir("videos") or not os.path.isdir(OUT):
        print("nada para conferir")
        return []
    letras = []
    for f in sorted(os.listdir(OUT)):
        if f.endswith((".json", ".txt", ".lrc")):
            p = os.path.join(OUT, f)
            if f.endswith(".json"):
                try:
                    with open(p, encoding="utf-8") as fp:
                        r = json.load(fp)
                    base_titulo = f"{r.get('artistName', '')} - {r.get('trackName', '')}"
                    letras.append((f, base_titulo, p))
                except Exception:
                    continue
    suspeitos = []
    for f in sorted(os.listdir("videos")):
        if not f.lower().endswith(".mp4"):
            continue
        video = os.path.join("videos", f)
        srt = os.path.splitext(video)[0] + ".srt"
        if not os.path.isfile(srt):
            continue
        linhas_srt = _texto_linhas(srt)
        if not linhas_srt:
            continue
        melhor, melhor_titulo = 0.0, None
        vistos = set()
        for nome, titulo, _p in letras:
            if titulo in vistos:
                continue
            vistos.add(titulo)
            # confere contra o .lrc/.txt/.json da mesma musica
            stem_json = os.path.splitext(nome)[0]
            for ext in (".lrc", ".txt"):
                lp = os.path.join(OUT, stem_json + ext)
                if os.path.isfile(lp):
                    linhas = _texto_linhas(lp)
                    if not linhas:
                        continue
                    taxa = len(linhas_srt & linhas) / max(1, min(len(linhas_srt), len(linhas)))
                    if taxa > melhor:
                        melhor, melhor_titulo = taxa, titulo
        if melhor < 0.5 or not melhor_titulo:
            continue
        titulos_video = [t for _rot, t in _titulo_do_arquivo(video)]
        if not titulos_video:
            print(f"  ? {f}: letra de '{melhor_titulo}' (video sem titulo para comparar)")
            continue
        if not any(titulos_batem(t, melhor_titulo) for t in titulos_video):
            suspeitos.append((f, melhor_titulo))
            print(f"  SUSPEITO: {f} esta com a letra de '{melhor_titulo}'")
    if not suspeitos:
        print("ok: nenhuma letra de outra musica encontrada nos .srt")
    return suspeitos


def corrigir_existentes():
    """Rebaixa as letras dos videos suspeitos usando o link salvo em meta/links.json."""
    suspeitos = conferir_existentes()
    if not suspeitos:
        return []
    from . import links
    from .editor import probe_duration
    from .trechos import make_trechos, safe_name
    from .ytmeta import fetch as yt_fetch, save_record
    corrigidos = []
    for arquivo, letra_errada in suspeitos:
        video = os.path.join("videos", arquivo)
        info = links.obter(video)
        url = (info or {}).get("url")
        if not url:
            vid = os.path.splitext(arquivo)[0].split("_")[0]
            if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
                url = f"https://www.youtube.com/watch?v={vid}"
        if not url:
            print(f"  nao corrigido (sem link salvo): {arquivo}")
            continue
        try:
            rec = yt_fetch(url)
            titulo = rec.get("title") or ""
            bate, motivo = conferir_titulo(video, titulo, rec.get("id") or youtube_id(url))
            if bate is False:
                print(f"  nao corrigido ({arquivo}): {motivo}")
                continue
            links.registrar_rec(rec, arquivo=video)
            save_record(rec)
            dur = probe_duration(video)
            res = find_and_save(f"{titulo} {rec.get('channel') or ''}".strip(), duration=dur)
            if not res or not res.get("lrc"):
                print(f"  sem letra sincronizada encontrada para {arquivo} ({titulo})")
                continue
            rotulo = f"{res['record'].get('artistName') or ''} - {res['record'].get('trackName') or ''}".strip(" -")
            if titulos_batem(titulo, rotulo) is False:
                print(f"  letra encontrada ('{rotulo}') nao bate com o link ('{titulo}')")
                continue
            srt = write_srt(video, res["lrc"], offset=0.0)
            titulos_video = [t for _rot, t in _titulo_do_arquivo(video)]
            folder_name = None
            if titulos_video:
                folder_name = safe_name(titulos_video[0].split(" - ", 1)[-1])[:50].strip() or None
            folder, n = make_trechos(video, res["lrc"], offset=0.0, folder_name=folder_name)
            print(f"  CORRIGIDO: {arquivo}")
            print(f"    antes: '{letra_errada}' -> agora: '{rotulo}' ({res['record'].get('duration')}s)")
            print(f"    legenda: {srt} | {n} trecho(s) -> {folder}")
            corrigidos.append((arquivo, rotulo))
        except Exception as e:
            print(f"  falhou corrigir {arquivo}: {e}")
    return corrigidos


def main():
    from . import paths
    paths.init_workdir()
    argv = sys.argv[1:]
    if "--conferir" in argv:
        conferir_existentes()
        return
    if "--corrigir" in argv:
        corrigir_existentes()
        return
    q = " ".join(argv).strip()
    if not q:
        q = input("Musica (titulo + artista): ").strip()
    if not q:
        raise SystemExit("nada informado")
    res = find_and_save(q)
    if not res:
        raise SystemExit(f"nada encontrado para: {q}")
    rec = res["record"]
    print(f"{rec['artistName']} - {rec['trackName']} ({rec['duration']}s) -> {res['slug']}")
    print(f"  sincronizada: {'sim' if rec['syncedLyrics'] else 'nao'} | texto: {'sim' if rec['plainLyrics'] else 'nao'}")


if __name__ == "__main__":
    main()
