// Estado das máquinas para a página: junta nodes (estado atual) e telemetry (histórico).
// Regra do contrato: sem sinal = online falso OU last_seen com mais de 60 s. Dado estranho também
// vira "sem sinal": a página nunca mostra "livre" por falta de informação.

import { ocupadaDesde } from "./recomendacao.js";

export const LIMITE_SEM_SINAL_S = 60;
export const TOLERANCIA_RELOGIO_S = 30; // last_seen vem do relógio do notebook; o da Vercel pode diferir

function comoData(v) {
  if (v instanceof Date) return Number.isNaN(v.getTime()) ? null : v;
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}T/.test(v)) {
    const d = new Date(v);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  return null;
}

// in: docs de nodes; historicos {nó: linhas de telemetry}; agora (Date). out: lista ordenada pelo nó.
export function montarMaquinas(docs, historicos = {}, agora = new Date()) {
  const saida = [];
  for (const d of docs) {
    if (!d || !Number.isInteger(d.node) || d.node < 1) continue;
    const visto = comoData(d.last_seen);
    const idade = visto ? (agora.getTime() - visto.getTime()) / 1000 : null;
    const estadoValido = d.state === 0 || d.state === 1;
    const online = d.online === true && estadoValido && idade !== null && idade >= -TOLERANCIA_RELOGIO_S && idade <= LIMITE_SEM_SINAL_S;
    const situacao = !online ? "sem_sinal" : d.state === 1 ? "ocupada" : "livre";
    const desde = situacao === "ocupada" ? ocupadaDesde(historicos[d.node]) : null;
    saida.push({
      node: d.node,
      name: d.name ?? `maquina_${d.node}`,
      state: d.state ?? null,
      seq: d.seq ?? null,
      last_seen: visto ? visto.toISOString() : null,
      online,
      situacao,
      ocupada_desde: desde ? desde.toISOString() : null,
    });
  }
  return saida.sort((a, b) => a.node - b.node);
}
