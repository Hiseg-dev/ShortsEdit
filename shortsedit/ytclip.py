import json
import os
import subprocess
import sys

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

try:
    import yt_dlp
    from yt_dlp.utils import download_range_func
except ModuleNotFoundError:
    raise SystemExit("yt-dlp nao instalado. Rode: uv pip install --python .venv\\Scripts\\python.exe yt-dlp")

from .ytmeta import (QuietLogger, clean_url, fetch as yt_fetch, js_runtime_opts, save_record,
                     with_cookies)
from .editor import probe_duration

THUMB_MAP = os.path.join("meta", "thumbs_map.json")
VIDEOS = "videos"


def parse_time(s):
    s = s.strip()
    parts = s.split(":")
    try:
        if len(parts) == 1:
            return float(s)
        sec = 0.0
        for p in parts:
            sec = sec * 60 + float(p)
        return sec
    except ValueError:
        return None


def ask_time(prompt, default):
    while True:
        val = input(f"  {prompt} [{default}]: ").strip()
        if not val:
            val = default
        t = parse_time(val)
        if t is not None and t >= 0:
            return t
        print("  tempo invalido (use segundos ou mm:ss)")


def compact(path, maxrate="1800k"):
    tmp = path + ".tmp.mp4"
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", path,
        "-vf", "scale='min(1280,iw)':-2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
        "-maxrate", maxrate, "-bufsize", "3600k",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", tmp,
    ]
    from .winutil import run as run_hidden
    run_hidden(cmd, check=True)
    os.replace(tmp, path)


def download_clip(url, start, end, rec=None, full=False):
    url = clean_url(url)
    if rec is None:
        try:
            rec = yt_fetch(url)
        except Exception as e:
            raise RuntimeError(f"falhou ao buscar metadados: {e}")
        save_record(rec)
    start, end = float(start), float(end)
    dur = float(rec.get("duration_s") or 0)
    if not full and dur and start <= 0 and end >= dur - 0.5:
        full = True

    def fmt(t):
        return str(int(t)) if float(t).is_integer() else f"{t:g}"

    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "color": "no_color",
        "logger": QuietLogger(),
        # cap de 1080p sem exigir combinacao de container/protocolo (evita "format is not available")
        "format": "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b",
        "format_sort": ["res:1080"],
        "merge_output_format": "mp4",
        **js_runtime_opts(),
    }
    os.makedirs(VIDEOS, exist_ok=True)
    from .naming import proximo_nome
    titulo = rec.get("title") or rec.get("id") or "video"
    if full:
        out = proximo_nome("ENT", titulo, VIDEOS, ".mp4", raiz=VIDEOS)
    else:
        out = proximo_nome("ENT", f"{titulo} {fmt(start)}-{fmt(end)}s", VIDEOS, ".mp4", raiz=VIDEOS)
        # prefere HLS (m3u8) no corte, como no down_play: seek por HTTP mais confiavel
        opts["format_sort"] = ["proto:m3u8_native:m3u8", "res:1080"]
        opts["download_ranges"] = download_range_func(None, [(start, end)])
        opts["force_keyframes_at_cuts"] = True
    opts["outtmpl"] = os.path.splitext(out)[0].replace("%", "%%") + ".%(ext)s"

    def _do(o):
        with yt_dlp.YoutubeDL(o) as ydl:
            return ydl.download([url])

    # escada de fallback: se o seletor de formato reclamar, tenta selecoes cada vez mais simples
    def _clone(**changes):
        o = dict(opts)
        for k, v in changes.items():
            if v is None:
                o.pop(k, None)
            else:
                o[k] = v
        return o

    variants = [
        dict(opts),
        _clone(format_sort=None, format="bv*+ba/b/b"),
        _clone(format_sort=None, format=None),
        _clone(format_sort=None, format="b[height<=1080]/b"),
    ]
    last_err = None
    for o in variants:
        try:
            with_cookies(_do, o)
            last_err = None
            break
        except Exception as e:
            last_err = e
            msg = str(e).lower()
            if "requested format" not in msg and "no video formats" not in msg:
                raise
    if last_err is not None:
        detail = ""
        try:
            diag = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True,
                    "color": "no_color", "logger": QuietLogger(), "ignore_no_formats_error": True,
                    **js_runtime_opts()}

            def _info(o):
                with yt_dlp.YoutubeDL(o) as ydl:
                    return ydl.extract_info(url, download=False)

            info = with_cookies(_info, diag)
            fmts = info.get("formats") or []
            detail = "; ".join(
                f"{f.get('format_id')}:{f.get('protocol')}/{f.get('ext')}/{f.get('height')}/{f.get('vcodec')}+{f.get('acodec')}"
                for f in fmts[:12])
        except Exception:
            pass
        raise RuntimeError(
            f"nenhum formato baixavel neste video ({last_err}). Formatos vistos: {detail or 'nenhum'} "
            f"- se so houver storyboard/vazio, instale Node.js ou Deno (solver JS do yt-dlp) "
            f"e/ou atualize os cookies; o video tambem pode exigir login/PO token, ser de membros, "
            f"aluguel ou DRM")
    if not os.path.isfile(out):
        base = os.path.splitext(os.path.basename(out))[0]
        alts = [f for f in os.listdir(VIDEOS) if f.startswith(base) and f.endswith(".mp4")]
        if not alts:
            raise RuntimeError("download terminou mas o mp4 nao foi encontrado")
        out = os.path.join(VIDEOS, alts[0])
    if full or os.path.getsize(out) > 40 * 1048576:
        before = os.path.getsize(out)
        compact(out)
        print(f"  compactado: {before / 1048576:.0f} MB -> {os.path.getsize(out) / 1048576:.0f} MB")
    try:
        save_record(rec, arquivo_video=out)
    except Exception:
        pass
    thumb = rec.get("thumbnail")
    if thumb and os.path.isfile(thumb):
        data = {}
        if os.path.isfile(THUMB_MAP):
            with open(THUMB_MAP, encoding="utf-8") as fp:
                data = json.load(fp)
        data[os.path.basename(out)] = thumb
        with open(THUMB_MAP, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    try:
        from . import links
        links.registrar_rec(rec, arquivo=out)
    except Exception:
        pass
    return out


def main():
    from . import paths
    paths.init_workdir()
    url = sys.argv[1] if len(sys.argv) > 1 else input("  Link do YouTube: ").strip().strip('"')
    if not url:
        raise SystemExit("nenhum link informado")
    print("  analisando link...")
    try:
        rec = yt_fetch(url)
    except Exception as e:
        raise SystemExit(f"falhou ao buscar metadados: {e}")
    save_record(rec)
    dur = float(rec.get("duration_s") or 0)
    print(f"  titulo : {rec.get('title')}")
    print(f"  canal  : {rec.get('channel')}")
    print(f"  duracao: {dur:.1f}s  ({int(dur // 60)}m{int(dur % 60):02d}s)")
    print(f"  thumb  : {rec.get('thumbnail')}")

    full = False
    while True:
        raw = input("  Inicio (s ou mm:ss, ou 'tudo' p/ video inteiro) [0]: ").strip() or "0"
        if raw.lower() in ("t", "tudo", "todo", "full"):
            full, start, end = True, 0.0, dur
            break
        start_t = parse_time(raw)
        if start_t is None or start_t < 0:
            print("  tempo invalido (use segundos ou mm:ss)")
            continue
        end_t = ask_time("Fim (s ou mm:ss)", f"{min(10.0, dur):.1f}")
        if end_t > start_t and start_t < dur:
            start, end = start_t, min(end_t, dur)
            full = start <= 0 and end >= dur - 0.5
            break
        print("  fim precisa ser maior que o inicio (e inicio menor que a duracao)")
    if full:
        print(f"  baixando video inteiro ({dur:.1f}s) ...")
    else:
        print(f"  baixando {start:g}s a {end:g}s ({end - start:.1f}s) ...")
    try:
        out = download_clip(url, start, end, rec, full=full)
    except Exception as e:
        raise SystemExit(f"falhou ao baixar: {e}")
    real = probe_duration(out)
    print(f"  ok: {out} ({real:.1f}s, {os.path.getsize(out) / 1048576:.1f} MB)")
    if rec.get("thumbnail"):
        print(f"  thumb vinculada: {rec.get('thumbnail')}")


if __name__ == "__main__":
    main()
