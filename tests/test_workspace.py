import json
import os
import sys
import tempfile
import time
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit.workspace import Workspace


class TestWorkspace(unittest.TestCase):
    def _fixture(self, td):
        os.makedirs(os.path.join(td, "meta", "youtube"))
        os.makedirs(os.path.join(td, "trechos", "Musica"))
        os.makedirs(os.path.join(td, "videos"))
        os.makedirs(os.path.join(td, "out"))
        for rel, txt in (
            ("meta/links.json", '{"ids": {}, "arquivos": {}}'),
            ("meta/tags.json", '{"a.mp4": ["#acao"]}'),
            ("trechos/Musica/01.json", '{"video": "videos/a.mp4", "start": 0, "end": 5}'),
            ("meta/youtube/a.jpg", "bin"),
            ("videos/a.mp4", "bin"),
            ("out/x.txt", "nao entra"),
            ("ai_config.json", '{"providers": {"x": {"api_key": "segredo"}}}'),
            ("meta/www.youtube.com_cookies.txt", "cookie secreto"),
        ):
            p = os.path.join(td, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as fp:
                fp.write(txt)

    def test_carrega_mantem_journal_backup_e_restaura(self):
        with tempfile.TemporaryDirectory() as td:
            self._fixture(td)
            ws = Workspace(td)
            self.assertEqual(ws.carregar(), 3)
            self.assertNotIn("ai_config.json", ws.arquivos)
            self.assertNotIn("meta/www.youtube.com_cookies.txt", ws.arquivos)
            self.assertNotIn("videos/a.mp4", ws.arquivos)
            self.assertNotIn("out/x.txt", ws.arquivos)
            self.assertIn("meta/links.json", ws.listar("meta/"))
            self.assertIn('"#acao"', ws.ler("meta/tags.json"))
            self.assertEqual(ws.buscar("#acao"), ["meta/tags.json"])

            ws.escrever("meta/tags.json", '{"a.mp4": ["#festejo"]}')
            with open(os.path.join(td, "meta", "tags.json"), encoding="utf-8") as fp:
                self.assertIn("#festejo", fp.read())
            self.assertTrue(ws.dirty)
            self.assertTrue(os.path.isfile(os.path.join(td, "meta", "workspace_journal.jsonl")))

            # edicao externa detectada na sincronizacao
            with open(os.path.join(td, "meta", "links.json"), "w", encoding="utf-8") as fp:
                fp.write('{"ids": {"x": {}}, "arquivos": {}}')
            self.assertTrue(ws.sincronizar())
            self.assertIn('"x"', ws.ler("meta/links.json"))
            self.assertEqual(ws.journal[-1]["acao"], "alterado")

            zip_path = ws.backup("teste")
            self.assertTrue(os.path.isfile(zip_path))
            with zipfile.ZipFile(zip_path) as zf:
                nomes = zf.namelist()
                self.assertIn("manifest.json", nomes)
                self.assertIn("meta/tags.json", nomes)
                self.assertFalse(any("cookie" in n for n in nomes))
                self.assertFalse(any("ai_config" in n for n in nomes))

            ws.escrever("meta/tags.json", '{"a.mp4": ["#triste"]}')
            ws.restaurar(zip_path)
            self.assertIn("#festejo", ws.ler("meta/tags.json"))

    def test_limite_de_backups(self):
        with tempfile.TemporaryDirectory() as td:
            self._fixture(td)
            ws = Workspace(td, max_backups=2)
            ws.carregar()
            for i in range(3):
                ws.backup(f"b{i}")
                time.sleep(0.01)
            self.assertEqual(len(ws.backups()), 2)


if __name__ == "__main__":
    unittest.main()
