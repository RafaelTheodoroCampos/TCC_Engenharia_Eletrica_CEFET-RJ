"""
Regra geral dos limites: nenhum comando leva um eixo alem do limite da montagem.
Comando que passaria do limite e recusado inteiro (a camera nao se move); o controle
automatico planeja seus movimentos dentro da faixa.
"""
import dataclasses
import unittest
from unittest import mock

from server_cv.controle.parametros import ler_pontos
from server_cv.controle.patrulha import RotaPatrulha
from server_cv.controle.tipos import Modo
from server_cv.ptz import cliente_ptz as modulo_cliente
from server_cv.ptz.cliente_ptz import ClientePTZ, ForaDoLimite
from tests.falsos import criar_cliente_teste
from tests.test_controle_autonomo import montar, rodar_ate
from tests.test_controle_puro import PARAMETROS

LIMITES = {"base": (30.0, 150.0), "topo": (60.0, 130.0)}


class PiFalso:
    """Substitui o requests: guarda o que seria enviado ao Pi e responde o status."""

    def __init__(self, base=90, topo=90):
        self.alvos = {"base": base, "topo": topo}
        self.enviados = []

    @staticmethod
    def _resposta(dados):
        resposta = mock.Mock()
        resposta.json.return_value = dados
        return resposta

    def post(self, url, json, timeout):
        eixo = url.rsplit("/", 1)[1]
        self.enviados.append((eixo, json))
        self.alvos[eixo] = json["angulo"]
        return self._resposta({"ok": True})

    def get(self, url, timeout):
        return self._resposta({e: {"atual": a, "alvo": a} for e, a in self.alvos.items()})


class TestClientePTZ(unittest.TestCase):

    def setUp(self):
        self.pi = PiFalso(base=145, topo=90)
        patcher = mock.patch.object(modulo_cliente, "requests", self.pi)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cliente = ClientePTZ("http://pi:5000", limites=LIMITES)

    def test_comando_alem_do_limite_e_recusado_e_nada_vai_ao_pi(self):
        for comando in (lambda: self.cliente.mover("base", 160),
                        lambda: self.cliente.mover_relativo("base", 10),     # 145 + 10 = 155
                        lambda: self.cliente.mover_relativo("topo", -40)):   # 90 - 40 = 50
            with self.subTest():
                with self.assertRaises(ForaDoLimite):
                    comando()
        self.assertEqual(self.pi.enviados, [])

    def test_dentro_do_limite_inclusive_no_proprio_limite(self):
        self.cliente.mover_relativo("base", 5)    # 150: o proprio limite e permitido
        self.cliente.mover("topo", 60)
        self.assertEqual(self.pi.enviados, [("base", {"angulo": 150}), ("topo", {"angulo": 60})])


class TestApi(unittest.TestCase):

    def test_api_responde_409_e_comando_recusado_nao_pausa_o_automatico(self):
        _, servicos, cliente = criar_cliente_teste()
        servicos.cliente_ptz.limites = LIMITES
        servicos.cliente_ptz.mover = lambda eixo, angulo: (_ for _ in ()).throw(
            ForaDoLimite(eixo, angulo, *LIMITES[eixo]))
        cliente.post("/controle/modo", json={"modo": "automatico"})
        resposta = cliente.post("/base", json={"angulo": 175})
        self.assertEqual(resposta.status_code, 409)
        self.assertEqual(resposta.get_json()["erro"], "base: 175° fora do limite (30° a 150°)")
        self.assertEqual(cliente.get("/controle").get_json()["modo_efetivo"], "automatico")


class TestControleRespeitaOsLimites(unittest.TestCase):

    def test_placa_alem_do_limite_nunca_gera_comando_fora_da_faixa(self):
        # Placa em 175 graus, limite da base em 150: o controle centraliza ate onde pode e desiste.
        parametros = dataclasses.replace(PARAMETROS, max_correcoes=4)
        controle, simulador, _ = montar(base_placa=175, topo_placa=90, base_inicial=150, parametros=parametros)
        simulador.limites = LIMITES
        controle.escolher_modo(Modo.AUTOMATICO)
        for _ in range(150):
            controle.executar_passo()
        bases = [m[2] for m in simulador.movimentos if m[1] == "base"]
        self.assertTrue(all(30 <= b <= 150 for b in bases), bases)

    def test_placa_alem_do_limite_mas_inteira_e_lida_no_limite(self):
        # Bancada (27/10): FBI5551 a esquerda do limite da base. O OCR a lia bem, mas o controle
        # exigia o centro, ficava preso em 30 graus tentando centralizar e desistia sem ler.
        # Base no limite (30) e placa em 10 graus: inteira, mas a 40 px da borda (margem: 64 px).
        controle, simulador, _ = montar(base_placa=10, topo_placa=90, base_inicial=30)
        simulador.limites = LIMITES
        cx, _ = simulador.centro_da_placa_em_pixels()
        x1 = cx - simulador.largura_placa_px / 2
        self.assertTrue(0 < x1 < PARAMETROS.margem_leitura * simulador.largura)   # inteira, mas na margem
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertEqual(controle.ultima_confirmada.posicao.base, 30)

    def test_rota_de_patrulha_fica_dentro_dos_limites(self):
        parametros = dataclasses.replace(
            PARAMETROS, ptz_base_min=30, ptz_base_max=150, ptz_topo_min=60, ptz_topo_max=130,
            patrulha_pontos=ler_pontos("10:20;90:90;175:150"))
        rota = RotaPatrulha.dos_parametros(parametros)
        self.assertEqual([(p.base, p.topo) for p in rota.pontos], [(30, 60), (90, 90), (150, 130)])


if __name__ == "__main__":
    unittest.main()
