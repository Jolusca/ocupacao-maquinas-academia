// M4: rotas da API com fonte falsa (sem rede). Mesmo contrato da API Python da ponte.
import test from "node:test";
import assert from "node:assert/strict";
import { responder } from "../lib/api.js";
import { ROTINAS_EXEMPLO } from "../lib/exemplo.js";

const agora = new Date("2026-12-01T15:00:00Z");
const seg = (s) => new Date(agora.getTime() - s * 1000);
const doc = (n, state, extra = {}) => ({ node: n, name: `maquina_${n}`, state, seq: 1, last_seen: seg(5), online: true, ...extra });

function fonteFalsa(sobrescreve = {}) {
  return {
    nodes: async () => [doc(1, 0), doc(2, 1)],
    historico: async (no) => (no === 2 ? [{ state: 1, ts: seg(120) }] : []),
    rotinas: async () => ROTINAS_EXEMPLO,
    status: async () => ({ ok: true }),
    ...sobrescreve,
  };
}
const pedir = (caminho, { metodo = "GET", fonte = fonteFalsa() } = {}) => {
  const [c, q = ""] = caminho.split("?");
  return responder({ metodo, caminho: c, consulta: new URLSearchParams(q) }, fonte, agora);
};

test("health: 200 com o estado do banco; banco fora não derruba o health", async () => {
  let r = await pedir("/api/health");
  assert.deepEqual([r.status, r.corpo], [200, { ok: true, mongo: { ok: true } }]);
  r = await pedir("/api/health", { fonte: fonteFalsa({ status: async () => { throw new Error("mongodb://u:s@h"); } }) });
  assert.deepEqual([r.status, r.corpo], [200, { ok: true, mongo: { ok: false } }]);
});

test("machines: lista com situação e ocupada_desde", async () => {
  const r = await pedir("/api/machines");
  assert.equal(r.status, 200);
  assert.deepEqual(r.corpo.map((m) => [m.node, m.situacao]), [[1, "livre"], [2, "ocupada"]]);
  assert.equal(r.corpo[1].ocupada_desde, seg(120).toISOString());
});

test("machines: banco fora responde 503 em JSON, sem vazar o erro do driver", async () => {
  const r = await pedir("/api/machines", { fonte: fonteFalsa({ nodes: async () => { throw new Error("mongodb+srv://u:senha@cluster"); } }) });
  assert.equal(r.status, 503);
  assert.deepEqual(r.corpo, { erro: "banco indisponível" });
  assert.ok(!JSON.stringify(r).includes("senha"));
});

test("machines: falha no histórico só tira o ocupada_desde, não derruba o estado", async () => {
  const r = await pedir("/api/machines", { fonte: fonteFalsa({ historico: async () => { throw new Error("x"); } }) });
  assert.equal(r.status, 200);
  assert.equal(r.corpo[1].situacao, "ocupada");
  assert.equal(r.corpo[1].ocupada_desde, null);
});

test("routines: lista do banco, ou a de exemplo marcada como exemplo", async () => {
  let r = await pedir("/api/routines");
  assert.equal(r.status, 200);
  assert.equal(r.corpo.exemplo, false, "as fichas vieram do banco (falso), não do exemplo embutido");
  assert.deepEqual(r.corpo.rotinas.map((x) => x.id), ["ficha-iniciante", "ficha-circuito"]);
  r = await pedir("/api/routines", { fonte: fonteFalsa({ rotinas: async () => [ROTINAS_EXEMPLO[1]] }) });
  assert.deepEqual([r.corpo.exemplo, r.corpo.rotinas.map((x) => x.id)], [false, ["ficha-circuito"]]);
  r = await pedir("/api/routines", { fonte: fonteFalsa({ rotinas: async () => { throw new Error("x"); } }) });
  assert.equal(r.status, 200);
  assert.equal(r.corpo.exemplo, true);
});

test("recommendation: máquina 1 livre e ficha fixa em 1 recomenda o supino", async () => {
  const r = await pedir("/api/recommendation?rotina=ficha-iniciante&treino=A");
  assert.equal(r.status, 200);
  assert.equal(r.corpo.motivo, "primeira_livre");
  assert.equal(r.corpo.recomendacao.exercicio, "Supino");
  assert.deepEqual([r.corpo.rotina, r.corpo.treino, r.corpo.feitos], ["ficha-iniciante", "A", []]);
});

test("recommendation: com 'feitos' avança; nó ocupado e fixo manda aguardar com estimativa", async () => {
  let r = await pedir("/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=1");
  assert.equal(r.corpo.motivo, "pular_e_voltar", "a Puxada (máquina 2) está ocupada e é flexível: pula para a Rosca");
  assert.equal(r.corpo.recomendacao.exercicio, "Rosca direta");
  assert.deepEqual(r.corpo.pulados, [2]);
  r = await pedir("/api/recommendation?rotina=ficha-iniciante&treino=B");
  assert.equal(r.corpo.motivo, "primeira_livre");
  assert.equal(r.corpo.recomendacao.maquina, 1, "o Leg press está na 2 (ocupada); a substituta 1 está livre");
});

test("recommendation: fixo ocupado sem substituta -> aguardar; a estimativa depende do histórico", async () => {
  const ocupados = { nodes: async () => [doc(1, 1), doc(2, 1)] };
  let r = await pedir("/api/recommendation?rotina=ficha-iniciante&treino=A", { fonte: fonteFalsa({ ...ocupados, historico: async () => [] }) });
  assert.equal(r.corpo.motivo, "aguardar");
  assert.deepEqual(r.corpo.estimativa, { tipo: "sem_dados", segundos: null });
  r = await pedir("/api/recommendation?rotina=ficha-iniciante&treino=A", { fonte: fonteFalsa({ ...ocupados, historico: async () => [{ state: 1, ts: seg(300) }] }) });
  assert.deepEqual(r.corpo.estimativa, { tipo: "ocupada_ha_mais_tempo", segundos: 300 });
  assert.equal(r.corpo.recomendacao.maquina, 1);
});

test("recommendation: nó com last_seen velho é sem sinal para a recomendação, mesmo online no banco", async () => {
  const fonte = fonteFalsa({ nodes: async () => [doc(1, 0, { last_seen: seg(600) }), doc(2, 0, { last_seen: seg(600) })] });
  const r = await pedir("/api/recommendation?rotina=ficha-circuito&treino=A", { fonte });
  assert.equal(r.corpo.motivo, "sem_sinal");
  assert.deepEqual(r.corpo.sem_sinal, [1, 2]);
});

test("recommendation: parâmetros inválidos -> 400; desconhecidos -> 404", async () => {
  const casos = [
    ["/api/recommendation", 400], ["/api/recommendation?rotina=ficha-iniciante", 400], ["/api/recommendation?treino=A", 400],
    ["/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=a", 400],
    ["/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=0", 400],
    ["/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=1,,2", 400],
    ["/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=%C2%B2", 400],
    ["/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=1234567", 400],
    [`/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=${Array.from({ length: 51 }, (_, i) => i + 1)}`, 400],
    ["/api/recommendation?rotina=nao-existe&treino=A", 404],
    ["/api/recommendation?rotina=ficha-iniciante&treino=Z", 404],
  ];
  for (const [url, esperado] of casos) {
    const r = await pedir(url);
    assert.equal(r.status, esperado, url);
    assert.equal(typeof r.corpo.erro, "string");
  }
});

test("recommendation: 50 feitos valem, e feitos vazio é lista vazia", async () => {
  const cinquenta = Array.from({ length: 50 }, (_, i) => i + 1).join(",");
  assert.equal((await pedir(`/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=${cinquenta}`)).status, 200);
  const r = await pedir("/api/recommendation?rotina=ficha-iniciante&treino=A&feitos=");
  assert.deepEqual(r.corpo.feitos, []);
});

test("recommendation: banco fora -> 503", async () => {
  const r = await pedir("/api/recommendation?rotina=ficha-iniciante&treino=A", { fonte: fonteFalsa({ nodes: async () => { throw new Error("x"); } }) });
  assert.equal(r.status, 503);
});

test("método diferente de GET -> 405 com Allow; OPTIONS -> 204; rota desconhecida -> 404", async () => {
  for (const metodo of ["POST", "PUT", "PATCH", "DELETE"]) {
    const r = await pedir("/api/machines", { metodo });
    assert.equal(r.status, 405);
    assert.equal(r.headers.Allow, "GET, OPTIONS");
  }
  assert.equal((await pedir("/api/machines", { metodo: "OPTIONS" })).status, 204);
  assert.equal((await pedir("/api/nao-existe")).status, 404);
  assert.equal((await pedir("/")).status, 404);
});

test("toda resposta é JSON, sem cache, e a barra final é aceita", async () => {
  const r = await pedir("/api/machines/");
  assert.equal(r.status, 200);
  assert.equal(r.headers["Cache-Control"], "no-store");
  assert.match(r.headers["Content-Type"], /^application\/json; charset=utf-8/);
});

test("erro inesperado no código vira 500 em JSON, sem detalhe", async () => {
  const r = await responder({ metodo: "GET", caminho: "/api/machines", consulta: null }, { nodes: 5 }, agora);
  assert.ok([500, 503].includes(r.status));
  assert.deepEqual(Object.keys(r.corpo), ["erro"]);
});

test("raw: devolve os documentos de nodes como estão e a hora do servidor (para medir a diferença de relógio)", async () => {
  const r = await pedir("/api/raw");
  assert.equal(r.status, 200);
  assert.equal(r.corpo.servidor_agora, agora.toISOString());
  assert.deepEqual(r.corpo.nodes.map((n) => [n.node, n.state, n.seq, n.online]), [[1, 0, 1, true], [2, 1, 1, true]]);
  assert.ok(r.corpo.nodes[0].last_seen instanceof Date || typeof r.corpo.nodes[0].last_seen === "string");
});

test("raw: banco fora -> 503 sem vazar; método errado -> 405", async () => {
  const r = await pedir("/api/raw", { fonte: fonteFalsa({ nodes: async () => { throw new Error("mongodb+srv://u:senha@h"); } }) });
  assert.deepEqual([r.status, r.corpo], [503, { erro: "banco indisponível" }]);
  assert.equal((await pedir("/api/raw", { metodo: "POST" })).status, 405);
});

test("history: linhas de telemetry de um nó, limite padrão 50 e teto 200", async () => {
  const chamadas = [];
  const fonte = fonteFalsa({ historico: async (no, limite) => { chamadas.push([no, limite]); return [{ node: no, state: 1, seq: 9, ts: seg(10) }]; } });
  let r = await pedir("/api/history?node=2", { fonte });
  assert.equal(r.status, 200);
  assert.deepEqual(r.corpo.map((l) => [l.node, l.state, l.seq]), [[2, 1, 9]]);
  await pedir("/api/history?node=2&limite=20", { fonte });
  await pedir("/api/history?node=2&limite=99999", { fonte });
  assert.deepEqual(chamadas, [[2, 50], [2, 20], [2, 200]]);
});

test("history: entrada inválida -> 400 (nó ausente, não inteiro, limite zero ou estranho)", async () => {
  for (const url of ["/api/history", "/api/history?node=a", "/api/history?node=0", "/api/history?node=1;2", "/api/history?node=%C2%B2",
    "/api/history?node=1&limite=0", "/api/history?node=1&limite=x", "/api/history?node=1&limite=-3", "/api/history?node=1234567"]) {
    const r = await pedir(url);
    assert.equal(r.status, 400, url);
    assert.equal(typeof r.corpo.erro, "string");
  }
});

test("history: banco fora -> 503", async () => {
  const r = await pedir("/api/history?node=1", { fonte: fonteFalsa({ historico: async () => { throw new Error("x"); } }) });
  assert.equal(r.status, 503);
});
