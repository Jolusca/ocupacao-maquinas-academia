// M8: página /analise inteira (jsdom + rotas reais com banco falso).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";
import { responder } from "../lib/api.js";

const html = readFileSync(new URL("../public/analise.html", import.meta.url), "utf-8").replace(/<script[^>]*><\/script>/, "");
const espera = (ms = 40) => new Promise((r) => setTimeout(r, ms));

async function abrir({ nodes, historico, falha = false, statusOk = true }) {
  const dom = new JSDOM(html, { url: "http://localhost/analise", pretendToBeVisual: true });
  const w = dom.window;
  const fetchFalso = async (url) => {
    if (falha) throw new Error("rede fora");
    const u = new URL(url, "http://localhost");
    const fonte = {
      nodes: async () => nodes(), historico: async (no) => historico(no), rotinas: async () => [],
      status: async () => ({ ok: statusOk }),
    };
    const r = await responder({ metodo: "GET", caminho: u.pathname, consulta: u.searchParams }, fonte, new Date());
    return { ok: r.status < 400, status: r.status, json: async () => JSON.parse(JSON.stringify(r.corpo)) };
  };
  for (const [k, v] of Object.entries({ document: w.document, AbortController: w.AbortController, fetch: fetchFalso })) {
    Object.defineProperty(globalThis, k, { value: v, configurable: true, writable: true });
  }
  const url = new URL("../public/analise.js", import.meta.url);
  url.searchParams.set("v", String(Math.random()));
  await import(url.href);
  await espera(120);
  return w.document;
}

const agora = () => Date.now();
const doc = (n, state, extra = {}) => ({ node: n, name: `maquina_${n}`, state, seq: 100 + n, last_seen: new Date(agora() - 7000), online: true, ...extra });
const campo = (d, node, nome) => d.querySelector(`[data-no="${node}"] [data-campo="${nome}"]`)?.textContent;

test("mostra o documento bruto de cada nó e a situação derivada", async () => {
  const d = await abrir({ nodes: () => [doc(1, 0), doc(2, 1)], historico: () => [] });
  assert.equal(d.querySelectorAll("[data-no]").length, 2);
  assert.equal(campo(d, 1, "state"), "0");
  assert.equal(campo(d, 2, "state"), "1");
  assert.equal(campo(d, 2, "seq"), "102");
  assert.match(campo(d, 1, "idade"), /^há \d+ s$/);
  assert.equal(campo(d, 1, "online"), "true");
  assert.equal(campo(d, 1, "situacao"), "livre");
  assert.equal(campo(d, 2, "situacao"), "ocupada");
  assert.match(campo(d, 2, "last_seen"), /\d{4}-\d{2}-\d{2}T/);
});

test("nó com last_seen velho aparece como sem sinal mesmo com online=true no banco", async () => {
  const d = await abrir({ nodes: () => [doc(1, 0, { last_seen: new Date(agora() - 600000) })], historico: () => [] });
  assert.equal(campo(d, 1, "online"), "true");
  assert.equal(campo(d, 1, "situacao"), "sem_sinal");
});

test("histórico: mudanças de estado com duração, da mais recente à mais antiga", async () => {
  const hist = [
    { node: 2, state: 1, seq: 20, ts: new Date(agora() - 120000) },
    { node: 2, state: 0, seq: 10, ts: new Date(agora() - 720000) },
  ];
  const d = await abrir({ nodes: () => [doc(2, 1)], historico: () => hist });
  const linhas = [...d.querySelectorAll('[data-no="2"] [data-historico] tr')];
  assert.equal(linhas.length, 2);
  assert.match(linhas[0].textContent, /ocupada/i);
  assert.match(linhas[0].textContent, /em curso/i);
  assert.match(linhas[1].textContent, /livre/i);
  assert.match(linhas[1].textContent, /10 min/);
});

test("saúde: Atlas ok, latência e diferença de relógio", async () => {
  const d = await abrir({ nodes: () => [doc(1, 0)], historico: () => [] });
  assert.match(d.getElementById("saude-atlas").textContent, /ok/i);
  assert.match(d.getElementById("saude-latencia").textContent, /\d+ ms|\d,\d s/);
  assert.match(d.getElementById("saude-relogio").textContent, /-?\d+ s/);
});

test("Atlas fora: a página avisa, sem quebrar", async () => {
  const d = await abrir({ nodes: () => [doc(1, 0)], historico: () => [], statusOk: false });
  assert.match(d.getElementById("saude-atlas").textContent, /fora|problema|sem resposta/i);
});

test("servidor fora desde o início: mensagem clara", async () => {
  const d = await abrir({ nodes: () => [], historico: () => [], falha: true });
  assert.match(d.getElementById("erro-analise").textContent, /Sem resposta/i);
  assert.equal(d.querySelectorAll("[data-no]").length, 0);
});

test("JSON bruto disponível para mostrar e o nome vindo do banco entra como texto", async () => {
  const d = await abrir({ nodes: () => [doc(1, 0, { name: "<img src=x onerror=alert(1)>" })], historico: () => [] });
  assert.equal(d.querySelectorAll("[data-no] img").length, 0);
  const bruto = d.getElementById("json-bruto").textContent;
  assert.match(bruto, /"seq": 101/);
  assert.match(bruto, /"servidor_agora"/);
});

test("avisa que a distância bruta não é gravada e que a página não é produto", async () => {
  const d = await abrir({ nodes: () => [doc(1, 0)], historico: () => [] });
  const t = d.body.textContent;
  assert.match(t, /distância bruta não é gravada/i);
  assert.match(t, /não faz parte do produto/i);
});

test("linha de telemetry sem seq não mostra 'undefined'", async () => {
  const d = await abrir({ nodes: () => [doc(1, 1)], historico: () => [{ node: 1, state: 1, ts: new Date(agora() - 30000) }] });
  const texto = d.querySelector('[data-no="1"] [data-historico]').textContent;
  assert.ok(!texto.includes("undefined"), texto);
  assert.match(texto, /—/);
});
