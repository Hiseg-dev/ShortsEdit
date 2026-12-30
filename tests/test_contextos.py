import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import ai, contextos


class TestContextosRede(unittest.TestCase):
    def test_redes_e_ambientacoes_padrao(self):
        self.assertEqual(set(contextos.REDES),
                         {"youtube", "instagram", "kwai", "tiktok", "x", "facebook"})
        dados = contextos.carregar(os.path.join(tempfile.gettempdir(), "nao_existe_ctx.json"))
        for rede in contextos.REDES:
            amb = contextos.ambientacoes(rede, dados)
            self.assertGreaterEqual(len(amb), 1)
            self.assertIn("ambientacoes", contextos.resumo(rede, dados))

    def test_salvar_e_mudar_varias_ambientacoes_por_contexto(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                dados = contextos.carregar()
                dados["redes"]["instagram"] = ["#romantico", "#festejo", "#latino"]
                dados["ativa"] = "instagram"
                contextos.salvar(dados)
                lido = contextos.carregar()
                self.assertEqual(contextos.ambientacoes("instagram", lido),
                                 ["#romantico", "#festejo", "#latino"])
                self.assertEqual(contextos.rede_ativa(), "instagram")
                self.assertEqual(contextos.set_rede_ativa("tiktok"), "tiktok")
                self.assertEqual(contextos.set_rede_ativa("invalida"), "livre")
            finally:
                os.chdir(old)

    def test_plan_mix_usa_contexto_sem_bloquear(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs("meta")
                dados = contextos.carregar()
                dados["redes"]["instagram"] = ["#romantico", "#festejo"]
                contextos.salvar(dados)
                capturado = {}
                orig = ai.chat

                def fake_chat(msgs, *a, **k):
                    capturado["content"] = msgs[0]["content"]
                    return json.dumps({"titulo": "Teste", "ambientacao": ["#romantico"],
                                       "clipes": [{"fonte": "videos/x.mp4",
                                                   "inicio": 0, "fim": 5}]})

                ai.chat = fake_chat
                try:
                    plan = ai.plan_mix("mix romantico", cfg={}, rede="instagram")
                finally:
                    ai.chat = orig
                self.assertIn("Instagram", capturado["content"])
                self.assertIn("#festejo", capturado["content"])
                self.assertIn("nao bloqueante", capturado["content"])
                self.assertEqual(plan["titulo"], "Teste")
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
