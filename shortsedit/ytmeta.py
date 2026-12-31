import json
import os
import shutil
import sys
import urllib.request
from urllib.parse import parse_qs, urlsplit

try:
    import yt_dlp
except ModuleNotFoundError:
    raise SystemExit("yt-dlp nao instalado. Rode: uv pip install --python .venv\\Scripts\\python.exe yt-dlp")

OUT = os.path.join("meta", "youtube")
_COOKIE_OK = None
_RETRY_HINTS = ("sign in", "not a bot", "confirm you", "login", "cookie", "could not find",
                "failed to decrypt", "could not copy", "dpapi", "decrypt", "keyring",
                "browser", "permission")
YT_CONFIG = "yt_config.json"


class QuietLogger:
    """Captura mensagens do yt-dlp para nao poluir o log durante as tentativas de cookies."""
    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


def clean_url(url):
    """Remove parametros de playlist/radio do YouTube (list, start_radio, index...)."""
    url = str(url or "").strip().strip('"')
    try:
        p = urlsplit(url)
    except Exception:
        return url
    host = (p.netloc or "").lower()
    if "youtube.com" in host or host == "youtu.be":
        q = parse_qs(p.query)
        vid = (q.get("v") or [None])[0]
        partes = [x for x in (p.path or "").split("/") if x]
        if not vid and host == "youtu.be" and partes:
            vid = partes[0]
        if not vid and len(partes) >= 2 and partes[0] in ("shorts", "live", "embed"):
            vid = partes[1]
        if vid:
            return f"https://www.youtube.com/watch?v={vid}"
    return url


def js_runtime_opts():
    """Habilita Node/Deno/Bun/QuickJS disponiveis para o solver JS do yt-dlp (yt-dlp-ejs)."""
    runtimes = {}
    for nome in ("node", "deno", "bun", "quickjs"):
        if shutil.which(nome):
            runtimes[nome] = {}
    return {"js_runtimes": runtimes} if runtimes else {}


def _yt_config():
    try:
        with open(YT_CONFIG, encoding="utf-8") as fp:
            return json.load(fp)
    except Exception:
        return {}


def save_yt_config(cookies_file="", cookies_browser=""):
    cfg = {}
    if cookies_file:
        cfg["cookies_file"] = cookies_file
    if cookies_browser:
        cfg["cookies_browser"] = cookies_browser
    with open(YT_CONFIG, "w", encoding="utf-8") as fp:
        json.dump(cfg, fp, ensure_ascii=False, indent=2)


def cookie_variants():
    """Tentativas de cookies: sem nada, arquivo/browser configurado e navegadores comuns."""
    cfg = _yt_config()
    v = [{}]
    f = os.environ.get("SHORTSEDIT_COOKIES_FILE") or cfg.get("cookies_file")
    b = os.environ.get("SHORTSEDIT_COOKIES_BROWSER") or cfg.get("cookies_browser")
    if f:
        v.append({"cookiefile": os.path.expanduser(f)})
    if b:
        v.append({"cookiesfrombrowser": (b,)})
    for br in ("edge", "chrome", "firefox", "brave", "chromium", "opera"):
        v.append({"cookiesfrombrowser": (br,)})
    return v


def with_cookies(fn, opts_base):
    """Executa fn(opts) tentando sem cookies e, se o YouTube pedir login, com cookies
    do navegador/arquivo. Lembra a variante que funcionou."""
    global _COOKIE_OK
    variants = ([_COOKIE_OK] if _COOKIE_OK is not None else []) + cookie_variants()
    seen = set()
    last = None
    bot_err = None
    for extra in variants:
        key = json.dumps(extra, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        opts = dict(opts_base)
        opts.update(extra)
        try:
            res = fn(opts)
            _COOKIE_OK = extra
            return res
        except Exception as e:
            last = e
            msg = str(e).lower()
            if "not a bot" in msg or "sign in" in msg:
                bot_err = e
            if not any(t in msg for t in _RETRY_HINTS):
                raise
    if bot_err is not None:
        raise RuntimeError(
            "YouTube pediu login ('Sign in to confirm you're not a bot'). "
            "Abra o YouTube logado no navegador, exporte os cookies com a extensao "
            "'Get cookies.txt LOCALLY' e aponte o arquivo no campo Cookies .txt "
            "(ou cookies_file no yt_config.json). Chrome/Edge novos podem falhar na leitura "
            "automatica (DPAPI); o arquivo exportado costuma resolver.")
    raise last


def fetch(url):
    url = clean_url(url)
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True,
            "color": "no_color", "logger": QuietLogger(),
            # metadados nao precisam de formato: nao falhar se o video nao tiver formato baixavel
            "ignore_no_formats_error": True, **js_runtime_opts()}

    def _do(o):
        with yt_dlp.YoutubeDL(o) as ydl:
            return ydl.extract_info(url, download=False)

    info = with_cookies(_do, opts)
    if info.get("_type") == "playlist":
        info = next((e for e in info.get("entries") or [] if e), info)
    rec = {
        "id": info.get("id"),
        "url": clean_url(info.get("webpage_url") or url),
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "duration_s": info.get("duration"),
        "upload_date": info.get("upload_date"),
        "view_count": info.get("view_count"),
        "like_count": info.get("like_count"),
        "description": info.get("description"),
        "tags": info.get("tags") or [],
        "categories": info.get("categories") or [],
        "chapters": info.get("chapters") or [],
        "thumbnail": None,
    }
    thumb_url = info.get("thumbnail")
    if thumb_url:
        os.makedirs(OUT, exist_ok=True)
        thumb = os.path.join(OUT, f"{rec['id']}.jpg")
        try:
            req = urllib.request.Request(thumb_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r, open(thumb, "wb") as fp:
                fp.write(r.read())
            rec["thumbnail"] = thumb
        except Exception as e:
            print(f"  aviso: falha no thumbnail ({e})")
    return rec


def save_record(rec, arquivo_video=None):
    os.makedirs(OUT, exist_ok=True)
    from .naming import proximo_nome
    if arquivo_video:
        stem = os.path.splitext(os.path.basename(str(arquivo_video)))[0]
    else:
        base_nome = proximo_nome("ENT", rec.get("title") or rec.get("id") or "video",
                                 "videos", ".mp4", raiz=["videos", OUT])
        stem = os.path.splitext(os.path.basename(base_nome))[0]
    meta_path = os.path.join(OUT, stem + ".json")
    thumb_path = os.path.join(OUT, stem + ".jpg")
    # remove metadado legado <id>.json/.jpg quando o novo nome for diferente
    vid = rec.get("id")
    if vid:
        antigo = os.path.join(OUT, f"{vid}.json")
        if os.path.abspath(antigo) != os.path.abspath(meta_path) and os.path.isfile(antigo):
            for p in (antigo, os.path.join(OUT, f"{vid}.jpg")):
                try:
                    os.remove(p)
                except OSError:
                    pass
    old_thumb = rec.get("thumbnail")
    if old_thumb and os.path.isfile(old_thumb) and os.path.abspath(old_thumb) != os.path.abspath(thumb_path):
        try:
            if os.path.isfile(thumb_path):
                os.remove(thumb_path)
            os.replace(old_thumb, thumb_path)
        except OSError:
            pass
    if os.path.isfile(thumb_path):
        rec["thumbnail"] = thumb_path
    with open(meta_path, "w", encoding="utf-8") as fp:
        json.dump(rec, fp, ensure_ascii=False, indent=2)
    idx_path = os.path.join(OUT, "index.json")
    index = []
    if os.path.exists(idx_path):
        with open(idx_path, encoding="utf-8") as fp:
            index = json.load(fp)
    index = [r for r in index if r.get("id") != rec["id"]] + [{
        "id": rec["id"], "title": rec["title"], "channel": rec["channel"],
        "duration_s": rec["duration_s"], "meta": meta_path, "thumbnail": rec["thumbnail"],
    }]
    with open(idx_path, "w", encoding="utf-8") as fp:
        json.dump(index, fp, ensure_ascii=False, indent=2)
    try:
        from . import links
        links.registrar_rec(rec, arquivo=os.path.basename(arquivo_video) if arquivo_video else None)
    except Exception:
        pass
    return meta_path


def main():
    from . import paths
    paths.init_workdir()
    urls = sys.argv[1:]
    if not urls:
        while True:
            u = input("URL do YouTube (enter para terminar): ").strip()
            if not u:
                break
            urls.append(u)
    if not urls:
        raise SystemExit("nenhuma URL informada")

    for url in urls:
        try:
            rec = fetch(url)
        except Exception as e:
            print(f"falhou {url}: {e}")
            continue
        path = save_record(rec)
        print(f"{rec['id']}: {rec['title']} ({rec['channel']}, {rec['duration_s']}s) -> {path}")


if __name__ == "__main__":
    main()
