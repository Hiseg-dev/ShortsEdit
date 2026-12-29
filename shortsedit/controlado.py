import os

from .editor import make_placeholder_avatar, render

VIDEO = os.path.join("videos", "FloyyMenor, Cris MJ - Gata Only (Video Oficial).mp4")
AVATAR = os.path.join("assets", "avatar.png")
OUT = os.path.join("out", "controlado")

STEPS = [
    ("01_slow_texto", dict(speed=0.8, text="Gata Only")),
    ("02_split", dict(speed=0.8, split=True, text="Gata Only")),
    ("03_cor", dict(speed=0.8, split=True, color="vivido", text="Gata Only")),
    ("04_avatar", dict(speed=0.8, split=True, color="vivido", text="Gata Only", avatar=AVATAR)),
    ("05_preset", dict(speed=0.8, split=True, color="filme", text="Modo status ON", avatar=AVATAR)),
]


def main():
    from . import paths
    paths.init_workdir()
    if not os.path.exists(AVATAR):
        os.makedirs(os.path.dirname(AVATAR), exist_ok=True)
        make_placeholder_avatar(AVATAR)
    for name, rec in STEPS:
        print(f"[controlado] {name}: {rec}")
        render(VIDEO, os.path.join(OUT, name + ".mp4"), duration=15.0, **rec)


if __name__ == "__main__":
    main()
