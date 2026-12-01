// Lógica pura do modo análise (apoio à apresentação). Sem DOM, testada em test/analise.test.js.

import { duracao } from "./logica.js";

const dataMs = (v) => {
  const t = typeof v === "string" ? Date.parse(v) : v instanceof Date ? v.getTime() : NaN;
  return Number.isNaN(t) ? null : t;
};

// Há quantos segundos foi o instante (negativo se estiver no futuro: relógios diferentes). null se inválido.
export function idadeSegundos(iso, agoraMs) {
  const t = dataMs(iso);
  return t === null ? null : Math.round((agoraMs - t) / 1000);
}

// Quadros entre dois valores de seq (0 a 65535), com a volta. null se algum valor for inválido.
export function deltaSeq(anterior, atual) {
  const ok = (v) => Number.isInteger(v) && v >= 0 && v <= 65535;
  if (!ok(anterior) || !ok(atual)) return null;
  return (atual - anterior + 65536) % 65536;
}

// Acrescenta uma amostra {tMs, seq} e guarda só as últimas `maximo` (devolve uma lista nova).
export function registrarAmostra(amostras, nova, maximo = 20) {
  return [...amostras, nova].slice(-maximo);
}

// Segundos por quadro, somando as diferenças de seq entre amostras consecutivas. null se não dá para medir.
export function intervaloMedioS(amostras) {
  if (!amostras || amostras.length < 2) return null;
  let quadros = 0;
  for (let i = 1; i < amostras.length; i += 1) {
    const d = deltaSeq(amostras[i - 1].seq, amostras[i].seq);
    if (d === null) return null;
    quadros += d;
  }
  if (quadros === 0) return null;
  const segundos = (amostras[amostras.length - 1].tMs - amostras[0].tMs) / 1000;
  return Math.round((segundos / quadros) * 10) / 10;
}

// Linhas de telemetry (qualquer ordem) -> da mais recente à mais antiga, com a duração de cada estado.
// A mais recente dura até agora (emCurso).
export function duracoesHistorico(linhas, agoraMs) {
  const validas = (linhas ?? [])
    .map((l) => ({ ...l, _t: dataMs(l.ts) }))
    .filter((l) => l._t !== null)
    .sort((a, b) => b._t - a._t);
  return validas.map((l, i) => {
    const fim = i === 0 ? agoraMs : validas[i - 1]._t;
    return { ts: l.ts, state: l.state, seq: l.seq, duracaoS: Math.max(0, Math.round((fim - l._t) / 1000)), emCurso: i === 0 };
  });
}

// Navegador menos servidor, em segundos (positivo = navegador adiantado). null se a hora do servidor for inválida.
export function diferencaRelogioS(servidorIso, clienteMs) {
  const t = dataMs(servidorIso);
  return t === null ? null : Math.round((clienteMs - t) / 1000);
}

export function formatarMs(ms) {
  if (typeof ms !== "number" || Number.isNaN(ms)) return "—";
  return ms >= 1000 ? `${(ms / 1000).toFixed(1).replace(".", ",")} s` : `${Math.round(ms)} ms`;
}

export function textoDuracao(segundos) {
  if (typeof segundos !== "number" || Number.isNaN(segundos)) return "—";
  return segundos < 5 ? "agora" : duracao(segundos);
}
