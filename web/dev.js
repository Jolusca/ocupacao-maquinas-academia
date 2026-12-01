// Servidor local para ver a página sem a Vercel e sem o Atlas:  node dev.js [porta]
//   - sem MONGODB_URI: dados de DEMONSTRAÇÃO (2 máquinas que mudam de estado sozinhas; "?" no log)
//   - com MONGODB_URI: lê o Atlas de verdade (a mesma fonte das funções da Vercel)
//   - SEM_SINAL=1: acrescenta uma terceira máquina sem sinal (para ver esse estado)
// Não é usado na Vercel.

import http from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { responder } from "./lib/api.js";
import { fonteDoAmbiente } from "./lib/fonte.js";
import { ROTINAS_EXEMPLO } from "./lib/exemplo.js";

const RAIZ = join(fileURLToPath(new URL(".", import.meta.url)), "public");
const TIPOS = { ".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml" };
const porta = Number(process.argv[2] ?? 3000);

function fonteDemo() {
  const t0 = Date.now();
  const fase = () => Math.floor((Date.now() - t0) / 12000); // a cada 12 s a máquina 1 troca de estado
  return {
    nodes: async () => [
      { node: 1, name: "maquina_1", state: fase() % 2, seq: fase(), last_seen: new Date(), online: true },
      { node: 2, name: "maquina_2", state: 1, seq: 3, last_seen: new Date(), online: true },
      // SEM_SINAL=1 node dev.js: mostra também uma máquina que parou de enviar (última notícia há 5 min)
      ...(process.env.SEM_SINAL ? [{ node: 3, name: "maquina_3", state: 0, seq: 9, last_seen: new Date(Date.now() - 300000), online: true }] : []),
    ],
    historico: async (no) => (no === 2 ? [{ state: 1, ts: new Date(Date.now() - 7 * 60000) }] : [{ state: 1, ts: new Date(t0 + fase() * 12000) }]),
    rotinas: async () => ROTINAS_EXEMPLO,
    status: async () => ({ ok: true }),
  };
}

const demo = !process.env.MONGODB_URI;
console.log(demo ? "Modo DEMONSTRAÇÃO (dados simulados)" : "Lendo o Atlas");

http.createServer(async (req, res) => {
  const url = new URL(req.url, "http://localhost");
  if (url.pathname.startsWith("/api/")) {
    let fonte;
    try { fonte = demo ? fonteDemo() : await fonteDoAmbiente(); } catch { fonte = { nodes: async () => { throw new Error("x"); } }; }
    const r = await responder({ metodo: req.method, caminho: url.pathname, consulta: url.searchParams }, fonte);
    res.writeHead(r.status, r.headers);
    return res.end(r.corpo === null ? undefined : JSON.stringify(r.corpo));
  }
  const caminho = url.pathname === "/" ? "index.html" : url.pathname === "/analise" ? "analise.html" : url.pathname;
  const arquivo = normalize(join(RAIZ, caminho));
  if (!arquivo.startsWith(RAIZ)) { res.writeHead(403); return res.end(); }
  try {
    res.writeHead(200, { "Content-Type": TIPOS[extname(arquivo)] ?? "application/octet-stream" });
    res.end(await readFile(arquivo));
  } catch { res.writeHead(404); res.end("não encontrado"); }
}).listen(porta, "127.0.0.1", () => console.log(`http://127.0.0.1:${porta}`));
