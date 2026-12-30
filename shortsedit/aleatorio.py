import json
import os
import random

from .editor import (AUDIO_STYLES, PRESETS, TEXT_ANIMS, TEXT_COLORS, TEXT_FONTS,
                     TEXT_ORIENTATIONS, TEXT_POSITIONS, TEXT_STYLES, make_placeholder_avatar,
                     render)
from .trechos import safe_name

VIDEO = os.path.join("videos", "FloyyMenor, Cris MJ - Gata Only (Video Oficial).mp4")
AVATAR = os.path.join("assets", "avatar.png")
OUT = os.path.join("out", "aleatorio")
THUMB_MAP = os.path.join("meta", "thumbs_map.json")
FRASES = ["Gata Only", "Modo status ON", "Slow que hipnotiza", "Split duplo", "Vem ver", "Direto do shorts"]
SPEEDS = [0.65, 0.75, 0.85, 1.0]


def _load_map():
    if not os.path.isfile(THUMB_MAP):
        return {}
    with open(THUMB_MAP, encoding="utf-8") as fp:
        return json.load(fp)


def available_thumbs(srcs=None):
    m = _load_map()
    if srcs is None:
        paths = list(m.values())
    else:
        keys = set()
        for s in srcs:
            norm = os.path.normpath(s)
            if norm.split(os.sep)[0] == "trechos":
                orig = None
                j = os.path.splitext(norm)[0] + ".json"
                if os.path.isfile(j):
                    try:
                        with open(j, encoding="utf-8") as fp:
                            orig = json.load(fp).get("video")
                    except Exception:
                        orig = None
                if orig:
                    keys.add(os.path.basename(orig))
                else:
                    folder = os.path.basename(os.path.dirname(norm))
                    keys |= {k for k in m if safe_name(os.path.splitext(k)[0]) == folder}
            else:
                keys.add(os.path.basename(norm))
        paths = [m[k] for k in keys if k in m]
    return sorted({p for p in paths if p and os.path.isfile(p)})


def random_recipe(thumbs=None):
    if thumbs is None:
        thumbs = available_thumbs()
    text = random.choice(FRASES) if random.random() < 0.75 else None
    return dict(
        speed=random.choice(SPEEDS),
        split=random.random() < 0.5,
        color=random.choice([None] + list(PRESETS)),
        text=text,
        text_style=random.choice(TEXT_STYLES) if text else "padrao",
        text_font=random.choice(TEXT_FONTS) if text else "arial",
        text_color=random.choice(TEXT_COLORS) if text else "branco",
        text_pos=random.choice(TEXT_POSITIONS),
        text_orient=random.choice(TEXT_ORIENTATIONS),
        avatar=AVATAR if random.random() < 0.6 else None,
        zoom=random.choice([None, "in", "pan"]),
        frame=random.choice([None, "borda"]),
        texture=random.choice([None, "grao", "luz"]),
        text_anim=random.choice(["surgir", "rolar", "descer", "subir", "fade"]),
        audio_style=random.choice([None] + list(AUDIO_STYLES)),
        thumb=random.choice(thumbs) if thumbs and random.random() < 0.4 else None,
    )


def random_effect_cycle(n=5):
    colors = random.sample(list(PRESETS), min(n, len(PRESETS)))
    return [
        {
            "color": colors[i % len(colors)],
            "zoom": random.choice([None, "in", "pan"]),
            "frame": random.choice([None, "borda"]),
            "texture": random.choice([None, "grao"]),
        }
        for i in range(n)
    ]


def main(n=4):
    from . import paths
    paths.init_workdir()
    if not os.path.exists(AVATAR):
        os.makedirs(os.path.dirname(AVATAR), exist_ok=True)
        make_placeholder_avatar(AVATAR)
    for i in range(1, n + 1):
        rec = random_recipe(available_thumbs([VIDEO]))
        print(f"[aleatorio {i}/{n}] {rec}")
        render(VIDEO, os.path.join(OUT, f"random_{i:02d}.mp4"), duration=8.0, **rec)


if __name__ == "__main__":
    main()
