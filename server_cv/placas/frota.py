"""
Frota de placas recorrentes: as carretas que voltam ao ciclo logístico.

Uma placa entra na frota de dois jeitos: importada pelo operador (aba "Frota" do painel)
ou validada no histórico (✓, ou ✗ com a placa correta digitada). A frota é a referência
para a resolução das leituras (placas/resolucao.py).
"""
import time
from dataclasses import dataclass

from ..ocr.formato_placa import normalizar_digitada
from ..persistencia.banco import BancoDados

ORIGEM_IMPORTACAO = "importacao"
ORIGEM_VALIDACAO = "validacao"


@dataclass(frozen=True)
class PlacaFrota:
    placa: str
    origem: str
    incluida_em: float
    confirmacoes: int   # validações do operador que apontam para ela


@dataclass(frozen=True)
class ResultadoImportacao:
    adicionadas: list[str]
    ja_existiam: list[str]
    invalidas: list[str]


class FrotaPlacas:

    def __init__(self, banco: BancoDados, relogio=time.time):
        self.banco = banco
        self.relogio = relogio

    def placas(self) -> set[str]:
        return {linha["placa"] for linha in self.banco.consultar("SELECT placa FROM frota")}

    def contem(self, placa: str) -> bool:
        return bool(self.banco.consultar("SELECT 1 FROM frota WHERE placa = ?", (placa,)))

    def listar(self) -> list[PlacaFrota]:
        return [PlacaFrota(l["placa"], l["origem"], l["incluida_em"], l["confirmacoes"])
                for l in self.banco.consultar("SELECT * FROM frota ORDER BY placa")]

    def importar(self, textos: list[str]) -> ResultadoImportacao:
        """Placas digitadas ou de um arquivo; formato inválido é recusado, repetidas são ignoradas."""
        adicionadas, ja_existiam, invalidas = [], [], []
        with self.banco.transacao() as conexao:
            for texto in textos:
                if not str(texto).strip():
                    continue
                placa = normalizar_digitada(texto)
                if placa is None:
                    invalidas.append(str(texto).strip())
                elif placa in adicionadas or conexao.execute("SELECT 1 FROM frota WHERE placa = ?", (placa,)).fetchone():
                    ja_existiam.append(placa)
                else:
                    conexao.execute("INSERT INTO frota (placa, origem, incluida_em) VALUES (?, ?, ?)",
                                    (placa, ORIGEM_IMPORTACAO, self.relogio()))
                    adicionadas.append(placa)
        return ResultadoImportacao(adicionadas, ja_existiam, invalidas)

    def remover(self, placa: str) -> bool:
        with self.banco.transacao() as conexao:
            return conexao.execute("DELETE FROM frota WHERE placa = ?", (placa,)).rowcount > 0

    # --- Usados pela validação do operador (controle/leituras.py), dentro da mesma transação ---

    def confirmar_por_validacao(self, conexao, placa: str, id_leitura: int) -> None:
        """Validação apontou esta placa: entra na frota (se não estava) e soma uma confirmação."""
        conexao.execute(
            "INSERT INTO frota (placa, origem, leitura_origem, incluida_em) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (placa) DO NOTHING",
            (placa, ORIGEM_VALIDACAO, id_leitura, self.relogio()),
        )
        conexao.execute("UPDATE frota SET confirmacoes = confirmacoes + 1 WHERE placa = ?", (placa,))

    def desfazer_validacao(self, conexao, placa: str) -> None:
        """
        Desfaz o efeito de uma validação: tira a confirmação e, se a placa só estava na frota
        por validações e não sobrou nenhuma, remove a placa (um clique errado não contamina a
        frota). Placa importada pelo operador nunca sai por aqui.
        """
        conexao.execute("UPDATE frota SET confirmacoes = MAX(0, confirmacoes - 1) WHERE placa = ?", (placa,))
        conexao.execute("DELETE FROM frota WHERE placa = ? AND origem = ? AND confirmacoes = 0",
                        (placa, ORIGEM_VALIDACAO))
