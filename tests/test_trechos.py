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

    def test_capitulos_da_descricao(self):
        desc = ("AS MELHORES MUSICAS DE ROCK NO PIANO\n"
                "0:00 - Metallica - Nothing Else Matters\n"
                "06:15 - Roxette - Listen To Your Heart\n"
                "1:03:16 - System of a Down - Chop Suey\n")
        caps = trechos.parse_capitulos(desc)
        self.assertEqual(caps, [(0.0, "Metallica - Nothing Else Matters"),
                                (375.0, "Roxette - Listen To Your Heart"),
                                (3796.0, "System of a Down - Chop Suey")])
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            orig = trechos.probe_duration
            trechos.probe_duration = lambda p: 20.0
            try:
                os.makedirs("videos")
                os.makedirs(os.path.join("meta", "youtube"))
                video = os.path.join("videos", "abc123.mp4")
                open(video, "w").close()
                with open(os.path.join("meta", "youtube", "abc123.json"), "w",
                          encoding="utf-8") as fp:
                    json.dump({"title": "Rock Piano", "description":
                               "0:00 - Musica A\n0:05 - Musica B\n0:20 - Curta"}, fp)
                folder, n = trechos.make_trechos_capitulos(video)
                self.assertEqual(n, 2)
                recs = self._ler(folder)
                self.assertEqual([(r["start"], r["end"], r["text"]) for r in recs],
                                 [(0.0, 5.0, "Musica A"), (5.0, 20.0, "Musica B")])
                self.assertTrue(all(r["origem"] == "capitulo" for r in recs))
                self.assertTrue(any(f.startswith("capitulo_") for f in os.listdir(folder)))
            finally:
                trechos.probe_duration = orig
                os.chdir(old)

    def test_capitulos_com_duracao_maxima(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            orig = trechos.probe_duration
            trechos.probe_duration = lambda p: 20.0
            try:
                os.makedirs("videos")
                video = os.path.join("videos", "Game.mp4")
                open(video, "w").close()
                folder, n = trechos.make_trechos_capitulos(
                    video, [(0.0, "A"), (5.0, "B")], duracao_max=3.0)
                self.assertEqual(n, 2)
                recs = self._ler(folder)
                self.assertEqual([(r["start"], r["end"], r["text"]) for r in recs],
                                 [(0.0, 3.0, "A"), (5.0, 8.0, "B")])
            finally:
                trechos.probe_duration = orig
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
