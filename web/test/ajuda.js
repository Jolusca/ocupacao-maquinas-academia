// Funções de apoio dos testes: converte os vetores gerados pelo Python para as formas que o código usa.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const AQUI = dirname(fileURLToPath(import.meta.url));

export function lerJson(nome) {
  return JSON.parse(readFileSync(join(AQUI, nome), "utf-8"));
}

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}/;

// ts em texto ISO vira Date (como o driver do Mongo entrega); qualquer outra coisa fica como está.
export function linhasComData(linhas) {
  return linhas.map((l) => ({ ...l, ts: typeof l.ts === "string" && ISO.test(l.ts) ? new Date(l.ts) : l.ts }));
}
