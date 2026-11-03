// Ponto de entrada do painel: liga os módulos aos elementos de templates/index.html.
import { iniciarControle } from "./controle.js";
import { iniciarFrota } from "./frota.js";
import { iniciarHistorico } from "./historico.js";
import { iniciarLog } from "./log.js";
import { iniciarPTZ } from "./ptz.js";

const $ = (seletor) => document.querySelector(seletor);

iniciarLog($("#log"));

iniciarControle({
  botaoModo: $("#modo"),
  valorModo: $("#modo-valor"),
  estado: $("#estado-controle"),
  tempoIgnorar: $("#tempo-ignorar"),
});

const frota = iniciarFrota({
  total: $("#frota-total"),
  texto: $("#frota-texto"),
  arquivo: $("#frota-arquivo"),
  botaoImportar: $("#frota-importar"),
  resultado: $("#frota-resultado"),
  corpo: $("#frota-linhas"),
});

// A validação no histórico pode incluir ou retirar placas da frota.
iniciarHistorico({ corpo: $("#historico-linhas"), resumo: $("#resumo-validacao"), aoMudarFrota: frota.atualizar });

// Abas do card inferior: últimas placas / frota cadastrada.
for (const aba of document.querySelectorAll(".aba")) {
  aba.addEventListener("click", () => {
    for (const outra of document.querySelectorAll(".aba")) outra.classList.toggle("ativa", outra === aba);
    for (const painel of document.querySelectorAll("[data-painel]")) painel.hidden = painel.dataset.painel !== aba.dataset.aba;
  });
}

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
