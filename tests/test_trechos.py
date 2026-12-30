import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import trechos


class TestTrechosLote(unittest.TestCase):
    def _ler(self, folder):
        out = []
        for f in sorted(os.listdir(folder)):
            if f.endswith(".json"):
                with open(os.path.join(folder, f), encoding="utf-8") as fp:
                    out.append(json.load(fp))
        return out

    def test_tempo_fixo(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            orig = trechos.probe_duration
            trechos.probe_duration = lambda p: 20.0
            try:
                video = os.path.join("videos", "Game.mp4")
                os.makedirs("videos")
                open(video, "w").close()
                folder, n = trechos.make_trechos_tempo(video, dur=8, passo=8, inicio=0)
                self.assertEqual(n, 3)
                recs = self._ler(folder)
                self.assertEqual([(r["start"], r["end"]) for r in recs],
                                 [(0.0, 8.0), (8.0, 16.0), (16.0, 20.0)])
                self.assertTrue(all(r["origem"] == "tempo" and r["text"] == "" for r in recs))
                self.assertTrue(all(os.path.basename(r["lrc"]) == "" for r in recs))
                self.assertTrue(any(f.startswith("tempo_") for f in os.listdir(folder)))
            finally:
                trechos.probe_duration = orig
                os.chdir(old)

    def test_por_cenas(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            orig_dur, orig_cenas = trechos.probe_duration, trechos.detectar_cenas
            trechos.probe_duration = lambda p: 20.0
            trechos.detectar_cenas = lambda video, limiar=0.35, duracao=None: [5.0, 12.0, 18.5]
            try:
                video = os.path.join("videos", "Game.mp4")
                os.makedirs("videos")
                open(video, "w").close()
                folder, n = trechos.make_trechos_tempo(video, dur=8, usar_cenas=True)
                self.assertEqual(n, 4)
                recs = self._ler(folder)
                self.assertTrue(all(r["origem"] == "cena" for r in recs))
                self.assertEqual(recs[0]["start"], 0.0)
                self.assertEqual(recs[0]["end"], 5.0)
                self.assertEqual(recs[-1]["end"], 20.0)
            finally:
                trechos.probe_duration, trechos.detectar_cenas = orig_dur, orig_cenas
                os.chdir(old)

    def test_pasta_pelo_titulo(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            orig = trechos.probe_duration
            trechos.probe_duration = lambda p: 10.0
            try:
                os.makedirs("videos")
                os.makedirs(os.path.join("meta", "youtube"))
                video = os.path.join("videos", "QaXhVryxVBk.mp4")
                open(video, "w").close()
                with open(os.path.join("meta", "youtube", "QaXhVryxVBk.json"), "w",
                          encoding="utf-8") as fp:
                    json.dump({"title": "KAROL G - BICHOTA (Official Video)"}, fp)
                self.assertEqual(trechos.titulo_curto(video), "BICHOTA _Official Video_")
                folder, n = trechos.make_trechos_tempo(video, dur=5, passo=5)
                self.assertEqual(os.path.basename(folder), trechos.titulo_curto(video))
                self.assertEqual(n, 2)
            finally:
                trechos.probe_duration = orig
                os.chdir(old)

    def test_manual(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            orig = trechos.probe_duration
            trechos.probe_duration = lambda p: 20.0
            try:
                video = os.path.join("videos", "Game.mp4")
                os.makedirs("videos")
                open(video, "w").close()
                folder, n = trechos.make_trechos_manual(
                    video, [(0, 3, "Abertura"), (10, 14, "Acao"), (15, 15.2, "curta")])
                self.assertEqual(n, 2)
                recs = self._ler(folder)
                self.assertEqual([r["text"] for r in recs], ["Abertura", "Acao"])
                self.assertTrue(all(r["origem"] == "manual" for r in recs))
            finally:
                trechos.probe_duration = orig
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
