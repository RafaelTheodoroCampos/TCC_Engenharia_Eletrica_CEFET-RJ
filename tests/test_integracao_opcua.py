"""
Integração com o Elipse E3 (servidor OPC UA): o contrato publicado e o que o E3 depende dele.
Um cliente OPC UA real (asyncua) faz o papel do E3, com a mesma segurança da planta.
"""
import asyncio
import socket
import tempfile
import unittest
from pathlib import Path

from asyncua import Client, ua
from asyncua.crypto.cert_gen import setup_self_signed_certificate
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256
from cryptography.x509.oid import ExtendedKeyUsageOID

from server_cv.controle.leituras import RegistroLeituras
from server_cv.controle.tipos import LeituraConfirmada, PontoPatrulha
from server_cv.integracao.opcua.modelo_nos import NAMESPACE_URI, valores_leituras
from server_cv.integracao.opcua.servidor_opcua import PublicadorOPCUA
from server_cv.integracao.publicador import SituacaoSistema

USUARIO, SENHA = "e3", "senha-de-teste"
URI_CLIENTE = "urn:teste:e3"


def leitura(placa, horario, certeza_ocr=0.8):
    return LeituraConfirmada(placa, horario, 5, 5, PontoPatrulha(90, 90), (placa,) * 5, confianca=0.9,
                             certeza_ocr=certeza_ocr)


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestJanelaDeLeituras(unittest.TestCase):
    """O que o E3 recebe a partir do histórico, sem servidor."""

    def test_seis_ultimas_mais_recente_primeiro_correcao_e_vazias(self):
        registro = RegistroLeituras(5)
        for i in range(8):
            registro.registrar(leitura(f"AAA{i}A00", 1_000 + i))
        registro.validar(8, False, "FBI5551")   # ✗ do operador com a placa certa

        valores = valores_leituras(registro.historico(6))
        self.assertEqual([valores[f"Leituras.Leitura{n}.Id"] for n in range(1, 7)], [8, 7, 6, 5, 4, 3])
        self.assertEqual(valores["Leituras.Leitura1.Placa"], "FBI5551")
        self.assertEqual(valores["Leituras.Leitura2.Placa"], "AAA6A00")
        self.assertEqual(valores["Leituras.Leitura2.DataHora"].timestamp(), 1_006)
        # Confiança = certeza do OCR; 1 depois que o operador validou (o alerta no E3 se resolve).
        self.assertEqual(valores["Leituras.Leitura2.Confianca"], 0.8)
        self.assertEqual(valores["Leituras.Leitura1.Confianca"], 1.0)

        poucas = valores_leituras(RegistroLeituras(5).historico(6))
        self.assertEqual((poucas["Leituras.Leitura6.Id"], poucas["Leituras.Leitura6.Placa"]), (0, ""))

    def test_saida_com_defeito_nao_impede_o_registro(self):
        registro = RegistroLeituras(5)
        avisos = []
        registro.ouvintes += [lambda: 1 / 0, lambda: avisos.append(1)]
        with self.assertLogs("server_cv.controle.leituras", level="ERROR"):
            registro.registrar(leitura("SFF3J20", 1_000))
            registro.validar(1, True)
        self.assertEqual(len(registro.historico()), 1)
        self.assertEqual(avisos, [1, 1])   # placa nova e validação avisam


class TestServidorOPCUA(unittest.TestCase):
    """Servidor real na porta local; cliente com Basic256Sha256 + usuário, como o E3."""

    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        pki = Path(cls.pasta.name)
        cls.cert_cliente, cls.chave_cliente = pki / "cliente.der", pki / "cliente.pem"
        asyncio.run(setup_self_signed_certificate(
            cls.chave_cliente, cls.cert_cliente, URI_CLIENTE, socket.gethostname(),
            [ExtendedKeyUsageOID.CLIENT_AUTH], {"commonName": "teste-e3"}))

        cls.registro = RegistroLeituras(5)
        cls.registro.registrar(leitura("FEI5551", 1_000, certeza_ocr=0.66))
        cls.video_ok = True
        cls.url = f"opc.tcp://127.0.0.1:{porta_livre()}/harpilogix"
        cls.publicador = PublicadorOPCUA(
            cls.registro, lambda: SituacaoSistema(video_ok=cls.video_ok, automatico=True), cls.url,
            USUARIO, SENHA, pki / "servidor.der", pki / "servidor.pem", intervalo_s=0.2,
        ).iniciar()
        cls.registro.ouvintes.append(cls.publicador.notificar_alteracao)

    @classmethod
    def tearDownClass(cls):
        cls.publicador.parar()
        cls.pasta.cleanup()

    async def _ler(self, caminhos, senha=SENHA, depois=None, espera=0.0):
        cliente = Client(self.url)
        cliente.application_uri = URI_CLIENTE
        cliente.set_user(USUARIO)
        cliente.set_password(senha)
        await cliente.set_security(SecurityPolicyBasic256Sha256, str(self.cert_cliente), str(self.chave_cliente))
        async with cliente:
            indice = await cliente.get_namespace_index(NAMESPACE_URI)
            if depois:
                depois()
            await asyncio.sleep(espera)
            return [await cliente.get_node(ua.NodeId(c, indice)).read_value() for c in caminhos]

    def test_e3_le_a_placa_e_recebe_a_correcao_do_operador(self):
        placa, confianca, id_ = asyncio.run(self._ler(
            ["Leituras.Leitura1.Placa", "Leituras.Leitura1.Confianca", "Leituras.Leitura1.Id"]))
        self.assertEqual((placa, id_), ("FEI5551", 1))
        self.assertAlmostEqual(confianca, 0.66, places=5)

        (corrigida,) = asyncio.run(self._ler(
            ["Leituras.Leitura1.Placa"], depois=lambda: self.registro.validar(1, False, "FBI5551"), espera=1.0))
        self.assertEqual(corrigida, "FBI5551")

    def test_senha_errada_e_recusada(self):
        with self.assertRaises(Exception):
            asyncio.run(self._ler(["Sistema.Estado"], senha="errada"))

    def test_heartbeat_para_sem_video_e_estado_vira_erro(self):
        def sem_video():
            type(self).video_ok = False
        try:
            antes, depois, estado = asyncio.run(self._ler_heartbeat(sem_video))
        finally:
            type(self).video_ok = True
        self.assertEqual(antes, depois)
        self.assertEqual(estado, 3)

    async def _ler_heartbeat(self, desligar_video):
        desligar_video()
        await asyncio.sleep(0.5)
        (antes,) = await self._ler(["Sistema.Heartbeat"])
        await asyncio.sleep(0.6)
        return [antes] + await self._ler(["Sistema.Heartbeat"]) + await self._ler(["Sistema.Estado"])


if __name__ == "__main__":
    unittest.main()
