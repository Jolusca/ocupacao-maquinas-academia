// M2: validar e normalizar rotinas com as mesmas mensagens do Python; ficha de exemplo embutida.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validarRotina, normalizar, rotinasValidas, carregarRotinas } from "../lib/rotinas.js";
import { ROTINAS_EXEMPLO } from "../lib/exemplo.js";
import { lerJson } from "./ajuda.js";

test("validar e normalizar dão o mesmo que o Python em todos os documentos de teste", () => {
  const vetores = lerJson("vetores_rotinas.json");
  assert.ok(vetores.length >= 25);
  for (const v of vetores) {
    assert.deepStrictEqual(validarRotina(v.doc), v.erros, JSON.stringify(v.doc)?.slice(0, 120));
    if (v.normalizada) assert.deepStrictEqual(normalizar(v.doc), v.normalizada);
  }
});

test("a ficha de exemplo embutida é igual a server/rotinas_exemplo.json", () => {
  const arquivo = JSON.parse(readFileSync(new URL("../../server/rotinas_exemplo.json", import.meta.url), "utf-8"));
  assert.deepStrictEqual(ROTINAS_EXEMPLO, arquivo);
  assert.equal(rotinasValidas(ROTINAS_EXEMPLO).length, ROTINAS_EXEMPLO.length);
});

test("documento mal cadastrado não derruba as outras rotinas", () => {
  const boa = ROTINAS_EXEMPLO[0];
  const r = rotinasValidas([boa, { id: "x" }, null]);
  assert.equal(r.length, 1);
  assert.equal(r[0].id, boa.id);
});

test("carregarRotinas usa o banco quando há rotina válida", async () => {
  const avisos = [];
  const r = await carregarRotinas(async () => [ROTINAS_EXEMPLO[1]], (t) => avisos.push(t));
  assert.deepEqual(r.rotinas.map((x) => x.id), ["ficha-circuito"]);
  assert.equal(r.exemplo, false);
  assert.deepEqual(avisos, []);
});

test("carregarRotinas cai no exemplo se o banco falha, está vazio ou só tem lixo", async () => {
  for (const fonte of [async () => { throw new Error("segredo: mongodb://u:s@host"); }, async () => [], async () => [{ id: "x" }], null]) {
    const avisos = [];
    const r = await carregarRotinas(fonte, (t) => avisos.push(t));
    assert.equal(r.exemplo, true);
    assert.equal(r.rotinas.length, ROTINAS_EXEMPLO.length);
    assert.ok(avisos.every((a) => !a.includes("segredo") && !a.includes("mongodb://")), "o aviso não pode vazar o erro do banco");
  }
});
