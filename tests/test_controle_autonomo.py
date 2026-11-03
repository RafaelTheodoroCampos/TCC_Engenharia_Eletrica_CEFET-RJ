"""Maquina de estados do controle autonomo, com a camera PTZ virtual (sem o Pi)."""
import dataclasses
import unittest

from server_cv.controle.controlador_p import ControladorProporcional
from server_cv.controle.controle_autonomo import INTERVALO_PASSO_PATRULHA_S, ControleAutonomo
from server_cv.controle.leituras import RegistroLeituras
from server_cv.controle.modo import ArbitroModo
from server_cv.controle.patrulha import RotaPatrulha
from server_cv.controle.parametros import ler_pontos
from server_cv.controle.tipos import Estado, LeituraConfirmada, Modo, PontoPatrulha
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


def espiar_rota(controle) -> list:
    """Lista (atualizada ao vivo) dos pontos que a ronda pede, na ordem."""
    pedidos, original = [], controle.rota.proximo

    def proximo():
        ponto = original()
        pedidos.append(ponto)
        return ponto

    controle.rota.proximo = proximo
    controle.rota.repetir_ultimo = lambda r=controle.rota.repetir_ultimo: (pedidos.pop(), r())
    return pedidos


def placa_na_area_util(simulador, margem=PARAMETROS.margem_leitura):
    cx, cy = simulador.centro_da_placa_em_pixels()
    meia_l, meia_a = simulador.largura_placa_px / 2, simulador.altura_placa_px / 2
    return (margem * simulador.largura <= cx - meia_l and cx + meia_l <= (1 - margem) * simulador.largura
            and margem * simulador.altura <= cy - meia_a and cy + meia_a <= (1 - margem) * simulador.altura)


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
        self.assertTrue(placa_na_area_util(simulador))
        self.assertEqual(controle.historico()[0].leitura.placa, "LSN4I49")

    def test_placa_cortada_na_borda_e_trazida_para_a_area_util(self):
        # Ponto unico em 90, placa em 115: centro a 625 px do meio -> caixa cortada na borda direita.
        parametros = dataclasses.replace(PARAMETROS, patrulha_pontos=ler_pontos("90:90"))
        controle, simulador, _ = montar(base_placa=115, topo_placa=90, parametros=parametros)
        cx, _ = simulador.centro_da_placa_em_pixels()
        self.assertGreater(cx + simulador.largura_placa_px / 2, simulador.largura)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertTrue(placa_na_area_util(simulador))

    def test_placa_na_area_util_e_lida_sem_mover(self):
        # Sem zoom optico, centralizar nao melhora a leitura: placa inteira longe da borda e lida
        # onde esta, sem nenhuma correcao.
        parametros = dataclasses.replace(PARAMETROS, patrulha_pontos=ler_pontos("90:90"))
        controle, simulador, _ = montar(base_placa=100, topo_placa=95, parametros=parametros)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertEqual(controle.ultima_confirmada.posicao, PontoPatrulha(90, 90))
        self.assertTrue(all(m[0] == "mover" and m[2] == 90 for m in simulador.movimentos))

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
        # Kp*g = 2,1 (graus/pixel 3x superestimado): nao converge; tem de desistir. A placa e larga
        # demais para caber na area util, entao so a centralizacao poderia leva-la a leitura.
        parametros = dataclasses.replace(PARAMETROS, max_correcoes=4)
        controle, _, _ = montar(base_placa=94, graus_por_pixel_real=0.04 / 3, parametros=parametros,
                                largura_placa_px=1200)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.CENTRALIZANDO)
        rodar_ate(controle, lambda: controle.estado is Estado.PATRULHA)
        self.assertIsNone(controle.ultima_confirmada)


class TestTrajeto(unittest.TestCase):

    def test_placa_entre_dois_pontos_e_achada_no_trajeto_lento(self):
        # So dois pontos (30 e 150) e campo de visao de ~26 graus: a placa em 90 nao aparece
        # em nenhuma parada, so durante o deslocamento, que e lento e com deteccao ativa.
        parametros = dataclasses.replace(PARAMETROS, patrulha_pontos=ler_pontos("30:90;150:90"))
        controle, simulador, _ = montar(base_placa=90, topo_placa=90, graus_por_pixel_real=0.02,
                                        base_inicial=30, parametros=parametros)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertEqual(controle.ultima_confirmada.placa, "LSN4I49")

        bases = [m[2] for m in simulador.movimentos if m[0] == "mover" and m[1] == "base"]
        ate_achar = bases[:bases.index(next(b for b in bases if b >= 70))]
        passo_maximo = parametros.patrulha_velocidade_graus_s * INTERVALO_PASSO_PATRULHA_S
        self.assertTrue(all(b2 - b1 <= passo_maximo + 1e-6 for b1, b2 in zip([30] + ate_achar, ate_achar)))

        # Depois da leitura a ronda segue: 150 (o ponto que o trajeto interrompeu) e volta.
        visitados = espiar_rota(controle)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)
        self.assertEqual(visitados, [PontoPatrulha(150, 90), PontoPatrulha(150, 90), PontoPatrulha(30, 90)])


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

    def test_placa_ja_lida_com_detector_piscando_nao_trava_a_ronda(self):
        # Bancada (27/10): depois de ler, a placa passava cortada pela borda no trajeto lento e o
        # detector a perdia por um quadro; isso liberava a placa e o controle voltava a ela sem fim.
        controle, simulador, _ = montar(base_placa=40, topo_placa=90)
        simulador.falha_deteccao_a_cada = 3
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO, max_passos=60)
        self.assertEqual(len(controle.historico()), 1)

    def test_placa_nova_ao_lado_de_uma_ja_lida_e_lida(self):
        # Bancada (02/11): SFF3J20 ja lida e FBI5551 ao lado, no mesmo quadro. O controle so via a
        # caixa de maior confianca (a SFF3J20, ignorada) e passava pela FBI5551 sem le-la.
        parametros = dataclasses.replace(PARAMETROS, patrulha_pontos=ler_pontos("90:90"))
        controle, simulador, relogio = montar(base_placa=84, topo_placa=90, texto_placa="FBI5551",
                                              parametros=parametros)
        simulador.outras_placas = [(95, 90, "SFF3J20", 0.95)]   # mais confiavel que a FBI5551 (0,9)
        controle.registro.registrar(LeituraConfirmada("SFF3J20", relogio(), 5, 5, PontoPatrulha(95, 90)))
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertEqual(controle.ultima_confirmada.placa, "FBI5551")
        self.assertEqual([r.leitura.placa for r in controle.historico()], ["FBI5551", "SFF3J20"])

    def test_caractere_lido_com_duvida_e_corrigido_pela_frota_e_a_placa_e_ignorada(self):
        # FBI5551 na frota; o OCR troca o B por E, com pouca certeza nessa posição.
        parametros = dataclasses.replace(PARAMETROS, patrulha_pontos=ler_pontos("90:90"))
        controle, simulador, _ = montar(base_placa=95, topo_placa=90, texto_placa="FEI5551", parametros=parametros)
        simulador.confiancas_ocr = (0.99, 0.62, 0.99, 0.99, 0.99, 0.99, 0.99)
        controle.registro.frota.importar(["FBI5551"])
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        confirmada = controle.ultima_confirmada
        self.assertEqual((confirmada.placa, confirmada.texto_lido, confirmada.situacao), ("FBI5551", "FEI5551", "corrigida"))
        for _ in range(100):   # continua vendo "FEI5551": é a mesma carreta, já registrada
            controle.executar_passo()
        self.assertEqual(len(controle.historico()), 1)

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

    def test_ronda_vai_e_volta_e_depois_espera_2_minutos(self):
        controle, simulador, relogio = montar()
        simulador.placa_presente = False   # patio vazio: so patrulha
        visitados = espiar_rota(controle)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)
        ida = [PontoPatrulha(b, 90) for b in (30, 60, 90, 120, 150)]
        self.assertEqual(visitados, ida + ida[::-1])   # passou duas vezes por cada ponto
        self.assertAlmostEqual(controle.situacao().segundos_para_proxima_ronda, 120)

        movimentos = len(simulador.movimentos)
        for _ in range(100):   # ~20 s parado, observando
            controle.executar_passo()
        self.assertEqual(len(simulador.movimentos), movimentos)
        self.assertIs(controle.estado, Estado.AGUARDANDO)

        relogio.dormir(120)
        visitados.clear()
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO and len(simulador.movimentos) > movimentos)
        self.assertEqual(visitados, ida + ida[::-1])   # a proxima ronda e igual

    def test_placa_na_ultima_parada_e_lida_e_a_ronda_termina(self):
        controle, simulador, _ = montar(base_placa=25, topo_placa=90)
        simulador.placa_presente = False
        aguardar_servo = controle._aguardar_servo

        def chegou():
            aguardar_servo()
            if controle.rota.ronda_concluida:
                simulador.placa_presente = True   # aparece justo na ultima parada (30)

        controle._aguardar_servo = chegou
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)
        self.assertAlmostEqual(controle.situacao().segundos_para_proxima_ronda, 120, delta=1)

    def test_placa_que_aparece_na_espera_e_lida_e_a_espera_continua(self):
        controle, simulador, relogio = montar(base_placa=20, topo_placa=90)
        simulador.placa_presente = False
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)   # parou em 30
        relogio.dormir(30)
        simulador.placa_presente = True   # carreta chegou perto da ponta durante a espera
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        rodar_ate(controle, lambda: controle.estado is Estado.AGUARDANDO)
        restante = controle.situacao().segundos_para_proxima_ronda
        self.assertTrue(0 < restante < 90, restante)   # voltou a esperar so o que faltava


class TestPipelineLento(unittest.TestCase):

    def test_acha_e_confirma_mesmo_com_fps_baixo(self):
        # Caso da bancada (27/10): ~1,4 FPS e 4 quadros descartados apos cada movimento. Cada
        # correcao leva ~3,5 s, e a placa vista na borda durante o trajeto pede varias.
        parametros = dataclasses.replace(PARAMETROS, quadros_descarte_apos_movimento=4, patrulha_tempo_parada_s=1.96)
        controle, simulador, _ = montar(base_placa=95, parametros=parametros, segundos_por_quadro=0.7)
        controle.escolher_modo(Modo.AUTOMATICO)
        rodar_ate(controle, lambda: controle.ultima_confirmada is not None)
        self.assertEqual(controle.ultima_confirmada.placa, "LSN4I49")
