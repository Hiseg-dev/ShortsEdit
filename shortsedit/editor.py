import difflib
import json
import math
import os
import re
import subprocess
import tempfile
import time

from PIL import Image, ImageDraw, ImageFilter, ImageFont

TEXT_STYLES = ("padrao", "sombra", "neon", "caixa", "contorno", "brilho")
TEXT_POSITIONS = ("base", "topo", "centro", "topo_esq", "topo_dir", "base_esq", "base_dir",
                  "esq", "dir")
TEXT_ORIENTATIONS = ("horizontal", "vertical", "diagonal")
TEXT_ANIMS = ("fade", "surgir", "rolar", "descer", "subir", "slide")
TEXT_FONTS = ("arial", "impact", "georgia", "trebuchet", "segoe", "segoe_script", "comic",
              "consolas")
TEXT_COLORS = ("branco", "rosa", "dourado", "azul", "vermelho", "roxo", "verde", "ciano",
               "amarelo", "laranja")

TEXT_FONT_FILES = {
    "arial": r"C:\Windows\Fonts\arialbd.ttf",
    "impact": r"C:\Windows\Fonts\impact.ttf",
    "georgia": r"C:\Windows\Fonts\georgiab.ttf",
    "trebuchet": r"C:\Windows\Fonts\trebucbd.ttf",
    "segoe": r"C:\Windows\Fonts\segoeuib.ttf",
    "segoe_script": r"C:\Windows\Fonts\segoesc.ttf",
    "comic": r"C:\Windows\Fonts\comicbd.ttf",
    "consolas": r"C:\Windows\Fonts\consolab.ttf",
}

# paleta de cada cor: preenchimento, contorno e brilho/acento
TEXT_PALETTES = {
    "branco": {"fill": (255, 255, 255), "stroke": (0, 0, 0), "accent": (0, 230, 255)},
    "rosa": {"fill": (255, 120, 190), "stroke": (70, 0, 45), "accent": (255, 175, 225)},
    "dourado": {"fill": (255, 220, 110), "stroke": (70, 45, 0), "accent": (255, 245, 190)},
    "azul": {"fill": (130, 205, 255), "stroke": (0, 25, 80), "accent": (190, 230, 255)},
    "vermelho": {"fill": (255, 80, 95), "stroke": (60, 0, 10), "accent": (255, 155, 155)},
    "roxo": {"fill": (205, 150, 255), "stroke": (40, 0, 70), "accent": (230, 190, 255)},
    "verde": {"fill": (130, 255, 175), "stroke": (0, 50, 25), "accent": (190, 255, 215)},
    "ciano": {"fill": (95, 235, 255), "stroke": (0, 40, 70), "accent": (180, 245, 255)},
    "amarelo": {"fill": (255, 240, 85), "stroke": (70, 50, 0), "accent": (255, 250, 170)},
    "laranja": {"fill": (255, 155, 65), "stroke": (70, 20, 0), "accent": (255, 200, 130)},
}

# centro (px) de cada posicao do texto no video 1080x1920
_TEXT_CENTERS = {
    "base": (540, 1400),
    "topo": (540, 300),
    "centro": (540, 960),
    "topo_esq": (330, 280),
    "topo_dir": (750, 280),
    "base_esq": (330, 1500),
    "base_dir": (750, 1500),
    "esq": (270, 960),
    "dir": (810, 960),
}

PRESETS = {
    "vivido": "eq=contrast=1.12:saturation=1.35:brightness=0.02",
    "filme": "curves=preset=medium_contrast,eq=saturation=0.9,vignette=PI/5",
    "mono": "hue=s=0,eq=contrast=1.15",
    "quente": "colorbalance=rs=0.08:gs=0.02:bs=-0.08,eq=saturation=1.1",
    "frio": "colorbalance=rs=-0.06:bs=0.08,eq=saturation=1.05",
    "alegre_sol": "eq=contrast=1.10:saturation=1.45:brightness=0.06,"
                  "colorbalance=rs=0.07:gs=0.04:bs=-0.08",
    "alegre_festa": "eq=contrast=1.16:saturation=1.55:brightness=0.04,"
                    "colorbalance=rs=0.10:gs=0.01:bs=-0.05",
    "triste_frio": "eq=contrast=0.96:saturation=0.62:brightness=-0.04,"
                   "colorbalance=rs=-0.06:gs=-0.02:bs=0.12",
    "triste_melancolico": "eq=contrast=1.04:saturation=0.50:brightness=-0.06,"
                          "colorbalance=rs=-0.08:bs=0.14,vignette=PI/5",
    "romantico_rosa": "eq=contrast=1.02:saturation=1.15:brightness=0.05,"
                      "colorbalance=rs=0.12:gs=0.0:bs=0.04",
    "romantico_sonho": "eq=contrast=0.98:saturation=1.05:brightness=0.07,"
                       "colorbalance=rs=0.10:bs=0.06,vignette=PI/7",
    "agitado_neon": "eq=contrast=1.24:saturation=1.50:brightness=0.02,"
                    "colorbalance=rs=0.04:gs=-0.04:bs=0.10",
    "agitado_pista": "eq=contrast=1.30:saturation=1.60:brightness=0.0,"
                     "colorbalance=rs=0.10:bs=-0.06,vignette=PI/6",
}

# pelo menos duas variacoes de cor para cada ambiente
MOOD_COLORS = {
    "alegre": ("alegre_sol", "alegre_festa"),
    "triste": ("triste_frio", "triste_melancolico"),
    "romantico": ("romantico_rosa", "romantico_sonho"),
    "agitado": ("agitado_neon", "agitado_pista"),
}

AUDIO_STYLES = {
    "reggaeton": "bass=g=6:f=95:w=0.6,treble=g=2:f=8000,"
                 "acompressor=threshold=-18dB:ratio=3:attack=5:release=80,alimiter=limit=0.95",
    "reggae": "bass=g=5:f=80:w=0.5,treble=g=-2:f=6000,"
              "aecho=0.8:0.6:40:0.25,acompressor=threshold=-20dB:ratio=2:release=120,alimiter=limit=0.95",
    "pop": "equalizer=f=250:t=q:w=1:g=-1,treble=g=3:f=5000,"
           "acompressor=threshold=-20dB:ratio=2.5:release=100,alimiter=limit=0.95",
    "dance": "bass=g=7:f=90:w=0.7,equalizer=f=3000:t=q:w=1.5:g=2,treble=g=4:f=9000,"
             "acompressor=threshold=-18dB:ratio=3.5:attack=3:release=60,alimiter=limit=0.96",
    "disco": "bass=g=5:f=100:w=0.6,equalizer=f=400:t=q:w=1:g=1,treble=g=3:f=7000,"
             "aecho=0.8:0.7:25:0.2,acompressor=threshold=-18dB:ratio=2.5,alimiter=limit=0.95",
    "mpb": "equalizer=f=200:t=q:w=1:g=-1,equalizer=f=3000:t=q:w=1.2:g=1,treble=g=1:f=8000,"
           "acompressor=threshold=-20dB:ratio=2:attack=10:release=150,alimiter=limit=0.95",
}

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\seguisb.ttf",
]

AVATAR_SIZE = 160
AVATAR_POS = (1080 - AVATAR_SIZE - 40, 60)
THUMB_SIZE = (480, 270)
THUMB_POS = ((1080 - THUMB_SIZE[0]) // 2, 210)


def probe_duration(path):
    from .winutil import check_output
    out = check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        text=True,
    )
    return float(out.strip())


def _tem_audio(path):
    try:
        from .winutil import check_output
        out = check_output(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
             "-of", "csv=p=0", path], text=True, timeout=20)
        return bool(out.strip())
    except Exception:
        return False


def _font(size, font="arial"):
    caminho = TEXT_FONT_FILES.get(font)
    if caminho and os.path.exists(caminho):
        return ImageFont.truetype(caminho, size)
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_text_png(path, text, style="padrao", width=1080, height=1920, size=64, y_center=1400,
                  font="arial", color="branco"):
    if style not in TEXT_STYLES:
        raise ValueError(f"estilo de texto desconhecido: {style} (use {TEXT_STYLES})")
    if font not in TEXT_FONTS:
        raise ValueError(f"fonte de texto desconhecida: {font} (use {TEXT_FONTS})")
    if color not in TEXT_COLORS:
        raise ValueError(f"cor de texto desconhecida: {color} (use {TEXT_COLORS})")
    pal = TEXT_PALETTES[color]
    fill = pal["fill"] + (255,)
    stroke = pal["stroke"] + (255,)
    accent = pal["accent"] + (255,)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    probe = ImageDraw.Draw(img)
    fonte = _font(size, font)
    max_w = width - 160
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            cand = (cur + " " + word).strip()
            if probe.textlength(cand, font=fonte) <= max_w or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)

    step = int(size * 1.25)
    start_y = y_center - (step * len(lines)) // 2
    positions = [(width // 2, start_y + i * step) for i in range(len(lines))]

    if style == "caixa":
        wmax = max(probe.textlength(line, font=fonte) for line in lines)
        top = start_y - step // 2 - 12
        bottom = start_y + step * len(lines) - step // 2 + 12
        box = (width // 2 - wmax / 2 - 28, top, width // 2 + wmax / 2 + 28, bottom)
        probe.rounded_rectangle(box, radius=26, fill=stroke[:3] + (190,))
    elif style in ("neon", "brilho"):
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for pos, line in zip(positions, lines):
            gd.text(pos, line, font=fonte, fill=accent, anchor="mm")
        raio = 22 if style == "brilho" else 16
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(raio)))

    draw = ImageDraw.Draw(img)
    for pos, line in zip(positions, lines):
        if style == "padrao":
            draw.text(pos, line, font=fonte, fill=fill, stroke_width=5, stroke_fill=stroke,
                      anchor="mm")
        elif style == "sombra":
            draw.text((pos[0] + 6, pos[1] + 8), line, font=fonte, fill=stroke[:3] + (200,),
                      anchor="mm")
            draw.text(pos, line, font=fonte, fill=fill, anchor="mm")
        elif style == "neon":
            draw.text(pos, line, font=fonte, fill=fill, stroke_width=3, stroke_fill=accent,
                      anchor="mm")
        elif style == "brilho":
            draw.text(pos, line, font=fonte, fill=fill, stroke_width=4, stroke_fill=accent,
                      anchor="mm")
        elif style == "contorno":
            draw.text(pos, line, font=fonte, fill=stroke, stroke_width=14, stroke_fill=stroke,
                      anchor="mm")
            draw.text(pos, line, font=fonte, fill=fill, stroke_width=2, stroke_fill=accent,
                      anchor="mm")
        else:  # caixa
            draw.text(pos, line, font=fonte, fill=fill, stroke_width=2, stroke_fill=stroke,
                      anchor="mm")
    img.save(path)


def make_text_overlay_png(path, text, style="padrao", orientation="horizontal", size=64,
                          font="arial", color="branco"):
    """Cria PNG compacto (recortado) do texto, opcionalmente rotacionado
    (horizontal, vertical ou diagonal) para sobrepor na posicao desejada."""
    if orientation not in TEXT_ORIENTATIONS:
        raise ValueError(f"orientacao de texto desconhecida: {orientation} (use {TEXT_ORIENTATIONS})")
    tmp = path + ".full.png"
    make_text_png(tmp, text, style=style, size=size, y_center=960, font=font, color=color)
    img = Image.open(tmp).convert("RGBA")
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    if orientation == "vertical":
        img = img.rotate(90, expand=True)
    elif orientation == "diagonal":
        img = img.rotate(16, expand=True)
    img.save(path)
    return img.size


def _limpar_texto(texto):
    if texto is None:
        return None
    t = str(texto).strip()
    if t.lower() in ("", "null", "none", "undefined", "nan"):
        return None
    return t


def text_overlay_xy(pos, w, h, margin=50):
    """Coordenadas do canto superior esquerdo do texto para a posicao pedida (1080x1920)."""
    cx, cy = _TEXT_CENTERS.get(pos, _TEXT_CENTERS["base"])
    x = int(round(cx - w / 2))
    y = int(round(cy - h / 2))
    x = max(margin, min(x, 1080 - w - margin))
    y = max(margin, min(y, 1920 - h - margin))
    return x, y


def _text_anim_expr(anim, x, y, w, h, pos="base", st=0.0, dur=0.5):
    """Expressoes de x/y do overlay para a animacao de entrada do texto."""
    ease = f"(1-pow(1-min(max((t-{st:.3f})/{dur:.3f},0),1),2))"
    if anim == "subir":
        return str(x), f"{y}+100*(1-{ease})"
    if anim == "descer":
        return str(x), f"{y}-100*(1-{ease})"
    if anim == "rolar":
        from_right = pos in ("dir", "topo_dir", "base_dir")
        off = (w + 80) if from_right else -(w + 80)
        return f"{x}+({off})*(1-{ease})", str(y)
    if anim == "surgir":
        # aparece suave com uma leve subida
        return str(x), f"{y}+18*(1-{ease})"
    return str(x), str(y)


def detectar_mood_visual(contexto=""):
    """Ambiente visual (alegre/triste/romantico/agitado) citado no contexto ou nas tags."""
    from . import tags
    ctx = tags._norm(contexto or "")
    grupos = tags.detectar_pedido(contexto or "")
    if "triste" in grupos or any(k in ctx for k in ("trist", "melanc", "saudade", "sofr", "chor")):
        return "triste"
    if "romantico" in grupos or any(k in ctx for k in ("romant", "amor", "apaixon", "paixao")):
        return "romantico"
    if any(k in ctx for k in ("alegr", "feliz", "divert", "sorris")) or "infantil" in grupos:
        return "alegre"
    if ("festejo" in grupos or "sensual" in grupos
            or any(k in ctx for k in ("agitad", "danc", "funk", "baile", "reggaeton",
                                      "balada", "pista", "festej", "festa"))):
        return "agitado"
    return None


def sugerir_cor(contexto="", variacao=0):
    """Escolhe uma variacao de cor pelo ambiente (alterna entre as variacoes)."""
    mood = detectar_mood_visual(contexto)
    if not mood:
        return "vivido"
    opcoes = MOOD_COLORS[mood]
    return opcoes[int(variacao) % len(opcoes)]


def sugerir_efeito_texto(contexto="", tem_letra=False, variacao=0):
    """Escolhe posicao/orientacao/animacao do texto conforme o contexto do video."""
    from . import tags
    grupos = tags.detectar_pedido(contexto or "")
    ctx = tags._norm(contexto or "")
    for chaves, grupo in (
        (("agitad", "festej", "alegre", "funk", "danc", "baile", "reggaeton"), "festejo"),
        (("romant", "amor", "apaixon"), "romantico"),
        (("trist", "melanc", "saudade", "sofr"), "triste"),
        (("sensual", "excit", "sexu", "picante"), "sensual"),
        (("motiv", "foco", "treino", "garra"), "motivacional"),
    ):
        if any(k in ctx for k in chaves):
            grupos.add(grupo)
    pos_top = "topo_dir" if tem_letra else "centro"
    cor = sugerir_cor(contexto, variacao)
    if "festejo" in grupos:
        return {"color": cor, "text_pos": pos_top, "text_orient": "diagonal",
                "text_anim": "rolar", "text_style": "contorno", "text_font": "impact",
                "text_color": "amarelo"}
    if "sensual" in grupos:
        return {"color": cor, "text_pos": pos_top, "text_orient": "diagonal",
                "text_anim": "rolar", "text_style": "neon", "text_font": "impact",
                "text_color": "vermelho"}
    if "triste" in grupos:
        return {"color": cor, "text_pos": "topo" if tem_letra else "base_esq",
                "text_orient": "horizontal", "text_anim": "descer",
                "text_style": "sombra", "text_font": "georgia", "text_color": "azul"}
    if "motivacional" in grupos:
        return {"color": cor, "text_pos": "topo" if tem_letra else "centro",
                "text_orient": "vertical", "text_anim": "subir",
                "text_style": "contorno", "text_font": "impact", "text_color": "verde"}
    if "romantico" in grupos:
        return {"color": cor, "text_pos": "topo" if tem_letra else "centro",
                "text_orient": "horizontal", "text_anim": "surgir",
                "text_style": "brilho", "text_font": "segoe_script", "text_color": "rosa"}
    if tem_letra:
        return {"color": cor, "text_pos": "topo", "text_orient": "horizontal",
                "text_anim": "surgir", "text_style": "brilho", "text_font": "segoe",
                "text_color": "dourado"}
    return {"color": cor, "text_pos": "base", "text_orient": "horizontal",
            "text_anim": "surgir", "text_style": "contorno", "text_font": "impact",
            "text_color": "branco"}


def contexto_dos_arquivos(arquivos):
    """Monta um texto de contexto (ex.: 'romantico triste') pelas tags das fontes."""
    from . import tags
    dados = tags.carregar()
    partes = set()
    for p in arquivos or []:
        tgs = tags.tags_para(p, dados)
        partes |= tags.grupos_da_tags(tgs)
        for t in tgs:
            partes.add(tags._norm(t).lstrip("#").replace("_", " "))
    return " ".join(sorted(partes))


def resolver_texto_efeito(rec, contexto="", tem_letra=False, variacao=0):
    """Preenche text_pos/text_orient/text_anim/color do rec com 'auto' pelos padroes do contexto."""
    sug = sugerir_efeito_texto(contexto, tem_letra, variacao)
    if rec.get("color") == "auto":
        rec["color"] = sug["color"]
    if rec.get("text_pos") in (None, "auto"):
        rec["text_pos"] = sug["text_pos"]
    if rec.get("text_orient") in (None, "auto"):
        rec["text_orient"] = sug["text_orient"]
    if rec.get("text_anim") in (None, "auto"):
        rec["text_anim"] = sug["text_anim"]
    if rec.get("text_style") in (None, "auto"):
        rec["text_style"] = sug["text_style"]
    if rec.get("text_font") in (None, "auto"):
        rec["text_font"] = sug["text_font"]
    if rec.get("text_color") in (None, "auto"):
        rec["text_color"] = sug["text_color"]
    return rec


def make_light_png(path, width=1080, height=1920):
    # desenha em 1/4 do tamanho e amplia: blur em 1080x1920 trava o Pillow
    w, h = width // 4, height // 4
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    blobs = [
        (0, 20, 155, (255, 120, 40)),
        (w, 100, 130, (255, 60, 160)),
        (w - 25, h, 140, (255, 190, 60)),
    ]
    for cx, cy, r, col in blobs:
        for i in range(40, 0, -1):
            rr = int(r * i / 40)
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=col + (4,))
    img.filter(ImageFilter.GaussianBlur(15)).resize((width, height), Image.BILINEAR).save(path)


def make_avatar_png(src, dst, size=AVATAR_SIZE, ring=6):
    ss = 4
    S = size * ss
    photo = Image.open(src).convert("RGB")
    side = min(photo.size)
    left = (photo.width - side) // 2
    top = (photo.height - side) // 2
    photo = photo.crop((left, top, left + side, top + side)).resize((S, S), Image.LANCZOS)

    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(canvas).ellipse((0, 0, S - 1, S - 1), fill=(255, 255, 255, 255))
    mask = Image.new("L", (S, S), 0)
    r = ring * ss
    ImageDraw.Draw(mask).ellipse((r, r, S - 1 - r, S - 1 - r), fill=255)
    canvas.paste(photo, (0, 0), mask)
    canvas.resize((size, size), Image.LANCZOS).save(dst)


def make_thumb_png(src, dst, width=480, border=8):
    ss = 2
    W, H = width * ss, int(width * 9 / 16) * ss
    im = Image.open(src).convert("RGB")
    tw, th = im.size
    target = W / H
    if tw / th > target:
        nw = int(th * target)
        left = (tw - nw) // 2
        im = im.crop((left, 0, left + nw, th))
    else:
        nh = int(tw / target)
        top = (th - nh) // 2
        im = im.crop((0, top, tw, top + nh))
    im = im.resize((W, H), Image.LANCZOS)
    b = border * ss
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(canvas).rounded_rectangle((0, 0, W - 1, H - 1), radius=28 * ss, fill=(255, 255, 255, 255))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((b, b, W - 1 - b, H - 1 - b), radius=28 * ss - b, fill=255)
    canvas.paste(im, (0, 0), mask)
    canvas.resize((width, int(width * 9 / 16)), Image.LANCZOS).save(dst)


def make_watermark_png(path, text, width=1080, height=1920, size=32):
    """Marca d'agua de texto no canto inferior direito, translucida com fundo suave."""
    texto = str(text or "").strip()
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    if not texto:
        img.save(path)
        return path
    draw = ImageDraw.Draw(img)
    fonte = _font(size, "segoe")
    while size > 14 and draw.textlength(texto, font=fonte) > width - 160:
        size -= 2
        fonte = _font(size, "segoe")
    bbox = draw.textbbox((0, 0), texto, font=fonte, stroke_width=2)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    margin, pad = 36, 14
    left, top = width - margin - tw, height - margin - th
    draw.rounded_rectangle((left - pad, top - pad, left + tw + pad, top + th + pad),
                           radius=18, fill=(0, 0, 0, 95))
    draw.text((left - bbox[0], top - bbox[1]), texto, font=fonte,
              fill=(255, 255, 255, 175), stroke_width=2, stroke_fill=(0, 0, 0, 150))
    img.save(path)
    return path


def make_placeholder_avatar(path, size=512):
    small = Image.new("RGB", (64, 64))
    px = small.load()
    for y in range(64):
        for x in range(64):
            t = (x + y) / 126
            px[x, y] = (int(255 * (1 - t) + 240 * t), int(120 * (1 - t) + 60 * t), int(60 * (1 - t) + 220 * t))
    img = small.resize((size, size), Image.LANCZOS)
    draw = ImageDraw.Draw(img)
    draw.text((size // 2, size // 2), "SE", font=_font(size // 2), fill=(255, 255, 255), anchor="mm")
    img.save(path)


EMOJI_FONT_FILE = r"C:\Windows\Fonts\seguiemj.ttf"
EMOJI_AVATAR_DIR = os.path.join("assets", "avatares")
EMOJI_AVATARS = {
    "alegre": ("😄", ((255, 215, 70), (255, 130, 40))),
    "triste": ("😢", ((130, 170, 230), (50, 70, 130))),
    "romantico": ("😍", ((255, 165, 205), (220, 70, 140))),
    "agitado": ("🤩", ((255, 95, 145), (120, 40, 220))),
    "festejo": ("🥳", ((255, 205, 60), (230, 60, 170))),
    "sensual": ("😏", ((185, 85, 65), (55, 15, 30))),
    "motivacional": ("💪", ((95, 225, 135), (20, 120, 90))),
    "infantil": ("🧸", ((255, 225, 165), (240, 140, 90))),
}


def make_emoji_avatar(path, emoji, bg=None, size=512):
    """Gera um avatar quadrado com emoji sobre fundo em gradiente."""
    c1, c2 = bg or ((255, 215, 70), (255, 130, 40))
    small = Image.new("RGB", (64, 64))
    px = small.load()
    for y in range(64):
        for x in range(64):
            t = (x + y) / 126
            px[x, y] = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
    img = small.resize((size, size), Image.LANCZOS)
    draw = ImageDraw.Draw(img)
    if os.path.exists(EMOJI_FONT_FILE):
        try:
            draw.text((size // 2, size // 2), emoji,
                      font=ImageFont.truetype(EMOJI_FONT_FILE, int(size * 0.6)),
                      anchor="mm", embedded_color=True)
            img.save(path)
            return path
        except Exception:
            pass
    r = size * 0.22
    cx = cy = size // 2
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 235, 90),
                 outline=(60, 40, 0), width=size // 40)
    er = size * 0.025
    for dx in (-size * 0.07, size * 0.07):
        draw.ellipse((cx + dx - er, cy - size * 0.07 - er, cx + dx + er, cy - size * 0.07 + er),
                     fill=(40, 30, 10))
    draw.arc((cx - size * 0.11, cy - size * 0.04, cx + size * 0.11, cy + size * 0.14),
             20, 160, fill=(40, 30, 10), width=size // 40)
    img.save(path)
    return path


def ensure_emoji_avatars(folder=EMOJI_AVATAR_DIR):
    """Cria (se faltar) os avatares de emoji e devolve {nome: caminho}."""
    os.makedirs(folder, exist_ok=True)
    out = {}
    for nome, (emoji, bg) in EMOJI_AVATARS.items():
        p = os.path.join(folder, f"{nome}.png")
        if not os.path.isfile(p):
            make_emoji_avatar(p, emoji, bg)
        out[nome] = p
    return out


def render(src, out, start=0.0, duration=10.0, **kw):
    render_clips([(src, start, duration)], out, **kw)


PLAN_KEYS = ("speed", "split", "cards", "color", "zoom", "frame", "text_style", "text_anim",
             "text_pos", "text_orient", "text_font", "text_color",
             "texture", "audio_style", "thumb", "avatar", "watermark")
PLAN_NULLABLE = ("cards", "color", "zoom", "frame", "texture", "audio_style", "thumb", "avatar",
                 "watermark")


def _unaccent(s):
    table = str.maketrans("áàãâäéèêëíìîïóòõôöúùûüçÁÀÃÂÄÉÈÊËÍÌÎÏÓÒÕÔÖÚÙÛÜÇ", 
                          "aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC")
    return s.translate(table)


_PLAN_OPTIONS = {
    "color": tuple(PRESETS),
    "zoom": ("in", "pan"),
    "frame": ("borda",),
    "text_style": TEXT_STYLES,
    "text_anim": TEXT_ANIMS,
    "text_pos": TEXT_POSITIONS,
    "text_orient": TEXT_ORIENTATIONS,
    "text_font": TEXT_FONTS,
    "text_color": TEXT_COLORS,
    "texture": ("grao", "luz"),
    "audio_style": tuple(AUDIO_STYLES),
}

# sinonimos comuns que a IA costuma inventar para os efeitos
_PLAN_ALIASES = {
    "color": {
        "vivo": "vivido", "vibrante": "vivido", "colorido": "vivido", "vivid": "vivido",
        "cinema": "filme", "film": "filme", "cinematico": "filme",
        "pb": "mono", "preto e branco": "mono", "pretoebranco": "mono", "bw": "mono",
        "monochrome": "mono", "monocromatico": "mono",
        "warm": "quente", "cold": "frio", "cool": "frio",
    },
    "zoom": {"zoom in": "in", "aumentar": "in", "panoramica": "pan"},
    "frame": {"border": "borda", "moldura": "borda", "com borda": "borda"},
    "text_style": {"normal": "padrao", "shadow": "sombra", "glow": "neon", "box": "caixa",
                   "outline": "contorno", "contorno_grosso": "contorno", "sombra_leve": "sombra",
                   "label": "caixa", "etiqueta": "caixa"},
    "text_anim": {"deslizar": "rolar", "deslizar_horizontal": "rolar", "aparecer": "surgir",
                  "rising": "subir", "cair": "descer", "descer_rolar": "descer", "rolagem": "rolar"},
    "text_font": {"impacto": "impact", "serif": "georgia", "serifada": "georgia",
                  "manuscrito": "segoe_script", "script": "segoe_script", "cursiva": "segoe_script",
                  "comic_sans": "comic", "mono": "consolas", "monoespaçada": "consolas",
                  "segmento": "segoe", "legivel": "segoe"},
    "text_color": {"white": "branco", "pink": "rosa", "gold": "dourado", "blue": "azul",
                   "red": "vermelho", "purple": "roxo", "green": "verde", "cyan": "ciano",
                   "yellow": "amarelo", "orange": "laranja", "escarlate": "vermelho",
                   "lilas": "roxo"},
    "text_pos": {"superior": "topo", "cima": "topo", "inferior": "base", "baixo": "base",
                 "meio": "centro", "topo_esquerda": "topo_esq", "topo_direita": "topo_dir",
                 "base_esquerda": "base_esq", "base_direita": "base_dir",
                 "esquerda": "esq", "direita": "dir"},
    "text_orient": {"deitado": "horizontal", "normal": "horizontal", "em_pe": "vertical",
                    "vertical_text": "vertical", "inclinado": "diagonal"},
    "texture": {"graos": "grao", "grain": "grao", "luzes": "luz", "light": "luz"},
}


def _sanitize_option(key, v):
    """Aceita valor valido, sinonimo conhecido ou o mais parecido; evita abortar o plano por typo da IA."""
    opts = _PLAN_OPTIONS[key]
    if v in opts:
        return v
    alias = _PLAN_ALIASES.get(key, {}).get(v)
    if alias in opts:
        return alias
    match = difflib.get_close_matches(v, opts, n=1, cutoff=0.55)
    if match:
        print(f"Aviso: {key}='{v}' desconhecido, usando '{match[0]}'")
        return match[0]
    fallback = {"text_style": "padrao", "text_anim": "fade", "text_font": "arial",
                "text_color": "branco"}.get(key)
    print(f"Aviso: {key}='{v}' desconhecido, ignorando")
    return fallback


def _norm_plan_value(key, v):
    if v is None:
        return None
    if key == "speed":
        if isinstance(v, str) and v.strip().lower() in ("sem", "sem slow", "no", "none", ""):
            return 1.0
        v = float(v)
        return 1.0 if v <= 0 else v
    if key in ("split", "cards"):
        if isinstance(v, str):
            return v.strip().lower() in ("true", "s", "sim", "1", "yes")
        return bool(v)
    if key == "watermark":
        texto = str(v).strip()
        return None if texto.lower() in ("", "nenhum", "nenhuma", "none", "null", "nao", "off") else texto
    v = _unaccent(str(v)).strip().lower()
    if key in ("color", "text_pos", "text_orient", "text_anim", "text_style", "text_font",
               "text_color") and v in ("", "auto", "contexto"):
        return "auto"
    if key in PLAN_NULLABLE and v in ("", "nenhum", "nenhuma", "none", "null", "original", "nao"):
        return None
    if key in _PLAN_OPTIONS:
        return _sanitize_option(key, v)
    return v


def _find_plan_source(name):
    raw = str(name or "").strip().strip('"')
    if not raw:
        raise ValueError("clipe do roteiro sem 'fonte'")
    cands = [raw, raw.replace("/", os.sep), os.path.join("videos", os.path.basename(raw))]
    for c in cands:
        if os.path.isfile(c):
            return c
    bn = os.path.basename(raw.replace("/", os.sep))
    for folder in ("videos", "trechos", "."):
        if not os.path.isdir(folder):
            continue
        for root, _, files in os.walk(folder):
            if bn in files:
                return os.path.join(root, bn)
    raise ValueError(f"arquivo do roteiro nao encontrado: {name}")


def ajustar_janela_clipe(inicio, fim, duracao, minimo=0.2):
    """Ajusta [inicio, fim] para caber dentro de [0, duracao] mantendo o tamanho pedido.

    Usado nos roteiros da IA, que as vezes mandam um inicio/fim na borda ou
    alem da duracao do video (ex.: inicio=10 num video de 10s).
    """
    dur = float(duracao or 0)
    if dur <= 0:
        raise ValueError("video com duracao invalida")
    ini = float(inicio or 0)
    fim = float(fim) if fim is not None else dur
    ini_c = max(0.0, min(ini, dur))
    fim_c = max(0.0, min(fim, dur))
    if fim_c - ini_c >= minimo:
        return round(ini_c, 3), round(fim_c, 3)
    # janela vazia, cortada na borda ou fora da duracao: encaixa o tamanho pedido no video
    length = fim - ini
    if length < minimo:
        length = 5.0
    length = min(length, dur)
    start = max(0.0, min(ini_c, dur - length))
    end = min(dur, start + length)
    if end - start < minimo:
        raise ValueError(f"video curto demais para um trecho ({dur:.1f}s)")
    return round(start, 3), round(end, 3)


def _frases_da_fonte(src):
    """Lista de frases (inicio, fim) da letra no tempo da fonte.

    - trecho mp4 (letra gravada): a frase e o trecho inteiro (0..duracao).
    - video com letra (.lrc ligado por trechos/*.json ou meta/lyrics): cada verso
      vira uma frase; o recorte pode juntar versos para completar a mensagem.
    """
    caminho = str(src).replace("\\", "/")
    if "trechos" in caminho.split("/"):
        try:
            dur = probe_duration(src)
            return [(0.0, dur)] if dur > 0 else []
        except Exception:
            return []
    lrc_paths = []
    if os.path.isdir("trechos"):
        for root, _, files in os.walk("trechos"):
            for f in files:
                if not f.endswith(".json"):
                    continue
                try:
                    with open(os.path.join(root, f), encoding="utf-8") as fp:
                        j = json.load(fp)
                    lrc = j.get("lrc")
                    if (lrc and os.path.isfile(lrc)
                            and os.path.basename(str(j.get("video") or "")) == os.path.basename(src)):
                        lrc_paths.append(lrc)
                except Exception:
                    pass
    if not lrc_paths:
        from . import lyrics as lyr
        stem = os.path.splitext(os.path.basename(src))[0]
        lyr_dir = os.path.join("meta", "lyrics")
        if os.path.isdir(lyr_dir):
            for f in sorted(os.listdir(lyr_dir)):
                if f.endswith(".lrc") and lyr.titulos_batem(stem, f):
                    lrc_paths.append(os.path.join(lyr_dir, f))
    if not lrc_paths:
        return []
    try:
        from .trechos import parse_lrc
        entries = parse_lrc(lrc_paths[0])
    except Exception:
        return []
    frases = []
    for i, (t, _txt) in enumerate(entries):
        nxt = entries[i + 1][0] if i + 1 < len(entries) else t + 4.0
        fim = min(nxt, t + 8.0)
        if fim - t >= 0.5:
            frases.append((t, fim))
    return frases


def _encaixar_com_frases(ini, fim, dur, frases, min_len, max_len, alvo):
    """Escolhe inicio/fim em fronteiras de versos para o cantor completar a mensagem."""
    if not frases:
        return None
    inicios = sorted({max(0.0, f[0]) for f in frases})
    finais = sorted({min(dur, f[1]) for f in frases if f[1] > 0})
    if not inicios or not finais:
        return None

    def perto(a, b):
        return abs(a - b) <= 0.8

    if min_len - 0.01 <= (fim - ini) <= max_len + 0.01:
        if any(perto(ini, s) for s in inicios) and any(perto(fim, e) for e in finais):
            return ini, fim
    start = min(inicios, key=lambda s: abs(s - ini))
    candidatos = [e for e in finais if min_len - 0.01 <= (e - start) <= max_len + 0.01]
    if candidatos:
        end = min(candidatos, key=lambda e: abs((e - start) - alvo))
        return start, end
    end = min(dur, start + alvo)
    if end - start < min_len:
        start = max(0.0, end - min_len)
    return start, end


def duracao_pedida(texto):
    """Extrai uma duracao total pedida em texto ('120 segundos', '2 minutos', '1:30')."""
    t = str(texto or "").lower()
    total = 0.0
    m = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:min|minutos?)\b", t)
    if m:
        total += float(m.group(1).replace(",", ".")) * 60
    m = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:seg|segundos?|s)\b", t)
    if m:
        total += float(m.group(1).replace(",", "."))
    if not total:
        m = re.search(r"\b(\d{1,2}):(\d{2})\b", t)
        if m:
            total = int(m.group(1)) * 60 + int(m.group(2))
    return total or None


def ajustar_plano_por_contexto(plan, contexto=""):
    """Ajusta duracao/quantidade dos clipes do roteiro conforme o tema.

    Temas romanticos/tristes duram de 5 a 15s conforme a frase da letra: o
    recorte e encaixado em versos completos para o cantor transmitir a mensagem.
    Se o pedido citar duracao total (ex.: 120 segundos), mantem clipes suficientes
    para chegar perto dela. Agitados/festejo ficam mais curtos.
    """
    from . import tags
    grupos = tags.detectar_pedido((contexto or "") + " " + " ".join(plan.get("ambientacao") or []))
    slow = bool(grupos & {"romantico", "triste"})
    energetic = bool(grupos & {"festejo", "sensual"})
    if slow:
        min_len, max_len, max_clipes = 5.0, 15.0, 4
    elif energetic:
        min_len, max_len, max_clipes = 2.5, 6.0, 6
    else:
        min_len, max_len, max_clipes = 4.0, 12.0, 6
    alvo_total = plan.get("duracao_s") or duracao_pedida(contexto)
    if alvo_total:
        alvo_total = float(alvo_total)
        plan["duracao_s"] = alvo_total
        max_clipes = max(max_clipes, math.ceil(alvo_total / max_len))
    clipes = plan.get("clipes") or []
    if len(clipes) > max_clipes:
        print(f"Aviso: roteiro reduzido de {len(clipes)} para {max_clipes} clipes ({contexto or 'tema'})")
        plan["clipes"] = clipes[:max_clipes]
        clipes = plan["clipes"]
    alterou = False
    for i, c in enumerate(clipes):
        try:
            ini = float(c.get("inicio", 0) or 0)
            fim = float(c.get("fim", 0) or 0)
        except (TypeError, ValueError):
            continue
        atual = fim - ini
        src = None
        dur = None
        try:
            src = _find_plan_source(c.get("fonte") or c.get("video") or c.get("arquivo") or "")
            dur = probe_duration(src)
        except Exception:
            src = None
        novo_ini, novo_fim = ini, fim
        if slow:
            alvo = 9.0 if i % 2 == 0 else 12.0
            encaixe = None
            if src:
                encaixe = _encaixar_com_frases(ini, fim, dur or max(fim, max_len),
                                               _frases_da_fonte(src), min_len, max_len, alvo)
            if encaixe:
                novo_ini, novo_fim = encaixe
            elif atual < 6.5:  # sem letra: evita clipes curtos e iguais demais
                novo_fim = ini + alvo
                if dur:
                    novo_ini, novo_fim = ajustar_janela_clipe(ini, novo_fim, dur)
            elif atual > max_len + 0.01:
                novo_fim = ini + max_len
                if dur:
                    novo_ini, novo_fim = ajustar_janela_clipe(novo_ini, novo_fim, dur)
        else:
            alvo = min(max_len, min_len + (i % 2) * 1.0)
            if atual < alvo - 0.01:
                novo_fim = ini + alvo
                if dur:
                    novo_ini, novo_fim = ajustar_janela_clipe(ini, novo_fim, dur)
            elif energetic and atual > max_len + 0.01:
                novo_fim = ini + max_len
                if dur:
                    novo_ini, novo_fim = ajustar_janela_clipe(novo_ini, novo_fim, dur)
        if abs(novo_ini - ini) > 0.01 or abs(novo_fim - fim) > 0.01:
            c["inicio"], c["fim"] = round(novo_ini, 2), round(novo_fim, 2)
            alterou = True
    if alvo_total and clipes:
        soma = sum(float(c.get("fim", 0)) - float(c.get("inicio", 0)) for c in clipes)
        guard = 0
        while soma < alvo_total - 0.5 and guard < 60:
            progresso = False
            for c in clipes:
                if soma >= alvo_total - 0.5:
                    break
                try:
                    ini = float(c.get("inicio", 0))
                    fim = float(c.get("fim", 0))
                except (TypeError, ValueError):
                    continue
                if fim - ini >= max_len - 0.05:
                    continue
                passo = min(1.0, alvo_total - soma, max_len - (fim - ini))
                novo_fim = fim + passo
                dur = None
                try:
                    dur = probe_duration(_find_plan_source(
                        c.get("fonte") or c.get("video") or c.get("arquivo") or ""))
                except Exception:
                    dur = None
                if dur:
                    novo_fim = min(novo_fim, dur)
                if novo_fim - fim > 0.01:
                    c["fim"] = round(novo_fim, 2)
                    soma += c["fim"] - fim
                    progresso = True
                    alterou = True
            if not progresso:
                break
            guard += 1
    if alterou:
        print(f"Aviso: duracoes dos clipes ajustadas para o tema ({contexto or 'padrao'})")
    return plan


def _compor_fundo(src, start, length, fundo_path, fundo_inicio, out):
    """Junta o video/imagem de fundo (B-roll) com o audio do clipe principal."""
    if not os.path.isfile(fundo_path):
        raise ValueError(f"cena de fundo nao encontrada: {fundo_path}")
    ext = os.path.splitext(fundo_path)[1].lower()
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        inp_fundo = ["-loop", "1", "-framerate", "30", "-t", f"{length:.3f}", "-i", fundo_path]
    else:
        inp_fundo = ["-stream_loop", "-1", "-ss", f"{float(fundo_inicio or 0):.3f}",
                     "-t", f"{length:.3f}", "-i", fundo_path]
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           *inp_fundo,
           "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", src,
           "-filter_complex",
           "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
           "crop=1080:1920,fps=30,format=yuv420p[v]",
           "-map", "[v]", "-map", "1:a:0?",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-c:a", "aac", "-b:a", "160k", "-shortest", out]
    from .winutil import run as run_hidden
    run_hidden(cmd, check=True)
    return out


def render_plan(plan, out=None, out_dir=os.path.join("out", "menu")):
    """Executa um roteiro (plano JSON do agente de IA): cada clipe com seus efeitos
    e texto, depois mixa tudo com crossfade."""
    clipes = plan.get("clipes") or []
    if not clipes:
        raise ValueError("roteiro sem 'clipes'")
    ajustar_plano_por_contexto(plan, " ".join(plan.get("ambientacao") or []))
    fade = float(plan.get("fade", 0.5) or 0.0)
    base_raw = plan.get("base") or {}
    base = {}
    for k in PLAN_KEYS:
        if k in base_raw:
            val = _norm_plan_value(k, base_raw[k])
            if val is not None or k in PLAN_NULLABLE:
                base[k] = val
    with tempfile.TemporaryDirectory() as td:
        parts = []
        for i, c in enumerate(clipes, 1):
            src = _find_plan_source(c.get("fonte") or c.get("video") or c.get("arquivo") or "")
            dur = probe_duration(src)
            ini_raw = float(c.get("inicio", 0) or 0)
            fim_raw = float(c.get("fim", dur) or dur)
            start, end = ajustar_janela_clipe(ini_raw, fim_raw, dur)
            if abs(start - ini_raw) > 0.01 or abs(end - min(fim_raw, dur)) > 0.01:
                print(f"Aviso: clipe {i} ({os.path.basename(src)}) ajustado de "
                      f"{ini_raw:g}-{fim_raw:g}s para {start:g}-{end:g}s (video tem {dur:.1f}s)")
            length = end - start
            rec = dict(base)
            ef = c.get("efeitos") or c.get("efeitos_visuais") or {}
            for k, v in ef.items():
                if k in PLAN_KEYS:
                    val = _norm_plan_value(k, v)
                    if val is not None or k in PLAN_NULLABLE:
                        rec[k] = val
            text = _limpar_texto(c.get("texto") if c.get("texto") is not None else c.get("text"))
            fundo_raw = c.get("fundo") or c.get("broll") or c.get("background")
            fundo_path = None
            if fundo_raw:
                try:
                    fundo_path = _find_plan_source(fundo_raw)
                except Exception as e:
                    print(f"Aviso: cena {i}: fundo ignorado ({e})")
            contexto = (str(plan.get("titulo") or "") + " "
                        + " ".join(plan.get("ambientacao") or []) + " "
                        + contexto_dos_arquivos([src] + ([fundo_path] if fundo_path else [])))
            mood = detectar_mood_visual(contexto)
            if mood:
                rec["color"] = sugerir_cor(contexto, i - 1)
                if rec.get("avatar") in (None, "", "auto"):
                    rec["avatar"] = ensure_emoji_avatars().get(mood)
            rec.setdefault("color", "auto")
            resolver_texto_efeito(rec, contexto, tem_letra="trechos" in src.replace("\\", "/"),
                                  variacao=i - 1)
            part = os.path.join(td, f"part{i}.mp4")
            if fundo_path:
                fundo_ini = c.get("fundo_inicio", c.get("broll_inicio", 0)) or 0
                base_video = os.path.join(td, f"broll{i}.mp4")
                _compor_fundo(src, start, length, fundo_path, fundo_ini, base_video)
                render_clips([(base_video, 0.0, length)], part, text=text, **rec)
            else:
                render_clips([(src, start, length)], part, text=text, **rec)
            parts.append((part, 0.0, probe_duration(part)))
        if out is None:
            from .naming import proximo_nome
            raiz = "out" if os.path.abspath(out_dir).lower().startswith(os.path.abspath("out").lower()) else out_dir
            out = proximo_nome("OUT", plan.get("titulo") or "roteiro", out_dir, ".mp4", raiz=raiz)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        render_clips(parts, out, fade=fade)
    return out


def _cards_filters(j, total_j, speed):
    """Branches FFmpeg da abertura 'cartas': 3 tiras verticais do quadro wide,
    distribuidas da esquerda para a direita com flip horizontal em sequencia."""
    base_t = 2.7
    t_abertura = min(base_t, max(0.5, total_j - 0.3))
    if total_j <= 0.6:
        t_abertura = total_j * 0.5
    t_abertura = max(0.1, min(t_abertura, total_j))
    q = t_abertura / base_t
    cw, ch, y = 520, 924, 498
    linhas = [
        f"[card{j}]setpts=(PTS-STARTPTS)/{speed},"
        f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
        f"split=3[c0{j}][c1{j}][c2{j}]"
    ]
    starts_flip = (1.35, 1.65, 1.95)
    fd = 0.40 * q
    for k in range(3):
        fs = starts_flip[k] * q
        w_expr = (f"if(between(t,{fs:.3f},{fs + fd:.3f}),"
                  f"max(2,{cw}*abs(cos(PI*(t-{fs:.3f})/{fd:.3f}))),{cw})")
        linhas.append(
            f"[c{k}{j}]crop=640:1080:{k * 640}:0,"
            f"scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch},"
            f"scale=w='{w_expr}':h={ch}:eval=frame[cardk{k}{j}]"
        )
    linhas.append(
        f"[bg{j}]setpts=(PTS-STARTPTS)/{speed},"
        f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        f"eq=brightness=-0.6:saturation=0.35,boxblur=25:2,format=rgba[cardbg{j}]"
    )
    starts_deal = (0.0, 0.25, 0.50)
    cxs = (280, 540, 800)
    prev = f"cardbg{j}"
    for k in range(3):
        t0 = starts_deal[k] * q
        d = 0.35 * q
        cx = cxs[k]
        xexpr = (f"'{cx}-overlay_w/2-{cx + 260}*"
                 f"pow(1-clip((t-{t0:.3f})/{d:.3f},0,1),2)'")
        out = f"cardov{k}{j}"
        linhas.append(f"[{prev}][cardk{k}{j}]overlay=x={xexpr}:y={y}:format=auto[{out}]")
        prev = out
    linhas.append(
        f"[{prev}]trim=start=0:end={t_abertura:.3f},setpts=PTS-STARTPTS,"
        f"fps=30,format=yuv420p[cardsT{j}]"
    )
    return linhas, t_abertura


def render_clips(clips, out, speed=1.0, split=False, cards=False, color=None, text=None, avatar=None,
                 zoom=None, frame=None, text_style="padrao", texture=None, thumb=None,
                 texts=None, text_anim="fade", text_pos="base", text_orient="horizontal",
                 text_font="arial", text_color="branco",
                 audio_style=None, fade=0.0, fade_out=None, cycle=None, watermark=None,
                 cycle_every=15.0, cycle_fade=0.5, crf=21, maxrate="6M", bufsize="12M"):
    if color == "auto":
        color = None
    if color and color not in PRESETS:
        raise ValueError(f"filtro desconhecido: {color} (use {list(PRESETS)})")
    if zoom not in (None, "in", "pan"):
        raise ValueError("zoom deve ser None, 'in' ou 'pan'")
    if frame not in (None, "borda"):
        raise ValueError("moldura deve ser None ou 'borda'")
    if text_style in (None, "auto"):
        text_style = "padrao"
    if text_font in (None, "auto"):
        text_font = "arial"
    if text_color in (None, "auto"):
        text_color = "branco"
    if text_style not in TEXT_STYLES:
        raise ValueError(f"estilo de texto desconhecido: {text_style} (use {TEXT_STYLES})")
    if text_font not in TEXT_FONTS:
        raise ValueError(f"fonte de texto desconhecida: {text_font} (use {TEXT_FONTS})")
    if text_color not in TEXT_COLORS:
        raise ValueError(f"cor de texto desconhecida: {text_color} (use {TEXT_COLORS})")
    if texture not in (None, "grao", "luz"):
        raise ValueError("textura deve ser None, 'grao' ou 'luz'")
    if text_anim in (None, "auto"):
        text_anim = "surgir"
    if text_anim == "slide":
        text_anim = "subir"
    if text_anim not in TEXT_ANIMS:
        raise ValueError(f"text_anim deve ser um de {TEXT_ANIMS}")
    text = _limpar_texto(text)
    if text_pos in (None, "auto"):
        text_pos = "topo" if texts else "base"
    if text_pos not in TEXT_POSITIONS:
        raise ValueError(f"text_pos deve ser um de {TEXT_POSITIONS}")
    if text_orient in (None, "auto"):
        text_orient = "horizontal"
    if text_orient not in TEXT_ORIENTATIONS:
        raise ValueError(f"text_orient deve ser um de {TEXT_ORIENTATIONS}")
    if audio_style and audio_style not in AUDIO_STYLES:
        raise ValueError(f"estilo de audio desconhecido: {audio_style} (use {list(AUDIO_STYLES)})")
    segs = []
    for src, start, dur in clips:
        src_dur = probe_duration(src)
        start = max(0.0, min(float(start), src_dur))
        d = min(float(dur), max(src_dur - start, 0.0))
        if d <= 0:
            raise ValueError(f"trecho vazio em {src}: inicio {start:.1f}s, video tem {src_dur:.1f}s")
        segs.append((src, start, d))

    n = len(segs)
    audios = [_tem_audio(src) for src, _, _ in segs]
    totals = [d / speed for _, _, d in segs]
    if n > 1:
        fade = min(float(fade) or 0.5, min(totals) * 0.8)
    else:
        fade = max(0.0, float(fade))
    total = sum(totals) - fade * (n - 1)
    use_cycle = bool(cycle) and total > float(cycle_every)

    inputs = []
    for src, start, d in segs:
        inputs += ["-ss", f"{start:.3f}", "-t", f"{d:.3f}", "-i", src]
    fc = []

    with tempfile.TemporaryDirectory() as td:
        idx = n
        text_idx = avatar_idx = tex_idx = thumb_idx = watermark_idx = None
        text_xy = None
        text_w = text_h = 0
        timed = []
        if texts:
            for k, (st, en, txt) in enumerate(texts):
                tp = os.path.join(td, f"text{k}.png")
                make_text_png(tp, txt, style=text_style, font=text_font, color=text_color)
                inputs += ["-loop", "1", "-framerate", "30", "-t", f"{total:.3f}", "-i", tp]
                timed.append((idx, float(st), float(en)))
                idx += 1
        elif text:
            tp = os.path.join(td, "text.png")
            text_w, text_h = make_text_overlay_png(tp, text, style=text_style, orientation=text_orient,
                                                   font=text_font, color=text_color)
            text_xy = text_overlay_xy(text_pos, text_w, text_h)
            inputs += ["-loop", "1", "-framerate", "30", "-t", f"{total:.3f}", "-i", tp]
            text_idx, idx = idx, idx + 1
        if avatar:
            ap = os.path.join(td, "avatar.png")
            make_avatar_png(avatar, ap)
            inputs += ["-loop", "1", "-framerate", "30", "-t", f"{total:.3f}", "-i", ap]
            avatar_idx, idx = idx, idx + 1
        if texture == "luz":
            lp = os.path.join(td, "luz.png")
            make_light_png(lp)
            inputs += ["-loop", "1", "-framerate", "30", "-t", f"{total:.3f}", "-i", lp]
            tex_idx, idx = idx, idx + 1
        if thumb:
            thp = os.path.join(td, "thumb.png")
            make_thumb_png(thumb, thp, width=THUMB_SIZE[0])
            inputs += ["-loop", "1", "-framerate", "30", "-t", f"{total:.3f}", "-i", thp]
            thumb_idx, idx = idx, idx + 1
        if watermark and str(watermark).strip():
            wmp = os.path.join(td, "watermark.png")
            make_watermark_png(wmp, watermark)
            inputs += ["-loop", "1", "-framerate", "30", "-t", f"{total:.3f}", "-i", wmp]
            watermark_idx, idx = idx, idx + 1

        use_cards = bool(cards) and not use_cycle
        vouts = []
        for j in range(n):
            src_v = f"[{j}:v]"
            if use_cards:
                fc.append(f"[{j}:v]split=3[src{j}][card{j}][bg{j}]")
                src_v = f"[src{j}]"
            if split:
                fc.append(f"{src_v}split=2[s{j}a][s{j}b]")
                fc.append(f"[s{j}a]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[c{j}a]")
                fc.append(f"[s{j}b]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[c{j}b]")
                fc.append(f"[c{j}a][c{j}b]vstack[base{j}]")
            else:
                fc.append(f"{src_v}scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920[base{j}]")
            parts = [f"setpts=(PTS-STARTPTS)/{speed}"]
            if color and not use_cycle:
                parts.append(PRESETS[color])
            # zoompan do ffmpeg estoura a memoria em maquina apertada; crop+scale faz zoom fixo/pan barato
            if not use_cycle and zoom == "in":
                parts.append("crop=940:1670:70:125,scale=1080:1920:flags=lanczos")
            elif not use_cycle and zoom == "pan":
                parts.append(
                    f"crop=940:1670:y=125:x='(iw-ow)*t/{totals[j]:.3f}',scale=1080:1920:flags=lanczos"
                )
            if not use_cycle and frame == "borda":
                parts.append("scale=1000:1820:flags=lanczos,pad=1080:1920:40:50:white")
            if not use_cycle and texture == "grao":
                parts.append("noise=alls=10:allf=t")
            parts += ["fps=30", "format=yuv420p"]
            fc.append(f"[base{j}]" + ",".join(parts) + f"[v{j}]")
            if use_cards:
                cards_lines, t_ab = _cards_filters(j, totals[j], speed)
                fc.extend(cards_lines)
                fc.append(f"[v{j}]trim=start={t_ab:.3f},setpts=PTS-STARTPTS[tail{j}]")
                fc.append(f"[cardsT{j}][tail{j}]concat=n=2:v=1:a=0[vcards{j}]")
                vouts.append(f"vcards{j}")
            else:
                vouts.append(f"v{j}")
            if audios[j]:
                afilt = f"atempo={speed}"
                if audio_style:
                    afilt += "," + AUDIO_STYLES[audio_style]
                fc.append(f"[{j}:a]{afilt},asetpts=PTS-STARTPTS[a{j}]")
            else:
                # video sem audio: gera silencio na mesma duracao para nao quebrar o mix
                d_src = segs[j][2]
                afilt = (f"anullsrc=r=44100:cl=stereo,atrim=end={d_src:.3f},"
                         f"asetpts=PTS-STARTPTS,atempo={speed}")
                if audio_style:
                    afilt += "," + AUDIO_STYLES[audio_style]
                fc.append(f"{afilt}[a{j}]")

        cur, acur = vouts[0], "a0"
        if n > 1:
            offset = totals[0] - fade
            for j in range(1, n):
                fc.append(f"[{cur}][{vouts[j]}]xfade=transition=fade:duration={fade:.3f}:offset={offset:.3f}[x{j}]")
                cur = f"x{j}"
                offset += totals[j] - fade
                fc.append(f"[{acur}][a{j}]acrossfade=d={fade:.3f}[ax{j}]")
                acur = f"ax{j}"

        if use_cycle:
            D = float(cycle_every)
            m = max(2, math.ceil(total / D))
            F = min(float(cycle_fade), D / 3, (total - (m - 1) * D) * 0.9)
            F = max(F, 0.05)
            fc.append(f"[{cur}]split={m}" + "".join(f"[cy{i}in]" for i in range(m)))
            for i in range(m):
                var = cycle[i % len(cycle)]
                st = i * D
                en = total if i == m - 1 else min((i + 1) * D + F, total)
                parts = [f"trim=start={st:.3f}:end={en:.3f}", "setpts=PTS-STARTPTS"]
                c = var.get("color")
                if c:
                    if c not in PRESETS:
                        raise ValueError(f"filtro desconhecido no ciclo: {c}")
                    parts.append(PRESETS[c])
                if var.get("zoom") == "in":
                    parts.append("crop=940:1670:70:125,scale=1080:1920:flags=lanczos")
                elif var.get("zoom") == "pan":
                    parts.append(
                        f"crop=940:1670:y=125:x='(iw-ow)*t/{en - st:.3f}',scale=1080:1920:flags=lanczos"
                    )
                if var.get("frame") == "borda":
                    parts.append("scale=1000:1820:flags=lanczos,pad=1080:1920:40:50:white")
                if var.get("texture") == "grao":
                    parts.append("noise=alls=10:allf=t")
                parts += ["fps=30", "format=yuv420p"]
                fc.append(f"[cy{i}in]" + ",".join(parts) + f"[cy{i}]")
            cur = "cy0"
            for i in range(1, m):
                fc.append(
                    f"[{cur}][cy{i}]xfade=transition=fade:duration={F:.3f}:offset={i * D:.3f}[cx{i}]"
                )
                cur = f"cx{i}"

        fin_entrada = min(fade, total / 2) if fade > 0 and n == 1 else 0.0
        if fin_entrada > 0:
            fc.append(f"[{cur}]fade=t=in:st=0:d={fin_entrada:.3f}[fv]")
            cur = "fv"
            fc.append(f"[{acur}]afade=t=in:st=0:d={fin_entrada:.3f}[fa]")
            acur = "fa"

        if tex_idx is not None:
            fc.append(f"[{tex_idx}:v]format=rgba[txr]")
            fc.append(f"[{cur}][txr]overlay=0:0:format=auto[vx]")
            cur = "vx"
        if thumb_idx is not None:
            tw, th = THUMB_SIZE
            tx, ty = THUMB_POS
            fc.append(f"[{thumb_idx}:v]format=rgba[thp]")
            fc.append(
                f"[{cur}][thp]overlay=x='{-tw}+({tw + tx})*(1-pow(1-min(t/0.55,1),2))'"
                f":y={ty}:format=auto[vth]"
            )
            cur = "vth"
        if timed:
            for k, (ti, st, en) in enumerate(timed):
                st_c = max(0.0, min(st, total))
                en_c = max(st_c + 0.1, min(en, total))
                d_in = min(0.25, (en_c - st_c) / 3)
                d_out = min(0.5, (en_c - st_c) / 2)
                fc.append(
                    f"[{ti}:v]format=rgba,"
                    f"fade=t=in:st={st_c:.3f}:d={d_in:.3f}:alpha=1,"
                    f"fade=t=out:st={en_c - d_out:.3f}:d={d_out:.3f}:alpha=1[txl{k}]"
                )
                fc.append(
                    f"[{cur}][txl{k}]overlay=0:0:format=auto"
                    f":enable='between(t,{st_c:.3f},{en_c:.3f})'[vtl{k}]"
                )
                cur = f"vtl{k}"
        elif text_idx is not None:
            d_fade = min(0.4, max(total / 3, 0.05))
            fo = max(total - d_fade, 0.0)
            fc.append(
                f"[{text_idx}:v]format=rgba,"
                f"fade=t=in:st=0:d={d_fade:.3f}:alpha=1,"
                f"fade=t=out:st={fo:.3f}:d={d_fade:.3f}:alpha=1[tx]"
            )
            tx, ty = text_xy
            xexpr, yexpr = _text_anim_expr(text_anim, tx, ty, text_w, text_h, pos=text_pos)
            fc.append(f"[{cur}][tx]overlay=x='{xexpr}':y='{yexpr}':format=auto[vt]")
            cur = "vt"
        if avatar_idx is not None:
            x, y = AVATAR_POS
            fc.append(f"[{avatar_idx}:v]format=rgba[av]")
            fc.append(f"[{cur}][av]overlay={x}:{y}[va]")
            cur = "va"
        if watermark_idx is not None:
            fc.append(f"[{watermark_idx}:v]format=rgba[wm]")
            fc.append(f"[{cur}][wm]overlay=0:0:format=auto[vwm]")
            cur = "vwm"

        fade_saida = fade if fade_out is None else fade_out
        if fade_saida and float(fade_saida) > 0:
            # fade out final suave no video inteiro (inclui overlays/legendas) e no audio
            fin = min(float(fade_saida), total / 2)
            fc.append(f"[{cur}]fade=t=out:st={total - fin:.3f}:d={fin:.3f}[fout]")
            cur = "fout"
            fc.append(f"[{acur}]afade=t=out:st={total - fin:.3f}:d={fin:.3f}[faout]")
            acur = "faout"

        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            *inputs,
            "-filter_complex", ";".join(fc),
            "-map", f"[{cur}]", "-map", f"[{acur}]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            # grão/ruído no veryfast estourava o bitrate (250MB/min); VBV segura em ~6 Mbps
            *(["-maxrate", maxrate, "-bufsize", bufsize] if maxrate else []),
            "-c:a", "aac", "-b:a", "128k",
            "-t", f"{total:.3f}", "-movflags", "+faststart",
            out,
        ]
        from .winutil import run as run_hidden
        run_hidden(cmd, check=True)
    print(f"  -> {out} ({total:.1f}s)")