// Ponto de entrada do painel: liga os módulos aos elementos de templates/index.html.
import { iniciarControle } from "./controle.js";
import { iniciarLog } from "./log.js";
import { iniciarPlaca } from "./placa.js";
import { iniciarPTZ } from "./ptz.js";

const $ = (seletor) => document.querySelector(seletor);

iniciarLog($("#log"));

iniciarPlaca({ caixa: $("#placa-caixa"), texto: $("#placa-texto") });

iniciarControle({
  botaoModo: $("#modo"),
  valorModo: $("#modo-valor"),
  estado: $("#estado-controle"),
  tempoIgnorar: $("#tempo-ignorar"),
});

iniciarPTZ({
  passo: $("#passo"),
  posicao: { base: $("#base-atual"), topo: $("#topo-atual") },
  botoes: [
    { el: $(".dpad .left"), eixo: "base", sinal: -1 },
    { el: $(".dpad .right"), eixo: "base", sinal: 1 },
    { el: $(".dpad .up"), eixo: "topo", sinal: -1 },
    { el: $(".dpad .down"), eixo: "topo", sinal: 1 },
  ],
});
