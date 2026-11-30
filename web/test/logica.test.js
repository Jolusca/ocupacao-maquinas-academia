// M5: lógica de apresentação da página (sem navegador).
import test from "node:test";
import assert from "node:assert/strict";
import {
  rotulo, duracao, ocupadaHa, atualizadoHa, estadoDaTela, textoRecomendacao, alternarFeito, nomeMaquina,
  chaveTreino, mudancas, LIMITE_ANTIGO_S, resumo, progresso, podeMarcarFeito,
} from "../public/logica.js";

test("rótulo da situação: texto e ícone (nunca só cor); desconhecido vira sem sinal", () => {
  assert.deepEqual(rotulo("livre"), { texto: "Livre", icone: "livre" });
  assert.deepEqual(rotulo("ocupada"), { texto: "Ocupada", icone: "ocupada" });
  assert.deepEqual(rotulo("sem_sinal"), { texto: "Sem sinal", icone: "sem_sinal" });
  assert.equal(rotulo("qualquer coisa").texto, "Sem sinal");
  assert.equal(rotulo(undefined).texto, "Sem sinal");
});

test("duração legível", () => {
  const casos = [[-5, "agora"], [0, "agora"], [4, "agora"], [5, "5 s"], [59, "59 s"], [60, "1 min"], [419, "6 min"], [3599, "59 min"],
    [3600, "1 h"], [3900, "1 h 05 min"], [7260, "2 h 01 min"], [86400, "24 h"], [null, "—"], [NaN, "—"]];
  for (const [s, esperado] of casos) assert.equal(duracao(s), esperado, String(s));
});

test("ocupadaHa: a partir do ocupada_desde; sem dado ou data estranha não inventa", () => {
  const agora = Date.parse("2026-12-01T15:00:00Z");
  assert.equal(ocupadaHa("2026-12-01T14:53:00Z", agora), "ocupada há 7 min");
  assert.equal(ocupadaHa("2026-12-01T15:00:30Z", agora), "ocupada agora");
  assert.equal(ocupadaHa(null, agora), null);
  assert.equal(ocupadaHa("lixo", agora), null);
});

test("atualizadoHa", () => {
  assert.equal(atualizadoHa(null, 1000), "ainda sem dados");
  assert.equal(atualizadoHa(1000, 1000 + 2000), "atualizado agora");
  assert.equal(atualizadoHa(1000, 1000 + 12000), "atualizado há 12 s");
  assert.equal(atualizadoHa(1000, 1000 + 125000), "atualizado há 2 min");
});

test("estadoDaTela: carregando, erro, vazio, ok e antigo", () => {
  const base = { carregando: false, maquinas: null, erro: false, ultimaOkMs: null, agoraMs: 100000 };
  assert.equal(estadoDaTela({ ...base, carregando: true }), "carregando");
  assert.equal(estadoDaTela({ ...base, erro: true }), "erro", "nunca houve dado: erro, não lista vazia");
  assert.equal(estadoDaTela({ ...base, maquinas: [], ultimaOkMs: 99000 }), "vazio");
  assert.equal(estadoDaTela({ ...base, maquinas: [{}], ultimaOkMs: 99000 }), "ok");
  assert.equal(estadoDaTela({ ...base, maquinas: [{}], ultimaOkMs: 99000, erro: true }), "antigo");
  assert.equal(estadoDaTela({ ...base, maquinas: [{}], ultimaOkMs: 100000 - (LIMITE_ANTIGO_S + 1) * 1000 }), "antigo", "dado velho mesmo sem erro novo");
  assert.equal(estadoDaTela({ ...base, carregando: true, maquinas: [{}], ultimaOkMs: 99000 }), "ok", "recarregar não apaga a tela");
});

test("nome da máquina", () => {
  assert.equal(nomeMaquina({ node: 2, name: "maquina_2" }), "Máquina 2");
  assert.equal(nomeMaquina({ node: 2, name: "Supino reto" }), "Supino reto");
  assert.equal(nomeMaquina({ node: 7 }), "Máquina 7");
  assert.equal(nomeMaquina({ node: 7, name: "   " }), "Máquina 7");
});

const rec = (motivo, extra = {}) => ({ motivo, recomendacao: null, pulados: [], sem_sinal: [], ...extra });
const item = (o = {}) => ({ ordem: 1, exercicio: "Supino", maquina: 1, nome_maquina: "maquina_1", aparelho_monitorado: true, ...o });
const nomes = { 1: "Supino", 2: "Puxada", 3: "Rosca direta" };

test("recomendação: um texto claro para cada motivo", () => {
  let t = textoRecomendacao(rec("primeira_livre", { recomendacao: item() }), nomes);
  assert.deepEqual([t.titulo, t.tom], ["Próximo: Supino", "ok"]);
  assert.match(t.detalhe, /Máquina 1.*livre/);

  t = textoRecomendacao(rec("pular_e_voltar", { recomendacao: item({ ordem: 3, exercicio: "Rosca direta" }), pulados: [1, 2] }), nomes);
  assert.equal(t.titulo, "Próximo: Rosca direta");
  assert.match(t.detalhe, /Supino, Puxada/);
  assert.match(t.detalhe, /volte/i);

  t = textoRecomendacao(rec("sem_aparelho_monitorado", { recomendacao: item({ maquina: null, nome_maquina: null, aparelho_monitorado: false, exercicio: "Rosca direta" }) }), nomes);
  assert.equal(t.titulo, "Próximo: Rosca direta");
  assert.match(t.detalhe, /sem máquina monitorada/i);

  t = textoRecomendacao(rec("aguardar", { recomendacao: item(), estimativa: { tipo: "media", segundos: 240 } }), nomes);
  assert.deepEqual([t.titulo, t.tom], ["Aguarde: Supino", "espera"]);
  assert.match(t.detalhe, /Máquina 1.*ocupada/);
  assert.match(t.detalhe, /cerca de 4 min/);

  t = textoRecomendacao(rec("aguardar", { recomendacao: item(), estimativa: { tipo: "media", segundos: 0 } }), nomes);
  assert.match(t.detalhe, /a qualquer momento/);
  t = textoRecomendacao(rec("aguardar", { recomendacao: item(), estimativa: { tipo: "ocupada_ha_mais_tempo", segundos: 600 } }), nomes);
  assert.match(t.detalhe, /ocupada há 10 min/i);
  t = textoRecomendacao(rec("aguardar", { recomendacao: item(), estimativa: { tipo: "sem_dados", segundos: null } }), nomes);
  assert.match(t.detalhe, /sem histórico/i);

  t = textoRecomendacao(rec("sem_sinal", { sem_sinal: [1, 2] }), nomes);
  assert.deepEqual([t.titulo, t.tom], ["Não dá para recomendar agora", "aviso"]);
  assert.match(t.detalhe, /Máquina 1, Máquina 2/);

  t = textoRecomendacao(rec("treino_concluido"), nomes);
  assert.deepEqual([t.titulo, t.tom], ["Treino concluído", "fim"]);

  t = textoRecomendacao(rec("motivo-novo"), nomes);
  assert.equal(t.titulo, "Sem recomendação");
  assert.equal(textoRecomendacao(null, nomes).titulo, "Sem recomendação");
});

test("recomendação: substituta é dita ao aluno", () => {
  const t = textoRecomendacao(rec("primeira_livre", { recomendacao: item({ exercicio: "Leg press", maquina: 1, nome_maquina: "maquina_1" }) }), nomes, { principal: 2 });
  assert.match(t.detalhe, /no lugar da Máquina 2/);
});

test("alternarFeito marca e desmarca, sem repetir e em ordem", () => {
  assert.deepEqual(alternarFeito([], 2), [2]);
  assert.deepEqual(alternarFeito([2], 1), [1, 2]);
  assert.deepEqual(alternarFeito([1, 2], 1), [2]);
  const original = [3];
  alternarFeito(original, 1);
  assert.deepEqual(original, [3], "não altera o argumento");
});

test("chaveTreino: sem caracteres perigosos", () => {
  assert.equal(chaveTreino("ficha-iniciante", "A"), "treino:ficha-iniciante:A");
});

test("mudancas: anuncia só o que mudou de situação", () => {
  const antes = [{ node: 1, name: "maquina_1", situacao: "livre" }, { node: 2, name: "maquina_2", situacao: "ocupada" }];
  const depois = [{ node: 1, name: "maquina_1", situacao: "ocupada" }, { node: 2, name: "maquina_2", situacao: "ocupada" }, { node: 3, name: "maquina_3", situacao: "livre" }];
  assert.deepEqual(mudancas(antes, depois), ["Máquina 1: ocupada", "Máquina 3: livre"]);
  assert.deepEqual(mudancas(null, depois), [], "a primeira carga não anuncia nada");
  assert.deepEqual(mudancas(antes, antes), []);
});

test("resumo: contagem por situação, no singular e no plural, só do que existe", () => {
  const m = (...sits) => sits.map((situacao, i) => ({ node: i + 1, situacao }));
  assert.equal(resumo(m("livre", "ocupada")), "1 livre · 1 ocupada");
  assert.equal(resumo(m("livre", "livre")), "2 livres");
  assert.equal(resumo(m("ocupada", "ocupada", "livre")), "1 livre · 2 ocupadas");
  assert.equal(resumo(m("livre", "sem_sinal")), "1 livre · 1 sem sinal");
  assert.equal(resumo(m("sem_sinal", "sem_sinal")), "Nenhuma máquina com sinal");
  assert.equal(resumo([]), "");
  assert.equal(resumo(null), "");
});

test("progresso: conta só feitos que existem no treino", () => {
  const treino = { exercicios: [{ ordem: 1 }, { ordem: 2 }, { ordem: 3 }] };
  assert.deepEqual(progresso(treino, []), { feitos: 0, total: 3, texto: "0 de 3 feitos", completo: false });
  assert.deepEqual(progresso(treino, [1, 3]), { feitos: 2, total: 3, texto: "2 de 3 feitos", completo: false });
  assert.deepEqual(progresso(treino, [1, 2, 3, 9]), { feitos: 3, total: 3, texto: "3 de 3 feitos", completo: true }, "ordem 9 não existe");
  assert.equal(progresso(treino, [1]).texto, "1 de 3 feitos");
  assert.deepEqual(progresso(null, [1]), { feitos: 0, total: 0, texto: "", completo: false });
});

test("podeMarcarFeito: só quando o aluno pode fazer o exercício agora", () => {
  const com = (motivo) => ({ motivo, recomendacao: { ordem: 2 } });
  for (const motivo of ["primeira_livre", "pular_e_voltar", "sem_aparelho_monitorado"]) assert.equal(podeMarcarFeito(com(motivo)), true, motivo);
  assert.equal(podeMarcarFeito(com("aguardar")), false, "aguardando: ainda não dá para fazer");
  assert.equal(podeMarcarFeito({ motivo: "sem_sinal", recomendacao: null }), false);
  assert.equal(podeMarcarFeito({ motivo: "treino_concluido", recomendacao: null }), false);
  assert.equal(podeMarcarFeito({ motivo: "primeira_livre", recomendacao: null }), false);
  assert.equal(podeMarcarFeito(null), false);
});

test("recomendação: cada tom tem um selo curto (a situação nunca depende só da cor)", () => {
  const rec = (motivo, extra = {}) => ({ motivo, recomendacao: null, pulados: [], sem_sinal: [], ...extra });
  const item = { ordem: 1, exercicio: "Supino", maquina: 1, nome_maquina: "maquina_1", aparelho_monitorado: true };
  assert.equal(textoRecomendacao(rec("primeira_livre", { recomendacao: item }), {}).selo, "Agora");
  assert.equal(textoRecomendacao(rec("pular_e_voltar", { recomendacao: item, pulados: [1] }), { 1: "Supino" }).selo, "Agora");
  assert.equal(textoRecomendacao(rec("aguardar", { recomendacao: item, estimativa: { tipo: "sem_dados", segundos: null } }), {}).selo, "Aguarde");
  assert.equal(textoRecomendacao(rec("sem_sinal", { sem_sinal: [1] }), {}).selo, "Atenção");
  assert.equal(textoRecomendacao(rec("treino_concluido"), {}).selo, "Concluído");
  assert.equal(textoRecomendacao(null, {}).selo, "Atenção");
});
