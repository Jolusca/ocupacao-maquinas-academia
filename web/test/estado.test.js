// M3: situação de cada máquina (livre, ocupada, sem sinal) a partir de nodes e telemetry.
import test from "node:test";
import assert from "node:assert/strict";
import { montarMaquinas, LIMITE_SEM_SINAL_S } from "../lib/estado.js";

const agora = new Date("2026-12-01T15:00:00Z");
const segAtras = (s) => new Date(agora.getTime() - s * 1000);
const no = (n, extra = {}) => ({ node: n, name: `maquina_${n}`, state: 0, seq: 7, last_seen: segAtras(5), online: true, ...extra });

test("o limite de sinal é de 60 s, como no contrato", () => {
  assert.equal(LIMITE_SEM_SINAL_S, 60);
});

test("online com estado 0 é livre; com estado 1 é ocupada", () => {
  const r = montarMaquinas([no(1), no(2, { state: 1 })], {}, agora);
  assert.deepEqual(r.map((m) => m.situacao), ["livre", "ocupada"]);
});

test("exatamente 60 s ainda vale; 61 s é sem sinal", () => {
  const r = montarMaquinas([no(1, { last_seen: segAtras(60) }), no(2, { last_seen: segAtras(61) })], {}, agora);
  assert.deepEqual(r.map((m) => [m.situacao, m.online]), [["livre", true], ["sem_sinal", false]]);
});

test("online falso no banco, mesmo recente, é sem sinal (e nunca livre)", () => {
  const [m] = montarMaquinas([no(1, { online: false })], {}, agora);
  assert.equal(m.situacao, "sem_sinal");
  assert.equal(m.online, false);
});

test("ponte parada: o banco ainda diz online, mas o last_seen velho derruba para sem sinal", () => {
  const [m] = montarMaquinas([no(1, { online: true, state: 1, last_seen: segAtras(3600) })], {}, agora);
  assert.equal(m.situacao, "sem_sinal");
  assert.equal(m.ocupada_desde, null, "sem sinal não afirma há quanto tempo está ocupada");
});

test("dado estranho vira sem sinal, nunca livre", () => {
  const ruins = [
    no(1, { state: 2 }), no(2, { state: null }), no(3, { state: "1" }), no(4, { last_seen: undefined }),
    no(5, { last_seen: "ontem" }), no(6, { last_seen: new Date("lixo") }), no(7, { last_seen: segAtras(-3600) }),
  ];
  const r = montarMaquinas(ruins, {}, agora);
  assert.ok(r.every((m) => m.situacao === "sem_sinal"), JSON.stringify(r.map((m) => m.situacao)));
});

test("last_seen em texto ISO (vindo de JSON) também é aceito", () => {
  const [m] = montarMaquinas([no(1, { last_seen: segAtras(10).toISOString() })], {}, agora);
  assert.equal(m.situacao, "livre");
});

test("documentos sem nó inteiro são ignorados e a lista sai ordenada pelo nó", () => {
  const r = montarMaquinas([no(3), null, { name: "x" }, no(1), no("2"), no(2)], {}, agora);
  assert.deepEqual(r.map((m) => m.node), [1, 2, 3]);
});

test("ocupada_desde vem da última linha de telemetry, só se ela é state 1", () => {
  const hist = {
    1: [{ state: 0, ts: segAtras(900) }, { state: 1, ts: segAtras(300) }],
    2: [{ state: 1, ts: segAtras(900) }, { state: 0, ts: segAtras(300) }],
  };
  const r = montarMaquinas([no(1, { state: 1 }), no(2, { state: 1 }), no(3, { state: 1 })], hist, agora);
  assert.equal(r[0].ocupada_desde, segAtras(300).toISOString());
  assert.equal(r[1].ocupada_desde, null, "telemetry atrasada em relação ao nodes não inventa tempo");
  assert.equal(r[2].ocupada_desde, null);
});

test("livre nunca tem ocupada_desde, mesmo com telemetry antiga em state 1", () => {
  const [m] = montarMaquinas([no(1)], { 1: [{ state: 1, ts: segAtras(300) }] }, agora);
  assert.equal(m.ocupada_desde, null);
});

test("as datas saem em ISO e o resto dos campos do contrato é preservado", () => {
  const [m] = montarMaquinas([no(1, { state: 1 })], {}, agora);
  assert.deepEqual(Object.keys(m).sort(), ["last_seen", "name", "node", "ocupada_desde", "online", "seq", "situacao", "state"]);
  assert.equal(m.last_seen, segAtras(5).toISOString());
  assert.equal(m.seq, 7);
});

test("relógios diferentes: last_seen poucos segundos no futuro (notebook adiantado) ainda vale", () => {
  const r = montarMaquinas([no(1, { last_seen: segAtras(-5) }), no(2, { last_seen: segAtras(-30) }), no(3, { last_seen: segAtras(-31) })], {}, agora);
  assert.deepEqual(r.map((m) => m.situacao), ["livre", "livre", "sem_sinal"], "até 30 s de diferença entre os relógios é tolerado");
});

test("relógios diferentes: o notebook atrasado come a janela de 60 s, e isso é aceito (não fica online sem prova)", () => {
  const [m] = montarMaquinas([no(1, { last_seen: segAtras(61) })], {}, agora);
  assert.equal(m.situacao, "sem_sinal");
});
