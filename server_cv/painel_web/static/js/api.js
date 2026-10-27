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

// Sem o recorte em base64: o painel só precisa do texto e do estado.
export function obterDeteccao() {
  return pedir("/deteccao?recorte=false");
}
