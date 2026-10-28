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

    def test_situacao_inicial_e_manual(self):
        dados = self.cliente.get("/controle").get_json()
        self.assertEqual(list(dados), [
            "modo_escolhido", "modo_efetivo", "estado", "segundos_para_retorno", "segundos_para_proxima_ronda",
            "posicao_alvo", "ultima_confirmada", "tempo_ignorar_placa_min",
        ])
        self.assertEqual((dados["modo_escolhido"], dados["modo_efetivo"]), ("manual", "manual"))
        self.assertEqual(dados["estado"], "patrulha")

    def test_liga_e_desliga_o_automatico(self):
        dados = self.cliente.post("/controle/modo", json={"modo": "automatico"}).get_json()
        self.assertEqual((dados["modo_escolhido"], dados["modo_efetivo"]), ("automatico", "automatico"))
        dados = self.cliente.post("/controle/modo", json={"modo": "manual"}).get_json()
        self.assertEqual(dados["modo_efetivo"], "manual")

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

    def test_comando_manual_invalido_nao_pausa(self):
        self.cliente.post("/controle/modo", json={"modo": "automatico"})
        self.cliente.post("/base/relativo", json={})   # 400: nao chegou a mover
        self.assertEqual(self.cliente.get("/controle").get_json()["modo_efetivo"], "automatico")

    def test_tempo_ignorar(self):
        dados = self.cliente.post("/controle/tempo-ignorar", json={"minutos": 12}).get_json()
        self.assertEqual(dados["tempo_ignorar_placa_min"], 12)
        for invalido in ({}, {"minutos": "dez"}, {"minutos": -1}):
            with self.subTest(corpo=invalido):
                self.assertEqual(self.cliente.post("/controle/tempo-ignorar", json=invalido).status_code, 400)

    def test_leituras_confirmadas(self):
        self.assertEqual(self.cliente.get("/leituras").get_json(), [])
        self.servicos.controle.registro.registrar(LeituraConfirmada(
            "LSN4I49", 1_000_000.0, 4, 5, PontoPatrulha(90, 85), ("LSN4I49",) * 5))
        leituras = self.cliente.get("/leituras?limite=5").get_json()
        self.assertEqual(leituras[0]["placa"], "LSN4I49")
        self.assertEqual(leituras[0]["posicao"], {"base": 90, "topo": 85})
        self.assertEqual(self.cliente.get("/leituras?limite=0").status_code, 400)


if __name__ == "__main__":
    unittest.main()
