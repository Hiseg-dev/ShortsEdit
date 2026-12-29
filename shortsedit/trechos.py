import json
import os
import re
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


def make_trechos(video, lrc, offset=0.0, folder_name=None):
    entries = parse_lrc(lrc)
    if entries and offset:
        entries = [(t + float(offset), txt) for t, txt in entries if t + float(offset) >= 0]
    if not entries:
        raise ValueError(f"nenhuma linha com tempo em {lrc}")
    dur_video = probe_duration(video)
    folder = os.path.join(OUT, safe_name(folder_name or os.path.splitext(os.path.basename(video))[0]))
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        if f.endswith((".json", ".mp4", ".txt")):
            os.remove(os.path.join(folder, f))

    n = 0
    for i, (t, txt) in enumerate(entries):
        nxt = entries[i + 1][0] if i + 1 < len(entries) else t + 4.0
        end = min(nxt, t + 6.0, dur_video)
        if end - t < 1.2 or t >= dur_video:
            continue
        n += 1
        rec = {"video": video, "start": round(t, 2), "end": round(end, 2), "text": txt, "lrc": lrc}
        name = f"{n:02d}_{int(t // 60):02d}m{int(t % 60):02d}s.json"
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fp:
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
