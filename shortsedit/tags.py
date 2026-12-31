"""Etiquetas (#hashtags) de ambientacao das musicas/videos.

Ficam em meta/tags.json (chave = nome do arquivo, stem ou pasta de trecho).
O agente de IA usa essas etiquetas para escolher fontes compativeis com o
pedido (ex.: nao colocar musica #sensual num roteiro #romantico).
O arquivo pode ser editado a mao; `python -m shortsedit.tags` preenche as
etiquetas automaticamente a partir do titulo e da letra.
"""
import json
import os
import re
import sys
import unicodedata

TAGS_PATH = os.path.join("meta", "tags.json")
VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".m4v")

# grupo -> (tag canonica, variacoes reconhecidas)
GRUPOS = {
    "sensual": ("#sensual", ("#sensual", "#excitante", "#sexual", "#erotico", "#picante", "#sedutor")),
    "romantico": ("#romantico", ("#romantico", "#romance", "#amor", "#apaixonado")),
    "triste": ("#triste", ("#triste", "#melancolico", "#sofrimento", "#saudade")),
    "festejo": ("#festejo", ("#festejo", "#festa", "#baile", "#alegre", "#pista")),
    "religioso": ("#religioso", ("#religioso", "#gospel", "#fe", "#louvor")),
    "infantil": ("#infantil", ("#infantil", "#crianca", "#familia")),
    "motivacional": ("#motivacional", ("#motivacional", "#foco", "#treino", "#garra")),
    # rotulos de contexto regional/cultural (pelo menos 2 variacoes cada)
    "latino": ("#latino", ("#latino", "#latina", "#latinoamericano", "#latinoamericana",
                           "#latin", "#hispano")),
    "brasileiro": ("#brasileiro", ("#brasileiro", "#brasileira", "#brasil",
                                   "#brasilidade", "#tupiniquim")),
    "europeu": ("#europeu", ("#europeu", "#europeia", "#europa", "#europe")),
    "estadunidense": ("#estadunidense", ("#estadunidense", "#eua", "#usa",
                                         "#estadosunidos", "#norteamericano")),
    "asiatico": ("#asiatico", ("#asiatico", "#asiatica", "#asia", "#oriental")),
    "africano": ("#africano", ("#africano", "#africana", "#africa", "#afro",
                               "#afrodescendente")),
    "internacional": ("#internacional", ("#internacional", "#global", "#mundial", "#world")),
    "misto": ("#misto", ("#misto", "#mistura", "#mixed", "#fusion", "#fusao", "#multicultural")),
    # cenas de fundo / B-roll usadas como visual por tras de um audio
    "fundo": ("#fundo", ("#fundo", "#broll", "#b-roll", "#background", "#cenabackground",
                         "#aesthetic", "#visual", "#vibe")),
    # funcoes narrativas para rotular trechos/videos (roteiros por funcao)
    "abertura": ("#abertura", ("#abertura", "#intro", "#inicio", "#nostalgia")),
    "comedia": ("#comedia", ("#comedia", "#meme", "#humor", "#gag", "#piada", "#comico")),
    "transicao": ("#transicao", ("#transicao", "#passagem", "#quebra", "#corte")),
    "acao": ("#acao", ("#acao", "#tensao", "#climax", "#batalha", "#alerta", "#perseguicao")),
    "emocional": ("#emocional", ("#emocional", "#emocao", "#emotivo", "#sentimental",
                                 "#despedida", "#reflexao")),
    "encerramento": ("#encerramento", ("#encerramento", "#final", "#creditos", "#desfecho",
                                      "#outro")),
}

# estilos que nao devem aparecer juntos num mesmo roteiro
CONFLITOS = {
    "sensual": {"romantico", "infantil", "religioso", "triste"},
    "romantico": {"sensual", "festejo"},
    "infantil": {"sensual"},
    "religioso": {"sensual"},
}

# palavras usadas para etiquetar automaticamente e para detectar o pedido do usuario
PALAVRAS = {
    "sensual": ("gata", "gato", "sensual", "sexy", "sexo", "sexual", "caliente", "excitante",
                "picante", "cama", "tesao", "seduz", "sedutor", "desejo", "corpo", "pegar",
                "malicia", "bunda", "peito", "erotico", "quente", "devagar", "faz de tudo"),
    "romantico": ("amor", "romantico", "romance", "apaixonado", "apaixonada", "te amo",
                  "coracao", "beijo", "beijar", "lindo", "linda", "juntos", "para sempre",
                  "paixao", "marido", "esposa", "namorada", "namorado", "cafe da manha"),
    "triste": ("triste", "tristeza", "sofrer", "sofrimento", "chorar", "choro", "lagrima",
               "saudade", "sozinho", "sozinha", "solidão", "solidao", "abandonado", "fim",
               "adeus", "partiu", "dor"),
    "festejo": ("festa", "festejo", "baile", "dancar", "danca", "pista", "balada", "alcool",
                "bebida", "cerveja", "copo", "garrafa", "reggaeton", "funk", "botar", "quebrar"),
    "religioso": ("deus", "jesus", "fe", "oracao", "louvor", "gospel", "senhor", "igreja",
                  "anjo", "abencoa", "abi"),
    "infantil": ("crianca", "criancas", "infantil", "familia", "escola", "brincar", "pula",
                 "patinho", "historinha", "conto", "desenho"),
    "motivacional": ("treino", "foco", "superar", "vitoria", "vencer", "forca", "luta",
                     "academia", "motivacao", "sonho", "corra"),
    "latino": ("latino", "latina", "latinos", "latinas", "latinoamericano", "latinoamericana",
               "latino-americano", "latino-americana", "hispano", "hispana", "mexicano",
               "mexicana", "colombiano", "colombiana", "cubano", "cubana", "argentino",
               "argentina", "chileno", "chilena", "peruano", "peruana", "venezuelano",
               "venezuelana"),
    "brasileiro": ("brasil", "brasileiro", "brasileira", "brasileiros", "brasileiras",
                   "nacional", "tupiniquim", "brasilidade", "sertanejo", "sertaneja",
                   "pagode", "samba", "forro", "axe", "mpb"),
    "europeu": ("europeu", "europeia", "europeus", "europeias", "europa", "europe",
                "frances", "francesa", "italiano", "italiana", "alemao", "alema",
                "russo", "russa", "grego", "grega", "sueco", "sueca", "holandes",
                "holandesa", "polones", "polonesa"),
    "estadunidense": ("estadunidense", "estadunidenses", "eua", "estados unidos", "usa",
                      "norte-americano", "norte-americana", "norteamericano",
                      "norteamericana", "hollywood", "country", "hip hop", "hip-hop",
                      "rnb", "r&b"),
    "asiatico": ("asiatico", "asiatica", "asiaticos", "asiaticas", "asia", "oriental",
                 "orientais", "japones", "japonesa", "japao", "chines", "chinesa", "china",
                 "coreano", "coreana", "coreia", "kpop", "k-pop", "jpop", "j-pop", "anime",
                 "indiano", "indiana", "india", "tailandes", "tailandesa", "vietnamita",
                 "filipino", "filipina"),
    "africano": ("africano", "africana", "africanos", "africanas", "africa", "afro",
                 "afrobeat", "afrobeat", "nigeriano", "nigeriana", "angolano", "angolana",
                 "mocambicano", "mocambicana", "queniano", "queniana", "sul-africano",
                 "sul-africana", "amapiano", "afrohouse", "afro house"),
    "internacional": ("internacional", "internacionais", "global", "mundial", "world",
                      "universal", "multinacional"),
    "misto": ("misto", "mista", "mistura", "misturado", "misturada", "mixed", "fusion",
              "fusao", "multicultural", "multicultura", "hibrido", "hibrida",
              "varias culturas", "varios paises"),
    "fundo": ("fundo", "cenas de fundo", "cena de fundo", "b-roll", "broll", "background",
              "aesthetic", "estetica", "visual", "vibe"),
}

_STOP = set(PALAVRAS)


def _norm(texto):
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.lower()


def normalizar_tag(tag):
    t = _norm(tag).strip()
    t = re.sub(r"[^#a-z0-9_]", "", t.replace(" ", "_"))
    if not t:
        return ""
    return t if t.startswith("#") else "#" + t


def normalizar_tags(lista):
    out = []
    for t in lista or []:
        t = normalizar_tag(t)
        if t and t not in out:
            out.append(t)
    return out


def carregar(path=TAGS_PATH):
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def salvar(tags, path=TAGS_PATH):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(tags, fp, ensure_ascii=False, indent=2)


def _chave_norm(texto):
    return re.sub(r"[^a-z0-9]+", "", _norm(os.path.splitext(os.path.basename(str(texto)))[0]))


def _chave_rel(texto):
    p = os.path.splitext(str(texto).replace("\\", "/"))[0]
    return re.sub(r"[^a-z0-9]+", "", _norm(p))


def tags_para(caminho, dados=None):
    """Retorna as hashtags de ambientacao de um video/trecho (basename, stem, pasta ou pasta/arquivo)."""
    dados = carregar() if dados is None else dados
    if not dados:
        return []
    p = str(caminho)
    stem = os.path.splitext(os.path.basename(p))[0]
    candidatos = {_chave_norm(p), _chave_norm(stem), _chave_rel(p)}
    pai = os.path.dirname(os.path.abspath(p))
    if pai:
        pai_nome = os.path.basename(pai)
        candidatos.add(_chave_norm(pai_nome))
        candidatos.add(_chave_rel(os.path.join(pai_nome, stem)))
    candidatos.discard("")
    for k, v in dados.items():
        chave = str(k)
        if _chave_rel(chave) in candidatos:
            return normalizar_tags(v)
        if "/" not in chave and "\\" not in chave and _chave_norm(chave) in candidatos:
            return normalizar_tags(v)
    return []


def grupos_da_tag(tag):
    t = normalizar_tag(tag)
    for grupo, (_canonica, variacoes) in GRUPOS.items():
        if t in {normalizar_tag(x) for x in variacoes}:
            return {grupo}
    return set()


def grupos_da_tags(tags):
    out = set()
    for t in tags or []:
        out |= grupos_da_tag(t)
    return out


def detectar_pedido(texto):
    """Descobre os grupos de ambientacao citados no pedido do usuario."""
    t = _norm(texto or "")
    t_tags = t.replace("_", " ")
    grupos = set()
    for grupo, (_canonica, variacoes) in GRUPOS.items():
        for v in (grupo, *variacoes):
            termo = normalizar_tag(v)[1:].replace("_", " ")
            if re.search(r"(?<![a-z0-9])" + re.escape(termo) + r"(?![a-z0-9])", t_tags):
                grupos.add(grupo)
                break
    for grupo, palavras in PALAVRAS.items():
        for p in palavras:
            if re.search(r"\b" + re.escape(_norm(p)) + r"\b", t):
                grupos.add(grupo)
                break
    return grupos


def _ler_texto(path, limite=20000):
    try:
        with open(path, encoding="utf-8", errors="ignore") as fp:
            return fp.read(limite)
    except OSError:
        return ""


def _texto_fonte(caminho):
    """Junta titulo, srt e letra (.txt/.lrc/.json) disponiveis para a fonte."""
    base = os.path.splitext(caminho)[0]
    partes = [os.path.basename(caminho)]
    for ext in (".srt", ".lrc", ".txt"):
        p = base + ext
        if os.path.isfile(p):
            partes.append(_ler_texto(p))
    stem = os.path.basename(base)
    for ext in (".txt", ".lrc"):
        p = os.path.join("meta", "lyrics", stem + ext)
        if os.path.isfile(p):
            partes.append(_ler_texto(p))
    return " ".join(partes)


def autotags(caminho):
    """Gera hashtags por palavras-chave do titulo/letra (heuristica simples)."""
    texto = _norm(_texto_fonte(caminho))
    pontos = {}
    for grupo, palavras in PALAVRAS.items():
        total = 0
        for p in palavras:
            total += len(re.findall(r"\b" + re.escape(_norm(p)) + r"\b", texto))
        if total >= 2:  # evita etiquetar por uma coincidencia isolada na letra
            pontos[grupo] = total
    if not pontos:
        return []
    escolhidos = sorted(pontos, key=pontos.get, reverse=True)[:2]
    return [GRUPOS[g][0] for g in escolhidos]


def conflitos_do_plano(plan, pedido=""):
    """Lista conflitos entre a ambientacao pedida e as etiquetas das fontes do plano."""
    desejados = set(detectar_pedido(pedido))
    for t in (plan.get("ambientacao") or []):
        desejados |= grupos_da_tag(t)
    if not desejados:
        return []
    dados = carregar()
    problemas = []
    for i, clipe in enumerate(plan.get("clipes") or [], 1):
        fonte = clipe.get("fonte") or clipe.get("video") or clipe.get("arquivo") or ""
        tags = tags_para(fonte, dados)
        if not tags:
            continue
        grupos = grupos_da_tags(tags)
        motivos = []
        for g in sorted(grupos):
            for d in sorted(desejados):
                if d != g and (d in CONFLITOS.get(g, set()) or g in CONFLITOS.get(d, set())):
                    motivos.append(f"{g} x {d}")
        if motivos:
            problemas.append(
                f"clipe {i} ({os.path.basename(str(fonte))}): tags {' '.join(tags)} "
                f"conflitam com o ambiente pedido ({', '.join(motivos)})")
    return problemas


def listar_fontes():
    fonts = []
    for folder in ("videos", "."):
        if os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                p = os.path.join(folder, f) if folder != "." else f
                if f.lower().endswith(VIDEO_EXTS) and os.path.isfile(p):
                    fonts.append(p)
    return fonts


def etiquetar_tudo(forcar=False):
    """Preenche meta/tags.json com etiquetas automaticas, preservando as manuais."""
    dados = {} if forcar else carregar()
    for p in listar_fontes():
        chave = os.path.basename(p)
        auto = autotags(p)
        if not auto:
            continue
        if chave not in dados:
            dados[chave] = auto
        else:
            dados[chave] = normalizar_tags(list(dados[chave]) + auto)
    salvar(dados)
    print(f"{len(dados)} fonte(s) etiquetada(s) em {TAGS_PATH}")
    for k in sorted(dados):
        print(f"  {k}: {' '.join(dados[k])}")
    return dados


def main(argv=None):
    from . import paths
    paths.init_workdir()
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--listar" in argv:
        for k, v in sorted(carregar().items()):
            print(f"{k}: {' '.join(normalizar_tags(v))}")
        return
    etiquetar_tudo(forcar="--forcar" in argv)


if __name__ == "__main__":
    main()
