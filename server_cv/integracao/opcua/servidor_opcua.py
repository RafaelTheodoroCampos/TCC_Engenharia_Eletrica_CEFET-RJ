"""
Servidor OPC UA do HarpiLogix (biblioteca asyncua), consumido pelo Elipse E3.

- Roda em thread própria, com o próprio laço asyncio. Nenhuma chamada de outra thread entra
  no laço: notificar_alteracao() só liga um sinal, e o ciclo de 1 s republica a janela.
  Uma placa nova ou uma correção do operador chega ao E3 em até 1 s.
- Janela publicada: as 6 últimas placas do histórico (modelo_nos.py). O E3 usa o Id como
  chave: Id novo = placa nova; mesmo Id com placa diferente = correção do operador.
- Segurança: Basic256Sha256 com SignAndEncrypt, sem acesso anônimo, um usuário e senha do
  .env. Certificado do servidor gerado na primeira execução (autoassinado). Todos os nós são
  somente leitura: o supervisório não escreve nada no HarpiLogix.
"""
import asyncio
import hmac
import logging
import socket
import threading
from pathlib import Path

from asyncua import Server, ua
from asyncua.crypto.cert_gen import setup_self_signed_certificate
from asyncua.server.user_managers import User, UserManager, UserRole
from cryptography.x509.oid import ExtendedKeyUsageOID

from ...controle.leituras import RegistroLeituras
from ..publicador import PublicadorLeituras, SituacaoSistema
from .modelo_nos import NAMESPACE_URI, NOS, OBJETO_RAIZ, QUANTIDADE_LEITURAS, valores_leituras, valores_sistema

logger = logging.getLogger(__name__)

URI_APLICACAO = "urn:harpilogix:servidor"
TEMPO_MAXIMO_INICIO_S = 30


class _UsuarioUnico(UserManager):
    """Aceita só o usuário e a senha configurados (comparação em tempo constante)."""

    def __init__(self, usuario: str, senha: str):
        self.usuario = usuario
        self.senha = senha

    def get_user(self, iserver, username=None, password=None, certificate=None):
        if (username is not None and hmac.compare_digest(username, self.usuario)
                and hmac.compare_digest(password or "", self.senha)):
            return User(role=UserRole.User)
        return None


class PublicadorOPCUA(PublicadorLeituras):

    def __init__(
        self,
        registro: RegistroLeituras,
        fornecer_situacao,                 # () -> SituacaoSistema
        endpoint: str,
        usuario: str,
        senha: str,
        caminho_certificado: str | Path,
        caminho_chave: str | Path,
        intervalo_s: float = 1.0,
    ):
        if not usuario or not senha:
            raise ValueError("OPC UA sem usuário e senha: configure OPCUA_USUARIO e OPCUA_SENHA no .env")
        self.registro = registro
        self.fornecer_situacao = fornecer_situacao
        self.endpoint = endpoint
        self.usuario = usuario
        self.senha = senha
        self.caminho_certificado = Path(caminho_certificado)
        self.caminho_chave = Path(caminho_chave)
        self.intervalo_s = intervalo_s

        self._alterado = threading.Event()
        self._parar = threading.Event()
        self._pronto = threading.Event()
        self._erro_inicio: BaseException | None = None
        self._thread: threading.Thread | None = None
        self._nos: dict[str, tuple[object, ua.VariantType]] = {}
        self._ultimos_valores: dict[str, object] = {}
        self._heartbeat = 0

    # --- PublicadorLeituras ---

    def iniciar(self) -> "PublicadorOPCUA":
        self._alterado.set()   # primeira publicação: o histórico que já está no banco
        self._thread = threading.Thread(target=lambda: asyncio.run(self._executar()), name="opcua", daemon=True)
        self._thread.start()
        if not self._pronto.wait(TEMPO_MAXIMO_INICIO_S) or self._erro_inicio is not None:
            self.parar()
            raise RuntimeError(f"servidor OPC UA não iniciou em {self.endpoint}") from self._erro_inicio
        logger.info("Servidor OPC UA no ar em %s", self.endpoint)
        return self

    def parar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def notificar_alteracao(self) -> None:
        self._alterado.set()

    # --- thread do servidor ---

    async def _executar(self) -> None:
        try:
            servidor = await self._montar_servidor()
        except Exception as erro:
            self._erro_inicio = erro
            self._pronto.set()
            return
        try:
            async with servidor:
                self._pronto.set()
                while not self._parar.is_set():
                    await self._ciclo()
                    await asyncio.sleep(self.intervalo_s)
        except Exception as erro:   # porta ocupada, por exemplo
            logger.exception("Servidor OPC UA parou")
            if not self._pronto.is_set():
                self._erro_inicio = erro
                self._pronto.set()

    async def _montar_servidor(self) -> Server:
        await self._garantir_certificado()
        servidor = Server(user_manager=_UsuarioUnico(self.usuario, self.senha))
        await servidor.init()
        servidor.set_endpoint(self.endpoint)
        servidor.set_server_name("HarpiLogix")
        await servidor.set_application_uri(URI_APLICACAO)
        servidor.set_security_policy([ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt])
        servidor.set_identity_tokens([ua.UserNameIdentityToken])   # sem anônimo
        await servidor.load_certificate(str(self.caminho_certificado))
        await servidor.load_private_key(str(self.caminho_chave))

        indice = await servidor.register_namespace(NAMESPACE_URI)
        raiz = await servidor.nodes.objects.add_object(ua.NodeId(OBJETO_RAIZ, indice), ua.QualifiedName(OBJETO_RAIZ, indice))
        pastas = {"": raiz}
        for definicao in NOS:
            *partes, nome = definicao.caminho.split(".")
            pai = raiz
            for i in range(len(partes)):
                caminho_pasta = ".".join(partes[: i + 1])
                if caminho_pasta not in pastas:
                    pastas[caminho_pasta] = await pai.add_folder(
                        ua.NodeId(caminho_pasta, indice), ua.QualifiedName(partes[i], indice))
                pai = pastas[caminho_pasta]
            tipo = ua.VariantType[definicao.tipo]
            variavel = await pai.add_variable(
                ua.NodeId(definicao.caminho, indice), ua.QualifiedName(nome, indice),
                ua.Variant(definicao.valor_inicial, tipo))
            await variavel.write_attribute(
                ua.AttributeIds.Description, ua.DataValue(ua.Variant(ua.LocalizedText(definicao.descricao))))
            self._nos[definicao.caminho] = (variavel, tipo)   # somente leitura: nunca set_writable()
        return servidor

    async def _garantir_certificado(self) -> None:
        if self.caminho_certificado.exists() and self.caminho_chave.exists():
            return
        self.caminho_certificado.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Gerando certificado autoassinado do servidor OPC UA em %s", self.caminho_certificado.parent)
        await setup_self_signed_certificate(
            self.caminho_chave, self.caminho_certificado, URI_APLICACAO, socket.gethostname(),
            [ExtendedKeyUsageOID.SERVER_AUTH, ExtendedKeyUsageOID.CLIENT_AUTH],
            {"commonName": "HarpiLogix", "organizationName": "HarpiLogix", "countryName": "BR"},
        )

    async def _ciclo(self) -> None:
        """Um passo de 1 s: saúde sempre; janela de leituras só quando algo mudou."""
        try:
            situacao: SituacaoSistema = self.fornecer_situacao()
            if situacao.video_ok:
                self._heartbeat = (self._heartbeat + 1) % 2**32
            await self._escrever(valores_sistema(self._heartbeat, situacao.video_ok, situacao.automatico))
        except Exception:
            logger.exception("OPC UA: falha ao publicar a saúde do sistema")

        if self._alterado.is_set():
            self._alterado.clear()
            try:
                await self._escrever(valores_leituras(self.registro.historico(QUANTIDADE_LEITURAS)))
            except Exception:
                self._alterado.set()   # tenta de novo no próximo ciclo
                logger.exception("OPC UA: falha ao publicar as leituras")

    async def _escrever(self, valores: dict[str, object]) -> None:
        for caminho, valor in valores.items():
            if self._ultimos_valores.get(caminho, object()) == valor:
                continue   # sem mudança: o E3 não recebe notificação repetida
            variavel, tipo = self._nos[caminho]
            await variavel.write_value(ua.Variant(valor, tipo))
            self._ultimos_valores[caminho] = valor
