"""
Histórico de placas confirmadas (SQLite), validação do operador e a janela em que uma placa
já lida é ignorada. A validação alimenta a frota de placas recorrentes (placas/frota.py):
✓ confirma a placa registrada; ✗ com a placa correta digitada confirma a placa digitada.
"""
import logging
from dataclasses import dataclass

from ..persistencia.banco import BancoDados
from ..placas.frota import FrotaPlacas
from .tipos import LeituraConfirmada, PontoPatrulha

logger = logging.getLogger(__name__)


@dataclass
class RegistroPlaca:
    """Uma placa confirmada no histórico, com a avaliação do operador."""

    id: int
    leitura: LeituraConfirmada
    validacao: bool | None = None      # operador: True = o modelo acertou, False = errou, None = não avaliou
    placa_correta: str | None = None   # digitada pelo operador ao marcar que errou

    @property
    def placa_validada(self) -> str | None:
        """A placa que a validação aponta como verdadeira (é ela que vai para a frota)."""
        if self.validacao is True:
            return self.leitura.placa
        if self.validacao is False:
            return self.placa_correta
        return None


def _juntar(textos) -> str:
    return ",".join(textos)


def _separar(texto: str) -> tuple[str, ...]:
    return tuple(t for t in texto.split(",") if t)


def _registro(linha) -> RegistroPlaca:
    leitura = LeituraConfirmada(
        placa=linha["placa"],
        horario=linha["horario"],
        votos=linha["votos"],
        total_leituras=linha["total_leituras"],
        posicao=PontoPatrulha(linha["base"], linha["topo"]) if linha["base"] is not None else None,
        leituras=_separar(linha["leituras"]),
        confianca=linha["confianca"],
        imagem_jpeg=linha["imagem"],
        texto_lido=linha["texto_lido"],
        situacao=linha["situacao"],
        candidatos=_separar(linha["candidatos"]),
        certeza_ocr=linha["certeza_ocr"],
    )
    validacao = None if linha["validacao"] is None else bool(linha["validacao"])
    return RegistroPlaca(linha["id"], leitura, validacao, linha["placa_correta"])


class RegistroLeituras:
    """Usado pela thread do controle (registra) e pela API (consulta, valida, altera o tempo): thread-safe."""

    def __init__(self, tempo_ignorar_min: float, banco: BancoDados | None = None, frota: FrotaPlacas | None = None):
        self.tempo_ignorar_min = tempo_ignorar_min
        self.banco = banco or BancoDados()   # sem banco: temporário em memória (testes)
        self.frota = frota or FrotaPlacas(self.banco)
        # Avisados depois de cada placa registrada ou validação gravada (ex.: servidor OPC UA).
        self.ouvintes: list = []

    def _avisar_ouvintes(self) -> None:
        for ouvinte in self.ouvintes:
            try:
                ouvinte()
            except Exception:   # uma saída com defeito não pode impedir o registro da placa
                logger.exception("Falha ao avisar a alteração do histórico")

    def registrar(self, leitura: LeituraConfirmada) -> RegistroPlaca:
        posicao = leitura.posicao
        with self.banco.transacao() as conexao:
            cursor = conexao.execute(
                "INSERT INTO leituras (horario, placa, texto_lido, situacao, candidatos, votos, total_leituras, "
                "leituras, confianca, certeza_ocr, base, topo, imagem) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (leitura.horario, leitura.placa, leitura.texto_lido or leitura.placa, leitura.situacao,
                 _juntar(leitura.candidatos), leitura.votos, leitura.total_leituras, _juntar(leitura.leituras),
                 leitura.confianca, leitura.certeza_ocr, posicao.base if posicao else None, posicao.topo if posicao else None,
                 leitura.imagem_jpeg),
            )
            registro = RegistroPlaca(cursor.lastrowid, leitura)
        self._avisar_ouvintes()
        return registro

    def deve_ignorar(self, placa: str, agora: float) -> bool:
        """
        True se a placa foi confirmada há menos de tempo_ignorar_min: evita ler para
        sempre a mesma carreta estacionada. A patrulha segue para o próximo ponto.
        """
        linha = self.banco.consultar("SELECT MAX(horario) AS ultima FROM leituras WHERE placa = ?", (placa,))[0]
        return linha["ultima"] is not None and agora - linha["ultima"] < self.tempo_ignorar_min * 60

    def definir_tempo_ignorar(self, minutos: float) -> None:
        """Alterado pelo operador (painel/API). Vale para as próximas verificações."""
        if minutos < 0:
            raise ValueError("o tempo para ignorar uma placa não pode ser negativo")
        self.tempo_ignorar_min = minutos

    def historico(self, limite: int = 20) -> list[RegistroPlaca]:
        return [_registro(l) for l in self.banco.consultar("SELECT * FROM leituras ORDER BY id DESC LIMIT ?", (limite,))]

    def obter(self, id_registro: int) -> RegistroPlaca | None:
        linhas = self.banco.consultar("SELECT * FROM leituras WHERE id = ?", (id_registro,))
        return _registro(linhas[0]) if linhas else None

    def validar(self, id_registro: int, correta: bool | None, placa_correta: str | None = None) -> RegistroPlaca | None:
        """
        Avaliação do operador (None desfaz). `placa_correta` só vale com correta=False. A frota
        acompanha: primeiro desfaz o efeito da avaliação anterior desta leitura, depois aplica
        a nova. Devolve None se o registro não existe.
        """
        with self.banco.transacao() as conexao:
            linha = conexao.execute("SELECT * FROM leituras WHERE id = ?", (id_registro,)).fetchone()
            if linha is None:
                return None
            anterior = _registro(linha)
            novo = RegistroPlaca(anterior.id, anterior.leitura, correta, placa_correta if correta is False else None)
            if anterior.placa_validada:
                self.frota.desfazer_validacao(conexao, anterior.placa_validada)
            if novo.placa_validada:
                self.frota.confirmar_por_validacao(conexao, novo.placa_validada, id_registro)
            conexao.execute(
                "UPDATE leituras SET validacao = ?, placa_correta = ? WHERE id = ?",
                (None if correta is None else int(correta), novo.placa_correta, id_registro),
            )
        self._avisar_ouvintes()
        return novo

    def resumo_validacao(self) -> tuple[int, int]:
        """(validadas, acertos) em todo o histórico: a taxa de acerto observada pelo operador."""
        linha = self.banco.consultar(
            "SELECT COUNT(validacao) AS validadas, COALESCE(SUM(validacao), 0) AS acertos FROM leituras")[0]
        return linha["validadas"], linha["acertos"]
