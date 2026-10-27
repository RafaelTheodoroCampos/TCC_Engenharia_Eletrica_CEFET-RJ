// Última placa lida, acima do D-pad. Quando a câmera deixa de ver a placa,
// a última leitura continua visível, esmaecida (classe "antiga").
import { obterDeteccao } from "./api.js";

const INTERVALO_MS = 500;

export function iniciarPlaca({ caixa, texto }) {
  async function atualizar() {
    try {
      const { ok, dados } = await obterDeteccao();
      const lida = ok && dados.placa_detectada && dados.texto;
      if (lida) texto.textContent = dados.texto;
      caixa.classList.toggle("antiga", !lida);
    } catch (e) {
      caixa.classList.add("antiga");
    }
  }

  atualizar();
  setInterval(atualizar, INTERVALO_MS);
}
