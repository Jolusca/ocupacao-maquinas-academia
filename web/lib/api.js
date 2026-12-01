// Rotas da API (sem rede e sem framework): recebe o pedido e uma "fonte" de dados e devolve {status, headers, corpo}.
// Mesmo contrato da API Python da ponte (server/api.py), mais "situacao" e "ocupada_desde" em /machines.
//
// fonte: {
//   nodes()                 -> Promise<documentos de nodes>
//   historico(node, limite) -> Promise<linhas de telemetry, da mais recente para a mais antiga>
//   rotinas()               -> Promise<documentos de routines>
//   status()                -> Promise<{ok}> (ping do banco)
// }

import { montarMaquinas } from "./estado.js";
import { carregarRotinas } from "./rotinas.js";
import { recomendar } from "./recomendacao.js";

const LIMITE_FEITOS = 50;
const LIMITE_HISTORICO = 500;
const LIMITE_ANALISE_PADRAO = 50;
const LIMITE_ANALISE_MAXIMO = 200;
const CABECALHOS = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" };
// Só dígitos ASCII e poucos (como o Python): evita "²", números gigantes e textos esquisitos.
const INTEIRO = /^[0-9]{1,6}$/;

const saida = (status, corpo, extra = {}) => ({ status, headers: { ...CABECALHOS, ...extra }, corpo });
const erro = (status, texto, extra) => saida(status, { erro: texto }, extra);

function inteiroPositivo(t) {
  if (t === null || !INTEIRO.test(t)) return null;
  const n = Number(t);
  return n > 0 ? n : null;
}

// "1,2,3" -> [1, 2, 3]; vazio -> []; null se algum item não for inteiro positivo ou houver itens demais.
function listaDeInteiros(t) {
  if (t.trim() === "") return [];
  const itens = t.split(",").map((x) => x.trim());
  if (itens.length > LIMITE_FEITOS) return null;
  const numeros = itens.map(inteiroPositivo);
  return numeros.every((n) => n !== null) ? numeros : null;
}

class BancoIndisponivel extends Error {}

async function doBanco(promessa) {
  try {
    return await promessa;
  } catch {
    throw new BancoIndisponivel(); // o erro do driver pode ter o endereço do cluster: nunca sai da função
  }
}

async function estado(fonte, agora) {
  const docs = await doBanco(fonte.nodes());
  // A situação sem histórico já dá o estado; o histórico só acrescenta "ocupada há". Busca só dos ocupados.
  const provisorio = montarMaquinas(docs, {}, agora);
  const historicos = {};
  await Promise.all(
    provisorio
      .filter((m) => m.situacao === "ocupada")
      .map(async (m) => {
        try {
          historicos[m.node] = await fonte.historico(m.node, 1);
        } catch {
          // sem histórico: só não mostra há quanto tempo está ocupada
        }
      }),
  );
  return { docs, maquinas: montarMaquinas(docs, historicos, agora) };
}

async function recomendacao(consulta, fonte, agora) {
  const rotinaId = consulta.get("rotina") ?? "";
  const treinoNome = consulta.get("treino") ?? "";
  if (!rotinaId || !treinoNome) return erro(400, "informe rotina e treino");
  const feitos = listaDeInteiros(consulta.get("feitos") ?? "");
  if (feitos === null) return erro(400, "feitos deve ser uma lista de números, ex.: 1,2");

  const { rotinas } = await carregarRotinas(() => doBanco(fonte.rotinas()));
  const rotina = rotinas.find((r) => r.id === rotinaId);
  if (!rotina) return erro(404, "rotina desconhecida");
  const treino = rotina.treinos.find((t) => t.nome === treinoNome);
  if (!treino) return erro(404, "treino desconhecido");

  const { maquinas } = await estado(fonte, agora);
  const porNo = {};
  for (const m of maquinas) porNo[m.node] = { node: m.node, name: m.name, state: m.state, online: m.online };

  // A recomendação é síncrona; busca antes o histórico dos nós que o treino usa.
  const nos = new Set();
  for (const e of treino.exercicios) {
    if (e.maquina) nos.add(e.maquina);
    e.substitutas.forEach((s) => nos.add(s));
  }
  const historicos = {};
  await Promise.all(
    [...nos]
      .filter((n) => porNo[n]?.state === 1 && porNo[n]?.online)
      .map(async (n) => {
        try {
          historicos[n] = await fonte.historico(n, LIMITE_HISTORICO);
        } catch {
          historicos[n] = [];
        }
      }),
  );
  const resposta = recomendar(treino, porNo, (n) => historicos[n] ?? [], feitos, agora);
  return saida(200, { ...resposta, rotina: rotina.id, treino: treino.nome, feitos });
}

// Modo análise (apoio à apresentação): documento bruto de nodes e hora do servidor.
async function bruto(fonte, agora) {
  const nodes = await doBanco(fonte.nodes());
  return saida(200, { servidor_agora: agora.toISOString(), nodes });
}

// Modo análise: últimas linhas de telemetry de um nó (mais recente primeiro).
async function historicoDoNo(consulta, fonte) {
  const node = inteiroPositivo(consulta.get("node"));
  if (node === null) return erro(400, "node deve ser um inteiro positivo");
  const texto = consulta.get("limite");
  const pedido = texto === null ? LIMITE_ANALISE_PADRAO : inteiroPositivo(texto);
  if (pedido === null) return erro(400, "limite deve ser um inteiro positivo");
  const linhas = await doBanco(fonte.historico(node, Math.min(pedido, LIMITE_ANALISE_MAXIMO)));
  return saida(200, linhas);
}

// in: {metodo, caminho, consulta: URLSearchParams}; out: {status, headers, corpo}
export async function responder({ metodo, caminho, consulta }, fonte, agora = new Date()) {
  try {
    if (metodo === "OPTIONS") return { status: 204, headers: { Allow: "GET, OPTIONS", "Cache-Control": "no-store" }, corpo: null };
    if (metodo !== "GET") return erro(405, "só GET", { Allow: "GET, OPTIONS" });

    const rota = caminho.replace(/\/+$/, "");
    consulta ??= new URLSearchParams();

    if (rota === "/api/health") {
      let ok = false;
      try {
        ok = Boolean((await fonte.status())?.ok);
      } catch {
        ok = false;
      }
      return saida(200, { ok: true, mongo: { ok } });
    }
    if (rota === "/api/machines") return saida(200, (await estado(fonte, agora)).maquinas);
    if (rota === "/api/routines") {
      const r = await carregarRotinas(() => doBanco(fonte.rotinas()));
      return saida(200, r);
    }
    if (rota === "/api/recommendation") return await recomendacao(consulta, fonte, agora);
    if (rota === "/api/raw") return await bruto(fonte, agora);
    if (rota === "/api/history") return await historicoDoNo(consulta, fonte);
    return erro(404, "rota não encontrada");
  } catch (e) {
    if (e instanceof BancoIndisponivel) return erro(503, "banco indisponível");
    return erro(500, "erro interno");
  }
}
