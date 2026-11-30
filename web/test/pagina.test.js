// M5: fumaça da página inteira: DOM real (jsdom) + app.js + rotas reais com banco falso. Sem rede.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";
import { responder } from "../lib/api.js";
import { ROTINAS_EXEMPLO } from "../lib/exemplo.js";

const html = readFileSync(new URL("../public/index.html", import.meta.url), "utf-8").replace(/<script[^>]*><\/script>/, "");
const espera = (ms = 30) => new Promise((r) => setTimeout(r, ms));

async function abrirPagina({ nodes, falha = false }) {
  const dom = new JSDOM(html, { url: "http://localhost/", pretendToBeVisual: true });
  const w = dom.window;
  const antigos = {};
  const globais = {
    document: w.document, localStorage: w.localStorage, AbortController: w.AbortController,
    fetch: async (url) => {
      if (falha) throw new Error("rede fora");
      const u = new URL(url, "http://localhost");
      const fonte = {
        nodes: async () => nodes(), historico: async () => [], rotinas: async () => ROTINAS_EXEMPLO, status: async () => ({ ok: true }),
      };
      const r = await responder({ metodo: "GET", caminho: u.pathname, consulta: u.searchParams }, fonte, new Date());
      return { ok: r.status < 400, status: r.status, json: async () => JSON.parse(JSON.stringify(r.corpo)) };
    },
  };
  for (const [k, v] of Object.entries(globais)) { antigos[k] = Object.getOwnPropertyDescriptor(globalThis, k); Object.defineProperty(globalThis, k, { value: v, configurable: true, writable: true }); }
  const url = new URL("../public/app.js", import.meta.url);
  url.searchParams.set("v", String(Math.random())); // um módulo novo por teste
  await import(url.href);
  await espera(80);
  return { w, d: w.document, fechar: () => { dom.window.close(); } };
}

const doc = (n, state, extra = {}) => ({ node: n, name: `maquina_${n}`, state, seq: 1, last_seen: new Date(), online: true, ...extra });

test("desenha as máquinas com texto de situação e a recomendação inicial", async () => {
  const { d } = await abrirPagina({ nodes: () => [doc(1, 0), doc(2, 1)] });
  const cartoes = [...d.querySelectorAll("#lista-maquinas li")];
  assert.deepEqual(cartoes.map((c) => c.querySelector(".situacao").textContent), ["Livre", "Ocupada"]);
  assert.ok(cartoes.every((c) => c.querySelector("svg")), "ícone em todos, não só cor");
  assert.equal(d.getElementById("rec-titulo").textContent, "Próximo: Supino");
  assert.equal(d.querySelectorAll("#exercicios li").length, 3);
  assert.equal(d.querySelector("#treinos [aria-pressed=true]").textContent, "A");
});

test("marcar o exercício 1 avança a recomendação; recomeçar volta ao início", async () => {
  const { d, w } = await abrirPagina({ nodes: () => [doc(1, 0), doc(2, 1)] });
  d.querySelector('input[data-ordem="1"]').click();
  await espera(80);
  assert.equal(d.getElementById("rec-titulo").textContent, "Próximo: Rosca direta", "Puxada (máquina 2) está ocupada e é flexível");
  assert.ok(d.querySelector('#exercicios li[data-ordem="1"]').classList.contains("feito"));
  assert.ok(!d.getElementById("recomecar").hidden);
  assert.deepEqual(JSON.parse(w.localStorage.getItem("treino:ficha-iniciante:A")), [1]);
  d.getElementById("recomecar").click();
  await espera(80);
  assert.equal(d.getElementById("rec-titulo").textContent, "Próximo: Supino");
  assert.ok(d.getElementById("recomecar").hidden);
});

test("trocar para o treino B usa a substituta (Leg press na máquina 2 ocupada vai para a 1)", async () => {
  const { d } = await abrirPagina({ nodes: () => [doc(1, 0), doc(2, 1)] });
  [...d.querySelectorAll("#treinos button")].find((b) => b.textContent === "B").click();
  await espera(80);
  assert.equal(d.getElementById("rec-titulo").textContent, "Próximo: Leg press");
  assert.match(d.getElementById("rec-detalhe").textContent, /no lugar da Máquina 2/);
});

test("nó sem sinal aparece como Sem sinal, nunca como Livre", async () => {
  const { d } = await abrirPagina({ nodes: () => [doc(1, 0, { last_seen: new Date(Date.now() - 600000) }), doc(2, 0, { online: false })] });
  assert.deepEqual([...d.querySelectorAll("#lista-maquinas .situacao")].map((e) => e.textContent), ["Sem sinal", "Sem sinal"]);
  assert.match(d.getElementById("aviso").textContent, /Nenhuma máquina está com sinal/);
  assert.equal(d.getElementById("rec-titulo").textContent, "Não dá para recomendar agora");
});

test("servidor fora desde o início: mensagem de erro, não lista vazia", async () => {
  const { d } = await abrirPagina({ nodes: () => [], falha: true });
  assert.equal(d.querySelectorAll("#lista-maquinas li").length, 0);
  assert.match(d.getElementById("estado-vazio").textContent, /Não consegui falar com o servidor/);
});

test("banco sem máquinas: Nenhuma máquina cadastrada ainda", async () => {
  const { d } = await abrirPagina({ nodes: () => [] });
  assert.match(d.getElementById("estado-vazio").textContent, /Nenhuma máquina cadastrada ainda/);
});

test("texto vindo do banco entra como texto, nunca como HTML", async () => {
  const { d } = await abrirPagina({ nodes: () => [doc(1, 0, { name: "<img src=x onerror=alert(1)>" })] });
  assert.equal(d.querySelectorAll("#lista-maquinas img").length, 0);
  assert.match(d.querySelector("#lista-maquinas .nome").textContent, /<img src=x/);
});

test("o topo resume as máquinas de relance", async () => {
  const { d } = await abrirPagina({ nodes: () => [doc(1, 0), doc(2, 1)] });
  assert.equal(d.getElementById("resumo").textContent, "1 livre · 1 ocupada");
});

test("'Fiz este exercício' marca o recomendado com um toque e mostra o progresso", async () => {
  const { d, w } = await abrirPagina({ nodes: () => [doc(1, 0), doc(2, 1)] });
  const botao = d.getElementById("fiz-feito");
  assert.ok(!botao.hidden, "o Supino está livre: dá para fazer agora");
  assert.equal(d.getElementById("progresso").textContent, "0 de 3 feitos");
  botao.click();
  await espera(80);
  assert.equal(d.getElementById("rec-titulo").textContent, "Próximo: Rosca direta");
  assert.equal(d.getElementById("progresso").textContent, "1 de 3 feitos");
  const barra = d.getElementById("barra");
  assert.deepEqual([barra.getAttribute("role"), barra.getAttribute("aria-valuenow"), barra.getAttribute("aria-valuemax")], ["progressbar", "1", "3"]);
  assert.deepEqual(JSON.parse(w.localStorage.getItem("treino:ficha-iniciante:A")), [1]);
});

test("sem poder fazer agora (aguardar ou sem sinal) o botão some", async () => {
  let { d } = await abrirPagina({ nodes: () => [doc(1, 1), doc(2, 1)] });
  assert.equal(d.getElementById("rec-titulo").textContent, "Aguarde: Supino");
  assert.ok(d.getElementById("fiz-feito").hidden);
  ({ d } = await abrirPagina({ nodes: () => [doc(1, 0, { online: false }), doc(2, 0, { online: false })] }));
  assert.ok(d.getElementById("fiz-feito").hidden);
});

test("treino completo: concluído, botão escondido e barra cheia", async () => {
  const { d } = await abrirPagina({ nodes: () => [doc(1, 0), doc(2, 0)] });
  for (const ordem of ["1", "2", "3"]) {
    d.querySelector(`input[data-ordem="${ordem}"]`).click();
    await espera(60);
  }
  assert.equal(d.getElementById("rec-titulo").textContent, "Treino concluído");
  assert.ok(d.getElementById("fiz-feito").hidden);
  assert.equal(d.getElementById("progresso").textContent, "3 de 3 feitos");
  assert.equal(d.getElementById("barra").getAttribute("aria-valuenow"), "3");
});
