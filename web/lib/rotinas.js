// Rotinas (fichas de treino) que o professor monta e o aluno segue. Porta de server/rotinas.py;
// as mensagens de erro são as mesmas (o teste compara com o Python).
//
// {id, nome, treinos: [{nome, exercicios: [{ordem, nome, maquina, substitutas, ordem_fixa}]}]}
// Fonte: coleção "routines" do Mongo. Sem Mongo, ou sem nenhuma rotina válida, vale a ficha de exemplo.

import { ROTINAS_EXEMPLO } from "./exemplo.js";

const inteiro = (v) => Number.isInteger(v);
const texto = (v) => typeof v === "string" && v.trim() !== "";
const objeto = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

// repr() do Python para as mensagens (texto, número, booleano, nulo).
function repr(v) {
  if (typeof v === "string") return v.includes("'") && !v.includes('"') ? `"${v}"` : `'${v.replaceAll("'", "\\'")}'`;
  if (v === null || v === undefined) return "None";
  if (v === true) return "True";
  if (v === false) return "False";
  if (typeof v === "number") return String(v);
  return JSON.stringify(v);
}

// in: um documento de rotina. out: lista de erros em português (vazia = válido).
export function validarRotina(doc) {
  if (!objeto(doc)) return ["a rotina deve ser um objeto"];
  const erros = [];
  if (!texto(doc.id)) erros.push("falta o id (texto)");
  if (!texto(doc.nome)) erros.push("falta o nome (texto)");
  const treinos = doc.treinos;
  if (!Array.isArray(treinos) || treinos.length === 0) {
    return [...erros, "treinos deve ser uma lista com pelo menos um treino"];
  }
  const nomes = new Set();
  for (const t of treinos) {
    if (!objeto(t) || !texto(t.nome)) {
      erros.push("todo treino precisa de um nome (texto)");
      continue;
    }
    if (nomes.has(t.nome)) erros.push(`treino ${repr(t.nome)} repetido`);
    nomes.add(t.nome);
    if (!Array.isArray(t.exercicios) || t.exercicios.length === 0) {
      erros.push(`treino ${repr(t.nome)} precisa de exercícios`);
      continue;
    }
    const ordens = new Set();
    for (const e of t.exercicios) {
      if (!objeto(e)) {
        erros.push(`treino ${repr(t.nome)}: exercício inválido`);
        continue;
      }
      const rotulo = `treino ${repr(t.nome)}, exercício ${repr(e.ordem ?? null)}`;
      if (!inteiro(e.ordem) || e.ordem < 1) erros.push(`${rotulo}: ordem deve ser um inteiro a partir de 1`);
      else if (ordens.has(e.ordem)) erros.push(`${rotulo}: ordem repetida`);
      else ordens.add(e.ordem);
      if (!texto(e.nome)) erros.push(`${rotulo}: falta o nome`);
      const maq = e.maquina ?? null;
      if (maq !== null && !(inteiro(maq) && maq >= 1 && maq <= 99)) {
        erros.push(`${rotulo}: maquina deve ser um nó de 1 a 99 ou null`);
      }
      const subs = e.substitutas ?? [];
      if (!Array.isArray(subs) || !subs.every((s) => inteiro(s) && s >= 1 && s <= 99)) {
        erros.push(`${rotulo}: substitutas deve ser uma lista de nós de 1 a 99`);
      } else if (maq === null && subs.length) {
        erros.push(`${rotulo}: exercício sem aparelho monitorado não tem substitutas`);
      } else if (subs.includes(maq)) {
        erros.push(`${rotulo}: a máquina principal não pode estar nas substitutas`);
      }
      if (typeof (e.ordem_fixa ?? false) !== "boolean") erros.push(`${rotulo}: ordem_fixa deve ser true ou false`);
    }
  }
  return erros;
}

// Preenche os padrões (substitutas = [], ordem_fixa = false) e ordena os exercícios. Só com rotina já validada.
export function normalizar(doc) {
  return {
    id: doc.id,
    nome: doc.nome,
    treinos: doc.treinos.map((t) => ({
      nome: t.nome,
      exercicios: [...t.exercicios]
        .sort((a, b) => a.ordem - b.ordem)
        .map((e) => ({
          ordem: e.ordem,
          nome: e.nome,
          maquina: e.maquina ?? null,
          substitutas: [...(e.substitutas ?? [])],
          ordem_fixa: Boolean(e.ordem_fixa ?? false),
        })),
    })),
  };
}

// Ignora o que estiver fora do formato (um documento mal cadastrado não derruba as demais).
export function rotinasValidas(docs) {
  return docs.filter((d) => validarRotina(d).length === 0).map(normalizar);
}

// in: fonte() -> Promise de documentos (o Mongo) ou null; avisar(texto) recebe o motivo de um descarte ou
// da queda no exemplo (nunca a mensagem do erro, que pode ter o endereço do cluster).
// out: {rotinas, exemplo}
export async function carregarRotinas(fonte = null, avisar = () => {}) {
  if (fonte) {
    try {
      const docs = Array.from(await fonte());
      const validas = rotinasValidas(docs);
      if (docs.length - validas.length) avisar(`${docs.length - validas.length} documento(s) de rotina inválido(s) descartado(s)`);
      if (validas.length) return { rotinas: validas, exemplo: false };
      avisar("nenhuma rotina válida no banco; usando a ficha de exemplo");
    } catch (erro) {
      avisar(`rotinas do banco indisponíveis (${erro?.name ?? "Error"}); usando a ficha de exemplo`);
    }
  }
  return { rotinas: rotinasValidas(ROTINAS_EXEMPLO), exemplo: true };
}
