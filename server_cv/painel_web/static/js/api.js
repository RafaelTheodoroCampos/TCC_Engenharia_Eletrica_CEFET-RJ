// Chamadas à API do servidor (documentada em /docs, static/openapi.yaml).
// Erros esperados vêm em JSON: {"ok": false, "erro": "..."}.

async function pedir(url, opcoes) {
  const resp = await fetch(url, opcoes);
  return { ok: resp.ok, status: resp.status, dados: await resp.json() };
}

export function obterStatus() {
  return pedir("/status");
}

export function moverRelativo(eixo, delta) {
  return pedir(`/${eixo}/relativo`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ delta }),
  });
}

export function obterControle() {
  return pedir("/controle");
}

export function escolherModo(modo) {
  return pedir("/controle/modo", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ modo }),
  });
}

export function definirTempoIgnorar(minutos) {
  return pedir("/controle/tempo-ignorar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ minutos }),
  });
}

export function obterLeituras(limite) {
  return pedir(`/leituras?limite=${limite}`);
}

// placaCorreta: só ao marcar que o modelo errou (opcional); entra na frota.
export function validarLeitura(id, correta, placaCorreta = null) {
  const corpo = placaCorreta ? { correta, placa_correta: placaCorreta } : { correta };
  return pedir(`/leituras/${id}/validacao`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
}

export function obterFrota() {
  return pedir("/frota");
}

export function importarFrota(texto) {
  return pedir("/frota", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texto }),
  });
}

export function removerDaFrota(placa) {
  return pedir(`/frota/${encodeURIComponent(placa)}`, { method: "DELETE" });
}
