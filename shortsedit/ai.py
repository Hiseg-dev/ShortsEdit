"""Agente de IA do ShortsEdit: chat criativo sobre videos, letras e metadados.

Suporta API remota compativel com OpenAI (token) e Llama local (llama-server ou
Ollama, tambem compativeis com /v1/chat/completions).
"""
import copy
import json
import os
import re
import subprocess
import sys

from . import roteiros, tags
from .editor import (AUDIO_STYLES, PRESETS, TEXT_ANIMS, TEXT_COLORS, TEXT_FONTS,
                     TEXT_ORIENTATIONS, TEXT_POSITIONS, TEXT_STYLES)

CONFIG_PATH = "ai_config.json"
VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".m4v")

DEFAULT_PROVIDERS = {
    "local": {"base_url": "http://127.0.0.1:8080/v1", "api_key": "no-key", "model": "local-model"},
    "openai": {"base_url": "https://api.openai.com/v1", "api_key": "", "model": "gpt-4o-mini"},
    "deepseek": {"base_url": "https://api.deepseek.com/v1", "api_key": "", "model": "deepseek-chat"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "api_key": "", "model": "gemini-2.0-flash"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "api_key": "", "model": "auto"},
}
DEFAULT_CONFIG = {"mode": "local", "providers": copy.deepcopy(DEFAULT_PROVIDERS)}

SYSTEM_PROMPT = """Voce e o assistente criativo do ShortsEdit, um editor de videos para status (9:16).
Voce tem acesso ao contexto abaixo: videos locais (arquivos e duracoes), titulos/thumbnails baixados do YouTube,
trechos com letra (json com inicio/fim/texto), letras sincronizadas (.lrc) e recursos do editor.
Ajude o usuario a criar conteudo: sugira dublagem/roteiro, trechos com rimas e refrao (usando os tempos do .lrc quando houver),
musicas tematicas para baixar (titulo + artista), ideias de mixagem combinando os efeitos disponiveis
(filtros de cor: %s; zoom: in/pan; moldura: borda; texturas: grao/luz; estilo do texto: %s;
fontes: %s; cores do texto: %s; posicao do texto: %s; orientacao: %s; animacao: %s;
estilos de audio: %s; ciclo de efeitos 10/15/20s; split; avatar; thumb).
Quando faltar uma fonte, sugira o que baixar (titulo/busca concreta) junto com o trecho a usar
(inicio-fim em mm:ss ou segundos), se achar necessario.
Responda em portugues do Brasil, curto e pratico, com sugestoes acionaveis (ex.: inicio-fim em segundos).""" % (
    ", ".join(PRESETS), ", ".join(TEXT_STYLES), ", ".join(TEXT_FONTS), ", ".join(TEXT_COLORS),
    ", ".join(TEXT_POSITIONS), ", ".join(TEXT_ORIENTATIONS), ", ".join(TEXT_ANIMS),
    ", ".join(AUDIO_STYLES))


def load_config(path=CONFIG_PATH):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fp:
                user = json.load(fp)
        except Exception as e:
            raise RuntimeError(f"ai_config.json invalido: {e}")
        if isinstance(user.get("providers"), dict):
            cfg["mode"] = user.get("mode", cfg["mode"])
            for name, p in user["providers"].items():
                if not isinstance(p, dict):
                    continue
                base = dict(DEFAULT_PROVIDERS.get(name, {"base_url": "", "api_key": "", "model": ""}))
                base.update(p)
                cfg["providers"][name] = base
        else:  # formato antigo: {mode, local:{...}, api:{...}}
            cfg["mode"] = user.get("mode", "local")
            for key in ("local", "api"):
                if isinstance(user.get(key), dict):
                    cfg["providers"][key] = {"base_url": "", "api_key": "", "model": "", **user[key]}
    if os.environ.get("SHORTSEDIT_AI_PROVIDER"):
        cfg["mode"] = os.environ["SHORTSEDIT_AI_PROVIDER"]
    if os.environ.get("SHORTSEDIT_AI_MODE"):
        cfg["mode"] = os.environ["SHORTSEDIT_AI_MODE"]
    prov = cfg["providers"].get(cfg.get("mode", "local"))
    if prov is not None:
        if os.environ.get("SHORTSEDIT_AI_BASE"):
            prov["base_url"] = os.environ["SHORTSEDIT_AI_BASE"]
        if os.environ.get("SHORTSEDIT_AI_MODEL"):
            prov["model"] = os.environ["SHORTSEDIT_AI_MODEL"]
        if os.environ.get("SHORTSEDIT_API_KEY"):
            prov["api_key"] = os.environ["SHORTSEDIT_API_KEY"]
    return cfg


def active(cfg=None):
    cfg = cfg or load_config()
    mode = cfg.get("mode", "local")
    p = (cfg.get("providers") or {}).get(mode)
    if p is None:
        nomes = ", ".join(cfg.get("providers") or {}) or "nenhum"
        raise RuntimeError(f"provedor '{mode}' nao existe em ai_config.json (disponiveis: {nomes})")
    return mode, p.get("base_url", ""), p.get("api_key") or "no-key", (p.get("model") or "auto")


def _duration(path):
    try:
        from .winutil import check_output
        out = check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            text=True, timeout=20)
        return float(out.strip())
    except Exception:
        return 0.0


def _video_id(path):
    try:
        from . import links
        return links.id_do_arquivo(path)
    except Exception:
        return os.path.splitext(os.path.basename(path))[0].split("_")[0]


def _meta_path_video(path):
    try:
        from . import links
        return links.meta_do_video(path)
    except Exception:
        return None


def _yt_title(path):
    j = _meta_path_video(path)
    if j and os.path.isfile(j):
        try:
            with open(j, encoding="utf-8") as fp:
                return json.load(fp).get("title")
        except Exception:
            return None
    return None


def _yt_desc(path, limite=140):
    j = _meta_path_video(path)
    if j and os.path.isfile(j):
        try:
            with open(j, encoding="utf-8") as fp:
                d = " ".join(str(json.load(fp).get("description") or "").split())
            return d[:limite] if d else None
        except Exception:
            return None
    return None


def build_context(max_lyric_chars=2500):
    parts = []
    vids = []
    for folder in ("videos", "."):
        if os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                p = os.path.join(folder, f) if folder != "." else f
                if f.lower().endswith(VIDEO_EXTS) and os.path.isfile(p):
                    vids.append(p)
    lines = []
    dados_tags = tags.carregar()
    for p in vids:
        ttl = _yt_title(p)
        tgs = tags.tags_para(p, dados_tags)
        lines.append(f"- {os.path.basename(p)} | {_duration(p):.0f}s" + (f" | titulo: {ttl}" if ttl else "")
                     + (f" | tags: {' '.join(tgs)}" if tgs else ""))
    if lines:
        parts.append("## Videos locais\n" + "\n".join(lines))

    trechos = {}
    if os.path.isdir("trechos"):
        for root, _, files in os.walk("trechos"):
            js = [f for f in files if f.endswith(".json")]
            if not js:
                continue
            folder = os.path.basename(root)
            texts = []
            for f in sorted(js)[:6]:
                try:
                    with open(os.path.join(root, f), encoding="utf-8") as fp:
                        r = json.load(fp)
                    texts.append(f"{r['start']:.0f}-{r['end']:.0f}s: {r['text'][:60]}")
                except Exception:
                    pass
            trechos[folder] = (len(js), texts)
    if trechos:
        out = []
        for folder, (n, texts) in trechos.items():
            out.append(f"- {folder} ({n} trechos)")
            out += [f"    {t}" for t in texts]
        parts.append("## Trechos com letra\n" + "\n".join(out))

    lyr_dir = os.path.join("meta", "lyrics")
    if os.path.isdir(lyr_dir):
        out = []
        for f in sorted(os.listdir(lyr_dir)):
            if not f.endswith(".json"):
                continue
            try:
                with open(os.path.join(lyr_dir, f), encoding="utf-8") as fp:
                    r = json.load(fp)
            except Exception:
                continue
            head = f"- {r.get('artistName')} - {r.get('trackName')} ({r.get('duration')}s)"
            out.append(head)
            plain = (r.get("plainLyrics") or "").strip()
            if plain:
                out.append("  letra: " + plain[:max_lyric_chars].replace("\n", " / "))
        if out:
            parts.append("## Letras (LRCLIB)\n" + "\n".join(out))

    pdf_cat = os.path.join("mbook", "pdf", "catalogo.json")
    if os.path.isfile(pdf_cat):
        try:
            with open(pdf_cat, encoding="utf-8") as fp:
                pdfs = (json.load(fp) or {}).get("arquivos") or {}
            linhas = []
            for nome, it in sorted(pdfs.items()):
                if not isinstance(it, dict):
                    continue
                tgs = " ".join(it.get("tags") or [])
                rots = ", ".join(it.get("rotulos") or [])
                pre = str(it.get("premissa") or "").replace("\n", " ")[:160]
                trl = str(it.get("trilhas") or "").replace("\n", " ")[:120]
                linhas.append(f"- {nome} | {it.get('titulo') or ''}"
                              + (f" | tags: {tgs}" if tgs else "")
                              + (f" | rotulos: {rots}" if rots else "")
                              + (f" | premissa: {pre}" if pre else "")
                              + (f" | trilhas: {trl}" if trl else "")
                              + (f" | url: {it.get('url')}" if it.get("url") else ""))
            if linhas:
                parts.append("## PDFs (mbook/pdf)\n" + "\n".join(linhas))
        except Exception:
            pass

    yt = os.path.join("meta", "youtube", "index.json")
    if os.path.isfile(yt):
        try:
            with open(yt, encoding="utf-8") as fp:
                idx = json.load(fp)
            lines = [f"- {r.get('title')} | {r.get('channel')} | {r.get('duration_s')}s" for r in idx]
            if lines:
                parts.append("## Metadados do YouTube\n" + "\n".join(lines))
        except Exception:
            pass
    return "\n\n".join(parts)


def contar_tokens(texto):
    """Estimativa de tokens (~4 chars/token), suficiente para acompanhar o contexto."""
    return (len(str(texto or "")) + 3) // 4


def contexto_por_secao(texto_sistema):
    """Quebra o texto do sistema pelas secoes '## ...' e estima chars/tokens de cada uma."""
    texto = str(texto_sistema or "")
    marcas = list(re.finditer(r"(?m)^## ([^\n]+)", texto))
    out = []
    if marcas:
        base = texto[:marcas[0].start()]
    else:
        base = texto
    out.append({"secao": "instrucoes", "chars": len(base), "tokens": contar_tokens(base)})
    for i, m in enumerate(marcas):
        ini = m.start()
        fim = marcas[i + 1].start() if i + 1 < len(marcas) else len(texto)
        bloco = texto[ini:fim]
        out.append({"secao": m.group(1).strip(), "chars": len(bloco),
                    "tokens": contar_tokens(bloco)})
    return out


def list_models(base_url, api_key=None, timeout=6):
    """Lista modelos de um servidor compativel com OpenAI (/models)."""
    url = base_url.rstrip("/") + "/models"
    headers = {}
    if api_key and api_key != "no-key":
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise RuntimeError(f"nao consegui consultar {url}: {e}")
    out = []
    for m in (data.get("data") or data.get("models") or []):
        mid = m.get("id") or m.get("model") or m.get("name")
        if mid and mid not in out:
            out.append(mid)
    return out


def _modelo_fraco(nome):
    ml = str(nome).lower()
    if any(k in ml for k in ("liquid/", "lfm-", "lfm_", "tiny", "smol")):
        return True
    for m in re.finditer(r"(\d+(?:\.\d+)?)b", ml):
        try:
            if float(m.group(1)) < 7.0:
                return True
        except ValueError:
            pass
    return False


def ordenar_modelos_auto(models):
    """Lista ordenada para auto: primeiro os ':free', depois familias conhecidas."""
    ruins = ("embed", "whisper", "tts", "dall-e", "moderation", "transcribe", "image",
             "audio", "realtime", "speech")
    uteis = [m for m in (models or []) if not any(r in str(m).lower() for r in ruins)]
    if not uteis:
        return []
    fortes = [m for m in uteis if not _modelo_fraco(m)]
    uteis = fortes or uteis
    gratis = [m for m in uteis if ":free" in str(m).lower()]
    pool = gratis or uteis
    prefs = ("deepseek", "gemini", "llama", "qwen", "mistral", "gpt-oss", "gemma", "glm",
             "gpt-4o-mini", "gpt-4o")

    def rank(m):
        ml = str(m).lower()
        for i, pref in enumerate(prefs):
            if pref in ml:
                return i
        return len(prefs)

    return sorted(pool, key=lambda m: (rank(m), str(m).lower()))


def escolher_modelo_auto(models):
    ordenados = ordenar_modelos_auto(models)
    return ordenados[0] if ordenados else None


_AUTO_MODEL_CACHE = {}
_AUTO_CANDIDATOS_CACHE = {}


def _candidatos_auto(base_url, api_key):
    chave = (base_url, api_key)
    if chave not in _AUTO_CANDIDATOS_CACHE:
        try:
            modelos = list_models(base_url, api_key=api_key)
        except Exception as e:
            raise RuntimeError(f"modelo automatico: nao consegui listar modelos em {base_url}: {e}")
        cands = ordenar_modelos_auto(modelos)
        if not cands:
            raise RuntimeError(f"modelo automatico: nenhum modelo encontrado em {base_url}")
        _AUTO_CANDIDATOS_CACHE[chave] = cands
    return list(_AUTO_CANDIDATOS_CACHE[chave])


def resolver_modelo(base_url, api_key, model):
    """Se model for vazio/'auto', detecta um modelo via /models e guarda em cache."""
    if model and str(model).strip().lower() not in ("auto", "automatico"):
        return model
    chave = (base_url, api_key)
    if chave in _AUTO_MODEL_CACHE:
        return _AUTO_MODEL_CACHE[chave]
    cands = _candidatos_auto(base_url, api_key)
    _AUTO_MODEL_CACHE[chave] = cands[0]
    return cands[0]


def chat(messages, cfg=None, timeout=180, temperature=0.8):
    cfg = cfg or load_config()
    mode, base, key, model = active(cfg)
    if mode != "local" and not (cfg.get("providers", {}).get(mode) or {}).get("api_key"):
        raise RuntimeError(f"API token nao configurado para o provedor '{mode}': preencha em "
                           f"ai_config.json (Config. IA) ou defina SHORTSEDIT_API_KEY")
    if not base:
        raise RuntimeError("base_url nao configurada em ai_config.json")
    auto = not model or str(model).strip().lower() in ("auto", "automatico")
    if auto:
        candidatos = _candidatos_auto(base, key)
        chave_cache = (base, key)
        atual = _AUTO_MODEL_CACHE.get(chave_cache)
        if atual and atual in candidatos:
            candidatos.remove(atual)
            candidatos.insert(0, atual)
        candidatos = candidatos[:10]
    else:
        candidatos = [model]
    url = base.rstrip("/") + "/chat/completions"
    try:
        max_tokens = int(os.environ.get("SHORTSEDIT_AI_MAX_TOKENS") or cfg.get("max_tokens") or 4096)
    except Exception:
        max_tokens = 4096

    def _post(limite, modelo):
        payload = {"model": modelo, "messages": messages,
                   "temperature": temperature, "max_tokens": limite}
        if "openrouter" in base.lower():
            payload["reasoning"] = {"exclude": True}
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        })
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def _erro_http(e, detail):
        extra = ""
        if e.code == 402:
            extra = (" - sem creditos suficientes no provedor (OpenRouter: adicione em "
                     "https://openrouter.ai/settings/credits ou use um modelo mais barato/local)")
        elif e.code == 429:
            extra = (" - limite de requisicoes do modelo (429); aguarde, tente outro modelo "
                     "ou use sua propria provider key/creditos")
        elif e.code >= 500:
            extra = (" - provedor do modelo indisponivel/sobrecarregado agora; tente outro modelo "
                     "ou aguarde")
        return RuntimeError(f"erro HTTP {e.code}: {detail}{extra}")

    def _conteudo(data):
        msg = data["choices"][0]["message"]
        conteudo = msg.get("content")
        if isinstance(conteudo, list):
            conteudo = "".join(p.get("text", "") for p in conteudo if isinstance(p, dict))
        raciocinio = msg.get("reasoning_content") or msg.get("reasoning") or ""
        if conteudo is None or not str(conteudo).strip():
            return str(raciocinio or ""), True
        return str(conteudo), False

    data = None
    falha_temporaria = None
    try:
        for idx, modelo in enumerate(candidatos):
            try:
                data = _post(max_tokens, modelo)
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:500]
                if e.code == 402:
                    m = re.search(r"can only afford (\d+)", detail)
                    if m and 0 < int(m.group(1)) < max_tokens:
                        try:
                            data = _post(int(m.group(1)), modelo)
                        except urllib.error.HTTPError as e2:
                            d2 = e2.read().decode("utf-8", "replace")[:500]
                            raise _erro_http(e2, d2)
                    else:
                        raise _erro_http(e, detail)
                elif (e.code == 429 or e.code >= 500) and auto:
                    falha_temporaria = (e.code, detail)
                    if idx < len(candidatos) - 1:
                        continue
                    break
                else:
                    raise _erro_http(e, detail)
            if data is not None:
                _txt, so_raciocinio = _conteudo(data)
                if so_raciocinio and auto:
                    falha_temporaria = (0, "modelo retornou apenas raciocinio sem resposta final")
                    if idx < len(candidatos) - 1:
                        data = None
                        continue
                    if mode != "local":
                        data = None
                        break
                if auto:
                    _AUTO_MODEL_CACHE[(base, key)] = modelo
                    lst = _AUTO_CANDIDATOS_CACHE.get((base, key))
                    if lst and modelo in lst:
                        lst.remove(modelo)
                        lst.insert(0, modelo)
                break
    except RuntimeError:
        raise
    except Exception as e:
        dica = " (confira a porta do llama_server em ai_config.json)" if mode == "local" else ""
        raise RuntimeError(f"falha ao chamar {base}: {e}{dica}")
    if data is None and falha_temporaria is not None:
        # fallback: se houver provedor local configurado, tenta ele antes de desistir
        lp = (cfg.get("providers") or {}).get("local") or {}
        if mode != "local" and lp.get("base_url"):
            cfg_local = copy.deepcopy(cfg)
            cfg_local["mode"] = "local"
            try:
                return chat(messages, cfg_local, timeout=min(timeout, 120),
                            temperature=temperature)
            except Exception:
                pass
        cod, det = falha_temporaria
        if cod == 0:
            raise RuntimeError(f"todos os modelos de auto falharam agora: {det} - "
                               "aguarde um pouco, escolha outro modelo ou adicione creditos/provider key")
        raise RuntimeError(
            f"todos os modelos de auto falharam/estao limitados agora (HTTP {cod}): "
            f"{det} - aguarde um pouco, escolha outro modelo ou adicione creditos/provider key")
    try:
        return _conteudo(data)[0]
    except Exception:
        raise RuntimeError(f"resposta inesperada do servidor: {str(data)[:300]}")


def _extrair_ferramenta(texto):
    texto = str(texto or "")
    candidatos = []
    for m in re.finditer(r"```(?:json)?\s*(.*?)```", texto, re.S):
        bloco = m.group(1).strip()
        candidatos.append(bloco)
    dec = json.JSONDecoder()
    for i, ch in enumerate(texto):
        if ch != "{":
            continue
        try:
            obj, _end = dec.raw_decode(texto[i:])
        except Exception:
            continue
        candidatos.append(obj)
    for cand in candidatos:
        try:
            obj = cand if isinstance(cand, dict) else json.loads(cand)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        nome = obj.get("ferramenta") or obj.get("tool") or obj.get("name")
        if nome:
            args = obj.get("args") or obj.get("argumentos") or obj.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            return str(nome), args if isinstance(args, dict) else {}
    return None


REGRAS_MBOOK = """
REGRAS DE MEDIA BOOK (mbook/videobook): quando o pedido envolver livro, PDF, audiobook,
videobook, narracao ou a pasta mbook/:
- Trabalhe na PASTA DE TRABALHO DO LIVRO: mbook/<projeto-do-livro>/ (roteiro.json/.md, audio/,
  cortes/, final/); PDFs do catalogo ficam em mbook/pdf/.
- A narracao vem de TTS (texto falado) — NAO crie plano/mix JSON de clipes com o texto do livro.
- O fundo (B-roll) entra como visual/audio ambiente com volume_fundo em % (padrao 20; use 0
  para mudo ou 5-25; nunca 100% por padrao).
- Use mbook_criar (com "livro" ou "titulo", "texto" falado em paragrafos ~4000-4500 chars
  para ~5 min, "fundo" real, "volume_fundo": 20, "duracao_alvo_s": 300, "renderizar": true
  quando pedir os mp4) e mbook_pdf para baixar/rotular PDFs.
- Os cortes ficam em mbook/<projeto>/cortes/ (NNNTRC_...) e o final em mbook/<projeto>/final/.
- Para renderizar/refazer o video final de um projeto JA EXISTENTE sem recriar roteiro/TTS,
  use a ferramenta mbook_render (projeto ou livro; cortes/outro/final). Cada projeto tem tambem
  um template editavel render_final.py na pasta do livro (RENDER_CORTES/OUTRO/FINAL).
- Marca de informacao: por padrao cada cena tem uma marca d'agua discreta no canto inferior
  direito com o titulo do livro, a voz TTS e o video de fundo usado (ex.: "Livro | voz: Brenda |
  fundo: Minecraft - Sweden"); controlada por "marca_info": true/false ou texto custom no
  roteiro/cena (pode desligar com false).
- Legendas: por padrao cada cena recebe legenda sincronizada com o texto falado (text_style
  caixa/segoe/branco); se o video de fundo for curto, o app aplica slow para preencher a cena
  (nao repete o trecho inicial) e, se houver "fundo2" (B-roll alternativo), mistura os dois
  (metade/metade com crossfade); evite B-roll barulhento; volume_fundo padrao 20 (max 20-25).
- No final ha um OUTRO de 5 a 15s (padrao 8s): video/imagem de fundo escuro (ou gradiente
  escuro automatico) com creditos descendo: apresentacao do livro, o que foi lido, o que falta
  ler, convite para continuar no proximo video e "Feito com ShortsEdit". Passe "outro_s",
  "fundo_escuro", "lido", "falta_ler", "continuar" ao mbook_criar (outro_s=0 desliga).
  Modo serie / tipo de encerramento: use "tipo_encerramento": "fechamento" ou "continua",
  "parte": 1, "total_partes": 5 (ex.: parte 1 de 5 gera "Parte 1 de 5" e "Continua na Parte 2!";
  parte 5 de 5 fecha; total_partes=1 e fechamento = encerramento final).
"""

MODO_ARTISTICO = """
MODO ARTISTICO (ativo): voce e criativo, proativo e autonomo. Em pedidos genericos/vagos
(ex.: "crie um trecho de rap bem apelativo", "faz um video triste", "deixa mais agitado"),
NAO faca perguntas: escolha voce mesmo a melhor fonte local (use as listas do contexto,
listar_videos ou workspace_buscar), decida o trecho/intervalo/efeito mais adequado e EXECUTE
a ferramenta (ex.: gerar_trechos_lote) ou entregue uma proposta concreta com inicio-fim.
Use sua criatividade para surpreender com escolhas artisticas coerentes com o pedido.
So pergunte se nao houver nenhum recurso/pista local; nesse caso sugira baixar com busca
concreta + tempo de corte. Em pedidos de trecho, prefira agir a pedir detalhes.
"""


def chat_agente(messages, cfg=None, timeout=180, executor=None, max_passos=5,
                modo_artistico=True, rede=None):
    """Chat com ferramentas (workspace + gerar trechos): a IA pode chamar ferramentas
    em blocos JSON com {"ferramenta": ..., "args": ...} e recebe o resultado de volta."""
    from . import contextos, tools
    cfg = cfg or load_config()
    if executor is None:
        from .workspace import Workspace
        ws = Workspace(".")
        ws.carregar()
        executor = lambda nome, args: tools.executar(nome, args, ws)
    msgs = [dict(m) for m in messages]
    extra = "\n\n" + tools.DEFINICOES + REGRAS_MBOOK + (MODO_ARTISTICO if modo_artistico else "")
    if rede is None:
        rede = contextos.rede_ativa()
    resumo_rede = contextos.resumo(rede)
    if resumo_rede:
        extra += ("\n\nContexto de rede social (nao bloqueante): " + resumo_rede)
    if msgs and msgs[0].get("role") == "system":
        msgs[0]["content"] = str(msgs[0].get("content") or "") + extra
    else:
        msgs.insert(0, {"role": "system", "content": "Voce e o assistente do ShortsEdit." + extra})
    ultimo_user = next((str(m.get("content") or "") for m in reversed(messages)
                        if m.get("role") == "user"), "")
    pediu_trecho = bool(re.search(
        r"\b(cri[ae]r?|ger[ae]r?|faz(er)?|separ(ar|a)|cort(ar|a)|extrai(r)?|tir(ar|a)|mont(ar|a))\b"
        r".*\btrechos?\b", ultimo_user, re.I))
    pediu_mbook = bool(re.search(
        r"\b(mbook|videobook|mbook_criar|audiobook|livro|livros|pdf|narracao|narrado|capitulo)\b",
        ultimo_user, re.I))
    lembrou = False
    lembrou_mbook = False
    lembrou_json = False
    usou_ferramenta = False
    for _ in range(max_passos):
        resp = chat(msgs, cfg, timeout=timeout)
        chamada = _extrair_ferramenta(resp)
        if not chamada:
            parece_tool = (('"ferramenta"' in resp or '"tool"' in resp)
                           and ('"args"' in resp or "workspace_" in resp
                                or "gerar_trechos" in resp))
            menciona = bool(re.search(
                r"\b(workspace_(listar|ler|buscar|validar|escrever)|listar_videos|"
                r"buscar_youtube|baixar_video|gerar_trechos_lote)\b", str(resp or "")))
            if (parece_tool or (menciona and not usou_ferramenta)) and not lembrou_json:
                lembrou_json = True
                msgs.append({"role": "assistant", "content": resp})
                msgs.append({"role": "user", "content":
                             "Nao responda com instrucoes manuais nem cite ferramentas no texto. "
                             "Chame a ferramenta agora respondendo SOMENTE com um JSON valido: "
                             "{\"ferramenta\": \"nome\", \"args\": {...}} (chaves/aspas corretas, "
                             "quebras de linha como \\n dentro do conteudo). NUNCA invente nomes de "
                             "arquivos ou pastas; use os caminhos reais retornados pelas ferramentas."})
                continue
            if pediu_mbook and not lembrou_mbook:
                lembrou_mbook = True
                msgs.append({"role": "assistant", "content": resp})
                msgs.append({"role": "user", "content":
                             "Para criar o videobook (media book), chame agora a ferramenta "
                             "mbook_criar respondendo SOMENTE com o JSON {\"ferramenta\": "
                             "\"mbook_criar\", \"args\": {\"livro\": \"titulo/pdf do catalogo\", "
                             "\"titulo\": \"...\", \"texto\": \"roteiro falado em paragrafos "
                             "(~4000-4500 chars para 5 min)\", \"fundo\": \"caminho real de um "
                             "video calmo/sem audio do contexto\", \"volume_fundo\": 20, "
                             "\"duracao_alvo_s\": 300, \"voz\": \"pt-BR-FranciscaNeural\", "
                             "\"renderizar\": true}}. Use a pasta do livro mbook/<projeto>, "
                             "volume_fundo padrao 20 (nunca 100%) e caminho REAL de fundo."})
                continue
            if pediu_trecho and not lembrou:
                lembrou = True
                msgs.append({"role": "assistant", "content": resp})
                if modo_artistico:
                    aviso = ("MODO ARTISTICO: nao pergunte; escolha o video/faixa mais adequada "
                             "da sua lista (ou use listar_videos) e chame agora "
                             "gerar_trechos_lote respondendo apenas com o bloco JSON "
                             "{\"ferramenta\": \"gerar_trechos_lote\", \"args\": {...}} "
                             "(inclua renderizar=true se o usuario pediu um corte/video pronto).")
                else:
                    aviso = ("Para executar o pedido, chame agora a ferramenta gerar_trechos_lote "
                             "respondendo apenas com o bloco JSON {\"ferramenta\": "
                             "\"gerar_trechos_lote\", \"args\": {...}}; se faltar dado essencial, "
                             "pergunte antes.")
                msgs.append({"role": "user", "content": aviso})
                continue
            return resp
        nome, args = chamada
        usou_ferramenta = True
        try:
            resultado = executor(nome, args)
        except Exception as e:
            resultado = f"ERRO ao executar {nome}: {e}"
        if not isinstance(resultado, str):
            resultado = json.dumps(resultado, ensure_ascii=False)
        if len(resultado) > 6000:
            resultado = resultado[:6000] + "\n... (truncado)"
        msgs.append({"role": "assistant", "content": resp})
        msgs.append({"role": "user", "content": f"Resultado de {nome}:\n{resultado}"})
    return chat(msgs, cfg, timeout=timeout)


# urllib e importado depois para permitir monkeypatch em testes
import urllib.error  # noqa: E402
import urllib.request  # noqa: E402


PLAN_SCHEMA = """Quando o usuario pedir para MONTAR/EXECUTAR um mix ou roteiro, responda APENAS com um JSON valido
(sem texto fora do JSON) neste formato:
{
  "titulo": "nome curto",
  "ambientacao": ["#romantico"],
  "duracao_s": null,
  "fade": 0.5,
  "base": {"speed": 1.0, "split": false, "color": "auto", "zoom": null, "frame": null,
           "text_style": "auto", "text_font": "auto", "text_color": "auto",
           "text_anim": "auto", "text_pos": "auto",
           "text_orient": "auto", "texture": null, "audio_style": null, "avatar": "auto"},
  "clipes": [
    {"fonte": "videos/arquivo.mp4", "inicio": 0, "fim": 5, "texto": null,
     "fundo": "videos/broll.mp4", "fundo_inicio": 0,
     "efeitos": {"frame": "borda"}}
  ]
}
Regras:
- "fonte" DEVE ser exatamente um caminho da lista "Fontes disponiveis".
- "inicio"/"fim" em segundos, dentro da duracao da fonte; cada clipe entre 1 e 10 segundos.
- Ritmo conforme o tema do pedido (muito importante):
  - romantico / triste: 3 a 4 clipes de 5 a 15s, de preferencia 1 ou 2 musicas so, cortes
    suaves; o canto precisa transmitir a mensagem inteira: marque inicio/fim cobrindo a
    frase/refrao completo (nunca corte no meio da frase). A duracao pode variar de 5 a 15s
    conforme o tamanho da frase.
  - festejo / agitado / sensual: 4 a 6 clipes curtos (2 a 5s), pode trocar de musica.
  - motivacional: 4 a 5 clipes medios (4 a 8s).
  - NUNCA faca todos os clipes com a mesma duracao (ex.: todos 0-5s) nem repita o mesmo
    recorte; varie inicio/fim e escolha pontos fortes/refrao de cada fonte.
- Se o pedido citar duracao total (ex.: "roteiro de 120 segundos"), coloque "duracao_s" com o valor
  e use clipes suficientes para somar essa duracao (pode passar de 6 clipes ate 12, usando os
  trechos/letras da lista de fontes), respeitando o ritmo do tema.
- Use de 2 a 6 clipes em pedidos normais (ate 12 se houver duracao total pedida);
  "efeitos" do clipe sobrescreve "base".
- Cena de fundo (B-roll): em um clipe, "fundo" opcional (caminho de video/imagem, ex.:
  "videos/broll.mp4") e "fundo_inicio" (s) fazem o visual do B-roll rodar por tras do AUDIO
  do clipe principal (o clipe vira cena de fundo com a musica/rap do fonte). Escolha fontes com
  tags #fundo/#broll/#aesthetic/#vibe quando existirem; se nao houver, sugira baixar em
  "sugestoes_download" (busca + inicio/fim). Use "fundo" quando o pedido citar cena de fundo,
  B-roll, visual estetico, ou para cobrir um trecho predominantemente musical.
- Se faltar fonte para alguma ideia, inclua opcionalmente em "sugestoes_download":
  [{"busca": "titulo/termo para baixar", "inicio": "mm:ss", "fim": "mm:ss", "para": "funcao"}]
  (sem inventar arquivos locais; os clipes continuam usando fontes existentes).
- Valores validos: color (auto, vivido, filme, mono, quente, frio, alegre_sol, alegre_festa,
  triste_frio, triste_melancolico, romantico_rosa, romantico_sonho, agitado_neon, agitado_pista
  ou null), zoom (in, pan ou null),
  frame (borda ou null), text_style (padrao, sombra, neon, caixa, contorno, brilho ou auto),
  text_font (arial, impact, georgia, trebuchet, segoe, segoe_script, comic, consolas ou auto),
  text_color (branco, rosa, dourado, azul, vermelho, roxo, verde, ciano, amarelo, laranja ou auto),
  text_anim (surgir, rolar, descer, subir, fade ou auto), text_pos (base, topo, centro,
  topo_esq, topo_dir, base_esq, base_dir, esq, dir ou auto), text_orient (horizontal, vertical,
  diagonal ou auto), texture (grao, luz ou null),
  audio_style (reggaeton, reggae, pop, dance, disco, mpb ou null),
  speed (0.5 a 2.0), split (true/false), watermark (texto curto ou null; marca d'agua),
  cards (true/false; abertura que fatia o quadro
  wide em 3 tiras e distribui como cartas da esquerda para a direita com flip). Use null para
  nao aplicar.
- Escolha text_pos/text_orient/text_anim/text_style/text_font/text_color conforme o contexto do
  video e das tags de ambientacao (ou use "auto"):
  - Use "color": "auto" e NAO escolha um filtro fixo: ele ambienta a cor pelo tema
    (alegre, triste, romantico, agitado/dancante) e alterna as variacoes por clipe.
    So use um filtro fixo se o pedido citar a cor/filtro explicitamente (ex.: "mono").
  - avatar "auto" usa um avatar de emoji do ambiente (alegre/triste/romantico/agitado).
  - romantico -> segoe_script/georgia, rosa/dourado, estilo brilho ou sombra, horizontal + surgir
  - triste -> georgia, azul, sombra, descer
  - festejo/agitado -> impact, amarelo/ciano/laranja, contorno, diagonal + rolar
  - sensual -> impact, vermelho/rosa, neon, diagonal + rolar
  - motivacional -> impact/trebuchet, verde/branco, contorno, vertical + subir
  - com letra (trecho mp4) -> posicao topo/topo_esq/topo_dir/base_esq para NAO cobrir a letra
    gravada no centro de baixo.
- Trecho mp4 ja tem a letra gravada: nao ponha "texto" neles. Em videos, "texto" pode ser um
  texto curto quando fizer sentido (voce decide); se nao quiser texto, use null de verdade
  (nunca a string "null").
- Ambientacao: cada fonte traz hashtags de estilo (ex.: #romantico, #sensual, #excitante, #festejo,
  #triste, #religioso, #infantil, #motivacional). Respeite o pedido do usuario: NUNCA use fonte
  #sensual/#excitante/#sexual em roteiro romantico, infantil, religioso ou triste, nem misture
  estilos conflitantes. Declare em "ambientacao" as hashtags do roteiro (ex.: ["#romantico"]).
- Contexto regional/cultural: rotulos #latino #brasileiro #europeu #estadunidense #asiatico
  #africano #internacional #misto (cada um com variacoes). Quando o pedido citar regiao/cultura,
  prefira fontes com esse rotulo, adapte o texto/idioma e declare o rotulo em "ambientacao"
  (ex.: ["#latino", "#festejo"]). #misto aceita duas ou mais culturas no mesmo roteiro.
- Funcao narrativa: trechos/videos podem ter rotulos #abertura #comedia #transicao #acao
  #emocional #encerramento; use-os para escolher o trecho certo para cada momento do roteiro."""


def sources_listing(limit=80):
    lines = []
    seen = set()
    dados_tags = tags.carregar()
    for folder in ("videos", "."):
        if os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                p = os.path.join(folder, f) if folder != "." else f
                if f.lower().endswith(VIDEO_EXTS) and os.path.isfile(p):
                    key = os.path.basename(p)
                    if key in seen:
                        continue
                    seen.add(key)
                    path = p.replace(os.sep, "/")
                    ttl = _yt_title(p)
                    desc = _yt_desc(p)
                    tgs = tags.tags_para(p, dados_tags)
                    lines.append(f"- {path} | {_duration(p):.0f}s" + (f" | {ttl}" if ttl else "")
                                 + (f" | {desc}" if desc and desc != ttl else "")
                                 + (f" | tags: {' '.join(tgs)}" if tgs else ""))
    trechos = []
    if os.path.isdir("trechos"):
        for root, _, files in os.walk("trechos"):
            for f in sorted(files):
                if f.lower().endswith(".mp4"):
                    p = os.path.join(root, f)
                    txt = ""
                    j = os.path.splitext(p)[0] + ".json"
                    if os.path.isfile(j):
                        try:
                            with open(j, encoding="utf-8") as fp:
                                txt = json.load(fp).get("text", "")
                        except Exception:
                            txt = ""
                    tgs = tags.tags_para(p, dados_tags)
                    trechos.append(f"- {p.replace(os.sep, '/')} | {_duration(p):.0f}s" +
                                   (f" | trecho com letra: {txt[:60]}" if txt else " | trecho") +
                                   (f" | tags: {' '.join(tgs)}" if tgs else ""))
    lines += trechos[:max(0, limit - len(lines))]
    return "\n".join(lines)


def _extract_json(text):
    text = str(text or "")
    cand = None
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        cand = m.group(1)
    else:
        i, j = text.find("{"), text.rfind("}")
        if i != -1 and j > i:
            cand = text[i:j + 1]
    if not cand:
        return None
    try:
        return json.loads(cand)
    except Exception:
        return None


def _plan_context_summary():
    lyr = []
    d = os.path.join("meta", "lyrics")
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.endswith(".json"):
                try:
                    with open(os.path.join(d, f), encoding="utf-8") as fp:
                        r = json.load(fp)
                    lyr.append(f"- {r.get('artistName')} - {r.get('trackName')} ({r.get('duration')}s)")
                except Exception:
                    pass
    return "\n".join(lyr)


def plan_mix(request, cfg=None, history=None, rede=None):
    """Pede ao modelo um roteiro executavel (JSON) usando as fontes locais."""
    cfg = cfg or load_config()
    from . import contextos
    if rede is None:
        rede = contextos.rede_ativa()
    resumo_rede = contextos.resumo(rede)
    # contexto enxuto de proposito: prompt grande demais faz modelos locais estourarem o tempo
    content = ("Voce e o assistente criativo do ShortsEdit. Monte roteiros de mixagem executaveis.\n\n" +
               PLAN_SCHEMA +
               "\n\nFontes disponiveis (use exatamente estes caminhos):\n" + sources_listing() +
               "\n\nLetras disponiveis:\n" + _plan_context_summary())
    if resumo_rede:
        content += ("\n\nContexto de rede social (nao bloqueante): " + resumo_rede +
                    "\nUse as ambientacoes preferidas como direcao quando combinarem com o pedido; "
                    "se o usuario pedir algo diferente, siga o pedido.")
    msgs = [{"role": "system", "content": content}]
    if history:
        msgs += [m for m in history[-4:] if m.get("role") in ("user", "assistant")]
    msgs.append({"role": "user", "content": request})
    raw = ""
    plan = None
    for tentativa in range(3):
        raw = chat(msgs, cfg, timeout=360, temperature=0.6 if tentativa == 0 else 0.2)
        plan = _extract_json(raw)
        if isinstance(plan, dict) and "clipes" in plan:
            break
        msgs.append({"role": "assistant", "content": raw})
        msgs.append({"role": "user", "content":
                     "Responda SOMENTE com o JSON valido do roteiro (objeto com \"clipes\"), sem "
                     "explicacoes nem markdown, comecando com { e terminando com }. "
                     "Nao pense em voz alta; devolva apenas o JSON."})
    if not isinstance(plan, dict) or "clipes" not in plan:
        raise RuntimeError(
            "a IA nao devolveu um JSON de roteiro valido (o modelo atual nao seguiu o formato; "
            "tente outro modelo em Config. IA, ex. local/deepseek-chat): "
            + str(raw)[:300].replace("\n", " "))
    problemas = tags.conflitos_do_plano(plan, request)
    if problemas:
        # uma segunda chance: devolve os conflitos para o modelo corrigir as fontes
        msgs.append({"role": "assistant", "content": raw})
        msgs.append({"role": "user", "content":
                     "Corrija o roteiro: as fontes escolhidas misturam ambientacoes conflitantes:\n- " +
                     "\n- ".join(problemas) +
                     "\nMantenha o ambiente pedido e troque as fontes conflitantes por outras compativeis. "
                     "Responda APENAS com o JSON corrigido."})
        raw2 = chat(msgs, cfg, timeout=360)
        plan2 = _extract_json(raw2)
        if isinstance(plan2, dict) and "clipes" in plan2:
            plan = plan2
            problemas = tags.conflitos_do_plano(plan, request)
        if problemas:
            # nao aborta: conclui o roteiro avisando o conflito para o usuario decidir
            plan["conflitos"] = problemas
            print("Aviso: CONFLITO GRAVE de ambientacao no roteiro: " + "; ".join(problemas))
    from .editor import ajustar_plano_por_contexto, duracao_pedida
    pedida = duracao_pedida(request)
    if pedida:
        plan["duracao_s"] = pedida
    ajustar_plano_por_contexto(plan, request)
    caminho = roteiros.salvar_plano(plan, request)
    plan["_roteiro"] = caminho
    return plan


def gerar_roteiro_md(pedido, cfg=None, history=None, rede=None):
    """Gera um roteiro textual (.md) por funcao narrativa e salva em meta/roteiros."""
    cfg = cfg or load_config()
    from . import contextos, roteiros
    if rede is None:
        rede = contextos.rede_ativa()
    resumo_rede = contextos.resumo(rede)
    content = (
        "Voce e o assistente criativo do ShortsEdit. Gere um ROTEIRO TEXTUAL em Markdown (nao JSON) "
        "para orientar a criacao de trechos de video a partir das fontes locais.\n"
        "- Organize por funcao narrativa (ex.: Abertura e Nostalgia, Comedia/Memes/Transicoes, "
        "Acao/Tensao/Climax, Momentos Emocionais/Encerramento).\n"
        "- Em cada secao, liste fontes reais da lista abaixo com o arquivo, inicio-fim sugeridos em "
        "segundos e a funcao de cada trecho (use as tags e descricoes das fontes: #abertura, "
        "#comedia, #transicao, #acao, #emocional, #encerramento).\n"
        "- Quando faltar fonte para uma ideia, sugira o que baixar com termos de busca concretos "
        "(ex.: nome da trilha/game + 'gameplay' ou 'official') e o trecho a usar com tempo de corte "
        "inicio-fim (ex.: 'Baixar: Overworld - Super Mario Bros. 2 (official) | corte 0:00-0:12 | "
        "abertura').\n"
        "- Seja pratico e curto; use titulos Markdown (##) por secao.\n\n"
        "Fontes disponiveis:\n" + sources_listing() +
        "\n\nLetras disponiveis:\n" + _plan_context_summary())
    if resumo_rede:
        content += ("\n\nContexto de rede social (nao bloqueante): " + resumo_rede +
                    "\nUse as ambientacoes preferidas como direcao quando combinarem com o pedido.")
    msgs = [{"role": "system", "content": content}]
    if history:
        msgs += [m for m in history[-4:] if m.get("role") in ("user", "assistant")]
    msgs.append({"role": "user", "content": pedido})
    texto = str(chat(msgs, cfg, timeout=360) or "").strip()
    if not texto:
        raise RuntimeError("a IA nao retornou texto para o roteiro .md")
    titulo = "roteiro"
    for ln in texto.splitlines():
        if ln.strip().startswith("#"):
            titulo = ln.strip().lstrip("#").strip() or titulo
            break
    caminho = roteiros.salvar_md(texto, titulo=titulo, pedido=pedido)
    return texto, caminho


def describe_plan(plan):
    lines = [f"Titulo: {plan.get('titulo', 'roteiro')} | fade: {plan.get('fade', 0.5)}s"]
    conflitos = plan.get("conflitos") or plan.get("_conflitos") or []
    if conflitos:
        lines.append("CONFLITO GRAVE de ambientacao (decida excluir ou editar este roteiro):")
        lines += [f"  - {p}" for p in conflitos]
    if plan.get("ambientacao"):
        lines.append("Ambientacao: " + " ".join(plan.get("ambientacao")))
    sugestoes = plan.get("sugestoes_download") or []
    if sugestoes:
        lines.append("Sugestoes para baixar (se necessario):")
        for s in sugestoes:
            if isinstance(s, dict):
                extra = f" | {s.get('para')}" if s.get("para") else ""
                lines.append(f"  - {s.get('busca') or s.get('titulo') or '?'} | "
                             f"corte {s.get('inicio', '?')}-{s.get('fim', '?')}{extra}")
            else:
                lines.append(f"  - {s}")
    base = plan.get("base") or {}
    if base:
        lines.append("Base: " + ", ".join(f"{k}={v}" for k, v in base.items() if v not in (None, False, "", "padrao", "fade")))
    for i, c in enumerate(plan.get("clipes") or [], 1):
        ef = c.get("efeitos") or c.get("efeitos_visuais") or {}
        efs = ", ".join(f"{k}={v}" for k, v in ef.items() if v not in (None, False, "", "padrao", "fade"))
        fundo = c.get("fundo") or c.get("broll") or c.get("background")
        lines.append(f"{i}) {c.get('fonte') or c.get('video') or c.get('arquivo')} | "
                     f"{c.get('inicio', 0)}-{c.get('fim', '?')}s | texto={c.get('texto') or '-'}"
                     + (f" | fundo={fundo}" if fundo else "")
                     + (f" | {efs}" if efs else ""))
    return "\n".join(lines)


def pedido_de_roteiro(texto):
    """True quando a mensagem pede um roteiro/mix executavel (deve virar plano JSON)."""
    t = str(texto or "").strip().lower()
    if re.match(r"^/?mix\b", t):
        return True
    acao = re.search(
        r"\b(crie|criar|cria|faca|fazer|monte|montar|monta|gere|gerar|gera|executa|executar|"
        r"preparar|prepara|quero|preciso|faz|bora)\b", t)
    alvo = re.search(r"\b(roteiro|mix|mixagem|plano|video|short|status|sequencia)\b", t)
    if not (acao and alvo):
        return False
    # pedidos de videobook/mbook/livro/pdf e ferramentas vao pelo chat com tool-calling
    if re.search(r"\b(mbook|videobook|mbook_criar|mbook_pdf|ferramenta|livro|livros|pdf|"
                 r"audiobook|narracao|narrado|capitulo|capitulos)\b", t):
        return False
    # pedido de gerar trechos (via chat/ferramentas) nao e roteiro JSON de mix
    if re.search(r"\btrechos?\b", t) and not re.search(r"\b(roteiro|mix|mixagem|plano)\b", t):
        return False
    return True


def new_messages():
    return [{"role": "system", "content": SYSTEM_PROMPT + "\n\nContexto do projeto:\n" + build_context()}]


def trim_history(messages, keep=12):
    if len(messages) > keep + 1:
        return [messages[0]] + messages[-keep:]
    return messages


def main():
    from . import paths
    paths.init_workdir()
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    cfg = load_config()
    mode, base, _, model = active(cfg)
    print(f"ShortsEdit IA | provedor={mode} | modelo={model} | {base}")
    print("comandos: /limpar  /contexto  /mix <pedido>  /roteiros  /gerar <n>  /sair")
    messages = new_messages()
    ctx = messages[0]["content"].split("Contexto do projeto:\n", 1)[-1]
    print(f"contexto: {len(ctx)} caracteres ({len(ctx) // 4}~ tokens)")
    while True:
        try:
            text = input("voce> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text in ("/sair", "/exit", "sair"):
            break
        if text == "/limpar":
            messages = messages[:1]
            print("(historico limpo)")
            continue
        if text == "/contexto":
            print(ctx[:3000])
            continue
        if text == "/roteiros":
            itens = roteiros.listar()
            if not itens:
                print("(nenhum roteiro salvo ainda)")
            for i, r in enumerate(itens, 1):
                amb = " ".join(r["ambientacao"])
                print(f"{i:2d}) {r['criado_em']} | {r['titulo'][:40]} | {r['n_clipes']} clipe(s)"
                      + (f" | {amb}" if amb else ""))
            continue
        if text.startswith("/gerar"):
            partes = text.split(maxsplit=1)
            itens = roteiros.listar()
            if len(partes) < 2 or not partes[1].strip().isdigit() or not (1 <= int(partes[1]) <= len(itens)):
                print(f"uso: /gerar <numero de /roteiros> (disponiveis: {len(itens)})")
                continue
            caminho = itens[int(partes[1]) - 1]["path"]
            try:
                from .editor import render_plan
                print(f"gerando roteiro {partes[1]}: {caminho}")
                print(f"mix gerado: {render_plan(roteiros.carregar(caminho))}")
            except Exception as e:
                print(f"erro ao gerar: {e}")
            continue
        if text.startswith("/mix"):
            req = text[4:].strip() or "Monte o mix com a melhor ideia que voce acabou de sugerir."
            print("(pedindo roteiro ao modelo...)")
            try:
                plan = plan_mix(req, cfg, history=messages[1:])
            except Exception as e:
                print(f"erro: {e}")
                continue
            desc = describe_plan(plan)
            print("plano:\n" + desc)
            if plan.get("_roteiro"):
                print(f"roteiro salvo no historico: {plan['_roteiro']}")
            if plan.get("conflitos"):
                print("conflito grave: gere assim mesmo ou edite/exclua o arquivo do roteiro.")
            try:
                ans = input("gerar este mix agora? (s/N): ").strip().lower()
            except EOFError:
                ans = ""
            if ans.startswith("s"):
                try:
                    from .editor import render_plan
                    out = render_plan(plan)
                    print(f"mix gerado: {out}")
                except Exception as e:
                    print(f"erro ao gerar: {e}")
            continue
        messages.append({"role": "user", "content": text})
        try:
            ans = chat_agente(messages, cfg)
        except Exception as e:
            print(f"erro: {e}")
            messages.pop()
            continue
        messages.append({"role": "assistant", "content": ans})
        messages = trim_history(messages)
        print(f"ia> {ans}\n")


if __name__ == "__main__":
    main()
