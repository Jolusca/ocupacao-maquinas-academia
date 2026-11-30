// Adaptador entre uma Vercel Function (req, res do Node) e lib/api.js.

import { responder } from "./api.js";

// obterFonte(): Promise da fonte de dados. Se falhar (falta de configuração, banco fora), vira 503 sem detalhe.
export function criarHandler(obterFonte) {
  return async function handler(req, res) {
    const url = new URL(req.url ?? "/", "http://localhost");
    let fonte;
    try {
      fonte = await obterFonte();
    } catch {
      fonte = null;
    }
    const pedido = { metodo: req.method ?? "GET", caminho: url.pathname, consulta: url.searchParams };
    // Sem fonte, só o que não precisa de banco responde normalmente; o resto cai no 503 da própria rota.
    const semBanco = {
      nodes: () => Promise.reject(new Error("sem banco")),
      historico: () => Promise.reject(new Error("sem banco")),
      rotinas: () => Promise.reject(new Error("sem banco")),
      status: () => Promise.reject(new Error("sem banco")),
    };
    const r = await responder(pedido, fonte ?? semBanco);
    res.statusCode = r.status;
    for (const [k, v] of Object.entries(r.headers)) res.setHeader(k, v);
    res.end(r.corpo === null ? undefined : JSON.stringify(r.corpo));
  };
}
