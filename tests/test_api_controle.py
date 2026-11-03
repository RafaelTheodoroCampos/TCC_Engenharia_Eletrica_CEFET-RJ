"""Rotas do controle autonomo (GET /controle, modo, tempo de ignorar, /leituras) e a pausa pelo D-pad."""
import unittest

from server_cv.controle.tipos import LeituraConfirmada, PontoPatrulha
from tests.falsos import criar_cliente_teste


class RelogioManual:
    def __init__(self):
        self.agora = 1_000_000.0

    def __call__(self):
        return self.agora


class TestApiControle(unittest.TestCase):

    def setUp(self):
        self.relogio = RelogioManual()
        _, self.servicos, self.cliente = criar_cliente_teste(relogio=self.relogio)

    def test_modo_invalido_responde_400(self):
        resposta = self.cliente.post("/controle/modo", json={"modo": "turbo"})
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("automatico ou manual", resposta.get_json()["erro"])

    def test_dpad_pausa_o_automatico_por_2_minutos(self):
        self.cliente.post("/controle/modo", json={"modo": "automatico"})
        self.cliente.post("/base/relativo", json={"delta": 5})
        dados = self.cliente.get("/controle").get_json()
        self.assertEqual((dados["modo_escolhido"], dados["modo_efetivo"]), ("automatico", "manual"))
        self.assertEqual(dados["segundos_para_retorno"], 120)
        self.relogio.agora += 121
        self.assertEqual(self.cliente.get("/controle").get_json()["modo_efetivo"], "automatico")

    def test_tempo_ignorar(self):
        dados = self.cliente.post("/controle/tempo-ignorar", json={"minutos": 12}).get_json()
        self.assertEqual(dados["tempo_ignorar_placa_min"], 12)
        for invalido in ({}, {"minutos": "dez"}, {"minutos": -1}):
            with self.subTest(corpo=invalido):
                self.assertEqual(self.cliente.post("/controle/tempo-ignorar", json=invalido).status_code, 400)

    def _registrar(self, placa, imagem=b"\xff\xd8jpeg\xff\xd9"):
        return self.servicos.controle.registro.registrar(LeituraConfirmada(
            placa, 1_000_000.0, 4, 5, PontoPatrulha(90, 85), (placa,) * 5, confianca=0.82, imagem_jpeg=imagem))

    def test_historico_traz_leitura_imagem_e_resumo(self):
        self.assertEqual(self.cliente.get("/leituras").get_json(),
                         {"leituras": [], "resumo": {"validadas": 0, "acertos": 0}})
        self._registrar("LSN4I49")
        item = self.cliente.get("/leituras?limite=5").get_json()["leituras"][0]
        self.assertEqual((item["id"], item["placa"], item["confianca"], item["validacao"]), (1, "LSN4I49", 0.82, None))
        with self.cliente.get(item["imagem_url"]) as imagem:
            self.assertEqual((imagem.status_code, imagem.mimetype), (200, "image/jpeg"))
        self.assertEqual(self.cliente.get("/leituras?limite=0").status_code, 400)

    def test_validacao_do_operador_e_resumo_de_acertos(self):
        for placa in ("LSN4I49", "ABC1D23", "QRD3012"):
            self._registrar(placa)
        self.cliente.post("/leituras/1/validacao", json={"correta": True})
        self.cliente.post("/leituras/2/validacao", json={"correta": False})
        resposta = self.cliente.post("/leituras/3/validacao", json={"correta": True})
        self.assertTrue(resposta.get_json()["validacao"])
        self.cliente.post("/leituras/3/validacao", json={"correta": None})   # desfaz
        self.assertEqual(self.cliente.get("/leituras").get_json()["resumo"], {"validadas": 2, "acertos": 1})
        self.assertEqual(self.cliente.post("/leituras/99/validacao", json={"correta": True}).status_code, 404)
        self.assertEqual(self.cliente.post("/leituras/1/validacao", json={"correta": "sim"}).status_code, 400)

    def test_validacao_com_placa_correta_e_frota(self):
        self._registrar("FEI5551")
        dados = self.cliente.post("/leituras/1/validacao", json={"correta": False, "placa_correta": "fbi-5551"}).get_json()
        self.assertEqual((dados["validacao"], dados["placa_correta"]), (False, "FBI5551"))
        for invalido in ({"correta": True, "placa_correta": "FBI5551"}, {"correta": False, "placa_correta": "XYZ"}):
            with self.subTest(corpo=invalido):
                self.assertEqual(self.cliente.post("/leituras/1/validacao", json=invalido).status_code, 400)

        importacao = self.cliente.post("/frota", json={"texto": "SFF3J20\nLSN4I49, invalida"}).get_json()
        self.assertEqual((importacao["adicionadas"], importacao["invalidas"], importacao["total"]),
                         (["SFF3J20", "LSN4I49"], ["invalida"], 3))
        frota = self.cliente.get("/frota").get_json()
        self.assertEqual([p["placa"] for p in frota["placas"]], ["FBI5551", "LSN4I49", "SFF3J20"])
        self.assertEqual(self.cliente.delete("/frota/SFF3J20").status_code, 200)
        self.assertEqual(self.cliente.delete("/frota/SFF3J20").status_code, 404)
        self.assertEqual(self.cliente.post("/frota", json={}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
