"""Workspace em RAM dos arquivos-texto da pasta de trabalho.

Espelha .json/.txt/.md/.lrc/.srt (e derivados) na memoria durante a execucao,
mantem um livro-caixa (journal) de alteracoes e salva backups zip periodicos
em meta/backups/. A escrita e write-through no disco; segredos (ai_config.json,
cookies) ficam de fora.
"""
import hashlib
import json
import os
import shutil
import sys
import threading
import time
import zipfile

EXTS = (".json", ".txt", ".md", ".lrc", ".srt", ".csv", ".ini", ".yaml", ".yml", ".toml")
PULAR_DIRS = {".git", ".venv", "__pycache__", "videos", "out", "assets", "backups"}
SEGREDOS = ("ai_config.json", "cookie")
JOURNAL = os.path.join("meta", "workspace_journal.jsonl")


def _hash(texto):
    return hashlib.sha1(texto.encode("utf-8", "replace")).hexdigest()


class Workspace:
    def __init__(self, root=".", backup_dir=None, max_backups=10):
        self.root = os.path.abspath(root or ".")
        self.backup_dir = os.path.abspath(backup_dir or os.path.join(self.root, "meta", "backups"))
        self.max_backups = max_backups
        self.arquivos = {}
        self.journal = []
        self.lock = threading.RLock()
        self.dirty = False
        self.ultimo_backup = time.time()

    def _abs(self, rel):
        return os.path.join(self.root, rel.replace("/", os.sep))

    def _permitido(self, rel):
        rel = str(rel).replace("\\", "/")
        base = os.path.basename(rel).lower()
        if any(s in base for s in SEGREDOS):
            return False
        if base.startswith("workspace_journal"):
            return False
        if any(p in rel.split("/") for p in PULAR_DIRS):
            return False
        return rel.lower().endswith(EXTS)

    def carregar(self):
        with self.lock:
            self.arquivos = {}
            for dirpath, dirnames, files in os.walk(self.root):
                dirnames[:] = [d for d in dirnames if d not in PULAR_DIRS]
                for f in files:
                    p = os.path.join(dirpath, f)
                    rel = os.path.relpath(p, self.root).replace(os.sep, "/")
                    if not self._permitido(rel):
                        continue
                    try:
                        with open(p, encoding="utf-8", errors="replace") as fp:
                            txt = fp.read()
                        st = os.stat(p)
                    except OSError:
                        continue
                    self.arquivos[rel] = {"conteudo": txt, "mtime": st.st_mtime,
                                          "size": st.st_size, "hash": _hash(txt)}
            self.dirty = False
            return len(self.arquivos)

    def _evento(self, acao, rel, antes=None, depois=None, origem="app"):
        ev = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "acao": acao, "path": rel,
              "antes": antes, "depois": depois, "origem": origem}
        self.journal.append(ev)
        try:
            jp = os.path.join(self.root, JOURNAL)
            os.makedirs(os.path.dirname(jp), exist_ok=True)
            with open(jp, "a", encoding="utf-8") as fp:
                fp.write(json.dumps(ev, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return ev

    def ler(self, rel):
        rel = str(rel).replace("\\", "/")
        with self.lock:
            item = self.arquivos.get(rel)
            if item is not None:
                return item["conteudo"]
            p = self._abs(rel)
            if os.path.isfile(p):
                with open(p, encoding="utf-8", errors="replace") as fp:
                    return fp.read()
            return None

    def listar(self, prefixo=""):
        prefixo = str(prefixo or "").replace("\\", "/")
        with self.lock:
            return sorted(k for k in self.arquivos if k.startswith(prefixo))

    def buscar(self, termo):
        termo = str(termo or "").lower()
        if not termo:
            return []
        with self.lock:
            return sorted(k for k, v in self.arquivos.items() if termo in v["conteudo"].lower())

    def escrever(self, rel, conteudo, origem="app"):
        rel = str(rel).replace("\\", "/")
        conteudo = str(conteudo)
        with self.lock:
            anterior = self.arquivos.get(rel, {}).get("hash")
            p = self._abs(rel)
            os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
            with open(p, "w", encoding="utf-8") as fp:
                fp.write(conteudo)
            st = os.stat(p)
            self.arquivos[rel] = {"conteudo": conteudo, "mtime": st.st_mtime,
                                  "size": st.st_size, "hash": _hash(conteudo)}
            self._evento("escrita", rel, anterior, _hash(conteudo), origem)
            self.dirty = True
            return p

    def sincronizar(self):
        """Detecta mudancas feitas fora do workspace (ex.: outros modulos/editor)."""
        with self.lock:
            vistos = set()
            mudou = False
            for dirpath, dirnames, files in os.walk(self.root):
                dirnames[:] = [d for d in dirnames if d not in PULAR_DIRS]
                for f in files:
                    p = os.path.join(dirpath, f)
                    rel = os.path.relpath(p, self.root).replace(os.sep, "/")
                    if not self._permitido(rel):
                        continue
                    vistos.add(rel)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    item = self.arquivos.get(rel)
                    if (item is None or abs(st.st_mtime - item.get("mtime", 0)) > 0.001
                            or st.st_size != item.get("size", -1)):
                        try:
                            with open(p, encoding="utf-8", errors="replace") as fp:
                                txt = fp.read()
                        except OSError:
                            continue
                        h = _hash(txt)
                        if item is None:
                            self._evento("novo", rel, None, h, "externo")
                            mudou = True
                        elif h != item.get("hash"):
                            self._evento("alterado", rel, item.get("hash"), h, "externo")
                            mudou = True
                        self.arquivos[rel] = {"conteudo": txt, "mtime": st.st_mtime,
                                              "size": st.st_size, "hash": h}
            for rel in list(self.arquivos):
                if rel not in vistos:
                    self._evento("removido", rel, self.arquivos[rel].get("hash"), None, "externo")
                    del self.arquivos[rel]
                    mudou = True
            if mudou:
                self.dirty = True
            return mudou

    def backup(self, motivo="periodico"):
        with self.lock:
            self.sincronizar()
            os.makedirs(self.backup_dir, exist_ok=True)
            nome = f"workspace_{time.strftime('%Y%m%d_%H%M%S')}_{motivo}.zip"
            dst = os.path.join(self.backup_dir, nome)
            n = 2
            while os.path.exists(dst):
                dst = os.path.join(self.backup_dir, nome[:-4] + f"_{n}.zip")
                n += 1
            manifest = {"criado_em": time.strftime("%Y-%m-%d %H:%M:%S"), "motivo": motivo,
                        "arquivos": {k: v["hash"] for k, v in self.arquivos.items()}}
            with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
                for rel, item in self.arquivos.items():
                    zf.writestr(rel, item["conteudo"])
            self.dirty = False
            self.ultimo_backup = time.time()
            self._limpar_backups()
            return dst

    def _limpar_backups(self):
        try:
            zips = sorted(
                (os.path.join(self.backup_dir, f) for f in os.listdir(self.backup_dir)
                 if f.startswith("workspace_") and f.endswith(".zip")),
                key=lambda p: os.path.getmtime(p))
            for p in zips[:-self.max_backups]:
                try:
                    os.remove(p)
                except OSError:
                    pass
        except OSError:
            pass

    def talvez_backup(self, intervalo=60.0, motivo="periodico"):
        with self.lock:
            if self.sincronizar() or self.dirty:
                if time.time() - self.ultimo_backup >= float(intervalo):
                    return self.backup(motivo)
            return None

    def restaurar(self, zip_path):
        with self.lock:
            with zipfile.ZipFile(zip_path) as zf:
                for nome in zf.namelist():
                    if nome == "manifest.json" or nome.endswith("/"):
                        continue
                    if not self._permitido(nome):
                        continue
                    p = self._abs(nome)
                    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
                    with zf.open(nome) as src, open(p, "wb") as out:
                        shutil.copyfileobj(src, out)
            self.carregar()
            self._evento("restaurado", zip_path, None, None, "usuario")
            return len(self.arquivos)

    def backups(self):
        if not os.path.isdir(self.backup_dir):
            return []
        return sorted(os.path.join(self.backup_dir, f) for f in os.listdir(self.backup_dir)
                      if f.startswith("workspace_") and f.endswith(".zip"))


def main():
    from . import paths
    paths.init_workdir()
    argv = sys.argv[1:]
    ws = Workspace(".")
    n = ws.carregar()
    if "--backup" in argv:
        print("backup:", ws.backup("manual"))
    elif "--restaurar" in argv:
        i = argv.index("--restaurar")
        alvo = argv[i + 1] if i + 1 < len(argv) else (ws.backups()[-1] if ws.backups() else "")
        if not alvo:
            raise SystemExit("nenhum backup encontrado")
        print("restaurado:", ws.restaurar(alvo), "arquivo(s) de", alvo)
    elif "--listar" in argv:
        for k in ws.listar():
            print(k)
    else:
        print(f"{n} arquivo(s) de texto no workspace; backups: {len(ws.backups())}")


if __name__ == "__main__":
    main()
