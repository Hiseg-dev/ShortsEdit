import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortsedit import ai, tools, trechos
from shortsedit.workspace import Workspace


class TestTools(unittest.TestCase):
    def _fixture(self, td):
        os.makedirs(os.path.join(td, "videos"))
        os.makedirs(os.path.join(td, "meta", "youtube"))
        os.makedirs(os.path.join(td, "trechos", "T"))
        os.makedirs(os.path.join(td, "meta", "roteiros"))
        open(os.path.join(td, "videos", "Game.mp4"), "w").close()
        with open(os.path.join(td, "meta", "tags.json"), "w", encoding="utf-8") as fp:
            json.dump({"Game.mp4": ["#acao"]}, fp)
        with open(os.path.join(td, "meta", "youtube", "x.json"), "w", encoding="utf-8") as fp:
            json.dump({"id": "x", "title": "Video X"}, fp)
        with open(os.path.join(td, "trechos", "T", "bad.json"), "w", encoding="utf-8") as fp:
            fp.write('{"video": "videos/nope.mp4", "start": 5, "end": 5}')

    def test_executar_ler_escrever_validar_e_trechos(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            orig = trechos.probe_duration
            trechos.probe_duration = lambda p: 20.0
            try:
                self._fixture(td)
                ws = Workspace(".")
                ws.carregar()
                self.assertIn("meta/tags.json", tools.executar("workspace_listar", {}, ws))
                self.assertIn("#acao", tools.executar("workspace_ler",
                                                      {"caminho": "meta/tags.json"}, ws))
                self.assertEqual(tools.executar("workspace_buscar", {"termo": "#acao"}, ws)[0]["caminho"],
                                 "meta/tags.json")
                probs = tools.executar("workspace_validar", {}, ws)
                self.assertTrue(any("fim <= inicio" in p for p in probs))
                self.assertTrue(any("nao existe" in p for p in probs))
                self.assertTrue(tools.executar("workspace_escrever", {
                    "caminho": "meta/novo.json", "conteudo": '{"ok": true}'}, ws).startswith("OK"))
                self.assertTrue(os.path.isfile("meta/novo.json"))
                self.assertIn("meta/novo.json", ws.listar())
                vids = tools.executar("listar_videos", {}, ws)
                self.assertEqual(vids[0]["arquivo"].replace("\\", "/"), "videos/Game.mp4")
                res = tools.executar("gerar_trechos_lote", {
                    "video": "Game.mp4", "modo": "tempo", "duracao": 5, "passo": 5}, ws)
                self.assertEqual(res["trechos"], 4)
                self.assertTrue(os.path.isdir(res["pasta"]))
                self.assertIn("aviso", res)
                self.assertTrue(any(p.startswith("trechos/") and p.endswith(".json")
                                    for p in ws.sincronizar() or ws.listar("trechos/")))
                from shortsedit import menu
                orig_render = menu.render_trecho_mp4
                menu.render_trecho_mp4 = lambda group: "trechos/Game/001TRC_fake.mp4"
                try:
                    res2 = tools.executar("gerar_trechos_lote", {
                        "video": "Game.mp4", "modo": "manual", "faixas": [[0, 5, "corte"]],
                        "renderizar": True}, ws)
                    self.assertEqual(res2.get("renderizados"), 1)
                    self.assertEqual(res2.get("mp4"), ["001TRC_fake.mp4"])
                finally:
                    menu.render_trecho_mp4 = orig_render
            finally:
                trechos.probe_duration = orig
                os.chdir(old)

    def test_chat_agente_chama_ferramenta_e_responde(self):
        orig = ai.chat
        respostas = iter([
            'Vou ver os arquivos.\n```json\n{"ferramenta": "workspace_listar", "args": {}}\n```',
            "Pronto, listei os arquivos.",
        ])
        chamadas = []

        def fake(msgs, cfg=None, timeout=180):
            return next(respostas)

        ai.chat = fake
        try:
            def executor(nome, args):
                chamadas.append((nome, args))
                return ["meta/tags.json"]

            out = ai.chat_agente([{"role": "system", "content": "sys"},
                                  {"role": "user", "content": "liste"}],
                                 cfg={"mode": "x"}, executor=executor, timeout=5)
            self.assertEqual(out, "Pronto, listei os arquivos.")
            self.assertEqual(chamadas, [("workspace_listar", {})])
        finally:
            ai.chat = orig

    def test_chat_agente_modo_artistico_no_prompt(self):
        orig = ai.chat
        visto = {}

        def fake(msgs, cfg=None, timeout=180):
            visto["sys"] = msgs[0]["content"]
            return "ok"

        ai.chat = fake
        try:
            ai.chat_agente([{"role": "system", "content": "base"},
                            {"role": "user", "content": "oi"}],
                           cfg={"mode": "x"}, executor=lambda n, a: "", modo_artistico=True)
            self.assertIn("MODO ARTISTICO", visto["sys"])
            ai.chat_agente([{"role": "system", "content": "base"},
                            {"role": "user", "content": "oi"}],
                           cfg={"mode": "x"}, executor=lambda n, a: "", modo_artistico=False)
            self.assertNotIn("MODO ARTISTICO", visto["sys"])
        finally:
            ai.chat = orig

    def test_chat_agente_insiste_em_gerar_trechos(self):
        orig = ai.chat
        respostas = iter([
            "Sugestao sem chamar ferramenta.",
            '```json\n{"ferramenta": "gerar_trechos_lote", '
            '"args": {"video": "Game.mp4", "modo": "tempo"}}\n```',
            "Trechos gerados.",
        ])
        chamadas = []

        def fake(msgs, cfg=None, timeout=180):
            return next(respostas)

        ai.chat = fake
        try:
            def executor(nome, args):
                chamadas.append((nome, args))
                return {"trechos": 2}

            out = ai.chat_agente([{"role": "system", "content": "sys"},
                                  {"role": "user", "content": "Crie um trecho de Rap bem apelativo"}],
                                 cfg={"mode": "x"}, executor=executor, timeout=5)
            self.assertEqual(out, "Trechos gerados.")
            self.assertEqual(chamadas[0][0], "gerar_trechos_lote")
        finally:
            ai.chat = orig


if __name__ == "__main__":
    unittest.main()
