"""Historico de roteiros (planos JSON) gerados pelo agente de IA.

Cada roteiro fica em meta/roteiros/ para poder ser gerado manualmente depois
(GUI: Historico de roteiros; terminal: python -m shortsedit.roteiros gerar N).
"""
import json
import os
import sys
import time

DIR = os.path.join("meta", "roteiros")


def _slug(texto):
    out = "".join(c if c.isalnum() else "_" for c in str(texto or "roteiro"))
    return out.strip("_")[:40] or "roteiro"


def salvar_plano(plan, pedido="", diretorio=DIR):
    """Grava o plano da IA no historico e devolve o caminho do arquivo."""
    os.makedirs(diretorio, exist_ok=True)
    agora = time.strftime("%Y%m%d_%H%M%S")
    base = f"{agora}_{_slug(plan.get('titulo'))}.json"
    path = os.path.join(diretorio, base)
    n = 2
    while os.path.exists(path):
        path = os.path.join(diretorio, base[:-5] + f"_{n}.json")
        n += 1
    clean = {k: v for k, v in plan.items() if not str(k).startswith("_")}
    registro = {
        "titulo": str(plan.get("titulo") or "roteiro"),
        "criado_em": time.strftime("%Y-%m-%d %H:%M:%S"),
        "pedido": str(pedido or ""),
        "ambientacao": list(plan.get("ambientacao") or []),
        "plano": clean,
    }
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(registro, fp, ensure_ascii=False, indent=2)
    return path


def salvar_md(texto, titulo="roteiro", pedido="", diretorio=DIR):
    """Grava um roteiro textual (.md) no historico e devolve o caminho."""
    os.makedirs(diretorio, exist_ok=True)
    agora = time.strftime("%Y%m%d_%H%M%S")
    base = f"{agora}_{_slug(titulo)}.md"
    path = os.path.join(diretorio, base)
    n = 2
    while os.path.exists(path):
        path = os.path.join(diretorio, base[:-3] + f"_{n}.md")
        n += 1
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(str(texto or "").rstrip() + "\n")
    return path


def carregar(path):
    """Devolve o plano puro (compativel com plano antigo gravado sem envelope)."""
    with open(path, encoding="utf-8") as fp:
        data = json.load(fp)
    if isinstance(data, dict) and isinstance(data.get("plano"), dict):
        return data["plano"]
    return data


def listar(diretorio=DIR):
    if not os.path.isdir(diretorio):
        return []
    out = []
    for f in os.listdir(diretorio):
        path = os.path.join(diretorio, f)
        if f.endswith(".md"):
            try:
                with open(path, encoding="utf-8") as fp:
                    txt = fp.read()
                titulo = next((ln.strip().lstrip("#").strip() for ln in txt.splitlines()
                               if ln.strip().startswith("#") and ln.strip().lstrip("#").strip()),
                              os.path.splitext(f)[0])
                out.append({
                    "path": path,
                    "arquivo": f,
                    "titulo": titulo,
                    "criado_em": time.strftime("%Y-%m-%d %H:%M:%S",
                                               time.localtime(os.path.getmtime(path))),
                    "pedido": "",
                    "ambientacao": [],
                    "n_clipes": 0,
                    "mtime": os.path.getmtime(path),
                    "tipo": "md",
                })
            except Exception:
                continue
            continue
        if not f.endswith(".json"):
            continue
        try:
            with open(path, encoding="utf-8") as fp:
                data = json.load(fp)
            registro = data.get("plano") if isinstance(data.get("plano"), dict) else data
            if not isinstance(registro, dict):
                continue
            clipes = registro.get("clipes") or []
            out.append({
                "path": path,
                "arquivo": f,
                "titulo": data.get("titulo") or registro.get("titulo") or "roteiro",
                "criado_em": data.get("criado_em") or time.strftime(
                    "%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(path))),
                "pedido": data.get("pedido") or "",
                "ambientacao": data.get("ambientacao") or registro.get("ambientacao") or [],
                "n_clipes": len(clipes),
                "mtime": os.path.getmtime(path),
                "tipo": "json",
            })
        except Exception:
            continue
    out.sort(key=lambda r: r["mtime"], reverse=True)
    return out


def main(argv=None):
    from . import paths
    paths.init_workdir()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("gerar", "executar"):
        if len(argv) < 2:
            raise SystemExit("uso: python -m shortsedit.roteiros gerar <numero|arquivo>")
        ref = argv[1]
        if ref.isdigit():
            itens = listar()
            if not (1 <= int(ref) <= len(itens)):
                raise SystemExit(f"roteiro {ref} nao existe (total: {len(itens)})")
            path = itens[int(ref) - 1]["path"]
        else:
            path = ref
        from .editor import render_plan
        plan = carregar(path)
        print(f"Gerando roteiro: {path}")
        print(f"mix gerado: {render_plan(plan)}")
        return
    itens = listar()
    if not itens:
        print(f"Nenhum roteiro em {DIR}. Peca um mix ao assistente IA.")
        return
    for i, r in enumerate(itens, 1):
        tags = " ".join(r["ambientacao"])
        print(f"{i:2d}) {r['criado_em']} | {r['titulo'][:40]} | {r['n_clipes']} clipe(s)"
              + (f" | {tags}" if tags else ""))
        if r["pedido"]:
            print(f"    pedido: {r['pedido'][:90]}")
    print("\nPara gerar manualmente: python -m shortsedit.roteiros gerar <numero>")


if __name__ == "__main__":
    main()
