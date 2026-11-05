"""
Modelo de informação publicado pelo servidor OPC UA do HarpiLogix: o CONTRATO com o Elipse E3.

Mudar um nome, tipo ou código aqui quebra os tags já configurados no supervisório. Toda
mudança precisa ser combinada com quem mantém o E3 (e anotada no README desta pasta).

Endereço de cada nó: ns=<índice de NAMESPACE_URI>;s=<caminho>  (ex.: s=Leituras.Leitura1.Placa).
NodeId em texto para o tag do E3 ficar legível e estável entre reinícios.

Só o essencial vai ao supervisório (placa, data e hora, confiança); o detalhe (texto lido,
votos, imagem, situação na frota) fica no banco do HarpiLogix. Todos os nós são somente leitura.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import IntEnum

NAMESPACE_URI = "urn:harpilogix"
OBJETO_RAIZ = "HarpiLogix"

# Janela publicada: Leitura1 é a mais recente. Uma correção do operador (✗ com a placa certa)
# reescreve a posição daquela leitura enquanto ela estiver entre as 6 últimas.
QUANTIDADE_LEITURAS = 6

# Posição vazia (menos de 6 placas no histórico): Id 0, placa vazia, data no início da época Unix.
DATA_VAZIA = datetime(1970, 1, 1, tzinfo=timezone.utc)


class EstadoSistema(IntEnum):
    """Sistema.Estado: o que o supervisório mostra e usa para alarmar."""

    MANUAL = 1       # operador no D-pad; não procura placas sozinho
    AUTOMATICO = 2   # patrulha e leitura autônomas
    ERRO = 3         # sem vídeo ou processamento parado (o heartbeat também para)


@dataclass(frozen=True)
class DefinicaoNo:
    caminho: str       # "Pasta.Nome" ou "Pasta.Sub.Nome"
    tipo: str          # nome do VariantType do OPC UA
    descricao: str
    valor_inicial: object


def _nos_leitura(posicao: int) -> tuple[DefinicaoNo, ...]:
    pasta = f"Leituras.Leitura{posicao}"
    return (
        DefinicaoNo(f"{pasta}.Id", "UInt32",
                    "Id da leitura no histórico do HarpiLogix (0 = posição vazia). Chave para atualizar o registro no E3.", 0),
        DefinicaoNo(f"{pasta}.Placa", "String", "Placa registrada; a placa certa, se o operador corrigiu.", ""),
        DefinicaoNo(f"{pasta}.DataHora", "DateTime", "Instante da confirmação da placa (UTC).", DATA_VAZIA),
        DefinicaoNo(f"{pasta}.Confianca", "Float",
                    "Certeza do OCR no caractere mais fraco (0 a 1); 1 depois que o operador validou a placa.", 0.0),
    )


NOS: tuple[DefinicaoNo, ...] = (
    DefinicaoNo("Sistema.Heartbeat", "UInt32",
                "Soma 1 por segundo enquanto chegam quadros novos. Parado = sistema sem vídeo ou travado.", 0),
    DefinicaoNo("Sistema.Estado", "Int16", "1 manual, 2 automático, 3 erro.", int(EstadoSistema.MANUAL)),
    *(no for posicao in range(1, QUANTIDADE_LEITURAS + 1) for no in _nos_leitura(posicao)),
)


def valores_leituras(registros) -> dict[str, object]:
    """
    Valores da janela de leituras a partir do histórico (RegistroPlaca, mais recente primeiro).
    Posições sem registro ficam vazias, para o E3 nunca ver resto de uma publicação anterior.
    """
    valores = {}
    for posicao in range(1, QUANTIDADE_LEITURAS + 1):
        pasta = f"Leituras.Leitura{posicao}"
        registro = registros[posicao - 1] if posicao <= len(registros) else None
        if registro is None:
            valores.update({f"{pasta}.Id": 0, f"{pasta}.Placa": "", f"{pasta}.DataHora": DATA_VAZIA,
                            f"{pasta}.Confianca": 0.0})
            continue
        leitura = registro.leitura
        valores.update({
            f"{pasta}.Id": registro.id,
            # ✗ com a placa certa digitada: o E3 passa a receber a placa corrigida.
            f"{pasta}.Placa": registro.placa_correta if registro.validacao is False and registro.placa_correta
            else leitura.placa,
            f"{pasta}.DataHora": datetime.fromtimestamp(leitura.horario, timezone.utc),
            f"{pasta}.Confianca": confianca_publicada(registro),
        })
    return valores


def confianca_publicada(registro) -> float:
    """
    O que o E3 usa para pedir validação ao operador: a certeza do OCR no caractere mais fraco.
    Placa validada pelo operador (✓, ou ✗ com a placa certa digitada) vale 1: o alerta se
    resolve com a validação. Sem certeza registrada (leituras antigas), 0: pede validação.
    """
    if registro.validacao is True or (registro.validacao is False and registro.placa_correta):
        return 1.0
    return float(registro.leitura.certeza_ocr or 0.0)


def valores_sistema(heartbeat: int, video_ok: bool, automatico: bool) -> dict[str, object]:
    if not video_ok:
        estado = EstadoSistema.ERRO
    else:
        estado = EstadoSistema.AUTOMATICO if automatico else EstadoSistema.MANUAL
    return {"Sistema.Heartbeat": heartbeat, "Sistema.Estado": int(estado)}
