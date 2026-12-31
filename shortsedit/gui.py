import contextlib
import io
import json
import os
import queue
import re
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from . import contextos, roteiros
from .aleatorio import AVATAR, available_thumbs, make_placeholder_avatar, random_effect_cycle, random_recipe
from .editor import (AUDIO_STYLES, EMOJI_AVATAR_DIR, PRESETS, TEXT_ANIMS, TEXT_COLORS, TEXT_FONTS,
                     TEXT_ORIENTATIONS, TEXT_POSITIONS, TEXT_STYLES, contexto_dos_arquivos,
                     ensure_emoji_avatars, probe_duration, render_clips, render_plan,
                     resolver_texto_efeito)
from .menu import (TRECHOS, VIDEO_EXTS, _natural_key, available_trechos, is_trecho_mp4,
                   render_trecho_mp4, trecho_text, trechos_for, video_title)
from .trechos import (capitulos_do_video, make_trechos, make_trechos_capitulos, make_trechos_tempo,
                      safe_name)

OUT = os.path.join("out", "menu")
CHAT_HIST_PATH = os.path.join("meta", "chat_hist.json")


def carregar_chat_hist(path=CHAT_HIST_PATH):
    try:
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
        if isinstance(data, list):
            return [str(x) for x in data if str(x).strip()]
    except Exception:
        pass
    return []


def salvar_chat_hist(hist, path=CHAT_HIST_PATH):
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(list(hist)[-100:], fp, ensure_ascii=False, indent=2)
    except Exception:
        pass


_HERE = os.path.dirname(os.path.abspath(__file__))
ICON_PNG = os.path.join(_HERE, "assets", "icon.png")
ICON_ICO = os.path.join(_HERE, "assets", "icon.ico")


def aplicar_icone(win):
    """Define o icone da janela (e das proximas janelas) do ShortsEdit."""
    try:
        win._icone = tk.PhotoImage(file=ICON_PNG)
        win.iconphoto(True, win._icone)
    except Exception:
        try:
            win.iconbitmap(ICON_ICO)
        except Exception:
            pass

# temas da interface (neon = roxo/rosa, azul = azulada, verde = verdeada)
THEMES = {
    "neon": {
        "BG": "#120f2b", "PANEL": "#1a1640", "FIELD": "#0d0b22", "FG": "#ece9ff",
        "CHAT_FG": "#c7c2e0", "MUTED": "#9a93c9", "BORDER": "#3a3170", "ACCENT": "#e94fb5",
        "ACCENT_HOVER": "#ff6fc9", "ACCENT2": "#38d6e8", "BTN": "#2a2358",
        "BTN_HOVER": "#3a3178", "SEL": "#4c3a8f",
    },
    "azul": {
        "BG": "#0a1424", "PANEL": "#11223a", "FIELD": "#07101d", "FG": "#e8f2ff",
        "CHAT_FG": "#c2d2e6", "MUTED": "#8ea8c9", "BORDER": "#274a73", "ACCENT": "#3fa9ff",
        "ACCENT_HOVER": "#73c2ff", "ACCENT2": "#7fe3ff", "BTN": "#173253",
        "BTN_HOVER": "#244a78", "SEL": "#2d5f9c",
    },
    "verde": {
        "BG": "#0a1812", "PANEL": "#11261b", "FIELD": "#07130c", "FG": "#e8fff1",
        "CHAT_FG": "#c1dbcd", "MUTED": "#8fb8a1", "BORDER": "#2b5a42", "ACCENT": "#39d98a",
        "ACCENT_HOVER": "#66f0aa", "ACCENT2": "#8fe8c0", "BTN": "#173d2a",
        "BTN_HOVER": "#24593e", "SEL": "#2d7a52",
    },
}
UI_PREFS = os.path.join("meta", "ui.json")

BG = THEMES["neon"]["BG"]
PANEL = THEMES["neon"]["PANEL"]
FIELD = THEMES["neon"]["FIELD"]
FG = THEMES["neon"]["FG"]
CHAT_FG = THEMES["neon"]["CHAT_FG"]
MUTED = THEMES["neon"]["MUTED"]
BORDER = THEMES["neon"]["BORDER"]
ACCENT = THEMES["neon"]["ACCENT"]
ACCENT_HOVER = THEMES["neon"]["ACCENT_HOVER"]
ACCENT2 = THEMES["neon"]["ACCENT2"]
BTN = THEMES["neon"]["BTN"]
BTN_HOVER = THEMES["neon"]["BTN_HOVER"]
SEL = THEMES["neon"]["SEL"]


def set_palette(name):
    global BG, PANEL, FIELD, FG, CHAT_FG, MUTED, BORDER, ACCENT, ACCENT_HOVER, ACCENT2, BTN, BTN_HOVER, SEL
    p = THEMES.get(name, THEMES["neon"])
    BG, PANEL, FIELD, FG, CHAT_FG, MUTED = p["BG"], p["PANEL"], p["FIELD"], p["FG"], p["CHAT_FG"], p["MUTED"]
    BORDER, ACCENT, ACCENT_HOVER, ACCENT2 = p["BORDER"], p["ACCENT"], p["ACCENT_HOVER"], p["ACCENT2"]
    BTN, BTN_HOVER, SEL = p["BTN"], p["BTN_HOVER"], p["SEL"]
    return p


def load_theme():
    try:
        with open(UI_PREFS, encoding="utf-8") as fp:
            nome = json.load(fp).get("tema")
        return nome if nome in THEMES else "neon"
    except Exception:
        return "neon"


def save_theme(name):
    try:
        os.makedirs(os.path.dirname(UI_PREFS) or ".", exist_ok=True)
        with open(UI_PREFS, "w", encoding="utf-8") as fp:
            json.dump({"tema": name}, fp, indent=2)
    except Exception:
        pass


def _recolor_tree(widget, mapping):
    opts = ("bg", "fg", "background", "foreground", "selectbackground", "selectforeground",
            "highlightbackground", "highlightcolor", "insertbackground", "activebackground",
            "activeforeground")
    try:
        for opt in opts:
            try:
                cur = str(widget.cget(opt))
            except Exception:
                continue
            novo = mapping.get(cur.lower())
            if novo:
                try:
                    widget.configure(**{opt: novo})
                except Exception:
                    pass
        if isinstance(widget, tk.Text):
            for tag in widget.tag_names():
                for opt in ("foreground", "background"):
                    try:
                        cur = str(widget.tag_cget(tag, opt))
                    except Exception:
                        continue
                    novo = mapping.get(cur.lower())
                    if novo:
                        try:
                            widget.tag_configure(tag, **{opt: novo})
                        except Exception:
                            pass
    except Exception:
        pass
    for child in widget.winfo_children():
        _recolor_tree(child, mapping)


def apply_theme(root, _name=None):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=FG, fieldbackground=FIELD,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                    troughcolor=FIELD, focuscolor=ACCENT, font=("Segoe UI", 10))
    style.configure("TFrame", background=BG)
    style.configure("Panel.TFrame", background=PANEL)
    style.configure("TLabel", background=PANEL, foreground=FG)
    style.configure("Header.TLabel", background=BG, foreground=ACCENT, font=("Segoe UI", 20, "bold"))
    style.configure("Sub.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
    style.configure("TLabelframe", background=PANEL, bordercolor=BORDER, relief="groove")
    style.configure("TLabelframe.Label", background=PANEL, foreground=ACCENT2, font=("Segoe UI", 10, "bold"))
    style.configure("TButton", background=BTN, foreground=FG, bordercolor=BORDER, padding=(8, 5))
    style.map("TButton", background=[("active", BTN_HOVER)], foreground=[("disabled", MUTED)])
    style.configure("Accent.TButton", background=ACCENT, foreground=BG, font=("Segoe UI", 12, "bold"),
                    padding=(8, 8), borderwidth=0)
    style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", MUTED)],
              foreground=[("disabled", BG)])
    style.configure("TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG,
                    selectbackground=SEL, selectforeground=FG)
    style.configure("Tall.TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG,
                    selectbackground=SEL, selectforeground=FG, padding=(8, 5))
    style.configure("TCombobox", fieldbackground=FIELD, background=PANEL, foreground=FG,
                    arrowcolor=ACCENT2, selectbackground=SEL, selectforeground=FG, bordercolor=BORDER)
    style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
              arrowcolor=[("active", ACCENT)])
    style.configure("TCheckbutton", background=PANEL, foreground=FG)
    style.map("TCheckbutton", background=[("active", PANEL)], indicatorcolor=[("selected", ACCENT)])
    style.configure("Vertical.TScrollbar", background=BTN, troughcolor=BG, bordercolor=BG,
                    arrowcolor=ACCENT2)
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 7),
                    bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL)
    style.map("TNotebook.Tab",
              background=[("selected", SEL), ("active", BTN_HOVER)],
              foreground=[("selected", FG), ("active", FG)])
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", SEL)
    root.option_add("*TCombobox*Listbox.selectForeground", FG)


def collect_videos():
    raw = []
    for folder in ("videos", "."):
        if os.path.isdir(folder):
            raw += [os.path.join(folder, f) if folder != "." else f for f in os.listdir(folder)
                    if f.lower().endswith(VIDEO_EXTS) and os.path.isfile(os.path.join(folder, f))]
    raw.sort(key=lambda p: os.path.basename(p).lower())
    gen = []
    if os.path.isdir(TRECHOS):
        for root, _, files in os.walk(TRECHOS):
            for f in files:
                if f.lower().endswith(".mp4"):
                    gen.append(os.path.join(root, f))
    gen.sort(key=_natural_key)
    out = []
    for p in raw:
        ttl = video_title(p)
        out.append((p, f"VIDEO  {os.path.basename(p)}" + (f"  |  {ttl[:50]}" if ttl else "")))
    for g in gen:
        txt = trecho_text(g)
        ttl = ""
        j = os.path.splitext(g)[0] + ".json"
        if os.path.isfile(j):
            try:
                with open(j, encoding="utf-8") as fp:
                    v = json.load(fp).get("video")
                if v:
                    ttl = video_title(v) or ""
            except Exception:
                pass
        rot = ttl or os.path.basename(g)
        out.append((g, f"TRECHO {rot[:50]}" + (f"  |  {txt[:40]}" if txt else "")))
    return out


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        from . import paths
        self.paths = paths
        self.workdir = paths.init_workdir()
        self.emoji_avatares = ensure_emoji_avatars()
        from .workspace import Workspace
        self.workspace = Workspace(".")
        self.workspace.carregar()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.title("ShortsEdit - editor de videos para status")
        self.geometry("1000x920")
        self.minsize(900, 820)
        self.q = queue.Queue()
        self.busy = False
        self._done = False
        self.tema_atual = load_theme()
        set_palette(self.tema_atual)
        self.configure(bg=BG)
        apply_theme(self, self.tema_atual)
        aplicar_icone(self)

        hdr = ttk.Frame(self, padding=(12, 10, 12, 6))
        hdr.pack(fill="x")
        ttk.Label(hdr, text="ShortsEdit", style="Header.TLabel").pack(side="left")
        ttk.Label(hdr, text="  editor de videos para status", style="Sub.TLabel").pack(side="left", pady=(10, 0))
        ttk.Button(hdr, text="Config. IA", command=self.open_settings).pack(side="right")
        ttk.Button(hdr, text="Contextos", command=self.open_contextos).pack(side="right", padx=(0, 6))
        self.var_tema = tk.StringVar(value=self.tema_atual)
        cb_tema = ttk.Combobox(hdr, textvariable=self.var_tema, values=tuple(THEMES),
                               state="readonly", width=8)
        cb_tema.pack(side="right", padx=(0, 6))
        cb_tema.bind("<<ComboboxSelected>>", self.change_theme)
        ttk.Label(hdr, text="Tema").pack(side="right", padx=(10, 4))

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tab_frames = {}
        for key, titulo in (("studio", "Studio"), ("ia", "Assistente IA"),
                            ("roteiros", "Roteiros"), ("renders", "Renderizações"),
                            ("sobre", "Sobre")):
            frm = ttk.Frame(self.nb)
            self.nb.add(frm, text=titulo)
            self.tab_frames[key] = frm
        self._tabs_built = {"studio": True}
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab)

        tab_studio = self.tab_frames["studio"]
        top = ttk.Frame(tab_studio, padding=10)
        top.pack(fill="both", expand=True)

        bar_dir = ttk.Frame(top)
        bar_dir.pack(fill="x", pady=(6, 0))
        self.dir_var = tk.StringVar(value=f"Pasta de trabalho: {self.workdir}")
        ttk.Label(bar_dir, textvariable=self.dir_var, style="Sub.TLabel").pack(side="left")
        ttk.Button(bar_dir, text="Abrir diretorio",
                   command=lambda: self.open_dir()).pack(side="right")
        ttk.Button(bar_dir, text="Abrir videos",
                   command=lambda: self.open_dir("videos")).pack(side="right", padx=(0, 4))
        ttk.Button(bar_dir, text="Padrao (Documentos)",
                   command=self.use_default_workdir).pack(side="right", padx=(0, 4))
        ttk.Button(bar_dir, text="Mudar diretorio...",
                   command=lambda: self.change_workdir()).pack(side="right", padx=(0, 4))

        frm_files = ttk.LabelFrame(top, text="1) Arquivos (selecione um ou mais)", padding=6)
        frm_files.pack(fill="x", pady=(8, 0))
        self.files_lb = tk.Listbox(frm_files, height=6, selectmode="extended", activestyle="none",
                                   bg=FIELD, fg=FG, selectbackground=SEL, selectforeground=FG,
                                   highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT2,
                                   relief="flat", font=("Segoe UI", 10))
        sb = ttk.Scrollbar(frm_files, orient="vertical", command=self.files_lb.yview)
        self.files_lb.configure(yscrollcommand=sb.set)
        ttk.Button(frm_files, text="Editar tags do selecionado",
                   command=self.editar_tags).pack(side="bottom", fill="x", pady=(4, 0))
        self.files_lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.entry_paths = []
        self.refresh_files()

        frm_t = ttk.LabelFrame(top, text="2) Trecho (vale para os arquivos selecionados e para baixar clipe)", padding=6)
        frm_t.pack(fill="x", pady=(6, 0))
        self.var_start = tk.StringVar(value="0")
        self.var_end = tk.StringVar(value="10")
        self.var_fade = tk.StringVar(value="0.5")
        for label, var in (("Inicio (s ou mm:ss)", self.var_start), ("Fim (s ou mm:ss)", self.var_end),
                           ("Fade (s)", self.var_fade)):
            ttk.Label(frm_t, text=label).pack(side="left")
            ttk.Entry(frm_t, textvariable=var, width=8).pack(side="left", padx=(2, 12))
        ttk.Button(frm_t, text="Criar trecho (mp4)", command=self.on_criar_trecho).pack(
            side="left", padx=(8, 0))
        ttk.Button(frm_t, text="Trechos (lote)...", command=self.open_trechos).pack(
            side="left", padx=(6, 0))
        ttk.Button(frm_t, text="Videobook...", command=self.open_videobook).pack(
            side="left", padx=(6, 0))

        mid = ttk.Frame(top)
        mid.pack(fill="x", pady=(6, 0))

        frm_opt = ttk.LabelFrame(mid, text="3) Efeitos", padding=6)
        frm_opt.pack(side="left", fill="both", expand=True)

        self.var_mode = tk.StringVar(value="controlado")
        self.var_speed = tk.StringVar(value="0.8")
        self.var_split = tk.BooleanVar(value=False)
        self.var_cards = tk.BooleanVar(value=False)
        self.var_color = tk.StringVar(value="auto")
        self.var_zoom = tk.StringVar(value="nenhum")
        self.var_frame = tk.StringVar(value="nenhuma")
        self.var_style = tk.StringVar(value="auto")
        self.var_font = tk.StringVar(value="auto")
        self.var_text_color = tk.StringVar(value="auto")
        self.var_texture = tk.StringVar(value="nenhuma")
        self.var_pos = tk.StringVar(value="auto")
        self.var_orient = tk.StringVar(value="auto")
        self.var_anim = tk.StringVar(value="auto")
        self.var_audio = tk.StringVar(value="original")
        self.var_cycle = tk.StringVar(value="nao")
        self.var_text = tk.StringVar(value="")
        self.var_thumb = tk.StringVar(value="nenhuma")
        self.var_avatar = tk.StringVar(value="")
        self.var_watermark_on = tk.BooleanVar(value=False)
        self.var_watermark = tk.StringVar(value="")

        rows = [
            ("Modo", ttk.Combobox(frm_opt, textvariable=self.var_mode, values=("controlado", "aleatorio"),
                                    state="readonly", width=14)),
            ("Slow (0.5-2.0 / sem)", ttk.Entry(frm_opt, textvariable=self.var_speed, width=14)),
            ("Filtro de cor", ttk.Combobox(frm_opt, textvariable=self.var_color,
                                           values=("auto", "nenhum") + tuple(PRESETS),
                                           state="readonly", width=14)),
            ("Zoom", ttk.Combobox(frm_opt, textvariable=self.var_zoom, values=("nenhum", "in", "pan"),
                                  state="readonly", width=14)),
            ("Moldura", ttk.Combobox(frm_opt, textvariable=self.var_frame, values=("nenhuma", "borda"),
                                     state="readonly", width=14)),
            ("Estilo do texto", ttk.Combobox(frm_opt, textvariable=self.var_style,
                                             values=("auto",) + TEXT_STYLES,
                                             state="readonly", width=14)),
            ("Fonte do texto", ttk.Combobox(frm_opt, textvariable=self.var_font,
                                            values=("auto",) + TEXT_FONTS,
                                            state="readonly", width=14)),
            ("Cor do texto", ttk.Combobox(frm_opt, textvariable=self.var_text_color,
                                          values=("auto",) + TEXT_COLORS,
                                          state="readonly", width=14)),
            ("Posicao do texto", ttk.Combobox(frm_opt, textvariable=self.var_pos,
                                              values=("auto",) + TEXT_POSITIONS,
                                              state="readonly", width=14)),
            ("Orientacao do texto", ttk.Combobox(frm_opt, textvariable=self.var_orient,
                                                 values=("auto",) + TEXT_ORIENTATIONS,
                                                 state="readonly", width=14)),
            ("Textura", ttk.Combobox(frm_opt, textvariable=self.var_texture, values=("nenhuma", "grao", "luz"),
                                     state="readonly", width=14)),
            ("Animacao do texto", ttk.Combobox(frm_opt, textvariable=self.var_anim,
                                               values=("auto",) + TEXT_ANIMS,
                                               state="readonly", width=14)),
            ("Estilo de audio", ttk.Combobox(frm_opt, textvariable=self.var_audio,
                                             values=("original",) + tuple(AUDIO_STYLES), state="readonly", width=14)),
            ("Transicao de efeito", ttk.Combobox(frm_opt, textvariable=self.var_cycle,
                                                 values=("nao", "10", "15", "20"), state="readonly", width=14)),
            ("Texto", ttk.Entry(frm_opt, textvariable=self.var_text, width=20)),
            ("Thumb", ttk.Combobox(frm_opt, textvariable=self.var_thumb,
                                   values=("nenhuma",) + tuple(available_thumbs()), state="readonly", width=24)),
            ("Marca d'agua", ttk.Checkbutton(frm_opt, text="ativar", variable=self.var_watermark_on)),
            ("Divulgacao (marca)", ttk.Entry(frm_opt, textvariable=self.var_watermark, width=20)),
        ]
        per = (len(rows) + 1) // 2
        for i, (label, widget) in enumerate(rows):
            col = (i // per) * 2
            ttk.Label(frm_opt, text=label).grid(row=i % per, column=col, sticky="w", pady=0)
            widget.grid(row=i % per, column=col + 1, sticky="w", padx=(4, 12), pady=0)
        frm_av = ttk.Frame(frm_opt, style="Panel.TFrame")
        frm_av.grid(row=per, column=0, columnspan=4, sticky="we", pady=2)
        ttk.Label(frm_av, text="Avatar").pack(side="left")
        ttk.Entry(frm_av, textvariable=self.var_avatar, width=18).pack(side="left", padx=4)
        ttk.Button(frm_av, text="...", width=3, command=self.pick_avatar).pack(side="left")
        self.var_emoji_av = tk.StringVar(value="")
        self.cb_emoji_av = ttk.Combobox(frm_av, textvariable=self.var_emoji_av,
                                        values=("",) + tuple(self.emoji_avatares),
                                        state="readonly", width=10)
        self.cb_emoji_av.pack(side="left", padx=(4, 0))
        self.cb_emoji_av.bind("<<ComboboxSelected>>", self.pick_emoji_avatar)
        ttk.Checkbutton(frm_opt, text="Split topo/baixo", variable=self.var_split).grid(
            row=per + 1, column=0, columnspan=2, sticky="w", pady=1)
        ttk.Checkbutton(frm_opt, text="Cartas (3 tiras + flip)", variable=self.var_cards).grid(
            row=per + 1, column=2, columnspan=2, sticky="w", pady=1)

        frm_yt = ttk.LabelFrame(mid, text="4) YouTube (link)", padding=6)
        frm_yt.pack(side="left", anchor="n", padx=(6, 0))
        self.var_link = tk.StringVar(value="")
        ttk.Entry(frm_yt, textvariable=self.var_link, width=38, style="Tall.TEntry").pack(anchor="w")
        ttk.Label(frm_yt, text="Cookies .txt (opcional, p/ 'not a bot')").pack(anchor="w", pady=(6, 0))
        row_c = ttk.Frame(frm_yt, style="Panel.TFrame")
        row_c.pack(fill="x")
        self.var_cookies = tk.StringVar(value="")
        try:
            from .ytmeta import _yt_config
            self.var_cookies.set(_yt_config().get("cookies_file", ""))
        except Exception:
            pass
        ttk.Entry(row_c, textvariable=self.var_cookies, width=30).pack(side="left")
        ttk.Button(row_c, text="...", width=3, command=self.pick_cookies).pack(side="left", padx=(4, 0))
        ttk.Button(frm_yt, text="Como resolver 'not a bot'", command=self.cookies_help).pack(
            fill="x", pady=(2, 6))
        ttk.Button(frm_yt, text="Baixar letra + trechos (arquivo selecionado)",
                   command=self.on_lyrics).pack(fill="x", pady=(6, 2))
        ttk.Button(frm_yt, text="Baixar clipe (Inicio/Fim acima)",
                   command=self.on_clip).pack(fill="x", pady=2)
        ttk.Button(frm_yt, text="Baixar video inteiro",
                   command=lambda: self.on_clip(full=True)).pack(fill="x", pady=2)

        self.btn_gen = ttk.Button(top, text="GERAR VIDEO", style="Accent.TButton",
                                  command=self.on_generate)
        self.btn_gen.pack(fill="x", pady=(10, 6))
        self.log = tk.Text(top, height=8, state="disabled", bg=FIELD, fg=FG, insertbackground=FG,
                           selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                           highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                           font=("Consolas", 9), padx=6, pady=4)
        self.log.pack(fill="both", expand=True)
        self.after(100, self.drain)
        self.after(30000, self._ws_tick)

    def _ws_tick(self):
        try:
            self.workspace.talvez_backup(intervalo=60)
        except Exception:
            pass
        self.after(30000, self._ws_tick)

    def _on_close(self):
        try:
            if self.workspace.sincronizar() or self.workspace.dirty:
                self.workspace.backup("saida")
        except Exception:
            pass
        self.destroy()

    def refresh_roteiros(self):
        painel = getattr(self, "roteiros_panel", None)
        if painel is not None:
            try:
                painel.reload()
            except Exception:
                pass

    def select_tab(self, key):
        frm = self.tab_frames.get(key)
        if frm is not None:
            self.nb.select(frm)
            self._on_tab()

    def _on_tab(self, _e=None):
        try:
            frm = self.nametowidget(self.nb.select())
        except Exception:
            return
        key = next((k for k, v in self.tab_frames.items() if v is frm), None)
        if not key:
            return
        if self._tabs_built.get(key):
            if key == "roteiros" and getattr(self, "roteiros_panel", None) is not None:
                try:
                    self.roteiros_panel.reload()
                except Exception:
                    pass
            elif key == "renders" and getattr(self, "renders_panel", None) is not None:
                try:
                    self.renders_panel.reload()
                except Exception:
                    pass
            return
        self._tabs_built[key] = True
        if key == "ia":
            self.ai_panel = AIPanel(frm, app=self)
            self.ai_panel.pack(fill="both", expand=True)
        elif key == "roteiros":
            self.roteiros_panel = RoteirosPanel(frm, on_generate=self._gerar_roteiro_manual)
            self.roteiros_panel.pack(fill="both", expand=True)
        elif key == "renders":
            self.renders_panel = RenderizacoesPanel(frm)
            self.renders_panel.pack(fill="both", expand=True)
        elif key == "sobre":
            self.sobre_panel = AboutPanel(frm)
            self.sobre_panel.pack(fill="both", expand=True)

    def change_theme(self, _e=None):
        novo = self.var_tema.get()
        if novo == self.tema_atual:
            return
        old = THEMES.get(self.tema_atual, THEMES["neon"])
        newp = set_palette(novo)
        mapping = {old[k].lower(): newp[k] for k in old if k in newp}
        _recolor_tree(self, mapping)
        apply_theme(self, novo)
        self.configure(bg=BG)
        self.tema_atual = novo
        save_theme(novo)

    def open_contextos(self):
        dlg = ContextosDialog(self)
        self.wait_window(dlg)

    def open_trechos(self):
        w = getattr(self, "_trechos_win", None)
        if w is not None and w.winfo_exists():
            w.lift()
            return
        self._trechos_win = TrechosWindow(self)

    def open_videobook(self):
        w = getattr(self, "_mbook_win", None)
        if w is not None and w.winfo_exists():
            w.lift()
            return
        self._mbook_win = VideobookDialog(self)

    def _gerar_roteiro_manual(self, plan):
        self.select_tab("studio")
        self.run_bg(lambda: print("mix gerado ->", render_plan(plan)))

    def refresh_dir_label(self):
        self.dir_var.set(f"Pasta de trabalho: {os.getcwd()}")

    def change_workdir(self, target=None):
        if target is None:
            target = filedialog.askdirectory(initialdir=os.getcwd(), title="Diretorio de trabalho")
            if not target:
                return
        try:
            wd = self.paths.set_workdir(target)
        except Exception as e:
            messagebox.showerror("ShortsEdit", f"Nao consegui usar a pasta:\n{e}")
            return
        self.workdir = wd
        self.emoji_avatares = ensure_emoji_avatars()
        self.workspace = type(self.workspace)(".")
        self.workspace.carregar()
        if getattr(self, "ai_panel", None) is not None:
            try:
                self.ai_panel._hist = carregar_chat_hist()
                self.ai_panel._hist_idx = -1
            except Exception:
                pass
        self.cb_emoji_av.configure(values=("",) + tuple(self.emoji_avatares))
        self.refresh_dir_label()
        self.refresh_files()

    def use_default_workdir(self):
        default = self.paths.default_workdir()
        if messagebox.askyesno("ShortsEdit", f"Usar (e criar se nao existir) a pasta padrao?\n{default}"):
            self.change_workdir(default)

    def open_dir(self, sub=None):
        target = os.path.join(os.getcwd(), sub) if sub else os.getcwd()
        if sub:
            os.makedirs(target, exist_ok=True)
        try:
            self.paths.open_path(target)
        except Exception as e:
            messagebox.showerror("ShortsEdit", f"Nao consegui abrir {target}:\n{e}")

    def open_settings(self):
        if getattr(self, "_cfg_win", None) is not None and self._cfg_win.winfo_exists():
            self._cfg_win.lift()
            return
        self._cfg_win = SettingsDialog(self)

    def pick_avatar(self):
        self.emoji_avatares = ensure_emoji_avatars()
        p = filedialog.askopenfilename(
            initialdir=EMOJI_AVATAR_DIR if os.path.isdir(EMOJI_AVATAR_DIR) else os.getcwd(),
            filetypes=[("Imagem", "*.png *.jpg *.jpeg *.webp"), ("Todos", "*.*")])
        if p:
            self.var_avatar.set(p)

    def pick_emoji_avatar(self, event=None):
        nome = self.var_emoji_av.get()
        if nome in self.emoji_avatares:
            self.var_avatar.set(self.emoji_avatares[nome])

    def refresh_files(self):
        self.files_lb.delete(0, "end")
        self.entry_paths = []
        for path, label in collect_videos():
            self.entry_paths.append(path)
            self.files_lb.insert("end", label)
        try:
            self.workspace.sincronizar()
        except Exception:
            pass

    def selected(self):
        return [self.entry_paths[i] for i in self.files_lb.curselection()]

    def editar_tags(self):
        sel = self.selected()
        if not sel:
            messagebox.showinfo("ShortsEdit", "Selecione um video na lista.")
            return
        from tkinter import simpledialog
        from . import tags as tagsmod
        dados = tagsmod.carregar()
        for path in sel:
            nome = os.path.basename(path)
            if is_trecho_mp4(path):
                nome = f"{os.path.basename(os.path.dirname(path))}/{nome}"
            atual = tagsmod.tags_para(path, dados)
            novo = simpledialog.askstring(
                "Tags de ambientacao",
                f"Hashtags para {nome} (ex.: #abertura #comedia #acao #romantico):",
                initialvalue=" ".join(atual), parent=self)
            if novo is None:
                continue
            lista = tagsmod.normalizar_tags(novo.replace(",", " ").split())
            if lista:
                dados[nome] = lista
            else:
                dados.pop(nome, None)
        tagsmod.salvar(dados)
        self.log_line("tags salvas em meta/tags.json")

    def log_line(self, s):
        self.q.put(s)

    def drain(self):
        try:
            while True:
                s = self.q.get_nowait()
                if s is None:
                    self._done = True
                    continue
                self.log.configure(state="normal")
                self.log.insert("end", s + "\n")
                self.log.see("end")
                self.log.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self.drain)

    def run_bg(self, fn):
        if self.busy:
            messagebox.showinfo("ShortsEdit", "Aguarde a tarefa atual terminar.")
            return
        self.busy = True
        self._done = False
        self.btn_gen.configure(state="disabled")

        def work():
            put = self.log_line

            class _Writer(io.TextIOBase):
                def __init__(self):
                    self.buf = ""

                def write(self, s):
                    self.buf += str(s)
                    while "\n" in self.buf:
                        line, self.buf = self.buf.split("\n", 1)
                        if line.strip():
                            put(line)
                    return len(s)

                def flush(self):
                    if self.buf.strip():
                        put(self.buf.strip())
                        self.buf = ""

            w = _Writer()
            try:
                with contextlib.redirect_stdout(w):
                    fn()
            except Exception as e:
                self.log_line("ERRO: " + re.sub(r"\x1b\[[0-9;]*m", "", str(e)))
            finally:
                w.flush()
                self.q.put(None)

        threading.Thread(target=work, daemon=True).start()
        self.after(150, self._wait_done)

    def _wait_done(self):
        if not self.busy:
            return
        if self._done:
            self._done = False
            self.busy = False
            self.btn_gen.configure(state="normal")
            self.refresh_files()
            return
        self.after(150, self._wait_done)

    def on_criar_trecho(self):
        if self.busy:
            return
        files = self.selected()
        if not files:
            messagebox.showwarning("ShortsEdit", "Selecione o arquivo de video primeiro.")
            return
        trechos = trechos_for(files)
        if not trechos:
            from .ytclip import parse_time
            raw_fim = str(self.var_end.get()).strip()
            cap_cap = parse_time(raw_fim) if raw_fim else 10.0
            if cap_cap is None or cap_cap < 0:
                cap_cap = 10.0
            for f in files:
                if not is_trecho_mp4(f) and capitulos_do_video(f):
                    folder, n = make_trechos_capitulos(f, duracao_max=cap_cap)
                    lim = f"de ate {cap_cap:g}s" if cap_cap > 0 else "inteiros"
                    self.log_line(f"sem letra: {n} trecho(s) {lim} por capitulos -> {folder}")
            trechos = trechos_for(files)
        if not trechos:
            messagebox.showinfo("ShortsEdit",
                                "Nenhum trecho para este arquivo.\n"
                                "Use 'Trechos (lote)...' (tempo, cenas ou capitulos) "
                                "ou baixe a letra primeiro.")
            return
        dlg = tk.Toplevel(self)
        dlg.title("Criar trecho (mp4)")
        dlg.configure(bg=BG)
        dlg.transient(self)
        ttk.Label(dlg, text="Selecione um ou mais trechos (Ctrl/Shift):",
                  style="Sub.TLabel").pack(anchor="w", padx=8, pady=(8, 4))
        lb = tk.Listbox(dlg, selectmode="extended", width=90, height=18, bg=FIELD, fg=FG,
                        selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                        highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                        font=("Segoe UI", 10))
        sb = ttk.Scrollbar(dlg, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        for t in trechos:
            lb.insert("end", f"{t['start']:.0f}-{t['end']:.0f}s | {t['text'][:60]}")
        bar = ttk.Frame(dlg, style="Panel.TFrame")
        chosen = []

        join_flag = [True]

        def confirm(join):
            chosen.extend(trechos[i] for i in lb.curselection())
            join_flag[0] = join
            dlg.destroy()

        bar.pack(side="bottom", fill="x", padx=8, pady=(0, 8))
        ttk.Button(bar, text="Unir selecionados (1 mp4)", style="Accent.TButton",
                   command=lambda: confirm(True)).pack(side="left")
        ttk.Button(bar, text="Separados (1 por trecho)",
                   command=lambda: confirm(False)).pack(side="left", padx=6)
        ttk.Button(bar, text="Cancelar", command=dlg.destroy).pack(side="left")
        sb.pack(side="right", fill="y", padx=(0, 8), pady=(0, 8))
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(0, 8))
        dlg.grab_set()
        self.wait_window(dlg)
        if chosen:
            self.run_bg(lambda: self.do_trechos_worker(chosen, join_flag[0]))

    def do_trechos_worker(self, chosen, join=True):
        if join and len(chosen) > 1:
            render_trecho_mp4(chosen)
        else:
            for t in chosen:
                render_trecho_mp4([t])

    def ask_time(self, var, default):
        from .ytclip import parse_time
        raw = var.get().strip() or default
        t = parse_time(raw)
        if t is None or t < 0:
            raise ValueError(f"tempo invalido: {raw}")
        return t

    def on_generate(self):
        files = self.selected()
        if not files:
            messagebox.showwarning("ShortsEdit", "Selecione ao menos um arquivo.")
            return
        data = {
            "mode": self.var_mode.get(), "start": self.var_start.get(), "end": self.var_end.get(),
            "fade": self.var_fade.get(), "speed": self.var_speed.get(), "split": self.var_split.get(),
            "cards": self.var_cards.get(),
            "color": self.var_color.get(), "zoom": self.var_zoom.get(), "frame": self.var_frame.get(),
            "style": self.var_style.get(), "font": self.var_font.get(),
            "text_color": self.var_text_color.get(), "texture": self.var_texture.get(),
            "pos": self.var_pos.get(), "orient": self.var_orient.get(),
            "anim": self.var_anim.get(), "audio": self.var_audio.get(),
            "cycle": self.var_cycle.get(), "text": self.var_text.get(),
            "thumb": self.var_thumb.get(), "avatar": self.var_avatar.get(),
            "watermark": (str(self.var_watermark.get()).strip()
                          if self.var_watermark_on.get() else ""),
        }
        self.run_bg(lambda: self.do_generate(files, data))

    def pick_cookies(self):
        p = filedialog.askopenfilename(filetypes=[("Cookies Netscape", "*.txt"), ("Todos", "*.*")])
        if p:
            self.var_cookies.set(p)

    def cookies_help(self):
        messagebox.showinfo(
            "Cookies do YouTube",
            "Se o download falhar com 'Sign in to confirm you're not a bot':\n\n"
            "1) No navegador logado no YouTube, instale a extensao 'Get cookies.txt LOCALLY'.\n"
            "2) Exporte as cookies do site youtube.com para um arquivo .txt.\n"
            "3) Selecione o arquivo aqui em 'Cookies .txt' (fica salvo em yt_config.json).\n"
            "4) Tente baixar de novo.\n\n"
            "Alternativa: feche o Chrome/Edge e deixe o campo vazio para o yt-dlp tentar ler "
            "as cookies do navegador automaticamente (pode falhar se o navegador usar "
            "criptografia nova).")

    def _save_cookies_cfg(self):
        p = self.var_cookies.get().strip()
        if p:
            from .ytmeta import save_yt_config
            save_yt_config(cookies_file=p)

    def on_clip(self, full=False):
        url = self.var_link.get().strip()
        if not url:
            messagebox.showwarning("ShortsEdit", "Informe o link do YouTube.")
            return
        self._save_cookies_cfg()
        s, e = self.var_start.get(), self.var_end.get()
        self.run_bg(lambda: self.do_clip(url, s, e, full))

    def on_lyrics(self):
        files = self.selected()
        if not files:
            messagebox.showwarning("ShortsEdit", "Selecione o arquivo de video primeiro.")
            return
        url = self.var_link.get().strip()
        if not url:
            from . import links
            info = links.obter(files[0])
            if info and info.get("url"):
                url = info["url"]
                self.var_link.set(url)
                self.log_line(f"link salvo em meta/links.json: {url} ({info.get('title', '')})")
            else:
                messagebox.showwarning("ShortsEdit", "Informe o link do YouTube.")
                return
        self._save_cookies_cfg()
        from .ytclip import parse_time
        raw_fim = str(self.var_end.get()).strip()
        cap_cap = parse_time(raw_fim) if raw_fim else 10.0
        if cap_cap is None or cap_cap < 0:
            cap_cap = 10.0
        self.run_bg(lambda: self.do_lyrics(files[0], url, duracao_capitulos=cap_cap))

    def do_generate(self, files, data):
        from .ytclip import parse_time

        def tval(raw, default):
            raw = str(raw).strip() or default
            t = parse_time(raw)
            if t is None or t < 0:
                raise ValueError(f"tempo invalido: {raw}")
            return t

        clips = []
        for p in files:
            dur = probe_duration(p)
            start = tval(data["start"], "0")
            end = min(tval(data["end"], f"{min(10.0, dur):.1f}"), dur)
            if end <= start:
                raise ValueError(f"fim precisa ser maior que o inicio ({os.path.basename(p)})")
            clips.append((p, start, end - start))
        fade = float(data["fade"] or 0.5)
        has_trecho = any(is_trecho_mp4(p) for p in files)
        if data["mode"] == "aleatorio":
            if not os.path.exists(AVATAR):
                os.makedirs(os.path.dirname(AVATAR), exist_ok=True)
                make_placeholder_avatar(AVATAR)
            recs = []
            while len(recs) < 2:
                r = random_recipe(available_thumbs(files))
                if has_trecho:
                    r["text"] = None
                    r["split"] = False
                if r not in recs:
                    recs.append(r)
            dur_sum = sum(c[2] for c in clips)
            recipes = []
            for i, r in enumerate(recs, 1):
                r["fade"] = fade
                if i == 2 and len(clips) >= 2 and dur_sum > 30:
                    r["cycle"] = random_effect_cycle()
                recipes.append((r, f"_v{i}"))
        else:
            raw_speed = str(data["speed"]).strip().lower()
            if raw_speed in ("sem", "sem slow", "no", "none", ""):
                speed = 1.0
            else:
                speed = float(raw_speed)
            if not 0.5 <= speed <= 2.0:
                raise ValueError("slow deve estar entre 0.5 e 2.0 (ou 'sem')")
            cyc = data["cycle"]
            rec = dict(
                speed=speed,
                split=False if has_trecho else bool(data["split"]),
                cards=bool(data.get("cards")),
                color=None if data["color"] == "nenhum" else data["color"],
                zoom=None if data["zoom"] == "nenhum" else data["zoom"],
                frame=None if data["frame"] == "nenhuma" else data["frame"],
                text_style=data["style"],
                text_font=data["font"],
                text_color=data["text_color"],
                texture=None if data["texture"] == "nenhuma" else data["texture"],
                text_pos=data["pos"],
                text_orient=data["orient"],
                text_anim=data["anim"],
                audio_style=None if data["audio"] == "original" else data["audio"],
                text=str(data["text"]).strip() or None,
                thumb=None if data["thumb"] == "nenhuma" else data["thumb"],
                avatar=str(data["avatar"]).strip() or None,
                watermark=str(data.get("watermark") or "").strip() or None,
                fade=fade,
                cycle=random_effect_cycle() if cyc != "nao" else None,
                cycle_every=float(cyc) if cyc != "nao" else 15.0,
            )
            resolver_texto_efeito(rec, contexto_dos_arquivos(files), tem_letra=has_trecho)
            recipes = [(rec, "")]
        from .naming import proximo_nome
        titulos = []
        for p in files:
            t = video_title(p) or os.path.splitext(os.path.basename(p))[0]
            if t and t not in titulos:
                titulos.append(t)
        base_nome = titulos[0] if len(clips) == 1 else "Mix " + " + ".join(titulos[:2])
        for rec, suffix in recipes:
            out = proximo_nome("OUT", base_nome + suffix, OUT, ".mp4", raiz="out")
            self.log_line(f"gerando {out} ...")
            render_clips(clips, out, **rec)
            self.log_line(f"pronto: {out}")

    def do_clip(self, url, start_raw, end_raw, full=False):
        from .ytclip import download_clip, parse_time
        from .ytmeta import fetch as yt_fetch, save_record
        rec = yt_fetch(url)
        save_record(rec)
        self.log_line(f"{rec.get('title')} ({rec.get('duration_s')}s)")
        dur = float(rec.get("duration_s") or 0)
        if full:
            start, end = 0.0, dur
        else:
            raw = str(start_raw).strip() or "0"
            start = parse_time(raw)
            if start is None or start < 0:
                raise ValueError(f"tempo invalido: {raw}")
            raw = str(end_raw).strip() or f"{min(10.0, dur):.1f}"
            end = parse_time(raw)
            if end is None:
                raise ValueError(f"tempo invalido: {raw}")
            end = min(end, dur)
            if end <= start:
                raise ValueError("fim precisa ser maior que o inicio")
        out = download_clip(url, start, end, rec, full=full or (start <= 0 and end >= dur - 0.5))
        self.log_line(f"baixado: {out} ({probe_duration(out):.1f}s)")

    def do_lyrics(self, src, url, duracao_capitulos=10.0):
        from . import lyrics as lyr
        from .ytmeta import fetch as yt_fetch, save_record
        rec = yt_fetch(url)
        titulo_link = rec.get("title") or ""
        bate, motivo = lyr.conferir_titulo(src, titulo_link, rec.get("id") or lyr.youtube_id(url))
        if bate is False:
            raise ValueError(f"link nao parece ser deste video: {motivo}. "
                             "Confira se selecionou o arquivo certo ou use o link do video.")
        if bate is None:
            self.log_line(f"aviso: {motivo}; seguindo com a letra de '{titulo_link}'")
        from . import links
        links.registrar_rec(rec, arquivo=src)
        save_record(rec, arquivo_video=src)
        dur = probe_duration(src)

        def capitulos_fallback():
            if not capitulos_do_video(src):
                return False
            folder, n = make_trechos_capitulos(src, duracao_max=duracao_capitulos)
            lim = (f"de ate {float(duracao_capitulos):g}s"
                   if duracao_capitulos and float(duracao_capitulos) > 0 else "inteiros")
            self.log_line(f"sem letra unica; usando capitulos da descricao: "
                          f"{n} trecho(s) {lim} -> {folder}")
            return True

        res = lyr.find_and_save(f"{titulo_link} {rec.get('channel') or ''}".strip(), duration=dur)
        if not res:
            if capitulos_fallback():
                return
            raise ValueError("letra nao encontrada")
        rotulo_letra = f"{res['record'].get('artistName') or ''} - {res['record'].get('trackName') or ''}".strip(" -")
        if lyr.titulos_batem(titulo_link, rotulo_letra) is False:
            if capitulos_fallback():
                return
            raise ValueError(f"a letra encontrada ('{rotulo_letra}') nao bate com o titulo do link "
                             f"('{titulo_link}')")
        self.log_line(f"letra: {rotulo_letra}")
        if not res["lrc"]:
            if capitulos_fallback():
                return
            raise ValueError("sem letra sincronizada para gerar trechos")
        ttl = video_title(src)
        folder_name = safe_name(ttl.split(" - ", 1)[-1])[:50].strip() if ttl else None
        folder, n = make_trechos(src, res["lrc"], offset=0.0, folder_name=folder_name)
        srt = lyr.write_srt(src, res["lrc"], offset=0.0)
        self.log_line(f"{n} trecho(s) -> {folder}; legenda: {srt}")


API_LINKS = [
    ("OpenAI", "https://platform.openai.com/api-keys"),
    ("DeepSeek", "https://platform.deepseek.com/api_keys"),
    ("Gemini", "https://aistudio.google.com/app/apikey"),
    ("OpenRouter", "https://openrouter.ai/keys"),
    ("Groq", "https://console.groq.com/keys"),
    ("Mistral", "https://console.mistral.ai/api-keys"),
    ("Ollama (local)", "https://ollama.com"),
    ("llama.cpp", "https://github.com/ggml-org/llama.cpp"),
]


class SettingsDialog(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Configuracoes da IA")
        self.geometry("800x470")
        self.minsize(740, 440)
        self.configure(bg=BG)
        try:
            self.transient(master.winfo_toplevel())
        except Exception:
            pass
        self.app = master
        from . import ai
        self.ai = ai
        cfg = ai.load_config()
        self.providers = {name: {k: str(p.get(k, "")) for k in ("base_url", "model", "api_key")}
                          for name, p in (cfg.get("providers") or {}).items()}
        self.var_active = tk.StringVar(value=cfg.get("mode", "local"))
        self.vars = {k: tk.StringVar() for k in ("base_url", "model", "api_key")}
        self.status = tk.StringVar(value="")
        self.current = None

        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Configuracoes da IA", style="Header.TLabel",
                  font=("Segoe UI", 15, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        ttk.Label(body, text="Provedores conectados (varios ao mesmo tempo)").grid(row=1, column=0, sticky="w")
        left = ttk.Frame(body, style="Panel.TFrame")
        left.grid(row=2, column=0, rowspan=8, sticky="nsw", padx=(0, 10))
        pb = ttk.Frame(left, style="Panel.TFrame")
        pb.pack(side="top", fill="x", pady=(0, 4))
        ttk.Button(pb, text="+", width=3, command=self.add_provider).pack(side="left")
        ttk.Button(pb, text="-", width=3, command=self.rm_provider).pack(side="left", padx=4)
        ttk.Label(pb, text="provedor", style="Sub.TLabel").pack(side="left", padx=(4, 0))
        self.lb = tk.Listbox(left, height=8, width=16, exportselection=False, bg=FIELD, fg=FG,
                             selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                             highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                             font=("Segoe UI", 10))
        self.lb.pack(side="top", fill="both", expand=True)
        self.lb.bind("<<ListboxSelect>>", self.on_select)

        ttk.Label(body, text="Provedor ativo").grid(row=2, column=1, sticky="w", pady=2)
        self.cb_active = ttk.Combobox(body, textvariable=self.var_active, state="readonly", width=20)
        self.cb_active.grid(row=2, column=2, sticky="w", padx=4)
        self.cb_active.bind("<<ComboboxSelected>>", lambda e: self.select_by_name(self.var_active.get()))
        row = 3
        for k, label in (("base_url", "URL base"),
                         ("model", "Modelo (auto = detectar)"),
                         ("api_key", "API key/token")):
            ttk.Label(body, text=label).grid(row=row, column=1, sticky="w", pady=2)
            ttk.Entry(body, textvariable=self.vars[k], width=54,
                      show="*" if k == "api_key" else "").grid(row=row, column=2, sticky="w", padx=4)
            row += 1
        frm_links = ttk.LabelFrame(body, text="Links para obter chave / console (clique para abrir)",
                                   padding=6)
        frm_links.grid(row=row, column=1, columnspan=2, sticky="we", pady=(6, 2))
        for i, (nome, url) in enumerate(API_LINKS):
            lbl = tk.Label(frm_links, text=nome, bg=PANEL, fg=ACCENT2, cursor="hand2",
                           font=("Segoe UI", 9, "underline"))
            lbl.grid(row=i // 4, column=i % 4, sticky="w", padx=(0, 12), pady=1)
            lbl.bind("<Button-1>", lambda _e, u=url: webbrowser.open(u))
        row += 1
        b2 = ttk.Frame(body, style="Panel.TFrame")
        b2.grid(row=row, column=2, sticky="w", pady=2)
        ttk.Button(b2, text="Testar", command=self.test_provider).pack(side="left")
        ttk.Button(b2, text="Detectar modelo", command=self.detect).pack(side="left", padx=6)
        row += 1
        ttk.Label(body, textvariable=self.status, style="Sub.TLabel").grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(10, 6))
        row += 1
        bar = ttk.Frame(body, style="Panel.TFrame")
        bar.grid(row=row, column=0, columnspan=3, sticky="we")
        ttk.Button(bar, text="Salvar", style="Accent.TButton", command=self.save).pack(side="left")
        ttk.Button(bar, text="Cancelar", command=self.destroy).pack(side="left", padx=6)
        self.refresh_list(cfg.get("mode", "local"))
        self.grab_set()

    def refresh_list(self, select=None):
        names = list(self.providers)
        self.lb.delete(0, "end")
        for n in names:
            self.lb.insert("end", n)
        self.cb_active.configure(values=names)
        if names:
            self.select_by_name(select if select in self.providers else names[0])

    def stash(self):
        if self.current and self.current in self.providers:
            for k, var in self.vars.items():
                self.providers[self.current][k] = var.get().strip()

    def select_by_name(self, name):
        if name not in self.providers:
            return
        self.stash()
        self.current = name
        idx = list(self.providers).index(name)
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(idx)
        self.lb.see(idx)
        for k, var in self.vars.items():
            valor = self.providers[name].get(k, "")
            if k == "model" and not str(valor).strip():
                valor = "auto"
            var.set(valor)
        if self.var_active.get() not in self.providers:
            self.var_active.set(name)

    def on_select(self, _e):
        sel = self.lb.curselection()
        if sel:
            name = self.lb.get(sel[0])
            if name != self.current:
                self.select_by_name(name)

    def add_provider(self):
        from tkinter import simpledialog
        name = simpledialog.askstring("Novo provedor", "Nome (ex.: groq, openrouter, mistral):", parent=self)
        if not name:
            return
        name = name.strip().lower().replace(" ", "-")
        if not name:
            return
        if name in self.providers:
            self.status.set("esse provedor ja existe")
            return
        self.stash()
        self.providers[name] = {"base_url": "https://", "model": "", "api_key": ""}
        self.var_active.set(name)
        self.refresh_list(name)
        self.status.set(f"provedor '{name}' adicionado: preencha URL/modelo/token e salve")

    def rm_provider(self):
        name = self.current
        if not name:
            return
        if len(self.providers) <= 1:
            self.status.set("precisa de pelo menos um provedor")
            return
        del self.providers[name]
        self.current = None
        if self.var_active.get() == name:
            self.var_active.set(next(iter(self.providers)))
        self.refresh_list(self.var_active.get())
        self.status.set(f"provedor '{name}' removido (salve para confirmar)")

    def _current(self):
        self.stash()
        return self.providers.get(self.current, {})

    def detect(self):
        p = self._current()
        base = p.get("base_url", "")
        if not base:
            self.status.set("preencha a URL base")
            return
        try:
            models = self.ai.list_models(base, api_key=p.get("api_key"))
        except Exception as e:
            msg = str(e)
            if "403" in msg or "404" in msg:
                msg += " - confira a URL base (OpenRouter: https://openrouter.ai/api/v1)"
            self.status.set(f"erro: {msg}")
            return
        if not models:
            self.status.set("servidor respondeu, mas sem modelos listados")
            return
        escolhido = self.ai.escolher_modelo_auto(models) or models[0]
        self.vars["model"].set(escolhido)
        p["model"] = escolhido
        self.status.set(f"{len(models)} modelo(s) encontrado(s); usando: {escolhido}")

    def test_provider(self):
        p = self._current()
        try:
            models = self.ai.list_models(p.get("base_url", ""), api_key=p.get("api_key"))
        except Exception as e:
            msg = str(e)
            if "403" in msg or "404" in msg:
                msg += " - confira a URL base (OpenRouter: https://openrouter.ai/api/v1)"
            self.status.set(f"erro: {msg}")
            return
        self.status.set(f"ok: servidor respondeu com {len(models)} modelo(s)")

    def save(self):
        self.stash()
        active = self.var_active.get()
        if active not in self.providers:
            self.status.set("escolha um provedor ativo valido")
            return
        p = self.providers[active]
        if not p.get("base_url"):
            self.status.set("provedor ativo precisa de URL base")
            return
        if not str(p.get("model") or "").strip():
            p["model"] = "auto"
        if active != "local" and not p.get("api_key"):
            self.status.set(f"provedor ativo '{active}' precisa de API key/token")
            return
        cfg = {"mode": active, "providers": self.providers}
        with open(self.ai.CONFIG_PATH, "w", encoding="utf-8") as fp:
            json.dump(cfg, fp, ensure_ascii=False, indent=2)
        self.status.set(f"salvo em {self.ai.CONFIG_PATH} (ativo: {active})")
        painel = getattr(self.app, "ai_panel", None)
        if painel is not None and painel.winfo_exists():
            painel.reload()


class RoteirosPanel(ttk.Frame):
    """Historico de roteiros gerados pela IA, para gerar manualmente depois."""

    def __init__(self, master, on_generate=None):
        super().__init__(master)
        self.on_generate = on_generate
        self.itens = []

        hdr = ttk.Frame(self, padding=10)
        hdr.pack(fill="x")
        ttk.Label(hdr, text="Historico de roteiros", style="Header.TLabel",
                  font=("Segoe UI", 15, "bold")).pack(side="left")
        ttk.Button(hdr, text="Abrir pasta", command=self.abrir_pasta).pack(side="right")
        ttk.Button(hdr, text="Atualizar", command=self.reload).pack(side="right", padx=(0, 6))

        lista_frame = ttk.Frame(self, padding=(10, 0))
        lista_frame.pack(fill="both", expand=True)
        self.lista = tk.Listbox(lista_frame, bg=FIELD, fg=FG, selectbackground=SEL,
                                selectforeground=FG, highlightthickness=1, highlightbackground=BORDER,
                                highlightcolor=ACCENT2, relief="flat", font=("Segoe UI", 10))
        scroll = ttk.Scrollbar(lista_frame, orient="vertical", command=self.lista.yview)
        self.lista.configure(yscrollcommand=scroll.set)
        self.lista.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.lista.bind("<<ListboxSelect>>", self.on_select)

        self.preview = tk.Text(self, height=11, state="disabled", wrap="word", bg=FIELD, fg=FG,
                               selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                               highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                               font=("Consolas", 9), padx=8, pady=6)
        self.preview.pack(fill="x", padx=10, pady=6)

        bar = ttk.Frame(self, padding=10)
        bar.pack(fill="x")
        ttk.Button(bar, text="Gerar mix selecionado", style="Accent.TButton",
                   command=self.gerar).pack(side="left")
        ttk.Button(bar, text="Editar selecionado", command=self.editar).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Excluir selecionado", command=self.excluir).pack(side="left", padx=(6, 0))

        self.status_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.status_var, style="Sub.TLabel").pack(anchor="w", padx=12, pady=(0, 8))
        self.reload()

    def reload(self, select=None):
        self.itens = roteiros.listar()
        self.lista.delete(0, "end")
        for r in self.itens:
            amb = " ".join(r["ambientacao"])
            resumo = "texto .md" if r.get("tipo") == "md" else f"{r['n_clipes']} clipe(s)"
            self.lista.insert("end", f"{r['criado_em']} | {r['titulo'][:34]} | {resumo}"
                                     + (f" | {amb}" if amb else ""))
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.configure(state="disabled")
        if self.itens:
            self.status_var.set(f"{len(self.itens)} roteiro(s) em {roteiros.DIR}")
        else:
            self.status_var.set("Nenhum roteiro salvo ainda. Peca um mix ao assistente IA.")
        if select is not None and 0 <= select < len(self.itens):
            self.lista.selection_set(select)
            self.mostrar(select)

    def selecionado(self):
        sel = self.lista.curselection()
        return sel[0] if sel else None

    def on_select(self, _e=None):
        i = self.selecionado()
        if i is not None:
            self.mostrar(i)

    def mostrar(self, i):
        from .ai import describe_plan
        r = self.itens[i]
        try:
            if r.get("tipo") == "md":
                with open(r["path"], encoding="utf-8") as fp:
                    texto = fp.read()
            else:
                plan = roteiros.carregar(r["path"])
                texto = describe_plan(plan)
        except Exception as e:
            texto = f"erro ao ler roteiro: {e}"
        cabecalho = f"Arquivo: {r['path']}\nCriado em: {r['criado_em']}\n"
        if r["pedido"]:
            cabecalho += f"Pedido: {r['pedido']}\n"
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("end", cabecalho + "\n" + texto)
        self.preview.configure(state="disabled")

    def gerar(self):
        i = self.selecionado()
        if i is None:
            self.status_var.set("Selecione um roteiro na lista.")
            return
        if not self.on_generate:
            self.status_var.set("Geracao manual indisponivel nesta janela.")
            return
        r = self.itens[i]
        if r.get("tipo") == "md":
            messagebox.showinfo("ShortsEdit", "Roteiro textual (.md): use como guia para criar/baixar "
                                              "trechos e ambientes; ele nao gera mix direto.")
            return
        try:
            plan = roteiros.carregar(r["path"])
        except Exception as e:
            messagebox.showerror("ShortsEdit", f"Nao consegui ler o roteiro:\n{e}")
            return
        conflitos = plan.get("conflitos") or []
        if conflitos:
            resp = messagebox.askyesnocancel(
                "ShortsEdit",
                f"CONFLITO GRAVE de ambientacao no roteiro '{r['titulo']}':\n- "
                + "\n- ".join(conflitos)
                + "\n\nSim = gerar mesmo assim\nNao = editar este roteiro\n"
                  "Cancelar = voltar (pode excluir)")
            if resp is None:
                return
            if resp is False:
                self.editar()
                return
        elif not messagebox.askyesno("ShortsEdit", f"Gerar o mix '{r['titulo']}' agora?"):
            return
        self.status_var.set("Gerando mix...")
        self.on_generate(plan)

    def editar(self):
        i = self.selecionado()
        if i is None:
            self.status_var.set("Selecione um roteiro na lista.")
            return
        r = self.itens[i]
        is_md = r.get("tipo") == "md"
        try:
            if is_md:
                with open(r["path"], encoding="utf-8") as fp:
                    inicial = fp.read()
            else:
                plan = roteiros.carregar(r["path"])
                inicial = json.dumps(plan, ensure_ascii=False, indent=2)
        except Exception as e:
            messagebox.showerror("ShortsEdit", f"Nao consegui ler o roteiro:\n{e}")
            return
        dlg = tk.Toplevel(self)
        dlg.title(f"Editar roteiro - {r['titulo']}")
        dlg.geometry("640x560")
        dlg.configure(bg=BG)
        dlg.transient(self.winfo_toplevel())
        txt = tk.Text(dlg, wrap="none", bg=FIELD, fg=FG, insertbackground=FG,
                      selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                      highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                      font=("Consolas", 9), padx=8, pady=6)
        txt.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        txt.insert("1.0", inicial)
        bar = ttk.Frame(dlg, padding=8)
        bar.pack(fill="x")

        def salvar():
            if is_md:
                try:
                    with open(r["path"], "w", encoding="utf-8") as fp:
                        fp.write(txt.get("1.0", "end").rstrip() + "\n")
                except Exception as e:
                    messagebox.showerror("ShortsEdit", f"Nao consegui salvar:\n{e}")
                    return
                dlg.destroy()
                self.reload(select=i)
                return
            try:
                novo = json.loads(txt.get("1.0", "end"))
            except Exception as e:
                messagebox.showerror("ShortsEdit", f"JSON invalido:\n{e}")
                return
            if not isinstance(novo, dict) or not isinstance(novo.get("clipes"), list):
                messagebox.showerror("ShortsEdit", "O JSON precisa ser um objeto com a lista 'clipes'.")
                return
            try:
                with open(r["path"], encoding="utf-8") as fp:
                    data = json.load(fp)
                pedido = ""
                if isinstance(data, dict) and isinstance(data.get("plano"), dict):
                    pedido = data.get("pedido") or ""
                    data["plano"] = novo
                    data["titulo"] = str(novo.get("titulo") or data.get("titulo") or "roteiro")
                    data["ambientacao"] = list(novo.get("ambientacao") or data.get("ambientacao") or [])
                else:
                    data = novo
                from . import tags
                conflitos = tags.conflitos_do_plano(novo, pedido)
                if conflitos:
                    novo["conflitos"] = conflitos
                else:
                    novo.pop("conflitos", None)
                with open(r["path"], "w", encoding="utf-8") as fp:
                    json.dump(data, fp, ensure_ascii=False, indent=2)
            except Exception as e:
                messagebox.showerror("ShortsEdit", f"Nao consegui salvar:\n{e}")
                return
            dlg.destroy()
            self.reload(select=i)

        ttk.Button(bar, text="Salvar", style="Accent.TButton", command=salvar).pack(side="left")
        ttk.Button(bar, text="Cancelar", command=dlg.destroy).pack(side="left", padx=(6, 0))
        dlg.grab_set()
        self.wait_window(dlg)

    def excluir(self):
        i = self.selecionado()
        if i is None:
            self.status_var.set("Selecione um roteiro na lista.")
            return
        r = self.itens[i]
        if not messagebox.askyesno("ShortsEdit", f"Excluir o roteiro '{r['titulo']}' do historico?"):
            return
        try:
            os.remove(r["path"])
        except OSError as e:
            messagebox.showerror("ShortsEdit", f"Nao consegui excluir:\n{e}")
            return
        self.reload(select=i if i < len(self.itens) - 1 else None)

    def abrir_pasta(self):
        os.makedirs(roteiros.DIR, exist_ok=True)
        from . import paths
        paths.open_path(roteiros.DIR)


class VideobookDialog(tk.Toplevel):
    """Cria videobook (Kwai ~5 min) em mbook/<projeto>/ com TTS + fundo."""

    def __init__(self, master):
        super().__init__(master)
        from . import mbook as mbookmod
        self.mbook = mbookmod
        self.app = master
        self.title("ShortsEdit - Videobook (mbook)")
        self.geometry("780x640")
        self.minsize(700, 560)
        self.configure(bg=BG)
        try:
            self.transient(master.winfo_toplevel())
        except Exception:
            pass
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Videobook (Kwai ~5 min)", style="Header.TLabel",
                  font=("Segoe UI", 15, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        self.var_titulo = tk.StringVar(value="Meu Videobook")
        self.var_fundo = tk.StringVar(value="")
        self.var_volume = tk.StringVar(value="20")
        self.var_alvo = tk.StringVar(value="300")
        self.var_voz = tk.StringVar(value="")
        self.var_final = tk.BooleanVar(value=True)
        row = 1
        ttk.Label(body, text="Titulo").grid(row=row, column=0, sticky="w", pady=2)
        ttk.Entry(body, textvariable=self.var_titulo, width=46).grid(
            row=row, column=1, columnspan=2, sticky="we", padx=4)
        row += 1
        ttk.Label(body, text="Fundo (B-roll)").grid(row=row, column=0, sticky="w", pady=2)
        vids = [""]
        if os.path.isdir("videos"):
            vids += [os.path.join("videos", f).replace("\\", "/") for f in sorted(os.listdir("videos"))
                     if f.lower().endswith(VIDEO_EXTS)]
        ttk.Combobox(body, textvariable=self.var_fundo, values=vids, width=44).grid(
            row=row, column=1, sticky="we", padx=4)
        ttk.Button(body, text="...", width=3, command=self.pick_fundo).grid(
            row=row, column=2, sticky="w")
        row += 1
        self.var_fundo2 = tk.StringVar(value="")
        ttk.Label(body, text="Fundo 2 (alternativo)").grid(row=row, column=0, sticky="w", pady=2)
        ttk.Combobox(body, textvariable=self.var_fundo2, values=vids, width=44).grid(
            row=row, column=1, sticky="we", padx=4)
        ttk.Button(body, text="...", width=3, command=self.pick_fundo2).grid(
            row=row, column=2, sticky="w")
        row += 1
        frm = ttk.Frame(body, style="Panel.TFrame")
        frm.grid(row=row, column=0, columnspan=3, sticky="we", pady=2)
        ttk.Label(frm, text="Volume do fundo (%)").pack(side="left")
        ttk.Entry(frm, textvariable=self.var_volume, width=5).pack(side="left", padx=(2, 12))
        ttk.Label(frm, text="Duracao alvo (s)").pack(side="left")
        ttk.Entry(frm, textvariable=self.var_alvo, width=6).pack(side="left", padx=(2, 12))
        ttk.Label(frm, text="Voz TTS").pack(side="left")
        ttk.Combobox(frm, textvariable=self.var_voz,
                     values=("",) + tuple(mbookmod.VOZES_TTS), width=22).pack(side="left", padx=(2, 0))
        row += 1
        self.var_outro_s = tk.StringVar(value="8")
        self.var_fundo_escuro = tk.StringVar(value="")
        frm2 = ttk.Frame(body, style="Panel.TFrame")
        frm2.grid(row=row, column=0, columnspan=3, sticky="we", pady=2)
        ttk.Label(frm2, text="Outro (s, 5-15; 0=sem)").pack(side="left")
        ttk.Entry(frm2, textvariable=self.var_outro_s, width=5).pack(side="left", padx=(2, 12))
        ttk.Label(frm2, text="Fundo escuro (outro; vazio=auto)").pack(side="left")
        ttk.Entry(frm2, textvariable=self.var_fundo_escuro, width=30).pack(side="left", padx=(2, 4))
        ttk.Button(frm2, text="...", width=3, command=self.pick_fundo_escuro).pack(side="left")
        row += 1
        self.var_encerramento = tk.StringVar(value="Fechamento")
        self.var_parte = tk.StringVar(value="1")
        self.var_total_partes = tk.StringVar(value="1")
        frm3 = ttk.Frame(body, style="Panel.TFrame")
        frm3.grid(row=row, column=0, columnspan=3, sticky="we", pady=2)
        ttk.Label(frm3, text="Encerramento").pack(side="left")
        ttk.Combobox(frm3, textvariable=self.var_encerramento, state="readonly", width=12,
                     values=("Fechamento", "Continua")).pack(side="left", padx=(2, 12))
        ttk.Label(frm3, text="Serie: Parte").pack(side="left")
        ttk.Entry(frm3, textvariable=self.var_parte, width=4).pack(side="left", padx=(2, 4))
        ttk.Label(frm3, text="de").pack(side="left")
        ttk.Entry(frm3, textvariable=self.var_total_partes, width=4).pack(side="left", padx=(2, 4))
        ttk.Label(frm3, text="(ex.: 1 de 5 = Parte 1/5 -> continua na Parte 2)").pack(side="left")
        row += 1
        ttk.Label(body, text="Roteiro falado (TTS). ~4000-4500 chars = ~5 min; dividido em cenas ~22s.",
                  style="Sub.TLabel").grid(row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
        row += 1
        self.txt = tk.Text(body, height=12, wrap="word", bg=FIELD, fg=CHAT_FG, insertbackground=FG,
                           selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                           highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                           font=("Calibri", 11), padx=8, pady=6)
        self.txt.grid(row=row, column=0, columnspan=3, sticky="nsew", pady=(0, 6))
        body.rowconfigure(row, weight=1)
        row += 1
        self.var_legendas = tk.BooleanVar(value=True)
        self.var_marca_info = tk.BooleanVar(value=True)
        frm_chk = ttk.Frame(body, style="Panel.TFrame")
        frm_chk.grid(row=row, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Checkbutton(frm_chk, text="Legendas",
                        variable=self.var_legendas).pack(side="left")
        ttk.Checkbutton(frm_chk, text="Marca info (titulo/voz/fundo)",
                        variable=self.var_marca_info).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(frm_chk, text="Gerar cortes + final",
                        variable=self.var_final).pack(side="left", padx=(12, 0))
        row += 1
        self.status = tk.StringVar(value="")
        ttk.Label(body, textvariable=self.status, style="Sub.TLabel").grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(4, 4))
        row += 1
        bar = ttk.Frame(body, style="Panel.TFrame")
        bar.grid(row=row, column=0, columnspan=3, sticky="we")
        self.btn = ttk.Button(bar, text="Criar videobook", style="Accent.TButton", command=self.criar)
        self.btn.pack(side="left")
        ttk.Button(bar, text="Abrir mbook", command=self.abrir_mbook).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Fechar", command=self.destroy).pack(side="right")
        body.columnconfigure(1, weight=1)

    def pick_fundo(self):
        p = filedialog.askopenfilename(
            filetypes=[("Video/Imagem", "*.mp4 *.mov *.mkv *.webm *.m4v *.png *.jpg *.jpeg"), ("Todos", "*.*")])
        if p:
            self.var_fundo.set(p)

    def pick_fundo2(self):
        p = filedialog.askopenfilename(
            filetypes=[("Video/Imagem", "*.mp4 *.mov *.mkv *.webm *.m4v *.png *.jpg *.jpeg"), ("Todos", "*.*")])
        if p:
            self.var_fundo2.set(p)

    def pick_fundo_escuro(self):
        p = filedialog.askopenfilename(
            filetypes=[("Video/Imagem", "*.mp4 *.mov *.mkv *.webm *.m4v *.png *.jpg *.jpeg"), ("Todos", "*.*")])
        if p:
            self.var_fundo_escuro.set(p)

    def abrir_mbook(self):
        os.makedirs("mbook", exist_ok=True)
        from . import paths
        paths.open_path("mbook")

    def criar(self):
        if self.app.busy:
            messagebox.showinfo("ShortsEdit", "Aguarde a tarefa atual terminar.")
            return
        titulo = self.var_titulo.get().strip() or "Videobook"
        texto = self.txt.get("1.0", "end-1c").strip()
        if not texto:
            messagebox.showwarning("ShortsEdit", "Digite o roteiro falado.")
            return
        try:
            vol = float(str(self.var_volume.get()).replace(",", ".") or 20)
            alvo = float(str(self.var_alvo.get()).replace(",", ".") or 300)
        except ValueError:
            messagebox.showerror("ShortsEdit", "Volume/duracao precisam ser numeros.")
            return
        fundo = self.var_fundo.get().strip() or None
        fundo2 = self.var_fundo2.get().strip() or None
        if self.var_final.get() and not fundo:
            messagebox.showwarning("ShortsEdit", "Escolha um video/imagem de fundo para gerar os mp4.")
            return
        voz = self.var_voz.get().strip() or None
        try:
            outro_s = float(str(self.var_outro_s.get()).replace(",", ".") or 8)
        except ValueError:
            messagebox.showerror("ShortsEdit", "Outro (s) precisa ser numero (0 = sem).")
            return
        outro_cfg = {} if outro_s > 0 else False
        if outro_cfg is not False:
            outro_cfg["duracao_s"] = outro_s
            if self.var_fundo_escuro.get().strip():
                outro_cfg["fundo_escuro"] = self.var_fundo_escuro.get().strip()
            outro_cfg["tipo_encerramento"] = "fechamento" if self.var_encerramento.get() == "Fechamento" else "continua"
            try:
                outro_cfg["parte"] = int(str(self.var_parte.get()).strip() or 1)
                outro_cfg["total_partes"] = int(str(self.var_total_partes.get()).strip() or 1)
            except ValueError:
                messagebox.showerror("ShortsEdit", "Serie Parte/Total precisam ser numeros inteiros.")
                return
        render = bool(self.var_final.get())
        cenas = self.mbook.dividir_texto(texto, alvo_s=22.0)
        self.btn.configure(state="disabled", text="Gerando...")
        proj_prev = self.mbook.projeto_dir(titulo)

        def work():
            proj, dados = self.mbook.criar_projeto(
                titulo, cenas, fundo_padrao=fundo, volume_fundo=vol,
                duracao_alvo_s=alvo, voz=voz, outro=outro_cfg,
                legendas=bool(self.var_legendas.get()), fundo2=fundo2,
                marca_info=bool(self.var_marca_info.get()))
            print(f"videobook: {len(cenas)} cena(s), {dados['duracao_total_s']:.0f}s -> {proj}")
            if dados.get("aviso"):
                print("Aviso:", dados["aviso"])
            if render:
                cortes = self.mbook.renderizar_cortes(proj)
                print(f"cortes: {len(cortes)} -> {os.path.join(proj, 'cortes')}")
                print("final:", self.mbook.renderizar_final(proj))

        self.app.run_bg(work)
        self.status.set(f"Gerando em {proj_prev} ...")
        self.after(500, self._wait)

    def _wait(self):
        if self.app.busy:
            self.after(500, self._wait)
            return
        self.btn.configure(state="normal", text="Criar videobook")
        if self.var_final.get():
            self.status.set(f"Pronto: {self.mbook.projeto_dir(self.var_titulo.get().strip() or 'Videobook')}")
        else:
            self.status.set(f"Pronto (roteiro+TTS): {self.mbook.projeto_dir(self.var_titulo.get().strip() or 'Videobook')} "
                            "- marque 'Gerar tambem cortes mp4 + final' para os mp4")


class TrechosWindow(tk.Toplevel):
    """Catalogo de trechos: gera por tempo/cena em lote, filtra, rotula e renderiza."""

    def __init__(self, master):
        super().__init__(master)
        self.app = master
        self.title("ShortsEdit - trechos")
        self.geometry("960x680")
        self.minsize(780, 520)
        self.configure(bg=BG)
        self.itens = []

        frm_g = ttk.LabelFrame(
            self, text="Gerar trechos em lote (usa os videos selecionados na janela principal)",
            padding=6)
        frm_g.pack(fill="x", padx=10, pady=(10, 0))
        self.var_modo = tk.StringVar(value="tempo")
        ttk.Label(frm_g, text="Modo").grid(row=0, column=0, sticky="w")
        ttk.Combobox(frm_g, textvariable=self.var_modo, values=("tempo", "cenas", "capitulos"),
                     state="readonly", width=9).grid(row=0, column=1, padx=(4, 10))
        self.var_dur = tk.StringVar(value="8")
        self.var_passo = tk.StringVar(value="8")
        self.var_ini = tk.StringVar(value="0")
        col = 2
        for label, var, w in (("Duracao (s)", self.var_dur, 6),
                              ("Passo (s)", self.var_passo, 6),
                              ("Inicio (s)", self.var_ini, 6)):
            ttk.Label(frm_g, text=label).grid(row=0, column=col, sticky="w", padx=(6, 0))
            ttk.Entry(frm_g, textvariable=var, width=w).grid(row=0, column=col + 1, padx=(4, 0))
            col += 2
        ttk.Button(frm_g, text="Gerar em lote", style="Accent.TButton",
                   command=self.gerar_lote).grid(row=0, column=col, padx=(14, 0))

        frm_f = ttk.Frame(self, padding=(10, 6))
        frm_f.pack(fill="x")
        ttk.Label(frm_f, text="Filtrar (video, texto ou tag)").pack(side="left")
        self.var_filtro = tk.StringVar(value="")
        ent = ttk.Entry(frm_f, textvariable=self.var_filtro, width=34)
        ent.pack(side="left", padx=(6, 0))
        ent.bind("<KeyRelease>", lambda _e: self.reload())
        ttk.Button(frm_f, text="Atualizar", command=self.reload).pack(side="right")
        ttk.Button(frm_f, text="Selecionar video todo",
                   command=self.selecionar_video).pack(side="right", padx=(0, 6))

        frm_l = ttk.Frame(self, padding=(10, 0))
        frm_l.pack(fill="both", expand=True)
        self.lista = tk.Listbox(frm_l, selectmode="extended", bg=FIELD, fg=FG,
                                selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                                highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                                font=("Segoe UI", 10))
        scroll = ttk.Scrollbar(frm_l, orient="vertical", command=self.lista.yview)
        self.lista.configure(yscrollcommand=scroll.set)
        self.lista.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.lista.bind("<<ListboxSelect>>", self.on_select)

        self.preview = tk.Text(self, height=5, state="disabled", wrap="word", bg=FIELD, fg=FG,
                               selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                               highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                               font=("Consolas", 9), padx=8, pady=4)
        self.preview.pack(fill="x", padx=10, pady=6)

        bar = ttk.Frame(self, padding=(10, 4))
        bar.pack(fill="x")
        ttk.Button(bar, text="Renderizar selecionados", style="Accent.TButton",
                   command=self.renderizar).pack(side="left")
        ttk.Button(bar, text="Unir selecionados (1 mp4)", command=self.unir).pack(
            side="left", padx=(6, 0))
        ttk.Button(bar, text="Rotular selecionados", command=self.rotular).pack(
            side="left", padx=(6, 0))
        ttk.Button(bar, text="Excluir selecionados", command=self.excluir).pack(
            side="left", padx=(6, 0))
        ttk.Button(bar, text="Abrir pasta", command=self.abrir_pasta).pack(side="right")

        self.status_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.status_var, style="Sub.TLabel").pack(
            anchor="w", padx=12, pady=(0, 8))
        self.reload()

    def reload(self):
        from . import tags
        dados = tags.carregar()
        q = self.var_filtro.get().strip().lower()
        self.lista.delete(0, "end")
        self.itens = []
        for r in available_trechos():
            tgs = tags.tags_para(r["_path"], dados)
            texto = str(r.get("text") or "").replace("\n", " ")
            orig = r.get("origem") or "letra"
            titulo = video_title(r.get("video") or "") or os.path.basename(str(r.get("video") or ""))
            label = (f"{titulo[:30]} | "
                     f"{float(r.get('start', 0)):g}-{float(r.get('end', 0)):g}s | {orig} | "
                     f"{texto[:40]}" + (f" | {' '.join(tgs)}" if tgs else ""))
            if q and q not in label.lower():
                continue
            self.itens.append(r)
            self.lista.insert("end", label)
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.configure(state="disabled")
        self.status_var.set(f"{len(self.itens)} trecho(s) em {TRECHOS}/ - "
                            f"selecione videos na janela principal para gerar")

    def selecionados(self):
        return [self.itens[i] for i in self.lista.curselection()]

    def on_select(self, _e=None):
        from . import tags
        sel = self.selecionados()
        if not sel:
            return
        r = sel[0]
        tgs = tags.tags_para(r["_path"], tags.carregar())
        mp4 = os.path.splitext(r["_path"])[0] + ".mp4"
        titulo = video_title(r.get("video") or "") or os.path.basename(str(r.get("video") or ""))
        info = (f"Titulo: {titulo}\n"
                f"Arquivo: {r.get('video')}\n"
                f"Tempo: {r.get('start')} - {r.get('end')}s | origem: {r.get('origem') or 'letra'} | "
                f"mp4: {'sim' if os.path.isfile(mp4) else 'nao'}\n"
                f"Tags: {' '.join(tgs) or '-'}\n"
                f"Texto: {r.get('text') or '-'}")
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("end", info)
        self.preview.configure(state="disabled")

    def _wait_reload(self, msg):
        if self.app.busy:
            self.after(300, lambda: self._wait_reload(msg))
            return
        self.reload()
        self.status_var.set(msg)

    def gerar_lote(self):
        if self.app.busy:
            return
        files = [p for p in self.app.selected() if not is_trecho_mp4(p) and os.path.isfile(p)]
        if not files:
            messagebox.showwarning("ShortsEdit", "Selecione um ou mais videos na janela principal (secao 1).")
            return
        modo = self.var_modo.get()
        usar_cenas = modo == "cenas"
        dur_cap = 0.0
        if modo == "capitulos":
            try:
                dur_cap = float(str(self.var_dur.get()).replace(",", ".") or "0")
            except ValueError:
                messagebox.showerror("ShortsEdit", "Duracao precisa ser numero (0 = capitulo inteiro).")
                return
            if dur_cap < 0:
                messagebox.showerror("ShortsEdit", "Use duracao >= 0 (0 = capitulo inteiro).")
                return
        else:
            try:
                dur = float(str(self.var_dur.get()).replace(",", "."))
                passo = float(str(self.var_passo.get()).replace(",", "."))
                ini = float(str(self.var_ini.get()).replace(",", "."))
            except ValueError:
                messagebox.showerror("ShortsEdit", "Duracao/passo/inicio precisam ser numeros.")
                return
            if dur <= 0 or passo <= 0 or ini < 0:
                messagebox.showerror("ShortsEdit", "Use duracao e passo > 0 e inicio >= 0.")
                return

        def work():
            for f in files:
                if modo == "capitulos":
                    folder, n = make_trechos_capitulos(f, duracao_max=dur_cap)
                    print(f"{os.path.basename(f)}: {n} capitulo(s) -> {folder}")
                else:
                    folder, n = make_trechos_tempo(f, dur=dur, passo=passo, inicio=ini,
                                                   usar_cenas=usar_cenas)
                    print(f"{os.path.basename(f)}: {n} trecho(s) -> {folder}")

        self.app.run_bg(work)
        self.status_var.set("Gerando trechos em lote...")
        self.after(300, lambda: self._wait_reload("Trechos gerados."))

    def renderizar(self):
        if self.app.busy:
            return
        sel = self.selecionados()
        if not sel:
            self.status_var.set("Selecione um ou mais trechos.")
            return

        def work():
            for r in sel:
                print("renderizando", os.path.basename(r["_path"]))
                render_trecho_mp4([r])

        self.app.run_bg(work)
        self.status_var.set("Renderizando trechos...")
        self.after(300, lambda: self._wait_reload("Trechos renderizados."))

    def unir(self):
        if self.app.busy:
            return
        sel = self.selecionados()
        if len(sel) < 2:
            self.status_var.set("Selecione 2+ trechos do mesmo video para unir.")
            return
        if len({os.path.basename(str(r.get("video") or "")) for r in sel}) > 1:
            messagebox.showwarning("ShortsEdit", "Selecione trechos do mesmo video para unir.")
            return
        sel = sorted(sel, key=lambda r: float(r.get("start", 0)))
        self.app.run_bg(lambda: render_trecho_mp4(sel))
        self.status_var.set("Unindo trechos...")
        self.after(300, lambda: self._wait_reload("Trecho unido gerado."))

    def selecionar_video(self):
        sel = self.selecionados()
        if not sel:
            self.status_var.set("Selecione um trecho para escolher o video.")
            return
        vid = os.path.basename(str(sel[0].get("video") or ""))
        self.lista.selection_clear(0, "end")
        n = 0
        for i, r in enumerate(self.itens):
            if os.path.basename(str(r.get("video") or "")) == vid:
                self.lista.selection_set(i)
                n += 1
        self.status_var.set(f"{n} trecho(s) selecionado(s) do video.")

    def rotular(self):
        sel = self.selecionados()
        if not sel:
            self.status_var.set("Selecione um ou mais trechos.")
            return
        from tkinter import simpledialog
        from . import tags
        dados = tags.carregar()
        atual = tags.tags_para(sel[0]["_path"], dados)
        titulo = video_title(sel[0].get("video") or "") or os.path.basename(
            str(sel[0].get("video") or ""))
        novo = simpledialog.askstring(
            "Rotular trechos",
            f"Hashtags para {len(sel)} trecho(s) de '{titulo[:40]}'\n"
            f"(ex.: #abertura #comedia #acao #emocional):",
            initialvalue=" ".join(atual), parent=self)
        if novo is None:
            return
        lista = tags.normalizar_tags(novo.replace(",", " ").split())
        for r in sel:
            folder = os.path.basename(os.path.dirname(r["_path"]))
            stem = os.path.splitext(os.path.basename(r["_path"]))[0]
            key = f"{folder}/{stem}.mp4"
            if lista:
                dados[key] = lista
            else:
                dados.pop(key, None)
        tags.salvar(dados)
        self.reload()
        self.status_var.set(f"Tags aplicadas em {len(sel)} trecho(s).")

    def excluir(self):
        sel = self.selecionados()
        if not sel:
            self.status_var.set("Selecione um ou mais trechos.")
            return
        if not messagebox.askyesno("ShortsEdit", f"Excluir {len(sel)} trecho(s) (json/mp4/txt)?"):
            return
        for r in sel:
            base = os.path.splitext(r["_path"])[0]
            for ext in (".json", ".mp4", ".txt"):
                try:
                    if os.path.isfile(base + ext):
                        os.remove(base + ext)
                except OSError:
                    pass
        self.reload()
        self.status_var.set("Trechos excluidos.")
        self.app.refresh_files()

    def abrir_pasta(self):
        os.makedirs(TRECHOS, exist_ok=True)
        from . import paths
        paths.open_path(TRECHOS)


class RenderizacoesPanel(ttk.Frame):
    """Aba com os videos ja renderizados em out/ para abrir/reproduzir."""

    def __init__(self, master):
        super().__init__(master)
        self.paths_list = []
        hdr = ttk.Frame(self, padding=(12, 10))
        hdr.pack(fill="x")
        ttk.Label(hdr, text="Renderizacoes", style="Header.TLabel",
                  font=("Segoe UI", 15, "bold")).pack(side="left")
        ttk.Button(hdr, text="Abrir pasta", command=self.abrir_pasta).pack(side="right")
        ttk.Button(hdr, text="Atualizar", command=self.reload).pack(side="right", padx=(0, 6))
        ttk.Button(hdr, text="Reproduzir selecionado", style="Accent.TButton",
                   command=self.abrir).pack(side="right", padx=(0, 6))
        frm = ttk.Frame(self, padding=(12, 0))
        frm.pack(fill="both", expand=True)
        self.lista = tk.Listbox(frm, bg=FIELD, fg=FG, selectbackground=SEL, selectforeground=FG,
                                highlightthickness=1, highlightbackground=BORDER,
                                highlightcolor=ACCENT2, relief="flat", font=("Segoe UI", 10))
        scroll = ttk.Scrollbar(frm, orient="vertical", command=self.lista.yview)
        self.lista.configure(yscrollcommand=scroll.set)
        self.lista.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.lista.bind("<Double-Button-1>", lambda _e: self.abrir())
        self.status_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.status_var, style="Sub.TLabel").pack(
            anchor="w", padx=12, pady=(6, 8))
        self.reload()

    def reload(self):
        self.lista.delete(0, "end")
        self.paths_list = []
        base = "out"
        arquivos = []
        if os.path.isdir(base):
            for root, _dirs, files in os.walk(base):
                for f in files:
                    if f.lower().endswith(".mp4"):
                        p = os.path.join(root, f)
                        arquivos.append((os.path.getmtime(p), p))
        arquivos.sort(reverse=True)
        for mtime, p in arquivos:
            self.paths_list.append(p)
            mb = os.path.getsize(p) / (1024 * 1024)
            self.lista.insert("end", f"{os.path.relpath(p, base)} | {mb:.1f} MB | "
                                     f"{time.strftime('%d/%m %H:%M', time.localtime(mtime))}")
        self.status_var.set(f"{len(self.paths_list)} renderizacao(oes) em out/")

    def selecionado(self):
        sel = self.lista.curselection()
        return self.paths_list[sel[0]] if sel and sel[0] < len(self.paths_list) else None

    def abrir(self):
        p = self.selecionado()
        if not p:
            self.status_var.set("Selecione um video renderizado.")
            return
        from . import paths
        paths.open_path(p)

    def abrir_pasta(self):
        os.makedirs("out", exist_ok=True)
        from . import paths
        paths.open_path("out")


class AboutPanel(ttk.Frame):
    """Aba Sobre com resumo, versao, licenca e links do projeto."""

    def __init__(self, master):
        super().__init__(master)
        from . import __version__
        frm = ttk.Frame(self, padding=16)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="ShortsEdit", style="Header.TLabel",
                  font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(frm, text="Editor de videos para status (9:16, 1080x1920)",
                  style="Sub.TLabel").pack(anchor="w", pady=(0, 2))
        ttk.Label(frm, text=f"Versao {__version__}", style="Sub.TLabel").pack(
            anchor="w", pady=(0, 10))
        texto = (
            "Corta e monta clipes verticais com FFmpeg: slow, split, filtros de cor por ambiente,\n"
            "texto animado, molduras, thumb, avatar (inclusive emojis), transicoes e mixagem.\n\n"
            "Destaques:\n"
            "  - Trechos em lote por letra, tempo ou deteccao de cena, com tags e filtros\n"
            "  - Roteiros executaveis e roteiros textuais .md por funcao narrativa (IA)\n"
            "  - Tags de ambiente, regiao e funcao narrativa + contextos de rede social\n"
            "  - Cores e avatares de emoji por ambiente; conflitos de ambientacao avisados\n"
            "  - Downloads do YouTube/Instagram com cookies e conferencia de titulo/letra\n\n"
            "Feito em Python + Tkinter + FFmpeg (Pillow, yt-dlp).\n"
            "Licenca MIT (c) 2026 Hiseg-dev."
        )
        box = tk.Text(frm, width=72, height=15, bg=FIELD, fg=FG, relief="flat", wrap="word",
                      highlightthickness=1, highlightbackground=BORDER, font=("Segoe UI", 10),
                      padx=10, pady=8)
        box.insert("1.0", texto)
        box.configure(state="disabled")
        box.pack(fill="both", expand=True)
        bar = ttk.Frame(frm)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Button(bar, text="GitHub", command=lambda: webbrowser.open(
            "https://github.com/Hiseg-dev/ShortsEdit")).pack(side="left")
        ttk.Button(bar, text="Abrir README", command=self.abrir_readme).pack(side="left", padx=(6, 0))

    def abrir_readme(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        p = os.path.join(root, "README.md")
        if os.path.isfile(p):
            if os.name == "nt":
                os.startfile(p)
            else:
                webbrowser.open("file://" + p)


class ContextosDialog(tk.Toplevel):
    """Edita as ambientacoes preferidas de cada rede social (orientacao nao bloqueante)."""

    def __init__(self, master):
        super().__init__(master)
        self.title("Contextos de rede social")
        self.configure(bg=BG)
        try:
            self.transient(master.winfo_toplevel())
        except Exception:
            pass
        dados = contextos.carregar()
        ttk.Label(self, text="Ambientacoes por rede (separe por espaco ou virgula; uma ou mais):",
                  style="Sub.TLabel").pack(anchor="w", padx=12, pady=(10, 4))
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        self.vars = {}
        for i, (key, nome) in enumerate(contextos.REDES.items()):
            ttk.Label(frm, text=nome).grid(row=i, column=0, sticky="w", pady=3)
            var = tk.StringVar(value=" ".join(dados["redes"].get(key) or []))
            self.vars[key] = var
            ttk.Entry(frm, textvariable=var, width=46).grid(row=i, column=1, sticky="w", padx=6)
        bar = ttk.Frame(self, padding=10)
        bar.pack(fill="x")
        ttk.Button(bar, text="Salvar", style="Accent.TButton", command=self.salvar).pack(side="left")
        ttk.Button(bar, text="Cancelar", command=self.destroy).pack(side="left", padx=(6, 0))
        ttk.Label(self, text="Nao bloqueante: apenas direciona a IA; o pedido do usuario sempre vale.",
                  style="Sub.TLabel").pack(anchor="w", padx=12, pady=(0, 8))
        self.grab_set()

    def salvar(self):
        from . import tags
        dados = contextos.carregar()
        for key, var in self.vars.items():
            dados["redes"][key] = tags.normalizar_tags(var.get().replace(",", " ").split())
        contextos.salvar(dados)
        self.destroy()


class AIPanel(ttk.Frame):
    def __init__(self, master, app=None):
        super().__init__(master)
        self.app = app
        self.q = queue.Queue()
        self.pending = False
        self.pending_kind = None
        from . import ai
        self.ai = ai
        self.messages = None
        hdr = ttk.Frame(self, padding=(12, 10, 12, 4))
        hdr.pack(fill="x")
        ttk.Label(hdr, text="Assistente IA", style="Header.TLabel",
                  font=("Segoe UI", 15, "bold")).pack(side="left")
        ttk.Button(hdr, text="Recarregar contexto", command=self.reload).pack(side="right")
        ttk.Button(hdr, text="Pedir mix", style="Accent.TButton", command=self.ask_mix).pack(side="right", padx=(0, 6))
        ttk.Button(hdr, text="Roteiros salvos", command=self.open_historico).pack(side="right", padx=(0, 6))
        ttk.Button(hdr, text="Roteiro .md", command=self.ask_roteiro_md).pack(side="right", padx=(0, 6))
        ttk.Button(hdr, text="Contextos...", command=self.open_contextos).pack(side="right", padx=(0, 6))
        ativa = contextos.rede_ativa()
        self.var_rede = tk.StringVar(value=contextos.REDES.get(ativa, "livre"))
        cb = ttk.Combobox(hdr, textvariable=self.var_rede,
                          values=("livre",) + tuple(contextos.REDES.values()),
                          state="readonly", width=10)
        cb.pack(side="right", padx=(0, 4))
        cb.bind("<<ComboboxSelected>>", self.on_rede)
        ttk.Label(hdr, text="Rede").pack(side="right", padx=(4, 0))
        self.status_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.status_var, style="Sub.TLabel",
                  wraplength=820, justify="left").pack(anchor="w", padx=12)
        self.chat = tk.Text(self, state="disabled", wrap="word", bg=FIELD, fg=CHAT_FG,
                            insertbackground=FG, selectbackground=SEL, selectforeground=FG,
                            highlightthickness=1, highlightbackground=BORDER,
                            highlightcolor=ACCENT2, relief="flat",
                            font=("Calibri", 11), padx=12, pady=10,
                            spacing1=2, spacing2=3, spacing3=4)
        self.chat.tag_configure("user", foreground=ACCENT2, font=("Calibri", 11, "bold"))
        self.chat.tag_configure("ia", foreground=CHAT_FG, font=("Calibri", 11))
        self.chat.tag_configure("err", foreground="#e08a8a", font=("Calibri", 11))
        self.chat.bind("<Button-3>", self._chat_menu)

        self._hist = carregar_chat_hist()
        self._hist_idx = -1
        self._placeholder_ativo = False
        frm_quick = ttk.Frame(self, padding=(10, 0))
        ttk.Label(frm_quick, text="Atalhos:", style="Sub.TLabel").pack(side="left")
        for rotulo, prompt in (
            ("Validar", "Valide os arquivos do workspace e mostre os problemas encontrados."),
            ("Meus videos", "Liste meus videos locais com titulo, duracao e tags."),
            ("Sugerir trechos", "Analise meus videos e sugira trechos bem apelativos com inicio-fim; "
                                "se fizer sentido ja gere o mp4."),
            ("Baixar fontes", "Sugira videos para baixar com tempo de corte (inicio-fim) que "
                              "melhorem meus mixes."),
        ):
            ttk.Button(frm_quick, text=rotulo,
                       command=lambda p=prompt: self.quick_send(p)).pack(side="left", padx=(4, 0))
        ttk.Button(frm_quick, text="Limpar conversa",
                   command=self.limpar_conversa).pack(side="right")

        bar = ttk.Frame(self, padding=10)
        self.var_artistico = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Modo artistico", variable=self.var_artistico).pack(
            side="left", padx=(0, 6), anchor="n")
        self.entry = tk.Text(bar, height=3, wrap="word", bg=FIELD, fg=CHAT_FG,
                             insertbackground=FG, selectbackground=SEL, selectforeground=FG,
                             highlightthickness=1, highlightbackground=BORDER,
                             highlightcolor=ACCENT2, relief="flat", font=("Calibri", 11),
                             padx=8, pady=6, spacing1=1, spacing3=2)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.tag_configure("placeholder", foreground=MUTED, font=("Calibri", 11, "italic"))
        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<Shift-Return>", self._on_return)
        self.entry.bind("<KeyRelease>", lambda _e: self._atualizar_contador())
        self.entry.bind("<FocusIn>", self._entry_focus_in)
        self.entry.bind("<FocusOut>", self._entry_focus_out)
        self.entry.bind("<Up>", self._hist_up)
        self.entry.bind("<Down>", self._hist_down)
        self.btn = ttk.Button(bar, text="Enviar", style="Accent.TButton", command=self.send)
        self.btn.pack(side="left", padx=(6, 0), anchor="n")
        self.counter_var = tk.StringVar(value="")
        self.counter_label = ttk.Label(self, textvariable=self.counter_var, style="Sub.TLabel")
        # reserva os controles de baixo primeiro; o chat ocupa o espaco restante
        self.counter_label.pack(side="bottom", fill="x", padx=12, pady=(0, 6))
        bar.pack(side="bottom", fill="x")
        frm_quick.pack(side="bottom", fill="x")
        self.chat.pack(side="top", fill="both", expand=True, padx=10, pady=6)
        self._colocar_placeholder()
        self.reload()

    def _colocar_placeholder(self):
        self.entry.delete("1.0", "end")
        self.entry.insert("1.0", "Digite sua mensagem... (Enter envia, Shift+Enter nova linha, "
                                "Up/Down historico)", "placeholder")
        self._placeholder_ativo = True
        self._atualizar_contador()

    def _entry_focus_in(self, _e=None):
        if self._placeholder_ativo:
            self.entry.delete("1.0", "end")
            self._placeholder_ativo = False
            self._atualizar_contador()

    def _entry_focus_out(self, _e=None):
        if not self._placeholder_ativo and not self.entry.get("1.0", "end-1c").strip():
            self._colocar_placeholder()

    def get_input_text(self):
        if self._placeholder_ativo:
            return ""
        return self.entry.get("1.0", "end-1c").strip()

    def set_input_text(self, txt):
        self._placeholder_ativo = False
        self.entry.delete("1.0", "end")
        if txt:
            self.entry.insert("1.0", txt)
        self._atualizar_contador()
        self.entry.focus_set()
        self.entry.mark_set("insert", "end-1c")

    def clear_input(self):
        self._placeholder_ativo = False
        self.entry.delete("1.0", "end")
        self._atualizar_contador()

    def _atualizar_contador(self):
        txt = "" if self._placeholder_ativo else self.entry.get("1.0", "end-1c")
        n = len(txt)
        tok = (n + 3) // 4 if n else 0
        self.counter_var.set(
            f"{n} chars (~{tok} tokens)  |  Enter envia · Shift+Enter nova linha · "
            "Up/Down historico  |  Atalhos rapidos acima")

    def _on_return(self, event):
        if event.state & 0x0001 or event.state & 0x0004:  # Shift ou Ctrl
            self.entry.insert("insert", "\n")
            self._atualizar_contador()
            return "break"
        self.send()
        return "break"

    def _hist_up(self, event):
        if self.entry.index("insert").split(".")[0] != "1" or not self._hist:
            return None
        self._hist_idx = min(self._hist_idx + 1, len(self._hist) - 1)
        self.set_input_text(self._hist[-1 - self._hist_idx])
        return "break"

    def _hist_down(self, event):
        if not self._hist:
            return None
        total = int(self.entry.index("end-1c").split(".")[0])
        atual = int(self.entry.index("insert").split(".")[0])
        if atual != total:
            return None
        if self._hist_idx <= 0:
            self._hist_idx = -1
            self.set_input_text("")
            return "break"
        self._hist_idx -= 1
        self.set_input_text(self._hist[-1 - self._hist_idx])
        return "break"

    def _lembrar_prompt(self, texto):
        texto = str(texto or "").strip()
        if not texto:
            return
        if not self._hist or self._hist[-1] != texto:
            self._hist.append(texto)
        self._hist = self._hist[-100:]
        self._hist_idx = -1
        salvar_chat_hist(self._hist)

    def quick_send(self, prompt):
        if self.pending or self.messages is None:
            return
        self.set_input_text(prompt)
        self.send()

    def limpar_conversa(self):
        if self.pending:
            return
        if not messagebox.askyesno("ShortsEdit", "Limpar a conversa atual?"):
            return
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")
        self.reload()

    def _chat_menu(self, event):
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Copiar", command=lambda: self.chat.event_generate("<<Copy>>"))
        menu.add_separator()
        menu.add_command(label="Limpar conversa", command=self.limpar_conversa)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def append(self, text, tag):
        self.chat.configure(state="normal")
        self.chat.insert("end", text + "\n\n", tag)
        self.chat.see("end")
        self.chat.configure(state="disabled")

    def _rede_key(self):
        return contextos.KEY_POR_NOME.get(self.var_rede.get(), "livre")

    def on_rede(self, _e=None):
        contextos.set_rede_ativa(self._rede_key())

    def open_contextos(self):
        dlg = ContextosDialog(self)
        self.winfo_toplevel().wait_window(dlg)

    def reload(self):
        try:
            mode, base, _, model = self.ai.active()
            self.messages = self.ai.new_messages()
            texto_ctx = self.messages[0]["content"]
            n = len(texto_ctx)
            total_tok = self.ai.contar_tokens(texto_ctx)
            secoes = self.ai.contexto_por_secao(texto_ctx)
            detalhe = " | ".join(f"{s['secao']}: {s['tokens']} tok ({s['chars']} ch)"
                                 for s in secoes)
            self.status_var.set(f"modo={mode} | modelo={model} | {base} | "
                                f"contexto: {n} chars (~{total_tok} tokens)\n{detalhe}")
            self.append(
                "Contexto carregado. Pergunte algo sobre seus videos, letras, tags, trechos, "
                "roteiros ou ideias de mixagem.\n"
                "Exemplos do que da para pedir aqui no chat:\n"
                "  - \"Gere trechos de 10s do video X\" ou \"Crie trechos por capitulos do video Y\" "
                "(usa as ferramentas e cria em trechos/)\n"
                "  - \"Liste meus videos\", \"Leia meta/tags.json\", \"Valide os arquivos e "
                "sugira correcoes\" (o assistente le/grava o workspace; gravacao faz backup)\n"
                "  - \"Monte um mix triste de 30s\" (gera plano executavel; ou use Pedir mix)\n"
                "  - \"Roteiro .md de aventura com games e som agitado\" (texto por funcao narrativa)\n"
                "  - \"Sugira videos para baixar com o tempo de corte\" quando faltar fonte\n"
                "Botoes: Pedir mix (plano JSON), Roteiro .md, Roteiros salvos, Contextos (rede "
                "social) e seletor Rede. Em Config. IA deixe Modelo=auto para escolher modelos "
                "gratuitos primeiro. Com 'Modo artistico' marcado (padrao), em pedidos vagos a "
                "IA escolhe sozinha a melhor fonte/faixa e executa, em vez de perguntar.", "ia")
        except Exception as e:
            self.messages = None
            self.status_var.set(f"erro: {e}")

    def send(self):
        if self.pending or self.messages is None:
            return
        text = self.get_input_text()
        if not text:
            return
        self.clear_input()
        self._lembrar_prompt(text)
        self.append("voce: " + text, "user")
        self.messages.append({"role": "user", "content": text})
        self.pending = True
        self.pending_kind = "chat"
        self.btn.configure(state="disabled", text="Aguarde...")
        msgs = list(self.messages)

        # Pedidos de roteiro/mix ("crie um roteiro de 120 segundos...") geram o
        # plano JSON executavel em vez de so conversar; confirmacoes curtas
        # ("Pode criar" / "gera o mix") reaproveitam a ultima sugestao da conversa.
        pedido_roteiro = self.ai.pedido_de_roteiro(text)
        confirm = bool(re.search(
            r"\b(pode (criar|montar|gerar)|cri[ae] (o |esse )?mix|mont[ae] (o |esse )?mix|"
            r"ger[ae] (o |esse )?mix|execut[ae]|manda ver|faz (o |esse )?mix|bora)\b",
            text, re.I)) and bool(self.messages[1:-1])
        if pedido_roteiro or confirm:
            hist = list(self.messages[1:-1])
            rede = self._rede_key()
            if pedido_roteiro and re.search(
                    r"\.md\b|markdown|textual|por fun(?:c|ç)[aã]o|por funcao", text, re.I):
                self.pending_kind = "md"

                def work_md():
                    try:
                        self.q.put(("md", self.ai.gerar_roteiro_md(text, history=hist, rede=rede)))
                    except Exception as e:
                        self.q.put(("err", str(e)))

                threading.Thread(target=work_md, daemon=True).start()
                self.after(150, self._poll)
                return
            self.pending_kind = "plan"
            if pedido_roteiro:
                req = text
            else:
                req = ("Monte o roteiro executavel do mix combinando a ultima sugestao "
                       "da conversa com este pedido do usuario: " + text)

            def work_plan():
                try:
                    self.q.put(("plan", self.ai.plan_mix(req, history=hist, rede=rede)))
                except Exception as e:
                    self.q.put(("err", str(e)))

            threading.Thread(target=work_plan, daemon=True).start()
            self.after(150, self._poll)
            return

        artistico = bool(self.var_artistico.get())

        def work():
            try:
                from . import tools
                ws = getattr(self.app, "workspace", None)

                def executor(nome, args):
                    return tools.executar(nome, args, ws)

                self.q.put(("ok", self.ai.chat_agente(msgs, executor=executor,
                                                      modo_artistico=artistico,
                                                      rede=self._rede_key())))
            except Exception as e:
                self.q.put(("err", str(e)))

        threading.Thread(target=work, daemon=True).start()
        self.after(150, self._poll)

    def ask_mix(self):
        if self.pending or self.messages is None:
            return
        from tkinter import simpledialog
        req = simpledialog.askstring(
            "Mix pelo roteiro",
            "O que montar? (enter = usar a ultima sugestao da IA):", parent=self)
        if req is None:
            return
        req = req.strip() or "Monte o mix com a melhor ideia que voce acabou de sugerir (use os trechos e efeitos citados)."
        self._lembrar_prompt(req)
        self.append("voce (mix): " + req, "user")
        self.pending = True
        self.pending_kind = "plan"
        self.btn.configure(state="disabled", text="Aguarde...")
        hist = list(self.messages[1:])
        rede = self._rede_key()

        def work():
            try:
                self.q.put(("plan", self.ai.plan_mix(req, history=hist, rede=rede)))
            except Exception as e:
                self.q.put(("err", str(e)))

        threading.Thread(target=work, daemon=True).start()
        self.after(150, self._poll)

    def ask_roteiro_md(self):
        if self.pending or self.messages is None:
            return
        from tkinter import simpledialog
        req = simpledialog.askstring(
            "Roteiro (.md)",
            "Tema/objetivo dos trechos (ex.: trilhas de games por funcao narrativa):", parent=self)
        if req is None:
            return
        req = req.strip() or "Monte um roteiro por funcao narrativa usando as fontes locais."
        self._lembrar_prompt(req)
        self.append("voce (roteiro .md): " + req, "user")
        self.pending = True
        self.pending_kind = "md"
        self.btn.configure(state="disabled", text="Aguarde...")
        hist = list(self.messages[1:])
        rede = self._rede_key()

        def work():
            try:
                self.q.put(("md", self.ai.gerar_roteiro_md(req, history=hist, rede=rede)))
            except Exception as e:
                self.q.put(("err", str(e)))

        threading.Thread(target=work, daemon=True).start()
        self.after(150, self._poll)

    def open_historico(self):
        if self.app is not None:
            self.app.select_tab("roteiros")
        else:
            RoteirosPanel(self, on_generate=self._gerar_do_historico).pack(fill="both", expand=True)

    def _gerar_do_historico(self, plan):
        if self.pending:
            messagebox.showinfo("ShortsEdit", "Aguarde a tarefa atual terminar.")
            return
        from .ai import describe_plan
        desc = describe_plan(plan)
        if not messagebox.askyesno("ShortsEdit", "Gerar este mix agora?\n\n" + desc[:700]):
            return
        self.append("voce (historico): gerar roteiro " + str(plan.get("titulo") or ""), "user")
        self._start_mix(plan)

    def _start_mix(self, plan):
        if self.app is not None:
            self.app.select_tab("ia")
        self.pending = True
        self.pending_kind = "mix"
        self.btn.configure(state="disabled", text="Aguarde...")

        def work():
            try:
                from .editor import render_plan
                self.q.put(("mixdone", render_plan(plan)))
            except Exception as e:
                self.q.put(("err", str(e)))

        threading.Thread(target=work, daemon=True).start()
        self.after(150, self._poll)

    def _poll(self):
        try:
            kind, data = self.q.get_nowait()
        except queue.Empty:
            self.after(150, self._poll)
            return
        self.pending = False
        self.pending_kind, prev = None, self.pending_kind
        self.btn.configure(state="normal", text="Enviar")
        if kind == "ok":
            self.messages.append({"role": "assistant", "content": data})
            self.messages = self.ai.trim_history(self.messages)
            self.append("ia: " + data, "ia")
            if self.app is not None:
                try:
                    self.app.refresh_files()
                    self.app.refresh_roteiros()
                except Exception:
                    pass
        elif kind == "plan":
            desc = self.ai.describe_plan(data)
            self.append("ia (plano do mix):\n" + desc, "ia")
            if data.get("_roteiro"):
                self.append("roteiro salvo no historico: " + data["_roteiro"], "ia")
            if self.app is not None:
                self.app.refresh_roteiros()
            conflitos = data.get("conflitos") or []
            if conflitos:
                resp = messagebox.askyesnocancel(
                    "ShortsEdit",
                    "CONFLITO GRAVE de ambientacao:\n- " + "\n- ".join(conflitos)
                    + "\n\nSim = gerar mesmo assim\nNao = abrir Roteiros (editar/excluir)\n"
                      "Cancelar = parar")
                if resp is None:
                    return
                if resp is False:
                    self.open_historico()
                    return
                self._start_mix(data)
            elif messagebox.askyesno("ShortsEdit", "Gerar este mix agora?\n\n" + desc[:700]):
                self._start_mix(data)
        elif kind == "md":
            texto, caminho = data
            self.append("ia (roteiro .md):\n" + texto, "ia")
            self.append("roteiro .md salvo: " + caminho, "ia")
            if self.app is not None:
                self.app.refresh_roteiros()
        elif kind == "mixdone":
            self.append("ia: mix gerado -> " + data, "ia")
            if self.app is not None:
                try:
                    self.app.refresh_files()
                except Exception:
                    pass
        else:
            if kind == "err" and prev == "chat" and self.messages and self.messages[-1]["role"] == "user":
                self.messages.pop()
            self.append("erro: " + data, "err")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
