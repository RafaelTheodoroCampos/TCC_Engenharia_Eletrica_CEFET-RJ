// Log de comandos (card da direita). cls: "cmd", "ok" ou "err" (cores em painel.css).

let logEl = null;

export function iniciarLog(elemento) {
  logEl = elemento;
}

export function log(mensagem, cls) {
  const linha = document.createElement("div");
  if (cls) linha.className = cls;
  linha.textContent = `[${new Date().toLocaleTimeString()}] ${mensagem}`;
  logEl.appendChild(linha);
  logEl.scrollTop = logEl.scrollHeight;
}
