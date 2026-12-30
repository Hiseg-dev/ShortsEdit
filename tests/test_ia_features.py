import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import ai, roteiros, tags


class TestTagsIA(unittest.TestCase):
    def test_pedido_de_roteiro(self):
        self.assertTrue(ai.pedido_de_roteiro("Crie um roteiro de 120 segundos usando elas"))
        self.assertTrue(ai.pedido_de_roteiro("monte um mix romantico"))
        self.assertTrue(ai.pedido_de_roteiro("/mix festa"))
        self.assertTrue(ai.pedido_de_roteiro("gere o video com essas frases"))
        self.assertFalse(ai.pedido_de_roteiro("o que e um roteiro?"))
        self.assertFalse(ai.pedido_de_roteiro("quais musicas tenho?"))
        self.assertFalse(ai.pedido_de_roteiro("me sugira ideias de mixagem"))

    def test_tags_para_e_conflitos(self):
        dados = {"Musica X.mp4": ["#sensual", "#festejo"], "Romantica.mp4": ["#romantico"]}
        self.assertEqual(tags.tags_para("videos/Musica X.mp4", dados), ["#sensual", "#festejo"])
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs("meta")
                tags.salvar(dados)
                plan = {"ambientacao": ["#romantico"], "clipes": [
                    {"fonte": "videos/Musica X.mp4", "inicio": 0, "fim": 2},
                    {"fonte": "videos/Romantica.mp4", "inicio": 0, "fim": 2},
                ]}
                problemas = tags.conflitos_do_plano(plan, "quero um roteiro romantico")
                self.assertEqual(len(problemas), 1)
                self.assertIn("Musica X.mp4", problemas[0])
            finally:
                os.chdir(old)
        self.assertEqual(tags.detectar_pedido("mix romantico para o dia dos namorados"), {"romantico"})

    def test_autotags_por_titulo(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                p = "Gata Only sensual.mp4"
                open(p, "w").close()
                auto = tags.autotags(p)
                self.assertIn("#sensual", auto)
            finally:
                os.chdir(old)

    def test_rotulos_contexto_regional(self):
        regioes = ("latino", "brasileiro", "europeu", "estadunidense", "asiatico",
                   "africano", "internacional", "misto")
        for r in regioes:
            canon, variacoes = tags.GRUPOS[r]
            self.assertTrue(canon.startswith("#"))
            self.assertGreaterEqual(len(variacoes), 2)
            self.assertEqual(tags.grupos_da_tag(canon), {r})
            self.assertIn(r, tags.detectar_pedido("quero um roteiro " + r))
        self.assertIn("brasileiro", tags.detectar_pedido("mix com musica brasileira"))
        self.assertIn("asiatico", tags.detectar_pedido("ritmo asiatico"))
        self.assertIn("misto", tags.detectar_pedido("estilo misto com duas culturas"))
        self.assertEqual(tags.detectar_pedido("internacional"), {"internacional"})

    def test_plan_mix_nao_aborta_conflito_grave(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs("meta")
                tags.salvar({"Romantica.mp4": ["#romantico"]})
                ruim = json.dumps({"titulo": "Alegre", "ambientacao": ["#alegre"],
                                   "clipes": [{"fonte": "Romantica.mp4", "inicio": 0, "fim": 2}]})
                respostas = iter([ruim, ruim])
                orig = ai.chat
                ai.chat = lambda *a, **k: next(respostas)
                try:
                    plan = ai.plan_mix("mix alegre", cfg={})
                finally:
                    ai.chat = orig
                self.assertTrue(plan.get("conflitos"))
                self.assertTrue(os.path.isfile(plan.get("_roteiro")))
                self.assertIn("CONFLITO GRAVE", ai.describe_plan(plan))
            finally:
                os.chdir(old)

    def test_tags_funcao_narrativa_e_trecho(self):
        for r in ("abertura", "comedia", "transicao", "acao", "emocional", "encerramento"):
            canon, variacoes = tags.GRUPOS[r]
            self.assertTrue(canon.startswith("#"))
            self.assertGreaterEqual(len(variacoes), 2)
            self.assertEqual(tags.grupos_da_tag(canon), {r})
            self.assertIn(r, tags.detectar_pedido("trecho de " + r))
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs("meta")
                tags.salvar({"Musica/01_0005.mp4": ["#comedia", "#abertura"]})
                self.assertEqual(tags.tags_para("trechos/Musica/01_0005.mp4"),
                                 ["#comedia", "#abertura"])
                self.assertEqual(tags.tags_para("trechos/Outra/01_0005.mp4"), [])
            finally:
                os.chdir(old)

    def test_sources_listing_inclui_descricao(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs(os.path.join("videos"))
                os.makedirs(os.path.join("meta", "youtube"))
                open(os.path.join("videos", "Df4yeG0Nsn6.mp4"), "w").close()
                with open(os.path.join("meta", "youtube", "Df4yeG0Nsn6.json"), "w",
                          encoding="utf-8") as fp:
                    json.dump({"title": "Video by gianks",
                               "description": "Overworld - Super Mario Bros. 2"}, fp)
                texto = ai.sources_listing()
                self.assertIn("Super Mario Bros. 2", texto)
            finally:
                os.chdir(old)

    def test_roteiro_md_salva_e_lista(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                path = roteiros.salvar_md("# Abertura\n- Game.mp4 0-5s", titulo="Roteiro Games")
                self.assertTrue(path.endswith(".md"))
                itens = roteiros.listar()
                self.assertEqual(itens[0]["tipo"], "md")
                self.assertEqual(itens[0]["titulo"], "Abertura")
                capturado = {}
                orig = ai.chat

                def fake(msgs, *a, **k):
                    capturado["content"] = msgs[0]["content"]
                    return "# Roteiro Musical\n## Abertura\n- video.mp4 0-5s"

                ai.chat = fake
                try:
                    texto, caminho = ai.gerar_roteiro_md("trilhas de games por funcao narrativa", cfg={})
                finally:
                    ai.chat = orig
                self.assertIn("funcao narrativa", capturado["content"])
                self.assertTrue(os.path.isfile(caminho))
                self.assertIn("Abertura", texto)
                self.assertEqual(len(roteiros.listar()), 2)
            finally:
                os.chdir(old)

    def test_roteiros_salvar_listar_carregar(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                path = roteiros.salvar_plano(
                    {"titulo": "Amor", "clipes": [{"fonte": "a.mp4", "inicio": 0, "fim": 2}],
                     "_roteiro": "ignorar"}, "pedido de teste")
                self.assertTrue(os.path.isfile(path))
                lista = roteiros.listar()
                self.assertEqual(len(lista), 1)
                self.assertEqual(lista[0]["titulo"], "Amor")
                self.assertEqual(lista[0]["n_clipes"], 1)
                plano = roteiros.carregar(path)
                self.assertEqual(plano["titulo"], "Amor")
                self.assertNotIn("_roteiro", plano)
            finally:
                os.chdir(old)

    def test_plan_mix_corrige_conflito_de_ambientacao(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                os.makedirs("meta")
                tags.salvar({"Sensual.mp4": ["#sensual"], "Amor.mp4": ["#romantico"]})
                ruim = json.dumps({"titulo": "x", "ambientacao": ["#romantico"],
                                   "clipes": [{"fonte": "Sensual.mp4", "inicio": 0, "fim": 2}]})
                bom = json.dumps({"titulo": "Amor", "ambientacao": ["#romantico"],
                                  "clipes": [{"fonte": "Amor.mp4", "inicio": 0, "fim": 2}]})
                respostas = iter([ruim, bom])
                orig = ai.chat
                ai.chat = lambda *a, **k: next(respostas)
                try:
                    plan = ai.plan_mix("roteiro romantico", cfg={})
                finally:
                    ai.chat = orig
                self.assertEqual(plan["titulo"], "Amor")
                self.assertTrue(os.path.isfile(plan["_roteiro"]))
                self.assertEqual(len(roteiros.listar()), 1)
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
