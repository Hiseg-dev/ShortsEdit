"""Pasta de trabalho configuravel (entradas/saidas) do ShortsEdit.

A pasta de trabalho guarda videos/, out/, trechos/, meta/, assets/ e ai_config.json.
Padrao: ~/Documents/ShortsEdit (criada automaticamente). Pode ser trocada pela
interface/menu ou pela variavel de ambiente SHORTSEDIT_WORKDIR.
"""
import json
import os
import shutil
import subprocess
import sys

APP_NAME = "ShortsEdit"
SUBDIRS = ("videos", os.path.join("out", "menu"), "trechos", "meta",
           os.path.join("meta", "roteiros"), "assets")


def _config_dir():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, APP_NAME)


def config_path():
    return os.path.join(_config_dir(), "config.json")


def default_workdir():
    return os.path.join(os.path.expanduser("~"), "Documents", APP_NAME)


def load_workdir():
    env = os.environ.get("SHORTSEDIT_WORKDIR")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    try:
        with open(config_path(), encoding="utf-8") as fp:
            wd = json.load(fp).get("workdir")
        if wd:
            return os.path.abspath(os.path.expanduser(wd))
    except Exception:
        pass
    return default_workdir()


def save_workdir(path):
    os.makedirs(_config_dir(), exist_ok=True)
    with open(config_path(), "w", encoding="utf-8") as fp:
        json.dump({"workdir": os.path.abspath(path)}, fp, ensure_ascii=False, indent=2)


def ensure_layout(root):
    for sub in SUBDIRS:
        os.makedirs(os.path.join(root, sub), exist_ok=True)


def init_workdir(root=None):
    """Cria a estrutura da pasta de trabalho (se preciso) e muda o cwd para ela."""
    root = os.path.abspath(os.path.expanduser(root or load_workdir()))
    ensure_layout(root)
    if root == os.path.abspath(default_workdir()):
        dst = os.path.join(root, "ai_config.json")
        src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ai_config.json")
        if not os.path.isfile(dst) and os.path.isfile(src):
            try:
                shutil.copyfile(src, dst)
            except Exception:
                pass
    os.chdir(root)
    return root


def set_workdir(path):
    path = os.path.abspath(os.path.expanduser(path))
    save_workdir(path)
    return init_workdir(path)


def open_path(path):
    path = os.path.abspath(path)
    if os.name == "nt":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
