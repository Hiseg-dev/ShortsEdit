import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import links, naming


class TestNaming(unittest.TestCase):
    def test_proximo_nome_sequencial_por_tipo(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                os.makedirs("videos")
                open(os.path.join("videos", "001ENT_A_20260101.mp4"), "w").close()
                open(os.path.join("videos", "004ENT_B_20260101.mp4"), "w").close()
                open(os.path.join("videos", "009TRC_C_20260101.mp4"), "w").close()
                p = naming.proximo_nome("ENT", "Meu Video: teste/1", "videos", ".mp4",
                                        data="20261230", raiz="videos")
                self.assertEqual(os.path.basename(p), "005ENT_Meu Video_ teste_1_20261230.mp4")
                p2 = naming.proximo_nome("TRC", "trecho", "videos", ".mp4",
                                         data="20261230", raiz="videos")
                self.assertEqual(os.path.basename(p2), "010TRC_trecho_20261230.mp4")
                p3 = naming.proximo_nome("OUT", "Mix", "videos", ".mp4",
                                         data="20261230", raiz="videos")
                self.assertEqual(os.path.basename(p3), "001OUT_Mix_20261230.mp4")
                with self.assertRaises(ValueError):
                    naming.proximo_nome("XXX", "a", "videos")
            finally:
                os.chdir(old)

    def test_links_reconhece_nome_novo(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                os.makedirs("meta")
                links.salvar({"ids": {"Yoa6i9rEXkk": {
                    "url": "https://www.youtube.com/watch?v=Yoa6i9rEXkk", "id": "Yoa6i9rEXkk",
                    "title": "Titulo", "channel": "Canal", "salvo_em": "2026-12-30 10:00:00"}},
                    "arquivos": {"001ENT_Titulo_20261230.mp4": {
                        "url": "https://www.youtube.com/watch?v=Yoa6i9rEXkk", "id": "Yoa6i9rEXkk",
                        "title": "Titulo", "channel": "Canal", "salvo_em": "2026-12-30 10:00:00",
                        "arquivo": "001ENT_Titulo_20261230.mp4"}}})
                self.assertEqual(links.id_do_arquivo("videos/001ENT_Titulo_20261230.mp4"),
                                 "Yoa6i9rEXkk")
                # nome antigo continua funcionando
                self.assertEqual(links.id_do_arquivo("videos/Yoa6i9rEXkk.mp4"), "Yoa6i9rEXkk")
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
