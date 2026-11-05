# Integração com o supervisório (OPC UA → Elipse E3)

O HarpiLogix é **servidor OPC UA** e o **Elipse E3 é o cliente**. O sistema de visão não
escreve nada no CLP da planta, e o E3 não escreve nada no HarpiLogix: todos os nós são
somente leitura. O E3 lê as placas e decide o que fazer com elas.

```
Pi (servos + vídeo) ──HTTP──> server_cv (detecção, OCR, controle, SQLite)
                                   │
                                   └── servidor OPC UA :4840 ──> Elipse E3 ──> (CLP, já existente)
```

Só o essencial vai ao E3 (placa, data e hora, confiança). O detalhe (texto lido, votos,
situação na frota, imagem, validação) fica no banco do HarpiLogix.

## Contrato (`opcua/modelo_nos.py`)

Endereço: `ns=<índice de urn:harpilogix>;s=<caminho>`, por exemplo `s=Leituras.Leitura1.Placa`.

| Nó | Tipo | Conteúdo |
|---|---|---|
| `Sistema.Heartbeat` | UInt32 | +1 por segundo **só enquanto chegam quadros novos** |
| `Sistema.Estado` | Int16 | 1 manual, 2 automático, 3 erro (sem vídeo ou processamento parado) |
| `Leituras.LeituraN.Id` (N = 1 a 6) | UInt32 | id da leitura no histórico; 0 = posição vazia |
| `Leituras.LeituraN.Placa` | String | placa registrada; a placa certa, se o operador corrigiu |
| `Leituras.LeituraN.DataHora` | DateTime | confirmação da placa (UTC) |
| `Leituras.LeituraN.Confianca` | Float | certeza do OCR no caractere mais fraco (0 a 1); **1 depois que o operador validou** |

`Leitura1` é a mais recente. A janela é republicada em até 1 s depois de uma placa nova ou de
uma validação do operador.

## Como o E3 deve tratar a janela

O **Id é a chave**:
- Id que o E3 ainda não tem → placa nova: inserir;
- Id que o E3 já tem, com placa diferente → correção do operador (✗ com a placa certa): atualizar.

Assim, o E3 pode reler as 6 posições a qualquer momento sem duplicar registros, e uma correção
chega enquanto a leitura estiver entre as 6 últimas.

## Alerta de validação no E3

`Confianca` é a certeza do OCR no caractere mais fraco da placa (basta um caractere errado para
a placa estar errada). Sugestão: o E3 pede validação ao operador abaixo de um limiar (ex.: 0,90,
o mesmo limiar de dúvida usado na correção pela frota). Quando o operador valida no painel
(✓, ou ✗ com a placa certa), a confiança publicada vira 1 e o alerta se resolve. Leituras
gravadas antes da coluna `certeza_ocr` saem com 0 (pedem validação).

## Saúde

O E3 deve alarmar se o `Heartbeat` ficar parado (sugestão: 10 s), se `Estado = 3` ou se a
conexão cair. Isso cobre o caso em que o processamento trava sem derrubar o servidor.

## Configuração (`server_cv/.env`)

```
OPCUA_HABILITADO=true
OPCUA_ENDPOINT=opc.tcp://0.0.0.0:4840/harpilogix
OPCUA_USUARIO=<usuário do E3>
OPCUA_SENHA=<senha>
```

Sem usuário e senha o servidor não sobe (o painel continua funcionando e o erro aparece no log).

## Segurança

- Política `Basic256Sha256`, modo `SignAndEncrypt`; acesso anônimo desativado; um usuário e senha.
- Certificado do servidor autoassinado, gerado na primeira execução em `server_cv/dados/pki/`
  (fora do Git). No E3, aceitar esse certificado como confiável.
- **Limitação atual:** o servidor aceita qualquer certificado de cliente; o controle de acesso é
  o usuário e a senha. Lista de certificados confiáveis fica para a instalação na planta.
- Na planta: servidor na rede de automação (OT), porta 4840 liberada só para o servidor do E3.

## No E3 (a confirmar com a documentação da Elipse)

- Driver cliente OPC UA apontando para `opc.tcp://<ip-do-servidor>:4840/harpilogix`, política
  `Basic256Sha256 - SignAndEncrypt`, usuário e senha do `.env`.
- Tags para os nós acima.
- Script na mudança dos tags de `Leituras` aplicando a regra do Id.

## Teste na bancada

UaExpert (Unified Automation, gratuito) no lugar do E3: conectar com a mesma política e usuário,
navegar em `Objects/HarpiLogix` e acompanhar `Leituras` enquanto valida placas no painel.
Testes automatizados: `tests/test_integracao_opcua.py` (cliente OPC UA real com a mesma segurança).
