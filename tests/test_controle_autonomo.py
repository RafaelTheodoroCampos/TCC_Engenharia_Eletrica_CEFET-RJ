"""Maquina de estados do controle autonomo, com a camera PTZ virtual (sem o Pi)."""
import dataclasses
import unittest

from server_cv.controle.controlador_p import ControladorProporcional
from server_cv.controle.controle_autonomo import ControleAutonomo
from server_cv.controle.leituras import RegistroLeituras
from server_cv.controle.modo import ArbitroModo
from server_cv.controle.patrulha import RotaPatrulha
from server_cv.controle.tipos import Estado, Modo
from tests.simulador_ptz import RelogioVirtual, SimuladorPTZ
from tests.test_controle_puro import PARAMETROS

MAX_PASSOS = 300


def montar(base_placa=100, topo_placa=95, graus_por_pixel_real=0.04, parametros=PARAMETROS, **kwargs_simulador):
    relogio = RelogioVirtual()
    simulador = SimuladorPTZ(base_placa, topo_placa, graus_por_pixel_real, relogio, **kwargs_simulador)
    controle = ControleAutonomo(
        pipeline=simulador,
        cliente_ptz=simulador,
        parametros=parametros,
        rota=RotaPatrulha.dos_parametros(parametros),
        controlador=ControladorProporcional(parametros),
        registro=RegistroLeituras(parametros.tempo_ignorar_placa_min),
        arbitro=ArbitroModo(parametros.tempo_retorno_automatico_s),
        relogio=relogio,
        dormir=relogio.dormir,
    )
    return controle, simulador, relogio


def rodar_ate(controle, condicao, max_passos=MAX_PASSOS) -> int:
    """Executa passos ate a condicao valer; devolve quantos passos foram necessarios."""
    for passo in range(1, max_passos + 1):
        controle.executar_passo()
        if condicao():
            return passo
    raise AssertionError(f"condicao nao atingida em {max_passos} passos (estado: {controle.estado})")


def placa_centralizada(simulador, zona_morta=PARAMETROS.zona_morta):
    cx, cy = simulador.centro_da_placa_em_pixels()
    return (abs(cx - simulador.largura / 2) <= zona_morta * simulador.largura
            and abs(cy - simulador.altura / 2) <= zona_morta * simulador.altura)


class TestModo(unittest.TestCase):

    def test_em_manual_nao_move_nada(self):
        controle, simulador, _ = montar()
        for _ in range(20):
            controle.executar_passo()
        self.assertEqual(simulador.movimentos, [])
        self.assertIs(controle.situacao().modo_efetivo, Modo.MANUAL)

    def test_dpad_pausa_e_o_automatico_volta_apos_2_minutos(self):
        controle, simulador, relogio = montar(base_placa=10)   # placa longe: so patrulha
        controle.escolher_modo(Modo.AUTOMATICO)
        controle.executar_passo()
        controle.comando_manual()
        movimentos = len(simulador.movimentos)
        for _ in range(50):
            controle.executar_passo()   # 50 x 0,2 s = 10 s: ainda pausado
        self.assertEqual(len(simulador.movimentos), movimentos)
        self.assertGreater(controle.situacao().segundos_para_retorno, 100)
        relogio.dormir(120)
        controle.executar_passo()
        self.assertGreater(len(simulador.movimentos), movimentos)


class TestCicloCompleto(unittest.TestCase):

    def test_acha_centraliza_e_confirma_a_placa(self):
        controle, simulador, _ = montar(base_placa=100, topo_placa=95)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertEqual(controle.ultima_confirmada.placa, "LSN4I49")
        self.assertTrue(placa_centralizada(simulador))
        self.assertEqual(controle.historico()[0].placa, "LSN4I49")

    def test_acha_placa_fora_do_ponto_inicial_pela_patrulha(self):
        controle, simulador, _ = montar(base_placa=150, topo_placa=90)   # longe da posicao inicial (90)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertTrue(placa_centralizada(simulador))

    def test_placa_cortada_na_borda_e_trazida_para_o_centro(self):
        # Base 90, placa em 115: centro a 625 px do meio -> caixa cortada na borda direita.
        controle, simulador, _ = montar(base_placa=115, topo_placa=90)
        cx, _ = simulador.centro_da_placa_em_pixels()
        self.assertGreater(cx + simulador.largura_placa_px / 2, simulador.largura)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertTrue(placa_centralizada(simulador))

    def test_converge_com_graus_por_pixel_superestimado(self):
        # Calibracao 2x maior que o real: Kp*g = 1,4, converge oscilando. Com 0,02 grau/px
        # o campo de visao e de ~26 graus: a placa fica perto da posicao inicial (90),
        # senao cairia entre dois pontos da patrulha (passo de 30 graus).
        controle, simulador, _ = montar(base_placa=97, graus_por_pixel_real=0.02)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertTrue(placa_centralizada(simulador))

    def test_votacao_corrige_leituras_com_erro(self):
        leituras = ["LSN4I49", "LSN4149", "L5N4I49", "LSN4I49", "LSN4I49"]
        controle, _, _ = montar(base_placa=95, leituras_ocr=leituras)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertEqual(controle.ultima_confirmada.placa, "LSN4I49")
        self.assertEqual(controle.ultima_confirmada.total_leituras, 5)


class TestPerdaEDesistencia(unittest.TestCase):

    def test_placa_some_durante_a_centralizacao_volta_a_patrulha(self):
        controle, simulador, _ = montar(base_placa=110, topo_placa=95)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.CENTRALIZANDO)
        simulador.placa_presente = False
        rodar_ate(controle, lambda: controle.estado is Estado.PATRULHA)
        self.assertIsNone(controle.ultima_confirmada)

    def test_sem_consenso_nao_confirma(self):
        leituras = ["ABC1D23", "XYZ9W87", "QWE4R56", "JKL7M89", "ZXC2V34"]
        controle, simulador, _ = montar(base_placa=95, leituras_ocr=leituras)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.LENDO)
        rodar_ate(controle, lambda: controle.estado is Estado.PATRULHA)
        self.assertIsNone(controle.ultima_confirmada)

    def test_desiste_apos_o_maximo_de_correcoes(self):
        # Kp*g = 2,1 (graus/pixel 3x superestimado): nao converge; tem de desistir.
        parametros = dataclasses.replace(PARAMETROS, max_correcoes=4)
        controle, _, _ = montar(base_placa=94, graus_por_pixel_real=0.04 / 3, parametros=parametros)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.CENTRALIZANDO)
        rodar_ate(controle, lambda: controle.estado is Estado.PATRULHA)
        self.assertIsNone(controle.ultima_confirmada)


class TestCobertura(unittest.TestCase):

    def test_passo_maior_que_o_campo_de_visao_deixa_ponto_cego(self):
        # Campo de visao de ~26 graus (0,02 grau/px) com passo de 30 graus: placa em 105
        # nao aparece em nenhum ponto (90 e 120). Por isso PATRULHA_PASSO_GRAUS tem de
        # ser ~70% do campo de visao MEDIDO na calibracao.
        controle, _, _ = montar(base_placa=105, graus_por_pixel_real=0.02)
        controle.escolher_modo(Modo.AUTOMATICO)
        for _ in range(150):
            controle.executar_passo()
        self.assertIsNone(controle.ultima_confirmada)

        parametros = dataclasses.replace(PARAMETROS, patrulha_passo_graus=0.7 * 0.02 * 1280)   # ~18 graus
        controle, _, _ = montar(base_placa=105, graus_por_pixel_real=0.02, parametros=parametros)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)


class TestPlacaJaLida(unittest.TestCase):

    def test_placa_confirmada_e_ignorada_e_a_patrulha_segue(self):
        controle, simulador, _ = montar(base_placa=100, topo_placa=95)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        movimentos = len(simulador.movimentos)
        for _ in range(150):   # bem mais que um ciclo de patrulha (~30 s virtuais)
            controle.executar_passo()
        self.assertEqual(len(controle.historico()), 1)
        absolutos = [m for m in simulador.movimentos[movimentos:] if m[0] == "mover" and m[1] == "base"]
        self.assertGreater(len({m[2] for m in absolutos}), 1)   # visitou outros pontos

    def test_volta_a_ler_depois_do_tempo_de_ignorar(self):
        controle, _, relogio = montar(base_placa=100, topo_placa=95)
        controle.definir_tempo_ignorar(1)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        relogio.dormir(61)
        rodar_ate(controle, lambda: len(controle.historico()) == 2)


class TestFalhaDoPi(unittest.TestCase):

    def test_erro_de_comunicacao_nao_mata_o_loop(self):
        controle, simulador, _ = montar()
        controle.escolher_modo(Modo.AUTOMATICO)
        falhas = {"restantes": 2}
        status_original = simulador.status

        def status_instavel():
            if falhas["restantes"]:
                falhas["restantes"] -= 1
                raise ConnectionError("Pi fora do ar")
            return status_original()

        simulador.status = status_instavel
        controle._ativo = True
        passos = {"n": 0}
        original = controle.executar_passo

        def executar_e_parar():
            passos["n"] += 1
            if passos["n"] >= 5:
                controle._ativo = False
            original()

        controle.executar_passo = executar_e_parar
        with self.assertLogs("server_cv.controle.controle_autonomo", level="ERROR") as registro:
            controle._loop()   # executa no proprio teste; nao pode levantar excecao
        self.assertEqual(falhas["restantes"], 0)
        self.assertEqual(len(registro.records), 2)   # cada falha registrada, e o loop seguiu


if __name__ == "__main__":
    unittest.main()


class TestRondas(unittest.TestCase):

    def _bases_visitadas(self, simulador, desde=0):
        return [m[2] for m in simulador.movimentos[desde:] if m[0] == "mover" and m[1] == "base"]

    def test_uma_ronda_de_ponta_a_ponta_e_depois_espera_2_minutos(self):
        controle, simulador, relogio = montar()
        simulador.placa_presente = False   # patio vazio: so patrulha
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)
        self.assertEqual(self._bases_visitadas(simulador), [90, 120, 150])   # da posicao inicial ate a ponta
        self.assertAlmostEqual(controle.situacao().segundos_para_proxima_ronda, 120)

        movimentos = len(simulador.movimentos)
        for _ in range(100):   # ~20 s parado, observando
            controle.executar_passo()
        self.assertEqual(len(simulador.movimentos), movimentos)
        self.assertIs(controle.estado, Estado.AGUARDANDO)

        relogio.dormir(120)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO and len(simulador.movimentos) > movimentos)
        self.assertEqual(self._bases_visitadas(simulador, movimentos), [120, 90, 60, 30])   # volta pela outra ponta

    def test_ligar_na_ponta_nao_encerra_a_ronda_no_primeiro_ponto(self):
        controle, simulador, _ = montar(base_inicial=150)
        simulador.placa_presente = False
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)
        self.assertEqual(self._bases_visitadas(simulador), [150, 120, 90, 60, 30])

    def test_placa_que_aparece_na_espera_e_lida_e_a_espera_continua(self):
        controle, simulador, relogio = montar(base_placa=160, topo_placa=90)
        simulador.placa_presente = False
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)   # parou em 150
        relogio.dormir(30)
        simulador.placa_presente = True   # carreta chegou perto da ponta durante a espera
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)
        restante = controle.situacao().segundos_para_proxima_ronda
        self.assertTrue(0 < restante < 90, restante)   # voltou a esperar so o que faltava


class TestPipelineLento(unittest.TestCase):

    def test_parada_espera_quadros_novos_mesmo_com_fps_baixo(self):
        # Caso da bancada (27/10): ~1,4 FPS e 4 quadros descartados apos cada movimento.
        # Os quadros pos-movimento levam ~3,5 s, mais que a parada de 1,96 s: a parada tem
        # de esperar quadros de verdade, senao passa pela placa sem ve-la.
        parametros = dataclasses.replace(PARAMETROS, quadros_descarte_apos_movimento=4, patrulha_tempo_parada_s=1.96)
        controle, simulador, _ = montar(base_placa=95, parametros=parametros, segundos_por_quadro=0.7)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertEqual(controle.ultima_confirmada.placa, "LSN4I49")
