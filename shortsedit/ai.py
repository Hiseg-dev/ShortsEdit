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

from .editor import AUDIO_STYLES, PRESETS, TEXT_STYLES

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
(filtros de cor: %s; zoom: in/pan; moldura: borda; texturas: grao/luz; texto: %s; animacao: fade/slide;
estilos de audio: %s; ciclo de efeitos 10/15/20s; split; avatar; thumb).
Responda em portugues do Brasil, curto e pratico, com sugestoes acionaveis (ex.: inicio-fim em segundos).""" % (
    ", ".join(PRESETS), ", ".join(TEXT_STYLES), ", ".join(AUDIO_STYLES))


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
        out = subprocess.check_output(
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
    for p in vids:
        ttl = _yt_title(p)
        lines.append(f"- {os.path.basename(p)} | {_duration(p):.0f}s" + (f" | titulo: {ttl}" if ttl else ""))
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
  "fade": 0.5,
  "base": {"speed": 1.0, "split": false, "color": null, "zoom": null, "frame": null,
           "text_style": "padrao", "text_anim": "fade", "texture": null, "audio_style": null},
  "clipes": [
    {"fonte": "videos/arquivo.mp4", "inicio": 0, "fim": 5, "texto": "texto opcional ou null",
     "efeitos": {"color": "quente", "frame": "borda"}}
  ]
}
Regras:
- "fonte" DEVE ser exatamente um caminho da lista "Fontes disponiveis".
- "inicio"/"fim" em segundos, dentro da duracao da fonte; cada clipe entre 1 e 10 segundos.
- Use de 2 a 6 clipes; "efeitos" do clipe sobrescreve "base".
- Valores validos: color (vivido, filme, mono, quente, frio ou null), zoom (in, pan ou null),
  frame (borda ou null), text_style (padrao, sombra, neon, caixa), text_anim (fade, slide),
  texture (grao, luz ou null), audio_style (reggaeton, reggae, pop, dance, disco, mpb ou null),
  speed (0.5 a 2.0), split (true/false). Use null para nao aplicar.
- Trecho mp4 ja tem a letra gravada: nao ponha "texto" neles. Em videos, "texto" e curto (ou null)."""


def sources_listing(limit=80):
    lines = []
    seen = set()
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
                    lines.append(f"- {path} | {_duration(p):.0f}s" + (f" | {ttl}" if ttl else ""))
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
                    trechos.append(f"- {p.replace(os.sep, '/')} | {_duration(p):.0f}s" +
                                   (f" | trecho com letra: {txt[:60]}" if txt else " | trecho"))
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


def plan_mix(request, cfg=None, history=None):
    """Pede ao modelo um roteiro executavel (JSON) usando as fontes locais."""
    cfg = cfg or load_config()
    # contexto enxuto de proposito: prompt grande demais faz modelos locais estourarem o tempo
    content = ("Voce e o assistente criativo do ShortsEdit. Monte roteiros de mixagem executaveis.\n\n" +
               PLAN_SCHEMA +
               "\n\nFontes disponiveis (use exatamente estes caminhos):\n" + sources_listing() +
               "\n\nLetras disponiveis:\n" + _plan_context_summary())
    msgs = [{"role": "system", "content": content}]
    if history:
        msgs += [m for m in history[-4:] if m.get("role") in ("user", "assistant")]
    msgs.append({"role": "user", "content": request})
    raw = chat(msgs, cfg, timeout=360)
    plan = _extract_json(raw)
    if not isinstance(plan, dict) or "clipes" not in plan:
        raise RuntimeError("a IA nao devolveu um JSON de roteiro valido: " + raw[:240].replace("\n", " "))
    return plan


def describe_plan(plan):
    lines = [f"Titulo: {plan.get('titulo', 'roteiro')} | fade: {plan.get('fade', 0.5)}s"]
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
    print("comandos: /limpar  /contexto  /mix <pedido> (gera o mix do roteiro)  /sair")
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
