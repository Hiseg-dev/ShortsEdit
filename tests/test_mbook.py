import json
import os
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import mbook


class TestMBook(unittest.TestCase):
    def test_dividir_texto(self):
        texto = ("Primeira frase bem comprida para ocupar espaco suficiente na primeira cena do roteiro. "
                 "Segunda frase tambem longa que deve continuar ou ir para a proxima cena do livro! "
                 "Terceira pergunta com varios detalhes interessantes para o ouvinte acompanhar?\n\n"
                 "Quarto paragrafo com mais texto para garantir a divisao em mais de uma cena do videobook.")
        cenas = mbook.dividir_texto(texto, alvo_s=5)
        self.assertGreaterEqual(len(cenas), 2)
        self.assertIn("Primeira frase", cenas[0])
        self.assertIn("Quarto paragrafo", cenas[-1])

    def test_criar_projeto_com_tts_mockado(self):
        old = os.getcwd()
        orig = mbook.tts_salvar

        def fake_tts(texto, wav_path, voz=None, rate=0):
            os.makedirs(os.path.dirname(wav_path), exist_ok=True)
            with wave.open(wav_path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(8000)
                w.writeframes(b"\x00\x00" * 4000)  # 0.5s
            return wav_path

        orig_edge = mbook.tts_edge_salvar
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            mbook.tts_salvar = fake_tts
            mbook.tts_edge_salvar = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sem edge"))
            try:
                proj, dados = mbook.criar_projeto(
                    "Meu Livro", ["Cena um.", "Cena dois."], fundo_padrao="videos/broll.mp4",
                    volume_fundo=15, duracao_alvo_s=1.0)
                self.assertTrue(os.path.isfile(os.path.join(proj, "roteiro.json")))
                self.assertTrue(os.path.isfile(os.path.join(proj, "roteiro.md")))
                self.assertTrue(os.path.isfile(os.path.join(proj, "render_final.py")))
                self.assertEqual(len(dados["cenas"]), 2)
                self.assertEqual(dados["cenas"][0]["volume_fundo"], 15.0)
                self.assertEqual(dados["cenas"][1]["fundo"], "videos/broll.mp4")
                self.assertAlmostEqual(dados["cenas"][0]["fim"], 0.5, places=1)
                self.assertAlmostEqual(dados["duracao_total_s"], 1.0, places=1)
                for c in dados["cenas"]:
                    self.assertTrue(os.path.isfile(c["audio"]))
                with open(os.path.join(proj, "roteiro.json"), encoding="utf-8") as fp:
                    self.assertEqual(json.load(fp)["titulo"], "Meu Livro")
            finally:
                mbook.tts_salvar = orig
                mbook.tts_edge_salvar = orig_edge
                os.chdir(old)


    def test_legendas_cues(self):
        cues = mbook._cues_legenda("Primeira frase do livro. Segunda frase bem maior para testar "
                                   "a quebra de legenda em pedacos.", 10.0, max_chars=40)
        self.assertGreaterEqual(len(cues), 2)
        self.assertEqual(cues[0][0], 0.0)
        self.assertAlmostEqual(cues[-1][1], 10.0, places=1)
        self.assertTrue(all(e > s for s, e, _ in cues))

    def test_marca_info_texto(self):
        dados = {"livro": "O Estrangeiro", "titulo": "x", "voz": "pt-BR-BrendaNeural",
                 "volume_fundo": 20}
        cena = {"fundo": "videos/003ENT_Minecraft - Sweden_20261230.mp4",
                "fundo2": "videos/019ENT_Song of Storms - Zelda_20261230.mp4"}
        txt = mbook._marca_info_texto(dados, cena)
        self.assertIn("O Estrangeiro", txt)
        self.assertIn("Brenda", txt)
        self.assertIn("Minecraft - Sweden", txt)
        self.assertIn("Song of Storms", txt)

    def test_outro_config_e_png(self):
        cfg = mbook._outro_config("O Estrangeiro", {"duracao_s": 20}, 5, 290)
        self.assertEqual(cfg["duracao_s"], 15.0)
        textos = " ".join(l["texto"] for l in cfg["linhas"])
        self.assertIn("O Estrangeiro", textos)
        self.assertIn("ShortsEdit", textos)
        self.assertIn("proximo video", textos)
        self.assertEqual(mbook._outro_config("X", False, 1, 10), {})
        s1 = mbook._outro_config("X", {"parte": 1, "total_partes": 5}, 2, 40)
        t1 = " ".join(l["texto"] for l in s1["linhas"])
        self.assertIn("Parte 1 de 5", t1)
        self.assertIn("Continua na Parte 2", t1)
        s5 = mbook._outro_config("X", {"parte": 5, "total_partes": 5}, 2, 40)
        t5 = " ".join(l["texto"] for l in s5["linhas"])
        self.assertNotIn("Continua na Parte", t5)
        self.assertIn("Fim", t5)
        f = mbook._outro_config("X", {"tipo_encerramento": "fechamento"}, 2, 40)
        tf = " ".join(l["texto"] for l in f["linhas"])
        self.assertNotIn("Continue no proximo", tf)
        self.assertIn("Fim", tf)
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "cred.png")
            _, h = mbook.make_outro_credits_png(p, cfg["linhas"])
            self.assertTrue(os.path.isfile(p))
            self.assertGreater(h, 300)

    def test_pdf_registrar_conceito_sem_arquivo(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                item = mbook.pdf_registrar("A Metamorfose - Kafka",
                                           titulo="A Metamorfose", tags="#existencialismo",
                                           rotulos="livro, videobook",
                                           premissa="Gregor vira inseto", trilhas="Chopin")
                self.assertEqual(item["arquivo"], "A Metamorfose - Kafka.pdf")
                lista = mbook.pdf_listar(rotulo="livro")
                self.assertEqual(len(lista), 1)
                self.assertFalse(lista[0]["disponivel"])
                self.assertEqual(lista[0]["premissa"], "Gregor vira inseto")
                self.assertEqual(mbook.pdf_listar(busca="kafka")[0]["titulo"], "A Metamorfose")
            finally:
                os.chdir(old)

    def test_pdf_baixar_url(self):
        import io
        old = os.getcwd()
        orig = mbook.urllib.request.urlopen

        class Resp:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=0):
            return Resp(b"%PDF-1.7 conteudo falso")

        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            mbook.urllib.request.urlopen = fake
            try:
                mbook.pdf_registrar("A Metamorfose - Kafka", tags="#classico",
                                    rotulos="livro", url="https://exemplo/A-METAMORFOSE.pdf")
                item = mbook.pdf_baixar("https://exemplo/A-METAMORFOSE.pdf")
                self.assertEqual(item["arquivo"], "A Metamorfose - Kafka.pdf")
                self.assertTrue(os.path.isfile(os.path.join("mbook", "pdf",
                                                            "A Metamorfose - Kafka.pdf")))
                self.assertEqual(item["url"], "https://exemplo/A-METAMORFOSE.pdf")
                self.assertTrue(mbook.pdf_listar(rotulo="livro")[0]["disponivel"])
            finally:
                mbook.urllib.request.urlopen = orig
                os.chdir(old)

    def test_pdf_catalogo_tags_rotulos(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                src = os.path.join(td, "livro.pdf")
                with open(src, "wb") as fp:
                    fp.write(b"%PDF-1.4 fake")
                item = mbook.pdf_adicionar(src, titulo="Livro Teste",
                                           tags="#Acao, #Historia", rotulos="Fonte, Roteiro")
                self.assertTrue(os.path.isfile(os.path.join("mbook", "pdf", "livro.pdf")))
                self.assertEqual(item["tags"], ["#acao", "#historia"])
                self.assertEqual(item["rotulos"], ["fonte", "roteiro"])
                mbook.pdf_rotular("livro.pdf", tags="#Romantico", rotulos="capitulo")
                it = mbook.pdf_listar(tag="#romantico", rotulo="capitulo")[0]
                self.assertIn("#historia", it["tags"])
                self.assertIn("roteiro", it["rotulos"])
                self.assertEqual(len(mbook.pdf_listar(busca="teste")), 1)
                mbook.pdf_rotular("Livro Teste", tags="#novo", rotulos="x", substituir=True)
                it2 = mbook.pdf_listar(tag="#novo")[0]
                self.assertEqual(it2["tags"], ["#novo"])
                self.assertEqual(it2["rotulos"], ["x"])
                self.assertTrue(os.path.isfile(os.path.join("mbook", "pdf", "catalogo.json")))
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
