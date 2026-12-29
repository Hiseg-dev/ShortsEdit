import json
import os
import sys
import urllib.request

try:
    import yt_dlp
except ModuleNotFoundError:
    raise SystemExit("yt-dlp nao instalado. Rode: uv pip install --python .venv\\Scripts\\python.exe yt-dlp")

OUT = os.path.join("meta", "youtube")


def fetch(url):
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") == "playlist":
        info = next((e for e in info.get("entries") or [] if e), info)
    rec = {
        "id": info.get("id"),
        "url": info.get("webpage_url") or url,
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


def save_record(rec):
    os.makedirs(OUT, exist_ok=True)
    meta_path = os.path.join(OUT, f"{rec['id']}.json")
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
