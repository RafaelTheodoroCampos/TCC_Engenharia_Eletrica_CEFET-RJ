"""
Banco SQLite do HarpiLogix: histórico das placas confirmadas e frota de placas recorrentes.

SQLite vem com o Python (sem dependência nova) e grava tudo num arquivo só
(BANCO_DADOS_CAMINHO, fora do Git). Uma conexão compartilhada, protegida por lock: quem
escreve são a thread do controle (registra placas) e as rotas da API (validação, frota).
"""
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS leituras (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    horario         REAL    NOT NULL,             -- time.time() da confirmação
    placa           TEXT    NOT NULL,             -- placa registrada (depois da resolução pela frota)
    texto_lido      TEXT,                         -- resultado da votação, antes da resolução
    situacao        TEXT    NOT NULL,             -- da_frota | corrigida | a_revisar | nova
    candidatos      TEXT    NOT NULL DEFAULT '',  -- placas da frota próximas, separadas por vírgula
    votos           INTEGER,
    total_leituras  INTEGER,
    leituras        TEXT    NOT NULL DEFAULT '',  -- leituras que entraram na votação, por vírgula
    confianca       REAL,                         -- confiança média do detector
    certeza_ocr     REAL,                         -- certeza do OCR no caractere mais fraco
    base            REAL,
    topo            REAL,
    imagem          BLOB,                         -- zoom digital da placa (JPEG)
    validacao       INTEGER,                      -- operador: 1 acertou, 0 errou, NULL não avaliou
    placa_correta   TEXT                          -- digitada pelo operador ao marcar que errou
);
CREATE INDEX IF NOT EXISTS idx_leituras_placa ON leituras (placa, horario);

CREATE TABLE IF NOT EXISTS frota (
    placa           TEXT    PRIMARY KEY,
    origem          TEXT    NOT NULL,             -- importacao | validacao
    leitura_origem  INTEGER,                      -- validação que incluiu a placa (para desfazer)
    incluida_em     REAL    NOT NULL,
    confirmacoes    INTEGER NOT NULL DEFAULT 0    -- quantas validações do operador apontam para ela
);
"""

# (nome, tipo) das colunas de `leituras` acrescentadas depois da primeira versão do banco.
COLUNAS_NOVAS = (("certeza_ocr", "REAL"),)


class BancoDados:

    def __init__(self, caminho: str | Path = ":memory:"):
        """`:memory:` (padrão) é um banco temporário, usado nos testes."""
        if str(caminho) != ":memory:":
            Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        self._conexao = sqlite3.connect(str(caminho), check_same_thread=False)
        self._conexao.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._conexao.executescript(ESQUEMA)
            self._migrar()

    def _migrar(self) -> None:
        """Colunas criadas depois da primeira versão: bancos antigos as ganham ao abrir."""
        colunas = {linha["name"] for linha in self._conexao.execute("PRAGMA table_info(leituras)")}
        for nome, tipo in COLUNAS_NOVAS:
            if nome not in colunas:
                self._conexao.execute(f"ALTER TABLE leituras ADD COLUMN {nome} {tipo}")
        self._conexao.commit()

    @contextmanager
    def transacao(self):
        """Várias operações de uma vez: tudo ou nada, sem outra thread no meio."""
        with self._lock:
            try:
                yield self._conexao
                self._conexao.commit()
            except Exception:
                self._conexao.rollback()
                raise

    def consultar(self, sql: str, parametros=()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conexao.execute(sql, parametros).fetchall()
