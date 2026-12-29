import contextlib
import io
import json
import os
import queue
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .aleatorio import AVATAR, available_thumbs, make_placeholder_avatar, random_effect_cycle, random_recipe
from .editor import AUDIO_STYLES, PRESETS, TEXT_STYLES, probe_duration, render_clips
from .menu import (TRECHOS, VIDEO_EXTS, _natural_key, is_trecho_mp4, render_trecho_mp4, trecho_text,
                   trechos_for, video_title)
from .trechos import make_trechos, safe_name

OUT = os.path.join("out", "menu")

# tema "neon" (escuro azul/roxo com acentos magenta e ciano)
BG = "#120f2b"
PANEL = "#1a1640"
FIELD = "#0d0b22"
FG = "#ece9ff"
MUTED = "#9a93c9"
BORDER = "#3a3170"
ACCENT = "#e94fb5"
ACCENT_HOVER = "#ff6fc9"
ACCENT2 = "#38d6e8"
BTN = "#2a2358"
BTN_HOVER = "#3a3178"
SEL = "#4c3a8f"


def apply_theme(root):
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
    style.configure("TButton", background=BTN, foreground=FG, bordercolor="#4a3d8f", padding=(8, 5))
    style.map("TButton", background=[("active", BTN_HOVER)], foreground=[("disabled", MUTED)])
    style.configure("Accent.TButton", background=ACCENT, foreground=BG, font=("Segoe UI", 12, "bold"),
                    padding=(8, 8), borderwidth=0)
    style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", "#5a3f63")],
              foreground=[("disabled", "#2a2340")])
    style.configure("TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG,
                    selectbackground=SEL, selectforeground=FG)
    style.configure("TCombobox", fieldbackground=FIELD, background=PANEL, foreground=FG,
                    arrowcolor=ACCENT2, selectbackground=SEL, selectforeground=FG, bordercolor=BORDER)
    style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
              arrowcolor=[("active", ACCENT)])
    style.configure("TCheckbutton", background=PANEL, foreground=FG)
    style.map("TCheckbutton", background=[("active", PANEL)], indicatorcolor=[("selected", ACCENT)])
    style.configure("Vertical.TScrollbar", background=BTN, troughcolor=BG, bordercolor=BG,
                    arrowcolor=ACCENT2)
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
        out.append((g, f"TRECHO {os.path.basename(g)}" + (f"  |  {txt[:50]}" if txt else "")))
    return out


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        from . import paths
        self.paths = paths
        self.workdir = paths.init_workdir()
        self.title("ShortsEdit - editor de videos para status")
        self.geometry("1000x870")
        self.minsize(900, 780)
        self.q = queue.Queue()
        self.busy = False
        self._done = False
        self.configure(bg=BG)
        apply_theme(self)

        top = ttk.Frame(self, padding=10)
        top.pack(fill="both", expand=True)

        hdr = ttk.Frame(top)
        hdr.pack(fill="x")
        ttk.Label(hdr, text="ShortsEdit", style="Header.TLabel").pack(side="left")
        ttk.Label(hdr, text="  editor de videos para status", style="Sub.TLabel").pack(side="left", pady=(10, 0))
        ttk.Button(hdr, text="Assistente IA", command=self.open_ai).pack(side="right")
        ttk.Button(hdr, text="Config. IA", command=self.open_settings).pack(side="right", padx=(0, 6))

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
        self.files_lb = tk.Listbox(frm_files, height=8, selectmode="extended", activestyle="none",
                                   bg=FIELD, fg=FG, selectbackground=SEL, selectforeground=FG,
                                   highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT2,
                                   relief="flat", font=("Segoe UI", 10))
        sb = ttk.Scrollbar(frm_files, orient="vertical", command=self.files_lb.yview)
        self.files_lb.configure(yscrollcommand=sb.set)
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
        ttk.Button(frm_t, text="Criar trecho (mp4 com letra)", command=self.on_criar_trecho).pack(
            side="left", padx=(8, 0))

        mid = ttk.Frame(top)
        mid.pack(fill="both", expand=True, pady=(6, 0))

        frm_opt = ttk.LabelFrame(mid, text="3) Efeitos", padding=6)
        frm_opt.pack(side="left", fill="both", expand=True)

        self.var_mode = tk.StringVar(value="controlado")
        self.var_speed = tk.StringVar(value="0.8")
        self.var_split = tk.BooleanVar(value=False)
        self.var_color = tk.StringVar(value="vivido")
        self.var_zoom = tk.StringVar(value="nenhum")
        self.var_frame = tk.StringVar(value="nenhuma")
        self.var_style = tk.StringVar(value="padrao")
        self.var_texture = tk.StringVar(value="nenhuma")
        self.var_anim = tk.StringVar(value="fade")
        self.var_audio = tk.StringVar(value="original")
        self.var_cycle = tk.StringVar(value="nao")
        self.var_text = tk.StringVar(value="")
        self.var_thumb = tk.StringVar(value="nenhuma")
        self.var_avatar = tk.StringVar(value="")

        rows = [
            ("Modo", ttk.Combobox(frm_opt, textvariable=self.var_mode, values=("controlado", "aleatorio"),
                                    state="readonly", width=14)),
            ("Slow (0.5-2.0 / sem)", ttk.Entry(frm_opt, textvariable=self.var_speed, width=14)),
            ("Filtro de cor", ttk.Combobox(frm_opt, textvariable=self.var_color, values=("nenhum",) + tuple(PRESETS),
                                           state="readonly", width=14)),
            ("Zoom", ttk.Combobox(frm_opt, textvariable=self.var_zoom, values=("nenhum", "in", "pan"),
                                  state="readonly", width=14)),
            ("Moldura", ttk.Combobox(frm_opt, textvariable=self.var_frame, values=("nenhuma", "borda"),
                                     state="readonly", width=14)),
            ("Estilo do texto", ttk.Combobox(frm_opt, textvariable=self.var_style, values=TEXT_STYLES,
                                             state="readonly", width=14)),
            ("Textura", ttk.Combobox(frm_opt, textvariable=self.var_texture, values=("nenhuma", "grao", "luz"),
                                     state="readonly", width=14)),
            ("Animacao do texto", ttk.Combobox(frm_opt, textvariable=self.var_anim, values=("fade", "slide"),
                                               state="readonly", width=14)),
            ("Estilo de audio", ttk.Combobox(frm_opt, textvariable=self.var_audio,
                                             values=("original",) + tuple(AUDIO_STYLES), state="readonly", width=14)),
            ("Transicao de efeito", ttk.Combobox(frm_opt, textvariable=self.var_cycle,
                                                 values=("nao", "10", "15", "20"), state="readonly", width=14)),
            ("Texto", ttk.Entry(frm_opt, textvariable=self.var_text, width=20)),
            ("Thumb", ttk.Combobox(frm_opt, textvariable=self.var_thumb,
                                   values=("nenhuma",) + tuple(available_thumbs()), state="readonly", width=24)),
        ]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(frm_opt, text=label).grid(row=i, column=0, sticky="w", pady=2)
            widget.grid(row=i, column=1, sticky="w", padx=4)
        frm_av = ttk.Frame(frm_opt, style="Panel.TFrame")
        frm_av.grid(row=len(rows), column=0, columnspan=2, sticky="we", pady=2)
        ttk.Label(frm_av, text="Avatar").pack(side="left")
        ttk.Entry(frm_av, textvariable=self.var_avatar, width=26).pack(side="left", padx=4)
        ttk.Button(frm_av, text="...", width=3, command=self.pick_avatar).pack(side="left")
        ttk.Checkbutton(frm_opt, text="Split topo/baixo", variable=self.var_split).grid(
            row=len(rows) + 1, column=0, columnspan=2, sticky="w", pady=2)

        frm_yt = ttk.LabelFrame(mid, text="4) YouTube (link)", padding=6)
        frm_yt.pack(side="left", fill="y", padx=(6, 0))
        self.var_link = tk.StringVar(value="")
        ttk.Entry(frm_yt, textvariable=self.var_link, width=38).pack(anchor="w")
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
        self.log.pack(fill="both", expand=False)
        self.after(100, self.drain)

    def open_ai(self):
        if getattr(self, "_ai_win", None) is not None and self._ai_win.winfo_exists():
            self._ai_win.lift()
            return
        self._ai_win = AIWindow(self)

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
        p = filedialog.askopenfilename(filetypes=[("Imagem", "*.png *.jpg *.jpeg *.webp"), ("Todos", "*.*")])
        if p:
            self.var_avatar.set(p)

    def refresh_files(self):
        self.files_lb.delete(0, "end")
        self.entry_paths = []
        for path, label in collect_videos():
            self.entry_paths.append(path)
            self.files_lb.insert("end", label)

    def selected(self):
        return [self.entry_paths[i] for i in self.files_lb.curselection()]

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
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    fn()
            except Exception as e:
                self.log_line("ERRO: " + re.sub(r"\x1b\[[0-9;]*m", "", str(e)))
            finally:
                txt = buf.getvalue().strip()
                if txt:
                    self.log_line(txt)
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
            messagebox.showinfo("ShortsEdit", "Nenhum trecho com letra para este arquivo.\n"
                                               "Use 'Baixar letra + trechos' primeiro.")
            return
        dlg = tk.Toplevel(self)
        dlg.title("Criar trecho (mp4 com letra)")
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
            "color": self.var_color.get(), "zoom": self.var_zoom.get(), "frame": self.var_frame.get(),
            "style": self.var_style.get(), "texture": self.var_texture.get(),
            "anim": self.var_anim.get(), "audio": self.var_audio.get(),
            "cycle": self.var_cycle.get(), "text": self.var_text.get(),
            "thumb": self.var_thumb.get(), "avatar": self.var_avatar.get(),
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
            messagebox.showwarning("ShortsEdit", "Informe o link do YouTube.")
            return
        self._save_cookies_cfg()
        self.run_bg(lambda: self.do_lyrics(files[0], url))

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
                color=None if data["color"] == "nenhum" else data["color"],
                zoom=None if data["zoom"] == "nenhum" else data["zoom"],
                frame=None if data["frame"] == "nenhuma" else data["frame"],
                text_style=data["style"],
                texture=None if data["texture"] == "nenhuma" else data["texture"],
                text_anim=data["anim"],
                audio_style=None if data["audio"] == "original" else data["audio"],
                text=str(data["text"]).strip() or None,
                thumb=None if data["thumb"] == "nenhuma" else data["thumb"],
                avatar=str(data["avatar"]).strip() or None,
                fade=fade,
                cycle=random_effect_cycle() if cyc != "nao" else None,
                cycle_every=float(cyc) if cyc != "nao" else 15.0,
            )
            recipes = [(rec, "")]
        if len(clips) == 1:
            stem = os.path.splitext(os.path.basename(clips[0][0]))[0][:30].strip()
            base = f"{stem}_{clips[0][1]:g}-{clips[0][1] + clips[0][2]:g}"
        else:
            base = "mix_" + "_".join(f"{s:g}-{s + d:g}" for _, s, d in clips)
        for rec, suffix in recipes:
            out = os.path.join(OUT, base + suffix + ".mp4")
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

    def do_lyrics(self, src, url):
        from . import lyrics as lyr
        from .ytmeta import fetch as yt_fetch, save_record
        rec = yt_fetch(url)
        save_record(rec)
        dur = probe_duration(src)
        res = lyr.find_and_save(f"{rec.get('title') or ''} {rec.get('channel') or ''}".strip(), duration=dur)
        if not res:
            raise ValueError("letra nao encontrada")
        self.log_line(f"letra: {res['record'].get('artistName')} - {res['record'].get('trackName')}")
        if not res["lrc"]:
            raise ValueError("sem letra sincronizada para gerar trechos")
        ttl = video_title(src)
        folder_name = safe_name(ttl.split(" - ", 1)[-1])[:50].strip() if ttl else None
        folder, n = make_trechos(src, res["lrc"], offset=0.0, folder_name=folder_name)
        srt = lyr.write_srt(src, res["lrc"], offset=0.0)
        self.log_line(f"{n} trecho(s) -> {folder}; legenda: {srt}")


class SettingsDialog(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Configuracoes da IA")
        self.configure(bg=BG)
        self.transient(master)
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
        left.grid(row=2, column=0, rowspan=7, sticky="nsw", padx=(0, 10))
        self.lb = tk.Listbox(left, height=9, width=16, exportselection=False, bg=FIELD, fg=FG,
                             selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                             highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                             font=("Segoe UI", 10))
        self.lb.pack(fill="both", expand=True)
        self.lb.bind("<<ListboxSelect>>", self.on_select)
        pb = ttk.Frame(left, style="Panel.TFrame")
        pb.pack(fill="x", pady=(4, 0))
        ttk.Button(pb, text="+", width=3, command=self.add_provider).pack(side="left")
        ttk.Button(pb, text="-", width=3, command=self.rm_provider).pack(side="left", padx=4)

        ttk.Label(body, text="Provedor ativo").grid(row=2, column=1, sticky="w", pady=2)
        self.cb_active = ttk.Combobox(body, textvariable=self.var_active, state="readonly", width=20)
        self.cb_active.grid(row=2, column=2, sticky="w", padx=4)
        self.cb_active.bind("<<ComboboxSelected>>", lambda e: self.select_by_name(self.var_active.get()))
        row = 3
        for k, label in (("base_url", "URL base"), ("model", "Modelo"), ("api_key", "API key/token")):
            ttk.Label(body, text=label).grid(row=row, column=1, sticky="w", pady=2)
            ttk.Entry(body, textvariable=self.vars[k], width=54,
                      show="*" if k == "api_key" else "").grid(row=row, column=2, sticky="w", padx=4)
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
            var.set(self.providers[name].get(k, ""))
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
            models = self.ai.list_models(base)
        except Exception as e:
            self.status.set(f"erro: {e}")
            return
        if not models:
            self.status.set("servidor respondeu, mas sem modelos listados")
            return
        self.vars["model"].set(models[0])
        p["model"] = models[0]
        self.status.set(f"{len(models)} modelo(s) encontrado(s); usando: {os.path.basename(models[0])}")

    def test_provider(self):
        p = self._current()
        try:
            models = self.ai.list_models(p.get("base_url", ""))
        except Exception as e:
            self.status.set(f"erro: {e}")
            return
        self.status.set(f"ok: servidor respondeu com {len(models)} modelo(s)")

    def save(self):
        self.stash()
        active = self.var_active.get()
        if active not in self.providers:
            self.status.set("escolha um provedor ativo valido")
            return
        p = self.providers[active]
        if not p.get("base_url") or not p.get("model"):
            self.status.set("provedor ativo precisa de URL base e modelo")
            return
        if active != "local" and not p.get("api_key"):
            self.status.set(f"provedor ativo '{active}' precisa de API key/token")
            return
        cfg = {"mode": active, "providers": self.providers}
        with open(self.ai.CONFIG_PATH, "w", encoding="utf-8") as fp:
            json.dump(cfg, fp, ensure_ascii=False, indent=2)
        self.status.set(f"salvo em {self.ai.CONFIG_PATH} (ativo: {active})")
        win = getattr(self.app, "_ai_win", None)
        if win is not None and win.winfo_exists():
            win.reload()


class AIWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("ShortsEdit IA - assistente criativo")
        self.geometry("860x600")
        self.minsize(640, 420)
        self.configure(bg=BG)
        self.q = queue.Queue()
        self.pending = False
        self.pending_kind = None
        from . import ai
        self.ai = ai
        self.messages = None
        hdr = ttk.Frame(self, padding=10)
        hdr.pack(fill="x")
        ttk.Label(hdr, text="Assistente IA", style="Header.TLabel",
                  font=("Segoe UI", 15, "bold")).pack(side="left")
        ttk.Button(hdr, text="Recarregar contexto", command=self.reload).pack(side="right")
        ttk.Button(hdr, text="Pedir mix", style="Accent.TButton", command=self.ask_mix).pack(side="right", padx=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.status_var, style="Sub.TLabel").pack(anchor="w", padx=12)
        self.chat = tk.Text(self, state="disabled", wrap="word", bg=FIELD, fg=FG, insertbackground=FG,
                            selectbackground=SEL, selectforeground=FG, highlightthickness=1,
                            highlightbackground=BORDER, highlightcolor=ACCENT2, relief="flat",
                            font=("Segoe UI", 10), padx=8, pady=6)
        self.chat.tag_configure("user", foreground=ACCENT2, font=("Segoe UI", 10, "bold"))
        self.chat.tag_configure("ia", foreground=FG)
        self.chat.tag_configure("err", foreground="#ff7a7a")
        self.chat.pack(fill="both", expand=True, padx=10, pady=6)
        bar = ttk.Frame(self, padding=10)
        bar.pack(fill="x")
        self.entry = ttk.Entry(bar)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self.send())
        self.btn = ttk.Button(bar, text="Enviar", style="Accent.TButton", command=self.send)
        self.btn.pack(side="left", padx=(6, 0))
        self.reload()

    def append(self, text, tag):
        self.chat.configure(state="normal")
        self.chat.insert("end", text + "\n\n", tag)
        self.chat.see("end")
        self.chat.configure(state="disabled")

    def reload(self):
        try:
            mode, base, _, model = self.ai.active()
            self.messages = self.ai.new_messages()
            n = len(self.messages[0]["content"])
            self.status_var.set(f"modo={mode} | modelo={model} | {base} | contexto: {n} chars")
            self.append("Contexto carregado. Pergunte algo sobre seus videos, letras ou ideias de mixagem.", "ia")
        except Exception as e:
            self.messages = None
            self.status_var.set(f"erro: {e}")

    def send(self):
        if self.pending or self.messages is None:
            return
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        self.append("voce: " + text, "user")
        self.messages.append({"role": "user", "content": text})
        self.pending = True
        self.pending_kind = "chat"
        self.btn.configure(state="disabled")
        msgs = list(self.messages)

        # Short confirmations like "Pode criar" / "gera o mix" execute the plan
        # instead of just chatting another suggestion.
        confirm = bool(re.search(
            r"\b(pode (criar|montar|gerar)|cri[ae] (o |esse )?mix|mont[ae] (o |esse )?mix|"
            r"ger[ae] (o |esse )?mix|execut[ae]|manda ver|faz (o |esse )?mix|bora)\b",
            text, re.I)) and bool(self.messages[1:-1])
        if confirm:
            self.pending_kind = "plan"
            req = ("Monte o roteiro executavel do mix combinando a ultima sugestao "
                   "da conversa com este pedido do usuario: " + text)
            hist = list(self.messages[1:-1])

            def work_plan():
                try:
                    self.q.put(("plan", self.ai.plan_mix(req, history=hist)))
                except Exception as e:
                    self.q.put(("err", str(e)))

            threading.Thread(target=work_plan, daemon=True).start()
            self.after(150, self._poll)
            return

        def work():
            try:
                self.q.put(("ok", self.ai.chat(msgs)))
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
        self.append("voce (mix): " + req, "user")
        self.pending = True
        self.pending_kind = "plan"
        self.btn.configure(state="disabled")
        hist = list(self.messages[1:])

        def work():
            try:
                self.q.put(("plan", self.ai.plan_mix(req, history=hist)))
            except Exception as e:
                self.q.put(("err", str(e)))

        threading.Thread(target=work, daemon=True).start()
        self.after(150, self._poll)

    def _start_mix(self, plan):
        self.pending = True
        self.pending_kind = "mix"
        self.btn.configure(state="disabled")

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
        self.btn.configure(state="normal")
        if kind == "ok":
            self.messages.append({"role": "assistant", "content": data})
            self.messages = self.ai.trim_history(self.messages)
            self.append("ia: " + data, "ia")
        elif kind == "plan":
            desc = self.ai.describe_plan(data)
            self.append("ia (plano do mix):\n" + desc, "ia")
            if messagebox.askyesno("ShortsEdit", "Gerar este mix agora?\n\n" + desc[:700]):
                self._start_mix(data)
        elif kind == "mixdone":
            self.append("ia: mix gerado -> " + data, "ia")
        else:
            if kind == "err" and prev == "chat" and self.messages and self.messages[-1]["role"] == "user":
                self.messages.pop()
            self.append("erro: " + data, "err")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
