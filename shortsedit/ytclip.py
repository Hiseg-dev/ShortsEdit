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

from .ytmeta import fetch as yt_fetch, save_record, with_cookies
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
    subprocess.run(cmd, check=True)
    os.replace(tmp, path)


def download_clip(url, start, end, rec=None, full=False):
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
        # nunca baixar 4K: para status 1080p ja sobra e o arquivo fica enorme
        "format": "bv*[ext=mp4][height<=1080]+ba[ext=m4a]/b[ext=mp4][height<=1080]"
                  "/bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "color": "no_color",
    }
    os.makedirs(VIDEOS, exist_ok=True)
    if full:
        out = os.path.join(VIDEOS, f"{rec['id']}.mp4")
    else:
        out = os.path.join(VIDEOS, f"{rec['id']}_{fmt(start)}-{fmt(end)}.mp4")
        # HLS (m3u8) primeiro, como no down_play: corte por ffmpeg por HTTP e seek mais confiavel
        opts["format"] = ("bv*[height<=1080][protocol*=m3u8]+ba[protocol*=m3u8]/" + opts["format"])
        opts["download_ranges"] = download_range_func(None, [(start, end)])
        opts["force_keyframes_at_cuts"] = True
    opts["outtmpl"] = os.path.splitext(out)[0] + ".%(ext)s"

    def _do(o):
        with yt_dlp.YoutubeDL(o) as ydl:
            return ydl.download([url])

    with_cookies(_do, opts)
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
    thumb = rec.get("thumbnail")
    if thumb and os.path.isfile(thumb):
        data = {}
        if os.path.isfile(THUMB_MAP):
            with open(THUMB_MAP, encoding="utf-8") as fp:
                data = json.load(fp)
        data[os.path.basename(out)] = thumb
        with open(THUMB_MAP, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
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
