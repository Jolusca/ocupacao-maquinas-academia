// Modo análise: consulta a API a cada 3 s e mostra o dado bruto, o ritmo dos quadros e a saúde da cadeia.
// Os textos vêm do banco: só entram na tela por textContent.

import {
  idadeSegundos, deltaSeq, registrarAmostra, intervaloMedioS, duracoesHistorico, diferencaRelogioS, formatarMs, textoDuracao,
} from "./analise-logica.js";

const INTERVALO_MS = 3000;
const TEMPO_LIMITE_MS = 4000;
const $ = (id) => document.getElementById(id);

const amostras = new Map(); // nó -> [{tMs, seq}]
const seqAnterior = new Map(); // nó -> seq da consulta anterior
let temporizador = null;
let emAndamento = false;
let ultimaOkMs = null;

async function buscar(url) {
  const controle = new AbortController();
  const t = setTimeout(() => controle.abort(), TEMPO_LIMITE_MS);
  try {
    const r = await fetch(url, { cache: "no-store", signal: controle.signal, headers: { Accept: "application/json" } });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } finally {
    clearTimeout(t);
  }
}

function el(tag, { classe, texto, atributos } = {}, ...filhos) {
  const e = document.createElement(tag);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  for (const [k, v] of Object.entries(atributos ?? {})) e.setAttribute(k, v);
  e.append(...filhos);
  return e;
}

const horaLocal = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleTimeString("pt-BR", { hour12: false });
};

function campo(rotuloTexto, nome, valor, classe) {
  return el("div", {}, el("dt", { texto: rotuloTexto }), el("dd", { texto: String(valor), classe, atributos: { "data-campo": nome } }));
}

function desenharNo(n, situacao, historico, agoraMs) {
  const idade = idadeSegundos(n.last_seen, agoraMs);
  const delta = seqAnterior.has(n.node) ? deltaSeq(seqAnterior.get(n.node), n.seq) : null;
  const intervalo = intervaloMedioS(amostras.get(n.node) ?? []);
  const linhas = duracoesHistorico(historico, agoraMs);
  const hist = linhas.length
    ? el("table", {},
        el("thead", {}, el("tr", {}, ...["hora", "estado", "seq", "durou"].map((h) => el("th", { texto: h })))),
        el("tbody", { atributos: { "data-historico": "" } }, ...linhas.map((l) => el("tr", {},
          el("td", { texto: horaLocal(l.ts) }),
          el("td", { texto: `${l.state === 1 ? "ocupada" : "livre"} (${l.state})` }),
          el("td", { texto: String(l.seq ?? "—") }),
          el("td", { texto: l.emCurso ? `${textoDuracao(l.duracaoS)} (em curso)` : textoDuracao(l.duracaoS) }),
        ))),
      )
    : el("p", { classe: "vazio", texto: "Sem mudanças de estado registradas." });
  return el("article", { classe: "no", atributos: { "data-no": String(n.node) } },
    el("h3", { texto: `Nó ${String(n.node).padStart(2, "0")}` }),
    el("dl", { classe: "campos-no" },
      campo("node", "node", n.node),
      campo("name", "name", n.name ?? "—"),
      campo("state", "state", n.state ?? "—"),
      campo("seq", "seq", n.seq ?? "—"),
      campo("last_seen (UTC)", "last_seen", n.last_seen ? new Date(n.last_seen).toISOString() : "—"),
      campo("visto", "idade", idade === null ? "—" : `há ${idade} s`),
      campo("online (no banco)", "online", String(n.online)),
      campo("situação (derivada)", "situacao", situacao, situacao),
      campo("quadros desde a última consulta", "delta", delta === null ? "—" : `+${delta}`),
      campo("intervalo médio entre quadros", "intervalo", intervalo === null ? "medindo…" : `${intervalo} s`),
    ),
    el("div", { classe: "historico" }, el("h4", { texto: "Mudanças de estado (telemetry)" }), hist),
  );
}

function marcar(id, texto, classe) {
  const e = $(id);
  e.textContent = texto;
  e.classList.remove("bom", "ruim");
  if (classe) e.classList.add(classe);
}

async function consultar() {
  if (emAndamento) return;
  emAndamento = true;
  clearTimeout(temporizador);
  try {
    const t0 = performance.now();
    let maquinas = null;
    try { maquinas = await buscar("/api/machines"); } catch { maquinas = null; }
    const latencia = performance.now() - t0;
    const [bruto, saude] = await Promise.all([buscar("/api/raw").catch(() => null), buscar("/api/health").catch(() => null)]);

    const erroDiv = $("erro-analise");
    if (!maquinas || !bruto) {
      erroDiv.hidden = false;
      erroDiv.textContent = ultimaOkMs === null
        ? "Sem resposta do servidor. Tentando de novo em instantes."
        : "Sem resposta do servidor. Mostrando a última leitura, que pode estar desatualizada.";
      marcar("saude-atlas", saude?.mongo?.ok ? "ok" : "sem resposta", "ruim");
      return;
    }
    erroDiv.hidden = true;
    const agora = Date.now();
    ultimaOkMs = agora;
    $("ultima").textContent = `consultado às ${new Date(agora).toLocaleTimeString("pt-BR", { hour12: false })}`;

    marcar("saude-atlas", saude?.mongo?.ok ? "ok" : "fora do ar", saude?.mongo?.ok ? "bom" : "ruim");
    marcar("saude-latencia", formatarMs(latencia));
    const dif = diferencaRelogioS(bruto.servidor_agora, agora);
    marcar("saude-relogio", dif === null ? "—" : `${dif > 0 ? "+" : ""}${dif} s`, dif !== null && Math.abs(dif) > 30 ? "ruim" : undefined);

    const historicos = {};
    await Promise.all(bruto.nodes.map(async (n) => {
      try { historicos[n.node] = await buscar(`/api/history?node=${encodeURIComponent(n.node)}&limite=20`); } catch { historicos[n.node] = []; }
    }));
    const situacaoPorNo = new Map(maquinas.map((m) => [m.node, m.situacao]));

    const cartoes = [];
    for (const n of [...bruto.nodes].sort((a, b) => a.node - b.node)) {
      amostras.set(n.node, registrarAmostra(amostras.get(n.node) ?? [], { tMs: agora, seq: n.seq }, 30));
      const sit = situacaoPorNo.get(n.node);
      cartoes.push(desenharNo(n, sit === "livre" || sit === "ocupada" ? sit : "sem_sinal", historicos[n.node], agora));
      seqAnterior.set(n.node, n.seq);
    }
    $("nos").replaceChildren(...cartoes);
    $("json-bruto").textContent = JSON.stringify({ raw: bruto, machines: maquinas }, null, 2);
  } finally {
    emAndamento = false;
    agendar();
  }
}

function agendar() {
  clearTimeout(temporizador);
  if (document.hidden) return;
  temporizador = setTimeout(consultar, INTERVALO_MS);
}

document.addEventListener("visibilitychange", () => (document.hidden ? clearTimeout(temporizador) : consultar()));
consultar();
