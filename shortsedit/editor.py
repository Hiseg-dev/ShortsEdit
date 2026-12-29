import math
import os
import subprocess
import tempfile
import time

from PIL import Image, ImageDraw, ImageFilter, ImageFont

TEXT_STYLES = ("padrao", "sombra", "neon", "caixa")

PRESETS = {
    "vivido": "eq=contrast=1.12:saturation=1.35:brightness=0.02",
    "filme": "curves=preset=medium_contrast,eq=saturation=0.9,vignette=PI/5",
    "mono": "hue=s=0,eq=contrast=1.15",
    "quente": "colorbalance=rs=0.08:gs=0.02:bs=-0.08,eq=saturation=1.1",
    "frio": "colorbalance=rs=-0.06:bs=0.08,eq=saturation=1.05",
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
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        text=True,
    )
    return float(out.strip())


def _font(size):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_text_png(path, text, style="padrao", width=1080, height=1920, size=64, y_center=1400):
    if style not in TEXT_STYLES:
        raise ValueError(f"estilo de texto desconhecido: {style} (use {TEXT_STYLES})")
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    probe = ImageDraw.Draw(img)
    font = _font(size)
    max_w = width - 160
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            cand = (cur + " " + word).strip()
            if probe.textlength(cand, font=font) <= max_w or not cur:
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
        wmax = max(probe.textlength(line, font=font) for line in lines)
        top = start_y - step // 2 - 12
        bottom = start_y + step * len(lines) - step // 2 + 12
        box = (width // 2 - wmax / 2 - 28, top, width // 2 + wmax / 2 + 28, bottom)
        probe.rounded_rectangle(box, radius=26, fill=(0, 0, 0, 160))
    elif style == "neon":
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for pos, line in zip(positions, lines):
            gd.text(pos, line, font=font, fill=(0, 230, 255, 255), anchor="mm")
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(16)))

    draw = ImageDraw.Draw(img)
    for pos, line in zip(positions, lines):
        if style == "padrao":
            draw.text(pos, line, font=font, fill=(255, 255, 255, 255),
                      stroke_width=5, stroke_fill=(0, 0, 0, 255), anchor="mm")
        elif style == "sombra":
            draw.text((pos[0] + 6, pos[1] + 8), line, font=font, fill=(0, 0, 0, 170), anchor="mm")
            draw.text(pos, line, font=font, fill=(255, 255, 255, 255), anchor="mm")
        elif style == "neon":
            draw.text(pos, line, font=font, fill=(255, 255, 255, 255),
                      stroke_width=2, stroke_fill=(0, 200, 230, 255), anchor="mm")
        else:
            draw.text(pos, line, font=font, fill=(255, 255, 255, 255), anchor="mm")
    img.save(path)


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


def render(src, out, start=0.0, duration=10.0, **kw):
    render_clips([(src, start, duration)], out, **kw)


PLAN_KEYS = ("speed", "split", "color", "zoom", "frame", "text_style", "text_anim",
             "texture", "audio_style", "thumb", "avatar")
PLAN_NULLABLE = ("color", "zoom", "frame", "texture", "audio_style", "thumb", "avatar")


def _unaccent(s):
    table = str.maketrans("áàãâäéèêëíìîïóòõôöúùûüçÁÀÃÂÄÉÈÊËÍÌÎÏÓÒÕÔÖÚÙÛÜÇ", 
                          "aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC")
    return s.translate(table)


def _norm_plan_value(key, v):
    if v is None:
        return None
    if key == "speed":
        if isinstance(v, str) and v.strip().lower() in ("sem", "sem slow", "no", "none", ""):
            return 1.0
        v = float(v)
        return 1.0 if v <= 0 else v
    if key == "split":
        if isinstance(v, str):
            return v.strip().lower() in ("true", "s", "sim", "1", "yes")
        return bool(v)
    v = _unaccent(str(v)).strip().lower()
    if key in PLAN_NULLABLE and v in ("", "nenhum", "nenhuma", "none", "null", "original", "nao"):
        return None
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


def render_plan(plan, out=None, out_dir=os.path.join("out", "menu")):
    """Executa um roteiro (plano JSON do agente de IA): cada clipe com seus efeitos
    e texto, depois mixa tudo com crossfade."""
    clipes = plan.get("clipes") or []
    if not clipes:
        raise ValueError("roteiro sem 'clipes'")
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
            start = max(0.0, min(float(c.get("inicio", 0) or 0), dur))
            end = min(float(c.get("fim", dur) or dur), dur)
            length = max(end - start, 0.2)
            rec = dict(base)
            ef = c.get("efeitos") or c.get("efeitos_visuais") or {}
            for k, v in ef.items():
                if k in PLAN_KEYS:
                    val = _norm_plan_value(k, v)
                    if val is not None or k in PLAN_NULLABLE:
                        rec[k] = val
            text = c.get("texto") or c.get("text") or None
            if text is not None:
                text = str(text).strip() or None
            part = os.path.join(td, f"part{i}.mp4")
            render_clips([(src, start, length)], part, text=text, **rec)
            parts.append((part, 0.0, probe_duration(part)))
        if out is None:
            title = "".join(ch if ch.isalnum() else "_" for ch in str(plan.get("titulo") or "roteiro"))[:30].strip("_") or "roteiro"
            out = os.path.join(out_dir, f"{title}_{time.strftime('%Y%m%d_%H%M%S')}.mp4")
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        render_clips(parts, out, fade=fade)
    return out


def render_clips(clips, out, speed=1.0, split=False, color=None, text=None, avatar=None,
                 zoom=None, frame=None, text_style="padrao", texture=None, thumb=None,
                 texts=None, text_anim="fade", audio_style=None, fade=0.0, cycle=None,
                 cycle_every=15.0, cycle_fade=0.5, crf=21, maxrate="6M", bufsize="12M"):
    if color and color not in PRESETS:
        raise ValueError(f"filtro desconhecido: {color} (use {list(PRESETS)})")
    if zoom not in (None, "in", "pan"):
        raise ValueError("zoom deve ser None, 'in' ou 'pan'")
    if frame not in (None, "borda"):
        raise ValueError("moldura deve ser None ou 'borda'")
    if text_style not in TEXT_STYLES:
        raise ValueError(f"estilo de texto desconhecido: {text_style} (use {TEXT_STYLES})")
    if texture not in (None, "grao", "luz"):
        raise ValueError("textura deve ser None, 'grao' ou 'luz'")
    if text_anim not in ("fade", "slide"):
        raise ValueError("text_anim deve ser 'fade' ou 'slide'")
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
        text_idx = avatar_idx = tex_idx = thumb_idx = None
        timed = []
        if texts:
            for k, (st, en, txt) in enumerate(texts):
                tp = os.path.join(td, f"text{k}.png")
                make_text_png(tp, txt, style=text_style)
                inputs += ["-loop", "1", "-framerate", "30", "-t", f"{total:.3f}", "-i", tp]
                timed.append((idx, float(st), float(en)))
                idx += 1
        elif text:
            tp = os.path.join(td, "text.png")
            make_text_png(tp, text, style=text_style)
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

        for j in range(n):
            if split:
                fc.append(f"[{j}:v]split=2[s{j}a][s{j}b]")
                fc.append(f"[s{j}a]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[c{j}a]")
                fc.append(f"[s{j}b]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[c{j}b]")
                fc.append(f"[c{j}a][c{j}b]vstack[base{j}]")
            else:
                fc.append(f"[{j}:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920[base{j}]")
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
            afilt = f"atempo={speed}"
            if audio_style:
                afilt += "," + AUDIO_STYLES[audio_style]
            fc.append(f"[{j}:a]{afilt},asetpts=PTS-STARTPTS[a{j}]")

        cur, acur = "v0", "a0"
        if n > 1:
            offset = totals[0] - fade
            for j in range(1, n):
                fc.append(f"[{cur}][v{j}]xfade=transition=fade:duration={fade:.3f}:offset={offset:.3f}[x{j}]")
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

        if fade > 0 and n == 1:
            fin = min(fade, total / 2)
            fc.append(
                f"[{cur}]fade=t=in:st=0:d={fin:.3f},"
                f"fade=t=out:st={total - fin:.3f}:d={fin:.3f}[fv]"
            )
            cur = "fv"
            fc.append(
                f"[{acur}]afade=t=in:st=0:d={fin:.3f},"
                f"afade=t=out:st={total - fin:.3f}:d={fin:.3f}[fa]"
            )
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
                d_in = min(0.2, (en_c - st_c) / 2)
                fc.append(
                    f"[{ti}:v]format=rgba,"
                    f"fade=t=in:st={st_c:.3f}:d={d_in:.3f}:alpha=1,"
                    f"fade=t=out:st={en_c - d_in:.3f}:d={d_in:.3f}:alpha=1[txl{k}]"
                )
                fc.append(
                    f"[{cur}][txl{k}]overlay=0:0:format=auto"
                    f":enable='between(t,{st_c:.3f},{en_c:.3f})'[vtl{k}]"
                )
                cur = f"vtl{k}"
        elif text_idx is not None:
            fo = max(total - 0.9, 0.0)
            fc.append(
                f"[{text_idx}:v]format=rgba,"
                f"fade=t=in:st=0:d=0.4:alpha=1,"
                f"fade=t=out:st={fo:.3f}:d=0.4:alpha=1[tx]"
            )
            yexpr = "(1-min(t/0.5,1))*60" if text_anim == "slide" else "0"
            fc.append(f"[{cur}][tx]overlay=x=0:y='{yexpr}':format=auto[vt]")
            cur = "vt"
        if avatar_idx is not None:
            x, y = AVATAR_POS
            fc.append(f"[{avatar_idx}:v]format=rgba[av]")
            fc.append(f"[{cur}][av]overlay={x}:{y}[va]")
            cur = "va"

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
        subprocess.run(cmd, check=True)
    print(f"  -> {out} ({total:.1f}s)")