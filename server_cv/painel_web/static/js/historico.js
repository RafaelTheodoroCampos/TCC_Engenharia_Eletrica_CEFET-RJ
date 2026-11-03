// Últimas placas confirmadas (card inferior) e a validação do operador: o modelo acertou?
// A validação alimenta a frota de placas recorrentes: ✓ confirma a placa registrada; ✗ com a
// placa certa digitada confirma a placa digitada.
import { obterLeituras, validarLeitura } from "./api.js";
import { log } from "./log.js";

const INTERVALO_MS = 2000;
const QUANTIDADE = 5;

// Como a frota resolveu cada leitura (placas/resolucao.py no servidor).
const SITUACOES = {
  da_frota: { rotulo: "frota", classe: "selo-frota", dica: "Placa cadastrada na frota" },
  corrigida: { rotulo: "corrigida", classe: "selo-corrigida", dica: "Um caractere lido com dúvida foi corrigido pela frota" },
  a_revisar: { rotulo: "revisar", classe: "selo-revisar", dica: "Há placas parecidas na frota: confira" },
  nova: { rotulo: "nova", classe: "selo-nova", dica: "Nenhuma placa parecida na frota" },
};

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

export function iniciarHistorico({ corpo, resumo, aoMudarFrota }) {
  let ultimoConteudo = null;
  const rascunhos = new Map();   // placa digitada no ✗, por leitura: sobrevive à atualização da tabela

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

  function colunaPlaca(item) {
    const caixa = document.createElement("div");
    caixa.className = "coluna-placa";
    const situacao = SITUACOES[item.situacao] || SITUACOES.nova;
    const linha = document.createElement("div");
    const selo = texto(situacao.rotulo, `selo ${situacao.classe}`);
    selo.title = situacao.dica;
    linha.append(texto(item.placa, "placa"), selo);
    caixa.append(linha);

    if (item.situacao === "corrigida") {
      caixa.append(texto(`lida ${item.texto_lido}, corrigida pela frota`, "detalhe"));
    }
    if (item.situacao === "a_revisar" && item.validacao === null) {
      const sugestoes = document.createElement("div");
      sugestoes.className = "sugestoes";
      sugestoes.append(texto("Provável:", "detalhe"));
      for (const candidata of item.candidatos) {
        const botao = document.createElement("button");
        botao.type = "button";
        botao.className = "botao-sugestao";
        botao.textContent = candidata;
        botao.title = `A placa é ${candidata}: o modelo errou e a leitura passa a apontar para ela`;
        botao.addEventListener("click", () => validar(item, false, candidata));
        sugestoes.append(botao);
      }
      caixa.append(sugestoes);
    }
    if (item.validacao === false && item.placa_correta) {
      caixa.append(texto(`operador: ${item.placa_correta}`, "detalhe detalhe-operador"));
    }
    return caixa;
  }

  function campoPlacaCorreta(item) {
    const form = document.createElement("form");
    form.className = "placa-correta";
    const entrada = document.createElement("input");
    entrada.type = "text";
    entrada.maxLength = 8;
    entrada.placeholder = "placa certa";
    entrada.value = rascunhos.get(item.id) ?? item.placa_correta ?? "";
    entrada.title = "Opcional: a placa verdadeira entra na frota de placas recorrentes";
    entrada.addEventListener("input", () => rascunhos.set(item.id, entrada.value));
    const salvar = document.createElement("button");
    salvar.type = "submit";
    salvar.textContent = "Salvar";
    form.append(entrada, salvar);
    form.addEventListener("submit", (evento) => {
      evento.preventDefault();
      const valor = entrada.value.trim();
      if (valor) validar(item, false, valor);
    });
    return form;
  }

  function botoesValidacao(item) {
    const caixa = document.createElement("div");
    caixa.className = "coluna-validacao";
    const botoes = document.createElement("div");
    botoes.className = "validacao";
    for (const [correta, simbolo, classe, dica] of [
      [true, "✓", "acerto", "O modelo acertou a placa (ela entra na frota)"],
      [false, "✗", "erro", "O modelo errou a placa (você pode digitar a placa certa)"],
    ]) {
      const botao = document.createElement("button");
      botao.type = "button";
      botao.className = classe + (item.validacao === correta ? " escolhido" : "");
      botao.textContent = simbolo;
      botao.title = item.validacao === correta ? "Clique de novo para desfazer" : dica;
      // Clicar no botão já escolhido desfaz a avaliação.
      botao.addEventListener("click", () => validar(item, item.validacao === correta ? null : correta));
      botoes.append(botao);
    }
    caixa.append(botoes);
    if (item.validacao === false) caixa.append(campoPlacaCorreta(item));
    return caixa;
  }

  function linha(item) {
    const tr = document.createElement("tr");
    const confianca = item.confianca === null ? "—" : `${Math.round(item.confianca * 100)}%`;
    tr.append(
      celula(texto(horario(item.horario))),
      celula(colunaPlaca(item)),
      celula(texto(confianca), texto(`${item.votos}/${item.total_leituras} votos`, "detalhe")),
      celula(imagem(item)),
      celula(botoesValidacao(item)),
    );
    return tr;
  }

  function renderizar(dados) {
    // Só redesenha quando algo mudou: as miniaturas não piscam e o campo digitado não perde o foco.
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

  async function validar(item, correta, placaCorreta = null) {
    try {
      const { ok, dados } = await validarLeitura(item.id, correta, placaCorreta);
      // A placa certa vem normalizada pelo servidor ("fbi-5551" -> "FBI5551").
      const descricao = correta === null ? "avaliação desfeita"
        : correta ? "acertou" : dados.placa_correta ? `errou; placa certa ${dados.placa_correta}` : "errou";
      if (ok) {
        rascunhos.delete(item.id);
        log(`Validação: ${item.placa} — ${descricao}`, "ok");
        if (aoMudarFrota) aoMudarFrota();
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
