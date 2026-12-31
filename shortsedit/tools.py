"""Ferramentas que a IA pode chamar para ler/corrigir o workspace e gerar trechos."""
import json
import os
import time

from .workspace import Workspace

DEFINICOES = """Ferramentas disponiveis. Para chamar uma ferramenta responda SOMENTE com um bloco
```json
{"ferramenta": "nome", "args": {...}}
```
(o resultado sera enviado de volta e depois voce responde ao usuario):
- workspace_listar {"prefixo": ""} -> lista arquivos de texto do workspace
- workspace_ler {"caminho": "meta/tags.json", "limite": 4000} -> le um arquivo
- workspace_buscar {"termo": "texto"} -> procura arquivos que contem o termo
- workspace_validar {} -> aponta problemas (json invalido, links/tags/trechos/roteiros)
- workspace_escrever {"caminho": "...", "conteudo": "..."} -> grava (faz backup antes)
- listar_videos {} -> videos locais (arquivo, titulo, duracao, tags)
- buscar_youtube {"busca": "nome da musica/artista", "limite": 5} -> resultados do YouTube (id, titulo, duracao, url, canal) sem baixar
- baixar_video {"url": "https://www.youtube.com/watch?v=..."} ou {"busca": "...", "inicio": 0, "fim": 15}
  -> baixa o video inteiro (sem inicio/fim) ou so o trecho; use busca_youtube antes se nao tiver a URL;
  o download pode demorar; o video entra em videos/ (tipo ENT)
- mbook_criar {"titulo": "Nome", "livro": "titulo/pdf do catalogo (opcional)",
  "texto": "roteiro narrado (~4000-4500 chars p/ ~5 min Kwai)",
  "fundo": "videos/broll.mp4", "fundo2": "videos/broll2.mp4 (opcional)",
  "volume_fundo": 20, "duracao_alvo_s": 300,
  "voz": "", "renderizar": false, "legendas": true, "marca_info": true, "outro_s": 8,
  "fundo_escuro": "videos/fundo_escuro.mp4",
  "lido": "Lido neste video: ...", "falta_ler": "Falta ler: ...", "continuar": true,
  "tipo_encerramento": "fechamento|continua", "parte": 1, "total_partes": 5,
  "proxima_parte": 2}
  (por padrao reserva 5-15s de outro: fundo escuro/gradiente + creditos descendo com o livro,
  lido/falta ler, convite para o proximo video e "Feito com ShortsEdit"; outro_s=0 desliga)
  -> cria mbook/<projeto>/ com roteiro.json/.md e narracao TTS por cena; renderizar=true
  gera os cortes mp4 (cortes/) e o final (final/) — use true quando o usuario pedir o
  videobook pronto (pode demorar); cada cena pode vir em "cenas": [{"texto": "...",
  "texto_tela": "..."}]; se so vier "texto", divide automaticamente em cenas (~22s)
- mbook_pdf {"acao": "listar|adicionar|registrar|rotular|baixar", "arquivo": "caminho/nome.pdf",
  "url": "https://.../livro.pdf", "tags": ["#acao", "#historia"], "rotulos": ["fonte", "capitulo"],
  "titulo": "...", "substituir": false}
  -> PDFs ficam em mbook/pdf com catalogo.json; "baixar" baixa o PDF do link (ou da 'url' de um
  item do catalogo) para mbook/pdf; "adicionar" copia o PDF e cataloga; "registrar" cataloga o
  conceito/livro sem PDF ainda (com premissa/trilhas/url); "rotular" adiciona/substitui tags e
  rotulos; "listar" filtra por tag/rotulo/busca
- mbook_render {"projeto": "mbook/<projeto>", "livro": "titulo/pdf (alternativa)",
  "cortes": true, "outro": true, "final": true}
  -> renderiza o video final de um projeto mbook JA EXISTENTE (sem refazer TTS/roteiro):
  cortes mp4 por cena, outro escuro com creditos e mp4 final concatenado; use quando o
  usuario pedir "renderize/gera o final do videobook X" ou para refazer so os mp4.
  (O projeto tambem ganha um template render_final.py editavel na pasta do livro.)
- gerar_trechos_lote {"video": "videos/arquivo.mp4", "modo": "capitulos|tempo|cenas|manual",
  "duracao": 10, "passo": 10, "inicio": 0, "duracao_max": 10, "faixas": [[inicio, fim, "texto"]],
  "renderizar": true}
  -> gera os arquivos de trecho em trechos/ (modo manual usa "faixas"; modo tempo/cenas usa
  duracao/passo/inicio; capitulos usa duracao_max=0/omitido para capitulo inteiro).
  "renderizar": true gera TAMBEM o mp4 do corte; use true quando o usuario pedir um corte/video
  pronto (1 a 6 trechos) e false em lotes grandes so de catalogo.
NUNCA invente nomes/ids de arquivos, pastas ou videos: para ver o que existe chame
listar_videos, workspace_listar ou workspace_buscar; para procurar/baixar algo externo chame
buscar_youtube e depois baixar_video com a URL escolhida. NAO responda com tutoriais/passos
manuais citando ferramentas: execute a ferramenta. Nao crie pastas ficticias (ex.: workspace/);
use exatamente os caminhos reais retornados.
IMPORTANTE: quando o usuario pedir para CRIAR/GERAR/FAZER/SEPARAR trechos (ou executar cortes),
NAO responda apenas com sugestoes: chame gerar_trechos_lote (use listar_videos ou workspace_buscar
se precisar escolher o video/faixa; se faltar dado essencial como qual video, pergunte antes).
So diga que "gerou o corte/video" se o resultado tiver "renderizados" > 0 / "mp4"; se o resultado
disse apenas json, informe que os trechos foram catalogados e que falta renderizar (renderizar=true
ou botao Renderizar selecionados).
"""


def _fmt(valor):
    if isinstance(valor, (dict, list)):
        return json.dumps(valor, ensure_ascii=False, indent=2)
    return str(valor)


def _ws(ws=None):
    if ws is None:
        ws = Workspace(".")
        ws.carregar()
    return ws


def _achar_video(arg):
    from .menu import video_title
    exts = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
    arg = str(arg or "").strip().strip('"')
    if arg and os.path.isfile(arg):
        return arg
    if os.path.isdir("videos"):
        arquivos = [os.path.join("videos", f) for f in sorted(os.listdir("videos"))
                    if f.lower().endswith(exts)]
        for a in arquivos:
            if os.path.basename(a) == arg or os.path.splitext(os.path.basename(a))[0] == arg:
                return a
        alvo = arg.lower()
        for a in arquivos:
            ttl = (video_title(a) or "").lower()
            if ttl and alvo and (alvo in ttl or ttl in alvo):
                return a
        for a in arquivos:
            if alvo and alvo in os.path.basename(a).lower():
                return a
    raise ValueError(f"video nao encontrado: {arg}")


def listar_videos(ws=None):
    from .menu import video_title
    from . import tags
    ws = _ws(ws)
    ws.sincronizar()
    dados_tags = tags.carregar()
    exts = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
    out = []
    if os.path.isdir("videos"):
        for f in sorted(os.listdir("videos")):
            if not f.lower().endswith(exts):
                continue
            p = os.path.join("videos", f)
            tgs = tags.tags_para(p, dados_tags)
            ttl = video_title(p) or ""
            out.append({"arquivo": p.replace("\\", "/"), "titulo": ttl,
                        "tags": tgs})
    return out


def buscar_youtube(args):
    import yt_dlp
    from .ytmeta import QuietLogger, js_runtime_opts
    args = args or {}
    q = str(args.get("busca") or args.get("query") or "").strip()
    if not q:
        return "ERRO: informe 'busca'"
    limite = max(1, min(int(args.get("limite", 5) or 5), 10))
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True,
            "extract_flat": "in_playlist", "logger": QuietLogger(), **js_runtime_opts()}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limite}:{q}", download=False)
    out = []
    for e in (info or {}).get("entries") or []:
        if not e:
            continue
        vid = e.get("id")
        out.append({"id": vid, "titulo": e.get("title") or "",
                    "duracao_s": e.get("duration"),
                    "canal": e.get("channel") or e.get("uploader") or "",
                    "url": e.get("webpage_url") or (f"https://www.youtube.com/watch?v={vid}" if vid else None)})
    return out or "nenhum resultado"


def baixar_video(args, ws=None):
    from .ytmeta import fetch as yt_fetch, save_record
    from .ytclip import download_clip
    args = args or {}
    url = str(args.get("url") or "").strip()
    if not url and args.get("id"):
        url = f"https://www.youtube.com/watch?v={args['id']}"
    if not url and args.get("busca"):
        res = buscar_youtube({"busca": args.get("busca"), "limite": 1})
        if not isinstance(res, list) or not res:
            return "ERRO: nao encontrei resultado para a busca"
        url = res[0].get("url")
    if not url:
        return "ERRO: informe 'url' ou 'busca'"
    rec = yt_fetch(url)
    save_record(rec)
    dur = float(rec.get("duration_s") or 0)
    if args.get("inicio") is None and args.get("fim") is None:
        out = download_clip(url, 0.0, dur, rec, full=True)
    else:
        ini = float(args.get("inicio", 0) or 0)
        fim = float(args.get("fim", min(ini + 10.0, dur)) or min(ini + 10.0, dur))
        out = download_clip(url, ini, fim, rec, full=False)
    if ws is not None:
        ws.sincronizar()
    return {"arquivo": out, "titulo": rec.get("title"), "id": rec.get("id"),
            "url": url}


def validar(ws=None):
    ws = _ws(ws)
    ws.sincronizar()
    problemas = []
    for rel in ws.listar():
        if rel.endswith(".json"):
            try:
                data = json.loads(ws.ler(rel) or "")
            except Exception as e:
                problemas.append(f"{rel}: JSON invalido ({e})")
                continue
            if rel.startswith("trechos/") and isinstance(data, dict):
                for k in ("video", "start", "end"):
                    if k not in data:
                        problemas.append(f"{rel}: campo '{k}' ausente")
                try:
                    if float(data.get("end", 0)) <= float(data.get("start", 0)):
                        problemas.append(f"{rel}: fim <= inicio")
                except Exception:
                    problemas.append(f"{rel}: start/end invalidos")
                v = str(data.get("video") or "")
                if v and not (os.path.isfile(v) or os.path.isfile(os.path.join("videos", os.path.basename(v)))):
                    problemas.append(f"{rel}: video referenciado nao existe ({v})")
            if rel.startswith("meta/roteiros/") and isinstance(data, dict):
                plan = data.get("plano") if isinstance(data.get("plano"), dict) else data
                for i, c in enumerate(plan.get("clipes") or [], 1):
                    fonte = c.get("fonte") or c.get("video") or c.get("arquivo") or ""
                    if fonte and not (os.path.isfile(fonte) or os.path.isfile(
                            os.path.join("videos", os.path.basename(fonte)))):
                        problemas.append(f"{rel}: clipe {i} aponta fonte inexistente ({fonte})")
                try:
                    from . import tags
                    pedido = data.get("pedido") or ""
                    for p in tags.conflitos_do_plano(plan, pedido):
                        problemas.append(f"{rel}: {p}")
                except Exception:
                    pass
            if rel.startswith("meta/youtube/") and rel != "meta/youtube/index.json":
                if isinstance(data, dict):
                    if not data.get("id") or not data.get("title"):
                        problemas.append(f"{rel}: metadado sem id/title")
                    thumb = data.get("thumbnail")
                    if thumb and not os.path.isfile(thumb):
                        problemas.append(f"{rel}: thumbnail nao existe ({thumb})")
    links_path = "meta/links.json"
    if links_path in ws.arquivos:
        try:
            lk = json.loads(ws.ler(links_path) or "{}")
            for arq in (lk.get("arquivos") or {}):
                if not (os.path.isfile(os.path.join("videos", arq)) or
                        os.path.isfile(os.path.join("trechos", arq)) or
                        any(arq == os.path.basename(p) for p in ws.listar("trechos/"))):
                    problemas.append(f"meta/links.json: arquivo registrado nao existe ({arq})")
        except Exception:
            pass
    return problemas or ["OK: nenhum problema encontrado"]


def gerar_trechos_lote(args, ws=None):
    from . import trechos
    ws = _ws(ws)
    args = args or {}
    video = _achar_video(args.get("video") or args.get("fonte") or args.get("arquivo"))
    modo = str(args.get("modo") or "tempo").lower()
    folder_prev = trechos._trecho_folder(video, None)
    antes = {}
    if os.path.isdir(folder_prev):
        for f in os.listdir(folder_prev):
            if f.endswith(".json"):
                p = os.path.join(folder_prev, f)
                try:
                    antes[p] = os.stat(p).st_mtime_ns
                except OSError:
                    pass
    if modo in ("capitulo", "capitulos", "chapters"):
        dur_max = args.get("duracao_max", args.get("duracao"))
        folder, n = trechos.make_trechos_capitulos(video, duracao_max=dur_max or None)
    elif modo in ("cena", "cenas"):
        folder, n = trechos.make_trechos_tempo(
            video, dur=float(args.get("duracao", 8) or 8),
            inicio=float(args.get("inicio", 0) or 0), usar_cenas=True)
    elif modo in ("manual",):
        faixas = args.get("faixas") or []
        folder, n = trechos.make_trechos_manual(video, faixas)
    elif modo in ("letra",) and args.get("lrc"):
        folder, n = trechos.make_trechos(video, args["lrc"])
    else:
        dur = float(args.get("duracao", 8) or 8)
        passo = float(args.get("passo", dur) or dur)
        inicio = float(args.get("inicio", 0) or 0)
        folder, n = trechos.make_trechos_tempo(video, dur=dur, passo=passo, inicio=inicio)
    res = {"pasta": folder, "trechos": n, "video": video, "modo": modo}
    renderizar = args.get("renderizar", False)
    if isinstance(renderizar, str):
        renderizar = renderizar.strip().lower() in ("1", "true", "sim", "s", "yes")
    if renderizar and n > 0:
        from .menu import render_trecho_mp4
        renderizados, erros = [], []
        for f in sorted(os.listdir(folder)):
            if not f.endswith(".json"):
                continue
            p = os.path.join(folder, f)
            try:
                if p in antes and antes[p] == os.stat(p).st_mtime_ns:
                    continue
                with open(p, encoding="utf-8") as fp:
                    rec = json.load(fp)
                rec["_path"] = p
                out = render_trecho_mp4([rec])
                renderizados.append(os.path.basename(out))
            except Exception as e:
                erros.append(f"{f}: {e}")
        res["renderizados"] = len(renderizados)
        res["mp4"] = renderizados
        if erros:
            res["erros"] = erros
    else:
        res["aviso"] = ("apenas json dos trechos; mp4 nao renderizado "
                        "(passe renderizar=true para gerar o corte em video)")
    ws.sincronizar()
    return res


def mbook_criar(args, ws=None):
    from . import mbook
    args = args or {}
    livro = str(args.get("livro") or args.get("pdf") or "").strip() or None
    titulo = str(args.get("titulo") or "").strip()
    if livro:
        try:
            cat = mbook.pdf_catalogo()
            nome = mbook._pdf_achar(cat, livro)
            item = cat["arquivos"].get(nome) or {}
            titulo = titulo or str(item.get("titulo") or os.path.splitext(nome)[0])
            livro = str(item.get("titulo") or os.path.splitext(nome)[0])
        except Exception:
            titulo = titulo or livro
    titulo = titulo or "Videobook"
    cenas = args.get("cenas")
    if not cenas:
        texto = args.get("texto") or args.get("roteiro") or ""
        cenas = mbook.dividir_texto(texto, alvo_s=float(args.get("cena_s", 22) or 22))
    if not cenas:
        return "ERRO: informe 'texto' ou 'cenas'"
    fundo = str(args.get("fundo") or args.get("fundo_padrao") or "").strip() or None
    if fundo and not os.path.isfile(fundo):
        try:
            fundo = _achar_video(fundo)
        except Exception as e:
            return f"ERRO: {e}"
    fundo2 = str(args.get("fundo2") or args.get("fundo_alternativo") or "").strip() or None
    if fundo2 and not os.path.isfile(fundo2):
        try:
            fundo2 = _achar_video(fundo2)
        except Exception:
            fundo2 = None
    outro_arg = args.get("outro")
    if outro_arg is None:
        if args.get("sem_outro"):
            outro_arg = False
        else:
            outro_arg = {}
    if isinstance(outro_arg, dict):
        outro_arg = dict(outro_arg)
        for k_dst, k_src in (("duracao_s", "outro_s"), ("fundo_escuro", "fundo_escuro"),
                             ("lido", "lido"), ("falta_ler", "falta_ler"),
                             ("continuar", "continuar"),
                             ("tipo_encerramento", "tipo_encerramento"),
                             ("parte", "parte"), ("total_partes", "total_partes"),
                             ("proxima_parte", "proxima_parte")):
            if k_src in args and k_src not in outro_arg:
                outro_arg[k_dst] = args[k_src]
        if args.get("outro_s") == 0:
            outro_arg = False
    proj, dados = mbook.criar_projeto(
        titulo, cenas, fundo_padrao=fundo,
        volume_fundo=float(args.get("volume_fundo", args.get("volume", mbook.VOLUME_FUNDO))),
        duracao_alvo_s=float(args.get("duracao_alvo_s", args.get("alvo", mbook.DURACAO_ALVO))),
        voz=args.get("voz"),
        forcar_audio=bool(args.get("forcar_audio", False)), livro=livro, outro=outro_arg,
        legendas=bool(args.get("legendas", True)), fundo2=fundo2,
        marca_info=args.get("marca_info", True))
    if livro:
        try:
            cat = mbook.pdf_catalogo()
            nome = mbook._pdf_achar(cat, livro)
            cat["arquivos"][nome]["projeto"] = proj.replace("\\", "/")
            mbook.pdf_salvar_catalogo(cat)
        except Exception:
            pass
    res = {"projeto": proj, "duracao_total_s": dados["duracao_total_s"],
           "cenas": len(dados["cenas"]), "aviso": dados.get("aviso")}
    renderizar = args.get("renderizar", False)
    if isinstance(renderizar, str):
        renderizar = renderizar.strip().lower() in ("1", "true", "sim", "s", "yes")
    if renderizar:
        cortes = mbook.renderizar_cortes(proj)
        final = mbook.renderizar_final(proj)
        res["cortes"] = [os.path.basename(c) for c in cortes]
        res["final"] = final
    if ws is not None:
        ws.sincronizar()
    return res


def mbook_pdf(args, ws=None):
    from . import mbook
    args = args or {}
    acao = str(args.get("acao") or "listar").lower()
    if acao in ("listar", "list", "buscar"):
        return mbook.pdf_listar(tag=args.get("tag"), rotulo=args.get("rotulo"),
                                busca=args.get("busca"))
    if acao in ("registrar", "conceito", "catalogar"):
        item = mbook.pdf_registrar(
            args.get("arquivo") or args.get("nome") or args.get("titulo") or "",
            titulo=args.get("titulo"), tags=args.get("tags"),
            rotulos=args.get("rotulos") or args.get("rotulos_pdf"),
            premissa=args.get("premissa"), trilhas=args.get("trilhas"),
            url=args.get("url"))
        if ws is not None:
            ws.sincronizar()
        return item
    if acao in ("baixar", "download", "url"):
        alvo = (args.get("url") or args.get("link") or args.get("arquivo")
                or args.get("nome") or "")
        item = mbook.pdf_baixar(alvo, nome=args.get("nome_arquivo"),
                                titulo=args.get("titulo"), tags=args.get("tags"),
                                rotulos=args.get("rotulos") or args.get("rotulos_pdf"))
        if ws is not None:
            ws.sincronizar()
        return item
    if acao in ("adicionar", "add", "importar"):
        arq = str(args.get("arquivo") or args.get("origem") or args.get("url") or "")
        if not os.path.isfile(arq) and args.get("titulo"):
            item = mbook.pdf_registrar(
                args.get("arquivo") or args.get("titulo"), titulo=args.get("titulo"),
                tags=args.get("tags"), rotulos=args.get("rotulos") or args.get("rotulos_pdf"),
                premissa=args.get("premissa"), trilhas=args.get("trilhas"))
        else:
            item = mbook.pdf_adicionar(
                arq, titulo=args.get("titulo"), tags=args.get("tags"),
                rotulos=args.get("rotulos") or args.get("rotulos_pdf"))
        if ws is not None:
            ws.sincronizar()
        return item
    if acao in ("rotular", "label", "tags"):
        item = mbook.pdf_rotular(
            args.get("arquivo") or args.get("nome") or "",
            tags=args.get("tags"), rotulos=args.get("rotulos") or args.get("rotulos_pdf"),
            titulo=args.get("titulo"), substituir=bool(args.get("substituir", False)))
        if ws is not None:
            ws.sincronizar()
        return item
    return "ERRO: acao invalida (use listar, adicionar ou rotular)"


def executar(nome, args=None, ws=None):
    args = args or {}
    ws = _ws(ws)
    nome = str(nome or "").strip()
    if nome in ("workspace_listar", "listar_arquivos"):
        return ws.listar(args.get("prefixo", ""))
    if nome in ("workspace_ler", "ler_arquivo"):
        txt = ws.ler(args.get("caminho") or args.get("path") or "")
        if txt is None:
            return "ERRO: arquivo nao encontrado no workspace"
        limite = int(args.get("limite", 4000) or 4000)
        return txt if len(txt) <= limite else txt[:limite] + f"\n... (truncado; {len(txt)} chars)"
    if nome in ("workspace_buscar", "buscar"):
        termo = args.get("termo") or args.get("texto") or ""
        return [{"caminho": p, "trecho": (ws.ler(p) or "")[:120]}
                for p in ws.buscar(termo)[:30]]
    if nome in ("workspace_validar", "validar"):
        return validar(ws)
    if nome in ("workspace_escrever", "escrever"):
        rel = str(args.get("caminho") or args.get("path") or "").replace("\\", "/")
        if not ws._permitido(rel):
            return "ERRO: caminho nao permitido (fora do workspace/segredo)"
        ws.backup("antes_ia")
        ws.escrever(rel, args.get("conteudo", args.get("texto", "")), origem="ia")
        return f"OK: gravado {rel}"
    if nome in ("listar_videos", "videos"):
        return listar_videos(ws)
    if nome in ("buscar_youtube", "youtube_buscar"):
        return buscar_youtube(args)
    if nome in ("baixar_video", "baixar", "download_video"):
        return baixar_video(args, ws)
    if nome in ("gerar_trechos_lote", "gerar_trechos"):
        return gerar_trechos_lote(args, ws)
    if nome in ("mbook_criar", "videobook"):
        return mbook_criar(args, ws)
    if nome in ("mbook_pdf", "pdf_catalogo"):
        return mbook_pdf(args, ws)
    if nome in ("mbook_render", "mbook_final", "renderizar_final"):
        from . import mbook
        res = mbook.renderizar_projeto(
            args.get("projeto") or args.get("path"), titulo=args.get("titulo"),
            livro=args.get("livro") or args.get("pdf"),
            cortes=bool(args.get("cortes", True)), outro=bool(args.get("outro", True)),
            final=bool(args.get("final", True)))
        if ws is not None:
            ws.sincronizar()
        return res
    return f"ERRO: ferramenta desconhecida '{nome}'"


# compatibilidade com o helper antigo
def _achar_video_simples(arg):
    return _achar_video(arg)
