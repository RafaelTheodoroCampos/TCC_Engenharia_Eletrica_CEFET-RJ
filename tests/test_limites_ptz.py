"""Regra geral de seguranca: nenhum movimento do servidor passa dos limites seguros do PTZ."""
import dataclasses
import unittest
from unittest import mock

from server_cv.controle.parametros import ler_pontos
from server_cv.controle.patrulha import RotaPatrulha
from server_cv.ptz import cliente_ptz as modulo_cliente
from server_cv.ptz.cliente_ptz import ClientePTZ
from tests.test_controle_puro import PARAMETROS

LIMITES = {"base": (40.0, 140.0), "topo": (60.0, 130.0)}


class PiFalso:
    """Substitui o requests: guarda o que seria enviado ao Pi e responde o status."""

    def __init__(self, base=90, topo=90):
        self.alvos = {"base": base, "topo": topo}
        self.enviados = []

    def _resposta(self, dados):
        resposta = mock.Mock()
        resposta.json.return_value = dados
        return resposta

    def post(self, url, json, timeout):
        rota = url.split("://", 1)[1].split("/", 1)[1]
        self.enviados.append((rota, json))
        self.alvos[rota.split("/")[0]] = json.get("angulo", 0)
        return self._resposta({"ok": True})

    def get(self, url, timeout):
        return self._resposta({e: {"atual": a, "alvo": a} for e, a in self.alvos.items()})


class TestClientePTZ(unittest.TestCase):

    def setUp(self):
        self.pi = PiFalso(base=135, topo=65)
        patcher = mock.patch.object(modulo_cliente, "requests", self.pi)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cliente = ClientePTZ("http://pi:5000", limites=LIMITES)

    def test_absoluto_e_cortado_para_o_limite(self):
        self.cliente.mover("base", 170)
        self.cliente.mover("topo", 10)
        self.assertEqual(self.pi.enviados, [("base", {"angulo": 140.0}), ("topo", {"angulo": 60.0})])

    def test_relativo_vira_absoluto_cortado(self):
        self.cliente.mover_relativo("base", 20)   # 135 + 20 = 155 -> 140
        self.assertEqual(self.pi.enviados, [("base", {"angulo": 140.0})])
        self.cliente.mover_relativo("base", -10)  # 140 - 10 = 130 (dentro)
        self.assertEqual(self.pi.enviados[-1], ("base", {"angulo": 130.0}))

    def test_nunca_usa_a_rota_relativa_do_pi(self):
        self.cliente.mover_relativo("topo", -50)
        self.assertTrue(all("relativo" not in rota for rota, _ in self.pi.enviados))

    def test_status_informa_os_limites(self):
        status = self.cliente.status()
        self.assertEqual((status["base"]["min"], status["base"]["max"]), (40.0, 140.0))
        self.assertEqual((status["topo"]["min"], status["topo"]["max"]), (60.0, 130.0))


class TestRotaDentroDosLimites(unittest.TestCase):

    def _parametros(self, **mudancas):
        return dataclasses.replace(
            PARAMETROS, ptz_base_min=40, ptz_base_max=140, ptz_topo_min=60, ptz_topo_max=130, **mudancas)

    def test_varredura_e_cortada_para_os_limites(self):
        rota = RotaPatrulha.dos_parametros(self._parametros(patrulha_base_min=0, patrulha_base_max=180))
        bases = [p.base for p in rota.pontos]
        self.assertEqual((min(bases), max(bases)), (40, 140))

    def test_lista_manual_e_cortada_e_sem_pontos_repetidos(self):
        parametros = self._parametros(patrulha_pontos=ler_pontos("10:20;30:90;90:90;175:150"))
        rota = RotaPatrulha.dos_parametros(parametros)
        self.assertEqual([(p.base, p.topo) for p in rota.pontos], [(40, 60), (40, 90), (90, 90), (140, 130)])


if __name__ == "__main__":
    unittest.main()
