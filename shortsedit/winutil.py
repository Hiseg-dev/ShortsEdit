"""Executa processos externos sem abrir janela de console no Windows (exe empacotado)."""
import os
import subprocess

NO_WINDOW = ({"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
             if os.name == "nt" else {})


def run(cmd, **kw):
    opts = dict(NO_WINDOW)
    opts.update(kw)
    return subprocess.run(cmd, **opts)


def check_output(cmd, **kw):
    opts = dict(NO_WINDOW)
    opts.update(kw)
    return subprocess.check_output(cmd, **opts)


def popen(cmd, **kw):
    opts = dict(NO_WINDOW)
    opts.update(kw)
    return subprocess.Popen(cmd, **opts)
