import json
import os
import sys
import urllib.parse
import urllib.request

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

OUT = os.path.join("meta", "lyrics")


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


def main():
    from . import paths
    paths.init_workdir()
    q = " ".join(sys.argv[1:]).strip()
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
