// M8: lógica pura do modo análise.
import test from "node:test";
import assert from "node:assert/strict";
import { idadeSegundos, deltaSeq, registrarAmostra, intervaloMedioS, duracoesHistorico, diferencaRelogioS, formatarMs, textoDuracao } from "../public/analise-logica.js";

test("idadeSegundos: há quantos segundos foi o last_seen", () => {
  const agora = Date.parse("2026-12-01T15:00:00Z");
  assert.equal(idadeSegundos("2026-12-01T14:59:45Z", agora), 15);
  assert.equal(idadeSegundos("2026-12-01T15:00:03Z", agora), -3, "no futuro vira negativo (relógios diferentes)");
  assert.equal(idadeSegundos(null, agora), null);
  assert.equal(idadeSegundos("lixo", agora), null);
});

test("deltaSeq: quantos quadros passaram, com a volta em 65535", () => {
  assert.equal(deltaSeq(10, 14), 4);
  assert.equal(deltaSeq(10, 10), 0);
  assert.equal(deltaSeq(65534, 1), 3, "65534 -> 65535 -> 0 -> 1");
  assert.equal(deltaSeq(65535, 0), 1);
  assert.equal(deltaSeq(null, 3), null);
  assert.equal(deltaSeq(3, undefined), null);
  assert.equal(deltaSeq(3, 70000), null, "seq fora de 0..65535 não vale");
  assert.equal(deltaSeq(-1, 3), null);
});

test("registrarAmostra: guarda só as últimas N, sem alterar a lista original", () => {
  const base = [{ tMs: 0, seq: 1 }];
  const r = registrarAmostra(base, { tMs: 5000, seq: 2 }, 3);
  assert.equal(r.length, 2);
  assert.equal(base.length, 1);
  let l = [];
  for (let i = 0; i < 6; i += 1) l = registrarAmostra(l, { tMs: i * 5000, seq: i }, 3);
  assert.deepEqual(l.map((a) => a.seq), [3, 4, 5]);
});

test("intervaloMedioS: segundos por quadro, somando as diferenças de seq (com volta)", () => {
  assert.equal(intervaloMedioS([]), null);
  assert.equal(intervaloMedioS([{ tMs: 0, seq: 5 }]), null);
  assert.equal(intervaloMedioS([{ tMs: 0, seq: 5 }, { tMs: 60000, seq: 9 }]), 15, "4 quadros em 60 s");
  assert.equal(intervaloMedioS([{ tMs: 0, seq: 5 }, { tMs: 30000, seq: 7 }, { tMs: 60000, seq: 9 }]), 15);
  assert.equal(intervaloMedioS([{ tMs: 0, seq: 65534 }, { tMs: 45000, seq: 1 }]), 15, "3 quadros atravessando 65535");
  assert.equal(intervaloMedioS([{ tMs: 0, seq: 5 }, { tMs: 20000, seq: 5 }]), null, "nenhum quadro novo: não dá para medir");
});

test("duracoesHistorico: quanto durou cada estado; a mais recente dura até agora", () => {
  const agora = Date.parse("2026-12-01T15:00:00Z");
  const linhas = [
    { node: 2, state: 0, seq: 30, ts: "2026-12-01T14:50:00Z" },
    { node: 2, state: 1, seq: 20, ts: "2026-12-01T14:40:00Z" },
    { node: 2, state: 0, seq: 10, ts: "2026-12-01T14:30:00Z" },
  ];
  const r = duracoesHistorico(linhas, agora);
  assert.deepEqual(r.map((x) => [x.state, x.duracaoS, x.emCurso]), [[0, 600, true], [1, 600, false], [0, 600, false]]);
  assert.equal(r[0].seq, 30);
  assert.deepEqual(duracoesHistorico([], agora), []);
  assert.deepEqual(duracoesHistorico(null, agora), []);
});

test("duracoesHistorico: ordena por ts mesmo se vier fora de ordem e ignora linha sem data", () => {
  const agora = Date.parse("2026-12-01T15:00:00Z");
  const linhas = [
    { state: 1, seq: 2, ts: "2026-12-01T14:40:00Z" },
    { state: 0, seq: 3, ts: "2026-12-01T14:50:00Z" },
    { state: 1, seq: 9, ts: "lixo" },
  ];
  const r = duracoesHistorico(linhas, agora);
  assert.deepEqual(r.map((x) => x.seq), [3, 2]);
});

test("diferencaRelogioS: navegador menos servidor; positivo = navegador adiantado", () => {
  assert.equal(diferencaRelogioS("2026-12-01T15:00:00Z", Date.parse("2026-12-01T15:00:02Z")), 2);
  assert.equal(diferencaRelogioS("2026-12-01T15:00:05Z", Date.parse("2026-12-01T15:00:00Z")), -5);
  assert.equal(diferencaRelogioS("lixo", 0), null);
  assert.equal(diferencaRelogioS(undefined, 0), null);
});

test("formatarMs e textoDuracao", () => {
  assert.equal(formatarMs(null), "—");
  assert.equal(formatarMs(87.4), "87 ms");
  assert.equal(formatarMs(1530), "1,5 s");
  assert.equal(textoDuracao(null), "—");
  assert.equal(textoDuracao(45), "45 s");
  assert.equal(textoDuracao(600), "10 min");
  assert.equal(textoDuracao(3900), "1 h 05 min");
});
