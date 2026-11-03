"""Nucleo puro do controle autonomo: geometria, controlador P, patrulha, votacao, registro e modo."""
import dataclasses
import unittest

from server_cv.controle.controlador_p import ControladorProporcional
from server_cv.controle.geometria import erro_em_pixels, pixels_para_graus
from server_cv.controle.leituras import RegistroLeituras
from server_cv.controle.modo import ArbitroModo
from server_cv.controle.parametros import ParametrosControle, ler_pontos
from server_cv.controle.patrulha import RotaPatrulha
from server_cv.controle.tipos import ErroImagem, LeituraConfirmada, Modo, PontoPatrulha
from server_cv.controle.votacao import VotacaoPlaca
from server_cv.roi.tipos import BoundingBox

LARGURA, ALTURA = 1280, 960

PARAMETROS = ParametrosControle(
    kp=0.7, zona_morta=0.05, margem_leitura=0.05, passo_maximo_graus=10,
    graus_por_pixel_base=0.04, graus_por_pixel_topo=0.04,
    max_correcoes=8, tempo_maximo_centralizar_s=20, quadros_para_perder=3,
    quadros_descarte_apos_movimento=1,
    ptz_base_min=0, ptz_base_max=180, ptz_topo_min=0, ptz_topo_max=180,
    patrulha_base_min=30, patrulha_base_max=150, patrulha_passo_graus=35,
    patrulha_topo_min=90, patrulha_topo_max=90, patrulha_passo_topo_graus=25,
    patrulha_velocidade_graus_s=20, patrulha_tempo_parada_s=1.0, patrulha_intervalo_s=120, patrulha_pontos=(),
    votacao_leituras=5, votacao_minimo_concordancia=3,
    tempo_ignorar_placa_min=5, tempo_retorno_automatico_s=120, frota_confianca_caractere_max=0.9,
)


def caixa_centrada_em(x, y, largura=200, altura=60):
    return BoundingBox(int(x - largura / 2), int(y - altura / 2), int(x + largura / 2), int(y + altura / 2), 0.9, "placa")


class TestGeometria(unittest.TestCase):

    def test_placa_cortada_na_borda_puxa_para_a_borda(self):
        # So o pedaco visivel (x de 1200 a 1280): o centro dele ja fica a direita.
        erro = erro_em_pixels(BoundingBox(1200, 450, 1280, 510, 0.4, "placa"), LARGURA, ALTURA)
        self.assertGreater(erro.x, 0)

    def test_pixels_para_graus_respeita_o_sinal_da_calibracao(self):
        erro = ErroImagem(100, -50)
        self.assertEqual(pixels_para_graus(erro, 0.04, 0.04).delta_base, 4.0)
        invertido = pixels_para_graus(erro, -0.04, 0.04)   # eixo invertido na calibracao
        self.assertEqual(invertido.delta_base, -4.0)
        self.assertEqual(invertido.delta_topo, -2.0)



class TestControladorProporcional(unittest.TestCase):

    def setUp(self):
        self.controlador = ControladorProporcional(PARAMETROS)

    def test_saturacao(self):
        correcao = self.controlador.calcular(ErroImagem(-600, 450), LARGURA, ALTURA)
        self.assertEqual((correcao.delta_base, correcao.delta_topo), (-10, 10))

    def test_converge_mesmo_com_calibracao_errada_se_kp_g_menor_que_2(self):
        # g = graus/pixel estimado / real. Simula "olha e move": cada correcao muda o
        # erro real em (delta / graus_por_pixel_real) pixels. Com Kp = 0,7: g = 2,5 da
        # Kp*g = 1,75 (converge oscilando); g = 3 da 2,1 (nao converge).
        for g, deve_convergir in ((0.5, True), (1.0, True), (2.5, True), (3.0, False)):
            with self.subTest(g=g):
                real = PARAMETROS.graus_por_pixel_base / g
                erro_x, convergiu = 400.0, False
                for _ in range(30):
                    correcao = self.controlador.calcular(ErroImagem(erro_x, 0), LARGURA, ALTURA)
                    if correcao is None:
                        convergiu = True
                        break
                    erro_x -= correcao.delta_base / real
                self.assertEqual(convergiu, deve_convergir)


class TestRotaPatrulha(unittest.TestCase):

    def test_grade_em_serpentina_com_ida_e_volta(self):
        rota = RotaPatrulha.grade(30, 150, 60.5, 75, 120, 27.6)
        self.assertEqual([(p.base, p.topo) for p in rota.pontos], [
            (30, 75), (90, 75), (150, 75),          # passos <= configurados, pontas incluidas
            (150, 97.5), (90, 97.5), (30, 97.5),    # a linha seguinte volta pelo outro lado
            (30, 120), (90, 120), (150, 120),
        ])
        visitados = [rota.proximo() for _ in range(len(rota.ronda))]
        self.assertTrue(rota.ronda_concluida)
        self.assertEqual(visitados, rota.pontos + rota.pontos[::-1])   # cada ponto duas vezes
        rota.reiniciar()
        self.assertEqual(rota.proximo(), rota.pontos[0])

    def test_lista_manual_tem_prioridade_sobre_a_grade(self):
        parametros = dataclasses.replace(PARAMETROS, patrulha_pontos=ler_pontos("40:90;140:85"))
        rota = RotaPatrulha.dos_parametros(parametros)
        self.assertEqual(rota.pontos, [PontoPatrulha(40, 90), PontoPatrulha(140, 85)])
        self.assertEqual(len(RotaPatrulha.dos_parametros(PARAMETROS).pontos), 5)


class TestVotacao(unittest.TestCase):

    def test_consenso_por_caractere_com_erros_em_posicoes_diferentes(self):
        votacao = VotacaoPlaca(5, 3)
        for leitura in ("ORD3012", "QRD3O12", "QRD3012", "QRB3012", "QRD3012"):
            votacao.adicionar(leitura)
        self.assertTrue(votacao.completa)
        self.assertEqual(votacao.resultado(), ("QRD3012", 4))

    def test_sem_consenso(self):
        votacao = VotacaoPlaca(5, 3)
        for leitura in ("ABC1D23", "XYZ9W87", "ABC1D23", "QWE4R56", "XYZ9W87"):
            votacao.adicionar(leitura)
        self.assertIsNone(votacao.resultado())



class TestRegistroLeituras(unittest.TestCase):

    def _confirmada(self, placa, horario):
        return LeituraConfirmada(placa, horario, 5, 5, PontoPatrulha(90, 90))

    def test_ignora_placa_ja_lida_dentro_do_tempo(self):
        registro = RegistroLeituras(tempo_ignorar_min=5)
        registro.registrar(self._confirmada("LSN4I49", horario=1000))
        self.assertTrue(registro.deve_ignorar("LSN4I49", agora=1000 + 4 * 60))
        self.assertFalse(registro.deve_ignorar("LSN4I49", agora=1000 + 6 * 60))
        self.assertFalse(registro.deve_ignorar("ABC1D23", agora=1001))

    def test_operador_altera_o_tempo(self):
        registro = RegistroLeituras(tempo_ignorar_min=5)
        registro.registrar(self._confirmada("LSN4I49", horario=1000))
        registro.definir_tempo_ignorar(1)
        self.assertFalse(registro.deve_ignorar("LSN4I49", agora=1000 + 2 * 60))
        with self.assertRaises(ValueError):
            registro.definir_tempo_ignorar(-1)



class TestArbitroModo(unittest.TestCase):

    def setUp(self):
        self.arbitro = ArbitroModo(tempo_retorno_s=120)

    def test_dpad_pausa_o_automatico_e_volta_apos_2_minutos(self):
        self.arbitro.escolher(Modo.AUTOMATICO)
        self.arbitro.comando_manual(agora=100)
        self.assertIs(self.arbitro.modo_efetivo(100 + 119), Modo.MANUAL)
        self.assertAlmostEqual(self.arbitro.segundos_para_retorno(100 + 20), 100)
        self.assertIs(self.arbitro.modo_efetivo(100 + 121), Modo.AUTOMATICO)
        self.assertIsNone(self.arbitro.segundos_para_retorno(100 + 121))

    def test_cada_comando_reinicia_a_contagem(self):
        self.arbitro.escolher(Modo.AUTOMATICO)
        self.arbitro.comando_manual(agora=0)
        self.arbitro.comando_manual(agora=100)
        self.assertIs(self.arbitro.modo_efetivo(150), Modo.MANUAL)

    def test_manual_escolhido_no_botao_nao_volta_sozinho(self):
        self.arbitro.escolher(Modo.MANUAL)
        self.arbitro.comando_manual(agora=0)
        self.assertIs(self.arbitro.modo_efetivo(10_000), Modo.MANUAL)
        self.assertIsNone(self.arbitro.segundos_para_retorno(10))


if __name__ == "__main__":
    unittest.main()
