// Controle autônomo no cabeçalho: modo (botão), estado e tempo para ignorar placa já lida.
import { definirTempoIgnorar, escolherModo, obterControle } from "./api.js";
import { log } from "./log.js";

const INTERVALO_MS = 1000;
const ESTADOS = {
  patrulha: "Patrulhando",
  aguardando: "Próxima ronda",
  centralizando: "Centralizando",
  lendo: "Lendo placa",
  confirmada: "Placa confirmada",
};

function minutosSegundos(segundos) {
  const total = Math.ceil(segundos);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function textoDoEstado(dados) {
  if (dados.modo_escolhido === "manual") return "Manual";
  if (dados.modo_efetivo === "manual") return `Pausado (${minutosSegundos(dados.segundos_para_retorno || 0)})`;
  if (dados.estado === "aguardando") return `Próxima ronda em ${minutosSegundos(dados.segundos_para_proxima_ronda || 0)}`;
  return ESTADOS[dados.estado] || dados.estado;
}

export function iniciarControle({ botaoModo, valorModo, estado, tempoIgnorar }) {
  let situacao = null;
  let ultimaConfirmada;   // undefined até a primeira consulta: não registra confirmações antigas no log

  function mostrar(dados) {
    situacao = dados;
    const automatico = dados.modo_escolhido === "automatico";
    valorModo.textContent = automatico ? "Automático" : "Manual";
    botaoModo.classList.toggle("ativo", automatico);
    estado.textContent = textoDoEstado(dados);
    if (document.activeElement !== tempoIgnorar) tempoIgnorar.value = dados.tempo_ignorar_placa_min;

    const confirmada = dados.ultima_confirmada;
    const horario = confirmada ? confirmada.horario : null;
    if (ultimaConfirmada !== undefined && horario && horario !== ultimaConfirmada) {
      log(`Placa confirmada: ${confirmada.placa} (${confirmada.votos}/${confirmada.total_leituras} votos)`, "ok");
    }
    ultimaConfirmada = horario;
  }

  async function atualizar() {
    try {
      const { ok, dados } = await obterControle();
      if (ok) mostrar(dados);
    } catch (e) {
      estado.textContent = "Sem conexão";
    }
  }

  botaoModo.addEventListener("click", async () => {
    const novo = situacao && situacao.modo_escolhido === "automatico" ? "manual" : "automatico";
    log(`Enviando POST /controle/modo modo=${novo}`, "cmd");
    try {
      const { ok, dados } = await escolherModo(novo);
      if (ok) {
        log(`OK: modo ${novo}`, "ok");
        mostrar(dados);
      } else {
        log(`Erro: ${dados.erro}`, "err");
      }
    } catch (e) {
      log("Falha na requisição: " + e, "err");
    }
  });

  tempoIgnorar.addEventListener("change", async () => {
    const minutos = parseFloat(tempoIgnorar.value);
    log(`Enviando POST /controle/tempo-ignorar minutos=${minutos}`, "cmd");
    try {
      const { ok, dados } = await definirTempoIgnorar(minutos);
      if (ok) {
        log(`OK: placa já lida ignorada por ${minutos} min`, "ok");
        mostrar(dados);
      } else {
        log(`Erro: ${dados.erro}`, "err");
      }
    } catch (e) {
      log("Falha na requisição: " + e, "err");
    }
  });

  atualizar();
  setInterval(atualizar, INTERVALO_MS);
}
