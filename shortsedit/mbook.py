"""Modulo Videobook (mbook): roteiro narrado (~5 min Kwai), TTS, fundo com audio em
volume configuravel, cortes e mp4 final — tudo em mbook/<projeto>/.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import unquote, urlsplit

from .editor import _tem_audio, probe_duration, render_clips
from .naming import limpar_nome
from .winutil import run as run_hidden

try:
    import edge_tts
except Exception:
    edge_tts = None

EDGE_VOZ_PADRAO = "pt-BR-FranciscaNeural"
VOZES_TTS = ("pt-BR-FranciscaNeural", "pt-BR-AntonioNeural", "pt-BR-ThalitaNeural",
             "pt-BR-BrendaNeural", "pt-BR-ElzaNeural", "pt-BR-GiovannaNeural",
             "pt-BR-LeilaNeural", "pt-BR-LeticiaNeural", "pt-BR-ManuelaNeural",
             "pt-BR-YaraNeural")

DIR = "mbook"
PDF_DIR = os.path.join(DIR, "pdf")
PDF_CATALOGO = os.path.join(PDF_DIR, "catalogo.json")
DURACAO_ALVO = 300.0
VOLUME_FUNDO = 20.0
EXTS_VIDEO = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
EXTS_IMG = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def _slug(texto):
    return limpar_nome(str(texto or "videobook"), maxlen=60).replace(" ", "_")


def projeto_dir(titulo):
    return os.path.join(DIR, _slug(titulo))


def _subdirs(proj):
    for sub in ("audio", "cortes", "final", "outro"):
        os.makedirs(os.path.join(proj, sub), exist_ok=True)
    return proj


def tts_salvar(texto, wav_path, voz=None, rate=0):
    """Gera narracao WAV usando System.Speech (Windows/PowerShell)."""
    os.makedirs(os.path.dirname(wav_path) or ".", exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        txt = os.path.join(td, "texto.txt")
        ps = os.path.join(td, "tts.ps1")
        with open(txt, "w", encoding="utf-8-sig") as fp:
            fp.write(str(texto or ""))
        script = (
            "param($txt,$wav,$voz,$rate)\n"
            "Add-Type -AssemblyName System.Speech\n"
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
            "if ($voz) { try { $s.SelectVoice($voz) } catch {} }\n"
            "try { $s.Rate = [int]$rate } catch {}\n"
            "$s.SetOutputToWaveFile($wav)\n"
            "$s.Speak((Get-Content -Raw -Encoding UTF8 $txt))\n"
            "$s.Dispose()\n"
        )
        with open(ps, "w", encoding="utf-8") as fp:
            fp.write(script)
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps,
               txt, wav_path, str(voz or ""), str(int(rate or 0))]
        try:
            run_hidden(cmd, check=True, capture_output=True, text=True, timeout=180)
        except Exception as e:
            raise RuntimeError(f"falha no TTS (System.Speech): {e}")
    if not os.path.isfile(wav_path) or os.path.getsize(wav_path) < 100:
        raise RuntimeError("TTS nao gerou o arquivo wav")
    return wav_path


def tts_edge_salvar(texto, mp3_path, voz=None, rate=0):
    """TTS neural via edge-tts (online, vozes pt-BR) -> mp3."""
    if edge_tts is None:
        raise RuntimeError("edge-tts nao instalado")
    import asyncio
    os.makedirs(os.path.dirname(mp3_path) or ".", exist_ok=True)
    voz = voz if voz and "Neural" in str(voz) else EDGE_VOZ_PADRAO
    taxa = f"{int(rate):+d}%" if rate else "+0%"

    async def _rodar():
        await asyncio.wait_for(
            edge_tts.Communicate(str(texto), voz, rate=taxa).save(mp3_path), timeout=30)

    try:
        asyncio.run(_rodar())
    except Exception:
        try:
            if os.path.isfile(mp3_path) and os.path.getsize(mp3_path) < 100:
                os.remove(mp3_path)
        except OSError:
            pass
        raise
    if not os.path.isfile(mp3_path) or os.path.getsize(mp3_path) < 100:
        try:
            os.remove(mp3_path)
        except OSError:
            pass
        raise RuntimeError("edge-tts nao gerou o mp3")
    return mp3_path


def sintetizar(texto, base_path, voz=None, rate=0):
    """Tenta edge-tts (mp3, melhor voz); se falhar cai para System.Speech (wav)."""
    if edge_tts is not None:
        mp3 = base_path + ".mp3"
        try:
            return tts_edge_salvar(texto, mp3, voz=voz, rate=rate)
        except Exception:
            pass
    return tts_salvar(texto, base_path + ".wav", voz=voz, rate=rate)


def dividir_texto(texto, alvo_s=22.0):
    """Divide o roteiro em cenas por paragrafos/frases (estimativa ~14 chars/s)."""
    texto = str(texto or "").replace("\r\n", "\n").strip()
    if not texto:
        return []
    frases = []
    for bloco in re.split(r"\n\s*\n", texto):
        for f in re.split(r"(?<=[.!?;:])\s+", bloco.strip()):
            if f.strip():
                frases.append(f.strip())
    alvo_chars = max(120, int(alvo_s * 14))
    cenas, atual = [], ""
    for f in frases:
        if atual and len(atual) + 1 + len(f) > alvo_chars:
            cenas.append(atual)
            atual = f
        else:
            atual = (atual + " " + f).strip()
    if atual:
        cenas.append(atual)
    return cenas


def _cues_legenda(texto, dur, max_chars=70):
    """Divide a narracao em legendas sincronizadas por proporcao de caracteres."""
    texto = str(texto or "").strip()
    if not texto:
        return []
    frases = re.split(r"(?<=[.!?;:])\s+|\n+", texto)
    pedacos = []
    for f in frases:
        cur = ""
        for w in f.strip().split():
            cand = (cur + " " + w).strip()
            if cur and len(cand) > max_chars:
                pedacos.append(cur)
                cur = w
            else:
                cur = cand
        if cur:
            pedacos.append(cur)
    total = sum(len(p) for p in pedacos)
    if not pedacos or total <= 0:
        return []
    out = []
    acc = 0.0
    dur = float(dur or 0)
    for p in pedacos:
        st = dur * acc / total
        acc += len(p)
        en = dur * acc / total
        out.append((round(st, 2), round(en, 2), p))
    return out


def _atempo_chain(vel):
    vel = float(vel or 1.0)
    if abs(vel - 1.0) < 1e-3:
        return []
    partes = []
    while vel < 0.5:
        partes.append("atempo=0.5")
        vel /= 0.5
    while vel > 2.0:
        partes.append("atempo=2.0")
        vel /= 2.0
    if abs(vel - 1.0) > 1e-3:
        partes.append(f"atempo={vel:.4f}")
    return partes


def _audio_da_cena(proj, idx, texto, voz=None, forcar=False):
    if not str(texto or "").strip():
        return None
    h = hashlib.sha1(str(texto).encode("utf-8")).hexdigest()[:10]
    base = os.path.join(proj, "audio", f"{idx:02d}_{h}")
    if not forcar:
        for ext in (".mp3", ".wav"):
            p = base + ext
            try:
                if os.path.isfile(p) and os.path.getsize(p) >= 100:
                    return p
            except OSError:
                pass
    return sintetizar(texto, base, voz=voz)


def _fmt_duracao(seg):
    seg = int(round(float(seg or 0)))
    return f"{seg // 60}m{seg % 60:02d}s" if seg >= 60 else f"{seg}s"


def _nome_curto_video(path):
    base = os.path.splitext(os.path.basename(str(path or "")))[0]
    base = re.sub(r"^\d{3}(ENT|TRC|OUT)_", "", base)
    base = re.sub(r"_\d{8}(?:_\d+)?$", "", base)
    base = re.sub(r"\.f\d+$", "", base)
    return base.replace("_", " ").strip() or os.path.basename(str(path))


def _marca_info_texto(dados, cena):
    voz = str(dados.get("voz") or "").strip() or EDGE_VOZ_PADRAO
    voz_curta = voz.replace("pt-BR-", "").replace("Neural", "") or voz
    fundo = _nome_curto_video(cena.get("fundo") or dados.get("fundo_padrao"))
    fundo2 = cena.get("fundo2") or dados.get("fundo2") or ""
    if fundo2:
        fundo += " + " + _nome_curto_video(fundo2)
    titulo = str(dados.get("livro") or dados.get("titulo") or "")
    return f"{titulo[:32]} | voz: {voz_curta[:22]} | fundo: {fundo[:40]}"


def _outro_config(livro, cfg, n_cenas, dur_cenas):
    if cfg is False or cfg == 0:
        return {}
    cfg = dict(cfg or {})
    dur = float(cfg.get("duracao_s", 8) or 8)
    dur = max(5.0, min(15.0, dur))
    tipo = str(cfg.get("tipo_encerramento") or cfg.get("tipo") or "").strip().lower()
    try:
        parte = max(1, int(cfg.get("parte") or 1))
    except (TypeError, ValueError):
        parte = 1
    try:
        total = max(1, int(cfg.get("total_partes") or cfg.get("total") or 1))
    except (TypeError, ValueError):
        total = 1
    serie = total > 1
    if tipo in ("fechamento", "fim", "final", "close", "fechar"):
        continua = False
    elif tipo in ("continua", "continuar", "serie", "continues"):
        continua = True
    elif serie:
        continua = parte < total
    else:
        continua = bool(cfg.get("continuar", True))
    if serie and parte >= total:
        continua = False
    proxima = int(cfg.get("proxima_parte") or (parte + 1))
    lido = cfg.get("lido") or (f"Lido neste video: {n_cenas} cena(s) (~{_fmt_duracao(dur_cenas)})")
    if serie:
        lido = cfg.get("lido") or (f"Parte {parte}/{total} — lido: {n_cenas} cena(s) "
                                   f"(~{_fmt_duracao(dur_cenas)})")
        falta = cfg.get("falta_ler") or (
            f"Falta ler: Parte {proxima} de {total}" if continua else "Fim desta serie de videos.")
    else:
        falta = cfg.get("falta_ler") or (
            "Falta ler: o restante da obra — continue no proximo video!" if continua
            else "Fechamento desta apresentacao — obrigado por assistir!")
    linhas = cfg.get("linhas")
    if not linhas:
        linhas = [
            {"texto": "APRESENTACAO DO LIVRO", "estilo": "subtitulo"},
            {"texto": str(livro or "Livro"), "estilo": "titulo"},
        ]
        if serie:
            linhas.append({"texto": f"Parte {parte} de {total}", "estilo": "subtitulo"})
        linhas += [
            {"texto": lido, "estilo": "destaque"},
            {"texto": falta, "estilo": "destaque"},
        ]
        if continua:
            alvo = f"Parte {proxima}" if serie else "proximo video"
            linhas.append({"texto": f"Continua na {alvo}!", "estilo": "subtitulo"}
                          if serie else {"texto": "Continue no proximo video!", "estilo": "subtitulo"})
        else:
            linhas.append({"texto": "Fim — obrigado por assistir!", "estilo": "subtitulo"})
        linhas += [
            {"texto": "Feito com ShortsEdit", "estilo": "assinatura"},
            {"texto": "editor de videos para status 9:16", "estilo": "normal"},
        ]
    return {"duracao_s": dur, "fundo_escuro": str(cfg.get("fundo_escuro") or ""),
            "tipo_encerramento": tipo or ("serie" if serie else ("continua" if continua else "fechamento")),
            "parte": parte, "total_partes": total, "proxima_parte": proxima if continua else None,
            "linhas": linhas}


def criar_projeto(titulo, cenas, fundo_padrao=None, volume_fundo=VOLUME_FUNDO,
                  duracao_alvo_s=DURACAO_ALVO, voz=None, forcar_audio=False, livro=None,
                  outro=None, legendas=True, fundo2=None, marca_info=True):
    """Cria mbook/<projeto>/ com roteiro.json/.md e narracao TTS de cada cena."""
    proj = _subdirs(projeto_dir(titulo))
    out = []
    t = 0.0
    for i, c in enumerate(cenas or [], 1):
        if isinstance(c, str):
            c = {"texto": c}
        c = dict(c)
        texto = str(c.get("texto") or c.get("narracao") or "").strip()
        audio = c.get("audio")
        if audio and not os.path.isfile(audio):
            audio = None
        if not audio:
            audio = _audio_da_cena(proj, i, texto, voz=voz, forcar=forcar_audio)
        dur = 0.0
        if audio and os.path.isfile(audio):
            try:
                dur = float(probe_duration(audio))
            except Exception:
                dur = float(c.get("duracao_s") or 0)
        if dur <= 0:
            dur = float(c.get("duracao_s") or 5.0)
        rec = {
            "id": i,
            "texto": texto,
            "audio": (audio or "").replace("\\", "/"),
            "inicio": round(t, 2),
            "fim": round(t + dur, 2),
            "duracao_s": round(dur, 2),
            "fundo": c.get("fundo") or fundo_padrao or "",
            "fundo_inicio": float(c.get("fundo_inicio", 0) or 0),
            "fundo2": c.get("fundo2") or fundo2 or "",
            "fundo2_inicio": float(c.get("fundo2_inicio", 0) or 0),
            "volume_fundo": float(c.get("volume_fundo", volume_fundo)),
            "texto_tela": c.get("texto_tela"),
            "legendas": bool(c.get("legendas", legendas)),
            "efeitos": c.get("efeitos") or {"color": "auto", "text_style": "caixa",
                                            "text_font": "segoe", "text_color": "branco",
                                            "text_pos": "auto", "text_anim": "fade"},
        }
        out.append(rec)
        t += dur
    dados = {
        "titulo": titulo,
        "plataforma": "kwai",
        "duracao_alvo_s": float(duracao_alvo_s or DURACAO_ALVO),
        "duracao_total_s": round(t, 2),
        "volume_fundo": float(volume_fundo),
        "fundo_padrao": fundo_padrao or "",
        "fundo2": fundo2 or "",
        "livro": livro or titulo,
        "voz": voz or "",
        "legendas": bool(legendas),
        "marca_info": marca_info,
        "criado_em": time.strftime("%Y-%m-%d %H:%M:%S"),
        "cenas": out,
    }
    cfg_outro = _outro_config(livro or titulo, outro, len(out), t)
    if cfg_outro:
        dados["outro"] = cfg_outro
        dados["duracao_final_s"] = round(t + cfg_outro["duracao_s"], 2)
    total_cmp = dados.get("duracao_final_s", t)
    if duracao_alvo_s and total_cmp and abs(total_cmp - float(duracao_alvo_s)) > float(duracao_alvo_s) * 0.15:
        dados["aviso"] = (f"duracao total {total_cmp:.0f}s difere do alvo {float(duracao_alvo_s):.0f}s; "
                          "ajuste o texto das cenas")
    with open(os.path.join(proj, "roteiro.json"), "w", encoding="utf-8") as fp:
        json.dump(dados, fp, ensure_ascii=False, indent=2)
    with open(os.path.join(proj, "roteiro.md"), "w", encoding="utf-8") as fp:
        fp.write(f"# {titulo} (videobook Kwai ~{dados['duracao_alvo_s']:.0f}s)\n\n")
        if dados.get("aviso"):
            fp.write(f"> Aviso: {dados['aviso']}\n\n")
        for c in out:
            fp.write(f"## Cena {c['id']:02d} ({c['inicio']:.1f}-{c['fim']:.1f}s)\n")
            fp.write(f"Fundo: `{c['fundo']}` (volume {c['volume_fundo']:.0f}%)\n\n")
            fp.write(c["texto"] + "\n\n")
        if cfg_outro:
            fp.write(f"## Outro ({cfg_outro['duracao_s']:.0f}s)\n")
            fp.write(f"Fundo escuro: `{cfg_outro.get('fundo_escuro') or 'gerado (escuro)'}`\n\n")
            for ln in cfg_outro["linhas"]:
                fp.write("- " + str(ln.get("texto") if isinstance(ln, dict) else ln) + "\n")
    escrever_template_render(proj)
    return proj, dados


TEMPLATE_RENDER = '''"""Template para renderizar o video final do videobook.

Edite as opcoes abaixo e rode:
  E:\\\\dev\\\\ShortsEdit\\\\.venv\\\\Scripts\\\\python.exe render_final.py
ou copie/ajuste os caminhos conforme a sua instalacao.
"""
import os
import sys

REPO_SHORTSEDIT = r"{repo}"   # pasta do codigo do ShortsEdit
if REPO_SHORTSEDIT and REPO_SHORTSEDIT not in sys.path:
    sys.path.insert(0, REPO_SHORTSEDIT)

from shortsedit import mbook

PROJ = os.path.dirname(os.path.abspath(__file__))

# opcoes do template (edite aqui)
RENDER_CORTES = True      # renderiza um mp4 por cena em cortes/
RENDER_OUTRO = True       # gera o outro (fundo escuro + creditos descendo) em outro/
RENDER_FINAL = True       # monta o mp4 final com cortes + outro em final/

if __name__ == "__main__":
    res = mbook.renderizar_projeto(PROJ, cortes=RENDER_CORTES,
                                   outro=RENDER_OUTRO, final=RENDER_FINAL)
    print("renderizado:", res)
'''


def escrever_template_render(proj):
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(proj, "render_final.py")
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(TEMPLATE_RENDER.format(repo=repo))
    return path


def renderizar_projeto(proj=None, titulo=None, livro=None, cortes=True,
                       outro=True, final=True):
    """Renderiza um projeto mbook existente: cortes, outro e/ou final."""
    if proj and not os.path.isdir(str(proj)) and not str(proj).lower().endswith((".json",)):
        p = projeto_dir(proj)
        if os.path.isdir(p):
            proj = p
    if not proj and livro:
        try:
            cat = pdf_catalogo()
            nome = _pdf_achar(cat, livro)
            item = cat["arquivos"].get(nome) or {}
            if item.get("projeto") and os.path.isdir(item["projeto"]):
                proj = item["projeto"]
            if not titulo:
                titulo = item.get("titulo") or livro
        except Exception:
            pass
    if not proj:
        if not titulo:
            raise ValueError("informe o projeto (mbook/<projeto>) ou titulo/livro")
        proj = projeto_dir(titulo)
    if not os.path.isdir(proj):
        raise ValueError(f"projeto mbook nao encontrado: {proj}")
    if not os.path.isfile(os.path.join(proj, "render_final.py")):
        escrever_template_render(proj)
    res = {"projeto": proj}
    if final:
        res["final"] = renderizar_final(proj)
        if cortes and os.path.isdir(os.path.join(proj, "cortes")):
            res["cortes"] = sorted(os.path.join(proj, "cortes", f)
                                   for f in os.listdir(os.path.join(proj, "cortes"))
                                   if f.lower().endswith(".mp4"))
        return res
    if cortes:
        res["cortes"] = renderizar_cortes(proj)
    if outro:
        o = renderizar_outro(proj)
        if o:
            res["outro"] = o
    return res


def carregar_projeto(proj):
    with open(os.path.join(proj, "roteiro.json"), encoding="utf-8") as fp:
        return json.load(fp)


def _compor_base(fundo, fundo_inicio, dur, audio, volume_fundo, out,
                 fundo2=None, fundo2_inicio=0):
    """Fundo visual + narracao + audio do fundo em volume XX%.
    Video curto: aplica slow; se houver fundo2, mistura os dois (metade/metade com xfade)."""
    tem_narr = bool(audio and os.path.isfile(audio))
    vol = float(volume_fundo) / 100.0
    usar_bg_audio = volume_fundo > 0

    def prep(path, inicio, alvo, idx):
        ext = os.path.splitext(path)[1].lower()
        if ext in EXTS_IMG:
            inp = ["-loop", "1", "-framerate", "30", "-t", f"{alvo:.3f}", "-i", path]
            vf = (f"[{idx}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                  f"crop=1080:1920,fps=30,format=yuv420p[v{idx}]")
            return inp, vf, None
        if not os.path.isfile(path):
            raise ValueError(f"video de fundo nao encontrado: {path}")
        ini = max(0.0, float(inicio or 0))
        tem_a = _tem_audio(path)
        try:
            durf = float(probe_duration(path))
        except Exception:
            durf = alvo
        avail = max(0.1, durf - ini)
        if avail >= alvo - 0.05:
            inp = ["-ss", f"{ini:.3f}", "-t", f"{alvo:.3f}", "-i", path]
            vf = (f"[{idx}:v]setpts=PTS-STARTPTS,scale=1080:1920:"
                  f"force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p[v{idx}]")
            af = None
            if tem_a and usar_bg_audio:
                af = f"[{idx}:a]volume={vol:.3f},atrim=end={alvo:.3f},asetpts=PTS-STARTPTS[ba{idx}]"
            return inp, vf, af
        factor = alvo / avail
        inp = ["-ss", f"{ini:.3f}", "-t", f"{avail:.3f}", "-i", path]
        vf = (f"[{idx}:v]setpts=(PTS-STARTPTS)*{factor:.5f},scale=1080:1920:"
              f"force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p[v{idx}]")
        af = None
        if tem_a and usar_bg_audio:
            cadeia = ([f"volume={vol:.3f}"] + _atempo_chain(1.0 / factor) +
                      [f"atrim=end={alvo:.3f}", "asetpts=PTS-STARTPTS"])
            af = f"[{idx}:a]" + ",".join(cadeia) + f"[ba{idx}]"
        return inp, vf, af

    def eh_curto(path, inicio, alvo):
        if os.path.splitext(path)[1].lower() in EXTS_IMG:
            return False
        if not os.path.isfile(path):
            return False
        try:
            return (float(probe_duration(path)) - max(0.0, float(inicio or 0))) < alvo - 0.05
        except Exception:
            return False

    fc = []
    inp = []
    if fundo2 and os.path.isfile(fundo2) and eh_curto(fundo, fundo_inicio, dur):
        # mistura dois fundos: metade/metade com crossfade
        F = 0.4 if dur >= 1.5 else 0.0
        a = dur / 2.0
        b = dur - a + F
        offset = a - F if F else a
        i0, v0, b0 = prep(fundo, fundo_inicio, a, 0)
        i1, v1, b1 = prep(fundo2, fundo2_inicio, b, 1)
        inp = i0 + i1
        narr_idx = 2 if tem_narr else None
        if tem_narr:
            inp += ["-i", audio]
        fc += [v0, v1]
        if F:
            fc.append(f"[v0][v1]xfade=transition=fade:duration={F:.3f}:offset={offset:.3f}[v]")
        else:
            fc.append("[v0][v1]concat=n=2:v=1:a=0[v]")
        if b0 or b1:
            if not b0:
                fc.append(f"anullsrc=r=44100:cl=stereo,atrim=end={a:.3f}[ba0]")
            if not b1:
                fc.append(f"anullsrc=r=44100:cl=stereo,atrim=end={b:.3f}[ba1]")
            fc.append(f"[ba0][ba1]concat=n=2:v=0:a=1,atrim=end={dur:.3f},"
                      f"asetpts=PTS-STARTPTS[ba]")
            if tem_narr:
                fc.append(f"[{narr_idx}:a]volume=1.0[na]")
                fc.append("[na][ba]amix=inputs=2:duration=first:dropout_transition=0:"
                          "normalize=0[a]")
            else:
                fc.append("[ba]volume=1.0[a]")
        elif tem_narr:
            fc.append(f"[{narr_idx}:a]volume=1.0[a]")
        else:
            fc.append(f"anullsrc=r=44100:cl=stereo,atrim=end={dur:.3f}[a]")
    else:
        iv, vv, bv = prep(fundo, fundo_inicio, dur, 0)
        if vv.endswith("[v0]"):
            vv = vv[:-4] + "[v]"
        inp = iv
        narr_idx = 1 if tem_narr else None
        if tem_narr:
            inp += ["-i", audio]
        fc = [vv]
        if bv and tem_narr:
            fc.append(bv)
            fc.append(f"[{narr_idx}:a]volume=1.0[na]")
            fc.append("[na][ba0]amix=inputs=2:duration=first:dropout_transition=0:"
                      "normalize=0[a]")
        elif bv:
            fc.append(bv)
            fc.append("[ba0]anull[a]")
        elif tem_narr:
            fc.append(f"[{narr_idx}:a]volume=1.0[a]")
        else:
            fc.append(f"anullsrc=r=44100:cl=stereo,atrim=end={dur:.3f}[a]")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inp,
           "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-t", f"{dur:.3f}", out]
    run_hidden(cmd, check=True)
    return out


def renderizar_cortes(proj):
    from .editor import sugerir_cor
    dados = carregar_projeto(proj)
    saidas = []
    data = time.strftime("%Y%m%d")
    permitidos = ("speed", "split", "cards", "color", "zoom", "frame", "text_style",
                  "text_font", "text_color", "text_pos", "text_orient", "text_anim",
                  "texture", "audio_style", "watermark", "thumb", "avatar")
    with tempfile.TemporaryDirectory() as td:
        cenas = dados.get("cenas") or []
        for pos, c in enumerate(cenas, 1):
            print(f"  cena {pos}/{len(cenas)} (fundo + narracao + efeitos)...", flush=True)
            dur = float(c.get("duracao_s") or (c["fim"] - c["inicio"]))
            if dur <= 0:
                continue
            fundo = c.get("fundo") or dados.get("fundo_padrao")
            if not fundo:
                raise ValueError(f"cena {c.get('id')}: sem video de fundo")
            base = os.path.join(td, f"base_{int(c['id']):02d}.mp4")
            fundo2 = c.get("fundo2") or dados.get("fundo2")
            _compor_base(fundo, c.get("fundo_inicio", 0), dur, c.get("audio"),
                         float(c.get("volume_fundo", dados.get("volume_fundo", 20))), base,
                         fundo2=fundo2, fundo2_inicio=c.get("fundo2_inicio", 0))
            out = os.path.join(
                proj, "cortes",
                f"{int(c['id']):03d}TRC_"
                f"{limpar_nome(dados.get('titulo') + ' cena' + str(int(c['id'])))}_"
                f"{data}.mp4")
            ef = {k: v for k, v in (c.get("efeitos") or {}).items() if k in permitidos}
            if not ef.get("color") or ef.get("color") == "auto":
                ef["color"] = sugerir_cor(str(dados.get("titulo") or "") + " " +
                                          str(c.get("texto") or "")[:200])
            if ef.get("avatar") == "auto":
                ef.pop("avatar", None)
            marca = c.get("marca_info", dados.get("marca_info", True))
            if marca and not ef.get("watermark"):
                ef["watermark"] = marca if isinstance(marca, str) else _marca_info_texto(dados, c)
            elif marca is False:
                ef.pop("watermark", None)
            usar_legendas = bool(c.get("legendas", dados.get("legendas", True)))
            final_do_video = (pos == len(cenas))
            fade_out = 0.8 if final_do_video else None
            if usar_legendas and c.get("texto"):
                cues = _cues_legenda(c["texto"], dur)
                if cues:
                    render_clips([(base, 0.0, dur)], out, texts=cues, fade_out=fade_out, **ef)
                else:
                    render_clips([(base, 0.0, dur)], out, text=c.get("texto_tela"),
                                 fade_out=fade_out, **ef)
            else:
                render_clips([(base, 0.0, dur)], out, text=c.get("texto_tela"),
                             fade_out=fade_out, **ef)
            saidas.append(out)
    return saidas


def make_outro_credits_png(path, linhas, width=1080, margin=80):
    """PNG transparente alto com as linhas de credito para rolar na tela."""
    from PIL import Image, ImageDraw
    from .editor import _font
    estilos = {
        "titulo": (74, "impact", (255, 225, 120)),
        "subtitulo": (46, "segoe", (95, 235, 255)),
        "destaque": (40, "georgia", (235, 235, 245)),
        "assinatura": (42, "impact", (255, 120, 190)),
        "normal": (34, "segoe", (190, 190, 205)),
    }
    tmp = Image.new("RGBA", (width, 10), (0, 0, 0, 0))
    probe = ImageDraw.Draw(tmp)
    itens = []
    y = 0
    max_w = width - 2 * margin
    for ln in linhas or []:
        texto = str(ln.get("texto") if isinstance(ln, dict) else ln)
        estilo = (ln.get("estilo") if isinstance(ln, dict) else "normal") or "normal"
        size, fn, cor = estilos.get(estilo, estilos["normal"])
        linha_px = []
        for para in texto.split("\n"):
            cur = ""
            for word in para.split():
                cand = (cur + " " + word).strip()
                if not cur or probe.textlength(cand, font=_font(size, fn)) <= max_w:
                    cur = cand
                else:
                    linha_px.append(cur)
                    cur = word
            if cur:
                linha_px.append(cur)
        for l in linha_px or [""]:
            itens.append((l, size, fn, cor))
            y += int(size * 1.35)
        y += 26
    height = max(200, y + 2 * margin)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    yy = margin
    for l, size, fn, cor in itens:
        if l:
            draw.text((width // 2, yy + size // 2), l, font=_font(size, fn),
                      fill=cor + (255,), anchor="mm")
        yy += int(size * 1.35)
    img.save(path)
    return path, height


def renderizar_outro(proj):
    print("  gerando outro (fundo escuro + creditos)...", flush=True)
    dados = carregar_projeto(proj)
    cfg = dados.get("outro") or {}
    if not cfg:
        return None
    dur = float(cfg.get("duracao_s") or 8)
    dur = max(5.0, min(15.0, dur))
    data = time.strftime("%Y%m%d")
    out = os.path.join(proj, "outro", f"001OUT_outro_{limpar_nome(dados.get('titulo'))}_{data}.mp4")
    with tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "creditos.png")
        make_outro_credits_png(png, cfg.get("linhas") or [])
        fundo = str(cfg.get("fundo_escuro") or "").strip()
        tem_audio_bg = False
        if fundo and os.path.isfile(fundo):
            if os.path.splitext(fundo)[1].lower() in EXTS_IMG:
                inp0 = ["-loop", "1", "-framerate", "30", "-t", f"{dur:.3f}", "-i", fundo]
            else:
                inp0 = ["-stream_loop", "-1", "-ss", "0", "-t", f"{dur:.3f}", "-i", fundo]
                tem_audio_bg = _tem_audio(fundo)
        else:
            inp0 = ["-f", "lavfi", "-t", f"{dur:.3f}", "-i",
                    f"color=c=0x080810:s=1080x1920:r=30"]
        inp = inp0 + ["-loop", "1", "-framerate", "30", "-t", f"{dur:.3f}", "-i", png]
        fade_t = min(2.0, max(1.0, dur * 0.30))
        hold_t = min(0.8, max(0.0, dur * 0.08))
        scroll_t = max(0.8, dur - fade_t - hold_t)
        centro = "max(0,(1920-overlay_h)/2)"
        yexpr = (f"if(lt(t,{scroll_t:.3f}),"
                 f"-overlay_h+({centro}+overlay_h)*(1-pow(1-min(t/{scroll_t:.3f},1),2)),"
                 f"{centro})")
        fc = ["[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
              "crop=1080:1920,fps=30,format=yuv420p[bg]",
              f"[1:v]format=rgba,fade=t=in:st=0:d=0.4:alpha=1,"
              f"fade=t=out:st={dur - fade_t:.3f}:d={fade_t:.3f}:alpha=1[cr]",
              f"[bg][cr]overlay=x=0:y='{yexpr}':format=auto[vo]",
              f"[vo]fade=t=out:st={dur - 0.7:.3f}:d=0.7[v]"]
        vol = float(dados.get("volume_fundo", VOLUME_FUNDO)) / 100.0
        afade = f",afade=t=out:st={dur - 0.8:.3f}:d=0.8"
        if tem_audio_bg:
            fc.append(f"[0:a]volume={vol:.3f}{afade}[a]")
        else:
            fc.append(f"anullsrc=r=44100:cl=stereo,atrim=end={dur:.3f}{afade}[a]")
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inp,
               "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "128k", "-t", f"{dur:.3f}", out]
        run_hidden(cmd, check=True)
    return out


def renderizar_final(proj):
    cortes = []
    for f in sorted(os.listdir(os.path.join(proj, "cortes"))):
        if f.lower().endswith(".mp4"):
            cortes.append(os.path.join(proj, "cortes", f))
    if not cortes:
        cortes = renderizar_cortes(proj)
    if not cortes:
        raise ValueError("nenhuma cena renderizada")
    dados = carregar_projeto(proj)
    if dados.get("outro"):
        outro = renderizar_outro(proj)
        if outro:
            cortes.append(outro)
    data = time.strftime("%Y%m%d")
    out = os.path.join(proj, "final",
                       f"001OUT_{limpar_nome(dados.get('titulo'))}_{data}.mp4")
    clips = [(p, 0.0, probe_duration(p)) for p in cortes]
    print(f"  montando final com {len(clips)} clipe(s)...", flush=True)
    render_clips(clips, out, fade=0.3, fade_out=1.2)
    return out


def _pdf_tags(valor):
    from . import tags
    if isinstance(valor, str):
        valor = valor.replace(",", " ").split()
    return tags.normalizar_tags(list(valor or []))


def _pdf_rotulos(valor):
    if isinstance(valor, str):
        valor = valor.replace(",", " ").split()
    out = []
    for x in (valor or []):
        t = str(x).strip().lower()
        if t and t not in out:
            out.append(t)
    return out


def pdf_catalogo(path=PDF_CATALOGO):
    if not os.path.isfile(path):
        return {"arquivos": {}}
    try:
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
        if isinstance(data, dict) and isinstance(data.get("arquivos"), dict):
            return data
    except Exception:
        pass
    return {"arquivos": {}}


def pdf_salvar_catalogo(cat, path=PDF_CATALOGO):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(cat, fp, ensure_ascii=False, indent=2)
    return path


def _pdf_sincronizar(cat):
    if os.path.isdir(PDF_DIR):
        for f in sorted(os.listdir(PDF_DIR)):
            if not f.lower().endswith(".pdf"):
                continue
            item = cat["arquivos"].setdefault(f, {})
            item.setdefault("titulo", os.path.splitext(f)[0])
            item.setdefault("tags", [])
            item.setdefault("rotulos", [])
            item["arquivo"] = f
    return cat


def pdf_adicionar(origem, titulo=None, tags=None, rotulos=None, copiar=True, url=None):
    """Copia (ou registra) um PDF em mbook/pdf e cataloga com tags/rotulos."""
    origem_s = str(origem or "").strip()
    if origem_s.lower().startswith(("http://", "https://")):
        return pdf_baixar(origem_s, titulo=titulo, tags=tags, rotulos=rotulos)
    origem = os.path.abspath(origem_s)
    if not os.path.isfile(origem):
        raise ValueError(f"PDF nao encontrado: {origem}")
    os.makedirs(PDF_DIR, exist_ok=True)
    nome = os.path.basename(origem)
    dest = os.path.join(PDF_DIR, nome)
    if os.path.abspath(dest) != origem and copiar:
        shutil.copy2(origem, dest)
    cat = _pdf_sincronizar(pdf_catalogo())
    item = cat["arquivos"].setdefault(nome, {})
    item["titulo"] = str(titulo or item.get("titulo") or os.path.splitext(nome)[0])
    item["arquivo"] = nome
    item["adicionado_em"] = item.get("adicionado_em") or time.strftime("%Y-%m-%d %H:%M:%S")
    item["tags"] = sorted(set(item.get("tags") or []) | set(_pdf_tags(tags)))
    item["rotulos"] = sorted(set(item.get("rotulos") or []) | set(_pdf_rotulos(rotulos)))
    if url:
        item["url"] = str(url)
    pdf_salvar_catalogo(cat)
    return item


def pdf_baixar(url, nome=None, titulo=None, tags=None, rotulos=None, timeout=90):
    """Baixa um PDF de uma URL (ou do campo 'url' de um item do catalogo) para mbook/pdf."""
    import urllib.error
    alvo = str(url or "").strip()
    cat = _pdf_sincronizar(pdf_catalogo())
    if not alvo.lower().startswith(("http://", "https://")):
        try:
            item = cat["arquivos"][_pdf_achar(cat, alvo)]
            alvo = str(item.get("url") or "").strip()
        except Exception:
            alvo = ""
    if not alvo.lower().startswith(("http://", "https://")):
        raise ValueError(f"URL invalida: {url}")
    os.makedirs(PDF_DIR, exist_ok=True)
    alvo_nome = nome
    if not alvo_nome:
        for k, it in cat["arquivos"].items():
            if str(it.get("url") or "").strip() == alvo:
                alvo_nome = k
                break
    if not alvo_nome:
        base = unquote(os.path.basename(urlsplit(alvo).path)) or "livro.pdf"
        if not base.lower().endswith(".pdf"):
            base += ".pdf"
        alvo_nome = limpar_nome(base, maxlen=90)
    if not alvo_nome.lower().endswith(".pdf"):
        alvo_nome += ".pdf"
    req = urllib.request.Request(alvo, headers={"User-Agent": "Mozilla/5.0 ShortsEdit"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
    except Exception as e:
        raise RuntimeError(f"falha ao baixar PDF de {alvo}: {e}")
    if not data.lstrip().startswith(b"%PDF"):
        raise RuntimeError(f"o link nao retornou um PDF valido: {alvo}")
    dest = os.path.join(PDF_DIR, alvo_nome)
    with open(dest, "wb") as fp:
        fp.write(data)
    integrais = pdf_adicionar(dest, titulo=titulo, tags=tags, rotulos=rotulos, copiar=False,
                              url=alvo)
    cat = pdf_catalogo()
    item = cat["arquivos"].setdefault(alvo_nome, integrais)
    item["url"] = alvo
    item["tamanho_bytes"] = len(data)
    item["baixado_em"] = time.strftime("%Y-%m-%d %H:%M:%S")
    pdf_salvar_catalogo(cat)
    return item


def _pdf_achar(cat, ref):
    ref = str(ref or "").strip()
    if ref in cat["arquivos"]:
        return ref
    for nome, item in cat["arquivos"].items():
        if (os.path.splitext(nome)[0].lower() == ref.lower()
                or str(item.get("titulo") or "").lower() == ref.lower()):
            return nome
    for nome in cat["arquivos"]:
        if ref.lower() in nome.lower():
            return nome
    raise ValueError(f"PDF nao encontrado no catalogo: {ref}")


def pdf_rotular(ref, tags=None, rotulos=None, titulo=None, substituir=False):
    cat = _pdf_sincronizar(pdf_catalogo())
    nome = _pdf_achar(cat, ref)
    item = cat["arquivos"][nome]
    if titulo:
        item["titulo"] = str(titulo)
    if substituir:
        if tags is not None:
            item["tags"] = _pdf_tags(tags)
        if rotulos is not None:
            item["rotulos"] = _pdf_rotulos(rotulos)
    else:
        if tags is not None:
            item["tags"] = sorted(set(item.get("tags") or []) | set(_pdf_tags(tags)))
        if rotulos is not None:
            item["rotulos"] = sorted(set(item.get("rotulos") or []) | set(_pdf_rotulos(rotulos)))
    pdf_salvar_catalogo(cat)
    return item


def pdf_registrar(nome_pdf, titulo=None, tags=None, rotulos=None,
                  premissa=None, trilhas=None, url=None):
    """Registra/atualiza um PDF no catalogo mesmo antes do arquivo existir (conceito/livro)."""
    nome = str(nome_pdf or "").strip()
    if not nome:
        raise ValueError("informe o nome do PDF")
    if not nome.lower().endswith(".pdf"):
        nome += ".pdf"
    cat = _pdf_sincronizar(pdf_catalogo())
    item = cat["arquivos"].setdefault(nome, {})
    item["titulo"] = str(titulo or item.get("titulo") or os.path.splitext(nome)[0])
    item["arquivo"] = nome
    item["adicionado_em"] = item.get("adicionado_em") or time.strftime("%Y-%m-%d %H:%M:%S")
    item["tags"] = sorted(set(item.get("tags") or []) | set(_pdf_tags(tags)))
    item["rotulos"] = sorted(set(item.get("rotulos") or []) | set(_pdf_rotulos(rotulos)))
    if premissa:
        item["premissa"] = str(premissa)
    if trilhas:
        item["trilhas"] = str(trilhas) if isinstance(trilhas, str) else "; ".join(map(str, trilhas))
    if url:
        item["url"] = str(url)
    pdf_salvar_catalogo(cat)
    return item


def pdf_listar(tag=None, rotulo=None, busca=None):
    cat = _pdf_sincronizar(pdf_catalogo())
    itens = []
    for nome, item in sorted(cat["arquivos"].items()):
        item = dict(item)
        item["disponivel"] = os.path.isfile(os.path.join(PDF_DIR, nome))
        if tag and tag not in (item.get("tags") or []):
            continue
        if rotulo and str(rotulo).lower() not in (item.get("rotulos") or []):
            continue
        if busca:
            b = str(busca).lower()
            texto = " ".join([nome, str(item.get("titulo") or ""),
                              " ".join(item.get("tags") or []),
                              " ".join(item.get("rotulos") or [])]).lower()
            if b not in texto:
                continue
        itens.append(dict(item))
    return itens


def main(argv=None):
    from . import paths
    paths.init_workdir()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("uso: python -m shortsedit.mbook novo --titulo T --texto roteiro.txt "
              "[--fundo videos/broll.mp4] [--volume 20] [--alvo 300] [--voz Nome] "
              "[--cortes] [--final]")
        return
    if argv[0] in ("render", "renderizar", "final"):
        ref = argv[1] if len(argv) > 1 and not argv[1].startswith("--") else ""
        cortes = "--sem-cortes" not in argv
        outro = "--sem-outro" not in argv
        final = "--sem-final" not in argv
        res = renderizar_projeto(ref or None, cortes=cortes, outro=outro, final=final)
        print("renderizado:", res)
        return
    if argv[0] == "pdf":
        sub = argv[1] if len(argv) > 1 else "listar"
        if sub in ("listar", "list"):
            tag = argv[argv.index("--tag") + 1] if "--tag" in argv else None
            rot = argv[argv.index("--rotulo") + 1] if "--rotulo" in argv else None
            busca = argv[argv.index("--busca") + 1] if "--busca" in argv else None
            for it in pdf_listar(tag=tag, rotulo=rot, busca=busca):
                print(f"{it['arquivo']} | {it.get('titulo')} | tags: {' '.join(it.get('tags') or [])}"
                      f" | rotulos: {', '.join(it.get('rotulos') or [])}")
            return
        if sub in ("baixar", "download", "url"):
            alvo = ""
            if len(argv) > 2 and argv[2].startswith("http"):
                alvo = argv[2]
            elif "--url" in argv:
                alvo = argv[argv.index("--url") + 1]
            elif len(argv) > 2:
                alvo = argv[2]
            nome = argv[argv.index("--nome") + 1] if "--nome" in argv else None
            tags = argv[argv.index("--tags") + 1] if "--tags" in argv else None
            rot = argv[argv.index("--rotulos") + 1] if "--rotulos" in argv else None
            titulo = argv[argv.index("--titulo") + 1] if "--titulo" in argv else None
            print(pdf_baixar(alvo, nome=nome, titulo=titulo, tags=tags, rotulos=rot))
            return
        if sub in ("add", "adicionar"):
            origem = argv[2] if len(argv) > 2 else ""
            tags = argv[argv.index("--tags") + 1] if "--tags" in argv else None
            rot = argv[argv.index("--rotulos") + 1] if "--rotulos" in argv else None
            titulo = argv[argv.index("--titulo") + 1] if "--titulo" in argv else None
            print(pdf_adicionar(origem, titulo=titulo, tags=tags, rotulos=rot))
            return
        if sub in ("rotular", "label"):
            ref = argv[2] if len(argv) > 2 else ""
            tags = argv[argv.index("--tags") + 1] if "--tags" in argv else None
            rot = argv[argv.index("--rotulos") + 1] if "--rotulos" in argv else None
            subst = "--substituir" in argv
            print(pdf_rotular(ref, tags=tags, rotulos=rot, substituir=subst))
            return
        print("uso: python -m shortsedit.mbook pdf add arquivo.pdf [--tags '#x #y'] "
              "[--rotulos 'fonte,roteiro'] | pdf listar [--tag #x] [--rotulo y] | "
              "pdf rotular arquivo --tags '#x' --rotulos 'y' [--substituir]")
        return
    if argv[0] == "novo":
        args = {}
        i = 1
        while i < len(argv):
            if argv[i] == "--cortes":
                args["cortes"] = True
                i += 1
            elif argv[i] == "--final":
                args["final"] = True
                i += 1
            elif i + 1 < len(argv):
                args[argv[i].lstrip("-")] = argv[i + 1]
                i += 2
            else:
                i += 1
        titulo = args.get("titulo") or "Videobook"
        if args.get("texto") and os.path.isfile(args["texto"]):
            with open(args["texto"], encoding="utf-8") as fp:
                texto = fp.read()
        else:
            texto = args.get("texto") or ""
        cenas = dividir_texto(texto, alvo_s=float(args.get("cena_s", 22)))
        proj, dados = criar_projeto(
            titulo, cenas, fundo_padrao=args.get("fundo"),
            volume_fundo=float(args.get("volume", VOLUME_FUNDO)),
            duracao_alvo_s=float(args.get("alvo", DURACAO_ALVO)), voz=args.get("voz"))
        print(f"{len(cenas)} cena(s) | {dados['duracao_total_s']:.0f}s -> {proj}")
        if dados.get("aviso"):
            print("Aviso:", dados["aviso"])
        if args.get("cortes") or args.get("final"):
            outs = renderizar_cortes(proj)
            print(f"{len(outs)} corte(s) -> {os.path.join(proj, 'cortes')}")
            if args.get("final"):
                print("final:", renderizar_final(proj))


if __name__ == "__main__":
    main()
