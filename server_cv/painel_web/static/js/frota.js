// Aba "Frota cadastrada": importação (colada ou arquivo CSV/TXT) e lista das placas recorrentes.
// A frota é a referência para corrigir leituras com um caractere lido com dúvida.
import { importarFrota, obterFrota, removerDaFrota } from "./api.js";
import { log } from "./log.js";

const INTERVALO_MS = 10000;
const ORIGENS = { importacao: "importada", validacao: "validação no histórico" };

function data(iso) {
  return new Date(iso).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" });
}

function celula(conteudo, classe) {
  const td = document.createElement("td");
  if (classe) td.className = classe;
  if (conteudo instanceof Node) td.append(conteudo);
  else td.textContent = conteudo;
  return td;
}

export function iniciarFrota({ total, texto, arquivo, botaoImportar, resultado, corpo }) {
  let ultimoConteudo = null;

  function botaoRemover(placa) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "botao-remover";
    botao.textContent = "Remover";
    botao.title = `Remover ${placa} da frota`;
    // Dois cliques: o primeiro pede confirmação no próprio botão (sem janela do navegador).
    let armado = null;
    botao.addEventListener("click", async () => {
      if (!armado) {
        botao.textContent = "Confirmar?";
        botao.classList.add("armado");
        armado = setTimeout(() => {
          armado = null;
          botao.textContent = "Remover";
          botao.classList.remove("armado");
        }, 3000);
        return;
      }
      clearTimeout(armado);
      const { ok, dados } = await removerDaFrota(placa);
      log(ok ? `Frota: ${placa} removida` : `Erro: ${dados.erro}`, ok ? "ok" : "err");
      atualizar();
    });
    return botao;
  }

  function renderizar(dados) {
    const conteudo = JSON.stringify(dados);
    if (conteudo === ultimoConteudo) return;
    ultimoConteudo = conteudo;

    total.textContent = dados.total;
    if (!dados.placas.length) {
      const vazio = celula("Nenhuma placa cadastrada ainda.", "vazio");
      vazio.colSpan = 5;
      corpo.replaceChildren(document.createElement("tr"));
      corpo.firstChild.append(vazio);
      return;
    }
    corpo.replaceChildren(...dados.placas.map((item) => {
      const tr = document.createElement("tr");
      const placa = document.createElement("span");
      placa.className = "placa";
      placa.textContent = item.placa;
      tr.append(
        celula(placa),
        celula(ORIGENS[item.origem] || item.origem),
        celula(String(item.confirmacoes)),
        celula(data(item.incluida_em)),
        celula(botaoRemover(item.placa)),
      );
      return tr;
    }));
  }

  async function atualizar() {
    try {
      const { ok, dados } = await obterFrota();
      if (ok) renderizar(dados);
    } catch (e) {
      // painel sem conexão
    }
  }

  async function importar() {
    const conteudo = texto.value.trim();
    if (!conteudo) {
      resultado.textContent = "Cole as placas ou carregue um arquivo.";
      return;
    }
    botaoImportar.disabled = true;
    try {
      const { ok, dados } = await importarFrota(conteudo);
      if (!ok) {
        resultado.textContent = dados.erro;
        log(`Erro: ${dados.erro}`, "err");
        return;
      }
      const partes = [`${dados.adicionadas.length} adicionada(s)`];
      if (dados.ja_existiam.length) partes.push(`${dados.ja_existiam.length} já cadastrada(s)`);
      if (dados.invalidas.length) partes.push(`inválidas: ${dados.invalidas.join(", ")}`);
      resultado.textContent = partes.join(" · ");
      log(`Frota: ${partes.join(", ")}`, dados.invalidas.length ? "err" : "ok");
      if (!dados.invalidas.length) texto.value = "";
      atualizar();
    } catch (e) {
      log("Falha na requisição: " + e, "err");
    } finally {
      botaoImportar.disabled = false;
    }
  }

  // Arquivo CSV/TXT: o conteúdo vai para a caixa de texto, para o operador conferir antes de importar.
  arquivo.addEventListener("change", async () => {
    const escolhido = arquivo.files[0];
    if (!escolhido) return;
    texto.value = (await escolhido.text()).trim();
    resultado.textContent = `${escolhido.name} carregado: confira e clique em Importar.`;
    arquivo.value = "";
  });
  botaoImportar.addEventListener("click", importar);

  atualizar();
  setInterval(atualizar, INTERVALO_MS);
  return { atualizar };
}
