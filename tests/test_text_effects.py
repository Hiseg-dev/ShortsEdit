import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import editor


class TestTextEffects(unittest.TestCase):
    def test_sugerir_por_contexto(self):
        sug = editor.sugerir_efeito_texto("festejo agitado", tem_letra=True)
        self.assertEqual(sug["text_orient"], "diagonal")
        self.assertEqual(sug["text_anim"], "rolar")
        self.assertIn(sug["text_pos"], ("topo", "topo_esq", "topo_dir", "base_esq", "base_dir"))
        rom = editor.sugerir_efeito_texto("romantico", tem_letra=False)
        self.assertEqual((rom["text_orient"], rom["text_anim"]), ("horizontal", "surgir"))
        triste = editor.sugerir_efeito_texto("triste", tem_letra=True)
        self.assertEqual(triste["text_anim"], "descer")
        com_letra = editor.sugerir_efeito_texto("", tem_letra=True)
        self.assertEqual(com_letra["text_pos"], "topo")
        self.assertEqual(com_letra["text_anim"], "surgir")

    def test_resolver_auto(self):
        rec = {"text_pos": "auto", "text_orient": "auto", "text_anim": "auto"}
        editor.resolver_texto_efeito(rec, "triste", tem_letra=True)
        self.assertEqual(rec["text_anim"], "descer")
        # valores explicitos sao preservados
        rec2 = {"text_pos": "base_dir", "text_orient": "vertical", "text_anim": "subir",
                "text_style": "neon", "text_font": "comic", "text_color": "verde"}
        editor.resolver_texto_efeito(rec2, "festejo", tem_letra=True)
        self.assertEqual(rec2, {"text_pos": "base_dir", "text_orient": "vertical", "text_anim": "subir",
                                "text_style": "neon", "text_font": "comic", "text_color": "verde"})

    def test_fonte_e_cor_por_contexto(self):
        rom = editor.sugerir_efeito_texto("romantico")
        self.assertEqual(rom["text_font"], "segoe_script")
        self.assertEqual(rom["text_color"], "rosa")
        festa = editor.sugerir_efeito_texto("festejo agitado")
        self.assertEqual(festa["text_font"], "impact")
        self.assertEqual(festa["text_color"], "amarelo")
        self.assertEqual(festa["text_style"], "contorno")
        triste = editor.sugerir_efeito_texto("triste")
        self.assertEqual((triste["text_font"], triste["text_color"]), ("georgia", "azul"))
        rec = {"text_style": "auto", "text_font": "auto", "text_color": "auto"}
        editor.resolver_texto_efeito(rec, "romantico")
        self.assertEqual((rec["text_style"], rec["text_font"], rec["text_color"]),
                         ("brilho", "segoe_script", "rosa"))

    def test_cores_por_ambiente_com_variacoes(self):
        for mood in ("alegre", "triste", "romantico", "agitado"):
            cores = editor.MOOD_COLORS[mood]
            self.assertGreaterEqual(len(cores), 2)
            self.assertEqual(len(set(cores)), len(cores))
            for c in cores:
                self.assertIn(c, editor.PRESETS)
                self.assertTrue(editor.PRESETS[c])
        self.assertEqual(editor.detectar_mood_visual("alegre"), "alegre")
        self.assertEqual(editor.detectar_mood_visual("triste"), "triste")
        self.assertEqual(editor.detectar_mood_visual("romantico"), "romantico")
        self.assertEqual(editor.detectar_mood_visual("agitado dancante"), "agitado")
        self.assertEqual(editor.sugerir_cor("romantico", 0), "romantico_rosa")
        self.assertEqual(editor.sugerir_cor("romantico", 1), "romantico_sonho")
        self.assertEqual(editor.sugerir_cor("romantico", 2), "romantico_rosa")
        self.assertEqual(editor.sugerir_cor(""), "vivido")
        rec = {"color": "auto"}
        editor.resolver_texto_efeito(rec, "triste", variacao=1)
        self.assertEqual(rec["color"], "triste_melancolico")
        rec2 = {"color": "mono"}
        editor.resolver_texto_efeito(rec2, "romantico")
        self.assertEqual(rec2["color"], "mono")

    def test_render_plan_aplica_cor_e_avatar_do_ambiente(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                os.makedirs("videos")
                open(os.path.join("videos", "Game.mp4"), "w").close()
                captured = {}
                orig_probe, orig_render = editor.probe_duration, editor.render_clips

                def fake_render(clips, out, **kw):
                    if kw.get("color"):
                        captured.update(kw)
                    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
                    open(out, "w").close()

                editor.probe_duration = lambda p: 10.0
                editor.render_clips = fake_render
                try:
                    plan = {"titulo": "mix agitado", "ambientacao": ["#agitado"], "clipes": [
                        {"fonte": "videos/Game.mp4", "inicio": 0, "fim": 5,
                         "efeitos": {"color": "alegre_festa"}}]}
                    editor.render_plan(plan, out=os.path.join(td, "out.mp4"))
                finally:
                    editor.probe_duration, editor.render_clips = orig_probe, orig_render
                self.assertIn(captured.get("color"), editor.MOOD_COLORS["agitado"])
                self.assertTrue(captured.get("avatar"))
                self.assertTrue(os.path.isfile(captured["avatar"]))
            finally:
                os.chdir(old)

    def test_texto_null_nao_e_renderizado(self):
        self.assertIsNone(editor._limpar_texto("null"))
        self.assertIsNone(editor._limpar_texto(None))
        self.assertIsNone(editor._limpar_texto(""))
        self.assertEqual(editor._limpar_texto(" Ola "), "Ola")
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                os.makedirs("videos")
                open(os.path.join("videos", "Game.mp4"), "w").close()
                captured = {}
                orig_probe, orig_render = editor.probe_duration, editor.render_clips

                def fake_render(clips, out, **kw):
                    if "avatar" in kw:
                        captured.update(kw)
                    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
                    open(out, "w").close()

                editor.probe_duration = lambda p: 10.0
                editor.render_clips = fake_render
                try:
                    plan = {"titulo": "Teste", "ambientacao": ["#romantico"], "clipes": [
                        {"fonte": "videos/Game.mp4", "inicio": 0, "fim": 5, "texto": "null"}]}
                    editor.render_plan(plan, out=os.path.join(td, "out.mp4"))
                finally:
                    editor.probe_duration, editor.render_clips = orig_probe, orig_render
                self.assertIsNone(captured.get("text"))
            finally:
                os.chdir(old)

    def test_filtros_cartas(self):
        linhas, t_ab = editor._cards_filters(0, 10.0, 1.0)
        texto = "\n".join(linhas)
        self.assertGreater(t_ab, 1.0)
        self.assertIn("split=3", texto)
        self.assertIn("crop=640:1080:1280:0", texto)
        self.assertIn("cardk20", texto)
        self.assertIn("pow(1-clip", texto)
        self.assertIn("cardsT0", texto)
        self.assertEqual(editor._norm_plan_value("cards", "sim"), True)
        self.assertEqual(editor._norm_plan_value("cards", "nao"), False)

    def test_render_plan_usa_fundo_broll(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            os.makedirs("videos")
            open(os.path.join("videos", "rap.mp4"), "w").close()
            open(os.path.join("videos", "broll.mp4"), "w").close()
            orig_probe, orig_render, orig_comp = (editor.probe_duration,
                                                  editor.render_clips, editor._compor_fundo)
            comp, render = {}, {}

            def fake_comp(src, start, length, fundo, fundo_ini, out):
                comp.update(src=src, start=start, length=length, fundo=fundo,
                            fundo_ini=fundo_ini)
                open(out, "w").close()
                return out

            def fake_render(clips, out, **kw):
                if kw.get("text") == "Cena":
                    render["clips"] = clips
                open(out, "w").close()

            editor.probe_duration = lambda p: 10.0
            editor.render_clips = fake_render
            editor._compor_fundo = fake_comp
            try:
                plan = {"titulo": "x", "ambientacao": ["#fundo"], "clipes": [
                    {"fonte": "videos/rap.mp4", "inicio": 0, "fim": 5, "texto": "Cena",
                     "fundo": "videos/broll.mp4", "fundo_inicio": 2}]}
                editor.render_plan(plan, out=os.path.join(td, "out.mp4"))
                self.assertEqual(comp.get("fundo"), "videos/broll.mp4")
                self.assertEqual(comp.get("fundo_ini"), 2)
                self.assertEqual(comp.get("length"), 5.0)
                self.assertNotEqual(render["clips"][0][0], "videos/rap.mp4")
            finally:
                editor.probe_duration, editor.render_clips, editor._compor_fundo = (
                    orig_probe, orig_render, orig_comp)
                os.chdir(old)

    def test_marca_dagua_png(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "wm.png")
            editor.make_watermark_png(p, "@meucanal")
            self.assertTrue(os.path.isfile(p))
            self.assertGreater(os.path.getsize(p), 500)
            self.assertEqual(editor._norm_plan_value("watermark", "@meucanal"), "@meucanal")
            self.assertIsNone(editor._norm_plan_value("watermark", "nenhum"))
            self.assertEqual(editor._norm_plan_value("watermark", "Meu Canal"), "Meu Canal")

    def test_avatares_emoji(self):
        with tempfile.TemporaryDirectory() as td:
            paths = editor.ensure_emoji_avatars(td)
            self.assertGreaterEqual(len(paths), 4)
            for p in paths.values():
                self.assertTrue(os.path.isfile(p))
                self.assertGreater(os.path.getsize(p), 1000)

    def test_estilos_fontes_cores_geram_imagem(self):
        with tempfile.TemporaryDirectory() as td:
            for style in ("padrao", "sombra", "neon", "caixa", "contorno", "brilho"):
                for color in ("rosa", "azul", "amarelo"):
                    p = os.path.join(td, f"{style}_{color}.png")
                    editor.make_text_png(p, "Mensagem", style=style, color=color,
                                         font="impact", width=540, height=400, size=48, y_center=200)
                    self.assertGreater(os.path.getsize(p), 500)
            with self.assertRaises(ValueError):
                editor.make_text_png(os.path.join(td, "x.png"), "x", color="inexistente")
            with self.assertRaises(ValueError):
                editor.make_text_png(os.path.join(td, "y.png"), "x", font="inexistente")

    def test_geometria_e_orientacoes(self):
        x, y = editor.text_overlay_xy("topo_esq", 300, 100)
        self.assertTrue(50 <= x <= 1080 - 300 - 50 and 50 <= y <= 1920 - 100 - 50)
        x2, y2 = editor.text_overlay_xy("base", 2000, 100)  # texto maior que a tela fica dentro da margem
        self.assertEqual(x2, 50)
        with tempfile.TemporaryDirectory() as td:
            horiz = editor.make_text_overlay_png(os.path.join(td, "h.png"), "Texto teste", orientation="horizontal")
            vert = editor.make_text_overlay_png(os.path.join(td, "v.png"), "Texto teste", orientation="vertical")
            diag = editor.make_text_overlay_png(os.path.join(td, "d.png"), "Texto teste", orientation="diagonal")
            self.assertGreater(horiz[0], horiz[1])
            self.assertGreater(vert[1], vert[0])
            self.assertNotEqual(diag, horiz)
            with self.assertRaises(ValueError):
                editor.make_text_overlay_png(os.path.join(td, "x.png"), "x", orientation="torto")


if __name__ == "__main__":
    unittest.main()
