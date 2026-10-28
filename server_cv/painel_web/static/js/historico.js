// Últimas placas confirmadas (card inferior) e a validação do operador: o modelo acertou?
import { obterLeituras, validarLeitura } from "./api.js";
import { log } from "./log.js";

const INTERVALO_MS = 2000;
const QUANTIDADE = 5;

function horario(iso) {
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
  });
}

function celula(...filhos) {
  const td = document.createElement("td");
  td.append(...filhos);
  return td;
}

function texto(conteudo, classe) {
  const span = document.createElement("span");
  if (classe) span.className = classe;
  span.textContent = conteudo;
  return span;
}

function textoResumo({ validadas, acertos }) {
  if (!validadas) return "Nenhuma avaliada";
  return `${acertos} de ${validadas} acertos (${Math.round((100 * acertos) / validadas)}%)`;
}

export function iniciarHistorico({ corpo, resumo }) {
  let ultimoConteudo = null;

  function imagem(item) {
    if (!item.imagem_url) return texto("—");
    const link = document.createElement("a");
    link.href = item.imagem_url;
    link.target = "_blank";
    const img = document.createElement("img");
    img.src = item.imagem_url;
    img.alt = `Zoom digital da placa ${item.placa}`;
    img.loading = "lazy";
    link.append(img);
    return link;
  }

  function botoesValidacao(item) {
    const caixa = document.createElement("div");
    caixa.className = "validacao";
    for (const [correta, simbolo, classe, dica] of [
      [true, "✓", "acerto", "O modelo acertou a placa"],
      [false, "✗", "erro", "O modelo errou a placa"],
    ]) {
      const botao = document.createElement("button");
      botao.type = "button";
      botao.className = classe + (item.validacao === correta ? " escolhido" : "");
      botao.textContent = simbolo;
      botao.title = item.validacao === correta ? "Clique de novo para desfazer" : dica;
      // Clicar no botão já escolhido desfaz a avaliação.
      botao.addEventListener("click", () => validar(item, item.validacao === correta ? null : correta));
      caixa.append(botao);
    }
    return caixa;
  }

  function linha(item) {
    const tr = document.createElement("tr");
    const confianca = item.confianca === null ? "—" : `${Math.round(item.confianca * 100)}%`;
    tr.append(
      celula(texto(horario(item.horario))),
      celula(texto(item.placa, "placa")),
      celula(texto(confianca), texto(`${item.votos}/${item.total_leituras} votos`, "detalhe")),
      celula(imagem(item)),
      celula(botoesValidacao(item)),
    );
    return tr;
  }

  function renderizar(dados) {
    // Só redesenha quando algo mudou: as miniaturas não piscam a cada consulta.
    const conteudo = JSON.stringify(dados);
    if (conteudo === ultimoConteudo) return;
    ultimoConteudo = conteudo;

    resumo.textContent = textoResumo(dados.resumo);
    if (!dados.leituras.length) {
      const vazio = celula(texto("Nenhuma placa confirmada ainda."));
      vazio.colSpan = 5;
      vazio.className = "vazio";
      corpo.replaceChildren(document.createElement("tr"));
      corpo.firstChild.append(vazio);
      return;
    }
    corpo.replaceChildren(...dados.leituras.map(linha));
  }

  async function atualizar() {
    try {
      const { ok, dados } = await obterLeituras(QUANTIDADE);
      if (ok) renderizar(dados);
    } catch (e) {
      // painel sem conexão: o badge de estado já avisa
    }
  }

  async function validar(item, correta) {
    const descricao = correta === null ? "avaliação desfeita" : correta ? "acertou" : "errou";
    try {
      const { ok, dados } = await validarLeitura(item.id, correta);
      if (ok) {
        log(`Validação: ${item.placa} — ${descricao}`, "ok");
      } else {
        log(`Erro: ${dados.erro}`, "err");
      }
    } catch (e) {
      log("Falha na requisição: " + e, "err");
    }
    atualizar();
  }

  atualizar();
  setInterval(atualizar, INTERVALO_MS);
}
