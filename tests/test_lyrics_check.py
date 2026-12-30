import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import lyrics


class TestConferirTitulo(unittest.TestCase):
    def test_titulos_batem(self):
        self.assertTrue(lyrics.titulos_batem(
            "KAROL G - Provenza (Official Video)", "KAROL G - Provenza (Official Video)"))
        self.assertTrue(lyrics.titulos_batem(
            "Bad Bunny ft. Bomba Estéreo - Ojitos Lindos (Video Oficial) | Un Veran",
            "Bad Bunny - Ojitos Lindos (Video Oficial)"))
        self.assertFalse(lyrics.titulos_batem(
            "KAROL G - Provenza (Official Video)",
            "Bad Bunny ft. Bomba Estéreo - Ojitos Lindos"))

    def test_youtube_id(self):
        self.assertEqual(lyrics.youtube_id("https://www.youtube.com/watch?v=ca48oMV59LU&list=X"),
                         "ca48oMV59LU")
        self.assertEqual(lyrics.youtube_id("https://youtu.be/TK8M7zsYAFE"), "TK8M7zsYAFE")

    def test_conferir_titulo_por_metadados_e_id(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs(os.path.join("meta", "youtube"))
                with open(os.path.join("meta", "youtube", "TK8M7zsYAFE.json"), "w", encoding="utf-8") as fp:
                    json.dump({"id": "TK8M7zsYAFE", "title": "Brray - Corazon Roto pt.3"}, fp)
                ok, motivo = lyrics.conferir_titulo(
                    "videos/TK8M7zsYAFE.mp4", "Brray - Corazon Roto pt.3 (Video Oficial)")
                self.assertTrue(ok, motivo)
                ok, motivo = lyrics.conferir_titulo(
                    "videos/TK8M7zsYAFE.mp4", "Bad Bunny - Ojitos Lindos")
                self.assertFalse(ok)
                self.assertIn("nao bate", motivo)
                ok, _ = lyrics.conferir_titulo(
                    "videos/TK8M7zsYAFE.mp4", "qualquer titulo", "TK8M7zsYAFE")
                self.assertTrue(ok)
                ok, _ = lyrics.conferir_titulo(
                    "videos/KAROL G - Provenza (Official Video).mp4",
                    "KAROL G - Provenza (Official Video)")
                self.assertTrue(ok)
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
