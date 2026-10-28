import unittest

from tests.falsos import (
    ClientePTZFalso, PipelineFalso, criar_cliente_teste, leitura_com_placa, leitura_sem_placa,
)


class TestMovimentacao(unittest.TestCase):

    def setUp(self):
        self.app, self.servicos, self.cliente = criar_cliente_teste()

    def test_relativo_repassa_eixo_e_delta(self):
        resposta = self.cliente.post("/base/relativo", json={"delta": 5})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.get_json(), {"ok": True})
        self.assertEqual(self.servicos.cliente_ptz.chamadas, [("mover_relativo", "base", 5.0)])

    def test_absoluto_repassa_eixo_e_angulo(self):
        self.cliente.post("/topo", json={"angulo": "90"})
        self.assertEqual(self.servicos.cliente_ptz.chamadas, [("mover", "topo", 90.0)])

    def test_eixo_inexistente_nao_existe(self):
        self.assertEqual(self.cliente.post("/lado/relativo", json={"delta": 5}).status_code, 404)

    def test_campo_ausente_responde_400_em_json(self):
        resposta = self.cliente.post("/base", json={})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.get_json(), {"ok": False, "erro": "campo 'angulo' ausente"})

    def test_campo_nao_numerico_responde_400(self):
        resposta = self.cliente.post("/base/relativo", json={"delta": "muito"})
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("numérico", resposta.get_json()["erro"])

    def test_status_repassa_resposta_do_pi(self):
        dados = self.cliente.get("/status").get_json()
        self.assertEqual(dados["topo"], {"atual": 45, "alvo": 60})


class TestPiIndisponivel(unittest.TestCase):

    def test_movimento_e_status_respondem_502_em_json(self):
        _, _, cliente = criar_cliente_teste(cliente_ptz=ClientePTZFalso(pi_ligado=False))
        for resposta in (cliente.post("/base/relativo", json={"delta": 5}), cliente.get("/status")):
            self.assertEqual(resposta.status_code, 502)
            self.assertEqual(resposta.get_json(), {"ok": False, "erro": "Raspberry Pi indisponível"})


class TestDeteccao(unittest.TestCase):

    def test_sem_quadro_processado_responde_503(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(None))
        self.assertEqual(cliente.get("/deteccao").status_code, 503)

    def test_placa_lida_traz_todos_os_campos_na_ordem_da_especificacao(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(leitura_com_placa()))
        dados = cliente.get("/deteccao").get_json()
        self.assertEqual(list(dados), [
            "placa_detectada", "timestamp", "confianca", "limiar_confianca",
            "bbox", "texto", "formato_valido", "recorte_ampliado",
        ])
        self.assertTrue(dados["placa_detectada"])
        self.assertEqual(dados["texto"], "LSN4I49")
        self.assertEqual(dados["bbox"], {"x1": 100, "y1": 200, "x2": 300, "y2": 260})
        self.assertTrue(dados["recorte_ampliado"].startswith("data:image/jpeg;base64,"))

    def test_recorte_false_omite_a_imagem(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(leitura_com_placa()))
        self.assertNotIn("recorte_ampliado", cliente.get("/deteccao?recorte=false").get_json())

    def test_sem_placa_vem_com_campos_nulos(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(leitura_sem_placa()))
        dados = cliente.get("/deteccao").get_json()
        self.assertFalse(dados["placa_detectada"])
        self.assertIsNone(dados["bbox"])
        self.assertIsNone(dados["recorte_ampliado"])

    def test_recorte_jpg(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(leitura_com_placa()))
        resposta = cliente.get("/deteccao/recorte.jpg")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.mimetype, "image/jpeg")

    def test_recorte_jpg_sem_placa_responde_404(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(leitura_sem_placa()))
        self.assertEqual(cliente.get("/deteccao/recorte.jpg").status_code, 404)

    def test_video_feed_entrega_mjpeg(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(leitura_sem_placa()))
        resposta = cliente.get("/video_feed")
        self.assertEqual(resposta.mimetype, "multipart/x-mixed-replace")
        self.assertIn(b"jpeg-falso", next(resposta.response))


class TestPaginas(unittest.TestCase):

    def setUp(self):
        _, _, self.cliente = criar_cliente_teste()

    def test_paginas_e_arquivos_estaticos_existem(self):
        for url in ("/", "/docs", "/static/openapi.yaml", "/static/css/painel.css", "/static/css/swagger.css",
                    "/static/vendor/bootstrap/bootstrap.min.css",
                    "/static/vendor/swagger-ui/swagger-ui-bundle.min.js",
                    "/static/vendor/swagger-ui/swagger-ui.min.css"):
            with self.subTest(url=url):
                with self.cliente.get(url) as resposta:
                    self.assertEqual(resposta.status_code, 200)

    def test_modulos_js_sao_servidos_como_javascript(self):
        # Sem isso o navegador recusa os modulos (type="module") do painel.
        for modulo in ("painel", "api", "log", "placa", "ptz", "controle"):
            with self.subTest(modulo=modulo):
                with self.cliente.get(f"/static/js/{modulo}.js") as resposta:
                    self.assertEqual(resposta.status_code, 200)
                    self.assertEqual(resposta.mimetype, "text/javascript")


if __name__ == "__main__":
    unittest.main()
