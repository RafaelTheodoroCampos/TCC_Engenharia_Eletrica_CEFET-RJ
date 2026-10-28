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

    def test_eixo_inexistente_nao_existe(self):
        self.assertEqual(self.cliente.post("/lado/relativo", json={"delta": 5}).status_code, 404)

    def test_campo_ausente_responde_400_em_json(self):
        resposta = self.cliente.post("/base", json={})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.get_json(), {"ok": False, "erro": "campo 'angulo' ausente"})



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

    def test_sem_placa_vem_com_campos_nulos(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(leitura_sem_placa()))
        dados = cliente.get("/deteccao").get_json()
        self.assertFalse(dados["placa_detectada"])
        self.assertIsNone(dados["bbox"])
        self.assertIsNone(dados["recorte_ampliado"])

    def test_video_feed_entrega_mjpeg(self):
        _, _, cliente = criar_cliente_teste(pipeline=PipelineFalso(leitura_sem_placa()))
        resposta = cliente.get("/video_feed")
        self.assertEqual(resposta.mimetype, "multipart/x-mixed-replace")
        self.assertIn(b"jpeg-falso", next(resposta.response))


class TestPaginas(unittest.TestCase):

    def setUp(self):
        _, _, self.cliente = criar_cliente_teste()

    def test_modulos_js_sao_servidos_como_javascript(self):
        # Sem isso o navegador recusa os modulos (type="module") do painel.
        for modulo in ("painel", "api", "log", "placa", "ptz", "controle", "historico"):
            with self.subTest(modulo=modulo):
                with self.cliente.get(f"/static/js/{modulo}.js") as resposta:
                    self.assertEqual(resposta.status_code, 200)
                    self.assertEqual(resposta.mimetype, "text/javascript")


if __name__ == "__main__":
    unittest.main()
