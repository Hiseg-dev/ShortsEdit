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
        self.assertFalse(ai.pedido_de_roteiro(
            "Vamos gerar dois trechos de Rap para criar um video bem apelativo"))
        self.assertTrue(ai.pedido_de_roteiro("gere um mix usando os trechos de rap"))
        self.assertFalse(ai.pedido_de_roteiro(
            "crie um roteiro de ~5 minutos para videobook sobre O Estrangeiro; "
            "depois use mbook_criar com fundo videos/broll.mp4"))
        self.assertFalse(ai.pedido_de_roteiro("crie um videobook de 5 min sobre Kafka"))
        self.assertFalse(ai.pedido_de_roteiro("quais musicas tenho?"))
        self.assertFalse(ai.pedido_de_roteiro("me sugira ideias de mixagem"))

    def test_chat_402_ajusta_max_tokens(self):
        import io
        import urllib.error
        orig = ai.urllib.request.urlopen
        chamadas = []

        class Resp:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=0):
            body = json.loads(req.data.decode("utf-8"))
            chamadas.append(body.get("max_tokens"))
            if len(chamadas) == 1:
                msg = '{"error":{"message":"You requested up to 4096 tokens, but can only afford 2048."}}'
                raise urllib.error.HTTPError(req.full_url, 402, "erro", {},
                                             io.BytesIO(msg.encode("utf-8")))
            return Resp(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode("utf-8"))

        ai.urllib.request.urlopen = fake
        try:
            cfg = {"mode": "openrouter", "providers": {
                "openrouter": {"base_url": "http://x/v1", "api_key": "k", "model": "m"}}}
            out = ai.chat([{"role": "user", "content": "oi"}], cfg=cfg, timeout=5)
            self.assertEqual(out, "ok")
            self.assertEqual(chamadas, [4096, 2048])
        finally:
            ai.urllib.request.urlopen = orig

    def test_modelo_automatico(self):
        from shortsedit import ai
        self.assertEqual(ai.escolher_modelo_auto(
            ["text-embedding-3-small", "gpt-4o-mini", "gpt-4o"]), "gpt-4o-mini")
        self.assertEqual(ai.escolher_modelo_auto(
            ["openai/gpt-4o-mini", "meta-llama/llama-3.3-70b-instruct:free",
             "deepseek/deepseek-chat-v3:free"]), "deepseek/deepseek-chat-v3:free")
        orig = ai.list_models
        ai._AUTO_MODEL_CACHE.clear()
        ai._AUTO_CANDIDATOS_CACHE.clear()
        ai.list_models = lambda base, api_key=None, timeout=6: ["m1", "deepseek-chat"]
        try:
            self.assertEqual(ai.resolver_modelo("http://x", "k", "auto"), "deepseek-chat")
            self.assertEqual(ai.resolver_modelo("http://x", "k", "meu-modelo"), "meu-modelo")
        finally:
            ai.list_models = orig
            ai._AUTO_MODEL_CACHE.clear()
            ai._AUTO_CANDIDATOS_CACHE.clear()

    def test_chat_conteudo_nulo_usa_reasoning(self):
        import io
        orig = ai.urllib.request.urlopen

        class Resp:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=0):
            return Resp(json.dumps({"choices": [{"message": {
                "content": None, "reasoning_content": "texto alternativo"}}]}).encode("utf-8"))

        ai.urllib.request.urlopen = fake
        try:
            cfg = {"mode": "openrouter", "providers": {
                "openrouter": {"base_url": "http://x/v1", "api_key": "k", "model": "m"}}}
            out = ai.chat([{"role": "user", "content": "oi"}], cfg=cfg, timeout=5)
            self.assertEqual(out, "texto alternativo")
        finally:
            ai.urllib.request.urlopen = orig

    def test_chat_429_cai_para_local(self):
        import io
        import urllib.error
        orig_url, orig_list = ai.urllib.request.urlopen, ai.list_models
        ai._AUTO_MODEL_CACHE.clear()
        ai._AUTO_CANDIDATOS_CACHE.clear()
        ai.list_models = lambda base, api_key=None, timeout=6: ["deepseek/deepseek-v3:free"]
        urls = []

        class Resp:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=0):
            urls.append(req.full_url)
            if "openrouter" in req.full_url:
                raise urllib.error.HTTPError(req.full_url, 429, "limit", {},
                                             io.BytesIO(b'{"error":{"message":"rate limited"}}'))
            return Resp(json.dumps({"choices": [{"message": {"content": "local ok"}}]}).encode("utf-8"))

        ai.urllib.request.urlopen = fake
        try:
            cfg = {"mode": "openrouter", "providers": {
                "openrouter": {"base_url": "http://openrouter/v1", "api_key": "k", "model": "auto"},
                "local": {"base_url": "http://127.0.0.1:8009/v1", "api_key": "no-key", "model": "m"}}}
            out = ai.chat([{"role": "user", "content": "oi"}], cfg=cfg, timeout=5)
            self.assertEqual(out, "local ok")
            self.assertTrue(any("127.0.0.1" in u for u in urls))
        finally:
            ai.urllib.request.urlopen = orig_url
            ai.list_models = orig_list
            ai._AUTO_MODEL_CACHE.clear()
            ai._AUTO_CANDIDATOS_CACHE.clear()

    def test_chat_429_troca_modelo_auto(self):
        import io
        import urllib.error
        orig_url, orig_list = ai.urllib.request.urlopen, ai.list_models
        ai._AUTO_MODEL_CACHE.clear()
        ai._AUTO_CANDIDATOS_CACHE.clear()
        ai.list_models = lambda base, api_key=None, timeout=6: [
            "meta-llama/llama-3.3-70b-instruct:free", "deepseek/deepseek-v3:free"]
        modelos = []

        class Resp:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=0):
            body = json.loads(req.data.decode("utf-8"))
            modelos.append(body["model"])
            if len(modelos) == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "limit", {},
                                             io.BytesIO(b'{"error":{"message":"rate limited"}}'))
            return Resp(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode("utf-8"))

        ai.urllib.request.urlopen = fake
        try:
            cfg = {"mode": "openrouter", "providers": {
                "openrouter": {"base_url": "http://x/v1", "api_key": "k", "model": "auto"}}}
            out = ai.chat([{"role": "user", "content": "oi"}], cfg=cfg, timeout=5)
            self.assertEqual(out, "ok")
            self.assertEqual(modelos, ["deepseek/deepseek-v3:free",
                                       "meta-llama/llama-3.3-70b-instruct:free"])
        finally:
            ai.urllib.request.urlopen = orig_url
            ai.list_models = orig_list
            ai._AUTO_MODEL_CACHE.clear()
            ai._AUTO_CANDIDATOS_CACHE.clear()

    def test_yt_js_runtime_opts(self):
        from shortsedit import ytmeta
        orig = ytmeta.shutil.which
        ytmeta.shutil.which = lambda n: "C:/node.exe" if n == "node" else None
        try:
            opts = ytmeta.js_runtime_opts()
            self.assertIn("node", opts["js_runtimes"])
        finally:
            ytmeta.shutil.which = orig

    def test_tokens_por_secao(self):
        txt = "instrucoes base\n\n## Videos locais\n" + ("a" * 400) + "\n\n## Trechos\n" + ("b" * 80)
        secoes = ai.contexto_por_secao(txt)
        self.assertEqual([s["secao"] for s in secoes], ["instrucoes", "Videos locais", "Trechos"])
        self.assertEqual(sum(s["chars"] for s in secoes), len(txt))
        self.assertGreater(secoes[1]["tokens"], 100)
        self.assertEqual(ai.contar_tokens("abcd" * 10), 10)

    def test_clean_url_remove_playlist(self):
        from shortsedit import ytmeta
        self.assertEqual(
            ytmeta.clean_url("https://www.youtube.com/watch?v=Yoa6i9rEXkk&list=RDYoa6i9rEXkk&start_radio=1"),
            "https://www.youtube.com/watch?v=Yoa6i9rEXkk")
        self.assertEqual(ytmeta.clean_url("https://youtu.be/Yoa6i9rEXkk?list=RDx"),
                         "https://www.youtube.com/watch?v=Yoa6i9rEXkk")
        self.assertEqual(ytmeta.clean_url("https://www.youtube.com/shorts/Yoa6i9rEXkk"),
                         "https://www.youtube.com/watch?v=Yoa6i9rEXkk")
        self.assertEqual(ytmeta.clean_url("https://www.instagram.com/reels/abc/"),
                         "https://www.instagram.com/reels/abc/")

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
                self.assertIn("tempo de corte", capturado["content"])
                self.assertTrue(os.path.isfile(caminho))
                self.assertIn("Abertura", texto)
                self.assertEqual(len(roteiros.listar()), 2)
                desc = ai.describe_plan({"titulo": "x", "sugestoes_download": [
                    {"busca": "Overworld - Super Mario Bros. 2", "inicio": "0:00",
                     "fim": "0:12", "para": "abertura"}]})
                self.assertIn("Sugestoes para baixar", desc)
                self.assertIn("0:00-0:12", desc)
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
