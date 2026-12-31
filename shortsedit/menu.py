import json
import os
import re
import shutil
import subprocess
import sys

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

try:
    from .editor import (AUDIO_STYLES, PRESETS, TEXT_ANIMS, TEXT_COLORS, TEXT_FONTS,
                        TEXT_ORIENTATIONS, TEXT_POSITIONS, TEXT_STYLES,
                        contexto_dos_arquivos, make_placeholder_avatar, probe_duration,
                        render_clips, resolver_texto_efeito)
except ModuleNotFoundError as e:
    if e.name == "PIL":
        raise SystemExit("Pillow nao instalado neste Python. Rode: python -m pip install pillow")
    raise
from .aleatorio import AVATAR, available_thumbs, random_effect_cycle, random_recipe
from .trechos import make_trechos, safe_name


def _enable_ansi():
    if os.name != "nt":
        return True
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not k.GetConsoleMode(h, ctypes.byref(mode)):
            return False
        k.SetConsoleMode(h, mode.value | 0x0004)
        return True
    except Exception:
        return False


ANSI = bool(sys.stdout and sys.stdout.isatty() and _enable_ansi())


def col(s, code):
    return f"\033[{code}m{s}\033[0m" if ANSI else s


def title(s):
    return col(s, "1;36")


def opt(s):
    return col(s, "1;33")


def hint(s):
    return col(s, "2")


def ok(s):
    return col(s, "32")


def err(s):
    return col(s, "31")


def section(text):
    return "\n" + col("-- " + text + " " + "-" * max(2, 48 - len(text)), "36")


def banner():
    line = "+" + "=" * 50 + "+"
    print(col(line, "36"))
    print(col("| " + "SHORTSEDIT".ljust(48) + " |", "1;36"))
    print(col("| " + "editor de videos para status".ljust(48) + " |", "36"))
    print(col(line, "36"))


class Back(Exception):
    pass


class Quit(Exception):
    pass


VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
OUT = os.path.join("out", "menu")
TRECHOS = "trechos"


def ask(prompt, default=""):
    val = input(f"  {col(prompt, '1')} [{default}]: ").strip()
    return val or default


def ask_float(prompt, default):
    while True:
        try:
            return float(ask(prompt, default))
        except ValueError:
            print(err("  numero invalido, tente de novo"))


def _natural_key(path):
    b = os.path.basename(path)
    head = b.split("_", 1)[0]
    return (os.path.dirname(os.path.normpath(path)), int(head) if head.isdigit() else 10 ** 9, b)


def available_trechos():
    out = []
    if not os.path.isdir(TRECHOS):
        return out
    for root, _, files in os.walk(TRECHOS):
        for f in files:
            if f.endswith(".json"):
                path = os.path.join(root, f)
                with open(path, encoding="utf-8") as fp:
                    rec = json.load(fp)
                rec["_path"] = path
                out.append(rec)
    out.sort(key=lambda r: _natural_key(r["_path"]))
    return out


def trechos_for(srcs):
    names = {safe_name(os.path.splitext(os.path.basename(s))[0]) for s in srcs}
    return [t for t in available_trechos()
            if safe_name(os.path.splitext(os.path.basename(t["video"]))[0]) in names]


def is_trecho_mp4(path):
    return os.path.normpath(path).split(os.sep)[0] == TRECHOS


def trecho_text(mp4):
    stem = os.path.splitext(mp4)[0]
    if os.path.isfile(stem + ".json"):
        with open(stem + ".json", encoding="utf-8") as fp:
            return json.load(fp).get("text", "")
    if os.path.isfile(stem + ".txt"):
        with open(stem + ".txt", encoding="utf-8") as fp:
            return fp.read().strip()
    return ""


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


def change_workdir_flow():
    from . import paths
    cur = os.getcwd()
    default = paths.default_workdir()
    print(section("DIRETORIO DE TRABALHO"))
    print(f"  atual   : {cur}")
    print(f"  sugestao: {default}")
    print(f"  {opt('1')}) Usar pasta padrao (Documentos\\ShortsEdit; cria se nao existir)")
    print(f"  {opt('2')}) Informar outro caminho")
    print(f"  {opt('0')}) Voltar")
    sel = ask("Escolha", "1")
    if sel == "0":
        return
    if sel == "1":
        target = default
    else:
        target = ask("Caminho da pasta de trabalho", cur)
        if not target.strip():
            return
    target = os.path.expanduser(target.strip().strip('"'))
    try:
        wd = paths.set_workdir(target)
    except Exception as e:
        print(err(f"  falhou ao mudar de diretorio: {e}"))
        return
    print(ok(f"  diretorio de trabalho: {wd}"))
    print(hint("  pastas internas: videos/ out/ trechos/ meta/ assets/"))


def open_dir_flow(sub=None):
    from . import paths
    target = os.path.join(os.getcwd(), sub) if sub else os.getcwd()
    os.makedirs(target, exist_ok=True) if sub else None
    try:
        paths.open_path(target)
        print(hint(f"  abrindo {target}"))
    except Exception as e:
        print(err(f"  nao consegui abrir {target}: {e}"))


def resolve_video(path):
    if os.path.isfile(path):
        return path
    alt = os.path.join("videos", os.path.basename(path))
    return alt if os.path.isfile(alt) else path


def pick_files():
    while True:
        raw = []
        for folder in ("videos", "."):
            if os.path.isdir(folder):
                raw += [os.path.join(folder, f) if folder != "." else f for f in os.listdir(folder)
                        if f.lower().endswith(VIDEO_EXTS) and os.path.isfile(os.path.join(folder, f))]
        raw.sort(key=lambda p: os.path.basename(p).lower())
        gen = []
        if os.path.isdir(TRECHOS):
            for root, _, files in os.walk(TRECHOS):
                for f in sorted(files):
                    if f.lower().endswith(".mp4"):
                        gen.append(os.path.join(root, f))
        gen.sort(key=_natural_key)
        entries = [(f, None) for f in raw] + [(g, trecho_text(g)) for g in gen]
        print(section("ARQUIVOS"))
        if not entries:
            print(hint("  nenhum video em videos/ ainda - use B) para baixar ou D) para mudar de pasta"))
        for i, (path, text) in enumerate(entries, 1):
            if text is None:
                print(f"  {opt(str(i).rjust(2))}) [{col('VIDEO ', '1;32')}] {path}")
                ttl = video_title(path)
                if ttl:
                    print(f"        {hint(ttl[:70])}")
            else:
                print(f"  {opt(str(i).rjust(2))}) [{col('TRECHO', '1;35')}] {path}")
                if text:
                    print(f"        {hint(text[:70])}")
        print(f"  {opt(' B')}) Baixar video clip do YouTube (link)")
        print(f"  {opt(' D')}) Mudar diretorio de trabalho  {hint('(' + os.getcwd() + ')')}")
        print(f"  {opt(' V')}) Abrir pasta de arquivos (videos)")
        print(f"  {opt(' P')}) Abrir diretorio de trabalho")
        print(f"  {opt(' 0')}) Sair")
        print(hint("  dica: '1+2' ou '1+2+3' para mixar varios"))
        sel = ask("Escolha", "1")
        if sel == "0":
            return None
        if sel.lower() in ("b", "baixar"):
            if download_clip_flow():
                print(ok("\n  Video clip baixado.\n"))
            continue
        if sel.lower() == "d":
            change_workdir_flow()
            continue
        if sel.lower() == "v":
            open_dir_flow("videos")
            continue
        if sel.lower() == "p":
            open_dir_flow(None)
            continue
        parts = [p.strip() for p in sel.replace("+", ",").split(",") if p.strip()]
        if parts and all(p.isdigit() and 1 <= int(p) <= len(entries) for p in parts):
            return [entries[int(p) - 1][0] for p in parts]
        if os.path.isfile(sel.strip('"')):
            return [sel.strip('"')]
        print(err("  escolha invalida"))


def find_potplayer():
    for p in (
        shutil.which("PotPlayerMini64.exe"),
        shutil.which("PotPlayerMini.exe"),
        shutil.which("PotPlayer64.exe"),
        r"C:\Program Files\DAUM\PotPlayer\PotPlayerMini64.exe",
        r"C:\Program Files (x86)\DAUM\PotPlayer\PotPlayerMini64.exe",
        r"C:\Program Files\DAUM\PotPlayer\PotPlayerMini.exe",
        r"C:\Program Files (x86)\DAUM\PotPlayer\PotPlayerMini.exe",
    ):
        if p and os.path.isfile(p):
            return p
    return None


def download_lyrics(srcs):
    from . import links
    salvo = links.obter(srcs[0])
    url = ask("Link do YouTube", (salvo or {}).get("url", ""))
    if not url:
        return []
    try:
        from .ytmeta import fetch as yt_fetch
        rec = yt_fetch(url)
    except Exception as e:
        print(err(f"  falhou ao buscar metadados: {e}"))
        return []
    print(f"  video: {rec.get('title')} ({rec.get('channel')})")
    from . import lyrics as lyr
    titulo_link = rec.get("title") or ""
    bate, motivo = lyr.conferir_titulo(srcs[0], titulo_link, rec.get("id") or lyr.youtube_id(url))
    if bate is False:
        print(err(f"  link nao parece ser deste video: {motivo}"))
        print(err("  confira o arquivo selecionado ou use o link do video correto"))
        return []
    if bate is None:
        print(hint(f"  aviso: {motivo}; seguindo com a letra de '{titulo_link}'"))
    links.registrar_rec(rec, arquivo=srcs[0])
    thumb_path = rec.get("thumbnail")
    if thumb_path and os.path.isfile(thumb_path):
        mp = os.path.join("meta", "thumbs_map.json")
        data = {}
        if os.path.isfile(mp):
            with open(mp, encoding="utf-8") as fp:
                data = json.load(fp)
        data[os.path.basename(srcs[0])] = thumb_path
        os.makedirs("meta", exist_ok=True)
        with open(mp, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
        print(f"  thumb vinculada: {thumb_path}")
    target = probe_duration(srcs[0])
    try:
        res = lyr.find_and_save(f"{titulo_link} {rec.get('channel') or ''}".strip(),
                                duration=target)
    except Exception as e:
        print(err(f"  falhou ao baixar letra: {e}"))
        return []
    if not res:
        print(err("  letra nao encontrada"))
        return []
    rotulo_letra = f"{res['record'].get('artistName') or ''} - {res['record'].get('trackName') or ''}".strip(" -")
    if lyr.titulos_batem(titulo_link, rotulo_letra) is False:
        print(err(f"  a letra encontrada ('{rotulo_letra}') nao bate com o titulo do link ('{titulo_link}')"))
        return []
    print(f"  letra: {res['record'].get('artistName')} - {res['record'].get('trackName')}"
          f" ({res['record'].get('duration')}s; video local {target:.1f}s)"
          f" | sincronizada: {'sim' if res['lrc'] else 'nao'}")
    if not res["lrc"]:
        print(err("  sem letra sincronizada, nao da para gerar trechos"))
        return []
    offset = ask_float("Ajuste de sincronia em segundos (positivo atrasa, negativo adianta)", "0")
    try:
        folder_name = None
        ttl = video_title(srcs[0])
        if ttl:
            song = ttl.split(" - ", 1)[-1]
            folder_name = safe_name(song)[:50].strip()
        folder, n = make_trechos(srcs[0], res["lrc"], offset=offset, folder_name=folder_name)
        print(ok(f"  {n} trecho(s) -> {folder} (trechos antigos refeitos)"))
    except Exception as e:
        print(err(f"  falhou ao gerar trechos: {e}"))
        return []
    try:
        srt = lyr.write_srt(srcs[0], res["lrc"], offset=offset)
        print(f"  legenda p/ player: {srt}")
    except Exception as e:
        print(err(f"  falhou ao gerar .srt: {e}"))
        srt = None
    if srt and ask("Tocar no PotPlayer com a letra? (s/N)", "N").lower().startswith("s"):
        exe = find_potplayer()
        if exe:
            subprocess.Popen([exe, os.path.abspath(srcs[0])])
            print("  abrindo PotPlayer...")
        else:
            print(f"  PotPlayer nao encontrado; abra o video manualmente (legenda {srt} carrega sozinha)")
    return trechos_for(srcs)


def pick_trechos_multi(trechos):
    print(section("TRECHOS COM LETRA"))
    for i, t in enumerate(trechos, 1):
        print(f"  {opt(str(i).rjust(2))}) {t['start']:.0f}-{t['end']:.0f}s | {t['text'][:45]}")
    print(f"  {opt(' 0')}) Voltar")
    sel = ask("Gerar? (13-18 = frases 13 a 18; 1+3 = 1 e 3; 1,3 = separados)", "0")
    if not sel or sel == "0":
        return []
    groups = []
    for part in sel.split(","):
        items = []
        for tok in part.split("+"):
            tok = tok.strip()
            m = re.match(r"^(\d+)\s*(?:-|\.\.)\s*(\d+)$", tok)
            if m:
                a, b = sorted((int(m.group(1)), int(m.group(2))))
                nums = list(range(a, b + 1))
            elif tok.isdigit():
                nums = [int(tok)]
            else:
                nums = None
            if not nums or not all(1 <= x <= len(trechos) for x in nums):
                print(err("  escolha invalida, seguindo sem gerar trecho"))
                return []
            items += nums
        items = list(dict.fromkeys(items))
        picked = [trechos[x - 1] for x in items]
        picked.sort(key=lambda t: float(t["start"]))
        groups.append(picked)
    return groups


def render_trecho_mp4(group):
    first = group[0]
    src = resolve_video(first["video"])
    group = [t for t in group if os.path.basename(t["video"]) == os.path.basename(src)]
    last = group[-1]
    dur = probe_duration(src)
    start = max(0.0, float(first["start"]))
    end = min(float(last["end"]), dur)
    clip = max(end - start, 0.5)
    label = " / ".join(str(t.get("text") or "") for t in group).strip(" /")
    from .naming import proximo_nome
    from .trechos import titulo_curto
    folder = os.path.dirname(first["_path"]) or TRECHOS
    nome_original = label or f"{titulo_curto(src)} {start:g}-{end:g}s"
    out = proximo_nome("TRC", nome_original, folder, ".mp4", raiz=TRECHOS)
    new_base = os.path.splitext(out)[0]
    if len(group) == 1:
        old_json = first["_path"]
        old_base = os.path.splitext(old_json)[0]
        if re.match(r"^\d{3}TRC_", os.path.basename(old_base)) and old_base != new_base:
            for ext in (".mp4", ".txt"):
                try:
                    if os.path.isfile(old_base + ext):
                        os.remove(old_base + ext)
                except OSError:
                    pass
        print(f"  Gerando trecho: {label[:70]} -> {out}")
        render_clips([(src, start, clip)], out, text=group[0]["text"], fade=0.25)
        if old_json != new_base + ".json" and os.path.isfile(old_json):
            try:
                from . import tags
                dados = tags.carregar()
                pasta = os.path.basename(folder)
                old_key = f"{pasta}/{os.path.basename(old_base)}.mp4"
                new_key = f"{pasta}/{os.path.basename(new_base)}.mp4"
                if old_key in dados:
                    dados[new_key] = dados.pop(old_key)
                    tags.salvar(dados)
            except Exception:
                pass
            os.replace(old_json, new_base + ".json")
    else:
        texts = [(max(float(t["start"]) - start, 0.0), min(float(t["end"]) - start, clip),
                  t["text"]) for t in group]
        print(f"  Gerando trecho ({len(group)} frases): {label[:70]} -> {out}")
        render_clips([(src, start, clip)], out, texts=texts, fade=0.25)
        rec = {"video": first["video"], "start": round(start, 2), "end": round(end, 2),
               "text": label, "lrc": "", "origem": "unido"}
        with open(new_base + ".json", "w", encoding="utf-8") as fp:
            json.dump(rec, fp, ensure_ascii=False, indent=2)
    return out


def aleatorio_params(srcs):
    if not os.path.exists(AVATAR):
        os.makedirs(os.path.dirname(AVATAR), exist_ok=True)
        make_placeholder_avatar(AVATAR)
    return random_recipe(available_thumbs(srcs))


def check_or_back(val):
    if val == "0":
        raise Back()
    return val


def controlado_params(thumbs=()):
    print(section("EFEITOS (digite 0 em qualquer campo para voltar)"))
    while True:
        raw = ask("Slow (0.5 a 2.0; 'sem' ou 'no' = sem slow)", "0.8").strip().lower()
        if raw == "0":
            raise Back()
        if raw in ("sem", "sem slow", "no", "n", "nao", "none"):
            speed = 1.0
            break
        try:
            speed = float(raw)
        except ValueError:
            print(err("  valor invalido (numero 0.5-2.0, ou 'sem'/'no')"))
            continue
        if 0.5 <= speed <= 2.0:
            break
        print(err("  velocidade fora da faixa (0.5 a 2.0)"))
    split = check_or_back(ask("Split topo/baixo? (s/N)", "N")).lower().startswith("s")
    print("  Filtros: " + ", ".join(PRESETS))
    color = check_or_back(ask("Filtro (enter = nenhum)", "vivido")) or None
    if color and color not in PRESETS:
        print(err(f"  filtro desconhecido: {color}"))
        raise Back()
    zoom = check_or_back(ask("Zoom (in/pan, enter = nenhum)", "")) or None
    if zoom not in (None, "in", "pan"):
        print(err("  zoom invalido (use in ou pan)"))
        raise Back()
    frame = check_or_back(ask("Moldura (borda, enter = nenhuma)", "")) or None
    if frame not in (None, "borda"):
        print(err("  moldura invalida (use borda)"))
        raise Back()
    print("  Estilos: auto, " + ", ".join(TEXT_STYLES))
    text_style = check_or_back(ask("Estilo do texto (auto = pelo contexto)", "auto")).strip().lower()
    if text_style not in ("auto",) + TEXT_STYLES:
        print(err(f"  estilo invalido: {text_style}"))
        raise Back()
    print("  Fontes: auto, " + ", ".join(TEXT_FONTS))
    text_font = check_or_back(ask("Fonte do texto (auto = pelo contexto)", "auto")).strip().lower()
    if text_font not in ("auto",) + TEXT_FONTS:
        print(err(f"  fonte invalida: {text_font}"))
        raise Back()
    print("  Cores: auto, " + ", ".join(TEXT_COLORS))
    text_color = check_or_back(ask("Cor do texto (auto = pelo contexto)", "auto")).strip().lower()
    if text_color not in ("auto",) + TEXT_COLORS:
        print(err(f"  cor invalida: {text_color}"))
        raise Back()
    texture = check_or_back(ask("Textura (grao/luz, enter = nenhuma)", "")) or None
    if texture not in (None, "grao", "luz"):
        print(err("  textura invalida (use grao ou luz)"))
        raise Back()
    print("  Posicoes: auto, " + ", ".join(TEXT_POSITIONS))
    text_pos = check_or_back(ask("Posicao do texto (auto = pelo contexto)", "auto")).strip().lower()
    if text_pos not in ("auto",) + TEXT_POSITIONS:
        print(err(f"  posicao invalida (use auto ou {', '.join(TEXT_POSITIONS)})"))
        raise Back()
    print("  Orientacoes: auto, " + ", ".join(TEXT_ORIENTATIONS))
    text_orient = check_or_back(ask("Orientacao do texto (auto = pelo contexto)", "auto")).strip().lower()
    if text_orient not in ("auto",) + TEXT_ORIENTATIONS:
        print(err(f"  orientacao invalida (use auto ou {', '.join(TEXT_ORIENTATIONS)})"))
        raise Back()
    print("  Animacoes: auto, " + ", ".join(TEXT_ANIMS))
    text_anim = check_or_back(ask("Animacao do texto (auto = pelo contexto)", "auto")).strip().lower()
    if text_anim not in ("auto",) + TEXT_ANIMS:
        print(err(f"  animacao invalida (use auto ou {', '.join(TEXT_ANIMS)})"))
        raise Back()
    print("  Audio: " + ", ".join(AUDIO_STYLES))
    audio_style = check_or_back(
        ask("Estilo de audio (reggaeton/reggae/pop/dance/disco/mpb, enter = original)", "")
    ).lower() or None
    if audio_style and audio_style not in AUDIO_STYLES:
        print(err(f"  estilo de audio desconhecido: {audio_style}"))
        raise Back()
    cyc = check_or_back(ask("Transicao automatica de efeito? (10/15/20 s, enter = nao)", ""))
    if cyc and cyc not in ("10", "15", "20"):
        print(err("  use 10, 15 ou 20 (ou enter para nao)"))
        raise Back()
    text = ask("Texto (enter = sem texto)", "") or None
    if thumbs:
        print(hint("  Thumbs disponiveis:"))
        for i, t in enumerate(thumbs, 1):
            print(f"  {opt(str(i).rjust(2))}) {t}")
    print(f"  {opt(' 0')}) nenhuma thumb")
    thumb = ask("Thumb (numero, caminho ou enter = nenhuma)", "")
    if thumb in ("", "0"):
        thumb = None
    elif thumb.isdigit() and 1 <= int(thumb) <= len(thumbs):
        thumb = thumbs[int(thumb) - 1]
    else:
        thumb = thumb.strip('"')
        if not os.path.isfile(thumb):
            print(err(f"  thumb nao encontrada: {thumb}"))
            raise Back()
    avatar = ask("Avatar (caminho do png/jpg, enter = nenhum)", "") or None
    if avatar:
        avatar = avatar.strip('"')
        if not os.path.isfile(avatar):
            print(err(f"  avatar nao encontrado: {avatar}"))
            raise Back()
    return dict(speed=speed, split=split, color=color, text=text, text_style=text_style,
                text_font=text_font, text_color=text_color,
                avatar=avatar, zoom=zoom, frame=frame, texture=texture, audio_style=audio_style,
                thumb=thumb, text_anim=text_anim, text_pos=text_pos, text_orient=text_orient,
                cycle=random_effect_cycle() if cyc else None,
                cycle_every=float(cyc) if cyc else 15.0)


def ask_time_any(prompt, default):
    from .ytclip import parse_time
    while True:
        t = parse_time(ask(prompt, default))
        if t is not None and t >= 0:
            return t
        print(err("  tempo invalido (use segundos ou mm:ss)"))


def download_clip_flow():
    url = ask("Link do YouTube", "")
    if not url:
        return False
    print("  analisando link...")
    try:
        from .ytmeta import fetch as yt_fetch, save_record
        rec = yt_fetch(url)
        save_record(rec)
    except Exception as e:
        print(err(f"  falhou ao buscar metadados: {e}"))
        return False
    dur = float(rec.get("duration_s") or 0)
    print(f"  titulo : {rec.get('title')}")
    print(f"  canal  : {rec.get('channel')}")
    print(f"  duracao: {dur:.1f}s  ({int(dur // 60)}m{int(dur % 60):02d}s)")
    print(f"  thumb  : {rec.get('thumbnail')}")
    from .ytclip import download_clip, parse_time
    full = False
    while True:
        raw = ask("Inicio (s ou mm:ss, ou 'tudo' p/ video inteiro)", "0")
        if raw.strip().lower() in ("t", "tudo", "todo", "full"):
            full, start, end = True, 0.0, dur
            break
        start_t = parse_time(raw)
        if start_t is None or start_t < 0:
            print(err("  tempo invalido (use segundos ou mm:ss)"))
            continue
        raw_end = ask("Fim (s ou mm:ss)", f"{min(10.0, dur):.1f}")
        end_t = parse_time(raw_end)
        if end_t is None or end_t <= start_t or start_t >= dur:
            print(err("  fim precisa ser maior que o inicio (e inicio menor que a duracao)"))
            continue
        start, end = start_t, min(end_t, dur)
        full = start <= 0 and end >= dur - 0.5
        break
    if full:
        print(f"  baixando video inteiro ({dur:.1f}s) ...")
    else:
        print(f"  baixando {start:g}s a {end:g}s ({end - start:.1f}s) ...")
    try:
        out = download_clip(url, start, end, rec, full=full)
    except Exception as e:
        print(err(f"  falhou ao baixar: {e}"))
        return False
    print(ok(f"  ok: {out} ({probe_duration(out):.1f}s, {os.path.getsize(out) / 1048576:.1f} MB)"))
    return True


def stage_menu(srcs):
    while not all(is_trecho_mp4(s) for s in srcs):
        print(section("ETAPAS"))
        print(f"  {opt('1')}) Gerar trechos (mp4 com letra)")
        print(f"  {opt('2')}) Baixar letras do YouTube")
        print(f"  {opt('3')}) Baixar video clip do YouTube")
        print(f"  {opt('4')}) Continuar")
        print(f"  {opt('0')}) Voltar")
        sel = ask("Escolha", "4")
        if sel == "0":
            raise Back()
        if sel == "1":
            trechos = trechos_for(srcs)
            if not trechos:
                print(hint("  nenhum trecho com letra para este(s) arquivo(s); use a opcao 2"))
                continue
            picked = pick_trechos_multi(trechos)
            if not picked:
                continue
            for g in picked:
                render_trecho_mp4(g)
            print(ok("\n  Trecho(s) gerado(s). Voltando para a selecao de arquivos...\n"))
            srcs = pick_files()
            if not srcs:
                raise Quit()
        elif sel == "2":
            download_lyrics(srcs)
        elif sel == "3":
            if download_clip_flow():
                print(ok("\n  Video clip baixado. Voltando para a selecao de arquivos...\n"))
                srcs = pick_files()
                if not srcs:
                    raise Quit()
        else:
            break
    return srcs


def choose_recipe(srcs, clips, fade):
    print(section("MODO"))
    print(f"  {opt('1')}) Controlado (voce escolhe os efeitos)")
    print(f"  {opt('2')}) Aleatorio (2 versoes com estilos sorteados)")
    print(f"  {opt('0')}) Voltar")
    sel = ask("Escolha", "1").lower()
    if sel == "0":
        raise Back()
    has_trecho = any(is_trecho_mp4(s) for s in srcs)
    if has_trecho:
        print(hint("  trecho mp4 ja tem a letra gravada: split desativado para nao cortar a letra"))
    if sel in ("2", "a", "aleatorio"):
        recs = []
        while len(recs) < 2:
            r = aleatorio_params(srcs)
            if has_trecho:
                r["text"] = None
                r["split"] = False
            if r not in recs:
                recs.append(r)
        dur_sum = sum(c[2] for c in clips)
        out = []
        for i, rec in enumerate(recs, 1):
            rec["fade"] = fade
            if i == 2 and len(clips) >= 2 and dur_sum > 30:
                rec["cycle"] = random_effect_cycle()
                print(hint("  v2: transicao de efeitos a cada 15s"))
            print(hint(f"  receita v{i}: {rec}"))
            out.append((rec, f"_v{i}"))
        return out
    rec = controlado_params(available_thumbs(srcs))
    if has_trecho:
        rec["split"] = False
    rec["fade"] = fade
    print(hint(f"  receita: {rec}"))
    return [(rec, "")]


def main():
    from . import paths
    wd = paths.init_workdir()
    banner()
    print(hint(f"  pasta de trabalho: {wd}"))
    while True:
        srcs = pick_files()
        if not srcs:
            return
        try:
            srcs = stage_menu(srcs)
            clips = []
            for src in srcs:
                dur = probe_duration(src)
                print(section(f"{os.path.basename(src)[:44]} ({dur:.1f}s)"))
                while True:
                    start = ask_float("Inicio (s)", "0")
                    end = ask_float("Fim (s)", f"{min(10.0, dur):.1f}")
                    if end > start:
                        break
                    print(err("  o fim precisa ser maior que o inicio"))
                clips.append((src, start, end - start))
            fade = ask_float("Transicao fade (s, 0 = sem fade)", "0.5")
            recipes = choose_recipe(srcs, clips, fade)
        except Back:
            print(hint("\n  voltando para a selecao de arquivos..."))
            continue
        except Quit:
            return

        from .naming import proximo_nome
        titulos = []
        for p in srcs:
            t = video_title(p) or os.path.splitext(os.path.basename(p))[0]
            if t and t not in titulos:
                titulos.append(t)
        base_nome = titulos[0] if len(clips) == 1 else "Mix " + " + ".join(titulos[:2])

        for rec, suffix in recipes:
            resolver_texto_efeito(rec, contexto_dos_arquivos(srcs),
                                  tem_letra=any(is_trecho_mp4(s) for s in srcs))
            out = proximo_nome("OUT", base_nome + suffix, OUT, ".mp4", raiz="out")
            print(f"\n  {title('GERANDO')} {out}")
            render_clips(clips, out, **rec)
        print(ok("\n  Pronto."))
        return


if __name__ == "__main__":
    main()
