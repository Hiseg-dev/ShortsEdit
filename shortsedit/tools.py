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
- gerar_trechos_lote {"video": "videos/arquivo.mp4", "modo": "capitulos|tempo|cenas|manual",
  "duracao": 10, "passo": 10, "inicio": 0, "duracao_max": 10, "faixas": [[inicio, fim, "texto"]],
  "renderizar": true}
  -> gera os arquivos de trecho em trechos/ (modo manual usa "faixas"; modo tempo/cenas usa
  duracao/passo/inicio; capitulos usa duracao_max=0/omitido para capitulo inteiro).
  "renderizar": true gera TAMBEM o mp4 do corte; use true quando o usuario pedir um corte/video
  pronto (1 a 6 trechos) e false em lotes grandes so de catalogo.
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
    if nome in ("gerar_trechos_lote", "gerar_trechos"):
        return gerar_trechos_lote(args, ws)
    return f"ERRO: ferramenta desconhecida '{nome}'"


# compatibilidade com o helper antigo
def _achar_video_simples(arg):
    return _achar_video(arg)
