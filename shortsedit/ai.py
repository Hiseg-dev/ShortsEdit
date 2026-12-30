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
    return mode, p.get("base_url", ""), p.get("api_key") or "no-key", p.get("model", "")


def _duration(path):
    try:
        from .winutil import check_output
        out = check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            text=True, timeout=20)
        return float(out.strip())
    except Exception:
        return 0.0


def _yt_title(path):
    vid = os.path.splitext(os.path.basename(path))[0].split("_")[0]
    j = os.path.join("meta", "youtube", vid + ".json")
    if os.path.isfile(j):
        try:
            with open(j, encoding="utf-8") as fp:
                return json.load(fp).get("title")
        except Exception:
            return None
    return None


def _yt_desc(path, limite=140):
    vid = os.path.splitext(os.path.basename(path))[0].split("_")[0]
    j = os.path.join("meta", "youtube", vid + ".json")
    if os.path.isfile(j):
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


def list_models(base_url, timeout=6):
    """Lista modelos de um servidor compativel com OpenAI (/models)."""
    url = base_url.rstrip("/") + "/models"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise RuntimeError(f"nao consegui consultar {url}: {e}")
    out = []
    for m in (data.get("data") or data.get("models") or []):
        mid = m.get("id") or m.get("model") or m.get("name")
        if mid and mid not in out:
            out.append(mid)
    return out


def chat(messages, cfg=None, timeout=180):
    cfg = cfg or load_config()
    mode, base, key, model = active(cfg)
    if mode != "local" and not (cfg.get("providers", {}).get(mode) or {}).get("api_key"):
        raise RuntimeError(f"API token nao configurado para o provedor '{mode}': preencha em "
                           f"ai_config.json (Config. IA) ou defina SHORTSEDIT_API_KEY")
    if not base or not model:
        raise RuntimeError("base_url/modelo nao configurados em ai_config.json")
    url = base.rstrip("/") + "/chat/completions"
    body = json.dumps({"model": model, "messages": messages, "temperature": 0.8}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"erro HTTP {e.code}: {detail}")
    except Exception as e:
        dica = " (confira a porta do llama_server em ai_config.json)" if mode == "local" else ""
        raise RuntimeError(f"falha ao chamar {base}: {e}{dica}")
    try:
        return data["choices"][0]["message"]["content"]
    except Exception:
        raise RuntimeError(f"resposta inesperada do servidor: {str(data)[:300]}")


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
  speed (0.5 a 2.0), split (true/false). Use null para nao aplicar.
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
    raw = chat(msgs, cfg, timeout=360)
    plan = _extract_json(raw)
    if not isinstance(plan, dict) or "clipes" not in plan:
        # segunda chance: pede so o JSON do roteiro
        msgs.append({"role": "assistant", "content": raw})
        msgs.append({"role": "user", "content":
                     "Responda APENAS com o JSON valido do roteiro no formato pedido, sem texto fora do JSON."})
        raw = chat(msgs, cfg, timeout=360)
        plan = _extract_json(raw)
    if not isinstance(plan, dict) or "clipes" not in plan:
        raise RuntimeError("a IA nao devolveu um JSON de roteiro valido: " + raw[:240].replace("\n", " "))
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
        "(ex.: nome da trilha/game + 'gameplay' ou 'official').\n"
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
    texto = chat(msgs, cfg, timeout=360)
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
    base = plan.get("base") or {}
    if base:
        lines.append("Base: " + ", ".join(f"{k}={v}" for k, v in base.items() if v not in (None, False, "", "padrao", "fade")))
    for i, c in enumerate(plan.get("clipes") or [], 1):
        ef = c.get("efeitos") or c.get("efeitos_visuais") or {}
        efs = ", ".join(f"{k}={v}" for k, v in ef.items() if v not in (None, False, "", "padrao", "fade"))
        lines.append(f"{i}) {c.get('fonte') or c.get('video') or c.get('arquivo')} | "
                     f"{c.get('inicio', 0)}-{c.get('fim', '?')}s | texto={c.get('texto') or '-'}"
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
    return bool(acao and alvo)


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
            ans = chat(messages, cfg)
        except Exception as e:
            print(f"erro: {e}")
            messages.pop()
            continue
        messages.append({"role": "assistant", "content": ans})
        messages = trim_history(messages)
        print(f"ia> {ans}\n")


if __name__ == "__main__":
    main()
