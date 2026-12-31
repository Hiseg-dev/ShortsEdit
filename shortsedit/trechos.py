import json
import math
import os
import re
import subprocess
import sys

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

from .editor import probe_duration

OUT = "trechos"
TS = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


def ask(prompt, default):
    val = input(f"{prompt} [{default}]: ").strip()
    return val or default


def pick(prompt, files):
    if not files:
        return input(f"{prompt}: ").strip().strip('"')
    print(prompt + ":")
    for i, f in enumerate(files, 1):
        print(f"  {i}) {f}")
    while True:
        sel = ask("Escolha", "1")
        if sel.isdigit() and 1 <= int(sel) <= len(files):
            return files[int(sel) - 1]
        if os.path.isfile(sel.strip('"')):
            return sel.strip('"')
        print("  escolha invalida")


def parse_lrc(path):
    out = []
    with open(path, encoding="utf-8-sig") as fp:
        for line in fp:
            stamps = TS.findall(line)
            text = TS.sub("", line).strip()
            for m, s in stamps:
                out.append((int(m) * 60 + float(s), text))
    out.sort(key=lambda x: x[0])
    return [(t, txt) for t, txt in out if txt]


def safe_name(stem):
    return "".join(c if c.isalnum() or c in " -_" else "_" for c in stem).strip()[:50] or "video"


def video_title(path):
    try:
        from . import links
        j = links.meta_do_video(path)
    except Exception:
        j = None
    if j and os.path.isfile(j):
        try:
            with open(j, encoding="utf-8") as fp:
                return json.load(fp).get("title")
        except Exception:
            return None
    return None


def titulo_curto(video):
    ttl = video_title(video)
    if ttl:
        return safe_name(ttl.split(" - ", 1)[-1])[:50].strip() or safe_name(ttl)
    return safe_name(os.path.splitext(os.path.basename(video))[0])


def make_trechos(video, lrc, offset=0.0, folder_name=None):
    entries = parse_lrc(lrc)
    if entries and offset:
        entries = [(t + float(offset), txt) for t, txt in entries if t + float(offset) >= 0]
    if not entries:
        raise ValueError(f"nenhuma linha com tempo em {lrc}")
    dur_video = probe_duration(video)
    folder = _trecho_folder(video, folder_name)
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        if f.startswith(("tempo_", "cena_", "manual_", "capitulo_")) or re.match(r"^\d{3}TRC_", f):
            continue
        if f.endswith((".json", ".mp4", ".txt")):
            os.remove(os.path.join(folder, f))

    n = 0
    for i, (t, txt) in enumerate(entries):
        nxt = entries[i + 1][0] if i + 1 < len(entries) else t + 4.0
        end = min(nxt, t + 6.0, dur_video)
        if end - t < 1.2 or t >= dur_video:
            continue
        n += 1
        rec = {"video": video, "start": round(t, 2), "end": round(end, 2), "text": txt, "lrc": lrc,
               "origem": "letra"}
        name = f"{n:02d}_{int(t // 60):02d}m{int(t % 60):02d}s.json"
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fp:
            json.dump(rec, fp, ensure_ascii=False, indent=2)
    return folder, n


def _trecho_folder(video, folder_name=None):
    return os.path.join(OUT, safe_name(folder_name) if folder_name else titulo_curto(video))


def _limpar_prefixo(folder, prefixo):
    if not os.path.isdir(folder):
        return
    for f in os.listdir(folder):
        if f.startswith(prefixo):
            try:
                os.remove(os.path.join(folder, f))
            except OSError:
                pass


def _escrever_trechos(video, segmentos, prefixo, origem, folder_name=None):
    folder = _trecho_folder(video, folder_name)
    os.makedirs(folder, exist_ok=True)
    _limpar_prefixo(folder, prefixo)
    n = 0
    for s, e in segmentos:
        if e - s < 0.5:
            continue
        n += 1
        rec = {"video": video, "start": round(s, 2), "end": round(e, 2), "text": "",
               "lrc": "", "origem": origem}
        name = f"{prefixo}{n:02d}_{int(s // 60):02d}m{int(s % 60):02d}s.json"
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fp:
            json.dump(rec, fp, ensure_ascii=False, indent=2)
    return folder, n


def _segmentos_de_cortes(cortes, dur, min_dur, max_dur):
    pontos = [0.0]
    for c in sorted(cortes):
        if c - pontos[-1] >= min_dur and dur - c >= min_dur * 0.5:
            pontos.append(c)
    pontos.append(dur)
    segs = []
    for a, b in zip(pontos, pontos[1:]):
        n = max(1, math.ceil((b - a) / max_dur))
        passo = (b - a) / n
        for k in range(n):
            s = a + k * passo
            e = b if k == n - 1 else a + (k + 1) * passo
            if e - s >= max(0.5, min_dur * 0.5):
                segs.append((s, e))
    return segs


def detectar_cenas(video, limiar=0.35, duracao=None):
    """Tempos (s) de mudanca de cena detectados pelo FFmpeg (showinfo)."""
    cmd = ["ffmpeg", "-hide_banner", "-i", video, "-an",
           "-vf", f"select='gt(scene,{limiar})',showinfo", "-f", "null", "-"]
    try:
        from .winutil import run as run_hidden
        proc = run_hidden(cmd, capture_output=True, text=True, timeout=600)
        stderr = proc.stderr or ""
    except Exception:
        stderr = ""
    dur = duracao if duracao is not None else probe_duration(video)
    cortes = []
    for m in re.finditer(r"pts_time:([0-9.]+)", stderr):
        t = float(m.group(1))
        if 0.0 < t < dur:
            cortes.append(t)
    return sorted(set(cortes))


def make_trechos_tempo(video, dur=8.0, passo=None, inicio=0.0, fim=None,
                       usar_cenas=False, folder_name=None):
    """Gera trechos por tempo (intervalos fixos ou por cena) sem depender de letra."""
    dur_video = probe_duration(video)
    dur = max(1.0, float(dur or 8.0))
    if usar_cenas:
        cortes = detectar_cenas(video, duracao=dur_video)
        segs = _segmentos_de_cortes(cortes, dur_video, min_dur=2.0, max_dur=dur)
        return _escrever_trechos(video, segs, "cena_", "cena", folder_name)
    inicio = max(0.0, float(inicio or 0.0))
    fim = min(float(fim), dur_video) if fim is not None else dur_video
    passo = max(1.0, float(passo or dur))
    segs = []
    t = inicio
    while t < fim - 0.5:
        e = min(t + dur, fim)
        if e - t >= 0.5:
            segs.append((t, e))
        t += passo
    return _escrever_trechos(video, segs, "tempo_", "tempo", folder_name)


_TS_LINE = re.compile(r"^\s*(?:[-*]\s*)?(\d{1,2}:\d{2}(?::\d{2})?)\s*[-–—:|]?\s+(.+?)\s*$")


def _ts_segundos(t):
    partes = [int(x) for x in str(t).split(":")]
    if len(partes) == 2:
        return partes[0] * 60 + partes[1]
    return partes[0] * 3600 + partes[1] * 60 + partes[2]


def parse_capitulos(texto=""):
    """Extrai [(segundos, titulo)] de linhas tipo '06:15 - Roxette - Listen To Your Heart'."""
    out = []
    for line in str(texto or "").splitlines():
        m = _TS_LINE.match(line)
        if not m:
            continue
        t = float(_ts_segundos(m.group(1)))
        titulo = m.group(2).strip(" -–—:|")
        if titulo and (not out or t > out[-1][0]):
            out.append((t, titulo))
    return out


def capitulos_do_video(video):
    try:
        from . import links
        j = links.meta_do_video(video)
    except Exception:
        j = None
    if not j or not os.path.isfile(j):
        return []
    try:
        with open(j, encoding="utf-8") as fp:
            rec = json.load(fp)
    except Exception:
        return []
    caps = []
    for c in rec.get("chapters") or []:
        try:
            t = float(c.get("start_time") or 0)
            titulo = str(c.get("title") or "").strip()
        except Exception:
            continue
        if titulo:
            caps.append((t, titulo))
    if caps:
        return sorted(caps)
    return parse_capitulos(rec.get("description") or "")


def make_trechos_capitulos(video, capitulos=None, folder_name=None, duracao_max=None):
    """Cria um trecho por capitulo/faixa da descricao (titulo vira o texto do trecho).
    duracao_max limita o tamanho de cada trecho (0/None = capitulo inteiro)."""
    caps = capitulos if capitulos is not None else capitulos_do_video(video)
    caps = sorted((float(t), str(txt).strip()) for t, txt in caps if str(txt).strip())
    folder = _trecho_folder(video, folder_name)
    if not caps:
        return folder, 0
    dur = probe_duration(video)
    os.makedirs(folder, exist_ok=True)
    _limpar_prefixo(folder, "capitulo_")
    n = 0
    for i, (t, titulo) in enumerate(caps):
        fim = caps[i + 1][0] if i + 1 < len(caps) else dur
        ini = max(0.0, min(t, dur))
        fim = min(fim, dur)
        if duracao_max and float(duracao_max) > 0:
            fim = min(fim, ini + float(duracao_max))
        if fim - ini < 0.5:
            continue
        n += 1
        rec = {"video": video, "start": round(ini, 2), "end": round(fim, 2), "text": titulo,
               "lrc": "", "origem": "capitulo"}
        name = f"capitulo_{n:02d}_{int(ini // 60):02d}m{int(ini % 60):02d}s.json"
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fp:
            json.dump(rec, fp, ensure_ascii=False, indent=2)
    return folder, n


def make_trechos_manual(video, faixas, folder_name=None):
    """Cria trechos a partir de faixas [(inicio, fim[, texto]), ...]."""
    validas = [f for f in faixas if len(f) >= 2 and float(f[1]) - float(f[0]) >= 0.5]
    segs = [(float(f[0]), float(f[1])) for f in validas]
    folder, n = _escrever_trechos(video, segs, "manual_", "manual", folder_name)
    if n:
        folder_files = sorted(f for f in os.listdir(folder) if f.startswith("manual_") and f.endswith(".json"))
        for rec_file, faixa in zip(folder_files, validas):
            if len(faixa) >= 3 and str(faixa[2]).strip():
                p = os.path.join(folder, rec_file)
                with open(p, encoding="utf-8") as fp:
                    rec = json.load(fp)
                rec["text"] = str(faixa[2]).strip()
                with open(p, "w", encoding="utf-8") as fp:
                    json.dump(rec, fp, ensure_ascii=False, indent=2)
    return folder, n


def main():
    from . import paths
    paths.init_workdir()
    video = sys.argv[1] if len(sys.argv) > 1 else None
    lrc = sys.argv[2] if len(sys.argv) > 2 else None
    if not video:
        files = []
        for folder in ("videos", "."):
            if os.path.isdir(folder):
                files += [os.path.join(folder, f) if folder != "." else f for f in os.listdir(folder)
                          if f.lower().endswith((".mp4", ".mov", ".mkv", ".webm", ".m4v"))
                          and os.path.isfile(os.path.join(folder, f))]
        video = pick("Video", sorted(files))
    if not lrc:
        lyr = os.path.join("meta", "lyrics")
        files = sorted(os.path.join(lyr, f) for f in os.listdir(lyr) if f.endswith(".lrc")) if os.path.isdir(lyr) else []
        lrc = pick("Letra (.lrc)", files)
    if not os.path.isfile(video) or not os.path.isfile(lrc):
        raise SystemExit(f"arquivo nao encontrado: {video if not os.path.isfile(video) else lrc}")
    folder, n = make_trechos(video, lrc)
    print(f"{n} trecho(s) -> {folder}")


if __name__ == "__main__":
    main()
