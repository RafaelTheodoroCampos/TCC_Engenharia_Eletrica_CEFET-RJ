// Controle manual do PTZ: D-pad, setas do teclado e posição dos servos.
import { moverRelativo, obterStatus } from "./api.js";
import { log } from "./log.js";

// Limites de cada eixo: vêm do /status (min, max) do servidor, que recusa qualquer comando
// que passaria deles. O botão desabilita quando o PRÓXIMO passo passaria do limite.
const limites = { base: [0, 180], topo: [0, 180] };
const PASSO_PADRAO = 5;
const INTERVALO_STATUS_MS = 1000;
// Enquanto um eixo se move, consulta /status mais rápido para liberar os botões logo que o movimento termina.
const INTERVALO_STATUS_RAPIDO_MS = 150;

const TECLAS = {
  ArrowLeft: ["base", -1],
  ArrowRight: ["base", 1],
  ArrowUp: ["topo", -1],
  ArrowDown: ["topo", 1],
};

export function iniciarPTZ({ passo, posicao, botoes }) {
  const atual = { base: null, topo: null };
  // Enquanto travado[eixo] for true, o eixo não aceita novo comando: espera o
  // loop do Pi (controlador() em servo_controller.py) chegar ao alvo, para
  // não sobrepor movimentos.
  const travado = { base: false, topo: false };
  let pollRapido = null;

  function passaDoLimite(eixo, sinal) {
    const [minimo, maximo] = limites[eixo];
    const alvo = atual[eixo] + sinal * (parseInt(passo.value, 10) || PASSO_PADRAO);
    return atual[eixo] === null || alvo < minimo || alvo > maximo;
  }

  function atualizarBotoes() {
    for (const { el, eixo, sinal } of botoes) {
      el.disabled = travado[eixo] || passaDoLimite(eixo, sinal);
    }
  }

  async function atualizarStatus() {
    try {
      const { dados } = await obterStatus();
      for (const eixo of ["base", "topo"]) {
        atual[eixo] = dados[eixo].atual;
        if (dados[eixo].min !== undefined) limites[eixo] = [dados[eixo].min, dados[eixo].max];
        posicao[eixo].textContent = dados[eixo].atual;
        if (dados[eixo].atual === dados[eixo].alvo) travado[eixo] = false;
      }
      atualizarBotoes();
    } catch (e) {
      log("Falha ao consultar /status: " + e, "err");
    }
  }

  function garantirPollRapido() {
    if (pollRapido) return;
    pollRapido = setInterval(async () => {
      await atualizarStatus();
      if (!travado.base && !travado.topo) {
        clearInterval(pollRapido);
        pollRapido = null;
      }
    }, INTERVALO_STATUS_RAPIDO_MS);
  }

  // Um único POST por gesto com o delta total: o Pi já rampa a posição até o
  // alvo (passo de 1° a cada 10 ms), então não faz sentido fatiar o movimento
  // em várias chamadas daqui.
  async function mover(eixo, sinal) {
    if (travado[eixo] || passaDoLimite(eixo, sinal)) return;
    travado[eixo] = true;
    atualizarBotoes();
    garantirPollRapido();

    const delta = sinal * (parseInt(passo.value, 10) || PASSO_PADRAO);
    log(`Enviando POST /${eixo}/relativo delta=${delta}`, "cmd");
    try {
      const { dados } = await moverRelativo(eixo, delta);
      if (dados.ok) {
        log(`OK: ${eixo} movido ${delta > 0 ? "+" : ""}${delta}°`, "ok");
      } else {
        log(`Erro: ${dados.erro}`, "err");
      }
    } catch (e) {
      log("Falha na requisição: " + e, "err");
    }
    atualizarStatus();
  }

  for (const { el, eixo, sinal } of botoes) {
    el.addEventListener("click", (ev) => {
      ev.preventDefault();
      mover(eixo, sinal);
    });
  }

  document.addEventListener("keydown", (ev) => {
    // Setas dentro de um campo (ex.: o passo) editam o campo, não movem a câmera.
    if (ev.target.closest("input, textarea")) return;
    if (TECLAS[ev.key] && !ev.repeat) {
      ev.preventDefault();
      mover(...TECLAS[ev.key]);
    }
  });

  atualizarStatus();
  setInterval(atualizarStatus, INTERVALO_STATUS_MS);
}
