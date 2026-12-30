import json
import os
import subprocess

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
META = "meta"
THUMBS = os.path.join(META, "thumbs")


def probe(path):
    from .winutil import check_output
    out = check_output(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        text=True,
    )
    return json.loads(out)


def safe_name(stem):
    return "".join(c if c.isalnum() or c in " -_" else "_" for c in stem).strip()[:60] or "video"


def meta_for(path):
    info = probe(path)
    fmt = info.get("format", {})
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), {})
    subs = [s for s in streams if s.get("codec_type") == "subtitle"]
    num, den = (v.get("r_frame_rate") or "0/1").split("/")
    fps = round(float(num) / float(den), 2) if float(den) else None
    tags = {**fmt.get("tags", {}), **v.get("tags", {})}
    return {
        "file": path,
        "title": tags.get("title") or os.path.splitext(os.path.basename(path))[0],
        "duration_s": round(float(fmt.get("duration", 0)), 2),
        "size_mb": round(os.path.getsize(path) / 1048576, 1),
        "width": v.get("width"),
        "height": v.get("height"),
        "fps": fps,
        "video_codec": v.get("codec_name"),
        "audio_codec": a.get("codec_name"),
        "bitrate_kbps": int(fmt.get("bit_rate", 0)) // 1000 or None,
        "tags": tags,
        "subtitles": [
            {"lang": s.get("tags", {}).get("language"), "title": s.get("tags", {}).get("title")}
            for s in subs
        ],
    }


def main():
    from . import paths
    paths.init_workdir()
    os.makedirs(THUMBS, exist_ok=True)
    files = []
    for folder in ("videos", "."):
        if os.path.isdir(folder):
            files += [os.path.join(folder, f) if folder != "." else f for f in os.listdir(folder)
                      if f.lower().endswith(VIDEO_EXTS) and os.path.isfile(os.path.join(folder, f))]
    files.sort()
    index = []
    for f in files:
        name = safe_name(os.path.splitext(f)[0])
        rec = meta_for(f)
        t = min(3.0, rec["duration_s"] * 0.25)
        thumb = os.path.join(THUMBS, name + ".jpg")
        from .winutil import run as run_hidden
        run_hidden(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-ss", f"{t:.2f}", "-i", f, "-frames:v", "1", "-vf", "scale=480:-2", thumb],
            check=True,
        )
        rec["thumb"] = thumb
        rec["lyrics_srt"] = None
        if rec["subtitles"]:
            srt = os.path.join(META, name + ".srt")
            run_hidden(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", f, "-map", "0:s:0", srt],
                check=True,
            )
            rec["lyrics_srt"] = srt
        with open(os.path.join(META, name + ".json"), "w", encoding="utf-8") as fp:
            json.dump(rec, fp, ensure_ascii=False, indent=2)
        index.append({"file": f, "title": rec["title"], "duration_s": rec["duration_s"],
                      "meta": os.path.join(META, name + ".json"), "thumb": thumb})
        print(f"{f}: {rec['width']}x{rec['height']} {rec['fps']}fps {rec['duration_s']:.1f}s -> {thumb}")
    with open(os.path.join(META, "index.json"), "w", encoding="utf-8") as fp:
        json.dump(index, fp, ensure_ascii=False, indent=2)
    print(f"{len(index)} video(s) -> {os.path.join(META, 'index.json')}")


if __name__ == "__main__":
    main()
