// M4: acesso ao Mongo SOMENTE LEITURA e adaptador das Vercel Functions, com banco falso.
import test from "node:test";
import assert from "node:assert/strict";
import { criarFonte, lerConfiguracao } from "../lib/fonte.js";
import { criarHandler } from "../lib/vercel.js";

function bancoFalso() {
  const chamadas = [];
  const colecao = (nome) => ({
    find(filtro, opcoes) {
      const c = { nome, filtro, opcoes, ordem: null, limite: null };
      chamadas.push(c);
      const cursor = {
        sort(o) { c.ordem = o; return cursor; },
        limit(n) { c.limite = n; return cursor; },
        toArray: async () => [{ x: nome }],
      };
      return cursor;
    },
  });
  return { chamadas, collection: colecao, command: async (c) => { chamadas.push({ comando: c }); return { ok: 1 }; } };
}

test("nodes: lê tudo sem o _id e com teto de 99 documentos", async () => {
  const db = bancoFalso();
  await criarFonte(db).nodes();
  const [c] = db.chamadas;
  assert.equal(c.nome, "nodes");
  assert.deepEqual(c.filtro, {});
  assert.deepEqual(c.opcoes.projection, { _id: 0 });
  assert.equal(c.limite, 99);
});

test("historico: um nó, mais recente primeiro, limite entre 1 e 500", async () => {
  const db = bancoFalso();
  const fonte = criarFonte(db);
  await fonte.historico(2, 50);
  await fonte.historico(2, 100000);
  await fonte.historico(2, 0);
  assert.deepEqual(db.chamadas.map((c) => c.limite), [50, 500, 1]);
  assert.deepEqual(db.chamadas[0].filtro, { node: 2 });
  assert.deepEqual(db.chamadas[0].ordem, { ts: -1 });
  await assert.rejects(() => fonte.historico("2; drop", 5), /nó inválido/);
  await assert.rejects(() => fonte.historico({ $ne: 1 }, 5), /nó inválido/, "objeto de consulta não passa para o banco");
});

test("rotinas: coleção routines sem _id, até 50", async () => {
  const db = bancoFalso();
  await criarFonte(db).rotinas();
  assert.equal(db.chamadas[0].nome, "routines");
  assert.equal(db.chamadas[0].limite, 50);
  assert.deepEqual(db.chamadas[0].opcoes.projection, { _id: 0 });
});

test("status: faz ping", async () => {
  const db = bancoFalso();
  assert.deepEqual(await criarFonte(db).status(), { ok: true });
  assert.deepEqual(db.chamadas[0], { comando: { ping: 1 } });
});

test("a fonte não expõe nenhuma operação de escrita", () => {
  const nomes = Object.keys(criarFonte(bancoFalso()));
  assert.deepEqual(nomes.sort(), ["historico", "nodes", "rotinas", "status"]);
});

test("configuração: exige MONGODB_URI e usa gym_occupancy por padrão", () => {
  assert.throws(() => lerConfiguracao({}), /MONGODB_URI/);
  assert.deepEqual(lerConfiguracao({ MONGODB_URI: "mongodb+srv://x" }), { uri: "mongodb+srv://x", banco: "gym_occupancy" });
  assert.equal(lerConfiguracao({ MONGODB_URI: "u", MONGODB_DB: "gym_occupancy_teste" }).banco, "gym_occupancy_teste");
});

function resFalsa() {
  const r = { cabecalhos: {}, status: null, corpo: undefined };
  r.setHeader = (k, v) => { r.cabecalhos[k] = v; };
  r.end = (c) => { r.corpo = c; };
  Object.defineProperty(r, "statusCode", { set(v) { r.status = v; }, get() { return r.status; } });
  return r;
}

test("adaptador: entrega status, cabeçalhos e JSON; banco sem configuração vira 503 sem vazar", async () => {
  const res = resFalsa();
  const handler = criarHandler(async () => { throw new Error("falta MONGODB_URI mongodb://segredo"); });
  await handler({ method: "GET", url: "/api/machines?x=1", headers: { host: "a.vercel.app" } }, res);
  assert.equal(res.status, 503);
  assert.deepEqual(JSON.parse(res.corpo), { erro: "banco indisponível" });
  assert.ok(!res.corpo.includes("segredo"));
  assert.equal(res.cabecalhos["Cache-Control"], "no-store");
});

test("adaptador: caminho e consulta chegam à rota", async () => {
  const res = resFalsa();
  const fonte = { nodes: async () => [], historico: async () => [], rotinas: async () => [], status: async () => ({ ok: true }) };
  await criarHandler(async () => fonte)({ method: "GET", url: "/api/health", headers: {} }, res);
  assert.equal(res.status, 200);
  assert.deepEqual(JSON.parse(res.corpo), { ok: true, mongo: { ok: true } });
  const res2 = resFalsa();
  await criarHandler(async () => fonte)({ method: "OPTIONS", url: "/api/health", headers: {} }, res2);
  assert.equal(res2.status, 204);
  assert.equal(res2.corpo, undefined);
});
