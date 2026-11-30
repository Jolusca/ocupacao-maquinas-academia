// M1: a recomendação em JavaScript tem de devolver o mesmo que server/recomendacao.py em todos os cenários.
import test from "node:test";
import assert from "node:assert/strict";
import { recomendar, usosConcluidos, ocupadaDesde, estimarLiberacao } from "../lib/recomendacao.js";
import { lerJson, linhasComData } from "./ajuda.js";

const vetores = lerJson("vetores_recomendacao.json");
const agora = new Date(vetores.agora);

function maquinasDe(situacoes) {
  const maquinas = {};
  situacoes.forEach((s, i) => {
    const no = i + 1;
    if (s === "ausente") return;
    maquinas[no] = { node: no, name: `maquina_${no}`, state: s === "ocupada" ? 1 : 0, online: s !== "offline" };
  });
  return maquinas;
}

function historicoDe(c) {
  const presetDe = (no) => (c.preset_por_no ? c.preset_por_no[String(no)] : c.preset);
  return (no) => linhasComData(vetores.presets[presetDe(no)]);
}

test("todos os cenários gerados pelo Python dão o mesmo resultado", () => {
  assert.ok(vetores.cenarios.length > 5000, "esperava milhares de cenários");
  let diferentes = 0;
  let primeiro = null;
  for (const c of vetores.cenarios) {
    const obtido = recomendar(vetores.treinos[c.treino], maquinasDe(c.situacoes), historicoDe(c), c.feitos, agora);
    try {
      assert.deepStrictEqual(obtido, c.esperado);
    } catch (e) {
      diferentes += 1;
      primeiro ??= { c, obtido };
    }
  }
  assert.equal(diferentes, 0, `${diferentes} cenários diferentes; primeiro: ${JSON.stringify(primeiro)}`);
});

test("os vetores cobrem todos os motivos e os três tipos de estimativa", () => {
  const motivos = new Set(vetores.cenarios.map((c) => c.esperado.motivo));
  for (const m of ["primeira_livre", "pular_e_voltar", "sem_aparelho_monitorado", "aguardar", "sem_sinal", "treino_concluido"]) {
    assert.ok(motivos.has(m), `faltou o motivo ${m}`);
  }
  const tipos = new Set(vetores.cenarios.map((c) => c.esperado.estimativa?.tipo).filter(Boolean));
  for (const t of ["media", "ocupada_ha_mais_tempo", "sem_dados"]) assert.ok(tipos.has(t), `faltou ${t}`);
});

test("usosConcluidos: duração de cada uso que terminou, ignorando lixo e ordem", () => {
  const t = (s) => new Date(Date.UTC(2026, 11, 1, 12, 0, s));
  const linhas = [
    { state: 0, ts: t(600) },
    { state: 1, ts: t(0) },
    { state: 1, ts: t(100) },
    { state: 2, ts: t(200) },
    { state: 1, ts: "ontem" },
  ];
  assert.deepEqual(usosConcluidos(linhas), [600]);
  assert.deepEqual(usosConcluidos(undefined), []);
});

test("ocupadaDesde: só quando a última linha é state 1", () => {
  const t = (s) => new Date(Date.UTC(2026, 11, 1, 12, 0, s));
  assert.equal(ocupadaDesde([{ state: 1, ts: t(5) }, { state: 0, ts: t(9) }]), null);
  assert.equal(ocupadaDesde([{ state: 0, ts: t(5) }, { state: 1, ts: t(9) }]).getTime(), t(9).getTime());
  assert.equal(ocupadaDesde([]), null);
});

test("estimarLiberacao: o histórico que falha vira lista vazia, sem derrubar a recomendação", () => {
  const r = estimarLiberacao([1], () => { throw new Error("banco fora"); }, new Date());
  assert.deepEqual(r, ["sem_dados", 1, null]);
});
