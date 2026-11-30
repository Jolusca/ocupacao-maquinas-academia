// Acesso ao Mongo SOMENTE LEITURA (find e ping; nenhuma escrita existe neste módulo).
// O cliente é criado uma vez por instância da função (a Vercel reaproveita a instância entre chamadas).

import { MongoClient } from "mongodb";

const LIMITE_NODES = 99;
const LIMITE_ROTINAS = 50;
const LIMITE_HISTORICO = 500;

export function lerConfiguracao(env) {
  if (!env.MONGODB_URI) throw new Error("falta a variável MONGODB_URI");
  return { uri: env.MONGODB_URI, banco: env.MONGODB_DB || "gym_occupancy" };
}

// db: banco do driver (ou um falso nos testes).
export function criarFonte(db) {
  return {
    nodes: () => db.collection("nodes").find({}, { projection: { _id: 0 } }).limit(LIMITE_NODES).toArray(),
    historico: async (node, limite) => {
      if (!Number.isInteger(node) || node < 1) throw new Error("nó inválido");
      const n = Math.min(Math.max(Number(limite) || 1, 1), LIMITE_HISTORICO);
      return db.collection("telemetry").find({ node }, { projection: { _id: 0 } }).sort({ ts: -1 }).limit(n).toArray();
    },
    rotinas: () => db.collection("routines").find({}, { projection: { _id: 0 } }).limit(LIMITE_ROTINAS).toArray(),
    status: async () => {
      await db.command({ ping: 1 });
      return { ok: true };
    },
  };
}

let emCache = null;

// Fonte real, a partir das variáveis de ambiente da Vercel. Erros de conexão chegam a quem chamou (que responde 503).
export async function fonteDoAmbiente(env = process.env) {
  const { uri, banco } = lerConfiguracao(env);
  if (!emCache || emCache.uri !== uri) {
    const cliente = new MongoClient(uri, {
      maxPoolSize: 3,
      serverSelectionTimeoutMS: 4000,
      connectTimeoutMS: 4000,
      socketTimeoutMS: 6000,
      appName: "ocupacao-web",
    });
    emCache = { uri, promessa: cliente.connect().then(() => cliente) };
    emCache.promessa.catch(() => { emCache = null; }); // tenta de novo na próxima chamada
  }
  const cliente = await emCache.promessa;
  return criarFonte(cliente.db(banco));
}
