import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import editor


class TestAjusteRoteiro(unittest.TestCase):
    def _plano(self, n, ini=0.0, fim=5.0):
        return {"titulo": "Amor", "ambientacao": ["#romantico"],
                "clipes": [{"fonte": f"videos/musica{i}.mp4", "inicio": ini, "fim": fim}
                           for i in range(n)]}

    def test_romantico_clipes_mais_longos_e_menos_cortes(self):
        plan = self._plano(6)
        editor.ajustar_plano_por_contexto(plan, "quero um roteiro romantico sobre amor")
        self.assertEqual(len(plan["clipes"]), 4)
        duracoes = [c["fim"] - c["inicio"] for c in plan["clipes"]]
        self.assertTrue(all(5.0 <= d <= 15.0 for d in duracoes), duracoes)
        self.assertGreater(len(set(duracoes)), 1)  # duracoes variadas

    def test_encaixe_nas_frases_da_letra(self):
        frases = [(0.0, 3.0), (3.0, 6.0), (6.0, 10.0), (10.0, 14.0), (14.0, 19.0)]
        ini, fim = editor._encaixar_com_frases(0.5, 5.0, 30.0, frases, 5.0, 15.0, 9.0)
        self.assertEqual(ini, 0.0)
        self.assertEqual(fim, 10.0)  # comeca no verso 0 e termina no fim do verso 6-10s (mensagem completa)
        self.assertTrue(5.0 <= fim - ini <= 15.0)
        # janela ja alinhada aos versos e dentro da faixa fica igual
        self.assertEqual(editor._encaixar_com_frases(3.0, 10.0, 30.0, frases, 5.0, 15.0, 9.0),
                         (3.0, 10.0))
        # sem frases nao encaixa
        self.assertIsNone(editor._encaixar_com_frases(0, 5, 30, [], 5, 15, 9))

    def test_duracoes_das_frases_por_lrc(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs(os.path.join("meta", "lyrics"))
                os.makedirs(os.path.join("trechos", "amor"))
                os.makedirs("videos")
                open(os.path.join("videos", "amor.mp4"), "w").close()
                lrc = os.path.join("meta", "lyrics", "amor.lrc")
                with open(lrc, "w", encoding="utf-8") as fp:
                    fp.write("[00:01.00]verso 1\n[00:04.00]verso 2\n[00:08.00]verso 3\n[00:13.00]verso 4\n")
                with open(os.path.join("trechos", "amor", "01.json"), "w", encoding="utf-8") as fp:
                    json.dump({"video": "videos/amor.mp4", "lrc": lrc, "start": 1, "end": 4,
                               "text": "verso 1"}, fp)
                frases = editor._frases_da_fonte(os.path.join("videos", "amor.mp4"))
                self.assertEqual(frases[0], (1.0, 4.0))
                self.assertGreaterEqual(len(frases), 4)
            finally:
                os.chdir(old)

    def test_agitado_clipes_curtos(self):
        plan = {"titulo": "Festa", "ambientacao": ["#festejo"],
                "clipes": [{"fonte": f"videos/m{i}.mp4", "inicio": 0, "fim": 9} for i in range(3)]}
        editor.ajustar_plano_por_contexto(plan, "mix agitado de festejo")
        for c in plan["clipes"]:
            self.assertLessEqual(c["fim"] - c["inicio"], 6.0)

    def test_duracao_pedida(self):
        self.assertEqual(editor.duracao_pedida("Crie um roteiro de 120 segundos usando elas"), 120.0)
        self.assertEqual(editor.duracao_pedida("faz um video de 2 minutos"), 120.0)
        self.assertEqual(editor.duracao_pedida("roteiro 1:30"), 90.0)
        self.assertIsNone(editor.duracao_pedida("quero um roteiro romantico"))

    def test_duracao_total_pedida_mantem_clipes_suficientes(self):
        plan = {"titulo": "Amor", "ambientacao": ["#romantico"],
                "clipes": [{"fonte": f"videos/m{i}.mp4", "inicio": 0, "fim": 5} for i in range(10)]}
        editor.ajustar_plano_por_contexto(plan, "Crie um roteiro de 120 segundos usando elas")
        self.assertGreaterEqual(len(plan["clipes"]), 8)  # nao corta para 4: precisa da duracao pedida
        total = sum(c["fim"] - c["inicio"] for c in plan["clipes"])
        self.assertGreaterEqual(total, 119.0)
        self.assertLessEqual(total, 150.5)
        for c in plan["clipes"]:
            self.assertTrue(5.0 <= c["fim"] - c["inicio"] <= 15.0)

    def test_nao_mexe_em_clipe_ja_bom(self):
        plan = {"titulo": "Amor", "ambientacao": ["#romantico"],
                "clipes": [{"fonte": "videos/a.mp4", "inicio": 0, "fim": 9},
                           {"fonte": "videos/b.mp4", "inicio": 10, "fim": 19}]}
        editor.ajustar_plano_por_contexto(plan, "romantico")
        self.assertEqual(plan["clipes"][0]["fim"] - plan["clipes"][0]["inicio"], 9)
        self.assertEqual(plan["clipes"][1]["inicio"], 10)


if __name__ == "__main__":
    unittest.main()
