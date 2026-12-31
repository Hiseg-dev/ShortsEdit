import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import links, migrar, trechos


class TestMigrarNomes(unittest.TestCase):
    def test_migra_video_meta_links_tags_trechos(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                os.makedirs("videos")
                os.makedirs(os.path.join("meta", "youtube"))
                os.makedirs(os.path.join("trechos", "Musica"))
                os.makedirs(os.path.join("meta", "roteiros"))
                video = os.path.join("videos", "ABC12345678.mp4")
                open(video, "wb").close()
                open(os.path.join("videos", "ABC12345678.srt"), "w").close()
                data = time.strftime("%Y%m%d", time.localtime(os.path.getmtime(video)))
                old_meta = os.path.join("meta", "youtube", "ABC12345678.json")
                old_thumb = os.path.join("meta", "youtube", "ABC12345678.jpg")
                with open(old_meta, "w", encoding="utf-8") as fp:
                    json.dump({"id": "ABC12345678", "title": "Meu Video", "channel": "Canal",
                               "duration_s": 10, "thumbnail": old_thumb}, fp)
                open(old_thumb, "wb").write(b"jpg")
                links.salvar({
                    "ids": {"ABC12345678": {"url": "https://www.youtube.com/watch?v=ABC12345678",
                                            "id": "ABC12345678", "title": "Meu Video",
                                            "channel": "Canal", "salvo_em": "2026-12-30 10:00:00"}},
                    "arquivos": {"ABC12345678.mp4": {
                        "url": "https://www.youtube.com/watch?v=ABC12345678", "id": "ABC12345678",
                        "title": "Meu Video", "channel": "Canal", "salvo_em": "2026-12-30 10:00:00",
                        "arquivo": "ABC12345678.mp4"}}})
                with open(os.path.join("meta", "tags.json"), "w", encoding="utf-8") as fp:
                    json.dump({"ABC12345678.mp4": ["#acao"]}, fp)
                with open(os.path.join("trechos", "Musica", "01.json"), "w", encoding="utf-8") as fp:
                    json.dump({"video": "videos/ABC12345678.mp4", "start": 0, "end": 5,
                               "text": "oi"}, fp)
                with open(os.path.join("meta", "roteiros", "r.json"), "w", encoding="utf-8") as fp:
                    json.dump({"plano": {"clipes": [{"fonte": "videos/ABC12345678.mp4"}]}}, fp)
                with open(os.path.join("meta", "thumbs_map.json"), "w", encoding="utf-8") as fp:
                    json.dump({"old_out.mp4": old_thumb}, fp)

                res = migrar.migrar_nomes(backup=False)
                self.assertEqual(res["videos"], 1)
                novos = [f for f in os.listdir("videos") if f.lower().endswith(".mp4")]
                self.assertEqual(len(novos), 1)
                novo = novos[0]
                self.assertEqual(novo, f"001ENT_Meu Video_{data}.mp4")
                self.assertFalse(os.path.exists(video))
                self.assertTrue(os.path.isfile(os.path.splitext(os.path.join("videos", novo))[0] + ".srt"))
                new_stem = os.path.splitext(novo)[0]
                self.assertTrue(os.path.isfile(os.path.join("meta", "youtube", new_stem + ".json")))
                self.assertTrue(os.path.isfile(os.path.join("meta", "youtube", new_stem + ".jpg")))
                self.assertFalse(os.path.exists(old_meta))
                self.assertFalse(os.path.exists(old_thumb))
                self.assertEqual(links.id_do_arquivo("videos/" + novo), "ABC12345678")
                self.assertEqual(links.meta_do_video("videos/" + novo),
                                 os.path.join("meta", "youtube", new_stem + ".json"))
                self.assertEqual(trechos.video_title("videos/" + novo), "Meu Video")
                lk = links.carregar()
                self.assertIn(novo, lk["arquivos"])
                self.assertNotIn("ABC12345678.mp4", lk["arquivos"])
                with open(os.path.join("meta", "tags.json"), encoding="utf-8") as fp:
                    self.assertIn(novo, json.load(fp))
                with open(os.path.join("trechos", "Musica", "01.json"), encoding="utf-8") as fp:
                    self.assertEqual(json.load(fp)["video"], "videos/" + novo)
                with open(os.path.join("meta", "roteiros", "r.json"), encoding="utf-8") as fp:
                    self.assertEqual(json.load(fp)["plano"]["clipes"][0]["fonte"], "videos/" + novo)
                with open(os.path.join("meta", "thumbs_map.json"), encoding="utf-8") as fp:
                    tm = json.load(fp)
                    self.assertTrue(os.path.basename(tm["old_out.mp4"]).startswith(new_stem))
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
