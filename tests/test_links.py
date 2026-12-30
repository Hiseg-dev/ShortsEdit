import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import links


class TestLinksMeta(unittest.TestCase):
    def test_registrar_e_obter_por_arquivo_e_id(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                links.registrar_rec(
                    {"id": "QaXhVryxVBk", "url": "https://www.youtube.com/watch?v=QaXhVryxVBk",
                     "title": "KAROL G - BICHOTA", "channel": "KAROL G"},
                    arquivo="videos/QaXhVryxVBk.mp4")
                self.assertTrue(os.path.isfile(links.LINKS_PATH))
                info = links.obter("videos/QaXhVryxVBk.mp4")
                self.assertEqual(info["url"], "https://www.youtube.com/watch?v=QaXhVryxVBk")
                # clipe baixado do mesmo video acha pela id no prefixo do nome
                info_clip = links.obter("videos/QaXhVryxVBk_0-10.mp4")
                self.assertEqual(info_clip["title"], "KAROL G - BICHOTA")
                self.assertEqual(links.url_para("videos/nao_existe.mp4"), None)
            finally:
                os.chdir(old)

    def test_sincronizar_dos_metadados(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs(os.path.join("meta", "youtube"))
                os.makedirs("videos")
                with open(os.path.join("meta", "youtube", "ssdPQTJyqgM.json"), "w", encoding="utf-8") as fp:
                    json.dump({"id": "ssdPQTJyqgM",
                               "url": "https://www.youtube.com/watch?v=ssdPQTJyqgM",
                               "title": "Los Gemelos De Sinaloa - AMOR", "channel": "x"}, fp)
                open(os.path.join("videos", "ssdPQTJyqgM.mp4"), "w").close()
                data = links.sincronizar_dos_metadados()
                self.assertIn("ssdPQTJyqgM", data["ids"])
                self.assertIn("ssdPQTJyqgM.mp4", data["arquivos"])
                self.assertEqual(links.obter("videos/ssdPQTJyqgM.mp4")["title"],
                                 "Los Gemelos De Sinaloa - AMOR")
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
